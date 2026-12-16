"""cad8_base.py — shared state + helpers for the V8 CAD (cad8.py builds the board from ../out/design.json).

Every made part is cut flat (6061-T6 up to 10 mm, mild steel, 5052-H32) or cut and bent (5052-H32 and mild steel up to 6 mm) and can come from one shop (PCBWay); everything
else is bought. Plate = a flat cut part drawn in its own plane; tee() = a screw through one plate into a flange nut that sits in a T-shaped cut-out of the next plate's edge;
tab() = a tab on that edge in a slot. Threads are only cut square to a plate's face, through it, in parts of at least 50 x 50 mm (PCBWay's limits, 30 Nov 2026).
Frame: X forward, Y up, Z right; ground y = 0; rear axle x = 0.
Every fastener records its axis, its hole diameter and what each part does with it, so check8_holes.py can check edge distances and threads on every hole."""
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
W, XH, Y0, R = DES['W'], DES['XH'], DES['Y0'], DES['R']
RG = DES['RG']
YT, YDU, YKB = DES['y_top'], DES['Y_DU'], DES['Y_KB']
TD, TR, TK, TH = DES['T_DECK'], DES['T_RAIL'], DES['T_KEEL'], DES['T_HATCH']
U, N = DES['U'], DES['N']
TRAIL = DES['TRAIL']
G0 = (W + TRAIL, 0.0, 0.0)                    # steering axis ground point (70 mm ahead of the front contact patch)
MOT = DES['MOT']; BELT_C = DES['BELT_C']; BELT_ZC = DES['BELT_ZC']; MFZ = DES['MOTOR_FACE_Z']
X_R, X_F = DES['X_R'], DES['X_F']
BAY_X0, BAY_X1 = DES['BAY']

# z layout
ZR0, ZR1 = 88.0, 98.0              # rails (10 mm: FEA, the hinge region), right; left mirrors. Front and rear rails share z (folded they stack)
HINGE_SHIM = 1.0                   # between each front rail and its outer leaf: the rear rail turns between the two leaves, and plates from two sheets differ by a few tenths
ZLW0, ZLW1 = 99.0, 107.0           # second front hinge leaves OUTSIDE the rails (8 mm 6061)
ZLV0, ZLV1 = 78.0, 88.0            # front hinge leaves INSIDE the rails (10 mm 6061; their tails carry the lock's notches)
DECK_HW = 116.0          # (115 until 1 Dec: the bought deck brackets reach 18 mm out from the rails)

TAP_DRILL = {3: 2.5, 4: 3.3, 5: 4.2, 6: 5.0, 8: 6.8, 10: 8.5, 12: 10.2, 16: 14.0}          # the standard tap drills (ISO 2306)
TAP = {k: round(v + 0.05, 2) for k, v in TAP_DRILL.items()}          # (4 Dec, PCBWay's tapping page) laser-cut pilot holes 0.05-0.08 mm over the drill size (the cut's heat-affected edge)
CLR = {3: 3.4, 4: 4.5, 5: 5.5, 6: 6.6, 8: 9.0, 10: 11.0, 12: 13.5, 16: 17.5}

# PEM self-clinching nuts (PennEngineering catalogue, mm; looked up 28 Nov 2026): shank length A (max) and Ø C (max), body Ø E and height T,
# hole in the sheet (tolerance +0.08 / -0), recommended minimum sheet. Pressed in, the body stands on one face of the sheet; the screw comes in
# from the other face, through the sheet, and takes thread over A + T, so it has to reach the body's top. PEM: for the best push-out and
# torque-out use the longest shank the sheet allows (code 2 in these 2 and 3 mm sheets).
PEM = {'CLS-M4-1': dict(d=4, A=0.97, C=5.38, E=7.87, T=2.0, hole=5.41, tmin=1.0),
       'CLS-M4-2': dict(d=4, A=1.38, C=5.38, E=7.87, T=2.0, hole=5.41, tmin=1.4),
       'CLS-M5-1': dict(d=5, A=0.97, C=6.33, E=8.64, T=2.0, hole=6.35, tmin=1.0),
       'CLS-M5-2': dict(d=5, A=1.38, C=6.33, E=8.64, T=2.0, hole=6.35, tmin=1.4),
       'SP-M4-2': dict(d=4, A=1.38, C=5.38, E=7.87, T=2.0, hole=5.41, tmin=1.4),
       'SP-M6-2': dict(d=6, A=2.21, C=8.73, E=11.18, T=4.08, hole=8.75, tmin=2.29),
       'CLS-M6-2': dict(d=6, A=2.21, C=8.73, E=11.18, T=4.08, hole=8.75, tmin=2.29),
       'S-M5-2': dict(d=5, A=1.38, C=6.33, E=8.64, T=2.0, hole=6.35, tmin=1.4),
       'CLS-M8-2': dict(d=8, A=2.21, C=10.47, E=14.0, T=6.0, hole=10.5, tmin=2.29)}          # (V9: the steering pin's base disc; sizes from memory, check PEM's table before ordering)          # (V9: for steel sheet; sizes as CLS-M5-2, check PEM's table before ordering)          # (V9; the same sizes as SP-M6-2 in PEM's table: check before ordering)


def pem_hole_r(spec):
    """radius to cut for the nut's hole: the middle of its +0.08 band"""
    return PEM[spec]['hole'] / 2 + 0.02


def pem_nut(spec, c, n):
    """the nut as pressed in: body Ø E × T on the sheet face at c (on the axis), n pointing out of the sheet; shank Ø C × A back into the hole"""
    s = PEM[spec]; c = np.asarray(c, float); n = np.asarray(n, float); n = n / np.linalg.norm(n)
    P_ = lambda t: tuple(float(v) for v in (c + n * t))
    return cyl(s['E'] / 2, P_(0.0), P_(s['T'])).fuse(cyl(s['C'] / 2, P_(-s['A']), P_(0.0))).cut(cyl(TAP[s['d']] / 2, P_(-s['A'] - 1.0), P_(s['T'] + 1.0)))

COL = dict(alu=(0.76, 0.78, 0.81), alu_dark=(0.30, 0.31, 0.33), anod=(0.16, 0.17, 0.19), deck=(0.62, 0.64, 0.67), grip=(0.12, 0.12, 0.13),
           steel=(0.62, 0.64, 0.67), blk=(0.12, 0.12, 0.13), tyre=(0.08, 0.08, 0.09), rim=(0.80, 0.81, 0.83), batt=(0.11, 0.38, 0.82), red=(0.78, 0.1, 0.08),
           yellow=(0.95, 0.74, 0.10), print=(0.24, 0.25, 0.27), rubber=(0.13, 0.13, 0.14), spring=(0.55, 0.57, 0.60), purple=(0.42, 0.26, 0.60),
           blue=(0.10, 0.30, 0.62), pcb=(0.07, 0.07, 0.08), foam=(0.20, 0.20, 0.22), white=(0.92, 0.92, 0.90), arm=(0.70, 0.52, 0.18),
           brass=(0.80, 0.62, 0.25), sheet=(0.48, 0.50, 0.53), stl=(0.36, 0.38, 0.41), pom=(0.93, 0.93, 0.90))


def mloc(rows):
    t = gp_Trsf()
    t.SetValues(rows[0][0], rows[0][1], rows[0][2], rows[0][3], rows[1][0], rows[1][1], rows[1][2], rows[1][3], rows[2][0], rows[2][1], rows[2][2], rows[2][3])
    return cq.Location(t)


def at(x, y, z, ax=(0, 0, 1), up=None):
    """location whose local +Z is 'ax', origin (x, y, z)"""
    ax = V(*ax).normalized()
    ref = V(1, 0, 0) if abs(ax.x) < 0.9 else V(0, 1, 0)
    xd = (up and V(*up)) or ref.cross(ax).normalized()
    yd = ax.cross(xd)
    return mloc([[xd.x, yd.x, ax.x, x], [xd.y, yd.y, ax.y, y], [xd.z, yd.z, ax.z, z]])


# ---------------------------------------------------------------- parts registry
PARTS = []
HOLES = []            # fasteners: p = head bearing face, a = OUTWARD normal (shank runs along -a); pins (kind "pin"): p = start, a = along the pin


class Part:
    def __init__(s, pid, name, body, bom, shape, mat=None, mass=None, color=None, file=None, coll=True, proc=None, allow=None, ports=None, note='', flex=False,
                 proto=None, loc=None, bend=None, fea=None):
        s.id, s.name, s.body, s.bom, s.shape, s.mat, s.mass, s.color, s.file, s.coll = pid, name, body, bom, shape, mat, mass, color, file, coll
        s.proc, s.allow, s.ports, s.note, s.flex, s.proto, s.loc, s.bend, s.fea = proc, allow or [], ports or [], note, flex, proto, loc, bend, fea


def add(pid, name, body, bom, shape, **kw):
    assert not any(p.id == pid for p in PARTS), 'duplicate part id ' + pid
    p = Part(pid, name, body, bom, shape, **kw); PARTS.append(p); return p


def get(pid):
    for p in PARTS:
        if p.id == pid: return p
    raise KeyError(pid)


FASTENERS = {}


def fastener(kind, d, L_=None, loc=None, body='rear', bom='screws', name=None, into=None, holes=None):
    """catalogue fastener at 'loc' = at(head bearing point, OUTWARD normal): the shank runs along -normal. 'holes' = {part_id: 'clr' | 'tap' | 'nut'} for check7.py."""
    key = '%s_M%d%s' % (kind, d, ('x%g' % L_) if L_ else '')
    if key not in FASTENERS:
        FASTENERS[key] = {'shcs': lambda: L.shcs(d, L_), 'hbolt': lambda: L.hbolt(d, L_), 'bhcs': lambda: L.bhcs(d, L_), 'bhcsf': lambda: L.bhcsf(d, L_), 'fhcs': lambda: L.fhcs(d, L_), 'nyloc': lambda: L.nyloc(d),
                          'lhcs': lambda: L.lhcs(d, L_), 'washer': lambda: L.washer(d), 'washerL': lambda: L.washer(d, True), 'rivnut': lambda: L.rivnut(d), 'fnut': lambda: L.fnut(d),
                          'hnut': lambda: L.hnut(d), 'tnut': lambda: L.hnut(d, True)}[kind]()
    n = sum(1 for p in PARTS if p.proto == key) + 1
    pid = '%s_%d' % (key, n)
    allow = [into] if isinstance(into, str) else list(into or [])
    if holes: allow += [k for k in holes if k not in allow]
    part = add(pid, name or key.replace('_', ' '), body, bom, place(FASTENERS[key], loc), mat='steel', color=COL['steel'] if kind != 'rivnut' else COL['alu'],
               proto=key, loc=loc, coll=kind != 'rivnut', allow=allow)
    if holes and kind in ('shcs', 'bhcs', 'bhcsf', 'fhcs', 'lhcs', 'hbolt'):
        from OCP.gp import gp_Dir, gp_Pnt
        T = loc.wrapped.Transformation()
        o = gp_Pnt(0, 0, 0).Transformed(T); zd = gp_Dir(0, 0, 1).Transformed(T)
        HOLES.append(dict(fid=pid, d=float(d), p=[o.X(), o.Y(), o.Z()], a=[zd.X(), zd.Y(), zd.Z()], L=float(L_ or 0.0), parts=dict(holes), kind=kind))
    return part


def pin_hole(fid, d, p, a, Lp, holes, td=None):
    """record a pin / shoulder-screw / bought axle for the hole check (not a 'fastener()' solid); td = the thread size where a shoulder screw is tapped in"""
    a = np.array(a, float); a = a / np.linalg.norm(a)
    HOLES.append(dict(fid=fid, d=float(d), p=list(map(float, p)), a=a.tolist(), L=float(Lp), parts=dict(holes), kind='pin', td=None if td is None else float(td)))


def csk_diameter(d, face_diameter=None):
    """Diameter at the finished face of a 90 degree countersink."""
    return L.ISO10642[d][0] + 0.3 if face_diameter is None else face_diameter


def csk(p, inward, d, depth=None, face_diameter=None):
    radius = csk_diameter(d, face_diameter) / 2
    depth = depth or L.ISO10642[d][1]
    q = tuple(x + v * depth for x, v in zip(p, inward))
    a = tuple(x - v * 0.5 for x, v in zip(p, inward))
    return cone(radius + 0.5, radius - depth, a, q)


def offset_poly(pts, d):
    """offset an open polyline by d along its left normal (mitred)"""
    out = []
    n = len(pts)
    for i in range(n):
        if i == 0: a, b = pts[0], pts[1]
        elif i == n - 1: a, b = pts[-2], pts[-1]
        else: a, b = pts[i - 1], pts[i + 1]
        dx, dy = b[0] - a[0], b[1] - a[1]; L_ = math.hypot(dx, dy)
        nx, ny = -dy / L_, dx / L_
        if 0 < i < n - 1:
            d0 = (pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]); d1 = (pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
            l0, l1 = math.hypot(*d0), math.hypot(*d1)
            n0 = (-d0[1] / l0, d0[0] / l0); n1 = (-d1[1] / l1, d1[0] / l1)
            m = (n0[0] + n1[0], n0[1] + n1[1]); lm = math.hypot(*m); m = (m[0] / lm, m[1] / lm)
            cosh = m[0] * n0[0] + m[1] * n0[1]
            nx, ny = m[0] / cosh, m[1] / cosh
        out.append((pts[i][0] + nx * d, pts[i][1] + ny * d))
    return out


def arc(cx, cy, r, a0, a1, n=16):
    return [(cx + r * math.cos((a0 + (a1 - a0) * k / n) * D2R), cy + r * math.sin((a0 + (a1 - a0) * k / n) * D2R)) for k in range(n + 1)]


def dedupe(pts, tol=0.05):
    out = []
    for p in pts:
        if not out or math.hypot(p[0] - out[-1][0], p[1] - out[-1][1]) > tol: out.append(p)
    if len(out) > 2 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) < tol: out.pop()
    return out


def round_poly(pts, r, n=8):
    """round every corner of a closed polygon with radius r (clipped to half the shorter neighbouring edge)"""
    out = []
    m = len(pts)
    for i in range(m):
        p0, p1, p2 = np.array(pts[i - 1], float), np.array(pts[i], float), np.array(pts[(i + 1) % m], float)
        a, b = p0 - p1, p2 - p1
        la, lb = np.linalg.norm(a), np.linalg.norm(b)
        if la < 1e-6 or lb < 1e-6: continue
        a, b = a / la, b / lb
        cosang = float(np.clip(a @ b, -1, 1)); ang = math.acos(cosang)
        if ang > math.radians(178) or ang < math.radians(2):
            out.append(tuple(p1)); continue
        rr = min(r, 0.45 * la * math.tan(ang / 2), 0.45 * lb * math.tan(ang / 2))
        dd = rr / math.tan(ang / 2)
        t0, t1 = p1 + a * dd, p1 + b * dd
        bis = a + b; bis = bis / np.linalg.norm(bis)
        c = p1 + bis * rr / math.sin(ang / 2)
        a0 = math.atan2(t0[1] - c[1], t0[0] - c[0]); a1 = math.atan2(t1[1] - c[1], t1[0] - c[0])
        da = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
        for k in range(n + 1):
            q = a0 + da * k / n
            out.append((c[0] + rr * math.cos(q), c[1] + rr * math.sin(q)))
    return dedupe(out)


def plate_xy(outline, z0, z1, holes=()):
    """flat plate: polygon (x, y) extruded z0..z1; holes = [(x, y, d)]"""
    s = L.extrude_xy(outline, z0, z1)
    for (x, y, dd) in holes:
        s = s.cut(cyl(dd / 2, (x, y, z0 - 1), (x, y, z1 + 1)))
    return s


def mirror_z(shape):
    return L.mirror_fix(shape.mirror('XY'))


def tab_slot(x, y, w, h, ang, r):
    """a slot for a square-edged tab: centre, length w along 'ang' (deg), height h, and in each corner a relief of radius r whose arc passes 0.2 mm outside the corner:
    no sharp notch, and the tab's corner never touches it"""
    from shapely.geometry import Point, Polygon
    from shapely.ops import unary_union
    from shapely.affinity import rotate, translate
    k = r / math.sqrt(2.0) - 0.15
    g = unary_union([Polygon([(-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)])] +
                    [Point(sx * (w / 2 - k), sy * (h / 2 - k)).buffer(r, 32) for sx in (-1, 1) for sy in (-1, 1)])
    return translate(rotate(g, ang, origin=(0.0, 0.0)), x, y)


def ease_inside(poly, r):
    """round every inside (concave) corner of a shapely outline to radius r; outside corners stay sharp and arcs wider than r stay as they are.
    A round cutter leaves a radius in every inside corner: drawn sharp, it ends up in whatever was meant to fit there (30 Nov, study/dfm7.py)"""
    return poly.buffer(r, join_style=2, mitre_limit=10.0).buffer(-r, 32).buffer(0)


def fillet_inner(shape, r, pred):
    es = [e for e in shape.Edges() if pred(e)]
    return L.fillet_try(shape, r, es) if es else shape


# ---------------------------------------------------------------- deck lines
DECK_END_GAP = 0.5


def deck_top_line(half):
    """top surface polyline from the hinge end to the tip (x, y)"""
    # 29 Nov: the decks' hinge ends 0.5 mm off the hinge line (1 mm between them; was 0.1): in a hard bump the hinge closes about its rail-end
    # abutment and 0.1 mm let the deck ends butt against each other, pushing part of the hinge thrust into the decks and their fixed screws.
    # Closing 1 mm would take ~2° of hinge rotation: they never touch.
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
    for (xa, ya), (xb, yb) in zip(pts[:-1], pts[1:]):
        if xa <= x <= xb: return ya + (yb - ya) * (x - xa) / max(1e-9, xb - xa)
    return pts[0][1] if x < pts[0][0] else pts[-1][1]


def under_poly(half, x0, x1, step=2.0):
    n = max(2, int(abs(x1 - x0) / step) + 1)
    return [(x0 + (x1 - x0) * i / (n - 1), y_under(half, x0 + (x1 - x0) * i / (n - 1))) for i in range(n)]


# ---------------------------------------------------------------- steering-axis frame: local X -> world Z, local Y -> N, local Z -> U (t)
AXF = mloc([[0, N[0], U[0], G0[0]], [0, N[1], U[1], G0[1]], [1, 0, 0, 0]])


def apt(t):
    return (G0[0] + U[0] * t, G0[1] + U[1] * t, 0.0)


def apol(t, rho, ang):
    """point at station t, radius rho from the axis, angle from +N towards +Z"""
    a = ang * D2R; q = apt(t)
    return (q[0] + N[0] * rho * math.cos(a), q[1] + N[1] * rho * math.cos(a), rho * math.sin(a))


def atnz(t, n, z):
    return (G0[0] + U[0] * t + N[0] * n, G0[1] + U[1] * t + N[1] * n, z)


def acyl(t0, t1, r, ri=0.0):
    sh = cq.Solid.makeCylinder(r, t1 - t0, V(0, 0, t0), V(0, 0, 1))
    if ri: sh = sh.cut(cq.Solid.makeCylinder(ri, t1 - t0 + 2, V(0, 0, t0 - 1), V(0, 0, 1)))
    return sh.moved(AXF)


def aplate(pts_zn, t0, t1):
    """plate perpendicular to the axis: polygon in (z, n) [local X = world z, local Y = n], from station t0 to t1"""
    return L._extrude_prof(cq.Workplane('XY'), pts_zn, t1 - t0).translate(V(0, 0, t0)).moved(AXF)




def shoulder_screw(ds, Ls, dk, k, dthr, lthr, p_head, axis):
    """ISO 7379-type shoulder screw: head (dk × k) at p_head, shoulder ds × Ls along 'axis', then thread dthr × lthr"""
    P = np.array(p_head, float); A = np.array(axis, float); A = A / np.linalg.norm(A)
    q = lambda t_: tuple(P + A * t_)
    return cyl(dk / 2, q(-k), q(0.0)).fuse(cyl(ds / 2, q(0.0), q(Ls))).fuse(cyl(dthr / 2 * 0.92, q(Ls), q(Ls + lthr)))


ISO7379 = {6: dict(dk=10.0, k=4.5, d=5, lt=9.5), 8: dict(dk=13.0, k=5.5, d=6, lt=11.0), 10: dict(dk=16.0, k=7.0, d=8, lt=13.0),
           12: dict(dk=18.0, k=8.0, d=10, lt=16.0), 16: dict(dk=24.0, k=10.0, d=12, lt=18.0), 20: dict(dk=30.0, k=14.0, d=16, lt=22.0)}


# ---------------------------------------------------------------- belt line + the underside's profile (shared by cad7_rear, cad7_belly, cad7_front)
def belt_lower_outer():
    """end points of the belt's lower run, OUTER face (pitch line + 1.15, as cadlib.belt_loop draws it)"""
    r1, r2 = PT['n_wheel'] * 5.0 / (2 * math.pi), PT['n_motor'] * 5.0 / (2 * math.pi)
    c1, c2 = (0.0, Y0), (MOT[0], MOT[1])
    d = math.hypot(c2[0] - c1[0], c2[1] - c1[1]); phi = math.atan2(c2[1] - c1[1], c2[0] - c1[0]); al = math.acos((r1 - r2) / d)
    nx, ny = math.cos(phi - al), math.sin(phi - al)
    return (c1[0] + (r1 + 1.15) * nx, c1[1] + (r1 + 1.15) * ny), (c2[0] + (r2 + 1.15) * nx, c2[1] + (r2 + 1.15) * ny)


def belt_low(x):
    (xa, ya), (xb, yb) = belt_lower_outer()
    return ya + (x - xa) * (yb - ya) / (xb - xa)


BG_X = (62.0, 223.5)                  # belt-guard floor from x 62 (lean: its corner stays above the rail's touch line) to over the belly pan's rear wall (the lower motor post is at 231)
BG_GAP, BG_T = 3.0, 2.0               # floor 3 mm under the belt's back, 2 mm 5052


def guard_floor(x):
    """underside of the belt guard's floor at x"""
    return belt_low(x) - BG_GAP - BG_T


PAN_T = 3.0                           # V9 final (4 Dec): flat 3 mm 5052-H32, no turned-down edges (keeps the seal 0.3-0.5 mm more squeezed in every case, flat land under the seal)
PAN_Y = DES['GUARD_BOTTOM'] - (PAN_T - 2.0)           # under the motor: its top stays 2 mm under the Ø70 mesh, so the 3 mm sheet grows downwards (the bay, hinge and wheelbase do not move)
# the pan's rear end: a steep wall (75 deg: a cleaner bottom, 28 Nov) right behind the motor, its top 1.5+ mm under the belt guard's floor, which
# overlaps it from above (no gap from below). Until 28 Nov a 36 deg lip from (223.7, 76) that looked like a notch under the floor.
PAN_WALL_TOP = (219.0, 79.0)
PAN_WALL_DEG = 75.0
PANEL_BACK = 3.5                                          # (4 Dec, finger room) the bay's front panel 3.5 mm behind the bay's end (BAY_X1): its parts that stand proud of it (the display's
#   4.4 mm bezel, the port's cap, the button, the jack) keep 36.5 mm from the grip's axis (study/public_kit.py); the hinge and the grip do not move
PAN_XF = BAY_X1 - PANEL_BACK + 1.5                        # the pan's front end: flat, 1.5 mm past the bay's front panel (until 1 Dec it had an upright lip with two thumb screws)
# (4 Dec, box 10 mm shallower) the ramp from under the motor up to the box's floor rises 15 mm (5 before) and is steep (70 deg), right in front of the motor: its top meets the
# floor's top at RAMP['x_top'], 2.8 mm behind the seal's rear edge (301.3), so the seal lies on flat metal past the bend's round; it stays 7.8 mm off the motor's Ø70 mesh and 8 mm
# under the motor's side gland; the motor leads pass under the motor plate in front of the ramp's foot (the ramp starts at x 293, 2 mm later than drawn first)
RAMP = dict(deg=70.0, x_top=298.5)
def _ramp_pts():
    a = math.radians(RAMP['deg']); xt0 = RAMP['x_top'] - (YKB - PAN_Y) / math.tan(a)                    # the ramp's top face from (xt0, PAN_Y + t) to (x_top, YKB + t)
    qx, qy = xt0 + PAN_T * math.sin(a), PAN_Y + PAN_T - PAN_T * math.cos(a)                                 # a point of its underside (offset t along the normal)
    return (qx - (qy - PAN_Y) / math.tan(a), PAN_Y), (qx + (YKB - qy) / math.tan(a), YKB)
PAN_PTS = [PAN_WALL_TOP, (PAN_WALL_TOP[0] + (PAN_WALL_TOP[1] - PAN_Y) / math.tan(math.radians(PAN_WALL_DEG)), PAN_Y), *_ramp_pts(), (PAN_XF, YKB)]   # underside profile (flat under the bay from before the bulkhead: the seal lies there)
assert guard_floor(PAN_WALL_TOP[0]) - (PAN_WALL_TOP[1] + PAN_T * math.cos(math.radians(PAN_WALL_DEG))) >= 1.0, 'pan wall into the guard floor'


# The battery box closes on the pan at ONE height (Y_HK): the bulkhead's, side plates' and front panel's lower edges all end there and press into one closed rubber strip on the pan (self-adhesive EPDM
# P-profile 9 x 5.5, made for gaps of 2 to 5 mm, its hollow side outwards). The pan goes straight up and down: four thumb screws from below; a rubber washer between pan and flange round each one sets the
# gap (and seals the front flange's holes). No tools. The pan's long edges are turned down: flat, the battery bent it open (1 Dec 2026: 2 mm flat kept no squeeze at 60 N; like this it keeps 1.3 mm of its
# 2.5 mm at rest and 0.8 mm at 6 g). Until 1 Dec 2026 the pan hung in keyholes with a 9 mm slide: it could not be fitted at all (study/hatch8.py checks the new one).
SEAL = dict(w=9.0, h=5.5, gap=3.0)
Y_HK = YKB + PAN_T + SEAL['gap']          # 92.0 (82 until 4 Dec)
# rear: (x, z) of the two rear screws, into the hatch lugs on the bulkhead's back (cad8_rear.LUG): their pressed-in nuts 13.2 mm from the lugs' bend (PCBWay hardware table: 13 in 3 mm),
# each in the middle of its lug's foot (z 69.5..84.4: past the motor's end on the right). front: the screws in the front panel's flange (fl_f long)
# (until the review of 4 Dec the rear screws went into the bulkhead's own bottom flange, bent outwards in two parts: with real bends its outside round lifted the bulkhead's lower edge
# off the seal over both parts, and its reliefs cut the edge. Inwards it would stop the battery. The bulkhead's lower edge is straight now)
HATCH = dict(rear=((284.8, -77.0), (284.8, 77.0)),
             front=((500.0, -34.0), (500.0, 30.0)), fl_f=41.5 - PANEL_BACK, rub=(15.0, 5.3, 3.0), head=(20.0, 4.0), Ls=12.0)          # (4 Dec: the front flange's rear edge stays at x 477.5)
SIDE = dict(t=2.0, tape=1.1, x0=275.0)    # the box's two side plates: thickness, the double-sided tape between each one and its rail (folded, the front rails pass 1.1 mm beside them), and how far back they go below the rail
TOPS = dict(w=10.0, t=2.0, gap=1.2)       # the foam strip (10 x 2, squeezed to 1.2) between the deck and the top edges of all the box's walls, which all end at Y_BOX
Y_BOX = YDU - TOPS['gap']                 # 148.8
TAPE_T = 1.2                              # the aluminium-faced butyl tape inside, pressed down (1.5 before)
SIDE_IN = ZR0 - SIDE['tape'] - SIDE['t']  # 84.9: their inner faces (the bulkhead's lower part ends 0.5 mm before them)


def pan_bottom(x):
    P = PAN_PTS
    if x <= P[0][0]: return P[0][1]
    for (xa, ya), (xb, yb) in zip(P[:-1], P[1:]):
        if xa <= x <= xb: return ya + (x - xa) * (yb - ya) / (xb - xa)
    return P[-1][1]


def pan_top(x):
    """top face (vertical offset of a 2 mm sheet on the local slope)"""
    P = PAN_PTS
    for (xa, ya), (xb, yb) in zip(P[:-1], P[1:]):
        if xa <= x <= xb:
            return pan_bottom(x) + PAN_T / math.cos(math.atan2(abs(yb - ya), xb - xa))
    return pan_bottom(x) + PAN_T


def arc_slot(c, R, a0, a1, r, step=0.5):
    """exact arc-shaped slot (shapely polygon): points within r of the arc of radius R round c from angle a0 to a1 (deg, either way).
    Drawn as outer arc, end cap, inner arc, start cap with every point ON its true circle (no union seams), so cadlib.fit_profile turns
    it into 4 true arcs."""
    from shapely.geometry import Polygon
    sg = 1.0 if a1 >= a0 else -1.0
    n = max(2, int(abs(a1 - a0) / step) + 1)
    def U(a): return (math.cos(math.radians(a)), math.sin(math.radians(a)))
    pts = [(c[0] + (R + r) * U(a)[0], c[1] + (R + r) * U(a)[1]) for a in np.linspace(a0, a1, n)]
    e1 = (c[0] + R * U(a1)[0], c[1] + R * U(a1)[1])
    pts += [(e1[0] + r * U(a1 + sg * k)[0], e1[1] + r * U(a1 + sg * k)[1]) for k in np.linspace(0.0, 180.0, 73)[1:-1]]
    pts += [(c[0] + (R - r) * U(a)[0], c[1] + (R - r) * U(a)[1]) for a in np.linspace(a1, a0, n)]
    e0 = (c[0] + R * U(a0)[0], c[1] + R * U(a0)[1])
    pts += [(e0[0] + r * U(a0 + 180.0 + sg * k)[0], e0[1] + r * U(a0 + 180.0 + sg * k)[1]) for k in np.linspace(0.0, 180.0, 73)[1:-1]]
    return Polygon(pts).buffer(0)


# ================================================================ flat plates and the two standard joints
EX_, EY_, EZ_ = np.array([1.0, 0.0, 0.0]), np.array([0.0, 1.0, 0.0]), np.array([0.0, 0.0, 1.0])
UV, NV, GV = np.array(U, float), np.array(N, float), np.array(G0, float)          # the steering axis' directions and its ground point
PLATES = []
TEES, TABS = [], []           # every captive-nut joint and every tab (for the checks and the stress model)


def unit(v):
    v = np.asarray(v, float); return v / np.linalg.norm(v)


class Plate:
    """a flat cut part: outline 'geom' (shapely) in its own plane (u, v), thickness t along w = eu x ev, starting at the origin o. Everything another part needs
    in it is added before build_plates() makes the solid: cut(shape), hole, tap, csk, add_shape."""

    def __init__(s, pid, name, body, geom, o, eu, ev, t, mat='al6061', file=None, proc='LASER', color=None, bom=None, allow=None, mirror_ok=True):
        assert not any(q.id == pid for q in PLATES), 'duplicate plate ' + pid
        s.id, s.name, s.body, s.geom, s.t = pid, name, body, geom, float(t)
        s.o, s.eu, s.ev = np.asarray(o, float), unit(eu), unit(ev); s.ew = np.cross(s.eu, s.ev)
        assert abs(s.eu @ s.ev) < 1e-9, 'plate axes not square: ' + pid
        s.mat, s.file, s.proc, s.color, s.bom, s.allow = mat, file or pid, proc, color, bom or (file or pid), set(allow or [])
        s.adds, s.cuts, s.holes, s.csks = [], [], [], []
        PLATES.append(s)

    def uv(s, p): q = np.asarray(p, float) - s.o; return float(q @ s.eu), float(q @ s.ev)
    def w(s, p): return float((np.asarray(p, float) - s.o) @ s.ew)
    def pt(s, u, v, w=0.0): return s.o + s.eu * u + s.ev * v + s.ew * w
    def d2(s, d): d = np.asarray(d, float); return np.array([d @ s.eu, d @ s.ev])
    def add_shape(s, g): s.adds.append(g)
    def cut(s, g): s.cuts.append(g)
    def hole(s, u, v, d, kind='clr'): s.holes.append((float(u), float(v), float(d), kind))
    def hole3(s, p, d, kind='clr'): s.hole(*s.uv(p), d, kind)
    def tap3(s, p, m): s.hole(*s.uv(p), TAP[m], 'tap%d' % m)
    def csk3(s, p, m, face_diameter=None):
        u, v = s.uv(p)
        seat = (u, v, m, s.w(p) > s.t / 2)
        s.csks.append(seat if face_diameter is None else (*seat, face_diameter))
        s.hole(u, v, CLR[m], 'csk%d' % m)

    def flat(s, holes=False):
        """the cut outline (shapely); with holes=True also its round holes"""
        from shapely.ops import unary_union
        from shapely.geometry import Point, Polygon
        g = unary_union([s.geom] + s.adds).buffer(0)
        if s.cuts: g = g.difference(unary_union(s.cuts)).buffer(0)
        if holes and s.holes: g = g.difference(unary_union([Point(u, v).buffer(d / 2, 32) for u, v, d, _ in s.holes]))
        if g.geom_type != 'Polygon':
            parts = sorted(g.geoms, key=lambda q: -q.area)
            assert sum(q.area for q in parts[1:]) < 0.5, ('plate %s falls apart: %s' % (s.id, [round(q.area, 1) for q in parts]))
            g = parts[0]
        ring = lambda r: dedupe([tuple(q) for q in list(r.coords)[:-1]], 0.004)          # no steps of a few thousandths
        g = Polygon(ring(g.exterior), [ring(r) for r in g.interiors]); assert g.is_valid, 'plate %s: outline not valid' % s.id
        return g

    def solid(s):
        g = s.flat(); ring = lambda r: [tuple(q) for q in list(r.coords)[:-1]]
        sh = L._extrude_prof(cq.Workplane('XY'), ring(g.exterior), s.t)
        for r in g.interiors:
            c = L._extrude_prof(cq.Workplane('XY'), ring(r), s.t + 2.0).translate(V(0, 0, -1.0)); sh = sh.cut(c)
        for (u, v, d, _) in s.holes: sh = sh.cut(cyl(d / 2, (u, v, -1.0), (u, v, s.t + 1.0)))
        for c_ in s.csks: (u, v, m, top), dkc = c_[:4], (c_[4] if len(c_) > 4 else None); sh = sh.cut(csk((u, v, s.t if top else 0.0), (0, 0, -1 if top else 1), m, face_diameter=dkc))
        loc = mloc([[s.eu[k], s.ev[k], s.ew[k], s.o[k]] for k in range(3)])
        return sh.clean().moved(loc)


def plate_by(pid):
    for q in PLATES:
        if q.id == pid: return q
    raise KeyError(pid)


def build_plates():
    """make every plate's solid and register it as a part"""
    for q in PLATES:
        add(q.id, q.name, q.body, q.bom, q.solid(), mat=q.mat, color=q.color or COL['anod'], file=q.file, proc=q.proc, allow=sorted(q.allow))


TEE = dict(wc=0.8, wf=0.6, ws=0.4, cf=0.9, hx=0.6, r=0.8, end=1.2)          # the cut-out's extra width round the screw, the nut's flange and its flats; extra height; corner radius;
                                                                    # room past the screw's tip (its length can be 1.05 mm over)
# (10 Dec, order review fasteners:F2) a countersunk tee screw is a DIN 7991 head (at most 2 d across, at least 15.57 for M8: DIN 7991 table, fasten.it, as the review read it):
#   its seat is cut 2 d + 0.3 at the face (PCBWay: ±0.3), as the hinge leaves and the steering pin base have since 4 / 9 Dec. Until 10 Dec tee() cut ISO 10642's 17.92 + 0.3:
#   a DIN head sank 1.1 to 1.5 mm, which used up the slot's 1.05 mm of over-length room and could bottom the screw in its T-slot. check8_holes.tee_checks checks the sink
#   at the worst seat and head, plus the screw's length tolerance (js15), against that room
DIN7991_DK = {5: (10.0, 9.64), 6: (12.0, 11.57), 8: (16.0, 15.57), 10: (20.0, 19.48)}          # head across at the face: (max, min), mm
CSK_TOL = 0.3                                                       # PCBWay's countersink tolerance on the diameter at the face (dfm8 csk_std)
TEE_CSK = lambda d: 2.0 * d + 0.3
POCKET_R = 1.6                                                      # (tee() with a round end only) the nut pocket's rear corners
SEAT_MIN = {5: 7.0, 6: 8.0, 8: 10.0}                                # metal between the joint's face and the nut


def slot_end(d, reach, R, over=1.05, bevel=0.6, room=0.15):
    """how deep a T-slot with a round end (radius R) must be, so that the longest screw (over: 1.05 mm too long) does not touch it: its tip narrows by 'bevel' at 45 degrees. Plain slots: reach + TEE['end']"""
    hw = (d + TEE['wc']) / 2.0; tip = reach + over

    def fits(x):
        for t in np.linspace(0.0, tip, 400):
            w = hw if t <= x - R else hw - (R - math.sqrt(max(R * R - (t - x + R) ** 2, 0.0)))
            if t > x or w < d / 2.0 - max(0.0, t - (tip - bevel)) + room: return False
        return True
    lo, hi = reach + over, reach + over + R + 1.0
    for _ in range(40):
        m = 0.5 * (lo + hi)
        if fits(m): hi = m
        else: lo = m
    return max(hi, reach + TEE['end'])


def tee_slot(d, reach):
    """a plain T-slot for a flange nut (DIN 6923) as tee() cuts it, for a screw that goes 'reach' into the edge: (across, depth) polygon, and how far in the nut sits"""
    from shapely.geometry import box as sbox
    from shapely.ops import unary_union
    s_, dc, m_, c_ = L.ISO4161[d]; seat = reach - m_ - 1.2; T = TEE
    assert seat >= SEAT_MIN[d] - 1e-9, 'a T-slot for M%d with %.1f mm of reach leaves only %.1f mm in front of the nut' % (d, reach, seat)
    pk = [sbox(-(dc + T['wf']) / 2, seat, (dc + T['wf']) / 2, seat + c_ + T['cf']), sbox(-(s_ + T['ws']) / 2, seat, (s_ + T['ws']) / 2, seat + m_ + T['hx'])]
    return unary_union([sbox(-(d + T['wc']) / 2, -2.0, (d + T['wc']) / 2, reach + T['end'])] + pk).buffer(-T['r'], join_style=1, quad_segs=16).buffer(T['r'], join_style=1, quad_segs=16), seat


def tee(A, B, p, out, d, Ls, body, head='shcs', hole=None, csk_=False, end_r=None, seat_corners=None):
    """a screw through plate A into a flange nut (DIN 6923) that sits in a T-shaped cut-out of plate B's edge. p: on the screw's axis, on the joint face
    (A's inner face = B's edge); out: from B to A. The nut's flats fit the cut-out, so it cannot turn; its flange presses on both sides of the screw's slot."""
    from shapely.geometry import Polygon, box as sbox
    from shapely.ops import unary_union
    p, out = np.asarray(p, float), unit(out)
    assert abs(abs(out @ A.ew) - 1.0) < 1e-6, 'tee: %s is not square to the screw' % A.id
    assert abs(out @ B.ew) < 1e-6, 'tee: the screw must lie in the plane of %s' % B.id
    assert abs(B.w(p) - B.t / 2) < 1e-6, 'tee: the screw is %.2f off the middle of %s' % (B.w(p) - B.t / 2, B.id)
    s_, dc, m_, c_ = L.ISO4161[d]; tw = 0.0 if csk_ else L.DIN125[d][2]
    reach = Ls - tw - A.t                                             # how far the screw goes past the joint's face
    seat = reach - m_ - 1.2
    assert seat >= SEAT_MIN[d] - 1e-9, 'tee %s-%s: M%d x %g leaves only %.1f mm in front of the nut' % (A.id, B.id, d, Ls, seat)
    e = unit(np.cross(B.ew, out)); T = TEE
    pk = [sbox(-(dc + T['wf']) / 2, seat, (dc + T['wf']) / 2, seat + c_ + T['cf']), sbox(-(s_ + T['ws']) / 2, seat, (s_ + T['ws']) / 2, seat + m_ + T['hx'])]
    if end_r is None:
        g = unary_union([sbox(-(d + T['wc']) / 2, -2.0, (d + T['wc']) / 2, reach + T['end'])] + pk).buffer(-T['r'], join_style=1, quad_segs=16).buffer(T['r'], join_style=1, quad_segs=16)
    else:                                                               # a rounder blind end (end_r) than the laser's smallest corner, and a little deeper so that the screw's tip still clears it;
        tip = sbox(-(d + T['wc']) / 2, -2.0, (d + T['wc']) / 2, slot_end(d, reach, end_r))          # the nut pocket's two rear corners get POCKET_R, and 0.4 mm more behind the nut so that its edge clears them
        body_ = sbox(-(s_ + T['ws']) / 2, seat, (s_ + T['ws']) / 2, seat + m_ + T['hx'] + 0.4).buffer(-POCKET_R, quad_segs=24).buffer(POCKET_R, quad_segs=24)
        g = unary_union([tip.buffer(-end_r, quad_segs=24).buffer(end_r, quad_segs=24), unary_union([pk[0], sbox(-(s_ + T['ws']) / 2, seat, (s_ + T['ws']) / 2, seat + m_ / 2.0)]).buffer(
            -T['r'], join_style=1, quad_segs=16).buffer(T['r'], join_style=1, quad_segs=16), body_])
    g = unary_union([g, sbox(-(d + T['wc']) / 2, -2.0, (d + T['wc']) / 2, seat)])
    if seat_corners:          # (9 Dec) the flange relief's two corners at the seat get this radius instead of TEE's 0.8: the flange's rim sits 0.3 from the relief's
        hw, rc_ = (dc + T['wf']) / 2, seat_corners          #    walls there, so a R0.8 fillet stood 0.18 into it. The walls stay put (2.5 mm of metal to the edge)
        g = unary_union([g, sbox(hw - T['r'] - 0.05, seat, hw, seat + T['r'] + 0.05), sbox(-hw, seat, -hw + T['r'] + 0.05, seat + T['r'] + 0.05)])
        g = g.buffer(-rc_, join_style=1, quad_segs=16).buffer(rc_, join_style=1, quad_segs=16)
    e2, o2, p2 = B.d2(e), B.d2(out), np.array(B.uv(p))
    B.cut(Polygon([tuple(p2 + e2 * a - o2 * h) for a, h in list(g.exterior.coords)[:-1]]).buffer(0))
    dh = hole or CLR[d]; face = p + out * A.t
    if csk_: A.csk3(face, d, face_diameter=TEE_CSK(d))          # (10 Dec, order review fasteners:F2) the seat for the DIN 7991 head the order buys (2 d + 0.3), not ISO 10642's
    else: A.hole3(p, dh)
    ws = [] if csk_ else [fastener('washer', d, loc=at(*face, tuple(out)), body=body, bom='washerM%d' % d, into=[A.id])]
    nut = fastener('fnut', d, loc=at(*(p - out * seat), tuple(-out), up=tuple(np.cross(e, -out))), body=body, bom='fnutM%d' % d, into=[B.id])
    scr = fastener('fhcs' if csk_ else head, d, Ls, loc=at(*(face + out * tw), tuple(out)), body=body, into=[A.id, B.id, nut.id] + [w.id for w in ws],
                   holes={A.id: 'csk' if csk_ else 'clr', B.id: 'tee'})
    HOLES[-1].update(tee=dict(seat=seat, nut=nut.id))
    TEES.append(dict(A=A.id, B=B.id, p=p.tolist(), out=out.tolist(), e=e.tolist(), d=d, L=Ls, seat=seat, screw=scr.id, nut=nut.id, csk=csk_))
    return scr


def tab(A, B, p, out, w, play=0.2, short=0.3, tip=1.0, relief=1.0, groove=1.2, along=None):
    """a tab (w long) on plate B's edge, in a slot through plate A. p: the tab's middle on the joint face; out: from B to A. It ends 'short' under A's outer face.
    play: on each side; along: another play along the tab's length"""
    along = play if along is None else along
    from shapely.geometry import Polygon, Point
    p, out = np.asarray(p, float), unit(out); e = unit(np.cross(B.ew, out))
    assert abs(abs(out @ A.ew) - 1.0) < 1e-6 and abs(out @ B.ew) < 1e-6, 'tab: %s / %s' % (A.id, B.id)
    h = A.t - short; e2, o2, p2 = B.d2(e), B.d2(out), np.array(B.uv(p))
    P_ = lambda a, b: tuple(p2 + e2 * a + o2 * b)
    B.add_shape(Polygon([P_(-w / 2, -1.5), P_(w / 2, -1.5), P_(w / 2, h - tip), P_(w / 2 - tip, h), P_(-w / 2 + tip, h), P_(-w / 2, h - tip)]).buffer(0))
    for k in (-1, 1): B.cut(Point(*P_(k * (w / 2 + groove), 0.0)).buffer(groove, 32))                # half-round grooves at its root: B's edge lies flat on A
    mid = p + B.ew * (B.t / 2 - B.w(p))                                                             # the slot is centred on B's thickness
    ua, va = A.uv(mid); ea = A.d2(e)
    A.cut(tab_slot(ua, va, w + 2 * along, B.t + 2 * play, math.degrees(math.atan2(ea[1], ea[0])), relief))
    A.allow.add(B.id)
    TABS.append(dict(A=A.id, B=B.id, p=mid.tolist(), out=out.tolist(), e=e.tolist(), w=w, t=B.t, play=play, along=along))


def thru(plates, p, out, d, Ls, body, p_nut, head='shcs', nut='nyloc', hole=None, w_head=1, w_nut=1, via=(), holes_extra=None, bom=None):
    """a screw straight through plates (head side first): p on the first plate's outer face, out = outwards there, p_nut on the last one's outer face.
    via = plates it squeezes without going through them"""
    p, out, pn = np.asarray(p, float), unit(out), np.asarray(p_nut, float)
    for q in plates: q.hole3(p, hole or CLR[d])
    tw = L.DIN125[d][2]
    ids = [q.id for q in plates]
    wh = [fastener('washer', d, loc=at(*(p + out * tw * k), tuple(out)), body=body, bom='washerM%d' % d, into=[ids[0]]) for k in range(w_head)]
    scr = fastener(head, d, Ls, loc=at(*(p + out * tw * w_head), tuple(out)), body=body, into=ids + [w.id for w in wh], holes={**{i: 'clr' for i in ids}, **(holes_extra or {})})
    if via: HOLES[-1]['via'] = list(via)
    HOLES[-1]['nut'] = True
    wn = [fastener('washer', d, loc=at(*(pn - out * tw * k), tuple(-out)), body=body, bom='washerM%d' % d, into=[ids[-1], scr.id]) for k in range(w_nut)]
    n = fastener(nut, d, loc=at(*(pn - out * tw * w_nut), tuple(-out)), body=body, bom='%sM%d' % (nut, d), into=[ids[-1], scr.id] + [w.id for w in wn])
    over = (Ls - tw * (w_head + w_nut) - float((p - pn) @ out)) - {'nyloc': L.DIN985, 'fnut': {k: (0, v[2]) for k, v in L.ISO4161.items()}, 'hnut': L.ISO4032, 'tnut': L.DIN439}[nut][d][1]
    assert over >= 0.7, 'thru %s: M%d x %g only %.2f mm past its nut' % (ids, d, Ls, over)
    HOLES[-1 - 0]['over'] = round(over, 2)
    return scr, n


def sleeve(pid, name, body, p, ax, length, do, di, bom, allow=(), mass=None, color=None, mat='steel', tap=None):
    """a bought spacer sleeve / shaft / bush as a tube from p along ax. tap = (thread, depth, ends 1 or 2): its threaded holes (the first end is p)"""
    p, ax = np.asarray(p, float), unit(ax); q = p + ax * length
    sh = cyl(do / 2, tuple(p), tuple(q))
    if di: sh = sh.cut(cyl(di / 2, tuple(p - ax), tuple(q + ax)))
    if tap:
        for e, d_ in ((p, ax), (q, -ax))[:tap[2]]: sh = sh.cut(cyl(TAP[tap[0]] / 2, tuple(e - d_), tuple(e + d_ * tap[1])))
    m = mass if mass is not None else sh.Volume() * 7.85e-6
    return add(pid, name, body, bom, sh, mat=mat, mass=round(m, 4), color=color or COL['steel'], proc='BUY', allow=list(allow))
