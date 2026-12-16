#!/usr/bin/env python3
"""hook.py — a Claude Code hook: one compact line per agent step into v10/work/events.jsonl, for the work dashboard.
In .claude/settings.local.json for PostToolUse (every tool: kind edit / run / read / tool). For exact agent states, register the same command also for PreToolUse
(matcher Bash: 'start', so a long run shows while it runs, with its description), PostToolUseFailure ('fail'), Notification ('ask' when it waits for the owner, 'stop'
when an agent is done), Stop and SubagentStop ('stop'), StopFailure ('fail') and SessionEnd ('end'). Reads the hook's JSON on stdin; writes {t, actor, kind, stage, text, file?, parts?, imgs?, dirs?, sid}.
The parts of an edit (the heartbeat in the page) come from what the edit changed (its old and new text without the start and end they share). In a CAD file: the part whose
call holds the change, found in the file after the edit (add(...), or sleeve, Plate, side_plate, cross_plate, wire, plate_by, get); no call around it: the parts whose
calls the change touches; the edit not found in the file: the calls in its own text. The call's first argument is the id: a string, a pattern ('xa_%d' % k,
'tape_' + side, f'xa_{i}') or a name set above it in the same function (pid = 'peme_%s%d' % (sd, k); for k, ... in (('tyre', ...), ...)); an id that is only in
allow= / into= / holes= or another keyword list never counts. In another .py file of v10/: the CAD part ids quoted in the changed lines, outside keyword lists.
No part: no parts (the edit still shows in NOW and TIMELINE). A Bash command keeps the pictures (imgs) and folders (dirs) it names, line by line (a '#' hides
nothing; a long one: its first 6 KB and its last 2 KB, where what runs a heredoc is), so the page can tell which agent made a new picture.
A Bash step that runs log.py focus, pic or task is tagged via 'focus' / 'pic' / 'task'; (10 Dec) after log.py task or focus the task it names is bound to this
agent (common.task_bind: the agents serving a task, for its PAUSE and the context of a MESSAGE about it). A message may carry tasks (the page's chips): the
coordinator reads 'Message from <owner> about the task "<title>" (task <id>; <tab>; parts ...; agents serving it: ...): ...'.
The owner's messages (data/inbox.jsonl, from the page's MESSAGE and SKETCH): on PostToolUse each one not yet delivered whose target is this agent (or, in a main session,
whose target agent has ended) is printed ONCE as {"hookSpecificOutput": {"hookEventName": "PostToolUse", "additionalContext": "Message from <owner> about <parts>: ..."}}
and marked in data/inbox_state.json (under a lock). Otherwise it never prints. Never blocks, ALWAYS exits 0, well under 50 ms: only the event's name, tool_name,
tool_input and the ids are parsed, never the (possibly huge) tool_response; the ids only outside the tool's input.
Paths are shortened (the repo to '', home to '~') and key-like strings masked before anything is kept.
In the page's console session (console.py sets BOARD_CONSOLE): each event says con: 1, and only messages to that session are handed over."""
import sys, os, re, json, time, subprocess
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try: import local_settings as LS          # (12 Dec: the local settings file; the owner's name. A hook never fails: without it, 'the owner')
except Exception: LS = None

HERE = os.path.dirname(os.path.abspath(__file__)); REPO = os.path.dirname(os.path.dirname(HERE)); HOME = os.path.expanduser('~')
EVENTS = os.environ.get('BOARD_WORK_EVENTS') or os.path.join(HERE, 'events.jsonl'); DATA = os.environ.get('BOARD_WORK_DATA') or os.path.join(HERE, 'data'); PARTMAP = os.path.join(DATA, 'cad_parts.json')
INBOX = os.path.join(DATA, 'inbox.jsonl'); ISTATE = os.path.join(DATA, 'inbox_state.json'); CONSOLE = bool(os.environ.get('BOARD_CONSOLE'))          # (console.py sets it)
VIA_PRE = re.compile(r'(?:python[\d.]*\s+(?:-\S+\s+)*\S*|/work/)$'); VIA_POST = re.compile(r'\s+(focus|pic|task)\b')
TASK_OUT = re.compile(r'\btask ((?:t|focus)_[A-Za-z0-9_]{2,60})\b')          # (log.py task / focus print the task's id)
STAGES = ((re.compile(r'(fea8|fem8|joints8|fea_split|fea_)'), 'stress'), (re.compile(r'cad8'), 'CAD'), (re.compile(r'sourcing'), 'sourcing'), (re.compile(r'(^|/)study/|check_all'), 'checks'),
          (re.compile(r'(^|/)page/|build8'), 'review page'), (re.compile(r'(^|/)work/'), 'dashboard'), (re.compile(r'(^|/)site/'), 'website'), (re.compile(r'(^|/)docs/'), 'planning'))
NOW_EDIT = {'stress': 'Changing the stress study', 'CAD': 'Changing the CAD model', 'sourcing': 'Changing the sourcing', 'checks': 'Changing the checks',
            'review page': 'Changing the review page', 'dashboard': 'Changing the dashboard', 'website': 'Changing the website', 'planning': 'Writing the plan'}          # (10 Dec: an edit's 'now')
MASK = (re.compile(r'(?i)\b(api[_-]?key|access[_-]?key|token|secret|passw(?:or)?d|pwd|auth(?:orization)?|bearer|private[_-]?key)(\s*[=:]\s*|\s+)("[^"]*"|\'[^\']*\'|\S+)'),
        re.compile(r'\b(sk-|ghp_|gho_|ghs_|github_pat_|xox[bpas]-|AKIA|AIza)[A-Za-z0-9_\-]{6,}'))
LONG = re.compile(r'[A-Za-z0-9+/=_]{28,}')
KINDS = {'Edit': 'edit', 'MultiEdit': 'edit', 'Write': 'edit', 'NotebookEdit': 'edit', 'Bash': 'run', 'Read': 'read', 'Grep': 'read', 'Glob': 'read'}
ASK = ('permission_prompt', 'idle_prompt', 'agent_needs_input', 'elicitation_dialog')          # Notification types that wait for the owner
WORDS = {'ask': 'needs you', 'stop': 'done', 'end': 'session ended'}
WTREE = re.compile(r'^\.claude/worktrees/([^/]+)/')
CAP = 8192                                                                         # a Bash command: only its first 6 KB and last 2 KB are read (a heredoc can be huge)
PATHS = re.compile(r'''[^\s'"=<>|;&()`]+'''); PIC = re.compile(r'\.(?:png|jpe?g|webp|svg)$', re.I); VAR = re.compile(r'^\$\{?[A-Za-z_]\w*\}?/'); PATHY = re.compile(r'[\w.~@+\-/]+$')
NOTDIR = ('/usr/', '/bin/', '/sbin/', '/opt/', '/Library/', '/System/', '/Applications/', '/dev/', '/etc/', '~/.')
# ---- the parts of an edit: a small reader of Python (strings, comments and brackets; enough to find calls and their arguments)
MAKERS = {'add': '', 'sleeve': '', 'Plate': '', 'side_plate': '', 'cross_plate': '', 'wire': 'w_', 'plate_by': '', 'get': ''}          # call -> what its id starts with
STR = r'''[rRbBuUfF]{0,2}(?:\'\'\'[\s\S]*?\'\'\'|"""[\s\S]*?"""|'(?:[^'\\\n]|\\.)*'|"(?:[^"\\\n]|\\.)*")'''
STRX = re.compile(STR); STRV = re.compile(r'''([rRbBuUfF]{0,2})(\'\'\'|"""|'|")([\s\S]*)\2$''')
SCAN = re.compile(r'(?P<s>%s)|(?P<c>#[^\n]*)|(?P<n>(?<![\w.])(?:(?:def|class)\s+)?[A-Za-z_]\w*(?:\s*\.\s*[A-Za-z_]\w*)*)(?P<p>\s*\()?|(?P<o>[(\[{])|(?P<x>[)\]}])|(?P<k>,)' % STR)
KWS = re.compile(r'(?P<s>%s)|(?P<c>#[^\n]*)|(?P<w>(?<![\w.])[A-Za-z_]\w*\s*=(?!=))|(?P<o>[(\[{])|(?P<x>[)\]}])|(?P<k>,)' % STR)
TOP = re.compile(r'(?P<s>%s)|(?P<c>#[^\n]*)|(?P<o>[(\[{])|(?P<x>[)\]}])|(?P<op>[+%%,])|(?P<e>:)|(?P<nl>\n)' % STR)
NAME = re.compile(r'[A-Za-z_]\w*$'); ANY = '[A-Za-z0-9_]+'


def short(s): return s.replace(REPO + '/', '').replace(HOME, '~')


def mask(s):
    s = MASK[0].sub(lambda m: m.group(1) + m.group(2) + '***', s); s = MASK[1].sub(lambda m: m.group(1) + '***', s)
    return LONG.sub(lambda m: m.group(0) if m.group(0)[0] == '/' or not (re.search(r'\d', m.group(0)) and re.search(r'[a-z]', m.group(0)) and re.search(r'[A-Z]', m.group(0))) else '***', s)          # (a path is not a key)


def cut(s, n): return s[:n] + ('…' if len(s) > n else '')


def field(raw, name):
    m = re.search(r'"%s"\s*:\s*"((?:[^"\\]|\\.)*)"' % name, raw)
    return json.loads('"%s"' % m.group(1)) if m else ''


def stage_of(s):
    for rx, st in STAGES:
        if rx.search(s): return st
    return ''


def strval(t):
    """a string literal's (prefix, text), or None"""
    m = STRV.match(t) if STRX.fullmatch(t) else None
    return (m.group(1).lower(), m.group(3)) if m else None


def lit(s): return (re.escape(s), bool(s))                                          # an id pattern: (regex, starts with fixed text)


def join(A, B): return [(a[0] + b[0], a[1] if a[0] else b[1]) for a in A for b in B][:64]


def split(e, ch):
    """e cut at ch ('+', '%' or ',') where it is outside strings and brackets"""
    out, d, last = [], 0, 0
    for m in TOP.finditer(e):
        g = m.lastgroup
        if g == 'o': d += 1
        elif g == 'x': d -= 1
        elif g == 'op' and d == 0 and m.group() == ch: out.append(e[last:m.start()].strip()); last = m.end()
    return out + [e[last:].strip()]


def fmt(s, args, text, pos, depth, precise, f):
    """a format string: printf ('xa_%d' % k: args from its right side) or an f-string (f'xa_{i}')"""
    res, i, j = [('', False)], 0, 0
    for m in re.finditer(r'\{[^{}]*\}' if f else r'%[-#0 +]*\d*(?:\.\d+)?[a-zA-Z%]', s):
        res = join(res, [lit(s[i:m.start()])]); t = m.group(); i = m.end()
        if t == '%%': res = join(res, [lit('%')]); continue
        if f: a = arg_alts(t[1:-1].strip(), text, pos, depth, precise)
        elif t[-1] in 'diu': a = [(r'-?\d+', False)]
        else: a = arg_alts(args[j], text, pos, depth, precise) if j < len(args) else None
        j += not f; res = join(res, a or [(ANY, False)])
    return join(res, [lit(s[i:])])


def alts(e, text, pos, depth, precise):
    """the ids an id expression can make, as regex alternatives"""
    res = [('', False)]
    for p in split(e, '+'):
        q = split(p, '%'); s = strval(q[0])
        if len(q) > 1 and s:                                                       # 'xa_%d' % k, 'peme_%s%d' % (sd, k)
            r = q[1]; args = split(r[1:-1], ',') if r[:1] == '(' and r[-1:] == ')' else [r]
            a = fmt(s[1], args, text, pos, depth, precise, False)
        elif s: a = fmt(s[1], [], text, pos, depth, precise, True) if 'f' in s[0] else [lit(s[1])]
        else: a = arg_alts(p, text, pos, depth, precise) or [(ANY, False)]
        res = join(res, a)
    return res


def arg_alts(p, text, pos, depth, precise):
    s = strval(p)
    if s: return [lit(s[1])] if 'f' not in s[0] else fmt(s[1], [], text, pos, depth, precise, True)
    m = re.match(r'(%s)\s*\[[^\[\]]*\]$' % STR, p)                                     # 'abc'[k]: one of its letters
    if m:
        s = strval(m.group(1))
        return [lit(ch) for ch in s[1]] if s and s[1].isalnum() else None
    return name_alts(p, text, pos, depth, precise) if depth < 3 and NAME.match(p) else None


def name_alts(name, text, pos, depth, precise):
    """what a name holds where it is used at pos: its nearest assignment above, in the same function, or (exact reading) the strings of the for loop that sets it"""
    ls = text.rfind('\n', 0, pos) + 1; head = text[ls:pos]; ind = len(head) - len(head.lstrip())
    asg = re.compile(r'(?:^|;)\s*%s\s*=(?!=)\s*(.+?)\s*(?:;|#|$)' % re.escape(name)); nm = re.compile(r'(?<![\w.])%s(?!\w)' % re.escape(name))
    e, n = ls - 1, 0
    while e > 0 and n < 80:
        s = text.rfind('\n', 0, e) + 1; L = text[s:e]; e = s - 1; n += 1; t = L.lstrip()
        if not t or t[0] == '#': continue
        if t.startswith(('def ', 'class ')) and len(L) - len(t) < ind: return None          # the top of its function: a parameter
        m = asg.search(L)
        if m: return alts(m.group(1), text, s, depth + 1, precise)
        m = re.match(r'\s*for\s+(.+?)\s+in\s', L)
        if m and nm.search(m.group(1)):
            if not precise: return None
            it = header(text, s + m.end()); ss = [strval(x.group())[1] for x in STRX.finditer(it)]
            if len(ss) == 1 and STRX.fullmatch(it.strip()) and ss[0].isalnum(): return [lit(ch) for ch in ss[0]]          # for side in 'lr'
            return [lit(x) for x in ss if x] or None
    return None


def header(text, i):
    """a for loop's iterable, from i to the ':' that ends its header (it may run over several lines)"""
    d = 0
    for m in TOP.finditer(text, i):
        g = m.lastgroup
        if g == 'o': d += 1
        elif g == 'x': d -= 1
        elif g in ('e', 'nl') and d <= 0: return text[i:m.start()]
        if m.start() - i > 4000: break
    return text[i:i + 4000]


def block(text, a, b):
    """the top-level block (from a def, class or decorator at the start of a line to the next) that holds text[a:b]: no call or bracket runs over its ends"""
    lo = max(text.rfind('\ndef ', 0, a), text.rfind('\nclass ', 0, a), text.rfind('\n@', 0, a)) + 1
    hi = [x for x in (text.find('\ndef ', b), text.find('\nclass ', b), text.find('\n@', b)) if x >= 0]
    return lo, min(hi) if hi else len(text)


def calls(text, lo=0, hi=None):
    """the calls in text[lo:hi] that make (or name) a part: (start, its '(', its ')', the call, its first argument)"""
    hi = len(text) if hi is None else hi; found, st = [], []
    for m in SCAN.finditer(text, lo, hi):
        g = m.lastgroup
        if g == 'p':
            n = m.group('n'); st.append(['' if re.match(r'(?:def|class)\s', n) else re.sub(r'\s+', '', n), m.start(), m.end() - 1, -1])
        elif g == 'o': st.append(['', m.start(), m.start(), -1])
        elif g == 'x':
            if st:
                f = st.pop()
                if f[0]: found.append(f + [m.start()])
        elif g == 'k':
            if st and st[-1][3] < 0: st[-1][3] = m.start()
    found += [f + [hi] for f in st if f[0]]                                         # (a piece of code that ends inside a call)
    out = []
    for name, a, o, k, c in found:
        nm = name.rsplit('.', 1)[-1]
        if nm not in MAKERS or ('.' in name and nm in ('add', 'get')): continue          # (a set's .add, a dict's .get)
        arg = text[o + 1:k if k >= 0 else c].strip()
        if arg and not re.match(r'[A-Za-z_]\w*\s*=(?!=)', arg): out.append((a, o, c, nm, arg))
    return out


def ids_of(call, text, own):
    """the ids of this file's parts that a call's first argument makes: the exact reading first, then with any unknown name as anything"""
    pre = re.escape(MAKERS[call[3]])
    for precise in (True, False):
        A = [x[0] for x in alts(call[4], text, call[0], 0, precise) if x[1] or pre]
        if A:
            rx = re.compile('(?:%s)$' % '|'.join(pre + a for a in A))
            got = [i for i in own if rx.match(i)]
            if got: return got
    return []


def cpl(a, b):
    """the length of a and b's common start"""
    lo, hi = 0, min(len(a), len(b))
    while lo < hi:
        m = (lo + hi + 1) // 2
        if a[:m] == b[:m]: lo = m
        else: hi = m - 1
    return lo


def changes(tool, ti):
    """each edit as (old, new, replace_all, p, s): p and s the lengths of the start and the end old and new share (what is between changed)"""
    if tool == 'Write': L = [('', str(ti.get('content') or ''), False)]
    else:
        E = [ti] if tool == 'Edit' else [x for x in ti.get('edits') or [] if isinstance(x, dict)] if tool == 'MultiEdit' else []
        L = [(str(x.get('old_string') or ''), str(x.get('new_string') or ''), bool(x.get('replace_all'))) for x in E]
    out = []
    for old, new, rep in L:
        p = cpl(old, new); s = min(cpl(old[::-1], new[::-1]), len(old) - p, len(new) - p)
        out.append((old, new, rep, p, s))
    return out


def cad_parts(path, edits, own):
    """a CAD file's parts that the edits changed (see the top)"""
    C, picked = {}, []
    for T, R, dl in where(path, edits):
        for a, b in R:
            k = (T,) + block(T, a, b)
            if k not in C: C[k] = calls(*k)
            enc = [c for c in C[k] if c[1] < a and c[2] >= b]
            picked += [(max(enc, key=lambda c: c[1]), T)] if enc else [(c, T) for c in C[k] if c[0] < b and c[2] >= a]
        if dl: picked += [(c, dl) for c in calls(dl)]                               # a call the edit took out
    out = []
    for c, T in picked:
        for i in ids_of(c, T, own):
            if i not in out: out.append(i)
    return out


def free_ids(text, a, b, cand, found):
    """the ids of cand quoted in text[a:b], but not inside a keyword argument (allow=[...], into=..., holes={...})"""
    st, prev = [False], ''
    for m in KWS.finditer(text, block(text, a, b)[0]):
        if m.start() >= b: break
        g = m.lastgroup
        if g == 'c': continue
        if g == 's':
            if m.end() > a and not any(st):
                v = strval(m.group())
                if v and v[1] in cand and v[1] not in found: found.append(v[1])
        elif g == 'w':
            if prev in ('(', ',') and len(st) > 1: st[-1] = True
        elif g == 'o': st.append(False)
        elif g == 'x':
            if len(st) > 1: st.pop()
        elif g == 'k': st[-1] = False
        prev = m.group() if g in ('o', 'k') else g
    return found


def lines(t, a, b):
    """the whole lines of t around t[a:b], as (start, end)"""
    return t.rfind('\n', 0, a) + 1, (t.find('\n', b) + 1 or len(t) + 1) - 1


def where(path, edits):
    """the file after the edits (or ''), and each edit's changed ranges in it: (text, [(a, b)], the text the edit took out); an edit not found in the file: its own text"""
    try:
        with open(path, encoding='utf-8', errors='replace') as f: text = f.read()
    except OSError: text = ''
    out = []
    for old, new, rep, p, s in edits:
        at = []
        if text and new:
            k = text.find(new)
            while k >= 0 and len(at) < 25: at.append(k); k = text.find(new, k + len(new))
            if len(at) > (24 if rep else 3): at = []                                # (a short new text found in many places: not where it is)
        if at: out.append((text, [(k + p, k + len(new) - s) for k in at], old[p:len(old) - s]))
        elif new: out.append((new, [(p, len(new) - s)], old[p:len(old) - s]))
        else: out.append((old, [(0, len(old))], ''))
    return out


def parts_of(tool, ti, path, rel):
    """the part ids this edit changed (see the top): none when it changed none"""
    try:
        with open(PARTMAP) as f: pm = json.load(f)
    except (OSError, ValueError): return []
    edits = changes(tool, ti); own = pm.get(rel)
    if own: return cad_parts(path, edits, own)
    # Outside the CAD files a part id counts only when it looks like one ('_' or a digit): a plain word such as 'pin' or 'button'
    # quoted in a test or a UI string is never a part tag (8 Dec).
    every = {i for ids in pm.values() for i in ids if re.search(r'[_0-9]', i)}; out = []
    for T, R, dl in where(path, edits):
        for a, b in R: free_ids(T, *lines(T, a, b), every, out)
        if dl: free_ids(dl, 0, len(dl), every, out)
    return out


def ends(cmd):
    """what of a command is read: all of it up to 8 KB, else its first 6 KB and its last 2 KB (whole lines: after a heredoc comes what runs it)"""
    if len(cmd) <= CAP: return cmd
    t = cmd[-2048:]; return cmd[:6144] + '\n' + t[t.find('\n') + 1:]


def named(cmd):
    """the pictures and the folders a command names, line by line (a '#' hides nothing; shortened; at most 6 and 4)"""
    imgs, dirs = [], []
    for line in ends(cmd).splitlines():
        for t in PATHS.findall(line):
            t = VAR.sub('', t.strip(',:'))                                          # ($S/shots/a.png: the end of a path)
            if len(t) < 3 or len(t) > 240 or t.startswith(('-', 'http:', 'https:', 'file:')) or not PATHY.match(t): continue
            t = short(t); t = MASK[1].sub(lambda m: m.group(1) + '***', MASK[0].sub(lambda m: m.group(1) + m.group(2) + '***', t))
            if PIC.search(t):
                if t not in imgs: imgs.append(t)
            elif '/' in t and '.' not in t.rstrip('/').rsplit('/', 1)[-1] and not t.startswith(NOTDIR):
                t = t.rstrip('/')
                if t and t not in dirs: dirs.append(t)
    return imgs[:6], dirs[:4]


def via(c):
    """(focus or pic, where its arguments start) when the command runs log.py focus / pic (python ... log.py, or .../work/log.py); else None. Only the text round each
    'log.py' is read (bounded: a long command costs nothing)"""
    i = c.find('log.py')
    while 0 <= i < CAP:
        m = VIA_POST.match(c, i + 6, i + 40)
        if m and VIA_PRE.search(c[max(0, i - 160):i]): return m.group(1), m.end()
        i = c.find('log.py', i + 6)
    return None


def outer(raw):
    """the hook's input without its tool_input and tool_response: an agent_id or a session_id inside a tool's input is not this agent's"""
    for key in ('tool_input', 'tool_response'):
        m = re.search(r'"%s"\s*:\s*' % key, raw)
        if m:
            try: raw = raw[:m.start()] + raw[json.JSONDecoder().raw_decode(raw, m.end())[1]:]
            except ValueError: pass
    return raw


def ended(sid):
    """has the agent sid ended? its last step in events.jsonl's last 256 KB: a subagent's stop, a session's end, nothing for 20 minutes, or not there at all"""
    try:
        with open(EVENTS, 'rb') as f: f.seek(0, 2); n = f.tell(); f.seek(max(0, n - 262144)); txt = f.read().decode('utf-8', 'replace')
    except OSError: return False
    key = '"sid":"%s"' % sid
    for line in reversed(txt.splitlines()):
        if key not in line: continue
        try: e = json.loads(line)
        except ValueError: continue
        return e.get('kind') == 'end' or (e.get('kind') == 'stop' and e.get('actor') != 'claude') or time.time() - float(e.get('t') or 0) > 1200
    return True


def task_said(x):
    """(10 Dec) a task attached to a message (the page's MESSAGE chip), as the coordinator reads it: its title and its hidden context"""
    by = ', '.join((b.get('sid') or b.get('actor') or '') + (' (%s)' % b['label'] if b.get('label') else '') for b in (x.get('by') or [])[:6] if isinstance(b, dict))
    return '"%s" (task %s; %s%s%s%s)' % (str(x.get('title') or '')[:80], x.get('id'), ('%s tab' % {'bom': 'BOM'}.get(x['ws'], x['ws'].capitalize())) if x.get('ws') and x['ws'] != 'builder' else 'builder work',
                                       '; parts ' + ', '.join(str(p) for p in (x.get('parts') or [])[:12]) if x.get('parts') else '',
                                       '; agents serving it: ' + by if by else '; no agent serves it', '; jobs ' + ', '.join(str(j) for j in (x.get('jobs') or [])[:6]) if x.get('jobs') else '')


def said(m, via):
    """(10 Dec) a message as its agent reads it (say), with the tasks attached to it (the page's chips) named before its words: '<who> about the task
    "<title>" (task <id>; ...): <words>'. say() itself is left as it is"""
    T = [x for x in (m.get('tasks') or []) if isinstance(x, dict)][:6]
    if not T: return say(m, via)
    s = say(dict(m, parts=[]), via); k = len(say(dict(m, parts=[], text='', sketch_path=None), via)) - len(': (a sketch, no words).')          # (k: where its words start)
    return s[:k] + ' about the task%s %s' % ('s' if len(T) > 1 else '', '; '.join(task_said(x) for x in T)) + s[k:]


def say(m, via):
    to = m.get('to') or {}; P = [str(x) for x in (m.get('parts') or [])][:12]; txt = ' '.join(str(m.get('text') or '').split())
    s = ('From the approvals queue' if m.get('src') == 'approvals' else 'From the coordinator (the main session)' if m.get('src') == 'coordinator' else 'Message from ' + (LS.owner() if LS else 'the owner')) + (' for %s (it has ended; you are the main session)' % (to.get('label') or to.get('sid') or to.get('actor')) if via == 'main' else '')          # (9 Dec: approvals.py tells the agent that asked)
    s += (' about %s' % ', '.join(P) if P else '') + ': ' + (txt.rstrip('.') + '.' if txt else '(a sketch, no words).')
    if m.get('sketch_path'): s += ' Sketch: %s (Read it).' % m['sketch_path']
    return s


def deliver(raw):
    """the owner's messages to this agent (or, in a main session, to an agent that has ended), each once: printed as this PostToolUse's additionalContext"""
    try:
        if not os.path.getsize(INBOX): return
    except OSError: return
    aid = field(raw, 'agent_id'); sid = (aid or field(raw, 'session_id'))[:8]; actor = field(raw, 'agent_type') or 'claude'; main = not aid
    if not sid: return
    import fcntl
    with open(os.path.join(DATA, '.inbox.lock'), 'w') as lk:
        fcntl.flock(lk, fcntl.LOCK_EX)
        try:
            with open(ISTATE) as f: st = json.load(f)
        except (OSError, ValueError): st = {}
        if not isinstance(st, dict) or not isinstance(st.get('delivered'), dict): st = dict(delivered={})
        done = st['delivered']
        with open(INBOX, 'rb') as f: f.seek(0, 2); n = f.tell(); f.seek(max(0, n - 262144)); lines = f.read().decode('utf-8', 'replace').splitlines()
        out, gone = [], {}
        for line in lines:
            try: m = json.loads(line)
            except ValueError: continue
            if not isinstance(m, dict) or not m.get('id') or m['id'] in done or not isinstance(m.get('to'), dict): continue
            to = m['to']; ts = str(to.get('sid') or '')[:8]
            mine = ts == sid if ts else (to.get('actor') == actor and (not main or to.get('main') is True))
            if mine: out.append((m, 'target')); continue
            if main and ts and not CONSOLE:                                         # (the page's console session takes only its own)
                if ts not in gone: gone[ts] = ended(ts)
                if gone[ts]: out.append((m, 'main'))
        if not out: return
        t = round(time.time(), 1)
        for m, via in out: done[m['id']] = dict(t=t, sid=sid, via=via)
        tmp = '%s.%d.tmp' % (ISTATE, os.getpid())
        with open(tmp, 'w') as f: json.dump(st, f)
        os.replace(tmp, ISTATE)
    sys.stdout.write(json.dumps({'hookSpecificOutput': {'hookEventName': 'PostToolUse', 'additionalContext': ' '.join(said(m, via) for m, via in out)}})); sys.stdout.flush()


# ---------------- (6 Dec) the JOB REGISTRY at creation: an Agent / Task call registers its subagent (title, tags), its steps add parts, its end ends it ----------------
def _ti(raw, whole):
    m = re.search(r'"tool_input"\s*:\s*\{', raw)
    if not m: return {}
    for t in (raw, whole):
        try:
            d = json.JSONDecoder().raw_decode(t, m.end() - 1)[0]
            return d if isinstance(d, dict) else {}
        except ValueError: continue
    return {}


def cli_pid():
    """the claude process this hook runs for (the job's owner): the first ancestor that is claude or node"""
    pid = os.getppid()
    for _ in range(4):
        try: q = subprocess.run(['ps', '-o', 'ppid=,comm=', '-p', str(pid)], capture_output=True, text=True, timeout=3).stdout.split(None, 1)
        except Exception: break
        if len(q) < 2: break
        if re.search(r'claude|node', os.path.basename(q[1].strip()), re.I): return pid
        pid = int(q[0])
    return os.getppid()


TAGS_LINE = re.compile(r'^\s*TAGS:\s*(.+)$', re.M)
QUOTED_ID = re.compile(r'''[`'"]([A-Za-z][A-Za-z0-9_@.:-]{1,60})[`'"]''')


def prompt_tags(prompt, ids):
    """an agent prompt's job tags. A 'TAGS:' line is the whole truth: its parts= only, never inferred (none named: no parts). Without one, a part is inferred only from a
    token that looks like a part id (it holds '_' or a digit, or it is backquoted or quoted) AND is in the part map: plain words ('button', 'deck') are never part tags."""
    import common as W
    m = TAGS_LINE.search(prompt)
    if m: return W.job_tags(m.group(1))
    quoted = set(QUOTED_ID.findall(prompt)); tags = {}
    named = [t for t in dict.fromkeys(re.findall(r'[A-Za-z][A-Za-z0-9_@-]{1,60}', prompt) + sorted(quoted))
             if t in ids and (t in quoted or re.search(r'[_0-9]', t))]
    if named: tags['parts'] = named[:40]
    return tags


def _response(whole, n=20000):
    k = whole.find('"tool_response"')
    return whole[k:k + n] if k >= 0 else ''


def workflow_job(top, raw, whole):
    """(10 Dec) a Workflow run registers as an agent job (the tool has no PreToolUse here; it returns at once with its run id): title = its meta
    description, tags = the first TAGS: line of its script (never guessed); serve.py's sweep follows its journal and ends it"""
    import common as W
    ti = _ti(raw, whole); script = str(ti.get('script') or '')
    if not script and ti.get('scriptPath'):
        try: script = open(str(ti['scriptPath']), encoding='utf-8').read()
        except OSError: script = ''
    resp = _response(whole)
    try: open(os.path.join(DATA, 'hook_last_workflow.json'), 'w').write(whole[:6000])          # (the tool's real hook input, for the next reader of this code)
    except OSError: pass
    run = (re.search(r'Run ID:\s*(wf_[A-Za-z0-9-]+)', resp) or re.search(r'"run_?[iI]d"\s*:\s*"(wf_[A-Za-z0-9-]+)"', resp)
           or re.search(r'\b(wf_[0-9a-f]{8}-[0-9a-f]{3,})\b', resp))
    if not run: return                                                            # (not launched: nothing runs)
    task = re.search(r'Task ID:\s*([A-Za-z0-9]+)', resp) or re.search(r'"task_?[iI]d"\s*:\s*"([A-Za-z0-9]+)"', resp)
    tdir = re.search(r'Transcript dir:\s*([^\s\\"]+)', resp) or re.search(r'"transcript_?[dD]ir"\s*:\s*"([^"\\]+)"', resp)
    if not tdir and field(top, 'transcript_path') and field(top, 'session_id'):          # (the session's own folder: <project>/<session>/subagents/workflows/<run>)
        tdir = re.match(r'(.*)', os.path.join(os.path.dirname(field(top, 'transcript_path')), field(top, 'session_id'), 'subagents', 'workflows', run.group(1)))
    meta = lambda k: re.search(r'\b%s\s*:\s*([\'"`])(.{1,600}?)\1' % k, script)          # (10 Dec: a 230-character description fell back to the bare name)
    title = (meta('description') or meta('name'))
    title = title.group(2) if title else str(ti.get('name') or 'Workflow')
    title = ' '.join(title.split())
    if len(title) > 108: title = title[:108].rsplit(' ', 1)[0].rstrip(',;:( ') + ' …'          # (job titles hold 110 characters: cut at a word)
    m = TAGS_LINE.search(script) or re.search(r'TAGS:\s*([^\n`\'"\\]+)', script)          # (in a script the line usually opens a prompt string: `TAGS: ...)
    tags = W.job_tags(m.group(1)) if m else {}
    # (10 Dec) no tab is guessed from words: a task's tab is its TAGS line's ws= (or the tab its kind= names); none: it shows only in Activity
    W.job_create('Workflow: ' + ' '.join(title.split())[:110], kind='agent', tags=tags, parent=(field(top, 'agent_id') or field(top, 'session_id'))[:40], owner_pid=cli_pid(),
                 state='running', step='started', id='workflow_' + run.group(1)[3:], session=field(top, 'session_id')[:40], agent=None,
                 workflow_run=run.group(1), workflow_dir=tdir.group(1) if tdir else '', workflow_task=task.group(1) if task else '')


def resume_job(top, raw, whole):
    """(10 Dec) a SendMessage that resumed a background agent registers that agent again (its SubagentStop ends it): title = the message's
    first line, tags = its TAGS: line (never guessed)"""
    import common as W
    am = re.search(r'resumedAgentId\W{1,6}(a[0-9a-f]{8,})', _response(whole, 4000))
    if not am: return
    ti = _ti(raw, whole); msg = str(ti.get('message') or '')
    first = next((l.strip() for l in msg.splitlines() if l.strip() and not TAGS_LINE.match(l)), 'Resumed agent')
    tags = prompt_tags(msg, {i for v in W.part_map().values() for i in v})
    live = next((j for j in W.job_list(since=time.time() - 172800, recent=True) if j.get('kind') == 'agent' and j.get('agent') == am.group(1)
                 and j.get('state') in ('running', 'waiting') and not j.get('workflow_run')), None)
    if live:                                                                      # (the agent's job is still open, e.g. waiting on its check round: it runs again, one job)
        W.job_update(live['id'], state='running', step='resumed: ' + first[:140], tags=tags)
        return
    tid = re.sub(r'[^A-Za-z0-9_-]', '', field(top, 'tool_use_id') or '')
    W.job_create(first[:120], kind='agent', tags=tags, parent=(field(top, 'agent_id') or field(top, 'session_id'))[:40], owner_pid=cli_pid(), state='running',
                 step='resumed', id=('agent_' + tid[-40:]) if tid else None, tool_use_id=tid, session=field(top, 'session_id')[:40], agent=am.group(1))


def agent_job(ev, top, raw, whole):
    import common as W
    tid = re.sub(r'[^A-Za-z0-9_-]', '', field(top, 'tool_use_id') or ''); jid = ('agent_' + tid[-40:]) if tid else None
    if ev == 'PreToolUse':
        ti = _ti(raw, whole); desc = ' '.join(str(ti.get('description') or 'Agent').split())[:120]; prompt = str(ti.get('prompt') or '')
        tags = prompt_tags(prompt, {i for v in W.part_map().values() for i in v})
        W.job_create(desc, kind='agent', tags=tags, parent=(field(top, 'agent_id') or field(top, 'session_id'))[:40], owner_pid=cli_pid(), state='running', step='started', id=jid,
                     tool_use_id=tid, session=field(top, 'session_id')[:40], subagent_type=str(ti.get('subagent_type') or '')[:40], agent=None)
        return
    j = W.job_load(jid) if jid else None                                          # PostToolUse: a foreground agent has finished; a background one only started (its id comes back)
    if not j or j.get('state') not in ('running', 'waiting'): return
    if ev == 'PostToolUseFailure':
        W.job_end(jid, 'failed', 'Agent tool failed')
        return
    k = whole.find('"tool_response"'); resp = whole[k:k + 20000] if k >= 0 else ''
    am = re.search(r'agent[_ ]?[iI]d\W{1,6}(a[0-9a-f]{8,})', resp) or re.search(r'\b(a[0-9a-f]{16})\b', resp)
    if am and not j.get('agent'): W.job_update(jid, agent=am.group(1))
    if not (am and re.search(r'background|async|launched', resp, re.I)): W.job_end(jid, 'done', 'returned')


def wf_label(run_job, aid):
    """a workflow agent's label, from its run's journal ('started' records)"""
    try:
        with open(os.path.join(run_job.get('workflow_dir') or '', 'journal.jsonl'), encoding='utf-8', errors='replace') as f:
            for line in f:
                if '"%s"' % aid in line and '"started"' in line: return str(json.loads(line).get('label') or '')
    except (OSError, ValueError): pass
    return ''


def agent_step(aid, top, e, now='', cmd=''):
    """a subagent's step: its job's newest step, and the parts it edits added to its tags (its job: the one with its agent id, else the newest unclaimed one of its session).
    (10 Dec) now: what it does now in plain words, its task's 'now' line: the description of its tool call, else the kind of work (a command: common.plain_now).
    (10 Dec) A workflow's agent has its own job (its own TAGS line and label: common.workflow_agent_job): the run's job never takes its parts or its steps"""
    import common as W
    J = [j for j in W.job_list(since=time.time() - 172800, recent=True) if j.get('kind') == 'agent' and j.get('state') in ('running', 'waiting')]
    j = next((x for x in J if x.get('agent') == aid), None)
    if not j:
        wf = next((x for x in J if x.get('workflow_dir') and os.path.exists(os.path.join(x['workflow_dir'], 'agent-%s.meta.json' % aid))), None)
        if wf: j = W.workflow_agent_job(wf, aid, wf_label(wf, aid))
    if not j:
        s8 = (field(top, 'session_id') or '')[:8]; j = next((x for x in J if not x.get('agent') and not x.get('workflow_run') and s8 and str(x.get('parent') or '').startswith(s8)), None)
        if j: W.job_update(j['id'], agent=aid)
    if j: W.job_update(j['id'], step=e.get('text') or None, now=now or (W.plain_now(cmd) if cmd else '') or None, tags=dict(parts=e['parts']) if e.get('parts') else None,
                       state='running' if j.get('state') == 'waiting' else None)          # (a waiting agent at work again)


def bind_task(c, v, top, whole):
    """(10 Dec) an agent ran log.py task or log.py focus: it serves that task (the task's PAUSE pauses it; a MESSAGE about the task names it). The id: in the
    command (task update|end <id>), else in what it printed ('task <id> · ...')"""
    import common as W
    aid = field(top, 'agent_id'); sid = (aid or field(top, 'session_id'))[:8]
    if not sid: return
    seg = re.split(r'[;&|\n]', c[v[1]:v[1] + 2000], 1)[0].split(); ids = []
    if v[0] == 'task' and (not seg or seg[0] not in ('start', 'update', 'end')): return          # (task list names every task: it binds none)
    if v[0] == 'task' and len(seg) >= 2 and seg[0] in ('update', 'end'): ids.append(seg[1].strip('"\''))
    ids += [i for i in TASK_OUT.findall(_response(whole, 6000)) if i not in ids]
    if not ids: return
    J = next((j for j in W.job_list(since=time.time() - 172800, recent=True) if aid and j.get('agent') == aid and j.get('state') in ('running', 'waiting')), None)
    for i in ids[:4]:
        try: W.task_bind(i, dict(sid=sid, actor=field(top, 'agent_type') or 'claude', main=not aid, label=(J or {}).get('title') or ''), job=J['id'] if J else None)
        except (OSError, ValueError): pass


def agent_stop(top):
    """a subagent went idle: its job ends, unless jobs it started still run (in its worktree or as its registry children): then it
    waits on them, listing them; it ends when it stops again with nothing pending, or when its owner process is gone (serve.py)"""
    import common as W
    aid = field(top, 'agent_id')
    cwd = field(top, 'cwd')
    tree = WTREE.match(os.path.relpath(cwd, REPO) + '/') if cwd and os.path.isabs(cwd) and cwd.startswith(REPO + os.sep) else None
    worktree = os.path.join(REPO, '.claude', 'worktrees', tree.group(1)) if tree else ''
    for j in W.job_list(since=time.time() - 172800, recent=True):
        if j.get('kind') != 'agent' or j.get('agent') != aid or j.get('state') not in ('running', 'waiting') or j.get('workflow_run'):
            continue                                                              # (a workflow's job ends in serve.py's sweep, never with one of its agents)
        kids = W.job_children(j, worktree)
        if kids:
            names = ', '.join(k.get('title') or k['id'] for k in kids[:3]) + (' and %d more' % (len(kids) - 3) if len(kids) > 3 else '')
            W.job_update(j['id'], state='waiting', step='waiting on ' + names, children=[k['id'] for k in kids])
        else:
            W.job_end(j['id'], 'done', 'stopped by itself (SubagentStop)')


def main():
    raw = whole = sys.stdin.read()
    if len(raw) > 65536:                                                          # a huge tool_response: the fields are before it (and maybe after it)
        k = raw.find('"tool_response"')
        if k > 0: raw = raw[:k] + '\n' + raw[-16384:]
    top = outer(raw)                                                              # (the ids, the event and the tool: never from inside the tool's input)
    ev = field(top, 'hook_event_name') or 'PostToolUse'; tool = field(top, 'tool_name') or 'tool'; kind = KINDS.get(tool, 'tool')
    if tool in ('Agent', 'Task') and ev in ('PreToolUse', 'PostToolUse', 'PostToolUseFailure'):
        try: agent_job(ev, top, raw, whole)
        except Exception: pass
    if tool == 'Workflow' and ev == 'PostToolUse':
        try: workflow_job(top, raw, whole)
        except Exception: pass
    if tool == 'SendMessage' and ev == 'PostToolUse':
        try: resume_job(top, raw, whole)
        except Exception: pass
    if ev == 'SubagentStop' and field(top, 'agent_id'):
        try: agent_stop(top)
        except Exception: pass
    if ev == 'SessionEnd' and field(top, 'session_id'):
        try:
            import common as W
            session = field(top, 'session_id')[:40]
            for j in W.job_list():
                if j.get('session') == session and j.get('state') in ('running', 'waiting'):
                    W.job_end(j['id'], 'stopped', 'Agent session ended')
        except (OSError, ValueError):
            pass
    if ev == 'PreToolUse':
        if tool != 'Bash': return
        kind = 'start'
    elif ev == 'PostToolUseFailure': kind = 'fail'
    elif ev == 'Notification':
        nt = field(top, 'notification_type'); kind = 'ask' if nt in ASK else 'stop' if nt == 'agent_completed' else ''
        if not kind: return
    elif ev in ('Stop', 'SubagentStop'): kind = 'stop'
    elif ev == 'StopFailure': kind = 'fail'
    elif ev == 'SessionEnd': kind = 'end'
    elif ev != 'PostToolUse': return
    e = dict(t=round(time.time(), 1), actor=(field(top, 'agent_type') or 'claude')[:30], kind=kind, stage='', text=tool)
    if ev in ('PreToolUse', 'PostToolUse', 'PostToolUseFailure'):
        ti = {}; plain = run = ''; m = re.search(r'"tool_input"\s*:\s*\{', raw)
        if m:
            try: ti = json.JSONDecoder().raw_decode(raw, m.end() - 1)[0]
            except ValueError:
                try: ti = json.JSONDecoder().raw_decode(whole, m.end() - 1)[0]      # ('"tool_response"' inside the tool's input)
                except ValueError: ti = {}
        if not isinstance(ti, dict): ti = {}
        path = ti.get('file_path') or ti.get('notebook_path') or ti.get('path') or ''; path = path if isinstance(path, str) else ''
        rel = os.path.relpath(path, REPO) if path and os.path.isabs(path) and path.startswith(REPO + os.sep) else (path.replace(HOME, '~') if path else '')
        w = WTREE.match(rel)
        if w: rel = rel[w.end():]; e['wt'] = w.group(1)[:40]                    # an edit in a worktree: the same parts as in the main checkout
        if tool == 'Bash':
            c = str(ti.get('command', '')); cmd = mask(short(' '.join(c[:CAP].split()))); d = mask(short(' '.join(str(ti.get('description') or '').split())))
            e['text'] = 'Bash: ' + cut(d or cmd, 60); e['stage'] = stage_of(cmd); plain, run = (cut(d, 80), '') if d else ('', cmd[:2000])          # (10 Dec: a command never shows as itself)
            imgs, dirs = named(c); v = via(c)
            if v:
                e['via'] = v[0]; fids = []
                for tok in re.split(r'[;&|\n]', c[v[1]:v[1] + 2000], 1)[0].split():          # (focus: the ids it names, so the page pairs that note with this agent)
                    if tok.startswith('-') or v[0] != 'focus': break
                    fids += [x for x in tok.strip('"\'').split(',') if re.match(r'^[A-Za-z0-9_@-]{1,80}$', x)]
                if fids: e['fids'] = fids[:40]
            if imgs: e['imgs'] = imgs
            if dirs: e['dirs'] = dirs
        elif rel:
            e['text'] = tool + ' ' + os.path.basename(rel); e['file'] = rel[:200]; e['stage'] = stage_of(rel); plain = NOW_EDIT.get(e['stage'], 'Changing a file') if kind == 'edit' else ''
        elif ti.get('pattern'):
            e['text'] = cut(tool + ' ' + mask(short(str(ti['pattern']))), 80)
        if kind == 'edit' and rel.startswith('v10/') and rel.endswith('.py'):
            ids = parts_of(tool, ti, path, rel)
            if ids: e['parts'] = ids[:80]
    elif ev == 'StopFailure': e['text'] = 'stopped on an error'
    else: e['text'] = (cut(mask(short(' '.join(field(top, 'message').split()))), 80) if kind == 'ask' else '') or WORDS[kind]
    sid = field(top, 'agent_id') or field(top, 'session_id')
    if sid: e['sid'] = sid[:8]
    if CONSOLE: e['con'] = 1                                                      # (a step of the page's own console session)
    if not e['stage']: del e['stage']
    with open(EVENTS, 'a') as f: f.write(json.dumps(e, separators=(',', ':')) + '\n')
    if field(top, 'agent_id') and ev in ('PostToolUse', 'PreToolUse') and (e.get('parts') or kind in ('edit', 'start')):
        try: agent_step(field(top, 'agent_id'), top, e, plain, run)
        except Exception: pass
    if ev == 'PostToolUse' and e.get('via') in ('task', 'focus'):
        try: bind_task(str(ti.get('command', '')), via(str(ti.get('command', ''))), top, whole)
        except Exception: pass
    if ev == 'PostToolUse': deliver(top)


if __name__ == '__main__':
    try: main()
    except BaseException: pass
    try: sys.stdout.flush()
    except BaseException: pass
    os._exit(0)
