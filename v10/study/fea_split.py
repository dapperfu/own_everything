"""fea_split.py — the stress campaign with one process per load case, side by side (3 Dec 2026: V9 final had to be checked in hours, not a day).
Runs where the cases run, next to a deployed tree in <root>/<base>/ (v10/ tree with out/design.json, out/rear_turn.json, out/hinge_split.json). <root>: FEA_ROOT,
else (12 Dec) the folder that holds the tree this file is in (<root>/<base>/v10/study/fea_split.py), else the folder of this file (a copy put in <root>
itself); the solver's python: FEA_PY (default <root>/venv/bin/python, else this python). (11 Dec) The
dashboard's compute runs (v10/work/compute.py: this computer or the owner's own server) run each case with `case` and then `merge`, with FEA_ROOT set.
  python fea_split.py case <base> <kind> <i>  one case in its own copy of the tree, waits for it (its exit code is the case's)
  python fea_split.py run <base> [kinds]     kinds: front,plain,rear (default all three); each case gets its own copy of the tree (<root>/<base>_<kind>_<i>)
                                             and runs `fea8.py <half>` with FEA_INDEX=i, so no two processes share a file. How many run at once is read from
                                             <root>/<base>_jobs.txt every minute (default 4: 28 GB and 4 threads each, sized for a 16-core machine with 123 GB). Threads per case: FEA_OMP (default 4; 6 suits a 48-core machine).
  python fea_split.py merge <base> <dest>    the per-case results of each kind combined into the files the page reads: fea8_front_m.json, fea8_rear_m.json,
                                             fea8_rear_plain.json (cases in their usual order), their stress maps (the envelope: the largest value at each node),
                                             and the halves' hinge files (front: hinge_split.json, rear: rear_turn.json).
  python fea_split.py hinge <base>           (12 Dec, a named run with moved feet) the front cases' own hinge splits into <root>/<base>: the rear cases start after it
  python fea_split.py summary <base> <dest>  (12 Dec) <dest>/summary.json: per half each case's pass and least margin, and whether the halves agree at the hinge
Each half reads the other half's hinge file from V9's final runs as its estimate (no waiting); the page then checks that the two final runs agree. A named run
with moved feet (compute.py) runs its front cases first and hands their splits to its rear cases (hinge), then its summary says whether the halves agree."""
import os, sys, json, time, glob, shutil, subprocess
import numpy as np

def _root():
    here = os.path.dirname(os.path.abspath(__file__))
    if os.environ.get('FEA_ROOT'): return os.path.expanduser(os.environ['FEA_ROOT'])
    tree = os.path.dirname(os.path.dirname(here))                               # (<root>/<base>/v10/study: the tree <root>/<base>)
    if os.path.basename(here) == 'study' and os.path.isfile(os.path.join(tree, 'v10', 'model', 'fea8.py')): return os.path.dirname(tree)
    return here


ROOT = _root()
PY = os.environ.get('FEA_PY') or (os.path.join(ROOT, 'venv', 'bin', 'python') if os.path.exists(os.path.join(ROOT, 'venv', 'bin', 'python')) else sys.executable)
KINDS = dict(front=dict(half='front', suffix='_m', env={}), plain=dict(half='rear', suffix='_plain', env={'REAR_PLATES': 'plain', 'FEA_H': '7', 'FEA_JREF': '3.0'}),
             rear=dict(half='rear', suffix='_m', env={'FEA_H': '7', 'FEA_JREF': '3.0'}))          # each half on the mesh its cleared runs used (V9's front: 8 / 3.5; the rear: 7 / 3.0)
N_CASES = 22


def _start(base, k, i):
    d = os.path.join(ROOT, '%s_%s_%02d' % (base, k, i))
    if os.path.exists(d): shutil.rmtree(d)
    shutil.copytree(os.path.join(ROOT, base), d, symlinks=True)
    env = dict(os.environ, OMP_NUM_THREADS=os.environ.get('FEA_OMP', '4'), MKL_NUM_THREADS=os.environ.get('FEA_OMP', '4'), FEA_SUFFIX=KINDS[k]['suffix'], FEA_H='8', FEA_JREF='3.5', FEA_INDEX=str(i)); env.update(KINDS[k]['env'])
    log = open(os.path.join(d, 'v10', 'out', 'm_%s%s.log' % (KINDS[k]['half'], KINDS[k]['suffix'])), 'w')
    return subprocess.Popen([PY, '-u', 'fea8.py', KINDS[k]['half']], cwd=os.path.join(d, 'v10', 'model'), env=env, stdout=log, stderr=subprocess.STDOUT)


def queue(base, order):
    """the cases in the given order ("front:1,plain:6,..."); how many run at once counts EVERY fea8.py on the box, so cases an earlier scheduler started count too"""
    jobs = [(k, int(i)) for k, i in (q.split(':') for q in order.split(','))]; procs = {}; jf = os.path.join(ROOT, base + '_jobs.txt')
    while jobs or any(p.poll() is None for p in procs.values()):
        try: limit = int(open(jf).read().strip())
        except Exception: limit = 4
        n = len([l for l in subprocess.run(['pgrep', '-f', 'python -u fea8[.]py'], capture_output=True, text=True).stdout.split() if l.strip()])
        while jobs and n < limit:
            k, i = jobs.pop(0); procs[(k, i)] = _start(base, k, i); n += 1; print(time.strftime('%H:%M'), 'start', (k, i), 'running', n, flush=True)
        for key, p in procs.items():
            if p.poll() is not None and not getattr(p, 'told', False): p.told = True; print(time.strftime('%H:%M'), 'done', key, p.returncode, flush=True)
        time.sleep(60)
    for key, p in procs.items():          # (9 Dec) a case that ended during the last sleep: until then its 'done' line was never written, so okcount.py never counted it
        if not getattr(p, 'told', False): p.told = True; print(time.strftime('%H:%M'), 'done', key, p.returncode, flush=True)
    open(os.path.join(ROOT, base + '_DONE'), 'w').write('queue done')
    print('ALL DONE', flush=True)


def run(base, kinds):
    jobs = []
    for i in range(N_CASES):                       # priority: front and plain plates side by side, then the standard rear
        for k in kinds:
            if k != 'rear': jobs.append((k, i))
    jobs += [('rear', i) for i in range(N_CASES) if 'rear' in kinds]
    running = {}; done = []; jf = os.path.join(ROOT, base + '_jobs.txt')
    while jobs or running:
        try: limit = int(open(jf).read().strip())
        except Exception: limit = 4
        for key, p in list(running.items()):
            if p.poll() is not None: done.append((key, p.returncode)); del running[key]; print(time.strftime('%H:%M'), 'done', key, p.returncode, flush=True)
        while jobs and len(running) < limit:
            k, i = jobs.pop(0); d = os.path.join(ROOT, '%s_%s_%02d' % (base, k, i))
            if os.path.exists(d): shutil.rmtree(d)
            shutil.copytree(os.path.join(ROOT, base), d, symlinks=True)
            env = dict(os.environ, OMP_NUM_THREADS=os.environ.get('FEA_OMP', '4'), MKL_NUM_THREADS=os.environ.get('FEA_OMP', '4'), FEA_SUFFIX=KINDS[k]['suffix'], FEA_H='8', FEA_JREF='3.5', FEA_INDEX=str(i)); env.update(KINDS[k]['env'])
            log = open(os.path.join(d, 'v10', 'out', 'm_%s%s.log' % (KINDS[k]['half'], KINDS[k]['suffix'])), 'w')
            running[(k, i)] = subprocess.Popen([PY, '-u', 'fea8.py', KINDS[k]['half']], cwd=os.path.join(d, 'v10', 'model'), env=env, stdout=log, stderr=subprocess.STDOUT)
            print(time.strftime('%H:%M'), 'start', (k, i), 'running', len(running), flush=True)
        time.sleep(60)
    open(os.path.join(ROOT, base + '_DONE'), 'w').write(json.dumps(done))
    print('ALL DONE', done, flush=True)


def merge(base, dest):
    os.makedirs(dest, exist_ok=True); report = {}
    for k, kd in KINDS.items():
        half, suf = kd['half'], kd['suffix']; res = None; cases = []; maps = {}; secs = 0; missing = []
        for i in range(N_CASES):
            f = os.path.join(ROOT, '%s_%s_%02d' % (base, k, i), 'v10', 'out', 'fea8_%s%s.json' % (half, suf))
            if not os.path.exists(f): missing.append(i); continue
            r = json.load(open(f)); res = res or r; cases += r['cases']; secs = max(secs, r.get('seconds', 0))
            from hashlib import sha256
            map_file=f.replace('fea8_%s' % half,'fea8_maps_%s' % half).replace('.json','.npz')
            if r.get('surfaceMapSha256'):
                with open(map_file,'rb') as stream:
                    if sha256(stream.read()).hexdigest()!=r['surfaceMapSha256']:raise ValueError('Surface file differs from its split report: '+map_file)
            with np.load(map_file,allow_pickle=False) as z:
                if maps and set(maps)!=set(z.files):raise ValueError('Part set changed between splits.')
                for n in z.files:
                    if n not in maps:maps[n]=z[n]
                    elif n.endswith('__s'):maps[n]=np.maximum(maps[n],z[n])
                    elif not np.array_equal(maps[n],z[n]):raise ValueError('Mesh changed between splits: '+n)
        report[k] = dict(cases=len(cases), missing=missing)
        if res is None: continue
        res = dict(res, cases=cases, seconds=secs, split='one process per case (study/fea_split.py)')
        map_file=os.path.join(dest,'fea8_maps_%s%s.npz' % (half,suf))
        np.savez_compressed(map_file+'.new.npz',**maps);os.replace(map_file+'.new.npz',map_file)
        with open(map_file,'rb') as stream:res['surfaceMapSha256']=sha256(stream.read()).hexdigest()
        report_file=os.path.join(dest,'fea8_%s%s.json' % (half,suf))
        with open(report_file+'.new','w') as stream:json.dump(res,stream,indent=1,default=float)
        os.replace(report_file+'.new',report_file)
    # the halves' hinge files: every case's own answer, together
    hs = None
    for f in sorted(glob.glob(os.path.join(ROOT, '%s_front_*' % base, 'v10', 'out', 'hinge_split.json'))):
        d = json.load(open(f))
        if hs is None: hs = dict(d, right_share={}, turn_mrad={}, solved=[])
        if d.get('version') != hs.get('version'): continue
        mine_ = d.get('solved', [])          # (4 Dec: only the cases this process solved; each file also carries the estimate's values for the others)
        hs['right_share'].update({k: v for k, v in d.get('right_share', {}).items() if k in mine_}); hs['turn_mrad'].update({k: v for k, v in d.get('turn_mrad', {}).items() if k in mine_}); hs['solved'] = sorted(set(hs['solved']) | set(mine_))
    if hs: json.dump(hs, open(os.path.join(dest, 'hinge_split.json'), 'w'), indent=1)
    rt = None
    for f in sorted(glob.glob(os.path.join(ROOT, '%s_rear_*' % base, 'v10', 'out', 'rear_turn.json'))):
        d = json.load(open(f))
        if rt is None: rt = dict(d, cases=dict(d.get('cases', {})), solved=[])
        for w in d.get('solved', []): rt['cases'][w] = d['cases'][w]; rt['solved'] = sorted(set(rt['solved']) | {w})
    if rt: json.dump(rt, open(os.path.join(dest, 'rear_turn.json'), 'w'), indent=1)
    print(json.dumps(report))


def hinge(base):
    """(12 Dec) a named run with moved feet (v10/work/compute.py): its front half's cases ran first; the splits of the hinge's load they found (hinge_split.json in
    each case's copy) go into the run's own tree, so the rear half's cases, copied from it after this, take the splits of THESE loads, not the published
    campaign's for the case as it was: the two halves then meet at the hinge (the summary below checks that they agree)"""
    f = os.path.join(ROOT, base, 'v10', 'out', 'hinge_split.json'); d = json.load(open(f)) if os.path.exists(f) else {}; got = []
    for g in sorted(glob.glob(os.path.join(ROOT, '%s_front_*' % base, 'v10', 'out', 'hinge_split.json'))):
        e = json.load(open(g)); mine_ = [k for k in e.get('solved', []) if k in e.get('right_share', {})]
        if not mine_: continue
        d.update(version=e.get('version'), prints=e.get('prints', d.get('prints')), mesh=e.get('mesh', d.get('mesh')))
        for q in ('right_share', 'turn_mrad'): d[q] = dict(d.get(q) or {}, **{k: e.get(q, {}).get(k) for k in mine_ if k in e.get(q, {})})
        got += mine_
    if not got: raise SystemExit('no front case of %s found its hinge split' % base)
    d['solved'] = sorted(set(got)); json.dump(d, open(f + '.new', 'w'), indent=1); os.replace(f + '.new', f)
    print(json.dumps(dict(hinge=d['solved'])))


def summary(base, dest):
    """(12 Dec) a named run's results in a few numbers for the page (compute.py: data/compute/runs/<run>/summary.json): per half, each case's pass and its
    least margin (safety / what it needs) and that part, by the page's own rules (page/build8.py case_rows, case_ok); and whether the two halves meet at the
    hinge (build8.py same_splits: the rear took the front's split, and turns as much as the front asked, within fea8.TURN_TOL). fea8 from the run's own tree"""
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'model'))
    import fea8
    def ok(c): return not (fea8.low_parts(c) or fea8.slides_over(c) or fea8.pressures_over(c) or not c['contact']['converged'])
    def need(c, p):
        k = fea8.strict(p['mat'])
        if c['clamp'] == 'high': return min(((p.get('far', {}).get('fs', 99.0), fea8.HI_REQ * k), (p.get('beside', {}).get('fs', 99.0), fea8.HI_BESIDE * k)), key=lambda q: q[0] / q[1])
        return p['fs'], max(c['req'], k)
    name = lambda c: c['case'] + (', highest clamping' if c['clamp'] == 'high' and 'highest' not in c['case'] else '')
    out = dict(halves={}, agree=None); R = {}
    for k, kd in KINDS.items():
        f = os.path.join(dest, 'fea8_%s%s.json' % (kd['half'], kd['suffix']))
        if not os.path.exists(f): continue
        r = R[k] = json.load(open(f)); rows = []
        for c in r['cases']:
            m = min(((lambda g, n=n: (g[0] / g[1], n))(need(c, p)) for n, p in c['parts'].items()), default=(9.0, ''))
            rows.append([name(c), bool(ok(c)), round(m[0], 3), m[1]])
        w = min(rows, key=lambda q: q[2]) if rows else None
        out['halves'][k] = dict(cases=rows, ok=bool(rows) and all(q[1] for q in rows), margin=w[2] if w else None, part=w[3] if w else '', seconds=r.get('seconds'))
    front, rear = R.get('front'), R.get('rear') or R.get('plain')
    if front and rear:
        h = lambda q: {c['case']: c['contact']['hinge'] for c in q['cases'] if c['clamp'] == 'low'}; want, got = h(front), h(rear); own = lambda n: n.startswith(('LC3', 'LC4'))
        off = ['%s: %.2f of the load on the right rail, the front found %.2f' % (n, got[n]['right_share'], want[n]['right_share']) for n in got if n in want and abs(got[n]['right_share'] - want[n]['right_share']) > 0.02]
        turn = ['%s: the rear turns %.1f mrad, the front asks %.1f' % (n, got[n]['turn_mrad'], want[n]['other_turn_mrad']) for n in got if n in want and not own(n) and want[n].get('other_turn_mrad') is not None and abs(got[n]['turn_mrad'] - want[n]['other_turn_mrad']) > fea8.TURN_TOL]
        both = [n for n in got if n in want and not own(n)]
        out['agree'] = dict(ok=bool(both) and not (off or turn), cases=len(both), why='; '.join((off + turn)[:3]) or ('' if both else 'no case both halves ran'))
    json.dump(out, open(os.path.join(dest, 'summary.json'), 'w'), indent=1, default=float)
    print(json.dumps(dict(summary={k: [v['ok'], v['margin']] for k, v in out['halves'].items()}, agree=out['agree'])))


if __name__ == '__main__':
    if sys.argv[1] == 'case': sys.exit(_start(sys.argv[2], sys.argv[3], int(sys.argv[4])).wait())
    if sys.argv[1] == 'hinge': hinge(sys.argv[2]); sys.exit(0)
    if sys.argv[1] == 'summary': summary(sys.argv[2], sys.argv[3]); sys.exit(0)
    if sys.argv[1] == 'queue': queue(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == 'run': run(sys.argv[2], (sys.argv[3].split(',') if len(sys.argv) > 3 else ['front', 'plain', 'rear']))
    else: merge(sys.argv[2], sys.argv[3])
