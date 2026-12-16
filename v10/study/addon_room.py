"""addon_room.py — the room around the M6 places in the bars over the rear wheel (cad8_rear, KIND 'mount'), for whoever designs an add-on.
For each place: how far a 16 mm wide screw head, nut or washer can go out from the bar's face (holes) or up from its top edge (T-slots) before it meets another part, riding and all the way through folding (every 6 degrees).
The other bar counts as a part; tyres are as drawn, not grown. Writes ../out/addon_room.json (the page shows it).   python study/addon_room.py"""
import os, sys, json
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..'); sys.path.insert(0, os.path.join(ROOT, 'model')); sys.path.insert(0, HERE)
import numpy as np, trimesh
import cad8, kin8, cad8_mid as MID, cad8_rear as RE, cad8_latch as LA
from collide8 import tess
from design_hash import design_hash
D, REACH = 16.0, 60.0          # mm: the widest thing at a place (an M6 flange nut is about 14); how far to look


def main():
    assert RE.KIND == 'mount'
    parts = cad8.build(); kin8.set_lock(MID.LOCK_A, MID.LK['rel'], MID.LOCK_TWIST); kin8.set_latch(LA.LT['travel'], LA.LT['moves']); M_ = RE.DES['MOUNT']; bars = {'left': ('drv', RE.ZD0, RE.ZD1), 'right': ('rplt', RE.ZRP0, RE.ZRP1)}
    states = {'riding': [{}], 'folding': [dict(hlock=1, wheel=1, fold=float(f)) for f in range(0, 181, 6)]}
    rays = {}                                                        # name -> (own part, start points, direction)
    ring = [(0.0, 0.0)] + [(r * np.cos(a), r * np.sin(a)) for r in (D / 4, D / 2) for a in np.linspace(0, 2 * np.pi, 24, endpoint=False)]
    for side, (pid, z0, z1) in bars.items():
        for x in M_['holes']:
            y = M_['top'] - M_['h'] / 2.0
            for face, z, dz in (('outside', z0 if side == 'left' else z1, -1.0 if side == 'left' else 1.0), ('inside', z1 if side == 'left' else z0, 1.0 if side == 'left' else -1.0)):
                rays['%s bar, hole at %+.0f, %s' % (side, x, face)] = (pid, [(x + a, y + b, z + 0.02 * dz) for a, b in ring], (0.0, 0.0, dz))
        for x in M_['slots']:
            rays['%s bar, slot at %+.0f, above' % (side, x)] = (pid, [(x + a, M_['top'] + 0.02, 0.5 * (z0 + z1) + b) for a, b in ring], (0.0, 1.0, 0.0))
    meshes = []
    for p in parts:
        if str(p.bom) in ('cord', 'wiring'): continue
        v = [q for q in tess(p.shape, 0.3)]
        for a, t in v: meshes.append((p.id, p.body, np.asarray(a), np.asarray(t)))
    out = {}
    for nm, sts in states.items():
        for st in sts:
            T = kin8.poses(st)
            V, F, own, n = [], [], [], 0
            for pid, body, a, t in meshes:
                w = a @ T[body][:3, :3].T + T[body][:3, 3]
                if w[:, 0].min() > 180.0 or w[:, 0].max() < -160.0 or w[:, 1].max() < 110.0: continue
                V.append(w); F.append(t + n); own += [pid] * len(t); n += len(w)
            m = trimesh.Trimesh(np.vstack(V), np.vstack(F), process=False); own = np.array(own); A, B, C = (m.triangles[:, i] for i in range(3))
            for k, (pid, P0, d) in rays.items():
                d = np.array(d); ax = int(np.argmax(abs(d))); o = [i for i in range(3) if i != ax]
                lo, hi = np.minimum(np.minimum(A, B), C), np.maximum(np.maximum(A, B), C); p0 = np.array(P0); c = p0[0]; keep = (hi[:, o[0]] > c[o[0]] - D / 2) & (lo[:, o[0]] < c[o[0]] + D / 2) & (hi[:, o[1]] > c[o[1]] - D / 2) & (lo[:, o[1]] < c[o[1]] + D / 2)
                best = (REACH, '')
                for i in np.where(keep)[0]:
                    a, b, c_ = A[i], B[i], C[i]; e1, e2 = b - a, c_ - a; h = np.cross(d, e2); det = float(e1 @ h)
                    if abs(det) < 1e-12: continue
                    s = p0 - a; u = (s @ h) / det; q = np.cross(s, e1); v_ = (q @ d) / det; t_ = (q @ e2) / det
                    ok = (u >= -1e-9) & (v_ >= -1e-9) & (u + v_ <= 1 + 1e-9) & (t_ > 1e-3)
                    if ok.any() and float(t_[ok].min()) < best[0]: best = (float(t_[ok].min()), str(own[i]))
                r = out.setdefault(k, {}); old = r.get(nm, (REACH + 1, ''))
                if best[0] < old[0]: r[nm] = (round(best[0], 1), best[1])
    for k, r in out.items(): print('%-34s %s' % (k, '; '.join('%s: %s' % (s, '%.1f mm to %s' % v if v[1] else 'nothing within %.0f mm' % REACH) for s, v in r.items())))
    json.dump(dict(design=design_hash(), reach=REACH, width=D, places=out), open(os.path.join(ROOT, 'out', 'addon_room.json'), 'w'), indent=1); print('ADD-ON ROOM: %d places' % len(out))


if __name__ == '__main__': main()
