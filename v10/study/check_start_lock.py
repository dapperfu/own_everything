"""check_start_lock.py (16 Dec, found by the review of the quit fix) — the builder's start asks for no write lock on the project database when
it has nothing to write. An agent's CAD step holds that lock for its whole rebuild (cad_batch.design_step -> cad_history.kernel, up to 240 s).
serve.py's start (closing.started, projects.initialize, project_queue.resume; a RESTART runs it again: os.execv) wrote on every start, so a
start during that step waited 10 s, failed with 'database is locked' and the builder ended. Real sqlite connections on a scratch data folder,
never the owner's:
  1  a fresh install: every table, column and index, both seed rows; then nothing is left to write
  2  another connection holds BEGIN IMMEDIATE: initialize() returns well under 1 s and runs no write statement
  3  another connection has a 3.5 MB write in progress (an agent's design step) and a small cache: the same, and so does the start's questions
     part (project_queue.resume: a queued turn whose agent runs, an open batch not due yet). The same write with SQLite's cache spill on
     (projects.database() turns it off) blocks every reader until its commit
  4  the start in a process of its own, in serve.py's order without serving (an agent may not run serve.py: the owner's login guard), while
     this one holds that write in progress and the running turn's generator lock: no error, its database part well under 1 s
  5  an older database (two columns, the queue index, the board's brief missing), the lock released: initialize() adds them as before.
     An overdue question batch: the read-only pass sees its write at once under the lock, and resume() expires it once the lock is free"""
from contextlib import contextmanager, redirect_stderr
import fcntl
import io
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time

STUDY = Path(__file__).resolve().parent
WORK = STUDY.parent / 'work'
CHILD = sys.argv[1:] == ['start']          # (4: this file again, as the start of a builder)
if CHILD and 'start-lock-check-' not in os.environ.get('BOARD_WORK_DATA', ''):
    # (16 Dec) never by hand: without the check's scratch folder its start would read the owner's data and wake their queued agents
    raise SystemExit("check_start_lock.py start: only as this check's own child, on its scratch data folder")
if not CHILD:
    TMP = Path(tempfile.mkdtemp(prefix='start-lock-check-'))
    for name in ('BOARD_SERVER_PID', 'BOARD_SERVER_RUN', 'BOARD_PARENT_PID'):
        os.environ.pop(name, None)          # (this check is never a job of a running builder)
    # (always a data folder of its own: in a worktree the default one is the owner's; no agent and no question timer ever starts)
    os.environ.update(BOARD_WORK_DATA=str(TMP / 'data'), BOARD_WORK_EVENTS=str(TMP / 'events.jsonl'), BOARD_GENERATOR_PYTHON='/usr/bin/false',
                      BOARD_QUESTIONS_TIMER='off', PYTHONDONTWRITEBYTECODE='1')
sys.path.insert(0, str(WORK))
import projects as P  # noqa: E402
import project_questions as Q  # noqa: E402
import project_queue  # noqa: E402

FAST = 1.0          # s: "well under 1 s" (a wait on the lock is 10 s)
WRITES = ('INSERT', 'UPDATE', 'DELETE', 'REPLACE', 'CREATE', 'ALTER', 'DROP', 'BEGIN')          # (BEGIN: IMMEDIATE, or the implicit one before a write)
PROBLEMS = []


def expect(ok, what):
    print(('ok   ' if ok else 'FAIL ') + what, flush=True)
    if not ok:
        PROBLEMS.append(what)
    return ok


@contextmanager
def traced():
    """every statement run on the connections of P.database() meanwhile (sqlite3's trace) -> that list"""
    real, sql = P.database, []

    @contextmanager
    def database():
        with real() as db:
            db.set_trace_callback(sql.append)
            yield db
    P.database = database
    try:
        yield sql
    finally:
        P.database = real


def writes(sql):
    return [s for s in sql if (s.split() or [''])[0].upper() in WRITES]


def timed(step, *args):
    """-> (seconds, its error or what it printed on stderr, the statements it ran)"""
    err = io.StringIO()
    with traced() as sql, redirect_stderr(err):
        t = time.monotonic()
        try:
            step(*args)
        except Exception as exc:
            err.write('%s: %s' % (type(exc).__name__, exc))
        seconds = time.monotonic() - t
    return seconds, err.getvalue().strip(), list(sql)


def locked_out():
    """is the write lock held by someone else right now? (a BEGIN IMMEDIATE that may wait 50 ms)"""
    db = sqlite3.connect(str(P.ROOT / 'index.sqlite'), timeout=0.05)
    try:
        db.execute('BEGIN IMMEDIATE')
        db.rollback()
        return False
    except sqlite3.OperationalError as exc:
        return 'locked' in str(exc)
    finally:
        db.close()


def blobs(db, prefix):
    for i in range(6):          # (3.5 MB: about a board design step of a few revisions, their snapshots and new meshes)
        db.execute('INSERT INTO cad_asset VALUES(?,?)', ('%s-%d' % (prefix, i), os.urandom(600 * 1024)))


@contextmanager
def cad_step():
    """an agent's CAD step: P.database() as cad_batch.commit_batch, BEGIN IMMEDIATE, its writes in progress, never committed. A small cache
    (100 pages), so its write is bigger than its cache on any SQLite build -> its connection"""
    with P.database() as db:
        db.execute('PRAGMA cache_size=100')
        db.execute('BEGIN IMMEDIATE')
        blobs(db, 'lock-check')
        try:
            yield db
        finally:
            db.rollback()


def spill_blocks_readers():
    """the same write on a connection with SQLite's cache spill on (its default) -> the error of a reader meanwhile, or '' when it could read"""
    writer = sqlite3.connect(str(P.ROOT / 'index.sqlite'), timeout=10)
    try:
        writer.execute('PRAGMA cache_size=100')
        writer.execute('PRAGMA cache_spill=ON')
        writer.execute('BEGIN IMMEDIATE')
        blobs(writer, 'spill-check')
        reader = sqlite3.connect(str(P.ROOT / 'index.sqlite'), timeout=0.2)
        try:
            reader.execute('SELECT count(*) FROM sqlite_master').fetchone()
            return ''
        except sqlite3.OperationalError as exc:
            return str(exc)
        finally:
            reader.close()
    finally:
        writer.rollback()
        writer.close()


def start():
    """(4, in a process of its own) serve.py main()'s part before it serves, in its order: closing.started, projects.initialize,
    project_queue.resume (the queues and the question timers)"""
    import closing
    closing.started()
    t = time.monotonic()
    P.initialize()
    project_queue.resume()
    print(json.dumps(dict(seconds=round(time.monotonic() - t, 3))), flush=True)


def main():
    import cad_history, project_brief, project_concepts, project_deliverables
    scripts = ';'.join((P.SCHEMA, cad_history.SCHEMA, project_brief.SCHEMA, Q.SCHEMA, project_concepts.SCHEMA, project_deliverables.SCHEMA, P.QUEUE_INDEX))
    names = [m[2] for m in map(P.CREATED.match, filter(None, (s.strip() for s in scripts.split(';')))) if m]

    print('1  a fresh install', flush=True)
    seconds, err, sql = timed(P.initialize)
    expect(not err, 'initialize() on an empty data folder: no error %s' % err[:200])
    with P.database() as db:
        have = {r[0] for r in db.execute('SELECT name FROM sqlite_master')}
        cols = {t: {r[1]: r[2] for r in db.execute('PRAGMA table_info(%s)' % t)} for t in ('project', 'project_message')}
        expect(len(names) > 30 and not [n for n in names if n not in have], 'all %d tables and indexes of the schema scripts are there' % len(names))
        expect(all(field in cols[table] and cols[table][field] == definition.split()[0] for table, field, definition in P.COLUMNS),
               'the added columns are there, typed as written: %s' % ', '.join(t + '.' + f for t, f, _ in P.COLUMNS))
        board = db.execute('SELECT name FROM project WHERE id=?', (P.BOARD,)).fetchone()
        brief = db.execute('SELECT project,kind FROM entry WHERE id=?', (P.BOARD_BRIEF,)).fetchone()
        expect(board is not None and brief is not None and tuple(brief) == (P.BOARD, 'note'), "both seed rows: the board (%s) and its brief note" % (board and board[0]))
        expect(P.outdated(db) == [], 'nothing is left to write (outdated: %s)' % P.outdated(db))
        expect(db.execute('PRAGMA cache_spill').fetchone()[0] == 0, "projects.database(): cache spill off (a long write keeps its pages until its commit)")
    seconds, err, sql = timed(P.initialize)
    expect(not err and not writes(sql) and any('sqlite_master' in s for s in sql),
           'a second start reads and writes nothing (%d statements, writes: %s)' % (len(sql), writes(sql)))

    # the fixtures of 3 and 4: a project whose agent runs (a turn pending, its generator lock held, as by its worker) and an open batch not due
    with P.database() as db:
        running = P.create(db, 'Lock check: its agent runs')
        db.execute("INSERT INTO project_message(project,nonce,text,state,created) VALUES(?,?,?,'pending',?)", (running, 'lock-check-turn-0001', 'Design the clip', time.time()))
        asked = P.create(db, 'Lock check: questions')
        db.execute('INSERT INTO ask_batch(id,project,created,deadline) VALUES(?,?,?,?)', ('lock-check-batch', asked, time.time(), time.time() + 3600))
        db.execute("INSERT INTO ask_item(id,project,batch,kind,title,created) VALUES('lock-check-item',?,'lock-check-batch','text','Which finish?',?)", (asked, time.time()))
    worker = project_queue.worker_file(running)
    fcntl.flock(worker, fcntl.LOCK_EX | fcntl.LOCK_NB)

    print('2  another connection holds BEGIN IMMEDIATE', flush=True)
    holder = sqlite3.connect(str(P.ROOT / 'index.sqlite'), timeout=10)
    holder.execute('BEGIN IMMEDIATE')
    try:
        expect(locked_out(), 'the write lock is held (a BEGIN IMMEDIATE elsewhere is refused)')
        seconds, err, sql = timed(P.initialize)
        expect(not err and seconds < FAST, 'initialize() returns in %.3f s, no error %s' % (seconds, err[:200]))
        expect(not writes(sql) and any('sqlite_master' in s for s in sql), 'initialize() only read (%d statements, writes: %s)' % (len(sql), writes(sql)))
    finally:
        holder.rollback()
        holder.close()

    print('3  another connection has a 3.5 MB write in progress (an agent\'s design step)', flush=True)
    with cad_step() as cad:
        expect(cad.execute('PRAGMA cache_spill').fetchone()[0] == 0 and locked_out(), 'its connection (projects.database) holds the write lock, cache spill off')
        seconds, err, sql = timed(P.initialize)
        expect(not err and seconds < FAST, 'initialize() returns in %.3f s, no error %s' % (seconds, err[:200]))
        expect(not writes(sql), 'initialize() only read (%d statements, writes: %s)' % (len(sql), writes(sql)))
        seconds, err, sql = timed(project_queue.resume)
        expect(not err and seconds < FAST, "the start's queues and question timers (project_queue.resume) in %.3f s, nothing on stderr %s" % (seconds, err[:200]))
        expect(not writes(sql) and any('query_only' in s for s in sql) and any("FROM ask_batch WHERE state='open'" in s for s in sql),
               'resume() read the queued turns and the open batch, its read-only pass found nothing to write (%d statements, writes: %s)' % (len(sql), writes(sql)))
    blocked = spill_blocks_readers()
    expect('locked' in blocked, "why database() turns cache spill off: the same write with spill on blocks every reader until its commit (%s)" % (blocked or 'it could read'))

    print('4  the start in a process of its own while that write is in progress', flush=True)
    with cad_step():
        t = time.monotonic()
        child = subprocess.run([sys.executable, str(Path(__file__).resolve()), 'start'], capture_output=True, text=True, timeout=120)
        wall = time.monotonic() - t
        line = (child.stdout.strip().splitlines() or ['{}'])[-1]
        try:
            report = json.loads(line)
        except ValueError:
            report = {}
        expect(child.returncode == 0 and not child.stderr.strip(), 'it started: exit %s, stderr %r' % (child.returncode, child.stderr.strip()[-300:]))
        expect(report.get('seconds') is not None and report['seconds'] < FAST,
               'closing.started, initialize() and project_queue.resume() in %s s (the process: %.1f s with its imports)' % (report.get('seconds'), wall))
    fcntl.flock(worker, fcntl.LOCK_UN)
    worker.close()

    print('5  an older database, the lock released', flush=True)
    with P.database() as db:
        db.execute('ALTER TABLE project DROP COLUMN untitled')
        db.execute('ALTER TABLE project_message DROP COLUMN worker_pid')
        db.execute('DROP INDEX project_queue_state')
        db.execute('DELETE FROM entry WHERE id=?', (P.BOARD_BRIEF,))
    with P.database() as db:
        before = P.outdated(db)
    expect(before == ['index project_queue_state', 'project.untitled', 'project_message.worker_pid', 'entry ' + P.BOARD_BRIEF],
           'outdated() names what is missing: %s' % before)
    seconds, err, sql = timed(P.initialize)
    expect(not err and any(s.startswith('ALTER TABLE project ADD COLUMN untitled') for s in sql), 'initialize() writes as before: %s' % (writes(sql)[-6:] if not err else err))
    with P.database() as db:
        after = P.outdated(db)
        kept = db.execute('SELECT count(*) FROM project WHERE id IN (?,?)', (running, asked)).fetchone()[0]
        typed = {r[1]: r[2] for r in db.execute('PRAGMA table_info(project)')}
    expect(after == [] and kept == 2 and typed.get('untitled') == 'INTEGER', 'the columns, the index and the brief are back, the projects kept (left: %s)' % after)

    with P.database() as db:
        db.execute('INSERT INTO ask_batch(id,project,created,deadline) VALUES(?,?,?,?)', ('lock-check-overdue', asked, time.time() - 120, time.time() - 60))
    holder = sqlite3.connect(str(P.ROOT / 'index.sqlite'), timeout=10)
    holder.execute('BEGIN IMMEDIATE')
    try:
        with P.database() as db:
            t = time.monotonic()
            found = P.would_write(db, Q.due, None)
            seconds = time.monotonic() - t
            state = db.execute("SELECT state FROM ask_batch WHERE id='lock-check-overdue'").fetchone()[0]
            on = db.execute('PRAGMA query_only').fetchone()[0]
        expect(found and seconds < FAST and state == 'open' and on == 0,
               'an overdue batch under the lock: the read-only pass sees its write in %.3f s, writes nothing, query_only off after' % seconds)
    finally:
        holder.rollback()
        holder.close()
    seconds, err, sql = timed(Q.resume)
    with P.database() as db:
        state = db.execute("SELECT state FROM ask_batch WHERE id='lock-check-overdue'").fetchone()[0]
        still = db.execute("SELECT state FROM ask_batch WHERE id='lock-check-batch'").fetchone()[0]
    expect(not err and state == 'expired' and still == 'open' and any(s.startswith('BEGIN IMMEDIATE') for s in sql),
           'the lock free: resume() takes it and expires the overdue batch (the other stays open) %s' % err[:200])

    print('%s: %d problem%s' % ('FAIL' if PROBLEMS else 'PASS', len(PROBLEMS), '' if len(PROBLEMS) == 1 else 's'), flush=True)
    return 1 if PROBLEMS else 0


if __name__ == '__main__':
    if CHILD:
        start()
    else:
        try:
            code = main()
        finally:
            shutil.rmtree(TMP, ignore_errors=True)
        raise SystemExit(code)
