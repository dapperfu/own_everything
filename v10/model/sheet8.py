"""sheet8.py — bent sheet-metal parts the way a shop makes them (4 Dec 2026):
ONE flat sheet, laser cut, then bent on a press brake along straight lines with a real inside radius. Until 4 Dec the bent parts were
boxes fused at sharp corners: no radius (PCBWay reads the radius from the STEP), metal thicker in the corners, and in the belly pan two walls from
adjacent edges joined in one corner, which no flat sheet can give.

A part is a tree of flat FLANGES joined by BENDS:
  sh = Sheet(t, mat)                       inside radius and K-factor from the material (RADIUS, K_FACTOR: dfm8.RULES has the sources)
  b = sh.base(o, es, eh)                   the first flange: its reference face (face 0) is the plane through o along es, eh; the metal lies on the side en = es x eh
  c = b.bend(q, v, deg, up)                a new flange on the side v (2D unit) of the line through q (2D), both in b's own (s, h); 'up' = towards b's en.
                                           q lies on the START tangent line: b's flat ends there. bend_at(...) takes the line of a virtual sharp instead
  c.outline(poly)                          its outline (shapely, with holes) in its own (s, h): h = 0 is where its flat starts (the bend's end tangent);
                                           c.local(P) gives (s, h) of a 3D point, so outlines can be drawn from 3D places
solid() folds it: flat flanges + bend zones (annular sectors, inside radius r): uniform thickness, as PCBWay's sheet-metal tools make it. The part's
code then cuts its holes into that solid as before. flat(solid) develops the finished solid back into ONE flat sheet (each flange's own region at 3
depths through the thickness, so a countersink never widens a hole; each bend zone as a strip as long as its neutral line, K-factor), and
bend_lines() gives one centre line per bend in it (PCBWay: "use a single line to indicate the centerline of each bend"). write_dxf() writes both.
Everything is checked by study/dfm8.py against PCBWay's published rules."""
import math
import numpy as np
import cadquery as cq
from cadquery import Vector as V
from shapely.geometry import Polygon, MultiPolygon, LineString, Point, box as sbox
from shapely.ops import unary_union
from shapely import affinity
import cadlib as L

# inside bend radius per material (mm, by thickness) and the K-factor of the flat patterns. PCBWay (bending guide table): 5052 R 1-2 T, mild steel 1 T;
# JLCCNC's table: outer R 6 at 3 mm (inside 3); SendCutSend 3.18 at 1/8". One radius on every bend of a part (PCBWay: fewer tool changes).
RADIUS = {('al5052', 1.5): 1.5, ('al5052', 2.0): 2.0, ('al5052', 3.0): 3.0, ('al5052', 5.0): 5.0, ('st235', 3.0): 3.0, ('ms1018', 3.0): 3.0}
K_FACTOR = 0.3                  # PCBWay's bending page lists "K factor 0.3 / 0.5": 0.3 for these tight bends (R <= T); PCBWay unfolds the STEP itself, the STEP is the master


def _u(v):
    v = np.asarray(v, float); return v / np.linalg.norm(v)


def rot(k, th):
    """rotation matrix about the unit axis k by th (rad)"""
    k = _u(k); K = np.array([[0.0, -k[2], k[1]], [k[2], 0.0, -k[0]], [-k[1], k[0], 0.0]])
    return np.eye(3) + math.sin(th) * K + (1.0 - math.cos(th)) * (K @ K)


def setback(deg, r):
    """how far the round of a bend of 'deg' with this face radius starts before the face's virtual sharp"""
    return r * math.tan(math.radians(deg) / 2.0)


class Bend:
    def __init__(s, parent, child, q, v, deg, up, name):
        s.parent, s.child, s.q, s.v, s.deg, s.up, s.name = parent, child, np.asarray(q, float), _u(v), float(deg), bool(up), name
        s.u = np.array([s.v[1], -s.v[0]])                       # the line's direction (the child's s axis): (u, v) is right-handed
        sh = parent.sheet; t, r = sh.t, sh.r
        s.r0, s.r1 = (r + t, r) if up else (r, r + t)           # radius of face 0 and of face 1 (the inside one is r)
        s.ba = math.radians(s.deg) * (r + sh.k * t)             # bend allowance: the neutral line's length through the bend
        P = parent; s.Q = P.p3(*s.q); s.U = s.u[0] * P.es + s.u[1] * P.eh; s.Vd = s.v[0] * P.es + s.v[1] * P.eh; N = P.en
        if up: s.C = s.Q + (t + r) * N; s.k = np.cross(s.Vd, N)
        else: s.C = s.Q - r * N; s.k = np.cross(N, s.Vd)
        R = rot(s.k, math.radians(s.deg)); s.R = R
        child.o = s.C + R @ (s.Q - s.C); child.es = s.U.copy(); child.eh = R @ s.Vd; child.en = R @ N
        A, B, O = P.F; Fo = O + (s.q[0] + s.ba * s.v[0]) * A + (s.q[1] + s.ba * s.v[1]) * B
        child.F = (s.u[0] * A + s.u[1] * B, s.v[0] * A + s.v[1] * B, Fo)
        s.ext = None                                            # (a0, a1) along u: where the bend zone runs (from the child's outline)

    def extent(s):
        """where along the line the bend zone runs: where the child's outline starts (its edge on h = 0) AND the parent's ends (on the tangent line).
        A flange may be wider than its bend (an ear beside a corner relief): only the part with metal on both sides is bent"""
        g = s.child.poly.intersection(sbox(-1e5, -1e-6, 1e5, 0.02))
        if g.is_empty: raise ValueError('bend %s: its flange does not start on the bend line' % s.name)
        c0, _, c1, _ = g.bounds
        q, u, v = s.q, s.u, s.v; band = Polygon([tuple(q - 1e5 * u - 0.02 * v), tuple(q + 1e5 * u - 0.02 * v), tuple(q + 1e5 * u + 1e-6 * v), tuple(q - 1e5 * u + 1e-6 * v)])
        p = s.parent.poly.intersection(band)
        if p.is_empty: raise ValueError('bend %s: its parent does not reach the bend line' % s.name)
        a = [float((np.array(c) - q) @ u) for c in (p.exterior.coords if p.geom_type == 'Polygon' else [xy for gg in p.geoms for xy in gg.exterior.coords])]
        a0, a1 = max(c0, min(a)), min(c1, max(a))
        if a1 - a0 < 1.0: raise ValueError('bend %s: its two sides share only %.2f mm' % (s.name, a1 - a0))
        return float(a0), float(a1)

    def zone_solid(s):
        """the bend zone: the start tangent's cross-section (from a0 to a1, face 0 to face 1) turned about the bend's axis"""
        from OCP.BRepPrimAPI import BRepPrimAPI_MakeRevol
        from OCP.gp import gp_Ax1, gp_Pnt, gp_Dir
        a0, a1 = s.ext; t = s.parent.sheet.t; N = s.parent.en
        p = [s.Q + a0 * s.U, s.Q + a1 * s.U, s.Q + a1 * s.U + t * N, s.Q + a0 * s.U + t * N]
        f = cq.Face.makeFromWires(cq.Wire.makePolygon([V(*map(float, q)) for q in p], close=True))
        rv = BRepPrimAPI_MakeRevol(f.wrapped, gp_Ax1(gp_Pnt(*map(float, s.C)), gp_Dir(*map(float, s.k))), math.radians(s.deg), True).Shape()
        return cq.Shape.cast(rv)

    def strip(s):
        """the bend zone in the flat (shapely), and its centre line"""
        a0, a1 = s.ext; P = s.parent; q, u, v = s.q, s.u, s.v
        c = [q + a0 * u, q + a1 * u, q + a1 * u + s.ba * v, q + a0 * u + s.ba * v]
        poly = Polygon([tuple(P.flat_xy(*x)) for x in c]); m0, m1 = q + a0 * u + 0.5 * s.ba * v, q + a1 * u + 0.5 * s.ba * v
        return poly, (tuple(P.flat_xy(*m0)), tuple(P.flat_xy(*m1)))


class Flange:
    def __init__(s, sheet, name):
        s.sheet, s.name, s.poly, s.bends, s.via = sheet, name, None, [], None
        s.o = s.es = s.eh = s.en = None; s.F = None

    # ---- frames
    def p3(s, a, h, n=0.0): return s.o + a * s.es + h * s.eh + n * s.en
    def local(s, P): d = np.asarray(P, float) - s.o; return (float(d @ s.es), float(d @ s.eh))
    def depth(s, P): return float((np.asarray(P, float) - s.o) @ s.en)
    def flat_xy(s, a, h): A, B, O = s.F; return O + a * A + h * B
    def outline(s, poly):
        assert poly.is_valid and poly.geom_type == 'Polygon', 'flange %s: outline not one valid polygon' % s.name
        s.poly = poly; return s

    # ---- bends
    def bend(s, q, v, deg, up, name=''):
        c = Flange(s.sheet, name or '%s>%d' % (s.name, len(s.bends) + 1)); b = Bend(s, c, q, v, deg, up, c.name); c.via = b
        s.bends.append(b); s.sheet.flanges.append(c); s.sheet.bends.append(b); return c

    def bend_at(s, q_vs, v, deg, up, face=0, name=''):
        """the same, with q on the line of a virtual sharp of face 0 (or 1): where the two faces' planes meet"""
        t, r = s.sheet.t, s.sheet.r; rf = (r + t if up else r) if face == 0 else (r if up else r + t)
        return s.bend(np.asarray(q_vs, float) - setback(deg, rf) * _u(v), v, deg, up, name)

    def vs_offset(s, face=0):
        """for a flange made by a bend: how far its face's virtual sharp lies before its own h = 0 (its outline drawn from the virtual sharp: shift by -this)"""
        b = s.via; rf = b.r0 if face == 0 else b.r1; return setback(b.deg, rf)


class Sheet:
    def __init__(s, t, mat, r=None, k=None, name=''):
        s.t, s.mat, s.name = float(t), mat, name
        s.r = float(r if r is not None else RADIUS[(mat, float(t))]); s.k = float(K_FACTOR if k is None else k)
        s.flanges, s.bends, s.cuts3 = [], [], []

    def base(s, o, es, eh, name='base'):
        f = Flange(s, name); f.o = np.asarray(o, float); f.es = _u(es); f.eh = _u(eh); f.en = np.cross(f.es, f.eh)
        assert abs(f.es @ f.eh) < 1e-9, 'base axes not square'
        f.F = (np.array([1.0, 0.0]), np.array([0.0, 1.0]), np.zeros(2)); s.flanges.insert(0, f); return f

    def solid(s):
        """the folded part (one solid)"""
        t = s.t; pieces = []
        for f in s.flanges:
            assert f.poly is not None, 'flange %s has no outline' % f.name
            pl = cq.Plane(origin=V(*map(float, f.o)), xDir=V(*map(float, f.es)), normal=V(*map(float, f.en)))
            body = L._extrude_prof(cq.Workplane(pl), [tuple(p) for p in list(f.poly.exterior.coords)[:-1]], t)
            if f.poly.interiors:
                pl2 = cq.Plane(origin=V(*map(float, f.o - f.en)), xDir=V(*map(float, f.es)), normal=V(*map(float, f.en)))
                for ring in f.poly.interiors: body = body.cut(L._extrude_prof(cq.Workplane(pl2), [tuple(p) for p in list(ring.coords)[:-1]], t + 2.0))
            pieces.append(body)
        for b in s.bends:
            b.ext = b.extent(); pieces.append(b.zone_solid())
        sol = pieces[0].fuse(*pieces[1:], glue=True).clean()
        n = len(sol.Solids()); assert n == 1, 'sheet %s folds into %d pieces' % (s.name, n)
        return cq.Solid(sol.Solids()[0].wrapped) if sol.ShapeType() != 'Solid' else sol

    # ---- the flat pattern, from the finished solid (with every hole the part's code cut into it)
    def _section(s, solid, f, depth):
        o = f.o + depth * f.en
        pl = cq.Plane(origin=V(*map(float, o)), xDir=V(*map(float, f.es)), normal=V(*map(float, f.en)))
        polys = []
        for fc in cq.Workplane(pl).add(solid).section(0.0).faces().vals():
            vs, tri = fc.tessellate(0.01, 0.1)
            P = np.array([[v.x, v.y, v.z] for v in vs]) - o; uv = np.c_[P @ f.es, P @ f.eh]
            ps = [Polygon(uv[list(k)]) for k in tri]; ps = [p.buffer(0) for p in ps if p.area > 1e-9]
            if ps: polys.append(unary_union(ps))
        return unary_union(polys).buffer(1e-4, join_style=2).buffer(-1e-4, join_style=2) if polys else Polygon()

    def flat(s, solid):
        """(flat outline with its holes, [(bend, (p0, p1) centre line)]), in the base flange's (s, h)"""
        t = s.t; pieces = []
        for f in s.flanges:
            g = None
            for d in (0.1 * t, 0.5 * t, 0.9 * t):
                q = s._section(solid, f, d).intersection(f.poly)
                g = q if g is None else g.union(q)
            A, B, O = f.F; pieces.append(affinity.affine_transform(g, [A[0], B[0], A[1], B[1], O[0], O[1]]))
        lines = []
        for b in s.bends:
            st, cl = b.strip(); pieces.append(st); lines.append((b, cl))
        g = unary_union([p.buffer(1e-3, join_style=2) for p in pieces]).buffer(-1e-3, join_style=2)
        if g.geom_type != 'Polygon':
            gs = sorted(g.geoms, key=lambda q: -q.area); assert sum(q.area for q in gs[1:]) < 0.05, 'sheet %s: the flat pattern falls apart' % s.name; g = gs[0]
        return fit_rings(g), lines

    def pieces_flat(s):
        """each flange's outline and each bend strip in the flat, from the outlines alone (no holes): for the overlap check"""
        out = []
        for f in s.flanges:
            A, B, O = f.F; out.append(('flange ' + f.name, affinity.affine_transform(f.poly, [A[0], B[0], A[1], B[1], O[0], O[1]])))
        for b in s.bends:
            if b.ext is None: b.ext = b.extent()
            out.append(('bend ' + b.name, b.strip()[0]))
        return out


def fit_rings(g):
    """tidy a flat outline: no steps of a few thousandths"""
    ring = lambda r: [tuple(q) for q in list(r.coords)[:-1]]
    out = Polygon(ring(g.exterior), [ring(r) for r in g.interiors]).buffer(0)
    return out if out.geom_type == 'Polygon' else max(out.geoms, key=lambda q: q.area)


def write_dxf(path, flat, lines, sheet, title=''):
    """the flat pattern for the shop: outline and holes (lines + true arcs) on layer CUT, one centre line per bend on BEND_UP / BEND_DOWN
    (dashed), with its angle, direction and inside radius written beside it; units mm, 1:1"""
    import ezdxf
    doc = ezdxf.new('R2010'); doc.units = ezdxf.units.MM; msp = doc.modelspace()
    doc.layers.add('CUT', color=7); doc.layers.add('BEND_UP', color=1, linetype='DASHED'); doc.layers.add('BEND_DOWN', color=5, linetype='DASHED'); doc.layers.add('NOTES', color=3)
    x0, y0, _, _ = flat.bounds
    sh = lambda p: (float(p[0] - x0), float(p[1] - y0))
    for r in [flat.exterior] + list(flat.interiors):
        pts = [sh(q) for q in list(r.coords)[:-1]]; els = L.fit_profile(pts)
        if not els or L.off_outline(pts, els):
            msp.add_lwpolyline(pts, close=True, dxfattribs={'layer': 'CUT'}); continue
        if len(els) == 1 or all(e[0] == 'A' for e in els):
            cs = [L._circ3(*e[1:]) for e in els if e[0] == 'A']
            if cs and all(c is not None for c in cs) and max(abs(c[1] - cs[0][1]) for c in cs) < 0.01 and max(math.hypot(c[0][0] - cs[0][0][0], c[0][1] - cs[0][0][1]) for c in cs) < 0.01:
                msp.add_circle(cs[0][0], cs[0][1], dxfattribs={'layer': 'CUT'}); continue
        verts = []                                                                   # one closed polyline per cut path, its arcs as bulges: every path closes exactly (PCBWay: closed profiles only)
        for e in els:
            if e[0] == 'L': verts.append((e[1][0], e[1][1], 0.0)); continue
            (ux, uy), R = L._circ3(e[1], e[2], e[3]); a0, am, a1 = (math.atan2(p[1] - uy, p[0] - ux) for p in e[1:])
            ccw = ((am - a0) % (2 * math.pi)) <= ((a1 - a0) % (2 * math.pi))
            sweep = ((a1 - a0) % (2 * math.pi)) if ccw else -((a0 - a1) % (2 * math.pi))
            verts.append((e[1][0], e[1][1], math.tan(sweep / 4.0)))
        msp.add_lwpolyline(verts, format='xyb', close=True, dxfattribs={'layer': 'CUT'})
    for b, (p0, p1) in lines:
        lay = 'BEND_UP' if b.up else 'BEND_DOWN'; a, c = sh(p0), sh(p1); msp.add_line(a, c, dxfattribs={'layer': lay})
        m = ((a[0] + c[0]) / 2, (a[1] + c[1]) / 2); ang = math.degrees(math.atan2(c[1] - a[1], c[0] - a[0]))
        if ang > 90: ang -= 180
        if ang < -90: ang += 180
        msp.add_text('%s %.0f deg  R%g' % ('UP' if b.up else 'DOWN', b.deg, sheet.r), height=2.5, rotation=ang, dxfattribs={'layer': 'NOTES'}).set_placement(m)
    msp.add_text('%s  %g mm %s  inside R %g  K %.2f  (flat pattern for reference: the STEP is the master)' % (title, sheet.t, sheet.mat, sheet.r, sheet.k), height=3.0,
                 dxfattribs={'layer': 'NOTES'}).set_placement((0.0, -8.0))
    doc.saveas(path)


def check_dxf(path, flat):
    """read a written flat pattern back: every cut path closed, the same area and the same number of holes (0.1 %)"""
    import ezdxf
    from ezdxf import path as P_
    rings = []
    for e in ezdxf.readfile(path).modelspace():
        if e.dxf.layer != 'CUT': continue
        assert e.dxftype() in ('LWPOLYLINE', 'CIRCLE') and (e.dxftype() == 'CIRCLE' or e.closed), '%s: an open or unexpected cut path (%s)' % (path, e.dxftype())
        rings.append(Polygon([tuple(v)[:2] for v in P_.make_path(e).flattening(0.005)]))
    outer = max(rings, key=lambda q: q.area); area = outer.area - sum(q.area for q in rings if q is not outer)
    assert len(rings) - 1 == len(flat.interiors) and abs(area - flat.area) < 1e-3 * flat.area, '%s: %d holes, %.1f mm2 (the flat pattern: %d, %.1f)' % (path, len(rings) - 1, area, len(flat.interiors), flat.area)
    return area
