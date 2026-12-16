"""page_reader.py - read a live web page as a person's browser shows it: headless Chrome renders it (JavaScript, cookie-less, a
normal desktop user agent), then its visible text, its tables (as rows) and its links come back as plain data.

For the project agent's read_page tool (9 Dec): maker and distributor product pages (datasheets, dimensions, stock, price) that a
plain fetch cannot read because they render with JavaScript or turn away non-browser clients. Each read uses a fresh, throw-away
browser profile; nothing is logged in and nothing is stored. Sites that demand a human check (a captcha) stay unreadable, and the
result says so.

    python3 page_reader.py URL [FIND]"""
from html.parser import HTMLParser
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from urllib.parse import urljoin, urlparse

def _chrome():
    """Chrome or Chromium: BOARD_CHROME or CHROME_BIN, else the usual places on a Mac, else on the PATH (Linux)"""
    c = os.environ.get('BOARD_CHROME') or os.environ.get('CHROME_BIN')
    if c: return c
    mac = ('/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Chromium.app/Contents/MacOS/Chromium')
    return next((p for p in mac if os.path.isfile(p)), None) or next((p for p in map(shutil.which, ('google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser')) if p), mac[0])


CHROME = _chrome()
AGENT = 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36'
SKIP = {'script', 'style', 'noscript', 'svg', 'template', 'iframe', 'head'}
BLOCK = {'p', 'div', 'li', 'tr', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'section', 'article', 'br', 'dt', 'dd', 'table', 'ul', 'ol', 'header', 'footer', 'form'}
WALLS = re.compile(r'captcha|are you a human|verify you are human|access denied|request blocked|unusual traffic|cf-chl|pardon our interruption|bot detection|'
                   r'just a moment|checking your browser|enable javascript and cookies|attention required', re.I)


class Visible(HTMLParser):
    """the page's visible text in reading order, its tables as rows of cells, and its links"""

    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base, self.skip, self.parts, self.links, self.tables = base, 0, [], [], []
        self.row = self.cell = self.link = None
        self.title = ''
        self.in_title = False

    def handle_starttag(self, tag, attrs):
        if tag == 'title':
            self.in_title = True
        if tag in SKIP:
            self.skip += 1
            return
        if self.skip:
            return
        if tag in BLOCK:
            self.parts.append('\n')
        if tag == 'table':
            self.tables.append([])
        elif tag == 'tr' and self.tables:
            self.row = []
            self.tables[-1].append(self.row)
        elif tag in ('td', 'th') and self.row is not None:
            self.cell = []
        elif tag == 'a':
            href = dict(attrs).get('href') or ''
            if href and not href.startswith(('javascript:', 'mailto:', '#')):
                self.link = [urljoin(self.base, href), []]

    def handle_endtag(self, tag):
        if tag == 'title':
            self.in_title = False
        if tag in SKIP:
            self.skip = max(0, self.skip - 1)
            return
        if self.skip:
            return
        if tag in ('td', 'th') and self.cell is not None and self.row is not None:
            self.row.append(' '.join(' '.join(self.cell).split()))
            self.cell = None
        elif tag == 'tr':
            self.row = None
        elif tag == 'a' and self.link:
            text = ' '.join(' '.join(self.link[1]).split())
            if text:
                self.links.append((text[:120], self.link[0]))
            self.link = None

    def handle_data(self, data):
        if self.in_title:
            self.title += data
        if self.skip:
            return
        self.parts.append(data)
        if self.cell is not None:
            self.cell.append(data)
        if self.link is not None:
            self.link[1].append(data)

    def text(self):
        lines = [' '.join(line.split()) for line in ''.join(self.parts).split('\n')]
        out, last = [], None
        for line in lines:
            if line and line != last:
                out.append(line)
            last = line
        return '\n'.join(out)


def render(url, timeout=45):
    """the DOM after the page's scripts ran (headless Chrome, a fresh profile), or raises"""
    if not Path(CHROME).exists():
        raise RuntimeError('No Chrome at ' + CHROME + ' (set BOARD_CHROME).')
    profile = tempfile.mkdtemp(prefix='page-reader-')
    try:
        proc = subprocess.run([CHROME, '--headless=new', '--disable-gpu', '--no-first-run', '--no-default-browser-check', '--mute-audio',
                               '--hide-scrollbars', '--user-data-dir=' + profile, '--user-agent=' + AGENT, '--lang=en-GB,de-DE',
                               '--window-size=1366,1800', '--virtual-time-budget=10000', '--dump-dom', url],
                              capture_output=True, timeout=timeout)
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    html = proc.stdout.decode('utf-8', errors='replace')
    if not html.strip():
        raise RuntimeError('The browser returned no page (exit %s).' % proc.returncode)
    return html


def pdftotext():
    """(12 Dec) Poppler's pdftotext: on the PATH, else Homebrew's. A dashboard started by launchd has only /usr/bin:/bin:/usr/sbin:/sbin on its
    PATH, so on the live dashboard every PDF read empty (FileNotFoundError, caught in read() as no PDF)"""
    return shutil.which('pdftotext') or shutil.which('pdftotext', path='/opt/homebrew/bin:/usr/local/bin')


def document(url, timeout=45):
    """a PDF's text (a datasheet or catalogue page the browser would download instead of showing), or None when it is no PDF"""
    from urllib.request import Request, urlopen
    with urlopen(Request(url, headers={'User-Agent': AGENT, 'Accept': '*/*'}), timeout=timeout) as reply:
        kind = reply.headers.get('Content-Type', '')
        body = reply.read(40 * 1024 * 1024)
    if 'pdf' not in kind.lower() and not body.startswith(b'%PDF'):
        return None
    tool = pdftotext()
    if not tool:
        raise OSError('pdftotext (Poppler) is not installed')
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / 'document.pdf'
        file.write_bytes(body)
        out = subprocess.run([tool, '-layout', str(file), '-'], capture_output=True, timeout=timeout)
    return out.stdout.decode('utf-8', errors='replace')


def read(url, find='', limit=14000):
    """{url, title, text (around find when given), tables, links, blocked}: what a person would read on the page"""
    parts = urlparse(url)
    if parts.scheme != 'https' or not parts.netloc:
        raise ValueError('Give a public https URL.')
    try:
        html, failed = render(url), None
    except RuntimeError as exc:
        html, failed = '', exc
    page = Visible(url)
    page.feed(html)
    text = page.text()
    if not text.strip():          # (a PDF: the browser downloads it, or shows it in its viewer, a page with no text (12 Dec: every datasheet read empty))
        try:
            pdf = document(url)
        except (OSError, ValueError):
            if failed:
                raise
            pdf = None
        if pdf is not None:
            excerpt = pdf[max(0, pdf.lower().find(find.lower()) - limit // 3):] if find and find.lower() in pdf.lower() else pdf
            return dict(url=url, title=Path(parts.path).name, blocked=False, text=excerpt[:limit], truncated=len(excerpt) > limit, tables=[], links=[], note='PDF document')
        if failed:
            raise failed
    title = ' '.join(page.title.split())
    excerpt = text
    if find:
        at = text.lower().find(find.lower())
        if at >= 0:
            excerpt = text[max(0, at - limit // 3):]
    tables = [[row for row in table if any(row)] for table in page.tables]
    tables = [t[:40] for t in tables if len(t) >= 2][:8]
    blocked = bool(WALLS.search(title + ' ' + text[:3000])) and len(text) < 4000
    links = [dict(text=t, url=u) for t, u in page.links if urlparse(u).scheme in ('http', 'https')]
    keep = [l for l in links if not find or find.lower() in (l['text'] + ' ' + l['url']).lower()] or links
    return dict(url=url, title=title, blocked=blocked, text=excerpt[:limit], truncated=len(excerpt) > limit,
                tables=tables, links=keep[:60],
                note='The page asked for a human check; this site cannot be read automatically. Use another maker or distributor.' if blocked else '')


if __name__ == '__main__':
    print(json.dumps(read(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else ''), indent=1)[:6000])
