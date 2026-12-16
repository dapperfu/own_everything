"""springs10.py — the centring spring, chosen by the rider's weight (V10, 3 Dec). At our steering axis (62° from vertical, trail 70) one stiffness cannot serve every rider:
a light rider needs a soft spring to steer by leaning, a heavy one a stiff spring so the wheel does not flop when he stands still. Like a skateboard's bushings, the board
takes one of two ISO 10243 die springs of the same size (design8.SPRINGS: red up to SPLIT_KG, yellow above), on the pin r_p from the axis.
Each spring is checked for every rider weight from 50 to 150 kg with V7's model (v7/sim/geo7.py: Whipple bicycle + tyre crown + spring; masses from out/mass8.json):
  flop (safety): the softest spring the order list allows (its lowest catalogue rate, 10 % low) at least 1.2 x the flop stiffness (the wheel load's pull to turn the
     wheel further when the deck leans);
  steering by leaning (feel, V7 as set): steer per lean 0.3 to 1.2 at 15 km/h and at least 0.085 at 30 km/h, at both ends of the allowed catalogue rates;
  no wobble or weave: every oscillation from 7 to 47 km/h damped by 0.5/s or more, from the lowest rate 10 % low to the highest 10 % high.
PASS when every rider from 60 to 130 kg (the design's range) passes on the spring the weight rule gives him. Writes ../out/springs10.json.   python springs10.py"""
import os, sys, json, math
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'model')); sys.path.insert(0, os.path.join(HERE, '..', '..', 'v7', 'sim'))
from geo7 import build, evaluate, matrices
OUT = os.path.join(HERE, '..', 'out'); DES = json.load(open(os.path.join(OUT, 'design.json'))); M = json.load(open(os.path.join(OUT, 'mass8.json')))
G = 9.81; LAM, TRAIL, W = DES['LAM'], DES['TRAIL'], DES['W']; RP = DES['SPR']['r_p']; SPLIT = DES['SPLIT_KG']
B = M['bodies']; m_wf, m_wr, m_st = B.get('fwheel', 0.0), B.get('rwheel', 0.0), B.get('steer', 0.0); m_board = M['total_kg'] - m_wf - m_wr - m_st
hgt = lambda m: float(np.interp(m, (60.0, 92.0, 130.0), (1.65, 1.80, 1.95)))          # rider height with weight (V7's three riders)


def model(m, ks): return build(LAM, TRAIL / 1000.0, ks, W=W / 1000.0, rider=m, h=hgt(m), m_board=m_board, m_front=m_st, m_wf=m_wf, m_wr=m_wr)


def gains(m, ks):
    r = evaluate(model(m, ks), ks); return 0.5 * (r['g10'] + r['g20']), r['g20'] + (r['g35'] - r['g20']) * (10.0 / 15.0)


def judge(m, k_lo, k_hi):
    """a spring whose catalogue rate lies between k_lo and k_hi (N/mm), each +-10 %: the weakest one for the flop, both catalogue ends for the feel, the whole spread for the damping"""
    s = RP ** 2 / 1000.0; flop = -G * matrices(model(m, k_lo * s))['K0'][1, 1]; weak = 0.9 * k_lo * s
    (g15a, g30a), (g15b, g30b) = gains(m, k_lo * s), gains(m, k_hi * s)          # (the softer spring steers more: g15a >= g15b)
    osc = max(evaluate(model(m, k * s), k * s)['wo'] for k in (0.9 * k_lo, k_lo, k_hi, 1.1 * k_hi))
    ok = dict(flop=weak >= 1.2 * flop, lean=0.3 <= g15b and g15a <= 1.2 and min(g30a, g30b) >= 0.085, osc=osc <= -0.5)
    return dict(kg=m, flop=round(flop, 2), margin=round(weak / flop, 2), g15=[round(g15b, 3), round(g15a, 3)], g30=round(min(g30a, g30b), 3), osc=round(osc, 2), ok=all(ok.values()),
                why=[k for k, v in ok.items() if not v])


def main():
    print('masses (out/mass8.json): board %.1f, steered %.2f, front wheel %.2f, rear wheel %.2f kg; axis %.0f°, trail %.0f, pin %.1f mm from the axis' % (m_board, m_st, m_wf, m_wr, LAM, TRAIL, RP))
    res = {}; fails = []
    for key, s in DES['SPRINGS'].items():
        ks = s['k'] * RP ** 2 / 1000.0; lo_, hi_ = s['k_range']; rows = [judge(float(m), lo_, hi_) for m in range(50, 151, 2)]; good = [r['kg'] for r in rows if r['ok']]
        res[key] = dict(name=s['name'], k=s['k'], k_range=[lo_, hi_], ks=round(ks, 2), lo=min(good) if good else None, hi=max(good) if good else None, rows=rows)
        print('%-6s catalogue %3.0f-%3.0f N/mm (+-10 %%) -> %4.2f-%4.2f N m/rad: passes for riders %s' % (key, lo_, hi_, lo_ * RP ** 2 / 1000.0, hi_ * RP ** 2 / 1000.0,
              ('%.0f to %.0f kg' % (min(good), max(good))) if good else 'NONE'))
    for m in range(60, 131, 2):
        key = 'red' if m <= SPLIT else 'yellow'; r = next(x for x in res[key]['rows'] if x['kg'] == m)
        if not r['ok']: fails.append('%d kg on the %s spring: %s' % (m, key, ', '.join(r['why'])))
    print('rider | spring | flop margin (rate -10 %%, need 1.2) | steer/lean 15 km/h (0.3-1.2) | 30 km/h (>= 0.085) | slowest oscillation (<= -0.5 /s)')
    for m in (60, 76, 92, 96, 110, 130):
        key = 'red' if m <= SPLIT else 'yellow'; r = next(x for x in res[key]['rows'] if x['kg'] == m)
        print('%3d kg | %-6s | %.2f | %.2f-%.2f | %.3f | %+.1f /s %s' % (m, key, r['margin'], r['g15'][0], r['g15'][1], r['g30'], r['osc'], '' if r['ok'] else '  FAILS: ' + ', '.join(r['why'])))
    json.dump(dict(r_p=RP, split=SPLIT, springs=res, fails=fails), open(os.path.join(OUT, 'springs10.json'), 'w'), indent=0)
    print('SPRINGS: %s' % ('pass: every rider from 60 to 130 kg passes on the spring (red up to %.0f kg, yellow above)' % SPLIT if not fails else 'FAIL: ' + '; '.join(fails)))
    return 1 if fails else 0


if __name__ == '__main__': sys.exit(main())
