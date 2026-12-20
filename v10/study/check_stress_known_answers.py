"""Known answers for the stress study: textbook cases solved by the same code a project's study runs.

Each case states its reference, why the tolerance is what it is, and prints the measured error. References:
Euler-Bernoulli and Timoshenko beam theory; uniaxial stress; Kirsch's hole in an infinite plate (stress
concentration 3) with the finite-width factor of Roark's Formulas for Stress and Strain (Young and Budynas, table
of stress concentration factors: Kt = 3.00 - 3.13 (d/W) + 3.66 (d/W)^2 - 1.53 (d/W)^3 on the net section);
Lame's thick-walled cylinder, open and held round its outside; the exact stress of a bar hanging under its own weight."""
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))

import cadquery as cq
import numpy as np

I4 = np.eye(4)
ROWS = []


def pick(part, keys=None, **query):
    import stress_faces as faces
    return faces.checked(dict(part=part, **query), set(keys or [part]))


def material(modulus, poisson, density=2700.):
    import stress_materials as materials
    return materials.material(dict(name='test', modulusMPa=modulus, poisson=poisson, yieldMPa=240, densityKgM3=density,
                                   source='https://example.org/test-material'))


def report(case, measured, reference, tolerance, why):
    """Record one comparison; fail when the error is outside its tolerance."""
    error = measured / reference - 1
    ROWS.append((case, measured, reference, error, tolerance))
    print(f'{case}: {measured:.6g} against {reference:.6g}, error {100 * error:+.3g} % (allowed {100 * tolerance:g} %: {why})')
    assert abs(error) <= tolerance, (case, measured, reference)


def corner_stress(level, part=0):
    """Vertex positions and their averaged stress tensors in one part."""
    vertices, tensor = level.problem.nodal_stress(level.u)[part]
    return level.problem.node_xyz[vertices], tensor


def axial_bar():
    import stress_study as st
    E, nu, F = 70000., .3, 1000.
    bar = st.Part.made_of('bar', cq.Solid.makeBox(100, 10, 10), I4, material(E, nu))
    rollers = [dict(type='roller', faces=[pick('bar', side=s)]) for s in ('-X', '-Y', '-Z')]
    out = st.Study([bar], rollers, [dict(type='force', faces=[pick('bar', side='+X')], forceN=[F, 0, 0])]).run()
    level = out.level
    stretch = level.mean_displacement(out.study.loads[0]['facets'])[0]
    why = 'exact: the element holds this displacement field; only the solver residual is left'
    report('Axial bar, stress F/A', out.level.summary()['peakMPa'], F / 100, 1e-6, why)
    report('Axial bar, stretch FL/EA', stretch, F * 100 / (E * 100), 1e-6, why)
    xyz, tensor = corner_stress(level)
    side = np.abs(xyz[:, 1] - 10) < 1e-9
    narrowing = level.problem.displacement(level.u)[np.abs(level.problem.node_xyz[:, 1] - 10) < 1e-9, 1].mean()
    report('Axial bar, Poisson narrowing', narrowing, -nu * F / 100 / E * 10, 1e-6, why)
    assert side.any()


def placement(about_z, about_x, offset):
    """A part's 4x4 placement: turned about Z, then tilted about X (degrees), then moved. Neither angle is a multiple
    of 90 degrees, so the turn and its inverse send a face's normal to different directions."""
    a, b = np.radians(about_z), np.radians(about_x)
    turn = np.array([[np.cos(a), -np.sin(a), 0], [np.sin(a), np.cos(a), 0], [0, 0, 1]])
    tilt = np.array([[1, 0, 0], [0, np.cos(b), -np.sin(b)], [0, np.sin(b), np.cos(b)]])
    frame = np.eye(4)
    frame[:3, :3], frame[:3, 3] = tilt @ turn, offset
    return frame


def turned_axial_bar():
    """The axial bar placed in the assembly turned 30 degrees about Z, tilted 20 degrees about X and moved. Its rollers
    are picked on its own faces, so their normals must turn with it, by its own turn and not the inverse one: held
    along any other directions it is strained against them instead."""
    import stress_study as st
    E, nu, F = 70000., .3, 1000.
    frame = placement(30, 20, [30, -20, 5])
    along = frame[:3, 0]          # its own X in the assembly
    bar = st.Part.made_of('bar', cq.Solid.makeBox(100, 10, 10), frame, material(E, nu))
    rollers = [dict(type='roller', faces=[pick('bar', side=s)]) for s in ('-X', '-Y', '-Z')]
    out = st.Study([bar], rollers, [dict(type='force', faces=[pick('bar', side='+X')], forceN=(F * along).tolist())]).run()
    level = out.level
    why = 'exact, as the bar in its own axes: only the placement differs'
    report('Turned and moved axial bar, stress F/A', level.summary()['peakMPa'], F / 100, 1e-6, why)
    report('Turned and moved axial bar, stretch FL/EA', level.mean_displacement(out.study.loads[0]['facets']) @ along, F * 100 / (E * 100), 1e-6, why)
    local = bar.to_part(level.problem.node_xyz)
    side = np.abs(local[:, 1] - 10) < 1e-9          # its own +Y side
    narrowing = (level.problem.displacement(level.u)[side] @ frame[:3, :3])[:, 1].mean()
    report('Turned and moved axial bar, Poisson narrowing', narrowing, -nu * F / 100 / E * 10, 1e-6, why)


def cantilever():
    import stress_study as st
    L, h, E, nu, F = 100., 10., 70000., .3, 100.
    beam = st.Part.made_of('beam', cq.Solid.makeBox(L, h, h), I4, material(E, nu))
    out = st.Study([beam], [dict(type='fixed', faces=[pick('beam', side='-X')])],
                   [dict(type='force', faces=[pick('beam', side='+X')], forceN=[0, 0, -F])]).run(max_levels=3)
    I, G = h ** 4 / 12, E / (2 * (1 + nu))
    tip = -out.level.mean_displacement(out.study.loads[0]['facets'])[2]
    report('Cantilever, tip deflection', tip, F * L ** 3 / (3 * E * I) + F * L / (5 / 6 * G * h * h), .02,
           'Timoshenko beam with shear factor 5/6; the solid clamp also stops the root narrowing, about 1 % stiffer')
    xyz, tensor = corner_stress(out.level)
    top = (np.abs(xyz[:, 2] - h) < 1e-9) & (xyz[:, 0] >= h - 1e-9) & (xyz[:, 0] <= 5 * h + 1e-9)
    beam_stress = F * (L - xyz[top, 0]) * (h / 2) / I
    worst = np.argmax(np.abs(tensor[top, 0, 0] / beam_stress - 1))
    report('Cantilever, bending stress 1 to 5 depths from the clamp (worst point)', tensor[top, 0, 0][worst], beam_stress[worst], .02,
           'beam theory holds once the clamp is a beam depth away')
    report('Cantilever, root stress (highest at the clamp)', out.level.summary()['peakMPa'], F * L * (h / 2) / I, .05,
           'beam theory Mc/I; the solid clamp holds the root from narrowing, which adds a little local stress')


def plate_with_hole():
    import stress_study as st
    r, half_w, half_l, half_t, gross = 5., 50., 100., 2., 10.
    # One eighth of a 200 x 100 x 4 plate with a 10 mm hole: rollers on the three planes of symmetry.
    plate = cq.Workplane('XY').box(half_l, half_w, half_t, centered=False).cut(cq.Workplane('XY').circle(r).extrude(half_t)).val()
    part = st.Part.made_of('plate', plate, I4, material(70000., .3))
    supports = [dict(type='roller', faces=[pick('plate', normal=list(n), through=list(p))])
                for n, p in (((-1, 0, 0), (0, 20, 1)), ((0, -1, 0), (20, 0, 1)), ((0, 0, -1), (20, 20, 0)))]
    out = st.Study([part], supports, [dict(type='force', faces=[pick('plate', side='+X')], forceN=[gross * half_w * half_t, 0, 0])]).run(peak_change=1.)
    factors = []
    for level in out.levels:
        xyz, tensor = corner_stress(level)
        edge = (np.abs(xyz[:, 0]) < 1e-9) & (np.abs(xyz[:, 1] - r) < 1e-6)
        z, hoop = xyz[edge, 2], tensor[edge, 0, 0]
        order = np.argsort(z)
        factors.append(np.trapezoid(hoop[order], z[order]) / (z.max() - z.min()) / gross)
    d = 2 * r / (2 * half_w)
    roark = (3 - 3.13 * d + 3.66 * d ** 2 - 1.53 * d ** 3) / (1 - d)
    print('Plate with a hole, stress concentration on each finer mesh: ' + ' -> '.join(f'{f:.4f}' for f in factors) +
          f' ({len(out.levels)} meshes, last change {out.peak_moved:.2f} %, settled {out.settled})')
    assert len(out.levels) >= 3 and out.settled and factors[-1] > factors[0], factors
    report('Plate with a hole, edge stress through the thickness / plate stress', factors[-1], roark, .02,
           f'Kirsch 3 for an infinite plate, {roark:.4f} at hole/width {d:g} (Roark); averaged through the thickness, as plane stress is')
    report('Plate with a hole, highest stress (mid-thickness) / plate stress', out.level.summary()['peakMPa'] / gross, 3., .04,
           'Kirsch 3; mid-thickness of a plate 0.8 hole radii thick carries a few percent more than plane stress, the faces less')


def thick_cylinder():
    import stress_fem as fem
    import stress_study as st
    a, b, half, E, nu, p = 10., 20., 10., 70000., .3, 10.
    # A quarter of a tube 10 mm inside and 20 mm outside radius, half its length: rollers on the planes of symmetry,
    # the end free (no axial stress, as Lame's open tube).
    ring = cq.Workplane('XY').circle(b).circle(a).extrude(half).intersect(cq.Workplane('XY').box(b + 1, b + 1, half, centered=False)).val()
    part = st.Part.made_of('tube', ring, I4, material(E, nu))
    supports = [dict(type='roller', faces=[pick('tube', normal=n)]) for n in ([-1, 0, 0], [0, -1, 0], [0, 0, -1])]
    out = st.Study([part], supports, [dict(type='pressure', faces=[pick('tube', surface='cylinder', radiusMm=a)], pressureMPa=p)]).run()
    hoop_a, radial_a = p * (b * b + a * a) / (b * b - a * a), -p
    # Curved elements leave about 0.1 % on the stresses and 0.001 % on the growth; elements with straight
    # edges (a polygon bore) were 0.5 % and 0.1 % off, so these tolerances also tell the two apart.
    report('Thick tube, von Mises at the bore', out.level.summary()['peakMPa'], np.sqrt(hoop_a ** 2 + radial_a ** 2 - hoop_a * radial_a), .005,
           'Lame; the stress falls steeply from the bore')
    xyz = out.level.problem.node_xyz
    bore = np.abs(np.hypot(xyz[:, 0], xyz[:, 1]) - a) < 1e-6
    d = out.level.problem.displacement(out.level.u)
    grow = np.mean((d[bore, 0] * xyz[bore, 0] + d[bore, 1] * xyz[bore, 1]) / a)
    report('Thick tube, bore growth', grow, a / E * (hoop_a - nu * radial_a), .0005, 'Lame; curved elements keep the bore round')
    vxyz, tensor = corner_stress(out.level)
    outer = np.abs(np.hypot(vxyz[:, 0], vxyz[:, 1]) - b) < 1e-6
    tangent = np.stack([-vxyz[outer, 1], vxyz[outer, 0], np.zeros(outer.sum())], axis=1) / b
    report('Thick tube, hoop stress outside', np.einsum('ni,nij,nj->n', tangent, tensor[outer], tangent).mean(), 2 * p * a * a / (b * b - a * a), .005, 'Lame')
    assert fem.von_mises(tensor).max() > 0


def turned_tube_held_outside():
    """The quarter tube also held by a roller round its outside, placed turned, tilted and moved. A round roller holds
    each point along the radius through it, worked out from the point's place on the part's own surface, so the mesh
    points must be taken back into the part's coordinates first. Lame's tube in plane stress (free ends) with no
    radial movement at the outside: u = A r + B / r with B = -A b^2, and a radial stress of -p at the bore."""
    import stress_study as st
    a, b, half, E, nu, p = 10., 20., 10., 70000., .3, 10.
    frame = placement(30, 20, [-40, 25, 60])
    turn = frame[:3, :3]
    ring = cq.Workplane('XY').circle(b).circle(a).extrude(half).intersect(cq.Workplane('XY').box(b + 1, b + 1, half, centered=False)).val()
    tube = st.Part.made_of('tube', ring, frame, material(E, nu))
    supports = ([dict(type='roller', faces=[pick('tube', normal=n)]) for n in ([-1, 0, 0], [0, -1, 0], [0, 0, -1])] +
                [dict(type='roller', faces=[pick('tube', surface='cylinder', radiusMm=b)])])
    out = st.Study([tube], supports, [dict(type='pressure', faces=[pick('tube', surface='cylinder', radiusMm=a)], pressureMPa=p)]).run()
    level = out.level
    scale = -p / ((1 + nu) + (1 - nu) * b * b / (a * a))          # E A / (1 - nu^2), from the radial stress at the bore
    hoop_a = scale * ((1 + nu) - (1 - nu) * b * b / (a * a))
    report('Turned tube held round its outside, von Mises at the bore', level.summary()['peakMPa'], np.sqrt(hoop_a ** 2 + p * p + hoop_a * p), .005,
           'Lame with the outside held; the stress falls steeply from the bore')
    xyz = tube.to_part(level.problem.node_xyz)
    d = level.problem.displacement(level.u) @ turn          # in the tube's own axes
    bore = np.abs(np.hypot(xyz[:, 0], xyz[:, 1]) - a) < 1e-6
    grow = np.mean((d[bore, 0] * xyz[bore, 0] + d[bore, 1] * xyz[bore, 1]) / a)
    report('Turned tube held round its outside, bore growth', grow, scale * (1 - nu * nu) / E * (a - b * b / a), .0005,
           'Lame; curved elements keep the bore round')
    vertices, tensor = level.problem.nodal_stress(level.u)[0]
    vxyz = tube.to_part(level.problem.node_xyz[vertices])
    outer = np.abs(np.hypot(vxyz[:, 0], vxyz[:, 1]) - b) < 1e-6
    radial = (np.stack([vxyz[outer, 0], vxyz[outer, 1], np.zeros(outer.sum())], axis=1) / b) @ turn.T          # in the assembly
    report('Turned tube held round its outside, radial stress there', np.einsum('ni,nij,nj->n', radial, tensor[outer], radial).mean(), 2 * scale, .005,
           'Lame: what the round roller holds')


def bonded_blocks():
    import stress_study as st
    L, h, E, nu, F = 100., 10., 70000., .3, 100.

    def tip(parts, keys):
        out = st.Study(parts, [dict(type='fixed', faces=[pick(keys[0], keys, side='-X')])],
                       [dict(type='force', faces=[pick(keys[-1], keys, side='+X')], forceN=[0, 0, -F])]).run(max_levels=2)
        return -out.level.mean_displacement(out.study.loads[0]['facets'])[2], out
    one, _ = tip([st.Part.made_of('one', cq.Solid.makeBox(L, h, h), I4, material(E, nu))], ['one'])
    for gap in (0., .005):
        halves = [st.Part.made_of('a', cq.Solid.makeBox(L / 2, h, h), I4, material(E, nu)),
                  st.Part.made_of('b', cq.Solid.makeBox(L / 2 - gap, h, h).moved(cq.Location(cq.Vector(L / 2 + gap, 0, 0))), I4, material(E, nu))]
        two, out = tip(halves, ['a', 'b'])
        assert len(out.level.bonded.bonds) == 1
        report(f'Two bonded half-blocks{" across a 0.005 mm gap" if gap else ""} against one block, tip deflection', two, one, .005,
               'the same solid meshed in two parts; only the mesh differs')


def self_weight():
    import stress_fem as fem
    import stress_study as st
    L, w, E, nu, rho = 200., 10., 210000., .3, 7850.
    bar = st.Part.made_of('bar', cq.Solid.makeBox(w, w, L), I4, material(E, nu, rho))
    supports = [dict(type='roller', faces=[pick('bar', side=s)]) for s in ('+Z', '-X', '-Y')]
    out = st.Study([bar], supports, [dict(type='gravity', g=[0, 0, -1.])]).run()
    weight = rho * 1e-12 * fem.G * w * w * L
    report('Hanging bar, reaction = weight', out.level.balance()['reactionN'][2], weight, 1e-9, 'equilibrium')
    report('Hanging bar, stress at the top', out.level.summary()['peakMPa'], weight / (w * w), .01,
           'rho g L; the held top face stays flat where the free bar would bow by a Poisson amount')
    xyz, tensor = corner_stress(out.level)
    middle = (xyz[:, 2] > .2 * L) & (xyz[:, 2] < .8 * L)
    exact = rho * 1e-12 * fem.G * xyz[middle, 2]
    worst = np.argmax(np.abs(tensor[middle, 2, 2] / exact - 1))
    report('Hanging bar, stress along its length (worst point)', tensor[middle, 2, 2][worst], exact[worst], .005, 'rho g z')
    bottom = out.level.problem.node_xyz[:, 2] < 1e-9
    drop = -out.level.problem.displacement(out.level.u)[bottom, 2].mean()
    report('Hanging bar, stretch', drop, rho * 1e-12 * fem.G * L ** 2 / (2 * E), .005, 'rho g L^2 / 2E')


if __name__ == '__main__':
    for case in (axial_bar, turned_axial_bar, cantilever, plate_with_hole, thick_cylinder, turned_tube_held_outside, bonded_blocks, self_weight):
        case()
    print(f'{len(ROWS)} known answers within their tolerances; largest error {max(abs(r[3]) for r in ROWS) * 100:.3f} % ({max(ROWS, key=lambda r: abs(r[3]))[0]}).')
