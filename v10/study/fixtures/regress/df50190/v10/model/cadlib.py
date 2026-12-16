""""""
import math
import numpy as np
import cadquery as cq
from cadquery import Vector as V
D = math.pi / 180

def box(x0, x1, y0, y1, z0, z1):
    (x0, x1) = (min(x0, x1), max(x0, x1))
    (y0, y1) = (min(y0, y1), max(y0, y1))
    (z0, z1) = (min(z0, z1), max(z0, z1))
    return cq.Solid.makeBox(x1 - x0, y1 - y0, z1 - z0, V(x0, y0, z0))

def cyl(r, a, b):
    """"""
    (a, b) = (V(*a), V(*b))
    d = b - a
    return cq.Solid.makeCylinder(r, d.Length, a, d.normalized())

def tube(ro, ri, a, b):
    return cyl(ro, a, b).cut(cyl(ri, a, b))

def cone(r1, r2, a, b):
    (a, b) = (V(*a), V(*b))
    d = b - a
    return cq.Solid.makeCone(r1, r2, d.Length, a, d.normalized())

def revolve_y(profile, deg=360):
    """"""
    wp = cq.Workplane('XY').polyline(profile).close()
    return wp.revolve(deg, (0, 0, 0), (0, 1, 0)).val()

def revolve_z(profile, deg=360):
    """"""
    wp = cq.Workplane('XZ').polyline(profile).close()
    return wp.revolve(deg, (0, 0, 0), (0, 1, 0)).val()

def _circ3(a, b, c):
    (ax, ay) = a
    (bx, by) = b
    (cx, cy) = c
    d = 2.0 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return None
    ux = ((ax * ax + ay * ay) * (by - cy) + (bx * bx + by * by) * (cy - ay) + (cx * cx + cy * cy) * (ay - by)) / d
    uy = ((ax * ax + ay * ay) * (cx - bx) + (bx * bx + by * by) * (ax - cx) + (cx * cx + cy * cy) * (bx - ax)) / d
    return ((ux, uy), math.hypot(ax - ux, ay - uy))
(SAG, SAG_MAX) = (0.02, 0.12)

def _fit_run(run, tol):
    """"""
    if len(run) == 2:
        return [('L', run[0], run[1])]
    if len(run) >= 3:
        m = len(run) // 2
        cr = _circ3(run[0], run[m], run[-1])
        if cr is not None and cr[1] < 5000.0:
            ((ux, uy), R) = cr
            dev = max((abs(math.hypot(p[0] - ux, p[1] - uy) - R) for p in run))
            ang = [math.atan2(p[1] - uy, p[0] - ux) for p in run]
            dd = [(ang[i + 1] - ang[i] + math.pi) % (2 * math.pi) - math.pi for i in range(len(ang) - 1)]
            mono = all((x > 0 for x in dd)) or all((x < 0 for x in dd))
            chord = math.hypot(run[-1][0] - run[0][0], run[-1][1] - run[0][1])
            step = [abs(x) for x in dd]
            med = sorted(step)[len(step) // 2]
            close = all((R * (1 - math.cos(x / 2)) <= SAG or (len(run) >= 5 and x <= 1.3 * med and (R * (1 - math.cos(x / 2)) <= SAG_MAX)) for x in step))
            if dev <= tol and mono and close and (abs(sum(dd)) < math.radians(300)) and (R >= 0.75) and (chord >= 0.1):
                return [('A', run[0], run[m], run[-1])]
        (a, b) = (np.array(run[0]), np.array(run[-1]))
        ab = b - a
        L = np.linalg.norm(ab)
        if L > 1e-09:
            dmax = max((abs(ab[0] * (p[1] - a[1]) - ab[1] * (p[0] - a[0])) / L for p in run))
            if dmax <= tol:
                return [('L', run[0], run[-1])]
    k = len(run) // 2
    return _fit_run(run[:k + 1], tol) + _fit_run(run[k:], tol)

def fit_profile(pts, closed=True, tol=0.01, short=2.5):
    P = []
    for p in pts:
        q = (float(p[0]), float(p[1]))
        if not P or math.hypot(q[0] - P[-1][0], q[1] - P[-1][1]) > 0.0001:
            P.append(q)
    if closed and len(P) > 2 and (math.hypot(P[0][0] - P[-1][0], P[0][1] - P[-1][1]) <= 0.0001):
        P.pop()
    n = len(P)
    if n < 3 and closed:
        return None
    if closed:
        L = [math.hypot(P[(i + 1) % n][0] - P[i][0], P[(i + 1) % n][1] - P[i][1]) for i in range(n)]
        longs = [i for i in range(n) if L[i] >= short]
        s0 = longs[0] if longs else 0
        P = P[s0:] + P[:s0]
        L = L[s0:] + L[:s0]
        P = P + [P[0]]
    else:
        L = [math.hypot(P[i + 1][0] - P[i][0], P[i + 1][1] - P[i][1]) for i in range(n - 1)]
    out = []
    (i, m_) = (0, len(L))
    while i < m_:
        if L[i] >= short:
            out.append(('L', P[i], P[i + 1]))
            i += 1
        else:
            j = i
            while j < m_ and L[j] < short:
                j += 1
            out.extend(_fit_run(P[i:j + 1], tol))
            i = j
    mer = []
    for e in out:
        if mer and e[0] == 'L' and (mer[-1][0] == 'L'):
            (a, b) = (np.array(mer[-1][1]), np.array(mer[-1][2]))
            c = np.array(e[2])
            (u, v) = (b - a, c - b)
            if np.linalg.norm(u) > 1e-09 and np.linalg.norm(v) > 1e-09 and (abs(u[0] * v[1] - u[1] * v[0]) / (np.linalg.norm(u) * np.linalg.norm(v)) < 0.0002) and (u @ v > 0):
                mer[-1] = ('L', mer[-1][1], e[2])
                continue
        mer.append(e)
    return mer

def _sampled(els, step=math.radians(1.0)):
    """"""
    out = []
    for e in els:
        if e[0] == 'L':
            out.append(e[1])
            continue
        ((ux, uy), R) = _circ3(e[1], e[2], e[3])
        (t0, tm, t1) = (math.atan2(p[1] - uy, p[0] - ux) for p in e[1:])
        (dm, sw) = ((tm - t0) % (2 * math.pi), (t1 - t0) % (2 * math.pi))
        if dm > sw:
            sw -= 2 * math.pi
        n = max(2, int(abs(sw) / step) + 1)
        out += [(ux + R * math.cos(t0 + sw * k / n), uy + R * math.sin(t0 + sw * k / n)) for k in range(n)]
    return out

def off_outline(pts, els, thick=0.15):
    """"""
    from shapely.geometry import Polygon
    (a, b) = (Polygon([(p[0], p[1]) for p in pts]).buffer(0), Polygon(_sampled(els)).buffer(0))
    return not a.symmetric_difference(b).buffer(-thick / 2).is_empty

def profile_wp(wp, pts):
    """"""
    els = fit_profile(pts)
    if not els or len(els) < 2 or off_outline(pts, els):
        return wp.polyline([(p[0], p[1]) for p in pts]).close()
    w = wp.moveTo(*els[0][1])
    for e in els:
        if e[0] == 'L':
            w = w.lineTo(*e[2])
        else:
            w = w.threePointArc(tuple(e[2]), tuple(e[3]))
    return w.close()

def _extrude_prof(wp, pts, h):
    """"""
    try:
        s = profile_wp(wp, pts).extrude(h).val()
        ref = abs(_shoelace(pts)) * abs(h)
        if s.Volume() < 0:
            s = cq.Solid(s.wrapped.Reversed())
        if s.isValid() and ref > 0 and (abs(abs(s.Volume()) - ref) / ref < 0.002):
            return s
    except Exception:
        pass
    s = wp.polyline([(p[0], p[1]) for p in pts]).close().extrude(h).val()
    return s if s.Volume() >= 0 else cq.Solid(s.wrapped.Reversed())

def _shoelace(pts):
    a = 0.0
    for i in range(len(pts)):
        (x0, y0) = (pts[i][0], pts[i][1])
        (x1, y1) = (pts[(i + 1) % len(pts)][0], pts[(i + 1) % len(pts)][1])
        a += x0 * y1 - x1 * y0
    return 0.5 * a

def extrude_xy(pts, z0, z1):
    return _extrude_prof(cq.Workplane('XY').workplane(offset=z0), pts, z1 - z0)

def extrude_xz(pts, y0, y1):
    """"""
    pl = cq.Plane(origin=(0, y0, 0), xDir=(1, 0, 0), normal=(0, -1, 0))
    return _extrude_prof(cq.Workplane(pl), [(p[0], p[1]) for p in pts], -(y1 - y0))

def extrude_yz(pts, x0, x1):
    """"""
    pl = cq.Plane(origin=(x0, 0, 0), xDir=(0, 1, 0), normal=(1, 0, 0))
    return _extrude_prof(cq.Workplane(pl), [(p[0], p[1]) for p in pts], x1 - x0)

def mirror_fix(s):
    if s.Volume() < 0:
        s = cq.Solid(s.wrapped.Reversed())
    return s

def frame(origin, xdir, ydir):
    """"""
    x = V(*xdir).normalized()
    y = V(*ydir).normalized()
    z = x.cross(y)
    from OCP.gp import gp_Trsf
    t = gp_Trsf()
    t.SetValues(x.x, y.x, z.x, origin[0], x.y, y.y, z.y, origin[1], x.z, y.z, z.z, origin[2])
    return cq.Location(t)

def place(shape, loc):
    return shape.moved(loc)

def fillet_try(shape, r, edges):
    try:
        out = shape.fillet(r, edges)
        if out.isValid():
            return out
    except Exception:
        pass
    return shape

def chamfer_try(shape, d, edges):
    try:
        out = shape.chamfer(d, None, edges)
        if out.isValid():
            return out
    except Exception:
        pass
    return shape

def edges_near(shape, pred):
    return [e for e in shape.Edges() if pred(e.Center())]

def union(*shapes):
    s = shapes[0]
    for o in shapes[1:]:
        s = s.fuse(o)
    return s.clean()

def compound(shapes):
    return cq.Compound.makeCompound([s for s in shapes if s is not None])

def hexagon(s_flat):
    return s_flat / math.cos(30 * D)
ISO4762 = {3: (5.5, 3.0, 2.5), 4: (7.0, 4.0, 3.0), 5: (8.5, 5.0, 4.0), 6: (10.0, 6.0, 5.0), 8: (13.0, 8.0, 6.0), 10: (16.0, 10.0, 8.0), 12: (18.0, 12.0, 10.0)}
ISO7380 = {3: (5.7, 1.65, 2.0), 4: (7.6, 2.2, 2.5), 5: (9.5, 2.75, 3.0), 6: (10.5, 3.3, 4.0), 8: (14.0, 4.4, 5.0), 10: (17.5, 5.5, 6.0), 12: (21.0, 6.6, 8.0)}
ISO7380_2 = {3: (6.9, 0.6), 4: (9.4, 0.7), 5: (11.8, 0.8), 6: (13.6, 1.0), 8: (17.9, 1.3)}
ISO10642 = {3: (6.72, 1.86, 2.0), 4: (8.96, 2.48, 2.5), 5: (11.2, 3.1, 3.0), 6: (13.44, 3.72, 4.0), 8: (17.92, 4.96, 5.0), 10: (22.4, 6.2, 6.0)}
DIN985 = {3: (5.5, 4.0), 4: (7.0, 5.0), 5: (8.0, 5.0), 6: (10.0, 6.0), 8: (13.0, 8.0), 10: (16.0, 10.0), 12: (18.0, 12.0)}
DIN125 = {3: (3.2, 7.0, 0.5), 4: (4.3, 9.0, 0.8), 5: (5.3, 10.0, 1.0), 6: (6.4, 12.0, 1.6), 8: (8.4, 16.0, 1.6), 10: (10.5, 20.0, 2.0), 12: (13.0, 24.0, 2.5)}
DIN9021 = {3: (3.2, 9.0, 0.8), 4: (4.3, 12.0, 1.0), 5: (5.3, 15.0, 1.2), 6: (6.4, 18.0, 1.6), 8: (8.4, 24.0, 2.0), 10: (10.5, 30.0, 2.5)}

def _shank(d, L):
    s = cq.Solid.makeCylinder(d / 2 * 0.94, L - 0.6, V(0, 0, -L + 0.6), V(0, 0, 1))
    tip = cq.Solid.makeCone(d / 2 * 0.94 - 0.5, d / 2 * 0.94, 0.6, V(0, 0, -L), V(0, 0, 1))
    return s.fuse(tip)

def shcs(d, L):
    (dk, k, s) = ISO4762[d]
    head = cq.Workplane('XY').circle(dk / 2).extrude(k).edges('>Z').chamfer(min(0.5, k * 0.12)).val()
    sock = cq.Workplane('XY').workplane(offset=k * 0.4).polygon(6, hexagon(s)).extrude(k).val()
    return head.cut(sock).fuse(_shank(d, L)).clean()
DIN7984 = {3: (5.5, 2.0, 2.0), 4: (7.0, 2.8, 2.5), 5: (8.5, 3.5, 3.0), 6: (10.0, 4.0, 4.0)}

def lhcs(d, L):
    """"""
    (dk, k, s) = DIN7984[d]
    head = cq.Workplane('XY').circle(dk / 2).extrude(k).edges('>Z').chamfer(min(0.4, k * 0.12)).val()
    sock = cq.Workplane('XY').workplane(offset=k * 0.35).polygon(6, hexagon(s)).extrude(k).val()
    return head.cut(sock).fuse(_shank(d, L)).clean()
ISO4014 = {3: (5.5, 2.0), 4: (7.0, 2.8), 5: (8.0, 3.5), 6: (10.0, 4.0), 8: (13.0, 5.3), 10: (16.0, 6.4), 12: (18.0, 7.5)}
ISO4161 = {5: (8.0, 11.8, 5.0, 1.0), 6: (10.0, 14.2, 6.0, 1.1), 8: (13.0, 17.9, 8.0, 1.2), 10: (15.0, 21.8, 10.0, 1.5)}
ISO4032 = {3: (5.5, 2.4), 4: (7.0, 3.2), 5: (8.0, 4.7), 6: (10.0, 5.2), 8: (13.0, 6.8), 10: (16.0, 8.4), 12: (18.0, 10.8)}
DIN439 = {6: (10.0, 3.2), 8: (13.0, 4.0), 10: (17.0, 5.0), 12: (19.0, 6.0)}

def hbolt(d, L):
    (s, k) = ISO4014[d]
    return cq.Workplane('XY').polygon(6, hexagon(s)).extrude(k).val().fuse(_shank(d, L)).clean()

def bhcs(d, L):
    (dk, k, s) = ISO7380[d]
    prof = [(0, 0), (dk / 2, 0), (dk / 2, k * 0.25)]
    for i in range(1, 9):
        a = i / 8 * math.pi / 2
        prof.append((dk / 2 * math.cos(a) * 0.98 + 0.01, k * 0.25 + k * 0.75 * math.sin(a)))
    prof.append((0, k))
    head = revolve_y([(p[0], p[1]) for p in prof])
    head = head.transformGeometry(cq.Matrix([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0]]))
    sock = cq.Workplane('XY').workplane(offset=k * 0.35).polygon(6, hexagon(s)).extrude(k).val()
    return head.cut(sock).fuse(_shank(d, L)).clean()

def bhcsf(d, L):
    """"""
    (dc, c) = ISO7380_2[d]
    return bhcs(d, L).fuse(cq.Solid.makeCylinder(dc / 2, c, V(0, 0, 0), V(0, 0, 1))).clean()

def fhcs(d, L):
    (dk, k, s) = ISO10642[d]
    head = cq.Solid.makeCone(d / 2, dk / 2, k, V(0, 0, -k), V(0, 0, 1))
    sock = cq.Workplane('XY').workplane(offset=-k * 0.7).polygon(6, hexagon(s)).extrude(k).val()
    return head.cut(sock).fuse(_shank(d, L - k).translate(V(0, 0, -k))).clean()

def nyloc(d):
    (s, m) = DIN985[d]
    hexa = cq.Workplane('XY').polygon(6, hexagon(s)).extrude(m * 0.72).val()
    hexa = hexa.intersect(cq.Solid.makeCone(hexagon(s) / 2 + 0.6, hexagon(s) / 2 + 0.6 + m, m, V(0, 0, -0.6), V(0, 0, 1)))
    dome = cq.Solid.makeCylinder(s * 0.46, m * 0.28, V(0, 0, m * 0.72), V(0, 0, 1))
    hole = cq.Solid.makeCylinder(d / 2 * 0.86, m + 1, V(0, 0, -0.5), V(0, 0, 1))
    return hexa.fuse(dome).cut(hole).clean()

def fnut(d):
    """"""
    (s, dc, m, c) = ISO4161[d]
    fl = cq.Solid.makeCylinder(dc / 2, c, V(0, 0, 0), V(0, 0, 1))
    hx = cq.Workplane('XY').polygon(6, hexagon(s)).extrude(m).val()
    return fl.fuse(hx).cut(cq.Solid.makeCylinder(d / 2 * 0.86, m + 2, V(0, 0, -1), V(0, 0, 1))).clean()

def hnut(d, thin=False):
    """"""
    (s, m) = (DIN439 if thin else ISO4032)[d]
    return cq.Workplane('XY').polygon(6, hexagon(s)).extrude(m).val().cut(cq.Solid.makeCylinder(d / 2 * 0.86, m + 2, V(0, 0, -1), V(0, 0, 1))).clean()

def washer(d, large=False):
    (di, do, t) = (DIN9021 if large else DIN125)[d]
    return cq.Solid.makeCylinder(do / 2, t, V(0, 0, 0), V(0, 0, 1)).cut(cq.Solid.makeCylinder(di / 2, t, V(0, 0, 0), V(0, 0, 1)))

def rivnut(d=5, grip=3.0):
    """"""
    head = cq.Solid.makeCylinder(5.0, 1.0, V(0, 0, 0), V(0, 0, 1))
    body = cq.Solid.makeCylinder(3.5, 11.0, V(0, 0, -11.0), V(0, 0, 1))
    hole = cq.Solid.makeCylinder(d / 2 * 0.86, 13, V(0, 0, -12), V(0, 0, 1))
    return head.fuse(body).cut(hole).clean()

def circlip(shaft_d):
    """"""
    t = 1.0 if shaft_d <= 16 else 1.2
    ro = shaft_d / 2 + (2.3 if shaft_d <= 12 else 2.8)
    ri = shaft_d / 2 - 0.4
    ring = cq.Solid.makeCylinder(ro, t, V(0, 0, 0), V(0, 0, 1)).cut(cq.Solid.makeCylinder(ri, t, V(0, 0, 0), V(0, 0, 1)))
    gap = box(-2.2, 2.2, ri - 1, ro + 1, -1, t + 1)
    lugs = [cq.Solid.makeCylinder(1.6, t, V(sx * 3.4, ro - 0.6, 0), V(0, 0, 1)) for sx in (-1, 1)]
    holes = [cq.Solid.makeCylinder(0.7, t, V(sx * 3.4, ro - 0.6, 0), V(0, 0, 1)) for sx in (-1, 1)]
    out = ring.cut(gap)
    for (l, h) in zip(lugs, holes):
        out = out.fuse(l).cut(h)
    return out.clean()
ISO4026_S = {4: 2.0, 5: 2.5, 6: 3.0, 8: 4.0, 10: 5.0}

def grub(d, L):
    """"""
    s = ISO4026_S[d]
    sock = cq.Workplane('XY').workplane(offset=-0.6 * d).polygon(6, hexagon(s)).extrude(0.6 * d + 1).val()
    body = cq.Solid.makeCylinder(d / 2 * 0.95, L - 0.5, V(0, 0, -L + 0.5), V(0, 0, 1))
    point = cq.Solid.makeCone(d * 0.35, d / 2 * 0.95, 0.5, V(0, 0, -L), V(0, 0, 1))
    return body.fuse(point).cut(sock).clean()

def nut_thin(d, s, m):
    """"""
    h = cq.Workplane('XY').polygon(6, hexagon(s)).extrude(m).val().translate(V(0, 0, -m))
    h = h.intersect(cq.Solid.makeCone(hexagon(s) / 2 + m, hexagon(s) / 2 - 0.3, m + 0.0, V(0, 0, -m), V(0, 0, 1)))
    h = h.intersect(cq.Solid.makeCone(hexagon(s) / 2 - 0.3, hexagon(s) / 2 + m, m, V(0, 0, -m), V(0, 0, 1)))
    return h.cut(cq.Solid.makeCylinder(d / 2 * 0.86, m + 2, V(0, 0, -m - 1), V(0, 0, 1))).clean()

def bearing_62(d=10.0, D=30.0, B=9.0):
    """"""
    (ro, ri) = (D / 2, d / 2)
    t = (D - d) / 2
    outer = cq.Solid.makeCylinder(ro, B, V(0, 0, -B / 2), V(0, 0, 1)).cut(cq.Solid.makeCylinder(ro - 0.3 * t, B, V(0, 0, -B / 2), V(0, 0, 1)))
    inner = cq.Solid.makeCylinder(ri + 0.35 * t, B, V(0, 0, -B / 2), V(0, 0, 1)).cut(cq.Solid.makeCylinder(ri, B, V(0, 0, -B / 2), V(0, 0, 1)))
    seal = cq.Solid.makeCylinder(ro - 0.3 * t, B - 0.8, V(0, 0, -B / 2 + 0.4), V(0, 0, 1)).cut(cq.Solid.makeCylinder(ri + 0.35 * t, B - 0.8, V(0, 0, -B / 2 + 0.4), V(0, 0, 1)))
    return compound([outer, inner, seal])

def bearing_6001():
    """"""
    outer = cq.Solid.makeCylinder(14.0, 8, V(0, 0, -4), V(0, 0, 1)).cut(cq.Solid.makeCylinder(11.6, 8, V(0, 0, -4), V(0, 0, 1)))
    inner = cq.Solid.makeCylinder(8.6, 8, V(0, 0, -4), V(0, 0, 1)).cut(cq.Solid.makeCylinder(6.0, 8, V(0, 0, -4), V(0, 0, 1)))
    seal = cq.Solid.makeCylinder(11.6, 7.2, V(0, 0, -3.6), V(0, 0, 1)).cut(cq.Solid.makeCylinder(8.6, 7.2, V(0, 0, -3.6), V(0, 0, 1)))
    return compound([outer, inner, seal])

def igus_flange(d1, d2, b1, d3, b2):
    """"""
    p = [(d1 / 2, 0), (d3 / 2, 0), (d3 / 2, b2), (d2 / 2, b2), (d2 / 2, b1), (d1 / 2, b1)]
    return revolve_z([(x, z) for (x, z) in p])

def igus_sleeve(d1, d2, b1):
    return cq.Solid.makeCylinder(d2 / 2, b1, V(0, 0, 0), V(0, 0, 1)).cut(cq.Solid.makeCylinder(d1 / 2, b1, V(0, 0, 0), V(0, 0, 1)))

def helix_spring(mean_r, wire_r, pitch, turns, closed_ends=True):
    """"""
    h = pitch * turns
    path = cq.Wire.makeHelix(pitch, h, mean_r)
    prof = cq.Wire.makeCircle(wire_r, V(mean_r, 0, 0), V(0, 1, 0))
    return cq.Solid.sweep(prof, [], path, isFrenet=True)

def ext_spring(L_hooks, wire_d=1.2, od=11.2):
    """"""
    r = (od - wire_d) / 2
    body_len = L_hooks - 2 * r * 2.0
    coils = body_len / wire_d
    body = helix_spring(r, wire_d / 2, wire_d, coils).translate(V(0, 0, 2 * r))
    hook = lambda z0, s: cq.Solid.makeTorus(r, wire_d / 2, V(0, z0, 0), V(1, 0, 0)) if False else cq.Workplane('YZ').center(0, z0 + s * r).circle(r + wire_d / 2).circle(r - wire_d / 2).extrude(wire_d / 2, both=True).val()
    return compound([body, hook(0, 1), hook(L_hooks, -1)])

def pot_magnet():
    """"""
    pot = cq.Solid.makeCylinder(8.0, 4.5, V(0, 0, -4.5), V(0, 0, 1))
    cs = cq.Solid.makeCone(1.75, 3.6, 1.9, V(0, 0, -4.5), V(0, 0, 1)).fuse(cq.Solid.makeCylinder(1.75, 4.5, V(0, 0, -4.5), V(0, 0, 1)))
    mag = cq.Solid.makeCylinder(6.6, 3.2, V(0, 0, -3.2), V(0, 0, 1))
    return compound([pot.cut(mag).cut(cs), mag.cut(cs)])

def htd_outline(n, od, depth=2.06, width=3.05, pts_per_tooth=14):
    """"""
    out = []
    pitch_ang = 2 * math.pi / n
    half = width / 2 / (od / 2)
    for k in range(n):
        c = k * pitch_ang
        for j in range(pts_per_tooth):
            a = c - pitch_ang / 2 + pitch_ang * j / pts_per_tooth
            da = (a - c + math.pi) % (2 * math.pi) - math.pi
            if abs(da) < half:
                g = math.cos(da / half * math.pi / 2)
                r = od / 2 - depth * g ** 0.8
            else:
                r = od / 2
            out.append((r * math.cos(a), r * math.sin(a)))
    return out

def pulley(n, width_teeth, flange_extra=3.0, flange_t=1.5, bore=8.0, hub=None, flanges=(True, True)):
    """"""
    pd = n * 5 / math.pi
    od = pd - 1.144
    teeth = extrude_xy(htd_outline(n, od), 0, width_teeth)
    fl = [cq.Solid.makeCylinder(od / 2 + flange_extra, flange_t, V(0, 0, z), V(0, 0, 1)) for (z, on) in zip((-flange_t, width_teeth), flanges) if on]
    s = teeth
    for f in fl:
        s = s.fuse(f)
    if hub:
        s = s.fuse(cq.Solid.makeCylinder(hub[0], hub[1], V(0, 0, -flange_t - hub[1]), V(0, 0, 1)))
    s = s.cut(cq.Solid.makeCylinder(bore / 2, 200, V(0, 0, -100), V(0, 0, 1)))
    return (s.clean(), pd)

def belt_loop(c1, r1, c2, r2, width, z0):
    """"""
    d = math.hypot(c2[0] - c1[0], c2[1] - c1[1])
    phi = math.atan2(c2[1] - c1[1], c2[0] - c1[0])
    al = math.acos((r1 - r2) / d)
    path = []

    def arc(c, r, a0, a1, n):
        for i in range(n + 1):
            a = a0 + (a1 - a0) * i / n
            path.append((c[0] + r * math.cos(a), c[1] + r * math.sin(a), math.cos(a), math.sin(a)))
    arc(c2, r2, phi + al, phi - al, 40)
    arc(c1, r1, phi - al, phi + al - 2 * math.pi, 220)
    seg = [0.0]
    for i in range(1, len(path)):
        seg.append(seg[-1] + math.hypot(path[i][0] - path[i - 1][0], path[i][1] - path[i - 1][1]))
    L = seg[-1]
    (outer, inner) = ([], [])
    nstep = 1600
    j = 0
    for i in range(nstep):
        s = L * i / nstep
        while j < len(seg) - 2 and seg[j + 1] < s:
            j += 1
        f = (s - seg[j]) / max(1e-09, seg[j + 1] - seg[j])
        x = path[j][0] + f * (path[j + 1][0] - path[j][0])
        y = path[j][1] + f * (path[j + 1][1] - path[j][1])
        nx = path[j][2] + f * (path[j + 1][2] - path[j][2])
        ny = path[j][3] + f * (path[j + 1][3] - path[j][3])
        nl = math.hypot(nx, ny)
        nx /= nl
        ny /= nl
        ph = s % 5.0 / 5.0
        tooth = max(0.0, math.cos((ph - 0.5) * 2 * math.pi)) ** 0.6 if abs(ph - 0.5) < 0.31 else 0.0
        outer.append((x + nx * 1.15, y + ny * 1.15))
        inner.append((x - nx * (0.6 + 2.06 * tooth), y - ny * (0.6 + 2.06 * tooth)))
    ring_o = cq.Workplane('XY').workplane(offset=z0).polyline(outer).close().extrude(width).val()
    ring_i = cq.Workplane('XY').workplane(offset=z0 - 1).polyline(inner).close().extrude(width + 2).val()
    return ring_o.cut(ring_i)

def wheel_parts(R=100.0, hw=25.0, hub_W=55.0, brg=(10.0, 30.0, 9.0)):
    prof = [(58.6, -20.0)]
    for i in range(0, 33):
        a = -math.pi / 2 + math.pi * i / 32
        (c, s) = (math.cos(a), math.sin(a))
        rc = 78.0
        prof.append((rc + (R - 4.0 - rc) * math.copysign(abs(c) ** 0.55, c), hw * math.copysign(abs(s) ** 0.62, s)))
    prof.append((58.6, 20.0))
    carcass = revolve_y([(p[0], p[1]) for p in prof]).transformGeometry(cq.Matrix([[1, 0, 0, 0], [0, 0, -1, 0], [0, 1, 0, 0]]))
    blocks = []
    n = 30
    for k in range(n):
        for (row, zc) in ((0, -9.0), (1, 9.0)):
            a = (k + 0.5 * row) / n * 2 * math.pi
            blk = cq.Workplane('XY').box(8.5, 4.2, 13.0).edges('|Y').fillet(1.0).val()
            blk = blk.rotate(V(0, 0, 0), V(0, 1, 0), 18 if row else -18)
            blk = blk.translate(V(0, R - 2.1, zc)).rotate(V(0, 0, 0), V(0, 0, 1), a / D)
            blocks.append(blk)
        a = (k + 0.25) / n * 2 * math.pi
        sh = cq.Workplane('XY').box(6.0, 3.0, 6.0).edges('|Y').fillet(0.8).val()
        for zc in (-19.5, 19.5):
            blocks.append(sh.translate(V(0, R - 8.0, zc)).rotate(V(0, 0, 0), V(0, 0, 1), a / D))
    tyre = compound([carcass] + blocks)
    half = lambda sgn: revolve_z([(x, sgn * z) for (x, z) in [(14.0, 0.2), (31.0, 0.2), (31.0, 3.0), (52.0, 3.0), (52.0, 9.0), (56.0, 9.0), (56.0, 18.5), (58.6, 18.5), (62.0, 22.0), (62.0, 24.0), (54.0, 24.0), (54.0, 20.5), (36.0, 20.5), (33.0, 26.0), (14.0, 26.0)]])
    (rim_a, rim_b) = (half(1), half(-1))
    holes = [cq.Solid.makeCylinder(2.75, 60, V(42.0 * math.cos(k * math.pi / 2 + math.pi / 4), 42.0 * math.sin(k * math.pi / 2 + math.pi / 4), -30), V(0, 0, 1)) for k in range(4)]
    lighten = [cq.Solid.makeCylinder(5.5, 60, V(46.0 * math.cos(k * math.pi / 3), 46.0 * math.sin(k * math.pi / 3), -30), V(0, 0, 1)) for k in range(6)]
    for h in holes + lighten:
        rim_a = rim_a.cut(h)
        rim_b = rim_b.cut(h)
    bore = cq.Solid.makeCylinder(brg[1] / 2, 80, V(0, 0, -40), V(0, 0, 1))
    rim_a = rim_a.cut(bore)
    rim_b = rim_b.cut(bore)
    seat = lambda z: cq.Solid.makeCylinder(14.0, 8, V(0, 0, z), V(0, 0, 1))
    bolts = []
    for k in range(4):
        a = k * math.pi / 2 + math.pi / 4
        bolts.append(place(bhcs(5, 45), cq.Location(V(42 * math.cos(a), 42 * math.sin(a), 24.0))))
        bolts.append(place(nyloc(5), cq.Location(V(42 * math.cos(a), 42 * math.sin(a), -24.0), V(1, 0, 0), 180)))
    valve = cyl(3.0, (0, 50, 8), (0, 64, 14)).fuse(cyl(4.2, (0, 60.5, 12.3), (0, 64, 14)))
    zb = hub_W / 2 - brg[2] / 2
    b1 = bearing_62(*brg).translate(V(0, 0, zb))
    b2 = bearing_62(*brg).translate(V(0, 0, -zb))
    return dict(tyre=tyre, rim=compound([rim_a, rim_b, valve]), rim_bolts=compound(bolts), bearings=compound([b1, b2]))

def motor_6376():
    """"""
    can = [(0, 0), (28.0, 0), (28.0, 6.0), (32.0, 8.0), (32.0, 80.0), (30.0, 83.0), (12.0, 83.0), (12.0, 89.0), (0, 89.0)]
    body = revolve_z([(r, zz) for (r, zz) in can])
    holes = [cq.Solid.makeCylinder(2.0, 10, V(r * math.cos(a), r * math.sin(a), -1), V(0, 0, 1)) for (r, a) in [(22.0, math.radians(-90.0 + 30.0 * k)) for k in range(12)]]
    for h in holes:
        body = body.cut(h)
    mesh = revolve_z([(32.0, 12.0), (35.0, 12.0), (35.0, 76.0), (32.0, 76.0)])
    shaft = cq.Solid.makeCylinder(4.0, 38.5, V(0, 0, -38.5), V(0, 0, 1)).cut(box(-5, 5, 3.4, 5, -38, -10))
    gland = cyl(5.5, (0, -31.0, 10.5), (0, -38.0, 10.5))
    wires = compound([cyl(2.4, (dx, -37.0, 10.5), (dx * 1.5, -70.0, 12.0)) for dx in (-5.0, 0.0, 5.0)])
    return dict(motor=compound([body.fuse(mesh).clean(), shaft, gland]), wires=wires, band=mesh)

def vesc_hd75():
    """"""
    hous = cq.Workplane('XY').box(75, 70, 15.0, centered=(True, True, False)).edges('|Z').fillet(3.0).val()
    lid = cq.Workplane('XY').workplane(offset=15.0).box(75, 70, 1.6, centered=(True, True, False)).edges('|Z').fillet(3.0).val()
    for (x, y) in ((-15, -10), (0, -10), (15, -10), (-7.5, 8), (7.5, 8)):
        lid = lid.cut(cq.Solid.makeCylinder(5.6, 3, V(x, y, 14), V(0, 0, 1)))
    caps = [cq.Solid.makeCylinder(5.0, 17.4 - 5.0, V(x, y, 5.0), V(0, 0, 1)) for (x, y) in ((-15, -10), (0, -10), (15, -10), (-7.5, 8), (7.5, 8))]
    screws = [cq.Solid.makeCylinder(2.6, 0.8, V(x, y, 16.6), V(0, 0, 1)) for (x, y) in ((-33, -30.5), (33, -30.5), (-33, 30.5), (33, 30.5))]
    holes = [cq.Solid.makeCylinder(1.6, 20, V(x, y, -1), V(0, 0, 1)) for (x, y) in ((-33, -30.5), (33, -30.5), (-33, 30.5), (33, 30.5))]
    for h in holes:
        hous = hous.cut(h)
    comm = box(37.5, 41.5, 10.0, 31.0, 3.0, 9.0)
    sense = box(-41.5, -37.5, -31.0, -14.0, 3.0, 9.0)
    glands = [cyl(3.4, (-37.5, y, 7.5), (-44.0, y, 7.5)) for y in (-12.0, 0.0, 12.0)] + [cyl(3.4, (37.5, y, 7.5), (44.0, y, 7.5)) for y in (-24.0, -12.0)]
    return compound([hous, lid] + caps + screws + [comm, sense] + glands)

def antispark_pro():
    case = cq.Workplane('XY').box(72, 37, 16.2, centered=(True, True, False)).edges('|X').fillet(3.0).val()
    caps = [box(sx * 36, sx * 39, -16.5, 16.5, 1.0, 15.2) for sx in (1, -1)]
    label = box(-26, 26, -12, 12, 16.2, 16.45)
    return compound([case] + caps + [label])

def vx4_receiver():
    return compound([cq.Workplane('XY').box(42, 20, 6.5, centered=(True, True, False)).edges('|Z').fillet(2).val(), box(21, 27, -6, 6, 0.8, 5.5)])

def vesc_connect():
    return compound([box(-15, 15, -11, 11, 0, 1.6), box(-12, 2, -8, 8, 1.6, 3.6), box(8, 14, -6, 6, 1.6, 5.4)])

def battery_brick(L, Wd, H):
    """"""
    b = cq.Workplane('XY').box(L, Wd, H, centered=(True, True, False)).edges().fillet(4.0).val()
    top = cq.Workplane('XY').workplane(offset=H - 0.6).box(L - 14, Wd - 12, 1.0, centered=(True, True, False)).edges('|Z').fillet(3).val()
    label = box(-L / 2 + 20, L / 2 - 40, Wd / 2, Wd / 2 + 0.25, 8, H - 12)
    return compound([b, top, label])

def xt90_pair():
    plug = cq.Workplane('XY').box(30.0, 21.0, 15.5, centered=(False, True, True)).edges('|X').fillet(1.5).val()
    return compound([plug, box(30.0, 33.0, -9.0, 9.0, -6.5, 6.5)])

def dc_jack():
    """"""
    flange = cq.Solid.makeCylinder(7.0, 2.0, V(0, 0, 0), V(0, 0, 1)).cut(cq.Solid.makeCylinder(3.0, 3, V(0, 0, -0.5), V(0, 0, 1)))
    body = cq.Solid.makeCylinder(6.0, 18.0, V(0, 0, -18.0), V(0, 0, 1))
    nut = cq.Workplane('XY').workplane(offset=-5.0).polygon(6, hexagon(15.0)).extrude(2.4).val().cut(cq.Solid.makeCylinder(6.0, 4, V(0, 0, -6), V(0, 0, 1)))
    lugs = [box(-1.0 + dx, 1.0 + dx, -0.3, 0.3, -25.0, -18.0) for dx in (-3.0, 3.0)]
    return compound([flange, body, nut] + lugs)

def push_button_16():
    """"""
    bezel = cq.Workplane('XY').circle(9.0).extrude(2.2).edges('>Z').fillet(0.8).val()
    cap = cq.Solid.makeCylinder(6.0, 0.8, V(0, 0, 2.2), V(0, 0, 1))
    ring = cq.Solid.makeCylinder(7.2, 0.3, V(0, 0, 2.2), V(0, 0, 1)).cut(cq.Solid.makeCylinder(6.2, 1, V(0, 0, 2.0), V(0, 0, 1)))
    body = cq.Solid.makeCylinder(8.0, 20.0, V(0, 0, -20.0), V(0, 0, 1))
    nut = cq.Workplane('XY').workplane(offset=-5.0).polygon(6, hexagon(19.0)).extrude(2.6).val().cut(cq.Solid.makeCylinder(8.0, 4, V(0, 0, -6), V(0, 0, 1)))
    pins = [box(-0.8 + dx, 0.8 + dx, -0.3, 0.3, -26.0, -20.0) for dx in (-4.5, -1.5, 1.5, 4.5)]
    return compound([bezel, cap, ring, body, nut] + pins)

def toggle_latch():
    """"""
    base = cq.Workplane('XY').box(30, 23, 1.2, centered=(False, True, False)).edges('|Z').fillet(2.0).val()
    for (x, y) in ((13, -5.0), (13, 5.0), (25, 0)):
        base = base.cut(cq.Solid.makeCylinder(2.2, 5, V(x, y, -1), V(0, 0, 1)))
    hinge = [cyl(2.6, (5.0, sy * 11.5, 4.0), (5.0, sy * 7.5, 4.0)).fuse(box(2.4, 7.6, sy * 11.5, sy * 7.5, 0.6, 4.0)) for sy in (-1, 1)]
    base = base.fuse(hinge[0]).fuse(hinge[1]).cut(cyl(1.0, (5.0, -12, 4.0), (5.0, 12, 4.0)))
    lever = cq.Workplane('XY').workplane(offset=6.0).box(27, 21.2, 1.2, centered=(False, True, False)).edges('|Z').fillet(2.0).val().translate(V(5.0, 0, 0))
    sides = [box(8.5, 32.0, sy * 10.0 - 0.6, sy * 10.0 + 0.6, 2.4, 7.2) for sy in (-1, 1)]
    pin = cyl(1.0, (5.0, -11.5, 4.0), (5.0, 11.5, 4.0))
    knuck = cyl(2.6, (5.0, -7.3, 4.0), (5.0, 7.3, 4.0))
    bail = compound([cyl(1.2, (28.0, -7.4, 5.0), (51.6, -7.4, 4.0)), cyl(1.2, (28.0, 7.4, 5.0), (51.6, 7.4, 4.0)), cyl(1.2, (51.6, -8.6, 4.0), (51.6, 8.6, 4.0))])
    keeper = cq.Workplane('XY').box(16, 23, 1.2, centered=(False, True, False)).edges('|Z').fillet(2.0).val().translate(V(38.0, 0, 0))
    keeper = keeper.fuse(box(48.5, 50.0, -5.0, 5.0, 1.2, 6.5)).cut(cq.Solid.makeCylinder(2.2, 5, V(42.0, 0, -1), V(0, 0, 1)))
    lev = lever
    for o in sides + [knuck]:
        lev = lev.fuse(o)
    return (compound([lev.clean(), pin, bail]), base.clean(), keeper)
