"""fem8.py — the stress model's tools: meshing each part on its own (gmsh), finding where parts touch, and choosing faces (for loads). Used by fea8.py and
study/joint_check8.py. Grown from V7's fea7.py / fea4.py; the solver itself is contact_solver.py (unchanged from V7)."""
import math, os, tempfile
import numpy as np


def clean(p, t, rel=1e-5):
    """positive tets only, without the flattest slivers (they make the matrix singular) and without unused nodes"""
    a, b, c, d = p[t[:, 0]], p[t[:, 1]], p[t[:, 2]], p[t[:, 3]]
    vol = np.einsum('ij,ij->i', b - a, np.cross(c - a, d - a)) / 6.0
    t = t.copy(); neg = vol < 0; t[neg, 1], t[neg, 2] = t[neg, 2].copy(), t[neg, 1].copy(); vol = np.abs(vol)
    Lm = np.max(np.stack([np.linalg.norm(p[t[:, i]] - p[t[:, j]], axis=1) for i, j in ((0, 1), (0, 2), (0, 3), (1, 2), (1, 3), (2, 3))], axis=1), axis=1)
    t = t[vol / Lm ** 3 > rel]
    used = np.unique(t); remap = -np.ones(len(p), dtype=int); remap[used] = np.arange(len(used))
    return p[used], remap[t]


def tet_quality(p, t):
    a, b, c, d = p[t[:, 0]], p[t[:, 1]], p[t[:, 2]], p[t[:, 3]]
    V_ = np.abs(np.einsum('ij,ij->i', b - a, np.cross(c - a, d - a))) / 6.0
    lrms = np.sqrt(sum((x ** 2).sum(1) for x in (b - a, c - a, d - a, c - b, d - b, d - c)) / 6.0)
    return 6 * np.sqrt(2) * V_ / lrms ** 3


def mesh_part(shape, h, name, refine=(), curv=8.0, hmin=float(os.environ.get('FEA_HMIN', 1.2)), vol_tol=0.015, boxes=()):
    """one solid -> tets. refine: [(centre, radius, largest face size, element size)]: faces whose middle lies within 'radius' of 'centre' and which are not bigger than
    'largest face' get small elements. boxes: [(x0, y0, z0, x1, y1, z1, element size, thickness)]: small elements inside that box, growing to h over 'thickness' outside it
    (for a pressed spot on a face too big to be picked by its middle, and for the layer under a pressed face). Tried with a healed import and without; the mesh with the
    fewest flat elements wins; one that loses material is rejected"""
    import gmsh
    fn = os.path.join(tempfile.mkdtemp(), 'p.brep'); shape.exportBrep(fn); best = None
    for heal in (True, False):
        gmsh.initialize(); gmsh.option.setNumber('General.Terminal', 0)
        try:
            if heal:
                for k_, v_ in (('Geometry.Tolerance', 0.02), ('Geometry.OCCFixDegenerated', 1), ('Geometry.OCCFixSmallEdges', 1), ('Geometry.OCCFixSmallFaces', 1),
                               ('Geometry.OCCSewFaces', 1), ('Geometry.OCCMakeSolids', 1)): gmsh.option.setNumber(k_, v_)
            gmsh.model.add(name); gmsh.model.occ.importShapes(fn); gmsh.model.occ.synchronize()
            by = {}
            for (dm_, tg_) in gmsh.model.getEntities(2):
                b_ = np.array(gmsh.model.getBoundingBox(dm_, tg_)); c_, e_ = 0.5 * (b_[:3] + b_[3:]), float((b_[3:] - b_[:3]).max())
                for (ctr, rr, big, hr) in refine:
                    if np.linalg.norm(c_ - np.asarray(ctr)) <= rr and e_ <= big: by.setdefault(hr, []).append(tg_); break
            fields = []
            for hr, tags in by.items():
                fd = gmsh.model.mesh.field.add('Distance')
                try: gmsh.model.mesh.field.setNumbers(fd, 'SurfacesList', tags)
                except Exception: gmsh.model.mesh.field.setNumbers(fd, 'FacesList', tags)
                gmsh.model.mesh.field.setNumber(fd, 'Sampling', 40)
                ft = gmsh.model.mesh.field.add('Threshold')
                for k_, v_ in (('InField', fd), ('SizeMin', hr), ('SizeMax', h), ('DistMin', 1.0), ('DistMax', float(os.environ.get('FEA_DMAX', 9.0)))): gmsh.model.mesh.field.setNumber(ft, k_, v_)
                fields.append(ft)
            for (x0, y0, z0, x1, y1, z1, hb, th) in boxes:
                fb = gmsh.model.mesh.field.add('Box')
                for k_, v_ in (('VIn', hb), ('VOut', h), ('XMin', x0), ('XMax', x1), ('YMin', y0), ('YMax', y1), ('ZMin', z0), ('ZMax', z1), ('Thickness', th)): gmsh.model.mesh.field.setNumber(fb, k_, v_)
                fields.append(fb)
            if fields:
                fm = gmsh.model.mesh.field.add('Min'); gmsh.model.mesh.field.setNumbers(fm, 'FieldsList', fields); gmsh.model.mesh.field.setAsBackgroundMesh(fm)
            for k_, v_ in (('Mesh.MeshSizeMax', h), ('Mesh.MeshSizeMin', hmin), ('Mesh.MeshSizeFromCurvature', curv), ('Mesh.Algorithm', 6), ('Mesh.Algorithm3D', 1),
                           ('Mesh.Optimize', 1), ('Mesh.OptimizeNetgen', 1)): gmsh.option.setNumber(k_, v_)
            try: gmsh.model.mesh.generate(3)
            except Exception:
                gmsh.model.mesh.clear(); gmsh.option.setNumber('Mesh.Algorithm3D', 10); gmsh.model.mesh.generate(3)
            nt, nc, _ = gmsh.model.mesh.getNodes(); idx = {int(a): k for k, a in enumerate(nt)}; p = np.asarray(nc, float).reshape(-1, 3); T = []
            for (dm, tg) in gmsh.model.getEntities(3):
                et, _, en = gmsh.model.mesh.getElements(dm, tg)
                for typ, conn in zip(et, en):
                    if typ == 4: T.append(np.array([idx[int(a)] for a in conn]).reshape(-1, 4))
            if not T: raise RuntimeError('no tets')
            t = np.vstack(T)
        except Exception as ex:
            err = ex; continue
        finally:
            gmsh.finalize()
        p, t = clean(p, t)
        vol = np.abs(np.einsum('ij,ij->i', p[t[:, 1]] - p[t[:, 0]], np.cross(p[t[:, 2]] - p[t[:, 0]], p[t[:, 3]] - p[t[:, 0]]))).sum() / 6.0
        if abs(vol - shape.Volume()) > vol_tol * shape.Volume(): err = RuntimeError('mesh volume %.0f, part %.0f mm3' % (vol, shape.Volume())); continue
        flat = int((tet_quality(p, t) < 0.05).sum())
        if best is None or flat < best[0]: best = (flat, p, t)
        if flat == 0: break
    if best is None: raise RuntimeError('gmsh could not mesh %s: %s (a part left out would change every load path, so the run stops)' % (name, err))
    return best[1], best[2]


def boundary(t):
    """boundary triangles of a tet mesh, and for each the tet's opposite vertex"""
    fc = np.sort(np.vstack([t[:, [0, 1, 2]], t[:, [0, 1, 3]], t[:, [0, 2, 3]], t[:, [1, 2, 3]]]), axis=1)
    o4 = np.concatenate([t[:, 3], t[:, 2], t[:, 1], t[:, 0]]); u, ix, c = np.unique(fc, axis=0, return_index=True, return_counts=True)
    return u[c == 1], o4[ix[c == 1]]


def surf_ties(p, nodes, tri, gap):
    """each node of one part that lies within 'gap' of another part's surface, with the closest point there: rows (node, b1, b2, b3, w1, w2, w3)"""
    from scipy.spatial import cKDTree
    cen = p[tri].mean(axis=1); hmax = float(np.max(np.linalg.norm(p[tri[:, 0]] - cen, axis=1))) if len(tri) else 0.0
    tree = cKDTree(cen); Q = p[nodes]; d, k = tree.query(Q, k=8, distance_upper_bound=gap + hmax)
    best_d = np.full(len(nodes), np.inf); best = np.zeros((len(nodes), 6))
    for c in range(k.shape[1]):
        ok = np.isfinite(d[:, c])
        if not ok.any(): continue
        idx = np.where(ok)[0]; t_ = tri[k[idx, c]]; A, B, C = p[t_[:, 0]], p[t_[:, 1]], p[t_[:, 2]]; P = Q[idx]
        v0, v1, v2 = B - A, C - A, P - A
        d00, d01, d11, d20, d21 = (v0 * v0).sum(1), (v0 * v1).sum(1), (v1 * v1).sum(1), (v2 * v0).sum(1), (v2 * v1).sum(1)
        den = d00 * d11 - d01 * d01; den[den == 0] = 1e-30; v = (d11 * d20 - d01 * d21) / den; w = (d00 * d21 - d01 * d20) / den
        bc = np.clip(np.stack([1.0 - v - w, v, w], 1), 0.0, 1.0); bc /= bc.sum(1, keepdims=True)
        dist = np.linalg.norm(P - (bc[:, 0:1] * A + bc[:, 1:2] * B + bc[:, 2:3] * C), axis=1)
        better = dist < best_d[idx]; sel = idx[better]; best_d[sel] = dist[better]; best[sel, 0:3] = t_[better]; best[sel, 3:6] = bc[better]
    m = best_d < gap
    return np.column_stack([nodes[m], best[m]]) if m.any() else None


def tie_weights(p, rows):
    """for each row (node a, triangle b1 b2 b3, weights w of the closest point on it): the three 3 x 3 matrices M_i so that u_a - sum M_i u_bi is zero when both surfaces
    move together as ONE RIGID BODY, turning included. The node is up to a few tenths of a mm from the triangle (a round shaft's facets against its hole's): with the weights
    alone, turning the joint by w moved the two points apart by w x d, and the stiff link answered with a force. Hundreds of such links held the whole model against turning
    (30 Nov: up to 480 N on its supports, which must carry nothing; V7's model has the same error). Now the triangle's own rotation carries the node along: u_a = u_b + w x d"""
    a, b = rows[:, 0].astype(int), rows[:, 1:4].astype(int); w = rows[:, 4:7]; X = p[b]; d = p[a] - np.einsum('nk,nkc->nc', w, X)
    nn = np.cross(X[:, 1] - X[:, 0], X[:, 2] - X[:, 0]); A2 = np.linalg.norm(nn, axis=1); n = nn / A2[:, None]
    M = np.empty((len(rows), 3, 3, 3)); D = np.zeros((len(rows), 3, 3)); D[:, 0, 1], D[:, 0, 2], D[:, 1, 0], D[:, 1, 2], D[:, 2, 0], D[:, 2, 1] = -d[:, 2], d[:, 1], d[:, 2], -d[:, 0], -d[:, 1], d[:, 0]
    for i in range(3):                                                    # D = [d]x; the triangle's rotation: w = sum ((grad_i x n) n' + n (n x grad_i)' / 2) u_i
        g = np.cross(n, X[:, (i + 2) % 3] - X[:, (i + 1) % 3]) / A2[:, None]
        Om = np.einsum('ni,nj->nij', np.cross(g, n), n) + 0.5 * np.einsum('ni,nj->nij', n, np.cross(n, g))
        M[:, i] = w[:, i, None, None] * np.eye(3) - np.einsum('nij,njk->nik', D, Om)
    return M


def face_out(p, tri3, OPP):
    """outward unit normals of boundary triangles (OPP: triangle -> its tet's fourth vertex, which is inside that part)"""
    n = np.cross(p[tri3[:, 1]] - p[tri3[:, 0]], p[tri3[:, 2]] - p[tri3[:, 0]]); n = n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]
    opp = np.array([OPP[tuple(sorted(int(v) for v in x))] for x in tri3]); n[np.einsum('nc,nc->n', n, p[opp] - p[tri3[:, 0]]) > 0] *= -1.0
    return n


def tri_area(p, t): return 0.5 * np.linalg.norm(np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]]), axis=1)


class Sel:
    """boundary facets of the whole mesh: midpoints m (3, n), outward normals n (3, n), areas, and the part each belongs to"""

    def __init__(self, mesh, lab, names):
        self.mesh = mesh; f = self.bf = mesh.boundary_facets(); pts = mesh.p[:, mesh.facets[:, f]]; self.m = pts.mean(axis=1)
        nrm = np.cross(pts[:, 1] - pts[:, 0], pts[:, 2] - pts[:, 0], axis=0); t2f = mesh.f2t[0, f]; tc = mesh.p[:, mesh.t[:, t2f]].mean(axis=1)
        sg = np.sign(np.sum(nrm * (self.m - tc), axis=0)); sg[sg == 0] = 1; nrm = nrm * sg
        self.area = 0.5 * np.linalg.norm(nrm, axis=0); self.n = nrm / np.maximum(1e-12, np.linalg.norm(nrm, axis=0))
        self.owner = np.array(names)[np.asarray(lab)[t2f]]

    def cyl(self, owner, p0, u, r, t0, t1, tol=0.35):
        u = np.asarray(u, float) / np.linalg.norm(u); d = self.m - np.asarray(p0, float)[:, None]; t = u @ d; radial = d - np.outer(u, t); rr = np.linalg.norm(radial, axis=0)
        nr = np.abs(np.sum(self.n * radial / np.maximum(rr, 1e-9), axis=0))
        return (self.owner == owner) & (np.abs(rr - r) < tol) & (t >= t0 - 0.05) & (t <= t1 + 0.05) & (nr > 0.8)

    def facets(self, mask): return self.bf[mask]


def remote(S, mask, Fv, M=(0.0, 0.0, 0.0), c=None):
    """a force and a moment (about the patch's centroid, or with c the force acts at the point c) spread over a patch, exact on the solver's own quadrature"""
    import skfem as fe
    fb = fe.FacetBasis(S.mesh, fe.ElementVector(fe.ElementTetP2()), facets=S.facets(mask), intorder=3)
    X, w = np.asarray(fb.global_coordinates()), np.asarray(fb.dx); A_ = w.sum()
    cs = np.array([(X[i] * w).sum() / A_ for i in range(3)]); r = X - cs[:, None, None]; rr = (r * r).sum(0)
    J = np.array([[(w * ((i == j) * rr - r[i] * r[j])).sum() for j in range(3)] for i in range(3)])
    Fv = np.asarray(Fv, float); M = np.asarray(M, float)
    if c is not None: M = M + np.cross(np.asarray(c, float) - cs, Fv)
    om = np.linalg.lstsq(J, M, rcond=None)[0]

    def tf(x):
        q = x - cs.reshape(3, *([1] * (x.ndim - 1)))
        return Fv.reshape(3, *([1] * (x.ndim - 1))) / A_ + np.stack([om[1] * q[2] - om[2] * q[1], om[2] * q[0] - om[0] * q[2], om[0] * q[1] - om[1] * q[0]])
    return tf


def boundary_rings(vertices,facets):
    """Trace all exterior and inner edges of an indexed triangle selection, in 3D."""
    from collections import defaultdict
    faces=np.asarray(facets)
    if not len(faces):return []
    edges=np.sort(faces[:,[0,1,1,2,2,0]].reshape(-1,2),axis=1)
    pairs,counts=np.unique(edges,axis=0,return_counts=True)
    links=defaultdict(set)
    for a,b in pairs[counts==1]:
        links[int(a)].add(int(b));links[int(b)].add(int(a))
    rings=[]
    while links:
        first=next(iter(links));i=first;path=[first]
        while True:
            j=min(links[i]);links[i].remove(j);links[j].remove(i)
            for k in (i,j):
                if not links[k]:del links[k]
            if j==first:break
            path.append(j);i=j
        rings.extend(split_pinched(np.asarray(vertices)[path].round(5).tolist()))
    return rings


def split_pinched(ring):
    """(10 Dec) a traced ring that passes one vertex twice (a selection touching itself at a point, a 'pinch') as simple loops: drawn in a
    plane it was a figure eight, an invalid polygon (the front run's LC7 foot). Each loop keeps its order; loops of under 3 points go."""
    out,stack,seen=[],[],{}
    for p in ring:
        key=tuple(p)
        if key in seen:
            k=seen[key];out.append(stack[k:])
            for q in stack[k+1:]:seen.pop(tuple(q),None)
            del stack[k+1:]
        else:
            seen[key]=len(stack);stack.append(p)
    out.append(stack)
    return [loop for loop in out if len(loop)>=3]
