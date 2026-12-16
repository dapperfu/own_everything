""""""
from cad8_base import *
import cad8_mid as MID
import cad8_front as FR
from shapely.geometry import Point, Polygon, LineString, box as sbox
from shapely.ops import unary_union
T_BAR = (279.75, 287.75)
(W5, W5S) = (L.DIN9021[5][2], L.DIN125[5][2])
FACE = FR.WEB_R[1]
KEY = dict(w=17.0, tip=-3.0, foot=4.0, slope=7.9, top=38.0, play=0.6, scr=(19.0, 30.5), csk=11.8)
KEY['z'] = (FACE, FACE + KEY['w'])
LT = dict(t=3.0, slack=0.5, travel=11.5, stop=0.3, guide=(33.5, 27.0), sleeve=10.0, bore=5.3, slot=10.6, half_w=41.6, top=43.8, low=11.2, hook=(44.5, 38.8), ear=5.0, eye=1.8, post=(63.0, 18.0), lip=(177.5, 936.0), half=20.0, spring=dict(part='LE031C01', D=6.35, d=0.79, L0=25.4, k=1.21, F0=3.1, Lmax=41.9))
T = (T_BAR[1] + W5 + LT['slack'] / 2, T_BAR[1] + W5 + LT['slack'] / 2 + LT['t'])
T_KEY = (T[0] - W5S - 8.0, T[0] - W5S)
(BAR_TEE, BAR_TAB) = (20.5, 34.5)
HUMP = dict(z=(-24.0, 34.0), foot=8.0, top=KEY['top'] + LT['travel'] + LT['stop'] + 10.5)
FILL = dict(z=(-64.6, -14.2), top=FR.SHELF_N - 0.1, low=2.0, t=(280.4, 287.3), foot=((-51.0, -27.8), (-36.0, -9.0)), wall=4.0, screw=(-39.4, -16.2), arm=((880.0, 906.0), (131.3, 147.5), (-61.3, -45.3)))
PUSH = dict(part='LCF 040 10 063S', w=15.88, th=0.25, L=838.0, F=18.3, drum=25.15, full=37.9, c=(864.95, 70.8), y0=131.6, post=10.0, wall=1.8, floor=1.7, scr=((842.5, 140.0), (887.0, 140.0)))
PUSH['D'] = math.sqrt(PUSH['drum'] ** 2 + 4.0 * PUSH['L'] * PUSH['th'] / math.pi)
CUP = dict(t=2.0, hw=25.4, scr=(917.5, 34.5), Ls=16)

def P3(t, n, z):
    return tuple(map(float, FR.ptz(t, n, z)))

def XY(t, n):
    q = GV + UV * t + NV * n
    return (float(q[0]), float(q[1]))

def hook_vec(up=0.0):
    """"""
    ((hz, hn), (pz, pn)) = (LT['hook'], LT['post'])
    d = math.hypot(hz - pz, hn + up - pn)
    return (d + 2.0 - LT['eye'], (hn + up - pn) / d)

def spring_numbers():
    """"""
    s = LT['spring']
    ((L1, c1), (L2, c2)) = (hook_vec(), hook_vec(LT['travel'] + LT['stop']))
    (F1, F2) = (s['F0'] + s['k'] * (q - s['L0']) for q in (L1, L2))
    Dm = s['D'] - s['d']
    c = Dm / s['d']
    return dict(L1=L1, L2=L2, F1=F1, F2=F2, down1=2 * F1 * c1, down2=2 * F2 * c2, one=F1 * c1, use=(L2 - s['L0']) / (s['Lmax'] - s['L0']), tau=8 * F2 * Dm / (math.pi * s['d'] ** 3) * ((4 * c - 1) / (4 * c - 4) + 0.615 / c))

def contact():
    """"""
    (n0, n1) = (KEY['tip'] + 1.0, FR.SHELF_N - 1.0)
    nt = 0.5 * (n0 + n1)
    (lo, up) = (FR.LOCK_N[0] + 2.0, KEY['top'] - 4.0)
    return dict(n0=n0, n1=n1, nt=nt, lo=lo, up=up, f_lo=(up - nt) / (up - lo), f_up=(lo - nt) / (up - lo), half=2.0)

def key_geom():
    """"""
    k = KEY
    (z0, z1) = k['z']
    return Polygon([(z0 + 1.0, k['tip']), (z0 + k['foot'], k['tip']), (z1, k['slope']), (z1, k['top'] - 2.0), (z1 - 2.0, k['top']), (z0 + 2.0, k['top']), (z0, k['top'] - 2.0), (z0, k['tip'] + 1.0)])

def slot_geom():
    """"""
    (k, p) = (KEY, KEY['play'] / 2)
    (z0, z1) = k['z']
    top = k['top'] + LT['travel'] + LT['stop']
    return sbox(z0 - p, FR.LOCK_N[0] - 5.0, z1 + p, top).buffer(-2.0).buffer(2.0, 16).union(sbox(z0 - p, FR.LOCK_N[0] - 5.0, z1 + p, top - 10.0))

def latch_geom():
    """"""
    k = LT
    (w, (gz, gn), (hz, hn), r) = (k['half_w'], k['guide'], k['hook'], k['slot'] / 2)
    g = unary_union([sbox(-w, k['low'], w, k['top'])] + [Point(s * hz, hn).buffer(k['ear'], 32) for s in (-1, 1)] + [sbox(min(s * 36.0, s * hz), hn - k['ear'], max(s * 36.0, s * hz), hn + k['ear']) for s in (-1, 1)])
    g = ease_inside(g, 2.0)
    for s in (-1, 1):
        g = g.difference(unary_union([LineString([(s * gz, gn), (s * gz, gn - 60.0)]).buffer(r, 32), Point(s * hz, hn).buffer(k['eye'], 24)]))
    assert g.geom_type == 'Polygon', 'the lip plate falls apart'
    return g

def carriage_line():
    """"""
    return [(*FR.WEB_L, FR.SHELF_N), (*FR.WEB_R, FR.SHELF_N), (*FILL['z'], FILL['top'])]

def lift_table(step=0.5, gap=0.15):
    """"""
    g = key_geom()
    zs = np.arange(KEY['z'][0] + 0.02, KEY['z'][1], 0.1)
    low = []
    for z in zs:
        c = g.intersection(LineString([(z, -20.0), (z, 60.0)]))
        low.append(c.bounds[1])
    out = [(0.0, 0.0)]
    S = FR.S_FOLD
    for sh in [0.05] + list(np.arange(step, S, step)) + [S]:
        h = 0.0
        for (a, b, top) in carriage_line():
            on = (zs > a + sh) & (zs < b + sh)
            if on.any():
                h = max(h, float((top + gap - np.array(low)[on]).max()))
        out.append((sh / S, min(h, LT['travel'])))
    return out

def solid(poly, t0, t1):
    """"""
    b = L._extrude_prof(cq.Workplane('XY'), [tuple(map(float, q)) for q in list(poly.exterior.coords)[:-1]], t1 - t0)
    for r in poly.interiors:
        b = b.cut(L._extrude_prof(cq.Workplane('XY'), [tuple(map(float, q)) for q in list(r.coords)[:-1]], t1 - t0 + 20.0).translate(V(0, 0, -10.0)))
    return b.moved(mloc([[EZ_[c], NV[c], UV[c], (GV + UV * t0)[c]] for c in range(3)]))

def latch_sheet():
    """"""
    import sheet8 as SM
    k = LT
    ((yb, xe), hw) = (k['lip'], k['half'])
    yt = yb + k['t']
    f = lambda t, y: (y - XY(t, 0.0)[1]) / float(NV[1])
    sh = SM.Sheet(k['t'], 'st235', name='latch_lip_plate')
    deg = 118.0
    pl = sh.base(GV + UV * T[0], EZ_, NV, 'plate')
    lip = pl.bend_at((0.0, f(T[0], yt)), (0, 1), deg, True, name='lip')
    nt = lip.via.q[1]
    rw = 3.0
    nb = nt + 0.5 * lip.via.ba - (sh.t + sh.r + 0.5) - rw / 2 - 0.3
    g = latch_geom().difference(sbox(-hw, nt, hw, 200.0))
    for s_ in (-1, 1):
        g = g.difference(sbox(min(s_ * hw, s_ * (hw + rw)), nb + rw / 2, max(s_ * hw, s_ * (hw + rw)), 200.0)).difference(Point(s_ * (hw + rw / 2), nb + rw / 2).buffer(rw / 2, 16))
    pl.outline(g)
    x0 = XY(T[0], f(T[0], yt))[0] - lip.vs_offset(0)
    rr = sbox(xe, -hw, x0, hw).buffer(-5.0).buffer(5.0, 16).union(sbox(x0 - 6.0, -hw, x0, hw))
    lip.outline(Polygon([lip.local((x, yt, z)) for (x, z) in rr.exterior.coords]).buffer(0))
    return sh

def latch_solid():
    sh = latch_sheet()
    return (sh.solid(), sh)

def make_latch():
    k = LT
    (n0, n1) = FR.LOCK_N
    h = HUMP
    (ha, hb) = h['z']
    bar = unary_union([sbox(-88.0, n0, 88.0, n1), Polygon([(ha - h['foot'], n1 - 1.0), (ha - h['foot'], n1), (ha, h['top']), (hb, h['top']), (hb + h['foot'], n1), (hb + h['foot'], n1 - 1.0)])])
    bar = FR.cross_plate('cbar', "Lock bar (8 mm 6061-T6, cut flat, 2 countersinks M5 and 2 M4 on its front): fixed between the front rails; the latch's key slides in its slot", ease_inside(bar, 3.0).difference(slot_geom()), T_BAR, body='front', color=COL['alu_dark'], file='lock_bar', allow=['latch_key'])
    tm = 0.5 * sum(T_BAR)
    for (side, sg, rl) in MID.both('front'):
        tee(rl, bar, FR.ptz(tm, BAR_TEE, sg * 88.0), EZ_ * sg, 6, 30, 'front')
        HOLES[-1]['sk'] = 'cbar'
        tab(rl, bar, FR.ptz(tm, BAR_TAB, sg * 88.0), EZ_ * sg, 8.0)
    key = FR.cross_plate('latch_key', "Latch key (8 mm 6061-T6, cut flat, 2 countersinks M5 on its front): slides in the lock bar's slot; its tooth locks the wheel against the right side plate", key_geom(), T_KEY, body='latch', color=COL['red'], file='latch_key', allow=['cbar', 'web_l', 'web_r', 'lt_fill'])
    (la, lsh) = latch_solid()
    zk = 0.5 * sum(KEY['z'])
    for n in KEY['scr']:
        la = la.cut(cyl(pem_hole_r('S-M5-2'), P3(T[0] - 1.0, n, zk), P3(T[1] + 1.0, n, zk)))
    (gz, gn) = k['guide']
    lat = add('latch', 'Lip plate (3 mm mild steel 1018, zinc plated, laser + 1 bend, inside R 3, 2 M5 nuts pressed in by the shop): pull its lip up through the deck with two fingers', 'latch', 'latch', la.clean(), mat='st235', color=COL['red'], file='latch_lip_plate', proc='LASER+BEND', bend=dict(kind='L', n=1), allow=['cbar'])
    lat.sheet = lsh
    for n in KEY['scr']:
        w_ = fastener('washer', 5, loc=at(*P3(T_KEY[1], n, zk), tuple(UV)), body='latch', bom='washerM5', into=['latch_key', 'latch'])
        q = np.array(P3(T_KEY[0], n, zk))
        key.csk3(q, 5)
        key.csks[-1] = key.csks[-1][:4] + (KEY['csk'],)
        pk = 'pemk_%d' % (KEY['scr'].index(n) + 1)
        add(pk, "Self-clinching nut PEM S-M5-2 (pressed in by the shop): the latch key's screw", 'latch', 'pem5s', pem_nut('S-M5-2', P3(T[1], n, zk), tuple(UV)), mat='steel', mass=0.002, color=COL['steel'], proc='BUY', allow=['latch'])
        fastener('fhcs', 5, 14, loc=at(*q, tuple(-UV)), body='latch', into=['latch', w_.id, 'latch_key', pk], holes={'latch_key': 'csk', 'latch': 'pem'})
        HOLES[-1].update(sk='key', nut=True)
    for (j, sg) in enumerate((-1.0, 1.0)):
        z = sg * gz
        x = T_BAR[1]
        q = np.array(P3(T_BAR[0], gn, z))
        bar.csk3(q, 5)
        w1 = fastener('washerL', 5, loc=at(*P3(x, gn, z), tuple(UV)), body='front', bom='washerL5', into=['cbar', 'latch'])
        sl = sleeve('lt_sl%d' % (j + 1), 'Spacer sleeve M5: Ø%.0f / Ø%.1f × %.1f: the lip plate slides on it' % (k['sleeve'], k['bore'], k['t'] + k['slack']), 'front', P3(x + W5, gn, z), UV, k['t'] + k['slack'], k['sleeve'], k['bore'], 'sleeve10x3.5', allow=['latch'])
        w2 = fastener('washerL', 5, loc=at(*P3(x + W5 + k['t'] + k['slack'], gn, z), tuple(UV)), body='front', bom='washerL5', into=[sl.id, 'latch'])
        sc = fastener('fhcs', 5, 20, loc=at(*q, tuple(-UV)), body='front', into=['cbar', w1.id, sl.id, w2.id], holes={'cbar': 'csk'})
        HOLES[-1].update(nut=True, sk='guide')
        fastener('nyloc', 5, loc=at(*P3(x + 2 * W5 + k['t'] + k['slack'], gn, z), tuple(UV)), body='front', bom='nylocM5', into=[sc.id, w2.id])
    s = k['spring']
    ts = spring_t()
    for (nm, sg) in (('l', -1.0), ('r', 1.0)):
        ((hz, hn), (pz, pn)) = (k['hook'], k['post'])
        q = np.array(P3(T_BAR[0], pn, sg * pz))
        bar.hole3(q, CLR[4])
        hn1 = fastener('hnut', 4, loc=at(*P3(T_BAR[1], pn, sg * pz), tuple(UV)), body='front', bom='hnutM4', into=['cbar'])
        sc = fastener('hbolt', 4, 20, loc=at(*q, tuple(-UV)), body='front', into=['cbar', hn1.id], holes={'cbar': 'clr'})
        HOLES[-1].update(nut=True, sk='lpost', k_e_of={'cbar': 1.3})
        ny = fastener('nyloc', 4, loc=at(*P3(T_BAR[1] + 3.2 + 1.2, pn, sg * pz), tuple(UV)), body='front', bom='nylocM4', into=[sc.id])
        (a_, b_) = (np.array(FR.ptz(ts, pn, sg * pz)), np.array(FR.ptz(ts, hn, sg * hz)))
        u = unit(b_ - a_)
        (a1, b1) = (a_ + u * 4.6, b_ - u * 5.8)
        add('lt_sp_' + nm, 'Extension spring %s (Lee Spring): Ø%.2f, wire %.2f, %.1f long inside its loops; pulls the latch down (drawn locked)' % (s['part'], s['D'], s['d'], s['L0']), 'lspr_' + nm, 'latchspring', cyl(s['D'] / 2, tuple(a1), tuple(b1)).cut(cyl(s['D'] / 2 - s['d'], tuple(a1 - u), tuple(b1 + u))), mat='steel', mass=0.002, color=COL['steel'], flex=True, proc='BUY', allow=['latch', sc.id, hn1.id, ny.id])
    make_filler()
    make_push()
    make_cup()
    return (bar, lat)

def spring_t():
    return max(0.5 * sum(T), T_BAR[1] + LT['spring']['D'] / 2 + 0.2)

def make_filler():
    """"""
    (f, B_) = (FILL, FR.BUSH)
    (zl, zr) = (FR.WEB_L, FR.WEB_R)
    (x2, y2) = FR.S2
    (D_, d_, pl) = (FR.TUBE['D'], FR.TUBE['d'], FR.TUBE['play'])
    (ga, gb) = (zl[1] + B_['f'] + pl / 2, zr[0] - B_['ring'] - B_['f'] - pl / 2)
    ((zf0, zf1), (nf0, nf1)) = f['foot']
    tr = FR.T_RIB[1] + 0.1
    w = f['wall']
    (t2, n2) = FR.xy2tn(x2, y2)
    pxy = lambda pts: [XY(*q) for q in pts]
    s = cyl(D_ / 2, (x2, y2, ga), (x2, y2, gb))
    s = s.fuse(L.extrude_xy(pxy([(f['t'][0], f['low']), (f['t'][1], f['low']), (f['t'][1], f['top']), (f['t'][0], f['top'])]), *f['z']))
    s = s.fuse(L.extrude_xy(pxy([(tr, nf0), (tr + 5.0, nf0), (tr + 5.0, nf1), (tr, nf1)]), zf0, zf1))
    for z0 in (zf0, zf1 - w):
        s = s.fuse(L.extrude_xy(pxy([(tr, nf0 + 4.0), (tr, nf1), (f['t'][0], f['low'] + 1.0), (f['t'][1], f['low'] + 1.0), (t2 - 8.0, n2 + 8.6), (t2, n2), (t2 - 6.0, n2 - 10.5)]), z0, z0 + w))
    ((xa, xb), (ya, yb), (za, zb)) = f['arm']
    s = s.fuse(box(xa, xb, ya, yb, za, zb))
    s = s.cut(cyl(d_ / 2, (x2, y2, ga - 5.0), (x2, y2, gb + 5.0)))
    for (z0, z1) in ((f['z'][0] - 1.0, f['z'][0] + 1.5), (f['z'][1] - 1.5, f['z'][1] + 1.0)):
        zi = z1 if z0 < f['z'][0] else z0
        zo = z0 if z0 < f['z'][0] else z1
        q = [(zi, f['top'] + 0.01), (zo, f['top'] + 0.01), (zo, f['top'] - 1.6)]
        s = s.cut(solid(Polygon(q), f['t'][0] - 0.5, f['t'][1] + 0.5))
    (sz, sn) = f['screw']
    s = s.fuse(solid(sbox(sz - 2.9, sn - 4.9, sz + 2.9, sn + 4.9).buffer(-0.8).buffer(0.8, 16), FR.T_RIB[0] + 1.0, tr + 0.5))
    (ym, zm) = (0.5 * (ya + yb), 0.5 * (za + zb))
    s = s.cut(cyl(2.2, (xa - 1.0, ym, zm), (xa + 13.5, ym, zm))).cut(box(xa + 5.0, xa + 8.6, ym - 3.65, yb + 1.0, zm - 3.65, zm + 3.65))
    add('lt_fill', "Filler (3D-printed PA12): on bar 2 between the side plates; keeps the bushes in their plates, carries the latch's tooth across the gap and holds the push-out spring's end; a tab in the rib keeps it from turning. Carries no riding load", 'car', 'ltfill', s.clean(), mat='pa12', mass=round(s.Volume() * 1.01e-06, 3), color=COL['print'], file='latch_filler', proc='PRINT', allow=['bar_2', 'cfs_band'])
    rib = plate_by('rib')
    rib.cut(sbox(sz - 3.2, sn - 5.2, sz + 3.2, sn + 5.2).buffer(-1.0).buffer(1.0, 16))
    wl = fastener('washerL', 4, loc=at(xa - PUSH['th'], ym, zm, (-1, 0, 0)), body='car', bom='washerL4', into=['cfs_band'])
    hn = fastener('hnut', 4, loc=at(xa + 5.1, ym, zm, (1, 0, 0)), body='car', bom='hnutM4', into=['lt_fill'])
    fastener('shcs', 4, 12, loc=at(xa - PUSH['th'] - 1.0, ym, zm, (-1, 0, 0)), body='car', into=['lt_fill', 'cfs_band', wl.id, hn.id])

def make_push():
    """"""
    p = PUSH
    ((xc, zc), w, y0) = (p['c'], p['w'], p['y0'])
    R = p['D'] / 2
    y1 = y0 + w
    xa = FILL['arm'][0][0]
    R_in = R + 1.0
    yf = y0 - 0.3 - p['floor']
    rl = MID.rail('front', 'r')
    assert abs(xa - (xc + R)) < 0.2, 'the band leaves the coil at x %.1f, the arm is at %.1f' % (xc + R, xa)
    add('cfs_coil', 'Constant-force spring %s (Lee Spring): %.1f wide, %.0f N; pushes the wheel out (its coil)' % (p['part'], w, p['F']), 'front', 'cfs', cyl(R, (xc, y0, zc), (xc, y1, zc)).cut(cyl(p['drum'] / 2, (xc, y0 - 1, zc), (xc, y1 + 1, zc))), mat='steel', mass=0.026, color=COL['steel'], proc='BUY', allow=['cfs_drum', 'cfs_band'])
    za = FILL['arm'][2][0]
    band = box(xa - p['th'], xa, y0, y1, za, zc)
    add('cfs_band', 'Its band (drawn with the wheel in the middle)', 'ribbon', 'cfs', band, mat='steel', mass=0.0, color=COL['steel'], flex=True, proc='BUY', allow=['cfs_coil', 'cfs_hold', 'lt_fill'])
    add('cfs_drum', 'Drum for the constant-force spring (3D-printed PA12, Ø%.1f × %.1f). Carries no riding load' % (p['drum'], w), 'front', 'cfsdrum', cyl(p['drum'] / 2 - 0.02, (xc, y0, zc), (xc, y1, zc)).cut(cyl(p['post'] / 2 + 0.2, (xc, y0 - 1, zc), (xc, y1 + 1, zc))), mat='pa12', mass=0.007, color=COL['print'], file='spring_drum', proc='PRINT')
    (x0, x1, zw) = (xc - R_in - p['wall'], xc + R_in + p['wall'], ZR0 - 0.05)
    ears = [sbox(min(xs - 6.0, xc), zw - 7.0, max(xs + 6.0, xc), zw) for (xs, _) in p['scr']]
    g = unary_union([Point(xc, zc).buffer(R_in + p['wall'], 64), sbox(x0, zc, x1, zw)] + ears).intersection(sbox(-10000.0, -10000.0, 10000.0, zw)).buffer(-1.0).buffer(1.0, 16)
    pts = lambda q: [tuple(map(float, v)) for v in list(q.exterior.coords)[:-1]]
    h = L.extrude_xz(pts(g), yf, y1 + 0.3).cut(L.extrude_xz(pts(Point(xc, zc).buffer(R_in, 64)), yf + p['floor'], y1 + 5.0)).cut(box(xa - 2.2, x1 + 1.0, yf + p['floor'], y1 + 5.0, zc - R_in - 10.0, zc + 2.0))
    h = max(h.Solids(), key=lambda q: q.Volume()).fuse(cyl(p['post'] / 2, (xc, yf + 0.5, zc), (xc, y1, zc)))
    for (xs, ys) in p['scr']:
        h = h.cut(cyl(CLR[5] / 2, (xs, ys, zw - 30.0), (xs, ys, zw + 1.0)))
    assert 5000.0 < h.Volume() < 14000.0, 'the holder is %.0f mm3' % h.Volume()
    add('cfs_hold', 'Holder for the constant-force spring (3D-printed PA12): on the right rail behind bar 2. Carries no riding load', 'front', 'cfshold', h.clean(), mat='pa12', mass=round(h.Volume() * 1.01e-06, 3), color=COL['print'], file='spring_holder', proc='PRINT', allow=['cfs_drum', rl.id])
    rb = MID.rail('front', 'l')
    for (xs, ys) in p['scr']:
        rl.hole(xs, ys, CLR[5], 'clr5')
        w5 = fastener('washer', 5, loc=at(xs, ys, ZR1, (0, 0, 1)), body='front', bom='washerM5', into=[rl.id])
        sc = fastener('bhcs', 5, 25, loc=at(xs, ys, ZR1 + 1.0, (0, 0, 1)), body='front', into=[rl.id, 'cfs_hold', w5.id], holes={rl.id: 'clr'})
        HOLES[-1].update(nut=True)
        fastener('nyloc', 5, loc=at(xs, ys, zw - 7.0, (0, 0, -1)), body='front', bom='nylocM5', into=['cfs_hold', sc.id])

def make_cup():
    """"""
    c = CUP
    (t, hw) = (c['t'], c['hw'])
    (xs, zs) = c['scr']
    top = deck_top_line('front')
    und = deck_under_line('front')
    f = lambda line, x: next((ya + (yb - ya) * (x - xa) / (xb - xa) for ((xa, ya), (xb, yb)) in zip(line[:-1], line[1:]) if min(xa, xb) <= x <= max(xa, xb)))
    uy = lambda x: f(und, x) - 0.15
    floor = [(909.0, uy(909.0) - t), (914.5, 162.0), (919.0, 160.2), (930.0, 157.6), (940.0, 157.4)]
    low = [(x, y - t) for (x, y) in floor[:-1]] + [(938.8, 157.4 - t)]
    s = L.extrude_xy(floor + low[::-1], -(hw + t), hw + t)
    side = [(909.0, uy(909.0) - 0.01), (919.0, uy(919.0) - 0.01), (930.0, uy(930.0) - 0.01), (938.5, uy(938.5) - 0.01), (940.5, 168.0)] + [(x, y - t) for (x, y) in floor[::-1]]
    for sg in (-1.0, 1.0):
        s = s.fuse(L.extrude_xy(side, *sorted((sg * hw, sg * (hw + t)))))
        s = s.fuse(L.extrude_xy([(xs - 7.0, uy(xs - 7.0)), (xs + 7.0, uy(xs + 7.0)), (xs + 7.0, uy(xs + 7.0) - 3.0), (xs - 7.0, uy(xs - 7.0) - 3.0)], *sorted((sg * hw, sg * (zs + 6.5)))))
    s = s.fuse(L.extrude_xy([(905.5, uy(905.5)), (919.0, uy(919.0)), (919.0, uy(919.0) - 2.4), (905.5, uy(905.5) - 2.4)], -(hw + t), hw + t).cut(MID.finger_hole()))
    (a, b) = (np.array([919.0, f(top, 919.0)]), np.array([961.9, f(top, 961.9)]))
    u = (b - a) / np.linalg.norm(b - a)
    nn = np.array([-u[1], u[0]])
    ids = []
    for sg in (-1.0, 1.0):
        q = np.array([xs, f(top, xs)]) + nn * 0.0
        p = (float(q[0]), float(q[1]), sg * zs)
        MID.DECK_HOLES.append(('front', p, (float(nn[0]), float(nn[1])), 5))
        e = (float(q[0] - nn[0] * 30.0), float(q[1] - nn[1] * 30.0), sg * zs)
        s = s.cut(cyl(2.8, (p[0] + nn[0], p[1] + nn[1], p[2]), e))
        ids.append((p, sg))
    zk = 0.5 * sum(KEY['z'])
    nk = KEY['scr'][0]
    rp = PEM['S-M5-2']['E'] / 2 + 1.0
    s = s.cut(solid(sbox(zk - rp, nk - rp, zk + rp, nk + rp + LT['travel'] + LT['stop'] + 0.5).buffer(0), T[1] - 0.5, T[1] + PEM['S-M5-2']['T'] + 1.0))
    add('cup', 'Finger cup (3D-printed PA12): under the finger hole; keeps fingers away from the parts that slide. Carries no riding load', 'front', 'fingercup', s.clean(), mat='pa12', mass=round(s.Volume() * 1.01e-06, 3), color=COL['print'], file='finger_cup', proc='PRINT', allow=['deck_f'])
    for (p, sg) in ids:
        sc = fastener('fhcs', 5, CUP['Ls'], loc=at(*p, (float(nn[0]), float(nn[1]), 0.0)), body='front', into=['deck_f', 'cup'], holes={'deck_f': 'csk'})
        HOLES[-1]['nut'] = True
        d = TD + 0.15 + 3.0
        fastener('nyloc', 5, loc=at(float(p[0] - nn[0] * d), float(p[1] - nn[1] * d), p[2], (-float(nn[0]), -float(nn[1]), 0.0)), body='front', bom='nylocM5', into=[sc.id, 'cup'])
LT['moves'] = None

def moves():
    ((hz, hn), (pz, pn)) = (LT['hook'], LT['post'])
    ts = spring_t()
    return dict(table=[(round(float(a), 5), round(float(b), 3)) for (a, b) in lift_table()], band=(PUSH['c'][1], FILL['arm'][2][0]), springs={nm: (list(P3(ts, pn, sg * pz)), list(P3(ts, hn, sg * hz))) for (nm, sg) in (('l', -1.0), ('r', 1.0))})
LT['moves'] = moves()
