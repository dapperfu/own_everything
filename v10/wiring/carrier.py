"""carrier.py - a printable part that holds every wire and part by its shape: a base on a mounting surface, a nest (a low
wall) round each part that stands on it, and a clip under each wire every 'spacing' mm of straight run (a cradle with a
snap-in opening, on a post from the base). Each piece is kept only where it touches nothing but what it holds.

Spec (design['carrier']): {'surface': id, 'thickness_mm': 1.6, 'region': [[u0, v0], [u1, v1]] (default: the surface's),
'spacing_mm': 30, 'max_reach_mm': 40, 'wall_mm': 1.6, 'play_mm': 0.3, 'nest_height_mm': 4, 'parts': [ids] (default: the
parts placed on that surface), 'wires': [ids] (default: all)}."""
import numpy as np
from .spec import evec
from . import geometry as G


def _box_manifold(lo, hi):
    import manifold3d as m3
    lo = np.asarray(lo, float); hi = np.asarray(hi, float)
    return m3.Manifold.cube((hi - lo).tolist()).translate(lo.tolist())


def _cyl(p0, p1, r, n=24):
    import manifold3d as m3
    p0 = np.asarray(p0, float); p1 = np.asarray(p1, float); d = p1 - p0; L = float(np.linalg.norm(d))
    c = m3.Manifold.cylinder(L, r, r, n)
    z = d / L
    x = np.array([1.0, 0, 0]) if abs(z[0]) < 0.9 else np.array([0, 1.0, 0]); x = x - (x @ z) * z; x /= np.linalg.norm(x); y = np.cross(z, x)
    M = np.column_stack([x, y, z, p0])
    return c.transform(M.tolist())


def _pt_box_dist(P, lo, hi):
    d = np.maximum(np.maximum(lo[None, :] - P, P - hi[None, :]), 0.0)
    return np.sqrt((d ** 2).sum(1))


def build(design, scene, poses, routes, spec=None, log=print):
    spec = dict(dict(thickness_mm=1.6, spacing_mm=30.0, max_reach_mm=40.0, wall_mm=1.6, play_mm=0.3, nest_height_mm=4.0, clip_depth_mm=5.0), **(spec or design.carrier or {}))
    surf = design.surfaces[spec['surface']]
    k, s = surf.k, surf.sign
    u, v = surf.uv
    reg = spec.get('region') or [surf.lo.tolist(), surf.hi.tolist()]
    t = float(spec['thickness_mm']); play = float(spec['play_mm']); wall = float(spec['wall_mm'])
    base_lo = np.zeros(3); base_hi = np.zeros(3)
    base_lo[u], base_hi[u] = reg[0][0], reg[1][0]; base_lo[v], base_hi[v] = reg[0][1], reg[1][1]
    a, b = surf.at, surf.at + s * t
    base_lo[k], base_hi[k] = min(a, b), max(a, b)
    top = surf.at + s * t
    pieces = [('base', _box_manifold(base_lo, base_hi), base_lo, base_hi, None)]
    report = dict(surface=surf.id, nests=[], clips={}, skipped=[])
    # nests round the parts standing on the surface
    parts = spec.get('parts') or [c for c, p in poses.items() if p.surface == surf.id]
    for cid in sorted(parts):
        comp = design.comps[cid]; lo, hi = poses[cid].box(*comp.local_box())
        hn = min(float(spec['nest_height_mm']), 0.5 * (hi[k] - lo[k]))
        olo, ohi = lo - play - wall, hi + play + wall
        ilo, ihi = lo - play, hi + play
        z0, z1 = (top, top + s * hn)
        olo[k], ohi[k] = min(z0, z1), max(z0, z1); ilo[k], ihi[k] = olo[k] - 1, ohi[k] + 1
        ring = _box_manifold(olo, ohi) - _box_manifold(ilo, ihi)
        # openings where the part's wires leave (the room each pin needs)
        for pid, pin in comp.pins.items():
            p = poses[cid].world(pin.at); d = poses[cid].wdir(pin.dir)
            if abs(d[k]) > 0.9:
                continue
            r = max([w.r for w in design.wires if (cid, pid) in (w.a, w.b)] or [1.0]) + 1.0
            elo = np.minimum(p, p + d * 12) - r; ehi = np.maximum(p, p + d * 12) + r
            elo[k], ehi[k] = olo[k] - 1, ohi[k] + 1
            ring = ring - _box_manifold(elo, ehi)
        pieces.append(('nest:' + cid, ring, olo, ohi, cid))
        report['nests'].append(cid)
    # clips under the wires
    wires = spec.get('wires') or [w.id for w in design.wires]
    wmap = {w.id: w for w in design.wires}
    for wid in wires:
        rt = routes.get(wid)
        if rt is None or rt.status != 'routed':
            continue
        w = wmap[wid]; got = []
        for sec in rt.secs:
            if sec[0] != 'L':
                continue
            p0, p1 = sec[1], sec[2]; L = float(np.linalg.norm(p1 - p0)); dvec = G.unit(p1 - p0)
            if L < 2 * float(spec['clip_depth_mm']) + 6 or abs(dvec[k]) > 0.2:
                continue
            # stations every 2 mm along the run (not within a clip's depth + 3 mm of its ends), taken greedily
            # spacing apart: the first one that fits from each end inwards
            dep0 = float(spec['clip_depth_mm']) / 2 + 3.0
            stations = [p0 + dvec * t for t in np.arange(dep0, L - dep0 + 1e-9, 2.0)]
            taken = []
            for c in stations:
                if any(np.linalg.norm(c - q) < float(spec['spacing_mm']) for q in taken):
                    continue
                reach = s * (c[k] - top) - w.r
                if reach < 0.5 or reach > float(spec['max_reach_mm']):
                    continue
                if not (base_lo[u] + 3 < c[u] < base_hi[u] - 3 and base_lo[v] + 3 < c[v] < base_hi[v] - 3):
                    continue
                across = np.cross(evec(k), dvec); across /= max(1e-9, np.linalg.norm(across))
                half = w.r + play + wall
                dep = float(spec['clip_depth_mm'])
                # the clip's box: from the base top to the wire's centre plus a wall's worth over it, 'dep' along the wire
                corners = []
                for sa in (-half, half):
                    for sb in (-dep / 2, dep / 2):
                        for hk in (top, c[k] + s * (w.r * 0.35)):
                            q = c + across * sa + dvec * sb; q = q.copy(); q[k] = hk; corners.append(q)
                corners = np.array(corners); clo, chi = corners.min(0), corners.max(0)
                # it may touch nothing but its own wire: other wires (exact), parts and obstacles (grid)
                ok = True
                for oid, ort in routes.items():
                    if oid == wid or ort.status != 'routed':
                        continue
                    if np.min(_pt_box_dist(ort.samples, clo, chi)) < ort.wire.r + 0.3:
                        ok = False; break
                if ok:
                    for cid2, p2 in poses.items():
                        lo2, hi2 = p2.box(*design.comps[cid2].local_box())
                        if np.all(chi > lo2 - 0.3) and np.all(clo < hi2 + 0.3):
                            ok = False; break
                if ok:
                    hit = scene.hits(clo[None, :], chi[None, :], own_gap=0.3, base=(k, -s))[0]
                    ok = hit == 0
                if not ok:
                    continue
                body = _box_manifold(clo, chi)
                bore = _cyl(c - dvec * (dep / 2 + 1), c + dvec * (dep / 2 + 1), w.r + play)
                # the snap-in mouth: 0.8 of the wire's width, from the far side
                mq = np.array([c + across * sa_ + dvec * sb_ for sa_ in (-0.8 * w.r, 0.8 * w.r) for sb_ in (-(dep / 2 + 1), dep / 2 + 1)])
                mlo, mhi = mq.min(0), mq.max(0)
                mlo[k], mhi[k] = (min(c[k], c[k] + s * 50), max(c[k], c[k] + s * 50))
                clip = body - bore - _box_manifold(mlo, mhi)
                cid_ = 'C%d' % (sum(len(v) for v in report['clips'].values()) + len(got) + 1)
                pieces.append(('clip:' + cid_, clip, clo, chi, wid))
                got.append(dict(id=cid_, at=c.round(2).tolist(), along=dvec.round(3).tolist(), reach_mm=round(float(reach), 1)))
                taken.append(c)
        if got:
            report['clips'][wid] = got
    total = None
    for _, m, _, _, _ in pieces:
        total = m if total is None else total + m
    report['pieces'] = len(pieces); report['volume_mm3'] = round(float(total.volume()), 1)
    report['clip_count'] = sum(len(v) for v in report['clips'].values())
    return total, report


def mesh_of(man):
    m = man.to_mesh()
    return np.asarray(m.vert_properties, float)[:, :3], np.asarray(m.tri_verts, np.int64)


def write_stl(path, V, F):
    """binary STL"""
    import struct
    with open(path, 'wb') as fh:
        fh.write(b'Own Everything wiring carrier'.ljust(80, b' '))
        fh.write(struct.pack('<I', len(F)))
        for f in F:
            a, b, c = V[f[0]], V[f[1]], V[f[2]]
            n = np.cross(b - a, c - a); nn = np.linalg.norm(n); n = n / nn if nn > 0 else n
            fh.write(struct.pack('<12fH', *n, *a, *b, *c, 0))
