"""dxf_check.py — every flat part's DXF (the file that is cut) against its own CAD outline and its drawing (cad/pdf, and cad/plain for the optional plates).
A DXF must be the same picture as the drawing's view: in the same place (0,0 at the lower left), with the same holes, not turned and never mirrored (a mirrored one could put countersinks
on the wrong face). The sheet must give the DXF's size and name it. Its STEP (what PCBWay prices and follows first) must be one solid in millimetres, lie flat at 0,0,0 (z = 0 to its thickness), have
the DXF's outline and holes, and its countersinks on the faces the drawing says.
(9 Dec) Also every round hole, thread and countersink, one by one, in all three: the CAD plate (its holes and seats, in the drawing's frame), the STEP (its full round bores, their
diameters and centres; each cone's rim: diameter, centre and face) and the drawing's hole table (each row's X, Y, diameter, thread, countersink size and face). Until 8 Dec it compared
outlines and counted countersinks, and missed a Ø15.0 seat in the STEP that the drawing called Ø17.9.
Writes ../out/dxf_check.json. Run after export8.py, drawings8.py and plain_plates.py:   python study/dxf_check.py"""
import os, sys, json, math, re, subprocess
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..'); sys.path.insert(0, os.path.join(ROOT, 'model')); sys.path.insert(0, HERE)
import numpy as np, ezdxf
from ezdxf import path as dpath
from shapely.geometry import Polygon
from shapely.ops import polygonize, unary_union
from shapely.geometry import LineString
from shapely import affinity
from design_hash import design_hash


def dxf_poly(f):
    """the DXF's closed outline with its holes"""
    segs = []
    for e in ezdxf.readfile(f).modelspace():
        pts = [(p.x, p.y) for p in dpath.make_path(e).flattening(0.01)]
        segs.append(LineString([(round(x, 4), round(y, 4)) for x, y in pts]))
    ps = sorted(polygonize(unary_union(segs)), key=lambda q: -Polygon(q.exterior).area); big = Polygon(ps[0].exterior)
    inner = [Polygon(q.exterior) for q in ps[1:] if big.contains(q.representative_point())]
    return big.difference(unary_union(inner)) if inner else big


def frame_tr(q):
    """the plate's (u, v) -> the drawing's (x, y) (drawings8.flat_sheet): the long side across, 0,0 at the lower left"""
    x0, y0, x1, y1 = q.flat().bounds; flip = (y1 - y0) > (x1 - x0)
    return (lambda u, v: (v - y0, x1 - u)) if flip else (lambda u, v: (u - x0, v - y0))


def view(q):
    """the plate as its drawing shows it (drawings8.flat_sheet): the long side across, with its holes cut out"""
    g = q.flat(holes=True); tr = frame_tr(q)
    import shapely
    gg = shapely.transform(g, lambda c: np.column_stack(tr(c[:, 0], c[:, 1])))
    return gg


def cad_features(q):
    """every round hole of the plate in the drawing's frame: (x, y, diameter, kind, seat) with kind 'thread M6', 'hole' or 'countersink'; seat (diameter at the face, front?) or None"""
    from cad8_base import csk_diameter
    tr = frame_tr(q); seats = {(round(c_[0], 3), round(c_[1], 3)): (csk_diameter(c_[2], c_[4] if len(c_) > 4 else None), bool(c_[3])) for c_ in q.csks}
    out = []
    try:
        from drawings8 import flat_pems, pem_label          # (10 Dec) the pressed-in nuts, found by the nuts themselves, and the exact row text they get
        pems = flat_pems(q)
    except RuntimeError as e:
        pems = {}; out.append((0.0, 0.0, 0.0, 'pressed-in nut: %s' % e, None))
    for u, v, d, k in q.holes:
        x, y = tr(u, v); seat = seats.get((round(u, 3), round(v, 3)))
        m = re.match(r'tap(\d+)$', k); pm = pems.get((round(u, 3), round(v, 3)))
        out.append((float(x), float(y), float(d), 'thread M%s' % m.group(1) if m else 'countersink' if seat else ('pem: ' + pem_label(pm[0], pm[1])) if pm else 'hole', seat))
    if len(seats) != sum(1 for f_ in out if f_[4]): out.append((0.0, 0.0, 0.0, 'countersink without its hole', None))
    # (9 Dec) round holes that are part of the cut outline itself (e.g. the carriage webs' Ø24.3 bush holes, a ring's middle): their STEP bore is checked here, their size and place by the DXF
    #    comparison (holes_bad); the drawing shows them in its cut profile and need not list them in its table
    for r in q.flat().interiors:
        c = np.array(r.coords)[:-1]; m_ = c.mean(axis=0); rr = np.hypot(*(c - m_).T)
        if len(c) >= 24 and rr.min() > 0.999 * rr.max():
            x, y = tr(float(m_[0]), float(m_[1])); out.append((float(x), float(y), round(2 * float(rr.max()), 3), 'outline hole', None))
    return out


def step_features(so, t):
    """the STEP's full round bores (x, y, diameter) and countersink rims (x, y, diameter, on the front face): from its cylinder and cone faces"""
    from OCP.BRepAdaptor import BRepAdaptor_Surface, BRepAdaptor_Curve
    import cadquery as cq
    cyl, rims = {}, set()
    for f in so.Faces():
        k = f.geomType()
        if k == 'CYLINDER':
            s_ = BRepAdaptor_Surface(f.wrapped); c = s_.Cylinder(); a = c.Axis().Direction()
            if abs(abs(a.Z()) - 1) > 1e-6: continue
            o = c.Axis().Location(); pt = s_.Value(0.5 * (s_.FirstUParameter() + s_.LastUParameter()), 0.5 * (s_.FirstVParameter() + s_.LastVParameter()))
            n = f.normalAt(cq.Vector(pt.X(), pt.Y(), pt.Z())); r = np.array([pt.X() - o.X(), pt.Y() - o.Y()])
            if n.x * r[0] + n.y * r[1] >= 0: continue                                           # an outside arc of the outline, not a hole
            key = (round(o.X(), 3), round(o.Y(), 3), round(2 * c.Radius(), 3)); cyl[key] = cyl.get(key, 0.0) + abs(s_.LastUParameter() - s_.FirstUParameter())
        elif k == 'CONE':
            for e in f.Edges():
                if e.geomType() != 'CIRCLE': continue
                ci = BRepAdaptor_Curve(e.wrapped).Circle(); c0 = ci.Location()
                if abs(c0.Z()) < 0.01 or abs(c0.Z() - t) < 0.01: rims.add((round(c0.X(), 3), round(c0.Y(), 3), round(2 * ci.Radius(), 3), abs(c0.Z() - t) < 0.01))
    bores = [(x, y, d) for (x, y, d), ang in cyl.items() if ang > 2 * math.pi - 0.05]
    return bores, sorted(rims)


def features_bad(feats, bores, rims, rows):
    """each CAD hole against the STEP's bore and rim and the drawing's row at its place: what differs, as a list"""
    why = []; bores, rims = list(bores), list(rims)
    rows = None if rows is None else [r for r in rows if re.match(r'(Ø[\d.]+|M\d+)\b', r[2])]          # (None: no table; slots and other cut-outs are the DXF's: only round holes and threads)
    near = lambda a, x, y, tol: next((r for r in a if math.hypot(r[0] - x, r[1] - y) < tol), None)
    for x, y, d, kind, seat in feats:
        b = near(bores, x, y, 0.03)
        if b is None or abs(b[2] - d) > 0.011: why.append('STEP: no Ø%g bore at %.2f, %.2f%s' % (d, x, y, '' if b is None else ' (Ø%g there)' % b[2]))
        else: bores.remove(b)
        if seat:
            r_ = near(rims, x, y, 0.03)
            if r_ is None or abs(r_[2] - seat[0]) > 0.011 or r_[3] != seat[1]: why.append('STEP: no Ø%g countersink on the %s face at %.2f, %.2f%s' % (seat[0], 'front' if seat[1] else 'back', x, y,
                                                                                    '' if r_ is None else ' (Ø%g on the %s face there)' % (r_[2], 'front' if r_[3] else 'back')))
            else: rims.remove(r_)
        if rows is None: continue
        w = near(rows, x, y, 0.06)
        if w is None and kind == 'outline hole': continue
        if w is None: why.append('drawing: no row at %.2f, %.2f for the Ø%g %s' % (x, y, d, kind)); continue
        rows.remove(w); op = w[2]
        if kind.startswith('pem: '):          # (10 Dec) a pressed-in nut: the row must say exactly its hole, its PEM code and the face its body stands on
            if op != kind[5:]: why.append('drawing: row at %.1f, %.1f says "%s", the CAD has "%s"' % (x, y, op, kind[5:]))
            continue
        if kind.startswith('thread'):
            if not re.search(r'\b%s thread' % kind.split()[1], op) or not re.search(r'tap drill Ø%g\b' % round(d, 2), op): why.append('drawing: row at %.1f, %.1f says "%s", the CAD has a %s (tap drill Ø%g)' % (x, y, op, kind, d))
        elif not re.match(r'Ø%g\b' % round(d, 2), op): why.append('drawing: row at %.1f, %.1f says "%s", the CAD has Ø%g' % (x, y, op, d))
        if seat:
            m = re.search(r'countersink Ø([\d.]+).*?on the (front|back) face', op, re.I)
            if not m or abs(float(m.group(1)) - seat[0]) > 0.011 or (m.group(2).lower() == 'front') != seat[1]:
                why.append('drawing: row at %.1f, %.1f says "%s", the CAD has a Ø%g countersink on the %s face' % (x, y, op, seat[0], 'front' if seat[1] else 'back'))
        elif 'countersink' in op: why.append('drawing: row at %.1f, %.1f has a countersink the CAD has not' % (x, y))
    why += ['STEP: a bore the CAD has not: Ø%g at %.2f, %.2f' % (d, x, y) for x, y, d in bores]
    why += ['STEP: a countersink the CAD has not: Ø%g at %.2f, %.2f' % (d, x, y) for x, y, d, _ in rims]
    if rows: why += ['drawing: a row the CAD has not: %s at %.1f, %.1f' % (op, x, y) for x, y, op in rows]
    return why


def table_rows(pdf):
    """the drawing's hole table: (X, Y, what it says) for each row, or None if it has none"""
    tx = subprocess.run(['pdftotext', '-layout', pdf, '-'], capture_output=True, text=True, check=True).stdout
    heads = [h for h in ('HOLE TABLE', 'FEATURE LOCATIONS', 'FEATURE TABLE') if h in tx]
    if not heads: return None
    out = []
    for h in heads:
        for blk in tx.split(h)[1:]:
            for ln in blk.splitlines()[1:]:
                ln_ = re.sub(r'^\s*[A-F](?=\s{2,})', '', ln) + '  '          # (the sheet's zone letter at the left border)
                m = re.match(r'^\s*[A-Z]\d+\s+(-?[\d.]+)\s+(-?[\d.]+)\s+(\S.*?)\s{2,}', ln_) or re.match(r'^\s*\d+\s+[A-Z]\s+(-?[\d.]+)\s+(-?[\d.]+)\s+(\S.*?)\s{2,}', ln_)
                if m: out.append((float(m.group(1)), float(m.group(2)), m.group(3).strip()))
                elif out and re.match(r'^\s*(Use the|PROJECT|MATERIAL)', ln): break
    return out


def sheet_bad(f, pdf, p, t):
    """what is wrong with the sheet's size line, or ''"""
    tx = subprocess.run(['pdftotext', '-layout', pdf, '-'], capture_output=True, text=True, check=True).stdout
    # (9 Dec) the size line, or the title block's SIZE X × Y × Z · mm field with its value on the line beneath
    m = (re.search(r'Size[^:\n]*: ([\d.]+) × ([\d.]+) × ([\d.]+)', tx) or
         re.search(r'SIZE X × Y × Z · mm[^\n]*\n[^\n]*?(\d[\d.]*) × (\d[\d.]*) × (\d[\d.]*)', tx))
    if not m or f+'.dxf' not in tx: return 'the sheet has no size or does not name its DXF'
    # Match the exact neutral files a shop receives inside a new-format drawing.
    if 'THIRD-ANGLE PROJECTION' in tx or re.search(r'PROJECTION[^\n]*\n\s*Third angle', tx):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        pdfpath=Path(pdf);plain=pdfpath.parent.name=='plain'
        with TemporaryDirectory() as tmp:
            for ext in ('dxf','step'):
                name=f+'.'+ext;attached=Path(tmp)/name
                master=(pdfpath.parent if plain else pdfpath.parent.parent/ext)/name
                proc=subprocess.run(['pdfdetach','-savefile',name,'-o',attached,pdf],capture_output=True)
                if proc.returncode or attached.read_bytes()!=master.read_bytes():return 'the embedded '+name+' differs from the order file'
    got, want = [float(k) for k in m.groups()], [p.bounds[2] - p.bounds[0], p.bounds[3] - p.bounds[1], t]
    return '' if all(abs(a - b) <= 0.11 for a, b in zip(got, want)) else 'the sheet says %s, the DXF is %s' % (got, [round(k, 1) for k in want])


def off(a, b):
    """how much two shapes differ (mm2), both moved to their own centre"""
    a, b = (affinity.translate(s, -s.centroid.x, -s.centroid.y) for s in (a, b)); return a.symmetric_difference(b).area


def holes_bad(v, p):
    """every cut-out of the CAD against the DXF's nearest one: its centre within 0.03 mm and its area within 1 % (+ 0.1 mm2), each used once"""
    A, Bq, why = [Polygon(r) for r in v.interiors], [Polygon(r) for r in p.interiors], []
    if len(A) != len(Bq): return ['%d holes in the DXF, %d in the CAD' % (len(Bq), len(A))]
    for h in A:
        if not Bq: break
        k = min(range(len(Bq)), key=lambda i: h.centroid.distance(Bq[i].centroid)); g = Bq.pop(k); d = h.centroid.distance(g.centroid)
        if d > 0.03 or abs(h.area - g.area) > 0.01 * h.area + 0.1: why.append('hole at %.1f, %.1f: %.2f mm off, %.1f mm² instead of %.1f' % (h.centroid.x, h.centroid.y, d, g.area, h.area))
    return why


def compare(v, p):
    """(difference in mm2, allowed, what is wrong): the DXF has to lie exactly on the drawing's view"""
    tol = 0.01 * v.length + 0.5; same = v.symmetric_difference(p).area                          # (0.01 mm all along the edges: arcs are drawn as short lines here)
    return same, tol, ([] if same < tol else ['not the same picture: %.1f mm² differ (allowed %.1f)' % (same, tol)]) + holes_bad(v, p)[:3]


def step_bad(f, q, p, t):
    """what is wrong with the part's STEP, as a list"""
    import cadquery as cq, export8 as X
    if not os.path.exists(f): return ['no STEP']
    so = cq.importers.importStep(f).solids().vals(); why = []
    if len(so) != 1 or not so[0].isValid() or 'SI_UNIT(.MILLI.,.METRE.)' not in open(f, errors='ignore').read(): return ['its STEP is not one valid solid in millimetres']
    b = so[0].BoundingBox(); got = (b.xmin, b.xmax, b.ymin, b.ymax, b.zmin, b.zmax); want = (p.bounds[0], p.bounds[2], p.bounds[1], p.bounds[3], 0.0, t)
    if any(abs(a - c) > 0.03 for a, c in zip(got, want)): why.append('its STEP lies at %s, not %s' % ([round(v, 2) for v in got], [round(v, 2) for v in want]))
    s, _ = X.flat_section(so[0], ((0, 0, 0), (1, 0, 0), (0, 0, 1))); fs = s.vals(); A = sum(k.Area() for k in fs); c = np.sum([k.Area() * np.array(k.Center().toTuple()[:2]) for k in fs], axis=0) / A
    if abs(A - p.area) > 0.002 * p.area + 1.0 or np.hypot(*(c - np.array([p.centroid.x, p.centroid.y]))) > 0.03: why.append('its STEP is not the shape of its DXF (%.1f against %.1f mm², middle at %.2f, %.2f against %.2f, %.2f)' % (A, p.area, *c, p.centroid.x, p.centroid.y))
    bores, rims = step_features(so[0], t); pdf = os.path.join(os.path.dirname(os.path.dirname(f)), 'plain' if os.path.basename(os.path.dirname(f)) == 'plain' else 'pdf', os.path.basename(f)[:-5] + '.pdf')
    rows = table_rows(pdf) if os.path.exists(pdf) else None
    why += features_bad(cad_features(q), bores, rims, rows)
    if rows is None and q.holes: why.append('its drawing has no hole table')
    return why


def best_turn(a, b):
    """(smallest difference, degrees) over turning b: first every degree, then finer"""
    t = min(range(0, 360), key=lambda d: off(a, affinity.rotate(b, d, origin='centroid'))); r = min(np.arange(t - 1.0, t + 1.01, 0.1), key=lambda d: off(a, affinity.rotate(b, d, origin='centroid')))
    r = min(np.arange(r - 0.1, r + 0.101, 0.01), key=lambda d: off(a, affinity.rotate(b, d, origin='centroid'))); return off(a, affinity.rotate(b, r, origin='centroid')), float(r)


def main():
    import cad8, cad8_base as B
    import cad8_rear as RE
    cad8.build(); rep, bad = {}, 0
    if RE.KIND == 'plain': D, folder = {f: dict(d, proc='LASER', id=d['instead_of']) for f, d in json.load(open(os.path.join(ROOT, 'out', 'plain_plates.json')))['plates'].items()}, ('plain', 'plain')
    else: D, folder = json.load(open(os.path.join(ROOT, 'out', 'drawings8.json'))), ('dxf', 'pdf')
    for f, d in sorted(D.items()):
        if 'BEND' in d['proc']: continue
        q = next((x for x in B.PLATES if x.file == d.get('file', d.get('id', f))), None)          # (V9 final: an optional part may have its own CAD file, e.g. cross_plate_long_full)
        if q is None: rep[f] = dict(ok=False, why='no plate with this file name'); bad += 1; print('%-24s no plate with this file name' % f); continue
        v, p = view(q), dxf_poly(os.path.join(ROOT, 'cad', folder[0], f + '.dxf')); same, tol, why = compare(v, p)
        if same >= tol:
            v_, p_ = Polygon(v.exterior), Polygon(p.exterior); a, b = best_turn(v_, p_), best_turn(v_, affinity.scale(p_, -1.0, 1.0)); why.append('best turned by %.1f° (%.1f mm²), or mirrored (%.1f mm²)' % (a[1], a[0], b[0]))
        why += step_bad(os.path.join(ROOT, 'cad', 'plain' if folder[0] == 'plain' else 'step', f + '.step'), q, p, d['t'])
        s_ = sheet_bad(f, os.path.join(ROOT, 'cad', folder[1], f + '.pdf'), p, d['t'])
        if s_: why.append(s_)
        rep[f] = dict(differs_mm2=round(same, 2), allowed=round(tol, 2), holes=len(p.interiors), countersinks=len(q.csks), ok=not why, why='; '.join(why)); bad += bool(why)
        if why: print('%-24s %s%s' % (f, '; '.join(why), '; HAS COUNTERSINKS' if q.csks else ''))
    json.dump(dict(design=design_hash(), parts=rep, bad=bad), open(os.path.join(ROOT, 'out', 'dxf_check%s.json' % ('_plain' if RE.KIND == 'plain' else '')), 'w'), indent=1)
    print('DXF AND STEP CHECK (%s plates): %d flat parts, %d wrong, worst difference %.2f mm²' % (RE.KIND, len(rep), bad, max(r.get('differs_mm2', 0) for r in rep.values()))); sys.exit(1 if bad else 0)


if __name__ == '__main__': main()
