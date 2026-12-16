"""place.py - where each component goes: a deterministic beam search over its poses on the surfaces it may sit on.

Hard rules (a pose is dropped): inside the space and the surface's region; no obstacle cell within the clearance of its
class; its keep-clear volumes (connector mating room, lead exits, buttons) and the exit room of every pin free of
obstacles and of other parts; its removal path free of what stays; its predicted temperature under its limit.
Cost (weighted by the design's priorities): wire length (estimated over the pin exits, weighted by copper), heat
(temperature rise against the limit, and heat sources next to sensitive parts), safety (closeness to moving and
sealing parts) and tidiness (sitting against a wall or a neighbour). Ties break by a fixed order, so the same input
always gives the same layout."""
import math
import numpy as np
from .spec import Pose, poses_on, axis_of, evec, CLEARANCE


class Cand:
    """every legal pose of one component, as arrays"""
    def __init__(self, comp, poses, lo, hi, kc, pins, dirs, temp, safety):
        self.comp = comp; self.poses = poses; self.lo = lo; self.hi = hi; self.kc = kc
        self.pins = pins; self.dirs = dirs; self.temp = temp; self.safety = safety

    def __len__(self):
        return len(self.poses)


def exit_box(p, d, r, L, side=1.0):
    """the room a wire needs to leave a pin: a box along its direction (L: stub + bend + radius + clearance), r + side round it"""
    a = p.copy(); b = p + d * L
    lo = np.minimum(a, b) - (r + side); hi = np.maximum(a, b) + (r + side)
    k = int(np.argmax(np.abs(d)))
    # along the pin's own axis: from the pin face to the wire's outer edge in its first bend (stub + bend + r)
    if d[k] > 0:
        lo[k] = p[k]; hi[k] = b[k]
    else:
        hi[k] = p[k]; lo[k] = b[k]
    return lo, hi


def pin_room(design, comp):
    """for each pin: (wire radius, the length it needs straight out of the pin: stub + its bend + its radius)"""
    out = {}
    for w in design.wires:
        for (c, p), stub in ((w.a, w.stub_a), (w.b, w.stub_b)):
            if c != comp.id:
                continue
            pin = comp.pins[p]
            st = stub if stub is not None else (pin.stub if pin.stub is not None else design.rules['stub_mm'])
            m = design.rules['margin_mm'] if design.rules.get('margin_mm') is not None else 0.6 * design.h
            extra = float(design.extra_room.get('%s.%s' % (c, p), 0.0)) if hasattr(design, 'extra_room') else 0.0
            L = st + w.bend + w.r + design.rules['clearance']['hard'] + m + extra          # (what the router needs: stub, bend, radius, clearance, grid margin; more after a failed route)
            if w.splice:
                L = w.r + 1.0                                                              # (a soldered joint: the two leads meet straight)
            r0, L0 = out.get(p, (0.0, 0.0))
            out[p] = (max(r0, w.r + 0.5 * extra), max(L0, L))
    return out


def candidates(design, scene, comp, step):
    """every pose of comp that passes the static rules (obstacles, keep-clear, pin exits, removal, heat)"""
    if comp.fixed is not None:
        poses = [comp.fixed]
    elif comp.float:
        from .spec import poses_float
        poses = poses_float(comp, comp.step or step)
    else:
        poses = []
        for sid in comp.surfaces:
            poses += poses_on(comp, design.surfaces[sid], comp.step or step)
    if not poses:
        cd = Cand(comp, [], np.zeros((0, 3)), np.zeros((0, 3)), np.zeros((0, 0, 2, 3)), np.zeros((0, 0, 3)), np.zeros((0, 0, 3)), np.zeros(0), np.zeros(0))
        cd.px = np.zeros((0, 0, 2, 3)); cd.xpins = []; cd.onpart = np.zeros(0, dtype=object); cd.why = {'no surface to sit on': 1}; cd.tried = 0
        return cd
    lb = [p.box(*comp.local_box()) for p in poses]
    lo = np.array([b[0] for b in lb]); hi = np.array([b[1] for b in lb])
    gap_own = design.rules['part_clearance'].get(comp.clearance, 1.0) if comp.removable else 0.0
    ok = np.ones(len(poses), bool)
    # inside the space (and the component's own region, if it has one)
    why = {}
    def _drop(key, before):
        why[key] = int(before - ok.sum())
    if comp.fixed is None:                                          # (a fixed part is where the design puts it)
        n0 = ok.sum(); ok &= np.all(lo >= design.lo - 1e-6, axis=1) & np.all(hi <= design.hi + 1e-6, axis=1); _drop('outside the space', n0)
    if comp.region:
        r0, r1 = np.asarray(comp.region[0], float), np.asarray(comp.region[1], float)
        n0 = ok.sum(); ok &= np.all(lo >= r0 - 1e-6, axis=1) & np.all(hi <= r1 + 1e-6, axis=1); _drop('outside its own region', n0)
    # obstacles: the base face is left out (it sits on its surface)
    if comp.fixed is None:
        bases = []
        for p in poses:
            s = design.surfaces.get(p.surface) if p.surface else None
            bases.append((s.k, -s.sign, comp.pad) if s else None)
        hit = np.zeros(len(poses), np.int64)
        for key in sorted(set(bases), key=lambda q: (q is None, q)):
            idx = [i for i, b in enumerate(bases) if b == key and ok[i]]
            if idx:
                hit[idx] = scene.hits(lo[idx], hi[idx], own_gap=gap_own, base=key, parts=not comp.wire_clear)
        n0 = ok.sum(); ok &= hit == 0; _drop('too close to a fixed part', n0)
        # holes on the surface where nothing may sit
        n0 = ok.sum()
        for i, p in enumerate(poses):
            if not ok[i] or not p.surface:
                continue
            s = design.surfaces[p.surface]
            for a, b in s.holes:
                u, v = s.uv
                if lo[i, u] < b[0] and hi[i, u] > a[0] and lo[i, v] < b[1] and hi[i, v] > a[1]:
                    ok[i] = False; break
    if comp.fixed is None:
        _drop('on a keep-out area of its surface', n0)
    # keep-clear volumes and pin exits (world boxes per pose)
    n0 = ok.sum()
    room = pin_room(design, comp)
    side_ = design.rules['clearance']['hard'] + (design.rules['margin_mm'] if design.rules.get('margin_mm') is not None else 0.6 * design.h)          # (round the wire: what the router keeps)
    xpins = [pid for pid in sorted(room) if comp.pins[pid].kind != 'lead']          # (a factory lead leaves through its own grommet: its route is its test)
    K, P = len(comp.keepclear), len(xpins)
    kc = np.zeros((len(poses), K, 2, 3)); px = np.zeros((len(poses), P, 2, 3))
    for i, p in enumerate(poses):
        for j, (a, b, _) in enumerate(comp.keepclear):
            kc[i, j, 0], kc[i, j, 1] = p.box(a, b)
        for j, pid in enumerate(xpins):
            r, L = room[pid]; pin = comp.pins[pid]
            px[i, j, 0], px[i, j, 1] = exit_box(p.world(pin.at), p.wdir(pin.dir), r, L, side=side_)
    for arr in (kc, px) if comp.fixed is None else ():
        for j in range(arr.shape[1]):
            idx = np.where(ok)[0]
            if len(idx):
                hit = scene.hits(arr[idx, j, 0], arr[idx, j, 1], own_gap=0.0, classes=['hard', 'moving', 'seal', 'cover'], exact_gap=0.0)
                ok[idx[hit > 0]] = False
    _drop('no room for its keep-clear volumes or pin exits', n0)
    # removal path
    n0 = ok.sum()
    if comp.removable and comp.fixed is None:
        k, s = axis_of(comp.removable['dir']); T = float(comp.removable.get('travel_mm', 50))
        a = lo.copy(); b = hi.copy()
        if s > 0:
            b[:, k] += T
        else:
            a[:, k] -= T
        idx = np.where(ok)[0]
        if len(idx):
            hit = scene.hits(a[idx], b[idx], own_gap=0.0, classes=['hard', 'seal'], base=None, parts=True)
            ok[idx[hit > 0]] = False
    _drop('its removal path is blocked', n0)
    # heat
    temp = np.zeros(len(poses))
    for i, p in enumerate(poses):
        if comp.heat_W > 0:
            s = design.surfaces.get(p.surface) if p.surface else None
            R = comp.R_case + (s.R_KW if s else float(comp.d.get('heat', {}).get('R_air_KW', 20.0))); amb = s.ambient if s else 35.0
            temp[i] = amb + comp.heat_W * R
    if comp.heat_W > 0:
        n0 = ok.sum(); ok &= temp <= comp.max_C; _drop('too hot there (limit %.0f C)' % comp.max_C, n0)
    # safety: closeness to moving and sealing parts (cells within 3 mm beyond the rule)
    safety = np.zeros(len(poses))
    idx = np.where(ok)[0]
    if len(idx):
        safety[idx] = scene.hits(lo[idx], hi[idx], own_gap=3.0, classes=['moving', 'seal'], base=None)
    sel = np.where(ok)[0]
    pids = sorted(comp.pins)
    pins = np.array([[poses[i].world(comp.pins[q].at) for q in pids] for i in sel]) if pids else np.zeros((len(sel), 0, 3))
    dirs = np.array([[poses[i].wdir(comp.pins[q].dir) for q in pids] for i in sel]) if pids else np.zeros((len(sel), 0, 3))
    if len(sel) == 0:
        pins = np.zeros((0, len(pids), 3)); dirs = np.zeros((0, len(pids), 3))
    cd = Cand(comp, [poses[i] for i in sel], lo[sel], hi[sel], kc[sel], pins, dirs, temp[sel], safety[sel])
    cd.px = px[sel]; cd.xpins = xpins
    cd.onpart = np.array([(design.surfaces[p.surface].part or '') if p.surface else '' for p in cd.poses], dtype=object)          # (the part whose face it sits on)
    cd.why = {k: v for k, v in why.items() if v}; cd.tried = len(poses)
    return cd


def _sep(lo, hi, blo, bhi):
    """largest separation along any axis between boxes (N) and one box (negative: they overlap by that much)"""
    return np.max(np.stack([blo[None, :] - hi, lo - bhi[None, :]], axis=0), axis=0).max(axis=1)


class Layout:
    def __init__(self, design, scene, order, cands):
        self.design, self.scene, self.order, self.cands = design, scene, order, cands
        self.pid = {c: sorted(design.comps[c].pins) for c in design.comps}
        self.wires_of = {c: [w for w in design.wires if c in (w.a[0], w.b[0])] for c in design.comps}

    def exit_pt(self, cid, i, pin, w):
        cd = self.cands[cid]; j = self.pid[cid].index(pin)
        return cd.pins[i, j] + cd.dirs[i, j] * (self.design.rules['stub_mm'] + w.bend)

    def cost_vec(self, cid, state, idx=None):
        """the cost of every candidate pose of cid given the placed others (state: {cid: pose index})"""
        d = self.design; cd = self.cands[cid]
        n = len(cd)
        sel = np.arange(n) if idx is None else np.asarray(idx)
        if len(sel) == 0:
            return np.zeros(0), np.zeros(0, bool)
        ok = np.ones(len(sel), bool)
        lo, hi = cd.lo[sel], cd.hi[sel]
        comp = d.comps[cid]
        pcl = d.rules['part_clearance']
        gap_c = pcl.get(comp.clearance, 1.0)
        tidy = np.zeros(len(sel))
        for oid, oi in state.items():
            if oid == cid:
                continue
            oc = self.cands[oid]; other = d.comps[oid]
            g = max(gap_c if comp.removable else 0.3, pcl.get(other.clearance, 1.0) if other.removable else 0.3, 0.3)
            for a_, b_ in ((comp, other), (other, comp)):                  # (a part's own, smaller gap to a class, with its reason)
                ov = (a_.d.get('part_gap') or {}).get(b_.clearance) if b_.removable else None
                if ov is not None:
                    g = min(g, float(ov))
            if comp.wire_clear or other.wire_clear:                         # (an in-wire item keeps the wires' gap to the other's class)
                wc = d.rules['clearance']
                g = max(g, wc.get(other.clearance, 1.0) if comp.wire_clear and not other.wire_clear else 0.0,
                        wc.get(comp.clearance, 1.0) if other.wire_clear and not comp.wire_clear else 0.0)
            s = _sep(lo, hi, oc.lo[oi], oc.hi[oi])
            # a part on a surface that is the other's face rests on it: it may touch it, not enter it
            on_other = cd.onpart[sel] == oid
            other_on = oc.onpart[oi] == cid
            gg = np.where(on_other | other_on, 0.0, g)
            ok &= s >= gg - 1e-6
            tidy += np.exp(-np.maximum(0.0, s - g) / 3.0)                  # (neighbours close but clear: tidy)
            # keep-clear rooms and pin exits against bodies, both ways
            for box in list(oc.kc[oi]) + list(oc.px[oi]):
                ok &= _sep(lo, hi, box[0], box[1]) > 0.0
            for arr in (cd.kc, cd.px):
                for j in range(arr.shape[1]):
                    ok &= _sep(arr[sel, j, 0], arr[sel, j, 1], oc.lo[oi], oc.hi[oi]) > 0.0
            # two wires cannot leave into the same room, unless they are one wire between two pins that face each other in line
            for j, pid in enumerate(cd.xpins):
                for q, qid in enumerate(oc.xpins):
                    over = _sep(cd.px[sel, j, 0], cd.px[sel, j, 1], oc.px[oi, q, 0], oc.px[oi, q, 1]) <= 0.0
                    if not over.any():
                        continue
                    same = any({(w.a, w.b), (w.b, w.a)} & {((cid, pid), (oid, qid))} for w in self.wires_of[cid])
                    if same and any(w.splice and {(w.a, w.b), (w.b, w.a)} & {((cid, pid), (oid, qid))} for w in self.wires_of[cid]):
                        continue                                                     # (a splice's two leads meet in one room)
                    if same:
                        jj = self.pid[cid].index(pid); qq = self.pid[oid].index(qid)
                        da = cd.dirs[sel, jj]; db = oc.dirs[oi, qq]; pa = cd.pins[sel, jj]; pb = oc.pins[oi, qq]
                        facing = (da @ db) < -0.999
                        off = pb[None, :] - pa; lat = np.linalg.norm(off - (off * da).sum(1)[:, None] * da, axis=1)
                        inline = facing & (lat < 0.3) & ((off * da).sum(1) > 0)
                        ok &= ~over | inline
                    else:
                        ok &= ~over
        # wires to placed parts: estimated length (Manhattan between the pin exits) weighted by copper
        L = np.zeros(len(sel))
        for w in self.wires_of[cid]:
            for me, other in ((w.a, w.b), (w.b, w.a)):
                if me[0] != cid:
                    continue
                if other[0] == cid:
                    continue
                if other[0] not in state:
                    continue
                j = self.pid[cid].index(me[1])
                pa = cd.pins[sel, j] + cd.dirs[sel, j] * (d.rules['stub_mm'] + w.bend)
                pb = self.exit_pt(other[0], state[other[0]], other[1], w)
                est = np.abs(pa - pb[None, :]).sum(axis=1)
                wt = 1.0 + w.copper_mm2 / 2.0
                L += wt * est
                if w.max_len:
                    ok &= est <= float(w.max_len) * 1.15 + 5.0             # (a fixed-length lead must be able to reach)
        # heat: own rise against its limit, and next to heat-sensitive parts
        H = np.zeros(len(sel))
        if comp.heat_W > 0:
            H += (cd.temp[sel] - 35.0) / max(1.0, comp.max_C - 35.0)
        for oid, oi in state.items():
            other = d.comps[oid]; oc = self.cands[oid]
            src, sen = (comp, other) if comp.heat_W > 0 and other.sensitive else (other, comp) if other.heat_W > 0 and comp.sensitive else (None, None)
            if src is None:
                continue
            s = np.maximum(0.0, _sep(lo, hi, oc.lo[oi], oc.hi[oi]))
            H += src.heat_W / 10.0 * np.exp(-s / 20.0)
        S = cd.safety[sel] / 50.0
        p = d.prior
        cost = p['length'] * L / 100.0 + p['heat'] * H + p['safety'] * S - p['tidy'] * tidy * 0.1
        return cost, ok

    def total(self, state):
        tot = 0.0
        for cid, i in state.items():
            c, ok = self.cost_vec(cid, {k: v for k, v in state.items() if k != cid}, [i])
            tot += float(c[0]) * 0.5
        return tot


def place(design, scene, log=print):
    """the layout: {cid: Pose}, and a report (what was tried, what failed). When a part finds no pose once others are
    placed, the search starts again with that part moved to the front of the order (at most 'reorders' times)"""
    step = float(design.search['step_mm'])
    cands = {}
    for cid in sorted(design.comps):
        cands[cid] = candidates(design, scene, design.comps[cid], step)
    report = dict(candidates={c: len(v) for c, v in cands.items()}, failed=[])
    empty = [c for c, v in cands.items() if len(v) == 0]
    if empty:
        report['failed'] = ['%s: none of its %d poses is legal (%s)' % (c, getattr(cands[c], 'tried', 0), ', '.join('%s: %d' % kv for kv in sorted(getattr(cands[c], 'why', {}).items()))) for c in empty]
        return None, report
    fixed = [c for c in sorted(design.comps) if design.comps[c].fixed is not None]
    movable = [c for c in design.comps if c not in fixed]
    deg = {c: len([w for w in design.wires if c in (w.a[0], w.b[0])]) for c in design.comps}
    movable.sort(key=lambda c: (-design.comps[c].priority, -deg[c], -float(np.prod(design.comps[c].size)), c))          # the most connected part first
    tried = []
    for attempt in range(int(design.search.get('reorders', 4)) + 1):
        poses, rep = _place_order(design, scene, cands, fixed, list(movable), log)
        tried.append(dict(order=list(movable), failed=rep.get('failed', [])))
        if poses is not None:
            rep['orders_tried'] = tried
            rep['candidates'] = report['candidates']
            return poses, rep
        bad = rep['failed_part']
        if bad not in movable or movable.index(bad) == 0:
            break
        movable.remove(bad); movable.insert(0, bad)
        log('  %s found no pose: trying again with it placed first' % bad)
    rep['orders_tried'] = tried
    rep['candidates'] = report['candidates']
    return None, rep


def _place_order(design, scene, cands, fixed, movable, log):
    report = dict(failed=[])
    order = fixed + movable
    lay = Layout(design, scene, order, cands)
    B, K = int(design.search['beam']), int(design.search['per_state'])
    beam = [(0.0, {c: 0 for c in fixed})]
    for cid in movable:
        nxt = []
        for cost0, st in beam:
            c, ok = lay.cost_vec(cid, st)
            idx = np.where(ok)[0]
            if not len(idx):
                continue
            o = idx[np.lexsort((idx, c[idx]))][:K * 8]
            picked = []; seen = set()
            for i in o:                                               # diverse: not two poses of the same part 10 mm apart
                key = (cands[cid].poses[i].surface, cands[cid].poses[i].rot, tuple(np.round(cands[cid].lo[i] / 10.0).astype(int)))
                if key in seen:
                    continue
                seen.add(key); picked.append(i)
                if len(picked) >= K:
                    break
            # and the poses pushed to the ends of each surface (packing against an end leaves the most room for the rest)
            cd_ = cands[cid]
            for sid in sorted(set(cd_.poses[i].surface for i in idx), key=str):
                sub = [i for i in idx if cd_.poses[i].surface == sid]
                for ax in range(3):
                    for fn in (np.argmin, np.argmax):
                        j = sub[int(fn([cd_.lo[i][ax] for i in sub]))]
                        if j not in picked:
                            picked.append(j)
            for i in picked:
                s2 = dict(st); s2[cid] = int(i)
                nxt.append((cost0 + float(c[i]), s2))
        if not nxt:
            # a pair search: the movable part that blocks it most is placed again together with it (every pose of the blocker
            # that leaves cid somewhere legal; the pair with the least cost wins)
            rescued = _pair_rescue(lay, cands, beam, cid, fixed, log)
            if rescued:
                nxt = rescued
        if not nxt:
            st = beam[0][1]; cd = cands[cid]; blame = {}
            for oid, oi in st.items():
                oc = cands[oid]; s = _sep(cd.lo, cd.hi, oc.lo[oi], oc.hi[oi])
                n = int((s < 0.3).sum())
                for box in list(oc.kc[oi]) + list(oc.px[oi]):
                    n += int((_sep(cd.lo, cd.hi, box[0], box[1]) <= 0).sum())
                if n:
                    blame[oid] = n
            report['failed'].append('%s: its %d legal poses all clash with parts already placed (%s); alone it was limited by: %s' % (
                cid, len(cd), ', '.join('%s %d' % kv for kv in sorted(blame.items(), key=lambda q: -q[1])), ', '.join('%s: %d' % kv for kv in sorted(getattr(cd, 'why', {}).items())) or 'nothing'))
            report['failed_part'] = cid
            return None, report
        nxt.sort(key=lambda q: (round(q[0], 9), [q[1][k] for k in order if k in q[1]]))
        beam = nxt[:B]
        have = {q[1][cid] for q in beam}
        for q in nxt[B:]:                                              # (the end-packed poses stay in the beam even when they cost more)
            if q[1][cid] not in have and len(beam) < 3 * B:
                beam.append(q); have.add(q[1][cid])
        log('  placed %-14s %d poses, best cost %.3f' % (cid, len(cands[cid]), beam[0][0]))
    best = beam[0][1]
    # refinement: each part once more against all the others (full cost), until nothing moves
    for rnd in range(int(design.search['rounds'])):
        moved = 0
        for cid in movable:
            others = {k: v for k, v in best.items() if k != cid}
            c, ok = lay.cost_vec(cid, others)
            idx = np.where(ok)[0]
            if not len(idx):
                continue
            i = int(idx[np.lexsort((idx, c[idx]))][0])
            cur = best[cid]
            c_cur, ok_cur = lay.cost_vec(cid, others, [cur])
            if i != cur and (not ok_cur[0] or c[i] < c_cur[0] - 1e-6):
                best[cid] = i; moved += 1
        log('  refinement round %d: %d parts moved' % (rnd + 1, moved))
        if not moved:
            break
    poses = {c: cands[c].poses[i] for c, i in best.items()}
    report['cost'] = lay.total(best)
    report['temperature_C'] = {c: round(float(cands[c].temp[i]), 1) for c, i in best.items() if design.comps[c].heat_W > 0}
    return poses, report


def _pair_rescue(lay, cands, beam, cid, fixed, log, max_poses=400):
    """when cid has no pose: for the best few states, try every pose of the placed movable part that blocks it most, with cid's best pose beside it"""
    out = []
    for cost0, st in beam[:4]:
        cd = cands[cid]; blame = {}
        for oid, oi in st.items():
            if oid in fixed:
                continue
            oc = cands[oid]; s_ = _sep(cd.lo, cd.hi, oc.lo[oi], oc.hi[oi]); n = int((s_ < 0.3).sum())
            for box in list(oc.kc[oi]) + list(oc.px[oi]):
                n += int((_sep(cd.lo, cd.hi, box[0], box[1]) <= 0).sum())
            if n:
                blame[oid] = n
        if not blame:
            continue
        bid = max(sorted(blame), key=lambda k: blame[k])
        rest = {k: v for k, v in st.items() if k != bid}
        cb, okb = lay.cost_vec(bid, rest)
        idx = np.where(okb)[0]
        if not len(idx):
            continue
        idx = idx[np.lexsort((idx, cb[idx]))][:max_poses]
        best = None
        for i in idx:
            s2 = dict(rest); s2[bid] = int(i)
            c, ok = lay.cost_vec(cid, s2)
            j = np.where(ok)[0]
            if not len(j):
                continue
            jj = int(j[np.lexsort((j, c[j]))][0])
            tot = float(cb[i]) + float(c[jj])
            if best is None or tot < best[0] - 1e-9:
                best = (tot, int(i), jj)
        if best is not None:
            s2 = dict(rest); s2[bid] = best[1]; s2[cid] = best[2]
            out.append((cost0 + best[0], s2))
            log('  %s found no pose: placed again together with %s' % (cid, bid))
    return out
