"""The kernel failure log's own store (kernel_log.py): where it is, its cap, its appends, and that nothing in it reaches the network.

1. Appends from several processes at once stay whole JSON lines, none lost; with a small cap, the cap holds while they append.
2. The size cap holds: past it, the newest records and the first record of each signature stay, and input copies no record names go.
   The input copies keep under their own cap while the log is far under its: past it, the copies used longest ago go; a copy left
   half-written by a stopped writer goes after an hour.
3. A log whose last line was cut short (a full disk, a writer stopped in its write): the next record starts a line of its own, reads
   back, and stays through a compaction.
4. kernel_log imports nothing that can reach the network (by its code and by what importing it loads); recording a failure in the CAD
   Python opens no connection and starts no program (in another Python, cad_engine asks the CAD Python for its versions once: a local
   program), and the only modules able to reach a network it loads are the ones the standard library's reader of package versions loads
   (the engine's versions, read from the installed packages).
5. The log and its input copies are in the builder's data folder (common.DATA's rule, the main checkout's from a worktree): git ignores
   it here and in the public copy (release/public.gitignore), nothing in it is tracked, and the release copies tracked files only."""
import os
from pathlib import Path
import sys
import tempfile

if not os.environ.get('BOARD_WORK_DATA'):          # (run by hand: a scratch data folder of its own, never the builder's)
    os.environ['BOARD_WORK_DATA'] = tempfile.mkdtemp(prefix='kernel-log-store-')
WORK = Path(__file__).resolve().parents[1] / 'work'
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(WORK))
LOADED = set(sys.modules)
import kernel_log          # noqa: E402 (first: what importing it loads is known)
ADDED = set(sys.modules) - LOADED

import ast          # noqa: E402
import json          # noqa: E402
import shutil          # noqa: E402
import subprocess          # noqa: E402
import time          # noqa: E402
from unittest import mock          # noqa: E402

NETWORK = {'socket', '_socket', 'ssl', '_ssl', 'http', 'urllib', 'urllib3', 'requests', 'httpx', 'aiohttp', 'ftplib', 'smtplib', 'poplib',
           'imaplib', 'nntplib', 'telnetlib', 'xmlrpc', 'socketserver', 'asyncio', 'websocket', 'websockets', 'webbrowser', 'multiprocessing'}
WORKER = '''import sys, kernel_log
kernel_log.LIMIT_BYTES, kernel_log.NEWEST, kernel_log.FIRSTS = (int(x) for x in sys.argv[2:5])
for i in range(int(sys.argv[1])):
    kernel_log.record(kernel_log.geometry_failure('The check made no valid solid %d.' % (i % 7), 'validity check'), project='concurrent',
                      inputs=dict(worker=sys.argv[5], i=i))
'''
# What recording loads, in a process of its own; then what the standard library's reader of package versions loads, in another.
RECORDER = '''import json, sys
before = set(sys.modules)
import kernel_log
loaded = set(sys.modules)
found = kernel_log.record(kernel_log.geometry_failure('A check failure in a process of its own.', 'validity check'), inputs=dict(x=1))
print(json.dumps(dict(record=bool(found and found['engineStamp'] != 'unknown'), imported=sorted(loaded - before), recorded=sorted(set(sys.modules) - loaded))))
'''
VERSIONS = '''import json, sys
before = set(sys.modules)
from importlib import metadata
metadata.version('cadquery')
print(json.dumps(sorted(set(sys.modules) - before)))
'''


def size():
    return os.path.getsize(kernel_log.log_path())


def copies():
    return sum(p.stat().st_size for p in (Path(kernel_log.folder()) / 'inputs').iterdir())


def network(names):
    return sorted(m for m in names if m.split('.')[0] in NETWORK | {'email'})


def run():
    import common
    data = os.environ['BOARD_WORK_DATA']

    # 1. Several processes appending at once.
    for n, (count, limit, newest, firsts) in enumerate(((40, 4 << 20, 500, 500), (60, 30000, 25, 10))):
        os.environ['BOARD_WORK_DATA'] = os.path.join(data, 'concurrent-%d' % n)
        workers = [subprocess.Popen([sys.executable, '-c', WORKER, str(count), str(limit), str(newest), str(firsts), str(w)], cwd=str(WORK))
                   for w in range(8)]
        assert all(w.wait(timeout=600) == 0 for w in workers), 'every worker appends without an error'
        rows = [json.loads(line) for line in Path(kernel_log.log_path()).read_bytes().splitlines()]          # (each line whole JSON)
        assert len({r['id'] for r in rows}) == len(rows), 'no line twice'
        assert len(rows) == 8 * count if n == 0 else size() <= limit and len(rows) < 8 * count, (len(rows), size())          # (kept within its bytes)
    os.environ['BOARD_WORK_DATA'] = data
    print('eight processes appending at once: whole JSON lines, none lost; with a small cap it holds while they append')

    # 2. The size cap.
    os.environ['BOARD_WORK_DATA'] = os.path.join(data, 'capped')
    with mock.patch.multiple(kernel_log, LIMIT_BYTES=40000, NEWEST=10, FIRSTS=12):          # (12 signatures below: each keeps its first)
        made, first = [], {}
        for i in range(300):
            kind = 'abcdefghijkl'[i % 12]
            made.append(kernel_log.record(kernel_log.geometry_failure('A check failure of kind %s.' % kind, 'validity check'), inputs=dict(i=i)))
            first.setdefault(made[-1]['signature'], made[-1]['id'])
            rows = kernel_log.read()
            assert size() <= 40000, ('the log stays under its cap', i, size())
            assert [r['id'] for r in rows[-10:]] == [r['id'] for r in made[-10:]], 'the newest records stay, in order'
            assert set(first.values()) <= {r['id'] for r in rows}, 'the first record of each signature stays'
            order = [r['id'] for r in made]
            assert [order.index(r['id']) for r in rows] == sorted(order.index(r['id']) for r in rows), 'in the order they came'
        assert len(rows) < len(made) and {'inputs/' + p.name for p in (Path(kernel_log.folder()) / 'inputs').iterdir()} == {r['input'] for r in rows}
    os.environ['BOARD_WORK_DATA'] = os.path.join(data, 'copies')
    import cadquery as cq
    with mock.patch.multiple(kernel_log, INPUTS_BYTES=200 << 10):          # (the log's own cap as it ships: these records never reach it)
        for i in range(40):          # (a different solid each time, as a design changes between failures: 20 to 60 kB each as BREP)
            body = cq.Workplane().box(50 + i, 50, 10).faces('>Z').workplane().rarray(4, 4, 10, 10).hole(1 + i * .01).val()
            kernel_log.record(kernel_log.geometry_failure('The fillet of %d mm makes an invalid solid.' % i, 'fillet'), shapes=dict(solid=body),
                              inputs=dict(i=i))
            assert copies() <= 200 << 10, ('the input copies stay under their cap', i, copies())
        rows = kernel_log.read()
        assert len(rows) == 40 and size() < kernel_log.LIMIT_BYTES // 4, 'the log itself kept every record'
        assert (Path(kernel_log.folder()) / rows[-1]['shapes']['solid']).is_file(), 'the newest copy stays'
        assert not (Path(kernel_log.folder()) / rows[0]['shapes']['solid']).is_file(), 'the copy used longest ago went'
        half = [Path(kernel_log.folder()) / 'inputs' / name for name in ('.0123.brep.part', '.4567.brep.part')]
        half[0].write_bytes(b'a copy its writer did not finish' * 10000)          # (300 kB: the copies are past their cap with it)
        half[1].write_bytes(b'a copy being written')
        os.utime(half[0], (time.time() - 2 * kernel_log.STALE,) * 2)
        kernel_log.record(kernel_log.geometry_failure('The fillet makes an invalid solid once more.', 'fillet'),
                          shapes=dict(solid=cq.Workplane().box(9, 9, 9).val()))
        assert not half[0].exists() and half[1].exists(), 'a half-written copy goes once it is old, never while it may be written'
        assert (Path(kernel_log.folder()) / kernel_log.read()[-2]['shapes']['solid']).is_file(), 'the copies of the newest records stay'
    os.environ['BOARD_WORK_DATA'] = data
    print('the size cap: under its bytes, the newest records and the first of each signature kept, unnamed input copies gone;'
          ' the copies under their own cap with the log far under its, the copies used longest ago gone first')

    # 3. A log whose last line was cut short.
    os.environ['BOARD_WORK_DATA'] = os.path.join(data, 'torn')
    first = kernel_log.record(kernel_log.geometry_failure('A check failure before the cut.', 'validity check'))
    with open(kernel_log.log_path(), 'ab') as f:
        f.write(b'{"v":1,"id":"cut short","t":1')          # (no end of line: the write stopped there)
    after = kernel_log.record(kernel_log.geometry_failure('A check failure after the cut.', 'validity check'))
    assert [r['id'] for r in kernel_log.read()] == [first['id'], after['id']], 'the record after the cut reads back'
    with mock.patch.multiple(kernel_log, LIMIT_BYTES=4000):
        with open(kernel_log.log_path(), 'ab') as f:
            f.write(b'x' * 5000)          # (cut short again, and past the cap: the next record compacts the log)
        last = kernel_log.record(kernel_log.geometry_failure('A check failure after a long cut.', 'validity check'))
        assert last['id'] in {r['id'] for r in kernel_log.read()} and size() <= 4000, 'it stays through the compaction'
    os.environ['BOARD_WORK_DATA'] = data
    print('a last line cut short: the next record starts its own line, reads back and stays through a compaction')

    # 4. No network.
    tree = ast.parse((WORK / 'kernel_log.py').read_text())
    names = {a.name.split('.')[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    names |= {n.module.split('.')[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
    assert not names & (NETWORK | {'subprocess'}) and not {m.split('.')[0] for m in ADDED} & NETWORK, (names, sorted(ADDED))
    seen, armed = [], []
    sys.addaudithook(lambda event, args: seen.append(event) if armed and event.startswith(
        ('socket.', 'http.', 'urllib.', 'ftplib.', 'smtplib.', 'webbrowser.', 'subprocess.', 'os.posix_spawn', 'os.exec', 'os.fork')) else None)
    armed.append(True)
    found = kernel_log.record(kernel_log.geometry_failure('A check failure with no connection.', 'validity check'), inputs=dict(x=1))
    with kernel_log.watch('check', project='network'):
        kernel_log.note(job=dict(x=2))
    armed.clear()
    assert found and not seen, seen
    own = json.loads(subprocess.run([sys.executable, '-c', RECORDER], cwd=str(WORK), capture_output=True, text=True, check=True).stdout)
    versions = json.loads(subprocess.run([sys.executable, '-c', VERSIONS], cwd=str(WORK), capture_output=True, text=True, check=True).stdout)
    assert own['record'] and not network(own['imported']), own
    assert set(network(own['recorded'])) <= set(network(versions)), ('only what reading package versions loads', network(own['recorded']), network(versions))
    print('no network: kernel_log imports none of it; recording a failure opened no connection and started no program, and loaded only'
          ' the modules the standard library\'s package-version reader loads (%s)' % ', '.join(network(own['recorded'])[:3] + ['...']))

    # 5. Where the log is.
    assert kernel_log.data_folder() == common.DATA == data and kernel_log.folder() == os.path.join(data, 'kernel-failures')
    with mock.patch.dict(os.environ):
        del os.environ['BOARD_WORK_DATA']
        default = Path(kernel_log.data_folder())
    assert default == Path(common._main_work()[0]) / 'data', default
    main = default.parents[2]          # (the checkout the data belongs to: the main one, from a worktree)
    public = Path(tempfile.mkdtemp(prefix='kernel-log-public-'))
    subprocess.run(['git', 'init', '-q', str(public)], check=True)
    release = REPO / 'release'          # (only where the release is made: a public copy has no release folder, and its own .gitignore is the public one)
    shutil.copy(release / 'public.gitignore' if release.is_dir() else REPO / '.gitignore', public / '.gitignore')
    for name in ('failures.jsonl', 'inputs/0123.json', 'inputs/0123.brep', 'inputs/0123.step', 'crashes/1-ab.txt'):
        relative = str((default / 'kernel-failures' / name).relative_to(main))
        assert subprocess.run(['git', '-C', str(main), 'check-ignore', '-q', relative]).returncode == 0, ('ignored here', relative)
        assert subprocess.run(['git', '-C', str(public), 'check-ignore', '-q', '--no-index', relative]).returncode == 0, ('ignored in public', relative)
    shutil.rmtree(public)
    assert not subprocess.run(['git', '-C', str(REPO), 'ls-files', 'v10/work/data'], capture_output=True, text=True, check=True).stdout          # (a release copies tracked files only)
    print('the log is in the builder\'s data folder: ignored here and in the public copy, and never tracked')


if __name__ == '__main__':
    run()
    print('PASS check_kernel_log_store')
