"""joints8.py — V8's screwed joints in the stress model, as they are really built. Grown from V7's joints7.py.

A joint is two parts whose flat faces lie on each other, pressed together by screws:
- FACES press and never pull (one-sided, K_FACE per mm2), only where both sides are flat and square to the screw (within 1 deg).
- SCREWS: each is tightened to the LOWEST force its torque can give (screws8.py) and is then a spring of its own stiffness. Its force presses under its head (a ring; for a
  countersunk head its cone) and, at the other end, under a nut (a ring), on the seat of a captive nut ('tee': the two faces beside the screw's slot in the plate's edge),
  or on a thread, most on its first turns.
- FRICTION: the faces a screw presses together (a cone from its head and from its nut) hold sideways up to MU x the force pressing this joint's faces in that load case: all of the
  faces nearest to that screw, not only the cone's (until version 4, only the cone's: the cross member's plates lost a quarter of their friction, 24.7 of 32.4 kN, and its rails "slid" in LC4
  where the bolts' whole force holds them). Past that they slip and keep pushing back with exactly that force. One patch holds two directions, but not a twist: a long narrow face (a squeezed cross plate's end) gets two to four patches, and the only screw of a joint three sectors
  (30 Nov: the two bars, one screw at each end, could spin freely; one turned by 40 rad and the front half hardly settled).
- SQUEEZED PLATES ('via'): the cross member's M12 bolts run between two upright plates and squeeze them without going through them: their end faces are joints like any other.
- LOOSE WASHERS (a hole's role 'wsh'): a washer between two parts, such as at the bars' ends. Its faces only push, on both sides, but it does not slide on the part nearer the thread, and it adds
  no play: the screw is fixed in that part, so the other one can move by its own hole's play and no more (counting the washer's hole too would let it move 0.95 mm instead of 0.35).
- SCREWS IN THEIR HOLES: once the parts have slid by the play of their holes (and PLAY_EXTRA), the screw pushes on them: K_BEAR x its diameter (not for captive nuts, whose
  slots are open one way, nor for squeezed plates). One joint works like that by design: the hinge leaf on the front rail (study/leaf_bolts8.py); every other one must not slide.
- TABS: their sides press on the slot's walls once the play is used up, the CAD's play plus PLAY_EXTRA a side; never pull, no friction.
Checked by study/joint_check8.py."""
import math
import numpy as np
import scipy.sparse as sp
import screws8 as S8
from fem8 import face_out, tri_area

VERSION = 6          # (V9: the hinge leaves' lower bolts are countersunk, the upper ones button heads with nuts)
MU = 0.15                    # friction between the clamped faces (as-rolled or anodised 6061, dry)
K_FACE, K_TAB, K_CLAMP = 3.0e4, 1.0e5, 3.0e4      # N/mm per mm2: faces that press, a tab's side, a friction patch (METHODS: V7's studies gave 1e4..1e5; results move by 5-15 %)
STICK = 10.0                 # friction x pressing force that a loose washer's other face can hold: more than any load, so only its first face slides (both have the same friction)
K_BEAR = 1.0e4               # N/mm per mm of screw diameter: a screw in two 10 mm aluminium plates (Huth's formula for bolted joints gives 8.5e4 N/mm for M8)
PLAY_EXTRA = 0.10            # mm a side on top of the CAD's play (0.2): slot and tab both at the loose end of a cutting shop's +/-0.1
FLAT = math.cos(math.radians(1.0))
R_TAP = {5: 2.1, 6: 2.5, 8: 3.4, 10: 4.25, 12: 5.1}
R_HOLE = {5: 2.75, 6: 3.2, 8: 4.2, 10: 5.25, 12: 6.5}
# head: washer thickness under it and the radius it presses on (a washer: its outside); end: 'tap', 'tee' or ('nut', washer thickness, radius)
HEAD = dict(leaf=(0.0, 7.0), rib=(0.0, 5.2), cbar=(1.6, 6.0), brg_o=(0.0, 4.2), brg_i=(1.0, 5.0), bar=(4.0, 11.6), xm=(7.5, 12.0))
CSK = ('leg', 'web', 'brg_c', 'leafc')
END = dict(leaf=('nut', 2.6, 8.0), leafc=('nut', 2.6, 8.0), leg='tee', web='tee', rib='tee', cbar='tee', brg_o='tap', brg_i='tap', brg_c='tap', bar='tap', xm=('nut', 2.5, 12.0))


def settings(): return dict(version=VERSION, mu=MU, k_face=K_FACE, k_tab=K_TAB, k_clamp=K_CLAMP, k_bear=K_BEAR, play_extra=PLAY_EXTRA, preload={k: round(S8.BY[k].lo) for k in sorted(END)})


def square_to(ax):
    e1 = np.cross(ax, [1.0, 0.0, 0.0] if abs(ax[0]) < 0.9 else [0.0, 1.0, 0.0]); e1 = e1 / np.linalg.norm(e1)
    return e1, np.cross(ax, e1)


def fasteners(holes, centre, names, joints, via_near=26.0):
    """the screws of the joints in 'joints' (pairs of names), from the CAD's HOLES: {sorted pair: [screw, ...]}. centre: name -> its middle. A screw lists 'pairs', the faces it
    presses together, each as (part nearer its head, the other). Every pair a screw presses together must be in 'joints'"""
    want = {tuple(sorted(x)) for x in joints if x[0] in names and x[1] in names}; out = {}
    for h in holes:
        sk = h.get('sk')
        if sk not in END: continue
        ro = {k: v for k, v in {**h['parts'], **h.get('fea', {})}.items() if k in names}
        if len(ro) < 2: continue
        ax = np.asarray(h['a'], float); ax = ax / np.linalg.norm(ax); o = np.asarray(h['p'], float)
        order = sorted(ro, key=lambda k: float((o - centre[k]) @ ax))
        f = dict(fid=h['fid'], sk=sk, d=int(h['d']), o=o, ax=ax, Ls=float(h['L']), order=order, csk=sk in CSK, via=[], loose=[k for k in order if ro[k] == 'wsh'])
        f['t_w'], f['r_b'] = (0.0, S8.CSK[f['d']] / 2) if f['csk'] else HEAD[sk]
        e = END[sk]; f['end'] = e if isinstance(e, str) else e[0]
        if f['end'] == 'nut': f['t_n'], f['r_n'] = e[1], e[2]
        if f['end'] == 'tee': f['r_n'], f['seat'] = S8.DN_F[f['d']] / 2 + 0.6, h['tee']['seat']
        pairs = [(a, b) for a, b in zip(order[:-1], order[1:])]
        if h.get('via'):
            near = [v for v in h['via'] if v in names and np.linalg.norm((centre[v] - o) - ax * ((centre[v] - o) @ ax)) < via_near]
            pr = []
            for a, b in pairs:
                za, zb = float(centre[a] @ ax), float(centre[b] @ ax)
                mid = [v for v in near if min(za, zb) < float(centre[v] @ ax) < max(za, zb)]
                if mid: f['via'] += mid; pr += [(a, v) for v in mid] + [(v, b) for v in mid]
                else: pr.append((a, b))
            pairs = pr
            if len(near) != 4 or sorted(f['via']) != sorted(near): raise RuntimeError('%s squeezes %s, found %s' % (h['fid'], f['via'], near))
        f['pairs'] = pairs
        for a, b in pairs:
            k = tuple(sorted((a, b)))
            if k not in want: raise RuntimeError('%s presses %s on %s, which is not in the list of joints' % (h['fid'], a, b))
            out.setdefault(k, []).append(f)
    for k in want:
        if k not in out: raise RuntimeError('joint %s ~ %s has no screw in the CAD' % k)
    return out


def own_area(p, btri, n_tri, nodes, dirs, cos_min=0.7):
    """for each node, the area its own part's faces turned towards 'dirs' give it (a third of each such triangle that touches it)"""
    ar = tri_area(p, btri); want = set(nodes.tolist()); touch = {}
    for k in np.where(np.isin(btri, nodes).any(axis=1))[0]:
        for v in btri[k]:
            if int(v) in want: touch.setdefault(int(v), []).append(k)
    out = np.zeros(len(nodes))
    for i, (v, d) in enumerate(zip(nodes.tolist(), dirs)):
        ks = np.asarray(touch.get(v, []), int)
        if len(ks): out[i] = ar[ks[(n_tri[ks] @ d) > cos_min]].sum() / 3.0
    return out


def balanced(q, w, o, ax):
    """weights that add up to 1 and (by a linear correction) are centred exactly on the axis, so the force makes no false moment"""
    r = q - o; e1, e2 = square_to(ax); B = np.column_stack([np.ones(len(q)), r @ e1, r @ e2])
    out = w * (B @ np.linalg.solve(B.T @ (w[:, None] * B), np.array([1.0, 0.0, 0.0])))
    if out.min() < -0.02 * out.max(): raise RuntimeError('a screw presses or pulls on an uneven patch (least %.3f of the largest weight): refine the mesh there' % (out.min() / out.max()))
    return np.maximum(out, 0.0)


def node_weights(tri, a):
    acc = {}
    for t_, ai in zip(tri, a):
        for v in t_: acc[int(v)] = acc.get(int(v), 0.0) + ai / 3.0
    ids = np.array(sorted(acc)); return ids, np.array([acc[i] for i in ids])


def facing(p, tr, btri_a, nb_a, OPP):
    """of the rows tr (part a's nodes against part b): the ones straight across from a face turned towards them; that face's normal, the gap, and the node's own area turned the other
    way. nb_a: part a's outward normals"""
    a_ = tr[:, 0].astype(int); b_ = tr[:, 1:4].astype(int); nrm = face_out(p, b_, OPP); off = p[a_] - np.einsum('nk,nkc->nc', tr[:, 4:7], p[b_])
    gap = np.einsum('nc,nc->n', off, nrm); side = np.linalg.norm(off - gap[:, None] * nrm, axis=1); ar = own_area(p, btri_a, nb_a, a_, -nrm)
    return (side < 0.05) & (gap > -0.02) & (ar > 0), nrm, gap, ar


class Joints:
    def __init__(self): self.pairs, self.screws, self.patches, self.contacts = [], [], [], []

    @staticmethod
    def rows(p, tr, na, nb, btri_a, nrm_a, OPP, fs):
        """contact rows of part na's nodes on part nb for a screwed joint: its faces ('seat') and its tab's sides ('tab')"""
        ok, nrm, gap, ar = facing(p, tr, btri_a, nrm_a, OPP); c = np.abs(nrm @ fs[0]['ax']); key = tuple(sorted((na, nb))); out = []
        flat = own_area(p, btri_a, nrm_a, tr[:, 0].astype(int), -nrm, FLAT); seat, tab = ok & (c > FLAT) & (flat > 0), ok & (c < 0.3)
        if seat.any():
            g = gap[seat]
            if g.max() > 0.02: seat = seat & (gap <= 0.02)                   # a face that stands off (a tab's end, a step): it is not this joint's face
            if seat.any(): out.append(dict(rows=tr[seat], n=nrm[seat], g0=np.zeros(int(seat.sum())), k=K_FACE * flat[seat] / 2.0, joint=key, kind='seat'))
        if tab.any(): out.append(dict(rows=tr[tab], n=nrm[tab], g0=np.maximum(gap[tab], 0.0) + PLAY_EXTRA, k=K_TAB * ar[tab] / 2.0, joint=key, kind='tab'))
        return out

    def build(self, p, names, btri, OPP, J, C, rows_of, along):
        """after every contact row has its number. J: pair -> its screws; C: the contact rows; rows_of: (pair, kind) -> row numbers; along: direction a squeezed plate's face is long in"""
        owner = {int(v): k for k, t in enumerate(btri) for v in np.unique(t)}; rw = C['rows']; meet = {}
        for key, fs in J.items():
            seat = rows_of.get((key, 'seat'), np.zeros(0, int)); tab = rows_of.get((key, 'tab'), np.zeros(0, int))
            if not len(seat): raise RuntimeError('joint %s ~ %s: no face rows (the parts do not touch)' % key)
            A, B = next(x for x in fs[0]['pairs'] if tuple(sorted(x)) == key); ha = names.index(A); qa = p[rw[seat, 0].astype(int)]
            for f in fs:
                if next(x for x in f['pairs'] if tuple(sorted(x)) == key) != (A, B) or f['ax'] @ fs[0]['ax'] < 0.999: raise RuntimeError('joint %s ~ %s: its screws come from both sides' % key)
            sgn = np.where(np.array([owner[int(v)] for v in rw[seat, 0]]) == ha, 1.0, -1.0)            # A minus B, whichever side the row's node is on
            rad = np.column_stack([np.linalg.norm((qa - f['o']) - np.outer((qa - f['o']) @ f['ax'], f['ax']), axis=1) for f in fs]); near = np.argmin(rad, axis=1)
            for j, f in enumerate(fs):
                mine = near == j
                if not mine.any(): raise RuntimeError('joint %s ~ %s: screw %s has no face under it' % (*key, f['fid']))
                z_m = float(np.median((qa[mine] - f['o']) @ f['ax'])); meet[(key, f['fid'])] = z_m; e1, e2 = square_to(f['ax'])
                if A in f['via'] or B in f['via']:                             # a squeezed plate's end: several patches along it, so it can hold a twist too. It can be in two
                    s_ = qa[mine] @ along; ids = np.where(mine)[0]; o_ = np.argsort(s_); groups = []          # pieces (a tab in its middle): three patches on a long piece, two on a shorter one
                    for pc in np.split(o_, np.where(np.diff(s_[o_]) > 5.0)[0] + 1):
                        ext = float(np.ptp(s_[pc])); m_ = 3 if ext > 25.0 else 2 if ext > 7.0 else 1; lim = np.linspace(s_[pc].min() - 1e-6, s_[pc].max() + 1e-6, m_ + 1)
                        groups += [ids[pc[(s_[pc] >= lim[k]) & (s_[pc] < lim[k + 1])]] for k in range(m_)]
                else:
                    r_p = f['r_b'] + 0.5 * max(-z_m - f['t_w'] - (0.25 * (S8.CSK[f['d']] - 2 * R_HOLE[f['d']]) if f['csk'] else 0.0), 0.0)       # a cone from its head ...
                    if f['end'] in ('nut', 'tee'): r_p = min(r_p, f['r_n'] + 0.5 * max(z_m - self._nut_face(p, f, btri[names.index(f['order'][-1])], OPP, key, z_m), 0.0))      # ... and from its nut
                    ids = np.where(mine & (rad[:, j] <= r_p))[0]; groups, press = [ids], [np.where(mine)[0]]
                    if len(fs) == 1 and len(ids) >= 9:                                         # the joint's only screw: three sectors
                        sector = lambda i: np.floor((np.arctan2((qa[i] - f['o']) @ e2, (qa[i] - f['o']) @ e1) + math.pi) / (2 * math.pi / 3) - 1e-9).astype(int) % 3
                        if all((sector(ids) == k).any() for k in range(3)): groups, press = [[i[sector(i) == k] for k in range(3)] for i in (ids, press[0])]
                if A in f['via'] or B in f['via']: press = groups                              # (they already have every face)
                for ids, prs in zip(groups, press):
                    if not len(ids): raise RuntimeError('joint %s ~ %s: screw %s presses no face' % (*key, f['fid']))
                    w = C['k'][seat[ids]] / K_FACE
                    held = f['end'] in ('tap', 'nut') and not (A in f['via'] or B in f['via']); first, last = f['order'][0], f['order'][-1]
                    pl = lambda n: 0.0 if n in f.get('loose', ()) or (n == first and f['csk']) or (n == last and f['end'] == 'tap') else R_HOLE[f['d']] - f['d'] / 2.0          # no play in its cone, its thread or a loose washer
                    stuck = A in f.get('loose', ()); held = held and not stuck
                    self.patches.append(dict(mu=STICK if stuck else MU, play=PLAY_EXTRA + pl(A) + pl(B) if held else np.inf, kb=K_BEAR * f['d'] / len(groups) if held else 0.0, d=f['d'],
                                             joint=key, fid=f['fid'], rows=seat[ids], press=seat[prs], w=w / w.sum(), sgn=sgn[ids], dirs=(e1, e2), area=float(w.sum()), k=K_CLAMP * float(w.sum()),
                                             at=(qa[ids] * w[:, None]).sum(0) / w.sum()))
            self.pairs.append(dict(joint=key, head=A, thread=B, seat=seat, tab=tab, fids=[f['fid'] for f in fs]))
        done = set()
        for key, fs in J.items():
            for f in fs:
                if f['fid'] in done: continue
                done.add(f['fid']); last = tuple(sorted(f['pairs'][-1]))
                self.screws.append(self._screw(p, f, btri[names.index(f['order'][0])], btri[names.index(f['order'][-1])], OPP, meet[(last, f['fid'])], key))
        for (key, kind), ids in rows_of.items():
            if kind not in ('seat', 'tab'):
                nd_ = rw[ids, 0].astype(int); mine = np.array([owner[int(v)] for v in nd_]) == names.index(key[0])
                at_ = np.where(mine[:, None], p[nd_], np.einsum('nk,nkc->nc', rw[ids, 4:7], p[rw[ids, 1:4].astype(int)]))
                self.contacts.append(dict(joint=key, kind=kind, rows=ids, x=at_, dirs=C['n'][ids] * (C['s'][ids] * np.where(mine, 1.0, -1.0))[:, None]))
        return self

    @staticmethod
    def _polar(p, f, t):
        c = p[t].mean(axis=1) - f['o']; z = c @ f['ax']; return z, np.linalg.norm(c - np.outer(z, f['ax']), axis=1)

    def _nut_face(self, p, f, tri, OPP, key, z_joint):
        """depth of the face under the nut (0 at the head, negative inwards): the last part's far face; a captive nut's seat lies a known depth behind the joint's faces (other faces
        of that plate, its far edge for one, look the same way)"""
        if f['end'] == 'tee': return z_joint - f['seat']
        z, r = self._polar(p, f, tri); far = np.where((r < f['r_n'] + 0.4) & (r > R_HOLE[f['d']] - 0.5))[0]
        if len(far): far = far[face_out(p, tri[far], OPP) @ f['ax'] < -0.95]
        if not len(far): raise RuntimeError('joint %s ~ %s: no face under the nut of %s' % (*key, f['fid']))
        return float(np.median(z[far]))

    def _screw(self, p, f, tri_h, tri_t, OPP, z_last, key):
        """one screw: the weights of its force on the part under its head (+) and on the last part's thread or under its nut (-), its stiffness and preload"""
        o, ax, d, fid = f['o'], f['ax'], f['d'], f['fid']

        def ring(tri, plane, side, r_b, what, share):
            z, r = self._polar(p, f, tri); near = np.where((np.abs(z - plane) < 0.1) & (r > R_HOLE[d] - 0.5) & (r < r_b + 0.3))[0]
            if len(near): near = near[face_out(p, tri[near], OPP) @ ax * side > 0.95]
            t = tri[near]; full = math.pi * (r_b ** 2 - R_HOLE[d] ** 2); got = tri_area(p, t).sum() if len(t) else 0.0
            if got < share * full: raise RuntimeError('joint %s ~ %s: only %.0f of %.0f mm2 under the %s of %s found (refine the mesh)' % (*key, got, full, what, fid))
            return t, tri_area(p, t)
        if f['csk']:                                                                                   # the countersink's cone
            z, r = self._polar(p, f, tri_h); hh = (S8.CSK[d] / 2 - R_HOLE[d]) + 1.5
            near = np.where((z < 0.3) & (z > -hh - 0.5) & (r > R_HOLE[d] - 0.3) & (r < S8.CSK[d] / 2 + 0.8))[0]
            if len(near): c = face_out(p, tri_h[near], OPP) @ ax; near = near[(c > 0.5) & (c < 0.9)]
            if not len(near): raise RuntimeError('joint %s ~ %s: no countersink found for %s' % (*key, fid))
            th, wh = tri_h[near], tri_area(p, tri_h[near])
        else: th, wh = ring(tri_h, -f['t_w'], 1.0, f['r_b'], 'head', 0.4)
        z, r = self._polar(p, f, tri_t)
        if f['end'] in ('nut', 'tee'):
            z_n = self._nut_face(p, f, tri_t, OPP, key, z_last); tt, wt = ring(tri_t, z_n, -1.0, f['r_n'], 'nut', 0.4 if f['end'] == 'nut' else 0.22)
        else:
            Le = f['Ls'] + z_last; z0 = z_last - S8.P_[d]                                              # engaged thread; its entrance is chamfered: it starts one turn down
            near = np.where((z < z0) & (z > z_last - Le) & (r > 0.8 * R_TAP[d]) & (r < 1.15 * R_TAP[d]))[0]
            if len(near): near = near[np.abs(face_out(p, tri_t[near], OPP) @ ax) < 0.2]
            if not len(near): raise RuntimeError('joint %s ~ %s: no thread found for %s' % (*key, fid))
            tt = tri_t[near]; wt = tri_area(p, tt) * np.maximum(1.0 - (z0 - z[near]) / max(Le - S8.P_[d], 1.0), 0.02)
        nodes, w = [], []
        for t_, a_, sg in ((th, wh, 1.0), (tt, wt, -1.0)):
            ids, wi = node_weights(t_, a_); b = balanced(p[ids], wi, o, ax); nodes.append(ids); w.append(sg * b / b.sum())
        return dict(joint=key, fid=fid, sk=f['sk'], d=d, o=o, ax=ax, nodes=np.concatenate(nodes), w=np.concatenate(w), k=S8.BY[f['sk']].k, preload=float(S8.BY[f['sk']].lo), high=float(S8.BY[f['sk']].hi))

    # ------------------------------------------------------------------ what the solver needs
    def matrices(self, N, nd, rw):
        """Vf (two columns per patch: part A's sliding relative to part B), Vs (one per screw: its stretch)"""
        ri, ci, va = [], [], []
        for g, q in enumerate(self.patches):
            st = rw[q['rows']]; nodes = np.column_stack([st[:, 0].astype(int), st[:, 1:4].astype(int)]); co = np.column_stack([np.ones(len(st)), -st[:, 4:7]]) * (q['w'] * q['sgn'])[:, None]
            for m, e in enumerate(q['dirs']):
                for c in range(3):
                    if abs(e[c]) < 1e-12: continue
                    ri.append(nd[c, nodes].ravel()); ci.append(np.full(nodes.size, 2 * g + m)); va.append((co * e[c]).ravel())
        Vf = sp.csc_matrix((np.concatenate(va), (np.concatenate(ri), np.concatenate(ci))), shape=(N, 2 * len(self.patches)))
        ri, ci, va = [], [], []
        for k, s in enumerate(self.screws):
            for c in range(3):
                if abs(s['ax'][c]) > 1e-12: ri.append(nd[c, s['nodes']]); ci.append(np.full(len(s['nodes']), k)); va.append(s['w'] * s['ax'][c])
        return Vf, sp.csc_matrix((np.concatenate(va), (np.concatenate(ri), np.concatenate(ci))), shape=(N, len(self.screws)))

    def patch_force(self, g, k): return np.array([float((k[q['press']] * np.maximum(-g[q['press']], 0.0)).sum()) for q in self.patches])
    def limits(self, force): return np.array([q['mu'] for q in self.patches]) * np.asarray(force, float)

    def first_limits(self, hi=False):
        pre = {s['fid']: s['high' if hi else 'preload'] for s in self.screws}; n = {}
        for q in self.patches: n[(q['joint'], q['fid'])] = n.get((q['joint'], q['fid']), 0) + 1
        return self.limits([pre.get(q['fid'], 0.0) / n[(q['joint'], q['fid'])] for q in self.patches])

    def nodes(self):
        q = [s['nodes'] for s in self.screws]; return np.unique(np.concatenate(q)) if q else np.zeros(0, int)

    def report(self, names, node_part, X, V, Vf, kt, g, T, S, slide, cap, comp_nodes, Tb):
        """per joint: what passes from the part nearer the heads ('by') to the other ('on'), its screws, faces, friction, screws on their holes and tab; and every other contact.
        T: each patch's whole force (friction and the screw on its hole), Tb: the screw's part"""
        out = []
        for q in self.pairs:
            pat = [k for k, x in enumerate(self.patches) if x['joint'] == q['joint']]; scr = [k for k, x in enumerate(self.screws) if x['fid'] in q['fids']]
            press = np.zeros(len(g)); r_ = np.concatenate([q['seat'], q['tab']]); press[r_] = (kt * np.minimum(g, 0.0))[r_]
            tab_only = np.zeros(len(g)); tab_only[q['tab']] = press[q['tab']]; tf = np.zeros(Vf.shape[1])
            for k in pat: tf[2 * k:2 * k + 2] = T[k]
            own = node_part == names.index(q['thread']); on_thread = lambda col: (comp_nodes(-col)[own], X[own])
            f_all, x_all = on_thread(V @ press + Vf @ tf); f_tab, _ = on_thread(V @ tab_only)
            at = np.mean([self.patches[k]['at'] for k in pat], axis=0); F, M = f_all.sum(0), np.cross(x_all - at, f_all).sum(0)
            squeezed = any(q['joint'] != tuple(sorted(x)) for x in [(q['head'], q['thread'])]) or any(n.startswith(('xa_', 'xb_')) for n in q['joint'])
            if not squeezed:                                                                           # (a bolt beside squeezed plates pulls on neither of them)
                for k in scr: F = F + S[k] * self.screws[k]['ax']; M = M + np.cross(self.screws[k]['o'] - at, S[k] * self.screws[k]['ax'])
            rows = []
            for k in pat:
                x = self.patches[k]; i = next(j for j in scr if self.screws[j]['fid'] == x['fid']); s = self.screws[i]; op = g[x['rows']]
                rows.append(dict(fid=x['fid'], sk=s['sk'], at=[round(float(v), 1) for v in x['at']], preload_N=round(s['preload']), screw_N=round(float(S[i])),
                                 faces_N=round(float((kt[x['rows']] * np.maximum(-op, 0.0)).sum())), press_N=round(float((kt[x['press']] * np.maximum(-g[x['press']], 0.0)).sum())), friction_N=round(float(np.linalg.norm(T[k] - Tb[k]))), bear_N=round(float(np.linalg.norm(Tb[k]))), limit_N=round(float(cap[k])),
                                 slipped=bool(np.linalg.norm(slide[k]) * x['k'] > cap[k] * (1 + 1e-6)), slide_mm=round(float(np.linalg.norm(slide[k])), 4), slide_xyz=[round(float(v), 4) for v in slide[k][0] * x['dirs'][0] + slide[k][1] * x['dirs'][1]], axis=[round(float(v), 4) for v in s['ax']],
                                 face_mm2=round(x['area'], 1), open_share=round(float(x['w'][op > 0.0].sum()), 3), max_open_mm=round(float(max(op.max(), 0.0)), 4)))
            out.append(dict(on=q['thread'], by=q['head'], at=[round(float(v), 2) for v in at], F_N=[round(float(v), 1) for v in F], M_Nm=[round(float(v) / 1000.0, 2) for v in M], screws=rows,
                            tab=dict(F_N=[round(float(v), 1) for v in f_tab.sum(0)], closed=int((g[q['tab']] < 0).sum()), rows=int(len(q['tab'])))))
        for q in self.contacts:
            f = kt[q['rows']] * np.maximum(-g[q['rows']], 0.0); vec = f[:, None] * q['dirs']; on = f > 0; F = vec.sum(0)
            at = (q['x'] * f[:, None]).sum(0) / f.sum() if on.any() else q['x'].mean(0)
            out.append(dict(contact=q['kind'], on=q['joint'][0], by=q['joint'][1], closed=int(on.sum()), rows=int(len(f)), open_mm=round(float(g[q['rows']].min()), 3), F_N=[round(float(v), 1) for v in F],
                            M_Nm=[round(float(v) / 1000.0, 2) for v in np.cross(q['x'] - at, vec).sum(0)], at=[round(float(v), 1) for v in at]))
        return out
