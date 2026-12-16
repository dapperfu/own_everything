"""concept_page10.py — the V10 concept's page (3 Dec 2026): the rough 3D model from concept10.py in V10's viewer, with its motions (bumps, steering, twist, fold with the
wheel moving by itself, open), what changed, what went, what is new, what was checked and what is still open. One offline HTML file.
python study/concept_page10.py [destination.html]"""
import os, sys, json, math, time, gzip, base64, re, html
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..'); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(ROOT, 'model'))
import concept10 as C10
import numpy as np
import cad8_base as B, kin8
import export8 as E8
OUT = os.path.join(ROOT, 'out'); PAGE = os.path.join(ROOT, 'page'); V7 = os.path.join(ROOT, '..', 'v7')
DST = sys.argv[1] if len(sys.argv) > 1 else os.path.join(OUT, 'folding_board_v10_concept.html')
esc = lambda s: html.escape(str('' if s is None else s)); B64 = lambda b: base64.b64encode(b).decode()


def ul(x): return '<ul class="pts">' + ''.join('<li>%s</li>' % q for q in x) + '</ul>'
def ol(x): return '<ol class="pts">' + ''.join('<li>%s</li>' % q for q in x) + '</ol>'
def tbl(head, rows):
    return '<div class="scroll"><table><thead><tr>' + ''.join('<th>%s</th>' % h for h in head) + '</tr></thead><tbody>' + \
        ''.join('<tr>' + ''.join('<td>%s</td>' % c for c in r) + '</tr>' for r in rows) + '</tbody></table></div>'
SECT = lambda i, t, b: '<section class="block" id="%s"><h2>%s</h2>%s</section>' % (i, esc(t), b)

t0 = time.time()
INFO = C10.build(); C10.INFO.update(INFO)
parts = B.PARTS
chk = json.load(open(os.path.join(OUT, 'concept10.json')))
n_pose = len(chk['checks']); n_clash = sum(len(c['clashes']) for c in chk['checks'])

# ---------------------------------------------------------------- meshes (as export8: fasteners instanced from their prototypes)
LIN, ANG = 0.06, 0.28
protos, manifest, blob = {}, [], bytearray()
ext = 0.0
for p in parts:
    bb = (B.FASTENERS[p.proto] if p.proto else p.shape).BoundingBox(); ext = max(ext, abs(bb.xmin), abs(bb.xmax), abs(bb.ymin), abs(bb.ymax), abs(bb.zmin), abs(bb.zmax))
QS = 1.0 / math.floor(32767 / (1.03 * ext))
def quant(a): q = np.round(np.asarray(a, dtype=float) / QS); assert not q.size or np.abs(q).max() <= 32767; return q.astype('<i2')
def push_mesh(pos, nrm, tri, edges):
    off = len(blob); pos_q = quant(pos); nrm_q = np.clip(np.round(nrm * 127), -127, 127).astype('i1'); big = len(pos) > 65535; idx = tri.astype('<u4' if big else '<u2')
    ed = [quant(pl) for pl in edges]; ecount = np.array([len(q) for q in ed], dtype='<u2') if ed else np.zeros(0, dtype='<u2')
    for arr in (pos_q, nrm_q, idx):
        b = arr.tobytes(); blob.extend(b); blob.extend(b'\0' * ((-len(b)) % 4))
    b = ecount.tobytes(); blob.extend(b); blob.extend(b'\0' * ((-len(b)) % 4))
    for q in ed: blob.extend(q.tobytes())
    blob.extend(b'\0' * ((-len(blob)) % 4))
    return dict(off=off, nv=int(len(pos)), nt=int(len(tri)), big=bool(big), ne=int(len(ed)), nep=int(sum(len(q) for q in ed)))
for p in parts:
    rec = dict(id=p.id, name=p.name, body=p.body, bom=p.bom, src=E8.source_of(p), mat=p.mat, color=[round(c, 3) for c in (p.color or (0.6, 0.6, 0.6))], coll=p.coll, flex=p.flex,
               file=p.file, note=p.note, ports=p.ports, allow=p.allow, make=E8.PROC.get(p.proc), proc=p.proc)
    if p.proto:
        if p.proto not in protos:
            sh = B.FASTENERS[p.proto]; pos, nrm, tri = E8.tess_viewer(sh, 0.03, 0.35); protos[p.proto] = push_mesh(pos, nrm, tri, E8.feature_edges(sh, 0.03, 0.35))
        m = p.loc.wrapped.Transformation(); rec['proto'] = p.proto; rec['m'] = [round(m.Value(r, c), 6) for r in (1, 2, 3) for c in (1, 2, 3, 4)]
    else:
        pos, nrm, tri = E8.tess_viewer(p.shape, LIN, ANG)
        rec['mesh'] = push_mesh(pos, nrm, tri, E8.feature_edges(p.shape, LIN, ANG) if not p.flex and p.bom not in ('foam', 'wiring') else [])
    rec.update(E8.massprops(p)); manifest.append(rec)
print('meshes %.1f MB, %d parts (%.0f s)' % (len(blob) / 1e6, len(manifest), time.time() - t0))
PARTS_DATA = dict(qs=QS, protos=protos, parts=manifest, wires=[])

# ---------------------------------------------------------------- motions
bodies = sorted({p.body for p in parts}); F_, fold_, tilt_, steps = [], [], [], [dict(key='RIDE', **{'from': 0, 'n': 1})]
def frame(s):
    P = C10.poses(s); F_.append(np.array([P[b][:3, :].T.ravel() if b in P else np.eye(4)[:3, :].T.ravel() for b in bodies])); fold_.append(round(float(s.get('fold', 0.0)), 3)); tilt_.append(0.0)
def step(key, states):
    a = len(F_)
    for s in states: frame(s)
    steps.append(dict(key=key, **{'from': a, 'n': len(states)}))
lin = np.linspace; RB, RD, FB, FD = C10.REAR_BUMP, C10.REAR_DROOP, C10.FRONT_BUMP, C10.FRONT_DROOP
wave = lambda a, b, n: [float(v) for v in list(lin(0, a, n)) + list(lin(a, -b, 2 * n)) + list(lin(-b, 0, n))]
frame({})
step('REAR WHEEL OVER A BUMP', [dict(rear_mm=v) for v in wave(RB, RD, 8)])
step('FRONT WHEEL OVER A BUMP', [dict(front_mm=v) for v in wave(FB, FD, 8)])
step('TWIST THE GRIP', [dict(hlock=float(k)) for k in lin(0, 1, 8)])
lift = lambda k: dict(rear_mm=-RD * k, front_mm=-FD * k)
step('FOLD: THE WHEEL MOVES OVER BY ITSELF', [dict(hlock=1.0, fold=float(f), **lift(min(1.0, f / 20.0))) for f in lin(0, 180, 73)])
step('FOLDED', [dict(hlock=1.0, fold=180.0, **lift(1.0))] * 10)
step('OPEN: THE WHEEL COMES BACK BY ITSELF', [dict(hlock=1.0, fold=float(f), **lift(min(1.0, f / 20.0))) for f in lin(180, 0, 73)])
step('TWIST BACK: LOCKED', [dict(hlock=float(k)) for k in lin(1, 0, 8)])
SEQ = np.array(F_, dtype=np.float32); F_.clear(); fold_seq, tilt_seq = fold_[:], tilt_[:]
SMAX = 65.0; NSTEER = 66
for a in lin(-SMAX, SMAX, NSTEER): frame(dict(steer=float(a)))
STEER = np.array(F_, dtype=np.float32)

# ---------------------------------------------------------------- texts
f_on, f_out = C10.fold_at_shift(0.0), C10.fold_at_shift(1.0)
slot = math.degrees(math.atan2(C10.SHIFT, C10.RAMP))
kg0, kg1 = INFO['base_mass'], INFO['final_mass']
TEXT = ['Riding. Both wheels are sprung now: the rear wheel on a swingarm, the front wheel on two short links. Each sits on a polyurethane spring.',
        '1 · Over a bump the rear wheel rises up to %.0f mm and drops %.0f mm. The two rear plates turn as one swingarm round a shaft just behind the motor, on the motor-wheel line, so the belt keeps its length. The spring inside the arm, under the deck\'s kick, takes it.' % (RB, RD),
        '2 · The front wheel rises up to %.0f mm and drops %.0f mm. Its two links turn on a bolt behind and above the axle, so the wheel moves up and a little forward, away from the steering bearing. A spring under each leg\'s hood takes it.' % (FB, FD),
        '3 · Twist the grip: the hinge lock swings clear (V10 concept: one strut, on the left).',
        '4 · Fold. A crank on the hinge pin turns with the rear half and pushes a rod under the front deck. From about %.0f° to %.0f° of folding, the rod\'s cam slides the whole steering head %.0f mm to the right. You do nothing: no latch, no finger hole, no spring. The wheels only meet at 159°.' % (f_on, f_out, C10.SHIFT),
        '5 · Folded: the wheels side by side, as in V9.',
        '6 · Open it: the same crank pulls the rod back and the head returns by itself. The slot\'s straight end then holds it there for riding.',
        '7 · Twist back: locked. Ready to ride.']
NEWP = [p for p in parts if p.bom == 'concept']
grp = lambda pre: [p for p in NEWP if p.id.startswith(pre)]
rows_new = [[esc(p.name), esc({'BUY': 'buy', 'LASER': 'cut (PCBWay)', 'LASER+BEND': 'cut and bent (PCBWay)', 'PRINT': 'printed (PCBWay)'}.get(p.proc, p.proc)), '%.0f g' % (C10.NEW_MASS.get(p.id, 0.0) * 1000)] for p in NEWP]
gone_names = {}
for pid, nm, g in INFO['removed']:
    k = re.sub(r'\s*\(.*', '', nm)[:70]; gone_names.setdefault(k, [0, 0]); gone_names[k][0] += 1; gone_names[k][1] += g
rows_gone = [[esc(k), str(v[0]), '%.0f g' % v[1]] for k, v in sorted(gone_names.items(), key=lambda kv: -kv[1][1])]
HOW = ['<b>Rear suspension.</b> The left and right rear plates become one swingarm. It turns on a Ø16 shaft at (%.0f, %.0f), just behind the motor and on the line from the motor to the wheel, so the belt\'s length changes less than 0.3 mm over the travel. Folded, the steering carriage\'s side plates lie right across that line, so the shaft cannot cross the board. The arm turns on its left side only: the shaft runs from the left rail to the motor plate, and a steel tube with two PTFE-lined bushes carries the arm. The right plate hangs on the left one through the front cross station and the axle.' % C10.P_S,
       '<b>The motor stays on the frame.</b> Its plate now hangs on the left rail on two 65 mm posts, and it grows backwards to hold the shaft\'s right end. Gone: the rear cross station, the four spacer plates, the four short cross plates and the two 220 mm bolts.',
       '<b>Rear spring.</b> A microcellular polyurethane spring (Ø40 × 30, Cellasto type: bought) sits inside the arm under the deck\'s kick. A bent bracket between the plates presses it up against a seat bolted between the rails. Motion ratio %.2f. The plates\' tops are cut so that, at full bump, they stay 3 mm under the deck.' % INFO['rpu']['mr'],
       '<b>Front suspension.</b> The fork legs now end at a pivot about 57 mm behind and above the axle. Two 6 mm steel links outside the legs carry the axle. A Ø20 × 22 polyurethane spring sits on a bent ledge of each link, under a hood of its leg (motion ratio %.2f). The legs move %.1f mm in and the rear right plate %.1f mm in, so the folded board gets no wider.' % (INFO['fpu']['mr'], C10.LEG_DZ, C10.DZ_RPLT),
       '<b>Wheel moved by the fold.</b> The hinge pin is split in two where the drive passes. Its right piece is keyed (D-flat) in the right rear rail and carries a 30 mm crank where the right lock strut was. An 80 mm link drives a steel rod and cam plate (one part) under the front deck, %.0f mm of travel. A pin on the carriage runs in the cam\'s slot: %.0f mm straight, then %.0f° across %.0f mm, then %.0f mm straight. In the straight ends a push on the wheel cannot move the rod: they hold the head at home for riding and out when folded.' % (C10.TRAVEL, C10.DW0, slot, C10.SHIFT, C10.DW1),
       '<b>Hinge lock.</b> One strut, on the left. The right side is where the drive now runs. That strut takes the whole hogging moment, so it must get stronger (thicker plate, bigger tip and pivot): not drawn yet.',
       '<b>Smaller changes the checks forced:</b> the grip loses its right keys; the right inner hinge leaf\'s two upper bolts become countersunk (the crank turns over them); the carriage rib\'s lower corner is cut and its lower screw moves 14 mm up; the wheel pulley\'s bolts are 3 mm shorter; the legs\' crown nuts are plain hex nuts.']
OPEN = ['<b>Strength: nothing new is checked yet.</b> Swingarm and its one-sided pivot, the motor plate as the shaft\'s support, the rail lug, the front links and their pivots, the single lock strut, the crank, link, rod, cam and pin under riding side loads. Hand checks first, then one stress run for each half.',
        '<b>Springs:</b> pick the polyurethane grades and sizes for 60-130 kg riders (sag, bottoming, rebound). The ride study wanted some damping: microcellular polyurethane gives a little; to be checked against the 30 % comfort target.',
        '<b>Steering:</b> V10\'s stability criteria again with the wheel on links. The trail now changes a few mm over the travel.',
        '<b>Folded stand:</b> the plain plates have no feet. Feet go on the frame (the rails\' rear ends), not on the moving arm.',
        '<b>Motor plate:</b> on two posts here. A third support has to be found (inside the belt loop the belt guard is in the way).',
        '<b>Belt changes:</b> the belt runs round the pivot shaft. Changing it means taking the shaft out (two nuts).',
        '<b>Weight and price:</b> this concept is %.1f kg against V10\'s %.1f kg with the same plain plates (CAD weights). New bought parts: springs, bushes, shaft, shoulder screws. New cut parts: crank, link, rod/cam, ear, arm, links, brackets. The latch, push-out spring, 4 spacer plates and 4 short cross plates go. Not priced yet.' % (kg1, kg0),
        '<b>Then</b> the full design: drawings, cutting files, order list, quotes and the page, as for V9.']
FACTS = [('REAR TRAVEL', '+%.0f / −%.0f mm' % (RB, RD)), ('FRONT TRAVEL', '+%.0f / −%.0f mm' % (FB, FD)), ('WHEEL MOVES', '%.0f mm, by the fold' % C10.SHIFT),
         ('CLASHES', '%d in %d positions' % (n_clash, n_pose)), ('WEIGHT', '%.1f kg (V10 %.1f)' % (kg1, kg0)), ('STATUS', 'CONCEPT: not stress-checked')]
banner = '<div class="answer" style="border-color:var(--bad)"><b class="k" style="color:var(--bad)">Concept: don\'t order from this page.</b> Rough shapes on the real V10 CAD. They fit (no clashes in %d positions) but nothing new is checked for strength yet.</div>' % n_pose
checks_rows = [[esc(c['pose']), ('<span class="tag ok">clear</span>' if not c['clashes'] else '<span class="tag bad">%d</span>' % len(c['clashes']))] for c in chk['checks']]
sections = ''.join([
    SECT('how', 'What you are looking at', ul(HOW)),
    SECT('checks', 'Clash checks (every part against every other)', '<p class="muted">Each position below was checked part against part (intended contacts excluded). Fold positions are taken with both springs fully out, because the board is lifted when you fold it.</p>' + tbl(['Position', 'Clashes'], checks_rows)),
    SECT('new', 'New parts (rough)', tbl(['Part', 'Made how', 'Weight'], rows_new)),
    SECT('gone', 'Taken out', tbl(['Part', 'How many', 'Weight'], rows_gone)),
    SECT('open', 'Still to do before ordering', ul(OPEN))])
fonts = ''
fd = os.path.join(V7, 'study', 'fonts')
if os.path.isdir(fd):
    for f in sorted(os.listdir(fd)):
        m = re.match(r'(Gabarito|JetBrainsMono).*?(\d{3})?\.(woff2|ttf)$', f)
        if m:
            fam = 'Gabarito' if m.group(1) == 'Gabarito' else 'JetBrains Mono'; w = m.group(2) or ('800' if fam == 'Gabarito' else '300'); e = m.group(3)
            fonts += "@font-face{font-family:'%s';font-weight:%s;src:url(data:font/%s;base64,%s) format('%s')}" % (fam, w, e, B64(open(os.path.join(fd, f), 'rb').read()), 'woff2' if e == 'woff2' else 'truetype')
DATA = dict(parts=PARTS_DATA, kin=dict(XH=kin8.XH, Y0=kin8.Y0, W=kin8.W, bodies=bodies, seq=B64(SEQ.tobytes()), steer=B64(STEER.tobytes()), steerFrom=-SMAX, steerStep=2.0 * SMAX / (NSTEER - 1),
            steps=steps, fold=fold_seq, tilt=tilt_seq, LEAN=dict(tilt=0.0)), leanLimit=40.0, stepText=TEXT, fea=None, feaMaps=[], feaPending=['rear', 'front'])
page = open(os.path.join(PAGE, 'page8.html')).read().replace('Folding Board · V10 manual', 'Folding Board · V10 concept')
for k, v in {'TITLE': 'Folding Board V10 Concept',
             'LEDE': esc('A rough 3D model of V10 with every requested feature. Both wheels are sprung, and the front wheel now moves aside by itself while you fold, and back when you open: no latch, no finger hole, no push-out spring. It is built on the real V10 CAD and checked for clashes, not yet for strength.'),
             'FACTS': ''.join('<div><span>%s</span><b>%s</b></div>' % (esc(a), esc(b)) for a, b in FACTS), 'BANNER': banner,
             'TOC': ''.join('<a href="#%s">%s</a>' % x for x in (('how', 'WHAT YOU SEE'), ('checks', 'CLASH CHECKS'), ('new', 'NEW PARTS'), ('gone', 'TAKEN OUT'), ('open', 'STILL TO DO'))),
             'SIDEFACTS': '<b>Clashes:</b> <span class="tag %s">%d in %d positions</span><br><b>Strength:</b> <span class="tag bad">not checked yet</span>' % ('ok' if n_clash == 0 else 'bad', n_clash, n_pose),
             'STEERMAX': '%.0f' % SMAX, 'SECTIONS': sections, 'FOOTER': 'Made from the V10 CAD by study/concept10.py and concept_page10.py, 3 Dec 2026. Opens offline.',
             'DATA': json.dumps(DATA, separators=(',', ':')).replace('</', '<\\/'), 'MESH': B64(gzip.compress(bytes(blob), 9)), 'VIEWER': open(os.path.join(PAGE, 'viewer8.js')).read()}.items():
    page = page.replace('{{%s}}' % k, v)
page = page.replace('/*FONTS*/', fonts)
left = re.findall(r'\{\{[A-Z]+\}\}', page)
if left: raise RuntimeError('placeholders left: %s' % left)
os.makedirs(os.path.dirname(DST), exist_ok=True); open(DST, 'w').write(page)
json.dump(dict(base_kg=kg0, concept_kg=kg1, poses=n_pose, clashes=n_clash, new=[(p.id, p.name) for p in NEWP], removed=INFO['removed']), open(os.path.join(OUT, 'concept10_page.json'), 'w'), indent=1)
print('%s  %.1f MB  (%.0f s)' % (DST, os.path.getsize(DST) / 1e6, time.time() - t0))
