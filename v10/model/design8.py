"""design8.py — V8: every governing dimension derived from requirements, then handed to the CAD (cad8.py).

Frame: X forward, Y up, Z to the rider's right; ground y = 0; rear axle x = 0; mm, N, s.
Run: python design8.py  ->  ../out/design.json (values + the derivation of each one, shown on the page).

V8 against V7 (28-30 Nov 2026; docs/RULES.md, docs/V8.md): nothing milled or turned, every cut part from one worldwide shop (PCBWay), 6061-T6 up to 10 mm
instead of 7075, screws only; both wheels held on both sides; the front wheel slides aside by itself as the board closes; one frame for two kits.
"""
import math, json, os, sys
import numpy as np

D2R = math.pi / 180
g = 9.81
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'out')
LOG = []


def rec(group, name, eq, val, unit='', note='', check=None):
    LOG.append(dict(group=group, name=name, eq=eq, val=val, unit=unit, note=note, check=check))
    return val


# ============================================================== 0. requirements + the bought parts (measured 26-27 Nov)
REQ = dict(rider_kg=130.0, board_kg=22.5, g_bump=3.0, g_offcentre=2.0, g_side=1.0, lean_deg=40.0, lean_margin=3.0,
           tyre_clear=12.0, motor_clear=3.0, fold_gap=4.0, flat=530.0, M_hog=300.0)
PARTS = dict(wheel_OD=200.0, wheel_R_grow=103.0, wheel_R_worn=96.0, wheel_TW=50.0, wheel_TW_knobs=53.0, crown_r=25.0,
             hubF_W=48.0, hubR_W=45.0, hubR_core_W=52.0, hubR_recess_r=9.0, axle_d=10.0, brg_d=10.0, brg_D=30.0, brg_B=9.0,
             wpul_z0=31.5, wpul_w=17.0, wpul_tip_r=56.7, wpul_flange_r=60.0, wpul_pcd=64.0,
             bat_L=165.0, bat_W=135.0, bat_H=55.0, bat_kg=2.1,
             motor_D=64.0, motor_mesh_D=70.0, motor_Lc=83.0, motor_boss_L=6.0, motor_boss_D=24.0, motor_shaft_L=38.0, motor_shaft_d=8.0,
             mpul_collar=12.0, mpul_teeth=(18.5, 34.0), motor_lead_L=480.0,
             n_wheel=72, n_motor=16, belt_L=750.0, belt_W=15.0,
             vesc_L=45.75, vesc_W=57.5, vesc_H=19.0, as_L=85.0, as_W=45.0, as_H=17.5,
             rx_L=43.0, rx_W=20.0, rx_H=5.0, cn_L=27.5, cn_W=21.0, cn_H=6.0,
             disp_hole=30.73, disp_key=(2.54, 1.58), disp_body_L=24.9, disp_body_D=29.8, disp_bezel_D=38.1, disp_bezel_t=2.54, disp_gasket_t=1.9,
             btn_hole=16.0, btn_L=36.0, jack_hole=12.5, jack_flats=11.0, jack_thread=11.9, jack_L=12.6, jack_head=(15.0, 2.0), jack_gasket=1.5, jack_nose=(9.4, 1.0),
             jack_nut=(17.3, 2.5), jack_washer=(14.0, 1.0), jcap_ring=(10.8, 15.75, 1.0), jcap_disc=(15.75, 2.1), jcap_skirt=(11.9, 1.85), jcap_loop=(3.0, 7.5))          # (4 Dec, display Murata DMR20-10-DCM-R-C, its datasheet B02 read 4 Dec: cut-out Ø30.73 with a 2.54 x 1.58 key
             # notch at the top, body Ø29.8 x 24.9 behind the Ø38.1 x 2.54 bezel, an EPDM gasket under the bezel: 1.9 mm (8.3 - 6.4, its panel ranges without / with it), so the
             # bezel stands 4.4 mm proud. (4 Dec, sealing review) DC jack Tensility 54-00309 (IP67 at the panel, its datasheet A, 2022): M12 x 1, cut-out Ø12.5 with two flats 11 apart, panel
             # up to 4.5; its Ø15 x 2 head on its own Ø12 x Ø15 x 1.5 silicone gasket, a Ø9.4 x 1 nose round the mouth, 12.6 behind the panel's inside (Tensility's 3D model), hex nut 15 x 2.5
             # (drawn round, Ø17.3) on a lock washer (drawn Ø14 x 1). Its cap Tensility 55-00315 (TPV, datasheet A, 2025): a Ø15.75 x 2.1 disc, a skirt Ø11.9 x 1.85 over the nose, a
             # 3 mm strap (17.3 between the disc and the ring) to a Ø10.8 / Ø15.75 x 1 ring that goes on the thread under the head; capped, the strap hangs in a loop 3 wide, at most 7.5
             # below the ring's edge (two legs and a round bottom between the ring and the disc's top face)
             # Until 4 Dec: Tensility 54-00151 (M11 x 1, Ø10.9 D-cut, Ø13.5 x 2.5 head): no seal, no rating, no cap)
rec('parts', 'Front hub', '48 across the bearings (flush with the hub faces) − 2 × 9 (6200)', PARTS['hubF_W'] - 2 * 9.0, 'mm', 'spacer tube between the bearings (in the wheel)')
rec('parts', 'Rear hub', '45 across the bearings (3.5 mm recessed) − 2 × 9', PARTS['hubR_W'] - 2 * 9.0, 'mm',
    'hub core faces 52 apart beyond r 9: anything on the inner race is < Ø18 and sticks out > 3.5 mm')
rec('parts', 'Wheel pulley 72T (HTD 5M)', 'pitch Ø = 72 × 5 / π; tip = pitch − 1.14', [round(72 * 5 / math.pi, 2), round(72 * 5 / math.pi - 1.14, 2)], 'mm',
    'the measured radii (root 55, tip 57, flange 60) match the catalogue pulley; teeth start 6.5 mm outside the 50 mm tyre')

R = PARTS['wheel_OD'] / 2
RG = PARTS['wheel_R_grow']
Y0 = R
RC = PARTS['crown_r']

# ============================================================== 1. materials + processes
MAT = dict(
    al6061=dict(E=68.9e3, nu=0.33, sy=240.0, su=290.0, fat=97.0, rho=2.70, name='6061-T6 sheet and plate, laser cut (ASTM B209M: yield at least 240, tensile at least 290; typical 276 and 310)'),
    al5052=dict(E=70.3e3, nu=0.33, sy=160.0, su=215.0, fat=117.0, rho=2.68, name='5052-H32 sheet, laser cut + bent (ASTM B209 minimum yield 160; ask for H32 in the order note)'),
    st235=dict(E=210e3, nu=0.30, sy=235.0, su=360.0, fat=160.0, rho=7.85, name='mild steel sheet (S235 / Q235 / A36 class: minimum yield 235)'),
    steel=dict(E=210e3, nu=0.30, sy=900.0, su=1000.0, fat=330.0, rho=7.85, name='steel catalogue parts (10.9 / 12.9 screws, hardened shafts)'),
)
T_DECK, T_RAIL, T_KEEL, T_HATCH = 5.0, 10.0, 2.0, 2.0          # deck: 5 mm 5052-H32 (V9; 6 in V8: its stress results allow 5, not 4); rails 10 mm 6061-T6, the thickest plate PCBWay cuts

# ============================================================== 2. steering geometry with the REAL tyre (the V7 correction)
# A torus tyre (crown radius rc) rolls like a knife-edge wheel of radius R - rc on a ground raised by rc (exact for a torus).
# The steering axis meets that raised ground rc·tan(λ) behind its real ground point, so the effective trail is c − rc·tan(λ).
LAM = 62.0                               # axis tilt from vertical (28° above the ground)
TRAIL = 70.0                             # axis meets the ground 70 mm AHEAD of the contact patch
C_EFF = TRAIL - RC * math.tan(LAM * D2R)
rec('steer', 'Why V6 had to change', 'effective trail = c − r_c·tan λ: V6 (λ 60°, c 0, r_c 25) gives −43 mm',
    round(0.0 - RC * math.tan(60 * D2R), 1), 'mm',
    'negative trail: leaning steers the wheel OUT of the lean (steer/lean ≈ −1 at standstill) and a wobble grows at +12..+51 /s '
    '(knife-edge Whipple model with the crown added; the V6 check used knife-edge wheels and missed it)', check=dict(ok=False))
rec('steer', 'Steering axis', 'λ = 62° from vertical, through the ground %.0f mm ahead of the contact patch' % TRAIL, [LAM, TRAIL], '°, mm',
    'effective trail with the 25 mm crown: %.1f mm → the wheel steers INTO the lean' % C_EFF, check=dict(ok=C_EFF > 10))
U = np.array([-math.sin(LAM * D2R), math.cos(LAM * D2R), 0.0])            # up the axis, towards the head (back + up)
N = np.array([math.cos(LAM * D2R), math.sin(LAM * D2R), 0.0])             # perpendicular, up-forward


def axis_pt(t, W_):
    return np.array([W_ + TRAIL, 0.0, 0.0]) + U * t


# where does the axis leave the (grown) tyre? the arm crown has to start above that
def tyre_torus(cx, cy, Rr=RG, rc=PARTS['wheel_TW_knobs'] / 2, n_th=720, n_ph=61):
    th = np.linspace(0, 2 * np.pi, n_th, endpoint=False)[:, None]; ph = np.linspace(-np.pi / 2, np.pi / 2, n_ph)[None, :]
    rr = (Rr - rc) + rc * np.cos(ph)
    return np.stack([(cx + rr * np.cos(th)).ravel(), (cy + rr * np.sin(th)).ravel(), (rc * np.sin(ph) * np.ones_like(th)).ravel()], 1)


_T = tyre_torus(0.0, Y0)
_v = _T - np.array([TRAIL, 0.0, 0.0]); _t = _v @ U; _rho = np.linalg.norm(_v - np.outer(_t, U), axis=1)
T_EXIT = float(_t[_rho < 3.0].max())
rec('steer', 'Axis leaves the tyre at', 'max t of tyre points within 3 mm of the axis', round(T_EXIT, 1), 'mm along the axis')
# The steering head (V8), along the axis (t from the ground point): the fork's crown sits just behind the tyre; one crossed-roller ring RU85 (55 x 120 x 15) between
# two 1.5 mm spacer rings joins it to the carriage's front plate. The carriage slides sideways on two bars (cad8_front.py)
# (the crown is 8 mm since 1 Dec, its front 2 mm further from the tyre: at 10 mm the drawn tyre's tread corners were 1.0 mm from it)
HEAD = dict(crown=(205.0, 213.0), sp1=(213.0, 214.5), brg=(214.5, 229.5), sp2=(229.5, 231.0), P0=(231.0, 241.0), S=86.0)          # S: how far the wheel moves aside (87 until 1 Dec. With 84, the left fork leg overlaps the right rear plate by 0.5 mm when folded; with 86 it clears it by 1.5 mm)
rec('steer', 'Steering head along the axis (t from the ground point)', 'crown %.0f–%.0f · spacer · RU85 ring %.1f–%.1f · spacer · front plate %.0f–%.0f' %
    (*HEAD['crown'], *HEAD['brg'], *HEAD['P0']), HEAD, 'mm', 'flat plates bolted to one bought bearing: no spindle, no machined seats')
DELTA_MAX = 65.0                         # V9: 65 (V8 45): about 2.3 m round the rear wheel (SpeedBoard claims about 2.4 m)


def heading(delta_deg, lam=LAM):
    e = (90.0 - lam) * D2R; d = delta_deg * D2R
    return math.degrees(math.atan2(math.sin(e) * math.sin(d), math.cos(e) ** 2 + math.sin(e) ** 2 * math.cos(d)))


rec('steer', 'Steering range', 'axis turn ±%.0f° → wheel heading atan(sin ε sin δ / (cos²ε + sin²ε cos δ)), ε = 90° − λ' % DELTA_MAX,
    round(heading(DELTA_MAX), 1), '°', 'stops = the ends of the curved slot in the carriage\'s front plate, against the steering pin')

# ============================================================== 3. drive: the 72T / 16T, belt length chosen so the motor sits past the folded steering head
def htd_pd(n): return n * 5.0 / math.pi
def belt_len(C, r1, r2):
    a = math.acos((r1 - r2) / C)
    return 2 * math.sqrt(C * C - (r1 - r2) ** 2) + r1 * (2 * math.pi - 2 * a) + r2 * 2 * a
def centre_dist(L_):
    lo, hi = 60.0, 2000.0
    for _ in range(80):
        mid = (lo + hi) / 2
        if belt_len(mid, r1, r2) < L_: lo = mid
        else: hi = mid
    return (lo + hi) / 2
r1, r2 = htd_pd(PARTS['n_wheel']) / 2, htd_pd(PARTS['n_motor']) / 2
BELT_C = centre_dist(PARTS['belt_L'])
BELT_ZC = -(PARTS['wpul_z0'] + PARTS['wpul_w'] / 2)                     # belt plane: centre of the wheel pulley's teeth
MOTOR_FACE_Z = -15.0                     # motor face: 35 mm stock spacers between the left plate (z -58) and the 8 mm motor plate (z -23..-15)
rec('drive', 'Belt plane', 'the wheel pulley teeth start %.1f mm outside the tyre centre, %.0f wide' % (PARTS['wpul_z0'], PARTS['wpul_w']), BELT_ZC, 'mm (z)')
rec('drive', 'Motor face', 'left plate −58 + 35 mm stock spacers + 8 mm motor plate; the 16T teeth sit 25.0 from the face (26.25 as bought: the pulley moves 1.25 mm on its shaft)', round(MOTOR_FACE_Z, 2), 'mm (z)',
    'body z %.1f .. %.1f: inside the rails, nothing outboard' % (MOTOR_FACE_Z, MOTOR_FACE_Z + PARTS['motor_Lc']))
for L_ in (535.0, 645.0, 700.0, 750.0):
    rec('drive', 'Centre distance with a %d-5M belt' % L_, 'solve L = 2√(C² − (r₁−r₂)²) + r₁(2π − 2α) + r₂·2α', round(centre_dist(L_), 1), 'mm',
        'chosen' if L_ == PARTS['belt_L'] else ('the folded steering head (spindle top, frame plates) would land on the motor' if L_ > 540 else 'motor would hit the tyre'))
_wrap = 180.0 - 2 * math.degrees(math.asin((r1 - r2) / BELT_C))
_teeth = PARTS['n_motor'] * _wrap / 360.0
_T_mot = 60.0 / (2 * math.pi * 160.0) * 80.0                     # the 6376 160 KV at 80 A phase current: Kt·I
_F_belt = _T_mot / (r2 / 1000.0)
rec('drive', 'Belt pull at full motor torque', 'T = Kt·I = 60/(2π·160 KV) × 80 A = %.1f N·m; F = T / r(16T)' % _T_mot, round(_F_belt), 'N',
    'the same 15 mm HTD 5M belt, 16T and 72T already proven with this motor: only the length changes. 750-5M-15 is a stock size (Gates PowerGrip, Optibelt Omega, '
    'Contitech; McMaster-Carr lists it)', check=dict(ok=True))
rec('drive', 'Teeth in mesh on the 16T', '16 × wrap / 360°, wrap = 180° − 2·asin((r₁ − r₂)/C) = %.1f°' % _wrap, round(_teeth, 1), 'teeth', 'Gates minimum 6',
    check=dict(ok=_teeth >= 6.0))
Y_TOP = 155.0                                      # (V9: 1 mm lower with the 5 mm deck, so the deck's underside and everything under it stay where V8 had them) standing surface: 10 mm higher than V7 (the kicks' tops and the folded thickness stay the same). The rails get 10 mm deeper (49.5, was 39.5):
                                                   # 57 % more bending strength, which is what 6061 needs after 7075; the hinge's rail-end contact moves up with it, so the pin pulls less
Y_DU = Y_TOP - T_DECK
MOT_CLR_TOP = 3.0
MOT_Y = 111.0                                      # 5 mm higher than V7 (the deck is 10 mm higher): the pan under it is at 72 (V7: 67)
MOT_X = math.sqrt(BELT_C ** 2 - (MOT_Y - Y0) ** 2)
MOT = (MOT_X, MOT_Y)
rec('drive', 'Motor position', 'on the belt circle, as high as the deck allows (≥ %.0f mm under it, checked below)' % MOT_CLR_TOP, [round(MOT_X, 1), round(MOT_Y, 1)], 'mm',
    'rear edge (filter mesh) at x %.1f, front edge %.1f' % (MOT_X - 35, MOT_X + 35))
rec('drive', 'Why the motor cannot come closer to the wheel', 'study/motor_place.py: folded, the front steering head (crowns, spindle, frame plates) lands '
    '103..213 mm in front of the rear axle at the motor\'s height', 260, 'mm centre distance',
    'every in-line position closer than ≈ 255 mm hits the folded steering head; above it the deck is in the way. The belt is enclosed instead (side cover + floor)')
GUARD = dict(gap=2.0, t=2.0)                       # 2 mm 5052 guard under the motor, 2 mm off the mesh
GUARD_BOTTOM = MOT_Y - PARTS['motor_mesh_D'] / 2 - GUARD['gap'] - GUARD['t']
rec('drive', 'Motor guard bottom', 'motor centre − 35 − %.0f gap − %.0f sheet' % (GUARD['gap'], GUARD['t']), round(GUARD_BOTTOM, 1), 'mm',
    'ground clearance %.0f new / %.0f worn tyre' % (GUARD_BOTTOM, GUARD_BOTTOM - (R - PARTS['wheel_R_worn'])))

# ============================================================== 4. bay, hinge, wheelbase (fold: point reflection about (W/2, R))
BAY_L = 3.0 + 2.3 + PARTS['bat_L'] + 13.5 + 2.0 + 33.2 + 2.0   # steel bulkhead + gap + battery + wiring passage + returns + front zone (fuse, display, 36-deep button) + panel
BAY_X0 = MOT_X + 35.0 + GUARD['gap'] + GUARD['t'] + 1.0
BAY_X1 = BAY_X0 + BAY_L
GRIP_D, GRIP_L = 31.0, 130.0
THUMB, FINGERS = 22.0, 38.0
XH = BAY_X1 + GRIP_D / 2 + THUMB
W = 2 * XH
rec('deck', 'Wheelbase', 'rear axle → motor %.0f (≥ 255: folded, the steering head lands 103–213 in front of the rear axle) → bay %.0f–%.0f '
    '(bulkhead, a 165 mm battery space, wiring passage, the 33 zone for the 36-deep LED button, panel) → grip + thumb %.1f → hinge; × 2' %
    (MOT_X, BAY_X0, BAY_X1, GRIP_D / 2 + THUMB), round(W, 1), 'mm',
    'the front half mirrors the rear so that, folded, the wheels sit side by side; a shorter front half folds its steering head into the motor. '
    'Moving the wheels in (28 Nov: 3 cm a side) needs the motor outboard or a shorter battery')
rec('layout', 'Battery bay', 'bulkhead 3 + battery 165 + 13.5 wiring passage + front zone 33 (its corners are the hinge-lock struts\' swing room)', [round(BAY_X0, 1), round(BAY_X1, 1)], 'mm (x)')
rec('layout', 'Hinge (fold pole)', 'bay front + grip radius + thumb room (NIOSH); the grip turns on the hinge pin', round(XH, 1), 'mm (x)')
rec('layout', 'Wheelbase W', '2 × hinge: a 180° fold maps the front axle onto the rear axle only if the pole is at (W/2, R)', round(W, 1), 'mm',
    'V6: 920. Longer because the in-line motor and the battery bay sit one after the other in the rear half (see deck · Wheelbase)')

# ============================================================== 5. deck profile: a long flat, then ONE short sharp rise per kick and a flat top to the tip
# 28 Nov (a drawing): sharper kicks with 2 bends per curve (1 would be too sharp), the rise starting later (more flat deck), a shorter flatter end.
# Each kick sits as far out as what lives under it allows (study/kick_v8.py: tyres +12, parts that turn with the steering +5, fixed parts +3):
#   front: 2 x 13 deg per curve (a 26 deg ramp, as drawn), from 270 mm before the axle - set by the arm's top ear at the tip, the upper crown's
#          spring-post lobe (s 145) and the spindle nut (s 205);
#   rear:  2 x 12 deg per curve (a 24 deg ramp), from 287 - the Ø70 motor's top sits right under the start of the rear kick.
# The tips stay 62 mm from the axles (1/5 of the wheel covered): the wheels cannot move in (record 'Wheelbase').
# (V7 27 Nov: one profile for both ends, 4 bump bends of 7.4 deg up to 29.6, 2 straight, 4 back down, flat from 294.6.)
KICK_TIP_S = RG - 0.2 * (2 * RG)                                       # 1/5 of the (grown) wheel covered: tip 62 mm from the axle line
# V8: the flat is 10 mm higher, so each ramp starts later on the same line and everything above it is V7's: 605 mm of flat deck (V7: 562)
KICK_F = dict(b=13.0, seg=20.0, ls=93.2, s_flat=249.5)
KICK_R = dict(b=12.0, seg=25.0, ls=97.4, s_flat=264.5)
X_R = KICK_R['s_flat']
X_F = W - KICK_F['s_flat']
FRONT_KICK_S = KICK_F['s_flat']
rec('deck', 'Flat deck', 'from the rear kick\'s first bend to the front one\'s (V7: 530)', [round(X_R, 1), round(X_F, 1)], 'mm (x)',
    'long %.0f; the kicks start %.0f (rear) / %.0f (front) mm from their axles' % (X_F - X_R, KICK_R['s_flat'], KICK_F['s_flat']))


def kick_s(K):
    """top-surface polyline in S (distance from the axle towards the hinge), lead-in -> tip"""
    b1, b2 = K['b'] * D2R, 2 * K['b'] * D2R
    s, y = K['s_flat'], Y_TOP
    p = [(s + 40.0, Y_TOP), (s, y)]
    s, y = s - K['seg'] * math.cos(b1), y + K['seg'] * math.sin(b1); p.append((s, y))
    s, y = s - K['ls'] * math.cos(b2), y + K['ls'] * math.sin(b2); p.append((s, y))
    s, y = s - K['seg'] * math.cos(b1), y + K['seg'] * math.sin(b1); p.append((s, y))
    p.append((KICK_TIP_S, y))
    return p


KR_PTS = [(s, y) for (s, y) in kick_s(KICK_R)]
KF_PTS = [(W - s, y) for (s, y) in kick_s(KICK_F)]
KICK_TOP_R, KICK_TOP_F = KR_PTS[-1][1], KF_PTS[-1][1]
KICK_TOP = max(KICK_TOP_R, KICK_TOP_F)
for nm, P, K in (('rear', KR_PTS, KICK_R), ('front', KF_PTS, KICK_F)):
    rec('deck', '%s kick' % nm.capitalize(), '2 bends of %.0f° per curve: up to a %.0f° ramp (%.0f straight), back down to a flat top to the tip' % (K['b'], 2 * K['b'], K['ls']),
        dict(start_from_axle=K['s_flat'], tip_x=round(P[-1][0], 1), top=round(P[-1][1], 1), ramp_deg=2 * K['b'], flat_top=round(abs(P[-1][0] - P[-2][0]), 1)), 'mm',
        'tip %.0f mm from the axle = 1/5 of the wheel covered; bends %.0f mm apart within each curve' % (KICK_TIP_S, K['seg']))
rec('deck', 'Folded thickness', 'rear kick top + front kick top − 2R (the fold is a point reflection about the hinge pin at axle height)',
    round(KICK_TOP_R + KICK_TOP_F - 2 * R, 1), 'mm', 'the wheel is %.0f; first V7 try: 322' % (2 * R), check=dict(ok=KICK_TOP_R + KICK_TOP_F - 2 * R <= 2 * R + 15))


def y_under_kick(P, x):
    """deck underside (approx: top − t/cos(slope)) at x along a kick polyline"""
    xs = [p[0] for p in P]
    for (xa, ya), (xb, yb) in zip(P[:-1], P[1:]):
        if min(xa, xb) <= x <= max(xa, xb):
            f = (x - xa) / (xb - xa) if xb != xa else 0.0
            sl = math.atan2(abs(yb - ya), abs(xb - xa))
            return ya + f * (yb - ya) - T_DECK / math.cos(sl)
    return None


# ---- the fold rule with the motor (governing): rear deck underside − motor stack ≥ folded front deck underside + gap
def front_under_at_s(s):        # front deck underside height at distance s behind the front axle
    x = W - s
    if x <= X_F: return Y_DU
    v = y_under_kick(KF_PTS, x)
    return v if v is not None else 999.0
worst = 1e9
for xx in np.linspace(MOT_X - 30, MOT_X + 30, 61):
    dx = xx - MOT_X
    bottom = MOT_Y - math.sqrt(max(0.0, 35.0 ** 2 - dx ** 2)) - GUARD['gap'] - GUARD['t'] if abs(dx) < 35 else 1e9
    folded_front = 2 * Y0 - front_under_at_s(xx)            # point reflection; the front deck's underside faces up
    worst = min(worst, bottom - folded_front)
rec('height', 'Fold rule at the motor (governing)', 'guard bottom − (2R − front deck underside) over the motor\'s length', round(worst, 1), 'mm',
    'needs ≥ %.0f (fold gap); standing height %.1f (V6: 138.5) set by the Ø70 motor + guard' % (REQ['fold_gap'], Y_TOP), check=dict(ok=worst >= REQ['fold_gap'] - 0.05))
# the raised motor under the start of the rear kick: its Ø70 mesh stays ≥ 3 mm under the deck everywhere along it
_mot_deck = min((y_under_kick(KR_PTS, xx) if xx <= X_R else Y_DU) - (MOT_Y + math.sqrt(max(0.0, 35.0 ** 2 - (xx - MOT_X) ** 2)))
                for xx in np.linspace(MOT_X - 35.0, MOT_X + 35.0, 141))
rec('height', 'Motor under the deck', 'min over the motor of (deck underside − top of the Ø70 mesh)', round(_mot_deck, 1), 'mm', 'needs ≥ %.0f' % MOT_CLR_TOP,
    check=dict(ok=_mot_deck >= MOT_CLR_TOP - 0.05))
H_BAY = PARTS['bat_H'] + 2.0 + 4.0            # (4 Dec, box 10 mm shallower) the battery 55 + a 2 mm thermal pad against the deck above it + 4 mm of foam springs under it = 61 inside
Y_KB = 86.0                                      # the bay's bottom = the belly pan's underside (4 Dec: 76 -> 86, the box designed round its contents: floor 89, walls end at 92, 61 mm inside)
rec('height', 'Battery bay bottom', 'deck underside − %.0f: the pan\'s 3 mm and %.0f inside (the battery, its 2 mm thermal pad to the deck, 4 mm foam springs)' % (Y_DU - Y_KB, H_BAY), round(Y_KB, 1), 'mm', 'ground clearance under the bay')

# ============================================================== 6. lean: what touches first (checked again on the CAD in check7.py)
def lean_margin(z, y, phi_deg, rc=RC):
    p = phi_deg * D2R
    return rc + (y - rc) * math.cos(p) - abs(z) * math.sin(p)
def touch_angle(z, y, rc=RC):
    lo, hi = 0.0, 89.0
    for _ in range(60):
        mid = (lo + hi) / 2
        if lean_margin(z, y, mid, rc) > 0: lo = mid
        else: hi = mid
    return lo
# belly pan = battery hatch: 3 mm 5052 strip under the battery (PAN_T in cad8_base, 4 Dec), held at both ends and along the left wall; battery at 3 g
_q = 3.0 * PARTS['bat_kg'] * g / (PARTS['bat_L'] * PARTS['bat_W'])           # N/mm²
_tp = 3.0; _Lp = PARTS['bat_L']; _D = 70300.0 * _tp ** 3 / (12 * (1 - 0.33 ** 2))
_sp = 6 * (_q * _Lp ** 2 / 8.0) / _tp ** 2; _dp = 5 * _q * _Lp ** 4 / (384 * _D)
rec('loads', 'Belly pan under the battery at 3 g (%.0f mm 5052, simply supported over %.0f mm)' % (_tp, _Lp), 'σ = 6·(q·L²/8)/t², δ = 5qL⁴/384D', round(_sp, 1), 'MPa',
    'deflection %.1f mm; 5052-H32 yield %.0f → FS %.0f' % (_dp, MAT['al5052']['sy'], MAT['al5052']['sy'] / _sp), check=dict(ok=MAT['al5052']['sy'] / _sp >= 1.5))
rec('lean', 'Lean target', 'grip limit atan(0.8) = 38.7° → design to 40° + 3 mm; beyond that a plain rail edge must touch first', REQ['lean_deg'], '°')

# ============================================================== 7. centring spring: one stock die spring in a sliding plate (yoke)
# A pin on the crown, r_p below the steering axis, moves the yoke sideways. The yoke's window holds the spring between two steel end plates. The end plates also rest against
# the carriage's two side plates, so the spring is squeezed whichever way the yoke moves, and a little squeeze at rest holds the wheel straight.
# V10 (3 Dec): at this axis no single stiffness serves every rider. A light rider needs a soft spring to steer by leaning (V7: steer per lean 0.3 to 1.2 at 15 km/h);
# a heavy one needs a stiff spring, so the wheel cannot flop when he stands still (V7: spring >= 1.2 x the flop stiffness, which grows with weight and trail). So, like a
# skateboard's bushings, the spring is chosen by the rider's weight: two ISO 10243 die springs of the same size, red up to SPLIT_KG, yellow above (study/springs10.py checks
# both against all of V7's criteria with +-10 % of rate, for every rider weight). The pin sits 8.5 mm from the axis (V9: 10.3, yellow only: it suited no rider within
# +-10 %). 8.5 and not 8.3: the yellow then still holds 130 kg with the 1.2 margin at 130 N/mm, the lowest catalogue rate seen for it (Accu ~136, Special Springs 149).
# The 87 mm trail of 3 Dec 02:00 (option A1) is dropped: its 130 kg flop stiffness is 12.7, so 13.5 had no margin, and the head then had to rise 9 mm (folded, it hit the rear).
SPRINGS = dict(red=dict(name='ISO 10243 die spring 20 x 10 x 44, strong (red)', k=112.0, k_range=(110.0, 118.0), max_defl=13.0, colour='red'),          # Steinel and Norelem 112, Berger 116 N/mm; Norelem: 13 mm stroke
               yellow=dict(name='ISO 10243 die spring 20 x 10 x 44, extra strong (yellow)', k=149.0, k_range=(143.0, 155.0), max_defl=0.25 * 44.0, colour='yellow'))
# k_range: the catalogue rates the order list accepts (springs10.py checks both ends, each with the makers' +-10 %)          # Special Springs G 20-044: 149
SPLIT_KG = 90.0                          # riders up to this weight fit the red one, heavier ones the yellow one (springs10.py, 3 Dec: red 56-94, yellow 84-138 kg; the split sits mid-overlap)
SPR = dict(name=SPRINGS['yellow']['name'], k=SPRINGS['yellow']['k'], L0=44.0, max_defl=SPRINGS['yellow']['max_defl'], pre=1.0, r_p=8.5, D=20.0)          # drawn and loaded with the yellow one (the stiffer: more push on the pin and the yoke); rate +-10 %
KS = round(SPR['k'] * SPR['r_p'] ** 2 / 1000.0, 2)                     # N·m/rad, small angles (the yellow one)
T0 = round(SPR['k'] * SPR['pre'] * SPR['r_p'] / 1000.0, 2)             # N·m before the wheel starts to turn
def steer_torque(deg, k=None):
    """the centring torque at this steering angle, N·m (k: a spring rate, N/mm; default the yellow one)"""
    x = SPR['r_p'] * math.sin(math.radians(abs(deg)))
    return (k or SPR['k']) * (SPR['pre'] + x) * SPR['r_p'] * math.cos(math.radians(deg)) / 1000.0
_use = SPR['pre'] + SPR['r_p'] * math.sin(DELTA_MAX * D2R)
KS_RED = round(SPRINGS['red']['k'] * SPR['r_p'] ** 2 / 1000.0, 2)
rec('centring', 'Centring stiffness', 'k·r²: red %.0f N/mm or yellow %.0f N/mm × %.1f² mm² (the spring is chosen by the rider\'s weight: study/springs10.py)' % (SPRINGS['red']['k'], SPR['k'], SPR['r_p']),
    [KS_RED, KS], 'N·m/rad', 'red up to %.0f kg, yellow above; torque with the yellow one %.1f / %.1f / %.1f N·m at 10° / 25° / %.0f°' % ((SPLIT_KG,) + tuple(steer_torque(a) for a in (10, 25, DELTA_MAX)) + (DELTA_MAX,)))
rec('centring', 'Torque before it turns', 'squeeze at rest %.1f mm × rate × r' % SPR['pre'], T0, 'N·m', 'holds the wheel straight against bearing drag')
rec('centring', 'Spring travel at full lock', '%.1f + r·sin %.0f°' % (SPR['pre'], DELTA_MAX), round(_use, 1), 'mm', 'the springs allow %.1f (yellow, 25 %% of its length) and %.1f (red)' % (SPR['max_defl'], SPRINGS['red']['max_defl']), check=dict(ok=_use <= min(SPR['max_defl'], SPRINGS['red']['max_defl'])))

# ============================================================== 8. whole-board load model (beam on two wheels)
m_total = REQ['rider_kg']
X_CG_BOARD = 0.45 * W
def beam(feet, G):
    loads = [(x, Fi * G) for x, Fi in feet] + [(X_CG_BOARD, REQ['board_kg'] * g * G)]
    Rf = sum(Fi * x for x, Fi in loads) / W; Rr = sum(Fi for _, Fi in loads) - Rf
    M = lambda xx: Rr * xx - sum(Fi * max(0.0, xx - x) for x, Fi in loads)
    return Rr, Rf, M
P_R = m_total * g
sweep = []
for xc in np.arange(X_R + 100.0, X_F - 99.0, 10.0):
    for s in (300.0, 380.0, 450.0, 520.0):
        for a in (0.5, 0.6, 0.65, 0.8, 0.9, 1.0):
            for mirror in (False, True):
                aa = 1.0 - a if mirror else a
                G = REQ['g_bump'] if a <= 0.65 else REQ['g_offcentre']
                x1, x2 = xc - s / 2, xc + s / 2
                if x1 < X_R - 60.0 or x2 > X_F + 60.0: continue
                Rr, Rf, M = beam([(x1, P_R * aa), (x2, P_R * (1 - aa))], G)
                sweep.append(dict(xc=xc, s=s, a=aa, G=G, Rr=Rr, Rf=Rf, Mh=M(XH), Mmax=max(M(xx) for xx in np.arange(0.0, W + 1, 10.0))))
def worst_(key): return max(sweep, key=lambda r: r[key])
w_r, w_f, w_h, w_m = worst_('Rr'), worst_('Rf'), worst_('Mh'), worst_('Mmax')
F_WHEEL_3G = (m_total + REQ['board_kg']) * g * REQ['g_bump'] / 2
rec('loads', 'Design rider', 'the SYL-08 / mountainboard rating; board %.0f kg on top' % REQ['board_kg'], m_total, 'kg')
rec('loads', 'Worst wheel load over every stance (rear / front)', 'feet anywhere on the flat ±60 mm, stance 300–520; 3 g up to 65/35, 2 g up to 100/0',
    dict(rear=round(w_r['Rr']), front=round(w_f['Rf'])), 'N')
rec('loads', 'Worst bending moment at the hinge (sagging)', 'same sweep, M at x = W/2', round(w_h['Mh'] / 1000), 'N·m')
M_ult = w_h['Mh'] / 1000

# ============================================================== 9. hinge + twist-grip lock
PIN_D = 16.0
KN_RR = 22.0
abut_y = (Y0 + KN_RR + Y_DU) / 2
F_h = M_ult * 1000 / (abut_y - Y0)
rec('hinge', 'Pin tension = abutment compression', 'F = M / (y_abut − y_pin), rail end faces only', round(F_h), 'N', 'split over the 2 sides')
s_pin = 0.6 * (F_h / 2) * (10.0 / 2 + T_RAIL / 4 + 0.5) / (math.pi * PIN_D ** 3 / 32)          # the rear rail between two front leaves; one of them may take 60 %
rec('hinge', 'Hinge pin Ø16 (Cf53 h6, induction hardened), a leaf on each side of the rear rail', 'σ = 0.6·(F/2)·(t_leaf/2 + t_rail/4 + 0.5) / (π·16³/32)', round(s_pin), 'MPa',
    'core σy assumed 340 (the hardened skin is far stronger) → FS %.1f' % (340 / s_pin), check=dict(ok=340 / s_pin >= 1.5))
HOOK = dict(r_P=28.5, M=REQ['M_hog'])              # = cad7_mid.LK['r_P']
F_hook = HOOK['M'] * 1000 / HOOK['r_P'] / 2
rec('hinge', 'Twist-grip lock: hook load (hogging %.0f N·m)' % HOOK['M'], 'F = M / (2 × %.0f mm)' % HOOK['r_P'], round(F_hook), 'N per side',
    'the hook\'s contact normal passes through its own pivot: the load cannot turn the grip')

# lock parts under the hogging prop load (its line runs through the strut's pivot: the strut only sees compression). V8: struts 8 mm 6061-T6 at z 68-76, leaf 10 mm at z 78-88.
# Tip pin: the head (Ø10 x 6) of an M6 x 20 12.9 cap screw on a hardened washer (1.6, lies in the 2 mm gap): it reaches z 83.6, 5.6 mm into the leaf's notch; nut inside.
SY6 = MAT['al6061']['sy']; P_BRG = 1.5 * SY6                       # bearing allowable of a pin in 6061: 1.5 x yield
_T_ST, _W_ARM, _H_IN = 8.0, 16.0, 5.6
rec('hinge', 'Lock strut arm (%.0f mm 6061, %.0f wide) in compression' % (_T_ST, _W_ARM), 'σ = F / (%.0f × %.0f)' % (_W_ARM, _T_ST), round(F_hook / (_W_ARM * _T_ST)), 'MPa',
    'yield %.0f → FS %.1f' % (SY6, SY6 * _W_ARM * _T_ST / F_hook), dict(ok=SY6 * _W_ARM * _T_ST / F_hook >= 1.5))
_pb = F_hook / (10.0 * _H_IN)
rec('hinge', 'Tip pin (M6 head, Ø10, %.1f deep) on the 10 mm 6061 leaf' % _H_IN, 'p = F / (10 × %.1f)' % _H_IN, round(_pb), 'MPa', 'bearing allowable 1.5 × yield = %.0f → FS %.1f' % (P_BRG, P_BRG / _pb), dict(ok=P_BRG / _pb >= 1.5))
_Fpre = 7900.0                                                     # N, lowest M6 12.9 preload at 13.5 N·m (fea_design.PRELOAD)
_t1, _t2 = _Fpre * 5.0 / (F_hook * 3.2), _Fpre * 6.0 / (F_hook * 4.8)         # the head on its washer (edge 5 mm), the washer on the strut (edge 6 mm)
rec('hinge', 'Tip pin: does the load tip it?', 'lowest preload × edge radius vs F × offset: head on washer (5 / 3.2 mm), washer on strut (6 / 4.8 mm)', [round(_t1, 2), round(_t2, 2)], '× the load',
    'tighten it to 13.5 N·m', dict(ok=min(_t1, _t2) >= 1.5))
_Fv = 0.577 * 1100.0 * 17.9
rec('hinge', 'Tip screw M6 12.9 in shear (thread root)', '0.577 × 1100 × 17.9 mm² = %.1f kN' % (_Fv / 1e3), round(_Fv / F_hook, 2), '× the load', '', dict(ok=_Fv / F_hook >= 1.5))
_pw = 16400.0 / (math.pi / 4 * (12.0 ** 2 - 6.6 ** 2))
rec('hinge', 'Tip screw: its washers on the 6061 strut at the highest preload', '16.4 kN / (π/4·(12² − 6.6²))', round(_pw), 'MPa', 'yield %.0f' % SY6, dict(ok=_pw <= SY6))
# strut pivot (M12 through the rail, hardened washers, a needle bearing inner ring the strut turns on): study/hand8.py, 'Hinge lock', with the clamping forces of screws8

# ============================================================== folded-board feet (1 Dec: the rear plates themselves go a bit further back, over the wheel,
# so that the folded board leans on them: no leg, latch, bracket or pad). Rear frame; standing folded = -x down, floor at x -100 under both tyres, the board leans towards the REAR deck.
# Both rear plates (left z -68..-58, right 32.5..42.5) end in a round foot (centre c, radius r) just inside the tyre's outline. One foot alone would tip at 1-3 degrees; two make a wide base.
# Riding, they are 176 mm or more above the road, behind the wheel: neither leaning nor a kerb can reach them
# 1 Dec (second look): straight cuts and one crisp bend like the rails' (a sharper look), and less lean. Leaning 9.5 -> 7.5 degrees is steadier with new tyres (the
# board tips at 5.5 instead of 4.8); worn tyres (4 mm) lean less and set the limit: 4.2 degrees here, 2.2 at a lean of 5
FEET = dict(lean=7.5, top=198.0, facet=14.0, flat=4.5, up=111.0, out=155.0, w=26.0, ease=2.0, inner=8.0)          # degrees: lean = on new tyres, flat = the floor its facet lies on (worn tyres),
                                                  # up / out = the directions of its two straight parts; w = width; top = its highest corner; ease / inner = outside / inside corner radii
# the rear plates come in three shapes (1 Dec). 'plain': no feet. 'stand': the two feet above. 'mount': the feet joined to the plates' front arms by a bar level with the deck's top, as if the deck went on,
# with M6 places every 30 mm for add-ons: plain holes through the bar, and T-slots for flange nuts in its top edge (a screw from above, square to the plate). cad8_rear.KIND picks one
MOUNT = dict(top=206.0, h=34.0, facet=20.0, deck_gap=4.0, slots=(-60.0, 30.0), holes=(-30.0, 0.0), d=6, reach=17.4)          # top = the deck's top at its tip (5.8 mm above the tyre); h = the bar's height; deck_gap = to the deck's end;
                                                  # reach = how far a screw goes into a slot: M6 x 25 through a washer (1.6) and a 6 mm add-on

# ============================================================== write
os.makedirs(OUT, exist_ok=True)
out = dict(HEAD=HEAD, REQ=REQ, PARTS=PARTS, MAT=MAT, W=W, XH=XH, Y0=Y0, R=R, RG=RG, RC=RC, y_top=Y_TOP, Y_DU=Y_DU, Y_KB=Y_KB, T_DECK=T_DECK, T_RAIL=T_RAIL,
           T_KEEL=T_KEEL, T_HATCH=T_HATCH, LAM=LAM, TRAIL=TRAIL, C_EFF=C_EFF, U=U.tolist(), N=N.tolist(), T_EXIT=T_EXIT,
           DELTA_MAX=DELTA_MAX, BELT_C=BELT_C, BELT_ZC=BELT_ZC, MOTOR_FACE_Z=MOTOR_FACE_Z, MOT=MOT, GUARD=GUARD, GUARD_BOTTOM=GUARD_BOTTOM,
           BAY=[BAY_X0, BAY_X1], GRIP=[GRIP_D, GRIP_L], X_R=X_R, X_F=X_F, FRONT_KICK_S=FRONT_KICK_S, KR_PTS=KR_PTS, KF_PTS=KF_PTS,
           KICK=dict(front=KICK_F, rear=KICK_R, n=4, tip_s=KICK_TIP_S, top=KICK_TOP, top_r=KICK_TOP_R, top_f=KICK_TOP_F), KS=KS, KS_RED=KS_RED, SPRINGS=SPRINGS, SPLIT_KG=SPLIT_KG, T0=T0, SPR=SPR,
           PIN_D=PIN_D, KN_RR=KN_RR, HOOK=HOOK, F_hook=F_hook, M_ult=M_ult, F_h=F_h, abut_y=abut_y, FEET=FEET, MOUNT=MOUNT,
           LOADS=dict(payload=m_total, board=REQ['board_kg'], F_wheel_3g=F_WHEEL_3G, worst_rear=w_r, worst_front=w_f, worst_hinge=w_h, worst_moment=w_m),
           log=LOG)
json.dump(out, open(os.path.join(OUT, 'design.json'), 'w'), indent=1, default=float)
if __name__ == '__main__':
    for r in LOG:
        v = r['val']
        print('%-9s %-46s %s %s%s' % (r['group'], r['name'][:46], json.dumps(v, default=float)[:100], r['unit'], ('   ← ' + r['note'][:110]) if r['note'] else ''))
