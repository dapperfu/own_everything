"""cad8_bay.py — V8 battery bay between the rear rails: the front panel, the side plates, the motor leads and the seals; the public kit's
parts and wires are cad8_public's (the public board: the personal kit is not published).

Bay (x along the board): rear bulkhead (cad8_rear) | the packs on their tray | the front panel. Floor = the belly pan (cad8_belly): four thumb screws, no tools.
(4 Dec) The box is 61 mm inside. Two identical side plates on the rails close the box's sides down to the pan. The left one carries the controller (the 10 mm rail behind it, in the open
air, is their heat sink)."""
from cad8_base import *
import cad8_mid as MID
import cad8_rear as REAR
import meshsolid as MS
from shapely.geometry import LineString as _LS

TW = 3.0                                  # front panel
PANEL_RELIEF_R = 4.0                      # (5 Dec) the corner reliefs' round ends: R 4 on the panel and on the legs (R 1 until 5 Dec: the campaign of 5 Dec found the panel too weak there, 0.79-0.99 of
#   need in side load and twist: the legs' bending reaches the bottom flange round the relief's inner corner). The straight part still reaches 3.5 mm past both tangent lines
PANEL_RELIEF = 3.5 + PANEL_RELIEF_R      # (4 Dec) its corner reliefs: this far into the panel past both bends' tangent lines (T + R + 0.5 past the bends' centre lines, then the round end)
BX0 = REAR.BULK_X0 + 4.0                  # where the bay's contents start (the bulkhead is 3 mm thick: 1 mm more room than with the 4 mm one until 1 Dec)
XPAN0, XPAN1 = BAY_X1 - PANEL_BACK - TW, BAY_X1 - PANEL_BACK          # the panel itself (4 Dec: 3.5 mm further back, the finger room round the grip: cad8_base.PANEL_BACK)
DISP_PROUD = PT['disp_gasket_t'] + PT['disp_bezel_t']                  # (4 Dec) the display's bezel on its gasket: 4.4 mm proud of the panel
DISP_BACK = XPAN1 + PT['disp_gasket_t'] - PT['disp_body_L']             # the display body's rear end (23 mm behind the panel's outer face)
ZL_L, ZL_R = (-54.5, -51.5), (50.5, 53.5) # its legs: the left one starts 1 mm past the strut pivot's bolt; the right one is where V8's automatic version has its cord drum (4 Dec, PCBWay rules: the right one 3 mm
#   further out, so the display's hole keeps 2 T + R = 9 mm from its bend; its strut pivot's nut stays 2.7 mm away)
XRET0, XRET1 = 483.5, 486.5               # returns out to the rails (the lock struts swing 1 mm in front of them)
EAR = dict(x0=457.0, y0=101.0, scr=((471.0, 114.0), (471.0, 136.0)), pem='CLS-M5-2', relief=(5.0, 8.0))      # ears on the rails' inner faces (4 Dec: they stay, 12.5 from the bend's inside: dfm8 lists them to confirm; PCBWay's
#   hardware table asks 13, but 0.5 mm further back the nuts' heads come within 0.2 mm of the public kit's controller)
YFL = YKB + PAN_T                         # floor = the belly pan's top face (89; 79 until 4 Dec)
YTOP = Y_BOX
HK_LEN = HATCH['fl_f']                    # flange length
TPAD = dict(t=2.0, k=1.5, z1=76.5, x0=BX0 + 4.5)                        # (4 Dec) the thermal pad between the battery's top and the deck: 2 mm soft gap pad, 1.5 W/mK or better; its right edge 1.5 mm
#   inside the deck's foam strip over the right wall (z 78), its rear edge 1 mm in front of the strip over the bulkhead: it covers the battery's flat top (its edges are rounded R5)
# (11 Dec, final fix round D4) the battery 0.7 mm further right (a derived place: its side foam sets it): the lane between the HD75's lid and its left face is 9.1 mm, so the
#   three bullet pairs (Ø7) lying on the lid keep 2.1 mm from it, the wires' rule for a pack that slides out (cables8; until 11 Dec 1.4 mm, a named deviation). Right of it 2.7 mm
#   remain to the right side plate, for its right foam block (BFOAM foam_s2, made narrower so the two blocks still push it a little to the right, as before)
BAT_DZ = 0.0          # (11 Dec) 0.7 tried with the bullets on the HD75's lid: the re-solve did not converge tonight (charge leads); kept where the solved layout has it
BAT = dict(x0=BX0 + 2.3, z0=-53.5 + BAT_DZ, z1=81.5 + BAT_DZ, y0=YDU - TPAD['t'] - PT['bat_H'])          # (4 Dec: its top on the pad against the deck, y 93..148; 88..143 before, on the cradle)
BAT['x1'] = BAT['x0'] + PT['bat_L']; BAT['y1'] = BAT['y0'] + PT['bat_H']
VESC = dict(x0=BX0 + 13.0, L=PT['vesc_W'], H=PT['vesc_L'], T=PT['vesc_H'])


SOLVED_MINE = dict(wires={}, parts={})          # (the public board) the personal kit's layout is not published: the bay's shared parts stay where its solved layout put them
HD75_STANDOFF = 4.0                                    # (8 Dec, decided: the HD75 on hook-and-loop, about 4 mm engaged; until 8 Dec 0.5 mm thermal pads and 2 x M3 through it)
# (10 Dec, final fix round D5) the pad under the HD75 is cut from a thicker sheet than the gap, so it is squeezed by design: t-Global's TG series is used at 20 to 45 % of its
#   original thickness (t-Global's TG series training module on DigiKey, slide 15, read 10 Dec 2026: 'Ideally, this should be from 20 - 45% based on the original thickness').
#   A 6.0 mm TG-A3500 in the 4.0 mm the strips leave: 33 %; it stays in t-Global's range for strips engaged anywhere from 3.3 to 4.8 mm (measure them on arrival).
#   Until 10 Dec the pad was 4.0 mm in a gap of about 4: with the strips engaged a little thicker it touched one face only (heat8: 78.9 C without it)
HD75_PAD = dict(t0=6.0, squeeze=(0.20, 0.45))          # the sheet's thickness before it is squeezed, mm; t-Global's range of squeeze (of t0)
SPACER_HOLE = 12.0          # (11 Dec) mm: the holes in the right plate's filler tape and the left plate's rail pad round the side plates' M5 spacer washers (Ø10; the punch set's 12)
# (11 Dec, final fix round D9) the HD75's USB-C port, ESTIMATED from a description (on the motor-lead end, a little above one of the three phase cables; no drawing found):
#   in vesc_v4's frame, x across (0.125: over the middle phase cable, world y 125), z up from the base (13: 1.5 mm over that cable's top). study usb room: see the lane's report
HD75_USB = dict(x=0.125, z=13.0, est=True)


# (integration, 10 Dec) the display fuse in its + lead (make_solved_harness): Littelfuse 0477.500MXEP (Ø6.0 × 22.5 at most) in heat shrink, Ø7 × 24; its near end 'near' mm from the
# tap along W13's route, its centre moved 'off' (x, y, z, mm) from that route where it clears the deck and the battery (the lead is flexible: it bends to the fuse)
DISP_POS = {}          # (10 Dec) where the solve put the display fuse on W13 (near_mm from the tap)
DISP_FUSE = dict(d=7.0, L=24.0, near=16.0, off=(0.0, -0.5, -3.5))          # (probed on the 10 Dec solve: 1.0 mm to the switch, 2.8 to the deck, 4.8 to the battery, 0.6 to W4)
VESC['x1'] = VESC['x0'] + VESC['L']; VESC['y0'] = 102.0; VESC['y1'] = VESC['y0'] + VESC['H']; VESC['z0'] = -SIDE_IN + HD75_STANDOFF; VESC['z1'] = VESC['z0'] + VESC['T']
# (10 Dec, final fix round D2/D4) the switch 1 mm further forward (6.6 mm after the HD75, was 5.6; W6/W7 1 mm longer): with the main fuse holder 2.8 mm behind its front end (its cap 1.2 mm from
#   the switch's button plug, D4) the slot between the HD75's front end and the holder's rear end is 9.3 mm, room for the display fuse (Ø7 in its heat shrink) standing within 30 mm of its tap (D2)
ASP = dict(x0=VESC['x1'] + 5.6, L=PT['as_L'], H=PT['as_W'], T=PT['as_H'])          # (11 Dec: +6.6 tried for the display fuse's slot; not converged, kept)
ASP['x1'] = ASP['x0'] + ASP['L']; ASP['y0'] = 102.5; ASP['y1'] = ASP['y0'] + ASP['H']; ASP['z0'] = -SIDE_IN + SIDE['tape']; ASP['z1'] = ASP['z0'] + ASP['T']      # on the same 1.1 mm tape
FOAM_K = 25.0 / (30.0 * 15.0) / 0.30     # the soft pad grade (closed-cell EPDM): 25 N to squeeze 30 x 15 by 30 %, taken as linear (N per mm2 per unit of squeeze)
# (4 Dec) the battery's foam: two springs under it on the pan (6 mm sheet, drawn squeezed to the 4 mm under the battery: about 37 N each) near its ends, where the pan is stiff; four blocks
# round it keep it in place sideways (rear and right in the 3.3 mm gaps, left against the switch's lid below the wires, front in the passage right of the wires).
#   under: (x0, x1, z0, z1, sheet); side: (the axis it presses along, a0, a1 along the wall, y0, y1, sheet)
BFOAM = dict(under={'foam_b1': (312.0, 324.0, -11.0, 39.0, 6.0), 'foam_b2': (456.0, 468.0, -11.0, 39.0, 6.0)},
             side={'foam_s1': ('x', 10.0, 40.0, 112.0, 136.0, 4.0), 'foam_s2': ('z', 392.0, 422.0, 110.0, 134.0, 4.0), 'foam_s3': ('z', 320.0, 374.0, 140.0, 147.5, 12.0), 'foam_s4': ('x', 50.0, 64.0, 104.0, 134.0, 15.0)})
GROM = (REAR.BULK_X0, REAR.GROM_Y, REAR.GROM_Z)
PUB_THREADS = ((321.5, 122.0), (437.5, 122.0))          # (V9: plain holes, the name kept)                            # M6 threads in the rear rails for the public kit's controller clamps (10 mm further forward since 1 Dec: clear of the corners' sealing tape)
VESC_SCREWS = ((VESC['x0'] + 13.5, VESC['y0'] + 34.75), (VESC['x0'] + 41.5, VESC['y0'] + 34.75))
FSH_TOP = 122.0
FSH_BOLTS = [(499.0, 107.75), (494.3, 113.5)]            # (4 Dec, PCBWay rules: the lower one 0.25 up, 2 T + R from the shelf's bend; the upper one stays: dfm8 lists it to confirm)              # beside the fuse holder: heads inside (2.5 mm behind it), nuts outside the leg (4 Dec: the shelf is 8 mm higher; the bolts 4.3 and 6.1 mm from its and the leg's bends (PCBWay: 2 t), their nuts clear of the lock strut's M12 pivot nut)
SV = dict(display=(126.0, 26.0), button=(137.0, -21.0), jack=(139.0, -39.7), window=(113.0, -17.0))          # (4 Dec, PCBWay rules: the window 3 up, 2 T + R from the flange's bend; the jack stays: the
#   button, the port and the COMM leads between them leave it no room; dfm8 lists its hole for PCBWay to confirm)  # (y, z) on the front panel (window 40 × 18). (4 Dec, sourcing: the display
#   (Murata DMR20) is 23 deep behind the panel (its datasheet; 27.4 was assumed until 4 Dec): only the panel's right part has that room (the fuse holder is behind the left part); the
#   button (36 deep), the jack and the port above the fuse holder, the button between the fuse's two studs and their wires; the radio window (7 deep) in front of the fuse holder. Holes 6 mm
#   or more from the bends, 3 mm from the top edge. (4 Dec, finger room: the display's bezel stands 4.4 mm proud on its gasket; no place on the panel kept 36.5 mm from the grip's axis, so the
#   panel went 3.5 mm back (cad8_base.PANEL_BACK) and keeps these places: 37.2 mm, study/public_kit.py)
# The personal display and public charging cartridge occupy the same service position.
# The port seating face is behind the metal front. Dimensions follow Tensility 54-00181 rev A.
CHARGE_SEAT = XPAN1 - 18.5
GX = dict(y=SV['display'][0]+1.5, z=SV['display'][1], hole=(15.45,13.65), x0=CHARGE_SEAT-9.8)


def port_cylinder(radius, x0, x1):
    y,z=SV['display']
    return cyl(radius,(x0,y,z),(x1,y,z))


def connector_cylinder(radius,x0,x1):
    y,z=GX['y'],GX['z']
    return cyl(radius,(x0,y,z),(x1,y,z))


def port_section(diameter, flats, x0, x1):
    y,z=GX['y'],GX['z']
    return connector_cylinder(diameter/2,x0,x1).intersect(box(x0-1,x1+1,y-diameter,y+diameter,z-flats/2,z+flats/2))


def gx12_solid():
    """Conservative capped connector envelope with the PG9 mounting flats through its seat."""
    x=CHARGE_SEAT
    return port_section(15.25,13.45,x-8,x).fuse(connector_cylinder(4.5,x-9.8,x-7),
        connector_cylinder(10,x-5.8,x-3),connector_cylinder(9,x,x+2.5),connector_cylinder(6.75,x+2.5,x+11.7),
        connector_cylinder(7.5,x+11.7,x+17.0)).clean()


def charge_carrier():
    """PA12 cartridge. The front shoulder compresses the gasket against the enclosure.
    A DSH-30 retaining ring behind the panel captures it. The key resists plug torque."""
    x=CHARGE_SEAT; y,z=SV['display']
    groove=XPAN0-1.6
    body=port_cylinder(14.95,x-3,groove).fuse(port_cylinder(14.25,groove,XPAN0),
            port_cylinder(14.95,XPAN0,XPAN1+0.8),port_cylinder(19.2,XPAN1+0.8,XPAN1+2.3))
    key=box(XPAN0,XPAN1+0.85,y+14.5,y+15.55,z-0.9,z+0.9).fuse(cyl(0.9,(XPAN0,y+15.55,z),(XPAN1+0.85,y+15.55,z)))
    body=body.fuse(key).cut(port_cylinder(12.55,x,XPAN1+3)).cut(port_section(*GX['hole'],x-4,x+0.1))
    return Part('pub_carrier','Recessed charge-port carrier (PA12, HP MJF), keyed to the service opening',
                'rear','charge_carrier',body.clean(),mat='pa12',color=COL['print'],file='charge_port_carrier',proc='PRINT')


def carrier_seal():
    return port_cylinder(19.2,XPAN1,XPAN1+0.8).cut(port_cylinder(16.65,XPAN1-0.1,XPAN1+1))


def carrier_clip():
    # Nominal installed shaft-ring envelope, with a split and the two plier holes.
    x=XPAN0;y,z=SV['display'];inside=port_cylinder(14.25,x-2,x+0.1)
    ring=port_cylinder(17.75,x-1.5,x).cut(inside)
    ring=ring.cut(box(x-2,x+0.1,y-20,y,z-0.8,z+0.8))
    for sign in (-1,1):
        yz=(y-16.5,z+sign*2.7)
        ring=ring.fuse(cyl(2.2,(x-1.5,*yz),(x,*yz))).cut(cyl(1,(x-2,*yz),(x+0.1,*yz)))
    return ring.clean()


def jack_cut(x0, x1, d, flats):
    """the charge jack's shape across the panel, from x0 to x1: a circle of d with two flats 'flats' apart, facing left and right (z)"""
    jy, jz = SV['jack']
    return cyl(d / 2, (x0, jy, jz), (x1, jy, jz)).intersect(box(x0 - 1, x1 + 1, jy - d / 2 - 1, jy + d / 2 + 1, jz - flats / 2, jz + flats / 2))
# (10 Dec, the box follows the electronics; order review electrical:F6) the XT90-S pair, the storage disconnect (pulled first, plugged last), FLIES: it lies on edge at the pan in
# the passage in front of the battery (0.8 mm off it, 0.24 mm behind the returns), 0.5 mm over the pan's seal; its harness half (male) at the left end (z -50), the battery half (female, on the pack's
# leads) at the right (z 4); its four leads carry designed slack (wiring9.FLY_SLACK). With the pan off it is lifted straight down out of the box through the passage, gripped
# outside on both broad faces and pulled apart (study/hatch8.py mine_flying). For that the personal panel's bottom flange starts at the returns (FLANGE_X0): the passage is open below.
# Until 10 Dec it stood 5.8 mm over the flange, 0.80 mm from the battery and 0.24 mm from the front return: nobody could grip it
XT = dict(x0=BAT['x1'] + 0.8, x1=BAT['x1'] + 11.0, z0=-50.0, z1=4.0, zm=-23.0, y0=YFL + 3.5, y1=YFL + 24.5)          # (0.8 mm off the battery: held by its foam it moves 0.65 mm at most, hatch8 battery_hold)
FLANGE_X0 = XRET0          # (10 Dec) the personal panel's bottom flange from here forward (until 10 Dec from XPAN0 - 38 = 477.46): its rear edge in line with the returns' rear faces, so the
#   pan's seal is pressed 3 mm wide all along the front (x 483.5 to 486.5), as the returns press it beside the legs; the public panel keeps its whole flange
FUSEB = dict(x0=XRET1 + 0.6, x1=XRET1 + 20.6, y0=YFL + 12.5, y1=YFL + 32.5, z0=-45.5, z1=10.5, studs=(-32.15, -2.85))          # (4 Dec: its shelf 1 mm over the pan's front screws' nuts)



def panel_sheet(cut=False):
    """(4 Dec, PCBWay's sheet-metal rules) the front panel as one sheet bent with a 3 mm inside radius (sheet8). Face 0 = the panel's rear face, (s, h) = (y, z). The legs bend back from
    the panel's ends, the returns out to the rails, the ears back along the rails, the bottom flange back from the panel's bottom edge. Where the bottom flange meets a leg the panel has a
    corner relief (PANEL_RELIEF mm into it past both bends' tangent lines: until 4 Dec the two bends shared a corner, which no flat sheet gives); the leg goes on below its bend as an ear to the
    seal, the flange is wider behind its bend, as before. Under each ear its relief (EAR['relief']).
    cut: (10 Dec, the personal panel) the bottom flange starts at FLANGE_X0, the returns' rear faces: the passage in front of the battery is open below with the pan off (the XT90-S and XT30 fly)"""
    import sheet8 as SM
    from shapely.geometry import Polygon, Point, box as sb
    from shapely.ops import unary_union
    t = TW; yb = Y_HK; ytop = YTOP; e = EAR; rt, rd = e['relief']; c = PANEL_RELIEF
    sh = SM.Sheet(t, 'al5052', name='bay_front_panel'); r = sh.r
    face = sh.base((XPAN0, 0.0, 0.0), (0, 1, 0), (0, 0, 1), 'panel')
    legs = {sd: face.bend_at((0.0, zi), (0, sg), 90.0, False, name='leg ' + sd) for sd, sg, zi in (('left', -1, ZL_L[1]), ('right', 1, ZL_R[0]))}
    fl = face.bend_at((yb + t, 0.0), (-1, 0), 90.0, False, name='bottom flange')
    zt0, zt1, yt = ZL_L[1] + r, ZL_R[0] - r, yb + t + r                               # the panel's flat ends at these tangent lines
    g = unary_union([sb(yt + c, zt0, ytop, zt1), sb(yt, zt0 + c, yt + c, zt1 - c)])        # with its two corner reliefs
    rc = PANEL_RELIEF_R; face.outline(Polygon(g.buffer(rc, 64, join_style=2).buffer(-rc, 64).exterior.coords))          # (5 Dec) the reliefs' inner corners round, R rc
    # (4 Dec, the leak check) the flange's sides 0.5 mm from the legs' inner faces (1.2 until 4 Dec; PCBWay: flanges meeting in a corner at least 0.4 apart) and, where its rear end lies
    # on the seal, 0.5 mm from the rounds where the legs bend into the returns: the flange and the returns press the seal with no gap wider than 0.5 between them
    import math
    import numpy as np
    g0 = 0.5
    def side_edge(sg, zi):
        xc, zc, ro = XRET1 + r, zi + sg * (t + r), r + t + g0                         # the leg-to-return bend's axis; its outer round (r + t) faces the box
        ze = lambda x: zc - sg * math.sqrt(ro * ro - (x - xc) ** 2)                    # 0.5 off that round
        return [(XPAN0 - HK_LEN, ze(XRET1))] + [(x, ze(x)) for x in np.linspace(XRET1, xc, 13)] + [(XPAN0 - r - 4.0, zi - sg * g0)]
    fg = Polygon(side_edge(-1, ZL_L[1]) + side_edge(1, ZL_R[0])[::-1]).union(sb(XPAN0 - r - 4.1, zt0 + c, XPAN0 - r, zt1 - c)); fg = fg.buffer(1.0, 16, join_style=2).buffer(-1.0, 16)
    if cut:          # (10 Dec) the personal panel: the flange's rear 6 mm off, straight across from leg to leg
        fg = fg.difference(sb(XPAN0 - HK_LEN - 5.0, -200.0, FLANGE_X0, 200.0)).buffer(0)
        fg = max(getattr(fg, 'geoms', [fg]), key=lambda q: q.area)
    fl.outline(Polygon([fl.local((x, yb + t, z)) for x, z in fg.exterior.coords]).buffer(0))
    for sd, sg, zi in (('left', -1, ZL_L[1]), ('right', 1, ZL_R[0])):
        lg = legs[sd]
        q = lg.local((XRET0, 0.0, zi)); ret = lg.bend_at(q, (0, 1), 90.0, True, name='return ' + sd)          # the return out to the rail: its rear face meets the leg's inner face at XRET0
        e0 = rc; yc = yt + c; q0 = lg.local((XPAN0 - r, yc, zi))          # below its bend the leg goes on to the seal, its edge e0 off the bend line (5 Dec: rc, rounded with rc: 1 and R 1 until then)
        lgp = Polygon([lg.local((XPAN0 - r, y, zi)) for y in (yc, ytop)] + [lg.local((XRET0 + t + r, y, zi)) for y in (ytop, yb)] + [(lg.local((XPAN0 - r, yb, zi))[0], e0), (q0[0], e0)])
        lg.outline(Polygon(lgp.buffer(rc, 64, join_style=2).buffer(-rc, 64).exterior.coords))
        ear = ret.bend_at(ret.local((XRET0, 0.0, sg * (ZR0 - t))), (0, 1), 90.0, False, name='ear ' + sd)          # the ear back along the rail: the return's rear face meets its inner face
        zo_ = zi + sg * (r + t)                                                         # the return's flat: from the leg's bend (its rear face) out to the ear's
        ro = sb(yb, min(zo_, sg * (ZR0 - 1.0)), ytop, max(zo_, sg * (ZR0 - 1.0))).difference(sb(e['y0'], min(sg * (ZR0 - t - r), sg * (ZR0 + 5)), ytop + 1, max(sg * (ZR0 - t - r), sg * (ZR0 + 5))))
        ro = ro.difference(sb(e['y0'] - rt, min(sg * (ZR0 - rd), sg * (ZR0 + 5)), e['y0'], max(sg * (ZR0 - rd), sg * (ZR0 + 5)))).difference(Point(e['y0'] - rt / 2, sg * (ZR0 - rd)).buffer(rt / 2, 24))
        ret.outline(Polygon([ret.local((XRET0, y, z)) for y, z in ro.exterior.coords]).buffer(0))
        ear.outline(Polygon([ear.local((XRET0 - r, y, sg * (ZR0 - t))) for y in (e['y0'], ytop)] + [ear.local((e['x0'], y, sg * (ZR0 - t))) for y in (ytop, e['y0'])]))
    return sh


def front_panel(public=False):
    """Finished front sheet for the installed kit. Both flat patterns are developed from these solids.
    (9 Dec, panel freeze) The two panels are the same sheet: the same bends, reliefs, ears, pressed-in nuts, button hole, radio window and
    service opening (the display's Ø30.93 hole with its key notch at the top). The public panel only leaves out the personal charge jack's cut-out and (9 Dec,
    option 1: the public kit has no fuse shelf) the shelf's two holes; since 10 Dec the personal panel has no shelf holes either. The FE model's 'bayf' is the personal panel (the jack's cut-out more, so it is the weaker of the two). Converting a personal panel to the public kit: the charge carrier goes into the
    display's opening (its key in the display's notch) and the jack's cut-out is closed by the printed blank (jack_blank)."""
    yb = Y_HK; e = EAR; rt, rd = e['relief']
    sh = panel_sheet(cut=not public); p = sh.solid()          # (4 Dec) one sheet, bent with a 3 mm inside radius, corner reliefs where the bottom flange meets the legs (panel_sheet). (10 Dec) the: the flange from the returns
    for s in (-1, 1):
        for (x, y) in e['scr']: p = p.cut(cyl(pem_hole_r(e['pem']), (x, y, s * (ZR0 - TW - 1)), (x, y, s * (ZR0 + 1))))
    dy, dz = SV['display']; by_, bz = SV['button']; jy, jz = SV['jack']; wy, wz = SV['window']
    p = p.cut(cyl(PT['btn_hole'] / 2 + 0.1, (XPAN0 - 1, by_, bz), (XPAN1 + 1, by_, bz)))
    # The service opening: the display's hole in both panels (the public carrier's body is Ø29.9, its key fits the display's notch)
    radius = PT['disp_hole'] / 2 + 0.1
    p=p.cut(port_cylinder(radius,XPAN0-1,XPAN1+1))
    kw,kd=PT['disp_key'];ke=dy+PT['disp_hole']/2+kd-kw/2-0.1
    p=p.cut(box(XPAN0-1,XPAN1+1,dy,ke,dz-kw/2-0.1,dz+kw/2+0.1)).cut(cyl(kw/2+0.1,(XPAN0-1,ke,dz),(XPAN1+1,ke,dz)))
    if not public:
        p=p.cut(jack_cut(XPAN0-1,XPAN1+1,PT['jack_hole']+0.2,PT['jack_flats']+0.2))
    p = p.cut(box(XPAN0 - 1, XPAN1 + 1, wy - 9.0, wy + 9.0, wz - 20.0, wz + 20.0))
    if not public and not SOLVED_MINE:          # (10 Dec, order review made-parts:F5) the old fuse shelf's two M3 holes only in the old layout that still has the shelf (no wiring
        #   solve); the personal kit has no shelf (its main fuse lies on the switch), so the personal panel no longer has them: until 10 Dec they were cut and taped shut from inside (fsh_tape_1)
        for (x, y) in FSH_BOLTS: p = p.cut(cyl(CLR[3] / 2, (x, y, ZL_L[0] - 1), (x, y, ZL_L[1] + 1)))
    for (x, z) in HATCH['front']: p = p.cut(cyl(pem_hole_r('CLS-M5-2'), (x, yb - 1, z), (x, yb + TW + 1, z)))
    file = 'bay_front_panel_public' if public else 'bay_front_panel'
    equipment = 'public charging equipment, power button (in its printed guard) and receiver window' if public else 'as the stress runs model it: one cut-out more than the panel the board is built with (bay_front_panel_public) and its bottom flange from the returns, the weaker of the two; never made'
    pp = Part('bayf@public' if public else 'bayf', 'Bay front panel (3 mm 5052-H32, laser + 7 bends, inside R 3, 6 pressed-in nuts CLS-M5-2), ' + equipment,
              'rear', 'bayfront', p.clean(), mat='al5052', color=COL['sheet'], file=file, proc='LASER+BEND', bend=dict(kind='omega', n=7),
              allow=['display','button','dcjack','pub_carrier','win','fshelf'])
    pp.sheet = sh
    return pp


def make_panel():
    PARTS.append(front_panel())
    e = EAR
    for sd, s, rl in MID.both('rear'):
        for k, (x, y) in enumerate(e['scr']):
            pid = 'peme_%s%d' % (sd, k)
            add(pid, 'Self-clinching nut PEM %s (pressed in by the shop)' % e['pem'], 'rear', 'pem5', pem_nut(e['pem'], (x, y, s * (ZR0 - TW)), (0, 0, -s)), mat='steel', mass=0.002, color=COL['steel'],
                proc='BUY', allow=['bayf'])
            rl.hole(x, y, CLR[5], 'clr5')
            w5 = fastener('washer', 5, loc=at(x, y, s * ZR1, (0, 0, s)), body='rear', bom='washerM5', into=[rl.id])
            fastener('shcs', 5, 16, loc=at(x, y, s * (ZR1 + 1.0), (0, 0, s)), body='rear', into=[rl.id, 'bayf', w5.id, pid], holes={rl.id: 'clr', 'bayf': 'pem'})
    # the pan's four thumb screws: into pressed-in nuts in the hatch lugs on the bulkhead's back (cad8_rear) and in the front panel's flange
    (hd_, hh), (ro, ri, rt), Ls = HATCH['head'], HATCH['rub'], HATCH['Ls']; k = 0
    for host_, xz, t in ((lambda z: 'lug_l' if z < 0 else 'lug_r', HATCH['rear'], REAR.LUG['t']), (lambda z: 'bayf', HATCH['front'], TW)):
        for (x, z) in xz:
            k += 1; pid = 'pemh_%d' % k; host = host_(z)
            add(pid, 'Self-clinching nut PEM CLS-M5-2 (pressed in by the shop)', 'rear', 'pem5', pem_nut('CLS-M5-2', (x, Y_HK + t, z), (0, 1, 0)), mat='steel', mass=0.002, color=COL['steel'], proc='BUY', allow=[host])
            sleeve('rubb_%d' % k, 'Rubber washer M5 (%.1f × %.0f × %.0f, EPDM or neoprene), between the pan and the lug or flange: sets the gap and seals the screw\'s hole' % (ri, ro, rt), 'rear', (x, YKB + PAN_T, z), (0, 1, 0), SEAL['gap'], ro, ri, 'rubberM5',
                   allow=['pan', host], mass=0.0006, color=COL['rubber'], mat='rubber')
            y0 = YKB - hh; th = cyl(hd_ / 2, (x, y0, z), (x, y0 + hh, z)).fuse(cyl(2.35, (x, y0 + hh, z), (x, y0 + hh + Ls, z)))
            add('thumb_%d' % k, 'Thumb screw DIN 653 M5 × %.0f (knurled, Ø%.0f): holds the belly pan, no tools' % (Ls, hd_), 'rear', 'thumbM5', th, mat='steel', mass=0.014, color=COL['steel'], proc='BUY',
                allow=['pan', host, pid, 'rubb_%d' % k])


def make_sides():
    """the box's two side plates (2 mm 5052-H32, flat, the same part turned over): on the rails' inner faces, 1.1 mm off them on double-sided tape (it seals; screws hold them), down to the pan's seal.
    The bulkhead's and the front panel's ears are in the way above y 100: there the plate stops before them (the seams get sealing tape inside). Below the rail it goes back past the bulkhead's end, which
    stops 0.5 mm before it: its straight lower edge closes the box's rear corners and the motor leads' pocket."""
    from shapely.geometry import box as sb
    x0, x1 = BX0 - 1.0 + 0.5, XRET0 - 0.5; g = sb(x0, Y_HK, x1, Y_BOX).difference(sb(EAR['x0'] - 1.0, EAR['y0'] - 0.8, x1 + 5.0, YDU + 5.0)).union(sb(SIDE['x0'], Y_HK, x1, EAR['y0'] - 0.8))
    g = g.buffer(1.0, 8).buffer(-1.0, 8).buffer(-0.8, 8).buffer(0.8, 8)          # its inside corners R1
    pl = {}
    for side, z0 in (('l', -SIDE_IN - SIDE['t']), ('r', SIDE_IN)):
        pl[side] = Plate('side_' + side, 'Battery box side plate (2 mm 5052-H32, cut flat; left and right the same): closes the box beside the rail, down to the pan\'s seal; the left one carries the controller and the switch',
                         'rear', g, (0, 0, z0), EX_, EY_, SIDE['t'], mat='al5052', color=COL['sheet'], file='bay_side_plate', bom='bayside')
        sg = -1.0 if side == 'l' else 1.0; zs = sorted((sg * ZR0, sg * (SIDE_IN + SIDE['t'])))
        add('tape_' + side, 'Double-sided tape 1.1 × 19 mm (3M VHB 5952F) between the side plate and the rail: it seals; the screws hold the plate', 'rear', 'vhb', box(x0 + 1.0, EAR['x0'] - 2.0, 100.4, 119.4, *zs),
            mass=0.003, color=COL['white'], proc='BUY', flex=True, allow=['side_' + side, 'rail_r' + side])
    return pl


def relief_end(sg):
    """(5 Dec) the centre (y, z) of the round end of the front panel's corner relief on side sg (panel_sheet: PANEL_RELIEF past both bends' tangent lines, its inner corner round, R PANEL_RELIEF_R)"""
    zi = ZL_L[1] if sg < 0 else ZL_R[0]
    return Y_HK + TW + 3.0 + PANEL_RELIEF - PANEL_RELIEF_R, zi - sg * (3.0 + PANEL_RELIEF - PANEL_RELIEF_R)


def make_seals():
    """what else keeps water out: the foam strip on top of the walls, and the aluminium-faced butyl tape inside, over every seam and bend slot (cut from a 50 mm roll). The tape in the front left corner goes on before the switch, whose own tape ends 14 mm earlier. Soft: not checked for clashes with each other"""
    w, y0, n = TOPS['w'] / 2, Y_BOX, 0;          # (4 Dec: over the side walls the strip is 3.7 wide, z 84.3..88: on the side plate's edge and the tape's gap; the public controller stands 0.4 mm inside it)
    xb, xr, xp = REAR.BULK_X0 + REAR.T_BULK / 2, (XRET0 + XRET1) / 2, (XPAN0 + XPAN1) / 2; zl, zr = sum(ZL_L) / 2, sum(ZL_R) / 2
    walls = ['bulk_r', 'bayf', 'side_l', 'side_r', 'deck_r']; soft = dict(color=COL['rubber'], flex=True, proc='BUY')
    s = box(xb - w, xb + w, y0, YDU, -ZR0, ZR0).fuse(box(xp - w, xp + w, y0, YDU, zl - w, zr + w))
    for sg in (-1, 1):
        zi = zl if sg < 0 else zr
        s = s.fuse(box(xb, xr, y0, YDU, *sorted((sg * ZR0, sg * (ZR0 - 3.7))))).fuse(box(xr - w, xr + w, y0, YDU, *sorted((zi - sg * w, sg * ZR0)))).fuse(box(xr - w, xp, y0, YDU, zi - w, zi + w))
    add('seal_top', 'Foam strip 10 × 2 (closed-cell EPDM or neoprene, self-adhesive) on the top edges of the box\'s walls: the deck squeezes it to %.1f' % TOPS['gap'], 'rear', 'foamstrip', s.clean(), mat='rubber', mass=0.004, allow=walls, **soft)
    t, xi, zi_, ye = TAPE_T, REAR.BULK_X0 + REAR.T_BULK, SIDE_IN, EAR['y0']; P = []
    for sg in (-1, 1):
        b = lambda x0, x1, y0, y1, a, c: box(x0, x1, y0, y1, *sorted((sg * a, sg * c)))
        P.append(('rear corner, over the bulkhead\'s 10 mm slot and the heads of the hatch lug\'s two M3 screws', b(xi, xi + t, Y_HK + 0.1, Y_BOX, 71.0, zi_).fuse(b(xi, xi + 11.5, Y_HK + 0.1, Y_BOX, zi_ - t, zi_))
                  .fuse(b(xi, xi + t, REAR.LUG['lr'[sg > 0]]['scr'][0][0] - 5.0, Y_BOX, REAR.LUG['lr'[sg > 0]]['scr'][0][1] - 4.5, 71.5))))          # (4 Dec: over the lug's screws, above the grommet)
        # (9 Dec) every piece starts 0.1 mm over the hatch seal's top (Y_HK): below it the seal itself closes the seam (until 9 Dec the piece on the side
        # plate went down to y 89, through the seal: 142 mm3 in the assembly guide's hatch steps)
        P.append(('front corner, over the front panel\'s 5 mm slot and the ear\'s edges', b(XRET0 - t, XRET0, Y_HK + 0.1, ye + 8.0, 66.0, ZR0 - TW).fuse(b(EAR['x0'] - 13.0, XRET0, max(ye - 12.0, Y_HK + 0.1), ye - 0.4, zi_ - t, zi_))
                  .fuse(b(EAR['x0'] - 13.0, EAR['x0'] - 0.4, ye - 1.0, Y_BOX, zi_ - t, zi_)).fuse(b(EAR['x0'] - 1.0, XRET0, ye - 1.0, ye + 8.0, zi_ - t, ZR0 - TW)).fuse(b(EAR['x0'] - 1.0, EAR['x0'] + 6.5, ye - 1.0, Y_BOX, zi_ - t, ZR0 - TW))))
        leg = -ZL_L[1] if sg < 0 else ZL_R[0]
        hr = Y_HK + TW + 3.0 + PANEL_RELIEF + 2.0 - (Y_HK + TW)          # (4 Dec) over the panel's corner relief, 2 mm past its top
        wr = max(11.0, 3.0 + PANEL_RELIEF + 2.0)                          # (5 Dec) and 2 mm past its inner edge (the larger round-ended relief)
        side = b(XRET1 + 0.5, XPAN0 - 2.5, Y_HK + TW, Y_HK + TW + max(9.0, hr), leg - t, leg); face = b(XPAN0 - t, XPAN0, Y_HK + TW, Y_HK + TW + hr, leg - wr, leg)
        if sg < 0:          # (5 Dec) the left one clears the fuse shelf's lower M3 bolt and the radio window's frame: on the leg it is 9 mm tall back from 2 mm behind its relief's 2 mm overlap (the bolt,
            #   y 107.75, passes through the leg 5.5 mm further back); on the panel its inner top corner is round, R 2 more than the relief's round end, about the same centre: still 2 mm over
            #   the relief all round, 0.3 mm clear of the frame (make_window cuts the frame's corner to match)
            xs = XPAN0 - 3.0 - PANEL_RELIEF_R - 4.0; yc, zc = relief_end(sg); rt = PANEL_RELIEF_R + 2.0
            side = b(XRET1 + 0.5, xs, Y_HK + TW, Y_HK + TW + 9.0, leg - t, leg).fuse(b(xs, XPAN0 - 2.5, Y_HK + TW, Y_HK + TW + max(9.0, hr), leg - t, leg))
            face = face.cut(box(XPAN0 - t - 1.0, XPAN0 + 1.0, yc, yc + rt + 1.0, zc, zc + rt + 1.0).cut(cyl(rt, (XPAN0 - t - 2.0, yc, zc), (XPAN0 + 2.0, yc, zc))))
        P.append(('front panel\'s bottom flange, beside its leg, and its corner relief', b(XRET1 + 0.5, XPAN0, Y_HK + TW, Y_HK + TW + t, leg - wr, leg).fuse(side).fuse(b(XPAN0 - 3.0, XPAN0, Y_HK + TW, Y_HK + TW + hr, leg - t, leg))
                  .fuse(face)))
    # (10 Dec, made-parts:F5) no tape patch over the old fuse shelf's holes (fsh_tape_1): the personal panel has no such holes any more (front_panel)
    heads = [h['fid'] for h in HOLES if set(h['parts']) & {'lug_l', 'lug_r'}]          # (4 Dec) the hatch lugs' M3 heads inside the box: the soft tape goes on over them
    for k, (nm, sh) in enumerate(P):
        add('seal_t%d' % (k + 1), 'Sealing tape (butyl with an aluminium face, 1.5 mm, from a 50 mm roll): %s' % nm, 'rear', 'sealtape', sh.clean(), mat='rubber', mass=round(sh.Volume() * 1.5e-6, 4), color=COL['alu'], flex=True, proc='BUY',
            allow=walls + ['w_' + q['id'] for q in WIRES] + ['w_bul', 'w_bul_a', 'w_bul_b', 'w_bul_c', 'antispark', 'seal_pan', 'seal_top', 'grommet', 'pemh_3', 'pemh_4', 'fshelf', 'fuseblk', 'rail_rl', 'rail_rr', 'tape_l', 'tape_r'] + ['peme_%s%d' % q for q in ((a, c) for a in 'lr' for c in (0, 1))] + heads)


def make_window():
    wy, wz = SV['window']; yc, zc = relief_end(-1)
    w = box(XPAN0 - 2.0, XPAN0, wy - 10.9, wy + 10.9, wz - 22.8, wz + 22.8).cut(cyl(PANEL_RELIEF_R + 2.3, (XPAN0 - 3.0, yc, zc), (XPAN0 + 1.0, yc, zc)))          # (5 Dec) its lower left corner cut round
    #   the corner tape's round corner (seal_t3), 0.3 mm clear: it still covers its cut-out by 1.9, 2.08 at that corner
    add('win', 'Radio window (3D-printed PA12, 2 mm: radio passes through it), stuck behind the 40 × 18 cut-out; the receiver sits on it. Carries no riding load', 'rear', 'window',
        w, mat='pa12', mass=0.003, color=COL['print'], proc='PRINT', file='radio_window', allow=['bayf', 'rx'])          # (4 Dec: 21.8 tall, not 23: the 3 mm pan raised the flange's tape into it; it still covers its cut-out by 1.9)






















# ------------------------------------------------------------------ wiring harness (swept tubes along routed polylines)
WIRES = []


def wire_solid(pts, od, bend=None, splice=False, name='wire'):
    """one lead along a polyline with rounded corners ('splice': a short soldered stub, drawn with sharp ones): (solid, route length, bend radius)"""
    path = cq.Wire.makePolygon([V(*p) for p in pts]); r_b = max(bend or max(od * 2.5, 6.0), 0.55 * od)
    try:
        if len(pts) > 2 and not splice: path = path.fillet(r_b)
    except Exception:
        raise RuntimeError('wire %s: its corners leave no room for bends of %.1f mm' % (name, r_b))
    prof = cq.Wire.makeCircle(od / 2, V(*pts[0]), V(*[pts[1][i] - pts[0][i] for i in range(3)]))
    try:
        solid = cq.Solid.sweep(prof, [], path, transition='round'); assert solid.isValid()
        bb, lo_, hi_ = solid.BoundingBox(), [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]
        for i_, (a_, b_) in enumerate(((bb.xmin, bb.xmax), (bb.ymin, bb.ymax), (bb.zmin, bb.zmax))): assert a_ > lo_[i_] - od - 1.0 and b_ < hi_[i_] + od + 1.0
        MS.to_manifold(solid)                                              # (a sweep can be 'valid' and still have no watertight mesh)
    except Exception:
        n_ = max(8, int(path.Length() / 1.0)); solid = MS.to_solid(MS.tube([path.positionAt(k / n_).toTuple() for k in range(n_ + 1)], od, 20))
    return solid, path.Length(), r_b


def wire(wid, name, pts, od, color, spec, frm, to, allow, bend=None, body='rear', splice=False, cond=None):
    """one lead (or a bundle of 'od') along a polyline; cond: the outside diameter of one of its wires (study/cables8.py checks every bend against it)"""
    solid, Lp, r_b = wire_solid(pts, od, bend, splice, wid)
    WIRES.append(dict(id=wid, name=name, spec=spec, frm=frm, to=to, od_mm=od, cond_mm=cond or od, splice=splice, route_mm=round(Lp), cut_mm=int(math.ceil(Lp * 1.12 / 10.0) * 10), bend_r=r_b,
                      pts=[[round(float(c), 2) for c in q] for q in pts]))
    add('w_' + wid, name, body, 'wiring', solid, mass=None, color=color, flex=True, proc='HARNESS', allow=allow)


BULLETS = ('w_bul_a', 'w_bul_b', 'w_bul_c')          # (9 Dec: the solver names its parts by their CAD ids; the bullet pairs are three parts)






def make_motor_leads_and_grommet():
    """the motor's leads outside the box (gland to grommet) and the grommet: the same in both layouts"""
    gx, gy, gz = REAR.GLAND_TIP; gd = REAR.GLAND_DIR
    gx_, gy_, gz_ = REAR.BULK_X0, REAR.GROM_Y, REAR.GROM_Z
    mot = [(gx - gd[0] * 5.0, gy - gd[1] * 5.0, gz), (gx + gd[0] * 1.0, gy + gd[1] * 1.0, gz), (292.3, 88.0, -13.0), (292.1, 87.8, -24.5), (284.0, 89.5, -36.0), (284.5, 103.0, -48.0), (gx_ - 7.0, gy_, gz_), (gx_ + 5.0, gy_, gz_)]
    wire('mot', 'Motor leads (3 phases twisted + the sensor cable beside them), cut to length: gland → bulkhead grommet', mot, 9.0, COL['blk'], '3 × 12 AWG + 6-wire sensor (the motor leads)', 'motor gland', 'grommet',
         ['motor', 'grommet'] + ['w_' + w for w in (SOLVED_MINE or {}).get('wires', {})], bend=5.0, cond=4.2)
    g_, gr = GROM, REAR.GROM_R
    tr = cyl(gr + 2.2, (g_[0] - 1.5, g_[1], g_[2]), (g_[0] + REAR.T_BULK + 1.5, g_[1], g_[2])).cut(cyl(4.3, (g_[0] - 3, g_[1], g_[2]), (g_[0] + 9, g_[1], g_[2])))
    tr = tr.cut(cyl(gr + 5, (g_[0], g_[1], g_[2]), (g_[0] + REAR.T_BULK, g_[1], g_[2])).cut(cyl(gr, (g_[0] - 1, g_[1], g_[2]), (g_[0] + REAR.T_BULK + 1, g_[1], g_[2]))))
    add('grommet', ('Closed rubber grommet for a Ø20.5 hole (M20) in 3 mm sheet: pierce it with an awl, smaller than the leads, at the corners of a 6 mm square, and push the leads '
                    'through one by one: the sensor cable at the top corner on the controller\'s side, under it phase C, the other two on the battery\'s side') if SOLVED_MINE else
                   'Closed rubber grommet for a Ø20.5 hole (M20) in 3 mm sheet: pierce it with an awl, smaller than the leads, and push the three motor leads and the sensor lead through one by one', 'rear', 'blindgrommet', tr.clean(), mat='rubber', mass=0.004, color=COL['rubber'], proc='BUY',
        allow=['bulk_r', 'w_mot'] + ['w_' + w for w in (SOLVED_MINE or {}).get('wires', {})] + ['w_mot_a', 'w_mot_b', 'w_mot_c', 'w_mot_s'])




def solved_wire(points, radii, od):
    """a route from the wiring solver (v10/wiring: straight runs joined by circular bends of the given radii) as a solid: (solid, length)"""
    import os as _os, sys as _sys
    _sys.path.insert(0, _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), '..'))
    from wiring import geometry as G
    P = np.asarray(points, float); R = np.asarray(radii, float)
    secs = G.sections(P, R) if len(P) > 2 else [('L', P[0], P[-1])]
    try:
        edges = [cq.Edge.makeLine(V(*s[1]), V(*s[2])) if s[0] == 'L' else cq.Edge.makeThreePointArc(V(*s[1]), V(*s[2]), V(*s[3])) for s in secs]
        path = cq.Wire.assembleEdges(edges)
        prof = cq.Wire.makeCircle(od / 2, V(*P[0]), V(*(P[1] - P[0])))
        solid = cq.Solid.sweep(prof, [], path, transition='round'); assert solid.isValid()
        MS.to_manifold(solid)
    except Exception:
        S, _ = G.sample(secs, 0.5)
        solid = MS.to_solid(MS.tube(S, od, 20))
    return solid, G.length(secs)


def build_bay():
    """(the public board) the bay with the public kit: the front panel the stress runs model (front_panel: the board is built with the public panel,
    cad8_public), the radio window and the remote's receiver, the side plates with their fixings, the motor leads and their grommet, the seals.
    The public kit's own parts and wires are cad8_public's (study/public_kit.py, cables8.py, hatch8.py, heat8.py and leaks8.py check them)"""
    make_panel(); make_window(); make_receiver(); make_side_fixings(make_sides()); make_motor_leads_and_grommet(); make_seals()
def make_receiver():
    """the remote's receiver (the Flipsky VX3's, cad8_public's order line public:remote), stuck on the radio window"""
    wy, wz = SV['window']
    add('rx', 'Remote receiver (the Flipsky VX3\'s; its size is not published: it must fit the 43 × 20 × 5 room): stuck on the window, its antenna behind the acrylic', 'rear', 'rx',
        box(XPAN0 - 7.0, XPAN0 - 2.0, wy - 10.0, wy + 10.0, wz - 21.5, wz + 21.5), mass=0.01, color=COL['purple'], proc='REUSE', allow=['win'])


def make_side_fixings(sides):
    """both side plates held by their own two M5 (heads inside), through the rails, at VESC_SCREWS: a hardened M5 washer between each plate and its rail
    carries the clamp; on the right a second piece of the box's VHB (tape_r2, with Ø12 holes round the washers) fills the rest of the 1.1 mm gap (on the
    left the controller's pad behind the plate fills it: cad8_public pad_1)"""
    v = VESC; rl, rr = MID.rail('rear', 'l'), MID.rail('rear', 'r')
    xs0, xs1 = v['x0'] + 2.5, v['x1'] - 2.5
    yc_ = VESC_SCREWS[0][1]; vf = box(xs0, xs1, yc_ - 9.5, yc_ + 9.5, SIDE_IN + SIDE['t'], ZR0)
    for (x, y) in VESC_SCREWS:
        vf = vf.cut(cyl(SPACER_HOLE / 2.0, (x, y, SIDE_IN), (x, y, ZR0 + 1.0)))
    add('tape_r2', 'Double-sided tape 1.1 × 19 mm (3M VHB 5952F, from the same roll), %.0f mm long with two Ø%g holes (punched): between the right side plate and the rail, round the M5 spacer '
        'washers of the plate\'s two M5 above its first tape; it fills the rest of the 1.1 mm gap, the washers carry the screws\' clamp' % (xs1 - xs0, SPACER_HOLE), 'rear', 'vhb', vf.clean(),
        mass=0.002, color=COL['white'], proc='BUY', flex=True, allow=['side_r', 'rail_rr'])
    for (x, y) in VESC_SCREWS:
        for q in (rl, rr): q.hole(x, y, CLR[5], 'clr')
        for s_ in sides.values(): s_.hole(x, y, CLR[5], 'clr')
        for side, sg, plate, rail in (('l', -1.0, 'side_l', 'rail_rl'), ('r', 1.0, 'side_r', 'rail_rr')):
            b5 = fastener('bhcs', 5, 25, loc=at(x, y, sg * SIDE_IN, (0, 0, -sg)), body='rear', into=[plate, rail], holes={plate: 'clr', rail: 'clr'}); HOLES[-1]['nut'] = True
            fastener('washer', 5, loc=at(x, y, sg * (SIDE_IN + SIDE['t']), (0, 0, sg)), body='rear', bom='washerM5', into=[b5.id, plate, rail] + (['tape_r2'] if side == 'r' else []))
            wr = fastener('washer', 5, loc=at(x, y, sg * ZR1, (0, 0, sg)), body='rear', bom='washerM5', into=[b5.id, rail])
            fastener('nyloc', 5, loc=at(x, y, sg * (ZR1 + L.DIN125[5][2]), (0, 0, sg)), body='rear', bom='nylocM5', into=[b5.id, wr.id])


