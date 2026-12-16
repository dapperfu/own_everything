"""board_pdf.py - the board's assembly PDF of a revision, one per kit variant (Assembly > Download assembly PDF on a revision's page).

(12 Dec: the Download assembly PDF did not download, even opened in a new tab. Measured: a variant is built in 91 to 100 s, synchronously,
and the page showed nothing meanwhile.)
  - A ready PDF is served at once, from the dashboard itself (no CAD process starts for it).
  - Otherwise board_draft.py builds it in the background: one build at a time on this Mac, niced, its progress (the pages drawn out of the
    pages expected) in a status file next to it. The page asks with 'Prefer: respond-async' and gets 202 and that status until it is ready.
  - A browser that opens the link itself (a new tab) gets a small page that shows the progress and downloads the PDF when it is ready.
  - Any other client (a script, curl) waits for it, as before, up to LIMIT seconds.
  - After a code change (the PDF's own code, PDF_CODE) or a design change (a new board revision) the dashboard that keeps the real data
    prepares every variant of the newest revision in the background, one after the other, so a click finds it ready. A scratch dashboard
    (BOARD_WORK_DATA set: the checks, the lanes) does not, unless BOARD_PDF_PREPARE=on; BOARD_PDF_PREPARE=off stops it anywhere.
  - Once the newest revision's four PDFs of the current code are ready, the folders of PDFs made by older code are removed (they are never
    served again: a PDF is looked for under the current code's stamp only; about 45 MB a revision).
  - A project's own assembly PDF (guide_jobs.py) opened in a tab gets the same waiting page, and every saved PDF takes the link's &name."""
import fcntl
import hashlib
import html
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import projects as P
import cad_history as CAD

WORK = Path(__file__).resolve().parent
PAGE = WORK.parent / 'page'
VARIANTS = ('mine-frame', 'mine-plain', 'public-frame', 'public-plain')          # (the order the background prepares them: the page's default first)
PDF_CODE = (WORK / 'board_draft.py', PAGE / 'assembly_pdf.py', PAGE / 'assembly_story.py', PAGE / 'assembly_pose.py',
            PAGE / 'assembly_clearance.py', PAGE / 'wiring_guide.py')          # (what a PDF is drawn by: a change to any of them is a new PDF)
LIMIT = 900          # (s) how long a client that waits (not a browser page) is kept waiting: four builds queued on a busy Mac (130-146 s each, 12 Dec)
PREPARE_EVERY = 30          # (s) how often the background looks for a revision or code with no PDF yet
_LOCK, _HELD = threading.Lock(), threading.Lock()
_RUNNING = {}          # (revision, variant) -> the build this dashboard started (polled: it is reaped when it ends)
_WATCH = {'started': False}


class _Starting:
    """a build ensure() is starting: running, as status() asks it, until its process takes its place"""
    @staticmethod
    def poll():
        return None


_STARTING = _Starting()


def stamp(paths=PDF_CODE):
    return hashlib.sha256(b''.join(Path(p).read_bytes() for p in paths)).hexdigest()[:16]


def root():
    return P.ROOT / 'guides' / P.BOARD


def paths(revision, variant):
    """(folder, pdf, status file, lock file) of one revision's variant with the current code"""
    if variant not in VARIANTS:
        raise ValueError('Unknown kit variant.')
    folder = root() / str(int(revision)) / stamp()
    pdf = folder / (variant + '.pdf')
    return folder, pdf, pdf.with_name(pdf.name + '.status.json'), pdf.with_name(pdf.name + '.lock')


def complete(pdf):
    """a whole PDF: its header and its end-of-file mark (a build writes a temporary file and moves it in only when it is done)"""
    try:
        with pdf.open('rb') as f:
            if f.read(5) != b'%PDF-':
                return False
            f.seek(max(0, pdf.stat().st_size - 1024))
            return b'%%EOF' in f.read()
    except OSError:
        return False


def held(lock):
    """True while a build holds this variant's lock (board_draft.py takes it for the whole build). One test at a time in this dashboard: two
    threads testing together would each see the other's test as a build."""
    if not lock.exists():
        return False
    with _HELD, lock.open('a') as f:
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return True
        fcntl.flock(f, fcntl.LOCK_UN)
        return False


def read(state_file):
    try:
        saved = json.loads(state_file.read_text())
        return saved if isinstance(saved, dict) else {}
    except (OSError, ValueError):
        return {}


def write(state_file, data):
    state_file.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile('w', dir=state_file.parent, delete=False, suffix='.tmp') as out:
        json.dump(data, out)
        temp = Path(out.name)
    temp.replace(state_file)


def expected_seconds(variant):
    """how long a build of this variant took last time (board_draft.py keeps it), else the 12 Dec measurement: 91 to 100 s"""
    try:
        return float(json.loads((root() / 'pdf-stats.json').read_text())[variant]['seconds'])
    except (OSError, ValueError, KeyError, TypeError):
        return 100.0


def status(revision, variant):
    """{state: ready | queued | building | failed | idle, progress 0..1 (the pages drawn of those expected), phase, page, pages,
    elapsed and expected (s, the build itself), error}"""
    _, pdf, state_file, lock = paths(revision, variant)
    base = dict(revision=int(revision), variant=variant)
    if complete(pdf):
        return dict(base, state='ready', progress=1.0, bytes=pdf.stat().st_size)
    saved = read(state_file)
    mine = _RUNNING.get((int(revision), variant))
    running = mine is not None and mine.poll() is None
    if mine is not None and not running:
        _RUNNING.pop((int(revision), variant), None)          # (reaped)
    if running or held(lock):          # (a build of ours, or any build that holds the lock: one started before a restart. Never a pid alone: a copied
                                       #  data folder's status names another dashboard's build)
        state = saved.get('state') if saved.get('state') in ('queued', 'building') else 'queued'
        out = dict(base, state=state, progress=round(float(saved.get('progress') or 0), 3), phase=saved.get('phase') or 'Waiting for its turn',
                   expected=round(expected_seconds(variant)), elapsed=round(time.time() - saved['began']) if state == 'building' and saved.get('began') else 0)
        for k in ('page', 'pages'):
            if saved.get(k):
                out[k] = saved[k]
        return out
    if saved.get('state') == 'failed':
        return dict(base, state='failed', progress=0, error=saved.get('error') or 'The assembly PDF could not be made.')
    if saved.get('state') in ('queued', 'building'):
        return dict(base, state='failed', progress=0, stopped=True, error='The PDF build stopped before it finished.')
    return dict(base, state='idle', progress=0)


def ensure(revision, variant, why='download'):
    """the variant's status, after starting its build when it is neither ready nor on its way (a failed one is started again)"""
    with _LOCK:
        now = status(revision, variant)
        if now['state'] in ('ready', 'queued', 'building'):
            return now
        folder, pdf, state_file, _ = paths(revision, variant)
        key = (int(revision), variant)
        # (12 Dec, the lane's checker: the state said 'queued' before Popen returned and the build was in _RUNNING, so a status() in that window, from
        # another request's thread or the background, found no build of ours and no lock and answered 'failed') the build is ours from before its
        # state says so: a placeholder that is running until its process takes its place, removed if it cannot start
        _RUNNING[key] = _STARTING
        try:
            folder.mkdir(parents=True, exist_ok=True)
            write(state_file, dict(state='queued', progress=0, phase='Waiting for its turn', why=why, spawned=time.time(), updated=time.time()))
            log = pdf.with_name(pdf.name + '.log').open('ab')
            try:
                proc = subprocess.Popen(['/usr/bin/nice', '-n', '10', CAD.cad_python(), str(WORK / 'board_draft.py'), str(int(revision)), 'pdf', variant],
                                        cwd=str(WORK), env=dict(os.environ, BOARD_DRAFT_STATUS=str(state_file)), stdin=subprocess.DEVNULL,
                                        stdout=log, stderr=log, start_new_session=True)
                import closing          # (15 Dec) it ends when the builder closes; the next start makes it again once ('stopped before it finished')
                closing.own(proc, 'pdf', P.BOARD)
            finally:
                log.close()
        except BaseException:
            _RUNNING.pop(key, None)
            try:
                write(state_file, dict(state='failed', error='The PDF build could not be started.', updated=time.time()))
            except OSError:
                pass
            raise
        _RUNNING[key] = proc
        return status(revision, variant)


def head():
    with P.database() as db:
        return db.execute('SELECT max(id) FROM cad_revision WHERE project=?', (P.BOARD,)).fetchone()[0]


def prepare_once():
    """one step of the background: the newest revision's variants with no PDF of the current code, the next one started when none is on its
    way (a click's own build goes first: it waits for at most the one build running). A failed variant is left for a click to retry; one that
    stopped (the Mac slept or restarted) is started again once."""
    revision = head()
    if not revision:
        return None
    states = [status(revision, v) for v in VARIANTS]
    if all(s['state'] == 'ready' for s in states) and _WATCH.get('pruned') != stamp():
        _WATCH['pruned'] = stamp()
        prune()
        return None
    if any(s['state'] in ('queued', 'building') for s in states):
        return None
    for v, s in zip(VARIANTS, states):
        again = s.get('stopped') and (revision, v, stamp()) not in _WATCH.setdefault('again', set())
        if s['state'] == 'idle' or again:
            if again:
                _WATCH['again'].add((revision, v, stamp()))
            return ensure(revision, v, why='prepare')
    return None


def prune(base=None, keep=None):
    """remove the folders of PDFs made by older code: <guides>/<revision>/<stamp>/ whose stamp is not the current one and that hold a variant's
    PDF, status or lock (never a revision guide page's folder, never one whose build still holds its lock). Returns the folders removed."""
    base, keep, gone = Path(base or root()), keep or stamp(), []
    for rev in (base.iterdir() if base.is_dir() else ()):
        if not (rev.is_dir() and rev.name.isdigit()):
            continue
        for folder in rev.iterdir():
            if not (folder.is_dir() and re.fullmatch(r'[0-9a-f]{16}', folder.name)) or folder.name == keep or (folder / 'guide.html').exists():
                continue
            if not any((folder / (v + ext)).exists() for v in VARIANTS for ext in ('.pdf', '.pdf.status.json', '.pdf.lock')):
                continue
            if any(held(folder / (v + '.pdf.lock')) for v in VARIANTS):
                continue
            shutil.rmtree(folder, ignore_errors=True)
            gone.append(folder)
    return gone


def preparing():
    setting = (os.environ.get('BOARD_PDF_PREPARE') or 'auto').lower()
    return setting in ('on', '1', 'yes') or (setting == 'auto' and not os.environ.get('BOARD_WORK_DATA'))


def start_preparing():
    """the background preparation, once per dashboard (the first project request starts it)"""
    if _WATCH['started'] or not preparing():
        return
    with _LOCK:
        if _WATCH['started']:
            return
        _WATCH['started'] = True

    def loop():
        while True:
            try:
                prepare_once()
            except Exception:          # (a database or disk error now: the next round tries again)
                pass
            time.sleep(PREPARE_EVERY)
    threading.Thread(target=loop, name='board-pdf', daemon=True).start()


def filename(revision, variant, wanted=None, fallback=None):
    """the saved file's name: the link's own (&name=, NEXT 5.4: 'Folding Board V9 Assembly - mine-frame - r789.pdf'), made safe (no folders, no
    control characters or quotes, at most 120 characters, ending .pdf), else the fallback (a project's: Assembly-r<rev>.pdf), else
    Board-assembly-r<rev>-<variant>.pdf"""
    name = ''.join(c for c in str(wanted or '') if c.isprintable() and c not in '/\\"<>:|?*').strip(' .')[:120].strip()
    if not name:
        return fallback or f'Board-assembly-r{int(revision)}-{variant}.pdf'
    return name if name.lower().endswith('.pdf') else name + '.pdf'


def disposition(name):
    """attachment with the name for every browser: an ASCII copy, and the exact name (RFC 6266 / 5987) for those that read it"""
    from urllib.parse import quote
    plain = ''.join(c if 32 <= ord(c) < 127 else '_' for c in name)
    return f'attachment; filename="{plain}"' + ('' if plain == name else f"; filename*=UTF-8''{quote(name, safe='')}")


def send(h, revision, variant, pdf, wanted=None):
    return h._send(200, pdf.read_bytes(), 'application/pdf', {'Content-Disposition': disposition(filename(revision, variant, wanted)),
                                                             'X-Content-Type-Options': 'nosniff'})


def wants_page(h):
    """a browser that opened the link itself to show it (a new tab, a typed address: Sec-Fetch-Dest document): it is shown the waiting page.
    A download link's own request (Sec-Fetch-Mode navigate but Sec-Fetch-Dest empty, no Accept) waits for the PDF instead: a page there
    would be saved as the PDF."""
    if 'respond-async' in (h.headers.get('Prefer') or '').lower():
        return False
    dest = (h.headers.get('Sec-Fetch-Dest') or '').lower()
    return dest == 'document' or (not dest and 'text/html' in (h.headers.get('Accept') or ''))


def route(h, db, query):
    """GET /p/folding-board/history/manual.pdf?rev=<r>&variant=<v>: the PDF (ready), else 202 and its status (Prefer: respond-async), the waiting
    page (a browser tab) or a wait (any other client). &status=1: only its status, JSON; with &request=1 (a click) or &retry=1 its build starts
    when it is not on its way. A page's own ask without them starts nothing: a scratch dashboard's checks never start a 100 s build by looking."""
    revision, _ = CAD.rev(db, P.BOARD, query.get('rev', [None])[0])
    variant = query.get('variant', ['mine-frame'])[0]
    wanted = query.get('name', [None])[0]
    _, pdf, _, _ = paths(revision, variant)
    if query.get('status') == ['1']:
        if query.get('request') == ['1'] or query.get('retry') == ['1']:
            return h._send(200, ensure(revision, variant))
        return h._send(200, status(revision, variant))
    if complete(pdf):
        return send(h, revision, variant, pdf, wanted)
    now = ensure(revision, variant)
    if 'respond-async' in (h.headers.get('Prefer') or '').lower():
        if now['state'] == 'ready':
            return send(h, revision, variant, pdf, wanted)
        return h._send(422 if now['state'] == 'failed' else 202, now, extra={'Retry-After': '2'})
    if wants_page(h):
        return waiting_page(h, revision, variant, wanted)
    deadline = time.monotonic() + LIMIT
    while time.monotonic() < deadline:
        if complete(pdf):
            return send(h, revision, variant, pdf, wanted)
        now = status(revision, variant)
        if now['state'] == 'failed':
            return h._send(422, now)
        if now['state'] == 'idle':
            ensure(revision, variant)
        time.sleep(1)
    return h._send(503, dict(status(revision, variant), error='The assembly PDF is still being made: try again in a minute.'), extra={'Retry-After': '30'})


PAGE_STYLE = """
@font-face{font-family:Gabarito;font-weight:800;src:url('/project-assets/Gabarito-800.ttf') format('truetype')}
@font-face{font-family:'JetBrains Mono';font-weight:300;src:url('/project-assets/JetBrainsMono-300.ttf') format('truetype')}
@font-face{font-family:'JetBrains Mono';font-weight:500;src:url('/project-assets/JetBrainsMono-500.ttf') format('truetype')}
:root{--bg:#fff;--ink:#121314;--muted:#5d6166;--line:#d8dadd;--bar:#121314}
:root[data-theme=dark]{--bg:#121314;--ink:#eceef0;--muted:#a3a7ad;--line:#33363a;--bar:#eceef0}
html,body{margin:0;background:var(--bg);color:var(--ink)}
body{font:300 13px/1.6 'JetBrains Mono',ui-monospace,Menlo,monospace;display:grid;place-items:center;min-height:100vh;padding:0 16px;box-sizing:border-box}
main{width:min(460px,100%)}
h1{font:800 15px/1.3 Gabarito,system-ui,sans-serif;letter-spacing:.1em;text-transform:uppercase;margin:0 0 6px}
p{margin:6px 0}b{font-weight:500}
.bar{height:6px;border:1px solid var(--line);border-radius:2px;margin:14px 0 6px;overflow:hidden}
.bar i{display:block;height:100%;width:0;background:var(--bar);transition:width .4s}
.muted{color:var(--muted)}a{color:inherit}
"""


def waiting_page(h, revision, variant, wanted=None, pid=None):
    """the page a browser tab gets while the PDF is made: its progress, then the PDF itself (an attachment: the tab stays on this page). pid: a
    project's own assembly PDF (guide_jobs.py; no kit variant, no page count)"""
    from urllib.parse import urlencode
    nonce = secrets.token_urlsafe(16)
    if pid:
        name = filename(revision, None, wanted, fallback='Assembly-r%d.pdf' % int(revision))
        status_url = f'/p/{pid}/history/manual.pdf?rev={int(revision)}&status=1'
        pdf_url = f'/p/{pid}/history/manual.pdf?' + urlencode(dict(rev=int(revision), **({'name': name} if wanted else {})))
    else:
        name = filename(revision, variant, wanted)
        status_url = f'/p/{P.BOARD}/history/manual.pdf?rev={int(revision)}&variant={variant}&status=1'
        pdf_url = f'/p/{P.BOARD}/history/manual.pdf?' + urlencode(dict(rev=int(revision), variant=variant, **({'name': name} if wanted else {})))
    queued = 'PDF queued…' if pid else 'PDF queued: another PDF is being made first…'          # (the board's PDFs are made one at a time; a project's waits for its worker)
    body = f"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Assembly PDF r{int(revision)}</title>
<script nonce="{nonce}">try{{if(localStorage.getItem('folding-board-theme')==='dark')document.documentElement.setAttribute('data-theme','dark')}}catch(e){{}}</script>
<style>{PAGE_STYLE}</style></head><body><main>
<h1>Assembly PDF</h1><p class="muted">{html.escape(name)}</p>
<div class="bar" role="progressbar" aria-label="Preparing the PDF" aria-valuemin="0" aria-valuemax="100" aria-valuenow="0"><i></i></div>
<p id="state" role="status">Preparing PDF…</p>
<p id="again" hidden><a href="{html.escape(pdf_url)}" download="{html.escape(name)}">Download the PDF</a></p>
</main><script nonce="{nonce}">
(function(){{
  var bar=document.querySelector('.bar'),fill=bar.querySelector('i'),state=document.getElementById('state'),again=document.getElementById('again'),n=0;
  function show(s){{
    var known=s.progress!=null,p=Math.max(0,Math.min(100,Math.round((s.progress||0)*100)));bar.setAttribute('aria-valuenow',p);fill.style.width=(known?p:Math.min(90,++n*3))+'%';
    state.textContent=s.state==='queued'?{json.dumps(queued)}:'Preparing PDF…'+(known?' '+p+' %':'')+(s.pages?' · page '+(s.page||0)+' of about '+s.pages:'');
  }}
  function tick(){{
    fetch({json.dumps(status_url)},{{cache:'no-store'}}).then(function(r){{return r.json();}}).then(function(s){{
      if(s.state==='ready'){{bar.setAttribute('aria-valuenow',100);fill.style.width='100%';state.textContent='Ready: the download starts.';again.hidden=false;location.replace({json.dumps(pdf_url)});return;}}
      if(s.state==='superseded'){{state.textContent='A newer revision replaced this one: open its PDF from the newest revision.';return;}}
      if(s.state==='failed'||s.state==='idle'){{state.textContent=s.error||'The PDF is not being made.';var a=again.querySelector('a');a.textContent='Try again';a.href={json.dumps(pdf_url + '&retry=1')};a.removeAttribute('download');again.hidden=false;return;}}
      show(s);setTimeout(tick,1500);
    }}).catch(function(){{state.textContent='The dashboard did not answer: trying again…';setTimeout(tick,3000);}});
  }}
  tick();
}})();
</script></body></html>"""
    return h._send(200, body, 'text/html', {
        'Content-Security-Policy': f"default-src 'none'; script-src 'nonce-{nonce}'; style-src 'unsafe-inline'; font-src 'self'; connect-src 'self'; "
                                   "frame-ancestors 'none'; base-uri 'none'; form-action 'none'",
        'X-Frame-Options': 'DENY', 'Referrer-Policy': 'no-referrer', 'X-Content-Type-Options': 'nosniff'})
