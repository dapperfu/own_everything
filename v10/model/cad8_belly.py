"""cad8_belly.py — V8 underside: one bent belly pan (it is the battery hatch: no tools) and the belt guard.

Belly pan (V9 final: 3 mm 5052-H32, flat under the box): a steep wall up behind the motor, flat under the motor, a steep 15 mm ramp up in front of it (4 Dec: the box 10 mm shallower), then flat under the battery box to 1.5 mm past its front panel; a wall on the right
beside the motor; two flat tabs behind the bulkhead's corners, cut free of the ramp; (V9 final: no turned-down long edges; until 3 Dec they were 8 mm down: there was no room for them upwards, and a flat 3 mm sheet keeps the seal better squeezed). It goes straight up and
down. Four thumb screws hold it: two through the tabs into the hatch lugs on the bulkhead's back, two into the front panel's flange. A closed strip of EPDM P-profile on it seals the box: the bulkhead, side plates and front panel
all end at the same height (Y_HK) and press into it.
Belt guard (2 mm 5052-H32, 1 bend): a side panel on the left plate's inner face over the belt, and a floor 3 mm under the belt's lower run."""
from cad8_base import *
import cad8_rear as REAR
import cad8_mid as MID
from shapely.geometry import Polygon, Point, LineString, box as sbox
from shapely.ops import unary_union

PAN_Z_MOTOR = (-56.0, REAR.MFZ + 89.0 + 3.0 + (PAN_T - 2.0))       # under the motor: from the belt guard's side panel to past the motor's right end (the right wall's inner face stays 3 mm off the motor)
PW = ZR0 - 1.0                                     # half its width under the box: folded, the front rails pass 1 mm beside it
TAB_X0 = 274.0                                     # the two tabs behind the bulkhead's corners start there (under the hatch lugs); the right wall beside the motor ends 2 mm before
TAB_Z = ((-PW, -59.0), (69.5, PW))                 # ... z (the left one starts 1 mm beside the belt guard). (4 Dec, PCBWay rules: the right one 1.5 mm narrower: a 3 mm relief beside the ramp, as on the left)
SLIT = 3.0                                         # the relief between a tab and the ramp: at least T wide (PCBWay)
# (4 Dec, PCBWay's sheet-metal rules, sheet8.py) the pan as ONE flat sheet bent with a 3 mm inside radius. Until 4 Dec the wall behind the motor and the wall beside it were one piece of
# metal in their corner: no flat sheet folds into that. Now the corner has a relief (RELIEF mm into the floor past both bends' tangent lines) and the two walls are separate flanges that
# stop GAP short of each other; the wall behind the motor is 15 mm tall right of z WALL_Z (PCBWay: a flange at least 4 T over half its bend; under the belt guard's floor and the motor plate
# it stays 8.3 mm, as before), and the ramp's reliefs (3 mm wide, square ends with R 1 corners) reach relief_past beyond the floor's tangent line: through the whole bend zone, and they
# end under the bulkhead's lower edge, so the seal's bulb is pressed onto metal all round each one's end. (Review of 4 Dec: PCBWay's blog asks T + R past the bend's centre line, 2.4 mm
# further: that puts their ends under the seal's tail, a way under the squeezed bulb into the box. The ramp cannot go back (the motor's gland and leads are behind it) and the seal cannot go
# forward (the bulkhead presses it, the battery is 3.3 mm in front of the bulkhead), so they stop here and PCBWay is asked to confirm them: study/dfm8.CONFIRM)
PAN_BEND = dict(relief=4.5, gap=0.4, wall_hi=15.0, wall_z=-13.0, relief_past=1.2, inner_r=1.0, ear=1.0)          # ear: the walls' ears beyond their bends start this far up (no sharp corner at the bend's end)
XT1 = 486.5                                        # full width up to here (the lock struts swing in front of it); then only as wide as the front panel
EDGE = dict(x0=299.0, y=71.0, slot=3.0)            # the long edges are turned down from x0 to XT1, to this height (8 mm in all: the shop's guideline; folded, the front deck brackets' nuts pass 1.9 mm below)
SEAL_X = (REAR.BULK_X0 + 0.3, XT1)                 # the seal from its rear to its front edge (301.3: its hollow rear part lies under the bulkhead's wall. 4 Dec: 2 mm further forward, so the pan's steep ramp ends behind it)
PAN_FLANGE_TOP = DES['MOT'][1] + 6.0
BG_Z = (REAR.ZD1, REAR.ZD1 + 2.0)                  # belt guard's side panel
BG_FLOOR_Z1 = -32.0
BG_XF = 279.0
BG_SCREWS = []
DRV_FRONT_BOTTOM = REAR.motor_posts()[1][1] - 11.0      # the left plate's lower edge in front of the motor post's arm


def _inside_r(g, r):
    """round the polygon's inside corners (a laser cuts no sharp inside corner)"""
    return g.buffer(r, 16, join_style=2).buffer(-r, 16).buffer(0) if r > 0 else g


def _largest(g):
    return g if g.geom_type == 'Polygon' else max(g.geoms, key=lambda q: q.area)


def pan_sheet():
    """the pan as one sheet (sheet8): the box's floor (face 0 = its underside, (s, h) = (x, -z)) -> the ramp (down 70) -> the floor under the motor (up 70) -> the wall behind
    the motor (up 75) and the wall beside it (up 90). Outlines drawn from the same places as until 4 Dec: the underside profile PAN_PTS is where the faces' planes meet"""
    import sheet8 as SM
    from shapely.geometry import box as sb
    B = PAN_BEND; (xA, yA), (xB, yB), (xC, yC), (xD, yD), (xE, yE) = PAN_PTS; zl, zr = PAN_Z_MOTOR; (ta0, ta1), (tb0, tb1) = TAB_Z; t = PAN_T
    sh = SM.Sheet(t, 'al5052', name='belly_pan'); r = sh.r
    fl = sh.base((0.0, YKB, 0.0), (1, 0, 0), (0, 0, -1), 'box floor')
    ramp = fl.bend_at((xD, 0.0), (-1, 0), RAMP['deg'], False, name='ramp')
    mf = ramp.bend_at(ramp.local((xC, yC, 0.0)), (0, 1), RAMP['deg'], True, name='floor under the motor')
    wall = mf.bend_at(mf.local((xB, yB, 0.0)), (0, 1), PAN_WALL_DEG, True, name='wall behind the motor')
    side = mf.bend_at((-zr, 0.0), (-1, 0), 90.0, True, name='wall beside the motor')
    x_ft = xD + SM.setback(RAMP['deg'], r)                                      # the box floor's flat starts here (the ramp's top tangent: the underside is its inside)
    x_mf0, x_mf1 = mf.o[0] - wall.via.q[1], mf.o[0]                            # the floor under the motor: from the wall's tangent to the ramp's foot tangent
    z_t = zr - (r + t)                                                         # the side wall's tangent on the floor
    x_side0, x_side1 = x_mf0 + B['relief'], TAB_X0 - 2.0                        # the side wall's bend: from past the corner relief to 2 mm before the right tab
    z_rel = z_t - B['relief']                                                  # the corner relief's edge in the floor
    # box floor (+ the tabs behind the bulkhead's corners): the ramp and its two reliefs cut out of one outline
    rnd = lambda g: g.buffer(-3.0, join_style=2).buffer(3.0, 16).buffer(0)
    g = unary_union([sb(TAB_X0, -PW, XT1, PW), sb(XT1 - 0.01, -54.5, xE, 53.5)])          # (the front part as wide as the front panel: its right leg 3 mm further out since 4 Dec)
    x_rel = x_ft + B['relief_past']                                             # the reliefs' square ends (their corners R 1 below)
    cut = unary_union([sb(TAB_X0 - 1.0, zl, x_ft, tb0 - SLIT)] + [sb(TAB_X0 - 1.0, a, x_rel, a + SLIT) for a in (ta1, tb0 - SLIT)])
    g = g.difference(cut)
    keep = g.intersection(sb(x_ft - 0.01, zl - 0.01, x_ft + 4.0, tb0 - SLIT + 0.01))           # the bend's attachment: its two corners stay square
    g = unary_union([rnd(g), keep] + [sb(299.0, min(s_ * 78.0, s_ * PW), XT1, max(s_ * 78.0, s_ * PW)).intersection(g) for s_ in (-1, 1)]).buffer(0)
    g = _inside_r(g, B['inner_r'])                                             # (its inside corners R1: a laser leaves no sharp one)
    fl.outline(Polygon([(x, -z) for x, z in g.exterior.coords], [[(x, -z) for x, z in ri.coords] for ri in g.interiors]).buffer(0))
    # the ramp, between its two tangent lines
    ramp.outline(sb(-(tb0 - SLIT), 0.0, -zl, mf.via.q[1]))
    # the floor under the motor ((s, h) = (-z, x_mf1 - x)): to the side wall's tangent where the wall is, to the tab's relief in front of it; the corner relief at the back right
    H = lambda x: x_mf1 - x
    m = Polygon([(-(tb0 - SLIT), H(x_mf1)), (-zl, H(x_mf1)), (-zl, H(x_mf0)), (-z_rel, H(x_mf0)), (-z_rel, H(x_side0)), (-z_t, H(x_side0)), (-z_t, H(x_side1)), (-(tb0 - SLIT), H(x_side1))])
    mf.outline(_inside_r(m, B['inner_r']))
    # the wall behind the motor ((s, h) = (-z, up its slope from the bend's end tangent)): 8.3 mm (as until 4 Dec) left of WALL_Z, 15 mm right of it, an ear to GAP before the side wall
    lo, hi = math.hypot(xA - xB, yA - yB) - wall.vs_offset(0), B['wall_hi'] - wall.vs_offset(0); zw = B['wall_z']; z_ear = zr - t - B['gap']
    w = Polygon([(-zl, 0.0), (-zl, lo), (-zw, lo), (-zw, hi), (-z_ear, hi), (-z_ear, B['ear']), (-z_rel, B['ear']), (-z_rel, 0.0)])
    wall.outline(_inside_r(w, B['inner_r']))
    # the wall beside the motor ((s, h) = (x_mf1 - x, y - its tangent)): its top follows the rail's bottom edge; behind its bend an ear back to the wall behind the motor
    rp = MID.RAIL_POLYS['rear']
    def rail_bottom(x):
        c = rp.intersection(LineString([(x, 0.0), (x, 400.0)])); return c.bounds[1] if not c.is_empty else 999.0
    def top_at(x): return max(PAN_FLANGE_TOP, min(rail_bottom(x) - 1.0, 125.0))
    y0 = side.o[1]; x_back = xB - (y0 - yB) / math.tan(math.radians(PAN_WALL_DEG))          # the ear's back edge: the wall behind the motor's outer face, at the ear's lowest point
    xs = sorted(set(list(np.arange(x_back, x_side1, 0.5)) + [x_side1]))
    side.outline(_inside_r(Polygon([(H(x_side1), 0.0), (H(x_side0), 0.0), (H(x_side0), B['ear']), (H(x_back), B['ear'])] + [(H(x), top_at(x) - y0) for x in xs]).buffer(0), B['inner_r']))
    return sh


def seal_shape():
    """the seal on the pan: a closed strip of P-profile, 9 wide, drawn squeezed to SEAL['gap']: behind, it lies under the bulkhead's edge; in front, under the front panel's returns and its flange's rear edge;
    beside, under the side plates' edges"""
    x0, x1, z1 = SEAL_X[0], SEAL_X[1], PW; w = SEAL['w']; y0 = YKB + PAN_T
    return box(x0, x1, y0, y0 + SEAL['gap'], -z1, z1).cut(box(x0 + w, x1 - w, y0 - 1.0, y0 + SEAL['gap'] + 1.0, -z1 + w, z1 - w))


def make_pan():
    # (4 Dec) one flat sheet, bent: sheet8 folds it with a 3 mm inside radius (see pan_sheet); the holes as before
    sh = pan_sheet(); body = sh.solid()
    for (x, z) in HATCH['rear'] + HATCH['front']: body = body.cut(cyl(3.5, (x, YKB - 1.0, z), (x, YKB + PAN_T + 1.0, z)))          # 7 mm for M5: four screws into three bent parts; the rubber washers (12 to 16) seal round them
    body = body.clean(); assert len(body.Solids()) == 1 and body.Volume() > 1.0e5, 'the pan falls apart (%d pieces)' % len(body.Solids())
    p = add('pan', 'Belly pan = battery hatch (3 mm 5052-H32, laser + 4 bends, inside R 3): one sheet under the motor and the battery box, flat under the box; four thumb screws hold it: no tools', 'rear', 'bellypan',
            body, mat='al5052', color=COL['sheet'], file='belly_pan', proc='LASER+BEND', bend=dict(kind='pan', n=4), allow=['foam_b1', 'foam_b2', 'bguard', 'seal_pan'])          # 4 bends: the wall behind the motor, the ramp's two, the right wall (4 Dec: the long edges are not bent any more)
    p.sheet = sh
    add('seal_pan', 'Seal: EPDM P-profile 9 × 5.5, self-adhesive, one closed strip on the pan, its hollow side outwards (drawn squeezed to %.1f)' % SEAL['gap'], 'rear', 'sealP', seal_shape(), mat='rubber', mass=0.012, color=COL['rubber'], proc='BUY', flex=True,
        allow=['pan', 'bulk_r', 'bayf', 'side_l', 'side_r'])
    # (integration, 10 Dec; ORDER lane) cut from the 10 x 2 foam strip roll (order line foamstrip), not from the battery's foam sheets: in both kits
    add('foam_m', 'Foam strip 2 mm between the pan and the motor plate\'s lower edge (cut from the 10 × 2 foam strip roll)', 'rear', 'foamstrip', box(MOT[0] - 28.0, MOT[0] + 6.0, PAN_Y + PAN_T, PAN_Y + PAN_T + 1.0, REAR.ZMP0, REAR.ZMP1),
        mass=0.001, color=COL['foam'], proc='BUY', allow=['pan', 'mplate'])


def make_belt_guard():
    drv = REAR.DRV_POLY[0]
    def drv_bottom(x):
        c = drv.intersection(sbox(x - 0.01, -1000, x + 0.01, 1000)); return None if c.is_empty else c.bounds[1]
    x0, x1 = BG_X[0], BG_XF; lo, hi = [], []
    for x in np.arange(x0, x1 + 0.01, 1.0):
        yb = guard_floor(x) if x <= BG_X[1] else pan_top(x) + 0.5
        db = drv_bottom(x) if x < 215.0 else DRV_FRONT_BOTTOM; yt = min((db + 22.0) if db is not None else 999.0, y_under('rear', x) - 1.5)          # (over the motor post's arm it lies on the plate; 4 Dec: 2.5 taller, its holes 1.5 d from this edge)
        lo.append((x, yb)); hi.append((x, yt))
    side = Polygon(lo + hi[::-1]).buffer(0).difference(Point(0.0, Y0).buffer(44.0, 48))
    side = side.difference(unary_union([q.buffer(1.0) for q in REAR.pads()] + [Point(*q).buffer(7.0, 32) for q in REAR.motor_posts()]))          # round the cross plates and the motor's posts
    side = side.buffer(-3.0, join_style=2).buffer(3.0, 16).buffer(0)
    if side.geom_type != 'Polygon': side = max(side.geoms, key=lambda g: g.area)
    # (4 Dec, PCBWay's sheet-metal rules) one sheet bent with a 2 mm inside radius (sheet8): the side panel (face 0 = its face on the left plate) and the floor, bent 90 deg along the
    # floor's underside line. Where the floor ends in front, the panel goes on down to the pan: a relief slot there (2.5 wide, 4.5 past the bend line; until 4 Dec there was none)
    import sheet8 as SM
    (xa, ya), (xb, yb) = (BG_X[0], guard_floor(BG_X[0])), (BG_X[1], guard_floor(BG_X[1]))
    l = math.hypot(xb - xa, yb - ya); dx, dy = (xb - xa) / l, (yb - ya) / l
    sh = SM.Sheet(BG_T, 'al5052', name='belt_guard'); pnl = sh.base((0.0, 0.0, BG_Z[0]), (1, 0, 0), (0, 1, 0), 'side panel')
    fl = pnl.bend_at((xa, ya), (dy, -dx), 90.0, True, name='floor under the belt')
    sb_ = SM.setback(90.0, sh.r + sh.t); tl = lambda x: guard_floor(x) + sb_ / dx          # the panel's tangent line (its flat ends there, above the floor's underside line)
    below = Polygon([(xa - 60.0, tl(xa - 60.0)), (xb, tl(xb)), (xb, -50.0), (xa - 60.0, -50.0)])
    b_ = fl.via; q_, u_, v_ = b_.q, b_.u, b_.v; A_ = lambda x: float((np.array([x, guard_floor(x)]) - q_) @ u_)          # (u, v): along the bend line (to -x), and away from the panel
    uv = lambda a0, a1, w0, w1: Polygon([tuple(q_ + a * u_ + w * v_) for a, w in ((a0, w0), (a1, w0), (a1, w1), (a0, w1))])
    pa, pb = A_(xa), A_(xb); rw = 2.5; wc = 0.5 * b_.ba - (sh.t + sh.r + 0.5) - 0.3          # the relief's straight sides reach T + R + 0.5 past the bend's centre line (SendCutSend; PCBWay T + R)
    notch = uv(pb - rw, pb, wc, 60.0).union(Point(*(q_ + (pb - rw / 2) * u_ + wc * v_)).buffer(rw / 2, 16))          # beside the floor's front end, square to the bend line
    trim = uv(pa, pa + 30.0, -15.0, 15.0)                                                    # the panel's edge on the bend line starts where the floor starts
    pg = _inside_r(_largest(side.difference(below).difference(notch).difference(trim)), 1.0)
    pnl.outline(pg)
    pe = pg.intersection(uv(pb, pa + 5.0, -0.02, 0.0)); a_e = max(float((np.array(c) - q_) @ u_) for g_ in getattr(pe, 'geoms', [pe]) for c in g_.exterior.coords)
    xf = xa + (pa - min(a_e, pa)) * dx; yf = guard_floor(xf)                               # the floor starts where the panel's edge on the bend line starts (no step in the flat)
    fl.outline(Polygon([fl.local(P) for P in ((xf, yf, BG_Z[0] + sb_), (xb, yb, BG_Z[0] + sb_), (xb, yb, BG_FLOOR_Z1), (xf, yf, BG_FLOOR_Z1))]))
    g = sh.solid()
    dp = plate_by('drv'); BG_SCREWS.clear()
    for x in (85.0, 112.0, 155.0): BG_SCREWS.append((x, drv_bottom(x) + 12.5))          # (the first one 13 mm forward: 1.5 T = 15 from the window's edge)          # (4 Dec, PCBWay's tapping page: the left plate's threads 2 d = 12 mm from its edges; 9.8 and 9.5 until 4 Dec)
    BG_SCREWS.extend([(REAR.motor_posts()[2][0], 108.0), (266.0, DRV_FRONT_BOTTOM + 9.5)])
    for (x, y) in BG_SCREWS:          # (V9 final, 4 Dec: threads again where they are cheaper and tidier: 5 x M6 in the left plate, nothing on its outside face)
        g = g.cut(cyl(4.0, (x, y, BG_Z[0] - 1), (x, y, BG_Z[1] + 1))); dp.hole(x, y, TAP[6], 'tap6')
    p = add('bguard', 'Belt guard (2 mm 5052-H32, laser + 1 bend, inside R 2): side panel on the left plate + a floor under the belt\'s lower run; 5 × M6 button heads with washers in Ø8 holes, into threads in the left plate', 'rear', 'beltguard', g.clean(),
            mat='al5052', color=COL['sheet'], file='belt_guard', proc='LASER+BEND', bend=dict(kind='L', n=1), allow=['drv', 'pan'])
    p.sheet = sh
    for (x, y) in BG_SCREWS:          # 12 - 1.6 - 2.0 = 8.4 mm of thread (1.4 d); it ends 1.6 mm inside the plate
        w = fastener('washer', 6, loc=at(x, y, BG_Z[1], (0, 0, 1)), body='rear', bom='washerM6', into=['bguard'])
        fastener('bhcs', 6, 12, loc=at(x, y, BG_Z[1] + L.DIN125[6][2], (0, 0, 1)), body='rear', into=['bguard', 'drv', w.id], holes={'bguard': 'clr', 'drv': 'tap'}); HOLES[-1]['hd'] = {'bguard': 8.0}


def make_belly():
    make_pan(); make_belt_guard()
