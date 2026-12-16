"""check_compute.py (11 Dec) — compute targets and runs (v10/work/compute.py) with the mock server, in a throwaway data folder: never a real server, never AWS.
A fake aws, ssh, rsync and security come first on PATH and record any call (the check fails if one is made). It checks: a fresh install knows only this
computer; what a server may hold (a key file's path, never a key; a token kept out of compute.json and out of every answer); the owner's own aws command
line built for that one instance (never run here); a run on the mock server starts it once and stops it after (also when two runs share it), its job
carries the target and progress, its ledger the time and cost; the spending cap (refused before, stopped during); a dashboard restart stops what a dead
one left running; this computer's runner (a trivial case command), and this computer refused a run when a case needs more memory than it has
(12 Dec); servers changed only from this computer; no server of the owner in the code. (12 Dec, the Analysis lane) a NAMED run with its loads moved
in Analysis: the feet checked against the case and written for fea8.py (FEA_FEET), its task titled with its name, its line saying when it should end;
its front cases first and their hinge split handed to its rear cases (fea_split.py hinge), its summary (fea_split.py summary), and the finished run listed
for its scenario with its map (GET /runs, /map).
  python3 v10/study/check_compute.py            (exit 0 when every check passes)"""
import os, re, sys, json, time, tempfile, subprocess, glob, traceback

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(os.path.dirname(HERE))
T = tempfile.mkdtemp(prefix='compute-check-'); FAKE = os.path.join(T, 'bin'); CALLED = os.path.join(T, 'called.log'); os.makedirs(FAKE)
for tool in ('aws', 'ssh', 'rsync', 'security'):
    with open(os.path.join(FAKE, tool), 'w') as f: f.write('#!/bin/sh\necho "%s $*" >> %s\nexit 99\n' % (tool, CALLED))
    os.chmod(os.path.join(FAKE, tool), 0o755)
os.environ.update(PATH=FAKE + os.pathsep + os.environ.get('PATH', ''), BOARD_WORK_DATA=os.path.join(T, 'data'), BOARD_WORK_EVENTS=os.path.join(T, 'events.jsonl'),
                  BOARD_JOB_DIRECTORY=os.path.join(T, 'data', 'jobs'), BOARD_COMPUTE_MOCK='1')
os.makedirs(os.path.join(T, 'data'))
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.join(REPO, 'v10', 'work'))
import compute as C, common as W

FAILED = []
def check(name):
    def run(fn):
        try: fn(); print('PASS ' + name)
        except Exception as e: FAILED.append(name); print('FAIL %s: %s' % (name, e)); traceback.print_exc(limit=2)
        return fn
    return run
def wait(cond, what, s=30):
    t0 = time.time()
    while time.time() - t0 < s:
        if cond(): return
        time.sleep(0.05)
    raise AssertionError('timed out: ' + what)
def mock(name, **kw): return next(t for t in C.save_target(dict(dict(name=name, kind='mock', usd_h=3.6, mock_case_s=0.05, slots=2), **kw))['targets'] if t['name'] == name)
def run_done(r): wait(lambda: r['run'] not in C.RUNS, 'the run ends'); return W.job_load(r['job']), C.ledger()[r['run']]


@check('a fresh install knows only this computer: its cores and memory, no server')
def _():
    s = C.state(); m = s['machine']
    assert s['targets'] == [] and m['name'] == 'This computer' and m['cores'] >= 1 and (m['memory_gb'] or 0) >= 1, s
    assert C.target('local')['kind'] == 'local'


@check('a server holds a key file\'s path, never a key; bad instance ids and empty commands are refused')
def _():
    for bad, why in [(dict(name='x', kind='ssh', host='h', key='-----BEGIN OPENSSH PRIVATE KEY-----'), 'key'), (dict(name='x', kind='ssh'), 'host'),
                     (dict(name='x', kind='cloud', provider='aws', instance='i-xyz', region='us-east-1'), 'instance'), (dict(name='x', kind='cloud', provider='command', start='up'), 'start and stop'),
                     (dict(kind='ssh', host='h'), 'name'), (dict(name='x', kind='ftp'), 'kind'), (dict(name='x', kind='ssh', host='h', usd_h=-1), 'usd_h')]:
        try: C.clean(bad); raise AssertionError('accepted: %s' % bad)
        except ValueError as e: assert why in str(e), (why, str(e))
    t = C.clean(dict(name='Box', kind='ssh', host='build.example.invalid', user='runner', key='~/.ssh/id_ed25519', port='2222', usd_h='0.25', cap_usd='40'))
    assert t['key'] == '~/.ssh/id_ed25519' and t['port'] == 2222 and t['cap_usd'] == 40.0 and t['workdir'] and t['python'] == 'python3', t


@check('the owner\'s own aws command line for that one instance, and the ssh line (built, never run here)')
def _():
    t = C.clean(dict(name='Cloud', kind='cloud', provider='aws', instance='i-0123456789abcdef0', region='eu-west-1', profile='mine', user='ubuntu', key='~/.ssh/k.pem'))
    a = C.aws_argv(t, 'start'); assert a[:3] == ['aws', 'ec2', 'start-instances'] and 'i-0123456789abcdef0' in a and a[a.index('--region') + 1] == 'eu-west-1' and a[a.index('--profile') + 1] == 'mine', a
    assert C.aws_argv(t, 'stop')[2] == 'stop-instances' and '--query' in C.aws_argv(t, 'state')
    s = C.ssh_base(t, '203.0.113.7')
    assert s[0] == 'ssh' and 'BatchMode=yes' in s and any(x.startswith('UserKnownHostsFile=' + os.path.join(T, 'data')) for x in s) and s[-1] == 'ubuntu@203.0.113.7', s
    assert os.path.expanduser('~/.ssh/k.pem') in s


@check('a token is kept in the data folder (mock mode: never the keychain), never in compute.json nor in an answer')
def _():
    tok = 'tok-' + os.urandom(6).hex()
    C.save_target(dict(name='Remote', kind='ssh', host='build.example.invalid', token=tok))
    conf = open(os.path.join(T, 'data', 'compute.json')).read(); sec = os.path.join(T, 'data', 'compute_secrets.json')
    assert tok not in conf and tok not in json.dumps(C.state()) and tok in open(sec).read(), 'token placement'
    assert oct(os.stat(sec).st_mode & 0o777) == '0o600' and oct(os.stat(os.path.join(T, 'data', 'compute.json')).st_mode & 0o777) == '0o600'
    t = next(x for x in C.state()['targets'] if x['name'] == 'Remote'); assert t['token'] is True
    r = C.test(t['id']); assert not r['ok'] and 'not contacted' in r['message'], r
    try: C.start_run(dict(study='board', case='LC1', runs=['front'], target=t['id'])); raise AssertionError('a real server ran in mock mode')
    except ValueError as e: assert 'mock mode' in str(e), e
    C.remove_target(t['id']); assert tok not in open(sec).read()


@check('servers are added and changed from this computer only (a paired phone is refused)')
def _():
    class H:
        def __init__(s, lan): s.lan = lan; s.out = None
        def _lan(s): return s.lan
        def _send(s, code, obj): s.out = (code, obj)
    h = H(True); C.http(h, 'POST', '/target', dict(name='Phone box', kind='mock')); assert h.out[0] == 403, h.out
    h = H(False); C.http(h, 'POST', '/target', dict(name='Mac box', kind='mock')); assert h.out[0] == 200, h.out
    h = H(True); C.http(h, 'GET', ''); assert h.out[0] == 200 and any(t['name'] == 'Mac box' for t in h.out[1]['targets'])
    C.remove_target(next(t['id'] for t in C.state()['targets'] if t['name'] == 'Mac box'))


@check('a run on the mock server: started once for it, stopped after it; its job carries the target and progress; its ledger the time and cost')
def _():
    t = mock('Mock one'); p = C.plan(dict(study='board', case='LC1', runs=['front', 'rear'], name='Ride over a bump'))
    ch = next(x for x in p['targets'] if x['id'] == t['id']); assert ch['estimate']['basis'] and not ch.get('blocked'), ch
    r = C.start_run(dict(study='board', case='LC1', runs=['front', 'rear'], target=t['id']))
    j, L = run_done(r); m = C._mock(C.target(t['id']))
    assert j['state'] == 'done' and j['progress']['n'] == j['progress']['N'] == len(p['cases']) and j['tags']['target'] == 'Mock one' and j['tags']['workspace'] == 'analysis', j
    assert sorted(j['tags']['half']) == ['front', 'rear'] and all(c['state'] == 'done' for c in j['cases'].values()), j['cases']
    assert m == dict(state='stopped', starts=1, stops=1), m
    assert L['state'] == 'done' and L['server_stopped'] is True and L['usd'] > 0 and L['case_s'] >= 0.04, L
    v = W.task_view(W.job_list(), [], names={}); x = next(x for x in v if x.get('jobs') == [r['job']]); assert x['target'] == 'Mock one' and x['ws'] == 'analysis', x
    e = C.estimate(C.target(t['id']), p); assert e['basis'] == 'past runs here' and e['seconds'] is not None, e


@check('two runs on one server: it starts once and stops only after the last')
def _():
    t = mock('Mock two', mock_case_s=0.05, slots=1)
    a = C.start_run(dict(study='board', case='LC1', runs=['front'], target=t['id'])); time.sleep(0.05)
    b = C.start_run(dict(study='board', scope='all', runs=['front', 'rear'], target=t['id']))
    wait(lambda: a['run'] not in C.RUNS, 'the first run ends')
    assert b['run'] in C.RUNS and C._mock(C.target(t['id']))['state'] == 'running', 'the second still runs on it'
    run_done(b); m = C._mock(C.target(t['id'])); assert m == dict(state='stopped', starts=1, stops=1), m


@check('the spending cap: a server at its cap is refused before a run, and a run is stopped when it reaches it')
def _():
    t = mock('Mock cap', usd_h=1000, cap_usd=10, spent_before_usd=10)
    assert next(x for x in C.plan(dict(study='board', case='LC1', runs=['front']))['targets'] if x['id'] == t['id'])['blocked'] == 'its spending cap is reached'
    try: C.start_run(dict(study='board', case='LC1', runs=['front'], target=t['id'])); raise AssertionError('started past the cap')
    except ValueError as e: assert 'cap' in str(e)
    t = mock('Mock cap2', usd_h=1000, cap_usd=0.6, mock_case_s=2, slots=1)          # ($0.28 a second: the cap in about 2 s, long before the cases end)
    j, L = run_done(C.start_run(dict(study='board', scope='all', runs=['front'], target=t['id'])))
    assert j['state'] == 'failed' and 'spending cap' in j['result'] and L['server_stopped'] is True, (j['state'], j['result'], L)
    assert C._mock(C.target(t['id']))['state'] == 'stopped'


@check('a dashboard restart: the run a dead dashboard left is ended and the server it started is stopped')
def _():
    t = mock('Mock orphan'); C._mock(C.target(t['id']), 'start')
    jid = W.job_create('Stress test', kind='stress', tags=dict(workspace='analysis', target='Mock orphan'), progress=dict(n=1, N=4))['id']
    C._ledger_add(dict(run='r_20260101_000000_abcd', job=jid, target=t['id'], target_name='Mock orphan', kind='mock', study='board', cases=4, t0=time.time() - 60, state='running', pid=4194303, started_server=True))
    u = mock('Mock found on'); C._mock(C.target(u['id']), 'start')          # (an orphan that found its server on: that server is left as it was)
    C._ledger_add(dict(run='r_20260101_000001_abce', target=u['id'], target_name='Mock found on', kind='mock', study='board', cases=4, t0=time.time() - 60, state='running', pid=4194303))
    C.recover(); L = C.ledger()['r_20260101_000000_abcd']
    assert L['state'] == 'stopped' and 'stopped' in L['result'] and C._mock(C.target(t['id']))['state'] == 'stopped', L
    assert W.job_load(jid)['state'] == 'stopped'
    assert C.ledger()['r_20260101_000001_abce']['state'] == 'stopped' and C._mock(C.target(u['id']))['state'] == 'running', 'the server it found on stays on'


@check('this computer runs the cases itself, one process each (a trivial case here), free; a failing case fails the run')
def _():
    root = os.path.join(T, 'work'); os.makedirs(root, exist_ok=True)
    keep = (C._prepare, C._case_argv, C._finish, C.machine); m0 = C.machine
    C.machine = lambda: dict(m0(), memory_gb=64)          # (12 Dec: this computer with room for a case; one short of memory is refused, the next check)
    C._prepare = lambda R, t: (os.makedirs(os.path.join(root, R['run']), exist_ok=True), root)[1]
    C._finish = lambda R, t, root: os.path.join(root, R['run'])
    try:
        C._case_argv = lambda R, t, root, c: [sys.executable, '-c', 'import time; time.sleep(0.15)']
        j, L = run_done(C.start_run(dict(study='board', case='LC1', runs=['front'])))
        assert j['state'] == 'done' and j['tags']['target'] == 'This computer' and L['usd'] == 0 and L['case_s'] >= 0.1, (j, L)
        C._case_argv = lambda R, t, root, c: [sys.executable, '-c', 'raise SystemExit(3)']
        j, L = run_done(C.start_run(dict(study='board', case='LC1', runs=['front'])))
        assert j['state'] == 'failed' and 'exit 3' in j['result'], j
    finally: C._prepare, C._case_argv, C._finish, C.machine = keep


@check('this computer with less memory than a case needs (16 GB for 28, the demo Mac): not to be chosen, with the reason and where to add a computer; '
       'a run sent anyway is refused and nothing starts; a server short of memory is only warned about')
def _():
    keep = (C._prepare, C._case_argv, C._finish, C.machine); m0 = C.machine; started = []
    C._prepare = lambda R, t: (started.append(R['run']), os.path.join(T, 'work'))[1]          # (were the guard to fail: a trivial case, never the stress test)
    C._case_argv = lambda R, t, root, c: [sys.executable, '-c', 'pass']; C._finish = lambda R, t, root: root
    try:
        C.machine = lambda: dict(m0(), memory_gb=16)
        ch = C.plan(dict(study='board', case='LC1', runs=['front']))['targets'][0]
        assert ch['id'] == 'local' and (ch.get('blocked') or '').startswith('a case needs about 28 GB; it has 16 GB') and 'Settings > Compute' in ch['blocked'] and not ch['warn'], ch
        runs, jobs, lines = set(C.RUNS), len(W.job_list()), len(C.ledger())
        try: C.start_run(dict(study='board', case='LC1', runs=['front'])); raise AssertionError('this computer started a run it has no memory for')
        except ValueError as e: assert str(e).startswith('This computer: a case needs about 28 GB') and 'Settings > Compute' in str(e), e
        assert set(C.RUNS) == runs and len(W.job_list()) == jobs and len(C.ledger()) == lines and not started, 'nothing started: no run, no job, no ledger line'
        C.machine = lambda: dict(m0(), memory_gb=64)
        ch = C.plan(dict(study='board', case='LC1', runs=['front']))['targets'][0]; assert not ch.get('blocked') and not ch['warn'], ch
        t = mock('Mock small', mock_memory_gb=16, slots=1)
        x = next(x for x in C.plan(dict(study='board', case='LC1', runs=['front']))['targets'] if x['id'] == t['id'])
        assert not x.get('blocked') and x['warn'] == ['a case needs about 28 GB; it has 16 GB'], x
        C.remove_target(t['id'])
    finally: C._prepare, C._case_argv, C._finish, C.machine = keep


LC1_FEET = [dict(x=400, z=30, kN=2.5, l=120, w=90), dict(x=800, z=-20, kN=2.244, l=100, w=140)]          # (12 Dec: LC1's two feet, moved in Analysis)


@check('(12 Dec) a named run with its loads moved in Analysis: the feet checked against the case (count, half, deck, force, pad) and turned into what fea8.py reads')
def _():
    p = C.plan(dict(study='board', scope='case', case='LC1', runs=['front', 'rear'], name='Heel on the tail', feet=LC1_FEET))
    assert p['title'] == 'Stress test Heel on the tail' and p['name'] == 'Heel on the tail', p['title']
    rows = [[400.0, 2500.0, 30.0, 120.0, 90.0], [800.0, 2244.0, -20.0, 100.0, 140.0]]
    assert p['own_feet']['halves'] == dict(rear=dict(LC1=rows), front=dict(LC1=rows)) and p['own_feet']['case'] == 'LC1', p['own_feet']
    assert p['feet'] == [dict(x=400.0, z=30.0, kN=2.5, l=120.0, w=90.0), dict(x=800.0, z=-20.0, kN=2.244, l=100.0, w=140.0)], p['feet']
    q = C.plan(dict(study='board', scope='case', case='LC4_rear', runs=['rear'], name='Stance', feet=[dict(x=230, z=0, kN=2.9, l=100, w=100), dict(x=500, z=10, kN=1.6, l=160, w=100)]))
    assert list(q['own_feet']['halves']) == ['rear'] and list(q['own_feet']['halves']['rear']) == ['LC4'], q['own_feet']
    assert all(c['kind'] == 'rear' and c['name'].startswith('LC4') for c in q['cases']), q['cases']
    for bad, why in [(LC1_FEET[:1], 'has 2 feet'), ([dict(LC1_FEET[0], x=700), LC1_FEET[1]], 'stays on the rear half'), ([dict(LC1_FEET[0], kN=-1), LC1_FEET[1]], 'kN'),
                     ([dict(LC1_FEET[0], w=400), LC1_FEET[1]], 'w:'), ([dict(LC1_FEET[0], z=None), LC1_FEET[1]], 'needs x, z, kN, l and w'), ([dict(LC1_FEET[0], kN=0), dict(LC1_FEET[1], kN=0)], 'no foot pushes')]:
        try: C.plan(dict(study='board', scope='case', case='LC1', runs=['front', 'rear'], feet=bad)); raise AssertionError('accepted: %s' % bad)
        except ValueError as e: assert why in str(e), (why, str(e))
    try: C.plan(dict(study='board', scope='all', case='LC1', feet=LC1_FEET)); raise AssertionError('moved feet for every case')
    except ValueError as e: assert 'one load case at a time' in str(e), e
    assert 'own_feet' not in C.plan(dict(study='board', case='LC1', runs=['front'])), 'no feet: no override'


@check('(12 Dec) the named run on the mock server: its task is titled with its name, its record keeps the moved feet, and its line says when it should end')
def _():
    t = mock('Mock named', mock_case_s=0.3, slots=1); seen = []
    r = C.start_run(dict(study='board', scope='case', case='LC1', runs=['front', 'rear'], name='Heel on the tail', feet=LC1_FEET, target=t['id']))
    wait(lambda: 'ends about' in ((W.job_load(r['job']) or {}).get('now') or '') and seen.append(W.job_load(r['job'])['now']) is None, 'a line that says when it ends', 20)
    j, L = run_done(r)
    assert re.search(r'On Mock named · \d+ of \d+ cases done(, \d running)? · ends about \d\d:\d\d \(\d+ (s|min)\)$', seen[0]), seen[0]
    assert j['state'] == 'done' and j['task_title'] == 'Stress test Heel on the tail' and j['feet'] == C.plan(dict(study='board', case='LC1', runs=['front', 'rear'], feet=LC1_FEET))['feet'] and j['load_case'] == 'LC1', j
    assert L['name'] == 'Heel on the tail' and L['feet'] == j['feet'] and L['load_case'] == 'LC1', L
    rec = json.load(open(os.path.join(T, 'data', 'compute', 'runs', r['run'], 'feet_override.json')))
    assert rec['case'] == 'LC1' and rec['halves']['rear']['LC1'][0] == [400.0, 2500.0, 30.0, 120.0, 90.0] and rec['halves']['front'] == rec['halves']['rear'], rec
    v = W.task_view(W.job_list(), [], names={}); x = next(x for x in v if x.get('jobs') == [r['job']]); assert x['title'] == 'Stress test Heel on the tail' and x['target'] == 'Mock named', x
    C.remove_target(t['id'])


@check('(12 Dec) this computer runs a moved-load case with FEA_FEET pointing at the moved feet in its own tree; a run without moved feet has no FEA_FEET')
def _():
    fake = os.path.join(T, 'repo'); real = (C.W.REPO, C.W.V10)
    for d_ in ('v10/model', 'v10/study', 'v10/out'): os.makedirs(os.path.join(fake, d_), exist_ok=True)
    open(os.path.join(fake, 'v10/model', 'fea8.py'), 'w').write('# the solver\n'); open(os.path.join(fake, 'v10/study', 'fea_split.py'), 'w').write('# the split\n')
    with open(os.path.join(real[1], 'out', 'loads8.json')) as s, open(os.path.join(fake, 'v10/out', 'loads8.json'), 'w') as d_: d_.write(s.read())
    with open(os.path.join(real[1], 'out', 'fea8_front_m.json')) as s: front = json.load(s)          # (the front half's case names: the run's cases)
    json.dump(dict(cases=[dict(case=c['case']) for c in front['cases']], seconds=front.get('seconds')), open(os.path.join(fake, 'v10/out', 'fea8_front_m.json'), 'w'))
    keep = (C._case_argv, C._finish, C.machine); m0 = C.machine
    probe = ("import os,sys,json; f=os.environ.get('FEA_FEET'); p=f and os.path.join('v10','model',f); "
             "sys.exit(0 if (f=='../out/feet_override.json' and json.load(open(p))['halves']['front']['LC1'][1]==[800.0,2244.0,-20.0,100.0,140.0]) else 7)")
    plain = "import os,sys; sys.exit(0 if 'FEA_FEET' not in os.environ else 8)"
    try:
        C.W.REPO, C.W.V10 = fake, os.path.join(fake, 'v10'); C.machine = lambda: dict(m0(), memory_gb=64); C._finish = lambda R, t, root: os.path.join(root, R['run'])
        C._case_argv = lambda R, t, root, c: [sys.executable, '-c', probe]
        j, L = run_done(C.start_run(dict(study='board', scope='case', case='LC1', runs=['front'], name='Moved here', feet=LC1_FEET)))
        assert j['state'] == 'done', (j['state'], j.get('result'))
        tree = os.path.join(T, 'data', 'compute', 'work', L['run'], 'v10', 'out', 'feet_override.json'); assert os.path.exists(tree), tree
        os.environ['FEA_FEET'] = '/somewhere/else.json'          # (a stray value in the dashboard's own environment never reaches a run without moved feet)
        C._case_argv = lambda R, t, root, c: [sys.executable, '-c', plain]
        j, L = run_done(C.start_run(dict(study='board', scope='case', case='LC1', runs=['front'], name='As designed')))
        assert j['state'] == 'done', (j['state'], j.get('result'))
    finally:
        os.environ.pop('FEA_FEET', None); C.W.REPO, C.W.V10 = real; C._case_argv, C._finish, C.machine = keep


@check('(12 Dec) a paired named run (moved feet on both halves): its front cases first, their hinge split handed over before the first rear case; its time counts both rounds')
def _():
    t = mock('Mock paired', mock_case_s=0.1, slots=8); order = []; keep = (C._case_start, C._handoff)
    def start(R, t_, root, c): order.append((c['kind'], bool(R.get('handed')))); return keep[0](R, t_, root, c)
    def hand(R, t_, root): order.append(('handoff', None)); return keep[1](R, t_, root)
    try:
        C._case_start, C._handoff = start, hand
        j, L = run_done(C.start_run(dict(study='board', scope='case', case='LC1', runs=['front', 'rear'], name='Paired', feet=LC1_FEET, target=t['id'])))
        kinds = [k for k, _ in order]; i = kinds.index('handoff')
        assert j['state'] == 'done' and kinds.count('handoff') == 1 and set(kinds[:i]) == {'front'} and set(kinds[i + 1:]) == {'rear'} and all(h for _, h in order[i + 1:]), order
        assert L.get('handoff') == 'simulated' and L['case_id'] == 'LC1' and L['runs'] == ['front', 'rear'], L
        order.clear(); j, L = run_done(C.start_run(dict(study='board', scope='case', case='LC1', runs=['front', 'rear'], name='As it is', target=t['id'])))
        assert j['state'] == 'done' and 'handoff' not in [k for k, _ in order] and 'handoff' not in L, (order, L)          # (no moved feet: the halves run side by side, as before)
    finally: C._case_start, C._handoff = keep
    pa = C.plan(dict(study='board', scope='case', case='LC1', runs=['front', 'rear'], feet=LC1_FEET)); pb = C.plan(dict(study='board', scope='case', case='LC1', runs=['front', 'rear']))
    assert C._paired(pa) and not C._paired(pb) and C._waves(pa, 8) == 2 and C._waves(pb, 8) == 1 and C._waves(pa, 1) == C._waves(pb, 1) == len(pa['cases']), (C._waves(pa, 8), C._waves(pb, 8))
    C.remove_target(t['id'])


@check('(12 Dec) fea_split.py hinge: the front cases\' own splits go into the run\'s tree for its rear cases; every other case keeps its split')
def _():
    from cad_history import cad_python
    root = os.path.join(T, 'split'); base = 'r_20261212_000000_beef'; os.makedirs(os.path.join(root, base, 'v10', 'out'))
    json.dump(dict(version=14, prints={'a': 1}, right_share={'LC1 bump 3 g': 0.5, 'LC2 side load': 0.14}, turn_mrad={'LC1 bump 3 g': 1.0, 'LC2 side load': 2.0}, solved=[]),
              open(os.path.join(root, base, 'v10', 'out', 'hinge_split.json'), 'w'))
    for i, (k, v) in enumerate([('LC1 bump 3 g', 0.41), ('LC1 bump 3 g, right side touches first', 0.37)]):
        d_ = os.path.join(root, '%s_front_%02d' % (base, i), 'v10', 'out'); os.makedirs(d_)          # (each case's copy: its own case solved, the estimate's values for the others)
        json.dump(dict(version=14, prints={'a': 2}, right_share={'LC1 bump 3 g': 0.5 if i else v, k: v, 'LC2 side load': 0.14}, turn_mrad={k: -3.0 - i}, solved=[k]), open(os.path.join(d_, 'hinge_split.json'), 'w'))
    r = subprocess.run([cad_python(), os.path.join(REPO, 'v10', 'study', 'fea_split.py'), 'hinge', base], env=dict(os.environ, FEA_ROOT=root), capture_output=True, text=True, timeout=300)
    assert r.returncode == 0, r.stderr[-400:]
    d_ = json.load(open(os.path.join(root, base, 'v10', 'out', 'hinge_split.json')))
    assert d_['right_share'] == {'LC1 bump 3 g': 0.41, 'LC2 side load': 0.14, 'LC1 bump 3 g, right side touches first': 0.37}, d_['right_share']
    assert d_['turn_mrad'] == {'LC1 bump 3 g': -3.0, 'LC2 side load': 2.0, 'LC1 bump 3 g, right side touches first': -4.0} and d_['prints'] == {'a': 2}, d_
    assert d_['solved'] == ['LC1 bump 3 g', 'LC1 bump 3 g, right side touches first'], d_['solved']


@check('(12 Dec) fea_split.py summary: each half\'s cases with their pass and least margin by the page\'s rules, and whether the two halves agree at the hinge')
def _():
    from cad_history import cad_python
    import shutil
    dest = os.path.join(T, 'summary'); os.makedirs(dest)
    for f in ('fea8_front_m.json', 'fea8_rear_m.json'): shutil.copy(os.path.join(REPO, 'v10', 'out', f), dest)          # (the published runs: their numbers are known)
    r = subprocess.run([cad_python(), os.path.join(REPO, 'v10', 'study', 'fea_split.py'), 'summary', 'none', dest], capture_output=True, text=True, timeout=600)
    assert r.returncode == 0, r.stderr[-400:]
    s = json.load(open(os.path.join(dest, 'summary.json'))); n = {k: len(json.load(open(os.path.join(dest, 'fea8_%s_m.json' % k)))['cases']) for k in ('front', 'rear')}
    assert set(s['halves']) == {'front', 'rear'} and all(len(s['halves'][k]['cases']) == n[k] for k in n), (list(s['halves']), n)
    for k, h in s['halves'].items():
        rows = h['cases']; assert all(len(q) == 4 and isinstance(q[1], bool) and q[2] > 0 and q[3] for q in rows), rows[:2]
        assert h['margin'] == min(q[2] for q in rows) and h['ok'] == all(q[1] for q in rows), (k, h['margin'], h['ok'])
    assert isinstance(s['agree']['ok'], bool) and s['agree']['cases'] > 0, s['agree']


@check('(12 Dec) a finished named run is listed under its scenario with its summary and maps; its map is served packed, none is 204, a bad id 400')
def _():
    t = mock('Mock listed', mock_case_s=0.05, slots=4)
    j, L = run_done(C.start_run(dict(study='board', scope='case', case='LC1', runs=['front', 'rear'], name='Listed', feet=LC1_FEET, target=t['id'])))
    runs = C.runs_of(dict(case='LC1'))['runs']; x = next(r for r in runs if r['run'] == L['run'])
    assert x['name'] == 'Listed' and x['case_id'] == 'LC1' and x['state'] == 'done' and x['summary']['mock'] is True and x['feet'] == j['feet'], x
    assert all(r['case_id'] == 'LC1' and r['name'] for r in runs) and not any(r['run'] == L['run'] for r in C.runs_of(dict(case='LC2'))['runs'])
    have = [k for k in ('front', 'rear') if os.path.isfile(os.path.join(REPO, 'v10', 'out', 'cases', k, 'LC1.npz'))]          # (a mock run shows the case's own map: gitignored, present where the runs are)
    assert x['maps'] == have, (x['maps'], have)
    class H:
        def _send(self, code, body, ctype=None): self.out = (code, body, ctype); return code
    h = H()
    if have:
        C.http(h, 'GET', '/map', dict(run=L['run'], half=have[0], qs='0.05')); code, b, ct = h.out; m = int.from_bytes(b[:4], 'little'); head = json.loads(b[4:4 + m])
        assert code == 200 and ct == 'application/octet-stream' and head and all({'part', 'off', 'nv', 'nt'} <= set(q) for q in head), (code, head[:1])
    C.http(h, 'GET', '/map', dict(run=L['run'], half='plain', qs='0.05')); assert h.out[0] == 204, h.out[:1]
    C.http(h, 'GET', '/map', dict(run='../../x', half='front', qs='0.05')); assert h.out[0] == 400, h.out[:2]
    C.http(h, 'GET', '/runs', dict(case='LC1')); assert h.out[0] == 200 and any(r['run'] == L['run'] for r in h.out[1]['runs']), h.out[:1]
    C.http(h, 'GET', '/runs', dict(case='LC1; rm')); assert h.out[0] == 400, h.out[:2]
    C.remove_target(t['id'])


@check('(12 Dec, ANA2) every scenario\'s named runs without a case; each with where its solver loaded each foot (its results\' loadEvidence: its scenario\'s first case)')
def _():
    t = mock('Mock solved', mock_case_s=0.05, slots=4)
    j, L = run_done(C.start_run(dict(study='board', scope='case', case='LC1', runs=['front', 'rear'], name='Solved', feet=LC1_FEET, target=t['id'])))
    j2, L2 = run_done(C.start_run(dict(study='board', scope='case', case='LC3_rear', runs=['rear'], name='Other scenario', target=t['id'])))
    every = C.runs_of({})['runs']; mine = next(r for r in every if r['run'] == L['run'])
    assert any(r['run'] == L2['run'] and r['case_id'] == 'LC3_rear' for r in every) and not any(r['run'] == L2['run'] for r in C.runs_of(dict(case='LC1'))['runs']), [r['name'] for r in every]
    assert mine['target_name'] == 'Mock solved' and mine['solved'] == {}, mine          # (where it ran; a mock run solves nothing: no area)
    # its results as fea8.py writes them: the front foot (1) on its pad, the rear foot (0) spread over the deck's whole width; another scenario's case first
    ring = lambda x0, hz: [[x0 - 50.0, 155.0, -hz], [x0 + 50.0, 155.0, -hz], [x0 + 50.0, 155.0, hz], [x0 - 50.0, 155.0, hz]]
    def report(foot, x0, hz):
        own = lambda name, x, h: dict(case=name, loadEvidence=dict(feet={foot: dict(at=[x, 155.0, 0.0], force=[0, -2244.0, 0], facets=900, area=100.0 * 2 * h, rings=[ring(x, h)])}))
        return dict(cases=[own('LC2 side load', 1.0, 1.0), own('LC1 bump 3 g', x0, hz), own('LC1 bump 3 g, highest clamping', 2.0, 2.0)])
    dest = os.path.join(T, 'data', 'compute', 'runs', L['run'])
    json.dump(report('1', 760.0, 50.0), open(os.path.join(dest, 'fea8_front_m.json'), 'w')); json.dump(report('0', 360.0, 105.0), open(os.path.join(dest, 'fea8_rear_m.json'), 'w'))
    s = next(r for r in C.runs_of({})['runs'] if r['run'] == L['run'])['solved']
    assert set(s) == {'front', 'rear'} and list(s['front']) == ['1'] and list(s['rear']) == ['0'], s
    assert s['rear']['0']['at'] == [360.0, 155.0, 0.0] and s['rear']['0']['rings'] == [ring(360.0, 105.0)] and s['front']['1']['rings'] == [ring(760.0, 50.0)], s
    assert C._page_id('LC3 brake + bump, highest clamping', 'rear') == 'LC3_rear' and C._page_id('LC3 curb strike', 'front') == 'LC3_front' and C._page_id('LC1 bump 3 g', 'plain') == 'LC1', 'page ids'
    C.remove_target(t['id'])


@check('nothing called aws, ssh, rsync or the keychain')
def _():
    assert not os.path.exists(CALLED), open(CALLED).read()


@check('no server of the owner in the code (the instance; its names and folder from the local settings and its ssh config)')
def _():
    # (12 Dec) the owner's server by the names this computer gives it, read here and never written in the code: BOARD_STRESS_HOST and
    # BOARD_STRESS_ROOT, and the Host, HostName and HostKeyAlias values of the ssh configs the dashboard looks for (a plain word, which
    # cannot be told from prose, is left out)
    names = {W.LS.get(k).strip() for k in ('BOARD_STRESS_HOST', 'BOARD_STRESS_ROOT')}
    for pattern in W.LS.ssh_config_search(os.path.join(REPO, 'v10', 'work', 'data')):
        for path in glob.glob(pattern):
            try: lines = open(path, errors='replace').read().splitlines()
            except OSError: continue
            for line in lines:
                p = line.split('#', 1)[0].split()
                if len(p) > 1 and p[0].lower() in ('host', 'hostname', 'hostkeyalias'): names.update(v for v in p[1:] if not re.search(r'[*?!]', v))
    names = sorted(v for v in names if re.search(r'[-_./\d]', v))
    server = re.compile(r'(?<![\w.-])(?:%s)(?![\w-])' % '|'.join(re.escape(v) for v in names)) if names else None
    files = subprocess.run(['git', 'ls-files', 'v10/work', 'v10/page', 'v10/study'], cwd=REPO, capture_output=True, text=True).stdout.split()
    bad = []
    for f in files:
        if not f.endswith(('.py', '.js', '.mjs', '.html', '.css', '.sh')) or os.path.basename(f).startswith('check_'): continue          # (the checks hold the patterns)
        try: s = open(os.path.join(REPO, f), errors='replace').read()
        except OSError: continue
        if re.search(r'\bi-0(?!123456789abcdef0)[0-9a-f]{8,17}\b', s) or 'STRESS SERVER' in s or (server and server.search(s)): bad.append(f)          # (an instance id other than the example)
    assert not bad, bad


print('%d/%d checks passed.' % (21 - len(FAILED), 21))
sys.exit(1 if FAILED else 0)
