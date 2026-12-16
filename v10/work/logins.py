#!/usr/bin/env python3
"""logins.py — supplier logins on this computer (12 Dec 2026: Settings gets a LOGINS tab; the agent may use a saved login to get
quotes, never to order or pay).

WHERE THE SECRET LIVES. Only in the macOS Keychain, never in a file of the builder (12 Dec: macOS first, for now):
  macOS      the Keychain, through /usr/bin/security. A save runs `security -i` and writes its command on stdin (the password hex-encoded with -X),
             so the password is never in a process's argument list; a read parses `find-generic-password -g`'s answer.
  others     (Linux, Windows) nothing is stored: the tab says plainly that saved logins need a Mac for now.
  One item per supplier: service 'own-everything:<supplier>', account the user name, labelled 'Own Everything login: <name> (quotes only)'.
  Decided (12 Dec): no Keychain prompt per read; instead the login guard (control.py, the PreToolUse hook of every agent in this
  repository, and the board chat's own callback) refuses every tool call that could read a saved login, and only the dashboard's server reads one,
  here, at the moment a quote driver signs in to that supplier, which sends it only to the supplier's own sign-in address.
WHAT IS KEPT BESIDE IT. <data>/logins/logins.json (the local data folder: ignored by git, mode 0600): per supplier the user name, the use
('quotes'), the keystore's name, when it was saved, its last test and its last use. No secret, no hash of one.
WHO GETS THE SECRET. The quote drivers only, server-side, at the moment they sign in, through for_quote(). The page, the HTTP answers, the events,
the logs, the chat and the agent's tools only ever see the supplier, the user name, the use, the keystore's name and the last test.
WHICH SUPPLIERS. Only those whose catalog entry (provider.json's quote block) says a login is needed to quote: login 'required' or 'some'.
THE SCRATCH DASHBOARDS (v10/study/ui_serve.sh: a data folder beside a .nofeed marker) never touch the owner's keychain: without an explicit
BOARD_LOGINS_KEYSTORE they keep logins in a throw-away keychain inside their own data folder (macOS), or store none.
  BOARD_LOGINS_KEYSTORE   unset: this Mac's Keychain (a scratch dashboard: its throw-away one) · system · keychain · keychain:<file> (a
                          throw-away keychain file the checks made: never one in ~/Library/Keychains or the search list) · none (nothing stored)
  BOARD_LOGINS_TOOL       another `security` program (the checks: a wrapper that records its own argument list): a throw-away keychain only
  BOARD_LOGINS_PLATFORM   another system's name (the checks and the screenshots of the tab on a system that is not a Mac)
  A test setting (BOARD_QUOTE_OFFLINE, a BOARD_QUOTE_URL_* address, BOARD_LOGINS_TOOL) never meets the owner's Keychain: with one of them on, only
  a throw-away keychain is read (12 Dec, the checker: a local copy of a sign-in page must never get the real password).
WHICH DRIVER GETS A SECRET (12 Dec): only the one fixed here, per supplier (SIGNERS: PCBWay -> quote_driver_pcbway.py, the file beside this
one, which the login guard protects); the catalog's provider.json cannot send a saved login to another module. The mock (the checks) gets one
from a throw-away keychain only.
HTTP (project_http.py routes /logins here; the board page and every project page reach it): GET /logins -> {store, logins, offered, token};
POST /logins/save {supplier, user, secret} · /logins/test {supplier} · /logins/remove {supplier}: this computer only (never over the Wi-Fi),
the token, and a same-origin browser request with an Origin (the owner's click); each answers the state above, never the secret."""
import datetime
import hashlib
import hmac
import json
import os
import re
import secrets as _random

import subprocess
import sys
import threading
import time

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as W

PREFIX = 'own-everything:'
KEYCHAIN_SUFFIX = '.keychain-db'
NOT_MAC = 'Saved logins need a Mac for now.'          # (on any other system nothing is stored: the tab says so in one short row)
USE = 'quotes'
USE_TEXT = 'Quotes only'
NEEDS = ('required', 'some')          # (a catalog entry's quote.login that offers the supplier here)
USER = re.compile(r'[A-Za-z0-9._@+-](?:[A-Za-z0-9 ._@+-]{0,126}[A-Za-z0-9._@+-])?')
SECURITY = '/usr/bin/security'
TIMEOUT = 30
_LOCK = threading.Lock()


class Secret:
    """a secret in memory: never in a repr, a str, a log line or JSON (reveal() hands it over, to the one place that types it)"""
    __slots__ = ('_v',)

    def __init__(self, value): self._v = value
    def reveal(self): return self._v
    def __repr__(self): return 'Secret(hidden)'
    __str__ = __repr__
    def __bool__(self): return bool(self._v)
    def __reduce__(self): raise TypeError('a Secret is never pickled')


class LoginError(ValueError):
    """an answer for the owner: never the secret, never a keystore's raw output"""


# ---------------------------------------------------------------- the keystores
class NoKeystore:
    name, kind, ok = 'None', 'none', False

    def __init__(self, why): self.why = why
    def put(self, supplier, user, secret): raise LoginError(self.why)
    def get(self, supplier, user): raise LoginError(self.why)
    def has(self, supplier, user): return False
    def delete(self, supplier, user): return False


def _run(argv, stdin=None):
    """a keystore program: its output stays here (never logged, never in an exception)"""
    try:
        p = subprocess.run(argv, input=(stdin or '').encode('utf-8'), stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=TIMEOUT,
                           env=dict(os.environ, LC_ALL='C'))
    except subprocess.TimeoutExpired:
        raise LoginError('The system keychain did not answer within %d s (a permission dialog may be open on this computer).' % TIMEOUT)
    except OSError:
        raise LoginError('The system keychain program could not be started.')
    return p.returncode, p.stdout, p.stderr


def _q(s):
    """one argument of a `security -i` command line (a user name, a label: no quote or backslash ever reaches here)"""
    if '"' in s or '\\' in s or '\n' in s:
        raise LoginError('That user name has a character the keychain command cannot take.')
    return '"' + s + '"'


class MacKeychain:
    """the macOS Keychain through /usr/bin/security (path: a keychain file, else the default keychain)"""
    kind, ok, why = 'macos', True, ''

    def __init__(self, path=None, name='macOS Keychain'):
        self.path, self.name = path, name
        self.tool = os.environ.get('BOARD_LOGINS_TOOL') if os.environ.get('BOARD_LOGINS_TOOL') and path and throwaway(path) else SECURITY

    def _where(self): return [self.path] if self.path else []
    def ready(self): pass

    def put(self, supplier, user, secret):
        self.ready()
        cmd = ' '.join(['add-generic-password', '-U', '-a', _q(user), '-s', _q(PREFIX + supplier), '-l', _q(label(supplier)),
                        '-j', _q('Used by the Own Everything builder to get quotes only. Ordering and payment always need the owner.'),
                        '-X', secret.encode('utf-8').hex()] + [_q(p) for p in self._where()])
        rc, out, err = _run([self.tool, '-i'], cmd + '\n')
        if rc != 0 or err.strip():
            raise LoginError('The macOS Keychain refused the login (security exit %d).' % rc)

    def get(self, supplier, user):
        self.ready()
        rc, out, err = _run([self.tool, 'find-generic-password', '-a', user, '-s', PREFIX + supplier, '-g'] + self._where())
        if rc == 44:
            return None
        if rc != 0:
            raise LoginError('The macOS Keychain could not read the login (security exit %d).' % rc)
        for raw in err.decode('utf-8', 'replace').splitlines():
            if raw.startswith('password: 0x'):          # (not plain ASCII: the bytes in hex, then a quoted copy)
                return bytes.fromhex(raw[12:].split()[0]).decode('utf-8')
            if raw.startswith('password: "') and raw.endswith('"'):
                return raw[11:-1]
            if raw.strip() == 'password:':
                return ''
        raise LoginError('The macOS Keychain answered in a form the builder does not read.')

    def has(self, supplier, user):
        self.ready()
        rc, _, _ = _run([self.tool, 'find-generic-password', '-a', user, '-s', PREFIX + supplier] + self._where())
        return rc == 0

    def delete(self, supplier, user):
        self.ready()
        rc, _, _ = _run([self.tool, 'delete-generic-password', '-a', user, '-s', PREFIX + supplier] + self._where())
        if rc not in (0, 44):
            raise LoginError('The macOS Keychain could not remove the login (security exit %d).' % rc)
        return rc == 0

    def attributes(self, supplier, user):
        """the item's attributes as the Keychain lists them, without its secret (the checks: the service, the account, the label)"""
        self.ready()
        rc, out, _ = _run([self.tool, 'find-generic-password', '-a', user, '-s', PREFIX + supplier] + self._where())
        return out.decode('utf-8', 'replace') if rc == 0 else ''


class ScratchKeychain(MacKeychain):
    """a scratch dashboard's own throw-away keychain inside its data folder (never in the keychain search list, never the owner's)"""

    def __init__(self, folder):
        super().__init__(os.path.join(folder, 'scratch' + KEYCHAIN_SUFFIX), 'Test keychain (scratch)')
        self.pw = os.path.join(folder, 'scratch.keychain-pw')

    def ready(self):
        with _LOCK:
            if not os.path.exists(self.path):
                os.makedirs(os.path.dirname(self.path), mode=0o700, exist_ok=True)
                pw = _random.token_hex(16)
                with open(os.open(self.pw, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f:
                    f.write(pw)
                rc, _, _ = _run([self.tool, '-i'], 'create-keychain -p %s %s\nset-keychain-settings %s\n' % (pw, _q(self.path), _q(self.path)))
                if rc != 0 or not os.path.exists(self.path):
                    raise LoginError('The test keychain could not be made.')
            with open(self.pw) as f:
                pw = f.read().strip()
            _run([self.tool, '-i'], 'unlock-keychain -p %s %s\n' % (pw, _q(self.path)))


# ---------------------------------------------------------------- the checks' throw-away keychains (never the login keychain, never in the search list)
def throwaway_keychain(folder, name='check'):
    """a new keychain file in this folder, unlocked, with a random password of its own -> its path"""
    path = os.path.join(folder, name + KEYCHAIN_SUFFIX)
    pw = _random.token_hex(12)
    rc, _, _ = _run([SECURITY, '-i'], 'create-keychain -p %s %s\nset-keychain-settings %s\nunlock-keychain -p %s %s\n' % (pw, _q(path), _q(path), pw, _q(path)))
    if rc != 0 or not os.path.exists(path):
        raise LoginError('The test keychain could not be made.')
    return path


def drop_keychain(path):
    """delete a throw-away keychain made above (a path that is not one: nothing)"""
    if str(path).endswith(KEYCHAIN_SUFFIX) and os.path.exists(path):
        _run([SECURITY, 'delete-keychain', str(path)])


def search_list():
    """the user's keychain search list (the checks: it must not change)"""
    return _run([SECURITY, 'list-keychains', '-d', 'user'])[1].decode('utf-8', 'replace')


def scratch():
    """a scratch dashboard or a check's copy (ui_serve.sh): a data folder of its own beside a .nofeed marker"""
    return bool(os.environ.get('BOARD_WORK_DATA')) and os.path.exists(os.path.join(os.path.dirname(os.path.abspath(W.DATA)), '.nofeed'))


def throwaway(path):
    """a keychain file a check or a scratch dashboard made: not the owner's (never under a Keychains folder, never in the search list)"""
    if not path: return False
    rp = os.path.realpath(os.path.expanduser(str(path)))
    low = rp.lower()
    if not low.endswith(KEYCHAIN_SUFFIX) or '/keychains/' in low or low.startswith(('/library/', '/system/', '/network/')): return False
    listed = [os.path.realpath(x.strip().strip('"')).lower() for x in search_list().splitlines() if x.strip()]
    return low not in listed


def test_settings():
    """a test setting is on (an offline quote, another quote address, another keychain program): the owner's Keychain is not read"""
    return bool(os.environ.get('BOARD_QUOTE_OFFLINE') or os.environ.get('BOARD_LOGINS_TOOL') or any(k.startswith('BOARD_QUOTE_URL_') and os.environ[k] for k in os.environ))


def throwaway_store(ks=None):
    """the keystore in use is a throw-away one (a check's keychain file or a scratch dashboard's), never the owner's"""
    ks = ks or keystore()
    return isinstance(ks, MacKeychain) and bool(ks.path) and throwaway(ks.path)


def platform():
    return os.environ.get('BOARD_LOGINS_PLATFORM') or sys.platform


def keystore():
    """Mac only, for now (12 Dec): elsewhere nothing is stored and the tab says so"""
    if platform() != 'darwin' or not os.path.exists(SECURITY):
        return NoKeystore(NOT_MAC)
    v = os.environ.get('BOARD_LOGINS_KEYSTORE', '').strip()
    if v == 'none':
        return NoKeystore('Logins need the system keychain: it is turned off here (BOARD_LOGINS_KEYSTORE=none), so nothing is stored.')
    if v.startswith('keychain:'):
        if not throwaway(v[len('keychain:'):]):
            return NoKeystore('BOARD_LOGINS_KEYSTORE names a keychain that is not a throw-away one: nothing is read or stored.')
        return MacKeychain(v[len('keychain:'):])
    if v not in ('', 'system', 'keychain'):
        return NoKeystore('Unknown BOARD_LOGINS_KEYSTORE: nothing is stored.')
    if v == '' and scratch():
        return ScratchKeychain(folder())
    if test_settings():
        return NoKeystore('A test setting is on here (an offline quote, another quote address or keychain program): this Mac\'s Keychain is not read.')
    return MacKeychain()


# ---------------------------------------------------------------- the catalog: which suppliers need a login to quote
def label(supplier):
    return 'Own Everything login: %s (quotes only)' % supplier_name(supplier)


def providers():
    import manufacturers as M
    try:
        return {p['id']: p for p in M.directory()}
    except (OSError, ValueError):
        return {}


def supplier_name(sid):
    return (providers().get(sid) or {}).get('name') or sid


def quote_of(provider):
    return (provider or {}).get('quote') or dict(how='unknown', login='unknown', driver=None)


def offered():
    """the catalog's suppliers whose entry says a login is needed to quote (all of them, or some of their quotes); those whose driver signs in
    with a saved login first (signs: true), then by name"""
    out = []
    for sid, p in sorted(providers().items(), key=lambda kv: kv[1]['name'].casefold()):
        q = quote_of(p)
        if q.get('login') in NEEDS:
            out.append(dict(id=sid, name=p['name'], how=q.get('how'), login=q.get('login'), loginFor=q.get('loginFor', ''), driver=q.get('driver'),
                            signs=signs(sid)))
    return sorted(out, key=lambda o: not o['signs'])


def signs(sid):
    """a quote driver installed here signs in to this supplier with its saved login (the page lists those first and says so while Test runs)"""
    try:
        service = signer(sid)
        if not service: return False
        import approvals
        drv = approvals.driver(service)
        return drv is not None and _driver_module_ok(service, drv) and callable(getattr(drv, 'check_login', None))
    except Exception:
        return False


def needs_login(sid):
    return quote_of(providers().get(sid)).get('login') in NEEDS


# ---------------------------------------------------------------- the index beside the keystore (no secret in it)
def folder():
    return os.path.join(W.DATA, 'logins')


def index_path():
    return os.path.join(folder(), 'logins.json')


def _load():
    try:
        with open(index_path()) as f:
            d = json.load(f)
        return d if isinstance(d.get('logins'), dict) else dict(version=1, logins={})
    except (OSError, ValueError):
        return dict(version=1, logins={})


def _save(d):
    os.makedirs(folder(), mode=0o700, exist_ok=True)
    tmp = index_path() + '.tmp'
    with open(os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), 'w') as f:
        json.dump(d, f, indent=1)
    os.replace(tmp, index_path())


def _now(): return datetime.datetime.now().astimezone().isoformat(timespec='seconds')


def saved():
    """{supplier: user} of the saved logins (for the ranking: a supplier that needs a login can be quoted when one is saved)"""
    return {k: v.get('user', '') for k, v in _load()['logins'].items()}


def listing():
    """what the page may see, per saved login: supplier, name, user, use, store, saved, test, used"""
    out = []
    for sid, v in sorted(_load()['logins'].items()):
        out.append(dict(supplier=sid, name=supplier_name(sid), user=v.get('user', ''), use=v.get('use', USE), useText=USE_TEXT, store=v.get('store', ''),
                        saved=v.get('saved', ''), test=v.get('test'), used=v.get('used', ''), signs=signs(sid)))
    return out


def state():
    ks = keystore()
    return dict(store=dict(name=ks.name, ok=ks.ok, why=ks.why, kind=ks.kind), logins=listing(), offered=offered(), use=USE_TEXT)


def _event(text):
    try:
        W.add_event('owner', 'login', 'bom', text)
    except OSError:
        pass


def _supplier(sid):
    if not isinstance(sid, str) or not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)*', sid):
        raise LoginError('Choose a supplier.')
    if sid not in providers():
        raise LoginError('That supplier is not in the catalog.')
    if not needs_login(sid):
        q = quote_of(providers()[sid])
        raise LoginError(('%s quotes without a login' if q.get('login') == 'none' else 'The catalog does not say %s needs a login to quote')
                         % supplier_name(sid) + ', so no login is stored for it.')
    return sid


# ---------------------------------------------------------------- the owner's actions (Settings, LOGINS)
def save(sid, user, secret):
    """store one supplier's login: the secret into the keystore only, the rest into the index"""
    sid = _supplier(sid)
    if not isinstance(user, str) or not USER.fullmatch(user.strip()):
        raise LoginError('Enter the user name (letters, digits, spaces and . _ @ + -, up to 128).')
    user = user.strip()
    if not isinstance(secret, str) or not secret or len(secret) > 256 or any(ord(c) < 32 or ord(c) == 127 for c in secret):
        raise LoginError('Enter the password (up to 256 characters, on one line).')
    ks = keystore()
    if not ks.ok:
        raise LoginError(ks.why)
    with _LOCK:
        d = _load()
        old = d['logins'].get(sid)
    ks.put(sid, user, secret)
    if not ks.has(sid, user):
        raise LoginError('The keychain did not keep the login: nothing was saved.')
    if old and old.get('user') and old['user'] != user:
        try:
            ks.delete(sid, old['user'])
        except LoginError:
            pass
    with _LOCK:
        d = _load()
        d['logins'][sid] = dict(user=user, use=USE, store=ks.name, saved=_now(), test=None, used='')
        _save(d)
    _event('Settings, Logins: saved the %s login (%s, in the %s)' % (supplier_name(sid), USE_TEXT.lower(), ks.name))
    return state()


def remove(sid):
    d = _load()
    if not isinstance(sid, str) or sid not in d['logins']:
        raise LoginError('That login was removed already.')
    ks = keystore()
    gone = False
    if ks.ok:
        gone = ks.delete(sid, d['logins'][sid].get('user', ''))
    with _LOCK:
        d = _load()
        d['logins'].pop(sid, None)
        _save(d)
    _event('Settings, Logins: removed the %s login%s' % (supplier_name(sid), '' if gone or not ks.ok else ' (it was not in the keychain)'))
    return state()


SIGNERS = {'pcbway': 'pcbway'}          # (supplier -> the one quote driver that may get its saved login: quote_driver_<driver>.py beside this file)


def signer(sid, ks=None):
    """the driver that may get this supplier's saved login: the one fixed in SIGNERS (and named so in the catalog too), or the mock (the
    checks) when the keystore is a throw-away one; else None (the catalog's provider.json alone never decides where a secret goes)"""
    named = quote_of(providers().get(sid)).get('driver')
    if SIGNERS.get(sid) and named == SIGNERS[sid]: return named
    if named == 'mock' and throwaway_store(ks): return 'mock'
    return None


def _driver_module_ok(service, drv):
    """the driver object comes from its own file beside this one (quote_driver_<service>.py), or is approvals.py's mock"""
    mod = sys.modules.get(type(drv).__module__)
    f = os.path.realpath(getattr(mod, '__file__', '') or '')
    here = os.path.dirname(os.path.realpath(__file__))
    if service == 'mock': return f == os.path.join(here, 'approvals.py')
    return f == os.path.join(here, 'quote_driver_%s.py' % service)


def check_login(sid, user, secret):
    """the supplier's quote driver signs in (a driver with check_login), else -> None: no driver here signs in (none installed, or no sign-in step)"""
    service = signer(sid)
    try:
        import approvals
        drv = approvals.driver(service) if service else None
        if drv is not None and not _driver_module_ok(service, drv): drv = None
    except Exception:          # (a driver that cannot be loaded here: no sign-in to try)
        drv = None
    fn = getattr(drv, 'check_login', None)
    if not fn:
        return None
    try:
        ok, text = fn(user, secret)
    except Exception as e:          # (a driver's fault: its type only, never its text, which could quote a page)
        return False, 'The sign-in check stopped (%s).' % type(e).__name__
    return bool(ok), str(text)[:160]


def test(sid):
    """Test: the keystore still holds the login and the builder can read it; then the driver's sign-in, when it has one"""
    d = _load()
    if not isinstance(sid, str) or sid not in d['logins']:
        raise LoginError('Save the login first.')
    user = d['logins'][sid].get('user', '')
    ks = keystore()
    if not ks.ok:
        result = dict(ok=False, level='missing', text=ks.why)
    else:
        try:
            value = ks.get(sid, user)
        except LoginError as e:
            value, result = None, dict(ok=False, level='missing', text=str(e))
        else:
            result = None
        if result is None and not value:
            result = dict(ok=False, level='missing', text='Not in the %s any more: save it again.' % ks.name)
        if result is None:
            signed = check_login(sid, user, Secret(value))
            value = None
            if signed is None:
                result = dict(ok=True, level='stored', text='In the %s. Sign-in not tried: no quote driver for %s signs in here.' % (ks.name, supplier_name(sid)))
            else:
                result = dict(ok=signed[0], level='signed-in' if signed[0] else 'refused', text=signed[1])
    result['at'] = _now()
    with _LOCK:
        d = _load()
        if sid in d['logins']:
            d['logins'][sid]['test'] = result
            _save(d)
    _event('Settings, Logins: tested the %s login: %s' % (supplier_name(sid), result['level']))
    return state()


# ---------------------------------------------------------------- THE ONE WAY a quote driver gets a saved login
def for_quote(supplier_or_driver):
    """-> (user, Secret) of the saved login a quote needs, read from the keystore now, server-side; None when there is none. For a supplier whose
    catalog entry says a login is needed to quote, or for the supplier whose entry names this driver. Its use: quotes only (the caller is a quote
    driver run by the approvals queue); ordering and payment always need the owner. The secret is never written anywhere by this function."""
    d = _load()['logins']
    sid = supplier_or_driver if supplier_or_driver in d else next(
        (k for k in sorted(d) if quote_of(providers().get(k)).get('driver') == supplier_or_driver), None)
    if not sid or not needs_login(sid):
        return None
    user = d[sid].get('user', '')
    ks = keystore()
    if not ks.ok:
        return None
    service = signer(sid, ks)
    caller = os.path.realpath(sys._getframe(1).f_code.co_filename)
    here = os.path.dirname(os.path.realpath(__file__))
    if not service or caller != (os.path.realpath(__file__) if service == 'mock' else os.path.join(here, 'quote_driver_%s.py' % service)):
        return None          # (only the supplier's own driver file, beside this one, gets its login; the mock's: through mock_signed_in, here)
    value = ks.get(sid, user)
    if not value:
        return None
    with _LOCK:
        x = _load()
        if sid in x['logins']:
            x['logins'][sid]['used'] = _now()
            _save(x)
    _event('Quotes: the %s login was used for a quote (quotes only)' % supplier_name(sid))
    return user, Secret(value)


def mock_check(user, secret):
    """the mock shop's sign-in (approvals.py's MockDriver, the checks): any login, or only the one whose SHA-256 of user and password is
    BOARD_MOCK_LOGIN_SHA256 -> (ok, text); the secret is compared here and never leaves this file"""
    want = os.environ.get('BOARD_MOCK_LOGIN_SHA256')
    got = hashlib.sha256((user + '\n' + secret.reveal()).encode('utf-8')).hexdigest()
    if not secret or (want and not hmac.compare_digest(want, got)):
        return False, 'The mock shop refused the login (wrong user name or password).'
    return True, 'Signed in to the mock shop (nothing left this computer).'


def mock_signed_in():
    """the mock driver's sign-in at the moment it quotes: None (no login saved for the supplier whose catalog entry names the mock, or the
    keystore is not a throw-away one), else (ok, text)"""
    got = for_quote('mock')
    return mock_check(*got) if got else None


# ---------------------------------------------------------------- HTTP: GET /logins · POST /logins/save|test|remove
def token(secret):
    return hmac.new(secret.encode(), b'logins', hashlib.sha256).hexdigest()


def http(h, url, server_secret):
    """the parent Handler has checked the Host and an Origin, if sent"""
    if not h._device():
        return h._notpaired()
    action = url.path[len('/logins'):].strip('/')
    tok = token(server_secret)
    if h.command == 'GET':
        if action:
            return h._send(404, dict(error='Unknown logins route.'))
        return h._send(200, dict(state(), token=tok, here=not h._lan()))
    if h.command != 'POST' or action not in ('save', 'test', 'remove'):
        return h._send(404, dict(error='Unknown logins route.'))
    if h._lan():
        return h._send(403, dict(error='Logins are saved, tested and removed on the computer that runs the builder.'))
    if not hmac.compare_digest(tok.encode(), (h.headers.get('X-Project-Token') or '').encode()):
        return h._send(403, dict(error='Reload Settings and try again.', reload=True))
    if h.headers.get('Sec-Fetch-Site') != 'same-origin' or not h.headers.get('Origin'):
        return h._send(403, dict(error='Only the owner changes logins, in Settings.'))
    try:
        n = int(h.headers.get('Content-Length') or 0)
        if not 0 < n <= 4096:
            raise LoginError('Invalid request size.')
        d = h._json_body()
        if not isinstance(d, dict):
            raise LoginError('Expected a JSON object.')
        if action == 'save':
            out = save(d.get('supplier'), d.get('user'), d.get('secret'))
        elif action == 'test':
            out = test(d.get('supplier'))
        else:
            out = remove(d.get('supplier'))
        d = None
        return h._send(200, dict(out, token=tok, here=True))
    except LoginError as e:
        return h._send(400, dict(error=str(e)))
    except ValueError:          # (a body that is not JSON: never its text)
        return h._send(400, dict(error='Expected a JSON object.'))


def main(argv=None):
    """python3 v10/work/logins.py [list|offered]: the saved logins (never a secret) or the suppliers a login can be saved for"""
    a = (argv if argv is not None else sys.argv[1:]) or ['list']
    if a[0] == 'offered':
        print(json.dumps(offered(), indent=1, ensure_ascii=False))
    elif a[0] == 'list':
        print(json.dumps(dict(store=state()['store'], logins=listing()), indent=1, ensure_ascii=False))
    else:
        print('usage: logins.py [list|offered]   (logins are saved in the builder: Settings, LOGINS)')
        return 2
    return 0


if __name__ == '__main__':
    sys.exit(main())
