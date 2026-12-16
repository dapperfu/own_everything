"""gaps8.py — how close the V8 parts come to each other while they move (collide8.py only says whether they overlap).
1. Every pair of parts that move against each other, in every pose of every motion: the smallest gap. Less than MIN_GAP fails unless the pair is meant to touch ('allow') or has a
   written reason in CLOSE.
2. The tyres as they really get: grown to R 103 over 53 mm across the knobs (a round profile). Everything but their own wheel must stay TYRE_GAP away, parked and moving; tyre to tyre too.
Writes ../out/gaps8.json. Uses every core on Linux, one on a Mac. The worker processes start clean and read the parts from a file: copies of this process (fork) can freeze for ever, as its
geometry library already has threads (one did, 1 Dec). A worker that gives no answer for 15 minutes stops the check with an error."""
import os, sys, json, math, time, pickle, tempfile, multiprocessing as mp
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'model'))
import manifold3d as mf
import cad8, collide8 as C, kin8
from cad8_base import DES, W, Y0

OUT = os.path.join(HERE, '..', 'out'); SEARCH, MIN_GAP, TYRE_GAP, TYRE_MIN = 1.5, 0.5, 2.0, 1.5          # (TYRE_MIN: no written reason lets anything closer to a grown tyre than this)
# pairs that are meant to run closer than MIN_GAP: (part starts with, other part starts with): why it is fine
CLOSE = {('fnut_M8', 'GROWN_f'): 'the smooth flanges of the legs\' two upper nuts, beside the tyre\'s wall: 3 mm from a 50 mm wide tyre, 1.7 mm from this grown one',
         ('piv_c_', 'strut_'): 'shims that guide the strut sideways (they set its play)',
         ('rail_r', 'rail_f'): 'folded: the rails\' lower edges rest on each other: that is the fold\'s stop (0.4 mm apart as drawn)', ('washer_M6', 'leaf_'): 'the lock strut\'s washer runs flat along the leaf; touching does no harm',
         ('lt_sp_', 'cbar'): 'the latch\'s springs lie just behind the lock bar: a light touch does no harm'}


def tyre_outline(shape, cx):
    """the drawn tyre's outline (|z|, r) with its tread blocks: its convex hull, so square shoulders count (until 1 Dec a round torus stood in for it: the blocks' corners stuck out of that
    by up to 2.5 mm, and the crown was only 1.0 mm from the drawn tyre)"""
    from shapely.geometry import MultiPoint
    v = np.vstack([q for q, _ in C.tess(shape, 0.1)]); p = np.column_stack([np.abs(v[:, 2]), np.hypot(v[:, 0] - cx, v[:, 1] - Y0)]); p = p[p[:, 1] > 70.0]
    h = MultiPoint([tuple(q) for q in np.vstack([p, p * [-1.0, 1.0]])]).convex_hull; return np.array(h.exterior.coords)[:-1]


def grown_tyre(cx, prof, grow=3.0, wide=1.5, n=360):
    """that outline, grow mm bigger in radius and wide mm wider on each side, turned round the axle (n: the chords of so many steps are 0.004 mm inside the circle)"""
    q = prof.copy(); q[:, 1] += grow; q[:, 0] *= (np.abs(prof[:, 0]).max() + wide) / np.abs(prof[:, 0]).max(); m = len(q); t = []; ang = np.linspace(0, 2 * math.pi, n, endpoint=False)
    v = np.stack([cx + q[None, :, 1] * np.cos(ang)[:, None], Y0 + q[None, :, 1] * np.sin(ang)[:, None], np.broadcast_to(q[None, :, 0], (n, m))], -1).reshape(-1, 3)
    for i in range(n):
        for j in range(m):
            a, b, c, d = i * m + j, ((i + 1) % n) * m + j, ((i + 1) % n) * m + (j + 1) % m, i * m + (j + 1) % m; t += [(a, b, c), (a, c, d)]
    M = mf.Manifold(mf.Mesh(vert_properties=v.astype(np.float32), tri_verts=np.array(t, np.uint32)))
    if M.volume() < 0: M = mf.Manifold(mf.Mesh(vert_properties=v.astype(np.float32), tri_verts=np.array(t, np.uint32)[:, ::-1].copy()))
    assert M.volume() > 1e5, M.volume(); return M


def setup():
    import cad8_mid as MID, cad8_front as FR, cad8_latch as LATCH
    parts = cad8.build(); kin8.set_lock(MID.LOCK_A, MID.LK['rel'], MID.LOCK_TWIST); kin8.set_latch(LATCH.LT['travel'], LATCH.LT['moves']); P = []
    for p in parts:
        for lin in (0.06, 0.03, 0.1, 0.015, 0.2):
            m = C.manifold_of(C.tess(p.shape, lin))
            if m is not None and abs(m.volume() - p.shape.Volume()) < 0.03 * p.shape.Volume() + 1.0: break
            m = None
        assert m is not None, p.id
        P.append(dict(id=p.id, body=p.body, bom=p.bom, allow=set(p.allow or []), m=m))
    pf = tyre_outline(next(p for p in parts if p.id == 'rtyre').shape, 0.0)
    for nm, bd, cx in (('GROWN_f', 'fwheel', W), ('GROWN_r', 'rwheel', 0.0)): P.append(dict(id=nm, body=bd, bom='grown', allow=set(), m=grown_tyre(cx, pf)))
    return P


def save(file):
    """the parts as plain arrays, and how they move (kin8's settings): what each worker process reads"""
    out = []; how = {k: x for k, x in vars(kin8).items() if k.isupper() and isinstance(x, dict)}
    for p in P:
        q = p['m'].to_mesh(); out.append(dict({k: p[k] for k in ('id', 'body', 'bom', 'allow')}, v=np.array(q.vert_properties)[:, :3], t=np.array(q.tri_verts), vol=p['m'].volume()))
    with open(file, 'wb') as fh: pickle.dump((out, how), fh)


def start(file):
    global P
    P = []
    with open(file, 'rb') as fh: rows, how = pickle.load(fh)
    for k, x in how.items(): getattr(kin8, k).update(x)
    for q in rows:
        m = mf.Manifold(mf.Mesh(vert_properties=q['v'].astype(np.float32), tri_verts=q['t'].astype(np.uint32)))
        assert abs(m.volume() - q['vol']) < 1e-3 * q['vol'] + 0.01, '%s changed on its way to the worker' % q['id']
        P.append(dict(id=q['id'], body=q['body'], bom=q['bom'], allow=q['allow'], m=m))


def answers(jobs, n):
    if n <= 1: yield from map(one, jobs); return
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, 'parts.pkl'); save(f)
        with mp.get_context('spawn').Pool(n, start, (f,)) as pool:
            it = pool.imap_unordered(one, jobs, chunksize=1)
            for _ in jobs:
                try: yield it.next(timeout=900)
                except mp.TimeoutError: raise SystemExit('GAPS: a worker has not answered for 15 minutes: FAILED')


def one(job):
    """one pose: {(a, b): gap} for pairs closer than the search length"""
    key, st, parked = job; T = kin8.poses(st); tm = []
    for p in P:
        M = T[p['body']]; m = p['m'] if np.allclose(M, np.eye(4)) else p['m'].transform(M[:3, :].astype(np.float64)); b = m.bounding_box(); tm.append((m, np.array(b[:3]), np.array(b[3:])))
    lo, hi = np.array([x[1] for x in tm]), np.array([x[2] for x in tm]); out = {}
    for i in range(len(P)):
        a = P[i]; s = 4.0 if a['bom'] == 'grown' else SEARCH
        near = np.where(np.all(lo <= hi[i] + 4.0, axis=1) & np.all(hi >= lo[i] - 4.0, axis=1))[0]
        for j in near:
            b = P[j]
            if j <= i: continue
            g = a['bom'] == 'grown' or b['bom'] == 'grown'
            if g:
                if 'wheel' in (a['bom'], b['bom']) and a['body'] == b['body'] or a['body'] == b['body']: continue          # its own wheel
                w = b if a['bom'] == 'grown' else a
                if w['bom'] == 'wheel' and w['id'] in ('ftyre', 'rtyre', 'frim', 'rrim', 'fbearings', 'rbearings'): continue     # (the other wheel: its grown tyre is there too)
            else:
                if parked or a['body'] == b['body'] or np.allclose(T[a['body']], T[b['body']]): continue
                if b['id'] in a['allow'] or a['id'] in b['allow'] or (a['bom'] == 'wiring' and b['bom'] == 'wiring'): continue
            s = 4.0 if g else SEARCH
            if np.any(lo[i] > hi[j] + s) or np.any(lo[j] > hi[i] + s): continue
            d = float(tm[i][0].min_gap(tm[j][0], s))
            if d < s - 1e-6: out[(a['id'], b['id'])] = d
    return key, st, out


def main():
    global P
    t0 = time.time(); P = setup(); print('%d parts [%.0fs]' % (len(P), time.time() - t0), flush=True)
    # which pairs move against each other at all: they must differ in pose somewhere in the motion (checked pose by pose above)
    jobs = [('riding', {}, True)] + [(k, st, False) for k, _, sts in kin8.motions() for st in sts]
    n = int(os.environ.get('GAP_CORES', os.cpu_count() if sys.platform.startswith('linux') else 1)); best = {}
    done = 0
    for k, (key, st, out) in enumerate(answers(jobs, n)):
        done += 1
        for pair, d in out.items():
            if d < best.get(pair, (9e9,))[0]: best[pair] = (d, key, {a: round(float(v), 2) for a, v in st.items() if v})
        if k % 40 == 0: print('   %d of %d poses [%.0fs]' % (k + 1, len(jobs), time.time() - t0), flush=True)
    if done != len(jobs): raise SystemExit('GAPS: %d of %d poses checked: FAILED' % (done, len(jobs)))
    rows = sorted((d, a, b, key, st) for (a, b), (d, key, st) in best.items()); fails = 0
    why = lambda a, b: next((r for (x, y), r in CLOSE.items() if (a.startswith(x) and b.startswith(y)) or (b.startswith(x) and a.startswith(y))), None)
    print('tyres (their real outline with the tread\'s corners, 3 mm bigger in radius and 1.5 mm wider on each side; need %.1f mm):' % TYRE_GAP); res = []
    for d, a, b, key, st in rows:
        g = 'GROWN' in a + b; r = why(a, b); bad = d < (TYRE_GAP if g else MIN_GAP) and (not r or g and d < TYRE_MIN); res.append(dict(a=a, b=b, gap=round(d, 3), motion=key, at=st, why=r, fail=bad)); fails += bad
        if g and d < 4.0: print('   %s%-14s %-20s %5.2f mm  %s %s%s' % ('FAIL ' if bad else '', a, b, d, key, st, '  (%s)' % r if r else ''))
    print('parts that move against each other (need %.1f mm):' % MIN_GAP)
    for x in res:
        if 'GROWN' not in x['a'] + x['b'] and x['gap'] < 1.0: print('   %s%-18s %-20s %5.2f mm  %s %s%s' % ('FAIL ' if x['fail'] else '', x['a'], x['b'], x['gap'], x['motion'], x['at'], '  (%s)' % x['why'] if x['why'] else ''))
    json.dump(res, open(os.path.join(OUT, 'gaps8.json'), 'w'), indent=1); print('GAPS: %d pairs closer than %.1f mm somewhere, %d fail [%.0fs]' % (len(res), SEARCH, fails, time.time() - t0)); return 1 if fails else 0


if __name__ == '__main__': sys.exit(main())
