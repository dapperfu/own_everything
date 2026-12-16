"""scene.py - the fixed geometry of a design on its grid: obstacles by clearance class, as cells and as box counters."""
import os
import numpy as np
from . import voxel as VX
from .spec import CLEARANCE


def _mesh_of(o, design):
    m = o.get('mesh')
    if m is None:
        return None
    if isinstance(m, str):
        import trimesh
        t = trimesh.load(design.file(m), force='mesh')
        return np.asarray(t.vertices, float), np.asarray(t.faces, np.int64)
    return np.asarray(m['vertices'], float), np.asarray(m['faces'], np.int64)


class Scene:
    """obstacle cells by class ('hard', 'moving', 'seal', 'soft'); each class has its own clearance (rules.clearance)"""
    def __init__(self, design):
        self.design = design
        self.grid = VX.Grid(design.lo, design.hi, design.h)
        self.occ = {c: np.zeros(self.grid.n, bool) for c in CLEARANCE}          # every obstacle on the grid (for the router)
        self.mesh_occ = {c: np.zeros(self.grid.n, bool) for c in CLEARANCE}     # mesh obstacles only (the placement tests boxes exactly)
        self.ids = {}
        self.boxes = []
        self.box_obs = []
        for o in design.obstacles:
            cls = o.get('clearance', 'hard')
            for d_ in (self.occ, self.mesh_occ):
                d_.setdefault(cls, np.zeros(self.grid.n, bool))
            if 'box' in o:
                a, b = np.asarray(o['box'][0], float), np.asarray(o['box'][1], float)
                VX.mark_box(self.grid, a, b, self.occ[cls])
                self.boxes.append((o['id'], a, b, cls)); self.box_obs.append((o['id'], a, b, cls))
            else:
                V, F = _mesh_of(o, design)
                VX.voxelize(self.grid, V, F, self.mesh_occ[cls])
                self.boxes.append((o['id'], V.min(0), V.max(0), cls))
            self.ids.setdefault(cls, []).append(o['id'])
        for c in self.occ:
            self.occ[c] |= self.mesh_occ[c]
        self.counter = {c: VX.BoxCount(self.grid, a) for c, a in self.mesh_occ.items() if a.any()}
        self.gap = dict(design.rules['clearance'])
        self.part_gap = dict(design.rules['part_clearance'])

    def all_occ(self):
        o = np.zeros(self.grid.n, bool)
        for a in self.occ.values():
            o |= a
        return o

    def hits(self, lo, hi, own_gap=0.0, base=None, classes=None, exact_gap=None, parts=False):
        """how many obstacle cells come within the required gap of each box (lo, hi: (N, 3)); base = (axis, side) of a face to
        leave ungrown and pulled in by one cell (the face that sits on its mounting surface)"""
        lo = np.atleast_2d(lo).astype(float).copy(); hi = np.atleast_2d(hi).astype(float).copy()
        tot = np.zeros(len(lo), np.int64)
        h = self.grid.h
        bl = base if isinstance(base, list) else ([base] if base is not None else [])
        for oid, a_, b_, cls in self.box_obs:                      # exact: box against box
            if classes is not None and cls not in classes:
                continue
            g = max(own_gap, (self.part_gap if parts else self.gap).get(cls, 0.0)) if exact_gap is None else exact_gap
            gapv = np.maximum(a_[None, :] - hi, lo - b_[None, :])
            d = np.sqrt((np.maximum(0.0, gapv) ** 2).sum(1))
            bad = (d < g - 1e-9) | (gapv.max(1) < -1e-9)                  # too close, or overlapping
            for q in bl:                                             # the wall a part sits on lies behind its base face
                k, side = q[0], q[1]; pad = q[2] if len(q) > 2 else 0.0
                face = lo[:, k] - pad if side < 0 else hi[:, k] + pad
                behind = (b_[k] <= face + 1e-6) if side < 0 else (a_[k] >= face - 1e-6)
                bad &= ~behind
            tot += bad.astype(np.int64)
        for cls, cnt in self.counter.items():
            if classes is not None and cls not in classes:
                continue
            g = max(own_gap, (self.part_gap if parts else self.gap).get(cls, 0.0)) if exact_gap is None else exact_gap
            a = lo - g; b = hi + g
            if bl:
                for q in bl:
                    k, side = q[0], q[1]; pad = q[2] if len(q) > 2 else 0.0
                    # the face on the surface: not grown; one cell off the mounting plane (so what stands proud of the plane under a pad
                    # is still seen), except soft layers (tape, VHB, foam), which a part may rest on
                    # (the part's own face grown by the gap, but never closer than one cell to the plane it is mounted on)
                    if side < 0:
                        a[:, k] = lo[:, k] + h if cls == 'soft' else np.maximum(lo[:, k] - g, lo[:, k] - pad + h)
                    else:
                        b[:, k] = hi[:, k] - h if cls == 'soft' else np.minimum(hi[:, k] + g, hi[:, k] + pad - h)
            tot += cnt.count_boxes(a, b, grow=0.0, touch=False)
        return tot
