"""cad8_front.py — V8 MANUAL front end: a steering head that slides sideways by hand (its latch: cad8_latch.py).

Front wheel between two fork legs -> crown -> one crossed-roller ring RU85 -> the carriage (front plate P0, two side plates 'webs', a rib). The carriage slides 87 mm to the
right on two Ø20 bars fixed between the front rails, in four flanged bronze bushes. The latch (cad8_latch) on the lock bar holds it at both ends, against two metal stops.
Steering spring: a pin on the crown moves a flat yoke sideways; the yoke's window holds one die spring between two end plates, which also rest against the two webs.
Everything is cut flat or bought. t = along the steering axis, n = square to it (up), z = across.
Bodies: front (fixed), car (slides), steer (slides + steers), fwheel, yoke, espr_l / espr_r (the spring's end plates)."""
from cad8_base import *
import cad8_mid as MID
from shapely.geometry import Point, Polygon, LineString, box as sbox
from shapely.ops import unary_union

H = DES['HEAD']; S_FOLD = H['S']                                  # how far right the wheel sits when folded
T_CR, T_S1, T_B, T_S2, T_P0 = H['crown'], H['sp1'], H['brg'], H['sp2'], H['P0']
ZG = 32.0                                                         # fork legs' inner faces (the front hub is 48 wide: 8 mm stock spacers)
TL = 10.0                                                         # legs
WEB_R, WEB_L = (-13.9, -3.9), (-74.9, -64.9)                      # the carriage's side plates (z, wheel straight ahead): 51 apart inside = the spring (43 long) + its 2 end plates;
                                                                  # further left, the front plate's lower corner would touch the ground in a 38 deg lean
BUSH = dict(d=20.0, D=24.0, F=32.0, f=3.0, L=15.0, hole=24.3, ring=2.0, ring_D=37.0)          # ring: a DIN 988 26 x 37 x 2 behind the right bushes' flanges (they stop 1.9 mm from the bars' washers)
# (9 Dec) The bought bush: an oil-free shouldered bush of high-strength brass with embedded solid lubricant, 20 E7 x 24 r6 x 15, shoulder 32 x 3 (JLCMC BWYH-E-d20-L15;
# MISUMI's MPFZU20-15 is the same bush). Its shoulder lies on the web's inner face (right: on the ring), its body runs through the 10 mm web and ends flush with the right web's
# outer face (2 mm out of the left one). NO press fit: it is BONDED into a Ø24.3 laser-cut hole with a gap-filling retaining compound (LOCTITE 660 + activator SF 7649, made for
# bond gaps up to 0.50 mm), with the bars through both bushes of each bar while it cures, so the two bushes of a bar are coaxial and the carriage keeps only the bush's running
# clearance. MISUMI lists bonding ('apply adhesives on the outer cylinder') next to press fitting as a way to secure these bushes. It replaces the sintered bronze SKF PSMF 202615 A51:
# SKF rates sintered bronze at 20 N/mm² static and asks for an H7 press fit, which a laser-cut hole cannot give.
BUSH['catalog'] = dict(mpn='JLCMC BWYH-E-d20-L15', alt='MISUMI MPFZU20-15', material='high-strength brass, embedded solid lubricant',
                       bore=(20.040, 20.061), od=(24.028, 24.041), length=(14.7, 14.9),          # E7 bore, r6 outside, L -0.1/-0.3 (JLCMC drawing)
                       static_pressure=68.6, static_pressure_lubricated=98.0,                 # N/mm², MISUMI's allowable static surface pressure for this material (unlubricated / regular lubrication)
                       bond='LOCTITE 660 + SF 7649', bond_gap_max=0.50, bond_shear=17.2,      # Henkel TDS: bond gaps 'can approach 0.50 mm'; compressive shear >= 17.2 N/mm² on steel (ISO 10123)
                       bond_on_al=0.75)                                                       # its cure-on-substrate chart: about 75 % of the steel strength on aluminium (with the activator)
HOLE_TOL = 0.2                                                    # PCBWay: ±0.2 mm on cut holes
S1, S2 = (1006.2, 179.0), (915.8, 138.7)                          # the bars' centres (x, y)
BAR = dict(d=20.0, L=168.0, m=10, tap=25.0, sh=4.0, sh_D=28.0, w_t=4.0, w_D=28.0, w_r=11.6)          # w: the outer DIN 6340 washer (w_r: what it presses, the M10's head spread by its thickness); sh: the same washer
                                                                  # between the bar's end and the rail. Bought shafts have chamfers of up to 1 mm (MISUMI's catalogue, p. 1-191), so an end face is only
                                                                  # 10.5 to 18 mm wide. 1 Dec: with 2 x 24 mm shims the rail beside bar 2 stood at 1.43 for 1.5 in LC2 (a model of that end with the
                                                                  # shim as its own part; the full run, with shim and bar as one solid, read 1.52). 2 x 28: 1.45, 3 x 28: 1.60, 4 x 28: 1.74.
                                                                  # The right bushes stop 1.9 mm from these washers at full slide: each has a 2 mm ring behind its flange (BUSH['ring'])
R_RING1, R_RING2 = 18.0, 17.6                                     # the webs round the bushes
LOCK_N = (10.6, 46.4)                                             # the lock bar (cad8_latch): its lower and upper edge (n)
                                                                  # (upper edge 43.0 until 1 Dec: the frame's racking tips the bar's end over its top corner, and only 3 mm of it were left above the tab: 1.22 for 1.5 in LC2)
SHELF_N = 7.5                                                     # up to here the side plates reach back behind the lock bar's lower edge: the latch's sides push on them there
STOP = dict(t=269.0, n=63.2, d=6, m=6.0, home=2, out=1)             # the side plates' stops against the rails: M6 flange nuts (DIN 6923, 5.7 to 6.0 high), 2 on the left plate (riding), 1 on the right one (wheel out).
                                                                  # home: 13.1 - 12.0 = 1.1 mm of play, to the left only (the push-out spring holds the right side plate against the latch's tooth): the tooth needs
                                                                  # a little to drop in. out: the wheel stops at 85.9 mm, 1.9 mm before the bushes would reach the bars' washers
TUBE = dict(D=24.0, d=20.7, play=0.4)                              # a printed tube on each bar between the two bushes' flanges: the bushes cannot come out of their plates
T_RIB = (264.0, 272.0)                                             # 8 mm: 2 mm further from the front plate's nut cut-outs in the side plates
SPR = DES['SPR']
YK = dict(t=(248.0, 256.0), n=-(SPR['r_p'] + 0.8), r=SPR['r_p'],          # n: the yoke and the spring stay 0.8 mm below the pin, as in V9 (V10: pin 8.5 from the axis)
          pin=20.0, slot=20.4, pin_t=(221.0, 255.0), e_t=4.0, e_w=20.0, e_h=32.0, gap=0.1, wall_l=9.0, wall_r=12.0, arm=5.0)
BRG = dict(d=55.0, D=120.0, Di=77.0, Do=93.0, pi=65.0, po=105.0, ni=8, no=8)      # RU85: bore, outside, inner ring's outside, outer ring's inside (free of the seal), screw circles


def xy2tn(x, y): v = np.array([x, y, 0.0]) - GV; return float(v @ UV), float(v @ NV)
def tn2xy(t, n): q = GV + UV * t + NV * n; return float(q[0]), float(q[1])
def ptz(t, n, z): return GV + UV * t + NV * n + EZ_ * z


def side_plate(pid, name, geom_tn, z, **kw):
    """a plate in the x-y plane drawn in (t, n), between z[0] and z[1]"""
    body = kw.pop('body')
    return Plate(pid, name, body, geom_tn, GV + EZ_ * z[1], UV, NV, z[1] - z[0], **kw)


def cross_plate(pid, name, geom_zn, t, **kw):
    """a plate square to the steering axis, drawn in (z, n), from t[0] to t[1]"""
    body = kw.pop('body')
    return Plate(pid, name, body, geom_zn, GV + UV * t[0], EZ_, NV, t[1] - t[0], **kw)


def ring(ro, ri): return Point(0, 0).buffer(ro, 96).difference(Point(0, 0).buffer(ri, 96))


# the tyre's real outline (|z|, r), with its tread blocks' corners: what the drawn tyre measures, rounded up (study/gaps8.py measures it again, and grows it). Until 1 Dec the notch followed a
# round tyre (R 103, 26.5 half width): the tread's corners stuck out of that, 1.0 mm from the crown
TYRE = [(0.0, 100.3), (14.2, 100.3), (16.5, 100.1), (22.8, 93.6), (24.6, 87.2), (25.1, 83.0), (25.1, 60.0)]
NOTCH_GAP = 5.2                                                   # mm between that outline and the crown, everywhere
NOTCH = (25.0, 14.0, 12.0)                                        # and at least this half width (12 mm = 1.5 d from the legs' countersunk screws), from this bottom (n) up, with these corners
                                                                  # (1 Dec: a little wider, closer to the fork legs)


def tyre_notch(t_):
    """the (z, n) region within NOTCH_GAP of the tyre in the plane t = t_ (the fork turns with the wheel, so the tyre never moves against the crown)"""
    tyre = Polygon(TYRE + [(-z, r) for z, r in TYRE[::-1] if z > 0]).buffer(0); out = []
    for z in np.arange(0.0, 31.01, 0.25):
        lo, hi = -10.0, xy2tn(W, Y0)[1]                           # the gap shrinks from -10 up to the axle's height
        gap = lambda n: tyre.distance(Point(z, math.hypot(*(np.array(tn2xy(t_, n)) - [W, Y0]))))
        if gap(hi) >= NOTCH_GAP: break
        for _ in range(30):
            m = 0.5 * (lo + hi)
            if gap(m) < NOTCH_GAP: hi = m
            else: lo = m
        out.append((z, hi))
    return Polygon([(-z, n) for z, n in out[::-1]] + [(z, n) for z, n in out[1:]] + [(out[-1][0], 90.0), (-out[-1][0], 90.0)]).buffer(0)


# ================================================================ fork: wheel, axle, legs, crown
A_TN = xy2tn(W, Y0)                                               # the axle in (t, n)
LEG_N = (-46.0, 44.0)                                             # the legs' foot on the crown
LEG_SLOT_R = 3.2                                                  # round ends of the legs' nut slots, and rounder nut pockets (the legs' peaks were the pockets' corners)
LEG_SCR = (-28.0, 29.0)                                           # their two screws (n)
LEG_TAB = 0.0
ST_SCR = (16.6, 2.8)          # (4 Dec: they stay; their countersinks reach 0.6 mm into the pin head's Ø25 hole: dfm8 lists it to confirm; no spot keeps all four limits, the best misses by 0.37 mm)
ST_CSK = 16.3          # (4 Dec) their countersinks 16.3 across at the face for DIN 7991 M8 heads (16): ISO 10642's 18.2 reached 1.5 mm into the head hole                                              # the steering pin base's two M8 (z, n). V10 (pin 8.5 from the axis): the spot with the most margin on all three of
                                                                  # their limits, 0.23 mm each: edge of the base disc 9.67 and of the crown's tyre notch 9.67 (need 1.18 d = 9.44), metal
                                                                  # to the pin head's Ø25 hole 3.28 (need 3.0). V9: (16.9, 1.5) with the pin at 10.3 and a Ø26 hole


def leg_boss(r=18.0):
    """the leg's end round the axle: eight flat sides, each r from the axle (V9 final, 3 Dec: the same faceted end as the rear plates' axle bosses; a circle before)"""
    R = r / math.cos(math.radians(22.5)); return Polygon([(A_TN[0] + R * math.cos(math.radians(22.5 + 45.0 * k)), A_TN[1] + R * math.sin(math.radians(22.5 + 45.0 * k))) for k in range(8)])


def leg_geom():
    t0 = T_CR[0]
    g = unary_union([leg_boss(), Polygon([(t0, LEG_N[0]), (t0, LEG_N[1]), (t0 - 22, LEG_N[1] + 1), (t0 - 22, LEG_N[0] + 2)])]).convex_hull
    g = g.intersection(sbox(0, -90, t0, 90))
    # a window for weight: V9's, with R5 corners. (V9 final tried R3 corners like the rails': the left leg then reached only 1.26 of the 1.5 it needs under the side load,
    # its peak at the window's corner by the crown; with R5 it had 1.85. Kept R5.)
    win = Polygon([(A_TN[0] + 30, A_TN[1] + 12), (t0 - 33, 22), (t0 - 33, -24), (A_TN[0] + 30, A_TN[1] - 12)]).buffer(-5).buffer(5, 16)
    return ease_inside(g, 3.0).difference(win)


def make_fork():
    import cad8_rear as REAR
    hf = PT['hubF_W'] / 2
    w = REAR.wheel8(hf, hf - 4.5)
    for k, nm, col, m in (('tyre', 'Front tyre 200 × 50', COL['tyre'], 0.45), ('rim', 'Front rim (part of the Maytech MTMSKW08FBK front wheel: bearings flush, 48 across)', COL['rim'], 0.30), ('bearings', 'Front bearings 6200-2RS × 2', COL['steel'], 0.04)):
        add('f' + k, nm, 'fwheel', 'wheel', w[k].translate(V(W, Y0, 0)), mass=m, color=col, proc='REUSE',
            allow={'tyre': ['frim'], 'rim': ['ftyre', 'fbearings'], 'bearings': ['frim', 'axf', 'axf_s_l', 'axf_s_r', 'axf_spacer']}[k])
    sleeve('axf_spacer', 'Hub spacer tube Ø14 × 30 (in the Maytech wheel, between the bearings)', 'fwheel', (W, Y0, -hf + 9.0), EZ_, 2 * hf - 18.0, 14.0, 10.1, 'hubspacer', allow=['axf', 'fbearings', 'frim'])
    g = leg_geom()
    legs = {}
    for side, sg in (('l', -1.0), ('r', 1.0)):
        z = (-ZG - TL, -ZG) if sg < 0 else (ZG, ZG + TL)
        legs[side] = side_plate('leg_' + side, 'Fork leg, %s (10 mm 6061-T6, cut flat%s)' % (('left', '; countersunk for the axle bolt') if sg < 0 else ('right', '; Ø10.3 axle hole')), g, z, body='steer',
                                color=COL['blue'], file='fork_leg_' + ('left' if sg < 0 else 'right'), allow=['axf'])
    zl, zr = -ZG - TL, ZG + TL                          # the legs' outer faces
    u_, v_ = legs['l'].uv((W, Y0, zl)); legs['l'].csks.append((u_, v_, 10, legs['l'].w((W, Y0, zl)) > TL / 2, REAR.AX_CSK)); legs['l'].hole(u_, v_, 10.3, 'csk10')
    legs['r'].hole3((W, Y0, 0), 10.3, 'pin')
    for side, sg in (('l', -1.0), ('r', 1.0)):
        # (9 Dec) Ø15: the sleeve's face lies on the bearing's inner ring, and SKF allows a 6200 at most Ø15 there (da max; NSK 16), so it keeps off the seal
        sleeve('axf_s_' + side, 'Spacer sleeve M10: Ø15 / Ø10 × 8 (steel, JLCMC ADQC: D 15, d 10, T 8.0)', 'steer', (W, Y0, sg * hf), EZ_ * sg, ZG - hf, 15.0, 10.2, 'sleeve15x8', allow=['axf', 'fbearings', 'leg_' + side])
    # axle (V9: no thread in the leg): countersunk bolt DIN 7991 M10 x 100, 10.9, from the left. Its head is flush with the left leg's outer face: folded, that face is 1.5 mm from the
    # rear right plate. Its straight cylindrical shank (66 mm minimum) carries the bearings; washer and lock nut outside the right leg
    FASTENERS.setdefault('fhcs_M10x100', L.din7991_axle(100)); lx_ = at(W, Y0, zl, (0, 0, -1))
    add('axf', 'Front axle: countersunk bolt DIN 7991 M10 × 100, 10.9, partly threaded (head Ø20: PCBWay countersinks at most 20 across; its smooth shank carries the bearings); washer and lock nut outside the right leg', 'steer', 'axbolt100',
        place(FASTENERS['fhcs_M10x100'], lx_), mat='steel', mass=0.075, color=COL['steel'], proc='BUY', proto='fhcs_M10x100', loc=lx_, allow=['leg_l', 'leg_r', 'fbearings', 'axf_spacer', 'frim', 'axf_s_l', 'axf_s_r'])
    w_ = fastener('washer', 10, loc=at(W, Y0, zr, (0, 0, 1)), body='steer', bom='washerM10', into=['leg_r', 'axf'])
    fastener('nyloc', 10, loc=at(W, Y0, zr + L.DIN125[10][2], (0, 0, 1)), body='steer', bom='nylocM10', into=['leg_r', 'axf', w_.id])
    assert 100.0 - (zr + L.DIN125[10][2] + L.DIN985[10][1] - zl) >= 1.5, 'front axle: too short past its nut'
    pin_hole('axf', 10.0, (W, Y0, zl), (0, 0, 1), zr - zl, {'leg_l': 'csk', 'leg_r': 'pin'}); HOLES[-1]['sk'] = 'axle_f'
    # crown: it bolts to the bearing's OUTER ring (6 screws fit outside and between the legs; on the inner ring only 3 would)
    cg = Point(0, 0).buffer(60.0, 128).intersection(sbox(-70, -56.0, 70, 46.0))
    wide = sbox(-NOTCH[0], NOTCH[1], NOTCH[0], 90.0).buffer(-NOTCH[2], quad_segs=32).buffer(NOTCH[2], quad_segs=32)
    cg = cg.difference(unary_union([tyre_notch(t_) for t_ in (T_CR[0], T_CR[0] + 4.0, T_CR[1]) if math.hypot(*(np.array(tn2xy(t_, xy2tn(W, Y0)[1])) - [W, Y0])) < 100.3 + NOTCH_GAP] + [wide]).buffer(0.01)).buffer(-3).buffer(3, 16)
    cg = cg.buffer(6.0, quad_segs=32).buffer(-6.0, quad_segs=32).intersection(cg.buffer(0.35))          # (no sharp inside corners in the notch)
    if cg.geom_type != 'Polygon': cg = max(cg.geoms, key=lambda q: q.area)
    cr = cross_plate('crown', 'Fork crown (8 mm 6061-T6, cut flat; 6 countersinks M8: 4 for the legs, 2 for the pin base; 6 M5 threads for the bearing\'s outer ring): carries both legs, bolts to the bearing\'s outer ring; notched for the tyre',          # (10 Dec, order review made-parts:F8 / ORDER handoff: the counts its drawing gives)
                     cg, T_CR, body='steer', color=COL['blue'], file='fork_crown')
    for side, sg in (('l', -1.0), ('r', 1.0)):
        zc = sg * (ZG + TL / 2)
        for n in LEG_SCR: tee(cr, legs[side], ptz(T_CR[0], n, zc), UV, 8, 30, 'steer', csk_=True, end_r=LEG_SLOT_R); HOLES[-1]['sk'] = 'leg'
        tab(cr, legs[side], ptz(T_CR[0], LEG_TAB, zc), UV, 16.0)
    # steering bearing
    sg_ = ring(59.0, 47.0).intersection(cg.buffer(0.5)).buffer(-1.0).buffer(1.0, 16)                   # only where the crown is: the tyre needs the room above it
    assert sg_.geom_type == 'Polygon'
    s1 = cross_plate('sp_out', 'Spacer, outer (1.5 mm mild steel, open ring Ø118 / Ø94, 6 holes): between the crown and the bearing\'s outer ring', sg_, T_S1, body='steer',
                     mat='st235', file='spacer_ring_outer', color=COL['steel'])
    s2 = cross_plate('sp_in', 'Spacer ring, inner (1.5 mm mild steel, Ø76 / Ø56, 8 holes): between the bearing\'s inner ring and the carriage\'s front plate', ring(38.0, 28.0), T_S2, body='car',
                     mat='st235', file='spacer_ring_inner', color=COL['steel'])
    bi = acyl(*T_B, BRG['Di'] / 2 + 7.0, BRG['d'] / 2); bo = acyl(*T_B, BRG['D'] / 2, BRG['Di'] / 2 + 7.5)
    inner, outer = [], []
    for k in range(8):
        a = math.radians(45.0 * k + 22.5)
        inner.append((BRG['pi'] / 2 * math.sin(a), BRG['pi'] / 2 * math.cos(a))); outer.append((BRG['po'] / 2 * math.sin(a), BRG['po'] / 2 * math.cos(a)))          # (z, n)
    for (z, n) in inner:
        bi = bi.cut(cyl(TAP[5] / 2, tuple(ptz(T_B[0] - 1, n, z)), tuple(ptz(T_B[1] + 1, n, z)))); s2.hole(z, n, 5.5)
    for (z, n) in outer:                                # the counterbores face the carriage
        bo = bo.cut(cyl(2.75, tuple(ptz(T_B[0] - 1, n, z)), tuple(ptz(T_B[1] + 1, n, z)))).cut(cyl(4.75, tuple(ptz(T_B[1] - 5.4, n, z)), tuple(ptz(T_B[1] + 1, n, z))))
    add('brg_o', 'Crossed-roller ring RU85 UU CC0 (55 × 120 × 15): outer ring', 'steer', 'RU85', bo, mat='steel', mass=0.57, color=COL['stl'], proc='BUY', allow=['brg_i'])
    add('brg_i', 'Crossed-roller ring RU85 UU CC0 (55 × 120 × 15): inner ring', 'car', 'RU85', bi, mat='steel', mass=0.45, color=COL['steel'], proc='BUY', allow=['brg_o'])
    crp = cr.flat(); n_o = 0
    # outer ring -> crown: M5 x 20 12.9 from the counterbores into M5 threads in the crown, wherever it has metal round them. V9 final (4 Dec): threads instead of
    # flange nuts (8 mm crown = 1.6 d; tap drill 4.2 >= 0.5 t). 9.6 of ring + 1.5 of spacer: all 8 mm of thread, the tip 0.9 mm past the crown's front. 7 N·m (8 would strip it: screws8)
    for (z, n) in outer:
        if crp.contains(Point(z, n).buffer(2.75 + 4.2)) and min(abs(abs(z) - (ZG + TL)), abs(abs(z) - ZG)) > 5.9 + 0.3:
            n_o += 1; cr.hole(z, n, TAP[5], 'tap5'); s1.hole(z, n, 5.5)
            fastener('shcs', 5, 20, loc=at(*ptz(T_B[1] - 5.4, n, z), tuple(UV)), body='steer', into=['crown', 'sp_out', 'brg_o'], holes={'crown': 'tap'}); HOLES[-1].update(sk='brg_o', fea={'plug:brg': 'clr'})
    assert n_o == 6, 'only %d of the bearing\'s outer screws fit the crown' % n_o
    # the steering pin: a piece of the bars' Ø20 shaft on a base disc behind the crown, inside the bearing. At full lock the centring spring pushes it with 1.5 kN, 39 mm from the
    # crown: the disc brings its clamped foot 8 mm closer. V9: the disc (8 mm, was 10) has no threads: its two countersunk M8 from the crown's front end in a washer and a thin hardened nut
    # (V9, 2 Dec: an ordinary hex nut ISO 4032 class 10, 6.8 mm, thread locker; a thin class 05 nut is not sold in ones) behind it, in the 10 mm before the carriage's front plate
    # (a pressed-in nut's 12.65 mm face is too small for this preload on aluminium). The M8 x 25 ends 0.6 mm past it.
    # The pin takes an M12 10.9 button head (V8: M10 12.9): at 65 deg the stop pushes the pin harder
    pz, pn = 0.0, -YK['r']; tb = YK['pin_t'][0]          # (V9: the disc is 8 mm: 213 to 221)
    base = cross_plate('st_base', 'Steering pin base (%g mm 6061-T6, cut flat): behind the crown, inside the bearing' % (tb - T_CR[1]), Point(0, 0).buffer(26.5, 96), (T_CR[1], tb), body='steer',          # (10 Dec, fasteners:F15 a: it said 10 mm; the disc is 8)
                       color=COL['blue'], file='steering_pin_base')
    cr.hole(pz, pn, 22.0, 'head'); base.hole(pz, pn, 10.5)
    for sz in (-1.0, 1.0):
        q = ptz(T_CR[0], ST_SCR[1], sz * ST_SCR[0]); qb = np.asarray(ptz(tb, ST_SCR[1], sz * ST_SCR[0])); cr.csk3(q, 8, face_diameter=ST_CSK); base.hole3(q, CLR[8])          # (4 Dec: DIN 7991 heads, 16 across)
        sb_ = fastener('fhcs', 8, 25, loc=at(*q, tuple(-UV)), body='steer', into=['crown', 'st_base'], holes={'crown': 'csk', 'st_base': 'clr'}); HOLES[-1].update(sk='st_base', k_e=1.18, nut=True, lig_min=3.0, nut_past_min=0.55)
        # (nut_past_min, 10 Dec: check8_holes asks the screw's full thread past the nut, 0.97 mm for M8; this M8 x 25 ends 0.6 past its full class 10 nut, so the last 0.2 mm of the nut's
        #  6.8 mm of thread meets the screw's end chamfer: the nut runs at about half its proof load (rules_check, class 8 taken) and an M8 x 30 would reach the carriage's front plate, 1 mm behind the tip)
        # (lig_min: 3.28 mm of the 8 mm crown between this countersink and the 25 mm hole round the pin's M12 head and its 24 mm hardened washer; a 20 mm washer would leave 287 MPa under it.
        #  The crown is in the stress runs)
        wb_ = fastener('washer', 8, loc=at(*qb, tuple(UV)), body='steer', bom='washerM8', into=['st_base', sb_.id])
        q2 = qb + UV * L.DIN125[8][2]
        fastener('hnut', 8, loc=at(*q2, tuple(UV)), body='steer', bom='hnutM8', into=['st_base', sb_.id, wb_.id])          # thread locker
    cr.holes = [h for h in cr.holes if h[3] != 'head']; cr.hole(pz, pn, 25.0, 'head');          # (V10: 25, was 26: the Ø24 washer keeps 0.5 mm all round)
    base.holes = [h for h in base.holes if abs(h[2] - 10.5) > 1e-6]; base.hole(pz, pn, 13.0)
    ws = sleeve('st_pw', 'Hardened washer M12 (ISO 7089, 13 × 24 × 2.5, 300 HV)', 'steer', ptz(T_CR[1], pn, pz), -UV, 2.5, 24.0, 13.0, 'washerM12h')
    ps_ = fastener('hbolt', 12, 30, loc=at(*ptz(T_CR[1] - 2.5, pn, pz), tuple(-UV)), body='steer', into=['st_base', 'st_pin', ws.id], holes={'st_base': 'clr'}); HOLES[-1].update(nut=True, sk='st_pin', k_e=1.3)
    sleeve('st_pin', 'Steering pin: Ø20 g6 × %.0f, hardened and ground, M12 × 24 thread in one end (JLCMC BACD-M1G1-P-D20-L34-M12: tapped 2 × M deep; the M12 × 30 bolt goes 19.5 mm in)' % (YK['pin_t'][1] - tb), 'steer', ptz(tb, pn, pz), UV, YK['pin_t'][1] - tb,
           YK['pin'], 0.0, 'pin20', allow=[ps_.id], tap=(12, 24.0, 1))
    return dict(inner=inner, outer=outer)


# ================================================================ carriage
def web_geom():
    """side plate in (t, n)"""
    t0, (a1, b1), (a2, b2) = T_P0[1], xy2tn(*S1), xy2tn(*S2)
    body = Polygon([(t0, -55.0), (t0 + 10.0, -59.5), (T_RIB[1], -59.5), (T_RIB[1], 56.0), (t0, 56.0)])
    top = Polygon([(t0, 30.0), (t0, 53.5), (a1 - 12.0, b1 - 13.0), (a1 + 17.0, b1 - 1.0), (STOP['t'] + 4.0, b1 + 1.0), (BACK_T, 67.5), (BACK_T, 42.0), (275.4, 28.0), (275.4, SHELF_N), (T_RIB[1] - 5.0, SHELF_N)])          # (the lock bar's nuts, n 13 to 28, stick 3 mm out of its faces: 1 mm free)
    arm = unary_union([Point(a2, b2).buffer(R_RING2, 64), Polygon([(t0 + 14, -60.0), (t0 + 14, 3.0), (t0 + 32, 3.5), (t0 + 36, -56.0)])]).convex_hull
    shelf = unary_union([unary_union([Point(a2, b2).buffer(R_RING2, 64), Point(290.0, SHELF_N).buffer(0.01), Point(290.0, -10.0).buffer(0.01)]).convex_hull,
                         Polygon([(T_RIB[1] - 10.0, -40.0), (T_RIB[1] - 10.0, SHELF_N), (290.2, SHELF_N), (300.0, -10.0)])])          # under the lock bar: the latch's sides push on it
    g = unary_union([body, top, Point(a1, b1).buffer(R_RING1, 64), arm, shelf]).difference(sbox(0, -200, t0, 53.8)).difference(Polygon([(275.4, SHELF_N), (289.0, SHELF_N), (289.0, 47.5), (BACK_T, 47.5), (BACK_T, 42.0), (275.4, 28.0)]))
    assert g.intersection(unary_union([sbox(275.7, SHELF_N + 0.1, 288.0, 28.0), sbox(BACK_T + 0.1, 28.0, 288.0, LOCK_N[1] + 1.0)])).area < 1e-6, 'the side plate reaches into the lock bar\'s way'          # (3.1 mm under the bar, 1.5 in front of it)
    g = g.buffer(-2.0).buffer(2.0, 16)
    if g.geom_type != 'Polygon': g = max(g.geoms, key=lambda q: q.area)
    g = unary_union([g, sbox(t0 - FOOT['l'], FOOT['n'], t0 + 2.0, b1 - 10.0)]); g = ease_inside(g, 3.0)
    g = g.difference(sbox(t0 - 30.0, 20.0, t0, FOOT['n'])).difference(Point(t0, FOOT['n']).buffer(FOOT['r'], 32))          # the foot lies flat on the front plate's top edge
    # bush holes; the yoke's slot; the steering pin's notch in front of it
    yh = YK['e_h'] / 2 + YK['arm'] + 0.4; tn0, tn1 = YK['t'][0] - 0.4, YK['t'][1] + 0.4
    cut = unary_union([sbox(tn0, YK['n'] - yh, tn1, YK['n'] + yh), sbox(t0 - 5.0, -YK['r'] - YK['pin'] / 2 - 0.7, tn0 + 1.0, -YK['r'] * math.cos(math.radians(DES['DELTA_MAX'] + 1.0)) + YK['pin'] / 2 + 0.7)])
    cut = cut.buffer(-0.8).buffer(0.8, 16); r_, rb, nb = YOKE_RELIEF, YOKE_RELIEF_B, YK['n'] - yh          # its two back corners get round cut-outs that pass through the corner (the yoke needs its full
    cut = unary_union([cut, Point(tn1 - r_ / math.sqrt(2.0), YK['n'] + yh - r_ / math.sqrt(2.0)).buffer(r_, 32)])          # width); the lower one only bulges sideways: the slot's bottom stays flat (YOKE_RELIEF_B)
    cut = unary_union([cut, Point(tn1, nb + rb).buffer(rb, 64), sbox(tn1 - 1.5, nb, tn1, nb + 1.5)])
    return g.difference(unary_union([cut, Point(a1, b1).buffer(BUSH['hole'] / 2, 64), Point(a2, b2).buffer(BUSH['hole'] / 2, 64)]))


WEB_SLOT_R = 2.4                                                 # the upper slots' blind ends: in the worst stance (LC4) their corners read 266 MPa at the laser's 0.8 mm, 160 at 2.4 (251 allowed), and
                                                                  # 201 to 214 at 3.2 to 4.4, where the peak moves to the nut pocket's rear corner (2D model, 1 Dec): that one (258 with R0.8) gets R1.6 (cad8_base.POCKET_R).
                                                                  # The slot gets 0.6 mm deeper for its end, the pocket 0.4 mm
BACK_T = 278.2                                                   # the side plates' back edge behind the upper screw slot's end (the automatic V8 has the crank there). 1 Dec: 276.0 left a 13.3 mm neck, and in the
                                                                  # 3 g bump the load could only grow 1.47 times (222 MPa, 40 of it hidden by the screw's squeeze). Now 15.5 mm, with a long ramp (a step would be
                                                                  # a new weak corner): 189 -> 157 MPa in a fine 2D model that puts the peak where the 3D run has it (2.9 kN on the foot)
YOKE_RELIEF_B = 2.0                                              # the lower corner (1 Dec): a circle that only bulges sideways. The front plate pulls the lower screw's block away in LC2 (2.6 kN), across the bridge
                                                                  # between this corner and the nut's pocket: 220 MPa, partly hidden by the screw's squeeze (44 the other way), so the load could only grow 1.46
                                                                  # times. The old round cut-out (45 degrees, R2.6) bulged into that bridge (2.4 mm; 3.15 now). Fine 2D model (234 MPa, as the 3D run): 132 with
                                                                  # this one, 283 and 376 with a bigger R3.2 or R4 at 45 degrees; beside the rib's tab slot 165 (156 before; 184 with R3.2 sideways)
YOKE_RELIEF = 2.6                                                 # (30 Nov, night: the slot's lower back corner, R0.8, stood at 1.43 for 1.5 in LC2; with 2.0 at 1.495, 1 Dec)
# The side plates' foot sits on the front plate's top edge (30 Nov, night). Without it the top bar's push (3.3 kN in LC1, down and forward) had to go round the end of the upper front-plate
# screw's slot: a 13.8 mm neck, 0.64 of the 1.5 it needs, and the plates slid 0.36 mm on each other (friction would have to hold 2.7 kN, the screw holds 0.8). Now it goes straight
# down: a 2D model with the 3D run's forces says 175 MPa at the slot (537 without it), 2.9 kN on the foot, no sliding. It must touch: with 0.15 mm of gap 253 MPa, with 0.30 mm 371.
# BUILD STEP: push the side plates down onto the front plate while tightening its screws. The tab's slot is longer than the others', so that the foot always touches first.
FOOT = dict(n=53.4, l=9.5, r=1.6)                                 # its face (n: the front plate's top edge), length, relief in its corner
P0_TEE = (-44.9, 37.5)                                            # P0 -> web screws (n) and the tab between them
P0_TAB = (21.0,)
P0_R = 42.0                                                       # P0 round the bearing's inner ring
P0_L = 7.3                                                        # P0 reaches this far past the left web: 12.3 mm (1.5 d) of metal beside its M8 screws
RIB_N = (-58.2, 57.0)
RIB_TEE = (-48.2, 47.0)                                           # 4.5 mm of metal at the top in the side plates between these holes (Ø6.4) and the front plate's nut cut-outs, 2.6 at the bottom (hardly
                                                                  # loaded). 30 Nov: 2.6 at the top too, 4.2 mm between the two screws, read 422 MPa in LC1: the right bar's load passes there
RIB_TAB = (-27.0,)


def make_carriage(J):
    zl, zr = WEB_L, WEB_R; g = web_geom()
    webs = {}
    for side, z in (('l', zl), ('r', zr)):
        webs[side] = side_plate('web_' + side, 'Carriage side plate (10 mm 6061-T6, cut flat; left and right the same): 2 bronze bushes, the yoke\'s slot', g, z, body='car',
                                color=COL['arm'], file='carriage_web', bom='web')
    # front plate
    top_w = FOOT['n']
    n_b = -55.0
    zp = zl[0] - P0_L; ch = 8.0                                      # its lower left corner is cut off: first thing near the ground in a left lean
    p0 = unary_union([Point(0, 0).buffer(P0_R, 96), Polygon([(zp, n_b + ch), (zp + ch, n_b), (2.0, n_b), (2.0, top_w), (zp, top_w)])])
    p0 = unary_union([p0, Polygon([(0.0, n_b), (6.0, n_b), (34.0, -27.0), (34.0, 24.0), (6.0, top_w), (0.0, top_w)])])
    # the steering pin's slot: its ends stop the steering (65 degrees in V9)
    th = np.radians(np.linspace(-DES['DELTA_MAX'], DES['DELTA_MAX'], 40)); arc = LineString([(YK['r'] * math.sin(a), -YK['r'] * math.cos(a)) for a in th]).buffer(YK['pin'] / 2 + 0.25, 32)
    pl = cross_plate('P0', 'Carriage front plate (10 mm 6061-T6, cut flat; 4 countersinks M8 for the webs, 1 countersink M5 for the bearing\'s inner ring): the bearing\'s inner ring bolts to it; the ends of its curved slot stop the steering at ±%.0f°' % DES['DELTA_MAX'],          # (10 Dec: it said ±45°)
                     ease_inside(p0.buffer(-4).buffer(4, 16), 3.0).difference(arc), T_P0, body='car', color=COL['anod'], file='carriage_front_plate', allow=['st_pin'])
    for side in 'lr':
        zc = 0.5 * sum(WEB_L if side == 'l' else WEB_R)
        for n in P0_TEE:
            tee(pl, webs[side], ptz(T_P0[1], n, zc), -UV, 8, 30, 'car', csk_=True, end_r=WEB_SLOT_R if n > 0 else None); HOLES[-1]['sk'] = 'web'          # (the lower slot hardly carries anything, and only 2.6 mm stand between it and the rib's screw hole)
            if n < 0: HOLES[-1]['k_e'] = 1.25          # 10.1 mm to the plate's lower edge (1.26 d): this screw only pulls along its axis, the tab takes the rest; lower down the folded board would touch, higher up the yoke's slot is in the way
        for n in P0_TAB: tab(pl, webs[side], ptz(T_P0[1], n, zc), -UV, 12.0, along=0.45)          # 0.25 more up and down: the foot touches first
    k_ = 0
    for (z, n) in J['inner']:                           # P0 -> inner ring: M5 x 20 12.9 from behind, except where the right web is in the way
        if WEB_R[0] - 4.8 < z < WEB_R[1] + 4.8: continue
        k_ += 1; by_spring = z < 0 and n < 0                          # the spring passes close behind this one: countersunk
        if by_spring: pl.csk3(ptz(T_P0[1], n, z), 5)
        else: pl.hole(z, n, 5.5)
        if by_spring: fastener('fhcs', 5, 20, loc=at(*ptz(T_P0[1], n, z), tuple(UV)), body='car', into=['P0', 'sp_in', 'brg_i'], holes={'P0': 'csk', 'brg_i': 'buy'}); HOLES[-1].update(sk='brg_c', fea={'plug:brg': 'tap'})
        else:                                           # on hardened washers: the heads alone would press into the plate
            wi = fastener('washer', 5, loc=at(*ptz(T_P0[1], n, z), tuple(UV)), body='car', bom='washerM5h', into=['P0'])
            fastener('shcs', 5, 20, loc=at(*ptz(T_P0[1] + 1.0, n, z), tuple(UV)), body='car', into=['P0', 'sp_in', 'brg_i', wi.id], holes={'P0': 'clr', 'brg_i': 'buy'}); HOLES[-1].update(sk='brg_i', fea={'plug:brg': 'tap'})
    assert k_ == 6, 'only %d of the bearing\'s inner screws can be reached' % k_
    rib = cross_plate('rib', 'Carriage rib (8 mm 6061-T6, cut flat; no threads: T-slots for its nuts): between the side plates; the printed filler is screwed to it', sbox(zl[1], RIB_N[0], zr[0], RIB_N[1]), T_RIB, body='car',
                      color=COL['arm'], file='carriage_rib')
    # (9 Dec, the guide) the bearing's inner screws whose axes cross the rib: a hex bit reaches them through Ø8 holes in it. No other way: the side plates take the front
    #    plate's slots along the screw axis but the rib's tabs sideways, so the rib is always in before the bearing goes on, 16.5 mm from a cap screw's head (a 4 mm key needs 23)
    #    The countersunk one (by the spring) is 20 long overall, less than the 22.5 between the front plate and the rib: it goes in sideways from above, then along
    #    its axis, and its 3 mm key reaches it through Ø6.5 (the filler's tab slot leaves 2.9 mm of metal beside it; Ø8 left 2.2, under our 2.5). The cap screw is
    #    25 long overall: it can only come in through the rib, so its hole is Ø9 (ISO 4762 M5 head 8.5 at most); its washer goes in sideways first
    acc = [(z, n) for (z, n) in J['inner'] if not WEB_R[0] - 4.8 < z < WEB_R[1] + 4.8 and rib.geom.contains(Point(z, n).buffer(4.5))]
    assert len(acc) == 2, 'the rib covers %d of the inner screws, not 2' % len(acc)
    for z, n in acc: rib.hole(z, n, 6.5 if (z < 0 and n < 0) else 9.0, 'access')
    tc = 0.5 * sum(T_RIB)
    for side, zf, out in (('l', zl[1], -1.0), ('r', zr[0], 1.0)):
        for n in RIB_TEE:
            tee_bh(webs[side], rib, ptz(tc, n, zf), EZ_ * out, 6, 25, 'car', hole=6.4); HOLES[-1].update(sk='rib', k_e=0.95)          # 5.8 mm to the front plate's nut cut-out (2.6 mm of metal), 8 mm or more to the outline: it only clamps the rib between the plates
        for n in RIB_TAB: tab(webs[side], rib, ptz(tc, n, zf), EZ_ * out, 12.0)
    # bars and bushes
    for k, q in ((1, S1), (2, S2)):
        sleeve('bar_%d' % k, 'Bar Ø20 g6 or h6 × %.0f, hardened and ground, an M10 thread at least 20 deep in both ends (the bolt goes 20 mm in; JLCMC or Misumi, cut to length)' % BAR['L'],          # (10 Dec, hardware:F12: as its order line)
               'front', (q[0], q[1], -BAR['L'] / 2), EZ_, BAR['L'], BAR['d'], 0.0, 'bar20', allow=['bush_%d%s' % (k, s) for s in 'lr'], tap=(10, BAR['tap'], 2))
        for side, sg, rl in MID.both('front'):
            rl.hole(q[0], q[1], 10.5, 'clr10')
            sh_ = sleeve('bsh_%d%s' % (k, side), 'Hardened washer DIN 6340 M10 (%.1f × %.0f × %.0f, 350 HV), between the bar\'s end and its rail' % (10.5, BAR['sh_D'], BAR['sh']), 'front', (q[0], q[1], sg * (ZR0 - BAR['sh'])), (0, 0, sg), BAR['sh'],
                         BAR['sh_D'], 10.5, 'washer6340', allow=['bar_%d' % k, rl.id])
            w_ = sleeve('bar_w_%d%s' % (k, side), 'Hardened washer DIN 6340 M10 (%.1f × %.0f × %.0f, 350 HV)' % (10.5, BAR['w_D'], BAR['w_t']), 'front', (q[0], q[1], sg * ZR1), (0, 0, sg), BAR['w_t'], BAR['w_D'], 10.5, 'washer6340', allow=[rl.id])
            fastener('hbolt', 10, 35, loc=at(q[0], q[1], sg * (ZR1 + BAR['w_t']), (0, 0, sg)), body='front', into=[rl.id, sh_.id, 'bar_%d' % k, w_.id], holes={rl.id: 'clr'}); HOLES[-1].update(nut=True, sk='bar', fea={'bar_%d' % k: 'tap', 'plug:bsh_%d%s' % (k, side): 'wsh'})
            if k == 2: HOLES[-1]['k_e'] = 1.2            # 12.3 mm to the rail's bottom edge: its end only presses on the rail and holds 1.9 kN by friction (3.5 kN); the edge would hold 30 kN
        tx = unit(np.array([0.899, 0.438, 0.0])) if k == 2 else np.array([1.0, 0.0, 0.0])       # the covers' screws lie along the deck there
        for side, (za, zb), inn in (('l', zl, 1.0), ('r', zr, -1.0)):
            web = webs[side]; zi, zo = (zb, za) if inn > 0 else (za, zb)
            B_ = BUSH
            if side == 'r':
                sleeve('bush_ring_%d' % k, 'Shim ring DIN 988 26 × %.0f × %.0f, behind the right bush\'s flange' % (B_['ring_D'], B_['ring']), 'car', (q[0], q[1], zi), (0, 0, inn), B_['ring'], B_['ring_D'], B_['D'] + 0.1, 'shim988_26x2.0',
                       allow=['bush_%d%s' % (k, side), web.id]); zi = zi + inn * B_['ring']
            sh = cyl(B_['D'] / 2, (q[0], q[1], zi), (q[0], q[1], zi - inn * (B_['L'] - B_['f']))).fuse(cyl(B_['F'] / 2, (q[0], q[1], zi), (q[0], q[1], zi + inn * B_['f'])))
            sh = sh.cut(cyl(B_['d'] / 2 + 0.02, (q[0], q[1], zi - inn * 30), (q[0], q[1], zi + inn * 30)))
            bid = 'bush_%d%s' % (k, side)
            add(bid, 'Shouldered oil-free bush, high-strength brass with solid lubricant, 20 × 24 × 15, shoulder Ø32 × 3 (JLCMC BWYH-E-d20-L15 = MISUMI MPFZU20-15), bonded into its Ø24.3 hole with LOCTITE 660', 'car', 'bush20', sh, mat='steel', mass=0.026, color=COL['brass'], proc='BUY', allow=['bar_%d' % k])
        # the bushes' flanges stop them moving outwards; this tube between the two flanges stops them moving inwards
        if k == 2: continue          # (on bar 2 the printed filler does that: cad8_latch.make_filler)
        ga, gb = zl[1] + BUSH['f'] + TUBE['play'] / 2, zr[0] - BUSH['ring'] - BUSH['f'] - TUBE['play'] / 2
        tb_ = cyl(TUBE['D'] / 2, (q[0], q[1], ga), (q[0], q[1], gb)).cut(cyl(TUBE['d'] / 2, (q[0], q[1], ga - 1), (q[0], q[1], gb + 1)))
        add('bar_tube_%d' % k, 'Bush spacer tube (3D-printed PA12, Ø%.0f / Ø%.1f × %.1f): keeps the two bushes on bar 1 in their plates. Carries no riding load' % (TUBE['D'], TUBE['d'], gb - ga),
            'car', 'bartube', tb_, mat='pa12', mass=0.013, color=COL['print'], file='bush_spacer_tube', proc='PRINT', allow=['bar_%d' % k])
    # the stops: flange nuts on an M6 through each side plate (the same hole in both). The last nut's flange faces the rail
    for side in 'lr': webs[side].hole(STOP['t'], STOP['n'], CLR[6], 'clr6')
    for side, z_out, z_in, sg, cnt, Ls in (('l', zl[0], zl[1], -1.0, STOP['home'], 20), ('r', zr[1], zr[0], 1.0, STOP['out'], 16)):
        q = lambda z: ptz(STOP['t'], STOP['n'], z); nuts = []
        for i in range(cnt):
            last = i == cnt - 1 and cnt > 1; z0 = z_out + sg * STOP['m'] * (i + (1 if last else 0))          # (the last of two is turned round: its flange outside)
            nuts.append(fastener('fnut', 6, loc=at(*q(z0), (0, 0, -sg if last else sg)), body='car', bom='fnutM6', into=['web_' + side] + nuts).id)
        sc = fastener('bhcs', 6, Ls, loc=at(*q(z_in), (0, 0, -sg)), body='car', into=['web_' + side] + nuts, holes={'web_' + side: 'clr'}); HOLES[-1].update(sk='stop', nut=True)
        for i_ in nuts[-1:] + [sc.id]: get(i_).allow.append('rail_f' + side)          # (the stop touches its rail: 0.1 mm of overlap as drawn at 86 mm)
    return webs, pl, rib


def tee_bh(A, B, p, out, d, Ls, body, hole=None):
    """tee() with a button head straight on the plate (no washer): for faces that pass close to a rail"""
    p, out = np.asarray(p, float), unit(out)
    s_, dc, m_, c_ = L.ISO4161[d]; reach = Ls - A.t; seat = reach - m_ - 1.0
    assert seat >= SEAT_MIN[d] - 1e-9, 'tee %s-%s: seat %.1f' % (A.id, B.id, seat)
    e = unit(np.cross(B.ew, out)); T = TEE
    g = unary_union([sbox(-(d + T['wc']) / 2, -2.0, (d + T['wc']) / 2, reach + T['end']), sbox(-(dc + T['wf']) / 2, seat, (dc + T['wf']) / 2, seat + c_ + T['cf']),
                     sbox(-(s_ + T['ws']) / 2, seat, (s_ + T['ws']) / 2, seat + m_ + T['hx'])])
    g = g.buffer(-T['r'], join_style=1, quad_segs=16).buffer(T['r'], join_style=1, quad_segs=16)
    g = unary_union([g, sbox(-(d + T['wc']) / 2, -2.0, (d + T['wc']) / 2, seat)])
    e2, o2, p2 = B.d2(e), B.d2(out), np.array(B.uv(p))
    B.cut(Polygon([tuple(p2 + e2 * a - o2 * h) for a, h in list(g.exterior.coords)[:-1]]).buffer(0))
    face = p + out * A.t; A.hole3(p, hole or CLR[d])
    nut = fastener('fnut', d, loc=at(*(p - out * seat), tuple(-out), up=tuple(np.cross(e, -out))), body=body, bom='fnutM%d' % d, into=[B.id])
    scr = fastener('bhcs', d, Ls, loc=at(*face, tuple(out)), body=body, into=[A.id, B.id, nut.id], holes={A.id: 'clr', B.id: 'tee'})
    HOLES[-1].update(tee=dict(seat=seat, nut=nut.id))
    TEES.append(dict(A=A.id, B=B.id, p=p.tolist(), out=out.tolist(), e=e.tolist(), d=d, L=Ls, seat=seat, screw=scr.id, nut=nut.id, csk=False))
    return scr


# ================================================================ steering spring
def make_spring():
    y = YK; zi_l, zi_r = WEB_L[1], WEB_R[0]; D_w = zi_r - zi_l; n0 = y['n']; hw, hs = y['e_h'] / 2, SPR['D'] / 2 + 0.4
    assert abs(D_w - 2 * y['e_t'] - (SPR['L0'] - SPR['pre'])) < 1e-6, 'the webs are %.2f apart: the spring would be squeezed %.2f' % (D_w, SPR['L0'] - (D_w - 2 * y['e_t']))
    mv = y['r'] * math.sin(math.radians(DES['DELTA_MAX'])) + 1.0
    za, zb = zi_l - y['gap'], zi_r + y['gap']
    end = y['e_t'] + mv + 1.0                                   # the window's wide ends: the end plates sit and move here
    win = unary_union([sbox(za, n0 - hs, zb, n0 + hs), sbox(za, n0 - hw - 0.3, za + end, n0 + hw + 0.3), sbox(zb - end, n0 - hw - 0.3, zb, n0 + hw + 0.3)]).buffer(-0.8).buffer(0.8, 16)
    out = sbox(za - y['wall_l'], n0 - hw - 0.3 - y['arm'] + 0.3, y['slot'] / 2 + y['wall_r'], n0 + hw + 0.3 + y['arm'] - 0.3)
    sl = LineString([(0.0, -y['r'] - 0.3), (0.0, -y['r'] * math.cos(math.radians(DES['DELTA_MAX'] + 1.0)) + 0.3)]).buffer(y['slot'] / 2, 32)
    # (6 Dec, design to cost: two identical 4 mm halves, stacked, instead of one 8 mm plate: the webs' 8.8 mm slots hold them together, no screw. They are cut with the two 4 mm end
    #  plates on one steel panel (study/panels8.py). Same outline, mass and pin engagement: the pin's tip (t 255) is 3 mm into the rear half. Not in the stress runs)
    tm = 0.5 * sum(y['t'])
    for k, tt in enumerate(((y['t'][0], tm), (tm, y['t'][1]))):
        cross_plate(('yoke', 'yoke_2')[k], 'Steering yoke, %s half (4 mm mild steel, cut flat; 2 the same, stacked in the carriage side plates\' slots): the crown\'s pin moves them sideways; they squeeze the spring either way'
                    % ('front', 'rear')[k], out.buffer(-2).buffer(2, 16).difference(win).difference(sl), tt, body='yoke', mat='st235', color=COL['stl'], file='steering_yoke',
                    allow=['st_pin', 'espr_l', 'espr_r', 'web_l', 'web_r', ('yoke_2', 'yoke')[k]])
    tc = 0.5 * sum(y['t'])
    for nm, z0 in (('espr_l', zi_l), ('espr_r', zi_r - y['e_t'])):
        Plate(nm, 'Spring end plate %.0f × %.0f × %.0f (mild steel, cut flat; 2 the same)' % (y['e_w'], y['e_h'], y['e_t']), nm, sbox(-y['e_w'] / 2, -y['e_h'] / 2, y['e_w'] / 2, y['e_h'] / 2).buffer(-1).buffer(1, 8).difference(Point(0, 0).buffer(4.0, 24)),
              ptz(tc, n0, z0 + y['e_t']), UV, NV, y['e_t'], mat='st235', color=COL['steel'], file='spring_end_plate', bom='espr', allow=['yoke', 'yoke_2', 'dspring', 'web_l', 'web_r'])
    z0, z1 = zi_l + y['e_t'], zi_r - y['e_t']
    c = ptz(tc, n0, 0.0)
    coils = 7; sp = None
    body = cyl(SPR['D'] / 2 - 0.2, (c[0], c[1], z0), (c[0], c[1], z1)).cut(cyl(5.2, (c[0], c[1], z0 - 1), (c[0], c[1], z1 + 1)))
    add('dspring', 'Die spring ISO 10243 20 × 10 × 44: red (riders up to %.0f kg) or yellow (heavier); centres the steering both ways (drawn: the yellow one)' % DES['SPLIT_KG'], 'car', 'diespring', body, mat='steel', mass=0.06, color=COL['yellow'], proc='BUY',
        allow=['espr_l', 'espr_r', 'yoke', 'yoke_2', 'st_pin'])          # (drawn unsqueezed: at full left lock its end moves 9.2 mm away with its end plate, which stays 3.5 mm of yoke from the pin)


def make_front():
    J = make_fork()
    make_carriage(J)
    make_spring()
    return J
