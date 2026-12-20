"""Every failure of the CAD kernel is logged in this copy of the builder only (kernel_log.py), shaped for a later report, and a broken log
never breaks a CAD run. (check_kernel_log_store.py proves the log's folder, its caps, its appends and that nothing reaches the network;
check_kernel_log_hooks.py the export, the stress mesher, the shop-rule measuring, the clash proofs, what each record says the work was on,
and that every CAD worker watches its kernel work.)

1. Real failures through the CAD worker are logged with their operation, where they happened, the project, revision and part, and a copy
   of their input: a fillet too large for its box (its component and operand kept), a boolean given a broken solid (a hole in a sketch
   that crosses itself), an invalid solid (that sketch alone), a revolve that makes no valid solid; in an agent's script, with its line,
   a boolean on a null shape and a loft that fails; a supplier STEP that does not read (kept as it came); a CAD worker stopped by a crash.
2. A repeat gives the same signature (numbers and paths in the message do not count); another engine gives another one.
3. An agent script's own Python errors (a NameError, a TypeError) are not logged, nor is a placement the builder refuses.
4. The log failing inside never breaks a CAD run: the same error comes out of a failing run and the same result out of a good one, in this
   process and in a CAD worker that cannot write its log; where a watch records the failure, and where the code that catches it records
   it itself (the timeline preview's error, the stress mesher's)."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest import mock

if not os.environ.get('BOARD_WORK_DATA'):          # (run by hand: a scratch data folder of its own, never the builder's)
    os.environ['BOARD_WORK_DATA'] = tempfile.mkdtemp(prefix='kernel-log-check-')
WORK = Path(__file__).resolve().parents[1] / 'work'
sys.path.insert(0, str(WORK))
import kernel_log          # noqa: E402

BLOCK = dict(id='block', type='block', plane=dict(origin=[0, 0, 0], normal='+Z'), args=dict(width=10, depth=10, height=10))
ROUND = dict(id='round', type='fillet', edges=[dict(face='+Z')], args=dict(size=20))          # (20 mm on a 10 mm box: the kernel cannot)
SMALL = dict(ROUND, args=dict(size=1))
CROSSED = dict(id='sketch', type='profile', args=dict(rings=[[[0, 0], [20, 20], [20, 0], [0, 20]]], height=5))          # (it crosses itself)
HOLE = dict(id='hole', type='hole', args=dict(x=5, y=10, diameter=3))
OFF = dict(id='hole', type='hole', args=dict(x=500, y=500, diameter=3))          # (a hole placed off the part)
TURNED = dict(id='turned', type='revolve', plane=dict(origin=[0, 0, 0], normal='+Z'), args=dict(rings=[[[0, 0], [10, 10], [10, 0], [0, 10]]]))
CUT_NOTHING = 'result = cq.Workplane().box(10, 10, 10).cut(cq.Workplane())'          # (a boolean with a null tool)
FLAT_LOFT = 'result = cq.Workplane().rect(10, 10).workplane(offset=0).rect(10, 10).loft()'          # (two sections in one plane)
CRASHER = '''import faulthandler, os, kernel_log
with kernel_log.watch('rebuild', project='crashed', revision=3, part='box'):
    kernel_log.note(job=dict(box=dict(features=['the job the worker had'])))
    note = kernel_log._NOTE[0]
    note.write('Fatal Python error: Segmentation fault\\n\\n')          # (what faulthandler writes first on that signal)
    note.flush()
    faulthandler.dump_traceback(file=note, all_threads=False)
    os._exit(70)          # (no cleanup runs, as after a crash)
'''


def ids():
    return {r['id'] for r in kernel_log.read()}


def one(before, what):
    found = [r for r in kernel_log.read() if r['id'] not in before]
    assert len(found) == 1, (what, found)
    return found[0]


def kept(name):
    path = Path(kernel_log.folder()) / str(name)
    assert name and path.is_file(), ('the input copy is kept', name)
    return json.loads(path.read_text()) if path.suffix == '.json' else path.read_bytes()


def fails(action, words):
    try:
        action()
    except ValueError as exc:
        assert words in str(exc), (words, str(exc))
        return str(exc)
    raise AssertionError('expected a failure: ' + words)


def run():
    import cadquery as cq
    import cad_engine
    import cad_history as cad
    import product_step
    import projects

    projects.initialize()
    with projects.database() as db:
        pid = projects.create(db, 'Kernel log check')
        base = cad.commit(db, pid, dict(base=0, component='box', message='Box', definition=dict(name='Box', tip=1, features=[BLOCK])), 'Check')
        db.commit()

    def commit(features, key='box'):
        with projects.database() as db:
            return cad.commit(db, pid, dict(base=base, component=key, message='Edit', definition=dict(name=key, tip=len(features), features=features)), 'Check')

    def logged(features, words, key='box'):
        before = ids()
        shown = fails(lambda: commit(features, key), words)
        return one(before, words), shown

    # 1. Real failures.
    fillet, shown = logged([BLOCK, ROUND], 'The fillet of 20 mm')
    assert (fillet['operation'], fillet['error']['type'], fillet['error']['message']) == ('fillet', 'Standard_Failure', 'BRep_API: command not done')
    assert (fillet['during'], fillet['project'], fillet['revision'], fillet['part']) == ('rebuild', pid, base, 'box'), fillet
    assert (fillet['feature']['index'], fillet['feature']['type']) == (2, 'fillet') and 'The fillet of 20 mm' in fillet['error']['shown'], fillet
    assert (fillet['where']['module'], fillet['where']['function']) == ('feature_cad', 'feature3d'), fillet['where']
    assert fillet['where']['kernel'].startswith('cadquery.') and fillet['where']['kernel'].endswith(':fillet'), fillet['where']
    assert (fillet['engine'], fillet['engineStamp']) == (cad_engine.local(), cad_engine.local_stamp()), fillet['engine']
    assert kept(fillet['input'])['component']['features'][1]['args'] == ROUND['args'], 'the failing component is kept as it was'
    assert cq.Shape.importBrep(str(Path(kernel_log.folder()) / fillet['shapes']['solid'])).isValid(), 'its operand is kept'
    assert str(Path.home()) not in json.dumps(fillet), 'no folder of this computer in a record'
    print('a fillet too large: logged by the CAD worker as fillet, Standard_Failure, feature_cad.feature3d, its component and operand kept')

    broken = logged([CROSSED, HOLE], 'The cut misses the solid or removes no material.')[0]
    assert (broken['operation'], broken['error']['type'], set(broken['shapes'])) == ('boolean cut', 'BrokenInput', {'solid', 'tool'}), broken
    invalid = logged([CROSSED], 'The features must produce one valid solid.')[0]
    assert (invalid['operation'], invalid['error']['type'], invalid['where']['function']) == ('validity check', 'InvalidResult', 'placed_solid')
    turned = logged([TURNED], 'The revolve profile makes no valid solid.', 'turned')[0]
    assert (turned['operation'], turned['error']['type'], turned['part']) == ('revolve', 'EmptyResult', 'turned'), turned          # (valid, no volume)
    print('wrong results our checks find: a boolean given a broken solid, an invalid solid, an invalid revolve, each with its operation')

    null = logged([dict(id='made', type='script', args=dict(), source=CUT_NOTHING)], 'Null TopoDS_Shape', 'scripted')[0]
    assert (null['operation'], null['error']['type'], null['error']['message']) == ('boolean cut', 'ValueError', 'Null TopoDS_Shape object')
    assert null['where']['scriptLine'] == 1 and kept(null['input'])['script'] == CUT_NOTHING, null
    loft = logged([dict(id='made', type='script', args=dict(), source=FLAT_LOFT)], 'command not done', 'scripted')[0]
    assert (loft['operation'], loft['error']['type'], loft['where']['scriptLine']) == ('loft', 'Standard_Failure', 1), loft
    print('an agent\'s script: a boolean on a null shape and a failing loft, logged with the script\'s line, the script kept')

    scratch = Path(tempfile.mkdtemp(prefix='kernel-log-step-'))
    (scratch / 'supplier.step').write_text('ISO-10303-21;\nHEADER;\nnot a STEP body\n')
    before = ids()
    fails(lambda: product_step.inspect(scratch / 'supplier.step', scratch / 'preview.jpg'), 'could not be loaded')
    step = one(before, 'a supplier STEP that does not read')
    assert (step['operation'], step['during']) == ('import', 'import') and kept(step['shapes']['step']).startswith(b'ISO-10303-21;'), step
    print('a supplier STEP that does not read: logged as import, the file kept as it came')

    before = ids()
    crashed = subprocess.run([sys.executable, '-c', CRASHER], cwd=str(WORK), capture_output=True, timeout=120)
    assert crashed.returncode == 70, crashed.stderr[-400:]
    crash = one(before, 'a crash')
    assert (crash['error']['type'], crash['error']['message']) == ('Crash', 'The CAD worker stopped on SIGSEGV.'), crash['error']
    assert (crash['during'], crash['project'], crash['revision'], crash['part']) == ('rebuild', 'crashed', 3, 'box'), crash
    assert kept(crash['input']) == dict(job=dict(box=dict(features=['the job the worker had']))), crash['input']
    assert not list((Path(kernel_log.folder()) / 'crashes').iterdir()), 'the note goes once recorded'
    print('a CAD worker stopped by a crash: its note (what it worked on, its job) becomes a record')

    # 2. Signatures.
    again = logged([BLOCK, ROUND], 'The fillet of 20 mm')[0]
    assert (again['signature'], again['input']) == (fillet['signature'], fillet['input']), (again['signature'], fillet['signature'])
    assert kernel_log.pattern('Edge 12 of /Users/you/a/part.step at 0x7ffe3 (3.5e-07 mm)') == kernel_log.pattern('Edge 3 of /tmp/b/c.step at 0x1 (2 mm)')
    with mock.patch('cad_engine.versions', return_value={'cadquery': '99.0.0', 'OCP': '99.0.0.0'}):
        other = kernel_log.record(kernel_log.geometry_failure('The features must produce one valid solid.', 'validity check'))
    assert other['signature'] != invalid['signature'] and other['engineStamp'] == 'cadquery 99.0.0 · OCP 99.0.0.0', other
    print('signatures: a repeat gives the same one, numbers and paths do not count, another engine gives another')

    # 3. Not kernel failures.
    before = ids()
    fails(lambda: commit([dict(id='made', type='script', args=dict(), source='result = undefined_thing')], 'scripted'), 'NameError')
    fails(lambda: commit([dict(id='made', type='script', args=dict(), source='result = cq.Workplane().box("a", 1, 1)')], 'scripted'), 'TypeError')
    fails(lambda: commit([BLOCK, OFF]), 'misses the solid')
    assert ids() == before, 'only kernel failures are logged'
    assert kernel_log.record(NameError('name x is not defined')) is None and kernel_log.record(TypeError('bad operand')) is None
    print('not logged: a NameError and a TypeError in an agent\'s script, a hole placed off the part')

    # 4. A broken log never breaks a CAD run.
    import feature_timeline
    import stress_mesh
    good = scratch / 'good.step'
    cq.Workplane().box(4, 5, 6).val().exportStep(str(good))
    pair = [('base', cq.Solid.makeBox(20, 20, 5)), ('post', cq.Solid.makeBox(5, 5, 10, cq.Vector(5, 5, 5)))]

    def runs():
        out = []
        try:          # (a failure a watch records)
            product_step.inspect(scratch / 'supplier.step', scratch / 'preview.jpg')
        except ValueError as exc:
            out += [type(exc), str(exc), product_step.inspect(good, scratch / 'good.jpg')['volumeMm3']]
        stages = Path(tempfile.mkdtemp(dir=scratch))          # (failures the code that catches them records itself, with record())
        feature_timeline.render(stages, dict(features=[BLOCK, ROUND], frame=cad.IDENTITY, savedTip=2))
        out += [json.loads((stages / 'error.json').read_text()), sorted(p.name for p in stages.iterdir())]
        with mock.patch('gmsh.model.mesh.generate', side_effect=Exception('Invalid boundary mesh (overlapping facets) on surface 3')):
            try:
                stress_mesh.mesh_parts(pair, {'base': 4, 'post': 4})
            except ValueError as exc:
                out += [type(exc), str(exc)]
        return out
    normal = runs()
    assert len(normal) == 7 and normal[3]['message'].startswith('Feature 2 could not rebuild. The fillet of 20 mm'), normal
    for name in ('_append', 'engine', '_where', '_plain', '_attached', '_context', '_arm', '_collect'):
        with mock.patch.object(kernel_log, name, side_effect=RuntimeError('the log broke')):
            assert runs() == normal, ('a broken ' + name + ' changes nothing in the run', normal)
    log = Path(kernel_log.folder())
    log.rename(log.with_name('kernel-failures-kept'))
    log.write_text('a file where the log\'s folder should be')          # (the CAD worker cannot write its log at all)
    try:
        assert fails(lambda: commit([BLOCK, ROUND]), 'The fillet of 20 mm') == shown, 'the same error with a log it cannot write'
        assert commit([BLOCK, SMALL]) > base, 'a good edit saves with a log it cannot write'
    finally:
        log.unlink()
        log.with_name('kernel-failures-kept').rename(log)
    print('a broken log changes nothing: the same errors and results, here and in a CAD worker that cannot write it, where a watch records'
          ' and where the code that catches a failure records it')


if __name__ == '__main__':
    run()
    print('PASS check_kernel_log')
