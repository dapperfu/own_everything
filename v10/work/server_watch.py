#!/usr/bin/env python3
"""server_watch.py — watches the stress server's queue for the work dashboard, while you run it (Ctrl-C stops it).
  python v10/work/server_watch.py [--interval 60] [--once] [--ssh-config FILE] [--host HOST] [--root DIR] [--local DIR]
A stress server you run with your own scripts (12 Dec: nothing about it is in the code; the dashboard's own runs use Settings > Compute instead). Its Host
name in the ssh config: --host or BOARD_STRESS_HOST; the folder on it with the runs: --root or BOARD_STRESS_ROOT (local settings: v10/work/local_settings.py).
The ssh config: --ssh-config, BOARD_SSH_CONFIG, else v10/work/data/ssh_config; copy it there again when the server gets a new address.
Every minute: the newest <root>/<base>_split.log files over ssh (lines 'HH:MM start (kind, i) running n' and 'HH:MM done (kind, i) rc'),
one event per case that starts or ends, and data/server.json (what runs now, what is done). A finished case's result
(<root>/<base>_<kind>_<ii>/v10/out/fea8_<half><suffix>.json) is fetched and judged with fea8's own rules (low_parts, pressures_over,
slides_over, convergence): pass or fail and its least margin (safety / what it needs). Judging needs the board's Python (numpy, scipy):
run it with the CAD Python (BOARD_CAD_PYTHON); without it the events say only that the case ended.
--local DIR reads the same files from a folder (a copy of <root>) instead of the server: for tests. Read-only on the server.
data/server.json also sums each run per half (bases[base].kinds[kind]: total cases, running, done, pass, fail, error, the least margin and its part): the review page's
marker of a run in progress (a ring: cases done of all, red when one fails). A case runs only while its fea8.py does (pgrep, its working folder): one whose process is gone
moves to bases[base].stopped; bases[base].age: seconds since its split log grew, live: a case of it runs now. A judged result is kept with the seen cases, so the sums survive a restart."""
import os, sys, re, json, time, argparse, subprocess, ast, shlex
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as W

SSH_CONFIG = os.environ.get('BOARD_SSH_CONFIG') or os.path.join(W.DATA, 'ssh_config')          # (data/ is not committed; a session's scratchpad is wiped with it)
HOST, ROOT = W.LS.get('BOARD_STRESS_HOST'), W.LS.get('BOARD_STRESS_ROOT').rstrip('/')          # (12 Dec: local settings, never the code)
HALF = dict(front=('front', '_m'), rear=('rear', '_m'), plain=('rear', '_plain'))                 # study/fea_split.py's kinds
LINE = re.compile(r'^(\d\d:\d\d) (start|done) (\(\s*[\'"]\w+[\'"]\s*,\s*\d+\s*\))\s*(.*)$')
_NAMES = {}; _FEA = None


def case_names(kind):
    """the cases' names by index, from the local run of that kind (fea_split runs them in the same order)"""
    if kind not in _NAMES:
        half, suf = HALF.get(kind, ('', '')); f = os.path.join(W.V10, 'out', 'fea8_%s%s.json' % (half, suf)); names = []
        try:
            for c in json.load(open(f))['cases']: names.append(c['case'] + (', highest clamping' if c.get('clamp') == 'high' and 'highest' not in c['case'] else ''))
        except (OSError, ValueError, KeyError): pass
        _NAMES[kind] = names
    return _NAMES[kind]


def fea():
    global _FEA
    if _FEA is None:
        try:
            sys.path.insert(0, os.path.join(W.V10, 'model')); import fea8; _FEA = fea8
        except Exception: _FEA = False
    return _FEA


def judge(case):
    """(pass, least margin, weakest part): the page's and build8.py's rules"""
    f = fea()
    if not f: return None
    worst = (9e9, '')
    for n, p in case['parts'].items():
        k = f.strict(p['mat'])
        if case['clamp'] == 'high': got, need = min(((p.get('far', {}).get('fs', 99.0), f.HI_REQ * k), (p.get('beside', {}).get('fs', 99.0), f.HI_BESIDE * k)), key=lambda q: q[0] / q[1])
        else: got, need = p['fs'], max(case['req'], k)
        if got / need < worst[0]: worst = (got / need, n)
    ok = not (f.low_parts(case) or f.slides_over(case) or f.pressures_over(case) or not case['contact']['converged'])
    return ok, round(worst[0], 3), worst[1]


def live_cases(lines):
    """the running cases from 'pid folder' lines (each fea8.py's working folder: <root>/<base>_<kind>_<ii>/v10/model); None when a folder could not be read"""
    if lines is None: return None
    out = set()
    for line in lines:
        q = line.split(None, 1)
        if not q: continue
        if len(q) < 2: return None
        m = re.search(r'/([^/]+)_(front|rear|plain)_(\d+)/v10/model/?$', q[1].strip())
        if m: out.add((m.group(1)[:-5] if m.group(1).endswith('_base') else m.group(1), m.group(2), int(m.group(3))))          # folders are <base>_base_<kind>_<ii>, logs are <base>_split.log
    return out


class Source:
    def __init__(self, a): self.a = a

    def logs(self):
        """({base: [lines]} for the newest split logs, {base: seconds since its log last grew}, the cases whose fea8.py runs now: {(base, kind, i)}, None when unknown)"""
        if self.a.local:
            fs = sorted((f for f in os.listdir(self.a.local) if f.endswith('_split.log')), key=lambda f: -os.path.getmtime(os.path.join(self.a.local, f)))[:4]; lf = os.path.join(self.a.local, 'live.txt')
            return ({f[:-10]: open(os.path.join(self.a.local, f)).read().splitlines()[-400:] for f in fs}, {f[:-10]: time.time() - os.path.getmtime(os.path.join(self.a.local, f)) for f in fs},
                    live_cases(open(lf).read().splitlines()) if os.path.exists(lf) else None)          # (tests: live.txt lists the running cases as 'pid folder' lines)
        cmd = ('date +%s; for f in $(ls -t ' + shlex.quote(self.a.root) + '/*_split.log 2>/dev/null | head -4); do echo "### $f $(stat -c %Y "$f")"; tail -n 400 "$f"; done; '
               'echo "### live"; for p in $(pgrep -f "python -u fea8[.]py"); do echo "$p $(readlink /proc/$p/cwd)"; done')
        out = subprocess.run(['ssh', '-F', self.a.ssh_config, self.a.host, cmd], capture_output=True, text=True, timeout=60).stdout
        res, age, live, base, t = {}, {}, None, None, None
        for line in out.splitlines():
            if t is None and re.match(r'^\d{9,}$', line.strip()): t = int(line); continue
            if line.strip() == '### live': base, live = None, []
            elif line.startswith('### '):
                f, _, mt = line[4:].strip().rpartition(' '); base = os.path.basename(f)[:-10]; res[base] = []
                if t and mt.isdigit(): age[base] = t - int(mt)
            elif live is not None: live.append(line)
            elif base: res[base].append(line)
        return res, age, live_cases(live)

    def result(self, base, kind, i):
        half, suf = HALF[kind]; rel = '%s_%s_%02d/v10/out/fea8_%s%s.json' % (base, kind, i, half, suf)
        try:
            if self.a.local: return json.load(open(os.path.join(self.a.local, rel)))
            out = subprocess.run(['ssh', '-F', self.a.ssh_config, self.a.host, 'cat', shlex.quote(self.a.root + '/' + rel)], capture_output=True, text=True, timeout=120)
            return json.loads(out.stdout) if out.returncode == 0 and out.stdout.strip() else None
        except (OSError, ValueError, subprocess.SubprocessError): return None


def poll(src, state):
    seen = state.setdefault('seen', {}); bases = {}; logs, age, live = src.logs()
    for base, lines in logs.items():
        b = bases.setdefault(base, dict(running={}, done={}, failed={}, last='', age=round(age[base]) if base in age else None)); end = False
        for line in lines:
            if line.startswith('ALL DONE'): end = True
            m = LINE.match(line.strip())
            if not m: continue
            hhmm, what, key, rest = m.groups(); kind, i = ast.literal_eval(key); i = int(i); name = (case_names(kind)[i] if i < len(case_names(kind)) else 'case %d' % i)
            tag = '%s:%s:%d:%s' % (base, kind, i, what); b['last'] = line.strip()
            if what == 'start': b['running']['%s:%d' % (kind, i)] = dict(since=hhmm, case=name)
            else:
                b['running'].pop('%s:%d' % (kind, i), None); rc = int((rest.split() or ['0'])[0]) if rest.split() and re.match(r'-?\d+$', rest.split()[0]) else 0
                (b['done'] if rc == 0 else b['failed'])['%s:%d' % (kind, i)] = dict(at=hhmm, case=name, rc=rc)
            if tag in seen:
                if what == 'done' and isinstance(seen[tag], dict) and '%s:%d' % (kind, i) in b['done']: b['done']['%s:%d' % (kind, i)].update({k: v for k, v in seen[tag].items() if k != 't'})
                continue
            seen[tag] = time.time(); ev = dict(run=kind, index=i, base=base, case=name)
            if what == 'start': W.add_event('server', 'case', 'stress', '%s %02d started: %s' % (kind, i, name), result='running', **ev); continue
            if rc != 0: W.add_event('server', 'case', 'stress', '%s %02d ended with exit %d: %s' % (kind, i, rc, name), result='error', **ev); continue
            r = src.result(base, kind, i); j = judge(r['cases'][0]) if r and r.get('cases') else None
            if j:
                ok, margin, weak = j; b['done']['%s:%d' % (kind, i)].update(result='pass' if ok else 'fail', margin=margin, weak=weak); seen[tag] = dict(t=time.time(), result='pass' if ok else 'fail', margin=margin, weak=weak)
                W.add_event('server', 'case', 'stress', '%s %02d %s, least margin %.2f (%s): %s' % (kind, i, 'passes' if ok else 'FAILS', margin, weak, name), result='pass' if ok else 'fail', margin=margin, parts=[weak], **ev)
            else: W.add_event('server', 'case', 'stress', '%s %02d done: %s (result not judged)' % (kind, i, name), result='done', **ev)
        for k in list(b['running']):                                             # a case that started and never ended, whose fea8.py is gone (or, not knowing the processes:
            kk = k.split(':')                                                    # its queue ended, or its log has not grown for 3 hours) was stopped: it runs no more
            if (live is not None and (base, kk[0], int(kk[1])) not in live) or (live is None and (end or (b['age'] or 0) > 3 * 3600)): b.setdefault('stopped', {})[k] = b['running'].pop(k)
        b['live'] = bool(b['running'])
    for b in bases.values():                                                     # each half's sums, for its marker
        K = b['kinds'] = {}
        for k in HALF:
            dn = {i: v for i, v in b['done'].items() if i.split(':')[0] == k}; fl = [i for i in b['failed'] if i.split(':')[0] == k]; rn = [i for i in b['running'] if i.split(':')[0] == k]
            if not (dn or fl or rn): continue
            js = [v for v in dn.values() if v.get('margin') is not None]; lo = min(js, key=lambda v: v['margin']) if js else None
            K[k] = dict(total=max(len(case_names(k)), len(dn) + len(fl) + len(rn)), running=len(rn), done=len(dn) + len(fl), ok=sum(1 for v in dn.values() if v.get('result') == 'pass'),
                        fail=sum(1 for v in dn.values() if v.get('result') == 'fail'), error=len(fl), least=lo['margin'] if lo else None, weak=lo.get('weak') if lo else None)
    os.makedirs(W.DATA, exist_ok=True); tmp = W.SERVER + '.tmp'
    json.dump(dict(updated=time.time(), source=('local ' + src.a.local) if src.a.local else src.a.host, bases=bases), open(tmp, 'w'), indent=1); os.replace(tmp, W.SERVER)
    st = os.path.join(W.DATA, 'server_watch_seen.json'); json.dump(seen, open(st, 'w'))
    return bases


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0]); ap.add_argument('--interval', type=int, default=60); ap.add_argument('--once', action='store_true')
    ap.add_argument('--ssh-config', default=SSH_CONFIG); ap.add_argument('--host', default=HOST); ap.add_argument('--root', default=ROOT); ap.add_argument('--local', default=''); a = ap.parse_args()
    if not a.local and not (a.host and a.root): sys.exit('server_watch.py: which server? --host and --root, or BOARD_STRESS_HOST and BOARD_STRESS_ROOT in the local settings (v10/work/local_settings.py)')
    if not a.local and not os.path.exists(a.ssh_config): sys.exit('server_watch.py: no ssh config at %s (copy the server\'s Host %s entry there, or set BOARD_SSH_CONFIG)' % (a.ssh_config, a.host))
    src = Source(a); st = os.path.join(W.DATA, 'server_watch_seen.json'); state = dict(seen=json.load(open(st)) if os.path.exists(st) else {})
    while True:
        try:
            bases = poll(src, state)
            print(time.strftime('%H:%M'), ' · '.join('%s: %d running, %d done, %d failed' % (b, len(v['running']), len(v['done']), len(v['failed'])) for b, v in bases.items()) or 'no split logs', flush=True)
        except (OSError, subprocess.SubprocessError, ValueError) as e:
            print(time.strftime('%H:%M'), 'poll failed: %s' % e, flush=True)
        if a.once: return
        time.sleep(max(10, a.interval))


if __name__ == '__main__':
    try: main()
    except KeyboardInterrupt: pass
