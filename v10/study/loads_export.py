"""loads_export.py — how every stress load case is applied, for the review page's LOADS workspace: ../out/loads8.json. Runs no FEA: it reads fea8.py's own case list
(make_cases) and repeats case_loads' statics (the feet on the deck, the tyre forces from the feet, the hinge's force and moment on each half).
Per case: the feet (where each presses: the nominal position and force; the published analysis adds its solved contact faces), the tyre contact forces, the hinge forces, the rider's mass and the g factors.
The rail ends' push at the hinge needs the meshed faces' height: here it is the middle of those faces (Y0 + 14 to the deck's underside), so it is marked approximate.
  ~/.venvs/boardcad/bin/python v10/study/loads_export.py"""
import os, sys, json, time
import numpy as np
from unittest.mock import patch
# Solver options are scoped while enumerating cases.
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'model'))
import fea8 as F
from cad8_base import W, XH, Y0, YT, YDU, DECK_HW
from collections import defaultdict
def _turn_placeholder(name,other): return dict(cases=defaultdict(lambda: dict(turn_mrad=0.0, right_share=0.5, total_Nm=0.0)))          # (the front's turn estimate: not a load)

LD = F.LD; MG = (LD['payload'] + LD['board']) * 9.81; PIN = np.array([XH, Y0, 0.0]); H_AB = 0.5 * ((Y0 + 14.0) + (YDU - 0.2)) - Y0


def tyres(feet, side, fx, half_fx):
    """each tyre's ground force (N) from the feet, as case_loads: the front takes the feet's moment about the rear contact / W, the rear the rest; side: -side x Fy; fx on half_fx's tyre"""
    Ft = sum(f for _, f in feet); Rf = sum(x * f for x, f in feet) / W; out = {}
    for half, Fy, cx in (('rear', Ft - Rf, 0.0), ('front', Rf, W)):
        out[half] = dict(at=[cx, 0.0, 0.0], F=[fx if half == half_fx else 0.0, Fy, -side * Fy])
    return out


def hinge(half, feet, zc_of, T):
    """the hinge's force and moment on this half (what the other half does to it), from this half's equilibrium; the rail ends' push carries the moment about z"""
    Fw = np.array(T[half]['F']); at = np.array(T[half]['at']); Fs = Fw.copy(); Ms = np.cross(at - PIN, Fw)
    if half=='front':Ms+=np.cross(np.array([W,Y0,0.])-at,[Fw[0],0.,0.])
    for x, f in feet:
        if (x < XH) != (half == 'rear'): continue
        p = np.array([x, YT, zc_of(x)]); Fs += [0.0, -f, 0.0]; Ms += np.cross(p - PIN, [0.0, -f, 0.0])
    return dict(F=[round(v, 1) for v in (-Fs).tolist()], M_Nm=[round(v / 1e3, 1) for v in (-Ms).tolist()], push=round(abs(Ms[2]) / H_AB, 0), push_approx=True)


def export():
    cases, seen = [], {}
    with patch.dict(os.environ,{'FEA_SPLIT':'half'}), patch.object(F,'_hinge_file',_turn_placeholder):
        inputs={h:F.make_cases(h) for h in ('rear','front')}
    for half in ('rear', 'front'):
        for c in inputs[half]:
            if c['gap'] or c['clamp'] != 'low': continue                   # (the same loads: only the hinge's fit or the screws' clamping differ)
            per_half = c['word'] in ('LC3', 'LC4'); key = c['word'] + ('_' + half if per_half else '')
            if key in seen:
                seen[key]['inputs'][half]=F.case_inputs(c,half);continue
            feet = c['feet']; tw = c['twist']; zc_of = lambda x, tw=tw: tw * (1.0 if x >= XH else -1.0)
            Ft = sum(f for _, f in feet); G = Ft / MG; T = tyres(feet, c['side'], c['fx'], half)
            T['front']['longitudinalAt']=[W,Y0,0.]
            cases.append(dict(id=key, case=c['word'], name=c['name'] + (' (%s half)' % half if per_half else ''), half=half if per_half else 'both', req=c['req'],
                              g=round(G, 3), side_g=round(c['side'] * G, 3), side=c['side'], fx=round(c['fx'], 1), twist_mm=tw,
                              feet=[dict(x=float(x), y=float(YT), z=float(zc_of(x)), size=[100.0, 100.0], F=[0.0, float(-f), 0.0], share=round(f / Ft, 4), half='rear' if x < XH else 'front') for x, f in feet],
                              inputs={half:F.case_inputs(c,half)},tyres=T, hinge={h: hinge(h, feet, zc_of, T) for h in ('rear', 'front')}))
            seen[key]=cases[-1]
    return dict(t=round(time.time()), source='v10/model/fea8.py make_cases + case_loads (VERSION %d)' % F.VERSION, rider_kg=LD['payload'], board_kg=LD['board'], mg_N=round(MG, 1),
                W=W, XH=XH, Y0=Y0, YT=YT, deck_hw=DECK_HW, twist_mm=F.TWIST, pad_mm=100.0, frame='x to the nose (rear contact 0, front W), y up, z to the right; mm, N', cases=cases)


if __name__ == '__main__':
    d = export(); out = os.path.join(HERE, '..', 'out', 'loads8.json')
    json.dump(d, open(out, 'w'), indent=1); print('%s: %d cases (%s)' % (os.path.normpath(out), len(d['cases']), ', '.join(c['id'] for c in d['cases'])))
