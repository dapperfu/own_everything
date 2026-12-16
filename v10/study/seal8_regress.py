"""seal8_regress.py — seal8 must catch the battery box the review of 4 Dec 2026 found leaking: in commit OLD (the sheet-metal rework) the bulkhead's bottom flange had
real bends, so the bulkhead's lower edge stood off the pan's seal over both flange parts (z -84..-35 and 61..83) while leaks8 still passed. The model of OLD must FAIL seal8 there,
today's must PASS. It copies the study folder and OLD's model folder into a scratch folder and runs seal8 there; then on the real tree.   python seal8_regress.py"""
import os, sys, shutil, subprocess, tempfile, io, tarfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); V10 = os.path.join(ROOT, 'v10')
OLD = 'df50190'                      # the sheet-metal rework as first reviewed (its copy: fixtures/regress/df50190)
PY = sys.executable


def run(v10, tag):
    r = subprocess.run([PY, '-u', os.path.join(v10, 'study', 'seal8.py')], cwd=os.path.join(v10, 'study'), capture_output=True, text=True, timeout=900)
    lines = [l for l in r.stdout.splitlines() if l[:6] in ('rear  ', 'front ', 'left  ', 'right ', 'SEAL: ')]
    print('%s: exit %d' % (tag, r.returncode))
    for l in lines: print('   ', l[:220])
    if r.returncode not in (0, 1): print(r.stdout[-2000:], r.stderr[-3000:])
    return r.returncode, lines


def main():
    tmp = tempfile.mkdtemp(prefix='seal8_regress_'); v = os.path.join(tmp, 'v10')
    try:
        shutil.copytree(os.path.join(V10, 'study'), os.path.join(v, 'study'), ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copytree(os.path.join(V10, 'parts'), os.path.join(v, 'parts'))
        tar = subprocess.run(['git', 'archive', OLD, 'v10/model'], cwd=ROOT, capture_output=True).stdout
        fixture = os.path.join(HERE, 'fixtures', 'regress', OLD, 'v10', 'model')          # (12 Dec) a tree without that commit (the public one): its copy (release/public_edition.py)
        if not tar and os.path.isdir(fixture): shutil.copytree(fixture, os.path.join(v, 'model'))
        else:
            tf = tarfile.open(fileobj=io.BytesIO(tar))
            tf.extractall(tmp, filter='data') if hasattr(tarfile, 'data_filter') else tf.extractall(tmp)
        os.makedirs(os.path.join(v, 'out')); shutil.copy2(os.path.join(V10, 'out', 'design.json'), os.path.join(v, 'out'))
        c_old, l_old = run(v, 'the box of %s' % OLD)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    c_new, l_new = run(V10, 'the box now')
    rear = next((l for l in l_old if l.startswith('rear')), '')
    ok_old = c_old == 1 and 'no wall over the seal' in rear and any(z in rear for z in ('-85.0..-33.0', '-84.5..-33.0', '-85.0..-33.5'))
    ok_new = c_new == 0
    print('REGRESSION %s: the box of %s %s, the box now %s' % ('PASS' if ok_old and ok_new else 'FAIL', OLD, 'fails as it must' if ok_old else 'is NOT caught', 'passes' if ok_new else 'FAILS'))
    return 0 if ok_old and ok_new else 1


if __name__ == '__main__':
    sys.exit(main())
