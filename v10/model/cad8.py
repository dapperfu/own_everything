"""cad8.py — V8 board CAD: builds every part (cad8_*.py modules) and returns PARTS, HOLES.
Run: python cad8.py  -> prints a part list with volumes and bounding boxes."""
from cad8_base import *
import cad8_base as B
import cad8_mid as MID
import cad8_rear as REAR
import cad8_front as FRONT
import cad8_latch as LATCH
import cad8_bay as BAY
import cad8_belly as BELLY

GRIP_T = 0.7          # grip tape (MOB / Jessup sheet incl. adhesive) on top of each deck, 1 mm inside the edges


def make_griptape():
    from shapely.geometry import LineString as _LS
    for half in ('rear', 'front'):
        top = deck_top_line(half); ln = _LS(top)
        a = ln.buffer(GRIP_T, single_sided=True); b = ln.buffer(-GRIP_T, single_sided=True)
        band = a if a.centroid.y > b.centroid.y else b
        s = L.extrude_xy([tuple(p) for p in list(band.exterior.coords)[:-1]], -(DECK_HW - 1.0), DECK_HW - 1.0)
        sgn = -1 if half == 'rear' else 1; tip_x = top[-1][0]
        for zs in (-1, 1):
            cx, cz = tip_x - sgn * MID.TIP_R, zs * (DECK_HW - MID.TIP_R)
            s = s.cut(box(tip_x - sgn * MID.TIP_R, tip_x + sgn * 8, YT - 200, YT + 300, zs * (DECK_HW - MID.TIP_R), zs * (DECK_HW + 5)).cut(
                cq.Solid.makeCylinder(MID.TIP_R - 1.0, 600, V(cx, YT - 250, cz), V(0, 1, 0))))
        s = s.cut(MID.hand_hole(half, grow=1.0))
        s = s.cut(MID.cable_hole(half, d=12.0))
        if half == 'front': s = s.cut(MID.finger_hole(grow=1.0))
        for (h, q, n, d_) in MID.DECK_HOLES:                          # Ø13 openings over the countersunk screws: they stay removable
            if h == half: s = s.cut(cyl(6.5, (q[0] - n[0] * 8, q[1] - n[1] * 8, q[2]), (q[0] + n[0] * 8, q[1] + n[1] * 8, q[2])))
        # (10 Dec, final fix round; order review hardware:F8) the viewer's card follows the order line: a 10" x 33" sheet (a 9" one is narrower than the 232 mm deck), stuck on whole
        #   and trimmed along the deck's edge with a knife; there is no template file
        add('grip_' + half[0], 'Grip tape, %s deck (one 10" × 33" sheet, 254 × 838 mm: stuck on whole, then trimmed with a sharp knife along the deck\'s edge and round its openings, 1 mm inside the edge)' % half,
            half, 'griptape', s.clean(), mat='rubber', mass=0.09, color=COL['grip'], proc='BUY',
            allow=['deck_' + half[0], 'rail_%sl' % half[0], 'rail_%sr' % half[0]])


def finalize_deck():
    """the decks' countersunk M5 holes, and the slots for the rails' tabs (longer than the tab, with wider round ends, except the one in the kick: that one places the deck along the board)"""
    from shapely.geometry import LineString, Polygon
    from shapely.ops import unary_union
    for half in ('rear', 'front'):
        p = get('deck_' + half[0]); s = p.shape
        for (h, q, n, d_) in MID.DECK_HOLES:
            if h != half: continue
            nn = (n[0], n[1], 0.0)
            s = s.cut(cyl({5: 3.0, 4: 2.5}[d_], (q[0] - n[0] * (TD + 2), q[1] - n[1] * (TD + 2), q[2]), (q[0] + n[0], q[1] + n[1], q[2]))).cut(csk(q, (-n[0], -n[1], 0.0), d_))
        tabs = MID.rail_tabs(half); kick = MID.RAIL_TAB_X[half].index('kick')
        for i, tb in enumerate(tabs):
            (bx0, by0), (bx1, by1) = tb[0], tb[1]
            close = i == kick
            ex = 0.25 if close else 0.0
            xs0, xs1 = min(bx0, bx1) - ex, max(bx0, bx1) + ex
            yt_ = YT + 60.0 if close else YT
            for zs in ((ZR0 - 0.2, ZR1 + 0.2), (-ZR1 - 0.2, -ZR0 + 0.2)):
                if close:
                    ob = tab_slot(0.5 * (xs0 + xs1), 0.5 * sum(zs), xs1 - xs0, zs[1] - zs[0], 0.0, 1.5)
                else:
                    (c1, c2, R_), zc_ = MID.TAB_SLOT_END, 0.5 * sum(zs)          # straight beside the tab, wider round ends beyond it (the tab's feet stay off the deck)
                    ob = unary_union([Polygon([(xs0 - 0.5, zs[0]), (xs1 + 0.5, zs[0]), (xs1 + 0.5, zs[1]), (xs0 - 0.5, zs[1])]), LineString([(xs0 - c2, zc_), (xs0 - c1, zc_)]).buffer(R_, 48), LineString([(xs1 + c1, zc_), (xs1 + c2, zc_)]).buffer(R_, 48)])
                yc = MID.y_top(half, 0.5 * (xs0 + xs1))
                assert ob.geom_type == 'Polygon' and not ob.interiors and min(math.dist(a_, b_) for a_, b_ in zip(list(ob.exterior.coords)[:-1], list(ob.exterior.coords)[1:])) > 0.02, 'a deck slot with tiny edges'          # (the CAD kernel cannot cut those)
                v0 = s.Volume(); s = s.cut(L.extrude_xz([tuple(q) for q in list(ob.exterior.coords)[:-1]], yc - TD - 14.0, yc + 14.0))
                assert v0 - s.Volume() > 0.95 * ob.area * TD, 'a deck slot was not cut'
        p.shape = s.clean()


def build(modules=('mid', 'rear', 'bay', 'front', 'latch')):
    PARTS.clear(); FASTENERS.clear(); HOLES.clear(); PLATES.clear(); TEES.clear(); TABS.clear()
    MID.make_deck(); MID.make_rails(); MID.make_clips(); MID.make_hinge(); MID.make_lock()
    if 'rear' in modules: REAR.make_rear()
    if 'bay' in modules: BAY.build_bay(); BELLY.make_belly()
    if 'front' in modules: FRONT.make_front()
    if 'latch' in modules: LATCH.make_latch()
    build_plates()
    finalize_deck()
    make_griptape()
    bad = [(p.id, round(p.shape.Volume(), 1)) for p in PARTS if p.proc in ('LASER', 'LASER+BEND', 'PRINT') and (p.shape.Volume() < 1.0 or not p.shape.isValid())]
    assert not bad, 'made parts without a proper solid: %s' % bad
    return PARTS


if __name__ == '__main__':
    import time
    t0 = time.time(); build()
    for p in PARTS:
        if p.proto: continue
        bb = p.shape.BoundingBox()
        print('%-12s %-7s %7.1f cm3  x %6.1f..%6.1f  y %6.1f..%6.1f  z %6.1f..%6.1f  %s' % (p.id, p.body, p.shape.Volume() / 1000, bb.xmin, bb.xmax, bb.ymin, bb.ymax, bb.zmin, bb.zmax, p.file or ''))
    print('parts', len(PARTS), 'holes', len(HOLES), 'tees', len(TEES), 'tabs', len(TABS), 't', round(time.time() - t0, 1))
