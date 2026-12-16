""""""
from cad8_base import *
import cad8_rear as REAR
import cad8_mid as MID
from shapely.geometry import Polygon, Point, LineString, box as sbox
from shapely.ops import unary_union
PAN_Z_MOTOR = (-56.0, REAR.MFZ + 89.0 + 3.0 + (PAN_T - 2.0))
PW = ZR0 - 1.0
TAB_X0 = 274.0
TAB_Z = ((-PW, -59.0), (69.5, PW))
SLIT = 3.0
PAN_BEND = dict(relief=4.5, gap=0.4, wall_hi=15.0, wall_z=-13.0, relief_x=308.0, inner_r=1.0, ear=1.0)
XT1 = 486.5
EDGE = dict(x0=299.0, y=71.0, slot=3.0)
SEAL_X = (REAR.BULK_X0 + 0.3, XT1)
PAN_FLANGE_TOP = DES['MOT'][1] + 6.0
BG_Z = (REAR.ZD1, REAR.ZD1 + 2.0)
BG_FLOOR_Z1 = -32.0
BG_XF = 279.0
BG_SCREWS = []
DRV_FRONT_BOTTOM = REAR.motor_posts()[1][1] - 11.0

def _inside_r(g, r):
    """"""
    return g.buffer(r, 16, join_style=2).buffer(-r, 16).buffer(0) if r > 0 else g

def _largest(g):
    return g if g.geom_type == 'Polygon' else max(g.geoms, key=lambda q: q.area)

def pan_sheet():
    """"""
    import sheet8 as SM
    from shapely.geometry import box as sb
    B = PAN_BEND
    ((xA, yA), (xB, yB), (xC, yC), (xD, yD), (xE, yE)) = PAN_PTS
    (zl, zr) = PAN_Z_MOTOR
    ((ta0, ta1), (tb0, tb1)) = TAB_Z
    t = PAN_T
    sh = SM.Sheet(t, 'al5052', name='belly_pan')
    r = sh.r
    fl = sh.base((0.0, YKB, 0.0), (1, 0, 0), (0, 0, -1), 'box floor')
    ramp = fl.bend_at((xD, 0.0), (-1, 0), RAMP['deg'], False, name='ramp')
    mf = ramp.bend_at(ramp.local((xC, yC, 0.0)), (0, 1), RAMP['deg'], True, name='floor under the motor')
    wall = mf.bend_at(mf.local((xB, yB, 0.0)), (0, 1), PAN_WALL_DEG, True, name='wall behind the motor')
    side = mf.bend_at((-zr, 0.0), (-1, 0), 90.0, True, name='wall beside the motor')
    x_ft = xD + SM.setback(RAMP['deg'], r)
    (x_mf0, x_mf1) = (mf.o[0] - wall.via.q[1], mf.o[0])
    z_t = zr - (r + t)
    (x_side0, x_side1) = (x_mf0 + B['relief'], TAB_X0 - 2.0)
    z_rel = z_t - B['relief']
    rnd = lambda g: g.buffer(-3.0, join_style=2).buffer(3.0, 16).buffer(0)
    g = unary_union([sb(TAB_X0, -PW, XT1, PW), sb(XT1 - 0.01, -54.5, xE, 53.5)])
    sl = B['relief_x'] - SLIT / 2
    cut = unary_union([sb(TAB_X0 - 1.0, zl, x_ft, tb0 - SLIT)] + [sb(TAB_X0 - 1.0, a, sl, a + SLIT).union(Point(sl, a + SLIT / 2).buffer(SLIT / 2, 16)) for a in (ta1, tb0 - SLIT)])
    g = g.difference(cut)
    keep = g.intersection(sb(x_ft - 0.01, zl - 0.01, x_ft + 4.0, tb0 - SLIT + 0.01))
    g = unary_union([rnd(g), keep] + [sb(299.0, min(s_ * 78.0, s_ * PW), XT1, max(s_ * 78.0, s_ * PW)).intersection(g) for s_ in (-1, 1)]).buffer(0)
    g = _inside_r(g, B['inner_r'])
    fl.outline(Polygon([(x, -z) for (x, z) in g.exterior.coords], [[(x, -z) for (x, z) in ri.coords] for ri in g.interiors]).buffer(0))
    ramp.outline(sb(-(tb0 - SLIT), 0.0, -zl, mf.via.q[1]))
    H = lambda x: x_mf1 - x
    m = Polygon([(-(tb0 - SLIT), H(x_mf1)), (-zl, H(x_mf1)), (-zl, H(x_mf0)), (-z_rel, H(x_mf0)), (-z_rel, H(x_side0)), (-z_t, H(x_side0)), (-z_t, H(x_side1)), (-(tb0 - SLIT), H(x_side1))])
    mf.outline(_inside_r(m, B['inner_r']))
    (lo, hi) = (math.hypot(xA - xB, yA - yB) - wall.vs_offset(0), B['wall_hi'] - wall.vs_offset(0))
    zw = B['wall_z']
    z_ear = zr - t - B['gap']
    w = Polygon([(-zl, 0.0), (-zl, lo), (-zw, lo), (-zw, hi), (-z_ear, hi), (-z_ear, B['ear']), (-z_rel, B['ear']), (-z_rel, 0.0)])
    wall.outline(_inside_r(w, B['inner_r']))
    rp = MID.RAIL_POLYS['rear']

    def rail_bottom(x):
        c = rp.intersection(LineString([(x, 0.0), (x, 400.0)]))
        return c.bounds[1] if not c.is_empty else 999.0

    def top_at(x):
        return max(PAN_FLANGE_TOP, min(rail_bottom(x) - 1.0, 125.0))
    y0 = side.o[1]
    x_back = xB - (y0 - yB) / math.tan(math.radians(PAN_WALL_DEG))
    xs = sorted(set(list(np.arange(x_back, x_side1, 0.5)) + [x_side1]))
    side.outline(_inside_r(Polygon([(H(x_side1), 0.0), (H(x_side0), 0.0), (H(x_side0), B['ear']), (H(x_back), B['ear'])] + [(H(x), top_at(x) - y0) for x in xs]).buffer(0), B['inner_r']))
    return sh

def seal_shape():
    """"""
    (x0, x1, z1) = (SEAL_X[0], SEAL_X[1], PW)
    w = SEAL['w']
    y0 = YKB + PAN_T
    return box(x0, x1, y0, y0 + SEAL['gap'], -z1, z1).cut(box(x0 + w, x1 - w, y0 - 1.0, y0 + SEAL['gap'] + 1.0, -z1 + w, z1 - w))

def make_pan():
    sh = pan_sheet()
    body = sh.solid()
    for (x, z) in HATCH['rear'] + HATCH['front']:
        body = body.cut(cyl(3.5, (x, YKB - 1.0, z), (x, YKB + PAN_T + 1.0, z)))
    body = body.clean()
    assert len(body.Solids()) == 1 and body.Volume() > 100000.0, 'the pan falls apart (%d pieces)' % len(body.Solids())
    p = add('pan', 'Belly pan = battery hatch (3 mm 5052-H32, laser + 4 bends, inside R 3): one sheet under the motor and the battery box, flat under the box; four thumb screws hold it: no tools', 'rear', 'bellypan', body, mat='al5052', color=COL['sheet'], file='belly_pan', proc='LASER+BEND', bend=dict(kind='pan', n=4), allow=['foam_b1', 'foam_b2', 'bguard', 'seal_pan'])
    p.sheet = sh
    add('seal_pan', 'Seal: EPDM P-profile 9 × 5.5, self-adhesive, one closed strip on the pan, its hollow side outwards (drawn squeezed to %.1f)' % SEAL['gap'], 'rear', 'sealP', seal_shape(), mat='rubber', mass=0.012, color=COL['rubber'], proc='BUY', flex=True, allow=['pan', 'bulk_r', 'bayf', 'side_l', 'side_r'])
    add('foam_m', "Foam strip 2 mm between the pan and the motor plate's lower edge", 'rear', 'foam', box(MOT[0] - 28.0, MOT[0] + 6.0, PAN_Y + PAN_T, PAN_Y + PAN_T + 1.0, REAR.ZMP0, REAR.ZMP1), mass=0.001, color=COL['foam'], proc='BUY', allow=['pan', 'mplate'])

def make_belt_guard():
    drv = REAR.DRV_POLY[0]

    def drv_bottom(x):
        c = drv.intersection(sbox(x - 0.01, -1000, x + 0.01, 1000))
        return None if c.is_empty else c.bounds[1]
    (x0, x1) = (BG_X[0], BG_XF)
    (lo, hi) = ([], [])
    for x in np.arange(x0, x1 + 0.01, 1.0):
        yb = guard_floor(x) if x <= BG_X[1] else pan_top(x) + 0.5
        db = drv_bottom(x) if x < 215.0 else DRV_FRONT_BOTTOM
        yt = min(db + 22.0 if db is not None else 999.0, y_under('rear', x) - 1.5)
        lo.append((x, yb))
        hi.append((x, yt))
    side = Polygon(lo + hi[::-1]).buffer(0).difference(Point(0.0, Y0).buffer(44.0, 48))
    side = side.difference(unary_union([q.buffer(1.0) for q in REAR.pads()] + [Point(*q).buffer(7.0, 32) for q in REAR.motor_posts()]))
    side = side.buffer(-3.0, join_style=2).buffer(3.0, 16).buffer(0)
    if side.geom_type != 'Polygon':
        side = max(side.geoms, key=lambda g: g.area)
    import sheet8 as SM
    ((xa, ya), (xb, yb)) = ((BG_X[0], guard_floor(BG_X[0])), (BG_X[1], guard_floor(BG_X[1])))
    l = math.hypot(xb - xa, yb - ya)
    (dx, dy) = ((xb - xa) / l, (yb - ya) / l)
    sh = SM.Sheet(BG_T, 'al5052', name='belt_guard')
    pnl = sh.base((0.0, 0.0, BG_Z[0]), (1, 0, 0), (0, 1, 0), 'side panel')
    fl = pnl.bend_at((xa, ya), (dy, -dx), 90.0, True, name='floor under the belt')
    sb_ = SM.setback(90.0, sh.r + sh.t)
    tl = lambda x: guard_floor(x) + sb_ / dx
    below = Polygon([(xa - 60.0, tl(xa - 60.0)), (xb, tl(xb)), (xb, -50.0), (xa - 60.0, -50.0)])
    b_ = fl.via
    (q_, u_, v_) = (b_.q, b_.u, b_.v)
    A_ = lambda x: float((np.array([x, guard_floor(x)]) - q_) @ u_)
    uv = lambda a0, a1, w0, w1: Polygon([tuple(q_ + a * u_ + w * v_) for (a, w) in ((a0, w0), (a1, w0), (a1, w1), (a0, w1))])
    (pa, pb) = (A_(xa), A_(xb))
    rw = 2.5
    wc = 0.5 * b_.ba - (sh.t + sh.r + 0.5) - 0.3
    notch = uv(pb - rw, pb, wc, 60.0).union(Point(*q_ + (pb - rw / 2) * u_ + wc * v_).buffer(rw / 2, 16))
    trim = uv(pa, pa + 30.0, -15.0, 15.0)
    pg = _inside_r(_largest(side.difference(below).difference(notch).difference(trim)), 1.0)
    pnl.outline(pg)
    pe = pg.intersection(uv(pb, pa + 5.0, -0.02, 0.0))
    a_e = max((float((np.array(c) - q_) @ u_) for g_ in getattr(pe, 'geoms', [pe]) for c in g_.exterior.coords))
    xf = xa + (pa - min(a_e, pa)) * dx
    yf = guard_floor(xf)
    fl.outline(Polygon([fl.local(P) for P in ((xf, yf, BG_Z[0] + sb_), (xb, yb, BG_Z[0] + sb_), (xb, yb, BG_FLOOR_Z1), (xf, yf, BG_FLOOR_Z1))]))
    g = sh.solid()
    dp = plate_by('drv')
    BG_SCREWS.clear()
    for x in (85.0, 112.0, 155.0):
        BG_SCREWS.append((x, drv_bottom(x) + 12.5))
    BG_SCREWS.extend([(REAR.motor_posts()[2][0], 108.0), (266.0, DRV_FRONT_BOTTOM + 9.5)])
    for (x, y) in BG_SCREWS:
        g = g.cut(cyl(4.0, (x, y, BG_Z[0] - 1), (x, y, BG_Z[1] + 1)))
        dp.hole(x, y, TAP[6], 'tap6')
    p = add('bguard', "Belt guard (2 mm 5052-H32, laser + 1 bend, inside R 2): side panel on the left plate + a floor under the belt's lower run; 5 × M6 button heads with washers in Ø8 holes, into threads in the left plate", 'rear', 'beltguard', g.clean(), mat='al5052', color=COL['sheet'], file='belt_guard', proc='LASER+BEND', bend=dict(kind='L', n=1), allow=['drv', 'pan'])
    p.sheet = sh
    for (x, y) in BG_SCREWS:
        w = fastener('washer', 6, loc=at(x, y, BG_Z[1], (0, 0, 1)), body='rear', bom='washerM6', into=['bguard'])
        fastener('bhcs', 6, 12, loc=at(x, y, BG_Z[1] + L.DIN125[6][2], (0, 0, 1)), body='rear', into=['bguard', 'drv', w.id], holes={'bguard': 'clr', 'drv': 'tap'})
        HOLES[-1]['hd'] = {'bguard': 8.0}

def make_belly():
    make_pan()
    make_belt_guard()
