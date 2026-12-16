"""stab_axes.py — is a steeper steering axis stable? V7's linear lean-steer model with the tyre crown (v7/sim/geo7.py, Whipple + steering spring) on V10's masses
(../out/parts.json). For each axis (tilt from vertical) the trail keeps the same effective trail as now (23 mm with the 25 mm crown). Criteria as V7 (stab4/stab7):
the slowest oscillation (wobble or weave) from 7 to 47 km/h must be damped by 0.5/s or more; steer per lean at 15 km/h 0.3-1.2; at 30 km/h at least 0.085.
    python stab_axes.py"""
import os, sys, json, math
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'v7', 'sim'))
from geo7 import build, evaluate
P = json.load(open(os.path.join(HERE, '..', 'out', 'parts.json'))); P = P['parts'] if isinstance(P, dict) else P
m = lambda bodies: sum((p.get('mass_g') or 0.0) for p in P if p.get('body') in bodies and not p.get('kit') == 'public' and not p.get('rear') == 'plain' and '@' not in p['id']) / 1000.0
m_wf, m_wr, m_front = m({'fwheel'}), m({'rwheel'}), m({'steer'})
m_all = sum((p.get('mass_g') or 0.0) for p in P if not p.get('kit') == 'public' and not p.get('rear') == 'plain' and '@' not in p['id']) / 1000.0
m_board = m_all - m_wf - m_wr - m_front; W = 1.1189
print('masses: board %.1f kg, steered %.2f, front wheel %.2f, rear wheel %.2f (all %.1f)' % (m_board, m_front, m_wf, m_wr, m_all))
print('axis | trail | spring | rider | steer/lean still | at 15 km/h | at 30 km/h | slowest oscillation | verdict')
for lam in (62, 50, 40, 30, 25):
    c = 0.023 + 0.025 * math.tan(math.radians(lam))
    for ks in (15.8, 25.0, 40.0):
        worst = []
        for rider, h in ((60.0, 1.65), (92.0, 1.80), (130.0, 1.95)):
            q = build(lam, c, ks, W=W, rider=rider, h=h, m_board=m_board, m_front=m_front, m_wf=m_wf, m_wr=m_wr); r = evaluate(q, ks)
            g15 = 0.5 * (r['g10'] + r['g20']); g30 = r['g20'] + (r['g35'] - r['g20']) * (10.0 / 15.0)
            ok = r['wo'] <= -0.5 and 0.3 <= g15 <= 1.2 and g30 >= 0.085
            worst.append(ok)
            print('%3d° | %3.0f mm | %4.1f | %3.0f kg | %6.2f | %6.2f | %6.3f | %+6.2f /s | %s' % (lam, c * 1000, ks, rider, r['st0'], g15, g30, r['wo'], 'ok' if ok else 'FAILS'))
        print('      -> %s' % ('passes for all riders' if all(worst) else 'fails for %d of 3 riders' % worst.count(False)))
