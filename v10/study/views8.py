"""views8.py — pictures of the V8 CAD in any pose (kin8), rendered offscreen with VTK.
  python views8.py mesh                 builds the CAD once and keeps its meshes in ../out/view_parts.pkl
  python views8.py shots <folder>       renders the standard set of pictures from them"""
import sys, os, pickle, math
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', 'model'))
CACHE = os.path.join(HERE, '..', 'out', 'view_parts.pkl'); FONTS = os.path.join(HERE, '..', '..', 'v7', 'study', 'fonts')


def make_mesh():
    import cad8, collide8 as C, kin8
    import cad8_mid as MID, cad8_latch as LATCH
    cad8.build(); P = []
    for p in cad8.B.PARTS:
        sols = C.tess(p.shape, 0.12, 0.35)
        if sols: P.append(dict(id=p.id, name=p.name, body=p.body, bom=p.bom, color=p.color or (0.6, 0.6, 0.62), sols=[(v.astype(np.float32), t.astype(np.int32)) for v, t in sols]))
    pickle.dump(dict(parts=P, lock=(tuple(MID.LOCK_A), MID.LK['rel'], MID.LOCK_TWIST), latch=(LATCH.LT['travel'], LATCH.LT['moves'])), open(CACHE, 'wb')); print(len(P), 'parts ->', CACHE)


def load():
    import kin8
    d = pickle.load(open(CACHE, 'rb')); kin8.set_lock(*d['lock']); kin8.set_latch(*d['latch']); return d['parts'], kin8


def polydata(parts):
    import vtk
    from vtk.util.numpy_support import numpy_to_vtk, numpy_to_vtkIdTypeArray
    V_, T_, n = [], [], 0
    for v, t in parts: V_.append(v); T_.append(t + n); n += len(v)
    v, t = np.vstack(V_), np.vstack(T_); pts = vtk.vtkPoints(); pts.SetData(numpy_to_vtk(v.astype(np.float32), deep=True))
    cells = vtk.vtkCellArray(); cells.SetData(numpy_to_vtkIdTypeArray(np.arange(0, 3 * len(t) + 1, 3, dtype=np.int64), deep=True), numpy_to_vtkIdTypeArray(t.astype(np.int64).ravel(), deep=True))
    pd = vtk.vtkPolyData(); pd.SetPoints(pts); pd.SetPolys(cells); return pd


def render(parts, T, cam, out, size=(1800, 1100), hide=(), only=None, ghost=(), zoom=1.0, bg=(1, 1, 1), near=None):
    """cam = (looking direction, up, focus point or None, height of the picture in mm or None)"""
    import vtk
    ren = vtk.vtkRenderer(); ren.SetBackground(*bg); ren.SetUseDepthPeeling(True); ren.SetMaximumNumberOfPeels(8)
    hid = lambda p: any(p['id'].startswith(h) for h in hide) or (only is not None and not only(p))
    for p in parts:
        if hid(p): continue
        pd = polydata(p['sols']); tr = vtk.vtkTransform(); M = T[p['body']]; tr.SetMatrix([float(v) for v in M.ravel()])
        tf = vtk.vtkTransformPolyDataFilter(); tf.SetInputData(pd); tf.SetTransform(tr)
        nm = vtk.vtkPolyDataNormals(); nm.SetInputConnection(tf.GetOutputPort()); nm.SetFeatureAngle(28.0); nm.SplittingOn()
        mp = vtk.vtkPolyDataMapper(); mp.SetInputConnection(nm.GetOutputPort()); mp.ScalarVisibilityOff()
        a = vtk.vtkActor(); a.SetMapper(mp); pr = a.GetProperty(); pr.SetColor(*[float(c) for c in p['color']]); pr.SetAmbient(0.28); pr.SetDiffuse(0.72); pr.SetSpecular(0.18); pr.SetSpecularPower(25)
        see = any(p['id'].startswith(g) for g in ghost)
        if see: pr.SetOpacity(0.13)
        ren.AddActor(a)
        fe = vtk.vtkFeatureEdges(); fe.SetInputConnection(tf.GetOutputPort()); fe.SetFeatureAngle(28.0); fe.BoundaryEdgesOff(); fe.NonManifoldEdgesOff(); fe.ManifoldEdgesOff(); fe.ColoringOff()
        em = vtk.vtkPolyDataMapper(); em.SetInputConnection(fe.GetOutputPort()); em.ScalarVisibilityOff(); ea = vtk.vtkActor(); ea.SetMapper(em)
        ea.GetProperty().SetColor(0.10, 0.10, 0.12); ea.GetProperty().SetLineWidth(1.1); ea.GetProperty().SetOpacity(0.35 if see else 0.75); ea.GetProperty().LightingOff(); ren.AddActor(ea)
    for d, i in (((0.5, 1.0, 0.8), 0.55), ((-0.8, 0.5, 0.4), 0.35), ((0.2, -0.9, 0.5), 0.25)):
        l = vtk.vtkLight(); l.SetLightTypeToCameraLight(); l.SetPosition(*d); l.SetIntensity(i); ren.AddLight(l)
    look, up, focus, h = cam; look = np.array(look, float) / np.linalg.norm(look); c = ren.GetActiveCamera(); c.ParallelProjectionOn()
    upv = np.array(up, float); side = np.cross(look, upv); side /= np.linalg.norm(side); upv = np.cross(side, look)
    if focus is None:
        C_ = np.vstack([v @ T[p['body']][:3, :3].T + T[p['body']][:3, 3] for p in parts if not hid(p) for v, _ in p['sols']]); u_, v_ = C_ @ side, C_ @ upv
        ctr = side * (u_.min() + u_.max()) / 2 + upv * (v_.min() + v_.max()) / 2 + look * float(np.mean(C_ @ look)); h = 1.08 * max(np.ptp(v_), np.ptp(u_) * size[1] / size[0]) / zoom
    else: ctr = np.array(focus, float)
    c.SetFocalPoint(*ctr); c.SetPosition(*(ctr - look * 3000)); c.SetViewUp(*up); c.SetParallelScale(h / 2)
    ren.ResetCameraClippingRange()
    if near is not None:          # clip away what lies between the eye and this point
        d0 = float((np.array(near, float) - np.array(c.GetPosition())) @ look); c.SetClippingRange(d0, 6000.0)
    w = vtk.vtkRenderWindow(); w.SetOffScreenRendering(1); w.SetSize(*size); w.SetMultiSamples(8); w.AddRenderer(ren); w.Render()
    f = vtk.vtkWindowToImageFilter(); f.SetInput(w); f.SetInputBufferTypeToRGB(); f.ReadFrontBufferOff(); f.Update()
    pw = vtk.vtkPNGWriter(); pw.SetFileName(out); pw.SetInputConnection(f.GetOutputPort()); pw.Write(); w.Finalize()
    note(out, sorted({p['id'].split('@')[0] for p in parts if not hid(p)}) if only is not None else [], 'render', 'a section of the board' if only is not None else 'the board')


def note(out, parts=(), kind='render', what=''):
    """the work dashboard's sidecar <picture>.json (v10/work/common.pic_note): the parts a picture shows, so the page links it to them in 3D; never stops a picture"""
    try:
        sys.path.insert(0, os.path.join(HERE, '..', 'work')); import common; common.pic_note(out, parts, kind, what, os.environ.get('BOARD_AGENT', ''))
    except Exception: pass


def sheet(title, sub, shots, out, cols):
    """pictures with captions on one white sheet"""
    from PIL import Image, ImageDraw, ImageFont
    def font(names, s):
        for n in names:
            q = os.path.join(FONTS, n)
            if os.path.exists(q): return ImageFont.truetype(q, s)
        return ImageFont.load_default(s)
    files = os.listdir(FONTS) if os.path.isdir(FONTS) else []
    ft = font([f for f in files if 'abarito' in f and ('Extra' in f or 'Bold' in f)] + [f for f in files if 'abarito' in f], 54); fb = font([f for f in files if 'etBrains' in f], 26)
    im = [(Image.open(p).convert('RGB'), cap) for p, cap in shots]; w, h = im[0][0].size; rows = (len(im) + cols - 1) // cols; pad, top, cap_h = 40, 150, 56
    W_ = pad + cols * (w + pad); H_ = top + rows * (h + cap_h + pad); S = Image.new('RGB', (W_, H_), 'white'); d = ImageDraw.Draw(S)
    d.text((pad, 34), title.upper(), font=ft, fill=(16, 16, 18)); d.text((pad, 102), sub, font=fb, fill=(90, 92, 98))
    for k, (i, cap) in enumerate(im):
        x, y = pad + (k % cols) * (w + pad), top + (k // cols) * (h + cap_h + pad); S.paste(i, (x, y)); d.rectangle([x, y, x + w - 1, y + h - 1], outline=(210, 212, 216)); d.text((x + 4, y + h + 12), cap, font=fb, fill=(30, 30, 34))
    S.save(out); print('->', out)
    try:
        sys.path.insert(0, os.path.join(HERE, '..', 'work')); import common; P_ = []
        for p, _ in shots: P_ += [i for i in ((common.pic_meta(p) or {}).get('parts') or []) if i not in P_]
    except Exception: P_ = []
    note(out, P_, 'render', title)


def shots(folder):
    os.makedirs(folder, exist_ok=True); tmp = os.path.join(HERE, '..', 'out', 'views'); os.makedirs(tmp, exist_ok=True); P, K = load(); r = lambda n: os.path.join(tmp, n + '.png')
    ride = K.poses({}); note = 'Rendered from the real CAD (%d parts). Please do not order until the page says it is cleared.' % len(P)
    A, A2 = (1700, 760), (1700, 420); fit = lambda look, up=(0, 1, 0): (look, up, None, None)
    render(P, ride, fit((-0.62, -0.52, -0.60)), r('top'), A); render(P, ride, fit((-0.55, 0.50, -0.67)), r('under'), A)
    sheet('V8 manual · ready to ride', note, [(r('top'), 'From above (front wheel at the lower right)'), (r('under'), 'From below: one bent pan covers the motor and the battery')], os.path.join(folder, '1_riding.png'), 1)
    render(P, ride, fit((0, 0, -1)), r('right'), A2); render(P, ride, fit((0, 0, 1)), r('left'), A2)
    sheet('V8 manual · side views', note, [(r('right'), 'Right side'), (r('left'), 'Left side (motor and belt)')], os.path.join(folder, '2_sides.png'), 1)
    B_ = (1300, 900)
    for n, st, cap in (('m0', {}, ''), ('m1', dict(wheel=1.0), ''), ('m2', dict(wheel=1.0, hlock=1, fold=90.0), ''), ('m3', dict(wheel=1.0, hlock=1, fold=180.0), '')):
        render(P, K.poses(st), fit((-0.55, -0.35, -0.75)), r(n), B_)
    sheet('V8 manual · closing the board', 'Pull the latch up through the hole in the front deck: a spring pushes the front wheel %.0f mm to the right. Then fold.' % K.SHIFT,
          [(r('m0'), '1 · Riding: wheel in the middle'), (r('m1'), '2 · Latch pulled up: the wheel moves out to the right and the latch drops in'), (r('m2'), '3 · Grip twisted, half folded'), (r('m3'), '4 · Folded: the wheels sit side by side')],
          os.path.join(folder, '3_folding.png'), 2)
    # the latch: from behind, cut just behind the key (the front half's own frame), and from the right, cut through the finger hole
    D_ = (1300, 1000); U, N, G0 = K.U, K.N, K.G0
    tint = dict(cbar=(0.20, 0.36, 0.62), latch_key=(0.93, 0.62, 0.10), latch=(0.86, 0.20, 0.16), lt_sp=(0.10, 0.62, 0.28), lt_fill=(0.86, 0.86, 0.88), cfs_drum=(0.10, 0.62, 0.28), cfs_coil=(0.10, 0.62, 0.28), cfs_band=(0.10, 0.62, 0.28))
    Q = [dict(p, color=next((c for k, c in tint.items() if p['id'].startswith(k)), p['color'])) for p in P]
    only = lambda p: p['body'] in ('car', 'latch', 'lspr_l', 'lspr_r', 'ribbon') or p['id'] in ('cbar', 'rail_fl', 'rail_fr', 'bar_1', 'bar_2', 'deck_f', 'grip_f') or p['id'].startswith(('lt_', 'cfs_', 'stop'))
    look = lambda z, h, n=-2.0: (tuple(-U), tuple(N), tuple(G0 + U * 290.0 + N * n + np.array([0, 0, z])), h)
    for n, st in (('l0', {}), ('l1', dict(latch=1.0)), ('l2', dict(wheel=0.5)), ('l3', dict(wheel=1.0))):
        render(Q, K.poses(st), look(22.0, 200.0), r(n), D_, only=only, ghost=('rail_', 'deck_', 'grip_'), near=G0 + U * 288.6)
    sheet('V8 manual · the latch', 'Seen square on from behind, cut just behind the key. Blue: the lock bar, fixed between the rails. Yellow: the key with its tooth, in the bar\'s slot.',
          [(r('l0'), '1 · Riding: the tooth stops the right side plate, the left plate stands at its stop'), (r('l1'), '2 · Lip pulled up: the tooth is clear of the side plate'),
           (r('l2'), '3 · The spring pushes the wheel out; you can let go of the lip'), (r('l3'), '4 · Out: the tooth drops behind the left plate and holds it')], os.path.join(folder, '4_latch.png'), 2)
    E_ = (1300, 900); sd = lambda n, st, near=None: render(Q, K.poses(st), ((0, 0, -1), (0, 1, 0), tuple(G0 + U * 285.0 + N * 25.0 + np.array([0, 0, 4.6])), 190.0), r(n), E_, near=near, hide=('rail_fr',))
    sd('la', {}, (0, 0, 4.6)); sd('lb', dict(latch=1.0), (0, 0, 4.6))
    render(Q, ride, ((0.25, -0.90, -0.35), (1, 0, 0), (940.0, 190.0, 0.0), 260.0), r('lc'), E_); render(Q, K.poses(dict(wheel=1.0)), ((0.62, 0.42, -0.66), (0, 1, 0), tuple(G0 + U * 270.0 + N * (-25.0) + np.array([0, 0, 20.0])), 330.0), r('ld'), E_, only=lambda p: p['body'] not in ('rear', 'rwheel'))
    sheet('V8 manual · pulling the latch', 'Two fingers go through the hole in the front deck and pull the red lip up. A foot on the hole cannot open it: pushing down only keeps it shut.',
          [(r('la'), 'Cut through the middle, riding: the lip lies under the hole'), (r('lb'), 'Cut through the middle, lip pulled up'), (r('lc'), 'From above: the hole in the front deck'), (r('ld'), 'From below, the wheel out: the green band is the spring that pushes it')],
          os.path.join(folder, '5_lip.png'), 2)
    # the battery box: from below with the pan off and on, and cut through
    bx = lambda p: p['body'] in ('rear', 'rwheel'); BC = dict(seal_pan=(0.85, 0.15, 0.12), seal_top=(0.85, 0.15, 0.12), seal_t=(0.80, 0.82, 0.86), cradle=(0.30, 0.65, 0.35), side_l=(0.20, 0.36, 0.62), side_r=(0.20, 0.36, 0.62), bulk_r=(0.45, 0.62, 0.85), bayf=(0.45, 0.62, 0.85), battery=(0.93, 0.62, 0.10))
    Q = [dict(p, color=next((c for k, c in BC.items() if p['id'].startswith(k)), p['color'])) for p in P]; off = ('pan', 'seal_pan', 'thumb', 'rubb_', 'foam_m')
    render(Q, ride, ((-0.30, 0.86, -0.42), (0, 0, 1), (395.0, 80.0, 0.0), 300.0), r('b0'), E_, only=bx); render(Q, ride, ((-0.30, 0.86, -0.42), (0, 0, 1), (395.0, 80.0, 0.0), 300.0), r('b1'), E_, only=bx, hide=off)
    render(Q, ride, ((0, 0, -1), (0, 1, 0), (395.0, 115.0, 30.0), 190.0), r('b2'), E_, only=bx, near=(0, 0, 30.0)); render(Q, ride, ((-1, 0, 0), (0, 1, 0), (390.0, 115.0, 0.0), 150.0), r('b3'), E_, only=bx, near=(390.0, 0, 0))
    sheet('V8 manual · the battery box', 'Four thumb screws hold the pan. It comes straight off, then the battery straight out. Red: rubber and foam strips. The battery lies on foam springs, its top on a thermal pad against the deck.',
          [(r('b0'), 'From below, closed'), (r('b1'), 'From below, pan off'), (r('b2'), 'Cut lengthwise'), (r('b3'), 'Cut across, seen from the front')], os.path.join(folder, '6_box.png'), 2)
    # the hinge: each front rail's end sits between two leaves
    hg = lambda p: p['id'] in ('rail_fl', 'rail_fr', 'rail_rl', 'rail_rr', 'pin', 'leaf_l', 'leaf_r', 'leafo_l', 'leafo_r', 'lshim_l', 'lshim_r') or (p['bom'] in ('screws', 'washerM10') and p['body'] in ('front', 'rear') and abs(np.vstack([v for v, _ in p['sols']]).mean(0)[0] - 559.5) < 115.0 and abs(np.vstack([v for v, _ in p['sols']]).mean(0)[2]) > 84.0)
    col = dict(leafo_l=(0.16, 0.42, 0.75), leafo_r=(0.16, 0.42, 0.75), leaf_l=(0.85, 0.62, 0.20), leaf_r=(0.85, 0.62, 0.20)); Q = [dict(p, color=col.get(p['id'], p['color'])) for p in P]
    render(Q, ride, ((-0.55, -0.45, -0.70), (0, 1, 0), (575.0, 100.0, 92.0), 190.0), r('hinge_a'), E_, only=hg); render(Q, ride, ((0.0, -1.0, 0.0), (1, 0, 0), (600.0, 100.0, 96.0), 190.0), r('hinge_b'), E_, only=hg)
    sheet('V8 manual · the hinge (the same as in the automatic V8)', 'One frame side, deck off. Two plates on each side share the pull.',
          [(r('hinge_a'), 'Gold: inner plate. Blue: outer plate. 4 screws through all of it'), (r('hinge_b'), 'From above: rear rail and front rail between the plates on one pin')], os.path.join(folder, '7_hinge.png'), 2)
    st = K.poses(dict(fold=180.0, hlock=1, wheel=1.0))
    render(P, st, fit((-0.62, -0.42, -0.66)), r('feet_a'), E_); render(P, st, fit((0.60, -0.35, 0.72)), r('feet_b'), E_)
    sheet('V8 manual · folded, leaning on its two feet', 'Rendered from the real CAD.', [(r('feet_a'), 'Right side'), (r('feet_b'), 'Left side')], os.path.join(folder, '8_folded_stand.png'), 2)


if __name__ == '__main__':
    if sys.argv[1] == 'mesh': make_mesh()
    else: shots(sys.argv[2])
