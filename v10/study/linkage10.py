"""linkage10.py — option D laid out at our real nose: a flat four-bar in the plane of the axle (plan view, pivots square to it). Ground pivots on a nose plate at (XG, ±A),
the wheel carrier's pivots at (W + E, ±B); arms between them. Limits from our board: |A| <= 85 (inside the front rails), |B| >= 34 (outside the 53 mm tyre + clearance), the nose
plate behind the tyre's rear (x <= W - 103 - 8); the trail at straight-ahead (from the arms' crossing to the contact point under the axle) 90-150 mm (V7's criteria passed there,
compare_front.py / the stability sweep); the wheel must yaw +-28° (2.4 m turning + margin) with both arms' transmission angles >= 30° (no locking up) and the trail kept positive.
Prints every layout that passes, with the trail at straight-ahead and at 28°, and how far the carrier swings sideways.   python linkage10.py"""
import math
import numpy as np

W = 1118.9


def solve(XG, A, B, E, yaw_deg):
    """carrier pose for a given yaw: both arms keep their length; returns (carrier centre x, z, arm angles) or None"""
    L = math.hypot(W + E - XG, A - B)                                   # both arms the same length (symmetric)
    psi = math.radians(yaw_deg)
    # unknowns: carrier centre (cx, cz); its pivots at centre + R(psi) (0, +-B) in (x, z); each must be L from its ground pivot
    def res(c):
        cx, cz = c; r = []
        for s in (1.0, -1.0):
            px, pz = cx - s * B * math.sin(psi), cz + s * B * math.cos(psi)
            r.append(math.hypot(px - XG, pz - s * A) - L)
        return np.array(r)
    c = np.array([W + E, 0.0])
    for _ in range(40):
        f = res(c); Jm = np.zeros((2, 2)); h = 1e-4
        for k in range(2):
            d = np.zeros(2); d[k] = h; Jm[:, k] = (res(c + d) - f) / h
        try: step = np.linalg.solve(Jm, -f)
        except np.linalg.LinAlgError: return None
        c = c + step
        if np.abs(step).max() < 1e-9: break
    if np.abs(res(c)).max() > 1e-6: return None
    return c


def trail(XG, A, B, E, yaw_deg):
    """the instant centre of the carrier (where the two arms' lines cross), as trail ahead of the axle's ground point, along the wheel's heading"""
    c = solve(XG, A, B, E, yaw_deg)
    if c is None: return None, None
    psi = math.radians(yaw_deg); P = []; D = []
    for s in (1.0, -1.0):
        px, pz = c[0] - s * B * math.sin(psi), c[1] + s * B * math.cos(psi); P.append(np.array([px, pz])); D.append(np.array([px - XG, pz - s * A]))
    M = np.array([D[0], -D[1]]).T
    try: t = np.linalg.solve(M, P[1] - P[0])
    except np.linalg.LinAlgError: return None, None
    ic = P[0] + D[0] * t[0]
    axle = c + np.array([-E * math.cos(psi), -E * math.sin(psi)])          # the axle's middle (E ahead of it is the carrier's centre)
    head = np.array([math.cos(psi), math.sin(psi)])
    # transmission angles: between each arm and the carrier's pivot line
    tang = [math.degrees(math.acos(abs(float(np.dot(d / np.linalg.norm(d), np.array([-math.sin(psi), math.cos(psi)])))))) for d in D]
    return float(np.dot(ic - axle, head)), (min(tang), float(c[1]))


def main():
    rows = []
    for XG in np.arange(W - 220, W - 110, 10.0):
        for A in np.arange(50.0, 86.0, 5.0):
            for B in np.arange(34.0, A - 4.0, 4.0):
                for E in np.arange(-40.0, 41.0, 10.0):
                    t0, info0 = trail(XG, A, B, E, 0.0)
                    if t0 is None or not 90.0 <= t0 <= 150.0: continue
                    t28, info28 = trail(XG, A, B, E, 28.0); tm, _ = trail(XG, A, B, E, -28.0)
                    if t28 is None or tm is None or t28 <= 10.0 or info28[0] < 30.0: continue
                    rows.append((XG, A, B, E, t0, t28, info28[0], info28[1]))
    rows.sort(key=lambda r: (abs(r[4] - 110.0), -r[6]))
    print('nose pivots x (mm behind the axle) | ±A | carrier ±B | carrier E | trail straight | trail at 28° | worst transmission angle | carrier moves sideways at 28°')
    for r in rows[:25]: print('%5.0f (%3.0f) | %3.0f | %3.0f | %+4.0f | %5.1f | %5.1f | %4.1f° | %5.1f mm' % (r[0], W - r[0], r[1], r[2], r[3], r[4], r[5], r[6], r[7]))
    print('%d layouts pass the limits' % len(rows))


if __name__ == '__main__': main()
