"""check_slicer_registry.py (12 Dec 2026) — D11: no other slicers yet, but built so that the community can add more later; only the slicer
used, Cura (CuraEngine). The curaengine-slicer-api repository explains how anyone can export their own printer profile; the platform carries
those instructions. In a throwaway data folder, no Docker call:
  R1 the engines are data: one entry, Cura, with its id, name, install, adapter, api and profile; an unknown slicer is refused
  R2 its adapter is workshop_cura (state, status, request) and reads its install from the entry (the source, the commit, the platform, the
     sizes, the port, the health address); Settings reaches the slicer through the registry (slicers.adapter), never by its module's name
  R3 the slicer setup box's data carries the profile steps (short lines) and the guide in the slicer's repository
  R4 the docs carry the same steps and the guide
  python3 v10/study/check_slicer_registry.py      exit 0 when every case passes"""
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'work'))
os.environ['BOARD_WORK_DATA'] = tempfile.mkdtemp(prefix='slicer-registry-')
for k in ('BOARD_SLICER_PORT', 'BOARD_SLICER_IMAGE', 'BOARD_SLICER_NAME'):
    os.environ.pop(k, None)
import slicers  # noqa: E402
import workshop_cura  # noqa: E402

GUIDE = 'https://github.com/makermate/curaengine-slicer-api#profile-management-workflow'
failed = []


class mock_docker:
    def __enter__(self):
        import subprocess
        self.calls, self.real = [], subprocess.run
        subprocess.run = lambda *a, **k: self.calls.append(a) or self.real(['true'])
        return self.calls

    def __exit__(self, *exc):
        import subprocess
        subprocess.run = self.real


def case(name):
    def run(fn):
        try:
            fn()
            print('PASS', name)
        except Exception as exc:
            failed.append(name)
            print('FAIL', name, '·', type(exc).__name__, str(exc)[:400])
        return fn
    return run


@case('R1 the engines are data: one entry, Cura, with id, name, install, adapter, api and profile; an unknown slicer is refused')
def r1():
    assert [e['id'] for e in slicers.REGISTRY] == ['cura'], 'only the slicer the builder uses'
    cura = slicers.get('cura')
    assert {'id', 'name', 'install', 'adapter', 'api', 'profile'} <= set(cura), sorted(cura)
    assert 'Cura' in cura['name'] and 'CuraEngine' in cura['name']
    assert {'kind', 'source', 'commit', 'platform', 'downloadMB', 'diskMB', 'port', 'health'} <= set(cura['install']), sorted(cura['install'])
    assert cura['install']['source'] == 'https://github.com/makermate/curaengine-slicer-api' and len(cura['install']['commit']) == 40
    try:
        slicers.get('orca')
    except LookupError:
        pass
    else:
        raise AssertionError('an unknown slicer was found')


@case('R2 its adapter is workshop_cura (state, status, request), reads its whole install from the entry, and Settings reaches it through the registry')
def r2():
    mod = slicers.adapter('cura')
    assert mod is workshop_cura and callable(mod.status) and callable(mod.request) and callable(mod.state)
    inst = slicers.get('cura')['install']
    assert (workshop_cura.REPO, workshop_cura.COMMIT, workshop_cura.DOWNLOAD_MB, workshop_cura.DISK_MB, workshop_cura.FIRST_PORT, workshop_cura.PLATFORM, workshop_cura.HEALTH) == \
        (inst['source'], inst['commit'], inst['downloadMB'], inst['diskMB'], inst['port'], inst['platform'], inst['health'])
    import urllib.request
    asked = []

    def urlopen(url, timeout=None):
        asked.append(url)
        raise OSError('no slicer here')
    with mock.patch.object(urllib.request, 'urlopen', urlopen):
        assert workshop_cura.answers(8123) is None
    assert asked == ['http://127.0.0.1:8123' + inst['health']], asked          # (up when its health address answers)
    import projects as P
    import workshop_http
    from project_http import scoped_token
    from urllib.parse import urlparse
    P.initialize()
    calls = []
    fake = SimpleNamespace(status=lambda: dict(phase='off', fake=True), state=lambda: dict(phase='on'), request=lambda a: calls.append(a) or dict(phase='checking'))

    class H:
        def __init__(self, command, headers=None): self.command, self.headers, self.out = command, headers or {}, None
        def _device(self): return True
        def _lan(self): return False
        def _send(self, code, obj, *a): self.out = (code, obj); return code
    with mock.patch.object(slicers, 'adapter', lambda sid='cura': fake):
        h = H('GET'); workshop_http.settings(h, urlparse('/workshop/state'), 'secret')
        assert h.out[0] == 200 and h.out[1]['local'] == dict(phase='off', fake=True), h.out
        h = H('POST', {'Origin': 'http://127.0.0.1', 'X-Project-Token': scoped_token('secret', 'workshop')}); workshop_http.settings(h, urlparse('/workshop/local-check'), 'secret')
        assert h.out[0] == 202 and calls == ['check'], (h.out, calls)


@case('R3 the setup box reads the profile steps (short lines) and the guide; opening it calls no Docker')
def r3():
    with mock_docker() as calls:
        s = workshop_cura.status()
    assert not calls, 'status() ran docker: ' + str(calls)
    prof = s['slicer']['profile']
    assert prof['format'] == '.3mf' and prof['guide'] == GUIDE, prof
    assert len(prof['steps']) == 3 and all(len(t) <= 90 for t in prof['steps']), prof['steps']
    assert 'Cura' in prof['steps'][0] and 'Save Project' in prof['steps'][1] and 'Import' in prof['steps'][2], prof['steps']


@case('R4 the docs carry the same steps and the guide')
def r4():
    text = (HERE.parents[1] / 'docs' / 'SLICERS.md').read_text()
    for step in slicers.get('cura')['profile']['steps']:
        assert step.split(' saves')[0].split(' in the printer')[0].replace('File > ', '') in text.replace('`', ''), step
    assert GUIDE in text and 'v10/work/slicers.py' in text


print('slicer registry: %d of 4 cases passed' % (4 - len(failed)))
sys.exit(1 if failed else 0)
