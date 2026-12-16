"""(13 Dec) The builder as an installable app (a PWA), for whoever is on a phone too. Served from this checkout on throw-away data: a loopback
listener (this Mac) and a Wi-Fi listener (serve.LanHandler) on 127.0.0.1.
  M1  /manifest.webmanifest: application/manifest+json, valid JSON: the name, a short name that fits a home-screen label, start_url /projects, scope /,
      display standalone, white; icons of 192 and 512 and a maskable 512 that load as PNGs of their stated sizes, the maskable one's mark inside its
      safe zone; served to a phone that is not paired (a browser fetches the manifest without cookies) as on this Mac
  M2  /apple-touch-icon.png (an iPhone's Add to Home Screen): 180 x 180, opaque
  W1  /sw.js: JavaScript, no caching code in it (no Cache API, no respondWith, no IndexedDB); app.js registers it only in a secure context
  P1  every page a phone opens carries the manifest link and the tags (theme-color, apple-mobile-web-app-capable, -title with the short name,
      -status-bar-style, the apple-touch-icon, viewport-fit=cover): the Projects page (this Mac, a paired phone), the board (its project path,
      /p/folding-board/, on this Mac and a paired phone), a project's page (served through the same Handler.dashboard), the NOT_PAIRED and PAIRED pages; the pages with scripts load
      app.js; the NOT_PAIRED page's policy lets the manifest load and it has the field 'Enter the code shown on your Mac'
  C1  this Mac makes a pairing with 6 characters to type, easy to read (no 0/O, 1/I/L); a paired phone cannot make one
  C2  typed on the NOT_PAIRED page (lower case and a space are fine) the code pairs that browser exactly as the link does: the PAIRED page, the cookie,
      the Projects page next; then it is spent, and so is the QR's link of the same pairing (one use)
  C3  the link spends the typed code too; an expired code is refused (30 minutes, as the link); a wrong one shows the field again
  C4  after 5 wrong codes from an address it waits ('Wait 5 minutes'): the right code is refused too and nothing is spent; another address does not
      wait; 5 minutes later the right code pairs
  C5  never in the server's log: no code in the event log or in the server's output, and devices.json keeps hashes only
Run: python3 v10/study/check_pwa.py"""
import http.client
import io
import json
import os
import re
import struct
import sys
import tempfile
import threading
import time
import zlib
from pathlib import Path
from urllib.parse import urlsplit

WORK = Path(__file__).resolve().parents[1] / 'work'
tmp = Path(tempfile.mkdtemp(prefix='pwa-check-'))
os.environ.update(BOARD_WORK_DATA=str(tmp / 'data'), BOARD_WORK_EVENTS=str(tmp / 'events.jsonl'), BOARD_CONSOLE='off')
sys.path.insert(0, str(WORK))


class Tee(io.TextIOBase):
    """the check's own output as usual, and a copy of everything printed in this process (the servers' threads too) for C5"""
    def __init__(self, real): self.real, self.copy = real, io.StringIO()
    def write(self, s): self.copy.write(s); return self.real.write(s)
    def flush(self): self.real.flush()


OUT, ERR = Tee(sys.stdout), Tee(sys.stderr); sys.stdout, sys.stderr = OUT, ERR
import common as W  # noqa: E402
import projects as P  # noqa: E402
import project_http  # noqa: E402
import serve  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402

fails = []


def check(name, ok, why=''):
    print(('PASS ' if ok else 'FAIL ') + name + ('' if ok else ': ' + why), flush=True)
    if not ok: fails.append(name)


P.initialize()
mac = ThreadingHTTPServer(('127.0.0.1', 0), serve.Handler); mac.daemon_threads = True; mac.lan = False
lan = ThreadingHTTPServer(('127.0.0.1', 0), serve.LanHandler); lan.daemon_threads = True; lan.lan = True
for s in (mac, lan): threading.Thread(target=s.serve_forever, daemon=True).start()
serve.LANW.ip = '127.0.0.1'          # (the Wi-Fi listener answers to its own address: here, 127.0.0.1 on its own port)
MAC, LAN = mac.server_address[1], lan.server_address[1]
UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1'
FORM = {'Content-Type': 'application/x-www-form-urlencoded', 'Sec-Fetch-Site': 'same-origin'}


def call(port, method, path, body=None, headers=None):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=60)
    h = {'Host': '127.0.0.1:%d' % port, 'User-Agent': UA}
    h.update(headers or {})
    c.request(method, path, body, h)
    r = c.getresponse(); data = r.read(); c.close()
    return r.status, {k.lower(): v for k, v in r.getheaders()}, data


def text(port, method, path, body=None, headers=None):
    st, hd, data = call(port, method, path, body, headers)
    return st, hd, data.decode('utf-8', 'replace')


def follow(port, path, cookie=''):
    """GET path, following redirects as a browser does; -> (the last path, its status, its body)"""
    for _ in range(5):
        st, hd, body = text(port, 'GET', path, headers={'Cookie': cookie} if cookie else None)
        if st not in (301, 302, 303, 307, 308): return path, st, body
        u = urlsplit(hd['location']); path = u.path + ('?' + u.query if u.query else '')
    return path, st, body


def meta(body, name):
    m = re.search(r'<meta name="%s" content="([^"]*)"' % re.escape(name), body)
    return m.group(1) if m else None


def png(data):
    """(width, height, colour type, rows of pixels as bytes) of an 8-bit, non-interlaced PNG (the committed icons)"""
    assert data[:8] == b'\x89PNG\r\n\x1a\n', 'not a PNG'
    pos, idat, w = 8, b'', None
    while pos < len(data):
        n, kind = struct.unpack('>I4s', data[pos:pos + 8]); chunk = data[pos + 8:pos + 8 + n]; pos += 12 + n
        if kind == b'IHDR': w, h, depth, ctype, _, _, interlace = struct.unpack('>IIBBBBB', chunk); assert depth == 8 and interlace == 0 and ctype in (2, 6), (depth, ctype, interlace)
        elif kind == b'IDAT': idat += chunk
    bpp = 3 if ctype == 2 else 4; stride = w * bpp; raw = zlib.decompress(idat); rows, prev = [], bytearray(stride)
    for y in range(h):
        f, line = raw[y * (stride + 1)], bytearray(raw[y * (stride + 1) + 1:(y + 1) * (stride + 1)])
        for i in range(stride):
            a, b, c = line[i - bpp] if i >= bpp else 0, prev[i], prev[i - bpp] if i >= bpp else 0
            if f == 1: line[i] = (line[i] + a) & 255
            elif f == 2: line[i] = (line[i] + b) & 255
            elif f == 3: line[i] = (line[i] + (a + b) // 2) & 255
            elif f == 4:
                p = a + b - c; pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                line[i] = (line[i] + (a if pa <= pb and pa <= pc else b if pb <= pc else c)) & 255
        rows.append(bytes(line)); prev = line
    return w, h, ctype, rows


TAGS = ('<link rel="manifest" href="/manifest.webmanifest">', '<meta name="theme-color" content="#ffffff">', '<meta name="apple-mobile-web-app-capable" content="yes">',
        '<meta name="apple-mobile-web-app-status-bar-style" content="default">', '<link rel="apple-touch-icon" href="/apple-touch-icon.png">')
APP_JS = '<script defer src="/project-assets/app.js"></script>'


def tags(what, body, script):
    """P1: the manifest link and the app's tags in the page's head (and app.js where the page has scripts)"""
    head = body.split('</head>')[0] if '</head>' in body else ''
    vp = meta(head, 'viewport') or ''
    missing = [t for t in TAGS if t not in head]
    if meta(head, 'apple-mobile-web-app-title') != SHORT: missing.append('apple-mobile-web-app-title %r' % meta(head, 'apple-mobile-web-app-title'))
    if 'viewport-fit=cover' not in vp: missing.append('viewport-fit=cover in %r' % vp)
    if script and APP_JS not in head: missing.append('app.js')
    if not script and '<script' in body: missing.append('no script on this page')
    check('P1 %s carries the manifest link and the app\'s tags' % what, not missing, ', '.join(missing))


# M1 the manifest
st, hd, raw = call(LAN, 'GET', '/manifest.webmanifest')
try: man = json.loads(raw)
except ValueError: man = {}
SHORT = man.get('short_name')
check('M1 /manifest.webmanifest is served as application/manifest+json, to a phone that is not paired', st == 200 and hd.get('content-type') == 'application/manifest+json', '%s %s' % (st, hd.get('content-type')))
check('M1 it is valid JSON with its name, start /projects, scope /, standalone, white',
      man.get('name') == 'Own Everything' and man.get('start_url') == '/projects' and man.get('scope') == '/' and man.get('display') == 'standalone'
      and man.get('background_color') == '#ffffff' and man.get('theme_color') == '#ffffff', json.dumps({k: man.get(k) for k in ('name', 'start_url', 'scope', 'display', 'background_color', 'theme_color')}))
check('M1 its short name fits a home-screen label (12 characters at most)', isinstance(SHORT, str) and 0 < len(SHORT) <= 12, repr(SHORT))
st2, hd2, raw2 = call(MAC, 'GET', '/manifest.webmanifest')
check('M1 this Mac serves the same manifest', st2 == 200 and raw2 == raw and hd2.get('content-type') == 'application/manifest+json', str(st2))
icons = man.get('icons') or []
for want in (('192x192', 'any'), ('512x512', 'any'), ('512x512', 'maskable')):
    i = next((i for i in icons if i.get('sizes') == want[0] and want[1] in (i.get('purpose') or 'any').split()), None)
    check('M1 an icon of %s for %s' % want, bool(i) and i.get('type') == 'image/png', json.dumps(icons))
for i in icons:
    st, hd, data = call(LAN, 'GET', i.get('src', '?'))
    try: w, h, ctype, rows = png(data)
    except (AssertionError, ValueError, struct.error, zlib.error) as e: w = h = ctype = rows = None; why = str(e)
    else: why = '%sx%s' % (w, h)
    check('M1 %s loads as a PNG of its stated size %s' % (i.get('src'), i.get('sizes')), st == 200 and hd.get('content-type') == 'image/png' and '%sx%s' % (w, h) == i.get('sizes'), '%s %s %s' % (st, hd.get('content-type'), why))
    if 'maskable' in (i.get('purpose') or '') and rows:          # (the safe zone: a circle of 40 % of the side around the centre; the corners are cut away on Android)
        bpp = 3 if ctype == 2 else 4; r2 = (0.4 * w) ** 2; c = (w - 1) / 2; out = 0; ink = 0
        for y, row in enumerate(rows):
            for x in range(w):
                px = row[x * bpp:x * bpp + 3]
                if min(px) < 235:          # (ink, not the white ground)
                    ink += 1; out += (x - c) ** 2 + (y - c) ** 2 > r2
        check('M1 the maskable icon\'s mark is inside its safe zone', ink > 500 and out == 0, '%d of %d ink pixels outside' % (out, ink))

# M2 the iPhone's icon
st, hd, data = call(LAN, 'GET', '/apple-touch-icon.png')
try: w, h, ctype, rows = png(data); opaque = ctype == 2 or all(row[k] == 255 for row in rows for k in range(3, len(row), 4))
except (AssertionError, ValueError, struct.error, zlib.error): w = h = None; opaque = False
check('M2 /apple-touch-icon.png is a 180 x 180 PNG, opaque', st == 200 and hd.get('content-type') == 'image/png' and (w, h) == (180, 180) and opaque, '%s %s %s' % (st, (w, h), opaque))

# W1 the service worker
st, hd, sw = text(LAN, 'GET', '/sw.js')
code_only = re.sub(r'//[^\n]*', '', sw)
check('W1 /sw.js is served as JavaScript', st == 200 and hd.get('content-type') in ('application/javascript', 'text/javascript'), '%s %s' % (st, hd.get('content-type')))
bad = re.findall(r'\bcaches\b|\bCache\b|respondWith|indexedDB|\.put\(|addEventListener\(\s*[\'"]fetch', code_only)
check('W1 it holds no caching code (no Cache API, no respondWith, no fetch handler, no IndexedDB)', 'addEventListener' in code_only and not bad, repr(bad))
st, hd, app = text(LAN, 'GET', '/project-assets/app.js')
check('W1 app.js registers it only in a secure context, with scope /', st == 200 and hd.get('content-type') == 'application/javascript' and
      re.search(r'isSecureContext\s*&&[^;]*serviceWorker\.register\(\s*[\'"]/sw\.js[\'"]\s*,\s*\{\s*scope:\s*[\'"]/[\'"]', app) is not None, '%s %s' % (st, app[:120]))

# P1 the pages a phone opens
board_page = os.path.isfile(serve.PAGE)
st, _, body = text(MAC, 'GET', '/projects'); tags('the Projects page on this Mac', body, True)
st, hd, body = text(MAC, 'GET', '/p/folding-board/')          # (13 Dec: the board is a project like any other: it opens at its project path)
if board_page: tags('the board on this Mac', body, True)


class Page:          # (a project's page is the dashboard shell served through Handler.dashboard, as the board is: project_http.project_view)
    def _send(self, code, body, *a, **k): self.body = body
shell = Page(); serve.Handler.dashboard(shell, '<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover"><title>A project</title></head><body></body></html>', 'project-token', 'x')
tags('a project\'s page (Handler.dashboard)', shell.body, True)
st, hd, body = text(LAN, 'GET', '/projects')
check('P1 a phone that is not paired gets NOT_PAIRED with the field \'Enter the code shown on your Mac\'',
      st == 403 and 'Not paired' in body and re.search(r'<form method="post" action="/pair"><label for="short">Enter the code shown on your Mac</label><input id="short" name="short" required', body) is not None, str(st))
tags('the NOT_PAIRED page', body, False)
csp = hd.get('content-security-policy', '')
check('P1 the NOT_PAIRED page\'s policy lets the manifest and the icon load', "manifest-src 'self'" in csp and "img-src 'self'" in csp, csp)

# C1 the typed code: this Mac makes it
st, _, page = text(MAC, 'GET', '/projects'); token = meta(page, 'board-token')
post = lambda port, path, d, extra=None: text(port, 'POST', path, json.dumps(d), dict({'Content-Type': 'application/json', 'X-Board-Token': token or '', 'Origin': 'http://127.0.0.1:%d' % port}, **(extra or {})))
codes, stored = [], []          # (every code made here, and devices.json while it was pending: for C5)


def make():
    st, _, body = post(MAC, '/api/devices/pair', {})
    r = json.loads(body) if st == 201 else {}
    if r.get('short'): codes.append(r['short'])
    if r.get('links'): codes.append(r['links'][0].split('code=')[1])
    stored.append(open(W.DEVICES).read())
    return st, r


st, r = make()
short = r.get('short') or ''
check('C1 this Mac makes a pairing with 6 characters to type, easy to read (no 0, O, 1, I or L)', st == 201 and re.fullmatch(r'[2-9A-HJKMNP-Z]{6}', short) is not None and r.get('links') and r.get('exp'), '%s %r' % (st, short))


def typed(value, cookie=''):
    h = dict(FORM, Origin='http://127.0.0.1:%d' % LAN)
    if cookie: h['Cookie'] = cookie
    return text(LAN, 'POST', '/pair', 'short=' + value.replace(' ', '+'), h)


# C2 it pairs that browser exactly as the link does
st, hd, body = typed(short[:3].lower() + ' ' + short[3:].lower())
cookie = (hd.get('set-cookie') or '').split(';')[0]
check('C2 the code typed in lower case with a space pairs the device: PAIRED, its cookie set as by the link', st == 200 and 'Paired' in body and cookie.startswith(W.DEV_COOKIE + '=')
      and 'HttpOnly' in hd.get('set-cookie', '') and 'SameSite=Strict' in hd.get('set-cookie', ''), '%s %r' % (st, hd.get('set-cookie')))
tags('the PAIRED page', body, False)
refresh = re.search(r'http-equiv="refresh" content="\d+;url=([^"]+)"', body)
end, st, page = follow(LAN, refresh.group(1) if refresh else '?', cookie)
check('C2 then the Projects page opens on that device', end == '/projects' and st == 200 and meta(page, 'scope') == 'library', '%s %s' % (end, st))
tags('the Projects page on a paired phone', page, True)
st, _, board = text(LAN, 'GET', '/p/folding-board/', headers={'Cookie': cookie})
if board_page: tags('the board on a paired phone (/p/folding-board/)', board, True)
st, _, body = typed(short)
check('C2 the same code again is refused (one use): the field again', st == 403 and 'That code is not valid' in body and 'Enter the code shown on your Mac' in body, str(st))
st, _, body = text(LAN, 'POST', '/pair', 'code=' + r['links'][0].split('code=')[1], dict(FORM, Origin='http://127.0.0.1:%d' % LAN))
check('C2 the QR\'s link of the same pairing is spent too', st == 403 and 'Link not valid' in body, str(st))
st, _, body = post(LAN, '/api/devices/pair', {}, {'Cookie': cookie, 'X-Board-Token': meta(page, 'board-token') or ''})
check('C1 a paired phone cannot make a code', st == 403 and 'short' not in body, '%s %s' % (st, body[:100]))

# C3 the link spends the typed code; an expired code is refused
st, r = make()
st, hd, body = text(LAN, 'POST', '/pair', 'code=' + r['links'][0].split('code=')[1], dict(FORM, Origin='http://127.0.0.1:%d' % LAN))
check('C3 the QR\'s link pairs a device', st == 200 and 'Paired' in body, str(st))
st, _, body = typed(r['short'])
check('C3 then its typed code is spent', st == 403 and 'That code is not valid' in body, str(st))
st, r = make()
with W._devlock():
    d = json.load(open(W.DEVICES)); d['codes'][-1]['exp'] = time.time() - 1; W._devsave(d)
st, _, body = typed(r['short'])
check('C3 an expired code is refused (30 minutes, as the link)', st == 403 and 'That code is not valid' in body, str(st))
st, _, body = typed('ABCDEFGH')
check('C3 a wrong code shows the field again with why', st == 403 and 'That code is not valid' in body and '<input id="short"' in body, str(st))

# C4 after 5 wrong codes it waits
serve.TYPED.t.clear(); st, r = make(); right = r['short']
wrong = next(c for c in ('222222', '333333', '444444') if c != right)
seen = [typed(wrong)[0] for _ in range(5)]
st, hd, body = typed(right)
check('C4 5 wrong codes, then the right one waits too (Too many tries, wait 5 minutes)', seen == [403] * 5 and st == 429 and 'Wait 5 minutes' in body and W.DEV_COOKIE not in (hd.get('set-cookie') or ''), '%s %s' % (seen, st))
check('C4 nothing was spent while it waited', W.pair_exp(r['links'][0].split('code=')[1]) is not None)
check('C4 another address does not wait', not serve.TYPED.blocked('192.0.2.7'))
with serve.TYPED.lock: serve.TYPED.t = {k: [x - 300 for x in v] for k, v in serve.TYPED.t.items()}          # (5 minutes on)
st, hd, body = typed(right)
check('C4 5 minutes later the right code pairs', st == 200 and 'Paired' in body, str(st))

# C5 never in the server's log
events = (tmp / 'events.jsonl').read_text() if (tmp / 'events.jsonl').exists() else ''
said = OUT.copy.getvalue() + ERR.copy.getvalue()
check('C5 the codes are not in the event log (%d events)' % events.count('\n'), bool(codes) and not [c for c in codes if c in events], 'a code in events.jsonl')
check('C5 nor in the server\'s output', not [c for c in codes if c in said], 'a code printed')
check('C5 devices.json keeps hashes only (read while each code was pending)', all(re.search(r'"short": "[0-9a-f]{64}"', s) for s in stored) and not [c for c in codes for s in stored if c in s],
      '%d readings' % len(stored))

for s in (mac, lan): s.shutdown()
sys.stdout, sys.stderr = OUT.real, ERR.real
print('%d failed' % len(fails) if fails else 'ALL PASS', flush=True)
sys.exit(1 if fails else 0)
