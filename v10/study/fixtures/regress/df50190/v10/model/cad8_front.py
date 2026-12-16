""""""
from cad8_base import *
import cad8_mid as MID
from shapely.geometry import Point, Polygon, LineString, box as sbox
from shapely.ops import unary_union
H = DES['HEAD']
S_FOLD = H['S']
(T_CR, T_S1, T_B, T_S2, T_P0) = (H['crown'], H['sp1'], H['brg'], H['sp2'], H['P0'])
ZG = 32.0
TL = 10.0
(WEB_R, WEB_L) = ((-13.9, -3.9), (-74.9, -64.9))
BUSH = dict(d=20.0, D=26.0, F=32.0, f=3.0, L=16.0, hole=26.3, ring=2.0, ring_D=37.0)
(S1, S2) = ((1006.2, 179.0), (915.8, 138.7))
BAR = dict(d=20.0, L=168.0, m=10, tap=25.0, sh=4.0, sh_D=28.0, w_t=4.0, w_D=28.0, w_r=11.6)
(R_RING1, R_RING2) = (18.0, 17.6)
LOCK_N = (10.6, 46.4)
SHELF_N = 7.5
STOP = dict(t=269.0, n=63.2, d=6, m=6.0, home=2, out=1)
TUBE = dict(D=24.0, d=20.7, play=0.4)
T_RIB = (264.0, 272.0)
SPR = DES['SPR']
YK = dict(t=(248.0, 256.0), n=-(SPR['r_p'] + 0.8), r=SPR['r_p'], pin=20.0, slot=20.4, pin_t=(221.0, 255.0), e_t=4.0, e_w=20.0, e_h=32.0, gap=0.1, wall_l=9.0, wall_r=12.0, arm=5.0)
BRG = dict(d=55.0, D=120.0, Di=77.0, Do=93.0, pi=65.0, po=105.0, ni=8, no=8)

def xy2tn(x, y):
    v = np.array([x, y, 0.0]) - GV
    return (float(v @ UV), float(v @ NV))

def tn2xy(t, n):
    q = GV + UV * t + NV * n
    return (float(q[0]), float(q[1]))

def ptz(t, n, z):
    return GV + UV * t + NV * n + EZ_ * z

def side_plate(pid, name, geom_tn, z, **kw):
    """"""
    body = kw.pop('body')
    return Plate(pid, name, body, geom_tn, GV + EZ_ * z[1], UV, NV, z[1] - z[0], **kw)

def cross_plate(pid, name, geom_zn, t, **kw):
    """"""
    body = kw.pop('body')
    return Plate(pid, name, body, geom_zn, GV + UV * t[0], EZ_, NV, t[1] - t[0], **kw)

def ring(ro, ri):
    return Point(0, 0).buffer(ro, 96).difference(Point(0, 0).buffer(ri, 96))
TYRE = [(0.0, 100.3), (14.2, 100.3), (16.5, 100.1), (22.8, 93.6), (24.6, 87.2), (25.1, 83.0), (25.1, 60.0)]
NOTCH_GAP = 5.2
NOTCH = (25.0, 14.0, 12.0)

def tyre_notch(t_):
    """"""
    tyre = Polygon(TYRE + [(-z, r) for (z, r) in TYRE[::-1] if z > 0]).buffer(0)
    out = []
    for z in np.arange(0.0, 31.01, 0.25):
        (lo, hi) = (-10.0, xy2tn(W, Y0)[1])
        gap = lambda n: tyre.distance(Point(z, math.hypot(*np.array(tn2xy(t_, n)) - [W, Y0])))
        if gap(hi) >= NOTCH_GAP:
            break
        for _ in range(30):
            m = 0.5 * (lo + hi)
            if gap(m) < NOTCH_GAP:
                hi = m
            else:
                lo = m
        out.append((z, hi))
    return Polygon([(-z, n) for (z, n) in out[::-1]] + [(z, n) for (z, n) in out[1:]] + [(out[-1][0], 90.0), (-out[-1][0], 90.0)]).buffer(0)
A_TN = xy2tn(W, Y0)
LEG_N = (-46.0, 44.0)
LEG_SLOT_R = 3.2
LEG_SCR = (-28.0, 29.0)
LEG_TAB = 0.0
ST_SCR = (16.6, 2.8)
ST_CSK = 17.3

def leg_boss(r=18.0):
    """"""
    R = r / math.cos(math.radians(22.5))
    return Polygon([(A_TN[0] + R * math.cos(math.radians(22.5 + 45.0 * k)), A_TN[1] + R * math.sin(math.radians(22.5 + 45.0 * k))) for k in range(8)])

def leg_geom():
    t0 = T_CR[0]
    g = unary_union([leg_boss(), Polygon([(t0, LEG_N[0]), (t0, LEG_N[1]), (t0 - 22, LEG_N[1] + 1), (t0 - 22, LEG_N[0] + 2)])]).convex_hull
    g = g.intersection(sbox(0, -90, t0, 90))
    win = Polygon([(A_TN[0] + 30, A_TN[1] + 12), (t0 - 33, 22), (t0 - 33, -24), (A_TN[0] + 30, A_TN[1] - 12)]).buffer(-5).buffer(5, 16)
    return ease_inside(g, 3.0).difference(win)

def make_fork():
    import cad8_rear as REAR
    hf = PT['hubF_W'] / 2
    w = REAR.wheel8(hf, hf - 4.5)
    for (k, nm, col, m) in (('tyre', 'Front tyre 200 × 50', COL['tyre'], 0.45), ('rim', 'Front rim (bearings flush, 48 across)', COL['rim'], 0.3), ('bearings', 'Front bearings 6200-2RS × 2', COL['steel'], 0.04)):
        add('f' + k, nm, 'fwheel', 'wheel', w[k].translate(V(W, Y0, 0)), mass=m, color=col, proc='REUSE', allow={'tyre': ['frim'], 'rim': ['ftyre', 'fbearings'], 'bearings': ['frim', 'axf', 'axf_s_l', 'axf_s_r', 'axf_spacer']}[k])
    sleeve('axf_spacer', 'Hub spacer tube Ø14 × 30 (between the bearings)', 'fwheel', (W, Y0, -hf + 9.0), EZ_, 2 * hf - 18.0, 14.0, 10.1, 'hubspacer', allow=['axf', 'fbearings', 'frim'])
    g = leg_geom()
    legs = {}
    for (side, sg) in (('l', -1.0), ('r', 1.0)):
        z = (-ZG - TL, -ZG) if sg < 0 else (ZG, ZG + TL)
        legs[side] = side_plate('leg_' + side, 'Fork leg, %s (10 mm 6061-T6, cut flat%s)' % (('left', '; countersunk for the axle bolt') if sg < 0 else ('right', '; Ø10.3 axle hole')), g, z, body='steer', color=COL['blue'], file='fork_leg_' + ('left' if sg < 0 else 'right'), allow=['axf'])
    (zl, zr) = (-ZG - TL, ZG + TL)
    (u_, v_) = legs['l'].uv((W, Y0, zl))
    legs['l'].csks.append((u_, v_, 10, legs['l'].w((W, Y0, zl)) > TL / 2, REAR.AX_CSK))
    legs['l'].hole(u_, v_, 10.3, 'csk10')
    legs['r'].hole3((W, Y0, 0), 10.3, 'pin')
    for (side, sg) in (('l', -1.0), ('r', 1.0)):
        sleeve('axf_s_' + side, 'Spacer sleeve M10: Ø16 / Ø10.2 × 8', 'steer', (W, Y0, sg * hf), EZ_ * sg, ZG - hf, 16.0, 10.2, 'sleeve16x8', allow=['axf', 'fbearings', 'leg_' + side])
    FASTENERS.setdefault('fhcs_M10x100', L.fhcs(10, 100.0))
    lx_ = at(W, Y0, zl, (0, 0, -1))
    add('axf', 'Front axle: countersunk bolt DIN 7991 M10 × 100, 10.9, partly threaded (head Ø20: PCBWay countersinks at most 20 across; its smooth shank carries the bearings); washer and lock nut outside the right leg', 'steer', 'axbolt100', place(FASTENERS['fhcs_M10x100'], lx_), mat='steel', mass=0.075, color=COL['steel'], proc='BUY', proto='fhcs_M10x100', loc=lx_, allow=['leg_l', 'leg_r', 'fbearings', 'axf_spacer', 'frim', 'axf_s_l', 'axf_s_r'])
    w_ = fastener('washer', 10, loc=at(W, Y0, zr, (0, 0, 1)), body='steer', bom='washerM10', into=['leg_r', 'axf'])
    fastener('nyloc', 10, loc=at(W, Y0, zr + L.DIN125[10][2], (0, 0, 1)), body='steer', bom='nylocM10', into=['leg_r', 'axf', w_.id])
    assert 100.0 - (zr + L.DIN125[10][2] + L.DIN985[10][1] - zl) >= 1.5, 'front axle: too short past its nut'
    pin_hole('axf', 10.0, (W, Y0, zl), (0, 0, 1), zr - zl, {'leg_l': 'csk', 'leg_r': 'pin'})
    HOLES[-1]['sk'] = 'axle_f'
    cg = Point(0, 0).buffer(60.0, 128).intersection(sbox(-70, -56.0, 70, 46.0))
    wide = sbox(-NOTCH[0], NOTCH[1], NOTCH[0], 90.0).buffer(-NOTCH[2], quad_segs=32).buffer(NOTCH[2], quad_segs=32)
    cg = cg.difference(unary_union([tyre_notch(t_) for t_ in (T_CR[0], T_CR[0] + 4.0, T_CR[1]) if math.hypot(*np.array(tn2xy(t_, xy2tn(W, Y0)[1])) - [W, Y0]) < 100.3 + NOTCH_GAP] + [wide]).buffer(0.01)).buffer(-3).buffer(3, 16)
    cg = cg.buffer(6.0, quad_segs=32).buffer(-6.0, quad_segs=32).intersection(cg.buffer(0.35))
    if cg.geom_type != 'Polygon':
        cg = max(cg.geoms, key=lambda q: q.area)
    cr = cross_plate('crown', "Fork crown (8 mm 6061-T6, cut flat, 4 countersinks M8 on its back): carries both legs, bolts to the bearing's outer ring; notched for the tyre", cg, T_CR, body='steer', color=COL['blue'], file='fork_crown')
    for (side, sg) in (('l', -1.0), ('r', 1.0)):
        zc = sg * (ZG + TL / 2)
        for n in LEG_SCR:
            tee(cr, legs[side], ptz(T_CR[0], n, zc), UV, 8, 30, 'steer', csk_=True, end_r=LEG_SLOT_R)
            HOLES[-1]['sk'] = 'leg'
        tab(cr, legs[side], ptz(T_CR[0], LEG_TAB, zc), UV, 16.0)
    sg_ = ring(59.0, 47.0).intersection(cg.buffer(0.5)).buffer(-1.0).buffer(1.0, 16)
    assert sg_.geom_type == 'Polygon'
    s1 = cross_plate('sp_out', "Spacer, outer (1.5 mm mild steel, open ring Ø118 / Ø94, 6 holes): between the crown and the bearing's outer ring", sg_, T_S1, body='steer', mat='st235', file='spacer_ring_outer', color=COL['steel'])
    s2 = cross_plate('sp_in', "Spacer ring, inner (1.5 mm mild steel, Ø76 / Ø56, 8 holes): between the bearing's inner ring and the carriage's front plate", ring(38.0, 28.0), T_S2, body='car', mat='st235', file='spacer_ring_inner', color=COL['steel'])
    bi = acyl(*T_B, BRG['Di'] / 2 + 7.0, BRG['d'] / 2)
    bo = acyl(*T_B, BRG['D'] / 2, BRG['Di'] / 2 + 7.5)
    (inner, outer) = ([], [])
    for k in range(8):
        a = math.radians(45.0 * k + 22.5)
        inner.append((BRG['pi'] / 2 * math.sin(a), BRG['pi'] / 2 * math.cos(a)))
        outer.append((BRG['po'] / 2 * math.sin(a), BRG['po'] / 2 * math.cos(a)))
    for (z, n) in inner:
        bi = bi.cut(cyl(TAP[5] / 2, tuple(ptz(T_B[0] - 1, n, z)), tuple(ptz(T_B[1] + 1, n, z))))
        s2.hole(z, n, 5.5)
    for (z, n) in outer:
        bo = bo.cut(cyl(2.75, tuple(ptz(T_B[0] - 1, n, z)), tuple(ptz(T_B[1] + 1, n, z)))).cut(cyl(4.75, tuple(ptz(T_B[1] - 5.4, n, z)), tuple(ptz(T_B[1] + 1, n, z))))
    add('brg_o', 'Crossed-roller ring RU85 UU CC0 (55 × 120 × 15): outer ring', 'steer', 'RU85', bo, mat='steel', mass=0.57, color=COL['stl'], proc='BUY', allow=['brg_i'])
    add('brg_i', 'Crossed-roller ring RU85 UU CC0 (55 × 120 × 15): inner ring', 'car', 'RU85', bi, mat='steel', mass=0.45, color=COL['steel'], proc='BUY', allow=['brg_o'])
    crp = cr.flat()
    n_o = 0
    for (z, n) in outer:
        if crp.contains(Point(z, n).buffer(2.75 + 4.2)) and min(abs(abs(z) - (ZG + TL)), abs(abs(z) - ZG)) > 5.9 + 0.3:
            n_o += 1
            cr.hole(z, n, TAP[5], 'tap5')
            s1.hole(z, n, 5.5)
            fastener('shcs', 5, 20, loc=at(*ptz(T_B[1] - 5.4, n, z), tuple(UV)), body='steer', into=['crown', 'sp_out', 'brg_o'], holes={'crown': 'tap'})
            HOLES[-1].update(sk='brg_o', fea={'plug:brg': 'clr'})
    assert n_o == 6, "only %d of the bearing's outer screws fit the crown" % n_o
    (pz, pn) = (0.0, -YK['r'])
    tb = YK['pin_t'][0]
    base = cross_plate('st_base', 'Steering pin base (10 mm 6061-T6, cut flat): behind the crown, inside the bearing', Point(0, 0).buffer(26.5, 96), (T_CR[1], tb), body='steer', color=COL['blue'], file='steering_pin_base')
    cr.hole(pz, pn, 22.0, 'head')
    base.hole(pz, pn, 10.5)
    for sz in (-1.0, 1.0):
        q = ptz(T_CR[0], ST_SCR[1], sz * ST_SCR[0])
        qb = np.asarray(ptz(tb, ST_SCR[1], sz * ST_SCR[0]))
        cr.csk3(q, 8)
        cr.csks[-1] = cr.csks[-1][:4] + (ST_CSK,)
        base.hole3(q, CLR[8])
        sb_ = fastener('fhcs', 8, 25, loc=at(*q, tuple(-UV)), body='steer', into=['crown', 'st_base'], holes={'crown': 'csk', 'st_base': 'clr'})
        HOLES[-1].update(sk='st_base', k_e=1.18, nut=True, lig_min=3.0)
        wb_ = fastener('washer', 8, loc=at(*qb, tuple(UV)), body='steer', bom='washerM8', into=['st_base', sb_.id])
        q2 = qb + UV * L.DIN125[8][2]
        fastener('hnut', 8, loc=at(*q2, tuple(UV)), body='steer', bom='hnutM8', into=['st_base', sb_.id, wb_.id])
    cr.holes = [h for h in cr.holes if h[3] != 'head']
    cr.hole(pz, pn, 25.0, 'head')
    base.holes = [h for h in base.holes if abs(h[2] - 10.5) > 1e-06]
    base.hole(pz, pn, 13.0)
    ws = sleeve('st_pw', 'Hardened washer M12 (ISO 7089, 13 × 24 × 2.5, 300 HV)', 'steer', ptz(T_CR[1], pn, pz), -UV, 2.5, 24.0, 13.0, 'washerM12h')
    ps_ = fastener('hbolt', 12, 30, loc=at(*ptz(T_CR[1] - 2.5, pn, pz), tuple(-UV)), body='steer', into=['st_base', 'st_pin', ws.id], holes={'st_base': 'clr'})
    HOLES[-1].update(nut=True, sk='st_pin', k_e=1.3)
    sleeve('st_pin', 'Steering pin: Ø20 h6 × %.0f, hardened and ground, M12 × 25 thread in one end (cut to length like the bars)' % (YK['pin_t'][1] - tb), 'steer', ptz(tb, pn, pz), UV, YK['pin_t'][1] - tb, YK['pin'], 0.0, 'pin20', allow=[ps_.id], tap=(12, 25.0, 1))
    return dict(inner=inner, outer=outer)

def web_geom():
    """"""
    (t0, (a1, b1), (a2, b2)) = (T_P0[1], xy2tn(*S1), xy2tn(*S2))
    body = Polygon([(t0, -55.0), (t0 + 10.0, -59.5), (T_RIB[1], -59.5), (T_RIB[1], 56.0), (t0, 56.0)])
    top = Polygon([(t0, 30.0), (t0, 53.5), (a1 - 12.0, b1 - 13.0), (a1 + 17.0, b1 - 1.0), (STOP['t'] + 4.0, b1 + 1.0), (BACK_T, 67.5), (BACK_T, 42.0), (275.4, 28.0), (275.4, SHELF_N), (T_RIB[1] - 5.0, SHELF_N)])
    arm = unary_union([Point(a2, b2).buffer(R_RING2, 64), Polygon([(t0 + 14, -60.0), (t0 + 14, 3.0), (t0 + 32, 3.5), (t0 + 36, -56.0)])]).convex_hull
    shelf = unary_union([unary_union([Point(a2, b2).buffer(R_RING2, 64), Point(290.0, SHELF_N).buffer(0.01), Point(290.0, -10.0).buffer(0.01)]).convex_hull, Polygon([(T_RIB[1] - 10.0, -40.0), (T_RIB[1] - 10.0, SHELF_N), (290.2, SHELF_N), (300.0, -10.0)])])
    g = unary_union([body, top, Point(a1, b1).buffer(R_RING1, 64), arm, shelf]).difference(sbox(0, -200, t0, 53.8)).difference(Polygon([(275.4, SHELF_N), (289.0, SHELF_N), (289.0, 47.5), (BACK_T, 47.5), (BACK_T, 42.0), (275.4, 28.0)]))
    assert g.intersection(unary_union([sbox(275.7, SHELF_N + 0.1, 288.0, 28.0), sbox(BACK_T + 0.1, 28.0, 288.0, LOCK_N[1] + 1.0)])).area < 1e-06, "the side plate reaches into the lock bar's way"
    g = g.buffer(-2.0).buffer(2.0, 16)
    if g.geom_type != 'Polygon':
        g = max(g.geoms, key=lambda q: q.area)
    g = unary_union([g, sbox(t0 - FOOT['l'], FOOT['n'], t0 + 2.0, b1 - 10.0)])
    g = ease_inside(g, 3.0)
    g = g.difference(sbox(t0 - 30.0, 20.0, t0, FOOT['n'])).difference(Point(t0, FOOT['n']).buffer(FOOT['r'], 32))
    yh = YK['e_h'] / 2 + YK['arm'] + 0.4
    (tn0, tn1) = (YK['t'][0] - 0.4, YK['t'][1] + 0.4)
    cut = unary_union([sbox(tn0, YK['n'] - yh, tn1, YK['n'] + yh), sbox(t0 - 5.0, -YK['r'] - YK['pin'] / 2 - 0.7, tn0 + 1.0, -YK['r'] * math.cos(math.radians(DES['DELTA_MAX'] + 1.0)) + YK['pin'] / 2 + 0.7)])
    cut = cut.buffer(-0.8).buffer(0.8, 16)
    (r_, rb, nb) = (YOKE_RELIEF, YOKE_RELIEF_B, YK['n'] - yh)
    cut = unary_union([cut, Point(tn1 - r_ / math.sqrt(2.0), YK['n'] + yh - r_ / math.sqrt(2.0)).buffer(r_, 32)])
    cut = unary_union([cut, Point(tn1, nb + rb).buffer(rb, 64), sbox(tn1 - 1.5, nb, tn1, nb + 1.5)])
    return g.difference(unary_union([cut, Point(a1, b1).buffer(BUSH['hole'] / 2, 64), Point(a2, b2).buffer(BUSH['hole'] / 2, 64)]))
WEB_SLOT_R = 2.4
BACK_T = 278.2
YOKE_RELIEF_B = 2.0
YOKE_RELIEF = 2.6
FOOT = dict(n=53.4, l=9.5, r=1.6)
P0_TEE = (-44.9, 37.5)
P0_TAB = (21.0,)
P0_R = 42.0
P0_L = 7.3
RIB_N = (-58.2, 57.0)
RIB_TEE = (-48.2, 47.0)
RIB_TAB = (-27.0,)

def make_carriage(J):
    (zl, zr) = (WEB_L, WEB_R)
    g = web_geom()
    webs = {}
    for (side, z) in (('l', zl), ('r', zr)):
        webs[side] = side_plate('web_' + side, "Carriage side plate (10 mm 6061-T6, cut flat; left and right the same): 2 bronze bushes, the yoke's slot", g, z, body='car', color=COL['arm'], file='carriage_web', bom='web')
    top_w = FOOT['n']
    n_b = -55.0
    zp = zl[0] - P0_L
    ch = 8.0
    p0 = unary_union([Point(0, 0).buffer(P0_R, 96), Polygon([(zp, n_b + ch), (zp + ch, n_b), (2.0, n_b), (2.0, top_w), (zp, top_w)])])
    p0 = unary_union([p0, Polygon([(0.0, n_b), (6.0, n_b), (34.0, -27.0), (34.0, 24.0), (6.0, top_w), (0.0, top_w)])])
    th = np.radians(np.linspace(-DES['DELTA_MAX'], DES['DELTA_MAX'], 40))
    arc = LineString([(YK['r'] * math.sin(a), -YK['r'] * math.cos(a)) for a in th]).buffer(YK['pin'] / 2 + 0.25, 32)
    pl = cross_plate('P0', "Carriage front plate (10 mm 6061-T6, cut flat, 4 countersinks M8 on its front): the bearing's inner ring bolts to it; the ends of its curved slot stop the steering at ±45°", ease_inside(p0.buffer(-4).buffer(4, 16), 3.0).difference(arc), T_P0, body='car', color=COL['anod'], file='carriage_front_plate', allow=['st_pin'])
    for side in 'lr':
        zc = 0.5 * sum(WEB_L if side == 'l' else WEB_R)
        for n in P0_TEE:
            tee(pl, webs[side], ptz(T_P0[1], n, zc), -UV, 8, 30, 'car', csk_=True, end_r=WEB_SLOT_R if n > 0 else None)
            HOLES[-1]['sk'] = 'web'
            if n < 0:
                HOLES[-1]['k_e'] = 1.25
        for n in P0_TAB:
            tab(pl, webs[side], ptz(T_P0[1], n, zc), -UV, 12.0, along=0.45)
    k_ = 0
    for (z, n) in J['inner']:
        if WEB_R[0] - 4.8 < z < WEB_R[1] + 4.8:
            continue
        k_ += 1
        by_spring = z < 0 and n < 0
        if by_spring:
            pl.csk3(ptz(T_P0[1], n, z), 5)
        else:
            pl.hole(z, n, 5.5)
        if by_spring:
            fastener('fhcs', 5, 20, loc=at(*ptz(T_P0[1], n, z), tuple(UV)), body='car', into=['P0', 'sp_in', 'brg_i'], holes={'P0': 'csk', 'brg_i': 'buy'})
            HOLES[-1].update(sk='brg_c', fea={'plug:brg': 'tap'})
        else:
            wi = fastener('washer', 5, loc=at(*ptz(T_P0[1], n, z), tuple(UV)), body='car', bom='washerM5h', into=['P0'])
            fastener('shcs', 5, 20, loc=at(*ptz(T_P0[1] + 1.0, n, z), tuple(UV)), body='car', into=['P0', 'sp_in', 'brg_i', wi.id], holes={'P0': 'clr', 'brg_i': 'buy'})
            HOLES[-1].update(sk='brg_i', fea={'plug:brg': 'tap'})
    assert k_ == 6, "only %d of the bearing's inner screws can be reached" % k_
    rib = cross_plate('rib', 'Carriage rib (8 mm 6061-T6, cut flat; no threads: T-slots for its nuts): between the side plates; the printed filler is screwed to it', sbox(zl[1], RIB_N[0], zr[0], RIB_N[1]), T_RIB, body='car', color=COL['arm'], file='carriage_rib')
    tc = 0.5 * sum(T_RIB)
    for (side, zf, out) in (('l', zl[1], -1.0), ('r', zr[0], 1.0)):
        for n in RIB_TEE:
            tee_bh(webs[side], rib, ptz(tc, n, zf), EZ_ * out, 6, 25, 'car', hole=6.4)
            HOLES[-1].update(sk='rib', k_e=0.95)
        for n in RIB_TAB:
            tab(webs[side], rib, ptz(tc, n, zf), EZ_ * out, 12.0)
    for (k, q) in ((1, S1), (2, S2)):
        sleeve('bar_%d' % k, 'Bar Ø20 h6 × %.0f, hardened and ground, M10 × %.0f threads in both ends (cut to length, e.g. Motedis 20 mm shaft with M10 × 25 threads; Misumi)' % (BAR['L'], BAR['tap']), 'front', (q[0], q[1], -BAR['L'] / 2), EZ_, BAR['L'], BAR['d'], 0.0, 'bar20', allow=['bush_%d%s' % (k, s) for s in 'lr'], tap=(10, BAR['tap'], 2))
        for (side, sg, rl) in MID.both('front'):
            rl.hole(q[0], q[1], 10.5, 'clr10')
            sh_ = sleeve('bsh_%d%s' % (k, side), "Hardened washer DIN 6340 M10 (%.1f × %.0f × %.0f, 350 HV), between the bar's end and its rail" % (10.5, BAR['sh_D'], BAR['sh']), 'front', (q[0], q[1], sg * (ZR0 - BAR['sh'])), (0, 0, sg), BAR['sh'], BAR['sh_D'], 10.5, 'washer6340', allow=['bar_%d' % k, rl.id])
            w_ = sleeve('bar_w_%d%s' % (k, side), 'Hardened washer DIN 6340 M10 (%.1f × %.0f × %.0f, 350 HV)' % (10.5, BAR['w_D'], BAR['w_t']), 'front', (q[0], q[1], sg * ZR1), (0, 0, sg), BAR['w_t'], BAR['w_D'], 10.5, 'washer6340', allow=[rl.id])
            fastener('hbolt', 10, 35, loc=at(q[0], q[1], sg * (ZR1 + BAR['w_t']), (0, 0, sg)), body='front', into=[rl.id, sh_.id, 'bar_%d' % k, w_.id], holes={rl.id: 'clr'})
            HOLES[-1].update(nut=True, sk='bar', fea={'bar_%d' % k: 'tap', 'plug:bsh_%d%s' % (k, side): 'wsh'})
            if k == 2:
                HOLES[-1]['k_e'] = 1.2
        tx = unit(np.array([0.899, 0.438, 0.0])) if k == 2 else np.array([1.0, 0.0, 0.0])
        for (side, (za, zb), inn) in (('l', zl, 1.0), ('r', zr, -1.0)):
            web = webs[side]
            (zi, zo) = (zb, za) if inn > 0 else (za, zb)
            B_ = BUSH
            if side == 'r':
                sleeve('bush_ring_%d' % k, "Shim ring DIN 988 26 × %.0f × %.0f, behind the right bush's flange" % (B_['ring_D'], B_['ring']), 'car', (q[0], q[1], zi), (0, 0, inn), B_['ring'], B_['ring_D'], B_['D'] + 0.1, 'shim988_26x2.0', allow=['bush_%d%s' % (k, side), web.id])
                zi = zi + inn * B_['ring']
            sh = cyl(B_['D'] / 2, (q[0], q[1], zi), (q[0], q[1], zi - inn * (B_['L'] - B_['f']))).fuse(cyl(B_['F'] / 2, (q[0], q[1], zi), (q[0], q[1], zi + inn * B_['f'])))
            sh = sh.cut(cyl(B_['d'] / 2 + 0.02, (q[0], q[1], zi - inn * 30), (q[0], q[1], zi + inn * 30)))
            bid = 'bush_%d%s' % (k, side)
            add(bid, 'Flanged bush, sintered bronze 20 × 26 × 16, flange Ø32 × 3 (e.g. SKF PSMF 202616 A51)', 'car', 'bush20', sh, mat='steel', mass=0.035, color=COL['brass'], proc='BUY', allow=['bar_%d' % k])
        if k == 2:
            continue
        (ga, gb) = (zl[1] + BUSH['f'] + TUBE['play'] / 2, zr[0] - BUSH['ring'] - BUSH['f'] - TUBE['play'] / 2)
        tb_ = cyl(TUBE['D'] / 2, (q[0], q[1], ga), (q[0], q[1], gb)).cut(cyl(TUBE['d'] / 2, (q[0], q[1], ga - 1), (q[0], q[1], gb + 1)))
        add('bar_tube_%d' % k, 'Bush spacer tube (3D-printed PA12, Ø%.0f / Ø%.1f × %.1f): keeps the two bushes on bar 1 in their plates. Carries no riding load' % (TUBE['D'], TUBE['d'], gb - ga), 'car', 'bartube', tb_, mat='pa12', mass=0.013, color=COL['print'], file='bush_spacer_tube', proc='PRINT', allow=['bar_%d' % k])
    for side in 'lr':
        webs[side].hole(STOP['t'], STOP['n'], CLR[6], 'clr6')
    for (side, z_out, z_in, sg, cnt, Ls) in (('l', zl[0], zl[1], -1.0, STOP['home'], 20), ('r', zr[1], zr[0], 1.0, STOP['out'], 16)):
        q = lambda z: ptz(STOP['t'], STOP['n'], z)
        nuts = []
        for i in range(cnt):
            last = i == cnt - 1 and cnt > 1
            z0 = z_out + sg * STOP['m'] * (i + (1 if last else 0))
            nuts.append(fastener('fnut', 6, loc=at(*q(z0), (0, 0, -sg if last else sg)), body='car', bom='fnutM6', into=['web_' + side] + nuts).id)
        sc = fastener('bhcs', 6, Ls, loc=at(*q(z_in), (0, 0, -sg)), body='car', into=['web_' + side] + nuts, holes={'web_' + side: 'clr'})
        HOLES[-1].update(sk='stop', nut=True)
        for i_ in nuts[-1:] + [sc.id]:
            get(i_).allow.append('rail_f' + side)
    return (webs, pl, rib)

def tee_bh(A, B, p, out, d, Ls, body, hole=None):
    """"""
    (p, out) = (np.asarray(p, float), unit(out))
    (s_, dc, m_, c_) = L.ISO4161[d]
    reach = Ls - A.t
    seat = reach - m_ - 1.0
    assert seat >= SEAT_MIN[d] - 1e-09, 'tee %s-%s: seat %.1f' % (A.id, B.id, seat)
    e = unit(np.cross(B.ew, out))
    T = TEE
    g = unary_union([sbox(-(d + T['wc']) / 2, -2.0, (d + T['wc']) / 2, reach + T['end']), sbox(-(dc + T['wf']) / 2, seat, (dc + T['wf']) / 2, seat + c_ + T['cf']), sbox(-(s_ + T['ws']) / 2, seat, (s_ + T['ws']) / 2, seat + m_ + T['hx'])])
    g = g.buffer(-T['r'], join_style=1, quad_segs=16).buffer(T['r'], join_style=1, quad_segs=16)
    g = unary_union([g, sbox(-(d + T['wc']) / 2, -2.0, (d + T['wc']) / 2, seat)])
    (e2, o2, p2) = (B.d2(e), B.d2(out), np.array(B.uv(p)))
    B.cut(Polygon([tuple(p2 + e2 * a - o2 * h) for (a, h) in list(g.exterior.coords)[:-1]]).buffer(0))
    face = p + out * A.t
    A.hole3(p, hole or CLR[d])
    nut = fastener('fnut', d, loc=at(*p - out * seat, tuple(-out), up=tuple(np.cross(e, -out))), body=body, bom='fnutM%d' % d, into=[B.id])
    scr = fastener('bhcs', d, Ls, loc=at(*face, tuple(out)), body=body, into=[A.id, B.id, nut.id], holes={A.id: 'clr', B.id: 'tee'})
    HOLES[-1].update(tee=dict(seat=seat, nut=nut.id))
    TEES.append(dict(A=A.id, B=B.id, p=p.tolist(), out=out.tolist(), e=e.tolist(), d=d, L=Ls, seat=seat, screw=scr.id, nut=nut.id, csk=False))
    return scr

def make_spring():
    y = YK
    (zi_l, zi_r) = (WEB_L[1], WEB_R[0])
    D_w = zi_r - zi_l
    n0 = y['n']
    (hw, hs) = (y['e_h'] / 2, SPR['D'] / 2 + 0.4)
    assert abs(D_w - 2 * y['e_t'] - (SPR['L0'] - SPR['pre'])) < 1e-06, 'the webs are %.2f apart: the spring would be squeezed %.2f' % (D_w, SPR['L0'] - (D_w - 2 * y['e_t']))
    mv = y['r'] * math.sin(math.radians(DES['DELTA_MAX'])) + 1.0
    (za, zb) = (zi_l - y['gap'], zi_r + y['gap'])
    end = y['e_t'] + mv + 1.0
    win = unary_union([sbox(za, n0 - hs, zb, n0 + hs), sbox(za, n0 - hw - 0.3, za + end, n0 + hw + 0.3), sbox(zb - end, n0 - hw - 0.3, zb, n0 + hw + 0.3)]).buffer(-0.8).buffer(0.8, 16)
    out = sbox(za - y['wall_l'], n0 - hw - 0.3 - y['arm'] + 0.3, y['slot'] / 2 + y['wall_r'], n0 + hw + 0.3 + y['arm'] - 0.3)
    sl = LineString([(0.0, -y['r'] - 0.3), (0.0, -y['r'] * math.cos(math.radians(DES['DELTA_MAX'] + 1.0)) + 0.3)]).buffer(y['slot'] / 2, 32)
    cross_plate('yoke', "Steering yoke (8 mm mild steel, cut flat): the crown's pin moves it sideways; it squeezes the spring either way", out.buffer(-2).buffer(2, 16).difference(win).difference(sl), y['t'], body='yoke', mat='st235', color=COL['stl'], file='steering_yoke', allow=['st_pin', 'espr_l', 'espr_r', 'web_l', 'web_r'])
    tc = 0.5 * sum(y['t'])
    for (nm, z0) in (('espr_l', zi_l), ('espr_r', zi_r - y['e_t'])):
        Plate(nm, 'Spring end plate %.0f × %.0f × %.0f (mild steel, cut flat; 2 the same)' % (y['e_w'], y['e_h'], y['e_t']), nm, sbox(-y['e_w'] / 2, -y['e_h'] / 2, y['e_w'] / 2, y['e_h'] / 2).buffer(-1).buffer(1, 8).difference(Point(0, 0).buffer(4.0, 24)), ptz(tc, n0, z0 + y['e_t']), UV, NV, y['e_t'], mat='st235', color=COL['steel'], file='spring_end_plate', bom='espr', allow=['yoke', 'dspring', 'web_l', 'web_r'])
    (z0, z1) = (zi_l + y['e_t'], zi_r - y['e_t'])
    c = ptz(tc, n0, 0.0)
    coils = 7
    sp = None
    body = cyl(SPR['D'] / 2 - 0.2, (c[0], c[1], z0), (c[0], c[1], z1)).cut(cyl(5.2, (c[0], c[1], z0 - 1), (c[0], c[1], z1 + 1)))
    add('dspring', 'Die spring ISO 10243 20 × 10 × 44: red (riders up to %.0f kg) or yellow (heavier); centres the steering both ways (drawn: the yellow one)' % DES['SPLIT_KG'], 'car', 'diespring', body, mat='steel', mass=0.06, color=COL['yellow'], proc='BUY', allow=['espr_l', 'espr_r', 'yoke', 'st_pin'])

def make_front():
    J = make_fork()
    make_carriage(J)
    make_spring()
    return J
