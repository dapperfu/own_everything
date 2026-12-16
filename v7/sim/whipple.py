"""Linearised Whipple bicycle model (Meijaard, Papadopoulos, Ruina, Schwab 2007),
plus a steering spring k_s [Nm/rad] and steering damper c_s [Nms/rad].
z axis points DOWN (benchmark convention): heights above ground are negative z."""
import numpy as np

def matrices(p):
    w,c,lam,g = p['w'],p['c'],p['lam'],p['g']
    rR,mR,IRxx,IRyy = p['rR'],p['mR'],p['IRxx'],p['IRyy']
    xB,zB,mB = p['xB'],p['zB'],p['mB']
    IBxx,IByy,IBzz,IBxz = p['IBxx'],p['IByy'],p['IBzz'],p['IBxz']
    xH,zH,mH = p['xH'],p['zH'],p['mH']
    IHxx,IHyy,IHzz,IHxz = p['IHxx'],p['IHyy'],p['IHzz'],p['IHxz']
    rF,mF,IFxx,IFyy = p['rF'],p['mF'],p['IFxx'],p['IFyy']
    IRyy_spin = IRyy + p.get('Ispin_extra',0.0)   # geared motor rotor adds spin angular momentum
    mT = mR+mB+mH+mF
    xT = (xB*mB + xH*mH + w*mF)/mT
    zT = (-rR*mR + zB*mB + zH*mH - rF*mF)/mT
    ITxx = IRxx+IBxx+IHxx+IFxx + mR*rR**2 + mB*zB**2 + mH*zH**2 + mF*rF**2
    ITxz = IBxz+IHxz - mB*xB*zB - mH*xH*zH + mF*w*rF
    IRzz, IFzz = IRxx, IFxx
    ITzz = IRzz+IBzz+IHzz+IFzz + mB*xB**2 + mH*xH**2 + mF*w**2
    mA = mH+mF
    xA = (xH*mH + w*mF)/mA
    zA = (zH*mH - rF*mF)/mA
    IAxx = IHxx+IFxx + mH*(zH-zA)**2 + mF*(rF+zA)**2
    IAxz = IHxz - mH*(xH-xA)*(zH-zA) + mF*(w-xA)*(rF+zA)
    IAzz = IHzz+IFzz + mH*(xH-xA)**2 + mF*(w-xA)**2
    uA = (xA-w-c)*np.cos(lam) - zA*np.sin(lam)
    IAll = mA*uA**2 + IAxx*np.sin(lam)**2 + 2*IAxz*np.sin(lam)*np.cos(lam) + IAzz*np.cos(lam)**2
    IAlx = -mA*uA*zA + IAxx*np.sin(lam) + IAxz*np.cos(lam)
    IAlz = mA*uA*xA + IAxz*np.sin(lam) + IAzz*np.cos(lam)
    mu = c/w*np.cos(lam)
    SR, SF = IRyy_spin/rR, IFyy/rF
    ST = SR+SF
    SA = mA*uA + mu*mT*xT
    M = np.array([[ITxx, IAlx+mu*ITxz],[IAlx+mu*ITxz, IAll+2*mu*IAlz+mu**2*ITzz]])
    K0 = np.array([[mT*zT, -SA],[-SA, -SA*np.sin(lam)]])
    K2 = np.array([[0, (ST-mT*zT)/w*np.cos(lam)],[0, (SA+SF*np.sin(lam))/w*np.cos(lam)]])
    C1 = np.array([[0, mu*ST + SF*np.cos(lam) + ITxz/w*np.cos(lam) - mu*mT*zT],
                   [-(mu*ST + SF*np.cos(lam)), IAlz/w*np.cos(lam) + mu*(SA + ITzz/w*np.cos(lam))]])
    return dict(M=M,K0=K0,K2=K2,C1=C1,mT=mT,xT=xT,zT=zT,SA=SA,mu=mu)

def eig(p, v, ks=0.0, cs=0.0):
    m = matrices(p)
    M,K0,K2,C1 = m['M'],m['K0'],m['K2'],m['C1']
    K = p['g']*K0 + v**2*K2 + np.array([[0,0],[0,ks]])
    C = v*C1 + np.array([[0,0],[0,cs]])
    Mi = np.linalg.inv(M)
    A = np.block([[np.zeros((2,2)), np.eye(2)],[-Mi@K, -Mi@C]])
    return np.linalg.eigvals(A)

BENCH = dict(w=1.02,c=0.08,lam=np.pi/10,g=9.81,rR=0.3,mR=2,IRxx=0.0603,IRyy=0.12,
             xB=0.3,zB=-0.9,mB=85,IBxx=9.2,IByy=11,IBzz=2.8,IBxz=2.4,
             xH=0.9,zH=-0.7,mH=4,IHxx=0.05892,IHyy=0.06,IHzz=0.00708,IHxz=-0.00756,
             rF=0.35,mF=3,IFxx=0.1405,IFyy=0.28)

def stable_window(p, ks=0.0, cs=0.0, vmax=15, n=3001):
    vs = np.linspace(0.01, vmax, n); st = []
    for v in vs: st.append(np.max(np.real(eig(p, v, ks, cs))) < 0)
    st = np.array(st)
    if not st.any(): return None
    i = np.argmax(st); j = len(st)-1-np.argmax(st[::-1])
    return vs[i], vs[j], st

if __name__ == '__main__':
    m = matrices(BENCH)
    np.set_printoptions(precision=10, suppress=True)
    print('M  =', m['M'].tolist()); print('K0 =', m['K0'].tolist()); print('K2 =', m['K2'].tolist()); print('C1 =', m['C1'].tolist())
    # published values (Meijaard et al. 2007, Table 2)
    ref = dict(M=[[80.81722,2.31941332208709],[2.31941332208709,0.29784188199686]],
               K0=[[-80.95,-2.59951685249872],[-2.59951685249872,-0.80329488458618]],
               K2=[[0,76.59734589573222],[0,2.65431523794604]],
               C1=[[0,33.86641391492494],[-0.85035641456978,1.68540397397560]])
    for k in ref: print(k, 'max abs diff vs paper:', float(np.max(np.abs(np.array(ref[k])-m[k]))))
    lo, hi, _ = stable_window(BENCH, vmax=10, n=20001)
    print('self-stable window: %.5f .. %.5f m/s  (paper: weave 4.29238, capsize 6.02426)' % (lo, hi))
