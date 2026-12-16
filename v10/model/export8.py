"""export8.py — V8: the viewer's meshes, exact masses, and every made part's files: STEP (all), DXF (flat cut parts: the exact outline, holes at their cut size) and STL
(printed parts), plus the whole board as one STEP. Grown from V7's export7.py.  python export8.py [--nostep]

Outputs (../out unless noted):
  parts.json          part list: body, BOM key, source, material, mass, CG, colour, instancing, ports
  viewer_meshes.bin   quantised triangle meshes + B-rep feature edges (riding pose, mm) for FOLDING_BOARD.html
  massprops.json      exact volumes / masses / CGs, per part and per body
  ../cad/step/*.step  one STEP per made part + the whole assembly; ../cad/dxf/*.dxf flat cut parts; ../cad/stl/*.stl printed parts
"""
import os, sys, json, math, time, struct, zlib
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cad8, cad8_base, cad8_bay
class _A: pass
A = _A(); A.build = cad8.build; A.PARTS = cad8_base.PARTS; A.FASTENERS = cad8_base.FASTENERS
import cadquery as cq
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.TopExp import TopExp_Explorer, TopExp
from OCP.TopAbs import TopAbs_FACE, TopAbs_EDGE, TopAbs_SOLID, TopAbs_REVERSED
from OCP.BRep import BRep_Tool
from OCP.TopLoc import TopLoc_Location
from OCP.TopoDS import TopoDS
from OCP.TopTools import TopTools_IndexedDataMapOfShapeListOfShape
from OCP.BRepAdaptor import BRepAdaptor_Surface, BRepAdaptor_Curve, BRepAdaptor_Curve2d
from OCP.BRepLProp import BRepLProp_SLProps
from OCP.GCPnts import GCPnts_TangentialDeflection
from OCP.GProp import GProp_GProps
from OCP.BRepGProp import BRepGProp

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, '..', 'out')
STEP_DIR = os.path.join(HERE, '..', 'cad', 'step')
DXF_DIR = os.path.join(HERE, '..', 'cad', 'dxf')
STL_DIR = os.path.join(HERE, '..', 'cad', 'stl')
FLAT_DIR = os.path.join(HERE, '..', 'cad', 'flat')          # (4 Dec) bent parts' flat patterns: outline, holes, one centre line per bend (sheet8)

# g / cm3 (printed parts at their real effective density)
DENSITY = dict(al6063=2.70, st235=7.85, dyneema=0.97, s355=7.85, s700=7.85, ss201=7.93, ss304=7.93, ptfe=2.2, al5052=2.68, al6061=2.70, al6082=2.70, al7075=2.81, steel=7.85, stainless=7.90, pa12=1.01, tpu=1.21, pom=1.41, rubber=1.10, wire=3.0, g10=1.85, pmma=1.18, pa6=1.13)
PROC = {   # every made part from one shop that ships worldwide: PCBWay (30 Nov)
    'LASER': 'cut flat by PCBWay (sheet metal; threads tapped, countersinks cut)', 'LASER+BEND': 'cut and bent by PCBWay (sheet metal; nuts pressed in)', 'PRINT': '3D-printed by PCBWay (PA12)'}


def source_of(p):
    pr = (p.proc or '').upper()
    if pr == 'SUBPART': return 'SUB'                        # a piece of another part (the spring's legs / coil segments): no list line of its own
    if 'REUSE' in pr: return 'REUSE'
    if pr.startswith(('LASER', 'WATERJET')) or pr in ('TURN', 'CNC') or pr.startswith('PRINT'): return 'MAKE'
    return 'BUY'

# ------------------------------------------------------------------------------------------ tessellation
def face_tris(face, lin, ang):
    loc = TopLoc_Location()
    tri = BRep_Tool.Triangulation_s(face, loc)
    if tri is None: return None, None
    trsf = loc.Transformation()
    nb = tri.NbNodes()
    pts = np.empty((nb, 3))
    for i in range(1, nb + 1):
        p = tri.Node(i).Transformed(trsf); pts[i - 1] = (p.X(), p.Y(), p.Z())
    nt = tri.NbTriangles()
    tt = np.empty((nt, 3), dtype=np.int64)
    rev = face.Orientation() == TopAbs_REVERSED
    for i in range(1, nt + 1):
        a, b, c = tri.Triangle(i).Get()
        tt[i - 1] = (a - 1, c - 1, b - 1) if rev else (a - 1, b - 1, c - 1)
    return pts, tt

def tess_viewer(shape, lin, ang):
    """per-face meshes (sharp between faces, smooth inside a face): positions, normals, triangles"""
    sh = shape.wrapped
    BRepMesh_IncrementalMesh(sh, lin, False, ang, True)
    P_, N_, T_ = [], [], []
    n0 = 0
    exp = TopExp_Explorer(sh, TopAbs_FACE)
    while exp.More():
        f = TopoDS.Face_s(exp.Current())
        pts, tt = face_tris(f, lin, ang)
        if pts is not None and len(tt):
            v0, v1, v2 = pts[tt[:, 0]], pts[tt[:, 1]], pts[tt[:, 2]]
            fn = np.cross(v1 - v0, v2 - v0)
            vn = np.zeros_like(pts)
            for k in range(3): np.add.at(vn, tt[:, k], fn)
            l = np.linalg.norm(vn, axis=1, keepdims=True); l[l == 0] = 1
            P_.append(pts); N_.append(vn / l); T_.append(tt + n0); n0 += len(pts)
        exp.Next()
    if not P_: return np.zeros((0, 3)), np.zeros((0, 3)), np.zeros((0, 3), dtype=np.int64)
    return np.vstack(P_), np.vstack(N_), np.vstack(T_)

def face_normal_at_edge(e, f):
    try:
        c2 = BRepAdaptor_Curve2d(e, f)
        uv = c2.Value(0.5 * (c2.FirstParameter() + c2.LastParameter()))
        pr = BRepLProp_SLProps(BRepAdaptor_Surface(f), uv.X(), uv.Y(), 1, 1e-6)
        if not pr.IsNormalDefined(): return None
        n = pr.Normal()
        v = np.array([n.X(), n.Y(), n.Z()])
        return -v if f.Orientation() == TopAbs_REVERSED else v
    except Exception:
        return None

def feature_edges(shape, lin, ang, smooth_deg=14.0):
    """B-rep edges as polylines, skipping seams and edges between tangent faces (the CAD 'visible edges' look)"""
    sh = shape.wrapped
    emap = TopTools_IndexedDataMapOfShapeListOfShape()
    TopExp.MapShapesAndAncestors_s(sh, TopAbs_EDGE, TopAbs_FACE, emap)
    out = []
    cos_s = math.cos(smooth_deg * math.pi / 180)
    for i in range(1, emap.Extent() + 1):
        e = TopoDS.Edge_s(emap.FindKey(i))
        if BRep_Tool.Degenerated_s(e): continue
        fl = [TopoDS.Face_s(x) for x in emap.FindFromIndex(i)]
        if len(fl) >= 2:
            if fl[0].IsSame(fl[1]): continue                      # seam of a closed surface
            n1, n2 = face_normal_at_edge(e, fl[0]), face_normal_at_edge(e, fl[1])
            if n1 is not None and n2 is not None and float(np.dot(n1, n2)) > cos_s: continue
        try:
            c = BRepAdaptor_Curve(e)
            d = GCPnts_TangentialDeflection(c, ang, lin)
            pts = [d.Value(k) for k in range(1, d.NbPoints() + 1)]
            out.append(np.array([(p.X(), p.Y(), p.Z()) for p in pts]))
        except Exception:
            pass
    return out

def tess_solids_watertight(shape, lin, ang):
    """one closed, vertex-merged triangle mesh per solid (for manifold booleans)"""
    sh = shape.wrapped
    BRepMesh_IncrementalMesh(sh, lin, False, ang, True)
    out = []
    sx = TopExp_Explorer(sh, TopAbs_SOLID)
    while sx.More():
        so = sx.Current()
        Pp, Tt, n0 = [], [], 0
        fx = TopExp_Explorer(so, TopAbs_FACE)
        while fx.More():
            f = TopoDS.Face_s(fx.Current())
            pts, tt = face_tris(f, lin, ang)
            if pts is not None and len(tt):
                Pp.append(pts); Tt.append(tt + n0); n0 += len(pts)
            fx.Next()
        if Pp:
            pts = np.vstack(Pp); tt = np.vstack(Tt)
            key = np.round(pts * 2e4).astype(np.int64)                  # merge coincident nodes (0.05 um grid)
            _, inv, = np.unique(key, axis=0, return_inverse=True)[0:2]
            uniq, first = np.unique(inv, return_index=True)
            vp = pts[first]
            tt = inv.reshape(-1)[tt]
            good = (tt[:, 0] != tt[:, 1]) & (tt[:, 1] != tt[:, 2]) & (tt[:, 0] != tt[:, 2])
            out.append((vp.astype(np.float64), tt[good].astype(np.int64)))
        sx.Next()
    return out


# ------------------------------------------------------------------------------------------ mass properties
def massprops(p):
    if p.mass is not None:                                  # the personal kit's parts and bought parts: catalogue / weighed mass
        c = p.shape.Center()
        return dict(mass_g=round(p.mass * 1000, 1), cg=[round(c.x, 2), round(c.y, 2), round(c.z, 2)], how='given')
    props = GProp_GProps()
    BRepGProp.VolumeProperties_s(p.shape.wrapped, props)
    vol = props.Mass()                                      # mm3
    c = props.CentreOfMass()
    mat = p.mat or ('wire' if p.bom == 'wiring' else 'steel')
    rho = DENSITY[mat]
    return dict(mass_g=round(vol * rho / 1000.0, 2), vol_mm3=round(vol, 1), cg=[round(c.X(), 2), round(c.Y(), 2), round(c.Z(), 2)], how='B-rep x %s %.2f g/cm3' % (mat, rho))


# ------------------------------------------------------------------------------------------ main
def view_frame(q):
    """how a plate's drawing shows it (drawings8.flat_sheet), so its DXF is the same picture: front face (+w) towards you, long side across, 0,0 at the lower left corner: (origin, x direction, normal)"""
    x0, y0, x1, y1 = q.flat().bounds
    if (y1 - y0) > (x1 - x0): return q.pt(x1, y0), q.ev, q.ew                            # long side upright: turned by a quarter (x = v - y0, y = x1 - u)
    return q.pt(x0, y0), q.eu, q.ew


def bent_frame(shape):
    """how a bent part's drawing shows it (drawings8.bent_sheet, view A): its biggest flat face towards you, long side across: (origin at its lower left corner, x direction, normal)"""
    f0 = max((f for f in shape.Faces() if f.geomType() == 'PLANE'), key=lambda f: f.Area()); n = f0.normalAt(); n = np.array([n.x, n.y, n.z]); n /= np.linalg.norm(n)
    k = int(np.argmax(np.abs(n))); n = -n if n[k] < 0 else n; ref = np.array([0, 0, 1.0]) if abs(n[2]) < 0.9 else np.array([1.0, 0, 0]); u = np.cross(ref, n); u /= np.linalg.norm(u); v = np.cross(n, u)
    P = np.array([x.toTuple() for x in shape.Vertices()])
    if np.ptp(P @ v) > np.ptp(P @ u): u, v = v, -u
    return u * (P @ u).min() + v * (P @ v).min() + n * (P @ n).min(), u, n


def laid_flat(shape, frame):
    """the part as its drawing shows it, at 0,0,0 (x across, y up, z towards you), instead of at its place and angle in the board: a shop reads sizes and the thickness from it"""
    o, x, n = (cq.Vector(*[float(k) for k in q]) for q in frame)
    return cq.Plane(origin=o, xDir=x, normal=n).toLocalCoords(shape)


def flat_section(shape, frame=None):
    """v6: section a flat part in ITS OWN plane (the largest planar face's normal), on a workplane whose XY is that plane, so the DXF is
    the true cut outline even for inclined or horizontal plates (head plates, hatch, rings). The outline is the UNION of sections at 7
    depths through the thickness: a countersink never widens a hole in the DXF, every hole comes out at its narrowest (through-cut) size."""
    planar = [f for f in shape.Faces() if f.geomType() == 'PLANE']
    if planar:
        f0 = max(planar, key=lambda f: f.Area())
        n = f0.normalAt(); n = cq.Vector(n.x, n.y, n.z).normalized()
    else:                                             # plates built through transformGeometry come back as B-spline faces: use the thin bbox axis
        bb_ = shape.BoundingBox(); ext = [bb_.xlen, bb_.ylen, bb_.zlen]; k_ = int(np.argmin(ext)); n = cq.Vector(*[1.0 if i == k_ else 0.0 for i in range(3)])
        f0 = max(shape.Faces(), key=lambda f: f.Area())
    if frame is not None: n = cq.Vector(*[float(k) for k in frame[2]]).normalized()
    d = [v.toTuple() for v in shape.Vertices()]
    t = [n.x * a + n.y * b + n.z * c for (a, b, c) in d]
    lo, hi = min(t), max(t); mid = 0.5 * (lo + hi)
    c0 = f0.Center(); cn = n.x * c0.x + n.y * c0.y + n.z * c0.z
    ref = cq.Vector(0, 0, 1) if abs(n.z) < 0.9 else cq.Vector(1, 0, 0)
    xd = ref.cross(n).normalized()
    if frame is not None: xd = cq.Vector(*[float(k) for k in frame[1]]).normalized(); c0 = cq.Vector(*[float(k) for k in frame[0]]); cn = n.x * c0.x + n.y * c0.y + n.z * c0.z
    def plane_at(level):
        off = level - cn
        return cq.Plane(origin=cq.Vector(c0.x + n.x * off, c0.y + n.y * off, c0.z + n.z * off), xDir=xd, normal=n)
    faces = []
    for fr in (0.04, 0.2, 0.35, 0.5, 0.65, 0.8, 0.96):
        lvl = lo + fr * (hi - lo)
        for f in cq.Workplane(plane_at(lvl)).add(shape).section(0.0).faces().vals():
            faces.append(f.translate(n * (mid - lvl)))
    u = faces[0]
    for f in faces[1:]:
        u = u.fuse(f)
    u = u.clean()
    wp = cq.Workplane(plane_at(mid))
    return wp.add(u), wp


def variant_dump(path):
    """(child process, REAR_PLATES set) every rear-half part of this build as plain data: what the parent needs to show it as a variant in the viewer"""
    import pickle
    A.build(); out = {}
    for p in A.PARTS:
        if p.body not in ('rear', 'rwheel'): continue
        b = p.shape.BoundingBox(); r = dict(id=p.id, name=p.name, body=p.body, bom=p.bom, src=source_of(p), mat=p.mat, color=[round(c, 3) for c in (p.color or (0.6, 0.6, 0.6))], coll=p.coll, flex=p.flex,
                                             file=p.file, note=p.note, ports=p.ports, allow=p.allow, proc=p.proc, vol=float(p.shape.Volume()), bb=[b.xmin, b.ymin, b.zmin, b.xmax, b.ymax, b.zmax], mass=massprops(p))
        if p.proto:
            m = p.loc.wrapped.Transformation(); r['proto'] = p.proto; r['m'] = [round(m.Value(i, j), 6) for i in (1, 2, 3) for j in (1, 2, 3, 4)]
        else:
            lin = 0.04 if p.bom in ('igus12', 'magnet', 'spacer') else 0.06
            r['mesh'] = tess_viewer(p.shape, lin, 0.28) + (feature_edges(p.shape, lin, 0.28) if not p.flex and p.bom not in ('foam', 'wiring') else [],)
        out[p.id] = r
    pickle.dump(out, open(path, 'wb'))


def catalog_instance(shape, family, prototypes):
    """Recover a placed catalog part's transform only if its solid matches exactly one native prototype."""
    matches = []
    for key, prototype in prototypes.items():
        if not key.startswith(family + '_M') or abs(shape.Volume() - prototype.Volume()) > 1e-6:
            continue
        pose = shape.location() * prototype.location().inverse
        candidate = prototype.moved(pose)
        if (candidate.Center() - shape.Center()).Length > 1e-5:
            continue
        residual = candidate.cut(shape).Volume() + shape.cut(candidate).Volume()
        if not math.isfinite(residual) or abs(residual) > 1e-6:
            continue
        transform = pose.wrapped.Transformation()
        matches.append((key, [round(transform.Value(r, c), 6) for r in (1, 2, 3) for c in (1, 2, 3, 4)]))
    if len(matches) != 1:
        raise ValueError(f'Could not identify one matching catalog prototype for {family}: {len(matches)} matches.')
    return matches[0]


def kit_fastener_record(key, shape, model, prototypes):
    """Describe the public wall hardware with the same axes and mating hardware as the base kit."""
    _, role, _ = key.split('_')
    family = {'screw': 'bhcs', 'nut': 'nyloc', 'washer': 'washer'}[role]
    proto, transform = catalog_instance(shape, family, prototypes)
    mates = {'pub_' + other for pair in model.TOUCH if key in pair for other in pair if other != key}
    mates.update(other for part, other in model.TOUCH_CAD if part == key)
    return dict(proto=proto, m=transform, allow=sorted(mates))


def extra_parts(parts, push_mesh, protos):
    """the viewer's two switches (V9): parts of the plain rear plates (rear='plain'; the frame's own versions get rear='frame') and the public kit's parts (kit='public'; the parts of
    the personal kit it replaces get kit='mine'). They are not part of the board's mass or parts list"""
    import pickle, subprocess, tempfile
    import cad8_public as PK                                         # (its parts, wires, names and which of the personal kit they replace)
    recs, tags = [], {}
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, 'plain.pkl'); subprocess.run([sys.executable, os.path.abspath(__file__), '--variant', f], env=dict(os.environ, REAR_PLATES='plain'), check=True, stdout=subprocess.DEVNULL)
        plain = pickle.load(open(f, 'rb'))
    main = {p.id: p for p in parts if p.body in ('rear', 'rwheel')}
    def same(p, r):
        b = p.shape.BoundingBox(); return abs(p.shape.Volume() - r['vol']) < 0.5 and max(abs(a - c) for a, c in zip([b.xmin, b.ymin, b.zmin, b.xmax, b.ymax, b.zmax], r['bb'])) < 0.05
    for i, r in plain.items():
        if i in main and same(main[i], r): continue
        if i in main: tags.setdefault(i, {})['rear'] = 'frame'
        rec = {k: r[k] for k in ('name', 'body', 'bom', 'src', 'mat', 'color', 'coll', 'flex', 'file', 'note', 'ports', 'allow', 'proc')}; rec.update(id=i + '@plain' if i in main else i, rear='plain', make=PROC.get(r['proc']))
        if 'proto' in r:
            if r['proto'] not in protos:
                sh = A.FASTENERS[r['proto']]; protos[r['proto']] = push_mesh(*tess_viewer(sh, 0.03, 0.35), feature_edges(sh, 0.03, 0.35), 'fastener ' + r['proto'])
            rec.update(proto=r['proto'], m=r['m'])
        else: rec['mesh'] = push_mesh(*r['mesh'], i + ' (plain)')
        rec.update(r['mass']); recs.append(rec)
    for i in main:
        if i not in plain: tags.setdefault(i, {})['rear'] = 'frame'
    for p in parts:
        if PK.mine(p): tags.setdefault(p.id, {})['kit'] = 'stress'          # (the stress model's front panel)
    COLS = dict(pack=(0.16, 0.20, 0.30), tray=(0.85, 0.85, 0.80), ctrl=(0.18, 0.19, 0.21), pad=(0.92, 0.92, 0.92), switch=(0.30, 0.31, 0.33), xt60=(0.95, 0.78, 0.10), bal=(0.94, 0.94, 0.94), foam=(0.28, 0.28, 0.28))
    import cad8_bay as bay
    panel=bay.front_panel(public=True)
    rec=dict(id=panel.id,name=panel.name,body=panel.body,bom=panel.bom,src='MAKE',mat=panel.mat,color=panel.color,
             coll=True,flex=False,file=panel.file,note='',ports=[],allow=panel.allow,make=PROC[panel.proc],proc=panel.proc,kit='public')
    rec.update(massprops(panel))
    rec['mesh']=push_mesh(*tess_viewer(panel.shape,0.06,0.28),feature_edges(panel.shape,0.06,0.28),panel.id)
    recs.append(rec)
    for k, sh in PK.parts().items():
        kind = k.split('_')[0]; b = sh.BoundingBox()
        rec = dict(id='pub_' + k, name=PK.NAMES.get(k, k) if hasattr(PK, 'NAMES') else k, body='rear', bom='public_' + kind, src='PUBLIC', mat=None, color=list(COLS.get(kind, (0.6, 0.6, 0.6))), coll=True, flex=False, file=None,
                   note='', ports=[], allow=[], make=None, proc='PUBLIC', kit='public', mass_g=None, cg=[round((b.xmin + b.xmax) / 2, 1), round((b.ymin + b.ymax) / 2, 1), round((b.zmin + b.zmax) / 2, 1)])
        if k.startswith('sidefix_'):
            rec.update(kit_fastener_record(k, sh, PK, A.FASTENERS))
        if k=='carrier':
            p=bay.charge_carrier()
            rec.update(src='MAKE',file=p.file,proc=p.proc,mat=p.mat,make=PROC[p.proc],color=p.color,**massprops(p))
        if k=='btnguard':          # (9 Dec, option 1) the printed guard round the Ubox's latching button: made, like the carrier
            p=PK.button_guard_part()
            rec.update(src='MAKE',file=p.file,proc=p.proc,mat=p.mat,make=PROC[p.proc],color=p.color,**massprops(p))
        if 'proto' not in rec:
            rec['mesh'] = push_mesh(*tess_viewer(sh, 0.06, 0.28), feature_edges(sh, 0.06, 0.28), rec['id'])
        recs.append(rec)
    if hasattr(PK, 'harness'):
        for h in PK.harness():
            b = h['shape'].BoundingBox(); rec = dict(id='pub_' + h['id'], name=h['name'], body='rear', bom='wiring', src='PUBLIC', mat=None, color=list(h.get('color', (0.1, 0.1, 0.1))), coll=False, flex=True, file=None,
                                                     note='', ports=[], allow=[], make=None, proc='PUBLIC', kit='public', mass_g=None, cg=[round((b.xmin + b.xmax) / 2, 1), round((b.ymin + b.ymax) / 2, 1), round((b.zmin + b.zmax) / 2, 1)])
            if h.get('pts'):
                rec['harness_source'] = {k:v for k,v in h.items() if k != 'shape'}
            rec['mesh'] = push_mesh(*tess_viewer(h['shape'], 0.06, 0.28), [], rec['id']); recs.append(rec)
    print('viewer switches: %d plain-plate parts, %d public-kit parts, %d of the personal kit tagged' % (sum(r.get('rear') == 'plain' for r in recs), sum(r.get('kit') == 'public' for r in recs), sum('kit' in t for t in tags.values())))
    return recs, tags

def main(step=True):
    t0 = time.time()
    A.build()
    os.makedirs(OUT, exist_ok=True); [os.makedirs(d_, exist_ok=True) for d_ in (STEP_DIR, DXF_DIR, STL_DIR, FLAT_DIR)]
    parts = A.PARTS
    print('built %d parts in %.1fs' % (len(parts), time.time() - t0))

    # ---------- viewer meshes (prototypes for instanced fasteners) ----------
    LIN, ANG = 0.06, 0.28
    protos, meshes, manifest = {}, [], []
    blob = bytearray()
    # Position quantum. int16 holds +-32767 steps: the old fixed 1/30 mm reached only +-1092 mm, and the front wheel (axle x 1119, tyre to x 1219),
    # the knuckle and the swivel were silently flattened onto x 1092 in the page (found 28 Nov). The quantum now follows the board's real extent
    # (fasteners are instanced: only their local prototype is quantised), and a mesh that would still clip stops the export.
    ext = 0.0
    for p in parts:
        bb = (A.FASTENERS[p.proto] if p.proto else p.shape).BoundingBox()
        ext = max(ext, abs(bb.xmin), abs(bb.xmax), abs(bb.ymin), abs(bb.ymax), abs(bb.zmin), abs(bb.zmax))
    QS = 1.0 / math.floor(32767 / (1.03 * ext))      # mm per step
    print('viewer position quantum 1/%d mm: range +-%.0f mm, board extent %.0f mm' % (round(1 / QS), 32767 * QS, ext))

    def quant(a, what):
        q = np.round(np.asarray(a, dtype=float) / QS)
        if q.size and np.abs(q).max() > 32767:
            raise ValueError('viewer mesh of %s does not fit the int16 range (+-%.0f mm)' % (what, 32767 * QS))
        return q.astype('<i2')

    def push_mesh(pos, nrm, tri, edges, what):
        off = len(blob)
        pos_q = quant(pos, what)
        nrm_q = np.clip(np.round(nrm * 127), -127, 127).astype('i1')
        big = len(pos) > 65535
        idx = tri.astype('<u4' if big else '<u2')
        ed = []
        for pl in edges:
            ed.append(quant(pl, what + ' (edges)'))
        ecount = np.array([len(q) for q in ed], dtype='<u2') if ed else np.zeros(0, dtype='<u2')
        for arr in (pos_q, nrm_q, idx):
            b = arr.tobytes(); blob.extend(b); blob.extend(b'\0' * ((-len(b)) % 4))
        b = ecount.tobytes(); blob.extend(b); blob.extend(b'\0' * ((-len(b)) % 4))
        for q in ed:
            b = q.tobytes(); blob.extend(b)
        blob.extend(b'\0' * ((-len(blob)) % 4))
        return dict(off=off, nv=int(len(pos)), nt=int(len(tri)), big=bool(big), ne=int(len(ed)), nep=int(sum(len(q) for q in ed)))

    mp_all = []
    harness_sources = {'w_'+w['id']:w for w in cad8_bay.WIRES if w.get('pts')}
    for p in parts:
        rec = dict(id=p.id, name=p.name, body=p.body, bom=p.bom, src=source_of(p), mat=p.mat, color=[round(c, 3) for c in (p.color or (0.6, 0.6, 0.6))],
                   coll=p.coll, flex=p.flex, file=p.file, note=p.note, ports=p.ports, allow=p.allow, make=PROC.get(p.proc), proc=p.proc)
        if p.proto:
            if p.proto not in protos:
                sh = A.FASTENERS[p.proto]
                pos, nrm, tri = tess_viewer(sh, 0.03, 0.35)
                ed = feature_edges(sh, 0.03, 0.35)
                protos[p.proto] = push_mesh(pos, nrm, tri, ed, 'fastener ' + p.proto)
            m = p.loc.wrapped.Transformation()
            rec['proto'] = p.proto
            rec['m'] = [round(m.Value(r, c), 6) for r in (1, 2, 3) for c in (1, 2, 3, 4)]
        else:
            lin = 0.04 if p.bom in ('igus12', 'magnet', 'spacer') else LIN
            pos, nrm, tri = tess_viewer(p.shape, lin, ANG)
            ed = feature_edges(p.shape, lin, ANG) if not p.flex and p.bom not in ('foam', 'wiring') else []
            rec['mesh'] = push_mesh(pos, nrm, tri, ed, p.id)
        if p.id in harness_sources:
            rec['harness_source'] = dict(harness_sources[p.id], id=p.id, allow=list(p.allow or ()))
        mpp = massprops(p)
        rec.update(mpp)
        mp_all.append(dict(id=p.id, body=p.body, bom=p.bom, **mpp))
        manifest.append(rec)
    if os.environ.get('REAR_PLATES', 'mount') == 'mount':
        extra, tags = extra_parts(parts, push_mesh, protos)
        for rec in manifest: rec.update(tags.get(rec['id'], {}))
        manifest.extend(extra)
    print('viewer meshes %.1f MB raw in %.1fs' % (len(blob) / 1e6, time.time() - t0))
    with open(os.path.join(OUT, 'viewer_meshes.bin'), 'wb') as f: f.write(blob)
    json.dump(dict(qs=QS, protos=protos, parts=manifest, wires=cad8_bay.WIRES), open(os.path.join(OUT, 'parts.json'), 'w'), indent=0)
    import fea8                                                          # each structural part's fingerprint: the page shows only the stress results of this very design
    json.dump({h: fea8.prints({n: sh for n, sh, _ in fea8.bodies(h)}) for h in ('rear', 'front')}, open(os.path.join(OUT, 'design_prints.json'), 'w'), indent=0)

    # ---------- mass properties ----------
    bodies = {}
    for r in mp_all:
        b = bodies.setdefault(r['body'], dict(mass_g=0.0, m=np.zeros(3)))
        b['mass_g'] += r['mass_g']; b['m'] += np.array(r['cg']) * r['mass_g']
    tot = sum(b['mass_g'] for b in bodies.values())
    cg = sum(b['m'] for b in bodies.values()) / tot
    out = dict(total_g=round(tot, 1), cg_riding=[round(v, 1) for v in cg],
               bodies={k: dict(mass_g=round(v['mass_g'], 1), cg=[round(x, 1) for x in v['m'] / v['mass_g']] if v['mass_g'] else None) for k, v in bodies.items()},
               parts=mp_all)
    json.dump(out, open(os.path.join(OUT, 'massprops.json'), 'w'), indent=1, allow_nan=False)
    print('mass %.2f kg, CG %s' % (tot / 1000, out['cg_riding']))

    if step:
        export_manufacturing(parts)


def export_manufacturing(parts):
    t0=time.time()
    import cad8_bay as bay
    import cad8_public as _PK
    manufactured = [*parts, bay.front_panel(public=True), bay.charge_carrier(), _PK.button_guard_part()]          # (9 Dec: and the public button guard)
    made = {}
    for p in manufactured:
        if source_of(p) == 'MAKE' and p.file and p.file not in made:
            made[p.file] = p
    for fn, p in made.items():
        q = next((x for x in cad8_base.PLATES if x.id == p.id), None); frame = view_frame(q) if p.proc == 'LASER' and q is not None else bent_frame(p.shape) if p.proc == 'LASER+BEND' else None
        cq.exporters.export(p.shape if frame is None else laid_flat(p.shape, frame), os.path.join(STEP_DIR, fn + '.step'))
    # DXF of the flat laser parts (plates cut from one outline: rails, drive plates, leaves, kick rail): section at mid-thickness
    nd = 0
    for fn, p in made.items():
        if p.proc == 'PRINT': cq.exporters.export(cq.Workplane(obj=p.shape), os.path.join(STL_DIR, fn + '.stl'), tolerance=0.02, angularTolerance=0.1); continue
        if p.proc != 'LASER': continue                                                           # flat parts: a DXF besides the STEP
        try:
            q = next((x for x in cad8_base.PLATES if x.id == p.id), None)
            sec, wp = flat_section(p.shape, view_frame(q) if q is not None else None)
            cq.exporters.export(sec, os.path.join(DXF_DIR, fn + '.dxf'))
            nd += 1
        except Exception as e:
            print('dxf failed', fn, e); raise
    print('DXF: %d flat cut parts; STL: %d printed parts' % (nd, sum(p.proc == 'PRINT' for p in made.values())))
    import sheet8                                                                                # (4 Dec) every bent part's flat pattern, from its finished solid
    nf_ = 0
    for fn, p in made.items():
        if p.proc != 'LASER+BEND': continue
        assert getattr(p, 'sheet', None) is not None, '%s: a bent part without a flat pattern (sheet8)' % fn
        fl_, lines_ = p.sheet.flat(p.shape); f_ = os.path.join(FLAT_DIR, fn + '_flat.dxf'); sheet8.write_dxf(f_, fl_, lines_, p.sheet, fn); sheet8.check_dxf(f_, fl_); nf_ += 1          # (read back: closed, the same area and holes)
    print('flat patterns: %d bent parts' % nf_)
    assy = cq.Assembly(name='folding_board_v8')
    for p in parts:
        c = p.color or (0.6, 0.6, 0.6)
        assy.add(p.shape, name=p.id, color=cq.Color(c[0], c[1], c[2]))
    assy.save(os.path.join(STEP_DIR, 'folding_board_v8_assembly.step'))
    now = {p.file for p in manufactured if p.file}                      # files of parts that are no longer in the design must not stay here: someone could order one
    flat = {p.file for p in parts if p.proc == 'LASER'}; old = []
    bentf = {p.file + '_flat' for p in manufactured if p.proc == 'LASER+BEND'}
    for d_, ok in ((STEP_DIR, now | {'folding_board_v8_assembly'}), (DXF_DIR, flat), (STL_DIR, {p.file for p in manufactured if p.proc == 'PRINT'} | {'public_pack_tray'}), (FLAT_DIR, bentf)):
        for f_ in os.listdir(d_):
            if os.path.splitext(f_)[0] not in ok and f_.endswith(('.step', '.dxf', '.stl')): os.remove(os.path.join(d_, f_)); old.append(f_)
    if old: print('removed files of parts that are no longer in the design: %s' % ', '.join(sorted(old)))
    print('STEP: %d made parts + assembly, %.1fs' % (len(made), time.time() - t0))

if __name__ == '__main__':
    if '--variant' in sys.argv: variant_dump(sys.argv[sys.argv.index('--variant') + 1])
    else: main(step='--nostep' not in sys.argv)
