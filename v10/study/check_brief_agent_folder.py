"""check_brief_agent_folder.py (12 Dec 2026, NEXT 4.1b) — the agent that prepares a project's AI brief runs in a folder of its own.
Started without one, the Claude agent of brief_editor.py ran in the folder the dashboard was started in (the repository by default), so every
brief preparation showed in the board chat's VS Code view, which lists that folder's sessions. No model is called: the Agent SDK's query is a
stand-in that keeps the options it is given and answers one brief.
  B1 the Claude brief agent's cwd is its project's brief folder under the data folder: never the repository, never the process's own folder; it exists
  B2 each project has its own folder; the brief lock files stay in it; the agent's other options are unchanged (no tools, no settings files)
  B3 the brief that comes back is the stand-in's, validated as before
  B4 Settings' token table still counts a brief preparation, as 'brief': its session now sits under the brief folder's name (a throw-away HOME)
  /path/to/v10/work/.venv/bin/python v10/study/check_brief_agent_folder.py      (the Agent SDK's Python; a throw-away data folder)"""
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest import mock

HERE = Path(__file__).resolve().parent
WORK = HERE.parent / 'work'
REPO = HERE.parents[1]
if not os.environ.get('BOARD_WORK_DATA'):
    os.environ['BOARD_WORK_DATA'] = os.path.join(tempfile.mkdtemp(prefix='brief-folder-'), 'data')
DATA = Path(os.environ['BOARD_WORK_DATA']).resolve()
sys.path.insert(0, str(WORK))
import brief_editor as E  # noqa: E402
import claude_agent_sdk as sdk  # noqa: E402

SEEN = []
BRIEF = dict(requirements=[dict(text='The board folds in half.', sources=['entry:1'])], open=[], missing=[])


async def stand_in(prompt, options):
    SEEN.append(options)
    yield sdk.ResultMessage(subtype='success', duration_ms=1, duration_api_ms=1, is_error=False, num_turns=1, session_id='brief', result=json.dumps(BRIEF))


def inside(path, folder):
    path, folder = Path(path).resolve(), Path(folder).resolve()
    return path == folder or folder in path.parents


items = [dict(key='entry:1', id='1', kind='text', text='It must fold in half.')]
projects = ('a1b2c3d4e5f6a7b8c9d0', 'f0e9d8c7b6a5f4e3d2c1')
with mock.patch.object(sdk, 'query', stand_in):
    results = [asyncio.run(E.synthesis(pid, 'claude', items, None)) for pid in projects]

assert len(SEEN) == 2, 'one agent run per brief: %d' % len(SEEN)
folders = [Path(str(o.cwd or '')) for o in SEEN]
for pid, o, folder in zip(projects, SEEN, folders):
    assert o.cwd, 'B1 the brief agent is given its own folder (it had none: the process folder, the repository by default)'
    assert folder.is_dir(), 'B1 its folder exists: %s' % folder
    assert inside(folder, DATA), 'B1 its folder is under the data folder: %s' % folder
    assert folder.resolve() != REPO.resolve(), 'B1 never the repository: %s' % folder
    assert folder.resolve() != Path(os.getcwd()).resolve(), 'B1 never the process folder'
    assert pid in folder.parts, "B1 the project's own folder: %s" % folder
    assert list(o.tools) == [] and o.setting_sources == [] and o.allowed_tools == [], 'B2 the other options are unchanged'
print('PASS B1 the Claude brief agent runs in its project\'s brief folder under the data folder (%s), never the repository or the process folder' % folders[0].resolve().relative_to(DATA))
assert folders[0] != folders[1], 'B2 each project has its own folder'
with E.work_lock(projects[0], 7) as lock:
    assert Path(lock.name).parent.resolve() == folders[0].resolve(), 'B2 the lock files stay in the brief folder'
print('PASS B2 each project has its own folder; the brief locks stay in it; no tools, no settings files')
assert all(r == dict(requirements=BRIEF['requirements'], open=[]) for r in results), results
print('PASS B3 the brief that comes back is the stand-in\'s, validated as before')

# B4: the token table (serve.usage) reads the brief folders' sessions; Claude Code keeps a session under its folder's path, every other character '-'
import datetime  # noqa: E402
import re  # noqa: E402
claude = Path(tempfile.mkdtemp(prefix='brief-sessions-'))          # (its own folder of sessions, never the Mac's)
sessions = claude / re.sub(r'[^A-Za-z0-9]', '-', os.path.realpath(folders[0])); sessions.mkdir(parents=True)
line = dict(type='assistant', timestamp=datetime.datetime.now(datetime.timezone.utc).isoformat(),
            message=dict(id='msg_brief_check', usage=dict(input_tokens=11, cache_creation_input_tokens=22, cache_read_input_tokens=33, output_tokens=44)))
(sessions / 'b1e2f3a4-0000-4000-8000-000000000001.jsonl').write_text(json.dumps(line) + '\n')
import serve  # noqa: E402
jobs = serve.usage(claude=str(claude))['jobs']
assert ['brief', 11, 44, 33, 22] in jobs, "B4 the brief preparation counts in the token table, as 'brief': %s" % jobs
print("PASS B4 Settings' token table counts the brief preparation's tokens as 'brief'")
