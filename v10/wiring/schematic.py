"""schematic.py - the wiring diagram (SVG and PDF) drawn from the same pins and wires the router used.

Layout (deterministic): parts in columns by their electrical distance from the sources (role 'source'), ordered in each
column by the mean height of what they connect to (two sweeps), each part a table of its pins; a wire leaves the right
side of a pin row and enters the left side of the other (a wire inside one column loops out to the right). Long wires
pass the columns in between through their free gaps. Every wire carries its id, gauge and length; the cut list is printed
under the diagram."""
import html
import math
import numpy as np

COLORS = {'red': '#d62828', 'black': '#222222', 'blk': '#222222', 'white': '#9a9a9a', 'blue': '#1f5fbf', 'yellow': '#e0b000', 'green': '#2a9d4b',
          'orange': '#f07f12', 'brown': '#7a4a22', 'grey': '#777777', 'gray': '#777777', 'purple': '#7d3cbf'}
FONT = 'JetBrains Mono, Menlo, Consolas, monospace'
TFONT = 'Gabarito, Helvetica, Arial, sans-serif'


def _col(c):
    if isinstance(c, (list, tuple)):
        return '#%02x%02x%02x' % tuple(int(255 * max(0, min(1, v))) for v in c[:3])
    c = str(c).lower()
    return COLORS.get(c, c if c.startswith('#') else '#555555')


class Canvas:
    """drawing primitives in px, kept as a list so one drawing gives the SVG and the PDF"""
    def __init__(self, w, h):
        self.w, self.h = w, h; self.items = []

    def rect(self, x, y, w, h, fill='#ffffff', stroke='#222222', sw=1.0):
        self.items.append(('rect', x, y, w, h, fill, stroke, sw))

    def line(self, pts, stroke='#222222', sw=1.0, dash=None):
        self.items.append(('line', [tuple(map(float, p)) for p in pts], stroke, sw, dash))

    def bez(self, segs, stroke, sw):
        """segs: [(p0, c1, c2, p1)] cubic pieces"""
        self.items.append(('bez', [tuple(tuple(map(float, q)) for q in s) for s in segs], stroke, sw))

    def text(self, x, y, s, size=10, anchor='start', weight=300, color='#222222', font=FONT):
        self.items.append(('text', x, y, str(s), size, anchor, weight, color, font))

    def circle(self, x, y, r, fill='#222222'):
        self.items.append(('circ', x, y, r, fill))

    def svg(self, title=''):
        o = ['<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">' % (self.w, self.h, self.w, self.h)]
        if title:
            o.append('<title>%s</title>' % html.escape(title))
        o.append('<rect x="0" y="0" width="%d" height="%d" fill="#ffffff"/>' % (self.w, self.h))
        for it in self.items:
            k = it[0]
            if k == 'rect':
                _, x, y, w, h, f, s, sw = it
                o.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" rx="2" fill="%s" stroke="%s" stroke-width="%.2f"/>' % (x, y, w, h, f, s, sw))
            elif k == 'line':
                _, pts, s, sw, dash = it
                o.append('<polyline points="%s" fill="none" stroke="%s" stroke-width="%.2f"%s/>' % (' '.join('%.1f,%.1f' % p for p in pts), s, sw,
                                                                                                    ' stroke-dasharray="%s"' % dash if dash else ''))
            elif k == 'bez':
                _, segs, s, sw = it
                d = 'M%.1f,%.1f ' % segs[0][0] + ' '.join('C%.1f,%.1f %.1f,%.1f %.1f,%.1f' % (*q[1], *q[2], *q[3]) for q in segs)
                o.append('<path d="%s" fill="none" stroke="#ffffff" stroke-width="%.2f"/>' % (d, sw + 2.2))
                o.append('<path d="%s" fill="none" stroke="%s" stroke-width="%.2f"/>' % (d, s, sw))
            elif k == 'text':
                _, x, y, s, size, anc, wt, col, font = it
                o.append('<text x="%.1f" y="%.1f" font-family="%s" font-size="%.1f" font-weight="%d" text-anchor="%s" fill="%s">%s</text>' % (
                    x, y, html.escape(font), size, wt, anc, col, html.escape(s)))
            elif k == 'circ':
                _, x, y, r, f = it
                o.append('<circle cx="%.1f" cy="%.1f" r="%.1f" fill="%s"/>' % (x, y, r, f))
        o.append('</svg>')
        return '\n'.join(o) + '\n'

    def pdf(self, path, title=''):
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        from matplotlib.patches import FancyBboxPatch, PathPatch, Circle
        from matplotlib.path import Path
        W, H = self.w / 72.0, self.h / 72.0
        fig = plt.figure(figsize=(W, H))
        ax = fig.add_axes([0, 0, 1, 1]); ax.set_xlim(0, self.w); ax.set_ylim(self.h, 0); ax.axis('off')
        for it in self.items:
            k = it[0]
            if k == 'rect':
                _, x, y, w, h, f, s, sw = it
                ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle='round,pad=0,rounding_size=2', fc=f, ec=s, lw=sw * 0.75))
            elif k == 'line':
                _, pts, s, sw, dash = it
                xs, ys = zip(*pts); ax.plot(xs, ys, color=s, lw=sw * 0.75, ls='--' if dash else '-', solid_capstyle='butt')
            elif k == 'bez':
                _, segs, s, sw = it
                verts = [segs[0][0]]; codes = [Path.MOVETO]
                for q in segs:
                    verts += [q[1], q[2], q[3]]; codes += [Path.CURVE4] * 3
                ax.add_patch(PathPatch(Path(verts, codes), fc='none', ec='#ffffff', lw=(sw + 2.2) * 0.75))
                ax.add_patch(PathPatch(Path(verts, codes), fc='none', ec=s, lw=sw * 0.75))
            elif k == 'text':
                _, x, y, s, size, anc, wt, col, font = it
                ax.text(x, y, s, fontsize=size * 0.75, ha={'start': 'left', 'middle': 'center', 'end': 'right'}[anc], va='baseline', color=col,
                        family='monospace' if 'Mono' in font else 'sans-serif', fontweight='bold' if wt >= 600 else 'normal')
            elif k == 'circ':
                _, x, y, r, f = it
                ax.add_patch(Circle((x, y), r, fc=f, ec='none'))
        fig.savefig(path, metadata={'Title': title, 'Creator': 'Own Everything wiring', 'CreationDate': None})
        plt.close(fig)


def layout(design, cut_rows=None):
    comps = sorted(design.comps)
    nbr = {c: set() for c in comps}
    for w in design.wires:
        a, b = w.a[0], w.b[0]
        if a != b:
            nbr[a].add(b); nbr[b].add(a)
    src = [c for c in comps if design.comps[c].role == 'source'] or [max(comps, key=lambda c: (len(nbr[c]), c))]
    layer = {c: 0 for c in src}
    q = list(src)
    while q:
        c = q.pop(0)
        for n in sorted(nbr[c]):
            if n not in layer:
                layer[n] = layer[c] + 1; q.append(n)
    mx = max(layer.values()) if layer else 0
    for c in comps:
        if c not in layer:
            layer[c] = mx + 1
    ncol = max(layer.values()) + 1
    cols = [[c for c in comps if layer[c] == k] for k in range(ncol)]
    # pin rows: a part's pins in the order of the mean column/row of what they connect to
    pin_wires = {}
    for w in design.wires:
        pin_wires.setdefault(w.a, []).append((w, w.b)); pin_wires.setdefault(w.b, []).append((w, w.a))
    pos = {c: float(i) for col in cols for i, c in enumerate(col)}
    for sweep in range(4):
        rng = range(1, ncol) if sweep % 2 == 0 else range(ncol - 2, -1, -1)
        for k in rng:
            ref = k - 1 if sweep % 2 == 0 else k + 1
            def bary(c):
                v = [pos[n] for n in nbr[c] if layer[n] == ref]
                return (np.mean(v) if v else pos[c], c)
            cols[k].sort(key=bary)
            for i, c in enumerate(cols[k]):
                pos[c] = float(i)
    pins = {}
    for c in comps:
        ps = sorted(design.comps[c].pins)
        used = [p for p in ps if (c, p) in pin_wires]
        def pkey(p):
            ends = [e for _, e in pin_wires[(c, p)]]
            return (np.mean([layer[e[0]] * 100 + pos[e[0]] for e in ends]), p)
        pins[c] = sorted(used, key=pkey)
    return cols, pins, layer


def draw(design, routes, cut_rows, title, subtitle=''):
    cols, pins, layer = layout(design)
    BW, RH, HH, GAPX, GAPY, M = 210, 16, 30, 190, 26, 40
    col_x = [M + k * (BW + GAPX) for k in range(len(cols))]
    boxes = {}
    heights = []
    for k, col in enumerate(cols):
        y = M + 70
        for c in col:
            h = HH + RH * max(1, len(pins[c])) + 8
            boxes[c] = (col_x[k], y, BW, h)
            y += h + GAPY
        heights.append(y)
    Wd = max(col_x[-1] + BW + M + 120, 900)
    nrows = len(cut_rows) if cut_rows else 0
    Hd = int(max(heights) + 40 + (nrows + 3) * 15 + 70)
    cv = Canvas(Wd, Hd)
    cv.text(M, M + 6, title.upper(), size=20, weight=800, font=TFONT)
    if subtitle:
        cv.text(M, M + 28, subtitle, size=10)
    pin_y = {}
    for c, (x, y, w, h) in boxes.items():
        comp = design.comps[c]
        cv.rect(x, y, w, h, fill='#ffffff', stroke='#222222', sw=1.2)
        cv.rect(x, y, w, HH - 6, fill='#f2f2f2', stroke='#222222', sw=1.2)
        cv.text(x + 8, y + 16, comp.label.upper(), size=10.5, weight=700, font=TFONT)
        nm = comp.name if len(comp.name) <= 34 else comp.name[:33] + '…'
        cv.text(x + w - 6, y + 16, '', size=8)
        for i, p in enumerate(pins[c]):
            py = y + HH + i * RH + 6
            pin_y[(c, p)] = py
            cv.line([(x, py + RH / 2 + 0.5), (x + w, py + RH / 2 + 0.5)], stroke='#e2e2e2', sw=0.6)
            cv.text(x + 8, py + 4, comp.pins[p].label, size=8.5, weight=500)
            cv.text(x + w - 8, py + 4, p, size=8, anchor='end', color='#777777')
        cv.text(x + 4, y + h + 11, nm, size=7.5, color='#777777')
    # free vertical gaps of every column (for long wires)
    def gaps(k):
        col = cols[k]; out = []; y0 = M + 60
        for c in col:
            x, y, w, h = boxes[c]; out.append((y0, y - 4)); y0 = y + h + 14
        out.append((y0, Hd)); return out
    rows = {r['id']: r for r in (cut_rows or [])}
    used_label_y = []
    for w in design.wires:
        if w.a not in pin_y or w.b not in pin_y:
            continue
        (ca, pa), (cb, pb) = w.a, w.b
        la, lb = layer[ca], layer[cb]
        if la > lb or (la == lb and boxes[ca][1] > boxes[cb][1]):
            (ca, pa), (cb, pb), la, lb = (cb, pb), (ca, pa), lb, la
        xa, ya = boxes[ca][0] + BW, pin_y[(ca, pa)]
        col = _col(w.color); sw = max(1.0, min(3.2, w.od * 0.45))
        cv.circle(xa, ya, 2.2, col)
        if la == lb:
            xb, yb = boxes[cb][0] + BW, pin_y[(cb, pb)]
            dx = 40 + 8 * (abs(ya - yb) / 40.0)
            segs = [((xa, ya), (xa + dx, ya), (xb + dx, yb), (xb, yb))]
        else:
            xb, yb = boxes[cb][0], pin_y[(cb, pb)]
            pts = [(xa, ya)]
            for k in range(la + 1, lb):                              # through the gaps of the columns in between
                xm = col_x[k] + BW / 2.0
                yl = ya + (yb - ya) * (xm - xa) / max(1.0, xb - xa)
                g = min(gaps(k), key=lambda q: 0 if q[0] <= yl <= q[1] else min(abs(yl - q[0]), abs(yl - q[1])))
                yy = min(max(yl, g[0] + 4), g[1] - 4)
                pts += [(col_x[k] - 20, yy), (col_x[k] + BW + 20, yy)]
            pts.append((xb, yb))
            segs = []
            for i in range(len(pts) - 1):
                p0, p1 = np.array(pts[i]), np.array(pts[i + 1]); d = max(30.0, 0.45 * (p1[0] - p0[0]))
                segs.append((tuple(p0), (p0[0] + d, p0[1]), (p1[0] - d, p1[1]), tuple(p1)))
        cv.bez(segs, col, sw)
        cv.circle(segs[-1][3][0], segs[-1][3][1], 2.2, col)
        r = rows.get(w.id, {})
        lab = '%s  %s  %s' % (w.label, w.gauge, ('%d mm' % r['cut_mm']) if r.get('cut_mm') else '')
        p0, c1, c2, p1 = segs[0] if la == lb else segs[0]
        mx = 0.125 * p0[0] + 0.375 * c1[0] + 0.375 * c2[0] + 0.125 * p1[0]; my = 0.125 * p0[1] + 0.375 * c1[1] + 0.375 * c2[1] + 0.125 * p1[1]
        while any(abs(my - u) < 9 and abs(mx - v) < 120 for u, v in used_label_y):
            my += 9
        used_label_y.append((my, mx))
        cv.text(mx, my - 3, lab.strip(), size=7.5, anchor='middle', weight=500, color=col if col not in ('#9a9a9a', '#e0b000') else '#555555')
    # the cut list under the diagram
    if cut_rows:
        y = max(heights) + 30
        cv.text(M, y, 'CUT LIST', size=12, weight=800, font=TFONT)
        y += 18
        hdr = '%-6s %-34s %-34s %-9s %-7s %8s %8s' % ('WIRE', 'FROM', 'TO', 'GAUGE', 'COLOUR', 'ROUTE', 'CUT')
        cv.text(M, y, hdr, size=8, weight=500); y += 13
        for r in cut_rows:
            s = '%-6s %-34s %-34s %-9s %-7s %8s %8s' % (r['label'][:6], r['frm_name'][:34], r['to_name'][:34], str(r['gauge'])[:9], str(r['color'])[:7],
                                                      '-' if r['route_mm'] is None else '%.0f' % r['route_mm'], ('lead' if r['factory_lead'] else '-') if r['cut_mm'] is None or r['factory_lead'] else '%.0f' % r['cut_mm'])
            cv.text(M, y, s, size=8); y += 13
    cv.text(Wd - M, Hd - 16, 'Created by Own Everything', size=8, anchor='end', color='#777777')
    return cv
