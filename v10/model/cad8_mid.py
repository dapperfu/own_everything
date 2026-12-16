"""cad8_mid.py — deck sheets and their clips, rails, hinge, twist-grip hinge lock (V8). Left and right parts are the same wherever they can be."""
from cad8_base import *

# ================================================================ 1. DECK SHEETS (T_DECK: 5 mm 5052-H32 in V9, 6 in V8; laser + 4 bends)
HOLE = dict(x0=XH - 37.5, x1=XH + 37.5, hw=65.0, r=18.0, edge=10.0)          # hand hole: grip Ø33 x 122 + thumb 22 / fingers, same in both decks. 130 wide (1 Dec: a closed hand measured 120; V7: 128; the version
                                  # with cords has 104, to cover its drum beside the grip). edge: the outside corners where the hole meets the deck's end, so that they do not cut a hand
CABLE = dict(d=10.0, back=22.0, z=-74.0)          # one hole in each deck's tip, on the left (mm from the tip along the deck; z): they lie above each other when the board is folded, with nothing in
                                                # between, so a cable lock (or a strap) goes through both (a way to lock it shut, if wanted). 16 mm from the rounded corner; on the right the
                                                # folded front wheel is in the way
TIP_R = 60.0                      # deck tip corners: R60 (27 Nov: already right). 3 Dec V9 final tried R40 (squarer): with it the plain plates' side load fell to 1.41 (cross bar xa_1) and 1.48 (bulkhead) of the 1.5 needed, so R60 stays


def cable_hole(half, d=None, up=20.0, down=20.0):
    """the cable hole in this deck's tip, square to its end flat"""
    top = [np.array(q, float) for q in deck_top_line(half)]; u = top[-2] - top[-1]; ln = float(np.linalg.norm(u)); u /= ln; n = np.array([-u[1], u[0]]); n = n if n[1] > 0 else -n
    assert ln > CABLE['back'] + CABLE['d'], 'the cable hole is not on the end flat (%.1f mm long)' % ln
    c = top[-1] + CABLE['back'] * u; a, b = c + up * n, c - down * n; return cyl((d or CABLE['d']) / 2, (a[0], a[1], CABLE['z']), (b[0], b[1], CABLE['z']))


def hand_hole(half, grow=0.0):
    """what the hand hole takes out of this deck: the hole, and the two corners where it meets the deck's end (grow: the grip tape's cut-out, that much bigger all round)"""
    H = HOLE; w, R = H['hw'] + grow, H['edge']; xe = deck_top_line(half)[0][0]; d = 1.0 if half == 'rear' else -1.0          # d: the way from the deck to its end
    g = cq.Workplane('XZ').rect(H['x1'] - H['x0'] + 2 * grow, 2 * w).extrude(-400).edges('|Y').fillet(H['r'] + grow).val().translate(V((H['x0'] + H['x1']) / 2, YT - 200, 0))
    assert abs(xe - XH) < 3.0, xe
    for zs in (-1, 1):
        zc = zs * (H['hw'] + R); x0, x1 = sorted((xe - d * R, xe + d * 2.0)); z0, z1 = sorted((zs * (H['hw'] - 1.0), zc))
        g = g.fuse(box(x0, x1, YT - 200, YT + 200, z0, z1).cut(cq.Solid.makeCylinder(R - grow, 500, V(xe - d * R, YT - 250, zc), V(0, 1, 0))))
    return g


FINGER = dict(x=(911.4, 958.3), hw=25.0, r=8.0)          # (4 Dec, PCBWay rules: 3.6 mm back, its edge 2 T + R = 15 mm from the kick's bend)          # the finger hole in the front deck's slope, for the pull-up latch (cad8_latch): x along the deck's top, half its width, its corners. Its front edge is
                                                          # 12.0 mm along the slope from the next bend (PCBWay: at least 2 x 6 mm), its rear edge 33 mm from the other one


def finger_hole(grow=0.0):
    """what the finger hole takes out of the front deck: square to its slope, as a laser cuts it before the deck is bent (grow: the grip tape's cut-out, that much bigger all round)"""
    F = FINGER; top = deck_top_line('front'); f = lambda x: next(ya + (yb - ya) * (x - xa) / (xb - xa) for (xa, ya), (xb, yb) in zip(top[:-1], top[1:]) if xa <= x <= xb); (xa, xb) = F['x']
    a, b = np.array([xa, f(xa)]), np.array([xb, f(xb)]); u = (b - a) / np.linalg.norm(b - a); n = np.array([-u[1], u[0]]); c = 0.5 * (a + b); l_ = float(np.linalg.norm(b - a)) + 2 * grow
    g = cq.Workplane('XY').rect(l_, 2 * (F['hw'] + grow)).extrude(60.0).edges('|Z').fillet(F['r'] + grow).val().translate(V(0, 0, -30.0))          # along the slope = X, across the board = Y
    return g.moved(mloc([[float(u[0]), 0.0, float(n[0]), float(c[0])], [float(u[1]), 0.0, float(n[1]), float(c[1])], [0.0, -1.0, 0.0, 0.0]]))


def deck_bent(half):
    """(4 Dec, PCBWay's sheet-metal rules) the deck as one sheet (sheet8) with its four kick bends at their real inside radius (5 mm: 1 T): a chain of flat flanges from the hinge end to
    the tip. Face 0 = the top face ((s, h): across the board, then along the deck towards its tip); the top line's corners are where its faces' planes meet, as until 4 Dec"""
    import sheet8 as SM
    from shapely.geometry import box as sb
    top = [np.array(q, float) for q in deck_top_line(half)]; d = 1.0 if top[-1][0] > top[0][0] else -1.0          # d: the way from the hinge to the tip
    sh = SM.Sheet(TD, 'al5052', name='deck_%s' % half)
    fl = sh.base((0.0, top[0][1], 0.0), (0, 0, -d), (d, 0, 0), 'hinge flat'); chain = [fl]
    for k in range(1, len(top) - 1):
        a, b, c = top[k - 1], top[k], top[k + 1]; u1, u2 = (b - a) / np.linalg.norm(b - a), (c - b) / np.linalg.norm(c - b)
        deg = math.degrees(math.acos(max(-1.0, min(1.0, float(u1 @ u2))))); turn_up = (u1[0] * u2[1] - u1[1] * u2[0]) * d > 0          # the deck turns up (its top is the inside)
        prev = chain[-1]; q = prev.local((b[0], b[1], 0.0))
        chain.append(prev.bend_at(q, (0, 1), deg, not turn_up, name='kick bend %d' % k))
    ends = [chain[0].local((top[0][0], top[0][1], 0.0))[1]] + [0.0] * (len(chain) - 1)
    for k, f in enumerate(chain):
        h1 = chain[k + 1].via.q[1] if k + 1 < len(chain) else f.local((top[-1][0], top[-1][1], 0.0))[1]
        f.outline(sb(-DECK_HW, ends[k], DECK_HW, h1))
    return sh


def deck_sheet(half):
    top = deck_top_line(half)
    dsh = deck_bent(half); s = dsh.solid()
    sgn = -1 if half == 'rear' else 1
    tip_x = top[-1][0]
    for zs in (-1, 1):                                            # rounded tip corners
        cx, cz = tip_x - sgn * TIP_R, zs * (DECK_HW - TIP_R)
        corner = box(tip_x - sgn * TIP_R, tip_x + sgn * 8, YT - 200, YT + 300, zs * (DECK_HW - TIP_R), zs * (DECK_HW + 5)).cut(
            cq.Solid.makeCylinder(TIP_R, 600, V(cx, YT - 250, cz), V(0, 1, 0)))
        s = s.cut(corner)
    # (29 Nov night: the hand-hole waist and the deck-edge taper at the hinge, added for the end of the bond and never run, went with the glue)
    s = s.cut(hand_hole(half)).cut(cable_hole(half))
    return (s.cut(finger_hole()) if half == 'front' else s), dsh


# ================================================================ 2. RAILS (10 mm 6061-T6, cut flat; follow the deck, end before it)
RAIL_H = 49.5              # band height under the flat deck: its bottom edge is at y 100.2 (folded, the front rail lies under the rear one). V7: 39.5
RAIL_HK = 37.5             # under the kicks (V7: 39.5): the steering bearing passes between the folded right rails there
RAIL_TAPER, RAIL_TAPER_IN = 10.0, 25.0         # degrees, mm: under each kick's steep run the rail's bottom edge turns down by this much, this far inside its outer corner: the rail gets deeper
                           # towards the hinge (12.8 mm more at bar 2), where the bending is, and stays as it was where the steering bearing passes when folded (1.8-2 mm: front x
                           # 1001-1014, rear x 148). 30 Nov (night): bar 2's screw hole, 12.3 mm above the bottom edge, stood at 1.30 for 1.5 in LC1 and 1.08 for 1.1 in LC4. 1 Dec: 4.5 -> 7.5 degrees:
                           # the right one was still at 1.47 for 1.5 in LC2 (the bar's end bends the rail sideways there). 1 Dec, 07:40 UTC: 7.5 -> 10: with the corrected deck contacts it was at 1.45 again. The hole
                           # is now 1.6 mm below the middle of the rail's height, not 2.8 (folding: the bearing's ring passes the right rear rail at 1.3 mm)
RAIL_END_GAP = 25.0        # BOTH halves' rails end this far (along the deck) before the deck tip. So they stay inside its R60 corners seen from above, and
                           # the two ends match (30 Nov). On 29 Nov the rear ones were run to 5 mm for the glued deck and stuck out 5-13 mm: never again
RAIL_END_CH = 0.5 * RAIL_HK # its outer end's bottom corner cut off with equal legs of half the band height there (the rule of 27-28 Nov)
KN_RR = 21.0               # rear rail knuckle R21 round the Ø16 pin (e/D 1.31): its bottom outer corner is the first thing to touch in a lean - at R21 it
                           # stays 3.4 mm off the ground at 40° (target 3; R22 was 2.6 once the 27 Nov edge chamfer went)
KN_RF = 26.0               # concave fillet between the rear rail's bottom edge and its knuckle: the pin pulls there, at the bottom edge. R10: 353 MPa; R16: 183 in the 3D run (1.51 for 1.5 in LC1 with the
                           # left side touching first), but 196 on a fine 2D mesh (1.41), and 165 with R26 (1 Dec)
HP = (XH, Y0)


def _trim_poly(poly, s_cut):
    """keep a polyline up to arc length s_cut"""
    out = [poly[0]]; acc = 0.0
    for a, b in zip(poly[:-1], poly[1:]):
        l = math.hypot(b[0] - a[0], b[1] - a[1])
        if acc + l >= s_cut:
            f = (s_cut - acc) / l; out.append((a[0] + f * (b[0] - a[0]), a[1] + f * (b[1] - a[1]))); return out
        out.append(b); acc += l
    return out


def _plen(poly):
    return sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(poly[:-1], poly[1:]))


def rail_band(half):
    """top edge = the deck underside (hinge -> end), ending RAIL_END_GAP before the deck tip"""
    und = deck_under_line(half)                                     # starts at the hinge end
    und = _trim_poly(und, _plen(und) - RAIL_END_GAP)
    return [(x, y - 0.3) for (x, y) in und]                         # 0.3 mm under the deck


def _line_isect(p, u, q, v):
    """intersection of the lines p + t·u and q + s·v (2D)"""
    det = u[0] * (-v[1]) - u[1] * (-v[0])
    t = ((q[0] - p[0]) * (-v[1]) - (q[1] - p[1]) * (-v[0])) / det
    return (p[0] + t * u[0], p[1] + t * u[1])


def _tapered(line, outer):
    """the line of a kick's steep bottom run, nearer the hinge: from RAIL_TAPER_IN inside its outer corner (where it meets the line 'outer') it turns down by RAIL_TAPER"""
    c = _line_isect(line[0], line[1], outer[0], outer[1]); (ux, uy) = line[1]; a = math.atan2(abs(uy), abs(ux)) + math.radians(RAIL_TAPER)
    return ((c[0] - ux * RAIL_TAPER_IN, c[1] - uy * RAIL_TAPER_IN), (math.copysign(math.cos(a), ux), math.copysign(math.sin(a), uy)))


def _crisp_band(half, x_hinge, facet_from=None):
    """faceted rail: the bottom edge is the deck's straight runs moved down by RAIL_H and joined at their crossings: straight along the
    flat, one chamfer parallel to the kick's steepest run, one parallel to the kick's flat top; an end cut square to the deck. Every corner
    is eased with R3 later (not rounded off)."""
    from shapely.geometry import Polygon
    top = rail_band(half)
    def seg(i):
        (xa, ya), (xb, yb) = top[i], top[i + 1]
        l = math.hypot(xb - xa, yb - ya); ux, uy = (xb - xa) / l, (yb - ya) / l
        nx, ny = -uy, ux
        if ny > 0: nx, ny = -nx, -ny                                  # normal pointing down, away from the deck
        return (xa, ya), (ux, uy), (nx, ny), l, math.degrees(math.atan2(abs(yb - ya), abs(xb - xa)))
    segs = [seg(i) for i in range(len(top) - 1)]
    steep = max(range(len(segs)), key=lambda i: (round(segs[i][4], 3), segs[i][3]))
    runs = [0, steep] + ([len(segs) - 1] if abs(segs[-1][4] - segs[steep][4]) > 0.5 else [])
    if facet_from is not None:                                      # + the kick's first bend facet (front rail, 28 Nov (2))
        runs = [0, next(i for i, s_ in enumerate(segs) if s_[4] > 0.5)] + runs[1:]
    lines = []
    for i in runs:
        p, u, n, l, a = segs[i]; h_ = RAIL_H if i == 0 else RAIL_HK
        lines.append(((p[0] + n[0] * h_, p[1] + n[1] * h_), u))
    if facet_from is not None:                                      # the facet leaves the flat exactly at x = facet_from, parallel to the top's
        lines[1] = ((facet_from, lines[0][0][1] + (facet_from - lines[0][0][0]) * lines[0][1][1] / lines[0][1][0]), lines[1][1])
    k_ = runs.index(steep)
    if k_ + 1 < len(lines): lines.insert(k_, _tapered(lines[k_], lines[k_ + 1]))          # hinge side first: deeper part, then the old line as far as its outer corner
    bottom = [_line_isect(lines[k][0], lines[k][1], lines[k + 1][0], lines[k + 1][1]) for k in range(len(lines) - 1)]
    pe, ue, ne, le, ae = segs[-1]
    xe, ye = top[-1]
    eb = (xe + ne[0] * RAIL_HK, ye + ne[1] * RAIL_HK)               # end cut: square to the deck, full band height
    yb = lines[0][0][1]
    # the outer end's bottom corner cut off with equal legs (the chamfer meant on 28 Nov): RAIL_END_CH up the end face and RAIL_END_CH
    # along the bottom edge (walked along its facets), a straight line between them
    c1 = (eb[0] + (xe - eb[0]) * RAIL_END_CH / RAIL_HK, eb[1] + (ye - eb[1]) * RAIL_END_CH / RAIL_HK)
    walk = [eb] + bottom[::-1] + [(x_hinge, yb)]
    left, c2, k2 = RAIL_END_CH, None, 1
    for k in range(1, len(walk)):
        (xa, ya), (xb_, yb_) = walk[k - 1], walk[k]; l = math.hypot(xb_ - xa, yb_ - ya)
        if l >= left: c2 = (xa + (xb_ - xa) * left / l, ya + (yb_ - ya) * left / l); k2 = k; break
        left -= l
    pts = [(x_hinge, top[0][1])] + top[1:] + [c1, c2] + walk[k2:]
    return Polygon(pts).buffer(0)


def _ease(poly, r=3.0):
    """R3 on every corner, convex and concave (opening then closing): crisp shapes, nothing sharp"""
    return poly.buffer(-r, 32).buffer(2 * r, 32).buffer(-r, 32)


def _rear_rail_poly():
    from shapely.geometry import Polygon, Point
    band = _crisp_band('rear', XH - 0.05)
    kn = Point(XH, Y0).buffer(KN_RR, 64)                      # knuckle round the pin (the front rail is cut round it)
    yb = band.bounds[1]                                       # the band's bottom edge (y 100.2): the fillet is tangent to IT (a 0.2 mm step otherwise)
    RF = KN_RF; dx = math.sqrt((KN_RR + RF) ** 2 - (Y0 - yb + RF) ** 2)   # concave fillet between the bottom edge and the knuckle
    fc = (XH - dx, yb - RF)
    tp = (XH + (fc[0] - XH) * KN_RR / (KN_RR + RF), Y0 + (fc[1] - Y0) * KN_RR / (KN_RR + RF))
    tri = Polygon([(fc[0], yb), (XH, yb), tp, (fc[0], yb - RF)])
    fil = tri.difference(Point(*fc).buffer(RF, 64))
    return _ease(band.union(kn).union(fil).buffer(0))


def rail_departure(half):
    """x where the rail's bottom edge leaves its flat (riding frame of that half)"""
    top = rail_band(half)
    def line(i, h):
        (xa, ya), (xb, yb) = top[i], top[i + 1]; l = math.hypot(xb - xa, yb - ya); ux, uy = (xb - xa) / l, (yb - ya) / l; nx, ny = -uy, ux
        if ny > 0: nx, ny = -nx, -ny
        return (xa + nx * h, ya + ny * h), (ux, uy), math.degrees(math.atan2(abs(yb - ya), abs(xb - xa))), l
    L_ = [line(i, RAIL_H if i == 0 else RAIL_HK) for i in range(len(top) - 1)]
    steep = max(range(len(L_)), key=lambda i: (round(L_[i][2], 3), L_[i][3]))
    st = L_[steep] if abs(L_[-1][2] - L_[steep][2]) <= 0.5 else _tapered(L_[steep], L_[-1])
    return _line_isect(L_[0][0], L_[0][1], st[0], st[1])[0]


def _front_rail_poly(rear_poly):
    from shapely.geometry import Point, box as sbox
    from shapely import affinity
    # 28 Nov (2): folded, the two rails' bottom edges must part at the same point. The rear rail leaves its flat straight into its
    # 24° chamfer; the front one now leaves it with a facet parallel to its top edge's first kick facet (13°), from exactly the point
    # where the rear one parts (folded: x 2·XH - x_rear) - without it the front rail ran on 15 mm past it
    band = _crisp_band('front', XH + 0.05, facet_from=2 * XH - rail_departure('rear'))
    # clearance: the rear knuckle (R22 + 1) and the point reflection about the pin (= where it is when folded) of everything of the rear rail
    # below y 100, + 1 mm
    below = rear_poly.intersection(sbox(XH - 200, 0, XH + 100, Y0))
    mir = affinity.rotate(below, 180.0, origin=(XH, Y0))
    cut = Point(XH, Y0).buffer(KN_RR + 1.0, 64).union(mir.buffer(1.0))
    return _ease(band.difference(cut).buffer(0))


# 20 mm tabs on the rails' top edges, up through slots in the deck; 'kick' = middle of the kick's top flat. They hold the deck sideways; only the kick's also holds it along the
# board (its slot fits closely in both directions, the others are longer): the rails may stretch against the deck. Two fixed places cost 5-8 kN per deck screw in V7.
# THREE per rail (30 Nov, evening). With two the deck just turned along with the rails: in the side load the rails bent sideways like one cantilever of 354 mm from the cross
# member to the hinge: the hinge end moved 15 mm, the rails had a safety factor of 1.15 and the thin bay panels 0.48 (needed: 1.5). A straight deck held at three places cannot
# follow that curve. By hand (scratch beam model, 0.3 mm of play): 141 -> about 90 MPa from the side force, the end moves 3-4 mm, at most 2.4 kN on a pair of tabs.
# The third one's x: free of the clips, the bay panels' screws and the leaf's, as far towards the hinge as that allows. The rails carry 98 MPa there in LC1 (the same everywhere between the feet).
RAIL_TAB_X = {'rear': ('kick', 301.0, 490.0), 'front': (629.0, 832.0, 'kick')}          # (4 Dec, PCBWay rules: the deck's slots 2 T + R = 15 mm from its kick bends: 290 -> 301, 840 -> 832)
KICK_TAB_SHIFT = 6.5          # (4 Dec) the kick's tab this far towards the tip from the middle of its run: its slot 15 mm from the last kick bend
RAIL_TAB_L, RAIL_TAB_LK = 14.0, 20.0          # length of the tabs, and of the one in the kick (it fits its slot closely)
RAIL_TAB_FOOT = (12.0, 5.5)  # where a tab leaves the rail's edge: a quarter ellipse, this long along the rail and this tall. A round foot is much worse for its size (2D model, rail in bending,
                             # 1 Dec, stress against a plain edge = 1: 20 mm tab with R4 1.90, with R5.5 1.78; 20 mm with 12 x 5.5 1.35; 14 mm with 12 x 5.5 1.32). R1.0 until 30 Nov
                             # (352 MPa, safety 1.28 and 1.46 in LC1), R3 (1.43 for 1.5 in LC2), R4 on 1 Dec (1.43 front, LC1; 1.34 rear, LC5)
RAIL_EASE = 3.0              # the rail's other inside corners (R5.5 made the front and rear rails overlap at the hinge, 1 Dec)
TAB_SLOT_END = (3.4, 8.0, 6.2)    # the deck's slots: straight beside the tab (0.2 mm of play), then wider for its feet, with round ends: R 6.2 from 3.4 to 8.0 mm past the tab's end. It begins to
                             # widen exactly at the tab's end, so the feet (z +-5) stay 0.4 mm or more off the deck and only the tabs' flat sides touch it. Until 1 Dec the ends were as wide as the
                             # slot and began before the feet ended: the feet's thin tips had 0.008 mm of play, the tabs 0.2, so the tips took the whole side load (LC2: the deck at 0.95 for 1.5)


def _straight_runs(pts, tol_deg=0.01):
    """merge consecutive collinear segments of a polyline into straight runs (the kick's 20 mm bend segments that do not turn)"""
    runs = [[pts[0], pts[1]]]
    for p in pts[2:]:
        a, b = runs[-1][0], runs[-1][-1]
        d0 = math.atan2(b[1] - a[1], b[0] - a[0]); d1 = math.atan2(p[1] - b[1], p[0] - b[0])
        if abs(math.degrees(d1 - d0)) < tol_deg: runs[-1].append(p)
        else: runs.append([b, p])
    return [(r[0], r[-1]) for r in runs]


def rail_tabs(half):
    """tab outlines (x, y) on a rail's top edge: RAIL_TAB_L long along the deck (the kick's: RAIL_TAB_LK), as tall as the deck (flush with its top), square to the deck.
    'kick' = the middle of the kick's top flat (the rail's last straight run): the kick's 20 mm bend segments are too short for a tab, so
    collinear segments are merged first (until 28 Nov the kick tab silently fell out when the kick went to 20 mm segments)."""
    top = _straight_runs(rail_band(half))
    out = []
    for xc in RAIL_TAB_X[half]:
        L_ = RAIL_TAB_LK if xc == 'kick' else RAIL_TAB_L
        if xc == 'kick':
            a, b = top[-1]; xc = 0.5 * (a[0] + b[0]) + (-1.0 if half == 'rear' else 1.0) * KICK_TAB_SHIFT
        for a, b in top:
            if min(a[0], b[0]) + L_ / 2 + 1.0 <= xc <= max(a[0], b[0]) - L_ / 2 - 1.0:
                ux, uy = b[0] - a[0], b[1] - a[1]; l = math.hypot(ux, uy); ux, uy = ux / l, uy / l
                nx, ny = -uy, ux
                if ny < 0: nx, ny = -nx, -ny
                yc = a[1] + (xc - a[0]) * uy / ux
                p0 = (xc - ux * L_ / 2, yc - uy * L_ / 2); p1 = (xc + ux * L_ / 2, yc + uy * L_ / 2)
                h = TD + 0.3
                out.append([p0, p1, (p1[0] + nx * h, p1[1] + ny * h), (p0[0] + nx * h, p0[1] + ny * h)])
                break
        else:
            raise AssertionError('rail tab at x %s does not fit on the %s rail: straight runs x %s' % (xc, half, [(round(a[0], 1), round(b[0], 1)) for a, b in top]))   # never drop one silently
    return out


def foot_height(d):
    """how tall a tab's foot is, d past the tab's end"""
    a, b = RAIL_TAB_FOOT; return b * (1.0 - math.sqrt(max(0.0, 1.0 - ((a - d) / a) ** 2))) if d < a else 0.0


def slot_half_width(d):
    """half the width of the deck's slot, d past the tab's end (0 past its round end)"""
    c1, c2, R = TAB_SLOT_END; q = max(c1 - d, d - c2, 0.0); return max(math.sqrt(R * R - q * q) if q < R else 0.0, 0.5 * (ZR1 - ZR0) + 0.2 if d <= 0.5 else 0.0)


def rail_with_tabs(half):
    """the rail's outline with its deck tabs: each tab's base reaches 1 mm into the rail; its feet are quarter ellipses (RAIL_TAB_FOOT); other inside corners get RAIL_EASE"""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    tabs, feet = [], []; a, b = RAIL_TAB_FOOT
    for (p0, p1, p2, p3) in rail_tabs(half):
        n = (np.array(p3) - np.array(p0)); n = n / np.linalg.norm(n); u = (np.array(p1) - np.array(p0)); u = u / np.linalg.norm(u)
        tabs.append(Polygon([tuple(np.array(p0) - n), tuple(np.array(p1) - n), p2, p3]))
        arc = [(d, foot_height(d)) for d in a * (1.0 - np.sin(np.linspace(0.0, math.pi / 2, 33)))[::-1]]          # from the tab's side (b tall) out to the rail's edge
        for q, s_ in ((np.array(p1), 1.0), (np.array(p0), -1.0)):
            feet.append(Polygon([tuple(q + u * s_ * x + n * y) for x, y in [(-1.0, -1.0), (-1.0, b)] + arc + [(a, -1.0)]]).buffer(0))
    for d in np.linspace(0.5, RAIL_TAB_FOOT[0], 60):                                      # where a foot is taller than 0.03 mm, it must stay clear of the deck beside it
        if foot_height(d) > 0.03: assert slot_half_width(d) >= 0.5 * (ZR1 - ZR0) + 0.4, 'a tab\'s foot would touch the deck\'s slot %.1f mm past the tab' % d
    from shapely.geometry import Point
    k = RAIL_TAB_X[half].index('kick'); base = Polygon(rail_outline(half))
    pg = ease_inside(unary_union([base] + [t_ for i, t_ in enumerate(tabs) if i != k] + [q for i, q in enumerate(feet) if i // 2 != k]), RAIL_EASE)
    (p0, p1, _, _) = rail_tabs(half)[k]; u_ = (np.array(p1) - np.array(p0)) / np.linalg.norm(np.array(p1) - np.array(p0))
    pg = unary_union([pg, tabs[k]]).difference(unary_union([Point(*(np.array(p0) - u_ * 1.5)).buffer(1.5, 32), Point(*(np.array(p1) + u_ * 1.5)).buffer(1.5, 32)]))     # the kick's tab fits its
    # slot closely: half-round grooves beside its root instead of feet
    assert pg.geom_type == 'Polygon' and not pg.interiors, 'rail + tabs is not one outline'
    return [tuple(p) for p in list(pg.exterior.coords)[:-1]]


RAIL_POLYS = {}
def rail_outline(half):
    if not RAIL_POLYS:
        rp = _rear_rail_poly(); RAIL_POLYS['rear'] = rp; RAIL_POLYS['front'] = _front_rail_poly(rp)
    poly = RAIL_POLYS[half]
    return [tuple(p) for p in list(poly.exterior.coords)[:-1]]


def make_deck():
    for half in ('rear', 'front'):
        s, dsh = deck_sheet(half); K = DES['KICK'][half]
        dp = add('deck_' + half[0], 'Deck sheet, %s (%g mm 5052-H32, laser + 4 bends: 2 × %.0f° per curve, %.0f mm apart, inside R %g): lies on the rails; their tabs place it, '
                 'the deck clips hold it down' % (half, TD, K['b'], K['seg'], dsh.r), half, 'deck_' + half[0], s, mat='al5052', color=COL['deck'], file='deck_%s' % half, proc='LASER+BEND',
                 bend=dict(kind='kick', n=4, ang=K['b'], seg=K['seg']))
        dp.sheet = dsh


def rail(half, side): return plate_by('rail_%s%s' % (half[0], side))


def both(half): return [(sd, sg, rail(half, sd)) for sd, sg in (('l', -1.0), ('r', 1.0))]


def make_rails():
    """4 rails, 2 shapes: the left and right one of each half are the same flat part (turned over), so every hole goes into both"""
    from shapely.geometry import Polygon
    for half in ('rear', 'front'):
        g = Polygon(rail_with_tabs(half))
        for side in ('l', 'r'):
            two = False                    # (6 Dec, design to cost: the front rails are one part again, cut twice: the left one carries the push-out spring holder's two empty holes, at x 842.5
                                           #  and 887 on its inner face. From 3 Dec until then they were two parts, the left one without those holes)
            nm = ('Rail, %s %s (10 mm 6061-T6, cut flat)' % (half, 'left' if side == 'l' else 'right')) if two else ('Rail, %s (10 mm 6061-T6, cut flat; left and right are the same part)' % half)
            Plate('rail_%s%s' % (half[0], side), nm + ': follows the deck, ends %.0f mm before its tip, the end\'s bottom corner '
                  'cut %.0f × %.0f' % (RAIL_END_GAP, RAIL_END_CH, RAIL_END_CH), half, g, (0, 0, ZR0 if side == 'r' else -ZR1), EX_, EY_, ZR1 - ZR0, color=COL['alu_dark'],
                  file='rail_%s%s' % (half, ('_left' if side == 'l' else '_right') if two else ''), bom='rail_%s%s' % (half, ('_' + side) if two else ''))


# ---------------------------------------------------------------- deck brackets: hold the decks down; the rails' tabs place them
# The deck and the rails must be free to stretch against each other (two fixed stations put 5-8 kN across each deck screw in V7's runs). So no deck screw is fixed: at each bracket a countersunk M4
# pulls the deck down through a rubber washer. The ordered Motedis ALUBR20 has
# two round 5.5 mm holes, 10 mm from the outside corner. The rail tabs locate the deck.
# Its nominal 0.25 mm radial clearance around an M5 is not a slotted adjustment.
BRK = dict(leg=20.0, w=18.0, t=3.0, hole=5.5, at=10.0, drop=4.5, rub=(8.0, 4.3, 3.0), x={'rear': (162.0, 248.0, 530.0), 'front': (800.0, 934.0)}, drop_at={('front', 934.0): 1.8}, pocket=(('rear', 162.0),), pocket_d=13.0)          # (4 Dec: the two rear ones near the kick's
#   (6 Dec, design to cost: the front pair at x 650 is gone. The front deck has no seal to hold down; its hinge end is placed by the rail's tab at x 629 and held down at 800. That pair's M5 hole
#   was the edge of the whole front half's least margin, rail_fr 1.013 in LC5 at (649.4, 138.1): 12 fasteners, 2 brackets and 2 rubber washers fewer)
#   bends cannot move: 162's nut sits in the spacer plates between two cross-plate slots, 248 between the kick's bends, the bulkhead's ears and the spacer plates. dfm8 lists them for PCBWay to confirm)
                                        # drop_at: on the front kick the bracket would reach the lock bar's screw (its rail is 37.5 mm high, so the hole is near its middle anyway). pocket: there the spacer plates lie on
                                        # the rail's inside: the bolt's nut sits in a hole through them (cad8_rear)


def bracket_bolt(half, x):
    """(the bracket's corner on the deck side of its leg, the deck's slope there, square to it, its bolt) in (x, y)"""
    (xa, ya), (xb, yb) = [(q, y_under(half, q)) for q in (x - 8.0, x + 8.0)]; tx = unit([xb - xa, yb - ya]); nx = np.array([-tx[1], tx[0]]); nx = -nx if nx[1] < 0 else nx
    o = np.array([x, y_under(half, x) - 0.3]) - nx * BRK['drop_at'].get((half, x), BRK['drop']); return o, tx, nx, o - nx * BRK['at']


def y_top(half, x): return y_under(half, x) + TD + 0.3


DECK_HOLES = []                         # (half, (x, y, z) on the deck's top, (nx, ny), d): countersunk holes the decks get


def make_clips():
    """Ten Motedis ALUBR20 angles; both fasteners pass through their round Ø5.5 holes. (9 Dec) Both are M4: the angle's two holes sit 10 mm from its outside corner, so the side
    screw's head and the deck screw's washer and lock nut meet inside the angle (the two at x 934 now hang 1.8 mm below the deck, was 2.0: their M4 x 20 ends 1.1 mm past its nut). With M5 the button head's top (5.75 mm from the rail) reached 0.37 mm into the M5 nut's corners
    (5.38) and touched its washer, so the nut could not be turned home. M4: a flanged button head (ISO 7380-2, 2.2 high, its flange spreads the clamp on the 6063 angle) and an
    M4 nut (7 across flats): 0.76 mm between them at the sharp corners. The two front ones at x 934 (2 mm drop) are M4 x 20: an M4 x 25 left 5.9 mm of thread below its nut, and the
    nut could not be brought onto it past the lock bar's screw from outside"""
    C = BRK; DECK_HOLES.clear()
    k = 0
    at_, t_ = C['at'], C['t']
    ro, ri, rt = C['rub']
    # Unmodified vendor STEP (Motedis_ALUBR20.zip, www.motedis.com/shop/products_files/).
    # In its frame the two outside mounting faces lie on X=0 and Z=0, width runs along Y.
    angle = cq.importers.importStep(os.path.join(HERE, '..', 'parts', 'Motedis_ALUBR20.step')).val()
    for half, xs in C['x'].items():
        for x in xs:
            yu = y_under(half, x) - 0.3
            # the bracket follows the deck's slope there
            (xa, ya), (xb, yb) = [(q, y_under(half, q)) for q in (x - 8.0, x + 8.0)]
            tx = unit([xb - xa, yb - ya]); nx = np.array([-tx[1], tx[0]])
            if nx[1] < 0: nx = -nx
            for side, sg, rl in both(half):
                k += 1; nm = 'clip_%d' % k; T3 = np.array([tx[0], tx[1], 0.0]); N3 = np.array([nx[0], nx[1], 0.0]); Z3 = EZ_ * sg; dr = C['drop_at'].get((half, x), C['drop'])
                o = np.array([*bracket_bolt(half, x)[0], sg * ZR1]); P_ = lambda a, b, c: o + T3 * a + N3 * b + Z3 * c
                ox = o + sg * 10 * T3
                fr = mloc([[-Z3[i], -sg*T3[i], N3[i], ox[i]] for i in range(3)])
                ps, pd = P_(0, -at_, 0), P_(0, 0, at_)
                add(nm, 'Deck bracket Motedis ALUBR20 (20 × 20 × 18 mm, 3 mm wall, two Ø5.5 mm holes)', half,
                    'deckbracket', angle.moved(fr), mat='al6063', color=COL['alu'], proc='BUY', allow=[rl.id])
                sc = fastener('bhcsf', 4, 20, loc=at(*(ps + Z3 * t_), tuple(Z3)), body=half, into=[nm, rl.id], holes={nm: 'clr', rl.id: 'clr'}); HOLES[-1].update(nut=True, sk='clip')          # (10 Dec, fasteners:F10) screws8 'clip': its torque
                rl.hole3(ps, CLR[5], 'clr5'); pw, ax_ = np.array([ps[0], ps[1], sg * ZR0]), -Z3          # (the rail's Ø5.5 hole stays: the angle's own hole is 5.5 too)
                w5 = fastener('washer', 4, loc=at(*pw, tuple(ax_)), body=half, bom='washerM4', into=[sc.id, nm, rl.id])
                fastener('nyloc', 4, loc=at(*(pw + ax_ * L.DIN125[4][2]), tuple(ax_)), body=half, bom='nylocM4', into=[sc.id, w5.id])
                # the deck's screw: straight down through the deck and the bracket's round hole; rubber washer, steel washer, nyloc
                q = pd + N3 * (dr + TD + 0.3); DECK_HOLES.append((half, tuple(map(float, q)), (float(nx[0]), float(nx[1])), 4))          # (9 Dec: M4 again, see above; V9 had M5)
                sc = fastener('fhcs', 4, 20 if dr < 3.0 else 25, loc=at(*q, tuple(N3)), body=half, into=['deck_' + half[0], nm], holes={'deck_' + half[0]: 'csk', nm: 'clr'}); HOLES[-1].update(nut=True, sk='deck')          # (10 Dec, fasteners:F10) set by the rubber's squeeze, not a torque: study/hand8.py 'Deck joints'
                under = pd - N3 * t_
                rw = sleeve('clipr_%d' % k, 'Rubber washer M4 (%.1f × %.0f × %.0f, EPDM or neoprene; it passes the side screw\'s head on its way up the deck screw; 10 Dec: 8 across, the hollow punch the tools list has, no 9 mm punch is sold where we looked)' % (ri, ro, rt), half, under, -N3, rt, ro, ri, 'rubberM5s', allow=[nm, sc.id], mass=0.0004, color=COL['rubber'], mat='rubber')
                w_ = fastener('washer', 4, loc=at(*(under - N3 * rt), tuple(-N3)), body=half, bom='washerM4', into=[rw.id, sc.id])
                fastener('nyloc', 4, loc=at(*(under - N3 * (rt + L.DIN125[4][2])), tuple(-N3)), body=half, bom='nylocM4', into=[sc.id, w_.id])


# ================================================================ 3. HINGE: one Ø16 pin, rear rail knuckles (outside) + front leaves (inside)
# z layers (right side; left mirrors):  grip 0-50 | cord drum 50.5-60.5 (right side only) | grip end plate 61.5-67.5 | lock strut 68-76 | 2 mm gap | front leaf 78-88 | rail 88-98.
# Near the pin nothing of the front half lives inside z 78, so the end plate can drive the strut across the hinge without anything folding through it.
ZE0, ZE1 = 61.5, 67.5          # grip end plate (6 mm)
DRV_SP = 2.0                   # spacer under the drive screw's head (until 1 Dec its tip stuck 2 mm out of the end plate, into the hand's room)
ZH0, ZH1 = 68.0, 76.0          # lock strut (8 mm)
KN_RL = 22.0                   # front leaf's knuckle R22 round the Ø16 pin
LK = dict(r_P=28.5, th_P=219.0, lam=49.0, r_D=33.0, rel=49.0, tail=38.5, band=61.0,
          foot=11.0,                        # the leaf's tail round the notch (R)
          boss=10.0, arm=8.0, hub=19.0)     # the strut round the tip screw (R), half its arm's width, round its pivot sleeve (R)
DET = dict(r=16.8, ang0=20.0)    # hinge-lock detent: spring plunger in the rear rail, 16.8 mm from the strut's pivot (clear of its washers and of the leaf's tail); a Ø4.2 hole in the strut sits under it locked and open
PIN_CUT = 16.3                   # hinge-pin holes, as cut (16.1 to 16.5 at the shop's ±0.2; until 1 Dec 16.2, which could be as small as the pin): the pin is 16 h6 and the rider's weight always pulls the hinge the same way
PIV_CUT = 18.3                   # the strut's pivot hole, as cut: it turns on a Ø18 needle bearing inner ring
PIV_BOLT = 12.5                  # the rail's hole for the pivot's M12 (until 1 Dec 13.5): if its friction ever lets go, the pivot moves 0.25 mm at most (0.35 at ±0.2), not 0.75
LOCK_HEAD = 10.0                 # Ø of an M6 cap screw's head (ISO 4762, 6 high; up to 10.22 if knurled): the lock's two pins a side are these heads
LOCK_SLOT = 5.25                 # half the width of their slots (10.3 to 10.7 at ±0.2: a knurled head always fits; until 1 Dec 5.15, so 10.1 at worst)
TIP_L = 18.0                     # (10 Dec, order review fasteners:F9) the strut tip's DIN 912 M6: 18 long, so it ends 2.4 mm past its flange nut (washer 1.6 + strut 8 + nut 6 = 15.6). The M6 x 16 ended 0.4
#   past it, its chamfered end in the nut's last thread, on a class 8 nut at 89 % of its proof load; nothing is on its axis within 8 mm past the nut, locked (probe) or moving (collide8)


def _lock_geom():
    rP, thP = LK['r_P'], LK['th_P']
    P = np.array([XH + rP * math.cos(thP * D2R), Y0 + rP * math.sin(thP * D2R)])
    v = np.array([math.sin(thP * D2R), -math.cos(thP * D2R)])            # fold motion of P (clockwise about the pin)
    A = P + v * LK['lam']                                                # strut pivot on P's tangent: the prop force runs through it
    Hh = np.array([XH, Y0])
    Dd = Hh + (A - Hh) / np.linalg.norm(A - Hh) * LK['r_D']              # drive pin on the line pin-pivot (no sliding at the start)
    return P, A, Dd, v


LOCK_P, LOCK_A, LOCK_D, LOCK_V = _lock_geom()
LOCK_RATIO = float(np.linalg.norm(LOCK_A - LOCK_D) / LK['r_D'])           # grip twist / strut turn
LOCK_TWIST = LK['rel'] * LOCK_RATIO


def _rot2(p, c, ang):
    a = ang * D2R; d = np.asarray(p) - np.asarray(c)
    return np.asarray(c) + np.array([d[0] * math.cos(a) - d[1] * math.sin(a), d[0] * math.sin(a) + d[1] * math.cos(a)])


R_IN = 2.0                     # inside corners of the hinge parts
R_LEAF = 6.0                   # the inner leaf's inside corner between its knuckle and its bottom edge (1 Dec: with R2 it stood at 1.44 for 1.5 in LC1 with that side touching first)
LEAF_TOP = YDU - 1.3           # the leaf's top edge: 1 mm under the rail's


def leaf_poly(outer=False):
    """the hinge leaf; the outer one has no tail and no notch for the lock"""
    from shapely.geometry import Point, Polygon, LineString
    from shapely.ops import unary_union
    P, A = LOCK_P, LOCK_A
    kn = Point(XH, Y0).buffer(KN_RL, 64)
    band = Polygon(round_poly([(XH + 6.0, 100.7), (XH + 76.0, 100.7), (XH + 76.0, LEAF_TOP), (XH + 6.0, LEAF_TOP)], 8.0))      # nearly the rail's whole height
    neck = Polygon([(XH, Y0 + 8.0), (XH + 12.0, 100.7), (XH + 12.0, LEAF_TOP - 10.0), (XH + 5.0, LEAF_TOP - 18.0), (XH + 2.0, 121.0)])
    tail = Point(*P).buffer(LK['foot'], 48).union(LineString([(XH, Y0), tuple(P)]).buffer(LK['foot']))
    if outer:                                                           # straight sides from the pin to the screws. Cut flat below the pin: 8 mm further out than the rail it would touch the ground
        g = unary_union([kn, band]).convex_hull.intersection(Point(XH, Y0).buffer(LK['band'], 96))          # first (at 38.5 degrees of lean; now past 42). The pin pulls backwards: what holds it is behind
        return g.difference(Polygon([(XH - 60, 0), (XH + 90, 0), (XH + 90, 88.0), (XH - 60, 88.0)])).buffer(-2.0).buffer(2.0, 16)          # and above it; the 3.9 mm below are checked in the stress run
    lf = unary_union([kn, band, neck, tail])
    lf = lf.intersection(Point(XH, Y0).buffer(LK['tail'], 64).union(Polygon([(XH + 2, 0), (XH + 200, 0), (XH + 200, 300), (XH + 2, 300)])))
    lf = lf.intersection(Point(XH, Y0).buffer(LK['band'], 96))          # as long as the released lock pin allows (it sweeps 62.6-72.6 mm from the hinge pin while folding)
    a0 = math.degrees(math.atan2(P[1] - A[1], P[0] - A[0]))             # curved notch: the tip screw's head (Ø10) leaves along an arc about the strut's pivot
    notch = arc_slot(A, math.hypot(P[0] - A[0], P[1] - A[1]), a0, a0 - (int(LK['rel']) + 5), LOCK_SLOT)
    lf = unary_union([ease_inside(lf, R_IN), ease_inside(lf, R_LEAF).intersection(Point(XH + KN_RL, 100.7).buffer(3.0 * R_LEAF))])
    return lf.difference(notch).buffer(0)


# hinge leaves -> front rail: in sagging the hinge pin's whole pull enters the front rail only through these screws, above the pin's line, so they also take that twist.
# TWO leaves per rail (30 Nov, evening), one on each side, the rear rail turns between them. With one leaf beside the rail the pin pulled 10 mm out of line with where the rail's end
# pushes: 115 N·m on each side bent the thin rails sideways (138 MPa more in LC1, rails 0.75-1.01 and leaves 0.79 for 1.5 in the first front run) and the pin by 320 MPa.
# M8 x 30 10.9 button head on a washer, through outer leaf (8) + shim (1) + rail (10) into 9.4 mm of thread in the inner leaf. Layout: study/leaf_bolts8.py.
LEAF_BOLTS = ((XH + 19.5, 135.0), (XH + 30.5, 114.5), (XH + 39.5, 130.0), (XH + 48.0, 112.8))          # >= 11.5 mm (1.44 d) from every edge, >= 17 mm apart
LEAF_CSK = 16.3                 # (9 Dec) the seat's diameter at the face for a DIN 7991 M8 head (at most Ø16.0): with PCBWay's standard ±0.3 every seat is 16.0 or more, so the head sits
LEAF_CSK_TOL = 0.3               # at or below flush (no special tolerance to confirm). The two seats keep 1.28 mm of metal between them (PCBWay: 0.5), 0.41 mm if both come out 0.3 big and
LEAF_HOLE_POSITION_TOL = 0.2     # 0.2 mm off towards each other. Until 7 Dec the STEP had Ø15.0 seats (cad8_base.csk drew dk_cut - 1.0) and the drawing asked for ISO 10642's Ø17.9
LEAF_HOLE = 8.4                # the rail's holes for them (ISO 273 'fine')
PIN_L = 215.0                  # hinge pin: 0.5 mm past the outer leaves on each side, so its end screws never clamp them


def rail_shim(lq):
    """the hinge shim: the part of the outer leaf that lies on the front rail"""
    from shapely.geometry import Polygon
    rail_outline('front'); g = lq.intersection(RAIL_POLYS['front'].buffer(-0.5)); g = g if g.geom_type == 'Polygon' else max(g.geoms, key=lambda q: q.area); return g.buffer(-2.0).buffer(2.0, 16)


def make_hinge():
    lp, lq = leaf_poly(), leaf_poly(True); sh = rail_shim(lq)
    for side, sg in (('r', 1.0), ('l', -1.0)):
        rf, rr = rail('front', side), rail('rear', side)
        side_name = 'right' if sg > 0 else 'left'
        lf = Plate('leaf_' + side, f"Front hinge leaf, inner {side_name} (10 mm 6061-T6, cut flat): on the front rail's inner face; a curved notch holds the lock screw's head",
                   'front', lp, (0, 0, ZLV0 if sg > 0 else -ZLV1), EX_, EY_, ZLV1 - ZLV0, file='hinge_leaf_' + side_name, bom='leaf', allow=['pin', rf.id, rr.id])
        lo = Plate('leafo_' + side, 'Front hinge leaf, outer (8 mm 6061-T6, cut flat; left and right the same): on the front rail\'s outer face, the rear rail turns between it and the '
                   'inner leaf', 'front', lq, (0, 0, ZLW0 if sg > 0 else -ZLW1), EX_, EY_, ZLW1 - ZLW0, file='hinge_leaf_outer', bom='leafo', allow=['pin', rr.id])
        ls = Plate('lshim_' + side, 'Hinge shim (1 mm 5052-H32, cut flat; 2 the same): between the front rail and its outer leaf, so the rear rail turns freely between the leaves', 'front', sh,
                   (0, 0, ZR1 if sg > 0 else -ZLW0), EX_, EY_, HINGE_SHIM, mat='al5052', file='hinge_shim', bom='lshim', allow=[lo.id, rf.id])
        lf.hole(XH, Y0, PIN_CUT, 'lug'); rr.hole(XH, Y0, PIN_CUT, 'lug'); lo.hole(XH, Y0, PIN_CUT, 'lug')
        for (bx, by) in LEAF_BOLTS:
            # V9 (no threads in made parts): heads inside, lock nuts outside. The upper two: button heads (4.4 mm, no washer); the lower two: countersunk (the struts pass over them
            # while the board folds: collide8). Moving the bolts apart would break their 11.5 mm from every edge
            csk_ = (bx, by) in LEAF_BOLTS[1::2]
            # (9 Dec) the countersunk ones: their cone sets the screw on the inner leaf's seat, so the rail, shim and outer leaf get Ø9.0 (ISO 273 medium, 0.4 mm a side at the smallest)
            # for the ±0.2 hole positions of two parts; the button heads keep Ø8.4 in every plate and carry the joint once it slides
            for q in (rf, lo, ls): q.hole(bx, by, CLR[8] if csk_ else LEAF_HOLE, 'clr8')
            if csk_:                     # the two lower ones: the struts pass over them while folding: countersunk, at or below flush with the specified heads
                lf.csk3((bx, by, sg * ZLV0), 8, face_diameter=LEAF_CSK)
                sc_ = fastener('fhcs', 8, 40, loc=at(bx, by, sg * ZLV0, (0, 0, -sg)), body='front', into=[lf.id, rf.id, ls.id, lo.id], holes={lf.id: 'csk', rf.id: 'clr', lo.id: 'clr'})
                HOLES[-1].update(k_e=1.25, sk='leafc', nut=True)
            else:
                lf.hole(bx, by, LEAF_HOLE, 'clr8')
                sc_ = fastener('bhcs', 8, 40, loc=at(bx, by, sg * ZLV0, (0, 0, -sg)), body='front', into=[lf.id, rf.id, ls.id, lo.id], holes={lf.id: 'clr', rf.id: 'clr', lo.id: 'clr'})
                HOLES[-1].update(k_e=1.25, sk='leaf', nut=True)
            w_ = fastener('washer', 8, loc=at(bx, by, sg * ZLW1, (0, 0, sg)), body='front', bom='washerM8', into=[lo.id, sc_.id])
            # (4 Dec) a full-height class 10 hex nut with medium thread locker: a DIN 985 M8 lock nut (class 8 = ISO 04) holds about 14 kN, these bolts reach 18
            fastener('hnut', 8, loc=at(bx, by, sg * (ZLW1 + L.DIN125[8][2]), (0, 0, sg)), body='front', bom='hnutM8', into=[lo.id, sc_.id, w_.id])
    sleeve('pin', 'Hinge pin Ø16 g6 or h6 × %.0f, hardened and ground, an M8 thread at least 16 deep in both ends (JLCMC or Misumi, cut to length)' % PIN_L, 'rear', (XH, Y0, -PIN_L / 2), EZ_, PIN_L, 16.0, 0.0,          # (10 Dec, hardware:F12: as its order line)
           'pin16', allow=['rail_rl', 'rail_rr', 'leaf_l', 'leaf_r', 'leafo_l', 'leafo_r', 'grip'], tap=(8, 20.0, 2))
    pin_hole('pin', 16.0, (XH, Y0, ZLW1), (0, 0, -1), 2 * ZLW1, {'leafo_r': 'lug', 'rail_rr': 'lug', 'leaf_r': 'lug', 'leaf_l': 'lug', 'rail_rl': 'lug', 'leafo_l': 'lug'})
    HOLES[-1]['k_e_of'] = {'leafo_l': 0.72, 'leafo_r': 0.72}          # 12 mm below the pin only: cut flat there for the lean. The pin pulls them backwards, where they have 22 mm; study/hand8.py checks
                                                                  # tear-out, the metal beside the hole and the strip below it with the hinge's real forces
    for sg in (1.0, -1.0):
        w = fastener('washer', 10, loc=at(XH, Y0, sg * PIN_L / 2, (0, 0, sg)), body='rear', bom='washerM10', into=['pin'])          # M10 (20 x 2): keeps the pin in the 16.3 holes, under the M8
        fastener('bhcs', 8, 16, loc=at(XH, Y0, sg * (PIN_L / 2 + L.DIN125[10][2]), (0, 0, sg)), body='rear', bom='screws', into=['pin', w.id])          # head (14). A large M8 washer (24) touched the
                                                                                                # ground first when leaning (41.5 degrees)


# ================================================================ 4. twist-grip hinge lock
GRIP = dict(D=33.0, bore=16.4, keys=3, key_w=4.6, key_r=12.4, key_ch=1.0, slot_w=5.0, slot_r=12.7, hub=20.5,      # (no thinner necks: the version with cords needs them for its drum)
            R2=25.1, R2_deg=(245.0, 490.0))           # the end plates' hub is this big where nothing is beside it: a part of at least 50 x 50 can be tapped


def make_lock():
    """Twist-grip hinge lock. The grip (3D-printed, one piece, turns on the hinge pin) has 3 keys at each end, in slots of the end plates' bores. Each end plate turns a strut through
    the head of an M6 screw in the strut's slot. The strut's tip (another M6 head) sits in the leaf's curved notch: it props the hinge open, and the prop force runs through the strut's
    pivot, so no load can turn it. The grip carries no riding load: spring plungers hold the struts locked or open."""
    from shapely.geometry import Point, LineString, Polygon
    from shapely.ops import unary_union
    P, A, Dd, v = LOCK_P, LOCK_A, LOCK_D, LOCK_V
    hx, hy = XH, Y0; Hh = np.array([XH, Y0]); G = GRIP
    u = (A - Hh) / np.linalg.norm(A - Hh); n_ = np.array([-u[1], u[0]]); a_u = math.degrees(math.atan2(u[1], u[0]))
    key_deg = [a_u + 180.0 + 360.0 / G['keys'] * k for k in range(G['keys'])]
    ge = ZE0 - 0.3; g = cyl(G['D'] / 2, (hx, hy, -ge), (hx, hy, ge))
    for dg in key_deg:
        # (10 Dec, order review made-parts:F6) the keys' two outer corners chamfered 1 mm at 45 degrees: square, they cleared the slots' R0.8 corners by 0.02 mm (now 0.7; the sides keep their
        # 0.2 mm and the end its 0.3). r0..key_r radially, +-key_w/2 across
        r0, r1, hw_, ch_ = G['bore'] / 2 - 1.0, G['key_r'], G['key_w'] / 2, G['key_ch']
        key_pts = [(r0, -hw_), (r1 - ch_, -hw_), (r1, -hw_ + ch_), (r1, hw_ - ch_), (r1 - ch_, hw_), (r0, hw_)]
        for z0, z1 in ((-ZE1 + 0.3, -ZE0 + 2.0), (ZE0 - 2.0, ZE1 - 0.3)): g = g.fuse(L.extrude_xy(key_pts, z0, z1).rotate(V(0, 0, 0), V(0, 0, 1), dg).translate(V(hx, hy, 0)))
    g = g.cut(cyl(G['bore'] / 2, (hx, hy, -80), (hx, hy, 80))).clean()
    add('grip', 'Grip (3D-printed PA12, one piece, Ø%.0f × %.0f, 3 keys at each end): turns on the hinge pin; TWIST it %.0f° to unlock the hinge. Carries no riding load' % (
        G['D'], 2 * ge, LOCK_TWIST), 'grip', 'grip', g, mat='pa12', mass=0.10, color=COL['grip'], file='grip', proc='PRINT', allow=['pin', 'endp_l', 'endp_r'])
    slot_path = [tuple(_rot2(_rot2(Dd, Hh, LOCK_RATIO * a_), A, a_)) for a_ in np.linspace(-3.0, LK['rel'] + 3.0, 60)]   # the drive pin's path seen from the strut
    dp = A + DET['r'] * np.array([math.cos(math.radians(DET['ang0'])), math.sin(math.radians(DET['ang0']))])
    det_h = (dp, _rot2(dp, A, LK['rel'])); hw = LOCK_SLOT                         # slot: 0.25 mm a side round the screw's head
    sp = unary_union([Point(*A).buffer(LK['hub'], 48), LineString([tuple(A), tuple(P)]).buffer(LK['arm'], 32), Point(*P).buffer(LK['boss'], 48),
                      LineString(slot_path).buffer(11.15, 32), LineString([tuple(A), tuple(Dd)]).buffer(9.0)])          # (V9: the detent's two arms are gone with it)
    pin_path = LineString([tuple(_rot2(Hh, A, a_)) for a_ in np.linspace(-3.0, LK['rel'] + 3.0, 60)]).buffer(9.0, 32)      # the hinge pin (R8) seen from the strut as it opens, 1 mm to spare
    sp = ease_inside(sp.difference(pin_path).buffer(0), R_IN).difference(LineString(slot_path).buffer(hw, 32).buffer(0.5, 16).buffer(-0.5, 16))
    if sp.geom_type != 'Polygon': sp = max(sp.geoms, key=lambda q: q.area)
    wall = min(LineString(sp.exterior.coords).distance(LineString(r.coords)) for r in sp.interiors)
    assert wall >= 3.0, 'the strut has only %.2f mm of metal beside its slot' % wall
    ep_ = unary_union([Point(hx, hy).buffer(G['hub'], 96), Point(*Dd).buffer(9.5, 64),
                       Polygon([tuple(Hh + n_ * 9.5), tuple(Dd + n_ * 9.5), tuple(Dd - n_ * 9.5), tuple(Hh - n_ * 9.5)])])
    sec = Polygon([tuple(Hh)] + arc(hx, hy, G['R2'], *G['R2_deg'], n=90)); ep_ = ease_inside(unary_union([ep_, sec]).buffer(0), R_IN).buffer(-1.5, 16).buffer(1.5, 16)
    bore = unary_union([Point(hx, hy).buffer(16.5 / 2, 96)] + [LineString([tuple(Hh), tuple(Hh + G['slot_r'] * np.array([math.cos(math.radians(d_)), math.sin(math.radians(d_))]))]).buffer(G['slot_w'] / 2, cap_style=2) for d_ in key_deg])
    bore = bore.buffer(-0.8, 16).buffer(0.8, 16)
    for side, sg in (('l', -1.0), ('r', 1.0)):
        rr = rail('rear', side)
        # (10 Dec, order review fasteners:F1 / made-parts:F1) a LEFT and a RIGHT part: the same outline (cut from the same DXF, seen from its front face, +z), but each plate's
        # pressed-in nut stands on the hand's side, which is the back face (-z) on the right and the front face (+z) on the left. The outline is not mirror-symmetric, so a plate
        # with its nut on the wrong face cannot be turned over (its extra metal would meet the strut-tip nut when locked). Until 10 Dec one file 'grip_end_plate' x 2, 'left and right
        # the same', and its drawing showed a plain hole: the nut was on no drawing and in no quote
        nut_face = 'FRONT' if -sg > 0 else 'BACK'                                    # the nut's body stands on the face its normal (0, 0, -sg) points out of
        hand_ = 'right' if sg > 0 else 'left'
        ep = Plate('endp_' + side, 'Grip end plate, %s (6 mm 6061-T6, cut flat; one PEM CLS-M6-2 pressed in by the shop, its body on the %s face as drawn): its bore\'s 3 slots take the grip\'s keys; '
                   'the head of its M6 screw turns the lock strut' % (hand_, nut_face),
                   'grip', ep_.difference(bore), (0, 0, ZE0 if sg > 0 else -ZE1), EX_, EY_, ZE1 - ZE0, file='grip_end_plate_' + hand_, bom='endplate', allow=['grip', 'pin'])
        zo = sg * ZE1
        # V9 (no threads in made parts): a pressed-in nut PEM CLS-M6-2 instead of a thread. Its round body (Ø11.2 x 4.1, no edges) stands on the hand's side: on the strut's side it would not
        # fit the strut's slot (10.5 wide), and a loose nut cannot be held there. The screw's tip ends flush with the nut's end
        zi = sg * ZE0; ep.hole(Dd[0], Dd[1], 2 * pem_hole_r('CLS-M6-2'), 'pem6')
        add('pemg_' + side, 'Self-clinching nut PEM CLS-M6-2 (pressed in by the shop): the grip end plate\'s drive screw', 'grip', 'pem6', pem_nut('CLS-M6-2', (Dd[0], Dd[1], zi), (0, 0, -sg)),
            mat='steel', mass=0.003, color=COL['steel'], proc='BUY', allow=[ep.id, 'grip'])
        ds = sleeve('drv_s_' + side, 'Steel spacer Ø10 / Ø6.2 × 2 under the drive screw\'s head: its tip ends flush with the end plate, nothing sticks out towards the hand', 'grip', (Dd[0], Dd[1], zo), (0, 0, sg), DRV_SP, 10.0, 6.2,
                    'sleeve10x2', allow=[ep.id, 'strut_' + side])
        sc6 = fastener('shcs', 6, 12, loc=at(Dd[0], Dd[1], zo + sg * DRV_SP, (0, 0, sg)), body='grip', into=[ep.id, ds.id, 'strut_' + side, 'pemg_' + side], holes={ep.id: 'pem'})          # thread locker; its head stays inside the strut's thickness
        # ---- strut
        st = Plate('strut_' + side, 'Hinge-lock strut (8 mm 6061-T6, cut flat; left and right the same): its Ø18.3 hole turns on a hardened ring IR 12 × 18 × 16; the head of its M6 screw props the leaf; the load line passes '
                   'through its pivot', 'hook' + side, sp, (0, 0, ZH0 if sg > 0 else -ZH1), EX_, EY_, ZH1 - ZH0, color=COL['red'], file='hinge_lock_strut', bom='strut')
        st.hole(A[0], A[1], PIV_CUT, 'pin'); st.hole(P[0], P[1], CLR[6])
        w1 = fastener('washer', 6, loc=at(P[0], P[1], sg * ZH1, (0, 0, sg)), body='hook' + side, bom='washerM6', into=[st.id])
        sc = fastener('shcs', 6, TIP_L, loc=at(P[0], P[1], sg * (ZH1 + 1.6), (0, 0, sg)), body='hook' + side, into=[st.id, 'leaf_' + side, w1.id], holes={st.id: 'clr'}); HOLES[-1].update(nut=True, sk='tip')   # its head (z 77.6-83.6) sits in the leaf's notch
        fastener('fnut', 6, loc=at(P[0], P[1], sg * ZH0, (0, 0, -sg)), body='hook' + side, bom='fnutM6', into=[st.id, sc.id])          # flange nut + thread-locker (the V8 cord drum beside it is gone)
        # ---- pivot: M12 x 45 10.9, 90 N·m, from the rail's outer face: hardened washer, rail, 2 hardened washers (13 x 24 x 2.5), a hardened inner ring Ø18 x 16 (the strut and 6
        # shims on it), a full class 10 nut: a thin nut or a plain steel sleeve would not take the 29-57 kN. The ring's ends press with Ø12.6 to 16.3: its outer edges taper over 1.5 mm (NTN catalogue 2300/E, p. B-128 to B-130, read 1 Dec; 30 degrees assumed, its
        # drawing shows less). Until 1 Dec a DIN 179 drill bush: its hole is rounded by 2 mm at one end (Kipp K1021), which left a ring 1 mm wide. Left and right the same
        rr.hole(A[0], A[1], PIV_BOLT, 'clr12')
        p = lambda z: (A[0], A[1], sg * z)
        wo = sleeve('piv_wo_' + side, 'Hardened washer M12 (ISO 7089, 13 × 24 × 2.5, 300 HV)', 'rear', p(ZR1), (0, 0, sg), 2.5, 24.0, 13.0, 'washerM12h')
        bt = fastener('hbolt', 12, 45, loc=at(*p(ZR1 + 2.5), (0, 0, sg)), body='rear', into=[rr.id, wo.id, st.id], holes={rr.id: 'clr'}); HOLES[-1].update(nut=True, pivot=st.id, sk='strut')          # (V9: a hex bolt, 19 across flats like its nut (DIN 931 / 934 as ordered): no 10 mm hex key)
        for k in range(2): sleeve('piv_w_%s%d' % (side, k), 'Hardened washer M12 (ISO 7089, 13 × 24 × 2.5, 300 HV)', 'rear', p(88.0 - 2.5 * k), (0, 0, -sg), 2.5, 24.0, 13.0, 'washerM12h', allow=[bt.id])
        sl = sleeve('piv_s_' + side, 'Needle bearing inner ring IR 12 × 18 × 16 (hardened and ground): the strut turns on it', 'rear', p(83.0), (0, 0, -sg), 16.0, 18.0, 12.02, 'ir12x18x16', allow=[bt.id, st.id])
        # (10 Dec, order review hardware:F3) the stack on the ring is 14.1 mm of metal (5 inner shims 5.1 + strut 8 + 2 outer shims 1.0) in its 16: the O-ring at 1.9 (0.6 mm, 24 %).
        # Until 10 Dec 13.8 (it settled at 2.2, 12 %, not the 2.0 drawn) with 0.1 mm of air twice. The outer shims have no flat stop: their Ø18 bore lies beyond the DIN 934 nut's
        # flat face (dw 17.2 at least), so they ride up to 0.29 mm onto its 30-degree corner chamfer; a hardened washer under the nut has no room (the bolt's tip is 1.0 mm from the
        # bay panel's leg). So the guide measures and shims the stack to 0.6 ± 0.1 and bench-tests the hold; hand8 'Struts held by their O-rings' checks the hold at the 0.2 mm that
        # leaves. (k 4 stays the O-ring; k 7 is the fifth inner shim)
        for k, (z0, t_) in enumerate(((83.0, 2.0), (81.0, 2.0), (79.0, 0.5), (78.5, 0.3), (77.9, 1.9), (68.0, 0.5), (67.5, 0.5), (78.2, 0.3))):
            if k == 4: sleeve('piv_c_%s%d' % (side, k), 'O-ring 18 × 2.5, NBR 70, squeezed to %.1f mm (about 125 N, est): its friction holds the strut locked or open (V9, instead of a plunger)' % t_, 'rear', p(z0), (0, 0, -sg), t_, 23.6, 18.1, 'oring18', allow=[sl.id], mat='rubber', color=COL['rubber'])
            else: sleeve('piv_c_%s%d' % (side, k), 'Shim washer DIN 988 18 × 25 × %.1f' % t_, 'rear', p(z0), (0, 0, -sg), t_, 25.0, 18.1, 'shim988_18x%.1f' % t_, allow=[sl.id])
        fastener('hnut', 12, loc=at(*p(67.0), (0, 0, -sg)), body='rear', bom='hnutM12', into=[bt.id, sl.id])          # (DIN 934, 10 tall since 10 Dec: the bolt ends 1.5 mm past it, 1.0 mm in front of the bay panel's leg on the left)
        pin_hole('piv_' + side, 18.0, p(83.0), (0, 0, -sg), 16.0, {st.id: 'pin'}); HOLES[-1].update(k_e=1.0, lig_min=5.0)          # the strut only pushes towards its tip (37 MPa on the bush): its hub's outer side carries nothing
        # ---- detent: spring plunger M8 in the rear rail; its round nose clicks 1 mm into the strut's Ø4.2 holes (Elesa-Ganter's data sheet, read 1 Dec: M8 x 16 body, pin 3.8 -0.1, 2 mm travel, 23 to 59 N)
        # V9: no detent plunger (it needed a thread in the rail, and a nut or collar has no room beside the pivot's washers). An O-ring squeezed on the pivot (piv_c_*4, below) holds the strut
        # by friction; the slot's two ends are the stops for 'locked' and 'open'          # 5 mm of thread: it only holds its own 59 N spring
