"""hatch8.py — can the belly pan (the battery hatch) really be taken off and put back, and the public kit's packs taken out, by hand and without tools?
Until 1 Dec 2026 no check ever moved the pan: it was drawn with a 9 mm slide that its own side walls and the parts round them block.
1. The thumb screws come out first. Then the pan, with its rubber strip on it, goes straight down. Every step is checked against all the parts of the rear
   half that stay. Overlaps of more than 0.5 mm3 count.
4. (4 Dec) The public kit (cad8_public), the board upside down and the pan off: (a) every plug that is pulled (the packs' XT60s and balance plugs, the XT90-S, the charge plug) has a free way to
   the pan's side: no part that stays, no pack and not the tray lies under it; (b) the tray, with every part and wire on it ('module'), lifts D_PUB straight out, clear of all that stays (its wires
   as centre lines); (c) then each pack lifts D_PUB straight out, clear of all that stays, and nothing that stays is under its own two leads (unplugged, loose at their
   plug end: centre lines, like the tray's wires; a lead may rest on a part and slide off it, it must not be hooked behind one).
   (9 Dec, option 1: no switch, so the XT90-S is the spark guard) (a2) the XT90-S comes apart FIRST, with everything else in. (10 Dec) It is a flying pair in the lane beside the
   Ubox: reached from the pan's side, lifted out of the box on its leads until XT_OUT mm of it are outside, every lead long enough for that, GRIP mm free round it there, and
   PACK_GAP from every pack lead and balance plug; (b) carries the XT90-S's battery half with the tray (on W9/W10).
Writes ../out/hatch8.json with the design's fingerprint (what the page reads). Exits 1 if anything is in the way.   python study/hatch8.py"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..'); sys.path.insert(0, os.path.join(ROOT, 'model')); sys.path.insert(0, HERE)
import numpy as np, cadquery as cq
import cad8, cad8_base as B
from design_hash import design_hash

SOFT = ('foam', 'seal_', 'xt90', 'xt30', 'w_')                        # soft parts, and the plugs on their leads (10 Dec: and the personal kit's XT30)
FIRST = ('thumb_', 'thumbw_')                                         # what is unscrewed before (and stays with the pan)
D_PUB = 70.0                                                          # the public kit's lifts: the deck is at y 150, the box's edge (the pan) at y 89: each ends clear of it
GRIP = 8.0                                                            # (9 Dec) room a thumb or a finger needs beside a plug half to pull it apart by hand
XT_OUT = 13.0                                                         # (10 Dec) how much of the XT90-S pair is lifted out of the box: enough to grip each half
END = 6.0                                                             # (10 Dec) mm of a lead that go into a solder cup or a splice, at each end
PACK_GAP = 2.0                                                        # (10 Dec) the XT90-S and its leads keep this far from every pack lead and balance plug on their way out
MARGIN = 10.0                                                         # each tail's length over the straight distance at the end of the lift (its solder ends, a gentle curve)


class _Part:
    def __init__(self, i, shape): self.id, self.shape = i, shape


def drop_to(pts, m, D):
    """for points of the module (n x 3), how far each can go straight down (-y) before it meets the mesh m: the least drop within D, or inf"""
    tri = m.triangles; lo, hi = tri[:, :, [0, 2]].min(1), tri[:, :, [0, 2]].max(1); out = np.full(len(pts), np.inf)
    for i, p in enumerate(pts):
        k = np.where((lo[:, 0] <= p[0]) & (hi[:, 0] >= p[0]) & (lo[:, 1] <= p[2]) & (hi[:, 1] >= p[2]))[0]
        if not len(k): continue
        a, b, c = tri[k, 0], tri[k, 1], tri[k, 2]; e0, e1, e2 = (b - a)[:, [0, 2]], (c - a)[:, [0, 2]], p[[0, 2]] - a[:, [0, 2]]
        den = e0[:, 0] * e1[:, 1] - e1[:, 0] * e0[:, 1]; ok = np.abs(den) > 1e-12; den = np.where(ok, den, 1.0)
        u = (e2[:, 0] * e1[:, 1] - e1[:, 0] * e2[:, 1]) / den; v = (e0[:, 0] * e2[:, 1] - e2[:, 0] * e0[:, 1]) / den; j = ok & (u >= -1e-9) & (v >= -1e-9) & (u + v <= 1.0 + 1e-9)
        if not j.any(): continue
        d = p[1] - (a[j, 1] + u[j] * (b - a)[j, 1] + v[j] * (c - a)[j, 1]); d = d[(d >= -1e-6) & (d <= D)]          # (a point inside a part meets its underside: it counts too)
        if len(d): out[i] = max(0.0, float(d.min()))
    return out


def public(P, first):
    """the public kit's leg (see 4. above): {step: result}"""
    import cad8_public as PUB, trimesh
    from collide8 import tess
    Q = PUB.parts(); H = PUB.harness(); out = {}
    tray_board = [p for p in P.values() if p.id in PUB.TO_TRAY]                 # (the XT90-S's battery half: on the tray's wires in the public kit)
    stay = [p for p in P.values() if p.body == 'rear' and not PUB.mine(p) and p.id not in ('pan', 'seal_pan') and p not in first and p.id not in PUB.TO_TRAY]
    stay.append(_Part('bayf',PUB.BAY.front_panel(public=True).shape))
    fixed = stay + [_Part(k, s) for k, s in Q.items() if k not in PUB.MODULE and k not in PUB.PACKSET and k not in PUB.TO_TRAY and not k.startswith('pub_tpad')] + [_Part(h['id'], h['shape']) for h in H if h['group'] == 'fixed']
    mod_s = [_Part(k, Q[k]) for k in sorted(PUB.MODULE)] + [_Part(h['id'], h['shape']) for h in H if h['group'] == 'module' and h['cond_mm'] is None]
    mod_s += [_Part(k, Q[k]) for k in sorted(PUB.TO_TRAY)]          # (9 Dec) the XT90-S's battery half goes with the tray (10 Dec: the public pair, apart by then, on W9/W10)
    packs_s = [_Part(k, Q[k]) for k in sorted(PUB.PACKSET)]
    # (a) the plugs: a column from each plug's underside down to the pan's plane must be free of what stays, the packs and the tray
    reach = []
    for k in PUB.PLUGS:
        b = (Q[k] if k in Q else P[k].shape).BoundingBox(); xr = min(b.xmax, B.BAY_X1 - B.PANEL_BACK - 3.0 - B.HATCH['fl_f']) if k in PUB.TO_TRAY else b.xmax          # (the XT90-S is reached past the front panel's flange)
        col = B.box(b.xmin + 0.3, xr - 0.3, B.YKB + B.PAN_T, b.ymin - 0.05, b.zmin + 0.3, b.zmax - 0.3)
        hit = []
        for f in fixed + packs_s + [_Part('tray', Q['tray'])]:
            c = f.shape.BoundingBox()
            if c.xmin > b.xmax or c.xmax < b.xmin or c.zmin > b.zmax or c.zmax < b.zmin or c.ymin > b.ymin: continue
            v = col.intersect(f.shape).Volume()
            if v > 0.5: hit.append((round(v), k, f.id))
        reach.append([k, sorted(hit, reverse=True)[:3]])
    bad = [r for r in reach if r[1]]
    out['plugs'] = dict(path=[], stops=(0.0, [h for r in bad for h in r[1]][:6]) if bad else None, plugs=reach,
                        name='public kit: every plug that is pulled has a free way to the pan\'s side (%s)' % ', '.join(PUB.PLUGS))
    # (a2, 10 Dec) the XT90-S first. It is a flying pair, stowed on edge in the lane beside the Ubox (cad8_public.XTP). With the pan off and everything else in:
    #     reached: a column from the pair's face to the pan's plane, free; lifted: straight out of the box until XT_OUT mm of it are outside, free of everything still in but
    #     its own four leads; its leads: each one (its route plus its slack, less 2 x END of solder ends) at least the straight distance from its fixed end to its cup then,
    #     plus MARGIN; gripped: nothing within GRIP of the part of it that is outside the box (two hands round it pull it apart, and plug it again before it is laid back);
    #     and its way out keeps clear of every pack lead and balance plug (PACK_GAP). (Until 10 Dec the pair was fixed under the front panel's flange: no grip, no reach)
    pair = [_Part(k, Q[k]) for k in ('xt90_bat', 'xt90_hrn')]
    leads = [h for h in H if h.get('xt90')]
    own_ = {'xt90_bat', 'xt90_hrn'} | {h['id'] for h in leads}
    allin = [f for f in fixed if f.id not in own_] + packs_s + [_Part('tray', Q['tray'])] + [_Part(k, Q[k]) for k in sorted(PUB.MODULE) if k != 'tray'] + [_Part(h['id'], h['shape']) for h in H if h['id'] not in own_]
    edge = B.YKB + B.PAN_T; lo_y = min(q.shape.BoundingBox().ymin for q in pair); lift = lo_y - edge + XT_OUT
    hit = []
    for q in pair:
        b = q.shape.BoundingBox(); col = B.box(b.xmin + 0.3, b.xmax - 0.3, edge, b.ymin - 0.05, b.zmin + 0.3, b.zmax - 0.3)
        for f in allin:
            c = f.shape.BoundingBox()
            if c.xmin > b.xmax or c.xmax < b.xmin or c.zmin > b.zmax or c.zmax < b.zmin or c.ymin > b.ymin: continue
            if col.intersect(f.shape).Volume() > 0.5: hit.append((0, q.id + ' (no reach)', f.id))
    st = way(pair, allin, [(0.0, -lift)])
    if st: hit += [(st[0], a_ + ' (lifted %.1f mm)' % st[0], b_) for _, a_, b_ in st[1]]
    reach = []
    for h in leads:
        F_, C_ = np.array(h['xt90']['fixed'], float), np.array(h['xt90']['cup'], float) - np.array([0.0, lift, 0.0])
        have = (h.get('cut_mm') or h['route_mm'] + h.get('slack_mm', 0.0)) - 2 * END; need = float(np.linalg.norm(F_ - C_)) + MARGIN          # (its cut length: what the builder cuts)
        reach.append([h['id'], round(have, 1), round(need, 1)])
        if have < need - 1e-6: hit.append((0, h['id'] + ' (lead %.0f mm, needs %.0f)' % (have, need), 'its length'))
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    def gap_(a, b_):
        d_ = BRepExtrema_DistShapeShape(a.wrapped, b_.wrapped); d_.Perform(); return float(d_.Value())
    bb = [q.shape.BoundingBox() for q in pair]; X0, X1 = min(b.xmin for b in bb), max(b.xmax for b in bb); Z0, Z1 = min(b.zmin for b in bb), max(b.zmax for b in bb)
    Y1 = max(b.ymax for b in bb) - lift
    out_ = B.box(X0, X1, lo_y - lift, edge, Z0, Z1)                                    # the part of the pair outside the box, lifted
    grip = []
    for f in allin + [_Part(p.id, p.shape) for p in P.values() if p.body == 'rear' and p.id not in ('pan', 'seal_pan') and not PUB.mine(p) and p not in first]:
        c = f.shape.BoundingBox()
        if c.xmin > X1 + GRIP or c.xmax < X0 - GRIP or c.zmin > Z1 + GRIP or c.zmax < Z0 - GRIP or c.ymin > edge - 0.01 or c.ymax < lo_y - lift - GRIP: continue
        below = f.shape.intersect(B.box(X0 - GRIP - 5.0, X1 + GRIP + 5.0, lo_y - lift - GRIP - 5.0, edge, Z0 - GRIP - 5.0, Z1 + GRIP + 5.0))          # (the hands are outside the box: only
        if below.Volume() < 1e-6: continue                                                                                                              #  what stands below its edge is in their way)
        g_ = gap_(out_, below); grip.append((round(g_, 2), f.id))
        if g_ < GRIP: hit.append((round(g_, 2), 'xt90 (outside: no grip)', f.id))
    sweep = B.box(X0, X1, lo_y - lift, Y1 + lift, Z0, Z1)
    pk = [_Part(k, Q[k]) for k in sorted(Q) if k.startswith('bal_k')] + [_Part(h['id'], h['shape']) for h in H if h['group'] == 'pack']
    near_pk = sorted((round(gap_(sweep, p.shape), 2), p.id) for p in pk)[:3]
    for h in leads:
        F_, C_ = np.array(h['xt90']['fixed'], float), np.array(h['xt90']['cup'], float) - np.array([0.0, lift, 0.0])
        seg = cq.Edge.makeLine(cq.Vector(*F_), cq.Vector(*C_))
        near_pk += [(round(gap_(seg, p.shape) - h['od_mm'] / 2.0, 2), h['id'] + '/' + p.id) for p in pk]
    near_pk = sorted(near_pk)[:4]
    for g_, w_ in near_pk:
        if g_ < PACK_GAP: hit.append((g_, 'xt90 on its way out', w_))
    out['xt90_first'] = dict(path=[(0.0, -lift)], stops=(0.0, hit[:6]) if hit else None, lift_mm=round(lift, 1), leads=reach, grip=sorted(grip)[:4], packs=near_pk,
                             name='public kit: the XT90-S apart FIRST, with the pan off and all else in: lifted %.1f mm out of the box on its leads (%s), gripped outside (%.0f mm all round), '
                                  'clear of the pack leads and balance plugs (%s)' % (lift, ', '.join('%s %.0f/%.0f mm' % tuple(r) for r in reach), GRIP, ', '.join('%s %.1f mm' % (w, g) for g, w in near_pk[:2])))
    # (b) the tray with its parts and items, then its wires as centre lines
    out['tray'] = dict(path=[(0.0, -D_PUB)], stops=way(mod_s, fixed, [(0.0, -D_PUB)]), name='public kit: the tray with its parts, %.0f mm out (the board upside down, the pan off, the plugs pulled)' % D_PUB)
    lo = np.array([290.0, 150.0 - 61.0 - D_PUB, -100.0]); hi = np.array([500.0, 152.0, 100.0]); M = []
    for f in fixed:
        b = f.shape.BoundingBox()
        if b.xmax < lo[0] or b.xmin > hi[0] or b.ymax < lo[1] or b.ymin > hi[1] or b.zmax < lo[2] or b.zmin > hi[2]: continue
        tr = [trimesh.Trimesh(np.asarray(v), np.asarray(t), process=False) for v, t in tess(f.shape, 0.1) if len(t)]
        if tr: M.append((f.id, trimesh.util.concatenate(tr)))
    hits = []
    for h in H:
        if h['group'] != 'module' or h['cond_mm'] is None: continue
        q = np.array(h['pts'], float); pts = [q[0]]
        for a, b in zip(q[:-1], q[1:]):
            n = max(1, int(np.ceil(np.linalg.norm(b - a)))); pts += [a + (b - a) * t for t in np.linspace(0.0, 1.0, n + 1)[1:]]
        pts = np.array(pts); best = (np.inf, '')
        for fid, m in M:
            d = drop_to(pts, m, D_PUB); k = int(np.argmin(d))
            if d[k] < best[0]: best = (float(d[k]), fid, [round(float(c), 1) for c in pts[k]])
        if best[0] < np.inf: hits.append([h['id'], round(best[0], 1), best[1], best[2]])
    out['tray_wires'] = dict(path=[(0.0, -D_PUB)], stops=(min(q[1] for q in hits), [(0, q[0], q[2]) for q in hits][:6]) if hits else None, hits=hits,
                             name='public kit: the tray\'s wires (centre lines), %.0f mm out' % D_PUB)
    # (c) each pack, the tray gone: the pack itself as a solid; its own two leads (unplugged, so loose at their plug end) as centre lines, like the tray's wires: what stays on the board
    #     must not be under them (a lead may rest on a part and slide off it, but must not be hooked behind one)
    for k in sorted(PUB.PACKSET):
        st = way([_Part(k, Q[k])], fixed, [(0.0, -D_PUB)]); lh = []
        for h in H:
            if h['group'] != 'pack' or h['node'] != k.replace('_', ''): continue
            q = np.array(h['pts'], float); pts = [q[0]]
            for a, b in zip(q[:-1], q[1:]):
                n = max(1, int(np.ceil(np.linalg.norm(b - a)))); pts += [a + (b - a) * t for t in np.linspace(0.0, 1.0, n + 1)[1:]]
            pts = np.array(pts)
            for fid, m in M:
                d = drop_to(pts, m, D_PUB); j = int(np.argmin(d))
                if d[j] < np.inf: lh.append((round(float(d[j]), 1), h['id'], fid))
        if lh and st is None: st = (min(q[0] for q in lh), [(0, q[1], q[2]) for q in sorted(lh)][:6])
        elif lh: st = (st[0], list(st[1]) + [(0, q[1], q[2]) for q in sorted(lh)][:3])
        out[k] = dict(path=[(0.0, -D_PUB)], stops=st, leads=sorted(lh)[:6],
                      name='public kit: %s, %.0f mm out (the tray out), and its two leads (centre lines)' % (k.replace('_', ' '), D_PUB))
    return out












def steps(a, b):
    """from point a to point b (x, y): every 1 mm for the first 12 mm, then every 4"""
    L = ((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5; s = [min(v, L) for v in [0.5] + list(range(1, 13)) + list(range(16, int(L) + 4, 4))]
    return [(a[0] + (b[0] - a[0]) * v / L, a[1] + (b[1] - a[1]) * v / L) for v in sorted(set(s) | {L}) if v <= L + 1e-9]


def way(moving, fixed, path):
    """how far the parts get along the path before they overlap something: (mm moved, what is in the way) or None; a point of the path is (x, y)"""
    at = (0.0, 0.0); done = 0.0
    for pt in path:
        for q in steps(at, pt):
            hit = []
            for m in moving:
                s = m.shape.translate(cq.Vector(q[0], q[1], 0.0)); b = s.BoundingBox()
                for f in fixed:
                    c = f.shape.BoundingBox()
                    if c.xmin > b.xmax or c.xmax < b.xmin or c.ymin > b.ymax or c.ymax < b.ymin or c.zmin > b.zmax or c.zmax < b.zmin: continue
                    v = s.intersect(f.shape).Volume()
                    if v > 0.5: hit.append((round(v), m.id, f.id))
            if hit: return done, sorted(hit, reverse=True)[:6]
            done = done + (((q[0] - at[0]) ** 2 + (q[1] - at[1]) ** 2) ** 0.5); at = q
    return None


def main():
    P = {p.id: p for p in cad8.build()}; soft = lambda p: not p.id.startswith('seal_t') and (p.id.startswith(SOFT) or str(p.bom) in ('cord', 'wiring') or getattr(p, 'flex', False))          # (the sealing tape and the foam strip stay: they count)
    first = [p for p in P.values() if p.id.startswith(FIRST)]; slide = B.HOOK.get('slide', 0.0) if isinstance(getattr(B, 'HOOK', None), dict) else 0.0
    path = [(slide, 0.0), (slide, -60.0)] if slide else [(0.0, -60.0)]
    fixed = [p for p in P.values() if p.body == 'rear' and p.id not in ('pan', 'battery') and not soft(p) and p not in first]; out = {}
    out['pan'] = dict(path=path, stops=way([P['pan']], fixed, path), name='the belly pan, %s' % ('%.0f mm forward, then down' % slide if slide else 'straight down'))
    try:
        import cad8_public
    except ImportError:
        cad8_public = None
    if cad8_public is not None: out.update({'public_' + k: v for k, v in public(P, first).items()})          # (4 Dec, fit review C1)
    for k, r in out.items():
        r['ok'] = r['stops'] is None
        print('%s: %s' % (r['name'], 'free' if r['ok'] else 'STUCK after %.1f mm: %s' % (r['stops'][0], '; '.join('%s in %s (%s mm³)' % (m, f, v) for v, m, f in r['stops'][1]))))
        for t in r.get('plugs', []): print('   %-8s %s' % (t[0], 'free' if not t[1] else t[1]))
    res = dict(design=design_hash(), checks=out, ok=all(r['ok'] for r in out.values()))
    json.dump(res, open(os.path.join(ROOT, 'out', 'hatch8.json'), 'w'), indent=1); print('HATCH: %s' % ('the pan comes off; the public kit: every plug reached, the tray, then each pack, %.0f mm out' % D_PUB if res['ok'] else 'DOES NOT WORK')); return 0 if res['ok'] else 1


if __name__ == '__main__': sys.exit(main())
