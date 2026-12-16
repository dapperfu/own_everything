"""dfm_pictures8.py — before / after pictures of the parts the 4 Dec sheet-metal rework changed: each part from the same angle in 3D, and flat (a bent part's flat
pattern with one centre line per bend, red up, blue down; a flat part's outline with its holes).
  python dfm_pictures8.py render <tag> <out dir> <v10 dir to build> <part ids...>     (once on the old tree, once on this one; each in its own process)
  python dfm_pictures8.py compose <out dir> <part ids...>                            one sheet per part: <file>.png (before left, after right)
  python dfm_pictures8.py sections <tag> <out dir> <v10 dir to build> <z,z,...>       (review of 4 Dec) the battery box's rear seal cut across at each z, once per tree
  python dfm_pictures8.py seal <out dir> <before label> <z,z,...>                    one sheet: rear_seal.png (before left, after right)"""
import sys, os, json, math, pickle
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); FONTS = os.path.join(HERE, '..', '..', 'v7', 'study', 'fonts')
CLOSE = {'pan': ((0.62, -0.42, -0.66), (223.0, 79.0, 70.0), 46.0)}          # the corner behind the motor (4 Dec), seen from behind, right, above
LOOK = {'pan': (-0.55, 0.62, -0.56), 'bguard': (-0.35, 0.45, 0.82), 'bulk_r': (0.75, 0.35, 0.56), 'bayf': (0.7, 0.4, 0.6), 'fshelf': (0.6, 0.5, 0.62), 'latch': (0.5, 0.5, 0.7),
        'deck_r': (-0.45, 0.6, -0.66), 'deck_f': (0.45, 0.6, -0.66)}


def render(tag, out, v10, ids):
    sys.path.insert(0, os.path.join(v10, 'model')); sys.path.insert(0, os.path.join(HERE))
    import cad8, collide8 as C, views8
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    parts = cad8.build(); B = cad8.B; os.makedirs(out, exist_ok=True); meta = {}
    for pid in ids:
        p = B.get(pid); sols = C.tess(p.shape, 0.05, 0.25)
        P = [dict(id=pid, body='x', bom='', color=(0.62, 0.64, 0.68), sols=[(v.astype(np.float32), t.astype(np.int32)) for v, t in sols])]
        look = LOOK.get(pid, (0.5, 0.55, 0.67)); up = (0, 1, 0) if abs(look[1]) < 0.95 else (1, 0, 0)
        views8.render(P, {'x': np.eye(4)}, (look, up, None, None), os.path.join(out, '%s_%s_3d.png' % (pid, tag)), size=(1100, 800))
        if pid in CLOSE:                                                                     # a close look where it mattered
            lk, foc, h = CLOSE[pid]; views8.render(P, {'x': np.eye(4)}, (lk, (0, 1, 0), foc, h), os.path.join(out, '%s_%s_close.png' % (pid, tag)), size=(1100, 800))
        fig, ax = plt.subplots(figsize=(11, 8)); ax.set_aspect('equal'); ax.axis('off')
        sh = getattr(p, 'sheet', None); q = next((x for x in B.PLATES if x.id == pid), None); txt = ''
        if sh is not None:
            flat, lines = sh.flat(p.shape)
            for r in [flat.exterior] + list(flat.interiors): x, y = r.xy; ax.fill(x, y, color='#e9ebee' if r is flat.exterior else 'white', zorder=1 if r is flat.exterior else 2); ax.plot(x, y, color='#16161a', lw=0.9, zorder=3)
            for b, (p0, p1) in lines: ax.plot([p0[0], p1[0]], [p0[1], p1[1]], '--', color='#c0392b' if b.up else '#1f5fbf', lw=1.2, zorder=4)
            x0, y0, x1, y1 = flat.bounds; txt = 'flat pattern %.0f x %.0f mm, %d bends, inside R %g, K %.1f' % (x1 - x0, y1 - y0, len(lines), sh.r, sh.k)
        elif q is not None:
            g = q.flat(holes=True)
            for r in [g.exterior] + list(g.interiors): x, y = r.xy; ax.fill(x, y, color='#e9ebee' if r is g.exterior else 'white', zorder=1 if r is g.exterior else 2); ax.plot(x, y, color='#16161a', lw=0.9, zorder=3)
            for c_ in q.csks:
                dk = B.csk_diameter(c_[2], c_[4] if len(c_) > 4 else None)
                cc = plt.Circle((c_[0], c_[1]), dk / 2, fill=False, ls=':', color='#7a7d85', lw=0.8, zorder=4); ax.add_patch(cc)
            x0, y0, x1, y1 = g.bounds; txt = 'cut flat, %.0f x %.0f mm, %g mm (dotted: countersinks at the face)' % (x1 - x0, y1 - y0, q.t)
        else:
            ax.text(0.5, 0.5, 'no flat pattern:\nthis solid does not unfold\ninto one flat sheet', ha='center', va='center', fontsize=20, color='#c0392b', transform=ax.transAxes); txt = 'sharp corners, no bend radius'
        plt.savefig(os.path.join(out, '%s_%s_flat.png' % (pid, tag)), dpi=100, bbox_inches='tight', facecolor='white'); plt.close(fig)
        meta[pid] = dict(file=p.file, name=p.name, flat=txt)
    json.dump(meta, open(os.path.join(out, 'meta_%s.json' % tag), 'w'), indent=1)


def compose(out, ids, audit=None):
    from PIL import Image, ImageDraw, ImageFont
    def font(names, s):
        files = os.listdir(FONTS) if os.path.isdir(FONTS) else []
        for n in names:
            for f in files:
                if n in f: return ImageFont.truetype(os.path.join(FONTS, f), s)
        return ImageFont.load_default(s)
    ft, fb, fs = font(['Gabarito-ExtraBold', 'Gabarito-Bold', 'abarito'], 46), font(['JetBrainsMono-Light', 'JetBrains'], 24), font(['JetBrainsMono-Medium', 'JetBrains'], 26)
    mb, ma = json.load(open(os.path.join(out, 'meta_before.json'))), json.load(open(os.path.join(out, 'meta_after.json')))
    for pid in ids:
        rows = ['3d', 'close', 'flat'] if os.path.exists(os.path.join(out, '%s_after_close.png' % pid)) else ['3d', 'flat']
        cell = (900, 650); pad, top = 36, 170; W_ = pad * 3 + cell[0] * 2; H_ = top + len(rows) * (cell[1] + 64) + pad
        fname = ma.get(pid, {}).get('file', pid)
        if audit and os.path.exists(os.path.join(audit, '%s_flat.png' % fname)):          # before: the audit's attempt to unfold the old solid (red: where it tears)
            import shutil; shutil.copy2(os.path.join(audit, '%s_flat.png' % fname), os.path.join(out, '%s_before_flat.png' % pid)); mb.setdefault(pid, {})['flat'] = 'the old solid unfolded at mid-thickness: red, where it cannot'
        S = Image.new('RGB', (W_, H_), 'white'); d = ImageDraw.Draw(S); a = ma.get(pid, {})
        d.text((pad, 30), ('%s - before / after' % a.get('file', pid)).upper().replace('_', ' '), font=ft, fill=(16, 16, 18))
        d.text((pad, 96), (a.get('name') or '')[:150], font=fb, fill=(90, 92, 98))
        for col, tag, m in ((0, 'before', mb), (1, 'after', ma)):
            x = pad + col * (cell[0] + pad); d.text((x, top - 40), ('BEFORE (4 Dec, before the rework)' if tag == 'before' else 'AFTER (sheet-metal rules)'), font=fs, fill=(192, 57, 43) if tag == 'before' else (30, 30, 34))
            for row, kind in enumerate(rows):
                f = os.path.join(out, '%s_%s_%s.png' % (pid, tag, kind)); y = top + row * (cell[1] + 64)
                if os.path.exists(f):
                    im = Image.open(f).convert('RGB'); im.thumbnail(cell); S.paste(im, (x + (cell[0] - im.size[0]) // 2, y + (cell[1] - im.size[1]) // 2))
                elif tag == 'before' and row == 0: d.text((x + 30, y + cell[1] // 2 - 30), 'new part (review of 4 Dec):\nthe bulkhead\'s own bottom flange until then', font=fs, fill=(90, 92, 98))
                d.rectangle([x, y, x + cell[0] - 1, y + cell[1] - 1], outline=(210, 212, 216))
                if kind == 'flat': d.text((x + 4, y + cell[1] + 10), (m.get(pid, {}).get('flat') or '')[:80], font=fb, fill=(30, 30, 34))
        S.save(os.path.join(out, '%s.png' % ma.get(pid, {}).get('file', pid))); print('->', os.path.join(out, '%s.png' % ma.get(pid, {}).get('file', pid)))
    for f in os.listdir(out):
        if f.endswith(('_3d.png', '_flat.png', '_close.png')) or f.startswith('meta_'): os.remove(os.path.join(out, f))


SEC = dict(x=(268.0, 318.0), y=(80.0, 112.0), ids=('pan', 'seal_pan', 'bulk_r', 'lug_l', 'lug_r', 'side_l', 'side_r', 'rubb_1', 'rubb_2', 'pemh_1', 'pemh_2', 'thumb_1', 'thumb_2'),
           col={'pan': '#8a96a8', 'seal_pan': '#16161a', 'bulk_r': '#c0392b', 'lug_l': '#e08e0b', 'lug_r': '#e08e0b', 'side_l': '#5d6d7e', 'side_r': '#5d6d7e'})


def sections(tag, out, v10, zs):
    """the rear of the battery box cut across (planes z = const): pan, seal, bulkhead, hatch lugs, the tapes, the thumb screws; where the seal is pressed"""
    sys.path.insert(0, os.path.join(v10, 'model')); sys.path.insert(0, os.path.join(HERE))
    import cad8, cadquery as cq
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
    parts = cad8.build(); B = cad8.B; os.makedirs(out, exist_ok=True)
    sel = [p for p in parts if p.id in SEC['ids'] or p.id.startswith('seal_t')]
    for z in zs:
        fig, ax = plt.subplots(figsize=(11, 7.2)); seal_top = None
        for p in sel:
            bb = p.shape.BoundingBox()
            if not (bb.zmin - 0.01 <= z <= bb.zmax + 0.01): continue
            pl = cq.Plane(origin=cq.Vector(0, 0, z), xDir=cq.Vector(1, 0, 0), normal=cq.Vector(0, 0, 1))
            for fc in cq.Workplane(pl).add(p.shape).section(0.0).faces().vals():
                vs, tri = fc.tessellate(0.01, 0.1); P = np.array([[v.x, v.y] for v in vs])
                g = unary_union([Polygon(P[list(k)]).buffer(0) for k in tri])
                for gg in getattr(g, 'geoms', [g]):
                    if gg.is_empty: continue
                    xs, ys = gg.exterior.xy; c = SEC['col'].get(p.id, '#d35400' if p.id.startswith('seal_t') else '#7f8c8d')
                    ax.fill(xs, ys, color=c, alpha=0.85 if p.id != 'seal_pan' else 0.9, ec='#16161a', lw=0.5, zorder=3 if p.id == 'seal_pan' else 2)
                    if p.id == 'seal_pan': seal_top = gg.bounds
        if seal_top:
            ax.annotate('seal (drawn squeezed)', xy=(seal_top[2] - 1.0, seal_top[1] + 1.5), xytext=(seal_top[2] + 1.0, seal_top[1] - 6.0), fontsize=11, arrowprops=dict(arrowstyle='-', lw=0.7))
        ax.set_xlim(*SEC['x']); ax.set_ylim(*SEC['y']); ax.set_aspect('equal'); ax.grid(True, lw=0.3, color='#cfd3d8')
        ax.set_xlabel('x (mm, forward)'); ax.set_ylabel('y (mm, up)'); ax.set_title('cut at z = %g mm' % z, fontsize=14)
        fig.tight_layout(); fig.savefig(os.path.join(out, 'sec_%s_z%g.png' % (tag, z)), dpi=100, facecolor='white'); plt.close(fig)


def seal_sheet(out, before, zs):
    from PIL import Image, ImageDraw, ImageFont
    files = os.listdir(FONTS) if os.path.isdir(FONTS) else []
    def font(names, s_):
        for n in names:
            for f in files:
                if n in f: return ImageFont.truetype(os.path.join(FONTS, f), s_)
        return ImageFont.load_default(s_)
    ft, fb, fs = font(['Gabarito-ExtraBold', 'Gabarito-Bold', 'abarito'], 46), font(['JetBrainsMono-Light', 'JetBrains'], 24), font(['JetBrainsMono-Medium', 'JetBrains'], 26)
    cell = (900, 590); pad, top = 36, 210; W_ = pad * 3 + cell[0] * 2; H_ = top + len(zs) * (cell[1] + 24) + pad
    S = Image.new('RGB', (W_, H_), 'white'); d = ImageDraw.Draw(S)
    d.text((pad, 30), 'BATTERY BOX REAR SEAL - BEFORE / AFTER', font=ft, fill=(16, 16, 18))
    d.text((pad, 96), 'red: bulkhead; orange: hatch lug (new); black: the pan\'s seal, drawn squeezed; grey-blue: belly pan; dark orange: sealing tape', font=fb, fill=(90, 92, 98))
    d.text((pad, 128), 'the seal must be pressed by a flat metal edge from above and lie on pan metal below (study/seal8.py checks the whole loop)', font=fb, fill=(90, 92, 98))
    for col, tag, lab in ((0, 'before', before), (1, 'after', 'AFTER (bulkhead edge straight, lugs apart)')):
        x = pad + col * (cell[0] + pad); d.text((x, top - 40), lab, font=fs, fill=(192, 57, 43) if tag == 'before' else (30, 30, 34))
        for row, z in enumerate(zs):
            f = os.path.join(out, 'sec_%s_z%g.png' % (tag, z)); y = top + row * (cell[1] + 24)
            if os.path.exists(f): im = Image.open(f).convert('RGB'); im.thumbnail(cell); S.paste(im, (x + (cell[0] - im.size[0]) // 2, y + (cell[1] - im.size[1]) // 2))
            d.rectangle([x, y, x + cell[0] - 1, y + cell[1] - 1], outline=(210, 212, 216))
    S.save(os.path.join(out, 'rear_seal.png')); print('->', os.path.join(out, 'rear_seal.png'))
    for f in os.listdir(out):
        if f.startswith('sec_'): os.remove(os.path.join(out, f))


if __name__ == '__main__':
    if sys.argv[1] == 'render': render(sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5:])
    elif sys.argv[1] == 'sections': sections(sys.argv[2], sys.argv[3], sys.argv[4], [float(v) for v in sys.argv[5].split(',')])
    elif sys.argv[1] == 'seal': seal_sheet(sys.argv[2], sys.argv[3], [float(v) for v in sys.argv[4].split(',')])
    else:
        a = sys.argv[3:]; audit = a[a.index('--audit') + 1] if '--audit' in a else None
        compose(sys.argv[2], [x for i, x in enumerate(a) if x != '--audit' and (i == 0 or a[i - 1] != '--audit')], audit)
