"""queue_pcbway_pack.py <ORDER/reviews/<design> folder> [--go] [--only=flat1,nested2,...]: the board's PCBWay pre-quote as approvals-queue items, for the
kit the example offers (KITS: the personal kit's parts, or with a public edition, work/example_edition.py, the public kit's).

(10 Dec 2026, rewritten after the order review, fasteners F11 / made-parts F4) every part's quote fields come from its drawing, never from the order list's prose:
  out/drawings8.json   its quantity, material, thickness and the counts of its pressed-in nuts (pem), threads and countersinks
  its PDF drawing      in the pack (pdftotext): the FEATURE table (what each hole, thread, countersink and pressed-in nut is, and on which face) and its FINISH line;
                       the counts must equal drawings8.json's, or the script stops (a stale file)
  its material         mild steel (st235) is zinc plated: finish 'zinc plating'; the drawing's FINISH line must say so
  out/dfm8_confirm.txt the places PCBWay is asked to confirm: the part's remark
  out/panels8.json     the parts cut in a pre-nested panel: priced one by one here (the upper bound; PCBWay prices a nested DXF only by hand)
The order list gives only each part's kit (its Kit column) and the printed parts' rows. Inserts, threads and countersinks are sent as counts a piece; the PCBWay driver
sets Inserts and Threads Yes when the count is above 0 and lists the countersinks in what the price leaves out (quote_driver_pcbway._configure).

Without --go it only prints, for every made part, what its drawing asks for and the fields each item carries: nothing is sent or queued.
--go queues the items in the approvals queue (the owner approves; the driver never orders or pays): the coordinator runs it after review."""
import collections, csv, json, os, re, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.normpath(os.path.join(HERE, '..'))
sys.path.insert(0, os.path.join(ROOT, 'work')); import common as W          # (12 Dec) the main checkout, also from a worktree: its approvals queue and its ORDER folder
MAIN = os.path.dirname(os.path.dirname(W.MAIN_WORK))
import example_edition          # (16 Dec) the kits the example offers (v10/example.json): the public example's pre-quote takes the public kit's own parts
KITS = ('both kits', 'personal kit only') if 'mine' in example_edition.kits() else ('both kits', 'public kit only')          # the Kit column's values it takes (order_pack8 kit())
MATERIAL = {'al6061': 'Aluminium 6061-T6', 'al5052': 'Aluminium 5052-H32', 'st235': 'Mild steel S235 (yield at least 235 MPa)', 'ss304': 'Stainless steel 304'}
FINISH = {'st235': 'zinc plating'}                       # drawings8.component_drawing: 'Zinc plate; deburr all edges' for st235, 'Deburr all cut edges' for the rest
PLAIN = 'none, deburred'
FOLDER = {'flat': '1 PCBWay flat parts', 'bent': '2 PCBWay bent parts', 'print': '3 3D-printed parts'}
TITLE = dict(flat='flat parts (laser cut)', nested='flat parts cut in the nested panels, priced one by one (the upper bound)', bent='bent parts (laser + press brake)', print='PA12 prints (HP MJF, as drawn)')
# (final fix round, 10 Dec) the tolerances each drawing states (until 10 Dec '+/-0.2 mm' for all: five drawings ask their M8 hole stack within +/-0.1), and the customs
#   declaration the order asks for (D8: finished custom-made parts by material on three lines, not 'aluminium sheet' 7606; the invoice electronically)
REMARK = ('Make each part exactly as its PDF drawing: every thread, countersink (on the face drawn) and pressed-in nut (on the side drawn), the finish and the tolerances it states '
          '(+/-0.2 mm unless the drawing asks tighter). If one place cannot be made as drawn, tell us before production. Customs, when it ships: finished custom-made parts by material, '
          'three invoice lines (HS 7616.99 aluminium, 7326.90 steel, 3926.90 plastics), not aluminium sheet (7606); the invoice electronically, please.')
LIMIT = 500                                                  # the approvals queue: at most 40 fields of 500 characters
TIGHT = {'hole_stack': 0.1}                                  # a [tag] of out/dfm8_confirm.txt that asks a tighter tolerance of its part: the quote's tolerance field
KINDS = ('pem', 'thread', 'countersink', 'hole')


def pdf_text(path):
    return subprocess.run(['pdftotext', '-layout', path, '-'], capture_output=True, text=True, check=True).stdout


def drawing_rows(path):
    """the drawing's feature table: [(id, label)] in the drawing's order, and its FINISH line. Two layouts: 'FEATURE LOCATIONS' (id, view, x, y, feature) for parts with
    threads, countersinks or pressed-in nuts, 'FEATURE TABLE' (A1.., x, y, feature) for plain holes; rows are read only under their own header"""
    rows, finish, mode = collections.OrderedDict(), '', None
    end = re.compile(r'END OF BEND LINE|PROFILE REGISTER|CUT PROFILE|SECTION [A-Z]|FEATURE LOCATIONS ·|REQUIREMENTS|ORTHOGRAPHIC|^\s*(FINISH|MATERIAL|NOTE|TOLERANCES?)\b')
    for line in pdf_text(path).splitlines():
        s = re.sub(r'\s{3,}[A-H]\s*$', '', line.rstrip())                     # the frame's zone letter at the right edge
        s = re.sub(r'^[A-H](?=\s{3,})', ' ', s)                              # ... and at the left edge
        if 'FEATURE · FROM THE VIEW ORIGIN' in s or s.strip().startswith('FEATURE TABLE'): mode = 'feat'; continue
        if end.search(s): mode = None
        m = re.match(r'^\s*FINISH\s{2,}(\S.*?)\s*$', s)
        if m and not finish: finish = m.group(1)
        if mode != 'feat': continue
        m = re.match(r'^\s*(\d+)\s+[A-C]\s+-?[\d.]+\s+-?[\d.]+\s+(\S.*?)\s*$', s) or re.match(r'^\s*(A\d+)\s+-?[\d.]+\s+-?[\d.]+\s+(Ø\S.*?)\s*$', s)
        if m: rows.setdefault(m.group(1), m.group(2))
    return list(rows.items()), finish


def kind_of(label):
    return ('pem' if 'press in nut' in label else 'thread' if 'thread' in label else 'countersink' if 'countersink' in label
            else 'slot' if label.lower().startswith('through slot') else 'hole')


def summarize(rows):
    """'6 × M5 thread, through; 4 × countersink Ø18.22 on the front face; 2 × countersink Ø16.3 on the back face; 1 × Ø25 through' from the drawing's rows"""
    c = collections.Counter()
    for _, lab in rows:
        k = kind_of(lab)
        if k == 'pem':
            m = re.search(r'PEM ([A-Z]+-M\d+-\d)', lab); side = re.search(r'nut on the (\w+) side', lab); face = re.search(r'its body on the (\w+) face', lab)
            # (bent parts: 'nut on the near side'; flat parts since 10 Dec, drawings8.pem_label: 'its body on the FRONT face')
            key = 'pressed-in nut %s%s' % (m.group(1) if m else '', ', nut on the %s side' % side.group(1) if side else ', its body on the %s face' % face.group(1) if face else '')
        elif k == 'thread': key = re.sub(r'\s*\(tap drill.*?\)', '', lab)
        elif k == 'countersink':
            m = re.search(r'countersink (Ø[\d.]+)', lab); mm = re.search(r'for (M\d+)', lab); face = re.search(r'on the (\w+) face|(outer panel) face', lab)
            key = 'countersink %s%s%s%s' % (m.group(1) if m else '', ' for %s' % mm.group(1) if mm else '', ' on the %s face' % (face.group(1) or face.group(2)) if face else '',
                                            ', slanted (see the STEP)' if 'slanted' in lab else '')
        elif k == 'slot': key = re.sub(r'\s*·\s*-?[\d.]+° from view \w+', '', lab).replace(' · ', ' ').lower()
        else: key = re.sub(r'\s+\(.*$', '', lab)
        c[(KINDS.index(k) if k in KINDS else len(KINDS), key)] += 1
    return '; '.join('%d × %s' % (n, key) for (_, key), n in sorted(c.items())) or 'no holes: the outline only'


def counts(rows):
    """the drawing's features by drawings8.json's kinds (its slots are part of the cut outline: not counted there)"""
    c = collections.Counter(kind_of(l) for _, l in rows)
    return {k: c[k] for k in KINDS if c[k]}


def confirm_of(text):
    """{part: [the question's text]} from dfm8_confirm.txt's numbered questions ('3. fork_crown [tap_edge] (6 features): ... If not: ...')"""
    out, cur = {}, None
    for line in text.splitlines():
        m = re.match(r'^\d+\.\s+(.+?)\s+\[[\w/]+\](?:\s+\(\d+ features?\))?:\s+(.*)$', line)
        if m:
            parts = [p.strip() for p in re.split(r',| and ', m.group(1)) if p.strip()]
            cur = (parts, m.group(2))
            for p in parts: out.setdefault(p, []).append(m.group(2))
        elif cur and line.strip().startswith('If not:'):
            for p in cur[0]: out[p][-1] += ' ' + line.strip()
        elif not line.strip(): cur = None
    return out


def confirms_of(text):
    """(final fix round, 10 Dec) {part: [(number or None, tag, text)]}: the numbered questions (with their 'If not') and the tolerance guidelines ([hole_stack]) of
    dfm8_confirm.txt, by part; until 10 Dec only the questions' texts, joined and cut at 500 characters (the crown's questions 7 and 8 were cut off)"""
    out, cur = {}, None
    for line in text.splitlines():
        m = re.match(r'^(\d+)\.\s+(.+?)\s+\[([\w/]+)\](?:\s+\(\d+ features?\))?:\s+(.*)$', line)
        g = re.match(r'^(\w+):\s+\[(%s)\]\s+(.*)$' % '|'.join(TIGHT), line)
        if m:
            parts = [p.strip() for p in re.split(r',| and ', m.group(2)) if p.strip()]
            cur = (parts, len(out.get(parts[0], [])))
            for p in parts: out.setdefault(p, []).append((int(m.group(1)), m.group(3), m.group(4)))
        elif cur and line.strip().startswith('If not:'):
            for p in cur[0]: n_, tag, t = out[p][-1]; out[p][-1] = (n_, tag, t + ' ' + line.strip())
        elif g:
            out.setdefault(g.group(1), []).append((None, g.group(2), g.group(3))); cur = None
        elif not line.strip(): cur = None
    return out


def remark_of(entries, limit=LIMIT):
    """a part's remark: every question and tolerance it is asked, each by its number and tag and as much of its text as fits in the queue's 500 characters (each cut at
    a word, marked ...): never cut silently. Stops if not even the numbers and tags fit"""
    head = 'Please confirm before production (the drawing\'s "Shop confirmation" notes and "PCBWay - please confirm.txt" give each in full): '
    tag = lambda e: ('Q%d [%s] ' % (e[0], e[1])) if e[0] is not None else '[%s] ' % e[1]
    full = head + ' '.join(tag(e) + e[2] for e in entries)
    if len(full) <= limit: return full
    room = (limit - len(head) - sum(len(tag(e)) + 1 for e in entries)) // max(len(entries), 1)
    if room < 12: sys.exit('the remark of %d confirmations does not fit %d characters even as numbers and tags' % (len(entries), limit))
    clip = lambda t, n: t if len(t) <= n else t[:n - 1].rsplit(' ', 1)[0] + '…'

    def cut(t):          # the question's start and its 'If not' (what we do if PCBWay says no) share the room
        if len(t) <= room or ' If not:' not in t: return clip(t, room)
        q, n = t.split(' If not:', 1); n = 'If not:' + n
        q2 = clip(q, max(20, room - min(len(n), room // 2) - 1))
        return q2 + ' ' + clip(n, room - len(q2) - 1)
    out = head + ' '.join(tag(e) + cut(e[2]) for e in entries)
    assert len(out) <= limit, len(out)
    return out


def plan(pack):
    """the items to queue: [(key, kind, [part spec])] and what was left out"""
    sys.path.insert(0, HERE)
    from design_hash import design_hash
    rev = os.path.basename(pack.rstrip('/'))
    if rev != design_hash(): sys.exit('the pack is for design %s, the CAD is %s: rebuild the pack (study/order_pack8.py --review) before queuing it' % (rev, design_hash()))
    D = json.load(open(os.path.join(ROOT, 'out', 'drawings8.json')))
    pn = json.load(open(os.path.join(ROOT, 'out', 'panels8.json')))
    if pn.get('design') != rev: sys.exit('out/panels8.json is for another design: run study/panels8.py')
    nested = {f: k for k, p in pn['panels'].items() for f in p['parts']}
    cf = os.path.join(ROOT, 'out', 'dfm8_confirm.txt'); conf = confirms_of(open(cf).read()) if os.path.exists(cf) else {}
    rows = list(csv.DictReader(open(os.path.join(pack, 'order_list.csv'), encoding='utf-8-sig')))
    kit = {r['Part']: r['Kit'] for r in rows if r['Shop'].startswith('PCBWay')}
    items, skipped, problems = dict(flat=[], nested=[], bent=[], print=[]), [], []
    for f, d in sorted(D.items()):
        k_ = kit.get(f)
        if k_ not in KITS: skipped.append((f, k_ or 'not on the order list')); continue
        bent = 'BEND' in d['proc']; folder = FOLDER['bent' if bent else 'flat']
        sub = next((q for q in ('', 'cut in the panels (drawings only)', 'public kit only') if os.path.exists(os.path.join(pack, folder, q, f + '.pdf'))), '')          # (11 Dec: order_pack8 PANEL_SUB, PUB_SUB)
        pdf, step = (os.path.join(pack, folder, sub, '%s.%s' % (f, e)) for e in ('pdf', 'step'))
        for p_ in (pdf, step):
            if not os.path.isfile(p_): sys.exit('MISSING FILE ' + p_)
        rws, fin = drawing_rows(pdf)
        got, want = counts(rws), {k: v for k, v in d['features'].items() if k in KINDS and v}
        if got != want: problems.append('%s: its drawing lists %s, drawings8.json %s' % (f, got, want))
        finish = FINISH.get(d['mat'], PLAIN)
        if (finish == 'zinc plating') != bool(re.search(r'zinc', fin, re.I)): problems.append('%s: finish %s, but its drawing says "%s"' % (f, finish, fin))
        spec = dict(part=f, qty=d['qty'], mat=d['mat'], material=MATERIAL.get(d['mat'], d['mat']), t=d['t'], bent=bent, finish=finish, drawing_finish=fin, features=want,
                    asks=summarize(rws), files=[step, pdf], confirm=conf.get(f, []), panel=nested.get(f),
                    tolerance=min([0.2] + [TIGHT[e[1]] for e in conf.get(f, []) if e[1] in TIGHT]))
        items['nested' if f in nested else 'bent' if bent else 'flat'].append(spec)
    for r in rows:
        if not r['Kind'].startswith('3D print') or r['Kit'] not in KITS: continue
        f = r['Part']; files = [os.path.join(pack, FOLDER['print'], f + e) for e in ('.stl', '.pdf')]
        for p_ in files:
            if not os.path.isfile(p_): sys.exit('MISSING FILE ' + p_)
        items['print'].append(dict(part=f, qty=int(r['Quantity']), mat='pa12', material='PA12, HP Multi Jet Fusion (as its drawing)', t=None, bent=False, finish='', drawing_finish='', features={}, asks='printed as its STL; its PDF drawing',
                                   files=files, confirm=[], panel=None))
    if problems: sys.exit('the drawings and drawings8.json disagree (rebuild the drawings, then the pack):\n  ' + '\n  '.join(problems))
    return rev, items, skipped


def fields_of(kind, L):
    """the approval's fields for a list of parts: a value most parts share is said once (the queue takes 40 fields of 500 characters at most)"""
    if not W.LS.ship_to(): sys.exit('queue_pcbway_pack.py: set your delivery country first (BOARD_SHIP_TO in the local settings, two letters)')
    fields = dict(process='print' if kind == 'print' else 'sheet', sets='1', ship_to=W.LS.ship_to(), currency='EUR', remark=REMARK)          # (12 Dec: the delivery country from the local settings)
    for s in L:
        p = s['part']
        fields['material.' + p] = s['material']; fields['qty.' + p] = s['qty']
        if s['t']: fields['thickness_mm.' + p] = s['t']
        if kind != 'print':
            fields['tolerance_mm.' + p] = s.get('tolerance', 0.2); fields['finish.' + p] = s['finish']
            for key, f in (('inserts', 'pem'), ('threads', 'thread'), ('countersinks', 'countersink')):
                if s['features'].get(f): fields['%s.%s' % (key, p)] = s['features'][f]
            if s['bent']: fields['bent.' + p] = 'yes'
            if s['confirm']:
                fields['remark.' + p] = remark_of(s['confirm'])
    for key in ('material', 'thickness_mm', 'qty', 'tolerance_mm', 'bent', 'finish'):
        vals = {kk: v for kk, v in fields.items() if kk.startswith(key + '.')}
        if not vals: continue
        common, n = collections.Counter(map(str, vals.values())).most_common(1)[0]
        if n < 2 and len(vals) > 1: continue
        fields[key] = next(v for v in vals.values() if str(v) == common)
        for kk, v in vals.items():
            if str(v) == common: del fields[kk]
    return fields


def batches(kind, L):
    """at most 12 parts (24 files) and 40 fields an item: halve until both hold"""
    out, todo = [], [L[i:i + 12] for i in range(0, len(L), 12)]
    while todo:
        b = todo.pop(0)
        if len(fields_of(kind, b)) > 40 and len(b) > 1: todo[:0] = [b[:len(b) // 2], b[len(b) // 2:]]
        else: out.append(b)
    return out


def main():
    args = [a for a in sys.argv[1:] if not a.startswith('--')]
    if not args: sys.exit(__doc__)
    pack, go = os.path.abspath(args[0]), '--go' in sys.argv
    only = next((a.split('=', 1)[1].split(',') for a in sys.argv if a.startswith('--only=')), None)
    rev, items, skipped = plan(pack)
    n_items = n_parts = 0
    for kind in ('flat', 'nested', 'bent', 'print'):
        bs = batches(kind, items[kind])
        for i, L in enumerate(bs):
            key = kind + (str(i + 1) if len(bs) > 1 else '')
            fields = fields_of(kind, L)
            if len(fields) > 40: sys.exit('%s: %d fields (40 at most)' % (key, len(fields)))
            files = [f for s in L for f in s['files']]
            title = 'PCBWay quote: the V9 personal kit, %s (%d%s)' % (TITLE[kind], len(L), ', part %d of %d' % (i + 1, len(bs)) if len(bs) > 1 else '')
            why = ('The V9 personal kit, design %s: the delivered PCBWay price for the kit\'s budget. Every part\'s fields come from its drawing (out/drawings8.json and the PDF in the pack): '
                   'pressed-in nuts, threads and countersinks as counts, zinc plating on the mild-steel parts, the shop confirmations as remarks. One set, to %s. Files from ORDER/reviews/%s.' % (rev, W.LS.ship_to(), rev))
            print('== [%s] %s\n   parts %d, files %d (%.1f MB), fields %d' % (key, title, len(L), len(files), sum(os.path.getsize(f) for f in files) / 1e6, len(fields)))
            for s in L:
                print('   %-22s x%-2d %s%s%s%s' % (s['part'], s['qty'], s['material'], (', %g mm' % s['t']) if s['t'] else '', ', finish %s' % s['finish'] if s['finish'] else '',
                                              (', cut in %s' % s['panel']) if s['panel'] else ''))
                print('      the drawing asks: %s%s' % (s['asks'], ('; FINISH "%s"' % s['drawing_finish']) if s['drawing_finish'] else ''))
                q = {k: fields.get('%s.%s' % (k, s['part'])) for k in ('inserts', 'threads', 'countersinks')}
                if kind != 'print':
                    print('      quote fields: inserts %s, threads %s, countersinks %s, tolerance +/-%g%s' % (q['inserts'] or 0, q['threads'] or 0, q['countersinks'] or 0, s.get('tolerance', 0.2),
                                                                                        ', remark: %s (%d characters)' % (', '.join(('Q%d' % e[0]) if e[0] is not None else '[%s]' % e[1] for e in s['confirm']),
                                                                                                                           len(fields.get('remark.' + s['part'], ''))) if s['confirm'] else ''))
            print('   common fields: %s' % {k: v for k, v in fields.items() if '.' not in k and k != 'remark'})
            n_items += 1; n_parts += len(L)
            if go and (only is None or key in only):
                cmd = [sys.executable, os.path.join(MAIN, 'v10', 'work', 'approvals.py'), 'add', '--service', 'pcbway', '--title', title, '--parts', ','.join(s['part'] for s in L),
                       '--why', why, '--revision', rev, '--fields-json', json.dumps(fields), '--by', 'coordinator', '--json'] + sum([['--file', f] for f in files], [])
                out = subprocess.run(cmd, capture_output=True, text=True, cwd=MAIN)
                print('   QUEUED ->', (out.stdout or out.stderr).strip()[:300])
    print('%d items, %d parts%s. Skipped: %s' % (n_items, n_parts, '' if go else ' (dry run: nothing was queued or sent)', ', '.join('%s (%s)' % s for s in skipped)))


if __name__ == '__main__': main()
