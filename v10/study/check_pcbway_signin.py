"""check_pcbway_signin.py (12 Dec 2026) — PCBWay's sign-in step (quote_driver_pcbway.py), against a local copy of its sign-in page
(fixtures/quote_drivers/pcbway_signin.html, recorded by the driver's read-only dry run of the live page) served by this check on 127.0.0.1.
Everything offline: Chrome's name lookups fail and only this Mac answers; a throw-away keychain made by logins.py's own helper; a made-up
login (no real account, no real password).
  P1 the request guard while the password is in the page: only the sign-in hosts answer, nothing is POSTed but the sign-in form to the sign-in
     address, the page's own session calls pass; the live addresses are PCBWay's own and a copy is used only offline and only on this Mac
  P2 Settings, LOGINS, Test with PCBWay's driver: signed in, then signed out; the password reached the shop once, in the sign-in POST, and in
     no other request; DevTools ran over a pipe (no port); the fresh profile is gone afterwards
  P3 a wrong password: "refused", with the page's own message (an e-mail address in it is hidden)
  P4 an approved quote with the saved login: read at the moment of quoting, signed in, then the form stops the run; no page or screenshot of
     the signed-in session is kept, the record says signed in, and no file, record or event holds the password
  P5 (the checker's case) offline, a local copy of the page and the owner's keychain: the keychain is not read (a test setting is on), the
     driver signs in only on PCBWay's own address, and an approved quote types nothing anywhere; only the driver's own file gets a login
  python3 v10/study/check_pcbway_signin.py        (macOS, Chrome; ~40 s)"""
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

STUDY = Path(__file__).resolve().parent
WORK = STUDY.parent / 'work'
FIX = STUDY / 'fixtures' / 'quote_drivers'
tmp = Path(tempfile.mkdtemp(prefix='pcbway-signin-check-'))
(tmp / 'data').mkdir()
os.environ.update(BOARD_WORK_DATA=str(tmp / 'data'), BOARD_WORK_EVENTS=str(tmp / 'events.jsonl'), BOARD_QUOTE_PROFILE=str(tmp / 'profiles'),
                  BOARD_QUOTE_OFFLINE='1', BOARD_QUOTE_TIME_SCALE='0.3', BOARD_QUOTE_DRIVERS='pcbway', BOARD_LOGINS_KEYSTORE='none',
                  BOARD_JOB_DIRECTORY=str(tmp / 'data' / 'jobs'), BOARD_QUOTE_REGISTERS=str(tmp / 'registers'))
for k in ('BOARD_LOGINS_TOOL', 'BOARD_LOGINS_PLATFORM', 'BOARD_JOB'):
    os.environ.pop(k, None)
sys.path.insert(0, str(WORK))
import quote_browser as Q  # noqa: E402
import quote_driver_pcbway as PW  # noqa: E402
import logins as L  # noqa: E402
KC = Path(L.throwaway_keychain(str(tmp)))
os.environ['BOARD_LOGINS_KEYSTORE'] = 'keychain:' + str(KC)
USER = 'owner@example.org'
SECRET = 'Made-up ' + secrets.token_urlsafe(14) + ' &+%"'          # (spaces, & + % and a quote: every way a form can encode it)
WRONG = 'Other-' + secrets.token_urlsafe(14)
FORMS = sorted(PW.secret_forms(SECRET) | PW.secret_forms(WRONG), key=len, reverse=True)
LOG, LOCK = [], threading.Lock()


class Shop(BaseHTTPRequestHandler):
    """the sign-in page and PCBWay's session calls on this Mac; every request is recorded (this check's own copy: it may keep bodies)"""
    def log_message(self, *a): pass

    def send(self, code, body=b'', ctype='text/html', headers=()):
        self.send_response(code)
        for k, v in headers: self.send_header(k, v)
        self.send_header('Content-Type', ctype); self.send_header('Content-Length', str(len(body))); self.end_headers(); self.wfile.write(body)

    def record(self, body=b''):
        with LOCK: LOG.append(dict(method=self.command, path=self.path, body=body.decode('utf-8', 'replace'), t=time.time()))

    def signed(self):
        return 'PCBWAYSESSION=ok' in (self.headers.get('Cookie') or '')

    def do_GET(self):
        self.record()
        u = urllib.parse.urlsplit(self.path); q = urllib.parse.parse_qs(u.query)
        cb = (q.get('callback') or ['cb'])[0]
        if u.path in ('/Member/Login', '/Member/Login/', '/'):
            return self.send(200, (FIX / 'pcbway_signin.html').read_bytes())
        if u.path == '/GetSessionP.aspx':
            data = dict(data=1, contactName='Owner Example', sid='s-123') if self.signed() else dict(data=0)
            return self.send(200, ('%s(%s)' % (cb, json.dumps(data))).encode(), 'application/javascript')
        if u.path == '/RemoveSessionP.aspx':
            return self.send(200, ('%s({"data":0})' % cb).encode(), 'application/javascript', [('Set-Cookie', 'PCBWAYSESSION=; Path=/; Max-Age=0')])
        if u.path.startswith('/member'):
            return self.send(200, b'<html><body><h1>My PCBWay</h1><p>Hi, Owner Example (owner@example.org)</p></body></html>')
        if u.path.startswith('/rapid-prototyping/manufacture'):          # (the quote form's copy, as check_quote_drivers serves it: here its 'changed' variant)
            return self.send(200, (FIX / 'pcbway_form.html').read_bytes())
        return self.send(404)

    def do_POST(self):
        body = self.rfile.read(int(self.headers.get('Content-Length') or 0)); self.record(body)
        if self.path.split('?')[0] in ('/web/GetSubMaterialNote/', '/member/CheckEU/'):
            return self.send(200, b'{}', 'application/json')
        if self.path.split('?')[0] == '/SetSession.aspx':
            f = urllib.parse.parse_qs(body.decode())
            if (f.get('Email') or [''])[0] == USER and (f.get('Pwd') or [''])[0] == SECRET and (f.get('act') or [''])[0] == 'login':
                return self.send(302, headers=[('Location', '/member/'), ('Set-Cookie', 'PCBWAYSESSION=ok; Path=/; HttpOnly')])
            return self.send(302, headers=[('Location', '/Member/Login?err=' + urllib.parse.quote('The email ' + USER + ' or the password is incorrect.'))])
        return self.send(404)


srv = ThreadingHTTPServer(('127.0.0.1', 0), Shop)
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = 'http://127.0.0.1:%d' % srv.server_address[1]
os.environ['BOARD_QUOTE_URL_PCBWAY_SIGNIN'] = BASE + '/Member/Login'
PASSED = []
TMPDIRS = []
_init = PW.SignInBrowser.__init__


def tracked_init(self, *a, **k):
    _init(self, *a, **k); TMPDIRS.append(self.tmpdir)
PW.SignInBrowser.__init__ = tracked_init


def ok(name):
    PASSED.append(name); print('PASS ' + name, flush=True)


def carriers(since=0):
    """the recorded requests that carry either made-up password, in any form"""
    return [r for r in LOG[since:] if any(f in r['path'] or f in r['body'] for f in FORMS)]


def leaks(root, where):
    for p in Path(root).rglob('*'):
        if p.is_file() and not p.name.endswith(L.KEYCHAIN_SUFFIX):
            b = p.read_bytes()
            for f in FORMS:
                assert f.encode() not in b, 'a password in ' + where + ': ' + str(p.relative_to(root))


try:
    # ---------------- P1 the request guard
    live = PW.PCBWay(offline=False)
    si = live.signin_urls()
    assert si == dict(page='https://www.pcbway.com/Member/Login', post='https://login.pcbway.com/SetSession.aspx', home='https://www.pcbway.com/',
                      hosts={'www.pcbway.com', 'login.pcbway.com'}), si
    os.environ['BOARD_QUOTE_URL_PCBWAY_SIGNIN'] = 'https://evil.example/Member/Login'
    assert PW.PCBWay(offline=True).signin_urls()['post'] == PW.SIGNIN_POST, 'a copy off this Mac is never used'
    os.environ['BOARD_QUOTE_URL_PCBWAY_SIGNIN'] = BASE + '/Member/Login'
    b = PW.SignInBrowser(None, deny=PW.PCBWay.DENY, post_hosts=PW.PCBWay.POST_HOSTS, keep=PW.PCBWay.KEEP, signin=si)
    b.arm(SECRET)
    assert b.decide('https://www.google.com/recaptcha/api.js').startswith('sign-in: only PCBWay')
    assert b.decide('https://pcbwayfile.s3.us-west-2.amazonaws.com/x.png').startswith('sign-in: only PCBWay')
    assert b.decide('https://www.pcbway.com/member/CheckEU/', 'POST').startswith('sign-in: nothing is sent')
    assert b.decide('https://login.pcbway.com/Login.aspx', 'POST').startswith('sign-in: nothing is sent')
    assert b.decide('https://login.pcbway.com/SetSession.aspx', 'POST', 'application/x-www-form-urlencoded') is None
    assert b._carries('https://www.pcbway.com/x?p=' + urllib.parse.quote_plus(SECRET), '') and b._carries('', 'Pwd=' + urllib.parse.quote_plus(SECRET))
    b.disarm()
    assert b.decide('https://login.pcbway.com/SetSession.aspx', 'POST') == 'sign-in', 'disarmed: the driver\'s own rule (no sign-in) holds again'
    assert b.decide('https://login.pcbway.com/GetSessionP.aspx?callback=x') is None and b.decide('https://login.pcbway.com/RemoveSessionP.aspx?callback=x') is None
    assert b.decide('https://member.pcbway.com/Order/AddToCartCNC/', 'POST') == 'cart, order or payment'
    shutil.rmtree(b.tmpdir, ignore_errors=True)
    ok('P1 while the password is in the page only www.pcbway.com and login.pcbway.com answer and the only POST is the sign-in form to '
       'login.pcbway.com/SetSession.aspx; a request carrying the password elsewhere is failed; cart, order and payment stay refused; a page copy '
       'off this Mac is ignored')

    # ---------------- P2 Settings, LOGINS, Test: signed in and out
    L.save('pcbway', USER, SECRET)
    n0 = len(LOG); seen_cmd = []
    _start = PW.SignInBrowser.start

    def watched_start(self):
        r = _start(self)
        seen_cmd.append(subprocess.run(['ps', '-o', 'command=', '-p', str(self.proc.pid)], capture_output=True, text=True).stdout)
        seen_cmd.append(os.path.exists(os.path.join(self.profile, 'DevToolsActivePort')))
        return r
    PW.SignInBrowser.start = watched_start
    s = L.test('pcbway')
    PW.SignInBrowser.start = _start
    t = s['logins'][0]['test']
    assert t['ok'] and t['level'] == 'signed-in' and 'Signed in to PCBWay' in t['text'], t
    posts = [r for r in LOG[n0:] if r['method'] == 'POST']
    assert [r['path'] for r in posts] == ['/SetSession.aspx'], posts
    assert [r['path'] for r in carriers(n0)] == ['/SetSession.aspx'], 'the password went to the sign-in address only, once'
    assert any(r['path'].startswith('/GetSessionP.aspx') for r in LOG[n0:]) and any(r['path'].startswith('/RemoveSessionP.aspx') for r in LOG[n0:]), 'checked, then signed out'
    assert '--remote-debugging-pipe' in seen_cmd[0] and '--remote-debugging-port' not in seen_cmd[0] and seen_cmd[1] is False, seen_cmd
    assert TMPDIRS and not any(os.path.exists(d) for d in TMPDIRS), 'the fresh profile is deleted'
    ok('P2 Test signed in to the copy of PCBWay\'s page and out again ("%s"); the password reached the shop once, in POST /SetSession.aspx, and '
       'in no other request; Chrome ran with --remote-debugging-pipe (no port, no DevToolsActivePort file); its fresh profile is gone' % t['text'][:60])

    # ---------------- P3 a wrong password
    L.save('pcbway', USER, WRONG)
    n0 = len(LOG)
    t = L.test('pcbway')['logins'][0]['test']
    assert not t['ok'] and t['level'] == 'refused' and 'PCBWay refused the saved login' in t['text'] and 'incorrect' in t['text'], t
    assert USER not in t['text'] and '(the user name)' in t['text'], 'the page\'s message, without the e-mail address'
    assert [r['path'] for r in carriers(n0)] == ['/SetSession.aspx']
    ok('P3 a wrong password: refused with the page\'s own message, the e-mail address hidden ("%s")' % t['text'])

    # ---------------- P4 an approved quote, signed in
    L.save('pcbway', USER, SECRET)
    step = tmp / 'plate.step'; step.write_text('ISO-10303-21; a fixture, not a part\n')
    files = [dict(name='plate.step', path=str(step))]
    it = dict(id='q-check', kind='quote_upload', service='pcbway', sends=dict(fields={'material': 'Aluminium 6061-T6'}), why=dict(parts=['plate']))
    out = tmp / 'out'; out.mkdir()
    n0 = len(LOG)
    drv = PW.PCBWay(offline=True, urls=dict(sheet=BASE + '/rapid-prototyping/manufacture/?type=3&variant=changed'), log=lambda s: None)
    try:
        drv.run(it, str(out), files); raise AssertionError('the changed form should stop the run')
    except Q.Stop as e:
        assert e.state == 'form changed', str(e)
    rec = json.loads((out / 'quote.json').read_text())
    assert rec['signed_in'] is True and rec['service_answers'] == [] and rec['status'] == 'failed', rec
    assert sorted(os.listdir(out)) == ['quote.json'], ('no page or screenshot of the signed-in session', os.listdir(out))
    assert any('no page or screenshot of the signed-in session was kept' in n for n in rec['notes']), rec['notes']
    assert [r['path'] for r in carriers(n0)] == ['/SetSession.aspx']
    assert [r['path'].split('?')[0] for r in LOG[n0:] if r['method'] == 'POST'][0] == '/SetSession.aspx', 'signed in before the form'
    assert any(r['path'].startswith('/RemoveSessionP.aspx') for r in LOG[n0:]), 'signed out when the run ended'
    assert L.listing()[0]['used'], 'the index records when the login was used for a quote'
    assert not any(os.path.exists(d) for d in TMPDIRS)
    leaks(tmp / 'data', 'the data folder'); leaks(out, 'the item\'s folder')
    ev = Path(os.environ['BOARD_WORK_EVENTS']).read_text()
    assert 'was used for a quote' in ev and not any(f in ev for f in FORMS)
    ok('P4 an approved quote read the saved login at the moment of quoting, signed in, then stopped at the changed form and signed out: the record says '
       'signed in, keeps no service answer, and the item\'s folder holds quote.json only (no page or screenshot of the signed-in session); '
       'no file, record or event holds the password')

    # ---------------- P5 offline, a local page, the owner's keychain: nothing read, nothing typed
    got = []
    _get = L.MacKeychain.get
    L.MacKeychain.get = lambda self, *a: got.append(self.path) or _get(self, *a)
    try:
        assert L.for_quote('pcbway') is None, 'a file that is not the PCBWay driver gets no login (even from a throw-away keychain)'
        os.environ['BOARD_LOGINS_KEYSTORE'] = ''          # (the default: this Mac's own Keychain)
        ks = L.keystore()
        assert not ks.ok and 'test setting' in ks.why, ks.why
        assert PW.PCBWay(offline=True).signin_urls()['post'] == PW.SIGNIN_POST, 'a local page only with a throw-away keychain'
        n0 = len(LOG)
        out5 = tmp / 'out5'; out5.mkdir()
        drv = PW.PCBWay(offline=True, urls=dict(sheet=BASE + '/rapid-prototyping/manufacture/?type=3&variant=changed'), log=lambda s: None)
        try: drv.run(dict(it, id='q-check5'), str(out5), files)
        except Q.Stop: pass
        assert not got, 'the keychain was read: %s' % got
        assert not [r for r in LOG[n0:] if r['method'] == 'POST' and r['path'].startswith('/SetSession')], 'nothing was sent to the local sign-in page'
        assert not carriers(n0), 'no request carried a password'
        t = L.test('pcbway')['logins'][0]['test']
        assert t['level'] == 'missing' and not got, t
    finally:
        L.MacKeychain.get = _get
        os.environ['BOARD_LOGINS_KEYSTORE'] = 'keychain:' + str(KC)
    ok('P5 offline with a local copy of the page and the owner\'s keychain: the keychain is not read ("%s"), the driver would sign in only on PCBWay\'s '
       'own address, an approved quote sent nothing to the copy, Test says "%s"; a file that is not the driver gets no login' % (ks.why[:60], t['text'][:50]))
finally:
    srv.shutdown()
    L.drop_keychain(KC)
    shutil.rmtree(tmp, ignore_errors=True)
print('%d/5 passed' % len(PASSED))
sys.exit(0 if len(PASSED) == 5 else 1)
