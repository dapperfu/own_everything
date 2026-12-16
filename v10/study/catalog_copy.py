"""(12 Dec 2026, NEXT 2.4) The suppliers repository's whole catalog for a check that needs it (check_sourcing, check_supplier_choice).

The builder ships only a small fallback (suppliers/: the suppliers its checks name); the catalog itself lives in its own repository,
github.com/makermate/own_everything_public_suppliers_list. use() points the check at a throw-away folder (BOARD_SUPPLIER_CACHE) holding it:
  - a copy of the copy this computer keeps (read, never written: the check runs offline, and the owner's copy stays as it is), else
  - the repository fetched into the throw-away folder now: the network, and while the repository is private the GitHub CLI's sign-in
    (gh auth login) or BOARD_SUPPLIER_CATALOG_TOKEN.
With neither, the check stops at once with the reason (exit 1). It never runs on the fallback alone, where it would fail on a bare count.
Call use() once the check's own data folder is set (BOARD_WORK_DATA) and before the check first reads the catalog."""
import atexit
import os
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))

TEST_FLAGS = ('BOARD_APPROVALS_OFFLINE', 'BOARD_QUOTE_OFFLINE')          # (a scratch dashboard's and a test's: lifted for this one fetch only)


def use():
    """-> supplier_catalog.status() of the catalog the check reads: the repository's, from the throw-away folder"""
    import supplier_catalog as S
    os.environ.pop('BOARD_SUPPLIER_CATALOG', None)                     # (the repository's catalog, never the fallback or another folder)
    kept, _ = S._pointer()                                             # (this computer's copy: BOARD_SUPPLIER_CACHE as given, else its usual place)
    cache = Path(tempfile.mkdtemp(prefix='own-everything-catalog-'))
    atexit.register(shutil.rmtree, str(cache), True)
    if kept is not None:
        shutil.copytree(str(kept), str(cache / kept.name))
        shutil.copy2(str(kept.parent / 'current.json'), str(cache / 'current.json'))
    os.environ['BOARD_SUPPLIER_CACHE'] = str(cache)
    os.environ['BOARD_SUPPLIER_CATALOG_MAX_AGE_H'] = '1000000'         # (used as it is: no check for a newer commit during the run)
    if kept is None:
        if os.environ.get('BOARD_SUPPLIER_CATALOG_OFFLINE') == '1':
            stop(S, 'BOARD_SUPPLIER_CATALOG_OFFLINE=1, and this computer keeps no copy of it')
        lifted = {k: os.environ.pop(k) for k in TEST_FLAGS if k in os.environ}
        try:
            S.refresh(why='check')
        except S.CatalogError as e:
            stop(S, 'this computer keeps no copy of it, and it could not be fetched: ' + str(e))
        finally:
            os.environ.update(lifted)
    st = S.status()
    if st['kind'] != 'repository':
        stop(S, 'the catalog in use is ' + st['source'])
    return st


def stop(S, why):
    raise SystemExit('FAIL %s needs the suppliers repository\'s catalog (%s): %s. The builder\'s fallback (suppliers/) is not the whole '
                     'catalog. With the network it is fetched (while the repository is private, after gh auth login); once the dashboard '
                     'or log.py suppliers refresh has fetched it, the check also runs offline.' % (Path(sys.argv[0]).name, S.UPSTREAM, why))
