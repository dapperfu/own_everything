"""(13 Dec) A phone shows the whole platform, not one project: the default path is the Projects page, and the board, the example project, is a
project like any other, at its own project path. So '/' opens the Projects page on this Mac and on a paired device, and the board opens at its project
path, /p/folding-board/, on both.
Served from this checkout on throw-away data: a loopback listener (this Mac) and a Wi-Fi listener (serve.LanHandler) on 127.0.0.1.
  L1  a device pairs over the Wi-Fi (POST /pair with a code): the PAIRED page's button and its refresh lead to the Projects page
  L2  a paired device: '/' opens the Projects page; the board is /p/folding-board/; '/?board' (from earlier that day) and the board's history links
      lead there
  L3  a device that is not paired gets 'Not paired' for '/', '/projects' and '/?board', and nothing of the board at /p/folding-board/
  L4  this Mac: '/' opens the Projects page; the board is /p/folding-board/ (the server names it so: the board's model link); '/?board', an old board
      address with its query ('/?brief=open') and the board's history and model links lead there
  L5  the Projects page carries the dashboard's token (its DEVICES panel): with it this Mac makes a pairing code and removes a device; a paired device
      cannot make a code; a removed device opens nothing any more
Run: python3 v10/study/check_phone_landing.py"""
import http.client
import json
import os
import re
import sys
import tempfile
import threading
from pathlib import Path
from urllib.parse import urlsplit

WORK = Path(__file__).resolve().parents[1] / 'work'
tmp = Path(tempfile.mkdtemp(prefix='phone-landing-'))
os.environ.update(BOARD_WORK_DATA=str(tmp / 'data'), BOARD_WORK_EVENTS=str(tmp / 'events.jsonl'), BOARD_CONSOLE='off')
sys.path.insert(0, str(WORK))
import common as W  # noqa: E402
import projects as P  # noqa: E402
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


def call(port, method, path, body=None, headers=None):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=60)
    h = {'Host': '127.0.0.1:%d' % port, 'User-Agent': UA}
    h.update(headers or {})
    c.request(method, path, body, h)
    r = c.getresponse(); data = r.read(); c.close()
    return r.status, {k.lower(): v for k, v in r.getheaders()}, data.decode('utf-8', 'replace')


def follow(port, path, cookie=''):
    """GET path, following redirects as a browser does; -> (the last path, its status, its body)"""
    for _ in range(5):
        st, hd, body = call(port, 'GET', path, headers={'Cookie': cookie} if cookie else None)
        if st not in (301, 302, 303, 307, 308): return path, st, body
        u = urlsplit(hd['location']); path = u.path + ('?' + u.query if u.query else '')
    return path, st, body


def meta(body, name):
    m = re.search(r'<meta name="%s" content="([^"]*)"' % re.escape(name), body)
    return m.group(1) if m else None


board_page = os.path.isfile(serve.PAGE)          # (the board's exported page; without it the board's address shows the Projects page)
is_board = lambda st, body: st == 200 and meta(body, 'board-token') == serve.TOKEN
BOARD = '/p/folding-board/'          # (the board's project path, as every project's)

# L1 pairing over the Wi-Fi
code, _ = W.pair_code()
st, _, body = call(LAN, 'GET', '/pair?code=' + code)
check('L1 the pairing link shows PAIR THIS DEVICE', st == 200 and 'PAIR THIS DEVICE' in body, str(st))
st, hd, body = call(LAN, 'POST', '/pair', 'code=' + code, {'Content-Type': 'application/x-www-form-urlencoded', 'Sec-Fetch-Site': 'same-origin'})
cookie = (hd.get('set-cookie') or '').split(';')[0]
check('L1 the device is paired (its cookie set)', st == 200 and cookie.startswith(W.DEV_COOKIE + '=') and len(cookie) > 40, '%s %r' % (st, hd.get('set-cookie')))
button = re.search(r'<a class="b" href="([^"]+)"', body); refresh = re.search(r'http-equiv="refresh" content="\d+;url=([^"]+)"', body)
for what, target in (('button', button and button.group(1)), ('refresh', refresh and refresh.group(1))):
    end, st, page = follow(LAN, target or '?', cookie)
    check('L1 the PAIRED page\'s %s leads to the Projects page' % what, end == '/projects' and st == 200 and meta(page, 'scope') == 'library', '%s -> %s %s' % (target, end, st))

# L2 a paired device: '/' opens the Projects page, the board is /p/folding-board/
st, hd, _ = call(LAN, 'GET', '/', headers={'Cookie': cookie})
check('L2 a paired device\'s / opens the Projects page', st in (302, 303) and hd.get('location') == '/projects', '%s %s' % (st, hd.get('location')))
end, st, page = follow(LAN, '/projects', cookie)
check('L2 the Projects page opens on the paired device', end == '/projects' and st == 200 and meta(page, 'scope') == 'library', '%s %s' % (end, st))
st, hd, page = call(LAN, 'GET', BOARD, headers={'Cookie': cookie})
check('L2 the board is /p/folding-board/ on the paired device', is_board(st, page) if board_page else (st == 302 and hd.get('location') == '/projects'), '%s %s' % (st, hd.get('location')))
st, hd, _ = call(LAN, 'GET', '/?board', headers={'Cookie': cookie})
check('L2 /?board (from earlier that day) leads to /p/folding-board/', st == 302 and hd.get('location') == BOARD, '%s %s' % (st, hd.get('location')))
st, hd, _ = call(LAN, 'GET', '/p/folding-board/history', headers={'Cookie': cookie})
check('L2 a link into the board\'s history leads to /p/folding-board/#…', st == 302 and (hd.get('location') or '').startswith(BOARD + '#ws='), '%s %s' % (st, hd.get('location')))

# L3 not paired: no data
for path in ('/', '/projects', '/?board'):
    st, _, body = call(LAN, 'GET', path)
    check('L3 not paired: %s says Not paired' % path, st == 403 and 'Not paired' in body, str(st))
st, _, body = call(LAN, 'GET', BOARD)
check('L3 not paired: the board\'s page opens nothing', st == 403 and serve.TOKEN not in body and 'board-token' not in body, str(st))

# L4 this Mac: '/' opens the Projects page, the board is /p/folding-board/
st, hd, _ = call(MAC, 'GET', '/')
check('L4 this Mac\'s / opens the Projects page', st in (302, 303) and hd.get('location') == '/projects', '%s %s' % (st, hd.get('location')))
end, st, page = follow(MAC, '/')
check('L4 this Mac: the Projects page opens', end == '/projects' and st == 200 and meta(page, 'scope') == 'library', '%s %s' % (end, st))
st, hd, page = call(MAC, 'GET', BOARD)
check('L4 this Mac: the board is /p/folding-board/', is_board(st, page) if board_page else (st == 302 and hd.get('location') == '/projects'), '%s %s' % (st, hd.get('location')))
for old, new in (('/?board', BOARD), ('/?brief=open', BOARD + '?brief=open'), ('/p/folding-board/model', BOARD)):
    st, hd, _ = call(MAC, 'GET', old)
    check('L4 this Mac: %s leads to %s' % (old, new), st == 302 and hd.get('location') == new, '%s %s' % (st, hd.get('location')))
st, hd, _ = call(MAC, 'GET', '/p/folding-board/history')
check('L4 this Mac: a link into the board\'s history leads to /p/folding-board/#…', st == 302 and (hd.get('location') or '').startswith(BOARD + '#ws='), '%s %s' % (st, hd.get('location')))
st, _, body = call(MAC, 'GET', BOARD + 'detail')
check('L4 the server names the board\'s page /p/folding-board/ (its model link)', st == 200 and json.loads(body).get('model') == BOARD, '%s %s' % (st, body[:120]))

# L5 the Projects page's DEVICES panel: the dashboard's token there; pair (this Mac only) and remove
st, _, page = call(MAC, 'GET', '/projects'); token = meta(page, 'board-token')
check('L5 the Projects page carries the dashboard\'s token', st == 200 and token == serve.TOKEN, repr(token and token[:6]))
post =lambda port, path, d, extra=None: call(port, 'POST', path, json.dumps(d), dict({'Content-Type': 'application/json', 'X-Board-Token': token or '',
                                                                                     'Origin': 'http://127.0.0.1:%d' % port}, **(extra or {})))
st, _, body = post(MAC, '/api/devices/pair', {})
reply = json.loads(body) if st == 201 else {}
check('L5 this Mac makes a pairing code with it', st == 201 and len(reply.get('links') or []) == 2 and 'code=' in reply['links'][0] and reply.get('exp'), '%s %s' % (st, body[:120]))
st, _, body = call(LAN, 'GET', '/api/devices', headers={'Cookie': cookie}); listing = json.loads(body) if st == 200 else {}
me = listing.get('me')
check('L5 the paired device sees itself (me) and is not this Mac', st == 200 and me and listing.get('mac') is False and any(d['id'] == me for d in listing['devices']), body[:160])
st, _, page = call(LAN, 'GET', '/projects', headers={'Cookie': cookie}); lan_token = meta(page, 'board-token')
st, _, body = post(LAN, '/api/devices/pair', {}, {'Cookie': cookie, 'X-Board-Token': lan_token or ''})
check('L5 a paired device cannot make a pairing code', st == 403 and 'made on the Mac' in body, '%s %s' % (st, body[:120]))
st, _, body = post(MAC, '/api/devices/revoke', {'id': me})
check('L5 this Mac removes the device with it', st == 200 and not any(d['id'] == me for d in json.loads(body)['devices']), '%s %s' % (st, body[:120]))
st, _, body = call(LAN, 'GET', '/projects', headers={'Cookie': cookie})
check('L5 the removed device opens nothing any more', st == 403 and 'Not paired' in body, str(st))

for s in (mac, lan): s.shutdown()
print('%d failed' % len(fails) if fails else 'ALL PASS', flush=True)
sys.exit(1 if fails else 0)
