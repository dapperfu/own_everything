"""preview.py - quick pictures of a solved design (matplotlib): the parts as boxes, the cables as their tubes' centre lines
drawn at their width, the obstacles faint. Three views side by side (top, front, side) or one 3-D view."""
import numpy as np
from . import geometry as G
from .schematic import _col


def _box_edges(lo, hi):
    x0, y0, z0 = lo; x1, y1, z1 = hi
    c = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0], [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]])
    E = [(0, 1), (1, 2), (2, 3), (3, 0), (4, 5), (5, 6), (6, 7), (7, 4), (0, 4), (1, 5), (2, 6), (3, 7)]
    return [(c[a], c[b]) for a, b in E]


def from_result(result_json, path, title='', lim=None, axes=((0, 2), (0, 1), (2, 1)), names=('top (x, z)', 'front (x, y)', 'side (z, y)')):
    """the same three views straight from an output folder's result.json (no design needed)"""
    import json
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    d = json.load(open(result_json))
    cut = {r['id']: r for r in d.get('cut_list', [])}
    fig, axs = plt.subplots(1, len(axes), figsize=(6.5 * len(axes), 5.2))
    for ax, (i, j), nm in zip(np.atleast_1d(axs), axes, names):
        for cid, p in sorted(d.get('parts', {}).items()):
            lo, hi = p['box']
            ax.add_patch(plt.Rectangle((lo[i], lo[j]), hi[i] - lo[i], hi[j] - lo[j], fc='none', ec='#333333', lw=0.8))
            ax.text(0.5 * (lo[i] + hi[i]), 0.5 * (lo[j] + hi[j]), cid, ha='center', va='center', fontsize=5.5, family='monospace')
        for wid, w in sorted(d.get('wires', {}).items()):
            if w.get('status') != 'routed':
                continue
            S, _ = G.sample(G.sections(np.array(w['points']), np.array(w['radii'])) if len(w['points']) > 2 else [('L', np.array(w['points'][0]), np.array(w['points'][-1]))], 0.5)
            ax.plot(S[:, i], S[:, j], color=_col(cut.get(wid, {}).get('color', 'black')), lw=max(0.8, w['od_mm'] * 0.9), alpha=0.8, solid_capstyle='round')
        ax.set_aspect('equal'); ax.set_title(nm, fontsize=9, family='monospace')
        if lim is not None:
            ax.set_xlim(lim[0][i], lim[1][i]); ax.set_ylim(lim[0][j], lim[1][j])
        else:
            ax.autoscale_view()
        ax.tick_params(labelsize=6)
    if title:
        fig.suptitle(title, fontsize=10, family='monospace')
    fig.tight_layout(); fig.savefig(path, dpi=130); plt.close(fig)


def views(design, res, path, title='', obstacles=True, axes=((0, 2), (0, 1), (2, 1)), names=('top (x, z)', 'front (x, y)', 'side (z, y)'), lim=None):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(1, len(axes), figsize=(6 * len(axes), 5.2))
    for ax, (i, j), nm in zip(np.atleast_1d(axs), axes, names):
        if obstacles:
            for o in design.obstacles:
                if 'box' in o:
                    lo, hi = np.array(o['box'][0]), np.array(o['box'][1])
                    ax.add_patch(plt.Rectangle((lo[i], lo[j]), hi[i] - lo[i], hi[j] - lo[j], fc='#eeeeee', ec='#cccccc', lw=0.5))
        for cid, p in sorted((res.poses or {}).items()):
            c = design.comps[cid]; lo, hi = p.box(*c.local_box())
            ax.add_patch(plt.Rectangle((lo[i], lo[j]), hi[i] - lo[i], hi[j] - lo[j], fc='none', ec='#333333', lw=0.9))
            ax.text(0.5 * (lo[i] + hi[i]), 0.5 * (lo[j] + hi[j]), c.label, ha='center', va='center', fontsize=6, family='monospace')
            for pid, pin in c.pins.items():
                q = p.world(pin.at); d = p.wdir(pin.dir)
                ax.plot([q[i]], [q[j]], 'o', ms=2, color='#333333')
        for wid, rt in sorted((res.routes or {}).items()):
            if rt.status != 'routed':
                continue
            S, _ = G.sample(rt.secs, 0.5)
            ax.plot(S[:, i], S[:, j], color=_col(rt.wire.color), lw=max(0.8, rt.wire.od * 0.9), alpha=0.85, solid_capstyle='round')
        ax.set_aspect('equal'); ax.set_title(nm, fontsize=9, family='monospace')
        if lim is not None:
            ax.set_xlim(lim[0][i], lim[1][i]); ax.set_ylim(lim[0][j], lim[1][j])
        else:
            ax.autoscale_view()
        ax.tick_params(labelsize=6)
    if title:
        fig.suptitle(title, fontsize=10, family='monospace')
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
