"""(12 Dec 2026, NEXT 2.4 and 2.5) The supplier catalog's one source is its own repository; the builder keeps a copy of it outside itself.

This matters for open-sourcing: a fake GitHub on 127.0.0.1 (its API and its download address) serves the catalog: nothing here
reaches the network, the owner's GitHub sign-in or the owner's data.
  C1 a fresh install, online, the repository private: the first read fetches its newest commit into a copy outside the builder and its data;
     asked anonymously first, then with the builder's token, which goes only to the API, never to the download, and is written nowhere; the
     catalog in use is that copy (a supplier the fallback lacks is in it). Public: no token is sent at all
  C2 a broken entry is refused with its reason and not used; a refused maker the fallback holds is served from it; the strict check of a
     folder (log.py suppliers check <folder>) names each problem and fails; the catalog in use stays valid and says what it refused
  C3 the network off: the copy is used and the failed try recorded, the next try waits; the offline switch never asks; with no copy (a
     fresh install offline) the built-in fallback serves, valid
  C4 a download whose index.json is broken is refused whole: the copy in use stays
  C5 the schedule: a copy checked within the day is not asked for; an older one asks for the commit and downloads only a new one; in the
     dashboard (serve.py) in the background
  C6 a hostile archive (parent and absolute paths, a link) writes nothing outside the copy's own folder; an oversized file refuses it whole
  C7 the in-process caches follow a refresh and a supplier another process installed, without a restart
  C8 (2.5) a supplier the owner adds with design rules, delivery evidence and how it quotes passes the catalog's own check and is listed,
     ranked (where it is based) and compared like a catalog one; without its quote block, with evidence from another site or without
     delivery evidence it is refused with the reason; with its manifest alone it joins the project's own suppliers, which its later add replaces
  C9 the builder's suppliers/ is only the fallback: an entry the repository dropped is not used although the fallback has it; the fallback
     passes the strict check"""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import socket
import sys
import tarfile
import tempfile
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import unquote

WORK = Path(__file__).resolve().parents[1] / 'work'
REPO = WORK.parents[1]
TMP = Path(tempfile.mkdtemp(prefix='supplier-catalog-check-'))
TOKEN = 'chk_' + os.urandom(16).hex()
for key in ('BOARD_SUPPLIER_CATALOG', 'BOARD_SUPPLIER_CATALOG_REF', 'BOARD_SUPPLIER_CATALOG_OFFLINE', 'BOARD_APPROVALS_OFFLINE', 'BOARD_QUOTE_OFFLINE',
            'BOARD_SUPPLIER_CATALOG_MAX_AGE_H', 'GH_TOKEN', 'GITHUB_TOKEN', 'BOARD_JOB'):
    os.environ.pop(key, None)
(TMP / 'data').mkdir()
os.environ.update(BOARD_WORK_DATA=str(TMP / 'data'), BOARD_WORK_EVENTS=str(TMP / 'events.jsonl'), BOARD_JOB_DIRECTORY=str(TMP / 'data' / 'jobs'),
                  BOARD_SUPPLIER_CACHE=str(TMP / 'cache'), BOARD_SUPPLIER_CATALOG_TOKEN=TOKEN, BOARD_QUOTE_DRIVERS='none')
sys.path.insert(0, str(WORK))
import manufacturers as M  # noqa: E402
import supplier_catalog as S  # noqa: E402


# ---- a fake GitHub: GET /repos/<repo>/commits/<ref> (the commit), /repos/<repo>/tarball/<sha> (302 to its download), /codeload/<sha>.tar.gz
class Hub:
    refs, blobs, log, private = {}, {}, [], True


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def reply(self, code, body=b'', kind='text/plain'):
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        auth = self.headers.get('Authorization')
        Hub.log.append((self.path, auth))
        if self.path.startswith('/codeload/'):
            blob = Hub.blobs.get(self.path[len('/codeload/'):].split('?')[0].replace('.tar.gz', ''))
            return self.reply(200, blob, 'application/x-gzip') if blob else self.reply(404)
        prefix = '/repos/' + S.REPOSITORY + '/'
        if not self.path.startswith(prefix):
            return self.reply(404)
        if Hub.private and auth != 'Bearer ' + TOKEN:
            return self.reply(404, b'{"message": "Not Found"}', 'application/json')
        rest = self.path[len(prefix):]
        if rest.startswith('commits/'):
            sha = Hub.refs.get(unquote(rest[len('commits/'):]))
            return self.reply(200, sha.encode()) if sha else self.reply(404)
        if rest.startswith('tarball/') and rest[len('tarball/'):] in Hub.blobs:
            self.send_response(302)
            self.send_header('Location', 'http://127.0.0.1:%d/codeload/%s.tar.gz?token=temporary' % (PORT, rest[len('tarball/'):]))
            self.send_header('Content-Length', '0')
            self.end_headers()
            return None
        return self.reply(404)


SERVER = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
PORT = SERVER.server_address[1]
threading.Thread(target=SERVER.serve_forever, daemon=True).start()
API = 'http://127.0.0.1:%d' % PORT
os.environ['BOARD_SUPPLIER_CATALOG_API'] = API


def closed_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]


def publish(folder, ref='main', extra=()):
    """the folder as GitHub's archive of a new commit of ref (one top folder <owner>-<repo>-<sha7>/), plus extra (TarInfo, bytes) members"""
    sha = hashlib.sha1(os.urandom(16)).hexdigest()
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode='w:gz') as tar:
        tar.add(str(folder), arcname=S.REPOSITORY.replace('/', '-') + '-' + sha[:7])          # (GitHub's top folder: <owner>-<repo>-<sha7>)
        for info, data in extra:
            tar.addfile(info, io.BytesIO(data) if data is not None else None)
    Hub.refs[ref], Hub.blobs[sha] = sha, buf.getvalue()
    return sha


def variant(name, change=None):
    """a copy of the fallback (laid out like the repository) with an extra shop the fallback lacks, then changed"""
    root = TMP / 'repos' / name
    shutil.copytree(str(S.FALLBACK), str(root))
    shutil.copytree(str(root / 'accu'), str(root / 'extra-shop'))
    for rel in ('supplier.json', 'shop.json'):
        edit(root, 'extra-shop/' + rel, lambda d: d.update(id='extra-shop'))
    index = json.loads((root / 'index.json').read_text())
    index['suppliers'].append(dict(next(r for r in index['suppliers'] if r['id'] == 'accu'), id='extra-shop'))
    (root / 'index.json').write_text(json.dumps(index))
    if change:
        change(root)
    return root


def edit(root, rel, fn):
    path = root / rel
    if path.is_dir():
        return
    data = json.loads(path.read_text())
    fn(data)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False))


def calls(prefix):
    return [(p, a) for p, a in Hub.log if p.startswith(prefix)]


def fresh_schedule():
    S._ENSURED.clear()


def run_main(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        rc = S.main(argv)
    return rc, out.getvalue()


CASES = []


def case(name):
    def wrap(fn):
        CASES.append((name, fn))
        return fn
    return wrap


@case('C1 a fresh install reads the repository into a copy outside the builder; anonymous first, the token only to the API; public: no token')
def c1():
    v1 = variant('v1')
    sha = publish(v1)
    assert not (TMP / 'cache').exists(), 'nothing fetched before the first read'
    st = S.status()                                                   # (the first read)
    assert (st['kind'], st['commit'], st['via'], st['refused']) == ('repository', sha, 'token', []), st
    assert st['suppliers'] == 22 and 'extra-shop' in {r['id'] for r in S.index()}, 'the repository\'s catalog, with a supplier the fallback lacks'
    assert S.manifest('extra-shop')['id'] == 'extra-shop' and 'extra-shop' in {s['id'] for s in M.catalog()}
    assert M.CATALOG == S.folder() and S.folder().parent == TMP / 'cache' and S.folder().name == 'catalog-' + sha[:12]
    api = calls('/repos/')
    assert api[0][1] is None and api[1][1] == 'Bearer ' + TOKEN, 'anonymous first, then the token: %r' % api[:2]
    assert calls('/codeload/') and all(a is None for _, a in calls('/codeload/')), 'the download address never gets the token'
    for path in list((TMP / 'cache').rglob('*')) + list((TMP / 'data').rglob('*')):
        assert not path.is_file() or TOKEN.encode() not in path.read_bytes(), 'the token written in ' + str(path)
    saved = os.environ.pop('BOARD_SUPPLIER_CACHE')
    try:
        home = S.cache_root()
    finally:
        os.environ['BOARD_SUPPLIER_CACHE'] = saved
    assert REPO not in home.parents and Path(os.environ['BOARD_WORK_DATA']) not in home.parents and \
        ('Own Everything' in str(home) or 'own-everything' in str(home)), 'the user\'s local data area, outside the builder: ' + str(home)
    Hub.private = False
    Hub.log.clear()
    again = S.refresh()
    assert again['state'] == 'current' and again['via'] == 'anonymous' and not any(a for _, a in Hub.log), 'public: no token at all'
    Hub.private = True


@case('C2 a broken entry is refused with its reason; a refused maker the fallback holds stands in from it; the strict check names each problem')
def c2():
    def brk(root):
        edit(root, 'extra-shop/supplier.json', lambda d: d.pop('kind'))
        edit(root, 'pcbway/provider.json', lambda d: d.pop('quote'))
    v2 = variant('v2', brk)
    sha = publish(v2)
    assert S.refresh()['state'] == 'updated'
    st = S.status()
    refused = {r['id']: r for r in st['refused']}
    assert st['commit'] == sha and set(refused) == {'extra-shop', 'pcbway'}, st['refused']
    assert 'fields missing kind' in refused['extra-shop']['reason'] and refused['extra-shop']['standIn'] is None
    assert 'its quote block' in refused['pcbway']['reason'] and refused['pcbway']['standIn'] == 'fallback'
    assert 'extra-shop' not in {r['id'] for r in S.index()} and 'extra-shop' not in {s['id'] for s in M.catalog()}
    try:
        S.manifest('extra-shop')
    except ValueError as e:
        assert 'refused' in str(e) and 'fields missing kind' in str(e), e
    else:
        raise AssertionError('a refused entry was used')
    pcb = next(p for p in M.directory() if p['id'] == 'pcbway')
    assert pcb['quote']['driver'] == 'pcbway' and S.effective()['folders']['pcbway'] == S.FALLBACK, 'the builder\'s own PCBWay stands in'
    assert S.check() == [], 'the catalog in use is valid: what it uses passed'
    rc, out = run_main(['check', str(v2)])
    assert rc == 1 and 'extra-shop: fields missing kind' in out and 'pcbway: provider.json: its quote block' in out, out
    rc, out = run_main(['check'])
    assert rc == 0 and 'catalog in use valid: 21 suppliers' in out and 'pcbway: provider.json: its quote block' in out and 'own copy is used' in out, out
    rc, out = run_main(['check', str(S.FALLBACK)])
    assert rc == 0 and out.strip() == 'catalog valid: 21 suppliers', out


@case('C4 a download whose index.json is broken is refused whole; the copy in use stays')
def c4():
    before = S.status()['commit']
    bad = variant('v4', lambda root: (root / 'index.json').write_text('{"schema": "something-else", "suppliers": []}'))
    publish(bad)
    try:
        S.refresh()
    except S.CatalogError as e:
        assert 'index.json or schema.json is refused' in str(e), e
    else:
        raise AssertionError('a broken index was used')
    assert S.status()['commit'] == before and S.status()['lastTry']['ok'] is False
    assert not [p for p in (TMP / 'cache').iterdir() if p.name.startswith('.staging-')], 'no half-written copy left'


@case('C6 a hostile archive writes nothing outside the copy\'s folder (parent and absolute paths, a link); an oversized file refuses it whole')
def c6():
    v6 = variant('v6')
    marker = 'outside-' + os.urandom(4).hex()
    top = S.REPOSITORY.replace('/', '-') + '-x/'
    members = []
    for name in (top + '../../' + marker + '.json', '/' + marker + '/supplier.json', top + 'laserboost/../../' + marker + '/shop.json'):
        info = tarfile.TarInfo(name)
        info.size = 2
        members.append((info, b'{}'))
    link = tarfile.TarInfo(top + 'pcbway/shop.json')
    link.type, link.linkname = tarfile.SYMTYPE, '/etc/hosts'
    members.append((link, None))
    sha = publish(v6, extra=members)
    assert S.refresh()['commit'] == sha
    stray = [p for p in TMP.rglob('*' + marker + '*')] + [p for p in Path('/').glob(marker + '*')] + [p for p in Path(tempfile.gettempdir()).glob(marker + '*')]
    inside = [p for p in stray if S.folder() in p.parents]
    assert stray == inside, 'written outside the copy: %r' % [p for p in stray if p not in inside]
    shop = S.folder() / 'pcbway' / 'shop.json'
    assert shop.is_file() and not shop.is_symlink() and json.loads(shop.read_text())['id'] == 'pcbway', 'the link was skipped'
    big = tarfile.TarInfo(top + 'huge-shop/shop.json')
    big.size = S.MAX_FILE + 1
    publish(v6, extra=[(big, b' ' * (S.MAX_FILE + 1))])
    try:
        S.refresh()
    except S.CatalogError as e:
        assert 'larger than 2 MB' in str(e), e
    else:
        raise AssertionError('an oversized file was taken')
    assert S.status()['commit'] == sha, 'the copy in use stays'


@case('C7 the in-process caches follow a refresh and a supplier another process installed, without a restart')
def c7():
    renamed = variant('v7', lambda root: edit(root, 'laserboost/provider.json', lambda d: d.update(name='Laserboost renamed')))
    assert next(p for p in M.directory() if p['id'] == 'laserboost')['name'] != 'Laserboost renamed'
    publish(renamed)
    S.refresh()
    assert next(p for p in M.directory() if p['id'] == 'laserboost')['name'] == 'Laserboost renamed', 'the refreshed copy is read'
    man, prov = added_supplier('other-laser')
    part = S.installed_folder() / '.other-laser.part'
    part.mkdir(parents=True)
    (part / 'supplier.json').write_text(json.dumps(dict(man, addons=dict(provider='provider.json'))))
    (part / 'provider.json').write_text(json.dumps(prov))
    part.rename(S.installed_folder() / 'other-laser')                # (as another process installs: no cache_clear here)
    assert 'other-laser' in {p['id'] for p in M.directory()}, 'a supplier another process installed is read'
    shutil.rmtree(str(S.installed_folder() / 'other-laser'))
    assert 'other-laser' not in {p['id'] for p in M.directory()}


@case('C9 suppliers/ in the builder is only the fallback: an entry the repository dropped is not used; the fallback passes the strict check')
def c9():
    def drop(root):
        shutil.rmtree(str(root / 'tme'))
        index = json.loads((root / 'index.json').read_text())
        index['suppliers'] = [r for r in index['suppliers'] if r['id'] != 'tme']
        (root / 'index.json').write_text(json.dumps(index))
    publish(variant('v9', drop))
    S.refresh()
    assert (S.FALLBACK / 'tme' / 'supplier.json').is_file() and 'tme' not in {r['id'] for r in S.index()}
    assert 'tme' not in {s['id'] for s in M.catalog()}, 'the fallback never adds what the repository dropped'
    assert S.problems(S.FALLBACK) == [] and len(S.check_index(json.loads((S.FALLBACK / 'index.json').read_text()))) == 21
    assert {p.parent.name for p in S.FALLBACK.glob('*/provider.json')} == {'247tailorsteel', 'dynamic-parts', 'jlccnc', 'jlcpcb', 'laserboost',
                                                                           'laserteile4you', 'pcbway', 'sendcutsend'}
    publish(variant('v1-again'))
    S.refresh()


def added_supplier(sid='kiez-laser', name='Kiez Laser'):
    """a German laser maker the owner adds: Laserteile4you's published structure under another (fictional) site"""
    def moved(text):
        return text.replace('www.laserteile4you.de', sid + '.example').replace('laserteile4you.de', sid + '.example') \
                   .replace('laserteile4you', sid).replace('Laserteile4you', name)
    man = json.loads(moved((S.FALLBACK / 'laserteile4you' / 'supplier.json').read_text()))
    prov = json.loads(moved((S.FALLBACK / 'laserteile4you' / 'provider.json').read_text()))
    man['addons'] = dict(provider='provider.json')
    return man, prov


@case('C8 (2.5) a supplier the owner adds with design rules and delivery evidence is listed, ranked and compared like a catalog one; refusals say why')
def c8():
    import cad_history as cad
    import projects as p
    import workshop as w
    p.initialize()
    man, prov = added_supplier()
    with p.database() as db:
        pid = p.create(db, 'Catalog source check')
        w.schema(db)
        w.save(db, 'ship-to/' + pid, 0, M.destination(dict(country='DE', postcode='10115', buyerType='individual')))
        part = dict(name='Laser cut strap', features=[dict(id='sheet', type='block', args=dict(width=40, depth=30, height=3))], tip=1,
                    manufacturing=dict(material='EN AW-5754-H111', process='Laser cutting'))
        rid = cad.commit(db, pid, dict(base=0, component='strap', message='Cut a strap', definition=part), 'Test')
        for change, want in ((lambda r: r.pop('quote'), 'its quote block'),
                             (lambda r: r['quote']['evidence'][0].update(url='https://forum.example/thread'), 'own site'),
                             (lambda r: r['delivery'].update(source='nowhere'), 'Missing delivery evidence')):
            bad = json.loads(json.dumps(prov))
            change(bad)
            try:
                S.add_local(db, pid, dict(manifest=man, provider=bad))
            except ValueError as e:
                assert want in str(e) and 'kiez-laser' in str(e) and '..' not in str(e), (want, str(e))          # (12 Dec: no doubled period)
            else:
                raise AssertionError('accepted without ' + want)
            assert not (S.installed_folder() / 'kiez-laser').exists() and not list(S.installed_folder().glob('.add-*')), 'nothing installed'
        own = S.add_local(db, pid, dict(manifest=dict(schema=man['schema'], id='kiez-laser', name='Kiez Laser', site=man['site'], processes=['laser'],
                                                      delivery=dict(countries=['DE']), sources=man['sources'][:1])))['own']['items']
        assert [x['name'] for x in own] == ['Kiez Laser']
        state = M.stores(db, pid, rid, 'mine', 'frame', 'laser', 'strap')
        assert 'kiez-laser' not in {x['id'] for x in state['providers']} and [x['name'] for x in state['ownProviders']] == ['Kiez Laser'], 'unchecked: not compared'
        added = S.add_local(db, pid, dict(manifest=man, provider=prov))
        assert added == dict(installed=['kiez-laser'], catalog=False, replaced=['Kiez Laser']), added
        assert M.own_suppliers(db, pid)[1] == [], 'the project\'s own entry is replaced'
        state = M.stores(db, pid, rid, 'mine', 'frame', 'laser', 'strap')
        listed = next(x for x in state['providers'] if x['id'] == 'kiez-laser')
        assert listed['stock'] == 'Listed stock' and listed['rules'] and listed['buyer']['status'] == 'eligible', listed
        ranked = dict((pr['id'], facts) for pr, facts in M.rank_suppliers(db, pid, 'laser', state['parts']))
        assert ranked['kiez-laser']['based'] == ['DE'] and ranked['kiez-laser']['reach'] == 0, ranked['kiez-laser']
        assert 'kiez-laser' in state['choice']['ranked'], state['choice']
        offer = M.quote_data(db, pid, state, 'mine', 'frame', 'strap', 1, 'EUR')
        priced = M.quote_data(db, pid, M.stores(db, pid, rid, 'mine', 'frame', 'laser', 'strap'), 'mine', 'frame', 'strap', 1, 'EUR',
                              dict(scope=offer['scope'], provider='kiez-laser', evidence='check quote', amount=12.5, validUntil='2099-12-01', exact=True,
                                   landed=True, kind='firm', buyerConfirmed=True, version=0))
        row = next(x for x in priced['providers'] if x['id'] == 'kiez-laser')
        assert row['comparable'] and priced['lowest'] == ['kiez-laser'], (row.get('comparable'), priced['lowest'])
        overview = S.overview(db, pid)
        assert overview['installed']['kiez-laser']['why'].startswith('added by the owner') and overview['catalog']['source'].startswith('github.com/')
        db.commit()


@case('C5 the schedule: a copy checked within the day is not asked for; an older one asks for the commit, downloads only a new one; in the dashboard in the background')
def c5():
    S.refresh()
    fresh_schedule()
    Hub.log.clear()
    S.signature()
    assert Hub.log == [], 'checked within the day: nothing asked'
    os.environ['BOARD_SUPPLIER_CATALOG_MAX_AGE_H'] = '0'
    try:
        fresh_schedule()
        Hub.log.clear()
        S.signature()
        assert calls('/repos/') and not calls('/codeload/'), 'the same commit: asked, not downloaded'
        sha = publish(variant('v5'))
        fresh_schedule()
        S.signature()
        assert S.status()['commit'] == sha and calls('/codeload/'), 'a new commit is downloaded'
        sha = publish(variant('v5b'))
        argv0 = sys.argv[0]
        sys.argv[0] = str(WORK / 'serve.py')
        try:
            fresh_schedule()
            started = time.monotonic()
            S.signature()
            assert time.monotonic() - started < 0.5, 'the dashboard does not wait for it'
            for t in [t for t in threading.enumerate() if t.name == 'supplier-catalog-refresh']:
                t.join(30)
        finally:
            sys.argv[0] = argv0
        assert S.status()['commit'] == sha, 'refreshed in the background'
    finally:
        os.environ.pop('BOARD_SUPPLIER_CATALOG_MAX_AGE_H', None)


@case('C3 the network off: the copy serves, the failed try is recorded and the next waits; offline asks nothing; no copy: the fallback, valid')
def c3():
    commit = S.status()['commit']
    os.environ['BOARD_SUPPLIER_CATALOG_API'] = 'http://127.0.0.1:%d' % closed_port()
    os.environ['BOARD_SUPPLIER_CATALOG_MAX_AGE_H'] = '0'
    try:
        fresh_schedule()
        st = S.status()
        assert st['kind'] == 'repository' and st['commit'] == commit and st['lastTry']['ok'] is False and 'cannot be reached' in st['lastTry']['error'], st
        first = os.stat(TMP / 'cache' / 'status.json').st_mtime_ns
        fresh_schedule()
        S.signature()
        assert os.stat(TMP / 'cache' / 'status.json').st_mtime_ns == first, 'the next try waits an hour'
        os.environ['BOARD_SUPPLIER_CATALOG_API'] = API
        os.environ['BOARD_SUPPLIER_CATALOG_OFFLINE'] = '1'
        Hub.log.clear()
        (TMP / 'cache' / 'status.json').unlink()
        fresh_schedule()
        assert S.status()['commit'] == commit and Hub.log == [], 'offline: nothing asked, the copy serves'
        try:
            S.refresh()
        except S.CatalogError as e:
            assert 'offline' in str(e)
        else:
            raise AssertionError('offline fetched')
        os.environ.pop('BOARD_SUPPLIER_CATALOG_OFFLINE')
        os.environ['BOARD_SUPPLIER_CATALOG_API'] = 'http://127.0.0.1:%d' % closed_port()
        os.environ['BOARD_SUPPLIER_CACHE'] = str(TMP / 'cache-fresh-offline')
        fresh_schedule()
        st = S.status()
        assert st['kind'] == 'fallback' and st['suppliers'] == 21 and st['lastTry']['ok'] is False and S.check() == [], st
        assert M.CATALOG == S.FALLBACK and len(M.directory()) >= 8 and {'pcbway', 'jlcpcb', 'laserteile4you'} <= {p['id'] for p in M.directory()}
    finally:
        os.environ['BOARD_SUPPLIER_CATALOG_API'] = API
        os.environ['BOARD_SUPPLIER_CACHE'] = str(TMP / 'cache')
        os.environ.pop('BOARD_SUPPLIER_CATALOG_MAX_AGE_H', None)
        os.environ.pop('BOARD_SUPPLIER_CATALOG_OFFLINE', None)


@case('C10 (13 Dec) the chat\'s suppliers tool names every add-on a supplier the owner adds may bring (provider and shop: add_local takes them all)')
def c10():
    text = (WORK / 'project_chat.py').read_text()
    start = text.index("@tool('suppliers',")
    described = text[start:text.index('async def suppliers', start)]
    add = described[described.index('{"add":'):]
    missing = [k for k in S.ADDONS if '"%s":<%s.json' % (k, k) not in add]
    assert not missing, 'the add description lacks ' + ', '.join(missing)
    assert set(S.ADDONS) == {'provider', 'shop'}, S.ADDONS          # (a new add-on: name it in the tool's description too)


@case('C11 (13 Dec) a scratch dashboard (ui_serve.sh, ui_check.sh) reads a throw-away copy of its own, empty at each start: offline it serves the fallback, '
      'the same on every Mac, and never reads or writes this computer\'s copy')
def c11():
    for script in ('ui_serve.sh', 'ui_check.sh'):
        lines = (REPO / 'v10' / 'study' / script).read_text().splitlines()
        wipe = next(i for i, l in enumerate(lines) if l.startswith('rm -rf "$S"'))
        export = next(i for i, l in enumerate(lines) if l.startswith('export BOARD_WORK_DATA='))
        assert 'BOARD_SUPPLIER_CACHE="$S/supplier-cache"' in lines[export] and wipe < export, script + ': BOARD_SUPPLIER_CACHE in its own folder, wiped at its start'
        assert 'BOARD_APPROVALS_OFFLINE=1' in lines[export] + lines[export + 1], script + ': offline'
    own = TMP / 'scratch-dashboard' / 'supplier-cache'          # (what such a dashboard reads: its empty folder, offline)
    owner = TMP / 'cache'
    before = sorted(str(p.relative_to(owner)) for p in owner.rglob('*'))
    os.environ.update(BOARD_SUPPLIER_CACHE=str(own), BOARD_APPROVALS_OFFLINE='1')
    try:
        Hub.log.clear()
        fresh_schedule()
        st = S.status()
        assert st['kind'] == 'fallback' and st['suppliers'] == 21 and Hub.log == [], (st, Hub.log)
        assert M.CATALOG == S.FALLBACK and S.check() == [], 'the fallback serves, valid'
        assert sorted(str(p.relative_to(owner)) for p in owner.rglob('*')) == before, 'this computer\'s copy untouched'
    finally:
        os.environ['BOARD_SUPPLIER_CACHE'] = str(owner)
        os.environ.pop('BOARD_APPROVALS_OFFLINE', None)
        fresh_schedule()


def main():
    failed = 0
    for name, fn in CASES:
        try:
            fn()
            print('PASS ' + name, flush=True)
        except Exception:
            failed += 1
            print('FAIL ' + name + '\n' + traceback.format_exc(), flush=True)
    SERVER.shutdown()
    if failed:
        print('FAILED %d of %d (left for reading: %s)' % (failed, len(CASES), TMP))
        return 1
    shutil.rmtree(str(TMP), ignore_errors=True)
    print('PASS supplier catalog source: %d cases' % len(CASES))
    return 0


if __name__ == '__main__':
    sys.exit(main())
