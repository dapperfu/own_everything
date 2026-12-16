"""drawings8.py — one PDF per cut part, for PCBWay's sheet-metal quote: what its STEP and DXF cannot say (threads, countersinks and their side, pressed-in nuts and their side, bends).
Flat parts: the outline and every hole come from the CAD's own plate (cad8_base.Plate), so the sheet cannot differ from the DXF. Seen from the front face; positions from the lower
left corner of the part as drawn, in mm. Bent parts: three views of the part as bent; the STEP is the master.
Run after model/export8.py:  python drawings8.py   -> ../cad/pdf/<file>.pdf and ../out/drawings8.json"""
import sys, os, json, math, re, textwrap
from collections import Counter
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..'); sys.path.insert(0, os.path.join(ROOT, 'model'))
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
from matplotlib.backends.backend_pdf import PdfPages
from shapely.geometry import Polygon
from shapely.ops import unary_union
import shapely

FD = os.path.join(ROOT, '..', 'v7', 'study', 'fonts')
F_T, F_B, F_M = (fm.FontProperties(fname=os.path.join(FD, f)) for f in ('Gabarito-800.ttf', 'JetBrainsMono-300.ttf', 'JetBrainsMono-500.ttf'))
PDF_DIR = os.path.join(ROOT, 'cad', 'pdf')
MATN = dict(al6061='Aluminium 6061-T6', al5052='Aluminium 5052-H32', st235='Mild steel 1018 (PCBWay\'s mild steel; checked at a 235 MPa yield, not SPCC), zinc plated', pmma='Clear acrylic (PMMA)', ss304='Stainless steel 304 (1.4301)')
RED, INK, SOFT = '#c00000', '#101012', '#6a6c72'
PRINT_PROCESS = 'HP Multi Jet Fusion (MJF), PA12, printed solid: not SLS, not FDM'
PUBLIC_PRINTS = ('charge_port_carrier', 'public_button_guard', 'public_pack_tray')          # (integration, 10 Dec: the public kit's prints state the same process, tolerance and finish)
PRINT_TOL = 'PCBWay MJF: ±0.25 mm for sizes under 100 mm, ±0.25 % of the size above 100 mm.'
PRINT_FINISH = 'As printed, powder removed (bead blasted); its own MJF grey, no dye, no coating.'
# what each of these parts needs besides its holes (file name -> lines)
NOTES = {
    'deck_rear': ['Bend with a punch radius of 10 mm or more. Countersinks on the TOP face.'], 'deck_front': ['Bend with a punch radius of 10 mm or more. Countersinks on the TOP face.'],
    'cross_plate_long': ['END FACES straight and square to the long sides; all 4 from the same sheet and cut: equal length within 0.1 (bolts squeeze them).'],
    'cross_plate_short': ['END FACES straight and square to the long sides; all 4 from the same sheet and cut: equal length within 0.1 (bolts squeeze them).'],
    # (10 Dec, order review made-parts:F9) the other three of the four long plates (they are clamped together with cross_plate_long): the same requirement on their own drawing
    'cross_plate_long_full': ['END FACES straight and square to the long sides; these 3 and cross_plate_long (all 4 long cross plates) from the same sheet and cut: equal length within 0.1 (bolts squeeze them).'],
    'carriage_web': ['The small FOOT beside the large hole (its short flat edge, facing the two T-slots) carries load: straight, square to the faces, no burrs. 2 the same.'],
    'carriage_front_plate': ['The TOP EDGE (the long straight one) carries load from two feet: straight, square to the faces, no burrs.'],
    'lock_bar': ['The big OPEN SLOT guides a sliding key that locks the wheel: its two long sides straight, parallel and square to the faces, no burrs. Its width must stay within 0.2 mm.'],
    'latch_key': ['This key slides in a slot and locks the wheel: its two long sides straight, parallel and square to the faces, its pointed end (the TOOTH) exactly as drawn, no burrs. Its width must stay within 0.2 mm.'],
    'latch_lip_plate': ['FINGERS PULL ON THE BENT LIP: deburr it and round all its edges by 0.5 to 1 mm.',
                        # (10 Dec, order review fasteners:F7 / made-parts:F2) its two M5 are pressed-in nuts PEM S-M5-2 (features 3 and 4), not cut threads; the order of operations stated
                        'ORDER OF OPERATIONS: cut, bend, zinc plate the plate, THEN press in the two PEM S-M5-2 (zinc plated as PEM supplies them), body on the side the drawing gives. Do not plate over '
                        'the nuts (zinc in their threads, and plating hardened nuts risks hydrogen embrittlement). No threads are cut in this part. Afterwards an M5 screw must turn into each nut by hand.',
                        'The flat part slides on another plate: flat within 0.2 mm, no burrs at its two slots.'],
    'belly_pan': ['A RUBBER SEAL is stuck along the edges of the flat middle part (9 mm wide): that area flat within 0.5 mm, smooth, no burrs. V9 final: 3 mm sheet, the long edges are NOT bent (flat to the edge). 4 Dec: the ramp in front of the motor rises 15 mm at 70 deg (a joggle, 16 mm between its bends); inside radius 3 mm on every bend, as the STEP. The two tabs beside the ramp run back past its bend line: '
                  'bend the ramp with die sections under it only.'],          # (10 Dec) + pan_relief_note(), added where the drawing is made (main)
    'bay_bulkhead_rear': ['A RUBBER SEAL presses on its LOWER SIDE: the lower edge and the undersides of its bottom flange must lie in one plane within 0.3 mm, smooth, no burrs. The slots beside the bends are drawn: no other bend reliefs there.'],
    'bay_front_panel': ['A RUBBER SEAL presses on its LOWER SIDE: the lower edges of its two outer walls and the underside of its bottom flange must lie in one plane within 0.3 mm, smooth, no burrs.',
                        'Personal kit. The keyed service opening accepts the display and the public conversion carrier. The separate two-flat opening accepts the personal DC jack. Deburr both faces and protect the outer gasket lands.'],
    'bay_side_plate': ['The LONG LOWER EDGE (the longest straight one) presses on a rubber seal: straight, no burrs. Round it by 0.2 to 0.3 mm.'],
}


def handed_pem_note(file, rows):
    """(10 Dec, final fix round; order review made-parts, follow-on of fasteners:F1) the two grip end plates have the same outline and the same holes; only the face their pressed-in nut
    stands on differs, and nothing on either drawing said which face is FRONT, so a swapped plate showed only when the lock closed. The face comes from the drawing's own nut row"""
    pair = {'grip_end_plate_left': ('left', 'L', 'grip_end_plate_right'), 'grip_end_plate_right': ('right', 'R', 'grip_end_plate_left')}
    if file not in pair: return []
    faces = sorted({str(r[4]).split('its body on the ')[1].split(' face')[0] for r in rows if 'press in nut' in str(r[4])})
    if len(faces) != 1: raise SystemExit('%s: its pressed-in nut faces %s: one expected' % (file, faces))
    side, mark, twin = pair[file]; face = faces[0]
    return ['HANDED PAIR: %s and %s have the same outline and the same holes; only the face of the pressed-in nut differs. FRONT FACE = the face you look at in view A and in the cut '
            'profile (the DXF as drawn, not mirrored). This plate (the %s one): the nut\'s body on its %s face. After pressing in the nut, mark the plate "%s" beside the nut with a paint '
            'marker. Seen with its nut towards you, the left plate\'s outline is as drawn and the right plate\'s is its mirror image.' % (file, twin, side, face, mark)]


def pan_relief_note():
    """(10 Dec, order review made-parts:F3) the ramp's two bend reliefs as the CAD cuts them (cad8_belly.PAN_BEND relief_past past the floor's tangent line; the tangent line is half
    the bend allowance past the bend's centre line in the flat pattern, sheet8 K). Until 10 Dec the note said '6.9 past the bend line', 3.3 mm longer than the DXF: lengthened, their ends
    would reach under the seal's tail, a way for water into the battery box"""
    import cad8_belly as BE, cad8_base as B_, sheet8 as SM
    sh = SM.Sheet(B_.PAN_T, 'al5052'); half_ba = math.radians(B_.RAMP['deg']) * (sh.r + sh.k * B_.PAN_T) / 2.0; past = BE.PAN_BEND['relief_past']
    return ('The two slots beside the ramp are its bend reliefs: %g wide, they end %.1f mm past the floor\'s tangent line (%.1f past the ramp-to-floor bend line of the flat DXF), exactly as '
            'the DXF and the STEP. Do NOT lengthen them: their ends lie under the rubber seal (see the shop-confirmation note on these reliefs). No other cut-outs under the seal.' % (BE.SLIT, past, half_ba + past))


HOLE_STACK_TOL = 0.1          # (10 Dec, order review fasteners:F8) mm: the hinge's M8 holes to each other, in each of the four plates they pass
HOLE_DIA_TOL = 0.0            # mm a Ø8.4 hinge hole may be UNDER 8.4 (leaf_bolts8 checks the stack with each one this much under). (11 Dec; fasteners, the hinge note fix's new
#   problem) 0 again, +HOLE_OVER over: with the 10 Dec band of 8.4 +-0.1 the stack passed only if PCBWay held the positions to +-0.1 (needs 0.80 of 0.66 mm at the general +-0.2),
#   with no fallback if it answers no to [hole_stack]; with the holes no smaller than 8.4 it passes at +-0.2 too (0.80 of 0.86). The DXF stays 8.4 (the FE bodies leaf, leafo,
#   rail_f keep their holes); the note asks the cut to aim inside the band, so a cut aimed at the DXF is not on its limit (the made-parts reviewer's point of 10 Dec)
HOLE_OVER = 0.1               # mm a Ø8.4 hinge hole may be over 8.4


def hinge_stack():
    """every flat plate a hinge-leaf M8 passes (cad8_mid LEAF_BOLTS: sk 'leaf' / 'leafc'), found by its holes on the bolt's axis (the 1 mm shim is not in the bolts' hole lists):
    [(bolt record, plate, hole diameter, 'csk' or 'clr')]"""
    import cad8_base as B
    out = []
    for h in B.HOLES:
        if h.get('sk') not in ('leaf', 'leafc'): continue
        a = np.asarray(h['a'], float); p0 = np.asarray(h['p'], float)
        for q in B.PLATES:
            if abs(abs(q.ew @ a) - 1.0) > 1e-6: continue
            s0 = (q.o - p0) @ (-a); s1 = s0 + q.t * (q.ew @ (-a))                       # where the plate's two faces are along the shank
            if not (min(s0, s1) > -0.5 and max(s0, s1) < h['L'] + 0.5): continue
            u, v = q.uv(p0); hit = [d for (hu, hv, d, k) in q.holes if math.hypot(hu - u, hv - v) < 0.05]
            if hit: out.append((h, q, hit[0], 'csk' if any(math.hypot(c_[0] - u, c_[1] - v) < 0.05 for c_ in q.csks) else 'clr'))
    return out


def hinge_stack_files():
    """the cut parts every hinge-leaf M8 passes: their drawing files"""
    return sorted({q.file for _, q, _, _ in hinge_stack()})


def hinge_stack_note(file):
    """(10 Dec, order review fasteners:F8) each hinge M8 passes four separately cut plates (inner leaf, front rail, shim, outer leaf); at the general ±0.2 on every hole position
    two Ø8.4 holes can sit 0.57 mm apart on a 7.97 mm shank, so a bolt may not pass. study/leaf_bolts8.py checks the stack at HOLE_STACK_TOL"""
    st = hinge_stack()
    if file not in {q.file for _, q, _, _ in st}: return []
    mates = sorted({q.file for h, q, _, _ in st if any(h2 is h and q2.file == file for h2, q2, _, _ in st)} - {file})          # the parts on the same bolts as this one
    # (10 Dec, final fix round; order review made-parts, quote against drawings) the Ø8.4 holes were asked 'no smaller than 8.4 (+0.1 / 0)' while the DXF draws them at 8.4, the bottom of
    #   that band: a cut aimed at the DXF was on the limit. (11 Dec) The band is +HOLE_OVER / -HOLE_DIA_TOL again (8.3 let the stack depend on +-0.1 positions), and the note says
    #   where to aim: its middle; leaf_bolts8 checks the stack with every hole at its smallest
    lo_, hi_ = 8.4 - HOLE_DIA_TOL, 8.4 + HOLE_OVER
    return ['HINGE BOLT HOLES: this part is bolted to %s by four M8 (its Ø8.4 and Ø9 holes and countersinks): locate these four holes to each other within ±%g mm, cut in one program, '
            'and cut the Ø8.4 ones no smaller than %g (+%g / -%g: %g to %g, aim at %g; the DXF draws %g). The parts are stacked at assembly and an M8 must pass all of them by hand.'
            % (', '.join(mates), HOLE_STACK_TOL, lo_, HOLE_OVER, HOLE_DIA_TOL, lo_, hi_, round((lo_ + hi_) / 2.0, 2), 8.4)]


def kick_note(file):
    """the decks' four bends act together: 1 degree off in each could put the end 6 mm too high. The rails carry the deck, so what counts is the whole kick: 1.5 mm is what the deck brackets'
    rubber washers take up (3 mm thick, 8 x 4.3 since 10 Dec: about 110 N each at half their thickness, estimated). A bigger gap must not be forced closed"""
    import cad8_mid as MID
    half = file[5:]; y = [q[1] for q in MID.deck_under_line(half)]
    return ['THE WHOLE KICK (all four bends together): its flat end %.1f ±1.5 above the main flat (above = the countersunk TOP side), parallel to it within 1°. Adjust the bends to reach this; tell us before bending if you can\'t.' % (max(y) - min(y)),
            'HAND HOLE AND THE CORNERS BESIDE IT%s: people put their hands in here. Deburr all its edges, top and bottom, and round them by 0.5 to 1 mm. Tell us if you can\'t.' % (', AND THE SMALLER FINGER HOLE IN THE SLOPE' if half == 'front' else '')]


def csk_d(m, face=None):
    """(9 Dec) the seat's diameter at the face as the CAD cuts it (cad8_base.csk_diameter): until 8 Dec this was ISO 10642's head (M8: 17.9) whatever the CAD cut"""
    from cad8_base import csk_diameter
    return csk_diameter(m, face)


def hole_label(kind, d, seat):
    """seat: (its diameter at the face, on the front face) for a countersunk hole, else None"""
    m = re.match(r'tap(\d+)$', kind)
    if m: return 'M%s thread, through (tap drill Ø%g)' % (m.group(1), d)
    if seat: return 'Ø%g through + 90° countersink Ø%g on the %s face' % (d, round(seat[0], 2), 'FRONT' if seat[1] else 'BACK')
    return 'Ø%g through' % d


def poly_lines(ax, g, x0, y0):
    for gg in (g.geoms if hasattr(g, 'geoms') else [g]):
        xs, ys = gg.exterior.xy; ax.fill(np.array(xs) - x0, np.array(ys) - y0, color='#eef0f3', lw=0); ax.plot(np.array(xs) - x0, np.array(ys) - y0, color=INK, lw=0.8)
        for it in gg.interiors:
            xs, ys = it.xy; ax.fill(np.array(xs) - x0, np.array(ys) - y0, color='white', lw=0); ax.plot(np.array(xs) - x0, np.array(ys) - y0, color=INK, lw=0.6)


def frame(ax, w, h, title):
    s = max(w, h)
    ax.annotate('', xy=(w, -0.06 * s), xytext=(0, -0.06 * s), arrowprops=dict(arrowstyle='<->', lw=0.6)); ax.text(w / 2, -0.085 * s, '%.1f' % w, ha='center', va='top', fontproperties=F_M, fontsize=9)
    ax.annotate('', xy=(-0.05 * s, h), xytext=(-0.05 * s, 0), arrowprops=dict(arrowstyle='<->', lw=0.6)); ax.text(-0.07 * s, h / 2, '%.1f' % h, ha='right', va='center', rotation=90, fontproperties=F_M, fontsize=9)
    ax.plot([0], [0], marker='+', color=RED, ms=10); ax.text(0, 0, '  0,0', color=RED, fontproperties=F_B, fontsize=8, va='top')
    ax.set_aspect('equal'); ax.axis('off'); m = 0.13 * s; ax.set_xlim(-m, w + m); ax.set_ylim(-m, h + m); ax.set_title(title, loc='left', fontproperties=F_T, fontsize=11)


def sheet(file, part, qty, t, draw, rows, notes):
    """title, views (draw(fig)), hole table (number, view, x, y, text)"""
    fig = plt.figure(figsize=(16.54, 11.69)); fig.patch.set_facecolor('white')
    fig.text(0.04, 0.955, file.replace('_', ' ').upper(), fontproperties=F_T, fontsize=20, color=INK)
    bb = part.shape.BoundingBox(); bent = part.proc == 'LASER+BEND'; size = (bb.xlen, bb.ylen, bb.zlen)
    import cad8_base as B_
    flat = next((q for q in B_.PLATES if q.id == part.id), None)
    if not bent and flat is not None:                              # a flat part's own size, not its size at its angle in the board
        x0, y0, x1, y1 = flat.flat().bounds; size = (max(x1 - x0, y1 - y0), min(x1 - x0, y1 - y0), t)
    info = textwrap.wrap('Part: ' + part.name.replace('≥', 'at least'), 150)[:2] + [
        'Quantity: %d     Material: %s, %g mm     Process: laser cut%s     Size%s: %.1f × %.1f × %.1f mm' % (qty, MATN.get(part.mat, part.mat), t, ' + bend' if bent else '', ' bent' if bent else '', *size),
        '%s; this sheet adds threads, countersinks, pressed-in nuts. Millimetres. Cut edges ±0.2, hole positions ±0.2%s. Deburr all edges.' % ('%s.step is the master' % file if bent else '%s.dxf is the cut outline (the STEP: the same in 3D)' % file, '; bend angles ±1°, bend lines ±0.3' if bent else '')]
    if not bent and t >= 4.0: info.append('Its edge or tabs fit into slots in other parts: if your sheet is more than 0.2 thicker than %g, tell us before you cut it.' % t)
    if bent: info.append('The STEP shows the real bends: inside radius %g on every bend (keep its outside sizes). %s_flat.dxf is its flat pattern (K 0.3, one centre line per bend) for reference: the STEP is the master.' % (part.sheet.r if getattr(part, 'sheet', None) else t, file))
    for i, s_ in enumerate(info): fig.text(0.04, 0.93 - i * 0.017, s_, fontproperties=F_B, fontsize=9.2, color=INK)
    for i, s_ in enumerate(w for n_ in notes for w in textwrap.wrap(n_, 98 if bent else 150)): fig.text(0.04, 0.93 - (len(info) + i) * 0.017, s_, fontproperties=F_M, fontsize=9.2, color=RED)
    draw(fig)
    if rows:
        n = 17; head = '#    VIEW  X         Y         WHAT'
        for c in range((len(rows) + n - 1) // n): fig.text(0.04 + 0.46 * c, 0.262, head, fontproperties=F_M, fontsize=8.4, color=INK)
        for j, (i, vw, x, y, lab) in enumerate(rows): fig.text(0.04 + 0.46 * (j // n), 0.262 - 0.0138 * (1 + j % n), '%-4d %-5s %-9.1f %-9.1f %s' % (i, vw, x, y, lab[:84]), fontproperties=F_B, fontsize=7.2, color=INK)
    else: fig.text(0.04, 0.262, 'No holes to mark: cut as the outline.', fontproperties=F_B, fontsize=10, color=INK)
    fig.text(0.04, 0.012, 'Folding board V8 · %s' % file, fontproperties=F_B, fontsize=7.5, color=SOFT); return fig


def finished_bores(plate):
    """Precision bores carry the finished size and limits along with their locations in plate coordinates."""
    features = list(getattr(plate, 'finished_bores', ()))
    if plate.id in ('web_l', 'web_r'):
        import cad8_front as carriage
        bearing = carriage.BUSH.get('catalog', {})
        if 'housing' in bearing:
            low, high = bearing['housing']
            for centre in (carriage.S1, carriage.S2):
                features.append(dict(centre=carriage.xy2tn(*centre), diameter=carriage.BUSH['hole'],
                                     limits=(low, high), fit='H7', source=bearing['mpn'], matched=True))
    return features


def verify_finished_bore(shape, feature, xy, thickness):
    """Verify the finished-size cylindrical face in the actual, shop-oriented STEP master."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    bounds = shape.BoundingBox()
    x, y = xy[0] + bounds.xmin, xy[1] + bounds.ymin
    nominal = feature['diameter']
    low, high = feature['limits']
    if not (0 < low <= nominal <= high):
        raise ValueError(f'Invalid finished bore limits {low}, {high} for diameter {nominal}.')
    import cadquery as cq
    if shape.isInside(cq.Vector(x, y, (bounds.zmin + bounds.zmax) / 2)):
        raise ValueError(f'Expected an open finished bore, found material at {xy}.')
    for face in shape.Faces():
        if face.geomType() != 'CYLINDER':
            continue
        cylinder = BRepAdaptor_Surface(face.wrapped).Cylinder()
        origin = cylinder.Location()
        if (abs(cylinder.Axis().Direction().Z()) > .99999 and abs(cylinder.Radius()*2 - nominal) < .001
                and math.hypot(origin.X() - x, origin.Y() - y) < .006
                and abs(face.BoundingBox().zlen - thickness) < .002
                and abs(face.Area() - math.pi * nominal * thickness) < .01):
            return
    raise ValueError(f'No full {nominal:g} mm finished bore at {xy} in the STEP.')


def flat_pems(q):
    """(10 Dec, order review fasteners:F1) the pressed-in nuts of a flat plate, found by the nuts themselves (as bent_sheet does): {(u, v) of the hole: (PEM code, the face its body
    stands on, the nut's part id)}. Every 'pem' hole must have its nut and every nut that names this plate must sit on one of its 'pem' holes, or the drawing is refused"""
    import cad8_base as B
    want = {x.id: x for x in B.PARTS if str(x.bom).startswith('pem') and q.id in (x.allow or [])}
    got = {}
    for (u, v, d, k) in q.holes:
        if not k.startswith('pem'): continue
        hit = []
        for x in want.values():
            c = np.array(x.shape.Center().toTuple()); cu, cv = q.uv(c)
            if math.hypot(cu - u, cv - v) < 0.5 and abs(q.w(c) - q.t / 2) < q.t / 2 + 9.0: hit.append(x)
        if len(hit) != 1: raise RuntimeError('%s: the pressed-in-nut hole at (%.2f, %.2f) has %d nuts on it' % (q.id, u, v, len(hit)))
        x = hit[0]; code = re.search(r'PEM ([A-Z]+-M\d+-\d)', x.name).group(1)
        if abs(d - 2 * B.pem_hole_r(code)) > .012: raise ValueError('%s: CAD hole Ø%g does not match the mounting hole for %s' % (q.id, d, code))
        got[(round(u, 3), round(v, 3))] = (code, 'FRONT' if q.w(np.array(x.shape.Center().toTuple())) > q.t / 2 else 'BACK', x.id)
    if set(want) != {g_[2] for g_ in got.values()}:
        raise RuntimeError('%s: pressed-in nuts %s, but the drawing labels %s' % (q.id, sorted(want), sorted(g_[2] for g_ in got.values())))
    return got


def pem_label(code, face):
    import cad8_base as B
    return 'Ø%g +0.08/0, press in nut PEM %s, its body on the %s face' % (B.PEM[code]['hole'], code, face)


def flat_sheet(q, part, qty):
    g = q.flat(); x0, y0, x1, y1 = g.bounds; flip = (y1 - y0) > (x1 - x0)                         # long side across
    tr = (lambda u, v: (v - y0, x1 - u)) if flip else (lambda u, v: (u - x0, v - y0))
    gg = shapely.transform(g, lambda c: np.column_stack(tr(c[:, 0], c[:, 1]))); w, h = gg.bounds[2] - gg.bounds[0], gg.bounds[3] - gg.bounds[1]; rows = []
    seats = {(round(c_[0], 3), round(c_[1], 3)): (csk_d(c_[2], c_[4] if len(c_) > 4 else None), bool(c_[3])) for c_ in q.csks}
    pems = flat_pems(q)
    holes = sorted(((*tr(u, v), d, k, seats.get((round(u, 3), round(v, 3)))) for (u, v, d, k) in q.holes), key=lambda r: (r[3], round(r[1]), r[0]))
    pem_at = {tuple(np.round(tr(u, v), 3)): pems[(round(u, 3), round(v, 3))] for (u, v, d, k) in q.holes if (round(u, 3), round(v, 3)) in pems}

    def draw(fig):
        ax = fig.add_axes([0.04, 0.30, 0.92, 0.49]); poly_lines(ax, gg, 0.0, 0.0)
        for i, (x, y, d, k, seat) in enumerate(holes):
            ax.add_patch(plt.Circle((x, y), d / 2, fill=False, color=RED, lw=0.9)); ax.text(x + d / 2 + 0.5, y + d / 2 + 0.5, str(i + 1), color=RED, fontproperties=F_M, fontsize=8)
            if seat: ax.add_patch(plt.Circle((x, y), seat[0] / 2, fill=False, color=RED, lw=0.5, ls='-' if seat[1] else '--'))
        frame(ax, w, h, 'FRONT FACE (the face you look at; dashed = on the back)')
    for i, (x, y, d, k, seat) in enumerate(holes):
        pm = pem_at.get(tuple(np.round((x, y), 3)))
        rows.append((i + 1, 'front', x, y, pem_label(pm[0], pm[1]) if pm else hole_label(k, d, seat)))
    feats = Counter('thread' if k.startswith('tap') else 'countersink' if k.startswith('csk') else 'pem' if k.startswith('pem') else 'hole' for *_, k, _ in holes)
    for bore in finished_bores(q):
        x,y = tr(*bore['centre'])
        low,high = bore['limits']
        rows.append((len(rows)+1,'front',x,y,f"Ø{bore['diameter']:g} {bore['fit']} through ({low:.3f}–{high:.3f} mm)"))
        feats['precision_bore'] += 1
    return draw, rows, feats


def bores(shape):
    """full round holes: (axis, a point on it, diameter)"""
    import cadquery as cq
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    out = []
    for f in shape.Faces():
        if f.geomType() != 'CYLINDER': continue
        s = BRepAdaptor_Surface(f.wrapped)
        if abs(s.LastUParameter() - s.FirstUParameter()) < 5.5: continue
        cy = s.Cylinder(); pt = s.Value(0.5 * (s.FirstUParameter() + s.LastUParameter()), 0.5 * (s.FirstVParameter() + s.LastVParameter())); ax = cy.Axis(); o, d = ax.Location(), ax.Direction()
        a = np.array([d.X(), d.Y(), d.Z()]); o = np.array([o.X(), o.Y(), o.Z()]); p = np.array([pt.X(), pt.Y(), pt.Z()]); r = (p - o) - ((p - o) @ a) * a
        n = f.normalAt(cq.Vector(*p)); n = np.array([n.x, n.y, n.z])
        if n @ r < 0: out.append((a, o + a * ((p - o) @ a), 2 * cy.Radius()))
    merged = []
    for a, o, d in out:
        if not any(abs(abs(a @ a2) - 1) < 1e-3 and abs(d - d2) < 0.02 and np.linalg.norm((o - o2) - ((o - o2) @ a2) * a2) < 0.2 and abs((o - o2) @ a2) < 12.0 for a2, o2, d2 in merged): merged.append((a, o, d))
    return merged


def silhouette(shape, u, v):
    vs, tris = shape.tessellate(0.15, 0.3); P = np.array([x.toTuple() for x in vs]); uv = np.column_stack([P @ u, P @ v]); polys = []
    for t in tris:
        q = uv[list(t)]
        if abs((q[1, 0] - q[0, 0]) * (q[2, 1] - q[0, 1]) - (q[2, 0] - q[0, 0]) * (q[1, 1] - q[0, 1])) > 1e-6: polys.append(Polygon(q))
    return unary_union([g.buffer(0.001) for g in polys]).buffer(-0.001)


def bent_sheet(part, qty, B, get):
    from export8 import bent_frame                                       # (the same view as its STEP)
    _, u, n = bent_frame(part.shape); v = np.cross(n, u); P = np.array([x.toTuple() for x in part.shape.Vertices()])
    views = [('A', n, u, v, [0.04, 0.30, 0.50, 0.52]), ('B', u, -n, v, [0.58, 0.57, 0.38, 0.26]), ('C', v, u, -n, [0.58, 0.30, 0.38, 0.24])]
    mid = lambda h: np.asarray(h['p'], float); feats, rows, marks = Counter(), [], {w[0]: [] for w in views}
    hs = []
    joint_id=part.id.split('@')[0]
    for (a, o, d) in bores(part.shape):
        lab = 'Ø%g through' % round(d, 2); kind = 'hole'
        for x in B.PARTS:                                                                # a pressed-in nut on this hole's axis (found by the nut itself: some have no screw of their own)
            if not str(x.bom).startswith('pem') or joint_id not in (x.allow or []): continue
            w = np.array(x.shape.Center().toTuple()) - o
            if abs(w @ a) < 9.0 and np.linalg.norm(w - (w @ a) * a) < 0.5:
                code = re.search(r'PEM ([A-Z]+-M\d+-\d)', x.name).group(1)
                minimum = B.PEM[code]['hole']
                if abs(d - 2*B.pem_hole_r(code)) > .012:
                    raise ValueError(f'{part.file}: CAD hole Ø{d:g} does not match the mounting hole for {code}.')
                lab = f'Ø{minimum:g} +0.08/0, press in nut PEM {code}'
                kind='pem';hs.append((a, o, d, lab, kind, x));break
        if kind == 'pem': continue
        for h in B.HOLES:
            if joint_id not in h['parts']: continue
            ha = np.asarray(h['a'], float); ha /= np.linalg.norm(ha)
            if abs(abs(ha @ a) - 1) > 1e-2: continue
            w = mid(h) - o; w = w - (w @ a) * a
            if np.linalg.norm(w) > 0.4: continue
            role = h['parts'][joint_id]; m = int(round(h['d']))
            if role == 'pem': raise RuntimeError('%s: no nut found for %s' % (part.id, h['fid']))
            if role == 'csk': lab = 'Ø%g + 90° countersink Ø%.1f for M%d on the top face' % (round(d, 2), csk_d(m), m); kind = 'countersink'          # (its size is read from the STEP: component_drawing)
            if role == 'csk' and joint_id == 'bayf':
                import cad8_bay as bay
                if m == 3 and hasattr(bay, 'FSH_CSK') and any(math.hypot(o[0]-x, o[1]-y)<.03 for x,y in bay.FSH_BOLTS):
                    lab = f'Ø{d:g} H13 through · 90° ±1° countersink Ø{bay.FSH_CSK:g} H13 · outer panel face'
            elif role in ('tap',): lab = 'M%d thread, through (tap drill Ø%g)' % (m, round(d, 2)); kind = 'thread'
            elif role == 'hang': lab = 'keyhole (as drawn)'
            hs.append((a, o, d, lab, kind, None)); break
        else: hs.append((a, o, d, lab, kind, None))
    want, got = {x.id for x in B.PARTS if str(x.bom).startswith('pem') and joint_id in (x.allow or [])}, [h[5].id for h in hs if h[5] is not None]
    if want != set(got) or len(got) != len(set(got)): raise RuntimeError('%s: pressed-in nuts %s, but the drawing labels %s' % (part.id, sorted(want), sorted(got)))
    hs.sort(key=lambda r: (r[4], r[3])); bx = {}
    for nm_, vn, uu, vv, _ in views: bx[nm_] = (float((P @ uu).min()), float((P @ vv).min()), float(np.ptp(P @ uu)), float(np.ptp(P @ vv)))
    for i, (a, o, d, lab, kind, pem) in enumerate(hs):
        nm_, vn, uu, vv, _ = next((w for w in views if abs(abs(a @ w[1]) - 1) < 1e-2), views[0]); x, y = o @ uu - bx[nm_][0], o @ vv - bx[nm_][1]
        if pem is not None: lab += ', nut on the %s side' % ('near' if (np.array(pem.shape.Center().toTuple()) - o) @ vn > 0 else 'far')
        if abs(abs(a @ vn) - 1) > 1e-2: lab += ' (slanted: see STEP)'
        rows.append((i + 1, nm_, x, y, lab)); marks[nm_].append((i + 1, x, y, d)); feats[kind] += 1

    def draw(fig):
        for nm_, vn, uu, vv, box in views:
            ax = fig.add_axes(box); x0, y0, w, h = bx[nm_]; poly_lines(ax, silhouette(part.shape, uu, vv), x0, y0)
            for (i, x, y, d) in marks[nm_]: ax.add_patch(plt.Circle((x, y), d / 2, fill=False, color=RED, lw=0.9)); ax.text(x + d / 2 + 0.5, y + d / 2 + 0.5, str(i), color=RED, fontproperties=F_M, fontsize=8)
            frame(ax, w, h, {'A': 'VIEW A', 'B': 'VIEW B (A seen from its right)', 'C': 'VIEW C (A seen from above)'}[nm_])
    return draw, rows, feats


def sheet_t(shape):
    """a bent sheet's thickness: the distance from its largest flat face to the nearest flat face facing the same way"""
    import numpy as np
    f0 = max(shape.Faces(), key=lambda f: f.Area()); n = np.array(f0.normalAt().toTuple()); c0 = np.array(f0.Center().toTuple()); best = None
    for f in shape.Faces():
        if f.geomType() != 'PLANE' or f.Area() < 0.2 * f0.Area() or abs(abs(np.array(f.normalAt().toTuple()) @ n) - 1) > 1e-3: continue
        d = abs((np.array(f.Center().toTuple()) - c0) @ n)
        if d > 0.1 and (best is None or d < best): best = d
    return best or 0.0


def component_drawing(file,part,qty,thickness,rows,notes,directory,step,profile=None):
    """Use the same projected B-rep and the same manufacturing annotations as the order pack."""
    import cadquery as cq
    from design_hash import design_hash
    from pathlib import Path
    sys.path.insert(0,str(Path(ROOT)/'page'))
    from part_drawing import write_drawing
    shape=cq.importers.importStep(str(step)).val()
    bent=part.proc=='LASER+BEND';printed=part.proc=='PRINT'
    # (10 Dec, order review made-parts:F7) the prints' process, tolerance and finish stated (until 10 Dec placeholders: 'requires engineering review'): HP MJF PA12 for every print
    # (one process; MJF PA12 is near full density, the radio window is a wall of the sealed box), PCBWay's own MJF tolerance (its 3D printing page, read 10 Dec 2026:
    # 'MJF: L<100mm, ±0.25mm. L>100mm, ±0.25%*L(mm)')
    mine_print = printed          # (integration, 10 Dec) every print, the public kit's too: never 'requires engineering review'
    tolerance=('Cut edges ±0.2 mm; hole positions ±0.2 mm.'+(' Bend angles ±1°; bend lines ±0.3 mm.' if bent else '')) if not printed else PRINT_TOL if mine_print else 'Print tolerance requires engineering review.'
    mat=MATN.get(part.mat,part.mat) if not printed else 'PA12 (HP 3D High Reusability PA 12)' if mine_print else 'PA12'
    process=((PRINT_PROCESS if mine_print else 'SLS / MJF') if printed else ('Laser cut and bend' if bent else 'Laser cut')+f' · stock {thickness:g} mm')
    finish=('Zinc plate; deburr all edges' if part.mat=='st235' else 'Deburr all cut edges' if not printed else PRINT_FINISH if mine_print else 'Finish requires engineering review.')
    requirements=list(notes)
    if file in ('hinge_leaf_left', 'hinge_leaf_right'):
        import cad8_mid as hinge
        if hasattr(hinge, 'LEAF_CSK_TOL'):
            requirements.append(f"Two M8 seats for DIN 7991, class 10.9, head Ø16.0 maximum. Finish Ø{hinge.LEAF_CSK:g} ±{hinge.LEAF_CSK_TOL:g} mm. Position ±{hinge.LEAF_HOLE_POSITION_TOL:g} mm on each drawing axis. Gauge the screw at or below flush on the indicated face.")
            rows=[(i,v,x,y,label.replace('ISO 10642','DIN 7991') if 'countersink' in label else label) for i,v,x,y,label in rows]
    if file in ('bay_front_panel','bay_front_panel_public'):
        import cad8_bay as bay
        if hasattr(bay,'FSH_CSK') and not bay.SOLVED_MINE:          # (10 Dec, made-parts:F5: only the old shelf layout has the holes; the personal kit's panel has none)
            requirements.append('Seat both fuse-shelf screws from the outer face of the left leg. Gauge their heads at or below flush after forming.')
    if not printed and not bent:
        from cad8_base import PLATES
        plate = next((p for p in PLATES if p.id == part.id), None)
        if plate is not None:
            bores = finished_bores(plate)
            if bores:
                x0,y0,x1,y1=plate.flat().bounds
                for bore in bores:
                    u,v=bore['centre']
                    xy=(v-y0,x1-u) if y1-y0>x1-x0 else (u-x0,v-y0)
                    verify_finished_bore(shape,bore,xy,thickness)
                requirements.append('Precision bores shown at finish size. Quote secondary machining separately. Inspect all finished diameters.')
                if any(bore.get('matched') for bore in bores):
                    requirements.insert(0,'Engineering review: confirm the allowed machining process and matched-plate alignment before fabrication.')
    if not printed and not bent and thickness>=4:requirements.append(f'Confirm stock more than 0.2 mm over nominal {thickness:g} mm before cutting.')
    if bent:requirements.append(f'Form to finished outside dimensions; nominal inside R {part.sheet.r:g} mm. Developed pattern uses K {part.sheet.k:g}.' if hasattr(part.sheet,'k') else 'Form to finished outside dimensions; see developed bend lines.')
    meta=dict(id=file,overallPlaces=None if printed else 2,name=file.replace('_',' ').upper(),project='FOLDING BOARD V9',revision=design_hash()[:12],material=mat,
        process=process+f' · quantity {qty}',tolerance=tolerance,finish=finish,status='Design review · confirm release before fabrication')
    holds=json.loads(Path(__file__).with_name('drawing_holds.json').read_text())
    if hold:=holds.get(design_hash(),{}).get(file):
        meta['hold']=hold;requirements.insert(0,hold)
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    # The seat in the actual solid can differ from a nominal screw head diameter.
    bbox=shape.BoundingBox();circles=[]
    for edge in shape.Edges():
        if edge.geomType()!='CIRCLE':continue
        circle=BRepAdaptor_Curve(edge.wrapped).Circle();axis=circle.Axis().Direction();centre=circle.Location()
        circles.append((np.array(centre.Coord()),np.array(axis.Coord()),circle.Radius()*2))
    features=[]
    vs=np.array([v.toTuple() for v in shape.Vertices()])
    projections={'A':vs[:,[0,1]],'B':np.column_stack([-vs[:,2],vs[:,1]]),'C':np.column_stack([vs[:,0],-vs[:,2]])}
    lower={'A':(bbox.xmin,bbox.ymin),'B':(-bbox.zmax,bbox.ymin),'C':(bbox.xmin,-bbox.zmax)}
    original=Path(ROOT)/'out/dfm8_confirm.txt'
    if original.is_file() and not file.endswith('_PLAIN'):
        requirements.extend('Shop confirmation · '+line.split(': ',1)[1] for line in original.read_text().splitlines() if line.startswith(file+': '))
    if file.endswith('_PLAIN'):
        prior=Path(ROOT)/'out/plain_plates.json'
        if prior.is_file():
            spec=json.loads(prior.read_text()).get('dfm',{}).get(file.removesuffix('_PLAIN'),{})
            requirements.extend('Shop confirmation · '+line for line in spec.get('confirm',[]))

    for i,view,x,y,label in rows:
        v='A' if view=='front' else view
        if bent:
            shift=projections[v].min(axis=0)-lower[v];x+=shift[0];y+=shift[1]
        if 'countersink' in label:
            normal={'A':np.array([0,0,1]),'B':np.array([1,0,0]),'C':np.array([0,1,0])}[v]
            def coords(c):
                return {'A':(c[0]-bbox.xmin,c[1]-bbox.ymin),'B':(bbox.zmax-c[2],c[1]-bbox.ymin),'C':(c[0]-bbox.xmin,bbox.zmax-c[2])}[v]
            rings=[(d,float(c@normal)) for c,axis,d in circles if abs(axis@normal)>.999 and np.linalg.norm(np.array(coords(c))-[x,y])<.08]
            if rings:
                diameter,depth=max(rings)
                face='front' if depth>=sum(h for _,h in rings)/len(rings) else 'back'
                label=re.sub(r'countersink Ø[0-9.]+','countersink Ø'+format(diameter,'.4f').rstrip('0').rstrip('.'),label)
                if v=='A':label=re.sub(r'on the (?:top|FRONT|BACK) face','on the '+face+' face',label)
        features.append((i,v,x,y,label))
    write_drawing(Path(directory)/(file+'.pdf'),shape,meta,features,requirements,profile,step)


NOTES['radio_window'] = [          # (10 Dec, order review made-parts:F7) the only printed part in the battery box's wall
    'PART OF THE SEALED BATTERY BOX WALL: print it solid, HP MJF PA12 only (not SLS, not FDM), with no hole, pore or gap through its 2 mm; flat within 0.2 mm where its four edges are taped '
    'to the panel. Its water-tightness is not claimed: the builder hose-tests the closed box before the battery goes in.']
NOTES['charge_port_carrier'] = [
    'Connector seat per Tensility 54-00181 rev A. Inspect the two flats at 13.50 to 13.80 and the rounded diameter at 15.30 to 15.60 mm. Seat thickness 3 mm.',
    'Inspect Rotor Clip DSH-30 groove width 1.60 mm and diameter 28.35 to 28.60 mm. Verify installed clip seating, pull-out strength, sealing and coupling access before release.']
NOTES['public_button_guard'] = [
    'Public kit. PA12, HP MJF (as every print). The bore takes the power button\'s 16 mm thread (Ø16.2); the button\'s bezel seats on the 2 mm base, its rim stands 4 mm over the button\'s cap.',
    'Fit: a 1 mm EPDM ring (Ø16.6 / Ø22) between the base and the panel; the button\'s own nut inside clamps the stack. The U opens upwards, towards the deck; the slot at its bottom drains it.']
NOTES['bay_front_panel_public'] = [NOTES['bay_front_panel'][0],
    'Public kit. The keyed 30.60 mm service opening locates the recessed charge-port carrier. Deburr the opening and keep the front gasket land smooth.',
]          # (9 Dec: its five places to confirm are the personal panel's, listed below it from out/dfm8_confirm.txt: dfm8.CONFIRM_AS)

def drawing_parts():
    import cad8, cad8_bay, cad8_public
    return [*cad8.build(), cad8_bay.front_panel(public=True), cad8_bay.charge_carrier(), cad8_public.button_guard_part()]


def sheet_specifications(parts):
    """The cut list, drawings and quote comparison use the same current part features."""
    import cad8_base as B
    plate_seats = {}          # (9 Dec, from the 7 Dec review) one drawing per file: every copy must have the same countersinks, on the same faces (the hinge leaves did not)
    for plate in B.PLATES:
        if plate.file is None: continue
        seats_ = sorted((round(c_[0], 4), round(c_[1], 4), bool(c_[3]), round(csk_d(c_[2], c_[4] if len(c_) > 4 else None), 3)) for c_ in plate.csks)
        if plate_seats.setdefault(plate.file, seats_) != seats_:
            raise SystemExit('%s: its copies need different countersinks (positions, faces or sizes): make them separate, handed parts' % plate.file)
    seen = {}
    qty = Counter(p.file for p in parts if p.proc in ('LASER', 'LASER+BEND'))
    for p in parts:
        if p.proc in ('LASER', 'LASER+BEND') and p.file not in seen: seen[p.file] = p
    for file, p in sorted(seen.items()):
        plate = next((q for q in B.PLATES if q.id == p.id), None)
        if plate is not None and p.proc == 'LASER': t = plate.t; _, rows, feats = flat_sheet(plate, p, qty[file])
        elif p.proc == 'LASER': t = min(p.shape.BoundingBox().xlen, p.shape.BoundingBox().ylen, p.shape.BoundingBox().zlen); _, rows, feats = bent_sheet(p, qty[file], B, B.get)
        else:
            t = float(re.search(r'\((\d+(?:\.\d+)?) mm', p.name).group(1)); tg = sheet_t(p.shape)          # (2 Dec: the decks' names said 6 mm after they became 5)
            if abs(t - tg) > 0.05: raise SystemExit('%s: its name says %g mm, its sheet is %.2f mm' % (file, t, tg))
            _, rows, feats = bent_sheet(p, qty[file], B, B.get)
        spec = dict(qty=qty[file], proc=p.proc, mat=p.mat, t=t, name=p.name, features=dict(feats))
        yield file, p, rows, spec


def main():
    from pathlib import Path
    parts=drawing_parts()
    os.makedirs(PDF_DIR, exist_ok=True)
    index={}
    for file,p,rows,spec in sheet_specifications(parts):
        folder=Path(ROOT)/'cad'
        profile=folder/('flat' if p.proc=='LASER+BEND' else 'dxf')/(file+('_flat' if p.proc=='LASER+BEND' else '')+'.dxf')
        component_drawing(file,p,spec['qty'],spec['t'],rows,NOTES.get(file,[])+(kick_note(file) if file in ('deck_rear','deck_front') else [])+([pan_relief_note()] if file=='belly_pan' else [])+hinge_stack_note(file)+handed_pem_note(file,rows),PDF_DIR,folder/'step'/(file+'.step'),profile)
        index[file]=spec
        print('%-26s %-10s x%-2d %4.1f mm  %s' % (file, p.proc, spec['qty'], spec['t'], spec['features']))
    for name in sorted({p.file for p in parts if p.proc=='PRINT'}):
        group=[p for p in parts if p.file==name and p.proc=='PRINT']
        component_drawing(name,group[0],len(group),0,[],NOTES.get(name,[]),PDF_DIR,Path(ROOT)/'cad/step'/(name+'.step'))
    from cad8_public import parts as public_parts
    tray=public_parts()['tray']
    import cadquery as cq
    from types import SimpleNamespace
    target=Path(ROOT)/'cad/step/public_pack_tray.step'
    cq.exporters.export(tray,str(target))
    component_drawing('public_pack_tray',SimpleNamespace(proc='PRINT',mat='PA12'),1,0,[],[],PDF_DIR,target)
    json.dump(index, open(os.path.join(ROOT, 'out', 'drawings8.json'), 'w'), indent=1); print('drawings: %d PDFs in %s' % (len(index), os.path.abspath(PDF_DIR)))


if __name__ == '__main__': main()
