"""cad8_rear.py — V8 rear end: the wheel between two flat plates, the cross member, the drive, the bay's rear bulkhead, the folded-board stand.

Left plate 'drv' (z -68..-58) lies on the left rail through 2 spacer plates; right plate 'rplt' (z 32.5..42.5) stands between the cross plates. Two long M12 bolts run through
left rail, spacers, drv, rplt and right rail; beside each bolt, upright cross plates fill drv-rplt (4 x 'xa') and rplt-right rail (4 x 'xb'), and the bolts squeeze
everything. The motor plate hangs on the left plate by 3 stock spacers: the belt's pull stays inside that plate. All flat-cut or bought."""
import os
from cad8_base import *
import cad8_mid as MID
from shapely.geometry import Point, Polygon, LineString, box as sbox
from shapely.ops import unary_union

ZD0, ZD1 = -68.0, -58.0            # left plate: its inner face clears the pulley screws' nuts (z -55)
ZRP0, ZRP1 = 32.5, 42.5            # right plate: 10 mm stock spacer from the bearing (z 22.5)
def htd_r(n): return n * 5.0 / (2 * math.pi)
R1, R2 = htd_r(PT['n_wheel']), htd_r(PT['n_motor'])
MX, MY = MOT
ZMP0, ZMP1 = MFZ - 8.0, MFZ         # motor plate (8 mm) against the motor's face: 35 mm stock spacers to the left plate
MOTOR_SCREW_L = 16.0                # (10 Dec, order review fasteners:F3) the motor's four DIN 912 M4 12.9: washers 1.0 + 0.8, plate 8, then 6.2 mm into the motor (was M4 x 12, no washer: 4.0)
MOTOR_HOLE_DEPTH = 9.0              # the motor's M4 holes as the CAD's motor has them (Trampa's page gives none): measure the, the screw needs 6.7 mm
assert abs((ZMP0 - ZD1) - 35.0) < 1e-6
BULK_X0 = BAY_X0                    # bay rear bulkhead: its rear face
AX_CSK = 20.0                       # (4 Dec, PCBWay: countersinks 3.5-20 mm across) the axles' countersinks 20 mm across at the face, for DIN 7991 M10 heads (20 across;
                                    # ISO 10642's are 22.4 and would need 22.7, more than PCBWay cuts)
T_BULK = 3.0                        # (4 until 1 Dec) in the side load the left rail moves 1.6 mm along the board against the right one and bends it: the stress comes from that movement, so a
                                    # thinner sheet has less. In every other case it has 3 times the strength it needs
# (4 Dec, PCBWay's sheet-metal rules: the bends have their real 3 mm radius now) the ears from y 112, their relief 104 to 112 (laid out for the bottom flange the bulkhead had until the
# review of 4 Dec: it went, the ears stayed); the screws 8 mm above the ear's lower end and 8.8 below its top
BK = dict(ear_x=274.0, y0=112.0, scr=((285.0, 120.0), (285.0, 140.0)), pem='CLS-M5-2', relief=(8.0, 10.0))     # (4 Dec, box 10 mm shallower: the ears from y 105, 8 mm below the lower screw (1.5 d), their relief 97 to 105, so 5 mm of the wall's corner stays under it; the screws in the rails did not move)     # ears on the rails: from ear_x to the wall, from y0 up; bend relief (tall, deep; its end is round: R3 stood at 1.48 for 1.5 in LC2, 1 Dec)
GROM_Y, GROM_Z, GROM_R = 114.3, -60.0, 10.25      # (4 Dec: 10 mm higher with the box, then 1.4 mm more, 2 T + R from the bottom flange's bend; the flange went in the review of 4 Dec, the hole stayed: the leads end there)      # the motor leads' hole: between the battery's left side and the VESC, outside the belt guard. Ø20 with a rubber edge trim: 16 free, so the
                                    # four leads (3 x 12 AWG + sensor: a bundle of 10.6) and the sensor's 14 x 6 plug pass
GLAND_DEG = -38.0                   # the motor's side gland turned into the lower front corner: the only direction in which its leads can bend with a radius of 6 mm (the bulkhead
                                    # is 5 mm in front of the motor, the deck 4 mm above it, the pan 2 mm below)
_gr = math.radians(GLAND_DEG)
GLAND_DIR = (math.cos(_gr), math.sin(_gr))
GLAND_TIP = (MX + 38.0 * GLAND_DIR[0], MY + 38.0 * GLAND_DIR[1], MFZ + 10.5)
DRV_POLY = []

# cross member: 2 stations along the rail band; each = one M12 bolt between two upright 8 mm plates
# stations = (x, y, angle of the rail band there): as far apart as the rail band, the belt (4 mm) and the folded steering head allow: 65 mm
XM = dict(st=((125.0, 180.0, -7.0), (191.0, 155.7, -24.0)), T=10.0, gap=22.0, h=34.0, hole=13.0, L=220.0, n_w=3, tab=6.0, tab_in=8.0, tab_n=0.0)          # tabs at the right plate are 8 wide, at the other ends 6: no cross plate goes in the wrong way round
# 30 Nov, after the first stress run: plates 10 instead of 8 thick, no window in the long ones (the bolt's force alone put 144 MPa in them), their tab in the middle (beside it there was a
# 2.3 mm strip of end face that took 544 MPa), 22 apart so that 4.3 mm of metal stay between the tabs' slots and the bolt's hole, and a third spacer plate inside the right rail: the 10 mm
# rail alone bent under the bolt (373 MPa at its hole). The rails need no slots. 1 Dec: a FOURTH spacer plate, so both sides have two: with one, the bolt bent it and the right rail together and
# the short cross plates pressed on one edge (1.22 for 1.5 in LC5); they are now 25.5 mm long instead of 35.5


# ---------------------------------------------------------------- the wheel, with the measured hub (5 Dec: the public kit's wheels are the same: Maytech MTMSKW08FBK = the personal kit's wheels, 'HW' inside)
def wheel8(core_hw, brg_c, R_=100.0, pcd_r=32.0):
    w = L.wheel_parts(R=R_, hub_W=2 * brg_c + 9.0)
    tyre = w['tyre']
    def half(sgn):
        prof = [(14.0, 0.2), (31.0, 0.2), (31.0, 3.0), (52.0, 3.0), (52.0, 9.0), (56.0, 9.0), (56.0, 18.5), (58.6, 18.5), (62.0, 22.0), (62.0, 24.0),
                (54.0, 24.0), (54.0, 20.5), (36.0, 20.5), (33.0, core_hw), (9.5, core_hw), (9.5, core_hw - 3.0), (14.0, core_hw - 3.0)]
        return L.revolve_z([(x, sgn * z) for x, z in prof])
    ra, rb = half(1), half(-1)
    for k in range(4):
        a = k * math.pi / 2 + math.pi / 4
        h = cyl(2.75, (pcd_r * math.cos(a), pcd_r * math.sin(a), -40), (pcd_r * math.cos(a), pcd_r * math.sin(a), 40))
        ra = ra.cut(h); rb = rb.cut(h)
    bore = cyl(15.0, (0, 0, -40), (0, 0, 40))
    ra = ra.cut(bore); rb = rb.cut(bore)
    b1 = L.bearing_62(10.0, 30.0, 9.0).translate(V(0, 0, brg_c)); b2 = L.bearing_62(10.0, 30.0, 9.0).translate(V(0, 0, -brg_c))
    return dict(tyre=tyre, rim=compound([ra, rb]), bearings=compound([b1, b2]))


def make_rear_wheel():
    hb = PT['hubR_W'] / 2                       # bearing outer faces +-22.5
    w = wheel8(PT['hubR_core_W'] / 2, hb - 4.5)
    for k, nm, col, m in (('tyre', 'Rear tyre 200 × 50', COL['tyre'], 0.45), ('rim', 'Rear rim (part of the Maytech MTMSKW08FBK back wheel: hub core 52, bearings 45 across)', COL['rim'], 0.30),
                          ('bearings', 'Rear bearings 6200-2RS × 2', COL['steel'], 0.04)):
        add('r' + k, nm, 'rwheel', 'wheel', w[k].translate(V(0, Y0, 0)), mass=m, color=col, proc='REUSE',
            allow={'tyre': ['rrim'], 'rim': ['rtyre', 'rbearings', 'wpulley', 'pbolt'], 'bearings': ['rrim', 'axr', 'axr_s_l', 'axr_s_r', 'axr_spacer']}[k])
    z_t0, z_t1 = -PT['wpul_z0'], -(PT['wpul_z0'] + PT['wpul_w'])
    teeth = L.extrude_xy(L.htd_outline(72, 72 * 5 / math.pi - 1.144), z_t1, z_t0)
    body = cyl(PT['wpul_flange_r'], (0, 0, -26.0), (0, 0, z_t0 + 0.0)).cut(cyl(54.0, (0, 0, -26.5), (0, 0, z_t0 - 1.5)))
    body = body.fuse(cyl(40.0, (0, 0, -26.0), (0, 0, z_t0)))
    fl = cyl(PT['wpul_flange_r'], (0, 0, z_t1), (0, 0, z_t1 - 1.5))
    pul = teeth.fuse(body).fuse(fl).cut(cyl(20.0, (0, 0, -60), (0, 0, 0)))
    for k in range(4):
        a = k * math.pi / 2 + math.pi / 4
        pul = pul.cut(cyl(2.75, (32 * math.cos(a), 32 * math.sin(a), -60), (32 * math.cos(a), 32 * math.sin(a), 0)))
    add('wpulley', 'Wheel pulley HTD 5M 72T, part of the Maytech back wheel: teeth 17 wide from 6.5 mm outside the tyre, flange r 60', 'rwheel', 'wpulley', pul.translate(V(0, Y0, 0)),
        mass=0.14, color=COL['alu'], proc='REUSE', allow=['belt', 'rrim', 'pbolt'])
    bl = []
    for k in range(4):
        a = k * math.pi / 2 + math.pi / 4
        x_, y_ = 32 * math.cos(a), Y0 + 32 * math.sin(a)
        bl.append(place(L.shcs(5, 45), at(x_, y_, PT['hubR_core_W'] / 2, (0, 0, 1))))
        bl.append(place(L.nyloc(5), at(x_, y_, z_t1 - 1.5, (0, 0, -1))))
    add('pbolt', 'Rim / pulley screws × 4 on Ø64 (on the Maytech back wheel as bought)', 'rwheel', 'pbolt', compound(bl), mass=0.03, color=COL['steel'], proc='REUSE', allow=['rrim', 'wpulley'])
    sleeve('axr_spacer', 'Hub spacer tube Ø14 × 27 (in the Maytech wheel, between the bearings)', 'rwheel', (0, Y0, -hb + 9.0), EZ_, 2 * hb - 18.0, 14.0, 10.1, 'hubspacer', allow=['axr', 'rbearings', 'rrim'])
    # axle (V9: no thread in the plate): countersunk bolt DIN 7991 M10 x 130, 10.9, from the right. Its head is flush with the right plate's outer face (folded, the front fork's left
    # leg is 1.5 mm from it); its straight cylindrical shank carries the bearings: a full Ø10 to at least 66 mm below the head's top face (the left bearing and its 1 mm washer end there;
    # 10 Dec, order review fasteners:F6: it said 95 mm, more than a standard DIN 7991 M10 x 130 has); washer and lock nut outside the drive plate
    FASTENERS.setdefault('fhcs_M10x130', L.din7991_axle(130)); lx_ = at(0, Y0, ZRP1, (0, 0, 1))
    add('axr', 'Rear axle: countersunk bolt DIN 7991 M10 × 130, 10.9, partly threaded (head Ø20: PCBWay countersinks at most 20 across; its smooth shank carries the bearings); washer and lock nut outside the left plate', 'rear', 'axbolt130',
        place(FASTENERS['fhcs_M10x130'], lx_), mat='steel', mass=0.095, color=COL['steel'], proc='BUY', proto='fhcs_M10x130', loc=lx_,
        allow=['drv', 'rplt', 'rbearings', 'axr_spacer', 'rrim', 'axr_shim', 'axr_s_l', 'axr_s_r'])
    # (9 Dec) what touches a bearing's inner ring is Ø15 at most (SKF's da max for a 6200; NSK 16): the right sleeve, and on the left a 1 mm washer before the long sleeve
    sleeve('axr_s_r', 'Spacer sleeve M10: Ø15 / Ø10 × 10 (steel, JLCMC ADQC: D 15, d 10, T 10.0)', 'rear', (0, Y0, hb), EZ_, ZRP0 - hb, 15.0, 10.2, 'sleeve15x10', allow=['axr', 'rbearings', 'rplt'])
    sleeve('axr_shim', 'Washer Ø15 / Ø10 × 1.0 (steel, JLCMC ADQC: D 15, d 10, T 1.0), on the left bearing', 'rear', (0, Y0, -hb), -EZ_, 1.0, 15.0, 10.2, 'washer15x1', allow=['axr', 'rbearings'])
    sleeve('axr_s_l', 'Spacer sleeve M10: Ø16 / Ø10.2 × 34.5', 'rear', (0, Y0, -hb - 1.0), -EZ_, 34.5, 16.0, 10.2, 'sleeve16x34.5', allow=['axr', 'drv', 'rbearings', 'wpulley'])
    w_ = fastener('washer', 10, loc=at(0, Y0, ZD0, (0, 0, -1)), body='rear', bom='washerM10', into=['drv', 'axr'])
    fastener('nyloc', 10, loc=at(0, Y0, ZD0 - L.DIN125[10][2], (0, 0, -1)), body='rear', bom='nylocM10', into=['drv', 'axr', w_.id])
    assert 130.0 - (ZRP1 - (ZD0 - L.DIN125[10][2] - L.DIN985[10][1])) >= 1.5, 'rear axle: too short past its nut'
    pin_hole('axr', 10.0, (0, Y0, ZRP1), (0, 0, -1), ZRP1 - ZD0, {'rplt': 'csk', 'drv': 'pin'}); HOLES[-1]['sk'] = 'axle_r'


# ---------------------------------------------------------------- frame: plates, cross member
def stn(i):
    """station i: its bolt's point, and the directions t (along the rail band) and n (square to it), in x-y"""
    x, y, a = XM['st'][i]; a = math.radians(a)
    return np.array([x, y]), np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])


def stn_box(i, t0, t1, n0, n1):
    c, t, n = stn(i); return Polygon([tuple(c + u * t + v * n) for u, v in ((t0, n0), (t1, n0), (t1, n1), (t0, n1))])


def pads():
    """the area round each station that the squeezed plates need (x-y)"""
    w = XM['gap'] / 2 + XM['T']
    return [stn_box(i, -w, w, -XM['h'] / 2, XM['h'] / 2) for i in range(len(XM['st']))]


def axle_boss(r):
    """the plate round the rear axle: eight flat sides, each at least r from its middle (a circle until 1 Dec: it did not go with the faceted feet)"""
    R = r / math.cos(math.radians(22.5)); return Polygon([(R * math.cos(math.radians(22.5 + 45.0 * k)), Y0 + R * math.sin(math.radians(22.5 + 45.0 * k))) for k in range(8)])


KIND = os.environ.get('REAR_PLATES', 'mount')          # 'mount', 'stand' or 'plain' (design8.MOUNT)
assert KIND in ('mount', 'stand', 'plain'), KIND


def foot_pts():
    """the foot's facet (A, B: its lower and upper end): B touches the floor when the board leans F['lean'] on new tyres (2 mm of squash)"""
    F = DES['FEET']; t, p = math.radians(F['lean']), math.radians(F['flat']); e = np.array([math.sin(p), math.cos(p)]); d = np.array([-math.cos(t), math.sin(t)])
    M_ = DES['MOUNT']; top, fac = (M_['top'], M_['facet']) if KIND == 'mount' else (F['top'], F['facet'])
    q = np.array([0.0, top]); ends = [q - fac * e, q]; a = np.array([0.0, Y0]); need = max(float((k - a) @ d) for k in ends); dx = (98.0 - need) / d[0]
    return [k + np.array([dx, 0.0]) for k in ends]


def foot_arm(boss=18.0):
    """the arm from the axle up behind the wheel to the foot the folded board leans on (the same on both rear plates): two straight parts, one crisp bend, a flat end.
    It starts at two corners of the plate's axle_boss(boss)"""
    F = DES['FEET']; A, B = foot_pts(); a = np.array([0.0, Y0]); dir_ = lambda g: np.array([math.cos(math.radians(g)), math.sin(math.radians(g))]); left = lambda k: np.array([-k[1], k[0]])
    u, v, h = dir_(F['up']), dir_(F['out']), F['w'] / 2

    def meet(p, k, q, m):                                        # where the line from p along k meets the one from q along m
        x = np.linalg.solve(np.column_stack([k, -m]), q - p); return p + x[0] * k
    K = meet(a, v, A - h * left(u), u); b_ = boss / math.cos(math.radians(22.5)); lo0, hi0 = a + b_ * dir_(247.5), a + b_ * dir_(67.5); lo, hi = K + h * left(v), K - h * left(v); R = A - F['w'] * left(u)
    k_lo, k_hi = meet(lo0, lo - lo0, A, u), meet(hi0, hi - hi0, R, u)
    assert R[1] < B[1] and k_lo[0] > -100.0, 'the foot is not shaped as meant'
    return Polygon([tuple(q) for q in (lo0, k_lo, A, B, R, k_hi, hi0)]).buffer(0)


FOOT_TEXT = dict(plain='plain, without a foot', stand='its end is one of the folded board\'s two feet', mount='its end is one of the folded board\'s two feet; the bar over the wheel has M6 places for add-ons')[KIND]


def mount_bar():
    """the bar that joins a foot to its plate's front arm, level with the deck's top up to the deck's end and then under the deck"""
    M_ = DES['MOUNT']; A, B = foot_pts(); tip = min(q[0] for q in MID.deck_top_line('rear')); x1 = tip - M_['deck_gap']; t, b = M_['top'], M_['top'] - M_['h']; low = y_under('rear', tip + 40.0) - 1.5
    F = DES['FEET']; u = math.radians(F['up']); x0 = A[0] + (b - A[1]) / math.tan(u)                                   # (its lower rear corner lies on the foot's outer edge)
    return Polygon([(x0, b), tuple(A), tuple(B), (x1 - 3.0, t), (x1, low), (108.0, low), (108.0, b), (70.0, b)]).buffer(0)


def mount_cuts(pl):
    """the bar's M6 places: T-slots in its top edge (open to the top), and holes through it"""
    M_ = DES['MOUNT']; g, seat = tee_slot(M_['d'], M_['reach'])
    for x in M_['slots']: pl.cut(Polygon([(x + a, M_['top'] - h) for a, h in list(g.exterior.coords)[:-1]]).buffer(0))
    for x in M_['holes']: pl.hole(x, M_['top'] - M_['h'] / 2.0, CLR[M_['d']], 'clr')


def with_foot(g, arm):
    """a rear plate's outline with its foot's arm; only the corners beside the arm are rounded, outside and inside"""
    if KIND == 'plain': return g.buffer(-2.0).buffer(2.0, 16).buffer(0)
    F = DES['FEET']; e, r = F['ease'], F['inner']; near = sbox(-120.0, 0.0, 104.0 if KIND == 'mount' else 14.0, 210.0); u = unary_union([g, arm] + ([mount_bar()] if KIND == 'mount' else [])).buffer(0)
    if KIND == 'mount':                                        # round only the outside, and the new window's corners: the left plate's own window is cut later
        from shapely.geometry import Polygon as Pg
        holes = [Pg(q).buffer(-r, join_style=2).buffer(r, 24) for q in u.interiors if Pg(q).area > 200.0]; out = Pg(u.exterior)
        out = unary_union([out, out.buffer(r, 32).buffer(-r, 32).intersection(sbox(-120.0, 0.0, 20.0, 160.0))]).buffer(0)
        out = unary_union([out.difference(sbox(-120.0, 0.0, 66.0, 212.0)), out.buffer(-e, 24).buffer(e, 24).intersection(sbox(-120.0, 0.0, 66.01, 212.0))])
        out = unary_union([out, out.buffer(2.0, 24).buffer(-2.0, 24).intersection(sbox(50.0, 190.0, 72.0, 212.0))]).buffer(0)          # the step under the deck's end (a laser cannot cut it sharp)
        assert len(holes) == 1, 'the rear plate should have one new window, not %d' % len(holes)
        return out.difference(unary_union(holes)).buffer(0.005).buffer(-0.005)
    u = unary_union([u, u.buffer(r, 32).buffer(-r, 32).intersection(near)]).buffer(0)
    return unary_union([u.difference(near), u.buffer(-e, 24).buffer(e, 24).intersection(near.buffer(0.01))]).buffer(0.005).buffer(-0.005)


def make_frame():
    MID.rail_outline('rear'); rp = MID.RAIL_POLYS['rear']; und = lambda x: y_under('rear', x)
    st = [(q[0], q[1]) for q in XM['st']]; pd = pads(); band = rp.buffer(-0.6)
    for q in pd: assert rp.buffer(0.05).contains(q), ('a cross plate sticks out of the rail band by %.2f mm' % q.difference(rp).area)
    under = Polygon([(-70.0, 0.0)] + [(x, und(x) - 1.5) for x in np.arange(-70.0, 310.1, 2.0)] + [(310.0, 0.0)])
    # ---- left plate
    mm = motor_posts()
    mid_part = unary_union([axle_boss(24.0)] + [q.buffer(5.0) for q in pd]).convex_hull
    front_part = unary_union([pd[1].buffer(5.0)] + [Point(*q).buffer(11.0, 32) for q in mm[:2]]).convex_hull
    strut = [LineString([mm[0], mm[2]]).buffer(10.0)]
    dg = unary_union([mid_part, front_part] + strut).buffer(0).intersection(under).intersection(sbox(-100.0, 0.0, BULK_X0 - 1.5, 300.0))
    dg = ease_inside(dg, 8.0).buffer(-4.0).buffer(4.0, 16)
    dg = with_foot(dg, foot_arm(24.0))
    win = Polygon([(34.0, 118.0), (92.0, 152.0), (104.0, 146.0), (60.0, 112.0)]).buffer(-4).buffer(4, 16)
    dg = dg.difference(win)
    lp = motor_posts()[2]; dg = unary_union([dg, Point(*lp).buffer(12.3, 48), Point(lp[0], 108.0).buffer(12.3, 48)]).buffer(3.0, 16).buffer(-3.0, 16)          # (and round the belt guard's screw above it)          # (4 Dec, PCBWay's tapping page: a thread's centre 2 d from the edge: the plate 2.3 mm fuller round the lower post)
    if dg.geom_type != 'Polygon': dg = max(dg.geoms, key=lambda q: q.area)
    DRV_POLY[:] = [dg]
    drv = Plate('drv', 'Left plate (10 mm 6061-T6, cut flat; 8 M6 threads: 3 for the motor plate\'s spacers, 5 for the belt guard): carries the rear axle and, on 3 spacers, the motor plate; %s' % FOOT_TEXT, 'rear',
                dg, (0, 0, ZD0), EX_, EY_, ZD1 - ZD0, file='left_plate', bom='drv', allow=['axr'])
    if KIND == 'mount': mount_cuts(drv)
    drv.hole(0, Y0, 10.3, 'pin')          # (10.1 to 10.5 at ±0.2 for the Ø10 shoulder)
    # ---- 2 spacer plates between the left rail and the left plate
    pad = unary_union([q.buffer(4.0) for q in pd]).convex_hull.intersection(band)
    pad = pad.buffer(-3).buffer(3, 16)
    sp = []
    for k, z0 in enumerate((-88.0, -78.0, ZR0 - 20.0, ZR0 - 10.0)):
        q = Plate('dsp_%d' % (k + 1), 'Spacer plate (10 mm 6061-T6, cut flat; 4 the same): two between the left rail and the left plate, two inside the right rail; the inner one there holds the short cross plates\' tabs', 'rear', pad, (0, 0, z0), EX_, EY_, 10.0,
                  file='spacer_plate', bom='dsp')
        for (h_, x_) in MID.BRK['pocket']:                                  # the deck bracket's nut sits in a hole through the spacer plate beside the rail (all four are the same part)
            c_ = MID.bracket_bolt(h_, x_)[3]; e_ = pad.exterior.distance(Point(*c_)) - MID.BRK['pocket_d'] / 2; assert pad.contains(Point(*c_)) and e_ > 5.0, 'the nut\'s hole is %.1f mm from the spacer plate\'s edge' % e_
            q.hole(float(c_[0]), float(c_[1]), MID.BRK['pocket_d'], 'clr')
        sp.append(q)
    # ---- right plate: round the axle, then up over the folded steering head to the stations
    rg = unary_union([axle_boss(18.0), Polygon([(-18.0 * math.tan(math.radians(22.5)), Y0 + 18.0), (98.0, 180.0), (112.0, 190.0), (130.0, 172.0), (128.0, 154.0), (116.0, 149.0), (98.0, 134.0), (18.0 * math.tan(math.radians(22.5)), Y0 - 18.0)])] + [q.buffer(6.0) for q in pd])
    rg = unary_union([rg, unary_union([q.buffer(4.0) for q in pd]).convex_hull]).buffer(0).intersection(under)          # 6 mm round each pad, 4 between them: folded, the carriage's front plate ends 1.8 mm below that edge
    rg = with_foot(ease_inside(rg, 8.0).buffer(-3.0).buffer(3.0, 16), foot_arm(18.0))
    rpl = Plate('rplt', 'Right plate (10 mm 6061-T6, cut flat; countersunk for the axle bolt): holds the rear wheel\'s right side; %s' % FOOT_TEXT, 'rear', rg, (0, 0, ZRP0), EX_, EY_, ZRP1 - ZRP0,
                file='right_plate', bom='rplt', allow=['axr'])
    if KIND == 'mount': mount_cuts(rpl)
    rpl.csks.append((0.0, Y0, 10, True, AX_CSK)); rpl.hole(0, Y0, 10.3, 'csk10')          # (4 Dec: AX_CSK, PCBWay's largest countersink)          # the axle bolt's head sits flush in it, on the outer face (V9: no thread)
    # ---- cross plates: upright, one each side of each bolt
    T, g2 = XM['T'], XM['gap'] / 2
    rr, rl = MID.rail('rear', 'r'), MID.rail('rear', 'l')
    k = 0; ids = []
    for i in range(len(XM['st'])):
        c_, t_, n_ = stn(i); c3, t3, n3 = (np.array([*v, 0.0]) for v in (c_, t_, n_))
        for s in (-1.0, 1.0):
            k += 1; tm = s * (g2 + T / 2)                                                # the plate's mid-plane along t
            for nm, za, zb in (('xa', ZD1, ZRP0), ('xb', ZRP1, ZR0 - 20.0)):
                geo = sbox(za, -XM['h'] / 2, zb, XM['h'] / 2)
                full = nm == 'xa' and k != 4          # V9 final, 4 Dec: only the plate over the belt (xa_4) keeps its narrow middle, with both kinds of rear plates (the standard pair since
                # 4 Dec 09:45: its necked xa_1 reached 1.04 of the 1.15 it needs in LC2 at the highest clamping, on the stress model's finer end mesh). With the plain plates necked, xa_1 reached
                # only 1.41-1.44 of 1.5 beside its bolt at 12.9 / 105 N m (the torque the plain pair needs so it does not slip in LC4); full height, ~0.55 x the squeeze stress there
                if nm == 'xa' and not full:                                                  # narrower only where the belt passes under plate 4 (2.0 mm clear; 2 x 13.4 high until 1 Dec), the same at top and bottom:
                    for sg in (-1.0, 1.0): geo = geo.difference(sbox(za + 5.5, min(sg * 14.0, sg * 40.0), za + 30.5, max(sg * 14.0, sg * 40.0)).buffer(-5).buffer(5, 16))          # the bolt's force stays
                    # centred. (30 Nov: narrow over the whole length with R3 corners, the middle's right end was the weakest place of the rear half in LC1: 1.37 for 1.5)
                nm_ = ('Cross plate, long, full height (10 mm 6061-T6, cut flat; 3 the same): squeezed by the long M12 bolts' if full else
                       'Cross plate, %s (10 mm 6061-T6, cut flat; %s): squeezed by the long M12 bolts' % ('long' if nm == 'xa' else 'short', ('1: the one over the belt' if nm == 'xa' else '4 the same')))
                q = Plate('%s_%d' % (nm, k), nm_, 'rear', geo, c3 + t3 * (tm + T / 2), EZ_, n3, T, file='cross_plate_' + ('long_full' if full else 'long' if nm == 'xa' else 'short'), bom=nm)
                ids.append(q.id)
                pm = lambda z: c3 + t3 * tm + n3 * XM['tab_n'] + EZ_ * z
                if nm == 'xa':
                    tab(drv, q, pm(za), -EZ_, XM['tab']); tab(rpl, q, pm(zb), EZ_, XM['tab_in'], short=5.3, relief=1.4)          # (its slot's corners: 1.12 for 1.1 in LC4 with R1)
                else:
                    tab(rpl, q, pm(za), -EZ_, XM['tab_in'], short=5.3, relief=1.4); tab(sp[2], q, pm(zb), EZ_, XM['tab'])
    for q in (sp[0], sp[1], sp[3]): q.cuts.extend(sp[2].cuts)                               # the four spacer plates are the same part
    for (x, y) in st:
        # (4 Dec) a full-height class 10 hex nut with medium thread locker, not a lock nut: a DIN 985 lock nut is a low nut (ISO 10511: about 32-42 kN for M12) and these bolts reach 57-59 kN
        thru([rl, sp[0], sp[1], drv, rpl, sp[2], sp[3], rr], (x, y, -ZR1), (0, 0, -1), 12, XM['L'], 'rear', (x, y, ZR1), head='hbolt', nut='hnut', hole=XM['hole'], w_head=XM['n_w'], w_nut=1, via=ids)
        HOLES[-1].update(k_e=1.3, lig_min=4.2, sk='xm')          # these bolts only squeeze the plates: friction carries the load; the slots 4.3 mm beside them only place the cross plates
    return drv, rpl


def motor_posts():
    """the 3 stock spacers (M6, Ø10 x 35) between the left plate and the motor plate: outside the belt and, with their screw heads, outside the Ø70 motor.
    None at the lower front: the motor's leads cross to the grommet there. The lower rear one passes under the belt, just in front of the belt guard's floor"""
    return [(MX - 30.0, MY + 28.5), (MX + 29.5, MY + 28.5), (MX - 30.0, MY - 28.5)]


# ---------------------------------------------------------------- motor, pulley, belt, motor plate
def make_motor():
    mo = L.motor_6376()
    ph = math.radians(GLAND_DEG + 90.0)                                  # local -y (the gland) -> world direction GLAND_DEG
    loc = mloc([[math.cos(ph), -math.sin(ph), 0, MX], [math.sin(ph), math.cos(ph), 0, MY], [0, 0, 1, MFZ]])
    add('motor', 'Motor Trampa 6376 160KV: in line with the wheel, body inside the board (z %.1f .. %.1f)' % (MFZ, MFZ + 89.0), 'rear', 'motor',
        mo['motor'].moved(loc), mass=1.0, color=COL['blk'], proc='REUSE',
        ports=[dict(name='phases (front face)', cable='3 × 12 AWG → bulkhead grommet → controller'), dict(name='hall + temp', cable='JST-PH 6')], allow=['mplate'])
    t0 = PT['mpul_teeth'][0] - 1.25; t1 = PT['mpul_teeth'][1] - 1.25     # 1.25 mm closer to the motor than today: the belt stays in line
    teeth = L.extrude_xy(L.htd_outline(16, 16 * 5 / math.pi - 1.144), 0, t1 - t0)
    pul = teeth.fuse(cyl(15.5, (0, 0, -1.2), (0, 0, 0))).fuse(cyl(15.5, (0, 0, t1 - t0), (0, 0, t1 - t0 + 1.2))).fuse(cyl(9.0, (0, 0, -(t0 - PT['mpul_collar'] + 1.25)), (0, 0, 0)))
    pul = pul.cut(cyl(4.0, (0, 0, -20), (0, 0, 40)))
    pul = pul.moved(mloc([[1, 0, 0, MX], [0, -1, 0, MY], [0, 0, -1, MFZ - t0]]))
    add('mpulley', 'Motor pulley HTD 5M 16T, 8 mm bore', 'rear', 'mpulley', pul, mass=0.04, color=COL['alu'], proc='REUSE', allow=['motor', 'belt'])
    add('belt', 'Belt HTD 750-5M × 15 (Gates / Optibelt / Contitech 750-5M-15)', 'rear', 'belt',
        L.belt_loop((0, Y0), R1, (MX, MY), R2, 15.0, BELT_ZC - 7.5), mass=0.08, color=COL['blk'], flex=True, proc='BUY', allow=['wpulley', 'mpulley'])
    ang = math.atan2(MY - Y0, MX); posts = motor_posts()
    mg = unary_union([Point(MX, MY).buffer(33.0, 64)] + [Point(*q).buffer(9.5, 32) for q in posts]).convex_hull          # clear of the motor's leads at its lower front
    mg = mg.intersection(Polygon([(0, 0)] + [(x, y_under('rear', x) - 1.5) for x in np.arange(0, 320.1, 2.0)] + [(320, 0)]))
    mg = mg.intersection(sbox(0, PAN_Y + PAN_T + 1.0, BULK_X0 - 1.5, 300))
    mg = mg.buffer(-4).buffer(4, 16)
    mp = Plate('mplate', 'Motor plate (8 mm 6061-T6, cut flat): the motor on 4 × M4 on a 44 mm circle, in slots along the belt (±3 mm of belt tension; 8 slots: use the 4 that let the cable point down and forward)', 'rear', mg, (0, 0, ZMP0), EX_, EY_, 8.0,
               file='motor_plate', allow=['motor'])
    mp.hole(MX, MY, 25.0, 'shaft')                                      # Ø25 takes the 6374's and 6376's centring boss and the pulley's collar
    # Trampa's page (read 30 Nov): 'twelve M4 threaded mounting holes, sitting on a 44mm diameter circle', made to be turned; the Turnigy SK8 6374 has 4 on the same circle. Slots every
    # 45 deg: with holes every 30 deg, 4 of them fit whether a hole lies in line with the cable or 15 deg beside it
    MH = tuple((22.0, GLAND_DEG + 60.0 + 45.0 * j) for j in range(8))
    return mp, MH, ang, posts


def finish_motor(drv, mp, MH, ang, posts):
    # the shaft (Ø8) moves ±3 mm with the belt's tension like the screws: its opening is a slot of the same length, 20 wide (it also clears a small raised ring round the shaft)
    mp.holes = [h for h in mp.holes if h[3] != 'shaft']; mp.cut(LineString([(MX - 3.0 * math.cos(ang), MY - 3.0 * math.sin(ang)), (MX + 3.0 * math.cos(ang), MY + 3.0 * math.sin(ang))]).buffer(10.0, 48))
    for j, (r, a_) in enumerate(MH):
        hx, hy = MX + r * math.cos(a_ * D2R), MY + r * math.sin(a_ * D2R)
        mp.cut(LineString([(hx - 3.0 * math.cos(ang), hy - 3.0 * math.sin(ang)), (hx + 3.0 * math.cos(ang), hy + 3.0 * math.sin(ang))]).buffer(2.25, 32))
        if j % 2 == 0:
            # (10 Dec, order review fasteners:F3) under each head a hardened ISO 7089 M4 (300 HV, Ø9) on a large DIN 9021 M4 (Ø12 x 1) that spans the 4.5 mm slot, and M4 x 16:
            # the heads sat straight on the slots (6.6-9.3 mm² of land: up to 808 MPa on 6061) and the M4 x 12 took only 4.0 mm (1.0 d) of the motor's own thread. Now 6.2 mm
            # (1.55 d) of the 9 mm the CAD's motor has (measure the: at least 6.7 mm usable); screws8 'motor' (3 N·m) and hand8 hold the belt's pull by their friction
            wl4 = fastener('washerL', 4, loc=at(hx, hy, ZMP0, (0, 0, -1)), body='rear', bom='washerL4', into=['mplate'])
            w4 = fastener('washer', 4, loc=at(hx, hy, ZMP0 - L.DIN9021[4][2], (0, 0, -1)), body='rear', bom='washerM4', into=['mplate', wl4.id])
            fastener('shcs', 4, MOTOR_SCREW_L, loc=at(hx, hy, ZMP0 - L.DIN9021[4][2] - L.DIN125[4][2], (0, 0, -1)), body='rear', into=['mplate', 'motor', w4.id, wl4.id],
                     holes={'mplate': 'slot', 'motor': 'buy'})
            HOLES[-1].update(sk='motor')
    for k, (x, y) in enumerate(posts):
        sl = sleeve('mpost_%d' % (k + 1), 'Spacer sleeve M6: Ø10 / Ø6.2 × 35 (steel)', 'rear', (x, y, ZD1), EZ_, 35.0, 10.0, 6.2, 'sleeve10x35', allow=[])
        # V9 final (4 Dec): an M6 thread in the left plate (10 mm = 1.67 d, tap drill 5.0 = 0.5 t). The screw comes from the motor plate's motor side with its washer:
        # 55 - 1.6 - 8 - 35 = 10.4, so it takes all 10 mm of thread and its tip stands 0.4 mm out of the left plate's outside face. Fit the posts before the motor.
        drv.hole(x, y, TAP[6], 'tap6'); mp.hole(x, y, CLR[6])
        w = fastener('washer', 6, loc=at(x, y, ZMP1, (0, 0, 1)), body='rear', bom='washerM6', into=['mplate'])
        sc = fastener('shcs', 6, 55, loc=at(x, y, ZMP1 + L.DIN125[6][2], (0, 0, 1)), body='rear', into=['mplate', 'drv', w.id, sl.id], holes={'mplate': 'clr', 'drv': 'tap'})
        sl.allow.append(sc.id); HOLES[-1]['sk'] = 'post'
        if k == 2: HOLES[-1]['k_e'] = 1.25          # 7.5 mm to the motor plate's lower edge (the pan is right under it): this screw only clamps its spacer


# ---------------------------------------------------------------- bay rear bulkhead
# (4 Dec, review of the sheet-metal rework) the belly pan's two rear thumb screws go into two bent lugs screwed to the bulkhead's back. Until then the lugs were the bulkhead's
# own bottom flange, bent back from its lower edge: with real bends that edge became a round (outside R 6) over the flange's two parts and their 3 mm reliefs, so the bulkhead pressed
# the pan's seal over only 101 of its 174 mm. A sheet's edge cannot press a seal where a bend starts at it, so the bulkhead's lower edge is now straight all across, and the lugs are
# their own parts (a mirrored-looking pair, not quite mirrored). LUG: the foot (x from x1 to the bend, z range z), the leg on the bulkhead's back, as wide as the foot up to y0
# and up to y[1] above it, from z_in to z_out (clear of the ear's bend). Left: z_in 73 up to y[0] (1 mm clear of the grommet's flange, which stands 1.5 mm out of the bulkhead's back from
# y 101.8 to 126.8), then 68.6 (0.6 mm clear of the left plate, which reaches 1.5 mm behind the bulkhead above y 128.4). Right: z_in 66 all the way (the motor ends 2 mm behind the leg).
# scr: (y, z) of each lug's two M3 screws, from inside the box, under the corner's sealing tape, with a washer and a nylon-insert nut on the lug's back: at least 1.5 d from the lug's edges
# and 2 T + R from the ears' bends. Right (the battery 3.3 mm in front of the bulkhead): DIN 7991 heads, flush in PCBWay's standard 6.5 mm countersinks (their rims 9.25 mm from the ear's
# bend); left (the controller 14 mm in front): ISO 7380 button heads in plain holes, 1.6 mm further out, where a countersink would come 8.7 mm from the ear's bend
LUG = dict(t=3.0, x1=275.5, z=(69.5, 84.4), z_out=82.0, y=(127.2, 147.0), csk=6.5, Ls=12.0,
           l=dict(y0=101.0, z_in=(73.0, 68.6), scr=((132.0, 73.7), (142.0, 73.7)), head='bhcs'), r=dict(y0=102.5, z_in=(66.0, 66.0), scr=((132.0, 72.5), (142.0, 72.5)), head='fhcs'))
# (y0: where the leg leaves the foot's width; on the right where it widens inwards, 6 mm (T + R) past the bend's centre line: PCBWay's relief rule beside the foot's end)


def bulkhead_sheet():
    """(4 Dec, PCBWay's sheet-metal rules) the bulkhead as one sheet bent with a 3 mm inside radius (sheet8). Face 0 = the wall's rear face, (s, h) = (y, z). The ears bend back on the
    rails (their inside: the wall's rear face meets the ears' inner faces at z = +-(ZR0 - T)), with a relief under each (BK['relief']). Its lower edge is straight from one side plate to the
    other: it presses the pan's seal all across (no bend may start at that edge: a bend's outside is round)"""
    import sheet8 as SM
    from shapely.geometry import Polygon, Point, box as sb
    from shapely.ops import unary_union
    t = T_BULK; x0 = BULK_X0; yb = Y_HK; ytop = Y_BOX; zi = SIDE_IN - 0.5
    sh = SM.Sheet(t, 'al5052', name='bay_bulkhead_rear'); r = sh.r
    w = sh.base((x0, 0.0, 0.0), (0, 1, 0), (0, 0, 1), 'wall')
    ears = [w.bend_at((0.0, s * (ZR0 - t)), (0, s), 90.0, False, name='ear %s' % ('left' if s < 0 else 'right')) for s in (-1, 1)]
    zt = ZR0 - t - r                                                                   # the wall's flat ends at the ears' tangent lines
    rt, rd = BK['relief']
    g = unary_union([sb(BK['y0'], -zt, ytop, zt), sb(yb, -zi, BK['y0'], zi)])
    for s in (-1, 1):                                                                  # under each ear: its relief, round at its inner end
        g = g.difference(sb(BK['y0'] - rt, min(s * (ZR0 - rd), s * (ZR0 + 1)), BK['y0'], max(s * (ZR0 - rd), s * (ZR0 + 1)))).difference(Point(BK['y0'] - rt / 2, s * (ZR0 - rd)).buffer(rt / 2, 24))
    w.outline(Polygon(g.exterior.coords, [ri.coords for ri in g.interiors]))
    for s, e in zip((-1, 1), ears):                                                     # (s, h) = (y, back from the bend along -x): from the bend to ear_x
        e.outline(Polygon([e.local((x0 - r, y, s * (ZR0 - t))) for y in (BK['y0'], ytop)] + [e.local((BK['ear_x'], y, s * (ZR0 - t))) for y in (ytop, BK['y0'])]))
    return sh


def make_bulkhead():
    """3 mm 5052-H32, laser + 2 bends: the wall across the bay; at each end an ear bent back lies on the rail's inner face, 2 x M5 each into pressed-in nuts (same screws on both rails).
    Its lower edge, straight all across, ends at the side plates and presses the pan's seal. It ties the rails together and closes the bay. The hatch lugs are screwed to its back"""
    x0, x1 = BULK_X0, BULK_X0 + T_BULK
    sh = bulkhead_sheet(); bk = sh.solid()
    bk = bk.cut(cyl(GROM_R, (x0 - 1, GROM_Y, GROM_Z), (x1 + 1, GROM_Y, GROM_Z)))            # the motor leads' hole Ø20 (with a rubber edge trim)
    for s in (-1, 1):
        for (x, y) in BK['scr']: bk = bk.cut(cyl(pem_hole_r(BK['pem']), (x, y, s * (ZR0 - T_BULK - 1.0)), (x, y, s * (ZR0 + 1.0))))
        lg = LUG['l' if s < 0 else 'r']
        for (y, z) in lg['scr']:                                                       # the lugs' M3 (countersunk inside on the right)
            bk = bk.cut(cyl(CLR[3] / 2, (x0 - 1, y, s * z), (x1 + 1, y, s * z)))
            if lg['head'] == 'fhcs': bk = bk.cut(csk((x1, y, s * z), (-1, 0, 0), 3, face_diameter=LUG['csk']))
    p = add('bulk_r', 'Bay rear bulkhead (3 mm 5052-H32, laser + 2 bends, inside R 3, 4 pressed-in nuts %s, 2 countersinks M3): its ears lie on the rails, 2 × M5 each; its straight lower edge presses the pan\'s seal; '
            'the two hatch lugs are screwed to its back' % BK['pem'], 'rear', 'bulkhead', bk.clean(), mat='al5052', color=COL['sheet'], file='bay_bulkhead_rear', proc='LASER+BEND', bend=dict(kind='bulkhead', n=2))
    p.sheet = sh
    for sd, s, rl in MID.both('rear'):
        for k, (x, y) in enumerate(BK['scr']):
            pid = 'pemb_%s%d' % (sd, k)
            add(pid, 'Self-clinching nut PEM %s (pressed in by the shop)' % BK['pem'], 'rear', 'pem5', pem_nut(BK['pem'], (x, y, s * (ZR0 - T_BULK)), (0, 0, -s)), mat='steel',
                mass=0.002, color=COL['steel'], proc='BUY', allow=['bulk_r'])
            rl.hole(x, y, CLR[5], 'clr5')
            w5 = fastener('washer', 5, loc=at(x, y, s * ZR1, (0, 0, s)), body='rear', bom='washerM5', into=[rl.id])
            fastener('shcs', 5, 16, loc=at(x, y, s * (ZR1 + L.DIN125[5][2]), (0, 0, s)), body='rear', into=[rl.id, 'bulk_r', w5.id, pid], holes={rl.id: 'clr', 'bulk_r': 'pem'})


def lug_sheet(s):
    """one hatch lug (s = -1 left, +1 right) as one sheet bent with a 3 mm inside radius (sheet8). Face 0 = the leg's front, on the bulkhead's back; (s, h) = (z, y); the metal behind it.
    The foot bends back from the leg's lower edge (their outsides meet at the bulkhead's back and at the seal's top, Y_HK): its underside is where the bulkhead's flange was"""
    import sheet8 as SM
    from shapely.geometry import Polygon, box as sb
    from shapely.ops import unary_union
    t = LUG['t']; x0 = BULK_X0; yb = Y_HK
    sh = SM.Sheet(t, 'al5052', name='hatch_lug_%s' % ('left' if s < 0 else 'right')); r = sh.r
    leg = sh.base((x0, 0.0, 0.0), (0, 0, 1), (0, 1, 0), 'leg')
    foot = leg.bend_at((0.0, yb), (0, -1), 90.0, True, name='foot')
    Z = lambda a, b: (min(s * a, s * b), max(s * a, s * b))
    lg = LUG['l' if s < 0 else 'r']; (za, zb), (zi0, zi1), zo, y0, (y1, y2) = LUG['z'], lg['z_in'], LUG['z_out'], lg['y0'], LUG['y']; yt = yb + t + r      # the leg's flat starts at the bend's tangent line
    g = unary_union([sb(Z(za, zb)[0], yt, Z(za, zb)[1], y0 + 0.01), sb(Z(zi0, zo)[0], y0, Z(zi0, zo)[1], y1 + 0.01), sb(Z(zi1, zo)[0], y1, Z(zi1, zo)[1], y2)])
    g = g.buffer(1.0, 16, join_style=2).buffer(-1.0, 16).buffer(0)                     # (its inside corners R1: a laser leaves no sharp one)
    leg.outline(Polygon(g.exterior.coords))
    xb = x0 - t - r                                                                    # the foot's flat starts at the bend's tangent line
    foot.outline(Polygon([foot.local((x, yb, z)) for (x, z) in ((xb, Z(za, zb)[0]), (LUG['x1'], Z(za, zb)[0]), (LUG['x1'], Z(za, zb)[1]), (xb, Z(za, zb)[1]))]).buffer(0))
    return sh


def make_hatch_lugs():
    """the two hatch lugs (3 mm 5052-H32, laser + 1 bend): each screwed to the bulkhead's back with 2 x M3 from inside the box (LUG), each with the pressed-in nut
    for one of the belly pan's rear thumb screws (cad8_bay); the rubber washer under its foot sets the seal's gap, as under the bulkhead's flange until 4 Dec"""
    t = LUG['t']; x0, xi = BULK_X0, BULK_X0 + T_BULK
    for s, sd, nm in ((-1, 'l', 'left'), (1, 'r', 'right')):
        sh = lug_sheet(s); g = sh.solid(); pid = 'lug_' + sd
        for (x, z) in HATCH['rear']:
            if z * s > 0: g = g.cut(cyl(pem_hole_r('CLS-M5-2'), (x, Y_HK - 1, z), (x, Y_HK + t + 1, z)))
        lg = LUG[sd]
        for (y, z) in lg['scr']: g = g.cut(cyl(CLR[3] / 2, (x0 - t - 1, y, s * z), (x0 + 1, y, s * z)))
        p = add(pid, 'Hatch lug, %s (3 mm 5052-H32, laser + 1 bend, inside R 3, its nut CLS-M5-2 pressed in by the shop): screwed to the bulkhead\'s back (2 × M3), it takes the belly pan\'s %s rear thumb screw' % (nm, nm),
                'rear', 'hatchlug', g.clean(), mat='al5052', color=COL['sheet'], file='hatch_lug_' + nm, proc='LASER+BEND', bend=dict(kind='L', n=1), allow=['bulk_r'])
        p.sheet = sh
        for (y, z) in lg['scr']:
            z_ = s * z
            sc = fastener(lg['head'], 3, LUG['Ls'], loc=at(xi, y, z_, (1, 0, 0)), body='rear', into=['bulk_r', pid], holes={'bulk_r': 'csk' if lg['head'] == 'fhcs' else 'clr', pid: 'clr'}); HOLES[-1]['nut'] = True
            w = fastener('washer', 3, loc=at(x0 - t, y, z_, (-1, 0, 0)), body='rear', bom='washerM3', into=[pid, sc.id])
            fastener('nyloc', 3, loc=at(x0 - t - L.DIN125[3][2], y, z_, (-1, 0, 0)), body='rear', bom='nylocM3', into=[sc.id, w.id])


def make_rear():
    make_rear_wheel()
    drv, rpl = make_frame()
    mp, MH, ang, posts = make_motor()
    finish_motor(drv, mp, MH, ang, posts)
    make_bulkhead()
    make_hatch_lugs()
    return drv, rpl
