"""cables8.py — do the wires have room, in the battery box and round it? For the public kit's (cad8_public.harness) and the board's own (the motor leads, cad8_bay).
Every wire is drawn as its real outside diameter along its route, with its real bends. The rules:
1. HARD: at least 1.0 mm from every part it is not fixed to (the parts at its two ends, the grommet it goes through), so that it goes in without being forced and does not rub.
   Wires may touch each other: they are laid in bundles.
2. MOVING: at least 2.0 mm from what moves past it when the box is opened: the battery (the public packs and their tray) on their way out. Wires that leave with them are exempt
   (4 Dec, public kit: the tray comes out first with its wires and items ('module'), then each pack with its own leads ('pack')).
3. SEAL: at least 2.0 mm from the rubber strip on the belly pan and the foam strip under the deck, the two lines where the box closes: a wire there would be pinched and let water in.
4. BEND: every bend at least 1.0 x the outside diameter of one wire of the bundle (silicone wire with fine strands, fixed in place). Soldered splices are not bent.
5. NODE (4 Dec, electrical review; public kit): a thin wire with nothing at its source end to protect it (a pack's own balance lead) keeps 2.0 mm from every conductor of another electrical node,
   unless one of the two is in its own sleeve. (Wires with a fuse or PTC at their source end may touch: every fault loop through them passes it.)
6. ITEMS (4 Dec, fit review; public kit): an in-line item (fuse holder, splice, PTC) and a wire not joined to it may not run through each other (1 mm3). Wires that run through each other (10 mm3,
   not joined at a common splice or item) are listed as crossings to draw over/under (a note, not a failure: wires are laid in bundles).
(9 Dec) A measured deviation (DEVIATIONS: a wire, the part it is near, the least gap accepted and why) is printed on every run, not failed: it waits for
The owner's sign-off. Writes ../out/cables8.json with the design's fingerprint. Exit code 1 if a rule fails.   python cables8.py"""
import os, sys, json, time
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..'); sys.path.insert(0, os.path.join(ROOT, 'model')); sys.path.insert(0, HERE)
import numpy as np
import cad8, cad8_bay as BAY, collide8 as C
from design_hash import design_hash

HARD, MOVING, SEAL, SEARCH = 1.0, 2.0, 2.0, 6.0
# measured deviations, each with its reason, reported on every run (not failures): (wire, the part it is near) -> (the least gap accepted, why)
DEVIATIONS = {}          # (the public board: none; each one waits for the owner's sign-off)
MOVES = ('battery', 'cradle', 'pack_', 'tray')                           # what comes out of the box past the wires
SEALS = ('seal_pan', 'seal_top')


def mesh(shape):
    for lin in (0.05, 0.03, 0.1, 0.015):
        m = C.manifold_of(C.tess(shape, lin))
        if m is not None and abs(m.volume() - shape.Volume()) < 0.03 * shape.Volume() + 1.0: return m
    raise SystemExit('CABLES: no closed mesh')


def check(kit, wires, others, info):
    """wires: [(id, shape, allow)]; others: [(id, shape, allow)]; info: {id: wire record from WIRES}. Returns (rows, problems)"""
    W = [(i, mesh(s), set(a)) for i, s, a in wires]; O = [(i, mesh(s), set(a)) for i, s, a in others]; rows, bad = [], []
    ob = [(np.array(m.bounding_box()[:3]), np.array(m.bounding_box()[3:])) for _, m, _ in O]
    for wid, wm, wa in W:
        b = wm.bounding_box(); lo, hi = np.array(b[:3]) - SEARCH, np.array(b[3:]) + SEARCH; near = []
        for (oid, om, oa), (l2, h2) in zip(O, ob):
            if np.any(l2 > hi) or np.any(h2 < lo): continue
            if oid in wa or wid in oa: continue
            g = float(wm.min_gap(om, SEARCH))
            if g >= SEARCH - 1e-6: continue
            if g < 1e-3: g = -float((wm ^ om).volume())                    # an overlap: its volume, as a negative number
            kind = 'moving' if oid.startswith(MOVES) else 'seal' if oid.startswith(SEALS) else 'hard'
            if kind == 'moving' and oid.startswith(('pack_', 'tray')) and info.get(wid, {}).get('group') in ('module', 'tail', 'pack'): continue          # (they come out together; 4 Dec: a pack's own leads come out with it, the tray's wires with the tray, and the tray goes first)
            need = dict(hard=HARD, moving=MOVING, seal=SEAL)[kind]
            near.append((g, oid, kind, need))
            dv = DEVIATIONS.get((wid, oid))
            if dv and g < need - 1e-3 and g >= dv[0] - 1e-3:
                print('  DEVIATION: %s is %.2f mm from %s (the rule asks %.1f): %s' % (wid, g, oid, need, dv[1]), flush=True); continue
            if g < need - 1e-3: bad.append('%s: %s is %s (needs %.1f mm, %s)' % (kit, wid, ('%.2f mm from %s' % (g, oid)) if g >= 0 else 'inside %s by %.1f mm3' % (oid, -g), need, kind))
        near.sort(); r = info.get(wid, {})
        cond, bend = r.get('cond_mm'), r.get('bend_r')
        if cond and bend is not None and not r.get('splice') and bend < 1.0 * cond - 1e-6: bad.append('%s: %s bends at %.1f mm, less than its wire\'s %.1f mm' % (kit, wid, bend, cond))          # (9 Dec: a bend recorded as 0, a route drawn without its bends, fails)
        rows.append(dict(id=wid, name=r.get('name', wid), od=r.get('od_mm'), cond=cond, bend=bend, closest=[[round(g, 2), o, k] for g, o, k, _ in near[:3]]))
        print('  %-14s %s' % (wid, ', '.join('%s %.1f' % (o, g) for g, o, _, _ in near[:4]) or 'nothing within %.0f mm' % SEARCH), flush=True)
    return rows, bad


def harness_rules(H, stay):
    """rules 5 and 6 on the public harness H (records from cad8_public.harness()) and the board's own wires (stay): (problems, crossings)"""
    W = {h['id']: h for h in H}; M = {k: mesh(h['shape']) for k, h in W.items()}
    for p in stay: W[p.id] = dict(id=p.id, node={'w_h_p': 'P', 'w_mot': 'ph'}.get(p.id, p.id), unprot=False, sleeved=False, cond_mm=4.0, allow=list(p.allow or ())); M[p.id] = mesh(p.shape)
    bb = {k: (np.array(m.bounding_box()[:3]), np.array(m.bounding_box()[3:])) for k, m in M.items()}; bad, cross = [], []
    ids = sorted(W)
    for i, a in enumerate(ids):
        for b in ids[i + 1:]:
            if np.any(bb[a][0] - 3.0 > bb[b][1]) or np.any(bb[b][0] - 3.0 > bb[a][1]): continue
            ra, rb = W[a], W[b]; joined = b in ra['allow'] or a in rb['allow'] or bool(set(ra['allow']) & set(rb['allow']) & {'spl_n', 'spl_p', 'spl_m1', 'spl_m2', 'bul_pub'})
            g = float(M[a].min_gap(M[b], 3.0)); v = float((M[a] ^ M[b]).volume()) if g < 1e-3 else 0.0
            if (ra.get('unprot') or rb.get('unprot')) and ra.get('node') != rb.get('node') and not joined and not (ra.get('sleeved') or rb.get('sleeved')) and g < 2.0 - 1e-3:
                bad.append('public: %s (%s) is %s %s (%s): a thin unprotected wire needs 2.0 mm from another node' % (a, ra.get('node'), '%.2f mm from' % g if g > 0 else 'touching', b, rb.get('node')))
            if (ra.get('cond_mm') is None or rb.get('cond_mm') is None) and not joined and v > 1.0:
                bad.append('public: %s runs through %s by %.1f mm3 (an in-line item)' % (a, b, v))
            elif ra.get('cond_mm') is not None and rb.get('cond_mm') is not None and not joined and v > 10.0:
                cross.append([a, b, round(v, 1)])
    return bad, cross


def main():
    t0 = time.time(); A = cad8.build(); rear = [p for p in A if p.body == 'rear']; res, bad = {}, []
    info = {'w_' + w['id']: w for w in BAY.WIRES}
    INLINE = ('fuse_disp',)          # (10 Dec) a fuse soldered into a lead, in its heat shrink: part of that wire's bundle (wires may touch), not a hard part
    wires = [(p.id, p.shape, p.allow) for p in rear if str(p.bom) == 'wiring' or p.id in INLINE]
    others = [(p.id, p.shape, p.allow) for p in rear if str(p.bom) != 'wiring' and p.id not in INLINE]
    print('The board\'s own wires (the motor leads): %d' % len(wires), flush=True)
    rows, b = check('board', wires, others, info); res['board'] = rows; bad += b
    try:
        import cad8_public as PUB
    except ImportError:
        PUB = None
    if PUB is not None:
        P = PUB.parts(); H = PUB.harness(); keep = [(p.id, p.shape, p.allow) for p in rear if str(p.bom) != 'wiring' and not PUB.mine(p)]
        keep.append(('bayf',PUB.BAY.front_panel(public=True).shape,[]))
        keep += [(k, s, PUB.ALLOW.get(k, ())) for k, s in P.items()]
        stay = [(p.id, p.shape, p.allow) for p in rear if str(p.bom) == 'wiring' and not PUB.mine(p)]          # (the board's own wires: the motor leads)
        print('public kit: %d wires and connectors of its own, %d of the board\'s' % (len(H), len(stay)), flush=True)
        rows, b = check('public', [(h['id'], h['shape'], h['allow']) for h in H] + stay, keep, dict(info, **{h['id']: h for h in H})); res['public'] = rows; bad += b
        b, cross = harness_rules(H, [p for p in rear if str(p.bom) == 'wiring' and not PUB.mine(p)]); bad += b; res['public_crossings'] = cross          # (4 Dec: rules 5 and 6)
        for a,other,overlap in cross:
            if a in ('c2','c3b') or other in ('c2','c3b'):
                bad.append('%s and %s intersect by %.2f mm3 on the charge route' % (a,other,overlap))
        print('public kit: %d node or item problems; %d wire crossings drawn through each other (to lay over/under)' % (len(b), len(cross)), flush=True)
    out = dict(design=design_hash(), rules=dict(hard=HARD, moving=MOVING, seal=SEAL, bend='1.0 x one wire'), kits=res, problems=bad, ok=not bad)
    json.dump(out, open(os.path.join(ROOT, 'out', 'cables8.json'), 'w'), indent=1)
    for q in bad: print('FAIL: ' + q)
    print('CABLES: %s (%.0f s)' % ('every wire has room' if not bad else '%d problems' % len(bad), time.time() - t0)); return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
