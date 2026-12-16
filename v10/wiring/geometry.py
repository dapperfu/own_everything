"""geometry.py - centre lines made of straight runs and circular bends, their samples, lengths and tube meshes."""
import math
import numpy as np


def unit(v):
    v = np.asarray(v, float); n = np.linalg.norm(v)
    return v / n if n > 1e-12 else v * 0.0


def turn_angles(P):
    """the turn angle (rad) at each interior vertex of a polyline"""
    P = np.asarray(P, float)
    out = []
    for i in range(1, len(P) - 1):
        a = unit(P[i] - P[i - 1]); b = unit(P[i + 1] - P[i])
        out.append(math.acos(max(-1.0, min(1.0, float(a @ b)))))
    return np.array(out)


def clean(P, tol=1e-6):
    """drop repeated points and straight-through vertices"""
    out = []
    for p in np.asarray(P, float):
        if out and np.linalg.norm(out[-1] - p) < tol:
            continue
        while len(out) >= 2:
            a = unit(out[-1] - out[-2]); b = unit(p - out[-1])
            if np.linalg.norm(np.cross(a, b)) < 1e-6 and a @ b > 0:
                out.pop()
            else:
                break
        out.append(p)
    return np.array(out)


def trims(P, radii):
    """how far each bend reaches back along its two runs (R tan(theta/2))"""
    th = turn_angles(P)
    return np.asarray(radii, float) * np.tan(th / 2.0)


def fits(P, radii, keep_start=0.0, keep_end=0.0):
    """True if every run is long enough for the bends at its two ends (and the straight lengths kept at the ends)"""
    P = np.asarray(P, float)
    if len(P) < 3:
        return True
    t = trims(P, radii)
    L = np.linalg.norm(np.diff(P, axis=0), axis=1)
    need = np.r_[keep_start, t] + np.r_[t, keep_end]
    return bool(np.all(need <= L + 1e-6))


def fit_radii(P, rmin, rpref, keep_start=0.0, keep_end=0.0):
    """the largest radius in [rmin, rpref] at each corner that the runs allow; None if even rmin does not fit"""
    P = np.asarray(P, float)
    n = len(P) - 2
    if n <= 0:
        return np.zeros(0)
    th = turn_angles(P)
    tan = np.tan(th / 2.0)
    L = np.linalg.norm(np.diff(P, axis=0), axis=1)
    R = np.full(n, float(rpref))
    for _ in range(60):
        t = R * tan
        need = np.r_[keep_start, t] + np.r_[t, keep_end]
        bad = np.where(need > L + 1e-6)[0]
        if not len(bad):
            return R
        for s in bad:                                           # shrink the bends at both ends of run s in proportion
            over = need[s] - L[s]
            idx = [k for k in (s - 1, s) if 0 <= k < n and R[k] > rmin + 1e-9]
            if not idx:
                return None
            tot = sum(tan[k] * (R[k] - rmin) for k in idx)
            if tot <= 1e-12:
                return None
            f = min(1.0, over / tot)
            for k in idx:
                R[k] = max(rmin, R[k] - f * (R[k] - rmin) - 1e-9)
    t = R * tan
    need = np.r_[keep_start, t] + np.r_[t, keep_end]
    return R if np.all(need <= L + 1e-6) else None


def sections(P, radii):
    """[('L', a, b)] and [('A', a, m, b, centre, R, angle)] from a polyline and its corner radii"""
    P = np.asarray(P, float)
    if len(P) == 2:
        return [('L', P[0], P[1])]
    out = []
    last = P[0]
    for i in range(1, len(P) - 1):
        a = unit(P[i] - P[i - 1]); b = unit(P[i + 1] - P[i])
        th = math.acos(max(-1.0, min(1.0, float(a @ b))))
        R = float(radii[i - 1])
        if th < 1e-6 or R <= 0:
            continue
        t = R * math.tan(th / 2.0)
        E = P[i] - t * a; X = P[i] + t * b
        nin = unit(b - a * (a @ b))
        C = E + R * nin
        M = C + R * unit(0.5 * (E + X) - C)
        if np.linalg.norm(E - last) > 1e-9:
            out.append(('L', last, E))
        out.append(('A', E, M, X, C, R, th))
        last = X
    if np.linalg.norm(P[-1] - last) > 1e-9:
        out.append(('L', last, P[-1]))
    return out


def length(secs):
    tot = 0.0
    for s in secs:
        tot += float(np.linalg.norm(s[2] - s[1])) if s[0] == 'L' else s[5] * s[6]
    return tot


def sample(secs, ds=0.5):
    """dense points along the sections (ends included), and the tangent at each"""
    pts, tan = [], []
    for s in secs:
        first = not pts
        if s[0] == 'L':
            a, b = s[1], s[2]; L = np.linalg.norm(b - a)
            n = max(1, int(math.ceil(L / ds)))
            d = unit(b - a)
            for kk in range(0 if first else 1, n + 1):
                pts.append(a + (b - a) * (kk / n)); tan.append(d)
        else:
            E, M, X, C, R, th = s[1], s[2], s[3], s[4], s[5], s[6]
            u = unit(E - C)
            v = unit(M - C - (M - C) @ u * u)                   # the arc's plane: u and v (v perpendicular to u, towards its middle)
            n = max(2, int(math.ceil(R * th / ds)))
            for kk in range(0 if first else 1, n + 1):
                a = th * (kk / n)
                p = C + R * (math.cos(a) * u + math.sin(a) * v)
                pts.append(p); tan.append(unit(-math.sin(a) * u + math.cos(a) * v))
    return np.array(pts), np.array(tan)


def tube_mesh(pts, r, k=16, caps=True):
    """a closed tube of radius r along a sampled centre line (rotation-minimising frames): (V, F)"""
    P = np.asarray(pts, float)
    keep = [0]
    for i in range(1, len(P)):
        if np.linalg.norm(P[i] - P[keep[-1]]) > 1e-6:
            keep.append(i)
    P = P[keep]
    n = len(P)
    if n < 2:
        raise ValueError('a tube needs two distinct points')
    T = np.zeros_like(P)
    T[0] = unit(P[1] - P[0]); T[-1] = unit(P[-1] - P[-2])
    for i in range(1, n - 1):
        T[i] = unit(unit(P[i] - P[i - 1]) + unit(P[i + 1] - P[i]))
        if np.linalg.norm(T[i]) < 1e-9:
            T[i] = unit(P[i + 1] - P[i])
    a = np.array([1.0, 0, 0]) if abs(T[0][0]) < 0.9 else np.array([0, 1.0, 0])
    U = np.zeros_like(P); U[0] = unit(np.cross(T[0], a))
    for i in range(n - 1):                                   # double reflection (Wang et al. 2008)
        v1 = P[i + 1] - P[i]; c1 = v1 @ v1
        if c1 < 1e-18:
            U[i + 1] = U[i]; continue
        rL = U[i] - (2.0 / c1) * (v1 @ U[i]) * v1
        tL = T[i] - (2.0 / c1) * (v1 @ T[i]) * v1
        v2 = T[i + 1] - tL; c2 = v2 @ v2
        U[i + 1] = unit(rL - (2.0 / c2) * (v2 @ rL) * v2) if c2 > 1e-18 else unit(rL)
    W = np.cross(T, U)
    ang = np.linspace(0, 2 * math.pi, k, endpoint=False)
    ring = np.cos(ang)[None, :, None] * U[:, None, :] + np.sin(ang)[None, :, None] * W[:, None, :]
    V = (P[:, None, :] + r * ring).reshape(-1, 3)
    F = []
    for i in range(n - 1):
        for j in range(k):
            a0 = i * k + j; a1 = i * k + (j + 1) % k; b0 = a0 + k; b1 = a1 + k
            F.append((a0, b0, a1)); F.append((a1, b0, b1))
    if caps:
        c0 = len(V); c1 = c0 + 1
        V = np.vstack([V, P[0], P[-1]])
        for j in range(k):
            F.append((c0, j, (j + 1) % k))
            F.append((c1, (n - 1) * k + (j + 1) % k, (n - 1) * k + j))
    return V, np.array(F, np.int64)


def min_pair_distance(A, B):
    """least distance between two point sets (cKDTree)"""
    from scipy.spatial import cKDTree
    d, _ = cKDTree(B).query(A, k=1)
    i = int(np.argmin(d))
    return float(d[i]), i
