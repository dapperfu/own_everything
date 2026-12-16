"""Coordinates and dimensioned open slots from a planar fabrication DXF, in its WCS."""
from dataclasses import dataclass
import math
from shapely.geometry import Polygon

import numpy as np
from ezdxf.path import make_path
from shapely.geometry import LineString, Point
from shapely.ops import polygonize


@dataclass
class Element:
    kind: str
    xy: np.ndarray
    start: tuple
    end: tuple
    center: tuple = ()
    radius: float = 0
    direction: str = ''
    parameters: tuple = ()


def drawing_entities(model):
    """Expand block instances so their transformed cut and bend geometry is dimensioned."""
    for entity in model:
        kind=entity.dxftype()
        if kind=='INSERT':
            inserts=entity.multi_insert() if entity.mcount>1 else (entity,)
            for insert in inserts:
                def unsupported(child,reason):
                    raise ValueError(f'Cannot dimension {child.dxftype()} in block {insert.dxf.name}: {reason}')
                yield from drawing_entities(insert.virtual_entities(skipped_entity_callback=unsupported))
        elif kind in ('LINE','ARC','CIRCLE','LWPOLYLINE','POLYLINE','ELLIPSE','SPLINE','TEXT'):
            yield entity
        elif kind not in ('MTEXT','DIMENSION','LEADER','MULTILEADER','POINT','HATCH','ATTRIB','ATTDEF') and not entity.dxf.layer.upper().startswith('NOTES'):
            raise ValueError(f'Cannot dimension DXF {kind} on layer {entity.dxf.layer}.')


def elements(model):
    for entity in model:
        if entity.dxftype()=='TEXT' or entity.dxf.layer.upper().startswith(('BEND','NOTES')):
            continue
        edges = entity.virtual_entities() if entity.dxftype() in ('LWPOLYLINE', 'POLYLINE') else [entity]
        for edge in edges:
            kind = edge.dxftype()
            xy = np.array([(p.x, p.y) for p in make_path(edge).flattening(.015)])
            if len(xy) < 2:
                continue
            start, end = tuple(xy[0]), tuple(xy[-1])
            if kind in ('ARC', 'CIRCLE'):
                center = edge.ocs().to_wcs(edge.dxf.center)
                if kind == 'ARC':
                    start, end = tuple(edge.start_point)[:2], tuple(edge.end_point)[:2]
                yield Element(kind, xy, start, end, (center.x, center.y), edge.dxf.radius,
                              'CCW' if edge.dxf.extrusion.z > 0 else 'CW')
            elif kind == 'ELLIPSE':
                d=edge.dxf
                params=(('Centre XY', d.center.x, d.center.y), ('Major semiaxis vector XY', d.major_axis.x, d.major_axis.y),
                        ('Minor / major ratio',d.ratio), ('Start / end parameters (rad)',d.start_param,d.end_param),
                        ('Plane normal Z',d.extrusion.z))
                yield Element(kind,xy,start,end,parameters=params)
            elif kind == 'SPLINE':
                spline=edge.construction_tool()
                params=[('Degree',spline.degree),('Closed flag',int(edge.closed))]
                params.extend(('Knot '+str(i),v) for i,v in enumerate(spline.knots(),1))
                weights=spline.weights()
                params.extend(('Control '+str(i)+' XY, weight',v.x,v.y,weights[i-1] if len(weights) else 1.)
                              for i,v in enumerate(spline.control_points,1))
                yield Element(kind,xy,start,end,parameters=tuple(params))
            else:
                yield Element(kind, xy, start, end)


def open_slots(edges):
    """Report measurable U-notches with two straight flanks and a flat floor.

    Use the connected outer wire to exclude internal pockets, and intersect the
    centreline to establish the actual first wall beyond each open mouth.
    """
    rings = list(polygonize(LineString(np.round(e.xy, 5)) for e in edges))
    if not rings:
        return []
    boundary = max(rings, key=lambda p: p.area).exterior
    material=Polygon(boundary)
    lines = [e for e in edges if e.kind == 'LINE' and
             boundary.distance(Point((e.xy[0]+e.xy[-1])/2)) < .0001]
    result = []
    for i, first in enumerate(lines):
        for mouth, back in [(first.xy[0], first.xy[-1]), (first.xy[-1], first.xy[0])]:
            length = np.linalg.norm(back-mouth)
            if length < .001:
                continue
            inward = (back-mouth)/length
            for other in lines[i+1:]:
                ends = sorted((other.xy[0], other.xy[-1]), key=lambda pt: (pt-mouth)@inward)
                across = ends[0]-mouth
                width = np.linalg.norm(across)
                if width <= .001 or abs(across@inward) > .0001:
                    continue
                if np.linalg.norm(ends[1]-back-across) > .0001:
                    continue
                middle = (mouth+ends[0])/2
                cut = LineString([middle-inward*.001, middle+inward*(length+width)])
                hits = cut.intersection(boundary)
                points = [hits] if hits.geom_type == 'Point' else list(getattr(hits,'geoms',()))
                depths = [(np.array(pt.coords[0])-middle)@inward for pt in points if pt.geom_type == 'Point']
                if not depths or min(depths) < length-.0001:
                    continue
                floor = middle + inward*min(depths)
                if not any(abs((e.xy[-1]-e.xy[0])@inward) < .0001 and
                           LineString([e.start,e.end]).distance(Point(floor)) < .0001 for e in lines):
                    continue
                # A notch has air between its walls. A protruding tab has material.
                opening=Polygon([mouth,ends[0],ends[1],back]).buffer(-.0001)
                if opening.is_empty or material.intersects(opening):
                    continue
                result.append((mouth, ends[0], floor, width, min(depths),
                               math.degrees(math.atan2(inward[1],inward[0]))%360))
    return result


def definition(edge, number):
    def point(p):
        return '('+', '.join(number(v) for v in p)+')'
    if edge.kind == 'CIRCLE':
        return 'Ø'+number(edge.radius*2)
    if edge.kind == 'ARC':
        return 'R'+number(edge.radius)+'  '+point(edge.start)+' to '+point(edge.end)+' '+edge.direction
    if edge.kind == 'LINE':
        return 'To '+point(edge.end)
    return 'To '+point(edge.end)+' · see curve definition'
