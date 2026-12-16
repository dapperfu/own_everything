"""check_console_brief.py (12 Dec 2026) — D8: a console prompt never becomes the brief; the brief stays traceable to the owner's own inputs, and the console
never changes the requirements on its own. In a throwaway data folder (no model, no network):
  B1 a message typed in the board's console records nothing in the brief (no input, no snapshot entry): it only names its turn
  B2 the console prompts captured before stay in the database and are left out of the Inputs, the brief and its next version
  B3 the AI brief stays traceable: a fresh brief is made from the owner's inputs alone (no console key, no earlier brief that used one),
     and a requirement citing anything but a saved owner input is refused
  B4 what the console agent could change in a brief or the requirements: the dashboard's records (the projects database, the workspaces)
     and the requirement documents; console.py's edit hook asks the owner first (the ALLOW card), any other edit runs as before
  (console.py is read without starting it: the agent SDK is not needed.)
  python3 v10/study/check_console_brief.py      exit 0 when every case passes"""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))
os.environ['BOARD_WORK_DATA'] = tempfile.mkdtemp(prefix='console-brief-')
os.environ['BOARD_WORK_EVENTS'] = os.path.join(os.environ['BOARD_WORK_DATA'], 'events.jsonl')
import common as W  # noqa: E402
import projects as P  # noqa: E402
import project_brief as brief  # noqa: E402
import brief_editor  # noqa: E402

P.initialize()
failed = []


def case(name):
    def run(fn):
        try:
            fn()
            print('PASS', name)
        except Exception as exc:
            failed.append(name)
            print('FAIL', name, '·', type(exc).__name__, str(exc)[:400])
        return fn
    return run


snaps = Path(W.DATA) / 'snaps'
snaps.mkdir(parents=True, exist_ok=True)
shot = snaps / 'snap_20261212_101500_ab12.png'
shot.write_bytes(b'\x89PNG\r\n\x1a\nfixture')
with P.database() as db:
    P.entry(db, P.BOARD, P.uid(), 'note', 'The owner: keep the deck at 240 mm.')
    # what the legacy capture left (before 12 Dec): a console prompt as a brief input and its snapshot as a board media entry
    eid = hashlib.sha256(('board snapshot ' + shot.name).encode()).hexdigest()[:20]
    (P.ROOT / 'media' / eid).write_bytes(shot.read_bytes())
    db.execute('INSERT INTO entry VALUES(?,?,?,?,?,?,?)', (eid, P.BOARD, 'media', shot.name, 'image/png', 18, time.time()))
    brief.remember(db, P.BOARD, 'prompt', 'console:3:41', dict(text='why is the latch so stiff? make it 2 mm thinner', attachments=[eid]))
    # the brief version the legacy code made from them, with an AI brief that cited the console prompt
    old_sources = brief.sources(db, P.BOARD) + [dict(key='entry:' + eid, kind='media', id=eid, text=shot.name, mime='image/png', size=18, created=time.time()),
                                                 dict(key='console:3:41', kind='prompt', text='why is the latch so stiff? make it 2 mm thinner', attachments=[eid], created=time.time())]
    payload = brief.encoded(old_sources)
    db.execute('INSERT INTO brief_version(project,version,digest,sources,created,synthesis,provider) VALUES(?,?,?,?,?,?,?)',
               (P.BOARD, 1, hashlib.sha256(payload.encode()).hexdigest(), payload, time.time(),
                json.dumps(dict(requirements=[dict(text='Make the latch 2 mm thinner.', sources=['console:3:41'])], open=[])), 'claude'))
    db.commit()
    old = db.execute('SELECT * FROM brief_version WHERE project=? AND version=1', (P.BOARD,)).fetchone()
    old_sources = json.loads(old['sources'])
assert any(s['key'] == 'console:3:41' for s in old_sources), 'the fixture: an old version that used a console prompt'


@case('B1 a console message records nothing in the brief: no input, no snapshot entry; it only names its turn')
def b1():
    with P.database() as db:
        inputs = db.execute('SELECT count(*) FROM brief_input').fetchone()[0]
        entries = db.execute('SELECT count(*) FROM entry').fetchone()[0]
        key = brief.capture_console(db, dict(k='user', seq=77, c=4, t=time.time(), x='Make the deck 250 mm.\nSnapshot: ' + str(shot)))
        assert key == 'console:4:77', key
        assert db.execute('SELECT count(*) FROM brief_input').fetchone()[0] == inputs, 'no brief input'
        assert db.execute('SELECT count(*) FROM entry').fetchone()[0] == entries, 'no media entry'
        assert brief.capture_console(db, dict(k='t', seq=78, c=4, t=time.time(), x='reply')) is None, 'only the owner message names a turn'
        assert not any('250 mm' in str(s.get('text')) for s in brief.view(db, P.BOARD)['sources'])
        db.commit()


@case('B2 the console prompts captured before stay in the database and are left out of the Inputs, the brief and its next version')
def b2():
    with P.database() as db:
        assert db.execute("SELECT count(*) FROM brief_input WHERE source='console:3:41'").fetchone()[0] == 1, 'the data is kept'
        assert db.execute('SELECT count(*) FROM entry WHERE id=?', (eid,)).fetchone()[0] == 1, 'its snapshot too'
        now = brief.view(db, P.BOARD)
        keys = [s['key'] for s in now['sources']]
        assert not [k for k in keys if k.startswith('console:') or k == 'entry:' + eid], keys
        assert any(s['text'] == 'The owner: keep the deck at 240 mm.' for s in now['sources']), 'the owner inputs stay'
        assert now['version'] > old['version'], 'a new version without them'
        assert [s['key'] for s in brief.view(db, P.BOARD, old['version'])['sources']] == [s['key'] for s in old_sources], 'history unchanged'
        assert not [s for s in P.agent_detail(db, P.BOARD)['workingBrief']['inputs'] if s['key'].startswith('console:')], 'the agents read no console input'


@case('B3 the AI brief stays traceable: made from the owner inputs alone, never from a brief that used a console prompt; unknown sources refused')
def b3():
    seen = []

    async def compile_(pid, provider, items, previous):
        seen.append(([s['key'] for s in items], previous))
        return dict(requirements=[dict(text='Keep the deck at 240 mm.', sources=[items[0]['key']])], open=[])
    with P.database() as db:
        version = brief.view(db, P.BOARD)['version']
    with mock.patch.object(brief_editor, 'synthesis', compile_):
        out = asyncio.run(brief_editor.prepare(P.BOARD, version, 'claude'))
    keys, previous = seen[0]
    assert not [k for k in keys if k.startswith('console:')], keys
    assert previous is None, 'not built on the brief that cited a console prompt'
    assert all(k in keys for r in out['requirements']['requirements'] for k in r['sources'])
    try:
        brief_editor.validate(json.dumps(dict(requirements=[dict(text='Make the latch thinner.', sources=['console:3:41'])], open=[])), set(keys))
    except ValueError:
        pass
    else:
        raise AssertionError('a requirement citing a console prompt was accepted')


@case('B4 the console agent changes no brief or requirement by itself: those edits wait for the owner, others run as before')
def b4():
    repo = W.REPO
    guarded = [os.path.join(W.DATA, 'projects', 'index.sqlite'), str(P.ROOT / 'workspaces' / 'x' / 'work' / 'questions.json'),
               'docs/RULES.md', 'docs/STATUS.md', 'AGENTS.md', 'docs/NEXT.md', os.path.join(repo, 'docs', 'RULES.md')]
    for path in guarded:
        assert brief.requirement_store(path), path
    assert brief.requirement_store('../../docs/STATUS.md', os.path.join(repo, 'v10', 'work')), 'a path relative to the shell'
    link = Path(tempfile.mkdtemp()) / 'records'
    link.symlink_to(W.DATA)
    assert brief.requirement_store(str(link / 'projects' / 'index.sqlite')), 'a link into the records'
    for path in ('v10/work/serve.py', 'docs/LEARNINGS.md', 'v10/model/cad8.py', ''):
        assert not brief.requirement_store(path), path
    db_why, settings_why = brief.requirement_store(guarded[0]), brief.requirement_store(os.path.join(W.DATA, 'settings.json'))          # (the card names the file it changes)
    assert 'data/projects/index.sqlite' in db_why and 'briefs, answers and measurements' in db_why, db_why
    assert 'data/settings.json' in settings_why and 'briefs' not in settings_why, settings_why
    import console
    asked = []

    async def ask(self, n, x, d, why):
        asked.append((n, d, why))
        return False, 'not now'
    with mock.patch.object(console.Console, 'ask', ask):
        con = console.Console.__new__(console.Console)
        no = asyncio.run(con.pre_edit(dict(tool_name='Edit', tool_input=dict(file_path=os.path.join(repo, 'docs', 'RULES.md')), cwd=repo), 't1', None))
        assert no['hookSpecificOutput']['permissionDecision'] == 'deny' and asked and 'requirements' in asked[0][2], (no, asked)
        free = asyncio.run(con.pre_edit(dict(tool_name='Write', tool_input=dict(file_path=os.path.join(repo, 'v10', 'work', 'serve.py')), cwd=repo), 't2', None))
        assert free == {} and len(asked) == 1, 'an edit of the builder itself is not asked'
    options = console.Console.options.__code__.co_consts
    assert any('Edit|Write|MultiEdit|NotebookEdit' == c for c in options if isinstance(c, str)), 'the hook is registered for every edit tool'


print('console prompts and the brief: %d of 4 cases passed' % (4 - len(failed)))
sys.exit(1 if failed else 0)
