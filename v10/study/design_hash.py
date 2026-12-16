"""design_hash.py — a fingerprint of everything the geometry and hand checks depend on (the CAD and check code and design.json; the same on every computer).
   design_hash.py              prints it
   design_hash.py write N H    after check_all.sh: writes ../out/checked.json (N = how many checks failed, H = the fingerprint before they started) and stops if it has changed since
The page (page/build8.py) only trusts check results whose fingerprint is the current one: a result from an older design is not a pass."""
import os, sys, glob, json, hashlib
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..')
NOT = {'fea8.py', 'fem8.py', 'joints8.py', 'contact_solver.py', 'export8.py', 'sourcing8.py'}          # these change no geometry and no hand check
STUDY = ('mass8', 'hand8', 'rules_check', 'dfm8', 'leaf_bolts8', 'folded_stand8', 'gaps8', 'public_kit', 'springs10')


def design_hash():
    fs = [f for f in sorted(glob.glob(os.path.join(ROOT, 'model', '*.py'))) if os.path.basename(f) not in NOT] + [os.path.join(HERE, n + '.py') for n in STUDY] + [os.path.join(ROOT, 'out', 'design.json'), os.path.join(ROOT, 'parts', 'Motedis_ALUBR20.step')]
    h = hashlib.sha256()
    for f in fs: h.update(os.path.basename(f).encode() + b'\0' + open(f, 'rb').read().replace(b'\r\n', b'\n') + b'\0')
    return h.hexdigest()[:16]


if __name__ == '__main__':
    now = design_hash()
    if sys.argv[1:2] == ['write']:
        n, before = int(sys.argv[2]), sys.argv[3]
        if now != before: print('the design or a check changed while the checks ran: no result written'); sys.exit(1)
        json.dump(dict(design=now, failed=n), open(os.path.join(ROOT, 'out', 'checked.json'), 'w')); print('written out/checked.json: design %s, %d checks failed' % (now, n))
    else: print(now)
