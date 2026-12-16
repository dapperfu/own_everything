#!/usr/bin/env python3
"""quote_driver_pcbway.py — PCBWay's automatic price for an APPROVED quote item of the approvals queue (9 Dec 2026). Its own headless Chrome and
profile (quote_browser.py); never makes an account, carts, orders, pays or types personal data. Never run it by hand on an item: the
approvals executor runs it after the owner's APPROVE. By hand only:   python3 v10/work/quote_driver_pcbway.py --dry-run [--process sheet|cnc|print]
(loads the live form and checks every selector; the upload step refuses to run; nothing is uploaded).
(12 Dec) SIGNING IN: with a login saved for PCBWay in Settings, LOGINS, a run reads it at the moment of quoting (logins.for_quote), signs in on
PCBWay's own sign-in page in a fresh profile driven over a DevTools pipe (SignInBrowser: the password goes only to login.pcbway.com/SetSession.aspx),
quotes, signs out, and keeps no page, screenshot or answer of the signed-in session; Settings' Test signs in and out (check_login). By hand:
  python3 v10/work/quote_driver_pcbway.py --sign-in-dry-run [--out DIR]   (the live sign-in page, read only: nothing typed, nothing sent)

Its forms (rapid-prototyping/manufacture): sheet metal ?type=3 (laser cut and bent), CNC ?type=1, 3D printing ?type=2. One page for the whole item:
  1. the form; a sign-in wall or a captcha stops the run ('needs an account', 'blocked'); a selector it needs that is gone: 'form changed: field X missing'
  2. per part: its model (STEP; a DXF only when there is no STEP) into the form's own upload field; PCBWay adds a row and prices it. A row that
     stays 'RFQ' (or 'Customized quote') is 'manual quote only' (a DXF did that on 6 Dec); the other parts carry on
  3. the row set as the record asks: material family and type, standard thickness (else the 3D file's), the drawing PDF in its technical-drawing
     window with threads Yes/No and tolerance 'Tighter tolerances required' Custom ±tolerance_mm, inserts Yes/No, zinc plating (the only finish
     it automates: others are listed in not_in_price), the remark (600 characters). Each setting is read back from the row's own hidden fields
  4. per quantity level (qty x sets, default 1 and 10 sets): every row's quantity, its price ('.js-product-price1 .qty-price' and hidMoney), its lead
     time (hidDay), then the shipping window for the destination (the item's ship_to, else BOARD_SHIP_TO): every carrier with its price and days, the cheapest
     available one applied; the side panel's ship and delivery dates; the page and a screenshot as evidence (pcbway_set1.html/.png, ...)
PCBWay calls the result a pre-quotation for reference only: the official price follows its engineer's review of a submitted order (never done here)."""
import os, sys, re, json, time, base64, fcntl, shutil, subprocess, tempfile, threading, urllib.parse
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import quote_browser as Q
from quote_browser import Stop, line, money, plain_finish

# (12 Dec) PCBWay's sign-in, as its live page has it (read by --sign-in-dry-run): the form #loginForm on www.pcbway.com/Member/Login (#Email,
# #Pwd, #chkRemember, the button #os-btn), whose script sets the form's action to login.pcbway.com/SetSession.aspx and submits it. Its pages
# then ask login.pcbway.com/GetSessionP.aspx (JSONP) and set the cookie logFlag=1 when the session is signed in; Sign Out calls RemoveSessionP.
SIGNIN_PAGE = 'https://www.pcbway.com/Member/Login'
SIGNIN_POST = 'https://login.pcbway.com/SetSession.aspx'
SIGNIN_HOME = 'https://www.pcbway.com/'
SIGNIN_HOSTS = ('www.pcbway.com', 'login.pcbway.com')
SESSION_CALLS = re.compile(r'^https://login\.pcbway\.com/(?:GetSessionP|RemoveSessionP|GetCookieP)\.aspx(?:\?|$)', re.I)
SIGNIN_FORM_JS = r'''(()=>{const f=document.querySelector('form#loginForm'),q=s=>f&&f.querySelector(s),m=[];
if(!f)return ['the sign-in form'];if(window.top!==window)return ['the sign-in page (inside a frame)'];
const e=q('#Email'),p=q('#Pwd');if(!e||!/^(text|email)$/i.test(e.type))m.push('the e-mail field');if(!p||p.type!=='password')m.push('the password field');
if(!q('#os-btn'))m.push('the Sign In button');return m})()'''
SIGNIN_READ_JS = r'''(()=>{const f=document.querySelector('form#loginForm');if(!f)return null;
return {id:f.id,method:(f.getAttribute('method')||'').toLowerCase(),action:f.getAttribute('action')||'',
fields:[...f.querySelectorAll('input,select,textarea,button')].map(e=>({tag:e.tagName.toLowerCase(),type:e.type||'',id:e.id||'',name:e.name||'',
required:/required\s*:\s*true/.test(e.getAttribute('data-options')||'')||e.required,value_preset:e.type==='hidden'?!!e.value:undefined}))}})()'''
SIGNIN_BACK_JS = r'''(()=>{const onLogin=/\/member\/login/i.test(location.pathname)&&!!document.querySelector('form#loginForm #Pwd');
const l=[...document.querySelectorAll('.layui-layer-content,.layui-layer-dialog .layui-layer-content,.messager-body')].map(e=>(e.innerText||'').trim()).filter(Boolean);
return {login:onLogin,message:l[0]||'',url:location.origin+location.pathname}})()'''


class _Pipe:
    """the DevTools protocol over Chrome's --remote-debugging-pipe (fd 3 in, fd 4 out, messages ended by NUL): no port that another program on
    this Mac could open while a password is in the page"""

    def __init__(self, rfd, wfd):
        self.r, self.w, self.buf, self.wlock = rfd, wfd, b'', threading.Lock()

    def send(self, text):
        data = text.encode('utf-8') + b'\0'
        with self.wlock:
            while data:
                data = data[os.write(self.w, data):]

    def recv(self):
        while b'\0' not in self.buf:
            c = os.read(self.r, 1 << 16)
            if not c: raise ConnectionError('Chrome closed its pipe')
            self.buf += c
        msg, _, self.buf = self.buf.partition(b'\0')
        return msg.decode('utf-8', 'replace')

    def close(self):
        for fd in (self.w, self.r):
            try: os.close(fd)
            except OSError: pass


def secret_forms(value):
    """the ways a password can appear in a request: as is, URL-encoded (form and path), JSON-escaped, base64"""
    v = str(value or '')
    if not v: return set()
    return {f for f in (v, urllib.parse.quote_plus(v), urllib.parse.quote(v, safe=''), json.dumps(v)[1:-1], base64.b64encode(v.encode()).decode()) if f}


class SignInBrowser(Q.Browser):
    """the PCBWay driver's browser when it signs in: a fresh profile of its own (no password manager; deleted when it closes), DevTools over a
    pipe, and a request guard on top of the driver's own: while the password is in the page only PCBWay's sign-in hosts answer, nothing is
    POSTed but the sign-in form to PCBWay's sign-in address, and a request that carries the password anywhere else is failed. Signed in, no
    answer is kept and no request body is recorded."""

    def __init__(self, profile, signin=None, **kw):
        tmpdir = tempfile.mkdtemp(prefix='pcbway-signin-')
        super().__init__(profile or os.path.join(tmpdir, 'profile'), **kw)
        self.tmpdir, self.signin, self.armed, self.signed_in, self.session = tmpdir, dict(signin or {}), set(), False, None

    def arm(self, value): self.armed = secret_forms(value)

    def disarm(self): self.armed = set()

    def _carries(self, url, body):
        return any(s in url or s in body for s in self.armed)

    def decide(self, url, meth='GET', ctype=''):
        u = urllib.parse.urlsplit(url); host = (u.hostname or '').lower()
        post = meth not in ('GET', 'HEAD', 'OPTIONS')
        if url.startswith(('data:', 'blob:', 'about:', 'chrome:', 'devtools:')): return None
        if self.armed:
            if host not in self.signin['hosts']: return 'sign-in: only PCBWay answers while the password is in the page'
            if post: return None if (not self.dry_run and url.split('?')[0] == self.signin['post']) else 'sign-in: nothing is sent but the sign-in form'
        if not post and host in self.signin.get('hosts', ()) and (SESSION_CALLS.match(url) or (host in Q.LOCAL_HOSTS and re.search(r'/(?:GetSessionP|RemoveSessionP|GetCookieP)\.aspx', u.path))):
            return None                                                         # (the pages' own session check and Sign Out)
        return super().decide(url, meth, ctype)

    def _guard(self, p):
        r = p.get('request') or {}; url, body = r.get('url', ''), r.get('postData') or ''
        if self.armed and self._carries(url, body) and not (r.get('method') == 'POST' and url.split('?')[0] == self.signin['post'] and not self.dry_run):
            self.blocked.append(dict(url='(an address that carried the password: not kept)', method=r.get('method', 'GET'), t=round(time.time(), 1),
                                     why='the password may go only to PCBWay\'s sign-in address'))
            try: self._send('Fetch.failRequest', requestId=p['requestId'], errorReason='BlockedByClient')
            except OSError: pass
            return
        if body and (self.signed_in or self.armed):
            p = dict(p, request=dict(r, postData='(not kept: %s)' % ('the sign-in form' if self.armed else 'signed in')))
        if self.armed and r.get('method') == 'POST' and url.split('?')[0] == self.signin['post']:
            p = dict(p, request=dict(p['request'], url=self.signin['post']))
        return super()._guard(p)

    # ---- Chrome on a pipe: every page command goes to the page's session
    def _msg(self, i, method, params):
        m = dict(id=i, method=method, params=params)
        if self.session and not method.startswith(('Browser.', 'Target.')): m['sessionId'] = self.session
        return json.dumps(m)

    def _send(self, method, **params):
        with self.lock: self.n += 1; i = self.n
        self.ws.send(self._msg(i, method, params))
        return i

    def call(self, method, _t=60, **params):
        if self.dead: raise Stop(Q.BLOCKED, 'the browser went away: %s' % self.dead)
        ev, box = threading.Event(), []
        with self.lock: self.n += 1; i = self.n; self.wait_for[i] = (ev, box)
        self.ws.send(self._msg(i, method, params))
        if not ev.wait(_t): self.wait_for.pop(i, None); raise Stop(Q.BLOCKED, 'the browser did not answer %s within %d s' % (method, _t))
        if not box: raise Stop(Q.BLOCKED, 'the browser went away: %s' % self.dead)
        m = box[0]
        if 'error' in m: raise RuntimeError('%s: %s' % (method, m['error'].get('message')))
        return m.get('result') or {}

    def start(self):
        chrome = Q.find_chrome(); os.makedirs(os.path.join(self.profile, 'Default'), exist_ok=True)
        with open(os.path.join(self.profile, 'Default', 'Preferences'), 'w') as f:          # (no password manager: nothing of the login stays in the profile)
            json.dump({'credentials_enable_service': False, 'profile': {'password_manager_enabled': False}}, f)
        self.lockf = open(self.profile.rstrip(os.sep) + '.lock', 'w')
        to_r, to_w = os.pipe(); from_r, from_w = os.pipe()
        cr, cw = fcntl.fcntl(to_r, fcntl.F_DUPFD, 10), fcntl.fcntl(from_w, fcntl.F_DUPFD, 10)          # (above 4, so the shell can move them to 3 and 4)
        os.close(to_r); os.close(from_w)
        args = [chrome, '--headless=new', '--remote-debugging-pipe', '--user-data-dir=' + self.profile, '--no-first-run', '--no-default-browser-check',
                '--disable-background-networking', '--disable-component-update', '--disable-sync', '--disable-default-apps', '--disable-extensions',
                '--disable-features=Translate,OptimizationHints,MediaRouter,AutofillServerCommunication,PasswordManagerOnboarding', '--disable-client-side-phishing-detection',
                '--metrics-recording-only', '--no-pings', '--password-store=basic', '--use-mock-keychain', '--mute-audio', '--hide-scrollbars',
                '--lang=' + self.language, '--window-size=%d,%d' % (self.W, self.H), '--use-angle=swiftshader', '--enable-unsafe-swiftshader']
        if self.offline: args.append('--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1 , EXCLUDE localhost')
        args.append('about:blank')
        self.stderr = open(os.path.join(self.profile, 'chrome.log'), 'ab')
        self.proc = subprocess.Popen(['/bin/sh', '-c', 'exec 3<&%d 4>&%d %d<&- %d>&-; exec "$@"' % (cr, cw, cr, cw), 'sh'] + args, pass_fds=(cr, cw),
                                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=self.stderr, start_new_session=True)
        os.close(cr); os.close(cw)
        self.ws = _Pipe(from_r, to_w)
        self.reader = threading.Thread(target=self._read_loop, daemon=True); self.reader.start()
        page = None
        for _ in range(100):
            if self.proc.poll() is not None: self.close(); raise Stop(Q.BLOCKED, 'Chrome stopped as it started (exit %s)' % self.proc.returncode)
            got = self.call('Target.getTargets', _t=10).get('targetInfos') or []
            page = next((t for t in got if t.get('type') == 'page'), None)
            if page: break
            time.sleep(0.1)
        if not page: self.close(); raise Stop(Q.BLOCKED, 'Chrome has no page to drive')
        self.session = self.call('Target.attachToTarget', targetId=page['targetId'], flatten=True)['sessionId']
        self.call('Page.enable'); self.call('Runtime.enable'); self.call('Network.enable', maxPostDataSize=4096)
        self.call('Fetch.enable', patterns=[{'urlPattern': '*', 'requestStage': 'Request'}])
        self.call('Emulation.setDeviceMetricsOverride', width=self.W, height=self.H, deviceScaleFactor=1, mobile=False)
        ua = self.call('Browser.getVersion').get('userAgent', '')
        if 'Headless' in ua: self.call('Network.setUserAgentOverride', userAgent=ua.replace('HeadlessChrome', 'Chrome'), acceptLanguage=self.language + ',en;q=0.8')
        self.call('Page.setDownloadBehavior', behavior='deny')
        return self

    def close(self):
        self.armed = set()
        try: super().close()
        finally: shutil.rmtree(self.tmpdir, ignore_errors=True)

PRE = r'''const vis=e=>{if(!e)return false;const r=e.getBoundingClientRect(),s=getComputedStyle(e);return r.width>0&&r.height>0&&s.visibility!=='hidden'&&s.display!=='none'};
const own=e=>[...e.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent.replace(/\s+/g,' ').trim()).filter(Boolean).join(' ');
const txt=e=>(e&&(e.innerText||e.textContent)||'').replace(/\s+/g,' ').trim();
const R=i=>document.querySelector('.js-calc-div.js-cnc-'+i);
const V=(i,n)=>{const e=document.querySelector('[name="'+n+'_'+i+'"]');return e?e.value:null};
const frame=re=>[...document.querySelectorAll('iframe')].find(f=>re.test(f.src||''));'''
UPLOAD = ("(document.querySelector('#js-container input[type=file]')||document.querySelector('#js-container1 input[type=file]')||"
          "[...document.querySelectorAll('input[type=file]')].find(e=>e.multiple&&/\\.(step|stp|stl)\\b/i.test(e.accept)&&!e.closest('.js-calc-div')&&!e.closest('.js-mock-box')))")
FORM = {
    'upload': UPLOAD,
    'row': "document.querySelector('.js-calc-div.js-cnc-1')",
    'quantity': "document.querySelector('input[name=hidNum_1]')",
    'material': "document.querySelector('.js-cnc-1 .js-select-Material li')",
    'material type': "document.querySelector('.js-cnc-1 .js-select-SubMaterial li')",
    'inserts': "document.querySelector('.js-cnc-1 .js-radio-Inserts[data-val=Yes]')",
    'threads': "document.querySelector('.js-cnc-1 [name=hidThreads_1]')",
    'tolerance': "document.querySelector('.js-cnc-1 [name=hidToleranceType_1]')&&document.querySelector('.js-cnc-1 [name=hidTolerance_1]')",
    'technical drawing': "document.querySelector('.js-cnc-1 .js-draw-technical-pop')",
    'surface finish': "document.querySelector('.js-cnc-1 .js-diy-color')",
    'note': "document.querySelector('textarea[name=hidNote_1]')",
    'price': "document.querySelector('.js-cnc-1 .js-product-price1 .qty-price')&&document.querySelector('[name=hidMoney_1]')",
    'lead time': "document.querySelector('[name=hidDay_1]')&&document.querySelector('[name=hidDeliveryDays_1]')",
    'file name': "document.querySelector('.js-cnc-1 .js-file-name')&&document.querySelector('[name=hidFilePath_1]')",
    'side panel': "['cncCalculate','cncShipMoney','cncCountryName','cncShipName','cncShipDays','cncShipmentDate','cncDeliveryDate','cncProductMoney','cncTotalMoney'].every(i=>document.getElementById(i))",
    'shipping window': "document.querySelector('.js-cnc-pop-shipping')&&document.querySelector('.js-cnc-toggle-shipping')&&document.getElementById('cncShipMethodBody')&&document.querySelector('.js-cnc-ship-submit')",
    'ship-to country': "document.querySelector('.js-cnc-country[data-code]')&&document.getElementById('cncSelShipCountryCode')",
}
SHEET = dict(FORM, thickness="document.querySelector('.js-cnc-1 .js-radio-Thickness,.js-cnc-1 .js-radio2-Thickness')&&document.querySelector('.js-cnc-1 [name=hidThickness_1]')")
MANUAL_WORDS = re.compile(r'^\s*(RFQ|Customized quote|Custom(ized)? quot|Manual)', re.I)
FAMILY = {'aluminum': ['Aluminum'], 'stainless steel': ['Stainless steel'], 'mild steel': ['Mild steel'], 'copper': ['Copper'], 'brass': ['Brass'],
          'titanium': ['Titanium'], 'pmma': ['PMMA (Acrylic)', 'PMMA']}          # (no stand-ins: galvanized steel is not mild steel; a missing one is 'not offered')


class PCBWay(Q.QuoteDriver):
    SERVICE, NAME = 'pcbway', 'PCBWay'
    BASE = 'https://www.pcbway.com/rapid-prototyping/manufacture/'
    URLS = dict(sheet=BASE + '?type=3', cnc=BASE + '?type=1', print=BASE + '?type=2')
    SELECTORS = dict(sheet=SHEET, cnc=FORM, print=FORM)
    DENY = [(r'/Order/AddToCart|AddToCartCNC|/ShoppingCart|/shopcart|/checkout|/Payment|/pay/|ConfirmSubmissionPop|ProtocolConfirm|specialnotepop|/Order/(Submit|Create|Place)', 'cart, order or payment'),
            (r'member\.pcbway\.com/(?!Project/ResultDataLoinGet)', 'the member area (an account)'),
            (r'login\.pcbway\.com/(?!(VisitorJS|GetVisitorGuid|GetSessionP)\.aspx)', 'sign-in')]
    DRY_ALLOW = [r'pcbway\.com/web/GetSubMaterialNote/', r'pcbway\.com/web/GetSubMaterialDiyNote/', r'pcbway\.com/web/GetMaterialIndustries/',
                 r'pcbway\.com/web/GetProductDesc', r'pcbway\.com/member/CheckEU/', r'pcbway\.com/member/CheckCountryCode/']
    POST_HOSTS = [r'(^|\.)pcbway\.com$']
    KEEP = r'pcbway\.com/(Quote/GetDeliveryDays|Quote/GetThreeDFileDetail|Quote/ForThreeDFileDetail|Order/GetShipTypeIncludePrice|common/upfile)'
    STATUS = 'PCBWay automatic pre-quotation, not signed in (for reference only: the official price follows its engineer review of a submitted order)'
    STATUS_SIGNED = 'PCBWay automatic pre-quotation, signed in with the saved login (for reference only: the official price follows its engineer review of a submitted order)'

    def ready_js(self, process): return 'document.readyState==="complete"&&' + UPLOAD

    def prepare(self, b, process, ctx):
        """the cookie banner closed with its own × (no consent given): it covers the parts in the screenshots"""
        b.click("document.querySelector('.cookies-pop-alert .js-tkclose-btn')")

    # ---- the dry run's own checks: the drawing window and the finish window open from the empty row (nothing uploaded, read-only calls only)
    def dry_extra(self, b, process):
        out = dict(missing=[], extra_checked=[])
        if b.click("document.querySelector('.js-cnc-1 .js-draw-technical-pop')"):
            ok = b.wait(PRE_J('const f=frame(/draw_technical_pop/);return f&&f.contentDocument&&f.contentDocument.readyState==="complete"&&f.contentDocument.querySelector(".view-row")?1:0'), 30)
            got = b.js(PRE_J('const f=frame(/draw_technical_pop/);if(!f)return null;const d=f.contentDocument;const rows=[...d.querySelectorAll(".view-row")];'
                             'const th=rows.find(r=>/Thread/i.test(txt(r.querySelector(".row-title"))));const to=rows.find(r=>/Tolerance/i.test(txt(r.querySelector(".row-title"))));'
                             'return {threads:!!(th&&th.querySelector(".item[data=Yes]")),tolerance:!!(to&&to.querySelector(".js-required-tolerance .item[data=Yes]")),'
                             'custom:!!d.querySelector(".js-technical-custom .item[data=Custom]"),tolerance_value:!!d.querySelector(".js-tolerance-set input.get-tolerance"),'
                             'save:!!d.querySelector("a.tool-btn.submit"),drawing_upload:!![...d.querySelectorAll("input[type=file]")].length}')) or {}
            for k in (('threads', 'tolerance', 'custom', 'tolerance_value', 'save', 'drawing_upload') if process != 'print' else ('threads', 'save', 'drawing_upload')):
                out['extra_checked'].append('drawing window: ' + k)
                if not (ok and got.get(k)): out['missing'].append('drawing window: ' + k)
            b.js(PRE_J('const f=frame(/draw_technical_pop/);const c=f&&f.contentDocument.querySelector("a.tool-btn.cancel");if(c)c.click();return 1'))
            Q.pause(1)
        else: out['missing'].append('technical drawing button')
        if process == 'sheet':
            fin = self._finish_window_check(b)
            out['extra_checked'] += ['finish window: zinc plating (mild steel 1018)']
            if not fin: out['missing'].append('finish window: zinc plating (mild steel 1018)')
            out['note'] = 'drawing and finish windows opened on the empty row and closed again; the shipping window needs a priced part (checked by its fixed elements)'
        return out

    def _finish_window_check(self, b):
        if not self._pick_material(b, 1, dict(family='mild steel', grade='1018', material='Mild steel 1018')): return False
        b.idle(1.5, 30)
        if not b.click("[...document.querySelectorAll('.js-cnc-1 .js-diy-color .order-state')][0]"): return False
        ok = b.wait(PRE_J('const f=frame(/CNCSurfaceFinish/);return f&&f.contentDocument&&f.contentDocument.querySelector("[data-val=\'Zinc plating\']")?1:0'), 30)
        b.js("(()=>{const c=[...document.querySelectorAll('.layui-layer-close,.layui-layer-btn1')].pop();if(c)c.click();return 1})()"); Q.pause(1)
        return bool(ok)

    # ---- (12 Dec) the sign-in step: a login saved in Settings, LOGINS (logins.py), read at the moment of quoting, typed into PCBWay's own sign-in
    # page only and sent to PCBWay's own sign-in address only (SignInBrowser); while signed in no page, screenshot or answer is kept
    def signin_urls(self):
        """PCBWay's sign-in page, the address its form posts to, its home page, and the hosts allowed while the password is in the page. A check
        (offline, and only with a throw-away keychain: never the owner's) may serve a copy of the page on this Mac: BOARD_QUOTE_URL_PCBWAY_SIGNIN,
        an address on 127.0.0.1 or localhost"""
        page = os.environ.get('BOARD_QUOTE_URL_PCBWAY_SIGNIN') if self.offline else None
        if page:
            try:
                import logins
                if not logins.throwaway_store(): page = None          # (the owner's keychain: their password goes to PCBWay's own address, or nowhere)
            except Exception:
                page = None
        if page:
            u = urllib.parse.urlsplit(page)
            if u.hostname in Q.LOCAL_HOSTS:
                origin = '%s://%s' % (u.scheme, u.netloc)
                return dict(page=page, post=origin + '/SetSession.aspx', home=origin + '/', hosts={u.hostname.lower()})
        return dict(page=SIGNIN_PAGE, post=SIGNIN_POST, home=SIGNIN_HOME, hosts=set(SIGNIN_HOSTS))

    def browser(self, dry_run=False, signin=False):
        """a run with a login saved for PCBWay (no secret is read here: the index only), or a sign-in test: its own SignInBrowser"""
        if not signin and not dry_run:
            try:
                import logins
                signin = self.SERVICE in logins.saved()
            except Exception:
                signin = False
        if not signin:
            return super().browser(dry_run=dry_run)
        return SignInBrowser(None, dry_run=dry_run, offline=self.offline, deny=self.DENY, keep=self.KEEP, log=self.log, dry_allow=self.DRY_ALLOW,
                             post_hosts=self.POST_HOSTS, signin=self.signin_urls())

    def evidence(self, b, ctx, tag):
        """no page, screenshot or answer of a signed-in session is kept (it shows the account)"""
        if getattr(b, 'signed_in', False) or getattr(b, 'was_signed_in', False):
            note = 'Signed in with the saved login: no page or screenshot of the signed-in session was kept.'
            if note not in ctx['notes']: ctx['notes'].append(note)
            return []
        return super().evidence(b, ctx, tag)

    def sign_in(self, b, user, secret):
        """type the saved login into PCBWay's own sign-in page; its form sends it to PCBWay's own sign-in address only. -> None, else Stop"""
        si = b.signin
        b.goto(si['page'], timeout=60); b.idle(1.5, 30)
        here = (b.js('location.origin+location.pathname') or '').rstrip('/').lower()
        if here != si['page'].split('?')[0].rstrip('/').lower():
            raise Stop(Q.BLOCKED, 'PCBWay\'s sign-in page moved to another address: nothing was typed')
        g = b.js(Q.GATE_JS) or {}
        if g.get('captcha'): raise Stop(Q.BLOCKED, 'PCBWay shows a captcha or a robot check on its sign-in page (%s): nothing was typed' % g['captcha'])
        miss = b.js(SIGNIN_FORM_JS)
        if miss is None or miss: raise Q.form_changed((miss or ['the sign-in form'])[0], 'PCBWay sign-in page')
        value = secret.reveal()
        b.arm(value)
        try:
            self._type(b, '#loginForm #Email', user)
            self._type(b, '#loginForm #Pwd', value)
            value = None
            b.js("(()=>{const c=document.querySelector('#loginForm #chkRemember');if(c&&c.checked)c.click();return 1})()")
            n = len(b.events)
            if not b.click("document.querySelector('#loginForm #os-btn')"): raise Q.form_changed('the Sign In button', 'PCBWay sign-in page')
            t0 = time.time()
            while time.time() - t0 < 45 and not any(e[1] == 'Page.frameNavigated' for e in b.events[n:]):
                time.sleep(0.2)
            b.wait('document.readyState==="complete"', 30); b.idle(1.5, 30)
            back = b.js(SIGNIN_BACK_JS) or {}
        finally:
            b.disarm()
        if back.get('login'):
            why = Q.EMAILISH.sub('(the user name)', (back.get('message') or '').strip())[:140]
            raise Stop(Q.NEEDS_ACCOUNT, 'PCBWay refused the saved login%s' % (' ("%s")' % why if why else ''))
        b.goto(si['home'], timeout=60)
        if not b.wait('document.cookie.indexOf("logFlag=1")>=0', 25):          # (the page's own check of its session sets it)
            raise Stop(Q.NEEDS_ACCOUNT, 'PCBWay did not show a signed-in session after the saved login was sent')
        b.signed_in = b.was_signed_in = True; b.keep = None                      # (from now on, for the whole run: no evidence, no answer kept)

    def _type(self, b, css, text):
        """focus the field, empty it, and give it the text as typed keys (the text is never part of a script or a log)"""
        if not b.js('(()=>{const e=document.querySelector(%s);if(!e)return false;e.focus();e.value="";return document.activeElement===e})()' % json.dumps(css)):
            raise Q.form_changed(css, 'PCBWay sign-in page')
        b.call('Input.insertText', text=text)
        b.js('(()=>{const e=document.querySelector(%s);["input","keyup","change","blur"].forEach(k=>e.dispatchEvent(new Event(k,{bubbles:true})));return 1})()' % json.dumps(css))

    def sign_out(self, b):
        """PCBWay's own Sign Out (its session ends on its side too); the profile is deleted when the browser closes"""
        if getattr(b, 'signed_in', False) and b.ws and not b.dead:
            try:
                if not b.js('typeof signout==="function"', timeout=10):          # (a page without PCBWay's header: its home page has Sign Out)
                    b.goto(b.signin['home'], timeout=30); b.wait('typeof signout==="function"', 10)
                n = len(b.events)
                if b.js('(()=>{if(typeof signout==="function"){signout();return 1}return 0})()', timeout=10):
                    t0 = time.time()          # (its answer sends the page home: wait for that, so the session has ended on PCBWay's side)
                    while time.time() - t0 < 15 and not any(e[1] == 'Page.frameNavigated' for e in b.events[n:]): time.sleep(0.2)
                    b.idle(1, 10)
            except Exception: pass
            b.signed_in = False

    def check_login(self, user, secret):
        """Settings, LOGINS, Test: sign in to PCBWay with the saved login and sign out again -> (ok, text); nothing else is done or kept"""
        b = self.browser(signin=True)
        try:
            b.start()
            self.sign_in(b, user, secret)
            return True, 'Signed in to PCBWay with the saved login, then signed out (nothing else was done or kept).'
        except Stop as e:
            return False, str(e)[:160]
        finally:
            self.sign_out(b); b.close()

    def sign_in_dry_run(self, out=None):
        """the live sign-in page, read only: its form's fields and buttons, the address its script posts to, the hosts it loads. Nothing is typed;
        no request but a GET leaves (the dry run's guard), so nothing is sent to PCBWay"""
        out = out or Q._dry_folder(self.SERVICE + '_signin'); os.makedirs(out, exist_ok=True)
        rep = dict(service=self.SERVICE, at=Q._now(), dry_run=True, typed=False)
        b = self.browser(dry_run=True, signin=True)
        try:
            b.start(); si = b.signin
            rep['page'] = si['page']; rep['loaded'] = bool(b.goto(si['page'], timeout=90)); b.idle(2, 45)
            rep['url'] = b.js('location.href'); rep['title'] = b.js('document.title')
            rep['form'] = b.js(SIGNIN_READ_JS)
            rep['missing'] = b.js(SIGNIN_FORM_JS)
            src = b.js('document.documentElement.outerHTML') or ''
            rep['posts_to'] = sorted(set(re.findall(r'attr\(\s*"action"\s*,\s*"([^"]+)"\s*\)', src)))
            rep['expected_post'] = si['post']; rep['post_matches'] = rep['posts_to'] == [si['post']]
            rep['captcha_on_sign_in'] = b.js("!!document.querySelector('#loginForm .g-recaptcha,#loginForm iframe[src*=recaptcha],#loginForm [id^=html_element]')")
            rep['hosts_loaded'] = sorted({urllib.parse.urlsplit(r['url']).hostname for r in b.requests if r.get('url', '').startswith('http')})
            rep['page_file'] = os.path.basename(b.save_html(os.path.join(out, 'pcbway_signin.html'), 'sign-in dry run: nothing typed, nothing sent'))
            rep['screenshot'] = os.path.basename(b.screenshot(os.path.join(out, 'pcbway_signin.png')))
            rep['state'] = 'form changed' if rep['missing'] else 'ok'
        except Stop as e: rep.update(state=e.state, error=str(e))
        finally:
            rep['posts_sent'] = [r for r in b.requests if r['method'] not in ('GET', 'HEAD', 'OPTIONS')]
            rep['blocked_requests'] = b.blocked[-60:]; b.close()
        with open(os.path.join(out, 'pcbway_signin.json'), 'w') as f: json.dump(rep, f, indent=1, ensure_ascii=False)
        rep['folder'] = out
        return rep

    # ---- an approved item
    def quote(self, b, parts, ctx):
        if isinstance(b, SignInBrowser):                                        # (a login is saved: read it now, sign in, quote, sign out)
            import logins
            got = logins.for_quote(self.SERVICE)
            if got:
                ctx['log']('PCBWay: signing in with the saved login (quotes only)')
                self.sign_in(b, *got); got = None
                try: return self._quote(b, parts, ctx)
                finally: self.sign_out(b)
        return self._quote(b, parts, ctx)

    def _quote(self, b, parts, ctx):
        process = ctx['process']
        b.goto(ctx['url'], timeout=90); b.idle(2, 45)
        self.gate(b)
        self.prepare(b, process, ctx)
        b.wait(self.ready_js(process), 45)
        miss = self.missing(b, process)
        if miss: raise Q.form_changed(miss[0], 'PCBWay %s form' % process)
        res = dict(lines=[], unpriced=[], shipping={}, readback={}, lead_time='')
        accept = (b.js(UPLOAD + '.accept') or '').lower()
        rows, excluded = [], []
        for p in parts:
            if time.time() > ctx['t_end']: res['unpriced'].append(dict(part=p['part'], state='timeout', why='the run reached its time limit')); continue
            f = p['model'] or p['flat']
            ext = os.path.splitext(f['name'])[1].lower()
            if accept and ext not in accept:
                res['unpriced'].append(dict(part=p['part'], state=Q.NOT_OFFERED, why='PCBWay\'s %s form takes no %s file' % (process, ext))); continue
            ctx['log']('PCBWay: %s (%s)' % (p['part'], f['name']))
            r = self._upload(b, p, f)
            if r.get('unpriced'): res['unpriced'].append(r['unpriced']); continue
            idx = r['index']
            nip = self._configure(b, idx, p, process, res)
            if nip is None: excluded.append(idx); continue
            rows.append(dict(p=p, idx=idx, f=f, not_in_price=nip, readback=p.get('_rb') or {}))
        levels = max((len(r['p']['qtys']) for r in rows), default=0)
        for lv in range(levels):
            live = [r for r in rows if not r.get('dropped') and lv < len(r['p']['qtys'])]
            if not live: break
            for r in live: self._set_qty(b, r['idx'], r['p']['qtys'][lv])
            b.idle(2, 90)
            sets = None
            for r in live:
                p, idx = r['p'], r['idx']; q = p['qtys'][lv]; sets = max(1, q // max(1, p['qtys'][0]))
                got = self._price(b, idx, first=(lv == 0))
                if got['manual']:
                    if lv == 0:
                        r['dropped'] = True
                        res['unpriced'].append(dict(part=p['part'], state=Q.MANUAL, why='PCBWay shows "%s" for %s: its engineers price it by hand after an order is submitted (an account)' % (got['text'] or 'RFQ', r['f']['name'])))
                    else: ctx['notes'].append('%s: no automatic price at %d pieces ("%s")' % (p['part'], q, got['text']))
                    continue
                if got['amount'] is None:
                    if lv == 0: r['dropped'] = True; res['unpriced'].append(dict(part=p['part'], state=Q.NO_PRICE, why='no price shown for %s ("%s")' % (r['f']['name'], got['text'][:60])))
                    continue
                res['lines'].append(line(p['part'], r['f']['name'], q, sets, lv, got['amount'], got['currency'], material=r['readback'].get('material') or p['material'],
                                         thickness_mm=p['thickness'] or None, lead_time=got['lead_time'], status='automatic pre-quotation', not_in_price=r['not_in_price']))
            self._exclude(b, excluded + [r['idx'] for r in rows if r.get('dropped')], ctx)
            ship = self._shipping(b, ctx)
            side = self._side(b)
            label = 'set%d' % (sets or 1)
            res['shipping'][label] = dict(ship, side_panel=side, parts=[r['p']['part'] for r in live if not r.get('dropped')])
            for l in res['lines']:
                if l['level'] == lv: l.setdefault('ship_date', side.get('shipment_date')); l.setdefault('delivery_date', side.get('delivery_date'))
            if lv == 0: res['lead_time'] = 'ships %s, delivered %s by %s (%s business days)' % (side.get('shipment_date') or '?', side.get('delivery_date') or '?', side.get('carrier') or '?', side.get('ship_days') or '?')
            ctx['note'] = 'quantity level %d (%s)' % (lv + 1, label)
            ev = self.evidence(b, ctx, label)
            for l in res['lines']:
                if l['level'] == lv: l['evidence'] = ev
        for r in rows:
            if r.get('readback'): res['readback'][r['p']['part']] = r['readback']
        pre = b.js(PRE_J('return [...new Set(document.body.innerText.split("\\n").map(x=>x.trim()).filter(x=>/pre-quotation|for reference only|official quotation/i.test(x)&&x.length<400))].slice(0,3)')) or []
        ctx['notes'] += [n for n in pre if n not in ctx['notes']]
        return res

    def _exclude(self, b, idxs, ctx):
        """a row that is not priced as asked leaves the set's total and its shipping weight: its own part-selection box unticked"""
        for i in sorted(set(idxs)):
            if b.click(PRE_E('(R(%d)||document).querySelector(".js-part-selection.active-dw")' % i)): b.idle(1.5, 60)
            elif not b.js(PRE_J('return R(%d)&&R(%d).querySelector(".js-part-selection")?1:0' % (i, i))):
                ctx['notes'].append('row %d could not be left out of the set\'s total and shipping' % i)

    def _upload(self, b, p, f):
        b.set_files(UPLOAD, [f['path']])
        name = f['name'].replace(',', '').replace('|', '')
        t0 = time.time()
        found = b.wait(PRE_J('const r=[...document.querySelectorAll(".js-calc-div[data-hasfile=\\"true\\"]")].find(r=>txt(r.querySelector(".js-file-name"))===%s);'
                             'if(!r)return 0;const i=r.getAttribute("data-index");return V(i,"hidFilePath")?i:0' % json.dumps(name)), 240, 0.5)
        if not found:
            msg = b.js(PRE_J('return [...document.querySelectorAll(".layui-layer-msg,.layui-layer-content")].filter(vis).map(txt).join(" | ").slice(0,200)')) or ''
            alerts = '; '.join(b.dialogs[-2:])
            g = b.js(Q.GATE_JS) or {}
            if g.get('login'): raise Stop(Q.NEEDS_ACCOUNT, 'PCBWay asked to sign in after the upload of %s (%s)' % (f['name'], g['login']))
            return dict(unpriced=dict(part=p['part'], state=Q.NO_PRICE, why='the upload of %s did not finish within %d s%s' % (f['name'], time.time() - t0, (': ' + (msg or alerts)) if (msg or alerts) else '')))
        b.wait(PRE_J('const m=R(%s).querySelector(".js-mask5");return !m||!vis(m)?1:0' % found), 180, 0.5)
        b.idle(2.5, 120)
        return dict(index=int(found))

    def _configure(self, b, idx, p, process, res):
        """the row as the record asks; -> what the price does not include, or None when the part cannot be priced as asked"""
        nip = []
        if p['family'] or p['grade']:
            if not self._pick_material(b, idx, p):
                offered = b.js(PRE_J('const r=R(%d);return [...r.querySelectorAll(".js-select-Material li")].filter(vis).map(own).filter(Boolean).slice(0,30).join(", ")' % idx)) or ''
                res['unpriced'].append(dict(part=p['part'], state=Q.NOT_OFFERED, why='PCBWay\'s %s form has no %s (offers: %s)' % (process, p['material'] or p['family'], offered[:160])))
                return None
            b.idle(1.5, 45)
        if process == 'sheet' and p['thickness']:
            if not self._pick_thickness(b, idx, p['thickness']): nip.append('thickness %g mm is not a standard thickness: taken from the 3D file' % p['thickness'])
            b.idle(1.5, 45)
        if p['drawing']:          # (a drawing that was sent goes to its part's technical-drawing window: threads Yes/No, the tolerance when asked)
            got = self._drawing(b, idx, p)
            if got is not True: nip.append(got)
            b.idle(1.5, 45)
        elif p['threads'] or p['tolerance']:
            nip.append('%s: PCBWay takes them only with a drawing PDF, none was sent' % ' and '.join(x for x in ('threads' if p['threads'] else '', 'tolerance ±%g mm' % p['tolerance'] if p['tolerance'] else '') if x))
        if b.js(PRE_J('return R(%d).querySelector(".js-radio-Inserts[data-val=%s]")?1:0' % (idx, 'Yes' if p['inserts'] else 'No'))):
            b.click(PRE_E('[...R(%d).querySelectorAll(".js-radio-Inserts")].find(e=>e.getAttribute("data-val")===%s&&!e.classList.contains("active"))' % (idx, json.dumps('Yes' if p['inserts'] else 'No'))))
            b.idle(1.2, 30)
            if p['inserts']: nip.append('%d pressed-in nut(s) a piece: Inserts set to Yes (the form takes no count)' % p['inserts'])
        elif p['inserts']: nip.append('inserts: no Inserts option on this form')
        if p['threads'] and b.js(PRE_J('return R(%d).querySelector(".js-radio-Threads[data-val=Yes]")?1:0' % idx)):
            b.click(PRE_E('[...R(%d).querySelectorAll(".js-radio-Threads")].find(e=>e.getAttribute("data-val")==="Yes"&&!e.classList.contains("active"))' % idx)); b.idle(1.2, 30)
        if not plain_finish(p['finish']):
            if re.search(r'zinc|galvan', p['finish'], re.I) and process != 'print':
                if not self._zinc(b, idx): nip.append('finish "%s" could not be set: the price is for the standard finish' % p['finish'])
                b.idle(1.2, 30)
            else: nip.append('finish "%s" is not automated: the price is for PCBWay\'s standard finish' % p['finish'])
        if p['countersinks']: nip.append('%d countersink(s) a piece: as modelled and drawn (the form has no countersink option)' % p['countersinks'])
        if p['remark']:
            b.put(PRE_E('document.querySelector("textarea[name=hidNote_%d]")' % idx), p['remark'][:600]); b.idle(1, 20)
        p['_rb'] = self._readback(b, idx)
        rb = p['_rb']
        if p['grade'] and p['grade'].lower() not in (rb.get('material') or '').lower(): nip.append('material reads back as "%s"' % rb.get('material'))
        return nip

    def _pick_material(self, b, idx, p):
        fam = FAMILY.get(p['family'], [p['family']]) if p['family'] else []
        grade = p['grade'] or ''
        FAMS = 'const r=R(%d);const all=[...r.querySelectorAll(".js-select-Material li")];const L=all.filter(vis).length?all.filter(vis):all;' % idx
        ok = fam and b.js(PRE_J(FAMS + 'const want=%s;const li=L.find(e=>want.some(w=>own(e).toLowerCase()===w.toLowerCase()||txt(e).toLowerCase()===w.toLowerCase()));'
                                'if(!li)return 0;if(!li.classList.contains("active"))li.click();return 1' % json.dumps(fam)))
        if fam and ok: b.idle(1.2, 30)
        elif grade:          # (a family this driver does not know, e.g. a print resin: its type is looked for family by family)
            n = b.js(PRE_J(FAMS + 'return L.length')) or 0
            for k in range(min(int(n), 14)):
                b.js(PRE_J(FAMS + 'const li=L[%d];if(li&&!li.classList.contains("active"))li.click();return 1' % k)); b.idle(1.2, 30)
                if b.js(PRE_J('const g=%s.toLowerCase();return [...R(%d).querySelectorAll(".js-select-SubMaterial li")].filter(vis).some(e=>(own(e)||txt(e)).toLowerCase().includes(g))?1:0' % (json.dumps(grade), idx))): break
            else: return False
        else: return False
        if grade:
            ok = b.wait(PRE_J('const r=R(%d);const g=%s.toLowerCase();const L=[...r.querySelectorAll(".js-select-SubMaterial li")].filter(e=>vis(e)||e.classList.contains("active"));'
                              'const li=L.find(e=>(own(e)||txt(e)).toLowerCase().includes(g))||L.find(e=>txt(e).toLowerCase().includes(g));if(!li)return 0;if(!li.classList.contains("active"))li.click();return 1' % (idx, json.dumps(grade))), 15)
            if not ok: return False
        return True

    def _pick_thickness(self, b, idx, t):
        b.click(PRE_E('[...R(%d).querySelectorAll(".js-radio-Thickness,.js-radio2-Thickness")].find(e=>/standard/i.test(txt(e))||e.getAttribute("data-val")==="1")' % idx))
        b.wait(PRE_J('return R(%d).querySelectorAll("li.thickness-list").length>2?1:0' % idx), 15)
        return bool(b.js(PRE_J('const L=[...R(%d).querySelectorAll("li.thickness-list")];const w=%s;const li=L.find(e=>Math.abs(parseFloat(own(e)||txt(e))-w)<1e-6);'
                               'if(!li)return 0;li.click();return 1' % (idx, json.dumps(float(t))))))

    def _drawing(self, b, idx, p):
        """the drawing PDF in the row's technical-drawing window, threads Yes/No, tolerance Custom ±value, Save"""
        if not b.click(PRE_E('R(%d).querySelector(".js-draw-technical-pop")' % idx)): return 'drawing: no technical-drawing button (threads and tolerance not set)'
        if not b.wait(PRE_J('const f=frame(/draw_technical_pop/);return f&&f.contentDocument&&f.contentDocument.readyState==="complete"&&f.contentDocument.querySelector(".view-row")?1:0'), 30):
            return 'drawing: its window did not open (threads and tolerance not set)'
        Q.pause(1)
        inp = ('(()=>{const f=[...document.querySelectorAll("iframe")].find(f=>/draw_technical_pop/.test(f.src||""));const d=f.contentDocument;'
               'return [...d.querySelectorAll("input[type=file]")].find(x=>/pdf/i.test(x.accept||"pdf"))||d.querySelector("input[type=file]")})()')
        b.set_files(inp, [p['drawing']['path']])
        if not b.wait(PRE_J('const f=frame(/draw_technical_pop/);return f&&[...f.contentDocument.querySelectorAll(".js-file-nick")].some(e=>txt(e)===%s)?1:0' % json.dumps(p['drawing']['name'])), 90, 0.5):
            b.js(PRE_J('const f=frame(/draw_technical_pop/);const c=f&&f.contentDocument.querySelector("a.tool-btn.cancel");if(c)c.click();return 1'))
            return 'drawing: %s did not arrive in its window (threads and tolerance not set)' % p['drawing']['name']
        if p['tolerance'] and not b.js(PRE_J('const f=frame(/draw_technical_pop/);return f.contentDocument.querySelector(".js-required-tolerance")?1:0')):
            p['_notol'] = True; p = dict(p, tolerance=0)
        got = b.js(PRE_J('const f=frame(/draw_technical_pop/);const d=f.contentDocument;const rows=[...d.querySelectorAll(".view-row")];'
                         'const row=re=>rows.find(r=>re.test(txt(r.querySelector(".row-title"))));'
                         'const pick=(sc,v)=>{if(!sc)return "no "+v;const it=[...sc.querySelectorAll(".item")].find(i=>i.getAttribute("data")===v);if(!it)return "no "+v;'
                         'const s=it.closest(".js-technical-dropdown");const inp=s&&s.querySelector(".js-set-technical");if(inp)inp.click();it.click();return "ok"};'
                         'const o=[];o.push("threads "+pick(row(/Thread/i),%s));'
                         'if(%s){const t=row(/Tolerance/i);o.push("tolerance "+pick(t&&t.querySelector(".js-required-tolerance"),"Yes"));'
                         'o.push("custom "+pick(d.querySelector(".js-technical-custom"),"Custom"));const ti=d.querySelector(".js-tolerance-set input.get-tolerance");'
                         'if(ti){ti.focus();ti.value=%s;["input","keyup","change","blur"].forEach(k=>ti.dispatchEvent(new Event(k,{bubbles:true})));o.push("value "+ti.value)}else o.push("no tolerance value")}'
                         'return o.join(", ")' % (json.dumps('Yes' if p['threads'] else 'No'), 'true' if p['tolerance'] else 'false', json.dumps('%g' % p['tolerance'])))) or ''
        b.js(PRE_J('const f=frame(/draw_technical_pop/);const s=f&&f.contentDocument.querySelector("a.tool-btn.submit");if(s)s.click();return 1'))
        closed = b.wait(PRE_J('const f=frame(/draw_technical_pop/);return !f||!vis(f)?1:0'), 20)
        if 'no ' in got or not closed: return 'drawing window: %s%s' % (got, '' if closed else ' (it did not close)')
        if p.get('_notol'): return 'tolerance: this form\'s drawing window has no tolerance option (the drawing is attached)'
        return True

    def _zinc(self, b, idx):
        if not b.click(PRE_E('[...R(%d).querySelectorAll(".js-diy-color .order-state")][0]' % idx)): return False
        if not b.wait(PRE_J('const f=frame(/CNCSurfaceFinish/);return f&&f.contentDocument&&f.contentDocument.querySelector("[data-val=\'Zinc plating\']")?1:0'), 30): return False
        b.js(PRE_J('const d=frame(/CNCSurfaceFinish/).contentDocument;const z=d.querySelector("[data-val=\'Zinc plating\']");const c=z.closest("[data-id]")||d.querySelector("[data-id=\'101\']");'
                   'if(c&&c!==z)c.click();return 1')); Q.pause(1)
        b.js(PRE_J('const z=frame(/CNCSurfaceFinish/).contentDocument.querySelector("[data-val=\'Zinc plating\']");z.click();return 1')); Q.pause(1)
        b.click("document.querySelector('.layui-layer-btn0')")
        return bool(b.wait(PRE_J('return /zinc/i.test(txt(R(%d).querySelector(".js-diy-color")))?1:0' % idx), 15))

    def _readback(self, b, idx):
        return b.js(PRE_J('const i=%d,r=R(i);const sub=r.querySelector(".js-select-SubMaterial li.active"),fam=r.querySelector(".js-select-Material li.active");'
                          'return {file:txt(r.querySelector(".js-file-name")),size:txt(r.querySelector(".js-span-size")),material:sub?(own(sub)||txt(sub).slice(0,40)):(fam?own(fam)||txt(fam):""),'
                          'thickness:V(i,"hidThickness"),tolerance:V(i,"hidTolerance"),tolerance_type:V(i,"hidToleranceType"),threads:V(i,"hidThreads"),inserts:V(i,"hidInserts"),'
                          'finish:txt(r.querySelector(".js-diy-color .js-finish-name")||r.querySelector(".js-diy-color")).slice(0,80),drawing:(V(i,"hidTechnicalDrawing")||"").split("|")[0],'
                          'note_chars:(V(i,"hidNote")||"").length}' % idx)) or {}

    def _set_qty(self, b, idx, q):
        b.put(PRE_E('document.querySelector("input[name=hidNum_%d]")' % idx), str(q))

    def _price(self, b, idx, first=False):
        got = self._price_once(b, idx)
        if first and got['amount'] is None:
            for _ in range(3):
                Q.pause(4); b.idle(2.5, 60)
                got = self._price_once(b, idx)
                if got['amount'] is not None: break
        return got

    def _price_once(self, b, idx):
        t = b.settle(PRE_J('const r=R(%d);return txt(r.querySelector(".js-product-price1 .qty-price"))+"|"+(V(%d,"hidMoney")||"")+"|"+(V(%d,"hidDay")||"")+"|"+(V(%d,"hidDeliveryDays")||"")' % (idx, idx, idx, idx)), 120, 2.5) or '|||'
        text, hid, day, days = (t.split('|') + ['', '', '', ''])[:4]
        amount, cur = money(text)
        if amount is None and re.match(r'^\d+(\.\d+)?$', hid or '') and float(hid) > 0: amount, cur = round(float(hid), 2), 'USD'
        return dict(text=text, amount=amount, currency=cur or 'USD', manual=bool(MANUAL_WORDS.match(text or '')) and amount is None,
                    lead_time=(day or '').strip() or ('%s days' % days if days and days not in ('0', '') else ''))

    def _shipping(self, b, ctx):
        """the shipping window for the destination: every carrier with its price and days; the cheapest available one applied"""
        code = ctx['ship_to']
        if not b.click("document.querySelector('.js-cnc-pop-shipping')"): return dict(error='no shipping window')
        b.wait(PRE_J('const t=document.querySelector(".js-cnc-toggle-shipping");return t&&t.classList.contains("show")?1:0'), 15)
        if not b.click("document.querySelector('.js-cnc-country[data-code=%s]')" % json.dumps(code)):
            b.click("document.querySelector('.js-cnc-close-ship')")
            return dict(error='PCBWay lists no %s (%s) in its shipping window' % (ctx['ship_to_name'], code))
        b.idle(1.5, 60)
        b.wait(PRE_J('return document.querySelectorAll("#cncShipMethodBody .js-cnc-ship-row").length'), 30)
        opts = b.js(PRE_J('return [...document.querySelectorAll("#cncShipMethodBody .js-cnc-ship-row")].map(r=>{const tds=[...r.querySelectorAll("td")].map(txt);'
                          'return {carrier:r.getAttribute("data-name")||txt(r.querySelector(".ship-type")),available:!r.classList.contains("notchoose-tkship"),'
                          'price_text:tds[2]||"",days:(tds[3]||"").replace(/business days/i,"").trim(),note:r.classList.contains("notchoose-tkship")?(tds[2]||"").slice(0,160):"",'
                          'weight_kg:r.getAttribute("data-weight")||"",id:r.getAttribute("data-id")}})')) or []
        for o in opts:
            pt = o.pop('price_text', '')
            o['price'], o['currency'] = money(pt) if o['available'] else (None, '')
        avail = [o for o in opts if o['available'] and o['price'] is not None]
        best = min(avail, key=lambda o: o['price']) if avail else None
        if best:
            b.click("[...document.querySelectorAll('#cncShipMethodBody .js-cnc-ship-row')].find(r=>r.getAttribute('data-id')===%s)" % json.dumps(best['id']))
            b.click("document.querySelector('.js-cnc-ship-submit')"); b.idle(1.5, 60)
        else: b.click("document.querySelector('.js-cnc-close-ship')")
        applied = b.js("(document.getElementById('cncSelShipCountryCode')||{}).value") or ''
        return dict(to=ctx['ship_to_name'], code=code, applied_country=applied, options=opts, cheapest=best,
                    error='' if applied.upper() == code else 'the destination did not apply (the page ships to %s)' % applied)

    def _side(self, b):
        return b.js(PRE_J('const g=i=>txt(document.getElementById(i));return {country:g("cncCountryName"),carrier:g("cncShipName"),ship_days:g("cncShipDays"),'
                          'shipping:g("cncShipMoney"),shipment_date:g("cncShipmentDate"),delivery_date:g("cncDeliveryDate"),parts_total:g("cncProductMoney"),'
                          'shipping_total:g("cncShippingTotal"),total:g("cncTotalMoney"),weight_tip:g("cncWeightTip")}')) or {}


def PRE_J(body): return '(()=>{' + PRE + body + '})()'


def PRE_E(expr): return '(()=>{' + PRE + 'return (' + expr + ')})()'


DRIVER = PCBWay()


def sign_in_cli(argv):
    """--sign-in-dry-run [--out DIR]: PCBWay's live sign-in page, read only (nothing typed, nothing sent): its fields and where it posts"""
    out = argv[argv.index('--out') + 1] if '--out' in argv else None
    r = PCBWay(log=lambda s: None).sign_in_dry_run(out)
    f = r.get('form') or {}
    print('PCBWay sign-in %s  %s' % ((r.get('state') or '?').upper(), r.get('url')))
    if r.get('error'): print('    ' + r['error'])
    print('    form #%s (%s): %s' % (f.get('id'), f.get('method'), ', '.join('%s%s%s' % (x['type'], '#' + x['id'] if x['id'] else '', '[' + x['name'] + ']' if x['name'] else '')
                                                                  for x in f.get('fields') or [] if x['type'] != 'hidden')))
    print('    its script posts to %s (expected %s); captcha on the sign-in form: %s; POSTs sent: %d' % (
        ', '.join(r.get('posts_to') or []) or 'nothing found', r.get('expected_post'), r.get('captcha_on_sign_in'), len(r.get('posts_sent') or [])))
    print('evidence: %s' % r.get('folder'))
    return 0 if r.get('state') == 'ok' and r.get('post_matches') else 1


if __name__ == '__main__':
    sys.exit(sign_in_cli(sys.argv[1:]) if '--sign-in-dry-run' in sys.argv[1:] else Q.cli(PCBWay))
