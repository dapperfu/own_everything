"""solve.py - the whole pipeline: place, route, audit, then the outputs (cables, carrier, schematic, cut list, steps).

    python -m wiring design.json out/        (run from v10/)

The result is a function of the design file and this code only: the same input gives the same output, byte for byte."""
import hashlib
import json
import os
import time
import numpy as np
from . import spec as S
from .scene import Scene
from .place import place
from .route import Router
from . import geometry as G
from . import outputs as O
from . import schematic as SCH
from . import carrier as CAR

VERSION = 'wiring 1.0'


def design_key(d):
    h = hashlib.sha256(json.dumps(d, sort_keys=True, default=str).encode())
    here = os.path.dirname(os.path.abspath(__file__))
    for f in sorted(os.listdir(here)):
        if f.endswith('.py'):
            h.update(open(os.path.join(here, f), 'rb').read())
    return h.hexdigest()[:16]


class Result:
    def __init__(self):
        self.poses = None; self.routes = None; self.audit = None; self.cut = None; self.steps = None; self.carrier = None
        self.place_report = None; self.files = {}; self.key = None; self.ok = False; self.seconds = 0.0


def solve(src, out=None, log=print, fixed_poses=None):
    t0 = time.time()
    raw = src if isinstance(src, dict) else json.load(open(src))
    design = S.load(src)
    res = Result(); res.key = design_key(raw)
    log('wiring: %s (%d parts, %d wires, grid %.2f mm)' % (design.name, len(design.comps), len(design.wires), design.h))
    scene = Scene(design)
    design.extra_room = {}
    tries = []
    best = None
    for attempt in range(int(design.search.get('attempts', 3))):
        if fixed_poses:
            poses, rep = fixed_poses, dict(note='poses given')
        else:
            poses, rep = place(design, scene, log=log)
        res.place_report = rep
        if poses is None:
            break
        router = Router(design, scene, poses, log=log)
        routes = router.run(max_rips=int(design.search.get('max_rips', 4)))
        audit = router.audit()
        tries.append(dict(attempt=attempt + 1, failed=audit['failed'], overlaps=len(audit['wire_overlaps']), extra_room=dict(design.extra_room)))
        score = (len(audit['failed']) + len(audit['wire_overlaps']), attempt)
        if best is None or score < best[0]:
            best = (score, poses, rep, routes, audit)
        if not audit['failed'] or fixed_poses:
            break
        # a wire with no legal path: give the pins at its two ends more room and place again
        for wid in audit['failed']:
            w = next(x for x in design.wires if x.id == wid)
            for c, p_ in (w.a, w.b):
                if design.comps[c].fixed is None:
                    k = '%s.%s' % (c, p_); design.extra_room[k] = design.extra_room.get(k, 0.0) + 4.0
        log('wiring: %d wires without a path: placing again with more room at their pins %s' % (len(audit['failed']), sorted(design.extra_room)))
    if best is not None:                                              # (the attempt with the fewest wires left without a path)
        _, poses, rep, routes, audit = best
    res.place_report = dict(rep or {}, attempts=tries)
    if poses is None:
        log('wiring: NO LAYOUT: ' + '; '.join(rep['failed']))
        res.seconds = time.time() - t0
        if out:
            _write(out, design, res, scene)
        return res
    res.poses = poses
    res.routes = routes
    res.audit = audit
    res.cut = O.cut_list(design, routes)
    if design.carrier and design.carrier.get('surface') in design.surfaces:
        try:
            man, crep = CAR.build(design, scene, poses, routes, log=log)
            res.carrier = dict(report=crep, manifold=man)
        except Exception as e:                                        # (a carrier that cannot be built is reported, not hidden)
            res.carrier = dict(report=dict(error=str(e)), manifold=None)
    res.steps = O.steps(design, poses, routes, (res.carrier or {}).get('report'))
    a = res.audit
    res.ok = not a['failed'] and not a['wire_overlaps'] and not a['bend_violations']
    res.seconds = time.time() - t0
    log('wiring: %s in %.0f s: %d wires routed, %d failed, %d overlaps, %d bend problems' % (
        'OK' if res.ok else 'NOT OK', res.seconds, sum(r.status == 'routed' for r in routes.values()), len(a['failed']), len(a['wire_overlaps']), len(a['bend_violations'])))
    if out:
        _write(out, design, res, scene)
    return res


def route_record(rt):
    if rt.status != 'routed':
        return dict(status=rt.status, reason=rt.reason)
    return dict(status='routed', method=rt.method, length_mm=round(rt.length, 2), points=np.round(rt.pts, 3).tolist(), radii=np.round(rt.radii, 3).tolist(),
                od_mm=rt.wire.od, rips=rt.rips, items=getattr(rt, 'items', {}) or {})


def _write(out, design, res, scene):
    os.makedirs(out, exist_ok=True)
    doc = dict(version=VERSION, key=res.key, name=design.name, ok=res.ok, seconds=round(res.seconds, 1), placement=res.place_report)
    if res.poses:
        doc['parts'] = {}
        for c, p in sorted(res.poses.items()):
            comp = design.comps[c]; lo, hi = p.box(*comp.local_box())
            doc['parts'][c] = dict(pose=p.as_dict(), box=[lo.round(3).tolist(), hi.round(3).tolist()],
                                   pins={k: dict(at=p.world(pin.at).round(3).tolist(), dir=np.round(p.wdir(pin.dir), 4).tolist(), label=pin.label) for k, pin in sorted(comp.pins.items())},
                                   **({'cad': comp.cad} if comp.cad else {}))          # (12 Dec) the guide and the schematic show that CAD part
    if res.routes:
        doc['wires'] = {k: route_record(rt) for k, rt in sorted(res.routes.items())}
        doc['audit'] = res.audit
        doc['cut_list'] = res.cut
        doc['steps'] = res.steps
        if res.carrier:
            doc['carrier'] = res.carrier['report']
        # files
        V_all, F_all = [], []; off = 0
        for k, rt in sorted(res.routes.items()):
            if rt.status != 'routed':
                continue
            V, F = G.tube_mesh(G.sample(rt.secs, 0.5)[0], rt.wire.r, k=16)
            V_all.append(V); F_all.append(F + off); off += len(V)
        if V_all:
            CAR.write_stl(os.path.join(out, 'cables.stl'), np.vstack(V_all), np.vstack(F_all)); res.files['cables'] = 'cables.stl'
        if res.carrier and res.carrier.get('manifold') is not None:
            V, F = CAR.mesh_of(res.carrier['manifold'])
            CAR.write_stl(os.path.join(out, 'carrier.stl'), V, F); res.files['carrier'] = 'carrier.stl'
        open(os.path.join(out, 'cut_list.csv'), 'w').write(O.cut_csv(res.cut)); res.files['cut_list'] = 'cut_list.csv'
        cv = SCH.draw(design, res.routes, res.cut, design.name, design.d.get('subtitle', ''))
        open(os.path.join(out, 'schematic.svg'), 'w').write(cv.svg(design.name)); res.files['schematic_svg'] = 'schematic.svg'
        cv.pdf(os.path.join(out, 'schematic.pdf'), design.name); res.files['schematic_pdf'] = 'schematic.pdf'
    doc['files'] = res.files
    with open(os.path.join(out, 'result.json'), 'w') as fh:
        json.dump(doc, fh, indent=1, sort_keys=True)
