"""voxel.py - the occupancy grid every placement and route is decided on.

A Grid is a block of cubic cells (edge h mm). A part marks every cell whose centre lies inside it and every cell
its surface passes through, so the part lies entirely inside its marked cells: a free cell centre is at least
(distance to the nearest marked centre - 0.87 h) from any part. Box queries use 3-D prefix sums (O(1) each)."""
import numpy as np
from numba import njit


class Grid:
    def __init__(self, lo, hi, h):
        self.h = float(h)
        self.lo = np.asarray(lo, float)
        self.n = tuple(int(v) for v in np.maximum(1, np.ceil((np.asarray(hi, float) - self.lo) / self.h - 1e-9)))
        self.hi = self.lo + np.asarray(self.n) * self.h
        self.shape = self.n

    def center(self, ijk):
        return self.lo + (np.asarray(ijk, float) + 0.5) * self.h

    def cell(self, p):
        return np.floor((np.asarray(p, float) - self.lo) / self.h).astype(int)

    def inside_range(self, a, b):
        """half-open cell ranges (i0, i1) of the cells whose centres lie in the closed box [a, b] (clipped to the grid)"""
        i0 = np.ceil((np.asarray(a, float) - self.lo) / self.h - 0.5 - 1e-9).astype(int)
        i1 = np.floor((np.asarray(b, float) - self.lo) / self.h - 0.5 + 1e-9).astype(int) + 1
        n = np.asarray(self.n)
        return np.clip(i0, 0, n), np.clip(i1, 0, n)

    def touch_range(self, a, b):
        """half-open cell ranges of every cell that the closed box [a, b] touches (clipped)"""
        i0 = np.floor((np.asarray(a, float) - self.lo) / self.h).astype(int)
        i1 = np.floor((np.asarray(b, float) - self.lo) / self.h).astype(int) + 1
        n = np.asarray(self.n)
        return np.clip(i0, 0, n), np.clip(i1, 0, n)


@njit(cache=True)
def _mark_triangles(tri, lo, h, nx, ny, nz, out):
    """every cell a triangle passes through (sampled at h/3 along its two shorter edges and its long edge)"""
    s = h / 3.0
    for t in range(tri.shape[0]):
        a = tri[t, 0]; b = tri[t, 1]; c = tri[t, 2]
        lab = np.sqrt(((b - a) ** 2).sum()); lbc = np.sqrt(((c - b) ** 2).sum()); lca = np.sqrt(((a - c) ** 2).sum())
        # apex = the vertex opposite the longest edge: the two edges from it are the shorter ones
        if lbc >= lab and lbc >= lca:
            p0 = a; e1 = b - a; e2 = c - a
        elif lca >= lab and lca >= lbc:
            p0 = b; e1 = c - b; e2 = a - b
        else:
            p0 = c; e1 = a - c; e2 = b - c
        n1 = int(np.ceil(np.sqrt((e1 ** 2).sum()) / s)) + 1
        n2 = int(np.ceil(np.sqrt((e2 ** 2).sum()) / s)) + 1
        # each sample is moved a hair into the solid (against the face's outward normal), so a face lying exactly on a cell boundary
        # marks the cell the material is in, not the empty one beside it
        nx_ = (b[1] - a[1]) * (c[2] - a[2]) - (b[2] - a[2]) * (c[1] - a[1])
        ny_ = (b[2] - a[2]) * (c[0] - a[0]) - (b[0] - a[0]) * (c[2] - a[2])
        nz_ = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        nn = np.sqrt(nx_ * nx_ + ny_ * ny_ + nz_ * nz_)
        cx_ = (a[0] + b[0] + c[0]) / 3.0; cy_ = (a[1] + b[1] + c[1]) / 3.0; cz_ = (a[2] + b[2] + c[2]) / 3.0
        if nn > 0:
            ox = -1e-5 * nx_ / nn; oy = -1e-5 * ny_ / nn; oz = -1e-5 * nz_ / nn
        else:
            ox = 0.0; oy = 0.0; oz = 0.0
        for i in range(n1 + 1):
            u = i / n1
            for j in range(n2 + 1):
                v = j / n2
                if u + v > 1.0 + 1e-12:
                    # project onto the far edge so it is covered too
                    w = u + v; uu = u / w; vv = v / w
                else:
                    uu = u; vv = v
                # (and a hair towards the triangle's middle, so its edges do not mark the cell past them either)
                x = p0[0] + uu * e1[0] + vv * e2[0]; y = p0[1] + uu * e1[1] + vv * e2[1]; z = p0[2] + uu * e1[2] + vv * e2[2]
                x += (cx_ - x) * 1e-6 + ox; y += (cy_ - y) * 1e-6 + oy; z += (cz_ - z) * 1e-6 + oz
                ix = int(np.floor((x - lo[0]) / h)); iy = int(np.floor((y - lo[1]) / h)); iz = int(np.floor((z - lo[2]) / h))
                if 0 <= ix < nx and 0 <= iy < ny and 0 <= iz < nz:
                    out[ix, iy, iz] = True


def _stencil(V, F, lo_c, h, n):
    """cells whose centres are inside the closed mesh (VTK scan conversion), on a sub-grid whose first centre is lo_c"""
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray, vtk_to_numpy
    pts = vtk.vtkPoints(); pts.SetData(numpy_to_vtk(np.ascontiguousarray(V, dtype=np.float64), deep=True))
    ids = np.column_stack((np.full(len(F), 3), F)).astype(np.int64)
    cells = vtk.vtkCellArray(); cells.SetCells(len(F), numpy_to_vtkIdTypeArray(np.ascontiguousarray(ids.ravel()), deep=True))
    pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetPolys(cells)
    st = vtk.vtkPolyDataToImageStencil(); st.SetInputData(pd); st.SetOutputSpacing(h, h, h); st.SetOutputOrigin(*lo_c)
    st.SetOutputWholeExtent(0, n[0] - 1, 0, n[1] - 1, 0, n[2] - 1)
    im = vtk.vtkImageStencilToImage(); im.SetInputConnection(st.GetOutputPort()); im.SetInsideValue(1); im.SetOutsideValue(0)
    im.SetOutputScalarTypeToUnsignedChar(); im.Update()
    return vtk_to_numpy(im.GetOutput().GetPointData().GetScalars()).reshape(tuple(n), order='F').astype(bool)


def voxelize(grid, V, F, out=None):
    """mark a closed triangle mesh (V: (n,3) float, F: (m,3) int) on the grid; returns the full-grid bool array (or ORs into out)"""
    if out is None:
        out = np.zeros(grid.n, bool)
    V = np.asarray(V, float); F = np.asarray(F, np.int64)
    if len(F) == 0:
        return out
    i0, i1 = grid.touch_range(V.min(0) - grid.h, V.max(0) + grid.h)
    n = tuple(int(v) for v in (i1 - i0))
    if min(n) <= 0:
        return out
    sub = np.zeros(n, bool)
    lo_sub = grid.lo + i0 * grid.h
    try:
        sub |= _stencil(V, F, lo_sub + 0.5 * grid.h, grid.h, n)
    except Exception:
        pass                                                        # (an open mesh: its surface cells still count)
    tri = V[F].astype(np.float64)
    _mark_triangles(tri, lo_sub, grid.h, n[0], n[1], n[2], sub)
    out[i0[0]:i1[0], i0[1]:i1[1], i0[2]:i1[2]] |= sub
    return out


def mark_box(grid, a, b, out, value=True):
    """mark every cell that the box's interior reaches into (a face lying on a cell boundary does not mark the next cell)"""
    e = 0.5 * grid.h - 1e-6
    i0, i1 = grid.inside_range(np.asarray(a, float) - e, np.asarray(b, float) + e)
    out[i0[0]:i1[0], i0[1]:i1[1], i0[2]:i1[2]] = value
    return out


class BoxCount:
    """how many marked cells have their centre inside a box: O(1) per box (3-D prefix sums)"""
    def __init__(self, grid, occ):
        self.grid = grid
        S = np.zeros(tuple(np.asarray(occ.shape) + 1), np.int32)
        S[1:, 1:, 1:] = occ.astype(np.int32).cumsum(0).cumsum(1).cumsum(2)
        self.S = S

    def count_cells(self, i0, i1):
        i0 = np.atleast_2d(i0); i1 = np.maximum(np.atleast_2d(i1), i0)
        S = self.S; a0, b0, c0 = i0.T; a1, b1, c1 = i1.T
        return (S[a1, b1, c1] - S[a0, b1, c1] - S[a1, b0, c1] - S[a1, b1, c0] + S[a0, b0, c1] + S[a0, b1, c0] + S[a1, b0, c0] - S[a0, b0, c0])

    def count_boxes(self, lo, hi, grow=0.0, touch=True):
        """lo, hi: (N, 3) box corners in mm; touch: count every cell the grown box touches (conservative)"""
        lo = np.atleast_2d(lo) - grow; hi = np.atleast_2d(hi) + grow
        g = self.grid; n = np.asarray(g.n)
        if touch:
            i0 = np.clip(np.floor((lo - g.lo) / g.h).astype(int), 0, n); i1 = np.clip(np.floor((hi - g.lo) / g.h).astype(int) + 1, 0, n)
        else:
            i0 = np.clip(np.ceil((lo - g.lo) / g.h - 0.5).astype(int), 0, n); i1 = np.clip(np.floor((hi - g.lo) / g.h - 0.5).astype(int) + 1, 0, n)
        return self.count_cells(i0, i1)


def edt(free, h):
    """distance (mm) from each cell centre to the nearest marked cell centre (free = ~marked); inf-safe"""
    from scipy.ndimage import distance_transform_edt
    if free.all():
        return np.full(free.shape, 1e6, np.float32)
    return distance_transform_edt(free, sampling=h).astype(np.float32)


@njit(cache=True)
def rasterize_tube(pts, r, lo, h, out, value):
    """mark every cell whose centre lies within r of a densely sampled centre line"""
    nx, ny, nz = out.shape
    rr = r * r
    k = int(np.ceil(r / h)) + 1
    for p in range(pts.shape[0]):
        cx = int(np.floor((pts[p, 0] - lo[0]) / h)); cy = int(np.floor((pts[p, 1] - lo[1]) / h)); cz = int(np.floor((pts[p, 2] - lo[2]) / h))
        for i in range(cx - k, cx + k + 1):
            if i < 0 or i >= nx:
                continue
            x = lo[0] + (i + 0.5) * h - pts[p, 0]
            for j in range(cy - k, cy + k + 1):
                if j < 0 or j >= ny:
                    continue
                y = lo[1] + (j + 0.5) * h - pts[p, 1]
                for m in range(cz - k, cz + k + 1):
                    if m < 0 or m >= nz:
                        continue
                    z = lo[2] + (m + 0.5) * h - pts[p, 2]
                    if x * x + y * y + z * z <= rr:
                        out[i, j, m] = value


def sample_field(field, grid, pts):
    """nearest-cell values of a grid field at points (outside the grid: 0)"""
    pts = np.atleast_2d(pts)
    idx = np.floor((pts - grid.lo) / grid.h).astype(int)
    n = np.asarray(grid.n)
    ok = np.all((idx >= 0) & (idx < n), axis=1)
    out = np.zeros(len(pts), np.float32)
    if ok.any():
        q = idx[ok]
        out[ok] = field[q[:, 0], q[:, 1], q[:, 2]]
    return out


def sample_trilinear(field, grid, pts):
    """trilinear interpolation between cell centres (clamped at the border)"""
    pts = np.atleast_2d(pts)
    f = (pts - grid.lo) / grid.h - 0.5
    n = np.asarray(grid.n)
    i0 = np.clip(np.floor(f).astype(int), 0, n - 1); i1 = np.clip(i0 + 1, 0, n - 1)
    t = np.clip(f - np.floor(f), 0.0, 1.0)
    out = np.zeros(len(pts))
    for dx in (0, 1):
        ix = i1[:, 0] if dx else i0[:, 0]; wx = t[:, 0] if dx else 1 - t[:, 0]
        for dy in (0, 1):
            iy = i1[:, 1] if dy else i0[:, 1]; wy = t[:, 1] if dy else 1 - t[:, 1]
            for dz in (0, 1):
                iz = i1[:, 2] if dz else i0[:, 2]; wz = t[:, 2] if dz else 1 - t[:, 2]
                out += wx * wy * wz * field[ix, iy, iz]
    return out
