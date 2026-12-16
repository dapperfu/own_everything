"""route.py - every wire's path, from math: grid A* in the free space, rip-up and reroute until no two wires overlap, then
straight runs joined by circular bends of at least the wire's minimum radius, checked again on the smooth path.

Free space for a wire of radius r: every obstacle class keeps its clearance (rules.clearance) from the wire's surface,
every placed component keeps 'hard' (or 'moving' if it is removable) and every other wire keeps rules.wire_gap_mm.
The grid errs by up to 0.87 cell, so the search keeps an extra margin (rules.margin_mm, default 0.6 cell) and the
smooth path is checked once more by interpolation. Paths prefer running along walls and beside other wires (a carrier
can hold them there), straight runs and few bends; a wire that is not placed in a legal way is reported, never hidden."""
import heapq
import math
import numpy as np
from numba import njit
from . import voxel as VX
from . import geometry as G
from .spec import CLEARANCE, axis_of


def _dirs(mode):
    D = [(dx, dy, dz) for dx in (-1, 0, 1) for dy in (-1, 0, 1) for dz in (-1, 0, 1) if (dx, dy, dz) != (0, 0, 0)]
    if mode == 'orthogonal':
        D = [d for d in D if sum(map(abs, d)) == 1]
    elif mode == 'planar':
        D = [d for d in D if sum(map(abs, d)) <= 2]
    D = np.array(D, np.int64)
    L = np.sqrt((D ** 2).sum(1)).astype(np.float64)
    U = D / L[:, None]
    return D, L, U


@njit(cache=True)
def _astar(free, cost, s, t, D, L, U, turn, sdir, tdir, max_expand, Rc, run0):
    nx, ny, nz = free.shape
    N = nx * ny * nz
    g = np.full(N, np.inf, np.float32)
    par = np.full(N, -1, np.int32)
    pd = np.full(N, -1, np.int8)
    run = np.zeros(N, np.float32)                     # straight length (cells) since the last turn: a bend needs room on both sides
    closed = np.zeros(N, np.bool_)
    si = (s[0] * ny + s[1]) * nz + s[2]
    ti = (t[0] * ny + t[1]) * nz + t[2]
    g[si] = 0.0
    run[si] = run0 + Rc + 1.0                         # (the first bend has no bend before it: only its own trim must fit in the stub's room)
    heap = [(0.0, si)]
    nexp = 0
    found = False
    while len(heap) > 0:
        f, u = heapq.heappop(heap)
        if closed[u]:
            continue
        closed[u] = True
        if u == ti:
            found = True
            break
        nexp += 1
        if nexp > max_expand:
            break
        ux = u // (ny * nz); uy = (u // nz) % ny; uz = u % nz
        gu = g[u]
        cu = cost[ux, uy, uz]
        for k in range(D.shape[0]):
            vx = ux + D[k, 0]; vy = uy + D[k, 1]; vz = uz + D[k, 2]
            if vx < 0 or vy < 0 or vz < 0 or vx >= nx or vy >= ny or vz >= nz:
                continue
            if not free[vx, vy, vz]:
                continue
            v = (vx * ny + vy) * nz + vz
            if closed[v]:
                continue
            if pd[u] >= 0:
                c = U[pd[u], 0] * U[k, 0] + U[pd[u], 1] * U[k, 1] + U[pd[u], 2] * U[k, 2]
            else:
                c = sdir[0] * U[k, 0] + sdir[1] * U[k, 1] + sdir[2] * U[k, 2]
            tc = turn * (1.0 - c)
            straight = c > 0.9999
            nrun = run[u] + L[k] if straight else L[k]
            if not straight:
                cc = min(1.0, max(-1.0, c)); th = math.acos(cc)
                needr = Rc * (1.0 + math.tan(min(th, 2.6) / 2.0))
                if run[u] < needr:
                    tc += 60.0                                   # a bend too close to the last one: the fillets would not fit
            if v == ti:
                ce = tdir[0] * U[k, 0] + tdir[1] * U[k, 1] + tdir[2] * U[k, 2]
                tc += turn * (1.0 - ce)
                if ce < 0.9999:
                    the = math.acos(min(1.0, max(-1.0, ce)))
                    if nrun < Rc * (1.0 + math.tan(min(the, 2.6) / 2.0)):
                        tc += 60.0
            ng = gu + L[k] * 0.5 * (cu + cost[vx, vy, vz]) + tc
            if ng < g[v]:
                g[v] = ng; par[v] = u; pd[v] = k; run[v] = nrun
                h = math.sqrt((vx - t[0]) ** 2 + (vy - t[1]) ** 2 + (vz - t[2]) ** 2)
                heapq.heappush(heap, (ng + h, v))
    out = np.zeros((0, 3), np.int64)
    if not found:
        return out
    n = 0; u = ti
    while u != -1:
        n += 1; u = par[u]
    out = np.zeros((n, 3), np.int64)
    u = ti; i = n - 1
    while u != -1:
        out[i, 0] = u // (ny * nz); out[i, 1] = (u // nz) % ny; out[i, 2] = u % nz
        i -= 1; u = par[u]
    return out


@njit(cache=True)
def _astar_dir(free, cost, s, t, D, L, U, turn, sdir, tdir, max_expand, Rc, run0, opp):
    """A* over (cell, direction it was entered by), so each arrival keeps its own straight run: a turn with less than Rc (1 + tan(angle / 2))
    cells of run before it (its fillet's room) costs as the per-cell search's does, and so does the end's turn into tdir. Returns the cells,
    or an empty array"""
    nx, ny, nz = free.shape
    K = D.shape[0]
    N = nx * ny * nz
    M = N * K
    g = np.full(M, np.inf, np.float32)
    par = np.full(M, -1, np.int32)
    run = np.zeros(M, np.float32)
    closed = np.zeros(M, np.bool_)
    si = (s[0] * ny + s[1]) * nz + s[2]
    ti = (t[0] * ny + t[1]) * nz + t[2]
    k0 = 0; best = -2.0
    for k in range(K):
        c = sdir[0] * U[k, 0] + sdir[1] * U[k, 1] + sdir[2] * U[k, 2]
        if c > best:
            best = c; k0 = k
    s0 = si * K + k0
    g[s0] = 0.0
    run[s0] = run0 + Rc + 1.0
    heap = [(0.0, s0)]
    nexp = 0
    found = -1
    while len(heap) > 0:
        f, st = heapq.heappop(heap)
        if closed[st]:
            continue
        closed[st] = True
        u = st // K; ku = st % K
        if u == ti:
            found = st                                                # (the end turn's room is in its cost)
            break
        nexp += 1
        if nexp > max_expand:
            break
        ux = u // (ny * nz); uy = (u // nz) % ny; uz = u % nz
        gu = g[st]
        cu = cost[ux, uy, uz]
        for k in range(K):
            if k == opp[ku]:
                continue
            vx = ux + D[k, 0]; vy = uy + D[k, 1]; vz = uz + D[k, 2]
            if vx < 0 or vy < 0 or vz < 0 or vx >= nx or vy >= ny or vz >= nz:
                continue
            if not free[vx, vy, vz]:
                continue
            v = (vx * ny + vy) * nz + vz
            vs = v * K + k
            if closed[vs]:
                continue
            c = U[ku, 0] * U[k, 0] + U[ku, 1] * U[k, 1] + U[ku, 2] * U[k, 2]
            if c > 0.9999:
                nrun = run[st] + L[k]; tc = 0.0
            else:
                th = math.acos(min(1.0, max(-1.0, c)))
                nrun = L[k]; tc = turn * (1.0 - c)
                if run[st] < Rc * (1.0 + math.tan(min(th, 2.6) / 2.0)):
                    tc += 60.0                                        # the fillet would not fit before this turn (a jog the smoothing may still lean)
            ng = gu + L[k] * 0.5 * (cu + cost[vx, vy, vz]) + tc
            if v == ti:
                ce = tdir[0] * U[k, 0] + tdir[1] * U[k, 1] + tdir[2] * U[k, 2]
                ng += turn * (1.0 - ce)
                if ce < 0.9999 and nrun < Rc * (1.0 + math.tan(min(math.acos(min(1.0, max(-1.0, ce))), 2.6) / 2.0)):
                    ng += 60.0
            if ng < g[vs]:
                g[vs] = ng; par[vs] = st; run[vs] = nrun
                h = math.sqrt((vx - t[0]) ** 2 + (vy - t[1]) ** 2 + (vz - t[2]) ** 2)
                heapq.heappush(heap, (ng + h, vs))
    out = np.zeros((0, 3), np.int64)
    if found < 0:
        return out
    n = 0; st = found
    while st != -1:
        n += 1; st = par[st]
    out = np.zeros((n, 3), np.int64)
    st = found; i = n - 1
    while st != -1:
        u = st // K
        out[i, 0] = u // (ny * nz); out[i, 1] = (u // nz) % ny; out[i, 2] = u % nz
        i -= 1; st = par[st]
    return out


def _opposites(D):
    return np.array([int(np.argmin(np.abs(D + D[k]).sum(1))) for k in range(len(D))], np.int64)


class Route:
    def __init__(self, wire):
        self.wire = wire; self.status = 'unrouted'; self.pts = None; self.radii = None; self.secs = None
        self.length = 0.0; self.samples = None; self.reason = ''; self.rips = 0; self.method = ''; self.min_clear = {}
        self.items = {}                                                  # in-line item id -> [from, to] along the wire (mm from its 'a' end)


class Router:
    def __init__(self, design, scene, poses, log=print):
        self.d = design; self.scene = scene; self.poses = poses; self.log = log
        self.grid = gr = scene.grid; h = gr.h
        self.m = design.rules['margin_mm'] if design.rules.get('margin_mm') is not None else 0.6 * h
        self.gap = dict(design.rules['clearance'])
        self.gw = float(design.rules.get('wire_gap_mm', 0.0))
        self.rank = bool(design.search.get('rank', False))                # a wire moves only wires of its own priority or lower
        self.dir_search = bool(design.search.get('dir_search', False))    # the direction-aware search first (search 'dir_search')
        # static fields: distance to each obstacle class, and to the placed components by their class
        self.fields = {}
        for cls, occ in scene.occ.items():
            if occ.any():
                self.fields[cls] = VX.edt(~occ, h)
        self.comp_occ = {}
        self.comp_label = np.zeros(gr.n, np.int16)
        self.cids = sorted(poses)
        for i, cid in enumerate(self.cids):
            comp = design.comps[cid]; lo, hi = poses[cid].box(*comp.local_box())
            cls = comp.clearance if comp.removable else 'hard'
            occ = self.comp_occ.setdefault(cls, np.zeros(gr.n, bool))
            a, b = gr.touch_range(lo, hi)
            occ[a[0]:b[0], a[1]:b[1], a[2]:b[2]] = True
            self.comp_label[a[0]:b[0], a[1]:b[1], a[2]:b[2]] = i + 1
        self.comp_fields = {cls: VX.edt(~occ, h) for cls, occ in self.comp_occ.items()}
        # near everything (for the 'open space costs more' term)
        anyocc = scene.all_occ()
        for occ in self.comp_occ.values():
            anyocc |= occ
        self.d_any = VX.edt(~anyocc, h)
        self.tubes = np.zeros(gr.n, np.uint8)               # how many wires cover each cell
        self.hist = np.zeros(gr.n, np.float32)
        self.routes = {w.id: Route(w) for w in design.wires}

    # -------------------------------------------------------------------------------------------------- end points
    def pin_world(self, end):
        cid, pid = end
        pose = self.poses[cid]; pin = self.d.comps[cid].pins[pid]
        return pose.world(pin.at), G.unit(pose.wdir(pin.dir)), pin

    def stub(self, w, which):
        s = w.stub_a if which == 'a' else w.stub_b
        _, _, pin = self.pin_world(w.a if which == 'a' else w.b)
        if s is None:
            s = pin.stub if pin.stub is not None else self.d.rules['stub_mm']
        return float(s)

    # -------------------------------------------------------------------------------------------------- legality
    def need(self, w):
        """the distance each field must keep at a centre-line cell for wire w (radius + clearance + margin); with self.items_whole
        the in-line items' radius counts along the whole wire (the first try), else only along the items (checked after)"""
        r = w.r + (max(0.0, max((it.get('od_mm', 0) / 2.0 for it in w.inline), default=0.0) - w.r) if getattr(self, 'items_whole', True) else 0.0)
        nd = {('o', c): r + self.gap.get(c, 1.0) + self.m for c in self.fields}
        nd.update({('c', c): r + self.gap.get(c, 1.0) + self.m for c in self.comp_fields})
        nd[('w', None)] = r + self.gw + self.m
        return nd, r

    def own_fields(self, w, sl):
        """the placed parts' distance fields in a region, with the wire's own two parts apart: a wire keeps its clearance from every part
        but the two it is fixed to, which it only may not enter (study/cables8.py's rule)"""
        own = [self.cids.index(c) + 1 for c in (w.a[0], w.b[0]) if c in self.cids]
        lab = self.comp_label[sl]
        mine = np.isin(lab, own)
        out = {}
        for c, occ in self.comp_occ.items():
            o = occ[sl] & ~mine
            out[('c', c)] = VX.edt(~o, self.grid.h) if o.any() else np.full(o.shape, 1e6, np.float32)
        out[('own', None)] = VX.edt(~mine, self.grid.h) if mine.any() else np.full(mine.shape, 1e6, np.float32)
        off = np.array([q.start for q in sl])
        sub = VX.Grid(self.grid.lo + off * self.grid.h, self.grid.lo + (off + np.array(mine.shape)) * self.grid.h, self.grid.h)
        self._own = (w.id, sl, sub, out)
        return out

    def field_at(self, w, key, P):
        """a field's value at points: the wire's own region fields where they cover the points, else the global ones (stricter)"""
        g = self.grid
        if key[0] in ('c', 'own') and getattr(self, '_own', None) and self._own[0] == w.id:
            _, sl, sub, out = self._own
            P = np.atleast_2d(P)
            inside = np.all((P >= sub.lo) & (P <= sub.hi), axis=1)
            v = np.zeros(len(P))
            if inside.any():
                v[inside] = VX.sample_trilinear(out[key], sub, P[inside])
            if (~inside).any():
                v[~inside] = VX.sample_trilinear(self.comp_fields[key[1]], g, P[~inside]) if key[0] == 'c' else 1e6
            return v
        f = self.fields[key[1]] if key[0] == 'o' else self.comp_fields[key[1]]
        return VX.sample_trilinear(f, g, P)

    def legal_region(self, w, sl, soft=False):
        nd, r = self.need(w)
        free = np.ones(tuple(s.stop - s.start for s in sl), bool)
        for c, f in self.fields.items():
            free &= f[sl] >= nd[('o', c)]
        own = self.own_fields(w, sl)
        for c in self.comp_fields:
            free &= own[('c', c)] >= nd[('c', c)]
        free &= own[('own', None)] >= r + 0.5 * self.grid.h
        tub = self.tubes[sl] > 0
        wf = VX.edt(~tub, self.grid.h) if tub.any() else np.full(free.shape, 1e6, np.float32)
        wok = wf >= nd[('w', None)]
        if soft and self.rank:                                           # (the wires that rank higher stay hard)
            hi = [rt for rt in self.routes.values() if rt.status == 'routed' and rt.wire.id != w.id and rt.wire.priority > w.priority]
            if hi:
                t_ = np.zeros(free.shape, np.uint8); lo_ = self.grid.lo + np.array([q.start for q in sl]) * self.grid.h
                for rt in hi:
                    VX.rasterize_tube(rt.samples, self.need(rt.wire)[1], lo_, self.grid.h, t_, 1)
                if t_.any():
                    free &= VX.edt(t_ == 0, self.grid.h) >= nd[('w', None)]
        return free, wok, wf, r

    def outranks(self, w, hit):
        """the wires in hit that w may not move (rank rule)"""
        return sorted(h for h in hit if self.rank and self.routes[h].wire.priority > w.priority)

    def region(self, pts, grow):
        gr = self.grid
        lo = np.min(pts, 0) - grow; hi = np.max(pts, 0) + grow
        a, b = gr.touch_range(lo, hi)
        return tuple(slice(int(a[k]), int(b[k])) for k in range(3))

    # -------------------------------------------------------------------------------------------------- one wire
    def search(self, w, mode, soft, grow):
        gr = self.grid; h = gr.h
        pa, da, _ = self.pin_world(w.a); pb, db, _ = self.pin_world(w.b)
        sa = self.stub(w, 'a'); sb = self.stub(w, 'b')
        qa = pa + da * (sa + w.bend_pref); qb = pb + db * (sb + w.bend_pref)
        qa2 = pa + da * (sa + w.bend); qb2 = pb + db * (sb + w.bend)
        sl = self.region(np.array([qa, qb, pa, pb]), grow)
        free, wok, wf, r = self.legal_region(w, sl, soft)
        off = np.array([s.start for s in sl])
        cost = 1.0 + 0.4 * np.clip((self.d_any[sl] - (r + 1.0 + self.m)) / 6.0, 0.0, 1.0)            # open space costs more
        near_w = (wf >= self.need(w)[0][('w', None)]) & (wf < self.need(w)[0][('w', None)] + 2.0)
        cost = np.where(near_w, cost * 0.85, cost)                                                      # beside another wire: a bundle
        cost = cost + self.hist[sl]
        if soft:
            cost = np.where(wok, cost, cost + 40.0)
        else:
            free = free & wok
        cost = cost.astype(np.float32)
        res = None
        for qa_, qb_ in ((qa, qb), (qa2, qb2)):
            s = gr.cell(qa_) - off; t = gr.cell(qb_) - off
            if np.any(s < 0) or np.any(t < 0) or np.any(s >= free.shape) or np.any(t >= free.shape):
                continue
            if not (free[tuple(s)] and free[tuple(t)]):
                continue
            D, L, U = _dirs(mode)
            turn = (2.0 * w.bend + 4.0) / h
            Rc = (w.bend + 0.5) / h
            run0 = float(np.linalg.norm(qa_ - pa) - (self.stub(w, 'a'))) / h
            path = np.zeros((0, 3), np.int64)
            if self.dir_search and free.size * len(D) <= 60_000_000:          # (direction-aware first; about 13 bytes a state)
                path = _astar_dir(free, cost, s.astype(np.int64), t.astype(np.int64), D, L, U, turn, da.astype(np.float64), (-db).astype(np.float64),
                                  6_000_000, Rc, run0, _opposites(D))
            if not len(path):
                path = _astar(free, cost, s.astype(np.int64), t.astype(np.int64), D, L, U, turn, da.astype(np.float64), (-db).astype(np.float64), 4_000_000, Rc,
                              run0)
            if len(path):
                res = (path + off, qa_, qb_)
                break
        return res

    @staticmethod
    def snap_runs(cells, centers, qa, qb):
        """an orthogonal cell path as its corners, shifted so every run is exactly axis-aligned from qa to qb
        (a run keeps the start's coordinates until the path first moves along that axis and takes the end's after it last does)"""
        cells = np.asarray(cells); n = len(cells)
        if n < 2:
            return np.array([qa, qb])
        st = np.diff(cells, axis=0)
        if np.any(np.abs(st).sum(1) != 1):
            return None
        corners = [0] + [i for i in range(1, n - 1) if np.any(st[i - 1] != st[i])] + [n - 1]
        V = np.array([centers[i] for i in corners], float)
        ax = [int(np.argmax(np.abs(cells[corners[j + 1]] - cells[corners[j]]))) for j in range(len(corners) - 1)]
        for x in range(3):
            runs = [j for j, a in enumerate(ax) if a == x]
            if not runs:
                V[:, x] = qa[x]
                if abs(qb[x] - qa[x]) > 1e-9:                       # a sub-cell offset with no run along it: the longest run takes it
                    j = int(np.argmax([np.linalg.norm(V[k + 1] - V[k]) for k in range(len(V) - 1)]))
                    V[j + 1:, x] = qb[x]
                continue
            V[:runs[0] + 1, x] = qa[x]
            V[runs[-1] + 1:, x] = qb[x]
        V[0] = qa; V[-1] = qb
        return V

    def smooth(self, w, cells, qa, qb, mode, soft=False):
        """grid cells -> straight runs and bends; None if the bends do not fit. A path found through other wires (soft) is smoothed
        against the parts only: the wires it crosses are moved afterwards"""
        self._through = soft
        try:
            return self._smooth(w, cells, qa, qb, mode)
        finally:
            self._through = False

    def _smooth(self, w, cells, qa, qb, mode):
        gr = self.grid
        pa, da, _ = self.pin_world(w.a); pb, db, _ = self.pin_world(w.b)
        sa = self.stub(w, 'a'); sb = self.stub(w, 'b')
        P = [gr.center(c) for c in cells]
        P[0] = qa.copy(); P[-1] = qb.copy()
        V = self.snap_runs(cells, P, qa, qb) if mode == 'orthogonal' else None
        mid = V[1:-1] if V is not None and len(V) > 2 else (np.array(P[1:-1]) if len(P) > 2 and V is None else np.zeros((0, 3)))
        pts = G.clean(np.vstack([pa, pa + da * sa, qa, mid, qb, pb + db * sb, pb]))
        for attempt in ('as-is', 'jogs', 'los'):
            if attempt == 'jogs':
                pts = self.remove_jogs(w, pts, sa, sb)
            if attempt == 'los':
                pts = self.los_simplify(w, G.clean(np.vstack([pa, pa + da * sa, qa, np.array(P[1:-1]) if len(P) > 2 else np.zeros((0, 3)), qb, pb + db * sb, pb])))
            R = G.fit_radii(pts, w.bend, w.bend_pref, keep_start=sa, keep_end=sb)
            if R is not None:
                secs = G.sections(pts, R)
                return pts, R, secs
        return None

    def remove_jogs(self, w, pts, sa, sb):
        """a run too short for the bends at its two ends (a jog the grid left) goes: one of the two runs beside it moves across by the jog's
        length and direction (kept only if the moved runs stay clear and the bends then fit better). Between two runs that go the same way that
        is the classic jog; between two runs at an angle the moved run's neighbour leans a little. The two end stubs never move"""
        P = [np.asarray(p, float) for p in pts]

        def shortfall(Q):
            Q = np.array(Q); m = len(Q)
            if m < 3:
                return 0.0
            t_ = G.trims(Q, np.full(m - 2, w.bend))
            L_ = np.linalg.norm(np.diff(Q, axis=0), axis=1)
            nd_ = np.r_[sa, t_] + np.r_[t_, sb]
            return float(np.maximum(0.0, nd_ - L_).sum())
        for _ in range(12):
            P = list(G.clean(np.array(P)))
            n = len(P)
            if n < 5:
                break
            t = G.trims(np.array(P), np.full(n - 2, w.bend))
            L = [float(np.linalg.norm(P[i + 1] - P[i])) for i in range(n - 1)]
            need = [(sa if i == 0 else t[i - 1]) + (sb if i == n - 2 else t[i]) for i in range(n - 1)]
            bad = [i for i in range(1, n - 2) if L[i] < need[i] - 1e-6]
            fixed = False
            s0 = shortfall(P)
            for i in bad:                                                       # (each way of moving it says which corners must stay)
                d0 = G.unit(P[i] - P[i - 1]); d2 = G.unit(P[i + 2] - P[i + 1])
                same = d0 @ d2 >= 0.999
                j = P[i + 1] - P[i]
                if d0 @ d2 <= -0.999 and L[i] > 1e-6:                          # (a U-turn too narrow for its two bends: one of its legs moves out
                    u = j / L[i]; wd = need[i] - L[i] + 0.25                   #  by what is missing, away from the other)
                    for side, idx, vec in (('widen_before', (i - 1, i), -u * wd), ('widen_after', (i + 1, i + 2), u * wd)):
                        if (side == 'widen_before' and i - 1 < 2) or (side == 'widen_after' and i + 2 > n - 3):
                            continue
                        Q = [p.copy() for p in P]
                        for q in idx:
                            Q[q] = Q[q] + vec
                        segs = [(Q[idx[0] - 1], Q[idx[0]]), (Q[idx[0]], Q[idx[1]]), (Q[idx[1]], Q[idx[1] + 1])]
                        if shortfall(G.clean(np.array(Q))) >= s0 - 1e-6:
                            continue
                        if all(self.los_ok(w, a, b) and self.wire_los(w, a, b) for a, b in segs):
                            P = Q; fixed = True; break
                    if fixed:
                        break
                for side in ('lean_before', 'lean_after', 'before', 'after'):
                    if ((side == 'before' and i - 1 < 2) or (side == 'after' and i + 2 > n - 3) or (side == 'lean_before' and i < 2)
                            or (side == 'lean_after' and i + 2 > n - 2)):
                        continue                                               # (the end stubs keep their line)
                    Q = [p.copy() for p in P]
                    if side == 'lean_before':                                  # the run before it leans by the jog: one corner moves
                        Q[i] = Q[i] + j
                        segs = [(Q[i - 1], Q[i])]
                    elif side == 'lean_after':                                 # the run after it leans
                        Q[i + 1] = Q[i + 1] - j
                        segs = [(Q[i + 1], Q[i + 2])]
                    elif side == 'before':
                        Q[i - 1] = Q[i - 1] + j; Q[i] = Q[i] + j
                        segs = [(Q[i - 2], Q[i - 1]), (Q[i - 1], Q[i])]
                    else:
                        Q[i + 1] = Q[i + 1] - j; Q[i + 2] = Q[i + 2] - j
                        segs = [(Q[i + 1], Q[i + 2]), (Q[i + 2], Q[i + 3])]
                    if side.startswith('lean') and shortfall(G.clean(np.array(Q))) >= s0 - 1e-6:
                        continue
                    if not same and shortfall(G.clean(np.array(Q))) >= s0 - 1e-6:
                        continue                                       # (at an angle: only if the bends fit better for it)
                    if all(self.los_ok(w, a, b) and self.wire_los(w, a, b) for a, b in segs):
                        P = Q; fixed = True; break
                if fixed:
                    break
            if not fixed:
                break
        return G.clean(np.array(P))

    def los_ok(self, w, a, b):
        nd, r = self.need(w)
        n = max(2, int(math.ceil(np.linalg.norm(b - a) / (0.25 * self.grid.h))))
        S = a[None, :] + (b - a)[None, :] * np.linspace(0, 1, n)[:, None]
        for c, f in self.fields.items():
            if np.any(VX.sample_field(f, self.grid, S) < nd[('o', c)] - 0.25 * self.grid.h):
                return False
        for c in self.comp_fields:
            if np.any(self.field_at(w, ('c', c), S) < nd[('c', c)] - 0.25 * self.grid.h):
                return False
        if np.any(self.field_at(w, ('own', None), S) < r):
            return False
        return True

    def los_simplify(self, w, P):
        """greedy line of sight (keeps the two end stubs as they are)"""
        P = np.asarray(P, float)
        if len(P) <= 4:
            return P
        out = [P[0], P[1]]
        i = 1
        last = len(P) - 2
        while i < last:
            j = last
            while j > i + 1 and not (self.los_ok(w, P[i], P[j]) and self.wire_los(w, P[i], P[j])):
                j -= 1
            out.append(P[j]); i = j
        out.append(P[-1])
        return G.clean(np.array(out))

    def wire_los(self, w, a, b):
        if getattr(self, '_through', False):
            return True
        sl = self.region(np.array([a, b]), 2.0 + w.r + 3.0)
        tub = self.tubes[sl] > 0
        if not tub.any():
            return True
        nd, r = self.need(w)
        n = max(2, int(math.ceil(np.linalg.norm(b - a) / (0.25 * self.grid.h))))
        S = a[None, :] + (b - a)[None, :] * np.linspace(0, 1, n)[:, None]
        idx = np.floor((S - self.grid.lo) / self.grid.h).astype(int)
        # distance from each sample to the nearest tube cell in the window
        from scipy.spatial import cKDTree
        cells = np.argwhere(tub) + np.array([s.start for s in sl])
        C = self.grid.lo + (cells + 0.5) * self.grid.h
        d, _ = cKDTree(C).query(S, k=1)
        return bool(np.all(d >= nd[('w', None)] - 0.25 * self.grid.h))

    def check_smooth(self, w, secs):
        """the smooth path against every field (interpolated): the least spare clearance and where"""
        S, _ = G.sample(secs, 0.25 * self.grid.h)
        pa, _, _ = self.pin_world(w.a); pb, _, _ = self.pin_world(w.b)
        sa = self.stub(w, 'a'); sb = self.stub(w, 'b')
        # the stubs leave their own parts: not checked until the wire is clear of its own part (stub + radius + that part's clearance)
        ga = max(self.gap.values()) if self.gap else 1.0
        da_ = np.linalg.norm(S - pa, axis=1); db_ = np.linalg.norm(S - pb, axis=1)
        keep = (da_ > sa + w.r + ga + 0.5) & (db_ > sb + w.r + ga + 0.5)
        S = S[keep]
        if not len(S):
            return 1e6, None
        nd, r = self.need(w)
        worst = (1e6, None)
        keys = [('o', c) for c in self.fields] + [('c', c) for c in self.comp_fields]
        for key in keys:
            v = self.field_at(w, key, S) - (nd[key] - self.m)
            i = int(np.argmin(v))
            if v[i] < worst[0]:
                worst = (float(v[i]), (key, S[i].round(2).tolist()))
        v = self.field_at(w, ('own', None), S) - r
        i = int(np.argmin(v))
        if v[i] < worst[0]:
            worst = (float(v[i]), (('own', None), S[i].round(2).tolist()))
        return worst

    def commit(self, rt, pts, R, secs, method):
        w = rt.wire
        rt.pts = pts; rt.radii = R; rt.secs = secs; rt.length = G.length(secs); rt.method = method; rt.status = 'routed'
        rt.items = self.item_windows(w, secs) if w.inline else {}
        S, _ = G.sample(secs, 0.25 * self.grid.h)
        rt.samples = S
        nd, r = self.need(w)
        VX.rasterize_tube(S, r, self.grid.lo, self.grid.h, self._tube_tmp(), 1)
        self.tubes += self._tmp
        self._tmp[:] = 0

    def _tube_tmp(self):
        if not hasattr(self, '_tmp'):
            self._tmp = np.zeros(self.grid.n, np.uint8)
        return self._tmp

    def rip(self, rt):
        if rt.status != 'routed':
            return
        nd, r = self.need(rt.wire)
        VX.rasterize_tube(rt.samples, r, self.grid.lo, self.grid.h, self._tube_tmp(), 1)
        self.tubes -= np.minimum(self._tmp, self.tubes)
        self._tmp[:] = 0
        rt.status = 'ripped'; rt.pts = None; rt.secs = None; rt.samples = None

    def owners(self, S, r, exclude):
        """the routed wires whose tubes a sampled path of radius r would come too close to"""
        out = set()
        for wid, rt in self.routes.items():
            if wid == exclude or rt.status != 'routed':
                continue
            lo = rt.samples.min(0) - rt.wire.r - r - self.gw - 1; hi = rt.samples.max(0) + rt.wire.r + r + self.gw + 1
            if np.any(S.max(0) < lo) or np.any(S.min(0) > hi):
                continue
            d, _ = G.min_pair_distance(S, rt.samples)
            if d < rt.wire.r + r + self.gw - 1e-3:
                out.add(wid)
        return out

    def direct(self, w, soft=False):
        """the simplest shapes first: straight, one corner, a jog or a U between the two pins (each with its stubs and bends). soft: a shape that
        runs through other wires is kept too (the wires it touches are returned, to be moved)"""
        pa, da, _ = self.pin_world(w.a); pb, db, _ = self.pin_world(w.b)
        sa = self.stub(w, 'a'); sb = self.stub(w, 'b')
        self.own_fields(w, self.region(np.array([pa, pb]), 30.0))
        R = w.bend; need = R + 1e-6
        cands = []
        off = pb - pa
        if w.splice and np.linalg.norm(off) <= float(w.d.get('splice_max_mm', 30.0)):
            secs = [('L', pa, pb)]
            S, _ = G.sample(secs, 0.25 * self.grid.h)
            if not self.owners(S, w.r, w.id):
                return np.array([pa, pb]), np.zeros(0), secs, float(np.linalg.norm(off))
        if da @ db < -0.999:
            D = off @ da; lat = off - D * da
            if np.linalg.norm(lat) < 0.3 and D > 0:
                cands.append([pa, pb])
            elif D > sa + sb + 2 * R:
                for f in (0.5, 0.3, 0.7):
                    t = sa + R + f * (D - sa - sb - 2 * R)
                    cands.append([pa, pa + da * t, pb + db * (D - t), pb])
            if D > sa + sb and np.linalg.norm(lat) >= 0.3:          # (a Z with a slanted middle: two bends of less than 90 degrees, when a square jog's bends do not fit;
                for fa in (0.1, 0.2, 0.3, 0.45, 0.6):                 #  the slant anywhere along the way: near one end when the other end has to clear an edge)
                    for fb in (0.1, 0.2, 0.3, 0.45, 0.6):
                        if fa + fb < 0.95:
                            cands.append([pa, pa + da * (sa + fa * (D - sa - sb)), pb + db * (sb + fb * (D - sa - sb)), pb])
        if abs(da @ db) < 1e-3:
            ta = off @ da; tb = -(off @ db)
            c1 = pa + da * ta; c2 = pb + db * tb
            if np.linalg.norm(c1 - c2) < 0.3 and ta >= sa + R and tb >= sb + R:
                cands.append([pa, c1, pb])
        if da @ db > 0.999:
            ext = max(sa, sb) + R + max(0.0, off @ da if off @ da > 0 else 0.0)
            for e in (ext, ext + 5.0):
                p1 = pa + da * (e - max(0.0, off @ da)); p2 = pb + db * (e - max(0.0, -(off @ da)))
                cands.append([pa, p1, p2, pb])
        best = None
        for c in cands:
            pts = G.clean(np.array(c, float))
            Rr = G.fit_radii(pts, w.bend, w.bend_pref, keep_start=sa, keep_end=sb)
            if Rr is None:
                continue
            secs = G.sections(pts, Rr)
            spare, _ = self.check_smooth(w, secs)
            if spare < -0.05:
                continue
            S, _ = G.sample(secs, 0.25 * self.grid.h)
            hit = self.owners(S, w.r, w.id)
            if hit and not soft:
                continue
            L = G.length(secs)
            if w.max_len and L > float(w.max_len) + 0.5:
                continue
            key = (len(hit), L)
            if best is None or key < best[4]:
                best = (pts, Rr, secs, L, key, hit)
        if best is None:
            return None
        return best[:4] if not soft else (best[0], best[1], best[2], best[3], best[5])

    def items_ok(self, w, secs):
        """each in-line item (bullets, a fuse holder on its leads) has room along its own length: at its end ('a' / 'b', with an
        optional offset_mm along the wire) or anywhere along a straight run ('any': the first window that fits, from the 'b' end)"""
        if not w.inline:
            return True, ''
        S, T = G.sample(secs, 0.25 * self.grid.h)
        cum = np.r_[0, np.cumsum(np.linalg.norm(np.diff(S, axis=0), axis=1))]
        sa = self.stub(w, 'a'); sb = self.stub(w, 'b')

        def fits(sel, ri):
            P = S[sel]
            if len(P) < 2:
                return False, 'no room along the wire'
            if np.min(T[sel] @ T[sel][0]) < 0.999:
                return False, 'not on a straight run'
            for key in [('o', c) for c in self.fields] + [('c', c) for c in self.comp_fields]:
                v = self.field_at(w, key, P) - (ri + self.gap.get(key[1], 1.0))
                if v.min() < -0.05:
                    return False, 'needs %.1f mm more round it' % -v.min()
            hit = self.owners(P, ri, w.id)
            if hit:
                return False, 'touches %s' % ', '.join(sorted(hit))
            return True, ''
        self.item_pos = getattr(self, 'item_pos', {})
        for it in w.inline:
            L = float(it.get('length_mm', 20)); ri = float(it.get('od_mm', w.od)) / 2.0; at = it.get('at', 'b')
            if at == 'any':
                ok = False; why = 'no straight run long enough'
                for t0 in np.arange(cum[-1] - sb - L, sa - 1e-9, -2.0):
                    sel = (cum >= t0) & (cum <= t0 + L)
                    ok, why = fits(sel, ri)
                    if ok:
                        self.item_pos[(w.id, it.get('id', 'item'))] = (float(t0), float(t0 + L)); break
                if not ok:
                    return False, '%s: %s' % (it.get('id', 'item'), why)
                continue
            st = (sa if at == 'a' else sb) + float(it.get('offset_mm', 0.0))
            sel = (cum > st) & (cum <= st + L) if at == 'a' else (cum >= cum[-1] - st - L) & (cum < cum[-1] - st)
            ok, why = fits(sel, ri)
            if not ok:
                return False, '%s %s' % (it.get('id', 'item'), why)
            self.item_pos[(w.id, it.get('id', 'item'))] = (float(st), float(st + L)) if at == 'a' else (float(cum[-1] - st - L), float(cum[-1] - st))
        return True, ''

    def item_windows(self, w, secs):
        """each in-line item's window along the routed wire: where items_ok put it, else (a wire routed at the item's width all along) at its end"""
        out = {}
        Lw = G.length(secs); sa = self.stub(w, 'a'); sb = self.stub(w, 'b')
        for it in w.inline:
            iid = it.get('id', 'item'); L = float(it.get('length_mm', 20)); off = float(it.get('offset_mm', 0.0))
            pos = getattr(self, 'item_pos', {}).get((w.id, iid))
            if pos is None:
                pos = (sa + off, sa + off + L) if it.get('at', 'b') == 'a' else (Lw - sb - off - L, Lw - sb - off)
            out[iid] = [round(pos[0], 2), round(pos[1], 2)]
        return out

    def route_one(self, rt, allow_rip=True):
        w = rt.wire
        if getattr(self, 'item_pos', None):
            for k in [k for k in self.item_pos if k[0] == w.id]:
                del self.item_pos[k]
        last = None
        dr = self.direct(w)
        if dr is not None:
            return dr[0], dr[1], dr[2], 'direct', set()
        tries = [(m_, g_, True, w.bend_pref) for m_, g_ in (('orthogonal', 25.0), ('planar', 25.0), ('orthogonal', 120.0), ('free', 400.0))]
        if w.inline:
            tries += [(m_, g_, False, w.bend_pref) for m_, g_ in (('orthogonal', 40.0), ('free', 400.0))]
        tries += [(m_, g_, not w.inline, w.bend) for m_, g_ in (('orthogonal', 60.0), ('free', 400.0))]          # (last: the preferred bend down to the minimum)
        bp0 = w.bend_pref
        try:
            for mode, grow, whole, bp in tries:
                self.items_whole = whole; w.bend_pref = bp
                for soft in ((False, True) if allow_rip else (False,)):
                    res = self.search(w, mode, soft, grow)
                    if res is None:
                        continue
                    cells, qa, qb = res
                    sm = self.smooth(w, cells, qa, qb, mode, soft)
                    if sm is None:
                        last = 'bends do not fit (%s)' % mode
                        continue
                    pts, R, secs = sm
                    spare, where = self.check_smooth(w, secs)
                    if spare < -0.05:
                        last = 'smooth path %.2f mm too close at %s' % (-spare, where)
                        continue
                    if not whole:
                        okit, why = self.items_ok(w, secs)
                        if not okit:
                            last = why
                            continue
                    S, _ = G.sample(secs, 0.25 * self.grid.h)
                    hit = self.owners(S, w.r, w.id)
                    if hit and not soft:
                        last = 'touches %s after smoothing' % ', '.join(sorted(hit))
                        continue
                    if self.outranks(w, hit):
                        last = 'touches %s, which rank higher' % ', '.join(self.outranks(w, hit))
                        continue
                    L = G.length(secs)
                    if w.max_len and L > float(w.max_len) + 0.5:
                        last = 'route %.0f mm, longer than its %.0f mm' % (L, float(w.max_len))
                        continue
                    return pts, R, secs, '%s%s%s' % (mode, ', through others' if soft else '', '' if bp == bp0 else ', tightest bends'), hit
        finally:
            w.bend_pref = bp0; self.items_whole = True
        if allow_rip:                                                       # (last: a simple shape through other wires, which then move)
            dr = self.direct(w, soft=True)
            if dr is not None and not self.outranks(w, set(dr[4])):
                return dr[0], dr[1], dr[2], 'direct, through others', set(dr[4])
        rt.reason = last or 'no free path between its two pins'
        return None

    # -------------------------------------------------------------------------------------------------- all wires
    def run(self, max_rips=4):
        d = self.d
        order = sorted(d.wires, key=lambda w: (-w.priority, -(w.max_len is not None), -w.od, -np.linalg.norm(self.pin_world(w.a)[0] - self.pin_world(w.b)[0]), w.id))
        queue = [w.id for w in order]
        seen = 0; again = 0
        while queue or again < int(self.d.search.get('again', 2)):
            if not queue:                                                   # (wires that failed get two more turns once the others have moved)
                again += 1
                queue = [w.id for w in order if self.routes[w.id].status != 'routed']
                if not queue:
                    break
                self.log('  (again: %s)' % ', '.join(queue))
                for wid in queue:
                    self.routes[wid].rips = 0
                continue
            wid = queue.pop(0); rt = self.routes[wid]; seen += 1
            if seen > 12 * len(order) + 50:
                rt.reason = 'gave up (rip-up loop)'; continue
            res = self.route_one(rt, allow_rip=rt.rips < max_rips)
            if res is None:
                rt.status = 'failed'
                self.log('  %-10s FAILED: %s' % (wid, rt.reason))
                continue
            pts, R, secs, method, hit = res
            for other in sorted(hit):
                ort = self.routes[other]
                self.rip(ort); ort.rips += 1
                # make the place they fought over dearer for both
                nd, r = self.need(ort.wire)
                VX.rasterize_tube(G.sample(secs, 0.5)[0], r + 1.0, self.grid.lo, self.grid.h, self._tube_tmp(), 1)
                self.hist += self._tmp.astype(np.float32) * float(self.d.search.get('history', 0.5))
                self._tmp[:] = 0
                queue.append(other)
            self.commit(rt, pts, R, secs, method)
            self.log('  %-10s %-22s %6.0f mm  %d bends%s' % (wid, method, rt.length, len(R), ('  (moved %s)' % ', '.join(sorted(hit))) if hit else ''))
        return self.routes

    # -------------------------------------------------------------------------------------------------- final checks
    def audit(self):
        """every wire against every other (exact distances between sampled centre lines) and its bends"""
        rows = []
        ids = [k for k, rt in self.routes.items() if rt.status == 'routed']
        overl = []
        for i, a in enumerate(ids):
            A = self.routes[a]
            for b in ids[i + 1:]:
                B = self.routes[b]
                lo = np.maximum(A.samples.min(0), B.samples.min(0)) - 20; hi = np.minimum(A.samples.max(0), B.samples.max(0)) + 20
                if np.any(lo > hi):
                    continue
                dd, _ = G.min_pair_distance(A.samples, B.samples)
                need = A.wire.r + B.wire.r + self.gw
                if dd < need - 0.05:
                    overl.append([a, b, round(dd, 2), round(need, 2)])
        bends = []
        for k in ids:
            rt = self.routes[k]
            if len(rt.radii) and float(np.min(rt.radii)) < rt.wire.bend - 1e-6:
                bends.append([k, float(np.min(rt.radii)), rt.wire.bend])
        return dict(wire_overlaps=overl, bend_violations=bends, failed=[k for k, rt in self.routes.items() if rt.status != 'routed'])
