"""plain_plates.py — the two rear plates without feet or frame, as an option instead of the standard pair (the frame with M6 places, cad8_rear.KIND 'mount').
Writes ../cad/plain/: left_plate_PLAIN and right_plate_PLAIN, a DXF and a PDF drawing each, and ../out/plain_plates.json (what order_pack8.py and the page read).
Checks, saved with the design's fingerprint: the plain pair lies inside the standard pair's metal, with no other hole, so the standard pair's clash and gap checks cover it; the hand checks,
every hole and PCBWay's limits again with the plain pair; and the fingerprints of the rear half's parts, for its own stress run (out/fea8_rear_plain.json).
Run after drawings8.py (it needs the standard pair in out/design.json's shape):   python study/plain_plates.py"""
import os, sys, json, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..'); sys.path.insert(0, os.path.join(ROOT, 'model')); sys.path.insert(0, HERE)
DIR = os.path.join(ROOT, 'cad', 'plain'); PAIR = {'drv': 'left_plate', 'rplt': 'right_plate'}


def outlines():
    """the two plates of this process's kind (REAR_PLATES), as outlines without holes, and their holes"""
    import cad8, cad8_base as B
    cad8.build(); from shapely import wkt
    return {i: dict(outline=wkt.dumps(B.PLATES[[q.id for q in B.PLATES].index(i)].flat(), rounding_precision=5),
                    holes=sorted([round(u, 3), round(v, 3), d, k] for u, v, d, k in next(q for q in B.PLATES if q.id == i).holes)) for i in PAIR}



def _own_checks():
    """(5 Dec) when the plain plates are not a part of the standard ones (more metal or another hole, beyond 10 um): run the clash and gap checks with them.
    The standard results (out/collision8.json, gaps8.json) are put back afterwards; the plain ones are kept as out/collision8_plain.json and gaps8_plain.json."""
    import shutil
    here = os.path.dirname(os.path.abspath(__file__)); out = os.path.join(here, '..', 'out'); keep = {}
    for n in ('collision8.json', 'gaps8.json'):
        q = os.path.join(out, n); keep[n] = open(q, 'rb').read() if os.path.exists(q) else None
    try:
        for d, scr, n in ((os.path.join(here, '..', 'model'), 'collide8.py', 'collision8.json'), (here, 'gaps8.py', 'gaps8.json')):
            r = subprocess.run([sys.executable, scr], cwd=d, env=dict(os.environ, REAR_PLATES='plain'), capture_output=True, text=True)
            q = os.path.join(out, n)
            if os.path.exists(q): shutil.copy(q, q.replace('.json', '_plain.json'))
            if r.returncode: raise SystemExit('the plain plates are not a part of the standard ones, and their own %s fails:\n%s' % (scr, r.stdout[-800:]))
    finally:
        for n, b in keep.items():
            if b is not None: open(os.path.join(out, n), 'wb').write(b)
    print('the plain plates are not a part of the standard ones; their own clash and gap checks pass (out/collision8_plain.json, gaps8_plain.json)')

def confirm(f, fails):
    """(5 Dec) the places PCBWay is asked to confirm, sorted out of a plate's failures exactly as study/dfm8.py does for the standard plates (the plain ones have the same file names):
    not failures, but never silent. The left plate's two M6 threads 9 and 10 mm from its edges are the same on both pairs: the bulkhead (1.5 mm in front of the plate) and the deck
    (1.5 mm above it) leave no room to grow the plate there"""
    import dfm8
    keep, conf = [], []
    for w in fails:
        c = next((c for c in dfm8.CONFIRM if c[0] == f and ('[%s]' % c[1]) in w and c[2] in w), None)
        (conf if c else keep).append(w if not c else '%s  -- confirm: %s; if not: %s' % (w, c[3], c[4]))
    return keep, conf


def main():
    if '--outlines' in sys.argv: print('OUTLINES ' + json.dumps(outlines())); return
    run = lambda kind: json.loads(next(l for l in subprocess.run([sys.executable, __file__, '--outlines'], env=dict(os.environ, REAR_PLATES=kind), capture_output=True, text=True, check=True).stdout.splitlines()
                                       if l.startswith('OUTLINES '))[9:])
    if os.environ.get('REAR_PLATES') != 'plain':                                         # the drawing code reads cad8_rear.KIND when it is imported: start again as the plain kind
        std = run('mount'); pl = run('plain'); from shapely import wkt
        own = False
        for i, f in PAIR.items():          # (5 Dec) within 10 um: the outlines' arcs are re-approximated (up to 5 um, 0.013 mm² in all), and a hole's height read off its own plate's edge differs by 0.05 um
            extra = wkt.loads(pl[i]['outline']).difference(wkt.loads(std[i]['outline']).buffer(0.01)).area
            new = [h for h in pl[i]['holes'] if not any(abs(h[0] - s[0]) < 2e-3 and abs(h[1] - s[1]) < 2e-3 and h[2:] == s[2:] for s in std[i]['holes'])]          # (rounded to 1 um above)
            print('%s: %.3f mm² of plain metal outside the standard plate, %d holes that the standard plate does not have' % (f, extra, len(new)))
            if extra > 0.01 or new: own = True
        if own: _own_checks()
        sys.stdout.flush(); r = subprocess.run([sys.executable, __file__], env=dict(os.environ, REAR_PLATES='plain')); sys.exit(r.returncode)
    from pathlib import Path
    from tempfile import TemporaryDirectory
    import cadquery as cq
    import cad8, cad8_base as B, cad8_rear as RE, export8 as X, drawings8 as D
    assert RE.KIND == 'plain'
    parts = {p.id: p for p in cad8.build()}
    target = Path(DIR)
    target.mkdir(parents=True, exist_ok=True)
    out = {}
    with TemporaryDirectory(dir=target.parent) as temp:
        stage = Path(temp)
        for i, f in PAIR.items():
            p, q, name = parts[i], next(x for x in B.PLATES if x.id == i), f + '_PLAIN'
            frame = X.view_frame(q)
            step, profile = stage/(name+'.step'), stage/(name+'.dxf')
            cq.exporters.export(X.laid_flat(p.shape, frame), str(step))
            section, _ = X.flat_section(p.shape, frame)
            cq.exporters.export(section, str(profile))
            _, rows, feats = D.flat_sheet(q, p, 1)
            notes = [*D.NOTES.get(f, []), 'Plain rear plate option. Use one matching left and right pair per board.']
            D.component_drawing(name, p, 1, q.t, rows, notes, stage, step, profile)
            out[name] = dict(instead_of=f, qty=1, mat=p.mat, t=q.t, name=p.name, kg=round(p.shape.Volume() * 2.7e-6, 3), features=dict(feats))
            print('%s: %.0f g, %s' % (name, 1e3 * out[name]['kg'], dict(feats)))
        for file in stage.iterdir():
            file.replace(target/file.name)
    # (4 Dec 09:45: the three full-height long cross plates, xa_1-3, are the standard set's now, with both pairs: no plain-only cross plate any more)
    import check8_holes as CH, dfm8, hand8, fea8
    from design_hash import design_hash
    hand = [r for r in hand8.OUT if not r['name'].startswith('One foot')]; holes = CH.run(list(parts.values()), B.HOLES) + CH.nut_engagement(list(parts.values())) + CH.pem_engagement(list(parts.values()), B.HOLES) + CH.tee_checks()
    dfm = {f: dfm8.check_flat(next(x for x in B.PLATES if x.id == i)) for i, f in PAIR.items()}
    res = dict(design=design_hash(), plates=out, hand=dict(n=len(hand), bad=[r['name'] for r in hand if not r['ok']]), holes=dict(n=len(holes), bad=[r['fid'] for r in holes if not r['ok']]),
               dfm={f: dict(zip(('fails', 'confirm'), confirm(f, a)), notes=len(n)) for f, (a, n) in dfm.items()}, prints={'rear': fea8.prints({n: sh for n, sh, _ in fea8.bodies('rear')})})
    res['ok'] = not (res['hand']['bad'] or res['holes']['bad'] or any(d['fails'] for d in res['dfm'].values()))
    json.dump(res, open(os.path.join(ROOT, 'out', 'plain_plates.json'), 'w'), indent=1, default=float)
    for f, d in res['dfm'].items():
        for w in d['fails']: print('FAIL %s: %s' % (f, w))
        for w in d['confirm']: print('confirm %s: %s' % (f, w[:300]))
    print('PLAIN PLATES: %s; %d hand checks (%d bad), %d holes (%d bad), PCBWay problems %d, places PCBWay is asked to confirm %d (study/dfm8.CONFIRM); files in %s' % ('pass' if res['ok'] else 'FAIL',
          res['hand']['n'], len(res['hand']['bad']), res['holes']['n'], len(res['holes']['bad']), sum(len(d['fails']) for d in res['dfm'].values()), sum(len(d['confirm']) for d in res['dfm'].values()), os.path.abspath(DIR)))
    sys.exit(0 if res['ok'] else 1)


if __name__ == '__main__': main()
