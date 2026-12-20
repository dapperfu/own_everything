"""The mesh of one stress study: its parts meshed together, so parts that touch are joined node to node and pass load as one piece.

mesh_parts() reads each part as one closed solid in assembly coordinates and splits the set wherever two parts meet (gmsh's OCC
fragment, run with the study's bond tolerance as its boolean tolerance). Where a part meets another, the split leaves one surface
between the two volumes, and the elements of both parts take their nodes on it from that one surface: that is the bond. Parts
apart or overlapping by less than the tolerance are joined the same way; an overlap thicker than that comes out as a volume of
its own and the study is refused, since its material would count in both parts. The elements are 10-node tetrahedra with their
mid-edge nodes on the CAD surface, so round holes and bosses keep their true shape and stiffness; an element that this would turn
inside out gets straight edges instead (relinearise_negative_elements)."""
import dataclasses
import tempfile
from pathlib import Path

import gmsh
import numpy as np
from skfem import MeshTet1, MeshTet2

import kernel_log

# gmsh's 10-node tetrahedron numbers its last two mid-edge nodes on corners (2,3) and (1,3); scikit-fem's
# quadratic tetrahedron takes (1,3) then (2,3).
TET10_ORDER = [0, 1, 2, 3, 4, 5, 6, 7, 9, 8]
EDGES = [(0, 1), (1, 2), (0, 2), (0, 3), (1, 3), (2, 3)]          # scikit-fem's local edge order
CORNERS = np.array([[0., 1., 0., 0.], [0., 0., 1., 0.], [0., 0., 0., 1.]])
MID_EDGES = np.array([[.5, .5, 0., 0., .5, 0.], [0., .5, .5, 0., 0., .5], [0., 0., 0., .5, .5, .5]])


@dataclasses.dataclass
class BondedMesh:
    mesh: MeshTet2                 # curved quadratic tetrahedra
    keys: list                     # part ids, in input order
    part: np.ndarray               # part index of every element
    surfaces: list                 # one dict per meshed surface: tag, part (or parts for a bond), facets, probes, areaMm2
    bonds: list                    # touching pairs: parts, areaMm2, sharedNodes
    volumes: dict                  # part id -> volume of its meshed region in the CAD kernel, mm3
    sizes: dict                    # part id -> target element size, mm
    straightened: int              # elements given linear geometry because their curved map had det(dx/dX) <= 0
    tolerance: float = 0.          # the bond tolerance the parts were fused with, mm


def _options(tolerance, sizes):
    gmsh.option.setNumber('General.Terminal', 0)
    gmsh.option.setNumber('General.NumThreads', 1)          # repeatable meshes
    gmsh.option.setNumber('Geometry.OCCParallel', 0)
    gmsh.option.setNumber('Geometry.ToleranceBoolean', tolerance)
    gmsh.option.setNumber('Mesh.MeshSizeMax', max(sizes))
    gmsh.option.setNumber('Mesh.MeshSizeMin', min(sizes) / 8)
    gmsh.option.setNumber('Mesh.MeshSizeFromCurvature', 12)          # at least 12 elements round a full circle
    gmsh.option.setNumber('Mesh.ElementOrder', 2)
    gmsh.option.setNumber('Mesh.SecondOrderLinear', 0)          # mid-edge nodes on the CAD surface
    gmsh.option.setNumber('Mesh.HighOrderOptimize', 0)


def _refinement(refine):
    """Smaller elements within a radius of each point (a stress peak of a coarser solve)."""
    fields = []
    for point, size, radius in refine:
        f = gmsh.model.mesh.field.add('Ball')
        for name, value in zip(('XCenter', 'YCenter', 'ZCenter'), point):
            gmsh.model.mesh.field.setNumber(f, name, float(value))
        gmsh.model.mesh.field.setNumber(f, 'Radius', float(radius))
        gmsh.model.mesh.field.setNumber(f, 'Thickness', float(radius))
        gmsh.model.mesh.field.setNumber(f, 'VIn', float(size))
        gmsh.model.mesh.field.setNumber(f, 'VOut', 1e22)
        fields.append(f)
    if fields:
        smallest = gmsh.model.mesh.field.add('Min')
        gmsh.model.mesh.field.setNumbers(smallest, 'FieldsList', fields)
        gmsh.model.mesh.field.setAsBackgroundMesh(smallest)


def _fragment(volumes, keys, tolerance):
    """Fuse the parts' volumes into one conforming set; return each new volume's parts."""
    if len(volumes) == 1:
        return {volumes[0][1]: {0}}
    _, mapping = gmsh.model.occ.fragment([volumes[0]], volumes[1:])
    gmsh.model.occ.synchronize()
    owners = {}
    for index, pieces in enumerate(mapping):
        for dim, tag in pieces:
            if dim == 3:
                owners.setdefault(tag, set()).add(index)
    overlaps = [(sorted(keys[i] for i in parts), gmsh.model.occ.getMass(3, tag)) for tag, parts in owners.items() if len(parts) > 1]
    if overlaps:
        names, volume = max(overlaps, key=lambda o: o[1])
        raise ValueError(f'Parts {" and ".join(names)} overlap by {volume:.4g} mm3. Touching parts are bonded, overlapping ones '
                         f'are not: move them to touch, or state a bondToleranceMm at least as thick as the overlap (now {tolerance:g} mm).')
    return owners


def _sizes(owners, sizes):
    """Each part's element size on its own corners; a corner two parts share takes the smaller."""
    at = {}
    for tag, parts in owners.items():
        size = min(sizes[i] for i in parts)
        for dim, point in gmsh.model.getBoundary([(3, tag)], combined=False, oriented=False, recursive=True):
            if dim == 0:
                at[point] = min(size, at.get(point, size))
    for point, size in at.items():
        gmsh.model.mesh.setSize([(0, point)], size)


def _node_index():
    tags, xyz, _ = gmsh.model.mesh.getNodes()
    tags = np.asarray(tags, dtype=np.int64)
    order = np.argsort(tags)
    sorted_tags = tags[order]

    def index(nodes):
        nodes = np.asarray(nodes, dtype=np.int64)
        at = np.searchsorted(sorted_tags, nodes)
        if not np.array_equal(sorted_tags[np.minimum(at, len(sorted_tags) - 1)], nodes):
            raise kernel_log.geometry_failure('The mesher returned an element with an unknown node.', 'meshing')
        return order[at]
    return np.asarray(xyz, dtype=float).reshape(-1, 3), index


def _orientation(points, t):
    a, b, c, d = (points[:, t[i]] for i in range(4))
    return np.einsum('ij,ij->j', np.cross(b - a, c - a, axis=0), d - a)


def quadratic_mesh(xyz, tets):
    """A scikit-fem curved mesh from 10-node tetrahedra in gmsh's node order (rows of node indices)."""
    tets = np.asarray(tets)[:, TET10_ORDER]
    corners, inverse = np.unique(tets[:, :4], return_inverse=True)
    t = np.ascontiguousarray(inverse.reshape(-1, 4).T, dtype=np.int32)
    points = xyz[corners].T.copy()
    negative = _orientation(points, t) < 0
    if negative.any():          # a consistent positive orientation; swapping two corners swaps their edges too
        t[1, negative], t[2, negative] = t[2, negative].copy(), t[1, negative].copy()
        tets = tets.copy()
        swapped = tets[negative]
        swapped[:, [1, 2]] = swapped[:, [2, 1]]
        swapped[:, [4, 5, 6, 7, 8, 9]] = swapped[:, [6, 5, 4, 7, 9, 8]]
        tets[negative] = swapped
    linear = MeshTet1(points, t)
    curved = MeshTet2.from_mesh(linear)
    doflocs = curved.doflocs.copy()
    element_dofs = curved.dofs.element_dofs
    for j in range(6):
        doflocs[:, element_dofs[4 + j]] = xyz[tets[:, 4 + j]].T
    return dataclasses.replace(curved, doflocs=doflocs), corners


def _jacobians(mesh):
    """det(dx/dX) at the corners, the mid-edges and the centre of every element."""
    X = np.hstack([CORNERS, MID_EDGES, np.full((3, 1), .25)])
    return mesh._mapping().detDF(X)


def relinearise_negative_elements(mesh):
    """Elements with det(dx/dX) <= 0 at any sample point get linear geometry (each mid-edge node at the mean of its two
    corners). Returns the new mesh and how many elements changed; raises when one is still not positive."""
    det = _jacobians(mesh)
    bad = np.where((det <= 0).any(axis=1))[0]
    if not len(bad):
        return mesh, 0
    doflocs = mesh.doflocs.copy()
    element_dofs = mesh.dofs.element_dofs
    for j, (a, b) in enumerate(EDGES):
        doflocs[:, element_dofs[4 + j, bad]] = (mesh.p[:, mesh.t[a, bad]] + mesh.p[:, mesh.t[b, bad]]) / 2
    straight = dataclasses.replace(mesh, doflocs=doflocs)
    if (_jacobians(straight) <= 0).any():
        raise ValueError('Some elements still have det(dx/dX) <= 0 with linear geometry, so the mesh cannot be solved; '
                         'retry with a smaller meshSizeMm.')
    return straight, len(bad)


def _facet_lookup(mesh):
    facets = np.sort(mesh.facets, axis=0).astype(np.int64)
    n = np.int64(mesh.t.max() + 1)          # vertices only: mesh.p also holds the mid-edge nodes
    keys = (facets[0] * n + facets[1]) * n + facets[2]
    order = np.argsort(keys)
    return keys[order], order, n


def _facets_of(triangles, lookup):
    keys, order, n = lookup
    tri = np.sort(triangles, axis=1).astype(np.int64)
    wanted = (tri[:, 0] * n + tri[:, 1]) * n + tri[:, 2]
    at = np.searchsorted(keys, wanted)
    at = np.minimum(at, len(keys) - 1)
    if not np.array_equal(keys[at], wanted):
        raise kernel_log.geometry_failure('A surface triangle of the mesh is not a face of its elements.', 'meshing')
    return order[at]


def mesh_parts(solids, sizes, *, tolerance=0.01, refine=()):
    """solids: [(part id, placed cq.Shape)] in assembly coordinates; sizes: part id -> element size in mm;
    refine: [(pointMm, sizeMm, radiusMm)] for smaller elements around points."""
    keys = [key for key, _ in solids]
    if len(set(keys)) != len(keys):
        raise ValueError('List each part once.')
    # (what a logged mesher failure is made again from: the placed solids, their element sizes and the bond tolerance)
    given = dict(shapes=dict(solids), inputs=dict(sizes={k: sizes[k] for k in keys}, tolerance=tolerance, refine=refine))
    gmsh.initialize([], readConfigFiles=False)
    try:
        _options(tolerance, [sizes[k] for k in keys])
        gmsh.model.add('study')
        volumes = []
        with tempfile.TemporaryDirectory() as tmp:
            for i, (key, shape) in enumerate(solids):
                path = Path(tmp) / f'part{i}.brep'
                shape.exportBrep(str(path))
                found = [x for x in gmsh.model.occ.importShapes(str(path)) if x[0] == 3]
                if len(found) != 1:          # (each part is one valid solid when it comes: a read that changes that is the mesher's)
                    raise kernel_log.attach(kernel_log.geometry_failure(f'Part {key} must be one closed solid (found {len(found)}).', 'import',
                                                                       'null' if not found else 'invalid', 'A part read back as other than one solid.'), **given)
                volumes.extend(found)
        gmsh.model.occ.synchronize()
        owners = _fragment(volumes, keys, tolerance)
        _sizes(owners, [sizes[k] for k in keys])
        _refinement(refine)
        try:
            gmsh.model.mesh.generate(3)
        except Exception as exc:          # gmsh raises a plain Exception with its own message
            kernel_log.record(exc, during='stress mesh', operation='meshing', kernel=True, **given)
            raise ValueError('The mesher could not fill the parts with elements: ' + str(exc)[:200]) from None
        xyz, index = _node_index()
        tets, part = [], []
        for tag, parts in owners.items():
            types, _, nodes = gmsh.model.mesh.getElements(3, tag)
            for kind, rows in zip(types, nodes):
                if kind != 11:
                    raise kernel_log.geometry_failure(f'gmsh gave elements of type {kind}, not type 11 (second-order tetrahedra).', 'meshing')
                rows = index(rows).reshape(-1, 10)
                tets.append(rows)
                part.append(np.full(len(rows), next(iter(parts)), dtype=np.int32))
        if not tets:
            raise kernel_log.geometry_failure('gmsh made no tetrahedra from these parts.', 'meshing', 'empty')
        tets, part = np.vstack(tets), np.concatenate(part)
        if len(tets) > 400_000:
            raise ValueError('The mesh needs more than 400 000 elements; state a larger meshSizeMm.')
        mesh, corners = quadratic_mesh(xyz, tets)
        vertex = np.full(len(xyz), -1, dtype=np.int64)
        vertex[corners] = np.arange(len(corners))
        mesh, straightened = relinearise_negative_elements(mesh)
        lookup = _facet_lookup(mesh)
        surfaces = []
        for _, tag in gmsh.model.getEntities(2):
            up, _ = gmsh.model.getAdjacencies(2, tag)
            parts = sorted({next(iter(owners[v])) for v in up if v in owners})
            types, _, nodes = gmsh.model.mesh.getElements(2, tag)
            rows = [index(n).reshape(-1, 6) for k, n in zip(types, nodes) if k == 9]
            if not rows:
                continue
            six = np.vstack(rows)
            triangles = vertex[six[:, :3]]
            if (triangles < 0).any():
                raise kernel_log.geometry_failure('A surface triangle uses a node no element has.', 'meshing')
            facets = _facets_of(triangles, lookup)
            corner_xyz = xyz[six[:, :3]]          # triangles x 3 corners x 3
            areas = np.linalg.norm(np.cross(corner_xyz[:, 1] - corner_xyz[:, 0], corner_xyz[:, 2] - corner_xyz[:, 0]), axis=1) / 2
            # The centre of each curved 6-node triangle (shape functions at 1/3, 1/3): on the CAD surface to
            # within the element's tiny curve error, where a flat triangle's centroid would sit below it.
            centres = -xyz[six[:, :3]].sum(axis=1) / 9 + 4 * xyz[six[:, 3:]].sum(axis=1) / 9
            probes = centres[np.argsort(-areas)[:3]]
            surfaces.append(dict(tag=tag, parts=parts, bond=len(up) > 1, facets=facets, probes=probes,
                                 areaMm2=float(gmsh.model.occ.getMass(2, tag))))
        bonds = {}
        for s in surfaces:
            if s['bond'] and len(s['parts']) == 2:
                pair = tuple(keys[i] for i in s['parts'])
                bonds[pair] = bonds.get(pair, 0.) + s['areaMm2']
        part_vertices = [np.unique(mesh.t[:, part == i]) for i in range(len(keys))]
        bond_rows = [dict(parts=list(pair), areaMm2=area,
                          sharedNodes=int(len(np.intersect1d(part_vertices[keys.index(pair[0])], part_vertices[keys.index(pair[1])]))))
                     for pair, area in sorted(bonds.items())]
        meshed = {k: 0. for k in keys}
        for tag, parts in owners.items():
            meshed[keys[next(iter(parts))]] += gmsh.model.occ.getMass(3, tag)
        return BondedMesh(mesh=mesh, keys=keys, part=part, surfaces=surfaces, bonds=bond_rows, volumes=meshed,
                          sizes={k: float(sizes[k]) for k in keys}, straightened=straightened, tolerance=float(tolerance))
    except Exception as exc:
        kernel_log.attach(exc, **given)
        raise
    finally:
        gmsh.finalize()


def groups(bonded):
    """Parts joined through shared nodes, as lists of part indices."""
    n = len(bonded.keys)
    parent = list(range(n))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for row in bonded.bonds:
        if row['sharedNodes']:
            a, b = (bonded.keys.index(k) for k in row['parts'])
            parent[root(a)] = root(b)
    out = {}
    for i in range(n):
        out.setdefault(root(i), []).append(i)
    return list(out.values())
