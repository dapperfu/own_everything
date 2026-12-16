"""meshsolid.py — cuts for the 3D-printed parts that the CAD kernel cannot do reliably (curved cord channels): done on watertight meshes (manifold3d), the result sewn back into a
solid made of flat facets. The printed parts are ordered from their meshes (STL) anyway."""
import math
import numpy as np
import manifold3d as mf
import cadquery as cq
from OCP.BRep import BRep_Tool
from OCP.BRepTools import BRepTools
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS
from OCP.gp import gp_Pnt
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakePolygon, BRepBuilderAPI_MakeFace, BRepBuilderAPI_Sewing, BRepBuilderAPI_MakeSolid


def to_manifold(shape, lin=0.02, ang=0.15):
    """one solid -> watertight mesh"""
    sh = shape.wrapped; BRepTools.Clean_s(sh); BRepMesh_IncrementalMesh(sh, lin, False, ang, True)
    P, T, n0 = [], [], 0; fx = TopExp_Explorer(sh, TopAbs_FACE)
    while fx.More():
        f = TopoDS.Face_s(fx.Current()); loc = TopLoc_Location(); tri = BRep_Tool.Triangulation_s(f, loc)
        if tri is not None:
            tr = loc.Transformation(); nb = tri.NbNodes()
            pts = np.array([[q.X(), q.Y(), q.Z()] for q in (tri.Node(i).Transformed(tr) for i in range(1, nb + 1))]); rev = f.Orientation() == TopAbs_REVERSED
            tt = np.array([(lambda a, b, c: (a - 1, c - 1, b - 1) if rev else (a - 1, b - 1, c - 1))(*tri.Triangle(i).Get()) for i in range(1, tri.NbTriangles() + 1)])
            P.append(pts); T.append(tt + n0); n0 += len(pts)
        fx.Next()
    pts, tt = np.vstack(P), np.vstack(T); _, first, inv = np.unique(np.round(pts * 1e5).astype(np.int64), axis=0, return_index=True, return_inverse=True)
    vp, tt = pts[first], inv.reshape(-1)[tt]; tt = tt[(tt[:, 0] != tt[:, 1]) & (tt[:, 1] != tt[:, 2]) & (tt[:, 0] != tt[:, 2])]
    m = mf.Manifold(mf.Mesh(vert_properties=vp.astype(np.float32), tri_verts=tt.astype(np.uint32)))
    assert m.status() == mf.Error.NoError and abs(m.volume() - shape.Volume()) < 0.01 * shape.Volume(), 'mesh of the blank failed: %s' % m.status()
    return m


def _frame(a, b):
    a, b = np.asarray(a, float), np.asarray(b, float); w = b - a; L = np.linalg.norm(w); w = w / L
    r = np.array([1.0, 0, 0]) if abs(w[0]) < 0.9 else np.array([0, 1.0, 0]); u = np.cross(r, w); u /= np.linalg.norm(u); v = np.cross(w, u)
    return np.column_stack([u, v, w, a]), L


def rod(a, b, r0, r1=None, seg=28):
    M, L = _frame(a, b); return mf.Manifold.cylinder(float(L), float(r0), float(r0 if r1 is None else r1), seg).transform(M)


def ball(p, r, seg=28):
    return mf.Manifold.sphere(float(r), seg).translate(tuple(float(v) for v in p))


def tube(P, d, seg=24):
    """a round hole along a smooth list of points: one ring per point, square to the path (rings turned as little as possible from one to the next), flat ends"""
    P = np.asarray(P, float); n = len(P); t = np.gradient(P, axis=0); t /= np.linalg.norm(t, axis=1)[:, None]
    r = np.array([1.0, 0, 0]) if abs(t[0][0]) < 0.9 else np.array([0, 1.0, 0]); u = np.cross(r, t[0]); u /= np.linalg.norm(u); V_ = []
    for k in range(n):
        u = u - t[k] * (u @ t[k]); u /= np.linalg.norm(u); w = np.cross(t[k], u)
        V_ += [P[k] + d / 2 * (math.cos(a) * u + math.sin(a) * w) for a in np.linspace(0, 2 * math.pi, seg, endpoint=False)]
    T_ = []
    for k in range(n - 1):
        for j in range(seg):
            a, b = k * seg + j, k * seg + (j + 1) % seg; c, e = a + seg, b + seg; T_ += [(a, b, e), (a, e, c)]
    i0, i1 = len(V_), len(V_) + 1; V_ += [P[0], P[-1]]; e0 = (n - 1) * seg
    for j in range(seg): T_ += [(i0, (j + 1) % seg, j), (i1, e0 + j, e0 + (j + 1) % seg)]
    m = mf.Manifold(mf.Mesh(vert_properties=np.array(V_, np.float32), tri_verts=np.array(T_, np.uint32)))
    assert m.status() == mf.Error.NoError and m.volume() > 0, 'tube: %s %.1f' % (m.status(), m.volume())
    return m


def to_solid(m):
    """watertight mesh -> solid of flat facets"""
    m = m.simplify(0.012)                                   # merge slivers: every facet stays well above the sewing tolerance
    me = m.to_mesh64(); V_, T_ = np.asarray(me.vert_properties, float)[:, :3], np.asarray(me.tri_verts)
    sew = BRepBuilderAPI_Sewing(2e-5); pts = [gp_Pnt(*map(float, p)) for p in V_]
    for a, b, c in T_:
        area = np.linalg.norm(np.cross(V_[b] - V_[a], V_[c] - V_[a])) / 2
        if area < 1e-9: continue
        poly = BRepBuilderAPI_MakePolygon(pts[a], pts[b], pts[c], True)
        if not poly.IsDone(): continue
        f = BRepBuilderAPI_MakeFace(poly.Wire(), True)
        if f.IsDone(): sew.Add(f.Face())
    sew.Perform(); sh = cq.Shape.cast(sew.SewedShape()); shell = sh if sh.ShapeType() == 'Shell' else sh.Shells()[0]
    s = cq.Solid(BRepBuilderAPI_MakeSolid(shell.wrapped).Solid())
    if s.Volume() < 0: s = cq.Solid(s.wrapped.Reversed())
    return s
