"""compare_front.py — V10's front end: every option scored on the same checks before anything is drawn.
Options: A today's design (V9); A1 trail 87, spring 13.5 (3 Dec 02:00; dropped: no flop margin, and the head would rise 9 mm); A3 today's head, the pin 8.5 mm from the axis
and the spring chosen by the rider's weight (red / yellow die spring, springs10.py); B a 45° axis (head 16 mm into the deck's nose); D a flat linkage of our own, pivots
square to the deck (trail 75, spring 10; modelled by its virtual axis at straight-ahead); D2 = D + a damper.
Scores: V7's stability and steering criteria for 60/92/130 kg (v7/sim/geo7: the spring 10 % soft at least 1.2 x the flop stiffness, slowest oscillation 7-47 km/h <= -0.5 /s,
steer per lean at 15 km/h 0.3-1.2, at 30 km/h >= 0.085; until 3 Dec 08:00 the flop was checked as 'spring >= 12', right only at trail 70),
the wheel's lean in a 6 m turn at 15 km/h and a 2.5 m turn at 8 km/h (board 16.4° / 11.4°), the steering travel for 2.4 m, fit, and the hardware that changes (weight and cost
deltas are estimates from the parts list, marked as such). What this cannot judge yet: large-angle behaviour of a linkage, pivot play and wear, strength (hand checks then FE),
the folded fit; those come for the options that survive.   python compare_front.py"""
import os, sys, json, math
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'model')); sys.path.insert(0, os.path.join(HERE, '..', '..', 'v7', 'sim')); sys.path.insert(0, HERE)
import design8 as D8
from geo7 import build, evaluate, matrices
import steer_turns as ST, geo10 as G10
P = json.load(open(os.path.join(HERE, '..', 'out', 'parts.json'))); P = P['parts'] if isinstance(P, dict) else P
keep = [p for p in P if not p.get('kit') == 'public' and not p.get('rear') == 'plain' and '@' not in p['id']]
m = lambda b: sum((p.get('mass_g') or 0.0) for p in keep if p.get('body') in b) / 1000.0
m_wf, m_wr, m_st = m({'fwheel'}), m({'rwheel'}), m({'steer'}); m_all = sum((p.get('mass_g') or 0.0) for p in keep) / 1000.0
OPT = [  # name, tilt from vertical, trail mm, spring N m/rad (one, or one per rider 60/92/130 kg), damper N m s/rad, steered kg, board kg change, linkage (wheel square to the deck), fit, hardware note
    ('A  today (V9)', 62.0, 70.0, 15.8, 0.0, m_st, 0.0, False, 'fits (as built)', 'as V9'),
    ('A1 trail 87, spring 13.5', 62.0, 87.0, 13.5, 0.0, m_st, 0.0, False, 'NO: the head rises 9 mm; folded, the bearing and front plate hit the rear rail, pan and motor (3 Dec)', 'same parts, longer legs'),
    ('A3 today, spring by weight', 62.0, 70.0, (D8.KS_RED, D8.KS, D8.KS), 0.0, m_st, 0.0, False, 'fits (as built: pin 8.5 from the axis)', 'red die spring up to %.0f kg, yellow above (+EUR 4)' % D8.SPLIT_KG),
    ('B  45° axis', 45.0, 48.0, 13.5, 0.0, m_st, 0.0, False, 'head 16 mm into the deck nose: nose must change', 'same parts, new head angle, nose reshaped'),
    ('D  own linkage', 0.0, 75.0, 10.0, 0.0, 0.7, -1.0, True, 'wheel ahead of the nose; folded +18 % (arms 23-25 mm deep, 3 Dec)', '- RU85, crown, spacer rings (est. -1.0 kg, -EUR 80); + 2 arms, 4 pivots, sleeves'),
    ('D2 = D + damper', 0.0, 75.0, 10.0, 1.0, 0.85, -0.85, True, 'as D', 'as D + a small shock as spring and damper (est. +EUR 15-25)')]


def score(name, lam, c, ks, cs, m_front, dmass, square, fit, hw):
    """V7's criteria for 60/92/130 kg: flop (spring 10 % soft >= 1.2 x the flop stiffness), steer per lean 0.3-1.2 at 15 km/h, >= 0.085 at 30, oscillation <= -0.5 /s"""
    rows = []; kss = ks if isinstance(ks, tuple) else (ks, ks, ks)
    for (rider, h), k in zip(((60.0, 1.65), (92.0, 1.80), (130.0, 1.95)), kss):
        q = build(lam, c / 1000.0, k, W=D8.W / 1000.0, rider=rider, h=h, m_board=m_all - m_wf - m_wr - m_st + dmass, m_front=m_front, m_wf=m_wf, m_wr=m_wr); r = evaluate(q, k, cs)
        flop = -9.81 * matrices(q)['K0'][1, 1]
        g15 = 0.5 * (r['g10'] + r['g20']); g30 = r['g20'] + (r['g35'] - r['g20']) * (10.0 / 15.0); rows.append((g15, g30, r['wo'], 0.9 * k / flop if flop > 1e-9 else 99.0))
    ok = all(w <= -0.5 and 0.3 <= g15 <= 1.2 and g30 >= 0.085 and fm >= 1.2 for g15, g30, w, fm in rows)
    if square: lean6, lean25, travel = 16.4, 11.4, math.degrees(math.atan(D8.W / 2400.0))          # a wheel square to the deck leans as the board; it yaws by the heading itself
    else:
        U, A, G0 = ST.geometry(lam, c); t6, t25 = ST.by_radius(6.0, 15, U, A, G0), ST.by_radius(2.5, 8, U, A, G0); lean6, lean25 = t6['tilt'], t25['tilt']; travel = t25['steer']
    return dict(option=name, ok=ok, g15=[round(g, 2) for g, _, _, _ in rows], g30=round(min(g for _, g, _, _ in rows), 3), osc=round(max(w for _, _, w, _ in rows), 1),
                flop=round(min(f for _, _, _, f in rows), 2), lean6=round(lean6, 1), lean25=round(lean25, 1), travel=round(travel, 1), fit=fit, hardware=hw)


def main():
    res = [score(*o) for o in OPT]
    print('option | V7 criteria | flop margin (min, need 1.2) | steer/lean 15 km/h (60/92/130) | 30 km/h (min) | slowest oscillation | wheel lean 6 m@15 (board 16.4) | 2.5 m@8 (board 11.4) | travel for 2.4 m | fit | hardware')
    for r in res:
        print('%-27s | %-6s | %.2f | %s | %.3f | %s | %5.1f° | %5.1f° | %4.1f° | %s | %s' % (r['option'], 'passes' if r['ok'] else 'FAILS', r['flop'], '/'.join('%.2f' % g for g in r['g15']), r['g30'],
              'none left' if r['osc'] <= -98 else '%+.1f /s' % r['osc'], r['lean6'], r['lean25'], r['travel'], r['fit'], r['hardware']))
    json.dump(res, open(os.path.join(HERE, '..', 'out', 'front_compare.json'), 'w'), indent=1)


if __name__ == '__main__': main()
