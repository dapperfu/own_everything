"""concept10.py — V10 with every requested feature, as a ROUGH 3D concept on the real CAD (3 Dec 2026: how it would look and how every component expected
for the last version would be arranged, with the fold of the board itself triggering a mechanism).
It starts from the checked V10 build (cad8.build(), plain rear plates), takes out what the new mechanisms replace and adds the new parts where they really go. NOT CHECKED
FOR STRENGTH: rough shapes, gross clash checks in the main poses only. What it shows:
  REAR SUSPENSION  the two rear plates become a swingarm on a Ø16 shaft through both rear rails at P_S, just behind the motor ON the motor-wheel line (the belt's length
                   changes 0.2 mm over the travel). The motor stays on the frame: its plate hangs on the left rail (3 posts, 65 mm). The front cross station stays inside
                   the swingarm (short bolt); the rear station, the outer cross plates, the four spacer plates and the two 220 mm bolts go. Spring: a microcellular
                   polyurethane spring (bought, Cellasto type) inside the swingarm under the deck's kick: a bent bracket between the plates presses it up against a seat
                   bolted between the rails. The plates' tops are cut so they stay under the deck at full bump. Folded-stand feet move to the frame (not drawn).
  FRONT SUSPENSION leading links: the fork legs now end at a pivot K behind the axle; two 6 mm steel links outside the legs carry the axle; a polyurethane spring sits on a
                   bent ledge of each link, under a hood of its leg. The legs move 2.5 mm in and the rear right plate 3.5 mm in, so the folded width does not grow.
  WHEEL SHIFT      driven by the fold, both ways, no latch, no finger hole and no push-out spring: the hinge pin is keyed to the right rear rail; a crank on it (where the
                   right lock strut was) turns with the rear half; a link drives a rod with a cam plate under the front deck; a pin on the steering carriage runs in
                   the cam's slot. Folding moves the rod 65 mm back and the slot pushes the head 86 mm right (done by about 135 deg, the wheels meet at 159);
                   opening brings it back. In the slot's straight ends a push on the wheel cannot move the rod: they hold the head at home and out.
  HINGE LOCK       the left strut only (to be made stronger: it takes the whole hogging moment).
Run: python study/concept10.py   (writes out/concept10.json; concept_page10.py makes the page)"""
import os, sys, json, math, time
os.environ['REAR_PLATES'] = 'plain'
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..'); sys.path.insert(0, os.path.join(ROOT, 'model')); sys.path.insert(0, HERE)
OUT = os.path.join(ROOT, 'out')
import cadquery as cq
from shapely.geometry import Point, Polygon, LineString, MultiPoint, box as sbox
from shapely.ops import unary_union
import cad8_mid as MID
_far = lambda grow=0.0: cq.Solid.makeBox(1, 1, 1, cq.Vector(5000, 5000, 5000))
MID.finger_hole = _far                                                       # no latch to pull: no finger hole in the front deck
import cad8, cad8_base as B, cad8_rear as REAR, cad8_front as FR, kin8
import cad8_latch as LA
from cad8_base import add, L, COL, XH, Y0, W, ZR0, ZR1, plate_by, y_under
from cadlib import box, cyl

# ---------------------------------------------------------------- parameters
P_S = (208.0, 110.8)                       # swingarm pivot: 2 mm above the motor-wheel line (the belt's length changes < 0.3 mm), 53 mm from the motor's axis (its can is Ø70)
R_ARM = math.hypot(P_S[0], P_S[1] - Y0)    # pivot -> rear axle
REAR_BUMP, REAR_DROOP = 15.0, 8.0          # rear wheel travel up / down from the riding pose (mm)
FRONT_BUMP, FRONT_DROOP = 15.0, 6.0          # (droop 6: the legs moved in, their crown nuts sit beside the tyre)
DZ_RPLT = 2.5                              # the rear right plate moves 2.5 mm in (the wheel pulley's bolts 3 mm shorter): folded, the front's left link needs the room
LEG_DZ = 3.5                               # the fork legs move this far in (front hub spacers 8 -> 4.5 mm; 3.4 mm left beside the tyre)
K_XY = (1070.0, 130.0)                     # front links' pivot (riding, straight ahead): above and behind the axle, so the wheel rises up and slightly forward, away from the steering bearing
A_XY = (W, Y0)                             # front axle
LINK_T = 6.0                               # front links: 6 mm steel, outside the legs
CR = dict(r=30.0, a0=50.0, L=80.0, ys=138.0)          # crank on the hinge pin (radius, angle at fold 0), link length, height of the rod's pin
Z_CRANK, Z_LINK, Z_ROD, Z_EAR = (70.0, 76.0), (62.0, 68.0), (52.0, 61.5), (55.5, 61.5)          # the hinge pin is split at z 61.4-69: the link passes there
Y_CAM = (143.0, 149.0)                     # the rod and cam plate (6 mm steel) just under the front deck
X_PIN, Z_HOME, SHIFT = 820.0, -11.0, 86.0  # the carriage's cam pin (x fixed on the front half), its z at home, the wheel's move (as V10: the bars' end washers stop it)
DW0, DW1 = 5.0, 7.0                        # the slot's straight ends (rod travel) at home and out
GONE_FAMILY = ('latch', 'latch_key', 'cbar', 'cup', 'lt_sl1', 'lt_sl2', 'lt_sp_l', 'lt_sp_r', 'lt_fill', 'cfs_coil', 'cfs_drum', 'cfs_hold', 'cfs_band', 'pemk_1', 'pemk_2',
               'strut_r', 'endp_r', 'pemg_r', 'drv_s_r', 'piv_wo_r', 'piv_w_r0', 'piv_w_r1', 'piv_s_r') + tuple('piv_c_r%d' % k for k in range(7)) + \
              tuple('xb_%d' % k for k in range(1, 5)) + tuple('dsp_%d' % k for k in range(1, 5)) + ('xa_1', 'xa_2') + tuple('mpost_%d' % k for k in (1, 2, 3)) + \
              ('axf', 'axf_s_l', 'axf_s_r')
NEW_MASS = {}
INFO = {}


# ---------------------------------------------------------------- the fold drive (slider-crank + cam)
def crank_pin(f):
    """the crank pin in the FRONT half's frame at fold angle f (deg): the crank turns with the rear half, which turns +f about the hinge seen from the front"""
    a = math.radians(CR['a0'] + f); return np.array([XH + CR['r'] * math.cos(a), Y0 + CR['r'] * math.sin(a)])


def rod_x(f):
    c = crank_pin(f); dy = CR['ys'] - c[1]; return float(c[0] + math.sqrt(CR['L'] ** 2 - dy * dy))


S0 = rod_x(0.0); TRAVEL = S0 - rod_x(180.0); RAMP = TRAVEL - DW0 - DW1


def dx_of(f): return S0 - rod_x(min(max(f, 0.0), 180.0))
def shift_of(dx): return float(np.clip((dx - DW0) / RAMP, 0.0, 1.0))
def fold_at_shift(w): return float(np.interp(DW0 + RAMP * w, [dx_of(f) for f in range(181)], list(range(181))))


def slot_path():
    return [(X_PIN - 2.0, Z_HOME), (X_PIN + DW0, Z_HOME), (X_PIN + DW0 + RAMP, Z_HOME + SHIFT), (X_PIN + TRAVEL + 2.0, Z_HOME + SHIFT)]


def link_M(f):
    """the link's pose in the front frame: from (crank pin, rod pin) at fold 0 to the same at fold f"""
    c0, c1 = crank_pin(0.0), crank_pin(f); r0, r1 = np.array([S0, CR['ys']]), np.array([rod_x(f), CR['ys']])
    d = math.degrees(math.atan2(*(r1 - c1)[::-1]) - math.atan2(*(r0 - c0)[::-1]))
    return kin8.trans(c1[0] - c0[0], c1[1] - c0[1], 0.0) @ kin8.rot_axis((c0[0], c0[1], 0.0), (0, 0, 1), d)


# ---------------------------------------------------------------- helpers
def _poly(g): return g if g.geom_type == 'Polygon' else max(g.geoms, key=lambda q: q.area)


def prism(poly, z0, z1):
    g = _poly(poly.buffer(0)); s = L.extrude_xy([tuple(q) for q in list(g.exterior.coords)[:-1]], z0, z1)
    for r in g.interiors: s = s.cut(L.extrude_xy([tuple(q) for q in list(r.coords)[:-1]], z0 - 1, z1 + 1))
    return s


def zx_prism(poly, y0, y1):
    g = _poly(poly.buffer(0)); s = L.extrude_xz([tuple(q) for q in list(g.exterior.coords)[:-1]], y0, y1)
    for r in g.interiors: s = s.cut(L.extrude_xz([tuple(q) for q in list(r.coords)[:-1]], y0 - 1, y1 + 1))
    return s


def tilted_rect(c, u, a, b):
    """rectangle centred at c (x, y): half length a along unit u, half width b across"""
    u = np.asarray(u, float) / np.linalg.norm(u); w = np.array([-u[1], u[0]]); c = np.asarray(c, float)
    return Polygon([tuple(c + u * a + w * b), tuple(c - u * a + w * b), tuple(c - u * a - w * b), tuple(c + u * a - w * b)])


def zmove(p, dz):
    """move a part along z (its shape, and an instanced fastener's placement)"""
    if p.proto: p.loc = cq.Location(cq.Vector(0, 0, dz)) * p.loc
    if p.shape is not None: p.shape = p.shape.translate(cq.Vector(0, 0, dz))


def tangent_cw(pt, piv):
    """unit direction a swingarm point moves when the wheel goes UP (the arm turns clockwise seen from +z about piv)"""
    th = math.atan2(pt[1] - piv[1], pt[0] - piv[0]); return np.array([math.sin(th), -math.cos(th)])


def newpart(pid, name, body, shape, mat, color, proc, allow, mass=None):
    dens = dict(steel=7.85, st235=7.85, al6061=2.70, pu=0.5, pa12=1.0, bronze=8.8)[mat]
    m = mass if mass is not None else shape.Volume() * dens / 1e6
    NEW_MASS[pid] = m
    return add(pid, name, body, 'concept', shape, mat=mat, mass=m, color=color, proc=proc, allow=list(allow))


RED, PU_C, STEEL, BRONZE = (0.80, 0.18, 0.16), (0.96, 0.62, 0.10), COL['steel'], (0.72, 0.50, 0.22)
BLUE = (0.20, 0.36, 0.78)


def folded_shadow(z0, z1, region):
    """the front half's parts, folded with the wheel out, seen from +z: what lies between z0 and z1 inside 'region' (rear frame, x-y). Exact sections (OCC), each
    solid's piece taken as its convex hull"""
    from OCP.gp import gp_Trsf
    T = kin8.poses(dict(fold=180.0, wheel=1.0, hlock=1.0, latch=0.0)); polys = []
    rb = np.array(region.bounds); cut = box(rb[0] - 1.0, rb[2] + 1.0, rb[1] - 1.0, rb[3] + 1.0, z0, z1)
    for p in B.PARTS:
        if p.body not in ('front', 'car', 'steer', 'fwheel', 'yoke', 'espr_l', 'espr_r'): continue
        M = T[p.body]; bb = p.shape.BoundingBox()
        cor = np.array([[x, y, z, 1.0] for x in (bb.xmin, bb.xmax) for y in (bb.ymin, bb.ymax) for z in (bb.zmin, bb.zmax)]) @ M.T
        if cor[:, 2].max() < z0 or cor[:, 2].min() > z1 or cor[:, 0].max() < rb[0] or cor[:, 0].min() > rb[2] or cor[:, 1].max() < rb[1] or cor[:, 1].min() > rb[3]: continue
        t = gp_Trsf(); t.SetValues(*[float(M[i, j]) for i in range(3) for j in range(4)])
        try: sec = p.shape.moved(cq.Location(t)).intersect(cut)
        except Exception: continue
        for so in sec.Solids():
            if so.Volume() < 1e-3: continue
            pts = [(v.X, v.Y) for v in so.Vertices()]
            if len(pts) >= 3: polys.append(MultiPoint(pts).convex_hull)
    return unary_union(polys).buffer(0.01) if polys else Polygon()


# ---------------------------------------------------------------- build
def build():
    t0 = time.time()
    parts = cad8.build()
    kin8.set_lock(MID.LOCK_A, MID.LK['rel'], MID.LOCK_TWIST); kin8.set_latch(LA.LT['travel'], LA.LT['moves'])
    for p in parts:                                                      # instanced fasteners: give each its own placed shape (clash checks, moves)
        if p.proto and p.shape is None: p.shape = B.FASTENERS[p.proto].moved(p.loc)
    byid = {p.id: p for p in parts}
    import export8 as E8
    base_mass = sum(E8.massprops(p)['mass_g'] for p in parts) / 1000.0
    # ---- 1. what the new mechanisms replace
    gone = {g for g in GONE_FAMILY if g in byid}
    gone |= {p.id for p in parts if p.id.startswith(('hbolt_M12x220', 'shcs_M6x65'))}          # the long cross bolts; the old motor-post screws through the left plate
    for _ in range(4):                                                   # their screws, nuts and washers
        for p in parts:
            if p.id in gone: continue
            al = set(p.allow or [])
            small = bool(p.proto) or str(p.bom or '').startswith(('sleeve', 'washer', 'shim', 'oring', 'pem')) or p.id.startswith(('pem', 'washer', 'nyloc', 'hnut', 'fnut'))
            if small and al & gone: gone.add(p.id)
    old_posts = REAR.motor_posts()
    for p in parts:                                                      # the old posts' washers and nuts
        if p.proto:
            bb = p.shape.BoundingBox(); c = ((bb.xmin + bb.xmax) / 2, (bb.ymin + bb.ymax) / 2)
            if any(math.hypot(c[0] - x, c[1] - y) < 2.0 for x, y in old_posts) and -80.0 < bb.zmin < 0.0: gone.add(p.id)
    for p in parts:                                                      # the belt guard's screws into the belly pan: the guard now rides on the swingarm
        if p.proto and {'bguard', 'pan'} <= set(p.allow or []): gone.add(p.id)
    removed = [(p.id, p.name, round(E8.massprops(p)['mass_g'])) for p in parts if p.id in gone]
    B.PARTS[:] = [p for p in parts if p.id not in gone]
    byid = {p.id: p for p in B.PARTS}
    px, py = P_S
    # ---- 1b. hinge changes: the grip loses its right keys (no right end plate), the pin is split where the drive link passes, the right inner leaf's two upper
    # bolts become countersunk (the crank turns over their heads)
    # the steering carriage's rib: folded, its lower corner and lower M6 joint come back beside the swingarm's pivot. Its corner is cut round the pivot's place
    # and that joint moves 14 mm up the rib
    fx, fy = W - px, 200.0 - py
    rb_ = byid['rib']; rb_.shape = rb_.shape.cut(cyl(19.5, (fx, fy, -200.0), (fx, fy, 200.0)))
    mv = FR.NV * 14.2
    for p in B.PARTS:
        if p.id in ('bhcs_M6x25_6', 'fnut_M6_3') or (p.proto and {'bhcs_M6x25_6', 'fnut_M6_3'} & set(p.allow or []) and p.body == 'car'):
            p.loc = cq.Location(cq.Vector(float(mv[0]), float(mv[1]), 0.0)) * p.loc; p.shape = p.shape.translate(cq.Vector(float(mv[0]), float(mv[1]), 0.0))
    gp = byid['grip']; gp.shape = gp.shape.intersect(box(-300, 1300, -100, 400, -200, 61.3))
    pn = byid['pin']; pn.shape = pn.shape.cut(box(XH - 20, XH + 20, Y0 - 20, Y0 + 20, 61.4, 69.0))
    pn.name = 'Hinge pin Ø16 h6, hardened and ground, in two pieces: left 169 mm (the grip turns on it), right 38.5 mm with a D-flat, keyed in the right rear rail (it carries the crank)'
    for p in B.PARTS:
        if p.id.startswith('bhcs_M8x40') and p.shape.BoundingBox().zmin > 0.0:
            p.shape = p.shape.intersect(box(-300, 1300, -100, 400, MID.ZLV0, 300)); p.name = 'Countersunk M8 × 40 (V10 concept: flush, the crank turns over it)'; p.proto = None
    # ---- 2. rear swingarm
    sin_b = math.sin(REAR_BUMP / R_ARM)
    def top_y(x):
        """highest a swingarm plate may reach at riding: under the deck at full bump (the arm also moves forward under the deck's slope) with 3 mm to spare,
        and under the spring's seat"""
        base = y_under('rear', x + 6.0) if x >= 62.0 else 205.0
        lim = base - 3.0 - max(0.0, px - x) * sin_b
        line = float(np.interp(x, [-140.0, 40.0, 100.0, 140.0, 175.0, 240.0], [128.0, 140.0, 156.0, 163.0, 176.0, 176.0]))
        return min(lim, line)
    keep = Polygon([(-140.0, -60.0)] + [(float(x), top_y(float(x))) for x in np.arange(-140.0, 200.1, 2.0)] + [(200.0, -60.0)])
    boss = Point(px, py).buffer(16.0, 64)
    rp_dz = -DZ_RPLT
    zmove(byid['rplt'], rp_dz)
    # left plate: a boss round the pivot, joined to the plate; a steel tube on the shaft out to the motor plate's side (two PTFE-lined bushes 43 mm apart):
    # the swingarm turns on its left side only. Folded, the steering carriage's side plates lie across the pivot's line between z 11 and 82, so no shaft can
    # cross the board there; the right plate hangs on the left one through the front cross station and the axle
    z0, z1 = REAR.ZD0, REAR.ZD1; p = byid['drv']; g = plate_by('drv').flat()
    band = g.intersection(sbox(176.0, -50.0, 200.0, 300.0)).intersection(keep)
    web = unary_union([band, boss]).convex_hull.intersection(Polygon([(150, 60), (240, 60), (240, top_y(200.0)), (150, top_y(150.0))]))
    p.shape = p.shape.intersect(prism(keep, z0 - 1.0, z1 + 1.0)).fuse(prism(unary_union([web, boss]), z0, z1)).clean().cut(cyl(13.0, (px, py, z0 - 2.0), (px, py, z1 + 2.0)))
    ZT = (REAR.ZD1, REAR.ZMP0 - 2.0)                                     # the tube: from the left plate to 2 mm short of the motor plate
    newpart('c_ptube', 'Swingarm pivot tube: steel Ø26 × 3, %.0f long, clamped in the left plate\'s boss; a PTFE-lined bush Ø16 × 20 × 12 in each end' % (ZT[1] - ZT[0] + 10.0), 'swing',
            cyl(13.0, (px, py, z0), (px, py, ZT[1])).cut(cyl(10.0, (px, py, z0 - 1.0), (px, py, ZT[1] + 1.0))), 'steel', STEEL, 'BUY', ['drv', 'c_bush_1', 'c_bush_2', 'bguard', 'belt'])
    for k, (za, zb) in enumerate(((z0, z0 + 12.0), (ZT[1] - 12.0, ZT[1]))):
        newpart('c_bush_%d' % (k + 1), 'PTFE-lined bush (DU type) 16 × 20 × 12', 'swing', cyl(10.0, (px, py, za), (px, py, zb)).cut(cyl(8.0, (px, py, za - 1), (px, py, zb + 1))),
                'bronze', BRONZE, 'BUY', ['c_ptube', 'c_pivot', 'drv'])
    p = byid['rplt']; p.shape = p.shape.intersect(prism(keep, REAR.ZRP0 + rp_dz - 1.0, REAR.ZRP1 + rp_dz + 1.0))
    zr0, zr1 = REAR.ZRP0 + rp_dz, REAR.ZRP1 + rp_dz                      # folded and carried, the arm hangs at full droop: its right plate's edge must clear the carriage
    shp = folded_shadow(zr0, zr1, sbox(60.0, 20.0, 200.0, 175.0)).buffer(4.0)
    if not shp.is_empty: p.shape = p.shape.cut(prism(shp.intersection(sbox(60.0, 20.0, 200.0, 175.0)), zr0 - 1.0, zr1 + 1.0))
    for pid in ('xa_3', 'xa_4'):                                         # the front cross station stays, ending in the moved right plate
        p = byid[pid]; p.shape = p.shape.intersect(box(-200, 400, -100, 400, -200, REAR.ZRP1 + rp_dz - 1.0)).intersect(prism(keep, -200.0, 200.0))
    st2 = REAR.XM['st'][1]
    newpart('c_xbolt', 'Cross bolt M12 × 115, 10.9, nyloc (the front cross station, inside the swingarm)', 'swing',
            cyl(6.0, (st2[0], st2[1], REAR.ZD0 - 9.0), (st2[0], st2[1], REAR.ZRP1 + rp_dz + 12.0)), 'steel', STEEL, 'BUY', ['drv', 'rplt', 'xa_3', 'xa_4'])
    if 'axr' in byid: zmove(byid['axr'], rp_dz)
    if 'pbolt' in byid: byid['pbolt'].shape = byid['pbolt'].shape.intersect(box(-200, 200, -100, 300, -200, REAR.ZRP0 + rp_dz - 1.5)); byid['pbolt'].name += ' (V10 concept: 3 mm shorter)'
    if 'axr_s_r' in byid:
        s = byid['axr_s_r']; s.shape = cyl(8.0, (0, Y0, 22.5), (0, Y0, REAR.ZRP0 + rp_dz)).cut(cyl(5.1, (0, Y0, 20), (0, Y0, 40)))
    newpart('c_pivot', 'Swingarm shaft Ø16 h6 × 95 (hardened, ends threaded M10 by the seller): from the left rail to the motor plate; nyloc each end', 'rear',
            cyl(8.0, (px, py, -ZR1 - 6.0), (px, py, REAR.ZMP1 + 6.0)), 'steel', STEEL, 'BUY', ['rail_rl', 'drv', 'c_bush_1', 'c_bush_2', 'c_ptube', 'mplate', 'bguard'])
    MID.rail_outline('rear'); rpoly = MID.RAIL_POLYS['rear']
    posts = [REAR.motor_posts()[0], (294.0, 143.0)]                     # the motor plate hangs on the left rail on two upper posts (the rear one 4.5 mm further back and up,
                                                                     # clear of the bulkhead ear's screw; the lower one: see the notes)
    rr = byid['rail_rl']; z0, z1 = -ZR1, -ZR0                           # a small lug round the shaft: folded, the front rail lies just under it
    lug = unary_union([Point(px, py).buffer(13.0, 64), rpoly.intersection(sbox(px - 13.0, -50.0, px + 13.0, 400.0))]).convex_hull.difference(rpoly.buffer(-1.0))
    rr.shape = rr.shape.fuse(prism(lug, z0, z1)).clean().cut(cyl(8.1, (px, py, z0 - 1), (px, py, z1 + 1)))
    mp = byid['mplate']; mg = plate_by('mplate').flat()                  # the motor plate reaches back to carry the shaft's right end
    ext = unary_union([Point(px, py).buffer(13.0, 64), mg.intersection(sbox(221.0, 90.0, 236.0, 132.0))]).convex_hull
    mp.shape = mp.shape.fuse(prism(ext, REAR.ZMP0, REAR.ZMP1)).clean().cut(cyl(8.1, (px, py, REAR.ZMP0 - 1), (px, py, REAR.ZMP1 + 1)))
    for k, (x, y) in enumerate(posts):                                   # the motor plate hangs on the left rail now
        newpart('c_mpost_%d' % (k + 1), 'Motor plate post: steel spacer Ø10 / Ø6.2 × 65 (left rail to motor plate)', 'rear',
                cyl(5.0, (x, y, -ZR0), (x, y, REAR.ZMP0)).cut(cyl(3.1, (x, y, -100), (x, y, 0))), 'steel', STEEL, 'BUY', ['rail_rl', 'mplate', 'bulk_r', 'pemb_l1', 'c_mscrew_%d' % (k + 1)])
        newpart('c_mscrew_%d' % (k + 1), 'Screw M6 × 95 + nyloc (motor plate post)', 'rear', cyl(3.0, (x, y, -ZR1 - 4.0), (x, y, REAR.ZMP1 + 7.0)), 'steel', STEEL, 'BUY',
                ['rail_rl', 'mplate', 'bulk_r', 'c_mpost_%d' % (k + 1), 'motor'])
    # rear spring: microcellular polyurethane inside the swingarm, under the deck's kick
    b0 = np.array([120.0, 156.0]); v = tangent_cw(b0, P_S)
    zs0, zs1 = REAR.ZD1, REAR.ZRP0 + rp_dz
    newpart('c_rbrk', 'Spring bracket: 5 mm steel, bent, bolted between the swingarm plates (replaces the rear cross station)', 'swing',
            prism(tilted_rect(b0 - v * 2.5, v, 2.5, 17.0), zs0, zs1), 'st235', STEEL, 'LASER+BEND', ['drv', 'rplt', 'c_rspring'])
    zc = 0.5 * (zs0 + zs1); LS = 30.0
    newpart('c_rspring', 'Rear spring: microcellular polyurethane (Cellasto type) Ø40 × 30, bought', 'rpu',
            cq.Solid.makeCylinder(20.0, LS, cq.Vector(b0[0], b0[1], zc), cq.Vector(v[0], v[1], 0.0)), 'pu', PU_C, 'BUY', ['c_rbrk', 'c_rseat'])
    s0 = b0 + v * LS
    newpart('c_rseat', 'Spring seat: 5 mm steel, bent, bolted between the rear rails under the deck', 'rear', prism(tilted_rect(s0 + v * 2.5, v, 2.5, 18.0), -ZR0, ZR0),
            'st235', STEEL, 'LASER+BEND', ['rail_rl', 'rail_rr', 'c_rspring', 'deck_r'])
    RPU = dict(seat=(float(s0[0]), float(s0[1])), brk=(float(b0[0]), float(b0[1])), z=zc, mr=float(np.hypot(*(b0 - np.array(P_S))) / R_ARM), len=LS)
    SW = {'drv', 'rplt', 'xa_3', 'xa_4', 'axr', 'axr_s_l', 'axr_s_r', 'axr_shim', 'bguard', 'belt', 'c_ptube', 'c_bush_1', 'c_bush_2', 'c_xbolt', 'c_rbrk'}
    for _ in range(4):                                                   # the swingarm's own screws, nuts and washers ride with it
        for p in B.PARTS:
            al = set(p.allow or [])
            if p.body == 'rear' and p.id not in SW and p.proto and al & SW and not (al - SW - {p.id, 'rbearings', 'rrim', 'wpulley', 'mpulley'}): SW.add(p.id)
    for p in B.PARTS:
        if p.id in SW: p.body = 'swing'
    g = byid['bguard']; g.shape = g.shape.cut(cyl(13.5, (px, py, -70.0), (px, py, -20.0))).cut(cyl(9.5, (posts[0][0], posts[0][1], -70.0), (posts[0][0], posts[0][1], -20.0)))
    g.shape = g.shape.cut(box(214.0, 300.0, 143.5, 200.0, -70.0, -20.0))          # its front end stays under the deck when the arm drops
    # ---- 3. hinge drive: crank on the keyed pin, link, rod + cam, guides; the carriage's arm and pin
    c0 = crank_pin(0.0); r0 = np.array([S0, CR['ys']])
    crk = unary_union([Point(XH, Y0).buffer(15.0, 48), Point(*c0).buffer(9.0, 48)]).convex_hull.difference(Point(XH, Y0).buffer(8.05, 48)).difference(Point(*c0).buffer(4.05, 32))
    newpart('c_crank', 'Crank (6 mm steel, laser cut): clamped on the hinge pin, which is keyed (D-flat) in the right rear rail: it turns with the rear half', 'rear',
            prism(crk, *Z_CRANK), 'st235', RED, 'LASER', ['pin', 'c_cpin'])
    newpart('c_cpin', 'Crank pin: shoulder screw Ø8 × 10, M6 (ISO 7379)', 'rear', cyl(4.0, (c0[0], c0[1], Z_LINK[0] - 0.5), (c0[0], c0[1], Z_CRANK[1] + 1.0)), 'steel', STEEL, 'BUY',
            ['c_crank', 'c_link'])
    lk = unary_union([Point(*c0).buffer(9.0, 48), Point(*r0).buffer(9.0, 48)]).convex_hull.difference(Point(*c0).buffer(4.05, 32)).difference(Point(*r0).buffer(4.05, 32))
    newpart('c_link', 'Drive link (6 mm steel, laser cut, %.0f mm between its pins)' % CR['L'], 'link', prism(lk, *Z_LINK), 'st235', RED, 'LASER', ['c_cpin', 'c_rpin'])
    newpart('c_rpin', 'Rod pin: shoulder screw Ø8 × 16, M6', 'rod', cyl(4.0, (r0[0], r0[1], Z_EAR[0] - 1.0), (r0[0], r0[1], Z_LINK[1] + 1.0)), 'steel', STEEL, 'BUY', ['c_link', 'c_ear', 'c_cam'])
    newpart('c_ear', 'Rod ear (6 mm steel, bolted under the rod): carries the link pin', 'rod', box(S0 - 9.0, S0 + 9.0, CR['ys'] - 9.0, Y_CAM[0], *Z_EAR), 'st235', RED, 'LASER',
            ['c_rpin', 'c_cam'])
    path = slot_path(); band = LineString(path).buffer(10.5, 24)
    x_join = X_PIN + DW0 + RAMP * ((0.5 * (Z_ROD[0] + Z_ROD[1]) - Z_HOME) / SHIFT)
    cam = unary_union([band, sbox(S0 - 10.0, Z_ROD[0], x_join, Z_ROD[1])]).difference(LineString(path).buffer(5.2, 24))
    newpart('c_cam', 'Rod and cam plate (6 mm steel, laser cut, one part): its slot moves the steering head %.0f mm; its straight ends hold it at home and out' % SHIFT,
            'rod', zx_prism(cam, *Y_CAM), 'st235', RED, 'LASER', ['c_ear', 'c_rpin', 'c_fpin', 'c_guide_1', 'c_guide_2', 'deck_f'])
    for k, x in enumerate((700.0, 775.0)):
        gd = box(x - 7.0, x + 7.0, 137.0, 149.6, Z_ROD[0] - 2.0, ZR0).cut(box(x - 8.0, x + 8.0, Y_CAM[0] - 0.4, 150.0, Z_ROD[0] - 0.4, Z_ROD[1] + 0.4))
        newpart('c_guide_%d' % (k + 1), 'Rod guide (printed PA12 on a 3 mm steel bracket), bolted to the right front rail', 'front', gd, 'pa12', (0.35, 0.36, 0.40), 'PRINT',
                ['c_cam', 'rail_fr', 'deck_f'])
    newpart('c_tab', 'Cam-pin arm (5 mm steel, bent): bolted to the carriage\'s right side plate', 'car', box(X_PIN - 9.0, 898.4, 130.0, 137.0, Z_HOME - 6.0, Z_HOME + 6.0), 'st235',
            (0.30, 0.30, 0.33), 'LASER+BEND', ['web_r', 'c_fpin', 'bush_2r', 'bush_ring_2'])
    newpart('c_fpin', 'Cam pin Ø10 (shoulder screw) on the carriage\'s arm', 'car', cyl(5.0, (X_PIN, 131.0, Z_HOME), (X_PIN, 149.4, Z_HOME)), 'steel', STEEL, 'BUY', ['c_cam', 'c_tab'])
    # ---- 4. front: legs end at K (+ a hood over the spring), links outside them carry the axle
    kx, ky = K_XY; ax, ay = A_XY; u = np.array([ax - kx, ay - ky]); LL = float(np.linalg.norm(u)); u /= LL; nu = np.array([-u[1], u[0]])
    if nu[1] < 0: nu = -nu
    pb = np.array([kx, ky]) + u * 28.0 + nu * 11.0                        # the spring's base on the link's ledge
    LF = 22.0; ptop = pb + nu * LF
    cut_t = 168.0; tcut = Polygon([FR.tn2xy(t, n) for t, n in ((cut_t, -200.0), (400.0, -200.0), (400.0, 200.0), (cut_t, 200.0))])
    for side, sg in (('l', -1.0), ('r', 1.0)):
        lg = byid['leg_' + side]; g = plate_by('leg_' + side).flat()
        xy = Polygon([FR.tn2xy(t, n) for t, n in list(g.exterior.coords)[:-1]])
        top_part = xy.intersection(tcut)
        hood = unary_union([tilted_rect(ptop + nu * 4.0, u, 13.0, 4.0),
                            Polygon([tuple(ptop + nu * 8.0 - u * 13.0), tuple(ptop - u * 13.0), (kx - 8.0, ky + 20.0), (kx - 30.0, ky + 30.0)])]).convex_hull
        body = unary_union([_poly(top_part).convex_hull, Point(kx, ky).buffer(13.0, 48)]).convex_hull
        arm = unary_union([Point(kx, ky).buffer(11.0, 48), hood]).convex_hull          # the hood's arm from the pivot's boss up over the spring
        new2 = unary_union([body, hood, arm]).difference(tcut.buffer(-0.01)).difference(Point(kx, ky).buffer(4.05, 32))
        assert new2.geom_type == 'Polygon', 'leg %s falls apart: %s' % (side, [round(q.area) for q in getattr(new2, 'geoms', [])])
        z0, z1 = (-FR.ZG - FR.TL + LEG_DZ, -FR.ZG + LEG_DZ) if sg < 0 else (FR.ZG - LEG_DZ, FR.ZG + FR.TL - LEG_DZ)
        keepold = lg.shape.intersect(prism(tcut, -300, 300)).translate(cq.Vector(0, 0, -sg * LEG_DZ))
        lg.shape = keepold.fuse(prism(new2, z0, z1)).clean()
        for p in B.PARTS:                                                # the legs' screws and nuts move with them
            if p.proto and ('leg_' + side) in (p.allow or []) and p.body == 'steer': zmove(p, -sg * LEG_DZ)
        for p in B.PARTS:                                                # the legs' two crown nuts: plain hex nuts (13 across flats, flats along the leg) instead of flange nuts
            if p.id.startswith('fnut_M8') and ('leg_' + side) in (p.allow or []):
                p.shape = p.shape.intersect(box(-300, 1400, -100, 400, 27.0, 200.0) if sg > 0 else box(-300, 1400, -100, 400, -200.0, -27.0)); p.name = 'Hex nut M8 ISO 4032 (V10 concept: not flanged)'; p.proto = None
        lz0, lz1 = (z0 - LINK_T, z0) if sg < 0 else (z1, z1 + LINK_T)
        lk2 = unary_union([unary_union([Point(kx, ky).buffer(11.0, 48), Point(ax, ay).buffer(15.0, 48)]).convex_hull, tilted_rect(pb - nu * 4.0, u, 11.0, 7.0)])
        lk2 = lk2.difference(Point(kx, ky).buffer(5.05, 32)).difference(Point(ax, ay).buffer(5.1, 32))
        newpart('c_link_' + side, 'Front link, %s (6 mm steel, laser cut): carries the axle, turns on a shoulder bolt at K' % ('left' if sg < 0 else 'right'), 'flink',
                prism(lk2, lz0, lz1), 'st235', BLUE, 'LASER', ['c_kbolt_' + side, 'c_axle', 'c_ledge_' + side, 'leg_' + side])
        newpart('c_ledge_' + side, 'Spring ledge: the link\'s bent tab, under the leg\'s hood', 'flink', prism(tilted_rect(pb - nu * 2.0, u, 11.0, 2.0), min(z0, lz1) + 0.0, max(z1, lz0)),
                'st235', BLUE, 'LASER+BEND', ['c_link_' + side, 'c_fspring_' + side, 'leg_' + side])
        zm = 0.5 * (z0 + z1)
        spr = cq.Solid.makeCylinder(10.0, LF, cq.Vector(pb[0], pb[1], zm), cq.Vector(nu[0], nu[1], 0.0)).intersect(box(0, 2000, 0, 400, z0 + 0.5, z1 - 0.5))
        newpart('c_fspring_' + side, 'Front spring: microcellular polyurethane Ø20 × %.0f, bought' % LF, 'fpu_' + side, spr, 'pu', PU_C, 'BUY', ['c_ledge_' + side, 'leg_' + side])
        hz = (z0 - 1.0, lz1 + 1.0) if sg > 0 else (lz0 - 1.0, z1 + 1.0)
        newpart('c_kbolt_' + side, 'Link pivot: shoulder bolt Ø10 × 16, M8, flush head, nyloc inside', 'steer', cyl(5.0, (kx, ky, hz[0]), (kx, ky, hz[1])), 'steel', STEEL, 'BUY',
                ['leg_' + side, 'c_link_' + side])
    zl = -FR.ZG + LEG_DZ - LINK_T; zr = FR.ZG - LEG_DZ + LINK_T
    newpart('c_axle', 'Front axle: countersunk M10 × 100 10.9 (head flush in the left link), washer and nyloc outside the right link', 'flink', cyl(5.0, (ax, ay, zl), (ax, ay, zr + 12.0)),
            'steel', STEEL, 'BUY', ['c_link_l', 'c_link_r', 'fbearings', 'axf_spacer', 'frim', 'c_fsp_l', 'c_fsp_r'])
    for side, sg in (('l', -1.0), ('r', 1.0)):
        a_, b_ = (zl + LINK_T, -24.0) if sg < 0 else (24.0, zr - LINK_T)
        newpart('c_fsp_' + side, 'Hub spacer Ø16 / Ø10.2 × %.1f (between the hub and the link)' % (b_ - a_), 'flink', cyl(8.0, (ax, ay, a_), (ax, ay, b_)).cut(cyl(5.1, (ax, ay, a_ - 1), (ax, ay, b_ + 1))),
                'steel', STEEL, 'BUY', ['c_axle', 'fbearings', 'c_link_' + side, 'frim', 'leg_' + side])
    FPU = dict(base=(float(pb[0]), float(pb[1])), top=(float(ptop[0]), float(ptop[1])), mr=28.0 / LL, len=LF)
    print('concept built in %.0f s: %d parts, %d taken out' % (time.time() - t0, len(B.PARTS), len(removed)))
    final_mass = sum(E8.massprops(p)['mass_g'] for p in B.PARTS) / 1000.0
    return dict(removed=removed, rpu=RPU, fpu=FPU, link_len=LL, mass_removed=sum(m for _, _, m in removed) / 1000.0, mass_new=sum(NEW_MASS.values()), final_mass=final_mass,
                base_mass=base_mass, travel=TRAVEL, ramp=RAMP, s0=S0)


# ---------------------------------------------------------------- poses
def poses(st):
    """kin8's poses plus: the swingarm (rear_mm, + = wheel up), the front links (front_mm), the rod and link from the fold, the carriage's shift from the cam"""
    f = float(st.get('fold', 0.0)); dx = dx_of(f); w = shift_of(dx)
    s2 = {k: v for k, v in st.items() if k in ('fold', 'steer', 'hlock')}; s2['wheel'] = w * SHIFT / kin8.SHIFT; s2['latch'] = 0.0
    T = kin8.poses(s2); F, S = T['front'], T['steer']
    T['rod'] = F @ kin8.trans(-dx, 0.0, 0.0)
    T['link'] = F @ link_M(f)
    a = -math.degrees(float(st.get('rear_mm', 0.0)) / R_ARM)
    T['swing'] = kin8.rot_axis((P_S[0], P_S[1], 0.0), (0, 0, 1), a); T['rwheel'] = T['swing']
    kx, ky = K_XY; LL = math.hypot(A_XY[0] - kx, A_XY[1] - ky)
    b = math.degrees(float(st.get('front_mm', 0.0)) / LL)
    Rk = kin8.rot_axis((kx, ky, 0.0), (0, 0, 1), b)
    T['flink'] = S @ Rk; T['fwheel'] = T['flink']
    if INFO:                                                             # springs: stretched between their two seats
        r = INFO['rpu']; p_seat = np.array([*r['seat'], r['z']]); p_brk = np.array([*r['brk'], r['z']])
        q = T['swing'] @ np.array([*p_brk, 1.0]); T['rpu'] = kin8.stretch(p_seat, p_brk - p_seat, q[:3] - p_seat)
        fp = INFO['fpu']; top = np.array([*fp['top'], 0.0]); base = np.array([*fp['base'], 0.0])
        qb = Rk @ np.array([*base, 1.0])
        for side in ('l', 'r'): T['fpu_' + side] = S @ kin8.stretch(top, base - top, qb[:3] - top)
    return T


# ---------------------------------------------------------------- gross clash check
def mesh_all(parts):
    import collide8 as C
    t0 = time.time(); P = []; bad = []
    for p in parts:
        m = None
        for lin in (0.15, 0.08, 0.3):
            try: m = C.manifold_of(C.tess(p.shape, lin))
            except Exception: m = None
            if m is not None: break
        if m is None: bad.append(p.id); continue
        P.append(dict(id=p.id, body=p.body, bom=str(p.bom), allow=set(p.allow or []), m=m))
    print('meshed %d parts in %.0f s (failed: %s)' % (len(P), time.time() - t0, bad[:10]))
    return P


def clash_check(P, states, quiet=False):
    allowed = lambda a, b: b['id'] in a['allow'] or a['id'] in b['allow'] or (a['bom'] == 'wiring' and b['bom'] == 'wiring')
    out = []
    for name, st in states:
        T = poses(st); tm = []
        for p in P:
            M = T.get(p['body'], np.eye(4))
            m = p['m'] if np.allclose(M, np.eye(4)) else p['m'].transform(M[:3, :].astype(np.float64))
            b = m.bounding_box(); tm.append((m, np.array(b[:3]), np.array(b[3:]), M))
        lo = np.array([t[1] for t in tm]); hi = np.array([t[2] for t in tm]); hits = []
        for i in range(len(P)):
            cand = np.where(np.all(lo[i + 1:] <= hi[i] + 0.01, axis=1) & np.all(hi[i + 1:] >= lo[i] - 0.01, axis=1))[0] + i + 1
            for j in cand:
                if allowed(P[i], P[j]): continue
                if name != 'riding' and np.allclose(np.linalg.inv(tm[i][3]) @ tm[j][3], np.eye(4), atol=1e-6): continue          # same relative place as riding
                v = (tm[i][0] ^ tm[j][0]).volume()
                if v > 0.5: hits.append((P[i]['id'], P[j]['id'], round(v, 1)))
        hits.sort(key=lambda h: -h[2]); out.append(dict(pose=name, state=st, clashes=hits))
        if not quiet: print('%-26s %3d clashes  %s' % (name, len(hits), '; '.join('%s/%s %.0f' % h for h in hits[:7])))
    return out


def check_states():
    S = [('riding', {})]
    S += [('rear bump +%.0f' % REAR_BUMP, dict(rear_mm=REAR_BUMP)), ('rear droop -%.0f' % REAR_DROOP, dict(rear_mm=-REAR_DROOP))]
    for s in (0.0, -65.0, 65.0, -30.0, 30.0):
        S += [('front bump, steer %+.0f' % s, dict(front_mm=FRONT_BUMP, steer=s)), ('front droop, steer %+.0f' % s, dict(front_mm=-FRONT_DROOP, steer=s))]
    S += [('steer %+.0f' % s, dict(steer=s)) for s in (-65.0, 65.0)]
    S += [('grip twisted', dict(hlock=1.0))]
    S += [('fold %.0f' % f, dict(hlock=1.0, fold=float(f), rear_mm=-REAR_DROOP, front_mm=-FRONT_DROOP)) for f in range(10, 180, 10)]
    S += [('folded, springs out', dict(hlock=1.0, fold=180.0, rear_mm=-REAR_DROOP, front_mm=-FRONT_DROOP)), ('folded, riding height', dict(hlock=1.0, fold=180.0))]
    return S


if __name__ == '__main__':
    INFO.update(build())
    print('rod travel %.1f mm (ramp %.1f: slot at %.0f deg); the head starts moving at fold %.0f, is out at %.0f deg' % (TRAVEL, RAMP, math.degrees(math.atan2(SHIFT, RAMP)),
          fold_at_shift(0.0), fold_at_shift(1.0)))
    print('rear spring motion ratio %.2f, front %.2f; removed %.2f kg, new %.2f kg; V10 (plain plates) %.2f kg -> concept %.2f kg' % (INFO['rpu']['mr'], INFO['fpu']['mr'], INFO['mass_removed'], INFO['mass_new'], INFO['base_mass'], INFO['final_mass']))
    P = mesh_all(B.PARTS)
    res = clash_check(P, check_states())
    json.dump(dict(info={k: v for k, v in INFO.items() if k != 'removed'}, removed=INFO['removed'], checks=res), open(os.path.join(OUT, 'concept10.json'), 'w'), indent=1, default=float)
