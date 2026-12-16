"""(13 Dec: the Manufacturing tab did not load its components and could not be made narrower) A server that was not
restarted after a merge serves the pages of its own code (v10/work/page_sources.py).

The live dashboard ran the code of 12 Dec 18:02 while the page files on disk were the evening merge's: its page build (old review_page.SHELL_FILES)
inlined the new Manufacturing script without the table's own mfg-table.js and mfg-table.css, so the components never loaded and the panel kept a
wide minimum. Checked here, on a throw-away folder of page sources and on the real page build:
  P0  the start keeps the page sources (not the Python: the server's code, watched by CodeWatch)
  P1  not stale: a page source is read as it is now (a fix to the page shows at the next reload, as before)
  P2  stale (CodeWatch: the server's code changed): the source as it was at the start, and its time at the start (no RELOAD offered)
  P3  stale: a file the start did not have is read from disk (the old code names none); back to not stale: the file now
  P4  the dashboard's shell (dashboard_document) is built through page_sources: stale, from the start copy, with the start times as its stamp
  P5  the project assets (/project-assets/) go through page_sources too; serve.py freezes the sources from CodeWatch and loads the page code
      at its start. (13 Dec) So does the Projects page's HTML (project_http.page): a dashboard not yet restarted after a merge served the new
      projects.html with its old projects.js, and the page threw 'Cannot read properties of null (reading addEventListener)'; stale, the page is
      the start copy, else the file now
Run: python3 v10/study/check_page_sources.py"""
from pathlib import Path
import os, shutil, sys, tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'v10' / 'work'), str(ROOT / 'v10' / 'page')]
import page_sources as P          # noqa: E402

done, fails = [], []


def check(name, ok, why=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else ': ' + why), flush=True)
    done.append(name)
    if not ok: fails.append(name)


tmp = Path(tempfile.mkdtemp(prefix='page_sources_'))
real = P.PAGES
try:
    (tmp / 'a.js').write_text('old')
    (tmp / 'server.py').write_text('# the server code is not a page source')
    P.PAGES = tmp; P.keep(); P.freeze(False)
    check('P0 the start keeps the page sources, not the Python', 'a.js' in P._START and 'server.py' not in P._START, repr(sorted(P._START)))
    t0 = P.mtime_ns('a.js')
    (tmp / 'a.js').write_text('new'); os.utime(tmp / 'a.js', ns=(t0 + 10**9, t0 + 10**9))
    check('P1 not stale: the file as it is now', P.read_text('a.js') == 'new' and P.mtime_ns('a.js') == t0 + 10**9, P.read_text('a.js'))
    P.freeze(['v10/work/serve.py'])
    check('P2 stale: the file as the server started, and its time then', P.frozen() and P.read_text('a.js') == 'old' and P.mtime_ns('a.js') == t0,
          '%r %r' % (P.read_text('a.js'), P.mtime_ns('a.js')))
    (tmp / 'b.js').write_text('added after the start')
    check('P3 stale: a file the start did not have is read from disk', P.read_text('b.js') == 'added after the start')
    P.freeze([])
    check('P3 back to not stale: the file now', not P.frozen() and P.read_text('a.js') == 'new')
finally:
    P.PAGES = real; P.keep(); P.freeze(False); shutil.rmtree(tmp, ignore_errors=True)

# P4: the real page build. Its start copy is the files now, so a source changed in the start copy only must show while stale and not otherwise.
import dashboard_document as D          # noqa: E402
fresh = repr(D._live.__wrapped__(D.shell_stamp()))
marker = '/*check_page_sources: the start copy*/'
P._START['mfg-table.js'] = P._START['mfg-table.js'] + marker.encode()
P._MTIME['mfg-table.js'] = P._MTIME['mfg-table.js'] - 10**9
try:
    P.freeze(['v10/work/serve.py'])
    check('P4 stale: the shell is built from the start copy', marker in repr(D._live.__wrapped__(D.shell_stamp())), 'the start copy is not in the shell')
    check('P4 stale: the shell stamp is the start times', dict(D.shell_stamp())['mfg-table.js'] == P._MTIME['mfg-table.js'])
    P.freeze([])
    now = repr(D._live.__wrapped__(D.shell_stamp()))
    check('P4 not stale: the shell from the files now', marker not in now and now == fresh, 'differs from the fresh build')
finally:
    P.keep(); P.freeze(False)

# P5: the server's wiring (read, not run: the server is a process of its own)
src = (ROOT / 'v10' / 'work' / 'serve.py').read_text()
ph = (ROOT / 'v10' / 'work' / 'project_http.py').read_text()
check('P5 serve.py imports page_sources when it starts', '\nimport page_sources' in src)
check('P5 CodeWatch freezes the page sources from the server\'s own changes', 'page_sources.freeze(self.changed)' in src)
check('P5 serve.py loads the page code before its first CodeWatch check', 0 < src.find('\n    page_stamp()') < src.find('\n    CODE.check()'))
check('P5 /project-assets/ serves through page_sources', 'page_sources.read_bytes(name)' in ph and '(ASSETS/name).read_bytes()' not in ph)
check('P5 the Projects page\'s HTML is read through page_sources', "page_sources.read_text('projects.html')" in ph and "(ASSETS / 'projects.html').read_text()" not in ph)
# P5 the Projects page as project_http.page serves it (throw-away data: importing it opens no real data folder)
tmp = Path(tempfile.mkdtemp(prefix='page_sources_data_'))
os.environ.setdefault('BOARD_WORK_DATA', str(tmp / 'data')); os.environ.setdefault('BOARD_WORK_EVENTS', str(tmp / 'events.jsonl'))
import project_http as H          # noqa: E402


class Page:          # (the handler's one call: the response)
    def _send(self, code, body, *a, **k): self.body = body


marker = '<!--check_page_sources: the start copy of projects.html-->'
P._START['projects.html'] = P._START['projects.html'] + marker.encode()
try:
    P.freeze(['v10/work/serve.py'])
    out = Page(); H.page(out, 'token', 'library', 'board')
    check('P5 stale: the Projects page is the start copy, as its scripts are', marker in out.body, out.body[-160:])
    P.freeze([])
    out = Page(); H.page(out, 'token', 'library', 'board')
    check('P5 not stale: the Projects page as it is now', marker not in out.body and '<meta name="scope" content="library">' in out.body, out.body[:160])
finally:
    P.keep(); P.freeze(False); shutil.rmtree(tmp, ignore_errors=True)
print('%d/%d checks passed.' % (len(done) - len(fails), len(done)) if not fails else 'FAILED: ' + ', '.join(fails))
sys.exit(1 if fails else 0)
