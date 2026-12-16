"""spec.py - the input format of a wiring design (see README.md) and the objects built from it.

Units: mm, W, degC, A. Every component is a box in its own frame: x in [0, L], y in [0, W], z in [0, H]; its base
(z = 0) is the face that sits on a mounting surface. Rotations are quarter turns, so every placed component is an
axis-aligned box in the world (the reason the search is exact and fast)."""
import json
import math
import os
import numpy as np

AX = {'x': 0, 'y': 1, 'z': 2}
CLEARANCE = {'hard': 1.0, 'moving': 2.0, 'seal': 2.0, 'soft': 0.3}


def _v(a, n=3):
    a = np.asarray(a, float).reshape(-1)
    if a.shape != (n,):
        raise ValueError('expected %d numbers, got %r' % (n, a))
    return a


def axis_of(s):
    """'+y' / '-z' / [0,1,0] -> (axis index, sign)"""
    if isinstance(s, str):
        s = s.strip().lower(); sg = -1 if s.startswith('-') else 1
        return AX[s[-1]], sg
    v = _v(s); k = int(np.argmax(np.abs(v)))
    if abs(abs(v[k]) - 1) > 1e-9 or np.count_nonzero(np.abs(v) > 1e-9) != 1:
        raise ValueError('directions must be along an axis: %r' % (s,))
    return k, int(np.sign(v[k]))


def evec(k, s=1):
    e = np.zeros(3); e[k] = s; return e


class Pose:
    """local -> world: p_w = t + R @ p_l (R: columns are the local axes in the world)"""
    def __init__(self, R, t, surface=None, rot=0):
        self.R = np.asarray(R, float); self.t = np.asarray(t, float); self.surface = surface; self.rot = rot

    def world(self, p):
        return self.t + self.R @ np.asarray(p, float)

    def wdir(self, d):
        return self.R @ np.asarray(d, float)

    def box(self, lo, hi):
        c = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])], float)
        w = (self.R @ c.T).T + self.t
        return w.min(0), w.max(0)

    def as_dict(self):
        return dict(R=self.R.round(6).tolist(), t=self.t.round(4).tolist(), surface=self.surface, rot=self.rot)


class Pin:
    def __init__(self, cid, pid, d):
        self.cid, self.id = cid, pid
        self.at = _v(d['at']); self.dir = _v(d.get('dir', [0, 0, 1])); self.dir = self.dir / np.linalg.norm(self.dir)
        self.label = d.get('label', pid); self.stub = d.get('stub_mm'); self.kind = d.get('kind', 'terminal')
        self.lead = d.get('lead')                       # a factory pigtail: {'length_mm', 'od_mm', 'gauge'} (the wire from this pin is that lead)
        self.note = d.get('note', '')


class Component:
    def __init__(self, cid, d):
        self.id = cid; self.d = d
        self.name = d.get('name', cid); self.label = d.get('label', cid); self.role = d.get('role', 'part')
        self.cad = d.get('cad')                                      # (12 Dec) the CAD model's id of this part, when it is not this id (a kit whose model names it otherwise)
        self.size = _v(d['size'])
        self.pins = {k: Pin(cid, k, v) for k, v in d.get('pins', {}).items()}
        m = d.get('mount', {})
        self.fixed = None
        if 'fixed' in m:
            f = m['fixed']
            x = _v(f.get('x', [1, 0, 0])); z = _v(f.get('z', [0, 0, 1])); y = np.cross(z, x)
            self.fixed = Pose(np.column_stack([x, y, z]), _v(f['origin']), surface=f.get('surface'))
        self.surfaces = list(m.get('surfaces', []))
        self.pad = float(m.get('pad_mm', 0.0))
        self.rotations = list(m.get('rotations', [0, 90, 180, 270]))
        self.flip = bool(m.get('flip', False))                       # may it also lie on its top face?
        self.region = m.get('region')                                # optional world box the whole part must stay in
        self.float = m.get('float')                                  # free in a volume: {'region': [[..], [..]], 'axes': ['x', 'z'] (its length along)}
        self.step = float(m.get('step_mm', 0) or 0)
        h = d.get('heat', {})
        self.heat_W = float(h.get('W', 0.0)); self.max_C = float(h.get('max_C', 1e9)); self.R_case = float(h.get('R_case_KW', 0.0))
        self.sensitive = bool(h.get('sensitive', False))             # keep heat sources away from it (cells, electrolytics)
        self.keepclear = [(_v(k['box'][0]), _v(k['box'][1]), k.get('why', '')) for k in d.get('keepclear', [])]
        self.removable = d.get('removable')                          # {'dir': '-y', 'travel_mm': 70, 'order': 1}
        self.wire_clear = bool(d.get('wire_clearance', False))       # (an in-wire item: it keeps the wires' clearances, rules.clearance)
        self.clearance = d.get('clearance', 'hard')
        self.group = d.get('group', 'fixed')
        self.color = d.get('color', '#888888')
        self.source = d.get('source', ''); self.sku = d.get('sku', ''); self.mass = d.get('mass_kg')
        self.mesh = d.get('mesh')                                    # optional local detail {'vertices', 'faces'} or a file
        self.priority = float(d.get('priority', 0))

    def local_box(self):
        return np.zeros(3), self.size.copy()


class Wire:
    def __init__(self, d, comps, rules):
        self.id = d['id']; self.d = d
        self.a = tuple(d['from'].split('.', 1)); self.b = tuple(d['to'].split('.', 1))
        for c, p in (self.a, self.b):
            if c not in comps:
                raise ValueError('wire %s: no component %s' % (self.id, c))
            if p not in comps[c].pins:
                raise ValueError('wire %s: component %s has no pin %s' % (self.id, c, p))
        self.od = float(d['od_mm']); self.r = self.od / 2.0
        self.cond = float(d.get('conductor_od_mm', self.od))         # one wire's diameter in a bundle (sets the bend)
        self.bend = float(d.get('bend_mm', rules['bend_factor'] * self.cond))
        self.bend_pref = float(d.get('bend_pref_mm', max(self.bend, 2.0 * self.bend)))
        self.gauge = d.get('gauge', ''); self.color = d.get('color', 'black'); self.label = d.get('label', self.id)
        self.current = float(d.get('current_A', 0)); self.net = d.get('net', self.id); self.group = d.get('group', 'fixed')
        self.max_len = d.get('max_length_mm'); self.min_len = d.get('min_length_mm')
        self.spec = d.get('spec', ''); self.name = d.get('name', self.id)
        self.inline = d.get('inline', [])                            # [{'id', 'at': 'a'|'b'|mm, 'length_mm', 'od_mm', 'name'}]
        self.stub_a = d.get('stub_a_mm'); self.stub_b = d.get('stub_b_mm')
        self.priority = float(d.get('priority', 0))
        self.copper_mm2 = float(d.get('copper_mm2', _awg_mm2(self.gauge) or math.pi * (0.35 * self.cond) ** 2))
        self.flexible = bool(d.get('flexible', True))
        self.splice = bool(d.get('splice', False))                     # a soldered joint of two leads: short, straight, no bend rule
        self.clear_moving = d.get('may_touch', [])                   # ids of parts it may touch (besides its ends)
        self.slack = float(d.get('slack_mm', 0.0))                    # (10 Dec) designed slack: cut this much longer than the route (a part that flies on its leads)
        self.through = d.get('through')                                # (10 Dec) a conductor of this bundle that runs on past the item at its end into the next wire: {'next', 'item_mm', 'what', 'item'}


def _awg_mm2(g):
    try:
        s = str(g).upper().replace('AWG', '').strip(); n = int(s.split()[0])
        dmm = 0.127 * 92 ** ((36 - n) / 39.0)
        return math.pi * dmm * dmm / 4.0
    except Exception:
        return None


class Surface:
    """a plane where components can sit: axis, the coordinate of the plane, the side the parts are on, the region on the plane"""
    def __init__(self, sid, d):
        self.id = sid; self.d = d
        k, s = axis_of(d['normal'])
        self.k, self.sign = k, s
        self.at = float(d['at'])
        self.uv = [a for a in range(3) if a != k]
        r = d['region']                                             # [[u0, v0], [u1, v1]] on the two other axes in x, y, z order
        self.lo = np.array(r[0], float); self.hi = np.array(r[1], float)
        self.R_KW = float(d.get('R_KW', 5.0)); self.ambient = float(d.get('ambient_C', 35.0))
        self.removable = bool(d.get('removable', False)); self.name = d.get('name', sid)
        self.holes = [(_v(h[0], 2), _v(h[1], 2)) for h in d.get('exclude', [])]          # rectangles on it where nothing may sit
        self.part = d.get('part')                                   # (the component whose face it is: a part placed here rests on it)


class Design:
    def __init__(self, d, base=None):
        self.d = d; self.base = base or '.'
        self.name = d.get('name', 'design')
        r = dict(bend_factor=1.0, stub_mm=3.0, wire_gap_mm=0.0, margin_mm=None, cut_allowance_mm=15.0, cut_factor=1.05, round_to_mm=5.0)
        r.update(d.get('rules', {}))
        r['clearance'] = dict(CLEARANCE, **d.get('rules', {}).get('clearance', {}))
        r['part_clearance'] = dict(r['clearance'], **d.get('rules', {}).get('part_clearance', {}))          # parts to fixed things (default: as wires)
        self.rules = r
        sp = d['space']
        self.lo = _v(sp['bounds'][0]); self.hi = _v(sp['bounds'][1]); self.h = float(sp.get('voxel_mm', 1.0))
        self.obstacles = sp.get('obstacles', [])
        self.surfaces = {k: Surface(k, v) for k, v in sp.get('surfaces', {}).items()}
        self.comps = {k: Component(k, v) for k, v in d['components'].items()}
        self.wires = [Wire(w, self.comps, r) for w in d.get('wires', [])]
        ids = [w.id for w in self.wires]
        if len(set(ids)) != len(ids):
            raise ValueError('duplicate wire ids')
        self.prior = dict(length=1.0, heat=1.0, safety=1.0, tidy=0.3)
        self.prior.update(d.get('priorities', {}))
        self.assembly = d.get('assembly', {})                        # {'open_dir': '-y'}: how the box is opened to build it
        self.carrier = d.get('carrier')                              # printable holder (see carrier.py)
        self.search = dict(beam=6, per_state=6, step_mm=2.0, rounds=3)
        self.search.update(d.get('search', {}))

    def file(self, f):
        return f if os.path.isabs(f) else os.path.join(self.base, f)


def load(src):
    if isinstance(src, dict):
        return Design(src)
    with open(src) as fh:
        return Design(json.load(fh), base=os.path.dirname(os.path.abspath(src)))


def poses_on(comp, surf, step):
    """every pose of a component on a surface (quarter turns, positions every 'step' mm): list of Pose"""
    k, s = surf.k, surf.sign
    zw = evec(k, s)
    out = []
    u, v = surf.uv
    opts = []
    faces = comp.d.get('mount', {}).get('faces')                    # which local axes may face away from the surface ('+z' = its base on it)
    if faces:
        for i, R in enumerate(_rotations24()):
            up = [ax for ax in faces if np.allclose(R @ evec(AX[ax[-1]], -1 if ax.startswith('-') else 1), zw)]
            if up:
                opts.append((2000 + i, R))
    else:
        for rot in comp.rotations:
            a = math.radians(rot)
            # local x lies along +u rotated by rot about the normal (quarter turns only)
            cx, cy = int(round(math.cos(a))), int(round(math.sin(a)))
            xw = cx * evec(u) + cy * evec(v)
            yw = np.cross(zw, xw)
            opts.append((rot, np.column_stack([xw, yw, zw])))
            if comp.flip:                                               # lying on its top face instead
                opts.append((rot + 1000, np.column_stack([xw, -yw, -zw])))
    for rot, R in opts:
        pose0 = Pose(R, np.zeros(3))
        lo, hi = pose0.box(*comp.local_box())
        # along the normal: the base (or the top, if flipped) on the plane + pad
        tk = surf.at + s * comp.pad - (lo[k] if s > 0 else hi[k])
        ext_u = (surf.lo[0] - lo[u], surf.hi[0] - hi[u]); ext_v = (surf.lo[1] - lo[v], surf.hi[1] - hi[v])
        if ext_u[1] < ext_u[0] - 1e-9 or ext_v[1] < ext_v[0] - 1e-9:
            continue
        fine = lambda a, b: step if b - a > 4 * step else min(step, 0.25)          # (a tight axis: a part with little play gets fine steps)
        us = _steps(ext_u[0], ext_u[1], fine(*ext_u)); vs = _steps(ext_v[0], ext_v[1], fine(*ext_v))
        for tu in us:
            for tv in vs:
                t = np.zeros(3); t[k] = tk; t[u] = tu; t[v] = tv
                out.append(Pose(R, t, surface=surf.id, rot=rot))
    return out


def _steps(a, b, step):
    if b - a < 1e-9:
        return [a]
    n = int(math.floor((b - a) / step + 1e-9))
    xs = [a + i * step for i in range(n + 1)]
    if b - xs[-1] > 1e-6:
        xs.append(b)                                                # (the far end, so a part can sit against the far edge)
    return xs


def _rotations24():
    out = []
    E = [np.array(v, float) for v in ([1, 0, 0], [-1, 0, 0], [0, 1, 0], [0, -1, 0], [0, 0, 1], [0, 0, -1])]
    for x in E:
        for z in E:
            if abs(x @ z) > 0.5:
                continue
            y = np.cross(z, x)
            out.append(np.column_stack([x, y, z]))
    return out


def poses_float(comp, step):
    """every pose of a part that hangs free (on its wires) inside a volume: its length (local x) along one of the allowed axes"""
    f = comp.float
    r0, r1 = np.asarray(f['region'][0], float), np.asarray(f['region'][1], float)
    axes = [AX[a] for a in f.get('axes', ['x', 'y', 'z'])]
    out = []
    for i, R in enumerate(_rotations24()):
        if int(np.argmax(np.abs(R[:, 0]))) not in axes:
            continue
        p0 = Pose(R, np.zeros(3))
        lo, hi = p0.box(*comp.local_box())
        a = r0 - lo; b = r1 - hi
        if np.any(b < a - 1e-9):
            continue
        grids = [_steps(a[k], b[k], step) for k in range(3)]
        for tx in grids[0]:
            for ty in grids[1]:
                for tz in grids[2]:
                    out.append(Pose(R, np.array([tx, ty, tz]), surface=None, rot=i))
    return out
