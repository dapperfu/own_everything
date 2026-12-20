#!/usr/bin/env python3
"""console.py — the work dashboard's own Claude session: the CONSOLE in the page's chat (no VS Code needed).
  v10/work/.venv/bin/python v10/work/console.py        (serve.py starts it when the page first sends; it keeps running when serve.py restarts; one per data folder;
  (12 Dec) it writes what it loaded to data/console/code.json, and the owner's RESTART in NEEDS YOU ends it between turns when that code changed)
The venv (not committed): /opt/homebrew/bin/python3.12 -m venv v10/work/.venv && v10/work/.venv/bin/pip install claude-agent-sdk==0.2.190 (tested; it bundles the
Claude Code CLI 2.1.337). The session uses this Mac's Claude
Code login, as the CLI finds it; nothing here reads, prints or copies a credential.
The session (Claude Agent SDK, ClaudeSDKClient): cwd the repo; the model in data/settings.json (read again before each message); the user, project and local settings, so
.claude/settings.local.json's hooks run on every tool call (hook.py logs each step, control.py's PAUSE works) and ~/.claude/CLAUDE.md applies; permission mode acceptEdits
(edits inside the repo run). (12 Dec) The login guard (control.py) runs in this process too, first, for every tool (pre_guard, and in can_use_tool):
a call that could read a saved supplier login is refused before any card, even if the settings' hook did not load.
A PreToolUse hook on Bash: a read-only command inside the repo runs, any other waits for the owner's ALLOW or DENY card in the page (a hook's
decision also overrides the allow rules in the settings). Anything else the CLI would ask about (outside the repo, the web, other MCP tools) gets the same card. Its own
tools (MCP server 'board'): issues (list, create, update), each linked to this session and to the owner's words it came from; the owner approves or closes them in the page.
Talks over a Unix socket (common.console_sock(): data/console/console.sock, 0600 in a 0700 folder), one JSON line each way:
  {cmd: 'send', text} | {cmd: 'interrupt'} | {cmd: 'new'} | {cmd: 'decide', id, allow, note} | {cmd: 'status'}
Writes data/console/stream.jsonl, one event a line {seq, t, c (the conversation: +1 at each NEW), s (session id), k, ...} that serve.py streams to the page:
  user {x, id} · d {id, x} (text as it streams, ~60 ms chunks) · t {id, x} (a text block, final) · tool {id, n, x, sub} · res {id, ok, x} · ask {id, n, x, d, why}
  asked {id, ok} · end {ok, ms, usd, n, why, x} · state {st, model} · ph {x: thinking, writing or tool} · sys {model} · new · note {x} · err {x}
(After a tool call the model thinks first, and the API then sends the reply's text at once; a reply without thinking streams in ~50 ms pieces.)
data/console/state.json {session, conv}: the session it resumes after a restart. After 2 h without a turn the CLI is stopped (it resumes on the next message)."""
import asyncio, base64, json, os, re, sys, time, uuid, shlex, signal, fcntl
sys.dont_write_bytecode = True; HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import common as W
import projects as P
import hook as HK                                                                 # (its mask() and short(): what is kept has no keys and short paths)
import control as GUARD                                                           # (12 Dec) the login guard, also in this process (pre_guard, can_use_tool)

REPO = os.path.realpath(W.REPO); CDIR = os.path.join(W.DATA, 'console'); STREAM = os.path.join(CDIR, 'stream.jsonl'); STATE = os.path.join(CDIR, 'state.json')
SETTINGS = os.path.join(W.DATA, 'settings.json'); SOCK = W.console_sock(); DEFAULT_MODEL = 'claude-opus-5-5'; IDLE_S = 7200
MEMDIR = os.path.join(W.LS.claude_folder(W.LS.workspace()), 'memory')          # (12 Dec: the coordinator's Claude Code memory, for sessions started in the workspace: BOARD_WORKSPACE)
# a parent Claude Code session's plumbing (when serve.py was started from one): never handed to this session's CLI
DROP_ENV = ('CLAUDECODE', 'CLAUDE_PID', 'CLAUDE_EFFORT', 'CLAUDE_AGENT_SDK_VERSION', 'CLAUDE_CODE_SESSION', 'CLAUDE_CODE_CHILD', 'CLAUDE_CODE_MESSAGING', 'CLAUDE_CODE_ENTRYPOINT',
            'CLAUDE_CODE_EXECPATH', 'CLAUDE_CODE_STARTUP', 'CLAUDE_CODE_EMIT', 'CLAUDE_CODE_QUESTION', 'CLAUDE_CODE_ENABLE_SDK', 'CLAUDE_CODE_ENABLE_TASKS', 'CLAUDE_CODE_SSE_PORT',
            'CLAUDE_CODE_IDE', 'CLAUDE_PROJECT_DIR', 'CLAUDE_ENV_FILE')

APPEND = """You are the CONSOLE of this Own Everything work dashboard: its owner%(named)s types to you in its page (http://127.0.0.1:8765) and your replies and tool steps stream there live. Answer in short plain text (little markdown, no tables).
Repo (your working directory): %(repo)s.%(status)s The dashboard's command line: python3 v10/work/log.py (its docstring); when the owner says 'this part', run python3 v10/work/log.py sel first.
PROJECT BRIEFS: use mcp__board__project_brief to list projects or read a specified project's description, reference files and measurement answers. The folding board ID is folding-board. Check the project inventory, owner measurements and manufacturer drawings before requesting a dimension. Ask the user only for a missing measurement of a component the project records as already in their possession. Research purchased or proposed components from manufacturer drawings or CAD and record any unresolved supplier dimensions as engineering work. Use mcp__board__measurement_request for eligible dimensions, choosing a simple diagram or marking the two endpoints on a project photo. Check the brief first for an existing question and use the user's recorded unit. For other projects keep requests and references on that project's ID.
SNAPSHOTS AND ISSUES: the owner's message may carry snapshots of the 3D view with their markup (images, and their paths as 'Snapshot: /…/data/snaps/….png' lines). When the owner describes problems or wants, with or without a snapshot, create the issues yourself (mcp__board__issue_create with snapshot set to that path, or python3 v10/work/log.py issue create "title" --parts ids --snapshot path), one per problem, and track them on the ACTIVITY board (in progress, ready for review). The page has no New issue button: issues come from the chat.
ISSUES: when the owner asks for a change, reports a problem or decides something to track, record it at once with mcp__board__issue_create (a short title, the CAD part ids, status 'open', or 'in progress' when you start on it now, the text in the owner's words). It shows in the page as TO APPROVE; the owner approves or closes it. Look at mcp__board__issues first so the same ask is not opened twice. When the work is done, use mcp__board__issue_update with a comment and status 'ready for review' after the active project's checks. For the folding board, run v10/study/check_all.sh on this design.
Permissions: reads and edits inside the repo run; a Bash command that changes anything, and anything outside the repo, waits for the owner's ALLOW in the page. If the owner denies one, do not retry it: say what you need instead.
"""
MEMORY_LINE = "The owner's standing rules follow (their memory index; the files it links are in %s and you may read them).\n"


def prompt(mem=''):
    """the text appended to Claude Code's own system prompt: this console's role, then the owner's memory index when there is one (local settings: BOARD_OWNER_NAME, BOARD_WORKSPACE)"""
    name = W.LS.get('BOARD_OWNER_NAME').strip()[:40]
    status = ' Status and open asks: docs/STATUS.md.' if os.path.isfile(os.path.join(REPO, 'docs', 'STATUS.md')) else ''
    return APPEND % dict(named=' (%s)' % name if name else '', repo=REPO, status=status) + ((MEMORY_LINE % MEMDIR) + mem if mem else '')


def say(s, n=160): return HK.mask(HK.short(' '.join(str(s or '').split())))[:n]


def rel(p): return HK.short(str(p or '')) or ''


def model_now():
    try:
        with open(SETTINGS) as f: m = json.load(f).get('model')
        return m if isinstance(m, str) and re.match(r'^claude-[a-z0-9.-]{2,60}$', m) else DEFAULT_MODEL
    except (OSError, ValueError, AttributeError): return DEFAULT_MODEL


def one_line(name, inp):
    """a tool step in one line, as the page shows it"""
    g = lambda k: str((inp or {}).get(k) or '')
    if name == 'Bash': s = g('description') or g('command')
    elif name in ('Read', 'Write', 'Edit', 'MultiEdit', 'NotebookEdit'): s = rel(g('file_path') or g('notebook_path'))
    elif name in ('Grep', 'Glob'): s = g('pattern') + (' in ' + rel(g('path')) if g('path') else '')
    elif name in ('Task', 'Agent'): s = g('description') or g('subagent_type')
    elif name == 'WebFetch': s = g('url')
    elif name == 'WebSearch': s = g('query')
    elif name == 'TodoWrite': s = '%d to-dos' % len((inp or {}).get('todos') or [])
    elif name.startswith('mcp__board__'): s = ('#' + g('id') + ' ' if g('id') else '') + (g('title') or g('status') or g('comment'))
    else: s = next((v for v in (inp or {}).values() if isinstance(v, str) and v.strip()), '') or json.dumps(inp or {}, ensure_ascii=False)
    return say(s)


# ---------------------------------------------------------------- read-only Bash, inside the repo (else: the owner's card)
RO = set('ls cat head tail wc grep egrep fgrep rg find pwd echo printf stat file du df which date tree sort uniq cut tr diff cmp nl basename dirname realpath readlink '
         'uname whoami jq md5 shasum sha1sum sha256sum xxd od hexdump column true false test cd'.split())
GIT_RO = {'status', 'log', 'diff', 'show', 'ls-files', 'ls-tree', 'rev-parse', 'blame', 'grep', 'describe', 'shortlog', 'branch', 'stash', 'worktree', 'remote', 'cat-file'}
FIND_BAD = {'-exec', '-execdir', '-ok', '-okdir', '-delete', '-fprint', '-fprint0', '-fprintf', '-fls'}
OPS = {'&&', '||', '|', ';'}


def _inside(w, cwd):
    """is a word inside the repo (or /dev/null), followed through links? A word that is no path (a pattern, a flag) lands inside too"""
    if w.startswith('~'):
        e = os.path.expanduser(w)
        if e.startswith('~'): return False                                       # (~+, ~-, ~user: not followed)
        w = e
    p = os.path.realpath(os.path.join(cwd, w))
    return p == '/dev/null' or p == REPO or p.startswith(REPO + os.sep)


def _seg(words, cwd):
    if not words: return True, ''
    c = words[0]
    if re.match(r'^[A-Za-z_][A-Za-z0-9_]*=', c): return False, 'sets a variable'
    if '/' in c or c not in RO and c != 'git': return False, c[:40]
    if c == 'cd' and (len(words) == 1 or words[1] == '-'): return False, 'cd to home'
    if c == 'find' and any(w in FIND_BAD for w in words): return False, 'find that runs or deletes'
    if c in ('sort', 'tree') and any(w == '-o' or w.startswith('--output') for w in words): return False, c + ' that writes'
    if c == 'date' and any(w.startswith('-s') or w == '--set' for w in words[1:]): return False, 'date -s'
    if c == 'git':
        a = words[1:]; i = 0
        while i < len(a) and a[i].startswith('-'):
            if a[i] == '-C' and i + 1 < len(a):
                if not _inside(a[i + 1], cwd): return False, 'git -C outside the repo'
                i += 2; continue
            if a[i] not in ('--no-pager', '-P', '--no-optional-locks'): return False, 'git ' + a[i]
            i += 1
        sub, rest = (a[i], a[i + 1:]) if i < len(a) else ('', [])
        if sub not in GIT_RO: return False, ('git ' + sub).strip()
        if any(w.startswith(('--output', '-O', '--open-files-in-pager', '--ext-diff')) for w in rest): return False, 'git that writes or runs'
        if sub == 'branch' and any(not w.startswith('-') or w not in ('-a', '-r', '-v', '-vv', '--all', '--list', '--show-current', '--remotes', '--verbose', '--no-color', '--color') for w in rest): return False, 'git branch that changes'
        if sub == 'stash' and rest[:1] not in (['list'], ['show']): return False, 'git stash'
        if sub == 'worktree' and rest[:1] != ['list']: return False, 'git worktree'
        if sub == 'remote' and any(w not in ('-v', '--verbose') for w in rest): return False, 'git remote'
    for w in words[1:]:
        for x in ([w.split('=', 1)[1]] if w.startswith('-') and '=' in w else [w]):
            if not _inside(x, cwd): return False, 'outside the repo: %s' % x[:80]
    return True, ''


def readonly(cmd, cwd=REPO):
    """(True, '') for a Bash command that only reads, inside the repo; else (False, why). Conservative: anything unusual asks"""
    c = str(cmd or '').strip(); cwd = os.path.realpath(cwd or REPO)
    if not c: return False, 'empty'
    if not (cwd == REPO or cwd.startswith(REPO + os.sep)): return False, 'the shell is outside the repo'
    if len(c) > 4000: return False, 'a long command'
    if re.search(r'\$|`|<\(|>\(|<<|\{', c): return False, 'expands or runs something inside it'
    for line in c.split('\n'):
        line = line.strip()
        if not line or line.startswith('#'): continue
        try:
            lx = shlex.shlex(line, posix=True, punctuation_chars=';&|<>()'); lx.whitespace_split = True; toks = list(lx)
        except ValueError: return False, 'cannot read it'
        seg, i = [], 0
        while i <= len(toks):
            tk = toks[i] if i < len(toks) else ';'
            if tk in OPS:
                ok, why = _seg(seg, cwd)
                if not ok: return False, why
                seg = []; i += 1; continue
            if tk in ('>', '>>', '&>', '&>>', '>|'):
                if i + 1 >= len(toks) or toks[i + 1] != '/dev/null': return False, 'writes a file'
                i += 2; continue
            if tk == '>&':
                if i + 1 >= len(toks) or toks[i + 1] not in ('1', '2'): return False, 'a redirection'
                i += 2; continue
            if tk == '<':
                if i + 1 >= len(toks) or not _inside(toks[i + 1], cwd): return False, 'reads outside the repo'
                i += 2; continue
            if tk and set(tk) <= set(';&|<>()'): return False, 'a shell construct (%s)' % tk
            seg.append(tk); i += 1
    return True, ''


# ---------------------------------------------------------------- the stream the page reads
class Stream:
    def __init__(self, con):
        self.con, self.pend, self.h = con, {}, None
        os.makedirs(CDIR, exist_ok=True); self.seq = 0
        try:
            with open(STREAM, 'rb') as f: f.seek(0, 2); n = f.tell(); f.seek(max(0, n - 262144)); tail = f.read().decode('utf-8', 'replace').splitlines()
        except OSError: tail = []
        for line in reversed(tail):                                              # (seq goes on from the last line: the page follows by it)
            try: self.seq = int(json.loads(line)['seq']); break
            except (ValueError, KeyError, TypeError): pass

    def put(self, k, **kw):
        if k != 'd': self.flush()
        self.seq += 1; e = dict(seq=self.seq, t=round(time.time(), 2), c=self.con.conv, s=self.con.session or '', k=k)
        e.update({a: b for a, b in kw.items() if b is not None}); line = json.dumps(e, ensure_ascii=False, separators=(',', ':')) + '\n'
        with open(STREAM, 'a', encoding='utf-8') as f: f.write(line)
        if self.seq % 200 == 0 and os.path.getsize(STREAM) > 6 * 1024 * 1024:    # (long: the newest 3000 lines; serve.py follows by seq)
            keep = open(STREAM, encoding='utf-8', errors='replace').read().splitlines()[-3000:]
            with open(STREAM + '.tmp', 'w', encoding='utf-8') as f: f.write('\n'.join(keep) + '\n')
            os.replace(STREAM + '.tmp', STREAM)

    def delta(self, i, x):
        self.pend[i] = self.pend.get(i, '') + x
        if not self.h: self.h = asyncio.get_running_loop().call_later(0.06, self.flush)

    def flush(self):
        if self.h: self.h.cancel(); self.h = None
        P, self.pend = self.pend, {}
        for i, x in P.items(): self.put('d', id=i, x=x)


# ---------------------------------------------------------------- the session
class Console:
    def __init__(self):
        st = W._read(STATE, {}); st = st if isinstance(st, dict) else {}
        self.session, self.conv = str(st.get('session') or '') or None, int(st.get('conv') or 1)
        self.S = Stream(self); self.client = None; self.reader = None; self.model = None; self.busy = False; self.st = ''
        self.asks = {}; self.lock = asyncio.Lock(); self.last = time.time(); self.mid = ''; self.live = {}; self.fin = {}; self.ask_text = ''; self.ph = ''; self.tasks = set(); self.board = board_server(self)

    def save(self):
        os.makedirs(CDIR, exist_ok=True); W._write_json(STATE, dict(session=self.session, conv=self.conv, t=round(time.time(), 1)))

    def state(self, st):
        if st != self.st: self.st = st; self.ph = ''; self.S.put('state', st=st, model=self.model)

    def phase(self, x):
        if x != self.ph: self.ph = x; self.S.put('ph', x=x)

    def status(self):
        return dict(up=True, st=self.st or 'idle', busy=self.busy, session=self.session, conv=self.conv, model=self.model or model_now(), seq=self.S.seq, pid=os.getpid(),
                    asks=[dict(id=k, n=a['n'], x=a['x']) for k, a in self.asks.items()])

    def options(self, resume):
        from claude_agent_sdk import ClaudeAgentOptions, HookMatcher
        mem = ''
        try:
            with open(os.path.join(MEMDIR, 'MEMORY.md'), encoding='utf-8') as f: mem = f.read()[:16000]
        except OSError: pass
        return ClaudeAgentOptions(
            cwd=REPO, model=model_now(), permission_mode='acceptEdits', setting_sources=['user', 'project', 'local'],
            system_prompt={'type': 'preset', 'preset': 'claude_code', 'append': W.cad_playbook() + '\n\n' + prompt(mem)},
            include_partial_messages=True, can_use_tool=self.can_use_tool, disallowed_tools=['AskUserQuestion'],
            hooks={'PreToolUse': [HookMatcher(matcher=None, hooks=[self.pre_guard], timeout=30), HookMatcher(matcher='Bash', hooks=[self.pre_bash], timeout=86400),
                                  HookMatcher(matcher='Edit|Write|MultiEdit|NotebookEdit', hooks=[self.pre_edit], timeout=86400)]},
            mcp_servers={'board': self.board}, env={'BOARD_CONSOLE': '1'}, resume=resume, stderr=lambda s: print('cli: %s' % s.rstrip()[:400], flush=True))

    async def connect(self):
        from claude_agent_sdk import ClaudeSDKClient
        self.state('starting')
        for resume in ([self.session, None] if self.session else [None]):
            c = ClaudeSDKClient(options=self.options(resume))
            try:
                await asyncio.wait_for(c.connect(), 90)
            except Exception as e:                                                # (a session that cannot be resumed: a new one)
                print('connect (resume %s): %s' % (resume, e), flush=True)
                try: await c.disconnect()
                except Exception: pass
                if resume: self.S.put('note', x='could not resume the last session: a new one'); self.session = None; continue
                raise
            self.client, self.model = c, model_now(); self.reader = asyncio.create_task(self.read(c)); return

    async def read(self, c):
        try:
            async for m in c.receive_messages(): self.on(m)
        except asyncio.CancelledError: raise
        except Exception as e: self.S.put('err', x=say('the session stopped: %s' % e, 300))
        finally:
            if self.client is c:
                self.client = None; self.busy = False
                for a in list(self.asks.values()):
                    if not a['fut'].done(): a['fut'].set_result((False, 'the session stopped'))
                self.state('idle')

    def on(self, m):
        from claude_agent_sdk import AssistantMessage, UserMessage, SystemMessage, ResultMessage, StreamEvent, TextBlock, ToolUseBlock, ToolResultBlock, RateLimitEvent
        self.last = time.time()
        if isinstance(m, StreamEvent):
            if m.parent_tool_use_id: return
            ev = m.event or {}; t = ev.get('type')
            if t == 'message_start': self.mid = (ev.get('message') or {}).get('id') or uuid.uuid4().hex[:12]
            elif t == 'content_block_start':
                b = (ev.get('content_block') or {}).get('type'); self.phase({'thinking': 'thinking', 'redacted_thinking': 'thinking', 'text': 'writing', 'tool_use': 'tool'}.get(b, self.ph))
            elif t == 'content_block_delta' and (ev.get('delta') or {}).get('type') == 'text_delta':
                x = ev['delta'].get('text') or ''; i = int(ev.get('index') or 0); L = self.live.setdefault(self.mid, {}); L[i] = L.get(i, '') + x
                self.S.delta('%s:%d' % (self.mid, i), x)
        elif isinstance(m, AssistantMessage):
            sub = 1 if m.parent_tool_use_id else None; mid = m.message_id or self.mid
            for b in m.content:
                if isinstance(b, TextBlock) and not sub and b.text.strip():
                    L, F = self.live.get(mid, {}), self.fin.setdefault(mid, set())
                    open_ = [i for i in sorted(L) if i not in F]; i = next((i for i in open_ if L[i] == b.text), open_[0] if open_ else 'f%d' % len(F))
                    F.add(i); self.S.put('t', id='%s:%s' % (mid, i), x=b.text)
                elif isinstance(b, ToolUseBlock):
                    self.S.put('tool', id=b.id, n=b.name, x=one_line(b.name, b.input), sub=sub)
            if m.error: self.S.put('err', x=say('the model answered with an error: %s' % m.error))
            if len(self.live) > 200: self.live = {}; self.fin = {}
        elif isinstance(m, UserMessage):
            if isinstance(m.content, list):
                for b in m.content:
                    if isinstance(b, ToolResultBlock):
                        x = None
                        if b.is_error:
                            x = b.content if isinstance(b.content, str) else ' '.join(str(q.get('text') or '') for q in (b.content or []) if isinstance(q, dict))
                            x = say(x, 200)
                        self.S.put('res', id=b.tool_use_id, ok=not b.is_error, x=x)
        elif isinstance(m, ResultMessage):
            self.busy = False
            cut = str(m.terminal_reason or '').startswith('aborted'); x = ' '.join(e for e in (m.errors or []) + [m.result or ''] if e and not str(e).startswith('[ede_'))          # (an interrupt: no error text)
            self.S.put('end', ok=not m.is_error, ms=m.duration_ms, usd=round(m.total_cost_usd, 4) if m.total_cost_usd is not None else None, n=m.num_turns, why=m.terminal_reason,
                       x=say(x, 300) if m.is_error and not cut and x else None)
            self.state('waiting' if self.asks else 'idle')
        elif isinstance(m, SystemMessage):
            if m.subtype == 'init':
                sid = str((m.data or {}).get('session_id') or '')
                if sid and sid != self.session: self.session = sid; self.save()
                self.S.put('sys', model=(m.data or {}).get('model'))
        elif isinstance(m, RateLimitEvent):
            if m.rate_limit_info.status == 'rejected':
                r = m.rate_limit_info.resets_at; self.S.put('err', x='usage limit reached' + (' · resets %s' % time.strftime('%H:%M', time.localtime(r)) if r else ''))

    # ---- the owner's ALLOW / DENY
    async def ask(self, n, x, d, why):
        aid = 'a' + uuid.uuid4().hex[:10]; fut = asyncio.get_running_loop().create_future()
        self.asks[aid] = dict(fut=fut, n=n, x=x); self.S.put('ask', id=aid, n=n, x=x, d=d, why=why); self.state('waiting')
        try: W.add_event('claude', 'ask', '', 'allow %s? %s' % (n, x[:120]), sid=(self.session or '')[:8], con=1)          # (NOW: NEEDS YOU)
        except OSError: pass
        try: ok, note = await fut
        finally: self.asks.pop(aid, None)
        self.S.put('asked', id=aid, ok=ok)
        try: W.add_event('claude', 'decide', '', '%s %s %s: %s' % (W.LS.owner(True), 'allowed' if ok else 'denied', n, x[:120]), sid=(self.session or '')[:8], con=1)          # (the session's own row leaves NEEDS YOU)
        except OSError: pass
        self.state('waiting' if self.asks else 'working' if self.busy else 'idle')
        return ok, note

    def denied(self, note):
        return W.LS.owner(True) + ' denied this in the page' + (': ' + note.rstrip('.') if note and note != 'denied' else '') + '. Do not retry it; say what you need instead.'

    def guarded(self, d):
        """(12 Dec) the login guard (control.py) on one tool call, in this process: the reason it is refused, or None. The settings' hook runs it
        too (setting_sources local); this copy holds even when the settings do not load, and comes before the owner's ALLOW card"""
        d = dict(d or {}); d.setdefault('cwd', REPO); d.setdefault('session_id', self.session or '')
        rule = GUARD.guard(d)
        if rule: GUARD.log_refusal(d, rule); return GUARD.why_text(rule)
        return None

    async def pre_guard(self, inp, tool_use_id, ctx):
        why = self.guarded(inp)
        return {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': 'deny', 'permissionDecisionReason': why}} if why else {}

    async def pre_bash(self, inp, tool_use_id, ctx):
        cmd = str((inp.get('tool_input') or {}).get('command') or '')
        out = lambda d, r: {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': d, 'permissionDecisionReason': r}}
        why = self.guarded(inp)
        if why: return out('deny', why)
        ok, why = readonly(cmd, inp.get('cwd') or REPO)
        if ok: return out('allow', 'read-only, inside the repo')
        allow, note = await self.ask('Bash', one_line('Bash', inp.get('tool_input')), say(cmd, 4000), why)
        return out('allow', W.LS.owner(True) + ' allowed it in the page') if allow else out('deny', self.denied(note))

    async def pre_edit(self, inp, tool_use_id, ctx):
        """(12 Dec: the console never changes requirements on its own) an edit of a brief or of the requirements
        (project_brief.requirement_store) waits for the owner's ALLOW card; acceptEdits runs any other edit in the repo"""
        import project_brief
        name, ti = str(inp.get('tool_name') or 'Edit'), inp.get('tool_input') or {}
        why = project_brief.requirement_store(ti.get('file_path') or ti.get('notebook_path'), inp.get('cwd') or REPO)
        if not why: return {}
        out = lambda d, r: {'hookSpecificOutput': {'hookEventName': 'PreToolUse', 'permissionDecision': d, 'permissionDecisionReason': r}}
        allow, note = await self.ask(name, one_line(name, ti), say(ti.get('file_path') or ti.get('notebook_path'), 4000), 'changes ' + why)
        return out('allow', W.LS.owner(True) + ' allowed it in the page') if allow else out('deny', self.denied(note))

    async def can_use_tool(self, name, inp, ctx):
        from claude_agent_sdk import PermissionResultAllow, PermissionResultDeny
        why = self.guarded(dict(tool_name=name, tool_input=inp or {}, hook_event_name='PreToolUse'))
        if why: return PermissionResultDeny(message=why, interrupt=False)
        if name.startswith('mcp__board__'): return PermissionResultAllow()
        p = str((inp or {}).get('file_path') or (inp or {}).get('path') or '')
        if name in ('Read', 'Grep', 'Glob') and p and os.path.realpath(os.path.expanduser(p)).startswith(os.path.realpath(MEMDIR) + os.sep): return PermissionResultAllow()
        if name == 'Bash' and readonly((inp or {}).get('command'))[0]: return PermissionResultAllow()
        d = (inp or {}).get('command') or p or json.dumps(inp or {}, ensure_ascii=False)
        allow, note = await self.ask(name, one_line(name, inp), say(d, 4000), say(getattr(ctx, 'decision_reason', None) or getattr(ctx, 'title', None) or '', 200) or None)
        return PermissionResultAllow() if allow else PermissionResultDeny(message=self.denied(note), interrupt=False)

    # ---- the page's commands
    async def send(self, text, images=None, brief_version=None, source=None):
        async with self.lock:
            try:
                if not self.client: await self.connect()
                m = model_now()
                if m != self.model: await self.client.set_model(m); self.model = m; self.S.put('sys', model=m)
                self.busy = True; self.last = time.time(); self.ask_text = text; self.state('working')
                import projects, workshop
                with projects.database() as db:
                    capabilities=workshop.builder_context(db,projects.BOARD)
                if brief_version:
                    import brief_editor
                    working=await brief_editor.prepare(projects.BOARD,brief_version,'claude')
                    compact={k:v for k,v in working.items() if k!='inputs' or working['requirements'] is None}
                    text+='\n\nCurrent owner brief (use this version for design decisions): '+json.dumps(compact,ensure_ascii=False)
                    with projects.database() as db:
                        db.execute('UPDATE brief_console_turn SET basis=? WHERE source=?',('enhanced' if working['requirements'] is not None else 'original',source))
                if capabilities:
                    text+='\n\nWorkshop capabilities: '+json.dumps(capabilities,ensure_ascii=False)
                if images:                                                 # the text and the snapshots as one message: text and image blocks
                    blocks = [dict(type='text', text=text)] + [dict(type='image', source=dict(type='base64', media_type='image/png', data=base64.b64encode(open(f, 'rb').read()).decode())) for f in images]
                    async def one(): yield dict(type='user', message=dict(role='user', content=blocks), parent_tool_use_id=None)
                    await self.client.query(one())
                else: await self.client.query(text)
            except Exception as e:
                self.busy = False; self.S.put('err', x=say('not sent: %s' % e, 300)); self.state('idle')

    async def interrupt(self):
        for a in list(self.asks.values()):
            if not a['fut'].done(): a['fut'].set_result((False, 'interrupted'))
        if self.client and self.busy:
            try: await asyncio.wait_for(self.client.interrupt(), 10)
            except Exception as e: self.S.put('err', x=say('interrupt: %s' % e))
        self.S.put('note', x='interrupted')

    async def stop_client(self):
        c, self.client = self.client, None
        if self.reader: self.reader.cancel(); self.reader = None
        if c:
            try: await asyncio.wait_for(c.disconnect(), 15)
            except Exception: pass
        self.busy = False

    async def new(self):
        if self.busy or self.asks: await self.interrupt()
        async with self.lock:
            await self.stop_client(); self.session = None; self.conv += 1; self.live = {}; self.fin = {}; self.save(); self.S.put('new'); self.state('idle')

    async def command(self, d):
        c = d.get('cmd')
        if c == 'status': return dict(ok=True, **self.status())
        if c == 'send':
            text = str(d.get('text') or '').strip()[:20000]
            if not text: raise ValueError('an empty message')
            imgs = [f for f in (d.get('images') or [])[:4] if isinstance(f, str) and f.endswith('.png') and os.path.isfile(f)]          # (6 Dec: the chat's snapshots, data/snaps)
            import projects,project_brief
            self.S.put('user', x=text)
            with projects.database() as db:
                source=project_brief.capture_console(db,dict(k='user',seq=self.S.seq,c=self.conv,t=time.time(),x=text))
                version=project_brief.snapshot(db,projects.BOARD)['version']
                db.execute('INSERT INTO brief_console_turn(source,project,version) VALUES(?,?,?)',(source,projects.BOARD,version))
            tk = asyncio.create_task(self.send(text, imgs, version, source)); self.tasks.add(tk); tk.add_done_callback(self.tasks.discard); return dict(ok=True)
        if c == 'interrupt': await self.interrupt(); return dict(ok=True)
        if c == 'new': await self.new(); return dict(ok=True, conv=self.conv)
        if c == 'decide':
            a = self.asks.get(str(d.get('id') or ''))
            if not a or a['fut'].done(): raise ValueError('no such question (answered already?)')
            a['fut'].set_result((d.get('allow') is True, ' '.join(str(d.get('note') or '').split())[:300])); return dict(ok=True)
        raise ValueError('cmd: send, interrupt, new, decide or status')

    async def handle(self, reader, writer):
        try:
            line = await asyncio.wait_for(reader.readline(), 5); d = json.loads(line or b'{}')
            out = await self.command(d if isinstance(d, dict) else {})
        except Exception as e: out = dict(ok=False, error=str(e)[:300] or e.__class__.__name__)
        try: writer.write((json.dumps(out) + '\n').encode()); await writer.drain()
        except OSError: pass
        writer.close()

    async def idle(self):
        while True:
            await asyncio.sleep(60)
            if self.client and not self.busy and not self.asks and time.time() - self.last > IDLE_S:
                async with self.lock: await self.stop_client()
                print('idle %d min: CLI stopped (it resumes on the next message)' % (IDLE_S // 60), flush=True)


# ---------------------------------------------------------------- the board's own tools (issues), in this process
def board_server(con):
    from claude_agent_sdk import tool, create_sdk_mcp_server
    txt = lambda s, err=False: dict(content=[dict(type='text', text=s)], **({'is_error': True} if err else {}))

    @tool('issues', 'The dashboard issues that are not closed: id, status, title, parts, and whether the owner has approved them yet.', {'type': 'object', 'properties': {}})
    async def issues(args):
        L = [q for q in W.list_issues() if q['topic']['status'] != 'closed']
        return txt('\n'.join('#%s %s%s: %s [%s]' % (q['id'], q['topic']['status'], '' if q['topic'].get('approved', 1) else ', to approve', q['topic']['title'], ', '.join(q['components']['selection'][:8])) for q in L) or 'no open issues')

    @tool('issue_create', "Record what the owner asked for, reported or decided as an issue on the dashboard (it shows as TO APPROVE until the owner approves or closes it). Linked to this session and the owner's last message.",
          {'type': 'object', 'properties': {'title': {'type': 'string', 'description': 'short, what is to change or what is wrong'},
                                            'parts': {'type': 'array', 'items': {'type': 'string'}, 'description': 'CAD part ids (python3 v10/work/log.py sel gives the selected one)'},
                                            'status': {'type': 'string', 'enum': ['open', 'in progress']}, 'text': {'type': 'string', 'description': "the owner's words and what to change"},
                                            'snapshot': {'type': 'string', 'description': "a snapshot from the owner's message: its path ('Snapshot: …/data/snaps/….png')"}},
           'required': ['title']})
    async def issue_create(args):
        try:
            sn = str(args.get('snapshot') or ''); sn = os.path.realpath(sn) if sn else ''
            png = ('data:image/png;base64,' + base64.b64encode(open(sn, 'rb').read()).decode()) if sn and sn.startswith(os.path.realpath(os.path.join(W.DATA, 'snaps')) + os.sep) and sn.endswith('.png') and os.path.isfile(sn) else None
            q = W.new_issue(args.get('title'), args.get('text'), 'claude', W._parts(args.get('parts') or []), snapshot=png, status=args.get('status') or 'open',
                            work=dict(by='console', sid=(con.session or '')[:8], session=con.session or '', ask=con.ask_text))
        except (ValueError, OSError) as e: return txt('not created: %s' % e, True)
        return txt('#%s created (%s), waiting for the owner\'s approval in the page' % (q['id'], q['topic']['status']))

    @tool('issue_update', "Change a dashboard issue: a comment, and/or a status ('in progress', 'ready for review' (needs v10/study/check_all.sh on this design), 'open'). Only the owner closes.",
          {'type': 'object', 'properties': {'id': {'type': 'string', 'description': 'four digits, e.g. 0012'}, 'status': {'type': 'string', 'enum': ['open', 'in progress', 'ready for review']},
                                            'comment': {'type': 'string'}}, 'required': ['id']})
    async def issue_update(args):
        try: q = W.update_issue(str(args.get('id') or '').strip().lstrip('#'), status=args.get('status') or None, comment=args.get('comment'), author='claude')
        except FileNotFoundError: return txt('no such issue', True)
        except (ValueError, OSError) as e: return txt('not changed: %s' % e, True)
        return txt('#%s %s · %d comments' % (q['id'], q['topic']['status'], len(q['comments'])))

    @tool('project_brief', 'List projects or read one project with source file paths and measurement answers.',
          {'type':'object', 'properties':{'project':{'type':'string'}}})
    async def project_brief(args):
        try:
            with P.database() as db:
                result = P.agent_detail(db, args['project']) if args.get('project') else P.projects(db)
            return txt(json.dumps(result, ensure_ascii=False))
        except (ValueError, LookupError) as exc: return txt(str(exc), True)

    @tool('measurement_request', 'Ask for a missing dimension of a documented owner-held component. Give plain instructions. Optionally annotate a project photo with two normalized endpoints.',
          {'type':'object', 'properties':{'project':{'type':'string'}, 'title':{'type':'string'}, 'instructions':{'type':'string'},
           'guide':{'enum':list(P.GUIDES)}, 'unit':{'enum':list(P.UNITS)}, 'photo':{'type':'string'},
           'points':{'type':'array','items':{'type':'number'},'minItems':4,'maxItems':4}},
           'required':['project','title','instructions','guide']})
    async def measurement_request(args):
        try:
            with P.database() as db:
                qid = P.ask(db, args['project'], args['title'], args['instructions'], args['guide'],
                            args.get('unit','mm'), args.get('photo'), args.get('points'))
            import project_questions          # (16 Dec) the new card moves the questions' change marker: the board's stream shows it at once
            project_questions.touch(args['project'])
            return txt('Published measurement ' + qid)
        except (ValueError, LookupError) as exc: return txt(str(exc), True)

    return create_sdk_mcp_server('board', tools=[issues, issue_create, issue_update, project_brief, measurement_request])


async def main():
    for k in list(os.environ):
        if k.startswith(DROP_ENV): del os.environ[k]
    os.makedirs(CDIR, exist_ok=True); os.chmod(CDIR, 0o700)
    lock = open(os.path.join(CDIR, '.lock'), 'w')
    try: fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError: print('console.py already runs for %s' % W.DATA, flush=True); return
    con = Console()
    import codewatch                                                              # (12 Dec) what this process loaded, before its socket answers: serve.py's
    code = codewatch.Publish(os.path.join(CDIR, 'code.json'), W.V10)              # CodeWatch compares it, and RESTART restarts this console when its code is old
    if os.path.lexists(SOCK): os.remove(SOCK)                                     # (ours: the lock is held)
    old = os.umask(0o077)
    try: srv = await asyncio.start_unix_server(con.handle, path=SOCK)
    finally: os.umask(old)
    os.chmod(SOCK, 0o600)
    with open(os.path.join(CDIR, 'console.pid'), 'w') as f: f.write(str(os.getpid()))
    stop = asyncio.Event(); loop = asyncio.get_running_loop()
    for s in (signal.SIGTERM, signal.SIGINT): loop.add_signal_handler(s, stop.set)
    import closing
    closing.follow()          # (15 Dec, app mode) its server gone (a kill -9): it ends as on SIGTERM, with its CLI
    print('console: %s · session %s · %s' % (SOCK, con.session or 'new', time.strftime('%Y-%m-%d %H:%M')), flush=True)
    con.state('idle'); idle = asyncio.create_task(con.idle())
    watch = asyncio.create_task(code.loop())                                      # (modules it loads later, e.g. at the first message)
    await stop.wait()
    idle.cancel(); srv.close()
    if con.asks or con.busy: await con.interrupt()
    await con.stop_client(); con.state('off')
    try: os.remove(SOCK)
    except OSError: pass


if __name__ == '__main__':
    asyncio.run(main())
