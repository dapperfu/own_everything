"""hand8.py — V8 hand checks, all in one place, with the CAD's sizes and the LOWEST clamping forces (model/screws8.py). What the stress runs also cover is a cross-check;
bearings, axles, pins and the latch are checked only here. Loads: model/design8.py (130 kg rider + the board as design8.py has it, mass8.py).
  LC1 3 g bump (needs 1.5) · LC2 2.05 g up + 1.03 g sideways (1.5) · LC3 curb on the front wheel, 1000 N·W/560 backwards through the axle + 2.05 g (1.5) · LC4 worst stance (1.1)
Writes ../out/hand8.json. Exit code 1 if anything fails."""
import sys, os, json, math
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'model'))
import screws8 as S8
import cad8_front as FR, cad8_rear as RE, cad8_latch as LA, cad8_mid as MID
from cad8_base import DES, W, XH, Y0, UV, NV, GV, ZR0, ZR1, YDU, TD, BELT_ZC
S = S8.BY; MU = 0.15; SY = S8.SY['al6061']; LD = DES['LOADS']; W1 = (LD['payload'] + LD['board']) * 9.81 / 2
OUT = []


def chk(group, name, how, got, cap, need, unit, note=''):
    """got = what the load asks for, cap = what the part can take (both in 'unit')"""
    fs = cap / max(got, 1e-9); OUT.append(dict(group=group, name=name, how=how, got=round(float(got), 2), cap=round(float(cap), 2), unit=unit, fs=round(float(fs), 2), need=need, ok=bool(fs >= need - 0.005), note=note))
    return fs


# ---------------------------------------------------------------- front wheel loads in the steering frame (t along the axis, n square to it, z across)
def tn(x, y): return FR.xy2tn(x, y)
C0, AX = np.array(tn(W, 0.0)), np.array(tn(W, Y0))
def ft(fx, fy): v = np.array([fx, fy, 0.0]); return np.array([v @ UV, v @ NV])
CASES = dict(LC1=([((0.0, LD['F_wheel_3g']), C0)], 0.0, 1.5), LC2=([((0.0, 2.05 * W1), C0)], 1.03 * W1, 1.5),
             LC3=([((0.0, 2.05 * W1), C0), ((-1000.0 * W1 / 560.0, 0.0), AX)], 0.0, 1.5), LC4=([((0.0, LD['worst_front']['Rf']), C0)], 0.0, 1.1))


def at_plane(case, t, n=0.0):
    """what the wheel side puts on a joint at (t, n): force along t (+ presses it), along n, across, in-plane moment, moment about n (from the side force), about t"""
    fs, side, need = CASES[case]; F = np.zeros(2); M = 0.0
    for (fx, fy), p in fs:
        f = ft(fx, fy); r = p - np.array([t, n]); F += f; M += r[0] * f[1] - r[1] * f[0]
    return F[0], F[1], side, M / 1e3, side * (t - C0[0]) / 1e3, side * abs(n - C0[1]) / 1e3, need


def butt(F, pos, lo_edge, hi_edge, N, M):
    """a butt joint (faces on each other, screws at 'pos', each pulling F): the in-plane moment that lifts it off about its pressed edge, over the moment there"""
    edge = hi_edge - 2.0 if M < 0 else lo_edge + 2.0                     # M < 0 pushes the wheel's side towards +n: the joint presses on its +n edge
    arm = sum(abs(edge - p) for p in pos); mid = abs(edge - 0.5 * (lo_edge + hi_edge))
    return (F * arm + N * mid) / 1e3 / max(abs(M), 1e-9)


wl, wr = 0.5 * sum(FR.WEB_L), 0.5 * sum(FR.WEB_R); SH_R = -wl / (wr - wl); SH_L = 1.0 - SH_R          # how the load in the wheel's plane (z 0) splits between the side plates
for c in CASES:
    need = CASES[c][2]
    Ft, Fn, side, M, Mn, Mt, _ = at_plane(c, FR.T_CR[0])
    lean = Mn / (2 * (FR.ZG + FR.TL / 2) / 1e3)                          # the side force's moment: one leg pulled, the other pushed
    f = butt(S['leg'].lo, FR.LEG_SCR, *FR.LEG_N, Ft / 2 - lean, M / 2); chk('Steering head', 'Fork leg on the crown opens, %s' % c, '2 × M8 at %.1f kN, pressed edge as pivot' % (S['leg'].lo / 1e3), abs(M / 2), f * abs(M / 2), need, 'N·m')
    V = math.hypot(Fn / 2 + Mt / (2 * (FR.ZG + FR.TL / 2) / 1e3), side / 2)
    chk('Steering head', 'Fork leg on the crown slides, %s' % c, 'friction of 2 × M8 (the tab takes the rest)', V, MU * (2 * S['leg'].lo + Ft / 2), 1.0, 'N', 'above 1 the tab never works')
    # bearing rings on their spacer rings: elastic ring under preload
    for key, t, Do, Di, n_s, F_s in (('outer ring on the crown', FR.T_CR[1], 118.0, 94.0, 6, 6 * S['brg_o'].lo), ('inner ring on the front plate', FR.T_P0[0], 76.0, 56.0, 6, 5 * S['brg_i'].lo + S['brg_c'].lo)):
        Ft, Fn, side, M, Mn, Mt, _ = at_plane(c, t); Mr = math.hypot(M, Mn); A = math.pi / 4 * (Do ** 2 - Di ** 2); Wb = math.pi / 32 * (Do ** 4 - Di ** 4) / Do
        chk('Steering head', 'Bearing %s: first edge opens, %s' % (key, c), '6 × M5, %.1f kN in all, over the ring Ø%.0f / Ø%.0f' % (F_s / 1e3, Do, Di), Mr, (F_s + Ft) / A * Wb / 1e3, need if 'outer' in key else min(need, 1.2), 'N·m',
            '' if 'outer' in key else 'first edge only: the screws then still hold far more (next line)')
        if 'inner' in key:
            pull = 2 * Mr * 1e3 / (n_s / 2 * 32.5) - Ft / n_s                # the highest pull on one screw of a ring of 6 once the joint has opened
            chk('Steering head', 'Bearing inner ring: its most pulled M5, joint open, %s' % c, '4·M / (6·r) - N / 6 against 90 %% of its yield (countersunk 10.9: 80 %% of that)', pull, 0.8 * 0.9 * S8.AS[5] * S8.RP[10.9], need, 'N')
    # crossed-roller ring: THK's static factor
    Ft, Fn, side, M, Mn, Mt, _ = at_plane(c, 0.5 * sum(FR.T_B)); P0 = math.hypot(Fn, side) + 2 * math.hypot(M, Mn) * 1e3 / 85.0 + 0.44 * abs(Ft)
    chk('Steering head', 'RU85: static load, %s' % c, 'THK: P0 = Fr + 2·M/85 + 0.44·Fa against C0 29.5 kN (all bumps already in the case)', P0, 29500.0, 2.0, 'N')
    # front plate on the side plates (the right one carries most)
    Ft, Fn, side, M, Mn, Mt, _ = at_plane(c, FR.T_P0[1])
    pull = Mn * 1e3 / (wr - wl)
    f = butt(S['web'].lo, FR.P0_TEE, -55.0, 53.5, SH_R * Ft - pull, SH_R * M); chk('Steering head', 'Right side plate on the front plate opens, %s' % c, '2 × M8 at %.1f kN; it carries %.0f %% of the load' % (S['web'].lo / 1e3, 100 * SH_R), abs(SH_R * M), f * abs(SH_R * M), need, 'N·m')
    # bars and bushes: the carriage's forces on the two bars
    s1, s2 = np.array(tn(*FR.S1)), np.array(tn(*FR.S2)); d = s2 - s1; Ls = np.linalg.norm(d); d /= Ls; p = np.array([-d[1], d[0]])
    fs_, side, _ = CASES[c]; F = sum(ft(*f_) for f_, _ in fs_); M1 = sum((q - s1)[0] * ft(*f_)[1] - (q - s1)[1] * ft(*f_)[0] for f_, q in fs_)
    r2 = -M1 / (Ls * (d[0] * p[1] - d[1] * p[0])); r1 = -F @ p - r2; al = abs(F @ d) / 2
    h = 0.0                                                                                          # the side force tips the carriage: up-down pairs at the bushes
    R1 = math.hypot(r1, al); roll = side * abs(0.5 * (s1 + s2)[1] - C0[1]) / (wr - wl) / 2
    P = SH_R * R1 + roll; q_ = SH_L * R1
    a_, b_ = 88.0 + wr, 88.0 - wr; Mss = P * a_ * b_ / 176.0 + q_ * (88.0 + wl) * b_ / 176.0          # simply supported between the rails: the safe side
    core = (19.0 ** 2 + 10.5 ** 2) / (8 * 19.0); Mend = min(S['bar'].lo * core, 0.5 * Mss)          # what the clamped ends can hold before they open
    for nm, Mb in (('simply supported (worst possible)', Mss), ('ends clamped until they open', Mss - Mend)):
        sig = Mb / (math.pi * 20.0 ** 3 / 32)
        chk('Bars', 'Upper bar Ø20, bending, %s, %s' % (nm, c), '%.2f kN on its right bush; the core (inside r 8) yields at 340 MPa or more' % (P / 1e3), sig * 0.8, 340.0, (1.0 if 'simply' in nm else need), 'MPa', 'a bound, not the requirement' if 'simply' in nm else 'hardened skin over 1000 MPa')
    Re_ = max((P * b_ + q_ * (88.0 - wl)) / 176.0, (P * a_ + q_ * (88.0 + wl)) / 176.0)                # the two ends' reactions (the left bush pulls the other way)
    Re_ *= 1.25                                                                                      # the 3D runs (30 Nov): its left end carries 2833 N in LC1 and 3920 N in LC4, this estimate says 2314 and 3161
    if c != 'LC4': chk('Bars', 'Upper bar: its end on the rail slides, %s' % c, 'friction of its M10 at %.1f kN; left end as in the 3D runs' % (S['bar'].lo / 1e3), Re_, MU * S['bar'].lo, 1.2, 'N')
    else:                                                                                            # in the worst stance friction does not hold it (about 3.9 of 3.6 kN): it shifts by up to 0.36 mm
        cap = 52.3 * math.sqrt((1100.0 ** 2 - (S['bar'].hi / 58.0) ** 2) / 3.0)                      # until its screw touches the hole: A3 of M10, 12.9, with its highest preload still in it
        chk('Bars', 'Upper bar: its M10 in shear once the end has slid, LC4', 'friction alone: %.2f of what it needs; then M10 12.9 thread, preload up to %.1f kN (it shifts once by up to 0.36 mm)' % (MU * S['bar'].lo / Re_, S['bar'].hi / 1e3), Re_, cap, need, 'N')
    # (9 Dec) the bonded brass bush: only the 10 mm of it inside the web counts as supported (its shoulder and its ends are left out), against MISUMI's allowable static
    # surface pressure for this material without lubrication (68.6 N/mm²; 98 with regular lubrication)
    cb_, tw_ = FR.BUSH['catalog'], FR.WEB_R[1] - FR.WEB_R[0]
    chk('Bars', 'Guide bush %s (bonded), %s' % (cb_['mpn'], c), '%.2f kN / (Ø%.0f × %.0f mm inside the web); MISUMI: %.1f N/mm² static for high-strength brass with solid lubricant, dry'
        % (P / 1e3, FR.BUSH['d'], tw_, cb_['static_pressure']), P / (FR.BUSH['d'] * tw_), cb_['static_pressure'], need, 'MPa')
    chk('Bars', 'Bush in the side plate (Ø%.0f, 10 mm 6061), %s' % (FR.BUSH['D'], c), 'P / (%.0f × %.0f) against yield (through the bond layer, in compression)' % (FR.BUSH['D'], tw_),
        P / (FR.BUSH['D'] * tw_), SY, need, 'MPa')
    chk('Bars', 'Bond holds the bush along its bar, %s' % c, 'the bar\'s friction 0.2 × %.2f kN pushes it; LOCTITE 660 %.1f N/mm² (ISO 10123) × %.0f %% on aluminium over π × %.0f × %.0f mm'
        % (P / 1e3, cb_['bond_shear'], 100 * cb_['bond_on_al'], FR.BUSH['D'], tw_), 0.2 * P, cb_['bond_shear'] * cb_['bond_on_al'] * math.pi * FR.BUSH['D'] * tw_, 1.5, 'N',
        'its shoulder and the printed tube or filler hold it anyway')
    # front axle
    Ry = math.hypot(sum(f_[0] for f_, _ in fs_), sum(f_[1] for f_, _ in fs_)); zb, zl = 24.0 - 4.5, FR.ZG + FR.TL / 2; tip = side * Y0
    Rm = Ry / 2 + tip / (2 * zl); Mx = Rm * (zl - zb); chk('Axles', 'Front axle bolt M10 10.9 (smooth shank Ø10), bending, %s' % c, 'on the two fork legs, bearings at ±%.1f' % zb, Mx / (math.pi * 10 ** 3 / 32), 940.0, need, 'MPa')
    # (integration, 10 Dec; order review fasteners:F6, the ORDER lane's handoff) DIN 7991 leaves the thread length to the maker: the order's arrival check takes any bolt whose full
    #   Ø10 shank reaches 66 mm below the head's top face (the right bearing's end), so its thread may start right there: bending on the minor diameter at that section
    zt_ = -(FR.ZG + FR.TL) + 66.0
    chk('Axles', 'Front axle bolt M10 10.9 at its thread start (at the earliest 66 mm below the head: its arrival check), bending, %s' % c,
        'minor Ø%.2f (%.2f of the shank\'s section modulus), %.1f mm inside the right leg\'s middle' % (S8.D3[10], (S8.D3[10] / 10.0) ** 3, zl - zt_), Rm * (zl - zt_) / (math.pi * S8.D3[10] ** 3 / 32), 940.0, need, 'MPa')
    chk('Axles', 'Front axle in the left fork leg\'s countersink (Ø10 on the 3.8 mm straight part, 6061), %s' % c, 'R / (10 × 3.8) against 1.5 × yield (the cone not counted)', Rm / 38.0, 1.5 * SY, need, 'MPa')

# ---------------------------------------------------------------- the latch: the side force on the wheel goes through the key's tooth (to the right) or through the left side plate's stop (to the left)
K, KY, Fs, num, g_ = LA.LT, LA.KEY, 1.03 * W1, LA.spring_numbers(), 'Wheel latch'; tk = LA.T_KEY[1] - LA.T_KEY[0]; wk = KY['w']; nb0 = FR.LOCK_N[0]
Ct = LA.contact(); nt0, nt1, nt, n_lo, n_up = (Ct[q] for q in ('n0', 'n1', 'nt', 'lo', 'up')); F_lo, F_up = Fs * Ct['f_lo'], Fs * Ct['f_up']          # the tooth's contact with the side plate; the slot's walls: where the key presses low and high
chk(g_, 'Tooth on the right side plate (6061)', '%.0f N side force on %.1f × %.0f mm' % (Fs, nt1 - nt0, tk), Fs / ((nt1 - nt0) * tk), SY, 1.5, 'MPa')
chk(g_, 'Key on the slot\'s wall, low', '%.0f N (the tooth presses %.1f mm below) on 4 × %.0f mm' % (F_lo, n_lo - nt, tk), F_lo / (4.0 * tk), SY, 1.5, 'MPa')
chk(g_, 'Key on the slot\'s wall, high', '%.0f N on 4 × %.0f mm' % (F_up, tk), F_up / (4.0 * tk), SY, 1.5, 'MPa')
chk(g_, 'Key at the slot\'s mouth, bending and shear', '%.0f N, %.1f mm below it; %.0f × %.0f mm' % (Fs, nb0 - nt, wk, tk), math.sqrt((Fs * (nb0 - nt) / (tk * wk ** 2 / 6)) ** 2 + 3 * (1.5 * Fs / (wk * tk)) ** 2), SY, 1.5, 'MPa')
hb_ = LA.HUMP['top'] - (KY['top'] + K['travel'] + K['stop']); tb_ = LA.T_BAR[1] - LA.T_BAR[0]
chk(g_, 'Lock bar above the slot, if it alone had to pass a quarter of the push to the left rail', '%.0f N × %.0f mm; %.1f × %.0f mm of metal' % (0.25 * Fs, LA.HUMP['top'] - hb_ / 2 - n_lo, hb_, tb_),
    0.25 * Fs * (LA.HUMP['top'] - hb_ / 2 - n_lo) / (tb_ * hb_ ** 2 / 6) + 0.25 * Fs / (tb_ * hb_), SY, 1.5, 'MPa', 'the stress run has the real share')
chk(g_, 'Lock bar\'s end pulled off its rail', 'M6 at %.1f kN, all of the side force on one end' % (S['cbar'].lo / 1e3), Fs, S['cbar'].lo, 1.5, 'N')
chk(g_, 'Wheel pushed left: the stop on the left rail and side plate (6061)', '%.0f N on the flange nut\'s face' % Fs, Fs / S8.pressure_area(S8.DN_F[6], 6.6), SY, 1.5, 'MPa')
import cad8 as _C; _C.build(); ml = _C.get('latch').shape.Volume() * 7.85e-6 + _C.get('latch_key').shape.Volume() * 2.7e-6 + 0.008; co = float(NV[1])          # kg: lip plate, key, their screws
chk(g_, 'Both springs and its weight keep the latch down: 8 g jolts downwards', '%.0f g latch; bumps from below, feet and weight push it down anyway' % (ml * 1e3), ml * 9.81 * co * (8 - 1), num['down1'], 1.5, 'N')
chk(g_, 'One spring broken: the other one and its weight, 4 g jolts downwards', '', ml * 9.81 * co * (4 - 1), num['one'], 1.5, 'N')
chk(g_, 'Latch springs: stretch when lifted', 'Lee Spring: at most 80 %% of what the spring can take; %.1f mm long' % num['L2'], num['use'], 0.80, 1.0, '-')
chk(g_, 'Latch springs: shear stress when lifted', '%.1f N (music wire: half of 2200 MPa; with Wahl\'s factor)' % num['F2'], num['tau'], 1100.0, 1.0, 'MPa')
Tk = 2.0; den = 0.16 * S8.P_[5] + (0.58 * S8.D2[5] + (S8.CSK[5] + S8.HOLE[5]) / 4 / math.sin(math.radians(45.0))) * S8.MU_HI; Fk = Tk * 1e3 / den * (1 + S8.WRENCH)
# (10 Dec, order review fasteners:F7) the key's two M5 go into pressed-in nuts PEM S-M5-2 on the lip plate's back (cad8_latch pemk_1/2), not into threads cut in the 3 mm plate: the
#   nut's thread runs A + T = 1.38 + 2.0 mm (cad8_base.PEM); one turn lost at its entry; its steel taken as 235 MPa (PEM S nuts are hardened: on the safe side)
from cad8_base import PEM as _PEM
# (10 Dec, final fix round; fasteners:F15c) the key's seats are 10.3 across (cad8_latch KEY['csk']): in the smallest legal seat (10.3 - 0.3) the biggest DIN 7991 head (10.0) sits flush,
#   and a screw 0.35 short (M5 x 14, js15) leaves that much of the nut's thread empty: the thread is counted from that tip, the shortest legal engagement
_short = max(0.0, 0.35 - (LA.KEY['csk'] - 0.3 - 10.0) / 2.0)
_tl = _PEM['S-M5-2']['A'] + _PEM['S-M5-2']['T'] - _short; turns = (_tl - S8.P_[5]) / S8.P_[5]
chk(g_, 'Key screws (M5 at 2 N·m): the thread of their pressed-in nuts PEM S-M5-2', '%.1f kN at the highest clamping on %.1f turns of the nut\'s thread, %.2f mm of it engaged by the shortest legal screw (they only have to hold a pull by hand)' % (Fk / 1e3, turns, _tl),
    Fk / (math.pi * turns * 0.985 * 5 * (S8.P_[5] / 2 + 0.577 * (0.985 * 5 - 1.02 * S8.D2[5]))), 0.577 * 235.0, 1.3, 'MPa')
lipL = LA.XY(LA.T[1], 46.0)[0] - K['lip'][1]; Wl = 2 * K['half'] * K['t'] ** 2 / 6
chk(g_, 'Lip pulled up with 300 N at its free edge', 'bending at the bend: %.0f mm × %.0f × %.0f mm, mild steel' % (lipL, 2 * K['half'], K['t']), 300.0 * lipL / Wl, 235.0, 1.5, 'MPa')
chk(g_, 'A heel pushes the lip down with 500 N in its middle', 'bending at the bend; the two M5 sleeves carry it', 500.0 * lipL / 2 / Wl, 235.0, 1.5, 'MPa')
# (9 Dec) the bonded bushes: no press fit and no reaming. The laser-cut hole (±0.2) round the bush's r6 outside must leave a gap the retaining compound is made for,
# and must let the bush in freely at its smallest
cb_ = FR.BUSH['catalog']; gmax = FR.BUSH['hole'] + FR.HOLE_TOL - cb_['od'][0]; gmin = FR.BUSH['hole'] - FR.HOLE_TOL - cb_['od'][1]
chk('Bars', 'Bonded bush: the largest gap round it', 'Ø%.1f ±%.1f laser hole round its Ø%.3f–%.3f outside: %.2f mm across at most; %s is made for gaps up to %.2f mm'
    % (FR.BUSH['hole'], FR.HOLE_TOL, cb_['od'][0], cb_['od'][1], gmax, cb_['bond'], cb_['bond_gap_max']), gmax, cb_['bond_gap_max'], 1.0, 'mm')
chk('Bars', 'Bonded bush: it slides in at the smallest hole', '%.2f mm across left at the smallest hole and the largest bush (it must be more than 0.02)' % gmin, 0.02, gmin, 1.0, 'mm')
_play = (cb_['bore'][1] - 19.987) / 2          # the bar: Ø20 h6
chk('Bars', 'Carriage play at the bushes (bar in its bonded bush)', 'E7 bore %.3f–%.3f on the h6 bar: %.3f mm a side at most (the loose bush in a Ø26.3 hole had up to 0.25)' % (cb_['bore'][0], cb_['bore'][1], _play), _play, 0.05, 1.0, 'mm')
P_ = LA.PUSH
# Manufacturer's limits for the exact stock spring apply in both directions.
Fp = P_['F'] - P_['force_tolerance']
tooth = P_['F'] + P_['force_tolerance']
g2 = 'Wheel latch, by hand'
nf = 71.0
mu_h = 0.2          # (the head's two bars carry 71 N together with the front lifted: headmass, 1 Dec)
fr_up = 0.25 * tooth + mu_h * tooth * (F_lo + F_up) / Fs
chk(g2, 'Pull on the lip (two fingers), fully lifted', 'springs %.0f N + friction %.0f N (the push-out spring holds the tooth against the side plate)' % (num['down2'], fr_up), num['down2'] + fr_up, 60.0, 1.0, 'N', 'a comfortable pull with two fingers: 60 N (assumed)')
sl_ = math.atan2(KY['slope'] - KY['tip'], wk - KY['foot']); up_ = num['down2'] * math.tan(sl_ + math.atan(0.2))
chk(g2, 'Push to bring the wheel home (its first millimetres: the slope lifts the tooth)', 'push-out spring %.0f N, slope %.0f N, 0.2 friction of the head %.0f N' % (tooth, up_, 0.2 * nf), tooth + up_ + 0.2 * nf, 200.0, 1.2, 'N', 'lift the front a little: the tyre must not drag')
_drag = 1.5 * P_['F'] / 18.33          # the drum's drag on its printed post, 1.5 N at the old 18.3 N, in proportion to the spring's force
chk(g2, 'Push-out spring against the head\'s friction, wheel out', '%s: %.1f N (maker\'s minimum, %.1f N ±%.0f %%, less %.1f N for its drum); friction 0.20 on the bushes, front lifted 40 degrees'
    % (P_['part'], Fp - _drag, P_['F'], 100 * P_['force_tolerance'] / P_['F'], _drag), 0.2 * nf, Fp - _drag, 1.0, 'N', 'if it stops short, a push finishes it')
gap_h = (FR.WEB_L[0] + ZR0) - FR.STOP['m'] * FR.STOP['home']; gap_o = ZR0 - (FR.WEB_R[1] + FR.S_FOLD) - FR.STOP['m'] * FR.STOP['out']
chk(g2, 'Sideways play of the wheel, to the left only', '%.1f mm (needed so that the tooth can drop in; up to about 1.2 mm more with every tolerance and 5.7 mm nuts)' % gap_h, gap_h, 2.5, 1.0, 'mm')
_bush_end = FR.WEB_R[0] - FR.BUSH['ring'] + (FR.BUSH['L'] - FR.BUSH['f'])          # the right bushes' outer end (z, riding)
chk(g2, 'Wheel out: its stop comes before the bushes reach the bars\' washers', 'stop at %.1f mm, bushes at %.1f mm' % (FR.S_FOLD + gap_o, 84.0 - _bush_end), FR.S_FOLD + gap_o + 0.3, 84.0 - _bush_end, 1.0, 'mm')
SP = DES['SPR']; YK = FR.YK; r_ = SP['r_p']; T_side = 1.03 * W1 * abs(C0[1]) / 1e3; ty, tp, tf, tc = 0.5 * sum(YK['t']), 0.5 * sum(FR.T_P0), YK['pin_t'][0], FR.T_CR[1]
def _spring(k):
    """one centring spring of catalogue rate k (V10: red or yellow, by the rider's weight): its force at full lock at +10 % of rate (on the pin and the yoke), its help against a
    side force at -10 %, and what the stop then takes"""
    Fk_ = 1.1 * k * (SP['pre'] + r_ * math.sin(math.radians(DES['DELTA_MAX']))); T_ = Fk_ / 1.21 * r_ * math.cos(math.radians(DES['DELTA_MAX'])) / 1e3
    return Fk_, T_, max(0.0, T_side - T_) * 1e3 / r_
# both springs at the top of their allowed catalogue range (design8.SPRINGS k_range); each check below takes the one that loads it more
_SPR = {nm: _spring(s_['k_range'][1]) for nm, s_ in DES['SPRINGS'].items()}
_worst = lambda f: max(_SPR.values(), key=lambda v: f(*v))
Fk, T_sp, F_stop = _worst(lambda a_, b_, c_: a_ * (ty - tf) + c_ * (tp - tf))          # the pin's foot and the pin itself: the spring's push plus the stop's
Fk_max = max(v[0] for v in _SPR.values()); F_stop_max = max(v[2] for v in _SPR.values())
core = (19.0 ** 2 + 13.0 ** 2) / (8 * 19.0); cap = S['st_pin'].lo * core / 1e3          # (V9: the pin's M12 leaves a Ø13 hole in the disc)
chk('Steering', 'Steering pin\'s foot lifts, spring alone at full lock', 'spring %.0f N, %.0f mm from the foot; %.1f kN × core radius of the foot' % (Fk, ty - tf, S['st_pin'].lo / 1e3), Fk * (ty - tf) / 1e3, cap, 1.5, 'N·m')
chk('Steering', 'Steering pin\'s foot lifts, full lock and the full side force', 'spring + %.0f N on the stop (%.1f N·m of side force less the spring\'s %.1f)' % (F_stop, T_side, T_sp), (Fk * (ty - tf) + F_stop * (tp - tf)) / 1e3, cap, 1.1, 'N·m')
chk('Steering', 'Steering pin Ø20 itself, bending (solid, core 340)', 'at its foot, thread hole Ø10.2 (M12)', (Fk * (ty - tf) + F_stop * (tp - tf)) / (math.pi * (20.0 ** 4 - 12.0 ** 4) / (32 * 20.0)), 340.0, 1.5, 'MPa')
Mb = max(a_ * (ty - tc) + c_ * (tp - tc) for a_, b_, c_ in _SPR.values()) / 1e3; chk('Steering', 'Pin base lifts off the crown', '2 × M8 at %.1f kN, pivot at the disc\'s edge (worst direction)' % (S['st_base'].lo / 1e3), Mb, 2 * S['st_base'].lo * 24.0 / 1e3 * 0.7, 1.5, 'N·m')
chk('Steering', 'Pin base slides on the crown, spring alone at full lock', 'friction of 2 × M8 (the stiffer spring)', Fk_max, 2 * MU * S['st_base'].lo, 1.1, 'N')
chk('Steering', 'Pin base, full lock and the full side force: its two countersunk M8 in shear', 'if friction has let go (their cones leave no play)', max(a_ + c_ for a_, b_, c_ in _SPR.values()) / 2, 0.577 * 940.0 * math.pi / 4 * S8.D3[8] ** 2, 1.5, 'N')
hs = 2 * (YK['e_h'] / 2 + 0.3); q = Fk_max / YK['e_h']
for nm, w_, M_, te in (('left end wall (the end plate presses on it)', YK['wall_l'], Fk_max * hs / 8, 8.0), ('right end wall (the pin presses in its middle)', YK['wall_r'], Fk_max * (hs + YK['arm']) / 4 * 0.75, 7.0)):
    # (6 Dec: the yoke is two 4 mm halves. The end plate bears on both (8 mm); the pin reaches 4 mm into the front half and 3 into the rear one, so the front half takes 4/7 of its push: as 7 mm)
    chk('Steering', 'Yoke (2 × 4 mm mild steel, stacked): %s' % nm, 'a beam between the two arms, partly held by them; %s' % ('the end plate bears on both halves' if te == 8.0 else 'the front half takes 4/7 of the pin\'s push (as 7 mm of one plate)'), M_ / (te * w_ ** 2 / 6), 235.0, 1.5, 'MPa')
chk('Steering', 'Pin on the end of its slot in the front plate (Ø20 on 10 mm 6061)', 'full side force, spring left out', T_side * 1e3 / r_ / (20.0 * 10.0), 1.5 * SY, 1.5, 'MPa')
# (10 Dec, order review assembly-guide:F5) how the round ground pin is held while its M12 x 30 is tightened to its torque (screws8 'st_pin'): the base disc (Ø53, 8 mm) is held in a bench
#   vise by its round edge (aluminium soft jaws), the pin stands on it; the pin turns with the bolt only if the thread's friction beats the friction of its own end face on the disc. Thread:
#   0.16 P + 0.58 d2 mu_G (medium thread locker, mu_G 0.16 at most); end face: mu_K x its mean radius on the Ø13 to Ø20 ring, mu_K 0.25 for a DRY, degreased steel face on 6061 (est;
#   dry steel on aluminium is 0.4 or more). The guide keeps the face and the disc dry (no oil, no thread locker there)
_rk = 2.0 / 3.0 * (10.0 ** 3 - 6.5 ** 3) / (10.0 ** 2 - 6.5 ** 2); _thr = 0.16 * S8.P_[12] + 0.58 * S8.D2[12] * 0.16
chk('Steering', 'Steering pin while its M12 is tightened: its dry end face holds it against the thread\'s drag', 'disc in a vise by its edge; face mu 0.25 (dry, est) at r %.1f against the thread at mu 0.16' % _rk,
    _thr, 0.25 * _rk, 1.3, 'mm (moment per N of clamp)', 'if not, the pin turns with the bolt: hold the pin, not the disc')
_Tst = S['st_pin'].torque; _Fv = _Tst * 1e3 / (2 * 0.3 * 26.5)
chk('Steering', 'Steering pin base disc in the vise: clamp needed to hold the full torque', 'aluminium soft jaws on the Ø53 edge, friction 0.3 (est), two jaws: %.1f kN of clamp for %.1f N·m' % (_Fv / 1e3, _Tst),
    _Fv, 10000.0, 1.5, 'N', 'a 100 mm bench vise closed firmly by hand (10 kN taken as its clamp: est)')

# ---------------------------------------------------------------- hinge: the outer leaf's pin hole (cut flat 12 mm below the pin)
import leaf_bolts8 as LB
from shapely.geometry import LineString
_g = LB.outer; _r = MID.PIN_CUT / 2.0; _t = 8.0; _ln = LineString([(XH, Y0 - 60.0), (XH, Y0 + 60.0)]).intersection(_g).bounds
_up, _dn = _ln[3] - Y0 - _r, Y0 - _r - _ln[1]
for _nm, _F, _need in LB.cases(0.65):
    _f = LB.SPLIT * _F; _to = min(LB.tear(_g, [(0.0, Y0)], 0, (-math.cos(math.radians(a)), math.sin(math.radians(a))), _t, MID.PIN_CUT) for a in range(-15, 16, 5))
    _c = _nm.split(',')[0]
    chk('Hinge', 'Outer leaf: tear-out behind the pin, %s' % _c, '65 %% on one side, %.0f %% of it in this leaf; weakest of seven directions within 15 degrees of straight back' % (100 * LB.SPLIT), _f, _to, _need, 'N')
    chk('Hinge', 'Outer leaf: the metal above and below the pin hole, %s' % _c, '%.1f and %.1f mm x %.0f mm: only two strips as wide as the smaller one (they carry a centred pull without bending)' % (_up, _dn, _t), _f, SY * _t * 2 * min(_up, _dn), _need, 'N')
_V = 0.65 * LB.SPLIT * LD['F_wheel_3g']; _M = _V * 2 * _r / 8.0
# the bars' ends: a shaft with the biggest chamfer (1 mm) presses on its hardened washer with a ring of only 10.5 to 18; its own core (Cf53, 340 MPa) is the weak side. The washer (DIN 6340, 28 x 4, 350 HV)
# spreads it over the rail by its thickness on each side
_D = FR.BAR['d'] - 2.0; _As = math.pi / 4 * (_D ** 2 - 10.5 ** 2); _Dr = min(FR.BAR['sh_D'], _D + 2 * FR.BAR['sh'])
chk('Bars', 'Bar\'s end face (core), with a 1 mm chamfer, on its hardened washer', 'highest clamping %.1f kN on Ø10.5 to %.0f; a side load adds to it on its rim, which is hardened' % (S['bar'].hi / 1e3, _D), S['bar'].hi / _As, S8.SY['cf53'], 1.0, 'MPa')
chk('Bars', 'Rail under the washer at the bar\'s end (6061), highest clamping', 'the washer spreads it to Ø%.0f' % _Dr, S['bar'].hi / (math.pi / 4 * (_Dr ** 2 - 10.5 ** 2)), SY, 1.0, 'MPa')
# the hinge lock's pivot, with the board bottoming out on its middle and the rider's feet on both halves (design8's M_hog, 300 N·m: about 1.9 times the 160 N·m of standing like that): each strut
# pushes its pivot with F_hook, in line with the pivot, in the strut's middle plane
_Fh = DES['F_hook']; _zs = 0.5 * (MID.ZH0 + MID.ZH1); _st = S['strut']
for _nm, _z, _do, _di in (('the washers lift off the rail', 88.0, 24.0, 13.0), ('the ring lifts off its washer', 83.0, 16.3, 12.6)):
    chk('Hinge lock', 'Pivot: %s (first edge)' % _nm, 'lowest clamping %.1f kN × core radius, against %.0f N × %.0f mm. A rare case, so 1.1 (its tipping needs 1.5)' % (_st.lo / 1e3, _Fh, _z - _zs), _Fh * (_z - _zs) / 1e3, _st.lo * (_do ** 2 + _di ** 2) / (8 * _do) / 1e3, 1.1, 'N·m')
    chk('Hinge lock', 'Pivot: %s (tips over its edge)' % _nm, 'lowest clamping × %.1f mm' % (_do / 2), _Fh * (_z - _zs) / 1e3, _st.lo * _do / 2 / 1e3, 1.5, 'N·m')
chk('Hinge lock', 'Pivot: its M12 on the rail\'s hole, if friction lets go', 'friction alone holds about %.1f of %.1f kN; then the pivot moves %.2f mm (%.2f at ±0.2) and the screw touches its hole' % (
    0.15 * _st.lo / 1e3, _Fh / 1e3, (MID.PIV_BOLT - 12.0) / 2, (MID.PIV_BOLT - 11.8) / 2), _Fh / (12.0 * 10.0), SY, 1.5, 'MPa')
chk('Hinge lock', 'Strut (8 mm 6061) on its ring', 'Ø18 × 8 mm, against 1.5 × yield', _Fh / (18.0 * (MID.ZH1 - MID.ZH0)), 1.5 * SY, 1.5, 'MPa')
# (10 Dec, order review hardware:F3) what keeps the lock where it is left (locked or open): each pivot's O-ring (18 x 2.5 NBR 70) pressing the strut on its outer shims. Its squeeze is
#   set by the stack on the ring (cad8_mid make_lock: 0.6 mm, 24 %; 100 N at 0.5 mm: est) but the outer shims have no positive stop (the nut's face hardly reaches their Ø18 bore), so it is
#   checked at the nominal squeeze and at 0.2 mm (8 %, 30 N, est: the force taken as (squeeze / 0.5)^1.3). Friction: NBR on 6061 0.5, steel shim on 6061 0.15 (est, dry; oil or grease on
#   them would lower it: the guide keeps them dry). Against: the struts, the end plates and the grip pushed by an 8 g jolt in the worst direction, each part's weight at its centre's
#   distance from its pivot, the end plates' through the linkage (LOCK_RATIO). The guide's bench test (the grip stays where it is left; a set push at the grip) is the evidence
_st, _ep = _C.get('strut_r').shape, _C.get('endp_r').shape
_ms, _me = _st.Volume() * 2.7e-6, _ep.Volume() * 2.7e-6
_xs = float(np.hypot(*(np.array(_st.Center().toTuple()[:2]) - np.asarray(MID.LOCK_A)))); _xe = float(np.hypot(_ep.Center().x - XH, _ep.Center().y - Y0))
_Mdist = 8 * 9.81 * (2 * _ms * _xs + 2 * _me * _xe * MID.LOCK_RATIO) / 1e3                # N·m, at the struts
_rO, _rS = (18.0 + 2.5) / 2.0, (18.1 + 25.0) / 4.0
# The outer shims' stop is the nut's 30-degree corner chamfer: their bore (DIN 988 D12, Ø18.22 at most) lies beyond the DIN 934 nut's flat face (dw 17.2 at least), so they can ride
#   (18.22 - 17.2) / 2 x tan 30 = 0.29 mm onto it; the guide measures the stack and shims it to 0.6 ± 0.1, so the squeeze stays at 0.2 mm or more
_slide = (18.22 - 17.2) / 2.0 * math.tan(math.radians(30.0))
for _sq, _nm in ((0.6, 'nominal squeeze 0.6 mm'), (0.5 - _slide, 'squeeze %.1f mm: shimmed 0.1 short, the outer shims %.2f mm onto the nut\'s chamfer' % (0.5 - _slide, _slide))):
    _Fo = 100.0 * (_sq / 0.5) ** 1.3; _hold = 2 * _Fo * (0.5 * _rO + 0.15 * _rS) / 1e3
    chk('Hinge lock', 'Struts held by their O-rings\' friction, 8 g jolt, %s' % _nm, '2 O-rings at %.0f N (est); struts %.0f g at %.0f mm from their pivot, end plates %.0f g at %.0f mm (x %.2f through the linkage)'
        % (_Fo, _ms * 1e3, _xs, _me * 1e3, _xe, MID.LOCK_RATIO), _Mdist, _hold, 1.5, 'N·m', 'the bench test decides: hold the grip and shake')
# (integration, 10 Dec; order review assembly-guide:F4) the grip end plate's drive screw (screws8 'grip') is tightened into its pressed-in nut PEM CLS-M6-2: the nut must not turn in the
#   plate. PEM's CL datasheet (pemnet.com, read 10 Dec 2026): CLS-M6-2 in 5052-H34 aluminium, torque-out 14.1 N·m (installation 18-32 kN); the 6061-T6 plate is harder. The nut feels
#   at most the whole tightening torque (the head's own friction not counted)
chk('Hinge lock', 'Grip drive screw M6: its pressed-in nut PEM CLS-M6-2 must not turn in the end plate', '%g N·m on the screw (screws8 \'grip\'), all of it taken as reaching the nut; PEM\'s torque-out in 5052-H34'
    % S['grip'].torque, S['grip'].torque, 14.1, 2.0, 'N·m', 'the nut spins in its plate: replace the end plate')
chk('Hinge', 'Outer leaf: the %.1f mm below the pin hole, when the pin pushes down' % _dn, 'half of a 3 g bump as a vertical force on the hinge (the stances give at most 1.4 kN), %.0f N here: a beam as long as the hole, held at its ends' % _V,
    _M / (_t * _dn ** 2 / 6), SY, 1.5, 'MPa')

# ---------------------------------------------------------------- rear: axle, cross member
Rr = dict(LC1=(LD['F_wheel_3g'], 0.0, 1.5), LC2=(2.05 * W1, 1.03 * W1, 1.5), LC4=(LD['worst_rear']['Rr'], 0.0, 1.1))
zd, zr_ = 0.5 * (RE.ZD0 + RE.ZD1), 0.5 * (RE.ZRP0 + RE.ZRP1); span = zr_ - zd; zb = 22.5 - 4.5
st_ = [np.array(q[:2]) for q in RE.XM['st']]; mid = 0.5 * (st_[0] + st_[1]); dist = np.linalg.norm(st_[1] - st_[0]); Fx = S['xm'].lo
for c, (Fy, side, need) in Rr.items():
    tip = side * Y0; Rd = Fy * zr_ / span + tip / span; Rp = Fy * -zd / span + tip / span
    _sig = max(Rd * (-zb - zd), Rp * (zr_ - zb)) / (math.pi * 10 ** 3 / 32)          # (10 Dec, order review hardware:F2) what an 8.8 bolt (640 MPa) would give: the order must not offer it
    chk('Axles', 'Rear axle bolt M10 10.9 (smooth shank Ø10), bending, %s' % c, 'on the left and right plates, bearings at ±%.1f; an 8.8 bolt (640 MPa) would give %.2f: 10.9 is required' % (zb, 640.0 / _sig), _sig, 940.0, need, 'MPa')
    chk('Axles', 'Rear axle in the right plate\'s countersink (Ø10 on the 3.8 mm straight part, 6061), %s' % c, '%.0f N; R / (10 × 3.8) against 1.5 × yield (the cone not counted)' % Rp, Rp / 38.0, 1.5 * SY, need, 'MPa')
    V = Fy / 2 + tip / (2 * ZR0 + 10.0); Mq = V * mid[0]; couple = Mq / dist; u = (st_[1] - st_[0]) / dist; perp = np.array([-u[1], u[0]])
    worst = max(np.linalg.norm(np.array([0.0, V / 2]) + sg * perp * couple) for sg in (1, -1))
    chk('Cross member', 'Most loaded M12 station slides, %s' % c, 'half the wheel\'s load into each rail: %.0f N + %.0f N·m over %.0f mm; friction of %.1f kN (the tabs and the bolt then bear)' % (V, Mq / 1e3, dist, Fx / 1e3), worst, MU * Fx, min(need, 1.2), 'N')
    half = (RE.ZRP1 - (ZR0 - 20.0)) / 2; chk('Cross member', 'Short cross plates: their ends open, %s' % c, '%.1f kN × height / 6, plates %.1f mm high' % (Fx / 1e3, RE.XM['h']), worst * abs(half) / 1e3, Fx * RE.XM['h'] / 6 / 1e3, need, 'N·m')

# ---------------------------------------------------------------- (9 Dec) the wheels' bearings, and the rear axle with the belt, its preload and its clamped stack
# Both kits' wheels (the personal kit's: 6200 pairs, 48 / 45 across the bearings; the public kit's Maytech MTMSKW08FBK is the same wheel) are kept as they are (8 Dec).
# The side force acts at the tyre's contact, R below the axle: the two bearings take it as a couple, one of them all the axial force. Rear: the belt, as in the stress runs (both
# spans at 1.25 x the full-torque pull, towards the motor), hangs on the pulley 40 mm left of the tyre's middle, outside the left bearing.
# SKF's guideline for the static safety factor s0 = C0 / P0 of ball bearings: SKF Rolling bearings catalogue PUB BU/P1 17000/1 EN (Oct 2018), p. 106, Table 7 'Guideline values
# for the static safety factor s0 - for continuous and/or occasional loads - ball bearings' (https://cdn.skfmediahub.skf.com/api/public/0901d196802809de/pdf_preview_medium/
# 0901d196802809de_pdf_preview_medium.pdf, PDF page 108): continuous motion, permanent deformation acceptance yes / some / no: high certainty ('for example, gravity loading and
# no vibration') 0.5 / 1 / 2; low certainty ('for example, peak loading') >= 1.5 / >= 1.5 / >= 2. 'The certainty of load level reflects how well the actual bearing load is known
# and/or can be predicted.' These cases are the spec's peaks, set as bounds (3 g, 2.05 g + 1.03 g, the curb), so they are read as known: 0.5 with deformation accepted (a rare
# peak may dent the raceways; a rough 6200-2RS is a cheap swap), and 1 ('some') for the stance one stands on every ride (LC4). Read as an unknown peak, SKF's line is >= 1.5.
C0_6200 = 2360.0          # N: SKF 6200 (NSK 6200: 2390); P0 = max(Fr, 0.6 Fr + 0.5 Fa)
_belt_T = 1.25 * (60.0 / (2 * math.pi * 160.0) * 80.0) / (RE.R2 / 1000.0); _th = math.atan2(RE.MY - Y0, RE.MX); _ga = math.acos((RE.R1 - RE.R2) / math.hypot(RE.MX, RE.MY - Y0))
_belt = 2 * _belt_T * math.cos(math.pi / 2 - _ga) * np.array([math.cos(_th), math.sin(_th)])          # both spans' pull, summed (they run within 10 degrees of the centre line)
# (10 Dec, order review fasteners:F3) the motor's four M4 hold it in its slots, which run along the belt: only their friction keeps the belt tight (the board's only brake runs
#   through it). Lowest clamping (screws8 'motor', 3 N·m, after settling), friction 0.15 between the motor's face and the 6061 plate (est, on the low side of dry aluminium)
chk('Drive', 'Motor on its plate: the belt\'s pull along the slots, against the four M4\'s friction', '4 × M4 x %g at %.2f kN (lowest), friction 0.15; the belt %.0f N (both spans at 1.25 × the full-torque pull)'
    % (RE.MOTOR_SCREW_L, S['motor'].lo / 1e3, np.linalg.norm(_belt)), np.linalg.norm(_belt), 4 * 0.15 * S['motor'].lo, 1.2, 'N', 'it slips along its slots and the belt slackens')
chk('Drive', 'Motor screws: the motor\'s own M4 thread they take', '%.1f mm of the %.0f mm the CAD\'s motor has (measure the motor\'s holes: at least %.1f deep); 1.5 d asked'
    % (RE.MOTOR_SCREW_L - 1.8 - 8.0, RE.MOTOR_HOLE_DEPTH, RE.MOTOR_SCREW_L - 1.8 - 8.0 + 0.5), 1.5 * 4.0, RE.MOTOR_SCREW_L - 1.8 - 8.0, 1.0, 'mm')
WB = dict(front=dict(zb=0.5 * DES['PARTS']['hubF_W'] - 4.5, cases=dict(LC1=(LD['F_wheel_3g'], 0.0), LC2=(2.05 * W1, 1.03 * W1), LC3=(2.05 * W1, 0.0), LC4=(LD['worst_front']['Rf'], 0.0)), belt=False),
          rear=dict(zb=0.5 * DES['PARTS']['hubR_W'] - 4.5, cases=dict(LC1=(LD['F_wheel_3g'], 0.0), LC2=(2.05 * W1, 1.03 * W1), LC4=(LD['worst_rear']['Rr'], 0.0)), belt=True))
for end, w_ in WB.items():
    zb_ = w_['zb']
    for c, (Fy, Fs) in w_['cases'].items():
        best = None
        for sg in (1.0, -1.0):                                                       # the side force either way (LC2 and LC5)
            cpl = Fs * Y0 / (2 * zb_)                                              # N on each bearing, opposite ways
            L_ = np.array([0.0, Fy / 2 + sg * cpl]); R__ = np.array([0.0, Fy / 2 - sg * cpl])
            if w_['belt']: L_ = L_ + _belt * (zb_ - BELT_ZC) / (2 * zb_); R__ = R__ + _belt * (BELT_ZC + zb_) / (2 * zb_)
            for Fr in (np.linalg.norm(L_), np.linalg.norm(R__)):
                P0 = max(Fr, 0.6 * Fr + 0.5 * Fs)
                if best is None or P0 > best[0]: best = (P0, Fr)
        nd = 1.0 if c == 'LC4' else 0.5
        chk('Wheels', '%s wheel bearing 6200 (in the wheel, kept), static, %s' % (end.capitalize(), c), 'P0 = max(Fr, 0.6 Fr + 0.5 Fa): Fr %.0f N, Fa %.0f N, bearings at ±%.1f%s; SKF C0 %.0f N; SKF s0 guideline %.1f (%s)'
            % (best[1], Fs, zb_, ', the belt %.0f N at z %.0f' % (np.linalg.norm(_belt), BELT_ZC) if w_['belt'] else '', C0_6200, nd, 'the everyday stance' if c == 'LC4' else 'a known peak, some deformation accepted'),
            best[0], C0_6200, nd, 'N')
# The rear axle: a 10.9 countersunk M10 whose smooth Ø10 shank carries the bearings, clamped at 30 N·m through the right plate, a Ø15 x 10 sleeve, the right bearing's inner ring,
# the wheel's Ø14/10.1 x 27 spacer, the left inner ring, a Ø15 x 1 washer, a Ø16 x 34.5 sleeve and the left plate. While its faces stay shut that stack bends with the bolt (it is 2.8 times as
# stiff: I 1375 mm4 for the wheel's spacer, the weakest, against 491); past the moment that opens it, all the rest is put on the bolt alone. Done at the lowest clamping (the stack
# opens soonest; 8.7 kN in the bolt) and at the highest (17.4 kN in the bolt, screws8 'axle_r'); the worse counts. The 7 Dec review put all the moment on the bolt AND the highest
# clamping on it (1.00 against 1.5): the clamped stack was left out.
_Ib, _Is, _As, _cs = math.pi / 64 * 10 ** 4, math.pi / 64 * (14 ** 4 - 10.1 ** 4), math.pi / 4 * (14 ** 2 - 10.1 ** 2), 7.0
_share = _Ib / (_Ib + _Is); _Wb, _Ab = math.pi * 10 ** 3 / 32, math.pi / 4 * 10 ** 2
for c, (Fy, Fs) in WB['rear']['cases'].items():
    need = 1.1 if c == 'LC4' else 1.5; zb_ = WB['rear']['zb']; Mmax = 0.0
    for sg in (1.0, -1.0):
        cpl = Fs * Y0 / (2 * zb_); L_ = np.array([0.0, Fy / 2 + sg * cpl]) + _belt * (zb_ - BELT_ZC) / (2 * zb_); R__ = np.array([0.0, Fy / 2 - sg * cpl]) + _belt * (BELT_ZC + zb_) / (2 * zb_)
        Rd_ = (L_ * (zr_ + zb_) + R__ * (zr_ - zb_)) / span; Rp_ = L_ + R__ - Rd_          # the left plate's and the right plate's reactions
        Mmax = max(Mmax, np.linalg.norm(Rd_) * (-zb_ - zd), np.linalg.norm(Rp_) * (zr_ - zb_))
    worst = None
    for F_ in (S['axle_r'].lo, S['axle_r'].hi):
        M_open = F_ * _Is / (_As * _cs) / (1 - _share)                                  # N·mm: the moment that opens the stack's weakest face at this clamping
        Mb = _share * min(Mmax, M_open) + max(0.0, Mmax - M_open); sig = F_ / _Ab + Mb / _Wb
        if worst is None or sig > worst[0]: worst = (sig, F_, M_open, Mb)
    chk('Axles', 'Rear axle M10 10.9 with its clamped stack, bending + clamping + belt, %s' % c, '%.1f N·m at the left bearing (the belt %.0f N); at %.1f kN of clamping %.1f N·m opens the stack and the bolt takes %.1f N·m; an 8.8 bolt would give %.2f'
        % (Mmax / 1e3, np.linalg.norm(_belt), worst[1] / 1e3, worst[2] / 1e3, worst[3] / 1e3, 640.0 / worst[0]), worst[0], 940.0, need, 'MPa', 'the 7 Dec review: the bolt alone')
# the long plates are narrower under the belt (28 mm high); the bolts' highest force is 1.8 x the lowest (the stress runs also solve every main case with it)
_P, _hn, _T = S['xm'].hi / 2, 28.0, RE.XM['T']
chk('Cross member', 'Long cross plate at its narrow part, highest clamping', 'half of %.1f kN on %.0f × %.0f mm' % (S['xm'].hi / 1e3, _hn, _T), _P / (_hn * _T), SY, 1.5, 'MPa')
_L = RE.ZRP0 - RE.ZD1; chk('Cross member', 'Long cross plate buckling sideways, highest clamping', 'half of %.1f kN, %.0f mm long, both ends taken as hinges (they are clamped: safer)' % (S['xm'].hi / 1e3, _L), _P, math.pi ** 2 * 68.9e3 * (_hn * _T ** 3 / 12) / _L ** 2, 3.0, 'N')
# ---------------------------------------------------------------- folded: deck clips; feet
cl = MID.BRK; chk('Deck', 'Deck bracket, lifting the whole board (20 kg) by one deck edge at 2 g', 'on 2 brackets, %.0f mm from the leg; net section beside the round hole; 6063-T5 extrusion, 3 mm wall, minimum yield 130 MPa (EN 755-2)' % (cl['at'] - cl['t']), 20 * 9.81 * 2 / 2 * (cl['at'] - cl['t']) / ((cl['w'] - cl['hole']) * cl['t'] ** 2 / 6), 130.0, 1.5, 'MPa')
# In the side load the rider's feet push back on the decks. The stress runs put that force at the hinge instead: worse for the rails and the hinge (it crosses the whole half), but then it
# does not go through the deck's tabs. Here one tab alone takes a whole foot's share
Ff, Lt = 1.03 * W1, MID.RAIL_TAB_L          # the slot's straight part, where the tab touches
chk('Deck', 'Deck slot pressed by one tab: all of a foot\'s side force (LC2)', '%.0f N over %.1f × %.0f mm of 5052' % (Ff, Lt, TD), Ff / (Lt * TD), 160.0, 1.5, 'MPa')
chk('Deck', 'One deck tab bent by all of a foot\'s side force (LC2)', '%.0f N at the deck\'s top, %.0f × %.0f mm tab' % (Ff, MID.RAIL_TAB_L, ZR1 - ZR0), Ff * TD / (MID.RAIL_TAB_L * (ZR1 - ZR0) ** 2 / 6), SY, 1.5, 'MPa')
# (10 Dec, order review fasteners:F10 / assembly-guide:F15) the deck joints' preload, lift / slip and fatigue, closed here (the guide asked the builder to 'qualify' them). Each deck
#   rests on its rails' top edges and its tabs sit in their slots: they take every riding load and every slide (the two lines above), never the screws. Each bracket's deck screw (M4,
#   countersunk in the deck) pulls the deck down through a 3 mm EPDM washer under the bracket's leg: its force is the rubber's, set by squeezing it to 1.5 mm (half; about 150 N,
#   est), not by a torque: the nut is a lock nut, so it stays where it is set. The bracket's side screw (screws8 'clip', its torque) holds the bracket on the rail
_ro, _ri, _ = MID.BRK['rub']          # (integration, 10 Dec) the washer is 8 across now (the tools list's hollow punch): 150 N (est) was for 9 across, scaled by the rubber's area
_nb = len([p for p in _C.PARTS if str(p.bom) == 'deckbracket']); _Fr = 150.0 * (_ro ** 2 - _ri ** 2) / (9.0 ** 2 - _ri ** 2); _set = 0.25          # brackets in all; the rubber's force at half its thickness (est); its compression set (EPDM, est)
_md = (_C.get('deck_r').shape.Volume() + _C.get('deck_f').shape.Volume()) * 2.68e-6
chk('Deck joints', 'Deck screws keep the decks down after the rubber has set, 8 g jolts upwards', '%d screws at %.0f N less %.0f %% compression set (est); both decks %.2f kg' % (_nb, _Fr, 100 * _set, _md),
    _md * 9.81 * (8 - 1), _nb * _Fr * (1 - _set), 1.5, 'N', 'the rubber squeeze, not a torque, sets it')
_Fl = 20 * 9.81 * 2 / 2
chk('Deck joints', 'Deck screw M4 in tension: the whole board lifted by one deck edge at 2 g (two brackets)', '%.0f N on one countersunk M4 10.9 (80 %% of 90 %% of its proof)' % _Fl, _Fl, 0.8 * 0.9 * S8.RP[10.9] * S8.AS[4], 1.5, 'N')
chk('Deck joints', 'Bracket side screw M4 in shear, the same lift', 'if its friction (%.2f kN lowest at %g N·m) let go: its thread in shear' % (S['clip'].lo / 1e3, S['clip'].torque), _Fl, 0.577 * S8.RP[10.9] * math.pi / 4 * S8.D3[4] ** 2, 1.5, 'N')
_kr = 2 * _Fr / 3.0; _dA = 0.3          # the rubber's stiffness near half squeeze (twice its secant, est) and the most the deck's edge moves against a bracket while riding (est)
_sa = _kr * _dA / S8.AS[4]; _sA = 0.85 * (150.0 / 4 + 45.0)          # VDI 2230: endurance of a rolled thread (final-rolled after heat treatment), stress amplitude, M4
chk('Deck joints', 'Deck screw fatigue: its force swings only by the rubber\'s', '±%.0f N (rubber about %.0f N/mm, est, × ±%.1f mm, est) on %.2f mm²: VDI 2230 endurance %.0f MPa' % (_kr * _dA, _kr, _dA, S8.AS[4], _sA), _sa, _sA, 2.0, 'MPa')
# the two fixed feet (the rear plates' round ends): the folded board set down hard on one of them, and pushed sideways. The arm is narrowest, and bent most, beside the axle's round boss
ft = DES['FEET']; _A, _B = RE.foot_pts(); _v = _B - np.array([0.0, Y0]); _La = float(np.hypot(*_v)); _w = ft['w']          # (both parts of the arm are at least this wide)
chk('Folded', 'One foot: the folded board (22 kg) set down on it at 5 g', '%.0f N, %.0f mm above the axle, on %.0f × 10 mm' % (22 * 9.81 * 5, _v[1], _w), 22 * 9.81 * 5 * _v[1] / (10.0 * _w ** 2 / 6), SY, 1.5, 'MPa')
chk('Folded', 'One foot: 200 N pushed sideways', '%.0f mm long, on %.0f × 10 mm (its weak way)' % (_La, _w), 200.0 * _La / (_w * 10.0 ** 2 / 6), SY, 1.5, 'MPa')
if RE.KIND == 'mount':          # add-ons on the bars over the rear wheel: up to 5 kg in all, at 5 g, taken by ONE bar alone
    _M, _b = DES['MOUNT'], RE.foot_pts(); _F = 5.0 * 9.81 * 5.0; _net = _M['h'] - (_M['reach'] + 1.2); _span = 125.0
    chk('Add-ons', 'Bar over the rear wheel at a T-slot: 5 kg at 5 g on one bar', '%.0f N in the middle of %.0f mm, held like a simple beam; %.1f × 10 mm of metal under the slot' % (_F, _span, _net), _F * _span / 4 / (10.0 * _net ** 2 / 6), SY, 1.5, 'MPa')
    chk('Add-ons', 'The same load pushed sideways at the bar\'s top', '%.0f N, %.0f mm above the axle, on one %.0f × 10 mm arm (its weak way)' % (_F, _M['top'] - Y0, ft['w']), _F * (_M['top'] - Y0) / (ft['w'] * 10.0 ** 2 / 6), SY, 1.5, 'MPa')
    chk('Add-ons', 'M6 in a T-slot pulled up: the nut\'s flange on the slot\'s shoulders', '%.0f N on %.0f mm²' % (_F, S8.tee_area(6, 10.0)), _F / S8.tee_area(6, 10.0), SY, 1.5, 'MPa')

if __name__ == '__main__':
    g0 = None; bad = [r for r in OUT if not r['ok']]
    for r in OUT:
        if r['group'] != g0: g0 = r['group']; print('== ' + g0)
        print('%s %-74s %9.1f of %9.1f %-4s FS %6.2f (needs %.2f)  %s%s' % ('ok  ' if r['ok'] else 'FAIL', r['name'][:74], r['got'], r['cap'], r['unit'], r['fs'], r['need'], r['how'][:88], ('  [' + r['note'] + ']') if r['note'] and not r['ok'] else ''))
    json.dump(OUT, open(os.path.join(HERE, '..', 'out', 'hand8.json'), 'w'), indent=1)
    print('HAND CHECKS: %d, %d below what they need' % (len(OUT), len(bad))); sys.exit(1 if bad else 0)
