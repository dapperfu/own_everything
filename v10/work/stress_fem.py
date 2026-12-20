"""The linear elastic solve of a stress study (scikit-fem), on the bonded curved mesh stress_mesh makes, each part with its own material.

Problem assembles one stiffness matrix, each element with its own part's modulus and Poisson ratio, and turns the study's
loads into nodal forces. Supports holds the chosen
nodes: a fixed one in all three directions; a roller only along its face's normal, after rotating that node's three unknowns
into the normal and two tangents, so the face can still slide and spread. linear_solve() factors small systems directly and
hands larger ones to conjugate gradients with an algebraic multigrid preconditioner. Units: mm, N, MPa, t/mm3 and mm/s2
(density times acceleration gives N/mm3)."""
import numpy as np
import scipy.sparse as sparse
from scipy.sparse.linalg import spsolve
from skfem import Basis, BilinearForm, ElementTetP2, ElementVector, FacetBasis, LinearForm
from skfem.helpers import ddot, dot, sym_grad, trace

from stress_mesh import CORNERS

ELEMENT = ElementVector(ElementTetP2())
G = 9806.65          # standard gravity, mm/s2
# Up to this many unknowns a sparse direct solve is quick; above it, its memory and time grow too fast
# (about 4 GB and a minute at 140 000), so conjugate gradients with an algebraic multigrid
# preconditioner take over, built on the six rigid motions of the parts.
DIRECT_LIMIT = 40_000
# Relative residual the iterative solve aims for; it is accepted up to ten times this, measured afresh. Rounding
# keeps large stiff systems from going much lower (about 2e-9 on 200 000 unknowns), and a residual of 1e-8 still
# leaves the reactions balanced far inside BALANCE.
CG_TOLERANCE = 1e-9
CG_MAX_ITERATIONS = 3000


@BilinearForm
def _elasticity(u, v, w):
    eu, ev = sym_grad(u), sym_grad(v)
    return 2 * w.mu * ddot(eu, ev) + w.lam * trace(eu) * trace(ev)


def lame(modulus, poisson):
    return modulus * poisson / ((1 + poisson) * (1 - 2 * poisson)), modulus / (2 * (1 + poisson))


class Problem:
    """The stiffness of a bonded mesh with one (modulus, Poisson ratio) per part."""

    def __init__(self, bonded, elastic):
        self.bonded = bonded
        self.mesh = bonded.mesh
        # Four points per element, as the usual 10-node tetrahedron: exact stiffness on straight elements.
        self.basis = Basis(self.mesh, ELEMENT, intorder=2)
        constants = np.array([lame(E, nu) for E, nu in elastic])
        self.lam = constants[bonded.part, 0]
        self.mu = constants[bonded.part, 1]
        points = self.basis.X.shape[1]
        self.K = _elasticity.assemble(self.basis, lam=np.repeat(self.lam[:, None], points, axis=1),
                                      mu=np.repeat(self.mu[:, None], points, axis=1)).tocsr()
        # Every node (corner or mid-edge) owns three consecutive displacement components.
        self.node_dofs = np.hstack([self.basis.nodal_dofs, self.basis.edge_dofs]).T
        self.node_xyz = self.basis.doflocs[:, self.node_dofs[:, 0]].T
        vertices = self.mesh.t.max() + 1
        self.part_nodes = []
        for i in range(len(bonded.keys)):
            inside = bonded.part == i
            self.part_nodes.append(np.concatenate([np.unique(self.mesh.t[:, inside]),
                                                   vertices + np.unique(self.mesh.t2e[:, inside])]))

    @property
    def size(self):
        return self.basis.N

    def solve(self, rhs, held):
        """Displacement for nodal forces rhs with the DOFs in held at zero."""
        free = np.setdiff1d(np.arange(self.size), held)
        u = np.zeros(self.size)
        u[free], self.solver = linear_solve(self.K[free][:, free], rhs[free], self.rigid_modes()[free])
        return u

    def rigid_modes(self):
        """The six rigid motions (three slides, three turns) as columns over all unknowns."""
        x = self.node_xyz - self.node_xyz.mean(axis=0)
        modes = np.zeros((self.size, 6))
        for axis in range(3):
            modes[self.node_dofs[:, axis], axis] = 1
        for k, (a, b) in enumerate(((1, 2), (2, 0), (0, 1))):          # turns about X, Y, Z
            modes[self.node_dofs[:, a], 3 + k] = -x[:, b]
            modes[self.node_dofs[:, b], 3 + k] = x[:, a]
        return modes

    # ---------------------------------------------------------------- where loads and supports act
    def facet_nodes(self, facets):
        """Nodes (corners, then mid-edges) on a set of boundary facets."""
        vertices = self.mesh.t.max() + 1
        return np.concatenate([np.unique(self.mesh.facets[:, facets]), vertices + np.unique(self.mesh.f2e[:, facets])])

    def surface(self, facets):
        return FacetBasis(self.mesh, ELEMENT, facets=facets, intorder=4)

    def area(self, facets):
        return float(self.surface(facets).dx.sum())

    def force(self, facets, total):
        """Nodal forces of a total force spread as an even traction over the facets' area."""
        basis = self.surface(facets)
        traction = np.asarray(total, dtype=float) / basis.dx.sum()

        @LinearForm
        def form(v, w):
            return dot(traction, v)
        return form.assemble(basis)

    def pressure(self, facets, value):
        """Nodal forces of a pressure (MPa) pushing into the faces, against their outward normal."""
        basis = self.surface(facets)

        @LinearForm
        def form(v, w):
            return -value * dot(w.n, v)
        return form.assemble(basis)

    def body(self, density, acceleration):
        """Nodal forces of a body force density * acceleration (t/mm3 per element, mm/s2 vector).

        Order 5 integrates a quadratic shape function times a curved element's cubic volume change exactly."""
        basis = Basis(self.mesh, ELEMENT, intorder=5)
        rho = np.repeat(np.asarray(density, dtype=float)[:, None], basis.X.shape[1], axis=1)
        a = np.asarray(acceleration, dtype=float)

        @LinearForm
        def form(v, w):
            return w.rho * dot(a, v)
        return form.assemble(basis, rho=rho)

    def resultant(self, nodal, about):
        """Total force and its moment about a point of nodal forces (or reactions)."""
        f = nodal[self.node_dofs]
        return f.sum(axis=0), np.cross(self.node_xyz - about, f).sum(axis=0)

    def element_volumes(self):
        """Exact for curved elements: their volume change is cubic."""
        return Basis(self.mesh, ELEMENT.elem, intorder=3).dx.sum(axis=1)

    # ---------------------------------------------------------------- results
    def displacement(self, u):
        """Per node: the displacement vector, mm."""
        return u[self.node_dofs]

    def corner_stress(self, u):
        """Stress tensor at the four corners of every element: (3, 3, elements, 4), MPa."""
        w = np.full(4, 1 / 24)
        at_corners = Basis(self.mesh, ELEMENT, quadrature=(CORNERS, w))
        strain = sym_grad(at_corners.interpolate(u))
        volumetric = np.einsum('ii...->...', strain)
        lam, mu = self.lam[:, None], self.mu[:, None]
        return 2 * mu * strain + (lam * volumetric) * np.eye(3)[:, :, None, None]

    def nodal_stress(self, u, corner=None):
        """Per part, the corner stress averaged over that part's elements at each of its vertices.

        Stress is averaged within a part only: across a bond between two materials it really jumps."""
        stress = self.corner_stress(u) if corner is None else corner
        out = []
        for i in range(len(self.bonded.keys)):
            inside = np.where(self.bonded.part == i)[0]
            corners = self.mesh.t[:, inside]          # 4 x elements
            vertices, slot = np.unique(corners.T.ravel(), return_inverse=True)
            sums = np.zeros((len(vertices), 3, 3))
            values = stress[:, :, inside, :].transpose(2, 3, 0, 1).reshape(-1, 3, 3)
            np.add.at(sums, slot, values)
            counts = np.bincount(slot, minlength=len(vertices))[:, None, None]
            out.append((vertices, sums / counts))
        return out


def _direct(K, b):
    """Sparse direct solve that refuses a singular or inaccurate answer."""
    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter('ignore')
        x = spsolve(K.tocsc(), b)
    scale = np.linalg.norm(b)
    if not np.isfinite(x).all() or (scale and np.linalg.norm(K @ x - b) > 1e-6 * scale):
        raise ValueError('The elastic solve is singular: a part, or a piece joined only along an edge or a point, can still move freely.')
    return x


def linear_solve(K, b, modes, *, direct_limit=None, tolerance=None, max_iterations=None):
    """Solve K x = b; small systems directly, large ones by preconditioned conjugate gradients.

    Returns x and how it was solved. An iterative solve that misses its tolerance is refused, never used."""
    limit = DIRECT_LIMIT if direct_limit is None else direct_limit
    scale = np.linalg.norm(b)
    if K.shape[0] <= limit:
        x = _direct(K, b)
        return x, dict(method='direct', unknowns=int(K.shape[0]),
                       residual=float(np.linalg.norm(K @ x - b) / scale) if scale else 0.)
    import pyamg
    from scipy.sparse.linalg import cg
    tolerance = CG_TOLERANCE if tolerance is None else tolerance
    max_iterations = CG_MAX_ITERATIONS if max_iterations is None else max_iterations
    K = K.tocsr()
    # A sparse LU on the coarsest level: a dense pseudo-inverse there took most of the time on large meshes.
    hierarchy = pyamg.smoothed_aggregation_solver(K, B=modes, max_coarse=500, coarse_solver='splu')
    count = [0]

    def step(_):
        count[0] += 1
    preconditioner = hierarchy.aspreconditioner(cycle='V')
    x, code, restarts = None, 0, 0
    # The residual conjugate gradients update step by step drifts from the true one by rounding; when the true
    # residual is still too large, start again from the answer so far (at most three times).
    while True:
        x, code = cg(K, b, x0=x, rtol=tolerance, maxiter=max(max_iterations - count[0], 1), M=preconditioner, callback=step)
        residual = float(np.linalg.norm(K @ x - b) / scale) if scale else 0.
        if code != 0 or not np.isfinite(x).all() or residual <= 10 * tolerance or restarts == 3:
            break
        restarts += 1
    if code != 0 or not np.isfinite(x).all() or residual > 10 * tolerance:
        raise ValueError(f'The iterative solver did not converge: relative residual {residual:.2e} after {count[0]} iterations '
                         f'(needed {tolerance:.0e}). The result is refused; a part may be nearly free to move.')
    return x, dict(method='iterative', unknowns=int(K.shape[0]), iterations=count[0], restarts=restarts, residual=residual,
                   tolerance=tolerance, preconditioner='smoothed aggregation multigrid on the six rigid motions')


class Supports:
    """Held directions at nodes, from a list of supports: (kind, nodes, normals or None).

    A node on two supports takes both; its reaction is reported with the first support that holds it."""

    def __init__(self, problem, supports):
        self.problem = problem
        count = len(problem.node_dofs)
        fixed = np.zeros(count, dtype=bool)
        normals = {}
        self.owner = np.full(count, -1)
        for i, (kind, nodes, directions) in enumerate(supports):
            nodes = np.asarray(nodes)
            fresh = nodes[self.owner[nodes] < 0]
            self.owner[fresh] = i
            if kind == 'fixed':
                fixed[nodes] = True
            else:
                for node, n in zip(nodes, np.asarray(directions, dtype=float)):
                    normals.setdefault(int(node), []).append(n / np.linalg.norm(n))
        dofs = problem.node_dofs
        fixed_nodes = np.where(fixed)[0]
        held = [dofs[fixed_nodes].ravel()]
        along_nodes = [np.repeat(fixed_nodes, 3)]
        along = [np.tile(np.eye(3), (len(fixed_nodes), 1))]
        blocks = []
        for node, rows in normals.items():
            if fixed[node]:
                continue
            frame, rank = _frame(np.array(rows))
            blocks.append((node, frame))
            held.append(dofs[node][:rank])
            along_nodes.append(np.full(rank, node))
            along.append(frame[:rank])
        self.held = np.sort(np.concatenate(held)).astype(np.int64)
        self.along_nodes = np.concatenate(along_nodes).astype(np.int64)          # each held direction: its node
        self.along = np.vstack(along)                                           # and the direction, assembly axes
        self.T = None
        if blocks:
            n = problem.size
            rows, cols, vals = [np.arange(n)], [np.arange(n)], [np.ones(n)]
            turned = np.zeros(n, dtype=bool)
            for node, frame in blocks:
                d = dofs[node]
                turned[d] = True
                # global = frame.T @ turned: column j of the block is the j-th turned axis
                rows.append(np.repeat(d, 3))
                cols.append(np.tile(d, 3))
                vals.append(frame.T.ravel())
            keep = ~turned
            rows[0], cols[0], vals[0] = rows[0][keep], cols[0][keep], vals[0][keep]
            self.T = sparse.csr_matrix((np.concatenate(vals), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n))

    def free_motions(self, groups):
        """Per group of bonded parts, the rigid motions its supports leave free (empty when it is held)."""
        problem = self.problem
        out = []
        for group in groups:
            nodes = np.unique(np.concatenate([problem.part_nodes[i] for i in group]))
            mine = np.isin(self.along_nodes, nodes)
            if not mine.any():
                out.append((group, ['move in every direction (nothing holds it)']))
                continue
            centre = problem.node_xyz[nodes].mean(axis=0)
            scale = max(np.ptp(problem.node_xyz[nodes], axis=0).max(), 1e-9)
            d = self.along[mine]
            A = np.hstack([d, np.cross((problem.node_xyz[self.along_nodes[mine]] - centre) / scale, d)])
            values, vectors = np.linalg.eigh(A.T @ A)
            free = vectors[:, values < 1e-9 * values.max()]
            out.append((group, [_motion(v) for v in free.T]))
        return [(g, m) for g, m in out if m]

    def solve(self, rhs, **options):
        """Displacement and reactions (nodal, assembly axes) for nodal forces rhs; self.solver says how."""
        K, f = self.problem.K, rhs
        modes = self.problem.rigid_modes()
        if self.T is not None:
            K = (self.T.T @ K @ self.T).tocsr()
            f = self.T.T @ rhs
            modes = self.T.T @ modes
        free = np.setdiff1d(np.arange(self.problem.size), self.held)
        turned = np.zeros(self.problem.size)
        turned[free], self.solver = linear_solve(K[free][:, free], f[free], modes[free], **options)
        reaction = np.zeros(self.problem.size)
        reaction[self.held] = (K @ turned - f)[self.held]
        if self.T is None:
            return turned, reaction
        return self.T @ turned, self.T @ reaction

    def reactions(self, reaction, about):
        """Each support's total reaction force and its moment about a point."""
        f = reaction[self.problem.node_dofs]
        out = []
        for i in range(self.owner.max() + 1):
            mine = self.owner == i
            out.append((f[mine].sum(axis=0), np.cross(self.problem.node_xyz[mine] - about, f[mine]).sum(axis=0)))
        return out


def _frame(normals):
    """Orthonormal rows, the held directions first, and how many are held."""
    _, s, vt = np.linalg.svd(normals)
    rank = int((s > 1e-6 * s[0]).sum())
    if rank == 1:
        n = normals[0] / np.linalg.norm(normals[0])
        helper = np.eye(3)[0] if abs(n[0]) < .9 else np.eye(3)[1]
        t1 = helper - np.dot(helper, n) * n
        t1 /= np.linalg.norm(t1)
        return np.array([n, t1, np.cross(n, t1)]), 1
    if np.linalg.det(vt) < 0:
        vt[-1] *= -1
    return vt, rank


def _motion(v):
    t, w = v[:3], v[3:]
    rotating = np.linalg.norm(w) >= 1e-6
    d = w if rotating else t
    d = d / np.linalg.norm(d)
    d = d * np.sign(d[np.argmax(np.abs(d))])          # one way of writing each direction
    text = '[' + ', '.join(f'{round(x, 2) + 0.:.2f}' for x in d) + ']'
    return ('turn about an axis along ' if rotating else 'slide along ') + text


def von_mises(stress):
    """Von Mises stress of tensors whose last two axes are 3 x 3."""
    deviator = stress - np.trace(stress, axis1=-2, axis2=-1)[..., None, None] * np.eye(3) / 3
    return np.sqrt(1.5 * np.einsum('...ij,...ij->...', deviator, deviator))
