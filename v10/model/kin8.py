"""kin8.py — body poses of the V8 MANUAL board (4x4 matrices, rear frame, mm, deg). Drives collide8.py and the viewer.
State: fold 0..180 (front half about the hinge pin, ends going down) · steer ±45 (+ = wheel to the right) · hlock 0/1 (hinge lock: 0 = locked, 1 = grip twisted, struts swung clear) ·
latch 0..1 (the wheel's latch: 0 = down, locked; 1 = pulled up; not given: where the parts under it hold it, lift(wheel)) · wheel 0..1 (0 = in the middle, 1 = slid aside; a little below 0 = against its left stop).
Nothing links the fold and the wheel: pull the latch up, the spring pushes the wheel out, then fold (in 159 deg the two wheels would touch)."""
import math, json, os
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
DES = json.load(open(os.path.join(HERE, '..', 'out', 'design.json')))
D = math.pi / 180
W, XH, Y0 = DES['W'], DES['XH'], DES['Y0']
U = np.array(DES['U']); N = np.array(DES['N']); G0 = np.array([W + DES['TRAIL'], 0.0, 0.0])
RP = DES['SPR']['r_p']
LOCK = dict(A=None, rel=25.0, twist=None)
SHIFT = DES['HEAD']['S']                                                     # how far the wheel slides aside
LATCH = dict(travel=11.5, table=[(0.0, 0.0), (1.0, 0.0)], springs={}, band=(71.0, -61.0), home=-1.1)          # how far the latch moves up (n); cad8_latch.LT['moves']; home: the wheel's play to its left stop (mm)


def rot_axis(p, u, ang_deg):
    u = np.asarray(u, float); u = u / np.linalg.norm(u)
    a = ang_deg * D; c, s = math.cos(a), math.sin(a); x, y, z = u
    R = np.array([[c + x * x * (1 - c), x * y * (1 - c) - z * s, x * z * (1 - c) + y * s],
                  [y * x * (1 - c) + z * s, c + y * y * (1 - c), y * z * (1 - c) - x * s],
                  [z * x * (1 - c) - y * s, z * y * (1 - c) + x * s, c + z * z * (1 - c)]])
    M = np.eye(4); M[:3, :3] = R; p = np.asarray(p, float); M[:3, 3] = p - R @ p
    return M


def trans(dx, dy, dz):
    M = np.eye(4); M[:3, 3] = (dx, dy, dz); return M


def set_lock(A, rel, twist): LOCK.update(A=np.array([A[0], A[1], 0.0]), rel=rel, twist=twist)
def set_latch(travel, moves): LATCH.update(travel=float(travel), **moves)
def lift(w): t = LATCH['table']; return float(np.interp(w, [q[0] for q in t], [q[1] for q in t])) / LATCH['travel']          # how far up the parts under the latch hold it (0..1), wheel at w


def stretch(p, a, b):
    """a spring drawn from point p along a, moved and stretched so that it ends at p + b"""
    p, a, b = (np.asarray(q, float) for q in (p, a, b)); la, lb = np.linalg.norm(a), np.linalg.norm(b); u, v = a / la, b / lb; S = np.eye(3) + (lb / la - 1.0) * np.outer(u, u); w = np.cross(u, v); s = np.linalg.norm(w)
    R = np.eye(3) if s < 1e-12 else rot_axis((0, 0, 0), w, math.degrees(math.atan2(s, float(u @ v))))[:3, :3]; M = np.eye(4); M[:3, :3] = R @ S; M[:3, 3] = p - M[:3, :3] @ p; return M
def fold_M(f): return rot_axis((XH, Y0, 0.0), (0, 0, 1), -f)
def steer_M(s): return rot_axis(G0, U, -s)


def poses(st):
    lt = st.get('latch', None); lt = lift(st.get('wheel', 0.0)) if lt is None else lt
    f = st.get('fold', 0.0); s = st.get('steer', 0.0); h = st.get('hlock', 0.0)
    F = fold_M(f); C = F @ trans(0, 0, SHIFT * st.get('wheel', 0.0)); S = C @ steer_M(s)
    G = rot_axis((XH, Y0, 0.0), (0, 0, 1), LOCK['twist'] * h)                     # grip twisted (CCW seen from +z) ...
    Hk = rot_axis(LOCK['A'], (0, 0, 1), -LOCK['rel'] * h)                        # ... swings both struts clear (CW about their pivots)
    dz = -RP * math.sin(s * D)                                                   # the yoke follows the crown's pin
    B = dict(rear=np.eye(4), rwheel=np.eye(4), grip=G, hookl=Hk, hookr=Hk, front=F, car=C, steer=S, fwheel=S, yoke=C @ trans(0, 0, dz),
             espr_l=C @ trans(0, 0, max(dz, 0.0)), espr_r=C @ trans(0, 0, min(dz, 0.0)),
             latch=F @ trans(*(N * LATCH['travel'] * lt)))
    up = N * LATCH['travel'] * lt
    for k in 'lr':                                                                # the latch's springs (from their posts) and the push-out spring's band (from its coil) follow
        if k in LATCH['springs']: p_, h_ = (np.array(q) for q in LATCH['springs'][k]); B['lspr_' + k] = F @ stretch(p_, h_ - p_, h_ + up - p_)
        else: B['lspr_' + k] = F
    zc, za = LATCH['band']; q = (zc - za - SHIFT * st.get('wheel', 0.0)) / (zc - za); Z = np.eye(4); Z[2, 2] = q; Z[2, 3] = zc * (1.0 - q); B['ribbon'] = F @ Z
    return B


def motions():
    M = []; on = np.linspace(0, 1, 6); W1 = dict(wheel=1)
    M.append(('ride_steer', 'Riding: steer lock to lock (±%.0f°)' % DES['DELTA_MAX'], [dict(steer=s) for s in np.linspace(-DES['DELTA_MAX'], DES['DELTA_MAX'], 41)]))
    M.append(('latch_pull', '1 · Pull the latch up with two fingers', [dict(latch=k) for k in on]))
    M.append(('wheel_out', '2 · The spring pushes the wheel out to the right', [dict(latch=1, wheel=k) for k in np.linspace(0, 1, 30)]))
    M.append(('latch_out', '3 · Let go: the tooth drops behind the left side plate', [dict(latch=k, **W1) for k in np.linspace(1.0, lift(1.0), 6)]))
    M.append(('hinge_unlock', '4 · Twist the grip: both lock struts swing clear', [dict(hlock=k, **W1) for k in on]))
    M.append(('fold', '5 · Lift by the grip: the halves swing down', [dict(hlock=1, fold=f, **W1) for f in np.linspace(0, 180, 91)]))
    M.append(('folded', '6 · Folded: wheels side by side', [dict(hlock=1, fold=180, **W1)]))
    M.append(('wheel_home', '7 · Open again and push the wheel back: its slope lifts the tooth, and it drops in by itself', [dict(wheel=k) for k in np.linspace(1, 0.004, 45)] + [dict(latch=lift(0.004), wheel=LATCH['home'] / SHIFT), dict(wheel=LATCH['home'] / SHIFT), {}]))
    return M
