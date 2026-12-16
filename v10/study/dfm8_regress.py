"""dfm8_regress.py — dfm8 must catch the faulty belly pan found on 4 Dec 2026 (its wall behind the motor and its wall beside the motor were one piece of metal in their
corner, every bend a sharp corner): the pan of commit OLD (the last one before the sheet-metal rework) must FAIL, today's pan must PASS.
It copies the model into a scratch folder, puts that commit's cad8_belly.py in, and runs dfm8 there on the pan alone; then on the real tree.   python dfm8_regress.py"""
import os, sys, shutil, subprocess, tempfile, glob
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, '..', '..')); V10 = os.path.join(ROOT, 'v10')
OLD = '99c99bd'                      # the pan before the sheet-metal rework (its copy: fixtures/regress/99c99bd)
PY = sys.executable
NEED = ('[real_bend]', '[no_loop]')  # what must be found in the old pan: its sharp (R0) bends and the closed corner


def run(v10, tag):
    r = subprocess.run([PY, '-u', os.path.join(v10, 'study', 'dfm8.py'), '--only', 'belly_pan'], cwd=os.path.join(v10, 'study'), capture_output=True, text=True, timeout=900)
    fails = [l for l in r.stdout.splitlines() if l.startswith('FAIL')]
    print('%s: exit %d, %d failures' % (tag, r.returncode, len(fails)))
    for l in fails: print('   ', l[:200])
    if r.returncode not in (0, 1) or (r.returncode == 1 and not fails): print(r.stdout[-2000:], r.stderr[-3000:])   # (9 Dec) exit 1 without a FAIL line is a crash
    return r.returncode, fails


def main():
    tmp = tempfile.mkdtemp(prefix='dfm8_regress_'); v = os.path.join(tmp, 'v10')
    try:
        for d in ('model', 'study', 'parts', 'wiring'):                 # (9 Dec) the model imports the wiring package (v10/wiring) and reads the solved routes (out/wiring)
            if os.path.isdir(os.path.join(V10, d)): shutil.copytree(os.path.join(V10, d), os.path.join(v, d), ignore=shutil.ignore_patterns('__pycache__'))
        os.makedirs(os.path.join(v, 'out')); shutil.copy2(os.path.join(V10, 'out', 'design.json'), os.path.join(v, 'out'))
        if os.path.isdir(os.path.join(V10, 'out', 'wiring')): shutil.copytree(os.path.join(V10, 'out', 'wiring'), os.path.join(v, 'out', 'wiring'))
        old = subprocess.run(['git', 'show', '%s:v10/model/cad8_belly.py' % OLD], cwd=ROOT, capture_output=True, text=True).stdout          # (12 Dec) else the public tree's
        if not old: old = open(os.path.join(HERE, 'fixtures', 'regress', OLD, 'v10', 'model', 'cad8_belly.py'), encoding='utf-8').read()          # copy (release/public_edition.py)
        open(os.path.join(v, 'model', 'cad8_belly.py'), 'w').write(old)
        c_old, f_old = run(v, 'old pan (%s)' % OLD)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    c_new, f_new = run(V10, 'pan now')
    ok_old = c_old == 1 and all(any(n in l for l in f_old) for n in NEED)
    ok_new = c_new == 0 and not f_new
    print('REGRESSION %s: the old pan %s, the pan now %s' % ('PASS' if ok_old and ok_new else 'FAIL', 'fails as it must' if ok_old else 'is NOT caught', 'passes' if ok_new else 'FAILS'))
    return 0 if ok_old and ok_new else 1


if __name__ == '__main__':
    sys.exit(main())
