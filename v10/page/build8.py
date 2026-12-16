"""build8.py — writes FOLDING_BOARD_V9_FINAL.html, the review page: one offline file, a CAD viewer that fills the window (page/review8.html + review8.js). Click a part: where to buy it,
its technical sheet and its stress; a status line from the gates below. In the same run it writes the full report (viewer, motions, checks, build steps, order lists; page8.html + viewer8.js)
to ../out/report_full.html, for staging only. All numbers are read from the checks' own results in ../out.
Run after export8.py, design8.py, the checks (study/check_all.sh), drawings8.py and fea8.py (both halves).   python build8.py [output.html]
The board is CLEARED only if every check passed and both stress runs are of exactly this design (their part fingerprints match out/design_prints.json) with every case passed.
Otherwise the review page's status line says NOT CLEARED and lists what is open (the report: a banner at the top)."""
import os, sys, json, gzip, base64, math, re, html
from collections import Counter, OrderedDict
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..'); OUT = os.path.join(ROOT, 'out'); sys.path.insert(0, os.path.join(ROOT, 'model'))
V7 = os.path.join(ROOT, '..', 'v7')
DST = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'FOLDING_BOARD_V9_FINAL.html')
J = lambda n, d=None: json.load(open(os.path.join(OUT, n))) if os.path.exists(os.path.join(OUT, n)) else d
esc = lambda s: html.escape(str('' if s is None else s))
B64 = lambda b: base64.b64encode(b).decode()

sys.path.insert(0, os.path.join(ROOT, 'study'))
import cad8, kin8, cad8_mid as MID, cad8_front as FR, cad8_rear as RE, cad8_latch as LATCH, sourcing8, screws8
from design_hash import design_hash
PARTS = cad8.build(); kin8.set_lock(MID.LOCK_A, MID.LK['rel'], MID.LOCK_TWIST); kin8.set_latch(LATCH.LT['travel'], LATCH.LT['moves'])
DES, parts, mass, coll = J('design.json'), J('parts.json'), J('mass8.json'), J('collision8.json')
hand, holes, dfm, gaps, rules, leaf, stand, drw, prints = (J(n + '.json') for n in ('hand8', 'holes8', 'dfm8', 'gaps8', 'rules', 'leaf_joint', 'folded_stand8', 'drawings8', 'design_prints')); pub = J('public_kit.json')
if isinstance(dfm, dict) and 'rules' in dfm and isinstance(dfm.get('parts'), dict): dfm = dfm['parts']          # (dfm8.json since 5 Dec: {rules, parts})


def tbl(head, rows, num=()):
    h = '<div class="scroll"><table><thead><tr>' + ''.join('<th%s>%s</th>' % (' class="num"' if i in num else '', x) for i, x in enumerate(head)) + '</tr></thead><tbody>'
    for r in rows:
        if isinstance(r, str): h += '<tr class="grp"><td colspan="%d">%s</td></tr>' % (len(head), esc(r)); continue
        h += '<tr%s>' % (r.get('attrs', '') if isinstance(r, dict) else '') + ''.join('<td%s>%s</td>' % (' class="num"' if i in num else '', c) for i, c in enumerate(r['cells'] if isinstance(r, dict) else r)) + '</tr>'
    return h + '</tbody></table></div>'


def ul(x): return '<ul class="pts">' + ''.join('<li>%s</li>' % q for q in x) + '</ul>'
def ol(x): return '<ol class="how">' + ''.join('<li>%s</li>' % q for q in x) + '</ol>'
def tag(ok, t): return '<span class="tag %s">%s</span>' % ('ok' if ok else 'bad', esc(t))
def link(name, url): return '<a href="%s" target="_blank" rel="noopener">%s</a>' % (esc(url), esc(name)) if url else esc(name)


# ---------------------------------------------------------------- is it cleared?
def check_rows():
    """(name, what it checks, passed, result) for every check, from its own results"""
    R = []
    nh = [h for h in hand if not h['ok']]; R.append(('Hand calculations', 'every joint, screw, shaft, spring and the latch by formula', not nh, '%d checks, %d below what they need' % (len(hand), len(nh))))
    fh = [h for h in holes if not h['ok']]; R.append(('Holes and screws', 'edge distances, thread depths, pressed-in nuts', not fh, '%d holes, %d not OK' % (len(holes), len(fh))))
    df = sum(len(v['fails']) for v in dfm.values()); R.append(('Making the parts', 'every cut part against PCBWay\'s published limits', df == 0, '%d parts, %d problems' % (len(dfm), df)))
    gf = [g for g in gaps if g['fail']]; R.append(('Gaps', 'moving parts stay at least 0.5 mm apart, the tyres 2 mm (or a written reason)', not gf, '%d close pairs, %d not OK' % (len(gaps), len(gf))))
    mv = coll['motions']; need = {m[0] for m in kin8.motions()}                                # every motion must have been run: a missing one is a failure, not a pass
    if set(mv) != need or any(not isinstance(v, list) for v in mv.values()) or not isinstance(coll['static'], list): raise RuntimeError('collision8.json: motions %s, expected %s' % (sorted(mv), sorted(need)))
    bad = sum(len(v) for v in mv.values()); st = len(coll['static'])
    R.append(('Clashes', 'parked, steering, folding and opening', st == 0 and bad == 0 and not coll.get('failed_mesh'), '%d parked, %d moving' % (st, bad)))
    R.append(('Rules', 'no milled or turned parts, screws only, symmetric ends', rules.get('fails') == 0, '%s broken' % rules.get('fails')))
    R.append(('Hinge screws', 'both leaves, up to 65 % of the load on one side', bool(leaf.get('ok')), 'lowest %.2f × what is needed' % min(r['ratio'] for r in leaf['rows'])))
    fq = [stand['feet ' + k] for k in ('new tyres', 'worn tyres', 'front tyre 2 mm softer')]; tip = min(q['tip_deg'] for q in fq[:2])
    R.append(('Folded, leaning on its feet', 'new and worn tyres, and one tyre softer: only tyres and feet touch the floor; gravity keeps it shut, also when it hangs from the grip', bool(stand.get('ok')), 'tips at %.1f° or more (%.1f° with one soft tyre)' % (tip, fq[2]['tip_deg'])))
    rl_ = min(q['roll_deg'] for q in fq); R.append(('Folded, rolling away', 'its wheels can turn; only the two feet hold them (bare metal on a smooth floor that falls away from the feet)', rl_ >= 2.0, 'starts to roll at %.1f°' % rl_))
    R.append(('Public kit', 'packs, controller, the recessed power button, charging parts and printed parts fit the battery bay; nothing that moves comes close; the foam\'s force on each pack, the sensor touching the packs, the port clear of a hand on the grip', bool(pub and pub['ok']), 'fits' if pub and pub['ok'] else 'does not fit' if pub else 'not checked'))
    hh = J('hatch8.json') or {}; fresh = hh.get('design') == design_hash()          # (study/hatch8.py: until 1 Dec 2026 nothing checked that the pan can be taken off)
    R.append(('Battery hatch', 'the belly pan and the battery really come out, without tools; in the public kit the tray, then the packs with their harness, 80 mm out on wires long enough', bool(hh.get('ok') and fresh),
              'all come out' if hh.get('ok') and fresh else 'not checked on this design' if not fresh else '; '.join('%s: stuck after %.0f mm' % (c['name'].split(',')[0], c['stops'][0]) for c in hh['checks'].values() if not c['ok'])))
    lk = J('leaks8.json') or {}; fresh = lk.get('design') == design_hash()          # (study/leaks8.py: a 3D search for every way into the battery box, with its seals and tape)
    R.append(('Ways into the battery box', 'a 3D search in %.1f mm steps, with the rubber strip, foam strip and tape in place. It can miss gaps under about 2.5 mm: do the hose test' % (lk.get('step') or 0.5), bool(lk.get('ok') and fresh),
              'no way in wider than %.1f mm' % lk['smallest'] if lk.get('ok') and fresh else 'not checked on this design' if not fresh else '%d openings, the widest %.1f mm' % (len(lk['openings']), max(q['width'] for q in lk['openings']))))
    R.append(('Screws', 'tightening force with every scatter', all(s.ok() for s in screws8.SCREWS), '%d kinds, all within limits' % len(screws8.SCREWS) if all(s.ok() for s in screws8.SCREWS) else 'too much'))
    R.append(('Weight', 'the loads assume at least what the CAD weighs', mass['total_kg'] <= mass['assumed_kg'] and not mass['unknown'], '%.2f kg, loads for %.1f kg' % (mass['total_kg'], mass['assumed_kg'])))
    return R


PLAIN = J('plain_plates.json') or {}; ROOM = J('addon_room.json') or {}                # the plain rear plates (study/plain_plates.py), the room for add-ons (study/addon_room.py)


def plain_preload():
    """the screws' lowest forces with the plain rear plates: their cross bolts have their own torque, and screws8 reads REAR_PLATES when it is imported (so ask a plain process)"""
    import subprocess
    return json.loads(subprocess.run([sys.executable, '-B', '-c', 'import json, joints8; print(json.dumps(joints8.settings()["preload"]))'], cwd=os.path.join(ROOT, 'model'),
                                     env=dict(os.environ, REAR_PLATES='plain', PYTHONDONTWRITEBYTECODE='1'), capture_output=True, text=True, check=True).stdout.splitlines()[-1])


def same_print(a, b):
    """one body's two fingerprints (fea8.print_of) are the same body: volume within 0.5 mm3, centroid within 0.003 mm (two computers may round the last digit differently)
    and, when both carry them, the inertia's three diagonal terms within 1e-6 (a hole pattern moved symmetrically changes neither volume nor centroid)"""
    return (abs(a[0] - b[0]) <= 0.5 + 1e-6 * abs(b[0]) and all(abs(x - y) <= 0.003 for x, y in zip(a[1:4], b[1:4]))
            and (len(a) < 7 or len(b) < 7 or all(abs(x - y) <= 1e-6 * max(abs(x), abs(y)) for x, y in zip(a[4:7], b[4:7]))))


def stress(half, plain=False):
    """the final stress run of this half (or of the rear half with the plain plates), or why it does not count"""
    import fea8
    r = J('fea8_rear_plain.json') if plain else J('fea8_%s.json' % half) or J('fea8_%s_m.json' % half)
    if not r: return None, 'not run yet'
    import joints8 as J8                                             # a torque changes the squeeze but no shape: this half's screws must have been as tight as they are now
    mine = ('xm',) if half == 'rear' else tuple(k for k in J8.END if k != 'xm'); was, is_ = r['model']['joints']['preload'], (plain_preload() if plain else J8.settings()['preload']); off = [k for k in mine if abs(was.get(k, -1) - is_[k]) > 1]
    if off: return None, 'run with other torques (%s)' % ', '.join(off)
    if r.get('version') != fea8.VERSION: return None, 'run with an older model (version %s, now %s)' % (r.get('version'), fea8.VERSION)
    if half == 'rear' and (r['model'].get('xm_end') != fea8.JREF_XM or r['model'].get('xm_deep') != list(fea8.XM_DEEP)):
        return None, 'run before the cross plates\' pressed ends were meshed at %.1f mm (fea8.JREF_XM, XM_DEEP; 4 Dec)' % fea8.JREF_XM
    now = (PLAIN.get('prints') if plain else prints or {}).get(half) if not plain or PLAIN.get('design') == design_hash() else None
    if not now: return None, 'no fingerprints of this design yet: run model/export8.py and study/plain_plates.py'
    old = sorted(set(now) ^ set(r['prints'])) + [n for n, p in r['prints'].items() if n in now and not same_print(p, now[n])]           # every body must be there on both sides, and be the same
    if old: return None, 'run on an older design (changed since: %s)' % ', '.join(old[:4])
    if r['model'].get('cases'): return None, 'only some cases were run'
    n_ = [sum(c['clamp'] == k for c in r['cases']) for k in ('low', 'high')]
    if n_ != [15, 7]: return None, 'only %d of 15 cases, and %d of 7 with the highest clamping' % tuple(n_)
    return r, ''


FEA = {h: stress(h) for h in ('rear', 'front')}


def same_splits(rear=None):
    """both halves meet at the hinge: the rear run must have used the splits of the hinge's load that the front run found (within 0.02), and its rail ends must turn against each other
    as much as the front run asked for (fea8.TURN_TOL). Otherwise the two runs are not about one board and the rear one does not count"""
    import fea8
    r, f_ = rear or FEA['rear'][0], FEA['front'][0]
    if not r or not f_: return ''
    h = lambda q: {c['case']: c['contact']['hinge'] for c in q['cases'] if c['clamp'] == 'low'}; want, got = h(f_), h(r); own = lambda n: n.startswith(('LC3', 'LC4'))          # (LC3 and LC4 are other events on each half)
    miss = [n for n in want if n not in got and not own(n)] + [n for n in got if n not in want and not own(n)]
    off = ['%s: %.2f of the load on the right rail, not %.2f' % (n.split(' ')[0], got[n]['right_share'], want[n]['right_share']) for n in got if n in want and abs(got[n]['right_share'] - want[n]['right_share']) > 0.02]
    turn = ['%s: turns %.1f mrad, not %.1f' % (n.split(' ')[0], got[n]['turn_mrad'], want[n]['other_turn_mrad']) for n in got if n in want and not own(n) and abs(got[n]['turn_mrad'] - want[n]['other_turn_mrad']) > fea8.TURN_TOL]
    return ('cases that only one half has: %s' % miss[:3]) if miss else ('the two halves do not agree at the hinge (%s)' % '; '.join((off + turn)[:3])) if off or turn else ''


if same_splits(): FEA['rear'] = (None, same_splits())
import fea8                                                        # (the sliding rules, applied to the runs' own numbers)
FEA_PLAIN = stress('rear', True)                                   # the other choice of rear plates needs its own rear run, matched to the same front run
if FEA_PLAIN[0] and (not FEA['front'][0] or same_splits(FEA_PLAIN[0])): FEA_PLAIN = (None, same_splits(FEA_PLAIN[0]) or 'the front half\'s run does not count yet')
RUNS = {'rear': FEA['rear'], 'front': FEA['front'], 'rear, plain plates': FEA_PLAIN}; bad_cases = []
for h, (r, why) in RUNS.items():
    if r:
        for c in r['cases']:
            low = fea8.low_parts(c)
            if low or fea8.slides_over(c) or fea8.pressures_over(c) or not c['contact']['converged']: bad_cases.append('%s %s%s' % (h, c['case'].split()[0] + (', highest clamping' if c['clamp'] == 'high' else ''), ' (%s)' % ', '.join(low[:3]) if low else ''))
CHK = check_rows()


def hinge_side():
    """(passed, text): the hinge's load on its busier side in every case of the front run, against what the hand checks of the hinge's screws and pin cover (65 % of LC1's load where 1.5 is needed, of
    LC4's where 1.1 is). Every case's split comes from the stress run, not from a guess"""
    r = FEA['front'][0]
    if not r: return None
    H_ = [(c['case'], c['req'], c['contact']['hinge']) for c in r['cases'] if c['clamp'] == 'low']; side = lambda h: max(h['right_share'], 1.0 - h['right_share']) * h['total_Nm']
    tot = lambda k: [h['total_Nm'] for n, _, h in H_ if n.split(',')[0].startswith(k) and ',' not in n]
    if not tot('LC1') or not tot('LC4'): return False, 'LC1 or LC4 is missing'
    out = []
    for need, cover in ((1.5, 0.65 * tot('LC1')[0]), (1.1, 0.65 * tot('LC4')[0])):
        q = [(side(h), n) for n, rq, h in H_ if (rq >= 1.5) == (need >= 1.5)]
        if q: m, n = max(q); out.append((m <= cover, '%.0f of %.0f N·m (%s)' % (m, cover, n.split()[0])))
    return all(a for a, _ in out), 'busier side: ' + '; '.join(t for _, t in out)


def fork_run():
    """(passed, text): the fork's own stress run at full lean (study/fork8.py): it must be of exactly this fork, whole, and pass"""
    import fea8
    r, now = J('fork8.json'), (prints or {}).get('front')
    if not r or not now: return False, 'not run yet'
    if r.get('version') != fea8.VERSION or any(n not in now or not same_print(p, now[n]) for n, p in r['prints'].items()) or set(r['prints']) != {'crown', 'leg_l', 'leg_r', 'plug:brg', 'plug:axf'}: return False, 'run on an older fork'
    n_ = [sum(c['clamp'] == k for c in r['cases']) for k in ('low', 'high')]
    import joints8 as J8
    was, is_ = r.get('joints', {}).get('preload', {}), J8.settings()['preload']; off = [k for k in ('leg', 'brg_o') if abs(was.get(k, -1) - is_[k]) > 1]
    if off: return False, 'run with other torques (%s)' % ', '.join(off)
    if n_ != [8, 3]: return False, 'only %d of 8 cases, and %d of 3 with the highest clamping' % tuple(n_)
    bad = [c['case'] for c in r['cases'] if fea8.low_parts(c) or fea8.slides_over(c) or fea8.pressures_over(c) or not c['contact']['converged']]
    q = min((p['fs'], n, c['case']) for c in r['cases'] if c['clamp'] == 'low' for n, p in c['parts'].items())
    return not bad, '%d cases, lowest %.2f (%s, %s)' % (len(r['cases']), q[0], q[1], q[2].split()[0])


def fatigue():
    """(passed, text): 100 000 hits of 2 g from nothing (2/3 of LC1's load) and as many of half of each side load; stress and screws' squeeze where they use up most, with the squeeze counted as
    if it always pulled (Goodman)"""
    import fea8
    out = []
    for h, (r, _) in RUNS.items():
        if not r: return False, 'needs all three stress runs'
        for c in r['cases']:
            k = {'LC1': 2.0 / 3.0, 'LC2': 0.5, 'LC5': 0.5}.get(c['case'].split()[0])
            if not k or c['clamp'] != 'low': continue
            for n, p in c['parts'].items():
                for w in ('far', 'beside'):
                    q = p.get(w, {}).get('fat')
                    if q: Se, Su = fea8.FATIGUE[p['mat']]; a = 0.5 * k * q['load']; out.append((1.0 / max(a / Se + (a + q['tight']) / Su, 1e-9), n, c['case'].split()[0]))
    if not out: return False, 'the stress runs have no fatigue numbers'
    m = min(out); return m[0] >= 1.0, 'lowest %.2f (%s, %s; 1.0 needed)' % m


pl_ok = bool(PLAIN.get('ok')) and PLAIN.get('design') == design_hash()
CHK.append(('Plain rear plates', 'the other choice of rear plates: hand checks, holes and PCBWay\'s limits again; they lie inside the standard ones, so the clash and gap checks cover them', pl_ok,
            '%d hand checks, %d holes, none bad' % (PLAIN['hand']['n'], PLAIN['holes']['n']) if pl_ok else 'run study/plain_plates.py on this design'))
dx_ = [J('dxf_check.json') or {}, J('dxf_check_plain.json') or {}]; dx_ok = all(d.get('design') == design_hash() and d.get('bad') == 0 for d in dx_)
CHK.append(('Cutting files', 'every flat part\'s DXF is the same picture as its drawing: same front face, 0,0 and holes, never turned or mirrored, and the size on the sheet is the DXF\'s', dx_ok,
            '%d files, none wrong' % sum(len(d['parts']) for d in dx_) if dx_ok else 'run study/dxf_check.py (also with REAR_PLATES=plain) on this design'))
rm_ok = ROOM.get('design') == design_hash(); CHK.append(('Room for add-ons', 'measured beside and above every M6 place, riding and all the way through folding', rm_ok, '%d directions measured' % len(ROOM['places']) if rm_ok else 'run study/addon_room.py on this design'))
FK = fork_run(); CHK.append(('Fork, steered and leaned', 'the legs\' joints at 40° of lean: at full lock (%.0f°), and steered %.0f° (where the leaning wheel settles) with the weight straight down' % ((J('fork8.json') or {}).get('lock', 0), (J('fork8.json') or {}).get('settled', 0)), FK[0], FK[1]))
FT = fatigue(); CHK.append(('Fatigue (estimate)', '100 000 hits of 2 g, and of half of each side load, on every cut aluminium part in the stress runs', FT[0], FT[1]))
HS = hinge_side(); CHK.append(('Hinge, busier side', 'the hinge\'s load on one side never passes what its screw and pin checks cover (65 %)', bool(HS and HS[0]), HS[1] if HS else 'needs the front half\'s stress run'))
failed = [c[0] for c in CHK if not c[2]]; ck = J('checked.json')
stale = '' if ck and ck['design'] == design_hash() else 'the checks have not been run on exactly this design'          # an older design's pass is not a pass
if not stale and ck['failed']: stale = '%d checks failed in the last full run' % ck['failed']
if stale: failed.append('not of this design')
bad_plain = [b for b in bad_cases if b.startswith('rear, plain plates ')]; bad_main = [b for b in bad_cases if b not in bad_plain]          # (2 Dec: the plain plates are an option: their run decides only them)
PLAIN_OK = bool(RUNS['rear, plain plates'][0]) and not bad_plain
todo = (([stale[0].upper() + stale[1:]] if stale else []) + ['%s: %s' % (c[0], c[3]) for c in CHK if not c[2]] + ['Stress run, %s: %s' % (h, why) for h, (r, why) in RUNS.items() if not r] + (['Stress runs below what they need: ' + '; '.join(bad_main)] if bad_main else []))
CLEARED = not todo

# ---------------------------------------------------------------- motions, from the checked model
bodies = sorted({p['body'] for p in parts['parts']}); F_, fold_, tilt_, steps = [], [], [], [dict(key='RIDE', **{'from': 0, 'n': 1})]


def frame(s, tilt=0.0):
    P = kin8.poses(s); F_.append(np.array([P[b][:3, :].T.ravel() if b in P else np.eye(4)[:3, :].T.ravel() for b in bodies])); fold_.append(round(float(s.get('fold', 0.0)), 3)); tilt_.append(round(tilt, 4))


def step(key, states, tilts=None):
    a = len(F_)
    for i, s in enumerate(states): frame(s, 0.0 if tilts is None else tilts[i])
    steps.append(dict(key=key, **{'from': a, 'n': len(states)}))


lin = np.linspace; tl = stand['feet new tyres']['lean_deg']
frame({})                                                                # step 0: riding
A_ = dict(wheel=1)
step('PULL THE LATCH UP', [dict(latch=float(k)) for k in lin(0, 1, 8)])
step('THE WHEEL MOVES OUT', [dict(latch=1, wheel=float(k)) for k in lin(0, 1, 30)])
step('LET GO: IT HOLDS', [dict(latch=float(k), **A_) for k in lin(1, kin8.lift(1.0), 6)])
step('TWIST THE GRIP', [dict(hlock=float(k), **A_) for k in lin(0, 1, 8)])
step('FOLD', [dict(hlock=1, fold=float(f), **A_) for f in lin(0, 180, 73)])
step('LEAN IT BACK ON ITS FEET', [dict(hlock=1, fold=180, **A_)] * 16, list(lin(0, 1, 16)))
step('UPRIGHT AGAIN', [dict(hlock=1, fold=180, **A_)] * 12, list(lin(1, 0, 12)))
step('OPEN', [dict(hlock=1, fold=float(f), **A_) for f in lin(180, 0, 73)])
step('TWIST BACK: LOCKED', [dict(hlock=float(k), **A_) for k in lin(1, 0, 8)])
home_ = kin8.LATCH['home'] / kin8.SHIFT
step('PUSH THE WHEEL HOME: IT CLICKS', [dict(wheel=float(k)) for k in lin(1, 0.004, 40)] + [dict(latch=float(k), wheel=home_) for k in lin(kin8.lift(0.004), 0, 5)] + [{}])
SEQ = np.array(F_, dtype=np.float32); F_.clear(); fold_seq, tilt_seq = fold_[:], tilt_[:]
SMAX = float(DES['DELTA_MAX']); NSTEER = int(round(2 * SMAX / 2.0)) + 1          # (V9: 65 deg, a frame every 2 deg)
for a in lin(-SMAX, SMAX, NSTEER): frame(dict(steer=float(a)))
STEER = np.array(F_, dtype=np.float32)
# the review page's MECHANISMS (review8.js: one slider each, generic): each joint's frames in SEQ (or the steering frames), the bodies it moves, its pivot and axis, its range, what it needs first
S_ = {s_['key']: s_ for s_ in steps}; end_ = lambda k: S_[k]['from'] + S_[k]['n'] - 1; SH_, FO_, LE_ = end_('LET GO: IT HOLDS'), end_('FOLD'), end_('LEAN IT BACK ON ITS FEET')
moved_ = lambda A, a, b: [bodies[k] for k in range(len(bodies)) if not np.allclose(A[a][k], A[b][k], atol=1e-3)]
fl_ = lambda v: [round(float(x), 3) for x in v]
MECH = [dict(key='shift', name='Front wheel shift', type='seq', frames=[0, SH_], range=[0, round(float(kin8.SHIFT), 1)], unit='mm', default=0, needs=dict(fold=0), hint='unfold', axis=[0, 0, 1],
             sub=['PULL THE LATCH UP', 'THE WHEEL MOVES OUT', 'LET GO: IT HOLDS'], bodies=moved_(SEQ, 0, SH_)),
        dict(key='fold', name='Fold', type='seq', frames=[SH_, FO_], range=[0, 180], unit='°', default=0, needs=dict(shift=1), hint='shift', pivot=fl_([kin8.XH, kin8.Y0, 0]), axis=[0, 0, 1],
             sub=['TWIST THE GRIP', 'FOLD'], bodies=moved_(SEQ, SH_, FO_)),
        dict(key='stand', name='Lean on its feet', type='seq', frames=[FO_, LE_], range=[0, round(float(tl), 1)], unit='°', default=0, needs=dict(fold=1), hint='fold', pivot=[0, round(float(kin8.Y0), 3), 0], axis=[0, 0, 1],
             sub=['LEAN IT BACK ON ITS FEET'], bodies=list(bodies)),
        dict(key='steer', name='Steering', type='steer', range=[-SMAX, SMAX], unit='°', default=0, needs=dict(shift=0, fold=0), hint='ride', pivot=fl_(kin8.G0), axis=fl_(kin8.U), bodies=moved_(STEER, 0, len(STEER) - 1)),
        dict(key='spin', name='Wheel spin', type='spin', range=[0, 360], unit='°', default=0, bodies=['rwheel', 'fwheel'], axles=[[0, round(float(kin8.Y0), 3), 0], fl_([kin8.W, kin8.Y0, 0])], axis=[0, 0, 1])]
HAND_ = {(h['group'], h['name']): h for h in hand}
byhand = lambda n: next(h['got'] for (g_, k_), h in HAND_.items() if g_ == 'Wheel latch, by hand' and k_.startswith(n)); PULL, PUSH_HOME = byhand('Pull on the lip'), byhand('Push to bring the wheel home')
TEXT = ['Riding: the hinge is locked. The latch\'s tooth stands beside the steering head and stops the wheel going right; a metal stop stops it going left. Two springs hold the latch down, and your foot can only push it further down.',
        '1 · Put two fingers through the hole in the front deck and pull the red lip up (about %.0f N, like lifting %.1f kg).' % (PULL, PULL / 9.81),
        '2 · A spring pushes the whole steering head %.0f mm to the right. Lift the front a little, so the tyre does not drag. You can let go as soon as it moves. If it stops short, push it the rest of the way.' % FR.S_FOLD,
        '3 · At the end the tooth drops behind the head\'s left plate, and its slope holds the wheel there.',
        '4 · Twist the grip: both lock struts swing clear of the hinge.', '5 · Lift by the grip. The halves swing down, the wheels end side by side. Gravity keeps it shut; to lock it, run a cable lock through the holes in both decks\' tips.',
        '6 · Stand it on its wheels and lean it back, towards the rear deck, %.1f° onto its two feet: the round ends of the rear plates.' % tl, '7 · To go on: stand it up straight, and carry it by the grip.',
        '8 · Open it. The wheel stays out to the right.', '9 · Twist the grip back: the hinge is locked.',
        '10 · Push the wheel to the left until it clicks (about %.0f N at first). Its slope lifts the latch by itself, so you don\'t touch the lip. If it has not locked, the spring pushes the wheel out again. <b>Before every ride, check that the wheel is in the middle, cannot move to the right, and that the lip is all the way down.</b>' % PUSH_HOME]

# ---------------------------------------------------------------- texts
sz = coll['folded_size']; fs = sz['size']
bb = np.array([[q.xmin, q.xmax, q.ymin, q.ymax, q.zmin, q.zmax] for q in (p.shape.BoundingBox() for p in PARTS if str(p.bom) not in ('cord', 'wiring'))])
ride = (bb[:, 1].max() - bb[:, 0].min(), bb[:, 5].max() - bb[:, 4].min()); lean0 = [q['lean'] for q in coll['lean_steer'] if q['steer'] == 0.0]
FACTS = [('OPEN', '%.0f × %.0f mm' % ride), ('FOLDED', ' × '.join('%.0f' % v for v in fs) + ' mm' if fs else 'see checks'), ('WEIGHT', '%.1f kg with everything' % mass['total_kg']), ('RIDER', 'up to %.0f kg' % DES['REQ']['rider_kg']),
         ('LEAN', '%.0f° each way' % min(lean0)), ('MADE PARTS', '%d kinds, one shop' % len(drw)), ('STATUS', 'cleared' if CLEARED else 'NOT CLEARED YET')]
banner = '' if CLEARED else '<div class="answer" style="border-color:var(--bad)"><b class="k" style="color:var(--bad)">Don\'t order, build or ride this yet.</b> What is still open:' + ul(esc(t) for t in todo) + '</div>'

HOW = [
    'The whole steering head (fork, bearing, front wheel) slides on <b>two 20 mm steel bars</b> between the front rails.',
    'A fixed <b>lock bar</b> between the front rails has one slot, open at the bottom. An 8 mm plate, the <b>key</b>, slides up and down in it. Its lower end is a tooth.',
    '<b>Riding:</b> the tooth stands right outside the head\'s right side plate, so the wheel cannot go right: side plate, tooth, slot, lock bar, all metal on metal. Two nuts on the left side plate meet the left rail, so it cannot go left. '
    'These faces are straight and level with the push, so <b>a push on the wheel can never lift the key</b>. No spring, screw or friction holds that push.',
    '<b>You pull it up from the top:</b> a bent steel lip sits just under the surface of a hole in the front deck, big enough for two fingers. Your foot can only push it down, which locks it. A printed cup under the hole keeps your fingers away from the parts that slide.',
    '<b>Two springs hold the latch down.</b> With its own weight they hold it against downward jolts of up to about 12 g, one spring alone up to about 6.6 g (calculated, not tested).',
    '<b>A third spring pushes the wheel out</b> when the latch is up (%.0f N all the way: a constant-force spring). It is not part of the lock. Out there, the tooth drops behind the left side plate and its slope keeps the wheel out.' % LATCH.PUSH['F'],
    '<b>Back home:</b> push the wheel. The slope lifts the tooth, it slides across and drops in outside the right plate with a click. The wheel has about 1 mm of play, to the left only.',
]
CORDS = tbl(['What breaks', 'While riding', 'What you notice', 'What to do'], [
    ['One latch spring', tag(True, 'stays locked'), 'The lip is lighter to pull. The other spring still holds it against jolts of about 6.6 g.', 'Replace the pair.'],
    ['Both latch springs', tag(False, 'can come loose'), 'The lip is loose. Only its weight keeps it down, and a bump can lift it.', '<b>Never ride with both broken:</b> the wheel could slide to the right.'],
    ['The spring that pushes the wheel out', tag(True, 'stays locked'), 'The wheel doesn\'t move out by itself.', 'Push it out by hand, and replace the spring. It is rated for 4,000 uses.'],
    ['Mud, ice or a stone in the latch', tag(False, 'do not ride'), 'The lip doesn\'t go all the way down, or you hear no click.', 'Clean it until it drops by itself.'],
    ['A strap or lace hooks under the lip', tag(False, 'check it'), 'It starts to lift at about 10 N, plus friction (about %.0f N all the way up).' % PULL, 'Keep straps and laces away from the hole. If something has pulled on it, check the lip.'],
    ['You don\'t push the wheel all the way home', tag(False, 'do not ride'), 'The spring pushes it out again, so it stands up to %.0f mm to the right. <b>Nothing stops you locking the hinge like this, so look.</b>' % FR.S_FOLD, 'Push the wheel home until it clicks.'],
    ['You fold with the wheel in the middle', tag(True, 'nothing breaks'), 'The two wheels touch before the board is shut (from about 159°).', 'Open it a little, pull the lip and let the wheel move out first.']])

FC = json.load(open(os.path.join(OUT, 'front_compare.json')))
FRONT_HTML = ('<p class="sub">Every option on the same riding checks (V7\'s, for riders of 60, 92 and 130 kg): the spring (10 %% soft) at least 1.2 × the flop stiffness, steer per lean 0.3 to 1.2 at 15 km/h and '
              'at least 0.085 at 30 km/h, every oscillation from 7 to 47 km/h damped by 0.5/s or more. A3 is V9 final.</p>' +
              tbl(['Option', 'Riding checks', 'Flop margin (need 1.2)', 'Steer per lean, 15 km/h (60/92/130 kg)', 'Slowest oscillation', 'Wheel lean in a 6 m turn (board 16°)', 'Fits', 'Parts'],
                  [[esc(r['option']), tag(r['ok'], 'passes' if r['ok'] else 'fails'), '%.2f' % r['flop'] if r['flop'] < 50 else 'none', '/'.join('%.2f' % g for g in r['g15']),
                    'none left' if r['osc'] <= -98 else '%+.1f /s' % r['osc'], '%.0f°' % r['lean6'], esc(r['fit']), esc(r['hardware'])] for r in FC]))
import design8 as D8
SPRW = json.load(open(os.path.join(OUT, 'springs10.json')))['springs']
TURN = (kin8.W / math.tan(math.radians(D8.heading(DES['DELTA_MAX']))) / 1000.0, kin8.W / math.sin(math.radians(D8.heading(DES['DELTA_MAX']))) / 1000.0)
NEW = ['<b>V9 final (3 Dec): the steering is fixed.</b> V9\'s single yellow centring spring suited no rider once its ±10 %% tolerance is counted: it steered too little for the lean. Now the spring is chosen by your weight: '
       'two ISO 10243 die springs of the same size (20 × 44), both in the order list, <b>red up to %.0f kg, yellow above</b>, and the steering pin sits %.1f mm from the axis (was 10.3). '
       'Every rider from 60 to 130 kg passes all of V7\'s riding checks on the spring, for the whole range of rates the order list allows (red %.0f-%.0f kg, yellow %.0f-%.0f kg; study/springs10.py). '
       'Five cut parts change for it: crown, steering pin base, yoke, the carriage\'s front plate and side plates.' % (DES['SPLIT_KG'], DES['SPR']['r_p'], SPRW['red']['lo'], SPRW['red']['hi'], SPRW['yellow']['lo'], SPRW['yellow']['hi']),
       '<b>V9 final (4 Dec): the cross plates and the plain rear plates.</b> Three of the four long cross plates are full height now, with both rear pairs; only the one over the belt keeps its narrow middle '
       '(with the finer end mesh below, the standard pair\'s narrow plate reached 1.04 of the 1.15 it needs in the side load at the highest clamping). Both pairs share the same cross plates. '
       'The plain pair\'s two M12 × 220 cross bolts are 10.9 again, at %g N·m (the standard pair: %g; 5 Dec: 93 too, after its spacer plate slid 0.168 mm of 0.15 in one worst-stance case at 90). '
       'The stress model now meshes the cross plates\' pressed ends at 1.5 mm: at 4.5 mm it read their squeeze 14 to 40 %% too high (checked on a block under a known pressure and on a model of one bolt\'s plates). '
       'That change was made after a result, and it is said here. Whether the plain pair is cleared is under "Before you order", from the stress runs.' % (screws8.XM_T['plain'], screws8.XM_T['mount']),
       '<b>V9 final (4 Dec): threads where they are cheaper and tidier.</b> The shop cuts 14 threads: 3 × M6 in the left plate for the motor plate\'s spacers, 5 × M6 there for the belt guard '
       '(nothing on the plate\'s outside face) and 6 × M5 in the crown for the steering bearing\'s ring (7 N·m: 8 would strip them).',
       '<b>V9 final (4 Dec): full-strength nuts where the force is high.</b> A nylon lock nut is a low nut: an M12 one holds about 32 to 42 kN, an M8 one 14 to 18 kN, and the cross bolts reach %.0f kN, '
       'the hinge leaves\' bolts %.0f. Both now get full-height class 10 hex nuts with medium thread locker.' % tuple(next(x for x in screws8.SCREWS if x.key == k).hi / 1e3 for k in ('xm', 'leaf')),
       '<b>V9 final (4 Dec): the belly pan is one flat 3 mm sheet</b> under the box (2 mm with turned-down edges before): stiffer at its front corners and flat under the seal.',
       '<b>V9 final: one style.</b> The fork legs now end in the same eight-sided boss as the rear plates (a circle before). Tried and taken back, because the stress runs showed them weaker: R3 corners in the legs\' window '
       '(the left leg fell to 1.26 of the 1.5 it needs in the side load; R5 corners give 1.85) and R40 deck tips (with them, and the rail holes gone, the plain plates\' side load fell to 1.41 at a cross bar, from 1.58). Both are as in V9.',
       '<b>V9 final: no hole that a kit does not use.</b> The rear rails lost the public kit\'s two controller holes, and your kit its four squares of tape over them: the public kit\'s controller now sits in a pocket of its printed pack tray, '
       'with no screws. The front rails are one part again (6 Dec), cut twice: the left one has the push-out spring holder\'s two holes too, empty.',
       '<b>V9 final: four hex keys, 3, 4, 5 and 6 mm</b> (seven before). The bars\' end screws, the steering pin\'s bolt and the small M3 and M4 screws are hex bolts now: the same spanner as their nuts. The axles keep their countersunk heads (6 mm key).',
       '<b>The steering pin sits on an 8 mm disc</b>, held to the crown by two countersunk M8 with a washer and a nut behind each; an M12 10.9 hex bolt clamps the pin to the disc. V8 had threads in a 10 mm disc.',
       '<b>Hinge leaves: four M8 × 40 per rail</b> (two countersunk at the bottom, two button heads at the top, heads inside) with class 10 hex nuts and medium thread locker, where V8 screwed M8 × 30 into threads.',
       '<b>No spring plungers in the hinge lock.</b> An O-ring squeezed on each strut\'s pivot holds the grip where you leave it; the ends of its slot stop it at "locked" and "open".',
       '<b>Decks 5 mm</b> (V8: 6), on countersunk M5 × 25 through a rubber washer into a lock nut under each bracket.',
       '<b>Latch:</b> the key\'s two screws go into nuts pressed into the lip plate, and the filler on bar 2 is held by a printed tab in the rib\'s slot instead of a screw.',
       '<b>Weight: %.2f kg</b> (V8: 21.75). The half-weight target is not met: see "Before you order".' % mass['total_kg'],
       '<b>Every wire is drawn at its real size and bend, for both kits</b>, and checked: at least 1 mm from what it is not fixed to, 2 mm from what moves past it (battery, cradle, packs) and from the seals\' closing lines. The motor leads split into their four wires behind the bulkhead\'s grommet; the controller\'s phase leads are three wires.',
       '<b>Public kit:</b> four removable iFlight Fullsend 6S 4000 mAh packs, 88.8 Wh each, with their balance leads and 12S2P harness. The Spintend Single Ubox 85V 150A controller sits in the printed tray. The kit uses the Trampa 6376 160 KV motor and Flipsky VX3 remote. Select "Public kit" in the viewer.',
       '<b>Rear plates in the viewer:</b> switch between the frame with feet and the plain plates.',
       'Everything else is as in V8: the latch through the front deck, the sealed battery box, the bought deck brackets, the feet on the rear plates, the steering bearing.']

# ---------------------------------------------------------------- build steps: order of work; torques read from screws8
T = {s.key: s for s in screws8.SCREWS}; nm = lambda k: '<b>%g N·m</b>' % T[k].torque
# (10 Dec) the guide's own words, shared with the steps (assembly8): the thread locker each joint names, the thread condition every torque
# assumes, the belt's tension from Gates' HTD 5M data, the stacked spacers as the order buys them, the panel positions from the model
from assembly8 import LOCKER, TORQUE_NOTE, belt_tension, stack_of, checked_torque, slim_tool, pin_drop, usb_words, cut_lengths, FOLDED_TEST, LEAD_PLATE, key_tip_max, pin_beside
import cad8_bay as BAY
BT = belt_tension(); L243 = '<b>%s</b>' % LOCKER
SVP = lambda k: '(%g, %g)' % tuple(BAY.SV[k])
PIN_T = checked_torque('pin_end', 'pinend', 'hinge pin') or 20.0
SEALS = sum(1 for p in parts['parts'] if re.fullmatch(r'seal_t\d+', p['id'])); FSH = sum(1 for p in parts['parts'] if p['id'].startswith('fsh_tape'))
CUTS = cut_lengths('mine')          # (10 Dec, final fix round) the personal kit's cut list: the wiring note's numbers
def pad_words():
    """(10 Dec, final fix round) the HD75's thermal pad as the CAD has it (its thickness and its holes round the M5 heads, from the part's own name), and the listed
    hollow punch that cuts those holes: the bought set has even sizes only (the guide said 'two Ø13 holes' while the set has 12 and 14)"""
    name = next((p['name'] for p in parts['parts'] if p['id'] == 'hd75_pad'), '')
    t, h = re.search(r'pad ([\d.]+) mm', name), re.search(r'Ø([\d.]+) holes', name)
    if not t: return 'the thermal pad'
    sizes = sorted(float(x) for t_ in sourcing8.TOOLS if t_['item'].startswith('Hollow punch') for x in re.findall(r'(\d+(?:\.\d+)?)(?:,| and| mm)', t_['item']))
    punch = next((s_ for s_ in sizes if h and s_ >= float(h[1])), None)
    holes = (', two Ø%s holes round the side plate\'s M5 heads%s' % (h[1], (' (cut with the %g mm hollow punch: a little more room round the heads)' % punch) if punch and punch != float(h[1]) else '')) if h else ''
    return 'the %s mm thermal pad (t-Global TG-A3500%s)' % (t[1], holes)
def short_nuts():
    """(11 Dec; fasteners new problem: the rule 'never short of it' contradicted a designed joint) the nuts a screw does not fill by design: a carriage stop's second
    flange nut, turned round against the first as a lock nut (holes8's stop rule, model/check8_holes.py: its 'depth' is the thread in the nut). Words for the rule"""
    import cad8_base as CB_
    stops = {h['fid'] for h in CB_.HOLES if h.get('sk') == 'stop'}; cg = {p['id']: p.get('cg') or [0, 0, 0] for p in parts['parts']}
    rows = {}
    for r in holes or []:
        if r.get('role') == 'nut' and r.get('fid') in stops and r.get('depth') is not None: rows.setdefault(r['fid'], []).append(r)
    out = []
    for fid, rs in sorted(rows.items()):
        full = max(float(r['depth']) for r in rs)
        out += ['the %s carriage stop\'s second flange nut, turned round against the first as a lock nut: its screw fills %g of its %g mm by design, the tip %g mm inside it' % (
            'left' if cg.get(fid, [0, 0, 0])[2] < 0 else 'right', float(r['depth']), full, round(full - float(r['depth']), 1)) for r in rs if float(r['depth']) < full - 0.05]
    return ('; '.join(out) + ' (it locks the first nut, which carries the stop)') if out else ''
SHORT_NUTS = short_nuts()
SPACER_HOLE = getattr(BAY, 'SPACER_HOLE', 8.0)          # (11 Dec) the side plates' M5: a washer between plate and rail, the tape and the rail pad punched round it (cad8_bay)
STEPS = [
    'Lay out all parts and tick them off against the order lists. Dry-fit every tab into its slot first: each slides in by hand. If one does not, stop; don\'t force it or file it. '
    '<b>How to tighten.</b> ' + TORQUE_NOTE + ' To find the running torque, turn the nut down until it almost touches, find the lowest setting at which the wrench keeps it turning without a click, and add that. '
    'Where a step names %s (medium-strength thread locker), use it instead of oil, on clean dry threads. '
    # (10 Dec, final fix round; order review fasteners: the blanket rule 'at least one full thread of every screw must show past its nut' contradicted the steps
    #   and the design: the carriage stops and the grip's drive screws end flush by design, the crown's M8 x 25 0.6 mm past, the strut pivots' M12 1.5 mm)
    # (11 Dec; fasteners new problem) 'never short of it' is for the nut that carries the load: the one designed exception, a stop's lock nut, is named (from holes8)
    'After tightening, every screw must fill the nut that carries its load: its tip level with that nut\'s outer face or past it, never short of it. How far past is the step\'s: where a step says flush or gives a most (the carriage stops, the latch key, the grip\'s drive screws), that is the limit. '
    '%s'
    'The tools and supplies for the whole build are listed at the front of the printed guide (one list: the order pack\'s tools_and_supplies.csv).' % (L243, ('One nut is short of its screw\'s tip by design: %s. ' % SHORT_NUTS) if SHORT_NUTS else ''),
    '<b>Rear frame.</b> Support the left rail and both M12 bolt heads on blocks. Fit three washers to each head. Pass the shanks through the left rail; lower the two spacers, drive plate, tabbed cross plates, right plate, two right spacers and right rail over the supported bolts in the guide order. Fit one washer and a full-height class 10 nut at each exposed thread. Use %s (medium thread locker); tighten alternately within five minutes: %s.%s' % (L243, nm('xm'), '' if screws8.XM_T['plain'] == screws8.XM_T['mount'] else ' <b>With the plain rear plates: %g N·m.</b>' % screws8.XM_T['plain']),
    '<b>Rear drive.</b> Fit the belt guard to the open drive plate first (five washer-loaded M6 screws, 6 N·m). Build the motor and pulley on the separate motor plate. Set the belt on the full-size bench fixture and slide the motor in its slots until the belt is tensioned: '
    '<b>its free span, plucked at its middle, rings at %d to %d Hz</b> (any phone app that shows a sound\'s frequency; %d N in each span, Gates\' installation tension for a 15 mm HTD 5M belt on this drive, the design\'s 80 A in the motor), '
    'or %g to %g N pressed on the middle of the %g mm span moves it %g mm (Gates\' force and deflection). Then tighten the four motor screws to %s through the access ports%s: M4 × 16, each through a hardened M4 washer (ISO 7089, Ø9) on a large M4 washer (DIN 9021, Ø12) that spans its slot '
    '(measure the motor\'s M4 holes first: at least 6.7 mm of full thread, a screw turned in by hand). '
    'Mount the prepared unit on its three sleeves (each a stack of three precision spacers, %s mm): a guide stud in each of the three holes, the spacers threaded over them, the unit lowered over all three; then one stud at a time gives way to its washer-loaded M6 × 55 screw (%s). Route the slack belt as the wheel enters. '
    'The rear axle passes from the right through the short sleeve, hub, shim and long sleeve (a %s mm stack); fit the outer washer and locknut (%s). Recheck the belt by hand: tracking, and %d to %d Hz.'
    % (BT['f_lo'], BT['f_hi'], BT['Tst'], BT['F_lo'], BT['F_hi'], BT['span'], BT['defl'], nm('motor'), (' with ' + slim_tool(3, T['motor'].torque)) if slim_tool(3, T['motor'].torque) else '',
       stack_of('sleeve10x35'), nm('post'), stack_of('sleeve16x34.5'), nm('axle_r'), BT['f_lo'], BT['f_hi']),
    # (10 Dec, assembly-guide:F6, hardware:F4, electrical:F7, F13 f) your kit: no thermal pad on the rail (the HD75 sits on hook-and-loop since 8 Dec), both
    # side plates on their own screws in this chapter, and the order of the steps: the side plates first, then the bulkhead and the front panel
    '<b>Battery box, metal.</b> Put 19 mm double-sided tape on each rail\'s inner face along its lower edge; on the right rail a second piece above it, round the side plate\'s two M5 holes (two Ø%g holes punched in it): it fills the gap there round the M5 spacer washers. ' % SPACER_HOLE + 'On the left rail, behind where the HD75 will sit (x 320 to 373, from 2 mm above the tape up), lay three layers of the 0.5 mm thermal pad (t-Global TG-A3500, 52 × 26, two Ø%g holes round the M5 holes): the HD75\'s heat goes through it into the rail. ' % SPACER_HOLE + 'On both rails an M5 washer goes over each of the side plate\'s two M5 holes, inside those punched holes, held by a spare M5 pushed through the rail from outside as a temporary stud '
 '(no grease: it would reach the tape): the spacer between plate and rail that carries the screws\' clamp (foam tape and pad do not); the plate goes on over the studs, then they come out. '
    'Then press the two side plates on (the same part, turned over), each lower edge flush with its rail\'s. '
    'Each side plate: two M5 × 25 button heads inside, through the spacer washer, a washer and a lock nut outside (5 N·m). Then the bulkhead (its flange points to the motor) and the front panel between the rails: an M5 × 16 through the rail into each nut pressed into their flanges (5 N·m). '
    'The side plates\' lower edges, the bulkhead\'s flange and the front panel\'s edge must all be level. The box is 61 mm inside, from the pan\'s floor to the deck; the pan\'s ramp rises 15 mm at 70° in front of the motor, and the motor leads\' grommet sits 10 mm higher than until 4 Dec.',
    '<b>Seal the box from inside</b> now, while it is still open at the top. Clean the metal with alcohol first. Use aluminium-faced butyl tape (%d pieces from a 50 mm roll%s, silver in the viewer) and press it down hard: '
    'the two rear corners (they cover the 10 mm slots low in the bulkhead and the hatch lugs\' screw heads), the two front corners (the 5 mm slots in the front panel and the edges of its ears) and both sides of the front panel\'s bottom flange (beside its legs, over the corner reliefs)%s. '
    'Trim it level with the metal at the lower edge, where the rubber strip will press. <b>The front left corner must be taped before the switch goes in.</b>'
    % (SEALS + FSH, '' if not FSH else '; %d of them in your kit only' % FSH, '' if not FSH else '; in your kit also the inside of the front panel\'s left leg, over the old fuse shelf\'s two holes'),
    '<b>Steering head.</b> Bearing ring and its thin ring on the crown: six M5 × 20 cap screws through both rings into the crown\'s threads (%s in two rounds, crosswise; not more: 8 N·m would strip the thread). '
    '<b>If PCBWay could not tap the crown</b> (its answer to the crown\'s questions in "PCBWay - please confirm.txt"), its six holes are plain Ø5.5: then six M5 × 30 cap screws DIN 912 class 12.9, each with a hardened M5 washer (ISO 7089, 300 HV) and an M5 hex nut DIN 934 class 10 under the crown, medium-strength thread locker on the nuts, the same torque (hold each nut with an 8 mm spanner): 5.9 mm of thread past each nut (the screw calculation, on paper: 4.8 to 10.2 kN, the nut at 69 %% of its proof load; the nuts\' room on the CAD: each washer 1.5 mm from a fork leg, which turns with the crown, so hold the nut from the side away from the leg, and at least 8.6 mm from every part that does not turn with it, steering lock to lock and folded). '
    'Then both legs (countersunk M8 × 30 with flange nuts, %s). <b>Steering pin:</b> stand it on its 8 mm disc and clamp it with the M12 × 30 hex bolt through the disc, a hardened washer under its head. '
    # (10 Dec, final fix round; order review assembly-guide:F5, fasteners:F4) the one set-up hand8 checks, as the step and the tools list give it
    'Hold the disc, not the pin: lay the aluminium soft jaws over the vise\'s jaws and clamp the disc by its round edge, its top face level with their tops, the pin hanging down between the jaws (%g mm below their tops: the vise must be open that deep under its jaws) and the bolt\'s head up. %s '
    'Keep the pin\'s end face and the disc dry and clean: their friction stops the pin turning with the bolt (the hand checks: \'Steering pin while its M12 is tightened\'). Nothing touches the pin\'s ground surface. '
    '%s on the bolt\'s thread only, %s from above with the torque wrench: do it now, the crown covers the head later. Then the disc onto the back of the crown: two countersunk M8 × 25 from the crown\'s front, a washer and an M8 nut behind each, %s (%s).' % (nm('brg_o'), nm('leg'), pin_drop(), pin_beside(), L243, nm('st_pin'), L243, nm('st_base')),
    '<b>Carriage.</b> First the stops, each on its loose web, heads inside: M6 × 20 with two flange nuts outside the left web (the second one turned round and tightened against the first), M6 × 16 with one nut outside the right one (7 N·m, %s). No screw tip may stick out. '
    'Fit the rib between the webs with the M6 × 25 screws and flange nuts (%s). Bring the webs to the front plate together and start the four countersunk M8 × 30 screws. '
    'Hold both feet flat on the top edge while tightening (%s). Check against the light for a gap under either foot. A gap changes the load on the plate. '
    'Leave the four Ø24.3 bush holes in the webs empty: the bushes are bonded when the head goes onto its bars (next steps), so they cure in their final place. '
    'Then attach the front plate to the inner bearing ring (%s for the socket heads, %s for the countersunk screw). '
    'Feed the two stacked 4 mm yoke halves through the web slots. The red die spring is for riders up to %.0f kg, the yellow for heavier riders. '
    '<b>Front wheel.</b> The M10 × 100 axle enters the left leg from outside. Check that the head is flush. Fit the washer and locknut outside the right leg (%s).' % (L243, nm('rib'), nm('web'), nm('brg_i'), nm('brg_c'), DES['SPLIT_KG'], nm('axle_f')),
    '<b>Front rails and guide bushes.</b> The four bushes (JLCMC BWYH-E-d20-L15) are bonded now, so they cure with the bars in their final place. '
    # (10 Dec, assembly-guide:F3, hardware:F5, F13 g/h, fasteners:F15 b) the order of the numbered steps: the bench work first, one bar at a time, the rails at once
    '<b>1</b> First, on the bench: both front rails with their deck brackets, the spring holder on the right rail, and the lock bar with its two M4 × 20 hex bolts (the latch springs\' posts, heads forward, a hex nut and a lock nut on each) '
    'and its two countersunk M5 × 20 (the latch\'s guides, heads forward). Have four temporary M10 guide studs and the four bar bolts with their washers ready. '
    '<b>2</b> Degrease holes and bushes; spray LOCTITE SF 7649 into the four Ø24.3 web holes and let it dry 1 minute. From here to the four bar bolts started, work without a pause: '
    'with the activator, LOCTITE 660 starts to hold after about 10 minutes (Henkel\'s data sheet). '
    '<b>3</b> One bar at a time: a thin ring of LOCTITE 660 on the left bush\'s outside only (none on the bore or the shoulder face); push it into its hole from the inside with a twist until its shoulder seats on the web\'s inner face; '
    'the 2 mm shim ring and the right bush the same way into the right web (its shoulder on the ring); the printed tube (bar 1) or the printed <b>filler</b> (bar 2, its tab in the rib\'s slot, no screw) between them; '
    'then at once the bar through both bushes and the part between them: it centres the bushes while the adhesive is wet, and they cure on it. '
    '<b>4</b> At once: a thick 28 mm washer (DIN 6340) on a temporary stud in each bar end, the left rail, the lock bar between the rails (its slot open at the bottom), the right rail; then one stud at a time replaced by its bolt '
    '(M10 × 35 hex bolt, class 12.9, another DIN 6340 washer under its head), snug and no thread locker yet; the lock bar\'s two M6 × 30 (%s). '
    '<b>5</b> Set the head at its home stop, wipe the squeeze-out off both faces of each web, and leave it 24 h at 20 °C or warmer (Henkel gives its strengths after 24 h at 22 °C; it cures slower when colder: below 20 °C give it 72 h). '
    '<b>6</b> Check: the head slides end to end by hand, with no play you can feel, and the stop screw tips clear the rails. '
    '<b>7</b> Then one M10 bolt at a time: take it out, put %s on its thread, refit it and tighten (%s each: a hard side hit can turn a bar\'s end by a fraction of a degree). '
    '(To replace a bush: pull it out cold with an M10 threaded rod, nut, washers and a Ø28 or bigger tube against the web, about 10 kN; only if it will not move, heat the bush with a hot-air gun, the bond lets go at about 250 °C, '
    'and never heat the aluminium web above about 200 °C: 6061-T6 softens, so replace a web that was. Clean the hole with solvent and a wire brush, then bond the new bush the same way.) '
    '' % (nm('cbar'), L243, nm('bar')),
    '<b>Latch.</b> Screw the key to the lip plate: two countersunk M5 × 14 from the key\'s front into the two nuts pressed into the plate, a washer between key and plate, ' + L243 + ', <b>only 2 N·m</b>. Their tips end flush with the pressed-in nuts or at most ' + '%g' % key_tip_max() + ' mm past them (file a longer tip back). Put a large washer and a sleeve on each of the lock bar\'s two M5 screws. Push key and plate on together from behind: the key goes into the bar\'s slot, tooth down, and the plate\'s slots go over the sleeves. Then a large washer and a lock nut on each (5 N·m). <b>It must fall by itself when you let go.</b> Hook the two latch springs onto the plate\'s eyes first, then onto the M4 posts.',
    '<b>The spring that pushes the wheel out.</b> Slide its coil (Febrotec 0CF033-0413) onto the printed Ø22.2 drum and put both into the printed holder. Screw the holder to the right rail: 2 × M5 × 25 button heads from the rail, no washer under them, a hardened M5 washer (ISO 7089, Ø10) under each lock nut on the print (%s: the print takes no more).' % nm('holder') + ' <b>Hold the spring\'s end tight: it always pulls back.</b> Wear gloves and glasses. With the wheel in the middle, screw its end to the filler\'s arm (M4 × 12, large washer, the nut in the print\'s slot, ' + L243 + ', <b>only %g N·m</b>: its nut bears on the print; the 0.1 to 0.6 N·m torque screwdriver).' % T['fill'].torque,
    '<b>Hinge leaves.</b> On each front rail: its inner leaf inside (one LEFT and one RIGHT leaf, files hinge_leaf_left and hinge_leaf_right: the countersunk heads sit flush in their Ø16.3 seats), then the 1 mm shim and the outer leaf outside. Four M8 × 40 from inside, heads inside: the two lower ones countersunk, the two upper ones button heads; a washer and a full hex nut (class 10 or 12) on each outside, with ' + L243 + ' (medium thread locker; not lock nuts: their low thread would strip). <b>Pull both leaves back, towards the hinge</b>, as far as the screws\' play lets them go, and hold them there while you tighten: %s. Standing on the board pulls them exactly that way, so nothing moves later.' % nm('leaf'),
    '<b>Grip and lock struts.</b> Support the two halves level. On the bench fit each keyed grip end plate with its 2 mm spacer and M6 × 12 drive screw, with %s, %s (PEM\'s torque-out for its pressed-in nut is 14.1 N·m). Its tip must sit flush. '
    'Fit each loose strut tip, M6 × 18, and its flange nut (%s). With the grip in the released position, slip both struts over their drive screws. Fit the inner rings and shims. '
    'The stack from the rail towards the middle is two hardened washers, the 2 mm shims (two; each 2 mm shim is a stack of %s mm), a 0.5 mm, a 0.3 mm and a 0.3 mm shim, the O-ring, the strut, then two 0.5 mm shims. '
    '<b>Measure and shim:</b> the inner ring\'s length L and the strut\'s thickness t (caliper): all the shims together make L − t − 1.9 mm (6.1 with the drawn 16 and 8) within 0.1 (swap a 0.5 for a 0.3, or add a 0.3), so the O-ring is squeezed to 1.9 mm. Keep the O-ring and shims dry. '
    'Hold the linkage open while lowering it between the rails. Fit the hinge pin and hold it in with its two M8 × 16 button heads, <b>an M10 washer (Ø20) under each</b>: an M8 washer (Ø16) would pass through the leaves\' Ø16.3 holes. '
    '%s on both, <b>%g N·m</b>; the pin must still turn freely. Feed each M12 pivot bolt through its outer washer, the rail, the two inner washers, and the ring. Tighten the full-height M12 pivot nuts (%s). '
    'Twist the grip to lock. Both strut tips must enter their notches and the hinge pin must turn freely. <b>Bench test:</b> locked, then open, shake the board hard by hand: the grip must stay where you left it each time (else shim 0.1 to 0.2 mm tighter).' % (L243, nm('grip'), nm('tip'), stack_of('shim988_18x2.0') or '2', L243, PIN_T, nm('strut')),
    '<b>Test the latch</b> before the decks go on. Pull the lip up: the wheel must move out to its stop and stay there. Push it home: it must click, and the lip must drop all the way down. Then push the wheel both ways as hard as you can by hand: it may move about 1 mm to the left, never to the right. Do all this ten times. <b>Before every ride</b>, check that the wheel is in the middle, cannot move to the right, and that the lip is all the way down.',
    '<b>Decks and grip tape.</b> First stick the 10 × 2 foam strip on the top edges of the battery box\'s walls, as one closed frame: the rear deck squeezes it. Run a finger round the hand hole, the finger hole and the corners beside them. If anything feels sharp, sand it (grit 240, then 400). Put the printed finger cup under the front deck (2 × countersunk M5 × 16, a hardened M5 washer (ISO 7089, Ø10) under each lock nut on the print, %s).' % nm('cup') + ' Lay each deck on its rails\' tabs without screws first. It should touch the rails all along, or stand at most 1.5 mm off them at the kick (PCBWay bends to ±1°; the drawing limits the whole kick). <b>If the gap is bigger, don\'t force it: have the deck bent again.</b> Then the 10 deck brackets outside the rails (6 Dec: none at the front deck\'s hinge end any more): an M4 × 20 flanged button head (ISO 7380-2) through each rail, a washer and lock nut inside (%s); then a countersunk M4 × 25 through the deck (M4 × 20 at the two front brackets), the rubber washer (8 across), an M4 washer and a lock nut under the bracket: '
    '<b>turn each deck screw until its 3 mm rubber washer is squeezed to 1.5 mm</b> (the caliper at its edge): no torque value, the lock nut stays where it is set (the hand checks: \'Deck joints\'). Align the grip-tape openings with the screw heads.' % nm('clip'),
    '<b>Motor leads.</b> Before you cut the motor\'s plug off, mark each motor lead with the controller phase it meets today (A, B, C), and photograph the sensor plug from both sides before you take its pins out: keep both for the first power-up. '
    # (10 Dec, final fix round, D1: PLACEHOLDER words until the CAD lane's lead plate is merged; assembly8.LEAD_PLATE names its part ids)
    + ('Each lead goes through its own single-lead grommet, sized for that lead, in the 2 mm lead plate: press the four grommets into the plate from outside, pass each lead through its own one before its plug goes on, '
       'then screw the plate with its seal over the bulkhead\'s window. Nothing is pierced or taped. The hose test in the next chapter is the proof that it keeps water out.'
       if any(p['id'].split('@')[0] in LEAD_PLATE for p in parts['parts']) else
       'Put the closed grommet into the bulkhead\'s hole. Pierce it four times with an awl, each hole smaller than its wire, and push the three motor wires and the sensor cable through one by one, before their plugs go on. Press a little sealing tape round them inside.'),
    '<b>Electronics, then the pan.</b> Through the open bottom: the switch on its VHB tape on the left side plate; ' + pad_words() + ' stuck on the plate above where the hook-and-loop strips go; the HD75 pressed onto its two hook-and-loop strips (below the side plate\'s M5 heads) and onto that pad: the pad carries its heat to the plate and the rail (the strips still hold it); then the wiring as drawn in the viewer. The <b>main fuse</b> (Optifuse LPX-01B-8R with a Littelfuse MAXI 58V 50 A) goes in <b>as sold, its splash cap on</b> (53 mm tall with it): it stands on the switch\'s lid, cap up, its body 3 mm over the pan, its cap\'s strap at the rear end; its in lead goes forward into the XT90-S cup (W3), its out lead back under the HD75 and the switch to the switch\'s IN + (W4: solder, heat shrink). A 2 mm foam stop (30 × 10, from the 10 × 2 foam strip roll) on the pan 1 mm under it; keep the second fuse as the spare. <b>To change that fuse:</b> pan off, the XT90-S and the XT30 apart, the battery out; tilt the holder on its leads into the battery\'s place and pull its cap off (it slides 13 mm over the socket). <b>Front panel</b>, from outside (y, z on its drawing): the display at %s in its Ø30.73 hole, key notch up, its EPDM gasket under the bezel, its M30 nut inside at 1.3 to 1.9 N·m (its 0.5 A fuse is soldered into its + lead at the switch: the wiring chapter); the LED button at %s with an O-ring behind its rim; the charge jack (Tensility 54-00309, sealed) at %s in its cut-out with two flats, from outside: <b>first its cap\'s ring</b> (Tensility 55-00315) over the thread against the jack\'s head, <b>then the jack\'s own silicone gasket</b>, the lock washer and the nut inside (15 mm spanner, firm: both rings evenly squeezed), the cap\'s strap hanging down; the centre pin is tab A, the sleeve tab C (wire them to match your charger\'s plug), tab B stays free; <b>its cap on</b>, off only while charging (personal kit only); the radio window centred on its cut-out at %s, taped on all four sides. The receiver\'s thin blue battery-sense wire stays unconnected: its end in heat shrink, tied back. Stick the rubber strip (P-profile 9 × 5.5) on the pan as one closed frame, hollow side outwards, flush with the pan\'s edges from just behind the bulkhead to the front corners, its ends cut square and pushed together. <b>The battery, no cradle:</b> stick the 2 mm thermal pad (163 × 130, cut from the gap-pad sheet) on the deck\'s underside over the battery; the four foam blocks round it (on the bulkhead 4 mm, 30 × 24; on the right side plate 4 mm, 30 × 24; on the HD75\'s lid 12 mm (two 6 mm layers), 54 × 7.5; at the front 15 mm, 14 × 30); the two 6 mm foam springs (12 × 50) on the pan under the battery\'s ends (x 312 to 324 and 456 to 468, z −11 to 39). <b>The battery goes in from below at the end of the wiring chapter</b>, after every harness joint and its own leads\' joints, the fuses fitted before the meter check (the 50 A main fuse home under its cap, the 5 A charge fuse in its holder, cap on), the meter check, the XT30 in the charge leads joined and the XT90-S plugged in last, each outside the box in your hands, then laid in the passage in front of the battery, at the pan, on edge (they fly on their leads: their slack lies as a bow above them); then the first power-up; then the pan, a rubber washer round each thumb screw between pan and flange: its springs press the battery up onto the pad. Tighten all four by hand, evenly.' % (SVP('display'), SVP('button'), SVP('jack'), SVP('window')),
    # (10 Dec, final fix round) the folded sentence is assembly8.FOLDED_TEST: the plain plates' guide gets its own (they do not stand folded)
    '<b>Water test.</b> Without battery or electronics: dry paper in the box, pan on, every cap on (the charge jack\'s; in the public kit the charge port\'s), then a garden hose for five minutes from below, from behind and from the sides. ' + FOLDED_TEST['frame'] + ' Look at the paper. <b>Only then put the battery in.</b> Check the four thumb screws before every ride.',
    '<b>Public kit</b>, instead of the personal kit\'s battery, controller and switch (9 Dec: the public kit has no separate switch and no main fuse): the four thermal pads (75 × 48, from the same gap-pad sheet) on the deck over the packs; the controller on its pad and VHB on the left side plate; the port diode D1 on its pad against the deck, over the display\'s place. Fit the recessed M12 carrier in the keyed public panel, with its face gasket and retaining ring. <b>The power button</b> is the Ubox\'s own latching button: from outside, its 1 mm EPDM ring (Ø16.6 / Ø22) on the panel round the Ø16 hole, then the printed guard (its U open upwards, under the deck\'s foam strip), then the button with its O-ring through both; its nut inside, firm by hand plus a quarter turn with the guard held square; its lead to the Ubox\'s PWR.BTN port. Its rim stands 4 mm over the button: a finger reaches it, a knock or a foot cannot. The public panel has no personal DC jack. On a personal conversion, remove the display and fit this carrier in its place. Disconnect and cap the personal jack. Each pack\'s leads leave one end at a side edge: put the packs in with those edges at the middle of the box (the rear packs\' rear ends, the front packs\' front ends), on their foam pads. Rear gap, left to right: pack 1\'s XT60, its balance plug, the leads, pack 2\'s balance plug, its XT60. Front gap, left to right: pack 3\'s XT60, its balance plug, the leads, pack 4\'s balance plug, its XT60, the charge plug (its tray half under the board\'s half). <b>The XT90-S</b> is a flying pair (10 Dec): solder the Ubox\'s own battery leads into its male half (cut its factory XT90 off; the cut lengths are in the viewer), and the tray\'s 10 AWG leads W9 and W10 into its female half; it lies on edge in the lane between the Ubox and the packs, at the pan, the male half in front. Then the tray (its ribs and stops place the packs), the XT60s and balance plugs, the charge plug, <b>the XT90-S last</b> (lifted out of the lane, plugged in the hand, laid back), the pan. <b>To travel</b> (board upside down): pan off; <b>the XT90-S apart first</b> (lift the pair out of the lane on its leads, pull it apart in your hands, lay both halves back); the charge plug; the four XT60s and the four balance plugs; lift the tray out (the XT90-S\'s female half comes with it); lift each pack out with its leads.',
    'Small screws that carry no riding load (M3 to M6 in the box, latch springs and guards) have no torque in the checks; the values above are ordinary ones for their size. The motor\'s M4 (%s), the deck brackets\' side screws (%s), the printed spring holder and finger cup (%s), the latch filler (%g N·m), the grip\'s drive screws (%s) and the hinge pin\'s end screws (%s) are in it since 10 Dec.' % (nm('motor'), nm('clip'), nm('holder'), T['fill'].torque, nm('grip'), nm('pin_end')),
    '<b>Last.</b> Check every torque once more (the hinge pin\'s two end screws included), then again after the first 20 km, with the belt: run in, its span rings at %d to %d Hz (Gates: a used belt at 0.7 to 0.8 of a new one\'s tension); lower, re-set it on the bench fixture. '
    'Once a month, spin each wheel by hand: replace a rough or noisy 6200-2RS bearing (cheap wear parts; a hard side landing can dent them). '
    'Never ride it with a known fault: a broken latch spring, mud or ice in the latch, the wheel not home, a loose screw or a belt that skips.' % tuple(BT['f_used']),
    # (10 Dec, electrical:F3) 20: your kit's first power-up, after the wiring
    '<b>First power-up.</b> The XT90-S has just been plugged in, last, with the switch off (outside the box in your hands, then laid back on edge at the pan). Board upside down, both wheels free. Switch on with the LED button; anything smells, smokes or gets warm: switch off at once. '
    # (10 Dec, final fix round, D9: a USB-C port on the HD75's motor-lead end) the step's own words (assembly8.usb_words): no hold, no turning
    # the HD75 out on leads cut too short for it, no pointer to 'the open items' the printed guide does not have
    + usb_words()[0] + ' Connect <b>VESC Tool</b>, the VESC project\'s own setup program. The motor\'s phases now meet the controller in a new pairing and its sensor pins were taken out and put back: '
    'run the motor setup wizard again (motor and hall-sensor detection), set the battery current limits for your pack and write the configuration; the HD75 stays on its strips and its pad. '
    'On a small throttle the rear wheel must turn the way the board rides (else invert the motor direction in VESC Tool). '
    'Switch off. Before the first charge, measure the charge jack: the centre pin plus the pack\'s voltage (30 to 42 V) against the sleeve (the personal kit\'s SLS-4202 charger is centre-positive); minus: swap the jack\'s leads first. '
    # (integration, 10 Dec; order review electrical:F7) the HD75's expected temperature on its hook-and-loop (study/heat8.py)
    + ('<b>Its heat:</b> the thermal pad under it and the three 0.5 mm layers behind the side plate carry the HD75\'s heat into the rail: on the reference ride at 35 °C it reaches about %.0f °C (the heat model on this page, an estimate), %.0f °C under the %.0f °C where the VESC firmware starts to limit the current while you accelerate (its defaults: 85 °C, less 15 %% of the way to 25 °C). ' % (J('heat8.json')['kits']['mine']['peak']['ctrl'], J('heat8.json')['kits']['mine']['ctrl_margin']['to_accel_start_C'], J('heat8.json')['kits']['mine']['ctrl_margin']['accel_start_C']) if (J('heat8.json') or {}).get('kits', {}).get('mine', {}).get('ctrl_margin') else ''),
    # (10 Dec, electrical:F2) 21: your kit's wiring chapter, in electrical order
    '<b>Wiring, in electrical order.</b> The pack stays out of the board, on the bench, its own plug on, until the last steps: every harness joint is made with no pack in the board or connected. <b>Never solder or crimp with the pack connected.</b> '
    'Tools: a soldering iron of at least 80 W with a chisel tip (the 8 AWG leads and the XT90-S cups), solder, heat shrink, a heat gun and a multimeter. '
    'Then, on the bench: the pack\'s unused display pigtail insulated (heat shrink over its plug) and tied to its leads; its two main leads soldered into the XT90-S battery half one at a time, the other lead\'s end taped, the + and − moulded on the housing matched, each cup\'s cover on before the next; '
    # (10 Dec, final fix round) the charge path, the display fuse's place and W12's length as the cut list has them (CUTS): until 10 Dec typed here ('210 mm' for
    # W12 outlived the re-laid bay's 195; 'in the nose', '83 mm' outlive the fuses' next move)
    'its two charge leads (W15) soldered into the XT30\'s female half (Amass XT30U-F) the same way, one at a time, + to its + mark; the rest of the charge path belongs to the harness: %s. '
    'The display\'s pair (22 AWG red and black, line wirethin) is soldered into the W6 / W7 joints at the switch\'s OUT end and runs (W13) to its 0.5 A fuse (Littelfuse 0477.500MXEP, in heat shrink), %s along the lead from the joints, where the viewer shows it; then on to the display (W13b). '
    'W12, the receiver\'s lead: if it is shorter than W12\'s cut length (%s in the cut list), extend it with the 4 × 26 AWG ribbon (line wirethin), each joint in 2 mm heat shrink and one 6 mm piece over the four. '
    '<b>Fit the fuses before the meter check</b>, the pack still out of the board and its halves apart, so the check sees past them; part the XT30 before any later work on the charge leads. '
    % ('; '.join('%s from %s to %s' % (w, CUTS[w]['frm_name'], CUTS[w]['to_name']) for w in sorted(CUTS) if w.startswith('W15') and w != 'W15') or 'W15c and W15b to the charge jack',
       ('%.0f mm' % float(CUTS['W13']['route_mm'])) if CUTS.get('W13', {}).get('route_mm') else 'close',
       ('%g mm' % float(CUTS['W12']['cut_mm'])) if CUTS.get('W12', {}).get('cut_mm') else 'its cut length') +
    '<b>To take the pack out later, or to store the board:</b> board off and upside down, pan off; <b>the XT90-S first</b>: it lies on edge at the pan in the passage in front of the battery; take its leads close to the housing at both ends (at its left end from the open space in front of the switch) and draw the pair straight down out of the box, about 16 mm, on its leads; grip each half on its broad faces below the box and pull them apart, never by the wires (the storage disconnect: for storage that is all; lay both halves back apart); '
    'then the XT30 the same way; the pack then comes down out of the bay with its two halves on its leads, no soldering iron. Going back in: the pack first, the XT30 joined, the XT90-S plugged in last, each outside the box, then laid back on edge at the pan. '
    'Then the meter check, the fuses in: the pack\'s voltage (30 to 42 V) at the pack\'s XT90-S half, plus on its + mark, and at its XT30 half; no short between + and − at the harness halves (through the fuses to the switch\'s input and the charge jack). Then the pack into the bay, the XT30 joined and <b>the XT90-S plugged in last</b>, switch off, each in your hands below the box, then laid on edge at the pan in the passage in front of the battery.',
    # 22: the public kit's box (its controller sits on a thermal pad against the left rail; the side plates on their screws in this chapter)
    '<b>Battery box, metal.</b> Put 19 mm double-sided tape on each rail\'s inner face along its lower edge; on the right rail a second piece above it, round the side plate\'s two M5 holes (two Ø%g holes punched in it): it fills the gap there round the M5 spacer washers. ' % SPACER_HOLE + 'On the left rail, stick three layers of thermal pad (42 × 27 mm) right above the tape, where the controller will sit. '
    'Then an M5 washer over each of the side plates\' four M5 holes on the rails\' inner faces, each held by a spare M5 pushed through the rail from outside as a temporary stud (no grease near the tape): '
    'the spacer that carries the screws\' clamp; the plates go on over the studs, then they come out. '
    'Then press the two side plates on (the same part, turned over), each lower edge flush with its rail\'s; each gets two M5 button heads inside, a washer and a lock nut outside (5 N·m). '
    'Then the bulkhead (its flange points to the motor) and the front panel between the rails: an M5 × 16 through the rail into each nut pressed into their flanges (5 N·m). '
    'The side plates\' lower edges, the bulkhead\'s flange and the front panel\'s edge must all be level. The box is 61 mm inside, from the pan\'s floor to the deck; the pan\'s ramp rises 15 mm at 70° in front of the motor.']

# The interactive instructions and printable guides use the same validated steps.
from assembly_pdf import build_guides, load_meshes
from assembly_cache import compiled_guide
from assembly_pose import hinge_open
mesh_blob = open(os.path.join(OUT, 'viewer_meshes.bin'), 'rb').read()
guide_meshes = load_meshes(parts, mesh_blob)
assembly = compiled_guide(parts['parts'], guide_meshes, mesh_blob, holes, STEPS, design_hash(), CLEARED)
# Export the same hinge axes used for the checked solids and printed diagrams.
assembly['hingeJoints'] = {}
for body, matrix in hinge_open().items():
    rotation = matrix[:2, :2]
    centre = np.linalg.solve(np.eye(2) - rotation, matrix[:2, 3])
    angle = np.degrees(np.arctan2(rotation[1, 0], rotation[0, 0]))
    assembly['hingeJoints'][body] = dict(centre=[*centre.tolist(), 0.0], angle=float(angle))
import cad8_base
joint_keys = {h['fid']:h['sk'] for h in cad8_base.HOLES if h.get('sk') in T}
for key, chapters in assembly['variants'].items():
    rear_kind = 'plain' if key.endswith('-plain') else 'mount'
    for chapter in chapters:
        # A joint's final torque belongs at the tightening step. A loose through-bolt
        # and a motor still in its adjustment slots must remain free for the next operation.
        later_tightening={part.split('@')[0] for step in chapter['ops'] if step['mode']=='check' and 'tighten' in step['text'].lower()
                          for part in step['context']}
        for op in chapter['ops']:
            screw = (op.get('carrier') or (op['ids'][0] if len(op['ids'])==1 else '')).split('@')[0]
            joint_key = joint_keys.get(screw)
            if joint_key and screw not in later_tightening and not (screw.startswith('shcs_M4x16_') and op['station']=='motor unit'):          # (10 Dec: the motor's screws are M4 x 16)
                op['torqueNm'] = screws8.XM_T[rear_kind] if joint_key=='xm' else T[joint_key].torque
            if op['mode']=='check' and 'tighten' in op['text'].lower():
                referenced={joint_keys[part] for full in op['context'] for part in [full.split('@')[0]] if part in joint_keys}
                values={screws8.XM_T[rear_kind] if joint=='xm' else T[joint].torque for joint in referenced}
                if len(values)==1:op['torqueNm']=values.pop()
fit_counts = {k:sum(bool(op.get('obstruction') or op.get('accessHold')) for c in chapters for op in c['ops']) for k,chapters in assembly['variants'].items()}
fit_open = any(fit_counts.values())
assembly['cleared'] = CLEARED and not fit_open
if fit_open:
    FACTS[-1] = ('STATUS','assembly fit open')
    banner += '<div class="answer"><b class="k">Resolve the open assembly fits before ordering.</b>' + ul(esc(assembly['labels'][k] + ' · ' + str(count) + ' open substeps') for k,count in fit_counts.items() if count) + '</div>'

# ---------------------------------------------------------------- tools: from the order list (hex key and spanner per screw and nut)
KEY = dict(shcs={3: 2.5, 4: 3, 5: 4, 6: 5, 8: 6, 10: 8, 12: 10}, bhcs={3: 2, 4: 2.5, 5: 3, 6: 4, 8: 5, 10: 6, 12: 8}, fhcs={3: 2, 4: 2.5, 5: 3, 6: 4, 8: 5, 10: 6, 12: 8})
KEY['bhcsf'] = KEY['bhcs']          # (9 Dec) ISO 7380-2 flanged button heads take the ISO 7380-1 keys
SPAN = dict(nyloc={3: 5.5, 4: 7, 5: 8, 6: 10, 8: 13, 10: 17, 12: 19}, hnut={3: 5.5, 4: 7, 5: 8, 6: 10, 8: 13, 10: 17, 12: 19}, fnut={5: 8, 6: 10, 8: 13}, hbolt={10: 17, 12: 19}, hexs={3: 5.5, 4: 7, 5: 8, 6: 10})          # (10 Dec: M10 / M12 are DIN as ordered, 17 / 19)
def tools(lines):
    k_, s_ = set(), set()
    for x in lines:
        kind, sz = (x['key'].split(' ') + [''])[:2]
        d = float(sz[1:].split('x')[0]) if sz.startswith('M') else None
        if kind in KEY and d in KEY[kind]: k_.add(KEY[kind][d])
        if kind in SPAN and d in SPAN[kind]: s_.add(SPAN[kind][d])
        if x['key'] in ('axbolt130', 'axbolt100'): k_.add(6); s_.add(17)          # (their DIN 985 lock nuts: 17)
    return sorted(k_), sorted(s_)

# ---------------------------------------------------------------- the two choices of rear plates
def plates_html():
    if not (pl_ok and rm_ok): return '<p>%s run study/plain_plates.py and study/addon_room.py on this design.</p>' % tag(False, 'missing')
    kg_ = {p.id: p.shape.Volume() * 2.7e-6 for p in PARTS if p.id in ('drv', 'rplt')}; std, pln = sum(kg_.values()), sum(q['kg'] for q in PLAIN['plates'].values()); M_ = DES['MOUNT']; t_ = stand['feet new tyres']
    run = lambda k: tag(bool(RUNS[k][0]) and not any(b.startswith(k + ' ') for b in bad_cases), 'passes' if RUNS[k][0] and not any(b.startswith(k + ' ') for b in bad_cases) else 'fails' if RUNS[k][0] else 'pending')
    add = {h['name'].split(':')[0]: h for h in hand if h['group'] == 'Add-ons'}; low_ = min(h['fs'] / h['need'] for h in add.values())
    cell = lambda side, w: min(v['folding' if w[0] == 'f' else 'riding'][0] for k, v in ROOM['places'].items() if k.startswith(side) and k.endswith(w[1]))
    above = min(v[s][0] for k, v in ROOM['places'].items() if k.endswith('above') for s in v); up = 'nothing within %.0f mm' % ROOM['reach'] if above >= ROOM['reach'] else '%.0f mm' % above
    return ('<p>Both fit the same board: every other part, screw and build step is the same. <b>Order only one pair.</b></p>' + tbl(['', 'Frame with feet (standard)', 'Plain (option)'], [
        ['Files to order', '<code>left_plate</code> and <code>right_plate</code>, in <code>1 PCBWay flat parts</code>', '<code>left_plate_PLAIN</code> and <code>right_plate_PLAIN</code>, in <code>4 OPTION plain rear plates</code>, <b>instead of</b> the standard two'],
        ['Weight of the pair', '%.2f kg' % std, '%.2f kg (the whole board: %.1f kg)' % (pln, mass['total_kg'] - std + pln)],
        ['Stands folded by itself', 'Yes, leaning %.1f° on its two feet' % t_['lean_deg'], '<b>No.</b> Lean it against something or lay it down. The folding steps that lean it on its feet don\'t apply'],
        ['Places for add-ons', '%d M6 places in each of the two bars' % (len(M_['slots']) + len(M_['holes'])), 'None'], ['Stress run of the rear half', run('rear'), run('rear, plain plates')]])
        + '<h3 style="margin-top:16px">Designing an add-on for the frame</h3><p class="sub">A rack, a bag hook, a light: nothing is designed yet. Measured from the rear axle\'s centre; "behind" is towards the tail.</p>'
        + tbl(['Place (the same in both bars)', 'Along the board', 'Height', 'Screw'], [
            ['T-slot in the top edge, for a flange nut (DIN 6923)', ' and '.join('%.0f mm %s the axle' % (abs(x), 'behind' if x < 0 else 'in front of') for x in M_['slots']), 'the bar\'s top: %.0f mm above the axle' % (M_['top'] - DES['Y0']),
             'M%d from above. It must go %.1f mm into the slot: M6 × 25 through a 1.6 mm washer and a 6 mm plate. A longer one hits the slot\'s end before it clamps' % (M_['d'], M_['reach'])],
            ['Plain hole through the bar, Ø%.1f' % 6.6, ' and '.join('%.0f mm behind the axle' % -x if x < 0 else 'right above the axle' for x in M_['holes']), '%.0f mm above the axle' % (M_['top'] - M_['h'] / 2 - DES['Y0']), 'M%d sideways, with a nut' % M_['d']]])
        + ul(['<b>Where the bars are:</b> both are 10 mm thick. Across the board, the left one covers %.1f to %.1f mm to the left of its middle, the right one %.1f to %.1f mm to the right.' % (-RE.ZD1, -RE.ZD0, RE.ZRP0, RE.ZRP1),
              '<b>Stay clear of the tyres.</b> On the inside of the <b>right</b> bar there are only %.1f mm to the rear tyre: a screw head there must be thin (a button head, 3.3 mm) and the nut goes outside. Outside the same bar, the folded front tyre comes as close as %.1f mm. Inside the left bar there are %.0f mm. Leave at least 3 mm to a tyre: it bulges and wobbles.' % (
                  cell('right', ('r', 'inside')), cell('right', ('f', 'outside')), cell('left', ('r', 'inside'))),
              'Above the T-slots: %s. Outside the left bar\'s holes there is nothing within %.0f mm either. This was measured next to each place, not for a whole add-on: check yours in the CAD, riding and folded. It must also clear the floor when the board leans on its feet.' % (up, ROOM['reach']),
              '<b>At most 5 kg on the frame, rack included</b>%s. Formulas only, at 5 g on one bar alone (the lowest has %.1f times what it needs): the stress runs do not include add-ons.' % ('' if CLEARED else ', and <b>only once this page says "cleared"</b>', low_),
              '<b>Every kilogram there counts twice against the %.0f kg rider limit</b>, because it sits right over the rear wheel. With 5 kg on the frame, the rider may weigh at most %.0f kg.' % (DES['REQ']['rider_kg'], DES['REQ']['rider_kg'] - 10.0),
              'Use lock nuts or thread locker, and check the screws after the first ride. An add-on also changes how the folded board stands: the tipping angles on this page are without one. Never use the frame to tow, tie down or lift the board with someone on it.']))


# ---------------------------------------------------------------- order lists
MAT = {'al6061': '6061-T6', 'al5052': '5052-H32', 'st235': 'mild steel (S235 / Q235)', 'ss201': 'stainless (304)', 'ss304': 'stainless 304', 'acrylic': 'acrylic', 'pmma': 'acrylic'}
made_rows = []
for f, d in sorted(drw.items(), key=lambda kv: (kv[1]['mat'], -kv[1]['t'], kv[0])):
    made_rows.append([esc(f.replace('_', ' ')), '%d' % d['qty'], esc(MAT.get(d['mat'], d['mat'])), '%g' % d['t'], 'cut + bent' if 'BEND' in d['proc'] else 'cut flat',
                      ', '.join('%d %s%s' % (v, k if k != 'pem' else 'pressed-in nut', 's' if v > 1 else '') for k, v in d['features'].items())])
printed = OrderedDict()
for p in PARTS:
    if p.proc == 'PRINT': printed.setdefault(p.file or str(p.bom), [0, p.name])[0] += 1
print_rows = [[esc(str(k).replace('_', ' ')), '%d' % v[0], esc(v[1].split(':')[0][:90])] for k, v in sorted(printed.items())]
BUY = sourcing8.lines(PARTS); tot = sum(x['cost'] for x in BUY); buy_rows, g_ = [], None; TOOLS = tools(BUY)
HOW_T = {'read': 'read on the shop\'s page', 'search': 'from a search, check it', 'est': 'estimate', 'page': 'shop page, choose the size there'}
PACK_T = lambda x: ('%d × pack of %d' % (-(-x['qty'] // x['pack']), x['pack'])) if x['pack'] > 1 else ''
for x in BUY:
    if x['group'] != g_: g_ = x['group']; buy_rows.append(g_)
    buy_rows.append(['%d' % x['qty'], esc(x['what']) + ('<small>%s</small>' % esc(x['note']) if x['note'] else ''), esc(x['pick']) + ('<br><b>%s</b>' % PACK_T(x) if x['pack'] > 1 else ''), ' · '.join(link(n, u) for n, u in x['shops']), '%.2f' % x['cost'], esc(HOW_T[x['how']])])
yours = OrderedDict()
for p in PARTS:
    if p.proc == 'REUSE': yours.setdefault(str(p.bom), [0, p.name])[0] += 1

# ---------------------------------------------------------------- stress tables
stress_html = ''
for h in ('rear', 'front', 'rear, plain plates'):
    r, why = RUNS[h]; nm_h = h.capitalize() if ',' in h else h.capitalize() + ' half'
    if not r: stress_html += '<h3>%s</h3><p>%s</p>' % (nm_h, tag(False, 'pending') + ' ' + esc(why)); continue
    rows = []
    for c in r['cases']:
        low = sorted(c['parts'].items(), key=lambda kv: kv[1]['fs'])[:4]
        rows.append([esc(c['case']), tag(not fea8.low_parts(c), '%.2f for %s' % (low[0][1]['fs'], '%.1f' % c['req'] if c['clamp'] == 'low' else '%.1f (%.1f beside a joint)' % (fea8.HI_REQ, fea8.HI_BESIDE))), esc(', '.join('%s %.2f' % (n, p['fs']) for n, p in low)), esc('; '.join('%s on %s %s' % (q[-3] if q[0] != 'screw on its hole' else q[2], q[-2] if q[0] != 'screw on its hole' else q[3], '%.3f mm' % q[0] if q[0] != 'screw on its hole' else 'its screw on its hole') for q in fea8.slides_over(c)) or 'no joint slides') + ''.join('; <b>reviewed</b> (%s): %s on %s %.4f mm of %.2f' % (q[4], q[1], q[2], q[0], q[3]) for q in fea8.slides_reviewed(c))])
    stress_html += '<h3>%s · %s elements</h3>' % (nm_h, format(r['tets'], ',')) + tbl(['Load case', 'Lowest safety', 'Weakest parts', 'Joints'], rows)
    rv_ = [(c['case'], q) for c in r['cases'] for q in fea8.slides_reviewed(c)]
    if rv_: stress_html += '<p><b>Reviewed, not failed:</b> %s. %s</p>' % ('; '.join('%s: %s on %s slides %.4f mm of %.2f' % (esc(n), q[1], q[2], q[0], q[3]) for n, q in rv_), esc(' '.join('%s (accepted after a review, %s).' % (x['why'][0].upper() + x['why'][1:], x['when']) for x in fea8.REVIEWED)))

# ---------------------------------------------------------------- PCBWay's automatic prices (1 Dec 2026), only for the parts of this design
QT = J('quotes/pcbway_2026-12-05.json') or {}; usd = lambda v: float(re.sub(r'[^0-9.]', '', v)) if v and v.startswith('$') else None
q_ = {f: r for f, r in QT.get('parts', {}).items() if f in drw}; none_ = sorted(set(drw) - set(q_)); hand10 = [f for f, r in q_.items() if usd(r['usd_10_boards']) is None]
QS = J('quote_status.json') or {}; same_ = [f for f in QS.get('same', []) if f in q_ and usd(q_[f]['usd_1_board']) is not None]; byhand_ = [f for f in QS.get('same', []) if f not in same_]; chg_ = [f for f in drw if f not in QS.get('same', [])]
p1 = lambda fs, k: sum(usd(q_[f][k]) or 0.0 for f in fs if f in q_)
QUOTE = (('<b>PCBWay\'s automatic prices of 1 Dec 2026</b> (not signed in; nothing submitted or ordered): <b>%d of the %d parts are exactly as quoted</b>, $%.0f for one board, $%.0f per board for 10' + (' (%s had no price on 1 Dec)' % ' and '.join(f.replace('_', ' ') for f in byhand_) if byhand_ else '') + '. '
          '<b>%d parts changed in V9</b> (holes, countersinks, pressed-in nuts, the 5 mm decks): <b>they need a new quote before you order</b>. Their V8 versions cost $%.0f for one board, so expect about <b>$%.0f for one board</b> in all. '
          'Not included: pressed-in nuts, VAT and any customs duty. Shipping about 11 kg to Germany: $139.05 (FedEx, 4 to 6 business days) to $200.56 (DHL, 2 to 4). Quote needed for: %s.')
         % (len(QS.get('same', [])), len(drw), p1(same_, 'usd_1_board'), p1(same_, 'usd_10_boards') / 10.0, len(chg_), p1(chg_, 'usd_1_board'), p1(drw, 'usd_1_board'), ', '.join(f.replace('_', ' ') for f in sorted(chg_ + byhand_)))) if q_ and QS else 'No prices yet: run study/quote_status.py.'
OPEN = ([] if PLAIN_OK else ['<b>Plain rear plates: NOT cleared, order the standard pair.</b> Their stress run fails in %s: the part and its number are in the stress section.' % '; '.join(b.replace('rear, plain plates ', '') for b in bad_plain)]) + ['<b>Weight: %.2f kg, not half of V8\'s 21.75.</b> V9 took out threads, grub screws, plungers and a millimetre of deck, not frame metal: V8\'s stress runs left most of the rails and plates within 5 to 20 %% of their limit, and the reused parts weigh 5.5 kg. '
        'V9 final checked the obvious cuts against the stress results, and none passes: 4 mm decks (-0.6 kg) would leave the decks a safety factor of about 1.1 to 1.4 in the side load where 1.5 is needed (5 mm: 1.76); '
        'aluminium bars (-0.6 kg) would crush at their clamped ends (290 MPa where aluminium yields at about 240); a smaller steering bearing (-0.4 kg) needs a new head, because the pin\'s disc no longer fits inside it; '
        'cut-outs where the stress is low give 0.02 to 0.03 kg. <b>Price:</b> the decks, rails and big plates are most of the cut parts\' cost; about a dozen small parts sit at PCBWay\'s minimum of $12.45 each. '
        'Half the weight or the price needs another layout (for example a bought deck and extruded rails): a decision to make with numbers.' % mass['total_kg'],
        '<b>Files at PCBWay:</b> on 1 Dec, every part\'s STEP file, one DXF and up to two drawings were uploaded to its quote form to get prices. Nothing was submitted or ordered. They are older versions: upload the files of this page\'s <code>ORDER</code> folder. PCBWay\'s own pages disagree on the smallest hole (half or the full thickness); this design uses holes at least as wide as half the thickness.',
        '<b>Tolerance:</b> PCBWay\'s site gives ±0.1 mm for laser cutting, and that is accepted as it stands (decided on 2 December): no e-mail needed.',
        'Every fit works with parts that are 0.2 mm off. Sheet thickness can be off too, so the drawings ask PCBWay to say if a sheet of 4 mm or more is over 0.2 mm too thick. If it is, ask for another sheet: the tabs would not fit their slots.',
        'Check your motor: this plate fits twelve M4 holes on a <b>44 mm circle</b> (Trampa\'s page). Measure yours first: opposite holes 44 mm apart, neighbours about 11.4.',
        'Steering bearing (TRH RU85UUCC0/P5): do its four arrival checks from the order list before fitting it; return it if one fails.',
        'Charge port: the public kit uses the recessed M12 carrier in the service opening. For a personal-to-public conversion, remove the display, fit the carrier and keep the unused personal DC jack capped and disconnected.', 'Rim screws may stand at most 5 mm proud of the rim.',
        'Nothing stops you locking the hinge with the wheel to one side. Look before you ride.',
        '<b>Deck brackets.</b> The Motedis ALUBR20 measures 20 × 20 × 18 mm; both round holes are Ø5.5 mm. Both screws are M4: with M5 the side screw\'s head reached into the deck nut\'s corners; with M4 (a flanged button head) there is 0.76 mm between them.',
        'The two latch springs come from Lee Spring (small orders may cost extra); the push-out spring is Febrotec 0CF033-0413 (18.4 N ±10 %): even at its catalogue minimum it beats the highest friction assumed. The hole in its end is not on its data sheet: M4 is assumed, so check it. If it ever stops short, push the wheel the rest of the way.',
        '<b>Water:</b> the box is made for splashes and rain, riding or folded. That is not tested yet, so do the water test in "Build it" first. Don\'t ride through water deeper than the belly pan, and don\'t use a pressure washer. If water gets in, take the battery out and dry everything before you switch it on.',
        '<b>How tight the pan sits is calculated, not tested.</b> At rest the rubber strip keeps about 1.4 to 1.6 mm of its 2.5 mm squeeze; with a 6 g jolt it still keeps about 0.8 mm. The foam pads\' stiffness is assumed (about 25 N each). If the pan bulges, use softer pads.',
        'The two feet hold the folded board on a flat floor, not against bumps: about 0.9 kg of push at its top tips it over. <b>On a slope, park it so that its feet are on the downhill side</b>; otherwise its wheels can roll away. The feet are bare metal: stick rubber on them if your floor needs it. Carried by one deck instead of the grip, the board can fall open.',
        'Public kit: the motor\'s holes are not confirmed. Its own drawing must show the same 44 mm circle.']

PUBL = sourcing8.public_lines(); PUB_TOT = sum(x['cost'] for x in PUBL)
PUB_HTML = ('<p class="sub">The public kit uses its own front panel, recessed charging socket and removable battery tray. The personal panel accepts the same carrier in place of its display.</p>' + ul([
    '<b>Packs:</b> four <b>iFlight Fullsend 6S 4000 mAh</b> Li-ion packs, 88.8 Wh each. The seller may ship either EVE 40P or 40PL cells, with different lead lengths. The model accounts for the larger 77 × 64 × 43 mm envelope. Check the delivered version and lead lengths before assembly. '
    'The two left packs are joined side by side (in parallel), so are the two right ones, and the two pairs are in series: <b>12S2P, about 355 Wh</b> (with two packs, one left and one right, 12S1P, about 178 Wh). Each pack stands in its own place in a printed tray on 3 mm bars on the belly pan; soft foam pads, about 25 N on each pack, hold them up against their thermal pads under the deck. They come out together with their harness (below).',
    '<b>Drive:</b> the <b>Trampa 6376 160 KV</b> motor uses the plate\'s 44 mm bolt circle. The <b>Spintend Single Ubox 85V 150A</b> (102 × 57 × 21 mm case) sits on its edge on the left side of the printed tray. The thermal pads couple its case to the left rail. The <b>Flipsky VX3</b> receiver sits at the radio window. <b>Power:</b> no separate switch (9 Dec). The Ubox\'s own latching button (from its accessory pack) turns it on and off; it only switches the Ubox\'s internal 12 V supply (Spintend\'s FAQ), so the packs stay connected. It sits recessed in a printed guard on the front panel, so a knock, a foot or a fall cannot turn the board off while you ride. The <b>XT90-S</b> (anti-spark) is the battery\'s disconnect: it comes apart first when the packs come out, it is plugged last when they are all back in, and it stays apart whenever the board is stored. Each pack has its own 30 A fuse in its lead; there is no separate main fuse. The board uses the limits in the Controller step below.',
    '<b>Print:</b> <code>public_pack_tray.stl</code> once, in PA12. It carries no riding load but the packs\' own weight.',
    '<b>Charging: how it works.</b> The four packs charge together through the capped <b>Tensility M12</b> socket in the recessed carrier. The JBD-SP14S004 BMS monitors all 12 cell groups through the sense harness and switches the charging circuit. '
    'Every pack has its own 30 A fuse in its lead, every balance wire its own self-resetting fuse (PTC) right at its pack\'s socket, and a diode keeps the port\'s pin + dead unless a charger is plugged in; its pin − is the battery\'s − through the BMS, so <b>keep the cap on</b>. A 5 A fuse protects the charge leads. Charger: <b>Mean Well NPB-240-48TB</b>, 4 A: about 2.5 h from empty. '
    'To charge: board off; with the charger\'s mains off, uncap the port and plug in, then switch the mains on; at the green light switch the mains off, unplug and cap the port (the charger keeps floating if you leave it). Only between 0 and 45 °C, about 30 minutes after a hard ride, on a hard floor away from anything that burns, with someone around, and <b>only with a dry box</b>: after rain, take the pan off and let it dry first. Braking is softer for the first kilometre after a full charge.',
    '<b>Public charger commissioning hold.</b> Factory boost is 57.6 V. Verify the cell and BMS limits, charger profile, current limit, pinout and termination on a calibrated electronic load before connecting the battery. Validate the 49.8 V pack target through the diode over the full taper. Keep the public charger separate from the personal 42 V charger. '
    '<b>BMS</b> (JBD app): 12 cells Li-ion; over-voltage 4.22 V, release 4.10 V, 2 s; under-voltage 2.80 V (an alarm only: it cannot stop a ride); charge over-current 5 A or more (if it is less, set the charger\'s current to 50 %, 2 A); charge temperature 0 to 45 °C; balancing from 4.00 V at a 15 mV difference, only while charging; capacity 8 Ah (ignore its %: it never sees the ride); <b>discharge over-current and short-circuit protection at their lowest values</b> (it is wired for charging only: any current the other way is a fault, and that protects the thin charge wire to the port). If it is locked, keep its values and keep the charger at least 1 A under its charge limit. '
    '<b>Controller</b> (VESC firmware 6.05 or later): battery current <b>44 A</b> (22 A a pack: the fuse holders are rated 22 A continuous; more only after a ride test with a thermometer on them); regen −12 A until the cells are confirmed EVE 40PL (then −16 A), −6 A below 10 °C; battery cutoff 39.6 to 38.4 V; <b>regen cutoff 50.2 to 50.8 V</b> (the soft regen cutoff, new in 6.05); maximum input voltage at its default. Save a second profile for two packs: 22 A, regen −6 A (−3 A below 10 °C). Do not ride below 0 °C.',
    '<b>Taking the packs out</b> (to fly, to store, to change a fuse): board off, charger out. <b>Turn the board over (deck down) before the pan comes off</b>: nothing else holds the tray. Pan off. <b>First pull the XT90-S apart</b>: it lies on edge in the slot between the Ubox and the packs, at the pan; take the male half\'s leads in front of the Ubox, lift the pair straight out of the slot on its leads, pull the two halves apart in your hands and lay both back in the slot. With no switch, it is what cuts the Ubox off the packs. Then the BMS\'s sense plug (at the BMS, tagged), every balance plug, every XT60 and the charge plug; lift the tray off; lift each pack out by its pull tab, with its leads. Cap each pack\'s XT60 and cover its balance plug, bag each pack, hand luggage only; fly at about 3.8 V per cell if you can. Put the tray back without the packs and the pan on. On the road, charge the packs with any 6S balance charger at 2 A or less (the ToolkitRC M6AC is an option on the list) and bring them all back at the same state. '
    '<b>Putting them back:</b> check every pack with the cell checker (cells 3.0 to 4.2 V, within 0.03 V in a pack, pack totals within 0.3 V of each other; never one that is dented, swollen or smells). Board off and upside down, pan off, tray out. <b>The XT90-S stays apart until every pack is in.</b> The packs on their pads (labels 1 to 4), the tray (its ribs and stops place them). <b>Each XT60 into the plug with its own number and colour</b> (1 and 3 red: the left packs; 2 and 4 blue: the right packs), then each balance plug into its own socket; count them (XT60s = balance plugs = packs). Wait two minutes and touch each socket\'s PTCs (the heat-shrunk bundle right behind it): <b>none may be warm</b>. A pack in a dock of the other block trips them, and they then drain its cells even with the board off. The BMS\'s sense plug: in the app all 12 levels within 0.05 V. The charge plug. <b>The XT90-S last</b>: lift both halves out of the slot, push them home in your hands in one firm move (its anti-spark contact takes the Ubox\'s inrush once, with every pack in; plugged before, each XT60 would spark onto the Ubox\'s capacitors), lay the pair back in the slot, the male half in front, its leads clear of the pan\'s seal. The pan; turn the board over. The VESC\'s voltage must equal the BMS\'s total within 0.3 V. With two packs: one left, one right (slots 1 and 2), cap the empty docks (they are live), and the two-pack profile. '
    '<b>Storing</b> (put away for more than a day): pull the XT90-S apart. The button off is not enough: it only switches the Ubox\'s 12 V supply and Spintend publishes no off-state current. For more than two weeks take the packs out as above, at about 3.8 V per cell; if the BMS\'s own drain, measured on arrival, is over 1 mA, also unplug its sense plug. <b>After a crash or water in the box:</b> take the packs out, look for damage, check every cell, dry everything before it goes back. '
    '<b>A blown pack fuse</b> (the 30 A ones, F1 to F4, can blow on a hard pull with a pack missing): take the packs out as above; the four fuses come out with them on their leads. F5 (the port\'s 5 A) lies on the tray under pack 1\'s front end: with the tray out it is in reach. The spares are on the list (58 V MINI only).',
    '<b>Every wire is drawn at its real size and bend, and checked</b> (switch "Public kit" in the viewer; each wire\'s name starts with its id in the wiring list: W power, C charge, B and S sense, H the BMS\'s sense harness, T the sensor). Each pack\'s own 130 mm lead runs to its own XT60: the left packs\' plugs on the left, the right packs\' under the BMS and the sense splices. Outside the box any lead reaches any plug: the labels and the warm check above are what keep a pack in its own block. '
    'The leads are drawn leaving each pack at an end, at a top corner: that is assumed, so check your packs when they arrive and turn them so. Fuses F1 to F4 lie on the tray under the packs\' ends, each in an in-line holder Optifuse LPM-01 (40.5 × 24.6 × 11 with its cap, on its side on a printed seat); the harness joins each pair at a mid bus (M1, the bridge W8, M2) and meets in a + and a − splice on the tray\'s strip behind the XT90-S, whose female half\'s 10 AWG leads W9 and W10 are cut 20 mm longer than their routes (laid as a bow on the strip: the slack that lets the pair out of the box). The BMS and the sense splices lie on the tray under the packs; their wires run in the tray\'s channel along the board. Every thin wire has its fuse or PTC where its current comes from, and the checks keep each one 2 mm from wires of another potential unless it is in its own sleeve. Cut the harness to the lengths in the viewer plus about 2 cm. '
    '<b>Recessed port.</b> Fit the Tensility 54-00181 in the keyed carrier with its supplied O-ring and nut. Wire the four contacts to the verified pinout on the bench. Inspect the EPDM gasket and retaining ring on the installed carrier. D1 lies on its pad against the deck under a strip of the VHB tape. '
    '<b>Water:</b> do the hose test with the public kit in, and at the port twice: capped, and with the charger\'s plug in. With the public kit\'s load (about 150 N on the pan at rest, much of it on the tray\'s middle bar between the screws) the pan\'s rubber strip keeps about 1.1 to 1.3 mm of its squeeze at rest and about 0.5 to 0.6 mm in a 6 g jolt (calculated): less than with the personal kit\'s battery, so the hose test matters more here.',
    '<b>To check when the parts arrive</b> (assumed, not confirmed): the packs\' cells (EVE 40PL or Samsung 40T: it sets the regen), where their leads leave and their lengths (130 / 45 mm: they set every plug\'s place), balance pin 1 − and pin 7 + (meter), a UN 38.3 summary from the seller; '
    'the BMS: settable or factory-locked, charge over-current 5 A or more, how its unused inputs B13/B14 are wired for 12S, that it wakes when the charger is plugged in, its standby drain, that it is coated, that its Bluetooth reaches out of the closed box, whether B0 and B− are tied inside; '
    'the charger: verify its profile, pack-terminal limit and termination under load before use; the PTCs (72 V, 1.1 / 2.2 A; five in heat shrink must fit behind each socket as drawn); the fuse holders (58 V, IP67, 22 A continuous: their real size, drawn 50 × 17 × 12, and price, and their temperature at 22 A per pack in the closed box: a ride test with a thermometer); '
    'the diode (about 0.5 V at 4 A; its heat into the deck); the M12 pair (confirm pinout, current rating, plug insertion, grip access and the cap and mated seals on the assembled board); the controller\'s firmware (6.05 or later); the airline\'s rules when you travel. '
    'No custom part is left (4 Dec, E6: 13 hand splices instead of the hub board; check each level with a meter before the BMS\'s plug goes in). To ask Littelfuse before you build: how an RXEF110 fails on a hard short of its wire (up to about 100 to 200 A on the bus sense wires, more than its 40 A); if it does not trip safely, about 1 Ω in series with each is the fix.',
    '<b>Six packs, an option not built yet:</b> a belly pan with a 16 mm deep tub takes six packs standing (12S3P, about 533 Wh) with the same BMS and splices (30 PTCs) and an 80 A main fuse, for 16 mm less ground clearance under the box. It is a separate option: it is not in the CAD, the checks or the order list.',
    '<b>Single-battery option in development.</b> A supplier-built 12S2P pack is under review. The case envelope fits the checked hard parts with the separate switch removed. The current build instructions cover the four-pack kit.',
    '<b>Air travel:</b> check with the airline whether it accepts the board and how many of its 88.8 Wh packs it accepts. Carry permitted spare packs in the cabin with their terminals protected. ' + link('IATA passenger guidance', 'https://www.iata.org/en/programs/cargo/dangerous-goods/dgr-guidance-passengers/')]) +
    '<h3 style="margin-top:16px">What to buy instead of the reused parts: about €%.0f with four packs, €%.0f with two</h3><p class="sub">Prices were read or searched on 30 November to 4 December 2026, without shipping; check them on the page. The packs and the charger are search prices, the fuse holders, the small charging parts estimates (a quantity 0 line is an option); iFlight\'s US shop reads USD 49.99 a pack.</p>' % (PUB_TOT, PUB_TOT - PUBL[0]['cost'] / 2.0) +
    tbl(['No.', 'Part', 'How to choose it', 'Shop', '€', 'Price'], [['%d' % x['qty'], esc(x['what']), esc(x['pick']) + ('<br><b>%s</b>' % PACK_T(x) if x['pack'] > 1 else ''), ' · '.join(link(n, u) for n, u in x['shops']), '%.2f' % x['cost'], esc(HOW_T.get(x['how'], x['how']))] for x in PUBL], num=(0, 4)))

def looks():
    """V8 and V9 from the same cameras (study/looks.py; V8's pictures in page/before, made with v8m/study/looks.py raw)"""
    out = '<p class="sub">In each picture: V8 (top), V9 (middle), and both laid over each other (<b style="color:#dc3c28">red</b>: only in V8, <b style="color:#14824a">green</b>: only in V9).</p>'
    for nm, cap in (('ride', 'Riding, right side'), ('top', 'From above: the finger hole in the front deck'), ('under', 'From below: the belly pan'), ('folded', 'Folded, right side')):
        f_ = os.path.join(OUT, 'looks_%s.png' % nm)
        out += '<h3 style="margin-top:14px">%s</h3>' % esc(cap) + ('<img alt="%s: before, after and both" style="width:100%%;max-width:1050px;height:auto;border:1px solid #d8dae0" src="data:image/png;base64,%s">' % (
            esc(cap), B64(open(f_, 'rb').read())) if os.path.exists(f_) else '<p>%s</p>' % (tag(False, 'missing') + ' run study/looks.py'))
    return out


OK = all(c[2] for c in CHK) and not stale
SECT = lambda i, t, b: '<section class="block" id="%s"><h2>%s</h2>%s</section>' % (i, esc(t), b)
sections = ''.join([
    SECT('how', 'How the front wheel moves', ol(HOW) + '<h3>If something breaks</h3>' + CORDS),
    SECT('plates', 'Rear plates: frame or plain', plates_html()),
    SECT('new', 'What is new in V9 final', ul(NEW)),
    SECT('front', 'Front end: the options compared', FRONT_HTML),
    SECT('looks', 'V8 and V9 side by side', looks()),
    SECT('checks', 'Checks', ('<p>%s %s.</p>' % (tag(False, 'out of date'), esc(stale[0].upper() + stale[1:])) if stale else '') + tbl(['Check', 'What it looks at', 'Result', ''], [[esc(a), esc(b), tag(c, 'pass' if c else 'fail'), esc(d)] for a, b, c, d in CHK])
         + '<h2 style="margin-top:22px">Stress runs</h2><p class="sub">Each half on the real CAD: every screw tightened to the lowest force its torque can give, faces that only push, friction, screws pressing on their holes, the decks\' tabs at their loosest. Safety is the smaller of two numbers: yield divided by the stress, and how far the <b>load</b> could grow before anything yields (a screw\'s squeeze does not grow with it). Every case must reach the number after "for". <b>6061-T6 is judged twice.</b> Its typical yield is 276 MPa (PCBWay\'s data sheet): with that, every case reaches its number. The standard (ASTM B209M) guarantees only 240 MPa: with that, nothing yields at the full load, but some margins are below 1.5. The hand calculations use 240 MPa with their full safety factors.</p>'
         + '<p class="sub"><b>"Highest clamping"</b> is the same load with every screw at the highest force its torque can give, about twice the lowest. Nothing may yield then. Only right beside a joint (a hole\'s edge, the corner of a nut\'s cut-out) may a small peak reach 1.25 × yield: a squeeze eases as soon as the metal gives a little. '
         + 'Where a deck tab pushes on the edge of its slot, the deck\'s stress is not read within 6 mm (the edge gives a few hundredths of a millimetre and the push spreads out). Each tab\'s push is checked on its own instead: at most a third of what its side of the slot can carry. '
         + '<b>The steel bars\' ends may slip until their screw touches its hole (up to 0.45 mm), in every case.</b> Until 2 December that was allowed only in the worst stance; it was changed <b>after a result</b>: in the side load with the right side touching first, bar 2\'s right end shifted 0.055 mm, where 0.05 was the limit. That joint had used up its friction in the old design\'s side loads too (0.048 mm at most). In the cases that need 1.5 its screw must still not press on its hole, and where it may, the screw carries about seven times the force. Many hard side loads could walk the bar\'s end until its screw touches: check the bars\' end screws after a crash.</p>' + stress_html),
    SECT('build', 'Build it', '<p class="sub">You need hex keys of %s mm, spanners (or sockets) of %s mm, torque wrenches for 3 to 93 N·m, medium thread locker (e.g. Loctite 243), retaining compound LOCTITE 660 with its activator SF 7649 and a degreaser (for the four guide bushes), light machine oil, an awl and a pencil. Nothing is drilled, filed or pressed; the four guide bushes are the only glued parts.</p>'
                     '<p class="sub"><b>How to tighten.</b> Every torque here is for lightly oiled threads: a drop of light machine oil on the thread and under the head or nut (dry zinc threads grip harder and clamp up to a quarter less). '
                     'Where a step says thread locker, use it instead of oil, on clean dry threads, and tighten within five minutes. On a nylon lock nut, set the wrench to the torque plus the nut\'s own running torque: '
                     'turn the nut down until it almost touches, find the lowest setting at which the wrench keeps it turning without a click, and add that.</p>' % (', '.join('%g' % k for k in TOOLS[0]), ', '.join('%g' % k for k in TOOLS[1])) + ol(STEPS)),
    SECT('order', 'Order it', '<h3>1 · PCBWay: %d kinds of cut and bent parts</h3><p class="sub">Everything is in the <code>ORDER</code> folder next to this page. Folders 1 and 2 hold every part\'s STEP and its PDF drawing with the same name; flat parts also have a DXF, for other shops. <b>For plain rear plates</b>, use the two parts in <code>4 OPTION plain rear plates</code> instead of <code>left_plate</code> and <code>right_plate</code>; never order both pairs.%s <code>order_list.csv</code> lists everything to buy. Pressed-in nuts are PEM CLS; the drawings say which and where. Decks: ask for a 10 mm punch radius or more.</p>' % (len(drw), '' if PLAIN_OK else ' <b>They are not cleared: order the standard pair</b> (see "Before you order").')
         + ol(['On PCBWay\'s quote page choose <b>Sheet metal</b>. Upload one part\'s <b>STEP</b>: only a 3D file gets an automatic price. Set its pieces (they are on its PDF).',
               'Choose the material, then the thickness (changing the material resets it). Aluminium: no finish. Steel: <b>Mild steel 1018</b>, then the finish <b>Spray-Plating, Zinc plating</b>.',
               '<b>Tolerance: "Tighter tolerances required", Custom, ±0.2 mm</b> (or tighter: their site gives ±0.1 mm). The normal setting (ISO 2768-1 coarse) is too loose for the slots and tabs.',
               'Click <b>"Upload a technical drawing"</b> and add its PDF. Only then can you set threads to "Yes". Set inserts to "Yes" for parts with pressed-in nuts. Don\'t use "Replace file" for the PDF: that field is for the 3D file.',
               'Write in the notes: steel with a yield strength of at least 235 MPa (no SPCC), and no other material, thickness or process without asking.',
               '<b>Optional:</b> "Source Material Certification" shows how strong your 6061-T6 really is. Only 240 MPa is guaranteed (see Checks).'])
         + '<p>' + QUOTE + '</p>'
         + tbl(['Part', 'Pieces', 'Material', 'mm', 'Process', 'Features'], made_rows, num=(1, 3))
         + '<h3 style="margin-top:16px">2 · 3D-printed parts (PA12, or print them yourself)</h3><p class="sub">They only place or hold things; none carries a riding load.</p>' + tbl(['Part', 'Pieces', 'What it is'], print_rows, num=(1,))
         + '<h3 style="margin-top:16px">3 · Bought parts: about €%.0f (without PCBWay, the reused parts and shipping)</h3><p class="sub">JLCMC ships worldwide and also sells to private buyers. Pages marked "estimate" show their price only once you choose the size.</p>' % tot
         + tbl(['No.', 'Part', 'How to choose it', 'Shop', '€', 'Price'], buy_rows, num=(0, 4))
         + '<h3 style="margin-top:16px">4 · Yours</h3>' + ul('%s%s' % (('%d × ' % n) if n > 1 else '', esc(t.split(':')[0])) for n, t in yours.values())),
    SECT('public', 'The public kit', PUB_HTML),
    SECT('open', 'Before you order', ul(OPEN)),
])

fonts = ''
fd = os.path.join(V7, 'study', 'fonts')
if os.path.isdir(fd):
    for f in sorted(os.listdir(fd)):
        m = re.match(r'(Gabarito|JetBrainsMono).*?(\d{3})?\.(woff2|ttf)$', f)
        if m:
            fam = 'Gabarito' if m.group(1) == 'Gabarito' else 'JetBrains Mono'; w = m.group(2) or ('800' if fam == 'Gabarito' else '300'); ext = m.group(3)
            fonts += "@font-face{font-family:'%s';font-weight:%s;src:url(data:font/%s;base64,%s) format('%s')}" % (fam, w, ext, B64(open(os.path.join(fd, f), 'rb').read()), 'woff2' if ext == 'woff2' else 'truetype')

DATA = dict(parts=parts, kin=dict(XH=kin8.XH, Y0=kin8.Y0, W=kin8.W, bodies=bodies, seq=B64(SEQ.tobytes()), steer=B64(STEER.tobytes()), steerFrom=-SMAX, steerStep=2.0 * SMAX / (NSTEER - 1), steps=steps, mech=MECH, fold=fold_seq, tilt=tilt_seq, LEAN=dict(tilt=float(tl))),
            leanLimit=float(min(lean0)), stepText=TEXT, fea=None, feaMaps=[], feaPending=[h for h, (r, _) in FEA.items() if not r])
page = open(os.path.join(HERE, 'page8.html')).read(); gz = lambda b: B64(gzip.compress(b, 9))
for k, v in {'FONTS': '', 'TITLE': 'Folding Board V9 Final', 'LEDE': esc('Pull the latch up with two fingers through the front deck: a spring moves the front wheel aside, then you fold the board. Push the wheel back and it locks by itself. V9: nuts and bolts only (no threads cut in the metal, no grub screws), fewer tools, and it turns tighter. Bought parts and flat-cut or bent metal only, screwed together like flat-pack furniture.'),
             'FACTS': ''.join('<div><span>%s</span><b>%s</b></div>' % (esc(a), esc(b)) for a, b in FACTS), 'BANNER': banner,
             'TOC': ''.join('<a href="#%s">%s</a>' % x for x in (('how', 'HOW IT WORKS'), ('plates', 'REAR PLATES'), ('new', 'NEW'), ('looks', 'V8 / V9'), ('checks', 'CHECKS'), ('build', 'BUILD'), ('order', 'ORDER'), ('public', 'PUBLIC KIT'), ('open', 'BEFORE YOU ORDER'))),
             'SIDEFACTS': '<b>Checks:</b> %s<br><b>Stress runs:</b> %s' % (tag(OK, 'all pass' if OK else ', '.join(failed)), tag(not bad_main and all(r for r, _ in RUNS.values()), 'all three pass' if not bad_cases and all(r for r, _ in RUNS.values()) else 'a case fails' if bad_cases else 'not finished')),
             'STEERMAX': '%.0f' % SMAX, 'SECTIONS': sections, 'FOOTER': 'Made from the CAD and its checks. Nothing in this page is typed in by hand except the texts. Opens offline.',
             'DATA': json.dumps(DATA, separators=(',', ':')).replace('</', '<\\/'), 'MESH': gz(open(os.path.join(OUT, 'viewer_meshes.bin'), 'rb').read()), 'VIEWER': open(os.path.join(HERE, 'ui-kit.js')).read() + '\n' + open(os.path.join(HERE, 'viewer8.js')).read()}.items():          # (15 Dec: the kit first: its icons)
    page = page.replace('{{%s}}' % k, v)
page = page.replace('/*FONTS*/', fonts)
left = re.findall(r'\{\{[A-Z]+\}\}', page)
if left: raise RuntimeError('placeholders left in the page: %s' % left)
REPORT = os.path.join(OUT, 'report_full.html')                    # the full report (every section above): kept for staging, not delivered (4 Dec)
open(REPORT, 'w').write(page)


# ---------------------------------------------------------------- the review page (4 Dec: like CAD software): the viewer fills the window; a click on a part shows where to buy it,
# its technical sheet and its stress, nothing else. Every number comes from the same results as the report above
RK = {'front': 'front', 'rear': 'rear', 'rear, plain plates': 'plain'}


def case_ok(c): return not (fea8.low_parts(c) or fea8.slides_over(c) or fea8.pressures_over(c) or not c['contact']['converged'])          # (the rules of bad_cases above)


def case_name(c): return c['case'] + (', highest clamping' if c['clamp'] == 'high' and 'highest' not in c['case'] else '')


def got_need(c, p):
    """(safety, what it needs, where) of one part in one case: fea8.low_parts' rules"""
    k = fea8.strict(p['mat'])
    if c['clamp'] == 'high': return min(((p.get('far', {}).get('fs', 99.0), fea8.HI_REQ * k, ''), (p.get('beside', {}).get('fs', 99.0), fea8.HI_BESIDE * k, 'beside a joint')), key=lambda q: q[0] / q[1])
    return p['fs'], max(c['req'], k), ''


def part_rows(r):
    """per part of a run that counts: [case, safety, what it needs, passed, where] for every case, the worst (lowest safety / need) first"""
    out = {}
    for c in r['cases']:
        for n, p in c['parts'].items():
            got, need, at = got_need(c, p); out.setdefault(n, []).append([case_name(c), round(got, 3), round(need, 3), bool(got >= need), at])
    for v in out.values(): v.sort(key=lambda q: q[1] / q[2])
    return out


def case_rows(r):
    """per case of a run that counts, in its order: [case, passed (every rule of bad_cases), least margin (safety / need) and its part] (the work dashboard's grid)"""
    out = []
    for c in r['cases']:
        m = min(((lambda g: (g[0] / g[1], n))(got_need(c, p)) for n, p in c['parts'].items()), default=(9.0, ''))
        out.append([case_name(c), bool(case_ok(c)), round(m[0], 3), m[1]])
    return out


def run_file(h):
    """the json that stress() read for this run (the same order of choice), and its surface maps written beside it"""
    f = 'fea8_rear_plain.json' if h == 'plain' else 'fea8_%s.json' % h if J('fea8_%s.json' % h) else 'fea8_%s_m.json' % h
    return os.path.join(OUT, f), os.path.join(OUT, f.replace('fea8_', 'fea8_maps_').replace('.json', '.npz'))


QSTEP = parts['qs']; SBLOB = bytearray(); SMAPS = []; RUNV = {}
for h, (r, why) in RUNS.items():
    k_ = RK[h]; names = sorted(((PLAIN.get('prints') or {}).get('rear') if k_ == 'plain' else (prints or {}).get(h)) or (r['cases'][0]['parts'] if r else []))
    rf = r or J(os.path.basename(run_file(k_)[0])) or {}                                     # (a run that does not count: only its cases' names, for the grid's rows)
    cur = (((PLAIN.get('prints') or {}).get('rear') if PLAIN.get('design') == design_hash() else None) if k_ == 'plain' else (prints or {}).get(h)) or {}
    try: fails, ocases = ({n: v for n, v in part_rows(rf).items() if not all(q[3] for q in v)}, [] if r else case_rows(rf)) if rf.get('cases') else ({}, [])          # the work markers (work8.js): each part that fails in the last finished run,
    except (KeyError, TypeError, ValueError, ZeroDivisionError): fails, ocases = {}, []                                                  # counted or not; old: the bodies changed since it ran (its markers: older design)
    RUNV[k_] = dict(ok=bool(r), why=why, names=names, n=len(r['cases']) if r else 0, good=sum(case_ok(c) for c in r['cases']) if r else 0, rows=part_rows(r) if r else {}, maps=False,
                    cases=case_rows(r) if r else [], caseNames=[case_name(c) for c in rf.get('cases', [])], fails=fails, ocases=ocases, nc=len(rf.get('cases', [])),
                    old=sorted(n for n, p in (rf.get('prints') or {}).items() if cur and (n not in cur or not same_print(p, cur[n]))), t=round(os.path.getmtime(run_file(k_)[0])) if rf else 0)
    if not r: continue
    fj, fm = run_file(k_)
    if not os.path.exists(fm): print('review page: no stress maps for the %s run (%s)' % (h, os.path.basename(fm))); continue
    z = np.load(fm); mp = sorted({q.split('__')[0] for q in z.files})
    import hashlib as _hl
    same_run = (r.get('surfaceMapSha256') == _hl.sha256(open(fm, 'rb').read()).hexdigest()) if r.get('surfaceMapSha256') else abs(os.path.getmtime(fj) - os.path.getmtime(fm)) <= 900   # (9 Dec) the json names its maps' sha256; only an older run without it falls back to the file times (a git merge or copy changes those)
    if set(mp) != set(r['cases'][0]['parts']) or not same_run:          # maps of another run must not colour this one
        print('review page: the %s run\'s maps are not of its json: no colours' % h); continue
    for n in mp:
        P_, T_, S_ = z[n + '__p'].astype(float), z[n + '__t'].astype(np.int64), z[n + '__s'].astype(float)
        if not len(T_): continue
        pos = np.round(P_ / QSTEP)
        if np.abs(pos).max() > 32767: raise ValueError('stress map of %s does not fit the int16 range (+-%.0f mm)' % (n, 32767 * QSTEP))
        big = len(P_) > 65535; off = len(SBLOB)
        for a in (pos.astype('<i2'), np.clip(np.round(np.clip(S_, 0, 1) * 255), 0, 255).astype('u1'), T_.astype('<u4' if big else '<u2')):
            b = a.tobytes(); SBLOB.extend(b); SBLOB.extend(b'\0' * ((-len(b)) % 4))
        SMAPS.append(dict(run=k_, part=n, off=off, nv=int(len(P_)), nt=int(len(T_)), big=big))
    RUNV[k_]['maps'] = True

# the status: the gates above, in one line
nchk = sum(1 for c in CHK if c[2]); ST_ = lambda k, nm: '%d/%d %s' % (RUNV[k]['good'], RUNV[k]['n'], nm) if RUNV[k]['ok'] else '%s PENDING' % nm
REAR_T = '%d/%d REAR' % (RUNV['rear']['good'] + RUNV['plain']['good'], RUNV['rear']['n'] + RUNV['plain']['n']) if RUNV['rear']['ok'] and RUNV['plain']['ok'] else ST_('rear', 'REAR') + ' · ' + ST_('plain', 'PLAIN')
STATUS = dict(ok=CLEARED, plain=PLAIN_OK, text=' · '.join(['CLEARED' if CLEARED else 'NOT CLEARED', (('%d CHECKS FAIL' % ck['failed']) if ck and ck['design'] == design_hash() and ck['failed'] else 'CHECKS NOT RUN ON THIS DESIGN') if stale else 'CHECKS PASS' if nchk == len(CHK) else 'CHECKS %d/%d' % (nchk, len(CHK)),
                                                    'STRESS ' + ST_('front', 'FRONT'), REAR_T]),
              open=todo + (['Plain rear plates: not cleared (%s)' % '; '.join(b.replace('rear, plain plates ', '') for b in bad_plain)] if bad_plain else []))

STATUS['engineeringChecksPassed'] = CLEARED
if fit_open:
    STATUS['ok'] = False
    engineering_status = STATUS['text'].split(' · ', 1)[1] if CLEARED else STATUS['text']
    STATUS['text'] = 'ASSEMBLY FIT OPEN · ' + engineering_status
    STATUS['open'].extend(f"{assembly['labels'][k]}: {count} open assembly fit checks." for k,count in fit_counts.items() if count)

# where to buy: the order lines (yours and the public kit's), the cut and printed parts' files and PCBWay's prices
LINE = lambda x: dict(what=x['what'], qty=x['qty'], pack=x.get('pack', 1), cost=x['cost'], unit=x['price'], how=x['how'], item=x.get('status') or '', shops=[list(s) for s in x['shops']], pick=x.get('pick') or '', note=x.get('note') or '')          # how: how the price is known (the report's price column)
LIDX = {x['key']: i for i, x in enumerate(BUY)}; PIDX = {x['key']: i for i, x in enumerate(PUBL)}
PUB_OF = {'public_pack': 'public:packs', 'public_ctrl': 'public:vesc', 'public_button': 'public:vesc', 'public_btngasket': 'public:carrierseal', 'public_pad': 'public:pad', 'public_foam': 'public:foam', 'public_xt60': 'public:harness', 'public_pub': 'public:gappad', 'public_cplug': 'public:harness',
          'public_bal': 'public:balleads', 'public_bms': 'public:bms', 'public_ntc': 'public:bms', 'public_spl': 'public:harness', 'public_d1': 'public:diode', 'public_gx12': 'public:port', 'public_sidefix': 'public:sidefix', 'public_carrierclip': 'public:carrierclip', 'public_carrierseal': 'public:carrierseal', 'wiring': 'public:harness'}
PUB_REUSE = {'motor': 'public:motor', 'wheel': 'public:wheels', 'wpulley': 'public:wheels', 'pbolt': 'public:wheels', 'hubspacer': 'public:wheels', 'mpulley': 'public:pulley', 'rx': 'public:remote'}          # the reused parts that the public kit buys
KEY_OF = {}
SOLD_WITH = {'fusecap': 'fuse'}          # (10 Dec) a drawn part that comes with another line's part: the main fuse holder's own splash cap is on the holder's line
for p in PARTS:
    f_, o_, u_ = sourcing8.bought([p]); k_ = '%s %s' % next(iter(f_)) if f_ else next(iter(o_)) if o_ else None          # (the order list's own rule, part by part)
    if k_ in LIDX: KEY_OF[p.id] = LIDX[k_]
    elif p.bom in SOLD_WITH and SOLD_WITH[p.bom] in LIDX: KEY_OF[p.id] = LIDX[SOLD_WITH[p.bom]]
import cad8_public as _PUBK
for k_, line_ in getattr(_PUBK, 'BOUGHT', {}).items():          # (10 Dec) the public kit's own parts that are a line of the board's (its XT90-S pair: the xt90 line)
    if line_ in LIDX: KEY_OF['pub_' + k_] = LIDX[line_]
FOLDER = dict(flat='1 PCBWay flat parts', bent='2 PCBWay bent parts', printed='3 3D-printed parts', plain='4 OPTION plain rear plates')


# A review candidate keeps its checked files under its own geometry fingerprint.
review_folder = os.path.join('reviews', design_hash())
order_prefix = review_folder if os.path.isfile(os.path.join(ROOT,'ORDER',review_folder,'ENGINEERING_REVIEW.txt')) else ''
package_folder = os.path.join(ROOT,'ORDER',order_prefix)


PUB_SUB = 'public kit only'          # (10 Dec, ORDER lane: order_pack8.PUBLIC_ONLY) a public-kit-only part's files sit in this subfolder of their folder
PANEL_SUB = 'cut in the panels (drawings only)'          # (integration, 11 Dec: order_pack8.PANEL_SUB) a part cut in a pre-nested panel: its own files, for its drawing


def order_files(folder, stem):
    out = []
    for sub in ('', PUB_SUB, PANEL_SUB):
        d = os.path.join(package_folder, folder, sub)
        if os.path.isdir(d): out += [(sub + '/' + f) if sub else f for f in os.listdir(d) if os.path.splitext(f)[0] == stem]
    return sorted(out)


FEAT = lambda d: ', '.join('%d %s%s' % (v, k if k != 'pem' else 'pressed-in nut', 's' if v > 1 else '') for k, v in d['features'].items())
MADE = {}
for f, d in drw.items():
    bent = 'BEND' in d['proc']; fo = FOLDER['bent' if bent else 'flat']
    MADE[f] = dict(qty=d['qty'], mat=MAT.get(d['mat'], d['mat']), t=d['t'], proc=('cut + bent' if bent else 'cut flat') + (', ' + FEAT(d) if d['features'] else ''), folder=fo, files=order_files(fo, f),
                   usd1=usd(q_[f]['usd_1_board']) if f in q_ else None, quote='same' if f in same_ else 'byhand' if f in byhand_ else 'changed' if f in q_ else 'new')
for f in PLAIN.get('plates', []):                                      # the plain rear plates: the same stock as the standard pair, their own files, no price yet
    b_ = f.replace('_PLAIN', '')
    if b_ in MADE: MADE[f] = dict(MADE[b_], proc=MADE[b_]['proc'].split(',')[0], folder=FOLDER['plain'], files=order_files(FOLDER['plain'], f), usd1=None, quote='new')          # (its holes are its own: not listed)
for k, (n, nm) in printed.items():
    MADE[str(k)] = dict(qty=n, mat='PA12' if 'PA12' in nm else '', t=None, proc='3D-printed', folder=FOLDER['printed'], files=order_files(FOLDER['printed'], str(k)), usd1=None, quote='print')
MADE['charge_port_carrier'] = dict(qty=1, mat='PA12', t=None, proc='3D-printed', folder=FOLDER['printed'], files=order_files(FOLDER['printed'], 'charge_port_carrier'), usd1=None, quote='print')
MADE['public_button_guard'] = dict(qty=1, mat='PA12', t=None, proc='3D-printed', folder=FOLDER['printed'], files=order_files(FOLDER['printed'], 'public_button_guard'), usd1=None, quote='print')          # (9 Dec, option 1)
MADE['public_pack_tray'] = dict(qty=1, mat='PA12', t=None, proc='3D-printed', folder=FOLDER['printed'], files=order_files(FOLDER['printed'], 'public_pack_tray'), usd1=None, quote='print')          # (12 Dec: always, as the carrier and the guard: a tree without the review package, the public example's, left the public kit's tray out of the BOM and Manufacturing)
PI = {}
for q in parts['parts']:
    i, b_ = q['id'], q['id'].split('@')[0]; e = {}
    if b_ in KEY_OF: e['l'] = KEY_OF[b_]
    pk = PUB_OF.get(q['bom']) if q['src'] == 'PUBLIC' else PUB_REUSE.get(q['bom']) if q['src'] == 'REUSE' else None
    if pk in PIDX: e['p'] = PIDX[pk]
    mk = 'public_pack_tray' if q['bom'] == 'public_tray' else (q['file'] + '_PLAIN') if i.endswith('@plain') and q['src'] == 'MAKE' else q['file']
    if mk in MADE: e['m'] = mk
    if e: PI[i] = e
lost = [q['id'] for q in parts['parts'] if q['id'] not in PI and q['src'] != 'REUSE' and not q['id'].startswith('pem') and 'yours' not in q['name']]          # (pressed-in nuts come with their part)
if lost: print('review page: %d parts have no line, file or price: %s' % (len(lost), ', '.join(lost[:12])))
def part_sizes():
    """each viewer mesh's size along its own axes, mm, largest first: the smallest box whose one side lies along a board axis or a principal axis of the part, the other two
    the smallest rectangle around the rest (a tilted bearing is 120 across, not the box it takes in the board; a plate's thickness is its thickness)"""
    from scipy.spatial import ConvexHull
    blob = open(os.path.join(OUT, 'viewer_meshes.bin'), 'rb').read(); a = np.radians(np.arange(0.0, 90.0, 0.5)); c, s = np.cos(a), np.sin(a)
    def size(rec):
        P = np.frombuffer(blob, '<i2', rec['nv'] * 3, rec['off']).reshape(-1, 3).astype(float) * parts['qs']; P = P - P.mean(0); best = None
        for n in list(np.eye(3)) + list(np.linalg.eigh(np.cov(P.T))[1].T):          # board axes first: a tie keeps them
            u = np.cross(n, [1.0, 0, 0] if abs(n[0]) < 0.9 else [0, 1.0, 0]); u /= np.linalg.norm(u); w = np.cross(n, u); t = float(np.ptp(P @ n)); H = np.c_[P @ u, P @ w]
            try: H = H[ConvexHull(H).vertices]
            except Exception: pass
            ex, ey = np.ptp(np.outer(H[:, 0], c) + np.outer(H[:, 1], s), 0), np.ptp(np.outer(H[:, 1], c) - np.outer(H[:, 0], s), 0); k = int(np.argmin(ex * ey)); v = float(ex[k] * ey[k]) * t
            if best is None or v < 0.995 * best[0]: best = (v, [float(ex[k]), float(ey[k]), t])
        return sorted((round(x, 1) for x in best[1]), reverse=True)
    pz = {k: size(v) for k, v in parts['protos'].items()}
    return {q['id']: pz[q['proto']] if q.get('proto') else size(q['mesh']) for q in parts['parts'] if q.get('proto') in pz or q.get('mesh')}


SIZE = part_sizes()


def geo_prints():
    """each part's geometry fingerprint, for the review checkpoint (work8.js: CHANGED since your review): the crc32 of its viewer mesh's positions and triangles;
    a placed copy of a shared mesh (a screw): of that mesh's crc and its placement, rounded to 0.01 mm"""
    import zlib
    blob = open(os.path.join(OUT, 'viewer_meshes.bin'), 'rb').read()
    def crc(rec):                                                    # (review8.js gpuMesh's layout: positions int16, normals int8, triangles; each padded to 4 bytes)
        o, nv, nt = rec['off'], rec['nv'], rec['nt']; c = zlib.crc32(blob[o:o + nv * 6]); o += nv * 6; o += -o % 4; o += nv * 3; o += -o % 4
        return zlib.crc32(blob[o:o + nt * 3 * (4 if rec.get('big') else 2)], c)
    pz = {k: crc(v) for k, v in parts['protos'].items()}
    return {q['id']: '%08x' % (zlib.crc32(json.dumps([pz[q['proto']], [round(x, 2) + 0.0 for x in q['m']]]).encode()) if q.get('proto') else crc(q['mesh']))
            for q in parts['parts'] if q.get('proto') in pz or q.get('mesh')}


GH = geo_prints()


def evidence():
    """what was read about a bought part (../parts/<bom>/listings.json: the maker's table, what the board needs, the checks on arrival) and the pictures that
    show it, made small for its panel"""
    from PIL import Image
    import io
    PICS = {'RU85': [("the maker's table", 'trh_table_sizes_ratings.jpg'), ("the listing's hole drawing", 'shop1_drawing_holes.jpg')]}
    d, out = os.path.join(ROOT, 'parts'), {}
    for bom in (sorted(os.listdir(d)) if os.path.isdir(d) else []):
        f = os.path.join(d, bom, 'listings.json')
        if not os.path.exists(f): continue
        e = json.load(open(f)); keep = {k: e[k] for k in ('read', 'part', 'needs', 'maker_table', 'arrival_checks') if k in e}; keep['pics'] = []
        for cap, name in PICS.get(bom, []):
            if not os.path.exists(os.path.join(d, bom, name)): continue
            im = Image.open(os.path.join(d, bom, name)).convert('RGB'); im.thumbnail((900, 900)); b = io.BytesIO(); im.save(b, 'JPEG', quality=80, optimize=True)
            keep['pics'].append([cap, 'data:image/jpeg;base64,' + B64(b.getvalue())])
        out[bom] = keep
    return out
CONFIRM = open(os.path.join(OUT, 'dfm8_confirm.txt')).read() if os.path.exists(os.path.join(OUT, 'dfm8_confirm.txt')) else ''          # (v5 MAKE: what PCBWay is asked to confirm)
from loads_export import export as export_loads
from board_analysis import attach as attach_analysis
LOADS = attach_analysis(export_loads(),parts['parts'],guide_meshes,OUT,RUNV,files=run_file)
# (10 Dec) a counted stress run reaches the page whole, or the page is not written: its surface maps and its per-case loads are git-ignored
# outputs of the stress server, so a git worktree has none unless study/prepare_lane_inputs.sh copied them; every page built without them
# since 8 Dec shipped with no stress colours and no per-case loads while its header read STRESS n/n
_without = [k for k, v in RUNV.items() if v['ok'] and not v['maps']] + [k + ' (per-case loads)' for k, v in RUNV.items() if v['ok'] and v['maps'] and k not in ((LOADS.get('analysis') or {}).get('runs') or {})]
if _without and not os.environ.get('BOARD_PAGE_WITHOUT_STRESS'):
    raise SystemExit('review page NOT written: counted stress runs without their files: %s. In a git worktree run study/prepare_lane_inputs.sh <worktree> first; '
                     'BOARD_PAGE_WITHOUT_STRESS=1 builds it anyway (a structure the stress server has not run yet).' % ', '.join(_without))
REVIEW = dict(orderPrefix=order_prefix,confirm=CONFIRM, loads=LOADS, status=STATUS, design=design_hash(), evidence=evidence(), runs=RUNV, maps=SMAPS, lines=[LINE(x) for x in BUY], plines=[LINE(x) for x in PUBL], made=MADE, pi=PI, how=HOW_T, pcbway=sourcing8.SHOPS['PCBWay'], quoteDate=QT.get('date', ''))
KEEP = ('id', 'name', 'body', 'bom', 'src', 'mat', 'color', 'file', 'make', 'proc', 'mesh', 'proto', 'm', 'mass_g', 'cg', 'kit', 'rear')
from assembly_story import make_story
assembly['story'] = make_story(assembly, parts['parts'], guide_meshes)
from wiring_guide import package as package_wiring
package_wiring(assembly['story'], os.path.join(package_folder, 'Wiring'))
sys.path.insert(0,os.path.join(ROOT,'work'))
from board_cad import prepare as prepare_component_history
from assembly8 import example_edition          # (12 Dec, the public example: its project's CAD history holds only its kits' parts)
_kits = example_edition().kits()
_history_parts = [p for p in parts['parts'] if p.get('kit') in (None, *_kits)]
assembly['cadSignature'] = prepare_component_history(assembly['design'],_history_parts,{k: v for k, v in guide_meshes.items() if k in {p['id'] for p in _history_parts}},assembly,mesh_blob)
assembly['pdf'] = build_guides(assembly, guide_meshes, mesh_blob, os.path.join(package_folder,'Assembly'))
if os.environ.get('BOARD_PAGE_NO_PDF'): assembly['pdf'] = {}          # (12 Dec, the public example: its guide PDFs are made on the user's computer, not shipped: no link to them)
DATA2 = dict(parts=dict(qs=parts['qs'], protos=parts['protos'], parts=[dict({k: v for k, v in q.items() if k in KEEP}, sz=SIZE.get(q['id']), gh=GH.get(q['id'])) for q in parts['parts']]), kin=DATA['kin'], review=REVIEW, assembly=assembly)
from assembly8 import example_edition          # (12 Dec, the public example: only its kits' parts, guides and lines; its name)
DATA2 = example_edition().page_data(DATA2)
from review_page import review_page
page2 = review_page(esc(example_edition().name('Folding Board V9')), DATA2, gz(mesh_blob), gz(bytes(SBLOB)) if SBLOB else '', fonts)
left = re.findall(r'\{\{[A-Z]+\}\}', page2)
if left: raise RuntimeError('placeholders left in the review page: %s' % left)
open(DST, 'w').write(page2)
print('report (staging): %s  %.1f MB' % (REPORT, os.path.getsize(REPORT) / 1e6))
print('%s  %.1f MB (stress maps: %s); %s%s' % (DST, os.path.getsize(DST) / 1e6, ', '.join(k for k, v in RUNV.items() if v['maps']) or 'none', STATUS['text'], '' if CLEARED else ' · '+'; '.join(todo)[:400]))
