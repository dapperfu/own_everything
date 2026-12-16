"""joint_check8.py — are V8's new joint types right in the stress model? (model/joints8.py, model/fea8.py)

Two small joints, drawn, meshed and solved with the board's own code; they float free. Every answer checked here is fixed by statics:
T. A 10 mm plate standing on another one, as the fork legs on the crown: 2 x M8 countersunk through the plate into flange nuts in T-shaped cut-outs of the other plate's edge, and a
   tab in a slot (0.2 mm of play a side + PLAY_EXTRA). Tightened; pulled (not open, then far open); sheared below and above its friction; bent until it opens on one side.
V. Two plates and, between them, two upright 8 mm plates that one M12 squeezes without going through them, as the cross member. Tightened; sheared; twisted about the bolt.
S. Two plates on ONE M10 (as a bar's end on its rail): its friction must hold a twist as well (until 30 Nov it was one patch that could not: the bars could spin).
W. The same with a loose washer between them (as at the bars' ends): tightened, sheared below and above its friction, bent until both its faces open on one side.
In every case the force and moment each joint reports are the ones applied, no friction is above its limit, and the model's light supports carry nothing.
Run: FEA_BACKEND=superlu python study/joint_check8.py   (minutes on a Mac). Stops with an error if anything is off."""
import os, sys, math
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'model'))
os.environ.setdefault('FEA_BACKEND', 'superlu'); os.environ.setdefault('FEA_H', '12'); os.environ.setdefault('FEA_JREF', '3.0'); os.environ.setdefault('FEA_HMIN', '1.0'); os.environ.setdefault('FEA_DMAX', '7')
import cad8_base as B
from cad8_base import Plate, tee, tab, EX_, EY_, EZ_, fastener, at
import fea8 as F8, joints8 as J8, fem8 as M8, screws8 as S8
from shapely.geometry import box as sbox
OK = []


def want(label, cond, got=''): OK.append((label, bool(cond))); print('     %-108s %s %s' % (label, 'ok' if cond else 'WRONG', got), flush=True)


def fresh():
    B.PARTS.clear(); B.FASTENERS.clear(); B.HOLES.clear(); B.PLATES.clear(); B.TEES.clear(); B.TABS.clear()


def model(joints):
    F8.JOINTS['test'] = joints; F8.bodies = lambda half: [(q.id, B.get(q.id).shape, q.mat) for q in B.PLATES]
    pairs = {F8.key2(*x) for x in joints}; F8.rule = lambda a, b, half: 'joint' if F8.key2(a, b) in pairs else 'gap'
    return F8.Model('test')


class Case:
    """loads F (N) and M (N·m) about the point o: on the patch 'on', held on the patch 'held'"""
    def __init__(s, m, on, held, o): s.m, s.on, s.held, s.o = m, on, held, np.array(o, float)

    def __call__(s, label, F=(0, 0, 0), M=(0, 0, 0), hi=False):
        m = s.m; F, M = np.array(F, float), np.array(M, float) * 1e3
        info = m.settle([(m.S.facets(s.on), M8.remote(m.S, s.on, F, M + 0.0, c=None if not np.any(F) and not np.any(M) else s.o)), (m.S.facets(s.held), M8.remote(m.S, s.held, -F, -M, c=s.o))], 0.0, hi); R = m.report()
        lim = all(q['friction_N'] <= q['limit_N'] + 1 for x in R if not x.get('contact') for q in x['screws'])
        sup = float(np.abs(F8.K_SUP * (m.Sup.T @ m.u)).max()); OK.append((label + ': supports carry nothing (%.3f N)' % sup, sup < 1.0))
        OK.append((label + ': settled, friction within its limits', info['converged'] and lim)); print('%-44s settled %s, %d steps; %s' % (label, info['converged'], info['steps'], '; '.join(
            '%s on %s: F %s M %s tab %s' % (x['by'], x['on'], np.round(x['F_N']).tolist(), x['M_Nm'], np.round(x['tab']['F_N']).tolist()) for x in R if not x.get('contact'))), flush=True)
        return R

    def faces(s, pair):
        g = s.m.opening(s.m.u); q = next(x for x in s.m.JN.pairs if x['joint'] == F8.key2(*pair)); return float((s.m.kt[q['seat']] * np.maximum(-g[q['seat']], 0)).sum())


# ================================================================ T: captive nuts, countersunk heads, a tab
fresh()
A = Plate('tA', 'plate', 'rear', sbox(-55, -25, 55, 25), (0, 0, 0), EX_, EY_, 10.0); Bp = Plate('tB', 'standing plate', 'rear', sbox(-45, -90, 45, 0), (0, 5.0, 0), EX_, EZ_, 10.0)
assert abs(Bp.ew @ EY_ + 1) < 1e-9
for x in (-28.0, 28.0): tee(A, Bp, (x, 0.0, 0.0), EZ_, 8, 30, 'rear', csk_=True); B.HOLES[-1]['sk'] = 'web'
tab(A, Bp, (0.0, 0.0, 0.0), EZ_, 16.0); B.build_plates()
m = model([('tA', 'tB')]); S = m.S; P0 = S8.BY['web'].lo
on = (S.owner == 'tB') & (np.abs(S.m[2] + 90.0) < 1e-3); held = (S.owner == 'tA') & (np.abs(np.abs(S.m[0]) - 55.0) < 1e-3); c = Case(m, on, held, (0, 0, 0)); J = lambda R: next(x for x in R if not x.get('contact'))
ck = lambda R, F, M=(0, 0, 0): np.abs(np.array(J(R)['F_N']) - (-np.array(F))).max() < 3 and np.abs(np.array(J(R)['M_Nm']) + np.cross(np.array(J(R)['at']), J(R)['F_N']) / 1e3 + np.array(M)).max() < 0.15
print('T joint: %d dof, %d contact rows' % (m.N, len(m.kt)))
R = c('T1 tightened'); want('both screws hold %.0f N and the faces press with both together' % P0, np.abs(m.screw_force() - P0).max() < 3 and abs(c.faces(('tA', 'tB')) - 2 * P0) < 15, '%s, faces %.0f' % (m.screw_force().round(), c.faces(('tA', 'tB'))))
PL = round(0.335 * 2 * P0); R = c('T2 pulled %.1f kN (a third of the preload)' % (PL / 1e3), (0, 0, -PL)); sf = m.screw_force(); fa = c.faces(('tA', 'tB'))
want('screws minus faces is the pull; the screws gain only a part of it; the report says the pull', abs(sf.sum() - fa - PL) < 8 and 0 < sf.sum() - 2 * P0 < 0.5 * PL and ck(R, (0, 0, -PL)), 'screws %s, faces %.0f' % (sf.round(), fa))
R = c('T3 pulled 40 kN', (0, 0, -40000.0)); sf = m.screw_force(); fa = c.faces(('tA', 'tB')); want('far open: screws minus faces is the pull exactly, each screw carries over half of it (held at its ends, plate A bows and its middle presses: prying)', abs(sf.sum() - fa - 40000) < 40 and sf.min() > 20000, 'screws %s, faces %.0f' % (sf.round(), fa))
# (tightening alone already makes the two patches hold about 480 N sideways against each other, so one slips from about 0.9 kN on, both at 1.9 kN)
R = c('T4 sheared 0.6 kN along x', (600.0, 0, 0), (0, 0, 0)); x = J(R); sf4, fr4 = m.screw_force().copy(), [q['friction_N'] for q in x['screws']]; want('below friction nothing slips, the tab does not touch', not any(q['slipped'] for q in x['screws']) and x['tab']['closed'] == 0 and ck(R, (600.0, 0, 0)), ['%d of %d' % (q['friction_N'], q['limit_N']) for q in x['screws']])
R = c('T5 sheared 8 kN along x', (8000.0, 0, 0)); x = J(R); fr = sum(q['friction_N'] for q in x['screws'])
want('above it both faces slip, friction at its limit, the tab takes the rest', all(q['slipped'] for q in x['screws']) and abs(abs(x['tab']['F_N'][0]) + fr - 8000) < 0.02 * 8000 and ck(R, (8000.0, 0, 0)), 'tab %.0f + friction %.0f' % (abs(x['tab']['F_N'][0]), fr))
want('it has moved by the tab\'s play (%.2f mm) and a little more' % (0.2 + J8.PLAY_EXTRA), all(0.28 < q['slide_mm'] < 0.5 for q in x['screws']), [q['slide_mm'] for q in x['screws']])
lift = P0 * ((45 - 28) + (45 + 28)) / 1e3
for M_, name in ((0.3 * lift, 'small'), (1.3 * lift, 'past lifting off its edge (%.0f N·m)' % lift)):
    R = c('T6 bent %.0f N·m about y' % M_, (0, 0, 0), (0, M_, 0)); x = J(R); fo = sorted(q['faces_N'] for q in x['screws']); sc = sorted(q['screw_N'] for q in x['screws'])
    if name == 'small': want('bent a little: both screws\' faces still press', fo[0] > 0.2 * P0 and ck(R, (0, 0, 0), (0, M_, 0)), fo)
    else: want('%s: one side almost open (prying keeps a little), and its screw pulls harder than its preload' % name, fo[0] < 0.2 * P0 and sc[1] > 1.5 * P0 and ck(R, (0, 0, 0), (0, M_, 0)), '%s faces, %s screws' % (fo, sc))

# the same joint with its screws at their highest force (from here on fea8 tightens the board a second time), then at their lowest again: the two must not touch each other
PH = S8.BY['web'].hi; R = c('T7 tightened to the highest', hi=True)
want('both screws hold %.0f N (the highest) and the faces press with both together' % PH, np.abs(m.screw_force() - PH).max() < 3 and abs(c.faces(('tA', 'tB')) - 2 * PH) < 30, '%s, faces %.0f' % (m.screw_force().round(), c.faces(('tA', 'tB'))))
R = c('T8 the highest, pulled 5 kN', (0, 0, -5000.0), hi=True); sf = m.screw_force(); fa = c.faces(('tA', 'tB'))
want('screws minus faces is the pull; the report says the pull', abs(sf.sum() - fa - 5000) < 12 and 0 < sf.sum() - 2 * PH < 2500 and ck(R, (0, 0, -5000.0)), 'screws %s, faces %.0f' % (sf.round(), fa))
R = c('T9 the highest, sheared 0.6 kN', (600.0, 0, 0), hi=True); hi_lim = min(q['limit_N'] for q in J(R)['screws']); R = c('T10 the lowest again, sheared 0.6 kN', (600.0, 0, 0)); lo_lim = min(q['limit_N'] for q in J(R)['screws'])
want('more clamping holds more (limits %.0f against %.0f N)' % (hi_lim, lo_lim), hi_lim > 1.8 * lo_lim and not any(q['slipped'] for q in J(R)['screws']) and ck(R, (600.0, 0, 0)))
want('back at the lowest: the same answer as T4, before the screws were ever at their highest', np.abs(m.screw_force() - sf4).max() < 1.0 and np.abs(np.array([q['friction_N'] for q in J(R)['screws']]) - fr4).max() < 1.0, '%s against %s' % (m.screw_force().round(1), sf4.round(1)))

# the stress function: the squeeze alone (no load), and how far the load could grow until each element yields
R = c('T11 tightened, for the stress'); Y_ = np.full(len(m.t), 276.0); vm, sq, gr = m.stress(Y_); sq_ok = sq > 1.0
want('no load: the stress is the squeeze, and no load can be grown', np.abs(vm - sq)[sq_ok].max() < 0.5 and gr[sq < 200.0].min() > 20.0 and gr[sq > 280.0].max() == 0.0, 'off by %.3f MPa, least factor %.1f where the squeeze is under 200 MPa; 0 where it alone passes yield (%d elements under the screws)' % (np.abs(vm - sq)[sq_ok].max(), gr[sq < 200.0].min(), (sq > 280.0).sum()))
R = c('T12 pulled 5 kN, for the stress', (0, 0, -5000.0)); vm, sq, gr = m.stress(Y_); A_ = m.tensor(m.states[False][0]); X_ = A_ + gr[None, None, :, None] * (m.tensor(m.u) - A_)
v_ = np.sqrt(0.5 * ((X_[0, 0] - X_[1, 1]) ** 2 + (X_[1, 1] - X_[2, 2]) ** 2 + (X_[2, 2] - X_[0, 0]) ** 2) + 3 * (X_[0, 1] ** 2 + X_[1, 2] ** 2 + X_[0, 2] ** 2)).max(axis=1); q_ = (gr > 0.0) & (gr < 99.0)
want('each element\'s load grown by its own factor: its worst point just yields', q_.sum() > 1000 and np.abs(v_[q_] - 276.0).max() < 0.3, '%d elements, off by at most %.4f MPa; least factor %.2f' % (q_.sum(), np.abs(v_[q_] - 276.0).max(), gr.min()))

# ================================================================ V: squeezed plates
fresh()
P1 = Plate('vP1', 'plate', 'rear', sbox(-45, -35, 45, 35), (0, 0, 0), EX_, EY_, 10.0); P2 = Plate('vP2', 'plate', 'rear', sbox(-45, -35, 45, 35), (0, 0, -50), EX_, EY_, 10.0)
for k, x in ((1, -12.0), (2, 12.0)):
    q = Plate('xb_%d' % k, 'squeezed plate', 'rear', sbox(0, -16.25, 40, 16.25), (x - 4.0, 0, 0), EZ_ * -1.0, EY_, 8.0); assert abs(abs(q.ew @ EX_) - 1) < 1e-9
    if q.w((x, 0, 0)) < 0: q.o = q.o + EX_ * 8.0
for q in (P1, P2): q.hole(0, 0, 13.0)
B.HOLES.append(dict(fid='vbolt', d=12.0, p=[0, 0, 17.5], a=[0, 0, 1], L=80.0, parts={'vP1': 'clr', 'vP2': 'clr'}, kind='hbolt', via=['xb_1', 'xb_2', 'n1', 'n2'], sk='xm'))
B.build_plates(); J8F = J8.fasteners


def two(holes, centre, names, joints, via_near=26.0):                       # this test's bolt squeezes two plates, the board's four
    h = dict(holes[0]); h['via'] = ['xb_1', 'xb_2', 'xb_1', 'xb_2']; out = {}
    ax, o = np.array([0, 0, 1.0]), np.array(h['p']); f = dict(fid='vbolt', sk='xm', d=12, o=o, ax=ax, Ls=80.0, order=['vP1', 'vP2'], csk=False, via=['xb_1', 'xb_2'], end='nut', t_n=2.5, r_n=12.0)
    f['t_w'], f['r_b'] = J8.HEAD['xm']; f['pairs'] = [(a, b) for k in ('xb_1', 'xb_2') for a, b in (('vP1', k), (k, 'vP2'))]
    for a, b in f['pairs']: out.setdefault(tuple(sorted((a, b))), []).append(f)
    return out


J8.fasteners = two; m = model([('vP1', 'xb_1'), ('vP1', 'xb_2'), ('xb_1', 'vP2'), ('xb_2', 'vP2')]); J8.fasteners = J8F; S = m.S; P0 = S8.BY['xm'].lo
on = (S.owner == 'vP2') & (np.abs(np.abs(S.m[0]) - 45.0) < 1e-3); held = (S.owner == 'vP1') & (np.abs(np.abs(S.m[0]) - 45.0) < 1e-3); c = Case(m, on, held, (0, 0, -20.0))
print('V joint: %d dof, %d contact rows, %d friction patches' % (m.N, len(m.kt), len(m.JN.patches)))
top, bot = [('vP1', 'xb_1'), ('vP1', 'xb_2')], [('xb_1', 'vP2'), ('xb_2', 'vP2')]
R = c('V1 tightened'); want('the bolt holds %.0f N; the two plates together press with it at both ends' % P0, abs(m.screw_force()[0] - P0) < 3 and all(abs(sum(c.faces(q) for q in e) - P0) < 30 for e in (top, bot)),
                            '%.0f; %s, %s' % (m.screw_force()[0], [round(c.faces(q)) for q in top], [round(c.faces(q)) for q in bot]))
tot = lambda R, e: sum(np.array(next(x for x in R if not x.get('contact') and F8.key2(x['by'], x['on']) == F8.key2(*q))['F_N']) for q in e)
mom = lambda R, e: sum((lambda x: np.array(x['M_Nm']) + np.cross(np.array(x['at']) - np.array([0, 0, -20.0]), x['F_N']) / 1e3)(next(x for x in R if not x.get('contact') and F8.key2(x['by'], x['on']) == F8.key2(*q))) for q in e)
R = c('V2 sheared 1.5 kN along y', (0, 1500.0, 0)); x = [q for r in R if not r.get('contact') for q in r['screws']]
want('both ends pass the whole shear (besides the bolt\'s pull); no face slides more than 0.005 mm', all(abs(tot(R, e)[1] + 1500) < 8 for e in (top, bot)) and all(q['slide_mm'] < 0.005 for q in x), '%s; friction at most %.0f %% of its limit' % ([tot(R, e).round().tolist() for e in (top, bot)], 100 * max(q['friction_N'] / q['limit_N'] for q in x)) + ', largest slide %.4f mm' % max(q['slide_mm'] for q in x))
R = c('V2b sheared 3 kN along y', (0, 3000.0, 0)); want('the same with the first patches slipping (all of them together hold 5 kN)', all(abs(tot(R, e)[1] + 3000) < 8 for e in (top, bot)), [tot(R, e).round().tolist() for e in (top, bot)])
R = c('V3 twisted 20 N·m about the bolt', (0, 0, 0), (0, 0, 20.0)); want('both ends pass the whole twist', all(abs(mom(R, e)[2] + 20.0) < 0.25 for e in (top, bot)), [mom(R, e).round(2).tolist() for e in (top, bot)])
R = c('V4 sheared 4.5 kN along y (friction holds %.1f kN)' % (J8.MU * P0 / 1e3), (0, 4500.0, 0)); x = [q for r in R if not r.get('contact') for q in r['screws']]
want('close to its limit (4.5 of %.1f kN) every friction patch works' % (J8.MU * P0 / 1e3), all(abs(tot(R, e)[1] + 4500) < 12 for e in (top, bot)), ['%.0f %%' % (100 * q['friction_N'] / q['limit_N']) for q in x])

# ================================================================ S: one screw
fresh()
A = Plate('sA', 'plate', 'rear', sbox(-32, -32, 32, 32), (0, 0, 0), EX_, EY_, 10.0); Bp = Plate('sB', 'thick plate', 'rear', sbox(-32, -32, 32, 32), (0, 0, -20), EX_, EY_, 20.0)
A.hole(0, 0, 10.5); Bp.tap3((0, 0, -1.0), 10)
B.HOLES.append(dict(fid='sbolt_M10x30_1', d=10.0, p=[0, 0, 10.0 + J8.HEAD['bar'][0]], a=[0, 0, 1], L=30.0, parts={'sA': 'clr', 'sB': 'tap'}, kind='shcs', sk='bar'))
B.build_plates(); m = model([('sA', 'sB')]); S = m.S; P0 = S8.BY['bar'].lo
on = (S.owner == 'sA') & (np.abs(np.abs(S.m[0]) - 32.0) < 1e-3); held = (S.owner == 'sB') & (np.abs(np.abs(S.m[0]) - 32.0) < 1e-3); c = Case(m, on, held, (0, 0, 0))
print('S joint: %d dof, %d contact rows, %d friction patches' % (m.N, len(m.kt), len(m.JN.patches))); want('one screw gets three friction sectors', len(m.JN.patches) == 3, len(m.JN.patches))
R = c('S1 tightened'); want('the screw holds %.0f N' % P0, abs(m.screw_force()[0] - P0) < 3, m.screw_force()[0])
R = c('S2 twisted 8 N·m about the screw', (0, 0, 0), (0, 0, 8.0)); x = J(R); want('friction holds the twist: nothing slips, the report says the twist', not any(q['slipped'] for q in x['screws']) and abs(abs(x['M_Nm'][2]) - 8.0) < 0.15, x['M_Nm'])
want('the plates hardly turn', max(q['slide_mm'] for q in x['screws']) < 0.005, [q['slide_mm'] for q in x['screws']])

# ================================================================ W: the same with a loose hardened washer between the plates (as rail, washer and bar at a bar's end)
fresh()
A = Plate('sA', 'plate', 'rear', sbox(-32, -32, 32, 32), (0, 0, 4), EX_, EY_, 10.0); Wp = Plate('sW', 'washer', 'rear', sbox(-14, -14, 14, 14), (0, 0, 0), EX_, EY_, 4.0); Bp = Plate('sB', 'thick plate', 'rear', sbox(-32, -32, 32, 32), (0, 0, -20), EX_, EY_, 20.0)
A.hole(0, 0, 10.5); Wp.hole(0, 0, 10.5); Bp.tap3((0, 0, -1.0), 10)
B.HOLES.append(dict(fid='sbolt_M10x35_2', d=10.0, p=[0, 0, 14.0 + J8.HEAD['bar'][0]], a=[0, 0, 1], L=35.0, parts={'sA': 'clr', 'sB': 'tap'}, fea={'sW': 'wsh'}, kind='shcs', sk='bar'))
B.build_plates(); m = model([('sA', 'sW'), ('sW', 'sB')]); S = m.S; P0 = S8.BY['bar'].lo; two = [('sA', 'sW'), ('sW', 'sB')]
on = (S.owner == 'sA') & (np.abs(np.abs(S.m[0]) - 32.0) < 1e-3); held = (S.owner == 'sB') & (np.abs(np.abs(S.m[0]) - 32.0) < 1e-3); c = Case(m, on, held, (0, 0, 2.0))
jt = lambda R, e: next(x for x in R if not x.get('contact') and F8.key2(x['by'], x['on']) == F8.key2(*e))
print('W joint: %d dof, %d contact rows, %d friction patches' % (m.N, len(m.kt), len(m.JN.patches)))
R = c('W1 tightened'); want('the screw holds %.0f N and both faces of the washer press with it' % P0, abs(m.screw_force()[0] - P0) < 3 and all(abs(c.faces(e) - P0) < 30 for e in two), '%.0f; %s' % (m.screw_force()[0], [round(c.faces(e)) for e in two]))
R = c('W2 sheared 2 kN (friction holds %.1f kN)' % (J8.MU * P0 / 1e3), (2000.0, 0, 0))
want('friction holds it: both faces pass all of it, nothing slips', all(abs(abs(jt(R, e)['F_N'][0]) - 2000.0) < 5 and not any(q['slipped'] for q in jt(R, e)['screws']) for e in two), [jt(R, e)['F_N'] for e in two])
R = c('W3 sheared 6 kN, more than friction holds', (6000.0, 0, 0)); sl = [max(q['slide_mm'] for q in jt(R, e)['screws']) for e in two]; be = [sum(q['bear_N'] for q in jt(R, e)['screws']) for e in two]
want('only the plate slides, until the screw touches its hole (0.25 + %.2f mm); the washer does not slide on the thick plate' % J8.PLAY_EXTRA, 0.34 < sl[0] < 0.50 and sl[1] < 0.02 and not any(q['slipped'] for q in jt(R, two[1])['screws']), 'slides %s mm' % sl)
want('the rest of the load goes through the screw (none of it counts at the washer\'s other face)', be[0] > 1500.0 and be[1] < 1.0 and all(abs(abs(jt(R, e)['F_N'][0]) - 6000.0) < 15 for e in two), 'screw on the holes %s N, joints %s' % ([round(v) for v in be], [jt(R, e)['F_N'][0] for e in two]))
R = c('W4 bent 120 N·m (opens on one side)', (0, 0, 0), (0, 120.0, 0))
want('both faces open on one side and pass the whole moment (with the screw)', all(max(q['open_share'] for q in jt(R, e)['screws']) > 0.1 for e in two), [['%.0f %%' % (100 * q['open_share']) for q in jt(R, e)['screws']] for e in two])

bad = [l for l, k in OK if not k]
print('PASS: %d checks' % len(OK) if not bad else 'WRONG: ' + '; '.join(bad)); sys.exit(1 if bad else 0)
