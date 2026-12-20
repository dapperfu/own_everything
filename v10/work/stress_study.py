"""Stress studies of one or several bonded parts, with loads and supports on any of their faces.

A study names its parts (each placed in the assembly, with its own material), its supports (fixed: held in
every direction; roller: held only along the face's normal) and its loads (a total force spread evenly over
faces, a pressure, the parts' weight, or the inertia of an acceleration). Faces are picked per part by
stress_faces; vectors are in assembly coordinates."""
import math
import time

import cadquery as cq
import numpy as np
from OCP.gp import gp_Trsf
from scipy.spatial import cKDTree

import kernel_log
import stress_faces as faces
import stress_fem as fem
import stress_materials as materials
import stress_mesh as sm

LOAD_TYPES = ('force', 'pressure', 'gravity', 'acceleration')
SUPPORT_TYPES = ('fixed', 'roller')
# The reactions must cancel the applied loads to this fraction of the loads' size, or the result is refused:
# a larger gap means a load was lost or a support was miscounted.
BALANCE = 1e-6
PEAK_CHANGE = 5.          # percent the highest stress (over yield, and of the most stressed part) may still move between the last two meshes
MOVEMENT_CHANGE = 2.      # percent the largest movement may still move
REFINE_BELOW = 3.         # a settled study whose lowest factor of safety is under this is solved once more on a finer mesh
MAX_LEVELS = 4
MAX_DOFS = 300_000        # a finer mesh than this is not solved (about 2 GB and a minute with the iterative solver)
MAX_ELEMENTS = 150_000    # first-mesh estimate beyond which a study is refused before meshing
BUDGET_SECONDS = 240      # no finer solve is started after this long
# Every solve must be over by this long after the study starts, so the finest finished mesh is written before the
# CAD worker's own 420 s limit (project_chat.cad_worker) stops the study and loses all of it.
LIMIT_SECONDS = 330
# A finer mesh holds about 1 / 0.8^3 = 1.95 times the elements, and more round its stress peaks. When the last mesh
# grown by this would pass MAX_DOFS, or the finer mesh of every part is too big when meshed, only the parts that decide
# whether the study settled are made finer.
GROWTH = 2.4


class Part:
    """One study part: its own solid (part coordinates), its 4x4 placement and its elastic data."""

    def __init__(self, key, shape, frame, modulus, poisson, density=None, size=None, yield_mpa=None, material=None):
        self.key, self.shape = key, shape
        self.frame = np.asarray(frame, dtype=float)
        self.modulus, self.poisson, self.density = modulus, poisson, density          # MPa, -, t/mm3
        self.size = size
        self.yield_mpa = yield_mpa
        self.material = material

    @classmethod
    def made_of(cls, key, shape, frame, material, size=None):
        """A part of a checked material (stress_materials.material)."""
        density = None if material.get('densityKgM3') is None else materials.tonnes_per_mm3(material)
        return cls(key, shape, frame, material['modulusMPa'], material['poisson'], density, size, material['yieldMPa'], material)

    def placed(self):
        tr = gp_Trsf()
        tr.SetValues(*[float(v) for row in self.frame[:3] for v in row])
        return self.shape.moved(cq.Location(tr))

    def to_part(self, points):
        return (np.asarray(points) - self.frame[:3, 3]) @ self.frame[:3, :3]

    def to_world(self, vectors):
        return np.asarray(vectors) @ self.frame[:3, :3].T


def default_sizes(parts, budget=9000):
    """Element size per part: about its wall thickness (twice volume over area) and at most 1/20 of its
    diagonal, then all scaled up together when the parts would need more than the budget of elements."""
    sizes = {}
    for p in parts:
        b = p.shape.BoundingBox()
        wall = 2 * p.shape.Volume() / p.shape.Area()
        sizes[p.key] = p.size or min(b.DiagonalLength / 20, wall)
    estimate = sum(6 * p.shape.Volume() / sizes[p.key] ** 3 for p in parts if not p.size)
    if estimate > budget:
        scale = (estimate / budget) ** (1 / 3)
        sizes = {k: (v if next(p for p in parts if p.key == k).size else v * scale) for k, v in sizes.items()}
    return sizes


class Study:
    """Parts, supports and loads with their faces resolved; solve() meshes and solves it once."""

    def __init__(self, parts, supports, loads, tolerance=.01, solver=None):
        self.parts = parts
        self.keys = [p.key for p in parts]
        self.tolerance = tolerance
        self.solver = dict(solver or {})          # options for stress_fem.linear_solve (its defaults otherwise)
        self.supports = [dict(s, picked=self._pick(s['faces'])) for s in supports]
        self.loads = [dict(l, picked=self._pick(l['faces'])) if 'faces' in l else dict(l) for l in loads]
        held = {(i, n) for s in self.supports for i, numbers, _ in s['picked'] for n in numbers}
        for load in self.loads:
            for i, numbers, _ in load.get('picked', []):
                both = sorted(n for n in numbers if (i, n) in held)
                if both:
                    raise ValueError(f'Face {both[0]} of part {self.keys[i]} is both supported and loaded ({load["type"]}). The support '
                                     'would absorb the whole load and the part would show no stress from it: put the load on another face.')
        if any(l['type'] in ('gravity', 'acceleration') for l in self.loads):
            missing = [p.key for p in parts if not p.density]
            if missing:
                raise ValueError('A weight or acceleration needs the density of every part; missing for ' + ', '.join(missing) + '.')

    def _pick(self, selectors):
        out = []
        for selector in selectors:
            i = self.keys.index(selector['part'])
            numbers, rows = faces.select(self.parts[i].shape, selector)
            out.append((i, numbers, rows))
        return out

    def run(self, sizes=None, *, peak_change=PEAK_CHANGE, movement_change=MOVEMENT_CHANGE, refine_below=REFINE_BELOW,
            max_levels=MAX_LEVELS, max_dofs=MAX_DOFS, budget_seconds=BUDGET_SECONDS, limit_seconds=LIMIT_SECONDS):
        """Solve on finer meshes until the highest stress and the largest movement settle.

        Each finer mesh is 0.8 times the size and half the size again around the previous mesh's stress peaks, in
        every part while that fits under max_dofs, else in the parts that decide whether it settled (Level.focus):
        also when the finer mesh of every part was expected to fit but meshed too big.
        A settled study whose lowest factor of safety is under refine_below is solved once more on a finer mesh.
        A finer mesh starts only when its expected time still ends inside limit_seconds; otherwise the finest
        finished mesh is the result, marked as stopped at the time limit."""
        base = dict(sizes or default_sizes(self.parts))
        # About six tetrahedra fill a cube of the element size: refuse before meshing for minutes.
        estimate = sum(6 * p.shape.Volume() / base[p.key] ** 3 for p in self.parts)
        if estimate > MAX_ELEMENTS:
            raise ValueError(f'These element sizes need about {estimate:,.0f} elements, more than the {MAX_ELEMENTS:,} a study meshes: '
                             'state a larger meshSizeMm.')
        started = time.monotonic()
        levels, points, extra, stopped, now, moving, crowded = [], [], False, None, dict(base), True, False
        every = set(self.keys)
        try:
            levels.append(self._timed(base, (), max_dofs))
        except TooBig as exc:
            raise ValueError(f'The mesh needs {exc.dofs} unknowns, more than {max_dofs}: state a larger meshSizeMm.') from None
        while True:
            k = len(levels)
            if k >= 2:
                peak_moved, movement_moved = _changes(levels[-2], levels[-1])
                moving = movement_moved > movement_change
                settled = peak_moved <= peak_change and movement_moved <= movement_change
                low = levels[-1].weakest()[1] < refine_below
                if settled and (not low or extra):
                    break
                if settled:
                    extra = True
            if k >= max_levels:
                stopped = f'stopped after {k} meshes'
                break
            spent = time.monotonic() - started
            if spent > budget_seconds or spent + _next_seconds(levels) > limit_seconds:
                stopped = f'stopped at the time limit after {k} meshes'
                break
            last = levels[-1]
            focus = last.focus(moving)
            # Every part is made finer while the last mesh grown by GROWTH fits under max_dofs. When it does not, or when
            # that mesh turns out too big after all (each part's stress peaks add their own finer balls), only the parts
            # that decide whether the study settled are made finer; once it was too big, a finer one is not tried again.
            tries = [every] if not crowded and last.problem.size * GROWTH <= max_dofs else []
            tries += [focus] if focus not in tries else []
            level = None
            for n, finer in enumerate(tries):
                spent = time.monotonic() - started
                if n and (spent > budget_seconds or spent + _next_seconds(levels) > limit_seconds):
                    stopped = f'stopped at the time limit after {k} meshes'
                    break
                trial = {key: now[key] * (.8 if key in finer else 1.) for key in self.keys}
                spots = points + [(spot, i) for i, spot in last.hot_spots() if self.keys[i] in finer]
                refine = [(spot, base[self.keys[i]] * .5 ** k, 3 * base[self.keys[i]] * .5 ** (k - 1)) for spot, i in spots]
                try:
                    level = self._timed(trial, refine, max_dofs)
                except TooBig as exc:
                    stopped = f'the next finer mesh needs {exc.dofs} unknowns, over {max_dofs}'
                    crowded = crowded or finer == every
                    continue
                now, points, stopped = trial, spots, None
                break
            if level is None:
                break
            last.release()
            levels.append(level)
        return Outcome(self, levels, stopped, dict(peakChangePercent=peak_change, movementChangePercent=movement_change,
                                                     refineBelowSafetyFactor=refine_below, maxMeshes=max_levels))

    def _timed(self, sizes, refine, max_dofs):
        """One mesh solved and its results worked out, with the time all of that took (Level.wall)."""
        started = time.monotonic()
        level = self.solve(sizes, refine, max_dofs=max_dofs)
        level.parts()
        level.wall = time.monotonic() - started
        return level

    def solve(self, sizes, refine=(), max_dofs=None):
        started = time.monotonic()
        bonded = sm.mesh_parts([(p.key, p.placed()) for p in self.parts], sizes, tolerance=self.tolerance, refine=refine)
        # Three unknowns at every node, corner or mid-edge: a mesh too big to solve is refused before its stiffness is built.
        unknowns = 3 * bonded.mesh.p.shape[1]
        if max_dofs and unknowns > max_dofs:
            raise TooBig(unknowns)
        on = faces.match_surfaces(bonded, [p.shape for p in self.parts], [p.frame for p in self.parts])
        pieces = {}
        for s in bonded.surfaces:
            if s['tag'] in on:
                pieces.setdefault(on[s['tag']], []).append(s)
        problem = fem.Problem(bonded, [(p.modulus, p.poisson) for p in self.parts])
        volumes = problem.element_volumes()
        for i, p in enumerate(self.parts):
            meshed = volumes[bonded.part == i].sum()
            if abs(meshed - p.shape.Volume()) > .01 * p.shape.Volume():
                raise ValueError(f'The mesh of part {p.key} holds {meshed:.6g} mm3 against {p.shape.Volume():.6g} mm3 in the CAD.')

        def facets(picked, what):
            chosen, rows = [], []
            for i, numbers, described in picked:
                for n, row in zip(numbers, described):
                    found = pieces.get((i, n), [])
                    if not found:
                        raise ValueError(f'Face {n} of part {self.keys[i]} is covered where it touches another part: '
                                         f'a {what} there would act inside the bond.')
                    exposed = sum(s['areaMm2'] for s in found)
                    mesh_area = problem.area(np.concatenate([s['facets'] for s in found]))
                    if abs(mesh_area - exposed) > .01 * exposed:
                        raise ValueError(f'The mesh of face {n} of part {self.keys[i]} covers {mesh_area:.6g} mm2 against {exposed:.6g} mm2 in the CAD.')
                    chosen.extend(s['facets'] for s in found)
                    rows.append(dict(row, part=self.keys[i], exposedAreaMm2=exposed, meshAreaMm2=mesh_area,
                                     worldCentreMm=(self.parts[i].frame[:3, :3] @ row['centreMm'] + self.parts[i].frame[:3, 3]).tolist()))
            return np.unique(np.concatenate(chosen)), rows

        held = []
        for s in self.supports:
            chosen, s['matched'] = facets(s['picked'], 'support')
            nodes = problem.facet_nodes(chosen)
            if s['type'] == 'fixed':
                held.append(('fixed', nodes, None))
                continue
            for i, numbers, _ in s['picked']:
                part = self.parts[i]
                for n in numbers:
                    mine = problem.facet_nodes(np.concatenate([x['facets'] for x in pieces[(i, n)]]))
                    local = part.to_part(problem.node_xyz[mine])
                    held.append(('roller', mine, part.to_world(faces.normals(part.shape, n, local))))
        supports = fem.Supports(problem, held)
        groups = sm.groups(bonded)
        free = supports.free_motions(groups)
        if free:
            group, motions = free[0]
            names = ', '.join(self.keys[i] for i in group)
            raise ValueError(f'{"Part" if len(group) == 1 else "Parts"} {names} can still {motions[0]}: '
                             f'add a support, or bond {"it" if len(group) == 1 else "them"} to a held part.')
        rhs = np.zeros(problem.size)
        applied = []
        density = np.array([p.density or 0. for p in self.parts])[bonded.part]
        for load in self.loads:
            if load['type'] in ('force', 'pressure'):
                chosen, load['matched'] = facets(load['picked'], load['type'])
                load['facets'] = chosen
            if load['type'] == 'force':
                nodal = problem.force(chosen, load['forceN'])
            elif load['type'] == 'pressure':
                nodal = problem.pressure(chosen, load['pressureMPa'])
            else:
                sign = 1 if load['type'] == 'gravity' else -1          # an acceleration loads the parts with their inertia, -m a
                nodal = problem.body(density, sign * fem.G * np.asarray(load['g'], dtype=float))
            rhs += nodal
            applied.append(nodal)
        stated = np.zeros(3)
        for load, nodal in zip(self.loads, applied):
            if load['type'] == 'force':
                stated += load['forceN']
            elif load['type'] == 'pressure':
                stated += problem.resultant(nodal, np.zeros(3))[0]
            else:          # mass from the element volumes, apart from how the nodal forces were integrated
                sign = 1 if load['type'] == 'gravity' else -1
                stated += (density * volumes).sum() * sign * fem.G * np.asarray(load['g'], dtype=float)
        u, reaction = supports.solve(rhs, **self.solver)
        level = Level(self, bonded, problem, supports, u, reaction, rhs, applied, time.monotonic() - started)
        level.sizes, level.refine, level.stated = dict(sizes), list(refine), stated
        level.check_balance()
        return level


class TooBig(Exception):
    def __init__(self, dofs):
        super().__init__(dofs)
        self.dofs = dofs


def _changes(before, after):
    """Percent change between two meshes of the highest stress (the larger change of the weakest part's stress over
    yield and of the highest stress of all parts, the one the page shows) and of the largest movement."""
    a, b = before.weakest()[2], after.weakest()[2]
    s, t = before.summary()['peakMPa'], after.summary()['peakMPa']
    m, n = before.summary()['displacementMm'], after.summary()['displacementMm']
    stress = max(abs(b - a) / max(b, 1e-300), abs(t - s) / max(t, 1e-300))
    return float(100 * stress), float(100 * abs(n - m) / max(n, 1e-300))


def _next_seconds(levels):
    """The expected time of the next finer mesh: the last mesh's time, grown as much as the last step grew it and
    at least doubled, since a finer mesh holds about twice the elements."""
    last = levels[-1].wall
    grew = last / levels[-2].wall if len(levels) >= 2 and levels[-2].wall > 0 else 0.
    return last * max(2., grew)


class Level:
    """One meshed and solved study."""

    def __init__(self, study, bonded, problem, supports, u, reaction, rhs, applied, seconds):
        self.study, self.bonded, self.problem, self.supports = study, bonded, problem, supports
        self.u, self.reaction, self.rhs, self.applied, self.seconds = u, reaction, rhs, applied, seconds
        self.wall = seconds          # with its results worked out too, once Study._timed made it
        self._stress = self._parts = None

    def displacement(self):
        return np.linalg.norm(self.problem.displacement(self.u), axis=1)

    def mean_displacement(self, facets):
        """Area-mean displacement vector over facets."""
        basis = self.problem.surface(facets)
        values = basis.interpolate(self.u).value
        return (values * basis.dx[None]).sum(axis=(1, 2)) / basis.dx.sum()

    def balance(self):
        """Force and moment the reactions and the loads leave over, against the loads' own size."""
        xyz = self.problem.node_xyz
        about = xyz.mean(axis=0)
        reaction_force, reaction_moment = self.problem.resultant(self.reaction, about)
        _, load_moment = self.problem.resultant(self.rhs, about)
        scale = np.linalg.norm(self.rhs[self.problem.node_dofs], axis=1).sum()
        length = np.linalg.norm(np.ptp(xyz, axis=0))
        force_left = np.linalg.norm(reaction_force + self.stated)
        moment_left = np.linalg.norm(reaction_moment + load_moment)
        return dict(appliedN=self.stated.tolist(), reactionN=reaction_force.tolist(), forceLeftN=float(force_left),
                    momentLeftNmm=float(moment_left), loadSizeN=float(scale), tolerance=BALANCE,
                    balanced=bool(force_left <= BALANCE * scale and moment_left <= BALANCE * scale * length))

    def check_balance(self):
        b = self.balance()
        if not b['balanced']:
            raise ValueError(f"The reactions do not balance the loads: {b['forceLeftN']:.3g} N and {b['momentLeftNmm']:.3g} N mm left over "
                             f"for {b['loadSizeN']:.3g} N of load (allowed {BALANCE:g} of it). The result is refused.")

    def stress(self):
        """Per part: its vertices, their averaged von Mises stress, and the highest corner value of any element."""
        if self._stress is None:
            corner = self.problem.corner_stress(self.u)
            corner_vm = fem.von_mises(corner.transpose(2, 3, 0, 1))
            out = []
            for i, (vertices, tensor) in enumerate(self.problem.nodal_stress(self.u, corner)):
                out.append((vertices, fem.von_mises(tensor), float(corner_vm[self.bonded.part == i].max())))
            self._stress = out
        return self._stress

    def parts(self):
        """The result of each part: highest stress, where, factor of safety, largest movement."""
        if self._parts is None:
            self._parts = self._part_rows()
        return self._parts

    def _part_rows(self):
        held = np.unique(self.supports.along_nodes)
        near = cKDTree(self.problem.node_xyz[held]) if len(held) else None
        movement = self.displacement()
        rows = []
        for i, (part, (vertices, vm, corner_peak)) in enumerate(zip(self.study.parts, self.stress())):
            k = int(np.argmax(vm))
            peak = float(vm[k])
            size = self.sizes[part.key]
            away = None
            if near is not None:
                distance = near.query(self.problem.node_xyz[vertices])[0]
                far = distance > 2 * size
                away = float(vm[far].max()) if far.any() else None
            nodes = self.problem.part_nodes[i]
            m = nodes[int(np.argmax(movement[nodes]))]
            rows.append(dict(part=part.key, material=(part.material or {}).get('name'), yieldMPa=part.yield_mpa,
                             peakMPa=peak, peakPointMm=self.problem.node_xyz[vertices[k]].tolist(),
                             peakAtSupport=bool(np.isin(vertices[k], held)), peakAwayFromSupportsMPa=away,
                             elementPeakMPa=corner_peak, displacementMm=float(movement[m]),
                             displacementPointMm=self.problem.node_xyz[m].tolist(),
                             safetyFactor=(part.yield_mpa / peak if part.yield_mpa and peak > 0 else None)))
        return rows

    def weakest(self):
        """(part id, factor of safety, highest stress over yield): the part closest to yielding."""
        best = None
        for row, part in zip(self.parts(), self.study.parts):
            ratio = row['peakMPa'] / part.yield_mpa if part.yield_mpa else row['peakMPa'] / part.modulus
            if best is None or ratio > best[2]:
                best = (row['part'], row['safetyFactor'] if row['safetyFactor'] is not None else math.inf, ratio)
        return best

    def focus(self, moving=True):
        """The parts whose results decide whether the study settled: the weakest (closest to its yield), the most
        stressed and, while the largest movement has not settled, the one that moves most."""
        rows = self.parts()
        chosen = {self.weakest()[0], max(rows, key=lambda r: r['peakMPa'])['part']}
        return chosen | {max(rows, key=lambda r: r['displacementMm'])['part']} if moving else chosen

    def hot_spots(self, per_part=3):
        """Up to three highest-stress spots per part, at least two element sizes apart, for the next finer mesh."""
        out = []
        for i, (part, (vertices, vm, _)) in enumerate(zip(self.study.parts, self.stress())):
            size = self.sizes[part.key]
            chosen = []
            for k in np.argsort(-vm):
                if vm[k] < .5 * vm.max() or len(chosen) == per_part:
                    break
                p = self.problem.node_xyz[vertices[k]]
                if all(np.linalg.norm(p - q) > 2 * size for q in chosen):
                    chosen.append(p)
            out.extend((i, p.tolist()) for p in chosen)
        return out

    def release(self):
        """Keep this mesh's summary and drop its matrices: only the finest mesh's fields are written."""
        self.summary()
        self.problem.K = self.problem.basis = self.supports.T = self._stress = None

    def summary(self):
        if getattr(self, '_summary', None) is None:
            self._summary = self._summarise()
        return self._summary

    def _summarise(self):
        name, fos, ratio = self.weakest()
        return dict(elementSizesMm={k: round(v, 6) for k, v in self.sizes.items()}, refinedAround=len(self.refine),
                    tetrahedra=int(self.problem.mesh.t.shape[1]), degreesOfFreedom=int(self.problem.size),
                    straightenedElements=int(self.bonded.straightened), seconds=round(self.seconds, 3),
                    weakestPart=name, peakMPa=max(r['peakMPa'] for r in self.parts()),
                    displacementMm=float(self.displacement().max()), safetyFactor=None if math.isinf(fos) else fos,
                    solver=self.supports.solver)


class Outcome:
    """The finest mesh's result with the history of the meshes before it."""

    def __init__(self, study, levels, stopped, rules):
        self.study, self.levels, self.stopped, self.rules = study, levels, stopped, rules
        self.level = levels[-1]
        if len(levels) >= 2:
            self.peak_moved, self.movement_moved = _changes(levels[-2], levels[-1])
        else:
            self.peak_moved = self.movement_moved = math.inf
        self.settled = (len(levels) >= 2 and self.peak_moved <= rules['peakChangePercent']
                        and self.movement_moved <= rules['movementChangePercent'])


# ---------------------------------------------------------------- the study form, its record and its files
FORM = 'stress-study 1'
FORM_KEYS = {'revision', 'name', 'parts', 'supports', 'loads', 'bondToleranceMm', 'meshSizeMm', 'convergence'}
PART_KEYS = {'material', 'meshSizeMm'}
SUPPORT_KEYS = {'type', 'faces', 'basis'}
LOAD_KEYS = {'force': {'type', 'faces', 'forceN', 'frame'}, 'pressure': {'type', 'faces', 'pressureMPa'},
             'gravity': {'type', 'g'}, 'acceleration': {'type', 'g'}}
CONVERGENCE = {'peakChangePercent': (PEAK_CHANGE, .1, 50.), 'movementChangePercent': (MOVEMENT_CHANGE, .1, 50.),
               'refineBelowSafetyFactor': (REFINE_BELOW, 0., 100.), 'maxMeshes': (MAX_LEVELS, 2, 5)}
ASSUMPTIONS = [
    'Linear elastic materials and small movements: stress grows in proportion to the load; nothing yields, buckles or slides.',
    'Parts that touch are bonded: glued over every shared face, with gaps and overlaps up to the bond tolerance closed. '
    'Screws, preload, friction and joints that can open are not modelled.',
    'A fixed support holds every point of its faces in every direction; a roller holds them only across the face. Real supports '
    'give a little, so the stress right at the edge of a held face reads high.',
    'A force is spread evenly over its faces, a pressure acts square to its faces, and weight and acceleration act on the mass of every part.',
    'Stress is von Mises stress, averaged at the mesh corners within each part; the factor of safety is the part\'s minimum yield '
    'over its highest stress.',
    'A sharp inside corner has no finite stress in this model: its stress rises with every finer mesh, which the convergence '
    'result shows as not settled.',
]


def _positive(value, label, high):
    if type(value) not in (int, float) or not math.isfinite(value) or not 0 < value <= high:
        raise ValueError(f'{label} must be a positive number up to {high:g}.')
    return float(value)


def _vector(value, label, high):
    if (not isinstance(value, list) or len(value) != 3 or any(type(x) not in (int, float) or not math.isfinite(x) for x in value)
            or not any(value) or max(abs(x) for x in value) > high):
        raise ValueError(f'{label} needs three finite numbers, not all zero, each at most {high:g}.')
    return [float(x) for x in value]


def _text(value, limit, label):
    if not isinstance(value, str) or not 0 < len(value.strip()) <= limit:
        raise ValueError(f'Enter {label} (up to {limit} characters).')
    return value.strip()


def _known(obj, allowed, what):
    if not isinstance(obj, dict):
        raise ValueError(f'{what} must be an object.')
    extra = set(obj) - allowed
    if extra:
        raise ValueError(f'Unknown {what} keys: ' + ', '.join(sorted(extra)) + '. Supported: ' + ', '.join(sorted(allowed)) + '.')


def parse(data):
    """The study as saved: every key checked, materials resolved to numbers, defaults written out."""
    _known(data, FORM_KEYS, 'stress study')
    if type(data.get('revision')) is not int or data['revision'] <= 0:
        raise ValueError('Choose a saved CAD revision.')
    out = dict(form=FORM, revision=data['revision'], name=_text(data.get('name'), 80, 'the study name'))
    parts = data.get('parts')
    if not isinstance(parts, dict) or not 1 <= len(parts) <= 40:
        raise ValueError('parts names 1 to 40 components, each with its material: {"<component id>": {"material": "6061-T6"}}.')
    out['parts'] = {}
    for key, spec in parts.items():
        _known(spec, PART_KEYS, f'parts.{key}')
        if 'material' not in spec:
            raise ValueError(f'Give part {key} a material: one of ' + ', '.join(materials.LIBRARY) + ', or an object with its numbers and source.')
        row = dict(material=materials.material(spec['material']))
        if 'meshSizeMm' in spec:
            row['meshSizeMm'] = _positive(spec['meshSizeMm'], 'meshSizeMm', 1000.)
        out['parts'][key] = row
    names = set(out['parts'])
    supports = data.get('supports')
    if not isinstance(supports, list) or not 1 <= len(supports) <= 20:
        raise ValueError('supports lists 1 to 20 supports: {"type": "fixed" or "roller", "faces": [...], "basis": "what really holds it"}.')
    out['supports'] = []
    for s in supports:
        _known(s, SUPPORT_KEYS, 'support')
        if s.get('type') not in SUPPORT_TYPES:
            raise ValueError('A support type is fixed (held in every direction) or roller (held only across its faces).')
        out['supports'].append(dict(type=s['type'], faces=_selectors(s.get('faces'), names),
                                    basis=_text(s.get('basis'), 300, 'the basis: what physically holds these faces')))
    loads = data.get('loads')
    if not isinstance(loads, list) or not 1 <= len(loads) <= 30:
        raise ValueError('loads lists 1 to 30 loads: force (forceN over faces), pressure (pressureMPa on faces), gravity or acceleration (g).')
    out['loads'] = []
    for load in loads:
        if not isinstance(load, dict) or load.get('type') not in LOAD_TYPES:
            raise ValueError('A load type is force, pressure, gravity or acceleration.')
        _known(load, LOAD_KEYS[load['type']], load['type'] + ' load')
        row = dict(type=load['type'])
        if load['type'] == 'force':
            row.update(faces=_selectors(load.get('faces'), names), forceN=_vector(load.get('forceN'), 'forceN', 1e9),
                       frame=load.get('frame', 'assembly'))
            if row['frame'] not in ('assembly', 'part'):
                raise ValueError('A force frame is assembly (the default) or part (the axes of the one part its faces are on).')
            if row['frame'] == 'part' and len({f['part'] for f in row['faces']}) != 1:
                raise ValueError('A force in part axes must act on faces of one part.')
        elif load['type'] == 'pressure':
            p = load.get('pressureMPa')
            if type(p) not in (int, float) or not math.isfinite(p) or not 0 < abs(p) <= 10000:
                raise ValueError('pressureMPa is a nonzero number (positive pushes into the faces).')
            row.update(faces=_selectors(load.get('faces'), names), pressureMPa=float(p))
        else:
            row['g'] = _vector(load.get('g'), 'g (in standard gravities, 9.80665 m/s2)', 1000.)
        out['loads'].append(row)
    out['bondToleranceMm'] = _positive(data['bondToleranceMm'], 'bondToleranceMm', .5) if 'bondToleranceMm' in data else .01
    if 'meshSizeMm' in data:
        out['meshSizeMm'] = _positive(data['meshSizeMm'], 'meshSizeMm', 1000.)
    rules = data.get('convergence', {})
    _known(rules, set(CONVERGENCE), 'convergence')
    out['convergence'] = {}
    for key, (default, low, high) in CONVERGENCE.items():
        value = rules.get(key, default)
        if type(value) not in (int, float) or not math.isfinite(value) or not low <= value <= high or (key == 'maxMeshes' and type(value) is not int):
            raise ValueError(f'convergence.{key} must be between {low:g} and {high:g}.')
        out['convergence'][key] = value
    return out


def _selectors(value, names):
    if not isinstance(value, list) or not 1 <= len(value) <= 50:
        raise ValueError('faces lists 1 to 50 face selectors: {"part": "<id>", "face": 3}, {"part": "<id>", "side": "+Z"} or a query.')
    return [faces.checked(s, names) for s in value]


def _write(path, content):
    import os
    import tempfile
    import json
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False) as t:
        json.dump(content, t, separators=(',', ':'), allow_nan=False)
        temp = t.name
    os.replace(temp, path)


def _code_version():
    import hashlib
    from pathlib import Path
    here = Path(__file__).with_name
    return hashlib.sha256(b''.join(here(name).read_bytes() for name in
                                   ('stress_study.py', 'stress_mesh.py', 'stress_fem.py', 'stress_faces.py', 'stress_materials.py'))).hexdigest()


def _components(db, pid, revision, keys):
    """(revision id, document, {part id: (local solid, 4x4 placement)}) for the study's parts."""
    import cad_history as cad
    from feature_cad import make
    rid, doc = cad.rev(db, pid, revision)
    for key in keys:
        cad.identifier(key)
        part = doc['parts'].get(key)
        if not part or not part.get('tip'):
            raise ValueError(f'Component {key} needs a native solid in revision {rid}.')
    resolved = cad.resolve(doc['parts'], list(keys))
    return rid, doc, {k: (make(dict(resolved[k], frame=cad.IDENTITY), part=k), np.array(resolved[k]['frame'], dtype=float)) for k in keys}


@kernel_log.watched('stress study', project='pid', revision='data.revision')
def face_listing(db, pid, data):
    """Every face of the named parts: what the agent picks faces from."""
    _known(data, {'revision', 'listFaces'}, 'face listing')
    if type(data.get('revision')) is not int or data['revision'] <= 0:
        raise ValueError('Choose a saved CAD revision.')
    keys = data['listFaces']
    if not isinstance(keys, list) or not 1 <= len(keys) <= 40 or len(set(keys)) != len(keys):
        raise ValueError('listFaces names 1 to 40 component ids.')
    rid, _, solids = _components(db, pid, data['revision'], keys)
    parts = {}
    for key, (shape, frame) in solids.items():
        rows = faces.table(shape)
        for row in rows:
            row['worldCentreMm'] = [round(float(x), 6) for x in frame[:3, :3] @ row['centreMm'] + frame[:3, 3]]
        parts[key] = dict(faces=rows, placement=frame.round(9).tolist())
    # No summary line: the listing's task in Activity keeps its title as its result, as reading a component does.
    return dict(revision=rid, coordinates='Face positions, normals and axes are in each part\'s own coordinates; worldCentreMm is in the assembly.',
                parts=parts, faceCount=sum(len(p['faces']) for p in parts.values()))


@kernel_log.watched('stress study', project='pid', revision='data.revision')
def project_study(db, pid, data):
    """Run a stress study of a project's saved revision; cached by its definition and this code."""
    import hashlib
    import cad_history as cad
    import projects
    from project_studies import folder
    definition = parse(data)
    rid, doc, solids = _components(db, pid, definition['revision'], definition['parts'])
    definition['revision'] = rid
    meshes = {k: doc['parts'][k]['mesh'] for k in definition['parts']}
    ident = hashlib.sha256(cad.encode([pid, definition, meshes, _code_version()])).hexdigest()
    dest = folder(pid, rid) / ident
    dest.mkdir(parents=True, exist_ok=True)
    result_file = dest / 'result.json'
    with projects.guide_lock(result_file):
        if result_file.is_file():
            import json
            return json.loads(result_file.read_bytes())
        parts = [Part.made_of(k, solids[k][0], solids[k][1], spec['material'], spec.get('meshSizeMm') or definition.get('meshSizeMm'))
                 for k, spec in definition['parts'].items()]
        loads = []
        for load in definition['loads']:
            row = dict(load)
            if load['type'] == 'force' and load['frame'] == 'part':
                frame = solids[load['faces'][0]['part']][1]
                row.update(forceN=(frame[:3, :3] @ np.asarray(load['forceN'])).tolist(), frame='assembly', partAxesForceN=load['forceN'])
            loads.append(row)
        study = Study(parts, [dict(s) for s in definition['supports']], loads, tolerance=definition['bondToleranceMm'])
        rules = definition['convergence']
        outcome = study.run(peak_change=rules['peakChangePercent'], movement_change=rules['movementChangePercent'],
                            refine_below=rules['refineBelowSafetyFactor'], max_levels=rules['maxMeshes'])
        record, result, field = _outputs(pid, rid, ident, definition, meshes, study, outcome)
        _write(dest / 'study.json', record)
        _write(dest / 'field.json', field)
        _write(result_file, result)
        return result


def _matched(row):
    return {k: row[k] for k in ('part', 'face', 'surface', 'exposedAreaMm2', 'worldCentreMm') if k in row}


def _faces_text(picked, keys):
    out = []
    for i, numbers, _ in picked:
        out.append(f'{keys[i]} face{"s" if len(numbers) > 1 else ""} ' + ', '.join(map(str, numbers)))
    return '; '.join(out)


def _outputs(pid, rid, ident, definition, meshes, study, outcome):
    """The study record (what was loaded, held and assumed, and what came out), the page's summary and its stress field."""
    import gmsh
    import pyamg
    import scipy
    import skfem
    level = outcome.level
    rows = level.parts()
    weakest, fos, _ = level.weakest()
    head = next(r for r in rows if r['part'] == weakest)
    # The highest stress is the highest of every part, wherever it is, as it always meant; the weakest part (closest
    # to its yield) can be a less stressed one of a weaker material, and its own peak stays beside its safety factor.
    top = max(rows, key=lambda r: r['peakMPa'])
    primary = next(p for p in study.parts if p.key == weakest)
    balance = level.balance()
    reactions = level.supports.reactions(level.reaction, np.zeros(3))
    supports = []
    for i, s in enumerate(study.supports):
        force, moment = reactions[i] if i < len(reactions) else (np.zeros(3), np.zeros(3))
        supports.append(dict(type=s['type'], basis=s['basis'], faces=s['matched'],
                             reactionN=force.tolist(), reactionMomentNmm=moment.tolist()))
    loads = []
    for load, nodal in zip(study.loads, level.applied):
        force, moment = level.problem.resultant(nodal, np.zeros(3))
        row = {k: v for k, v in load.items() if k in ('type', 'forceN', 'pressureMPa', 'g', 'frame', 'partAxesForceN')}
        if 'matched' in load:
            row['faces'] = load['matched']
            row['areaMm2'] = float(sum(f['exposedAreaMm2'] for f in load['matched']))
        row.update(resultantN=force.tolist(), momentNmm=moment.tolist())
        loads.append(row)

    def centre(rows):
        area = sum(r['exposedAreaMm2'] for r in rows)
        return (sum(np.asarray(r['worldCentreMm']) * r['exposedAreaMm2'] for r in rows) / area).tolist() if area else None

    held_rows = [f for s in supports for f in s['faces']]
    load_rows = [f for l in loads for f in l.get('faces', [])]
    if load_rows:
        load_point = centre(load_rows)
    else:
        volumes = [(p.shape.Volume(), p.frame[:3, :3] @ np.asarray(p.shape.Center().toTuple()) + p.frame[:3, 3]) for p in study.parts]
        load_point = (sum(v * c for v, c in volumes) / sum(v for v, _ in volumes)).tolist()
    rings = lambda picked: [ring for i, numbers, _ in picked for ring in faces.outline(study.parts[i].shape, numbers, study.parts[i].frame)]
    first_force = next((l for l in study.loads if l['type'] == 'force'), None)
    mean_along = None
    if first_force is not None:
        direction = np.asarray(first_force['forceN']) / np.linalg.norm(first_force['forceN'])
        mean_along = float(level.mean_displacement(first_force['facets']) @ direction)
    software = dict(gmsh=gmsh.__version__, scikitFem=skfem.__version__, scipy=scipy.__version__, pyamg=pyamg.__version__)
    convergence = dict(definition['convergence'], settled=outcome.settled, stopped=outcome.stopped,
                       peakMovedPercent=None if math.isinf(outcome.peak_moved) else outcome.peak_moved,
                       movementMovedPercent=None if math.isinf(outcome.movement_moved) else outcome.movement_moved)
    meshes_run = [l.summary() for l in outcome.levels]
    record = dict(form=FORM, project=pid, revision=rid, id=ident, name=definition['name'], definition=definition,
                  units=dict(length='mm', force='N', stress='MPa', density='kg/m3', acceleration='g = 9.80665 m/s2'),
                  parts=[dict(part=p.key, mesh=meshes[p.key], material=p.material, volumeMm3=p.shape.Volume(),
                              elementSizeMm=level.sizes[p.key]) for p in study.parts],
                  bondToleranceMm=definition['bondToleranceMm'], bonds=level.bonded.bonds, supports=supports, loads=loads,
                  elements='Curved 10-node tetrahedra (quadratic displacement), mid-edge nodes on the CAD surfaces',
                  meshes=meshes_run, convergence=convergence, balance=balance,
                  results=dict(parts=rows, weakestPart=weakest, safetyFactor=None if math.isinf(fos) else fos, weakestPeakMPa=head['peakMPa'],
                               peakMPa=top['peakMPa'], peakPart=top['part'], displacementMm=float(level.displacement().max())),
                  assumptions=ASSUMPTIONS, software=software)
    count = len(study.parts)
    result = dict(project=pid, revision=rid, id=ident, form=FORM, name=definition['name'], part=weakest, mesh=meshes[weakest],
                  partMeshes=meshes, scope=('Single component' if count == 1 else f'{count} bonded parts') + ' · linear static',
                  fixedFace='; '.join(f"{s['type']}: {_faces_text(s['picked'], study.keys)}" for s in study.supports),
                  loadedFace='; '.join(_faces_text(l['picked'], study.keys) if 'picked' in l else ('weight' if l['type'] == 'gravity' else 'acceleration')
                                       for l in study.loads),
                  modulusMPa=primary.modulus, poisson=primary.poisson, materialSource=primary.material['source'],
                  supportBasis='; '.join(s['basis'] for s in study.supports)[:500],
                  forceN=level.stated.tolist(), reactionN=balance['reactionN'], peakMPa=top['peakMPa'],
                  peakPointMm=top['peakPointMm'], peakPart=top['part'], displacementMm=float(level.displacement().max()),
                  meanLoadedAlongForceMm=mean_along, section=None,
                  stressChange=None if math.isinf(outcome.peak_moved) else outcome.peak_moved / 100,
                  displacementChange=None if math.isinf(outcome.movement_moved) else outcome.movement_moved / 100,
                  converged=outcome.settled, stopped=outcome.stopped,
                  supportPointMm=centre(held_rows), loadPointMm=load_point,
                  supportRingsMm=[r for s in study.supports for r in rings(s['picked'])],
                  loadRingsMm=[r for l in study.loads if 'picked' in l for r in rings(l['picked'])],
                  parts=rows, weakestPart=weakest, safetyFactor=None if math.isinf(fos) else fos, weakestPeakMPa=head['peakMPa'],
                  # What each face selection matched, so the agent can confirm it held and loaded the faces it meant.
                  matched=[dict(what=f"{s['type']} support", faces=[_matched(f) for f in s['faces']], reactionN=s['reactionN']) for s in supports] +
                          [dict(what=f"{l['type']} load", faces=[_matched(f) for f in l['faces']], resultantN=l['resultantN']) for l in loads if 'faces' in l],
                  meshes=meshes_run, balanced=balance['balanced'], record='study.json',
                  fieldMethod='Von Mises stress averaged at mesh corners within each part; the peak is the highest of those values.')
    return record, result, _field(level, pid, rid, weakest, ident, top['peakMPa'])


def _field(level, pid, rid, part, ident, peak):
    """The outside surface of every part with its own corner stress, in assembly coordinates, for the page. Its top
    (maxMPa) is the study's served highest stress, which can sit inside a bond, off the outside surface."""
    mesh = level.problem.mesh
    corners = mesh.p[:, :mesh.t.max() + 1].T
    outside = mesh.boundary_facets()
    owner = mesh.f2t[0, outside]
    vertices, triangles, values, offset = [], [], [], 0
    for i, (stress_vertices, vm, _) in enumerate(level.stress()):
        mine = outside[level.bonded.part[owner] == i]
        if not len(mine):
            continue
        tri = mesh.facets[:, mine].T.copy()
        surface = corners[tri]
        inward = corners[mesh.t[:, mesh.f2t[0, mine]].T].mean(axis=1) - surface.mean(axis=1)
        normals = np.cross(surface[:, 1] - surface[:, 0], surface[:, 2] - surface[:, 0])
        reverse = np.einsum('ij,ij->i', normals, inward) > 0
        tri[reverse] = tri[reverse][:, [0, 2, 1]]
        used, local = np.unique(tri, return_inverse=True)
        vertices.append(corners[used])
        values.append(vm[np.searchsorted(stress_vertices, used)])
        triangles.append(local.reshape(-1, 3) + offset)
        offset += len(used)
    values = np.concatenate(values)
    return dict(project=pid, revision=rid, part=part, id=ident, verticesMm=np.vstack(vertices).round(7).tolist(),
                triangles=np.vstack(triangles).tolist(), vonMisesMPa=values.tolist(), maxMPa=float(peak))


if __name__ == '__main__':
    # The CAD worker for the study form and its face listing (project_chat's static_study). The single-component
    # form keeps its own worker, native_stress.py, whose code is part of its saved studies' ids.
    import json
    import sys
    import projects
    request = json.load(sys.stdin)
    with projects.database() as db:
        answer = face_listing(db, sys.argv[1], request) if isinstance(request, dict) and 'listFaces' in request else project_study(db, sys.argv[1], request)
    print(json.dumps(answer, allow_nan=False))
