"""compute.py (11 Dec) — where heavy work runs: THIS COMPUTER by default, or servers the owner adds (Settings > Compute). Most people run
everything on their own computer; a server is optional and mostly for the stress runs. Generic and open-source safe: no server is written into the code
(a fresh install knows only this computer); what the owner adds lives in the local data folder, which git ignores:
  data/compute.json            {targets: [{id, name, kind ssh|cloud, host, user, port, key (a key FILE's path, never its contents), workdir, python, slots,
                               usd_h, cap_usd, spent_before_usd, provider aws|command, instance, region, profile, start, stop, state, address, hook_up,
                               hook_down, secret keychain|file}]}
  data/compute_ledger.jsonl    one line per run as it starts and as it ends: {run, target, study, cases, slots, t0, t1, case_s, server_s, usd, state, ...}
  the macOS keychain           a target's token (service 'own-everything-compute', account = its id); elsewhere data/compute_secrets.json (0600)
A server is an SSH host (always on) or a cloud instance its provider starts and stops: AWS through the owner's own `aws` command line and profile, or
the owner's own start / stop / state / address commands (any provider; $COMPUTE_TOKEN holds the target's token). Optional hooks run on this computer
before connecting and after stopping (opening and closing the way in, for example).
A RUN (a stress run started in Analysis): its cases run on the chosen target, `slots` at a time; a cloud server is started for it and stopped after it,
when this run started it and no other run still uses it (never left idle); the spending cap is checked before and during the run. This computer is
refused a run when a case needs more memory than it has (12 Dec: it would swap for hours); a server short of memory is only warned about. The job registry
carries the run (kind stress, tags target and half): its task on the dashboard and its line in Analysis show where it runs and how far it is. A
dashboard restart ends the runs it was running and stops the servers they started (recover()).
The estimate comes from past runs: the seconds per case of the runs on that target (the ledger), else those of another target scaled by its cores,
else the study's own last results; the cost is the time at the target's cost per hour. While it runs, its line says how many cases are done and when it should end.
(12 Dec) A NAMED run: the name the owner gave it in Analysis is its task's title. Its loads may be MOVED there (the force bar on the 3D): `feet`, one
{x, z, kN, l, w} per foot of the case (where it presses on its deck, mm from the rear contact and right of the centre; its downward force; its pad's
length along and width across, mm), checked against out/loads8.json (each foot stays on its own half). The run then writes them for fea8.py
(feet_override.json in the run's own tree and in its results folder: {halves: {rear|front: {LC1: [[x, N, z, length, width], ...]}}}) and every case
process reads them through FEA_FEET; every other case keeps its own loads. Moved feet on both halves (a PAIRED run): its front cases run first, then their
own hinge splits go into the run's tree (study/fea_split.py hinge) before its rear cases are copied from it, so the rear half takes the split of these
loads, not the published one of the case as it was. Once it ends, study/fea_split.py summary writes summary.json beside its results (each half's cases,
pass and least margin by the page's rules; whether the two halves agree at the hinge), and Analysis reads it: GET /runs?case= (the scenario's named
runs that have ended) and GET /map?run=&half=&qs= (a run's map of one half, packed as /api/casemap packs a case's).
BOARD_COMPUTE_MOCK=1, and every scratch dashboard (BOARD_APPROVALS_OFFLINE=1: ui_serve.sh, ui_check.sh): a server of kind 'mock' is accepted (its start, run and stop are simulated here, its state in
data/compute_mock.json), and no other server is ever contacted: no ssh, no provider command, no hook."""
import os, sys, json, time, re, math, shlex, shutil, signal, subprocess, threading, glob
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as W

MOCK = os.environ.get('BOARD_COMPUTE_MOCK') == '1' or (os.environ.get('BOARD_COMPUTE_MOCK') != '0' and os.environ.get('BOARD_APPROVALS_OFFLINE') == '1')          # (a scratch dashboard, ui_serve.sh and ui_check.sh: nothing goes out, so no server is contacted either)
LOCAL, LOCAL_NAME, KEYCHAIN = 'local', 'This computer', 'own-everything-compute'
KINDS = ('ssh', 'cloud') + (('mock',) if MOCK else ()); PROVIDERS = ('aws', 'command')
LOCK = threading.RLock(); RUNS = {}; ACTIVE = {}; OWNED = {}; STATE = {}; POWER = {}          # (runs in this process; runs per target; servers a run started; last read state; one start at a time per server)
ID_RE = re.compile(r'^[a-z][a-z0-9_]{2,31}$'); RUN_RE = re.compile(r'^r_[0-9]{8}_[0-9]{6}_[0-9a-f]{4}$')


def _p(name): return os.path.join(W.DATA, name)          # (W.DATA follows BOARD_WORK_DATA: a scratch dashboard has its own)


def _read(path, default):
    try:
        with open(path) as f: return json.load(f)
    except (OSError, ValueError): return default


def _write(path, obj, private=True):
    os.makedirs(os.path.dirname(path), exist_ok=True); tmp = path + '.tmp'
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600 if private else 0o644), 'w') as f: json.dump(obj, f, indent=1)
    os.replace(tmp, path)


def _line(s, n): return ' '.join(str(s or '').split())[:n]


# ---------------------------------------------------------------- this computer
def machine():
    """this computer: its cores, its memory and what runs on it now (the registry's running jobs that are not on a server)"""
    mem = None
    try:
        if sys.platform == 'darwin': mem = int(subprocess.run(['sysctl', '-n', 'hw.memsize'], capture_output=True, text=True, timeout=5).stdout.strip()) / 2 ** 30
        else:
            with open('/proc/meminfo') as f: mem = next(int(l.split()[1]) for l in f if l.startswith('MemTotal:')) / 2 ** 20
    except (OSError, ValueError, StopIteration, subprocess.SubprocessError): pass
    here = [j for j in W.job_list() if j.get('state') in ('running', 'waiting') and ((j.get('tags') or {}).get('target') or LOCAL_NAME) == LOCAL_NAME]
    return dict(id=LOCAL, name=LOCAL_NAME, cores=os.cpu_count() or 1, memory_gb=round(mem) if mem else None,
                running=[dict(title=_line(j.get('title'), 80), kind=j.get('kind') or '') for j in here[:12]], n_running=len(here),
                services=_services())


def _services():
    """(12 Dec) the platform's local services this computer runs, from their own state (no Docker call): the slicer once it is enabled"""
    try:
        import workshop_cura
        s = workshop_cura.state()
    except Exception:
        return []
    if s.get('phase', 'off') == 'off':
        return []
    words = {'on': 'running', 'error': 'stopped: ' + _line(s.get('message'), 90)}
    return [dict(id='slicer', name='Slicer', detail='CuraEngine in Docker' + (' · ' + s['url'].split('://', 1)[-1] if s.get('url') else ''),
                 state=words.get(s['phase'], 'setting up'), phase=s['phase'])]


# ---------------------------------------------------------------- the owner's servers
def _conf():
    c = _read(_p('compute.json'), {})
    return dict(targets=[t for t in (c.get('targets') if isinstance(c, dict) else None) or [] if isinstance(t, dict) and ID_RE.match(str(t.get('id') or ''))])


def target(tid):
    if tid in (None, '', LOCAL): return dict(id=LOCAL, name=LOCAL_NAME, kind=LOCAL, slots=1, usd_h=0)
    t = next((x for x in _conf()['targets'] if x['id'] == tid), None)
    if not t: raise LookupError('no such server: %s' % _line(tid, 40))
    return t


def _num(d, k, lo, hi, default=None, integer=False):
    v = d.get(k)
    if v in (None, ''): return default
    try: v = int(v) if integer else float(v)
    except (TypeError, ValueError): raise ValueError('%s: a number' % k)
    if not (lo <= v <= hi) or (isinstance(v, float) and not math.isfinite(v)): raise ValueError('%s: from %s to %s' % (k, lo, hi))
    return v


def _text(d, k, n, pattern=None, what=''):
    v = d.get(k)
    if v in (None, ''): return ''
    v = str(v).strip()
    if len(v) > n or '\n' in v or '\r' in v or '\x00' in v: raise ValueError('%s: one line of at most %d characters' % (k, n))
    if pattern and not re.match(pattern, v): raise ValueError('%s: %s' % (k, what or 'not valid'))
    return v


def clean(d, old=None):
    """a server as the owner described it, checked; ValueError says what to change"""
    old = old or {}; k = d.get('kind') or old.get('kind')
    if k not in KINDS: raise ValueError('kind: one of %s' % ', '.join(KINDS))
    t = dict(id=old.get('id') or '', name=_text(d, 'name', 40) or old.get('name') or '', kind=k)
    if not t['name']: raise ValueError('name: what to call this server')
    t.update(usd_h=_num(d, 'usd_h', 0, 1000, 0.0), cap_usd=_num(d, 'cap_usd', 0, 10 ** 6, None), spent_before_usd=_num(d, 'spent_before_usd', 0, 10 ** 6, 0.0),
             slots=_num(d, 'slots', 1, 256, 1, True))
    if k in ('ssh', 'cloud'):
        t.update(host=_text(d, 'host', 253, r'^[A-Za-z0-9._:-]+$', 'a host name or address'), user=_text(d, 'user', 32, r'^[A-Za-z0-9._-]+$', 'a user name'),
                 port=_num(d, 'port', 1, 65535, 22, True), key=_text(d, 'key', 300, r'^(~/|/)(?!.*PRIVATE KEY)[A-Za-z0-9._ /-]+$', "a key file's path like ~/.ssh/id_ed25519 (the key itself stays in its file)"),
                 workdir=_text(d, 'workdir', 200, r'^[~/A-Za-z0-9._-]+$', 'a folder path') or '~/own-everything-runs',
                 python=_text(d, 'python', 200, r'^[~/A-Za-z0-9._-]+$', 'a program path') or 'python3',
                 hook_up=_text(d, 'hook_up', 400), hook_down=_text(d, 'hook_down', 400))
        if k == 'ssh' and not t['host']: raise ValueError('host: the server\'s name or address')
    if k == 'cloud':
        p = d.get('provider') or old.get('provider') or 'aws'
        if p not in PROVIDERS: raise ValueError('provider: one of %s' % ', '.join(PROVIDERS))
        t['provider'] = p
        if p == 'aws':
            t.update(instance=_text(d, 'instance', 40, r'^i-[0-9a-f]{8,17}$', 'an instance id like i-0123456789abcdef0'),
                     region=_text(d, 'region', 30, r'^[a-z]{2}(-[a-z]+)+-\d$', 'a region like us-east-1'), profile=_text(d, 'profile', 64, r'^[A-Za-z0-9._-]+$', 'a profile name'))
            if not t['instance'] or not t['region']: raise ValueError('instance and region: the instance this server is')
        else:
            t.update(start=_text(d, 'start', 400), stop=_text(d, 'stop', 400), state=_text(d, 'state', 400), address=_text(d, 'address', 400))
            if not t['start'] or not t['stop']: raise ValueError('start and stop: the commands that start and stop it')
    if k == 'mock': t.update(mock_case_s=_num(d, 'mock_case_s', 0.05, 30, 0.6), mock_cores=_num(d, 'mock_cores', 1, 512, 16, True), mock_memory_gb=_num(d, 'mock_memory_gb', 1, 4096, 64, True))
    if old.get('secret'): t['secret'] = old['secret']
    for x in ('cores', 'memory_gb', 'tested'):
        if old.get(x) is not None: t[x] = old[x]
    return t


def save_target(d):
    if not isinstance(d, dict): raise ValueError('a server: a JSON object')
    with LOCK:
        c = _conf(); old = next((x for x in c['targets'] if x['id'] == d.get('id')), None) if d.get('id') else None
        if d.get('id') and not old: raise LookupError('no such server')
        t = clean(d, old)
        if not old:
            base = re.sub(r'[^a-z0-9]+', '_', t['name'].lower()).strip('_')[:20] or 'server'; base = base if base[0].isalpha() else 's_' + base
            t['id'] = next(i for i in [base] + ['%s_%d' % (base, n) for n in range(2, 999)] if i != LOCAL and not any(x['id'] == i for x in c['targets']))
        tok = d.get('token')
        if isinstance(tok, str) and tok.strip(): t['secret'] = _secret_set(t['id'], tok.strip())
        c['targets'] = [x for x in c['targets'] if x['id'] != t['id']] + [t]; _write(_p('compute.json'), c)
        W.add_event('owner', 'compute', 'dashboard', ('changed' if old else 'added') + ' the server ' + t['name'])
    return state()


def remove_target(tid):
    with LOCK:
        t = target(tid)
        if ACTIVE.get(t['id']): raise ValueError('a run uses %s now' % t['name'])
        c = _conf(); c['targets'] = [x for x in c['targets'] if x['id'] != t['id']]; _write(_p('compute.json'), c)
        if t.get('secret'): _secret_del(t['id'], t['secret'])
        W.add_event('owner', 'compute', 'dashboard', 'removed the server ' + t['name'])
    return state()


# ---- a target's token: the macOS keychain, else the data folder (owner-only); never returned to a page
def _secret_set(tid, value):
    if sys.platform == 'darwin' and not MOCK and shutil.which('security'):
        subprocess.run(['security', 'add-generic-password', '-U', '-s', KEYCHAIN, '-a', tid, '-w', value], check=True, capture_output=True, timeout=15)
        return 'keychain'
    s = _read(_p('compute_secrets.json'), {}); s[tid] = value; _write(_p('compute_secrets.json'), s); return 'file'


def _secret(t):
    if t.get('secret') == 'keychain':
        r = subprocess.run(['security', 'find-generic-password', '-s', KEYCHAIN, '-a', t['id'], '-w'], capture_output=True, text=True, timeout=15)
        return r.stdout.strip() if r.returncode == 0 else ''
    if t.get('secret') == 'file': return str(_read(_p('compute_secrets.json'), {}).get(t['id']) or '')
    return ''


def _secret_del(tid, where):
    if where == 'keychain': subprocess.run(['security', 'delete-generic-password', '-s', KEYCHAIN, '-a', tid], capture_output=True, timeout=15)
    elif where == 'file':
        s = _read(_p('compute_secrets.json'), {}); s.pop(tid, None); _write(_p('compute_secrets.json'), s)


# ---------------------------------------------------------------- the ledger: spending and past runs
def ledger():
    """every run, its start and end lines folded: {run: {...}}"""
    runs = {}
    try:
        with open(_p('compute_ledger.jsonl')) as f:
            for line in f:
                try: e = json.loads(line)
                except ValueError: continue
                if isinstance(e, dict) and RUN_RE.match(str(e.get('run') or '')): runs.setdefault(e['run'], {}).update(e)
    except OSError: pass
    return runs


def _ledger_add(e):
    with LOCK:
        os.makedirs(W.DATA, exist_ok=True)
        with open(_p('compute_ledger.jsonl'), 'a') as f: f.write(json.dumps(e, separators=(',', ':')) + '\n')


def spent(t, L=None):
    """what this server has cost: the owner's opening amount, the finished runs and, while one runs, its time so far"""
    if t['id'] == LOCAL: return 0.0
    L = ledger() if L is None else L; usd = float(t.get('spent_before_usd') or 0)
    usd += sum(float(r.get('usd') or 0) for r in L.values() if r.get('target') == t['id'] and r.get('t1'))
    with LOCK:
        if OWNED.get(t['id']): usd += (time.time() - OWNED[t['id']]) / 3600 * float(t.get('usd_h') or 0)
    return round(usd, 2)


# ---------------------------------------------------------------- providers: a cloud server's state, start and stop
def _env(t):
    e = dict(os.environ, COMPUTE_ID=t['id'], COMPUTE_HOST=t.get('host') or '', COMPUTE_INSTANCE=t.get('instance') or '', COMPUTE_REGION=t.get('region') or '')
    tok = _secret(t) if t.get('secret') else ''
    if tok: e['COMPUTE_TOKEN'] = tok
    return e


def aws_argv(t, action):
    """the owner's own aws command line (the owner's profile and credentials): describe, start or stop the one instance this server is"""
    a = ['aws', 'ec2', {'state': 'describe-instances', 'start': 'start-instances', 'stop': 'stop-instances'}[action], '--instance-ids', t['instance'], '--region', t['region'], '--output', 'json']
    if action == 'state': a += ['--query', 'Reservations[0].Instances[0].[State.Name,PublicIpAddress]']
    if t.get('profile'): a += ['--profile', t['profile']]
    return a


def _guard(t):
    if MOCK and t['kind'] != 'mock': raise ValueError('not contacted: this dashboard runs with BOARD_COMPUTE_MOCK=1 (only mock servers act)')


def _sh(t, cmd, timeout=120):
    """one of the owner's commands (a provider's, or a hook), on this computer"""
    _guard(t); r = subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=timeout, env=_env(t))
    if r.returncode: raise RuntimeError(_line((r.stderr or r.stdout or 'exit %d' % r.returncode).strip().splitlines()[-1:] or ['failed'], 200))
    return r.stdout.strip()


def _mock(t, change=None):
    with LOCK:
        m = _read(_p('compute_mock.json'), {}); s = m.setdefault(t['id'], dict(state='stopped', starts=0, stops=0))
        if change == 'start': s.update(state='running', starts=s['starts'] + 1)
        if change == 'stop': s.update(state='stopped', stops=s['stops'] + 1)
        if change: _write(_p('compute_mock.json'), m)
        return dict(s)


def power_state(t):
    """'running', 'stopped', 'starting', 'stopping' or 'unknown'; and its address when the provider gives one (the last one read is kept for Settings)"""
    s = _power_state(t); STATE[t['id']] = s['state']; return s


def _power_state(t):
    if t['kind'] == 'mock': return dict(state=_mock(t)['state'], address='mock')
    if t['kind'] == 'ssh': return dict(state='on', address=t.get('host'))
    _guard(t)
    if t.get('provider') == 'aws':
        r = subprocess.run(aws_argv(t, 'state'), capture_output=True, text=True, timeout=40, env=_env(t))
        if r.returncode: raise RuntimeError(_line((r.stderr or 'aws: no answer').strip().splitlines()[-1:] or ['aws: no answer'], 200))
        q = json.loads(r.stdout or 'null') or [None, None]
        st = {'pending': 'starting', 'stopping': 'stopping', 'shutting-down': 'stopping'}.get(q[0], q[0] or 'unknown')
        return dict(state=st, address=q[1] or t.get('host'))
    st = (_sh(t, t['state']).split() or ['unknown'])[0].lower() if t.get('state') else ('running' if t['id'] in OWNED else 'unknown')          # (no state command: on once started)
    return dict(state=st, address=(_sh(t, t['address']).split() or [''])[0] if t.get('address') else t.get('host'))


def _start(t):
    if t['kind'] == 'mock': time.sleep(0.3); _mock(t, 'start'); return
    if t.get('provider') == 'aws':
        _guard(t); r = subprocess.run(aws_argv(t, 'start'), capture_output=True, text=True, timeout=60, env=_env(t))
        if r.returncode: raise RuntimeError(_line(r.stderr, 200) or 'aws start failed')
    else: _sh(t, t['start'])


def _stop(t):
    if t['kind'] == 'mock': time.sleep(0.2); _mock(t, 'stop'); return
    if t.get('provider') == 'aws':
        _guard(t); r = subprocess.run(aws_argv(t, 'stop'), capture_output=True, text=True, timeout=60, env=_env(t))
        if r.returncode: raise RuntimeError(_line(r.stderr, 200) or 'aws stop failed')
    else: _sh(t, t['stop'])


def _wait_running(t, limit=900):
    t0 = time.time()
    while time.time() - t0 < limit:
        s = power_state(t)
        if s['state'] in ('running', 'on'): return s
        time.sleep(0.3 if t['kind'] == 'mock' else 10)
    raise RuntimeError('%s did not start within %d minutes' % (t['name'], limit // 60))


# ---- SSH: the server's shell and its files (BatchMode: never a password prompt; its own known-hosts file in the data folder)
def ssh_base(t, address=None):
    a = ['ssh', '-o', 'BatchMode=yes', '-o', 'ConnectTimeout=12', '-o', 'ServerAliveInterval=30', '-o', 'StrictHostKeyChecking=accept-new',
         '-o', 'UserKnownHostsFile=' + _p('compute_known_hosts'), '-p', str(t.get('port') or 22)]
    if t.get('key'): a += ['-i', os.path.expanduser(t['key'])]
    return a + [((t['user'] + '@') if t.get('user') else '') + (address or t['host'])]


def _ssh(t, address, command, timeout=60):
    _guard(t); r = subprocess.run(ssh_base(t, address) + [command], capture_output=True, text=True, timeout=timeout)
    if r.returncode: raise RuntimeError(_line((r.stderr or r.stdout or 'ssh exit %d' % r.returncode).strip().splitlines()[-1:] or ['ssh failed'], 200))
    return r.stdout


def test(tid):
    """does this server answer: a mock answers; an SSH host is asked for its cores and memory; a cloud server says its state (and answers SSH when it runs)"""
    t = target(tid)
    if t['id'] == LOCAL: return dict(ok=True, message='This computer', **{k: v for k, v in machine().items() if k in ('cores', 'memory_gb')})
    try:
        if t['kind'] == 'mock': s = power_state(t); out = dict(ok=True, message='Answers (mock) · ' + s['state'], cores=t['mock_cores'], memory_gb=t['mock_memory_gb'])
        else:
            s = power_state(t)
            if s['state'] not in ('running', 'on'): out = dict(ok=True, message='Reached its provider · ' + s['state'] + ' · it starts when a run needs it')
            else:
                if t.get('hook_up'): _sh(t, t['hook_up'])
                q = _ssh(t, s.get('address'), 'nproc; free -g 2>/dev/null | awk \'/^Mem:/{print $2}\' || sysctl -n hw.memsize', 40).split()
                cores = int(q[0]) if q and q[0].isdigit() else None; mem = int(q[1]) if len(q) > 1 and q[1].isdigit() else None
                if mem and mem > 10 ** 6: mem = round(mem / 2 ** 30)
                out = dict(ok=True, message='Answers · %s cores · %s GB' % (cores or '?', mem or '?'), cores=cores, memory_gb=mem)
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as e: out = dict(ok=False, message=_line(e, 200))
    with LOCK:
        c = _conf()
        for x in c['targets']:
            if x['id'] == t['id']:
                x['tested'] = dict(t=round(time.time()), ok=out['ok'], message=out['message'])
                if out.get('cores'): x['cores'] = out['cores']
                if out.get('memory_gb'): x['memory_gb'] = out['memory_gb']
        _write(_p('compute.json'), c)
    return dict(out, state=state())


def power(tid, on):
    """the owner's own start or stop of a cloud server (Settings > Compute); a stop while a run uses it is refused"""
    t = target(tid)
    if t['kind'] not in ('cloud', 'mock'): raise ValueError('%s is always on' % t['name'])
    with LOCK:
        if not on and ACTIVE.get(t['id']): raise ValueError('a run uses %s now: it stops after the run' % t['name'])
    try: (_start if on else _stop)(t)
    except (RuntimeError, subprocess.SubprocessError, OSError) as e: raise ValueError(_line(e, 200))
    W.add_event('owner', 'compute', 'dashboard', ('started ' if on else 'stopped ') + t['name'])
    return state()


# ---------------------------------------------------------------- studies: what a stress run runs
# The board's stress test: each case is one process of v10/model/fea8.py in its own copy of the tree (study/fea_split.py case), then the cases merged
# (fea_split.py merge). About 28 GB and 4 threads a case (measured with four cases at once: 28 GB and 4 threads each).
BOARD_KINDS = dict(front=('front', '_m'), rear=('rear', '_m'), plain=('rear', '_plain'))
BOARD_NEED_GB = 28


def _board_cases(kind):
    half, suf = BOARD_KINDS[kind]
    r = _read(os.path.join(W.V10, 'out', 'fea8_%s%s.json' % (half, suf)), {}) or {}
    return [str(c.get('case') or '') for c in r.get('cases') or []], r.get('seconds')


def plan(d):
    """a stress run's cases and, for each target, where it can run and the estimate: {study, title, cases [{id, name}], half, need_gb, targets [...]}"""
    study = d.get('study') or 'board'
    if study != 'board': raise ValueError('study: board')
    runs = [r for r in (d.get('runs') or []) if r in BOARD_KINDS] or ['front', 'rear']
    scope = 'all' if d.get('scope') == 'all' else 'case'; word = str(d.get('case') or '').split('_')[0]
    if scope == 'case' and not re.match(r'^LC\d{1,2}$', word): raise ValueError('case: a load case like LC1')
    cases, record = [], []
    for k in runs:
        names, secs = _board_cases(k)
        if secs: record.append(float(secs))
        for i, n in enumerate(names):
            if scope == 'all' or n.split(' ')[0] == word: cases.append(dict(id='%s:%d' % (k, i), kind=k, i=i, name=n))
    if not cases: raise ValueError('no stress case to run for this choice')
    name = _line(d.get('name'), 40)
    title = 'Stress test ' + ('every case' if scope == 'all' else (name or word))
    p = dict(study=study, title=_line(title, 60), scope=scope, case=word, runs=runs, cases=cases, need_gb=BOARD_NEED_GB, record_s=max(record) if record else None)
    if name and scope == 'case':
        p['name'] = name          # (12 Dec: a named run: its name is its task's title; the page lists it under its scenario once it ends)
        if re.match(r'^LC\d{1,2}(_rear|_front)?$', str(d.get('case') or '')): p['case_id'] = str(d['case'])
    own = _feet(d, p)
    if own: p.update(own_feet=own, feet=own['feet'])
    L = ledger(); m = machine(); p['targets'] = [_choice(dict(target(LOCAL), cores=m['cores'], memory_gb=m['memory_gb']), p, L)] + [_choice(t, p, L) for t in _conf()['targets']]
    return p


FEET_FILE = 'feet_override.json'          # (12 Dec) a named run's moved feet: in the run's own tree (v10/out/: fea8.py reads it through FEA_FEET) and in its results folder
FEET_ENV = '../out/' + FEET_FILE          # (seen from where each case runs: its copy's v10/model, study/fea_split.py)


def _feet(d, p):
    """(12 Dec) a named run's loads moved in Analysis: d['feet'], one {x, z, kN, l, w} per foot of the case, checked against the case in out/loads8.json (each
    foot on its own half, on the deck, pushing down; its pad within the deck's width) -> {case, halves: {rear|front: {word: [[x, N, z, length, width], ...]}},
    feet}; no feet: None"""
    feet = d.get('feet')
    if feet in (None, '', []): return None
    cid = str(d.get('case') or '')
    if p['scope'] != 'case' or not re.match(r'^LC\d{1,2}(_rear|_front)?$', cid): raise ValueError('feet: one load case at a time, like LC1 or LC4_rear')
    L = _read(os.path.join(W.V10, 'out', 'loads8.json'), {}) or {}; c = next((x for x in L.get('cases') or [] if x.get('id') == cid), None)
    if not c: raise ValueError('feet: no load case %s in out/loads8.json' % cid)
    if not isinstance(feet, list) or len(feet) != len(c['feet']): raise ValueError('feet: the case has %d feet' % len(c['feet']))
    wb, hw, xh = float(L['W']), float(L['deck_hw']), float(L['XH']); rows = []
    for i, (f, o) in enumerate(zip(feet, c['feet'])):
        if not isinstance(f, dict): raise ValueError('feet: {x, z, kN, l, w} for each foot')
        v = [_num(f, k, lo, hi) for k, lo, hi in (('x', 0, wb), ('z', -hw, hw), ('kN', 0, 20), ('l', 20, 400), ('w', 20, 2 * hw))]
        if None in v: raise ValueError('feet: foot %d needs x, z, kN, l and w' % (i + 1))
        if (v[0] < xh) != (o.get('half') == 'rear'): raise ValueError('feet: foot %d stays on the %s half' % (i + 1, o.get('half')))
        rows.append([round(v[0], 1), round(v[2] * 1000.0, 1), round(v[1], 1), round(v[3], 1), round(v[4], 1)])
    if sum(r[1] for r in rows) <= 0: raise ValueError('feet: no foot pushes')
    halves = ['rear', 'front'] if c.get('half') == 'both' else [c.get('half')]
    return dict(case=cid, halves={h: {cid.split('_')[0]: rows} for h in halves}, feet=[dict(x=r[0], z=r[2], kN=round(r[1] / 1000.0, 3), l=r[3], w=r[4]) for r in rows])


def _paired(p):
    """(12 Dec) a named run with moved feet on both halves: its front cases run first, then their own hinge splits go to its rear cases (fea_split.py hinge)"""
    kinds = {c['kind'] for c in p['cases']}
    return bool(p.get('own_feet')) and 'front' in kinds and len(kinds) > 1


def _waves(p, slots, cases=None):
    """how many rounds of `slots` cases at once the cases take (a paired run: the front's rounds, then the rear's)"""
    C = p['cases'] if cases is None else cases; nf = sum(1 for c in C if c['kind'] == 'front')
    return math.ceil(nf / slots) + math.ceil((len(C) - nf) / slots) if _paired(p) else math.ceil(len(C) / slots)


def _left(R, n, N, running, case_s, q=None):
    """(12 Dec) when the run should end, in words: the cases left at the measured seconds a case (else the estimate's), slots at a time (a paired run's rear
    cases after its front ones)"""
    cs = _median(case_s) if case_s else R.get('case_s0')
    if not cs or n >= N: return ''
    slots = max(1, int(R.get('slots') or 1)); el = [time.time() - t0 for _, _, t0 in running.values()]
    q = list(q or []); waves = _waves(R['plan'], slots, q) if R.get('paired') and not R.get('handed') else math.ceil(len(q) / slots)
    s = (max(0.0, cs - min(el)) if el else 0.0) + waves * cs
    s = max(1, round(s)); m = round(s / 60)
    return ' · ends about %s (%s)' % (time.strftime('%H:%M', time.localtime(time.time() + s)), '%d s' % s if s < 90 else '%d min' % m if m < 90 else '%d h %d min' % (m // 60, m % 60))


def _median(v): v = sorted(v); n = len(v); return (v[n // 2] if n % 2 else (v[n // 2 - 1] + v[n // 2]) / 2) if n else None


def estimate(t, p, L=None):
    """{seconds, usd, basis}: the seconds per case of the past runs of this study (on this target, else on another scaled by cores, else its last results)"""
    L = ledger() if L is None else L; n = len(p['cases']); cores = t.get('mock_cores') or t.get('cores')
    done = [r for r in L.values() if r.get('study') == p['study'] and r.get('state') == 'done' and r.get('case_s')]
    mine = [r['case_s'] for r in done if r.get('target') == t['id']][-5:]
    cs, basis = (_median(mine), 'past runs here') if mine else (None, '')
    if cs is None and cores:
        other = [(r['case_s'] * r['cores'] / cores, r.get('target_name') or '') for r in done if r.get('cores') and r.get('target') != t['id']][-5:]
        if other: cs, basis = _median([o[0] for o in other]), 'past runs on ' + other[-1][1] + ', scaled by cores'
    if cs is None and p.get('record_s'): cs, basis = p['record_s'], 'the last results'
    if cs is None: return dict(seconds=None, usd=None, basis='no past run yet')
    slots = max(1, int(t.get('slots') or 1)); wall = _waves(p, slots) * cs + (180 if t['kind'] == 'cloud' else 0)          # (n rounds of slots; a paired run: front, then rear)
    return dict(seconds=round(wall), usd=round(wall / 3600 * float(t.get('usd_h') or 0), 2), basis=basis, case_s=round(cs, 1))


def _choice(t, p, L):
    mem = t.get('mock_memory_gb') or t.get('memory_gb'); slots = max(1, int(t.get('slots') or 1)); need = p.get('need_gb'); k = 1 if t['id'] == LOCAL else slots
    c = dict(id=t['id'], name=t['name'], kind=t['kind'], usd_h=float(t.get('usd_h') or 0), cap_usd=t.get('cap_usd'), spent_usd=spent(t, L), slots=slots,
             cores=t.get('mock_cores') or t.get('cores'), memory_gb=mem, busy=len(ACTIVE.get(t['id']) or ()), estimate=estimate(t, p, L))
    warn = []
    if mem and need and mem < need * k:
        short = ('a case needs about %d GB' % need if k == 1 else '%d cases at once need about %d GB' % (k, need * k)) + '; it has %d GB' % mem
        if t['id'] == LOCAL: c['blocked'] = short + ' · add a computer with more memory in Settings > Compute'          # (12 Dec: it would swap for hours, so it is never started here)
        else: warn.append(short)
    if c['cap_usd'] is not None:
        if c['spent_usd'] >= c['cap_usd']: c['blocked'] = 'its spending cap is reached'
        elif c['estimate'].get('usd') and c['spent_usd'] + c['estimate']['usd'] > c['cap_usd']: warn.append('the estimate passes its cap: the run stops at the cap')
    if MOCK and t['kind'] not in ('mock', LOCAL): c['blocked'] = 'not contacted on this dashboard (mock mode)'
    c['warn'] = warn
    return c


# ---------------------------------------------------------------- a run
def start_run(d):
    """starts a stress run on the chosen target (default: this computer); returns {run, job}"""
    p = plan(d); tid = d.get('target') or LOCAL; t = target(tid)
    ch = next(x for x in p['targets'] if x['id'] == t['id'])
    if ch.get('blocked'): raise ValueError('%s: %s' % (t['name'], ch['blocked']))
    run = 'r_%s_%s' % (time.strftime('%Y%m%d_%H%M%S'), os.urandom(2).hex())
    tags = dict(workspace='analysis', target=t['name'], half=sorted({c['kind'] for c in p['cases']}), base=run)
    own = p.get('own_feet'); named = dict(task_title=p['title']) if p.get('name') else {}          # (12 Dec: a named run's task carries its name; its moved feet go with it)
    if p.get('case_id'): named['case_id'] = p['case_id']
    if own:
        named.update(feet=own['feet'], load_case=own['case'])
        _write(_p(os.path.join('compute', 'runs', run, FEET_FILE)), dict(case=own['case'], halves=own['halves'], feet=own['feet']), private=False)          # (the record: what this run was asked to solve)
    job = W.job_create(p['title'], kind='stress', tags=tags, owner_pid=os.getpid(), progress=dict(n=0, N=len(p['cases'])),
                       step='Starting on ' + t['name'], now='Starting on ' + t['name'],
                       cases={c['id']: dict(case=c['name'], state='queued') for c in p['cases']}, target=dict(id=t['id'], name=t['name'], kind=t['kind']),
                       estimate=ch['estimate'], compute_run=run, **named)
    R = dict(run=run, job=job['id'], target=t['id'], target_name=t['name'], kind=t['kind'], study=p['study'], plan=p, t0=time.time(), stop=threading.Event(),
             own_feet=own, slots=ch['slots'], case_s0=(ch['estimate'] or {}).get('case_s'), paired=_paired(p), handed=False)
    with LOCK: RUNS[run] = R; ACTIVE.setdefault(t['id'], set()).add(run)
    _ledger_add(dict(run=run, job=job['id'], target=t['id'], target_name=t['name'], kind=t['kind'], study=p['study'], cases=len(p['cases']), slots=ch['slots'],
                     cores=ch.get('cores'), usd_h=ch['usd_h'], t0=round(R['t0'], 1), state='running', pid=os.getpid(), runs=sorted({c['kind'] for c in p['cases']}),
                     **({'name': p['name']} if p.get('name') else {}), **({'case_id': p['case_id']} if p.get('case_id') else {}),
                     **({'feet': own['feet'], 'load_case': own['case']} if own else {})))
    W.add_event('owner', 'compute', 'analysis', '%s on %s: %d cases' % (p['title'], t['name'], len(p['cases'])))
    threading.Thread(target=_run, args=(R,), name='compute-' + run, daemon=True).start()
    return dict(run=run, job=job['id'], target=t['name'])


def _progress(R, n, now, case=None, case_state=None):
    j = W.job_load(R['job']) or {}; C = dict(j.get('cases') or {})
    if case: C[case] = dict(C.get(case) or {}, state=case_state)
    W.job_update(R['job'], n=n, step=now, now=now, cases=C)


def _run(R):
    t = target(R['target']); p = R['plan']; N = len(p['cases']); ok = False; msg = ''; case_s = []; server_t = None; started = False; running = {}
    try:
        if t['kind'] in ('cloud', 'mock'):
            with LOCK: gate = POWER.setdefault(t['id'], threading.Lock())
            with gate:                                                  # (two runs at once: one starts the server, the other finds it started)
                with LOCK: owned = t['id'] in OWNED
                if not owned and power_state(t)['state'] not in ('running', 'on'):
                    _progress(R, 0, 'Starting ' + t['name']); server_t = time.time()
                    with LOCK: OWNED[t['id']] = server_t          # (from the start call on: a failed start is still stopped below)
                    _start(t); started = True; _ledger_add(dict(run=R['run'], started_server=True))          # (a restart knows this run started it)
                    _wait_running(t)
            R['address'] = power_state(t).get('address')
        if t['kind'] in ('ssh', 'cloud') and t.get('hook_up'): _sh(t, t['hook_up'])
        tree = _prepare(R, t)
        q = list(p['cases']); n = 0; slots = max(1, int(t.get('slots') or 1)); cap = t.get('cap_usd')
        if R.get('paired'): q.sort(key=lambda c: c['kind'] != 'front')          # (12 Dec: moved feet on both halves: the front first, its hinge splits then go to the rear)
        while q or running:
            if R['stop'].is_set(): raise RuntimeError('stopped')
            if cap is not None and t['id'] != LOCAL and spent(t) >= cap: raise RuntimeError('stopped at the spending cap ($%s)' % cap)
            while q and len(running) < slots:
                if R.get('paired') and not R['handed'] and q[0]['kind'] != 'front':
                    if any(c['kind'] == 'front' for c, _, _ in running.values()): break          # (the rear waits for the front half)
                    _progress(R, n, 'On %s · front half done: its hinge split goes to the rear half' % t['name']); _handoff(R, t, tree); R['handed'] = True
                c = q.pop(0); running[c['id']] = (c, _case_start(R, t, tree, c), time.time())
                _progress(R, n, 'On %s · %d of %d cases done, %d running%s' % (t['name'], n, N, len(running), _left(R, n, N, running, case_s, q)), c['id'], 'running')
            for cid, (c, h, t0) in list(running.items()):
                rc = h.poll()
                if rc is None: continue
                del running[cid]; n += 1; case_s.append(time.time() - t0)
                _progress(R, n, 'On %s · %d of %d cases done%s' % (t['name'], n, N, _left(R, n, N, running, case_s, q)), cid, 'done' if rc == 0 else 'failed')
                if rc: raise RuntimeError('case %s ended with exit %d' % (c['name'] or cid, rc))
            time.sleep(0.1 if t['kind'] == 'mock' else 1)
        _progress(R, n, 'On %s · all %d cases done: reading their results' % (t['name'], N))          # (13 Dec, NEXT 3.4) the merge, the summary and the download take minutes: its row says so
        out = _finish(R, t, tree); _results_in(R, out)
        ok = True; msg = '%d cases on %s · results in %s' % (N, t['name'], out)
    except Exception as e:          # (any failure ends the run, never the server's stop below)
        msg = _line(e, 200) or e.__class__.__name__
        for c, h, t0 in running.values():
            try: _end_case(t, h)
            except Exception: pass
    finally:
        stopped = False
        with LOCK:
            ACTIVE.get(t['id'], set()).discard(R['run']); last = not ACTIVE.get(t['id']); mine = OWNED.get(t['id'])
        if mine and last:                                             # (this dashboard started it and no run uses it now: it stops; three tries)
            err = ''
            for attempt in range(3):
                try: _stop(t); stopped = True; break
                except Exception as e: err = _line(e, 160); time.sleep(0 if t['kind'] == 'mock' else 20)
            if stopped:
                with LOCK: OWNED.pop(t['id'], None)
            else: msg += ' · STOP FAILED (%s): stop %s yourself' % (err, t['name'])          # (it stays counted as running: its cost keeps growing in Settings)
        if last and t.get('hook_down') and t['kind'] in ('ssh', 'cloud'):          # (the owner's command after the last run on it, as hook_up came before)
            try: _sh(t, t['hook_down'])
            except Exception as e: msg += ' · after-stop command failed: ' + _line(e, 80)
        t1 = time.time()
        if mine and last: server_s = t1 - mine          # (the server's whole time up, from its start for this run to its stop)
        elif started or t['id'] == LOCAL: server_s = 0          # (another run still on the server this run started: its end counts the time)
        else: server_s = t1 - R['t0']          # (a server that was already on: this run's own time)
        usd = round(server_s / 3600 * float(t.get('usd_h') or 0), 4)
        st = 'done' if ok else 'stopped' if msg == 'stopped' else 'failed'
        _ledger_add(dict(run=R['run'], t1=round(t1, 1), state=st, wall_s=round(t1 - R['t0'], 1), case_s=round(_median(case_s), 2) if case_s else None,
                         server_s=round(server_s, 1), usd=usd, server_stopped=stopped, result=msg))
        W.job_update(R['job'], state=st if st != 'stopped' else 'stopped', result=msg, step=msg, now=msg)
        W.add_event('dashboard', 'compute', 'analysis', '%s on %s: %s' % (p['title'], t['name'], msg))
        with LOCK: RUNS.pop(R['run'], None)


def _prepare(R, t):
    """the run's own copy of what its cases read: here under data/compute/work, on a server under its work folder (rsync)"""
    run = R['run']
    if t['kind'] == 'mock': return 'mock'
    files = ['v10/model', 'v10/study'] + [os.path.relpath(f, W.REPO) for f in glob.glob(os.path.join(W.V10, 'out', '*.json'))]
    own = _p(os.path.join('compute', 'runs', run, FEET_FILE)) if R.get('own_feet') else None          # (12 Dec: a named run's moved feet, start_run wrote them)
    if t['id'] == LOCAL:
        root = _p(os.path.join('compute', 'work')); dest = os.path.join(root, run)
        for rel in files:
            src = os.path.join(W.REPO, rel); dst = os.path.join(dest, rel); os.makedirs(os.path.dirname(dst), exist_ok=True)
            (shutil.copytree if os.path.isdir(src) else shutil.copy2)(src, dst)
        if own: shutil.copy2(own, os.path.join(dest, 'v10', 'out', FEET_FILE))
        return root
    root = t.get('workdir') or '~/own-everything-runs'
    _ssh(t, R.get('address'), 'mkdir -p %s/%s' % (root, run))
    _guard(t); rs = subprocess.run(['rsync', '-az', '--relative', '-e', shlex.join(ssh_base(t, R.get('address'))[:-1])] + ['./' + f for f in files] +
                                   ['%s:%s/%s/' % (ssh_base(t, R.get('address'))[-1], root, run)], cwd=W.REPO, capture_output=True, text=True, timeout=1800)
    if rs.returncode: raise RuntimeError('upload: ' + _line(rs.stderr, 160))
    if own:
        _guard(t); rs = subprocess.run(['rsync', '-az', '-e', shlex.join(ssh_base(t, R.get('address'))[:-1]), own, '%s:%s/%s/v10/out/%s' % (ssh_base(t, R.get('address'))[-1], root, run, FEET_FILE)],
                                       capture_output=True, text=True, timeout=600)
        if rs.returncode: raise RuntimeError('upload of the moved feet: ' + _line(rs.stderr, 160))
    return root


def _py(t):
    if t['id'] != LOCAL: return t.get('python') or 'python3'
    from cad_history import cad_python
    return cad_python()


def _case_argv(R, t, root, c):
    return [_py(t), 'v10/study/fea_split.py', 'case', R['run'], c['kind'], str(c['i'])]


class _Sim:
    """a mock case: it 'runs' for the mock server's seconds a case"""
    def __init__(self, s): self.end = time.time() + s
    def poll(self): return 0 if time.time() >= self.end else None
    def kill(self): self.end = 0


def _case_env(R, root, py):
    """what a case process reads from its environment: where the run's tree is, the solver's python and (12 Dec) a named run's moved feet (fea8.py FEA_FEET)"""
    e = dict(FEA_ROOT=root, FEA_PY=py)
    if R.get('own_feet'): e['FEA_FEET'] = FEET_ENV
    return e


def _case_start(R, t, root, c):
    if t['kind'] == 'mock': return _Sim(float(t.get('mock_case_s') or 0.6))
    ce = _case_env(R, root, _py(t)); env = ' '.join('%s=%s' % (k, shlex.quote(v)) for k, v in ce.items())
    if t['id'] == LOCAL:
        return subprocess.Popen(['nice', '-n', '10'] + _case_argv(R, t, root, c), cwd=os.path.join(root, R['run']), env=dict({k: v for k, v in os.environ.items() if k != 'FEA_FEET'}, **ce),
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)          # (below the dashboard and the agents)
    _guard(t)
    cmd = 'cd %s/%s && %s %s' % (root, R['run'], env, shlex.join(_case_argv(R, t, root, c)))
    return subprocess.Popen(ssh_base(t, R.get('address')) + [cmd], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _end_case(t, h):
    """a case that must end: on this computer with the solver it started ((15 Dec) fea_split.py case runs fea8.py: killing the case alone left
    the solver running), on a server its ssh as before"""
    if t['id'] == LOCAL and isinstance(h, subprocess.Popen):
        import closing
        closing.end_tree(h.pid)
    else: h.kill()


def _local(R, cmd, cwd, env, timeout):
    """(15 Dec review) a step of a run on this computer (the hinge split, the merge, the summary) as subprocess.run did it, but its Stop, and so
    the builder's close (end_local), ends it with what it started: the run read its stop only between cases, so these steps (minutes) ran on
    after the close. -> CompletedProcess; RuntimeError('stopped') on its Stop; TimeoutExpired as before"""
    h = subprocess.Popen(cmd, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    t0 = time.time()
    while True:
        try:
            out, err = h.communicate(timeout=1)
            return subprocess.CompletedProcess(cmd, h.returncode, out, err)
        except subprocess.TimeoutExpired:
            pass
        if R['stop'].is_set() or time.time() - t0 > timeout:
            import closing
            closing.end_tree(h.pid)
            try: h.communicate(timeout=5)
            except subprocess.SubprocessError: pass
            if R['stop'].is_set(): raise RuntimeError('stopped')
            raise subprocess.TimeoutExpired(cmd, timeout)


def _handoff(R, t, root):
    """(12 Dec) a paired run: its front cases' own hinge splits into the run's tree (study/fea_split.py hinge), before its rear cases are copied from it"""
    if t['kind'] == 'mock': _ledger_add(dict(run=R['run'], handoff='simulated')); return
    cmd = [_py(t), 'v10/study/fea_split.py', 'hinge', R['run']]
    if t['id'] == LOCAL:
        r = _local(R, cmd, os.path.join(root, R['run']), dict({k: v for k, v in os.environ.items() if k != 'FEA_FEET'}, FEA_ROOT=root, FEA_PY=_py(t)), 600)
        if r.returncode: raise RuntimeError('the front half\'s hinge split for the rear half: ' + _line(r.stderr or r.stdout, 160))
    else: _ssh(t, R.get('address'), 'cd %s/%s && FEA_ROOT=%s FEA_PY=%s %s' % (root, R['run'], root, shlex.quote(_py(t)), shlex.join(cmd)), 600)
    _ledger_add(dict(run=R['run'], handoff='done'))


def _finish(R, t, root):
    """the cases merged where they ran, the results fetched into data/compute/runs/<run> (the page's published results are not touched); (12 Dec) and their
    summary for the page (study/fea_split.py summary, by the run's own fea8: each half's cases, pass and least margin, whether the halves agree)"""
    dest = _p(os.path.join('compute', 'runs', R['run'])); os.makedirs(dest, exist_ok=True)
    if t['kind'] == 'mock': _mock_results(R, dest); return dest
    merge = [_py(t), 'v10/study/fea_split.py', 'merge', R['run'], '%s/%s_res' % (root, R['run'])]
    summ = [_py(t), 'v10/study/fea_split.py', 'summary', R['run'], '%s/%s_res' % (root, R['run'])]
    if t['id'] == LOCAL:
        env = dict(os.environ, FEA_ROOT=root, FEA_PY=_py(t))
        r = _local(R, merge, os.path.join(root, R['run']), env, 3600)
        if r.returncode: raise RuntimeError('merge: ' + _line(r.stderr, 160))
        r = _local(R, summ, os.path.join(root, R['run']), env, 900)
        if r.returncode: _ledger_add(dict(run=R['run'], summary_error=_line(r.stderr or r.stdout, 200)))          # (the results stay; the page lists the run without its numbers)
        for f in glob.glob(os.path.join(root, R['run'] + '_res', '*')): shutil.copy2(f, dest)
        return dest
    _ssh(t, R.get('address'), 'cd %s/%s && FEA_ROOT=%s FEA_PY=%s %s' % (root, R['run'], root, shlex.quote(_py(t)), shlex.join(merge)), 3600)
    try: _ssh(t, R.get('address'), 'cd %s/%s && FEA_ROOT=%s FEA_PY=%s %s' % (root, R['run'], root, shlex.quote(_py(t)), shlex.join(summ)), 900)
    except (RuntimeError, subprocess.SubprocessError) as e: _ledger_add(dict(run=R['run'], summary_error=_line(e, 200)))
    _guard(t); rs = subprocess.run(['rsync', '-az', '-e', shlex.join(ssh_base(t, R.get('address'))[:-1]), '%s:%s/%s_res/' % (ssh_base(t, R.get('address'))[-1], root, R['run']), dest + '/'],
                                   capture_output=True, text=True, timeout=1800)
    if rs.returncode: raise RuntimeError('download: ' + _line(rs.stderr, 160))
    return dest


def _results_in(R, dest):
    """(13 Dec, NEXT 3.4) each case's result from the run's summary (study/fea_split.py summary: per half, its cases in their order, each with its pass and least
    margin) into the job's cases, as a streamed run judges them: its task then says how many passed and failed, and its card each case's, never '0 pass' for
    results nobody read. A half whose rows do not match its cases one to one is left unread; a simulated run (the mock server) has no results"""
    s = _read(os.path.join(dest, 'summary.json'), None)
    if not isinstance(s, dict) or s.get('mock') or not isinstance(s.get('halves'), dict): return
    j = W.job_load(R['job']) or {}; C = {x: c for x, c in (j.get('cases') or {}).items() if isinstance(c, dict)}; got = 0
    for k, h in s['halves'].items():
        keys = sorted((x for x in C if x.split(':')[0] == k and x.split(':')[-1].isdigit()), key=lambda x: int(x.split(':')[-1]))
        rows = [q for q in (h.get('cases') if isinstance(h, dict) else None) or [] if isinstance(q, list) and len(q) >= 3]
        if len(rows) != len(keys) or any(not str(q[0]).startswith(str(C[x].get('case') or '\0')) for x, q in zip(keys, rows)): continue
        for x, q in zip(keys, rows):
            if isinstance(q[1], bool): C[x] = dict(C[x], result='pass' if q[1] else 'fail', margin=q[2], weak=q[3] if len(q) > 3 else ''); got += 1
    if got: W.job_update(R['job'], cases=C)


def _mock_results(R, dest):
    """a mock run's 'results' (scratch dashboards only, BOARD_COMPUTE_MOCK=1): its record, a summary that says it was simulated, and the case's own published
    maps under the run's name, so the page's way of showing a finished run can be checked end to end; never a number that looks solved"""
    p = R['plan']; _write(os.path.join(dest, 'result.json'), dict(run=R['run'], mock=True, cases=[c['id'] for c in p['cases']]), private=False)
    halves = {}
    for k in sorted({c['kind'] for c in p['cases']}):
        halves[k] = dict(cases=[[c['name'], None, None, ''] for c in p['cases'] if c['kind'] == k], ok=None, margin=None, part='')
        src = os.path.join(W.V10, 'out', 'cases', k, (p.get('case_id') or p['case']) + '.npz')
        if os.path.isfile(src): shutil.copy2(src, os.path.join(dest, 'fea8_maps_%s%s.npz' % BOARD_KINDS[k]))
    _write(os.path.join(dest, 'summary.json'), dict(mock=True, halves=halves, agree=None), private=False)


def stop_run(run):
    with LOCK: R = RUNS.get(run)
    if not R: raise LookupError('no such run in progress')
    R['stop'].set(); return dict(ok=True)


def end_local():
    """(15 Dec, serve.py's close) a run on this computer stops as with its Stop (its cases end, with their solvers; the run is 'stopped'). A run
    on a server is left as it is: its server is never touched here (the next start's recover() ends it, as before). -> the runs stopped"""
    with LOCK: L = [R for R in RUNS.values() if R.get('target') == LOCAL]
    for R in L: R['stop'].set()
    return [R['run'] for R in L]


def local_running():
    """a run on this computer is still ending"""
    with LOCK: return any(R.get('target') == LOCAL for R in RUNS.values())


def recover():
    """(the dashboard starting) a run the last dashboard left unfinished ends here, and the cloud server it had started is stopped (one it found on is left)"""
    for r in ledger().values():
        if r.get('t1') or r.get('pid') == os.getpid() or (r.get('pid') and W.alive(r['pid'])): continue          # (finished, or its dashboard still runs it)
        msg = 'ended: the dashboard restarted during the run'
        try:
            t = target(r.get('target'))
            if r.get('started_server') and t['kind'] in ('cloud', 'mock') and power_state(t)['state'] in ('running', 'starting'): _stop(t); msg += ' · %s stopped' % t['name']
        except Exception as e: msg += ' · its server was not stopped (%s)' % _line(e, 80)
        _ledger_add(dict(run=r['run'], t1=round(time.time(), 1), state='stopped', usd=0, result=msg))
        if r.get('job'):
            try: W.job_update(r['job'], state='stopped', result=msg, step=msg)
            except (OSError, ValueError, FileNotFoundError): pass


# ---------------------------------------------------------------- what Settings and Analysis read
def state():
    L = ledger(); T = []
    for t in _conf()['targets']:
        x = {k: v for k, v in t.items() if k not in ('secret',)}
        x.update(token=bool(t.get('secret')), spent_usd=spent(t, L), busy=len(ACTIVE.get(t['id']) or ()),
                 power=_mock(t)['state'] if t['kind'] == 'mock' else 'on' if t['kind'] == 'ssh' else 'running' if t['id'] in OWNED else STATE.get(t['id']))
        T.append(x)
    recent = sorted((r for r in L.values()), key=lambda r: -(r.get('t0') or 0))[:8]
    return dict(machine=machine(), targets=T, kinds=list(KINDS), providers=list(PROVIDERS), mock=MOCK,
                runs=[{k: r.get(k) for k in ('run', 'job', 'target', 'target_name', 'study', 'cases', 't0', 't1', 'state', 'usd', 'result', 'server_stopped')} for r in recent])


def runs_of(d):
    """(12 Dec) GET /runs[?case=LC1]: the NAMED runs that have ended (newest first, at most 24; one scenario's when case is given), each with its name, its
    loads (moved feet), where it ran, how it ended and, once its results came back, their summary, which halves have maps and (ANA2) the deck area each
    foot was solved on (solved: _solved): Analysis lists every scenario's, so a run is found whichever scenario is open"""
    cid = str(d.get('case') or '')
    if cid and not re.match(r'^LC\d{1,2}(_rear|_front)?$', cid): raise ValueError('case: a load case like LC1 or LC4_rear')
    out = []
    for r in sorted(ledger().values(), key=lambda r: -(r.get('t1') or 0)):
        if not r.get('name') or not r.get('t1') or (cid and r.get('case_id') != cid): continue
        dest = _p(os.path.join('compute', 'runs', r['run']))
        out.append(dict({k: r.get(k) for k in ('run', 'job', 'name', 'case_id', 'state', 't0', 't1', 'target_name', 'feet', 'result', 'runs', 'handoff', 'summary_error')},
                        summary=_read(os.path.join(dest, 'summary.json'), None), mock=r.get('kind') == 'mock',
                        maps=[k for k, (h, s) in BOARD_KINDS.items() if os.path.isfile(os.path.join(dest, 'fea8_maps_%s%s.npz' % (h, s)))],
                        solved=_solved(dest, r.get('case_id') or '')))
        if len(out) >= 24: break
    return dict(runs=out)


def _page_id(name, kind):
    """the page's scenario id of a case of one half's results (study/case_maps.py page_id: 'LC3 brake + bump, highest clamping' on the rear -> 'LC3_rear')"""
    m = re.match(r'^(LC\d)', str(name or ''))
    if not m: return None
    return m.group(1) + ('_front' if kind == 'front' else '_rear') if m.group(1) in ('LC3', 'LC4') else m.group(1)


_EVIDENCE = {}
def _evidence(f):
    """a results file's cases as [(case name, {foot: {at, rings, area}})]: the deck faces fea8.py balanced each foot's pressure on (its loadEvidence), kept
    while the file is the same (a run's results never change once fetched)"""
    try: s = os.stat(f)
    except OSError: return []
    key = (f, s.st_mtime_ns, s.st_size)
    if key in _EVIDENCE: return _EVIDENCE[key]
    rows = []
    for c in (_read(f, {}) or {}).get('cases') or []:
        feet = ((c.get('loadEvidence') or {}).get('feet') or {}) if isinstance(c, dict) else {}
        got = {}
        for i, q in (feet.items() if isinstance(feet, dict) else ()):
            try:
                at = [round(float(v), 2) for v in q['at']][:3]
                rings = [[[round(float(v), 1) for v in p][:3] for p in ring] for ring in q.get('rings') or [] if len(ring) >= 3]
            except (KeyError, TypeError, ValueError): continue
            if len(at) == 3 and rings and all(len(p) == 3 for ring in rings for p in ring): got[str(i)] = dict(at=at, rings=rings, area=round(float(q.get('area') or 0), 1))
        rows.append((str(c.get('case') or '') if isinstance(c, dict) else '', got))
    if len(_EVIDENCE) > 48: _EVIDENCE.clear()
    _EVIDENCE[key] = rows; return rows


def _solved(dest, cid):
    """(12 Dec, ANA2) where a named run's feet were really loaded, as its solver found it: {half: {foot index: {at, rings, area}}} from the run's own results
    (fea8_<half>.json: the first case of its scenario that recorded them). fea8 tries the asked pad first and, when that cannot carry the foot (the hand
    hole), the whole deck's width: the page draws this area, not the pad that was asked for. {} while there are no results (a mock run has none)"""
    out = {}
    if not cid: return out
    for k, (half, suf) in BOARD_KINDS.items():
        for name, feet in _evidence(os.path.join(dest, 'fea8_%s%s.json' % (half, suf))):
            if feet and _page_id(name, k) == cid: out[k] = feet; break
    return out


def run_map(d):
    """(12 Dec) GET /map?run=&half=front|rear|plain&qs=: a finished run's stress map of one half (data/compute/runs/<run>/fea8_maps_*.npz: the worst of its
    cases at each node, one scenario's), packed as /api/casemap packs a case's (case_field.py); None: no such map"""
    run, kind = str(d.get('run') or ''), str(d.get('half') or '')
    if not RUN_RE.match(run) or kind not in BOARD_KINDS: raise ValueError('run and half: a run id and front, rear or plain')
    try: qs = float(d.get('qs'))
    except (TypeError, ValueError): raise ValueError('qs: a number')
    if not 1e-4 <= qs <= 1: raise ValueError('qs: from 0.0001 to 1')
    f = _p(os.path.join('compute', 'runs', run, 'fea8_maps_%s%s.npz' % BOARD_KINDS[kind]))
    if not os.path.isfile(f): return None
    s = os.stat(f); return _packed(f, s.st_mtime_ns, s.st_size, qs)


_PACKED = {}
def _packed(f, mtime, size, qs):
    key = (f, mtime, size, qs)
    if key in _PACKED: return _PACKED[key]
    with open(f, 'rb') as stream: data = stream.read()
    try:
        import numpy  # noqa: F401 (the dashboard's python has none: the CAD python packs it then, as serve.py does)
        from case_field import pack
        b = pack(data, qs)
    except ImportError:
        from cad_history import cad_python
        r = subprocess.run([cad_python(), os.path.join(os.path.dirname(os.path.abspath(__file__)), 'case_field.py'), str(qs)], input=data, capture_output=True, timeout=60)
        if r.returncode: raise ValueError('this run\'s map could not be read')
        b = r.stdout
    if len(_PACKED) > 6: _PACKED.clear()
    _PACKED[key] = b; return b


def http(h, method, sub, body=None):
    """GET '' : Settings > Compute; (12 Dec) GET /runs, /map: Analysis's finished named runs and their maps (the query as body); POST /target /remove /test
    /power /plan /run /stop (the page's token is checked by the caller)"""
    try:
        sub = '/' + str(sub or '').strip('/')
        d = body if isinstance(body, dict) else {}
        if method == 'GET' and sub == '/': return h._send(200, state())
        if method == 'GET' and sub == '/runs': return h._send(200, runs_of(d))
        if method == 'GET' and sub == '/map':
            b = run_map(d)
            return h._send(200, b, 'application/octet-stream') if b else h._send(204, b'', 'application/octet-stream')
        if method != 'POST': return h._send(405, dict(error='GET or POST'))
        if sub in ('/target', '/remove') and getattr(h, '_lan', None) and h._lan():          # (a server holds commands and keys: added and changed on this computer only)
            return h._send(403, dict(error='Servers are added and changed on this computer, not over the Wi-Fi.'))
        if sub == '/target': return h._send(200, save_target(d))
        if sub == '/remove': return h._send(200, remove_target(d.get('id')))
        if sub == '/test': return h._send(200, test(d.get('id')))
        if sub == '/power': return h._send(200, power(d.get('id'), d.get('on') is True))
        if sub == '/plan': return h._send(200, plan(d))
        if sub == '/run': return h._send(201, start_run(d))
        if sub == '/stop': return h._send(200, stop_run(str(d.get('run') or '')))
        return h._send(404, dict(error='not found'))
    except (ValueError, LookupError) as e: return h._send(400, dict(error=str(e)))
