"""contact_solver.py — the stress model's direct solver for changing contact sets (29 Nov 2026, night).

Solves (K0 + kt · V_A V_Aᵀ + eps · I) x = f for one contact set A after another (V: one column per contact row, A: which rows are closed).
One factorization holds the BASE set. Another set differs from it in some rows S (opened: -kt, closed: +kt) and is solved exactly with the Woodbury identity:
    x = x0 - Z_S (D⁻¹ + V_Sᵀ Z_S)⁻¹ V_Sᵀ x0,   x0 = Kb⁻¹ f,   Z_S = Kb⁻¹ V_S,   D = diag(±kt)
Until now the base was ALWAYS every row closed and Z was stored for EVERY row (dof × rows × 8 bytes), then its open columns were copied again at each solve.
With the rail tabs back, the rear half has 5652 rows: 75 GB + up to 75 GB for the copy + PARDISO's factors, on a 123 GB server (two earlier runs had already
run out of memory). In the last runs only 135-279 of 2100-2700 rows were closed at the end. Now a response is computed only when its row first differs
from the base, nothing is copied, and past max_cols responses the solver factorizes again at the current set (a new base; the old responses are freed).
minimise() finds the contact set itself (29 Nov, after the first run of the screwed rear half). The old loop released rows that pull, closed rows that
overlap, and FROZE any row that flipped 4 times; its stopping rule allowed 0.3 % of ALL rows to be wrong (16, once the tabs had tripled the rows). It
ended LC1 with 60 contacts pulling 3.7 kN in all. One-sided frictionless contact is the minimum of one convex energy, so the set is found by Newton
steps on it, each with an exact line search: the energy falls at every step, so the sets cannot cycle and nothing has to be frozen.
Checked against plain solves by study/contact_solver_check.py; every final solve in fea7.py also prints its residual (what the eps springs carry).
30 Nov: (a) every contact row can have its own stiffness; (b) friction patches: each holds the two parts together sideways with a stiffness k, up to a
limit ("cap", N); past it the patch slips and keeps pushing back with exactly that force. A patch's energy is k·d²/2 up to the limit and then rises in a
straight line, so with given limits the total stays convex: still one answer, found the same way. The base always holds every patch (so it is never
loose), and a slipping patch is just two more changed columns. Limits that follow the pressing force (Coulomb) are the caller's loop (fea7.settle).
30 Nov (2): a base in which a part is almost loose (a pin that only touches its hole, held by the eps springs alone) answers with a huge drift, up to 48 m,
and every other set's answer is that drift minus one almost as large. The solver's rounding then left up to 9 and 506 N on the wrong side of the contacts in
study/pin_contact_check.py, on the server's PARDISO (a deliberately inexact solver shows it on any: contact_solver_check.py part 5). When the
base's answer moves any contact or friction patch more than DRIFT mm, solve() factorizes the set itself and solves it directly. (Comparing the two whole answers
instead missed it: a loose part can also drift sideways in the final answer.) Correcting each solve (iterative refinement) was tried first and taken
out: each answer got its own rounding, so the huge terms cancelled worse, and cases that had settled no longer did."""
import time
import numpy as np
import scipy.sparse as sp


class Pardiso:
    """Intel MKL PARDISO (the Linux server): symmetric positive definite, upper triangle"""
    def __init__(self, K):
        import pypardiso
        self.K = sp.triu(K, format='csr'); self.K.sort_indices(); self.ia = self.ja = None; self.s = pypardiso.PyPardisoSolver(mtype=2); self.s.factorize(self.K)

    def _call(self, phase, b, x):
        """pypardiso's own call to PARDISO, without hashing the whole matrix again and turning the answer round each time"""
        import ctypes as C
        s = self.s; err = C.c_int32(0); ip, fp = C.POINTER(C.c_int32), C.POINTER(C.c_double); assert b.flags.f_contiguous and x.flags.f_contiguous and x.shape == b.shape and b.shape[0] == self.K.shape[0]
        if self.ia is None: self.ia, self.ja = self.K.indptr.astype(np.int32) + 1, self.K.indices.astype(np.int32) + 1
        s.set_phase(phase)
        s._mkl_pardiso(s.pt.ctypes.data_as(C.POINTER(s._pt_type[0])), C.byref(C.c_int32(1)), C.byref(C.c_int32(1)), C.byref(C.c_int32(s.mtype)), C.byref(C.c_int32(s.phase)),
                       C.byref(C.c_int32(self.K.shape[0])), self.K.data.ctypes.data_as(fp), self.ia.ctypes.data_as(ip), self.ja.ctypes.data_as(ip), s.perm.ctypes.data_as(ip),
                       C.byref(C.c_int32(1 if b.ndim == 1 else b.shape[1])), s.iparm.ctypes.data_as(ip), C.byref(C.c_int32(s.msglvl)), b.ctypes.data_as(fp), x.ctypes.data_as(fp), C.byref(err))
        if err.value: raise RuntimeError('PARDISO phase %d: error %d' % (phase, err.value))
        return x

    def solve(self, B):
        b = np.asfortranarray(np.asarray(B, float)); return self._call(33, b, np.zeros_like(b, order='F'))

    def solve_quick(self, B, half, out):
        """without PARDISO's own refinement (phase 33 works out b - A x again on one core: with many columns that took 5 times as long as the solve itself): forward, then
        backward. half, out: ready arrays like B"""
        self._call(331, B, half); return self._call(333, half, out)

    def free(self):
        try: self.s.free_memory(everything=True)
        except Exception as e: print('     WARNING: PARDISO did not free its factors (%s): memory may grow with each new base' % e, flush=True)
        self.K = self.ia = self.ja = None


class SuperLU:
    """scipy's own direct solver: only for small checks (no PARDISO on Apple Silicon)"""
    def __init__(self, K):
        from scipy.sparse.linalg import splu
        self.lu = splu(K.tocsc())

    def solve(self, B): return self.lu.solve(np.asarray(B, float))
    def solve_quick(self, B, half, out): out[:] = self.lu.solve(np.asarray(B, float)); return out

    def free(self): self.lu = None


class ContactSolver:
    def __init__(self, K0, V, kt, eps=1e-5, max_cols=1500, backend=Pardiso, block=256, log=None, fric=None):
        """V: one column per contact row; kt: their stiffness (one number, or one per row). fric: dict(V=, k=) with TWO columns per friction patch (its
        sliding along two directions at right angles) and one stiffness per patch"""
        self.K0, self.V, self.VT = K0.tocsr(), V.tocsc(), V.T.tocsr()
        self.N, self.R = V.shape
        self.kt = np.broadcast_to(np.asarray(kt, float), (self.R,)).copy()
        self.kf = np.asarray(fric['k'], float).copy() if fric else np.zeros(0)
        self.Vf = fric['V'].tocsc() if fric else sp.csc_matrix((self.N, 0))
        n_ = len(self.kf); self.play = np.asarray(fric['play'], float) if fric and 'play' in fric else np.full(n_, np.inf)          # a screw in its hole: past this much sliding (in any direction)
        self.kb = np.asarray(fric['kb'], float) if fric and 'kb' in fric else np.zeros(n_)                                       # it pushes back with this stiffness, on top of the friction
        self.G_, self.VfT = len(self.kf), self.Vf.T.tocsr()
        assert self.Vf.shape == (self.N, 2 * self.G_), 'friction: %s columns for %d patches' % (self.Vf.shape, self.G_)
        self.W = sp.hstack([self.V, self.Vf], format='csc') if self.G_ else self.V; self.WT = self.W.T.tocsr()     # contact rows first, then the patches' pairs
        self.eps, self.max_cols, self.backend, self.block = float(eps), int(max_cols), backend, int(block)
        self.log = log or (lambda s: print(s, flush=True))
        self.fact, self.base, self.n_base, self.peak_cols = None, None, 0, 0
        self.t_fact, self.t_col = 0.0, 0.0                               # seconds a factorization and one response have taken
        self.n_clean = 0                                                 # how often a loose base had to be replaced (below)
        self._clear()

    def _clear(self):
        self.Z, self.G, self.where = [], [], {}                          # response blocks, Wᵀ Z per block, column -> (block, its column there)

    def rebase(self, active):
        """factorize with exactly this contact set closed and every friction patch holding; the old factors and responses are freed first"""
        t = time.time()
        if self.fact is not None: self.fact.free(); self.fact = None
        self._clear()
        K = self.K0
        if active.any():
            a = np.where(active)[0]; Va = self.V[:, a]; K = K + Va @ sp.diags(self.kt[a]) @ Va.T
        if self.G_: K = K + self.Vf @ sp.diags(np.repeat(self.kf, 2)) @ self.VfT
        K = (0.5 * (K + K.T)).tocsr() + self.eps * sp.identity(self.N, format='csr')
        self.fact = self.backend(K.tocsr()); self.base = np.array(active, dtype=bool); self.n_base += 1; self.t_fact = time.time() - t
        if self.t_col == 0.0: self.t_col = self.t_fact / 50.0            # a first guess until responses have been timed (V8, 30 Nov: without it the first step always worked out
                                                                         # up to max_cols responses: 6 min and more where a new factorization takes 16 s; same answer either way)
        self.log('     direct solver: %d dof, base %d: %d of %d contact rows closed%s; factorized in %.0fs (at most %d responses kept, %.1f GB)'
                 % (self.N, self.n_base, int(active.sum()), self.R, ', %d friction patches' % self.G_ if self.G_ else '', time.time() - t, self.max_cols, self.N * self.max_cols * 8 / 1e9))

    def _respond(self, cols):
        t = time.time()
        for k in range(0, len(cols), self.block):
            ids = np.asarray(cols[k:k + self.block])
            Z = self.fact.solve(self.W[:, ids].toarray(order='F'))            # PARDISO wants columns in order: no second copy
            if Z.ndim == 1: Z = Z[:, None]
            b = len(self.Z); self.Z.append(Z); self.G.append(np.asarray(self.WT @ Z))
            for c, i in enumerate(ids): self.where[int(i)] = (b, c)
        self.t_col = (time.time() - t) / max(len(cols), 1); self.peak_cols = max(self.peak_cols, len(self.where))

    DRIFT = 10.0                                                         # mm: a base answer that moves a contact or friction patch this far: something is loose

    def solve(self, f, active, H=None):
        """K(active, H) x = f. H: each patch's 2 x 2 stiffness (None: every patch holds, k x identity)"""
        active = np.asarray(active, dtype=bool)
        assert active.shape == (self.R,), 'contact set has %s rows, the model %d' % (active.shape, self.R)
        if self.base is None: self.rebase(active)
        dH = np.zeros((self.G_, 2, 2)) if H is None else np.asarray(H, float) - self.kf[:, None, None] * np.eye(2)
        gs = np.where(np.abs(dH).max(axis=(1, 2)) > 1e-12 * self.kf)[0] if self.G_ else np.zeros(0, int)
        pat = [c for g in gs for c in (self.R + 2 * g, self.R + 2 * g + 1)]
        S = [int(i) for i in np.where(active != self.base)[0]]
        new = sum(c not in self.where for c in S)
        if S and (len(self.where) + new + len(pat) > self.max_cols or (new >= 16 and new * self.t_col > 1.2 * self.t_fact)):   # too many columns differ, or (30 Nov)
            self.rebase(active); S = []                          # working out their responses would take longer than factorizing again: start from this very contact set.
            # The answer is the same either way: on the front half 1,500 responses took minutes, a factorization 14 s. (The patches' columns always fit on top.)
        need = [c for c in S + pat if c not in self.where]
        x = self.fact.solve(np.asarray(f, float)).ravel()
        cols = S + pat
        if not cols: return x
        if S and float(np.abs(self.WT @ x).max()) > self.DRIFT:          # something is almost loose in the base: its drift would have to cancel (real gaps are a few mm
            self.n_clean += 1; self.rebase(active); return self.solve(f, active, H)          # at most), so solve this set itself (once: S is empty then)
        if need: self._respond(need)
        at = [self.where[c] for c in cols]; n, nc = len(cols), len(S); ix = np.asarray(cols)
        M = np.empty((n, n))
        for j, (b, c) in enumerate(at): M[:, j] = self.G[b][ix, c]
        y = self.WT[ix] @ x                                              # (D^-1 + G) w = W'x0 for the contact rows ...
        d = self.kt[S] * np.where(active[S], 1.0, -1.0) if nc else np.zeros(0)
        M[np.arange(nc), np.arange(nc)] += 1.0 / d
        for m, g in enumerate(gs):                                       # ... and (I + D G) w = D W'x0 for the patches (D may be singular), scaled by 1 / k
            r = slice(nc + 2 * m, nc + 2 * m + 2); D = dH[g] / self.kf[g]
            M[r] = D @ M[r]; M[r, r] += np.eye(2) / self.kf[g]; y[r] = D @ y[r]
        w = np.linalg.solve(M, y)
        per = [np.zeros(Z.shape[1]) for Z in self.Z]
        for wj, (b, c) in zip(w, at): per[b][c] = wj
        for Z, wb in zip(self.Z, per):
            if wb.any(): x -= Z @ wb                                     # whole blocks, zeros for unused columns: no copy of the responses
        return x

    def friction(self, d, cap):
        """per patch at sliding d (patches x 2): the force it resists with (along d: friction, at most its cap, and past its play the screw on its hole: ½ kb (|d| - play)², convex
        too), its stiffness there, and whether its friction slips"""
        n = np.linalg.norm(d, axis=1); slip = self.kf * n > cap
        sec = np.where(slip, cap / np.where(slip, n, 1.0), self.kf)
        H = sec[:, None, None] * np.eye(2)
        u = d / np.maximum(n, 1e-300)[:, None]
        H[slip] -= sec[slip, None, None] * (u[slip, :, None] * u[slip, None, :])
        b = (n > self.play) & (self.kb > 0)
        if b.any():
            f_ = self.kb[b] * (1.0 - self.play[b] / n[b]); H[b] += f_[:, None, None] * np.eye(2) + (self.kb[b] - f_)[:, None, None] * (u[b, :, None] * u[b, None, :])
        return sec[:, None] * d + self.bearing(d), H, slip

    def bearing(self, d):
        """what the screws push on their holes, per patch"""
        n = np.linalg.norm(d, axis=1); over = np.where(self.kb > 0, np.maximum(n - np.where(np.isfinite(self.play), self.play, n), 0.0), 0.0)
        return (self.kb * over / np.maximum(n, 1e-300))[:, None] * d

    def residual(self, u, f, g0, cap=None):
        """the forces left over at u (N per dof), eps springs not counted"""
        r = self.K0 @ u - f + self.V @ (self.kt * np.minimum(g0 + self.VT @ u, 0.0))
        if self.G_: r = r + self.Vf @ self.friction((self.VfT @ u).reshape(-1, 2), np.asarray(cap, float))[0].ravel()
        return r

    def minimise(self, f, g0, active, tol_N=0.5, max_it=100, cap=None, u0=None):
        """One-sided frictionless contact: the minimum of E(u) = ½ uᵀ(K0 + eps·I)u - fᵀu + ½ Σ kt min(g, 0)², where g = g0 + Vᵀu is each row's separation
        (V must be signed so that g < 0 means the row presses), plus every friction patch's energy: ½ k d² while k d <= cap, then cap d - ½ cap²/k.
        'active' (and 'u0', an earlier answer) are only starting guesses. Returns (u, the set u was solved with, info).
        Done when every row on the wrong side of its contact, and every patch's force compared with the one u was solved with, is off by at most tol_N
        (info['worst_N']); otherwise info['converged'] is False: never use it."""
        g0 = np.asarray(g0, float); cap = np.zeros(0) if cap is None else np.asarray(cap, float)
        assert len(cap) == self.G_ and (cap >= 0).all(), 'friction limits: %s for %d patches' % (cap, self.G_)
        slide = lambda v: (self.VfT @ v).reshape(-1, 2)

        def newton(A, q, F, H):                                          # friction as a straight line through (q, F) with slope H
            r = f - self.V @ (self.kt * np.where(A, g0, 0.0))
            if self.G_: r = r - self.Vf @ (F - np.einsum('gij,gj->gi', H, q)).ravel()
            x = self.solve(r, A, H if self.G_ else None)
            return x, g0 + self.VT @ x, slide(x)
        hold = (np.zeros((self.G_, 2)), np.zeros((self.G_, 2)), self.kf[:, None, None] * np.eye(2))
        if u0 is None: u, g, q = newton(np.asarray(active, dtype=bool), *hold)
        else: u = np.array(u0, float); g, q = g0 + self.VT @ u, slide(u)
        for it in range(1, max_it + 1):
            A = g < 0.0; F, H, slip = self.friction(q, cap)
            x, gx, qx = newton(A, q, F, H)                               # the exact answer if this set (and these friction lines) were right
            wrong = (gx < 0.0) != A
            worst = float((self.kt * np.abs(gx))[wrong].max()) if wrong.any() else 0.0
            worst_f = float(np.linalg.norm(self.friction(qx, cap)[0] - F - np.einsum('gij,gj->gi', H, qx - q), axis=1).max()) if self.G_ else 0.0
            self.log('     contact step %d: %d of %d rows closed, %d on the wrong side (worst %.2f N)%s' % (it, int(A.sum()), self.R, int(wrong.sum()), worst,
                     '; %d of %d friction patches slip (off by %.2f N)' % (int(slip.sum()), self.G_, worst_f) if self.G_ else ''))
            info = dict(steps=it, closed=int(A.sum()), wrong=int(wrong.sum()), worst_N=max(worst, worst_f), converged=bool(max(worst, worst_f) <= tol_N))
            if info['converged']: return x, A, info
            # exact line search: the slope of E along d rises steadily, so it has one zero. At s = 0 it is exactly -dᵀ K_A d (x solves K_A x = r, so K_A d = -grad E),
            # which is never positive. Adding up d·(K0 u - f) and the contacts instead cancels huge numbers when a part can drift almost freely (a frictionless
            # pin: up to 48 m against the eps springs): its sign was then rounding, and the search stopped early (30 Nov)
            d, h, e = x - u, gx - g, qx - q
            a = float(d @ (self.K0 @ d + self.eps * d))
            s0 = -(a + float((self.kt * np.where(A, h * h, 0.0)).sum()) + (float(np.einsum('gi,gij,gj->', e, H, e)) if self.G_ else 0.0))
            push = lambda s: float((self.kt * np.minimum(g + s * h, 0.0)) @ h) + (float((self.friction(q + s * e, cap)[0] * e).sum()) if self.G_ else 0.0)
            p0 = push(0.0); slope = lambda s: s0 + a * s + (push(s) - p0)
            if not slope(0.0) < 0.0: break                               # no way down left within rounding, yet not at tol_N: reported as not converged
            lo, hi = 0.0, 1.0
            while slope(hi) < 0.0 and hi < 1e6: lo, hi = hi, 2.0 * hi
            for _ in range(80):
                mid = 0.5 * (lo + hi)
                if slope(mid) < 0.0: lo = mid
                else: hi = mid
            s = 0.5 * (lo + hi); u = u + s * d; g = g + s * h; q = q + s * e
        self.log('     contact: NOT CONVERGED after %d steps (worst %.2f N)' % (info['steps'], info['worst_N']))
        return x, A, info


class Condensed(ContactSolver):
    """The same contact problem (same energy, so the same single answer), with one factorization for everything (V8, 30 Nov, evening).

    Why: with a side load on the rear half, and with any load on the front half, minimise() above was still far off after 45 steps of 30 s. A part that lies
    almost loose between its contacts (the deck, the carriage) gets a Newton step of metres; the line search then cuts the WHOLE step, every other part's too.
    1. One factorization, once: Kb = K0 + eps + W Db Wᵀ, where every row and patch, open or closed, holds with rho times its stiffness (Db), so nothing is loose.
       One solve per row gives G = Wᵀ Kb⁻¹ W. From then on every load case, tightening step and friction round uses these two.
    2. A step d solves (Kb + W D Wᵀ) d = R for the forces R left over at u: D is what the rows and patches really add now, minus Db. With b = Wᵀ Kb⁻¹ R, the rows
       move by dw, (I + G D) dw = b: one dense system as large as the number of rows; d = Kb⁻¹ (R - W D dw). Seconds instead of a factorization.
    3. Each row's change of movement is also held back by mu times its stiffness (it stops parts flying off and does nothing to how the parts bend); then an exact
       line search on the energy, which is convex, up to a whole step (a longer one carries loose parts further but overshoots everything stiff: it swung to and fro).
       mu falls while whole steps work and rises when they do not. Held back is only the change from one step to the next, so at the answer it is nothing.
    The eps springs are the same here: they hold back the change of each step and are not in the energy. Until now they were real springs to the starting
    position (7-16 N in all in V8's first runs, and a part that nothing pushes had to be brought back to where they are in balance). The answer now has
    no made-up force in it; the model needs a support for its movement as a whole (fea8.py: six light springs that carry nothing).
    u, R and the line search are worked out on the full model, never from G: rounding in G only makes a step a little less good, and the next step makes up for
    it. (Working everything out from G was tried first: loads move the weakly held blocks of study/condensed_check.py by 100 mm, which the answer then has to
    cancel, and up to 100 N were left over on the full model although the small one had settled to 1e-7 N.)
    study/condensed_check.py compares it with plain solves and with minimise() above; every case in fea8.py checks the answer again."""
    LADDER = (1.0, 1e-1, 1e-2, 1e-3, 1e-4, 1e-5, 1e-6, 1e-7, 1e-8)
    SAY = 5

    def __init__(self, K0, V, kt, eps=1e-5, backend=Pardiso, block=128, log=None, fric=None, rho=1e-4):
        super().__init__(K0, V, kt, eps=eps, backend=backend, block=block, log=log, fric=fric)
        import os; from concurrent.futures import ThreadPoolExecutor; self.pool = ThreadPoolExecutor(int(os.environ.get('OMP_NUM_THREADS', 4)))
        t = time.time(); self.rho, self.m = float(rho), self.R + 2 * self.G_
        self.k = np.concatenate([self.kt, np.repeat(self.kf, 2)]); self.db = self.rho * self.k
        K = self.K0 + self.W @ sp.diags(self.db) @ self.WT
        self.fact = self.backend((0.5 * (K + K.T)).tocsr() + self.eps * sp.identity(self.N, format='csr')); self.n_base = 1; t1 = time.time(); self.Gm = np.empty((self.m, self.m))
        # (only the rows that W touches are read back, and the three big arrays are used again)
        dofs = np.unique(self.W.indices); Ws = self.WT[:, dofs]; B, Y, Z = (np.zeros((self.N, self.block), order='F') for _ in range(3)); Wc = self.W.tocsc()
        for k in range(0, self.m, self.block):
            n = min(self.block, self.m - k); ip = Wc.indptr[k:k + n + 1]; r_, c_, v_ = Wc.indices[ip[0]:ip[-1]], np.repeat(np.arange(n), np.diff(ip)), Wc.data[ip[0]:ip[-1]]
            if n < self.block: B, Y, Z = B[:, :n], Y[:, :n], Z[:, :n]
            B[r_, c_] = v_; self.fact.solve_quick(B, Y, Z); B[r_, c_] = 0.0; self.Gm[:, k:k + n] = Ws @ np.ascontiguousarray(Z[dofs])
            if k == 0: self.log('     %d rows and patch directions to solve for: about %.0f min' % (self.m, (time.time() - t1) / n * self.m / 60.0))
        del B, Y, Z
        self.asym = 0.0
        for k in range(0, self.m, 2000):                                  # make it exactly symmetric, a strip at a time
            a, b = self.Gm[k:k + 2000, k:].copy(), self.Gm[k:, k:k + 2000].T; self.asym = max(self.asym, float(np.abs(a - b).max())); a = 0.5 * (a + b); self.Gm[k:k + 2000, k:] = a; self.Gm[k:, k:k + 2000] = a.T
        self.asym /= float(np.abs(np.diag(self.Gm)).max())
        self.log('     contact problem reduced to %d rows and %d friction patches (%.1f GB): factorized in %.0f s, %.0f s in all (asymmetry %.0e)' % (self.R, self.G_, self.m ** 2 * 8 / 1e9, t1 - t, time.time() - t, self.asym))

    def _rows(self, dc, dp, b, spd):
        """D dw for the dw that solves (I + G D) dw = b. D: dc on the diagonal for the rows, 2 x 2 blocks dp for the patches"""
        from scipy.linalg import cho_factor, cho_solve, block_diag
        R, m = self.R, self.m; M = np.empty((m, m)); z = np.empty(m); i = np.arange(m)

        def fill(left, right):                                            # M = left · G · right, a strip of rows at a time on every core
            def strip(k): np.multiply(self.Gm[k:k + 128], right, out=M[k:k + 128]); M[k:k + 128] *= left[k:k + 128, None]
            list(self.pool.map(strip, range(0, m, 128)))
        if spd:                                                           # nothing is taken away from Kb: with D = B Bᵀ, (I + Bᵀ G B) v = Bᵀ b is symmetric, its eigenvalues at least 1
            sc = np.concatenate([np.sqrt(dc), np.ones(m - R)]); fill(sc, sc); rhs = sc * b
            if self.G_:
                lam, U = np.linalg.eigh(dp); Bp = block_diag(*(U * np.sqrt(np.maximum(lam, 0.0))[:, None, :])); M[:, R:] = M[:, R:] @ Bp; M[R:] = Bp.T @ M[R:]; rhs[R:] = Bp.T @ b[R:]
            M[i, i] += 1.0; v = cho_solve(cho_factor(M, lower=True, overwrite_a=True, check_finite=False), rhs, check_finite=False); z[:R] = sc[:R] * v[:R]
            if self.G_: z[R:] = Bp @ v[R:]
            return z
        fill(np.ones(m), np.concatenate([dc, np.ones(m - R)]))
        if self.G_: Dp = block_diag(*dp); M[:, R:] = M[:, R:] @ Dp
        M[i, i] += 1.0; dw = np.linalg.solve(M, b); z[:R] = dc * dw[:R]
        if self.G_: z[R:] = Dp @ dw[R:]
        return z

    def minimise(self, f, g0, active=None, tol_N=0.5, max_it=200, cap=None, u0=None, mu0=1e-2, quiet=False):
        """starts at u0 (or undeformed; 'active' is not needed). Settled when ALL forces left over on the full model together (the sum of |R| over its dofs) are at most tol_N. Returns (u, closed rows, info)"""
        R_ = self.R; g0 = np.asarray(g0, float); f = np.asarray(f, float); cap = np.zeros(0) if cap is None else np.asarray(cap, float); t = time.time()
        assert len(cap) == self.G_ and (cap >= 0).all(), 'friction limits: %s for %d patches' % (cap, self.G_)
        lad = self.LADDER; lv = min(range(len(lad)), key=lambda k: abs(lad[k] - mu0)); u = np.zeros(self.N) if u0 is None else np.array(u0, float); s, info = 1.0, None
        for it in range(1, max_it + 1):
            mu = lad[lv]; w = self.WT @ u; g = g0 + w[:R_]; q = w[R_:].reshape(-1, 2); closed = g < 0.0; F, H, slip = self.friction(q, cap)
            r = f - self.K0 @ u - self.W @ np.concatenate([self.kt * np.minimum(g, 0.0), F.ravel()]); err = float(np.abs(r).sum())
            info = dict(steps=it, closed=int(closed.sum()), wrong=0, worst_N=err, converged=bool(err <= tol_N))
            if not quiet and (it <= 3 or it % self.SAY == 0 or err <= tol_N):
                self.log('     step %d: %d of %d rows closed, %d of %d patches slip, %.3g N left over in all (last step %.2g, held back %.0e) [%.0fs]' % (it, info['closed'], R_, int(slip.sum()), self.G_, err, s, mu, time.time() - t))
            if err <= tol_N: break
            dc = self.kt * (closed.astype(float) + (mu - self.rho)); dp = H + (mu - self.rho) * self.kf[:, None, None] * np.eye(2)
            if mu == self.rho: dc = np.where(closed, dc, 0.0)
            dr = self.fact.solve(r).ravel(); z = self._rows(dc, dp, self.WT @ dr, mu >= self.rho); d = dr - self.fact.solve(self.W @ z).ravel()
            dw = self.WT @ d; h, e = dw[:R_], dw[R_:].reshape(-1, 2); a = float(d @ (self.K0 @ d))
            s0 = -(a + float((self.kt * np.where(closed, h * h, 0.0)).sum()) + (float(np.einsum('gi,gij,gj->', e, H, e)) if self.G_ else 0.0) + mu * float((self.k * dw * dw).sum()) + self.eps * float(d @ d))
            push = lambda s_: float((self.kt * np.minimum(g + s_ * h, 0.0)) @ h) + (float((self.friction(q + s_ * e, cap)[0] * e).sum()) if self.G_ else 0.0)
            p0 = push(0.0); slope = lambda s_: s0 + a * s_ + (push(s_) - p0)
            if not s0 < 0.0: break
            lo, hi = 0.0, 1.0
            if slope(1.0) < 0.0: lo = 1.0
            else:
                for _ in range(80):
                    mid = 0.5 * (lo + hi)
                    if slope(mid) < 0.0: lo = mid
                    else: hi = mid
            s = 0.5 * (lo + hi); u = u + s * d
            lv = min(lv + 1, len(lad) - 1) if s > 0.5 else max(lv - 1, 0) if s < 0.1 else lv
        if not info['converged']: self.log('     contact: NOT CONVERGED after %d steps (%.2f N left over)' % (info['steps'], info['worst_N']))
        return u, closed, info
