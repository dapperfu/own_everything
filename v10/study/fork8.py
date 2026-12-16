"""fork8.py — the fork at full lean and full lock (1 Dec 2026: the leg joints). The big model (model/fea8.py) has the wheel straight ahead. When the wheel is turned
it also lies over, so a load that presses straight down on the deck pushes the wheel sideways: more sideways bending at the legs' feet than in LC2 / LC5.

Parts: crown, both legs, the axle and the bearing (with its spacer rings), joined as in the big model (same code, same screws, same friction, lowest clamping forces; LC2 and LC8 also with
the highest). The bearing's inner ring holds it, where the front plate sits.
Loads, in the wheel's own frame (the fork turns with the wheel):
  LC2, LC5  the big model's side loads: the answers must agree with it (the check that this small model is right)
  LC8       balanced turn: the board leans 40 degrees, the wheel is at its stop (V9: 65; V8 42), 2.05 g along the deck's middle plane (a steady 40 degree turn is 1.31 g): needs 1.5
  LC9       the same lean and lock, but the weight straight down at 1.5 g (slow, the rider upright over the tilted board): needs 1.5
  LC10      the same lean, the weight straight down at 2.05 g, and the wheel where it settles (settled(): there the ground's pull on it equals the centring spring's, plus 1 degree;
            V9 17, V8 14 by hand where this gives 13): needs 1.5
            (at full lock the ground and the spring both push the wheel back: it can be there only for a moment, so LC8 and LC9 are on the safe side)
  each to both sides. The wheel spins freely: the ground cannot push it along its rolling direction, and nothing turns it about its axle.
Run: python study/fork8.py [--hand]   -> ../out/fork8.json   (FEA_H, FEA_JREF as for the big model; FEA_BACKEND=superlu on a Mac). Exits 1 if anything is below its limit."""
import os, sys, math, json, time
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'model'))
os.environ.setdefault('FEA_H', '6'); os.environ.setdefault('FEA_JREF', '2.5')
import cad8
import cad8_base as B, cad8_front as FR
LEAN, LOCK, R_RIM, R_TUBE = 40.0, float(B.DES['DELTA_MAX']), 75.0, 25.0          # (V9: the stop is at DELTA_MAX, 65; V8 had 42 typed in)
G_TURN, G_DOWN = 2.05, 1.5


def rot(ax, deg):
    a = math.radians(deg); K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]]); return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K


def settled(g=G_TURN):
    """the steering angle where the ground's torque about the axis (the leaning wheel's weight straight down, at its round tyre's contact) drops to the centring spring's
    (design8.steer_torque with the softest allowed spring, 10 % low), rounded up, plus 1 degree"""
    import design8 as D8
    LD = B.DES['LOADS']; W1 = (LD['payload'] + LD['board']) * 9.81 / 2; U = np.asarray(B.UV, float); A = np.array([B.W, B.Y0, 0.0]); G0 = np.asarray(B.GV, float); EZ = np.array([0, 0, 1.0])
    for a10 in range(0, int(10 * LOCK) + 1, 5):
        a = a10 / 10.0; R = rot(U, a); gn = np.array([0, math.cos(math.radians(LEAN)), math.sin(math.radians(LEAN))]); wn = R @ EZ; cen = G0 + R @ (A - G0)
        d = -gn + (gn @ wn) * wn; d /= np.linalg.norm(d); P = cen + R_RIM * d - R_TUBE * gn; F = g * W1 * gn; roll = np.cross(wn, d); F = F - (F @ roll) * roll
        if float(np.cross(P - G0, F) @ U) / 1000.0 <= D8.steer_torque(a, k=min(sp['k_range'][0] for sp in D8.SPRINGS.values()) * 0.9): return float(math.ceil(a) + 1.0)          # (V10: the softest spring, 10 % low: it lets the wheel turn furthest)
    return LOCK


SETTLED = settled()



def cases():
    """(name, needs, force on the wheel, the point it acts at), in the frame of the straight-ahead wheel"""
    LD = B.DES['LOADS']; W1 = (LD['payload'] + LD['board']) * 9.81 / 2; U = np.asarray(B.UV, float); A = np.array([B.W, B.Y0, 0.0]); G0 = np.asarray(B.GV, float); EZ = np.array([0, 0, 1.0])
    out = [('LC2 side load', 1.5, np.array([0, 2.05 * W1, -1.03 * W1]), np.array([B.W, 0.0, 0.0])), ('LC5 side load, other way', 1.5, np.array([0, 2.05 * W1, 1.03 * W1]), np.array([B.W, 0.0, 0.0]))]
    for k, lock, g, nm in ((8, LOCK, G_TURN, 'full lock to the %s, balanced turn'), (9, LOCK, G_DOWN, 'full lock to the %s, weight straight down'), (10, SETTLED, G_TURN, 'steered %.0f degrees to the %%s, weight straight down' % SETTLED)):
        for sg, side in ((1.0, 'left'), (-1.0, 'right')):                     # leaning to the left (the ground's normal tips to the right, +z) the wheel steers to the left: a positive turn about U
            R = rot(U, sg * lock); gn = np.array([0, math.cos(math.radians(LEAN)), sg * math.sin(math.radians(LEAN))]); wn = R @ EZ; cen = G0 + R @ (A - G0)
            d = -gn + (gn @ wn) * wn; d /= np.linalg.norm(d); P = cen + R_RIM * d - R_TUBE * gn          # where the round tyre touches
            F = g * W1 * (np.array([0, 1.0, 0]) if k == 8 else gn); roll = np.cross(wn, d); F = F - (F @ roll) * roll          # a free wheel takes no force along its rolling direction
            out.append((('LC%d ' % k) + nm % side, 1.5, R.T @ F, G0 + R.T @ (P - G0)))
    return out


def at_crown(F, P):
    """what reaches the crown's front face (N, N·m): side force, force in the wheel's plane; sideways bending (about n), bending in the wheel's plane (about z), twist (about t)"""
    t, n = FR.xy2tn(P[0], P[1]); U, N_ = np.asarray(B.UV), np.asarray(B.NV); f = np.array([F @ U, F @ N_, F[2]]); r = np.array([t - FR.T_CR[0], n, P[2]])
    ax = FR.xy2tn(B.W, B.Y0); fp = f[:2]; ra = np.array([ax[0] - FR.T_CR[0], ax[1]])                                       # in its plane, a free wheel's force goes through the axle
    return float(f[2]), float(np.hypot(*fp)), (f[2] * r[0] - f[0] * r[2]) / 1e3, (ra[0] * fp[1] - ra[1] * fp[0]) / 1e3, (f[1] * r[2] - f[2] * r[1]) / 1e3


def solve():
    import fea8 as F8, fem8 as M8
    from scipy.spatial import cKDTree
    key = F8.key2; F8.PLATES_OF['fork'] = ['crown', 'leg_l', 'leg_r']; F8.JOINTS['fork'] = [('crown', 'leg_l'), ('crown', 'leg_r'), ('plug:brg', 'crown')]
    full = F8.bodies('front'); F8.bodies = lambda half: [b for b in full if b[0] in ('crown', 'leg_l', 'leg_r', 'plug:brg', 'plug:axf')]
    m = F8.Model('fork'); S = m.S; U = np.asarray(B.UV); p, t, lab, names = m.p, m.t, m.lab, m.names; cen = p[t].mean(axis=1); Rp = F8.yields(m, cen)
    hub = B.DES['PARTS']['hubF_W'] / 2; seat = S.cyl('plug:axf', (B.W, B.Y0, 0.0), F8.EZ, 7.0, -hub, hub, tol=0.4); tm = U @ (S.m - F8.M8_g0())
    ring = (S.owner == 'plug:brg') & (U @ S.n > 0.95) & (np.abs(tm - FR.T_P0[0]) < 0.2)
    assert seat.any() and S.area[ring].sum() > 1500.0, 'the axle seat or the bearing\'s face is missing'
    cs = (S.m[:, seat] * S.area[seat]).sum(axis=1) / S.area[seat].sum(); plug = np.array([n.startswith('plug:') for n in names]); flat_t = {q.id: q.t for q in B.PLATES}
    touch = np.unique(np.concatenate([m.glue[:, 0].astype(int), m.C['rows'][:, 0].astype(int), m.JN.nodes()])); dj = cKDTree(p[touch]).query(cen, k=1, distance_upper_bound=20.0)[0]
    flat = M8.tet_quality(p, t) < 0.1; bc = np.isfinite(cKDTree(S.m[:, seat | ring].T).query(cen, k=1, distance_upper_bound=5.0)[0])
    glue_nodes = np.unique(np.concatenate([m.glue[:, 0].astype(int)] + [m.glue[:, 1 + c].astype(int)[m.glue[:, 4 + c] > 1e-6] for c in range(3)])); out = []
    todo = [(c, False) for c in cases()] + [(c, True) for c in cases() if c[0][:3] in ('LC2', 'LC8')]
    for (nm, req, F, P), high in todo:
        M = np.cross(P - cs, F); M[2] = 0.0                                                                                # (nothing turns the wheel about its axle)
        Mr = -M; info = m.settle([(S.facets(seat), M8.remote(S, seat, F, M, cs)), (S.facets(ring), M8.remote(S, ring, -F, Mr, cs))], 0.0, high)
        vm, sq, grow = m.stress(Rp, high); g = m.opening(m.u); left = float(np.abs(m.dc.residual(m.u, m.f, m.g0, m.cap)).sum()); sup = float(np.abs(F8.K_SUP * (m.Sup.T @ m.u)).max())
        info['converged'] = bool(info['converged'] and left <= 5.0 and sup <= 5.0); ratio = vm / Rp if high else np.maximum(vm / Rp, 1.0 / np.maximum(grow, 1e-3))
        rw = m.C['rows'][m.active]; push = np.unique(np.concatenate([glue_nodes, m.JN.nodes(), rw[:, 0].astype(int)] + [rw[:, 1 + c].astype(int)[rw[:, 4 + c] > 1e-6] for c in range(3)]))
        dp = cKDTree(p[push]).query(cen, k=1, distance_upper_bound=15.0)[0]; per = {}
        for k, n in enumerate(names):
            if plug[k]: continue
            th = flat_t[n]; near = dj <= min(10.0, max(5.0, 2.0 * th)); mine = lab == k; row = dict(mat=m.mats[n], t=th)                # (read as in the big model)
            for what, z in (('far', mine & ~near & ~bc & ~flat), ('beside', mine & near & ~bc & ~flat & (dp > 0.4 * th))):
                if z.any():
                    j = np.where(z)[0][np.argmax(ratio[z])]; row[what] = dict(vm=round(float(vm[j]), 1), tight=round(float(sq[j]), 1), grow=round(float(grow[j]), 2), Rp=float(Rp[j]), fs=round(float(1 / max(ratio[j], 1e-9)), 2),
                                                                              at=[round(float(v), 1) for v in cen[j]], tn=[round(float(v), 1) for v in FR.xy2tn(cen[j][0], cen[j][1])])
            row['fs'] = min(row[q]['fs'] for q in ('far', 'beside') if q in row); per[n] = row
        rep = [x for x in m.report()]; J = [x for x in rep if not x.get('contact')]
        bear = [('screw on its hole', round(q['bear_N']), x['by'], x['on'], q['fid']) for x in J for q in x['screws'] if q['bear_N'] > 1.0]
        c = dict(case=nm, req=F8.HI_REQ if high else req, req0=req, clamp='high' if high else 'low', parts=per, joints=rep, slides=bear, tabs=[], contact=info)
        c['low'], c['slid'], c['pressed'] = F8.low_parts(c), F8.slides_over(c), F8.pressures_over(c); out.append(c)
        print('%s%s: %s' % (nm, ', highest clamping' if high else '', 'settled' if info['converged'] else 'DID NOT SETTLE'), flush=True)
        for n in sorted(per, key=lambda n: per[n]['fs']): print('     %-6s %.2f  %s' % (n, per[n]['fs'], '; '.join('%s %.0f MPa (%.0f squeeze, load x %.2f) at t %.0f n %.0f z %.0f' % (q, r['vm'], r['tight'], r['grow'], *r['tn'], r['at'][2]) for q, r in per[n].items() if q in ('far', 'beside'))), flush=True)
        for x in J: print('     joint %s on %s: F %s N, M %s N·m; least faces %d N, most %.0f %% open, slides %.3f mm (limit %.2f)' % (
            x['by'], x['on'], np.round(x['F_N']).tolist(), x['M_Nm'], min(q['faces_N'] for q in x['screws']), 100 * max(q['open_share'] for q in x['screws']), *F8.slide_of(x, req, rep)), flush=True)
    bad = [c['case'] + (' (highest clamping)' if c['clamp'] == 'high' else '') for c in out if c['low'] or c['slid'] or c['pressed'] or not c['contact']['converged']]
    json.dump(dict(version=F8.VERSION, joints=F8.J8.settings(), mesh=dict(h=F8.H, jref=F8.JREF), prints=F8.prints(m.shapes), lean=LEAN, lock=LOCK, settled=SETTLED, g_turn=G_TURN, g_down=G_DOWN, cases=out, bad=bad, ok=not bad),
              open(os.path.join(HERE, '..', 'out', 'fork8.json'), 'w'), default=float)
    print('FORK %s' % ('PASSES: %d cases' % len(out) if not bad else 'FAILS: ' + ', '.join(bad))); return not bad


if __name__ == '__main__':
    cad8.build(); base = None
    for nm, _, F, P in cases():
        x = at_crown(F, P); base = base or x
        print('%-44s side %6.0f N, in its plane %5.0f N | at the crown: sideways %6.1f (%.2f x LC2), in plane %6.1f, twist %6.1f N·m | touches at z %.1f' % ((nm,) + x[:3] + (abs(x[2] / base[2]),) + x[3:] + (P[2],)))
    if '--hand' not in sys.argv: sys.exit(0 if solve() else 1)
