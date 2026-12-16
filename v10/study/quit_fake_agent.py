#!/usr/bin/env python3
"""quit_fake_agent.py (15 Dec) — the agents of check_quit_stops_agents.py, without a model:
  as a project's chat worker (BOARD_GENERATOR_PYTHON: started by project_queue.wake as <python> <this> project_chat.py <project> --worker <fd>,
  and again by the queue's os.execv as <python> <this> <project> --worker <fd>): the real queue (project_queue.drain) runs a fake turn that starts
  the model's CLIs (claude in its group, codex in a session of its own, as the Agent SDK and codex_generator start them; here both are a sleep
  the check puts first on PATH) and, when asked, hands a guide build off; 'busy' holds the thread as a tool call that never ends; 'holds the
  lock' then takes the project database's write lock, once the check writes lock-go, and keeps it (a CAD step: cad_batch.design_step holds it
  for its whole rebuild); a message starting 'Quick' is answered at once.
  as a guide build the turn handed off (guide <project>): written down by the turn (closing.own), as guide_jobs.ensure does; ended by the close
  it records that it stopped (closing.on_close), and in app mode it ends when its server is gone (closing.follow), as guide_jobs.py does.
  as the board's console (console <folder>): its CLI in its group, and a command its shell left in the background (in its group, below
  nothing once that shell ended); SIGTERM ends the CLI, then it leaves; in app mode it ends when its server is gone (closing.follow), as
  console.py does.
  as another builder's worker (other <project>): it holds the project's queue lock and sleeps (a turn the check marks running in its name).
  as serve.py (server <folder> <how>): its start and its close in serve.py's order (main: closing.started, the database, the queues woken, then
  its handlers and the app's watch as close_on puts them in; its close: close_builder's steps, its prints after mark()), without serving, so
  what closing.py and project_queue.py do in it is real. how: normal; restart (it runs again by os.execv once, as RESTART does); slow (1.5 s
  of start after the queues woke: a signal then is held, closing.hold)."""
import asyncio
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))


def fake_clis():
    """never a real model CLI: claude and codex must be the check's sleep"""
    sleep = os.path.realpath(shutil.which('sleep') or '')
    for name in ('claude', 'codex'):
        found = shutil.which(name)
        if not found or os.path.realpath(found) != sleep:
            raise RuntimeError('%s on PATH is not the check\'s fake (%s): nothing started' % (name, found))


def written(mid, kids):
    folder = Path(os.environ['QUIT_CHECK_FOLDER'])
    (folder / ('turn-%d.json' % mid)).write_text(json.dumps(dict(worker=os.getpid(), kids=[k.pid for k in kids])))


async def respond(pid, mid):
    import closing
    import project_progress
    import projects as P
    with P.database() as db:
        text = db.execute('SELECT text FROM project_message WHERE id=?', (mid,)).fetchone()[0]
    turn = project_progress.Turn(pid, mid)
    if text.startswith('Quick'):
        turn.end('done')
        return 'Checked.'
    fake_clis()
    kids = [subprocess.Popen(['claude', '600']), subprocess.Popen(['codex', '600'], start_new_session=True)]
    if 'guide' in text:          # (a guide build the turn handed off, written down as guide_jobs.ensure does)
        kids.append(closing.own(subprocess.Popen([sys.executable, str(Path(__file__).resolve()), 'guide', pid], start_new_session=True), 'guide', pid))
    if 'busy' not in text:
        turn.revision(1, 'Widen the deck')
    try:
        written(mid, kids)
        if 'holds the lock' in text:          # (a CAD step: the project database's write lock, held for its whole rebuild; taken when the check says go)
            folder = Path(os.environ['QUIT_CHECK_FOLDER'])
            while not (folder / 'lock-go').exists():
                time.sleep(0.1)
            with P.database() as db:
                db.execute('BEGIN IMMEDIATE')
                (folder / ('locked-%d' % mid)).write_text('')
                time.sleep(600)
        if 'busy' in text:
            time.sleep(600)          # (a tool call that never ends: it holds the thread, so the turn never reaches a safe point)
        while True:
            await asyncio.sleep(0.2)
    except BaseException as exc:
        turn.end('stopped' if isinstance(exc, asyncio.CancelledError) else 'error')
        raise


def guide(pid):
    import closing
    folder = Path(os.environ['QUIT_CHECK_FOLDER'])
    closing.on_close(lambda: (folder / ('guide-%d.stopped' % os.getpid())).write_text(pid))          # (guide_jobs.py: its status 'stopped')
    closing.follow()
    while True:
        time.sleep(1)


def console(folder):
    import closing
    fake_clis()
    cli = subprocess.Popen(['claude', '600'])
    # (its shell's background command: the shell ends at once, the command stays in the console's group with launchd as its parent)
    stray = subprocess.run(['sh', '-c', 'sleep 600 >/dev/null 2>&1 & echo $!'], capture_output=True, text=True, timeout=10).stdout.strip()

    def leave(sig, frame):
        cli.terminate()
        cli.wait()
        sys.exit(0)
    signal.signal(signal.SIGTERM, leave)
    closing.follow()
    (Path(folder) / ('console-%d.json' % os.getpid())).write_text(json.dumps(dict(console=os.getpid(), cli=cli.pid, stray=int(stray))))
    while True:
        time.sleep(1)


def other(pid):
    import fcntl
    import project_queue
    lock = project_queue.worker_file(pid)
    fcntl.flock(lock, fcntl.LOCK_EX)
    (Path(os.environ['QUIT_CHECK_FOLDER']) / ('other-%d.json' % os.getpid())).write_text(json.dumps(dict(pid=os.getpid(), project=pid)))
    while True:
        time.sleep(1)


def server(folder, how):
    import closing
    import project_queue
    import projects as P
    closing.started()
    P.initialize()
    project_queue.resume()
    folder = Path(folder)
    with open(folder / ('starts-%d.txt' % os.getpid()), 'a') as f:          # (one line a start: a RESTART keeps the pid, and the run)
        f.write('%s\n' % closing.run())
    if how == 'slow':
        time.sleep(1.5)          # (the rest of serve.py's start: the part map, the listener, the page's code)
    close = []

    def ask(sig, why):
        if not close:
            close.append((sig, why))
    for sig in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):          # (serve.py close_on)
        if signal.getsignal(sig) != signal.SIG_IGN:
            signal.signal(sig, lambda n, f: ask(n, signal.Signals(n).name))
    closing.watch_parent(lambda: ask(None, 'its app is gone'))
    print('work dashboard: a stand-in of serve.py', flush=True)
    t = time.time()
    while not close:
        time.sleep(0.05)
        if how == 'restart' and time.time() - t > 1:          # (RESTART: os.execv, the same process, its environment)
            sys.stdout.flush()
            os.execv(sys.executable, [sys.executable, str(Path(__file__).resolve()), 'server', str(folder), 'normal'])
    t0 = time.time()          # (serve.py close_builder, in its order; its prints after mark() as there)
    closing.mark()
    turns = []
    try:
        with P.database() as db:
            turns = project_queue.close_turns(db, closing.ours)
    except Exception as exc:
        print('close: the running turns: %s' % exc, flush=True)
    done = closing.end()
    project_queue.end_closed(turns)
    print('serve.py closed (%s): %d turns stopped, %d processes ended in %.1f s' % (close[0][1], len(turns), len(done['ended']), time.time() - t0), flush=True)
    (folder / ('closed-%d.json' % os.getpid())).write_text(json.dumps(dict(
        why=close[0][1], held=[signal.Signals(n).name for n in getattr(closing, 'HELD', [])], turns=len(turns), left=done['left'],
        seconds=round(time.time() - t0, 2))))
    sig = close[0][0]
    if sig:          # (it ends by the signal it got, as serve.py does)
        signal.signal(sig, signal.SIG_DFL)
        os.kill(os.getpid(), sig)
        time.sleep(5)
    os._exit(0)


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == 'console':
        console(sys.argv[2])
    elif len(sys.argv) == 3 and sys.argv[1] == 'guide':
        guide(sys.argv[2])
    elif len(sys.argv) == 3 and sys.argv[1] == 'other':
        other(sys.argv[2])
    elif len(sys.argv) == 4 and sys.argv[1] == 'server':
        server(sys.argv[2], sys.argv[3])
    else:
        import project_queue
        project_queue.drain(sys.argv[-3], respond, int(sys.argv[-1]), worker_entry=Path(__file__).resolve())
