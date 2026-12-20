"""The CAD workers record their kernel failures (kernel_log.py): each watches its kernel work, and the export, the stress mesher and the
shop-rule measuring log a real failure with its operation and its input.

1. Every CAD worker's kernel work is watched, read from its code: the CAD worker, the timeline preview, the export, the drawing, the
   installed fit, the motion clash checks, the stress studies, the load previews, the field of view, the stability check, the assembly
   guide, the render, the drawing check, the supplier STEP import, the shop-rule measuring; the mesher records where it catches gmsh.
2. A STEP export whose writer fails (the writer's own failure planted: it answers that it did not write) is logged as export STEP by the
   export, with the solid it was given.
3. A mesher that fails (its failure planted where gmsh raises it) is logged as meshing by the stress mesh, the placed solids and their
   element sizes kept.
4. A failure the shop-rule measuring catches and reports is logged with its job, and the part is still reported with its error, in the
   same words as before (a wrong result our check finds is still a ValueError to the person and the agent).
5. A part made of a closed mesh (an imported or bought part) sewn for a STEP export: one body, two bodies or a hollow part log nothing
   (each piece sews into its own shell), nor does a mesh with a triangle of no area (the mesh's fault); the kernel's sewing failing, or
   one piece that sews into no valid solid, is logged once.
6. The motion and insertion clash proofs: a kernel answer that leaves a proof unverified (no distance, a distance or a common volume that
   is not a number, a face split that raises or breaks, a broken prism) is logged once, with its operation and the shapes it was given; a
   proof the kernel answers logs nothing, nor does a Python error.
7. A record names what the work was on: the part whose rebuild failed in the installed fit, the motion clash check and the stability
   check, and the project, revision and part of a shop-rule measuring job; the worker that measures historical cuts is given the project."""
import ast
import contextlib
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest import mock

import numpy as np

if not os.environ.get('BOARD_WORK_DATA'):          # (run by hand: a scratch data folder of its own, never the builder's)
    os.environ['BOARD_WORK_DATA'] = tempfile.mkdtemp(prefix='kernel-log-hooks-')
WORK = Path(__file__).resolve().parents[1] / 'work'
sys.path.insert(0, str(WORK))
sys.path.insert(1, str(WORK.parent / 'page'))
import kernel_log          # noqa: E402

# Each CAD worker and where it watches or records its kernel work: a function under @kernel_log.watched, or one holding a
# kernel_log.watch block or a kernel_log.record call ('' for the worker's own main block).
WATCHED = {'feature_cad.py': ['', 'script_solid'], 'feature_timeline.py': ['render'], 'project_export.py': ['export', 'faceted'],
           'project_drawing.py': ['drawing'], 'installed_fit.py': ['measure'], 'project_motion.py': ['sweep', 'adjustment_travel'],
           'stress_study.py': ['face_listing', 'project_study'], 'native_stress.py': ['study'], 'stress_mesh.py': ['mesh_parts'],
           'project_analysis.py': ['modeled_loads', 'case_result', 'scene', '', 'planar_contact'], 'project_field.py': ['evaluate'],
           'project_stability.py': ['run_checks'], 'project_assembly.py': ['generate', 'contact'], 'project_render.py': ['scene'],
           'project_inspection.py': ['inspect'], 'product_step.py': ['inspect'], 'process_check.py': ['_one']}
# The CAD workers that rebuild parts one by one: each rebuild names its part (feature_cad.make's part), for the record of its failure.
PARTS = ['installed_fit.py', 'project_motion.py', 'project_stability.py', 'stress_study.py', 'project_assembly.py', 'project_analysis.py',
         'project_field.py', 'project_render.py', 'project_export.py', 'native_stress.py']
BLOCK = dict(id='block', type='block', plane=dict(origin=[0, 0, 0], normal='+Z'), args=dict(width=10, depth=10, height=10))
ROUND = dict(id='round', type='fillet', edges=[dict(face='+Z')], args=dict(size=20))          # (20 mm on a 10 mm box: the kernel cannot)
CROSSED = dict(id='sketch', type='profile', args=dict(rings=[[[0, 0], [20, 20], [20, 0], [0, 20]]], height=5))          # (it crosses itself)
HOLE = dict(id='hole', type='hole', args=dict(x=5, y=10, diameter=3))
SAVED = dict(ROUND, args=dict(size=1))          # (saved at 1 mm; rebuilt at 50 mm while an entry point runs: the kernel cannot)
POST = dict(id='post', type='block', plane=dict(origin=[30, 0, 0], normal='+Z'), args=dict(width=10, depth=10, height=10))


def cube(corner, size):
    """A closed mesh of a cube, wound outwards."""
    x, y, z = corner
    points = np.array([[x, y, z], [x + size, y, z], [x + size, y + size, z], [x, y + size, z], [x, y, z + size], [x + size, y, z + size],
                       [x + size, y + size, z + size], [x, y + size, z + size]], float)
    triangles = np.array([[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5], [2, 3, 7], [2, 7, 6],
                          [3, 0, 4], [3, 4, 7]])
    return points, triangles


def hooks(path):
    """{function name ('' for the module's own code): how it hooks the log} from the code."""
    found = {}
    tree = ast.parse(path.read_text())

    def calls(node, name):
        for sub in ast.walk(node):
            if isinstance(sub, ast.Call) and isinstance(sub.func, ast.Attribute) and isinstance(sub.func.value, ast.Name) and \
                    sub.func.value.id == 'kernel_log' and sub.func.attr in ('watch', 'record'):
                found.setdefault(name, set()).add(sub.func.attr)
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            for decorator in node.decorator_list:
                if isinstance(decorator, ast.Call) and getattr(decorator.func, 'attr', '') == 'watched':
                    found.setdefault(node.name, set()).add('watched')
            calls(node, node.name)
    for node in tree.body:
        if isinstance(node, ast.If) and 'main' in ast.unparse(node.test):
            calls(node, '')
    return found


def ids():
    return {r['id'] for r in kernel_log.read()}


def one(before, what):
    found = [r for r in kernel_log.read() if r['id'] not in before]
    assert len(found) == 1, (what, found)
    return found[0]


def run():
    import cadquery as cq
    import cad_history as cad
    import process_check
    import project_export
    import projects
    import stress_mesh

    # 1. Every CAD worker watches its kernel work, and names the part it rebuilds.
    for name, functions in WATCHED.items():
        found = hooks(WORK / name)
        missing = [f or 'its main block' for f in functions if f not in found]
        assert not missing, (name, 'watches or records nothing in', missing)
    unnamed = [(name, call.lineno) for name in PARTS for call in ast.walk(ast.parse((WORK / name).read_text()))
               if isinstance(call, ast.Call) and getattr(call.func, 'id', getattr(call.func, 'attr', '')) == 'make'
               and 'part' not in {k.arg for k in call.keywords}]
    assert not unnamed, ('a part rebuilt without its key for its kernel failure record', unnamed)
    print('every CAD worker watches its kernel work: %d workers, %d places; %d workers name each part they rebuild'
          % (len(WATCHED), sum(map(len, WATCHED.values())), len(PARTS)))

    # 2. A STEP export whose writer fails.
    projects.initialize()
    with projects.database() as db:
        pid = projects.create(db, 'Kernel log hooks')
        rev = cad.commit(db, pid, dict(base=0, component='box', message='Box', definition=dict(name='Box', tip=1, features=[BLOCK])), 'Check')
        db.commit()
    from OCP.IFSelect import IFSelect_ReturnStatus
    from OCP.STEPCAFControl import STEPCAFControl_Writer

    class Refusing(STEPCAFControl_Writer):
        def Write(self, path):
            return IFSelect_ReturnStatus.IFSelect_RetFail
    before = ids()
    with mock.patch('OCP.STEPCAFControl.STEPCAFControl_Writer', Refusing), projects.database() as db:
        try:
            project_export.export(db, pid, rev, 'step')
            raise AssertionError('the export must fail')
        except ValueError as exc:
            assert str(exc) == 'The STEP file could not be written.', str(exc)
    export = one(before, 'a STEP export whose writer fails')
    assert (export['operation'], export['error']['type'], export['during'], export['project'], export['revision']) == (
        'export STEP', 'NotDone', 'export', pid, rev), export
    assert export['where']['function'] == 'write_step' and set(export['shapes']) == {'box'}, export
    print('a STEP export whose writer fails: logged as export STEP by the export, the solid it was given kept')

    # 3. A mesher that fails.
    base, post = cq.Solid.makeBox(20, 20, 5), cq.Solid.makeBox(5, 5, 10, cq.Vector(5, 5, 5))
    before = ids()
    with mock.patch('gmsh.model.mesh.generate', side_effect=Exception('Invalid boundary mesh (overlapping facets) on surface 3')):
        try:
            stress_mesh.mesh_parts([('base', base), ('post', post)], {'base': 4, 'post': 4})
            raise AssertionError('the mesh must fail')
        except ValueError as exc:
            assert str(exc).startswith('The mesher could not fill the parts with elements: Invalid boundary mesh'), str(exc)
    mesher = one(before, 'a mesher that fails')
    assert (mesher['operation'], mesher['during'], mesher['error']['type'], set(mesher['shapes'])) == (
        'meshing', 'stress mesh', 'Exception', {'base', 'post'}), mesher
    assert json.loads((Path(kernel_log.folder()) / mesher['input']).read_text())['sizes'] == {'base': 4, 'post': 4}, mesher['input']
    print('a mesher that fails: logged as meshing by the stress mesh, the placed solids and their element sizes kept')

    # 4. A failure the shop-rule measuring handles.
    before = ids()
    measured = process_check._one(dict(kind='brep', features=[BLOCK, ROUND]))
    assert measured['error'].startswith('ValueError: The fillet of 20 mm'), measured
    measuring = one(before, 'a measuring failure')
    assert (measuring['operation'], measuring['during'], measuring['error']['type']) == ('fillet', 'shop-rule measuring', 'Standard_Failure')
    assert json.loads((Path(kernel_log.folder()) / measuring['input']).read_text())['job']['features'][1]['args']['size'] == 20
    assert process_check._one(dict(kind='brep', features=[BLOCK])).get('error') is None and len(ids() - before) == 1, 'a good part logs nothing'
    before = ids()
    crossed = process_check._one(dict(kind='brep', features=[CROSSED, HOLE]))          # (a wrong result our check finds: its error reads as before)
    assert crossed['error'] == 'ValueError: The cut misses the solid or removes no material.', crossed
    assert one(before, 'a boolean given a broken solid while measuring')['error']['type'] == 'BrokenInput'
    print('a failure the shop-rule measuring handles: logged with its job, the part still reported with its error, in the same words')

    # 5. A part made of a closed mesh, sewn for a STEP export.
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Sewing
    outer, other, inner = cube((0, 0, 0), 10), cube((20, 0, 0), 10), cube((3, 3, 3), 4)
    meshes = dict(one=outer, two=(np.vstack([outer[0], other[0]]), np.vstack([outer[1], other[1] + 8])),
                  hollow=(np.vstack([outer[0], inner[0]]), np.vstack([outer[1], inner[1][:, ::-1] + 8])))          # (its inside wound inwards)
    before = ids()
    with kernel_log.watch('export', project=pid, revision=rev):
        made = {name: project_export.faceted(*mesh) for name, mesh in meshes.items()}
    assert isinstance(made['one'], cq.Solid) and made['two'] is None and made['hollow'] is None, made          # (as before: the export leaves them out)
    assert ids() == before, ('two bodies or a hollow part sew into one shell each: nothing to log', [r['error'] for r in kernel_log.read()[-2:]])

    class Unsewn(BRepBuilderAPI_Sewing):
        def Perform(self, *args):          # (the kernel's sewing failing: the faces stay apart)
            pass
    with kernel_log.watch('export', project=pid, revision=rev), mock.patch('OCP.BRepBuilderAPI.BRepBuilderAPI_Sewing', Unsewn):
        assert project_export.faceted(*meshes['one']) is None
    sewn = one(before, 'a closed mesh the kernel does not sew')
    assert (sewn['operation'], sewn['error']['type'], sewn['where']['function'], sewn['project']) == ('export STEP', 'NullResult', 'faceted', pid), sewn
    assert len(json.loads((Path(kernel_log.folder()) / sewn['input']).read_text())['triangles']) == 12, 'the mesh is kept'
    before = ids()
    with mock.patch.object(cq.Shape, 'isValid', return_value=False):          # (the kernel's solid of a sewn shell found broken)
        assert project_export.faceted(*meshes['one']) is None and project_export.faceted(*meshes['two']) is None
    assert one(before, 'one piece sewn into no valid solid')['error'] == dict(type='InvalidResult', message='A closed mesh sewed into no valid solid.',
                                                                              shown='A closed mesh sewed into no valid solid.', silent=True)
    before = ids()
    sliver = (np.vstack([outer[0], [[5., 0, 0]]]), np.vstack([outer[1][[0, 1, 2, 3, 6, 7, 8, 9, 10, 11]], [[0, 8, 5], [8, 1, 5], [0, 5, 4], [0, 1, 8]]]))
    assert project_export.faceted(*sliver) is None and ids() == before, 'a closed mesh with a triangle of no area: the mesh\'s fault, not logged'
    print('a closed mesh sewn for STEP: one body, two bodies and a hollow part log nothing, nor a mesh with a triangle of no area; a sewing'
          ' that fails or a broken solid of one piece is logged once')

    # 6. The motion and insertion clash proofs.
    import assembly_sweep
    import project_motion
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    from OCP.Standard import Standard_Failure

    class NoDistance(BRepExtrema_DistShapeShape):
        def IsDone(self):
            return False

    class NoNumber(BRepExtrema_DistShapeShape):
        def Value(self):
            return float('nan')

    class NoVolume:          # (a common of two solids whose volume the kernel gives as not a number)
        def Solids(self):
            return [self]

        def Volume(self):
            return float('nan')
    peg, ball = cq.Solid.makeSphere(4, cq.Vector(0, 0, 0)), cq.Solid.makeSphere(4, cq.Vector(6, 6, 10))          # (they pass 0.49 mm apart)
    touching = cq.Solid.makeSphere(4, cq.Vector(7.9, 0, 0))
    lower, upper = cq.Solid.makeBox(10, 10, 10), cq.Solid.makeBox(10, 10, 10, cq.Vector(0, 0, 15))
    rod = cq.Solid.makeCylinder(3, 20, cq.Vector(0, 0, 0), cq.Vector(0, 0, 1))
    stroke = np.array([0., 0., 20.])
    unverified = {'reason': 'Continuous clearance unverified'}
    cases = (          # (what, the kernel's wrong answer planted, the proof, its answer; then the record: operation, type, function, shapes)
        ('no wrong answer', None, lambda: project_motion.leg_obstruction(peg, ball, stroke, {}, 'peg', 'ball'), None, None),
        ('no wrong answer', None, lambda: assembly_sweep.path_proof(lower, upper, [0, 0, 20], {}, 'lower', 'upper'), {'status': 'interference'}, None),
        ('no wrong answer', None, lambda: len(assembly_sweep.boundary_sweep(rod, [10, 0, 0])), 3, None),
        ('no distance', mock.patch('OCP.BRepExtrema.BRepExtrema_DistShapeShape', NoDistance),
         lambda: project_motion.leg_obstruction(peg, ball, stroke, {}, 'peg', 'ball'), unverified, ('other', 'NotDone', 'distance_proof', {'moving', 'obstacle'})),
        ('a distance that is not a number', mock.patch('OCP.BRepExtrema.BRepExtrema_DistShapeShape', NoNumber),
         lambda: project_motion.leg_obstruction(peg, ball, stroke, {}, 'peg', 'ball'), unverified,
         ('other', 'NotFiniteResult', 'distance_proof', {'moving', 'obstacle'})),
        ('a common at no gap with no volume', mock.patch.object(cq.Shape, 'intersect', lambda self, *others: NoVolume()),
         lambda: assembly_sweep.distance_proof(peg, touching, [0, 0, 20]), {'status': 'unverified'},
         ('boolean common', 'NotFiniteResult', 'distance_proof', {'moving', 'obstacle'})),
        ('a swept common with no volume', mock.patch.object(cq.Shape, 'intersect', lambda self, *others: NoVolume()),
         lambda: assembly_sweep.path_proof(lower, upper, [0, 0, 20], {}, 'lower', 'upper'), {'status': 'unverified'},
         ('boolean common', 'NotFiniteResult', 'path_proof', {'prism', 'obstacle'})),
        ('a face split that raises', mock.patch.object(cq.Shape, 'split', side_effect=Standard_Failure('the split failed')),
         lambda: assembly_sweep.boundary_sweep(rod, [10, 0, 0]), None, ('other', 'Standard_Failure', 'cylinder_patches', {'face', 'cutter'})),
        ('a face split into a broken piece',
         mock.patch.object(cq.Shape, 'isValid', lambda self: not (isinstance(self, cq.Face) and self.geomType() == 'CYLINDER')),
         lambda: assembly_sweep.boundary_sweep(rod, [10, 0, 0]), None, ('other', 'InvalidResult', 'cylinder_patches', {'face', 'cutter'})),
        ('a broken prism', mock.patch.object(cq.Shape, 'isValid', lambda self: not isinstance(self, cq.Solid)),
         lambda: assembly_sweep.boundary_sweep(lower, [0, 0, 20]), None, ('extrude', 'InvalidResult', 'boundary_sweep', {'face'})),
        ('a Python error in a face split', mock.patch.object(cq.Shape, 'split', side_effect=NameError("name 'x' is not defined")),
         lambda: assembly_sweep.boundary_sweep(rod, [10, 0, 0]), None, None))
    for what, planted, proof, answer, logged in cases:
        before = ids()
        with kernel_log.watch('motion clash check', project=pid, revision=rev), planted or contextlib.nullcontext():
            got = proof()
        assert got == answer, (what, got, answer)
        if logged is None:
            assert ids() == before, (what, 'logs nothing', kernel_log.read()[-1])
            continue
        found = one(before, what)
        assert (found['operation'], found['error']['type'], found['where']['module'], found['where']['function'], set(found['shapes'])) == (
            logged[0], logged[1], 'assembly_sweep', logged[2], logged[3]), (what, found)
        assert (found['during'], found['project'], found['revision']) == ('motion clash check', pid, rev), (what, found)
    print('the clash proofs: a kernel answer that leaves a proof unverified is logged once, with its operation and shapes (%d kinds); an'
          ' answered proof and a Python error log nothing' % sum(1 for case in cases if case[4]))

    # 7. What the work was on.
    import feature_cad
    import installed_fit
    import manufacturers
    import project_stability
    with projects.database() as db:
        made = cad.commit(db, pid, dict(base=rev, component='box', message='Round', definition=dict(name='Box', tip=2, features=[BLOCK, SAVED])), 'Check')
        made = cad.commit(db, pid, dict(base=made, component='post', message='Post', definition=dict(name='Post', tip=1, features=[POST])), 'Check')
        made = cad.commit(db, pid, dict(base=made, component='plate', message='Plate', definition=dict(
            name='Plate', tip=2, features=[dict(id='sheet', type='block', args=dict(width=40, depth=30, height=3)),
                                           dict(id='bore', type='hole', args=dict(x=8, y=10, diameter=3))],
            manufacturing=dict(material='5052-H32', process='Laser cutting'))), 'Check')
        db.commit()
    real = feature_cad.positive

    def larger(args, name):
        return 50 if name == 'size' else real(args, name)
    entries = (('installed fit', lambda db: installed_fit.measure(db, pid, made)),
               ('motion clash check', lambda db: project_motion.sweep(db, pid, dict(revision=made, moving=['box'], purpose='translate',
                                                                                    offsetMm=[0, 0, 40], name='lift'))),
               ('stability check', lambda db: project_stability.run_checks(db, pid, dict(revision=made))))
    for during, entry in entries:
        before = ids()
        with mock.patch.object(feature_cad, 'positive', larger), projects.database() as db:
            try:
                entry(db)
                raise AssertionError(during + ': the rebuild must fail')
            except ValueError as exc:
                assert 'The fillet of 50 mm' in str(exc), (during, str(exc))
        found = one(before, during)
        assert (found['during'], found['project'], found['revision'], found['part'], found['operation']) == (during, pid, made, 'box', 'fillet'), found
    jobs = {}

    def measuring(given, deadline=None):
        jobs.update(given)
        raise LookupError('the measuring jobs were seen')
    with mock.patch.object(process_check, '_measure', measuring), projects.database() as db:
        try:
            process_check.cnc(db, pid, made, [dict(id='box', process='cnc', material='6061-T6')], measure='wait')
        except LookupError:
            pass
    (job,) = jobs.values()
    assert job['about'] == dict(project=pid, revision=made, part='box'), job
    before = ids()
    process_check._one(dict(job, features=[BLOCK, ROUND]))          # (its features made to fail, in the CAD Python as the measuring worker runs it)
    found = one(before, 'a measuring job that says what it is about')
    assert (found['during'], found['project'], found['revision'], found['part']) == ('shop-rule measuring', pid, made, 'box'), found
    assert 'about' not in json.loads((Path(kernel_log.folder()) / found['input']).read_text())['job'], 'the job kept is the job alone'
    asked = []

    def topologies(jobs, **given):
        asked.append(given)
        raise LookupError('the cut measuring was asked')
    with mock.patch.object(cad, 'CUT_TOPOLOGY_VERSION', -1), mock.patch.object(manufacturers, 'historical_cut_topologies', topologies), \
            projects.database() as db:          # (a revision saved before cuts were measured on saving: they are measured now)
        try:
            manufacturers.parts(db, pid, made, 'mine', 'frame')
        except LookupError:
            pass
    assert asked == [dict(project=pid, revision=made)], asked
    calls = []
    with mock.patch.object(cad, 'kernel', lambda job, **given: calls.append(given) or {key: {'measured': True} for key in job}):
        manufacturers.historical_cut_topologies({'cut-check': [BLOCK]}, project=pid, revision=made)
    assert calls == [dict(cut_topology=True, project=pid, revision=made)], calls
    print('a record names what the work was on: the part whose rebuild failed in the installed fit, the motion clash check and the'
          ' stability check; a measuring job\'s project, revision and part; the project and revision of a historical cut measuring')


if __name__ == '__main__':
    run()
    print('PASS check_kernel_log_hooks')
