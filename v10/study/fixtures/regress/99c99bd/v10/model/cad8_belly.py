""""""
from cad8_base import *
import cad8_rear as REAR
import cad8_mid as MID
from shapely.geometry import Polygon, Point, LineString, box as sbox
from shapely.ops import unary_union
PAN_Z_MOTOR = (-56.0, REAR.MFZ + 89.0 + 3.0 + (PAN_T - 2.0))
PW = ZR0 - 1.0
TAB_X0 = 274.0
TAB_Z = ((-PW, -59.0), (68.0, PW))
SLIT = 1.5
XT1 = 486.5
EDGE = dict(x0=299.0, y=71.0, slot=3.0)
SEAL_X = (REAR.BULK_X0 + 0.3, XT1)
PAN_FLANGE_TOP = DES['MOT'][1] + 6.0
BG_Z = (REAR.ZD1, REAR.ZD1 + 2.0)
BG_FLOOR_Z1 = -32.0
BG_XF = 279.0
BG_SCREWS = []
DRV_FRONT_BOTTOM = REAR.motor_posts()[1][1] - 11.0

def _pan_section():
    P = PAN_PTS
    top = []
    for (i, (x, y)) in enumerate(P):
        if i in (0, len(P) - 1):
            ((xa, ya), (xb, yb)) = (P[0], P[1]) if i == 0 else (P[-2], P[-1])
            l = math.hypot(xb - xa, yb - ya)
            (nx, ny) = (-(yb - ya) / l, (xb - xa) / l)
            if ny < 0:
                (nx, ny) = (-nx, -ny)
            top.append((x + nx * PAN_T, y + ny * PAN_T))
        else:
            ((xa, ya), (xb, yb)) = (P[i - 1], P[i + 1])

            def off(p, q):
                l = math.hypot(q[0] - p[0], q[1] - p[1])
                (nx, ny) = (-(q[1] - p[1]) / l, (q[0] - p[0]) / l)
                if ny < 0:
                    (nx, ny) = (-nx, -ny)
                return ((p[0] + nx * PAN_T, p[1] + ny * PAN_T), ((q[0] - p[0]) / l, (q[1] - p[1]) / l))
            ((p1, u1), (p2, u2)) = (off(P[i - 1], P[i]), off(P[i], P[i + 1]))
            det = u1[0] * -u2[1] - u1[1] * -u2[0]
            t = ((p2[0] - p1[0]) * -u2[1] - (p2[1] - p1[1]) * -u2[0]) / det
            top.append((p1[0] + t * u1[0], p1[1] + t * u1[1]))
    return list(P) + top[::-1]

def seal_shape():
    """"""
    (x0, x1, z1) = (SEAL_X[0], SEAL_X[1], PW)
    w = SEAL['w']
    y0 = YKB + PAN_T
    return box(x0, x1, y0, y0 + SEAL['gap'], -z1, z1).cut(box(x0 + w, x1 - w, y0 - 1.0, y0 + SEAL['gap'] + 1.0, -z1 + w, z1 - w))

def make_pan():
    from shapely.geometry import box as sb
    x0 = PAN_PTS[0][0]
    xb = PAN_PTS[3][0]
    x1 = PAN_PTS[-1][0]
    (zl, zr) = PAN_Z_MOTOR
    ((ta0, ta1), (tb0, tb1)) = TAB_Z
    ramp = sb(x0, max(zl, ta1 + SLIT), xb + 0.01, min(zr, 500.0))
    floor = unary_union([sb(xb, -PW, XT1, PW), sb(XT1 - 0.01, -54.5, x1, 50.5)])
    tabs = unary_union([sb(TAB_X0, ta0, xb + 8.0, ta1), sb(TAB_X0, tb0, xb + 8.0, tb1)])
    ramp = ramp.difference(sb(TAB_X0 - SLIT, tb0 - SLIT, xb - 0.5, 500.0))
    rnd = lambda g: g.buffer(-3.0, join_style=2).buffer(3.0, 16).buffer(0)
    cut = lambda g: L.extrude_xz([tuple(p) for p in list(g.exterior.coords)[:-1]], 0.0, 200.0)
    body = L.extrude_xy(_pan_section(), -93.0, 93.0).intersect(cut(unary_union([ramp, sb(xb - 0.5, max(zl, ta1 + SLIT), xb + 0.5, tb0 - SLIT)])))
    (e0, sl) = (EDGE['x0'], EDGE['slot'])
    flat = unary_union([rnd(unary_union([floor, tabs]))] + [sb(e0, min(s * 78.0, s * PW), XT1, max(s * 78.0, s * PW)) for s in (-1, 1)])
    body = body.fuse(L.extrude_xz([tuple(p) for p in list(flat.exterior.coords)[:-1]], YKB, YKB + PAN_T))
    rp = MID.RAIL_POLYS['rear']

    def rail_bottom(x):
        c = rp.intersection(LineString([(x, 0.0), (x, 400.0)]))
        return c.bounds[1] if not c.is_empty else 999.0

    def top_at(x):
        return max(PAN_FLANGE_TOP, min(rail_bottom(x) - 1.0, 125.0))
    ((xw0, yw0), (xw1, yw1)) = (PAN_PTS[0], PAN_PTS[1])
    xf1 = min(PAN_PTS[2][0], TAB_X0 - 1.5)
    xs = sorted(set(list(np.arange(xw0 + 0.5, xf1 - 0.5, 0.5)) + [xf1 - 0.5, xw1 + 0.5, xw1 + 0.501]))
    body = body.fuse(L.extrude_xy([(x, yw0 + 1.5 if x < xw1 + 0.5 else pan_top(x) - 0.01) for x in xs] + [(x, top_at(x)) for x in xs[::-1]], zr - PAN_T, zr))
    for (x, z) in HATCH['rear'] + HATCH['front']:
        body = body.cut(cyl(3.5, (x, YKB - 1.0, z), (x, YKB + PAN_T + 1.0, z)))
    body = body.clean()
    assert len(body.Solids()) == 1 and body.Volume() > 100000.0, 'the pan falls apart (%d pieces)' % len(body.Solids())
    add('pan', 'Belly pan = battery hatch (3 mm 5052-H32, laser + 4 bends): one sheet under the motor and the battery box, flat under the box; four thumb screws hold it: no tools', 'rear', 'bellypan', body, mat='al5052', color=COL['sheet'], file='belly_pan', proc='LASER+BEND', bend=dict(kind='pan', n=4), allow=['foam_b1', 'foam_b2', 'bguard', 'seal_pan'])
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
        yt = min(db + 19.5 if db is not None else 999.0, y_under('rear', x) - 1.5)
        lo.append((x, yb))
        hi.append((x, yt))
    side = Polygon(lo + hi[::-1]).buffer(0).difference(Point(0.0, Y0).buffer(44.0, 48))
    side = side.difference(unary_union([q.buffer(1.0) for q in REAR.pads()] + [Point(*q).buffer(7.0, 32) for q in REAR.motor_posts()]))
    side = side.buffer(-3.0, join_style=2).buffer(3.0, 16).buffer(0)
    if side.geom_type != 'Polygon':
        side = max(side.geoms, key=lambda g: g.area)
    g = L.extrude_xy([tuple(p) for p in list(side.exterior.coords)[:-1]], *BG_Z)
    ((xa, ya), (xb, yb)) = ((BG_X[0], guard_floor(BG_X[0])), (BG_X[1], guard_floor(BG_X[1])))
    l = math.hypot(xb - xa, yb - ya)
    (nx, ny) = (-(yb - ya) / l, (xb - xa) / l)
    g = g.fuse(L.extrude_xy([(xa, ya), (xb, yb), (xb + nx * BG_T, yb + ny * BG_T), (xa + nx * BG_T, ya + ny * BG_T)], BG_Z[1] - 0.01, BG_FLOOR_Z1))
    dp = plate_by('drv')
    BG_SCREWS.clear()
    for x in (72.0, 112.0, 155.0):
        BG_SCREWS.append((x, drv_bottom(x) + 9.8))
    BG_SCREWS.extend([(REAR.motor_posts()[2][0], 108.0), (266.0, DRV_FRONT_BOTTOM + 9.5)])
    for (x, y) in BG_SCREWS:
        g = g.cut(cyl(4.0, (x, y, BG_Z[0] - 1), (x, y, BG_Z[1] + 1)))
        dp.hole(x, y, TAP[6], 'tap6')
    add('bguard', "Belt guard (2 mm 5052-H32, laser + 1 bend): side panel on the left plate + a floor under the belt's lower run; 5 × M6 button heads with washers in Ø8 holes, into threads in the left plate", 'rear', 'beltguard', g.clean(), mat='al5052', color=COL['sheet'], file='belt_guard', proc='LASER+BEND', bend=dict(kind='L', n=1), allow=['drv', 'pan'])
    for (x, y) in BG_SCREWS:
        w = fastener('washer', 6, loc=at(x, y, BG_Z[1], (0, 0, 1)), body='rear', bom='washerM6', into=['bguard'])
        fastener('bhcs', 6, 12, loc=at(x, y, BG_Z[1] + L.DIN125[6][2], (0, 0, 1)), body='rear', into=['bguard', 'drv', w.id], holes={'bguard': 'clr', 'drv': 'tap'})
        HOLES[-1]['hd'] = {'bguard': 8.0}

def make_belly():
    make_pan()
    make_belt_guard()
