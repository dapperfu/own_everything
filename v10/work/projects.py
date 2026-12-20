"""Project briefs, reference media and visual measurement requests shared by the dashboard and agents."""
import argparse
import hashlib
import fcntl
import json
import math
import os
import re
import secrets
import shutil
import tempfile
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path

import common as W
import project_measurements as quantities

ROOT = Path(W.DATA) / 'projects'
BOARD = 'folding-board'
UNITS = quantities.UNITS
GUIDES = quantities.GUIDES
SCHEMA = """
CREATE TABLE IF NOT EXISTS project(id TEXT PRIMARY KEY, name TEXT NOT NULL, created REAL NOT NULL,
 generator TEXT NOT NULL DEFAULT 'claude');
CREATE TABLE IF NOT EXISTS entry(id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES project(id),
 kind TEXT NOT NULL, content TEXT NOT NULL, mime TEXT, size INTEGER, created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS entry_project ON entry(project,created);
CREATE TABLE IF NOT EXISTS question(id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES project(id),
 title TEXT NOT NULL, instructions TEXT NOT NULL, guide TEXT NOT NULL, photo TEXT REFERENCES entry(id),
 points TEXT, unit TEXT NOT NULL, value REAL, answer_unit TEXT, revision INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL);
CREATE TABLE IF NOT EXISTS project_message(id INTEGER PRIMARY KEY, project TEXT NOT NULL REFERENCES project(id),
 nonce TEXT NOT NULL, text TEXT NOT NULL, reply TEXT NOT NULL DEFAULT '', state TEXT NOT NULL, created REAL NOT NULL,
 provider TEXT NOT NULL DEFAULT 'claude', worker_pid INTEGER, UNIQUE(project,nonce));
CREATE TABLE IF NOT EXISTS project_message_artifact(message INTEGER NOT NULL REFERENCES project_message(id) ON DELETE CASCADE,
 href TEXT NOT NULL, label TEXT NOT NULL, PRIMARY KEY(message,href));
CREATE TABLE IF NOT EXISTS assembly_review_data(digest TEXT PRIMARY KEY, content BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS bom_assembly_review(project TEXT NOT NULL REFERENCES project(id), revision INTEGER NOT NULL,
 kit TEXT NOT NULL, task TEXT NOT NULL, digest TEXT NOT NULL REFERENCES assembly_review_data(digest), title TEXT NOT NULL,
 PRIMARY KEY(project,revision,kit,task));
CREATE TABLE IF NOT EXISTS review_pdf(digest TEXT PRIMARY KEY, content BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS bom_document(project TEXT NOT NULL REFERENCES project(id), revision INTEGER NOT NULL,
 task TEXT NOT NULL, kit TEXT NOT NULL, digest TEXT NOT NULL REFERENCES review_pdf(digest), title TEXT NOT NULL,
 PRIMARY KEY(project,revision,kit,task,digest));
CREATE TABLE IF NOT EXISTS access(hash TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES project(id),
 kind TEXT NOT NULL, expires REAL NOT NULL);
"""
COLUMNS = (          # (16 Dec: one list, read by outdated and written by initialize) columns added after their table: an older database gets them
    ('project', 'generator', "TEXT NOT NULL DEFAULT 'claude'"),
    ('project', 'archived', 'REAL'),          # (12 Dec) archived: hidden from the Projects page, restored from its Archived list
    ('project', 'untitled', 'INTEGER'),          # (13 Dec) 1: the placeholder name, until the brief agent's title or the owner's own name
    ('project_message', 'provider', "TEXT NOT NULL DEFAULT 'claude'"),
    ('project_message', 'worker_pid', 'INTEGER'),
)
QUEUE_INDEX = 'CREATE INDEX IF NOT EXISTS project_queue_state ON project_message(project,state,id)'
BOARD_BRIEF = 'board-brief'          # (the board's seed note, its brief)
CREATED = re.compile(r'CREATE\s+(?:UNIQUE\s+)?(TABLE|VIEW|INDEX|TRIGGER)\s+IF\s+NOT\s+EXISTS\s+(\w+)', re.I)
NAMESPACE = {'TABLE': ('table', 'view'), 'VIEW': ('table', 'view'), 'INDEX': ('index',), 'TRIGGER': ('trigger',)}          # (where SQLite looks the name up)


def missing_schema(db, script):
    """(16 Dec) the statements of a schema script (CREATE ... IF NOT EXISTS <name>, ';' between them) whose table or index is not there yet.
    It only reads (sqlite_master). A statement of another form is always listed: it runs, as before"""
    have = {}
    for kind, name in db.execute('SELECT type,name FROM sqlite_master'):
        have.setdefault(kind, set()).add(name.lower())
    out = []
    for statement in filter(None, (s.strip() for s in script.split(';'))):
        m = CREATED.match(statement)
        if not m or not any(m[2].lower() in have.get(kind, ()) for kind in NAMESPACE[m[1].upper()]):
            out.append(statement)
    return out


def create_missing(db, script):
    """(16 Dec) a module's ensure(): only what missing_schema lists runs, so when every table is there nothing is written and no write lock
    is asked for. (SQLite's CREATE ... IF NOT EXISTS of a table that is there takes no lock either: reading first makes that plain and checkable)"""
    for statement in missing_schema(db, script):
        db.execute(statement)


def outdated(db):
    """(16 Dec) what initialize() still has to write, found by reading only (sqlite_master, PRAGMA table_info, the board's two seed rows):
    a missing table or index, a column an older database lacks, a seed row -> their names, [] when nothing is missing"""
    import cad_history, project_brief, project_concepts, project_deliverables, project_questions
    out = []
    for statement in missing_schema(db, ';'.join((SCHEMA, cad_history.SCHEMA, project_brief.SCHEMA, project_questions.SCHEMA, project_concepts.SCHEMA,
                                                   project_deliverables.SCHEMA, QUEUE_INDEX))):
        m = CREATED.match(statement)
        out.append(m[1].lower() + ' ' + m[2] if m else statement[:80])
    tables = {row[0] for row in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}          # (a table missing is listed above: its columns and rows come with it)
    for table, field, _ in COLUMNS:
        if table in tables and field not in {row[1] for row in db.execute('PRAGMA table_info(' + table + ')')}:
            out.append(table + '.' + field)
    if 'project' in tables and not db.execute('SELECT 1 FROM project WHERE id=?', (BOARD,)).fetchone():
        out.append('project ' + BOARD)
    if 'entry' in tables and not db.execute('SELECT 1 FROM entry WHERE id=?', (BOARD_BRIEF,)).fetchone():
        out.append('entry ' + BOARD_BRIEF)
    return out


def initialize():
    """(16 Dec) first it only reads (outdated): when nothing is missing it writes nothing and takes no write lock. An agent's CAD step holds
    that lock for its whole rebuild (cad_batch.design_step -> cad_history.kernel, up to 240 s): a start or a RESTART (serve.py's os.execv runs
    main() again) that wrote here on every start waited 10 s, failed with 'database is locked' and the builder ended. A fresh install or an
    upgrade (a new table, column or index) writes as before. Every write below must also be found by outdated() (put it in COLUMNS or a
    SCHEMA, or add its read there): one that outdated() cannot see would run on a fresh install only, never on an existing database"""
    ROOT.mkdir(mode=0o700, parents=True, exist_ok=True)
    (ROOT / 'media').mkdir(exist_ok=True)
    with database() as db:
        if not outdated(db):
            return
        import cad_history
        import project_brief
        db.executescript(SCHEMA + cad_history.SCHEMA + project_brief.SCHEMA)
        import project_concepts, project_deliverables, project_questions          # (9 Dec: typed questions, concepts, the definition of done)
        for module in (project_questions, project_concepts, project_deliverables):
            module.ensure(db)
        db.execute('BEGIN IMMEDIATE')
        for table, field, definition in COLUMNS:
            if field not in {row['name'] for row in db.execute('PRAGMA table_info('+table+')')}:
                db.execute(f'ALTER TABLE {table} ADD COLUMN {field} {definition}')
        db.execute(QUEUE_INDEX)
        import example_edition          # (12 Dec) the public tree's example names itself (v10/example.json); without one, the defaults below
        edition = example_edition.load() or {}
        db.execute('INSERT OR IGNORE INTO project(id,name,created) VALUES(?,?,?)', (BOARD, edition.get('name') or 'Folding Board V9', 0))
        db.execute('INSERT OR IGNORE INTO entry VALUES(?,?,?,?,?,?,?)',
                   (BOARD_BRIEF, BOARD, 'note', edition.get('brief') or 'Build a folding electric longboard. The current V9 design, analysis, parts list and assembly guide are in the design workspace.', None, None, 0))
        # (12 Dec) the board's console messages are no longer imported into its brief (project_brief.capture_console)


@contextmanager
def database():
    db = sqlite3.connect(str(ROOT / 'index.sqlite'), timeout=10)
    db.row_factory = sqlite3.Row
    try:
        db.execute('PRAGMA foreign_keys=ON')
        # (16 Dec) a long write (an agent's CAD step: its revisions and meshes, held up to 240 s a rebuild) keeps its pages in memory until its
        # commit. With SQLite's default a write bigger than its cache (2 MB in the agents' Python: two or three board revisions) spills to the
        # file and takes the EXCLUSIVE lock early: no other connection could even read until that commit (every page, and the builder's start)
        db.execute('PRAGMA cache_spill=OFF')
        with db:
            yield db
    finally:
        db.close()


def would_write(db, step, *args):
    """(16 Dec) would step(db, *args) write to the database? It runs read-only first (PRAGMA query_only): its first write stops it at once
    ('attempt to write a readonly database'), before any lock is asked for, and nothing of it is kept. Outside a transaction only, and
    only for a step whose first effect is a database write (a file or a process only after one) -> True when it writes"""
    if db.in_transaction:
        raise RuntimeError('would_write: outside a transaction only.')
    db.execute('PRAGMA query_only=ON')
    try:
        step(db, *args)
        return False
    except sqlite3.OperationalError as exc:
        if 'readonly' not in str(exc):
            raise
        return True
    finally:
        if db.in_transaction:
            db.rollback()
        db.execute('PRAGMA query_only=OFF')


@contextmanager
def guide_lock(output):
    """Render a revision only once when two browser requests arrive together."""
    with output.with_suffix(output.suffix+'.lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def clean(value, limit, label):
    if not isinstance(value, str) or not 0 < len(value.strip()) <= limit:
        raise ValueError(f'Enter {label} (up to {limit} characters).')
    return value.strip()


def uid():
    return secrets.token_hex(10)


def preview_stamp(pid, revision):
    # A reviewed pose or appearance can arrive just after its CAD transaction.
    folder = ROOT / 'reviews' / pid / str(revision)
    stamps = []
    for name in ('riding.json.gz', 'appearance.json', 'motion.json'):
        try:
            stat = (folder/name).stat()
            stamps.extend((stat.st_mtime_ns, stat.st_size))
        except FileNotFoundError:
            stamps.append(0)
    return '3-' + '-'.join(map(str, stamps))


def preview_url(pid, revision):
    if revision:
        return f'/p/{pid}/preview?rev={revision}&v={preview_stamp(pid, revision)}'
    return '/p/folding-board/preview' if pid == BOARD else None


def projects(db):
    # (14 Dec, after review) a question's picture (kind 'frame': a frame of a video or a render) is never counted, nor the preview: that is the owner's own picture
    rows = [dict(row) for row in db.execute("""SELECT p.*,
        (SELECT max(id) FROM cad_revision WHERE project=p.id) AS revision,
        (SELECT count(*) FROM entry WHERE project=p.id AND kind!='frame') AS entries,
        (SELECT COUNT(*) - COUNT(DISTINCT CASE WHEN kind='note' THEN 1 END) FROM entry WHERE project=p.id AND kind!='frame') AS reference_count,
        (SELECT id FROM entry WHERE project=p.id AND kind!='frame' AND mime LIKE 'image/%' ORDER BY created DESC LIMIT 1) AS preview,
        (SELECT count(*) FROM question WHERE project=p.id AND value IS NULL) AS pending
        FROM project p ORDER BY created DESC""")]
    try:          # (16 Dec) what waits for the owner, as NEEDS YOU counts it: the open questions of open batches and the cards asked outside a batch
        waiting = dict(db.execute(WAITING).fetchall())
    except sqlite3.Error:
        waiting = None
    typed = {}
    if waiting is None:
        try:          # (9 Dec) typed questions waiting for the owner count as pending too
            typed = dict(db.execute("SELECT project,count(*) FROM ask_item WHERE kind<>'number' AND answered IS NULL GROUP BY project").fetchall())
        except sqlite3.Error:
            pass
    for item in rows:
        item['modelPreview'] = preview_url(item['id'], item['revision'])
        item['pending'] = waiting.get(item['id'], 0) if waiting is not None else item['pending'] + typed.get(item['id'], 0)
    return rows


WAITING = """SELECT project,count(*) FROM (
    SELECT q.project FROM question q WHERE q.value IS NULL AND NOT EXISTS (SELECT 1 FROM ask_item i WHERE i.question=q.id)
    UNION ALL
    SELECT i.project FROM ask_item i JOIN ask_batch b ON b.id=i.batch
    WHERE b.state='open' AND i.answered IS NULL AND i.assumed IS NULL AND (i.kind<>'number' OR (SELECT value FROM question WHERE id=i.question) IS NULL)
) GROUP BY project"""


def project(db, pid):
    row = db.execute('SELECT * FROM project WHERE id=?', (pid,)).fetchone()
    if row is None:
        raise LookupError('Project not found.')
    return dict(row)


def detail(db, pid):
    result = project(db, pid)
    result['entries'] = [dict(r) for r in db.execute("SELECT * FROM entry WHERE project=? AND kind!='frame' ORDER BY created DESC", (pid,))]
    try:          # (12 Dec) a card asked twice took the owner's one answer (project_questions.settle): only the original shows
        rows = db.execute('SELECT * FROM question WHERE project=? AND id NOT IN (SELECT id FROM ask_same WHERE project=?) ORDER BY value IS NOT NULL, created DESC', (pid, pid)).fetchall()
    except sqlite3.OperationalError:
        rows = db.execute('SELECT * FROM question WHERE project=? ORDER BY value IS NOT NULL, created DESC', (pid,)).fetchall()
    result['questions'] = [dict(r) for r in rows]
    for q in result['questions']:
        q['points'] = json.loads(q['points']) if q['points'] else None
        q['quantity'] = quantities.spec(q['guide'])
        q['kind'] = 'number'
    import project_questions          # (9 Dec) the open typed questions (choice, yes/no, text, photo, location) after the measurement cards
    open_typed = project_questions.open_for_detail(db, pid)
    first_answered = next((i for i, q in enumerate(result['questions']) if q['value'] is not None), len(result['questions']))
    result['questions'][first_answered:first_answered] = open_typed
    return result


def agent_detail(db, pid):
    import project_brief
    result = detail(db, pid)
    record=project_brief.snapshot(db,pid)
    result['workingBrief']=project_brief.record_for_agent(record,db) if record is not None else None
    import project_questions          # (12 Dec) the owner's confirmed answers: final, never asked again
    result['confirmed']=project_questions.confirmed_list(db,pid)
    for e in result['entries']:
        if e['kind'] in ('media', 'file'):          # (13 Dec: 'file', an attachment that is not a picture or a video)
            e['file'] = str(ROOT / 'media' / e['id'])
    return result


def generator(value):
    if value not in ('claude','codex'):
        raise ValueError('Choose Claude or Codex.')
    return value


def archive(db, pid, archived=True):
    """(12 Dec) archiving hides a project from the Projects page; its Archived list restores it. Nothing else changes."""
    project(db, pid)
    if type(archived) is not bool:
        raise ValueError('archived: true or false.')
    db.execute('UPDATE project SET archived=? WHERE id=?', (time.time() if archived else None, pid))
    return dict(id=pid, archived=archived)


PLACEHOLDER = 'New project'


def create(db, name=None, provider='claude'):
    """(13 Dec: a project's title and brief come from what the user gives) no name: the placeholder, until the brief agent names the project
    from the owner's inputs (retitle) or the owner renames it"""
    pid = uid()
    db.execute('INSERT INTO project(id,name,created,generator,untitled) VALUES(?,?,?,?,?)',
               (pid, PLACEHOLDER if name is None else clean(name, 100, 'a project name'), time.time(), generator(provider), 1 if name is None else None))
    return pid


def rename(db, pid, name):
    """the owner's own name: the agent's title never replaces it"""
    project(db, pid)
    if pid == BOARD:
        raise ValueError('The board keeps its name.')
    name = ' '.join(clean(name, 100, 'a project name').split())
    db.execute('UPDATE project SET name=?,untitled=NULL WHERE id=?', (name, pid))
    return dict(id=pid, name=name)


def retitle(db, pid, title):
    """the brief agent's title from the owner's inputs: it replaces the placeholder only (never a name the owner gave) -> True when applied"""
    if not isinstance(title, str) or not title.strip():
        return False
    title = ' '.join(title.strip().strip('"\'“”‘’').split())[:60].strip()
    return bool(title) and db.execute('UPDATE project SET name=?,untitled=NULL WHERE id=? AND untitled=1', (title, pid)).rowcount > 0


def delete(db, pid):
    """(13 Dec: projects can be deleted) an archived project and everything that is only its: its rows in every
    table, its uploads, its folders. Never the board; never under a running turn. Commits. (13 Dec, later: a new project's agent starts with
    Send, new-project.js) a turn only queued goes with it; a running one is stopped by this Delete, and the next Delete removes the project."""
    if pid == BOARD:
        raise ValueError('The board cannot be deleted.')
    if not project(db, pid).get('archived'):
        raise Conflict('Archive the project before deleting it.')
    if db.execute("SELECT 1 FROM project_message WHERE project=? AND state='pending' LIMIT 1", (pid,)).fetchone():
        import project_queue
        project_queue.stop(db, pid)
        db.commit()
        raise Conflict('Its agent is stopping: delete it again in a moment.')
    if not db.in_transaction:
        db.execute('BEGIN IMMEDIATE')
    db.execute('PRAGMA defer_foreign_keys=ON')          # (inside the transaction, where it holds: every row of it goes at once, so the order of the tables does not matter)
    uploads = [r[0] for r in db.execute("SELECT id FROM entry WHERE project=? AND kind IN ('media','file','frame')", (pid,))]
    tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    if 'research_media' in tables:
        uploads += [r[0] for r in db.execute('SELECT id FROM research_media WHERE project=?', (pid,))]
    revisions, messages = '(SELECT id FROM cad_revision WHERE project=?)', '(SELECT id FROM project_message WHERE project=?)'
    for table, key, owner in (('cad_undo_move', 'revision', revisions), ('cad_surface_check', 'revision', revisions), ('cad_service_check', 'revision', revisions),
                              ('brief_prompt', 'message', messages), ('project_message_artifact', 'message', messages)):
        if table in tables:
            db.execute(f'DELETE FROM {table} WHERE {key} IN {owner}', (pid,))
    for table in tables:
        if table != 'project' and 'project' in {c[1] for c in db.execute(f'PRAGMA table_info({table})')}:
            db.execute(f'DELETE FROM {table} WHERE project=?', (pid,))
    db.execute('DELETE FROM project WHERE id=?', (pid,))
    for table, owner in (('review_pdf', 'bom_document'), ('assembly_review_data', 'bom_assembly_review')):          # (a stored PDF no other project uses)
        db.execute(f'DELETE FROM {table} WHERE digest NOT IN (SELECT digest FROM {owner})')
    db.commit()
    for eid in uploads:
        for file in [ROOT / 'media' / eid, *(ROOT / 'media').glob(eid + '.*')]:
            file.unlink(missing_ok=True)
    for folder in ('workspaces', 'reviews', 'guides', 'previews', 'chats', 'supplier-document-checks'):
        shutil.rmtree(ROOT / folder / pid, ignore_errors=True)
    model_path(pid).unlink(missing_ok=True)
    return dict(id=pid, deleted=True)


def entry(db, pid, eid, kind, content, mime=None, size=None):
    db.execute('INSERT INTO entry VALUES(?,?,?,?,?,?,?)', (eid, pid, kind, content, mime, size, time.time()))


def model_path(pid):
    return ROOT / 'models' / (pid + '.html')


def attach_model(db, pid, source):
    project(db, pid)
    if pid == BOARD:
        raise ValueError('The Folding Board uses its live design workspace.')
    if source.suffix.lower() not in ('.html', '.htm') or not source.is_file():
        raise ValueError('Choose a self-contained HTML design export.')
    dest = model_path(pid)
    dest.parent.mkdir(exist_ok=True)
    with source.open('rb') as src, tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as out:
        tmp = Path(out.name)
        try:
            shutil.copyfileobj(src, out)
            out.close()
            from project_import import import_if_needed
            import_if_needed(db,pid,tmp)
            tmp.replace(dest)
        finally:
            tmp.unlink(missing_ok=True)
    return {'project':pid, 'viewer':'/p/' + pid + '/', 'attachment':'/p/' + pid + '/model-file'}


def ask(db, pid, title, instructions, guide, unit=None, photo=None, points=None):
    project(db, pid)
    if not db.execute('SELECT 1 FROM entry WHERE project=? LIMIT 1', (pid,)).fetchone():
        raise ValueError('Add the project brief first.')
    quantity=quantities.spec(guide)
    unit=quantity['units'][0] if unit is None else unit
    if unit not in quantity['units']:raise ValueError('Choose a supported unit for '+quantity['title'].lower()+'.')
    import project_questions          # (12 Dec) a measurement the owner confirmed is final, and one already asked waits for its answer
    project_questions.refuse_again(db, pid, 'number', title)
    if photo is not None or points is not None:
        if not db.execute("SELECT 1 FROM entry WHERE id=? AND project=? AND mime LIKE 'image/%'", (photo, pid)).fetchone():
            raise ValueError('Choose a photo from this project.')
        quantities.validate_points(quantity['kind'],points)
    qid = uid()
    db.execute('INSERT INTO question(id,project,title,instructions,guide,photo,points,unit,created) VALUES(?,?,?,?,?,?,?,?,?)',
               (qid, pid, clean(title, 160, 'a measurement name'), '' if not instructions and photo else clean(instructions, 2000, 'measuring instructions'),          # (14 Dec: its picture may say it all)
                guide, photo, json.dumps(points) if points else None, unit, time.time()))
    return qid


class Conflict(ValueError):
    pass


def answer(db, pid, data):
    value, unit, rev = data.get('value'), data.get('unit'), data.get('revision')
    if type(rev) is not int:raise ValueError('Supply the saved answer revision.')
    existing=db.execute('SELECT title,guide,value,answer_unit,revision,photo,points FROM question WHERE project=? AND id=?',(pid,data.get('id'))).fetchone()
    if not existing or existing['revision']!=rev:raise Conflict('This measurement changed. Review the saved answer and try again.')
    quantities.validate_value(value,unit,quantities.spec(existing['guide']))
    updated = db.execute('UPDATE question SET value=?,answer_unit=?,revision=revision+1 WHERE id=? AND project=? AND revision=?',
                         (value, unit, data.get('id'), pid, rev))
    if not updated.rowcount:
        raise Conflict('This measurement changed. Review the saved answer and try again.')
    import project_brief
    qid=data['id']
    def reading(number,unit):
        displayed=quantities.display(number,unit)
        return dict(question=qid,title=existing['title'],value=number,unit=unit,photo=existing['photo'],
                    points=json.loads(existing['points']) if existing['points'] else None,text=f"{existing['title']}: {displayed}")
    if existing['value'] is not None:
        project_brief.remember(db,pid,'measurement',f'measurement:{qid}:{rev}',reading(existing['value'],existing['answer_unit']))
    project_brief.remember(db,pid,'measurement',f'measurement:{qid}:{rev+1}',reading(value,unit))
    import project_questions          # (12 Dec) the same measurement asked again before this answer reached it takes this answer
    project_questions.settle(db,pid)


def digest(key):
    return hashlib.sha256(key.encode()).hexdigest()


def access_key(db, pid, kind, ttl):
    key = secrets.token_urlsafe(32)
    db.execute('DELETE FROM access WHERE expires < ?', (time.time(),))
    db.execute('INSERT INTO access VALUES(?,?,?,?)', (digest(key), pid, kind, time.time()+ttl))
    return key


def authorized(db, pid, key, kind):
    return bool(key and db.execute('SELECT 1 FROM access WHERE hash=? AND project=? AND kind=? AND expires>?',
                                   (digest(key), pid, kind, time.time())).fetchone())


def redeem(db, pid, code):
    for invite,session in [('workspace-invite','workspace'),('invite','phone')]:
        used=db.execute("DELETE FROM access WHERE hash=? AND project=? AND kind=? AND expires>?",(digest(code),pid,invite,time.time()))
        if used.rowcount:return access_key(db,pid,session,30*86400)
    raise ValueError('This QR link expired or was used. Scan a new code from this project.')



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('list')
    show = sub.add_parser('show')
    show.add_argument('project')
    attach = sub.add_parser('attach-model', help='Publish this project’s generated, self-contained HTML design viewer.')
    attach.add_argument('project')
    attach.add_argument('file', type=Path)
    evidence = sub.add_parser('attach-bom-pdf', help='Attach a review PDF to an open BOM item at one saved CAD revision.')
    evidence.add_argument('project')
    evidence.add_argument('revision', type=int)
    evidence.add_argument('task', help='Key from the project BOM')
    evidence.add_argument('file', type=Path)
    evidence.add_argument('--title', required=True)
    evidence.add_argument('--kit', choices=('mine','public'), default='mine')
    request = sub.add_parser('ask', help='Publish a measurement card to this project and its phones.')
    request.add_argument('project')
    request.add_argument('title')
    request.add_argument('instructions')
    request.add_argument('--guide', choices=GUIDES, required=True)
    request.add_argument('--unit', choices=UNITS)
    request.add_argument('--photo', help='Image entry ID from show')
    request.add_argument('--points', type=float, nargs='+', metavar='COORD')
    shelve = sub.add_parser('archive', help='Hide a project from the Projects page (its Archived list restores it).')
    shelve.add_argument('project')
    shelve.add_argument('--restore', action='store_true', help='Show it on the Projects page again.')
    args = parser.parse_args()
    initialize()
    with database() as db:
        if args.command == 'list':
            result = projects(db)
        elif args.command == 'attach-model':
            result = attach_model(db, args.project, args.file)
        elif args.command == 'attach-bom-pdf':
            import bom_tasks
            result = bom_tasks.attach_pdf(db,args.project,args.revision,args.kit,args.task,args.file,args.title)
        elif args.command == 'show':
            result = agent_detail(db, args.project)
        elif args.command == 'archive':
            result = archive(db, args.project, not args.restore)
        else:
            result = {'id': ask(db, args.project, args.title, args.instructions, args.guide, args.unit, args.photo, args.points)}
    if args.command == 'ask':
        import project_questions          # (16 Dec) the new card moves the questions' change marker: open pages show it at once
        project_questions.touch(args.project)
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == '__main__':
    main()
