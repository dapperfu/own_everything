"""The folding board's joints (v10/page/board_joints.py) against its checked kinematics (v10/model/kin8.py). It asks:
1. Posed by forward kinematics from the joints, does every one of the 16 bodies land where kin8 puts it, with the page's swing of both
   halves about the hinge and its lean onto the feet, at every state of kin8.motions(), of the page's fold sequence (281 frames) and of
   its steering frames (66), within 0.001 mm over the board's box? Do the joints also give the published page's own baked frames?
2. Does every combination of joint values a person can reach on the rows lie on a path the clash check ran (kin8.motions(): collide8.py
   and gaps8.py run every state of it), or only lean the folded board on its feet (the floor joints: the stand check passed), or only
   spin the wheels about their own axles (the gap check holds every other part off each tyre's revolved outline)?
3. Do the named positions and the motions (sampled at every frame and between) lie on those paths, and does the fold-and-open motion give
   each frame's joint values at that frame's time?
4. Are the new files outside the design fingerprint's inputs, and is the fingerprint still the design the saved check round
   (out/checked.json) ran on, so its results hold for this design?
5. Does the floor rule from the board's base data (kin.base: round wheels by their rim, small parts and wiring skipped, only lifted) lift
   the board exactly as the page's own rule does today (review8.js updatePose), on its real part boxes, at all 281 frames?
6. Does joints.js, run in node, give the same matrices, floor lifts, blocked rows and motion values as the Python model at a sample of
   states (within 1e-9 mm), and the page's own baked frames at every fifth frame of the sequence (within 0.001 mm)?
CAD Python (kin8 reads the design's numbers with numpy); node for the page's twin."""
import base64
import gzip
import itertools
import json
import math
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
for p in ('work', 'page', 'study'): sys.path.insert(0, str(ROOT / p))
import joint_model as J
import board_joints as BJ
import design_hash as DH

TOL_MM = 1e-3          # (the joints must give each body within this, over the whole board's box)
ROWS = ('latch', 'wheel_aside', 'hinge_lock', 'fold', 'steer')          # (the rows that move parts against each other; lean and spin move nothing relative)
EPS = 1e-6


def page_data():
    raw = (ROOT / 'FOLDING_BOARD_V9_FINAL.html').read_bytes()
    start = re.search(rb'<script>window\.BOARD\s*=\s*', raw)
    data, _ = json.JSONDecoder().raw_decode(raw[start.end():].decode('utf-8'))
    blob = re.search(rb'<script id="meshdata" type="application/octet-stream">([^<]*)</script>', raw)
    return data, gzip.decompress(base64.b64decode(blob[1]))


def part_boxes(data, packed):
    """each part's box in its body's frame, from the page's own mesh data as the page reads it; small: drawn as a repeat (the page skips it)"""
    import numpy as np
    qs = data['parts']['qs']; out = []
    for p in data['parts']['parts']:
        rec = data['parts']['protos'][p['proto']] if p.get('proto') else p['mesh']
        v = np.frombuffer(packed, dtype='<i2', count=rec['nv'] * 3, offset=rec['off']).reshape(-1, 3) * qs
        out.append(dict(body=p['body'], bom=p.get('bom'), small=bool(p.get('proto')), lo=v.min(0).tolist(), hi=v.max(0).tolist()))
    return out


def page_lift(K, fold, B, parts):
    """the page's floor rule as review8.js updatePose has it today: once folded, lift until the lowest point (a wheel by its rim: its
    centre's height less Y0) is on the floor; small parts and wiring left out"""
    if not fold > 0.01: return 0.0
    lo = math.inf
    for p in parts:
        if p['small'] or p['bom'] == 'wiring': continue
        M = B[p['body']]
        if p['body'] in ('rwheel', 'fwheel'):
            cx = 0.0 if p['body'] == 'rwheel' else K['W']; lo = min(lo, M[1][0] * cx + M[1][1] * K['Y0'] + M[1][3] - K['Y0']); continue
        for i in range(8): lo = min(lo, J.apply(M, [(p['hi'] if i & 1 else p['lo'])[0], (p['hi'] if i & 2 else p['lo'])[1], (p['hi'] if i & 4 else p['lo'])[2]])[1])
    return -lo if lo < 0 else 0.0


def floor(kin8, lean, model, data, parts):
    K = data['kin']; H = [kin8.XH, kin8.Y0, 0.0]; baked = frames(K['seq'], K['bodies']); worst = 0.0; lifted = 0
    seq = [(s, t) for _, sts, tilts in BJ.steps(kin8) for s, t in zip(sts, tilts or [0.0] * len(sts))]
    for i, (s, t) in enumerate(seq):
        Wp = J.mul(J.rotation(H, [0, 0, 1], K['fold'][i] / 2), J.rotation([0, kin8.Y0, 0], [0, 0, 1], K['LEAN']['tilt'] * K['tilt'][i]))
        old = page_lift(K, K['fold'][i], {b: J.mul(Wp, M) for b, M in baked[i].items()}, parts)
        given = BJ.values(kin8, s, t, lean); new = J.floor_lift(model, given, J.pose(model, given), parts)
        worst = max(worst, abs(new - old)); lifted += old > 0
    assert worst <= TOL_MM, ('the floor rule from kin.base lifts differently from the page\'s', worst)
    return '5. the floor rule from kin.base lifts the board as the page\'s own rule does at all %d frames (%d of them lifted, at most %.1e mm apart), on %d part boxes' % (
        len(seq), lifted, worst, len(parts))


def twin(kin8, lean, model, parts, box, data):
    """joints.js against the Python model, through v10/study/joints_twin.mjs (node, data on stdin)"""
    node = shutil.which('node') or shutil.which('node', path='/opt/homebrew/bin:/usr/local/bin')
    assert node, 'node is needed to run joints.js (the page\'s twin of the joint model)'
    head = (ROOT / 'page' / 'joints.js').read_text().split('(function', 1)[0]
    assert 'joints_twin.mjs' in head and 'require(' not in head, 'the header of joints.js names the harness that loads it in node (joints_twin.mjs, an import)'
    seq = [BJ.values(kin8, s, t, lean) for _, sts, tilts in BJ.steps(kin8) for s, t in zip(sts, tilts or [0.0] * len(sts))]
    states = seq[::5] + [dict(steer=a) for a in (-65.0, -12.5, 30.0, 65.0)] + [p['joints'] for p in model['positions']] + [
        dict(latch=6.0), dict(latch=11.5, wheel_aside=40.0), dict(latch=2.0, wheel_aside=86.0), dict(rear_wheel=73.0, steer=20.0)]
    times = [[m['id'], m['keys'][-1]['t'] * k / 37] for m in model['motions'] for k in range(38)]
    kin = {k: model[k] for k in ('joints', 'positions', 'motions', 'springs', 'base')}
    run = subprocess.run([node, str(ROOT / 'study' / 'joints_twin.mjs')], input=json.dumps(dict(kin=kin, states=states, parts=parts, times=times)),
                         capture_output=True, text=True, timeout=120)
    assert run.returncode == 0, run.stderr[-2000:]
    out = json.loads(run.stdout); worst = 0.0; rows = [j['id'] for j in J.leaders(model) if j['type'] != 'fixed']
    for v, js, lift, hints in zip(states, out['poses'], out['lifts'], out['blocked']):
        B = J.pose(model, v)
        for k, M in B.items():
            assert k in js, k
            JM = [[js[k][c * 4 + r] for c in range(4)] for r in range(4)]
            worst = max(worst, max(max(abs(a - b) for a, b in zip(J.apply(M, c), J.apply(JM, c))) for c in box))
        assert abs(lift - J.floor_lift(model, v, B, parts)) <= 1e-9, (v, lift)
        assert hints == {r: J.blocked(model, r, v) for r in rows}, (v, hints)
    for (mid, t), got in zip(times, out['at']):
        want = J.at(model, mid, t); assert set(got) == set(want) and all(abs(got[k] - want[k]) <= 1e-9 for k in want), (mid, t, got, want)
    assert len(out['poses']) == len(states) and worst <= 1e-9 and out['f32'], (worst, out['f32'])
    K = data['kin']; baked = frames(K['seq'], K['bodies']); H = [kin8.XH, kin8.Y0, 0.0]; direct = 0.0
    for n, js in enumerate(out['poses'][:len(seq[::5])]):          # (the sequence's every fifth frame, against the page's own baked frame)
        i = 5 * n
        Wp = J.mul(J.rotation(H, [0, 0, 1], K['fold'][i] / 2), J.rotation([0, kin8.Y0, 0], [0, 0, 1], K['LEAN']['tilt'] * K['tilt'][i]))
        for b in K['bodies']:
            JM = [[js[b][c * 4 + r] for c in range(4)] for r in range(4)]; ref = J.mul(Wp, baked[i][b])
            direct = max(direct, max(max(abs(a - q) for a, q in zip(J.apply(JM, c), J.apply(ref, c))) for c in box))
    assert direct <= TOL_MM, ('joints.js against the page\'s baked frames', direct)
    return ('6. joints.js in node: %d states, %d links each: the same matrices (at most %.1e mm apart over the box), floor lifts, blocked rows and %d motion samples '
            'as the Python model, and within %.1e mm of the page\'s own baked frames at %d sequence frames; the page gets Float32Array matrices') % (
        len(states), len(out['poses'][0]), worst, len(times), direct, len(seq[::5]))


def corners(data):
    """the 8 corners of a box holding every part of the board as built (each part's centre of mass +- its largest size)"""
    lo = [min(p['cg'][i] - max(p['sz']) / 2 for p in data['parts']['parts'] if p.get('cg') and p.get('sz')) for i in range(3)]
    hi = [max(p['cg'][i] + max(p['sz']) / 2 for p in data['parts']['parts'] if p.get('cg') and p.get('sz')) for i in range(3)]
    return [[a[0], a[1], a[2]] for a in itertools.product(*zip(lo, hi))], lo, hi


def frames(b64, bodies):
    """the page's baked frames: per frame, per body, the 3 x 4 matrix by columns -> {body: 4x4 row-major}"""
    f = struct.unpack('<%df' % (len(base64.b64decode(b64)) // 4), base64.b64decode(b64)); n = len(bodies) * 12
    out = []
    for i in range(len(f) // n):
        out.append({b: [[f[i * n + k * 12 + c * 3 + r] for c in range(4)] for r in range(3)] + [[0, 0, 0, 1]] for k, b in enumerate(bodies)})
    return out


def parity(kin8, lean, model, data, box):
    H = [kin8.XH, kin8.Y0, 0.0]; K = data['kin']
    def world(fold, tilt):          # (the page's swing about the hinge by half the fold, then its lean about the rear axle)
        return J.mul(J.rotation(H, [0, 0, 1], fold / 2), J.rotation([0, kin8.Y0, 0], [0, 0, 1], K['LEAN']['tilt'] * tilt))
    def err(A, B): return max(max(abs(a - b) for a, b in zip(J.apply(A, c), J.apply(B, c))) for c in box)
    seq = [(s, t) for _, sts, tilts in BJ.steps(kin8) for s, t in zip(sts, tilts or [0.0] * len(sts))]
    names = [(k, len(sts)) for k, sts, _ in BJ.steps(kin8)]
    assert names == [(s['key'], s['n']) for s in K['steps']] and len(seq) == len(K['fold']) == 281, 'the fold sequence is the page\'s, step by step'
    steer = [dict(steer=float(a)) for a in [K['steerFrom'] + K['steerStep'] * i for i in range(66)]]
    baked, baked_steer = frames(K['seq'], K['bodies']), frames(K['steer'], K['bodies'])
    assert len(baked) == 281 and len(baked_steer) == 66
    worst = dict(kin8=0.0, page=0.0); where = {}
    def compare(state, tilt, page_frame, fold, page_tilt):
        B = J.pose(model, BJ.values(kin8, state, tilt, lean)); P = kin8.poses(state)
        Wk = world(state.get('fold', 0.0), round(tilt, 4)); Wp = world(fold, page_tilt)
        for b in K['bodies']:
            e1 = err(B[b], J.mul(Wk, P[b].tolist())); e2 = err(B[b], J.mul(Wp, page_frame[b])) if page_frame else 0.0
            if e1 > worst['kin8']: worst['kin8'] = e1; where['kin8'] = (b, state)
            if e2 > worst['page']: worst['page'] = e2; where['page'] = (b, state)
    for i, (s, t) in enumerate(seq): compare(s, t, baked[i], K['fold'][i], K['tilt'][i])
    for i, s in enumerate(steer): compare(s, 0.0, baked_steer[i], 0.0, 0.0)
    n = 0
    for _, _, sts in kin8.motions():
        for s in sts: compare(s, 0.0, None, 0.0, 0.0); n += 1
    assert worst['kin8'] <= TOL_MM, ('joints vs kin8', worst['kin8'], where['kin8'])
    assert worst['page'] <= TOL_MM, ('joints vs the page\'s baked frames', worst['page'], where['page'])
    return '1. %d sequence, %d steering and %d checked-motion states: every body within %.1e mm of kin8 (with the page\'s swing and lean) and %.1e mm of the page\'s baked frames, over a %.0f mm box' % (
        len(seq), len(steer), n, worst['kin8'], worst['page'], max(math.dist(box[0], c) for c in box))


# ---------------------------------------------------------------- 2-3: what a person can reach, against the checked paths
class Paths:
    """kin8.motions() as polylines in the rows' set values: a latch kin8 leaves out is let go (0) and rests on the slope, as on the page"""
    def __init__(self, kin8, model):
        self.rest = next(j for j in model['joints'] if j['id'] == 'latch')['rests']['table']
        self.paths = [(key, [self.vec(BJ.values(kin8, s)) for s in sts]) for key, _, sts in kin8.motions()]
    @staticmethod
    def vec(v): return tuple(float(v.get(k, 0.0)) for k in ROWS)
    def eff(self, latch, wheel): return max(latch, J.table_at(self.rest, wheel))
    def on_segment(self, p, a, b):
        F = lambda L: self.eff(L, p[1])
        vary = [c for c in range(1, 5) if abs(b[c] - a[c]) > EPS]
        if vary:
            c0 = vary[0]; t = (p[c0] - a[c0]) / (b[c0] - a[c0])
            if t < -EPS or t > 1 + EPS: return False
            if any(abs(a[c] + t * (b[c] - a[c]) - p[c]) > EPS * 10 for c in range(1, 5)): return False
            return abs(F(p[0]) - F(a[0] + t * (b[0] - a[0]))) <= EPS * 10
        if any(abs(a[c] - p[c]) > EPS * 10 for c in range(1, 5)): return False
        return F(min(a[0], b[0])) - EPS * 10 <= F(p[0]) <= F(max(a[0], b[0])) + EPS * 10
    def which(self, values):
        """the checked motion this pose lies on, or None"""
        p = self.vec(values)
        for key, pts in self.paths:
            for a, b in zip(pts, pts[1:] or pts):
                if self.on_segment(p, a, b): return key
        return None


def covered(paths, values, folded, stand_ok):
    """the checked motion this pose lies on, or why it is covered, or None"""
    if abs(values.get('lean', 0.0)) > EPS:          # (the lean turns the whole folded board on the floor: nothing moves against anything)
        rest = {k: v for k, v in values.items() if k not in ('lean', 'rear_wheel')}
        same = all(abs(rest.get(k, 0.0) - folded.get(k, 0.0)) <= 1e-3 for k in ROWS)
        return 'the stand check (folded, on its feet)' if same and stand_ok and paths.which(rest) else None
    return paths.which(values)


def reach(model, paths, folded, stand_ok):
    """every abstract state the rows can reach from riding (a row at one of its stop values, or free anywhere in its range while its
    needs hold): at most one row free at a time, and every pose of it on a checked path"""
    by = {j['id']: j for j in model['joints']}
    rows = [j['id'] for j in J.leaders(model) if j['type'] != 'continuous' and j['type'] != 'fixed']
    span = {r: by[r].get('reach', by[r].get('limits')) for r in rows}
    stops = {r: {by[r].get('home', 0.0), *span[r]} for r in rows}
    for j in model['joints']:
        for n in j.get('needs') or []:
            stops[n['joint']].update(n['at'] if isinstance(n['at'], list) else [n['at']])
    FREE = None
    start = tuple(by[r].get('home', 0.0) for r in rows); seen = {start}; todo = [start]
    while todo:
        s = todo.pop(); given = {r: (float('nan') if v is FREE else v) for r, v in zip(rows, s)}
        for i, r in enumerate(rows):
            if J.blocked(model, r, given) is not None: continue
            for target in sorted(stops[r]) + [FREE]:
                t = s[:i] + (target,) + s[i + 1:]
                if t not in seen: seen.add(t); todo.append(t)
    problems, segments, points = [], 0, 0
    for s in sorted(seen, key=lambda x: [(-1 if v is None else v) for v in x]):
        free = [r for r, v in zip(rows, s) if v is FREE]
        fixed = {r: v for r, v in zip(rows, s) if v is not FREE}
        if len(free) > 1:
            problems.append('%s move together (a region the clash check never ran) at %s' % (' and '.join(free), fixed)); continue
        samples = [dict(fixed)]
        if free:
            r = free[0]; lo, hi = span[r]; c = ROWS.index(r) if r in ROWS else None
            extra = {pt[c] for _, pts in paths.paths for pt in pts if c is not None and lo <= pt[c] <= hi}
            samples = [dict(fixed, **{r: v}) for v in sorted({lo + (hi - lo) * k / 400 for k in range(401)} | stops[r] | extra) if lo <= v <= hi]
            segments += 1
        else: points += 1
        for v in samples:
            if not covered(paths, v, folded, stand_ok):
                problems.append('%s is on no checked path' % {k: round(x, 4) for k, x in v.items() if abs(x) > EPS}); break
    return problems, len(seen), segments, points


def spins_only_wheels(model, kin8):
    """the wheel spin turns only the two wheels, each about its own axle"""
    for given in ({}, dict(wheel_aside=86.0, hinge_lock=float(kin8.LOCK['twist']), fold=180.0), dict(steer=40.0)):
        a, b = J.pose(model, given), J.pose(model, dict(given, rear_wheel=137.0))
        moved = sorted(k for k in a if any(abs(a[k][i][j] - b[k][i][j]) > 1e-9 for i in range(3) for j in range(4)))
        assert moved == ['fwheel', 'rwheel'], moved
        for k, x in (('rwheel', 0.0), ('fwheel', kin8.W)):
            for z in (-60.0, 60.0):
                assert math.dist(J.apply(a[k], [x, kin8.Y0, z]), J.apply(b[k], [x, kin8.Y0, z])) < 1e-9, (k, 'turns about its own axle')


def main():
    kin8, lean = BJ.kinematics(); model = BJ.build(kin8, lean); J.validate_model(model)
    data, packed = page_data(); box, lo, hi = corners(data); parts = part_boxes(data, packed)
    lines = [parity(kin8, lean, model, data, box)]
    paths = Paths(kin8, model)
    folded = next(p for p in model['positions'] if p['id'] == 'folded')['joints']
    stand = json.load(open(ROOT / 'out' / 'folded_stand8.json')); stand_ok = bool(stand.get('ok'))
    problems, states, segments, points = reach(model, paths, folded, stand_ok)
    assert not problems, 'a person could reach poses the clash check never ran:\n  ' + '\n  '.join(problems[:12])
    spins_only_wheels(model, kin8)
    lines.append('2. the rows reach %d combinations (%d one-row sweeps, %d fixed poses): each on a checked motion of kin8 or the folded board leaning on its feet '
                 '(stand check passed); the wheel spin turns only the wheels about their own axles' % (states, segments, points))
    for p in model['positions']:
        assert covered(paths, p['joints'], folded, stand_ok), ('position', p['id'])
    seq = [BJ.values(kin8, s, t, lean) for _, sts, tilts in BJ.steps(kin8) for s, t in zip(sts, tilts or [0.0] * len(sts))]
    motion = next(m for m in model['motions'] if m['id'] == 'fold_and_open')
    for i, want in enumerate(seq):
        got = J.at(model, motion, round(i * 0.05, 2)); rows = set(got) | set(want)
        assert all(abs(got.get(k, 0.0) - want.get(k, 0.0)) <= 1e-9 for k in rows), (i, got, want)
    for m in model['motions']:
        end = m['keys'][-1]['t']; ts = [end * k / 2000 for k in range(2001)]
        for t in ts:
            v = J.at(model, m, t)
            assert covered(paths, v, folded, stand_ok), (m['id'], round(t, 4), v)
    lines.append('3. the %d named positions, and the %d motions sampled every %.3f s or less, lie on checked paths; fold and open gives each of the 281 frames\' values at its time (%d keys kept)' % (
        len(model['positions']), len(model['motions']), max(m['keys'][-1]['t'] for m in model['motions']) / 2000, len(motion['keys'])))
    inputs = {os.path.basename(f) for f in [str(x) for x in (ROOT / 'model').glob('*.py')] if os.path.basename(f) not in DH.NOT} | {n + '.py' for n in DH.STUDY}
    new = {'board_joints.py', 'joint_model.py', 'joints.js', 'check_board_joints.py', 'check_joint_model.py'}
    assert not inputs & new and not (ROOT / 'model' / 'board_joints.py').exists(), inputs & new
    now, ran = DH.design_hash(), json.loads((ROOT / 'out' / 'checked.json').read_text())['design']
    assert now == ran, 'the design fingerprint is %s, but the saved check round (out/checked.json) ran on %s' % (now, ran)
    lines.append('4. the new files are not among the design fingerprint\'s inputs, and it is %s, the design the saved check round ran on' % now)
    lines.append(floor(kin8, lean, model, data, parts))
    lines.append(twin(kin8, lean, model, parts, box, data))
    print('board joints:\n  ' + '\n  '.join(lines))


if __name__ == '__main__':
    main()
