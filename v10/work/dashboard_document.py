"""Insert a CAD document into the dashboard actually being served at the root URL."""
from functools import lru_cache
from html import escape
import json
from pathlib import Path
import sys
import re

# The export carries document fields and an optional published appearance manifest. Preserve all surrounding HTML, scripts,
# styles, controls and fonts verbatim, including changes made by later builds.
FIELDS = re.compile(r'(<title>).*?(</title>)|(<script>window\.BOARD\s*=\s*).*?(;</script>)|'
                    r'(<script type="application/json" id="cad-appearance">).*?(</script>)|'
                    r'(<script id="(?:meshdata|stressdata)" type="application/octet-stream">).*?(</script>)', re.S)


import page_sources          # (13 Dec) the page sources as the server serves them: while its code is stale, those it started with

PAGES = Path(__file__).resolve().parents[1] / 'page'


def _served():
    """the page sources are the builder's own folder (served as the server keeps them: page_sources), not a copy a check points PAGES at"""
    return PAGES == page_sources.PAGES


def _read(name):
    return page_sources.read_text(name) if _served() else (PAGES / name).read_text()


def shell_stamp():
    """The page sources the live shell is made of: a change to any of them is a new shell (while the server's code is stale, their times at
    its start: page_sources)."""
    if str(PAGES) not in sys.path: sys.path.insert(0, str(PAGES))
    from review_page import SHELL_FILES
    return tuple((name, page_sources.mtime_ns(name) if _served() else (PAGES / name).stat().st_mtime_ns) for name in SHELL_FILES + ('projects.css',))


@lru_cache(maxsize=2)
def _live(stamp):
    if str(PAGES) not in sys.path: sys.path.insert(0, str(PAGES))
    from review_page import shell_template
    fonts = ''.join(re.findall(r'@font-face\s*\{[^}]*\}', _read('projects.css')))
    return _split(shell_template(fonts, read=_read))


def live_shell():
    """The dashboard shell built from the current page sources (not the one frozen into the last board export), so a fix to the
    workbench reaches the board and every project at the next reload, without rebuilding the board."""
    return _live(shell_stamp())


def export_fields(source):
    """The document fields of an exported dashboard: {title, appearance, data, mesh, stress} as their raw text."""
    head_end = source.index('</head>'); out = {}
    for hit in FIELDS.finditer(source):
        if hit[1] and hit.start() > head_end:
            continue
        opening, closing = [g for g in hit.groups() if g is not None]
        field = ('title' if opening == '<title>' else 'mesh' if 'meshdata' in opening else
                 'appearance' if 'cad-appearance' in opening else 'stress' if 'stressdata' in opening else 'data')
        out[field] = source[hit.start() + len(opening):hit.end() - len(closing)]
    return out


@lru_cache(maxsize=1)
def _board(path, stamp, shell):
    fields = export_fields(Path(path).read_text())
    fragments, names, tail = _live(shell)
    fields.setdefault('appearance', 'null')
    return ''.join(before + fields[name] for before, name in zip(fragments, names)) + tail


def board_document(path):
    """The board's exported dashboard (its CAD, analysis and assembly data) inside the live shell."""
    info = Path(path).stat()
    return _board(str(path), (info.st_ino, info.st_mtime_ns, info.st_size), shell_stamp())


def _split(source):
    fragments = []
    fields = []
    end = 0
    head_end = source.index('</head>')
    for hit in FIELDS.finditer(source):
        if hit[1] and hit.start() > head_end:
            continue
        opening, closing = [s for s in hit.groups() if s is not None]
        fragments.append(source[end:hit.start()] + opening)
        fields.append('title' if opening == '<title>' else 'mesh' if 'meshdata' in opening else
                      'appearance' if 'cad-appearance' in opening else 'stress' if 'stressdata' in opening else 'data')
        end = hit.end() - len(closing)
    if sorted(fields) not in (['data','mesh','stress','title'], ['appearance','data','mesh','stress','title']):
        raise ValueError('The selected dashboard export has an incompatible CAD document format.')
    return fragments, fields, source[end:]


@lru_cache(maxsize=1)
def _shell(path, stamp):
    return _split(path.read_text())


def open_document(path, payload):
    data = payload['data']
    try:
        stat = path.stat()
    except FileNotFoundError:
        # A published review is optional. Fresh workshops use the same CAD shell
        # and project typography from source before any example has been exported.
        pages=Path(__file__).resolve().parents[1]/'page'
        if str(pages) not in sys.path:sys.path.insert(0,str(pages))
        from review_page import review_page
        fonts=''.join(re.findall(r'@font-face\s*\{[^}]*\}',(pages/'projects.css').read_text()))
        return review_page(escape(data['project']['name']),data,payload['mesh'],payload['stress'],fonts)
    fragments, fields, tail = live_shell()
    # Native parts carry their own colors in the revision payload. Drop the template's palette.
    values = dict(appearance='null', title=escape(data['project']['name']),
                  data=json.dumps(data, separators=(',', ':'), allow_nan=False).replace('<', '\\u003c'),
                  mesh=payload['mesh'], stress=payload['stress'])
    return ''.join(before + values[field] for before, field in zip(fragments, fields)) + tail

@lru_cache(maxsize=2)
def exported_appearance(path, stamp):
    """Read the small manifest before the CAD or mesh data in a published export."""
    prefix = b'<script type="application/json" id="cad-appearance">'
    with path.open('rb') as source:
        for line in source:
            if line.startswith(prefix):
                raw, separator, _ = line[len(prefix):].partition(b'</script>')
                return json.loads(raw) if separator else None
            if b'<style>' in line or b'</head>' in line:
                break
    return None
