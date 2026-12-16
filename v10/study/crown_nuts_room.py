"""crown_nuts_room.py — (10 Dec) the room for the crown's fallback nuts, which are named in the order text and the guide but never drawn.

If PCBWay cannot tap the crown's six M5 (dfm8's fork_crown questions), its holes are plain 5.5 and each bearing screw becomes an M5 x 30 DIN 912 12.9
with an ISO 7089 washer and a DIN 934 class 10 nut under the crown (screws8 and rules_check rule 6 on paper: order_pack8's ORDER SEQUENCE). The drawn
crown stays the threaded one, so collide8 cannot see those nuts; this script places them on the CAD and measures their room the way collide8 poses
the board:
  each brg_o hole: p = the screw head's seat, a = out of the joint (towards the head). Along -a: the bearing's outer ring, its spacer, the crown
  (its far face 19.1 mm under the seat). Washer Ø10 x 1 at 19.1-20.1, nut 20.1-24.1 drawn as its Ø9.3 corner circle, the M5 x 30 tip Ø5 to 30.
  (1) riding pose: least distance to every other part (the fork legs turn with the crown: their distance is the same in every pose);
  (2) every motion of kin8.motions() (steering lock to lock, latch, wheel shift, hinge unlock, fold, folded): the nuts move with body 'steer', every
      part of a body that does not move with it is posed by kin8; meshes by collide8's tess/manifold_of, distance by manifold's min_gap (12 mm search).
Writes ../out/crown_nuts_room.json; fails if anything touches. Usage (from v10/study): python crown_nuts_room.py"""
import os, sys, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'model')); sys.path.insert(0, HERE)
os.chdir(os.path.join(HERE, '..', 'model'))
import cadquery as cq
import cad8, cad8_base as B, kin8, collide8 as C
SEARCH = 12.0
WASHER, NUT_TOP, NUT_END, TIP = 19.1, 20.1, 24.1, 30.0          # mm under the head's seat


def cyl(r, a, b):
    v = cq.Vector(*[b[i] - a[i] for i in range(3)]); return cq.Solid.makeCylinder(r, v.Length, cq.Vector(*a), v.normalized())


def corners(bb):
    return np.array([[x, y, z] for x in (bb.xmin, bb.xmax) for y in (bb.ymin, bb.ymax) for z in (bb.zmin, bb.zmax)])


def wbox(c, M):
    q = c @ M[:3, :3].T + M[:3, 3]; return q.min(0), q.max(0)


def main():
    P = cad8.build()
    import cad8_mid as _MID, cad8_latch as _LA
    kin8.set_lock(_MID.LOCK_A, _MID.LK["rel"], _MID.LOCK_TWIST); kin8.set_latch(_LA.LT['travel'], _LA.LT['moves'])
    holes = [h for h in B.HOLES if h.get('sk') == 'brg_o']
    assert len(holes) == 6, len(holes)
    nuts = []
    for h in holes:
        p = [float(c) for c in h['p']]; a = [float(c) for c in h['a']]
        at = lambda s, p=p, a=a: tuple(p[i] - a[i] * s for i in range(3))
        s = cq.Workplane().add(cyl(5.0, at(WASHER), at(NUT_TOP)).fuse(cyl(4.65, at(NUT_TOP), at(NUT_END))).fuse(cyl(2.5, at(NUT_END), at(TIP)))).val()
        nuts.append((C.manifold_of(C.tess(s, 0.03)), corners(s.BoundingBox())))
    own = {'crown', 'brg_o', 'sp_out'} | {h['fid'] for h in holes}          # the joint itself: the nut stack's own parts
    mesh = {}

    def mani(q):
        if q.id not in mesh:
            m = None
            for lin in (0.06, 0.03, 0.1, 0.2):
                m = C.manifold_of(C.tess(q.shape, lin))
                if m is not None: break
            mesh[q.id] = m
        return mesh[q.id]
    unmeshed = set()
    # (1) the riding pose: every part near the nuts
    riding = []
    for q in P:
        if q.id in own: continue
        qc = corners(q.shape.BoundingBox()); qlo, qhi = qc.min(0), qc.max(0)
        near = [m for m, c in nuts if np.maximum(0.0, np.maximum(c.min(0) - qhi, qlo - c.max(0))).max() <= SEARCH]
        if not near: continue
        mq = mani(q)
        if mq is None: unmeshed.add(q.id); continue
        riding.append((round(float(min(m.min_gap(mq, SEARCH) for m in near)), 2), q.id, q.body))
    riding.sort()
    # (2) every motion: the parts that do not move with the crown
    others = [(q, corners(q.shape.BoundingBox())) for q in P if q.body not in ('steer', 'fwheel') and q.id not in own]
    best, cache = {}, {}
    poses = [(name, st) for name, _, sts in kin8.motions() for st in sts]
    for name, st in poses:
        T = kin8.poses(st); Ms = T['steer']
        boxes = [wbox(c, Ms) for _, c in nuts]
        for q, c in others:
            Mb = T.get(q.body, np.eye(4)); qlo, qhi = wbox(c, Mb)
            near = [i for i, (lo, hi) in enumerate(boxes) if np.maximum(0.0, np.maximum(lo - qhi, qlo - hi)).max() <= SEARCH]
            if not near: continue
            key = (q.id, tuple(np.round((np.linalg.inv(Mb) @ Ms)[:3, :4], 3).ravel()))          # the same relative pose: the same distance
            if key not in cache:
                mq = mani(q)
                if mq is None: unmeshed.add(q.id); continue
                mq = mq.transform(Mb[:3, :].astype(np.float64))
                cache[key] = float(min(nuts[i][0].transform(Ms[:3, :].astype(np.float64)).min_gap(mq, SEARCH) for i in near))
            d = cache[key]
            if q.id not in best or d < best[q.id][0]:
                best[q.id] = (round(d, 2), q.body, name, {k: (round(float(v), 2) if isinstance(v, (int, float, np.floating)) else v) for k, v in st.items()})
    moving = sorted(((v[0], k) + v[1:] for k, v in best.items()), key=lambda r: r[0])
    ok = not unmeshed and (not riding or riding[0][0] > 0.0) and (not moving or moving[0][0] > 0.0)
    print('crown fallback nuts (6 x washer + class 10 nut + M5 x 30 tip under the crown), riding pose:')
    for r in riding[:6]: print('  %6.2f mm  %-22s body %s' % r)
    print('through %d poses of every motion, the parts that do not turn with the crown:' % len(poses))
    for r in moving[:6]: print('  %6.2f mm  %-22s body %-8s worst in %-12s %s' % r)
    print('(%.0f mm = nothing nearer)  unmeshed: %s  ->  %s' % (SEARCH, sorted(unmeshed), 'OK' if ok else 'FAIL'))
    json.dump(dict(ok=ok, search_mm=SEARCH, stack=dict(washer_mm=[WASHER, NUT_TOP], nut_mm=[NUT_TOP, NUT_END], tip_mm=TIP), poses=len(poses), unmeshed=sorted(unmeshed),
                   riding=riding[:12], motions=moving[:12]), open(os.path.join(HERE, '..', 'out', 'crown_nuts_room.json'), 'w'), indent=1, default=str)
    return ok


if __name__ == '__main__':
    sys.exit(0 if main() else 1)
