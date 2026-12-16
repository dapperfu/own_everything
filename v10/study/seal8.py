"""seal8.py — is the battery box's rubber seal squeezed all the way round? (4 Dec 2026, after the review of the sheet-metal rework: leaks8 floods in 0.5 mm cells, so it
cannot see a gap under about 1.1 mm, and it counts the drawn seal as sealing wherever the seal is drawn, pressed or not.)

The seal (cad8_belly.seal_shape) is a closed strip of P-profile on the pan, drawn squeezed. Its hollow bulb, on the outer side of the strip, does the sealing: the box's walls press it
onto the pan. Round the whole loop, in 0.5 mm steps, the line across the bulb (BULB mm of the strip's width, from its outer edge) must have
  1. metal of a wall (bulkhead, front panel, side plates) touching the seal's top over it (the walls' section 0.05 mm above the drawn seal), and
  2. pan metal under it over at least LAND mm (the pan's section 0.4 mm under the seal: a cut in the pan under the bulb is a tunnel past the seal unless the bulb is pressed
     onto metal beyond the cut).
Runs shorter than GAP mm are let through: the rubber bridges them (where two walls meet in a corner of the box). Writes ../out/seal8.json with the design's fingerprint.
Exit 1 if the seal is not squeezed onto metal somewhere.   python seal8.py"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..'); sys.path.insert(0, os.path.join(ROOT, 'model')); sys.path.insert(0, HERE)
import numpy as np
import cadquery as cq
from shapely.geometry import Polygon, LineString
from shapely.ops import unary_union
import cad8, cad8_base as B, cad8_belly as BE
from design_hash import design_hash

BULB, LAND, GAP, STEP = 5.0, 2.0, 1.0, 0.5          # the bulb's width on the strip (P-profile 9 x 5.5: its bulb 5.5 across), the land it needs, the longest run let through, the step
WALLS = ('bulk_r', 'bayf', 'side_l', 'side_r')


def section(shape, y):
    """the solid's section by the plane y = const, as shapely polygons in (x, z)"""
    pl = cq.Plane(origin=cq.Vector(0.0, y, 0.0), xDir=cq.Vector(1, 0, 0), normal=cq.Vector(0, 1, 0)); polys = []
    for fc in cq.Workplane(pl).add(shape).section(0.0).faces().vals():
        vs, tri = fc.tessellate(0.01, 0.1); P = np.array([[v.x, v.z] for v in vs])
        ps = [Polygon(P[list(k)]).buffer(0) for k in tri]; ps = [p for p in ps if p.area > 1e-9]
        if ps: polys.append(unary_union(ps))
    return unary_union(polys) if polys else Polygon()


def runs(flags, pos):
    """[(start, end)] of the runs where flags is True"""
    out = []
    for f, p in zip(flags, pos):
        if f and out and abs(p - out[-1][1]) <= STEP * 1.01: out[-1][1] = p
        elif f: out.append([p, p])
    return [(a, b + STEP) for a, b in out]


def main():
    parts = {p.id: p for p in cad8.build()}
    y_top, y_bot = B.Y_HK, B.YKB + B.PAN_T                                       # the drawn seal: from the pan's top to where the walls end
    W = unary_union([section(parts[k].shape, y_top + 0.05) for k in WALLS if k in parts])
    L = section(parts['pan'].shape, y_bot - 0.4)
    x0, x1 = BE.SEAL_X; z1 = BE.PW
    segs = {'rear': ('z', np.arange(-z1, z1 - 1e-6, STEP), lambda s: ((x0, s + STEP / 2), (x0 + BULB, s + STEP / 2))),
            'front': ('z', np.arange(-z1, z1 - 1e-6, STEP), lambda s: ((x1 - BULB, s + STEP / 2), (x1, s + STEP / 2))),
            'left': ('x', np.arange(x0, x1 - 1e-6, STEP), lambda s: ((s + STEP / 2, -z1), (s + STEP / 2, -z1 + BULB))),
            'right': ('x', np.arange(x0, x1 - 1e-6, STEP), lambda s: ((s + STEP / 2, z1 - BULB), (s + STEP / 2, z1)))}
    res, bad = {}, []
    for nm, (ax, pos, cross) in segs.items():
        pressed, land = [], []
        for s in pos:
            ln = LineString(cross(s)); pressed.append(ln.intersection(W).length); land.append(ln.intersection(L).length)
        pressed, land = np.array(pressed), np.array(land); eff = np.where(pressed > 0.2, land, 0.0)
        free = [r for r in runs(list(pressed <= 0.2), list(pos)) if r[1] - r[0] > GAP + 1e-6]
        thin = [r for r in runs(list(eff < LAND), list(pos)) if r[1] - r[0] > GAP + 1e-6]
        nland = [r for r in runs(list((land < BULB - 0.05) & (pressed > 0.2)), list(pos))]
        res[nm] = dict(along=ax, unpressed=[[round(a, 1), round(b, 1)] for a, b in free], no_land=[[round(a, 1), round(b, 1)] for a, b in thin],
                       part_land=[[round(a, 1), round(b, 1), round(float(eff[(pos >= a - 1e-6) & (pos < b - 1e-6)].min()), 2)] for a, b in nland],
                       min_squeezed_land=round(float(eff.min()), 2))
        cuts = [q for q in res[nm]['part_land'] if q[1] - q[0] > GAP + 1e-6]
        print('%-5s (%s %.1f..%.1f): %s; %s%s' % (
            nm, ax, pos[0], pos[-1] + STEP, 'no wall over the seal at %s' % ', '.join('%.1f..%.1f' % r for r in free) if free else 'a wall presses it all along',
            'less than %.1f mm of squeezed land at %s' % (LAND, ', '.join('%.1f..%.1f' % r for r in thin)) if thin else 'the bulb squeezed onto pan metal over at least %.1f mm' % max(0.0, float(np.where(pressed > 0.2, land, 99.0).min())),
            (' (cuts in the pan under the bulb at %s %s: the bulb pressed onto metal beyond them)' % (ax, ', '.join('%.1f..%.1f, %.1f mm left' % tuple(q) for q in cuts))) if cuts and not thin else ''), flush=True)
        bad += ['%s: unpressed at %s %.1f..%.1f' % (nm, ax, a, b) for a, b in free] + ['%s: under %.1f mm of squeezed land at %s %.1f..%.1f' % (nm, LAND, ax, a, b) for a, b in thin]
    ok = not bad
    json.dump(dict(design=design_hash(), bulb=BULB, land=LAND, gap=GAP, step=STEP, segments=res, failures=bad, ok=ok), open(os.path.join(ROOT, 'out', 'seal8.json'), 'w'), indent=1)
    print('SEAL: %s' % ('squeezed onto metal all the way round (bulb %.1f mm, land at least %.1f mm, runs under %.1f mm let through)' % (BULB, LAND, GAP) if ok else '%d places where it is not: %s' % (len(bad), '; '.join(bad))))
    return 0 if ok else 1


if __name__ == '__main__': sys.exit(main())
