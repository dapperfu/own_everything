"""The supplier catalog and a project's sourcing aims (11 Dec 2026; 12 Dec: one source, the catalog's own repository).

THE CATALOG. Suppliers live in their own public repository, github.com/makermate/own_everything_public_suppliers_list, laid out as
index.json (one line per supplier: id, processes, items it sells, where it is based, the countries it delivers to), schema.json (the manifest's
format) and one folder per supplier with its manifest supplier.json and the add-ons it names: provider.json (a maker's design rules, stock, PCB
rules, delivery and buyer evidence and how it quotes: manufacturers.py reads it) and shop.json (what a shop sells and its terms: the shop
catalog for bought parts). Suppliers add and change themselves there by pull request; its check runs this file's validator
(log.py suppliers check <folder>, below).

WHERE THE BUILDER READS IT (12 Dec, NEXT 2.4). From a copy of the repository on this computer, outside the builder (cache_root(): macOS
~/Library/Application Support/Own Everything/suppliers, Windows %LOCALAPPDATA%\\Own Everything\\suppliers, Linux $XDG_DATA_HOME/own-everything/
suppliers; BOARD_SUPPLIER_CACHE: another folder). It is the newest commit of the repository's main (BOARD_SUPPLIER_CATALOG_REF: another branch
or commit) as a .tar.gz from GitHub's API, no git needed. It is asked for anonymously first, which is all the public repository needs. Only
when GitHub refuses that (401, 403 or 404, for example its rate limit): with a token the builder is given (BOARD_SUPPLIER_CATALOG_TOKEN, GH_TOKEN or GITHUB_TOKEN), sent only to GitHub's
API, never to the download address; else through the GitHub CLI's own sign-in (gh api), which keeps its token to itself: the builder never
reads a saved token (12 Dec: the login guard refuses code that has gh hand one out). It is fetched on first use, on demand (log.py suppliers
refresh) and on a schedule: when the copy was last checked more than a day ago (BOARD_SUPPLIER_CATALOG_MAX_AGE_H), at the next read, in the
background in the dashboard. A fetch whose index.json or schema.json does not read leaves the copy in use as it was; after a failed fetch the
next try waits an hour. Before use, every entry is validated (check_entry: its line in index.json, its manifest against schema.json, its add-ons
with the builder's validators and the quote block from its own site): a broken entry is refused with its reason, and the builder's own copy of
it stands in when it has one. With no copy at all (a fresh install offline) the builder's small built-in fallback serves: suppliers/ in this
repository, the 21 suppliers its checks name. It is not the whole catalog: the checks that need that (check_sourcing, check_supplier_choice) read
a throw-away copy of this computer's copy, else fetch one into it (v10/study/catalog_copy.py), and stop with the reason when neither works.
Nothing is fetched with BOARD_SUPPLIER_CATALOG_OFFLINE=1, nor where BOARD_APPROVALS_OFFLINE=1 or BOARD_QUOTE_OFFLINE=1 (a scratch dashboard,
ui_serve.sh and ui_check.sh, and the checks that set them): these read the copy if there is one, else the fallback. Any other process, a check
run without them included, reads this computer's copy and fetches it when it is missing or a day old, as the dashboard does. BOARD_SUPPLIER_CATALOG=fallback
reads only the fallback; =<folder> reads a folder laid out like the repository (a contributor's clone): its broken entries are refused, and
nothing stands in for them.

INSTALL. A user's builder never takes the whole catalog: it INSTALLS into its local data (<data>/suppliers/<id>/) only the suppliers a
project matches (its delivery country, the processes its parts need, its aims: a local-only aim takes only suppliers based there) and
the ones the owner or the agent names. The Manufacturing panel, the ranking and the choices read only installed suppliers. A supplier the owner
adds (Manufacturing's Add supplier, through the chat) with its design rules and delivery evidence passes the same validator and is installed the
same way, so it is listed, ranked and compared like a catalog one (NEXT 2.5); with its manifest alone it joins the project's own suppliers.
  python3 v10/work/log.py suppliers <project> [match | install <id> ... | installed | aims [key=value ...] --basis "..." | add <file.json>]
  python3 v10/work/log.py suppliers check [<folder>] | refresh | status

AIMS. The sourcing questionnaire the agent answers from the brief before it asks anything (never 'which supplier'): cost against
finish, quantity, local or worldwide, speed, special materials or certifications. Each aim records its value and where it came from
(brief, answer, assumed, default). The ranking in manufacturers.rank_suppliers and the install above read them."""
from contextlib import contextmanager
import io
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tarfile
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

try:
    import fcntl
except ImportError:                                                   # (Windows: refreshes are not serialised; the copy is still swapped whole)
    fcntl = None

import common as W
import workshop

REPO = Path(__file__).resolve().parents[2]
SLUG = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
ADDONS = ('provider', 'shop')
EU = frozenset('AT BE BG CY CZ DE DK EE ES FI FR GR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK'.split())

# The questionnaire: key -> (question for the owner, options (the first is the default when nothing says otherwise), what it changes)
AIMS = {
    'priority': ('What matters more for the made parts?', ['Lowest cost', 'Balanced', 'Best finish'],
                 'cost against finish: lowest cost prefers no minimum order and no import'),
    'quantity': ('How many of these will you make?', ['One', 'A few (2 to 20)', 'A batch (more than 20)'],
                 'one-offs avoid minimum orders; batches compare quantity prices'),
    'reach': ('Where should the parts be made?', ['Anywhere that delivers', 'My region (same customs area)', 'Only my country'],
              'local or worldwide: limits the suppliers installed and ranked'),
    'speed': ('How soon do you need the parts?', ['No rush', 'Within two weeks', 'As fast as possible'],
              'speed: faster prefers suppliers closer to the destination'),
    'special': ('Any special material, finish or certification?', None, 'special materials or certifications the suppliers must list'),
}
SOURCES = ('brief', 'answer', 'assumed', 'default')


# ---- where the catalog comes from (12 Dec, NEXT 2.4: the repository is its one source; suppliers/ here is only the built-in fallback) ----
REPOSITORY = 'makermate/own_everything_public_suppliers_list'
UPSTREAM = 'https://github.com/' + REPOSITORY
API = 'https://api.github.com'
FALLBACK = REPO/'suppliers'
DOWNLOAD_HOST = 'codeload.github.com'          # (where GitHub's API sends a repository's .tar.gz)
TIMEOUT = 15                                   # seconds per request
RETRY_S = 3600                                 # after a failed fetch, the next try waits an hour (the copy, else the fallback, serves meanwhile)
MAX_TARBALL, MAX_FILE, MAX_FILES, MAX_TOTAL = 20_000_000, 2_000_000, 5000, 60_000_000
FILES = re.compile(r'(?:index\.json|schema\.json|README\.md|CONTRIBUTING\.md|[a-z0-9]+(?:-[a-z0-9]+)*/(?:supplier|provider|shop)\.json)')
REDIRECTS = (301, 302, 303, 307, 308)
_LOCK = threading.RLock()


class CatalogError(Exception):
    """the repository could not be read (the copy in use, else the fallback, serves): str(e) says why in plain words"""


def cache_root():
    """the copy of the repository on this computer, outside the builder (as workshop_cura.engines_dir: the user's local data area)"""
    given = os.environ.get('BOARD_SUPPLIER_CACHE')
    if given:
        return Path(given)
    home = Path.home()
    if sys.platform == 'darwin':
        return home/'Library'/'Application Support'/'Own Everything'/'suppliers'
    if sys.platform == 'win32':
        return Path(os.environ.get('LOCALAPPDATA') or home/'AppData'/'Local')/'Own Everything'/'suppliers'
    return Path(os.environ.get('XDG_DATA_HOME') or home/'.local'/'share')/'own-everything'/'suppliers'


def setting():
    """what BOARD_SUPPLIER_CATALOG asks for: 'repository' (unset, the default), 'fallback', or a folder laid out like the repository"""
    value = (os.environ.get('BOARD_SUPPLIER_CATALOG') or '').strip()
    if value in ('', 'upstream', 'repository'):
        return 'repository'
    return value


def offline():
    """never fetch: the switch, or the flags a scratch dashboard (ui_serve.sh, ui_check.sh) and some checks set (nothing leaves this computer
    there). A process without them, a check run plainly included, fetches as the dashboard does (catalog_copy.py keeps a check off the owner's copy)."""
    return any(os.environ.get(k) == '1' for k in ('BOARD_SUPPLIER_CATALOG_OFFLINE', 'BOARD_APPROVALS_OFFLINE', 'BOARD_QUOTE_OFFLINE'))


def ref():
    return (os.environ.get('BOARD_SUPPLIER_CATALOG_REF') or 'main').strip()


def api():
    return (os.environ.get('BOARD_SUPPLIER_CATALOG_API') or API).rstrip('/')


def max_age_s():
    try:
        return max(0.0, float(os.environ.get('BOARD_SUPPLIER_CATALOG_MAX_AGE_H') or 24)) * 3600
    except ValueError:
        return 24 * 3600.0


def installed_folder():
    return Path(W.DATA)/'suppliers'


def _json(path):
    return json.loads(Path(path).read_bytes())


def _mtime(path):
    try:
        return os.stat(path).st_mtime_ns
    except OSError:
        return 0


def _write_json(path, data):
    tmp = path.with_name('.%s.%s.tmp' % (path.name, secrets.token_hex(4)))
    tmp.write_text(json.dumps(data, indent=1))
    os.replace(tmp, path)


def _pointer():
    """(folder, meta) of the copy of the repository in use (current.json names it), or (None, {})"""
    root = cache_root()
    try:
        meta = _json(root/'current.json')
        name = meta['folder']
        if isinstance(name, str) and re.fullmatch(r'catalog-[0-9a-f]{12}', name) and (root/name/'index.json').is_file():
            return root/name, meta
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None, {}


def _status():
    """the last fetch: {attempt, ok, error, checked, commit, via, why} (status.json)"""
    try:
        data = _json(cache_root()/'status.json')
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


# ---- fetching the repository ----
class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None                                                   # (the caller follows it itself, without the token)


_OPENER = build_opener(_NoRedirect)


def _request(url, accept=None, token=None, limit=MAX_TARBALL):
    """GET -> (200, body) or (a redirect's code, its Location). A token rides only on this request, never on a redirect."""
    headers = {'User-Agent': 'own-everything-builder'}
    if accept:
        headers.update({'Accept': accept, 'X-GitHub-Api-Version': '2022-11-28'})
    if token:
        headers['Authorization'] = 'Bearer ' + token
    try:
        with _OPENER.open(Request(url, headers=headers), timeout=TIMEOUT) as r:
            body = r.read(limit + 1)
    except HTTPError as e:
        if e.code in REDIRECTS:
            return e.code, e.headers.get('Location') or ''
        raise
    except (URLError, OSError) as e:
        raise CatalogError('GitHub cannot be reached (%s)' % (getattr(e, 'reason', None) or type(e).__name__)) from None
    if len(body) > limit:
        raise CatalogError('the download is larger than %d MB' % (limit // 1_000_000))
    return 200, body


def _given_token():
    """a GitHub token the builder was given for a private repository: its own setting; for GitHub's API also GH_TOKEN or GITHUB_TOKEN"""
    given = (os.environ.get('BOARD_SUPPLIER_CATALOG_TOKEN') or '').strip()
    if given or api() != API:                                         # (a test's own API gets only the test's token)
        return given
    return (os.environ.get('GH_TOKEN') or os.environ.get('GITHUB_TOKEN') or '').strip()


def _gh():
    """the GitHub CLI, when this computer has it and its sign-in may be used (never for a test's own API)"""
    if api() != API or os.environ.get('BOARD_SUPPLIER_CATALOG_GH') == 'off':
        return None
    return shutil.which('gh') or shutil.which('gh', path='/opt/homebrew/bin:/usr/local/bin')          # (launchd's PATH has no Homebrew)


def _gh_api(path, accept, limit):
    """the GitHub CLI asks GitHub's API with its own sign-in and hands back only the answer (it follows the download itself)"""
    gh = _gh()
    if not gh:
        return None
    env = dict(os.environ)
    env.setdefault('HOME', str(Path.home()))          # (launchd starts the dashboard without HOME, and gh finds its own sign-in from it)
    try:
        run = subprocess.run([gh, 'api', '--method', 'GET', '-H', 'Accept: ' + accept, path.lstrip('/')], capture_output=True, timeout=120,
                             stdin=subprocess.DEVNULL, env=env)
    except (OSError, subprocess.SubprocessError) as e:
        raise CatalogError('the GitHub CLI could not ask GitHub (%s)' % type(e).__name__) from None
    if run.returncode != 0:
        raise CatalogError('the GitHub CLI could not read it either: the builder uses its built-in suppliers (suppliers/) meanwhile')          # (16 Dec: a stranger is never told to sign in to read a public catalog)
    if len(run.stdout) > limit:
        raise CatalogError('the download is larger than %d MB' % (limit // 1_000_000))
    return run.stdout


def _api(path, accept, limit):
    """GitHub's API -> (code, body or Location, how): anonymously (a public repository needs nothing more), then, when it answers as for a
    private one, with the token the builder was given, else through the GitHub CLI's own sign-in"""
    url = api() + path
    try:
        code, body = _request(url, accept, None, limit)
        return code, body, 'anonymous'
    except HTTPError as e:
        if e.code not in (401, 403, 404):
            raise CatalogError('GitHub answered %d' % e.code) from None
        first = e.code
    token = _given_token()
    if token:
        try:
            code, body = _request(url, accept, token, limit)
            return code, body, 'token'
        except HTTPError as e:
            raise CatalogError('the suppliers repository answered %d with the token' % e.code) from None
    body = _gh_api(path, accept, limit)
    if body is not None:
        return 200, body, 'gh'
    raise CatalogError('the suppliers repository answered %d: the builder uses its built-in suppliers (suppliers/) until it can read it '
                       '(a private copy: BOARD_SUPPLIER_CATALOG_TOKEN or the GitHub CLI signed in)' % first)


def _commit():
    """the commit ref() names now (40 hex characters), and how it was read"""
    _, body, how = _api('/repos/%s/commits/%s' % (REPOSITORY, quote(ref(), safe='')), 'application/vnd.github.sha', 4096)
    sha = body.decode('ascii', 'replace').strip() if isinstance(body, bytes) else ''
    if not re.fullmatch(r'[0-9a-f]{40}', sha):
        raise CatalogError('GitHub did not name a commit for ' + ref()[:80])
    return sha, how


def _tarball(sha):
    """the repository at that commit as a .tar.gz: GitHub's API sends it on to its download address, which is fetched without any token"""
    code, body, _ = _api('/repos/%s/tarball/%s' % (REPOSITORY, sha), 'application/vnd.github+json', MAX_TARBALL)
    if code in REDIRECTS:
        to, base = urlsplit(body), urlsplit(api())
        hosts = {base.hostname} | ({DOWNLOAD_HOST} if api() == API else set())
        if to.scheme != base.scheme or to.hostname not in hosts:
            raise CatalogError('GitHub sent the download to an unexpected address')
        code, body = _request(body, None, None, MAX_TARBALL)
    if code != 200 or not isinstance(body, bytes):
        raise CatalogError('GitHub did not send the repository')
    return body


def _unpack(blob, staging):
    """only the catalog's own files (index.json, schema.json, README.md, CONTRIBUTING.md, <id>/supplier|provider|shop.json), each written by this
    code under the staging folder: links, devices, absolute or parent paths and anything else in the archive are skipped; sizes are capped"""
    staging.mkdir(parents=True)
    count = total = 0
    try:
        with tarfile.open(fileobj=io.BytesIO(blob), mode='r:gz') as tar:
            for member in tar:
                count += 1
                if count > MAX_FILES:
                    raise CatalogError('the repository holds too many files')
                if not member.isfile():
                    continue
                rel = '/'.join(member.name.split('/')[1:])          # (GitHub's archive: one top folder, <owner>-<repo>-<commit>/)
                if not FILES.fullmatch(rel):
                    continue
                if member.size > MAX_FILE:
                    raise CatalogError(rel + ' is larger than 2 MB')
                total += member.size
                if total > MAX_TOTAL:
                    raise CatalogError('the repository is larger than 60 MB')
                data = tar.extractfile(member).read(MAX_FILE + 1)
                dest = staging.joinpath(*rel.split('/'))
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(data[:MAX_FILE])
    except (tarfile.TarError, EOFError, OSError) as e:
        raise CatalogError('the download is not a readable archive (%s)' % type(e).__name__) from None


@contextmanager
def _lock(root, wait):
    """one refresh at a time on this computer (the dashboard, the agents' commands, the checks)"""
    handle = open(root/'refresh.lock', 'a+')
    got = fcntl is None
    try:
        deadline = time.monotonic() + (60 if wait else 0)
        while not got:
            try:
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                got = True
            except OSError:
                if time.monotonic() >= deadline:
                    break
                time.sleep(0.2)
        yield got
    finally:
        if got and fcntl is not None:
            fcntl.flock(handle, fcntl.LOCK_UN)
        handle.close()


def _cleanup(root, keep):
    for path in root.iterdir():
        try:
            if path.name.startswith('catalog-') and path.is_dir() and path.name not in keep:
                shutil.rmtree(path, ignore_errors=True)
            elif path.name.startswith('.staging-') and path.is_dir() and time.time() - path.stat().st_mtime > 3600:
                shutil.rmtree(path, ignore_errors=True)
        except OSError:
            pass


def refresh(wait=True, why='on demand'):
    """fetch the newest commit of the repository (ref()) into the copy on this computer and use it -> status() with its state: updated, current
    (nothing new) or busy (another refresh runs). A download whose index.json or schema.json does not read is refused whole; the copy in use stays.
    Every entry is then validated before use (effective())."""
    if setting() != 'repository':
        raise CatalogError('BOARD_SUPPLIER_CATALOG names another catalog: nothing to fetch')
    if offline():
        raise CatalogError('offline (BOARD_SUPPLIER_CATALOG_OFFLINE, BOARD_APPROVALS_OFFLINE or BOARD_QUOTE_OFFLINE is set): nothing is fetched')
    root = cache_root()
    root.mkdir(parents=True, exist_ok=True)
    with _lock(root, wait) as got:
        if not got:
            return dict(status(), state='busy')
        started, old, staging = time.time(), _status(), None
        try:
            sha, how = _commit()
            folder, meta = _pointer()
            if folder is not None and meta.get('commit') == sha:
                state = 'current'
                if meta.get('ref') != ref():
                    _write_json(root/'current.json', dict(meta, ref=ref()))
            else:
                blob = _tarball(sha)
                staging = root/('.staging-%d-%s' % (os.getpid(), secrets.token_hex(4)))
                _unpack(blob, staging)
                try:
                    check_index(_json(staging/'index.json'))
                    check_schema(_json(staging/'schema.json'))
                except Exception as e:
                    raise CatalogError('its index.json or schema.json is refused: ' + _reason(e)) from None
                target = root/('catalog-' + sha[:12])
                shutil.rmtree(target, ignore_errors=True)
                staging.rename(target)
                staging = None
                _write_json(root/'current.json', dict(folder=target.name, repository=REPOSITORY, ref=ref(), commit=sha, fetched=int(time.time())))
                _cleanup(root, {target.name, folder.name if folder is not None else ''})
                state = 'updated'
            _write_json(root/'status.json', dict(attempt=int(started), ok=True, checked=int(time.time()), commit=sha, via=how, why=why))          # (whole
        except Exception as e:                                        # seconds rounded down: never in the future, so a zero age is always due)
            _write_json(root/'status.json', dict(attempt=int(started), ok=False, error=_reason(e), checked=old.get('checked'),
                                                 commit=old.get('commit'), why=why))
            raise CatalogError(_reason(e)) from None
        finally:
            if staging is not None:
                shutil.rmtree(staging, ignore_errors=True)
    with _LOCK:
        _EFFECTIVE.clear()
    return dict(status(), state=state)


_ENSURED = {}


def ensure():
    """the first use and the schedule, at most once a minute per process: no copy yet -> fetch it now (the fallback serves if that fails); a copy
    last checked more than max_age_s() ago -> check for a newer commit (in the background in the dashboard, so no page waits for it)"""
    if setting() != 'repository' or offline():
        return
    root = cache_root()
    with _LOCK:
        if time.monotonic() - _ENSURED.get(str(root), -1e9) < 60:
            return
        _ENSURED[str(root)] = time.monotonic()
    folder, _ = _pointer()
    st, now = _status(), time.time()
    if st.get('attempt') and not st.get('ok') and now - st['attempt'] < RETRY_S:
        return
    if folder is None:
        _quiet('first use')
    elif now - (st.get('checked') or 0) >= max_age_s():
        if Path(sys.argv[0] if sys.argv else '').name == 'serve.py':
            threading.Thread(target=_quiet, args=('schedule',), daemon=True, name='supplier-catalog-refresh').start()
        else:
            _quiet('schedule')


def _quiet(why):
    try:
        refresh(wait=why == 'first use', why=why)
    except Exception:                                                 # (recorded in status.json; the copy in use, else the fallback, serves)
        pass


# ---- the catalog in use: every entry validated before use ----
_EFFECTIVE = {}


def _layers():
    mode = setting()
    if mode == 'fallback':
        return [('fallback', FALLBACK)], {}
    if mode != 'repository':
        return [('folder', Path(mode))], {}
    folder, meta = _pointer()
    return ([('repository', folder)] if folder is not None else []) + [('fallback', FALLBACK)], meta


def _entries(root):
    """[(row, reason or None)] of a folder laid out like the repository, each line validated (check_entry), and notes (a line listed twice).
    Raises when its index.json or schema.json cannot be read."""
    schema_ = check_schema(_json(root/'schema.json'))
    rows = check_index(_json(root/'index.json'))
    out, seen, notes = [], set(), []
    for row in rows:
        sid = row.get('id') if isinstance(row, dict) else None
        if isinstance(sid, str) and sid in seen:
            notes.append(_label(row) + ': listed twice in index.json (the first line is used)')
            continue
        if isinstance(sid, str):
            seen.add(sid)
        try:
            check_entry(root, row, schema_)
            out.append((row, None))
        except Exception as e:
            out.append((row, _reason(e)))
    return out, notes


def _build(layers, meta):
    kind, primary = layers[0]
    try:
        entries, notes = _entries(primary)
    except Exception as e:
        if len(layers) == 1:
            raise
        rest = _build(layers[1:], {})
        rest['notes'].insert(0, 'the copy of the repository cannot be read (%s): the fallback serves' % _reason(e))
        return rest
    rows, folders, refused, stand_in, spare = [], {}, {}, {}, None
    for row, why in entries:
        sid = row.get('id') if isinstance(row, dict) else None
        if not why:
            rows.append(row)
            folders[sid] = primary
            continue
        refused[_label(row)] = why
        if len(layers) > 1 and isinstance(sid, str):
            if spare is None:
                try:
                    spare = {r['id']: r for r, bad in _entries(layers[-1][1])[0] if not bad}
                except Exception:
                    spare = {}
            if sid in spare:
                rows.append(spare[sid])
                folders[sid] = layers[-1][1]
                stand_in[sid] = 'fallback'
    return dict(kind=kind, folder=primary, rows=rows, folders=folders, refused=refused, standIn=stand_in, notes=notes, meta=meta)


def effective():
    """the catalog in use -> {kind: repository|fallback|folder, folder, rows (index lines), folders {id: the folder holding it}, refused {id: reason},
    standIn {id: 'fallback'}, notes, meta (the copy: commit, ref, fetched)}. Built once per copy and process; the copy follows a refresh."""
    ensure()
    layers, meta = _layers()
    key = tuple((str(p), _mtime(p/'index.json')) for _, p in layers)
    with _LOCK:
        hit = _EFFECTIVE.get(key)
    if hit is not None:
        return hit
    result = _build(layers, meta)
    with _LOCK:
        _EFFECTIVE.clear()
        _EFFECTIVE[key] = result
    return result


def signature():
    """what the in-process caches of the catalog (manufacturers.directory, .catalog) depend on: the catalog in use and the installed suppliers.
    A few stat calls; it also runs the schedule (ensure)."""
    ensure()
    mode = setting()
    head = cache_root()/'current.json' if mode == 'repository' else (FALLBACK if mode == 'fallback' else Path(mode))/'index.json'
    return (mode, ref(), str(head), _mtime(head), _mtime(FALLBACK/'index.json'), str(installed_folder()), _mtime(installed_folder()))


def describe(eff=None):
    eff = eff or effective()
    if eff['kind'] == 'repository':
        meta = eff['meta']
        return 'github.com/%s@%s %s' % (REPOSITORY, meta.get('ref') or 'main', str(meta.get('commit') or '')[:7])
    if eff['kind'] == 'fallback':
        return "the builder's fallback (suppliers/)"
    return str(eff['folder'])


def source():
    """where the catalog in use comes from, in words (install.json, the overview)"""
    return describe()


def folder():
    """the catalog folder in use: the copy of the repository, else the fallback (or the folder BOARD_SUPPLIER_CATALOG names)"""
    return effective()['folder']


def _iso(t):
    return time.strftime('%Y-%m-%dT%H:%M:%S', time.localtime(t)) if isinstance(t, (int, float)) and t > 0 else None


def status():
    """where the catalog comes from now, what was fetched when, and every refused entry with its reason"""
    eff = effective()
    st = _status() if setting() == 'repository' else {}
    meta = eff['meta']
    return dict(source=describe(eff), kind=eff['kind'], repository=UPSTREAM, ref=ref(), commit=meta.get('commit'), fetched=_iso(meta.get('fetched')),
                checked=_iso(st.get('checked')), via=st.get('via'),
                lastTry=dict(at=_iso(st.get('attempt')), ok=bool(st.get('ok')), error=st.get('error')) if st else None,
                offline=offline(), cache=str(cache_root()), suppliers=len(eff['rows']),
                refused=[dict(id=k, reason=v, standIn=eff['standIn'].get(k)) for k, v in eff['refused'].items()], notes=list(eff['notes']))


def index():
    """the index lines of the catalog in use (validated entries only)"""
    return effective()['rows']


def countries(codes):
    from manufacturers import COUNTRIES
    out = set()
    for code in codes:
        out |= COUNTRIES if code == 'WORLD' else EU if code == 'EU' else {code}
    return out


def area(country):
    return 'EU' if country in EU else country


def manifest(sid):
    if not isinstance(sid, str) or not SLUG.fullmatch(sid):
        raise ValueError('A supplier id is lowercase words joined by hyphens.')
    eff = effective()
    if sid not in eff['folders']:
        why = eff['refused'].get(sid)
        raise ValueError(sid + ': not in the supplier catalog' + (' (refused: ' + why + ')' if why else '') + '.')
    data = _json(eff['folders'][sid]/sid/'supplier.json')
    if data.get('schema') != 'own-everything/supplier@1' or data.get('id') != sid:
        raise ValueError(sid+': its supplier.json is not own-everything/supplier@1 with this id.')
    return data


def local_folders():
    """the folders holding supplier add-ons on this computer: the catalog in use (the copy of the repository; the fallback for what stands in),
    then the installed copies"""
    return list(dict.fromkeys(effective()['folders'].values())) + [installed_folder()]


def addon_files(name):
    """every <id>/<name> add-on on this computer: the catalog's (validated entries), then installed copies of suppliers it lacks (a supplier the
    owner added, or one the catalog no longer lists)"""
    eff = effective()
    seen = {}
    for row in eff['rows']:
        path = eff['folders'][row['id']]/row['id']/name
        if path.is_file():
            seen[row['id']] = path
    root = installed_folder()
    for path in sorted(root.glob('*/'+name)) if root.is_dir() else []:
        if SLUG.fullmatch(path.parent.name):
            seen.setdefault(path.parent.name, path)
    return [seen[k] for k in sorted(seen)]


def based(sid):
    """where a supplier makes or dispatches from, as its manifest says: the catalog's entry, else an installed one (a supplier the owner added)"""
    eff = effective()
    paths = ([eff['folders'][sid]/sid/'supplier.json'] if sid in eff['folders'] else []) + [installed_folder()/sid/'supplier.json']
    for path in paths:
        try:
            return [c for c in _json(path).get('based') or [] if isinstance(c, str)]
        except (OSError, ValueError, AttributeError):
            continue
    return []


def schema():
    """schema.json of the catalog in use (else the fallback's)"""
    for root in (folder(), FALLBACK):
        try:
            return check_schema(_json(Path(root)/'schema.json'))
        except Exception:
            continue
    raise ValueError('schema.json cannot be read.')


def installed():
    """{id: {manifest, installed: {at, why, source}}} of the suppliers installed into the local data"""
    out = {}
    root = installed_folder()
    for path in sorted(root.glob('*/supplier.json')) if root.is_dir() else []:
        try:
            meta = json.loads((path.parent/'install.json').read_text())
        except (OSError, ValueError):
            meta = {}
        out[path.parent.name] = dict(json.loads(path.read_text()), installed=meta)
    return out


def _clear_caches():
    import manufacturers
    manufacturers.directory.cache_clear()
    manufacturers.catalog.cache_clear()


def install(ids, why):
    """copy each supplier's manifest and the add-ons it names from the catalog in use into the local data -> the ids newly installed"""
    done = []
    have = installed()
    for sid in dict.fromkeys(ids):
        if sid in have:
            continue
        data = manifest(sid)
        eff = effective()
        src = eff['folders'][sid]
        target = installed_folder()/sid
        tmp = target.with_name('.'+sid+'.part')
        shutil.rmtree(tmp, ignore_errors=True)
        tmp.mkdir(parents=True)
        (tmp/'supplier.json').write_text(json.dumps(data, indent=1, ensure_ascii=False))
        for key, rel in data.get('addons', {}).items():
            if key not in ADDONS or rel != key+'.json':
                raise ValueError(sid+': an add-on is provider.json or shop.json.')
            (tmp/rel).write_bytes((src/sid/rel).read_bytes())
        origin = describe(eff) if src == eff['folder'] else describe(dict(eff, kind='fallback'))
        (tmp/'install.json').write_text(json.dumps(dict(at=time.strftime('%Y-%m-%dT%H:%M:%S'), why=why[:200], source=origin)))
        shutil.rmtree(target, ignore_errors=True)
        tmp.rename(target)
        done.append(sid)
    if done:
        _clear_caches()
    return done


def match(dest, processes, aims=None):
    """the catalog's suppliers for a destination and the processes a project needs, within its reach aim -> [ids]"""
    country = (dest or {}).get('country')
    if not country:
        return []
    reach = value(aims or {}, 'reach')
    out = []
    for row in index():
        if not set(row.get('processes', [])) & set(processes):
            continue
        if country not in countries(row.get('countries', [])):
            continue
        based_ = row.get('based', [])
        if reach == 'Only my country' and country not in based_:
            continue
        if reach.startswith('My region') and area(country) not in {area(c) for c in based_}:
            continue
        out.append(row['id'])
    return out


# ---- the project's aims ----
def value(aims, key):
    item = aims.get(key) or {}
    if item.get('value'):
        return item['value']
    options = AIMS[key][1]
    return options[0] if options else ''


def aims(db, pid):
    """{key: {value, source, basis, question}} with the default for each unknown aim (source 'default')"""
    version, saved = workshop.config(db, 'sourcing-aims/'+pid, {})
    out = {}
    for key, (question, options, effect) in AIMS.items():
        item = saved.get(key)
        out[key] = dict(item) if item else dict(value=options[0] if options else '', source='default', basis='')
        out[key].update(question=question, options=options, effect=effect)
    return dict(version=version, aims=out, open=[k for k in AIMS if out[k]['source'] == 'default'])


def save_aims(db, pid, data):
    """{version?, aims: {key: {value, basis, source: brief|answer|assumed}}}: the agent's answers from the brief, the owner's answers"""
    given = data.get('aims')
    if not isinstance(given, dict) or not given or set(given) - set(AIMS):
        raise ValueError('aims: some of '+', '.join(AIMS)+'.')
    version, saved = workshop.config(db, 'sourcing-aims/'+pid, {})
    for key, item in given.items():
        if not isinstance(item, dict):
            raise ValueError(key+': {value, basis, source}.')
        options = AIMS[key][1]
        val = item.get('value')
        if options:
            match_ = next((o for o in options if isinstance(val, str) and o.casefold() == val.strip().casefold()), None)
            if not match_:
                raise ValueError(key+': one of '+' | '.join(options)+'.')
            val = match_
        elif not isinstance(val, str) or len(val.strip()) > 300:
            raise ValueError(key+': up to 300 characters.')
        src = item.get('source', 'brief')
        if src not in SOURCES[:3]:
            raise ValueError(key+'.source: brief, answer or assumed.')
        basis = item.get('basis', '')
        if not isinstance(basis, str) or len(basis) > 300:
            raise ValueError(key+'.basis: why this value, up to 300 characters.')
        saved[key] = dict(value=val.strip(), source=src, basis=basis.strip())
    workshop.save(db, 'sourcing-aims/'+pid, data.get('version', version), saved)
    return aims(db, pid)


def question(key, assume=None):
    """the owner question for an open aim, in the questions API's format (project_questions.ask): a choice card (special: a text card)"""
    text, options, effect = AIMS[key]
    item = dict(kind='choice' if options else 'text', title=text, aim=key,
                instructions='This sets how the suppliers are chosen ('+effect+'). Nothing is ordered from it.')
    if options:
        item['options'] = options
    if assume:
        item['assume'] = assume
    return item


def from_answer(db, pid, key, val, src, basis=''):
    """a questions card tied to an aim was answered (or assumed at its deadline): it becomes the project's aim"""
    if key not in AIMS:
        return
    try:
        save_aims(db, pid, dict(aims={key: dict(value=val if isinstance(val, str) else str(val), source=src, basis=(basis or '')[:300])}))
    except Exception:          # (an answer that is not one of the aim's values leaves the aim as it was: the card keeps the answer)
        pass


# ---- the validator (the catalog's own pull requests, every fetched entry, a supplier the owner adds) ----
def _label(row):
    sid = row.get('id') if isinstance(row, dict) else None
    return sid if isinstance(sid, str) and SLUG.fullmatch(sid) and len(sid) <= 80 else '(an index line)'


def _reason(e):
    if isinstance(e, KeyError):
        return 'missing ' + str(e)
    if isinstance(e, json.JSONDecodeError):
        return 'not valid JSON (line %d)' % e.lineno
    if isinstance(e, (ValueError, CatalogError)):
        return str(e)[:400]
    if isinstance(e, OSError):
        return 'cannot be read (%s)' % (e.strerror or type(e).__name__)
    return ('%s: %s' % (type(e).__name__, e))[:400]


def check_index(data):
    """index.json -> its lines; raises unless it is own-everything/supplier-index@1"""
    if not isinstance(data, dict) or data.get('schema') != 'own-everything/supplier-index@1' or not isinstance(data.get('suppliers'), list):
        raise ValueError('The supplier catalog index is not own-everything/supplier-index@1.')
    return data['suppliers']


def check_schema(data):
    """schema.json -> itself; raises unless it lists its required fields and properties"""
    if (not isinstance(data, dict) or not isinstance(data.get('required'), list) or not isinstance(data.get('properties'), dict)
            or not all(isinstance(k, str) for k in data['required'])):
        raise ValueError('schema.json lists no required fields and properties.')
    return data


def check_entry(root, row, schema_):
    """one supplier: its line in index.json, its manifest against schema.json, its add-ons with the builder's validators (manufacturers.validate,
    validate_shop) and a maker's quote block from its own site (check_quote) -> its manifest. Raises with the reason."""
    import manufacturers as M
    if not isinstance(row, dict) or not isinstance(row.get('id'), str) or not SLUG.fullmatch(row['id']):
        raise ValueError('an index line needs an id of lowercase words joined by hyphens')
    sid = row['id']
    if not (root/sid/'supplier.json').is_file():
        raise ValueError('in index.json without a folder')
    data = _json(root/sid/'supplier.json')
    if not isinstance(data, dict):
        raise ValueError('supplier.json is not an object')
    missing = [k for k in schema_['required'] if k not in data]
    extra = sorted(set(data) - set(schema_['properties']))
    if missing or extra:
        raise ValueError('fields missing ' + ', '.join(missing) + ' / unknown ' + ', '.join(extra))
    if data['schema'] != 'own-everything/supplier@1' or data['id'] != sid or not isinstance(data['site'], str) or not data['site'].startswith('https://'):
        raise ValueError('schema, id and an https site')
    for key in ('processes', 'based'):
        if not isinstance(data[key], list) or not isinstance(row.get(key, []), list) or sorted(map(str, data[key])) != sorted(map(str, row.get(key, []))):
            raise ValueError(key + ' differ from index.json')
    delivery = data['delivery']
    if not isinstance(delivery, dict) or not isinstance(delivery.get('countries'), list) or not isinstance(row.get('countries', []), list) \
            or sorted(map(str, delivery['countries'])) != sorted(map(str, row.get('countries', []))):
        raise ValueError('countries differ from index.json')
    if set(data['processes']) - {'printing', *M.PROCESSES}:
        raise ValueError('an unknown process')
    if not isinstance(data['addons'], dict):
        raise ValueError('addons: {"provider": "provider.json", "shop": "shop.json"}')
    for key, rel in data['addons'].items():
        if key not in ADDONS or rel != key + '.json':
            raise ValueError('an add-on is provider.json or shop.json')
        try:
            record = _json(root/sid/rel)
            if not isinstance(record, dict):
                raise ValueError('not an object')
            (M.validate if key == 'provider' else M.validate_shop)(record)
            if record['id'] != sid:
                raise ValueError('another id')
            if key == 'provider':
                check_quote(record, data)
        except Exception as e:
            why = _reason(e)
            raise ValueError(why if why.startswith(rel + ':') else rel + ': ' + why) from None
    return data


def problems(root):
    """every problem of a folder laid out like the repository: strict, the check its pull requests pass (log.py suppliers check <folder>)"""
    root = Path(root)
    try:
        schema_ = check_schema(_json(root/'schema.json'))
        rows = check_index(_json(root/'index.json'))
    except Exception as e:
        return ['index.json and schema.json: ' + _reason(e)]
    out = []
    listed = [r.get('id') for r in rows if isinstance(r, dict)]
    folders = {p.parent.name for p in root.glob('*/supplier.json')}
    out += ['%s: a folder missing from index.json' % k for k in sorted(folders - set(listed))]
    out += ['%s: listed twice in index.json' % k for k in sorted({k for k in listed if isinstance(k, str) and listed.count(k) > 1})]
    for row in rows:
        try:
            check_entry(root, row, schema_)
        except Exception as e:
            out.append('%s: %s' % (_label(row), _reason(e)))
    return out


def check(folder_=None):
    """the validator. A folder: strict, every problem. None: the catalog in use, as it is used. Each entry was validated before use (a refused one
    is not used: status() names it with its reason), so what remains to check is the builder's own fallback; an explicit folder is checked strictly."""
    if folder_ is not None:
        return problems(folder_)
    mode = setting()
    if mode not in ('repository', 'fallback'):
        return problems(mode)
    effective()
    return problems(FALLBACK)


def check_quote(provider, manifest_):
    """(12 Dec) a catalog maker says how it quotes (provider.json's quote block, manufacturers.validate_quote): every sentence from its own site,
    and a driver this builder has (v10/work/quote_driver_<id>.py, or the mock)"""
    import manufacturers as M
    q = provider.get('quote')
    if not isinstance(q, dict):
        raise ValueError('provider.json: its quote block (how it quotes, whether a login is needed, its driver, the sentences that say so)')
    own = {M.registrable(urlsplit(u).hostname or '') for u in [manifest_['site']] + [s['url'] for s in manifest_.get('sources', [])]
           + [s['url'] for s in provider.get('sources', {}).values()]}
    for e in q['evidence']:
        if M.registrable(urlsplit(e['url']).hostname or '') not in own:
            raise ValueError('quote.evidence: ' + e['url'] + ' is not on the supplier\'s own site')
    drv = q.get('driver')
    if drv and drv != 'mock' and not (Path(__file__).resolve().parent/('quote_driver_' + drv + '.py')).is_file():
        raise ValueError('quote.driver: ' + drv + ' is not a quote driver of this builder')


# ---- a supplier the owner asks to add ----
def _install_added(man, addons, why):
    """(12 Dec, NEXT 2.5) a supplier the owner added, with its add-ons (provider.json: design rules, stock, delivery and buyer evidence, how it
    quotes; shop.json for what it sells): checked exactly as a catalog entry (check_entry, its index line made from its manifest), then
    installed into the local data as a catalog supplier is, so it is listed, ranked and compared like one. A refusal says what is missing."""
    sid = man['id']
    data = dict(man, addons={k: k + '.json' for k in addons})
    delivery = data.get('delivery') if isinstance(data.get('delivery'), dict) else {}
    row = dict(id=sid, name=data.get('name'), kind=data.get('kind'), processes=data.get('processes', []), items=data.get('items', []),
               based=data.get('based', []), countries=delivery.get('countries', []))
    root = installed_folder()
    stage = root/('.add-%s-%s' % (sid, secrets.token_hex(4)))
    try:
        (stage/sid).mkdir(parents=True)
        try:
            (stage/sid/'supplier.json').write_text(json.dumps(data, indent=1, ensure_ascii=False))
            for key, record in addons.items():
                (stage/sid/(key + '.json')).write_text(json.dumps(record, indent=1, ensure_ascii=False))
            check_entry(stage, row, schema())
        except Exception as e:
            raise ValueError(sid + ': ' + _reason(e).rstrip('.') + '. A supplier you add passes the catalog\'s own check (docs/CAD_PLAYBOOK.md, Add supplier '
                             'requests); with its manifest alone it joins this project\'s own suppliers, unchecked.') from None
        (stage/sid/'install.json').write_text(json.dumps(dict(at=time.strftime('%Y-%m-%dT%H:%M:%S'), why=why[:200], source='local')))
        target, old = root/sid, root/('.old-%s-%s' % (sid, secrets.token_hex(4)))
        if target.exists():
            target.rename(old)
        (stage/sid).rename(target)
        shutil.rmtree(old, ignore_errors=True)
    finally:
        shutil.rmtree(stage, ignore_errors=True)
    _clear_caches()
    return sid


def _drop_own(db, pid, man):
    """a supplier the project listed by its name and site only (its own suppliers) leaves that list once it is installed with its rules"""
    import manufacturers as M
    version, items = M.own_suppliers(db, pid)
    host = M.registrable(urlsplit(man.get('site') or '').hostname or '') if isinstance(man.get('site'), str) else ''
    name = str(man.get('name') or '').strip().casefold()
    gone = [s for s in items if (host and M.registrable(urlsplit(s.get('url') or '').hostname or '') == host)
            or (name and str(s.get('name') or '').strip().casefold() == name)]
    for item in gone:
        version = M.save_own(db, pid, dict(version=version, remove=item['id']))['version']
    return [s['name'] for s in gone]


def add_local(db, pid, data):
    """(11 Dec 22:10) a supplier the owner asked the agent to add (Manufacturing's Add supplier, through the chat): {manifest, provider?, shop?, note?}.
    With its add-ons (12 Dec, NEXT 2.5: design rules, stock, delivery and buyer evidence and how it quotes, from its own site) it passes the
    catalog's own check and is installed like a catalog supplier, into the local data only, replacing the project's own entry of it; with the
    manifest alone it joins this project's own suppliers (name, site, processes, note: rules not checked). A supplier already in the catalog is
    simply installed."""
    import manufacturers as M
    import projects as P
    man = data.get('manifest')
    if not isinstance(man, dict) or not isinstance(man.get('id'), str) or not SLUG.fullmatch(man['id']):
        raise ValueError('manifest: the supplier.json fields (own-everything/supplier@1), its id lowercase words joined by hyphens.')
    if any(r['id'] == man['id'] for r in index()):
        return dict(installed=install([man['id']], 'named for project ' + pid), catalog=True)
    addons = {k: data[k] for k in ADDONS if data.get(k) is not None}
    if addons:
        sid = _install_added(man, addons, 'added by the owner for project ' + pid)
        replaced = _drop_own(db, pid, man)
        return dict(installed=[sid], catalog=False, **({'replaced': replaced} if replaced else {}))
    missing = [k for k in ('schema', 'id', 'name', 'site', 'processes', 'delivery', 'sources') if k not in man]
    if missing or man.get('schema') != 'own-everything/supplier@1' or set(man) - set(schema()['properties']):
        raise ValueError('manifest: needs ' + ', '.join(missing or ['the own-everything/supplier@1 fields only']) + '.')
    site = urlsplit(man['site']) if isinstance(man['site'], str) else None
    if not site or site.scheme != 'https' or '.' not in (site.hostname or ''):
        raise ValueError('manifest.site: its https website.')
    if not man['processes'] or set(man['processes']) - set(M.PROCESSES):
        raise ValueError('manifest.processes: some of ' + ', '.join(M.PROCESSES) + '.')
    version, _ = M.own_suppliers(db, pid)
    note = P.clean(data.get('note') or 'Added through the chat: design rules not confirmed', 300, 'a note')
    return dict(own=M.save_own(db, pid, dict(version=version, add=dict(name=man['name'], url=man['site'], processes=man['processes'], note=note))))


def overview(db, pid):
    import manufacturers as M
    _, dest = M.location(db, pid)
    state = aims(db, pid)
    st = status()
    return dict(source=st['source'], catalog=dict((k, st[k]) for k in ('source', 'commit', 'fetched', 'suppliers', 'refused')),
                destination=dest, aims=state, matches=match(dest, M.PROCESSES, state['aims']),
                installed={k: dict(name=v['name'], processes=v.get('processes', []), why=v['installed'].get('why', '')) for k, v in installed().items()})


def _check_command(argv):
    if len(argv) > 1:
        print('usage: log.py suppliers check [<folder laid out like the suppliers repository>]')
        return 2
    if argv:
        found = problems(argv[0])
        try:
            count = len(check_index(_json(Path(argv[0])/'index.json')))
        except Exception:
            count = 0
        print('\n'.join(found) or 'catalog valid: %d suppliers' % count)
        return 1 if found else 0
    found = check()
    st = status()
    print('\n'.join(found) or 'catalog in use valid: %d suppliers from %s' % (st['suppliers'], st['source']))
    for item in st['refused']:
        print('refused from %s: %s: %s%s' % (st['source'], item['id'], item['reason'], ' (the builder\'s own copy is used)' if item['standIn'] else ''))
    for note in st['notes']:
        print('note: ' + note)
    return 1 if found else 0


def main(argv):
    import argparse
    import projects as P
    if argv[:1] == ['check']:
        return _check_command(argv[1:])
    if argv[:1] in (['refresh'], ['status']):
        try:
            result = refresh() if argv[0] == 'refresh' else status()
        except CatalogError as e:
            print('the supplier catalog was not refreshed: ' + str(e) + '\n' + json.dumps(status(), indent=1, ensure_ascii=False))
            return 1
        print(json.dumps(result, indent=1, ensure_ascii=False))
        return 0
    ap = argparse.ArgumentParser(prog='log.py suppliers', description='The supplier catalog, installed suppliers and a project\'s sourcing aims.')
    ap.add_argument('project', help='the project id; or check [<folder>] (validates a catalog folder, else the catalog in use), refresh (fetches the '
                                    'suppliers repository now), status (where the catalog comes from and what it refused)')
    ap.add_argument('action', nargs='?', default='overview', choices=['overview', 'match', 'install', 'installed', 'aims', 'pick', 'add'])
    ap.add_argument('values', nargs='*', help='install: supplier ids; aims: key=value ...; pick: <process> <provider>; add: a JSON file {manifest, provider?, shop?, note?}')
    ap.add_argument('--basis', default='', help='aims: why these values (the brief\'s words)')
    ap.add_argument('--reason', default='', help='pick: the one-line reason shown under Agent decides')
    a = ap.parse_args(argv)
    import manufacturers as M
    with P.database() as db:
        P.project(db, a.project)
        workshop.schema(db)
        if a.action == 'install':
            result = dict(installed=install(a.values, 'asked for project ' + a.project))
        elif a.action == 'installed':
            result = {k: v['installed'] for k, v in installed().items()}
        elif a.action == 'match':
            _, dest = M.location(db, a.project)
            result = match(dest, M.PROCESSES, aims(db, a.project)['aims'])
        elif a.action == 'aims' and a.values:
            given = dict(v.split('=', 1) for v in a.values)
            result = save_aims(db, a.project, dict(aims={k: dict(value=v, basis=a.basis, source='brief') for k, v in given.items()}))
        elif a.action == 'aims':
            result = aims(db, a.project)
        elif a.action == 'pick':
            if len(a.values) != 2:
                ap.error('pick <process> <provider> --reason "..."')
            version = M.supplier_choice(db, a.project, a.values[0])['version']
            result = M.save_choice(db, a.project, dict(process=a.values[0], provider=a.values[1], by='agent', reason=a.reason, version=version))
        elif a.action == 'add':
            result = add_local(db, a.project, json.loads(Path(a.values[0]).read_text()))
        else:
            result = overview(db, a.project)
        db.commit()
    print(json.dumps(result, indent=1, ensure_ascii=False))
    return 0
