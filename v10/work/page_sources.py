"""(13 Dec: the Manufacturing tab did not load, and could not be narrowed from the side like the other tabs) The page sources a running server
serves, kept matching its own code.

The server builds every page from v10/page at each reload (dashboard_document.live_shell) and serves the project assets from there
(/project-assets/, project_http.STATIC), so a fix to the page shows at the next reload without a restart. But after a merge that changed the
page AND the server, the server that was not restarted yet served new page files on its old code: on 13 Dec it built the new Manufacturing
script into the page without the table's own files (its old review_page.SHELL_FILES had no mfg-table.js or mfg-table.css), so the components
never loaded and the panel could not be narrowed (the table had no narrow layout).

Now the server keeps the page sources it started with (read once, when serve.py imports this). While its own code has changed since
(serve.CodeWatch: stale, 'The builder was updated' with RESTART in NEEDS YOU) it serves those, so a server always serves the pages of its own
code until the owner's RESTART; otherwise the files as they are now, as before."""
from pathlib import Path

PAGES = Path(__file__).resolve().parents[1] / 'page'
_START, _MTIME, _FROZEN = {}, {}, [False]


def keep():
    """read every page source (not the Python: that is the server's code, watched by CodeWatch) as it is now: the server's start"""
    _START.clear(); _MTIME.clear()
    for p in sorted(PAGES.iterdir()):
        if p.is_file() and p.suffix != '.py' and not p.name.startswith('.'):
            try: _START[p.name], _MTIME[p.name] = p.read_bytes(), p.stat().st_mtime_ns
            except OSError: pass


keep()


def freeze(on):
    """serve.CodeWatch, every 5 s: has the server's own code changed since it started (serve the page sources it started with)?"""
    _FROZEN[0] = bool(on)


def frozen():
    return _FROZEN[0]


def read_bytes(name):
    """a page source as this server serves it: as it was at the start while the server's code is stale, else the file now (a file the
    start did not have: the file now; the old code names none)"""
    if _FROZEN[0] and name in _START: return _START[name]
    return (PAGES / name).read_bytes()


def read_text(name):
    return read_bytes(name).decode('utf-8')


def mtime_ns(name):
    """its time for the page stamp (serve.page_stamp: a change offers RELOAD in open tabs): while frozen, its time at the start, so no tab is
    offered a page this server does not serve"""
    if _FROZEN[0] and name in _MTIME: return _MTIME[name]
    return (PAGES / name).stat().st_mtime_ns
