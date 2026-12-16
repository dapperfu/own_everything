"""geo10.py — V10's steering geometry search (2 Dec: a more upright steering axis, as on a SpeedBoard). Every candidate axis (tilt from vertical LAM,
trail C, centring spring KS) is judged on everything at once:
  stability (V7's model, v7/sim/geo7.py, on V10's masses): slowest oscillation 7-47 km/h damped by 0.5/s or more; steer per lean at 15 km/h 0.3-1.2, at 30 km/h >= 0.085; riders 60, 92, 130 kg;
  the flop (3 Dec 08:00; until then 'KS >= 12', right only at trail 70): the spring, 10 % soft, at least 1.2 x the flop stiffness for each rider (it grows with trail);
  how upright the wheel stays (steer_turns.by_radius): its lean in a 6 m turn at 15 km/h and a 2.5 m turn at 8 km/h, against the board's;
  the turning circle: 2.4 m or tighter at the stop, with the die spring's travel (<= 11 mm, 25 % of 44) at that stop;
  packaging: the head stack (crown 8, spacer 1.5, RU85 15, spacer 1.5, front plate 10 along the axis, Ø120 ring) starts 8 mm past where the axis leaves the grown tyre; its
  highest point must stay under the deck's underside where it is (or ahead of the deck's nose: then it stands above the nose, the SpeedBoard-like layout, reported as such).
Prints the candidates that pass, best upright first.   python geo10.py"""
import os, sys, math, json
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'model')); sys.path.insert(0, os.path.join(HERE, '..', '..', 'v7', 'sim')); sys.path.insert(0, HERE)
import design8 as D8
from geo7 import build, evaluate, matrices
import steer_turns as ST
HEAD_LEN, RING_R, GAP_TYRE = 36.0, 60.0, 8.0
P = json.load(open(os.path.join(HERE, '..', 'out', 'parts.json'))); P = P['parts'] if isinstance(P, dict) else P
keep = [p for p in P if not p.get('kit') == 'public' and not p.get('rear') == 'plain' and '@' not in p['id']]
m = lambda bodies: sum((p.get('mass_g') or 0.0) for p in keep if p.get('body') in bodies) / 1000.0
m_wf, m_wr, m_front = m({'fwheel'}), m({'rwheel'}), m({'steer'}); m_board = sum((p.get('mass_g') or 0.0) for p in keep) / 1000.0 - m_wf - m_wr - m_front
T = D8.tyre_torus(D8.W, D8.Y0)                                                     # the grown tyre's surface points (x, y, z)


def head(lam, c):
    """where the head stack sits: (lowest t, highest point y, its x, the deck's underside there or None past the nose)"""
    U = np.array([-math.sin(math.radians(lam)), math.cos(math.radians(lam)), 0.0]); G0 = np.array([D8.W + c, 0.0, 0.0])
    v = T - G0; t = v @ U; rho = np.linalg.norm(v - np.outer(t, U), axis=1); t_exit = float(t[rho < 3.0].max())
    t0 = t_exit + GAP_TYRE; t1 = t0 + HEAD_LEN
    top = G0 + U * t1; perp = np.array([math.cos(math.radians(lam)), math.sin(math.radians(lam)), 0.0])          # the ring's edge reaches RING_R across the axis, up-forward
    hi = top + perp * RING_R if perp[1] > 0 else top - perp * RING_R
    s = D8.W - hi[0]; under = D8.front_under_at_s(s) if s > 0 else 999.0
    return t0, float(hi[1]), float(hi[0]), (None if under >= 998 else float(under))


def main():
    print('masses: board %.1f, steered %.2f, front wheel %.2f, rear wheel %.2f kg' % (m_board, m_front, m_wf, m_wr))
    rows = []
    for lam in (25.0, 30.0, 35.0, 40.0, 45.0, 50.0, 62.0):
        for c_eff in (15.0, 23.0, 30.0, 40.0):
            c = c_eff + D8.RC * math.tan(math.radians(lam))
            for ks in (12.0, 13.5, 15.8, 18.0):
                ok_rider = []
                for rider, h in ((60.0, 1.65), (92.0, 1.80), (130.0, 1.95)):
                    q = build(lam, c / 1000.0, ks, W=D8.W / 1000.0, rider=rider, h=h, m_board=m_board, m_front=m_front, m_wf=m_wf, m_wr=m_wr); r = evaluate(q, ks)
                    g15 = 0.5 * (r['g10'] + r['g20']); g30 = r['g20'] + (r['g35'] - r['g20']) * (10.0 / 15.0); flop = -9.81 * matrices(q)['K0'][1, 1]
                    ok_rider.append((r['wo'] <= -0.5 and 0.3 <= g15 <= 1.2 and g30 >= 0.085 and 0.9 * ks >= 1.2 * flop, g15, r['wo']))
                if not all(o for o, _, _ in ok_rider): continue
                U, A, G0 = ST.geometry(lam, c)
                t6, t25 = ST.by_radius(6.0, 15, U, A, G0), ST.by_radius(2.5, 8, U, A, G0)
                if t25['steer'] is None: continue
                d_stop = t25['steer']                                                    # the 2.5 m turn's axis turn: the stop must allow it (2.4 m is a little more)
                k = 149.0; r_p = math.sqrt(1000.0 * ks / k); travel = 1.0 + r_p * math.sin(math.radians(min(90.0, d_stop * 1.05)))
                t0, hy, hx, under = head(lam, c)
                fits = (under is not None and hy <= under - 3.0)
                rows.append(dict(lam=lam, c=round(c, 1), c_eff=c_eff, ks=ks, g15=[round(g, 2) for _, g, _ in ok_rider], damp=round(max(w for _, _, w in ok_rider), 1),
                                 lean6=round(t6['tilt'], 1), board6=round(t6['phi'], 1), lean25=round(t25['tilt'], 1), board25=round(t25['phi'], 1), stop=round(d_stop * 1.05, 1),
                                 travel=round(travel, 1), head_top=round(hy, 1), head_x=round(hx, 1), deck=None if under is None else round(under, 1), fits=fits and travel <= 11.0))
    rows.sort(key=lambda r: (not r['fits'], r['lean6'] / r['board6']))
    print('tilt | trail (eff.) | spring | steer/lean 15 km/h (60/92/130 kg) | damping | wheel lean 6 m@15 (board) | 2.5 m@8 (board) | stop | spring travel | head top y at x | deck there | fits')
    for r in rows[:40]:
        print('%4.0f° | %5.1f (%2.0f) mm | %4.1f | %s | %+5.1f /s | %5.1f° (%4.1f°) | %5.1f° (%4.1f°) | %4.1f° | %4.1f mm | %5.1f at %6.1f | %s | %s' % (
            r['lam'], r['c'], r['c_eff'], r['ks'], '/'.join('%.2f' % g for g in r['g15']), r['damp'], r['lean6'], r['board6'], r['lean25'], r['board25'], r['stop'], r['travel'], r['head_top'], r['head_x'],
            '%.1f' % r['deck'] if r['deck'] is not None else 'past the nose', 'YES' if r['fits'] else 'no'))
    json.dump(rows, open(os.path.join(HERE, '..', 'out', 'geo10.json'), 'w'), indent=0)
    print('%d candidates pass the riding criteria; %d also fit under the deck' % (len(rows), sum(r['fits'] for r in rows)))


if __name__ == '__main__': main()
