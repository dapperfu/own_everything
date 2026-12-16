"""plates_view.py — draws every different flat plate (outline, cut-outs, holes) on one sheet, to check them by eye. Usage: python plates_view.py out.png [id ...]"""
import sys, os, math
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'model'))
import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
import cad8, cad8_base as B
from shapely.ops import unary_union


def raw(q):
    g = unary_union([q.geom] + q.adds).buffer(0)
    if q.cuts: g = g.difference(unary_union(q.cuts)).buffer(0)
    return g


def draw(ax, q):
    g = raw(q); gs = list(g.geoms) if g.geom_type != 'Polygon' else [g]
    for j, p in enumerate(sorted(gs, key=lambda r: -r.area)):
        ax.fill(*p.exterior.xy, color='#cfd5de' if j == 0 else '#d33', lw=0)
        for r in p.interiors: ax.fill(*r.xy, color='white', lw=0)
        ax.plot(*p.exterior.xy, 'k', lw=0.6)
        for r in p.interiors: ax.plot(*r.xy, 'k', lw=0.6)
    for u, v, d, k in q.holes:
        ax.add_patch(plt.Circle((u, v), d / 2, fill=True, fc='white', ec='#1553b5' if k.startswith('tap') else ('#b51515' if k.startswith('csk') else 'k'), lw=0.9))
    ax.set_aspect('equal'); ax.set_title('%s  %s %g mm' % (q.file, q.mat, q.t), fontsize=7); ax.tick_params(labelsize=5)


if __name__ == '__main__':
    only = sys.argv[2:]
    try: cad8.build()
    except AssertionError as e: print('build stopped:', e)
    seen, qs = set(), []
    for q in B.PLATES:
        if q.file in seen or (only and q.id not in only and q.file not in only): continue
        seen.add(q.file); qs.append(q)
    n = len(qs); c = min(6, max(1, int(math.ceil(math.sqrt(n * 1.5))))); r = int(math.ceil(n / c))
    fig, axs = plt.subplots(r, c, figsize=(4.0 * c, 3.2 * r), squeeze=False)
    for a in axs.ravel(): a.axis('off')
    for a, q in zip(axs.ravel(), qs): a.axis('on'); draw(a, q)
    plt.tight_layout(); plt.savefig(sys.argv[1], dpi=110); print(len(qs), 'different plates ->', sys.argv[1])
    try:                                                                         # the work dashboard's sidecar: which plates (v10/work/common.pic_note)
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'work')); import common
        common.pic_note(sys.argv[1], [q.id.split('@')[0] for q in qs], 'drawing', '%d flat plates: outlines, cut-outs, holes' % n, os.environ.get('BOARD_AGENT', ''))
    except Exception: pass
