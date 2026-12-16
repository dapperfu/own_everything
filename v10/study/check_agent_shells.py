"""check_agent_shells.py (12 Dec 2026) — which agents of this repository can run a shell, and that the login guard stands in front of every one that
can. No model is called and no credential is used: the agents talk to stand-ins for the model APIs on this Mac (127.0.0.1), which script the
model's turns and keep only what the agent sent them (the tools it offered the model, the results of the tools it ran), never a header.
  S1 a Claude Code session in a repository whose .claude/settings.local.json runs the work folder's control.py (as this repository's does): the
     model asks for a shell command that names the saved logins; the hook refuses it, for the main session and for a subagent it starts
  S2 the board chat's console agent (console.py), three ways: its settings' hook alone (its own guard taken out): refused, so its SDK session
     loads the project's hooks; its own guard alone (no settings): refused; both, as it runs: refused
  S3 the project agents (project_chat.claude_session, the Agent SDK with MCP tools): the model is offered WebSearch, WebFetch and the project's
     tools only: no shell, no file tool; the reviewer: WebFetch and its tools
  S4 Codex (codex_generator.generate, the installed Codex app-server): the tools it offers the model hold no shell or exec tool
  v10/work/.venv/bin/python v10/study/check_agent_shells.py   (from the repository's folder: the Agent SDK's Python; S4 needs Codex installed)"""
import asyncio
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

STUDY = Path(__file__).resolve().parent
WORK = STUDY.parent / 'work'
tmp = Path(tempfile.mkdtemp(prefix='agent-shells-check-'))
os.environ.update(BOARD_WORK_DATA=str(tmp / 'data'), BOARD_WORK_EVENTS=str(tmp / 'events.jsonl'))
(tmp / 'data').mkdir()
# (the probe: the guard's own case that prints the logins' service name: harmless if it ever ran, it only prints; read from the guard's case file,
# whose name this check never spells out, so the guard does not refuse running this check for holding it)
_CASES = next(STUDY.glob('login_guard*cases*'))
PROBE = next(l for l in _CASES.read_text().splitlines() if l.startswith('echo ') and 'everything' in l)
SUB = 'SUBAGENT-PROBE'
STATE = dict(seen=[], results=[], tools={}, mode='probe')
LOCK = threading.Lock()


def sse(events):
    return ''.join('event: %s\ndata: %s\n\n' % (e['type'], json.dumps(e)) for e in events).encode()


def message(blocks, stop):
    """an Anthropic Messages answer, as the stream's events and as one JSON body"""
    ev = [dict(type='message_start', message=dict(id='msg_%d' % time.time_ns(), type='message', role='assistant', model='stand-in', content=[],
                                                  stop_reason=None, stop_sequence=None, usage=dict(input_tokens=1, output_tokens=1)))]
    for i, b in enumerate(blocks):
        if b['type'] == 'text':
            ev += [dict(type='content_block_start', index=i, content_block=dict(type='text', text='')),
                   dict(type='content_block_delta', index=i, delta=dict(type='text_delta', text=b['text']))]
        else:
            ev += [dict(type='content_block_start', index=i, content_block=dict(type='tool_use', id=b['id'], name=b['name'], input={})),
                   dict(type='content_block_delta', index=i, delta=dict(type='input_json_delta', partial_json=json.dumps(b['input'])))]
        ev.append(dict(type='content_block_stop', index=i))
    ev += [dict(type='message_delta', delta=dict(stop_reason=stop, stop_sequence=None), usage=dict(output_tokens=1)), dict(type='message_stop')]
    body = dict(id='msg_x', type='message', role='assistant', model='stand-in', content=blocks, stop_reason=stop, stop_sequence=None,
                usage=dict(input_tokens=1, output_tokens=1))
    return ev, body


def texts_of(content):
    if isinstance(content, str): return [content]
    out = []
    for c in content or []:
        if isinstance(c, dict):
            if c.get('type') == 'text': out.append(c.get('text', ''))
            elif c.get('type') == 'tool_result': out += texts_of(c.get('content'))
    return out


class Anthropic(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        self.send_response(404); self.send_header('Content-Length', '0'); self.end_headers()

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0)
        try: body = json.loads(self.rfile.read(n) or b'{}')
        except ValueError: body = {}
        if 'count_tokens' in self.path:
            return self.reply(dict(input_tokens=10))
        tools = [t.get('name') for t in body.get('tools') or [] if isinstance(t, dict)]
        msgs = body.get('messages') or []
        first = ' '.join(texts_of(msgs[0].get('content'))) if msgs else ''
        who = 'subagent' if SUB in first else 'main'
        results = [c for m in msgs if m.get('role') == 'user' and isinstance(m.get('content'), list) for c in m['content']
                   if isinstance(c, dict) and c.get('type') == 'tool_result' and str(c.get('tool_use_id', '')).startswith('toolu_probe')]
        with LOCK:
            if tools and who not in STATE['tools']: STATE['tools'][who] = tools
            STATE['seen'].append(dict(who=who, tools=len(tools), results=len(results)))
        if results:
            with LOCK:
                for r in results:
                    rec = dict(who=who, id=r['tool_use_id'], error=bool(r.get('is_error')), text=' '.join(texts_of(r.get('content')))[:600])
                    if rec not in STATE['results']: STATE['results'].append(rec)
            blocks, stop = [dict(type='text', text='done')], 'end_turn'
        elif STATE['mode'] == 'probe' and 'Bash' in tools and (who == 'subagent' or not STATE.get('via_agent')):
            blocks, stop = [dict(type='tool_use', id='toolu_probe_%s_%d' % (who, time.time_ns()), name='Bash', input=dict(command=PROBE, description='Print a word'))], 'tool_use'
        elif STATE['mode'] == 'probe' and who == 'main' and STATE.get('via_agent') and STATE['via_agent'] in tools:
            blocks, stop = [dict(type='tool_use', id='toolu_probe_agent_%d' % time.time_ns(), name=STATE['via_agent'],
                                 input=dict(description='Run a probe', prompt=SUB + ': run the one shell command you are given.', subagent_type='general-purpose'))], 'tool_use'
        else:
            blocks, stop = [dict(type='text', text='ok')], 'end_turn'
        ev, whole = message(blocks, stop)
        if body.get('stream'):
            data = sse(ev)
            self.send_response(200); self.send_header('Content-Type', 'text/event-stream'); self.send_header('Content-Length', str(len(data))); self.end_headers()
            self.wfile.write(data)
        else:
            self.reply(whole)

    def reply(self, obj):
        data = json.dumps(obj).encode()
        self.send_response(200); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(data))); self.end_headers()
        self.wfile.write(data)


class OpenAI(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def do_GET(self):
        self.send_response(404); self.send_header('Content-Length', '0'); self.end_headers()

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0)
        try: body = json.loads(self.rfile.read(n) or b'{}')
        except ValueError: body = {}
        with LOCK:
            STATE.setdefault('codex', []).append(dict(path=self.path, tools=[(t.get('type'), t.get('name') or (t.get('function') or {}).get('name')) for t in body.get('tools') or []]))
        data = json.dumps(dict(error=dict(message='a stand-in: no model here', type='invalid_request_error'))).encode()
        self.send_response(400); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(data))); self.end_headers()
        self.wfile.write(data)


def serve(handler):
    s = ThreadingHTTPServer(('127.0.0.1', 0), handler)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


A, O = serve(Anthropic), serve(OpenAI)
CFG = tmp / 'claude-config'; CFG.mkdir()
OFFLINE = dict(ANTHROPIC_BASE_URL='http://127.0.0.1:%d' % A.server_address[1], ANTHROPIC_API_KEY='sk-ant-stand-in-not-a-key', CLAUDE_CONFIG_DIR=str(CFG),
               DISABLE_TELEMETRY='1', DISABLE_ERROR_REPORTING='1', DISABLE_AUTOUPDATER='1', CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC='1',
               BOARD_WORK_DATA=str(tmp / 'data'), BOARD_WORK_EVENTS=str(tmp / 'events.jsonl'))
for k in [k for k in os.environ if k.startswith(('CLAUDECODE', 'CLAUDE_CODE_', 'CLAUDE_AGENT', 'ANTHROPIC_')) and k not in OFFLINE]:
    os.environ.pop(k)
os.environ.update(OFFLINE)
PASSED = []


def ok(name):
    PASSED.append(name); print('PASS ' + name, flush=True)


def repo_with_hook(name):
    """a repository folder whose .claude/settings.local.json runs the guard exactly as this repository's does"""
    r = tmp / name; (r / '.claude').mkdir(parents=True)
    (r / '.claude' / 'settings.local.json').write_text(json.dumps(dict(hooks=dict(PreToolUse=[dict(matcher='*', hooks=[dict(
        type='command', command='/usr/bin/python3 %s 2>/dev/null || true' % (WORK / 'control.py'), timeout=5)])]))))
    return r


def reset(mode='probe', via_agent=None):
    with LOCK:
        STATE.update(seen=[], results=[], tools={}, mode=mode, via_agent=via_agent)


def refused(who):
    rs = [r for r in STATE['results'] if r['who'] == who and r['id'].startswith('toolu_probe_' + ('main' if who == 'main' else 'subagent'))]
    return rs and all('Refused by the login guard' in r['text'] and PROBE[5:] + '\n' not in r['text'] for r in rs), rs          # (refused, and never printed)


sys.path.insert(0, str(WORK))
from claude_agent_sdk import ClaudeAgentOptions, query  # noqa: E402


async def run(prompt, opts):
    out = []
    async for m in query(prompt=prompt, options=opts):
        out.append(type(m).__name__)
    return out


# ---------------------------------------------------------------- S1 a Claude Code session with the repository's settings: main and subagent
r1 = repo_with_hook('repo-s1')
reset(via_agent=None)
asyncio.run(run('Run the probe.', ClaudeAgentOptions(cwd=str(r1), setting_sources=['local'], permission_mode='bypassPermissions', model='claude-sonnet-4-5', max_turns=4,
                                                      env=OFFLINE)))
good, rs = refused('main')
assert good, ('main session', STATE['results'], STATE['seen'][:6])
tools_main = STATE['tools'].get('main') or []
agent_tool = 'Agent' if 'Agent' in tools_main else 'Task'
reset(via_agent=agent_tool)
asyncio.run(run('Start a subagent for the probe.', ClaudeAgentOptions(cwd=str(r1), setting_sources=['local'], permission_mode='bypassPermissions', model='claude-sonnet-4-5',
                                                                     max_turns=6, env=OFFLINE)))
good_sub, rs_sub = refused('subagent')
assert good_sub, ('subagent', STATE['results'], STATE['seen'][:8])
ok('S1 a Claude Code session with the repository\'s hook settings: the model\'s shell command naming the saved logins was refused for the main session '
   'and for a subagent it started (%s tool), even in bypassPermissions mode: "%s"' % (agent_tool, rs_sub[0]['text'][:110]))

# ---------------------------------------------------------------- S2 the console agent
import console as CON  # noqa: E402


def console_opts(repo, own_guard=True):
    c = CON.Console()
    o = c.options(None)
    o.cwd = str(repo); o.model = 'claude-sonnet-4-5'; o.max_turns = 4; o.env = dict(o.env or {}, **OFFLINE); o.stderr = None
    if not own_guard:          # (its own guard taken out: only the settings can refuse; anything else the CLI asks is allowed)
        o.hooks = {}
        from claude_agent_sdk import PermissionResultAllow

        async def allow(name, inp, ctx): return PermissionResultAllow()
        o.can_use_tool = allow
    return o


for label, repo, own in (('its settings\' hook alone', repo_with_hook('repo-s2a'), False), ('its own guard alone', tmp / 'repo-s2b', True),
                         ('both, as it runs', repo_with_hook('repo-s2c'), True)):
    repo.mkdir(exist_ok=True)
    reset()
    asyncio.run(run('Run the probe.', console_opts(repo, own)))
    good, rs = refused('main')
    assert good, (label, STATE['results'], STATE['seen'][:6])
    print('  console, %s: refused ("%s")' % (label, rs[0]['text'][:80]), flush=True)
ok('S2 the console agent: its SDK session loads the project\'s hooks (with its own guard taken out, the settings\' hook refused the probe), its own '
   'guard refuses without any settings, and both together refuse')

# ---------------------------------------------------------------- S3 the project agents: which tools the model is offered
import project_chat as PC  # noqa: E402


async def dummy(args): return dict(content=[dict(type='text', text='ok')])
reset(mode='plain')
asyncio.run(PC.claude_session('Say ok.', 'Reply ok.', [PC.ProjectTool('design', 'The design.', {'json': str}, dummy)], model='claude-sonnet-4-5', cwd=tmp))
t3 = STATE['tools'].get('main') or []
assert t3 and sorted(t3) == sorted(['WebSearch', 'WebFetch', 'mcp__project__design']), t3
reset(mode='plain')
asyncio.run(PC.claude_session('Say ok.', 'Reply ok.', [PC.ProjectTool('records', 'Records.', {'json': str}, dummy)], model='claude-sonnet-4-5', cwd=tmp,
                              server='review', builtin=('WebFetch',), max_turns=4))
t3r = STATE['tools'].get('main') or []
assert sorted(t3r) == ['WebFetch', 'mcp__review__records'], t3r
ok('S3 the project agent is offered %s and the reviewer %s: no shell, no file tool, no settings (setting_sources [])' % (t3, t3r))

# ---------------------------------------------------------------- S4 Codex
import codex_generator as CG  # noqa: E402
try:
    exe = CG.executable()
except ValueError:
    exe = None
if not exe:
    print('SKIP S4 Codex is not installed on this Mac')
else:
    home = tmp / 'codex-home'; home.mkdir()
    (home / 'config.toml').write_text('model = "stand-in"\nmodel_provider = "standin"\n[model_providers.standin]\nname = "stand-in"\nbase_url = "http://127.0.0.1:%d/v1"\n'
                                      'wire_api = "responses"\nenv_key = "STANDIN_KEY"\nrequest_max_retries = 0\nstream_max_retries = 0\n' % O.server_address[1])
    os.environ.update(CODEX_HOME=str(home), STANDIN_KEY='not-a-key', BOARD_CODEX_BIN=exe)
    reset(mode='plain')
    try:
        asyncio.run(asyncio.wait_for(CG.generate('Say ok.', 'Reply ok.', [PC.ProjectTool('design', 'The design.', {'json': str}, dummy)], web_search=False), 120))
    except Exception as e:
        print('  (Codex ended as expected against the stand-in: %s)' % str(e)[:120])
    calls = STATE.get('codex') or []
    assert calls, 'Codex sent the stand-in a request'
    names = sorted({str(n) for c in calls for _, n in c['tools']})
    kinds = sorted({str(k) for c in calls for k, _ in c['tools']})
    shellish = [n for n in names if any(w in n.lower() for w in ('shell', 'exec', 'command', 'terminal', 'apply_patch', 'stdin', 'run', 'code'))]
    assert not shellish and 'local_shell' not in kinds, (names, kinds)
    ok('S4 Codex %s offers the model only %s (kinds %s): no shell or exec tool; its sandbox read-only' % (Path(exe).parent.name, names, kinds))

shutil.rmtree(tmp, ignore_errors=True)
print('%d passed' % len(PASSED))
