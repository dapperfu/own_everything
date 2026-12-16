"""rules_check.py — does the V8 CAD follow the rules at the top of docs/RULES.md? Run it before any stress run.

  1 process     every made part is cut flat, cut and bent, or 3D-printed. Printed parts must say in their name that they carry no riding load (or be a cord guide, pressed onto metal by
                the cords). Milled or turned parts fail unless the owner approved them (APPROVED, empty). A part labelled flat must be flat
  2 screws only no dowels, no press fits (nuts the shop presses in are fine), no reamed or tight-fit holes in made parts, no glue
  3 threads     only through a plate's faces, square to them, in plates of at least 50 x 50 mm; never in an edge
  4 one shop    every made part's material and thickness is one PCBWay offers (its pages, 30 Nov 2026)
  5 look        seen from above, every rail's end is at least MARGIN inside the deck's outline (its R60 corners too), and front and rear match
  6 nuts        (4 Dec) every nut on a screw of the screw table holds that screw's highest force with 10 % to spare: a nylon lock nut (DIN 985 = ISO 10511) or a thin nut is a LOW nut
                (380 MPa on the stress area for class 8 = ISO 04, 500 for class 10 = ISO 05), a full nut 800 (class 8) or 1040 (class 10); the class is read from its order line's title
It cannot judge price, strength, or how easy the build is. Writes ../out/rules.json. Exit code 1 if anything fails."""
import sys, os, re, json, math
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'model'))
import cadquery as cq
import cad8, cad8_base as B

APPROVED = {}                                     # made part (its file name) -> 'date: the owner's OK and the reason'. Only the owner can add to this list
# (9 Dec) Reviewed exceptions to rule 2 (screws only). A joint listed here with a prepared justification is still a FAILURE, printed as "AWAITING THE OWNER'S APPROVAL", until the owner
# signs it off in joint_approved.json beside this file: {"<exception>": "<date>: the owner's OK"}. Only the owner can add to that file. (A file of its own, not this script: the sign-off
# changes no geometry and no hand check, so it must not change the design's fingerprint, study/design_hash.py, nor make the check round, cable and guide results stale.)
JOINT_EXCEPTIONS = {
    'bonded_bushes': dict(parts=('bush_1l', 'bush_1r', 'bush_2l', 'bush_2r'), why=(
        'the four guide bushes bonded into their laser-cut Ø24.3 holes with LOCTITE 660 + SF 7649: LC4 (every-ride stance) puts 7.25 kN on a bush, a screwed ring holds 2.8 (3 x M4) '
        'to 6.1 kN (4 x M5) by friction, so it would shift in its 0.06-0.47 mm gap on every ride: play 0.037 mm a side bonded against up to 0.27 screwed, 30 MPa spread on the hole '
        'against 98-132 MPa on one line of its edge, and fretting; a split clamp squeezes the 2 mm wall into the bar\'s 0.040-0.074 running clearance; reaming and press fits are '
        'banned. Removal: cold with a threaded-rod puller (M10, a Ø28+ tube on the web, about 10 kN); if stuck, heat the bush to about 250 °C (Henkel), the web never above 200 °C; '
        'clean with solvent and a wire brush, bond a new one the same way'))}
try: JOINT_APPROVED = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'joint_approved.json')))
except FileNotFoundError: JOINT_APPROVED = {}
# pins sold as dowels that are not used as dowels: part -> why (each must be held by its own screw, sit in no tight hole and join nothing)
MOVING_PINS = {}
CUT = {'LASER', 'LASER+BEND'}
OTHER_OK = {None, 'BUY', 'REUSE', 'HARNESS'}
STOCK = {'al6061': ((3, 4, 5, 6, 8, 10), 0.0), 'al5052': ((1, 1.5, 2, 3, 4, 5, 6), 6.0), 'st235': ((1, 1.5, 2, 3, 4, 5, 6, 8, 10), 6.0), 'pmma': ((1.5, 2, 3, 5), 0.0), 'ss304': ((1, 1.5, 2, 3), 3.0)}      # thicknesses; thickest bend
PRINT_OK = re.compile(r'[Nn]o riding load|Cord guide|carr(y|ies) no')
FILL, MARGIN, MATCH = 0.955, 5.0, 0.5


def flatness(sh):
    best = max((f for f in sh.Faces() if f.geomType() == 'PLANE'), key=lambda f: f.Area()); n = best.normalAt()
    v = [q.X * n.x + q.Y * n.y + q.Z * n.z for q in sh.Vertices()]; t = max(v) - min(v); csk = 0.0
    at = lambda c: c.x * n.x + c.y * n.y + c.z * n.z; own = at(best.Center())
    for f in sh.Faces():                                    # what its countersinks take away counts as there (a flat part may have them); one in the measured face also makes that face smaller
        e = sorted({(round(q.radius(), 4), round(at(q.arcCenter()), 3)) for q in f.Edges() if q.geomType() == 'CIRCLE'}) if f.geomType() == 'CONE' else []
        if len(e) == 2: r, R = e[0][0], e[1][0]; csk += math.pi / 3 * (R - r) * (R * R + R * r + r * r) - math.pi * r * r * (R - r) - (math.pi * (R * R - r * r) * t if abs(e[1][1] - own) < 0.01 else 0.0)
    return t, (sh.Volume() + csk) / (best.Area() * t)


def unfolded(sh):
    """a sheet with one bend, laid flat: (its width along the bend, both flanges' lengths together, outside sizes)"""
    fs = sorted((f for f in sh.Faces() if f.geomType() == 'PLANE'), key=lambda f: -f.Area()); nv = lambda f: np.array([f.normalAt().x, f.normalAt().y, f.normalAt().z])
    f1 = fs[0]; f2 = next(f for f in fs if abs(nv(f) @ nv(f1)) < 0.95); a = np.cross(nv(f1), nv(f2)); a /= np.linalg.norm(a); pts = lambda q: np.array([v.toTuple() for v in q.Vertices()])
    return float(np.ptp(pts(sh) @ a)), float(sum(np.ptp(pts(f) @ np.cross(a, nv(f))) for f in (f1, f2)))


def x_span(sh, z):
    r = sh.intersect(cq.Workplane('XY').box(4000, 600, 0.02).translate((600, 100, z)).val()); bb = r.BoundingBox()
    return bb.xmin, bb.xmax


def main():
    parts = cad8.build(); by = {p.id: p for p in parts}; out = dict(process=[], joints=[], threads=[], stock=[], look=[], nuts=[]); seen = set()
    for p in parts:
        key = p.file or p.id; made = p.proc not in OTHER_OK
        if made and key not in seen:
            seen.add(key)
            if p.proc == 'PRINT':
                if not PRINT_OK.search(p.name): out['process'].append('%s: a printed part whose name does not say it carries no riding load' % key)
            elif p.proc not in CUT and key not in APPROVED: out['process'].append('%s: %s' % (key, p.proc))
            elif p.proc == 'LASER':
                t, fill = flatness(p.shape)
                if fill < FILL or fill > 1.03: out['process'].append('%s: labelled flat, but fills only %.3f of outline x thickness' % (key, fill))
                if p.mat not in STOCK or not any(abs(t - s) < 0.01 for s in STOCK[p.mat][0]): out['stock'].append('%s: %s %.2f mm' % (key, p.mat, t))
            if p.proc == 'LASER+BEND':
                m = re.search(r'\((\d+(?:\.\d+)?) mm', p.name); t = float(m.group(1)) if m else 0.0
                if p.mat not in STOCK or t > STOCK[p.mat][1] or not any(abs(t - s) < 0.01 for s in STOCK[p.mat][0]): out['stock'].append('%s: %s %.2f mm, bent' % (key, p.mat, t))
        if made and re.search(r'\b(H7|H8|P7|N7|K7)\b|[Rr]eamed', p.name): out['joints'].append('%s: tight-fit hole' % key)
        if re.search(r'[Dd]owel', p.name) and p.id not in MOVING_PINS: out['joints'].append('%s: dowel' % p.id)
        if re.search(r'\bpressed\b', p.name) and not re.search(r'pressed[ -]in( by the shop|\s+nuts)|pressed-in nuts', p.name): out['joints'].append('%s: press fit' % p.id)
        if re.search(r'\b(glue|epoxy|bonded|retaining compound)\b', p.name, re.I):
            ex_ = next((k for k, e in JOINT_EXCEPTIONS.items() if p.id in e['parts']), None)
            if ex_ is None: out['joints'].append('%s: glue' % p.id)
            elif ex_ not in JOINT_APPROVED: out['joints'].append("AWAITING THE OWNER'S APPROVAL: %s (%s): glue" % (ex_, p.id))
    for h in B.HOLES:
        a = np.array(h['a'], float)
        for pid, role in h['parts'].items():
            if not role.startswith('tap'): continue
            try: q = B.plate_by(pid)
            except KeyError:                                   # a bent sheet (one bend): threads are fine in its flat part, in 3 mm or more, if it is big enough before bending
                q = by[pid]; m = re.search(r'\((\d+(?:\.\d+)?) mm', q.name); t = float(m.group(1)) if m else 0.0; wd, ln = unfolded(q.shape)
                if q.proc != 'LASER+BEND' or (q.bend or {}).get('n') != 1: out['threads'].append('%s in %s, which is not a flat plate or a sheet with one bend' % (h['fid'], pid))
                elif t < 3.0: out['threads'].append('%s: threads in a %.1f mm sheet (3 or more)' % (pid, t))
                elif min(wd, ln) < 50.0: out['threads'].append('%s: threads in a part of %.0f x %.0f mm before bending (PCBWay: at least 50 x 50)' % (pid, wd, ln))
                elif not any(abs(abs(a @ np.array([f.normalAt().x, f.normalAt().y, f.normalAt().z])) - 1) < 1e-4 for f in q.shape.Faces() if f.geomType() == 'PLANE' and f.Area() > 400.0): out['threads'].append('%s in %s: not square to its faces' % (h['fid'], pid))
                continue
            if abs(abs(a @ q.ew) - 1) > 1e-4: out['threads'].append('%s in %s: not square to its faces' % (h['fid'], pid))
            x0, y0, x1, y1 = q.flat().bounds
            if min(x1 - x0, y1 - y0) < 50.0 - 1e-6: out['threads'].append('%s: threads in a %.0f x %.0f mm part (PCBWay: at least 50 x 50)' % (pid, x1 - x0, y1 - y0))
    for q in B.PLATES:                                      # every tapped hole drawn in a plate, whoever uses it
        if any(k.startswith('tap') for *_, k in q.holes):
            x0, y0, x1, y1 = q.flat().bounds
            if min(x1 - x0, y1 - y0) < 50.0 - 1e-6: out['threads'].append('%s: threads in a %.1f x %.1f mm part' % (q.id, x1 - x0, y1 - y0))
    out['threads'] = sorted(set(out['threads']))
    ends = {}
    for side, s in (('l', -1.0), ('r', 1.0)):
        for half, rail, deck in (('rear', 'rail_r' + side, 'deck_r'), ('front', 'rail_f' + side, 'deck_f')):
            for z in (88.1, 93.0, 97.9):
                r, d = x_span(by[rail].shape, s * z), x_span(by[deck].shape, s * z); ends[(half, side, z)] = (r[0] - d[0]) if half == 'rear' else (d[1] - r[1])
    for (half, side, z), e in ends.items():
        if e < MARGIN: out['look'].append('%s rail %s, z %.1f: %.1f mm inside the deck outline (needs %.0f)' % (half, side, z, e, MARGIN))
    for side in 'lr':
        for z in (88.1, 93.0, 97.9):
            a, b = ends[('rear', side, z)], ends[('front', side, z)]
            if abs(a - b) > MATCH: out['look'].append('rails %s, z %.1f: rear end %.1f mm inside, front end %.1f' % (side, z, a, b))
    import screws8 as S8
    ex = json.load(open(os.path.join(os.path.dirname(os.path.abspath(cad8.__file__)), 'sourcing_exact.json')))['lines']; T8 = {s.key: s for s in S8.SCREWS}; sk_of = {h['fid']: h.get('sk') for h in B.HOLES}
    cls_of = lambda kind, d: 10 if re.search(r'(STAHL|G\u00fcte|Gute|FKL\.?)\s*10\b', (ex.get('%s M%d' % (kind, d)) or {}).get('title', '')) else 8
    nut_use = []
    for p in parts:
        kind = (p.proto or '').split('_M')[0]
        if kind not in ('nyloc', 'tnut', 'hnut', 'fnut'): continue
        d = int(p.proto.split('_M')[1]); sks = [sk_of[a] for a in p.allow if sk_of.get(a) in T8]
        if not sks: continue
        s8 = T8[sks[0]]; c = cls_of(kind, d); thin = kind in ('nyloc', 'tnut'); proof = ((500.0 if c == 10 else 380.0) if thin else (1040.0 if c == 10 else 800.0)) * S8.AS[d]
        nut_use.append((s8.hi / proof, p.id, s8.key))
        if s8.hi > 0.9 * proof: out['nuts'].append('%s on %s (M%d): highest force %.1f kN, but %s of class %d holds %.1f kN (90 %%: %.1f)' % (p.id, s8.key, d, s8.hi / 1e3, 'a low lock nut' if thin else 'a full nut', c, proof / 1e3, 0.9 * proof / 1e3))
    out['nuts'] = sorted(set(out['nuts']))
    names = dict(process='1 process', joints='2 screws only', threads='3 threads', stock='4 one shop: material and thickness', look='5 look', nuts='6 nuts hold their screws'); n = 0
    for k, nm in names.items():
        print('== %s: %s' % (nm, 'OK' if not out[k] else '%d problems' % len(out[k]))); n += len(out[k])
        for w in out[k]: print('     ' + w)
    for k, why in MOVING_PINS.items(): print('   not a joint: %s (%s)' % (k, why))
    for k, e in JOINT_EXCEPTIONS.items():
        print(('   approved joint exception %s: %s (%s)' % (k, JOINT_APPROVED[k], ', '.join(e['parts']))) if k in JOINT_APPROVED else ("   AWAITING THE OWNER'S APPROVAL: %s: %s" % (k, e['why'])))
    print('   rails end %.1f mm or more inside the deck outline; front and rear match within %.2f mm' % (min(ends.values()), max(abs(ends[('rear', s_, z)] - ends[('front', s_, z)]) for s_ in 'lr' for z in (88.1, 93.0, 97.9))))
    made = sorted({(p.proc, p.file) for p in parts if p.proc in ('LASER', 'LASER+BEND', 'PRINT')})
    print('   different made parts: %d cut flat, %d cut and bent, %d printed' % tuple(sum(1 for q in made if q[0] == k) for k in ('LASER', 'LASER+BEND', 'PRINT')))
    json.dump(dict(fails=n, approved=APPROVED, joints_approved=JOINT_APPROVED, joints_awaiting=sorted(k for k in JOINT_EXCEPTIONS if k not in JOINT_APPROVED), **out), open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'out', 'rules.json'), 'w'), indent=1)
    if nut_use: print('   nuts on screw-table screws: %d; the most loaded uses %.0f %% of its proof load (%s on %s)' % (len(nut_use), 100 * max(nut_use)[0], max(nut_use)[1], max(nut_use)[2]))
    print('RULES: %s' % ('%d things break them' % n if n else 'nothing measured breaks them')); return 1 if n else 0


if __name__ == '__main__':
    sys.exit(main())
