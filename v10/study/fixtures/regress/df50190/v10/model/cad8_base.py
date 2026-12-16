""""""
import math, json, os, sys
import numpy as np
import cadquery as cq
from cadquery import Vector as V
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadlib as L
from cadlib import box, cyl, cone, place, compound
from OCP.gp import gp_Trsf
HERE = os.path.dirname(os.path.abspath(__file__))
DES = json.load(open(os.path.join(HERE, '..', 'out', 'design.json')))
D2R = math.pi / 180
PT = DES['PARTS']
(W, XH, Y0, R) = (DES['W'], DES['XH'], DES['Y0'], DES['R'])
RG = DES['RG']
(YT, YDU, YKB) = (DES['y_top'], DES['Y_DU'], DES['Y_KB'])
(TD, TR, TK, TH) = (DES['T_DECK'], DES['T_RAIL'], DES['T_KEEL'], DES['T_HATCH'])
(U, N) = (DES['U'], DES['N'])
TRAIL = DES['TRAIL']
G0 = (W + TRAIL, 0.0, 0.0)
MOT = DES['MOT']
BELT_C = DES['BELT_C']
BELT_ZC = DES['BELT_ZC']
MFZ = DES['MOTOR_FACE_Z']
(X_R, X_F) = (DES['X_R'], DES['X_F'])
(BAY_X0, BAY_X1) = DES['BAY']
(ZR0, ZR1) = (88.0, 98.0)
HINGE_SHIM = 1.0
(ZLW0, ZLW1) = (99.0, 107.0)
(ZLV0, ZLV1) = (78.0, 88.0)
DECK_HW = 116.0
TAP_DRILL = {3: 2.5, 4: 3.3, 5: 4.2, 6: 5.0, 8: 6.8, 10: 8.5, 12: 10.2, 16: 14.0}
TAP = {k: round(v + 0.05, 2) for (k, v) in TAP_DRILL.items()}
CLR = {3: 3.4, 4: 4.5, 5: 5.5, 6: 6.6, 8: 9.0, 10: 11.0, 12: 13.5, 16: 17.5}
PEM = {'CLS-M4-1': dict(d=4, A=0.97, C=5.38, E=7.87, T=2.0, hole=5.41, tmin=1.0), 'CLS-M4-2': dict(d=4, A=1.38, C=5.38, E=7.87, T=2.0, hole=5.41, tmin=1.4), 'CLS-M5-1': dict(d=5, A=0.97, C=6.33, E=8.64, T=2.0, hole=6.35, tmin=1.0), 'CLS-M5-2': dict(d=5, A=1.38, C=6.33, E=8.64, T=2.0, hole=6.35, tmin=1.4), 'SP-M4-2': dict(d=4, A=1.38, C=5.38, E=7.87, T=2.0, hole=5.41, tmin=1.4), 'SP-M6-2': dict(d=6, A=2.21, C=8.73, E=11.18, T=4.08, hole=8.75, tmin=2.29), 'CLS-M6-2': dict(d=6, A=2.21, C=8.73, E=11.18, T=4.08, hole=8.75, tmin=2.29), 'S-M5-2': dict(d=5, A=1.38, C=6.33, E=8.64, T=2.0, hole=6.35, tmin=1.4), 'CLS-M8-2': dict(d=8, A=2.21, C=10.47, E=14.0, T=6.0, hole=10.5, tmin=2.29)}

def pem_hole_r(spec):
    """"""
    return PEM[spec]['hole'] / 2 + 0.02

def pem_nut(spec, c, n):
    """"""
    s = PEM[spec]
    c = np.asarray(c, float)
    n = np.asarray(n, float)
    n = n / np.linalg.norm(n)
    P_ = lambda t: tuple((float(v) for v in c + n * t))
    return cyl(s['E'] / 2, P_(0.0), P_(s['T'])).fuse(cyl(s['C'] / 2, P_(-s['A']), P_(0.0))).cut(cyl(TAP[s['d']] / 2, P_(-s['A'] - 1.0), P_(s['T'] + 1.0)))
COL = dict(alu=(0.76, 0.78, 0.81), alu_dark=(0.3, 0.31, 0.33), anod=(0.16, 0.17, 0.19), deck=(0.62, 0.64, 0.67), grip=(0.12, 0.12, 0.13), steel=(0.62, 0.64, 0.67), blk=(0.12, 0.12, 0.13), tyre=(0.08, 0.08, 0.09), rim=(0.8, 0.81, 0.83), batt=(0.11, 0.38, 0.82), red=(0.78, 0.1, 0.08), yellow=(0.95, 0.74, 0.1), print=(0.24, 0.25, 0.27), rubber=(0.13, 0.13, 0.14), spring=(0.55, 0.57, 0.6), purple=(0.42, 0.26, 0.6), blue=(0.1, 0.3, 0.62), pcb=(0.07, 0.07, 0.08), foam=(0.2, 0.2, 0.22), white=(0.92, 0.92, 0.9), arm=(0.7, 0.52, 0.18), brass=(0.8, 0.62, 0.25), sheet=(0.48, 0.5, 0.53), stl=(0.36, 0.38, 0.41), pom=(0.93, 0.93, 0.9))

def mloc(rows):
    t = gp_Trsf()
    t.SetValues(rows[0][0], rows[0][1], rows[0][2], rows[0][3], rows[1][0], rows[1][1], rows[1][2], rows[1][3], rows[2][0], rows[2][1], rows[2][2], rows[2][3])
    return cq.Location(t)

def at(x, y, z, ax=(0, 0, 1), up=None):
    """"""
    ax = V(*ax).normalized()
    ref = V(1, 0, 0) if abs(ax.x) < 0.9 else V(0, 1, 0)
    xd = up and V(*up) or ref.cross(ax).normalized()
    yd = ax.cross(xd)
    return mloc([[xd.x, yd.x, ax.x, x], [xd.y, yd.y, ax.y, y], [xd.z, yd.z, ax.z, z]])
PARTS = []
HOLES = []

class Part:

    def __init__(s, pid, name, body, bom, shape, mat=None, mass=None, color=None, file=None, coll=True, proc=None, allow=None, ports=None, note='', flex=False, proto=None, loc=None, bend=None, fea=None):
        (s.id, s.name, s.body, s.bom, s.shape, s.mat, s.mass, s.color, s.file, s.coll) = (pid, name, body, bom, shape, mat, mass, color, file, coll)
        (s.proc, s.allow, s.ports, s.note, s.flex, s.proto, s.loc, s.bend, s.fea) = (proc, allow or [], ports or [], note, flex, proto, loc, bend, fea)

def add(pid, name, body, bom, shape, **kw):
    assert not any((p.id == pid for p in PARTS)), 'duplicate part id ' + pid
    p = Part(pid, name, body, bom, shape, **kw)
    PARTS.append(p)
    return p

def get(pid):
    for p in PARTS:
        if p.id == pid:
            return p
    raise KeyError(pid)
FASTENERS = {}

def fastener(kind, d, L_=None, loc=None, body='rear', bom='screws', name=None, into=None, holes=None):
    """"""
    key = '%s_M%d%s' % (kind, d, 'x%g' % L_ if L_ else '')
    if key not in FASTENERS:
        FASTENERS[key] = {'shcs': lambda : L.shcs(d, L_), 'hbolt': lambda : L.hbolt(d, L_), 'bhcs': lambda : L.bhcs(d, L_), 'bhcsf': lambda : L.bhcsf(d, L_), 'fhcs': lambda : L.fhcs(d, L_), 'nyloc': lambda : L.nyloc(d), 'lhcs': lambda : L.lhcs(d, L_), 'washer': lambda : L.washer(d), 'washerL': lambda : L.washer(d, True), 'rivnut': lambda : L.rivnut(d), 'fnut': lambda : L.fnut(d), 'hnut': lambda : L.hnut(d), 'tnut': lambda : L.hnut(d, True)}[kind]()
    n = sum((1 for p in PARTS if p.proto == key)) + 1
    pid = '%s_%d' % (key, n)
    allow = [into] if isinstance(into, str) else list(into or [])
    if holes:
        allow += [k for k in holes if k not in allow]
    part = add(pid, name or key.replace('_', ' '), body, bom, place(FASTENERS[key], loc), mat='steel', color=COL['steel'] if kind != 'rivnut' else COL['alu'], proto=key, loc=loc, coll=kind != 'rivnut', allow=allow)
    if holes and kind in ('shcs', 'bhcs', 'bhcsf', 'fhcs', 'lhcs', 'hbolt'):
        from OCP.gp import gp_Dir, gp_Pnt
        T = loc.wrapped.Transformation()
        o = gp_Pnt(0, 0, 0).Transformed(T)
        zd = gp_Dir(0, 0, 1).Transformed(T)
        HOLES.append(dict(fid=pid, d=float(d), p=[o.X(), o.Y(), o.Z()], a=[zd.X(), zd.Y(), zd.Z()], L=float(L_ or 0.0), parts=dict(holes), kind=kind))
    return part

def pin_hole(fid, d, p, a, Lp, holes, td=None):
    """"""
    a = np.array(a, float)
    a = a / np.linalg.norm(a)
    HOLES.append(dict(fid=fid, d=float(d), p=list(map(float, p)), a=a.tolist(), L=float(Lp), parts=dict(holes), kind='pin', td=None if td is None else float(td)))

def csk(p, inward, d, depth=None, dk_cut=None):
    (dk, k) = (L.ISO10642[d][0], L.ISO10642[d][1])
    if dk_cut:
        dk = dk_cut - 1.3
    q = (p[0] + inward[0] * (depth or k), p[1] + inward[1] * (depth or k), p[2] + inward[2] * (depth or k))
    a = (p[0] - inward[0] * 0.5, p[1] - inward[1] * 0.5, p[2] - inward[2] * 0.5)
    return cone(dk / 2 + 0.65, dk / 2 + 0.15 - (depth or k), a, q)

def offset_poly(pts, d):
    """"""
    out = []
    n = len(pts)
    for i in range(n):
        if i == 0:
            (a, b) = (pts[0], pts[1])
        elif i == n - 1:
            (a, b) = (pts[-2], pts[-1])
        else:
            (a, b) = (pts[i - 1], pts[i + 1])
        (dx, dy) = (b[0] - a[0], b[1] - a[1])
        L_ = math.hypot(dx, dy)
        (nx, ny) = (-dy / L_, dx / L_)
        if 0 < i < n - 1:
            d0 = (pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1])
            d1 = (pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
            (l0, l1) = (math.hypot(*d0), math.hypot(*d1))
            n0 = (-d0[1] / l0, d0[0] / l0)
            n1 = (-d1[1] / l1, d1[0] / l1)
            m = (n0[0] + n1[0], n0[1] + n1[1])
            lm = math.hypot(*m)
            m = (m[0] / lm, m[1] / lm)
            cosh = m[0] * n0[0] + m[1] * n0[1]
            (nx, ny) = (m[0] / cosh, m[1] / cosh)
        out.append((pts[i][0] + nx * d, pts[i][1] + ny * d))
    return out

def arc(cx, cy, r, a0, a1, n=16):
    return [(cx + r * math.cos((a0 + (a1 - a0) * k / n) * D2R), cy + r * math.sin((a0 + (a1 - a0) * k / n) * D2R)) for k in range(n + 1)]

def dedupe(pts, tol=0.05):
    out = []
    for p in pts:
        if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > tol:
            out.append(p)
    if len(out) > 2 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) < tol:
        out.pop()
    return out

def round_poly(pts, r, n=8):
    """"""
    out = []
    m = len(pts)
    for i in range(m):
        (p0, p1, p2) = (np.array(pts[i - 1], float), np.array(pts[i], float), np.array(pts[(i + 1) % m], float))
        (a, b) = (p0 - p1, p2 - p1)
        (la, lb) = (np.linalg.norm(a), np.linalg.norm(b))
        if la < 1e-06 or lb < 1e-06:
            continue
        (a, b) = (a / la, b / lb)
        cosang = float(np.clip(a @ b, -1, 1))
        ang = math.acos(cosang)
        if ang > math.radians(178) or ang < math.radians(2):
            out.append(tuple(p1))
            continue
        rr = min(r, 0.45 * la * math.tan(ang / 2), 0.45 * lb * math.tan(ang / 2))
        dd = rr / math.tan(ang / 2)
        (t0, t1) = (p1 + a * dd, p1 + b * dd)
        bis = a + b
        bis = bis / np.linalg.norm(bis)
        c = p1 + bis * rr / math.sin(ang / 2)
        a0 = math.atan2(t0[1] - c[1], t0[0] - c[0])
        a1 = math.atan2(t1[1] - c[1], t1[0] - c[0])
        da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
        for k in range(n + 1):
            q = a0 + da * k / n
            out.append((c[0] + rr * math.cos(q), c[1] + rr * math.sin(q)))
    return dedupe(out)

def plate_xy(outline, z0, z1, holes=()):
    """"""
    s = L.extrude_xy(outline, z0, z1)
    for (x, y, dd) in holes:
        s = s.cut(cyl(dd / 2, (x, y, z0 - 1), (x, y, z1 + 1)))
    return s

def mirror_z(shape):
    return L.mirror_fix(shape.mirror('XY'))

def tab_slot(x, y, w, h, ang, r):
    """"""
    from shapely.geometry import Point, Polygon
    from shapely.ops import unary_union
    from shapely.affinity import rotate, translate
    k = r / math.sqrt(2.0) - 0.15
    g = unary_union([Polygon([(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)])] + [Point(sx * (w / 2 - k), sy * (h / 2 - k)).buffer(r, 32) for sx in (-1, 1) for sy in (-1, 1)])
    return translate(rotate(g, ang, origin=(0.0, 0.0)), x, y)

def ease_inside(poly, r):
    """"""
    return poly.buffer(r, join_style=2, mitre_limit=10.0).buffer(-r, 32).buffer(0)

def fillet_inner(shape, r, pred):
    es = [e for e in shape.Edges() if pred(e)]
    return L.fillet_try(shape, r, es) if es else shape
DECK_END_GAP = 0.5

def deck_top_line(half):
    """"""
    if half == 'rear':
        k = [tuple(p) for p in DES['KR_PTS']]
        return [(XH - DECK_END_GAP, YT)] + k[1:]
    k = [tuple(p) for p in DES['KF_PTS']]
    return [(XH + DECK_END_GAP, YT)] + k[1:]

def deck_under_line(half):
    top = deck_top_line(half)
    return offset_poly(top, TD if half == 'rear' else -TD)

def y_under(half, x):
    pts = sorted(deck_under_line(half))
    for ((xa, ya), (xb, yb)) in zip(pts[:-1], pts[1:]):
        if xa <= x <= xb:
            return ya + (yb - ya) * (x - xa) / max(1e-09, xb - xa)
    return pts[0][1] if x < pts[0][0] else pts[-1][1]

def under_poly(half, x0, x1, step=2.0):
    n = max(2, int(abs(x1 - x0) / step) + 1)
    return [(x0 + (x1 - x0) * i / (n - 1), y_under(half, x0 + (x1 - x0) * i / (n - 1))) for i in range(n)]
AXF = mloc([[0, N[0], U[0], G0[0]], [0, N[1], U[1], G0[1]], [1, 0, 0, 0]])

def apt(t):
    return (G0[0] + U[0] * t, G0[1] + U[1] * t, 0.0)

def apol(t, rho, ang):
    """"""
    a = ang * D2R
    q = apt(t)
    return (q[0] + N[0] * rho * math.cos(a), q[1] + N[1] * rho * math.cos(a), rho * math.sin(a))

def atnz(t, n, z):
    return (G0[0] + U[0] * t + N[0] * n, G0[1] + U[1] * t + N[1] * n, z)

def acyl(t0, t1, r, ri=0.0):
    sh = cq.Solid.makeCylinder(r, t1 - t0, V(0, 0, t0), V(0, 0, 1))
    if ri:
        sh = sh.cut(cq.Solid.makeCylinder(ri, t1 - t0 + 2, V(0, 0, t0 - 1), V(0, 0, 1)))
    return sh.moved(AXF)

def aplate(pts_zn, t0, t1):
    """"""
    return L._extrude_prof(cq.Workplane('XY'), pts_zn, t1 - t0).translate(V(0, 0, t0)).moved(AXF)

def shoulder_screw(ds, Ls, dk, k, dthr, lthr, p_head, axis):
    """"""
    P = np.array(p_head, float)
    A = np.array(axis, float)
    A = A / np.linalg.norm(A)
    q = lambda t_: tuple(P + A * t_)
    return cyl(dk / 2, q(-k), q(0.0)).fuse(cyl(ds / 2, q(0.0), q(Ls))).fuse(cyl(dthr / 2 * 0.92, q(Ls), q(Ls + lthr)))
ISO7379 = {6: dict(dk=10.0, k=4.5, d=5, lt=9.5), 8: dict(dk=13.0, k=5.5, d=6, lt=11.0), 10: dict(dk=16.0, k=7.0, d=8, lt=13.0), 12: dict(dk=18.0, k=8.0, d=10, lt=16.0), 16: dict(dk=24.0, k=10.0, d=12, lt=18.0), 20: dict(dk=30.0, k=14.0, d=16, lt=22.0)}

def belt_lower_outer():
    """"""
    (r1, r2) = (PT['n_wheel'] * 5.0 / (2 * math.pi), PT['n_motor'] * 5.0 / (2 * math.pi))
    (c1, c2) = ((0.0, Y0), (MOT[0], MOT[1]))
    d = math.hypot(c2[0] - c1[0], c2[1] - c1[1])
    phi = math.atan2(c2[1] - c1[1], c2[0] - c1[0])
    al = math.acos((r1 - r2) / d)
    (nx, ny) = (math.cos(phi - al), math.sin(phi - al))
    return ((c1[0] + (r1 + 1.15) * nx, c1[1] + (r1 + 1.15) * ny), (c2[0] + (r2 + 1.15) * nx, c2[1] + (r2 + 1.15) * ny))

def belt_low(x):
    ((xa, ya), (xb, yb)) = belt_lower_outer()
    return ya + (x - xa) * (yb - ya) / (xb - xa)
BG_X = (62.0, 223.5)
(BG_GAP, BG_T) = (3.0, 2.0)

def guard_floor(x):
    """"""
    return belt_low(x) - BG_GAP - BG_T
PAN_T = 3.0
PAN_Y = DES['GUARD_BOTTOM'] - (PAN_T - 2.0)
PAN_WALL_TOP = (219.0, 79.0)
PAN_WALL_DEG = 75.0
PAN_XF = BAY_X1 + 1.5
RAMP = dict(deg=70.0, x_top=298.5)

def _ramp_pts():
    a = math.radians(RAMP['deg'])
    xt0 = RAMP['x_top'] - (YKB - PAN_Y) / math.tan(a)
    (qx, qy) = (xt0 + PAN_T * math.sin(a), PAN_Y + PAN_T - PAN_T * math.cos(a))
    return ((qx - (qy - PAN_Y) / math.tan(a), PAN_Y), (qx + (YKB - qy) / math.tan(a), YKB))
PAN_PTS = [PAN_WALL_TOP, (PAN_WALL_TOP[0] + (PAN_WALL_TOP[1] - PAN_Y) / math.tan(math.radians(PAN_WALL_DEG)), PAN_Y), *_ramp_pts(), (PAN_XF, YKB)]
assert guard_floor(PAN_WALL_TOP[0]) - (PAN_WALL_TOP[1] + PAN_T * math.cos(math.radians(PAN_WALL_DEG))) >= 1.0, 'pan wall into the guard floor'
SEAL = dict(w=9.0, h=5.5, gap=3.0)
Y_HK = YKB + PAN_T + SEAL['gap']
HATCH = dict(rear=((285.8, -73.0), (285.8, 77.0)), fl=((-84.4, -36.0), (63.0, 84.4)), fl_r=14.0, lug=((-84.4, -62.0), (69.5, 84.4)), lug_L=25.5, slot=(3.0, 10.0), front=((500.0, -34.0), (500.0, 30.0)), fl_f=41.5, rub=(15.0, 5.3, 3.0), head=(20.0, 4.0), Ls=12.0)
SIDE = dict(t=2.0, tape=1.1, x0=275.0)
TOPS = dict(w=10.0, t=2.0, gap=1.2)
Y_BOX = YDU - TOPS['gap']
TAPE_T = 1.2
SIDE_IN = ZR0 - SIDE['tape'] - SIDE['t']

def pan_bottom(x):
    P = PAN_PTS
    if x <= P[0][0]:
        return P[0][1]
    for ((xa, ya), (xb, yb)) in zip(P[:-1], P[1:]):
        if xa <= x <= xb:
            return ya + (x - xa) * (yb - ya) / (xb - xa)
    return P[-1][1]

def pan_top(x):
    """"""
    P = PAN_PTS
    for ((xa, ya), (xb, yb)) in zip(P[:-1], P[1:]):
        if xa <= x <= xb:
            return pan_bottom(x) + PAN_T / math.cos(math.atan2(abs(yb - ya), xb - xa))
    return pan_bottom(x) + PAN_T

def arc_slot(c, R, a0, a1, r, step=0.5):
    """"""
    from shapely.geometry import Polygon
    sg = 1.0 if a1 >= a0 else -1.0
    n = max(2, int(abs(a1 - a0) / step) + 1)

    def U(a):
        return (math.cos(math.radians(a)), math.sin(math.radians(a)))
    pts = [(c[0] + (R + r) * U(a)[0], c[1] + (R + r) * U(a)[1]) for a in np.linspace(a0, a1, n)]
    e1 = (c[0] + R * U(a1)[0], c[1] + R * U(a1)[1])
    pts += [(e1[0] + r * U(a1 + sg * k)[0], e1[1] + r * U(a1 + sg * k)[1]) for k in np.linspace(0.0, 180.0, 73)[1:-1]]
    pts += [(c[0] + (R - r) * U(a)[0], c[1] + (R - r) * U(a)[1]) for a in np.linspace(a1, a0, n)]
    e0 = (c[0] + R * U(a0)[0], c[1] + R * U(a0)[1])
    pts += [(e0[0] + r * U(a0 + 180.0 + sg * k)[0], e0[1] + r * U(a0 + 180.0 + sg * k)[1]) for k in np.linspace(0.0, 180.0, 73)[1:-1]]
    return Polygon(pts).buffer(0)
(EX_, EY_, EZ_) = (np.array([1.0, 0.0, 0.0]), np.array([0.0, 1.0, 0.0]), np.array([0.0, 0.0, 1.0]))
(UV, NV, GV) = (np.array(U, float), np.array(N, float), np.array(G0, float))
PLATES = []
(TEES, TABS) = ([], [])

def unit(v):
    v = np.asarray(v, float)
    return v / np.linalg.norm(v)

class Plate:
    """"""

    def __init__(s, pid, name, body, geom, o, eu, ev, t, mat='al6061', file=None, proc='LASER', color=None, bom=None, allow=None, mirror_ok=True):
        assert not any((q.id == pid for q in PLATES)), 'duplicate plate ' + pid
        (s.id, s.name, s.body, s.geom, s.t) = (pid, name, body, geom, float(t))
        (s.o, s.eu, s.ev) = (np.asarray(o, float), unit(eu), unit(ev))
        s.ew = np.cross(s.eu, s.ev)
        assert abs(s.eu @ s.ev) < 1e-09, 'plate axes not square: ' + pid
        (s.mat, s.file, s.proc, s.color, s.bom, s.allow) = (mat, file or pid, proc, color, bom or (file or pid), set(allow or []))
        (s.adds, s.cuts, s.holes, s.csks) = ([], [], [], [])
        PLATES.append(s)

    def uv(s, p):
        q = np.asarray(p, float) - s.o
        return (float(q @ s.eu), float(q @ s.ev))

    def w(s, p):
        return float((np.asarray(p, float) - s.o) @ s.ew)

    def pt(s, u, v, w=0.0):
        return s.o + s.eu * u + s.ev * v + s.ew * w

    def d2(s, d):
        d = np.asarray(d, float)
        return np.array([d @ s.eu, d @ s.ev])

    def add_shape(s, g):
        s.adds.append(g)

    def cut(s, g):
        s.cuts.append(g)

    def hole(s, u, v, d, kind='clr'):
        s.holes.append((float(u), float(v), float(d), kind))

    def hole3(s, p, d, kind='clr'):
        s.hole(*s.uv(p), d, kind)

    def tap3(s, p, m):
        s.hole(*s.uv(p), TAP[m], 'tap%d' % m)

    def csk3(s, p, m):
        (u, v) = s.uv(p)
        s.csks.append((u, v, m, s.w(p) > s.t / 2))
        s.hole(u, v, CLR[m], 'csk%d' % m)

    def flat(s, holes=False):
        """"""
        from shapely.ops import unary_union
        from shapely.geometry import Point, Polygon
        g = unary_union([s.geom] + s.adds).buffer(0)
        if s.cuts:
            g = g.difference(unary_union(s.cuts)).buffer(0)
        if holes and s.holes:
            g = g.difference(unary_union([Point(u, v).buffer(d / 2, 32) for (u, v, d, _) in s.holes]))
        if g.geom_type != 'Polygon':
            parts = sorted(g.geoms, key=lambda q: -q.area)
            assert sum((q.area for q in parts[1:])) < 0.5, 'plate %s falls apart: %s' % (s.id, [round(q.area, 1) for q in parts])
            g = parts[0]
        ring = lambda r: dedupe([tuple(q) for q in list(r.coords)[:-1]], 0.004)
        g = Polygon(ring(g.exterior), [ring(r) for r in g.interiors])
        assert g.is_valid, 'plate %s: outline not valid' % s.id
        return g

    def solid(s):
        g = s.flat()
        ring = lambda r: [tuple(q) for q in list(r.coords)[:-1]]
        sh = L._extrude_prof(cq.Workplane('XY'), ring(g.exterior), s.t)
        for r in g.interiors:
            c = L._extrude_prof(cq.Workplane('XY'), ring(r), s.t + 2.0).translate(V(0, 0, -1.0))
            sh = sh.cut(c)
        for (u, v, d, _) in s.holes:
            sh = sh.cut(cyl(d / 2, (u, v, -1.0), (u, v, s.t + 1.0)))
        for c_ in s.csks:
            ((u, v, m, top), dkc) = (c_[:4], c_[4] if len(c_) > 4 else None)
            sh = sh.cut(csk((u, v, s.t if top else 0.0), (0, 0, -1 if top else 1), m, dk_cut=dkc))
        loc = mloc([[s.eu[k], s.ev[k], s.ew[k], s.o[k]] for k in range(3)])
        return sh.clean().moved(loc)

def plate_by(pid):
    for q in PLATES:
        if q.id == pid:
            return q
    raise KeyError(pid)

def build_plates():
    """"""
    for q in PLATES:
        add(q.id, q.name, q.body, q.bom, q.solid(), mat=q.mat, color=q.color or COL['anod'], file=q.file, proc=q.proc, allow=sorted(q.allow))
TEE = dict(wc=0.8, wf=0.6, ws=0.4, cf=0.9, hx=0.6, r=0.8, end=1.2)
POCKET_R = 1.6
SEAT_MIN = {5: 7.0, 6: 8.0, 8: 10.0}

def slot_end(d, reach, R, over=1.05, bevel=0.6, room=0.15):
    """"""
    hw = (d + TEE['wc']) / 2.0
    tip = reach + over

    def fits(x):
        for t in np.linspace(0.0, tip, 400):
            w = hw if t <= x - R else hw - (R - math.sqrt(max(R * R - (t - x + R) ** 2, 0.0)))
            if t > x or w < d / 2.0 - max(0.0, t - (tip - bevel)) + room:
                return False
        return True
    (lo, hi) = (reach + over, reach + over + R + 1.0)
    for _ in range(40):
        m = 0.5 * (lo + hi)
        if fits(m):
            hi = m
        else:
            lo = m
    return max(hi, reach + TEE['end'])

def tee_slot(d, reach):
    """"""
    from shapely.geometry import box as sbox
    from shapely.ops import unary_union
    (s_, dc, m_, c_) = L.ISO4161[d]
    seat = reach - m_ - 1.2
    T = TEE
    assert seat >= SEAT_MIN[d] - 1e-09, 'a T-slot for M%d with %.1f mm of reach leaves only %.1f mm in front of the nut' % (d, reach, seat)
    pk = [sbox(-(dc + T['wf']) / 2, seat, (dc + T['wf']) / 2, seat + c_ + T['cf']), sbox(-(s_ + T['ws']) / 2, seat, (s_ + T['ws']) / 2, seat + m_ + T['hx'])]
    return (unary_union([sbox(-(d + T['wc']) / 2, -2.0, (d + T['wc']) / 2, reach + T['end'])] + pk).buffer(-T['r'], join_style=1, quad_segs=16).buffer(T['r'], join_style=1, quad_segs=16), seat)

def tee(A, B, p, out, d, Ls, body, head='shcs', hole=None, csk_=False, end_r=None):
    """"""
    from shapely.geometry import Polygon, box as sbox
    from shapely.ops import unary_union
    (p, out) = (np.asarray(p, float), unit(out))
    assert abs(abs(out @ A.ew) - 1.0) < 1e-06, 'tee: %s is not square to the screw' % A.id
    assert abs(out @ B.ew) < 1e-06, 'tee: the screw must lie in the plane of %s' % B.id
    assert abs(B.w(p) - B.t / 2) < 1e-06, 'tee: the screw is %.2f off the middle of %s' % (B.w(p) - B.t / 2, B.id)
    (s_, dc, m_, c_) = L.ISO4161[d]
    tw = 0.0 if csk_ else L.DIN125[d][2]
    reach = Ls - tw - A.t
    seat = reach - m_ - 1.2
    assert seat >= SEAT_MIN[d] - 1e-09, 'tee %s-%s: M%d x %g leaves only %.1f mm in front of the nut' % (A.id, B.id, d, Ls, seat)
    e = unit(np.cross(B.ew, out))
    T = TEE
    pk = [sbox(-(dc + T['wf']) / 2, seat, (dc + T['wf']) / 2, seat + c_ + T['cf']), sbox(-(s_ + T['ws']) / 2, seat, (s_ + T['ws']) / 2, seat + m_ + T['hx'])]
    if end_r is None:
        g = unary_union([sbox(-(d + T['wc']) / 2, -2.0, (d + T['wc']) / 2, reach + T['end'])] + pk).buffer(-T['r'], join_style=1, quad_segs=16).buffer(T['r'], join_style=1, quad_segs=16)
    else:
        tip = sbox(-(d + T['wc']) / 2, -2.0, (d + T['wc']) / 2, slot_end(d, reach, end_r))
        body_ = sbox(-(s_ + T['ws']) / 2, seat, (s_ + T['ws']) / 2, seat + m_ + T['hx'] + 0.4).buffer(-POCKET_R, quad_segs=24).buffer(POCKET_R, quad_segs=24)
        g = unary_union([tip.buffer(-end_r, quad_segs=24).buffer(end_r, quad_segs=24), unary_union([pk[0], sbox(-(s_ + T['ws']) / 2, seat, (s_ + T['ws']) / 2, seat + m_ / 2.0)]).buffer(-T['r'], join_style=1, quad_segs=16).buffer(T['r'], join_style=1, quad_segs=16), body_])
    g = unary_union([g, sbox(-(d + T['wc']) / 2, -2.0, (d + T['wc']) / 2, seat)])
    (e2, o2, p2) = (B.d2(e), B.d2(out), np.array(B.uv(p)))
    B.cut(Polygon([tuple(p2 + e2 * a - o2 * h) for (a, h) in list(g.exterior.coords)[:-1]]).buffer(0))
    dh = hole or CLR[d]
    face = p + out * A.t
    if csk_:
        A.csk3(face, d)
    else:
        A.hole3(p, dh)
    ws = [] if csk_ else [fastener('washer', d, loc=at(*face, tuple(out)), body=body, bom='washerM%d' % d, into=[A.id])]
    nut = fastener('fnut', d, loc=at(*p - out * seat, tuple(-out), up=tuple(np.cross(e, -out))), body=body, bom='fnutM%d' % d, into=[B.id])
    scr = fastener('fhcs' if csk_ else head, d, Ls, loc=at(*face + out * tw, tuple(out)), body=body, into=[A.id, B.id, nut.id] + [w.id for w in ws], holes={A.id: 'csk' if csk_ else 'clr', B.id: 'tee'})
    HOLES[-1].update(tee=dict(seat=seat, nut=nut.id))
    TEES.append(dict(A=A.id, B=B.id, p=p.tolist(), out=out.tolist(), e=e.tolist(), d=d, L=Ls, seat=seat, screw=scr.id, nut=nut.id, csk=csk_))
    return scr

def tab(A, B, p, out, w, play=0.2, short=0.3, tip=1.0, relief=1.0, groove=1.2, along=None):
    """"""
    along = play if along is None else along
    from shapely.geometry import Polygon, Point
    (p, out) = (np.asarray(p, float), unit(out))
    e = unit(np.cross(B.ew, out))
    assert abs(abs(out @ A.ew) - 1.0) < 1e-06 and abs(out @ B.ew) < 1e-06, 'tab: %s / %s' % (A.id, B.id)
    h = A.t - short
    (e2, o2, p2) = (B.d2(e), B.d2(out), np.array(B.uv(p)))
    P_ = lambda a, b: tuple(p2 + e2 * a + o2 * b)
    B.add_shape(Polygon([P_(-w / 2, -1.5), P_(w / 2, -1.5), P_(w / 2, h - tip), P_(w / 2 - tip, h), P_(-w / 2 + tip, h), P_(-w / 2, h - tip)]).buffer(0))
    for k in (-1, 1):
        B.cut(Point(*P_(k * (w / 2 + groove), 0.0)).buffer(groove, 32))
    mid = p + B.ew * (B.t / 2 - B.w(p))
    (ua, va) = A.uv(mid)
    ea = A.d2(e)
    A.cut(tab_slot(ua, va, w + 2 * along, B.t + 2 * play, math.degrees(math.atan2(ea[1], ea[0])), relief))
    A.allow.add(B.id)
    TABS.append(dict(A=A.id, B=B.id, p=mid.tolist(), out=out.tolist(), e=e.tolist(), w=w, t=B.t, play=play, along=along))

def thru(plates, p, out, d, Ls, body, p_nut, head='shcs', nut='nyloc', hole=None, w_head=1, w_nut=1, via=(), holes_extra=None, bom=None):
    """"""
    (p, out, pn) = (np.asarray(p, float), unit(out), np.asarray(p_nut, float))
    for q in plates:
        q.hole3(p, hole or CLR[d])
    tw = L.DIN125[d][2]
    ids = [q.id for q in plates]
    wh = [fastener('washer', d, loc=at(*p + out * tw * k, tuple(out)), body=body, bom='washerM%d' % d, into=[ids[0]]) for k in range(w_head)]
    scr = fastener(head, d, Ls, loc=at(*p + out * tw * w_head, tuple(out)), body=body, into=ids + [w.id for w in wh], holes={**{i: 'clr' for i in ids}, **(holes_extra or {})})
    if via:
        HOLES[-1]['via'] = list(via)
    HOLES[-1]['nut'] = True
    wn = [fastener('washer', d, loc=at(*pn - out * tw * k, tuple(-out)), body=body, bom='washerM%d' % d, into=[ids[-1], scr.id]) for k in range(w_nut)]
    n = fastener(nut, d, loc=at(*pn - out * tw * w_nut, tuple(-out)), body=body, bom='%sM%d' % (nut, d), into=[ids[-1], scr.id] + [w.id for w in wn])
    over = Ls - tw * (w_head + w_nut) - float((p - pn) @ out) - {'nyloc': L.DIN985, 'fnut': {k: (0, v[2]) for (k, v) in L.ISO4161.items()}, 'hnut': L.ISO4032, 'tnut': L.DIN439}[nut][d][1]
    assert over >= 0.7, 'thru %s: M%d x %g only %.2f mm past its nut' % (ids, d, Ls, over)
    HOLES[-1 - 0]['over'] = round(over, 2)
    return (scr, n)

def sleeve(pid, name, body, p, ax, length, do, di, bom, allow=(), mass=None, color=None, mat='steel', tap=None):
    """"""
    (p, ax) = (np.asarray(p, float), unit(ax))
    q = p + ax * length
    sh = cyl(do / 2, tuple(p), tuple(q))
    if di:
        sh = sh.cut(cyl(di / 2, tuple(p - ax), tuple(q + ax)))
    if tap:
        for (e, d_) in ((p, ax), (q, -ax))[:tap[2]]:
            sh = sh.cut(cyl(TAP[tap[0]] / 2, tuple(e - d_), tuple(e + d_ * tap[1])))
    m = mass if mass is not None else sh.Volume() * 7.85e-06
    return add(pid, name, body, bom, sh, mat=mat, mass=round(m, 4), color=color or COL['steel'], proc='BUY', allow=list(allow))
