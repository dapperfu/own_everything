"""wiring8.py - V9's wiring from the generic solver (v10/wiring), per kit (model/wiring9.py).
    python wiring8.py solve <kit>       place and route a kit by its design in model/wiring9.py; writes model/wiring/<kit>.json and out/wiring/<kit>/
                                        (cables, carrier, schematic, cut list, steps)
    python wiring8.py check             every solved kit: no failed wire, no two wires overlapping, every bend at or over its minimum, the
                                        layout the CAD reads is the solved one; plus the generic regression (a non-board box and a part swap)
    python wiring8.py fit               the public kit: each battery (4 packs, S1) with each switch choice (Flipsky alu, with heatsink, none):
                                        is there a legal place for everything round the Ubox's real lead exits? (out/wiring/fit.json)
    python wiring8.py s1width           the widest S1 pack that has a place and a way out (out/wiring/s1_width.json)
    python wiring8.py public 4pack none the public kit placed and routed (out/wiring/public_<battery>_<switch>/; 9 Dec: the kit of record, 4pack none,
                                        in out/wiring/public/, the folder its assembly guide reads; model/wiring/public_4pack_none.json is what the CAD builds)
The exact geometry checks of the built wires are study/cables8.py's (it reads the same routes through the CAD)."""
import json
import os
import subprocess
import sys
import time
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..')
sys.path.insert(0, os.path.join(ROOT, 'model')); sys.path.insert(0, ROOT)
KITS = ('public_4pack_none',)          # (the public kit of record, option 1)


def solve(kit):
    import wiring9 as W9
    from wiring.solve import solve as run
    t0 = time.time()
    d = getattr(W9, 'design_' + kit)()
    out = os.path.join(ROOT, 'out', 'wiring', kit)
    res = run(d, out)
    doc = json.load(open(os.path.join(out, 'result.json')))
    os.makedirs(W9.SOLVED, exist_ok=True)
    keep = {k: doc[k] for k in ('version', 'key', 'name', 'ok', 'parts', 'wires', 'audit', 'cut_list', 'placement') if k in doc}
    keep['solved_in_s'] = round(time.time() - t0)
    json.dump(keep, open(W9.path(kit), 'w'), indent=1, sort_keys=True)
    print('%s: %s, written %s' % (kit, 'OK' if res.ok else 'NOT OK', W9.path(kit)))
    return 0 if res.ok else 1


def check():
    import wiring9 as W9
    bad = []
    for kit in KITS:
        d = W9.load(kit)
        if d is None:
            bad.append('%s: not solved (python wiring8.py %s)' % (kit, 'public ' + ' '.join(kit.split('_')[1:]) if kit.startswith('public_') else 'solve ' + kit)); continue
        a = d.get('audit', {})
        if not d.get('ok'):
            bad.append('%s: the solved layout is not clean: %s' % (kit, a))
        for k in ('failed', 'wire_overlaps', 'bend_violations'):
            for q in a.get(k, []):
                bad.append('%s: %s %s' % (kit, k, q))
        n = sum(1 for w in d.get('wires', {}).values() if w.get('status') == 'routed')
        print('%s: %d wires routed, %d failed, %d overlaps, %d bend problems; parts placed: %s' % (
            kit, n, len(a.get('failed', [])), len(a.get('wire_overlaps', [])), len(a.get('bend_violations', [])),
            ', '.join('%s on %s' % (c, p['pose'].get('surface') or 'its wires') for c, p in sorted(d.get('parts', {}).items()) if p['pose'].get('surface') or c.startswith(('w_bul', 'fuse_main')))))
    r = subprocess.run([sys.executable, os.path.join(ROOT, 'wiring', 'examples', 'bench_box', 'test_bench_box.py')], capture_output=True, text=True)
    print(r.stdout.strip().splitlines()[-2] if r.stdout.strip() else r.stderr[-400:])
    if r.returncode:
        bad.append('the generic regression failed: ' + r.stdout[-300:] + r.stderr[-300:])
    for q in bad:
        print('FAIL: ' + q)
    print('WIRING: %s' % ('every solved kit is clean; the generic regression passes' if not bad else '%d problems' % len(bad)))
    return 1 if bad else 0


def fit():
    """the public kit: does each battery and switch choice fit round the Ubox's real lead exits? (placement only; written to out/wiring/fit.json)"""
    import wiring9 as W9
    from wiring import spec as S
    from wiring.scene import Scene
    from wiring.place import place
    parts = W9._cad(); rows = []
    for battery in ('4pack', 's1'):
        for switch in ('alu', 'heatsink', 'none'):
            d = W9.design_public(battery, switch, parts=parts, routes=True)
            des = S.load(d); poses, rep = place(des, Scene(des), log=lambda *a: None)
            row = dict(battery=battery, switch=switch, fits=poses is not None, failed=rep.get('failed', []),
                       poses={c: dict(surface=p.surface, box=[q.round(1).tolist() for q in p.box(*des.comps[c].local_box())]) for c, p in (poses or {}).items()
                              if des.comps[c].fixed is None})
            rows.append(row)
            print('%-6s %-9s %s' % (battery, switch, ('FITS: ' + ', '.join('%s on %s %s' % (c, v['surface'] or 'its wires', v['box'][0]) for c, v in sorted(row['poses'].items())))
                                    if row['fits'] else 'NO: ' + '; '.join(row['failed'])), flush=True)
    os.makedirs(os.path.join(ROOT, 'out', 'wiring'), exist_ok=True)
    json.dump(rows, open(os.path.join(ROOT, 'out', 'wiring', 'fit.json'), 'w'), indent=1)
    return 0




def s1_width():
    """S1 (one 158 mm long pack on the deck, beside the Ubox's phase leads): the widest pack that still has a legal place and a way out through
    the pan's opening, in 1 mm steps (out/wiring/s1_width.json). 12S2P of 21700 cells in two layers is 6 cells across: 132 mm with its wrap"""
    import wiring9 as W9
    from wiring import spec as S
    from wiring.scene import Scene
    from wiring.place import place
    parts = W9._cad(); rows = []
    for w in range(132, 115, -1):
        os.environ['WIRING9_S1_WIDTH'] = str(float(w))
        d = W9.design_public('s1', 'none', parts=parts, routes=False)
        des = S.load(d); poses, rep = place(des, Scene(des), log=lambda *a: None)
        rows.append(dict(width=w, fits=poses is not None, failed=rep.get('failed', []),
                         box=[q.round(1).tolist() for q in poses['s1'].box(*des.comps['s1'].local_box())] if poses else None))
        print('S1 %d mm wide: %s' % (w, ('fits at %s' % rows[-1]['box']) if poses else 'no: ' + '; '.join(rep.get('failed', []))), flush=True)
        if poses:
            break
    os.environ.pop('WIRING9_S1_WIDTH', None)
    os.makedirs(os.path.join(ROOT, 'out', 'wiring'), exist_ok=True)
    json.dump(rows, open(os.path.join(ROOT, 'out', 'wiring', 's1_width.json'), 'w'), indent=1)
    return 0


# (12 Dec, NEXT 5.1) the public kit's parts are cad8_public's, exported as 'pub_<key>' (export8.extra_parts), while the solve names them as
# design_public does: each component the kit's CAD has carries that CAD id (the solver keeps it in result.json), so the kit's guide and schematic
# show the kit's own part, never a drawn box (ctrl, the packs, the bullet pairs) nor the personal kit's part of the same name (its button and XT90-S,
# hidden in the public kit). The receiver and the bulkhead grommet are shared parts: the same id in both kits.
PUBLIC_CAD = dict({'ctrl': 'pub_ctrl', 'button': 'pub_button', 'xt90_hrn': 'pub_xt90_hrn', 'bul_a': 'pub_bul_pa', 'bul_b': 'pub_bul_pb', 'bul_c': 'pub_bul_pc'},
                  **{'pack_%d' % i: 'pub_pack_%d' % i for i in range(1, 5)})


def with_cad(design, ids):
    """the design with each component's CAD id (ids: {component: CAD id})"""
    for cid, comp in design['components'].items():
        if cid in ids:
            comp['cad'] = ids[cid]
    return design


def public(battery, switch):
    """the public kit, placed and routed by the solver round the Ubox's real lead exits (out/wiring/public_<battery>_<switch>/)"""
    import wiring9 as W9
    from wiring.solve import solve as run
    t0 = time.time()
    kit = 'public_%s_%s' % (battery, switch)
    out = os.path.join(ROOT, 'out', 'wiring', 'public' if (battery, switch) == ('4pack', 'none') else kit)          # (the kit of record: where its guide's wiring chapter is read)
    r = run(with_cad(W9.design_public(battery, switch), PUBLIC_CAD), out)
    doc = json.load(open(os.path.join(out, 'result.json')))
    os.makedirs(W9.SOLVED, exist_ok=True)
    keep = {k: doc[k] for k in ('version', 'key', 'name', 'ok', 'parts', 'wires', 'audit', 'cut_list', 'placement') if k in doc}
    keep['solved_in_s'] = round(time.time() - t0)
    json.dump(keep, open(W9.path(kit), 'w'), indent=1, sort_keys=True)
    print('public %s %s: %s, written %s' % (battery, switch, 'OK' if r.ok else 'NOT OK: %s %s' % ((r.place_report or {}).get('failed'), r.audit), W9.path(kit)))
    return 0 if r.ok else 1


if __name__ == '__main__':
    if len(sys.argv) > 2 and sys.argv[1] == 'solve':
        sys.exit(solve(sys.argv[2]))
    if len(sys.argv) > 3 and sys.argv[1] == 'public':
        sys.exit(public(sys.argv[2], sys.argv[3]))
    if len(sys.argv) > 1 and sys.argv[1] == 'fit':
        sys.exit(fit())
    if len(sys.argv) > 1 and sys.argv[1] == 's1width':
        sys.exit(s1_width())
    sys.exit(check())
