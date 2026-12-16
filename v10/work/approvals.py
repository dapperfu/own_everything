#!/usr/bin/env python3
"""approvals.py — the APPROVALS QUEUE (9 Dec 2026): what an agent of any project wants to send out of this Mac (a quote upload to a shop, a browser
form) or a decision only the owner may take waits here for the owner's APPROVE, DECLINE or APPROVE ALL (the dashboard, right side, ACTIVITY). The agent
queues it and keeps working; it is told when the item ends (hook.py hands the message over after its next tool step: no polling).
  python3 v10/work/approvals.py add --kind quote_upload --service pcbway --parts carriage_rib,fork_leg_left \\
        --file v10/ORDER/carriage_rib.step --file v10/ORDER/carriage_rib.pdf --field material="Aluminum 6061-T6" --field thickness_mm=8 --field qty=10 \\
        --why "delivered price for the V9 order list"       [--project <id>] [--revision <design>] [--url https://...] [--title "..."]
  python3 v10/work/approvals.py decide --title "Bond the four guide bushes (LOCTITE 660)" --parts bush_1l,bush_1r,bush_2l,bush_2r --why "..." \\
        --set-json "v10/study/joint_approved.json:bonded_bushes={date}: the owner's OK, approved in the builder"
  python3 v10/work/approvals.py list [--project <id>|all] [--state pending] [--json]   ·   show ID   ·   services
  python3 v10/work/approvals.py wait ID [--timeout 3600]     (for a script that needs the result: wakes on the change itself, ends on done, failed or declined)
A record (data/approvals/<id>.json, next to the job registry data/jobs): id, project, kind (quote_upload, browser_submit, decision), service and URL, what
leaves the machine (sends: files frozen at queueing time with sha256 and size, form fields), why (parts, text), requested_by (agent, session, job,
worktree), created, state (pending -> approved -> running -> done | failed; pending -> declined), result (prices, the saved quote file, the register),
decided {by, at, device}. Only the owner's click in the dashboard approves or declines: this command has no approve; the dashboard's write needs the
page's token and a same-origin browser request. Settings (data/approvals/settings.json, OFF by default): autoQuotes, "Always allow quote uploads (never
orders, payment or personal data)": a new quote_upload approves itself and runs at once, unless a field looks personal; decisions and browser forms
always wait for a click.
An approved item runs as a JOB of the registry (tags: parts, workspace bom, kind quote, approval, service, project; its parent: the requesting agent's
job) through its service's driver: MockDriver here (no network: a guard refuses every connection), a real one as v10/work/quote_driver_<service>.py
exposing DRIVER (run(item, folder, files) -> {lines, total, currency, status, reference, files}): quote_driver_pcbway.py and quote_driver_jlccnc.py
(9 Dec: the shop's own quote page in their own headless Chrome, quote_browser.py; a clear stop keeps its evidence as the failed item's result).
A quote's lines land in the project's quote register,
v10/work/quote_registers/<project>/<revision>.csv (the mock's in <revision>.mock.csv: not prices). A decision's declared effect (json_set: one key of a
JSON file under v10/, never v10/work) is applied when the owner approves it, at once, in the dashboard's request."""
import os, sys, re, json, time, hashlib, shutil, argparse, subprocess, contextlib, datetime, socket, importlib, csv, io
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as W

FORMAT = 'folding-board approval 1'
BOARD = 'folding-board'
KINDS = ('quote_upload', 'browser_submit', 'decision')
STATES = ('pending', 'approved', 'declined', 'running', 'done', 'failed', 'withdrawn')
OPEN = ('pending', 'approved', 'running'); ENDED = ('declined', 'done', 'failed', 'withdrawn')          # (10 Dec) withdrawn: the requester took it back before the owner decided
AID = re.compile(r'^ap_\d{8}_\d{6}_[0-9a-f]{4}$'); PID = re.compile(r'^(folding-board|[0-9a-f]{20})$')
KEY = re.compile(r'^[A-Za-z0-9_.-]{1,40}$'); EKEY = re.compile(r'^[A-Za-z0-9_.:-]{1,80}$')
SENDABLE = ('.step', '.stp', '.iges', '.igs', '.x_t', '.x_b', '.sldprt', '.dxf', '.dwg', '.pdf', '.stl', '.3mf', '.obj', '.png', '.jpg', '.jpeg', '.csv', '.txt')
MAX_FILE, MAX_FILES, MAX_TOTAL = 64 * 1024 ** 2, 24, 256 * 1024 ** 2
ORDER_WORDS = {'pay', 'payment', 'card', 'cvv', 'cvc', 'iban', 'bic', 'swift', 'checkout', 'cart', 'order', 'purchase', 'billing', 'invoice', 'paypal'}
PERSONAL_WORDS = {'email', 'mail', 'phone', 'tel', 'telephone', 'mobile', 'address', 'street', 'city', 'zip', 'postcode', 'postal', 'firstname', 'lastname',
                  'fullname', 'surname', 'contact', 'company', 'login', 'user', 'username', 'password', 'pass', 'token', 'secret', 'account', 'birthday', 'vat'}
EMAILISH = re.compile(r'[^\s@]+@[^\s@]+\.[A-Za-z]{2,}'); PHONEISH = re.compile(r'\+?\d[\d ()/-]{8,}\d')
EFFECT_FILE = re.compile(r'^v10/(?!work/)[A-Za-z0-9_][A-Za-z0-9_./-]{0,200}\.json$')
SERVICES = {
    'mock': dict(name='Mock shop', icon='MK', url='mock://quote', kinds=('quote_upload', 'browser_submit'), note='nothing leaves this Mac; the prices are not prices'),
    'pcbway': dict(name='PCBWay', icon='PW', url='https://www.pcbway.com/rapid-prototyping/manufacture/?type=3', kinds=('quote_upload', 'browser_submit')),
    'jlccnc': dict(name='JLCCNC', icon='JL', url='https://jlccnc.com/', kinds=('quote_upload', 'browser_submit')),
    'owner': dict(name='Owner decision', icon='OK', url='', kinds=('decision',), note='a local effect on approve; nothing leaves this Mac'),
}
_KIDS = []          # (the executors this process started: reaped when it starts the next one)


# ---------------------------------------------------------------- the store: data/approvals/<id>.json (one writer at a time: .lock)
def folder(*p): return os.path.join(W.DATA, 'approvals', *p)


@contextlib.contextmanager
def lock():
    import fcntl
    os.makedirs(folder(), exist_ok=True)
    with open(folder('.lock'), 'w') as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try: yield
        finally: fcntl.flock(f, fcntl.LOCK_UN)


def path(aid):
    if not AID.match(str(aid or '')): raise ValueError('not an approval id: %s' % str(aid)[:40])
    return folder(str(aid) + '.json')


def load(aid):
    try:
        with open(path(aid)) as f: d = json.load(f)
    except FileNotFoundError: raise LookupError('no approval %s' % aid)
    except ValueError: raise LookupError('approval %s is not readable' % aid)
    if not valid(d): raise LookupError('approval %s is not readable' % aid)
    return d


def save(it):
    it['updated'] = round(time.time(), 1); W._write_json(path(it['id']), it); return it


def items(project=None):
    """every record (of one project), newest first"""
    try: names = os.listdir(folder())
    except FileNotFoundError: return []
    out = []
    for n in names:
        if not n.endswith('.json') or not AID.match(n[:-5]): continue
        try:
            with open(folder(n)) as f: d = json.load(f)
        except (OSError, ValueError): continue
        if valid(d) and d.get('id') == n[:-5] and (project is None or d.get('project') == project): out.append(d)
    return sorted(out, key=lambda d: -(d.get('created') or 0))


def valid(d):
    """a record this code can show and run (a broken or foreign file is left out, never fatal)"""
    try:
        s = d['sends']
        return (d.get('state') in STATES and d.get('kind') in KINDS and isinstance(d.get('project'), str) and isinstance(d.get('title'), str)
                and isinstance(s['fields'], dict) and all(isinstance(x, dict) and isinstance(x.get('size'), int) and isinstance(x.get('name'), str) and isinstance(x.get('sha256'), str) for x in s['files'])
                and isinstance(d.get('why') or {}, dict) and isinstance(d.get('created'), (int, float)))
    except (KeyError, TypeError, AttributeError): return False


def signature():
    """changes whenever a record is written (the folder's entries change: every write is a rename) or a question changes (9 Dec): the
    dashboard's stream sends the queue again"""
    try: mine = os.stat(folder()).st_mtime_ns
    except OSError: mine = None
    return (mine, questions_signature())


def questions_signature():
    try:
        import project_questions
        return project_questions.signature()
    except Exception: return None


def questions_state(pid):
    """(9 Dec) the owner's open questions, batches and ASSUMED values ride with the queue: one NEEDS YOU list on the right (approvals.js)"""
    try:
        import project_questions
        return project_questions.safe_state(pid)
    except Exception as e: return dict(project=pid, batches=[], legacy=[], assumptions=[], counts=dict(waiting=0, assumed=0, open=0), error=str(e)[:200])


def settings():
    d = W._read(folder('settings.json'), {})
    d = d if isinstance(d, dict) else {}
    return dict(autoQuotes=d.get('autoQuotes') is True, changed=d.get('changed'), by=d.get('by'))


def set_settings(d, by='owner'):
    """the owner's switch (the dashboard's Settings): {autoQuotes: true|false}"""
    if not isinstance(d, dict) or type(d.get('autoQuotes')) is not bool: raise ValueError('autoQuotes: true or false')
    with lock():
        rec = dict(note='The approvals queue: autoQuotes lets a new quote upload approve itself (never orders, payment or personal data). Only the dashboard writes it.',
                   autoQuotes=d['autoQuotes'], changed=round(time.time(), 1), by=W._line(by, 80))
        W._write_json(folder('settings.json'), rec)
    W.add_event('owner', 'approval', 'bom', 'Settings: quote uploads %s' % ('always allowed (never orders, payment or personal data)' if d['autoQuotes'] else 'wait for your approval'))
    return settings()


def jobs_dir(pid): return W.JOBS_DIR if pid == BOARD else os.path.join(W.DATA, 'projects', 'workspaces', pid, 'work', 'jobs')


def events_path(pid):
    if pid == BOARD: return None
    p = os.path.join(W.DATA, 'projects', 'workspaces', pid, 'work'); os.makedirs(p, exist_ok=True)
    return os.path.join(p, 'events.jsonl')


def event(pid, actor, text, it, **kw):
    try: W.add_event(actor, 'approval', 'bom', text, event_path=events_path(pid), parts=(it.get('why') or {}).get('parts', [])[:40], approval=it['id'], state=it.get('state'), **kw)
    except OSError: pass


def short(p):
    p = os.path.abspath(p); home = os.path.expanduser('~')
    for root in (W.REPO, os.path.dirname(os.path.dirname(W.MAIN_WORK))):
        if p.startswith(root + os.sep): return p[len(root) + 1:]
    return p.replace(home, '~', 1) if p.startswith(home) else p


# ---------------------------------------------------------------- services and their drivers
@contextlib.contextmanager
def offline():
    """no network inside: every socket connection and name lookup of this process raises (a driver that says it needs none is held to it)"""
    def refuse(*a, **k): raise ConnectionRefusedError('network blocked: this driver may not use the network')
    saved = (socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo, socket.create_connection)
    socket.socket.connect = refuse; socket.socket.connect_ex = refuse; socket.getaddrinfo = refuse; socket.create_connection = refuse
    try: yield
    finally: socket.socket.connect, socket.socket.connect_ex, socket.getaddrinfo, socket.create_connection = saved


class MockDriver:
    """MOCK: a deterministic made-up price per CAD file, worked out on this Mac (no network: run under offline()). For tests and demonstrations: its
    lines say MOCK, not a price, and go to the register's .mock.csv. fields mock_fail (true: it refuses) and mock_delay_s (<= 20 s: it takes that long)"""
    network = False; status = 'MOCK, not a price'

    def check_login(self, user, secret):
        """(12 Dec) the mock shop's sign-in, on this computer (logins.mock_check: the secret is compared there and never leaves logins.py)"""
        import logins
        return logins.mock_check(user, secret)

    def run(self, it, out, files):
        f = it['sends']['fields']
        if f.get('mock_fail'): raise RuntimeError('the mock shop refused the files (mock_fail)')
        import logins
        got = logins.mock_signed_in()          # (12 Dec) a login saved for the supplier whose catalog entry names this driver: read and checked in logins.py
        signed = False
        if got:
            ok, text = got
            if not ok: raise RuntimeError(text)
            signed = True
        delay = min(max(float(f.get('mock_delay_s') or 0), 0), 20)
        if delay: time.sleep(delay)
        cur = str(f.get('currency') or 'USD').upper()[:3]
        try: qty = max(1, int(f.get('qty') or 1))
        except (TypeError, ValueError): qty = 1
        parts = list((it.get('why') or {}).get('parts') or []); lines = []
        cad = [x for x in files if not x['name'].lower().endswith(('.pdf', '.png', '.jpg', '.jpeg', '.txt', '.csv'))]
        for k, x in enumerate(cad):
            stem = os.path.splitext(x['name'])[0]
            part = next((p for p in parts if p == stem or p in stem), parts[k] if k < len(parts) else stem)
            unit = round(4.0 + x['size'] / 20000.0 + int(x['sha256'][:6], 16) % 500 / 100.0, 2)
            lines.append(dict(part=part, file=x['name'], qty=qty, unit=unit, amount=round(unit * qty, 2), currency=cur))
        quote = dict(service='mock', status=self.status, reference='MOCK-' + it['id'][-4:], currency=cur, total=round(sum(l['amount'] for l in lines), 2),
                     lines=lines, valid_until=(datetime.date.today() + datetime.timedelta(days=7)).isoformat(),
                     note='A mock quote: nothing left this Mac. These numbers are not prices.', signed_in=signed)
        if signed: quote['login'] = 'a saved login, used for this quote only'
        if it['kind'] == 'browser_submit': quote.update(lines=[], total=None, submitted=sorted(f), note='A mock form: nothing was submitted anywhere.')
        with open(os.path.join(out, 'quote.json'), 'w') as fh: json.dump(dict(quote, approval=it['id'], fields=f), fh, indent=1)
        return dict(quote, files=['quote.json'])


def driver(service):
    """the service's driver: the mock, or v10/work/quote_driver_<service>.py's DRIVER (quote_driver_pcbway.py and quote_driver_jlccnc.py: the
    shop's live quote page in their own headless Chrome); None: none installed. BOARD_QUOTE_DRIVERS=none (the checks) or a list (pcbway,jlccnc):
    only those live drivers count as installed"""
    if service == 'mock': return MockDriver()
    if not re.match(r'^[a-z0-9_]{2,30}$', str(service or '')): return None
    on = os.environ.get('BOARD_QUOTE_DRIVERS')
    if on is not None and service not in [s.strip() for s in on.split(',')]: return None
    try: mod = importlib.import_module('quote_driver_' + service)
    except ModuleNotFoundError as e:
        if e.name == 'quote_driver_' + service: return None
        raise
    return getattr(mod, 'DRIVER', None)


def services():
    """{id: {name, icon, url, kinds, driver: installed or not}} for the cards"""
    return {k: dict(v, kinds=list(v['kinds']), driver=k == 'owner' or driver(k) is not None) for k, v in SERVICES.items()}


# ---------------------------------------------------------------- what an agent may queue
def _tokens(k): return set(re.findall(r'[a-z]+', re.sub(r'([a-z])([A-Z])', r'\1 \2', str(k)).lower()))


def check_fields(fields, kind):
    """{key: text, number or true/false} (40 at most); a quote never carries order or payment data; returns the keys that look personal (those
    never approve themselves)"""
    if fields is None: fields = {}
    if not isinstance(fields, dict) or len(fields) > 40: raise ValueError('fields: an object of 40 keys at most')
    out, personal = {}, []
    for k, v in fields.items():
        if not KEY.match(str(k)): raise ValueError('a field key: letters, digits, _ . - (40 at most): %s' % str(k)[:40])
        if isinstance(v, bool) or v is None: v = bool(v)
        elif isinstance(v, (int, float)):
            if v != v or v in (float('inf'), float('-inf')): raise ValueError('field %s: a finite number' % k)
        else:
            v = str(v)
            if len(v) > 500: raise ValueError('field %s: 500 characters at most' % k)
        words = _tokens(k)
        if kind == 'quote_upload' and words & ORDER_WORDS:
            raise ValueError('a quote upload never carries order or payment data (field %s): queue an order as its own item, it always needs the owner' % k)
        if words & PERSONAL_WORDS or (isinstance(v, str) and (EMAILISH.search(v) or PHONEISH.search(v))): personal.append(k)
        out[k] = v
    return out, personal


def freeze(aid, paths):
    """the files exactly as they will leave: copied into data/approvals/files/<id>/ with their sha256 and size (a later change to the original sends nothing new)"""
    if not isinstance(paths, list) or len(paths) > MAX_FILES: raise ValueError('files: %d at most' % MAX_FILES)
    got, total, names = [], 0, set()
    for p in paths:
        src = os.path.realpath(os.path.expanduser(str(p)))
        if not os.path.isfile(src): raise ValueError('not a file: %s' % short(src))
        if os.path.splitext(src)[1].lower() not in SENDABLE: raise ValueError('not a file a shop takes (%s): %s' % (', '.join(SENDABLE), short(src)))
        segs = [c for c in src.split(os.sep) if c]
        hidden = [c for k, c in enumerate(segs) if c.startswith('.') and not (c == '.claude' and segs[k + 1:k + 2] == ['worktrees'])]          # (an agent's worktree is fine)
        if hidden or os.sep + 'data' + os.sep + 'approvals' + os.sep in src: raise ValueError('a hidden file or one of the queue\'s own: %s' % short(src))
        size = os.path.getsize(src); total += size
        if size > MAX_FILE or total > MAX_TOTAL: raise ValueError('too large: 64 MB a file, 256 MB together')
        name = os.path.basename(src)
        if name in names: name = '%d_%s' % (len(got) + 1, name)
        names.add(name); got.append((src, name, size))
    out = []
    if got: os.makedirs(folder('files', aid), exist_ok=True)
    for src, name, size in got:
        dst = folder('files', aid, name); h = hashlib.sha256()
        with open(src, 'rb') as a, open(dst, 'wb') as b:
            for chunk in iter(lambda: a.read(1 << 20), b''): h.update(chunk); b.write(chunk)
        out.append(dict(name=name, size=os.path.getsize(dst), sha256=h.hexdigest(), source=short(src)))
    return out


def check_effect(e):
    """a decision's local effect: {op: json_set, file: a JSON file under v10/ (never v10/work), key, value (text with {date}, a number or true/false)}"""
    if e in (None, {}): return None
    if not isinstance(e, dict) or e.get('op') != 'json_set': raise ValueError("effect: {op: 'json_set', file, key, value}")
    f = str(e.get('file') or '').replace('\\', '/')
    if not EFFECT_FILE.match(f) or any(s in ('', '.', '..') or s.startswith('.') for s in f.split('/')): raise ValueError('effect file: a JSON file under v10/ (not v10/work): %s' % f[:120])
    if not EKEY.match(str(e.get('key') or '')): raise ValueError('effect key: letters, digits, _ . : - (80 at most)')
    v = e.get('value')
    if not (isinstance(v, (bool, int, float)) or (isinstance(v, str) and 0 < len(v) <= 300)): raise ValueError('effect value: a text of 300 characters at most, a number or true/false')
    return dict(op='json_set', file=f, key=str(e['key']), value=v)


def requester(rb=None):
    """who asks: the agent (the first 8 characters of its id: --sid, else the worktree's agent-<id>, else this session's), its session, its job in the
    registry (BOARD_JOB, --job, else the running agent job of that id), its worktree, its name"""
    rb = dict(rb or {}); session = str(rb.get('session') or os.environ.get('CLAUDE_CODE_SESSION_ID') or '')[:40]
    sid = str(rb.get('agent') or rb.get('sid') or '')[:8]
    if not sid and W.WT.startswith('agent-'): sid = W.WT[6:14]
    if not sid: sid = session[:8]
    job = str(rb.get('job') or os.environ.get('BOARD_JOB') or '')[:96]
    if not job and sid:
        try: job = next((j['id'] for j in W.job_list(since=time.time() - 172800, recent=True) if j.get('kind') == 'agent' and str(j.get('agent') or '').startswith(sid)
                         and j.get('state') in ('running', 'waiting')), '')
        except (OSError, ValueError): job = ''
    out = dict(agent=sid, session=session, job=job, worktree=str(rb.get('worktree') or W.WT)[:80], actor=W._line(rb.get('actor') or os.environ.get('BOARD_AGENT') or 'claude', 40),
               chat=rb.get('chat') if isinstance(rb.get('chat'), int) else None, via=W._line(rb.get('via') or 'cli', 20))
    if not W.SID_RE.match(out['agent']) or (job and not W.JOB_ID.match(job)): raise ValueError('requested_by: agent and job are ids')
    return {k: v for k, v in out.items() if v not in (None, '')}


def reference_parts(doc, keys):
    """the reference objects among these component ids (by id or name) of a CAD revision"""
    import project_rules
    names = {p.get('name'): k for k, p in doc['parts'].items()}
    found = [names.get(k, k) for k in keys]
    return sorted({k for k in found if k in doc['parts'] and project_rules.role(doc['parts'][k]) == 'reference'})


def component_file(pid, rid, key, fmt, out):
    """a saved component's STEP, DXF or drawing PDF, the same files the dashboard's drawing downloads give (history/drawing.*), written into out -> its path
    (a project agent queues these: it names a component and a format, never a path)"""
    if fmt not in ('step', 'dxf', 'pdf'): raise ValueError('format: step, dxf or pdf')
    import projects as P, cad_history as CAD
    from pathlib import Path
    with P.database() as db:
        rid, doc = CAD.rev(db, pid, rid)
        if key not in doc['parts']: raise ValueError('component %s is not in revision %s' % (key[:60], rid))
        if pid != BOARD and key in reference_parts(doc, [key]):
            raise ValueError('%s is a reference object (fit and clearance only): it is never made, so it has no file to quote' % key[:60])
        target = CAD.published_drawing(db, pid, doc, key)
    if not target:
        proc = subprocess.run([CAD.cad_python(), os.path.join(W.WORK, 'project_drawing.py'), pid, str(rid), key], capture_output=True, timeout=180)
        if proc.returncode: raise ValueError('the drawing of %s could not be made: %s' % (key[:60], proc.stderr.decode(errors='replace').strip().split('\n')[-1][:300]))
        target = Path(proc.stdout.decode().strip().split('\n')[-1])
    if fmt == 'pdf': data = Path(target).read_bytes()
    else:
        from project_http import drawing_attachment
        _, data = drawing_attachment(target, fmt)
    p = os.path.join(out, '%s-r%s.%s' % (re.sub(r'[^A-Za-z0-9_.-]', '_', key)[:80], rid, fmt))          # (named by the component: what the shop sees)
    with open(p, 'wb') as f: f.write(data)
    return p


def project_name(pid):
    if not PID.match(str(pid or '')): raise ValueError('project: folding-board or a 20-character project id')
    if pid == BOARD:
        import example_edition; return example_edition.name('Folding Board')          # (12 Dec: the public example's own name)
    db = os.path.join(W.DATA, 'projects', 'index.sqlite')
    if not os.path.isfile(db): raise ValueError('no project %s here' % pid)
    import sqlite3
    con = sqlite3.connect('file:%s?mode=ro' % db, uri=True, timeout=10)
    try: row = con.execute('SELECT name FROM project WHERE id=?', (pid,)).fetchone()
    finally: con.close()
    if not row: raise ValueError('no project %s here' % pid)
    return row[0]


def revision_key(pid, given=''):
    """the CAD revision the files come from (the register's file name): a design fingerprint (16 or 64 hex) or r<number>; else the current one"""
    g = str(given or '').strip()
    if re.match(r'^([0-9a-f]{16}|[0-9a-f]{64}|r\d{1,9})$', g): return g
    if g.isdigit(): return 'r' + g
    if g: raise ValueError('revision: a design fingerprint (16 hex) or a revision number')
    try:
        if pid == BOARD: return W.design_now()[0]
        import sqlite3
        con = sqlite3.connect('file:%s?mode=ro' % os.path.join(W.DATA, 'projects', 'index.sqlite'), uri=True, timeout=10)
        try: n = con.execute('SELECT max(id) FROM cad_revision WHERE project=?', (pid,)).fetchone()[0]
        finally: con.close()
        return 'r%d' % n if n else 'unversioned'
    except Exception: return 'unversioned'


def create(d, rb=None):
    """an agent's or a script's item (never the owner's: the owner answers them). d: {kind, project, service, url, title, files [paths], fields {}, parts [],
    why, revision, effect (a decision's)}. With the setting on, a quote upload approves itself and its job starts at once"""
    if not isinstance(d, dict): raise ValueError('an approval: a JSON object')
    kind = d.get('kind')
    if kind not in KINDS: raise ValueError('kind: one of %s' % ', '.join(KINDS))
    pid = str(d.get('project') or BOARD); pname = project_name(pid)
    service = 'owner' if kind == 'decision' else str(d.get('service') or '')
    if service not in SERVICES and driver(service) is None: raise ValueError('service: one of %s (or a v10/work/quote_driver_<service>.py)' % ', '.join(k for k in SERVICES if k != 'owner'))
    if kind not in SERVICES.get(service, dict(kinds=KINDS))['kinds']: raise ValueError('%s does not take %s' % (service, kind))
    url = str(d.get('url') or SERVICES.get(service, {}).get('url') or '')
    if kind != 'decision' and not re.match(r'^(https://[^\s]{4,500}|mock://[a-z]{1,20})$', url): raise ValueError('url: the https page that receives it')
    fields, personal = check_fields(d.get('fields'), kind)
    parts = W._parts(d.get('parts'))
    why = W._line(d.get('why'), 600)
    effect = check_effect(d.get('effect')) if kind == 'decision' else None
    if kind != 'decision' and d.get('effect'): raise ValueError('only a decision has a local effect')
    files = d.get('files') or []
    if kind == 'decision' and (files or fields): raise ValueError('a decision sends nothing: no files, no fields')
    if kind == 'quote_upload' and not files: raise ValueError('a quote upload needs its files (--file)')
    if kind == 'quote_upload' and pid != BOARD and parts:
        # (10 Dec) a reference object (what the owner has, or what is modelled to design around) is never quoted
        import projects as P, cad_history as CAD
        given = str(d.get('revision') or '')
        with P.database() as db:
            try: _, doc = CAD.rev(db, pid, int(given) if given.isdigit() else None)
            except LookupError: _, doc = CAD.rev(db, pid)          # (a revision key of another form: the current parts decide)
        refused = reference_parts(doc, parts)
        if refused: raise ValueError('%s: reference object(s), fit and clearance only: never made, so never quoted' % ', '.join(refused)[:200])
    if kind == 'browser_submit' and not fields: raise ValueError('a browser form needs its fields (--field)')
    sv = SERVICES.get(service, dict(name=service))
    title = W._line(d.get('title'), 160)
    if not title and kind == 'quote_upload': title = '%s quote · %s' % (sv['name'], ', '.join(parts[:3]) or '%d files' % len(files))
    if not title and kind == 'browser_submit': title = '%s form · %s' % (sv['name'], url[:60])
    if not title: raise ValueError('a decision needs its question: --title')
    rb = requester(rb)
    now = round(time.time(), 1)
    for _ in range(20):
        aid = 'ap_%s_%s' % (time.strftime('%Y%m%d_%H%M%S'), os.urandom(2).hex())
        if not os.path.exists(path(aid)): break
    sent = freeze(aid, files)
    it = dict(format=FORMAT, id=aid, project=pid, project_name=pname, kind=kind, title=title, service=service, url=url,
              revision=revision_key(pid, d.get('revision')) if kind == 'quote_upload' else str(d.get('revision') or '')[:64],
              sends=dict(files=sent, fields=fields), personal=personal, why=dict(parts=parts, text=why), requested_by=rb, created=now,
              state='pending', auto=False, decided=None, job=None, started=None, ended=None, result=None, error=None, effect=effect,
              history=[dict(state='pending', at=now, by=rb.get('actor', 'claude'))])
    auto = kind == 'quote_upload' and settings()['autoQuotes'] and not personal
    if auto:
        it.update(state='approved', auto=True, decided=dict(by='setting', at=now, device='Always allow quote uploads'))
        it['history'].append(dict(state='approved', at=now, by='setting'))
    with lock(): save(it)
    event(pid, rb.get('actor', 'claude'), ('queued and approved by your setting: %s' if auto else 'waits for your approval: %s') % title, it)
    if auto: start(aid)
    return it


# ---------------------------------------------------------------- the owner's answers (the dashboard only)
def _hist(it, state, by):
    it.setdefault('history', []).append(dict(state=state, at=round(time.time(), 1), by=W._line(by, 80)))


def approve(aid, pid, by='owner'):
    """the owner's APPROVE: a quote or a form runs (its job starts); a decision's effect is applied at once"""
    with lock():
        it = load(aid)
        if it.get('project') != pid: raise LookupError('no approval %s in this project' % aid)
        if it['state'] != 'pending': raise ValueError('%s is %s already' % (aid, it['state']))
        now = round(time.time(), 1)
        it.update(state='approved', decided=dict(by='owner', at=now, device=W._line(by, 80))); _hist(it, 'approved', by)
        if it['kind'] == 'decision':
            try:
                res = apply_effect(it) if it.get('effect') else dict(note='approved: no local effect declared')
                it.update(state='done', result=res, ended=now); _hist(it, 'done', 'owner')
            except (OSError, ValueError) as e:
                it.update(state='failed', error=str(e)[:400], ended=now); _hist(it, 'failed', 'owner')
            event(pid, 'owner', 'approved: %s' % it['title'], it); notify(it)          # (the agent is told before the record ends: a waiter finds the message)
        save(it)
    if it['kind'] != 'decision': event(pid, 'owner', 'approved: %s' % it['title'], it); start(aid)
    return it


def decline(aid, pid, by='owner'):
    with lock():
        it = load(aid)
        if it.get('project') != pid: raise LookupError('no approval %s in this project' % aid)
        if it['state'] != 'pending': raise ValueError('%s is %s already' % (aid, it['state']))
        now = round(time.time(), 1)
        it.update(state='declined', decided=dict(by='owner', at=now, device=W._line(by, 80)), ended=now); _hist(it, 'declined', by)
        event(pid, 'owner', 'declined: %s' % it['title'], it); notify(it)
        save(it)
    return it


def withdraw(aid, by, why):
    """(10 Dec) the requester takes back its own PENDING item before the owner decides (it was wrong, or a corrected one replaces it).
    Not a decision: the owner approves or declines; an agent can only withdraw, never approve. The owner sees it ended, with the reason."""
    by, why = W._line(by, 80), W._line(why, 300)
    if not by or by.lower() == 'owner': raise ValueError('withdraw is the requester\'s: the owner declines')
    if not why: raise ValueError('withdraw needs a reason (--why)')
    with lock():
        it = load(aid)
        if it['state'] != 'pending': raise ValueError('%s is %s already: only a pending item can be withdrawn' % (aid, it['state']))
        now = round(time.time(), 1)
        it.update(state='withdrawn', withdrawn=dict(by=by, at=now, why=why), ended=now); _hist(it, 'withdrawn', by)
        event(it.get('project'), by, 'withdrawn: %s (%s)' % (it['title'], why), it); notify(it)
        save(it)
    return it


def approve_all(ids, pid, by='owner'):
    """APPROVE ALL: the pending items the owner saw (their ids), quotes and forms only; a decision always needs its own click. -> the ids approved"""
    if not isinstance(ids, list) or not all(isinstance(i, str) for i in ids) or len(ids) > 200: raise ValueError('ids: the pending items shown')
    done = []
    for i in dict.fromkeys(ids):
        try: it = load(i)
        except (LookupError, ValueError): continue
        if it.get('project') != pid or it['state'] != 'pending' or it['kind'] == 'decision': continue
        try: approve(i, pid, by); done.append(i)
        except (LookupError, ValueError): pass                              # (answered meanwhile)
    return done


def apply_effect(it):
    """json_set: the key of the JSON object in that file (under the repo of the code that runs, or BOARD_DECISION_ROOT) set to the value, {date} the day"""
    e = check_effect(it.get('effect'))
    root = os.path.realpath(os.environ.get('BOARD_DECISION_ROOT') or W.REPO)
    target = os.path.realpath(os.path.join(root, e['file']))
    if not target.startswith(root + os.sep): raise ValueError('effect file outside the repository: %s' % e['file'])
    if os.path.lexists(target) and not os.path.isfile(target): raise ValueError('effect file is not a file: %s' % e['file'])
    data = {}
    if os.path.isfile(target):
        with open(target) as f: data = json.load(f)
    elif not os.path.isdir(os.path.dirname(target)): raise ValueError('no folder for %s' % e['file'])
    if not isinstance(data, dict): raise ValueError('%s is not a JSON object' % e['file'])
    v = e['value'].replace('{date}', datetime.date.today().isoformat()) if isinstance(e['value'], str) else e['value']
    before = data.get(e['key']); data[e['key']] = v
    tmp = target + '.%d.tmp' % os.getpid()
    with open(tmp, 'w') as f: f.write(json.dumps(data, indent=1, ensure_ascii=False) + '\n')
    os.replace(tmp, target)
    return dict(file=e['file'], key=e['key'], value=v, before=before, path=target)


# ---------------------------------------------------------------- the executor: an approved item runs as a registered job
def start(aid):
    """runs approvals.py run <id> on its own (it outlives the request or the command that approved it); its output: data/approvals/results/<id>/run.log"""
    for p in list(_KIDS):
        if p.poll() is not None: _KIDS.remove(p)
    out = folder('results', aid); os.makedirs(out, exist_ok=True)
    with open(os.path.join(out, 'run.log'), 'a') as log:
        _KIDS.append(subprocess.Popen([sys.executable, os.path.abspath(__file__), 'run', aid], stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                      start_new_session=True, close_fds=True, cwd=W.REPO, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1')))
    import closing          # (15 Dec) it ends, with its browser, when the builder closes: the item then fails 'executor gone' (reconcile at the next start); the agent files a new request
    closing.own(_KIDS[-1], 'approval', None)


def claim(aid):
    """approved -> running, by this process only (a second executor of the same item finds it running and stops)"""
    with lock():
        it = load(aid)
        if it['state'] != 'approved' or it['kind'] == 'decision': return None
        it.update(state='running', started=round(time.time(), 1), runner=os.getpid()); _hist(it, 'running', 'executor'); save(it)
    return it


def finish(aid, state, result=None, error=None, job=None):
    with lock():
        it = load(aid)
        if it['state'] in ENDED: return it
        it.update(state=state, ended=round(time.time(), 1), result=result, error=error)
        if job: it['job'] = job
        _hist(it, state, 'executor'); save(it)
    return it


def sent_files(it):
    """the frozen files, checked against the sha256 the owner saw"""
    out = []
    for x in it['sends']['files']:
        p = folder('files', it['id'], x['name']); h = hashlib.sha256()
        with open(p, 'rb') as f:
            for chunk in iter(lambda: f.read(1 << 20), b''): h.update(chunk)
        if h.hexdigest() != x['sha256']: raise RuntimeError('%s changed after it was queued: nothing was sent' % x['name'])
        out.append(dict(x, path=p))
    return out


def summary(it):
    r = it.get('result') or {}
    if it['state'] == 'failed': return 'failed: %s' % (it.get('error') or '?')
    if it['kind'] == 'decision': return 'decided' if it['state'] == 'done' else it['state']
    if r.get('total') is not None: return '%s %.2f · %d line%s%s' % (r.get('currency') or '', r['total'], len(r.get('lines') or []), '' if len(r.get('lines') or []) == 1 else 's', ' · ' + r['status'] if r.get('status') else '')
    return r.get('status') or it['state']


def run(aid):
    """the executor (approvals.py run <id>): claims the item, registers its job, runs the driver, keeps the result and the quote file, fills the
    project's quote register, ends the job, tells the agent that asked"""
    it = claim(aid)
    if not it: print('%s: not approved, or running already' % aid); return 0
    pid, rb = it['project'], it.get('requested_by') or {}
    sv = SERVICES.get(it['service'], dict(name=it['service'])); parts = (it.get('why') or {}).get('parts') or []
    tags = dict(workspace='bom', kind='quote' if it['kind'] == 'quote_upload' else 'submit', approval=aid, service=it['service'], project=pid)
    if parts: tags['parts'] = parts
    if rb.get('worktree'): tags['worktree'] = rb['worktree']
    jid, jd = 'quote_' + aid[3:], jobs_dir(pid)
    try:
        W.job_create('%s · %s' % ('Quote' if it['kind'] == 'quote_upload' else 'Form', it['title'])[:120], kind='script', tags=tags, parent=rb.get('job') or '',
                     owner_pid=os.getpid(), state='running', step='sending %d file%s to %s' % (len(it['sends']['files']), '' if len(it['sends']['files']) == 1 else 's', sv['name']),
                     id=jid, directory=jd, approval=aid, revision=it.get('revision') or None)
        with lock():
            cur = load(aid); cur['job'] = jid; save(cur)
    except (OSError, ValueError) as e:
        print('job registry: %s' % e); jid = None
    try:
        drv = driver(it['service'])
        if drv is None: raise RuntimeError('no driver for %s is installed (v10/work/quote_driver_%s.py): nothing was sent' % (sv['name'], it['service']))
        files = sent_files(it)
        out = folder('results', aid); os.makedirs(out, exist_ok=True)
        guard = offline() if (getattr(drv, 'network', True) is False or os.environ.get('BOARD_APPROVALS_OFFLINE') == '1') else contextlib.nullcontext()
        with guard: res = drv.run(it, out, files)
        if not isinstance(res, dict): raise RuntimeError('the driver returned no result')
        res = dict(res); res['files'] = [n for n in (res.get('files') or []) if isinstance(n, str) and os.path.isfile(os.path.join(out, n)) and '/' not in n]
        if it['kind'] == 'quote_upload' and res.get('lines'): res['register'] = register(it, res)
        end = dict(it, state='done', result=res, error=None, job=jid)
    except Exception as e:
        msg = '%s: %s' % (type(e).__name__, e) if not isinstance(e, RuntimeError) else str(e)
        kept = getattr(e, 'result', None)          # (a driver's clear stop keeps its evidence: the page that asked for an account, ...)
        if isinstance(kept, dict):
            out = folder('results', aid)
            kept = dict(kept, lines=[], total=None, files=[n for n in (kept.get('files') or []) if isinstance(n, str) and '/' not in n and os.path.isfile(os.path.join(out, n))])
        else: kept = None
        end = dict(it, state='failed', result=kept, error=msg[:400], job=jid)
    # everything else first, the record's own end last: whoever wakes on it finds the job ended, the register filled and the agent told
    if jid:
        try: W.job_end(jid, end['state'], summary(end), directory=jd)
        except (OSError, ValueError, FileNotFoundError): pass
    event(pid, 'approvals', '%s: %s · %s' % (end['state'], end['title'], summary(end)), end)
    notify(end)
    it = finish(aid, end['state'], result=end['result'], error=end['error'], job=jid)
    print('%s %s · %s' % (aid, it['state'], summary(it)))
    return 0 if it['state'] == 'done' else 1


REG_HEAD = ['revision', 'process', 'part', 'kit', 'rear', 'qty', 'line_USD', 'status', 'material', 'thickness_mm', 'finish', 'file', 'file_sha256', 'drawing_sha256', 'basket',
            'service', 'currency', 'amount', 'approval', 'quote_file', 'quoted_at', 'unit', 'sets', 'lead_time', 'ship_to', 'not_in_price', 'evidence']


def registers_root(): return os.environ.get('BOARD_QUOTE_REGISTERS') or os.path.join(W.MAIN_WORK, 'quote_registers')


def register(it, res):
    """the quote's lines into the project's quote register (quote_registers/<project>/<revision>.csv, the mock's .mock.csv): one row a line, the
    register's own columns first (an older register gets the new columns, its rows kept)"""
    f, files = it['sends']['fields'], it['sends']['files']
    key = it.get('revision') or 'unversioned'
    if not re.match(r'^([0-9a-f]{16}|[0-9a-f]{64}|r\d{1,9}|unversioned)$', key): key = 'unversioned'
    target = os.path.join(registers_root(), it['project'], key + ('.mock.csv' if it['service'] == 'mock' else '.csv'))
    os.makedirs(os.path.dirname(target), exist_ok=True)
    stamp = W.now_iso(); qf = os.path.join('approvals', 'results', it['id'], (res.get('files') or ['quote.json'])[0])
    new = []
    for l in res.get('lines') or []:
        x = next((y for y in files if y['name'] == l.get('file')), {})
        stem = os.path.splitext(str(l.get('file') or ''))[0].lower()
        pdf = next((y for y in files if y['name'].lower() == stem + '.pdf'), {})
        new.append(dict(revision=key, process=f.get('process', ''), part=l.get('part', ''), kit=f.get('kit', ''), rear=f.get('rear', ''), qty=l.get('qty', ''),
                        line_USD=l.get('amount', '') if l.get('currency') == 'USD' else '', status=res.get('status', ''), material=l.get('material') or f.get('material', ''),
                        thickness_mm=l.get('thickness_mm') or f.get('thickness_mm', ''), finish=f.get('finish', ''), file=l.get('file', ''), file_sha256=x.get('sha256', ''),
                        drawing_sha256=pdf.get('sha256', ''), basket=it['id'], service=it['service'], currency=l.get('currency', ''), amount=l.get('amount', ''),
                        approval=it['id'], quote_file=qf, quoted_at=stamp, unit=l.get('unit', ''), sets=l.get('sets', ''), lead_time=l.get('lead_time') or res.get('lead_time', ''),
                        ship_to=res.get('ship_to', ''), not_in_price='; '.join(l.get('not_in_price') or []),
                        evidence=' '.join(os.path.join('approvals', 'results', it['id'], n) for n in (l.get('evidence') or res.get('files') or [])[:6] if n != 'quote.json')))
    with lock():
        rows = []
        if os.path.isfile(target):
            with open(target, newline='', encoding='utf-8') as fh: rows = list(csv.DictReader(fh))
        rows = [r for r in rows if r.get('approval') != it['id']] + new
        buf = io.StringIO(); w = csv.DictWriter(buf, fieldnames=REG_HEAD, extrasaction='ignore', lineterminator='\n'); w.writeheader()
        for r in rows: w.writerow({k: r.get(k, '') if r.get(k) is not None else '' for k in REG_HEAD})
        tmp = target + '.%d.tmp' % os.getpid()
        with open(tmp, 'w', encoding='utf-8', newline='') as fh: fh.write(buf.getvalue())
        os.replace(tmp, target)
    return short(target)


# ---------------------------------------------------------------- telling the agent that asked (the inbox: hook.py hands it over after its next step)
def message_text(it):
    sv = SERVICES.get(it['service'], dict(name=it['service']))['name']; r = it.get('result') or {}; s = it['state']
    head = '%s (%s, %s)' % (it['title'], it['id'], sv)
    if s == 'declined': return '%s: %s DECLINED it: nothing was sent. Do not send it another way; carry on without it.' % (head, W.LS.owner(True))
    if s == 'withdrawn': return '%s was WITHDRAWN by %s before %s answered: nothing was sent. Why: %s' % (head, (it.get('withdrawn') or {}).get('by', '?'), W.LS.owner(), (it.get('withdrawn') or {}).get('why', '?'))
    if s == 'failed':
        ev = ', '.join(folder('results', it['id'], n) for n in (r.get('files') or []))
        return '%s FAILED: %s%s' % (head, it.get('error') or '?', (' Evidence: ' + ev + '.') if ev else '')
    if it['kind'] == 'decision':
        e = r.get('key') and '%s = %s in %s' % (r['key'], json.dumps(r.get('value'), ensure_ascii=False), r.get('file')) or (r.get('note') or 'approved')
        return '%s: %s APPROVED it. Applied: %s.' % (head, W.LS.owner(True), e)
    lines = '; '.join('%s x%s %s %.2f' % (l.get('part') or l.get('file'), l.get('qty'), l.get('currency', ''), float(l.get('amount') or 0)) for l in (r.get('lines') or [])[:12])
    files = ', '.join(folder('results', it['id'], n) for n in r.get('files') or [])
    return '%s is DONE%s: %s%s.%s%s Details: python3 v10/work/approvals.py show %s' % (
        head, ' (auto-approved by the owner\'s setting)' if it.get('auto') else '', summary(it), (' (' + lines + ')') if lines else '',
        (' Quote file: ' + files + '.') if files else '', (' Register: ' + r['register'] + '.') if r.get('register') else '', it['id'])


def notify(it):
    """one message for the agent that asked (data/inbox.jsonl, to its id: hook.py gives it to that agent after its next tool step, or to the main session once it
    has ended); a project chat's own agent reads the queue with its approval tool instead"""
    rb = it.get('requested_by') or {}
    if rb.get('chat') is not None or not rb.get('agent'): return None
    m = dict(id='m%d' % int(time.time() * 1000), t=round(time.time(), 1), to=dict(sid=rb['agent'][:8], actor=rb.get('actor') or 'claude', main=False, label=W._line(rb.get('actor'), 80)),
             parts=((it.get('why') or {}).get('parts') or [])[:40], text=message_text(it)[:4000], sketch_path=None, src='approvals', approval=it['id'])
    try:
        with W.locked():
            with open(W.INBOX, 'a') as f: f.write(json.dumps(m, separators=(',', ':')) + '\n')
    except OSError: return None
    return m


# ---------------------------------------------------------------- what the dashboard shows
def reconcile(pid=None):
    """a running item whose executor process is gone fails (its job: stopped); an approved one whose executor never started is started again"""
    now = time.time()
    for it in items(pid):
        try:
            if it['state'] == 'running' and it.get('runner') and not W.alive(it['runner']):
                cur = finish(it['id'], 'failed', error='the executor stopped before it finished (its process is gone)')
                if cur.get('job'):
                    try: W.job_end(cur['job'], 'stopped', 'executor gone', directory=jobs_dir(cur['project']))
                    except (OSError, ValueError, FileNotFoundError): pass
                event(cur['project'], 'approvals', 'failed: %s · executor gone' % cur['title'], cur); notify(cur)
            elif it['state'] == 'approved' and it['kind'] != 'decision' and now - ((it.get('decided') or {}).get('at') or now) > 30:
                with lock():
                    cur = load(it['id'])
                    if cur['state'] != 'approved' or now - (cur.get('respawned') or 0) < 60: continue
                    tries = int(cur.get('respawns') or 0)
                    if tries >= 3:
                        cur.update(state='failed', error='the executor did not start (3 tries)', ended=round(now, 1)); _hist(cur, 'failed', 'dashboard')
                    else: cur.update(respawned=round(now, 1), respawns=tries + 1)
                    save(cur)
                if cur['state'] == 'failed': event(cur['project'], 'approvals', 'failed: %s · executor did not start' % cur['title'], cur); notify(cur)
                else: start(cur['id'])
        except (LookupError, ValueError, OSError): continue


def public(it):
    """a record for the page: what the cards show and what DETAILS opens"""
    sv = SERVICES.get(it['service'], dict(name=it['service'], icon=str(it['service'])[:2].upper()))
    out = {k: it.get(k) for k in ('id', 'project', 'kind', 'title', 'service', 'url', 'revision', 'sends', 'personal', 'why', 'requested_by', 'created', 'state',
                                    'auto', 'decided', 'job', 'started', 'ended', 'result', 'error', 'effect', 'withdrawn')}
    out['service_name'], out['icon'] = sv['name'], sv['icon']
    out['bytes'] = sum(x['size'] for x in it['sends']['files'])
    return out


def state(pid):
    """the queue of one project for its page: what is open and what ended in the last 24 hours (newest first), the setting, the services"""
    reconcile(pid)
    t = time.time(); L = items(pid)
    rank = {'pending': 0, 'approved': 1, 'running': 1}          # (what waits for the owner on top, newest first; then what runs; then what ended, the latest first)
    order = sorted(L, key=lambda x: (rank.get(x['state'], 2), -(x.get('created') or 0) if x['state'] in OPEN else -(x.get('ended') or x.get('updated') or 0)))
    show = [public(x) for x in order if x['state'] in OPEN or t - (x.get('ended') or x.get('updated') or 0) < 86400]
    return dict(now=t, project=pid, items=show[:120], settings=settings(), services=services(),
                counts=dict(pending=sum(1 for x in L if x['state'] == 'pending'), running=sum(1 for x in L if x['state'] in ('approved', 'running')), older=len(L) - len(show)),
                questions=questions_state(pid))


def safe_state(pid):
    """state() for the dashboard's own /api/state, a project's work/state and the stream: the queue never takes them down"""
    try: return state(pid)
    except Exception as e:
        return dict(now=time.time(), project=pid, items=[], settings=settings(), services={}, counts=dict(pending=0, running=0, older=0),
                    error='the approvals queue could not be read: %s' % str(e)[:200], questions=questions_state(pid))


# ---------------------------------------------------------------- the dashboard's routes (serve.py: /api/approvals...; a project's: /p/<id>/work/approvals...)
def owner_click(h):
    """an owner's answer comes from the dashboard in a browser: a same-origin fetch (Sec-Fetch-Site: same-origin) with an Origin; an agent's script
    sends neither (on top of the page's token, which the caller has checked)"""
    return h.headers.get('Sec-Fetch-Site') == 'same-origin' and bool(h.headers.get('Origin'))


def who(h):
    d = getattr(h, 'dev', None)
    return ('paired device %s (%s)' % (d.get('name'), d.get('id'))) if isinstance(d, dict) else 'this Mac'


def http(h, method, sub, pid):
    """GET '' the queue · GET /<id>/file/<name> a saved result file · POST '' a new item (an agent or a script) · POST /<id>/approve, /<id>/decline,
    /approve-all {ids}, /settings {autoQuotes}: the owner's click only. The caller has checked the device and, for a POST, the page's token"""
    parts = [p for p in str(sub or '').split('/') if p]
    try:
        if method == 'GET':
            if not parts: return h._send(200, state(pid))
            if len(parts) == 3 and parts[1] == 'file':
                it = load(parts[0])
                if it.get('project') != pid or parts[2] not in ((it.get('result') or {}).get('files') or []): raise LookupError('no such result file')
                p = folder('results', it['id'], parts[2])
                ct = 'application/json' if p.endswith('.json') else 'application/pdf' if p.endswith('.pdf') else 'image/png' if p.endswith('.png') else 'text/plain'          # (a saved page: as text, never run)
                with open(p, 'rb') as f: data = f.read()
                return h._send(200, data, ct, {'X-Content-Type-Options': 'nosniff', 'Content-Security-Policy': "default-src 'none'; sandbox",
                                               'Content-Disposition': 'inline; filename="%s-%s"' % (it['id'], parts[2])})
            raise LookupError('unknown approvals route')
        if method != 'POST': raise LookupError('unknown approvals route')
        d = h._json_body() if int(h.headers.get('Content-Length') or 0) else {}
        if not isinstance(d, dict): raise ValueError('a JSON object')
        if not parts:
            it = create(dict(d, project=pid), dict(d.get('requested_by') or {}, via='http'))
            return h._send(201, public(it))
        if not owner_click(h): return h._send(403, dict(error='only the owner answers the queue, with a click in the dashboard'))
        if parts == ['settings']: set_settings(d, who(h)); return h._send(200, state(pid))
        if parts == ['approve-all']: ok = approve_all(d.get('ids'), pid, who(h)); return h._send(200, dict(state(pid), approved=ok))
        if len(parts) == 2 and parts[1] in ('approve', 'decline'):
            (approve if parts[1] == 'approve' else decline)(parts[0], pid, who(h)); return h._send(200, state(pid))
        raise LookupError('unknown approvals route')
    except LookupError as e: return h._send(404, dict(error=str(e)))
    except (ValueError, OSError) as e: return h._send(400, dict(error=str(e)))
    except Exception as e: return h._send(500, dict(error='approvals: %s: %s' % (type(e).__name__, str(e)[:200])))          # (never the dashboard's thread)


# ---------------------------------------------------------------- waiting for one (a script that needs the result; an agent never waits: it is told)
def wait(aid, timeout=3600.0):
    """until the item ends (done, failed, declined) or the timeout: woken by the change itself (kqueue on the queue's folder), else every 2 s"""
    import select
    end = time.time() + max(0.0, float(timeout)); kq = fd = None
    if hasattr(select, 'kqueue'):
        os.makedirs(folder(), exist_ok=True); kq = select.kqueue(); fd = os.open(folder(), os.O_RDONLY)
        ev = select.kevent(fd, filter=select.KQ_FILTER_VNODE, flags=select.KQ_EV_ADD | select.KQ_EV_CLEAR, fflags=select.KQ_NOTE_WRITE)
    try:
        while True:
            it = load(aid)
            if it['state'] in ENDED: return it
            if it['state'] == 'running' and it.get('runner') and not W.alive(it['runner']): reconcile(it['project']); continue
            left = end - time.time()
            if left <= 0: return it
            if kq: kq.control([ev], 1, min(left, 30))
            else: time.sleep(min(left, 2))
    finally:
        if fd is not None: os.close(fd)
        if kq is not None: kq.close()


# ---------------------------------------------------------------- the command
def _value(s):
    t = s.strip()
    if t.lower() in ('true', 'false'): return t.lower() == 'true'
    if re.match(r'^-?\d{1,12}$', t): return int(t)
    if re.match(r'^-?\d{0,12}\.\d{1,9}$', t): return float(t)
    return s


def line(it):
    r = it.get('result') or {}
    return '%s  %-8s %-14s %-9s %s%s' % (it['id'], it['state'], it['kind'], it['service'], it['title'], ('  ->  ' + summary(it)) if it['state'] in ('done', 'failed') else '')


def main(argv=None):
    ap = argparse.ArgumentParser(prog='approvals.py', description=__doc__.split('\n')[0]); sub = ap.add_subparsers(dest='cmd', required=True)
    a = sub.add_parser('add', help='queue an outward action (an agent or a script)')
    a.add_argument('--kind', default='quote_upload', choices=['quote_upload', 'browser_submit']); a.add_argument('--service', required=True)
    a.add_argument('--project', default=os.environ.get('BOARD_PROJECT_ID') or BOARD); a.add_argument('--url', default=''); a.add_argument('--title', default='')
    a.add_argument('--file', action='append', default=[]); a.add_argument('--field', action='append', default=[], help='key=value (repeat)'); a.add_argument('--fields-json', default='')
    a.add_argument('--parts', default=''); a.add_argument('--why', default=''); a.add_argument('--revision', default='')
    a.add_argument('--sid', default='', help="your agent id's first 8 characters (default: your worktree's)"); a.add_argument('--job', default=''); a.add_argument('--by', default='')
    a.add_argument('--json', action='store_true')
    d = sub.add_parser('decide', help='queue a decision only the owner may take, with its local effect on approve')
    d.add_argument('--title', required=True); d.add_argument('--project', default=os.environ.get('BOARD_PROJECT_ID') or BOARD); d.add_argument('--parts', default='')
    d.add_argument('--why', default=''); d.add_argument('--set-json', default='', help='FILE:KEY=VALUE (FILE a JSON file under v10/, not v10/work; {date} in VALUE: the day it is approved)')
    d.add_argument('--sid', default=''); d.add_argument('--job', default=''); d.add_argument('--by', default=''); d.add_argument('--json', action='store_true')
    l = sub.add_parser('list'); l.add_argument('--project', default=BOARD); l.add_argument('--state', default=''); l.add_argument('--json', action='store_true')
    s = sub.add_parser('show'); s.add_argument('id')
    w = sub.add_parser('wait'); w.add_argument('id'); w.add_argument('--timeout', type=float, default=3600.0)
    sub.add_parser('services')
    r = sub.add_parser('run', help='the executor (started by the dashboard or by add): never by hand'); r.add_argument('id')
    x = sub.add_parser('withdraw', help='the requester takes back its own pending item (wrong or replaced); never approves or declines')
    x.add_argument('id'); x.add_argument('--why', required=True); x.add_argument('--by', required=True)
    o = ap.parse_args(argv)
    if o.cmd == 'run':
        import closing
        closing.follow()          # (15 Dec, app mode) its server gone: it ends, with its browser
        return run(o.id)
    if o.cmd == 'withdraw':
        it = withdraw(o.id, o.by, o.why); print('%s WITHDRAWN by %s: %s' % (it['id'], it['withdrawn']['by'], it['withdrawn']['why'])); return 0
    if o.cmd == 'services':
        for k, v in services().items(): print('%-8s %-16s %-30s %s' % (k, v['name'], ', '.join(v['kinds']), 'a local effect on approve' if k == 'owner' else 'driver installed' if v['driver'] else 'NO DRIVER: an approved item fails, nothing is sent'))
        return 0
    if o.cmd in ('add', 'decide'):
        rb = dict(agent=o.sid, job=o.job, actor=o.by)
        if o.cmd == 'add':
            fields = json.loads(o.fields_json) if o.fields_json else {}
            for kv in o.field:
                k, eq, v = kv.partition('=')
                if not eq: raise ValueError('--field key=value: %s' % kv[:60])
                fields[k.strip()] = _value(v)
            it = create(dict(kind=o.kind, service=o.service, project=o.project, url=o.url, title=o.title, files=o.file, fields=fields, parts=o.parts, why=o.why, revision=o.revision), rb)
        else:
            eff = None
            if o.set_json:
                fk, eq, v = o.set_json.partition('=')
                f, colon, k = fk.rpartition(':')
                if not (eq and colon): raise ValueError('--set-json FILE:KEY=VALUE')
                eff = dict(op='json_set', file=f.strip(), key=k.strip(), value=_value(v))
            it = create(dict(kind='decision', project=o.project, title=o.title, parts=o.parts, why=o.why, effect=eff), rb)
        if o.json: print(json.dumps(public(it), indent=1)); return 0
        what = '%d file%s, %d field%s' % (len(it['sends']['files']), '' if len(it['sends']['files']) == 1 else 's', len(it['sends']['fields']), '' if len(it['sends']['fields']) == 1 else 's')
        if it['state'] == 'approved':
            print('%s APPROVED by %s setting (always allow quote uploads) · %s · %s · running as job quote_%s. Keep working: you are told when it lands.' % (it['id'], W.LS.owners(), SERVICES.get(it['service'], {}).get('name', it['service']), what, it['id'][3:]))
        else:
            print('%s PENDING · %s · %s · waits for %s in the dashboard (ACTIVITY, APPROVALS)%s. Keep working: you are told when the answer comes.' % (
                it['id'], SERVICES.get(it['service'], {}).get('name', it['service']), what if it['kind'] != 'decision' else 'decision', W.LS.owner(), ' · fields that look personal: %s (never auto-approved)' % ', '.join(it['personal']) if it['personal'] else ''))
        return 0
    if o.cmd == 'list':
        L = items(None if o.project == 'all' else o.project)
        if o.state: L = [x for x in L if x['state'] == o.state]
        if o.json: print(json.dumps([public(x) for x in L], indent=1)); return 0
        for x in L: print(line(x))
        if not L: print('the queue is empty')
        return 0
    if o.cmd == 'show': print(json.dumps(load(o.id), indent=1)); return 0
    if o.cmd == 'wait':
        it = wait(o.id, o.timeout); print(line(it))
        return 0 if it['state'] == 'done' else 1 if it['state'] in ENDED else 2


if __name__ == '__main__':
    try: sys.exit(main())
    except (ValueError, LookupError, OSError) as ex: print('approvals.py: %s' % ex, file=sys.stderr); sys.exit(2)
