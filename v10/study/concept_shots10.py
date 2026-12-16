"""concept_shots10.py — pictures of the V10 concept's new mechanisms (rear swingarm and spring, front links, the fold drive, the cam), rendered from its CAD.
python study/concept_shots10.py <folder>"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, '..', 'model'))
import numpy as np
import concept10 as C10
import cad8_base as B, collide8 as C
import views8 as V

DST = sys.argv[1] if len(sys.argv) > 1 else os.path.join(HERE, '..', 'out', 'concept_shots'); os.makedirs(DST, exist_ok=True)
C10.INFO.update(C10.build())
TINT = dict(c_rspring=(0.96, 0.62, 0.10), c_fspring=(0.96, 0.62, 0.10), c_crank=(0.86, 0.18, 0.16), c_link=(0.86, 0.18, 0.16), c_cam=(0.86, 0.18, 0.16), c_ear=(0.86, 0.18, 0.16),
            c_link_=(0.20, 0.36, 0.78), c_ledge=(0.20, 0.36, 0.78), drv=(0.35, 0.55, 0.85), rplt=(0.35, 0.55, 0.85), xa_=(0.35, 0.55, 0.85), c_ptube=(0.30, 0.30, 0.34),
            c_fpin=(0.10, 0.62, 0.28), c_tab=(0.10, 0.62, 0.28))
P = []
for p in B.PARTS:
    sols = C.tess(p.shape, 0.12, 0.35)
    col = next((c for k, c in sorted(TINT.items(), key=lambda kv: -len(kv[0])) if p.id.startswith(k)), p.color or (0.6, 0.6, 0.62))
    if sols: P.append(dict(id=p.id, name=p.name, body=p.body, bom=p.bom, color=col, sols=[(v.astype(np.float32), t.astype(np.int32)) for v, t in sols]))
r = lambda n: os.path.join(DST, n + '.png')
RB, RD, FB = C10.REAR_BUMP, C10.REAR_DROOP, C10.FRONT_BUMP
S1 = (1200, 820)
# rear: from the right, cut at z 22 (just inside the right plate): the swingarm, its pivot tube, the spring and its seat
for n, st in (('rear_ride', {}), ('rear_bump', dict(rear_mm=RB)), ('rear_droop', dict(rear_mm=-RD))):
    V.render(P, C10.poses(st), ((0, 0, -1), (0, 1, 0), (150.0, 125.0, 0.0), 230.0), r(n), S1, near=(0, 0, 22.0), ghost=('deck_r', 'grip_r'))
# front: from the left, the links outside the legs, the springs under the hoods
for n, st in (('front_ride', {}), ('front_bump', dict(front_mm=FB))):
    V.render(P, C10.poses(st), ((0, 0, 1), (0, 1, 0), (1085.0, 110.0, 0.0), 210.0), r(n), S1, ghost=('deck_f', 'grip_f', 'rail_fl'))
# the fold drive, from the right, cut just inside the hinge leaves; the front half held still (the rear half turns)
for f in (0, 60, 120, 180):
    T = C10.poses(dict(hlock=1.0, fold=float(f), rear_mm=-RD, front_mm=-C10.FRONT_DROOP)); Fi = np.linalg.inv(T['front']); T = {k: Fi @ v for k, v in T.items()}
    V.render(P, T, ((0, 0, -1), (0, 1, 0), (610.0, 115.0, 0.0), 175.0), r('drive_%03d' % f), S1, near=(0, 0, 77.5), ghost=('deck_f', 'grip_f', 'deck_r', 'grip_r'))
# the cam under the front deck, from above (deck cut away), riding and folded (front half held still)
for f in (0, 70, 180):
    T = C10.poses(dict(hlock=1.0, fold=float(f))); Fi = np.linalg.inv(T['front']); T = {k: Fi @ v for k, v in T.items()}
    only = lambda p: p['body'] in ('front', 'car', 'rod', 'link', 'steer', 'fwheel', 'flink', 'yoke', 'espr_l', 'espr_r', 'fpu_l', 'fpu_r')
    V.render(P, T, ((0, -1, 0), (-1, 0, 0), (835.0, 140.0, 30.0), 230.0), r('cam_%03d' % f), S1, near=(0, 149.8, 0), only=only)
V.render(P, C10.poses(dict(hlock=1.0, fold=180.0, rear_mm=-RD, front_mm=-C10.FRONT_DROOP)), ((-0.55, -0.35, -0.75), (0, 1, 0), None, None), r('folded'), S1)
V.render(P, C10.poses({}), ((-0.62, -0.52, -0.60), (0, 1, 0), None, None), r('riding'), S1)
note = 'Rough concept on the real V10 CAD: no clashes in 35 positions, nothing new checked for strength yet. Do not order.'
V.sheet('V10 concept · suspension', note, [(r('rear_ride'), 'Rear, riding (cut open from the right): swingarm (blue), spring (orange)'), (r('rear_bump'), 'Rear wheel %.0f mm up: the spring squeezed' % RB),
         (r('front_ride'), 'Front, riding (from the left): links (blue) outside the legs'), (r('front_bump'), 'Front wheel %.0f mm up: up and a little forward' % FB)], os.path.join(DST, '1_suspension.png'), 2)
V.sheet('V10 concept · the fold moves the wheel', note + ' Front half held still; the rear half turns.',
        [(r('drive_000'), 'Riding: crank (red, on the hinge pin), link, rod'), (r('drive_060'), 'Folded 60 deg: the rod has moved back'), (r('drive_120'), 'Folded 120 deg'), (r('drive_180'), 'Folded'),
         (r('cam_000'), 'Cam from above, riding: the pin (green) in the home end'), (r('cam_070'), 'Folding 70 deg: the slot pushes the head right'), (r('cam_180'), 'Folded: the pin in the out end'), (r('folded'), 'Folded board')],
        os.path.join(DST, '2_fold_drive.png'), 2)
print('done')
