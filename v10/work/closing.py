"""closing.py (15 Dec) — when the builder closes, what it started for its agents and jobs ends with it.

Quitting the builder (the Mac app too) stops its agents.

  serve.py names its run to every process below it (started(): BOARD_SERVER_PID, its pid, and BOARD_SERVER_RUN, new at each start and kept
  through a RESTART, which is os.execv: the same process). Both are inherited, also through a process that ended since (a guide build that
  a CAD helper started, a worker that a question timer woke).
  own(proc, kind): a process started in its own session (start_new_session: so it outlives a RESTART) is written down by whoever started it:
  <data>/procs/<pid>.json {pid, kind, project, server, run, t}. The kinds: chat (a project's agent), console (the board's agent), brief (a
  brief preparation), guide (an assembly guide build), timer (a question deadline), pdf (a board PDF build), approval (an approved quote).
  mark() then end(): the server's close. Nothing of the run starts any more (closing(): wake() starts no worker, a worker takes no turn, own()
  ends a start that raced the close). A chat worker ends its own turn (project_queue: a STOP marked 'closed') and the console its CLI (its
  SIGTERM): they get `grace` s; every other job gets SIGTERM with its group at once. Then SIGTERM to the group of whatever is left and, `term`
  s later, SIGKILL. What each one started in a session of its own (the Codex CLI, a quote's Chrome) is found from it (ps) and ends with it,
  and so does the rest of its group (a command its shell put in the background).
  App mode (the Mac app sets BOARD_PARENT_PID): serve.py closes when that process is gone (watch_parent); a worker ends its turn when its
  server is gone (server_gone(): a kill -9 left no close), and the other jobs end themselves (follow()). Without BOARD_PARENT_PID nothing
  watches a parent: under launchd or nohup the parent pid is 1 by design, never a sign that anything is gone.
  (15 Dec review) From started() on, a close signal that comes before serve.py's own handlers are in is held (hold()); from mark() on, the
  server's prints never raise (quiet()).
Local processes only: a stress run on a server (compute.py) is never touched here. POSIX (macOS and Linux): ps, process groups, signals."""
import json
import os
from pathlib import Path
import secrets
import signal
import subprocess
import sys
import threading
import time

KINDS = ('chat', 'console', 'brief', 'guide', 'timer', 'pdf', 'approval')
GRACEFUL = ('chat', 'console')          # (they end their own turn or CLI first; every other job is ended at once)
ENDED = {}          # (end()) the processes this run wrote down that its close ended: {pid: kind} (project_queue.end_closed reads the chat workers)
HELD = []          # (hold()) the close signal that came during serve.py's start


def server():
    """the pid of the serve.py run above this process, or None"""
    try:
        pid = int(os.environ.get('BOARD_SERVER_PID') or 0)
    except ValueError:
        return None
    return pid if pid > 1 else None


def run():
    """the name of that run (new at each start of serve.py, kept through its RESTART), or None"""
    name = os.environ.get('BOARD_SERVER_RUN') or ''
    return name if name.isalnum() and len(name) <= 40 else None


def app_mode():
    """the Mac app started the server (BOARD_PARENT_PID, inherited by everything below it)"""
    return bool(os.environ.get('BOARD_PARENT_PID'))


def folder():
    import common as W
    return Path(W.DATA) / 'procs'


def say(*words):
    """a line on this process's output that never raises (15 Dec review): when that output is gone (the app's pipe closed, a terminal window
    closed: SIGHUP, then its tty refuses writes) print raises, and the close must go on"""
    try:
        print(*words, flush=True)
    except (OSError, ValueError):
        pass


class Quiet:
    """(15 Dec review) an output whose writes and flushes never raise: what they could not write is dropped"""
    def __init__(self, stream):
        self.stream = stream

    def write(self, text):
        try:
            return self.stream.write(text)
        except (OSError, ValueError):
            return len(text)

    def flush(self):
        try:
            self.stream.flush()
        except (OSError, ValueError):
            pass

    def __getattr__(self, name):
        return getattr(self.stream, name)


def quiet():
    """(mark(): the close's first step) from here on no print of this process raises, so no step of the close stops at its own line (serve.py
    prints what each step did; a print to a closed terminal or a gone app's pipe raised and ended the close before its end())"""
    for name in ('stdout', 'stderr'):
        stream = getattr(sys, name, None)
        if stream is not None and not isinstance(stream, Quiet):
            setattr(sys, name, Quiet(stream))


def there(pid):
    """kill -0: a process with this pid exists (a zombie too)"""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def alive(pid):
    """is the process there? A zombie (it ended, its parent has not reaped it yet) is not"""
    try:
        pid = int(pid)
    except (TypeError, ValueError):
        return False
    if pid <= 0:
        return False
    if pid == os.getpid():
        return True
    if not there(pid):
        return False
    try:
        stat = subprocess.run(['ps', '-o', 'stat=', '-p', str(pid)], capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return True          # (no ps: kill -0 said it is there)
    if stat:
        return not stat.startswith('Z')
    # (15 Dec) no answer from ps: the process ended between the two looks, or this ps has no -o stat (a small Linux). kill -0 again tells which:
    # a gone process is never taken for a live one (its turn is then stopped), and a live one never for a gone one (app mode would close at once)
    return there(pid)


def seconds(etime):
    """ps's elapsed time, [[dd-]hh:]mm:ss, in seconds"""
    days, _, clock = etime.rpartition('-')
    total = 0
    for part in clock.split(':'):
        total = total * 60 + int(part)
    return total + (int(days) * 86400 if days else 0)


def processes():
    """{pid: {ppid, pgid, start, zombie, command}} of every process now (ps, on macOS and Linux); {} when ps cannot run"""
    try:
        out = subprocess.run(['ps', '-A', '-ww', '-o', 'pid=,ppid=,pgid=,etime=,stat=,command='], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return {}
    now, table = time.time(), {}
    for line in out.splitlines():
        f = line.split(None, 5)
        if len(f) < 5:
            continue
        try:
            table[int(f[0])] = dict(ppid=int(f[1]), pgid=int(f[2]), start=now - seconds(f[3]), zombie=f[4].startswith('Z'),
                                    command=f[5] if len(f) > 5 else '')
        except ValueError:
            continue
    return table


def children(table):
    below = {}
    for pid, p in table.items():
        below.setdefault(p['ppid'], []).append(pid)
    return below


def hit(pid, sig, group=True, pgid=None):
    """sig to a process, or to its whole group when it leads one (it was started in its own session); never to this process, its group or
    its parent (the Mac app, a terminal)"""
    if pid <= 1 or pid in (os.getpid(), os.getppid()):
        return
    try:
        lead = (os.getpgid(pid) if pgid is None else pgid) == pid
        if group and lead and pid != os.getpgrp():
            os.killpg(pid, sig)
        else:
            os.kill(pid, sig)
    except OSError:
        pass          # (ended meanwhile)


def entries():
    """what is written down in this data folder, every run's"""
    out = []
    try:
        names = os.listdir(folder())
    except OSError:
        return out
    for name in names:
        if name.endswith('.json') and name[:-5].isdigit():
            try:
                entry = json.loads((folder() / name).read_text())
            except (OSError, ValueError):
                continue
            if isinstance(entry, dict) and entry.get('pid') == int(name[:-5]):
                out.append(entry)
    return out


def prune():
    """the entries of processes that ended go"""
    for entry in entries():
        try:
            os.kill(entry['pid'], 0)
        except ProcessLookupError:
            (folder() / ('%d.json' % entry['pid'])).unlink(missing_ok=True)
        except OSError:
            pass


def ours(pid):
    """was this process written down by this run?"""
    try:
        entry = json.loads((folder() / ('%d.json' % int(pid))).read_text())
    except (OSError, ValueError, TypeError):
        return False
    return bool(run()) and isinstance(entry, dict) and entry.get('run') == run()


def own(proc, kind, project=None):
    """(whoever started a process in its own session, right after it) written down for the close of the run above it; a start that raced
    the close is ended at once. -> proc"""
    pid = getattr(proc, 'pid', proc)
    if not run() or not isinstance(pid, int):
        return proc          # (no builder above this process: a check, a command run by hand)
    entry = dict(pid=pid, kind=kind, project=project, server=server(), run=run(), t=round(time.time(), 2))
    try:
        folder().mkdir(parents=True, exist_ok=True)
        temp = folder() / ('.%d.tmp' % pid)
        temp.write_text(json.dumps(entry))
        temp.replace(folder() / ('%d.json' % pid))
        prune()
    except OSError:
        pass
    if closing():
        hit(pid, signal.SIGTERM)
    return proc


def marker():
    return folder() / ('closing-%s.json' % run())


def mark():
    """(serve.py, as its close begins) nothing of this run starts any more, and from here on this process's prints never raise (quiet). Never
    raises: without its marker the close still ends what runs"""
    try:
        quiet()
    except Exception:
        pass
    if run():
        try:
            folder().mkdir(parents=True, exist_ok=True)
            marker().write_text(json.dumps(dict(server=os.getpid(), run=run(), t=round(time.time(), 1))))
        except Exception as exc:
            say('close: its marker: %s' % exc)


def server_gone():
    """(app mode) the server above this process is gone: a kill -9, so it could not close"""
    pid = server()
    if not (app_mode() and pid and pid != os.getpid()):
        return False
    return os.getppid() != pid and not alive(pid)          # (started by the server itself: there while it is the parent, no ps every second)


def closing():
    """is the builder above this process closing, or (app mode) gone? Then nothing new starts: no worker, no turn, no job"""
    if not run():
        return False
    try:
        if marker().exists():
            return True
    except OSError:
        pass
    return server_gone()


def started():
    """(serve.py, at its start) the run's name for everything it starts (a RESTART keeps both: os.execv, the same process, the same run);
    a finished close's marker and the entries of ended processes go"""
    me = str(os.getpid())
    if os.environ.get('BOARD_SERVER_PID') != me or not run():
        os.environ['BOARD_SERVER_RUN'] = secrets.token_hex(8)
    os.environ['BOARD_SERVER_PID'] = me
    try:
        for old in folder().glob('closing-*.json'):
            try:
                m = json.loads(old.read_text())
            except (OSError, ValueError):
                m = {}
            if not isinstance(m, dict) or m.get('run') == run() or not alive(m.get('server')):
                old.unlink(missing_ok=True)
    except OSError:
        pass
    prune()
    hold()


def hold():
    """(serve.py's start, from started() on, until its own handlers are in: close_on) a close signal (SIGTERM, SIGINT, SIGHUP) is not lost: the
    run's marker is written at once, so nothing new starts (wake() starts no worker, a running turn stops at its next safe point), and the signal is
    sent again the moment serve.py's own handler for it is in, which closes as always. (15 Dec review: a signal in that window, also right after a
    RESTART, ended the server with no close, and outside app mode the agents it had woken ran on.) A signal it was started to ignore stays ignored"""
    if threading.current_thread() is not threading.main_thread():
        return

    def held(sig, frame):
        if HELD:
            return
        HELD.append(sig)
        mark()
        threading.Thread(target=again, args=(sig,), name='close-held', daemon=True).start()

    def again(sig):
        while signal.getsignal(sig) is held:
            time.sleep(0.05)
        os.kill(os.getpid(), sig)
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        if signal.getsignal(sig) != signal.SIG_IGN:
            signal.signal(sig, held)


def end(grace=3.0, term=1.0, busy=None):
    """(serve.py's close, after mark()) every process this run wrote down ends, with what it started (ps: also below one that started in its
    own session). The chat workers and the console end their own work first (`grace` s); every other job gets SIGTERM with its group at
    once; then SIGTERM to the group of whatever is left and, `term` s later, SIGKILL. busy(): something else still ending (a stress run on
    this computer). About 4.5 s at most. -> {ended: [pids], left: [pids still there], seconds}"""
    t0, me, known = time.monotonic(), os.getpid(), {}

    def same(pid, table):
        k, p = known[pid], table.get(pid)
        return bool(p) and not p['zombie'] and (k['start'] is None or abs(p['start'] - k['start']) < 3)

    def look():
        table = processes()
        for entry in entries():
            pid = entry['pid']
            if entry.get('run') != run() or pid in known:
                continue
            if not table:          # (no ps: the entries alone, each the leader of its group)
                known[pid] = dict(kind=entry.get('kind'), pgid=pid, start=None)
                continue
            p = table.get(pid)
            if p and not p['zombie'] and p['start'] <= float(entry.get('t') or 0) + 2:          # (the same process, not a later one with its pid)
                known[pid] = dict(kind=entry.get('kind'), pgid=p['pgid'], start=p['start'])
        below = children(table)
        for top in [pid for pid in known if pid in table]:
            stack = list(below.get(top, []))
            while stack:
                q = stack.pop()
                if q in known or q == me:
                    continue
                known[q] = dict(kind=known[top]['kind'], pgid=table[q]['pgid'], start=table[q]['start'], child=True)
                stack.extend(below.get(q, []))
        # (15 Dec review) the rest of each written-down group: a command an agent's shell put in the background stays in that group when the shell
        # ends, below nothing known any more (launchd took it). Its group is this run's while a process of it seen here is still there: only then
        # can its id not have been taken again. Such a stray is ended at once, as a job
        groups = {pid for pid, k in known.items() if not k.get('child') and k['pgid'] == pid and pid != os.getpgrp()}
        there_now = {table[q]['pgid'] for q in known if table.get(q, {}).get('pgid') in groups and same(q, table)}
        for q, p in table.items():
            if p['pgid'] in there_now and q not in known and q not in (me, os.getppid()) and not p['zombie']:
                known[q] = dict(kind='stray', pgid=p['pgid'], start=p['start'], child=True)
        return table

    def live(table):
        if not table:
            return [pid for pid in known if alive(pid)]
        return [pid for pid, k in known.items() if pid in table and not table[pid]['zombie'] and
                (k['start'] is None or abs(table[pid]['start'] - k['start']) < 3)]

    def send(pids, sig, group=True):
        for pid in pids:
            hit(pid, sig, group, known[pid]['pgid'])

    table = look()
    now = live(table)
    told = {pid for pid in now if known[pid]['kind'] not in GRACEFUL}
    send(told, signal.SIGTERM)                                       # the jobs: at once, each with its group
    soft = [pid for pid in now if known[pid]['kind'] == 'console' and not known[pid].get('child')]
    send(soft, signal.SIGTERM, group=False)                         # the console: it ends its CLI itself
    while time.monotonic() - t0 < grace:
        time.sleep(0.25)
        table = look()
        now = live(table)
        late = [pid for pid in now if pid not in told and known[pid]['kind'] not in GRACEFUL]
        send(late, signal.SIGTERM)                                  # (a job written down after the first look)
        told.update(late)
        if not now and not (busy and busy()):
            break
    now = live(look())
    send(now, signal.SIGTERM)                                       # whatever is left: its whole group
    t1 = time.monotonic()
    while now and time.monotonic() - t1 < term:
        time.sleep(0.2)
        now = live(look())
    send(now, signal.SIGKILL)
    t2 = time.monotonic()
    while now and time.monotonic() - t2 < 0.5:
        time.sleep(0.1)
        now = live(look())
    prune()
    ended = sorted(set(known) - set(now))
    ENDED.update({pid: known[pid]['kind'] for pid in ended if not known[pid].get('child')})
    return dict(ended=ended, left=now, seconds=round(time.monotonic() - t0, 1))


def end_tree(pid, sig=signal.SIGKILL):
    """a process and every process below it, each by its own pid (they may share this server's group): a stress case on this computer and the
    solver it started"""
    below, out, i = children(processes()), [pid], 0
    while i < len(out):
        out.extend(below.get(out[i], []))
        i += 1
    for p in reversed(out):
        if p > 1 and p != os.getpid():
            try:
                os.kill(p, sig)
            except OSError:
                pass


def follow():
    """(app mode; a job the server started in the background, at its start) a thread that ends this process, with its group, when the
    server above it is gone (a kill -9: it could not close). -> the thread, or None"""
    pid = server()
    if not (app_mode() and pid and pid != os.getpid()):
        return None

    def watch():
        while os.getppid() == pid or alive(pid):          # (started by the server itself: reparented the moment it ends, no ps every second)
            time.sleep(1)
        table = processes()
        below, stack = children(table), list(children(table).get(os.getpid(), []))
        while stack:          # (what it started in a session of its own first: a quote's Chrome, the Codex CLI)
            q = stack.pop()
            hit(q, signal.SIGTERM, True, table[q]['pgid'])
            stack.extend(below.get(q, []))
        if os.getpgrp() == os.getpid():
            os.killpg(os.getpid(), signal.SIGTERM)
        else:
            os.kill(os.getpid(), signal.SIGTERM)
    thread = threading.Thread(target=watch, name='follow-server', daemon=True)
    thread.start()
    return thread


def on_close(record):
    """(a job, in its main thread) record() runs when the close ends it (SIGTERM), then it ends"""
    def ended(sig, frame):
        try:
            record()
        except Exception:
            pass
        os._exit(128 + sig)
    signal.signal(signal.SIGTERM, ended)


def watch_parent(close):
    """(serve.py, app mode) close() once the process named by BOARD_PARENT_PID (the Mac app) is gone, looked at every second. Without it
    nothing watches a parent: under launchd or nohup the parent pid is 1 by design. -> the thread, or None"""
    raw = os.environ.get('BOARD_PARENT_PID')
    if not raw:
        return None
    try:
        parent = int(raw)
    except ValueError:
        say('BOARD_PARENT_PID is not a process id (%r): no parent is watched' % raw[:20])
        return None
    if parent <= 1:
        return None
    direct = os.getppid() == parent

    def watch():
        while (os.getppid() == parent) if direct else alive(parent):          # (its own child: reparented the moment it ends, before it is a zombie)
            time.sleep(1)
        close()
    thread = threading.Thread(target=watch, name='parent', daemon=True)
    thread.start()
    return thread
