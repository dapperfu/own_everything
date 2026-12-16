"""check8_holes.py — every screw, pin and axle against every part it is meant to hold.
For each hole: where the axis passes through the part, the edge distance (hole centre -> nearest outer edge or other hole) in the plate's section, and for tapped holes the
thread's depth. Rules: e >= 1.5 d (a smaller 'k_e' beside a hole states its reason), threads at least 1.0 d deep (1.5 d where no torque limit is set: study/threads8.py checks
every loaded thread in 6061 at its torque), captive-nut cut-outs ('tee'): at least 2.5 mm of metal beside them, the nut's flange on at least 2 x 4 mm of metal, the screw at
least 1 mm past the nut. A screw whose axis does not meet the part it claims to hold FAILS, and so does a hole that was never cut. Every nut: the screw comes out at least
0.7 mm past it and its end's chamfer, (d - d3) / 2, plus 0.2 (nylocs 1 mm). Writes ../out/holes8.json."""
import math, json, os, sys, time
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cadquery as cq
from cadquery import Vector as V
from cad8_base import TAP
from OCP.BRepExtrema import BRepExtrema_DistShapeShape
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeVertex
from OCP.gp import gp_Pnt
from OCP.BRepClass3d import BRepClass3d_SolidClassifier
from OCP.TopAbs import TopAbs_IN, TopAbs_ON

ENG = {'steel': 1.0, 'st235': 1.0, 'al5052': 1.5, 'al6061': 1.0}


_CLS = {}
def _classifiers(pid, shape):
    if pid not in _CLS:
        sols = shape.Solids() if hasattr(shape, 'Solids') else [shape]
        _CLS[pid] = [BRepClass3d_SolidClassifier(s_.wrapped) for s_ in sols]
    return _CLS[pid]


def _inside_any(cls, p):
    for c in cls:
        c.Perform(gp_Pnt(*p), 1e-4)
        if c.State() in (TopAbs_IN, TopAbs_ON): return True
    return False


def _basis(a):
    a = np.asarray(a, float); a = a / np.linalg.norm(a)
    r = np.array([1.0, 0, 0]) if abs(a[0]) < 0.9 else np.array([0, 1.0, 0])
    u = np.cross(a, r); u /= np.linalg.norm(u); v = np.cross(a, u)
    return a, u, v


def extent_along(shape, p0, a, r_wall, t_range, need=5, pid=None):
    """stations t (p0 + a t) where the material exists just outside the hole wall (radius r_wall) in >= need of 8 directions"""
    a, u, v = _basis(a)
    cls = _classifiers(pid, shape)
    bb = shape.BoundingBox()
    corners = np.array([[x, y, z] for x in (bb.xmin, bb.xmax) for y in (bb.ymin, bb.ymax) for z in (bb.zmin, bb.zmax)])
    proj = (corners - np.asarray(p0)) @ a
    lo, hi = max(t_range[0], proj.min() - 0.5), min(t_range[1], proj.max() + 0.5)
    if hi <= lo: return []
    ts = np.arange(lo, hi + 1e-9, 0.25)
    inside = []
    for t in ts:
        c = np.asarray(p0) + a * t
        n = 0
        for k in range(8):
            q = c + (u * math.cos(k * math.pi / 4) + v * math.sin(k * math.pi / 4)) * r_wall
            if _inside_any(cls, q): n += 1
        inside.append(n >= need)
    segs = []; cur = None
    for t, ins in zip(ts, inside):
        if ins and cur is None: cur = [t, t]
        elif ins: cur[1] = t
        elif cur is not None: segs.append(cur); cur = None
    if cur is not None: segs.append(cur)
    return segs


def axis_blocked(shape, p0, a, t0, t1, pid):
    """first station t in [t0, t1] where the hole's own axis (and a ring at 0.3 mm round it) is inside the part's material: the hole is not there"""
    a, u, v = _basis(a)
    cls = _classifiers(pid, shape)
    for t in np.arange(t0 + 0.3, t1 - 0.3 + 1e-9, 0.5):
        c = np.asarray(p0) + a * t
        if _inside_any(cls, c) and sum(_inside_any(cls, c + (u * math.cos(k * math.pi / 2) + v * math.sin(k * math.pi / 2)) * 0.3) for k in range(4)) >= 3:
            return float(t)
    return None


def _ring_in(cls, c, u, v, r, need, n=8):
    k_in = 0
    for k in range(n):
        q = c + (u * math.cos(2 * k * math.pi / n) + v * math.sin(2 * k * math.pi / n)) * r
        if _inside_any(cls, q): k_in += 1
    return k_in >= need


def face_between(shape, pid, p0, a, r, t_in, t_out, need=5):
    """exact station of the part's face on the hole axis, bisected between t_in (material round the hole) and t_out (none)"""
    a, u, v = _basis(a); cls = _classifiers(pid, shape); p0 = np.asarray(p0, float)
    for _ in range(14):
        tm = 0.5 * (t_in + t_out)
        if _ring_in(cls, p0 + a * tm, u, v, r, need): t_in = tm
        else: t_out = tm
    return 0.5 * (t_in + t_out)


def hole_radius(shape, pid, c, a, r_max=25.0):
    """the hole's inscribed radius round the axis at c: largest r whose ring (16 directions, normal to a) touches no material of the part"""
    a, u, v = _basis(a); cls = _classifiers(pid, shape); c = np.asarray(c, float)
    clear = lambda r: not any(_inside_any(cls, c + (u * math.cos(k * math.pi / 8) + v * math.sin(k * math.pi / 8)) * r) for k in range(16))
    if not clear(0.05): return 0.0
    # walk outwards to the first ring that touches material, then bisect (28 Nov (2): bisecting straight between 0.05 and r_max read Ø50 on a
    # small bracket, whose material lies wholly inside r 25 - the ring at r_max touched nothing)
    lo = 0.05
    while lo + 0.25 < r_max and clear(lo + 0.25): lo += 0.25
    if lo + 0.25 >= r_max: return r_max
    hi = lo + 0.25
    for _ in range(16):
        m = 0.5 * (lo + hi)
        if clear(m): lo = m
        else: hi = m
    return lo


def hole_size_rule(role, d, hole_d, spec=None):
    """(ok, why) for the hole's measured diameter: 28 Nov, the bulkhead's PEM holes were cut Ø6.6 (an M6 clearance) where the SP-M6-2 needs Ø8.75"""
    from cad8_base import TAP, PEM
    if role in ('clr', 'slot'):
        return (hole_d >= d + 0.2, 'hole Ø%.2f is no clearance for M%g (needs >= Ø%.1f)' % (hole_d, d, d + 0.2))
    if role == 'tap':
        lo, hi = TAP[int(d)] - 0.15, TAP[int(d)] + 0.25
        return (lo <= hole_d <= hi, 'tap hole Ø%.2f, the M%g tap drill is Ø%.1f' % (hole_d, d, TAP[int(d)]))
    if role == 'pem':
        if spec is None: return (False, 'no PEM nut on this screw')
        lo, hi = PEM[spec]['hole'] - 0.01, PEM[spec]['hole'] + 0.08
        return (lo <= hole_d <= hi, 'PEM hole Ø%.2f, %s needs Ø%.2f +0.08' % (hole_d, spec, PEM[spec]['hole']))
    if role in ('pin', 'lug'):
        return (d - 0.01 <= hole_d <= d + 0.6, 'pin hole Ø%.2f for a Ø%g pin' % (hole_d, d))
    if role == 'ream':                                   # machined under size, reamed H7 through the clamped stack at assembly
        return (d - 0.5 <= hole_d <= d - 0.15, 'hole Ø%.2f to ream to Ø%g H7: needs Ø%.1f..%.2f as machined' % (hole_d, d, d - 0.5, d - 0.15))
    return (True, '')


def edge_distance(shape, c, a, r_hole, slot_wire_gap=False):
    """section the part with a thin disk at c (normal a); return the distance from c to the nearest boundary that is not this hole"""
    a, u, v = _basis(a)
    disk = cq.Solid.makeCylinder(90.0, 0.2, V(*(np.asarray(c) - a * 0.1)), V(*a))
    try:
        sec = shape.intersect(disk)
    except Exception:
        return None
    faces = [f for f in sec.Faces() if abs(abs(f.normalAt().dot(V(*a))) - 1.0) < 1e-3]
    if not faces: return None
    f = min(faces, key=lambda f_: abs((f_.Center() - V(*c)).dot(V(*a)) + 0.1))
    vx = BRepBuilderAPI_MakeVertex(gp_Pnt(*c)).Vertex()
    best = None; outer = None; holes_ = None
    ow = f.outerWire()
    for w in f.Wires():
        dd = BRepExtrema_DistShapeShape(vx, w.wrapped); dd.Perform()
        d = dd.Value()
        # this hole's own wire: closed round the centre at ~r_hole
        bb = w.BoundingBox()
        if bb.xmin - 0.25 <= c[0] <= bb.xmax + 0.25 and bb.ymin - 0.25 <= c[1] <= bb.ymax + 0.25 and bb.zmin - 0.25 <= c[2] <= bb.zmax + 0.25 and \
                max(bb.xlen, bb.ylen, bb.zlen) < 2 * r_hole + 14.0 and d < r_hole + 1.5:
            continue                                         # this hole's own wire (a round hole or a slot round the axis)
        if w.isSame(ow): outer = d
        else: holes_ = d if holes_ is None else min(holes_, d)
    if slot_wire_gap:
        own = [w for w in f.Wires() if not w.isSame(ow)]
        # the slot's own wire = the inner wire closest to the centre; gap = its distance to the nearest other wire (incl. the outer one)
        if own:
            dists = []
            for w in own:
                dd = BRepExtrema_DistShapeShape(vx, w.wrapped); dd.Perform(); dists.append(dd.Value())
            sw = own[int(np.argmin(dists))]
            g = None
            for w in f.Wires():
                if w.isSame(sw): continue
                dd = BRepExtrema_DistShapeShape(sw.wrapped, w.wrapped); dd.Perform()
                g = dd.Value() if g is None else min(g, dd.Value())
            return outer, g
    return outer, holes_


def nut_engagement(parts):
    """each nut (proto nyloc_M*): its bolt (the screw in its allow list) must end >= 1 mm past the nut's top face"""
    import cadlib as L, cad8_base as CB
    P = {p.id: p for p in parts}; STOPS = {h['fid'] for h in CB.HOLES if h.get('sk') == 'stop'}
    out = []
    for p in parts:
        kind = (p.proto or '').split('_')[0]
        if kind not in ('nyloc', 'hnut', 'tnut', 'fnut'): continue
        d = int(p.proto.split('_M')[1]); m = {'nyloc': lambda: L.DIN985[d][1], 'hnut': lambda: L.ISO4032[d][1], 'tnut': lambda: L.DIN439[d][1], 'fnut': lambda: L.ISO4161[d][2]}[kind]()
        bolts = [P[a] for a in p.allow if a in P and P[a].proto and P[a].proto.split('_')[0] in ('shcs', 'bhcs', 'bhcsf', 'fhcs', 'lhcs', 'hbolt')]
        if not bolts: bolts = [q for q in parts if q.proto and p.id in q.allow and q.proto.split('_')[0] in ('shcs', 'bhcs', 'bhcsf', 'fhcs', 'lhcs', 'hbolt')]
        if not bolts:
            out.append(dict(fid=p.id, part='(bolt)', role='nut', d=float(d), ok=False, why='no bolt found for this nut')); continue
        b = bolts[0]
        Tn = p.loc.wrapped.Transformation(); Tb = b.loc.wrapped.Transformation()
        on = np.array([Tn.TranslationPart().X(), Tn.TranslationPart().Y(), Tn.TranslationPart().Z()]); an = np.array([Tn.Value(1, 3), Tn.Value(2, 3), Tn.Value(3, 3)])
        ob = np.array([Tb.TranslationPart().X(), Tb.TranslationPart().Y(), Tb.TranslationPart().Z()]); ab = np.array([Tb.Value(1, 3), Tb.Value(2, 3), Tb.Value(3, 3)])
        Lb = float(b.proto.split('x')[1])
        tip = ob - ab * Lb                                   # the shank runs along -normal from the head's bearing point (countersunk: from the head's top)
        top = on + an * m
        past = float((tip - top) @ an)
        if b.id in STOPS:                                     # the wheel's stops: the outer nut's face meets the rail, so its bolt must not stick out. The push goes from nut to nut, not through the thread: 0.6 d of it is enough
            fa, fb = sorted(float((ob - q) @ ab) for q in (on, top)); eng = min(Lb, fb) - fa
            far = max(float((ob - np.array([x.TranslationPart().X(), x.TranslationPart().Y(), x.TranslationPart().Z()]) - w * np.array([x.Value(1, 3), x.Value(2, 3), x.Value(3, 3)])) @ ab)
                      for x in (P[a].loc.wrapped.Transformation() for a in b.allow if a in P and (P[a].proto or '').startswith('fnut_')) for w in (0.0, m)); ok = eng >= 0.6 * d - 0.02 and Lb <= far + 0.02
            out.append(dict(fid=b.id, part=p.id, role='nut', d=float(d), depth=round(eng, 2), ok=ok, why='' if ok else 'stop: %.1f mm of thread in the nut (needs %.1f), tip %.1f mm past the last nut' % (eng, 0.6 * d, Lb - far))); continue
        # (10 Dec, order review fasteners:F9) a screw's end is chamfered to below its minor diameter at about 45 degrees (ISO 4753): its full thread starts (d - d3) / 2 from the tip.
        #   It must start past the nut's top face, so every thread of the nut carries: past >= (d - d3) / 2 + 0.2, at least 0.7 (this docstring's rule; the code passed 0.35 until 10 Dec,
        #   which let the strut tip's M6 x 16 end 0.4 mm past a flange nut that runs at 89 % of its proof load). Nylon-insert nuts: 1 mm, their ring needs the full thread
        import screws8 as S8_
        lim = 1.0 if kind == 'nyloc' else max(0.7, (d - S8_.D3[d]) / 2.0 + 0.2) if d in S8_.D3 else 0.7
        hb_ = next((h for h in CB.HOLES if h['fid'] == b.id), {})
        if hb_.get('nut_past_min') is not None: lim = hb_['nut_past_min']          # a stated reason beside the screw (as k_e): e.g. a nut far below its proof load
        ok = past >= lim - 0.02
        out.append(dict(fid=b.id, part=p.id, role='nut', d=float(d), depth=round(past, 2), ok=ok,
                        why='' if ok else 'the bolt ends %.2f mm %s the nut\'s top (needs >= %.2f past it)' % (abs(past), 'inside' if past < 0 else 'past', lim)))
    return out


def pem_spec(nut):
    from cad8_base import PEM
    return next((k for k in PEM if k in nut.name), None)


def pem_engagement(parts, holes):
    """each screw into a PEM self-clinching nut. The nut's body stands on the sheet's far face (the screw comes through the sheet first) and its
    thread runs from A inside the sheet to T above it: the screw must reach the body's top (>= 90 %% of the thread: at most 0.5 mm short),
    the sheet must be at least the shank code's minimum, and the modelled nut must sit there (28 Nov: the bulkhead's SP-M6-2 were 0.02 mm
    placeholder discs and their M6 x 6 screws ended at the sheet's far face, on 2 of the nut's 6.3 mm of thread)."""
    from cad8_base import PEM
    P = {p.id: p for p in parts}
    out = []
    for h in holes:
        sheets = [pid for pid, r in h['parts'].items() if r == 'pem']
        if not sheets: continue
        sid = sheets[0]; f_ = P.get(h['fid'])
        nut = [P[x] for x in (f_.allow if f_ else []) if x in P and (P[x].bom or '').startswith('pem')]
        row = dict(fid=h['fid'], part=nut[0].id if nut else sid, role='pem-nut', d=h['d'])
        if not nut:
            out.append(dict(row, ok=False, why='no PEM nut part on this screw (missing from the model and the parts list)')); continue
        spec = pem_spec(nut[0])
        if spec is None:
            out.append(dict(row, ok=False, why='PEM nut %s: its type is not in the PEM table' % nut[0].id)); continue
        s = PEM[spec]
        a_sh = -np.asarray(h['a'], float); p0 = np.asarray(h['p'], float); Ls = h['L']
        r_ring = s['hole'] / 2 + 0.45
        segs = extent_along(P[sid].shape, p0, a_sh, r_ring, (-2.0, Ls + 8.0), need=5, pid=sid)
        if not segs:
            out.append(dict(row, ok=False, why='the screw axis does not pass through %s' % sid)); continue
        t0, t1 = max(segs, key=lambda q: q[1] - q[0])
        near = face_between(P[sid].shape, sid, p0, a_sh, r_ring, t0, t0 - 0.25)
        far = face_between(P[sid].shape, sid, p0, a_sh, r_ring, t1, t1 + 0.25)
        thick = far - near; top = far + s['T']; short = top - Ls
        # where the modelled nut actually is along the axis (its body ring, just outside the thread)
        nsegs = extent_along(nut[0].shape, p0, a_sh, TAP[s['d']] / 2 + 0.4, (-2.0, Ls + 12.0), need=5, pid=nut[0].id)
        n0, n1 = (min(q[0] for q in nsegs), max(q[1] for q in nsegs)) if nsegs else (None, None)
        why = []
        if short > 0.5: why.append('the screw ends %.1f mm below the nut\'s top: %.1f of its %.1f mm of thread' % (short, max(0.0, Ls - (far - s['A'])), s['A'] + s['T']))
        if thick < s['tmin'] - 0.01: why.append('sheet %.2f mm < the %s minimum %.2f' % (thick, spec, s['tmin']))
        if s['A'] > thick + 0.01: why.append('shank %.2f longer than the sheet %.2f' % (s['A'], thick))
        if n0 is None or abs(n0 - (far - s['A'])) > 0.35 or abs(n1 - top) > 0.35:
            why.append('modelled nut at %s mm along the screw, the %s belongs at %.1f .. %.1f' % ('none' if n0 is None else '%.1f .. %.1f' % (n0, n1), spec, far - s['A'], top))
        out.append(dict(row, spec=spec, sheet=sid, sheet_t=round(thick, 2), depth=round(min(Ls, top) - (far - s['A']), 2), past=round(-short, 2),
                        ok=not why, why='; '.join(why)))
    return out


def run(parts, holes):
    P = {p.id: p for p in parts}
    out = []
    for h in holes:
        a_out = np.asarray(h['a'], float)
        if h['kind'] == 'pin':
            a_sh, p0, Ls = a_out, np.asarray(h['p'], float), h['L']
        else:
            a_sh, p0, Ls = -a_out, np.asarray(h['p'], float), h['L']
        d = h['d']
        for pid, role in h['parts'].items():
            if pid not in P:
                out.append(dict(fid=h['fid'], part=pid, role=role, d=d, ok=False, why='part %s not in the model' % pid)); continue
            part = P[pid]
            if role in ('tee', 'hang'):                        # captive nuts: tee_checks(); the pan's keyholes: study/dfm8.py
                continue
            if role == 'buy':                                  # thread in a bought part (motor face etc.): position only, checked by collide7
                out.append(dict(fid=h['fid'], part=pid, role=role, d=d, ok=True, why='thread in a bought part')); continue
            r_wall = {'tap': d / 2 * 0.80, 'tap10': 4.25 + 0.4, 'pem': {4: 2.7, 5: 3.2, 6: 4.4}.get(int(d), d / 2 + 1.0) + 0.1, 'slot': d / 2 + 1.7}.get(role, d / 2 + 0.6)   # slot: up to ±1 mm across
            if (h.get('hd') or {}).get(pid): r_wall = h['hd'][pid] / 2 + 0.1             # a hole made bigger on purpose
            segs = extent_along(part.shape, p0, a_sh, r_wall + 0.35, (-2.0, Ls + 2.0), need=2 if role == 'slot' else 5, pid=pid)
            if not segs:
                out.append(dict(fid=h['fid'], part=pid, role=role, d=d, ok=False, why='the axis does not pass through this part')); continue
            t0, t1 = max(segs, key=lambda s: s[1] - s[0])
            depth = t1 - t0 + 0.25
            if role.startswith('tap'): depth = min(t1 + 0.25, Ls) - max(t0, 0.0)     # thread engagement ends at the screw's tip (the search runs 2 mm past it)
            c = p0 + a_sh * (0.5 * (t0 + t1))
            r_own = r_wall if role.startswith('tap') or (h.get('hd') or {}).get(pid) else (d / 2 + 0.3 if role != 'slot' else d / 2 + 4.0)
            res = edge_distance(part.shape, c, a_sh, r_own, slot_wire_gap=(role == 'slot'))
            e, eh = res if res is not None else (None, None)
            if role == 'slot' and eh is not None: eh = eh + r_own        # stored as a centre distance below
            mat = part.mat or 'steel'
            ok = True; why = []
            tb = axis_blocked(part.shape, p0, a_sh, max(t0, 0.0), min(t1, Ls), pid) if role != 'pin' or Ls > 0 else None
            if tb is not None: ok = False; why.append('HOLE NOT CUT: the axis runs through solid %s at %.1f mm along the shank' % (pid, tb))
            k_e = 1.25 if role == 'lug' else 1.5                 # pin-loaded lugs (hinge knuckles): e/D 1.25 with the lug strength + FEA (page)
            if h.get('k_e'): k_e = h['k_e']                       # 30 Nov: a stated reason beside the hole (e.g. dowels loaded away from the near edge)
            if pid in h.get('k_e_of', {}): k_e = h['k_e_of'][pid]           # 30 Nov: the same, for one part of a hole through several
            if h.get('edge_tap') == pid: k_e = 1.0               # 29 Nov: tapped ALONG a plate's edge (deck screws into the rails' 10 mm top edges): no bearing
            # edge here, the distance is the wall round the thread: >= d/2 beyond the major diameter (M5 in 10 mm: 2.5 mm, hoop stress at 5 kN preload ~64 MPa)
            if e is None:
                ok = False; why.append('no section')
            elif e < k_e * d - 0.05:
                ok = False; why.append('edge distance %.1f < %.2f d (%.1f)' % (e, k_e, k_e * d))
            if eh is not None:
                lig = eh - r_own
                if lig < h.get('lig_min', max(0.5 * min(d, 12.0), 2.5)) - 0.05: ok = False; why.append('ligament to the next hole %.1f mm' % lig)     # 'lig_min': its reason stands beside the hole
            dt = h.get('td') or d; eng_min = h.get('eng')                                                     # thread size (a shoulder screw's thread is smaller than its shoulder)
            if role.startswith('tap'):
                need = (eng_min if eng_min else ENG.get(mat, 1.0)) * dt
                if depth < need - 0.3: ok = False; why.append('thread engagement %.1f < %.1f' % (depth, need))
            hole_d = None
            if role in ('clr', 'slot', 'tap', 'pem', 'pin', 'lug', 'csk', 'ream'):
                t_m = (t1 - 0.3) if role == 'csk' else 0.5 * (t0 + t1)      # countersunk: the through part, at the far face
                hole_d = 2 * hole_radius(part.shape, pid, p0 + a_sh * t_m, a_sh)
                spec = None
                if role == 'pem':
                    f_ = P.get(h['fid'])
                    nut = [P[x] for x in (f_.allow if f_ else []) if x in P and (P[x].bom or '').startswith('pem')]
                    spec = pem_spec(nut[0]) if nut else None
                ok_s, why_s = hole_size_rule('clr' if role == 'csk' else role, dt if role == 'tap' else d, hole_d, spec)
                if not ok_s: ok = False; why.append(why_s)
            out.append(dict(fid=h['fid'], part=pid, role=role, d=d, mat=mat, depth=round(depth, 2), e=None if e is None else round(e, 2),
                            e_over_d=None if e is None else round(e / d, 2), hole_gap=None if eh is None else round(eh - r_own, 2),
                            hole_d=None if hole_d is None else round(hole_d, 2), ok=ok, why='; '.join(why)))
    return out


def JS15(L):
    """half of IT15 for a screw's nominal length (ISO 4759-1 product grade A: length tolerance js15)"""
    for top, it in ((18.0, 0.70), (30.0, 0.84), (50.0, 1.00), (80.0, 1.20), (120.0, 1.40), (180.0, 1.60), (250.0, 1.85)):
        if L <= top: return it / 2.0
    return 1.05


def tee_checks():
    """every captive nut: metal beside its cut-out, what its flange sits on, the screw's tip past the nut"""
    import cad8_base as B, cadlib as L
    from shapely.geometry import Polygon, LineString, box as sbox
    from shapely.ops import unary_union
    out = []
    for t in B.TEES:
        q = B.plate_by(t['B']); A = B.plate_by(t['A']); d = t['d']; s_, dc, m, c = L.ISO4161[d]; T = B.TEE
        e2, o2, p2 = q.d2(t['e']), q.d2(t['out']), np.array(q.uv(t['p']))
        P_ = lambda a_, h: tuple(p2 + e2 * a_ - o2 * h)
        tw = 0.0 if t['csk'] or t['screw'].startswith('bhcs') else L.DIN125[d][2]
        reach = t['L'] - tw - A.t; past = reach - t['seat'] - m
        flat = q.flat(holes=True)
        pocket = Polygon([P_(-(dc + T['wf']) / 2, t['seat']), P_((dc + T['wf']) / 2, t['seat']), P_((dc + T['wf']) / 2, t['seat'] + m + T['hx']), P_(-(dc + T['wf']) / 2, t['seat'] + m + T['hx'])])
        # metal beside the nut's flange zone: grow the flange zone sideways until it leaves the plate
        side = {}
        for sg in (-1, 1):
            x0 = sg * (dc + T['wf']) / 2; w = 0.0
            for k in range(1, 60):
                strip = LineString([P_(x0 + sg * 0.25 * k, t['seat'] + 0.3), P_(x0 + sg * 0.25 * k, t['seat'] + c + T['cf'] - 0.3)])
                if flat.buffer(1e-6).contains(strip): w = 0.25 * k
                else: break
            side[sg] = w
        # the seat: metal under the flange, each side of the screw's slot
        seat_poly = [Polygon([P_(sg * (d + T['wc']) / 2, t['seat'] - 2.0), P_(sg * dc / 2, t['seat'] - 2.0), P_(sg * dc / 2, t['seat'] - 0.2), P_(sg * (d + T['wc']) / 2, t['seat'] - 0.2)]) for sg in (-1, 1)]
        frac = min(flat.intersection(sp).area / sp.area for sp in seat_poly)
        why = []
        if min(side.values()) < 2.45: why.append('only %.2f mm of metal beside the nut' % min(side.values()))
        if frac < 0.97: why.append('the nut\'s flange sits on only %.0f %% of its seat' % (100 * frac))
        if past < 1.0: why.append('the screw ends %.2f mm past the nut' % past)
        if t['seat'] < B.SEAT_MIN[d] - 1e-6: why.append('%.1f mm in front of the nut' % t['seat'])
        if t['csk']:          # (10 Dec, order review fasteners:F2) the DIN 7991 head sinks into its seat: at the largest seat (+0.3) and the smallest head, plus the screw's
            #   length tolerance (js15), the tip must stay inside the slot's room past the nominal tip (cad8_base.slot_end: 1.05 mm, the plain end's 1.2 counted as 1.05)
            sink = (B.TEE_CSK(d) + B.CSK_TOL - B.DIN7991_DK[d][1]) / 2.0; tol = JS15(t['L'])
            if sink + tol > 1.05 + 1e-6: why.append('the head sinks up to %.2f mm into its Ø%.2f seat: with the screw %.2f long the tip needs %.2f of the slot\'s 1.05 mm' % (sink, B.TEE_CSK(d), tol, sink + tol))
        out.append(dict(fid=t['screw'], part='%s/%s' % (t['A'], t['B']), role='tee', d=float(d), depth=round(t['seat'], 1), hole_gap=round(min(side.values()), 2), ok=not why, why='; '.join(why)))
    return out


if __name__ == '__main__':
    t0 = time.time()
    import cad8
    parts = cad8.build()
    from cad8_base import HOLES
    res = run(parts, HOLES) + nut_engagement(parts) + pem_engagement(parts, HOLES) + tee_checks()
    bad = [r for r in res if not r['ok']]
    for r in res:
        print('%-4s %-16s %-12s %-6s d %4.1f  depth %5s  e %6s  e/d %5s  lig %5s  %s' % ('OK' if r['ok'] else 'FAIL', r['fid'], r['part'], r['role'], r['d'], r.get('depth'), r.get('e'), r.get('e_over_d'), r.get('hole_gap'), r['why']))
    print('holes checked %d, failures %d, %.0f s' % (len(res), len(bad), time.time() - t0))
    json.dump(res, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'out', 'holes8.json'), 'w'), indent=1, default=float)
