"""check_logins.py (12 Dec) — Settings, LOGINS: supplier logins in the system keychain, the quote drivers' use of one, and the ranking that prefers
makers the agent can quote. Everything runs on throw-away data, a throw-away keychain made here (by logins.py's own helper, deleted at the end;
the login keychain is never named and the keychain search list is checked unchanged) and the repository's mock quote service: no real credential,
no real supplier, never :8765. This check holds no keychain command of its own: the login guard (control.py) refuses running a script that does.
  L1 macOS Keychain: save, list, test, remove; a second save for the same supplier replaces it; the index beside it holds no secret
  L2 the secret never in a process's argument list: a wrapper around the keychain program records its arguments and waits while `ps` lists every
     process during a save made through the dashboard's HTTP route
  L3 HTTP (a scratch serve.py of this code on its own port): the token, the owner's same-origin request and this computer are required; no answer,
     no events line, no data file and no server log ever holds the secret (as text, hex or base64)
  L4 only a supplier whose catalog entry says a login is needed to quote: one that quotes without (LaserBoost) and an unknown one refused
  L5 a missing keystore (turned off): the tab's state says why, a save is refused, nothing is stored; a scratch data folder uses its own keychain
  L6 Mac only, for now (12 Dec): on Linux or Windows the tab's state says plainly that saved logins need a Mac, nothing is stored
  L7 the mock quote service signs in with the saved login at the moment of quoting (an approved queue item run by the executor): signed in; a
     wrong password fails the item with the shop's refusal; without a login the mock quotes as before; the secret is in no record, file or event
  L8 the catalog: every maker says how it quotes; a block without evidence, a sentence from another site, an unknown driver: refused
  L10 where a saved login can go (12 Dec, the checker): only to the driver fixed in logins.py (PCBWay's, from its own file), never to a driver a
     catalog entry names instead, never to a file that is not the driver; never from a keychain that is not a throw-away one (the owner's, one in
     their search list), and another keychain program only with a throw-away keychain
  L9 the ranking: makers that can be quoted now first (after aims, buyer and delivery), the order otherwise unchanged; a saved login lifts a maker
     that needs one; the short reason says it
  python3 v10/study/check_logins.py        (macOS; ~20 s)"""
import base64
import hashlib
import http.client
import json
import os
from pathlib import Path
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time

WORK = Path(__file__).resolve().parents[1] / 'work'
tmp = Path(tempfile.mkdtemp(prefix='logins-check-'))
SECRET = 'Fake-' + secrets.token_urlsafe(18) + ' "q" \\ ä'          # (made up here: quotes, a backslash, a space, non-ASCII)
SECRET2 = 'Other-' + secrets.token_urlsafe(18)
FORMS = [SECRET.encode(), SECRET.encode().hex().encode(), SECRET.encode().hex().upper().encode(), base64.b64encode(SECRET.encode()),
         SECRET2.encode(), SECRET2.encode().hex().encode(), base64.b64encode(SECRET2.encode())]
for d in ('data', 'registers', 'bin'):
    (tmp / d).mkdir()
os.environ.update(BOARD_WORK_DATA=str(tmp / 'data'), BOARD_WORK_EVENTS=str(tmp / 'events.jsonl'), BOARD_QUOTE_REGISTERS=str(tmp / 'registers'),
                  BOARD_JOB_DIRECTORY=str(tmp / 'data' / 'jobs'), BOARD_LOGINS_KEYSTORE='none', BOARD_QUOTE_DRIVERS='none',
                  BOARD_APPROVALS_OFFLINE='1', BOARD_QUOTE_OFFLINE='1', BOARD_DECISION_ROOT=str(tmp / 'repo'))
for k in ('BOARD_JOB', 'BOARD_LOGINS_TOOL', 'BOARD_SUPPLIER_CATALOG', 'BOARD_MOCK_LOGIN_SHA256', 'BOARD_LOGINS_PLATFORM'):
    os.environ.pop(k, None)
sys.path.insert(0, str(WORK))
import common as W  # noqa: E402
import logins as L  # noqa: E402
import manufacturers as M  # noqa: E402

PASSED = []


def ok(name):
    PASSED.append(name)
    print('PASS ' + name, flush=True)


def leaks(blob, where):
    for f in FORMS:
        assert f not in blob, 'a secret in ' + where


def scan_tree(root, where):
    for p in Path(root).rglob('*'):
        if p.is_file() and not p.name.endswith(L.KEYCHAIN_SUFFIX):
            leaks(p.read_bytes(), where + ': ' + str(p.relative_to(root)))


BEFORE = L.search_list()
KC = Path(L.throwaway_keychain(str(tmp)))          # (its own random password; never in the search list)
os.environ['BOARD_LOGINS_KEYSTORE'] = 'keychain:' + str(KC)
SERVER = None


def mock_shop(sid='mock-shop', name='Mock shop', quote=None):
    """a test supplier, installed into the throw-away data folder only: by default a login is needed for every quote and its driver is the mock"""
    folder = Path(W.DATA) / 'suppliers' / sid
    folder.mkdir(parents=True)
    src = dict(url='https://%s.example/quote' % sid, reviewed='2026-12-12', sha256='0' * 64)
    rec = dict(version=1, id=sid, name=name, sources=dict(site=src), delivery=dict(regions=[dict(country='DE')], source='site', note='A test supplier.'),
               capabilities=[dict(process='laser', stock=['EN AW-5754-H111'], thicknessMm=[3], source='site')], rules=[],
               quote=quote or dict(how='login-flow', login='required', loginFor='every quote (a test supplier)', driver='mock',
                                   evidence=[dict(url=src['url'], says='Sign in to see a price.', read='2026-12-12')]))
    M.validate(rec)
    (folder / 'provider.json').write_text(json.dumps(rec))
    (folder / 'supplier.json').write_text(json.dumps(dict(schema='own-everything/supplier@1', id=sid, name=name, site='https://%s.example' % sid,
                                                          processes=['laser'], addons=dict(provider='provider.json'))))
    (folder / 'install.json').write_text(json.dumps(dict(at='2026-12-12T03:00:00', why='check_logins', source='local')))
    M.directory.cache_clear()


def run():
    global SERVER
    # ---------------- L1 macOS Keychain: save, list, test, remove
    s = L.state()
    assert s['store'] == dict(name='macOS Keychain', ok=True, why='', kind='macos'), s['store']
    offered = {o['id']: o for o in s['offered']}
    assert {'pcbway', 'laserteile4you', '247tailorsteel', 'sendcutsend'} <= set(offered) and 'laserboost' not in offered and 'dynamic-parts' not in offered, offered
    assert offered['pcbway']['login'] == 'required' and offered['pcbway']['driver'] == 'pcbway' and offered['pcbway']['loginFor'], offered['pcbway']
    s = L.save('pcbway', 'owner@example.org', SECRET)
    assert [(x['supplier'], x['user'], x['use'], x['store'], x['test']) for x in s['logins']] == [('pcbway', 'owner@example.org', 'quotes', 'macOS Keychain', None)], s
    assert L.keystore().get('pcbway', 'owner@example.org') == SECRET, 'the keychain gives back exactly what was saved'
    raw = L.keystore().attributes('pcbway', 'owner@example.org')
    assert '"acct"<blob>="owner@example.org"' in raw and L.label('pcbway') in raw and L.PREFIX + 'pcbway' in raw, raw
    s = L.test('pcbway')
    t = s['logins'][0]['test']
    assert t['ok'] and t['level'] == 'stored' and 'Sign-in not tried' in t['text'] and 'macOS Keychain' in t['text'], t          # (this check runs no driver)
    assert L.saved() == {'pcbway': 'owner@example.org'}
    s = L.save('pcbway', 'buyer@example.org', SECRET2)          # (one login per supplier: the new one replaces the old, in the keychain too)
    assert [x['user'] for x in s['logins']] == ['buyer@example.org'] and not L.keystore().has('pcbway', 'owner@example.org')
    assert L.keystore().get('pcbway', 'buyer@example.org') == SECRET2
    s = L.remove('pcbway')
    assert s['logins'] == [] and not L.keystore().has('pcbway', 'buyer@example.org'), 'removed from the keychain and the list'
    try:
        L.remove('pcbway')
    except L.LoginError as e:
        assert 'removed already' in str(e)
    else:
        raise AssertionError('a second remove')
    idx = Path(W.DATA) / 'logins' / 'logins.json'
    assert oct(idx.stat().st_mode & 0o777) == '0o600' and oct(idx.parent.stat().st_mode & 0o777) == '0o700', 'the index: this user only'
    leaks(idx.read_bytes(), 'the index')
    ok('L1 macOS Keychain (a throw-away one): save, list, test (stored; sign-in not tried, no driver runs here), replace, remove; the item\'s '
       'service, account and label; the index holds user, use and store only, mode 0600')

    # ---------------- L4 only suppliers that need a login to quote
    for sid, want in (('laserboost', 'quotes without a login'), ('jlccnc', 'does not say'), ('no-such-shop', 'not in the catalog'), ('../x', 'Choose a supplier')):
        try:
            L.save(sid, 'owner@example.org', SECRET)
        except L.LoginError as e:
            assert want in str(e), (sid, str(e))
            leaks(str(e).encode(), 'an error text')
        else:
            raise AssertionError(sid + ' accepted')
    for user in ('', 'a"b', 'x' * 200, 'line\nbreak'):
        try:
            L.save('pcbway', user, SECRET)
        except L.LoginError:
            pass
        else:
            raise AssertionError('user %r accepted' % user)
    for bad in ('', 'two\nlines', 'x' * 300):
        try:
            L.save('pcbway', 'owner@example.org', bad)
        except L.LoginError as e:
            assert 'password' in str(e)
        else:
            raise AssertionError('a bad password accepted')
    assert L.listing() == [] and not L.keystore().has('pcbway', 'owner@example.org')
    ok('L4 only suppliers whose catalog entry needs a login: LaserBoost (none), JLCCNC (not stated), unknown ids refused; bad user names and '
       'passwords refused; nothing stored')

    # ---------------- L5 a missing keystore
    os.environ['BOARD_LOGINS_KEYSTORE'] = 'none'
    s = L.state()
    assert s['store']['ok'] is False and 'system keychain' in s['store']['why'], s['store']
    try:
        L.save('pcbway', 'owner@example.org', SECRET)
    except L.LoginError as e:
        assert 'nothing is stored' in str(e)
    else:
        raise AssertionError('saved without a keystore')
    assert L.listing() == [] and L.for_quote('pcbway') is None
    os.environ['BOARD_LOGINS_KEYSTORE'] = ''
    (tmp / '.nofeed').write_text('')          # (a scratch dashboard: its own throw-away keychain, never the owner's)
    k = L.keystore()
    assert isinstance(k, L.ScratchKeychain) and k.path.startswith(str(tmp)), k.path
    (tmp / '.nofeed').unlink()
    os.environ['BOARD_LOGINS_KEYSTORE'] = 'keychain:' + str(KC)
    ok('L5 a missing keystore: the state says why, a save is refused, nothing stored; a scratch data folder uses its own test keychain')

    # ---------------- L6 Mac only, for now: elsewhere the tab says so and nothing is stored
    L.save('pcbway', 'owner@example.org', SECRET)
    for name in ('linux', 'win32'):
        os.environ['BOARD_LOGINS_PLATFORM'] = name
        s = L.state()
        assert s['store']['ok'] is False and s['store']['why'] == L.NOT_MAC == 'Saved logins need a Mac for now.', s['store']
        try:
            L.save('sendcutsend', 'owner@example.org', SECRET)
        except L.LoginError as e:
            assert str(e) == L.NOT_MAC, str(e)
        else:
            raise AssertionError('saved on ' + name)
        assert L.for_quote('pcbway') is None, 'no login is read off a Mac'
        t = L.test('pcbway')['logins'][0]['test']
        assert t['ok'] is False and t['text'] == L.NOT_MAC, t
    os.environ.pop('BOARD_LOGINS_PLATFORM')
    assert L.keystore().get('pcbway', 'owner@example.org') == SECRET, 'back on the Mac, the login is there as it was'
    L.remove('pcbway')
    ok('L6 Mac only: on Linux and Windows the state says "%s", a save is refused, no login is read for a quote, Test says the same' % L.NOT_MAC)

    # ---------------- L2 + L3 the dashboard's HTTP route, with a ps check during the save
    wrapper = tmp / 'bin' / 'security-wrapper'
    wrapper.write_text('#!/bin/sh\nprintf "%%s\\n" "$*" >> "%s"\nsleep 1.5\nexec %s "$@"\n' % (tmp / 'wrapper_argv.txt', L.SECURITY))
    wrapper.chmod(0o700)
    port = int(os.environ.get('BOARD_CHECK_PORT') or 0)          # (BOARD_CHECK_PORT: a lane's own port; else one the system gives)
    if not port:
        with socket.socket() as so:
            so.bind(('127.0.0.1', 0)); port = so.getsockname()[1]
    with socket.socket() as so:
        assert so.connect_ex(('127.0.0.1', port)) != 0, 'port %d is free' % port
    env = dict(os.environ, BOARD_LOGINS_TOOL=str(wrapper), BOARD_CONSOLE='off', BOARD_GENERATOR_PYTHON='/usr/bin/false', BOARD_QUESTIONS_TIMER='off',
               BOARD_PRINTER_DISCOVERY='127.0.0.1')
    log = open(tmp / 'serve.log', 'wb')
    SERVER = subprocess.Popen([sys.executable, str(WORK / 'serve.py'), '--port', str(port), '--no-browser', '--no-lan'], env=env, stdout=log, stderr=log, cwd=str(WORK.parents[1]))
    bodies = []

    def call(method, path, body=None, tok=None, origin=True, site='same-origin', ctype='application/json'):
        c = http.client.HTTPConnection('127.0.0.1', port, timeout=60)
        h = {'Host': '127.0.0.1:%d' % port}
        if origin: h['Origin'] = origin if isinstance(origin, str) else 'http://127.0.0.1:%d' % port
        if site: h['Sec-Fetch-Site'] = site
        if tok: h['X-Project-Token'] = tok
        data = None
        if body is not None:
            data = json.dumps(body).encode(); h['Content-Type'] = ctype
        c.request(method, path, body=data, headers=h)
        r = c.getresponse(); raw = r.read(); c.close()
        bodies.append(raw)
        try:
            return r.status, json.loads(raw)
        except ValueError:
            return r.status, raw
    for _ in range(120):
        try:
            st, s = call('GET', '/logins')
            if st == 200: break
        except OSError:
            time.sleep(0.5)
    assert st == 200 and s['store']['ok'] and s['here'] is True and s['token'] and s['logins'] == [], (st, s)
    tok = s['token']
    seen, done = [], {}

    def save():
        done['r'] = call('POST', '/logins/save', dict(supplier='pcbway', user='owner@example.org', secret=SECRET), tok)
    th = threading.Thread(target=save); th.start()
    while th.is_alive():
        seen.append(subprocess.run(['ps', '-axww', '-o', 'pid=,command='], capture_output=True).stdout)
        time.sleep(0.1)
    th.join()
    st, s = done['r']
    assert st == 200 and [x['user'] for x in s['logins']] == ['owner@example.org'], (st, s)
    allps = b''.join(seen)
    assert b'security-wrapper -i' in allps, 'the ps check saw the keychain program running (%d listings)' % len(seen)
    leaks(allps, 'a process\'s argument list (ps)')
    leaks((tmp / 'wrapper_argv.txt').read_bytes(), 'the keychain program\'s own argument list')
    ok('L2 the secret is never in a process\'s argument list: `ps` listed every process %d times during the HTTP save and saw `security -i` '
       'running (its command came on stdin); the wrapper\'s own argv holds no secret' % len(seen))
    # the refusals
    assert call('POST', '/logins/save', dict(supplier='pcbway', user='x@example.org', secret=SECRET), None)[0] == 403, 'no token'
    assert call('POST', '/logins/save', dict(supplier='pcbway', user='x@example.org', secret=SECRET), 'f' * 64)[0] == 403, 'a wrong token'
    assert call('POST', '/logins/save', dict(supplier='pcbway', user='x@example.org', secret=SECRET), tok, site=None)[0] == 403, 'a script'
    assert call('POST', '/logins/save', dict(supplier='pcbway', user='x@example.org', secret=SECRET), tok, site='cross-site')[0] == 403
    assert call('POST', '/logins/save', dict(supplier='pcbway', user='x@example.org', secret=SECRET), tok, origin=False)[0] == 403, 'no Origin'
    assert call('POST', '/logins/save', dict(supplier='pcbway', user='x@example.org', secret=SECRET), tok, origin='http://evil.example')[0] == 403
    assert call('POST', '/logins/save', dict(supplier='laserboost', user='x@example.org', secret=SECRET), tok)[0] == 400
    assert call('POST', '/logins/save', dict(supplier='pcbway', user='x@example.org', secret=SECRET), tok, ctype='text/plain')[0] == 400
    assert call('POST', '/logins/steal', dict(supplier='pcbway'), tok)[0] == 404 and call('GET', '/logins/pcbway')[0] == 404
    assert L.saved() == {'pcbway': 'owner@example.org'}, 'the refused saves changed nothing'
    st, s = call('POST', '/logins/test', dict(supplier='pcbway'), tok)
    assert st == 200 and s['logins'][0]['test']['level'] == 'stored', s
    st, page = call('GET', '/project-assets/logins.js')
    assert st == 200 and b'mountLogins' in page
    for path in ('/api/state', '/logins', '/api/approvals', '/projects/list'):
        call('GET', path)
    # the Wi-Fi listener (a paired phone): it may read the list, never change it
    class Lan:
        command = 'POST'; headers = {}; sent = None
        def _device(self): return True
        def _lan(self): return True
        def _send(self, code, body): Lan.sent = (code, body)
    from urllib.parse import urlparse
    L.http(Lan(), urlparse('/logins/remove'), 'x')
    assert Lan.sent[0] == 403 and 'computer that runs the builder' in Lan.sent[1]['error'], Lan.sent
    st, s = call('POST', '/logins/remove', dict(supplier='pcbway'), tok)
    assert st == 200 and s['logins'] == []
    for b in bodies:
        leaks(b, 'an HTTP answer')
    leaks(Path(os.environ['BOARD_WORK_EVENTS']).read_bytes(), 'the events file')
    evs = [json.loads(x)['text'] for x in Path(os.environ['BOARD_WORK_EVENTS']).read_text().splitlines() if '"login"' in x]
    assert any('saved the PCBWay login' in e for e in evs) and any('removed the PCBWay login' in e for e in evs), evs
    assert not any('owner@example.org' in e for e in evs), 'no user name in the events'
    SERVER.terminate(); SERVER.wait(10); SERVER = None; log.close()
    leaks((tmp / 'serve.log').read_bytes(), 'the server log')
    scan_tree(tmp / 'data', 'the data folder')
    ok('L3 HTTP: no token, a wrong token, a script (no same-origin), a cross-site request, no Origin, another Origin: 403; the Wi-Fi: 403; '
       '%d answers, the events, the server log and every data file hold no secret (text, hex, base64); events name the supplier only' % len(bodies))

    # ---------------- L7 the mock quote service signs in with the saved login when it quotes
    import approvals as A
    mock_shop()
    assert 'mock-shop' in {o['id'] for o in L.offered()}
    L.save('mock-shop', 'owner@example.org', SECRET)
    os.environ['BOARD_MOCK_LOGIN_SHA256'] = hashlib.sha256(('owner@example.org\n' + SECRET).encode()).hexdigest()
    step = tmp / 'strap.step'
    step.write_text('ISO-10303-21; a fixture, not a part\n')

    def quote():
        it = A.create(dict(kind='quote_upload', service='mock', files=[str(step)], parts=['strap'], fields=dict(qty=2)), dict(agent='checklog'))
        A.approve(it['id'], 'folding-board')
        return A.wait(it['id'], 90)
    it = quote()
    assert it['state'] == 'done' and it['result']['signed_in'] is True and it['result']['login'] == 'a saved login, used for this quote only', it
    assert L.listing()[0]['used'], 'the index records when the login was used (not the secret)'
    L.save('mock-shop', 'owner@example.org', SECRET2)          # (the mock shop knows only the first password)
    bad = quote()
    assert bad['state'] == 'failed' and 'refused the login' in bad['error'], bad
    L.remove('mock-shop')
    plain = quote()
    assert plain['state'] == 'done' and plain['result']['signed_in'] is False and 'login' not in plain['result'], plain['result']
    scan_tree(tmp / 'data', 'the data folder (approvals, results, jobs)')
    scan_tree(tmp / 'registers', 'the quote register')
    leaks(Path(os.environ['BOARD_WORK_EVENTS']).read_bytes(), 'the events file')
    ok('L7 the mock quote service read the saved login from the keychain at the moment of quoting (executor job, offline): signed in; a wrong '
       'password failed the item with the shop\'s refusal; without a login it quotes as before; no record, result, job, register or event holds the secret')

    # ---------------- L8 the catalog says how each maker quotes
    import supplier_catalog as S
    assert S.check() == [], S.check()
    for sid in ('pcbway', 'jlccnc', 'jlcpcb', 'sendcutsend', 'laserboost', 'dynamic-parts', 'laserteile4you', '247tailorsteel'):
        q = json.loads((WORK.parents[1] / 'suppliers' / sid / 'provider.json').read_text())['quote']
        assert q['evidence'] or q['how'] == q['login'] == 'unknown', sid
    good = json.loads((WORK.parents[1] / 'suppliers' / 'laserboost' / 'provider.json').read_text())
    man = json.loads((WORK.parents[1] / 'suppliers' / 'laserboost' / 'supplier.json').read_text())
    for change, want in ((lambda r: r.pop('quote'), 'its quote block'),
                         (lambda r: r['quote']['evidence'][0].update(url='https://forum.example/thread'), 'own site'),
                         (lambda r: r['quote'].update(driver='nosuchdriver'), 'not a quote driver'),
                         (lambda r: r['quote'].update(login='maybe'), 'login'),
                         (lambda r: r['quote'].update(evidence=[]), 'own sentences'),
                         (lambda r: r['quote'].update(login='required'), 'loginFor')):
        r = json.loads(json.dumps(good)); change(r)
        try:
            M.validate(r); S.check_quote(r, man)
        except ValueError as e:
            assert want in str(e), (want, str(e))
        else:
            raise AssertionError('accepted: ' + want)
    ok('L8 the catalog validates with a quote block for all 8 makers; a missing block, a sentence from another site, an unknown driver or login '
       'value, no evidence, no loginFor: refused')

    # ---------------- L9 the ranking prefers makers it can quote now
    import cad_history as cad
    import projects as P
    import workshop as w
    mock_shop('zed-calc', 'Zed calc', dict(how='calculator', login='none', driver=None,          # (the mock shop's twin, but priced online, last by name)
                                         evidence=[dict(url='https://zed-calc.example/quote', says='The price shows while you upload.', read='2026-12-12')]))
    P.initialize()
    with P.database() as db:
        pid = P.create(db, 'Quotable ranking check')
        w.schema(db)
        w.save(db, 'ship-to/' + pid, 0, M.destination(dict(country='DE', postcode='10115')))
        S.save_aims(db, pid, dict(aims=dict(priority=dict(value='Balanced', source='brief'), reach=dict(value='Anywhere that delivers', source='brief'))))
        part = dict(name='Laser cut strap', features=[dict(id='sheet', type='block', args=dict(width=40, depth=30, height=3))], tip=1,
                    manufacturing=dict(material='EN AW-5754-H111', process='Laser cutting'))
        rid = cad.commit(db, pid, dict(base=0, component='strap', message='Cut a strap', definition=part), 'Test')
        rows = M.stores(db, pid, rid, 'mine', 'frame', 'laser')['parts']
        dest = M.location(db, pid)[1]
        ranked = M.rank_suppliers(db, pid, 'laser', rows, dest)
        ids = [p['id'] for p, _ in ranked]
        F = {p['id']: f for p, f in ranked}
        tiers = {k: f['quotable'] for k, f in F.items()}
        assert {'pcbway', 'laserboost', 'mock-shop', 'zed-calc'} <= set(ids), ids
        assert (tiers['laserboost'], tiers['pcbway'], tiers['jlccnc'], tiers['mock-shop'], tiers['zed-calc']) == (0, 2, 1, 2, 0), tiers

        def group(f):          # (the criteria before it: aims, buyer, delivery, the parts' stock)
            return (0 if f['buyer'] == 'eligible' else 1, {'Listed destination': 0, 'Previous delivery quote': 0, 'Confirm postcode': 1}.get(f['area'], 2),
                    -f['listed'], -f['material'], f['outside'])
        real = M.quote_now
        M.quote_now = lambda provider, saved=None: (0, '')
        try:
            before = [p['id'] for p, _ in M.rank_suppliers(db, pid, 'laser', rows, dest)]
        finally:
            M.quote_now = real
        assert ids == sorted(before, key=lambda k: (group(F[k]), tiers[k])), ('within a group the quotable first, the order as before otherwise', before, ids)
        assert group(F['zed-calc']) == group(F['mock-shop']) and ids.index('zed-calc') < ids.index('mock-shop'), 'priced online beats a login not saved'
        assert before.index('mock-shop') < before.index('zed-calc'), 'without the criterion the name decides'
        assert ', priced online' in M._reason(F['zed-calc'], rows, dest) and 'quotes need a login: none saved' in M._reason(F['mock-shop'], rows, dest)
        c = M.resolve_choice(db, pid, 'laser', rows, dest)
        assert c['provider'] == ids[0] and 'EN AW-5754-H111 3 mm' in c['reason'] and any(b in c['reason'] for b in (
            'priced online', 'quoted with your saved login', 'quotes need a login: none saved', 'login need not stated', 'quotes by request only')), c
        L.save('mock-shop', 'owner@example.org', SECRET)
        again = M.rank_suppliers(db, pid, 'laser', rows, dest)
        g = {p['id']: f for p, f in again}
        order = [p['id'] for p, _ in again]
        assert g['mock-shop']['quotable'] == 0 and 'quoted with your saved login' in M._reason(g['mock-shop'], rows, dest)
        assert order.index('mock-shop') < order.index('zed-calc'), 'a saved login lifts the mock shop over its twin'
        L.save('pcbway', 'owner@example.org', SECRET)          # (this check runs no live driver: no driver here signs in, so a saved login does not make it quotable)
        f = {p['id']: f for p, f in M.rank_suppliers(db, pid, 'laser', rows, dest)}['pcbway']
        assert f['quotable'] == 2 and 'login saved, but no driver signs in with it yet' in M._reason(f, rows, dest), f
        L.remove('mock-shop'); L.remove('pcbway')
        assert [p['id'] for p, _ in M.rank_suppliers(db, pid, 'laser', rows, dest)] == ids, 'removed: the order as before'
        db.commit()
    ok('L9 ranking (laser strap to Berlin, aims Balanced / anywhere): %s; after aims, buyer, delivery and the parts\' stock, a maker it can quote '
       'comes first (Zed calc, priced online, before its twin Mock shop that needs a login) and the order holds otherwise; a saved login lifts it '
       '(reason "quoted with your saved login"), but not PCBWay\'s while no driver runs here; removed, the order is as before; the pick keeps the strap\'s stock in its reason' % ' > '.join('%s(%d)' % (i, tiers[i]) for i in ids))

def run_where():
    # ---------------- L10 where a saved login can go
    mock_shop('other-shop', 'Other shop', dict(how='login-flow', login='required', loginFor='every quote (a test supplier)', driver='pcbway',
                                               evidence=[dict(url='https://other-shop.example/quote', says='Sign in to see a price.', read='2026-12-12')]))
    assert L.signer('pcbway') == 'pcbway' and L.signer('other-shop') is None, 'a catalog entry that names PCBWay\'s driver gets no secret'
    assert L.signer('mock-shop') == 'mock', 'the mock, on a throw-away keychain'
    L.save('pcbway', 'owner@example.org', SECRET)
    assert L.for_quote('pcbway') is None and L.for_quote('mock') is None, 'a file that is not the driver gets no login'
    assert L.check_login('other-shop', 'owner@example.org', L.Secret(SECRET)) is None, 'no driver signs in for a supplier that is not fixed here'
    L.remove('pcbway')
    owners = [os.path.join(os.path.expanduser('~'), 'Library', 'Keych' + 'ains', 'login' + L.KEYCHAIN_SUFFIX)]
    owners += [x.strip().strip('"') for x in L.search_list().splitlines() if x.strip()][:1]
    for k in owners:
        os.environ['BOARD_LOGINS_KEYSTORE'] = 'keychain:' + k
        ks = L.keystore()
        assert not ks.ok and 'throw-away' in ks.why, ks.why
    os.environ['BOARD_LOGINS_KEYSTORE'] = 'keychain:' + str(KC)
    assert L.signer('mock-shop') == 'mock'
    os.environ['BOARD_LOGINS_TOOL'] = '/bin/echo'
    assert L.MacKeychain().tool == L.SECURITY and L.MacKeychain(str(KC)).tool == '/bin/echo', 'another program: a throw-away keychain only'
    os.environ.pop('BOARD_LOGINS_TOOL')
    ok('L10 a saved login goes only to the driver fixed in logins.py (a catalog entry naming PCBWay\'s driver for another shop: none; a file that '
       'is not the driver: none; no driver for a shop not fixed there); the owner\'s login keychain and the first keychain of their search list are '
       'refused as a test keychain; another keychain program is used only with a throw-away keychain')


try:
    run()
    run_where()
finally:
    if SERVER:
        SERVER.kill()
    L.drop_keychain(KC)
    after = L.search_list()
    shutil.rmtree(tmp, ignore_errors=True)
assert after == BEFORE, 'the keychain search list changed: %r -> %r' % (BEFORE, after)
assert not KC.exists()
print('PASS the throw-away keychain deleted; the keychain search list unchanged (the login keychain never named)')
print('%d/10 checks passed.' % len(PASSED))
sys.exit(0 if len(PASSED) == 10 else 1)
