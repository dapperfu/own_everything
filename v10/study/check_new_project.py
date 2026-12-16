"""(13 Dec) A new project starts from what the owner sends; the brief agent names it; the owner can rename it; an archived project can be
deleted. Served from this checkout on throw-away data (a loopback listener: this Mac); no agent runs (the generator is a recorder here).
  C1  POST /projects with no name: the placeholder name, waiting for the agent's, and the project's token for the uploads that follow
  C2  its inputs: a picture and a video (media), any other file (kept under its own name, saved, never shown in the page; the brief agent reads a
      text or PDF file), the words (a note): all in the brief's sources
  C3  POST brief/prepare starts the preparation (the generator is started for that version); the brief says 'preparing' until it ends
  C4  the preparation asks for a name only while the project has the placeholder; the name it returns replaces the placeholder and stays out of the
      brief; the owner's rename is never replaced by a later one; the board keeps its name
  C5  Delete: refused for the board and for a project not archived; a running agent is stopped by it first (13 Dec, later); an archived project goes with its rows in every table,
      its uploads and its folders; another project's rows, folders and a PDF it shares stay
Run: python3 v10/study/check_new_project.py"""
import asyncio
import http.client
import json
import os
import re
import stat
import sys
import tempfile
import threading
import time
import zlib
from pathlib import Path
from unittest.mock import patch

WORK = Path(__file__).resolve().parents[1] / 'work'
tmp = Path(tempfile.mkdtemp(prefix='new-project-'))
calls = tmp / 'generator-calls.txt'
recorder = tmp / 'generator'
recorder.write_text('#!/bin/sh\necho "$@" >> "%s"\n' % calls)
recorder.chmod(recorder.stat().st_mode | stat.S_IXUSR)
os.environ.update(BOARD_WORK_DATA=str(tmp / 'data'), BOARD_WORK_EVENTS=str(tmp / 'events.jsonl'), BOARD_CONSOLE='off', BOARD_GENERATOR_PYTHON=str(recorder))
sys.path.insert(0, str(WORK))
import projects as P  # noqa: E402
import project_brief  # noqa: E402
import brief_editor  # noqa: E402
import serve  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402

fails = []


def check(name, ok, why=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else ': ' + str(why)), flush=True)
    if not ok: fails.append(name)


P.initialize()
mac = ThreadingHTTPServer(('127.0.0.1', 0), serve.Handler); mac.daemon_threads = True; mac.lan = False
threading.Thread(target=mac.serve_forever, daemon=True).start()
PORT = mac.server_address[1]


def call(method, path, body=None, headers=None):
    c = http.client.HTTPConnection('127.0.0.1', PORT, timeout=60)
    h = dict(headers or {})
    if isinstance(body, (dict, list)): body = json.dumps(body).encode(); h.setdefault('Content-Type', 'application/json')
    c.request(method, path, body, h)
    r = c.getresponse(); data = r.read(); c.close()
    return r.status, {k.lower(): v for k, v in r.getheaders()}, data


def as_json(data):
    try: return json.loads(data)
    except ValueError: return {}


st, _, page = call('GET', '/projects')
library = re.search(rb'name="project-token" content="([^"]+)"', page).group(1).decode()

# C1 a project with no name
st, _, raw = call('POST', '/projects', {}, {'X-Project-Token': library}); made = as_json(raw)
pid, token = made.get('id', ''), made.get('token', '')
with P.database() as db: row = P.project(db, pid) if pid else {}
check('C1 POST /projects with no name: the placeholder, waiting for the agent\'s name, and the project\'s token',
      st == 201 and row.get('name') == P.PLACEHOLDER == 'New project' and row.get('untitled') == 1 and len(token) == 64, (st, made, row))
st, _, raw = call('POST', '/projects', {'name': 'Named by hand'}, {'X-Project-Token': library})
with P.database() as db: named = P.project(db, as_json(raw)['id'])
check('C1 a project made with a name keeps it (no agent name asked)', named['name'] == 'Named by hand' and named['untitled'] is None, named)

# C2 the inputs
PNG = bytes.fromhex('89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d4944415478da63f8cfc0f01f0005000201a0e6e4a20000000049454e44ae426082')
MP4 = bytes.fromhex('0000001c6674797069736f6d0000020069736f6d69736f326d703431') + bytes(64)
PDF = b'%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n'
TXT = b'The wall is plaster over brick.\n'
ids = {}
for name, data in (('sketch.png', PNG), ('video-2026-12-13-180000.mp4', MP4), ('datasheet.pdf', PDF), ('wall notes.txt', TXT)):
    st, _, raw = call('POST', '/p/%s/upload?name=%s' % (pid, name.replace(' ', '%20')), data, {'X-Project-Token': token, 'Content-Type': 'application/octet-stream'})
    ids[name] = as_json(raw).get('id')
    check('C2 %s is saved' % name, st == 201 and ids[name], (st, raw[:200]))
st, _, _ = call('POST', '/p/%s/notes' % pid, {'text': 'A wall shelf bracket for 20 kg of books.'}, {'X-Project-Token': token})
with P.database() as db:
    kinds = {r['content']: (r['kind'], r['mime']) for r in db.execute('SELECT * FROM entry WHERE project=?', (pid,))}
check('C2 a picture and a video are media, any other file is a file under its own name, the words a note',
      kinds == {'sketch.png': ('media', 'image/png'), 'video-2026-12-13-180000.mp4': ('media', 'video/mp4'), 'datasheet.pdf': ('file', 'application/pdf'),
                'wall notes.txt': ('file', 'text/plain'), 'A wall shelf bracket for 20 kg of books.': ('note', None)}, kinds)
st, hd, data = call('GET', '/p/%s/media/%s' % (pid, ids['wall notes.txt']))
check('C2 a file comes back as it was, saved under its own name (never shown in the page)',
      st == 200 and data == TXT and hd.get('content-disposition') == "attachment; filename*=UTF-8''wall%20notes.txt" and hd.get('x-content-type-options') == 'nosniff', (st, hd))
st, _, raw = call('POST', '/api/console/attachment?name=notes.txt', TXT, {'X-Board-Token': serve.TOKEN, 'Content-Type': 'application/octet-stream', 'Origin': 'http://127.0.0.1:%d' % PORT})
check('C2 the board console still takes pictures and videos only', st == 400, (st, raw[:160]))
st, _, raw = call('GET', '/p/%s/brief/record' % pid); record = as_json(raw)
check('C2 the brief\'s sources: the picture, the video, the two files and the words',
      sorted(s['kind'] for s in record.get('sources', [])) == ['file', 'file', 'media', 'media', 'note'] and record.get('state') == 'pending', record.get('sources'))
attached = {s['text']: s for s in record.get('sources', []) if s['kind'] == 'file'}
said, odd = brief_editor.file_text(attached['wall notes.txt']), brief_editor.file_text(dict(attached['wall notes.txt'], mime='application/zip'))
check('C2 the brief agent reads an attached text file, and says plainly when a kind of file cannot be read',
      said.endswith(TXT.decode().strip()) and said.startswith('wall notes.txt') and odd == 'wall notes.txt (application/zip): this kind of file cannot be read here.', (said, odd))

# C3 the preparation is started
st, _, raw = call('POST', '/p/%s/brief/prepare' % pid, {'version': record['version']}, {'X-Project-Token': token})
for _ in range(50):
    if calls.is_file() and calls.read_text().strip(): break
    time.sleep(0.1)
started = calls.read_text().split() if calls.is_file() else []
check('C3 brief/prepare starts the preparation of that version with the project\'s generator',
      st == 202 and started[1:4] == [pid, str(record['version']), 'claude'] and started[-1] == 'prepare' and started[0].endswith('brief_editor.py'), (st, started))
st, _, raw = call('GET', '/p/%s/brief/record' % pid)
check('C3 the brief says it is being prepared until the preparation ends', as_json(raw).get('state') == 'preparing', as_json(raw).get('state'))

# C4 the name from the preparation, and the owner's own
prompts = []


async def generate(prompt, instructions, tools, **kwargs):
    prompts.append(json.loads(prompt))
    return json.dumps(dict(requirements=[dict(text='Hold 20 kg of books.', sources=[prompts[-1]['ownerInputs'][-1]['key']])], open=[], title='Shelf bracket'))
with P.database() as db:
    plain = P.create(db); P.entry(db, plain, P.uid(), 'note', 'A small hook for keys.'); db.commit()
    items = project_brief.sources(db, plain)
with patch('codex_generator.generate', generate):
    asked = asyncio.run(brief_editor.synthesis(plain, 'codex', items, None))
    with P.database() as db: P.rename(db, plain, 'Key hook'); db.commit()
    asyncio.run(brief_editor.synthesis(plain, 'codex', items, None))
check('C4 the preparation asks for a name while the project has the placeholder, and only then',
      prompts[0].get('titleWanted') is True and 'titleWanted' not in prompts[1] and asked.get('title') == 'Shelf bracket', [list(p) for p in prompts])
titles = iter(['"Wall shelf bracket"', 'Another name'])


async def prepared(project, provider, sources, previous):
    return dict(requirements=[dict(text='Hold 20 kg of books.', sources=[sources[-1]['key']])], open=[], title=next(titles))
with patch.object(brief_editor, 'synthesis', prepared):
    out = asyncio.run(brief_editor.prepare(pid, record['version'], 'claude'))
with P.database() as db:
    row = P.project(db, pid); saved = db.execute('SELECT synthesis FROM brief_version WHERE project=? AND version=?', (pid, record['version'])).fetchone()[0]
check('C4 the name the preparation returns replaces the placeholder (as a name: no quotes) and stays out of the brief',
      row['name'] == 'Wall shelf bracket' and row['untitled'] is None and 'title' not in json.loads(saved) and out['requirements']['requirements'], (row, saved))
st, _, raw = call('POST', '/p/%s/rename' % pid, {'name': '  My   bookshelf bracket '}, {'X-Project-Token': token})
with P.database() as db:
    P.entry(db, pid, P.uid(), 'note', 'Make it white.'); db.commit()
    later = project_brief.view(db, pid)['version']; db.commit()
with patch.object(brief_editor, 'synthesis', prepared):
    asyncio.run(brief_editor.prepare(pid, later, 'claude'))
with P.database() as db:
    row = P.project(db, pid); refused = P.retitle(db, pid, 'Yet another name')
check('C4 the owner renames it; a later name from the preparation never replaces the owner\'s',
      st == 200 and as_json(raw) == {'id': pid, 'name': 'My bookshelf bracket'} and row['name'] == 'My bookshelf bracket' and row['untitled'] is None and refused is False, (st, raw, row))
st, _, raw = call('POST', '/p/folding-board/rename', {'name': 'Other'}, {'X-Project-Token': serve.project_http.scoped_token(serve.TOKEN, 'folding-board')})
check('C4 the board keeps its name', st == 400 and as_json(raw).get('error') == 'The board keeps its name.', (st, raw))

# C5 Delete
def delete(project):
    st, _, raw = call('POST', '/projects/delete', {'id': project}, {'X-Project-Token': library})
    return st, as_json(raw).get('error') or as_json(raw)


check('C5 the board cannot be deleted', delete('folding-board') == (400, 'The board cannot be deleted.'), delete('folding-board'))
check('C5 a project that is not archived is not deleted', delete(pid) == (409, 'Archive the project before deleting it.'), delete(pid))
import project_queue as Q  # noqa: E402
with P.database() as db:
    P.archive(db, pid, True)
    mid, _ = Q.enqueue(db, pid, 'Make the bracket.', 'new-project-check-1', 'claude', source_text='Make the bracket.', attachments=[ids['sketch.png']])
    db.commit()
with P.database() as db:          # (13 Dec, later: a new project's agent starts with Send) its turn running: Delete stops it first
    db.execute("UPDATE project_message SET state='pending' WHERE id=?", (mid,))
    db.commit()
check('C5 a project whose agent runs: Delete stops it and says to delete again', delete(pid) == (409, 'Its agent is stopping: delete it again in a moment.')
      and Q.stop_asked(pid, mid), delete(pid))
other = named['id']
with P.database() as db:
    db.execute("UPDATE project_message SET state='done' WHERE id=?", (mid,))
    project_brief.turn_version(db, pid, mid)          # (a turn pinned to a brief version: rows that point at the project's message and brief, in tables made after them)
    db.execute('INSERT INTO project_message_artifact VALUES(?,?,?)', (mid, '/p/%s/x' % pid, 'x'))
    P.ask(db, pid, 'Wall thickness', 'Measure the wall', 'spacing', 'mm')
    P.access_key(db, pid, 'workspace', 600); P.access_key(db, other, 'workspace', 600)
    for project, rid in ((pid, 900001), (other, 900002)):
        db.execute('INSERT INTO cad_revision(id,project,parent,actor,message,created,snapshot,changed) VALUES(?,?,?,?,?,?,?,?)',
                   (rid, project, None, 'check', 'check', time.time(), zlib.compress(b'{"parts":{}}'), '[]'))
        db.execute('INSERT INTO cad_service_check VALUES(?,?,?,?)', (rid, 'reach', 's', '{}'))
    db.executemany('INSERT INTO review_pdf VALUES(?,?)', [('only-it', b'%PDF'), ('shared', b'%PDF')])
    db.executemany('INSERT INTO bom_document VALUES(?,?,?,?,?,?)', [(pid, 900001, 't', 'mine', 'only-it', 'x'), (pid, 900001, 't', 'mine', 'shared', 'x'), (other, 900002, 't', 'mine', 'shared', 'x')])
    db.commit()
root = P.ROOT
for project in (pid, other):
    for folder in ('workspaces', 'reviews', 'guides', 'previews', 'chats', 'supplier-document-checks'):
        (root / folder / project / 'x').mkdir(parents=True, exist_ok=True)
    P.model_path(project).parent.mkdir(exist_ok=True); P.model_path(project).write_text('<html></html>')
(root / 'media' / (ids['sketch.png'] + '.console.png')).write_bytes(PNG)
uploads = [root / 'media' / eid for eid in ids.values()] + [root / 'media' / (ids['sketch.png'] + '.console.png')]
st, answer = delete(pid)
with P.database() as db:
    tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    left = {t: n for t in tables if 'project' in {c[1] for c in db.execute('PRAGMA table_info(%s)' % t)}
            for n in [db.execute('SELECT count(*) FROM %s WHERE %s=?' % (t, 'id' if t == 'project' else 'project'), (pid,)).fetchone()[0]] if n}
    by_message = db.execute('SELECT (SELECT count(*) FROM brief_prompt WHERE message=?)+(SELECT count(*) FROM project_message_artifact WHERE message=?)', (mid, mid)).fetchone()[0]
    by_revision = db.execute('SELECT count(*) FROM cad_service_check WHERE revision=900001').fetchone()[0]
    pdfs = sorted(r[0] for r in db.execute("SELECT digest FROM review_pdf WHERE digest IN ('only-it','shared')"))
    kept = (db.execute('SELECT count(*) FROM cad_service_check WHERE revision=900002').fetchone()[0], db.execute('SELECT count(*) FROM access WHERE project=?', (other,)).fetchone()[0],
            db.execute('SELECT count(*) FROM bom_document WHERE project=?', (other,)).fetchone()[0])
check('C5 Delete removes an archived project and its rows in every table', st == 200 and answer == {'id': pid, 'deleted': True} and not left and not by_message and not by_revision,
      (st, answer, left, by_message, by_revision))
check('C5 its uploads and its folders are gone', not any(f.exists() for f in uploads) and not P.model_path(pid).exists() and
      not any((root / folder / pid).exists() for folder in ('workspaces', 'reviews', 'guides', 'previews', 'chats', 'supplier-document-checks')), [str(f) for f in uploads if f.exists()])
check('C5 another project\'s rows, folders and the PDF it shares stay', pdfs == ['shared'] and kept == (1, 1, 1) and (root / 'workspaces' / other / 'x').is_dir() and P.model_path(other).is_file(), (pdfs, kept))
st, _, _ = call('GET', '/p/%s/detail' % pid)
check('C5 its page is gone', st == 404, st)
mac.shutdown()
print(('%d failed' % len(fails)) if fails else 'all passed', flush=True)
sys.exit(1 if fails else 0)
