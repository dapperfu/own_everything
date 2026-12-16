"""Prove that saved project revisions rebuild identically after a change to the CAD kernel.

Every revision of every project in a database (opened read-only) is resolved by the baseline
cad_history.py and by the current one: the kernel inputs must be equal. Each distinct component job is
then rebuilt by the baseline feature_cad.py and the current one: validity, volume and bounding box must
be equal. The stored mesh volume of the revision is compared as well. Run with the CAD Python:

    python v10/study/feature_compat.py --baseline <commit> [--db <index.sqlite>] [--shard 0/4] [--out report.json]
"""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import zlib

STUDY = Path(__file__).resolve().parent
WORK = STUDY.parent / 'work'
REPO = STUDY.parents[1]
sys.path.insert(0, str(WORK))


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def encode(obj):
    return json.dumps(obj, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def measure(make, job):
    try:
        shape = make(job)
    except Exception as exc:
        return dict(error=str(exc)[:300])
    if shape is None:
        return dict(empty=True)
    b = shape.BoundingBox()
    return dict(valid=bool(shape.isValid()), solids=len(shape.Solids()), volume=shape.Volume(),
                bbox=[b.xmin, b.ymin, b.zmin, b.xmax, b.ymax, b.zmax])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--baseline', required=True, help='git commit holding the previous kernel')
    parser.add_argument('--db', default=str(WORK / 'data/projects/index.sqlite'))
    parser.add_argument('--shard', default='0/1')
    parser.add_argument('--out')
    args = parser.parse_args()
    shard, shards = map(int, args.shard.split('/'))
    import cad_history as cad
    import feature_cad as current
    with tempfile.TemporaryDirectory() as tmp:
        for name in ('feature_cad.py', 'cad_history.py'):
            text = subprocess.check_output(['git', '-C', str(REPO), 'show', f'{args.baseline}:v10/work/{name}'])
            (Path(tmp) / name).write_bytes(text)
        base_cad = load('baseline_cad_history', Path(tmp) / 'cad_history.py')
        base_kernel = load('baseline_feature_cad', Path(tmp) / 'feature_cad.py')
    db = sqlite3.connect(f'file:{args.db}?mode=ro', uri=True)
    revisions = jobs_checked = 0
    resolve_mismatch, geometry_mismatch, stored_mismatch, errors_both = [], [], [], 0
    jobs = {}
    stored = {}
    started = time.time()
    for pid, rid, snapshot in db.execute('SELECT project, id, snapshot FROM cad_revision ORDER BY id'):
        doc = json.loads(zlib.decompress(snapshot))
        parts = doc['parts']
        keys = sorted(k for k, c in parts.items() if c.get('features') and c.get('tip'))
        if not keys:
            continue
        revisions += 1
        outcome = []
        for resolver in (base_cad.resolve, cad.resolve):
            try:
                outcome.append(('ok', encode(resolver(parts, keys))))
            except Exception as exc:
                outcome.append(('error', str(exc)))
        if outcome[0] != outcome[1]:
            resolve_mismatch.append(dict(project=pid, revision=rid, baseline=outcome[0][1][:200].decode() if isinstance(outcome[0][1], bytes) else outcome[0][1],
                                         current=outcome[1][1][:200].decode() if isinstance(outcome[1][1], bytes) else outcome[1][1]))
            continue
        if outcome[0][0] == 'error':
            errors_both += 1
            continue
        resolved = json.loads(outcome[1][1])
        for key in keys:
            digest = hashlib.sha256(encode(resolved[key])).hexdigest()
            if int(digest, 16) % shards != shard:
                continue
            jobs.setdefault(digest, resolved[key])
            stored.setdefault(digest, []).append((pid, rid, key, parts[key].get('mesh')))
    for n, (digest, job) in enumerate(sorted(jobs.items()), 1):
        old = measure(base_kernel.make, job)
        new = measure(current.make, job)
        jobs_checked += 1
        same = old == new
        if not same:
            geometry_mismatch.append(dict(job=digest, uses=stored[digest][:3], baseline=old, current=new))
        if 'volume' in new:
            for pid, rid, key, mesh in stored[digest]:
                row = db.execute('SELECT payload FROM cad_asset WHERE hash=?', (mesh,)).fetchone()
                if row is None:
                    continue
                saved = json.loads(zlib.decompress(row[0])).get('volume')
                if saved is not None and abs(saved - round(new['volume'], 5)) > 1e-5 * max(1, abs(saved)):
                    stored_mismatch.append(dict(project=pid, revision=rid, component=key, stored=saved, rebuilt=new['volume']))
        if n % 25 == 0:
            print(f'{n}/{len(jobs)} jobs · {len(geometry_mismatch)} geometry differences · {time.time() - started:.0f} s', flush=True)
    report = dict(baseline=args.baseline, database=args.db, shard=args.shard, revisionsWithFeatureTrees=revisions,
                  resolveMismatches=resolve_mismatch, revisionsFailingInBoth=errors_both, uniqueJobs=len(jobs),
                  jobsRebuilt=jobs_checked, geometryMismatches=geometry_mismatch,
                  componentBuilds=sum(len(v) for v in stored.values()), storedVolumeDifferences=stored_mismatch[:50],
                  storedVolumeDifferenceCount=len(stored_mismatch), seconds=round(time.time() - started, 1))
    text = json.dumps(report, indent=1)
    if args.out:
        Path(args.out).write_text(text)
    print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in report.items()}, indent=1))
    return 1 if resolve_mismatch or geometry_mismatch else 0


if __name__ == '__main__':
    raise SystemExit(main())
