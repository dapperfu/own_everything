"""Measure a part's exact geometry for CNC milling: figures only, judged by process_rules (cnc).

Runs in the CAD Python (CadQuery 2.8 on OCP 7.9), on the solid in the part's own axes. What it measures:
- wallMm: material thickness, the length of a line from sample points on each face, inward along its normal, to the first
  face it meets, where that face and the starting one lie near parallel (OPPOSITE);
- cornerRadiusMm: internal corners a cutter meets along its axis. A concave edge counts as sharp (0) unless some side the
  part can be milled from sees it as a floor meeting a wall (a flat-ended cutter leaves that sharp); a concave rounded face
  counts by its radius when it stands along the cutter's axis, and not when a side cutter can shape it as a floor round.
  Inside an undercut a side cutter turns about its shaft: a corner running square to the shaft is left out (the cutter's
  profile shapes it, and the undercut figures judge it), and one running along the shaft counts like any other, sharp
  edge or round, since the turning head leaves its own radius there;
- cornerRatio: such a rounded corner's radius over its depth;
- pocketRatio and pocketDepthMm: each pocket, slot or notch floor's depth below its rim over the width between its walls;
- holeMm and holeRatio: drilled holes (concave cylinders round at least 300 degrees): diameter, and depth over diameter;
- unreachableMm2 and setups: surface no straight cutter reaches, from the part's six sides and its main faces' normals
  (a 3-axis machine with the part turned between setups) or from any side (5-axis), and that no side cutter reaches either
  (sealed, or reached only through an opening less than twice as wide as the surface lies behind it: too narrow for any
  side-cutter head long enough to reach it); and how many sides the 3-axis case needs;
- undercutMm2 and undercutRoom: surface no straight cutter reaches but a side cutter does (an undercut, such as a circlip
  seat cut inside a bore): its shaft along one of the 3-axis sides, standing where a straight line leaves the part, its head
  reaching in sideways. undercutRoom is the open width across the undercut's opening over its depth (how far the head
  reaches in), recorded up to ROOM_CAP;
- sizeMm: the part's size along its axes.

Places are given as points (at) and as the face or edge's number in the solid (ref)."""

import math

import numpy as np
from OCP.BRepAdaptor import BRepAdaptor_Curve, BRepAdaptor_Surface
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepClass import BRepClass_FaceClassifier
from OCP.BRepGProp import BRepGProp, BRepGProp_Face
from OCP.BRepOffset import BRepOffset_Analyse
from OCP.BRepTools import BRepTools
from OCP.Bnd import Bnd_Box
from OCP.ChFiDS import ChFiDS_Concave, ChFiDS_Convex
from OCP.GProp import GProp_GProps
from OCP.GeomAbs import GeomAbs_Cone, GeomAbs_Cylinder, GeomAbs_Plane
from OCP.IntCurvesFace import IntCurvesFace_ShapeIntersector
from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE, TopAbs_IN
from OCP.TopExp import TopExp
from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape, TopTools_IndexedMapOfShape
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Dir, gp_Lin, gp_Pnt, gp_Pnt2d, gp_Vec

VERSION = 2
WALL_CAP = 5.0          # thicker than this is never a thin wall (the strictest published minimum is 1.5 mm)
TRIALS = 16          # places tried across a side cutter's reach when the roof over a point slopes or steps
ROOM_CAP = 10.0          # room across an undercut's opening is recorded up to this many times the undercut's depth
OPPOSITE = -math.cos(math.radians(30))          # a line counts only where the face it reaches points back at its start, at most 30 degrees off
HOLE_SPAN = math.radians(300)          # a concave cylinder this far round is a drilled hole, not a corner
OFF = 0.005          # how far off a face a sight line starts, so it never grazes the face it starts on
ALIGNED = 0.995          # a normal this close to a direction faces it
SQUARE = 0.1          # a normal or an edge this close to square with a direction lies across it
FACETED = 20          # degrees: an inside edge turning less is a round drawn as facets (a 6 mm cutter leaves under 0.05 mm there)


def _vec(v):
    return np.array([v.X(), v.Y(), v.Z()], float)


class Solid:
    """The solid's faces and edges, numbered as OCP maps them, with exact rays against it."""

    def __init__(self, shape):
        self.shape = shape
        self.faces = TopTools_IndexedMapOfShape()
        TopExp.MapShapes_s(shape, TopAbs_FACE, self.faces)
        self.edge_faces = TopTools_IndexedDataMapOfShapeListOfShape()
        TopExp.MapShapesAndAncestors_s(shape, TopAbs_EDGE, TopAbs_FACE, self.edge_faces)
        self.rays = IntCurvesFace_ShapeIntersector()
        self.rays.Load(shape, 1e-7)
        box = Bnd_Box()
        BRepBndLib.AddOptimal_s(shape, box, False, False)
        x0, y0, z0, x1, y1, z1 = box.Get()
        self.lo, self.hi = np.array([x0, y0, z0]), np.array([x1, y1, z1])
        self.far = float(np.linalg.norm(self.hi - self.lo)) * 2 + 10

    def face(self, i):
        return TopoDS.Face_s(self.faces.FindKey(i))

    def normal(self, face, u, v):
        p, n = gp_Pnt(), gp_Vec()
        BRepGProp_Face(face).Normal(u, v, p, n)
        size = n.Magnitude()
        return _vec(p), (_vec(n) / size if size > 1e-12 else np.zeros(3))

    def cast(self, origin, direction, length=None, start=1e-4):
        """Hits along a ray, nearest first: [(distance, face number, normal there)]."""
        self.rays.Perform(gp_Lin(gp_Pnt(*map(float, origin)), gp_Dir(*map(float, direction))), start, length or self.far)
        hits = []
        for k in range(1, self.rays.NbPnt() + 1):
            face = self.rays.Face(k)
            hits.append((self.rays.WParameter(k), self.faces.FindIndex(face), self.normal(face, self.rays.UParameter(k), self.rays.VParameter(k))[1]))
        return sorted(hits, key=lambda h: h[0])

    def clear(self, origin, direction):
        """Whether a straight line leaves the part from origin along direction without meeting it."""
        self.rays.Perform(gp_Lin(gp_Pnt(*map(float, origin)), gp_Dir(*map(float, direction))), 1e-4, self.far)
        return self.rays.NbPnt() == 0


def _samples(solid, i, count):
    """Points on face i, on a grid of its own parameters, kept where they fall on the face: [(point, normal)]."""
    face = solid.face(i)
    u0, u1, v0, v1 = BRepTools.UVBounds_s(face)
    out = []
    for grid in (count, 2 * count + 1):          # a thin face may need a finer grid to land on it at all
        for a in range(grid):
            for b in range(grid):
                u, v = u0 + (a + 0.5) / grid * (u1 - u0), v0 + (b + 0.5) / grid * (v1 - v0)
                if BRepClass_FaceClassifier(face, gp_Pnt2d(u, v), 1e-7).State() == TopAbs_IN:
                    out.append(solid.normal(face, u, v))
        if out:
            break
    return out


def _directions(solid, info):
    """The sides a part may be milled from: its six sides, then the normals of its three largest flat faces off those
    (a part drawn turned in its own axes). And for 5-axis, many more: every flat face's normal, every hole's axis, and a
    spread of 98 directions."""
    three = [np.array(d, float) for d in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1))]
    flats = sorted((f for f in info.values() if f['kind'] == 'plane'), key=lambda f: -f['area'])

    def add(into, d):
        d = d / np.linalg.norm(d)
        if all(np.dot(d, e) < math.cos(math.radians(1)) for e in into):
            into.append(d)
    for f in flats[:3]:
        add(three, f['normal'])
    five = list(three)
    for f in flats:
        add(five, f['normal'])
    for f in info.values():
        if f['kind'] == 'cylinder':
            add(five, f['axis'])
            add(five, -f['axis'])
    golden = math.pi * (3 - math.sqrt(5))
    for k in range(98):          # a Fibonacci spread over the sphere
        z = 1 - 2 * (k + 0.5) / 98
        r = math.sqrt(1 - z * z)
        add(five, np.array([r * math.cos(golden * k), r * math.sin(golden * k), z]))
    return three, five


def _faces(solid):
    """Each face's kind, area, centre, normal (flat) or radius, axis and extent (cylinder), and sample points."""
    info = {}
    for i in range(1, solid.faces.Extent() + 1):
        face = solid.face(i)
        props = GProp_GProps()
        BRepGProp.SurfaceProperties_s(face, props)
        surface = BRepAdaptor_Surface(face)
        kind = surface.GetType()
        area = props.Mass()
        f = dict(area=area, centre=_vec(props.CentreOfMass()), kind='other')
        f['samples'] = _samples(solid, i, 3 if area < 25 else 5)
        if kind == GeomAbs_Plane and f['samples']:
            f.update(kind='plane', normal=f['samples'][0][1])
        elif kind == GeomAbs_Cylinder:
            c = surface.Cylinder()
            axis, origin = _vec(c.Axis().Direction()), _vec(c.Axis().Location())
            u0, u1, v0, v1 = BRepTools.UVBounds_s(face)
            concave = False
            if f['samples']:
                p, n = f['samples'][0]
                radial = (p - origin) - np.dot(p - origin, axis) * axis
                concave = bool(np.dot(n, radial) < 0)          # the normal points at the axis: material outside it
            f.update(kind='cylinder', radius=c.Radius(), axis=axis, origin=origin, span=u1 - u0, along=(v0, v1), concave=concave)
        elif kind == GeomAbs_Cone:
            c = surface.Cone()
            f.update(kind='cone', axis=_vec(c.Axis().Direction()), origin=_vec(c.Axis().Location()))
        info[i] = f
    return info


def _holes(info):
    """Concave cylinders grouped by axis line and radius; a group round at least HOLE_SPAN is a hole."""
    groups = {}
    for i, f in info.items():
        if f['kind'] != 'cylinder' or not f['concave']:
            continue
        a = f['axis'] * (1 if max(f['axis'], key=abs) > 0 else -1)
        o = f['origin'] - np.dot(f['origin'], a) * a
        key = (round(f['radius'], 4),) + tuple(np.round(a, 4)) + tuple(np.round(o, 3))
        groups.setdefault(key, []).append(i)
    holes = []
    for members in groups.values():
        if sum(info[i]['span'] for i in members) < HOLE_SPAN:
            continue
        f = info[members[0]]
        a = f['axis']
        ends = [np.dot(info[i]['origin'], a) + v for i in members for v in info[i]['along']]
        depth = max(ends) - min(ends)
        centre = f['origin'] + a * ((min(ends) + max(ends)) / 2 - np.dot(f['origin'], a))
        holes.append(dict(faces=members, diameter=2 * f['radius'], depth=depth, at=centre))
    return holes


def _reach(solid, info, three, five):
    """For each face's sample points: the 3-axis sides that see them along a straight line, whether any 5-axis side does, and
    for a point no 3-axis side sees, a side cutter's way to it (_sideways: (depth, room), or None when there is none)."""
    seen = {}
    for i, f in info.items():
        rows = []
        for p, n in f['samples']:
            start = p + n * OFF
            sides = frozenset(k for k, d in enumerate(three) if np.dot(n, d) >= -0.02 and solid.clear(start, d))
            any_side = bool(sides) or any(np.dot(n, d) >= -0.02 and solid.clear(start, d) for d in five)
            rows.append((sides, any_side, None if sides else _sideways(solid, p, n, three)))
        seen[i] = rows
    return seen


def _headings(d, n, sides):
    """The ways a side cutter's head may travel from a point to its shaft along d, square to the shaft and never into the
    surface at the point (normal n): straight back off the surface, along each of the part's own sides laid square to the
    shaft, and halfway between two such sides square to each other (round a curved end, the way out may be neither). The
    most direct come first; one within 10 degrees of a way already listed adds nothing."""
    laid = [w - np.dot(w, d) * d for w in [n, *sides]]
    laid = [w / np.linalg.norm(w) if np.linalg.norm(w) > SQUARE else None for w in laid]
    back, laid = laid[0], [w for w in laid[1:] if w is not None]
    halfway = [(u + v) / np.linalg.norm(u + v) for k, u in enumerate(laid) for v in laid[k + 1:] if abs(np.dot(u, v)) < SQUARE]
    kept = []
    for w in sorted(([back] if back is not None else []) + laid + halfway, key=lambda w: -float(np.dot(w, n))):
        if np.dot(w, n) >= -0.02 and all(np.dot(w, k) < math.cos(math.radians(10)) for k in kept):
            kept.append(w)
    return kept


def _opening(solid, start, s, d, lift, reach):
    """How far along s from start a shaft along d first stands clear of the part, within reach (None when it never does).

    Most undercuts open past a wall that runs along the shaft (a bore's wall, a T-slot's neck, a pocket's side). Then the
    material over the point, entered just past its roof (lift along d), ends along s exactly where the opening begins, and
    one ray finds it. Where the roof slopes or steps instead, TRIALS places spread over the rest of the reach are tried, and
    the gap between the last blocked one and the first clear one is halved six times."""
    blocked = 0.0
    over = solid.cast(start + d * lift, s, reach)
    if over and np.dot(over[0][2], s) > 0:          # the first face met is the material's far side: where the roof ends
        t = over[0][0] + 0.01
        if t < reach - OFF and solid.clear(start + s * t, d):
            return t
        blocked = min(t, reach - OFF)
    step = (reach - OFF - blocked) / TRIALS
    if step <= 0:
        return None
    for _ in range(TRIALS):
        t = blocked + step
        if solid.clear(start + s * t, d):
            break
        blocked = t
    else:
        return None
    for _ in range(6):
        middle = (blocked + t) / 2
        if solid.clear(start + s * middle, d):
            t = middle
        else:
            blocked = middle
    return t


def _sideways(solid, p, n, sides, shafts=None):
    """A side cutter's way to a point no straight line reaches (an undercut): its shaft along one of the shafts (the sides
    unless given), standing where a straight line along it leaves the part, its head travelling to the point square to the
    shaft (_headings). Returns (depth, room) for the way with the most room for its depth, or None when no side cutter gets
    there (a closed-in surface). depth: how far the head reaches in from where the shaft stands; room: the open width
    straight across the undercut's opening, just past its roof and on up to where the shaft leaves the part (the narrowest
    of three levels; inf when no wall is opposite). The search stops at a way with ROOM_CAP times its depth or more."""
    start = p + n * OFF
    corners = np.array([[x, y, z] for x in (solid.lo[0], solid.hi[0]) for y in (solid.lo[1], solid.hi[1]) for z in (solid.lo[2], solid.hi[2])])
    best = None
    for d in (sides if shafts is None else shafts):
        roof = solid.cast(start, d)
        if not roof:
            continue          # a straight line along d: no undercut from this side
        lift = roof[0][0] + 0.05          # just past the roof over the point
        top = float((corners @ d).max() - start @ d) - 0.05          # where a shaft along d leaves the part's box
        levels = [u for u in (lift, (lift + top) / 2, top) if u >= lift]
        for s in _headings(d, n, sides):
            ahead = solid.cast(start, s)
            inside = min(((solid.hi if c > 0 else solid.lo)[k] - start[k]) / c for k, c in enumerate(s) if abs(c) > 1e-9)
            depth = _opening(solid, start, s, d, lift, min(ahead[0][0] if ahead else math.inf, inside))          # the shaft stands in the part's box
            if depth is None:
                continue
            opening = start + s * depth
            room = min((solid.cast(opening + d * u, s) or [(math.inf,)])[0][0] for u in levels)
            ratio, held = room / depth, (best[1] / best[0] if best else -1.0)
            if ratio > held * 1.02 or ratio >= held / 1.02 and depth < best[0]:          # as much room, a shorter reach: straight in
                best = (depth, room)
            if room >= ROOM_CAP * depth:
                return best
    # a head reaching depth past the wall is more than twice that across, and it has to pass through the room: with less, no
    # side cutter gets in at all (a closed-in surface, like a sealed one)
    return best if best and best[1] > 2 * best[0] else None


def _edge_kinds(solid):
    """Which edges are concave (an inside corner) and which convex (a rim), by the angle between their faces."""
    analyse = BRepOffset_Analyse(solid.shape, 0.01)
    concave, convex = set(), set()
    for k in range(1, solid.edge_faces.Extent() + 1):
        kinds = {t.Type() for t in analyse.Type(TopoDS.Edge_s(solid.edge_faces.FindKey(k)))}
        if ChFiDS_Concave in kinds:
            concave.add(k)
        elif ChFiDS_Convex in kinds:
            convex.add(k)
    return concave, convex


def _square_to(directions, t):
    """The shafts along which a side cutter's profile can shape a corner running along t: those square to it. Along the shaft
    the turning head leaves its own radius instead, and that radius is more than the undercut's depth (the head reaches that
    far past its shaft)."""
    return [d for d in directions if abs(np.dot(t, d)) < SQUARE]


def _corners(solid, info, holes, directions, seen, concave):
    """Internal corners a cutter meets along its axis: sharp concave edges no side sees as a floor meeting a wall, and concave
    rounds standing along a side's axis that no side cutter can shape as a floor round. In an undercut, a corner the side
    cutter's profile shapes (one running square to its shaft) is left out; one running along every shaft that reaches it is
    kept."""
    hole_faces = {i for h in holes for i in h['faces']}
    sharp, rounds = [], []
    for k in sorted(concave):
        edge = TopoDS.Edge_s(solid.edge_faces.FindKey(k))
        faces = [TopoDS.Face_s(f) for f in solid.edge_faces.FindFromIndex(k)]
        if len(faces) != 2:
            continue
        a, b = (solid.faces.FindIndex(f) for f in faces)
        fa, fb = info[a], info[b]
        if {fa['kind'], fb['kind']} == {'cylinder', 'cone'} and np.allclose(np.abs(np.dot(fa['axis'], fb['axis'])), 1, atol=1e-6):
            continue          # a drill's point at the bottom of its hole
        curve = BRepAdaptor_Curve(edge)
        t0, t1 = curve.FirstParameter(), curve.LastParameter()
        points = []
        for s in (0.25, 0.5, 0.75):
            p, tangent = gp_Pnt(), gp_Vec()
            curve.D1(t0 + s * (t1 - t0), p, tangent)
            points.append((_vec(p), _vec(tangent) / max(tangent.Magnitude(), 1e-12)))

        def floor_meets_wall(p, t):
            na, nb = _normal_at(solid, faces[0], p), _normal_at(solid, faces[1], p)
            if na is None or nb is None:
                return False
            gap = na + nb
            gap = gap / (np.linalg.norm(gap) or 1.0)
            for d in directions:
                if abs(np.dot(t, d)) > SQUARE:
                    continue
                if not (np.dot(na, d) > ALIGNED and abs(np.dot(nb, d)) < SQUARE or np.dot(nb, d) > ALIGNED and abs(np.dot(na, d)) < SQUARE):
                    continue
                if solid.clear(p + gap * 0.05, d):
                    return True
            return False

        def in_undercut(p, t):          # no straight line reaches the corner; a side cutter whose profile shapes it does
            na, nb = _normal_at(solid, faces[0], p), _normal_at(solid, faces[1], p)
            if na is None or nb is None:
                return False
            gap = (na + nb) / (np.linalg.norm(na + nb) or 1.0)
            near = p + gap * 0.05
            if any(np.dot(gap, d) >= -0.02 and solid.clear(near, d) for d in directions):
                return False
            shafts = _square_to(directions, t)
            return bool(shafts) and _sideways(solid, near, gap, directions, shafts) is not None
        na, nb = (_normal_at(solid, face, points[1][0]) for face in faces)
        if na is not None and nb is not None and np.dot(na, nb) > math.cos(math.radians(FACETED)):
            continue          # a shallow turn (a round drawn as facets): a round cutter leaves next to nothing there
        if all(floor_meets_wall(p, t) or in_undercut(p, t) for p, t in points):
            continue
        sharp.append(dict(value=0.0, depth=round(_length(curve), 4), at=[round(float(c), 4) for c in points[1][0]], ref=f'edge {k}'))
    for i, f in info.items():
        if f['kind'] != 'cylinder' or not f['concave'] or i in hole_faces or not f['samples']:
            continue
        a = f['axis']
        whole = [k for k in range(len(directions)) if all(k in sides for sides, *_ in seen[i])]          # sides that see all of it
        if any(abs(np.dot(a, directions[k])) < SQUARE for k in whole):
            continue          # a floor round: a cutter across its axis (ball or corner-rounded) shapes it
        if not any(sides for sides, *_ in seen[i]) and all(way for *_, way in seen[i]):          # all of it inside an undercut
            shafts = _square_to(directions, a)
            if shafts and all(_sideways(solid, p, n, directions, shafts) for p, n in f['samples']):
                continue          # the side cutter's profile shapes it
        elif not any(abs(np.dot(a, directions[k])) > ALIGNED for k in whole):
            continue          # not reached along its axis: the reach figure names it
        depth = abs(f['along'][1] - f['along'][0])
        p = f['samples'][len(f['samples']) // 2][0]
        rounds.append(dict(value=round(f['radius'], 4), depth=round(depth, 4), at=[round(float(c), 4) for c in p], ref=f'face {i}'))
    return sharp, rounds


def _length(curve):
    from OCP.GCPnts import GCPnts_AbscissaPoint
    return float(GCPnts_AbscissaPoint.Length_s(curve))


def _normal_at(solid, face, point):
    """The face's outward normal at the point on it nearest to the given one."""
    from OCP.BRep import BRep_Tool
    from OCP.GeomAPI import GeomAPI_ProjectPointOnSurf
    projection = GeomAPI_ProjectPointOnSurf(gp_Pnt(*map(float, point)), BRep_Tool.Surface_s(face))
    if not projection.NbPoints():
        return None
    u, v = projection.LowerDistanceParameters()
    return solid.normal(face, u, v)[1]


def _pockets(solid, info, holes, directions, seen, convex):
    """Floors seen from the side they face, with walls rising from them (through concave or smooth edges, never over a
    rim's convex one) and walls on both sides across them: their depth and their width (the narrowest width at half depth
    between walls on opposite sides). A step open to the outside is no pocket."""
    hole_faces = {i for h in holes for i in h['faces']}
    neighbours = {}
    for k in range(1, solid.edge_faces.Extent() + 1):
        if k in convex:
            continue
        faces = [solid.faces.FindIndex(f) for f in solid.edge_faces.FindFromIndex(k)]
        for a in faces:
            neighbours.setdefault(a, set()).update(b for b in faces if b != a)
    found = []
    for i, f in info.items():
        if f['kind'] != 'plane' or not f['samples']:
            continue
        side = next((k for k, d in enumerate(directions) if np.dot(f['normal'], d) > ALIGNED), None)
        if side is None or sum(side in sides for sides, *_ in seen[i]) * 2 < len(seen[i]):
            continue          # facing no side, or hidden from the side it faces: no floor a cutter works on
        d = directions[side]
        floor = float(np.dot(f['centre'], d))
        walls, frontier = set(), {i}
        for _ in range(2):          # the walls beside the floor, through a floor round if there is one
            frontier = {b for a in frontier for b in neighbours.get(a, ()) if b not in walls and b != i and _is_wall(info[b], d)}
            walls |= frontier
        if not walls or walls <= hole_faces:
            continue          # no walls, or a hole's bottom
        rim = max(_top(solid.face(w), d) for w in walls)
        depth = rim - floor
        if depth < 0.5:
            continue
        across = np.cross(d, [1.0, 0, 0] if abs(d[0]) < 0.9 else [0, 1.0, 0])
        across /= np.linalg.norm(across)
        other = np.cross(d, across)
        enclosed, room = False, 0.0
        for p, _ in f['samples']:
            q = p + d * (depth / 2)
            nearest = math.inf
            for angle in range(0, 180, 30):
                r = math.radians(angle)
                w = across * math.cos(r) + other * math.sin(r)
                ends = [solid.cast(q, s * w) for s in (1.0, -1.0)]
                enclosed |= bool(ends[0] and ends[1])          # walls on both sides of some line across: no open step
                nearest = min([nearest] + [e[0][0] for e in ends if e])
            if math.isfinite(nearest):
                room = max(room, nearest)
        if not enclosed or not room:
            continue
        width = 2 * room          # the largest cutter that fits: the widest circle between the walls at half depth
        found.append(dict(depth=round(depth, 4), width=round(width, 4), at=[round(float(c), 4) for c in f['centre']], ref=f'face {i}'))
    return found


def _is_wall(f, d):
    if f['kind'] == 'plane':
        return abs(np.dot(f['normal'], d)) < 0.9
    if f['kind'] == 'cylinder':
        return abs(np.dot(f['axis'], d)) > 0.9 or abs(np.dot(f['axis'], d)) < 0.1
    return True


def _top(face, d):
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(face, box, False, False)
    x0, y0, z0, x1, y1, z1 = box.Get()
    corners = np.array([[x, y, z] for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)])
    return float((corners @ d).max())


def _walls(solid, info):
    """Thickness from every face's sample points to the face opposite, along the normal."""
    items = []
    for i, f in info.items():
        for p, n in f['samples']:
            hits = solid.cast(p, -n, WALL_CAP)
            if hits and np.dot(hits[0][2], n) < OPPOSITE:
                items.append(dict(value=round(hits[0][0], 4), at=[round(float(c), 4) for c in p], ref=f'face {i}'))
    items.sort(key=lambda x: x['value'])
    kept = []
    for item in items:          # one place per wall: at least a millimetre between the places listed
        if all(np.linalg.norm(np.subtract(item['at'], k['at'])) >= 1.0 for k in kept):
            kept.append(item)
        if len(kept) >= 40:
            break
    return kept


def _figure(items, key='value', extreme=min):
    return dict(value=extreme(i[key] for i in items) if items else None, items=items, tolerance=1e-4)


def _point(p):
    return [round(float(c), 4) for c in p]


def measure_shape(shape):
    """Figures of one solid (an OCP shape), in its own axes. Returns {kind, version, figures, unmeasured, notes}."""
    solid = Solid(shape)
    info = _faces(solid)
    three, five = _directions(solid, info)
    holes = _holes(info)
    seen = _reach(solid, info, three, five)
    concave, convex = _edge_kinds(solid)
    sharp, rounds = _corners(solid, info, holes, three, seen, concave)
    pockets = _pockets(solid, info, holes, three, seen, convex)
    figures = {}
    figures['sizeMm'] = dict(value=[round(float(x), 4) for x in solid.hi - solid.lo], at=[round(float(c), 4) for c in (solid.lo + solid.hi) / 2],
                             tolerance=1e-4)
    figures['wallMm'] = _figure(_walls(solid, info))
    figures['cornerRadiusMm'] = _figure(sharp + rounds)
    figures['cornerRatio'] = _figure([dict(r, value=round(r['value'] / r['depth'], 4)) for r in rounds if r['depth'] > 0])
    figures['pocketRatio'] = _figure([dict(p, value=round(p['depth'] / p['width'], 4)) for p in pockets if p['width'] > 0], extreme=max)
    figures['pocketDepthMm'] = _figure([dict(p, value=p['depth']) for p in pockets], extreme=max)
    hole_items = [dict(value=round(h['diameter'], 4), depth=round(h['depth'], 4), at=[round(float(c), 4) for c in h['at']],
                       ref='face ' + str(h['faces'][0])) for h in holes]
    figures['holeMm'] = _figure(hole_items)
    figures['holeRatio'] = _figure([dict(h, value=round(float(h['depth'] / h['value']), 4)) for h in hole_items], extreme=max)
    closed, under, room = {}, {}, {}
    for axes, pick in (('3', 0), ('5', 1)):
        shut, cut, space = [], [], []
        for i, rows in seen.items():
            missed = [(p, row[2]) for (p, _), row in zip(info[i]['samples'], rows) if not row[pick]]
            if not rows or not missed:
                continue
            share = info[i]['area'] / len(rows)
            nowhere = [p for p, way in missed if way is None]
            ways = [(p, way) for p, way in missed if way is not None]
            if nowhere:
                shut.append(dict(value=round(share * len(nowhere), 4), at=_point(nowhere[0]), ref=f'face {i}'))
            if ways:
                p, (depth, _) = max(ways, key=lambda w: w[1][0])          # the face's deepest place
                cut.append(dict(value=round(share * len(ways), 4), depth=round(depth, 4), at=_point(p), ref=f'face {i}'))
                p, (depth, width) = min(ways, key=lambda w: w[1][1] / w[1][0])          # and its tightest
                ratio = min(width / depth, ROOM_CAP)
                space.append(dict(value=round(ratio, 4), tol=round(ratio * 0.02, 4), depth=round(depth, 4),
                                  room=round(width, 4) if math.isfinite(width) else None, at=_point(p), ref=f'face {i}'))
        closed[axes] = dict(value=round(sum(x['value'] for x in shut), 4), items=sorted(shut, key=lambda x: -x['value']), tolerance=1e-6)
        under[axes] = dict(value=round(sum(x['value'] for x in cut), 4), items=sorted(cut, key=lambda x: -x['value']), tolerance=1e-6)
        room[axes] = _figure(sorted(space, key=lambda x: x['value']))
    figures['unreachableMm2'] = dict(byAxes=closed)
    figures['undercutMm2'] = dict(byAxes=under)
    figures['undercutRoom'] = dict(byAxes=room)
    figures['setups'] = dict(byAxes={'3': dict(value=_setups(seen), tolerance=0), '5': dict(applies=False)})
    unmeasured = {}
    if any(not f['samples'] for f in info.values()):
        notes = [f'{sum(not f["samples"] for f in info.values())} faces too small to sample']
    else:
        notes = []
    notes.append(f'{len(info)} faces, {sum(len(f["samples"]) for f in info.values())} sample points, {len(three)} sides for 3-axis')
    return dict(kind='brep', version=VERSION, figures=figures, unmeasured=unmeasured, notes=notes)


def _setups(seen):
    """Sides to clamp for the 3-axis case: take the side that sees the most points not yet covered, again until every point
    some side sees is covered; returns how many sides that took."""
    wanted = [sides for rows in seen.values() for sides, *_ in rows if sides]
    count, covered = 0, [False] * len(wanted)
    while not all(covered):
        tally = {}
        for k, sides in enumerate(wanted):
            if not covered[k]:
                for s in sides:
                    tally[s] = tally.get(s, 0) + 1
        best = max(tally, key=tally.get)
        covered = [c or best in sides for c, sides in zip(covered, wanted)]
        count += 1
    return count


def measure(features):
    """Build a component's solid from its resolved features (feature_cad, in its own axes) and measure it."""
    import feature_cad
    solid, _ = feature_cad.build(features)
    if solid is None:
        raise ValueError('The component has no solid.')
    solid = solid.clean()
    if len(solid.Solids()) != 1:
        raise ValueError('The features make more than one solid.')
    return measure_shape(solid.Solids()[0].wrapped)
