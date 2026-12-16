"""Measure and identify the surviving wires of a sheet cutting setup, in part-local mm."""
import math

import cadquery as cq

import cad_history as cad

TOLERANCE = 1e-6


def cut_blank(features, authored, *, finished=False):
    """The cut blank uses tooling diameters. The finished through profile uses nominal diameters."""
    from feature_cad import apply_feature
    cuts = cad.laser_cuts(features, authored)
    if cuts is None:
        return None
    blank = apply_feature(None, features[0])
    bounds = blank.BoundingBox()
    for cut in cuts:
        args = cut['args']
        diameter = args['diameter'] if finished else cut.get('cutDiameterMm', args['diameter'])
        tool = cq.Solid.makeCylinder(diameter / 2, bounds.zlen + 2, (args['x'], args['y'], bounds.zmin - 1))
        blank = blank.cut(tool)
    return blank.clean()


def circle_of(wire):
    edges = wire.Edges()
    first = edges[0]
    if first.geomType() != 'CIRCLE':
        return None
    center, radius = first.arcCenter(), first.radius()
    if all(matches(edge, center.x, center.y, radius) for edge in edges) and abs(wire.Length() - 2*math.pi*radius) < TOLERANCE:
        return center, radius
    return None


def matches(edge, x, y, radius):
    if edge.geomType() != 'CIRCLE' or abs(edge.radius() - radius) > TOLERANCE:
        return False
    center = edge.arcCenter()
    return math.hypot(center.x - x, center.y - y) < TOLERANCE


def throat_width(wire, arcs, radius):
    """Two parallel flanks must actually meet the ends of the same re-entrant round seat."""
    if sum(edge.Length() for edge in arcs) <= math.pi*radius + TOLERANCE:
        return None
    vertices = [v.Center() for edge in arcs for v in edge.Vertices()]
    ends = [p for p in vertices if sum((p-q).Length < TOLERANCE for q in vertices) == 1]
    if len(ends) != 2:
        return None
    directions = []
    for p in ends:
        flank = [edge for edge in wire.Edges() if edge.geomType() == 'LINE' and
                 any((p-v.Center()).Length < TOLERANCE for v in edge.Vertices())]
        if len(flank) != 1:
            return None
        far = max((v.Center() for v in flank[0].Vertices()), key=lambda q:(q-p).Length)
        directions.append((far-p).normalized())
    if directions[0].dot(directions[1]) < 1 - 1e-8:
        return None
    separation = ends[1] - ends[0]
    if abs(separation.dot(directions[0])) > TOLERANCE:
        return None
    return separation.Length


def measure_blank(blank, cuts, *, finished=False):
    face = cq.Workplane(obj=blank).faces('<Z').val()
    outer = face.outerWire()
    inner = face.innerWires()
    diameters = [2*circle[1] for wire in inner if (circle := circle_of(wire))]
    edges = [wire.distance(outer) for wire in inner]
    bridges = [a.distance(b) for i,a in enumerate(inner) for b in inner[:i]]
    metrics = {key:round(min(values), 9) for key,values in
               [('edgeWebMm', edges), ('holeWebMm', bridges), ('holeDiameterMm', diameters)] if values}
    classified = []
    for cut in cuts:
        args = cut['args']
        radius = (args['diameter'] if finished else cut.get('cutDiameterMm', args['diameter'])) / 2
        kind = 'subsumed'
        width = None
        for location,wire in [('perimeter',outer), *(('cutout',w) for w in inner)]:
            arcs = [edge for edge in wire.Edges() if matches(edge, args['x'], args['y'], radius)]
            if arcs:
                kind = 'bore' if location == 'cutout' and circle_of(wire) else location
                if kind == 'perimeter':
                    width = throat_width(wire, arcs, radius)
                break
        item = dict(kind=kind, radiusMm=radius)
        if width is not None:
            item['throatMm'] = round(width,9)
        classified.append(item)
    return dict(metrics=metrics, cuts=classified)


def setup(features):
    cuts = cad.laser_cuts(features, features)
    if cuts is None:
        return {}
    stock = features[0]
    if not cuts and (stock['type'] != 'profile' or len(stock['args']['rings']) == 1):
        return dict(version=cad.CUT_TOPOLOGY_VERSION, metrics={}, cuts=[])
    result = measure_blank(cut_blank(features, features), cuts)
    if any(cut.get('cutDiameterMm',cut['args']['diameter']) != cut['args']['diameter'] for cut in cuts):
        finished = measure_blank(cut_blank(features, features, finished=True), cuts, finished=True)
        result['finishedCuts'] = finished['cuts']
    result['version'] = cad.CUT_TOPOLOGY_VERSION
    return result


def profile_centres(blank):
    """Dimension circular cutouts and round entry seats incorporated in a finished cut contour."""
    from OCP.BRepTools import BRepTools_WireExplorer
    face=cq.Workplane(obj=blank).faces('<Z').val()
    records=[]
    for wire in face.innerWires():
        circle=circle_of(wire)
        if circle:
            centre,radius=circle
            records.append(dict(kind='bore',x=centre.x,y=centre.y,radiusMm=radius))
    ordered=[];walk=BRepTools_WireExplorer(face.outerWire().wrapped)
    while walk.More():
        edge=cq.Edge(walk.Current());start=cq.Vertex(walk.CurrentVertex()).Center()
        ordered.append((edge,start,edge.geomType()))
        walk.Next()
    count=len(ordered)
    remaining={i for i,(_,_,kind) in enumerate(ordered) if kind=='CIRCLE'}
    while remaining:
        seed=max(remaining,key=lambda i:ordered[i][0].Length())
        edge=ordered[seed][0];centre=edge.arcCenter();radius=edge.radius()
        # A fitted callout is a reference. Bound radial error on the entire edges, including chord midpoints.
        allowed=min(.01,radius*.002)
        def error(i):
            edge,a,kind=ordered[i]
            if kind=='CIRCLE':
                return (edge.arcCenter()-centre).Length+abs(edge.radius()-radius)
            if kind!='LINE':return math.inf
            b=ordered[(i+1)%count][1];line=b-a
            t=max(0.,min(1.,(centre-a).dot(line)/max(line.dot(line),1e-24)))
            return max(abs((p-centre).Length-radius) for p in (a,b,a+line*t))
        run={seed};start=end=seed;worst=0.
        for side in (-1,1):
            while len(run)<count:
                i=((start if side==-1 else end)+side)%count
                deviation=error(i)
                if i in run or deviation>allowed:break
                run.add(i);worst=max(worst,deviation)
                if side==-1:start=i
                else:end=i
        remaining.difference_update(run)
        if len(run)>count-2 or sum(ordered[i][0].Length() for i in run)<=math.pi*radius:continue
        left,right=(start-1)%count,(end+1)%count
        if ordered[left][2]!='LINE' or ordered[right][2]!='LINE':continue
        a,b=ordered[start][1],ordered[right][1]
        l=(ordered[left][1]-a).normalized();r=(ordered[(right+1)%count][1]-b).normalized()
        separation=b-a
        if l.dot(r)<1-1e-8 or abs(separation.dot(l))>TOLERANCE or separation.Length<1e-5:continue
        # A convex nose with the same radius and neck has material at its center.
        if face.distance(cq.Vertex.makeVertex(*centre.toTuple()))<TOLERANCE:continue
        records.append(dict(kind='perimeter',x=centre.x,y=centre.y,radiusMm=radius,throatMm=separation.Length,
                            reference=worst>TOLERANCE,radialErrorBoundMm=worst))
    return records
