"""wiring9.py - the V9 battery box as a wiring design for the generic solver (v10/wiring): what stays (obstacles, from
the CAD), where parts may sit (the box's walls, the deck, the nose shelf), the bought parts with their real sizes and
pins, and the wires. One design per kit:
  public  - design_public(battery, switch): the public kit's Ubox (where the kit has it), its real lead exits, the four packs
            or S1, and the Flipsky switch in either version or none (option 1); study/wiring8.py fit / s1width / public.
Obstacles: every part of the CAD that stays, as meshes, except fasteners and pressed-in nuts, which are their exact boxes.
The solved layout is kept in model/wiring/<kit>.json (study/wiring8.py writes it and checks it is current); the CAD
reads it (cad8_bay) so the board is built from the solver's placement and routes."""
import json
import math
import os
import sys
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..'))
SOLVED = os.path.join(HERE, 'wiring')

# the space the solver works in: the bay (bulkhead to front returns) and the nose (returns to the front panel)
BOUNDS = [[300.0, 88.0, -86.5], [519.0, 151.0, 86.5]]

# bought parts (sizes and pins are from the listings recorded in cad8_bay / cad8_public / sourcing8; local frame: x in [0, L],
# y in [0, W], z in [0, H], the base z = 0 on the mounting surface)
HD75 = dict(name='Controller VESC HD75 (57.5 x 45.75 x 19 measured), on the hook-and-loop (about 4 mm)', label='HD75', size=[57.5, 45.75, 19.0],
            role='controller', color='#2a7a3a',
            # (local x from the power end to the phase end, y across (its pins where the layout of 4 Dec had them when the power end faces forward), z up from the base)
            pins={'B+': dict(at=[0, 31.95, 11.5], dir=[-1, 0, 0], label='B+ (lead)'), 'B-': dict(at=[0, 25.55, 11.5], dir=[-1, 0, 0], label='B- (lead)'),
                  'COMM': dict(at=[0, 9.75, 18.0], dir=[-1, 0, 0], label='COMM (JST-PH, top edge)'),
                  'A': dict(at=[57.5, 26.75, 9.5], dir=[1, 0, 0], label='phase A', stub_mm=1.0), 'B': dict(at=[57.5, 22.75, 9.5], dir=[1, 0, 0], label='phase B', stub_mm=1.0),
                  'C': dict(at=[57.5, 18.75, 9.5], dir=[1, 0, 0], label='phase C', stub_mm=1.0), 'S': dict(at=[57.5, 7.75, 9.5], dir=[1, 0, 0], label='sensor (JST-PH)')})
SWITCH_PRO_ALU = dict(name='Anti-spark switch Flipsky Pro V3.0 (aluminium PCB, 85 x 45 x 17.5)', label='SWITCH', size=[85.0, 45.0, 17.5], role='switch',
                      color='#4a4a4a',
                      pins={'IN+': dict(at=[85, 33, 11.5], dir=[1, 0, 0], label='IN +'), 'IN-': dict(at=[85, 12, 11.5], dir=[1, 0, 0], label='IN -'),
                            'OUT+': dict(at=[0, 12, 11.5], dir=[-1, 0, 0], label='OUT +'), 'OUT-': dict(at=[0, 33, 11.5], dir=[-1, 0, 0], label='OUT -'),
                            # (10 Dec, order review electrical:F4) the switch has no display port (from photos: only the 5-pin button port near the IN end): the display
                            # is fed from a tap at the OUT end, a 22 AWG pair soldered into the W6 / W7 joints (switch OUT to the HD75), its fuse right after the tap
                            # (10 Dec) with the main fuse holder standing capped on the lid, no run of this lead near the tap has room for the display's fuse (Ø7 x 24; a search of
                            #   every straight run of the 14:28 solve; a tap low in the gap beside the HD75 took W4's only way under the switch): the fuse is an item of W13 (inline)
                            'T': dict(at=[6, 40, 17.5], dir=[0, 0, 1], label='display tap (2 x 22 AWG up from the W6 / W7 joints at the OUT end; its fuse in the +)', stub_mm=5.0),
                            'BTN': dict(at=[70, 40, 17.5], dir=[0, 0, 1], label='button port', stub_mm=5.0)})          # (their plugs stand about 5 mm on the lid: estimated, measure on arrival; 12.8 mm to the battery)
XT90 = dict(name='XT90-S pair (battery half + harness half, mated)', label='XT90-S', size=[54.0, 21.0, 10.2], role='connector', color='#e0b000',
            pins={'b+': dict(at=[0, 15, 5.1], dir=[-1, 0, 0], label='battery +'), 'b-': dict(at=[0, 6, 5.1], dir=[-1, 0, 0], label='battery -'),
                  'h+': dict(at=[54, 15, 5.1], dir=[1, 0, 0], label='harness +'), 'h-': dict(at=[54, 6, 5.1], dir=[1, 0, 0], label='harness -')})
MIDI = dict(name='Main fuse: Victron MIDI fuse holder CIP000050001 (51.4 x 29.4 x 25.1, Victron dimension drawing) + MIDI 50 A / 58 V', label='F MAIN',
            size=[51.4, 29.4, 25.1], role='protection', color='#c0392b',
            pins={'in': dict(at=[0, 14.7, 12.5], dir=[-1, 0, 0], label='in', stub_mm=0.5), 'out': dict(at=[51.4, 14.7, 12.5], dir=[1, 0, 0], label='out', stub_mm=0.5)})

LPX = dict(name='Main fuse: Optifuse LPX-01B-8R in-line MAXI holder (125 V DC, 50 A on its 8 AWG leads; 79.5 x 12 x 32 with its splash cap OFF, as the personal kit fits it: 53 tall with the cap on, data sheet Rev F 11/2026) '
                '+ Littelfuse 0999050.ZXN MAXI 58V 50 A', label='F MAIN', size=[79.5, 12.0, 32.0], role='protection', color='#c0392b',
           pins={'in': dict(at=[0, 6.0, 6.0], dir=[-1, 0, 0], label='in (8 AWG lead)', stub_mm=0.5), 'out': dict(at=[79.5, 6.0, 6.0], dir=[1, 0, 0], label='out (8 AWG lead)', stub_mm=0.5)},
           keepclear=[dict(box=[[19.0, -2.0, 32.0], [61.0, 14.0, 42.0]], why='its cap comes off upwards to change the fuse')])
LPM = dict(name='Fuse: Optifuse LPM-01B-12Y in-line MINI holder (125 V DC by its maker, 30 A on 12 AWG leads, IP65, 40.5 x 27.4 x 11 by its data sheet) + Littelfuse 0997030.WXN MINI 30 A / 58 V',
           label='F', size=[40.5, 11.0, 27.4], role='protection', color='#c0392b',
           pins={'in': dict(at=[0, 5.5, 6.0], dir=[-1, 0, 0], label='in (12 AWG lead)', stub_mm=1.0), 'out': dict(at=[40.5, 5.5, 6.0], dir=[1, 0, 0], label='out (12 AWG lead)', stub_mm=1.0)})
# (10 Dec, order review hardware:F1 / electrical:F1) the charge lead's 5 A fuse (the design always had it; nothing bought it, nothing drew it): Littelfuse MINI 58V 0997005.WXN (58 V DC)
# in an Optifuse LPM-01B-18R in-line holder (integration, 10 Dec: ONE part, the order line 'chargefuse'; red 18 AWG leads, 4 in, the gauge of the pack's charge leads). Optifuse's
# LPM-01 data sheet (Rev E 10/2025, read 10 Dec 2026: optifuse.com/optifuse_ecommerce_tools/datasheets/LPM-01.pdf) has ONE drawing for the series, the body the same for every lead
# gauge (LPM-01 B 12/14/16/18 R/Y/OR/B): 40.5 long between its lead ends, 11 wide, 24.6 tall with its cap on; 125 V DC, IP65; 18 AWG leads 10 A. Its cap comes off upwards.
# (electrical:F4: the display's fuse has no holder: next to its tap there is no room for one; see W13)
LPM_FH = dict(name='', label='F', size=[40.5, 11.0, 24.6], role='protection', color='#c0392b',
              pins={'in': dict(at=[0, 5.5, 6.0], dir=[-1, 0, 0], label='in (its 18 AWG lead)', stub_mm=1.0), 'out': dict(at=[40.5, 5.5, 6.0], dir=[1, 0, 0], label='out (its 18 AWG lead)', stub_mm=1.0)},
              keepclear=[dict(box=[[8.0, -1.0, 24.6], [32.5, 12.0, 30.6]], why='its cap comes off upwards to change the fuse')])
FUSE_CHG = dict(LPM_FH, name='Charge fuse: Littelfuse 0997005.WXN (MINI 58V, 5 A) in an Optifuse LPM-01B-18R in-line holder (18 AWG leads), in the BMS charge + lead', label='F CHG')
# (10 Dec, the box follows the electronics; given level 2: the main fuse holder WITH its splash cap) Optifuse's LPX-01 data sheet (Rev F 11/2026, read 10 Dec 2026,
# optifuse.com/optifuse_ecommerce_tools/datasheets/LPX-01.pdf): the body 79.5 long, 11.7 wide, 32 tall with the cap off; with the cap on 53 tall (2.09 in), the cap 12 wide
# (0.47 in) and 44.7 long (1.76 in), centred on the body, its strap looping out at one end of the cap; the cap alone is 34.4 tall, so it slides 13.4 mm over the body's socket.
# Drawn: the body 79.5 x 12 x 32 and the cap 44.7 + 7 (its strap, at the cap's rear end) x 12 x 21 on top
LPX_CAP = dict(body=(79.5, 12.0, 32.0), cap=(44.7, 12.0, 21.0), strap=7.0, over=13.4)
FUSE_Y0 = 92.0          # (10 Dec) the holder's base: 3 mm over the pan, its cap's top 5 mm under the deck (y 145 against 150); a 2 mm foam stop 1 mm under it (cad8_bay). Its
#   leads leave its ends 6 mm up (y 98): W4 runs back under the HD75 (its underside at y 102) and the switch (102.5) with 1 mm to spare (a first solve with the base at 94: no path)
# (10 Dec, W15 must be parted without a soldering iron, given level 1/2: the pack comes out) an Amass XT30U pair in the charge leads, female on the pack side: Amass's
# drawing in the XT30U manual (Rotorama, read 10 Dec 2026): the mated pair 20.1 +/- 0.5 long, 10.2 +/- 0.3 tall; 20 A (16 AWG), 80 V DC, IP40 (inside the sealed box). Drawn
# 20.6 x 10.5 x 5.6 (its thickness about 5.2: estimated, measure on arrival). It flies, like the XT90-S: at the pan in the passage in front of the battery, lifted out of the
# box on its leads to be parted (study/hatch8.py)
XT30 = dict(name='XT30U pair (Amass XT30U-F, the pack half + XT30U-M, the harness half; 20 A, 80 V DC)', label='XT30', size=[20.6, 10.5, 5.6], role='connector', color='#e0b000',
            pins={'f': dict(at=[0.0, 5.25, 2.8], dir=[-1, 0, 0], label='female (the pack\'s charge leads)', stub_mm=1.0),
                  'm': dict(at=[20.6, 5.25, 2.8], dir=[1, 0, 0], label='male (to the charge fuse)', stub_mm=1.0)})
FLY_SLACK = 25.0          # (10 Dec) mm of designed slack in each lead of a flying disconnect (cut longer than its route, laid as a bow above it): study/hatch8.py checks the lift
IN_STUB = 15          # (11 Dec) mm of an in-line holder's own lead kept for a joint to a thinner wire that runs the route (W15c): 7 stripped for the joint, 8 to the holder's body
W10 = dict(gauge='10 AWG', od_mm=5.0, bend_mm=5.0, bend_pref_mm=7.0, current_A=40.0)
W8 = dict(gauge='8 AWG', od_mm=6.0, bend_mm=6.0, bend_pref_mm=8.0, current_A=50.0, max_length_mm=150.0)          # (the LPX-01B-8R's own 6 inch leads; 6 mm over the insulation estimated: measure on arrival)
W12 = dict(gauge='12 AWG', od_mm=4.2, bend_mm=4.2, bend_pref_mm=6.0, current_A=40.0)


def _cad():
    import cad8
    return cad8.build()


def _mesh(shape):
    import collide8 as C
    sols = C.tess(shape, 0.08, 0.3)
    V, F, n = [], [], 0
    for v, t in sols:
        V.append(np.asarray(v, float)); F.append(np.asarray(t, np.int64) + n); n += len(v)
    if not V:
        return None
    return np.vstack(V), np.vstack(F)


def _inside(b):
    (x0, y0, z0), (x1, y1, z1) = BOUNDS
    return b.xmax > x0 and b.xmin < x1 and b.ymax > y0 and b.ymin < y1 and b.zmax > z0 and b.zmin < z1


def cad_key(extra=''):
    """a fingerprint of the CAD sources (not this file): the obstacle meshes are cached under it"""
    import glob, hashlib
    h = hashlib.sha256(extra.encode())
    for f in sorted(glob.glob(os.path.join(HERE, '*.py'))):
        if os.path.basename(f) in ('wiring9.py', 'sourcing8.py', 'fea8.py', 'fem8.py'):
            continue
        h.update(open(f, 'rb').read())
    return h.hexdigest()[:16]


def cached(name, fn):
    """fn() once per CAD version (out/wiring/_cache)"""
    import pickle
    d = os.path.join(HERE, '..', 'out', 'wiring', '_cache'); os.makedirs(d, exist_ok=True)
    p = os.path.join(d, '%s_%s.pkl' % (name, cad_key(name)))
    if os.path.exists(p):
        return pickle.load(open(p, 'rb'))
    v = fn(); tmp = '%s.%d.tmp' % (p, os.getpid())
    with open(tmp, 'wb') as fh:
        pickle.dump(v, fh)
    os.replace(tmp, p)                                                  # (whole or not at all: two runs may build the same cache at once)
    return v


class _Lazy:
    """the CAD's parts, built only if something needs them"""
    def __init__(self, parts=None):
        self._p = parts

    def __iter__(self):
        if self._p is None:
            self._p = _cad()
        return iter(self._p)


def obstacles(parts, skip):
    """every rear-half part inside the space that stays, as a mesh, with its clearance class (study/cables8.py's rules). The pan is its own class,
    'cover': kept clear of like any hard part, but off before a battery comes out (a removal path is tested against hard parts and seals only)"""
    out = []
    for p in parts:
        if p.body != 'rear' or p.id in skip or str(p.bom) == 'wiring':
            continue
        b = p.shape.BoundingBox()
        if not _inside(b):
            continue
        cls = getattr(p, 'cls', None) or ('seal' if p.id in ('seal_pan', 'seal_top') else 'cover' if p.id == 'pan' else 'moving' if p.id.startswith(('battery', 'pack_', 'tray'))
               else 'soft' if p.id.startswith(('seal_t', 'tape_', 'vhb', 'foam_')) else 'hard')          # (a part may rest on butyl tape, VHB or foam; a wire keeps 1 mm)
        if _fastener(p):
            # a screw, nut, washer or pressed-in nut: its bounding box, tested exactly (a voxel would close the quarter-millimetre
            # windows some parts sit in beside a screw head); the box covers the round head's corners, so it is never less strict
            out.append(dict(id=p.id, box=[[round(b.xmin, 4), round(b.ymin, 4), round(b.zmin, 4)], [round(b.xmax, 4), round(b.ymax, 4), round(b.zmax, 4)]], clearance=cls))
            continue
        m = _mesh(p.shape)
        if m is None:
            continue
        out.append(dict(id=p.id, mesh=dict(vertices=m[0].round(4).tolist(), faces=m[1].tolist()), clearance=cls))
    return out


FASTENER_IDS = ('bhcs_', 'fhcs_', 'shcs_', 'hbolt_', 'hnut_', 'fnut_', 'nyloc_', 'washer_', 'washerL_', 'rivnut_', 'pem')


def _fastener(p):
    """the CAD's fasteners (cad8_base.fastener ids) and its pressed-in nuts"""
    bb = p.shape.BoundingBox()
    return str(p.id).startswith(FASTENER_IDS) and max(bb.xlen, bb.ylen, bb.zlen) < 60.0


def surfaces():
    import cad8_base as B
    import cad8_bay as BAY
    import cad8_rear as R
    xin = R.BULK_X0 + R.T_BULK
    return dict(
        left_wall=dict(normal='+z', at=-B.SIDE_IN, region=[[xin, B.YKB + B.PAN_T], [BAY.XRET0, B.YDU]], R_KW=4.0, name='left side plate (inside)'),
        right_wall=dict(normal='-z', at=B.SIDE_IN, region=[[xin, B.YKB + B.PAN_T], [BAY.XRET0, B.YDU]], R_KW=4.0, name='right side plate (inside)'),
        bulkhead=dict(normal='+x', at=xin, region=[[B.YKB + B.PAN_T, -B.SIDE_IN], [B.YDU, B.SIDE_IN]], R_KW=4.0, name='rear bulkhead (inside)'),
        nose_shelf=dict(normal='+y', at=101.5, region=[[476.0, BAY.ZL_L[1]], [BAY.XPAN0, BAY.ZL_R[0]]], R_KW=10.0, name='the fuse shelf in the nose'),
        deck=dict(normal='-y', at=B.YDU, region=[[xin, -B.SIDE_IN], [BAY.XRET0, B.SIDE_IN]], R_KW=1.5, name='the deck (underside), through a 2 mm gap pad'),
        panel_in=dict(normal='-x', at=BAY.XPAN0, region=[[B.YKB + B.PAN_T, BAY.ZL_L[1]], [B.YDU, BAY.ZL_R[0]]], R_KW=6.0, name='the front panel (inside, in the nose)'),
        switch_lid=dict(normal='+z', at=BAY.ASP['z0'] + BAY.ASP['T'], region=[[BAY.ASP['x0'], BAY.ASP['y0']], [BAY.ASP['x1'], BAY.ASP['y1']]], R_KW=6.0, part='antispark',
                        name='the switch\'s lid (the personal kit only: 12.8 mm under the battery\'s left face)'))


def fixed_box(origin, size, pins, name, label, role='part', removable=None, clearance='hard', color='#777777', x=(1, 0, 0), z=(0, 0, 1)):
    d = dict(name=name, label=label, role=role, size=list(size), pins=pins, mount=dict(fixed=dict(origin=list(origin), x=list(x), z=list(z))), color=color, clearance=clearance)
    if removable:
        d['removable'] = removable
    return d


# (9 Dec) every component is named by its CAD part id (cad8_bay, cad8_public), so the solved layout, its steps and the assembly guide all
# name the real parts: vesc = the HD75, antispark = the Flipsky switch, xt90_hrn = the XT90-S pair (its harness half; the battery half,
# xt90_bat, is mated to it), fuse_main = the in-line main fuse, dcjack = the charge jack, w_bul_a/b/c = the three bullet pairs;
# public kit: ctrl = the Ubox, fuseblk = its main fuse. The only names of the adapter's own: s1 (no CAD part yet)




def path(kit):
    return os.path.join(SOLVED, kit + '.json')


def load(kit):
    p = path(kit)
    return json.load(open(p)) if os.path.exists(p) else None


def cut_of(wid, kit='mine', key='cut_mm'):
    """(11 Dec, final fix round) a wire's length as the solved layout cuts it (key: 'cut_mm' or 'route_mm'), for texts that quote it: the order lines and the guide
    quoted W12 as 210 mm after the re-laid bay cut it to 195. None if the kit is not solved or has no such wire"""
    d = load(kit) or {}
    r = next((q for q in d.get('cut_list', []) if q.get('id') == wid), None)
    return None if r is None or r.get(key) is None else float(r[key])


# ------------------------------------------------------------------------------------------------ the public kit
UBOX = dict(name='Controller Spintend Ubox ALU 85V 150A (102 x 57 x 21; its three 12 cm 10 AWG phase leads leave the broad top face, the 12 cm battery leads one end: '
                 'live listing and photos read 9 Dec 2026)', label='UBOX', size=[102.0, 57.0, 21.0], role='controller', color='#2a2a2a',
            pins={'A': dict(at=[52.0, 30.0, 21.0], dir=[0, 0, 1], label='phase A (12 cm lead, 4 mm bullet)', kind='lead', stub_mm=2.0),
                  'B': dict(at=[69.0, 30.0, 21.0], dir=[0, 0, 1], label='phase B (12 cm lead, 4 mm bullet)', kind='lead', stub_mm=2.0),
                  'C': dict(at=[85.0, 30.0, 21.0], dir=[0, 0, 1], label='phase C (12 cm lead, 4 mm bullet)', kind='lead', stub_mm=2.0),
                  'B+': dict(at=[0.0, 44.0, 7.0], dir=[-1, 0, 0], label='battery + (12 cm lead, XT90)', kind='lead', stub_mm=2.0),
                  'B-': dict(at=[0.0, 30.0, 7.0], dir=[-1, 0, 0], label='battery - (12 cm lead, XT90)', kind='lead', stub_mm=2.0),
                  'COMM': dict(at=[60.0, 6.0, 21.0], dir=[0, 0, 1], label='COMM (JST, on top)'), 'HALL': dict(at=[88.0, 6.0, 21.0], dir=[0, 0, 1], label='HALL (JST, on top)'),
                  'PWR': dict(at=[28.0, 6.0, 21.0], dir=[0, 0, 1], label='PWR.BTN (JST, on top)')},
            # the room its three phase leads need over its lid to turn (2 mm straight, a 5.5 mm bend, the lead's 2.75 radius) and 2 mm more,
            # since what stands there may be a pack that slides out past them: nothing placed may enter it
            keepclear=[dict(box=[[52.0 - 8.25, 30.0 - 8.25, 21.0], [85.0 + 8.25, 30.0 + 8.25, 21.0 + 12.25]], why='the phase leads turn here')])
SWITCH_PRO_HS = dict(name='Anti-spark switch Flipsky Pro V3.0 "With Heatsink" (SKU ANSPFS14SH; 42.2 x 33 x 26.6 with heatsink and heat shrink, 12 AWG; 3S-14S, 100 A cont.; '
                          'Flipsky, live listing 9 Dec 2026)', label='SWITCH', size=[42.2, 33.0, 26.6], role='switch', color='#4a4a4a',
                     pins={'IN+': dict(at=[42.2, 24.0, 10.0], dir=[1, 0, 0], label='IN + (12 AWG)'), 'IN-': dict(at=[42.2, 9.0, 10.0], dir=[1, 0, 0], label='IN - (12 AWG)'),
                           'OUT+': dict(at=[0.0, 24.0, 10.0], dir=[-1, 0, 0], label='OUT + (12 AWG)'), 'OUT-': dict(at=[0.0, 9.0, 10.0], dir=[-1, 0, 0], label='OUT - (12 AWG)'),
                           'BTN': dict(at=[21.0, 16.5, 26.6], dir=[0, 0, 1], label='button lead')})
SWITCH_PRO_ALU83 = dict(SWITCH_PRO_ALU, name='Anti-spark switch Flipsky Pro V3.0 aluminium PCB (83.9 x 45 x 17, 8 AWG; the public order line today)', size=[83.9, 45.0, 17.0],
                        pins={'IN+': dict(at=[83.9, 33, 11.5], dir=[1, 0, 0], label='IN +'), 'IN-': dict(at=[83.9, 12, 11.5], dir=[1, 0, 0], label='IN -'),
                              'OUT+': dict(at=[0, 12, 11.5], dir=[-1, 0, 0], label='OUT +'), 'OUT-': dict(at=[0, 33, 11.5], dir=[-1, 0, 0], label='OUT -'),
                              'BTN': dict(at=[70, 40, 17.0], dir=[0, 0, 1], label='button port')})
S1PACK = dict(name='S1: DIY 12S2P Molicel P50B pack with the kit\'s JBD BMS (158 x 136 x 50 envelope; road shipping only)', size=[158.0, 50.0, 136.0])


UBOX_WINDOW = ('(9 Dec) the Ubox stays where the public kit has it (cad8_public.CTRL), 1.2 mm off the left plate: the one place on that wall where it '
               'fits between the plate\'s M5 heads (x 364.21 at their widest) and the front panel ear\'s pressed-in nuts (x 466.68), both standing proud '
               'of the plate further than its 1.2 mm stack. The solver tests those as boxes (their round heads\' corners included), so it could not find that '
               '0.1 mm wide window itself; study/public_kit.py checks it on the real shapes.')


BUL_X, BUL_Z = (326.0, 358.0), -56.0          # (10 Dec) the public kit's bullet pairs: x range, the lane's middle
BULLETS = {'A': (136.0, 'B'), 'B': (126.0, 'A'), 'C': (112.0, 'C')}          # phase: (its pair's height, the grommet position of the motor lead it meets): A, which leaves the
#   Ubox in front, is routed last, over the other two (under the top ports' leads), and meets the grommet's upper lead on the packs' side; C, the rearmost, is routed
#   first, down to the lowest pair, and meets the lower lead on the Ubox's side; B rises over C's exit and meets the lower lead on the packs' side
PUB_SOLVED = {'ctrl', 'ctrl_leads', 'pad_1', 'pad_2', 'ctrl_vhb1', 'ctrl_vhb2', 'button', 'xt90_bat', 'xt90_hrn'}          # (10 Dec: and the XT90-S pair, its component)          # (option 1: what the solver places or names, and the Ubox's own pads)
PACK_STOPS = None          # (10 Dec) the tray's stops are cad8_public.STOPS


def design_public(battery='4pack', switch='heatsink', parts=None, routes=True):
    """the public kit's bay for the solver. battery: '4pack' (4 x iFlight 6S 4000, the block fixed against the deck, as far right as the right
    wall's screw heads allow) or 's1' (one 158 x 136 x 50 pack, turned: 136 along the board); switch: 'alu' (today's order line), 'heatsink'
    (the same Flipsky Pro V3.0, its compact variant) or 'none' (option 1: the Ubox's own latching button). The tray zone under the packs and the
    packs' plug zones stay as they are (the tray is a printed sub-assembly with its own wiring)."""
    import cad8_base as B
    import cad8_bay as BAY
    import cad8_rear as R
    import cad8_public as PUB
    parts = _Lazy(parts)
    keep = lambda: [p for p in parts if not PUB.mine(p) and p.id not in ('fuseblk', 'fshelf', 'pemf_0', 'pemf_1', 'hbolt_M4x25_1', 'hbolt_M4x25_2', 'xt90_bat', 'xt90_hrn',
                                                                  'button', 'rx', 'grommet', 'w_h_p', 'bayf')]
    def _obs():
        from types import SimpleNamespace as NS
        pp = BAY.front_panel(public=True); pp.id = 'bayf'; pp.body = 'rear'; pp.bom = 'bayfront'
        # (option 1) the public kit's own parts and wires that the solver does not place or route: what comes out with the tray or a pack is 'moving'
        mod = PUB.MODULE | PUB.PACKSET
        own = [NS(id='pub_' + k, body='rear', bom='public', shape=v, cls='moving' if k in mod or k.startswith('pub_tpad') else 'hard')
               for k, v in PUB.parts().items() if k not in PUB_SOLVED and not k.startswith(('pack_', 'xt60_', 'bal_k'))]          # (the packs and their plugs are components)
        own += [NS(id='pubw_' + h['id'], body='rear', bom='public', shape=h['shape'], cls='moving' if h['group'] in ('module', 'pack') else 'hard')
                for h in PUB.harness(solved=False)]
        return obstacles(keep() + [pp] + own, set())          # (9 Dec, option 1: no fuse shelf)
    obs = list(cached('obs_public_opt1', _obs))
    comps = {}
    gap_right = 82.15 - 2.0                                              # the right side plate's M5 heads (inside) and the packs' 2 mm moving clearance
    if battery == '4pack':
        L, W, H = PUB.PACK                                               # 77 along x, 64 across, 43 tall
        z0 = gap_right - 2 * W - 0.5
        for k, (ix, iz) in enumerate(((0, 0), (0, 1), (1, 0), (1, 1))):
            x0 = PUB.PX + ix * L; zz = z0 + iz * (W + 0.5)
            comps['pack_%d' % (k + 1)] = fixed_box([x0, PUB.PY0, zz], [L, H, W], {'lead': dict(at=[0 if ix == 0 else L, H / 2, W / 2], dir=[-1 if ix == 0 else 1, 0, 0], label='leads')},
                                                   'Pack %d: iFlight Fullsend 6S 4000 mAh (77 x 64 x 43), 88.8 Wh' % (k + 1), 'PACK %d' % (k + 1), role='source',
                                                   removable=dict(dir='-y', travel_mm=70.0), clearance='moving', color='#3a5a9a')
        # (9 Dec) only the packs move right: the tray, its parts and the packs' plugs stay where they are (the packs' own leads reach them: study/public_kit.py
        #  checks each lead's route against its shortest listed length)
        obs.append(dict(id='tray_zone', box=[[PUB.TR['x'][0], B.YKB + B.PAN_T, PUB.TR['z'][0]], [PUB.TR['x'][1], PUB.PY0 - 0.01, PUB.TR['z'][1]]], clearance='moving'))
        st = PUB.TR['strip']          # (10 Dec) and its strip left of the packs, as far forward as x 410: the lane is open to the pan in front of it
        obs.append(dict(id='tray_strip', box=[[st['x'][0], B.YKB + B.PAN_T, st['z'][0]], [st['x'][1], PUB.PY0 - 0.01, st['z'][1]]], clearance='moving'))
        for nm, bx in list(PUB.PLUG.items()) + [('b%d' % k, b) for k, b in PUB.BALS.items()]:
            obs.append(dict(id='plugs_%s' % nm, box=[[bx[0], bx[2], bx[4]], [bx[1], bx[3], bx[5]]], clearance='moving'))
        # (9 Dec) the packs' own leads are not routed here: a lead (Ø4.2) leaves its pack's end 2.6 mm straight and bends at 4.4 mm at least, 10.1 mm
        # with its clearance, and the rear gap is 8.74 mm deep; they are drawn by hand in cad8_public.harness (study/public_kit.py and cables8.py check them)
        # and are obstacles here (the tray's wires and items too)
        if switch == 'none':          # (option 1) the tray's two stops that place the packs across the board, 0.5 mm off the left packs' left faces, 7 mm up them
            for k, (xa, xb) in enumerate(PUB.STOPS):
                obs.append(dict(id='tray_stop_%d' % (k + 1), box=[[xa, B.YKB + B.PAN_T, z0 - 3.0], [xb, PUB.PY0 + 7.0, z0 - 0.5]], clearance='moving'))
        bat_x1 = PUB.XF
    else:
        # S1 is a pack built to order: where it sits on the deck (either way round) and which end its leads leave are the solver's choice
        Ls, Ws, Hs = 158.0, float(os.environ.get('WIRING9_S1_WIDTH', 132.0)), 50.0          # (132: 6 x 21.7 mm cells + 1 mm wrap a side; an earlier envelope was 136)
        comps['s1'] = dict(name=S1PACK['name'], label='S1', role='source', size=[Ls, Ws, Hs], color='#3a5a9a', clearance='moving',
                           removable=dict(dir='-y', travel_mm=70.0), mount=dict(surfaces=['deck'], pad_mm=2.0, step_mm=1.0),
                           pins={'+': dict(at=[Ls, Ws / 2 + 8, 25], dir=[1, 0, 0], label='+ (lead)'), '-': dict(at=[Ls, Ws / 2 - 8, 25], dir=[1, 0, 0], label='- (lead)')})
        bat_x1 = BAY.XRET0 - 40.0
    gx, gy, gz = R.BULK_X0, R.GROM_Y, R.GROM_Z
    # (10 Dec) the same grommet as the personal kit's (design_mine): the four leads pierced through its 16 mm opening in a 6 mm square, the sensor cable at the top on the
    # controller's side, so it rises with nothing over it (until 10 Dec a 4.2 mm square with the sensor at the bottom, under the three phase leads: no way out for it)
    gpp = float(os.environ.get('WIRING9_GROMMET_PITCH', 6.0)) / 2.0
    gp = {nm: dict(at=[6.5, 10.3 + ddy, 10.3 + ddz - 0.5], dir=[1, 0, 0], label='motor ' + ('phase ' + nm if nm != 'S' else 'sensor'), stub_mm=1.0 if nm != 'S' else 0.5)
          for nm, (ddy, ddz) in (('A', (-gpp, gpp)), ('B', (gpp, gpp)), ('C', (-gpp, -gpp)), ('S', (gpp, -gpp)))}
    comps['grommet'] = fixed_box([gx - 1.5, gy - 10.3, gz - 10.3], [6.5, 20.6, 20.6], gp, 'Bulkhead grommet (motor leads)', 'GROMMET', role='source')
    by_, bz = BAY.SV['button']; wy, wz = BAY.SV['window']; xp = BAY.XPAN0
    xb_ = PUB.BTN['seat'] + 3.0 - BAY.PT['btn_L']          # (9 Dec, option 1) the Ubox's latching button on its guard: 2.8 mm further out than the personal kit's button
    comps['button'] = fixed_box([xb_, by_ - 8.0, bz - 8.0], [xp - xb_, 16.0, 16.0], {'p': dict(at=[0, 8, 8], dir=[-1, 0, 0], label='button lead', stub_mm=1.0)},
                                'Power button: the Ubox\'s latching button Ø16 in its guard (panel)', 'BUTTON', role='control')
    comps['rx'] = fixed_box([xp - 7.0, wy - 10.0, wz - 21.5], [5.0, 20.0, 43.0], {'comm': dict(at=[2.5, 21.6, 12.0], dir=[0, 0, -1], label='receiver lead (out of its top edge, along it to the left: the button is 6 mm above)', stub_mm=1.0)}, 'Remote receiver (VX3)', 'RX', role='control')
    walls = ['left_wall', 'right_wall', 'bulkhead']
    c = PUB.CTRL          # (UBOX_WINDOW) its battery-lead end at the front, its ports along the deck, its lid towards the packs
    comps['ctrl'] = dict(UBOX, mount=dict(fixed=dict(origin=[c['x'][1], c['y'][1], c['z0']], x=[-1, 0, 0], z=[0, 0, 1], surface='left_wall')), heat=dict(W=7.0, max_C=85.0, R_case_KW=0.5))          # (about heat8's average: 3 W + 0.0045 ohm x (30 A)^2; a wall with the rail behind it keeps it near 66 C)
    if switch != 'none':
        sw = SWITCH_PRO_HS if switch == 'heatsink' else SWITCH_PRO_ALU83
        comps['switch'] = dict(sw, mount=dict(surfaces=walls + ['nose_shelf'], pad_mm=1.1, step_mm=2.0, faces=['+z', '+y', '-y', '+x', '-x']))
    if battery == '4pack':
        t = PUB.XTP          # (10 Dec) the flying pair, stowed on edge in the lane beside the Ubox: its male (board) half in front, its cups facing the Ubox's battery-lead end
        comps['xt90_hrn'] = dict(XT90, mount=dict(fixed=dict(origin=[t['x'][0], t['y'][0], t['z'][0]], x=[1, 0, 0], z=[0, 0, 1])))
    else:
        comps['xt90_hrn'] = dict(XT90, mount=dict(float=dict(region=[[bat_x1 + 2.0, B.YKB + B.PAN_T + 1.0, -84.0], [BAY.XPAN0 - 1.0, 149.0, 84.0]], axes=['z', 'x']), step_mm=3.0))
    f = BAY.FUSEB; xm = 0.5 * (f['x0'] + f['x1'])
    if switch != 'none': comps['fuseblk'] = fixed_box([f['x0'], f['y0'], f['z0']], [f['x1'] - f['x0'], f['y1'] - f['y0'], f['z1'] - f['z0']],
                              {'in': dict(at=[xm - f['x0'] - 3.0, f['y1'] - f['y0'] + 5.0, f['studs'][1] - f['z0']], dir=[-1, 0, 0], label='in (M6 stud)', stub_mm=1.0),
                               'out': dict(at=[xm - f['x0'] - 3.0, f['y1'] - f['y0'] + 5.0, f['studs'][0] - f['z0']], dir=[-1, 0, 0], label='out (M6 stud)', stub_mm=1.0)},
                              'Main fuse on its shelf (the public kit\'s, as in the design of record: the CAD\'s envelope)', 'F MAIN', role='protection', color='#c0392b')
    # (9 Dec, option 1) no separate main fuse in the public kit: each pack's 30 A fuse is in series with every path to the Ubox (two in parallel a block);
    # WIRING9_PUBLIC_FUSE puts the real 50 A holders in again, anywhere in the front gap and the nose, any way round (study/wiring8.py mainfuse: none fits)
    pf = os.environ.get('WIRING9_PUBLIC_FUSE', 'envelope')
    if pf in ('midi', 'lpx', 'midi_any', 'lpx_any'):          # ('_any': anywhere in the bay, not only in front of the packs)
        x0_ = (R.BULK_X0 + 3.5) if pf.endswith('_any') else bat_x1 + 2.0
        comps['fuseblk'] = dict(MIDI if pf.startswith('midi') else LPX, mount=dict(float=dict(region=[[x0_, B.YKB + B.PAN_T + 1.0, -84.0], [BAY.XPAN0 - 0.5, 149.0, 84.0]],
                                                                                    axes=['x', 'y', 'z']), step_mm=1.0 if not pf.endswith('_any') else 2.0))
    RED, BLK, WHT = 'red', 'black', 'white'
    P10 = dict(W10, od_mm=5.5, bend_mm=5.5, bend_pref_mm=7.0)
    wires = []
    if battery == 's1':
        wires += [dict(id='S1+', priority=3.5, **{'from': 's1.+', 'to': 'xt90_hrn.b+'}, color=RED, name='S1 + lead to the XT90-S', spec='10 AWG pack lead', **W10),
                  dict(id='S1-', priority=3.5, **{'from': 's1.-', 'to': 'xt90_hrn.b-'}, color=BLK, name='S1 - lead to the XT90-S', spec='10 AWG pack lead', **W10)]
    if battery == '4pack' and switch == 'none':
        # (10 Dec) the three bullet pairs (male + female in heat shrink, Ø7 x 32) are parts of their own, as in the personal kit: they lie along the board behind the Ubox, in line
        # with the lane, stacked; each Ubox phase lead comes straight back along the lane into its pair's front end, each motor lead from the grommet into its rear end.
        # (As items on one wire each, at its grommet end, the solver found no place for the third: the lane beside the Ubox holds three Ø5.5 leads, the sensor cable and
        # the COMM and button leads.) Which motor lead meets which Ubox phase does not matter (the VESC's motor detection learns the order)
        for ph, (y_, gp_) in BULLETS.items():
            comps['bul_' + ph.lower()] = fixed_box([BUL_X[0], y_ - 3.5, BUL_Z - 3.5], [BUL_X[1] - BUL_X[0], 7.0, 7.0],
                                                   {'f': dict(at=[BUL_X[1] - BUL_X[0], 3.5, 3.5], dir=[1, 0, 0], label='female, the Ubox lead', stub_mm=1.0),
                                                    'm': dict(at=[0.0, 3.5, 3.5], dir=[-1, 0, 0], label='male, the motor lead', stub_mm=1.0)},
                                                   'Bullet pair 4 mm, phase %s (male + female in heat shrink, Ø7 x 32)' % ph, 'BULLET ' + ph, role='connector', color='#e0b000')
            wires.append(dict(id='P%s' % ph, priority={'A': 2.0, 'B': 2.2, 'C': 2.4}[ph], **{'from': 'ctrl.%s' % ph, 'to': 'bul_%s.f' % ph.lower()}, color=BLK,
                              name='Ubox phase %s (its 12 cm factory lead with its 4 mm female bullet) to its bullet pair' % ph, spec='10 AWG factory lead, cut and its bullet re-soldered if long', **P10))
            wires.append(dict(id='M%s' % ph, priority=1.9, **{'from': 'bul_%s.m' % ph.lower(), 'to': 'grommet.%s' % gp_}, color=BLK,
                              name='motor lead (grommet position %s) to bullet pair %s' % (gp_, ph), spec='12 AWG, the motor\'s own lead cut to length, its 4 mm male bullet soldered on', **dict(W12, od_mm=4.2)))
    else:
        for ph in 'ABC':
            wires.append(dict(id='P%s' % ph, priority=2.0, **{'from': 'ctrl.%s' % ph, 'to': 'grommet.%s' % ph}, color=BLK, name='Ubox phase %s (12 cm factory lead, 4 mm bullet) to the motor lead' % ph,
                              spec='10 AWG factory lead + 4 mm bullets + the motor lead cut to length', inline=[dict(id='bul%s' % ph, at='b', length_mm=32, od_mm=7.0)], **P10))
    wires += [dict(id='SEN', priority=1.85, **{'from': 'grommet.S', 'to': 'ctrl.HALL'}, color=WHT, name='motor sensor to the Ubox HALL port', spec='6-wire sensor cable', gauge='6 x 28 AWG', od_mm=4.0,
                   conductor_od_mm=1.2, bend_mm=2.5, bend_pref_mm=4.0),
              dict(id='COM', **{'from': 'ctrl.COMM', 'to': 'rx.comm'}, color=WHT, name='Ubox COMM to the receiver', spec='JST 4-wire', gauge='4 x 26 AWG', od_mm=2.4,
                   conductor_od_mm=1.1, bend_mm=3.0, bend_pref_mm=5.0)]
    if switch != 'none':
        S12 = dict(W12, od_mm=4.2) if switch == 'heatsink' else dict(W10)
        wires += [dict(id='SO+', priority=3.0, **{'from': 'switch.OUT+', 'to': 'ctrl.B+'}, color=RED, name='switch OUT + to the Ubox battery lead (XT90)', spec='switch lead + Ubox lead', **S12),
                  dict(id='SO-', priority=3.0, **{'from': 'switch.OUT-', 'to': 'ctrl.B-'}, color=BLK, name='switch OUT - to the Ubox battery lead (XT90)', spec='switch lead + Ubox lead', **S12),
                  dict(id='SI+', priority=3.0, **{'from': 'xt90_hrn.h+', 'to': 'switch.IN+'}, color=RED, name='XT90-S + to the switch IN + (via the main fuse)', spec='10 AWG', **W10),
                  dict(id='SI-', priority=3.0, **{'from': 'xt90_hrn.h-', 'to': 'switch.IN-'}, color=BLK, name='XT90-S - to the switch IN -', spec='10 AWG', **W10),
                  dict(id='BTN', **{'from': 'switch.BTN', 'to': 'button.p'}, color=BLK, name='switch button lead to the panel button', spec='button lead', gauge='5 x 26 AWG',
                       od_mm=3.5, conductor_od_mm=1.1, bend_mm=3.0, bend_pref_mm=5.0)]
    else:
        if 'fuseblk' in comps:          # (only the mainfuse study puts a main fuse in)
            wires += [dict(id='XF+', priority=3.0, **{'from': 'xt90_hrn.h+', 'to': 'fuseblk.in'}, color=RED, name='XT90-S + to the main fuse', spec='10 AWG, M6 ring terminal', **P10),
                      dict(id='UB+', priority=3.0, **{'from': 'fuseblk.out', 'to': 'ctrl.B+'}, color=RED, name='main fuse to the Ubox battery lead + (solder, heat shrink)', spec='10 AWG, M6 ring terminal + the Ubox\'s own lead', **P10)]
        else:          # (9 Dec, option 1) the XT90-S male's cups straight to the Ubox's battery leads (its own XT90 plug cut off): no switch, no main fuse
            wires += [dict(id='UB+', priority=3.0, **{'from': 'xt90_hrn.h+', 'to': 'ctrl.B+'}, color=RED, name="The Ubox's battery lead + into the XT90-S male's + cup (solder, heat shrink)",
                           spec='the Ubox\'s own 10 AWG battery lead (12 cm: its XT90 plug cut off, the lead cut to its length on the cut list), soldered into the XT90-S male\'s + cup', **P10)]
        wires += [dict(id='UB-', priority=3.0, **{'from': 'xt90_hrn.h-', 'to': 'ctrl.B-'}, color=BLK, name="The Ubox's battery lead - into the XT90-S male's - cup (solder, heat shrink)",
                       spec='the Ubox\'s own 10 AWG battery lead (12 cm: its XT90 plug cut off, the lead cut to its length on the cut list), soldered into the XT90-S male\'s - cup', **P10),
                  dict(id='BTN', **{'from': 'ctrl.PWR', 'to': 'button.p'}, color=BLK, name='Ubox PWR.BTN to its latching button (panel)', spec='the button\'s own lead (GH1.25, 4 wires)', gauge='4 x 26 AWG',
                       od_mm=3.0, conductor_od_mm=1.1, bend_mm=3.0, bend_pref_mm=5.0)]
    return dict(name='V9 - public kit (%s, %s)' % (battery, {'heatsink': 'Flipsky Pro V3.0 with heatsink', 'alu': 'Flipsky Pro V3.0 aluminium', 'none': 'Ubox button only'}[switch]),
                subtitle='the controller and the switch placed round the real Ubox lead exits' if switch != 'none' else 'the Ubox\'s real lead exits, the XT90-S and the recessed button: every board wire routed (the packs\' own leads are drawn by hand)',
                space=dict(bounds=BOUNDS, voxel_mm=float(os.environ.get('WIRING9_VOXEL', 0.5)), obstacles=obs, surfaces=surfaces()),
                components=comps, wires=wires if routes else [],
                rules=dict(stub_mm=3.0, bend_factor=1.0, clearance=dict(hard=1.0, moving=2.0, seal=2.0, soft=1.0, cover=1.0), part_clearance=dict(hard=0.3, moving=1.0, seal=0.3, soft=0.0, cover=0.3)),
                priorities=dict(length=1.0, heat=0.5, safety=1.0, tidy=0.3), assembly=dict(open_dir='-y'),
                search=dict(step_mm=2.0, beam=12, per_state=8, rounds=3, attempts=2, max_rips=20, history=2.0, again=4, rank=True, dir_search=True))
