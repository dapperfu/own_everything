"""HTTP routes for the project library and project-scoped phone capture."""
import json
import hashlib
import hmac
import os
import tempfile
import re
import sqlite3
import subprocess
import time
import sys
from html import escape
from http.cookies import SimpleCookie
from pathlib import Path
from urllib.parse import parse_qs

import projects as P
import common as W
import project_chat
import project_queue
import cad_history as CAD

ASSETS = Path(__file__).resolve().parents[1] / 'page'
sys.path.insert(0, str(ASSETS))
from material_appearance import project_part_color
APPEARANCE_VERSION = hashlib.sha256((ASSETS / 'material_appearance.py').read_bytes()).hexdigest()
# (13 Dec) frame-ancestors 'self': the dashboard opens its own pages (the resolved records, a source) in a viewer over the page; with 'none' that viewer
# stayed empty (check_needs_inplace: the records drawn in the viewer). Other sites still cannot frame them.
# (13 Dec) blob: for the New project page's own preview of the photo or video it just took
PAGE_HEADERS = {'Content-Security-Policy': "default-src 'self'; img-src 'self' data: blob:; media-src 'self' blob:; object-src 'none'; frame-ancestors 'self'; base-uri 'none'; form-action 'self'",
                'X-Frame-Options': 'SAMEORIGIN', 'Referrer-Policy': 'no-referrer', 'X-Content-Type-Options': 'nosniff'}
STATIC = {'cura-profile.gif':'image/gif','dialogs.js':'application/javascript','dialogs.css':'text/css','settings.js':'application/javascript','settings.css':'text/css','compute.js':'application/javascript','compute.css':'text/css','project-brief.js':'application/javascript','project-brief.css':'text/css','workshop.js':'application/javascript','workshop.css':'text/css','machine-page.js':'application/javascript','slicing-panel.js':'application/javascript','component-progress.js':'application/javascript','measurements.js':'application/javascript','project-tools.js':'application/javascript','workbench8.css':'text/css', 'projects.css':'text/css', 'projects.js':'application/javascript', 'qr8.js':'application/javascript','questions.js':'application/javascript','questions.css':'text/css','turns.js':'application/javascript','turns.css':'text/css','logins.js':'application/javascript','app.js':'application/javascript',
          'new-project.js':'application/javascript','new-project.css':'text/css','restart.js':'application/javascript','ui-kit.js':'application/javascript'}
MAX_UPLOAD = 1024 ** 3
PROJECT_PATH = re.compile(r'^/p/(folding-board|[0-9a-f]{20})/(.*)$')
# (13 Dec) a phone installs the builder as an app (a PWA).
# The app's own files: the manifest (its name, /projects to start, standalone, white, the icons), the service worker (sw.js: it caches nothing) and
# the icons. No project data is in them, so they load without pairing: a browser fetches the manifest without cookies, and an app on a phone's home
# screen reads them before it is paired.
APP_FILES = {'/manifest.webmanifest': ('manifest.webmanifest', 'application/manifest+json'), '/sw.js': ('sw.js', 'application/javascript'),
             '/apple-touch-icon.png': ('apple-touch-icon.png', 'image/png'), '/icon-192.png': ('icon-192.png', 'image/png'),
             '/icon-512.png': ('icon-512.png', 'image/png'), '/icon-maskable-512.png': ('icon-maskable-512.png', 'image/png')}
_APP = json.loads((ASSETS / 'manifest.webmanifest').read_text())
# Every page a phone opens carries these (the Projects page; the board and a project's page as served; the pairing pages): the manifest, the bar's
# colour (white: app.js turns it dark with the page's own dark theme, never the system's) and what an iPhone's Add to Home Screen reads
APP_HEAD = ('<link rel="manifest" href="/manifest.webmanifest"><meta name="theme-color" content="%s"><meta name="apple-mobile-web-app-capable" content="yes">'
            '<meta name="apple-mobile-web-app-title" content="%s"><meta name="apple-mobile-web-app-status-bar-style" content="default">'
            '<link rel="apple-touch-icon" href="/apple-touch-icon.png">') % (escape(_APP['theme_color']), escape(_APP['short_name']))
APP_SCRIPT = '<script defer src="/project-assets/app.js"></script>'          # (the bar's colour with the dark theme; the service worker in a secure context)


def matches(path):
    return (path == '/workshop' or path.startswith('/workshop/') or path in ('/projects', '/projects/list', '/projects/archive', '/projects/delete', '/logins') or
            path.startswith(('/project-assets/', '/p/', '/logins/')) or path in APP_FILES)


def scoped_token(secret, pid):
    return hmac.new(secret.encode(), ('brief/' + pid).encode(), hashlib.sha256).hexdigest()


def body(h):
    if not 0 < int(h.headers.get('Content-Length', 0)) <= 100000:
        raise ValueError('Invalid request size.')
    data = h._json_body()
    if not isinstance(data, dict):
        raise ValueError('Expected a JSON object.')
    return data


def media_type(head):
    if head.startswith(b'\xff\xd8\xff'): return 'image/jpeg'
    if head.startswith(b'\x89PNG\r\n\x1a\n'): return 'image/png'
    if head.startswith((b'GIF87a', b'GIF89a')): return 'image/gif'
    if head[:4] == b'RIFF' and head[8:12] == b'WEBP': return 'image/webp'
    if head.startswith(b'\x1aE\xdf\xa3') and b'webm' in head: return 'video/webm'
    if head[4:8] == b'ftyp':
        brands = [head[8:12]] + [head[i:i+4] for i in range(16, min(int.from_bytes(head[:4], 'big'), len(head)), 4)]
        if any(b in brands for b in (b'avif', b'avis')): return 'image/avif'
        if any(b in brands for b in (b'heic', b'heix', b'mif1', b'msf1', b'hevc', b'hevx')): return 'image/heic'
        if b'qt  ' in brands: return 'video/quicktime'
        if any(b in brands for b in (b'isom', b'iso2', b'iso5', b'iso6', b'mp41', b'mp42', b'avc1', b'M4V ', b'3gp4', b'3gp5', b'dash')): return 'video/mp4'
    raise ValueError('Choose a JPEG, PNG, GIF, WebP, HEIC, AVIF, MP4, MOV or WebM file.')


def upload(h, db, pid, query, files=False):
    """a picture or video of the project (kind 'media'); files: any other file too (kind 'file', 13 Dec: the New project page's attachments)"""
    size = int(h.headers.get('Content-Length') or 0)
    if not 0 < size <= MAX_UPLOAD:
        h.close_connection = True
        return h._send(413, {'error':'Choose a file up to 1 GiB.'})
    name = P.clean(query.get('name', ['Capture'])[0], 255, 'a filename')
    remaining = size
    head = h.rfile.read(min(512, remaining))
    kind = 'media'
    try:
        mime = media_type(head)
    except ValueError:
        if not files: raise
        import mimetypes
        kind, mime = 'file', ('application/pdf' if head.startswith(b'%PDF-') else mimetypes.guess_type(name)[0] or 'application/octet-stream')
    eid = P.uid()
    file = P.ROOT / 'media' / eid
    try:
        with file.open('xb') as out:
            out.write(head)
            remaining -= len(head)
            while remaining:
                chunk = h.rfile.read(min(1024 * 1024, remaining))
                if not chunk:
                    raise ValueError('Upload interrupted.')
                out.write(chunk)
                remaining -= len(chunk)
        if mime == 'image/heic':
            # Keep the camera original. Desktop browsers can display the JPEG copy.
            preview = file.with_suffix('.jpg')
            try:
                subprocess.run(['/usr/bin/sips', '-s', 'format', 'jpeg', '-Z', '1800', str(file), '--out', str(preview)],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30, check=True)
            except (OSError, subprocess.SubprocessError):
                preview.unlink(missing_ok=True)
        P.entry(db, pid, eid, kind, name, mime, size)
        db.commit()
    except BaseException:
        file.unlink(missing_ok=True)
        file.with_suffix('.jpg').unlink(missing_ok=True)
        raise
    return h._send(201, {'id':eid})


MEDIA_EXTENSIONS = {
    'image/jpeg':'.jpg', 'image/png':'.png', 'image/gif':'.gif', 'image/webp':'.webp',
    'image/avif':'.avif', 'image/heic':'.heic', 'video/mp4':'.mp4',
    'video/quicktime':'.mov', 'video/webm':'.webm',
}


def message_assets(payload, text_limit, pid=P.BOARD):
    """Resolve uploaded project IDs locally. Give the agent the original and a bounded visual preview."""
    attachments = payload.get('attachments', [])
    if not isinstance(attachments, list) or len(attachments) > 4:
        raise ValueError('Choose up to four attachments.')
    text = str(payload.get('text') or '').strip()
    if not attachments:
        return text[:text_limit], []
    lines, pictures = [], []
    with P.database() as db:
        for item in attachments:
            if not isinstance(item, dict) or not re.fullmatch(r'[0-9a-f]{20}', str(item.get('id', ''))):
                raise ValueError('Invalid attachment.')
            eid = item['id']
            row = db.execute("SELECT mime,content FROM entry WHERE id=? AND project=? AND kind='media'", (eid,pid)).fetchone()
            original = P.ROOT / 'media' / eid
            if row is None or not original.is_file():
                raise ValueError('Attachment unavailable. Select it again.')
            path = original.with_suffix('.original'+MEDIA_EXTENSIONS[row['mime']])
            try:
                os.link(original,path)
            except FileExistsError:
                pass
            preview = original.with_suffix('.console.png')
            if not preview.is_file():
                with tempfile.NamedTemporaryFile(dir=original.parent,suffix='.png',delete=False) as f:
                    temp=Path(f.name)
                try:
                    if item.get('preview'):
                        if not isinstance(item['preview'],str) or len(item['preview'])>12*1024**2:raise ValueError('Invalid attachment preview.')
                        P.W._save_png(item['preview'],str(temp))
                    elif row['mime'].startswith('image/'):
                        subprocess.run(['/usr/bin/sips','-s','format','png','-Z','1100',str(path),'--out',str(temp)],capture_output=True,timeout=20)
                    if temp.stat().st_size and temp.stat().st_size<=9*1024**2:
                        with temp.open('rb') as f:valid=f.read(8)==bytes.fromhex('89504e470d0a1a0a')
                        if valid:temp.replace(preview)
                except (OSError,subprocess.TimeoutExpired):
                    pass
                finally:temp.unlink(missing_ok=True)
            label=' '.join(row['content'].split())[:160]
            lines.append(f"Attachment [{eid}] {label} ({row['mime']})\nOriginal file: {path}")
            if preview.is_file():
                pictures.append(str(preview))
                lines.append('Visual preview: '+str(preview))
    suffix='\n\n'+'\n'.join(lines)
    return (text or 'See the attached reference.')[:max(0,text_limit-len(suffix))]+suffix,pictures


def media(h, db, pid, eid, preview=False):
    row = db.execute("SELECT mime,size,kind,content FROM entry WHERE id=? AND project=? AND kind IN ('media','file','frame')", (eid,pid)).fetchone()
    if row is None:
        raise LookupError('File not found.')
    if row['kind'] == 'file':          # (an attachment that is not a picture or a video: saved under its own name, never shown in the page)
        from urllib.parse import quote
        h.send_response(200)
        for key, val in {'Content-Type':row['mime'], 'Content-Length':str(row['size']), 'Cache-Control':'private, no-store', 'X-Content-Type-Options':'nosniff',
                         'Content-Disposition':"attachment; filename*=UTF-8''" + quote(row['content'], safe='')}.items():
            h.send_header(key, val)
        h.end_headers()
        with (P.ROOT / 'media' / eid).open('rb') as src:
            while chunk := src.read(1024 * 1024):
                h.wfile.write(chunk)
        return
    file = P.ROOT / 'media' / eid
    mime, size = row['mime'], row['size']
    if preview and mime == 'image/heic' and file.with_suffix('.jpg').is_file():
        file = file.with_suffix('.jpg')
        mime, size = 'image/jpeg', file.stat().st_size
    start, end = 0, size-1
    requested = h.headers.get('Range')
    if requested:
        m = re.fullmatch(r'bytes=(\d{0,18})-(\d{0,18})', requested)
        if m and any(m.groups()):
            left, right = m.groups()
            start = int(left) if left else max(0, size-int(right))
            end = min(int(right), size-1) if left and right else size-1
        else:
            start = size
        if start > end:
            return h._send(416, b'', row['mime'], {'Content-Range':f'bytes */{size}'})
    with file.open('rb') as src:
        h.send_response(206 if requested else 200)
        for key, val in {'Content-Type':mime, 'Content-Length':str(end-start+1), 'Accept-Ranges':'bytes',
                         'Cache-Control':'private, no-store', 'X-Content-Type-Options':'nosniff',
                         'Content-Security-Policy':"default-src 'none'; sandbox"}.items():
            h.send_header(key, val)
        if requested:
            h.send_header('Content-Range', f'bytes {start}-{end}/{size}')
        h.end_headers()
        src.seek(start)
        count = end-start+1
        while count:
            chunk = src.read(min(count, 1024*1024))
            if not chunk: break
            h.wfile.write(chunk)
            count -= len(chunk)


def page(h, token='', scope='', board=''):
    # (13 Dec) board: the dashboard's own token, on the Projects page only (its DEVICES panel pairs and removes devices: /api/devices/*); the installable
    # app's tags at the end of its head (added here, not a slot in the file: a server not restarted after a merge would show a slot it does not fill)
    # (13 Dec) read through page_sources, as its scripts are: a server not restarted after a merge served the new projects.html with its old
    # projects.js, and the page threw 'Cannot read properties of null (reading addEventListener)'
    import page_sources
    html = page_sources.read_text('projects.html').replace('{{TOKEN}}', token).replace('{{SCOPE}}', scope).replace('{{BOARD_TOKEN}}', board).replace('</head>', APP_HEAD + APP_SCRIPT + '</head>', 1)
    return h._send(200, html, 'text/html', PAGE_HEADERS)


def dispatch(h, url, secret, lan):
    """The parent Handler has validated Host and Origin before dispatch."""
    try:
        import board_pdf
        board_pdf.start_preparing()          # (12 Dec) once: the board's assembly PDFs are made in the background after a code or design change
    except Exception:          # (never in the way of a request)
        pass
    try:
        return route(h, url, secret, lan)
    except P.Conflict as exc:          # (16 Dec) with what the refusal names for the page to ask about (a material a new one would replace)
        return h._send(409, {**(getattr(exc, 'answer', None) or {}), 'error':str(exc)})
    except LookupError as exc:
        return h._send(404, {'error':str(exc)})
    except (BrokenPipeError, ConnectionResetError):
        return
    except subprocess.TimeoutExpired:
        return h._send(503, {'error':'CAD generation timed out. The current revision is safe.'})
    except (OSError, sqlite3.Error):
        return h._send(503, {'error':'Project storage is unavailable. Try again after checking the Mac’s disk space.'})
    except (ValueError, OverflowError) as exc:
        return h._send(400, {'error':str(exc)})


def workspace(pid):
    """(13 Dec: the board is a project like any other, at its own project path) a project's page, the board's too"""
    return f'/p/{pid}/'


def model_preview(h, db, pid, query):
    wanted = query.get('rev', [None])[0]
    if wanted is None:
        row = db.execute('SELECT max(id) FROM cad_revision WHERE project=?', (pid,)).fetchone()
    else:
        row = db.execute('SELECT id FROM cad_revision WHERE project=? AND id=?', (pid, wanted)).fetchone()
    if not row or not row[0]:
        if pid == P.BOARD and wanted is None:
            image = ASSETS.parent / 'out/views/looks_ride.png'
            if image.is_file():
                return h._send(200, image.read_bytes(), 'image/png', PAGE_HEADERS)
        raise LookupError('This project has no CAD preview for that revision.')
    revision = row[0]
    cache = P.ROOT / 'workspaces' / pid / 'previews'
    cache.mkdir(parents=True, exist_ok=True)
    file = cache / f'{revision}-{P.preview_stamp(pid, revision)}.png'
    with P.guide_lock(file):
        if not file.is_file():
            with tempfile.NamedTemporaryFile(dir=cache, suffix='.png', delete=False) as out:
                temp = Path(out.name)
            try:
                worker = Path(__file__).with_name('project_preview.py')
                result = subprocess.run([CAD.cad_python(), str(worker), pid, str(revision), str(temp)],
                                        capture_output=True, timeout=120)
                if result.returncode:
                    if b'LookupError: This revision has no visible solids.' in result.stderr:
                        raise LookupError('This revision has no visible solids.')
                    return h._send(503, {'error':'The CAD preview could not be rendered.'})
                temp.replace(file)
            finally:
                temp.unlink(missing_ok=True)
    return h._send(200, file.read_bytes(), 'image/png', PAGE_HEADERS, cache='private, max-age=3600' if wanted and query.get('v') == [P.preview_stamp(pid, revision)] else 'no-store')


def design_available(db, pid):
    return (pid == P.BOARD or P.model_path(pid).is_file() or
            db.execute('SELECT 1 FROM cad_revision WHERE project=? LIMIT 1', (pid,)).fetchone() is not None)


def live_appearance(h, db, pid, query):
    """Serve only swatches belonging to the open model, independently of its meshes."""
    from dashboard_document import exported_appearance
    revision = query.get('rev', [None])[0]
    if revision is None:
        if pid != P.BOARD:
            raise ValueError('Specify the open revision.')
        path = h.dashboard_file()
        info = path.stat()
        palette = exported_appearance(path, (info.st_ino, info.st_mtime_ns, info.st_size))
        if (not palette or palette['project'] != pid or query.get('design') != [palette['design']]
                or query.get('signature', [''])[0] != (palette['signature'] or '')):
            return h._send(204, b'')
        stamp = (pid, info.st_ino, info.st_mtime_ns, info.st_size)
    else:
        rid = int(revision)
        if rid < 0:
            raise ValueError('Invalid CAD revision.')
        file = CAD.review_folder(pid, rid) / 'appearance.json'
        info = file.stat() if file.is_file() else None
        stamp = (pid, rid, info and (info.st_ino, info.st_mtime_ns, info.st_size), APPEARANCE_VERSION)
    tag = '"' + hashlib.sha256(repr(stamp).encode()).hexdigest() + '"'
    if h.headers.get('If-None-Match') == tag:
        h.send_response(304)
        h.send_header('ETag', tag)
        h.send_header('Cache-Control', 'private, no-cache')
        h.end_headers()
        return
    if revision is not None:
        rid, doc = CAD.rev(db, pid, rid)
        styles = json.loads(file.read_bytes()) if info else {}
        colors = {key:project_part_color(part, styles.get(key, part)) for key, part in doc['parts'].items()}
        palette = dict(project=pid, revision=rid, design=f'r{rid}', signature=None, colors=colors)
    return h._send(200, palette, extra={'ETag':tag}, cache='private, no-cache')


def project_view(h, db, pid, query, token):
    revision,doc = CAD.rev(db, pid, query.get('rev', [None])[0])
    pose = query.get('pose', ['riding'])[0]
    if pose not in CAD.design_review(pid, revision, doc)['poses']:
        raise ValueError('This revision has no requested position.')
    worker = subprocess.run([CAD.cad_python(), str(Path(__file__).with_name('project_view.py')),
                             pid, str(revision), pose], capture_output=True, timeout=90)
    if worker.returncode:
        raise ValueError('Could not render the saved project CAD. ' + worker.stderr.decode(errors='replace').strip().split('\n')[-1][:250])
    path = Path(worker.stdout.decode().strip().split('\n')[-1])
    if query.get('format') == ['scene']:
        return h._send(200, path.read_bytes(), 'application/json')
    from dashboard_document import open_document
    payload = json.loads(path.read_bytes())
    return h.dashboard(open_document(h.dashboard_file(), payload), 'project-token', token)



EXPORTS = {'history/export.step': 'application/step', 'history/export.stl': 'model/stl', 'history/export.3mf': 'model/3mf',
           'history/export.glb': 'model/gltf-binary'}


def export_file(h, pid, rid, action, query):
    """A revision's whole model (or one part with &part=) as STEP, STL, 3MF or GLB, with &quality=fine for a finer mesh:
    made by project_export.py in the CAD Python, once per revision and request, and sent in pieces (a model can be large)."""
    proc = subprocess.run([CAD.cad_python(), str(Path(__file__).with_name('project_export.py')), pid, str(rid), action.rsplit('.', 1)[1],
                           query.get('part', [''])[0], query.get('quality', ['standard'])[0]], capture_output=True, timeout=900)
    if proc.returncode:
        raise ValueError(proc.stderr.decode(errors='replace').strip().split('\n')[-1][:350])
    path = Path(proc.stdout.decode().strip().split('\n')[-1])
    h.send_response(200)
    for key, val in {'Content-Type': EXPORTS[action], 'Content-Length': str(path.stat().st_size), 'Cache-Control': 'private, no-store',
                     'X-Content-Type-Options': 'nosniff', 'Content-Disposition': f'attachment; filename="{path.name}"'}.items():
        h.send_header(key, val)
    h.end_headers()
    with path.open('rb') as src:
        while chunk := src.read(1024 * 1024):
            h.wfile.write(chunk)


def drawing_attachment(pdf, kind):
    """(name, bytes) of the STEP or DXF embedded in a drawing package; a laser profile DXF before a base profile or a pad sketch."""
    from project_inspection import poppler
    listed = poppler('pdfdetach', '-list', pdf).decode(errors='replace').splitlines()
    entries = [(int(m[1]), m[2].strip()) for m in (re.match(r'\s*(\d+):\s*(.+)$', line) for line in listed) if m]
    found = sorted((e for e in entries if e[1].lower().endswith('.' + kind)),
                   key=lambda e: (0 if 'laser-cut' in e[1] else 1 if 'base-profile' in e[1] else 2, e[1]))
    if not found:
        raise LookupError('This component has no ' + kind.upper() + ' file: ' +
                          ('it is not a flat profile part.' if kind == 'dxf' else 'its drawing has no exact geometry.'))
    index, name = found[0]
    with tempfile.TemporaryDirectory() as folder:
        out = Path(folder) / ('attachment.' + kind)
        poppler('pdfdetach', '-save', index, '-o', out, pdf)
        return name, out.read_bytes()


def continue_after_answer(db, pid, answer):
    """Owner readings continue the design: once the generator has worked on this project and the owner has answered every open
    measurement, one follow-up turn takes the batch. A turn still waiting in the queue gets the new readings instead (its pinned
    brief moves to the current inputs), and no second turn is queued."""
    last = db.execute('SELECT max(created) FROM project_message WHERE project=?', (pid,)).fetchone()[0]
    if last is None:
        return False
    queued = [row[0] for row in db.execute("SELECT id FROM project_message WHERE project=? AND state='queued'", (pid,))]
    if queued:
        # A turn that has not started yet takes the new reading: move its pinned brief to the current owner inputs.
        import project_brief
        version = project_brief.snapshot(db, pid)['version']
        db.executemany('UPDATE brief_turn SET version=? WHERE project=? AND message=?', [(version, pid, mid) for mid in queued])
        db.commit()
        return False
    if db.execute('''SELECT 1 FROM question WHERE project=? AND value IS NULL AND id NOT IN
                     (SELECT question FROM ask_item WHERE project=? AND question IS NOT NULL) LIMIT 1''', (pid, pid)).fetchone():
        return False          # (more readings to come: one turn for the whole batch; a card of a question batch follows its batch's deadline)
    q = db.execute('SELECT title,value,answer_unit,revision FROM question WHERE project=? AND id=?', (pid, answer.get('id'))).fetchone()
    if not q or q['value'] is None:
        return False
    import project_measurements as quantities
    answered = db.execute("""SELECT q.title,q.value,q.answer_unit FROM question q WHERE q.project=? AND q.value IS NOT NULL AND
        EXISTS (SELECT 1 FROM brief_input b WHERE b.project=q.project AND b.kind='measurement' AND b.source LIKE 'measurement:'||q.id||':%' AND b.created>?)
        ORDER BY q.created""", (pid, last)).fetchall()
    readings = '; '.join(f"{r['title']} = {quantities.display(r['value'], r['answer_unit'])}" for r in answered) or \
        f"{q['title']} = {quantities.display(q['value'], q['answer_unit'])}"
    text = (f'Measurements answered: {readings}. '
            'Replace the matching ASSUMED values with these readings, recheck everything that depends on them and update the design.')
    project_queue.enqueue(db, pid, text, f"answer-{answer.get('id')}-{q['revision']}")
    db.commit()
    return True


def readings_before_skip(db, pid):
    """(16 Dec) the owner skipped, or answered in words, a measurement card asked outside a batch: when it was the last one waiting, the readings
    given since the last turn go to the agent as one follow-up (continue_after_answer), as the last reading would have sent them"""
    last = db.execute('SELECT max(created) FROM project_message WHERE project=?', (pid,)).fetchone()[0]
    if last is None:
        return False
    row = db.execute("""SELECT q.id FROM question q JOIN brief_input b ON b.project=q.project AND b.kind='measurement' AND b.source LIKE 'measurement:'||q.id||':%'
                        WHERE q.project=? AND q.value IS NOT NULL AND b.created>? ORDER BY b.created DESC LIMIT 1""", (pid, last)).fetchone()
    return bool(row) and continue_after_answer(db, pid, {'id': row['id']})


def route(h, url, secret, lan):
    path = url.path
    post = h.command == 'POST'
    writing = h.command in ('POST', 'PATCH')
    if path in APP_FILES:          # (13 Dec) the installable app's files: anyone who reaches this Mac by one of its names, paired or not
        if h.command != 'GET': return h._send(405, {'error':'Method unavailable.'})
        import page_sources
        name, kind = APP_FILES[path]
        return h._send(200, page_sources.read_bytes(name), kind, {'X-Content-Type-Options':'nosniff'})
    if path.startswith('/project-assets/') and not post:
        name = path.split('/')[-1]
        if name in ('Gabarito-800.ttf', 'JetBrainsMono-300.ttf', 'JetBrainsMono-500.ttf'):
            font = ASSETS.parents[1] / 'v7' / 'study' / 'fonts' / name
            return h._send(200, font.read_bytes(), 'font/ttf', PAGE_HEADERS, cache='public, max-age=86400')
        if name in STATIC:          # (13 Dec) as the server serves its page sources: while its code is stale, those it started with (page_sources)
            import page_sources
            return h._send(200, page_sources.read_bytes(name), STATIC[name], PAGE_HEADERS)
    if path == '/workshop' or path.startswith('/workshop/'):
        import workshop_http
        return workshop_http.settings(h,url,secret)
    if path == '/logins' or path.startswith('/logins/'):          # (12 Dec) Settings, LOGINS: supplier logins in the system keychain (logins.py)
        import logins
        return logins.http(h,url,secret)
    full = h._device()
    if path == '/projects/list' and not post:
        if not full: return h._notpaired()
        with P.database() as db:
            rows=P.projects(db)
            if not h.dashboard_file().is_file():
                # Keep any workshop records the owner supplied, hide only the blank example seed.
                saved=db.execute("""SELECT 1 FROM entry WHERE project=? AND id<>'board-brief'
                    UNION ALL SELECT 1 FROM question WHERE project=?
                    UNION ALL SELECT 1 FROM project_message WHERE project=?
                    UNION ALL SELECT 1 FROM brief_input WHERE project=? LIMIT 1""",(P.BOARD,)*4).fetchone()
                if not saved:rows=[row for row in rows if row['id']!=P.BOARD or row['revision']]
            return h._send(200,rows)
    if path == '/projects':
        if not full: return h._notpaired()
        if not post: return page(h, scoped_token(secret, 'library'), 'library', secret)
    if path == '/projects/archive':          # (12 Dec) the Projects page hides a project, or restores it (projects.archive)
        if not full: return h._notpaired()
        if not post: return h._send(405, {'error':'Method unavailable.'})
        if not hmac.compare_digest(scoped_token(secret, 'library').encode(), h.headers.get('X-Project-Token','').encode()):
            return h._send(403, {'error':'Reconnect this project and retry.','code':'stale_project_token'})
        request = body(h)
        with P.database() as db:
            return h._send(200, P.archive(db, P.clean(request.get('id'), 40, 'a project'), request.get('archived')))
    if path == '/projects/delete':          # (13 Dec: projects can be deleted) an archived project, never the board (projects.delete)
        if not full: return h._notpaired()
        if not post: return h._send(405, {'error':'Method unavailable.'})
        if not hmac.compare_digest(scoped_token(secret, 'library').encode(), h.headers.get('X-Project-Token','').encode()):
            return h._send(403, {'error':'Reconnect this project and retry.','code':'stale_project_token'})
        request = body(h)
        with P.database() as db:
            return h._send(200, P.delete(db, P.clean(request.get('id'), 40, 'a project')))
    match = PROJECT_PATH.fullmatch(path)
    if not match and path != '/projects':
        return h._send(404, {'error':'Unknown project route.'})
    pid, action = match.groups() if match else ('library', '')
    action=action.rstrip('/')
    query = parse_qs(url.query)
    if pid == P.BOARD and not action and not post and full:          # (13 Dec) the board's page at its project path, as every project's (serve.Handler.board)
        return h.board()
    with P.database() as db:
        if action == 'connect':
            if not post: return page(h, scope='connect')
            if h.headers.get('Origin') is None or h.headers.get('X-Project-Connect') != '1':
                return h._send(403, {'error':'Open the phone link from its QR code.'})
            code = P.clean(body(h).get('code'), 100, 'the pairing code')
            existing=SimpleCookie()
            existing.load(h.headers.get('Cookie',''))
            cookie=existing.get('project_phone')
            if cookie and P.authorized(db,pid,cookie.value,'workspace'):
                return h._send(200,{'next':workspace(pid)})
            key = P.redeem(db, pid, code)
            db.commit()
            opened=P.authorized(db,pid,key,'workspace')
            return h._send(200, {'next':workspace(pid) if opened else f'/p/{pid}/'}, extra={'Set-Cookie': f'project_phone={key}; Path=/p/{pid}/; Max-Age=2592000; HttpOnly; SameSite=Strict'})
        can_design=bool(full)
        if not full:
            jar = SimpleCookie()
            jar.load(h.headers.get('Cookie',''))
            cookie = jar.get('project_phone')
            key=cookie.value if cookie else ''
            can_design=P.authorized(db,pid,key,'workspace')
            if not can_design and not P.authorized(db, pid, key, 'phone'):
                return h._send(403, {'error':'Scan a fresh QR code from this project on the Mac.'})
        token = scoped_token(secret, pid)
        if writing and not hmac.compare_digest(token.encode(), h.headers.get('X-Project-Token','').encode()):
            return h._send(403, {'error':'Reconnect this project and retry.','code':'stale_project_token'})
        if path == '/projects':
            # (13 Dec) the New project page sends no name: the placeholder until the brief agent names it; its token for the uploads that follow
            request = body(h)
            pid = P.create(db, request.get('name'), request.get('provider', 'claude'))
            db.commit()
            return h._send(201, {'id':pid, 'token':scoped_token(secret, pid)})
        P.project(db, pid)
        if action in ('brief/record','brief/prepare'):
            if not can_design:return h._send(403,{'error':'Open the brief on a paired project device.'})
            import project_brief
            if action=='brief/record' and not writing:
                current=project_brief.view(db,pid,int(query['version'][0]) if 'version' in query else None)
                current['token']=token
                return h._send(200,current)
            if action=='brief/prepare' and post:
                request=body(h);version=request.get('version')
                current=project_brief.view(db,pid);db.commit()
                if type(version) is not int or not version or version!=current['current']:
                    return h._send(409,{'error':'The owner inputs changed. Open the latest brief.'})
                import brief_editor
                brief_editor.start(pid,version,P.project(db,pid)['generator'],request.get('retry') is True)
                return h._send(202,{'version':version})
            return h._send(405,{'error':'Method unavailable.'})
        if action in ('generator','chat'):
            if not can_design:
                return h._send(403, {'error':'Pair this device with the project workspace.'})
            if action == 'generator':
                if post:
                    choice = P.generator(body(h).get('provider'))
                    db.execute('UPDATE project SET generator=? WHERE id=?', (choice, pid))
                return h._send(200, {'provider':P.project(db,pid)['generator'], 'token':token})
        if action == 'appearance' and h.command == 'GET':
            if not can_design:
                return h._send(403, {'error':'Open this project on a paired design device.'})
            return live_appearance(h, db, pid, query)
        if action.startswith('work/') and pid != P.BOARD:
            if not can_design:
                return h._send(403, {'error':'Pair this device with the project workspace.'})
            from project_activity import dispatch as work
            return work(h, db, pid, action[5:], query)
        if h.command == 'PATCH':
            return h._send(405, {'error':'Method unavailable.'})
        if action == 'requirements':          # each requirement in numbers with the check that proves it, its result, margin and freshness (read only)
            if not can_design: return h._send(403,{'error':'Open this project on a paired design device.'})
            if post: return h._send(405,{'error':'Method unavailable.'})
            import project_requirements
            return h._send(200,project_requirements.table(db,pid,query.get('rev',[None])[0]))
        if action in ('manufacturing','bom') or action.startswith('manufacturing/'):
            if not can_design: return h._send(403,{'error':'Open this project on a paired design device.'})
            import workshop_http
            return workshop_http.project(h,db,pid,action,query,token,full)
        if action.startswith('history/wiring/') and not post:
            # (9 Dec) a revision's wiring solve files (reviews/<pid>/<rev>/wiring): only the schematic, cut list and carrier its result names
            if not can_design: return h._send(403, {'error':'Open this project on its design dashboard.'})
            import wiring_guide, workshop
            rid=None if pid==P.BOARD else CAD.rev(db,pid,query.get('rev',[None])[0])[0]
            folder=workshop.wiring_folder(pid,rid,query.get('kit',['mine'])[0]);name=action[len('history/wiring/'):]
            result=wiring_guide.load(folder) or {}
            if name not in set((result.get('files') or {}).values()) or '/' in name or name.startswith('.') or not (folder/name).is_file():
                return h._send(404,{'error':'This revision has no such wiring file.'})
            ext=Path(name).suffix.lower()
            kind={'.pdf':'application/pdf','.svg':'image/svg+xml','.csv':'text/csv','.stl':'model/stl'}.get(ext,'application/octet-stream')
            disposition='inline' if ext=='.pdf' else 'attachment'
            return h._send(200,(folder/name).read_bytes(),kind,{'Content-Disposition':f'{disposition}; filename="{Path(name).stem}{"-r"+str(rid) if rid else ""}{ext}"',
                                                                'X-Content-Type-Options':'nosniff','Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'"})
        if action in ('history','history/timeline','history/preview','history/scene','history/analysis','history/fit','history/stress','history/latest','history/state','history/component','history/change','history/move','history/import','history/assembly','history/guide','history/manual.pdf','history/drawing.pdf','history/drawing.step','history/drawing.dxf',*EXPORTS):
            if not can_design: return h._send(403, {'error':'Open this project on its design dashboard.'})
            if pid==P.BOARD:
                pending=CAD.import_board(db)
                db.commit()
            else: pending=False
            if action=='history/latest' and not post:
                if pid != P.BOARD and 'after' in query:
                    after = max(0, int(query['after'][0]))
                    current = db.execute('SELECT max(id) FROM cad_revision WHERE project=?', (pid,)).fetchone()[0] or 0
                    changes = db.execute('SELECT id,message FROM cad_revision WHERE project=? AND id>? ORDER BY id',
                                         (pid,after)).fetchall()
                    return h._send(200, {'revision':current,
                                         'history':[dict(change) for change in changes]})
                revision,doc=CAD.rev(db,pid)
                return h._send(200,{'revision':revision,'working':bool(doc.get('working'))})
            if action=='history' and not post:
                # (10 Dec, layout) the separate CAD history page is retired: the project page has the revision timeline (who, what, when,
                # restore), each component's own history and features with their edits, add component and the face loads. An old link
                # (a task, a bookmark, the Inspector's History) opens the project page at that timeline, on that component and feature.
                from urllib.parse import urlencode
                wanted = query.get('rev', [None])[0]
                if wanted is None and query.get('signature', [''])[0]:
                    import feature_timeline as timeline
                    try: wanted = timeline.history_state(db, pid, None, query.get('design', [''])[0], query['signature'][0])['revision']
                    except (LookupError, ValueError): wanted = None          # (a release no longer known: the current timeline)
                revision = CAD.rev(db, pid, wanted)[0] if wanted is not None else None
                part, feature = query.get('part', [''])[0], query.get('feature', [''])[0]
                place = dict(ws='drafter' if query.get('view') == ['drafter'] else 'design',
                             timeline='features' if feature else 'component' if part else 'project')
                place.update({k: v for k, v in (('part', part), ('feature', feature)) if v})
                if revision and pid == P.BOARD: place['trev'] = str(revision)
                pinned = f'?rev={revision}' if revision and pid != P.BOARD and 'rev' in query else ''
                return h._send(302, b'', 'text/plain', {'Location': workspace(pid) + pinned + '#' + urlencode(place)})
            if action=='history/state' and not post:
                state=CAD.brief(db,pid,query.get('rev',[None])[0]);state['pendingRelease']=pending
                if pid != P.BOARD:
                    state['review'] = CAD.design_review(pid, state['revision'], CAD.rev(db,pid,state['revision'])[1])
                return h._send(200,state)
            if action == 'history/scene' and not post and pid != P.BOARD:
                scene = CAD.project_scene(db, pid, query.get('rev', [None])[0], query.get('pose', ['riding'])[0])
                return h._send(200, scene, 'application/json', {'Content-Encoding': 'gzip'})
            if action in ('history/timeline','history/preview') and not post:
                import feature_timeline as timeline
                rid=query.get('rev',[None])[0];key=query.get('part',[''])[0]
                if action=='history/preview':
                    if rid is None:raise ValueError('A saved revision is required.')
                    path=timeline.preview(db,pid,rid,key,int(query.get('tip',['-1'])[0]))
                    return h._send(200,path.read_bytes(),'application/json',{'Content-Encoding':'gzip'})
                if key:
                    rid,_,c=timeline.component(db,pid,rid,key)
                    return h._send(200,dict(revision=rid,id=key,name=c['name'],features=timeline.markers(c),tip=c['tip']))
                return h._send(200,timeline.history_state(db,pid,rid,query.get('design',[''])[0],query.get('signature',[None])[0]))
            if action=='history/component' and not post:
                return h._send(200,CAD.detail(db,pid,query.get('id',[''])[0],query.get('rev',[None])[0]))
            if pid==P.BOARD and action=='history/manual.pdf' and not post:
                # (12 Dec: it did not download, even from a link opened in a new tab) a ready PDF at once; else it is made in
                # the background with its progress, a browser tab gets a page that waits and then downloads (board_pdf.py). The Assembly link
                # (review8.js pdfWatch) asks &status=1 (state, elapsed, expected; &request=1 on a click starts it, &retry=1 after a failure)
                # and loads &file=1 in a hidden frame when it is ready
                import board_pdf
                return board_pdf.route(h,db,query)
            if pid==P.BOARD and action=='history/guide' and not post:
                revision,doc=CAD.rev(db,pid,query.get('rev',[None])[0])
                proc=subprocess.run([CAD.cad_python(),str(Path(__file__).with_name('board_draft.py')),str(revision),'view'],
                                    capture_output=True,timeout=420)
                if proc.returncode:raise ValueError(proc.stderr.decode(errors='replace').strip().split('\n')[-1][:350])
                target=Path(proc.stdout.decode().strip().split('\n')[-1])
                return h._send(200,target.read_bytes(),'text/html',{'Content-Security-Policy':"frame-ancestors 'self'; object-src 'none'",'X-Frame-Options':'SAMEORIGIN'})          # (13 Dec: opened in the page's viewer too)
            if action in ('history/assembly','history/manual.pdf') and not post:
                if pid==P.BOARD: return h._send(400,{'error':'Open the board Assembly workspace.'})
                revision,doc=CAD.rev(db,pid,query.get('rev',[None])[0])
                if not revision:
                    if action.endswith('.pdf'):raise ValueError('Add and connect components before exporting assembly instructions.')
                    return h._send(200,{'sections':[],'unattached':0,'revision':revision})
                fmt='pdf' if action.endswith('.pdf') else 'view'
                if fmt=='view' and query.get('format')==['viewer']:
                    receipt=CAD.review_folder(pid,revision)/'assembly_steps.json'
                    if not receipt.is_file() and not any(c.get('tip') and (c.get('placement',{}).get('parent') or c.get('mates')) for c in doc['parts'].values()):
                        outside=CAD.outside_assembly(db,doc['parts'])
                        return h._send(200,dict(sections=[],unattached=len(outside),unassignedParts=outside,revision=revision))
                    pose=query.get('pose',['riding'])[0]
                    if pose not in CAD.design_review(pid,revision,doc)['poses']:
                        raise ValueError('This revision has no requested position.')
                    posed=pose!='riding' or (CAD.review_folder(pid,revision)/(pose+'.json.gz')).is_file()
                    fmt='posed-viewer' if posed else 'viewer'
                from guide_jobs import request,WORKER_LIMIT
                asynchronous='respond-async' in h.headers.get('Prefer','').lower()
                retry=h.headers.get('X-Guide-Retry')=='1' or query.get('retry')==['1']
                if fmt=='pdf' and not asynchronous:
                    import board_pdf
                    if query.get('status')==['1']:          # (12 Dec) the waiting page's own ask: the guide's state (its build started when it is not on its way)
                        status,target=request(pid,revision,fmt,wait=0,retry=retry)
                        return h._send(200,dict(status,state='ready') if target is not None else status)
                    if board_pdf.wants_page(h):          # (12 Dec) a browser tab that opened the link: a page that waits, then downloads (as the board's revision PDF)
                        status,target=request(pid,revision,fmt,wait=0,retry=retry)
                        if target is None and status.get('state') in ('queued','building'):
                            return board_pdf.waiting_page(h,revision,None,query.get('name',[None])[0],pid=pid)
                        retry=False
                status,target=request(pid,revision,fmt,wait=0 if asynchronous else WORKER_LIMIT+10,retry=retry)
                if status['state']=='failed':return h._send(422,status)
                if target is None:
                    return h._send(202,status,extra={'Retry-After':'2'})
                if fmt=='pdf':          # (12 Dec, NEXT 5.4) saved under the link's own name (&name=), else Assembly-r<rev>.pdf
                    import board_pdf
                    return h._send(200,target.read_bytes(),'application/pdf',{'Content-Disposition':board_pdf.disposition(board_pdf.filename(revision,None,query.get('name',[None])[0],fallback='Assembly-r%d.pdf'%revision)),
                                                                              'X-Content-Type-Options':'nosniff'})
                return h._send(200,target.read_bytes(),'application/json',{})
            if action=='history/fit' and not post:
                if pid==P.BOARD:raise ValueError('Open the board Assembly workspace.')
                from part_fit import report
                return h._send(200,report(db,pid,query.get('rev',[None])[0],query.get('part',[''])[0]))
            if action=='history/stress' and not post:
                from project_studies import field
                rid=int(query.get('rev',['0'])[0])
                return h._send(200,field(db,pid,rid,query.get('study',[''])[0]),'application/json')
            if action=='history/analysis' and not post:
                if pid==P.BOARD:raise ValueError('Open the board Analysis workspace.')
                rid,doc=CAD.rev(db,pid,query.get('rev',[None])[0])
                from project_analysis_cache import load_receipt, preview_path
                from project_studies import summaries
                from project_analysis_records import panel
                pose=query.get('pose',['riding'])[0]
                if pose not in CAD.design_review(pid,rid,doc)['poses']:raise ValueError('This revision has no requested position.')
                if pose=='folded':return h._send(200,panel(db,pid,rid,dict(profiles={},cases={},missing={},studies=[])))
                studies=summaries(pid,rid,doc['parts']) if rid and pose=='riding' else []
                receipt=load_receipt(pid,rid) if rid and pose=='riding' else b''
                if not (studies or receipt or any(part.get('loads') for part in doc['parts'].values())):
                    return h._send(200,panel(db,pid,rid,dict(profiles={},cases={},missing={},studies=[])))
                path=preview_path(pid,rid,receipt,pose)
                if not path.is_file() and query.get('summary')==['1']:
                    names={load['case'] for component in doc['parts'].values() for load in component.get('loads',[])}
                    if receipt:names.update(json.loads(receipt).get('cases',{}))
                    return h._send(200,panel(db,pid,rid,dict(profiles={},cases={},missing={},studies=studies,pending=True,caseNames=sorted(names))))
                if not path.is_file():
                    proc=subprocess.run([CAD.cad_python(),str(Path(__file__).with_name('project_analysis.py')),pid,str(rid),pose],capture_output=True,timeout=240)
                    if proc.returncode:raise ValueError('Could not generate the CAD load preview.')
                    path=Path(proc.stdout.decode().strip())
                result=json.loads(path.read_bytes())
                result['studies']=studies
                return h._send(200,panel(db,pid,rid,result))
            if action in ('history/drawing.pdf','history/drawing.step','history/drawing.dxf') and not post:
                rid,doc=CAD.rev(db,pid,query.get('rev',[None])[0]);key=query.get('part',[''])[0]
                if key not in doc['parts']:raise LookupError('Component missing in this revision.')
                disposition='inline' if query.get('view')==['inline'] else 'attachment'
                published=CAD.published_drawing(db,pid,doc,key)
                if published and action.endswith('.pdf'):return h._send(200,published.read_bytes(),'application/pdf',{'Content-Disposition':f'{disposition}; filename="{published.name}"'})
                if published:target=published
                else:
                    proc=subprocess.run([CAD.cad_python(),str(Path(__file__).with_name('project_drawing.py')),pid,str(rid),key],capture_output=True,timeout=180)
                    if proc.returncode:raise ValueError(proc.stderr.decode(errors='replace').strip().split('\n')[-1][:350])
                    target=Path(proc.stdout.decode().strip().split('\n')[-1])
                if action.endswith('.pdf'):
                    return h._send(200,target.read_bytes(),'application/pdf',{'Content-Disposition':f'{disposition}; filename="{target.stem}-r{rid}.pdf"'})
                # The STEP and the 1:1 DXF travel inside the drawing package: hand the requested one out as its own file.
                name,data=drawing_attachment(target,action.rsplit('.',1)[1])
                kind='application/step' if name.endswith('.step') else 'application/dxf'
                stem,dot,ext=name.rpartition('.')
                return h._send(200,data,kind,{'Content-Disposition':f'attachment; filename="{stem}-r{rid}.{ext}"','X-Content-Type-Options':'nosniff'})
            if action in EXPORTS and not post:
                return export_file(h,pid,CAD.rev(db,pid,query.get('rev',[None])[0])[0],action,query)
            if action=='history/move' and post:
                payload=body(h)
                revision=CAD.move_history(db,pid,payload.get('base'),payload.get('direction'),'Dashboard')
                CAD.publish_change(db,pid,revision)
                return h._send(201,{'revision':revision})
            if action=='history/change' and post:
                payload=body(h)
                try: revision=CAD.commit(db,pid,payload,'Dashboard')
                except (KeyError,TypeError) as exc: raise ValueError('Invalid feature or component definition.') from exc
                CAD.publish_change(db,pid,revision)
                return h._send(201,{'revision':revision})
            if action=='history/import' and post and pid==P.BOARD:
                CAD.import_board(db,True,body(h).get('base'));db.commit();return h._send(200,{})
            return h._send(405,{'error':'Method unavailable.'})
        if not post:
            if can_design and pid != P.BOARD and action in ('', 'model'):
                if P.model_path(pid).is_file() and not CAD.rev(db,pid)[0]:
                    from project_import import import_if_needed
                    import_if_needed(db,pid,P.model_path(pid))
                    db.commit()
                if not action:
                    return project_view(h, db, pid, query, token)
                return h._send(302, b'', 'text/plain', {'Location':workspace(pid)})
            if action == 'brief':
                # (10 Dec, layout) the brief page is retired: the project page opens the brief as a pop-up (its pictures, videos, measurements,
                # versions and the phone path); a phone paired only to add pictures keeps its capture page at /p/<id>/
                return h._send(302, b'', 'text/plain', {'Location': workspace(pid) + '?brief=open' if can_design else f'/p/{pid}/'})
            if not action:
                return page(h,token,'desktop' if full else 'workspace' if can_design else 'phone')
            if action == 'model' and pid == P.BOARD and full:
                return h._send(302, b'', 'text/plain', {'Location':workspace(pid)})
            if action == 'model-file' and can_design and P.model_path(pid).is_file():
                policy = "sandbox allow-scripts allow-downloads; default-src 'none'; script-src 'unsafe-inline' 'wasm-unsafe-eval' blob:; style-src 'unsafe-inline'; img-src data: blob:; font-src data:; worker-src blob:; frame-ancestors 'self'"
                return h._send(200, P.model_path(pid).read_bytes(), 'text/html', {'Content-Security-Policy':policy, 'Referrer-Policy':'no-referrer'})
            if action == 'preview' and can_design:
                return model_preview(h, db, pid, query)
            if action=='questions':
                import project_questions
                # (9 Dec) the typed questions too: their batches, deadlines and the ASSUMED values the owner can still answer
                return h._send(200,{'questions':P.detail(db,pid)['questions'],'state':project_questions.listing(db,pid),'token':token})
            if action=='chat' and can_design:
                messages=project_chat.history(db,pid)
                if any(row['state'] in ('queued','pending') for row in messages):
                    project_queue.wake(pid)
                import project_progress          # (9 Dec) each turn's live phase, status and steps
                project_progress.attach(pid,messages)
                return h._send(200,{'messages':messages,'provider':P.project(db,pid)['generator'],'token':token})
            if action == 'pending':
                import project_questions          # (9 Dec) what waits for the owner: open batches and the older measurement cards
                rows = project_questions.pending(db,pid)
                return h._send(200, {'count':len(rows),'questions':rows})
            if action == 'detail':
                result = P.detail(db,pid)
                invite=query.get('invite',[''])[0]
                if not h._lan() and re.fullmatch(r'[0-9a-f]{64}',invite):
                    result['inviteActive']=(pid==P.BOARD and any(c['hash']==invite for c in W._devs()['codes'])) or bool(db.execute("SELECT 1 FROM access WHERE hash=? AND project=? AND kind IN ('invite','workspace-invite') AND expires>?",(invite,pid,time.time())).fetchone())
                ready=bool(design_available(db,pid) or result['entries'])
                revision = db.execute('SELECT max(id) FROM cad_revision WHERE project=?',(pid,)).fetchone()[0]
                result['modelPreview'] = P.preview_url(pid, revision) if can_design else None
                result.update(canPair=not h._lan(),workspaceReady=ready,model=workspace(pid) if can_design else None)
                return h._send(200, result)
            if re.fullmatch(r'media/[0-9a-f]{20}', action):
                return media(h, db, pid, action.split('/')[1], query.get('preview') == ['1'])
        elif action == 'invite' and not h._lan():
            if not lan.ip or not lan.srv:
                return h._send(503, {'error':'Connect the Mac and phone to the same Wi-Fi and try again.'})
            ready=bool(design_available(db,pid) or db.execute('SELECT 1 FROM entry WHERE project=? LIMIT 1',(pid,)).fetchone())
            if pid==P.BOARD:
                key,exp=W.pair_code()
                return h._send(201,{'url':W.pair_links(key,lan.port,lan.ip)[0]+'&workspace=board','id':W._sha(key),'expires':exp,'mode':'dashboard'})
            key=P.access_key(db,pid,'workspace-invite' if ready else 'invite',1800);db.commit()
            return h._send(201,{'url':f'http://{lan.ip}:{lan.port}/p/{pid}/connect#{key}','id':P.digest(key),'expires':int(time.time())+1800,'mode':'workspace' if ready else 'capture'})
        elif action=='chat/stop' and can_design:
            # (12 Dec) the owner's STOP on the running turn: the worker ends it at its next safe point. (15 Dec) the whole project's agent work too,
            # also from the chat: its queued messages stop unrun and no turn starts by itself until the owner's next message or answer (project_queue.stop)
            stopped=project_queue.stop(db,pid)
            if stopped is None:
                return h._send(409,{'error':'Nothing is running.'})
            db.commit()
            return h._send(202,{'id':stopped['running'],'queued':stopped['queued'],'state':'stopping' if stopped['running'] else 'stopped'})
        elif action=='chat' and can_design:
            message=h._json_body()
            provider=message.get('provider',P.project(db,pid)['generator'])
            if pid==P.BOARD and provider!='codex':
                raise ValueError('Use the board console for Claude.')
            text,_=message_assets(message,20000,pid)
            raw=message.get('text') or ''
            if not isinstance(raw,str) or len(raw)>20000:raise ValueError('Enter up to 20000 characters.')
            attached=[item['id'] for item in message.get('attachments',[])]
            mid,new=project_chat.enqueue(db,pid,text,message.get('nonce'),provider,source_text=raw,attachments=attached)
            if new and message.get('views'):          # (the view the person was looking at when they attached parts: beside the text, for the agent)
                import chat_views
                chat_views.save(db,pid,mid,message['views'])
            project_queue.release(pid)          # (15 Dec) the owner's own message: after a STOP the agent works again
            db.commit()
            state=db.execute('SELECT state FROM project_message WHERE project=? AND id=?',(pid,mid)).fetchone()[0]
            if state in ('queued','pending'):
                project_queue.wake(pid)
            return h._send(202,{'id':mid,'state':state})
        elif action == 'notes':
            P.entry(db, pid, P.uid(), 'note', P.clean(body(h).get('text'), 20000, 'a description'))
            db.commit()
            return h._send(201, {})
        elif action == 'rename' and can_design:          # (13 Dec) the owner's own name (the title in the project's header): the brief agent's title never replaces it
            result = P.rename(db, pid, body(h).get('name'))
            db.commit()
            return h._send(200, result)
        elif action == 'upload':
            return upload(h, db, pid, query, files=True)
        elif action == 'answer':
            answer=body(h)
            import project_questions as Q
            Q.ensure(db)
            if 'skip' in answer or 'other' in answer:
                # (16 Dec) the question pop-up's Skip, or an answer in the owner's own words (Other): only these exact shapes (Q.respond), so the
                # refusals of a typed or measured answer stay as they are
                key=answer.get('id') if isinstance(answer.get('id'),str) else ''
                legacy=not db.execute('SELECT 1 FROM ask_item WHERE project=? AND (id=? OR question=?)',(pid,key,key)).fetchone()
                item=Q.respond(db,pid,answer)
                project_queue.release(pid)          # (the owner's own answer: after a STOP the agent works again)
                db.commit()
                Q.ensure_followup(pid)
                if legacy and pid != P.BOARD and readings_before_skip(db, pid):
                    project_queue.wake(pid)
                return h._send(200,{'item':item})
            try:row=Q.item_row(db,pid,answer.get('id'))
            except LookupError:row=None
            if row is not None and row['kind']!='number':
                # (9 Dec) a typed answer: choice, yes/no, text, photo or location (country and region only)
                item=Q.answer(db,pid,answer)
                project_queue.release(pid)          # (15 Dec) the owner's own answer: after a STOP the agent works again
                db.commit()
                Q.ensure_followup(pid)
                return h._send(200,{'item':item})
            P.answer(db, pid, answer)
            project_queue.release(pid)          # (15 Dec) as a typed answer: the measurement's follow-up (continue_after_answer) runs as before
            db.commit()
            if row is not None:
                Q.after_number_answer(db,pid,answer.get('id'))
                db.commit()
                Q.ensure_followup(pid)
            elif pid != P.BOARD and continue_after_answer(db, pid, answer):
                project_queue.wake(pid)
            return h._send(200, {})
        elif action in ('questions/send','questions/deadline','questions/settings'):
            # (9 Dec) SEND (continue with the answers given so far), a batch's deadline, the default deadline (Settings)
            import project_questions as Q
            request=body(h)
            if action=='questions/send':
                Q.send_now(db,pid,request.get('batch'),'owner' if full else 'phone')
                project_queue.release(pid)          # (15 Dec) SEND on the answers so far: the owner's own answer, as above
                db.commit()
                Q.ensure_followup(pid)
            elif action=='questions/deadline':
                Q.set_deadline(db,pid,request.get('batch'),request.get('minutes'))
                db.commit()
                Q.arm(pid,request.get('batch'))
            else:
                if not can_design:return h._send(403,{'error':'Change the settings on a paired design device.'})
                Q.set_settings(pid,request)
            return h._send(200,Q.listing(db,pid))
    return h._send(404, {'error':'Unknown project action.'})
