"""common.py — the work dashboard's files, shared by serve.py, log.py and server_watch.py (stdlib only).
  events.jsonl                   one event a line: {t, actor, kind, stage, text, parts?, file?, case?, wt?, ...}; t in seconds since 1970
  data/issues/<id>/issue.json    an issue, shaped like a BCF topic (buildingSMART): topic, components, viewpoint, markup, snapshot, comments
  data/issues/<id>/*.png         its snapshot and the snapshots of its comments
  data/server.json               the stress server's queue, as server_watch.py last saw it
  data/cad_parts.json            which part ids each CAD file defines (for hook.py, which must stay fast)
  data/reviewed.json             the owner's review checkpoint: each part's geometry fingerprint when they last pressed REVIEWED
  data/selection.json            the part the owner has selected in the page (log.py sel)
  data/images.jsonl              the picture feed (serve.py watches the folders in data/watch.json): one new or rewritten picture a line {t, kind 'image', file, img {r, p, m, b}, n?}
  data/thumbs/                   its small cached thumbnails
  data/control.json              the owner's pauses from the page {pauses: [{id, t, until, sid, actor, main, label, parts, note}]}: control.py (a PreToolUse hook) denies that agent's tool calls
  data/inbox.jsonl               the owner's messages and sketches to a worker, one a line {id, t, to {sid, actor, main, label}, parts, text, sketch_path}; data/sketches/<id>.png
  data/inbox_state.json          which were delivered {delivered: {id: {t, sid, via}}}: hook.py hands each to its agent once (an agent that has ended: to the main session)
  data/plan.json                 the coordinator's step list {title, t, steps: [{title, state done|running|next|blocked, who, eta, note}]} (log.py plan)
  data/jobs.json                 each worker's job title {agent id prefix or worktree tag: title} (log.py job)
  <picture>.json                 a picture's sidecar {parts, kind render|plot|stress|drawing|qa, what, agent, t} (log.py pic; the study scripts that draw write their own)
  data/console/                  the page's own Claude session (console.py): stream.jsonl (what it says and does, for the page), state.json (the session to resume),
                                 console.sock (its commands; 0600 in a 0700 folder: console_sock()), console.log
  data/devices.json              (6 Dec) the devices paired to open the dashboard over the Wi-Fi {devices: [{id, hash, name, ip, t, seen}], codes: [{hash, exp, t}]}:
                                 only hashes (SHA-256) of their keys and of the pending one-time pairing codes; 0600
An issue an agent opens waits for the owner's approval (topic.approved null until they press APPROVE; the owner's own and the older ones count as approved); its 'work'
{by, sid, session, ask} links it to the session that wrote it and the owner's words it came from.
data/ and events.jsonl are not committed (.gitignore). In a git worktree they are the main checkout's (one dashboard); the design and its checks stay this checkout's."""
import os, sys, json, time, uuid, re, base64, contextlib, datetime, hashlib, tempfile, hmac, secrets, subprocess, glob, socket
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import local_settings as LS          # (12 Dec: this computer's settings, the environment and ~/Own-Everything-local/config.env, before anything reads them)

WORK = os.path.dirname(os.path.abspath(__file__)); V10 = os.path.dirname(WORK); REPO = os.path.dirname(V10)


def _main_work():
    """(the main checkout's v10/work, this worktree's folder name) when REPO is a git worktree (.git is a file: 'gitdir: <main>/.git/worktrees/<name>'); else (WORK, '')"""
    g = os.path.join(REPO, '.git')
    if not os.path.isfile(g): return WORK, ''
    try:
        with open(g) as f: m = re.match(r'gitdir:\s*(.+)', f.read().strip())
        gd = os.path.normpath(os.path.join(REPO, m.group(1).strip()))
        if os.path.basename(os.path.dirname(gd)) == 'worktrees' and os.path.basename(os.path.dirname(os.path.dirname(gd))) == '.git':
            mw = os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(gd))), 'v10', 'work')
            return (mw if os.path.isdir(mw) else WORK), os.path.basename(REPO)
    except (OSError, AttributeError): pass
    return WORK, ''


MAIN_WORK, WT = _main_work()
DATA = os.environ.get('BOARD_WORK_DATA') or os.path.join(MAIN_WORK, 'data'); ISSUES = os.path.join(DATA, 'issues')          # (BOARD_WORK_DATA / _EVENTS: elsewhere, for tests)
EVENTS = os.environ.get('BOARD_WORK_EVENTS') or os.path.join(MAIN_WORK, 'events.jsonl')
SERVER = os.path.join(DATA, 'server.json'); PARTMAP = os.path.join(DATA, 'cad_parts.json'); PARTS_JSON = os.path.join(V10, 'out', 'parts.json')
REVIEWED = os.path.join(DATA, 'reviewed.json'); SELECTION = os.path.join(DATA, 'selection.json'); IMAGES = os.path.join(DATA, 'images.jsonl')
STATUSES = ('open', 'in progress', 'ready for review', 'closed', 'reopened')
AUTHORS = ('owner', 'claude')
ID_RE = re.compile(r'^\d{4}$'); FILE_RE = re.compile(r'^[a-z0-9_]+\.png$')
CONTROL = os.path.join(DATA, 'control.json'); INBOX = os.path.join(DATA, 'inbox.jsonl'); INBOX_STATE = os.path.join(DATA, 'inbox_state.json')
PLAN = os.path.join(DATA, 'plan.json'); JOBS = os.path.join(DATA, 'jobs.json'); SKETCHES = os.path.join(DATA, 'sketches')
PIC_KINDS = ('render', 'plot', 'stress', 'drawing', 'qa'); PLAN_STATES = ('done', 'running', 'next', 'blocked'); FOCUS_STATES = ('working', 'testing', 'blocked', 'done')
PART_RE = re.compile(r'^[A-Za-z0-9_@-]{1,80}$'); SID_RE = re.compile(r'^[A-Za-z0-9_-]{0,40}$')


def now_iso(): return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


PLAYBOOK_MODULES = ('fdm', 'wood', 'sheet_metal', 'cnc', 'stress', 'joints', 'electrical', 'folding_board')          # (9 Dec: docs/playbook/<name>.md)
PLAYBOOK_OLD_NAMES = {'mechanisms': 'joints'}          # (18 Dec: a module's earlier name still reads it)


def playbook_module(name):
    """One domain module of the CAD playbook (docs/playbook/<name>.md)."""
    name = PLAYBOOK_OLD_NAMES.get(name, name)
    if name not in PLAYBOOK_MODULES: raise ValueError('a playbook module: %s' % ', '.join(PLAYBOOK_MODULES))
    with open(os.path.join(REPO, 'docs', 'playbook', name + '.md'), encoding='utf-8') as f:
        return f.read().strip()


def playbook_index():
    """[(name, title, summary)] of the domain modules, from each file's heading and summary comment."""
    out = []
    for name in PLAYBOOK_MODULES:
        text = playbook_module(name)
        title = text.split('\n', 1)[0].lstrip('# ').strip()
        m = re.search(r'<!-- summary: (.*?) -->', text)
        out.append((name, title, m.group(1).strip() if m else ''))
    return out


def cad_playbook(modules=None):
    """The repository guidance shared by the dashboard's CAD agents: the core (docs/CAD_PLAYBOOK.md) and its domain modules
    (None: all of them, for the board console and agents that change the builder; a list: only those)."""
    with open(os.path.join(REPO, 'docs', 'CAD_PLAYBOOK.md'), encoding='utf-8') as f:
        core = f.read().strip()
    chosen = PLAYBOOK_MODULES if modules is None else [m for m in PLAYBOOK_MODULES if m in {PLAYBOOK_OLD_NAMES.get(x, x) for x in modules}]
    return '\n\n'.join([core] + [re.sub(r'<!-- summary: .*? -->\n*', '', playbook_module(m)) for m in chosen])


def add_event(actor, kind, stage, text, *, event_path=None, **kw):
    """append one event (a single short write: lines from several writers do not mix)"""
    e = dict(t=round(time.time(), 1), actor=str(actor)[:40], kind=str(kind)[:20], stage=str(stage)[:20], text=str(text)[:300])
    e.update({k: v for k, v in kw.items() if v not in (None, '', [], {})})
    if WT: e['wt'] = WT
    with open(event_path or EVENTS, 'a') as f: f.write(json.dumps(e, separators=(',', ':')) + '\n')
    return e


def read_events(n=400, path=None):
    """the last n events (reads only the end of the file); path: another file of one JSON a line (data/images.jsonl)"""
    path = path or EVENTS
    if not os.path.exists(path): return []
    with open(path, 'rb') as f:
        f.seek(0, 2); size = f.tell(); f.seek(max(0, size - max(400 * 1024, n * 320))); raw = f.read().decode('utf-8', 'replace')
    out = []
    for line in raw.splitlines()[-n:]:
        try: out.append(json.loads(line))
        except ValueError: pass
    return out


@contextlib.contextmanager
def locked(data=None):
    """one writer at a time for the issues (serve.py and log.py may both write)"""
    import fcntl
    data = data or DATA
    os.makedirs(os.path.join(data, 'issues'), exist_ok=True)
    with open(os.path.join(data, '.lock'), 'w') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try: yield
        finally: fcntl.flock(f, fcntl.LOCK_UN)


def _write_json(path, obj):
    tmp = path + '.tmp'
    with open(tmp, 'w') as f: json.dump(obj, f, indent=1)
    os.replace(tmp, path)


def _save_png(data_url, path):
    """a 'data:image/png;base64,...' URL to a file; anything that is not a PNG is refused"""
    if not data_url: return False
    m = re.match(r'^data:image/png;base64,(.+)$', data_url, re.S)
    if not m: raise ValueError('snapshot is not a PNG data URL')
    b = base64.b64decode(m.group(1))
    if not b.startswith(b'\x89PNG\r\n\x1a\n') or len(b) > 20 * 1024 * 1024: raise ValueError('snapshot is not a PNG (or larger than 20 MB)')
    with open(path, 'wb') as f: f.write(b)
    return True


def issue_path(iid, name='issue.json', *, data=None):
    if not ID_RE.match(str(iid)) or not (name == 'issue.json' or FILE_RE.match(name)): raise ValueError('bad issue id or file name')
    return os.path.join(data or DATA, 'issues', iid, name)


def load_issue(iid, *, data=None):
    with open(issue_path(iid, data=data)) as f: return json.load(f)


def list_issues(*, data=None):
    directory = os.path.join(data or DATA, 'issues')
    if not os.path.isdir(directory): return []
    out = []
    for d in sorted(os.listdir(directory)):
        if ID_RE.match(d) and os.path.exists(os.path.join(directory, d, 'issue.json')):
            try: out.append(load_issue(d, data=data))
            except (ValueError, OSError): pass
    return out


def issue_mtimes():
    if not os.path.isdir(ISSUES): return {}
    out = {}
    for d in os.listdir(ISSUES):
        f = os.path.join(ISSUES, d, 'issue.json')
        if ID_RE.match(d) and os.path.exists(f): out[d] = os.path.getmtime(f)
    return out


_DH = None


def design_now():
    """(this checkout's design fingerprint (study/design_hash.py), out/checked.json with its time, or None): a check result counts only for the design it ran on"""
    global _DH
    if _DH is None:
        import importlib.util
        sp = importlib.util.spec_from_file_location('design_hash', os.path.join(V10, 'study', 'design_hash.py')); _DH = importlib.util.module_from_spec(sp); sp.loader.exec_module(_DH)
    f = os.path.join(V10, 'out', 'checked.json')
    try:
        with open(f) as fh: ck = json.load(fh)
        ck['t'] = round(os.path.getmtime(f), 1)
    except (OSError, ValueError, TypeError): ck = None
    return _DH.design_hash(), ck


def _work(w):
    """an issue's link to the work that wrote it: {by, sid (8 characters), session, ask (the owner's words it came from)}"""
    if not isinstance(w, dict): return None
    out = dict(by=_line(w.get('by'), 40), sid=str(w.get('sid') or '')[:8], session=str(w.get('session') or '')[:40], ask=' '.join(str(w.get('ask') or '').split())[:400])
    if not SID_RE.match(out['sid']) or not SID_RE.match(out['session']): raise ValueError('work: sid and session are ids')
    return {k: v for k, v in out.items() if v} or None


def new_issue(title, text, author='claude', parts=None, viewpoint=None, markup=None, snapshot=None, status='open', work=None, *, data=None):
    """a new topic: title, its text, the parts it is about, the view it was drawn in, the markup and a snapshot (all optional but the title); an agent's (author claude)
    may start 'in progress' and waits for the owner's APPROVE (topic.approved null); work: the session that wrote it (_work)"""
    title = str(title or '').strip()[:200]
    if not title: raise ValueError('an issue needs a title')
    if status not in ('open', 'in progress'): raise ValueError("a new issue is 'open' or 'in progress'")
    author = author if author in AUTHORS else 'claude'; t = now_iso(); work = _work(work)          # (an unknown author is not the owner)
    with locked(data):
        ids = [int(d) for d in os.listdir(os.path.join(data or DATA, 'issues')) if ID_RE.match(d)]; iid = '%04d' % (max(ids) + 1 if ids else 1)
        os.makedirs(os.path.join(data or DATA, 'issues', iid))
        vp = dict(viewpoint or {}); iso = [str(p) for p in vp.get('isolated') or []]
        issue = dict(id=iid, guid=str(uuid.uuid4()), format='folding-board issue 1 (BCF-like: topic, components, viewpoint, markup, snapshot, comments)',
                     topic=dict(title=title, description=str(text or '')[:5000], status=status, type='issue', creation_date=t, creation_author=author, modified_date=t, modified_author=author,
                                approved=t if author == 'owner' else None),
                     components=dict(selection=[str(p) for p in (parts or [])][:200], visibility=dict(default_visibility=not iso, exceptions=iso)),
                     viewpoint=dict(vp, guid=str(uuid.uuid4())), markup=markup or dict(strokes2d=[], strokes3d=[]),
                     snapshot='snapshot.png' if _save_png(snapshot, issue_path(iid, 'snapshot.png', data=data)) else None,
                     comments=[], history=[dict(status=status, date=t, author=author)])
        if work: issue['work'] = work
        _write_json(issue_path(iid, data=data), issue)
    add_event(author, 'issue', 'issues', '#%s opened: %s' % (iid, title), event_path=os.path.join(data, 'events.jsonl') if data else None, parts=issue['components']['selection'][:40], issue=iid, sid=(work or {}).get('sid'), con=1 if (work or {}).get('by') == 'console' else None)
    return issue


def update_issue(iid, status=None, comment=None, author='claude', snapshot=None, approve=False, *, data=None):
    """a status change (open -> in progress -> ready for review -> closed, or reopened) and/or a comment (with its own snapshot); approve: the owner's APPROVE of an agent's issue.
    Only the owner closes. An agent's 'ready for review' needs the checks run on exactly this design (out/checked.json's fingerprint is the current one): the history keeps
    that proof {design, failed}; failing checks do not block it, they show on the issue"""
    author = author if author in AUTHORS else 'claude'
    if status is not None and status not in STATUSES: raise ValueError('status must be one of %s' % ', '.join(STATUSES))
    if status == 'closed' and author != 'owner': raise ValueError('only %s closes, in the page' % LS.owner())
    if approve and author != 'owner': raise ValueError('only %s approves, in the page' % LS.owner())
    with locked(data):
        issue = load_issue(iid, data=data); t = now_iso(); said = []; proof = None
        if status == 'ready for review' and author != 'owner' and status != issue['topic']['status']:
            if data is not None:
                raise ValueError('Attach the project checks before requesting review.')
            h, ck = design_now()
            if not ck or ck.get('design') != h: raise ValueError('not ready: run v10/study/check_all.sh on this design first')
            proof = dict(design=h, failed=int(ck.get('failed') or 0))
        if comment and str(comment).strip():
            c = dict(guid=str(uuid.uuid4()), date=t, author=author, comment=str(comment).strip()[:5000])
            name = 'comment_%d.png' % (len(issue['comments']) + 1)
            if snapshot and _save_png(snapshot, issue_path(iid, name, data=data)): c['snapshot'] = name
            issue['comments'].append(c); said.append('reply')
        if approve and issue['topic'].get('approved', t) is None: issue['topic']['approved'] = t; said.append('approved')
        if status is not None and status != issue['topic']['status']:
            issue['topic']['status'] = status; issue['history'].append(dict(status=status, date=t, author=author, **({'proof': proof} if proof else {}))); said.append(status)
        if not said: return issue
        issue['topic']['modified_date'] = t; issue['topic']['modified_author'] = author
        _write_json(issue_path(iid, data=data), issue)
    add_event(author, 'issue', 'issues', '#%s %s: %s' % (iid, ' + '.join(said), issue['topic']['title']), event_path=os.path.join(data, 'events.jsonl') if data else None, parts=issue['components']['selection'][:40], issue=iid)
    return issue


def part_map(force=False):
    """{CAD file (repo path): [part ids it defines]}: an id counts for a file when it appears there in quotes. Rebuilt when parts.json or a CAD file is newer"""
    cads = sorted(os.path.join(V10, 'model', f) for f in os.listdir(os.path.join(V10, 'model')) if re.match(r'cad8.*\.py$', f)) if os.path.isdir(os.path.join(V10, 'model')) else []
    if not os.path.exists(PARTS_JSON) or not cads: return {}
    newest = max([os.path.getmtime(PARTS_JSON)] + [os.path.getmtime(c) for c in cads])
    if not force and os.path.exists(PARTMAP) and os.path.getmtime(PARTMAP) >= newest:
        with open(PARTMAP) as f: return json.load(f)
    with open(PARTS_JSON) as f: ids = sorted({p['id'].split('@')[0] for p in json.load(f)['parts']}, key=len, reverse=True)
    try: import hook as H                                                     # (its reading of a part's call: add('%s_%d' % (nm, k), ...) with nm from a loop)
    except Exception: H = None
    out = {}
    for c in cads:
        src = open(c).read(); quoted = set(re.findall(r'''['"]([A-Za-z0-9_]+)['"]''', src))
        pre = tuple(q for q in set(re.findall(r'''f?['"]([A-Za-z][A-Za-z0-9_]{1,})(?:%[0-9.]*[dsf]|\{|['"]\s*\+)''', src)) if len(q) >= 3)          # ids built from a pattern ('rail_r%s', f'xa_{i}', 'deck_' + half[0])
        made = set()
        if H:
            for call in H.calls(src):
                try: made.update(H.ids_of(call, src, ids))
                except Exception: pass
        found = sorted(i for i in ids if i in quoted or i in made or (pre and i.startswith(pre)))
        if found: out[os.path.relpath(c, REPO)] = found
    os.makedirs(DATA, exist_ok=True); _write_json(PARTMAP, out)
    return out


# ---------------------------------------------------------------- steering: pictures' parts, pauses, messages, the plan, job titles
def _parts(L, n=80):
    if L is None: return []
    if isinstance(L, str): L = [x for x in re.split(r'[,\s]+', L) if x]
    if not isinstance(L, list): raise ValueError('parts: a list of part ids')
    out = []
    for x in L:
        x = str(x).strip()
        if not PART_RE.match(x): raise ValueError('not a part id: %s' % x[:80])
        if x not in out: out.append(x)
    return out[:n]


def _line(s, n): return ' '.join(str(s or '').split())[:n]


def pic_note(path, parts=(), kind='render', what='', agent=''):
    """a picture's sidecar <picture>.json: the parts it shows, its kind and what it shows (the LIVE tab links it to those parts in 3D)"""
    if kind not in PIC_KINDS: raise ValueError('kind: one of %s' % ', '.join(PIC_KINDS))
    path = os.path.abspath(path)
    if not os.path.isfile(path) or not re.search(r'\.(png|jpe?g|webp|svg)$', path, re.I): raise ValueError('not a picture: %s' % path)
    rec = dict(parts=_parts(list(parts or [])), kind=kind, what=_line(what, 200), agent=_line(agent, 40), t=round(time.time(), 1))
    _write_json(path + '.json', rec)
    return rec


def pic_meta(path):
    """a picture's sidecar, checked (None: none or not readable)"""
    try:
        with open(path + '.json') as f: d = json.load(f)
        if not isinstance(d, dict) or d.get('kind') not in PIC_KINDS: return None
        return dict(parts=_parts(d.get('parts') or []), kind=d['kind'], what=_line(d.get('what'), 200), agent=_line(d.get('agent'), 40))
    except (OSError, ValueError, TypeError): return None


def console_sock():
    """the console's Unix socket (console.py listens, serve.py talks): data/console/console.sock, or, when that path is too long for a socket (103 bytes), one named
    after the data folder in this user's temp folder"""
    p = os.path.join(DATA, 'console', 'console.sock')
    if len(p.encode()) < 100: return p
    return os.path.join(tempfile.gettempdir(), 'board-console-%s.sock' % hashlib.sha1(DATA.encode()).hexdigest()[:10])


def _read(path, default):
    try:
        with open(path) as f: return json.load(f)
    except (OSError, ValueError): return default


def _target(t):
    """a worker: {sid (8 characters of its agent or session id), actor, main (the coordinator itself), label}"""
    if not isinstance(t, dict): raise ValueError('target: {sid, actor, main, label}')
    sid, actor = str(t.get('sid') or '')[:8], _line(t.get('actor'), 40)
    if not SID_RE.match(sid) or not (sid or actor): raise ValueError('target: a sid or an actor')
    return dict(sid=sid, actor=actor, main=bool(t.get('main')), label=_line(t.get('label'), 80))


def read_control(data=None):
    d = _read(os.path.join(data, 'control.json') if data else CONTROL, {}); now = time.time()
    return dict(pauses=[p for p in (d.get('pauses') or []) if isinstance(p, dict) and float(p.get('until') or 0) > now]) if isinstance(d, dict) else dict(pauses=[])


def control(d, data=None):
    """PAUSE {action 'pause', target, parts, note, minutes (30)} or RESUME {action 'resume', id or target}: data/control.json (control.py reads it before each tool call).
    (10 Dec) A TASK's pause {action 'pause', task, targets: the agents serving it, label, parts, note, minutes}: one pause per agent, each naming the task;
    RESUME {action 'resume', task, targets} lifts every pause that holds the task: those naming it and those on the agents serving it (an agent with two
    tasks paused from one of them: RESUME on either card resumes it). A target with no sid is matched by its actor ('project': a project's own agent,
    which common.task_tools holds). data: a project's work folder (its own control.json and events)"""
    a = d.get('action'); cpath = os.path.join(data, 'control.json') if data else CONTROL
    with locked(data):
        C = read_control(data); P = C['pauses']
        if a == 'pause' and d.get('task'):
            tid = _line(d['task'], 96); T = [_target(x) for x in (d.get('targets') or [])][:12]; m = float(d.get('minutes') or 30)
            if not JOB_ID.match(tid): raise ValueError('task: a task id')
            if not T: raise ValueError('nothing to pause: no agent serves this task')
            if not 1 <= m <= 720: raise ValueError('minutes: 1 to 720')
            for t in T:
                p = dict(t, id='p%d%s' % (int(time.time() * 1000), os.urandom(2).hex()), t=round(time.time(), 1), until=round(time.time() + m * 60, 1), task=tid,
                         parts=_parts(d.get('parts')), note=_line(d.get('note'), 300) or 'Paused task: ' + _line(d.get('label'), 80))
                P = [q for q in P if not (q.get('sid') == p['sid'] and q.get('actor') == p['actor'])] + [p]
            said = 'paused the task "%s" for %d min (%s)' % (_line(d.get('label'), 80) or tid, m, ', '.join(t['label'] or t['sid'] or t['actor'] for t in T))
        elif a == 'resume' and d.get('task'):
            TG = [x for x in (d.get('targets') or []) if isinstance(x, dict)][:12]
            S = {str(x.get('sid') or '')[:8] for x in TG if x.get('sid')}; AC = {_line(x.get('actor'), 40) for x in TG if not x.get('sid') and x.get('actor')}
            gone = [q for q in P if q.get('task') == d['task'] or (q.get('sid') and q['sid'] in S) or (not q.get('sid') and q.get('actor') in AC)]
            if not gone: raise ValueError('no such pause')
            P = [q for q in P if q not in gone]; p = gone[0]; said = 'resumed the task "%s"' % (_line(d.get('label'), 80) or d['task'])
        elif a == 'pause':
            t = _target(d.get('target')); m = float(d.get('minutes') or 30)
            if not 1 <= m <= 720: raise ValueError('minutes: 1 to 720')
            p = dict(t, id='p%d' % int(time.time() * 1000), t=round(time.time(), 1), until=round(time.time() + m * 60, 1), parts=_parts(d.get('parts')), note=_line(d.get('note'), 300))
            P = [q for q in P if not (q.get('sid') == p['sid'] and q.get('actor') == p['actor'])] + [p]
            said = 'paused %s for %d min%s%s' % (p['label'] or p['sid'] or p['actor'], m, ' on ' + ', '.join(p['parts'][:6]) if p['parts'] else '', ': ' + p['note'] if p['note'] else '')
        elif a == 'resume':
            i = d.get('id'); t = _target(d.get('target')) if not i else None
            gone = [q for q in P if (q.get('id') == i if i else (q.get('sid') == t['sid'] and q.get('actor') == t['actor']))]
            if not gone: raise ValueError('no such pause')
            P = [q for q in P if q not in gone]; p = gone[0]; said = 'resumed %s' % (p.get('label') or p.get('sid') or p.get('actor'))
        else: raise ValueError("action: 'pause' or 'resume'")
        os.makedirs(data or DATA, exist_ok=True); _write_json(cpath, dict(t=round(time.time(), 1), pauses=P))
    add_event('owner', 'pause' if a == 'pause' else 'resume', 'steer', said, parts=p.get('parts'), event_path=os.path.join(data, 'events.jsonl') if data else None)
    return read_control(data)


def message(d):
    """MESSAGE or SKETCH {to, parts, text, sketch (a PNG data URL)} -> data/inbox.jsonl (+ data/sketches/<id>.png); hook.py hands it to that agent once"""
    to = _target(d.get('to')); text = str(d.get('text') or '').strip()[:4000]
    if not text and not d.get('sketch'): raise ValueError('a message needs a text or a sketch')
    mid = 'm%d' % int(time.time() * 1000); sk = None
    if d.get('sketch'):
        os.makedirs(SKETCHES, exist_ok=True); sk = os.path.join(SKETCHES, mid + '.png')
        if not _save_png(d['sketch'], sk): sk = None
    m = dict(id=mid, t=round(time.time(), 1), to=to, parts=_parts(d.get('parts')), text=text, sketch_path=sk)
    if d.get('tasks'): m['tasks'] = task_context(d['tasks'])          # (10 Dec) the tasks attached as chips: their hidden context goes with the message
    with locked():
        with open(INBOX, 'a') as f: f.write(json.dumps(m, separators=(',', ':')) + '\n')
    add_event('owner', 'message', 'steer', '%s to %s: %s' % ('sketch' if sk else 'message', to['label'] or to['sid'] or to['actor'], _line(text, 160) or '(a sketch)'), parts=m['parts'])
    return m


def read_inbox(n=200):
    """the last n messages, each with its delivery {t, sid, via} or None"""
    st = _read(INBOX_STATE, {}); done = st.get('delivered') if isinstance(st, dict) and isinstance(st.get('delivered'), dict) else {}
    out = []
    for m in read_events(n, INBOX):
        if isinstance(m, dict) and m.get('id'): out.append(dict(m, delivered=done.get(m['id'])))
    return out


def read_plan():
    d = _read(PLAN, None)
    return d if isinstance(d, dict) and isinstance(d.get('steps'), list) else dict(title='V9 FINAL', steps=[])


def write_plan(d):
    """the coordinator's step list: [steps] or {title, steps}; each step {title, state done|running|next|blocked, who, eta, note}"""
    if isinstance(d, list): d = dict(steps=d)
    if not isinstance(d, dict) or not isinstance(d.get('steps'), list): raise ValueError('a plan: [steps] or {title, steps: [...]}')
    steps = []
    for k, s in enumerate(d['steps'][:60]):
        if not isinstance(s, dict) or not _line(s.get('title'), 200): raise ValueError('step %d: needs a title' % (k + 1))
        st = s.get('state') or 'next'
        if st not in PLAN_STATES: raise ValueError('step %d: state one of %s' % (k + 1, ', '.join(PLAN_STATES)))
        steps.append(dict(title=_line(s['title'], 200), state=st, who=_line(s.get('who'), 60), eta=_line(s.get('eta'), 40), note=_line(s.get('note'), 300)))
    rec = dict(title=_line(d.get('title'), 60) or 'V9 FINAL', t=round(time.time(), 1), steps=steps)
    os.makedirs(DATA, exist_ok=True); _write_json(PLAN, rec)
    return rec


def read_titles():
    d = _read(JOBS, {})
    return {str(k): _line(v, 80) for k, v in d.items() if isinstance(v, str)} if isinstance(d, dict) else {}


def set_title(key, title):
    """a worker's job title, by its agent id (the first 8 characters are enough) or its worktree's tag; an empty title removes it"""
    key = str(key or '').strip()
    if not re.match(r'^[A-Za-z0-9_.-]{3,80}$', key): raise ValueError('an agent id prefix or a worktree tag')
    with locked():
        d = read_titles(); t = _line(title, 80)
        if t: d[key] = t
        else: d.pop(key, None)
        os.makedirs(DATA, exist_ok=True); _write_json(JOBS, d)
    return d


# ---------------------------------------------------------------- the Wi-Fi (6 Dec): a phone on the home Wi-Fi, paired once with a one-time link (serve.py, log.py pair)
DEVICES = os.path.join(DATA, 'devices.json'); PAIR_S = 1800; DEV_COOKIE = 'fb_device'; PORT = 8765
HOME_IP = LS.get('BOARD_LAN_ADDRESS'); HOME_NAME = LS.get('BOARD_LAN_NAME')          # (12 Dec: this computer's Wi-Fi address and .local name when they cannot be found: local settings, never the code)
CODE_RE = re.compile(r'^[A-Za-z0-9_-]{22}$'); _DEVC = {}; _NET = {}
SHORT_ABC = '23456789ABCDEFGHJKMNPQRSTUVWXYZ'; SHORT_RE = re.compile('^[%s]{6}$' % SHORT_ABC)          # (13 Dec) the code typed on a phone: 6 characters, no 0/O or 1/I/L


def _sha(s): return hashlib.sha256(str(s).encode()).hexdigest()


@contextlib.contextmanager
def _devlock():
    """one writer at a time for data/devices.json (serve.py's threads and log.py pair)"""
    import fcntl
    os.makedirs(DATA, exist_ok=True)
    with open(os.path.join(DATA, '.devices.lock'), 'w') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try: yield
        finally: fcntl.flock(f, fcntl.LOCK_UN)


def _devs():
    """{devices, codes (the ones still valid)} from data/devices.json, read again only when the file changed (every request from the Wi-Fi looks here)"""
    try: st = os.stat(DEVICES); key = (st.st_mtime_ns, st.st_size)
    except OSError: return dict(devices=[], codes=[])
    if _DEVC.get('key') != key:
        d = _read(DEVICES, {}); d = d if isinstance(d, dict) else {}
        ok = lambda x, *k: isinstance(x, dict) and all(isinstance(x.get(j), str) for j in k)
        _DEVC.update(key=key, val=(tuple(x for x in d.get('devices') or [] if ok(x, 'id', 'hash')), tuple(c for c in d.get('codes') or [] if ok(c, 'hash'))))
    D, C = _DEVC['val']; now = time.time()
    return dict(devices=[dict(x) for x in D], codes=[dict(c) for c in C if float(c.get('exp') or 0) > now])


def _devsave(d):
    os.makedirs(DATA, exist_ok=True); tmp = DEVICES + '.tmp'
    with open(tmp, 'w') as f: json.dump(dict(note='Devices paired to open the work dashboard over the Wi-Fi, and pending pairing codes: hashes only (SHA-256). serve.py and log.py pair write it.',
                                             devices=d['devices'], codes=d['codes']), f, indent=1)
    os.chmod(tmp, 0o600); os.replace(tmp, DEVICES)


def pair_code(short=False):
    """a new pairing code: 128 random bits, one use, valid 30 minutes; only its hash is kept (the newest 10 pending). -> (code, expiry time).
    (13 Dec, the installable app) short=True: the same pairing also as 6 characters to type, for an app on a phone's home screen (it keeps its own
    cookies, apart from the browser's) -> (code, expiry time, the 6 characters); using either spends both"""
    code = secrets.token_urlsafe(16); exp = round(time.time() + PAIR_S, 1); entry = dict(hash=_sha(code), exp=exp, t=round(time.time(), 1)); s = ''
    with _devlock():
        d = _devs()
        if short:
            taken = {c.get('short') for c in d['codes']}
            while not s or entry['short'] in taken:
                s = ''.join(secrets.choice(SHORT_ABC) for _ in range(6)); entry['short'] = _sha('short:' + s)
        d['codes'] = (d['codes'] + [entry])[-10:]; _devsave(d)
    return (code, exp, s) if short else (code, exp)


def pair_exp(code):
    """a pending code's expiry time, or None (not a valid code: unknown, used or expired)"""
    if not CODE_RE.match(str(code or '')): return None
    h = _sha(code); c = next((c for c in _devs()['codes'] if hmac.compare_digest(c['hash'], h)), None)
    return c['exp'] if c else None


def _redeem(match, name, ip):
    """the pending pairing that match(entry) finds -> (the new device, its key), and that pairing is spent (its link and its typed code); None: none"""
    with _devlock():
        d = _devs(); c = next((c for c in d['codes'] if match(c)), None)
        if not c: return None
        key = secrets.token_urlsafe(32); now = round(time.time(), 1)
        dev = dict(id=secrets.token_hex(4), hash=_sha(key), name=_line(name, 60) or 'device', ip=_line(ip, 60), t=now, seen=now)
        d['codes'] = [x for x in d['codes'] if x['hash'] != c['hash']]; d['devices'].append(dev); _devsave(d)
    return dev, key


def pair_redeem(code, name, ip):
    """a valid code -> (the new device, its key), and the code is spent; None: not a valid code. The key goes into the device's cookie only: here, its hash"""
    if not CODE_RE.match(str(code or '')): return None
    h = _sha(code)
    return _redeem(lambda c: hmac.compare_digest(c['hash'], h), name, ip)


def short_norm(s):
    """what a person typed, written as the code is: capitals, no spaces or dashes ('k7m 4qx' -> 'K7M4QX')"""
    return re.sub(r'[\s-]+', '', str(s or ''))[:32].upper()


def pair_redeem_short(short, name, ip):
    """(13 Dec) the 6 characters typed on a phone, or in its installed app, pair it as the link does: one use (the link is spent with them),
    the same expiry -> (the new device, its key) or None"""
    s = short_norm(short)
    if not SHORT_RE.match(s): return None
    h = _sha('short:' + s).encode()
    return _redeem(lambda c: hmac.compare_digest(str(c.get('short') or '').encode(), h), name, ip)


def device_of(key):
    """the paired device this cookie value belongs to, or None"""
    key = str(key or '')
    if not 20 <= len(key) <= 200: return None
    h = _sha(key)
    return next((x for x in _devs()['devices'] if hmac.compare_digest(x['hash'], h)), None)


def device_alive(did): return any(x['id'] == did for x in _devs()['devices'])


def devices():
    """the paired devices {id, name, ip, t (paired), seen (last request, to 10 minutes)}, without their hashes"""
    return [{k: v for k, v in x.items() if k != 'hash'} for x in _devs()['devices']]


def device_seen(did, t, ip):
    with _devlock():
        d = _devs()
        for x in d['devices']:
            if x['id'] == did: x['seen'] = round(t, 1); x['ip'] = _line(ip, 60); _devsave(d); return


def revoke(did):
    """unpair a device: its cookie opens nothing any more (serve.py also ends its open streams within ~2 s)"""
    with _devlock():
        d = _devs(); gone = [x for x in d['devices'] if x['id'] == did]
        if not gone: raise ValueError('no such device')
        d['devices'] = [x for x in d['devices'] if x['id'] != did]; _devsave(d)
    return {k: v for k, v in gone[0].items() if k != 'hash'}


def _run(*cmd):
    try: return subprocess.run(list(cmd), capture_output=True, text=True, timeout=5).stdout.strip()
    except (OSError, subprocess.SubprocessError): return ''


def _private_ip(ip):
    """a home-network IPv4 address (10/8, 172.16/12, 192.168/16)"""
    if not re.match(r'^\d{1,3}(\.\d{1,3}){3}$', ip or ''): return False
    a, b = (int(x) for x in ip.split('.')[:2])
    return a == 10 or (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168)


def wifi_ip():
    """this computer's Wi-Fi IPv4 address now, or '' while it has none. On a Mac: the Wi-Fi port's device from networksetup, its address from ipconfig;
    elsewhere (12 Dec): the address the system would use to reach the home network (a UDP socket that sends nothing), when it is a home-network address"""
    if sys.platform == 'darwin':
        if 'dev' not in _NET:
            m = re.search(r'Hardware Port:\s*(?:Wi-Fi|AirPort)\s*\nDevice:\s*(\S+)', _run('/usr/sbin/networksetup', '-listallhardwareports'))
            _NET['dev'] = m.group(1) if m else 'en0'
        ip = _run('/usr/sbin/ipconfig', 'getifaddr', _NET['dev'])
        return ip if re.match(r'^\d{1,3}(\.\d{1,3}){3}$', ip) else ''
    for probe in ('10.254.254.254', '192.168.0.1'):          # (connect on UDP only picks the route: no packet leaves)
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect((probe, 9)); ip = s.getsockname()[0]
            if _private_ip(ip): return ip
        except OSError: continue
    return ''


def local_name():
    """this computer's name on the local network + .local: on a Mac its Bonjour name (scutil --get LocalHostName), elsewhere its host name;
    BOARD_LAN_NAME when neither is found"""
    if 'name' not in _NET:
        n = _run('/usr/sbin/scutil', '--get', 'LocalHostName') if sys.platform == 'darwin' else socket.gethostname().split('.')[0]
        _NET['name'] = n + '.local' if re.match(r'^[A-Za-z0-9-]{1,63}$', n or '') else (HOME_NAME or 'localhost')
    return _NET['name']


def pair_links(code, port=PORT, ip=None):
    """the pairing link with the Wi-Fi address and with the Bonjour name (one code: whichever opens first pairs)"""
    return ['http://%s:%d/pair?code=%s' % (ip or wifi_ip() or HOME_IP or local_name(), port, code), 'http://%s:%d/pair?code=%s' % (local_name(), port, code)]


# ---------------- (6 Dec) the JOB REGISTRY: data/jobs/<id>.json, written by whoever starts a job, with its tags, AT CREATION (the dashboard only reads it) ----------------
# {id, title, kind: agent | script | stress | check, tags: {parts[], assemblies[], workspace, half, base, worktree, ...}, parent, owner_pid,
#  state: queued | running | waiting | done | failed | stopped, progress: {n, N}, step, created, updated, ended, result} (+ agent, tool_use_id, cases for a stress run)
JOBS_DIR = os.environ.get('BOARD_JOB_DIRECTORY') or os.path.join(DATA, 'jobs'); JOB_STATES = ('queued', 'running', 'waiting', 'done', 'failed', 'stopped'); JOB_KINDS = ('agent', 'script', 'stress', 'check')
JOB_ID = re.compile(r'^[A-Za-z0-9_.-]{1,96}$'); WS_OF = dict(cad='design', design='design', stress='analysis', fea='analysis', analysis='analysis', loads='analysis', sourcing='bom', order='bom', bom='bom', shop='bom', assembly='assembly')


def job_tags(s):
    """'parts=a,b ws=design half=rear base=v10d worktree=agent-x kind=cad assemblies=x,y' -> a dict (parts and assemblies are lists; ws is workspace)"""
    t = {}
    for tok in str(s or '').replace(';', ' ').split():
        k, _, v = tok.partition('='); k = {'ws': 'workspace', 'part': 'parts'}.get(k.strip().lower(), k.strip().lower()); v = v.strip().strip('"\'')
        if not k or not v or not re.match(r'^[a-z_]{1,20}$', k): continue
        if k in ('parts', 'assemblies', 'half'): t[k] = [x for x in re.split(r'[,\s]+', v) if re.match(r'^[A-Za-z0-9_@:.-]{1,80}$', x)][:200]
        else: t[k] = v[:80]
    if 'workspace' not in t and t.get('kind') in WS_OF: t['workspace'] = WS_OF[t['kind']]
    return t


def _jlock(directory=None):
    import fcntl
    base = directory or JOBS_DIR; os.makedirs(base, exist_ok=True); f = open(os.path.join(base, '.lock'), 'w'); fcntl.flock(f, fcntl.LOCK_EX); return f


def job_path(i, directory=None):
    if not JOB_ID.match(str(i or '')): raise ValueError('a job id: letters, digits, . _ -')
    return os.path.join(directory or JOBS_DIR, str(i) + '.json')


def job_load(i, directory=None):
    return _read(job_path(i, directory), None)


def job_save(j, directory=None):
    j['updated'] = round(time.time(), 1); _write_json(job_path(j['id'], directory), j); return j


def job_create(title, kind='script', tags=None, parent='', owner_pid=None, state='running', progress=None, step='', id=None, directory=None, **extra):
    """registers a job (an id that exists is taken over: its tags are merged, it is running again); returns it"""
    if kind not in JOB_KINDS: raise ValueError('kind: one of %s' % ', '.join(JOB_KINDS))
    if state not in JOB_STATES: raise ValueError('state: one of %s' % ', '.join(JOB_STATES))
    i = id or '%s_%s_%s' % (kind, time.strftime('%Y%m%d_%H%M%S'), os.urandom(2).hex()); lk = _jlock(directory)
    try:
        old = job_load(i,directory) or {}; tg = dict(old.get('tags') or {}); new = tags if isinstance(tags, dict) else job_tags(tags)
        for k, v in new.items(): tg[k] = sorted(set(tg.get(k) or []) | set(v)) if isinstance(v, list) else v
        if 'workspace' not in tg: tg['workspace'] = {'stress': 'analysis', 'check': 'design'}.get(kind, '')
        if WT and 'worktree' not in tg: tg['worktree'] = WT          # (9 Dec) a job started in an agent's worktree belongs to that agent while it waits on it
        extra.setdefault('cwd', old.get('cwd') or os.getcwd())
        nt = NEXT_TITLE.get()                                              # (10 Dec) a CAD tool's short title (next_task_title, task_tools): this job's task title, once
        if kind != 'agent' and nt and nt[0]:
            if time.time() - nt[1] < 600: extra.setdefault('task_title', nt[0])
            nt[:] = ['', 0]
        j = dict(old, id=i, title=_line(title, 120) or old.get('title') or i, kind=kind, tags=tg, parent=str(parent or old.get('parent') or '')[:96], owner_pid=int(owner_pid) if owner_pid else old.get('owner_pid'),
                 state=state, progress=progress or old.get('progress') or {}, step=_line(step, 160) or old.get('step', ''), created=old.get('created') or round(time.time(), 1), ended=None, result='', **extra)
        return job_save(j,directory)
    finally: lk.close()


def job_update(i, state=None, n=None, N=None, step=None, tags=None, result=None, directory=None, **extra):
    """a job's progress: its state, n of N, its newest step, more tags (parts are added), its result"""
    lk = _jlock(directory)
    try:
        j = job_load(i,directory)
        if not j: raise FileNotFoundError('no job %s' % i)
        if state:
            if state not in JOB_STATES: raise ValueError('state: one of %s' % ', '.join(JOB_STATES))
            j['state'] = state
        pr = dict(j.get('progress') or {})
        if n is not None: pr['n'] = int(n)
        if N is not None: pr['N'] = int(N)
        j['progress'] = pr
        if step: j['step'] = _line(step, 160)
        if result is not None: j['result'] = _line(result, 300)
        if tags:
            tg = j.setdefault('tags', {}); new = tags if isinstance(tags, dict) else job_tags(tags)
            for k, v in new.items(): tg[k] = sorted(set(tg.get(k) or []) | set(v)) if isinstance(v, list) else v
        j.update({k: v for k, v in extra.items() if v is not None})
        if j['state'] in ('done', 'failed', 'stopped') and not j.get('ended'): j['ended'] = round(time.time(), 1)
        return job_save(j,directory)
    finally: lk.close()


def job_end(i, state='done', result='', directory=None):
    if state not in ('done', 'failed', 'stopped'): raise ValueError('an end state: done, failed or stopped')
    return job_update(i, state=state, result=result,directory=directory)


def job_owner_gone(i, pid, directory=None):
    """Close the abandoned job only if another owner has not resumed it."""
    lk = _jlock(directory)
    try:
        j = job_load(i, directory)
        if j and j.get('owner_pid') == pid and j.get('state') in ('running', 'waiting'):
            j.update(state='stopped', result='owner gone', ended=round(time.time(), 1))
            return job_save(j, directory)
    finally:
        lk.close()


def process_cwd(pid):
    """a live process's working directory ('' when it is gone or cannot be read)"""
    try:
        out = subprocess.run(['lsof', '-a', '-p', str(int(pid)), '-d', 'cwd', '-Fn'], capture_output=True, text=True, timeout=5).stdout
    except (OSError, ValueError, subprocess.SubprocessError):
        return ''
    return next((l[1:] for l in out.splitlines() if l.startswith('n')), '')


def alive(pid):
    try:
        os.kill(int(pid), 0)
        return True
    except PermissionError:
        return True
    except (OSError, ValueError, TypeError):
        return False


def job_children(agent_job, worktree='', jobs=None, directory=None):
    """(9 Dec) the running or waiting jobs an agent's job owns: its registry children (parent: its job id or its agent id) and the jobs
    started in its worktree (tags.worktree, the job's cwd, else its owner process's cwd inside that folder). worktree: the agent's
    worktree folder (default .claude/worktrees/agent-<its agent id>)"""
    aid = str(agent_job.get('agent') or '')
    keys = {agent_job.get('id'), aid} - {'', None}
    folder = os.path.realpath(worktree or (os.path.join(REPO, '.claude', 'worktrees', 'agent-' + aid) if aid else ''))
    name = os.path.basename(folder) if folder else ''
    def inside(path):
        return bool(folder and path) and (os.path.realpath(path) + os.sep).startswith(folder + os.sep)
    out = []
    for j in (jobs if jobs is not None else job_list(since=time.time() - 172800, directory=directory)):
        if j.get('id') == agent_job.get('id') or j.get('state') not in ('queued', 'running', 'waiting'):
            continue
        if j.get('owner_pid') and not alive(j['owner_pid']):
            continue
        mine = str(j.get('parent') or '') in keys or (name and (j.get('tags') or {}).get('worktree') == name) or inside(j.get('cwd') or '')
        if not mine and folder and os.path.isdir(folder) and not j.get('cwd') and j.get('owner_pid') and j.get('kind') != 'agent':
            mine = inside(process_cwd(j['owner_pid']))
        if mine:
            out.append(j)
    return out


def job_list(since=None, recent=False, directory=None):
    """the registry, newest first; since: only jobs updated (or still running) after that time; recent: only files written since then (fast: the hook)"""
    out = []
    for f in glob.glob(os.path.join(directory or JOBS_DIR, '*.json')):
        if recent and since is not None:
            try:
                if os.path.getmtime(f) < since: continue
            except OSError: continue
        j = _read(f, None)
        if isinstance(j, dict) and j.get('id') and (since is None or j.get('state') in ('queued', 'running', 'waiting') or (j.get('updated') or 0) >= since): out.append(j)
    return sorted(out, key=lambda j: -(j.get('updated') or 0))


def changed_parts():
    """the part ids of the CAD files changed against git HEAD (a check round's tags)"""
    try:
        fs = subprocess.run(['git', '-C', REPO, 'status', '--porcelain', '--', 'v10/model'], capture_output=True, text=True, timeout=20).stdout.splitlines()
        M = part_map(); ids = set()
        for l in fs: ids.update(M.get(l[3:].strip(), []))
        return sorted(ids)
    except (OSError, subprocess.SubprocessError, ValueError): return []


# ---------------------------------------------------------------- (10 Dec) TASKS: what is being done to ONE thing, as the owner sees it
# A task is the dashboard's unit of work: one circle on its parts in its ONE tab, one row in Activity's RUNNING, one card (what, which parts, now,
# progress, since when, its newest picture, PAUSE and MESSAGE). Agents stay invisible: one agent may serve several tasks, several agents one task.
# Declared tasks (log.py task, data/tasks/<id>.json, bound to the agents that write them by hook.py) come first; a job that no declared task covers
# gives one fallback task from its own tags and title (task_view). THE TASK STANDARD lives here, so every tool that writes a task refuses one that
# breaks it and says exactly what to add (AGENTS.md 'Tasks on the dashboard'): a title of at most 6 plain words, the ONE tab, the parts when the
# work is on components, a 'now' line of at most 80 characters, the progress when known, pictures with log.py pic --task.
TASKS_DIR = os.environ.get('BOARD_TASK_DIRECTORY') or os.path.join(DATA, 'tasks')
TASK_TABS = ('design', 'analysis', 'bom', 'assembly', 'manufacturing'); TASK_BUILDER = 'builder'          # (builder: work on the platform itself, never on a project's tab)
TASK_STATES = ('queued', 'working', 'testing', 'blocked', 'done', 'failed'); TASK_END = ('done', 'failed'); TASK_RECENT = 12 * 3600
# (20 Dec) an open task counts as running only while it shows life: a job of it running, a step of an agent serving it (not the main session's: it
# serves every task it declared), or its own update in the last TASK_IDLE. Past that it is IDLE (the page: grey, never counted as running). blocked
# means it waits on the owner: NEEDS YOU, never RUNNING
TASK_IDLE = 2 * 3600
TASK_PART = re.compile(r'^[A-Za-z0-9_@:.-]{1,80}$')
JARGON = {'agent', 'agents', 'subagent', 'subagents', 'workflow', 'workflows', 'lane', 'lanes', 'job', 'jobs', 'tag', 'tags', 'returned', 'hook', 'hooks', 'toolu',
          'sid', 'pid', 'todo', 'wip', 'tbd', 'harness', 'worktree', 'worktrees'}
TAIL_WORDS = {'a', 'an', 'the', 'for', 'to', 'of', 'and', 'or', 'with', 'on', 'in', 'at', 'by', 'from', 'into', 'its', 'their', 'his', 'her', 'our', 'that', 'so', 'as', 'but'}
import contextvars  # noqa: E402
NEXT_TITLE = contextvars.ContextVar('next_task_title', default=None)          # (per tool call: two project agents in one process never swap titles)


def next_task_title(text):
    """(10 Dec) the builder's CAD tools (task_tools: edit, design_step): the agent's short title for the job this tool call registers next (its task's title)"""
    NEXT_TITLE.set([plain_title(text), time.time()])


def _project_pause(folder):
    """the owner's PAUSE on a project's own agent (a pause in its work folder's control.json with no sid: actor 'project'): what the agent reads, or ''"""
    now = time.time()
    for p in read_control(folder)['pauses']:
        if not p.get('sid') and p.get('actor') == 'project' and float(p.get('until') or 0) > now:
            parts = [str(x) for x in (p.get('parts') or [])][:12]; note = _line(p.get('note'), 300)
            return LS.owner(True) + ' paused this work' + (' on ' + ', '.join(parts) if parts else '') + (': ' + note.rstrip('.') if note else '') + \
                   ' (until %s). Do not call more tools: stop and say in your reply that you are paused.' % time.strftime('%H:%M', time.localtime(float(p['until'])))
    return ''


def task_tools(tools, directory):
    """(10 Dec) the builder's own project agent (project_chat.py, one line): each CAD tool call on components is a task the owner sees, titled by the agent's
    short message (edit and design_step: {"json": {"message": ...}}), and the owner's PAUSE on those tasks holds the agent: while it lasts every tool call
    returns 'paused' (as control.py denies a Claude Code agent's). directory: the project's jobs folder (its work folder holds control.json)"""
    folder = os.path.dirname(os.path.abspath(str(directory)))
    for t in tools:
        def wrap(orig, name):
            async def handler(args):
                held = _project_pause(folder)
                if held: return {'isError': True, 'content': [{'type': 'text', 'text': held}]}
                tok = None
                if name in ('edit', 'design_step'):
                    try: msg = json.loads((args or {}).get('json') or '{}').get('message')
                    except (ValueError, TypeError, AttributeError): msg = None
                    tok = NEXT_TITLE.set([plain_title(msg) if msg else '', time.time()])
                try: return await orig(args)
                finally:
                    if tok is not None: NEXT_TITLE.reset(tok)
            return handler
        t.handler = wrap(t.handler, t.name)
    return tools


def _jargon(w):
    """a word the owner should never read in a task title: an id, a file, a path, an internal label"""
    x = str(w).strip('.,;:!?()[]{}"\'`').lower()
    if not x: return False
    return (x in JARGON or '_' in x or bool(re.match(r'^(?:wf|toolu)[-_]', x)) or (bool(re.match(r'^[0-9a-f]{7,}$', x)) and bool(re.search(r'\d', x)))
            or bool(re.search(r'\.(?:py|js|mjs|json|jsonl|html|css|sh|md|txt|log|npz|step|dxf)$', x)) or x.startswith(('/', '~', './')) or x.count('/') > 1)


def plain_title(text, n=6):
    """a fallback title in plain words: a job's or a note's text without its prefix label, its asides, ids and files, at most n words"""
    s = _line(text, 400)
    s = re.sub(r'^(?:workflow|agent|job|task)\s*:\s*', '', s, flags=re.I); s = re.sub(r'\([^)]*\)|\[[^\]]*\]', ' ', s)
    m = re.match(r'^([A-Za-z][\w-]*)\s*:\s*(.+)$', s)
    if m: s = m.group(2) if len(m.group(2).split()) >= 2 else m.group(1) + ' ' + m.group(2)          # ('design: box follows the electronics', 'build: layout')
    s = re.split(r'\s*[:;—–]\s+|\.\s|,\s', s)[0]
    words = [w.strip(',.;') for w in s.split() if w.strip(',.;') and not _jargon(w)]
    words = words[:n]
    while len(words) > 2 and words[-1].lower() in TAIL_WORDS: words.pop()          # (cut at n words: never end on 'for', 'the', 'with'...)
    t = ' '.join(words)
    return t[:1].upper() + t[1:]


def task_standard(title=None, ws=None, now=None, parts=None, progress=None, state=None, need=('title', 'ws', 'now')):
    """THE TASK STANDARD: the fields given, cleaned; a field in need must be there. Refuses (ValueError) with exactly what to add or change"""
    out = {}
    if title is not None or 'title' in need:
        t = ' '.join(str(title or '').split())
        if not t: raise ValueError('a task needs a title: what is being done, in at most 6 plain words (e.g. "Stress test the front half")')
        if len(t.split()) > 6: raise ValueError('the title has %d words: say what is being done in at most 6 plain words (the details go in --now)' % len(t.split()))
        bad = [w for w in t.split() if _jargon(w)] + re.findall(r'\b\d+ of \d+\b', t)
        if bad: raise ValueError('the title is for the owner: plain words, no ids, files or internal labels (%s); part ids go in --parts, progress in --progress' % ', '.join(bad))
        out['title'] = t[:1].upper() + t[1:]
    if ws is not None or 'ws' in need:
        w = str(ws or '').strip().lower(); w = WS_OF.get(w, w)
        if w not in TASK_TABS + (TASK_BUILDER,):
            raise ValueError('add --ws <tab>: the ONE tab this task belongs to: %s (or builder: work on the dashboard itself, never on a tab)' % ', '.join(TASK_TABS))
        out['ws'] = w
    if now is not None or 'now' in need:
        s = ' '.join(str(now or '').split())
        if not s: raise ValueError('add --now "<what is being done right now>": one line of at most 80 characters')
        if len(s) > 80: raise ValueError('--now has %d characters: say it in at most 80' % len(s))
        out['now'] = s
    if parts is not None:
        P = [x for x in re.split(r'[,\s]+', parts) if x] if isinstance(parts, str) else [str(x).strip() for x in parts]
        bad = [x for x in P if not TASK_PART.match(x)]
        if bad: raise ValueError('not part ids: %s (--parts a,b: the ids of the parts this task changes or tests)' % ', '.join(bad[:6]))
        out['parts'] = list(dict.fromkeys(P))[:80]
    if progress is not None and progress != '':
        try: pr = float(progress)
        except (TypeError, ValueError): raise ValueError('--progress: a number from 0 to 1 (0.4 is 40 %)')
        if not 0 <= pr <= 1: raise ValueError('--progress: a number from 0 to 1 (0.4 is 40 %)')
        out['progress'] = round(pr, 3)
    if state is not None and state != '':
        if state not in TASK_STATES: raise ValueError('--state: one of %s' % ', '.join(TASK_STATES))
        out['state'] = state
    return out


def _tlock(directory=None):
    import fcntl
    base = directory or TASKS_DIR; os.makedirs(base, exist_ok=True); f = open(os.path.join(base, '.lock'), 'w'); fcntl.flock(f, fcntl.LOCK_EX); return f


def task_path(i, directory=None):
    if not JOB_ID.match(str(i or '')): raise ValueError('a task id: letters, digits, . _ -')
    return os.path.join(directory or TASKS_DIR, str(i) + '.json')


def task_load(i, directory=None): return _read(task_path(i, directory), None)


def task_save(t, directory=None):
    t['updated'] = round(time.time(), 1); _write_json(task_path(t['id'], directory), t); return t


def task_start(title, ws, now, parts=(), progress=None, state='working', actor='', id=None, directory=None, **extra):
    """opens a declared task (THE TASK STANDARD checked: title, ws and now required); a given id that exists is opened again with these fields (log.py
    focus); a new task's id is never one that exists (made under the lock, 32 random bits: two tasks started in the same second stay two); returns it"""
    f = task_standard(title, ws, now, list(parts or []), progress, state or 'working')
    lk = _tlock(directory); i = id
    try:
        while not i or (not id and os.path.exists(task_path(i, directory))): i = 't_%s_%s' % (time.strftime('%Y%m%d_%H%M%S'), os.urandom(4).hex())
        old = task_load(i, directory) or {}; again = bool(old) and old.get('state') not in TASK_END
        t = dict(old, id=i, title=f['title'], ws=f['ws'], now=f['now'], parts=f['parts'], progress=f.get('progress'), state=f.get('state', 'working'),
                 actor=_line(actor, 40) or old.get('actor', ''), created=old.get('created') if again else round(time.time(), 1), ended=None, result='',
                 by=old.get('by') or [], jobs=old.get('jobs') or [], pics=(old.get('pics') or []) if again else [], **extra)
        if WT: t.setdefault('worktree', WT)
        return task_save(t, directory)
    finally: lk.close()


def task_update(i, title=None, ws=None, now=None, parts=None, progress=None, state=None, directory=None, **extra):
    """a declared task's new fields (each checked by the standard); parts given replace its parts; done or failed ends it"""
    f = task_standard(title, ws, now, parts, progress, state, need=())
    lk = _tlock(directory)
    try:
        t = task_load(i, directory)
        if not t: raise FileNotFoundError('no task %s (log.py task start ... prints its id)' % i)
        t.update(f); t.update({k: v for k, v in extra.items() if v is not None})
        if t.get('state') in TASK_END and not t.get('ended'): t['ended'] = round(time.time(), 1)
        return task_save(t, directory)
    finally: lk.close()


def task_end(i, state='done', now=None, directory=None):
    if state not in TASK_END: raise ValueError('--state: done or failed')
    return task_update(i, state=state, now=now or None, directory=directory, result=_line(now, 300) if now else None)


def task_bind(i, target, job=None, directory=None):
    """(hook.py) the agent that wrote this task serves it: {sid, actor, main, label} (and its job): PAUSE pauses it, a MESSAGE names it"""
    tg = _target(target); lk = _tlock(directory)
    try:
        t = task_load(i, directory)
        if not t: return None
        B = [b for b in t.get('by') or [] if not (b.get('sid') == tg['sid'] and b.get('actor') == tg['actor'])]
        t['by'] = (B + [tg])[-6:]
        if job and job not in (t.get('jobs') or []): t['jobs'] = ((t.get('jobs') or []) + [job])[-6:]
        return task_save(t, directory)
    finally: lk.close()


def task_pic(i, path, directory=None):
    """a picture of this task's work (log.py pic --task): its card shows the newest"""
    p = os.path.abspath(path); lk = _tlock(directory)
    try:
        t = task_load(i, directory)
        if not t: raise FileNotFoundError('no task %s' % i)
        t['pics'] = ([x for x in t.get('pics') or [] if x.get('file') != p] + [dict(file=p, t=round(time.time(), 1))])[-6:]
        return task_save(t, directory)
    finally: lk.close()


def task_list(since=None, directory=None):
    """the declared tasks, newest first; since: only open ones and those changed after that time"""
    out = []
    for f in glob.glob(os.path.join(directory or TASKS_DIR, '*.json')):
        t = _read(f, None)
        if isinstance(t, dict) and t.get('id') and (since is None or t.get('state') not in TASK_END or (t.get('updated') or 0) >= since): out.append(t)
    return sorted(out, key=lambda t: -(t.get('updated') or 0))


def focus_task(actor, ids, what, progress=None, state=None, stage='', ws=None, directory=None):
    """(10 Dec) log.py focus maps onto a task: one per actor (focus_<actor>), its title the first 6 plain words of --what; no ids ends it"""
    i = 'focus_' + (re.sub(r'[^a-z0-9]+', '_', str(actor or 'claude').lower()).strip('_')[:40] or 'claude')
    if not ids:
        t = task_load(i, directory)
        return task_end(i, 'done', directory=directory) if t and t.get('state') not in TASK_END else None
    st = state if state in TASK_STATES else 'working'
    t = task_start(plain_title(what) or 'Work on these parts', ws or WS_OF.get(str(stage or '').lower(), 'design'), _line(what, 80), ids,
                   progress, 'working' if st == 'done' else st, actor=actor, id=i, directory=directory)
    return task_end(i, 'done', directory=directory) if st == 'done' else t


def workflow_agent_job(run_job, aid, label='', directory=None):
    """(10 Dec) a Workflow's agent as its own agent job, made once (hook.py at its first step, serve.py from the run's journal): its task comes from its
    own TAGS line (the start of its transcript) and its label, never from the run's line. The run's job only follows the run."""
    jid = 'wfa_' + re.sub(r'[^A-Za-z0-9]', '', str(aid))[:40]
    j = job_load(jid, directory)
    if j: return j
    d = run_job.get('workflow_dir') or ''; meta = _read(os.path.join(d, 'agent-%s.meta.json' % aid), {}) if d else {}; tags = {}
    try:
        with open(os.path.join(d, 'agent-%s.jsonl' % aid), 'rb') as f: head = f.read(262144).decode('utf-8', 'replace')
        m = re.search(r'TAGS:[ \t]*((?:[a-z_]+=[^\s\\"`\']+[ \t]*)+)', head)          # (the prompt, JSON-escaped: a new line is the two characters \n)
        if m: tags = job_tags(m.group(1))
    except OSError: pass
    wt = os.path.basename(str((meta or {}).get('worktreePath') or '').rstrip('/'))
    if wt: tags['worktree'] = wt
    return job_create(label or (meta or {}).get('description') or 'Workflow agent', kind='agent', tags=tags, parent=run_job.get('id') or '', owner_pid=run_job.get('owner_pid'),
                      state='running', step='started', id=jid, directory=directory, agent=str(aid), wf_run=run_job.get('workflow_run') or '', session=run_job.get('session') or '')


def task_context(L):
    """the hidden context of the tasks attached to a message (the page's chips): [{id, title, ws, parts, by, jobs}], checked"""
    out = []
    for x in (L or [])[:6]:
        if not isinstance(x, dict) or not JOB_ID.match(str(x.get('id') or '')): raise ValueError('tasks: [{id, title, ws, parts, by, jobs}]')
        ws = str(x.get('ws') or ''); by = []
        for b in (x.get('by') or [])[:6]:
            try: by.append(_target(b))
            except ValueError: pass
        out.append(dict(id=_line(x['id'], 100), title=_line(x.get('title'), 80), ws=ws if ws in TASK_TABS + (TASK_BUILDER,) else '',
                        parts=[p for p in (str(q) for q in (x.get('parts') or [])[:20]) if TASK_PART.match(p)], by=by,
                        jobs=[j for j in (str(q) for q in (x.get('jobs') or [])[:6]) if JOB_ID.match(j)]))
    return out


_NAMES = {}
def part_names():
    """{part id: its plain name} from this build's parts.json (the titles of edit tasks), read again when it changes"""
    try: m = os.path.getmtime(PARTS_JSON)
    except OSError: return {}
    if _NAMES.get('m') != m:
        try: _NAMES.update(m=m, n={p['id'].split('@')[0]: re.split(r'[(:]', p.get('name') or '')[0].strip(' ,') for p in _read(PARTS_JSON, {}).get('parts') or []})
        except (AttributeError, TypeError, KeyError): _NAMES.update(m=m, n={})
    return _NAMES.get('n') or {}


_CMDW = re.compile(r'^(?:[A-Za-z_]\w*=\S*\s+)*(?:cd|bash|sh|zsh|python[\d.]*|node|npm|npx|git|nice|env|timeout|source|export|uv|pip3?|make|curl|ssh|scp|rsync|cp|mv|rm|'
                   r'mkdir|ls|cat|head|tail|grep|rg|sed|awk|find|echo|printf|sleep|kill|pkill|osascript|open|aws|docker|jq|tar|unzip|wc|sort|xargs|test|chmod|ln|touch|'
                   r'lsof|ps|pgrep|for|while|if|set)(?:\s|$)|^[/~$]|^\.{1,2}/|\s(?:&&|\|\||\|)\s|\s-{1,2}[a-z][\w-]*(?:\s|=|$)')
CMD_WORDS = ((r'fea|stress|fem8|campaign|solv', 'Running the stress solver'), (r'check|verify|pytest|study/|\.mjs\b', 'Running the checks'),
             (r'cad8|build8|mesh|\.step\b|render', 'Building the model'), (r'quote|order|sourc|price|supplier', 'Checking the suppliers'),
             (r'git\s+(?:commit|merge|rebase|push|cherry-pick)', 'Saving the work'), (r'serve\.py|ui_serve|ui_check|/page/', 'Running the dashboard'))
INTERNAL_RESULT = re.compile(r'^(?:returned(?: its result)?|stopped by itself.*|owner gone|Agent session ended|Agent tool failed|all \d+ agents returned|no agent at work.*)$', re.I)


def plain_now(text):
    """(10 Dec) what happens now, in plain words, at most 80 characters: a shell command never shows as itself (the kind of work it does does)"""
    s = _line(re.sub(r'^(?:Bash|resumed)\s*:\s*', '', _line(text, 300)), 300)
    if s in ('', 'started', 'resumed') or INTERNAL_RESULT.match(s): return ''
    if _CMDW.search(s):
        x = s.lower()
        return next((w for rx, w in CMD_WORDS if re.search(rx, x)), 'Running a command')
    return _line(s, 80)


def _now_words(step): return plain_now(step)


def _job_now(j):
    """a job's 'now': what it does now as its owner said it (hook.py: the description of its latest tool call, else the kind of work), else its step"""
    return plain_now(j.get('now') or j.get('step'))


def _job_task_title(j):
    tg = j.get('tags') or {}
    if j.get('task_title'): return j['task_title']
    if j.get('kind') == 'stress':
        h = sorted((x for x in tg.get('half') or [] if x), key=lambda x: ('front', 'rear', 'plain').index(x) if x in ('front', 'rear', 'plain') else 9)
        return 'Stress test' + (' ' + ' and '.join(h) + (' halves' if len(h) > 1 else ' half') if h else '')
    return plain_title(j.get('title')) or {'check': 'Check round', 'stress': 'Stress test'}.get(j.get('kind'), 'Work in progress')


def stress_result(cases, simulated=False, why=''):
    """(13 Dec, NEXT 3.4) a finished stress test's outcome in plain words, from its cases' results (a streamed run judges each case as it ends; a run of Compute
    takes them from its summary once it has read its results): '8 cases: 6 pass, 2 fail'. A case without a result says so ('2 not read': it ended and its
    result was never read; '3 not run': the run ended before it), so results nobody read never read as '0 pass'; a run on the mock server is simulated and
    has no results. why: a failed or stopped run's own words, after the counts (never a count line again, a command or a path)"""
    C = [c for c in (cases or {}).values() if isinstance(c, dict)]
    if not C: return ''
    def kind(c):
        if c.get('result') in ('pass', 'fail'): return c['result']
        if c.get('result') == 'error' or c.get('state') == 'failed': return 'error'
        return 'unread' if c.get('state') == 'done' else 'unrun'
    K = [kind(c) for c in C]; n = {k: K.count(k) for k in ('pass', 'fail', 'error', 'unread', 'unrun')}; N = len(C); s = '' if N == 1 else 's'
    if simulated and not (n['pass'] or n['fail']): text = ('%d of %d cases' % (N - n['unrun'], N) if n['unrun'] else '%d case%s' % (N, s)) + ' simulated: no results'
    elif n['unread'] == N: text = '%d case%s ended: results not read' % (N, s)
    else: text = '%d case%s: ' % (N, s) + ', '.join('%d %s' % (n[k], w) for k, w in (('pass', 'pass'), ('fail', 'fail'), ('error', 'with an error'), ('unread', 'not read'), ('unrun', 'not run')) if n[k])
    why = _line(why, 80)
    if why and not (re.match(r'^\d+ cases?\b', why) or INTERNAL_RESULT.match(why) or _CMDW.search(why) or '/' in why): text += ' · ' + why
    return text


def _ws_of(tg):
    """(10 Dec) a job's tab from its own tags: ws=, else the tab its kind= names (cad: design, fea: analysis, order: bom...); '' when neither does.
    A tab is never guessed from words: a task with none shows only in Activity"""
    tg = tg or {}; w = str(tg.get('workspace') or '').strip().lower(); w = WS_OF.get(w, w)
    if w in TASK_TABS or w == TASK_BUILDER: return w
    k = WS_OF.get(str(tg.get('kind') or '').strip().lower(), '')
    return k if k in TASK_TABS else ''


def task_view(jobs, tasks, pauses=(), events=(), images=(), names=None, now=None):
    """the tasks the dashboard shows (its circles, Activity's RUNNING and DONE), each {id, title, ws, parts, now, progress, state, since, updated, ended,
    by: the agents serving it, jobs, pic: its newest picture (a feed entry), builder, src, paused?, idle? (its last sign of life, none for TASK_IDLE), half?,
    cases?, design?}:
    1 the declared tasks (open, or ended in the last 12 h);
    2 the fallback tasks, from the job registry, for the work no declared task covers. ONE REAL PIECE OF WORK IS ONE TASK: a job and the jobs under it (a
      stress run under its campaign's waiter) are one; the jobs an agent started are grouped by what they do (their task title: the wait for a campaign's
      geometry and its run are one), and the agent's own task is its CURRENT group (the newest still running; once the agent has ended, its last): that
      agent and that work are one task, titled by the work when it is a stress test. Its other groups are tasks of their own that end when their jobs end
      (the front campaign that finished this morning is DONE while the rear one runs; never merged into it). A task's id is its group's first job, so it
      stays when its agent moves on (the agent's own id while it has started nothing). A Workflow's run is never a task: each of its agents is one (its
      own TAGS line and label). A tab comes only from the job's own tags (ws=, else the tab its kind= names): never guessed; a task with none shows only in
      Activity. Builder work (kind=builder, ws=builder, or a part-less agent of a Workflow that builds the builder) is on no tab: builder true;
    3 one per session editing parts in the last 5 minutes with neither (the hook's edits): 'Edit <part>'.
    A task is paused when a pause names it or one of its agents (by its sid; a project's own agent by its actor, 'project')."""
    now = now or time.time(); live = lambda j: j.get('state') in ('queued', 'running', 'waiting'); J = {j['id']: j for j in jobs if isinstance(j, dict) and j.get('id')}
    names = names or {}; out = []
    recent = lambda j: live(j) or now - (j.get('ended') or j.get('updated') or 0) < TASK_RECENT
    made = lambda j: j.get('created') or j.get('updated') or 0
    T = [t for t in tasks if isinstance(t, dict) and t.get('id') and (t.get('state') not in TASK_END or now - (t.get('ended') or t.get('updated') or 0) < TASK_RECENT)]
    opened = [t for t in T if t.get('state') not in TASK_END]
    cov_sid = {str(b.get('sid') or '')[:8] for t in opened for b in t.get('by') or [] if b.get('sid')}; cov_job = {x for t in opened for x in t.get('jobs') or []}
    AG = sorted((j for j in J.values() if j.get('kind') == 'agent' and not j.get('workflow_run')), key=lambda a: (live(a), a.get('updated') or 0))
    by_aid, by_wt, by_kid, run_kinds = {}, {}, {}, {}
    for a in AG:                                                              # (the live and the newest win)
        tg = a.get('tags') or {}
        if a.get('agent'): by_aid[str(a['agent'])] = a
        for k in (tg.get('worktree') or '', ('agent-' + str(a['agent'])) if a.get('agent') else ''):
            if k: by_wt[k] = a
        for c in a.get('children') or []: by_kid[c] = a
        if a.get('wf_run'): run_kinds.setdefault(str(a.get('parent') or ''), set()).add(tg.get('kind'))
    def up(j):
        p = str(j.get('parent') or ''); return J.get(p) or by_aid.get(p)
    def root(j):                                                              # the top of a job's chain of jobs (never an agent)
        r, seen = j, set()
        while r['id'] not in seen:
            seen.add(r['id']); p = up(r)
            if not p or p.get('kind') == 'agent': break
            r = p
        return r
    def owner(r):                                                             # the agent that started it: its parent, else the agent waiting on it, else its worktree's
        p = up(r)
        if p and p.get('kind') == 'agent' and not p.get('workflow_run'): return p
        return by_kid.get(r['id']) or by_wt.get((r.get('tags') or {}).get('worktree') or '')
    def chat_turn(a):                                                         # (a project's chat turn, chat-<message>: its tool calls are its tasks; the turn itself is one when it has its tab)
        tg = a.get('tags') or {}; return not a.get('agent') and (bool(re.match(r'chat-\d+$', str(a.get('id') or ''))) or not (tg.get('parts') or tg.get('workspace') or tg.get('kind')))
    def target(a):
        if chat_turn(a): return dict(sid='', actor='project', main=False, label='Project agent')          # (its PAUSE: common.task_tools holds it)
        return dict(sid=str(a.get('agent') or '')[:8], actor=str(a.get('subagent_type') or ('workflow-subagent' if a.get('wf_run') else 'claude'))[:40], main=False, label=_job_task_title(a)[:80])
    def serving(a): return [target(a)] if a.get('agent') or chat_turn(a) else []
    def builder(j):
        tg = j.get('tags') or {}
        if tg.get('kind') == TASK_BUILDER or tg.get('workspace') == TASK_BUILDER: return True
        run = J.get(str(j.get('parent') or '')) or {}
        return bool(j.get('wf_run')) and not tg.get('parts') and (TASK_BUILDER in run_kinds.get(run.get('id') or '-', ()) or (run.get('tags') or {}).get('kind') == TASK_BUILDER)
    for t in T:                                                               # 1 the declared tasks
        out.append(dict(id=t['id'], title=t.get('title') or '', ws=t.get('ws') or '', parts=list(t.get('parts') or []), now=t.get('now') or '', progress=t.get('progress'),
                        state=t.get('state') or 'working', since=t.get('created') or 0, updated=t.get('updated') or 0, ended=t.get('ended'), result=t.get('result') or '',
                        by=list(t.get('by') or []), jobs=list(t.get('jobs') or []), pics=list(t.get('pics') or []), builder=t.get('ws') == TASK_BUILDER, src='declared'))
    D = {x['id']: x for x in out}
    def from_job(j, by, b=False):                                             # a fallback task from one job: its own tags and title
        tg = j.get('tags') or {}; b = b or builder(j); pr = j.get('progress') or {}
        x = dict(id='job.' + j['id'], title=_job_task_title(j), ws='' if b else _ws_of(tg), parts=[] if b else list(tg.get('parts') or [])[:200],
                 now=_job_now(j) if live(j) or not j.get('result') else plain_now(j['result']), progress=None, state={'queued': 'queued', 'running': 'working', 'waiting': 'working', 'done': 'done'}.get(j.get('state'), 'failed'),
                 since=made(j), updated=j.get('updated') or 0, ended=j.get('ended'), result='' if INTERNAL_RESULT.match(str(j.get('result') or '')) else j.get('result') or '', by=by,
                 jobs=[j['id']], pics=[], builder=b, src='job', kind=j.get('kind'))
        if pr.get('N'): x.update(progress=min(1, (pr.get('n') or 0) / pr['N']), n=pr.get('n') or 0, N=pr['N'])
        if j.get('kind') == 'stress' or tg.get('half'):
            x.update(half=sorted(set(tg.get('half') or [])), base=tg.get('base') or '', design=(re.search(r'\bdesign ([0-9a-f]{8,16})\b', j.get('title') or '') or [None, tg.get('design') or ''])[1])
            if j.get('cases'): x['cases'] = j['cases']
            if tg.get('target'): x['target'] = tg['target']          # (11 Dec) where it runs: This computer or the owner's server (compute.py)
        if j.get('revision') is not None: x['revision'] = j.get('revision')
        return x
    def absorb(x, j):                                                         # a job joins the task of the work it is part of (taken in the order they were made: the newest says)
        tg = j.get('tags') or {}; pr = j.get('progress') or {}
        if j['id'] not in x['jobs']: x['jobs'].append(j['id'])
        if pr.get('N'):
            x.update(progress=min(1, (pr.get('n') or 0) / pr['N']), n=pr.get('n') or 0, N=pr['N'])
            if x.get('src') != 'declared': x['now'] = (_job_now(j) if live(j) or not j.get('result') else plain_now(j['result'])) or x['now']          # (a declared task keeps its agent's words)
        if j.get('cases'): x['cases'] = j['cases']
        if j.get('kind') == 'stress' or tg.get('half'):
            if x.get('src') == 'job' and not x.get('half'): x['title'] = _job_task_title(j)          # (a stress test says what it tests: its halves)
            d = (re.search(r'\bdesign ([0-9a-f]{8,16})\b', j.get('title') or '') or [None, tg.get('design') or ''])[1]
            x.update(half=sorted(set(x.get('half') or []) | set(tg.get('half') or [])), base=tg.get('base') or x.get('base') or '', design=d or x.get('design') or '', kind='stress')
        if x.get('src') == 'declared' and live(j) and x['state'] in TASK_END: x['state'] = 'working'
        if not x['builder']:
            if not x['ws'] and x.get('src') == 'job': x['ws'] = _ws_of(tg)
            x['parts'] = list(dict.fromkeys(x['parts'] + list(tg.get('parts') or [])))[:200]
        x['updated'] = max(x.get('updated') or 0, j.get('updated') or 0)
        if j.get('revision') is not None and x.get('revision') is None: x['revision'] = j['revision']
    def settle(x, agent=None):                                                # a fallback task's state from its jobs: working while one runs; then its agent's end, else its newest job's
        L = [J[i] for i in x['jobs'] if i in J]; run = [q for q in L if live(q)]
        if run: x.update(state='queued' if all(q.get('state') == 'queued' for q in run) else 'working', ended=None); return
        last = agent if agent is not None else max(L, key=made); r = str(last.get('result') or '')
        x.update(state='done' if last.get('state') == 'done' else 'failed', ended=max([q.get('ended') or q.get('updated') or 0 for q in L] or [0]) or None)
        if r and not INTERNAL_RESULT.match(r): x['result'] = r
        if x.get('cases'):                                                    # (a stress test's result: its cases, in plain words)
            CJ = sorted((q for q in L if q.get('cases')), key=made, reverse=True)
            x['result'] = stress_result(x['cases'], simulated=any((q.get('target') or {}).get('kind') == 'mock' for q in CJ),
                                        why=next((str(q.get('result') or '') for q in CJ if q.get('state') in ('failed', 'stopped')), '')) or x.get('result') or ''
    kids = {}                                                                 # each job under the top of its chain (its root): the root first, then in the order they were made
    for j in sorted(J.values(), key=lambda j: (made(j), j['id'])):
        if j.get('kind') == 'agent' or j.get('workflow_run') or j.get('rejected'): continue          # (12 Dec: a call the tools sent back to its agent is no task)
        kids.setdefault(root(j)['id'], []).append(j)
    for rid in kids: kids[rid].sort(key=lambda q, rid=rid: (q['id'] != rid, made(q), q['id']))
    def group_task(R, by, b=False):
        x = from_job(J[R[0]], by, b)
        for rid in R:
            for q in kids[rid]:
                if q['id'] != R[0]: absorb(x, q)
        settle(x); return x
    groups, lone = {}, []                                                     # an agent's work grouped by what it does; the work no agent started
    for rid, L in kids.items():
        if not any(recent(q) for q in L): continue
        cov = next((D[t['id']] for t in opened if any(q['id'] in (t.get('jobs') or []) for q in L)), None)
        if cov:                                                               # (a declared task names it: its work)
            for q in L: absorb(cov, q)
            continue
        a = owner(J[rid])
        if a: groups.setdefault(a['id'], {}).setdefault((_job_task_title(J[rid]), _ws_of(J[rid].get('tags'))), []).append(rid)
        else: lone.append(rid)
    for a in sorted(AG, key=made):                                            # 2 the fallback tasks: each agent with its current work, then its other work
        G = groups.pop(a['id'], {}); sid = str(a.get('agent') or '')[:8]; by = serving(a)
        if a['id'] in cov_job or (sid and sid in cov_sid):                    # (its declared tasks show its work: a job of it joins the one on the same parts)
            mine = [D[t['id']] for t in opened if any(b.get('sid') == sid for b in t.get('by') or [])] if sid else []
            for R in G.values():
                for rid in R:
                    P = set((J[rid].get('tags') or {}).get('parts') or []); best = max(mine, key=lambda t: len(P & set(t['parts'])), default=None)
                    if best and P & set(best['parts']):
                        for q in kids[rid]: absorb(best, q)
                    else: out.append(group_task([rid], by))
            continue
        if chat_turn(a):                                                      # (a project's chat turn: each tool call is its own task, served by the project's agent)
            if _ws_of(a.get('tags')) and recent(a):                           # (12 Dec) and the turn itself, registered with its tab: its request's title, working while it runs, then done
                x = from_job(a, by); settle(x, a); out.append(x)
            for R in G.values():
                for rid in R: out.append(group_task([rid], by))
            continue
        if not recent(a) and not G: continue
        cur = max(((made(J[rid]), k) for k, R in G.items() for rid in R if any(live(q) for q in kids[rid])), default=None)
        if cur is None and not live(a): cur = max(((made(J[rid]), k) for k, R in G.items() for rid in R), default=None)
        b = builder(a); x = from_job(a, by, b)
        if cur:
            R = G.pop(cur[1]); x['id'] = 'job.' + R[0]
            for rid in R:
                for q in kids[rid]: absorb(x, q)
        settle(x, a); out.append(x)
        for R in G.values(): out.append(group_task(R, by, b))
    for rid in lone: out.append(group_task([rid], []))
    seen_sid = cov_sid | {str(j.get('agent') or '')[:8] for j in J.values() if live(j) and j.get('agent')}
    E = {}
    for e in events or []:                                                    # 3 a session's edits with no job and no task
        if e.get('kind') != 'edit' or not e.get('parts') or not e.get('sid') or now - float(e.get('t') or 0) > 300 or e.get('actor') in ('dashboard', 'owner') or e['sid'] in seen_sid: continue
        E.setdefault(e['sid'], []).append(e)
    for sid, L in E.items():
        P = list(dict.fromkeys(p for e in L for p in e['parts']))[:40]; nm = names.get(P[0].split('@')[0]) or ''
        w = WS_OF.get(str(L[-1].get('stage') or '').lower(), ''); b = w not in TASK_TABS          # (round 2: an edit of the CAD is on its tab; one of a check, the page or the dashboard
        st = str(L[-1].get('stage') or ''); t = ({'checks': 'Change the checks', 'review page': 'Change the review page', 'dashboard': 'Change the dashboard', 'website': 'Change the website',
                                                  'planning': 'Write the plan'}.get(st, 'Change the builder') if b else plain_title('Edit ' + nm) if nm else 'Edit parts')
        out.append(dict(id='edit.' + sid, title=t, ws='' if b else w,                                                              # that quotes part ids is builder work: no tab is guessed)
                        parts=[] if b else P, now=_line(L[-1].get('text'), 80), progress=None, state='working', since=L[0]['t'], updated=L[-1]['t'], ended=None, result='',
                        by=[dict(sid=sid, actor=L[-1].get('actor') or 'claude', main=(L[-1].get('actor') or 'claude') == 'claude', label='')], jobs=[], pics=[], builder=b, src='edits'))
    feed = [im for im in images or [] if isinstance(im, dict) and isinstance(im.get('img'), dict) and im['img'].get('p')]
    PZ = [p for p in pauses or [] if isinstance(p, dict) and float(p.get('until') or 0) > now]
    STEP = {}                                                                 # (20 Dec) each session's newest step: an agent serving a task keeps it running
    for e in events or []:
        s = str(e.get('sid') or '')[:8]
        if s: STEP[s] = max(STEP.get(s, 0), float(e.get('t') or 0))
    for x in out:                                                             # its newest picture; paused? idle?
        x['pic'] = None
        for p in reversed(x.pop('pics', None) or []):
            e = next((im for im in reversed(feed) if str(p.get('file') or '').endswith('/' + im['img']['p'])), None)
            x['pic'] = e or dict(file=p.get('file'), t=p.get('t'), missing=True); break
        if not x['pic'] and x['parts'] and x['state'] not in TASK_END:
            P = {q.split('@')[0] for q in x['parts']}
            x['pic'] = next((im for im in reversed(feed) if (im.get('meta') or {}).get('kind') in ('stress', 'plot', 'render', 'drawing') and float(im['img'].get('m') or 0) >= (x['since'] or 0) - 60
                             and P & {q.split('@')[0] for q in (im.get('meta') or {}).get('parts') or []}), None)
        sids = {b.get('sid') for b in x['by'] if b.get('sid')}; acts = {b.get('actor') for b in x['by'] if not b.get('sid') and b.get('actor')}
        pz = next((p for p in PZ if p.get('task') == x['id'] or (p.get('sid') and p['sid'] in sids) or (not p.get('sid') and p.get('actor') in acts)), None) if x['state'] not in TASK_END else None
        if pz: x['paused'] = dict(id=pz.get('id'), until=pz.get('until'), task=pz.get('task') or '')
        elif x['state'] not in TASK_END and x['state'] != 'blocked' and not any(live(J[i]) for i in x['jobs'] if i in J):
            seen = max([float(x.get('updated') or 0)] + [STEP.get(str(b.get('sid'))[:8], 0) for b in x['by'] if b.get('sid') and not b.get('main')])
            if now - seen > TASK_IDLE: x['idle'] = round(seen, 1)          # (its last sign of life)
    return out
