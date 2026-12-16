"""check_quit_stops_agents.py (15 Dec) — quitting the builder stops what it started for its agents, proven on real processes, every leftover looked for
with ps. The server is quit_fake_agent.py's stand-in of serve.py (its start and its close in serve.py's order, without serving: closing.py and
project_queue.py run for real in it), on a scratch data folder; the agents are the same file's fakes (no model: claude and codex are this
check's sleep). serve.py's own part (its handlers, RESTART, the exit by its signal) is not run here: the login guard (control.py) refuses an agent
any program that runs this branch's serve.py (it reaches compute.py's keychain read), so the merge gate's scratch builders cover it.
  1  RESTART (os.execv) keeps every agent and the run; then, its output gone (a closed terminal), SIGTERM: a turn at a safe point (it handed off
     a guide build) and one busy in a tool call stop with 'Stopped: the builder was closed.' and the revisions saved; queued messages stay
     queued; the guide build records 'stopped'; the console, its CLI and a command its shell left in the background end; another builder's
     turn and a process nobody wrote down are left alone; under 6.5 s.
  2  A CAD step holds the project database's write lock (cad_batch.design_step, its whole rebuild) while another turn stops: under 6.5 s,
     both stop with the same words.
  3  The next start runs the queued message; in app mode (BOARD_PARENT_PID) the server closes when its app is gone.
  4  App mode, the server killed -9: a worker at a safe point stops its turn, one inside a tool call ends 2 s later (project_queue.watchdog)
     and the next start stops its turn with the same words; the guide build and the console end themselves.
  5  A signal during the start is held (closing.hold) and closes once the server's handlers are in; under nohup SIGHUP stays ignored.
  6  The write lock held by another program all through the close: still under 6.5 s; the next start stops the turn with the same words."""
import json
import os
from pathlib import Path
import shutil
import signal
import sqlite3
import subprocess
import sys
import tempfile
import time

STUDY = Path(__file__).resolve().parent
WORK = STUDY.parent / 'work'
FAKE = STUDY / 'quit_fake_agent.py'
TMP = Path(tempfile.mkdtemp(prefix='quit-check-'))
DATA = Path(os.environ.get('BOARD_WORK_DATA') or TMP / 'data')
NOTES = TMP / 'notes'
BIN = TMP / 'bin'
CLOSE_LIMIT = 6.5          # (the spec: about 6 s in all; the Mac app SIGKILLs after 8)
for name in ('BOARD_SERVER_PID', 'BOARD_SERVER_RUN', 'BOARD_PARENT_PID'):
    os.environ.pop(name, None)          # (this check is never a job of a running builder)
# (this process never starts an agent: only its stand-in server wakes the queues, with the fakes)
os.environ.update(BOARD_WORK_DATA=str(DATA), BOARD_WORK_EVENTS=str(TMP / 'events.jsonl'), BOARD_GENERATOR_PYTHON='/usr/bin/false', BOARD_QUESTIONS_TIMER='off')
sys.path.insert(0, str(WORK))
import closing  # noqa: E402
import projects as P  # noqa: E402
import project_queue as Q  # noqa: E402

LIVE = []          # every process this check started: ended at the end, whatever happened
SEEN = set()          # every agent process it learned of: none may be left at the end
PROBLEMS = []


def env(**more):
    e = {k: v for k, v in os.environ.items() if k not in ('BOARD_SERVER_PID', 'BOARD_SERVER_RUN', 'BOARD_PARENT_PID')}
    e.update(BOARD_WORK_DATA=str(DATA), BOARD_WORK_EVENTS=str(TMP / 'events.jsonl'), BOARD_GENERATOR_PYTHON=str(FAKE), QUIT_CHECK_FOLDER=str(NOTES),
             PATH=str(BIN) + os.pathsep + os.environ.get('PATH', '/usr/bin:/bin'), BOARD_QUESTIONS_TIMER='off', PYTHONDONTWRITEBYTECODE='1')
    e.update(more)
    return e


def expect(ok, what):
    print(('ok   ' if ok else 'FAIL ') + what, flush=True)
    if not ok:
        PROBLEMS.append(what)
    return ok


def running(pid):
    """the process is there and not a zombie (ps)"""
    for p in LIVE:
        if p.pid == pid:
            p.poll()          # (a child of this check that ended is reaped: never taken for a live one)
    st = subprocess.run(['ps', '-o', 'stat=', '-p', str(pid)], capture_output=True, text=True).stdout.strip()
    return bool(st) and not st.startswith('Z')


def left(pids):
    return [p for p in pids if p and running(p)]


def until(test, timeout, step=0.1):
    t = time.time()
    while time.time() - t < timeout:
        got = test()
        if got:
            return got
        time.sleep(step)
    return test()


def note(name):
    try:
        return json.loads((NOTES / name).read_text())
    except (OSError, ValueError):
        return None


def message(mid):
    with P.database() as db:
        row = db.execute('SELECT state,reply,worker_pid FROM project_message WHERE id=?', (mid,)).fetchone()
    return dict(row) if row else {}


def enqueue(pid, text, nonce):
    with P.database() as db:
        return Q.enqueue(db, pid, text, nonce)[0]


def stopped_closed(mid, saved):
    m = message(mid)
    return m.get('state') == 'stopped' and (m.get('reply') or '').startswith(Q.CLOSED) and saved in (m.get('reply') or ''), m


def terminal_signals():
    """(16 Dec) the stand-in starts as a terminal starts a program, Ctrl-C at its default: the merge gate runs this check in the background,
    where SIGINT comes ignored, and the server keeps a signal it was started to ignore (nohup's way), so 5b's SIGINT found nothing to close"""
    signal.signal(signal.SIGINT, signal.SIG_DFL)


class Server:
    """quit_fake_agent.py's stand-in of serve.py (its start and its close, in serve.py's order) on the scratch data"""
    def __init__(self, how='normal', app=None, nohup=False):
        e = env(**({'BOARD_PARENT_PID': str(app)} if app else {}))
        if nohup:
            self.p = subprocess.Popen(['nohup', sys.executable, str(FAKE), 'server', str(NOTES), how], env=e, stdin=subprocess.DEVNULL,
                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT, preexec_fn=terminal_signals)
        else:
            self.p = subprocess.Popen([sys.executable, str(FAKE), 'server', str(NOTES), how], env=e, stdin=subprocess.DEVNULL,
                                      stdout=subprocess.PIPE, stderr=subprocess.STDOUT, preexec_fn=terminal_signals)
        LIVE.append(self.p)

    def starts(self):
        try:
            return (NOTES / ('starts-%d.txt' % self.p.pid)).read_text().split()
        except OSError:
            return []

    def up(self, count=1, timeout=60):
        until(lambda: len(self.starts()) >= count or self.p.poll() is not None, timeout)
        return len(self.starts()) >= count

    def close(self, sig, timeout=20):
        """sig, then the seconds until the process ended (None: still there)"""
        t = time.monotonic()
        os.kill(self.p.pid, sig)
        return self.gone(t, timeout)

    def gone(self, t, timeout=20):
        try:
            self.p.wait(timeout)
        except subprocess.TimeoutExpired:
            return None
        return time.monotonic() - t

    def closed(self):
        return note('closed-%d.json' % self.p.pid) or {}

    def output(self):
        if not self.p.stdout or self.p.stdout.closed:
            return ''
        return self.p.stdout.read().decode('utf-8', 'replace') if self.p.poll() is not None else ''


def turn(mid, timeout=60):
    """the fake turn's own note: {worker, kids} once it runs"""
    t = until(lambda: note('turn-%d.json' % mid), timeout)
    if t:
        SEEN.update([t['worker']] + t['kids'])
    return t


def console(server, run, app=None):
    """the board's console, started and written down as serve.py's console_start does (in the server's run)"""
    more = dict(BOARD_SERVER_PID=str(server), BOARD_SERVER_RUN=run, **({'BOARD_PARENT_PID': str(app)} if app else {}))
    p = subprocess.Popen([sys.executable, str(FAKE), 'console', str(NOTES)], env=env(**more), start_new_session=True, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    LIVE.append(p)
    os.environ.update(BOARD_SERVER_PID=str(server), BOARD_SERVER_RUN=run)
    try:
        closing.own(p, 'console')
    finally:
        os.environ.pop('BOARD_SERVER_PID', None)
        os.environ.pop('BOARD_SERVER_RUN', None)
    c = until(lambda: note('console-%d.json' % p.pid), 30)
    if c:
        SEEN.update([c['console'], c['cli'], c['stray']])
    return c


def entry(pid):
    try:
        return json.loads((DATA / 'procs' / ('%d.json' % pid)).read_text())
    except (OSError, ValueError):
        return None


def projects(*names):
    with P.database() as db:
        return [P.create(db, name) for name in names]


def quit_with_agents():
    """1: RESTART keeps everything; its output gone, SIGTERM ends what the run started and leaves the rest"""
    print('-- 1: RESTART keeps the agents; the output gone, SIGTERM ends them', flush=True)
    A, B, D = projects('Safe point project', 'Busy project', 'Another builder project')
    other = subprocess.Popen([sys.executable, str(FAKE), 'other', D], env=env(), start_new_session=True, stdin=subprocess.DEVNULL,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    nobody = subprocess.Popen(['sleep', '600'], start_new_session=True)
    LIVE.extend([other, nobody])
    until(lambda: note('other-%d.json' % other.pid), 30)
    m1 = enqueue(A, 'A turn at a safe point that hands off a guide build', 'quit-check-m1-0001')
    m2 = enqueue(A, 'Quick, the one after the close', 'quit-check-m2-0001')
    m3 = enqueue(B, 'A busy tool call', 'quit-check-m3-0001')
    m5 = enqueue(D, 'Another builder runs this one', 'quit-check-m5-0001')
    with P.database() as db:
        db.execute("UPDATE project_message SET state='pending',worker_pid=? WHERE id=?", (other.pid, m5))
    s = Server('restart')
    if not expect(s.up(), 'the server started'):
        return None
    t1, t3 = turn(m1), turn(m3)
    if not expect(t1 and t3, 'two turns run: one at a safe point, one busy in a tool call'):
        return None
    run = s.starts()[0]
    con = console(s.p.pid, run)
    expect(con is not None, 'the console runs, with its CLI and a background command of its shell')
    guide = t1['kids'][2]
    agents = [t1['worker'], t3['worker']] + t1['kids'] + t3['kids'] + ([con['console'], con['cli'], con['stray']] if con else [])
    expect(s.up(count=2) and s.starts() == [run, run], 'RESTART: the same process (%d) runs again, in the same run %s' % (s.p.pid, s.starts()))
    time.sleep(0.5)
    expect(not [p for p in agents if not running(p)], 'after the RESTART every agent still runs')
    expect(all(message(m)['state'] == 'pending' for m in (m1, m3)) and message(m2)['state'] == 'queued', 'after the RESTART the turns still run')
    expect(all((entry(p) or {}).get('run') == run for p in (t1['worker'], t3['worker'])), 'after the RESTART they are still written down in its run')
    s.p.stdout.close()          # (its terminal closed: every print of the server now raises)
    took = s.close(signal.SIGTERM)
    expect(took is not None and took < CLOSE_LIMIT, 'SIGTERM: the close took %s s (under %.1f)' % (took and round(took, 2), CLOSE_LIMIT))
    expect(s.p.returncode == -signal.SIGTERM, 'the server ended by its signal (%s)' % s.p.returncode)
    expect(s.closed().get('why') == 'SIGTERM', 'its close went to its end with its output gone (%s)' % s.closed())
    expect(not left(agents), 'nothing it started is left (ps): %s' % left(agents))
    ok, m = stopped_closed(m1, 'r1')
    expect(ok, 'the turn at a safe point: %s' % m)
    ok, m = stopped_closed(m3, 'Nothing was saved')
    expect(ok, 'the busy turn: %s' % m)
    expect(message(m2).get('state') == 'queued', 'the queued message stays queued')
    expect((NOTES / ('guide-%d.stopped' % guide)).exists(), 'the guide build recorded its stop')
    jobs = [json.loads((Q.jobs_dir(pid) / ('chat-%d.json' % mid)).read_text()) for pid, mid in ((A, m1), (B, m3))]
    expect(all(j.get('state') == 'done' and j.get('result') == Q.STOP_TASK['closed'] for j in jobs),
           'the turns\' tasks: %s' % [(j.get('state'), j.get('result')) for j in jobs])
    expect(not any(Q.stop_path(pid).exists() for pid in (A, B)), 'no stop request left')
    expect(message(m5).get('state') == 'pending' and running(other.pid), 'another builder\'s turn and worker are left alone')
    expect(running(nobody.pid), 'a process nobody wrote down is left alone')
    for p in (other, nobody):
        p.kill()
        p.wait()
    with P.database() as db:          # (that other builder is gone now: its turn ends, so no later start wakes its project)
        db.execute("UPDATE project_message SET state='error',worker_pid=NULL WHERE id=?", (m5,))
    return A, m2


def cad_step_locks():
    """2: a CAD step holds the project database's write lock while the close stops another turn, whose own last write waits on that lock"""
    print('-- 2: a CAD step holds the write lock during the close', flush=True)
    C, E = projects('Locking project', 'Waiting project')
    m4 = enqueue(C, 'A busy CAD step that holds the lock', 'quit-check-m4-0001')
    m11 = enqueue(E, 'A turn at a safe point while the lock is held', 'quit-check-m11-001')
    s = Server()
    if not expect(s.up(), 'the server started'):
        return
    t4, t11 = turn(m4), turn(m11)
    if not expect(t4 and t11, 'a CAD step and a turn at a safe point run'):
        return
    (NOTES / 'lock-go').write_text('')
    if not expect(until(lambda: (NOTES / ('locked-%d' % m4)).exists(), 20), 'the CAD step holds the write lock'):
        return
    agents = [t4['worker'], t11['worker']] + t4['kids'] + t11['kids']
    took = s.close(signal.SIGTERM)
    expect(took is not None and took < CLOSE_LIMIT, 'SIGTERM with the lock held by a CAD step: the close took %s s (under %.1f)' % (
        took and round(took, 2), CLOSE_LIMIT))
    expect(not left(agents), 'nothing it started is left (ps): %s' % left(agents))
    ok, m = stopped_closed(m4, 'Nothing was saved')
    expect(ok, 'the turn that held the write lock: %s' % m)
    ok, m = stopped_closed(m11, 'r1')
    expect(ok, 'the turn that waited on it: %s' % m)


def next_start_app_gone(A, m2):
    """3: the next start runs the queued message; in app mode the server closes when its app is gone"""
    print('-- 3: the next start; app mode, the app gone', flush=True)
    m6 = enqueue(A, 'A turn at a safe point with a guide build, its app gone', 'quit-check-m6-0001')          # (after m2, in the same queue)
    app = subprocess.Popen(['sleep', '600'])
    LIVE.append(app)
    s = Server(app=app.pid)
    if not expect(s.up(), 'the server started in app mode'):
        return
    done = until(lambda: message(m2).get('state') == 'done', 60)
    expect(done and message(m2).get('reply') == 'Checked.', 'the queued message ran at the next start: %s' % message(m2))
    t6 = turn(m6)
    if not expect(t6, 'a turn runs'):
        return
    agents = [t6['worker']] + t6['kids']
    t = time.monotonic()
    app.kill()
    app.wait()
    took = s.gone(t)
    expect(took is not None and took < CLOSE_LIMIT + 1, 'its app gone: the server closed after %s s' % (took and round(took, 2)))
    expect(s.p.returncode == 0 and s.closed().get('why') == 'its app is gone', 'app mode: it closed because its app is gone, exit 0 (%s, %s)' % (
        s.p.returncode, s.closed()))
    expect(not left(agents), 'nothing it started is left (ps): %s' % left(agents))
    ok, m = stopped_closed(m6, 'r1')
    expect(ok, 'the turn: %s' % m)


def app_kill9():
    """4: app mode, the server killed -9: its worker stops its turn, the guide build and the console end themselves"""
    print('-- 4: app mode, the server killed -9', flush=True)
    A, F = projects('Killed server project', 'Killed server busy project')
    app = subprocess.Popen(['sleep', '600'])
    LIVE.append(app)
    m7 = enqueue(A, 'A turn at a safe point with a guide build, its server killed', 'quit-check-m7-0001')
    m12 = enqueue(F, 'A busy tool call, its server killed', 'quit-check-m12-001')
    s = Server(app=app.pid)
    if not expect(s.up(), 'the server started in app mode'):
        return
    t7, t12 = turn(m7), turn(m12)
    if not expect(t7 and t12, 'a turn at a safe point and one busy in a tool call run'):
        return
    con = console(s.p.pid, s.starts()[0], app=app.pid)
    agents = [t7['worker'], t12['worker']] + t7['kids'] + t12['kids'] + ([con['console'], con['cli'], con['stray']] if con else [])
    t = time.monotonic()
    s.p.kill()
    s.p.wait()
    gone = until(lambda: not left(agents), 10, 0.2)
    expect(gone, 'its agents ended themselves after %.1f s: %s' % (time.monotonic() - t, left(agents)))
    ok = until(lambda: stopped_closed(m7, 'r1')[0], 10)
    expect(ok, 'the turn at a safe point stopped itself with the closed reply: %s' % stopped_closed(m7, 'r1')[1])
    expect((NOTES / ('guide-%d.stopped' % t7['kids'][2])).exists(), 'the guide build recorded its stop')
    expect(message(m12).get('state') == 'pending' and Q.stop_why(F, m12) == 'closed', 'the busy turn waits with its stop request: %s' % message(m12))
    app.kill()
    app.wait()
    s = Server()
    if not expect(s.up(), 'the next start'):
        return
    ok = until(lambda: stopped_closed(m12, 'Nothing was saved')[0], 30)
    expect(ok, 'the next start stopped the busy turn with the same words: %s' % stopped_closed(m12, 'Nothing was saved')[1])
    took = s.close(signal.SIGTERM)
    expect(took is not None and took < CLOSE_LIMIT, 'and it closes (%s s)' % (took and round(took, 2)))


def signal_in_the_start():
    """5: a signal during the start is held, then closes; under nohup SIGHUP stays ignored"""
    print('-- 5: a signal during the start', flush=True)
    A, = projects('Signal in the start project')
    m8 = enqueue(A, 'A turn at a safe point, a signal in the start', 'quit-check-m8-0001')
    s = Server('slow')
    if not expect(s.up(timeout=60), 'the server woke its queues'):
        return
    workers = [e['pid'] for e in closing.entries() if e.get('kind') == 'chat' and e.get('project') == A]          # (written down as they woke)
    SEEN.update(workers)
    took = s.close(signal.SIGTERM)
    expect(took is not None and took < CLOSE_LIMIT + 1.5 and s.p.returncode == -signal.SIGTERM,
           'SIGTERM in the start: it closed after the start (%s s, %s)' % (took and round(took, 2), s.p.returncode))
    expect(s.closed().get('held') == ['SIGTERM'], 'the signal was held, then closed it: %s' % s.closed())
    t8 = note('turn-%d.json' % m8)
    agents = workers + ([t8['worker']] + t8['kids'] if t8 else [])
    expect(workers, 'the start had woken a worker: %s' % workers)
    expect(not left(agents), 'nothing it started is left (ps): %s' % left(agents))
    m = message(m8)
    expect(m.get('state') == 'queued' or stopped_closed(m8, 'r1')[0] or stopped_closed(m8, 'Nothing was saved')[0], 'the turn: %s' % m)
    with P.database() as db:          # (nothing for the next start of this check to wake)
        db.execute("UPDATE project_message SET state='error' WHERE id=? AND state='queued'", (m8,))
    print('-- 5b: under nohup', flush=True)
    s = Server('slow', nohup=True)
    if not expect(s.up(timeout=60), 'the server woke its queues'):
        return
    os.kill(s.p.pid, signal.SIGHUP)
    time.sleep(2.5)
    marker = DATA / 'procs' / ('closing-%s.json' % s.starts()[0])
    expect(s.p.poll() is None and not marker.exists(), 'SIGHUP under nohup, in and after the start: ignored')
    took = s.close(signal.SIGINT)
    expect(took is not None and took < CLOSE_LIMIT and s.p.returncode == -signal.SIGINT, 'SIGINT closes it (%s s, %s)' % (took and round(took, 2), s.p.returncode))


def locked():
    """6: another program holds the write lock all through the close: still in time; the next start stops the turn with the same words"""
    print('-- 6: the database locked by another program', flush=True)
    B, = projects('Locked database project')
    m10 = enqueue(B, 'A busy tool call while another program holds the database', 'quit-check-m10-001')
    s = Server()
    if not expect(s.up(), 'the server started'):
        return
    t10 = turn(m10)
    if not expect(t10, 'the turn runs'):
        return
    agents = [t10['worker']] + t10['kids']
    holder = sqlite3.connect(str(P.ROOT / 'index.sqlite'), timeout=10)
    holder.execute('BEGIN IMMEDIATE')
    try:
        took = s.close(signal.SIGHUP)
    finally:
        holder.rollback()
        holder.close()
    expect(took is not None and took < CLOSE_LIMIT, 'SIGHUP with the lock held: the close took %s s' % (took and round(took, 2)))
    expect(s.p.returncode == -signal.SIGHUP, 'it ended by its signal (%s)' % s.p.returncode)
    expect(not left(agents), 'nothing it started is left (ps): %s' % left(agents))
    expect(message(m10).get('state') == 'pending' and Q.stop_why(B, m10) == 'closed', 'the turn waits with its stop request: %s' % message(m10))
    s = Server()
    if not expect(s.up(), 'the next start'):
        return
    ok = until(lambda: stopped_closed(m10, 'Nothing was saved')[0], 30)
    expect(ok, 'the next start stopped it with the same words: %s' % stopped_closed(m10, 'Nothing was saved')[1])
    took = s.close(signal.SIGTERM)
    expect(took is not None and took < CLOSE_LIMIT, 'and it closes (%s s)' % (took and round(took, 2)))


def sweep():
    """whatever this check started ends; a process of its fakes still running anywhere is a failure"""
    for p in LIVE:
        if p.poll() is None:
            try:
                p.kill()
                p.wait(5)
            except (OSError, subprocess.TimeoutExpired):
                pass
    out = subprocess.run(['ps', '-A', '-ww', '-o', 'pid=,command='], capture_output=True, text=True).stdout
    found = []
    for line in out.splitlines():
        f = line.split(None, 1)
        if len(f) == 2 and f[0].isdigit() and int(f[0]) != os.getpid() and (str(FAKE) in f[1] or str(TMP) in f[1]):
            found.append((int(f[0]), f[1][:100]))
    found += [(pid, 'an agent process of this check') for pid in sorted(SEEN) if running(pid) and pid not in [x[0] for x in found]]
    for pid, _ in found:
        try:
            os.kill(pid, signal.SIGKILL)
        except OSError:
            pass
    return found


def main():
    if (DATA / 'projects' / 'index.sqlite').exists():
        sys.exit('check_quit_stops_agents: %s holds a builder already: the check needs a data folder of its own' % DATA)
    NOTES.mkdir(parents=True)
    BIN.mkdir()
    sleep = os.path.realpath(shutil.which('sleep') or '/bin/sleep')
    for name in ('claude', 'codex'):          # (the model's CLIs: this check's sleep, never a real one)
        (BIN / name).symlink_to(sleep)
    P.initialize()
    t0 = time.time()
    try:
        first = quit_with_agents()
        if first:
            next_start_app_gone(*first)
        for scenario in (cad_step_locks, app_kill9, signal_in_the_start, locked):
            before = len(PROBLEMS)
            scenario()
            if len(PROBLEMS) > before:
                sweep()          # (a scenario that failed leaves nothing for the next one to trip on)
    finally:
        found = sweep()
    expect(not found, 'no process of this check is left anywhere (ps): %s' % found)
    shutil.rmtree(TMP, ignore_errors=True)
    print('%s: %d problem%s in %.0f s' % ('FAIL' if PROBLEMS else 'PASS', len(PROBLEMS), '' if len(PROBLEMS) == 1 else 's', time.time() - t0))
    return 1 if PROBLEMS else 0


if __name__ == '__main__':
    raise SystemExit(main())
