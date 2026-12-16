"""looks.py — the page's pictures of the board before and after its last big change (same cameras). The third picture of each lays them over each other: what is only in one of them is coloured
(red: only before, green: only now).
  python looks.py                 -> ../out/looks_<view>.png (page/build8.py puts them into the page); 'before' comes from ../page/before/<view>.png
  python looks.py raw <folder>    only this version's plain pictures. V9's 'before' pictures are V8's: v8m/study/looks.py raw ../../v9/page/before (2 Dec 2026)"""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..')
sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'model'))
import numpy as np
from PIL import Image
import views8 as V

# view: pose, looking direction, up, middle, height in mm, picture size, width on the page
CAMS = dict(ride=({}, (0, 0, -1), (0, 1, 0), (559.5, 100.0, 0.0), 440.0, (2000, 640), 1400), top=({}, (0, -1, 0), (0, 0, -1), (559.5, 200.0, 0.0), 300.0, (2000, 520), 1400),
            under=({}, (0, 1, 0), (0, 0, 1), (559.5, 60.0, 0.0), 300.0, (2000, 520), 1400), folded=(dict(fold=180, hlock=1, wheel=1), (0, 0, -1), (0, 1, 0), (250.0, 70.0, 60.0), 470.0, (1500, 1000), 1050))
raw = sys.argv[2] if sys.argv[1:2] == ['raw'] else None; tmp = raw or os.path.join(ROOT, 'out', 'views'); os.makedirs(tmp, exist_ok=True)
V.make_mesh(); P, K = V.load()
for nm, (pose, look, up, focus, height, size, w) in CAMS.items():
    f = os.path.join(tmp, '%s.png' % nm if raw else 'looks_%s.png' % nm); V.render(P, K.poses(pose), (look, up, focus, height), f, size); b = Image.open(f).convert('RGB'); b = b.resize((w, round(w * b.size[1] / b.size[0])), Image.LANCZOS)
    if raw: b.quantize(128).save(f, optimize=True); print(f); continue
    a = Image.open(os.path.join(ROOT, 'page', 'before', '%s.png' % nm)).convert('RGB').resize(b.size, Image.LANCZOS)
    A, B_ = np.asarray(a).astype(int), np.asarray(b).astype(int); ga, gb = A.min(2) < 200, B_.min(2) < 200
    mix = np.stack([np.asarray(b.convert('L'))] * 3, 2).astype(float) * 0.35 + 255 * 0.65; mix[ga & ~gb] = [220, 60, 40]; mix[gb & ~ga] = [20, 130, 70]
    ys, xs = np.where(ga | gb); box = (max(xs.min() - 24, 0), max(ys.min() - 24, 0), min(xs.max() + 25, a.size[0]), min(ys.max() + 25, a.size[1]))          # without the empty space round the board
    ims = [im.crop(box) for im in (a, b, Image.fromarray(mix.astype('uint8')))]; w_, h_ = ims[0].size; S = Image.new('RGB', (w_, h_ * 3 + 20), 'white')
    for k, im in enumerate(ims): S.paste(im, (0, k * (h_ + 10)))
    S.quantize(128).save(os.path.join(ROOT, 'out', 'looks_%s.png' % nm), optimize=True); V.note(os.path.join(ROOT, 'out', 'looks_%s.png' % nm), [], 'render', 'before and now, %s view' % nm)
    print('%s: only before %d px, only now %d px' % (nm, int((ga & ~gb).sum()), int((gb & ~ga).sum())))
