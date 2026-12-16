"""folded_stand8.py — the folded board on the floor (rear frame; standing = -x down, both tyres on the floor) and carried by its grip.
1. On its wheels, tilted like a trolley by theta about the rear axle: towards the folded front deck nothing but the tyres may touch; towards the rear deck the first things to touch are
   the two feet (the round ends of the rear plates).
2. Leaning on its feet (new and worn tyres, 2 mm of tyre squash): only tyres and feet touch, and the balance point (every part's own mass and centre) lies well inside the base: rear tyre,
   front tyre, both feet. The same with one tyre 2 mm softer than the other.
3. On a sloping floor the wheels can roll: only the feet's friction holds them (GRIP: bare metal on a smooth floor). Rolling starts where the floor falls away from the feet.
4. Nothing latches the folded board shut: what keeps the halves together is gravity, when it hangs from the grip and when it leans on its feet (there the floor is in the front wheel's way).
Exits 1 if anything else touches first, if it tips before MIN_TIP degrees in any direction, rolls before MIN_ROLL, or if gravity would open it. Writes ../out/folded_stand8.json"""
import sys, os, math, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)) + '/../model')
import numpy as np, cad8, kin8, cad8_mid as M, cad8_front as FR
from scipy.optimize import linprog
from shapely.geometry import MultiPoint, Point
from collide8 import tess
from cad8_base import Y0, XH
from export8 import massprops
MIN_ROLL, GRIP = 2.0, 0.25         # degrees: a pavement's 2 % (1.15 degrees) and more to spare, even with bare metal feet on a smooth floor (rubber: 0.5)
MIN_TIP = 4.0                      # degrees in any direction (until 1 Dec, the single leg: 3.4)
FEET = {'drv': 'left foot', 'rplt': 'right foot'}
parts = cad8.build(); kin8.set_lock(M.LOCK_A, M.LK['rel'], M.LOCK_TWIST)
if hasattr(kin8, 'set_latch'): import cad8_latch as LA; kin8.set_latch(LA.LT['travel'], LA.LT['moves'])          # (the manual version: the wheel is slid aside by hand)
else: kin8.set_crank(**FR.CRANK)
FOLDED = dict(hlock=1, fold=180, **(dict(wheel=1) if hasattr(kin8, 'set_latch') else {})); res = {}; T = kin8.poses(FOLDED); V, TY, HALF = [], {}, {}
REAR = ('rear', 'rwheel', 'grip', 'hookl', 'hookr')
for p in [q for q in parts if q.id != 'bayf'] + __import__('mass8').public_kit():          # (the public board: the folded board's weight and balance with its kit, as mass8 weighs it, without the stress model's front panel)
    Mx = T[p.body]; mp = massprops(p); h = HALF.setdefault('rear' if p.body in REAR else 'front', [0.0, np.zeros(3)]); h[0] += mp['mass_g']; h[1] += mp['mass_g'] * (Mx @ np.array(mp['cg'] + [1.0]))[:3]
    vp = np.vstack([v for v, t in tess(p.shape, 0.3)]); vw = vp @ Mx[:3, :3].T + Mx[:3, 3]
    if p.id in ('rtyre', 'ftyre'): TY[p.id] = vw
    if p.bom != 'wheel': V.append((p.id, vw))
HALF = {k: (m, c / m) for k, (m, c) in HALF.items()}; mass = sum(m for m, _ in HALF.values()); CG = sum(m * c for m, c in HALF.values()) / mass; AX = np.array([0.0, Y0, 0.0])
print('folded: %.2f kg, CG (rear frame) %.1f %.1f %.1f; rear half %.2f kg, front half %.2f kg' % (mass / 1000, *CG, HALF['rear'][0] / 1e3, HALF['front'][0] / 1e3))
down = lambda th: np.array([-math.cos(th), math.sin(th), 0.0])            # th > 0: leaning towards the rear deck
side_ = lambda th: np.array([math.sin(th), math.cos(th), 0.0])            # along the floor, towards the feet


def touches(R, sgn, stop):
    for th in np.arange(0.0, stop, 0.02):
        d = down(sgn * math.radians(th)); top = max((float(((v - AX) @ d).max()), pid) for pid, v in V)
        if top[0] >= R - 2.0: return round(float(th), 2), top[1]
    return None


ok = True
for R in (96.0, 100.0):
    a, b = touches(R, -1.0, 75.0), touches(R, 1.0, 30.0); res['wheels R%.0f' % R] = dict(towards_front_deck=a, towards_rear_deck=b); ok &= a is None and b is not None and b[1] in FEET
    print('on its wheels, tyre R %.0f: towards the folded front deck %s; towards the rear deck %s' % (R, 'nothing else touches up to 75 degrees' if a is None else 'TOUCHES %s' % (a,), b))
for R, dR, tag in ((100.0, 0.0, 'new tyres'), (96.0, 0.0, 'worn tyres'), (100.0, -2.0, 'front tyre 2 mm softer')):
    th_hit = touches(R, 1.0, 30.0); th = math.radians(th_hit[0]); d, hd = down(th), side_(th); hz = lambda q: np.array([float((q - AX) @ hd), float(q[2])])
    near = sorted(((round(float(((v - AX) @ d).max() - (R - 2.0)), 1), pid) for pid, v in V), reverse=True)[:5]; foot = {}
    for pid, v in V:
        if pid in FEET: k = (v - AX) @ d; q = v[k > k.max() - 0.05]; foot[pid] = [hz(x) for x in (q[int(np.argmin(q[:, 2]))], q[int(np.argmax(q[:, 2]))])]
    ty = {k: hz(np.array([0.0, Y0, 0.5 * (v[:, 2].min() + v[:, 2].max())])) for k, v in TY.items()}
    cg = hz(CG); high = float((CG - AX) @ -d) + R - 2.0; base = [ty['rtyre'], ty['ftyre']] + [q for f in foot.values() for q in f]; hull = MultiPoint([tuple(q) for q in base]).convex_hull
    inside = hull.contains(Point(*cg)); m_ = hull.exterior.distance(Point(*cg)) * (1 if inside else -1); Lf = float(np.mean([q[0] for f in foot.values() for q in f])) - float(ty['rtyre'][0]); hc = float(cg[0] - ty['rtyre'][0])
    if dR: m_ -= abs(dR) * high / FR.S_FOLD; th_hit = (th_hit[0], th_hit[1])          # (a softer front tyre lets the board lean sideways by dR over the distance between the wheels)
    roll = lambda mu: round(math.degrees(math.asin(max(0.0, min(1.0, mu * hc / (Lf + mu * high))))), 1)                # W sin a = mu W (hc - high sin a) / Lf
    top = max(float(((v - AX) @ -d).max()) + R - 2.0 for _, v in V + list(TY.items())); tip = math.degrees(math.atan2(m_, high))
    # opening: h up, rotation w of the whole, the front half's opening o (its wheel moves away from the rear half): the floor stops what would go down into it
    pin = hz(np.array([XH, Y0, 0.0]))[0]; xs = dict(r=float(ty['rtyre'][0]), f=float(hz(T['fwheel'][:3, :3] @ np.array([2 * XH, Y0, 0.0]) + T['fwheel'][:3, 3])[0]), foot=Lf + float(ty['rtyre'][0]))
    mr, mf = HALF['rear'][0] / 1e3, HALF['front'][0] / 1e3; cr, cf = hz(HALF['rear'][1])[0], hz(HALF['front'][1])[0]
    q = linprog([mr + mf, mr * cr + mf * cf, mf * (cf - pin) * -1.0], A_ub=-np.array([[1, xs['r'], 0], [1, xs['foot'], 0], [1, xs['f'], -(xs['f'] - pin)]]), b_ub=[0, 0, 0], bounds=[(None, None), (None, None), (1.0, 1.0)])
    hold = float(q.fun) * 9.81e-3 if q.success else -1.0                  # N·m needed at the hinge to start opening it
    r_ = res['feet ' + tag] = dict(lean_deg=th_hit[0], first=th_hit[1], next=near, cg=[round(float(c), 1) for c in CG], mass_kg=round(mass / 1000, 2), cg_h=round(hc, 1), feet_h=round(Lf, 1),
                                   feet_z=[round(float(x[1]), 1) for f in foot.values() for x in f], margin_mm=round(float(m_), 1), tip_deg=round(tip, 1), roll_deg=roll(GRIP), roll_deg_rubber=roll(0.5),
                                   feet_N=round(mass * 9.81e-3 * hc / Lf, 1), top_mm=round(top), push_N=round(mass * 9.81e-3 * m_ / top, 1), opens_at_Nm=round(hold, 1))
    others = [x for x in near if x[1] not in FEET]; fine = th_hit[1] in FEET and len(foot) == 2 and near[0][1] in FEET and near[1][1] in FEET and others[0][0] < -2.0
    ok &= bool(fine and inside and tip >= MIN_TIP - (1.0 if dR else 0.0) and r_['roll_deg'] >= MIN_ROLL and hold > 1.0)
    print('leaning on its feet, %s: %.2f degrees; touching %s, the nearest other part %.1f mm above the floor (%s)' % (tag, th_hit[0], [x[1] for x in near[:2]], -others[0][0], others[0][1]))
    print('   feet %.0f mm from the wheels, balance point %.0f mm: %.1f mm inside the base = tips at %.1f degrees; %.0f N on the feet; a push of %.1f N at the top (%d mm) tips it' % (Lf, hc, m_, tip, r_['feet_N'], r_['push_N'], r_['top_mm']))
    print('   where the floor falls away from the feet it starts to roll at %.1f degrees (bare metal) or %.1f (rubber); opening it takes %.1f N·m' % (r_['roll_deg'], r_['roll_deg_rubber'], hold))
# hanging from the grip (on the hinge pin): the whole hangs with its balance point under the pin; each half's own centre then pulls it towards the other one
P_ = np.array([XH, Y0]); g_ = CG[:2] - P_; g_ /= np.linalg.norm(g_); out = {}
for k, (m, c) in HALF.items(): r = c[:2] - P_; lever = float(g_[0] * r[1] - g_[1] * r[0]); out[k] = (m / 1e3 * 9.81 * lever / 1e3)          # + turns it one way, - the other way
shut = out['front']; res['hanging'] = dict(closing_Nm=round(shut, 1), halves_balance=round(out['rear'] + out['front'], 3)); ok &= out['rear'] < 0 < out['front']          # (the rear half is turned towards -y, the folded front half towards +y: together)
print('hanging from the grip: gravity presses the halves together with %.1f N·m (both halves must agree: %.3f left over)' % (shut, out['rear'] + out['front']))
res['ok'] = bool(ok)
json.dump(res, open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'out', 'folded_stand8.json'), 'w'), indent=1)
print('FOLDED STAND: %s' % ('pass' if ok else 'FAIL')); sys.exit(0 if ok else 1)
