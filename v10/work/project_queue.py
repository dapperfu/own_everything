"""One durable, ordered generator conversation per CAD project."""
import asyncio
import fcntl
import json
import os
from pathlib import Path
import re
import signal
import sqlite3
import subprocess
import sys
import threading
import time

import closing
import common as W
import projects as P


def history(db, pid, through=None):
    rows = db.execute("""SELECT id,text,reply,state,created,provider FROM project_message
        WHERE project=? AND (? IS NULL OR id<=?) ORDER BY id DESC LIMIT 50""", (pid, through, through))
    messages=list(reversed([dict(row) for row in rows]))
    if through is None and messages:
        by_id={m['id']:m for m in messages}
        for pin in db.execute('SELECT message,version FROM brief_turn WHERE project=? AND message>=?',(pid,messages[0]['id'])):
            if pin['message'] in by_id:by_id[pin['message']]['briefVersion']=pin['version']
        outputs=db.execute("""SELECT a.message,a.href,a.label FROM project_message_artifact a
            JOIN project_message m ON m.id=a.message WHERE m.project=? AND m.id>=? ORDER BY a.rowid""",
            (pid,messages[0]['id']))
        for artifact in outputs:
            row=by_id.get(artifact['message'])
            if row:
                row.setdefault('artifacts',[]).append({'href':artifact['href'],'label':artifact['label']})
        from project_analysis_records import complete_legacy_links
        complete_legacy_links(pid,by_id)
    return messages


def attach_artifact(pid, mid, href, label):
    # Call only after the scoped CAD operation has read the exported file or saved its study.
    with P.database() as db:
        db.execute("""INSERT OR IGNORE INTO project_message_artifact(message,href,label)
            SELECT id,?,? FROM project_message WHERE project=? AND id=?""",(href,label,pid,mid))


def message_provider(db, pid, mid):
    row = db.execute('SELECT provider FROM project_message WHERE project=? AND id=?', (pid, mid)).fetchone()
    if row is None:
        raise LookupError('Project message not found.')
    return row[0]


def enqueue(db, pid, text, nonce, provider=None, *, source_text=None, attachments=()):
    if not isinstance(nonce, str) or not re.fullmatch('[a-zA-Z0-9-]{12,80}', nonce):
        raise ValueError('Missing message ID.')
    if not db.in_transaction:
        db.execute('BEGIN IMMEDIATE')
    row = db.execute('SELECT id FROM project_message WHERE project=? AND nonce=?', (pid, nonce)).fetchone()
    if row:
        return row[0], False
    choice = P.generator(P.project(db, pid)['generator'] if provider is None else provider)
    cur = db.execute("""INSERT INTO project_message(project,text,nonce,provider,state,created)
        VALUES(?,?,?,?,'queued',?)""", (pid, P.clean(text, 20000, 'a message'), nonce, choice, time.time()))
    mid=cur.lastrowid
    if source_text is not None:
        db.execute('INSERT INTO brief_prompt VALUES(?,?,?)',(mid,source_text,json.dumps(list(attachments))))
    import project_brief
    project_brief.pin(db,pid,mid)
    return mid, True


CONTEXT_LINE = re.compile(r'^(?:Attachment \[|Original file: |Visual preview: |\[(?:Task|Request|Component) attached: )')


def turn_title(text):
    """(12 Dec) the title of a turn's task: the owner's request in at most 6 plain words, without the lines of its attachments and chips"""
    words = ' '.join(line.strip() for line in str(text or '').splitlines() if line.strip() and not CONTEXT_LINE.match(line.strip()))
    title = W.plain_title(words).split()
    while len(title) > 2 and title[-1].lower() in W.TAIL_WORDS | {'my', 'your', 'me', 'it', 'this', 'these', 'those', 'is', 'are', 'be'}:
        title.pop()          # (cut at 6 words: 'Design a phone stand for my' says 'Design a phone stand')
    return ' '.join(title) or 'Answer the request'


def worker_file(pid):
    folder = P.ROOT / 'workspaces' / pid / 'work'
    folder.mkdir(parents=True, exist_ok=True)
    return (folder / 'generator.lock').open('a+')


def generator_python():
    configured = os.environ.get('BOARD_GENERATOR_PYTHON')
    if configured:
        return configured
    local = Path(__file__).parent / '.venv/bin/python'
    return str(local) if local.is_file() else sys.executable


def wake(pid):
    # Pass the locked descriptor into the worker. Multiple tabs and HTTP processes
    # can wake the same queue without starting two agents for one project.
    if closing.closing():
        return          # (15 Dec) the builder is closing: its queued messages run at the next start
    with worker_file(pid) as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        try:
            closing.own(subprocess.Popen([generator_python(),
                                          str(Path(__file__).with_name('project_chat.py')), pid, '--worker', str(lock.fileno())],
                                         pass_fds=(lock.fileno(),), start_new_session=True, stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL), 'chat', pid)
        except OSError:
            with P.database() as db:
                db.execute("""UPDATE project_message SET state='error', reply=?
                    WHERE project=? AND state IN ('queued','pending')""",
                           ('The project generator worker could not start.', pid))
            raise


def resume():
    with P.database() as db:
        work = list(db.execute("SELECT DISTINCT project FROM project_message WHERE state IN ('queued','pending')"))
    for row in work:
        try:
            wake(row[0])
        except OSError:
            continue  # wake records the failure against the affected turns.
    # (9 Dec) the question deadlines: re-arm each open batch's timer; a deadline that passed while nothing ran continues the work now
    try:
        import project_questions
        project_questions.resume()
    except Exception as exc:
        print('question timers:', type(exc).__name__, str(exc)[:200], file=sys.stderr)


# (12 Dec, demo audit) STOP: the owner ends the running turn from the chat (POST /p/<id>/chat/stop). The request is a file the turn's
# worker reads every second while the turn waits on its model; a tool call already running ends first (the tools run in the worker's own
# thread), so nothing is left half-saved. The turn is cancelled, the model's CLI it started is ended (only that child), its message is 'stopped'
# (not failed).
# (15 Dec: the whole project can be stopped from the chat, whenever nothing is typed) STOP stops the project's agent work, not only its running
# turn: the running turn ends as above, every queued message is 'stopped' without running, and a HOLD (work/hold.json) keeps any turn from
# starting by itself (a question batch's follow-up, its deadline timer, the server's resume) until the owner's own next message or answer
# (release). An assembly guide build or a brief preparation is its own process: it finishes.
# (15 Dec, the Mac app: quitting it stops the agents) the builder's CLOSE stops a running turn the same way (close_turns: a STOP marked 'closed',
# its reply says the builder was closed), but its queued messages stay queued (they run at the next start) and nothing is held; a worker its
# server could not end in time is ended and its turn stopped by the server (end_closed). In app mode a worker also stops its turn when its
# server is gone (closing.server_gone: a kill -9).
class Stopped(Exception):
    def __init__(self, why='owner'):
        super().__init__(why)
        self.why = why          # ('owner': the owner's STOP; 'closed': the builder closed)


NOT_RUN = 'Not run: you stopped the project.'
CLOSED = 'Stopped: the builder was closed.'
STOP_TASK = {'owner': 'Stopped by you', 'closed': 'Stopped: the builder was closed'}          # (the turn's task: done, with these words)


def stop_path(pid):
    return P.ROOT / 'workspaces' / pid / 'work' / 'stop.json'


def jobs_dir(pid):
    return Path(W.JOBS_DIR) if pid == P.BOARD else P.ROOT / 'workspaces' / pid / 'work' / 'jobs'


def hold_path(pid):
    return P.ROOT / 'workspaces' / pid / 'work' / 'hold.json'


def held(pid):
    """the owner stopped the project: no turn starts by itself"""
    return hold_path(pid).exists()


def release(pid):
    """the owner's own message or answer: the project's agent works again (call it in the transaction that queues that turn)"""
    hold_path(pid).unlink(missing_ok=True)


def stop(db, pid):
    """the owner's STOP on the project's agent work -> dict(running=<the running turn's id or None>, queued=[the ids stopped unrun]), or None when
    no turn runs or waits. In a write transaction, as drain(): a turn it starts at that moment is stopped either queued or running"""
    if not db.in_transaction:
        db.execute('BEGIN IMMEDIATE')
    row = db.execute("SELECT id FROM project_message WHERE project=? AND state='pending' ORDER BY id LIMIT 1", (pid,)).fetchone()
    queued = [r[0] for r in db.execute("SELECT id FROM project_message WHERE project=? AND state='queued' ORDER BY id", (pid,))]
    if row is None and not queued:
        return None
    db.executemany("UPDATE project_message SET state='stopped',reply=? WHERE id=? AND state='queued'", [(NOT_RUN, mid) for mid in queued])
    hold_path(pid).parent.mkdir(parents=True, exist_ok=True)
    now = round(time.time(), 1)
    W._write_json(str(hold_path(pid)), dict(t=now))
    if row is not None:
        W._write_json(str(stop_path(pid)), dict(message=row['id'], t=now))
    return dict(running=row['id'] if row is not None else None, queued=queued)


def stop_why(pid, mid):
    """who stopped this turn: 'owner' (the owner's STOP), 'closed' (the builder closed), or None"""
    try:
        asked = json.loads(stop_path(pid).read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(asked, dict) or asked.get('message') != mid:
        return None
    return 'closed' if asked.get('why') == 'closed' else 'owner'


def stop_asked(pid, mid):
    return stop_why(pid, mid) is not None


def stopped_reply(pid, mid, why='owner'):
    import project_progress
    revisions = [r['revision'] for r in (project_progress.summary(pid, mid) or {}).get('revisions') or []]
    saved = ('The revision%s saved before the stop stay%s: %s.' % ('s' if len(revisions) > 1 else '', '' if len(revisions) > 1 else 's',
             ', '.join('r%d' % r for r in revisions))) if revisions else 'Nothing was saved in this turn.'
    return (CLOSED + ' ' if why == 'closed' else 'Stopped by you. ') + saved


CLOSE_WAIT = 1.0          # (15 Dec review) the most the close waits on the project database at each step: the Mac app SIGKILLs after 8 s


def close_turns(db, ours=None):
    """(15 Dec) the builder closes: each running turn of its workers (ours(worker pid), closing.ours) stops as STOP stops it, its reply saying
    the builder was closed; queued messages stay queued and nothing is held. (15 Dec review) A plain read, never the write lock: an agent's CAD
    step holds that lock for its whole rebuild (up to 240 s), and the close waited 10 s on it, past the app's 8 s. A turn taken in a racing
    transaction stops on the run's close marker (watched); one whose worker had to be ended is stopped by end_closed. Waits at most CLOSE_WAIT s
    on the database; never raises. -> [(project, message, worker)]"""
    out = []
    try:
        db.execute('PRAGMA busy_timeout=%d' % int(CLOSE_WAIT * 1000))
        rows = db.execute("SELECT project,id,worker_pid FROM project_message WHERE state='pending' AND worker_pid IS NOT NULL").fetchall()
    except sqlite3.Error as exc:
        closing.say('close: the running turns: %s (they stop on the close marker)' % exc)
        return out
    for row in rows:
        if ours is not None and not ours(row['worker_pid']):
            continue          # (another builder's worker on this data folder, or one no builder started)
        try:
            if not stop_asked(row['project'], row['id']):          # (the owner's own STOP on its way keeps its words)
                stop_path(row['project']).parent.mkdir(parents=True, exist_ok=True)
                W._write_json(str(stop_path(row['project'])), dict(message=row['id'], t=round(time.time(), 1), why='closed'))
        except (OSError, ValueError) as exc:
            closing.say('close: the stop of message %s: %s (it stops on the close marker)' % (row['id'], exc))
        out.append((row['project'], row['id'], row['worker_pid']))
    return out


def end_stopped(db, pid, mid, why):
    """a stopped turn whose worker is gone: its message, its task and its record end here"""
    import project_progress
    db.execute("UPDATE project_message SET state='stopped',reply=?,worker_pid=NULL WHERE id=?", (stopped_reply(pid, mid, why), mid))
    try:
        W.job_end('chat-%d' % mid, 'done', STOP_TASK[why], directory=jobs_dir(pid))
    except (OSError, ValueError):
        pass
    project_progress.ended(pid, mid, 'stopped')
    if stop_asked(pid, mid):
        stop_path(pid).unlink(missing_ok=True)


def end_closed(turns, limit=1.5):
    """(15 Dec, after the close) a turn whose worker had to be ended (busy in a tool call, it never reached a safe point) is stopped here with
    the same reply; one its worker stopped itself is left as it is. (15 Dec review) Also the running turn of any worker this close ended
    (closing.ENDED): close_turns could have missed it (a racing turn, a database it could not read). At most CLOSE_WAIT s on the database per
    turn and `limit` s in all; never raises. A turn left pending here has its stop request: the next start's queue stops it the same way"""
    t0, turns, rows = time.monotonic(), list(turns), []
    ended = [pid for pid, kind in closing.ENDED.items() if kind == 'chat']
    if ended:
        try:
            with P.database() as db:
                db.execute('PRAGMA busy_timeout=%d' % int(min(CLOSE_WAIT, limit) * 1000))
                rows = db.execute("SELECT project,id,worker_pid FROM project_message WHERE state='pending' AND worker_pid IN (%s)" %
                                  ','.join('?' * len(ended)), ended).fetchall()
        except sqlite3.Error as exc:
            closing.say('close: the turns of the ended workers: %s' % exc)
    for r in rows:          # (their workers are gone: the turns stay pending until stopped, so their stop request first)
        try:
            if not stop_asked(r['project'], r['id']):
                stop_path(r['project']).parent.mkdir(parents=True, exist_ok=True)
                W._write_json(str(stop_path(r['project'])), dict(message=r['id'], t=round(time.time(), 1), why='closed'))
        except (OSError, ValueError) as exc:
            closing.say('close: the stop of message %s: %s' % (r['id'], exc))
        turns.append((r['project'], r['id'], r['worker_pid']))
    done = set()
    for pid, mid, worker in turns:
        if mid in done or closing.alive(worker):
            continue          # (it could not be ended: its turn stays as it is)
        done.add(mid)
        left = limit - (time.monotonic() - t0)
        if left <= 0.05:
            closing.say('close: no time left to stop message %s here: the next start stops it' % mid)
            continue
        try:
            with P.database() as db:
                db.execute('PRAGMA busy_timeout=%d' % int(min(CLOSE_WAIT, left) * 1000))
                row = db.execute('SELECT state FROM project_message WHERE project=? AND id=?', (pid, mid)).fetchone()          # (a plain read first)
                if not row or row['state'] != 'pending':
                    continue          # (its worker stopped it itself)
                if not stop_asked(pid, mid):          # (before the write: if that cannot finish, the next start stops it with the same words)
                    stop_path(pid).parent.mkdir(parents=True, exist_ok=True)
                    W._write_json(str(stop_path(pid)), dict(message=mid, t=round(time.time(), 1), why='closed'))
                db.execute('BEGIN IMMEDIATE')
                row = db.execute('SELECT state FROM project_message WHERE project=? AND id=?', (pid, mid)).fetchone()
                if row and row['state'] == 'pending':
                    end_stopped(db, pid, mid, stop_why(pid, mid) or 'closed')
        except (sqlite3.Error, OSError, ValueError) as exc:
            closing.say('close: message %s: %s (the next start stops it)' % (mid, exc))


def alive_child(kid):
    try:
        done, _ = os.waitpid(kid, os.WNOHANG)          # (reaped once it has ended)
        return done == 0
    except ChildProcessError:
        return False


CLI_NAMES = ('claude', 'codex')          # (the model's own command-line process: the Agent SDK's bundled claude, the Codex CLI of codex_generator.executable)


def model_clis():
    """the worker's child processes that are the model's CLI, by their executable's base name. Every other child (an assembly guide build or a brief
    synthesis the turn handed off, guide_jobs.py, brief_editor.py) is left alone: it finishes its own work and its job record"""
    try:
        kids = subprocess.run(['pgrep', '-P', str(os.getpid())], capture_output=True, text=True, timeout=5).stdout.split()
    except (OSError, subprocess.SubprocessError):
        return []
    out = []
    for kid in (k for k in kids if k.isdigit()):
        try:
            exe = subprocess.run(['ps', '-o', 'comm=', '-p', kid], capture_output=True, text=True, timeout=5).stdout.strip()
        except (OSError, subprocess.SubprocessError):
            continue
        if os.path.basename(exe) in CLI_NAMES:          # (the executable itself, never a word in its arguments)
            out.append(int(kid))
    return out


def end_children(wait=3):
    """the stopped turn's model CLI: asked to end, then ended"""
    kids = model_clis()
    for sig in (signal.SIGTERM, signal.SIGKILL):
        for kid in kids:
            try:
                os.kill(kid, sig)
            except OSError:
                pass
        deadline = time.time() + wait
        while sig == signal.SIGTERM and time.time() < deadline and any(alive_child(k) for k in kids):
            time.sleep(0.1)


async def watched(respond, pid, mid):
    """respond(pid, mid), ended by the owner's STOP or by the builder's close (raises Stopped(why))"""
    task = asyncio.ensure_future(respond(pid, mid))
    while True:
        done, _ = await asyncio.wait({task}, timeout=1)
        if done:
            return task.result()
        why = stop_why(pid, mid) or ('closed' if closing.closing() else None)          # (its builder closing, also when close_turns could not write its stop; in app mode gone)
        if why:
            task.cancel()
            if why == 'closed':
                end_children(wait=1)          # (15 Dec) the builder closes: the model's CLI ends now, so the turn's own cleanup never waits on it
            try:
                return await task          # (it ended by itself in the meantime: its reply stands)
            except asyncio.CancelledError:
                pass
            except Exception as exc:
                print('stopped turn:', type(exc).__name__, str(exc)[:200], file=sys.stderr)
            finally:
                end_children()
            raise Stopped(why)


TURN = {}          # (the turn this worker runs now: {mid}, for its watchdog)


def watchdog(pid, settle=2.0):
    """(15 Dec review; app mode: workers stop their turn and exit when the server that started them is gone) a worker whose
    server is gone (a kill -9: no close came) stops its turn at its next safe point (watched). One still in the same turn `settle` s later is
    inside a tool call that does not return: its stop request is written (the next start stops that turn with the same words), its model CLIs
    end, and it ends with its group (what the tool started). Never without BOARD_PARENT_PID. -> the thread, or None"""
    if not closing.app_mode() or closing.server() in (None, os.getpid()):
        return None

    def watch():
        while not closing.server_gone():
            time.sleep(1)
        mid = TURN.get('mid')
        time.sleep(settle)
        if mid is None or TURN.get('mid') != mid:
            return          # (no turn, or it stopped itself: drain ends this worker)
        try:
            if not stop_asked(pid, mid):
                W._write_json(str(stop_path(pid)), dict(message=mid, t=round(time.time(), 1), why='closed'))
        except (OSError, ValueError):
            pass
        end_children(wait=1)
        if os.getpgrp() == os.getpid():
            os.killpg(os.getpid(), signal.SIGKILL)
        os._exit(128 + signal.SIGKILL)
    thread = threading.Thread(target=watch, name='server-gone', daemon=True)
    thread.start()
    return thread


def legacy_worker_alive(pid, row):
    # A worker started by the previous dashboard release has no queue lock.
    # It had a five-minute deadline. Allow a live, pre-upgrade turn to finish.
    if row['worker_pid'] or time.time() - row['created'] > 360:
        return False
    record = P.ROOT / 'workspaces' / pid / 'work' / 'jobs' / ('chat-' + str(row['id']) + '.json')
    try:
        job = json.loads(record.read_text())
        if job.get('state') == 'running':
            os.kill(int(job['owner_pid']), 0)
            return True
    except FileNotFoundError:
        return time.time() - row['created'] < 3
    except (OSError, ValueError, KeyError):
        pass
    return False


def drain(pid, respond, inherited_fd=None, *, worker_entry=None):
    lock = worker_file(pid) if inherited_fd is None else os.fdopen(inherited_fd, 'a+')
    directory = jobs_dir(pid)
    with lock:
        if inherited_fd is None:
            fcntl.flock(lock, fcntl.LOCK_EX)
        completed=False
        watchdog(pid)          # (15 Dec review, app mode) its server killed -9 while a tool call holds this worker: it ends all the same
        while True:
            with P.database() as db:
                db.execute('BEGIN IMMEDIATE')
                if closing.closing():
                    # (15 Dec) the builder is closing (or, in app mode, gone): no turn starts; the queued ones run at the next start. Read in
                    # the transaction close_turns writes in: a turn taken before it is stopped as a running one
                    fcntl.flock(lock, fcntl.LOCK_UN)
                    return
                prior = db.execute("""SELECT id,created,worker_pid FROM project_message
                    WHERE project=? AND state='pending' ORDER BY id LIMIT 1""", (pid,)).fetchone()
                legacy = prior and legacy_worker_alive(pid, prior)
                if not legacy:
                    if prior and stop_asked(pid, prior['id']):          # (a STOP, the owner's or the close's, reached a worker that had gone: stopped all the same)
                        end_stopped(db, pid, prior['id'], stop_why(pid, prior['id']))
                    # An interrupted edit may already have saved CAD. Never repeat the turn automatically.
                    db.execute("""UPDATE project_message SET state='error', reply=?
                        WHERE project=? AND state='pending'""",
                               ('The worker stopped. Review the saved revisions before continuing.', pid))
                    row = db.execute("""SELECT id,provider,text FROM project_message WHERE project=?
                        AND state='queued' ORDER BY id LIMIT 1""", (pid,)).fetchone()
                    if row is None:
                        # Release while the write transaction still excludes another enqueue.
                        fcntl.flock(lock, fcntl.LOCK_UN)
                        return
                    restart=completed and worker_entry is not None
                    if not restart:
                        mid = row['id']
                        db.execute("UPDATE project_message SET state='pending',worker_pid=? WHERE id=?", (os.getpid(), mid))
            if legacy:
                time.sleep(1)
                continue
            if restart:
                # The next turn keeps this queue's lock, but loads the current CAD
                # tools and generator adapters. Never replace a running turn.
                fd=lock.fileno()
                os.set_inheritable(fd,True)
                try:
                    os.execv(sys.executable,[sys.executable,str(worker_entry),pid,'--worker',str(fd)])
                except OSError:
                    os.set_inheritable(fd,False)
                    completed=False
                    continue
            # (12 Dec, demo audit) the turn is a task the owner sees (common.task_view): titled by the request, on the Design tab, working while it runs
            # (its step: what happens now, project_progress), then done. Its tool calls stay tasks of their own
            job = W.job_create(row['provider'].capitalize() + ' conversation: ' + W._line(row['text'], 80), kind='agent', id='chat-' + str(mid),
                               tags=dict(workspace='design'), directory=directory, owner_pid=os.getpid(), step='Starting',
                               task_title=turn_title(row['text']))
            why = None
            TURN['mid'] = mid
            try:
                reply = asyncio.run(watched(respond, pid, mid))
                state = 'done'
            except Stopped as stop:
                why = stop.why
                reply = stopped_reply(pid, mid, why)
                state = 'stopped'
            except Exception as exc:
                reply = 'Console unavailable. ' + str(exc)[:240]
                state = 'error'
            with P.database() as db:
                db.execute("UPDATE project_message SET state=?,reply=?,worker_pid=NULL WHERE project=? AND id=?",
                           (state, reply, pid, mid))
            TURN.pop('mid', None)
            W.job_end(job['id'], 'failed' if state == 'error' else 'done',          # (a STOP ends the turn's task as done: what the owner asked for)
                      {'done': 'Answered', 'stopped': STOP_TASK.get(why)}.get(state, reply), directory=directory)
            if stop_asked(pid, mid):
                stop_path(pid).unlink(missing_ok=True)
            completed=True
            if why == 'closed':
                fcntl.flock(lock, fcntl.LOCK_UN)
                return          # (15 Dec) the builder closed: its queued messages wait for the next start, as before
            if state == 'stopped':
                continue          # (no follow-up turn of its own after the owner's STOP; (15 Dec) its queued messages were stopped with it: only one sent since runs)
            # (9 Dec) answers that arrived after the turn's last tool step, or a question batch that became ready: one follow-up turn
            try:
                import project_questions
                project_questions.after_turn(pid)
            except Exception as exc:
                print('questions after turn:', type(exc).__name__, str(exc)[:200], file=sys.stderr)
