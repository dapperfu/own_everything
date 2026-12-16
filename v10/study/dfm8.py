"""dfm8.py — every made part against the rules PCBWay publishes for laser-cut and bent sheet metal (its pages read again 4 Dec 2026, every page of its sheet-metal
service, help center and blog: RULES below, each with its number and the page it comes from), cross-checked against JLCCNC, SendCutSend, Protolabs and Xometry.

FAIL = PCBWay cannot make it as drawn (a limit on one of its service pages, or a part no flat sheet folds into); NOTE = a stricter guideline from one of its blogs or another
shop, listed for the quote's review (a person at PCBWay decides). Where PCBWay's own pages disagree the strictest number of its service pages is the FAIL limit.

Flat parts (cad8_base.Plate, their exact outlines): thickness, size, holes, slots, webs, inside corners, countersinks (size, depth, web, rim to rim), threads (edge distances, pilot size), material.
Bent parts (every LASER+BEND part): first the SOLID as PCBWay reads the STEP: one body; every joint between two walls a real bend (two coaxial cylinders, radii R and R + T: a sharp joint
is a theoretical R0 bend); no closed loop of walls (two flanges from adjacent edges joined in their corner: no flat sheet folds into that). Then its sheet (sheet8): the flat pattern
(one piece, no overlaps, its area x T = the volume), and per bend: angle, radius, flange length on both sides, the relief at each end, holes and countersinks near it, pressed-in nuts,
gaps between flanges that meet in a corner.
Writes ../out/dfm8.json.  python dfm8.py [--only file ...]   Exit code 1 if anything fails."""
import sys, os, math, json, re
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'model'))
import cadquery as cq
from shapely.geometry import Point, Polygon, LinearRing, LineString, box as sbox
from shapely.ops import unary_union
from shapely import affinity

PB = 'https://www.pcbway.com/rapid-prototyping/Sheet-metal/'
PBB = 'https://www.pcbway.com/blog/'
# every numeric rule: key -> (FAIL or NOTE, value, what, source). Values in mm unless said; T = thickness, R = inside bend radius
RULES = {
    # ---- materials and sizes
    'materials': ('FAIL', ('al5052', 'al6061', 'st235', 'ss304', 'pmma'), 'a material PCBWay cuts and bends: Al 5052-H32, Al 6061-T6, mild steel 1018 (our st235 key: ordered as 1018, checked at 235 MPa), SS 304, PMMA', PB + 'bending.html'),
    'laser_t': ('FAIL', (0.5, 10.0), 'laser cutting 0.5-10 mm thick', 'https://www.pcbway.com/rapid-prototyping/sheet-metal/'),
    'bend_t': ('FAIL', (0.5, 6.0), 'bending 0.5-6 mm thick', 'https://www.pcbway.com/rapid-prototyping/sheet-metal/'),
    'cut_size': ('FAIL', (10.0, 3000.0, 1500.0), 'laser-cut part at least 10 x 10, at most 3000 x 1500', PB + 'sheet-cutting.html'),
    'sheet_al': ('FAIL', (2430.0, 1210.0), 'aluminium sheet 2440 x 1220 with 5 mm kept free along each edge', PB + 'bending.html'),
    'sheet_st': ('FAIL', (2990.0, 1490.0), 'steel sheet 3000 x 1500 with 5 mm kept free along each edge', PB + 'bending.html'),
    'bend_blank': ('FAIL', (3000.0, 1500.0, 3.0), 'a bent part\'s flat blank at most 3000 x 1500, the finished part at least 3 x 3', PB + 'bending.html'),
    'bend_len': ('FAIL', 3000.0, 'longest bend 3 m', PB + 'bending.html'),
    # ---- laser cutting (flat outlines and every flat pattern)
    'hole_min': ('FAIL', 0.5, 'hole or cut-out at least 0.5 T across', PB + 'Laser-Cutting.html'),
    'web_min': ('FAIL', 0.5, 'metal between two cuts, or a cut and the edge, at least 0.5 mm', PB + 'sheet-cutting.html'),
    'web_ours': ('FAIL', (0.25, 2.5, 0.5, 1.5), 'our own laser limit: metal between cuts at least max(0.25 T, 2.5) over 4 mm, max(0.5 T, 1.5) up to 4 mm (stricter than PCBWay\'s 0.5)', PB + 'Laser-Cutting.html'),
    'inside_r': ('FAIL', 0.15, 'no sharp inside corner: a laser leaves at least its kerf (0.15-0.30 mm) as radius', PB + 'sheet-cutting.html'),
    'hole_t': ('NOTE', 1.0, 'hole at least 1.0 T across (enclosure guide; PCBWay\'s laser page allows 0.5 T)', PBB + 'PCB_Design_Layout/Complete_Sheet_Metal_Box_Design_Guide_for_Electronic_Enclosures_d1eab9ae.html'),
    'slot_t': ('NOTE', 1.0, 'slot at least 1.0 T wide (enclosure guide; PCBWay\'s laser page allows 0.5 T)', PBB + 'PCB_Design_Layout/Complete_Sheet_Metal_Box_Design_Guide_for_Electronic_Enclosures_d1eab9ae.html'),
    'hole_hole': ('NOTE', 1.5, 'hole edge to hole edge at least 1.5 T (2022 punching note)', PBB + 'Sheet_Metal/Design_Points_of_Sheet_Metal_Structure_f90d7ff0.html'),
    'hole_edge_x': ('NOTE', (2.0, 3.0), 'hole edge to part edge at least min(2 T, 3 mm) (Xometry EU cutting guide, cross-check)', 'https://xometry.pro/wp-content/uploads/2023/07/EN-Sheet-Cutting-Design-Guide.pdf'),
    # ---- countersinks
    'csk_d': ('FAIL', (3.5, 20.0), 'countersink 3.5-20 mm across at the face', PB + 'countersink-counterbore.html'),
    'csk_depth': ('FAIL', 0.70, 'countersink at most 0.70 T deep', PB + 'countersink-counterbore.html'),
    'csk_wall': ('FAIL', 0.5, 'at least 0.5 mm of straight hole under a countersink', PB + 'countersink-counterbore.html'),
    'csk_web': ('FAIL', 0.5, 'a countersink\'s rim at least 0.5 mm from any other cut and the edge (metal between cuts)', PB + 'sheet-cutting.html'),
    'csk_edge': ('NOTE', 2.0, 'countersink axis to the plate edge at least 2 x its big diameter', PBB + 'Countersink-Counterbore/Countersink_Counterbore_Holes_Design_Guidelines_f328f60a.html'),
    'csk_std': ('NOTE', {3: 6.5, 4: 8.6, 5: 10.8, 6: 12.8}, 'PCBWay\'s standard 90 deg countersink (M3 6.5, M4 8.6, M5 10.8, M6 12.8; +-0.3): a bigger one is called out on the drawing', PB + 'countersink-counterbore.html'),
    # ---- threads
    'tap_edge': ('FAIL', 2.0, 'tapped hole centre at least 2 x its thread size from an edge', PB + 'tapping.html'),
    'tap_feature': ('FAIL', 1.5, 'tapped hole edge at least 1.5 T from other cut features', PB + 'tapping.html'),
    'tap_pilot': ('FAIL', 0.05, 'a laser-cut pilot hole 0.05-0.08 mm over the drill size (heat-affected zone)', PB + 'tapping.html'),
    'tap_range': ('FAIL', (1.0, 18.0, 50.0), 'threads M1-M18, in parts of at least 50 x 50', PB + 'tapping.html'),
    # ---- bending: the body
    'one_body': ('FAIL', 1, 'one solid sheet-metal body per STEP', PB + 'sheet-cutting.html'),
    'real_bend': ('FAIL', 0.0, 'no theoretical R0 bend: every joint between two walls is a bend with its real inside radius (PCBWay reads it from the STEP)', PB + 'bending.html'),
    'uniform_t': ('FAIL', 0.02, 'uniform thickness: the part unfolds into one flat sheet (its area x T within 2 % of the volume)', PB + 'sheet-cutting.html'),
    'no_loop': ('FAIL', 0, 'flanges from adjacent edges are never joined: each needs its own corner (SendCutSend: "We can\'t bend intersecting lines that don\'t have separate flanges")', PBB + 'Sheet_Metal/Sheet_Metal_Bending_DFM_Guide_to_Prevent_Warping_Tearing_and_Bending_Deformation_5c476b7f.html'),
    'flat_one': ('FAIL', 0.05, 'the flat pattern is one piece with no overlaps (mm2)', PB + 'sheet-cutting.html'),
    'flange_gap': ('FAIL', 0.4, 'two flanges that meet in a corner keep at least 0.4 mm apart (SendCutSend)', 'https://sendcutsend.com/blog/guide-to-designing-bend-reliefs/'),
    # ---- bending: each bend
    'bend_angle': ('FAIL', (5.0, 175.0), 'bend angle 5-175 deg', PB + 'bending.html'),
    'bend_sharp': ('NOTE', 130.0, 'bends over 130 deg need PCBWay to confirm the tooling', PB + 'bending.html'),
    'bend_r': ('FAIL', {'al5052': 1.0, 'ss304': 1.0, 'st235': 1.0}, 'inside radius at least 1 T (PCBWay: 5052 1-2 T, 304 1-2 T, mild steel 1 T)', PBB + 'PCB_Design_Layout/Sheet_Metal_Bending_Design_Guide_DFM_Rules_Bend_Radius_Bend_Allowance_and_Ma_cd445f27.html'),
    'bend_r_one': ('NOTE', 1, 'one bend radius in a part (fewer tool changes)', PBB + 'PCB_Design_Layout/Sheet_Metal_Bending_Design_Guide_DFM_Rules_Bend_Radius_Bend_Allowance_and_Ma_cd445f27.html'),
    'k_factor': ('NOTE', 0.3, 'flat patterns developed with K 0.3 (PCBWay lists 0.3 / 0.5; it unfolds the STEP itself)', PB + 'bending.html'),
    'flange_min': ('FAIL', 4.0, 'every flange at least 4 mm (the machine\'s minimum bent height)', PB + 'bending.html'),
    'flange_4t': ('FAIL', (4.0, 0.5, 1.0), 'flange at least 4 T from the outside of the bend to its end, on both sides, over at least 50 % of the bend\'s length (100 % over 3.43 mm sheet)', PB + 'bending.html'),
    'flange_r4t': ('NOTE', 4.0, 'flange at least R + 4 T (bending guide blog)', PBB + 'PCB_Design_Layout/Sheet_Metal_Bending_Design_Guide_DFM_Rules_Bend_Radius_Bend_Allowance_and_Ma_cd445f27.html'),
    'flange_jlc': ('NOTE', {2.0: (8.0, 10.0), 2.5: (10.0, 12.0), 3.0: (13.0, 19.0), 4.0: (18.0, 26.0)}, 'JLCCNC\'s minimum flange (single bend / between two bends; cross-check)', 'https://rs.jlccnc.com/static/image/help-center/sheet-metal/Bending-Design-Constraints.png'),
    'relief_w': ('FAIL', 1.0, 'where a bend ends inside the sheet: a relief at least T wide beside its end', PBB + 'PCB_Design_Layout/Sheet_Metal_Box_Design_Guide_12_Common_DFM_Mistakes_to_Avoid_5323d1ee.html'),
    'relief_d': ('FAIL', 1.0, 'the relief reaches at least T + R past the bend\'s centre line', PBB + 'PCB_Design_Layout/Sheet_Metal_Box_Design_Guide_12_Common_DFM_Mistakes_to_Avoid_5323d1ee.html'),
    'relief_d_scs': ('NOTE', 0.5, 'SendCutSend: T + R + 0.5 mm past the bend line', 'https://sendcutsend.com/blog/guide-to-designing-bend-reliefs/'),
    'hole_bend': ('FAIL', 2.0, 'hole or cut-out edge at least 2 T + R from the bend (to its inside); closer holes go oval (bending page table: 1.5 T + R)', PB + 'sheet-cutting.html'),
    'hole_bend_4t': ('NOTE', 4.0, 'hole edge at least 4 T from the bend (blogs)', PBB + 'PCB_Design_Layout/Sheet_Metal_Box_Design_Guide_12_Common_DFM_Mistakes_to_Avoid_5323d1ee.html'),
    'cut_in_bend': ('FAIL', 1.0, 'no hole or cut-out in a bend zone (a cut-out across a bend needs reliefs 1 T past it on both sides)', PB + 'sheet-cutting.html'),
    'pem_bend': ('FAIL', {1.0: 6.0, 1.5: 8.0, 2.0: 10.0, 3.0: 13.0}, 'pressed-in nut\'s hole centre to the bend line (hardware table, by sheet thickness; read from the bend\'s inside)', PB + 'hardware-insertion.html'),
    'pem_bend_tl': ('NOTE', 'pem_bend', 'the same table read from the bend\'s tangent line, as the page\'s formula is headed (L_bend >= R + t + margin): PCBWay confirms which', PB + 'hardware-insertion.html'),
    'csk_bend': ('NOTE', (6.0, 2.0), 'countersink rim at least V/2 + 2 T from a fold (V, the die opening, not published: 6 T assumed)', PB + 'countersink-counterbore.html'),
    'z_bend': ('NOTE', 19.0, 'two bends the other way round (a joggle) closer than JLCCNC\'s second-bend minimum: PCBWay asks to confirm the tooling', PBB + 'PCB_Design_Layout/Sheet_Metal_Bending_Design_Guide_DFM_Rules_Bend_Radius_Bend_Allowance_and_Ma_cd445f27.html'),
    'tooling': ('NOTE', 1.0, 'metal of the same flange beside a bend reaches past its line (more than 1 mm2): the tools must clear it (die sections under the bend only): PCBWay confirms the tooling', PB + 'bending.html'),
    'relief_w_old': ('NOTE', 1.5, 'older PCBWay note: relief (semicircle or narrow hole) at least 1.5 T wide', PBB + 'Sheet_Metal/Design_Points_of_Sheet_Metal_Structure_f90d7ff0.html'),
    'u_channel': ('NOTE', 2.0, 'a U channel (two flanges bent the same way from opposite edges) at least 2 x as wide as it is tall', PBB + 'PCB_Design_Layout/Sheet_Metal_Box_Design_Guide_12_Common_DFM_Mistakes_to_Avoid_5323d1ee.html'),
    'tap_bend': ('NOTE', (6.0, 2.0), 'a tapped hole\'s centre at least V/2 + 2 T from a bend (V not published: 6 T assumed)', PB + 'tapping.html'),
    'tap_clear': ('INFO', 20.0, 'a cylinder of 20 mm radius clear above each tapped hole for the tapping head (flat parts: always)', PB + 'tapping.html'),
    'tap_engage': ('INFO', (1.0, 1.5), 'thread engagement 1.0-1.5 d (model/screws8.py checks every screw\'s thread)', PB + 'tapping.html'),
    'tab_slot': ('INFO', (3.0, 5.0, 0.1, 0.15), 'welded tab and slot: tab 3-5 T wide, 0.1-0.15 mm clearance a side (welding guide; our tabs and slots are screwed, cut by the laser rules)', PB + 'welding.html'),
    'locate_holes': ('INFO', (3.0, 5.0), 'laser-cut locating holes 3-5 mm for pins (we use screws only)', PB + 'welding.html'),
    'bd90': ('INFO', 1.85, '90 deg bend deduction "typical 1.85" (no unit or thickness given): not used; our flat patterns use K', PB + 'bending.html'),
    'quote_rows': ('NOTE', 24, 'one quote takes at most 24 files (< 200 MB, no ZIP): the order is split over several quotes', 'https://www.pcbway.com/rapid-prototyping/manufacture/?type=3'),
    'hole_bend_jlc': ('NOTE', {2.0: (6.0, 8.0), 2.5: (7.5, 10.0), 3.0: (9.0, 13.0), 4.0: (12.0, 18.0)}, 'JLCCNC: round hole / square cut-out edge to the bend (cross-check)', 'https://rs.jlccnc.com/static/image/help-center/sheet-metal/Bending-Design-Constraints.png'),
    'hole_hole_x': ('NOTE', (6.0, 3.0), 'Xometry EU: hole to hole at least min(6 T, 3 mm) (cross-check)', 'https://xometry.pro/wp-content/uploads/2023/07/EN-Sheet-Cutting-Design-Guide.pdf'),
    'adj_scs': ('NOTE', (127.0, 76.0), 'SendCutSend: flanges on adjacent edges at most 127 mm long, 76 with pressed-in hardware (cross-check)', 'https://sendcutsend.com/services/cnc-bending/'),
    'jlc_len': ('NOTE', 800.0, 'JLCCNC bends parts up to 800 mm long (cross-check)', 'https://jlccnc.com/sheet-metal-fabrication'),
    'tol_bend': ('NOTE', 0.254, 'across a bend PCBWay holds +-0.254 mm at best: tighter than that needs a drawing callout', PB + 'bending.html'),
}
# Places that break a FAIL rule and cannot move without a new structure (and a new stress campaign): each is listed for PCBWay to confirm on the quote (printed as "confirm", written
# to ../out/dfm8.json and ../out/dfm8_confirm.txt, which goes into the order folder), with what we do if PCBWay says no. Each: (file, rule, a piece of the message, why it stays, the fallback)
CONFIRM = [
    ('deck_rear', 'hole_bend', 'kick bend', "the two rear deck clips at x 162 and 248 sit on the kick: 248 between its 12-degree bends (25 mm apart), 162 next to one; their nuts and screws are boxed in by "
     "the spacer plates' cross-plate slots, the kick's bends and the bulkhead's ears. A 12-degree bend deforms about 1 mm of the sheet; PCBWay's 2 T + R is written for full bends",
     'PCBWay bends first and cuts these two countersunk holes after bending (its countersinks are machined anyway)'),
    ('bay_front_panel', 'hole_bend', 'leg left: the cut-out (Ø12.4) at (139, -40)', "the IP67 charge jack's cut-out (Tensility 54-00309 by its data sheet: Ø12.5 with two flats 11 apart, cut 0.1 bigger all round; "
     "12.4 is its area's diameter), its flat 6.2 mm from the left leg's bend (2 T + R = 9, the bending page's table 7.5): the leg cannot move (the strut pivot's bolt is 1 mm outside it), the jack "
     "cannot move right (the button, the charge port and the COMM leads between them), and turned a quarter its round side comes 0.8 mm nearer the bend (4 Dec, design freeze: until the merge "
     "the old jack's Ø11.2 hole, the same 6.2 mm)", 'if it goes slightly oval near the bend the flats still key the jack, its nut still clamps it and its gasket (Ø15) still covers the cut-out by '
     "1.1 mm or more all round on the panel's flat outer face; else PCBWay cuts this one cut-out after bending (as the rear deck's two clip holes): moving the jack 2.8 mm right "
     "would need the button and the charge port moved too (the button's rim is 1 mm from the port's flange)"),
    # (10 Dec, order review made-parts:F5) the fuse shelf's upper M3 hole in the left leg is gone with the shelf (the personal panel has no shelf holes): its question to PCBWay went with it
    ('fork_crown', 'csk_web', 'countersink M8', "the steering pin base's two M8 (DIN 7991 heads, countersinks 16.3 across at the face): the pin base disc's edge and the crown's tyre notch (1.18 d each) "
     "and 3 mm of metal to the pin head's Ø25 hole leave no spot where the rims also keep 0.5 mm from that hole (the best misses by 0.37 mm); here each rim reaches 0.6 mm into the hole's top edge, "
     "and the head still bears on all but a sliver of its cone",
     'countersinks 14.2 across (0.5 mm of metal to the hole): the heads then stand 0.9 mm proud, 1.3 mm from the tyre at full lock (the gap check\'s grown tyre) instead of 2.3'),
    ('bay_front_panel', 'pem_bend', 'pressed-in nut (M5)', "the ears' pressed-in M5 nuts (CLS-M5-2, heads 2 mm proud inside), 12.5 mm from the bend's inside where the table asks 13: the antispark switch "
     "(the kit) and the public kit's controller end 0.7 mm in front of their heads, and 0.5 mm further back leaves the controller 0.2 mm (it needs 0.3)",
     'PCBWay presses them in after bending: the return stands 12.5 mm from their centres, room for the press\'s punch'),
    ('left_plate', 'tap_edge', '(290, 140)', "the motor plate's front spacer: the motor (70 across), the bulkhead 1.5 mm in front of the plate and the plate's top edge leave its thread 9 mm from the front edge",
     "cut only the 5.0 mm pilot hole; the builder taps M6 by hand (a nut outside would touch the left hatch lug's M3 screw)"),
    ('left_plate', 'tap_edge', '(266, 138)', "the belt guard's front screw: in front of the motor post the plate is 20 mm tall, so no M6 thread has 12 mm to both edges there",
     "a plain 6.6 hole and a nut on the plate's outside"),
    ('fork_crown', 'tap_edge', 'M5 thread', "the steering bearing's six M5 sit on its bolt circle (RU85): the crown keeps 7.5 mm round them, its edge set by the fork legs",
     'plain 5.5 holes and nuts under the crown (as before 4 Dec)'),
    ('fork_crown', 'tap_feature', 'M5 thread', "the same six M5: 7.3-7.9 mm from the legs' M8 countersinks (PCBWay 1.5 T = 12)", 'plain 5.5 holes and nuts under the crown (as before 4 Dec)'),
    ('belly_pan', 'relief_d', 'ramp: metal beside its end', "the reliefs beside the ramp's two ends (3 mm wide, square ends with R 1 corners) run through the whole bend zone and 1.2 mm past "
     "the floor's tangent line: they end under the bulkhead's lower edge, so the seal's bulb is squeezed onto metal all round each relief's end (study/seal8.py: 2.4 mm of metal under it there). "
     "PCBWay's blog asks T + R past the bend's centre line, 2.4 mm further: that puts the relief's end under the seal's tail, a way under the squeezed bulb into the battery box. The ramp "
     "cannot go back (the motor's gland and its leads are right behind it) and the seal cannot go forward (the bulkhead presses it; the battery is 3.3 mm in front of the bulkhead)",
     "PCBWay cuts them to T + R: then the last 4 mm of each relief is filled from below with a 3 x 4 mm piece of the butyl tape, pressed flush with the pan's top, so the bulb is squeezed onto it, "
     "and the hose test checks those two places"),
]
# (9 Dec) the public kit's front panel is the personal one's sheet without the charge jack's cut-out (cad8_bay, both panels frozen): the same places, the same answers
CONFIRM_AS = {'bay_front_panel_public': 'bay_front_panel'}
PEM_HOLE = {6.39: 'M5', 5.45: 'M4', 8.79: 'M6', 10.54: 'M8'}          # cad8_base.pem_hole_r() diameters
PCBWAY_NAME = {'al5052': 'Aluminium 5052-H32', 'al6061': 'Aluminium 6061-T6', 'st235': 'Mild steel 1018', 'ss304': 'Stainless steel 304', 'pmma': 'PMMA'}


def R_(k): return RULES[k][1]
def tag(u, v): return '(%.0f, %.0f)' % (u, v)


# ================================================================ flat parts
def thin_spots(g, w, keep_long=1.0):
    """places where the metal is narrower than w: what an opening by w removes, leaving out the small triangles at square corners"""
    op = g.buffer(-(w / 2 - 0.01), 24).buffer(w / 2 - 0.01, 24); d = g.difference(op.buffer(1e-3)); out = []
    for q in (d.geoms if hasattr(d, 'geoms') else [d]):
        if q.is_empty or q.area < 0.02 * w * w: continue
        c = q.representative_point(); cuts = sum(1 for r in g.boundary.geoms if q.distance(r) < 0.02) if hasattr(g.boundary, 'geoms') else 1
        mr = q.minimum_rotated_rectangle; xs, ys = mr.exterior.coords.xy; s = sorted(math.hypot(xs[i + 1] - xs[i], ys[i + 1] - ys[i]) for i in range(2))
        if cuts >= 2 or s[1] > keep_long * w: out.append((c.x, c.y, q.area, cuts))
    return out


def narrow_notches(g, w):
    """slots and notches narrower than w (what a closing by w fills), leaving out inside corners"""
    out = []
    cl = g.buffer(w / 2 - 0.01, 24).buffer(-(w / 2 - 0.01), 24); d = cl.difference(g.buffer(1e-3))
    for q in (d.geoms if hasattr(d, 'geoms') else [d]):
        if q.is_empty or q.area < 0.05 * w * w: continue
        mr = q.minimum_rotated_rectangle; xs, ys = mr.exterior.coords.xy; s = sorted(math.hypot(xs[i + 1] - xs[i], ys[i + 1] - ys[i]) for i in range(2))
        if s[0] > 0.25 * w and s[1] > 5.5: out.append((q.centroid.x, q.centroid.y, s[0], s[1]))
    return out


def sharp_inside(g):
    """inside corners with a turn over 25 deg and no rounding: walks every ring's drawn points"""
    out = []
    for r, outer in [(g.exterior, True)] + [(q, False) for q in g.interiors]:
        P = np.array(r.coords)[:-1]; n = len(P); ccw = LinearRing(r.coords).is_ccw; sg = 1.0 if ccw == outer else -1.0
        for k in range(n):
            a, b, c = P[k - 1], P[k], P[(k + 1) % n]; u, v = b - a, c - b; lu, lv = np.linalg.norm(u), np.linalg.norm(v)
            if min(lu, lv) < 1e-6: continue
            turn = math.degrees(math.atan2(u[0] * v[1] - u[1] * v[0], u @ v)) * sg          # > 0: outside corner
            if turn < -25.0: out.append((float(b[0]), float(b[1]), round(-turn)))
    return out


def ring_parts(g):
    """the cut-outs of an outline: every inner ring as a polygon, round or not"""
    return [Polygon(r.coords) for r in g.interiors]


def laser_checks(g, t, F, N_, what=''):
    """the laser rules on one flat outline (shapely, with its holes): a plate's, or a bent part's flat pattern"""
    if not g.is_valid: F.append('%soutline not valid' % what)
    web = max(R_('web_ours')[0] * t, R_('web_ours')[1]) if t > 4 else max(R_('web_ours')[2] * t, R_('web_ours')[3])
    for (x, y, a, c) in thin_spots(g, web): F.append('[web_ours] %smetal under %.1f mm wide at %s (%.1f mm2)' % (what, web, tag(x, y), a))
    for (x, y, a, c) in thin_spots(g, 0.8 * t):
        if c >= 2: N_.append('%smetal under %.1f mm (0.8 t) at %s' % (what, 0.8 * t, tag(x, y)))
    for (x, y, a, b) in narrow_notches(Polygon(g.exterior.coords), R_('hole_min') * t): F.append('[hole_min] %sslot or notch under %.1f mm wide at %s (%.1f x %.1f)' % (what, R_('hole_min') * t, tag(x, y), a, b))
    for (x, y, turn) in sharp_inside(Polygon(g.exterior.coords)): F.append('[inside_r] %ssharp inside corner (%d deg) at %s' % (what, turn, tag(x, y)))
    cuts = ring_parts(g)
    for c in cuts:
        mr = c.minimum_rotated_rectangle; xs, ys = mr.exterior.coords.xy; w = min(math.hypot(xs[i + 1] - xs[i], ys[i + 1] - ys[i]) for i in range(2)); p = c.centroid
        if w < R_('hole_min') * t - 1e-6: F.append('[hole_min] %scut-out %.1f wide at %s < 0.5 T' % (what, w, tag(p.x, p.y)))
        elif w < R_('hole_t') * t - 0.05: N_.append('[hole_t]/[slot_t] %scut-out %.1f wide at %s (guideline 1 T = %.0f)' % (what, w, tag(p.x, p.y), t))
        e = LinearRing(g.exterior.coords).distance(c)
        lim = min(R_('hole_edge_x')[0] * t, R_('hole_edge_x')[1])
        if e < lim - 0.05: N_.append('[hole_edge_x] %scut-out at %s %.1f mm from the edge (Xometry %.1f)' % (what, tag(p.x, p.y), e, lim))
    for i in range(len(cuts)):
        for j in range(i + 1, len(cuts)):
            d = cuts[i].distance(cuts[j])
            if d < min(R_('hole_hole_x')[0] * t, R_('hole_hole_x')[1]) - 0.05: N_.append('[hole_hole_x] %scut-outs %.1f mm apart (Xometry %.1f)' % (what, d, min(6 * t, 3.0)))
            if d < R_('hole_hole') * t - 0.05: N_.append('[hole_hole] %scut-outs at %s and %s %.1f mm apart (guideline 1.5 T = %.1f)' % (what, tag(cuts[i].centroid.x, cuts[i].centroid.y), tag(cuts[j].centroid.x, cuts[j].centroid.y), d, R_('hole_hole') * t))


def check_flat(q):
    import cad8_base as B, cadlib as L
    F, N_ = [], []; t = q.t; g = q.flat(); gh = q.flat(holes=True)
    if q.mat not in R_('materials'): F.append('[materials] %s is not a material PCBWay cuts' % q.mat)
    if not R_('laser_t')[0] <= t <= R_('laser_t')[1] + 1e-6: F.append('[laser_t] %.1f mm thick' % t)
    x0, y0, x1, y1 = g.bounds; L_, W_ = max(x1 - x0, y1 - y0), min(x1 - x0, y1 - y0)
    if W_ < R_('cut_size')[0] or L_ > R_('cut_size')[1] or W_ > R_('cut_size')[2]: F.append('[cut_size] %.0f x %.0f mm' % (L_, W_))
    sh_ = R_('sheet_al') if q.mat.startswith('al') else R_('sheet_st')
    if L_ > sh_[0] or W_ > sh_[1]: F.append('[sheet] %.0f x %.0f mm does not fit the sheet' % (L_, W_))
    for u, v, d, k in q.holes:
        if d < max(R_('hole_min') * t, 1.0) - 1e-6: F.append('[hole_min] hole Ø%.1f at %s < 0.5 T' % (d, tag(u, v)))
    laser_checks(gh, t, F, N_)
    outer = LinearRing(g.exterior.coords); cuts = [Polygon(r.coords) for r in g.interiors]
    holes = [(Point(u, v).buffer(d / 2, 48), u, v, d, k) for u, v, d, k in q.holes]
    for i, (c, u, v, d, k) in enumerate(holes):
        if not k.startswith('tap'): continue
        m = float(k[3:]); p = Point(u, v); e = min([outer.distance(p)] + [Polygon(r.coords).exterior.distance(p) for r in g.interiors])
        if m < R_('tap_range')[0] or m > R_('tap_range')[1] or W_ < R_('tap_range')[2]: F.append('[tap_range] M%g thread (M1-M18, in a part of at least 50 x 50: this one %.0f x %.0f)' % (m, L_, W_))
        if e < R_('tap_edge') * m - 0.05: F.append('[tap_edge] M%g thread at %s: centre %.1f mm from an edge (PCBWay: 2 d = %.0f)' % (m, tag(u, v), e, R_('tap_edge') * m))
        others = cuts + [h[0] for j, h in enumerate(holes) if j != i]
        if others:
            f_ = min(c.distance(o) for o in others)
            if f_ < R_('tap_feature') * t - 0.05: F.append('[tap_feature] M%g thread at %s: %.1f mm to the next cut (PCBWay: 1.5 T = %.1f)' % (m, tag(u, v), f_, R_('tap_feature') * t))
        if d < B.TAP_DRILL[int(m)] + R_('tap_pilot') - 1e-6: F.append('[tap_pilot] M%g pilot Ø%.2f: laser-cut, it needs %.2f-%.2f' % (m, d, B.TAP_DRILL[int(m)] + 0.05, B.TAP_DRILL[int(m)] + 0.08))
    # (10 Dec, order review fasteners:F8) the hinge's M8 pass four separately cut plates: their holes must be located to each other tighter than the general ±0.2 (drawings8.HOLE_STACK_TOL;
    #   study/leaf_bolts8.py checks the stack). Written as a place for PCBWay to confirm on each of the four drawings
    from drawings8 import hinge_stack
    if q.id in {pl.id for _, pl, _, _ in hinge_stack()}:
        from drawings8 import HOLE_STACK_TOL
        N_.append('[hole_stack] the hinge\'s four M8 holes are bolted through four separately cut plates: please confirm you hold their positions to each other within ±%g mm (one program; '
                  'at the general ±0.2 two Ø8.4 holes can sit 0.57 mm apart on a 7.97 mm shank)' % HOLE_STACK_TOL)
    rims = []
    leaf = q.id in ('leaf_l', 'leaf_r')
    if leaf:
        from cad8_mid import LEAF_CSK_TOL, LEAF_HOLE_POSITION_TOL
        seat_diameter_tolerance = LEAF_CSK_TOL
        seat_position_error = math.sqrt(2) * LEAF_HOLE_POSITION_TOL
    else:
        seat_diameter_tolerance = seat_position_error = 0.0
    for c_ in q.csks:
        (u, v, m, top), dkc = c_[:4], (c_[4] if len(c_) > 4 else None)
        D_ = B.csk_diameter(m, dkc)
        pilot = next(d for hu, hv, d, k in q.holes if (hu, hv, k) == (u, v, 'csk%d' % m))
        depth = (D_ - pilot) / 2
        if not R_('csk_d')[0] <= D_ <= R_('csk_d')[1] + 1e-6: F.append('[csk_d] countersink M%g at %s: Ø%.1f at the face (PCBWay: %g-%g)' % (m, tag(u, v), D_, *R_('csk_d')))
        if depth > R_('csk_depth') * t + 1e-6: F.append('[csk_depth] countersink M%g at %s: %.2f deep > 70 %% of %.0f' % (m, tag(u, v), depth, t))
        if t - depth < R_('csk_wall'): F.append('[csk_wall] countersink M%g at %s: %.2f mm of straight hole left' % (m, tag(u, v), t - depth))
        e = outer.distance(Point(u, v))
        if e < R_('csk_edge') * D_ - 0.05: N_.append('[csk_edge] countersink M%g at %s: axis %.1f mm from the edge (guideline %.1f)' % (m, tag(u, v), e, R_('csk_edge') * D_))
        std = R_('csk_std').get(int(m))
        if std and abs(D_ - std) > 0.3: N_.append('[csk_std] countersink M%g at %s: Ø%.1f (PCBWay standard %.1f): the drawing calls out the size' % (m, tag(u, v), D_, std))
        rims.append((Point(u, v).buffer(D_ / 2, 64), u, v, m, top, e - D_ / 2))
    for i, (ci, u, v, m, top, ee) in enumerate(rims):          # the rim against the edge, every other rim on the same face, and every through-cut
        if ee < R_('csk_web'): F.append('[csk_web] countersink M%g at %s: its rim %.1f mm from the edge' % (m, tag(u, v), ee))
        for j, (cj, u2, v2, m2, top2, _) in enumerate(rims):
            gap = math.hypot(u2 - u, v2 - v) - (math.sqrt(ci.area / math.pi) + math.sqrt(cj.area / math.pi))          # (PCBWay's rule is on the drawn sizes)
            if j > i and top2 == top and gap < R_('csk_web'): F.append('[csk_web] countersinks at %s and %s: rims %.1f mm apart (negative: they overlap)' % (tag(u, v), tag(u2, v2), gap))
            elif j > i and top2 == top and (seat_diameter_tolerance or seat_position_error):          # (9 Dec) the hinge leaves: the same at the worst tolerances, as a note
                N_.append('[csk_web] countersinks at %s and %s: rims %.2f mm apart as drawn, %.2f at ±%.1f on the seats and ±%.1f on each position (metal is left)'
                          % (tag(u, v), tag(u2, v2), gap, gap - seat_diameter_tolerance - 2 * seat_position_error, seat_diameter_tolerance, seat_position_error / math.sqrt(2)))
        for c in cuts:
            if ci.distance(c) < R_('csk_web'): F.append('[csk_web] countersink M%g at %s: its rim %.1f mm from a cut-out' % (m, tag(u, v), ci.distance(c)))
        for (hc, hu, hv, hd, hk) in holes:
            if abs(hu - u) < 1e-6 and abs(hv - v) < 1e-6: continue
            if ci.distance(hc) < R_('csk_web'): F.append('[csk_web] countersink M%g at %s: its rim %.1f mm from the hole at %s' % (m, tag(u, v), ci.distance(hc), tag(hu, hv)))
    return sorted(set(F)), sorted(set(N_))


# ================================================================ bent parts: the solid as PCBWay reads it
def _edge_faces(shape):
    from OCP.TopExp import TopExp
    from OCP.TopAbs import TopAbs_EDGE, TopAbs_FACE
    from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape
    m = TopTools_IndexedDataMapOfShapeListOfShape(); TopExp.MapShapesAndAncestors_s(shape.wrapped, TopAbs_EDGE, TopAbs_FACE, m); out = []
    for i in range(1, m.Extent() + 1):
        fs = [cq.Face(f) for f in m.FindFromIndex(i)]
        if len(fs) == 2: out.append((cq.Edge(m.FindKey(i)), fs[0], fs[1]))
    return out


def solid_walls(shape, t):
    """the walls: planar faces paired with a parallel face one thickness away, with metal between. Returns [(face a, face b, normal)]"""
    faces = [f for f in shape.Faces() if f.geomType() == 'PLANE' and f.Area() > 0.25 * t * t]; info = []
    for f in faces:
        n = f.normalAt(); n = np.array([n.x, n.y, n.z]); n /= np.linalg.norm(n); info.append((f, n, np.array(f.Center().toTuple())))
    walls = []
    for i, (fa, na, ca) in enumerate(info):
        for j, (fb, nb, cb) in enumerate(info):
            if j <= i or na @ nb > -0.9999: continue
            d = float(na @ (cb - ca))
            if abs(abs(d) - t) > 0.02: continue
            step = -na * (abs(d) / 2.0) if d < 0 else na * (d / 2.0)          # from fa into the metal, half a thickness
            pts = [ca] + [np.array(v.toTuple()) * 0.9 + ca * 0.1 for v in fa.Vertices()]
            if any(shape.isInside(cq.Vector(*map(float, q + step))) and fb.distance(cq.Vertex.makeVertex(*map(float, q + 2 * step))) < 0.05 for q in pts):
                walls.append((fa, fb, na))
    return walls


def solid_checks(p, t, F, N_):
    """one body; real bends (no sharp joint between two walls); no closed loop of walls"""
    sh = p.shape; sols = sh.Solids()
    if len(sols) != R_('one_body'): F.append('[one_body] %d solids in one part' % len(sols)); return
    walls = solid_walls(sh, t)
    def wall_of(f):
        for k, (fa, fb, n) in enumerate(walls):
            if f.wrapped.IsSame(fa.wrapped) or f.wrapped.IsSame(fb.wrapped): return k
        return None
    edges = _edge_faces(sh); joins = set(); sharp = []
    for e, fa, fb in edges:
        wa, wb = wall_of(fa), wall_of(fb)
        if wa is not None and wb is not None and wa != wb and abs(walls[wa][2] @ walls[wb][2]) < 0.9998: sharp.append(e); joins.add(tuple(sorted((wa, wb))))
    for f in sh.Faces():                                                              # bends: a cylinder between two walls' faces joins them
        if f.geomType() != 'CYLINDER': continue
        ws = set()
        for e, fa, fb in edges:
            other = fb if fa.wrapped.IsSame(f.wrapped) else fa if fb.wrapped.IsSame(f.wrapped) else None
            w = wall_of(other) if other is not None else None
            if w is not None: ws.add(w)
        if len(ws) == 2:
            a, b = sorted(ws)
            if abs(walls[a][2] @ walls[b][2]) < 0.9998: joins.add((a, b))
    if sharp:
        c = np.mean([np.array(e.Center().toTuple()) for e in sharp], axis=0)
        F.append('[real_bend] %d sharp joints between walls (%.0f mm of edge, about (%.0f, %.0f, %.0f)): theoretical R0 bends, the metal thicker in the corners' % (len(sharp), sum(e.Length() for e in sharp), *c))
    parent = list(range(len(walls)))
    def find(i):
        while parent[i] != i: parent[i] = parent[parent[i]]; i = parent[i]
        return i
    loops = 0
    for (a, b) in sorted(joins):
        ra, rb = find(a), find(b)
        if ra == rb: loops += 1
        else: parent[ra] = rb
    if loops: F.append('[no_loop] %d closed loop(s) of walls: flanges joined in a corner, which no flat sheet folds into' % loops)


def _flange_len(poly, origin, d, maxlen=3000.0):
    """how far the polygon's metal reaches from origin along d (2D), up to its first edge"""
    ray = LineString([tuple(origin), tuple(origin + d * maxlen)]); c = ray.intersection(poly.buffer(1e-6))
    if c.is_empty: return 0.0
    segs = [c] if c.geom_type == 'LineString' else [g for g in getattr(c, 'geoms', []) if g.geom_type == 'LineString']
    best = 0.0
    for s_ in segs:
        a = np.array(s_.coords[0]); b = np.array(s_.coords[-1])
        if min(np.linalg.norm(a - origin), np.linalg.norm(b - origin)) < 1e-3: best = max(best, max(float((a - origin) @ d), float((b - origin) @ d)))
    return best


def clearance_centers(part):
    """Project explicitly registered clearance axes onto the sheet's developed flanges.

    Retain the hardware rule for registered clinch nuts, including dual-use holes.
    A hole lacking explicit machining metadata continues through the geometric screen.
    """
    import cad8_base as board
    inserts=[item for item in board.PARTS if (part.id in item.allow or item.id in part.allow)
             and (str(item.bom).startswith('pem') or str(item.proto).startswith('rivnut'))]
    result=[]
    for h in board.HOLES:
        if h['parts'].get(part.id) not in ('clr','csk'):continue
        axis=np.asarray(h['a'],dtype=float);origin=np.asarray(h['p'])
        if any(np.linalg.norm(np.cross(np.asarray(q.shape.Center().toTuple())-origin,axis))<.5 for q in inserts):
            continue
        for flange in part.sheet.flanges:
            alignment=axis@flange.en
            if abs(alignment)<.999:continue
            local=flange.local(origin-axis*(flange.depth(origin)/alignment))
            if flange.poly.buffer(.1).covers(Point(*local)):
                result.append(np.asarray(flange.flat_xy(*local)))
    return result


def sheet_checks(p, t, F, N_):
    """the bends from the part's sheet (sheet8): flat pattern, flanges, reliefs, holes near bends, pressed-in nuts, countersinks, gaps between flanges"""
    import sheet8 as SM
    sh = p.sheet; r = sh.r; out = {}
    if r < R_('bend_r').get(p.mat, 1.0) * t - 1e-6: F.append('[bend_r] inside radius %.1f < %.1f T' % (r, R_('bend_r').get(p.mat, 1.0)))
    flat, lines = sh.flat(p.shape)
    vol = p.shape.Volume(); fa = flat.area * t
    # (the flat pattern is developed at K 0.3: its area is shorter than the mid-plane by (0.5 - K) T x angle per bend)
    mid = fa + sum(math.radians(b.deg) * (0.5 - sh.k) * t * t * (b.ext[1] - b.ext[0]) for b in sh.bends)
    if abs(mid - vol) > R_('uniform_t') * vol: F.append('[uniform_t] the flat pattern (%.0f mm3 at mid-thickness) and the solid (%.0f mm3) differ by %.1f %%' % (mid, vol, 100 * abs(mid - vol) / vol))
    pcs = sh.pieces_flat()
    for i in range(len(pcs)):
        for j in range(i + 1, len(pcs)):
            a = pcs[i][1].intersection(pcs[j][1]).area
            if a > R_('flat_one'): F.append('[flat_one] %s and %s overlap in the flat (%.2f mm2)' % (pcs[i][0], pcs[j][0], a))
    x0, y0, x1, y1 = flat.bounds; L_, W_ = max(x1 - x0, y1 - y0), min(x1 - x0, y1 - y0)
    sh_ = R_('sheet_al') if p.mat.startswith('al') else R_('sheet_st')
    if L_ > min(R_('bend_blank')[0], sh_[0]) or W_ > min(R_('bend_blank')[1], sh_[1]): F.append('[bend_blank] flat blank %.0f x %.0f mm' % (L_, W_))
    laser_checks(flat, t, F, N_, 'flat pattern: ')
    rad = set()
    holes = ring_parts(flat)
    clearance = clearance_centers(p)
    # countersinks: their rims at the face, in the flat
    csk = []
    for f in p.shape.Faces():
        if f.geomType() != 'CONE': continue
        bb = f.BoundingBox(); c = np.array(f.Center().toTuple())
        for fl in sh.flanges:
            s_, h_ = fl.local(c); dep = fl.depth(c)
            if -0.5 <= dep <= t + 0.5 and fl.poly.buffer(0.5).contains(Point(s_, h_)):
                verts = np.array([v.toTuple() for v in f.Vertices()]); rr = max(np.linalg.norm(np.array(fl.local(v)) - np.array([s_, h_])) for v in verts) if len(verts) else 5.0
                A, B_, O = fl.F; q2 = O + s_ * A + h_ * B_; csk.append((Point(*q2).buffer(rr, 32), q2, rr)); break
    for b in sh.bends:
        a0, a1 = b.ext; strip, (m0, m1) = b.strip(); length = a1 - a0
        if not R_('bend_angle')[0] <= b.deg <= R_('bend_angle')[1]: F.append('[bend_angle] %s: %.0f deg' % (b.name, b.deg))
        if b.deg > R_('bend_sharp'): N_.append('[bend_sharp] %s: %.0f deg (PCBWay confirms the tooling over 130)' % (b.name, b.deg))
        if length > R_('bend_len'): F.append('[bend_len] %s: %.0f mm long' % (b.name, length))
        rad.add(round(r, 2))
        # flange lengths on both sides, from the outside virtual sharp, sampled along the bend
        P, C = b.parent, b.child; so = max(b.r0, b.r1) * math.tan(math.radians(b.deg) / 2)
        def next_sb(fl, h_end):
            for bb_ in fl.bends:
                if abs(bb_.q[1] - h_end) < 0.05 and bb_ is not b: return max(bb_.r0, bb_.r1) * math.tan(math.radians(bb_.deg) / 2)
            return 0.0
        ok_both, short, lens = 0, [], []
        for a in np.linspace(a0 + 0.3, a1 - 0.3, 25):
            hc = _flange_len(C.poly, np.array([a, 0.0]), np.array([0.0, 1.0])); lc = hc + so + next_sb(C, hc)
            pq = b.q + a * b.u; hp = _flange_len(P.poly, pq, -b.v)
            lp = hp + so; end = pq - hp * b.v
            if P.via is not None and abs(end[1]) < 0.05 and abs(b.v[1]) > 0.99: lp += max(P.via.r0, P.via.r1) * math.tan(math.radians(P.via.deg) / 2)          # the parent ends at its own bend
            lens.append(min(lc, lp))
            if lc < R_('flange_min') - 0.05 or lp < R_('flange_min') - 0.05: short.append(a)
            if min(lc, lp) >= R_('flange_4t')[0] * t - 0.05: ok_both += 1
        need = R_('flange_4t')[2] if t > 3.43 else R_('flange_4t')[1]
        if short: F.append('[flange_min] %s: flange under 4 mm over part of its length' % b.name)
        if ok_both / 25.0 < need - 1e-6: F.append('[flange_4t] %s: a flange reaches 4 T (%.0f mm) over %.0f %% of the bend\'s length (shortest %.1f; PCBWay: %.0f %%)' % (b.name, 4 * t, 100 * ok_both / 25.0, min(lens), 100 * need))
        if min(lens) < r + R_('flange_r4t') * t - 0.05: N_.append('[flange_r4t] %s: shortest flange %.1f mm (blog: R + 4 T = %.0f)' % (b.name, min(lens), r + 4 * t))
        jl = R_('flange_jlc').get(t)
        if jl and min(lens) < jl[0] - 0.05: N_.append('[flange_jlc] %s: shortest flange %.1f mm (JLCCNC %g)' % (b.name, min(lens), jl[0]))
        # reliefs at each end of the bend zone: no metal beside it (T wide) from T + R behind its centre line to its far side
        A, B_, O = P.F; to_flat = lambda x2: O + x2[0] * A + x2[1] * B_
        for end, sg in ((a0, -1.0), (a1, 1.0)):
            def zone(w, d_back):
                c2 = [b.q + end * b.u, b.q + (end + sg * w) * b.u, b.q + (end + sg * w) * b.u + b.ba * b.v, b.q + end * b.u + b.ba * b.v]
                c2 = [c2[0] - (d_back - 0.5 * b.ba) * b.v, c2[1] - (d_back - 0.5 * b.ba) * b.v, c2[2], c2[3]]
                return Polygon([tuple(to_flat(x)) for x in c2])
            z = zone(R_('relief_w') * t, R_('relief_d') * (t + r)).buffer(-0.02)
            hit = z.intersection(flat).area
            if hit > 0.05:
                e3 = P.p3(*(b.q + end * b.u)); F.append('[relief_w]/[relief_d] %s: metal beside its end at (%.0f, %.0f, %.0f) (%.1f mm2 in a %.0f x %.1f zone): it needs a relief %.0f wide, %.1f past the bend\'s centre line' % (b.name, *e3, hit, t, t + r, t, t + r))
            else:
                z2 = zone(R_('relief_w') * t, t + r + R_('relief_d_scs')).buffer(-0.02)
                if z2.intersection(flat).area > 0.05: N_.append('[relief_d_scs] %s: its relief reaches T + R but not T + R + 0.5 past the bend line (SendCutSend)' % b.name)
        # holes and countersinks near the bend: their edge to the bend's inside (the tangent line + R tan(angle/2)), on both sides
        tl = [LineString([tuple(to_flat(b.q + a0 * b.u)), tuple(to_flat(b.q + a1 * b.u))]), LineString([tuple(to_flat(b.q + a0 * b.u + b.ba * b.v)), tuple(to_flat(b.q + a1 * b.u + b.ba * b.v))])]
        add = r * math.tan(math.radians(b.deg) / 2)
        for hpoly in holes:
            if hpoly.intersects(strip.buffer(-0.01)): F.append('[cut_in_bend] %s: a cut-out at %s in its bend zone' % (b.name, tag(hpoly.centroid.x, hpoly.centroid.y))); continue
            near = min(LineString(tl[0]).distance(hpoly), LineString(tl[1]).distance(hpoly))
            # only holes in front of the bend (within its length) count
            cpt = np.array(hpoly.centroid.coords[0]); along = [float((cpt - to_flat(b.q)) @ (A * b.u[0] + B_ * b.u[1]))]
            if not (a0 - 20.0 <= along[0] <= a1 + 20.0): continue
            dI = near + add; dia = 2 * math.sqrt(hpoly.area / math.pi)
            pem = next((v for k_, v in PEM_HOLE.items() if abs(dia - k_) < 0.08 and abs(hpoly.area - math.pi * k_ * k_ / 4) < 0.5), None)
            if dI < R_('hole_bend') * t + r - 0.05 and near < 60: F.append('[hole_bend] %s: the cut-out (Ø%.1f) at %s is %.1f mm from the bend\'s inside (PCBWay: 2 T + R = %.1f)' % (b.name, dia, tag(*cpt), dI, 2 * t + r))
            elif dI < R_('hole_bend_4t') * t - 0.05 and near < 60: N_.append('[hole_bend_4t] %s: the cut-out at %s is %.1f mm from the bend\'s inside (blog: 4 T = %.0f)' % (b.name, tag(*cpt), dI, 4 * t))
            if pem and not any(np.linalg.norm(cpt-centre)<.05 for centre in clearance):
                cI = dI + dia / 2; lim = R_('pem_bend').get(t, max(R_('pem_bend').values()))
                if cI < lim - 0.05: F.append('[pem_bend] %s: the pressed-in nut (%s) at %s, centre %.1f mm from the bend\'s inside (PCBWay table at %g mm: %g)' % (b.name, pem, tag(*cpt), cI, t, lim))
                elif near + dia / 2 < lim - 0.05: N_.append('[pem_bend_tl] %s: the pressed-in nut (%s) at %s, centre %.1f mm from the bend\'s tangent line (the table read as its formula is written: %g)' % (b.name, pem, tag(*cpt), near + dia / 2, lim))
        for (cp, q2, rr) in csk:
            near = min(tl[0].distance(cp), tl[1].distance(cp)); along = float((np.array(q2) - to_flat(b.q)) @ (A * b.u[0] + B_ * b.u[1]))
            if not (a0 - 20.0 <= along <= a1 + 20.0): continue
            dI = near + add
            if dI < R_('hole_bend') * t + r - 0.05: F.append('[hole_bend] %s: a countersink\'s rim (Ø%.1f) at %s is %.1f mm from the bend\'s inside (2 T + R = %.1f)' % (b.name, 2 * rr, tag(*q2), dI, 2 * t + r))
            elif dI < R_('csk_bend')[0] * t / 2 + R_('csk_bend')[1] * t - 0.05: N_.append('[csk_bend] %s: a countersink\'s rim at %s %.1f mm from the fold (V/2 + 2 T with V = 6 T: %.0f)' % (b.name, tag(*q2), dI, 5 * t))
        # the parent's own metal beside the bend, past its line (tabs beside a bend): the die must not be under it
        q_, u_, v_ = b.q, b.u, b.v; side_ = lambda a_lo, a_hi: Polygon([tuple(q_ + a * u_ + w * v_) for a, w in ((a_lo, 0.05), (a_hi, 0.05), (a_hi, 40.0), (a_lo, 40.0))])
        past = P.poly.intersection(side_(a0 - 60.0, a0 - 0.5)).area + P.poly.intersection(side_(a1 + 0.5, a1 + 60.0)).area
        if past > R_('tooling'): N_.append('[tooling] %s: %.0f mm2 of its parent flange beside it, past its line: bend it with die sections under the bend only (PCBWay: confirm the tooling)' % (b.name, past))
        hw_ = []                                                                       # the relief's width beside each end (for the older 1.5 T note)
        for end, sg in ((a0, -1.0), (a1, 1.0)):
            for w_ in (1.5 * t, 1.0 * t):
                z_ = Polygon([tuple(to_flat(b.q + (end + sg * e_) * b.u + w * b.v)) for e_, w in ((0.0, 0.5 * b.ba - t - r), (w_, 0.5 * b.ba - t - r), (w_, b.ba), (0.0, b.ba))]).buffer(-0.02)
                if z_.intersection(flat).area <= 0.05: hw_.append(w_); break
        if any(w_ < R_('relief_w_old') * t for w_ in hw_) and any(P.poly.intersection(Polygon([tuple(b.q + e_ * b.u + w * b.v) for e_, w in ((e0, -1.0), (e0 + sg_ * 5.0, -1.0), (e0 + sg_ * 5.0, 1.0), (e0, 1.0))])).area > 0.5 for e0, sg_ in ((a0, -1.0), (a1, 1.0))):
            N_.append('[relief_w_old] %s: its relief is narrower than 1.5 T (older PCBWay note)' % b.name)
        for hpoly in holes:
            if hpoly.intersects(strip.buffer(-0.01)): continue
            cpt = np.array(hpoly.centroid.coords[0]); along = float((cpt - to_flat(b.q)) @ (A * b.u[0] + B_ * b.u[1]))
            if not (a0 - 20.0 <= along <= a1 + 20.0): continue
            dI = min(tl[0].distance(hpoly), tl[1].distance(hpoly)) + add; round_ = abs(hpoly.area - math.pi * (hpoly.length / (2 * math.pi)) ** 2) < 0.02 * hpoly.area
            jl_ = R_('hole_bend_jlc').get(t)
            if jl_ and dI < 60 and dI < (jl_[0] if round_ else jl_[1]) - 0.05: N_.append('[hole_bend_jlc] %s: the %s cut-out at %s is %.1f mm from the bend (JLCCNC %g)' % (b.name, 'round' if round_ else 'square', tag(*cpt), dI, jl_[0] if round_ else jl_[1]))
        # two bends the other way round, close together (a joggle)
        for b2 in C.bends:
            if b2.up != b.up:
                gap = b2.q[1] + 0.5 * b2.ba + 0.5 * b.ba
                if gap < R_('z_bend') - 0.05: N_.append('[z_bend] %s and %s: a joggle, %.1f mm between the bend lines (JLCCNC second bend %g; PCBWay: confirm the tooling)' % (b.name, b2.name, gap, R_('z_bend')))
    if len(rad) > 1: N_.append('[bend_r_one] %d different radii' % len(rad))
    for f in sh.flanges:                                                                # U channels, and flanges from adjacent edges (cross-checks)
        bs = f.bends
        for i in range(len(bs)):
            for j in range(i + 1, len(bs)):
                bi, bj = bs[i], bs[j]; par = abs(bi.u @ bj.u) > 0.999
                if par and bi.up == bj.up and bi.v @ bj.v < -0.99:
                    wid = abs((bj.q - bi.q) @ bi.v); hgt = max(bi.child.poly.bounds[3], bj.child.poly.bounds[3])
                    if hgt > 0 and wid / hgt < R_('u_channel'): N_.append('[u_channel] %s: a U %.0f wide and %.0f tall (guideline W/H >= 2)' % (f.name, wid, hgt))
                if abs(bi.u @ bj.u) < 0.01:
                    pem_ = any(abs(2 * math.sqrt(h.area / math.pi) - k_) < 0.08 for h in holes for k_ in PEM_HOLE)
                    lim = R_('adj_scs')[1] if pem_ else R_('adj_scs')[0]
                    for bb_ in (bi, bj):
                        if bb_.ext[1] - bb_.ext[0] > lim: N_.append('[adj_scs] %s: %.0f mm long beside a flange on an adjacent edge (SendCutSend %g)' % (bb_.name, bb_.ext[1] - bb_.ext[0], lim))
    bbx = p.shape.BoundingBox()
    if max(bbx.xlen, bbx.ylen, bbx.zlen) > R_('jlc_len'): N_.append('[jlc_len] %.0f mm long (JLCCNC bends up to 800)' % max(bbx.xlen, bbx.ylen, bbx.zlen))
    if min(flat.bounds[2] - flat.bounds[0], flat.bounds[3] - flat.bounds[1]) < R_('bend_blank')[2]: F.append('[bend_blank] smaller than 3 x 3 mm')
    # flanges that meet in a corner (not parent and child): at least 0.4 mm apart in the folded part
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    pieces = {}
    for f in sh.flanges:
        pl = cq.Plane(origin=cq.Vector(*map(float, f.o)), xDir=cq.Vector(*map(float, f.es)), normal=cq.Vector(*map(float, f.en)))
        import cadlib as L
        pieces[f.name] = L._extrude_prof(cq.Workplane(pl), [tuple(q) for q in list(f.poly.exterior.coords)[:-1]], t)
    rel = {(b.parent.name, b.child.name) for b in sh.bends} | {(b.child.name, b.parent.name) for b in sh.bends}
    names = list(pieces)
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            if (names[i], names[j]) in rel: continue
            bi, bj = pieces[names[i]].BoundingBox(), pieces[names[j]].BoundingBox()
            if bi.xmin > bj.xmax + 1 or bj.xmin > bi.xmax + 1 or bi.ymin > bj.ymax + 1 or bj.ymin > bi.ymax + 1 or bi.zmin > bj.zmax + 1 or bj.zmin > bi.zmax + 1: continue
            dd = BRepExtrema_DistShapeShape(pieces[names[i]].wrapped, pieces[names[j]].wrapped); dd.Perform()
            if dd.IsDone() and dd.Value() < R_('flange_gap') - 1e-3:
                F.append('[flange_gap] %s and %s are %.2f mm apart in the folded part (at least 0.4)' % (names[i], names[j], dd.Value()))
    out['flat'] = flat; out['lines'] = lines
    return out


def check_bent(p, t):
    F, N_ = [], []
    if p.mat not in R_('materials'): F.append('[materials] %s is not a material PCBWay bends' % p.mat)
    if not R_('bend_t')[0] <= t <= R_('bend_t')[1]: F.append('[bend_t] %.1f mm, bent' % t)
    solid_checks(p, t, F, N_)
    if getattr(p, 'sheet', None) is None:
        F.append('[uniform_t] no flat pattern: the part is not one bent sheet (sheet8)')
        return sorted(set(F)), sorted(set(N_)), {}
    out = sheet_checks(p, t, F, N_)
    N_.append('[k_factor] flat pattern at K %.2f, inside R %g' % (p.sheet.k, p.sheet.r))
    return sorted(set(F)), sorted(set(N_)), out


def main(argv=None):
    import cad8, cad8_base as B
    argv = sys.argv[1:] if argv is None else argv
    only = set(argv[argv.index('--only') + 1:]) if '--only' in argv else None
    from cad8_bay import front_panel
    parts = [*cad8.build(),front_panel(public=True)]; rep = {}; nf = nn = 0; seen = set()
    for q in B.PLATES:
        if q.file in seen or (only and q.file not in only): continue
        seen.add(q.file); F, N_ = check_flat(q); rep[q.file] = dict(kind='flat', mat=q.mat, t=q.t, size=[round(v, 1) for v in (q.flat().bounds[2] - q.flat().bounds[0], q.flat().bounds[3] - q.flat().bounds[1])], fails=F, notes=N_)
    for p in parts:
        if p.proc != 'LASER+BEND' or p.file in seen or (only and p.file not in only): continue
        seen.add(p.file); m = re.search(r'\((\d+(?:\.\d+)?) mm', p.name); t = float(m.group(1))
        F, N_, out = check_bent(p, t); bb = p.shape.BoundingBox()
        rep[p.file] = dict(kind='bent', mat=p.mat, t=t, size=[round(v, 1) for v in (bb.xlen, bb.ylen, bb.zlen)], fails=F, notes=N_,
                           bends=[dict(name=b.name, deg=round(b.deg, 2), up=b.up, r=p.sheet.r, length=round(b.ext[1] - b.ext[0], 1)) for b in p.sheet.bends] if getattr(p, 'sheet', None) else [],
                           flat=[round(v, 1) for v in out['flat'].bounds] if out else None)
    nc = 0; asks = {}
    for k, r in rep.items():                                                         # the listed places PCBWay is asked to confirm: not failures, but never silent
        keep, conf = [], []
        for w in r['fails']:
            c = next((c for c in CONFIRM if c[0] in (k, CONFIRM_AS.get(k)) and ('[%s]' % c[1]) in w and c[2] in w), None)
            (conf if c else keep).append(w if not c else '%s  -- confirm: %s; if not: %s' % (w, c[3], c[4]))
            if c: asks.setdefault(CONFIRM.index(c), []).append((k, w))
        r['fails'], r['confirm'] = keep, conf
    for k, r in rep.items():
        for w in r['confirm']: print('confirm %-23s %s' % (k, w[:300])); nc += 1
    for k, r in rep.items():
        for w in r['fails']: print('FAIL %-26s %s' % (k, w)); nf += 1
    for k, r in rep.items():
        for w in r['notes']: print('note %-26s %s' % (k, w)); nn += 1
    if not only:
        json.dump(dict(rules={k: dict(level=v[0], value=v[1] if not isinstance(v[1], dict) else {str(a): b for a, b in v[1].items()}, what=v[2], source=v[3]) for k, v in RULES.items()}, parts=rep),
                  open(os.path.join(HERE, '..', 'out', 'dfm8.json'), 'w'), indent=1, default=str)
    if not only and len(rep) > R_('quote_rows'): print('note %-26s [quote_rows] %d made parts: more than the %d files one PCBWay quote takes, so they go in %d quotes' % ('(the order)', len(rep), R_('quote_rows'), -(-len(rep) // R_('quote_rows')))); nn += 1
    if not only:
        with open(os.path.join(HERE, '..', 'out', 'dfm8_confirm.txt'), 'w') as fh:
            # (9 Dec) one question per place on the board: a place often breaks a rule in several ways (a hole and its countersink beside two bends), and the two front panels
            # are one sheet. PCBWay answers each question once
            fh.write("For PCBWay's engineers (study/dfm8.py): %d questions, one per place; each breaks a published rule, says why it stays and what we do if you say no.\n\n" % len(asks))
            for n_, i in enumerate(sorted(asks)):
                c = CONFIRM[i]; files = sorted({k for k, _ in asks[i]})
                fh.write('%d. %s [%s] (%d %s): %s.\n   If not: %s.\n' % (n_ + 1, ' and '.join(files), c[1], len(asks[i]), 'feature' if len(asks[i]) == 1 else 'features', c[3], c[4]))
            fh.write('\nThe same, feature by feature (%d), as each drawing lists them:\n' % nc)
            for k, r in rep.items():
                for w in r['confirm']: fh.write('%s: %s\n' % (k, w))
            fh.write('\nTooling and sizes to confirm (guidelines, not limits):\n')
            for k, r in rep.items():
                for w in r['notes']:
                    if any(t_ in w for t_ in ('[z_bend]', '[tooling]', '[bend_sharp]', '[csk_std]', '[pem_bend_tl]', '[hole_stack]')): fh.write('%s: %s\n' % (k, w))
    print('%d different cut parts checked: %d failures, %d places to confirm with PCBWay (%d questions), %d notes' % (len(rep), nf, nc, len(asks), nn)); return 1 if nf else 0


if __name__ == '__main__':
    sys.exit(main())
