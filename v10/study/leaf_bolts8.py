"""hinge leaves -> front rail joint (V8), screws only: M8 x 30 10.9 button heads through the outer leaf (8 mm), the 1 mm shim and the rail into the inner leaf (10 mm 6061).
In sagging the hinge pin's pull (both sides: design8 'Pin tension') enters each front rail only through these screws, above the pin's line, through TWO leaves, one on each side of
the rail: each screw is sheared in two planes. One leaf may carry up to 60 % of it (SPLIT: the holes never fit exactly). The screws share each part as an elastic group (direct +
twist), thread in both shear planes. FRICTION IS NOT COUNTED (the joint may slip by the holes' play, 0.2 mm, before it bears).
Per screw, in the direction it pushes: thread shear in the worst plane, bearing and tear-out in the rail (with all of it) and in both leaves (with their part). Tear-out: two shear planes beside the hole (40 deg rule), each only up to
the first edge OR the first other hole.
Shares of the hinge moment on one side: 50 %, 56 % and 65 % (the project's limit). Ideal elastic sharing, so keep margin above 1.00; not a substitute for the stress run.
Writes ../out/leaf_joint.json; --search [n] looks for better layouts with n screws."""
import sys, os, json, math
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'model'))
import cad8_mid as MID
from cad8_base import XH, Y0, DES, TAP
from shapely.geometry import Point, LineString
MID.rail_outline('front')
LOG = {r['name']: r for r in DES['log']}
F_h = LOG['Pin tension = abutment compression']['val']                 # N, both sides, worst sagging (M_ult)
M_ult = LOG['Worst bending moment at the hinge (sagging)']['val']      # N·m
D, A3, RP, SPLIT = 8.0, 32.8, 940.0, 0.60                             # M8 10.9: thread root area, yield; the most one leaf takes
T_LEAF, T_OUT, T_RAIL, SY, TAU = 10.0, 8.0, 10.0, 240.0, 138.5        # 6061-T6: its guaranteed minimum
CAP_SHEAR = 0.577 * RP * A3                                            # thread in shear at yield (N)
CAP_BEAR = 1.5 * SY * D * T_LEAF * 0.8                                 # on the inner leaf's thread (80 % of its depth)
CAP_OUT = 1.5 * SY * D * T_OUT                                         # on the outer leaf's hole
HOLE_RAIL = MID.LEAF_HOLE
rail = MID.RAIL_POLYS['front']; leaf, outer = MID.leaf_poly(), MID.leaf_poly(True)


def largest(g): return g if g.geom_type == 'Polygon' else max(g.geoms, key=lambda q: q.area)


leaf, outer = largest(leaf), largest(outer); ov = largest(rail.intersection(leaf))


def cases(share):
    k = 2.0 * share
    M1 = 3.0 * (DES['LOADS']['payload'] + DES['LOADS']['board']) * 9.81 / 2.0 * (DES['XH'] - 200.0) / 1e3          # as the stress model's LC1: half of 3 g on each foot, 400 apart
    return [('worst stance, M %d N·m' % M_ult, F_h / 2.0 * k, 1.1), ('LC1 3 g, stance 400, M %d N·m' % M1, F_h / 2.0 * k * M1 / M_ult, 1.5)]


def forces(B, F):
    """what each screw pushes on the rail with (N, x and y); the pin pulls the leaf towards -x at y = Y0. B: (x - XH, y)"""
    B = np.asarray(B, float); c = B.mean(0); d = B - c; J = (d ** 2).sum()
    Mz = (Y0 - c[1]) * F                                               # moment of (-F, 0), acting at (0, Y0), about the group's centre
    return np.array([[-F / len(B) - Mz / J * q[1], Mz / J * q[0]] for q in d])


def tear(poly, B, i, f, t, hole):
    n = np.linalg.norm(f); u = np.asarray(f) / n; v = np.array([-u[1], u[0]]); p = np.array([B[i][0] + XH, B[i][1]])
    edges = [poly.exterior] + list(poly.interiors); holes = [Point(q[0] + XH, q[1]).buffer(hole / 2, 32) for k, q in enumerate(B) if k != i]
    a, s = 0.5 * hole * math.sin(math.radians(40)), 0.5 * hole * math.cos(math.radians(40)); total = 0.0
    for sg in (-1.0, 1.0):
        q0 = p + sg * a * v + s * u; ray = LineString([tuple(q0), tuple(q0 + 250.0 * u)]); L = 250.0
        for g in edges + holes:
            x = ray.intersection(g)
            if not x.is_empty: L = min(L, Point(q0).distance(x))
        total += L
    return TAU * t * total


def check(B, share):
    """worst safety factor over its target, for every case and screw"""
    rows = []
    for nm, F, req in cases(share):
        fr = forces(B, F); worst = None
        for i, f in enumerate(fr):
            n = float(np.linalg.norm(f))
            if n < 1.0: continue
            caps = {'thread shear in one plane': CAP_SHEAR / SPLIT, 'bearing on the inner leaf\'s thread': CAP_BEAR / SPLIT, 'bearing on the outer leaf': CAP_OUT / SPLIT,
                    'tear-out in the rail': tear(rail, B, i, f, T_RAIL, HOLE_RAIL), 'tear-out in the inner leaf': tear(leaf, B, i, -f, T_LEAF, D) / SPLIT,
                    'tear-out in the outer leaf': tear(outer, B, i, -f, T_OUT, HOLE_RAIL) / SPLIT}
            k = min(caps, key=caps.get)
            if worst is None or caps[k] / n < worst['fs']: worst = dict(fs=caps[k] / n, by=k, screw=i + 1, N=n)
        rows.append(dict(case=nm, share=share, F_side=round(F), worst_screw=round(worst['N']), by=worst['by'], screw=worst['screw'], fs=round(worst['fs'], 2), req=req,
                         ratio=round(worst['fs'] / req, 2), ok=bool(worst['fs'] >= req)))
    return rows


def self_check():
    """the force sharing against hand values, and the tear-out against simple shapes"""
    B = [(-10.0, 20.0), (10.0, 20.0)]
    f = forces(B, 1000.0); assert abs(f.sum(0)[0] + 1000.0) < 1e-6 and abs(f.sum(0)[1]) < 1e-6
    c = np.mean(B, 0); Mz = sum((b[0] - c[0]) * q[1] - (b[1] - c[1]) * q[0] for b, q in zip(B, f)); assert abs(Mz - (Y0 - 20.0) * 1000.0) < 1e-3, 'moment not balanced'
    from shapely.geometry import box as bx
    plate = bx(XH - 100, 0, XH + 100, 200); one = tear(plate, [(0.0, 100.0)], 0, (0.0, 1.0), 10.0, 8.0)
    assert abs(one - TAU * 10.0 * 2 * (100.0 - 4.0 * math.cos(math.radians(40)))) < 1.0, one
    two = tear(plate, [(0.0, 100.0), (0.0, 120.0)], 0, (0.0, 1.0), 10.0, 8.0)          # a hole 20 mm ahead cuts both planes at its edge
    d_ = 20.0 - 4.0 * math.cos(math.radians(40)) - math.sqrt(16.0 - (4.0 * math.sin(math.radians(40))) ** 2); assert abs(two - TAU * 10.0 * 2 * d_) < 60.0, (two, TAU * 20 * d_)


def stack_fit(tol, dD):
    """(10 Dec, order review fasteners:F8) do the four M8 pass the four separately cut plates (inner leaf, front rail, hinge shim, outer leaf), every hole off by up to 'tol'
    on each axis and 'dD' under its size? Each plate floats and turns, so what must fit is each pair of bolts' spacing: in two plates it differs by up to 4 tol along the pair's line,
    and the four holes concerned give that much room, (D - d_shank) each (a countersink centres its screw: no room). Returns the worst (needed, room, pair, plates)"""
    from drawings8 import hinge_stack
    st = [r for r in hinge_stack() if r[0]['p'][2] > 0]                                    # (the right side; the left mirrors it)
    hs = list({id(r[0]): r[0] for r in st}.values()); plates = sorted({r[1].id for r in st})
    at_ = {(id(h), q.id): (d, kind) for h, q, d, kind in st}
    shank = {'bhcs': 7.972, 'fhcs': 8.0}                                                    # ISO 7380 fully threaded (6g: 7.972 at most); DIN 7991 plain shank 8.0 at most
    def room(h, pid):
        d, kind = at_[(id(h), pid)]
        return 0.0 if kind == 'csk' else d - dD - shank[h['kind']]
    worst = None
    for i, a in enumerate(hs):
        for b in hs[:i]:
            for j, p1 in enumerate(plates):
                for p2 in plates[:j]:
                    need, have = 4.0 * tol, sum(room(h, pid) for h in (a, b) for pid in (p1, p2)) / 2.0          # (each hole's radial room, (D - d) / 2, four of them)
                    if worst is None or need - have > worst[0] - worst[1]: worst = (need, have, (a['fid'], b['fid']), (p1, p2))
    return worst


if __name__ == '__main__':
    self_check()
    now = [(bx - XH, by) for (bx, by) in MID.LEAF_BOLTS]
    rows = [r for sh in (0.50, 0.56, 0.65) for r in check(now, sh)]
    for r in rows: print('%-32s %2.0f %% on one side: %5.1f kN, screw %d takes %5.2f kN, %-28s FS %.2f for %.1f = %.2f x the need%s' %
                         (r['case'], 100 * r['share'], r['F_side'] / 1e3, r['screw'], r['worst_screw'] / 1e3, r['by'], r['fs'], r['req'], r['ratio'], '' if r['ok'] else '   FAILS'))
    ed = min(min(q.exterior.distance(Point(x + XH, y)) for q in (rail, leaf, outer)) for x, y in now)
    gap = min(math.dist(a, b) for i, a in enumerate(now) for b in now[:i])
    print('leaf ends %.1f mm from the pin, %.0f mm2 on the rail; screws at least %.1f mm from any edge (%.2f d), %.1f mm apart' % (leaf.bounds[2] - XH, ov.area, ed, ed / D, gap))
    json.dump(dict(screws=[list(map(float, b)) for b in now], d=D, cap=CAP_SHEAR, split=SPLIT, rows=rows, overlap_mm2=round(ov.area), ok=all(r['ok'] for r in rows)),
              open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'out', 'leaf_joint.json'), 'w'), indent=1)
    print('written out/leaf_joint.json')
    # (10 Dec, order review fasteners:F8) the bolts through the four separately cut plates, at the tolerance the drawings now give (positions to each other, holes not under size)
    import cad8; cad8.build()
    from drawings8 import HOLE_STACK_TOL, HOLE_DIA_TOL
    # (10 Dec, final fix round) the drawings give the Ø8.4 holes' band (drawings8: at most HOLE_DIA_TOL under 8.4): the stack is checked with every hole at its smallest.
    # (11 Dec) and at PCBWay's general ±0.2, the fallback if it answers no to [hole_stack]: it must pass there too (with 8.4 ±0.1 it did not: 0.80 of 0.66)
    nd, hv, pr, pl = stack_fit(HOLE_STACK_TOL, HOLE_DIA_TOL)
    print('%s stack: the hinge M8 through %s: holes to each other ±%g, each %g under size: the worst pair (%s) needs %.2f mm of %.2f' % ('ok  ' if nd <= hv else 'FAIL', ' + '.join(pl), HOLE_STACK_TOL, HOLE_DIA_TOL, ' / '.join(pr), nd, hv))
    nd2, hv2, pr2, pl2 = stack_fit(0.2, HOLE_DIA_TOL)
    print('%s stack at the general ±0.2 (if PCBWay answers no to [hole_stack]), each hole %g under size: the worst pair (%s / %s in %s) needs %.2f mm of %.2f' % (
        'ok  ' if nd2 <= hv2 else 'FAIL', HOLE_DIA_TOL, pr2[0], pr2[1], ' + '.join(pl2), nd2, hv2))
    if nd > hv or nd2 > hv2: sys.exit(1)
    if '--search' in sys.argv:
        k_ = sys.argv.index('--search'); ns = [int(v) for v in sys.argv[k_ + 1:]] or [4, 5, 6]
        rng = np.random.default_rng(3)
        for n in ns:
            for e, gap_ in ((12.0, 17.0), (11.5, 18.0), (11.0, 17.0), (10.5, 16.0)):
                reg = ov.buffer(-e)
                if reg.is_empty: print('edges %.1f mm: no room' % e); continue
                x0, y0, x1, y1 = reg.bounds
                C = np.array([(x - XH, y) for x in np.arange(x0, x1 + 1e-9, 0.5) for y in np.arange(y0, y1 + 1e-9, 0.5) if reg.contains(Point(x, y))])
                best = (0.0, None)
                for trial in range(6000):
                    idx = [rng.integers(len(C))]
                    for _ in range(n - 1):
                        w = np.flatnonzero(np.all([np.hypot(*(C - C[j]).T) >= gap_ for j in idx], axis=0))
                        if not len(w): break
                        idx.append(rng.choice(w))
                    if len(idx) < n: continue
                    B = C[idx]
                    if best[1] is not None and CAP_SHEAR / np.linalg.norm(forces(B, cases(0.65)[1][1]), axis=1).max() / 1.5 < best[0]: continue
                    v = min(r['ratio'] for r in check([tuple(b) for b in B], 0.65))
                    if v > best[0]: best = (v, sorted(tuple(map(float, b)) for b in B))
                print('%d screws, edges >= %.1f mm (%.2f d), %.0f apart: %s' % (n, e, e / D, gap_, 'best %.2f x the need at 65 %%: %s' % best if best[1] else 'they do not fit'))
