"""quote_status.py — which cut and bent parts are still the ones PCBWay priced on 1 Dec 2026 (V8 manual)? Builds V8 (its folder v8m beside v10, not in the public repository) and this version in child processes and compares every
cut part by volume, surface area and size. Writes ../out/quote_status.json: same (the 1 Dec price holds), changed (needs a new quote), new.   python quote_status.py"""
import os, sys, json, subprocess, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..')); V8 = os.path.abspath(os.path.join(ROOT, '..', 'v8m'))
SIG = r'''
import sys, os, json
sys.path.insert(0, os.path.join(sys.argv[1], 'model')); import cad8
out = {}
for p in cad8.build():
    if p.proc not in ('LASER', 'LASER+BEND') or not p.file: continue
    b = p.shape.BoundingBox(); out.setdefault(p.file, dict(vol=round(p.shape.Volume(), 1), area=round(p.shape.Area(), 1), box=sorted(round(x, 2) for x in (b.xlen, b.ylen, b.zlen))))
json.dump(out, open(sys.argv[2], 'w'))
'''
def sig(folder):
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, 's.json'); subprocess.run([sys.executable, '-c', SIG, folder, f], cwd=os.path.join(folder, 'model'), check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return json.load(open(f))
a, b = sig(V8), sig(ROOT)
same = sorted(f for f in b if f in a and abs(a[f]['vol'] - b[f]['vol']) < 0.5 and abs(a[f]['area'] - b[f]['area']) < 0.5 and a[f]['box'] == b[f]['box'])
out = dict(note='compared with V8 manual (the version quoted on 1 Dec 2026) by volume, surface area and size', same=same, changed=sorted(f for f in b if f in a and f not in same), new=sorted(f for f in b if f not in a))
json.dump(out, open(os.path.join(ROOT, 'out', 'quote_status.json'), 'w'), indent=1)
print('QUOTES: %d parts as quoted on 1 Dec, %d changed, %d new' % (len(out['same']), len(out['changed']), len(out['new'])))
