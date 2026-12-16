"""case_maps.py <cases.tgz or extracted dir> <folder with the merged fea8_*.json>  (6 Dec 2026)

Fills v10/out/cases/<half>/<case id>.npz, the ANALYSIS per-case stress view (serve.py /api/casemap), from one stress
campaign's per-case maps (campaign_wait.sh fetches them as <base>_cases.tgz: <base>_<kind>_<NN>/v10/out/fea8_maps_*.npz).

A loads case of the page (out/loads8.json: LC1, LC2, LC5, LC3_rear, LC4_rear, LC6, LC7, LC3_front, LC4_front) ran as several
split cases (the same loads with the left or right side touching first, or the highest clamping). The meshes are the same in
every split case, so the map of a loads case is the worst stress / yield of its split cases at every node. index.json lists
which split cases went into each map. Kinds: rear -> half 'rear', plain -> 'plain', front -> 'front'.
"""
from pathlib import Path
import hashlib
import glob, json, os, re, sys, tarfile, tempfile
import numpy as np

V10 = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); OUT = os.path.join(V10, 'out', 'cases')
HALF = {'rear': 'rear', 'plain': 'plain', 'front': 'front'}; MERGED = {'rear': 'fea8_rear_m.json', 'plain': 'fea8_rear_plain.json', 'front': 'fea8_front_m.json'}


def page_id(name, half):
    """the loads case id the page uses for a split case's name ('LC3 brake + bump, highest clamping' -> 'LC3_rear')"""
    m = re.match(r'^(LC\d)', name or '')
    if not m: return None
    lc = m.group(1)
    return lc + ('_front' if half == 'front' else '_rear') if lc in ('LC3', 'LC4') else lc


def digest(path):
    with open(path,'rb') as stream:return hashlib.sha256(stream.read()).hexdigest()


def verified_split(archive,row):
    if not row.get('loadEvidence'):return False
    report=archive.with_name(archive.name.replace('fea8_maps_','fea8_')).with_suffix('.json')
    if not report.is_file():return False
    data=json.loads(report.read_bytes())
    return data.get('cases')==[row] and data.get('surfaceMapSha256')==digest(archive)


def main(src, merged):
    names = {}                                                            # split case i of a half = names[half][i] (fea_split runs 'kind:i')
    for half, fn in MERGED.items():
        f = os.path.join(merged, fn)
        if os.path.isfile(f): names[half] = json.load(open(f))['cases']
    tmp = None
    if os.path.isfile(src):
        tmp = tempfile.mkdtemp(prefix='case_maps_')
        with tarfile.open(src) as t:
            safe = [m for m in t.getmembers() if m.isfile() and not m.name.startswith('/') and '..' not in m.name.split('/') and m.name.endswith(('.npz','.json'))]
            t.extractall(tmp, members=safe)
        src = tmp
    groups = {};verified = {}
    for d in sorted(glob.glob(os.path.join(src, '*_[0-9][0-9]'))):
        m = re.match(r'^.+_(rear|plain|front)_(\d\d)$', os.path.basename(d))
        if not m: continue
        half, i = HALF[m.group(1)], int(m.group(2))
        f = glob.glob(os.path.join(d, 'v10', 'out', 'fea8_maps_*.npz'))
        if not f or i >= len(names.get(half, [])): continue
        row=names[half][i];nm=row['case'];pid=page_id(nm,half)
        verified.setdefault((half,pid),[]).append(verified_split(Path(f[0]),row))
        if pid: groups.setdefault((half, pid), []).append((nm, f[0]))
    index = {}
    for (half, pid), runs in sorted(groups.items()):
        acc = None
        for name, f in runs:
            z = np.load(f, allow_pickle=False)
            if acc is None: acc = {k: z[k] for k in z.files}
            else:
                for k in z.files:
                    if k.endswith('__s'): acc[k] = np.maximum(acc[k], z[k])
                    elif not np.array_equal(acc[k], z[k]): raise SystemExit('the meshes differ between split cases (%s, %s): no per-node worst' % (name, k))
        os.makedirs(os.path.join(OUT, half), exist_ok=True)
        dst = os.path.join(OUT, half, pid + '.npz'); np.savez_compressed(dst + '.tmp.npz', **acc); os.replace(dst + '.tmp.npz', dst)
        index.setdefault(half, {})[pid] = [n for n, _ in runs]
        print('%-6s %-10s worst of %d split cases' % (half, pid, len(runs)))
    for half, v in index.items():
        json.dump(v, open(os.path.join(OUT, half, 'index.json'), 'w'), indent=1)
        directory=os.path.join(OUT,half)
        manifest=dict(report=digest(os.path.join(merged,MERGED[half])),maps={pid:digest(os.path.join(directory,pid+'.npz')) for pid in v if all(verified[half,pid])})
        with open(os.path.join(directory,'manifest.json.tmp'),'w') as stream:json.dump(manifest,stream)
        os.replace(os.path.join(directory,'manifest.json.tmp'),os.path.join(directory,'manifest.json'))
    if tmp:
        import shutil; shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    if len(sys.argv) != 3: raise SystemExit(__doc__)
    main(sys.argv[1], sys.argv[2])
