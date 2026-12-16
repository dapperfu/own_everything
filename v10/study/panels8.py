"""panels8.py — PCBWay's minimum charge (USD 12.45 a part kind on the 5 Dec pre-quote): the small FLAT parts of one material and thickness cut from ONE pre-nested
DXF, a panel, instead of one file each. Nothing about a part changes: its exact outline and holes (the same lines and arcs), only turned by 0 or 90 degrees, never mirrored.

PCBWay's own rules (read live on 6 Dec 2026):
  rapid-prototyping/Sheet-metal/sheet-cutting.html, "Multi-Part Ordering & Pre-Nesting": pre-nested layouts are permitted only when all parts share the same material and
    thickness and the file is a 2D vector file (.dxf, .dwg); pre-nested 3D files are not accepted; bending, tapping or hardware-inserted parts must be uploaded as
    individual single-part files. "No Common-Line Nesting": do not share a cutting line between adjacent parts.
  rapid-prototyping/Sheet-metal/Laser-Cutting.html: keep sufficient spacing between adjacent parts (kerf, heat, tolerances).
  Neither asks for micro-tabs or a frame, so there are none: every part stays its own closed outline (no tab stubs to file off, nothing shared).
  A panel takes only flat parts with plain cut holes: no threads, no pressed-in nuts, and no countersinks (a second operation a 2D file cannot carry: such a part keeps its
  own file and drawing). Gap between parts: the thickness, at least 5 mm. Copies are drawn as often as one board needs them (the layout as cut); order 1 panel per board.

Price (USD), PCBWay's automatic pre-quote fitted on out/quotes/pcbway_2026-12-05.json, with each part's volume from its own DXF:
  one piece:          max(12.45, r1 * V)        r1 from the single plates above the minimum (carriage front plate, rails, side plates): their price is their volume
  n small pieces:     n * (a(n) + b * V)        a(2), a(3), a(4) and b from the 2-4 piece lines below 12.45 a piece; a(n) = a(2) * (n / 2)^-beta for other n
  panel, estimate:    one piece of the panel's volume (the logic the pre-quote applies to every single solid)
  panel, high:        every piece still charged its piece fee, as one line of all the panel's pieces (if the engineer prices the nest piece by piece)
  steel (6 Dec):      zinc-plated mild steel has its own line: one piece = c0 + k * V (c0 about 14.94: the plating's minimum), from the single flat steel quotes; 2 pieces a2 + k * V each.
                      Every flat plain steel part is ruled by that minimum, so all of them may go on a panel of their thickness
  changed parts:      a part whose thickness or count changed since the quote (6 Dec: the side plates 2 -> 1 mm, the yoke 8 mm -> two 4 mm halves) is priced by these lines, not by its old quote
Writes ../cad/panels/PANEL_<material>_<t>mm.dxf (+ .svg: where each part is, with its name) and ../out/panels8.json. Exit 1 if a panel fails its read-back.
Run after export8.py:   python study/panels8.py"""
import os, sys, json, math
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..'); sys.path.insert(0, HERE)
import numpy as np, ezdxf
from ezdxf import path as dpath
from shapely.geometry import Polygon, LineString
from shapely.ops import polygonize, unary_union
from shapely import affinity
from design_hash import design_hash

QUOTE = os.path.join(ROOT, 'out', 'quotes', 'pcbway_2026-12-05.json'); MIN = 12.45; EUR = 0.92          # USD -> EUR as in out/quotes/summary.txt
OUT = os.path.join(ROOT, 'cad', 'panels'); MATN = {'al6061': '6061', 'al5052': '5052', 'st235': 'steel'}
RULES = {'pre_nesting': 'https://www.pcbway.com/rapid-prototyping/Sheet-metal/sheet-cutting.html', 'spacing': 'https://www.pcbway.com/rapid-prototyping/Sheet-metal/Laser-Cutting.html', 'read': '2026-12-06',
         'text': 'Pre-nested layouts are permitted only when all parts share the same material and thickness and the file is a 2D vector format (.dxf, .dwg); pre-nested 3D formats are not accepted; '
                 'bending, tapping, or hardware-inserted parts must be uploaded as individual single-part files; do not share a cutting line between adjacent parts; keep sufficient spacing between adjacent parts'}


def usd(s): return float(str(s).strip('$').replace(',', ''))


def segments(f):
    return [LineString([(round(p.x, 4), round(p.y, 4)) for p in dpath.make_path(e).flattening(0.01)]) for e in ezdxf.readfile(f).modelspace()]


def regions(segs):
    """every separate part in a cutting file: its outline with its holes"""
    fs = sorted((Polygon(q.exterior) for q in polygonize(unary_union(segs))), key=lambda q: -q.area); outer = []
    for q in fs:
        if not any(o.contains(q.representative_point()) for o in outer): outer.append(q)
    return [o.difference(unary_union(h)) if (h := [q for q in fs if q is not o and o.contains(q.representative_point())]) else o for o in outer]


def own_file(d):
    """why PCBWay's rules keep a part in its own file ('' = it may go on a panel)"""
    ft = d['features']
    if 'BEND' in d['proc']: return 'bent'
    if ft.get('precision_bore'): return 'precision-machined bearing bores'
    if ft.get('thread'): return 'tapped'
    if ft.get('pem') or 'pressed in' in d['name'] or 'pressed-in' in d['name']: return 'pressed-in nut'
    if ft.get('countersink'): return 'countersunk'
    if ft.get('counterbore'): return 'counterbored'
    return ''


def fit(Q, D, area):
    """PCBWay's pre-quote logic from the 5 Dec prices (flat aluminium lines; 6 Dec: and the flat steel ones). Volumes at the QUOTED thickness: a part changed since then still fits as quoted"""
    vol = {f: area[f] * float(q['thickness']) for f, q in Q.items() if f in area}
    one = [(vol[f], usd(q['usd_1_board'])) for f, q in Q.items() if f in vol and q['pieces'] == 1 and D[f]['mat'].startswith('al') and usd(q['usd_1_board']) > MIN + 0.01]
    r1 = sum(v * p for v, p in one) / sum(v * v for v, p in one)
    small = [(q['pieces'], vol[f], usd(q['usd_1_board']) / q['pieces'], f) for f, q in Q.items() if f in vol and q['pieces'] > 1 and D[f]['mat'].startswith('al') and usd(q['usd_1_board']) / q['pieces'] < MIN]
    ns = sorted({s[0] for s in small}); A = np.array([[float(s[0] == n) for n in ns] + [s[1]] for s in small]); y = np.array([s[2] for s in small])
    x = np.linalg.lstsq(A, y, rcond=None)[0]; a = dict(zip(ns, x[:-1])); b = float(x[-1])
    beta = -np.polyfit(np.log(ns), np.log([a[n] for n in ns]), 1)[0]
    res = [abs(p - (a[n] + b * v)) / p for n, v, p, _ in small] + [abs(p - r1 * v) / p for v, p in one]
    flat_st = lambda f: D[f]['mat'] == 'st235' and 'BEND' not in D[f]['proc']
    s1 = [(vol[f], usd(q['usd_1_board'])) for f, q in Q.items() if f in vol and q['pieces'] == 1 and flat_st(f)]
    c0, k = np.linalg.lstsq(np.array([[1.0, v] for v, _ in s1]), np.array([p_ for _, p_ in s1]), rcond=None)[0]
    s2 = [usd(q['usd_1_board']) / 2 - k * vol[f] for f, q in Q.items() if f in vol and q['pieces'] == 2 and flat_st(f)]
    steel = dict(c0=float(c0), k=float(k), a2=float(np.mean(s2)), lines=len(s1) + len(s2), worst_residual=max(abs(p_ - (c0 + k * v)) / p_ for v, p_ in s1))
    return dict(r1=r1, a={int(n): float(a[n]) for n in ns}, b=b, beta=float(beta), lines_fitted=len(one) + len(small), worst_residual=max(res), steel=steel)


def a_n(M, n): return M['a'][n] if n in M['a'] else M['a'][2] * (n / 2.0) ** -M['beta']


def piece_usd(M, mat, n, V):
    """(6 Dec) n pieces of one kind, V mm3 each, as their own file: the pre-quote lines"""
    if mat == 'st235': s = M['steel']; return s['c0'] + s['k'] * V if n == 1 else n * (s['a2'] * a_n(M, n) / a_n(M, 2) + s['k'] * V)
    return max(MIN, M['r1'] * V) if n == 1 else n * min(max(a_n(M, n) + M['b'] * V, 0.0), max(MIN, M['r1'] * V))


def panel_usd(M, mat, n, V):
    """(est, high) of one panel of n pieces, V mm3 in all"""
    if mat == 'st235': s = M['steel']; return s['c0'] + s['k'] * V, n * s['a2'] * a_n(M, n) / a_n(M, 2) + s['k'] * V
    return max(MIN, M['r1'] * V), max(MIN, n * a_n(M, n) + M['b'] * V)


def nest(items, gap):
    """shelf packing of the parts' boxes (long side along x), tried for many strip widths: the most compact, near-square panel"""
    best = None; items = sorted(items, key=lambda it: (-it['h'], -it['w']))
    wmax = max(it['w'] for it in items); wsum = sum(it['w'] + gap for it in items)
    for W in np.linspace(wmax, wsum, 80):
        x = y = sh = width = 0.0; place = []
        for it in items:
            if x > 0 and x + it['w'] > W + 1e-9: y += sh + gap; x = sh = 0.0
            place.append((it, x, y)); width = max(width, x + it['w']); x += it['w'] + gap; sh = max(sh, it['h'])
        H = y + sh; key = width * H * (1 + 0.15 * abs(math.log(width / H)))
        if best is None or key < best[0]: best = (key, place, width, H)
    return best[1], best[2], best[3]


def write_panel(name, place, src):
    doc = ezdxf.new('R2010'); doc.units = ezdxf.units.MM; msp = doc.modelspace(); doc.layers.add('CUT', color=7); at = {'layer': 'CUT'}
    for it, x, y in place:
        c, s = (0.0, 1.0) if it['turn'] else (1.0, 0.0); bx, by = it['b0']
        T = lambda p: (c * p[0] - s * p[1] - bx + x, s * p[0] + c * p[1] - by + y); da = 90.0 if it['turn'] else 0.0
        for e in ezdxf.readfile(src[it['f']]).modelspace():
            k = e.dxftype()
            if k == 'LINE': msp.add_line(T(e.dxf.start), T(e.dxf.end), dxfattribs=at)
            elif k == 'CIRCLE': msp.add_circle(T(e.dxf.center), e.dxf.radius, dxfattribs=at)
            elif k == 'ARC': msp.add_arc(T(e.dxf.center), e.dxf.radius, e.dxf.start_angle + da, e.dxf.end_angle + da, dxfattribs=at)
            elif k == 'LWPOLYLINE': msp.add_lwpolyline([T(p[:2]) + (p[4],) for p in e.get_points('xyseb')], format='xyb', close=e.closed, dxfattribs=at)
            else: raise SystemExit('%s: a %s in its DXF (only lines, arcs, circles and polylines are copied)' % (it['f'], k))
    doc.saveas(os.path.join(OUT, name + '.dxf'))


def write_map(name, place, W, H, title):
    """an SVG beside the DXF: each outline with its part name (the DXF itself holds only the cut lines)"""
    m = 6.0; out = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="%.1f %.1f %.1f %.1f" width="%.0fmm" height="%.0fmm" font-family="sans-serif">' % (-m, -m - 14, W + 2 * m, H + 2 * m + 14, W + 2 * m, H + 2 * m + 14),
           '<text x="0" y="-6" font-size="7">%s</text>' % title]
    for it, x, y in place:
        p = affinity.translate(it['poly'], x, y); rings = [p.exterior] + list(p.interiors)
        d = ' '.join('M ' + ' L '.join('%.2f %.2f' % (u, H - v) for u, v in r.coords) + ' Z' for r in rings)
        out.append('<path d="%s" fill="#dde3ea" fill-rule="evenodd" stroke="#000" stroke-width="0.3"/>' % d)
        q = p.representative_point(); out.append('<text x="%.1f" y="%.1f" font-size="%.1f" text-anchor="middle">%s</text>' % (q.x, H - q.y, max(2.5, min(5.0, it['w'] / max(8, len(it['f'])) * 1.6)), it['f']))
    open(os.path.join(OUT, name + '.svg'), 'w').write('\n'.join(out + ['</svg>']))


def main():
    from drawings8 import drawing_parts, sheet_specifications
    D = {file: spec for file, _, _, spec in sheet_specifications(drawing_parts())}
    Q = json.load(open(QUOTE))['parts']; os.makedirs(OUT, exist_ok=True)
    src = {f: os.path.join(ROOT, 'cad', 'dxf', f + '.dxf') for f, d in D.items() if d['proc'] == 'LASER'}
    poly = {f: regions(segments(p))[0] for f, p in src.items()}; vol = {f: poly[f].area * D[f]['t'] for f in poly}
    from pathlib import Path
    from quote_scope import compare, fabrication_scope, read_reference
    reference = read_reference(Path(QUOTE).with_name('pcbway_2026-12-05_geometry.json'), QUOTE)
    historical = {name: {'mat': row['scope']['material'], 'proc': row['scope']['process']} for name, row in reference.items()}
    M = fit(Q, historical, {name: row['areaMm2'] for name, row in reference.items()})
    now, how, scopes = {}, {}, {}
    for name, profile in poly.items():
        part = D[name]
        scope = fabrication_scope(part, profile, Path(ROOT) / 'cad' / 'step' / (name + '.step'))
        reasons = compare(scope, reference.get(name), Q.get(name))
        if reasons:
            now[name] = round(piece_usd(M, part['mat'], part['qty'], vol[name]), 2)
            how[name] = 'Model estimate. Historical scope differs: ' + ', '.join(reasons).rstrip('.')
        else:
            now[name] = usd(Q[name]['usd_1_board'])
            how[name] = '5 Dec automatic estimate on matching CAD. Confirm finish, tolerances and landed price.'
        extras = []
        if reasons:
            if scope['needsInsert']:
                extras.append('pressed-in hardware and installation')
            if scope['needsThreads']:
                extras.append('tapping')
            for feature, operation in [('precision_bore','precision boring and inspection'),('counterbore','counterboring'),('countersink','countersinking')]:
                if scope['features'].get(feature):
                    extras.append(operation)
        if extras:
            how[name] += '. Unpriced: ' + ', '.join(extras) + '.'
        scopes[name] = dict(matched=not reasons, differences=reasons, estimateUsd=now[name],
                            unpricedOperations=extras, basis=how[name], deliveredQuote=False)
    mins = {f: now[f] for f in poly if D[f]['mat'] == 'st235' or now[f] / D[f]['qty'] <= MIN + 0.005}          # the minimum-charge kinds (5 Dec; 6 Dec: every flat steel kind, ruled by the plating's minimum)
    G, single = {}, {}
    for f in sorted(mins):
        why = own_file(D[f]); d = D[f]
        if why: single[f] = why
        else: G.setdefault((d['mat'], d['t']), []).append(f)
    for k in [k for k, fs in G.items() if len(fs) < 2]:                                    # alone in its material and thickness: copies of one part go by quantity (PCBWay)
        for f in G.pop(k): single[f] = 'the only one of its material and thickness'
    panels, bad = {}, []
    for f in os.listdir(OUT):
        if f.startswith('PANEL_'): os.remove(os.path.join(OUT, f))
    for (mat, t), fs in sorted(G.items(), key=lambda kv: -kv[0][1]):
        name = 'PANEL_%s_%gmm' % (MATN[mat], t); gap = max(t, 5.0); items = []
        for f in fs:
            p = poly[f]; x0, y0, x1, y1 = p.bounds; turn = (y1 - y0) > (x1 - x0) + 1e-6
            q = affinity.rotate(p, 90, origin=(0, 0)) if turn else p; b0 = q.bounds[:2]; q = affinity.translate(q, -b0[0], -b0[1]); _, _, w, h = q.bounds
            items += [dict(f=f, turn=turn, b0=b0, poly=q, w=w, h=h) for _ in range(D[f]['qty'])]
        place, W, H = nest(items, gap)
        write_panel(name, place, src)
        title = '%s: %g mm %s, %d parts of %d kinds, %.0f x %.0f mm (gap %g mm, no tabs, no frame, nothing shared)' % (name, t, {'al6061': 'Aluminium 6061-T6', 'al5052': 'Aluminium 5052-H32', 'st235': 'mild steel 1018, zinc plated'}.get(mat, mat), len(items), len(fs), W, H, gap)
        write_map(name, place, W, H, title)
        want = [affinity.translate(it['poly'], x, y) for it, x, y in place]; got = regions(segments(os.path.join(OUT, name + '.dxf')))          # read back what was written
        gapmin = min(want[i].distance(want[j]) for i in range(len(want)) for j in range(i + 1, len(want)))
        holes = sum(len(p.interiors) for p in want)
        ok = (len(got) == len(want) and abs(sum(p.area for p in got) - sum(p.area for p in want)) < 1e-3 * sum(p.area for p in want)
              and sum(len(p.interiors) for p in got) == holes and gapmin >= gap - 0.01 and all(any(abs(g.area - w_.area) < 0.5 and g.symmetric_difference(w_).area < 0.5 for g in got) for w_ in want))
        if not ok: bad.append(name)
        V = sum(vol[f] * D[f]['qty'] for f in fs); n = len(items); now = sum(mins[f] for f in fs)
        est, high = panel_usd(M, mat, n, V)
        panels[name] = dict(material=mat, t=t, gap_mm=gap, size_mm=[round(W, 1), round(H, 1)], pieces=n, parts={f: D[f]['qty'] for f in fs}, holes=holes, closest_mm=round(gapmin, 2),
                            net_area_mm2=round(sum(p.area for p in want)), use=round(sum(p.area for p in want) / (W * H), 3), volume_cm3=round(V / 1000, 1), ok=ok,
                            usd_now=round(now, 2), usd_est=round(est, 2), usd_high=round(high, 2), files=[name + '.dxf', name + '.svg'],
                            usd_now_part={f: mins[f] for f in fs}, usd_now_how={f: how[f] for f in fs}, usd_est_part={f: round(est * vol[f] * D[f]['qty'] / V, 2) for f in fs},          # the estimate shared by volume

                            turned=sorted({it['f'] for it, _, _ in place if it['turn']}))
    in_panel = {f for p in panels.values() for f in p['parts']}
    tot_now = sum(mins.values()); tot_est = sum(mins[f] for f in mins if f not in in_panel) + sum(p['usd_est'] for p in panels.values())
    tot_high = sum(mins[f] for f in mins if f not in in_panel) + sum(p['usd_high'] for p in panels.values())
    R = dict(design=design_hash(), quote=os.path.basename(QUOTE), price_scope=scopes, rules=RULES, model=M, eur_per_usd=EUR, minimum_kinds=len(mins), panels=panels,
             own_file={f: dict(why=w, usd=mins[f]) for f, w in sorted(single.items())},
             usd=dict(now=round(tot_now, 2), est=round(tot_est, 2), high=round(tot_high, 2)), ok=not bad and bool(panels))
    json.dump(R, open(os.path.join(ROOT, 'out', 'panels8.json'), 'w'), indent=1)
    print('PCBWay pre-quote logic (5 Dec, %d lines): 1 piece = max(12.45, %.3g USD/mm3 x V); n small pieces = n x (a(n) + %.3g x V), a = %s, beta %.2f; worst fit %.1f %%'
          % (M['lines_fitted'], M['r1'], M['b'], {k: round(v, 2) for k, v in M['a'].items()}, M['beta'], 100 * M['worst_residual']))
    for k, p in panels.items():
        print('%s %s  %d pieces (%s), %.0f x %.0f mm, closest %.1f mm: USD %.2f now -> est %.2f (high %.2f)' % ('OK  ' if p['ok'] else 'FAIL', k, p['pieces'], ', '.join('%s x%d' % kv for kv in p['parts'].items()), *p['size_mm'], p['closest_mm'], p['usd_now'], p['usd_est'], p['usd_high']))
    print('own file (PCBWay rules): ' + ', '.join('%s (%s)' % (f, w) for f, w in sorted(single.items())))
    print('PANELS: the %d minimum-charge kinds USD %.2f now -> est %.2f (high %.2f)%s' % (len(mins), tot_now, tot_est, tot_high, '' if not bad else '; FAILED: ' + ', '.join(bad)))
    sys.exit(0 if R['ok'] else 1)


if __name__ == '__main__': main()
