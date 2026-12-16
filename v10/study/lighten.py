"""lighten.py — where can metal go? (V10: a half-weight target, 2 Dec). For each flat aluminium part of the stress runs, the worst case's stress as a share of
yield (the runs' own surface maps, fea8_maps_<half>*.npz, the envelope of every case with the lowest clamping) is laid onto a 1 mm grid of the part's outline.
A cut-out goes only where every reading within 3 mm is below LIMIT, at least EDGE mm (and at least the plate's thickness) from the outline, from every hole and from
every place the maps do not read (they leave out joints and contacts: those keep their metal), with round inside corners (R_IN) and no piece under MIN_AREA.
Parts cut the same way are one file at PCBWay, so they get one set of cut-outs, from all of their maps.
Writes ../model/cutouts8.py (cad8_base.build_plates() cuts them) and prints what each file loses. The stress runs then decide: nothing here replaces them.
    python lighten.py <folder with fea8_maps_front*.npz and fea8_maps_rear*.npz> [LIMIT]"""
import os, sys, math, json
import numpy as np
from scipy.spatial import cKDTree
from scipy import ndimage as ndi
from shapely.geometry import Polygon
from shapely.ops import unary_union
from PIL import Image, ImageDraw
import contourpy
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'model'))

LIMIT = float(sys.argv[2]) if len(sys.argv) > 2 else 0.15
EDGE, R_IN, MIN_AREA, PX, NEAR = 8.0, 4.0, 150.0, 1.0, 3.0
# the parts that may get cut-outs: flat 6061, in the stress runs, not a wall of the sealed box and not a sliding or sealing face
FILES = ('rail_rear', 'rail_front', 'left_plate', 'right_plate', 'cross_plate_long', 'cross_plate_short', 'motor_plate', 'carriage_front_plate', 'carriage_web',
         'carriage_rib', 'fork_leg_left', 'fork_leg_right', 'hinge_leaf_left', 'hinge_leaf_right', 'hinge_leaf_outer')
DENS = 2.70e-6          # kg/mm3


def load_maps(folder):
    out = {}
    for f in sorted(os.listdir(folder)):
        if f.startswith('fea8_maps_') and f.endswith('.npz') and 'plain' not in f:
            z = np.load(os.path.join(folder, f))
            for k in z.files:
                n, what = k.rsplit('__', 1); out.setdefault(n, {})[what] = z[k]
    return out


def mask_of(g, x0, y0, nx, ny):
    """1 where the grid's cell middles lie inside the shapely polygon g (with its holes)"""
    im = Image.new('L', (nx, ny), 0); d = ImageDraw.Draw(im); tr = lambda r: [((u - x0) / PX - 0.5, (v - y0) / PX - 0.5) for u, v in r.coords]
    for pg in (g.geoms if g.geom_type == 'MultiPolygon' else [g]):
        d.polygon(tr(pg.exterior), fill=1)
        for r in pg.interiors: d.polygon(tr(r), fill=0)
    return np.asarray(im, bool)


def main():
    import cad8, cad8_base as B
    cad8.build(); M = load_maps(sys.argv[1]); out, rows = {}, []
    for f in FILES:
        group = [q for q in B.PLATES if q.file == f]
        if not group: continue
        base = group[0]; g = base.flat(holes=True)
        if any(abs(q.flat(holes=True).area - g.area) > 1.0 for q in group[1:]): rows.append((f, 0.0, 'its copies differ: left alone')); continue
        pts, val = [], []
        for q in group:
            if q.id not in M: continue
            p = M[q.id]['p'].astype(float); s = M[q.id]['s'].astype(float); d = p - q.o
            pts.append(np.c_[d @ q.eu, d @ q.ev]); val.append(s)
        if not pts: rows.append((f, 0.0, 'not in the stress runs')); continue
        pts, val = np.vstack(pts), np.concatenate(val)
        x0, y0, x1, y1 = g.bounds; x0 -= 2; y0 -= 2; nx, ny = int(math.ceil((x1 - x0) / PX)) + 4, int(math.ceil((y1 - y0) / PX)) + 4
        inside = mask_of(g, x0, y0, nx, ny)
        gx, gy = np.meshgrid(x0 + (np.arange(nx) + 0.5) * PX, y0 + (np.arange(ny) + 0.5) * PX)
        tree = cKDTree(pts); cells = np.c_[gx[inside], gy[inside]]; nb = tree.query_ball_point(cells, NEAR)
        env = np.full(len(cells), np.inf); known = np.zeros(len(cells), bool)
        for k, ix in enumerate(nb):
            if ix:
                v = val[ix]; env[k] = v.max(); known[k] = bool((v > 0).all())          # one reading of 0 nearby: a joint's zone, keep it
        ok = np.zeros(inside.shape, bool); ok[inside] = known & (env < LIMIT)
        keep = max(EDGE, base.t)
        cut = ndi.distance_transform_edt(ok) * PX > keep                              # at least 'keep' from anything that must stay
        if not cut.any(): rows.append((f, 0.0, 'nothing below %.2f far enough from its joints' % LIMIT)); continue
        cs = contourpy.contour_generator(z=cut.astype(float), corner_mask=False).lines(0.5)
        polys = []
        for c in cs:
            if len(c) < 4: continue
            pg = Polygon([(x0 + (i + 0.5) * PX, y0 + (j + 0.5) * PX) for i, j in c]).buffer(0)
            pg = pg.buffer(-R_IN, 16).buffer(R_IN, 16).simplify(0.3)
            for q_ in (pg.geoms if pg.geom_type == 'MultiPolygon' else [pg]):
                if q_.area >= MIN_AREA and q_.within(g.buffer(-keep + 0.5)): polys.append(q_)
        if not polys: rows.append((f, 0.0, 'only pieces under %.0f mm2' % MIN_AREA)); continue
        u = unary_union(polys); polys = list(u.geoms) if u.geom_type == 'MultiPolygon' else [u]
        kg = sum(p_.area for p_ in polys) * base.t * DENS * len(group)
        for q in group: out[q.id] = [[(round(a, 2), round(b, 2)) for a, b in list(p_.exterior.coords)[:-1]] for p_ in polys]
        rows.append((f, kg, '%d cut-outs, %.0f mm2 each part (%d %s), stress there below %.2f of yield' % (len(polys), sum(p_.area for p_ in polys), len(group), 'part' if len(group) == 1 else 'parts', LIMIT)))
    with open(os.environ.get('LIGHTEN_OUT') or os.path.join(HERE, '..', 'model', 'cutouts8.py'), 'w') as fh:          # (LIGHTEN_OUT: a trial elsewhere)
        fh.write('"""cutouts8.py — lightening cut-outs, written by study/lighten.py (LIMIT %.2f, EDGE %.0f, R_IN %.0f) from the stress maps in %s. Plate id -> outlines in the plate\'s own (u, v).\n'
                 'cad8_base.build_plates() cuts them. Do not edit by hand: run lighten.py again."""\n' % (LIMIT, EDGE, R_IN, os.path.basename(os.path.abspath(sys.argv[1]))))
        fh.write('CUTOUTS = %s\n' % json.dumps(out))
    for f, kg, why in rows: print('%-22s %6.3f kg  %s' % (f, kg, why))
    print('LIGHTEN: %.2f kg less in all (%d parts with cut-outs)' % (sum(r[1] for r in rows), len(out)))


if __name__ == '__main__': main()
