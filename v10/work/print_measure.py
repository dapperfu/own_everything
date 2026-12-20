"""Measure a part's mesh for 3D printing: figures only, judged by process_rules (printing).

What it measures, in millimetres in the mesh's own axes:
- wallMm: the thickness of material that is thin in one direction (a wall, a fin);
- featureMm: material thin in two directions (a pin, a post, a small detail): its size across;
- holeMm: an opening narrow in two directions within one body (a hole, a short slot): its size across;
- clearanceMm: the gap between separate bodies of the mesh (parts printed in place that must not fuse);
- voids: cavities closed on every side (powder or resin stays inside);
- escapeMm: for cavities that do open to the outside, how wide their way out is;
- overhangDeg and bridgeMm, for each of the six sides the part may lie on: downward surfaces by their angle from level, and
  the span of each flat downward area held up on more than one side (a bridge);
- sizeMm: the part's size along its axes.

Each thickness or gap is the length of a ray cast along the surface normal, inward through the material for walls and
features, outward across empty space for holes and clearances: one ray starts at every triangle's centre, more at points
scattered at random, about one per 4 square millimetres (SPACING). A thin spot is a feature rather than a wall when it is
also narrow across its long direction (KAPPA); an opening likewise is a hole rather than a slot. Each value carries its own
uncertainty: a stored mesh is faceted, so a curved surface lies up to a facet's sagitta away from the true one, and a value
within that of a limit decides nothing.
Rays are traced by RayProbe below: the mesh is split into short triangles indexed by their centres, so a short ray only
tests the few that lie near it. Inside and outside need a closed mesh: an open one leaves those figures unmeasured (not_checked).
Runs in the CAD Python (numpy, scipy, trimesh, shapely)."""

import itertools
import math

import numpy as np
from scipy import ndimage
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components
from scipy.spatial import cKDTree
import shapely
from shapely.geometry import MultiLineString, Polygon
import trimesh

VERSION = 1
THIN = 2.5          # walls, features, holes and gaps wider than this are not listed: every published minimum is at most 2 mm
KAPPA = 3.0          # a thin spot is a feature (a gap a hole) when it is no wider across than 3 times its thickness
SPAN = 3 * THIN          # how far a ray looks across a thin spot to tell a wall from a feature
TOLERANCE = 0.002          # stored meshes keep their points to 0.001 mm
CREASE = 0.35          # radians: a smaller bend between neighbouring triangles is a curved surface's faceting, not an edge
OPPOSITE = -math.cos(math.radians(30))          # a ray counts only where the surface it reaches points back at its start, at most
                                                 # 30 degrees off; a sharper wedge is a knife edge, which no published minimum covers
SPACING = 2.0          # extra sample points, about one per 4 square millimetres, on top of one per triangle
MAX_EXTRA = 15000
EDGE = 2.0          # rays test triangles split to this edge: long enough to keep a ray's candidates few
MAX_FACES = 200000          # a finer mesh is not measured for thin spots (its figures say so)
ESCAPE_TESTS = (1.0, 2.0, 3.5, 4.0, 5.0)          # ball sizes tried in cavities; they include the published escape-hole minima
MAX_VOXELS = 6e6
FACES = ('-Z', '+Z', '-X', '+X', '-Y', '+Y')          # the side that lies on the bed, named as the bed planner names it
SELF_SUPPORTING = 45.0          # degrees from level: a downward surface at least this steep holds up what is printed on it
CHUNK = 4000


EDGE_SLACK = 1e-9          # a point this far outside a triangle (as a fraction of the triangle) still counts as on it,
                           # so a ray through an edge two triangles share is not lost between them


def _planes(tri):
    """What a ray test needs of each triangle (rows of three corners): a corner, the plane's normal (not made unit: its length
    is twice the area) and two vectors in the plane that read a point's share along each of the two edges from that corner.
    For a point p in the plane, p - corner = alpha * edge_01 + beta * edge_02 with alpha = along_01 . (p - corner) and beta
    = along_02 . (p - corner). A triangle with no area gets zeros and is never hit."""
    v0 = tri[:, 0]
    edge_01, edge_02 = tri[:, 1] - v0, tri[:, 2] - v0
    normal = np.cross(edge_01, edge_02)
    area2 = np.einsum('ij,ij->i', normal, normal)[:, None]
    scale = np.divide(1.0, area2, out=np.zeros_like(area2), where=area2 > 0)
    return v0, normal, np.cross(edge_02, normal) * scale, np.cross(normal, edge_01) * scale


def _meet(origin, direction, v0, normal, along_01, along_02):
    """Row by row, where a ray (origin, direction) meets a triangle given by _planes: the distance along the direction to the
    triangle's plane, and whether the point there lies on the triangle. A ray running in the plane meets nothing."""
    facing = np.einsum('ij,ij->i', normal, direction)
    usable = np.abs(facing) > 1e-12
    distance = np.einsum('ij,ij->i', normal, v0 - origin) / np.where(usable, facing, 1.0)
    offset = origin + direction * distance[:, None] - v0
    alpha = np.einsum('ij,ij->i', along_01, offset)
    beta = np.einsum('ij,ij->i', along_02, offset)
    on = usable & (alpha >= -EDGE_SLACK) & (beta >= -EDGE_SLACK) & (alpha + beta <= 1 + EDGE_SLACK)
    return np.where(usable, distance, np.inf), on


class RayProbe:
    """Short rays against a mesh, exact per triangle. The mesh is split into triangles no longer than `edge`, and a ray only
    tests those whose centre lies near its own middle."""

    def __init__(self, vertices, faces, normals, body, edge):
        v, f, index = trimesh.remesh.subdivide_to_size(vertices, faces, max_edge=edge, max_iter=24, return_index=True)
        tri = v[f]
        self.v0, self.plane_normal, self.along_01, self.along_02 = _planes(tri)
        self.n, self.body, self.parent = normals[index], body[index], index
        centre = tri.mean(axis=1)
        self.reach = float(np.linalg.norm(tri - centre[:, None, :], axis=2).max())
        self.tree = cKDTree(centre)

    def nearest_hit(self, origin, direction, length, leaving, body=None, eps=1e-3):
        """For each ray, the closest surface it meets within `length` (one for all rays, or one each) that it passes through
        out of material (leaving=True) or into it (leaving=False). On its own body a ray ignores what lies closer than eps (its
        start); another body counts from 0, since touching bodies have no gap between them. Returns (distance, that
        surface's normal, its body, its triangle in the original mesh), with distance inf where nothing is met."""
        count = len(origin)
        best = np.full(count, np.inf)
        normal = np.zeros((count, 3))
        owner = np.full(count, -1)
        face = np.full(count, -1)
        length = np.broadcast_to(np.asarray(length, float), (count,))
        mid = origin + direction * (length[:, None] / 2)
        for start in range(0, count, CHUNK):
            stop = min(count, start + CHUNK)
            lists = self.tree.query_ball_point(mid[start:stop], length[start:stop] / 2 + self.reach)
            sizes = np.fromiter(map(len, lists), int, len(lists))
            if not sizes.sum():
                continue
            ray = np.repeat(np.arange(start, stop), sizes)
            tri = np.fromiter(itertools.chain.from_iterable(lists), int, int(sizes.sum()))
            t, ok = _meet(origin[ray], direction[ray], self.v0[tri], self.plane_normal[tri], self.along_01[tri], self.along_02[tri])
            side = np.einsum('ij,ij->i', self.n[tri], direction[ray])
            ok &= (side > 1e-9) if leaving else (side < -1e-9)
            ok &= t <= length[ray]
            if body is None:
                ok &= t > eps
            else:
                ok &= np.where(self.body[tri] == body[ray], t > eps, t > -eps)
            if not ok.any():
                continue
            ray, tri, t = ray[ok], tri[ok], np.maximum(t[ok], 0.0)
            order = np.lexsort((t, ray))
            ray, tri, t = ray[order], tri[order], t[order]
            keep = np.unique(ray, return_index=True)[1]
            ray, tri, t = ray[keep], tri[keep], t[keep]
            better = t < best[ray]
            ray, tri, t = ray[better], tri[better], t[better]
            best[ray], normal[ray], owner[ray], face[ray] = t, self.n[tri], self.body[tri], self.parent[tri]
        return best, normal, owner, face


def _plane(n):
    """Two unit directions across a normal."""
    helper = np.where(np.abs(n[:, :1]) < 0.9, [[1.0, 0, 0]], [[0, 1.0, 0]])
    u = np.cross(n, helper)
    u /= np.linalg.norm(u, axis=1)[:, None]
    return u, np.cross(n, u)


def _small(probe, mid, n, thick, leaving):
    """Whether a thin spot is small across too, and its size across: the widths through mid on four lines in its own plane
    (each two rays, capped at SPAN). A pin, a post or a hole is narrow on every line but the one along its axis; a wall is wide
    on all but at most one, even at a corner where two of its edges meet. Its size is the width at right angles to the widest
    line (its axis), which a pin's end or a hole's mouth does not shorten. Returns (small, size across)."""
    u, w = _plane(n)
    reach = KAPPA * thick          # a ray need look no farther than decides the test
    widths = np.full((len(mid), 4), np.inf)

    def width(rows, k):
        d = u[rows] * math.cos(k * math.pi / 4) + w[rows] * math.sin(k * math.pi / 4)
        ends = [np.minimum(probe.nearest_hit(mid[rows], s * d, reach[rows], leaving)[0], reach[rows]) for s in (1.0, -1.0)]
        widths[rows, k] = ends[0] + ends[1]
    every = np.arange(len(mid))
    for k in (0, 2):
        width(every, k)
    unsure = every[np.min(widths[:, [0, 2]], axis=1) <= reach]          # wide both ways at right angles: a wall, no more rays
    for k in (1, 3):
        width(unsure, k)
    small = np.sort(widths, axis=1)[:, 2] <= reach
    axis = np.argmax(np.where(np.isinf(widths), 2 * reach[:, None], widths), axis=1)
    return small, np.minimum(widths[every, (axis + 2) % 4], 2 * reach)


PARITY_DIRECTION = np.array([1.0, math.sqrt(2), math.sqrt(3) + 0.1]) / np.linalg.norm([1.0, math.sqrt(2), math.sqrt(3) + 0.1])


def _parity(points, tri):
    """Whether each point is inside a closed set of triangles: an odd count of surfaces crossed along a direction no drawn face
    or diagonal lines up with (irrational slopes). A crossing through an edge two triangles share is one crossing."""
    d = np.tile(PARITY_DIRECTION, (len(tri), 1))
    planes = _planes(tri)
    inside = np.zeros(len(points), bool)
    for i, p in enumerate(points):
        t, ok = _meet(np.tile(p, (len(tri), 1)), d, *planes)
        inside[i] = len(np.unique(np.round(t[ok & (t > 1e-9)], 7))) % 2 == 1
    return inside


def _faceting(mesh):
    """How far each triangle may stray from the true curved surface it stands for, in position and in angle: across each
    faceting crease (a bend under CREASE), a chord of width w bent by an angle a lies up to about w * a / 8 from its arc, and
    its normal up to a / 2 from the surface's. A flat triangle among flat ones strays by neither."""
    s, bend = np.zeros(len(mesh.faces)), np.zeros(len(mesh.faces))
    pairs, angles, edges = mesh.face_adjacency, mesh.face_adjacency_angles, mesh.face_adjacency_edges
    crease = (angles > 1e-9) & (angles < CREASE)
    if crease.any():
        length = np.linalg.norm(mesh.vertices[edges[crease, 0]] - mesh.vertices[edges[crease, 1]], axis=1)
        for side in (0, 1):
            f = pairs[crease, side]
            width = 2 * mesh.area_faces[f] / np.maximum(length, 1e-12)
            np.maximum.at(s, f, width * angles[crease] / 8)
            np.maximum.at(bend, f, angles[crease] / 2)
    return s, np.degrees(bend)


def _items(values, points, tols, worst_first=True, spacing=1.0, most=40, scan=6000):
    """Up to `most` places, worst first, at least `spacing` apart (one place per spot, not every sample in it)."""
    order = np.argsort(values, kind='stable')
    if not worst_first:
        order = order[::-1]
    kept = []
    for i in order[:scan]:
        if kept and np.min(np.linalg.norm(points[kept] - points[i], axis=1)) < spacing:
            continue
        kept.append(i)
        if len(kept) >= most:
            break
    return [dict(value=round(float(values[i]), 4), tol=round(float(tols[i]), 4), at=[round(float(c), 3) for c in points[i]]) for i in kept]


def _figure(values, points, tols):
    """A figure from per-sample values: its smallest and its worst places; no value when nothing qualified (nothing to fail)."""
    values = np.asarray(values, float)
    if not len(values):
        return dict(value=None, items=[], tolerance=TOLERANCE)
    items = _items(values, np.asarray(points, float), np.asarray(tols, float))
    return dict(value=items[0]['value'], items=items, tolerance=TOLERANCE)


def _shells(mesh):
    """Connected shells, each with its signed volume: positive shells are bodies, negative ones cavities inside them."""
    count = len(mesh.faces)
    pairs = mesh.face_adjacency
    graph = coo_matrix((np.ones(len(pairs)), (pairs[:, 0], pairs[:, 1])), shape=(count, count))
    _, label = connected_components(graph, directed=False)
    tri = mesh.triangles
    signed = np.einsum('ij,ij->i', tri[:, 0], np.cross(tri[:, 1], tri[:, 2])) / 6.0
    return label, np.bincount(label, weights=signed)


def _voxels(tri, bounds, pitch, margin):
    """Material on a grid (True inside): odd crossings of lines along x through each cell centre, all lines at once."""
    lo = bounds[0] - margin
    nx, ny, nz = np.ceil((bounds[1] + margin - lo) / pitch).astype(int) + 1
    shift = np.array([1e-7 * math.sqrt(2), 1e-7 * math.sqrt(3)]) * pitch          # no cell centre exactly on a triangle's edge
    yz = (tri[:, :, 1:] - (lo[1:] + shift)) / pitch - 0.5          # corners in cell-centre units
    j0 = np.clip(np.ceil(yz[:, :, 0].min(1)).astype(int), 0, ny - 1)
    j1 = np.clip(np.floor(yz[:, :, 0].max(1)).astype(int), -1, ny - 1)
    k0 = np.clip(np.ceil(yz[:, :, 1].min(1)).astype(int), 0, nz - 1)
    k1 = np.clip(np.floor(yz[:, :, 1].max(1)).astype(int), -1, nz - 1)
    toggles = np.zeros((ny, nz, nx + 1), np.uint8)
    spans = np.maximum(j1 - j0 + 1, 0) * np.maximum(k1 - k0 + 1, 0)
    for start in range(0, len(tri), 20000):
        sel = np.arange(start, min(len(tri), start + 20000))
        sel = sel[spans[sel] > 0]
        if not len(sel):
            continue
        reps = spans[sel]
        t = np.repeat(sel, reps)
        offset = np.arange(int(reps.sum())) - np.repeat(np.cumsum(reps) - reps, reps)
        width = np.repeat(k1[sel] - k0[sel] + 1, reps)
        j = np.repeat(j0[sel], reps) + offset // width
        k = np.repeat(k0[sel], reps) + offset % width
        a, b, c = yz[t, 0], yz[t, 1], yz[t, 2]
        area = (b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0])
        good = np.abs(area) > 1e-15
        safe = np.where(good, area, 1.0)
        w0 = ((b[:, 0] - j) * (c[:, 1] - k) - (b[:, 1] - k) * (c[:, 0] - j)) / safe
        w1 = ((c[:, 0] - j) * (a[:, 1] - k) - (c[:, 1] - k) * (a[:, 0] - j)) / safe
        w2 = 1 - w0 - w1
        hit = good & (w0 >= 0) & (w1 >= 0) & (w2 >= 0)
        x = w0 * tri[t, 0, 0] + w1 * tri[t, 1, 0] + w2 * tri[t, 2, 0]
        i = np.clip(np.ceil((x - lo[0]) / pitch - 0.5).astype(int), 0, nx)
        np.add.at(toggles, (j[hit], k[hit], i[hit]), 1)
    inside = np.bitwise_xor.accumulate(toggles & 1, axis=2)[:, :, :nx].astype(bool)
    return inside.transpose(2, 0, 1), lo          # [x, y, z]


def _escape(tri, bounds):
    """Cavities that open to the outside, and how wide their way out is (closed cavities are filled first: they are voids).
    Ball sizes are tried in turn: a ball is trapped where the places its centre can reach form a pocket cut off from the space
    around the part. A cavity's opening is then at least the largest ball that escapes it and under the next size tried."""
    size = bounds[1] - bounds[0]
    margin = max(ESCAPE_TESTS) / 2 + 1.0
    pitch = max(0.25, float(np.prod(size + 2 * margin) / MAX_VOXELS) ** (1 / 3))
    tests = [d for d in ESCAPE_TESTS if d >= 4 * pitch]          # a ball under four cells across is not resolved
    if not tests:
        return None, f'The part is too large to search its cavities finely enough ({pitch:.2f} mm cells).'
    inside, lo = _voxels(tri, bounds, pitch, margin + 2 * pitch)
    room = ndimage.distance_transform_edt(~inside) * pitch
    reach, trapped = {}, {}
    for d in tests:
        centres = room >= d / 2
        # one layer of free space wrapped round the grid joins every place open to the outside into the wrapper's group
        groups, _ = ndimage.label(np.pad(centres, 1, constant_values=True))
        reach[d] = (groups == groups[0, 0, 0])[1:-1, 1:-1, 1:-1]
        trapped[d] = centres & ~reach[d]
    items, seen = [], np.zeros(inside.shape, bool)
    for d in sorted(tests, reverse=True):
        label, count = ndimage.label(trapped[d])
        for k in range(1, min(count, 50) + 1):
            region = label == k
            if (region & seen).any():
                continue
            seen |= ndimage.binary_dilation(region, iterations=2)
            lower = max([e for e in tests if e < d and (region & reach[e]).any()], default=0.0)
            below = min(e for e in tests if e > lower)
            at = lo + (np.argwhere(region).mean(axis=0) + 0.5) * pitch
            items.append(dict(value=lower, below=below, holds=d, at=[round(float(c), 3) for c in at]))
    items.sort(key=lambda i: i['value'])
    return dict(value=items[0]['value'] if items else None, items=items, tolerance=pitch / 2, exactAt=tests, cellMm=round(pitch, 3)), None


def _patches(mask, adjacency):
    """Split the triangles that mask picks into patches meeting edge to edge: one array of triangle indices per patch."""
    n = len(mask)
    links = adjacency[mask[adjacency].all(axis=1)]
    graph = coo_matrix((np.ones(len(links)), (links[:, 0], links[:, 1])), shape=(n, n))
    _, label = connected_components(graph, directed=False)
    return [np.flatnonzero(mask & (label == r)) for r in np.unique(label[mask])]


def _span(tri2d, supports):
    """(span, grid step) of a flat downward patch held up along supports: points on a grid over it and along its rim, and
    the span is double the largest distance from one of them to the nearest support."""
    twice_area = lambda t: (t[1, 0] - t[0, 0]) * (t[2, 1] - t[0, 1]) - (t[1, 1] - t[0, 1]) * (t[2, 0] - t[0, 0])
    outline = shapely.union_all([Polygon(t) for t in tri2d if abs(twice_area(t)) > 1e-12]).buffer(0)
    if outline.is_empty:
        return 0.0, 0.0
    lines = MultiLineString([list(map(tuple, s)) for s in supports])
    x0, y0, x1, y1 = outline.bounds
    step = max(0.05, math.sqrt(max(outline.area, 1e-9) / 20000))
    gx, gy = np.meshgrid(np.arange(x0, x1 + step, step), np.arange(y0, y1 + step, step))
    gx, gy = gx.ravel(), gy.ravel()
    inside = shapely.contains_xy(outline, gx, gy)
    rims = shapely.get_coordinates(shapely.segmentize(outline.boundary, step))          # the rim too: the farthest point is often there
    points = shapely.points(np.vstack([np.column_stack([gx[inside], gy[inside]]), rims]))
    return 2 * float(shapely.distance(points, lines).max()), step


def _sides(mesh):
    """For each side the part may lie on: downward surfaces by their angle from level (0 = a flat ceiling, 90 = vertical) with
    the area per degree, and the span of each flat downward area held up on more than one side (a bridge). A bridge is not an
    overhang: the bridge rule judges its span."""
    normals, area, tri = mesh.face_normals, mesh.area_faces, mesh.triangles
    pairs, edges, unshared = mesh.face_adjacency, mesh.face_adjacency_edges, mesh.face_adjacency_unshared
    bend = _faceting(mesh)[1]          # a faceted curve's normals are off by up to half a crease
    overhang, bridge = {}, {}
    for face in FACES:
        axis = 'XYZ'.index(face[1])
        up = np.zeros(3)
        up[axis] = 1.0 if face[0] == '-' else -1.0
        others = [i for i in range(3) if i != axis]
        height_v = mesh.vertices @ up
        height = height_v[mesh.faces]
        low = height.min()
        on_bed = (height - low < 0.01).all(axis=1)
        facing = normals @ up
        down = (facing < -1e-9) & ~on_bed & (area > 1e-6)
        angle = np.degrees(np.arccos(np.clip(-facing, -1.0, 1.0)))
        holds = ~(down & (angle < SELF_SUPPORTING))          # a neighbour that can hold up what is printed on it
        flat = down & (angle < 2.0)
        bridged = np.zeros(len(tri), bool)
        spans = []
        for members in (_patches(flat, pairs) if flat.any() else []):
            inside = np.zeros(len(tri), bool)
            inside[members] = True
            rim = inside[pairs[:, 0]] != inside[pairs[:, 1]]
            supports = []
            for p in np.flatnonzero(rim):
                side = 0 if not inside[pairs[p, 0]] else 1          # the neighbour outside the area
                neighbour, corner = pairs[p, side], unshared[p, side]
                edge_height = height_v[edges[p]].mean()
                if holds[neighbour] and height_v[corner] < edge_height - 0.01:
                    supports.append(mesh.vertices[edges[p]][:, others])
            if len(supports) < 2:
                continue
            ends = np.vstack(supports)
            d = ends[1] - ends[0]
            d = d / (np.linalg.norm(d) or 1.0)
            offset = np.abs((ends - ends[0]) @ np.array([-d[1], d[0]]))
            if offset.max() < 0.05:
                continue          # held on one side only: a ledge, judged as an overhang
            bridged[members] = True
            span, step = _span(tri[members][:, :, others], supports)
            spans.append(dict(value=round(span, 3), tol=round(step, 3),
                              at=[round(float(c), 3) for c in tri[members].reshape(-1, 3).mean(axis=0)]))
        spans.sort(key=lambda i: -i['value'])
        bridge[face] = dict(value=spans[0]['value'] if spans else None, items=spans[:40], tolerance=0.1)
        steep = down & ~bridged & (angle < 89.0)
        by_deg = np.bincount(np.minimum(angle[steep].astype(int), 89), weights=area[steep], minlength=90)
        items = []
        candidate = down & ~bridged & (angle < SELF_SUPPORTING)
        for members in (_patches(candidate, pairs) if candidate.any() else []):
            worst = members[np.argmin(angle[members])]
            items.append(dict(value=round(float(angle[worst]), 2), tol=round(float(bend[worst]), 2),
                              areaMm2=round(float(area[members].sum()), 2), at=[round(float(c), 3) for c in tri[worst].mean(axis=0)]))
        items.sort(key=lambda i: i['value'])
        overhang[face] = dict(value=items[0]['value'] if items else None, items=items[:40],
                              areaByDeg=[round(float(a), 3) for a in by_deg], tolerance=0.5)
    return overhang, bridge


def measure(vertices, faces):
    """Figures of one mesh (millimetres, its own axes). Returns {kind, version, figures, unmeasured, notes}."""
    mesh = trimesh.Trimesh(np.asarray(vertices, float), np.asarray(faces, np.int64), process=True, validate=False)
    mesh.update_faces(mesh.nondegenerate_faces())
    mesh.update_faces(mesh.unique_faces())
    mesh.remove_unreferenced_vertices()
    if not len(mesh.faces):
        raise ValueError('The mesh has no triangles.')
    closed = bool(mesh.is_watertight and mesh.is_winding_consistent)
    if closed and mesh.volume < 0:
        mesh.invert()          # wound inside out: every normal pointed in
    figures, unmeasured, notes = {}, {}, []
    lo, hi = mesh.bounds
    figures['sizeMm'] = dict(value=[round(float(x), 3) for x in hi - lo], at=[round(float(c), 3) for c in (lo + hi) / 2],
                             tolerance=TOLERANCE)
    overhang, bridge = _sides(mesh)
    figures['overhangDeg'], figures['bridgeMm'] = dict(byFace=overhang), dict(byFace=bridge)
    if not closed:
        open_edges = int(len(trimesh.grouping.group_rows(mesh.edges_sorted, require_count=1)))
        why = (f'The mesh is not closed ({open_edges} open edges' + (', faces wound both ways' if not mesh.is_winding_consistent else '')
               + '): its inside cannot be told from its outside.')
        unmeasured.update(dict.fromkeys(('wallMm', 'featureMm', 'holeMm', 'clearanceMm', 'voids', 'escapeMm'), why))
        return dict(kind='mesh', version=VERSION, figures=figures, unmeasured=unmeasured, notes=notes)
    label, volume = _shells(mesh)
    bodies = [s for s in range(len(volume)) if volume[s] > 0]
    tri = mesh.triangles
    body_of = {s: i for i, s in enumerate(bodies)}
    voids = []
    for s in (s for s in range(len(volume)) if volume[s] < 0):          # a cavity belongs to the body around it
        point = mesh.vertices[mesh.faces[np.flatnonzero(label == s)[0], 0]][None]
        host = next((b for b in bodies if _parity(point, tri[label == b])[0]), None)
        body_of[s] = body_of[host] if host is not None else len(body_of)
        at = mesh.vertices[np.unique(mesh.faces[label == s])].mean(axis=0)
        voids.append(dict(value=round(float(-volume[s]), 3), at=[round(float(c), 3) for c in at]))
    figures['voids'] = dict(value=len(voids), items=voids, tolerance=1e-6)
    body = np.array([body_of[s] for s in label])
    if len(mesh.faces) > MAX_FACES:
        why = f'The mesh has {len(mesh.faces)} triangles, more than this check samples ({MAX_FACES}).'
        unmeasured.update(dict.fromkeys(('wallMm', 'featureMm', 'holeMm', 'clearanceMm'), why))
    else:
        _thin_spots(mesh, body, len(bodies), figures, notes)
    solid = np.isin(label, bodies)          # closed cavities filled: they are voids, not cavities with a way out
    escape, why = _escape(tri[solid], np.array([tri[solid].reshape(-1, 3).min(0), tri[solid].reshape(-1, 3).max(0)]))
    if escape is None:
        unmeasured['escapeMm'] = why
    else:
        figures['escapeMm'] = escape
    return dict(kind='mesh', version=VERSION, figures=figures, unmeasured=unmeasured, notes=notes)


def _thin_spots(mesh, body, bodies, figures, notes):
    """Walls, features, holes and clearances from rays along the normals of points on every triangle."""
    area = mesh.area_faces
    total = float(area.sum())
    edge = max(EDGE, math.sqrt(2 * total / 1.5e6))          # and the split copy under about 1.5 million triangles
    normals = mesh.face_normals
    sag = _faceting(mesh)[0]
    probe = RayProbe(mesh.vertices, mesh.faces, normals, body, edge)
    rng = np.random.default_rng(0)
    extra = int(min(MAX_EXTRA, total / SPACING ** 2))
    pick = rng.choice(len(area), size=extra, p=area / total) if extra else np.zeros(0, int)
    r1, r2 = rng.random(extra), rng.random(extra)
    flip = r1 + r2 > 1
    r1, r2 = np.where(flip, 1 - r1, r1), np.where(flip, 1 - r2, r2)
    tri = mesh.triangles
    points = np.vstack([tri.mean(axis=1), tri[pick, 0] + r1[:, None] * (tri[pick, 1] - tri[pick, 0]) + r2[:, None] * (tri[pick, 2] - tri[pick, 0])])
    face = np.concatenate([np.arange(len(tri)), pick])
    n, owner = normals[face], body[face]
    notes.append(f'{len(points)} points on {len(tri)} triangles; rays split the mesh to {edge:.2f} mm')
    # material: into the part along each normal, to the opposite surface
    depth, far_normal, _, far_face = probe.nearest_hit(points, -n, THIN, leaving=True)
    thin = np.isfinite(depth) & (np.einsum('ij,ij->i', far_normal, n) < OPPOSITE)          # only a far face turned back toward this one makes a wall
    walls = features = ([], [], [])
    if thin.any():
        t, p, tol = depth[thin], points[thin], sag[face[thin]] + sag[far_face[thin]]
        small, across = _small(probe, p - n[thin] * t[:, None] / 2, n[thin], t, leaving=True)
        walls = (t[~small], p[~small], tol[~small])
        features = (np.minimum(t, across)[small], p[small], tol[small])
    figures['wallMm'] = _figure(*walls)
    figures['featureMm'] = _figure(*features)
    # empty space: out of the part along each normal, to the next surface across the gap
    gap, far_normal, far_body, far_face = probe.nearest_hit(points, n, THIN, leaving=False, body=owner)
    found = np.isfinite(gap) & (np.einsum('ij,ij->i', far_normal, n) < OPPOSITE)
    other, same = found & (far_body != owner), found & (far_body == owner)
    holes = ([], [], [])
    if same.any():
        g, p, tol = gap[same], points[same], sag[face[same]] + sag[far_face[same]]
        narrow, across = _small(probe, p + n[same] * g[:, None] / 2, n[same], g, leaving=False)
        holes = (np.minimum(g, across)[narrow], p[narrow], tol[narrow])
    figures['holeMm'] = _figure(*holes)
    if bodies < 2:
        figures['clearanceMm'] = dict(applies=False)
        return
    values, places = list(gap[other]), list(points[other])
    tols = list(sag[face[other]] + sag[np.maximum(far_face[other], 0)])
    for b in range(bodies):          # bodies that overlap print as one piece: their clearance is nil
        corners = mesh.vertices[np.unique(mesh.faces[body == b])]
        corners = corners[np.linspace(0, len(corners) - 1, min(200, len(corners))).astype(int)]
        others = mesh.triangles[body != b]
        if len(others) and len(corners):
            within = _parity(corners, others)
            values += [0.0] * int(within.sum())
            places += list(corners[within])
            tols += [TOLERANCE] * int(within.sum())
    figures['clearanceMm'] = _figure(values, places, tols)
