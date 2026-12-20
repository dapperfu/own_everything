"""The CAD engine's versions are part of every cache of what the kernel makes, so a switch of engine (a new CadQuery
or OCP, or another CAD Python) never serves a shape, mesh, drawing or measurement made by the previous one.

1. The versions are the real ones: this CAD Python's CadQuery and OCP, read without importing the kernel, and the same
   when another interpreter (the dashboard's, which has no kernel) asks; an install in that interpreter is seen; it is
   asked as the CAD workers run it (no flags, the same environment).
2. Each cache key changes with the engine and stays the same while the engine stays: the feature previews, the load
   projections, the assembly guide, the installed fits, the cut measurements, the drawings, the stress studies and the
   script solids.
3. Nothing stale is served: a preview stage, a cut measurement and a script feature's solid (built by the kernel, kept
   under the engine's key only) replaced by a marker are served back while the engine stays (the cache is really used),
   and made again by the kernel once the engine changes.
4. An installed-fit result of another engine is not lost from view: the review asks for the check again."""
import gzip
import json
import os
from pathlib import Path
import subprocess
import sys
from unittest import mock

WORK = Path(__file__).resolve().parents[1] / 'work'
sys.path.insert(0, str(WORK))

OTHER = {'cadquery': '99.0.0', 'OCP': '99.0.0.0'}          # (an engine that is not installed: what a switch looks like to the keys)
SYSTEM_PYTHON = '/usr/bin/python3'          # (an interpreter without the kernel, as the dashboard's may be)


def other_engine():
    return mock.patch('cad_engine.versions', return_value=dict(OTHER))


def run():
    import cadquery
    import OCP
    import cad_engine
    import cad_history as cad
    import feature_cad
    import feature_timeline as timeline
    import installed_fit
    import manufacturers
    import native_stress
    import project_analysis_cache
    import project_drawing
    import projects

    # 1. The versions of this interpreter, and as another interpreter is told them.
    here = cad_engine.local()
    assert here['cadquery'] == cadquery.__version__, (here, cadquery.__version__)
    assert here['OCP'] and here['OCP'].startswith(OCP.__version__), (here, OCP.__version__)
    stamp = cad_engine.local_stamp()
    assert stamp == f"cadquery {here['cadquery']} · OCP {here['OCP']}", stamp
    assert cad_engine.stamp() == stamp, 'the CAD Python of the settings is this one in the fixture'
    if os.path.isfile(SYSTEM_PYTHON) and os.path.realpath(SYSTEM_PYTHON) != os.path.realpath(sys.executable):
        told = subprocess.run([SYSTEM_PYTHON, str(WORK / 'cad_engine.py')], capture_output=True, text=True, timeout=120,
                              env=dict(os.environ, BOARD_CAD_PYTHON=sys.executable))
        assert told.returncode == 0 and told.stdout.strip() == stamp, (told.stdout, told.stderr[-400:])
        found = cad_engine.versions(SYSTEM_PYTHON)
        # An interpreter's answer is kept, and asked again once its packages folder changed (an install or an upgrade).
        target = os.path.abspath(SYSTEM_PYTHON)
        folder, seen, _ = cad_engine._ASKED[target]
        cad_engine._ASKED[target] = (folder, seen, {'cadquery': 'kept', 'OCP': 'kept'})
        assert cad_engine.versions(SYSTEM_PYTHON)['cadquery'] == 'kept', 'a known answer is reused'
        cad_engine._ASKED[target] = (folder, (seen or 0) - 1, {'cadquery': 'kept', 'OCP': 'kept'})
        assert cad_engine.versions(SYSTEM_PYTHON) == found, 'a changed packages folder is asked again'
        print('versions: this CAD Python', stamp, '· the same when', SYSTEM_PYTHON, 'asks')
    else:
        print('versions: this CAD Python', stamp, '(no second interpreter here to ask from)')
    missing = cad_engine.stamp('/nonexistent/python')
    assert missing == 'cadquery missing · OCP missing', missing
    # Another interpreter is asked as the CAD workers run it (the interpreter, then the script, no flags, this environment),
    # so packages it reaches through the user's site folder or PYTHONPATH count for the keys of both.
    asked = []
    with mock.patch('subprocess.run', side_effect=lambda command, **options: asked.append((command, options)) or subprocess.CompletedProcess(command, 1, b'', b'')):
        cad_engine.versions('/elsewhere/python')
    assert asked and asked[0][0][:2] == ['/elsewhere/python', str(WORK / 'cad_engine.py')] and 'env' not in asked[0][1], asked

    # 2. Every cache key: changed by another engine, the same while the engine stays.
    projects.initialize()
    with projects.database() as db:
        pid = projects.create(db, 'Engine cache keys')
        rev = cad.commit(db, pid, dict(base=0, component='plate', message='Plate', definition=dict(name='Base plate', tip=3, features=[
            dict(id='blank', type='block', args=dict(width=80, depth=50, height=6)),
            dict(id='bore', type='hole', args=dict(x=20, y=25, diameter=8)),
            dict(id='edge', type='fillet', args=dict(face='top', size=1))])), 'Check')
    keys = {
        'feature previews': lambda: timeline.version(),
        'load projections': lambda: project_analysis_cache.preview_path(pid, rev, b'', 'riding'),
        'assembly guide': lambda: cad.assembly_cache(pid, rev)[0],
        'installed fits': lambda: installed_fit.output_file(pid, rev),
        'stress studies': lambda: native_stress.code_version(),
        'script solids': lambda: feature_cad.script_key('result = cq.Workplane().box(5, 5, 5)', {}),
    }
    for name, key in keys.items():
        first, again = key(), key()
        with other_engine():
            switched = key()
        assert first == again, (name, 'not stable while the engine stays', first, again)
        assert switched != first, (name, 'the same key under another engine', first)
    print('keys:', ', '.join(keys), 'change with the engine and only with it')

    # The drawing package: drawn once per engine, the second engine's in its own place.
    with projects.database() as db:
        drawn = project_drawing.drawing(db, pid, rev, 'plate')
        assert project_drawing.drawing(db, pid, rev, 'plate') == drawn, 'the same engine reuses the drawing'
        with other_engine():
            redrawn = project_drawing.drawing(db, pid, rev, 'plate')
    assert redrawn != drawn and drawn.is_file() and redrawn.is_file(), (drawn, redrawn)
    print('drawings: another engine draws again:', drawn.parent.name, '->', redrawn.parent.name)

    # 3. A marker in the cache is served while the engine stays, and never once it changed.
    with projects.database() as db:
        stage = timeline.preview(db, pid, rev, 'plate', 2)          # (the hole made, the fillet not yet: the kernel replays it)
        real = json.loads(gzip.decompress(stage.read_bytes()))
        assert real['f'] and real['volume'] > 0, 'a real stage'
        stage.write_bytes(gzip.compress(json.dumps(dict(v=[], f=[], volume=-1, marker=True)).encode()))
        assert timeline.preview(db, pid, rev, 'plate', 2) == stage, 'the same engine serves its stage'
        with other_engine():
            fresh = timeline.preview(db, pid, rev, 'plate', 2)
    replayed = json.loads(gzip.decompress(fresh.read_bytes()))
    assert fresh != stage and not replayed.get('marker'), 'another engine replays the stage'
    assert abs(replayed['volume'] - real['volume']) < 1e-6, (replayed['volume'], real['volume'])
    features = [dict(id='plate', type='block', args=dict(width=100, depth=60, height=3)),
                dict(id='h1', type='hole', args=dict(x=20, y=20, diameter=6))]
    measured = manufacturers.historical_cut_topologies({'cut-key': features})['cut-key']
    assert measured['metrics']['holeDiameterMm'] == 6 and measured['version'] == cad.CUT_TOPOLOGY_VERSION, measured
    stored = list((projects.ROOT / 'guides' / 'cut-topology').glob('*/cut-key.json'))
    assert len(stored) == 1, stored
    stored[0].write_text(json.dumps(dict(marker=True)))
    assert manufacturers.historical_cut_topologies({'cut-key': features})['cut-key'] == {'marker': True}, 'the same engine reuses it'
    with other_engine():
        again = manufacturers.historical_cut_topologies({'cut-key': features})['cut-key']
    assert again == measured, ('another engine measures again', again)
    assert len(list((projects.ROOT / 'guides' / 'cut-topology').glob('*/cut-key.json'))) == 2
    # A script feature's solid, made in its sandbox and kept: a committed part rebuilt by the kernel, as its previews, drawings,
    # exports and stress meshes rebuild it. It is kept under the engine's key only, never under the script runner's own key,
    # which names no engine.
    import cad_script
    with projects.database() as db:
        scripted = projects.create(db, 'Engine script solid')
        srev = cad.commit(db, scripted, dict(base=0, component='cube', message='Cube', definition=dict(name='Cube', tip=1, features=[
            dict(id='body', type='script', source='result = cq.Workplane().box(side, side, side)', args=dict(side=5))])), 'Check')
        _, sdoc = cad.rev(db, scripted, srev)
    job = dict(cad.resolve(sdoc['parts'], ['cube'])['cube'], frame=cad.IDENTITY)
    source, params = job['features'][0]['source'], job['features'][0]['args']
    runner = {cad_script.cache_key(source, params), cad_script.cache_key(source, {k: int(v) for k, v in params.items()})}

    def kept():
        return sorted(p.stem for p in (projects.ROOT / 'cad-scripts').glob('*/*.brep'))
    assert abs(feature_cad.make(job).Volume() - 125) < 1e-6
    own = feature_cad.script_key(source, params)
    assert not runner & set(kept()), ('a script solid kept under the runner\'s key, which names no engine', kept())
    assert kept() == [own], ('the script solid is kept under the engine\'s key', kept(), own)
    cadquery.Workplane().box(7, 7, 7).val().exportBrep(str(projects.ROOT / 'cad-scripts' / own[:2] / (own + '.brep')))          # (a marker: another solid in its place)
    assert abs(feature_cad.make(job).Volume() - 343) < 1e-6, 'the same engine reads its kept solid'
    with other_engine():
        assert abs(feature_cad.make(job).Volume() - 125) < 1e-6, 'another engine runs the script again'
        theirs = feature_cad.script_key(source, params)
    assert theirs != own and kept() == sorted([own, theirs]), ('each engine keeps its own script solid', kept())
    print('stale results: a preview stage, a cut measurement and a script feature\'s solid are made again by another engine, reused by the same one')

    # 4. An installed-fit result kept under another key is not served, nor silently dropped: the review asks for the check again.
    import bom_tasks
    with projects.database() as db:
        fit = projects.create(db, 'Engine fit rows')
        r = 0
        for key, x in (('left', 0), ('right', 3)):          # (two 4 mm blocks 1 mm into each other)
            r = cad.commit(db, fit, dict(base=r, component=key, message=key, definition=dict(name=key, tip=1, features=[
                dict(id='blank', type='block', args=dict(width=4, depth=4, height=4))], placement=dict(origin=[x, 0, 0]))), 'Check')
        db.commit()
        assert installed_fit.run(db, fit, r)['status'] == 'interference'

        def rows():
            return sorted((x['task'], x['evidence']) for x in bom_tasks.get(db, fit, r, 'mine')['items'] if x['key'].startswith(('installed-overlap-', 'cad-installed-')))
        assert [task for task, _ in rows()] == ['Review solid interference'], rows()
        with other_engine():
            assert rows() == [('Verify installed solid fits', 'Check installed solid fits')], rows()
    print('installed fits: measured by another engine only, the review shows "Verify installed solid fits" instead of nothing')


if __name__ == '__main__':
    run()
    print('PASS check_cad_engine')
