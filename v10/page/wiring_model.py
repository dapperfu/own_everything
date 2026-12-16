"""wiring_model.py - the electrical model of a wiring solve, for the guide's Electronics section (wiring.js draws it).

Generic for every project with a wiring solve (the v10/wiring package's result.json): its components with every terminal, its
wires (ends terminal to terminal, gauge, colour, cut and route lengths, the connector and the joint at each end, the circuit),
the parts that plug into another part's terminal with no wire (a terminal point inside the other part's box), the fuses with
their ratings, the circuits, and what the data does not say (gaps). Nothing is typed for one project: a re-solved harness
(another battery box, a printed carrier) gives its new model at the next page build, and the dashboard attaches the model of
the current solve to a board page built before this module (augment_document) when that page shows the same solve.

Only what the data states, or what follows from it with no doubt, goes in:
  - a component's label is its cut-list end name less its terminal label (the cut list writes '<label> <terminal label>');
  - its kind (fuse, switch, source, controller, connector, port, display, button, receiver, pass-through) is read from its name's
    head ('Main fuse: ...' is a fuse) or the solve's role when a solve keeps one; anything else is a plain part;
  - a fuse's rating is the current its name states (a breaking capacity is not a rating); names that disagree are a gap;
  - a wire's circuit: motor phases (a phase terminal), charge (a charge terminal or part), power (a stated current of 5 A or
    more), a fused feed (through a fuse, named after its load), else signal;
  - an end's connector and joint: a pass-through part (the motor leads' grommet), a JST plug (named in the terminal), an XT or
    bullet connector's solder cup, a solder tab, a component's own lead (named in the wire's spec), a splice to a lead; an
    end none of these name is a gap."""
import json

import re
from pathlib import Path

try:
    from wiring_guide import colour as _colour, load as _load, resolve as _resolve
except ImportError:          # (imported as page.wiring_model)
    from .wiring_guide import colour as _colour, load as _load, resolve as _resolve

CIRCUITS = {          # (id: name, the order the legend lists them)
    'power': 'Power', 'charge': 'Charge', 'phases': 'Motor phases', 'feed': 'Fused feed', 'signal': 'Signal'}
KINDS = (          # (the head is the name before its first ':', '(', ',' or ' with': its last kind word names it, as English compounds
                   #  do: a 'display fuse' is a fuse, a 'battery display' a display; a tie goes to the first rule)
    ('fuse', r'\bfuses?\b'), ('display', r'\bdisplay\b'), ('connector', r'\bplug\b'), ('port', r'\b(jack|port|inlet|socket|outlet)\b'),
    ('button', r'\bbutton\b'), ('switch', r'\bswitch\b'), ('controller', r'\b(controller|esc|vesc)\b'),
    ('source', r'\b(battery|batteries|pack|cells?)\b'), ('receiver', r'\breceiver\b'), ('connector', r'\b(xt\d+\w*|bullet|connector|pair)\b'),
    ('passthrough', r'\bgrommet\b|\bgland\b'), ('motor', r'\bmotor\b'), ('converter', r'\b(converter|supply|regulator)\b'))
ROLES = {'source': 'source', 'protection': 'fuse', 'controller': 'controller', 'switch': 'switch', 'connector': 'connector', 'convert': 'converter',
         'load': 'load', 'control': 'control'}          # (a design's own role, when the solve folder keeps its design.json)
AMPS = re.compile(r'(?<![\w.])(\d+(?:\.\d+)?)\s?A\b(?!\s*(?:DC\s+)?breaking)')
POLARITY = re.compile(r'(?:^|[\s(])(?:B|IN|OUT|battery|harness)?\s?([+\-−])(?=$|[\s)])', re.I)


def _head(name):
    text = ' '.join(str(name or '').split())
    text = re.sub(r'^(the|a|an)\s+', '', text, flags=re.I)
    return re.split(r'[:(]', text, 1)[0].strip()


def kind_of(name, role=None):
    """a component's kind: its design's role where the solve has one, else the last kind word of its name's head, else 'part'"""
    if role in ROLES:
        return ROLES[role]
    head = re.split(r',|\swith\s|\sfor\s', _head(name).lower(), 1)[0]
    best = None
    for rank, (kind, pattern) in enumerate(KINDS):
        for m in re.finditer(pattern, head):
            if best is None or m.start() > best[0]:
                best = (m.start(), rank, kind)
    return best[2] if best else 'part'


def load_design(folder):
    """the design a solve was made from, when its folder keeps it (design.json): its components' names, labels and roles"""
    try:
        d = json.loads((Path(folder) / 'design.json').read_text())
        return d if isinstance(d, dict) and isinstance(d.get('components'), dict) else None
    except (OSError, ValueError):
        return None


def rating_of(name):
    """(amps, words) of a fuse's name: every current it states except a breaking capacity; None when there is none or they disagree"""
    found = [float(a) for a in AMPS.findall(str(name or ''))]
    head = [float(a) for a in AMPS.findall(_head(name))]
    if head:
        found = head
    if not found or len(set(found)) > 1:
        return None
    a = found[0]
    return '%g A' % a


def polarity(label):
    m = POLARITY.search(str(label or ''))
    return {'-': '-', '−': '-', '+': '+'}[m.group(1)] if m else None


def _strip_label(end_name, pin_label):
    """the component's label from a cut-list end name ('<label> <terminal label>'); None when the name is not written that way"""
    end_name, pin_label = str(end_name or ''), str(pin_label or '')
    if pin_label and end_name.endswith(' ' + pin_label):
        return end_name[:-len(pin_label) - 1].strip() or None
    return None


def _words(text):
    return set(re.findall(r'[a-z0-9]+', str(text or '').lower()))


LEADWORD = r'(?:leads?|cups?|tabs?|joints?)'
NOUN = r"\b(?!(?:is|are|to|into|from|onto|and|or|of|with|soldered|cut|the|a|an)\b)[A-Za-z0-9][\w\-]*(?:\s+[A-Za-z0-9][\w\-]*){0,2}?"         # (one to three words, never a verb or a preposition)
PHRASES = (          # (a spec's words about whose lead a wire is, or onto whose lead it is soldered)
    re.compile(r"(?:(?P<prep>\b(?:to|into|from|onto))\s+)?(?:the\s+)?(?P<owner>" + NOUN + r")'s\s+(?:own\s+)?[^,;()']*?\b(?P<lead>" + LEADWORD + r")\b", re.I),
    re.compile(r"(?P<prep>\b(?:to|into|from|onto))\s+the\s+(?:other\s+)?(?P<lead>leads?)\s+of\s+(?:the\s+)?(?P<owner>" + NOUN + r")(?=\s*[,;.()]|\s+between|$)", re.I),
    re.compile(r"(?<!to )(?<!into )\b(?P<owner>pack|battery|motor)\s+(?P<lead>leads?)\b", re.I))
GENERIC = {'pack': ('source',), 'battery': ('source',), 'cells': ('source',), 'motor': ('passthrough', 'motor')}


def _phrases(spec):
    """[(owner words, 'own' | 'splice')] from a wire's spec: 'the fuse holder's own 8 AWG lead' -> own; 'soldered to the switch's IN + lead' -> splice"""
    out = []
    for rx in PHRASES:
        for m in rx.finditer(str(spec or '')):
            if not re.match(r'leads?$', m.group('lead'), re.I):
                continue
            words = _words(m.group('owner')) - {'the', 'a', 'an', 'its', 'other'}
            if words:
                out.append((words, 'splice' if m.groupdict().get('prep') else 'own'))
    return out


def _owns(words, comp):
    """True when a spec's owner words name this component: a generic noun (pack, battery, motor) by its kind, else every word in its label or name"""
    if len(words) == 1 and next(iter(words)) in GENERIC:
        return comp['kind'] in GENERIC[next(iter(words))]
    return words <= _words(' '.join([comp['label'], comp['name']]))


def _end(comp, pin, spec, phrases):
    """(connector, joint) at one end of a wire. joint: through, plug, solder, own (the wire is this part's own lead), splice, or spec
    (the wire's note says how, in its own words); (None, None) when nothing in the data names it"""
    label = str(pin.get('label') or '')
    name, spec = comp['name'], str(spec or '')
    if comp['kind'] == 'passthrough':
        return 'through the ' + _head(name).lower(), 'through'
    jst = re.search(r'\b(JST[-\w.]*|GH\s?1\.25)', label)
    if jst:
        return jst.group(1) + ' plug', 'plug'
    if comp['kind'] == 'connector':
        xt = re.search(r'\b(XT\d+\w*(?:-S)?)\b', name)
        if xt:
            return xt.group(1) + ' solder cup', 'solder'
        if re.search(r'\bbullet\b', name, re.I):
            size = re.search(r'(\d+(?:\.\d+)?)\s?mm', name)
            return (size.group(1) + ' mm ' if size else '') + 'bullet solder cup', 'solder'
    if re.search(r'\btabs?\b', label, re.I):
        return 'solder tab', 'solder'
    for words, how in phrases:
        if _owns(words, comp):
            return ('its own lead', 'own') if how == 'own' else ('its lead', 'splice')
    if re.search(r'\bleads soldered end to end\b', spec, re.I):
        return 'its lead', 'splice'
    if re.search(r'\bfactory lead\b', spec, re.I) and re.search(r'\blead\b', label, re.I):
        return 'its own lead', 'own'
    if re.search(r'\b(lead|leads|pigtail)\b', label, re.I) and re.search(r'\bsolder', spec, re.I):
        return 'its lead', 'splice'
    if re.search(r'\b(solder\w*|crimp\w*|splice\w*|heat shrink)\b', spec, re.I):
        return None, 'spec'
    return None, None


def _make(wire, comps):
    """the joints of one wire as sentences, in the order they are made"""
    lines = []
    for e in (wire['a'], wire['b']):
        c = comps[e['c']]
        where = '%s %s' % (c['label'], e['label'])
        j = e.get('joint')
        if j == 'solder' and 'cup' in (e.get('connector') or ''):
            lines.append('Solder it into the %s at %s; heat shrink over the cup.' % (e['connector'].replace(' solder cup', ' cup'), where))
        elif j == 'solder':
            lines.append('Solder it to the %s at %s; heat shrink over it.' % (e['connector'], where))
        elif j == 'splice':
            lines.append('Solder it end to end to the lead at %s; heat shrink over the joint.' % where)
        elif j == 'plug':
            lines.append('Plug the %s into %s until it latches.' % (e['connector'], where))
        elif j == 'own':
            lines.append('At %s it is that part\'s own lead: no joint there.' % where)
        elif j == 'through':
            lines.append('At %s it comes in %s.' % (where, e['connector']))
        elif j == 'spec':
            lines.append('At %s: as its note says.' % where)
    return lines


def _place(pin):
    """(12 Dec, the realistic drawing: wiring-real.js) where a terminal is (its exit point, mm) and the way its wire leaves it, in the solve's world frame"""
    out = {}
    for key, name in (('at', 'at'), ('dir', 'dir')):
        v = pin.get(key)
        if isinstance(v, (list, tuple)) and len(v) == 3 and all(isinstance(x, (int, float)) for x in v):
            out[name] = [round(float(x), 2 if key == 'at' else 3) for x in v]
    return out


def model(result, tag, model_ids=None, energy=None, wiring_parts=None, design=None):
    """the electrical model of one solve (see the module's words). model_ids: the CAD model's part ids (a component with the same id
    is that part in 3D, else the wiring chapter's box 'wiring:<tag>:<id>'); None leaves the 3D ids to the page (a model served on
    its own, wiring.js maps them). energy: the plan's energy spec (its sources, the bench steps); wiring_parts: {CAD id: name} of the
    model's own wire solids (each one stands for the solve's wire of the same name or id 'w_<wire>')."""
    mapped = model_ids is not None
    model_ids = set(model_ids or ())
    parts = result.get('parts') or {}
    cuts = [row for row in result.get('cut_list') or [] if row.get('status', 'routed') == 'routed']
    routed = {k for k, w in (result.get('wires') or {}).items() if w.get('status') == 'routed'}
    names, gaps = {}, []
    for st in result.get('steps') or []:
        if st.get('kind') == 'place' and st.get('part'):
            names[st['part']] = st.get('name') or st['part']
    labels = {}
    for row in cuts:
        for ref, end_name in ((row.get('frm'), row.get('frm_name')), (row.get('to'), row.get('to_name'))):
            cid, _, pin = str(ref).partition('.')
            got = _strip_label(end_name, ((parts.get(cid) or {}).get('pins') or {}).get(pin, {}).get('label'))
            if got:
                labels.setdefault(cid, got)
    comps = {}
    own = (design or {}).get('components') or {}
    for cid, row in sorted(parts.items()):
        pins = row.get('pins') or {}
        if not pins:
            continue          # (a part with no terminal is not an electrical component: a holder's cap)
        mine = own.get(cid) or {}
        name = row.get('name') or names.get(cid) or mine.get('name') or cid
        label = row.get('label') or mine.get('label') or labels.get(cid) or (_head(name).upper() if 0 < len(_head(name)) <= 18 else None)
        if not label:
            label = cid.upper()
            gaps.append('%s: no label in the data (its id is shown)' % cid)
        kind = kind_of(name, row.get('role') or mine.get('role'))
        cad = row.get('cad') if row.get('cad') in model_ids else cid if cid in model_ids else None          # (12 Dec, NEXT 5.1) the CAD id the solve names (wiring_guide.chapter)
        comps[cid] = dict(id=cid, part=(cad or 'wiring:%s:%s' % (tag, cid)) if mapped else None, label=label, name=str(name), kind=kind,
                          terminals=[dict(id=p, label=str(v.get('label') or p), sign=polarity(v.get('label')), **_place(v)) for p, v in sorted(pins.items())],
                          box=[[round(float(x), 2) for x in c] for c in row['box']] if row.get('box') else None)
        if kind == 'fuse':
            comps[cid]['rating'] = rating_of(name)
            if not comps[cid]['rating']:
                gaps.append('%s: its rating is not stated in its name' % label)
    by_name = {}
    for pid, nm in (wiring_parts or {}).items():
        by_name.setdefault(' '.join(str(nm).split()).lower(), pid)
    wires = []
    for row in cuts:
        wid = row['id']
        if wid not in routed:
            continue
        (ca, _, ta), (cb, _, tb) = str(row['frm']).partition('.'), str(row['to']).partition('.')
        if ca not in comps or cb not in comps:
            gaps.append('%s: an end is not a component of the solve' % wid)
            continue
        spec = str(row.get('spec') or '')
        phrases = _phrases(spec)
        ends = []
        for cid, pin in ((ca, ta), (cb, tb)):
            info = (parts[cid].get('pins') or {}).get(pin, {})
            connector, joint = _end(comps[cid], info, spec, phrases)
            ends.append(dict(c=cid, t=pin, label=str(info.get('label') or pin), sign=polarity(info.get('label')), connector=connector, joint=joint))
            if not joint:
                gaps.append('%s at %s %s: the joint is not stated' % (wid, comps[cid]['label'], info.get('label') or pin))
        conductors = re.match(r'\s*(\d+)\s*x\s', str(row.get('gauge') or ''))
        cad = ('w_' + wid) if ('w_' + wid) in (wiring_parts or {}) else by_name.get(' '.join(str(row.get('name') or '').split()).lower())
        rgb = _colour(row.get('color'))
        pts = (result.get('wires') or {}).get(wid, {}).get('points') or []
        wires.append(dict(id=wid, part='wire:%s:%s' % (tag, wid), cad=cad, tag=row.get('tag') or wid, name=str(row.get('name') or ''),
                          a=ends[0], b=ends[1], gauge=str(row.get('gauge') or ''), colour=str(row.get('color') or ''),
                          hex='#%02x%02x%02x' % tuple(int(round(255 * c)) for c in rgb), cutMm=row.get('cut_mm'), routeMm=row.get('route_mm'),
                          currentA=row.get('current_A'), lead=bool(row.get('factory_lead')), through=row.get('through_mm'), spec=spec, odMm=row.get('od_mm'),
                          conductors=int(conductors.group(1)) if conductors else 1,
                          route=[[round(float(v), 2) for v in pts[0]], [round(float(v), 2) for v in pts[-1]]] if len(pts) >= 2 else None))          # (its route's two ends: a page checks it drew this solve)
        if not row.get('gauge'):
            gaps.append('%s: no gauge' % wid)
        if not row.get('color'):
            gaps.append('%s: no colour' % wid)
        if ends[0]['sign'] and ends[1]['sign'] and ends[0]['sign'] != ends[1]['sign']:
            gaps.append('%s joins %s to %s: check the polarity' % (wid, ends[0]['sign'], ends[1]['sign']))
    # parts that plug into another part's terminal with no wire: an unwired terminal point inside (or on) another part's box
    wired = {(w[e]['c'], w[e]['t']) for w in wires for e in ('a', 'b')}
    links = []
    for cid, row in sorted(parts.items()):
        if cid not in comps:
            continue
        for pin, info in sorted((row.get('pins') or {}).items()):
            if (cid, pin) in wired or not info.get('at'):
                continue
            for other, orow in sorted(parts.items()):
                if other == cid or other not in comps or not orow.get('box'):
                    continue
                lo, hi = orow['box']
                if all(lo[k] - .5 <= info['at'][k] <= hi[k] + .5 for k in range(3)):
                    links.append(dict(a=dict(c=cid, t=pin), b=dict(c=other), kind='mated'))
                    break
    for t in comps.values():
        for term in t['terminals']:
            term['wired'] = (t['id'], term['id']) in wired or any(l['a']['c'] == t['id'] and l['a']['t'] == term['id'] for l in links)
    # circuits
    def text(e):
        c = comps[e['c']]
        return ' '.join([c['label'], c['name'], e['label']])
    passes = {cid for cid, c in comps.items() if c['kind'] == 'fuse' and len(c['terminals']) == 2}
    def through_fuse(w):
        return [comps[e['c']] for e in (w['a'], w['b']) if e['c'] in passes]
    for w in wires:
        ends = (w['a'], w['b'])
        if any(re.search(r'\bphase\b', e['label'], re.I) for e in ends):
            w['circuit'] = 'phases'
        elif any(re.search(r'\bcharg\w*|\bchg\b', text(e), re.I) for e in ends):
            w['circuit'] = 'charge'
        elif (w.get('currentA') or 0) > 0:          # (a current stated for it: it carries the load)
            w['circuit'] = 'power'
        elif through_fuse(w):
            w['circuit'] = 'feed'
        else:
            w['circuit'] = 'signal'
    # a fused feed takes its load's name: through the fuse, the far end that is not a fuse, a switch or a connector
    for w in wires:
        if w['circuit'] != 'feed':
            continue
        seen, todo, load = {w['id']}, [w], None
        while todo and not load:
            x = todo.pop()
            for e in (x['a'], x['b']):
                c = comps[e['c']]
                if c['kind'] not in ('fuse', 'switch', 'connector', 'source') and x['circuit'] == 'feed':
                    load = c
                    break
                if e['c'] in passes:
                    for y in wires:
                        if y['id'] not in seen and e['c'] in (y['a']['c'], y['b']['c']):
                            seen.add(y['id'])
                            todo.append(y)
        w['feed'] = load['id'] if load else None
    circuits = []
    for cid, name in CIRCUITS.items():
        members = [w for w in wires if w['circuit'] == cid]
        if not members:
            continue
        if cid == 'feed':
            for load in sorted({w['feed'] for w in members}, key=str):
                ids = [w['id'] for w in members if w['feed'] == load]
                circuits.append(dict(id='feed' if load is None else 'feed:' + load, kind='feed',
                                     name=(comps[load]['label'].capitalize() + ' feed') if load else name, wires=ids))
                for w in members:
                    if w['feed'] == load:
                        w['circuit'] = circuits[-1]['id']
        else:
            circuits.append(dict(id=cid, kind=cid, name=name, wires=[w['id'] for w in members]))
    for w in wires:
        w['make'] = _make(w, comps)
        w.pop('feed', None)
    src = set((energy or {}).get('source') or [c for c, v in comps.items() if v['kind'] == 'source'])
    for w in wires:
        w['bench'] = bool(src & {w['a']['c'], w['b']['c']}) and bool((energy or {}).get('source'))          # (a source's own leads: made on the bench, the source out)
    return dict(version=1, tag=tag, name=result.get('name', ''), key=result.get('key'), ok=bool(result.get('ok')),
                components=list(comps.values()), wires=wires, links=links, circuits=circuits, sources=sorted(src & set(comps)),
                gaps=list(dict.fromkeys(gaps)))


OUT = Path(__file__).resolve().parents[1] / 'out' / 'wiring'


def for_source(source, tag):
    """(the dashboard's /api/wiring/electrical, for a board page built before this module) the model of a solve folder under v10/out/wiring,
    without the page's 3D ids (wiring.js maps them and checks each wire's route ends against what it drew); None for any other folder"""
    folder = _resolve(str(source or '')).resolve()
    if folder.parent != OUT.resolve() or not re.fullmatch(r'[\w-]{1,40}', str(tag or '')):
        return None
    result = _load(folder)
    return model(result, tag, design=load_design(folder)) if result else None


if __name__ == '__main__':          # python3 wiring_model.py <solve folder> [tag]: the model's summary and its gaps
    import sys
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / 'out' / 'wiring' / 'mine')
    m = model(_load(folder) or {}, sys.argv[2] if len(sys.argv) > 2 else folder.name, design=load_design(folder))
    for c in m['components']:
        print('%-12s %-11s %-8s %s' % (c['id'], c['kind'], c.get('rating') or '', c['label']))
    for w in m['wires']:
        print('%-5s %-8s %-12s %-6s %5s  %s %s -> %s %s  [%s | %s]' % (w['id'], w['circuit'], w['gauge'], w['colour'], w['cutMm'], w['a']['c'], w['a']['t'], w['b']['c'], w['b']['t'],
                                                                     w['a']['connector'], w['b']['connector']))
    print('links', m['links'])
    print('circuits', [(c['id'], c['name'], len(c['wires'])) for c in m['circuits']])
    print('gaps', json.dumps(m['gaps'], indent=1))
