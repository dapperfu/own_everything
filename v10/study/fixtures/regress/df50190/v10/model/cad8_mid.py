""""""
from cad8_base import *
HOLE = dict(x0=XH - 37.5, x1=XH + 37.5, hw=65.0, r=18.0, edge=10.0)
CABLE = dict(d=10.0, back=22.0, z=-74.0)
TIP_R = 60.0

def cable_hole(half, d=None, up=20.0, down=20.0):
    """"""
    top = [np.array(q, float) for q in deck_top_line(half)]
    u = top[-2] - top[-1]
    ln = float(np.linalg.norm(u))
    u /= ln
    n = np.array([-u[1], u[0]])
    n = n if n[1] > 0 else -n
    assert ln > CABLE['back'] + CABLE['d'], 'the cable hole is not on the end flat (%.1f mm long)' % ln
    c = top[-1] + CABLE['back'] * u
    (a, b) = (c + up * n, c - down * n)
    return cyl((d or CABLE['d']) / 2, (a[0], a[1], CABLE['z']), (b[0], b[1], CABLE['z']))

def hand_hole(half, grow=0.0):
    """"""
    H = HOLE
    (w, R) = (H['hw'] + grow, H['edge'])
    xe = deck_top_line(half)[0][0]
    d = 1.0 if half == 'rear' else -1.0
    g = cq.Workplane('XZ').rect(H['x1'] - H['x0'] + 2 * grow, 2 * w).extrude(-400).edges('|Y').fillet(H['r'] + grow).val().translate(V((H['x0'] + H['x1']) / 2, YT - 200, 0))
    assert abs(xe - XH) < 3.0, xe
    for zs in (-1, 1):
        zc = zs * (H['hw'] + R)
        (x0, x1) = sorted((xe - d * R, xe + d * 2.0))
        (z0, z1) = sorted((zs * (H['hw'] - 1.0), zc))
        g = g.fuse(box(x0, x1, YT - 200, YT + 200, z0, z1).cut(cq.Solid.makeCylinder(R - grow, 500, V(xe - d * R, YT - 250, zc), V(0, 1, 0))))
    return g
FINGER = dict(x=(911.4, 958.3), hw=25.0, r=8.0)

def finger_hole(grow=0.0):
    """"""
    F = FINGER
    top = deck_top_line('front')
    f = lambda x: next((ya + (yb - ya) * (x - xa) / (xb - xa) for ((xa, ya), (xb, yb)) in zip(top[:-1], top[1:]) if xa <= x <= xb))
    (xa, xb) = F['x']
    (a, b) = (np.array([xa, f(xa)]), np.array([xb, f(xb)]))
    u = (b - a) / np.linalg.norm(b - a)
    n = np.array([-u[1], u[0]])
    c = 0.5 * (a + b)
    l_ = float(np.linalg.norm(b - a)) + 2 * grow
    g = cq.Workplane('XY').rect(l_, 2 * (F['hw'] + grow)).extrude(60.0).edges('|Z').fillet(F['r'] + grow).val().translate(V(0, 0, -30.0))
    return g.moved(mloc([[float(u[0]), 0.0, float(n[0]), float(c[0])], [float(u[1]), 0.0, float(n[1]), float(c[1])], [0.0, -1.0, 0.0, 0.0]]))

def deck_bent(half):
    """"""
    import sheet8 as SM
    from shapely.geometry import box as sb
    top = [np.array(q, float) for q in deck_top_line(half)]
    d = 1.0 if top[-1][0] > top[0][0] else -1.0
    sh = SM.Sheet(TD, 'al5052', name='deck_%s' % half)
    fl = sh.base((0.0, top[0][1], 0.0), (0, 0, -d), (d, 0, 0), 'hinge flat')
    chain = [fl]
    for k in range(1, len(top) - 1):
        (a, b, c) = (top[k - 1], top[k], top[k + 1])
        (u1, u2) = ((b - a) / np.linalg.norm(b - a), (c - b) / np.linalg.norm(c - b))
        deg = math.degrees(math.acos(max(-1.0, min(1.0, float(u1 @ u2)))))
        turn_up = (u1[0] * u2[1] - u1[1] * u2[0]) * d > 0
        prev = chain[-1]
        q = prev.local((b[0], b[1], 0.0))
        chain.append(prev.bend_at(q, (0, 1), deg, not turn_up, name='kick bend %d' % k))
    ends = [chain[0].local((top[0][0], top[0][1], 0.0))[1]] + [0.0] * (len(chain) - 1)
    for (k, f) in enumerate(chain):
        h1 = chain[k + 1].via.q[1] if k + 1 < len(chain) else f.local((top[-1][0], top[-1][1], 0.0))[1]
        f.outline(sb(-DECK_HW, ends[k], DECK_HW, h1))
    return sh

def deck_sheet(half):
    top = deck_top_line(half)
    dsh = deck_bent(half)
    s = dsh.solid()
    sgn = -1 if half == 'rear' else 1
    tip_x = top[-1][0]
    for zs in (-1, 1):
        (cx, cz) = (tip_x - sgn * TIP_R, zs * (DECK_HW - TIP_R))
        corner = box(tip_x - sgn * TIP_R, tip_x + sgn * 8, YT - 200, YT + 300, zs * (DECK_HW - TIP_R), zs * (DECK_HW + 5)).cut(cq.Solid.makeCylinder(TIP_R, 600, V(cx, YT - 250, cz), V(0, 1, 0)))
        s = s.cut(corner)
    s = s.cut(hand_hole(half)).cut(cable_hole(half))
    return (s.cut(finger_hole()) if half == 'front' else s, dsh)
RAIL_H = 49.5
RAIL_HK = 37.5
(RAIL_TAPER, RAIL_TAPER_IN) = (10.0, 25.0)
RAIL_END_GAP = 25.0
RAIL_END_CH = 0.5 * RAIL_HK
KN_RR = 21.0
KN_RF = 26.0
HP = (XH, Y0)

def _trim_poly(poly, s_cut):
    """"""
    out = [poly[0]]
    acc = 0.0
    for (a, b) in zip(poly[:-1], poly[1:]):
        l = math.hypot(b[0] - a[0], b[1] - a[1])
        if acc + l >= s_cut:
            f = (s_cut - acc) / l
            out.append((a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1])))
            return out
        out.append(b)
        acc += l
    return out

def _plen(poly):
    return sum((math.hypot(b[0] - a[0], b[1] - a[1]) for (a, b) in zip(poly[:-1], poly[1:])))

def rail_band(half):
    """"""
    und = deck_under_line(half)
    und = _trim_poly(und, _plen(und) - RAIL_END_GAP)
    return [(x, y - 0.3) for (x, y) in und]

def _line_isect(p, u, q, v):
    """"""
    det = u[0] * -v[1] - u[1] * -v[0]
    t = ((q[0] - p[0]) * -v[1] - (q[1] - p[1]) * -v[0]) / det
    return (p[0] + t * u[0], p[1] + t * u[1])

def _tapered(line, outer):
    """"""
    c = _line_isect(line[0], line[1], outer[0], outer[1])
    (ux, uy) = line[1]
    a = math.atan2(abs(uy), abs(ux)) + math.radians(RAIL_TAPER)
    return ((c[0] - ux * RAIL_TAPER_IN, c[1] - uy * RAIL_TAPER_IN), (math.copysign(math.cos(a), ux), math.copysign(math.sin(a), uy)))

def _crisp_band(half, x_hinge, facet_from=None):
    """"""
    from shapely.geometry import Polygon
    top = rail_band(half)

    def seg(i):
        ((xa, ya), (xb, yb)) = (top[i], top[i + 1])
        l = math.hypot(xb - xa, yb - ya)
        (ux, uy) = ((xb - xa) / l, (yb - ya) / l)
        (nx, ny) = (-uy, ux)
        if ny > 0:
            (nx, ny) = (-nx, -ny)
        return ((xa, ya), (ux, uy), (nx, ny), l, math.degrees(math.atan2(abs(yb - ya), abs(xb - xa))))
    segs = [seg(i) for i in range(len(top) - 1)]
    steep = max(range(len(segs)), key=lambda i: (round(segs[i][4], 3), segs[i][3]))
    runs = [0, steep] + ([len(segs) - 1] if abs(segs[-1][4] - segs[steep][4]) > 0.5 else [])
    if facet_from is not None:
        runs = [0, next((i for (i, s_) in enumerate(segs) if s_[4] > 0.5))] + runs[1:]
    lines = []
    for i in runs:
        (p, u, n, l, a) = segs[i]
        h_ = RAIL_H if i == 0 else RAIL_HK
        lines.append(((p[0] + n[0] * h_, p[1] + n[1] * h_), u))
    if facet_from is not None:
        lines[1] = ((facet_from, lines[0][0][1] + (facet_from - lines[0][0][0]) * lines[0][1][1] / lines[0][1][0]), lines[1][1])
    k_ = runs.index(steep)
    if k_ + 1 < len(lines):
        lines.insert(k_, _tapered(lines[k_], lines[k_ + 1]))
    bottom = [_line_isect(lines[k][0], lines[k][1], lines[k + 1][0], lines[k + 1][1]) for k in range(len(lines) - 1)]
    (pe, ue, ne, le, ae) = segs[-1]
    (xe, ye) = top[-1]
    eb = (xe + ne[0] * RAIL_HK, ye + ne[1] * RAIL_HK)
    yb = lines[0][0][1]
    c1 = (eb[0] + (xe - eb[0]) * RAIL_END_CH / RAIL_HK, eb[1] + (ye - eb[1]) * RAIL_END_CH / RAIL_HK)
    walk = [eb] + bottom[::-1] + [(x_hinge, yb)]
    (left, c2, k2) = (RAIL_END_CH, None, 1)
    for k in range(1, len(walk)):
        ((xa, ya), (xb_, yb_)) = (walk[k - 1], walk[k])
        l = math.hypot(xb_ - xa, yb_ - ya)
        if l >= left:
            c2 = (xa + (xb_ - xa) * left / l, ya + (yb_ - ya) * left / l)
            k2 = k
            break
        left -= l
    pts = [(x_hinge, top[0][1])] + top[1:] + [c1, c2] + walk[k2:]
    return Polygon(pts).buffer(0)

def _ease(poly, r=3.0):
    """"""
    return poly.buffer(-r, 32).buffer(2 * r, 32).buffer(-r, 32)

def _rear_rail_poly():
    from shapely.geometry import Polygon, Point
    band = _crisp_band('rear', XH - 0.05)
    kn = Point(XH, Y0).buffer(KN_RR, 64)
    yb = band.bounds[1]
    RF = KN_RF
    dx = math.sqrt((KN_RR + RF) ** 2 - (Y0 - yb + RF) ** 2)
    fc = (XH - dx, yb - RF)
    tp = (XH + (fc[0] - XH) * KN_RR / (KN_RR + RF), Y0 + (fc[1] - Y0) * KN_RR / (KN_RR + RF))
    tri = Polygon([(fc[0], yb), (XH, yb), tp, (fc[0], yb - RF)])
    fil = tri.difference(Point(*fc).buffer(RF, 64))
    return _ease(band.union(kn).union(fil).buffer(0))

def rail_departure(half):
    """"""
    top = rail_band(half)

    def line(i, h):
        ((xa, ya), (xb, yb)) = (top[i], top[i + 1])
        l = math.hypot(xb - xa, yb - ya)
        (ux, uy) = ((xb - xa) / l, (yb - ya) / l)
        (nx, ny) = (-uy, ux)
        if ny > 0:
            (nx, ny) = (-nx, -ny)
        return ((xa + nx * h, ya + ny * h), (ux, uy), math.degrees(math.atan2(abs(yb - ya), abs(xb - xa))), l)
    L_ = [line(i, RAIL_H if i == 0 else RAIL_HK) for i in range(len(top) - 1)]
    steep = max(range(len(L_)), key=lambda i: (round(L_[i][2], 3), L_[i][3]))
    st = L_[steep] if abs(L_[-1][2] - L_[steep][2]) <= 0.5 else _tapered(L_[steep], L_[-1])
    return _line_isect(L_[0][0], L_[0][1], st[0], st[1])[0]

def _front_rail_poly(rear_poly):
    from shapely.geometry import Point, box as sbox
    from shapely import affinity
    band = _crisp_band('front', XH + 0.05, facet_from=2 * XH - rail_departure('rear'))
    below = rear_poly.intersection(sbox(XH - 200, 0, XH + 100, Y0))
    mir = affinity.rotate(below, 180.0, origin=(XH, Y0))
    cut = Point(XH, Y0).buffer(KN_RR + 1.0, 64).union(mir.buffer(1.0))
    return _ease(band.difference(cut).buffer(0))
RAIL_TAB_X = {'rear': ('kick', 301.0, 490.0), 'front': (629.0, 832.0, 'kick')}
KICK_TAB_SHIFT = 6.5
(RAIL_TAB_L, RAIL_TAB_LK) = (14.0, 20.0)
RAIL_TAB_FOOT = (12.0, 5.5)
RAIL_EASE = 3.0
TAB_SLOT_END = (3.4, 8.0, 6.2)

def _straight_runs(pts, tol_deg=0.01):
    """"""
    runs = [[pts[0], pts[1]]]
    for p in pts[2:]:
        (a, b) = (runs[-1][0], runs[-1][-1])
        d0 = math.atan2(b[1] - a[1], b[0] - a[0])
        d1 = math.atan2(p[1] - b[1], p[0] - b[0])
        if abs(math.degrees(d1 - d0)) < tol_deg:
            runs[-1].append(p)
        else:
            runs.append([b, p])
    return [(r[0], r[-1]) for r in runs]

def rail_tabs(half):
    """"""
    top = _straight_runs(rail_band(half))
    out = []
    for xc in RAIL_TAB_X[half]:
        L_ = RAIL_TAB_LK if xc == 'kick' else RAIL_TAB_L
        if xc == 'kick':
            (a, b) = top[-1]
            xc = 0.5 * (a[0] + b[0]) + (-1.0 if half == 'rear' else 1.0) * KICK_TAB_SHIFT
        for (a, b) in top:
            if min(a[0], b[0]) + L_ / 2 + 1.0 <= xc <= max(a[0], b[0]) - L_ / 2 - 1.0:
                (ux, uy) = (b[0] - a[0], b[1] - a[1])
                l = math.hypot(ux, uy)
                (ux, uy) = (ux / l, uy / l)
                (nx, ny) = (-uy, ux)
                if ny < 0:
                    (nx, ny) = (-nx, -ny)
                yc = a[1] + (xc - a[0]) * uy / ux
                p0 = (xc - ux * L_ / 2, yc - uy * L_ / 2)
                p1 = (xc + ux * L_ / 2, yc + uy * L_ / 2)
                h = TD + 0.3
                out.append([p0, p1, (p1[0] + nx * h, p1[1] + ny * h), (p0[0] + nx * h, p0[1] + ny * h)])
                break
        else:
            raise AssertionError('rail tab at x %s does not fit on the %s rail: straight runs x %s' % (xc, half, [(round(a[0], 1), round(b[0], 1)) for (a, b) in top]))
    return out

def foot_height(d):
    """"""
    (a, b) = RAIL_TAB_FOOT
    return b * (1.0 - math.sqrt(max(0.0, 1.0 - ((a - d) / a) ** 2))) if d < a else 0.0

def slot_half_width(d):
    """"""
    (c1, c2, R) = TAB_SLOT_END
    q = max(c1 - d, d - c2, 0.0)
    return max(math.sqrt(R * R - q * q) if q < R else 0.0, 0.5 * (ZR1 - ZR0) + 0.2 if d <= 0.5 else 0.0)

def rail_with_tabs(half):
    """"""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    (tabs, feet) = ([], [])
    (a, b) = RAIL_TAB_FOOT
    for (p0, p1, p2, p3) in rail_tabs(half):
        n = np.array(p3) - np.array(p0)
        n = n / np.linalg.norm(n)
        u = np.array(p1) - np.array(p0)
        u = u / np.linalg.norm(u)
        tabs.append(Polygon([tuple(np.array(p0) - n), tuple(np.array(p1) - n), p2, p3]))
        arc = [(d, foot_height(d)) for d in a * (1.0 - np.sin(np.linspace(0.0, math.pi / 2, 33)))[::-1]]
        for (q, s_) in ((np.array(p1), 1.0), (np.array(p0), -1.0)):
            feet.append(Polygon([tuple(q + u * s_ * x + n * y) for (x, y) in [(-1.0, -1.0), (-1.0, b)] + arc + [(a, -1.0)]]).buffer(0))
    for d in np.linspace(0.5, RAIL_TAB_FOOT[0], 60):
        if foot_height(d) > 0.03:
            assert slot_half_width(d) >= 0.5 * (ZR1 - ZR0) + 0.4, "a tab's foot would touch the deck's slot %.1f mm past the tab" % d
    from shapely.geometry import Point
    k = RAIL_TAB_X[half].index('kick')
    base = Polygon(rail_outline(half))
    pg = ease_inside(unary_union([base] + [t_ for (i, t_) in enumerate(tabs) if i != k] + [q for (i, q) in enumerate(feet) if i // 2 != k]), RAIL_EASE)
    (p0, p1, _, _) = rail_tabs(half)[k]
    u_ = (np.array(p1) - np.array(p0)) / np.linalg.norm(np.array(p1) - np.array(p0))
    pg = unary_union([pg, tabs[k]]).difference(unary_union([Point(*np.array(p0) - u_ * 1.5).buffer(1.5, 32), Point(*np.array(p1) + u_ * 1.5).buffer(1.5, 32)]))
    assert pg.geom_type == 'Polygon' and (not pg.interiors), 'rail + tabs is not one outline'
    return [tuple(p) for p in list(pg.exterior.coords)[:-1]]
RAIL_POLYS = {}

def rail_outline(half):
    if not RAIL_POLYS:
        rp = _rear_rail_poly()
        RAIL_POLYS['rear'] = rp
        RAIL_POLYS['front'] = _front_rail_poly(rp)
    poly = RAIL_POLYS[half]
    return [tuple(p) for p in list(poly.exterior.coords)[:-1]]

def make_deck():
    for half in ('rear', 'front'):
        (s, dsh) = deck_sheet(half)
        K = DES['KICK'][half]
        dp = add('deck_' + half[0], 'Deck sheet, %s (%g mm 5052-H32, laser + 4 bends: 2 × %.0f° per curve, %.0f mm apart, inside R %g): lies on the rails; their tabs place it, the deck clips hold it down' % (half, TD, K['b'], K['seg'], dsh.r), half, 'deck_' + half[0], s, mat='al5052', color=COL['deck'], file='deck_%s' % half, proc='LASER+BEND', bend=dict(kind='kick', n=4, ang=K['b'], seg=K['seg']))
        dp.sheet = dsh

def rail(half, side):
    return plate_by('rail_%s%s' % (half[0], side))

def both(half):
    return [(sd, sg, rail(half, sd)) for (sd, sg) in (('l', -1.0), ('r', 1.0))]

def make_rails():
    """"""
    from shapely.geometry import Polygon
    for half in ('rear', 'front'):
        g = Polygon(rail_with_tabs(half))
        for side in ('l', 'r'):
            two = half == 'front'
            nm = 'Rail, %s %s (10 mm 6061-T6, cut flat)' % (half, 'left' if side == 'l' else 'right') if two else 'Rail, %s (10 mm 6061-T6, cut flat; left and right are the same part)' % half
            Plate('rail_%s%s' % (half[0], side), nm + ": follows the deck, ends %.0f mm before its tip, the end's bottom corner cut %.0f × %.0f" % (RAIL_END_GAP, RAIL_END_CH, RAIL_END_CH), half, g, (0, 0, ZR0 if side == 'r' else -ZR1), EX_, EY_, ZR1 - ZR0, color=COL['alu_dark'], file='rail_%s%s' % (half, ('_left' if side == 'l' else '_right') if two else ''), bom='rail_%s%s' % (half, '_' + side if two else ''))
BRK = dict(leg=18.0, w=18.0, t=3.0, inside=10.5, slot=(5.3, 7.0), at=10.0, drop=4.5, rub=(10.0, 5.3, 3.0), x={'rear': (162.0, 248.0, 530.0), 'front': (650.0, 800.0, 934.0)}, drop_at={('front', 934.0): 2.0}, pocket=(('rear', 162.0),), pocket_d=13.0)

def bracket_bolt(half, x):
    """"""
    ((xa, ya), (xb, yb)) = [(q, y_under(half, q)) for q in (x - 8.0, x + 8.0)]
    tx = unit([xb - xa, yb - ya])
    nx = np.array([-tx[1], tx[0]])
    nx = -nx if nx[1] < 0 else nx
    o = np.array([x, y_under(half, x) - 0.3]) - nx * BRK['drop_at'].get((half, x), BRK['drop'])
    return (o, tx, nx, o - nx * BRK['at'])

def y_top(half, x):
    return y_under(half, x) + TD + 0.3
DECK_HOLES = []

def make_clips():
    """"""
    C = BRK
    DECK_HOLES.clear()
    k = 0
    (w2, at_, t_, lg) = (C['w'] / 2, C['at'], C['t'], C['leg'])
    (ro, ri, rt) = C['rub']
    for (half, xs) in C['x'].items():
        for x in xs:
            yu = y_under(half, x) - 0.3
            ((xa, ya), (xb, yb)) = [(q, y_under(half, q)) for q in (x - 8.0, x + 8.0)]
            tx = unit([xb - xa, yb - ya])
            nx = np.array([-tx[1], tx[0]])
            if nx[1] < 0:
                nx = -nx
            for (side, sg, rl) in both(half):
                k += 1
                nm = 'clip_%d' % k
                T3 = np.array([tx[0], tx[1], 0.0])
                N3 = np.array([nx[0], nx[1], 0.0])
                Z3 = EZ_ * sg
                dr = C['drop_at'].get((half, x), C['drop'])
                o = np.array([*bracket_bolt(half, x)[0], sg * ZR1])
                P_ = lambda a, b, c: o + T3 * a + N3 * b + Z3 * c
                fr = mloc([[T3[i], N3[i], EZ_[i], o[i]] for i in range(3)])
                bx = lambda a0, a1, b0, b1, c0, c1: box(a0, a1, b0, b1, *sorted((sg * c0, sg * c1)))
                b = bx(-w2, w2, -lg, 0.0, 0.0, t_).fuse(bx(-w2, w2, -t_, 0.0, 0.0, lg))
                for (a0, a1) in ((-w2, -C['inside'] / 2), (C['inside'] / 2, w2)):
                    tri = cq.Workplane('YZ').polyline([(-t_ + 0.01, sg * t_), (-t_ + 0.01, sg * lg), (-lg, sg * t_)]).close().extrude(a1 - a0).val().translate(V(a0, 0, 0))
                    b = b.fuse(tri)
                ((sw, sl), h2) = (C['slot'], (C['slot'][1] - C['slot'][0]) / 2)
                for (q0, q1, ax) in (((0.0, -at_ - h2), (0.0, -at_ + h2), 'leg'), ((at_ - h2, 0.0), (at_ + h2, 0.0), 'arm')):
                    for f in (0.0, 0.5, 1.0):
                        (u0, u1) = (q0[0] + f * (q1[0] - q0[0]), q0[1] + f * (q1[1] - q0[1]))
                        b = b.cut(cyl(sw / 2, (0.0, u1, sg * -1.0), (0.0, u1, sg * (t_ + 1.0))) if ax == 'leg' else cyl(sw / 2, (0.0, 1.0, sg * u0), (0.0, -t_ - 1.0, sg * u0)))
                    b = b.cut(box(-sw / 2, sw / 2, -at_ - h2, -at_ + h2, *sorted((sg * -1.0, sg * (t_ + 1.0)))) if ax == 'leg' else box(-sw / 2, sw / 2, -t_ - 1.0, 1.0, *sorted((sg * (at_ - h2), sg * (at_ + h2)))))
                b = b.clean().moved(fr)
                (ps, pd) = (P_(0, -at_, 0), P_(0, 0, at_))
                add(nm, 'Deck bracket: corner bracket for 20 mm profiles, 18 × 18 × 18, slots 5.3 (e.g. 80/20 14060; die-cast aluminium)', half, 'deckbracket', b, mat='al6061', mass=0.007, color=COL['alu'], proc='BUY', allow=[rl.id])
                sc = fastener('bhcs', 5, 20, loc=at(*ps + Z3 * t_, tuple(Z3)), body=half, into=[nm, rl.id], holes={nm: 'clr', rl.id: 'clr'})
                HOLES[-1]['nut'] = True
                rl.hole3(ps, CLR[5], 'clr5')
                (pw, ax_) = (np.array([ps[0], ps[1], sg * ZR0]), -Z3)
                w5 = fastener('washer', 5, loc=at(*pw, tuple(ax_)), body=half, bom='washerM5', into=[sc.id, nm, rl.id])
                fastener('nyloc', 5, loc=at(*pw + ax_ * L.DIN125[5][2], tuple(ax_)), body=half, bom='nylocM5', into=[sc.id, w5.id])
                q = pd + N3 * (dr + TD + 0.3)
                DECK_HOLES.append((half, tuple(map(float, q)), (float(nx[0]), float(nx[1])), 5))
                sc = fastener('fhcs', 5, 25, loc=at(*q, tuple(N3)), body=half, into=['deck_' + half[0], nm], holes={'deck_' + half[0]: 'csk', nm: 'slot'})
                HOLES[-1]['nut'] = True
                under = pd - N3 * t_
                rw = sleeve('clipr_%d' % k, 'Rubber washer M5 (%.1f × %.0f × %.0f, EPDM or neoprene)' % (ri, ro, rt), half, under, -N3, rt, ro, ri, 'rubberM5s', allow=[nm, sc.id], mass=0.0004, color=COL['rubber'], mat='rubber')
                w_ = fastener('washer', 5, loc=at(*under - N3 * rt, tuple(-N3)), body=half, bom='washerM5', into=[rw.id, sc.id])
                fastener('nyloc', 5, loc=at(*under - N3 * (rt + L.DIN125[5][2]), tuple(-N3)), body=half, bom='nylocM5', into=[sc.id, w_.id])
(ZE0, ZE1) = (61.5, 67.5)
DRV_SP = 2.0
(ZH0, ZH1) = (68.0, 76.0)
KN_RL = 22.0
LK = dict(r_P=28.5, th_P=219.0, lam=49.0, r_D=33.0, rel=49.0, tail=38.5, band=61.0, foot=11.0, boss=10.0, arm=8.0, hub=19.0)
DET = dict(r=16.8, ang0=20.0)
PIN_CUT = 16.3
PIV_CUT = 18.3
PIV_BOLT = 12.5
LOCK_HEAD = 10.0
LOCK_SLOT = 5.25

def _lock_geom():
    (rP, thP) = (LK['r_P'], LK['th_P'])
    P = np.array([XH + rP * math.cos(thP * D2R), Y0 + rP * math.sin(thP * D2R)])
    v = np.array([math.sin(thP * D2R), -math.cos(thP * D2R)])
    A = P + v * LK['lam']
    Hh = np.array([XH, Y0])
    Dd = Hh + (A - Hh) / np.linalg.norm(A - Hh) * LK['r_D']
    return (P, A, Dd, v)
(LOCK_P, LOCK_A, LOCK_D, LOCK_V) = _lock_geom()
LOCK_RATIO = float(np.linalg.norm(LOCK_A - LOCK_D) / LK['r_D'])
LOCK_TWIST = LK['rel'] * LOCK_RATIO

def _rot2(p, c, ang):
    a = ang * D2R
    d = np.asarray(p) - np.asarray(c)
    return np.asarray(c) + np.array([d[0] * math.cos(a) - d[1] * math.sin(a), d[0] * math.sin(a) + d[1] * math.cos(a)])
R_IN = 2.0
R_LEAF = 6.0
LEAF_TOP = YDU - 1.3

def leaf_poly(outer=False):
    """"""
    from shapely.geometry import Point, Polygon, LineString
    from shapely.ops import unary_union
    (P, A) = (LOCK_P, LOCK_A)
    kn = Point(XH, Y0).buffer(KN_RL, 64)
    band = Polygon(round_poly([(XH + 6.0, 100.7), (XH + 76.0, 100.7), (XH + 76.0, LEAF_TOP), (XH + 6.0, LEAF_TOP)], 8.0))
    neck = Polygon([(XH, Y0 + 8.0), (XH + 12.0, 100.7), (XH + 12.0, LEAF_TOP - 10.0), (XH + 5.0, LEAF_TOP - 18.0), (XH + 2.0, 121.0)])
    tail = Point(*P).buffer(LK['foot'], 48).union(LineString([(XH, Y0), tuple(P)]).buffer(LK['foot']))
    if outer:
        g = unary_union([kn, band]).convex_hull.intersection(Point(XH, Y0).buffer(LK['band'], 96))
        return g.difference(Polygon([(XH - 60, 0), (XH + 90, 0), (XH + 90, 88.0), (XH - 60, 88.0)])).buffer(-2.0).buffer(2.0, 16)
    lf = unary_union([kn, band, neck, tail])
    lf = lf.intersection(Point(XH, Y0).buffer(LK['tail'], 64).union(Polygon([(XH + 2, 0), (XH + 200, 0), (XH + 200, 300), (XH + 2, 300)])))
    lf = lf.intersection(Point(XH, Y0).buffer(LK['band'], 96))
    a0 = math.degrees(math.atan2(P[1] - A[1], P[0] - A[0]))
    notch = arc_slot(A, math.hypot(P[0] - A[0], P[1] - A[1]), a0, a0 - (int(LK['rel']) + 5), LOCK_SLOT)
    lf = unary_union([ease_inside(lf, R_IN), ease_inside(lf, R_LEAF).intersection(Point(XH + KN_RL, 100.7).buffer(3.0 * R_LEAF))])
    return lf.difference(notch).buffer(0)
LEAF_BOLTS = ((XH + 19.5, 135.0), (XH + 30.5, 114.5), (XH + 39.5, 130.0), (XH + 48.0, 112.8))
LEAF_HOLE = 8.4
PIN_L = 215.0

def rail_shim(lq):
    """"""
    from shapely.geometry import Polygon
    rail_outline('front')
    g = lq.intersection(RAIL_POLYS['front'].buffer(-0.5))
    g = g if g.geom_type == 'Polygon' else max(g.geoms, key=lambda q: q.area)
    return g.buffer(-2.0).buffer(2.0, 16)

def make_hinge():
    (lp, lq) = (leaf_poly(), leaf_poly(True))
    sh = rail_shim(lq)
    for (side, sg) in (('r', 1.0), ('l', -1.0)):
        (rf, rr) = (rail('front', side), rail('rear', side))
        lf = Plate('leaf_' + side, "Front hinge leaf (10 mm 6061-T6, cut flat; left and right the same): on the front rail's inner face; a curved notch holds the lock screw's head", 'front', lp, (0, 0, ZLV0 if sg > 0 else -ZLV1), EX_, EY_, ZLV1 - ZLV0, file='hinge_leaf', bom='leaf', allow=['pin', rf.id, rr.id])
        lo = Plate('leafo_' + side, "Front hinge leaf, outer (8 mm 6061-T6, cut flat; left and right the same): on the front rail's outer face, the rear rail turns between it and the inner leaf", 'front', lq, (0, 0, ZLW0 if sg > 0 else -ZLW1), EX_, EY_, ZLW1 - ZLW0, file='hinge_leaf_outer', bom='leafo', allow=['pin', rr.id])
        ls = Plate('lshim_' + side, 'Hinge shim (1 mm 5052-H32, cut flat; 2 the same): between the front rail and its outer leaf, so the rear rail turns freely between the leaves', 'front', sh, (0, 0, ZR1 if sg > 0 else -ZLW0), EX_, EY_, HINGE_SHIM, mat='al5052', file='hinge_shim', bom='lshim', allow=[lo.id, rf.id])
        lf.hole(XH, Y0, PIN_CUT, 'lug')
        rr.hole(XH, Y0, PIN_CUT, 'lug')
        lo.hole(XH, Y0, PIN_CUT, 'lug')
        for (bx, by) in LEAF_BOLTS:
            for q in (rf, lo, ls):
                q.hole(bx, by, LEAF_HOLE, 'clr8')
            if (bx, by) in LEAF_BOLTS[1::2]:
                (u_, v_) = lf.uv((bx, by, sg * ZLV0))
                lf.csks.append((u_, v_, 8, lf.w((bx, by, sg * ZLV0)) > lf.t / 2, 16.0))
                lf.hole(u_, v_, CLR[8], 'csk8')
                sc_ = fastener('fhcs', 8, 40, loc=at(bx, by, sg * ZLV0, (0, 0, -sg)), body='front', into=[lf.id, rf.id, ls.id, lo.id], holes={lf.id: 'csk', rf.id: 'clr', lo.id: 'clr'})
                HOLES[-1].update(k_e=1.25, sk='leafc', nut=True)
            else:
                lf.hole(bx, by, LEAF_HOLE, 'clr8')
                sc_ = fastener('bhcs', 8, 40, loc=at(bx, by, sg * ZLV0, (0, 0, -sg)), body='front', into=[lf.id, rf.id, ls.id, lo.id], holes={lf.id: 'clr', rf.id: 'clr', lo.id: 'clr'})
                HOLES[-1].update(k_e=1.25, sk='leaf', nut=True)
            w_ = fastener('washer', 8, loc=at(bx, by, sg * ZLW1, (0, 0, sg)), body='front', bom='washerM8', into=[lo.id, sc_.id])
            fastener('hnut', 8, loc=at(bx, by, sg * (ZLW1 + L.DIN125[8][2]), (0, 0, sg)), body='front', bom='hnutM8', into=[lo.id, sc_.id, w_.id])
    sleeve('pin', 'Hinge pin Ø16 h6 × %.0f, hardened and ground, M8 × 20 threads in both ends (cut to length, e.g. Motedis or Misumi)' % PIN_L, 'rear', (XH, Y0, -PIN_L / 2), EZ_, PIN_L, 16.0, 0.0, 'pin16', allow=['rail_rl', 'rail_rr', 'leaf_l', 'leaf_r', 'leafo_l', 'leafo_r', 'grip'], tap=(8, 20.0, 2))
    pin_hole('pin', 16.0, (XH, Y0, ZLW1), (0, 0, -1), 2 * ZLW1, {'leafo_r': 'lug', 'rail_rr': 'lug', 'leaf_r': 'lug', 'leaf_l': 'lug', 'rail_rl': 'lug', 'leafo_l': 'lug'})
    HOLES[-1]['k_e_of'] = {'leafo_l': 0.72, 'leafo_r': 0.72}
    for sg in (1.0, -1.0):
        w = fastener('washer', 10, loc=at(XH, Y0, sg * PIN_L / 2, (0, 0, sg)), body='rear', bom='washerM10', into=['pin'])
        fastener('bhcs', 8, 16, loc=at(XH, Y0, sg * (PIN_L / 2 + L.DIN125[10][2]), (0, 0, sg)), body='rear', bom='screws', into=['pin', w.id])
GRIP = dict(D=33.0, bore=16.4, keys=3, key_w=4.6, key_r=12.4, slot_w=5.0, slot_r=12.7, hub=20.5, R2=25.1, R2_deg=(245.0, 490.0))

def make_lock():
    """"""
    from shapely.geometry import Point, LineString, Polygon
    from shapely.ops import unary_union
    (P, A, Dd, v) = (LOCK_P, LOCK_A, LOCK_D, LOCK_V)
    (hx, hy) = (XH, Y0)
    Hh = np.array([XH, Y0])
    G = GRIP
    u = (A - Hh) / np.linalg.norm(A - Hh)
    n_ = np.array([-u[1], u[0]])
    a_u = math.degrees(math.atan2(u[1], u[0]))
    key_deg = [a_u + 180.0 + 360.0 / G['keys'] * k for k in range(G['keys'])]
    ge = ZE0 - 0.3
    g = cyl(G['D'] / 2, (hx, hy, -ge), (hx, hy, ge))
    for dg in key_deg:
        for (z0, z1) in ((-ZE1 + 0.3, -ZE0 + 2.0), (ZE0 - 2.0, ZE1 - 0.3)):
            g = g.fuse(box(G['bore'] / 2 - 1.0, G['key_r'], -G['key_w'] / 2, G['key_w'] / 2, z0, z1).rotate(V(0, 0, 0), V(0, 0, 1), dg).translate(V(hx, hy, 0)))
    g = g.cut(cyl(G['bore'] / 2, (hx, hy, -80), (hx, hy, 80))).clean()
    add('grip', 'Grip (3D-printed PA12, one piece, Ø%.0f × %.0f, 3 keys at each end): turns on the hinge pin; TWIST it %.0f° to unlock the hinge. Carries no riding load' % (G['D'], 2 * ge, LOCK_TWIST), 'grip', 'grip', g, mat='pa12', mass=0.1, color=COL['grip'], file='grip', proc='PRINT', allow=['pin', 'endp_l', 'endp_r'])
    slot_path = [tuple(_rot2(_rot2(Dd, Hh, LOCK_RATIO * a_), A, a_)) for a_ in np.linspace(-3.0, LK['rel'] + 3.0, 60)]
    dp = A + DET['r'] * np.array([math.cos(math.radians(DET['ang0'])), math.sin(math.radians(DET['ang0']))])
    det_h = (dp, _rot2(dp, A, LK['rel']))
    hw = LOCK_SLOT
    sp = unary_union([Point(*A).buffer(LK['hub'], 48), LineString([tuple(A), tuple(P)]).buffer(LK['arm'], 32), Point(*P).buffer(LK['boss'], 48), LineString(slot_path).buffer(11.15, 32), LineString([tuple(A), tuple(Dd)]).buffer(9.0)])
    pin_path = LineString([tuple(_rot2(Hh, A, a_)) for a_ in np.linspace(-3.0, LK['rel'] + 3.0, 60)]).buffer(9.0, 32)
    sp = ease_inside(sp.difference(pin_path).buffer(0), R_IN).difference(LineString(slot_path).buffer(hw, 32).buffer(0.5, 16).buffer(-0.5, 16))
    if sp.geom_type != 'Polygon':
        sp = max(sp.geoms, key=lambda q: q.area)
    wall = min((LineString(sp.exterior.coords).distance(LineString(r.coords)) for r in sp.interiors))
    assert wall >= 3.0, 'the strut has only %.2f mm of metal beside its slot' % wall
    ep_ = unary_union([Point(hx, hy).buffer(G['hub'], 96), Point(*Dd).buffer(9.5, 64), Polygon([tuple(Hh + n_ * 9.5), tuple(Dd + n_ * 9.5), tuple(Dd - n_ * 9.5), tuple(Hh - n_ * 9.5)])])
    sec = Polygon([tuple(Hh)] + arc(hx, hy, G['R2'], *G['R2_deg'], n=90))
    ep_ = ease_inside(unary_union([ep_, sec]).buffer(0), R_IN).buffer(-1.5, 16).buffer(1.5, 16)
    bore = unary_union([Point(hx, hy).buffer(16.5 / 2, 96)] + [LineString([tuple(Hh), tuple(Hh + G['slot_r'] * np.array([math.cos(math.radians(d_)), math.sin(math.radians(d_))]))]).buffer(G['slot_w'] / 2, cap_style=2) for d_ in key_deg])
    bore = bore.buffer(-0.8, 16).buffer(0.8, 16)
    for (side, sg) in (('l', -1.0), ('r', 1.0)):
        rr = rail('rear', side)
        ep = Plate('endp_' + side, "Grip end plate (6 mm 6061-T6, cut flat, one M6 nut pressed in by the shop; left and right the same): its bore's 3 slots take the grip's keys; the head of its M6 screw turns the lock strut", 'grip', ep_.difference(bore), (0, 0, ZE0 if sg > 0 else -ZE1), EX_, EY_, ZE1 - ZE0, file='grip_end_plate', bom='endplate', allow=['grip', 'pin'])
        zo = sg * ZE1
        zi = sg * ZE0
        ep.hole(Dd[0], Dd[1], 2 * pem_hole_r('CLS-M6-2'), 'pem6')
        add('pemg_' + side, "Self-clinching nut PEM CLS-M6-2 (pressed in by the shop): the grip end plate's drive screw", 'grip', 'pem6', pem_nut('CLS-M6-2', (Dd[0], Dd[1], zi), (0, 0, -sg)), mat='steel', mass=0.003, color=COL['steel'], proc='BUY', allow=[ep.id, 'grip'])
        ds = sleeve('drv_s_' + side, "Steel spacer Ø10 / Ø6.2 × 2 under the drive screw's head: its tip ends flush with the end plate, nothing sticks out towards the hand", 'grip', (Dd[0], Dd[1], zo), (0, 0, sg), DRV_SP, 10.0, 6.2, 'sleeve10x2', allow=[ep.id, 'strut_' + side])
        sc6 = fastener('shcs', 6, 12, loc=at(Dd[0], Dd[1], zo + sg * DRV_SP, (0, 0, sg)), body='grip', into=[ep.id, ds.id, 'strut_' + side, 'pemg_' + side], holes={ep.id: 'pem'})
        st = Plate('strut_' + side, 'Hinge-lock strut (8 mm 6061-T6, cut flat; left and right the same): turns on a Ø16 sleeve; the head of its M6 screw props the leaf; the load line passes through its pivot', 'hook' + side, sp, (0, 0, ZH0 if sg > 0 else -ZH1), EX_, EY_, ZH1 - ZH0, color=COL['red'], file='hinge_lock_strut', bom='strut')
        st.hole(A[0], A[1], PIV_CUT, 'pin')
        st.hole(P[0], P[1], CLR[6])
        w1 = fastener('washer', 6, loc=at(P[0], P[1], sg * ZH1, (0, 0, sg)), body='hook' + side, bom='washerM6', into=[st.id])
        sc = fastener('shcs', 6, 16, loc=at(P[0], P[1], sg * (ZH1 + 1.6), (0, 0, sg)), body='hook' + side, into=[st.id, 'leaf_' + side, w1.id], holes={st.id: 'clr'})
        HOLES[-1].update(nut=True, sk='tip')
        fastener('fnut', 6, loc=at(P[0], P[1], sg * ZH0, (0, 0, -sg)), body='hook' + side, bom='fnutM6', into=[st.id, sc.id])
        rr.hole(A[0], A[1], PIV_BOLT, 'clr12')
        p = lambda z: (A[0], A[1], sg * z)
        wo = sleeve('piv_wo_' + side, 'Hardened washer M12 (ISO 7089, 13 × 24 × 2.5, 300 HV)', 'rear', p(ZR1), (0, 0, sg), 2.5, 24.0, 13.0, 'washerM12h')
        bt = fastener('hbolt', 12, 45, loc=at(*p(ZR1 + 2.5), (0, 0, sg)), body='rear', into=[rr.id, wo.id, st.id], holes={rr.id: 'clr'})
        HOLES[-1].update(nut=True, pivot=st.id, sk='strut')
        for k in range(2):
            sleeve('piv_w_%s%d' % (side, k), 'Hardened washer M12 (ISO 7089, 13 × 24 × 2.5, 300 HV)', 'rear', p(88.0 - 2.5 * k), (0, 0, -sg), 2.5, 24.0, 13.0, 'washerM12h', allow=[bt.id])
        sl = sleeve('piv_s_' + side, 'Needle bearing inner ring IR 12 × 18 × 16 (hardened and ground): the strut turns on it', 'rear', p(83.0), (0, 0, -sg), 16.0, 18.0, 12.02, 'ir12x18x16', allow=[bt.id, st.id])
        for (k, (z0, t_)) in enumerate(((83.0, 2.0), (81.0, 2.0), (79.0, 0.5), (78.5, 0.5), (78.0, 2.0), (67.9, 0.5), (67.4, 0.3))):
            if k == 4:
                sleeve('piv_c_%s%d' % (side, k), 'O-ring 18 × 2.5, NBR 70, squeezed to %.1f mm (about 100 N): its friction holds the strut locked or open (V9, instead of a plunger)' % t_, 'rear', p(z0), (0, 0, -sg), t_, 23.6, 18.1, 'oring18', allow=[sl.id], mat='rubber', color=COL['rubber'])
            else:
                sleeve('piv_c_%s%d' % (side, k), 'Shim washer DIN 988 18 × 25 × %.1f' % t_, 'rear', p(z0), (0, 0, -sg), t_, 25.0, 18.1, 'shim988_18x%.1f' % t_, allow=[sl.id])
        fastener('hnut', 12, loc=at(*p(67.0), (0, 0, -sg)), body='rear', bom='hnutM12', into=[bt.id, sl.id])
        pin_hole('piv_' + side, 18.0, p(83.0), (0, 0, -sg), 16.0, {st.id: 'pin'})
        HOLES[-1].update(k_e=1.0, lig_min=5.0)
