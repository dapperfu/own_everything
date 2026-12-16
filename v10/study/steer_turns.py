"""steer_turns.py — how does the front wheel really turn when you ride, and how would the speedboard way (the wheel staying more upright) feel? (2 Dec)
Steady, balanced turns: the board leans PHI, the ground's push on the front wheel lies in the deck's middle plane (gravity and the turn's pull
together), size 1/cos(PHI) g. The wheel turns about its axis until that push's torque about the axis (at the round tyre's real contact point) equals the centring spring's
(design8.steer_torque). Then: the wheel's heading over the ground, the turn's radius (wheelbase / tan heading), the speed that turn needs at that lean, how far the wheel tilts
from upright, and how far the nose drops. Same geometry as study/fork8.py (U, the wheel's middle A, the axis' ground point G0, tyre 75 + 25).
    python steer_turns.py [lam trail]   (another axis to compare: tilt from vertical, mm of trail)"""
import os, sys, math
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'model'))
import cad8_base as B, design8 as D8
R_RIM, R_TUBE, G = 75.0, 25.0, 9.81


def rot(ax, deg):
    a = math.radians(deg); K = np.array([[0, -ax[2], ax[1]], [ax[2], 0, -ax[0]], [-ax[1], ax[0], 0]]); return np.eye(3) + math.sin(a) * K + (1 - math.cos(a)) * K @ K


def geometry(lam=None, trail=None):
    """(U, A, G0) of the steering: the design's own, or another axis through the same wheel middle"""
    A = np.array([B.W, B.Y0, 0.0])
    if lam is None: return np.asarray(B.UV, float), A, np.asarray(B.GV, float)
    U = np.array([-math.sin(math.radians(lam)), math.cos(math.radians(lam)), 0.0]); G0 = np.array([B.W + trail, 0.0, 0.0]); return U, A, G0


def pose(U, A, G0, delta, phi):
    """the wheel turned delta about U, the board leaning phi (to the left: the ground's normal tips to +z): contact point P, ground normal gn, the wheel's axle wn, rolling dir"""
    R = rot(U, delta); gn = np.array([0, math.cos(math.radians(phi)), math.sin(math.radians(phi))]); wn = R @ np.array([0, 0, 1.0]); cen = G0 + R @ (A - G0)
    d = -gn + (gn @ wn) * wn; d /= np.linalg.norm(d); P = cen + R_RIM * d - R_TUBE * gn; roll = np.cross(wn, d); roll /= np.linalg.norm(roll)
    return P, gn, wn, roll, cen


def turn(phi, U, A, G0, load_g=None):
    """the balanced turn at lean phi: settled steer, heading over the ground, radius, speed, wheel tilt from upright, nose drop"""
    g = load_g or 1.0 / math.cos(math.radians(phi)); W1 = (B.DES['LOADS']['payload'] + B.DES['LOADS']['board']) * G / 2.0
    F_dir = np.array([0, 1.0, 0])                                     # the push lies in the deck's middle plane, square to the deck
    P0_, gn0, _, _, _ = pose(U, A, G0, 0.0, phi); h0 = float((P0_ - G0) @ gn0)
    best = None
    for a10 in range(0, int(10 * D8.DELTA_MAX) + 1, 2):
        a = a10 / 10.0; P, gn, wn, roll, cen = pose(U, A, G0, a, phi)
        F = g * W1 * F_dir; F = F - (F @ roll) * roll
        tq = float(np.cross(P - G0, F) @ U) / 1000.0
        if tq <= D8.steer_torque(a): best = a; break
    best = D8.DELTA_MAX if best is None else best
    P, gn, wn, roll, cen = pose(U, A, G0, best, phi)
    fwd = np.array([1.0, 0, 0]); fg = fwd - (fwd @ gn) * gn; rg = roll - (roll @ gn) * gn          # the board's and the wheel's directions on the ground
    head = math.degrees(math.atan2(float(np.cross(fg, rg) @ gn), float(fg @ rg)))
    Rr = (B.W / 1000.0) / max(math.tan(math.radians(abs(head))), 1e-6)
    v = math.sqrt(G * Rr * math.tan(math.radians(phi))) * 3.6
    tilt = math.degrees(math.asin(max(-1.0, min(1.0, float(wn @ gn)))))                                  # 0 = the wheel stands square to the ground
    drop = float((P - G0) @ gn) - h0                                                                      # how far the contact point rises towards the board: the nose drops by it
    return dict(phi=phi, steer=best, heading=head, radius=Rr, kmh=v, tilt=tilt, drop=drop)


def by_radius(R_m, kmh, U, A, G0):
    """a steady turn of radius R_m at kmh: the lean that balances it, the axis turn that gives its heading at that lean, the wheel's tilt from upright, the nose drop"""
    v = kmh / 3.6; phi = math.degrees(math.atan(v * v / (G * R_m))); want = math.degrees(math.atan((B.W / 1000.0) / R_m))
    P0_, gn0, _, _, _ = pose(U, A, G0, 0.0, phi); h0 = float((P0_ - G0) @ gn0); best = None
    for a10 in range(0, int(10 * D8.DELTA_MAX) + 1, 1):
        a = a10 / 10.0; P, gn, wn, roll, cen = pose(U, A, G0, a, phi)
        fwd = np.array([1.0, 0, 0]); fg = fwd - (fwd @ gn) * gn; rg = roll - (roll @ gn) * gn
        head = math.degrees(math.atan2(float(np.cross(fg, rg) @ gn), float(fg @ rg)))
        if head >= want: best = (a, head, math.degrees(math.asin(max(-1.0, min(1.0, float(wn @ gn))))), float((P - G0) @ gn) - h0); break
    return dict(R=R_m, kmh=kmh, phi=phi, steer=best[0] if best else None, heading=best[1] if best else None, tilt=best[2] if best else None, drop=best[3] if best else None)


def main():
    lam, trail = (float(sys.argv[1]), float(sys.argv[2])) if len(sys.argv) > 2 else (None, None)
    U, A, G0 = geometry(lam, trail)
    print('axis: %s; spring %s' % ('the design (lambda %.0f, trail %.0f)' % (D8.LAM, D8.TRAIL) if lam is None else 'lambda %.0f, trail %.0f' % (lam, trail), D8.SPR['name']))
    print(' lean | axis turn | heading | radius | speed for it | wheel tilt from upright | nose drop')
    print('\nsteady turns by radius and speed: the lean balances the turn; the wheel turns until its heading gives the radius')
    print(' radius | speed | lean of the board | axis turn | wheel heading | wheel tilt from upright (+ = into the turn) | nose drop')
    for R_m, kmh in ((2.5, 8), (4, 12), (6, 15), (6, 20), (10, 25), (15, 30), (25, 35), (40, 40)):
        t = by_radius(R_m, kmh, U, A, G0)
        print(' %4.1f m | %3.0f km/h | %5.1f° | %s | %s | %s | %s' % (R_m, kmh, t['phi'], '%6.1f°' % t['steer'] if t['steer'] is not None else '  past the stop', '%5.1f°' % t['heading'] if t['heading'] else '-', '%+6.1f°' % t['tilt'] if t['tilt'] is not None else '-', '%5.1f mm' % t['drop'] if t['drop'] is not None else '-'))
    return
    for phi in (5, 10, 15, 20, 25, 30, 35, 40):
        t = turn(phi, U, A, G0)
        print(' %4.0f° | %8.1f° | %6.1f° | %5.1f m | %7.1f km/h | %+8.1f° | %5.1f mm' % (phi, t['steer'], t['heading'], t['radius'], t['kmh'], t['tilt'], t['drop']))


if __name__ == '__main__': main()
