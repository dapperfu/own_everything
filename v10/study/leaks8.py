"""leaks8.py — can water get into the battery and electronics box? Looks for every way in, in 3D.
The space round the box is cut into 0.5 mm cells. Parts inside the box and its wires are left out (but not the motor leads: they fill their grommet). From the middle of the box it floods through everything
wider than a limit, from 12 mm down to 1.1 mm. If it gets out, the narrowest place on that way is an opening: it is noted and plugged, and the search goes on.
Passes only if there is no way out at all. The rubber strip, the foam strip and the sealing tape count as built (cad8_belly, cad8_bay.make_seals). A part through the front panel (the button,
the charge port in its carrier) is filled as solid, so it must name its own seal in SEALED, or the check fails (4 Dec).
What it cannot see: an opening is read up to 1.4 mm too small (two cells and their corners), so gaps under about 2.5 mm can be missed; how well rubber, foam and tape really seal. That needs a hose test.
Writes ../out/leaks8.json with the design's fingerprint. Exit code 1 if water can get in. It floods the box with the public kit's front panel: its charge port in its recessed carrier, its button in its guard.   python leaks8.py [notape]   (notape: what the tape and the foam strip have to cover; writes nothing)"""
import os, sys, json, math, time
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..'); sys.path.insert(0, os.path.join(ROOT, 'model')); sys.path.insert(0, HERE)
import numpy as np, trimesh
from scipy import ndimage as ndi
import cad8
from collide8 import tess
from design_hash import design_hash

PX = 0.5; X, Y, Z = (292.0, 540.0), (64.0, 166.0), (-106.0, 106.0); SEED = (410.0, 125.0, 20.0)
INSIDE = ('rx', 'foam')          # (parts inside the box, left out of the flood; the public kit's are not in the CAD's parts)
LIMITS = (6.0, 4.0, 3.0, 2.0, 1.4, 1.0, 0.75, 0.55)          # half the width of what it goes through
# (4 Dec, sealing review) what closes each part that passes through the front panel. The search fills such a part as solid (its seal is under a millimetre), so each one must name its seal
# here, or the check fails: until 4 Dec the charge jack (Tensility 54-00151: no seal, no rating, no cap in the build steps) passed as solid metal. Whether the seals hold: the hose test
SEALED = {'button': 'an O-ring behind its rim, on its printed guard, the guard on a 1 mm EPDM ring on the panel',
          'carrier': 'compressed EPDM face gasket, retained by DSH-30 ring', 'gx12': 'the port socket\'s O-ring under its flange; IP67 with its cap'}
NB = np.array([(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)])


def fill(M):
    """which cells are metal, rubber or tape (a cell counts if its middle is inside a part)"""
    nx, ny, nz = (int((b - a) / PX) for a, b in (X, Y, Z)); solid = np.zeros((nx, ny, nz), bool)
    for i in range(nx):
        x = X[0] + (i + 0.5) * PX + 0.0037
        for _, m in M:
            if m.bounds[0][0] > x or m.bounds[1][0] < x: continue
            sg = trimesh.intersections.mesh_plane(m, plane_normal=[1.0, 0, 0], plane_origin=[x, 0, 0])
            if not len(sg): continue
            q = np.asarray(sg)[:, :, [2, 1]]; y0, y1 = q[:, 0, 1], q[:, 1, 1]
            for j in range(max(0, int((min(y0.min(), y1.min()) - Y[0]) / PX)), min(ny, int((max(y0.max(), y1.max()) - Y[0]) / PX) + 1)):
                y = Y[0] + (j + 0.5) * PX; k = (y0 <= y) != (y1 <= y)
                if not k.any(): continue
                c = np.sort(q[k, 0, 0] + (y - y0[k]) / (y1[k] - y0[k]) * (q[k, 1, 0] - q[k, 0, 0]))
                for a in range(0, len(c) - 1, 2):
                    u0, u1 = int(math.ceil((c[a] - Z[0]) / PX - 0.5)), int(math.floor((c[a + 1] - Z[0]) / PX - 0.5))
                    if u1 >= u0: solid[i, j, max(0, u0):max(0, u1 + 1)] = True
    return solid


def flood(solid, M, t0):
    """from the middle of the box outwards through everything wider than each limit; each way out is noted at its narrowest place and plugged. Returns (openings, litres)"""
    dt = ndi.distance_transform_edt(~solid).astype(np.float32) * PX; block = np.zeros_like(solid)
    seed = tuple(int((s - a) / PX) for s, (a, _) in zip(SEED, (X, Y, Z))); pos = lambda c: tuple(a + (q + 0.5) * PX for q, (a, _) in zip(c, (X, Y, Z)))
    if dt[seed] <= LIMITS[0]: raise SystemExit('LEAKS: the search cannot start, the middle of the box is only %.1f mm from a part' % dt[seed])

    def way_out(r):
        """a way from the middle of the box to the outside, everywhere further than r from any part, as a list of cells; None if there is none"""
        lab, _ = ndi.label((dt > r) & ~block); k = lab[seed]
        if not k: raise SystemExit('LEAKS: the middle of the box got plugged')
        mine = lab == k; edge = mine.copy(); edge[1:-1, 1:-1, 1:-1] = False
        if not edge.any(): return None, int(mine.sum())
        step = np.full(mine.shape, -1, np.int16); fr = np.array([seed]); step[seed] = 0; n = 0; hit = None
        while hit is None:
            n += 1; q = (fr[:, None, :] + NB[None]).reshape(-1, 3); q = q[((q >= 0) & (q < mine.shape)).all(1)]; q = q[mine[tuple(q.T)] & (step[tuple(q.T)] < 0)]; q = np.unique(q, axis=0)
            step[tuple(q.T)] = n; fr = q; e = ((q == 0) | (q == np.array(mine.shape) - 1)).any(1)
            if e.any(): hit = q[np.where(e)[0][0]]
        path = [hit]
        while n > 0:
            n -= 1; path.append(next(c for c in path[-1] + NB if ((c >= 0) & (c < mine.shape)).all() and step[tuple(c)] == n))
        return path, int(mine.sum())

    found, room = [], 0
    for r in LIMITS:
        while True:
            w, room = way_out(r)
            if w is None: break
            d = np.array([dt[tuple(c)] for c in w]); k = int(np.argmin(d)); p = pos(w[k]); half = float(d[k]); ids = []
            for dd, pid in sorted((float(np.linalg.norm(np.maximum(np.maximum(m.bounds[0] - p, np.array(p) - m.bounds[1]), 0))), pid) for pid, m in M):
                if dd < half + 1.5 and pid not in ids: ids.append(pid)
            found.append(dict(width=round(2 * half, 1), at=[round(q) for q in p], near=ids[:6])); print('  %4.1f mm at x %.0f, y %.0f, z %.0f   near %s' % (2 * half, *p, ', '.join(ids[:6])), flush=True)
            R = max(5.0, 2.2 * half); c0 = np.array(w[k]); n = int(R / PX) + 1; lo = np.maximum(c0 - n, 0); hi = np.minimum(c0 + n + 1, block.shape); g = np.ogrid[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]]
            block[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]] |= (g[0] - c0[0]) ** 2 + (g[1] - c0[1]) ** 2 + (g[2] - c0[2]) ** 2 <= (R / PX) ** 2
            if len(found) > 120: raise SystemExit('LEAKS: more than 120 openings')
        print('nothing wider than %.1f mm is left (%.0f s)' % (2 * r, time.time() - t0), flush=True)
    litres = room * PX ** 3 / 1e6
    if not 0.8 < litres < 2.6: raise SystemExit('LEAKS: it flooded %.2f litres, not the box' % litres)          # (the box holds about 2 litres: a search that stops in a pocket or in the open has checked nothing)
    return found, litres


def main():
    t0 = time.time(); bare = 'notape' in sys.argv[1:]; M = []
    P = [p for p in cad8.build() if p.body == 'rear' and (p.id == 'w_mot' or str(p.bom) not in ('cord', 'wiring', 'foam')) and not p.id.startswith(INSIDE) and not (bare and p.id.startswith('seal_t'))]
    for p in P:
        b = p.shape.BoundingBox()
        if b.xmax < X[0] or b.xmin > X[1] or b.ymax < Y[0] or b.ymin > Y[1]: continue
        for v, t in tess(p.shape, 0.1): M.append((p.id, trimesh.Trimesh(np.asarray(v), np.asarray(t), process=True)))
    need = {'pan', 'seal_pan', 'bulk_r', 'bayf', 'side_l', 'side_r', 'deck_r', 'rail_rl', 'rail_rr', 'grommet', 'w_mot', 'win'} | (set() if bare else {'seal_top', 'seal_t1'}); miss = need - {i for i, _ in M}
    if miss: raise SystemExit('LEAKS: parts of the box are missing: %s' % sorted(miss))
    # (the public board) the box with the public kit's panel, its charge port in its carrier and its button in its guard
    import cad8_bay as BAY, cad8_public as PUB
    GXP = [('gx12', trimesh.Trimesh(np.asarray(v), np.asarray(t), process=True)) for v, t in tess(BAY.gx12_solid(), 0.1)]
    GXP += [('bayf', trimesh.Trimesh(np.asarray(v), np.asarray(t), process=True)) for v, t in tess(BAY.front_panel(public=True).shape, 0.1)]
    for key,shape in [('carrier',BAY.charge_carrier().shape),('carrierseal',BAY.carrier_seal()),('carrierclip',BAY.carrier_clip())]:
        GXP.extend((key,trimesh.Trimesh(np.asarray(v),np.asarray(t),process=True)) for v,t in tess(shape,0.1))
    for key,shape in list(PUB.side_fixings().items()):          # (9 Dec, option 1: no fuse shelf; the public panel has no shelf holes)
        GXP.extend((key,trimesh.Trimesh(np.asarray(v),np.asarray(t),process=True)) for v,t in tess(shape,0.1))
    for key,shape in (('button',PUB.button_public()),('btnguard',PUB.button_guard()),('btngasket',PUB.button_gasket())):          # (9 Dec) the Ubox's button in its guard
        GXP.extend((key,trimesh.Trimesh(np.asarray(v),np.asarray(t),process=True)) for v,t in tess(shape,0.1))
    KIT = {p.id for p in P if PUB.mine(p)}

    def through(Ms):
        """the parts that pass through the front panel (in front of and behind it, inside its outline): this search fills them as solid, so their own seals are taken on trust"""
        return sorted({pid for pid, m in Ms if pid != 'bayf' and m.bounds[0][0] < BAY.XPAN0 - 0.5 and m.bounds[1][0] > BAY.XPAN1 + 0.5 and m.bounds[0][1] > BAY.Y_HK - 0.01
                       and m.bounds[1][1] < BAY.YTOP + 0.01 and m.bounds[0][2] > BAY.ZL_L[0] - 0.01 and m.bounds[1][2] < BAY.ZL_R[1] + 0.01})
    common = fill([q for q in M if q[0] not in KIT]); res = {}
    for kit, port in (('public', GXP),):
        solid = common | fill(port); Mk = [q for q in M if q[0] not in KIT] + port
        print('%s: %d solids, %d x %d x %d cells, %.0f s' % ((kit, len(Mk)) + solid.shape + (time.time() - t0,)), flush=True)
        found, litres = flood(solid, Mk, t0)
        interfaces = set(through(Mk))
        if kit == 'public':
            present={name for name,_ in port}
            if not {'carrier','carrierseal','carrierclip','gx12'} <= present:
                raise ValueError('Public charging recess is missing a sealing or retention component')
            interfaces.update(('gx12','carrier'))
        thr = {q: SEALED.get(q, 'NO SEAL NAMED') for q in sorted(interfaces)}
        res[kit] = dict(openings=found, litres=round(litres, 2), through_panel=thr, ok=not found and 'NO SEAL NAMED' not in thr.values())
        print('  %s: %s (%.2f litres flooded); through the front panel, closed by their own seals: %s' % (kit, '%d openings' % len(found) if found else 'no way in wider than %.1f mm' % (2 * LIMITS[-1]), litres,
                                                                                                         '; '.join('%s (%s)' % kv for kv in thr.items())), flush=True)
    found = res['public']['openings']; litres = res['public']['litres']
    unsealed = sorted({q for r in res.values() for q, s in r['through_panel'].items() if s == 'NO SEAL NAMED'})
    if unsealed: print('LEAKS: through the front panel with no seal named in leaks8.SEALED: %s' % ', '.join(unsealed))
    if not bare: json.dump(dict(design=design_hash(), openings=res['public']['openings'], public=res['public'], through_panel=res['public']['through_panel'], unsealed=unsealed, step=PX, smallest=2 * LIMITS[-1], litres=litres,
                                ok=not found and not unsealed), open(os.path.join(ROOT, 'out', 'leaks8.json'), 'w'), indent=1)
    print('LEAKS%s: %s (%.2f litres flooded; the charge port in its recessed carrier; %d parts through the front panel, %s)' % (' without tape and foam strip' if bare else '',
          '%d openings' % len(found) if found else 'no way in wider than %.1f mm' % (2 * LIMITS[-1]), litres, len(res['public']['through_panel']),
          '%d with no seal named: %s' % (len(unsealed), ', '.join(unsealed)) if unsealed else 'each on its own named seal')); return 1 if found or unsealed else 0


if __name__ == '__main__': sys.exit(main())
