"""screws8.py — every loaded screw of the V8 board: its size, class, torque, and the lowest and highest force it clamps with.

Forces from VDI 2230's formula, for the screw turned at its head (or the nut held): F = T / (0.16 P + 0.58 d2 mu_G + r_K mu_K), r_K = the mean radius its head turns on;
a countersunk head turns on a 45 deg cone, which adds friction: r_K / sin 45.
LOWEST  = friction 0.16 everywhere, wrench 6 % low, then the settling of every face over the stiffness of screw and parts (VDI 2230, laser-cut faces, Rz 10-40: 3 um in the thread,
3 um under the head and 3 um under the nut, 2 um for every other pair of faces it clamps: 8-33 um).
Friction 0.10-0.16 is VDI 2230's class B: LIGHTLY OILED threads (or thread locker, which lubricates while it is wet: est, Henkel says to confirm it where it matters); dry zinc is
class C (0.14-0.24) and would clamp up to a quarter less, so the build steps say oil. On a nylon lock nut the ring's running torque comes ON TOP of these torques (the build steps say so).
Nuts: rules_check checks that every nut holds its screw's highest force (a DIN 985 lock nut is a low nut: 380-500 MPa on the stress area).
HIGHEST = friction 0.10, wrench 6 % high, no settling. Torques keep every screw under 90 % of its yield while it is tightened (with its twist) at the highest force, the same limit
as V7's (countersunk and button heads: 80 % of the thread's load, ISO 10642 / ISO 7380), and the highest pressure under heads and nuts under the plates' yield.
Run it to print the table and check all of that. The stress model (joints8.py), the hand checks (study/hand8.py) and the build steps read it."""
import math

P_ = {3: 0.5, 4: 0.7, 5: 0.8, 6: 1.0, 8: 1.25, 10: 1.5, 12: 1.75}
D2 = {3: 2.675, 4: 3.545, 5: 4.480, 6: 5.350, 8: 7.188, 10: 9.026, 12: 10.863}
D3 = {3: 2.387, 4: 3.141, 5: 4.019, 6: 4.773, 8: 6.466, 10: 8.160, 12: 9.853}
AS = {3: 5.03, 4: 8.78, 5: 14.2, 6: 20.1, 8: 36.6, 10: 58.0, 12: 84.3}
RP = {8.8: 640.0, 10.9: 940.0, 12.9: 1100.0}
XM_T = dict(mount=93.5, plain=93.5)          # N·m, the two cross bolts: the standard rear plates and the plain ones (see 'xm'; 5 Dec: the standard ones 93 too, was 90)
SY = {'al6061': 240.0, 'al5052': 160.0, 'st235': 235.0, 'hard': 800.0, 'cf53': 340.0, 'pa12': 30.0, 'al6063': 130.0}          # (10 Dec) pa12: a long-term bearing limit, about half of PA12's compressive yield (about 55-60, est): it creeps
TAU = {k: 0.577 * v for k, v in SY.items()}
E = dict(al6061=68.9e3, al5052=70.3e3, st235=210e3, hard=205e3, cf53=205e3, pa12=1.7e3, al6063=68.9e3)
MU_LO, MU_HI, WRENCH = 0.16, 0.10, 0.06
# pairs of faces each screw clamps, besides those under its head and nut (washers, spacers, shims and bushes count)
# (9 Dec) axle_r and post: +2 each, their 34.5 / 35 mm spacers are stacks of three precision spacers (JLCMC ADQC stops at 12 mm)
FACES = dict(leaf=4, leafc=4, leg=1, web=1, rib=1, cbar=2, brg_o=2, brg_i=3, brg_c=2, bar=3, xm=13, strut=4, tip=1, axle_r=10, axle_f=7, post=6, st_pin=2, st_base=1, motor=3, holder=1, cup=2, fill=2, clip=2,
             pin_end=1, grip=2)
E_S = 205e3
# (10 Dec, order review fasteners:F4) the M10 / M12 hex bolts and nuts are DIN 931 / 933 / 934 / 985 as ordered: 17 / 19 across flats, so their bearing faces are wider
#   than ISO 4014's (DIN 934 table, Westfield Fasteners, read 10 Dec 2026: dw min 15.3 / 17.2; the DIN heads, the same across flats, taken alike). A wider face turns with more
#   friction: at the same torque the clamp would be about 1 % lower, so bar 64 -> 64.5, cross bolts 93 -> 93.5, pivot 90 -> 90.5, steering pin 85 -> 85.5 N·m keep the window the
#   stress runs and the hand checks used (lowest force -0.4 to -0.6 %, highest -0.3 to -0.4 %)
DW = {'shcs': {3: 5.07, 4: 6.5, 5: 8.03, 6: 9.38, 8: 12.33, 10: 15.33, 12: 17.23}, 'bhcs': {5: 8.6, 6: 9.6, 8: 13.0, 12: 19.5}, 'bhcsf': {4: 9.0, 5: 10.8, 8: 16.6}, 'hbolt': {3: 4.57, 4: 5.88, 5: 6.88, 6: 8.88, 8: 11.63, 10: 15.3, 12: 17.2}, 'shoulder': {8: 14.6}}      # bearing Ø of the heads
CSK = {3: 5.5, 5: 9.2, 6: 11.3, 8: 15.2, 10: 19.6}                                                       # mean-size outer Ø of a countersunk head's cone
DN_F = {5: 9.8, 6: 12.2, 8: 15.8}                                                              # flange nuts: bearing Ø (ISO 4161 dw min)
HOLE = {3: 3.4, 4: 4.5, 5: 5.5, 6: 6.6, 8: 9.0, 10: 10.5, 12: 13.5}


def pressure_area(do, di): return math.pi / 4 * (do * do - di * di)


def tee_area(d, t, slot=None):
    """what a flange nut presses on in the edge of a plate t thick: its bearing circle, cut by the plate's two faces, less the screw's slot (d + 0.8 wide)"""
    R, w, h, n, a = DN_F[d] / 2, (d + 0.8) / 2, t / 2, 4000, 0.0
    for i in range(n):
        x = w + (R - w) * (i + 0.5) / n; a += min(h, math.sqrt(max(R * R - x * x, 0.0))) * (R - w) / n
    return 4 * a


class Screw:
    """one kind of screw joint: head 'shcs' / 'bhcs' / 'bhcsf' / 'fhcs' / 'hbolt' / 'shoulder'; grip: list of (material, thickness, area pressed) from the head to the nut or thread;
    under: (what the head or its washer presses on, area); end: ('nut', material, area) or ('tap', material, engaged length)"""

    def __init__(s, key, what, d, cls, torque, head, grip, under, end, n=1):
        s.key, s.what, s.d, s.cls, s.torque, s.head, s.grip, s.under, s.end, s.n = key, what, d, cls, torque, head, grip, under, end, n
        dh = HOLE[d]
        if head == 'fhcs': s.rk = (CSK[d] + dh) / 4 / math.sin(math.radians(45.0))
        else: s.rk = (DW[head][d] + dh) / 4
        lk = sum(t for _, t, _ in grip); s.lk = lk
        a_n, a3 = math.pi * d * d / 4, math.pi * D3[d] ** 2 / 4
        s.ds = (0.5 * d / a_n + (lk + 0.5 * d) / a3) / E_S; s.dp = sum(t / (E[m] * a) for m, t, a in grip)
        s.k = 1.0 / s.ds
        f = lambda mu: torque * 1e3 / (0.16 * P_[d] + 0.58 * D2[d] * mu + s.rk * mu)
        s.settle = (3.0 + 3.0 * (2 if end[0] == 'nut' else 1) + 2.0 * FACES[key]) / 1e3
        s.loss = s.settle / (s.ds + s.dp)
        s.lo = f(MU_LO) * (1 - WRENCH) - s.loss; s.hi = f(MU_HI) * (1 + WRENCH)
        # while tightening at the highest force: tension + the thread's twist
        Mt = s.hi * (0.16 * P_[d] + 0.58 * D2[d] * MU_HI); d0 = math.sqrt(4 * AS[d] / math.pi); tau = 16 * Mt / (math.pi * d0 ** 3); sig = s.hi / AS[d]
        s.util = math.sqrt(sig ** 2 + 3 * tau ** 2) / RP[cls]; s.util_lim = 0.90
        s.head_util = s.hi / (0.8 * AS[d] * 0.9 * RP[cls]) if head in ('fhcs', 'bhcs', 'bhcsf') else 0.0
        s.p_head = s.hi / under[1] / SY[under[0]]
        if end[0] == 'nut': s.p_end = s.hi / end[2] / SY[end[1]]
        else:
            Le = end[2] - P_[d]                                         # one turn lost at the ends
            A_ = math.pi * (Le / P_[d]) * 0.985 * d * (P_[d] / 2 + 0.577 * (0.985 * d - 1.02 * D2[d])); s.strip = A_ * TAU[end[1]]; s.p_end = s.hi / s.strip

    def ok(s): return s.util <= s.util_lim + 1e-6 and s.head_util <= 1.0 and s.p_head <= 1.0 and s.p_end <= 1.0 and (s.lo > 0 or s.key in LIGHT)


LIGHT = ('holder', 'cup', 'fill')          # (10 Dec) snug joints on printed parts: no clamp is needed (their lock nut or thread locker holds them), only the print's bearing limit
import os as _os
_PLAIN = _os.environ.get('REAR_PLATES', 'mount') == 'plain'          # (V10: the plain rear plates take stronger cross bolts)
A6, AL = 'al6061', 'al5052'
WASH = {5: (10.0, 5.3), 6: (12.0, 6.4), 8: (16.0, 8.4), 10: (20.0, 10.5), 12: (24.0, 13.0)}
wa = lambda d: pressure_area(min(WASH[d][0], DW['shcs'][d] + 2 * {5: 1.0, 6: 1.6, 8: 1.6, 10: 2.0, 12: 2.5}[d]), max(WASH[d][1], HOLE[d]))          # a washer spreads the head's force by its thickness each side
hd = lambda head, d, hole=None: pressure_area(DW[head][d], hole or HOLE[d])
cone = lambda d: pressure_area(CSK[d], HOLE[d])                                                # a countersunk head's cone, seen along the screw

def slot_land(Dw, slot):
    """(10 Dec) a washer (outside Dw) on a slot 'slot' wide that runs right across it: the area of its two lands beside the slot"""
    R, a = Dw / 2.0, slot / 2.0
    return math.pi * R * R - 2 * (a * math.sqrt(R * R - a * a) + R * R * math.asin(a / R))

SCREWS = [Screw(*a) for a in (
    ('leaf', 'hinge leaves to front rail, upper (button head inside, class 10 nut with thread locker outside)', 8, 10.9, 20.0, 'bhcs', [(A6, 10.0, 200.0), (A6, 10.0, 200.0), (AL, 1.0, 190.0), (A6, 8.0, 170.0), ('hard', 1.6, 160.0)], (A6, hd('bhcs', 8, 8.4)), ('nut', 'hard', wa(8)), 4),
    ('leafc', 'hinge leaves to front rail, lower (countersunk inside, class 10 nut with thread locker outside)', 8, 10.9, 20.0, 'fhcs', [(A6, 5.0, 170.0), (A6, 10.0, 200.0), (AL, 1.0, 190.0), (A6, 8.0, 170.0), ('hard', 1.6, 160.0)], (A6, cone(8)), ('nut', 'hard', wa(8)), 4),
    ('leg', 'fork leg to crown (countersunk)', 8, 10.9, 19.5, 'fhcs', [(A6, 5.5, 180.0), (A6, 10.8, 130.0)], (A6, cone(8)), ('nut', A6, tee_area(8, 10.0)), 4),
    ('web', 'carriage side plate to front plate (countersunk)', 8, 10.9, 19.5, 'fhcs', [(A6, 7.5, 180.0), (A6, 10.8, 130.0)], (A6, cone(8)), ('nut', A6, tee_area(8, 10.0)), 4),
    ('rib', 'rib to carriage side plates', 6, 10.9, 7.0, 'bhcs', [(A6, 10.0, 90.0), (A6, 8.0, 80.0)], (A6, hd('bhcs', 6, 6.4)), ('nut', A6, tee_area(6, 8.0)), 4),
    ('cbar', 'lock bar to front rails', 6, 12.9, 7.0, 'shcs', [('hard', 1.6, 80.0), (A6, 10.0, 110.0), (A6, 11.2, 80.0)], (A6, wa(6)), ('nut', A6, tee_area(6, 8.0)), 2),
    # V9 final (4 Dec): into M5 threads in the 8 mm crown instead of flange nuts; 7 N·m (at 8 the thread would strip at the highest force)
    ('brg_o', 'bearing\'s outer ring to crown (M5 threads in the crown)', 5, 12.9, 7.0, 'shcs', [('hard', 11.1, 60.0)], ('hard', hd('shcs', 5)), ('tap', A6, 8.0), 6),
    ('brg_i', 'bearing\'s inner ring to front plate', 5, 12.9, 8.0, 'shcs', [('hard', 1.0, 60.0), (A6, 10.0, 80.0), ('hard', 1.5, 60.0)], (A6, wa(5)), ('tap', 'hard', 7.5), 5),
    ('brg_c', 'bearing\'s inner ring to front plate, the countersunk one', 5, 10.9, 8.0, 'fhcs', [(A6, 8.0, 80.0), ('hard', 1.5, 60.0)], (A6, cone(5)), ('tap', 'hard', 8.5), 1),
    ('bar', 'carriage bars to front rails (DIN 6340 washers; V10: hex bolts)', 10, 12.9, 64.5, 'hbolt', [('hard', 4.0, 300.0), (A6, 10.0, 300.0), ('hard', 4.0, 300.0)], (A6, pressure_area(23.2, 10.5)), ('tap', 'cf53', 17.0), 4),
    # V9 final (4 Dec): with the PLAIN rear plates the two cross bolts are 10.9 at 93 N·m (12.9 at 105 overloaded the necked cross plates; xa_1-3 are now full height, see cad8_rear). 93, not 95
    # (4 Dec, with fea8.JREF_XM): LC4's slide needs about 91 N·m or more (0.057 mm at 93, 0.15 at about 91); the one necked cross plate left (xa_4, over the belt) has the least room at the
    # highest clamping (LC2 / LC5), so the torque sits at the slide's end of the window. Until then: 12.9 at 105 N·m (e.g. Accu DIN 931 12.9, or a 12.9 threaded rod DIN 976
    # with a second nut): their lowest clamping rises 18 %. V9's plain run slid one spacer plate 0.168 mm (of 0.15) on the left plate in LC4; the standard plates (10.9) do not slide there
    # 5 Dec, campaign on design 3f6891da: now the STANDARD pair at 90 N·m slid that spacer plate (dsp_2 on drv) 0.168 mm (of 0.15) in LC4 with the left side touching first; the plain pair
    # at 93 slid it 0.066 there. So both pairs get 93: the standard pair's lowest force rises 3.5 % (32.2 -> 33.3 kN, its friction limit 4.80 -> 4.97 kN for about 5.0 kN of demand:
    # about 0.03 mm, est). Its highest-clamping margins scale with the torque (plain at 93 / standard at 90 = 0.967 in all three: xa_4 1.017 / 1.052, dsp_3 1.026 / 1.061),
    # so at 93 the standard pair lands where the plain one passed. The screw and its nut: the same as the plain pair's (checked here and in rules_check rule 6)
    ('xm', 'cross member' + (' (plain rear plates: %g N·m)' % XM_T['plain'] if _PLAIN else ''), 12, 10.9, XM_T['plain'] if _PLAIN else XM_T['mount'], 'hbolt', [('hard', 10.0, 300.0), (A6, 70.0, 450.0), (A6, 126.0, 520.0)], (A6, pressure_area(24.0, 13.5)), ('nut', A6, pressure_area(24.0, 13.5)), 2),
    # its inner ring (Ø12 to 18): its ends press with Ø12.6 to 16.3 (cad8_mid), the nut's face begins at Ø13: that sets the torque (the same as the cross member's)
    ('strut', 'hinge-lock strut pivot (hex bolt)', 12, 10.9, 90.5, 'hbolt', [('hard', 2.5, 300.0), (A6, 10.0, 320.0), ('hard', 5.0, 300.0), ('hard', 16.0, 141.0)], (A6, pressure_area(22.2, 13.5)), ('nut', 'hard', pressure_area(16.3, 13.0)), 2),
    # 4 Dec, cost set C2: its flange nut is class 8 (Wegertseder 3148-100; was class 10 in a 1000-box): 90 % of a class 8 full nut's proof load is 14.5 kN, so the torque drops from 13.5 to 11.8 N·m
    ('tip', 'hinge-lock strut tip (class 8 flange nut)', 6, 12.9, 11.8, 'shcs', [('hard', 1.6, 80.0), (A6, 8.0, 100.0)], (A6, wa(6)), ('nut', A6, pressure_area(DN_F[6], 6.6)), 2),
    # V9: the axles are countersunk bolts with lock nuts (no thread in the plates); the stack between the plates is steel (sleeves, the bearings' inner rings, the hub's spacer)
    ('axle_r', 'rear axle (countersunk bolt M10, lock nut)', 10, 10.9, 30.0, 'fhcs', [(A6, 10.0, 130.0), ('hard', 85.0, 110.0), (A6, 10.0, 130.0), ('hard', 2.0, 228.0)], (A6, cone(10)), ('nut', 'hard', wa(10)), 1),
    ('axle_f', 'front axle (countersunk bolt M10, lock nut)', 10, 10.9, 30.0, 'fhcs', [(A6, 10.0, 130.0), ('hard', 64.0, 110.0), (A6, 10.0, 130.0), ('hard', 2.0, 228.0)], (A6, cone(10)), ('nut', 'hard', wa(10)), 1),
    # V9 final (4 Dec): from the motor plate's motor side (washer under the head) through the spacer into an M6 thread in the 10 mm left plate
    ('post', 'motor plate spacers (M6 threads in the left plate)', 6, 12.9, 9.0, 'shcs', [('hard', 1.6, 80.0), (A6, 8.0, 100.0), ('st235', 35.0, 48.0)], (A6, wa(6)), ('tap', A6, 10.0), 3),
    # (10 Dec, order review fasteners:F15 a) the base disc is 8 mm (steering_pin_base.pdf; the grip said 10 until 10 Dec)
    ('st_pin', 'steering pin on its base disc (V10: M12 10.9 hex bolt, tightened before the disc goes on)', 12, 10.9, 85.5, 'hbolt', [('hard', 2.5, 300.0), (A6, 8.0, 290.0)], (A6, wa(12)), ('tap', 'cf53', 18.0), 1),
    # (10 Dec, order review fasteners:F3) the motor on its plate: 4 x DIN 912 M4 x 16 12.9 into the motor's own thread (6.2 mm of its 9), each through a hardened ISO 7089 washer on a
    # DIN 9021 large washer that spans the plate's 4.5 mm slot (its two lands at a slot cut 0.2 wide on each side: 4.9). Their friction holds the motor against the belt's pull (hand8)
    ('motor', 'motor to its plate (M4 into the motor, hardened washer on a large washer over the slot)', 4, 12.9, 3.0, 'shcs', [('hard', 0.8, 40.0), ('st235', 1.0, 56.0), (A6, 8.0, 100.0)], (A6, slot_land(12.0, 4.9)), ('tap', A6, 6.2), 4),
    # (10 Dec, order review fasteners:F14) the nuts on the printed parts: only snug, each on a washer where there is room (nothing rides on them). Their nut's face on the PA12 is
    # the 'nut' end: a hardened ISO 7089 M5 (Ø10; integration, 10 Dec: the DIN 9021's Ø15 rim ran into both prints' walls) under the holder's and the cup's lock nuts; the filler's
# M4 nut sits in its slot without one (no room: 3.6 x 7.3 mm), so its face, dw 5.9
    ('holder', 'spring holder to the right front rail (lock nut on a hardened washer on the print)', 5, 10.9, 1.0, 'bhcs', [(A6, 10.0, 60.0), ('pa12', 7.0, 150.0), ('hard', 1.0, 55.0)], (A6, hd('bhcs', 5)), ('nut', 'pa12', pressure_area(10.0, 5.5)), 2),
    ('cup', 'finger cup under the front deck (lock nut on a hardened washer on the print)', 5, 10.9, 1.0, 'fhcs', [(AL, 3.0, 60.0), ('pa12', 3.0, 150.0), ('hard', 1.0, 55.0)], (AL, cone(5)), ('nut', 'pa12', pressure_area(10.0, 5.5)), 2),
    ('fill', 'push-out band to the printed filler (hex nut in the slot of the print)', 4, 12.9, 0.2, 'shcs', [('st235', 1.0, 60.0), ('hard', 0.25, 20.0), ('pa12', 5.1, 40.0)], ('st235', pressure_area(12.0, 4.5)), ('nut', 'pa12', pressure_area(5.9, 4.4)), 1),
    # (10 Dec, order review fasteners:F10 / assembly-guide:F15) the deck brackets' side screws: ISO 7380-2 M4 x 20 10.9 (flange 9.4) through the bought 6063 angle (3 mm) and the rail,
    # washer and lock nut inside. Until 10 Dec no torque anywhere. (The deck's own M4 into the bracket is set by its rubber washer's squeeze, not a torque: study/hand8.py 'Deck joints')
    # 1.8 N·m: its DIN 985 low nut (class 8, 380 MPa on the stress area) holds 3.3 kN, 90 % of it 3.0 kN; at 2.5 N·m the highest force was 4.0 kN (rules_check rule 6)
    ('clip', 'deck bracket to its rail (flanged button head on the bought angle, lock nut inside)', 4, 10.9, 1.8, 'bhcsf', [('al6063', 3.0, 60.0), (A6, 10.0, 80.0), ('hard', 0.8, 40.0)], ('al6063', hd('bhcsf', 4, 5.5)), ('nut', 'hard', pressure_area(9.0, 4.3)), 20),
    ('st_base', 'steering pin base to crown (countersunk, washer and hex nut ISO 4032 class 10 behind)', 8, 10.9, 21.0, 'fhcs', [(A6, 5.5, 180.0), (A6, 8.0, 180.0), ('hard', 1.6, 160.0)], (A6, cone(8)), ('nut', 'hard', wa(8)), 2),
    # (integration, 10 Dec; order review assembly-guide:F4) the hinge pin's two end screws: ISO 7380 M8 x 16 10.9 on a hardened M10 washer (ISO 7089 300 HV, Ø20: it spans the leaves'
    # Ø16.3 holes) clamped on the pin's own end face, 14 mm into the pin's M8 thread (cf53, hardened). They are the pin's only axial hold: thread locker, 20 N·m (the guide lane's figure,
    # from this formula). The pin must still turn: the washer clamps on the pin's end, not on the leaves
    ('pin_end', 'hinge pin ends (button head on a hardened M10 washer, into the pin\'s own thread)', 8, 10.9, 20.0, 'bhcs', [('hard', 2.0, pressure_area(16.0, 8.4))], ('hard', hd('bhcs', 8)), ('tap', 'cf53', 14.0), 2),
    # (integration, 10 Dec; order review assembly-guide:F4) the grip end plates' drive screws: DIN 912 M6 x 12 12.9 through the 2 mm steel spacer and the 6 mm 6061 end plate into the plate's
    # pressed-in nut PEM CLS-M6-2 (its thread A + T = 2.21 + 4.08 mm, cad8_base.PEM; its stainless taken as 235 MPa). 5 N·m: PEM's CL datasheet (pemnet.com, read 10 Dec 2026) gives the
    # CLS-M6-2's torque-out in 5052-H34 as 14.1 N·m; the nut feels at most the whole 5 N·m (study/hand8.py 'Grip drive screw': FS 2.8; 6061-T6 holds it at least as well)
    ('grip', 'grip end plates\' drive screws (M6 into the pressed-in nut PEM CLS-M6-2, on a 2 mm steel spacer)', 6, 12.9, 5.0, 'shcs', [('st235', 2.0, pressure_area(10.0, 6.4)), (A6, 6.0, pressure_area(11.18, 6.6))], ('st235', pressure_area(DW['shcs'][6], 6.2)), ('tap', 'st235', 2.21 + 4.08), 2),
)]
BY = {s.key: s for s in SCREWS}


def table(show=print):
    bad = 0
    show('%-7s %-52s %-3s %5s %6s %-8s %6s %6s %6s %6s | yield %%  head %%  under head %%  nut/thread %%' % ('key', 'joint', 'M', 'class', 'N·m', 'head', 'low kN', 'high', 'k kN/mm', 'settle'))
    for s in SCREWS:
        ok = s.ok(); bad += not ok
        show('%-7s %-52s M%-2d %5s %6.1f %-8s %6.1f %6.1f %6.0f %4.0f um |  %5.0f  %6s  %12.0f  %12.0f   %s' % (s.key, s.what[:52], s.d, s.cls, s.torque, s.head, s.lo / 1e3, s.hi / 1e3, s.k / 1e3, s.settle * 1e3, 100 * s.util,
              '%.0f' % (100 * s.head_util) if s.head_util else '-', 100 * s.p_head, 100 * s.p_end, '' if ok else '<-- TOO MUCH'))
    return bad


if __name__ == '__main__':
    import sys, json, os
    n = table(); json.dump({s.key: dict(what=s.what, d=s.d, cls=s.cls, torque=s.torque, head=s.head, n=s.n, lo=round(s.lo), hi=round(s.hi), ok=s.ok()) for s in SCREWS},
                           open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'out', 'screws8.json'), 'w'), indent=1)
    print('SCREWS: %s' % ('%d too much' % n if n else 'all within limits')); sys.exit(1 if n else 0)
