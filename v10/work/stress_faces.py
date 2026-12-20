"""Name a part's faces for stress studies: by number, by side, or by a query that must match an exact count.

Face numbers follow the CAD kernel's face order for the finished solid (1 is the first) and change when
the part is edited, so a study records the revision its numbers belong to; a query (surface type, outward normal or axis, a point the face passes through, its centre, area,
radius) says what was meant and is checked against the count it must match. Positions, normals and axes are
in the part's own coordinates, as it was modelled."""
import math

import cadquery as cq
import numpy as np
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepGProp import BRepGProp_Face
from OCP.gp import gp_Pnt, gp_Vec

SURFACES = {'PLANE': 'plane', 'CYLINDER': 'cylinder', 'CONE': 'cone', 'SPHERE': 'sphere', 'TORUS': 'torus',
            'BEZIER': 'bezier', 'BSPLINE': 'bspline', 'REVOLUTION': 'revolution', 'EXTRUSION': 'extrusion', 'OFFSET': 'offset'}
SIDES = {'+X': (1, 0, 0), '-X': (-1, 0, 0), '+Y': (0, 1, 0), '-Y': (0, -1, 0), '+Z': (0, 0, 1), '-Z': (0, 0, -1)}
QUERY = {'surface', 'normal', 'axis', 'through', 'centre', 'areaMm2', 'radiusMm', 'count', 'toleranceMm', 'angleDeg'}
SELECTOR = {'part', 'face', 'side'} | QUERY


def _vector(value, label, unit=False):
    if not isinstance(value, list) or len(value) != 3 or any(type(x) not in (int, float) or not math.isfinite(x) for x in value):
        raise ValueError(f'{label} needs three finite numbers.')
    v = np.asarray(value, dtype=float)
    if unit:
        length = np.linalg.norm(v)
        if length < 1e-12:
            raise ValueError(f'{label} must not be zero.')
        v = v / length
    return v


def _round(v, digits=6):
    return [round(float(x), digits) + 0. for x in v]


def describe(face, number):
    """What a face is, in the part's coordinates: the row a face listing shows and a query reads."""
    kind = SURFACES.get(face.geomType(), 'other')
    row = dict(face=number, surface=kind, areaMm2=round(face.Area(), 6), centreMm=_round(face.Center().toTuple()))
    u0, u1, v0, v1 = face._uvBounds()
    point, normal = gp_Pnt(), gp_Vec()
    BRepGProp_Face(face.wrapped).Normal((u0 + u1) / 2, (v0 + v1) / 2, point, normal)
    if kind == 'plane':
        row['normal'] = _round(np.asarray(normal.Coord()) / normal.Magnitude())
    adaptor = BRepAdaptor_Surface(face.wrapped)
    if kind in ('cylinder', 'cone'):
        geometry = adaptor.Cylinder() if kind == 'cylinder' else adaptor.Cone()
        axis = geometry.Axis()
        direction = np.asarray(axis.Direction().Coord())
        origin = np.asarray(axis.Location().Coord())
        row['axis'] = _round(direction)
        row['axisPointMm'] = _round(origin)
        p = np.asarray(point.Coord())
        radial = p - origin - np.dot(p - origin, direction) * direction
        if kind == 'cylinder':
            row['radiusMm'] = round(geometry.Radius(), 6)
        else:
            row['halfAngleDeg'] = round(math.degrees(geometry.SemiAngle()), 6)
        row['bore'] = bool(np.dot(np.asarray(normal.Coord()), radial) < 0)          # material outside it: a hole
    elif kind == 'sphere':
        row['radiusMm'] = round(adaptor.Sphere().Radius(), 6)
    b = face.BoundingBox()
    row['boundsMm'] = [_round((b.xmin, b.ymin, b.zmin)), _round((b.xmax, b.ymax, b.zmax))]
    return row


def table(shape):
    """Every face of a part, numbered from 1."""
    return [describe(face, i) for i, face in enumerate(shape.Faces(), 1)]


def _distance(face, point):
    return face.distance(cq.Vertex.makeVertex(*map(float, point)))


def _on_side(shape, faces, side):
    n = np.asarray(SIDES[side], dtype=float)
    b = shape.BoundingBox()
    extreme = max(np.dot(n, (x, y, z)) for x in (b.xmin, b.xmax) for y in (b.ymin, b.ymax) for z in (b.zmin, b.zmax))
    return [i for i, f in enumerate(faces, 1) if f.geomType() == 'PLANE' and np.dot(f.normalAt().toTuple(), n) > .999999
            and abs(np.dot(f.Center().toTuple(), n) - extreme) < .00025]


def _matches(face, row, query):
    tol = query.get('toleranceMm', .01)
    cos = math.cos(math.radians(query.get('angleDeg', 1.)))
    if 'surface' in query and row['surface'] != query['surface']:
        return False
    if 'normal' in query and ('normal' not in row or np.dot(row['normal'], query['normal']) < cos):
        return False
    if 'axis' in query and ('axis' not in row or abs(np.dot(row['axis'], query['axis'])) < cos):
        return False
    if 'radiusMm' in query and abs(row.get('radiusMm', -1e9) - query['radiusMm']) > tol:
        return False
    if 'areaMm2' in query and abs(row['areaMm2'] - query['areaMm2']) > max(.005 * query['areaMm2'], tol * tol):
        return False
    if 'centre' in query and np.linalg.norm(np.asarray(row['centreMm']) - query['centre']) > tol:
        return False
    if 'through' in query and _distance(face, query['through']) > tol:
        return False
    return True


def checked(selector, parts):
    """A selector as the study saves it, with its numbers checked; raises with the allowed keys named."""
    if not isinstance(selector, dict) or 'part' not in selector:
        raise ValueError('A face selector is an object with part and face (a number or a list), side (+X..-Z) or a query.')
    extra = set(selector) - SELECTOR
    if extra:
        raise ValueError('Unknown face selector keys: ' + ', '.join(sorted(extra)) + '. Supported: ' + ', '.join(sorted(SELECTOR)) + '.')
    if selector['part'] not in parts:
        raise ValueError('A face selector names part ' + repr(selector['part'])[:60] + ', which is not in the study.')
    ways = [k for k in ('face', 'side') if k in selector] + (['query'] if set(selector) & (QUERY - {'count', 'toleranceMm', 'angleDeg'}) else [])
    if len(ways) != 1:
        raise ValueError('Select faces one way per selector: face numbers, a side, or a query (surface, normal, axis, through, centre, areaMm2, radiusMm).')
    out = dict(part=selector['part'])
    if 'face' in selector:
        numbers = selector['face'] if isinstance(selector['face'], list) else [selector['face']]
        if not numbers or any(type(n) is not int or n < 1 for n in numbers) or len(set(numbers)) != len(numbers):
            raise ValueError('face takes face numbers from 1 (as the face listing shows), each once.')
        out['face'] = numbers
    elif 'side' in selector:
        if selector['side'] not in SIDES:
            raise ValueError('side is one of +X, -X, +Y, -Y, +Z, -Z (the part\'s outermost flat faces that way).')
        out['side'] = selector['side']
    else:
        for key in ('normal', 'axis'):
            if key in selector:
                out[key] = _vector(selector[key], key, unit=True).tolist()
        for key in ('through', 'centre'):
            if key in selector:
                out[key] = _vector(selector[key], key).tolist()
        if 'surface' in selector:
            if selector['surface'] not in set(SURFACES.values()) | {'other'}:
                raise ValueError('surface is one of ' + ', '.join(sorted(set(SURFACES.values()) | {'other'})) + '.')
            out['surface'] = selector['surface']
        for key in ('areaMm2', 'radiusMm'):
            if key in selector:
                value = selector[key]
                if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
                    raise ValueError(f'{key} must be a positive number.')
                out[key] = float(value)
    count = selector.get('count', 1)
    if type(count) is not int or not 1 <= count <= 500:
        raise ValueError('count is how many faces the selector must match: a whole number from 1.')
    if 'count' in selector or 'face' not in out:
        out['count'] = count
    for key, default, high in (('toleranceMm', .01, 5.), ('angleDeg', 1., 45.)):
        if key in selector:
            value = selector[key]
            if type(value) not in (int, float) or not math.isfinite(value) or not 0 < value <= high:
                raise ValueError(f'{key} must be a positive number up to {high:g}.')
            out[key] = float(value)
    return out


def select(shape, selector):
    """Face numbers a checked selector picks on a part's own solid, and what they are."""
    faces = shape.Faces()
    if 'face' in selector:
        missing = [n for n in selector['face'] if n > len(faces)]
        if missing:
            raise ValueError(f"Part {selector['part']} has {len(faces)} faces; there is no face {missing[0]}.")
        chosen = list(selector['face'])
    elif 'side' in selector:
        chosen = _on_side(shape, faces, selector['side'])
    else:
        rows = table(shape)
        chosen = [row['face'] for row, face in zip(rows, faces) if _matches(face, row, selector)]
    rows = [describe(faces[n - 1], n) for n in chosen]
    wanted = selector.get('count')
    if wanted is not None and len(chosen) != wanted:
        shown = '; '.join(_short(r) for r in rows[:6]) or 'none'
        raise ValueError(f"The selector {_selector_text(selector)} matches {len(chosen)} face(s) of part {selector['part']}, "
                         f"not {wanted}: {shown}. List the part's faces to pick by number, or narrow the query.")
    return chosen, rows


def _short(row):
    text = f"face {row['face']} {row['surface']} {row['areaMm2']:.6g} mm2 at {row['centreMm']}"
    if 'normal' in row:
        text += f" normal {row['normal']}"
    if 'radiusMm' in row:
        text += f" radius {row['radiusMm']:g}"
    return text


def _selector_text(selector):
    return '{' + ', '.join(f'{k}: {v}' for k, v in selector.items() if k != 'part') + '}'


def outline(shape, numbers, frame):
    """The faces' boundary loops in assembly coordinates, for the page's outline of a load or support."""
    rotation, origin = frame[:3, :3], frame[:3, 3]
    faces = shape.Faces()
    rings = []
    for n in numbers:
        for wire in faces[n - 1].Wires():
            points, _ = wire.sample(.03)
            if len(points) >= 3:
                rings.append((np.array([p.toTuple() for p in points]) @ rotation.T + origin).round(7).tolist())
    return rings


def normals(shape, number, points):
    """Outward normals of one face at points lying on it (part coordinates)."""
    face = shape.Faces()[number - 1]
    if face.geomType() == 'PLANE':
        n = np.asarray(face.normalAt().toTuple())
        return np.repeat(n[None, :], len(points), axis=0)
    return np.array([face.normalAt(cq.Vector(*map(float, p))).toTuple() for p in points])


def match_surfaces(bonded, shapes, frames):
    """For each meshed outside surface, the face of its part it lies on: (part index, face number) or None.

    Three of the surface's mesh triangles are taken back into the part's coordinates and the face nearest to
    all three is the match; a surface no face lies under (beyond the bond tolerance and the curve of an
    element) stops the study, since its loads or supports could land on the wrong face."""
    faces = [shape.Faces() for shape in shapes]
    boxes = []
    for part_faces in faces:
        rows = []
        for f in part_faces:
            b = f.BoundingBox()
            rows.append((np.array([b.xmin, b.ymin, b.zmin]), np.array([b.xmax, b.ymax, b.zmax])))
        boxes.append(rows)
    found = {}
    for s in bonded.surfaces:
        if s['bond']:
            continue
        i = s['parts'][0]
        frame = np.asarray(frames[i])
        rotation, origin = frame[:3, :3], frame[:3, 3]
        probes = (s['probes'] - origin) @ rotation
        # A fused gap moves a surface by up to the bond tolerance; a curved element's centre is off its
        # face by far less than 1 % of its size.
        limit = 2 * bonded.tolerance + .01 * bonded.sizes[bonded.keys[i]] + .001
        best = None
        for n, (lo, hi) in enumerate(boxes[i], 1):
            if (probes < lo - limit).any() or (probes > hi + limit).any():
                continue
            far = max(_distance(faces[i][n - 1], p) for p in probes)
            if best is None or far < best[0]:
                best = (far, n)
        if best is None or best[0] > limit:
            raise ValueError(f'A meshed surface of part {bonded.keys[i]} lies on none of its CAD faces '
                             f'(nearest {"none" if best is None else f"{best[0]:.3g} mm"}); the study cannot place its loads safely.')
        found[s['tag']] = (i, best[1])
    return found
