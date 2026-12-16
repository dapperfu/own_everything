"""ride10.py — is suspension worth it for commuting, at the front, the back, both or neither? Only if it makes commuting clearly better (the pass mark below).
Pitch-plane ride model: the board (bounce + pitch) on two pneumatic tyres (200 x 50, springs that cannot pull), each wheel its own mass, the rider as a mass on legs (spring and
damper) at both feet; optional suspension (spring + damper, limited travel) at the front, the rear or both. Roads: ISO 8608 classes A-C (random, the tyre's contact patch smooths
what is shorter than it), cobbles (a bump every 140 mm), a 25 mm kerb edge. Scores: the vibration a standing rider feels (ISO 2631-1 Wk weighting, RMS at the feet), the kerb's
peak jolt (Wk-weighted peak), how much the tyres' load swings (std / static: grip), suspension travel used. The pass mark was set before the first run: suspension only if
it cuts the felt vibration or the kerb jolt by about 30 % or more without losing grip or stability. ASSUMPTIONS (printed): tyre 100 N/mm (70-150 checked), rider legs 5.5 Hz at
damping 0.4 with 85 % of the body on them (standing-posture literature range 4-7 Hz), feet 0.30 and 0.80 m from the rear axle, suspension travel 40 mm, sag 30 %, damping 0.3.
    python ride10.py"""
import os, sys, json, math
import numpy as np
from scipy.integrate import solve_ivp
from scipy import signal
HERE = os.path.dirname(os.path.abspath(__file__))
G, W, X_CG, I_BOARD_R = 9.81, 1.1189, 0.541, 0.30          # wheelbase, the board's CG from the rear axle, its radius of gyration in pitch
M_BOARD, M_WF, M_WR = 21.3, 0.81, 0.98                    # kg (V10's parts list)
X_RF, X_FF = 0.30, 0.80                                   # the feet
K_T, C_T = 100e3, 80.0                                    # tyre, N/m and N s/m
F_LEG, Z_LEG, ACTIVE = 5.5, 0.4, 0.85                     # the legs: natural frequency, damping ratio, share of the body on them
TRAVEL, SAG, ZETA = 0.040, 0.30, 0.30                     # suspension
UNSPRUNG_EXTRA = dict(front=0.4, rear=0.6)               # kg the suspension adds below the spring (arm, axle hardware)


def wk_filter(fs):
    """ISO 2631-1 Wk (vertical): band-limiting high pass 0.4 Hz and low pass 100 Hz (Q 1/sqrt 2), a-v transition (f3 = f4 = 12.5 Hz, Q4 0.63), upward step
    (f5 2.37 Hz, Q5 0.91, f6 3.35 Hz, Q6 0.91); as a digital filter (bilinear)"""
    w = lambda f: 2 * math.pi * f; Q1 = 1 / math.sqrt(2); w1, w2, w3, w4, w5, w6 = w(0.4), w(100.0), w(12.5), w(12.5), w(2.37), w(3.35); Q4, Q5, Q6 = 0.63, 0.91, 0.91
    parts = [([1, 0, 0], [1, w1 / Q1, w1 ** 2]), ([w2 ** 2], [1, w2 / Q1, w2 ** 2]), ([1 / w3, 1], [1 / w4 ** 2, 1 / (Q4 * w4), 1]),
             ([1, w5 / Q5, w5 ** 2], [1, w6 / Q6, w6 ** 2])]
    num, den = [1.0], [1.0]
    for n_, d_ in parts: num, den = np.polymul(num, n_), np.polymul(den, d_)
    return signal.bilinear(num, den, fs)


def road(kind, v, T, fs, seed=1):
    """road height under the rear wheel at time t (m), smoothed over the tyre's contact patch (about 40 mm)"""
    dx = v / fs; n = int(T * fs) + int(W / dx) + 200; x = np.arange(n) * dx; rng = np.random.default_rng(seed)
    if kind.startswith('ISO'):
        Gd0 = {'ISO A': 16e-6, 'ISO B': 64e-6, 'ISO C': 256e-6}[kind]; ns = np.linspace(0.02, 25.0, 4000); dn = ns[1] - ns[0]
        amp = np.sqrt(2 * Gd0 * (ns / 0.1) ** -2.0 * dn); ph = rng.uniform(0, 2 * np.pi, len(ns)); z = np.zeros(n)
        for k in range(0, len(ns), 200): z += (amp[k:k + 200, None] * np.cos(2 * np.pi * ns[k:k + 200, None] * x[None, :] + ph[k:k + 200, None])).sum(0)
    elif kind == 'cobbles':
        z = 0.006 * np.abs(np.sin(np.pi * x / 0.14)) + 0.0015 * rng.standard_normal(n)
    else:                                                                                         # 'kerb 25 mm': up at x = 2 m, the wheel climbs it over sqrt(2 R h - h2)
        xk = v * 2.0 + W; R = 0.100                                                                         # (3 Dec: the edge comes after the first second, which the scores leave out)
        if kind.startswith('kerb'):
            h = 0.025; L = math.sqrt(2 * R * h - h * h); u = np.clip((x - xk) / L, 0, 1); z = h * (1 - np.sqrt(1 - u ** 2))          # the wheel's middle climbs the edge over L
        else:                                                                                               # 'pothole': 40 mm deep, 300 mm long; a 200 mm wheel drops in as far as its size allows
            d, Lh = 0.040, 0.300; drop = min(d, R - math.sqrt(max(0.0, R * R - (Lh / 2) ** 2))); u = (x - xk) / Lh
            z = np.where((u > 0) & (u < 1), -drop * np.sin(np.pi * np.clip(u, 0, 1)), 0.0)
    k = max(1, int(0.04 / dx)); z = np.convolve(z, np.ones(k) / k, mode='same')
    return x, z


def simulate(kind, v_kmh, rider, front, rear, k_t=K_T, T=None, fs=400.0):
    v = v_kmh / 3.6; T = T or (5.0 if kind.startswith(('kerb', 'pothole')) else 30.0); x, zr = road(kind, v, T, fs)
    m_h = ACTIVE * rider
    m_uf = M_WF + (UNSPRUNG_EXTRA['front'] if front else 0.0); m_ur = M_WR + (UNSPRUNG_EXTRA['rear'] if rear else 0.0)
    m_s = M_BOARD + (1 - ACTIVE) * rider - m_uf - m_ur
    x_h = 0.5 * (X_RF + X_FF); I_s = (M_BOARD - M_WF - M_WR) * I_BOARD_R ** 2 + (1 - ACTIVE) * rider * (x_h - X_CG) ** 2
    M = M_BOARD + rider; xg = ((M_BOARD) * X_CG + rider * x_h) / M; F0f = G * M * xg / W; F0r = G * M - F0f
    k_l = m_h * (2 * math.pi * F_LEG) ** 2; c_l = 2 * Z_LEG * math.sqrt(k_l * m_h)
    def susp(on, F0, mc):
        if not on: return 5e6, 2000.0
        k = F0 / (SAG * TRAVEL); return k, 2 * ZETA * math.sqrt(k * mc)
    k_sf, c_sf = susp(front, F0f, F0f / G); k_sr, c_sr = susp(rear, F0r, F0r / G)
    t_road = x / v; zf_t = lambda t: np.interp(t + W / v, t_road, zr); zr_t = lambda t: np.interp(t, t_road, zr)
    dzf = lambda t: (zf_t(t + 1e-3) - zf_t(t - 1e-3)) / 2e-3; dzr = lambda t: (zr_t(t + 1e-3) - zr_t(t - 1e-3)) / 2e-3
    def rhs(t, y):
        zs, th, zuf, zur, zh, vs, vth, vuf, vur, vh = y
        zbf, zbr = zs + (W - X_CG) * th, zs + (0.0 - X_CG) * th; vbf, vbr = vs + (W - X_CG) * vth, vs - X_CG * vth
        Ftf = max(0.0, F0f + k_t * (zf_t(t) - zuf) + C_T * (dzf(t) - vuf)) - F0f; Ftr = max(0.0, F0r + k_t * (zr_t(t) - zur) + C_T * (dzr(t) - vur)) - F0r
        sf = k_sf * (zuf - zbf) + c_sf * (vuf - vbf); sr = k_sr * (zur - zbr) + c_sr * (vur - vbr)
        if front: sf += 8 * k_sf * max(0.0, abs(zuf - zbf) - (1 - SAG) * TRAVEL) * np.sign(zuf - zbf)                 # bump stop at the end of travel
        if rear: sr += 8 * k_sr * max(0.0, abs(zur - zbr) - (1 - SAG) * TRAVEL) * np.sign(zur - zbr)
        Fl = 0.0; Mth = (W - X_CG) * sf + (0.0 - X_CG) * sr
        for xf in (X_RF, X_FF):
            zf_, vf_ = zs + (xf - X_CG) * th, vs + (xf - X_CG) * vth; f = 0.5 * (k_l * (zf_ - zh) + c_l * (vf_ - vh)); Fl += f; Mth -= f * (xf - X_CG)
        return [vs, vth, vuf, vur, vh, (sf + sr - Fl) / m_s, Mth / I_s, (Ftf - sf) / m_uf, (Ftr - sr) / m_ur, Fl / m_h]
    ts = np.arange(0, T, 1.0 / fs); sol = solve_ivp(rhs, (0, T), np.zeros(10), t_eval=ts, max_step=1.0 / fs, method='RK45', rtol=1e-6, atol=1e-9)
    Y = sol.y; acc = np.gradient(np.gradient(Y[0][None, :] + np.array([[X_RF - X_CG], [X_FF - X_CG]]) * Y[1][None, :], 1.0 / fs, axis=1), 1.0 / fs, axis=1).mean(0)
    b, a = wk_filter(fs); aw = signal.lfilter(b, a, acc); skip = int(1.0 * fs)
    zbf = Y[0] + (W - X_CG) * Y[1]; zbr = Y[0] - X_CG * Y[1]
    Ftf = np.array([max(0.0, F0f + k_t * (zf_t(t) - zu)) for t, zu in zip(ts, Y[2])]); Ftr = np.array([max(0.0, F0r + k_t * (zr_t(t) - zu)) for t, zu in zip(ts, Y[3])])
    return dict(aw_rms=float(np.sqrt(np.mean(aw[skip:] ** 2))), aw_peak=float(np.abs(aw[skip:]).max()), dlc_f=float(Ftf[skip:].std() / F0f), dlc_r=float(Ftr[skip:].std() / F0r),
                lift=float(((Ftf[skip:] <= 0) | (Ftr[skip:] <= 0)).mean()), travel_f=float(np.abs(Y[2] - zbf)[skip:].max() * 1000) if front else 0.0, travel_r=float(np.abs(Y[3] - zbr)[skip:].max() * 1000) if rear else 0.0)


def main():
    print('ASSUMPTIONS: tyre %.0f N/mm; legs %.1f Hz, damping %.1f, %.0f %% of the body on them; feet at %.2f and %.2f m; suspension travel %.0f mm, sag %.0f %%, damping %.1f' %
          (K_T / 1000, F_LEG, Z_LEG, 100 * ACTIVE, X_RF, X_FF, TRAVEL * 1000, 100 * SAG, ZETA))
    cases = [('ISO B', 20), ('ISO C', 20), ('cobbles', 15), ('kerb 25 mm', 15), ('kerb 25 mm', 25), ('pothole', 15), ('pothole', 25)]
    if len(sys.argv) > 1: cases = [c for c in cases if c[0].startswith(sys.argv[1])]
    out = []
    for rider in (60.0, 92.0, 130.0):
        for kind, v in cases:
            base = None
            for name, f, r in (('none', False, False), ('front', True, False), ('rear', False, True), ('both', True, True)):
                s = simulate(kind, v, rider, f, r); base = base or s
                key = 'aw_peak' if kind.startswith(('kerb', 'pothole')) else 'aw_rms'
                gain = 100 * (1 - s[key] / base[key])
                out.append(dict(rider=rider, road=kind, kmh=v, suspension=name, **{k: round(val, 3) for k, val in s.items()}, gain=round(gain, 1)))
                print('%3.0f kg | %-10s %2d km/h | %-5s | felt %s %.2f m/s2 (%+.0f %% vs none) | tyre load swing F %.2f R %.2f | lifts %.1f %% | travel %.0f/%.0f mm' % (
                    rider, kind, v, name, 'peak' if kind.startswith(('kerb', 'pothole')) else 'RMS ', s[key], -gain, s['dlc_f'], s['dlc_r'], 100 * s['lift'], s['travel_f'], s['travel_r']))
    json.dump(out, open(os.path.join(HERE, '..', 'out', 'ride10.json'), 'w'), indent=0)


if __name__ == '__main__': main()
