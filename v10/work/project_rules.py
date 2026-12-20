"""Three rules for project designs (9 Dec 2026), shared by the definition of done, the concept step and the reviewer.

1 REAL CURVES. A curve is modelled as a true curve (a hole or bore on its axis, a revolve, a sweep, a script), never as stacked thin
  pads, pockets or bosses, or a stepped outline. staircases() finds both, and a ring that lies outside its outer ring (that region is
  never built).
2 ONLY THE OWNER'S PROCESSES. A made part uses a process the owner said they have or asked for: the brief's processes (from their own
  words), the workshop's printers and tools they entered, a concept they chose, less a method switched off for the project (14 Dec).
  allowed() collects them; canonical() reads a part's manufacturing.process. Buying is always allowed.
3 PHANTOM REFERENCE OBJECTS. What the owner already has, or what is modelled only to design around (the handlebar, the camera), is a
  reference: fit and clearance only, never made, bought, drawn, quoted, listed, costed or installed in a guide step. The component's
  role field (made, bought or reference; cad_history.commit writes it on every saved component) is the single source; role() falls
  back to the old hints (manufacturing.owner, a name or process saying owner's, owned, reference, phantom) only for saved revisions
  from before the field (10 Dec 2026)."""
import json
import math
import re
import sqlite3

PROCESSES = {
    'fdm': ('3D printing (FDM)', r'\bfdm\b|\bfff\b|3d[- ]?print|\bprint(ed|ing)?\b|\bpla\b|\bpetg\b|\basa\b|\btpu\b|filament'),
    'resin': ('resin printing', r'\bresin\b|\bsla\b|\bdlp\b|\bmsla\b'),
    'laser': ('laser, plasma or waterjet cutting', r'laser|plasma|water ?jet'),
    'cnc': ('CNC machining or turning', r'\bcnc\b|\bmill(ed|ing)?\b|\blathe\b|\bturn(ed|ing)\b|machin(ed|ing)'),
    'bend': ('sheet bending', r'\bbend(ing)?\b|\bbent\b|press brake|fold(ed)? sheet'),
    'wood': ('woodworking', r'\bwood|plywood|\bmdf\b|timber|lumber|\bsaw(n|ed)?\b|router|joinery'),
    'hand': ('hand tools (drill, saw, file, tap)', r'hand[- ]?(cut|tool|drill|saw)|\bdrill(ed|ing)?\b|\bfil(e|ed|ing)\b|\btap(ped|ping)?\b|hacksaw|hand-cut'),
    'weld': ('welding', r'\bweld'),
    'sew': ('sewing', r'\bsew|stitch'),
}
ROLES = ('made', 'bought', 'reference')
REFERENCE_ROLES = ('reference', 'phantom', 'owned', 'existing')
# (the hints of saved revisions from before the role field: names and process texts the agents wrote for owned or design-around objects)
REFERENCE_NAME = re.compile(r"\bowner['’]?s\b|\bowned\b|\breference\b|\bphantom\b|\bexisting\b", re.I)
REFERENCE_PROCESS = re.compile(r"owner[- ]suppl|owner[- ]specified|existing (owner|bike|frame|part|item)|not manufactured|reference only|"
                               r"owner already has it\b", re.I)
MAKING = ('process', 'print', 'supplier', 'purchase', 'orderSource')          # (what makes or buys a part: never on a reference)
# (14 Dec) the builder's methods (manufacturing/methods.json) and the process keys each makes: a method switched off for the project (its card's switch
# in Manufacturing, or the agent on the owner's word) is not one of its processes (allowed); the owner's explicit choice of one switches it on (grant)
METHOD_PROCESSES = {'printing': ('fdm', 'resin'), 'laser': ('laser',), 'bend': ('bend',), 'cnc': ('cnc',)}
ROLE_HELP = ('role: made (the default: a part you make), bought (a catalog part you buy) or reference (the owner already has it, or it is '
             'modelled only to design around: a ghost for fit and clearance, never made, bought, drawn, quoted, listed or installed).')


# ---------------------------------------------------------------- 3 phantoms
def normalize(value):
    """a role as given (made, bought, reference or its old words phantom, owned, existing) -> made | bought | reference"""
    text = str(value or '').strip().lower()
    if text in REFERENCE_ROLES:
        return 'reference'
    if text in ROLES:
        return text
    raise ValueError(ROLE_HELP)


def buying(manufacturing):
    m = manufacturing or {}
    return bool(m.get('purchase')) or (m.get('orderSource') or {}).get('kind') == 'part'


def hinted(part):
    """the role the old hints give (saved revisions from before the field, and a new component saved without one)"""
    m = part.get('manufacturing') or {}
    if m.get('owner') or REFERENCE_NAME.search(str(part.get('name') or '')) or REFERENCE_PROCESS.search(str(m.get('process') or '')):
        return 'reference'
    return 'bought' if buying(m) else 'made'


def role(part):
    """'reference' (a phantom: fit and clearance only), 'bought' or 'made': the part's role field, else the old hints"""
    if part.get('role'):
        try:
            return normalize(part['role'])
        except ValueError:
            pass
    return hinted(part)


def references(parts):
    return {k for k, p in parts.items() if role(p) == 'reference'}


def settle(part, old=None, given=None):
    """the role a component is saved with: the one the edit names; else a reference stays a reference, and made or bought follows its
    manufacturing (a purchase record or a part order source is bought); a component never saved with a role takes the old hints"""
    if given is not None:
        return normalize(given)
    before = (old or {}).get('role')
    if not before:
        return hinted(part)
    before = normalize(before)
    if before == 'reference':
        return before
    m = part.get('manufacturing') or {}
    if buying(m):
        return 'bought'
    return 'made' if before == 'bought' and (m.get('process') or m.get('print')) else before


def conflict(key, part):
    """why this saved role contradicts the component's manufacturing ('' when it does not)"""
    r, m = part.get('role'), part.get('manufacturing') or {}
    if r == 'reference':
        bad = [k for k in MAKING if m.get(k)]
        if bad:
            return ('%s is a reference object (fit and clearance only): it is never made or bought, so it has no manufacturing.%s. Keep its maker '
                    'and source as text in manufacturing.provenance (edit kind role does this), or give it role made or bought.' % (key, '/'.join(bad)))
    if r == 'made' and buying(m):
        return ('%s has role made but a purchase record or part order source: give it role bought (a catalog part), or remove the purchase.' % key)
    return ''


def as_reference(manufacturing):
    """the manufacturing a reference keeps: what describes the object (material, colour, notes, provenance, owner, hold); its maker, part
    number and links move into provenance as text, and nothing that makes or buys it stays"""
    m = dict(manufacturing or {})
    provenance = list(m.get('provenance') or [])
    purchase = m.get('purchase') or {}
    if purchase:
        maker = ' '.join(str(purchase.get(k) or '') for k in ('manufacturer', 'mpn')).strip()
        links = ' '.join(str(purchase[k]) for k in ('catalog', 'drawing', 'cad') if purchase.get(k))
        provenance.append(('Reference object: ' + (maker or 'the owner\'s item') + (' · ' + links if links else '') +
                           (' · geometry: ' + purchase['geometry'] if purchase.get('geometry') else ''))[:500])
    source = m.get('orderSource') or {}
    if source.get('url'):
        provenance.append(('Reference object seen at ' + str(source.get('label') or '') + ' ' + str(source['url'])).strip()[:500])
    if m.get('process'):
        provenance.append(('Earlier process text: ' + str(m['process']))[:500])
    for key in MAKING:
        m.pop(key, None)
    if provenance:
        m['provenance'] = provenance[-50:]
    return m


def reference_misuse(doc, guide_ops=()):
    """a reference object that ends up made, bought (a BOM line), drawn or installed in a guide step -> the findings"""
    rows = []
    for key, part in doc['parts'].items():
        if role(part) != 'reference':
            continue
        m = part.get('manufacturing') or {}
        made = [k for k in ('process', 'print', 'supplier') if m.get(k)]
        if made:
            rows.append('%s is a reference object but has manufacturing %s: it must never be made' % (key, ', '.join(made)))
        if m.get('orderSource') or m.get('purchase'):
            rows.append('%s is a reference object but has a %s: it must never be bought or listed (keep its maker and source in provenance)'
                        % (key, 'purchase record' if m.get('purchase') else 'order source'))
    references = {k for k, p in doc['parts'].items() if role(p) == 'reference'}
    for op in guide_ops:
        installed = references & set(op.get('ids') or [])
        if installed:
            rows.append('the guide installs reference object %s ("%s"): the owner already has it; fit parts to it, never assemble it'
                        % (', '.join(sorted(installed)), str(op.get('text') or '')[:80]))
    return rows


# ---------------------------------------------------------------- 2 processes
def canonical(text):
    """a manufacturing.process text -> the process keys it names ('' when none is recognised)"""
    found = [key for key, (_, pattern) in PROCESSES.items() if re.search(pattern, str(text or ''), re.I)]
    if 'laser' in found or 'cnc' in found or 'bend' in found:
        found = [k for k in found if k not in ('hand', 'wood')] or found          # ('laser-cut plywood' is laser cutting)
    return found


def ensure(db):
    db.execute('''CREATE TABLE IF NOT EXISTS allowed_process(project TEXT NOT NULL, process TEXT NOT NULL, source TEXT NOT NULL,
                  at REAL NOT NULL, PRIMARY KEY(project,process))''')


def grant(db, pid, process, source):
    """the owner chose a concept made by this process (an explicit choice question): (14 Dec) the method that makes it is switched on too"""
    import time
    ensure(db)
    if process in PROCESSES:
        db.execute('INSERT OR REPLACE INTO allowed_process VALUES(?,?,?,?)', (pid, process, str(source)[:300], time.time()))
        try:
            import manufacturers
            state = manufacturers.methods(db, pid)
            for method in [m for m in state['off'] if process in METHOD_PROCESSES.get(m, ())]:
                state = manufacturers.save_method(db, pid, {'version': state['version'], 'on': method})
        except Exception:          # (the board's CNC milling stays off: its V9 rule)
            pass


def allowed(db, pid, mid=None, *, owner_tools=True, pinned=True):
    """{known, processes {key: why}}: the brief's processes (the owner's words), the workshop's printers and tools, the owner's choices.
    (16 Dec) owner_tools=False leaves out the workshop's general tool list (the same for every project, so it says nothing about this one);
    pinned=False reads the newest brief that has its processes as it is stored, without snapshot() (which may write a new brief version): for
    a reader that must never write or wait on the write lock (manufacturers.sourcing_needed runs on page reads)"""
    out = {}
    try:
        if pinned:
            import project_brief
            version = project_brief.turn_version(db, pid, mid) if mid is not None else (project_brief.snapshot(db, pid) or {'version': 0})['version']
            row = db.execute('SELECT synthesis FROM brief_version WHERE project=? AND version<=? AND synthesis IS NOT NULL ORDER BY version DESC LIMIT 1',
                             (pid, version or 0)).fetchone()
        else:
            row = db.execute('SELECT synthesis FROM brief_version WHERE project=? AND synthesis IS NOT NULL ORDER BY version DESC LIMIT 1', (pid,)).fetchone()
        for item in (json.loads(row['synthesis']).get('processes') or []) if row else []:
            if item.get('process') in PROCESSES:
                out.setdefault(item['process'], 'the brief: ' + str(item.get('text') or item['process'])[:120])
    except Exception:
        pass
    try:
        import workshop
        if pinned:
            workshop.schema(db)
        if workshop.machines(db):
            out.setdefault('fdm', 'the workshop has a printer')
        for line in workshop.owner_tools(db) if owner_tools else ():
            for key in canonical(line):
                out.setdefault(key, 'the workshop: ' + str(line)[:80])
    except Exception:
        pass
    if pinned:
        ensure(db)
        chosen = db.execute('SELECT process,source FROM allowed_process WHERE project=?', (pid,)).fetchall()
    else:
        try:
            chosen = db.execute('SELECT process,source FROM allowed_process WHERE project=?', (pid,)).fetchall()
        except sqlite3.OperationalError:          # (no choice recorded yet in this database: its table comes with the first)
            chosen = []
    for r in chosen:
        out.setdefault(r['process'], r['source'])
    known = bool(out)          # (the owner said which processes they have: with all of them switched off, a made part fails, never 'ask them')
    off = set()
    try:          # (14 Dec) a method switched off for this project (METHOD_PROCESSES) is not one of its processes: the done gate, the concepts, the reviewer
        import manufacturers
        for method in manufacturers.methods(db, pid)['off']:
            for key in METHOD_PROCESSES.get(method, ()):
                out.pop(key, None)
                off.add(key)
    except Exception:
        pass
    return dict(known=known, processes=out, off=sorted(off))


def process_misuse(doc, permitted):
    rows = []
    for key, part in doc['parts'].items():
        if part.get('instanceOf') or role(part) != 'made' or not part.get('tip'):
            continue
        text = (part.get('manufacturing') or {}).get('process') or ('3D print' if (part.get('manufacturing') or {}).get('print') else '')
        keys = canonical(text)
        if not keys:
            rows.append('%s: process "%s" is not one the owner has (say it as one of: %s)' % (key, text or 'none', ', '.join(sorted(permitted['processes'])) or 'ask the owner'))
        elif any(k in permitted.get('off', ()) for k in keys):          # (14 Dec, the review: '3D printed, drilled holes' passed on its drilling)
            k = next(k for k in keys if k in permitted.get('off', ()))
            rows.append('%s: %s is switched off for this project (its switch in Manufacturing): make it another way, or ask the owner to switch it on'
                        % (key, PROCESSES[k][0]))
        elif not permitted['known']:
            rows.append('%s: made by %s, but the owner never said which processes they have: ask them' % (key, PROCESSES[keys[0]][0]))
        elif not any(k in permitted['processes'] for k in keys):
            rows.append('%s: %s is not one of the owner\'s processes (%s): make it with those, buy it, or ask with a choice question'
                        % (key, PROCESSES[keys[0]][0], ', '.join(PROCESSES[k][0] for k in permitted['processes'])))
    return rows


# ---------------------------------------------------------------- 1 real curves
THIN_MM, MIN_LAYERS, STEP_MM, MIN_STEPS = 2.5, 4, 3.0, 6


def _num(v):
    return float(v) if type(v) in (int, float) and math.isfinite(v) else None


def _span(rings):
    try:
        xs = [p[0] for p in rings[0]]
        ys = [p[1] for p in rings[0]]
        return round(max(xs) - min(xs), 1), round(max(ys) - min(ys), 1)
    except (TypeError, IndexError, ValueError):
        return None


def _inside(point, ring):
    x, y = point
    hit = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:] + ring[:1]):
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / ((y2 - y1) or 1e-12) + x1:
            hit = not hit
    return hit


def _stepped(ring):
    """the longest run of short axis-aligned edges that alternate direction and climb one way (a staircase, not battlements)"""
    pts = [(float(p[0]), float(p[1])) for p in ring]
    edges = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(pts, pts[1:] + pts[:1])]
    best = run = 0
    prev = None
    signs = {}
    for dx, dy in edges:
        horizontal, vertical = abs(dy) < 1e-6 and abs(dx) > 1e-6, abs(dx) < 1e-6 and abs(dy) > 1e-6
        short = math.hypot(dx, dy) <= STEP_MM
        axis = 'h' if horizontal else 'v' if vertical else None
        sign = (dx > 0) if horizontal else (dy > 0) if vertical else None
        if axis and short and axis != prev and signs.get(axis, sign) == sign:
            run += 1
            signs[axis] = sign
        else:
            run = 1 if axis and short else 0
            signs = {axis: sign} if axis and short else {}
        prev = axis if axis and short else None
        best = max(best, run)
    return best


def staircases(doc, keys=None):
    """findings per made part: thin stacked layers approximating a curve, a stepped outline, a ring outside its outer ring"""
    import cad_history as cad
    rows = []
    for key in keys if keys is not None else [k for k, p in doc['parts'].items() if role(p) == 'made' and not p.get('instanceOf') and p.get('tip')]:
        part = doc['parts'][key]
        try:
            features = cad.resolve(doc['parts'], [key])[key]['features'][:part['tip']]
        except Exception:
            features = part.get('features', [])[:part.get('tip') or 0]
        layers = []
        for f in features:
            args = f.get('args') or {}
            if f.get('type') in ('pad', 'pocket', 'boss'):
                thick = _num(args.get('height') if f['type'] != 'pocket' else args.get('depth'))
                size = _span(args.get('rings')) if f['type'] != 'boss' else (_num(args.get('diameter')),)
                if thick is not None and thick <= THIN_MM and size:
                    layers.append((f['type'], size))
            for i, ring in enumerate(args.get('rings') or []) if f.get('type') in ('profile', 'pad', 'pocket', 'revolve', 'sweep') else []:
                try:
                    steps = _stepped(ring)
                except (TypeError, ValueError, IndexError):
                    steps = 0
                if steps >= MIN_STEPS:
                    rows.append('%s/%s: a stepped outline (%d short alternating steps) approximates a curve: draw the real arc or use a hole, revolve or script'
                                % (key, f.get('id'), steps))
                if i and args['rings'][0] and not all(_inside(p, args['rings'][0]) for p in ring):
                    rows.append('%s/%s: ring %d lies outside the outer ring, so that region is never built' % (key, f.get('id'), i + 1))
        if len(layers) >= MIN_LAYERS and len({s for _, s in layers}) >= 3:
            rows.append('%s: %d thin stacked %s layers (each <= %g mm) of changing size approximate a curve: model it as a true curve (a bore on its axis, a revolve or a script)'
                        % (key, len(layers), '/'.join(sorted({t for t, _ in layers})), THIN_MM))
    return rows
