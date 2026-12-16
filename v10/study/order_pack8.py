"""order_pack8.py — V9 fabrication files and local order list:
  ORDER/1 PCBWay flat parts      STEP (PCBWay's instant price only works with a 3D file) + PDF drawing + DXF, for each part
                                 + PANEL_*.dxf/.svg: the small flat parts of one material and thickness in one pre-nested DXF (study/panels8.py, 6 Dec): those parts are ordered in it
  ORDER/2 PCBWay bent parts      STEP + PDF drawing (bends, pressed-in nuts) + DXF flat pattern (one centre line per bend, K 0.3; the STEP is the master) + the places PCBWay is asked to confirm
  ORDER/3 3D-printed parts       STL + PDF technical drawing (public_* belongs to the public kit)
  ORDER/4 OPTION plain rear plates   DXF + PDF of the two rear plates without feet and frame: INSTEAD of left_plate and right_plate (study/plain_plates.py), never both pairs
  ORDER/order_list.csv           every line to order: made, printed and bought parts (opens in Excel or Numbers)
Stops if a file is missing, if a file is older than the CAD code it was made from, or if any bought part has no source (model/sourcing8.py).
Run after export8.py, drawings8.py, public_kit.py, plain_plates.py, panels8.py and dxf_check.py (also with REAR_PLATES=plain):   python study/order_pack8.py [folder]"""
import os, re, sys, csv, glob, json, shutil, subprocess, tempfile
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..'); sys.path.insert(0, os.path.join(ROOT, 'model')); sys.path.insert(0, HERE)
from design_hash import design_hash
REVIEW = sys.argv[1:] == ['--review']
DST = os.path.join(ROOT, 'ORDER', 'reviews', design_hash()) if REVIEW else (sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, 'ORDER'))
CAD = {k: os.path.join(ROOT, 'cad', k) for k in ('dxf', 'step', 'stl', 'pdf', 'flat')}
MAT = {'al6061': 'Aluminium 6061-T6', 'al5052': 'Aluminium 5052-H32', 'st235': 'Mild steel, yield at least 235 MPa (PCBWay: 1018), zinc plated', 'ss304': 'Stainless steel 304', 'pmma': 'Acrylic, clear'}


GENERATED = ('1 PCBWay flat parts', '2 PCBWay bent parts', '3 3D-printed parts',
             '4 OPTION plain rear plates', 'order_list.csv', 'your_kit_shops.csv', 'public_kit_shops.csv', 'tools_and_supplies.csv', 'ORDER SEQUENCE.txt')
PUBLIC_ONLY = ('bay_front_panel_public', 'charge_port_carrier', 'public_button_guard', 'public_pack_tray')          # (10 Dec, made-parts F10) their files go to a 'public kit only' subfolder
PUB_SUB = 'public kit only'
# (integration, 11 Dec; made-parts F10, the folder path) a part cut in a pre-nested panel keeps its STEP, DXF and PDF for its drawing, in this subfolder of '1 PCBWay flat parts':
#   beside the PANEL DXFs they were one upload away from being made twice. The folder's top level now holds only what is uploaded (page/build8.order_files and
#   queue_pcbway_pack read both subfolders)
PANEL_SUB = 'cut in the panels (drawings only)'
# (10 Dec, made-parts F11) what to check on a made part when it arrives, beyond what its drawing data gives (its features, finish, thickness and the drawing's own notes)
MADE_ARRIVAL = {
    'carriage_web': 'the two Ø24.3 bush holes: 24.1 to 24.5 (a bush, Ø24.03-24.04, goes in by hand; LOCTITE 660 fills gaps up to 0.50 mm)',
    'lock_bar': 'the latch key slides along its open slot by hand, no play you can feel, no step',
    'latch_key': 'it slides along the lock bar\'s slot by hand, no play you can feel; its tooth as drawn',
    'cross_plate_long_full': 'the three lie flush when stacked (equal length within 0.1: no step you can feel at either end)',
    'cross_plate_short': 'the four lie flush when stacked (equal length within 0.1: no step you can feel at either end)',
    'hinge_leaf_left': 'a DIN 7991 M8 head sits at or below flush in each countersink', 'hinge_leaf_right': 'a DIN 7991 M8 head sits at or below flush in each countersink',
    # (final fix round, 10 Dec; made-parts new problem) the two grip end plates have the same outline: only the side of their pressed-in nut tells them apart, and a swapped
    #   plate still seats on the grip's keys
    'grip_end_plate_left': 'mark it L as you unpack it: the LEFT plate, its pressed-in nut\'s body on the FRONT face (as its drawing); the right one has it on the BACK',
    'grip_end_plate_right': 'mark it R as you unpack it: the RIGHT plate, its pressed-in nut\'s body on the BACK face (as its drawing); the left one has it on the FRONT',
}


def publish(staged, destination, names=GENERATED):
    import fcntl

    folder_fd = os.open(destination, os.O_RDONLY)
    try:
        fcntl.flock(folder_fd, fcntl.LOCK_EX)
        previous = tempfile.mkdtemp(prefix='.order-previous-', dir=destination)
        saved, installed = [], []
        try:
            for name in names:
                current = os.path.join(destination, name)
                if os.path.lexists(current):
                    os.replace(current, os.path.join(previous, name))
                    saved.append(name)
                os.replace(os.path.join(staged, name), current)
                installed.append(name)
        except BaseException:
            for name in reversed(installed):
                os.replace(os.path.join(destination, name), os.path.join(staged, name))
            for name in reversed(saved):
                os.replace(os.path.join(previous, name), os.path.join(destination, name))
            os.rmdir(previous)
            raise
        else:
            shutil.rmtree(previous)
    finally:
        os.close(folder_fd)


PERSONAL = ('PERSONAL KIT ONLY', 'PERSONAL KIT ONLY')          # the words that open a line of the personal kit only, in any case (sourcing8.YOURS), as work/example_edition.page_data reads them
PERSONAL_PARTS = ('bay_front_panel', 'charge_port_blank')          # the made parts of the personal kit only (the Kit column's 'personal kit only' by name)


def edition_rows(rows, kits):
    """the order list's rows for the example's kits (work/example_edition.kits()): without the personal kit ('mine'), none of its rows, as on the
    example's page (example_edition.page_data): no owned equipment, none of its own made parts (PERSONAL_PARTS) and no line whose What opens with
    PERSONAL. A line kept but bought in the packs of a line left out ('0.00 (bought in line <key>)', sourcing8.lines) stops it: the list would buy
    it nowhere. With the personal kit (so without an edition) the rows as they are. The rows kept are the same lists (build_pack's extra is keyed by them)"""
    if 'mine' in kits: return rows
    personal = lambda r: r[1] == 'Owned equipment' or r[2] in PERSONAL_PARTS or str(r[5]).upper().startswith(PERSONAL)
    gone = {r[2] for r in rows if personal(r)}
    for r in rows:
        into = re.fullmatch(r'0\.00 \(bought in line (.+)\)', str(r[8]))
        if into and into.group(1) in gone and not personal(r):
            raise SystemExit('order_list.csv: line %s is bought in the packs of line %s, which this edition leaves out (the personal kit only): '
                             'the list would buy it nowhere' % (r[2], into.group(1)))
    return [r for r in rows if not personal(r)]


def build_pack(staged, review=False):
    import cad8, sourcing8
    code = max(os.path.getmtime(f) for f in glob.glob(os.path.join(ROOT, 'model', 'cad8*.py')) + [os.path.join(ROOT, 'model', n) for n in ('design8.py', 'sheet8.py')])          # (4 Dec: sheet8 folds the bent parts)
    import cad8_bay
    import cad8_public
    parts = [*cad8.build(), cad8_bay.front_panel(public=True),cad8_bay.charge_carrier(),cad8_public.button_guard_part()]; D = json.load(open(os.path.join(ROOT, 'out', 'drawings8.json'))); rows, missing, old = [], [], []
    import cad8_base
    tabbed = {p.file for p in parts if p.id in {t_['B'] for t_ in cad8_base.TABS}}          # (final fix round, 10 Dec; made-parts) the plates whose tabs go into another part's slots
    extra = {}          # (9 Dec) per order line: what to check on arrival, and when and what its source said (two last columns; 10 Dec: the made parts too)
    from design_hash import design_hash
    d1, d2, d3 = (os.path.join(staged, n) for n in GENERATED[:3])
    for d in (d1, d2, d3): os.makedirs(d)

    from design_hash import design_hash as _dh                                                # (integration, 11 Dec) the panels are read first: their parts' files go to PANEL_SUB
    _pn = os.path.join(ROOT, 'out', 'panels8.json'); _pn = json.load(open(_pn)) if os.path.exists(_pn) else {}
    in_panel = {f for p in _pn.get('panels', {}).values() for f in p['parts']} if _pn.get('ok') and _pn.get('design') == _dh() else set()

    def into(folder, name):                                                                  # (10 Dec, made-parts F10) a public-kit-only part's files in their own subfolder
        sub_ = PUB_SUB if name in PUBLIC_ONLY else PANEL_SUB if name in in_panel else None          # (11 Dec) and a panel part's, in theirs
        if sub_ is None: return folder, ''
        sub = os.path.join(folder, sub_); os.makedirs(sub, exist_ok=True); return sub, sub_ + '/'
    def take(kind, name, folder):
        f = os.path.join(CAD[kind], '%s.%s' % (name, kind))
        if not os.path.exists(f): missing.append('%s.%s' % (name, kind)); return ''
        if os.path.getmtime(f) < code - 1.0: old.append('%s.%s' % (name, kind))
        folder, rel = into(folder, name)
        shutil.copy2(f, folder); return rel + os.path.basename(f)
    def take_flat(name, folder):                                                              # (4 Dec) the flat pattern beside the STEP
        f = os.path.join(CAD['flat'], '%s_flat.dxf' % name)
        if not os.path.exists(f): missing.append('%s_flat.dxf' % name); return ''
        if os.path.getmtime(f) < code - 1.0: old.append('%s_flat.dxf' % name)
        folder, rel = into(folder, name)
        shutil.copy2(f, folder); return rel + os.path.basename(f)
    cf = os.path.join(ROOT, 'out', 'dfm8_confirm.txt')                                         # what PCBWay is asked to confirm (study/dfm8.py)
    if os.path.exists(cf): shutil.copy2(cf, os.path.join(d2, 'PCBWay - please confirm.txt'))
    made = {p.file for p in parts if p.proc in ('LASER', 'LASER+BEND')}
    if made != set(D): raise SystemExit('the drawings do not match the parts: %s' % sorted(made ^ set(D)))
    import queue_pcbway_pack as QP                                                             # (10 Dec, made-parts F8) each made part's text from its drawing, not from the CAD name's prose
    import drawings8 as DR
    for f, d in sorted(D.items()):
        bent = 'BEND' in d['proc']; folder = d2 if bent else d1
        files = [take('step', f, folder), take('pdf', f, folder)] + ([take_flat(f, folder)] if bent else [take('dxf', f, folder)])
        try: frows, finish = QP.drawing_rows(os.path.join(CAD['pdf'], f + '.pdf'))
        except (OSError, subprocess.CalledProcessError): frows, finish = None, ''
        if frows is not None and QP.counts(frows) != {k: v for k, v in d['features'].items() if k in QP.KINDS and v}:
            raise SystemExit('%s.pdf and out/drawings8.json list different features: run study/drawings8.py' % f)
        asks = QP.summarize(frows) if frows is not None else ', '.join('%d %s' % (v, k) for k, v in d['features'].items()) or 'the outline only'
        title = re.split(r'\s*[(:]', d['name'], 1)[0].strip()
        what = '%s: %s, %s. As its drawing %s.pdf asks: %s. Finish: %s' % (title, MAT.get(d['mat'], d['mat']).split(',')[0], 'laser cut and bent' if bent else 'laser cut', f, asks,
                                                                         finish or ('zinc plate, deburr' if d['mat'] == 'st235' else 'deburr all cut edges'))
        rows.append(['PCBWay', 'bent' if bent else 'flat', f, d['qty'], '%s, %g mm' % (MAT.get(d['mat'], d['mat']), d['t']), what, ' + '.join(files), '', 'quote on upload'])
        chk = []                                                                                # (10 Dec, made-parts F11) its arrival checks, from its drawing data
        for k_, n_ in d['features'].items():
            if k_ == 'pem': chk.append('run a screw by hand into its %d pressed-in nut%s, each on the side its drawing shows' % (n_, 's' if n_ > 1 else ''))
            elif k_ == 'thread': chk.append('run a screw by hand through its %d thread%s' % (n_, 's' if n_ > 1 else ''))
            elif k_ == 'countersink': chk.append('a DIN 7991 head of the drawn size sits at or below flush in its %d countersink%s, on the face drawn' % (n_, 's' if n_ > 1 else ''))
        if f in MADE_ARRIVAL: chk.append(MADE_ARRIVAL[f])
        if d['mat'] == 'st235': chk.append('zinc plated all over, the cut edges too')
        if not bent and f in tabbed: chk.append('thickness at most %g mm (its tabs fit their slots)' % (d['t'] + 0.2))          # (until 10 Dec every flat part of 4 mm or more)
        for n_ in DR.NOTES.get(f, []) + (DR.kick_note(f) if f in ('deck_front', 'deck_rear') else []):
            if re.search(r'within|±|equal length|one plane|must still turn|width must stay|straight|no burrs|square to', n_): chk.append('its drawing: ' + n_)
        if any(d['features'].get(k_) for k_ in ('hole', 'thread', 'pem', 'countersink')):          # (until 10 Dec also on parts with no hole: the outline only)
            chk.append('its holes line up with the parts it screws to (hold them together before the build)')
        extra[id(rows[-1])] = ['; '.join(chk), 'drawing %s.pdf, design %s' % (f, design_hash()[:12])]
    from design_hash import design_hash                                                       # (6 Dec) the small flat parts of one material and thickness: ONE pre-nested DXF each (study/panels8.py)
    pn = os.path.join(ROOT, 'out', 'panels8.json'); pn = json.load(open(pn)) if os.path.exists(pn) else {}
    if not pn.get('ok') or pn.get('design') != design_hash(): raise SystemExit('run study/panels8.py first: the panels have not passed on this design')
    inp = {f: k for k, p in pn['panels'].items() for f in p['parts']}
    for r in rows:          # (10 Dec, made-parts F10) a part cut in a panel is ordered in the panel's line: its own line orders 0
        if r[2] in inp: r[1], r[8], r[3] = 'flat, cut in %s' % inp[r[2]], 'cut in %s (%d in the panel): order 0 here; its files, in the subfolder "%s", are for its drawing' % (inp[r[2]], r[3], PANEL_SUB), 0
    for k, p in sorted(pn['panels'].items()):
        fs = []
        for q in p['files']:
            src = os.path.join(ROOT, 'cad', 'panels', q)
            if not os.path.exists(src): missing.append(q); continue
            if os.path.getmtime(src) < max(os.path.getmtime(os.path.join(CAD['dxf'], f + '.dxf')) for f in p['parts']) - 1.0: old.append(q)
            shutil.copy2(src, d1); fs.append(q)
        rows.append(['PCBWay', 'flat, pre-nested panel', k, 1, '%s, %g mm' % (MAT.get(p['material'], p['material']), p['t']),
                     'ONE 2D file holding %d parts: %s; %g mm apart, no tabs, no frame, no shared cut lines (PCBWay permits pre-nested DXFs of one material and thickness). '
                     'Upload the DXF, attach the parts\' PDF drawings; the SVG shows which outline is which part. 1 per board' % (p['pieces'], ', '.join('%s x %d' % kv for kv in p['parts'].items()), p['gap_mm']),
                     ' + '.join(fs), '', 'est. %.2f (USD %.2f: PCBWay\'s 5 Dec pre-quote logic for one piece of this volume; up to USD %.2f if priced piece by piece; USD %.2f as single files); quote on upload'
                     % (p['usd_est'] * pn['eur_per_usd'], p['usd_est'], p['usd_high'], p['usd_now'])])
        extra[id(rows[-1])] = ['every part cut in it arrives loose: check each on its own line (%s)' % ', '.join(sorted(p['parts'])), 'panel %s, design %s' % (k, design_hash()[:12])]
    for f in sorted({p.file for p in parts if p.proc == 'PRINT'}):
        q = [p for p in parts if p.proc == 'PRINT' and p.file == f]
        # (integration, 10 Dec; order review made-parts:F7) every print as its drawing states it: PCBWay, HP Multi Jet Fusion PA12, printed solid (the radio window is a wall of the
        #   sealed box); until 10 Dec 'PCBWay or your printer' and 'SLS or MJF'
        rows.append(['PCBWay', '3D print', f, len(q), 'PA12, HP MJF (as its drawing)', q[0].name, ' + '.join((take('stl', f, d3), take('pdf', f, d3))), '', 'quote on upload'])
        extra[id(rows[-1])] = ['HP MJF PA12 as ordered (grey, fully fused: no layer that crumbles), not warped (it lies flat where it is flat); its sizes as its drawing within PCBWay\'s MJF tolerance (±0.25 mm under 100 mm, ±0.25 % above); '          # (10 Dec, made-parts F11)
                               'what fits it (a bar, a screw, the spring, the grip\'s keys) goes in by hand' + ''.join('; its drawing: ' + n_ for n_ in DR.NOTES.get(f, [])), 'drawing %s.pdf' % f]
    pub = os.path.join(ROOT, 'out', 'public_kit.json'); pub = json.load(open(pub)) if os.path.exists(pub) else {}
    if not pub.get('ok'): raise SystemExit('run study/public_kit.py first: its check has not passed')
    for f, q, what in (('public_pack_tray', 1, 'PUBLIC KIT ONLY: tray for the four packs and the controller'),):
        rows.append(['PCBWay', '3D print, public kit', f, q, 'PA12, HP MJF (as its drawing)', what, ' + '.join((take('stl', f, d3), take('pdf', f, d3))), '', 'quote on upload'])          # (10 Dec: as its drawing now states, like the personal kit's prints)
    BUY = sourcing8.lines(parts)
    for x in BUY:
        c_ = x.get('conditional')          # (final fix round, D7) a CONDITIONAL line: quantity 0, what it costs if it is bought
        rows.append([x['shops'][0][0], x['group'], x['key'], x['qty'], '', x['what'] + (' (%s)' % x['note'] if x['note'] else ''), x['pick'], ' | '.join('%s %s' % s for s in x['shops'] if s[1]),
                     ('0.00 (bought in line %s)' % x['merged_into']) if x.get('merged_into') else
                     ('0.00 now; %.2f if bought (%d pieces, %s, with VAT)' % (c_['cost'], c_['qty'], x['how'])) if c_ else
                     '%.2f (%s%s%s)' % (x['cost'], x['how'], ', 19 % VAT added' if x.get('vat_added') else ', with VAT', '; %d packs of %d' % (-(-x['qty'] // x['pack']), x['pack']) if x['pack'] > 1 else '')])
        extra[id(rows[-1])] = [x.get('arrival', ''), ('read %s; stock: %s' % (x['checked'], x.get('stock') or '?')) if x.get('checked') else '']
    # (10 Dec, hardware F16) every part of the personal kit the board reuses (cad8: proc REUSE) and the charger, each with what to check before you start
    import design8
    reuse = {}
    for p in parts:
        if p.proc == 'REUSE': reuse.setdefault(str(p.bom), []).append(p.id)
    for bom in sorted(reuse, key=lambda b: list(sourcing8.OWNED).index(b) if b in sourcing8.OWNED else 99) + ['charger']:
        item, check = sourcing8.OWNED.get(bom, ('Your ' + bom, ''))
        rows.append(['Owner', 'Owned equipment', 'personal:' + bom, 0, '', sourcing8.YOURS + ' · ' + item.format(**design8.PARTS) + (' (in the CAD: %s)' % ', '.join(sorted(reuse[bom])) if bom in reuse else ''),
                     'Reuse it: purchase quantity zero.', '', '0.00 (owned)'])
        extra[id(rows[-1])] = [check.format(**design8.PARTS), '']
    PUBL = sourcing8.public_lines()
    for x in PUBL:          # (10 Dec) priced like the other lines: with VAT (19 % added where a page shows it without), what to check on arrival, when the source was read
        rows.append([x['shops'][0][0], 'public kit', x['key'], x['qty'], '', x['what'] + (' (%s)' % x['note'] if x['note'] else ''), x['pick'], ' | '.join('%s %s' % s for s in x['shops'] if s[1]),
                     '%.2f (%s%s%s)' % (x['cost'], x['how'], ', 19 % VAT added' if x.get('vat_added') else ', with VAT', '; %d packs of %d' % (-(-x['qty'] // x['pack']), x['pack']) if x['pack'] > 1 else '')])
        extra[id(rows[-1])] = [x.get('arrival', ''), ('read %s; stock: %s' % (x['checked'], x.get('stock') or '?')) if x.get('checked') else '']
    from design_hash import design_hash
    pl = os.path.join(ROOT, 'out', 'plain_plates.json'); pl = json.load(open(pl)) if os.path.exists(pl) else {}
    if (not pl.get('ok') and not review) or pl.get('design') != design_hash(): raise SystemExit('run study/plain_plates.py first: its checks have not passed on this design')
    plain_dir = os.path.join(ROOT, 'cad', 'plain')
    for key in ('', '_plain'):
        result_path = os.path.join(ROOT, 'out', 'dxf_check%s.json' % key)
        result = json.load(open(result_path)) if os.path.exists(result_path) else {}
        suffix = ' with REAR_PLATES=plain' if key else ''
        expected = set(pl['plates']) if key else {name for name, part in D.items() if part['proc'] == 'LASER'}
        if result.get('design') != design_hash() or result.get('bad') != 0 or set(result.get('parts', {})) != expected:
            raise SystemExit('run study/dxf_check.py%s first: the cutting files have not passed it' % suffix)
        files = [os.path.join(plain_dir if key else CAD[ext], f'{name}.{ext}')
                 for name in expected for ext in ('dxf', 'step', 'pdf')]
        if any(not os.path.exists(path) or os.path.getmtime(path) > os.path.getmtime(result_path) for path in files):
            raise SystemExit('run study/dxf_check.py%s again: a checked DXF, STEP or PDF changed' % suffix)
    d4 = os.path.join(staged, GENERATED[3]); os.makedirs(d4)
    for f, d in sorted(pl['plates'].items()):
        fs = [os.path.join(ROOT, 'cad', 'plain', '%s.%s' % (f, k)) for k in ('step', 'pdf', 'dxf')]
        for q in fs:
            if not os.path.exists(q): missing.append(os.path.basename(q)); continue
            if os.path.getmtime(q) < code - 1.0: old.append(os.path.basename(q))
            shutil.copy2(q, d4)
        rows.append(['PCBWay', 'OPTION, flat', f, 0, '%s, %g mm' % (MAT.get(d['mat'], d['mat']), d['t']), ('ONLY with the plain rear plates: order %d of these and only 1 %s (the one over the belt) instead of 4' % (d['qty'], d['instead_of'])) if f.startswith('cross_plate') else 'ONLY if you want no feet and no frame: order %d INSTEAD of %s. Change both plates, never order both pairs' % (d['qty'], d['instead_of']),
                     ' + '.join(os.path.basename(q) for q in fs), '', 'quote on upload'])
        extra[id(rows[-1])] = ['only if you order this option: check it as the standard part it replaces (%s), against its own drawing %s.pdf' % (d['instead_of'], f), '']
    if missing or old:
        raise SystemExit('run model/export8.py, study/drawings8.py and study/public_kit.py first (they write the files). Missing: %s. Older than the CAD code: %s' % (missing[:6] or 'none', old[:6] or 'none'))
    sys.path.insert(0, os.path.join(ROOT, 'work')); import example_edition
    rows = edition_rows(rows, example_edition.kits())
    with open(os.path.join(staged, GENERATED[4]), 'w', newline='', encoding='utf-8-sig') as fh:
        # (6 Dec) the last column says which kit needs the line: a public kit is ordered without the 'personal kit only' lines (sourcing8.lines: every part they buy is one its CAD takes out)
        def kit(row):
            if row[2] in ('bay_front_panel_public','charge_port_carrier','public_button_guard') or 'public kit' in row[1]:return 'public kit only'
            if row[2] in PERSONAL_PARTS or str(row[5]).startswith(sourcing8.YOURS):return 'personal kit only'
            return 'both kits'
        w = csv.writer(fh); w.writerow(['Shop', 'Kind', 'Part', 'Quantity', 'Material', 'What', 'Files / how to choose it', 'Links', 'Price in EUR (how known)', 'Kit', 'On arrival (measure / test)', 'Source read'])
        w.writerows(r + [kit(r)] + extra.get(id(r), ['', '']) for r in rows)
    # (9 Dec) the kit's order shop by shop: goods with VAT, shipping and fees to Germany read on each shop's page that day, the lead time
    with open(os.path.join(staged, 'your_kit_shops.csv'), 'w', newline='', encoding='utf-8-sig') as fh:
        w = csv.writer(fh); w.writerow(['Shop', 'Goods EUR (with VAT)', 'Shipping EUR', 'Fees EUR', 'Delivered EUR', 'Figures', 'Lead time', 'Fees: what', 'Delivery terms (read 9 and 10 Dec 2026)', 'Lines'])
        dl = sourcing8.deliveries(BUY)
        for o in dl:
            w.writerow([o['shop'], '%.2f' % o['goods'], '%.2f' % o['shipping'], '%.2f' % o['fees'], '%.2f' % o['total'], 'read' if o['known'] else 'ESTIMATE (see terms)', o['lead'], o['fees_what'], o['note'], ' '.join(o['lines'])])
        w.writerow(['ALL BOUGHT PARTS', '%.2f' % sum(o['goods'] for o in dl), '%.2f' % sum(o['shipping'] for o in dl), '%.2f' % sum(o['fees'] for o in dl), '%.2f' % sum(o['total'] for o in dl), '', '', '',
                    'PCBWay (cut, bent and printed parts) is quoted on upload through the approvals queue: not in this sum', ''])
        cond_ = [x for x in BUY if x.get('conditional') and x.get('kit') in ('both', 'yours')]          # (final fix round, D7) what a 'no' from PCBWay adds
        if cond_:
            add_ = round(sum(x['conditional']['cost'] for x in cond_), 2)
            w.writerow(['IF PCBWAY SAYS NO TO THE CROWN\'S M5 THREADS', '%.2f' % add_, '0.00', '0.00', '%.2f' % add_, 'read', '', '',
                        '%s: lines %s (their shops are in this order already: no extra shipping or customs line)' % (cond_[0]['conditional']['when'].split(' (')[0], ' '.join(x['key'] for x in cond_)),
                        ' '.join(x['key'] for x in cond_)])
    # (10 Dec, order review) ONE tools and supplies list for building the kit (sourcing8.TOOLS), checked against the order lines, the torques and the guide's own tool checks
    plan_ = None
    try:
        with open(os.path.join(ROOT, 'cad', 'cache', 'assembly-plan.json')) as stream: plan_ = json.load(stream)['plan']
    except (OSError, ValueError, KeyError): pass
    import screws8
    torques = {s.torque for s in screws8.SCREWS}
    if plan_:
        for v_, chapters in plan_.get('variants', {}).items():
            if v_.startswith('mine'):
                for c in chapters:
                    for t_ in [c.get('detail') if isinstance(c.get('detail'), str) else ''] + [o.get('text', '') for o in c['ops']]:
                        torques |= {float(m.group(1).replace(',', '.')) for m in re.finditer(r'(\d+(?:[.,]\d+)?)\s*N\s*·?\s*m', t_ or '')}
    TCHECK = sourcing8.tool_check(BUY, plan_, torques, parts)
    with open(os.path.join(staged, 'tools_and_supplies.csv'), 'w', newline='', encoding='utf-8-sig') as fh:
        w = csv.writer(fh); w.writerow(['Kind', 'Item', 'Maker and part', 'Used for', 'Owned or to buy', 'Shop', 'Link', 'Price EUR (with VAT)', 'Source read'])
        line_of = {x['key']: x for x in BUY}
        for t in sourcing8.TOOLS:
            if t.get('line'):
                ls = [line_of[k] for k in t['line'] if k in line_of]
                w.writerow([t['kind'], t['item'], '; '.join(x['shops'][0][0] for x in ls), t['use'], 'in the order: line ' + ', '.join(x['key'] for x in ls), '', ' | '.join(x['shops'][0][1] for x in ls), 'in the order list', ''])
            else:
                w.writerow([t['kind'], t['item'], t.get('mpn', ''), t['use'], t.get('have', 'to buy unless you have one'), t.get('shop', ''), t.get('url', ''), '%.2f' % t['price'] if t.get('price') else '',
                            ('read %s; %s' % (t.get('read', '10 Dec 2026'), t['stock'])) if t.get('url') else ''])
        buy_ = [t for t in sourcing8.TOOLS if t.get('price') and t.get('have', 'to buy unless you have one') == 'to buy unless you have one']
        w.writerow(['', 'IF YOU OWN NONE OF THEM', '', 'tools and supplies to buy unless you have them: not in the kit\'s totals (tools are kept); shipping: reichelt from EUR 5.95, RS (de.rs-online.com) free from EUR 100 (below that: its checkout), Galaxus free from EUR 30, Hornbach in its parcel for line sealP',
                    '', '', '', '%.2f' % sum(t['price'] for t in buy_), ''])
        w.writerow([])
        w.writerow(['CHECK', 'what the order and the guide need', '', '', '', '', '', '', ''])
        for ok, text in TCHECK: w.writerow(['', 'ok' if ok else 'OPEN', '', text, '', '', '', '', ''])
    # (10 Dec, fasteners F13) PCBWay answers its questions (out/dfm8_confirm.txt) before production: the screws are ordered after its answers, so a 'no' needs no second order
    # (integration, 10 Dec) the questions by their numbers in out/dfm8_confirm.txt, found by part, tag and words: the CAD lane's removal of the fuse-shelf question renumbered them
    qs_ = sourcing8.pcbway_questions()          # (final fix round) one reading of out/dfm8_confirm.txt for the order list's conditional lines and this sequence
    num_ = lambda *words: [n for n, t in qs_ if all(w in t for w in words)]
    q_mp, q_bg, q_cr = num_('left_plate', 'motor plate'), num_('left_plate', 'belt guard'), sourcing8.crown_questions(qs_)
    rest = [n for n, _ in qs_ if n not in q_mp + q_bg + q_cr]
    nn_ = lambda ns: ' or '.join(str(n) for n in ns) if ns else '(none: check the file)'
    # (final fix round, 10 Dec; D8) the customs declaration of the PCBWay parcel: finished custom-made parts by material, three lines (not one per part, not 'aluminium sheet')
    HS = (('7616.99', 'other articles of aluminium', r'^Aluminium', 'laser-cut and bent aluminium parts (6061-T6 and 5052-H32)'),
          ('7326.90', 'other articles of iron or steel', r'steel', 'zinc-plated steel parts'),
          ('3926.90', 'other articles of plastics', r'^PA12|^Acrylic', 'PA12 printed parts (HP Multi Jet Fusion)'))
    decl = {h[0]: [0, 0] for h in HS}
    for r in rows:
        if not str(r[0]).startswith('PCBWay') or kit(r) == 'public kit only' or not r[3]: continue
        h = next((h for h in HS if re.search(h[2], str(r[4]), re.I)), None)
        if h is None: raise SystemExit('PCBWay part %s (%s) fits none of the three customs lines (aluminium 7616, steel 7326, plastics 3926): give it its line' % (r[2], r[4]))
        decl[h[0]][0] += pn['panels'][r[2]]['pieces'] if r[1] == 'flat, pre-nested panel' else r[3]; decl[h[0]][1] += 1
    kinds_ = sum(v[1] for v in decl.values()) + sum(len(p_['parts']) - 1 for p_ in pn['panels'].values())          # the kinds of part (a panel holds several)
    # (11 Dec; D8's new problem: the cost estimate charged 2.7 % on the whole parcel, the steel line's rate, while about 90 % of its value is the aluminium line) the three
    #   lines' third-country duties from China, read live on TARIC (ec.europa.eu/taxation_customs/dds2/taric, reference date 11-12-2026, last update 10-12-2026, area China):
    #   7616 99 90 99 6.00 %, 7326 90 98 90 2.70 %, 3926 90 97 90 6.50 %; none of the three carries an anti-dumping measure from China. The value split by line: the last stored
    #   PCBWay pre-quote (out/quotes/quotes.csv, 5 Dec: the metal parts only; the prints were never pre-quoted)
    DUTY_ = {'7616.99': (6.0, '7616 99 90'), '7326.90': (2.7, '7326 90 98'), '3926.90': (6.5, '3926 90 97')}
    split_ = {'7616.99': 0.0, '7326.90': 0.0}
    qf_ = os.path.join(ROOT, 'out', 'quotes', 'quotes.csv')
    if os.path.exists(qf_):
        for q_ in csv.DictReader(open(qf_, encoding='utf-8-sig')):
            if q_.get('Supplier') != 'PCBWay' or not (q_.get('Line_EUR') or '').strip(): continue
            dr_ = (q_.get('Drawn') or '').lower()
            k_ = '7616.99' if dr_.startswith('alu') else '7326.90' if 'steel' in dr_ else None
            if k_: split_[k_] += float(q_['Line_EUR'])
    metal_ = sum(split_.values())
    rate_ = sum(DUTY_[k][0] * v for k, v in split_.items()) / metal_ if metal_ else None
    duty_words_ = ('The third-country duties from China (TARIC, read 11 Dec 2026; no anti-dumping measure on these three codes from China): aluminium line %s %.1f %%, steel line %s %.1f %%, '
                   'plastics line %s %.1f %%. ' % (DUTY_['7616.99'][1], DUTY_['7616.99'][0], DUTY_['7326.90'][1], DUTY_['7326.90'][0], DUTY_['3926.90'][1], DUTY_['3926.90'][0])
                   + ('By the last PCBWay pre-quote (out/quotes/quotes.csv, 5 Dec: aluminium EUR %.2f of EUR %.2f of metal parts, %.0f %%; the prints were not pre-quoted, their line pays %.1f %%) '
                      'the parcel pays about %.1f %% duty on its customs value, not the 2.7 %% the cost estimate charged until 11 Dec: about EUR %.1f more per EUR 100, and import VAT on that. '
                      % (split_['7616.99'], metal_, 100.0 * split_['7616.99'] / metal_, DUTY_['3926.90'][0], rate_, rate_ - 2.7) if rate_ else '')
                   + 'The aluminium line is a CBAM good: an import under CBAM\'s yearly mass threshold is exempt (Regulation (EU) 2023/956, Article 2a; TARIC note CD01023) and its declaration '
                   'says so. TARIC also lists a Union handling fee of EUR 2.00 per item for goods sold at a distance (since 1 Nov 2026).')
    paste_ = ('Customs: please declare the goods as finished custom-made parts by material, on three lines of the commercial invoice: '
              + '; '.join('(%d) HS %s %s: %d %s' % (i + 1, h[0], h[1], decl[h[0]][0], h[3]) for i, h in enumerate(HS) if decl[h[0]][0])
              + '. Not as aluminium sheet or plate (HS 7606). Please send the commercial invoice electronically with the FedEx shipment (paperless trade documents), no paper copy needed.')
    # (final fix round, 10 Dec; D7) the crown's M5 fallback: its conditional lines and their room, read from out/crown_nuts_room.json (crown_nuts_room.py, in the check round)
    cond_ = [x for x in BUY if x.get('conditional')]
    cr_ = os.path.join(ROOT, 'out', 'crown_nuts_room.json'); cr_ = json.load(open(cr_)) if os.path.exists(cr_) else {}
    room_ = ''
    if cr_.get('ok') and cr_.get('riding') and cr_.get('motions'):
        g0 = lambda g: g[0]
        leg_ = min((g for g in cr_['riding'] if g[1].startswith('leg')), key=g0, default=None); nut_ = min((g for g in cr_['riding'] if g[1].startswith('fnut')), key=g0, default=None); mo_ = min(cr_['motions'], key=g0)
        room_ = ('The nuts\' room, measured on the CAD by study/crown_nuts_room.py (the drawn crown is the threaded one, so they are not drawn): each washer %.1f mm from a fork leg, which turns '
                 'with the crown%s, and at least %.1f mm from every part that does not turn with it through the %d poses collide8 checks (steering lock to lock, the wheel shift, the fold; '
                 'closest: %s of the %s half, %s); ' % (leg_[0] if leg_ else float('nan'), (', each screw tip %.1f mm from the legs\' M8 nuts' % nut_[0]) if nut_ else '', mo_[0], cr_.get('poses', 0),
                                                         mo_[1], mo_[2], {'fold': 'folding', 'folded': 'folded'}.get(mo_[3], mo_[3])))
    with open(os.path.join(staged, 'ORDER SEQUENCE.txt'), 'w') as stream:
        stream.write('ORDER SEQUENCE, design %s\n\n' % design_hash()
            + '1. PCBWay first (its pre-quote goes through the approvals queue). Its engineers answer the %d places in "2 PCBWay bent parts/PCBWay - please confirm.txt" before production, ' % len(qs_)
            + 'usually within 1 to 2 working days.\n'
            + '   Order from that quote. By hand, upload only the files at the top of "1 PCBWay flat parts" (its %d PANEL DXFs and the parts cut alone) and of "2 PCBWay bent parts", '
              'never their subfolders: "%s" keeps the STEP, DXF and PDF of each of the %d parts cut in the panels, for their drawings (uploaded, they would be made twice), '
              'and "%s" the public kit\'s parts.\n' % (len(pn['panels']), PANEL_SUB, sum(len(p_['parts']) for p_ in pn['panels'].values()), PUB_SUB)
            + '   Customs: PCBWay ships the parts in one FedEx parcel; duty, import VAT and FedEx\'s clearance fee (EUR 15 or 2.5 % of the duty and VAT) are paid on delivery. When you pay, '
              'ask in the order\'s remark for this declaration (the quote\'s remark asks for it too):\n'
            + '   "%s"\n' % paste_
            + '   Why: FedEx charges EUR 8 for every declaration line from the 6th ("Zusaetzliche Zollantragspositionen: 8,00 EUR pro zusaetzlicher Zeile ab der 6. Zeile", '
              'fedex.com/de-de/ancillary-clearance-service.html, read 10 Dec 2026), so a line per part (%d kinds) would add about EUR %d; aluminium declared as sheet or plate (HS 7606) '
              'can draw the EU anti-dumping duty on aluminium flat-rolled products from China (Implementing Regulation (EU) 2021/1784; TARIC, read 10 Dec 2026). %s\n' % (kinds_, max(0, kinds_ - 5) * 8, duty_words_)
            + '2. Then the bought parts (order_list.csv, shop by shop in your_kit_shops.csv): PCBWay\'s production takes longer than any of their deliveries, so nothing waits. '
              'If PCBWay answered no to\n'
            + '   - question %s (left plate, the motor plate\'s front M6 thread 9 mm from the edge: it cuts the 5.0 mm pilot hole only): buy the M6 hand taps and tap wrench ' % nn_(q_mp)
            + '(tools_and_supplies.csv) and tap that hole by hand;\n'
            + '   - question %s (left plate, the belt guard\'s front M6: a plain 6.6 hole and a nut outside): nothing to buy: the spare M6 x 25 button head of line bhcs M6x25 ' % nn_(q_bg)
            + 'and a flange nut from the pack of line fnut M6;\n'
            + '   - question %s (the crown\'s six M5 threads: plain 5.5 holes and nuts under the crown): buy the CONDITIONAL lines of order_list.csv, %s (6 x M5 x 30 socket cap screws DIN 912 class 12.9, ' % (nn_(q_cr), ', '.join(x['key'] for x in cond_))
            + '6 x M5 washers ISO 7089 300 HV, 6 x M5 hex nuts DIN 934 class 10: EUR %.2f more, in the JLCMC and Wegertseder orders already there; your_kit_shops.csv\'s last row), ' % sum(x['conditional']['cost'] for x in cond_)
            + 'and the M5 x 20 screws of line shcs M5x20 are then not used there; medium thread locker on the nuts, the same 7 N m. Checked on paper (10 Dec): '
            + 'screws8\'s model of that stack clamps 4.8 to 10.2 kN (the threads: 4.6 to 10.2), 77 % of the screw\'s yield, the nut 69 % of its proof load (rules_check rule 6), '
            + '5.9 mm of thread past each nut. ' + room_ + 'hold each nut with an 8 mm spanner from the side away from the leg;\n'
            + '   - question %s: nothing to buy (PCBWay changes its own process: each answer\'s "If not" says how).\n' % ', '.join(str(n) for n in rest)
            + '3. The tools and supplies you do not have (tools_and_supplies.csv), early: the first chapters use the torque wrenches and the thread locker.\n')
    # (10 Dec) the public kit's order shop by shop, the same way: the lines both kits need and the public kit's own (read 10 Dec 2026; 'ESTIMATE' where a page did not show it)
    with open(os.path.join(staged, 'public_kit_shops.csv'), 'w', newline='', encoding='utf-8-sig') as fh:
        w = csv.writer(fh); w.writerow(['Shop', 'Goods EUR (with VAT)', 'Shipping EUR', 'Fees EUR', 'Delivered EUR', 'Figures', 'Lead time', 'Fees: what', 'Delivery terms', 'Lines'])
        dl = sourcing8.deliveries(BUY + PUBL, kits=('both', 'public'))
        for o in dl:
            w.writerow([o['shop'], '%.2f' % o['goods'], '%.2f' % o['shipping'], '%.2f' % o['fees'], '%.2f' % o['total'], 'read' if o['known'] else 'ESTIMATE (see terms)', o['lead'], o['fees_what'], o['note'], ' '.join(o['lines'])])
        w.writerow(['ALL BOUGHT PARTS', '%.2f' % sum(o['goods'] for o in dl), '%.2f' % sum(o['shipping'] for o in dl), '%.2f' % sum(o['fees'] for o in dl), '%.2f' % sum(o['total'] for o in dl), '', '', '',
                    'PCBWay (cut, bent and printed parts) is quoted on upload through the approvals queue: not in this sum', ''])
    if review:
        reasons = [f'{part}: {failure}' for part, result in json.load(open(os.path.join(ROOT,'out','dfm8.json')))['parts'].items() for failure in result['fails']]
        reasons.extend(pl['hand']['bad'])
        import rules_check as RC          # (9 Dec) the reviewed joint exceptions still waiting for the owner's sign-off (study/joint_approved.json)
        reasons.extend("AWAITING THE OWNER'S APPROVAL: %s: %s" % (k, e['why']) for k, e in RC.JOINT_EXCEPTIONS.items() if k not in RC.JOINT_APPROVED)
        cable_report=json.load(open(os.path.join(ROOT,'out','cables8.json')))
        if cable_report.get('design') != design_hash():
            raise SystemExit('Run the cable checks for the review revision.')
        panel_findings=json.load(open(os.path.join(ROOT,'out','dfm8.json')))['parts'].get('bay_front_panel_public',{}).get('fails',[])
        evidence=dict(design=design_hash(),panelFindings=panel_findings,handFindings=pl['hand']['bad'],
                      harnessCrossings=len(cable_report['kits'].get('public_crossings',[])),cableProblems=cable_report['problems'],
                      plugApproach=pub.get('plug_approach_mm',{}))
        with open(os.path.join(staged,'review_evidence.json'),'w') as stream:
            json.dump(evidence,stream,indent=2)
        with open(os.path.join(staged,'ENGINEERING_REVIEW.txt'),'w') as stream:
            stream.write('ENGINEERING REVIEW ONLY — HOLD FOR FABRICATION AND PURCHASE\nRevision '+design_hash()+'\n\n')
            stream.write('Select the panel and supplies listed for the intended kit in order_list.csv.\n')
            stream.write('Keep the personal battery and 42 V charger. The public charger, mating lead and local C13 mains cord are separate purchases.\n')
            stream.write('Open DFM and hand-calculation checks\n'+'\n'.join(reasons)+'\n')
            if evidence['plugApproach']:
                stream.write('Straight plug sweep, nominal clearance in mm: '+', '.join(f'{key} {gap:g}' for key,gap in evidence['plugApproach'].items())+'\n')
            stream.write(f"Remaining nominal harness crossings: {evidence['harnessCrossings']}. Verify routing, insulation and retention physically.\n")
            opens = [text for ok, text in TCHECK if not ok]          # (10 Dec) the tools list against the order and the guide
            stream.write('Tools and supplies (tools_and_supplies.csv): %d checks, %d open%s\n' % (len(TCHECK), len(opens), ''.join('\n  OPEN: ' + t for t in opens)))
            stream.write('Order sequence (ORDER SEQUENCE.txt): PCBWay first; the screws after its answers to the places it is asked to confirm (out/dfm8_confirm.txt).\n')
            stream.write('PCBWay customs: declared as finished custom-made parts by material on three lines (HS 7616.99 aluminium, 7326.90 steel, 3926.90 plastics), the invoice sent electronically (ORDER SEQUENCE.txt; the quote\'s remark).\n')
            cond_r = [x for x in BUY if x.get('conditional')]
            if cond_r:
                stream.write('Conditional lines (quantity 0, in no total): %s: EUR %.2f more if PCBWay answers no to its question on the crown\'s six M5 threads.\n'
                             % (', '.join(x['key'] for x in cond_r), sum(x['conditional']['cost'] for x in cond_r)))
            stream.write('DigiKey Marketplace (OptiFuse) ships both in-line fuse holders: your_kit_shops.csv counts its EUR 64.97 flat fee once; a second fee would add EUR 77.31 (the cart shows it).\n')
            stream.write('Additional physical, assembly and supplier evidence remains in the project Activity overview.\n')
    counts = tuple(len(os.listdir(folder)) for folder in (d1, d2, d3, d4))
    return (*counts, len(rows))


def rules_only_signed_off(out, revision):
    """(9 Dec) True when the check round of this very revision failed in rules_check.py alone and rules_check.py, run again now, passes: its only failures were
    reviewed joint exceptions awaiting the owner (rules_check.JOINT_EXCEPTIONS) and the owner has since signed them off in study/joint_approved.json (outside the design's fingerprint)"""
    try:
        with open(os.path.join(out, 'checked_fails.json')) as stream:
            fails = json.load(stream)
        with open(os.path.join(out, 'rules.json')) as stream:
            rules = json.load(stream)
    except (OSError, ValueError):
        return False
    if fails.get('design') != revision or fails.get('failed') != ['rules_check.py'] or not rules.get('joints_awaiting'):
        return False
    import subprocess
    ok = subprocess.run([sys.executable, os.path.join(HERE, 'rules_check.py')], cwd=HERE, capture_output=True, text=True).returncode == 0
    with open(os.path.join(out, 'rules.json')) as stream:
        print('rules_check.py again: %s; joint exceptions signed off by the owner: %s' % ('passes' if ok else 'still fails', json.load(stream).get('joints_approved')))
    return ok


def release_findings(out, revision):
    """Read the checks for the exact geometry being offered for fabrication."""
    findings = []
    for filename in ('checked.json', 'cables8.json'):
        path = os.path.join(out, filename)
        try:
            with open(path) as stream:
                report = json.load(stream)
        except (OSError, ValueError):
            report = {}
        if report.get('design') != revision:
            findings.append(f'{filename} needs a result for CAD {revision}')
        elif filename == 'checked.json':
            if report.get('failed') != 0 and not rules_only_signed_off(out, revision):
                findings.append(f"the full design check has {report.get('failed', 'unreported')} failed checkers")
        else:
            if report.get('ok') is not True:
                findings.append(f"the harness clearance check is open ({len(report.get('problems', []))} findings)")
            crossings = report.get('kits', {}).get('public_crossings')
            if not isinstance(crossings, list):
                findings.append('the public harness crossing results are missing')
            elif crossings:
                findings.append(f'{len(crossings)} modeled public wire crossings still require a resolved route')
    # The geometry/harness check cannot see operation holds or a superseded part drawing.
    try:
        with open(os.path.join(HERE, 'drawing_holds.json')) as stream:
            drawings = json.load(stream)
        held_parts = sorted(drawings.get(revision, {}))
    except (OSError, ValueError, TypeError, AttributeError):
        findings.append('the revision-specific drawing holds could not be read')
    else:
        if held_parts:
            findings.append('fabrication drawings on hold: ' + ', '.join(held_parts))

    # These are observed board failures outside the CAD collision and drawing checks.
    try:
        with open(os.path.join(HERE, 'mechanical_holds.json')) as stream:
            for record in json.load(stream):
                if revision in record['designs']:
                    findings.extend(record['findings'])
    except (OSError, ValueError, KeyError, TypeError):
        findings.append('the revision-specific mechanical release findings could not be read')

    # (10 Dec) The stress runs: the gate read the checks, the harness, the holds and the guides but never the stress status, so a design whose
    # runs were pending (other bodies, other torques) could be released. The review page decides it (build8: every check passed and both
    # halves' runs, standard and plain rear plates, are of exactly this geometry and these torques, with every case passed).
    try:
        import re
        with open(os.path.join(out, '..', 'FOLDING_BOARD_V9_FINAL.html'), encoding='utf-8') as stream:
            html = stream.read()
        review = json.JSONDecoder().raw_decode(html[re.search(r'window\.BOARD\s*=\s*(?=\{)', html).end():])[0]['review']
        if review.get('design') != revision:
            findings.append(f'rebuild the review page for CAD {revision} (it decides the stress status)')
        elif not (review.get('status') or {}).get('ok'):
            findings.append('the review page is NOT CLEARED: ' + str((review.get('status') or {}).get('text', 'no status')))
        elif not (review.get('status') or {}).get('plain'):
            findings.append("the plain rear plates' stress run does not count for this design yet")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        findings.append(f'rebuild the review page for CAD {revision} (it decides the stress status)')

    plan_file = os.path.join(out, '..', 'cad', 'cache', 'assembly-plan.json')
    try:
        with open(plan_file) as stream:
            plan = json.load(stream)['plan']
        variants = plan['variants']
        if plan['design'] != revision or set(variants) != {
                'mine-frame', 'mine-plain', 'public-frame', 'public-plain'}:
            raise ValueError('incomplete or stale assembly review')
        for variant, chapters in sorted(variants.items()):
            ops = [op for chapter in chapters for op in chapter['ops']]
            if not ops or any('ids' not in op or 'mode' not in op for op in ops):
                raise ValueError('incomplete assembly operations')
            holds = sum(bool(op.get('obstruction') or op.get('accessHold')) for op in ops)
            if holds:
                findings.append(f'{variant} has {holds} unresolved assembly operations')
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        findings.append(f'rebuild the four assembly guides for CAD {revision}')
    return findings


HOLD_NOTE = 'ON_HOLD.txt'


def hold(findings, revision):
    """(10 Dec) A refused release leaves this note beside the files of the last release (built before the hold), so nobody orders from them
    while the gate holds; the next passing release removes it."""
    os.makedirs(DST, exist_ok=True)
    with open(os.path.join(DST, HOLD_NOTE), 'w') as stream:
        stream.write('DO NOT ORDER FROM THIS FOLDER: the fabrication package for CAD %s is on hold.\n\n' % revision
                     + ''.join('- %s\n' % finding for finding in findings)
                     + '\nThe files beside this note were built before the hold. study/order_pack8.py rebuilds them and removes this note '
                       'once the release gate passes.\n')
    raise SystemExit('Fabrication package on hold. ' + '. '.join(findings) + '.')


def main():
    if not REVIEW:
        findings = release_findings(os.path.join(ROOT, 'out'), design_hash())
        if findings:
            hold(findings, design_hash())
    os.makedirs(DST, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.order-build-', dir=DST) as staged:
        revision = design_hash()
        counts = build_pack(staged, review=REVIEW)
        if design_hash() != revision:
            raise SystemExit('The CAD changed during package generation. Rebuild the package for its new revision.')
        if not REVIEW:
            findings = release_findings(os.path.join(ROOT, 'out'), revision)
            if findings:
                hold(findings, revision)
        publish(staged, DST, GENERATED + (('ENGINEERING_REVIEW.txt','review_evidence.json') if REVIEW else ()))
        if not REVIEW and os.path.exists(os.path.join(DST, HOLD_NOTE)):
            os.remove(os.path.join(DST, HOLD_NOTE))
    print('ORDER PACK: %s\n  %d files for flat parts, %d for bent parts, %d to print, %d for the plain rear plates, %d lines in order_list.csv'
          % (os.path.abspath(DST), *counts))


if __name__ == '__main__': main()
