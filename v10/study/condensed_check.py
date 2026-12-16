"""condensed_check.py — does contact_solver.Condensed give the same answer as the older contact-set solver and as plain solves? (30 Nov, evening)

A small model with everything that is hard in the board's: four elastic blocks stacked with one-sided faces (some with a first gap), two preloaded screws through them,
friction patches with limits (four of them also with a screw that presses on its hole after 0.1-0.15 mm), tabs that touch after 0.3 mm of sliding, and a fifth block that nothing holds but its contacts (0.2 mm from four stops, like the deck in its
slots). It stands on a light support that carries nothing, as the halves do.
For tightening alone, pulling, shearing below and above friction, bending until faces open, and a push that moves the loose block against its stop:
1. the same contact forces, friction forces, screw stretch and energy as ContactSolver.minimise;
2. a plain solve (SuperLU) with the contacts and friction forces it found gives the same answer, and no closed row pulls, no open row overlaps;
3. from five very different starting points (undeformed, the tightened answer, small, large and huge random movements of the blocks) it ends at the same answer;
4. worked out directly from the definitions: the forces on each block add up to zero, and no patch holds more than its limit.
Run: python study/condensed_check.py [pardiso]   (a minute or two). Stops with an error if anything is off."""
import os, sys
import numpy as np, scipy.sparse as sp
from scipy.sparse.linalg import splu
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'model'))
import contact_solver as CS
import skfem as fe
from skfem.helpers import ddot, sym_grad, trace
BACK = CS.Pardiso if 'pardiso' in sys.argv else CS.SuperLU
E, NU, EPS, KFACE, KP = 69e3, 0.33, 1e-5, 2.0e4, 2.0e5; LAM, MU = E * NU / ((1 + NU) * (1 - 2 * NU)), E / (2 * (1 + NU))
OK = []


def want(label, cond, got=''): OK.append((label, bool(cond))); print('   %-86s %s %s' % (label, 'ok' if cond else 'WRONG', got), flush=True)


# ---- blocks: x 0..40, z 0..24, stacked along y; on top of them the loose block, 0.2 mm away from four stops that are glued to the block under it (nodes face each other: no false moment)
grid = lambda a, b, n: np.linspace(a, b, n + 1)
BOX = [((0, 40), (0, 6), (0, 24)), ((0, 40), (6, 12), (0, 24)), ((0, 40), (12, 18), (0, 24)), ((0, 40), (18, 26), (0, 24)), ((8, 32), (26, 31), (8, 16)),
       ((4, 7.8), (26, 31), (8, 16)), ((32.2, 36), (26, 31), (8, 16)), ((8, 32), (26, 31), (4, 7.8)), ((8, 32), (26, 31), (16.2, 20))]
ms, off, lab = [], 0, []
for k, (bx, by, bz) in enumerate(BOX):
    m = fe.MeshTet.init_tensor(grid(*bx, round((bx[1] - bx[0]) / 4)), grid(*by, 2), grid(*bz, round((bz[1] - bz[0]) / 4))); ms.append(m); lab += [k] * m.t.shape[1]
P = np.hstack([m.p for m in ms]); T, o = [], 0
for m in ms: T.append(m.t + o); o += m.p.shape[1]
T = np.hstack(T); lab = np.array(lab); mesh = fe.MeshTet(P, T); ib = fe.Basis(mesh, fe.ElementVector(fe.ElementTetP2()), intorder=2); nd = ib.nodal_dofs; N = ib.N
npart = np.zeros(P.shape[1], int); o = 0
for k, m in enumerate(ms): npart[o:o + m.p.shape[1]] = k; o += m.p.shape[1]


@fe.BilinearForm
def el(u, v, w): a, b = sym_grad(u), sym_grad(v); return 2.0 * MU * ddot(a, b) + LAM * trace(a) * trace(b)


K0 = el.assemble(ib).tocsr()
key, glue = {}, []
for i in range(P.shape[1]): key.setdefault(tuple(np.round(P[:, i], 6)), []).append(i)
rows, n, g0 = [], [], []
for q, ids in key.items():
    if len(ids) == 2:                                                   # two blocks meet here: a row along y
        a, b = sorted(ids, key=lambda i: npart[i])
        if npart[b] == 4 or npart[b] <= 3: rows.append((b, a)); n.append((0, 1, 0)); g0.append(0.0)
for i in np.where((npart >= 5) & (P[1] < 26.001))[0]:                   # the stops are glued to the block under them: each of their lowest nodes to the nearest three
    d = np.where(npart == 3)[0]; j = d[np.argmin(np.linalg.norm(P[:, d] - P[:, [i]], axis=0))]; glue.append((i, j))
rng = np.random.default_rng(3); g0 = np.array(g0); y_ = P[1, [r[0] for r in rows]]; top_ = np.abs(y_ - 18.0) < 1e-6
g0[top_] = np.where(rng.random(int(top_.sum())) < 0.4, 0.002 * rng.random(int(top_.sum())), 0.0)          # a face that is not quite flat
for part, ax, at_, me in ((5, 0, 7.8, 8.0), (6, 0, 32.2, 32.0), (7, 2, 7.8, 8.0), (8, 2, 16.2, 16.0)):
    for i in np.where((npart == 4) & (np.abs(P[ax] - me) < 1e-6))[0]:
        o_ = [c for c in range(3) if c != ax]; j = np.where((npart == part) & (np.abs(P[ax] - at_) < 1e-6) & (np.linalg.norm(P[o_] - P[o_][:, [i]], axis=0) < 1e-6))[0]
        if len(j): w3 = [0.0] * 3; w3[ax] = np.sign(me - at_); rows.append((i, int(j[0]))); n.append(w3); g0 = np.append(g0, 0.2)
assert (g0 == 0.2).sum() >= 24, (g0 == 0.2).sum()
for yy in (6.0, 12.0, 18.0):                                            # tabs: at the stack's four corners, every sideways direction, after 0.3 mm
    for q, ids in key.items():
        if len(ids) == 2 and abs(q[1] - yy) < 1e-6 and q[0] in (0.0, 40.0) and q[2] in (0.0, 24.0):
            a_, b_ = sorted(ids, key=lambda i: npart[i])
            for v_ in ((1.0, 0, 0), (-1.0, 0, 0), (0, 0, 1.0), (0, 0, -1.0)): rows.append((b_, a_)); n.append(v_); g0 = np.append(g0, 0.3)
rows, n = np.array(rows), np.array(n, float); R = len(rows); kt = np.where(g0 >= 0.25, 1.0e4, np.where(g0 >= 0.15, 2.0e3, KFACE)) * (0.5 + rng.random(R))
col = lambda ii, jj, w3: sp.csc_matrix((np.concatenate([w3[:, c] for c in range(3)] + [-w3[:, c] for c in range(3)]), (np.concatenate([nd[c, ii] for c in range(3)] + [nd[c, jj] for c in range(3)]),
                                                                                                       np.tile(np.arange(len(ii)), 6))), shape=(N, len(ii)))
V = col(rows[:, 0], rows[:, 1], n)
# friction patches: the mean sliding of a group of face rows, along x and z; 2 per face of the stack
pat = []
for k, yy in enumerate((6.0, 12.0, 18.0)):
    for lo, hi in ((0, 19), (21, 40)):
        ids = [r for r in range(R) if abs(P[1, rows[r, 0]] - yy) < 1e-6 and n[r, 1] == 1 and lo <= P[0, rows[r, 0]] <= hi]; pat.append(ids)
Vf = []
for ids in pat:
    for c in (0, 2):
        w3 = np.zeros((len(ids), 3)); w3[:, c] = 1.0 / len(ids); Vf.append(col(rows[ids, 0], rows[ids, 1], w3) @ np.ones((len(ids), 1)))
Vf = sp.csc_matrix(np.hstack([np.asarray(v) for v in Vf])); kf = np.full(len(pat), KP)
# screws: the lowest block's bottom to the top of the stack, at two places: a spring along y between two small groups of nodes
Vs, ks = [], np.array([6.0e4, 6.0e4])
for x0 in (4.0, 36.0):
    v = np.zeros((N, 1))
    for yy, part, s_ in ((26.0, 3, 1.0), (0.0, 0, -1.0)):
        ids = np.where((npart == part) & (np.abs(P[1] - yy) < 1e-6) & (np.hypot(P[0] - x0, P[2] - 12.0) < 4.6))[0]; assert len(ids) > 2; v[nd[1, ids], 0] += s_ / len(ids)
    Vs.append(v)
Vs = np.hstack(Vs); K0 = K0 + sp.csr_matrix(Vs @ np.diag(ks) @ Vs.T)
for i, j in glue:
    for c in range(3): g_ = sp.csc_matrix(([1.0, -1.0], ([nd[c, i], nd[c, j]], [0, 0])), shape=(N, 1)); K0 = K0 + 1e4 * (g_ @ g_.T)
for i, cs in ((int(np.argmin(np.linalg.norm(P - np.array([[0], [0], [0]]), axis=0))), (0, 1, 2)), (int(np.argmin(np.linalg.norm(P - np.array([[40], [0], [0]]), axis=0))), (1, 2)),
              (int(np.argmin(np.linalg.norm(P - np.array([[0], [0], [24]]), axis=0))), (1,))):
    for c in cs: K0 = K0 + sp.csr_matrix(([1e3], ([nd[c, i]], [nd[c, i]])), shape=(N, N))          # a light support at six dofs: the loads balance, so it carries nothing
K0 = K0.tocsr(); SUP = [(0, 0, 0), (40, 0, 0), (0, 0, 24)]
X, comp = ib.doflocs, np.arange(N) % 3; Bm = np.zeros((N, 6)); x, y, z = X
for c in range(3): Bm[comp == c, c] = 1
Bm[comp == 0, 3], Bm[comp == 1, 3] = -y[comp == 0], x[comp == 1]; Bm[comp == 1, 4], Bm[comp == 2, 4] = -z[comp == 1], y[comp == 2]; Bm[comp == 0, 5], Bm[comp == 2, 5] = z[comp == 0], -x[comp == 2]
Q = np.linalg.qr(Bm)[0]


def load(parts):
    """forces (N) spread over a block's nodes in a box; the whole made to balance"""
    f = np.zeros(N)
    for part, sel, F in parts:
        ids = np.where((npart == part) & sel(P))[0]
        for c in range(3): f[nd[c, ids]] += F[c] / len(ids)
    return f - Q @ (Q.T @ f)


top, bot = (lambda p: p[1] > 25.9), (lambda p: p[1] < 0.1); S0 = np.array([4000.0, 5000.0]); pre = -Vs @ S0
end = lambda p: p[0] > 39.9
CASES = [('tightened', load([])), ('pulled 3 kN at one end', load([(3, end, (0, 3000.0, 0)), (0, end, (0, -3000.0, 0))])), ('sheared 300 N', load([(2, end, (300.0, 0, 0)), (0, bot, (-300.0, 0, 0))])),
         ('sheared 6 kN', load([(2, end, (5200.0, 0, 3000.0)), (0, bot, (-5200.0, 0, -3000.0))])), ('loose block pressed down and pushed', load([(4, lambda p: p[1] > 30.9, (40.0, -500.0, -9.0)), (0, bot, (-40.0, 500.0, 9.0))])),
         ('loose block pushed sideways, hardly pressed', load([(4, lambda p: p[1] > 30.9, (-2.0, -5.0, 1.0)), (0, bot, (2.0, 5.0, -1.0))]))]
cap = np.array([600.0, 900.0, 500.0, 800.0, 30.0, 0.0]); play, kb = np.array([0.1, 0.1, np.inf, np.inf, 0.15, 0.15]), np.array([8e4, 8e4, 0.0, 0.0, 5e4, 5e4]); fric = dict(V=Vf, k=kf, play=play, kb=kb); quiet = lambda s: None
print('model: %d dof, %d contact rows, %d patches; solver under test on %s' % (N, R, len(kf), BACK.__name__), flush=True)
D = CS.Condensed(K0, V, kt, EPS, backend=BACK, fric=fric, log=print); VT, VfT = V.T.tocsr(), Vf.T.tocsr()
energy = lambda u, f: float(0.5 * u @ (K0 @ u) - f @ u + 0.5 * (kt * np.minimum(g0 + VT @ u, 0.0) ** 2).sum() + sum((lambda d, k, c_, p_, b_: (0.5 * k * d * d if k * d <= c_ else c_ * d - 0.5 * c_ * c_ / k) + (0.5 * b_ * (d - p_) ** 2 if d > p_ and b_ > 0 else 0.0))(
    float(np.hypot(*q)), k, c_, p_, b_) for q, k, c_, p_, b_ in zip((VfT @ u).reshape(-1, 2), kf, cap, play, kb)))
prev, first, tight, nb_ = None, g0 <= 0, None, 0
rest_ = load([(4, lambda p: p[1] > 30.9, (0, -5.0, 0)), (0, bot, (0, 5.0, 0))])          # the loose block always lies on the stack: otherwise where it floats is arbitrary
for name, f in CASES:
    f = f + pre + rest_; u, A, info = D.minimise(f, g0, cap=cap, tol_N=1e-3, u0=prev, quiet=True)
    old = CS.ContactSolver(K0, V, kt, EPS, backend=BACK, log=quiet, fric=fric); v, B, inf2 = old.minimise(f, g0, first, tol_N=1e-4, cap=cap, max_it=400)
    tight = u if tight is None else tight; gu, gv = g0 + VT @ u, g0 + VT @ v; cu, cv = kt * np.minimum(gu, 0), kt * np.minimum(gv, 0); fu, fv = D.friction((VfT @ u).reshape(-1, 2), cap)[0], D.friction((VfT @ v).reshape(-1, 2), cap)[0]
    print('%s: %d steps (the older solver: %d, %s); %d of %d rows closed, %.0f N pressing in all, %d patches slip' % (name, info['steps'], inf2['steps'], 'settled' if inf2['converged'] else 'NOT settled', A.sum(), R, -cu.sum(),
          D.friction((VfT @ u).reshape(-1, 2), cap)[2].sum()), flush=True)
    want('settled', info['converged'], info['worst_N'])
    if inf2['converged']: want('same contact forces, friction, energy as the older solver', np.abs(cu - cv).max() < 0.05 and np.abs(fu - fv).max() < 0.05 and abs(energy(u, f) - energy(v, f)) < 1e-7 * abs(energy(v, f)),
                               '%.1e N, %.1e N, %.1e' % (np.abs(cu - cv).max(), np.abs(fu - fv).max(), abs(energy(u, f) / energy(v, f) - 1)))
    else: want('energy no higher than the older solver\'s', energy(u, f) <= energy(v, f) + 1e-9, '%.9e, %.9e' % (energy(u, f), energy(v, f)))
    Va = V[:, np.where(A)[0]]; qu = (VfT @ u).reshape(-1, 2); Hu = D.friction(qu, cap)[1]          # (with the patches' stiffness there: screws on their holes may be all that holds a block sideways)
    K = (K0 + Va @ sp.diags(kt[A]) @ Va.T + Vf @ sp.block_diag(list(Hu)) @ Vf.T + EPS * sp.identity(N)).tocsc(); pl = splu(K).solve(f - Va @ (kt[A] * g0[A]) - Vf @ (fu - np.einsum('gij,gj->gi', Hu, qu)).ravel()); gp = g0 + VT @ pl
    want('a plain solve with these contacts and friction forces agrees; nothing pulls or overlaps', np.abs(kt * np.where(A, gp - gu, 0)).max() < 0.1 and (kt * np.where(A, np.maximum(gp, 0), np.maximum(-gp, 0))).max() < 0.1,
         '%.1e N, %.1e N' % (np.abs(kt * np.where(A, gp - gu, 0)).max(), (kt * np.where(A, np.maximum(gp, 0), np.maximum(-gp, 0))).max()))
    rr = K0 @ u - f + V @ cu + Vf @ fu.ravel(); net = [np.abs([rr[nd[c, npart == k]].sum() for c in range(3)]).max() for k in range(len(BOX))]
    want('worked out on the full model: nothing left over', np.abs(rr).sum() < 0.02, '%.1e N' % np.abs(rr).sum())
    lim = np.linalg.norm(fu - D.bearing((VfT @ u).reshape(-1, 2)), axis=1) - cap; nb_ += int((np.linalg.norm(D.bearing((VfT @ u).reshape(-1, 2)), axis=1) > 1.0).sum()); want('no patch\'s friction holds more than its limit', lim.max() < 1e-6, '%.1e' % lim.max())
    far = []
    for k_ in range(5):                                                  # undeformed; the first case's answer; small, large and huge random movements of the whole blocks
        st = None if k_ == 0 else tight if k_ == 1 else (0.05, 1.0, 30.0)[k_ - 2] * (rng.random((len(BOX), 3)) - 0.5)[npart]
        u0_ = st if st is None or st.ndim == 1 else np.zeros(N)
        if k_ > 1:
            for c in range(3): u0_[nd[c]] = st[:, c]
        u2, A2, i2 = D.minimise(f, g0, cap=cap, tol_N=1e-3, u0=u0_, quiet=True); c2 = kt * np.minimum(g0 + VT @ u2, 0); far.append((np.abs(c2 - cu).max(), i2['steps'], i2['converged']))
    want('the same from five other starts', all(q[0] < 0.05 and q[2] for q in far), '%.1e N; steps %s' % (max(q[0] for q in far), [q[1] for q in far]))
    prev = u
want('in some cases screws press on their holes', nb_ >= 2, nb_)
bad = [l for l, k in OK if not k]; print('PASS: %d checks' % len(OK) if not bad else 'WRONG: %s' % bad); sys.exit(1 if bad else 0)
