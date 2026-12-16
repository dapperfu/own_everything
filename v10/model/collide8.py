"""collide8.py — interference check of the V8 CAD through every motion. EVERY part is checked (springs, foam, cords, cables
included); intended contacts are listed per part ('allow') and reported with their volumes so they can be reviewed.
Also: ground clearance, lean limit, folded size. Writes ../out/collision8.json. Usage: python collide8.py [motion ...]"""
import os, sys, json, math, time
import numpy as np
import manifold3d as mf
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cad8, kin8
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_FACE, TopAbs_SOLID, TopAbs_REVERSED
from OCP.BRep import BRep_Tool
from OCP.BRepTools import BRepTools
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'out')
VOL_TOL = 0.5

def tess(shape, lin=0.06, ang=0.3):
    sh = shape.wrapped
    BRepTools.Clean_s(sh)                        # drop any earlier mesh, so 'lin' really changes it
    BRepMesh_IncrementalMesh(sh, lin, False, ang, True)
    sols = []
    sx = TopExp_Explorer(sh, TopAbs_SOLID)
    while sx.More():
        P, T, n0 = [], [], 0
        fx = TopExp_Explorer(sx.Current(), TopAbs_FACE)
        while fx.More():
            f = TopoDS.Face_s(fx.Current()); loc = TopLoc_Location(); tri = BRep_Tool.Triangulation_s(f, loc)
            if tri is not None:
                tr = loc.Transformation(); nb = tri.NbNodes()
                pts = np.array([[tri.Node(i).Transformed(tr).X(), tri.Node(i).Transformed(tr).Y(), tri.Node(i).Transformed(tr).Z()] for i in range(1, nb + 1)])
                rev = f.Orientation() == TopAbs_REVERSED
                tt = np.array([(lambda a, b, c: (a - 1, c - 1, b - 1) if rev else (a - 1, b - 1, c - 1))(*tri.Triangle(i).Get()) for i in range(1, tri.NbTriangles() + 1)])
                if len(tt): P.append(pts); T.append(tt + n0); n0 += len(pts)
            fx.Next()
        if P:
            pts = np.vstack(P); tt = np.vstack(T)
            key = np.round(pts * 2e4).astype(np.int64)
            _, inv = np.unique(key, axis=0, return_inverse=True)
            inv = inv.reshape(-1); uniq, first = np.unique(inv, return_index=True)
            vp = pts[first]; tt = inv[tt]
            good = (tt[:, 0] != tt[:, 1]) & (tt[:, 1] != tt[:, 2]) & (tt[:, 0] != tt[:, 2])
            sols.append((vp, tt[good]))
        sx.Next()
    return sols

def manifold_of(sols, M=None):
    ms = []
    for vp, tt in sols:
        v = vp if M is None else vp @ M[:3, :3].T + M[:3, 3]
        m = mf.Manifold(mf.Mesh(vert_properties=v.astype(np.float32), tri_verts=tt.astype(np.uint32)))
        if m.status() == mf.Error.NoError and not m.is_empty(): ms.append(m)
    if not ms: return None
    return ms[0] if len(ms) == 1 else mf.Manifold.batch_boolean(ms, mf.OpType.Add)

def measure_seated_contact(first, second):
    """Use the installed solids on a mesh hit. A failed solid calculation leaves the mesh finding open."""
    try:
        intersection = first.intersect(second)
        volume = intersection.Volume()
        if math.isfinite(volume) and volume >= -1.e-7 and intersection.isValid():
            return max(0.0, volume)
    except (ValueError, RuntimeError):
        pass
    return None


def main(only_motions=None):
    t0 = time.time()
    parts = cad8.build()
    import cad8_mid as _MID, cad8_latch as _LA
    kin8.set_lock(_MID.LOCK_A, _MID.LK["rel"], _MID.LOCK_TWIST); kin8.set_latch(_LA.LT['travel'], _LA.LT['moves'])
    P = []
    shapes = {p.id:p.shape for p in parts}
    bad = []
    for p in parts:
        # a part that cannot be meshed is never skipped silently: try finer and coarser meshes first, and fail at the end if none works
        for lin in ((0.03, 0.06, 0.015) if p.bom in ('pin16', 'bar20', 'bush20', 'RU85', 'axscrew70', 'axscrew100') else (0.06, 0.03, 0.1, 0.015, 0.2)):
            sols = tess(p.shape, lin)
            m = manifold_of(sols)
            if m is not None and abs(m.volume() - p.shape.Volume()) < 0.03 * p.shape.Volume() + 1.0: break
            m = None
        if m is None: bad.append(p.id); continue
        al = set(p.allow or [])
        P.append(dict(id=p.id, name=p.name, body=p.body, bom=p.bom, allow=al, sols=sols, m=m))
    print('%d parts meshed, %d failed %s  (%.0fs)' % (len(P), len(bad), bad[:8], time.time() - t0))
    def allowed(a, b): return b['id'] in a['allow'] or a['id'] in b['allow'] or (a['bom'] == 'wiring' and b['bom'] == 'wiring')   # harness wires lie on each other (tied)
    report = dict(failed_mesh=bad, motions={}, allowed=[], seatedSolidChecks=[])
    def check(st, pairs_filter):
        T = kin8.poses(st)
        tm = []
        for p in P:
            M = T[p['body']]
            if np.allclose(M, np.eye(4)): m = p['m']
            else: m = p['m'].transform(M[:3, :].astype(np.float64))
            b = m.bounding_box(); tm.append((m, np.array(b[:3]), np.array(b[3:])))
        hits, allows = [], []
        n = len(P)
        for i in range(n):
            for j in range(i + 1, n):
                if not pairs_filter(P[i], P[j]): continue
                (mi, lo_i, hi_i), (mj, lo_j, hi_j) = tm[i], tm[j]
                if np.any(lo_i > hi_j + 0.01) or np.any(lo_j > hi_i + 0.01): continue
                v = (mi ^ mj).volume()
                if v > VOL_TOL:
                    a,b=P[i],P[j]
                    is_allowed=allowed(a,b)
                    if not st and not is_allowed and np.array_equal(T[a['body']],np.eye(4)) and np.array_equal(T[b['body']],np.eye(4)):
                        exact=measure_seated_contact(shapes[a['id']],shapes[b['id']])
                        report['seatedSolidChecks'].append(dict(parts=[a['id'],b['id']],meshMm3=round(v,5),solidMm3=exact))
                        if exact is not None:v=exact
                    if v>VOL_TOL:
                        (allows if is_allowed else hits).append((a['id'],b['id'],round(v,2)))
        return hits, allows, tm
    vol0 = {}
    # static (riding) — every pair
    hits, allows, tm = check({}, lambda a, b: True)
    report['static'] = hits; report['allowed'] = allows; vol0 = {(a, b): v for a, b, v in allows}; grow = {}
    print('STATIC clashes: %d   allowed contacts: %d' % (len(hits), len(allows)))
    for h in sorted(hits, key=lambda h: -h[2])[:60]: print('   CLASH', h)
    # ground clearance + lean (riding pose)
    low = []
    for p, (m, lo, hi) in zip(P, tm):
        if p['bom'] in ('wheel',): continue
        low.append((round(float(lo[1]), 1), p['id']))
    low.sort(); report['lowest'] = low[:8]
    print('lowest parts:', low[:6])
    rc = 25.0
    worst = None
    for p in P:
        if p['bom'] == 'wheel': continue
        for vp, tt in p['sols']:
            z = np.abs(vp[:, 2]); y = vp[:, 1]
            # largest lean phi where rc + (y - rc) cos phi - |z| sin phi >= 0
            for phi in np.arange(30.0, 60.01, 0.25):
                h = rc + (y - rc) * math.cos(phi * math.pi / 180) - z * math.sin(phi * math.pi / 180)
                if h.min() <= 0:
                    if worst is None or phi < worst[0]: worst = (phi, p['id'])
                    break
    report['lean_limit'] = worst; print('lean limit:', worst)
    # lean WITH steering: the steered bodies turned about the steering axis, the board rolled about the crown line; signed z (lean right = +z down)
    lean_steer = []
    STEERED = ('steer', 'fwheel', 'yoke', 'espr_l', 'espr_r')
    for s_ in (-45.0, -30.0, -15.0, 0.0, 15.0, 30.0, 45.0):
        T = kin8.poses(dict(steer=s_))
        for side in (1, -1):
            best = None
            for p in P:
                if p['bom'] == 'wheel': continue
                M = T[p['body']] if p['body'] in STEERED else np.eye(4)
                for vp, tt in p['sols']:
                    v4 = vp @ M[:3, :3].T + M[:3, 3]
                    z = side * v4[:, 2]; y = v4[:, 1]
                    for phi in np.arange(30.0, 70.01, 0.25):
                        h = rc + (y - rc) * math.cos(phi * math.pi / 180) - z * math.sin(phi * math.pi / 180)
                        if h.min() <= 0:
                            if best is None or phi < best[0]: best = (float(phi), p['id'])
                            break
                        if best is not None and phi >= best[0]: break
            lean_steer.append(dict(steer=s_, side='right' if side > 0 else 'left', lean=best[0], part=best[1]))
    report['lean_steer'] = lean_steer
    print('lean with steering:', [(d['steer'], d['side'], d['lean'], d['part']) for d in lean_steer])
    # motions: only pairs whose relative pose changes
    moving_static = lambda st: None
    for key, desc, states in kin8.motions():
        if only_motions and key not in only_motions: continue
        clashes = {}
        for st in states:
            T = kin8.poses(st)
            def flt(a, b, T=T):
                Ma, Mb = T[a['body']], T[b['body']]
                return not np.allclose(Ma, Mb)
            h, al, _ = check(st, flt)
            for x in h:
                k2 = (x[0], x[1]); clashes[k2] = max(clashes.get(k2, 0), x[2])
            for x in al:                                             # an intended overlap must not grow while the parts move: that would hide a real clash
                k2 = (x[0], x[1])
                if x[2] > vol0.get(k2, 0.0) * 1.05 + 1.0 and x[2] > grow.get((key,) + k2, (0.0,))[0]: grow[(key,) + k2] = (x[2], vol0.get(k2, 0.0), {k: v for k, v in st.items() if v})
        report['motions'][key] = [dict(a=k[0], b=k[1], vol=v) for k, v in sorted(clashes.items(), key=lambda kv: -kv[1])]
        print('%-14s %3d poses  clashes %d  %s' % (key, len(states), len(clashes), sorted(clashes.items(), key=lambda kv: -kv[1])[:12]))
    T = kin8.poses(dict(hlock=1, fold=180, wheel=1)); lo, hi = np.full(3, 1e9), np.full(3, -1e9); ext = {}
    for p in P:
        for vp, tt in p['sols']:
            v = vp @ T[p['body']][:3, :3].T + T[p['body']][:3, 3]
            for k in range(3):
                if v[:, k].min() < lo[k]: lo[k] = v[:, k].min(); ext['-' + 'xyz'[k]] = p['id']
                if v[:, k].max() > hi[k]: hi[k] = v[:, k].max(); ext['+' + 'xyz'[k]] = p['id']
    report['folded_size'] = dict(size=[round(float(v), 1) for v in hi - lo], lo=lo.tolist(), hi=hi.tolist(), by=ext)
    print('FOLDED SIZE (length x thickness x width):', report['folded_size']['size'], ext)
    report['allowed_growing'] = [dict(motion=k[0], a=k[1], b=k[2], vol=v[0], riding=v[1], at=v[2]) for k, v in sorted(grow.items(), key=lambda kv: -kv[1][0])]
    for x in report['allowed_growing']: print('   allowed, but grows while it moves: %s: %s ~ %s %.1f mm3 (riding %.1f) at %s' % (x['motion'], x['a'], x['b'], x['vol'], x['riding'], x['at']))
    json.dump(report, open(os.path.join(OUT, 'collision8.json'), 'w'), indent=1, default=str)
    nm = sum(len(v) for v in report['motions'].values()); print('CLASH CHECK: %s (%d parked, %d moving, %d parts not meshed)  done %.0fs' % ('FAIL' if hits or nm or bad else 'pass', len(hits), nm, len(bad), time.time() - t0))
    return 1 if hits or nm or bad else 0

if __name__ == '__main__':
    sys.exit(main(sys.argv[1:] or None))
