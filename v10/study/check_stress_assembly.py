"""Stress studies of several touching parts: bonded where they touch, one material per part.

Each block answers one question and fails with what it measured."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))

import cadquery as cq
import numpy as np


def box(x, y, z, at=(0, 0, 0)):
    return cq.Solid.makeBox(x, y, z).moved(cq.Location(cq.Vector(*at)))


def end_traction(problem, x, force, y=(-1e9, 1e9)):
    """Nodal forces of a uniform traction on the boundary faces lying in the plane X = x, between two Y values."""
    from skfem import FacetBasis, LinearForm
    from skfem.helpers import dot
    import stress_fem as fem
    mesh = problem.mesh
    outside = mesh.boundary_facets()
    corners = mesh.p[:, mesh.facets[:, outside]]
    facets = outside[np.all(np.abs(corners[0] - x) < 1e-9, axis=0) & np.all((corners[1] >= y[0] - 1e-9) & (corners[1] <= y[1] + 1e-9), axis=0)]
    basis = FacetBasis(mesh, fem.ELEMENT, facets=facets, intorder=3)
    area = basis.dx.sum()

    @LinearForm
    def traction(v, w):
        return dot(np.asarray(force) / area, v)
    return traction.assemble(basis), facets


def held_plane(problem, x):
    mesh = problem.mesh
    outside = mesh.boundary_facets()
    facets = outside[np.all(np.abs(mesh.p[0, mesh.facets[:, outside]] - x) < 1e-9, axis=0)]
    return problem.basis.get_dofs(facets=facets).all()


def bonding():
    import stress_mesh as sm
    # Do two blocks that touch share the nodes of their common face, and only there?
    bonded = sm.mesh_parts([('base', box(60, 40, 10)), ('post', box(20, 20, 40, (20, 10, 10)))], {'base': 6, 'post': 6})
    [bond] = bonded.bonds
    assert bond['parts'] == ['base', 'post'] and abs(bond['areaMm2'] - 400) < 1e-6 and bond['sharedNodes'] > 20, bond
    assert sm.groups(bonded) == [[0, 1]], sm.groups(bonded)
    assert all(abs(bonded.volumes[k] - v) < 1e-6 for k, v in (('base', 24000), ('post', 16000))), bonded.volumes
    shared = [s for s in bonded.surfaces if s['bond']]
    assert len(shared) == 1 and shared[0]['parts'] == [0, 1]
    # Is a 0.05 mm gap closed by a 0.1 mm bond tolerance, and left open by 0.01 mm?
    apart = [('base', box(60, 40, 10)), ('post', box(20, 20, 40, (20, 10, 10.05)))]
    closed = sm.mesh_parts(apart, {'base': 6, 'post': 6}, tolerance=.1)
    opened = sm.mesh_parts(apart, {'base': 6, 'post': 6}, tolerance=.01)
    assert len(closed.bonds) == 1 and closed.bonds[0]['sharedNodes'] > 20, closed.bonds
    assert not opened.bonds and sm.groups(opened) == [[0], [1]], opened.bonds
    # Is an overlap thicker than the tolerance refused, naming the parts and the shared volume?
    try:
        sm.mesh_parts([('base', box(60, 40, 10)), ('post', box(20, 20, 40, (20, 10, 8)))], {'base': 6, 'post': 6}, tolerance=.1)
    except ValueError as exc:
        assert 'base and post overlap by 800 mm3' in str(exc), exc
    else:
        raise AssertionError('Overlapping parts were meshed as if bonded.')
    print('Bonding: 400 mm2 shared face, a 0.05 mm gap closed only at 0.1 mm tolerance, an 800 mm3 overlap refused.')


def curved_elements():
    import stress_mesh as sm
    # Do the mid-edge nodes of a round part lie on its real surface, so a hole stays round?
    from skfem import Basis, ElementTetP1
    rod = cq.Solid.makeCylinder(10, 30)
    bonded = sm.mesh_parts([('rod', rod)], {'rod': 4})
    mesh = bonded.mesh
    vertices = mesh.t.max() + 1
    radius = np.hypot(mesh.p[0], mesh.p[1])
    outside = mesh.boundary_facets()
    side = outside[np.all(np.abs(radius[mesh.facets[:, outside]] - 10) < 1e-9, axis=0)]
    mid = vertices + np.unique(mesh.f2e[:, side])          # mid-edge nodes of the surface edges on the round side
    error = np.abs(radius[mid] - 10).max()
    assert len(mid) > 50 and error < 1e-9, (len(mid), error)
    volume = Basis(mesh, ElementTetP1(), intorder=3).dx.sum()
    assert abs(volume - np.pi * 100 * 30) < 1e-4 * np.pi * 100 * 30, volume
    assert bonded.straightened == 0
    print(f'Curved elements: {len(mid)} mid-edge nodes on the 10 mm radius (largest error {error:.1e} mm), '
          f'meshed volume within {abs(volume / (np.pi * 3000) - 1):.1e} of the cylinder.')


def materials_per_part():
    import stress_mesh as sm
    import stress_fem as fem
    # Does a steel block bonded to an aluminium block stretch by the sum of the two, each with its own modulus?
    bonded = sm.mesh_parts([('steel', box(50, 10, 10)), ('alu', box(50, 10, 10, (50, 0, 0)))], {'steel': 4, 'alu': 4})
    problem = fem.Problem(bonded, [(210000., 0.), (70000., 0.)])
    rhs, _ = end_traction(problem, 100, [1000, 0, 0])
    u = problem.solve(rhs, held_plane(problem, 0))
    tip = problem.displacement(u)[np.abs(problem.node_xyz[:, 0] - 100) < 1e-9, 0]
    expected = 1000 * 50 / (210000 * 100) + 1000 * 50 / (70000 * 100)
    assert np.allclose(tip, expected, rtol=1e-8, atol=0), (tip.min(), tip.max(), expected)
    # Is stress averaged within each part only, so each side of a bond keeps its own value? Steel and aluminium
    # bars side by side, pulled 3:1 so both stretch alike: 30 MPa in the steel, 10 MPa in the aluminium, also
    # at the nodes they share.
    bonded = sm.mesh_parts([('steel', box(100, 10, 10)), ('alu', box(100, 10, 10, (0, 10, 0)))], {'steel': 4, 'alu': 4})
    problem = fem.Problem(bonded, [(210000., 0.), (70000., 0.)])
    rhs = end_traction(problem, 100, [3000, 0, 0], (0, 10))[0] + end_traction(problem, 100, [1000, 0, 0], (10, 20))[0]
    u = problem.solve(rhs, held_plane(problem, 0))
    shared = np.intersect1d(*[np.unique(bonded.mesh.t[:, bonded.part == i]) for i in (0, 1)])
    for (vertices, stress), value in zip(problem.nodal_stress(u), (30, 10)):
        vm = fem.von_mises(stress)
        assert np.allclose(vm, value, rtol=1e-8), (value, vm.min(), vm.max())
        assert np.isin(shared, vertices).all()
    print(f'Materials per part: steel + aluminium bar stretched {tip.mean():.9f} mm for {expected:.9f} mm; side by side '
          f'30 and 10 MPa on each side of {len(shared)} shared nodes.')


I4 = np.eye(4)


def pick(part, keys=None, **query):
    import stress_faces as faces
    return faces.checked(dict(part=part, **query), set(keys or [part]))


def face_selection():
    import stress_faces as faces
    block = cq.Workplane().box(30, 20, 10).faces('>Z').workplane().hole(6).val()
    rows = faces.table(block)
    # Are a part's faces numbered from 1 with what each is: a 6 mm bore among six planes?
    assert [r['face'] for r in rows] == list(range(1, 8)) and [r['surface'] for r in rows].count('plane') == 6, rows
    bore = next(r for r in rows if r['surface'] == 'cylinder')
    assert bore['bore'] and abs(bore['radiusMm'] - 3) < 1e-9 and abs(abs(bore['axis'][2]) - 1) < 1e-9, bore
    top = next(r for r in rows if r.get('normal') == [0, 0, 1])
    # Does each way of naming a face find the one meant: number, side, type and radius, normal, a point, centre, area?
    for query, expected in ((dict(face=[bore['face']]), [bore['face']]), (dict(side='+Z'), [top['face']]),
                            (dict(surface='cylinder', radiusMm=3), [bore['face']]), (dict(normal=[0, 0, 1]), [top['face']]),
                            (dict(through=[3, 0, 0]), [bore['face']]), (dict(centre=[0, 0, 5]), [top['face']]),
                            (dict(areaMm2=200, normal=[1, 0, 0]), [6]), (dict(axis=[0, 0, 1]), [bore['face']]),
                            (dict(normal=[0, 0, 1], count=1, angleDeg=2), [top['face']])):
        found, described = faces.select(block, pick('a', **query))
        assert found == expected, (query, found)
        assert [d['face'] for d in described] == found
    # Must a query match exactly the count it states, and say what it did match when not?
    try:
        faces.select(block, pick('a', surface='plane'))
    except ValueError as exc:
        assert 'matches 6 face(s) of part a, not 1' in str(exc) and 'face 6 plane 200 mm2' in str(exc), exc
    else:
        raise AssertionError('A query matching six faces was taken for one.')
    assert faces.select(block, pick('a', surface='plane', count=6))[0] == [1, 2, 3, 4, 5, 6]
    for wrong in (dict(face=9), dict(face=[0]), dict(side='up'), dict(face=1, side='+X'), dict(colour='red')):
        try:
            faces.select(block, faces.checked(dict(part='a', **wrong), {'a'}))
        except ValueError:
            pass
        else:
            raise AssertionError(f'Accepted face selector {wrong}.')
    print('Faces: 7 numbered faces, 9 ways of naming them agree, a 6-face query held to its count of 1 and refused.')


def supports_and_loads():
    import stress_fem as fem
    import stress_study as st
    E, nu = 70000., .3
    bar = st.Part('bar', cq.Solid.makeBox(100, 10, 10), I4, E, nu, density=2.7e-9)
    rollers = [dict(type='roller', faces=[pick('bar', side=s)]) for s in ('-X', '-Y', '-Z')]
    pull = [dict(type='force', faces=[pick('bar', side='+X')], forceN=[1000., 0, 0])]
    # Do rollers on three sides hold a bar without stopping it narrowing: 10 MPa, FL/EA and the Poisson
    # contraction exactly?
    level = st.Study([bar], rollers, pull).solve({'bar': 5.})
    d, x = level.problem.displacement(level.u), level.problem.node_xyz
    end, side = np.abs(x[:, 0] - 100) < 1e-9, np.abs(x[:, 1] - 10) < 1e-9
    assert np.allclose(d[end, 0], 1000 * 100 / (E * 100), rtol=1e-9), d[end, 0]
    assert np.allclose(d[side, 1], -nu * 10 / E * 10, rtol=1e-9), d[side, 1]
    vm = fem.von_mises(level.problem.nodal_stress(level.u)[0][1])
    assert np.allclose(vm, 10, rtol=1e-9), (vm.min(), vm.max())
    force, _ = level.problem.resultant(level.reaction, np.zeros(3))
    assert np.allclose(force, [-1000, 0, 0], atol=1e-6), force
    # Is a pressure the same as a force of pressure x area (a negative pressure pulls)?
    pressed = st.Study([bar], rollers, [dict(type='pressure', faces=[pick('bar', side='+X')], pressureMPa=-10.)]).solve({'bar': 5.})
    assert np.allclose(pressed.u, level.u, atol=1e-12), np.abs(pressed.u - level.u).max()
    # Do the supports carry exactly the weight, and the inertia of an acceleration (-m a), and do several loads add?
    clamp = [dict(type='fixed', faces=[pick('bar', side='-X')])]
    mass = 2.7e-9 * 100 * 10 * 10          # t
    weight = st.Study([bar], clamp, [dict(type='gravity', g=[0, 0, -1.])]).solve({'bar': 5.})
    lift = st.Study([bar], clamp, [dict(type='acceleration', g=[0, 0, 2.])]).solve({'bar': 5.})
    side_push = [dict(type='force', faces=[pick('bar', side='+X')], forceN=[0, 30., 0])]
    pushed = st.Study([bar], clamp, side_push).solve({'bar': 5.})
    both = st.Study([bar], clamp, [dict(type='gravity', g=[0, 0, -1.])] + side_push).solve({'bar': 5.})
    for case, expected in ((weight, [0, 0, mass * fem.G]), (lift, [0, 0, 2 * mass * fem.G]), (both, [0, -30, mass * fem.G])):
        force, _ = case.problem.resultant(case.reaction, np.zeros(3))
        assert np.allclose(force, expected, rtol=1e-9, atol=1e-9), (force, expected)
    assert np.allclose(both.u, weight.u + pushed.u, rtol=1e-9, atol=1e-12)
    # Is a force over faces of two parts spread over their combined area (half each for equal faces)?
    halves = [st.Part('left', cq.Solid.makeBox(50, 10, 10), I4, E, 0.), st.Part('right', cq.Solid.makeBox(50, 10, 10).moved(cq.Location(cq.Vector(0, 10, 0))), I4, E, 0.)]
    keys = ['left', 'right']
    level = st.Study(halves, [dict(type='fixed', faces=[pick('left', keys, side='-X'), pick('right', keys, side='-X')])],
                     [dict(type='force', faces=[pick('left', keys, side='+X'), pick('right', keys, side='+X')], forceN=[2000., 0, 0])]).solve({'left': 5., 'right': 5.})
    stresses = [fem.von_mises(s) for _, s in level.problem.nodal_stress(level.u)]
    assert all(np.allclose(s, 10, rtol=1e-8) for s in stresses), [(s.min(), s.max()) for s in stresses]
    print('Supports and loads: rollers give 10 MPa and FL/EA exactly, pressure = force, weight and -m a carried, loads add, '
          'a force over two parts spread by area.')


def refusals():
    import stress_study as st
    E, nu = 70000., .3
    # Does a roller on a round face hold only across it, so a pin held round its side and at its foot can still turn?
    pin = st.Part('pin', cq.Solid.makeCylinder(5, 20), I4, E, nu)
    try:
        st.Study([pin], [dict(type='roller', faces=[pick('pin', surface='cylinder')]), dict(type='roller', faces=[pick('pin', side='-Z')])],
                 [dict(type='force', faces=[pick('pin', side='+Z')], forceN=[0, 0, -10.])]).solve({'pin': 2.})
    except ValueError as exc:
        assert 'can still turn about an axis along [0.00, 0.00, 1.00]' in str(exc), exc
    else:
        raise AssertionError('A pin free to turn was solved.')
    keys = ['base', 'post']
    base = st.Part('base', cq.Solid.makeBox(60, 40, 10), I4, E, nu)
    post = st.Part('post', cq.Solid.makeBox(60, 40, 10).moved(cq.Location(cq.Vector(0, 0, 10))), I4, E, nu)
    loose = st.Part('post', cq.Solid.makeBox(20, 20, 10).moved(cq.Location(cq.Vector(0, 0, 10.5))), I4, E, nu)
    hold = [dict(type='fixed', faces=[pick('base', keys, side='-Z')])]
    for parts, loads, expected in (
            # A load on a face that is entirely bonded to another part is refused.
            ([base, post], [dict(type='force', faces=[pick('base', keys, side='+Z')], forceN=[0, 0, -10.])], 'covered where it touches another part'),
            # A face that is both supported and loaded is refused: the support would absorb the load.
            ([base, post], [dict(type='force', faces=[pick('base', keys, side='-Z')], forceN=[0, 0, -10.])], 'is both supported and loaded'),
            # A part that touches nothing held is not held.
            ([base, loose], [dict(type='force', faces=[pick('post', keys, side='+Z')], forceN=[0, 0, -10.])], 'Part post can still move in every direction'),
            # A weight needs every part's density.
            ([base, post], [dict(type='gravity', g=[0, 0, -1.])], 'needs the density of every part')):
        try:
            st.Study(parts, hold, loads).solve({'base': 5., 'post': 5.})
        except ValueError as exc:
            assert expected in str(exc), (expected, exc)
        else:
            raise AssertionError('Solved a study that should be refused: ' + expected)
    print('Refusals: a pin free to turn in its round roller, a load inside a bond, a face both supported and loaded, a part held by nothing, '
          'a weight without density.')


def board_materials():
    """design8.MAT read without running the design script (it writes its outputs when imported)."""
    import ast
    source = (Path(__file__).resolve().parents[1] / 'model' / 'design8.py').read_text()
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign) and any(getattr(t, 'id', None) == 'MAT' for t in node.targets):
            return {k.arg: {f.arg: ast.literal_eval(f.value) for f in k.value.keywords} for k in node.value.keywords}
    raise AssertionError('design8.py has no MAT table.')


def material_data():
    import stress_materials as materials
    # Do the named materials carry the board's own design numbers (modulus, Poisson ratio, minimum yield, density)?
    board = board_materials()
    for name, entry in materials.LIBRARY.items():
        mine = board[entry['key']]
        assert (entry['modulusMPa'], entry['poisson'], entry['yieldMPa'], entry['densityKgM3']) == (mine['E'], mine['nu'], mine['sy'], mine['rho'] * 1000), (name, mine)
        assert materials.material(name)['yieldMPa'] == entry['yieldMPa']
    custom = dict(name='Test alloy', modulusMPa=70000, poisson=.3, yieldMPa=200, densityKgM3=2700, source='https://example.org/alloy')
    assert materials.material(custom)['yieldMPa'] == 200 and abs(materials.tonnes_per_mm3(materials.material(custom)) - 2.7e-9) < 1e-20
    # Is a material refused without its yield, with a non-HTTPS source, an impossible Poisson ratio or an unknown name?
    for wrong in (dict(custom, yieldMPa=None), {k: v for k, v in custom.items() if k != 'yieldMPa'}, dict(custom, source='http://example.org'),
                  dict(custom, poisson=.5), dict(custom, colour='grey'), 'Unobtainium'):
        try:
            materials.material(wrong)
        except ValueError:
            pass
        else:
            raise AssertionError(f'Accepted material {wrong}.')
    print(f'Materials: {", ".join(materials.LIBRARY)} equal the board design data; incomplete or unsourced materials refused.')


def custom(name, modulus, yield_mpa, poisson=0.):
    """A test material. Poisson's ratio 0 keeps a bond between two moduli free of side strains, so the
    stress stays exactly even and the expected values are exact."""
    import stress_materials as materials
    return materials.material(dict(name=name, modulusMPa=modulus, poisson=poisson, yieldMPa=yield_mpa, densityKgM3=2700,
                                   source='https://example.org/' + name))


def part_results():
    import stress_study as st
    keys = ['soft', 'stiff']
    soft = st.Part.made_of('soft', cq.Solid.makeBox(50, 10, 10), I4, custom('soft', 70000, 100))
    stiff = st.Part.made_of('stiff', cq.Solid.makeBox(50, 10, 10).moved(cq.Location(cq.Vector(50, 0, 0))), I4, custom('stiff', 210000, 300))
    supports = ([dict(type='roller', faces=[pick('soft', keys, side=s)]) for s in ('-X', '-Y', '-Z')] +
                [dict(type='roller', faces=[pick('stiff', keys, side=s)]) for s in ('-Y', '-Z')])
    out = st.Study([soft, stiff], supports, [dict(type='force', faces=[pick('stiff', keys, side='+X')], forceN=[2000., 0, 0])]).run()
    rows = {r['part']: r for r in out.level.parts()}
    # Does each part report its own highest stress, factor of safety (yield over it) and movement; is the weakest named?
    # (1e-7: the finer mesh is solved iteratively, to a residual of 1e-9)
    assert all(abs(r['peakMPa'] - 20) < 1e-7 * 20 for r in rows.values()), rows
    assert abs(rows['soft']['safetyFactor'] - 5) < 1e-7 * 5 and abs(rows['stiff']['safetyFactor'] - 15) < 1e-7 * 15, rows
    assert out.level.weakest()[0] == 'soft'
    expected = 20 * 50 / 70000 + 20 * 50 / 210000
    assert abs(rows['stiff']['displacementMm'] - expected) < 1e-7 * expected and abs(rows['stiff']['displacementPointMm'][0] - 100) < 1e-9, rows['stiff']
    assert abs(rows['soft']['displacementMm'] - 20 * 50 / 70000) < 1e-7 * expected, rows['soft']
    print(f"Results per part: 20 MPa in both, factors of safety {rows['soft']['safetyFactor']:.6g} and {rows['stiff']['safetyFactor']:.6g}, "
          f"weakest soft, end movement {rows['stiff']['displacementMm']:.7f} mm.")


def balance_refusal():
    import stress_study as st
    bar = st.Part.made_of('bar', cq.Solid.makeBox(100, 10, 10), I4, custom('bar', 70000, 200))
    level = st.Study([bar], [dict(type='fixed', faces=[pick('bar', side='-X')])],
                     [dict(type='force', faces=[pick('bar', side='+X')], forceN=[0, 0, -100.])]).solve({'bar': 5.})
    held = level.balance()
    # Do a solved study's reactions cancel its loads far inside the stated 1e-6?
    assert held['balanced'] and held['forceLeftN'] < 1e-9 * 100, held
    # Is a result refused when the reactions miss the load by more than 1e-6 of it (a lost load or a miscounted support)?
    node = level.supports.along_nodes[0]
    level.reaction[level.problem.node_dofs[node, 2]] += 1e-5 * 100
    try:
        level.check_balance()
    except ValueError as exc:
        assert 'do not balance' in str(exc) and 'refused' in str(exc), exc
    else:
        raise AssertionError('An unbalanced result was accepted.')
    print(f"Balance: {held['forceLeftN']:.1e} N left over for 100 N; a 1e-5 miss refused.")


def convergence():
    import stress_study as st
    bar = st.Part.made_of('bar', cq.Solid.makeBox(100, 10, 10), I4, custom('bar', 70000, 240))
    rollers = [dict(type='roller', faces=[pick('bar', side=s)]) for s in ('-X', '-Y', '-Z')]
    def pull(n):
        return [dict(type='force', faces=[pick('bar', side='+X')], forceN=[n, 0, 0])]
    # Does an even stress settle on the second mesh, and is a settled study with a factor of safety below 3 solved once more, finer?
    calm = st.Study([bar], rollers, pull(1000.)).run()
    tight = st.Study([bar], rollers, pull(10000.)).run()
    assert len(calm.levels) == 2 and calm.settled and calm.stopped is None, (len(calm.levels), calm.stopped)
    assert len(tight.levels) == 3 and tight.settled and abs(tight.level.weakest()[1] - 2.4) < 1e-7 * 2.4, (len(tight.levels), tight.level.weakest())
    sizes = [level.summary()['degreesOfFreedom'] for level in tight.levels]
    assert sizes[2] > sizes[1] > sizes[0], sizes
    # Are the coarser meshes' matrices let go once summarised, so only the finest stays in memory?
    assert all(level.problem.K is None for level in tight.levels[:-1]) and tight.level.problem.K is not None
    # Is a peak that keeps rising on finer meshes (a sharp inside corner) reported as not settled, with why it stopped?
    corner = cq.Workplane('XZ').polyline([(0, 0), (50, 0), (50, 10), (10, 10), (10, 50), (0, 50)]).close().extrude(-10).val()
    bracket = st.Part.made_of('L', corner, I4, custom('L', 70000, 240))
    sharp = st.Study([bracket], [dict(type='fixed', faces=[pick('L', side='-Z')])],
                     [dict(type='force', faces=[pick('L', side='+Z')], forceN=[200., 0, 0])]).run({'L': 6.}, max_levels=3)
    peaks = [l.summary()['peakMPa'] for l in sharp.levels]
    assert len(peaks) == 3 and peaks[0] < peaks[1] < peaks[2] and not sharp.settled and sharp.peak_moved > 5, peaks
    assert sharp.stopped == 'stopped after 3 meshes', sharp.stopped
    # Does a study stay unsettled while the highest stress of all parts still rises, also once the weakest part has
    # settled: a weak bar at an exact 10 MPa (factor of safety 4) beside a stiff L whose sharp inside corner keeps rising?
    # The bar also moves most, by an exact stretch, so only the highest stress can keep it unsettled.
    keys = ['bar', 'L']
    weak = st.Part.made_of('bar', box(100, 10, 10, (0, 100, 0)), I4, custom('weak', 7000, 40))
    stiff = st.Part.made_of('L', corner, I4, custom('stiff', 210000, 2400))
    pair = st.Study([weak, stiff], [dict(type='roller', faces=[pick('bar', keys, side=s)]) for s in ('-X', '-Y', '-Z')] +
                    [dict(type='fixed', faces=[pick('L', keys, side='-Z')])],
                    [dict(type='force', faces=[pick('bar', keys, side='+X')], forceN=[1000., 0, 0]),
                     dict(type='force', faces=[pick('L', keys, side='+Z')], forceN=[200., 0, 0])]).run({'bar': 5., 'L': 6.}, max_levels=2)
    weakest = [l.weakest() for l in pair.levels]
    tops = [l.summary()['peakMPa'] for l in pair.levels]
    assert all(w[0] == 'bar' and abs(w[1] - 4) < 1e-7 * 4 for w in weakest) and pair.movement_moved < 1e-6, (weakest, pair.movement_moved)
    assert tops[1] > 1.05 * tops[0] > 10 and pair.peak_moved > 5, tops
    assert not pair.settled and pair.stopped == 'stopped after 2 meshes', (pair.settled, pair.stopped)
    print(f"Convergence: even stress settled on 2 meshes, factor 2.4 got a 3rd, a sharp corner rose {' -> '.join(f'{p:.1f}' for p in peaks)} MPa "
          f"and is reported unsettled ({sharp.peak_moved:.0f} % on the last mesh); beside a weak bar settled at 10 MPa, the same corner "
          f"rising {tops[0]:.1f} -> {tops[1]:.1f} MPa keeps the study unsettled.")


def time_limit():
    import stress_study as st
    bar = st.Part.made_of('bar', cq.Solid.makeBox(100, 10, 10), I4, custom('bar', 70000, 240))
    rollers = [dict(type='roller', faces=[pick('bar', side=s)]) for s in ('-X', '-Y', '-Z')]
    pull = [dict(type='force', faces=[pick('bar', side='+X')], forceN=[10000., 0, 0])]          # factor of safety 2.4: 3 meshes if time allows

    class Clock:          # a clock on which every mesh takes 100 s and nothing else takes any time
        now = 0.

        def monotonic(self):
            return self.now
    clock, real_time, real_solve = Clock(), st.time, st.Study.solve

    def slow(self, *args, **kwargs):
        clock.now += 100.
        return real_solve(self, *args, **kwargs)
    st.time, st.Study.solve = clock, slow
    try:
        short = st.Study([bar], rollers, pull).run(limit_seconds=250)
        longer = st.Study([bar], rollers, pull).run(limit_seconds=350)
    finally:
        st.time, st.Study.solve = real_time, real_solve
    # Is a finer mesh that would end past the time limit never started (its time judged from the last mesh's, at least
    # doubled), so the finest finished mesh is kept, marked as stopped at the time limit, before the worker's limit loses it?
    assert len(short.levels) == 1 and short.stopped == 'stopped at the time limit after 1 meshes' and not short.settled, (len(short.levels), short.stopped)
    assert abs(short.level.summary()['peakMPa'] - 100) < 1e-6 * 100, short.level.summary()
    assert len(longer.levels) == 2 and longer.stopped == 'stopped at the time limit after 2 meshes', (len(longer.levels), longer.stopped)
    print('Time limit: with 100 s a mesh, a 250 s limit keeps the first mesh and a 350 s limit the second; neither starts one it cannot finish.')


def many_parts():
    import stress_study as st
    keys = ['pin', 'plate']
    pin = st.Part.made_of('pin', cq.Solid.makeBox(30, 6, 6), I4, custom('pin', 70000, 240))
    plate = st.Part.made_of('plate', box(120, 80, 10, (0, 40, 0)), I4, custom('plate', 70000, 240))
    supports = [dict(type='roller', faces=[pick(k, keys, side=s) for k in keys]) for s in ('-X', '-Y', '-Z')]
    loads = [dict(type='force', faces=[pick(k, keys, side='+X')], forceN=[1000., 0, 0]) for k in keys]          # 27.8 and 1.25 MPa
    sizes = {'pin': 3., 'plate': 5.}
    first = st.Study([pin, plate], supports, loads).solve(sizes).problem.size
    out = st.Study([pin, plate], supports, loads).run(sizes, max_dofs=int(1.6 * first))
    # When a finer mesh of every part would pass the unknowns limit, are only the parts that decide the result (the
    # weakest, the most stressed, the one that moves most: here the pin) made finer, so the study still settles?
    assert len(out.levels) == 2 and out.settled and out.stopped is None, (len(out.levels), out.stopped, [l.summary()['degreesOfFreedom'] for l in out.levels])
    a, b = (level.summary()['elementSizesMm'] for level in out.levels)
    assert b['plate'] == a['plate'] and abs(b['pin'] - .8 * a['pin']) < 1e-9 and out.levels[1].summary()['refinedAround'] > 0, (a, b)
    assert abs(out.level.summary()['peakMPa'] - 1000 / 36) < 1e-6 * 1000 / 36, out.level.summary()
    # And when the finer mesh of every part was expected to fit (the last mesh x GROWTH is under the limit) but meshes
    # too big with every part's stress peaks refined, is it refused before it is solved and the deciding parts made
    # finer instead, so the study still settles rather than stopping at its first mesh?
    refused, real_solve = [], st.Study.solve

    def solve(self, sizes, refine=(), max_dofs=None):
        try:
            return real_solve(self, sizes, refine, max_dofs)
        except st.TooBig as exc:
            refused.append((dict(sizes), exc.dofs))
            raise
    limit = int(first * st.GROWTH) + 1
    st.Study.solve = solve
    try:
        close = st.Study([pin, plate], supports, loads).run(sizes, max_dofs=limit)
    finally:
        st.Study.solve = real_solve
    assert len(refused) == 1 and refused[0][1] > limit, (refused, limit)
    assert all(abs(refused[0][0][k] - .8 * sizes[k]) < 1e-9 for k in keys), refused
    assert len(close.levels) == 2 and close.settled and close.stopped is None, (len(close.levels), close.stopped, refused)
    c = close.levels[1].summary()['elementSizesMm']
    assert c['plate'] == sizes['plate'] and abs(c['pin'] - .8 * sizes['pin']) < 1e-9 and abs(close.level.summary()['peakMPa'] - 1000 / 36) < 1e-6 * 1000 / 36, c
    print(f"Many parts: over {1.6 * first:.0f} unknowns for every part, only the pin was made finer "
          f"({' -> '.join(str(l.summary()['degreesOfFreedom']) for l in out.levels)} unknowns) and the study settled; under {limit} "
          f"unknowns, every part's finer mesh ({refused[0][1]} unknowns) was refused unsolved and the pin alone made finer "
          f"({' -> '.join(str(l.summary()['degreesOfFreedom']) for l in close.levels)} unknowns), settled.")


def iterative_solver():
    import stress_fem as fem
    import stress_study as st
    beam = st.Part.made_of('beam', cq.Solid.makeBox(100, 10, 10), I4, custom('beam', 70000, 240, .3))
    clamp = [dict(type='fixed', faces=[pick('beam', side='-X')])]
    bend = [dict(type='force', faces=[pick('beam', side='+X')], forceN=[0, 0, -100.])]
    # Does the iterative solver give the direct solver's answer on the same mesh, and say how it got there?
    direct = st.Study([beam], clamp, bend).solve({'beam': 2.5})
    iterative = st.Study([beam], clamp, bend, solver=dict(direct_limit=0)).solve({'beam': 2.5})
    assert direct.supports.solver['method'] == 'direct' and iterative.supports.solver['method'] == 'iterative'
    info = iterative.supports.solver
    assert info['iterations'] > 0 and info['residual'] <= 10 * fem.CG_TOLERANCE and info['unknowns'] == direct.supports.solver['unknowns'], info
    difference = np.abs(iterative.u - direct.u).max() / np.abs(direct.u).max()
    assert direct.u.shape == iterative.u.shape and difference < 1e-6, difference
    # ... also where rollers turn a node's unknowns to its face normal?
    rollers = [dict(type='roller', faces=[pick('beam', side=s)]) for s in ('-X', '-Y', '-Z')]
    pulled = st.Study([beam], rollers, [dict(type='force', faces=[pick('beam', side='+X')], forceN=[1000., 0, 0])],
                      solver=dict(direct_limit=0)).solve({'beam': 5.})
    end = np.abs(pulled.problem.node_xyz[:, 0] - 100) < 1e-9
    assert np.allclose(pulled.problem.displacement(pulled.u)[end, 0], 1000 * 100 / (70000 * 100), rtol=1e-7)
    # Is the direct solver used up to its limit and the iterative one above it, by default?
    large = st.Study([beam], clamp, bend).solve({'beam': 1.7})
    assert large.supports.solver['unknowns'] > fem.DIRECT_LIMIT and large.supports.solver['method'] == 'iterative', large.supports.solver
    # Is an iterative solve that cannot reach its tolerance refused rather than used?
    try:
        st.Study([beam], clamp, bend, solver=dict(direct_limit=0, max_iterations=3)).solve({'beam': 2.5})
    except ValueError as exc:
        assert 'did not converge' in str(exc) and 'refused' in str(exc), exc
    else:
        raise AssertionError('An unconverged iterative solve was used.')
    print(f"Iterative solver: same answer as direct within {difference:.1e} in {info['iterations']} iterations "
          f"(residual {info['residual']:.1e}); {large.supports.solver['unknowns']} unknowns solved iteratively by default; "
          f"3 iterations refused.")


if __name__ == '__main__':
    bonding()
    curved_elements()
    materials_per_part()
    face_selection()
    supports_and_loads()
    refusals()
    material_data()
    part_results()
    balance_refusal()
    convergence()
    time_limit()
    many_parts()
    iterative_solver()
