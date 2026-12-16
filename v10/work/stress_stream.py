#!/usr/bin/env python3
"""stress_stream.py — a stress run's live progress in the JOB REGISTRY (data/jobs/stress_<run>.json), from ONE ssh stream of the server's split log:
  ssh <host> "tail -n +1 -F <root>/<run>_split.log" (BOARD_STRESS_HOST and BOARD_STRESS_ROOT: local settings). Each start / done line updates the job and that case at once; a finished case is fetched and judged with
  server_watch.py's own rules (imported, not run: the board's python, numpy and scipy, judge it). No polling.
  python v10/work/stress_stream.py <base> <cases> [--for SECONDS] [--owner PID] [--ssh-config FILE] [--host HOST] [--root DIR]
  base: the deployed tree (v10d_base) or the run (v10d). The job: kind stress, tags base, half (the halves seen), parts (each half's FE parts: out/fea8_<half>*.json
  prints), workspace analysis; owner: the waiter (campaign_wait.sh) or the given pid. Ends: every case ended (the job done, exit 0), --for seconds passed (11),
  the owner gone (2), the stream dropped (10: the caller checks the server through AWS, as campaign_wait.sh does)."""
import os, sys, re, ast, json, time, glob, queue, argparse, threading, subprocess, shlex
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as W
import server_watch as SW                                                   # (its line pattern, case names and judging: one rule for both)


def ssh_config(given=''):
    """the stress server's ssh config: --ssh-config, BOARD_SSH_CONFIG, else the first match in BOARD_SSH_CONFIG_SEARCH (its newest file for a pattern; default
    data/net/ssh_config, then data/ssh_config)"""
    c = [given, os.environ.get('BOARD_SSH_CONFIG') or '']
    for p in W.LS.ssh_config_search(W.DATA): c += sorted(glob.glob(p), key=lambda f: -os.path.getmtime(f))[:1] if glob.has_magic(p) else [p]
    return next((f for f in c if f and os.path.isfile(f)), '')


def fe_parts(kind):
    half, suf = SW.HALF.get(kind, ('', ''))
    for f in ('fea8_%s%s.json' % (half, suf), 'fea8_%s.json' % half):
        try: return sorted(json.load(open(os.path.join(W.V10, 'out', f))).get('prints') or {})
        except (OSError, ValueError): continue
    return []


def alive(pid):
    try: os.kill(pid, 0); return True
    except ProcessLookupError: return False
    except OSError: return True


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0]); ap.add_argument('base'); ap.add_argument('cases', type=int); ap.add_argument('--for', dest='secs', type=int, default=0)
    ap.add_argument('--owner', type=int, default=0); ap.add_argument('--ssh-config', default=''); ap.add_argument('--host', default=SW.HOST); ap.add_argument('--root', default=SW.ROOT); a = ap.parse_args()
    run = a.base[:-5] if a.base.endswith('_base') else a.base; tree = a.base if a.base.endswith('_base') else a.base + '_base'; jid = 'stress_' + run
    cfg = ssh_config(a.ssh_config); owner = a.owner or os.getppid()
    if not cfg: print('stress_stream.py: no ssh config for the stress server', file=sys.stderr); return 10
    if not (a.host and a.root): print('stress_stream.py: which server? --host and --root, or BOARD_STRESS_HOST and BOARD_STRESS_ROOT in the local settings', file=sys.stderr); return 10
    old = W.job_load(jid) or {}; cases = dict(old.get('cases') or {})
    W.job_create('Stress run %s' % run, kind='stress', tags=dict(base=run, workspace='analysis'), owner_pid=owner, state='running', id=jid, progress=dict(n=sum(1 for c in cases.values() if c.get('state') != 'running'), N=a.cases),
                 step=old.get('step') or 'stream started', cases=cases)
    src = SW.Source(argparse.Namespace(local='', ssh_config=cfg, host=a.host, root=a.root))
    p = subprocess.Popen(['ssh', '-F', cfg, '-o', 'ServerAliveInterval=30', '-o', 'ServerAliveCountMax=4', '-o', 'ConnectTimeout=20', a.host, 'tail -n +1 -F %s' % shlex.quote('%s/%s_split.log' % (a.root, run))],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, text=True)
    q = queue.Queue(); threading.Thread(target=lambda: [q.put(l) for l in p.stdout] + [q.put(None)], daemon=True).start()
    t_end = time.time() + a.secs if a.secs else 0; halves = {k.split(':')[0] for k in cases if k.split(':')[0] in SW.HALF}
    def record(kind, index, label, when, rc=None):
        key = '%s:%d' % (kind, index)
        result = src.result(tree, kind, index) if rc is None or rc >= 0 else None
        verdict = SW.judge(result['cases'][0]) if result and result.get('cases') else None
        if rc is None and not verdict:
            return False
        done = bool(verdict) or rc == 0
        record = dict(cases.get(key) or {}, state='done' if done else 'failed', case=label, at=when, rc=rc)
        if verdict:
            passed, margin, weak = verdict
            record.update(result='pass' if passed else 'fail', margin=margin, weak=weak)
        cases[key] = record
        return True

    def save(step):
        n = sum(1 for c in cases.values() if c.get('state') != 'running')
        parts = sorted({x for h in halves for x in fe_parts(h)})
        W.job_update(jid, n=n, N=max(a.cases, n), step=step, tags=dict(half=sorted(halves), parts=parts), cases=cases)
        return n

    def end():
        passed = sum(1 for c in cases.values() if c.get('result') == 'pass')
        failed = sum(1 for c in cases.values() if c.get('result') == 'fail')
        errors = sum(1 for c in cases.values() if c.get('state') == 'failed' or not c.get('result'))
        W.job_end(jid, 'failed' if failed or errors else 'done',
                  '%d cases ended: %d pass, %d fail, %d unverified' % (len(cases), passed, failed, errors))
        return 1 if failed or errors else 0

    try:
        while True:
            if t_end and time.time() > t_end: return 11
            if not alive(owner): return 2
            try: line = q.get(timeout=5)
            except queue.Empty: continue
            if line is None: return 10                                      # (the stream dropped: the caller asks AWS)
            line = line.strip()
            if line.startswith('ALL DONE'):
                for key, case in list(cases.items()):
                    if case.get('state') != 'running':
                        continue
                    kind, index = key.split(':')
                    record(kind, int(index), case['case'], time.strftime('%H:%M'))
                if save('the queue ended') >= a.cases:
                    return end()
                continue
            m = SW.LINE.match(line)
            if not m: continue
            hhmm, what, key, rest = m.groups(); kind, i = ast.literal_eval(key); i = int(i); k = '%s:%d' % (kind, i); halves.add(kind)
            names = SW.case_names(kind); name = names[i] if i < len(names) else 'case %d' % i; c = cases.get(k) or {}
            if what == 'start': cases[k] = dict(state='running', since=hhmm, case=name); step = '%s %02d started: %s' % (kind, i, name)
            else:
                rc = int(rest.split()[0]) if rest.split() and re.match(r'-?\d+$', rest.split()[0]) else 0
                if c.get('state') in ('done', 'failed') and c.get('at') == hhmm and c.get('result'): continue          # (already counted in an earlier stream)
                record(kind, i, name, hhmm, rc)
                c = cases[k]
                step = '%s %02d %s: %s' % (kind, i, c.get('result') or ('exit %d' % rc), name)
            if save(step) >= a.cases and not any(x.get('state') == 'running' for x in cases.values()):
                return end()
    finally:
        try: p.terminate()
        except OSError: pass


if __name__ == '__main__':
    sys.exit(main())
