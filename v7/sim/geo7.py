# Steering-geometry search with the tyre crown (toroidal tyre == knife edge R-rc on a ground raised by rc).
# lam: axis tilt from vertical, + = top tilted BACK (head behind the wheel), - = top tilted FORWARD (head in front).
# c: geometric trail on the real ground (+ = contact patch behind the axis' ground point).
import math, sys, numpy as np
import os; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))   # whipple.py sits beside this file
from whipple import matrices, eig
D = math.pi/180; g = 9.81
R, RC = 0.100, 0.025
def build(lam_deg, c, ks, W=1.0, rider=92.0, h=1.80, m_board=12.0, m_front=1.8, m_wf=0.9, m_wr=0.9, front_cg_perp=None):
    lam = lam_deg*D
    # front assembly (arm + knuckle + axle): CG half-way between the wheel centre and the head, approx. 60 mm from the wheel centre towards the axis
    xH, zH = W - 0.06*math.copysign(1, lam), -(R - 0.01)
    deck = 0.1385
    xr = W*0.5; zr = -(deck + 0.55*h)
    Irxx = rider*(0.23*h)**2; Irzz = 2.4*rider/75
    mb = m_board; xb, zb = W*0.45, -0.11
    mB = rider + mb; xB = (rider*xr + mb*xb)/mB; zB = (rider*zr + mb*zb)/mB
    IBxx = Irxx + rider*(zr-zB)**2 + mb*(0.12**2) + mb*(zb-zB)**2
    IBzz = Irzz + rider*(xr-xB)**2 + mb*(W*0.35)**2 + mb*(xb-xB)**2
    p = dict(w=W, c=c, lam=lam, g=g, rR=R, mR=m_wr, IRxx=0.0022, IRyy=0.0037, Ispin_extra=0.0033,
             xB=xB, zB=zB, mB=mB, IBxx=IBxx, IByy=IBxx+IBzz, IBzz=IBzz, IBxz=-(rider*(xr-xB)*(zr-zB) + mb*(xb-xB)*(zb-zB)),
             xH=xH, zH=zH, mH=m_front, IHxx=0.004, IHyy=0.004, IHzz=0.004, IHxz=0.0,
             rF=R, mF=m_wf, IFxx=0.0018, IFyy=0.0034)
    # crown: knife edge R-rc on a ground raised by rc
    q = dict(p); q['rR'] = R - RC; q['rF'] = R - RC
    for k in ('zB', 'zH'): q[k] = q[k] + RC
    q['c'] = c - RC*math.tan(lam)
    return q
def evaluate(q, ks, cs=0.0):
    M = matrices(q)
    st0 = -(g*M['K0'][1,0])/(g*M['K0'][1,1] + ks)
    def gain(v):
        num = -(g*M['K0'][1,0] + v**2*M['K2'][1,0]); den = g*M['K0'][1,1] + v**2*M['K2'][1,1] + ks
        return math.cos(q['lam'])*num/den
    vs = np.arange(2.0, 13.01, 0.25)
    wo, wc = -99, -99
    for v in vs:
        ev = eig(q, v, ks, cs)
        osc = [e.real for e in ev if abs(e.imag) > 1e-6]; real = [e.real for e in ev if abs(e.imag) <= 1e-6]
        if osc: wo = max(wo, max(osc))
        if real: wc = max(wc, max(real))
    return dict(st0=st0, g10=gain(10/3.6), g20=gain(20/3.6), g35=gain(35/3.6), wo=wo, wc=wc, flop=g*q['mH']*0+0)
if __name__ == '__main__':
    print('BEHIND (axis top back):')
    for lam in (55, 60, 62, 65, 68, 70):
        for c in (0.0, 0.04, 0.06, 0.08, 0.10, 0.12):
            for ks in (2.0, 6.0, 12.0, 20.0):
                q = build(lam, c, ks); r = evaluate(q, ks)
                if r['wo'] < 0 and r['g20'] > 0:
                    print('  lam %3d c %3.0f ks %4.1f  c_eff %+5.1f  st0 %+5.2f g10 %+5.2f g20 %+5.2f g35 %+5.2f  osc %+6.2f  real %+6.2f' % (lam, c*1000, ks, q['c']*1000, r['st0'], r['g10'], r['g20'], r['g35'], r['wo'], r['wc']))
    print('IN FRONT (axis top forward):')
    for lam in (-15, -20, -25, -30, -35, -45, -60):
        for c in (-0.02, 0.0, 0.02, 0.04):
            for ks in (2.0, 6.0, 12.0, 20.0):
                q = build(lam, c, ks); r = evaluate(q, ks)
                if r['wo'] < 0 and r['g20'] > 0:
                    print('  lam %3d c %3.0f ks %4.1f  c_eff %+5.1f  st0 %+5.2f g10 %+5.2f g20 %+5.2f g35 %+5.2f  osc %+6.2f  real %+6.2f' % (lam, c*1000, ks, q['c']*1000, r['st0'], r['g10'], r['g20'], r['g35'], r['wo'], r['wc']))
