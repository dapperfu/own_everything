""""""
from cad8_base import *
import cad8_mid as MID
import cad8_rear as REAR
import meshsolid as MS
from shapely.geometry import LineString as _LS
TW = 3.0
PANEL_RELIEF = 4.5
BX0 = REAR.BULK_X0 + 4.0
(XPAN0, XPAN1) = (BAY_X1 - TW, BAY_X1)
(ZL_L, ZL_R) = ((-54.5, -51.5), (50.5, 53.5))
(XRET0, XRET1) = (483.5, 486.5)
EAR = dict(x0=457.0, y0=101.0, scr=((471.0, 114.0), (471.0, 136.0)), pem='CLS-M5-2', relief=(5.0, 8.0))
YFL = YKB + PAN_T
YTOP = Y_BOX
HK_LEN = HATCH['fl_f']
TPAD = dict(t=2.0, k=1.5, z1=76.5, x0=BX0 + 4.5)
BAT = dict(x0=BX0 + 2.3, z0=-53.5, z1=81.5, y0=YDU - TPAD['t'] - PT['bat_H'])
BAT['x1'] = BAT['x0'] + PT['bat_L']
BAT['y1'] = BAT['y0'] + PT['bat_H']
VESC = dict(x0=BX0 + 13.0, L=PT['vesc_W'], H=PT['vesc_L'], T=PT['vesc_H'])
VESC['x1'] = VESC['x0'] + VESC['L']
VESC['y0'] = 102.0
VESC['y1'] = VESC['y0'] + VESC['H']
VESC['z0'] = -SIDE_IN + 0.5
VESC['z1'] = VESC['z0'] + VESC['T']
ASP = dict(x0=VESC['x1'] + 5.6, L=PT['as_L'], H=PT['as_W'], T=PT['as_H'])
ASP['x1'] = ASP['x0'] + ASP['L']
ASP['y0'] = 102.5
ASP['y1'] = ASP['y0'] + ASP['H']
ASP['z0'] = -SIDE_IN + SIDE['tape']
ASP['z1'] = ASP['z0'] + ASP['T']
FOAM_K = 25.0 / (30.0 * 15.0) / 0.3
BFOAM = dict(under={'foam_b1': (312.0, 324.0, -11.0, 39.0, 6.0), 'foam_b2': (456.0, 468.0, -11.0, 39.0, 6.0)}, side={'foam_s1': ('x', 10.0, 40.0, 112.0, 136.0, 4.0), 'foam_s2': ('z', 392.0, 422.0, 110.0, 134.0, 4.0), 'foam_s3': ('z', 405.0, 435.0, 104.0, 126.0, 15.0), 'foam_s4': ('x', 50.0, 64.0, 104.0, 134.0, 15.0)})
GROM = (REAR.BULK_X0, REAR.GROM_Y, REAR.GROM_Z)
PUB_THREADS = ((321.5, 122.0), (437.5, 122.0))
VESC_SCREWS = ((VESC['x0'] + 13.5, VESC['y0'] + 34.75), (VESC['x0'] + 41.5, VESC['y0'] + 34.75))
FSH_TOP = 122.0
FSH_BOLTS = [(499.0, 107.75), (494.3, 113.5)]
SV = dict(display=(126.0, 26.0), button=(137.0, -21.0), jack=(139.0, -39.7), window=(113.0, -17.0))
GX = dict(y=138.0, z=-1.0, hole=(15.3, 13.5), x0=499.5, nut=9.8, flange=9.0, thread=7.6)
GXPLUG = dict(head=7.5, head_t=3.5, nut=8.5, nut_t=5.0)

def gx_hole(g=None):
    """"""
    g = g or GX
    (w, h) = g['hole']
    (gy, gz) = (g['y'], g['z'])
    return cyl(w / 2, (XPAN0 - 1, gy, gz), (XPAN1 + 1, gy, gz)).intersect(box(XPAN0 - 1, XPAN1 + 1, gy + w / 2 - h, gy + w / 2 + 1, gz - w / 2 - 1, gz + w / 2 + 1))

def gx12_solid():
    """"""
    g = GX
    (gy, gz) = (g['y'], g['z'])
    gx = cyl(5.5, (g['x0'], gy, gz), (XPAN0 - 9.5, gy, gz)).fuse(cyl(g['thread'], (XPAN0 - 9.5, gy, gz), (XPAN0, gy, gz))).fuse(cyl(g['nut'], (XPAN0 - 3.5, gy, gz), (XPAN0, gy, gz)))
    gx = gx.fuse(gx_hole().intersect(box(XPAN0 - 0.1, XPAN1, gy - 9, gy + 9, gz - 9, gz + 9)))
    gx = gx.fuse(cyl(8.0, (XPAN1, gy, gz), (XPAN1 + 1.0, gy, gz))).fuse(cyl(g['flange'], (XPAN1 + 1.0, gy, gz), (XPAN1 + 3.0, gy, gz))).fuse(cyl(6.0, (XPAN1 + 3.0, gy, gz), (XPAN1 + 12.0, gy, gz)))
    return gx.fuse(cyl(7.5, (XPAN1 + 4.0, gy, gz), (XPAN1 + 16.0, gy, gz))).clean()
XT = dict(x0=BAT['x1'] + 0.8, x1=BAT['x1'] + 11.0, z0=-50.0, z1=4.0, zm=-23.0, y0=YFL + 6.5, y1=YFL + 27.5)
FUSEB = dict(x0=XRET1 + 0.6, x1=XRET1 + 20.6, y0=YFL + 12.5, y1=YFL + 32.5, z0=-45.5, z1=10.5, studs=(-32.15, -2.85))

def panel_sheet():
    """"""
    import sheet8 as SM
    from shapely.geometry import Polygon, Point, box as sb
    from shapely.ops import unary_union
    t = TW
    yb = Y_HK
    ytop = YTOP
    e = EAR
    (rt, rd) = e['relief']
    c = PANEL_RELIEF
    sh = SM.Sheet(t, 'al5052', name='bay_front_panel')
    r = sh.r
    face = sh.base((XPAN0, 0.0, 0.0), (0, 1, 0), (0, 0, 1), 'panel')
    legs = {sd: face.bend_at((0.0, zi), (0, sg), 90.0, False, name='leg ' + sd) for (sd, sg, zi) in (('left', -1, ZL_L[1]), ('right', 1, ZL_R[0]))}
    fl = face.bend_at((yb + t, 0.0), (-1, 0), 90.0, False, name='bottom flange')
    (zt0, zt1, yt) = (ZL_L[1] + r, ZL_R[0] - r, yb + t + r)
    g = unary_union([sb(yt + c, zt0, ytop, zt1), sb(yt, zt0 + c, yt + c, zt1 - c)])
    face.outline(Polygon(g.buffer(1.0, 16, join_style=2).buffer(-1.0, 16).exterior.coords))
    import math
    import numpy as np
    g0 = 0.5

    def side_edge(sg, zi):
        (xc, zc, ro) = (XRET1 + r, zi + sg * (t + r), r + t + g0)
        ze = lambda x: zc - sg * math.sqrt(ro * ro - (x - xc) ** 2)
        return [(XPAN0 - HK_LEN, ze(XRET1))] + [(x, ze(x)) for x in np.linspace(XRET1, xc, 13)] + [(XPAN0 - r - 4.0, zi - sg * g0)]
    fg = Polygon(side_edge(-1, ZL_L[1]) + side_edge(1, ZL_R[0])[::-1]).union(sb(XPAN0 - r - 4.1, zt0 + c, XPAN0 - r, zt1 - c))
    fg = fg.buffer(1.0, 16, join_style=2).buffer(-1.0, 16)
    fl.outline(Polygon([fl.local((x, yb + t, z)) for (x, z) in fg.exterior.coords]).buffer(0))
    for (sd, sg, zi) in (('left', -1, ZL_L[1]), ('right', 1, ZL_R[0])):
        lg = legs[sd]
        q = lg.local((XRET0, 0.0, zi))
        ret = lg.bend_at(q, (0, 1), 90.0, True, name='return ' + sd)
        e0 = 1.0
        yc = yt + c
        q0 = lg.local((XPAN0 - r, yc, zi))
        lgp = Polygon([lg.local((XPAN0 - r, y, zi)) for y in (yc, ytop)] + [lg.local((XRET0 + t + r, y, zi)) for y in (ytop, yb)] + [(lg.local((XPAN0 - r, yb, zi))[0], e0), (q0[0], e0)])
        lg.outline(Polygon(lgp.buffer(1.0, 16, join_style=2).buffer(-1.0, 16).exterior.coords))
        ear = ret.bend_at(ret.local((XRET0, 0.0, sg * (ZR0 - t))), (0, 1), 90.0, False, name='ear ' + sd)
        zo_ = zi + sg * (r + t)
        ro = sb(yb, min(zo_, sg * (ZR0 - 1.0)), ytop, max(zo_, sg * (ZR0 - 1.0))).difference(sb(e['y0'], min(sg * (ZR0 - t - r), sg * (ZR0 + 5)), ytop + 1, max(sg * (ZR0 - t - r), sg * (ZR0 + 5))))
        ro = ro.difference(sb(e['y0'] - rt, min(sg * (ZR0 - rd), sg * (ZR0 + 5)), e['y0'], max(sg * (ZR0 - rd), sg * (ZR0 + 5)))).difference(Point(e['y0'] - rt / 2, sg * (ZR0 - rd)).buffer(rt / 2, 24))
        ret.outline(Polygon([ret.local((XRET0, y, z)) for (y, z) in ro.exterior.coords]).buffer(0))
        ear.outline(Polygon([ear.local((XRET0 - r, y, sg * (ZR0 - t))) for y in (e['y0'], ytop)] + [ear.local((e['x0'], y, sg * (ZR0 - t))) for y in (ytop, e['y0'])]))
    return sh

def make_panel():
    """"""
    yb = Y_HK
    e = EAR
    (rt, rd) = e['relief']
    sh = panel_sheet()
    p = sh.solid()
    for s in (-1, 1):
        for (x, y) in e['scr']:
            p = p.cut(cyl(pem_hole_r(e['pem']), (x, y, s * (ZR0 - TW - 1)), (x, y, s * (ZR0 + 1))))
    (dy, dz) = SV['display']
    (by_, bz) = SV['button']
    (jy, jz) = SV['jack']
    (wy, wz) = SV['window']
    p = p.cut(cyl(PT['disp_hole'] / 2 + 0.1, (XPAN0 - 1, dy, dz), (XPAN1 + 1, dy, dz))).cut(cyl(PT['btn_hole'] / 2 + 0.1, (XPAN0 - 1, by_, bz), (XPAN1 + 1, by_, bz)))
    p = p.cut(cyl(PT['jack_hole'] / 2 + 0.1, (XPAN0 - 1, jy, jz), (XPAN1 + 1, jy, jz)))
    p = p.cut(gx_hole())
    p = p.cut(box(XPAN0 - 1, XPAN1 + 1, wy - 9.0, wy + 9.0, wz - 20.0, wz + 20.0))
    for (x, y) in FSH_BOLTS:
        p = p.cut(cyl(CLR[3] / 2, (x, y, ZL_L[0] - 1), (x, y, ZL_L[1] + 1)))
    for (x, z) in HATCH['front']:
        p = p.cut(cyl(pem_hole_r('CLS-M5-2'), (x, yb - 1, z), (x, yb + TW + 1, z)))
    pp = add('bayf', "Bay front panel (3 mm 5052-H32, laser + 7 bends, inside R 3, 6 pressed-in nuts CLS-M5-2): display, button, charge jack, the public kit's M12 charge port (the kit: the same socket, capped), radio window; its ears lie on the rails (2 × M5 each); its bottom flange takes the belly pan's front thumb screws", 'rear', 'bayfront', p.clean(), mat='al5052', color=COL['sheet'], file='bay_front_panel', proc='LASER+BEND', bend=dict(kind='omega', n=7), allow=['display', 'button', 'dcjack', 'gxplug', 'gx12', 'win', 'fshelf'])
    pp.sheet = sh
    for (sd, s, rl) in MID.both('rear'):
        for (k, (x, y)) in enumerate(e['scr']):
            pid = 'peme_%s%d' % (sd, k)
            add(pid, 'Self-clinching nut PEM %s (pressed in by the shop)' % e['pem'], 'rear', 'pem5', pem_nut(e['pem'], (x, y, s * (ZR0 - TW)), (0, 0, -s)), mat='steel', mass=0.002, color=COL['steel'], proc='BUY', allow=['bayf'])
            rl.hole(x, y, CLR[5], 'clr5')
            w5 = fastener('washer', 5, loc=at(x, y, s * ZR1, (0, 0, s)), body='rear', bom='washerM5', into=[rl.id])
            fastener('shcs', 5, 16, loc=at(x, y, s * (ZR1 + 1.0), (0, 0, s)), body='rear', into=[rl.id, 'bayf', w5.id, pid], holes={rl.id: 'clr', 'bayf': 'pem'})
    ((hd_, hh), (ro, ri, rt), Ls) = (HATCH['head'], HATCH['rub'], HATCH['Ls'])
    k = 0
    for (host, xz, t) in (('bulk_r', HATCH['rear'], REAR.T_BULK), ('bayf', HATCH['front'], TW)):
        for (x, z) in xz:
            k += 1
            pid = 'pemh_%d' % k
            add(pid, 'Self-clinching nut PEM CLS-M5-2 (pressed in by the shop)', 'rear', 'pem5', pem_nut('CLS-M5-2', (x, Y_HK + t, z), (0, 1, 0)), mat='steel', mass=0.002, color=COL['steel'], proc='BUY', allow=[host])
            sleeve('rubb_%d' % k, "Rubber washer M5 (%.1f × %.0f × %.0f, EPDM or neoprene), between the pan and the flange: sets the gap and seals the screw's hole" % (ri, ro, rt), 'rear', (x, YKB + PAN_T, z), (0, 1, 0), SEAL['gap'], ro, ri, 'rubberM5', allow=['pan', host], mass=0.0006, color=COL['rubber'], mat='rubber')
            y0 = YKB - hh
            th = cyl(hd_ / 2, (x, y0, z), (x, y0 + hh, z)).fuse(cyl(2.35, (x, y0 + hh, z), (x, y0 + hh + Ls, z)))
            add('thumb_%d' % k, 'Thumb screw DIN 653 M5 × %.0f (knurled, Ø%.0f): holds the belly pan, no tools' % (Ls, hd_), 'rear', 'thumbM5', th, mat='steel', mass=0.014, color=COL['steel'], proc='BUY', allow=['pan', host, pid, 'rubb_%d' % k])

def make_sides():
    """"""
    from shapely.geometry import box as sb
    (x0, x1) = (BX0 - 1.0 + 0.5, XRET0 - 0.5)
    g = sb(x0, Y_HK, x1, Y_BOX).difference(sb(EAR['x0'] - 1.0, EAR['y0'] - 0.8, x1 + 5.0, YDU + 5.0)).union(sb(SIDE['x0'], Y_HK, x1, EAR['y0'] - 0.8))
    g = g.buffer(1.0, 8).buffer(-1.0, 8).buffer(-0.8, 8).buffer(0.8, 8)
    pl = {}
    for (side, z0) in (('l', -SIDE_IN - SIDE['t']), ('r', SIDE_IN)):
        pl[side] = Plate('side_' + side, "Battery box side plate (2 mm 5052-H32, cut flat; left and right the same): closes the box beside the rail, down to the pan's seal; the left one carries the controller and the switch", 'rear', g, (0, 0, z0), EX_, EY_, SIDE['t'], mat='al5052', color=COL['sheet'], file='bay_side_plate', bom='bayside')
        sg = -1.0 if side == 'l' else 1.0
        zs = sorted((sg * ZR0, sg * (SIDE_IN + SIDE['t'])))
        add('tape_' + side, 'Double-sided tape 1.1 × 19 mm (3M VHB 5952F) between the side plate and the rail: it seals; the screws hold the plate', 'rear', 'vhb', box(x0 + 1.0, EAR['x0'] - 2.0, 100.4, 119.4, *zs), mass=0.003, color=COL['white'], proc='BUY', flex=True, allow=['side_' + side, 'rail_r' + side])
    return pl

def make_seals():
    """"""
    (w, y0, n) = (TOPS['w'] / 2, Y_BOX, 0)
    (xb, xr, xp) = (REAR.BULK_X0 + REAR.T_BULK / 2, (XRET0 + XRET1) / 2, (XPAN0 + XPAN1) / 2)
    (zl, zr) = (sum(ZL_L) / 2, sum(ZL_R) / 2)
    walls = ['bulk_r', 'bayf', 'side_l', 'side_r', 'deck_r']
    soft = dict(color=COL['rubber'], flex=True, proc='BUY')
    s = box(xb - w, xb + w, y0, YDU, -ZR0, ZR0).fuse(box(xp - w, xp + w, y0, YDU, zl - w, zr + w))
    for sg in (-1, 1):
        zi = zl if sg < 0 else zr
        s = s.fuse(box(xb, xr, y0, YDU, *sorted((sg * ZR0, sg * (ZR0 - 3.7))))).fuse(box(xr - w, xr + w, y0, YDU, *sorted((zi - sg * w, sg * ZR0)))).fuse(box(xr - w, xp, y0, YDU, zi - w, zi + w))
    add('seal_top', "Foam strip 10 × 2 (closed-cell EPDM or neoprene, self-adhesive) on the top edges of the box's walls: the deck squeezes it to %.1f" % TOPS['gap'], 'rear', 'foamstrip', s.clean(), mat='rubber', mass=0.004, allow=walls, **soft)
    (t, xi, zi_, ye) = (TAPE_T, REAR.BULK_X0 + REAR.T_BULK, SIDE_IN, EAR['y0'])
    P = []
    for sg in (-1, 1):
        b = lambda x0, x1, y0, y1, a, c: box(x0, x1, y0, y1, *sorted((sg * a, sg * c)))
        P.append(("rear corner, over the bulkhead's 10 mm slot", b(xi, xi + t, Y_HK + 0.1, Y_BOX, 71.0, zi_).fuse(b(xi, xi + 11.5, Y_HK + 0.1, Y_BOX, zi_ - t, zi_))))
        P.append(("front corner, over the front panel's 5 mm slot and the ear's edges", b(XRET0 - t, XRET0, Y_HK + 0.1, ye + 8.0, 66.0, ZR0 - TW).fuse(b(EAR['x0'] - 13.0, XRET0, ye - 12.0, ye - 0.4, zi_ - t, zi_)).fuse(b(EAR['x0'] - 13.0, EAR['x0'] - 0.4, ye - 1.0, Y_BOX, zi_ - t, zi_)).fuse(b(EAR['x0'] - 1.0, XRET0, ye - 1.0, ye + 8.0, zi_ - t, ZR0 - TW)).fuse(b(EAR['x0'] - 1.0, EAR['x0'] + 6.5, ye - 1.0, Y_BOX, zi_ - t, ZR0 - TW))))
        leg = -ZL_L[1] if sg < 0 else ZL_R[0]
        hr = Y_HK + TW + 3.0 + PANEL_RELIEF + 2.0 - (Y_HK + TW)
        P.append(("front panel's bottom flange, beside its leg, and its corner relief", b(XRET1 + 0.5, XPAN0, Y_HK + TW, Y_HK + TW + t, leg - 11.0, leg).fuse(b(XRET1 + 0.5, XPAN0 - 2.5, Y_HK + TW, Y_HK + TW + max(9.0, hr), leg - t, leg)).fuse(b(XPAN0 - 3.0, XPAN0, Y_HK + TW, Y_HK + TW + hr, leg - t, leg)).fuse(b(XPAN0 - t, XPAN0, Y_HK + TW, Y_HK + TW + hr, leg - 11.0, leg))))
    for (f0, f1) in HATCH['fl']:
        zs_ = (f1 if f0 < 0 else f0) + (1.0 if f0 < 0 else -1.0) * HATCH['slot'][0] / 2
        sl_ = box(xi, xi + t, Y_HK + 0.1, Y_HK + 18.0, max(zs_ - 10.0, -70.5), min(zs_ + 10.0, 70.5))
        P.append(("bulkhead, over a bend slot and along its bottom flange's bend", sl_.fuse(box(xi, xi + t, Y_HK + 0.1, Y_HK + 12.0, max(f0, -70.5), min(f1, 70.5))).clean()))
    for (k, (nm, sh)) in enumerate(P):
        add('seal_t%d' % (k + 1), 'Sealing tape (butyl with an aluminium face, 1.5 mm, from a 50 mm roll): %s' % nm, 'rear', 'sealtape', sh.clean(), mat='rubber', mass=round(sh.Volume() * 1.5e-06, 4), color=COL['alu'], flex=True, proc='BUY', allow=walls + ['w_' + q['id'] for q in WIRES] + ['w_bul', 'antispark', 'seal_pan', 'seal_top', 'grommet', 'pemh_3', 'pemh_4', 'fshelf', 'fuseblk', 'rail_rl', 'rail_rr', 'tape_l', 'tape_r'] + ['peme_%s%d' % q for q in ((a, c) for a in 'lr' for c in (0, 1))])

def make_window():
    (wy, wz) = SV['window']
    add('win', 'Radio window (3D-printed PA12, 2 mm: radio passes through it), stuck behind the 40 × 18 cut-out; the receiver sits on it. Carries no riding load', 'rear', 'window', box(XPAN0 - 2.0, XPAN0, wy - 10.9, wy + 10.9, wz - 22.8, wz + 22.8), mat='pa12', mass=0.003, color=COL['print'], proc='PRINT', file='radio_window', allow=['bayf', 'rx'])
WIRES = []

def wire_solid(pts, od, bend=None, splice=False, name='wire'):
    """"""
    path = cq.Wire.makePolygon([V(*p) for p in pts])
    r_b = max(bend or max(od * 2.5, 6.0), 0.55 * od)
    try:
        if len(pts) > 2 and (not splice):
            path = path.fillet(r_b)
    except Exception:
        raise RuntimeError('wire %s: its corners leave no room for bends of %.1f mm' % (name, r_b))
    prof = cq.Wire.makeCircle(od / 2, V(*pts[0]), V(*[pts[1][i] - pts[0][i] for i in range(3)]))
    try:
        solid = cq.Solid.sweep(prof, [], path, transition='round')
        assert solid.isValid()
        (bb, lo_, hi_) = (solid.BoundingBox(), [min((p[i] for p in pts)) for i in range(3)], [max((p[i] for p in pts)) for i in range(3)])
        for (i_, (a_, b_)) in enumerate(((bb.xmin, bb.xmax), (bb.ymin, bb.ymax), (bb.zmin, bb.zmax))):
            assert a_ > lo_[i_] - od - 1.0 and b_ < hi_[i_] + od + 1.0
        MS.to_manifold(solid)
    except Exception:
        n_ = max(8, int(path.Length() / 1.0))
        solid = MS.to_solid(MS.tube([path.positionAt(k / n_).toTuple() for k in range(n_ + 1)], od, 20))
    return (solid, path.Length(), r_b)

def wire(wid, name, pts, od, color, spec, frm, to, allow, bend=None, body='rear', splice=False, cond=None):
    """"""
    (solid, Lp, r_b) = wire_solid(pts, od, bend, splice, wid)
    WIRES.append(dict(id=wid, name=name, spec=spec, frm=frm, to=to, od_mm=od, cond_mm=cond or od, splice=splice, route_mm=round(Lp), cut_mm=int(math.ceil(Lp * 1.12 / 10.0) * 10), bend_r=r_b, pts=[[round(float(c), 2) for c in q] for q in pts]))
    add('w_' + wid, name, body, 'wiring', solid, mass=None, color=color, flex=True, proc='HARNESS', allow=allow)

def build_bay():
    make_panel()
    make_window()
    make_sides()
    make_seals()
