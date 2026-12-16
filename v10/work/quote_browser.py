#!/usr/bin/env python3
"""quote_browser.py — the quote drivers' OWN browser (9 Dec 2026): headless Chrome on a dedicated profile folder (data/quote_browser/<service>, under
v10/work/data: git-ignored), driven over the DevTools protocol with the standard library only (Python 3.9+). Never the owner's Chrome, profile or
screen; nothing here signs in, creates an account, orders, pays or types personal data.

What a driver (quote_driver_pcbway.py, quote_driver_jlccnc.py) gets from here:
  Browser       start()/close(), goto, js, wait, settle, idle (the page's own calls answered), set_files (THE UPLOAD STEP: refused in a dry run), click,
                put (never an e-mail address or a phone number), screenshot, save_html, fetch_text (a GET of the service's own page, for a dry run)
  the guard     every request passes DevTools Fetch first. Always failed: trackers, chat, and the service's cart, order, checkout, payment and sign-in
                addresses (DENY). A POST or PUT may only reach the service's own hosts (POST_HOSTS): a file can only go to the shop it was approved for.
                In a dry run also: every upload address, every PUT, every multipart or file body, and every POST not on DRY_ALLOW (the service's
                read-only form calls: option lists, the site's own demo part's price). offline (the checks): only 127.0.0.1 answers, name lookups fail.
  Stop          the clear end states, str(e) = '<state>: <detail>': 'needs an account', 'manual quote only', 'form changed: field X missing',
                'not offered', 'blocked' (a captcha or a robot check), 'personal data', 'dry run'
  plan(it, files)  the approval record's parts: per part its model (STEP...), flat file (DXF), drawing (PDF of the same name) and spec from the
                fields: material, thickness_mm, qty (pieces a set), sets ('1,10'), threads, countersinks, inserts, bent, tolerance_mm, finish, remark;
                'key.part' overrides 'key' for one part; ship_to (default: BOARD_SHIP_TO, local settings), currency
  QuoteDriver   run(item, out, files) -> {lines, total, currency, status, reference, files, unpriced, shipping, lead_time, notes, ...} through the
                service's quote(b, parts, ctx); dry_run(process) -> the live form's selectors and the dry run's own checks; cli() for --dry-run"""
import os, sys, re, json, time, base64, socket, struct, threading, subprocess, hashlib, shutil, urllib.parse, urllib.request, datetime, contextlib
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

NEEDS_ACCOUNT, MANUAL, FORM_CHANGED, BLOCKED, NOT_OFFERED, DRY_RUN, PERSONAL, NO_PRICE, DRIVER_ERROR = (
    'needs an account', 'manual quote only', 'form changed', 'blocked', 'not offered', 'dry run', 'personal data', 'no price', 'driver error')
LOCAL_HOSTS = ('127.0.0.1', 'localhost', '[::1]', '::1')
TRACKERS = re.compile(r'^https?://([a-z0-9.-]+\.)?(google-analytics\.com|googletagmanager\.com|doubleclick\.net|googleadservices\.com|facebook\.(net|com)|'
                      r'hotjar\.(com|io)|clarity\.ms|bat\.bing\.com|linkedin\.com|licdn\.com|analytics\.tiktok\.com|ads-twitter\.com|criteo\.(com|net)|'
                      r'taboola\.com|outbrain\.com|yandex\.(ru|com)|cnzz\.com|growingio\.com|sensorsdata\.cn|redditstatic\.com|quantserve\.com|'
                      r'scorecardresearch\.com|go-mpulse\.net|akstat\.io|livechatinc\.com|files-text\.com)(/|:|$)', re.I)
UPLOADISH = re.compile(r'(upfile|upload|/file/|oss-[a-z0-9-]+\.aliyuncs\.com|\.s3[.-][a-z0-9-]*\.amazonaws\.com)', re.I)
FILE_BODY = re.compile(r'multipart/form-data|application/octet-stream|^model/|application/(step|pdf|dxf|x-step|sla|vnd\.ms-pki\.stl)', re.I)
EMAILISH = re.compile(r'[^\s@]+@[^\s@]+\.[A-Za-z]{2,}'); PHONEISH = re.compile(r'\+?\d[\d ()/-]{8,}\d')
SCALE = max(0.05, float(os.environ.get('BOARD_QUOTE_TIME_SCALE') or 1))          # (the fixture checks: shorter quiet periods; a live run: 1)


def pause(s): time.sleep(s * SCALE)


class Stop(RuntimeError):
    """a clear end state: str(e) is '<state>: <detail>' (the approvals queue shows it as the item's error); .result: the evidence kept so far"""
    def __init__(self, state, detail=''):
        self.state, self.detail, self.result = state, str(detail or ''), None
        super().__init__('%s: %s' % (state, self.detail) if self.detail else state)


class DryRunRefused(Stop):
    def __init__(self, what='the upload'):
        super().__init__(DRY_RUN, '%s refused: a dry run never uploads anything' % what)


def form_changed(field, where=''):
    return Stop(FORM_CHANGED, 'field %s missing%s' % (field, (' (' + where + ')') if where else ''))


# ---------------------------------------------------------------- Chrome and its DevTools socket (an RFC 6455 client: text frames, this Mac only)
def find_chrome():
    c = os.environ.get('BOARD_CHROME') or os.environ.get('CHROME_BIN')
    for p in ([c] if c else []) + ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Chromium.app/Contents/MacOS/Chromium']:
        if p and os.path.isfile(p) and os.access(p, os.X_OK): return p
    for n in ('google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser'):
        p = shutil.which(n)
        if p: return p
    raise Stop(BLOCKED, 'no Chrome or Chromium on this computer (BOARD_CHROME): the quote drivers drive their own headless Chrome')


def profile_dir(service):
    """the driver's own Chrome profile: data/quote_browser/<service> (BOARD_QUOTE_PROFILE: another root, for the checks)"""
    import common as W
    root = os.environ.get('BOARD_QUOTE_PROFILE') or os.path.join(W.DATA, 'quote_browser')
    return os.path.join(root, re.sub(r'[^a-z0-9_]', '_', service.lower()))


def _mask(data, key):
    n = len(data)
    if not n: return b''
    k = (key * (n // 4 + 1))[:n]
    return (int.from_bytes(data, 'big') ^ int.from_bytes(k, 'big')).to_bytes(n, 'big')


class _Socket:
    def __init__(self, url, timeout=20):
        u = urllib.parse.urlsplit(url)
        if u.scheme != 'ws' or u.hostname not in LOCAL_HOSTS: raise ValueError('DevTools on this Mac only: %s' % url[:80])
        self.sock = socket.create_connection((u.hostname, u.port), timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall(('GET %s HTTP/1.1\r\nHost: %s:%d\r\nUpgrade: websocket\r\nConnection: Upgrade\r\nSec-WebSocket-Key: %s\r\n'
                           'Sec-WebSocket-Version: 13\r\n\r\n' % (u.path + ('?' + u.query if u.query else ''), u.hostname, u.port, key)).encode())
        head = b''
        while b'\r\n\r\n' not in head:
            c = self.sock.recv(4096)
            if not c: raise ConnectionError('DevTools closed the handshake')
            head += c
        head, rest = head.split(b'\r\n\r\n', 1)
        want = base64.b64encode(hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest())
        if b' 101 ' not in head.split(b'\r\n')[0] + b' ' or want not in head: raise ConnectionError('DevTools refused the WebSocket: %r' % head[:120])
        self.buf = bytearray(rest); self.wlock = threading.Lock(); self.sock.settimeout(None)

    def _frame(self, op, data):
        h = bytearray([0x80 | op]); n = len(data); k = os.urandom(4)
        if n < 126: h.append(0x80 | n)
        elif n < 65536: h.append(0x80 | 126); h += struct.pack('>H', n)
        else: h.append(0x80 | 127); h += struct.pack('>Q', n)
        with self.wlock: self.sock.sendall(bytes(h) + k + _mask(data, k))

    def send(self, text): self._frame(0x1, text.encode('utf-8'))

    def _read(self, n):
        while len(self.buf) < n:
            c = self.sock.recv(max(1 << 16, n - len(self.buf)))
            if not c: raise ConnectionError('DevTools closed the connection')
            self.buf += c
        out = bytes(self.buf[:n]); del self.buf[:n]; return out

    def recv(self):
        msg = bytearray()
        while True:
            b0, b1 = self._read(2); op = b0 & 0x0f; n = b1 & 0x7f
            if n == 126: n = struct.unpack('>H', self._read(2))[0]
            elif n == 127: n = struct.unpack('>Q', self._read(8))[0]
            key = self._read(4) if b1 & 0x80 else None
            data = self._read(n)
            if key: data = _mask(data, key)
            if op == 0x8: raise ConnectionError('DevTools closed the WebSocket')
            if op == 0x9: self._frame(0xA, data); continue
            if op == 0xA: continue
            msg += data
            if b0 & 0x80: return msg.decode('utf-8', 'replace')

    def close(self):
        try: self._frame(0x8, b'')
        except OSError: pass
        try: self.sock.close()
        except OSError: pass


class Browser:
    """one headless Chrome on its own profile (one run at a time: a lock beside the folder), one page, the request guard, the evidence log"""
    W, H = 1440, 1000

    def __init__(self, profile, dry_run=False, offline=False, deny=(), keep=None, log=None, language='en-US', dry_allow=(), post_hosts=None, lock_wait=1800):
        self.profile, self.dry_run, self.offline, self.lock_wait = profile, bool(dry_run), bool(offline), lock_wait
        self.deny = [(re.compile(d[0], re.I), d[1]) if isinstance(d, tuple) else (re.compile(d, re.I), 'denied') for d in deny]
        self.dry_allow = [re.compile(p, re.I) for p in dry_allow]
        self.post_hosts = [re.compile(h, re.I) for h in post_hosts] if post_hosts else None
        self.keep = re.compile(keep, re.I) if isinstance(keep, str) else keep
        self.log = log or (lambda s: None); self.language = language
        self.proc = self.ws = self.reader = self.lockf = self.stderr = None; self.n = 0; self.wait_for = {}; self.lock = threading.Lock()
        self.events, self.blocked, self.requests, self.responses, self.errors, self.dialogs, self.uploads = [], [], [], [], [], [], []
        self._bodies = {}; self.inflight = {}; self.last_net = time.time(); self.dead = None

    # ---- life
    def start(self):
        import fcntl
        chrome = find_chrome(); os.makedirs(self.profile, exist_ok=True)
        self.lockf = open(self.profile.rstrip(os.sep) + '.lock', 'w'); t0 = time.time()
        while True:
            try: fcntl.flock(self.lockf, fcntl.LOCK_EX | fcntl.LOCK_NB); break
            except OSError:
                if time.time() - t0 > self.lock_wait: self.lockf.close(); self.lockf = None; raise Stop(BLOCKED, 'another quote run still uses this browser profile (%s)' % self.profile)
                time.sleep(1)
        for f in ('DevToolsActivePort', 'SingletonLock', 'SingletonSocket', 'SingletonCookie'):          # (we hold the lock: these are a crashed run's)
            try: os.remove(os.path.join(self.profile, f))
            except OSError: pass
        args = [chrome, '--headless=new', '--remote-debugging-port=0', '--remote-debugging-address=127.0.0.1', '--user-data-dir=' + self.profile,
                '--no-first-run', '--no-default-browser-check', '--disable-background-networking', '--disable-component-update', '--disable-sync',
                '--disable-default-apps', '--disable-extensions', '--disable-features=Translate,OptimizationHints,MediaRouter,AutofillServerCommunication',
                '--disable-client-side-phishing-detection', '--metrics-recording-only', '--no-pings', '--password-store=basic', '--use-mock-keychain',
                '--mute-audio', '--hide-scrollbars', '--lang=' + self.language, '--window-size=%d,%d' % (self.W, self.H), '--use-angle=swiftshader',
                '--enable-unsafe-swiftshader']
        if self.offline: args.append('--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1 , EXCLUDE localhost')
        args.append('about:blank')
        self.stderr = open(os.path.join(self.profile, 'chrome.log'), 'ab')
        self.proc = subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=self.stderr, start_new_session=True)
        port = None; t0 = time.time()
        while time.time() - t0 < 30 and port is None:
            if self.proc.poll() is not None: self.close(); raise Stop(BLOCKED, 'Chrome stopped as it started (exit %s): see %s' % (self.proc.returncode, os.path.join(self.profile, 'chrome.log')))
            try:
                with open(os.path.join(self.profile, 'DevToolsActivePort')) as f: port = int(f.read().split('\n')[0])
            except (OSError, ValueError): time.sleep(0.1)
        if port is None: self.close(); raise Stop(BLOCKED, 'Chrome did not open its DevTools port within 30 s')
        page = None
        for _ in range(100):
            try:
                with urllib.request.urlopen('http://127.0.0.1:%d/json/list' % port, timeout=5) as r: L = json.load(r)
                page = next((t for t in L if t.get('type') == 'page' and t.get('webSocketDebuggerUrl')), None)
            except (OSError, ValueError): page = None
            if page: break
            time.sleep(0.1)
        if not page: self.close(); raise Stop(BLOCKED, 'Chrome has no page to drive')
        self.ws = _Socket(page['webSocketDebuggerUrl'])
        self.reader = threading.Thread(target=self._read_loop, daemon=True); self.reader.start()
        self.call('Page.enable'); self.call('Runtime.enable'); self.call('Network.enable', maxPostDataSize=4096)
        self.call('Fetch.enable', patterns=[{'urlPattern': '*', 'requestStage': 'Request'}])
        self.call('Emulation.setDeviceMetricsOverride', width=self.W, height=self.H, deviceScaleFactor=1, mobile=False)
        ua = self.call('Browser.getVersion').get('userAgent', '')
        if 'Headless' in ua: self.call('Network.setUserAgentOverride', userAgent=ua.replace('HeadlessChrome', 'Chrome'), acceptLanguage=self.language + ',en;q=0.8')
        self.call('Page.setDownloadBehavior', behavior='deny')
        return self

    def close(self):
        try:
            if self.ws and not self.dead: self.call('Browser.close', _t=5)
        except Exception: pass
        if self.ws: self.ws.close()
        if self.proc:
            try: self.proc.wait(timeout=8)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                try: self.proc.wait(timeout=5)
                except subprocess.TimeoutExpired: pass
        for f in (self.stderr, self.lockf):
            try:
                if f: f.close()
            except OSError: pass
        self.ws = self.proc = self.lockf = None

    def __enter__(self): return self.start()

    def __exit__(self, *a): self.close()

    # ---- the protocol
    def _read_loop(self):
        try:
            while True:
                m = json.loads(self.ws.recv())
                if 'id' in m:
                    w = self.wait_for.pop(m['id'], None)
                    if w: w[1].append(m); w[0].set()
                    continue
                meth, p = m.get('method'), m.get('params') or {}
                if meth == 'Fetch.requestPaused': self._guard(p)
                elif meth == 'Network.requestWillBeSent':
                    if p.get('type') in ('XHR', 'Fetch'): self.inflight[p['requestId']] = time.time(); self.last_net = time.time()
                elif meth in ('Network.loadingFinished', 'Network.loadingFailed'):
                    if self.inflight.pop(p.get('requestId'), None) is not None: self.last_net = time.time()
                    if meth == 'Network.loadingFinished' and p.get('requestId') in self._bodies: self._body(p['requestId'])
                elif meth == 'Network.responseReceived': self._response(p)
                elif meth == 'Runtime.exceptionThrown': self.errors.append((((p.get('exceptionDetails') or {}).get('exception') or {}).get('description') or str(p))[:300])
                elif meth == 'Page.javascriptDialogOpening':
                    self.dialogs.append(p.get('message', '')[:300]); self._send('Page.handleJavaScriptDialog', accept=p.get('type') == 'alert')
                elif meth in ('Page.loadEventFired', 'Page.frameNavigated', 'Inspector.detached', 'Target.targetCrashed'):
                    self.events.append((time.time(), meth, (p.get('frame') or {}).get('url', '') if meth == 'Page.frameNavigated' else ''))
        except Exception as e:
            self.dead = str(e) or type(e).__name__
            for w in list(self.wait_for.values()): w[0].set()

    def _send(self, method, **params):
        with self.lock: self.n += 1; i = self.n
        self.ws.send(json.dumps(dict(id=i, method=method, params=params)))
        return i

    def call(self, method, _t=60, **params):
        if self.dead: raise Stop(BLOCKED, 'the browser went away: %s' % self.dead)
        ev, box = threading.Event(), []
        with self.lock: self.n += 1; i = self.n; self.wait_for[i] = (ev, box)
        self.ws.send(json.dumps(dict(id=i, method=method, params=params)))
        if not ev.wait(_t): self.wait_for.pop(i, None); raise Stop(BLOCKED, 'the browser did not answer %s within %d s' % (method, _t))
        if not box: raise Stop(BLOCKED, 'the browser went away: %s' % self.dead)
        m = box[0]
        if 'error' in m: raise RuntimeError('%s: %s' % (method, m['error'].get('message')))
        return m.get('result') or {}

    def decide(self, url, meth='GET', ctype=''):
        """None: the request may go; else why it is failed (the guard's whole rule; the checks call it directly too)"""
        host = (urllib.parse.urlsplit(url).hostname or '').lower()
        if url.startswith(('data:', 'blob:', 'about:', 'chrome:', 'devtools:', 'chrome-extension:')): return None
        if self.offline and host not in LOCAL_HOSTS: return 'offline: only this Mac answers'
        if TRACKERS.match(url): return 'tracker or chat'
        for d, why in self.deny:
            if d.search(url): return why
        body = meth not in ('GET', 'HEAD', 'OPTIONS')
        if self.dry_run:
            if meth == 'PUT' or (body and FILE_BODY.search(ctype or '')): return 'dry run: no upload (%s %s)' % (meth, (ctype or '').split(';')[0] or 'body')
            if body and UPLOADISH.search(url): return 'dry run: no upload (%s)' % urllib.parse.urlsplit(url).path[:60]
            if body and not any(a.search(url) for a in self.dry_allow): return 'dry run: no %s' % meth
        if body and self.post_hosts is not None and host not in LOCAL_HOSTS and not any(h.search(host) for h in self.post_hosts):
            return '%s to %s: not the shop\'s own host' % (meth, host)
        return None

    def _guard(self, p):
        r = p.get('request') or {}; url = r.get('url', ''); meth = r.get('method', 'GET'); host = (urllib.parse.urlsplit(url).hostname or '').lower()
        h = {k.lower(): v for k, v in (r.get('headers') or {}).items()}; ct = h.get('content-type', '')
        why = self.decide(url, meth, ct)
        rec = dict(url=url[:300], method=meth, t=round(time.time(), 1))
        if meth not in ('GET', 'HEAD', 'OPTIONS'):
            rec.update(type=ct.split(';')[0][:60], body='(file body)' if FILE_BODY.search(ct) else (r.get('postData') or '')[:300])
        try:
            if why:
                rec['why'] = why; self.blocked.append(rec)
                self._send('Fetch.failRequest', requestId=p['requestId'], errorReason='BlockedByClient')
            else:
                if host not in LOCAL_HOSTS and not url.startswith('data:'): self.requests.append(dict(rec, resource=p.get('resourceType', '')))
                if meth not in ('GET', 'HEAD', 'OPTIONS') and (UPLOADISH.search(url) or FILE_BODY.search(ct)): self.uploads.append(rec)
                self._send('Fetch.continueRequest', requestId=p['requestId'])
        except OSError: pass

    def _response(self, p):
        res = p.get('response') or {}; url = res.get('url', '')
        if self.keep and self.keep.search(url) and p.get('type') in ('XHR', 'Fetch'):
            self._bodies[p['requestId']] = dict(url=url[:400], status=res.get('status'), t=round(time.time(), 1))

    def _body(self, rid):
        meta = self._bodies.pop(rid)
        def fetch():
            try:
                b = self.call('Network.getResponseBody', _t=20, requestId=rid)
                body = base64.b64decode(b['body']).decode('utf-8', 'replace') if b.get('base64Encoded') else b.get('body', '')
                try: meta['json'] = json.loads(body) if len(body) < 2000000 else None
                except ValueError: meta['text'] = body[:4000]
            except Exception as e: meta['error'] = str(e)[:200]
            self.responses.append(meta)
        threading.Thread(target=fetch, daemon=True).start()

    # ---- the page
    def goto(self, url, timeout=60):
        self.call('Page.navigate', url=url)
        return self.wait("document.readyState === 'complete' && location.href !== 'about:blank'", timeout)

    def js(self, expr, timeout=60):
        r = self.call('Runtime.evaluate', _t=timeout + 5, expression=expr, returnByValue=True, awaitPromise=True, timeout=timeout * 1000)
        if r.get('exceptionDetails'):
            d = r['exceptionDetails']; raise RuntimeError('page script: %s' % ((d.get('exception') or {}).get('description') or d.get('text') or d)[:400])
        return (r.get('result') or {}).get('value')

    def wait(self, expr, timeout=30, step=0.25):
        """the expression's first truthy value within the time, else None (a script error in the page counts as not yet)"""
        t0 = time.time()
        expr = '(()=>{const v=(%s);return (v&&typeof v==="object"&&v.nodeType)?true:v})()' % expr          # (an element counts as there)
        while True:
            try:
                v = self.js(expr, timeout=20)
                if v: return v
            except RuntimeError: pass
            if time.time() - t0 > timeout: return None
            time.sleep(step)

    def idle(self, quiet=1.5, timeout=60):
        """until no XHR or fetch of the page has been in flight for 'quiet' seconds (its own calls have answered); False at the timeout"""
        t0 = time.time(); quiet *= SCALE
        while time.time() - t0 < timeout:
            for k in [k for k, t in list(self.inflight.items()) if time.time() - t > 120]: self.inflight.pop(k, None)          # (a long poll does not hold the run)
            if not self.inflight and time.time() - self.last_net >= quiet: return True
            time.sleep(0.2)
        return False

    def settle(self, expr, timeout=60, quiet=1.5):
        """the expression's value once the page's calls have answered and the value stopped changing (a price still loading reads 'RFQ' first)"""
        t0, last = time.time(), object()
        while time.time() - t0 < timeout:
            self.idle(quiet, max(1, timeout - (time.time() - t0)))
            try: v = self.js(expr, timeout=20)
            except RuntimeError: v = None
            if v == last and not self.inflight: return v
            last = v; pause(0.6)
        return None if last is object() else last

    def element(self, expr):
        r = self.call('Runtime.evaluate', expression=expr, returnByValue=False)
        o = r.get('result') or {}
        if r.get('exceptionDetails') or o.get('subtype') != 'node': return None
        return o.get('objectId')

    def set_files(self, element_expr, paths):
        """THE UPLOAD STEP: give these files to a file field (a JS expression for the input, also inside a same-site frame) as a person picking them
        would; the page then sends them. Refused in a dry run, before anything is looked up."""
        if self.dry_run: raise DryRunRefused('the upload of %s' % ', '.join(os.path.basename(p) for p in paths))
        for p in paths:
            if not os.path.isfile(p): raise Stop(NOT_OFFERED, 'no file %s' % os.path.basename(p))
        oid = self.element(element_expr)
        if not oid: raise form_changed('the file upload', element_expr[:80])
        self.call('DOM.setFileInputFiles', files=[os.path.abspath(p) for p in paths], objectId=oid)
        return True

    def click(self, expr):
        """the element's own click() (jQuery, Vue and Element handlers take it); False when it is not there"""
        return bool(self.js('(()=>{const e=(%s);if(!e)return false;try{e.scrollIntoView({block:"center"})}catch(x){}e.click();return true})()' % expr))

    def put(self, expr, text):
        """type a value into a field: its own value setter, then input, keyup, change, blur. Never an e-mail address or a phone number."""
        text = str(text)
        if EMAILISH.search(text) or PHONEISH.search(text): raise Stop(PERSONAL, 'a value that looks like an e-mail address or a phone number is never typed into a shop\'s form')
        return self.js('(()=>{const e=(%s);if(!e)return null;e.focus();const d=Object.getOwnPropertyDescriptor(Object.getPrototypeOf(e),"value");d.set.call(e,%s);'
                       '["input","keyup","change","blur"].forEach(k=>e.dispatchEvent(new Event(k,{bubbles:true})));return e.value})()' % (expr, json.dumps(text)))

    def screenshot(self, path, max_height=7000):
        m = self.call('Page.getLayoutMetrics'); size = m.get('cssContentSize') or m.get('contentSize') or {}
        w, h = int(max(self.W, min(size.get('width') or self.W, 2400))), int(min(max(size.get('height') or self.H, self.H), max_height))
        r = self.call('Page.captureScreenshot', _t=90, format='png', captureBeyondViewport=True, clip=dict(x=0, y=0, width=w, height=h, scale=1))
        with open(path, 'wb') as f: f.write(base64.b64decode(r['data']))
        return path

    def save_html(self, path, note=''):
        html = self.js('document.documentElement ? document.documentElement.outerHTML : ""', timeout=60) or ''
        url = self.js('location.href') or ''
        head = '<!-- saved %s from %s by the quote driver (its own headless Chrome and profile; not signed in)%s -->\n' % (_now(), url, ('; ' + note) if note else '')
        with open(path, 'w', encoding='utf-8') as f: f.write(head + html)
        return path

    def fetch_text(self, path, timeout=30):
        """a GET of one of the service's own pages from the page's context (same site, its cookies): the text, or None"""
        return self.js('fetch(%s,{credentials:"same-origin"}).then(r=>r.ok?r.text():null).catch(()=>null)' % json.dumps(path), timeout=timeout)


# ---------------------------------------------------------------- the record's fields, prices
CURRENCY = {'$': 'USD', 'US$': 'USD', 'USD': 'USD', '€': 'EUR', 'EUR': 'EUR', '£': 'GBP', 'GBP': 'GBP', '¥': 'CNY', 'CNY': 'CNY', 'RMB': 'CNY'}


def money(text):
    """'$12.45', '€3.94', 'US$1,234.50', '12,45 €' -> (12.45, 'USD'); (None, '') when there is none"""
    s = str(text or '').replace('\xa0', ' ')
    m = re.search(r'(US\$|\$|€|£|¥|USD|EUR|GBP|CNY|RMB)\s*([0-9][0-9.,]*)', s)
    cur = num = None
    if m: cur, num = m.group(1), m.group(2)
    else:
        m = re.search(r'([0-9][0-9.,]*)\s*(€|\$|USD|EUR|GBP|£)', s)
        if m: num, cur = m.group(1), m.group(2)
    if not num: return None, ''
    if re.search(r',\d{2}$', num) and '.' not in num[-3:]: num = num.replace('.', '').replace(',', '.')
    else: num = num.replace(',', '')
    try: return round(float(num.rstrip('.')), 2), CURRENCY.get(cur, cur)
    except ValueError: return None, ''


COUNTRIES = {'DE': 'Germany', 'AT': 'Austria', 'CH': 'Switzerland', 'FR': 'France', 'NL': 'Netherlands', 'BE': 'Belgium', 'IT': 'Italy', 'ES': 'Spain', 'PL': 'Poland',
             'GB': 'United Kingdom', 'US': 'United States', 'CA': 'Canada', 'SE': 'Sweden', 'DK': 'Denmark', 'NO': 'Norway', 'FI': 'Finland', 'CZ': 'Czech Republic',
             'PT': 'Portugal', 'IE': 'Ireland', 'AU': 'Australia', 'JP': 'Japan', 'CN': 'China', 'LU': 'Luxembourg'}


DRY_COUNTRY = ('DE', 'Germany')          # (a dry run only reads the form: one fixed country, the one the saved forms in study/fixtures were read with)


def country(v):
    """'DE', 'de', 'Germany', 'Deutschland' -> ('DE', 'Germany'); nothing given: the delivery country in the local settings (BOARD_SHIP_TO)"""
    s = str(v or os.environ.get('BOARD_SHIP_TO') or '').strip()
    if not s: raise Stop(NOT_OFFERED, 'ship_to: no delivery country: give the item a ship_to field, or set BOARD_SHIP_TO in the local settings')
    if s.upper() == 'UK': s = 'GB'
    if s.upper() in COUNTRIES: return s.upper(), COUNTRIES[s.upper()]
    alias = {'deutschland': 'DE', 'österreich': 'AT', 'schweiz': 'CH', 'usa': 'US', 'united states of america': 'US', 'england': 'GB', 'the netherlands': 'NL'}
    k = alias.get(s.lower()) or next((c for c, n in COUNTRIES.items() if n.lower() == s.lower()), None)
    if not k: raise Stop(NOT_OFFERED, 'ship_to %s: a country code such as DE, or its English name' % s[:40])
    return k, COUNTRIES[k]


def field(fields, key, part, default=None):
    """a record field for one part: 'key.part' first (that part only), then 'key'"""
    for k in ('%s.%s' % (key, part), key):
        if k in fields and fields[k] not in (None, ''): return fields[k]
    return default


def _num(v, default=0.0):
    try: return float(str(v).replace(',', '.').strip())
    except (TypeError, ValueError): return default


def _int(v, default=0):
    if isinstance(v, bool): return int(v)
    try: return int(round(float(str(v).strip())))
    except (TypeError, ValueError): return default


def _yes(v):
    if isinstance(v, bool): return v
    s = str(v).strip().lower()
    return s in ('1', 'true', 'yes', 'y', 'ja', 'on') or (s not in ('no', 'false', 'n', 'nein', 'off', '') and _num(s, 0) > 0)


PROCESS = {'sheet': 'sheet', 'sheet metal': 'sheet', 'sheet_metal': 'sheet', 'laser': 'sheet', 'laser cutting': 'sheet', 'bent': 'sheet', 'bending': 'sheet',
           'flat': 'sheet', 'cnc': 'cnc', 'cnc machining': 'cnc', 'machining': 'cnc', 'milling': 'cnc', 'turning': 'cnc', '3d': 'print', '3d print': 'print',
           '3d printing': 'print', 'print': 'print', 'printing': 'print', 'fdm': 'print', 'sla': 'print', 'sls': 'print', 'mjf': 'print'}
MODEL_EXT = ('.step', '.stp', '.iges', '.igs', '.x_t', '.x_b', '.sldprt', '.stl', '.3mf', '.obj')
FLAT_EXT = ('.dxf', '.dwg')


def process_of(fields, files):
    p = str(fields.get('process') or '').strip().lower()
    if p in PROCESS: return PROCESS[p]
    for k, v in sorted(PROCESS.items(), key=lambda kv: -len(kv[0])):
        if p and k in p: return v
    if any(f['name'].lower().endswith(('.stl', '.3mf', '.obj')) for f in files): return 'print'
    return 'sheet'


def material_of(text):
    """the record's material in words -> (family, grade): ('aluminum', '6061-T6'), ('mild steel', '1018'), ('stainless steel', '304'), ('', '')"""
    s = str(text or '').lower().replace('aluminium', 'aluminum')
    g = re.search(r'\b(\d{4}(?:-[a-z]\d{1,4})?|s235\w*|q235|spcc|dc01|304l?|316l?|201|301|430|pla|petg|abs|asa|pa12|pa11|tpu|nylon|resin)\b', s)
    grade = g.group(1) if g else ''
    if 'stainless' in s or re.search(r'\b(304l?|316l?|201|301|430)\b', s): fam = 'stainless steel'
    elif 'alumin' in s or re.search(r'\b(5052|6061|5083|7075|6082|6063|1060|3003)\b', s): fam = 'aluminum'
    elif 'galvan' in s: fam = 'galvanized steel'
    elif 'steel' in s or re.search(r'\b(1018|1045|s235\w*|q235|spcc|dc01)\b', s): fam = 'mild steel'
    elif 'brass' in s: fam = 'brass'
    elif 'copper' in s: fam = 'copper'
    elif 'titan' in s: fam = 'titanium'
    elif re.search(r'pmma|acrylic', s): fam = 'pmma'
    elif re.search(r'\b(pla|petg|abs|asa|pa12|pa11|tpu|nylon|resin)\b', s): fam = 'plastic'
    else: fam = s.strip()
    return fam, (grade.upper() if grade[:1].isdigit() or grade[:1] in 'sq' else grade)


def quantities(fields, part):
    """the piece counts to price: qty (pieces for one set, default 1) times each of sets ('1,10' by default) -> [1, 10]; or qtys='2,20' (pieces)"""
    raw = field(fields, 'qtys', part)
    if raw not in (None, ''): out = [_int(x) for x in re.split(r'[,; ]+', str(raw)) if _int(x) > 0]
    else:
        base = max(1, _int(field(fields, 'qty', part, 1), 1))
        out = [base * s for s in [_int(x) for x in re.split(r'[,; ]+', str(field(fields, 'sets', part, '1,10'))) if _int(x) > 0] or [1]]
    out = list(dict.fromkeys(q for q in out if 0 < q <= 100000))
    if not out: raise Stop(NOT_OFFERED, 'quantities for %s: whole pieces' % part)
    return out[:4]


def personal_check(fields):
    """a text that could be typed into a shop's form never carries an e-mail address or a phone number"""
    for k, v in fields.items():
        if isinstance(v, str) and (EMAILISH.search(v) or PHONEISH.search(v)) and not re.match(r'^(qtys?|sets)(\.|$)', k):
            raise Stop(PERSONAL, 'field %s looks like an e-mail address or a phone number: it is never typed into a shop\'s form (nothing was sent)' % k)


def plan(it, files):
    """the parts of an approval record: per part its model file (STEP...), flat file (DXF), drawing (the PDF of the same name) and its spec"""
    fields = dict((it.get('sends') or {}).get('fields') or {}); personal_check(fields)
    names = list((it.get('why') or {}).get('parts') or []); order = [f['name'] for f in files]
    by = {}
    for f in files:
        stem, ext = os.path.splitext(f['name']); ext = ext.lower()
        key = re.sub(r'-r\d+$', '', stem)                         # (a project's component file: <component>-r<revision>.step)
        d = by.setdefault(key, dict(stem=key, model=None, flat=None, drawing=None, first=order.index(f['name'])))
        if ext in MODEL_EXT: d['model'] = d['model'] or f
        elif ext in FLAT_EXT: d['flat'] = d['flat'] or f
        elif ext == '.pdf': d['drawing'] = d['drawing'] or f
    parts = []
    for key, d in sorted(by.items(), key=lambda kv: kv[1]['first']):
        if not (d['model'] or d['flat']): continue                   # (a drawing goes with its part; it is never quoted alone)
        part = next((p for p in names if p == key), None) or next((p for p in names if p and p in key), None) or key
        fam, grade = material_of(field(fields, 'material', part, ''))
        thr, ins = field(fields, 'threads', part, 0), field(fields, 'inserts', part, 0)
        parts.append(dict(part=part, stem=key, model=d['model'], flat=d['flat'], drawing=d['drawing'], file=(d['model'] or d['flat']),
                          material=str(field(fields, 'material', part, '') or ''), family=fam, grade=grade, thickness=_num(field(fields, 'thickness_mm', part, 0), 0.0),
                          qtys=quantities(fields, part), threads=_int(thr, 1 if _yes(thr) else 0), countersinks=_int(field(fields, 'countersinks', part, 0), 0),
                          inserts=_int(ins, 1 if _yes(ins) else 0), bent=_yes(field(fields, 'bent', part, False)), tolerance=_num(field(fields, 'tolerance_mm', part, 0), 0.0),
                          finish=str(field(fields, 'finish', part, '') or ''), remark=str(field(fields, 'remark', part, '') or field(fields, 'note', part, '') or '')[:600]))
    if not parts: raise Stop(NOT_OFFERED, 'no part to quote: each part needs a 3D model (STEP) or a flat file (DXF)')
    return parts


def plain_finish(f):
    """'', 'none', 'none, deburred', 'standard', 'brushed', 'as cut' -> True (no surface treatment asked)"""
    return not re.sub(r'\b(none|no|deburr(ed)?|standard|default|as cut|brushed|raw|natural|-|,)\b', '', str(f or '').lower()).strip(' ,;.')


# ---------------------------------------------------------------- the shared driver
class QuoteDriver:
    """a service's driver. A subclass gives SERVICE, NAME, URLS {process: url}, SELECTORS {process: {name: JS expression}}, DENY [(pattern, why)],
    DRY_ALLOW [patterns], POST_HOSTS [host patterns], KEEP (its JSON answers kept as evidence), STATUS, and quote(b, parts, ctx) ->
    {lines, unpriced, shipping, lead_time, notes, readback}"""
    network = True
    SERVICE = NAME = STATUS = ''
    URLS, SELECTORS, DENY, DRY_ALLOW, POST_HOSTS, KEEP = {}, {}, (), (), None, None

    def __init__(self, offline=None, profile=None, urls=None, log=None, timeout=1800):
        self.offline = (os.environ.get('BOARD_QUOTE_OFFLINE') == '1') if offline is None else offline
        self.profile, self.urls, self.timeout = profile, dict(urls or {}), timeout
        self.log = log or (lambda s: print(s, flush=True))

    def url(self, process):
        u = self.urls.get(process) or os.environ.get('BOARD_QUOTE_URL_%s_%s' % (self.SERVICE.upper(), process.upper())) or self.URLS.get(process)
        if not u: raise Stop(NOT_OFFERED, '%s gives no instant price for %s here' % (self.NAME, {'print': '3D printing', 'cnc': 'CNC machining', 'sheet': 'sheet metal'}.get(process, process)))
        return u

    def browser(self, dry_run=False):
        return Browser(self.profile or profile_dir(self.SERVICE), dry_run=dry_run, offline=self.offline, deny=self.DENY, keep=self.KEEP,
                       log=self.log, dry_allow=self.DRY_ALLOW, post_hosts=self.POST_HOSTS)

    def missing(self, b, process, which=None, scope='document'):
        """the SELECTORS (of a process) the page does not have: [] when the form is as the driver knows it"""
        sel = self.SELECTORS.get(process) or {}
        names = [n for n in sel if which is None or n in which]
        got = b.js('(()=>{const S=%s,o={};for(const k in S){try{o[k]=!!(eval(S[k]))}catch(e){o[k]=false}}return o})()' % json.dumps({n: sel[n] for n in names})) or {}
        return [n for n in names if not got.get(n)]

    def gate(self, b):
        """a sign-in wall, a captcha or a robot check: a clear stop"""
        g = b.js(GATE_JS) or {}
        if g.get('captcha'): raise Stop(BLOCKED, '%s shows a captcha or a robot check (%s): no attempt to pass it' % (self.NAME, g['captcha']))
        if g.get('login'):
            try:
                import logins          # (12 Dec) a login saved in Settings, LOGINS: a driver with a sign-in step (check_login) signs in with it first
                saved = self.SERVICE in logins.saved()
            except Exception:
                saved = False
            can = callable(getattr(self, 'check_login', None))
            hint = ('; it still asks after the saved login signed in' if getattr(b, 'signed_in', False) else
                    '; a login is saved in Settings, LOGINS, but it could not be used' if saved and can else
                    '; a login is saved in Settings, LOGINS, but this driver has no sign-in step yet' if saved else
                    '; save a %s login in Settings, LOGINS to quote with it' % self.NAME if can else '')
            raise Stop(NEEDS_ACCOUNT, '%s asks to sign in before it shows a price (%s)%s' % (self.NAME, g['login'], hint))
        return g

    def evidence(self, b, ctx, tag):
        """the page as it is now: <service>_<tag>.html (its DOM) and .png (a screenshot of this driver's own headless browser), into the item's folder"""
        got = []
        for ext in ('html', 'png'):
            q = os.path.join(ctx['out'], '%s_%s.%s' % (self.SERVICE, re.sub(r'[^A-Za-z0-9_.-]', '_', tag)[:60], ext))
            try:
                if ext == 'html': b.save_html(q, ctx.get('note', ''))
                else: b.screenshot(q)
                got.append(os.path.basename(q))
            except Exception as e: self.log('evidence %s: %s' % (os.path.basename(q), e))
        ctx['evidence'] += [g for g in got if g not in ctx['evidence']]
        return got

    # ---- the live form, nothing uploaded
    def dry_run(self, process='sheet', out=None):
        out = out or _dry_folder(self.SERVICE); os.makedirs(out, exist_ok=True)
        rep = dict(service=self.SERVICE, process=process, at=_now(), dry_run=True)
        b = self.browser(dry_run=True)
        try:
            rep['url'] = self.url(process)
            b.start()
            try: b.set_files('document.querySelector("input[type=file]")', [__file__])
            except DryRunRefused as e: rep['upload_refused'] = str(e)
            rep['loaded'] = bool(b.goto(rep['url'], timeout=90)); b.idle(2, 45)
            rep['gate'] = self.gate(b)
            self.prepare(b, process, dict(out=out, dry=True, ship_to=DRY_COUNTRY[0], ship_to_name=DRY_COUNTRY[1], currency='', evidence=[], log=self.log, process=process))
            b.wait(self.ready_js(process), 45)
            rep['missing'] = self.missing(b, process); rep['selectors'] = sorted(self.SELECTORS.get(process) or {})
            extra = self.dry_extra(b, process) or {}
            rep['missing'] += extra.pop('missing', []); rep.update(extra)
            rep['page'] = os.path.basename(b.save_html(os.path.join(out, '%s_%s.html' % (self.SERVICE, process)), 'dry run: nothing uploaded'))
            rep['screenshot'] = os.path.basename(b.screenshot(os.path.join(out, '%s_%s.png' % (self.SERVICE, process))))
            rep['state'] = 'form changed' if rep['missing'] else 'ok'
            if rep['missing']: rep['error'] = str(form_changed(rep['missing'][0], 'live page'))
        except Stop as e: rep.update(state=e.state, error=str(e))
        finally:
            rep['blocked_requests'] = b.blocked[-80:]; rep['posts_sent'] = [r for r in b.requests if r['method'] not in ('GET', 'HEAD', 'OPTIONS')]
            rep['uploads_sent'] = list(b.uploads); rep['page_errors'] = b.errors[-10:]; rep['alerts'] = b.dialogs[-10:]; b.close()
        with open(os.path.join(out, '%s_%s.json' % (self.SERVICE, process)), 'w') as f: json.dump(rep, f, indent=1, ensure_ascii=False)
        rep['folder'] = out
        return rep

    def ready_js(self, process): return 'true'

    def prepare(self, b, process, ctx):
        """after the page loads: its cookie banner, the destination country (a service overrides)"""

    def dry_extra(self, b, process): return {}

    # ---- the approved item
    def run(self, it, out, files):
        parts = plan(it, files); fields = (it.get('sends') or {}).get('fields') or {}
        process = process_of(fields, files)
        code, cname = country(fields.get('ship_to') or fields.get('destination'))
        ctx = dict(item=it, out=out, process=process, url=self.url(process), ship_to=code, ship_to_name=cname, currency=str(fields.get('currency') or '').upper()[:3],
                   fields=fields, evidence=[], notes=[], log=self.log, t_end=time.time() + self.timeout, dry=False)
        b = self.browser(); res = None; err = None
        try:
            b.start()
            res = self.quote(b, parts, ctx)
        except Exception as e:          # (a clear stop, or a fault of this driver: either way the page as it was is kept)
            err = e if isinstance(e, Stop) else Stop(DRIVER_ERROR, '%s: %s' % (type(e).__name__, str(e)[:300]))
            if b.ws and not b.dead:
                try: self.evidence(b, ctx, 'stopped')
                except Exception: pass
        finally:
            answers, blocked, uploads, alerts = list(b.responses), list(b.blocked), list(b.uploads), list(b.dialogs); b.close()
        signed = bool(getattr(b, 'signed_in', False) or getattr(b, 'was_signed_in', False))          # (12 Dec: signed in with a saved login, Settings, LOGINS: no answer kept)
        if signed: answers, alerts = [], []
        record = dict(service=self.SERVICE, process=process, url=ctx['url'], ship_to=code, quoted_at=_now(), signed_in=signed, submitted=False, ordered=False,
                      uploads=uploads, blocked_requests=blocked[-80:], service_answers=answers[-60:], alerts=alerts[-20:], approval=it.get('id'),
                      fields=fields, evidence=ctx['evidence'])
        lines = (res or {}).get('lines') or []; unpriced = (res or {}).get('unpriced') or []
        if err is None and not lines:
            states = sorted({u['state'] for u in unpriced}) or [NO_PRICE]
            err = Stop(states[0] if len(states) == 1 else NO_PRICE, '; '.join('%s: %s' % (u['part'], u['why']) for u in unpriced)[:350] or 'no price was shown')
        if err is not None:
            with open(os.path.join(out, 'quote.json'), 'w') as f:
                json.dump(dict(record, status='failed', error=str(err), unpriced=unpriced, notes=ctx['notes']), f, indent=1, ensure_ascii=False)
            err.result = dict(service=self.SERVICE, status=str(err), lines=[], total=None, currency='', files=['quote.json'] + ctx['evidence'], unpriced=unpriced)
            raise err
        cur = lines[0]['currency']
        base = {}
        for l in lines:
            if l['level'] == 0: base[l['part']] = l
        total = round(sum(l['amount'] for l in base.values()), 2)
        by_level = {}
        for l in lines: by_level[str(l['sets'])] = round(by_level.get(str(l['sets']), 0) + l['amount'], 2)
        status = ((getattr(self, 'STATUS_SIGNED', '') if signed else '') or self.STATUS) + ('; not priced: %s' % ', '.join('%s (%s)' % (u['part'], u['state']) for u in unpriced) if unpriced else '')
        quote = dict(service=self.SERVICE, status=status, reference='', currency=cur, total=total, totals_by_sets=by_level, lines=lines, unpriced=unpriced,
                     ship_to=code, shipping=res.get('shipping') or {}, lead_time=res.get('lead_time') or '', notes=ctx['notes'], readback=res.get('readback') or {},
                     process=process, url=ctx['url'], quoted_at=record['quoted_at'], signed_in=signed, submitted=False, ordered=False,
                     note=('Read from %s\'s own quote page by the driver\'s headless Chrome (a fresh profile, signed in with the saved login for this quote '
                           'only; no page of the signed-in session was kept). Nothing was submitted, carted or ordered.' if signed else
                           'Read from %s\'s own quote page by the driver\'s headless Chrome (its own profile, not signed in). Nothing was submitted, carted or '
                           'ordered; no personal data was typed.') % self.NAME)
        with open(os.path.join(out, 'quote.json'), 'w') as f: json.dump(dict(record, **quote), f, indent=1, ensure_ascii=False)
        return dict(quote, files=['quote.json'] + ctx['evidence'])

    def quote(self, b, parts, ctx):
        raise NotImplementedError


def line(part, file, qty, sets, level, amount, currency, **kw):
    """one quote line: part, file, qty (pieces), sets (how many sets this quantity is), the amount for that many and its unit price"""
    return dict(dict(part=part, file=file, qty=qty, sets=sets, level=level, amount=round(amount, 2), unit=round(amount / qty, 4) if qty else None, currency=currency), **kw)


GATE_JS = r'''(()=>{const vis=e=>{if(!e)return false;const r=e.getBoundingClientRect(),s=getComputedStyle(e);return r.width>2&&r.height>2&&s.visibility!=='hidden'&&s.display!=='none'};
const t=(document.body&&document.body.innerText||'').slice(0,20000);
const fr=[...document.querySelectorAll('iframe')].find(f=>/captcha|challenge|turnstile|recaptcha|hcaptcha|geetest/i.test(f.src||'')&&vis(f));
const cap=fr?fr.src.slice(0,80):(/verify you are human|are you a robot|unusual traffic|access denied|too many requests|请完成安全验证|滑动验证/i.exec(t)||[''])[0];
const path=location.pathname+location.search;
const login=/\/(login|signin|sign-in|account\/login|passport)(\/|\?|\.|$)/i.test(path)||/^(login|passport)\./i.test(location.hostname)?path.slice(0,80):
  ([...document.querySelectorAll('input[type=password]')].some(vis)?'a password field is shown':'');
return {captcha:cap||'',login:login||'',url:location.href.slice(0,200),title:document.title.slice(0,120)}})()'''


def _now(): return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


def _dry_folder(service):
    import common as W
    return os.path.join(W.DATA, 'quote_browser', 'dry_runs', '%s_%s' % (time.strftime('%Y%m%d_%H%M%S'), service))


def cli(driver_cls, argv=None):
    """quote_driver_<service>.py --dry-run [--process sheet|cnc|print|all] [--out DIR] [--url URL] [--offline] [--json]: the live form, nothing uploaded"""
    import argparse
    ap = argparse.ArgumentParser(prog='quote_driver_%s.py' % driver_cls.SERVICE, description='%s quote driver. --dry-run: load the live quote form and check '
                                 'every selector; nothing is uploaded or submitted. A real quote runs only from the approvals queue.' % driver_cls.NAME)
    ap.add_argument('--dry-run', action='store_true', required=True)
    ap.add_argument('--process', default='all', choices=['all'] + sorted(driver_cls.URLS)); ap.add_argument('--out', default='')
    ap.add_argument('--url', default='', help='another copy of the form to check (a saved page served on this Mac)'); ap.add_argument('--offline', action='store_true')
    ap.add_argument('--json', action='store_true')
    o = ap.parse_args(argv)
    procs = sorted(driver_cls.URLS) if o.process == 'all' else [o.process]
    out = o.out or _dry_folder(driver_cls.SERVICE); worst = 0; reps = []
    for p in procs:
        d = driver_cls(offline=o.offline or None, urls={p: o.url} if o.url else None, log=lambda s: None)
        r = d.dry_run(p, out); reps.append(r)
        worst = max(worst, 0 if r.get('state') == 'ok' else 1 if r.get('state') == FORM_CHANGED else 2)
        if not o.json:
            print('%s %-6s %-14s %s' % (driver_cls.NAME, p, (r.get('state') or '?').upper(), r.get('url')))
            if r.get('error'): print('    ' + r['error'])
            if r.get('missing'): print('    missing: %s' % ', '.join(r['missing']))
            print('    %d selectors checked · upload step: %s · uploads sent: %d · POSTs sent (read-only allow-list): %d · requests the guard failed: %d' % (
                len(r.get('selectors') or []) + len(r.get('extra_checked') or []), 'REFUSED (dry run)' if r.get('upload_refused') else 'NOT REFUSED',
                len(r.get('uploads_sent') or []), len(r.get('posts_sent') or []), len(r.get('blocked_requests') or [])))
            for k in ('demo', 'account', 'country', 'note'):
                if r.get(k): print('    %s: %s' % (k, r[k] if isinstance(r[k], str) else json.dumps(r[k], ensure_ascii=False)[:300]))
    if o.json: print(json.dumps(reps, indent=1, ensure_ascii=False))
    else: print('evidence: %s' % out)
    return worst
