"""wiring_guide.py - the wiring chapter of an assembly guide, from a wiring solve (the v10/wiring package's result.json).

Generic for every project. A board kit (out/wiring/<kit>/) or a project revision (reviews/<pid>/<rev>/wiring/) whose solve
folder holds a result.json gets one guide step per 'place' or 'wire' entry of the solve's 'steps', in the solver's
buildable order. Each wire is a tube along its exact straight runs and bends (every corner filleted with its solved
radius, as wiring.geometry.sections rebuilds it), in its colour, with its tag, its clip points and its two terminations.
A wiring part that the CAD model also has (the same id) is that CAD part; any other is drawn as the solved box.

make_story (assembly_story.py) inserts the chapter; the viewer (review8.js) and the PDF (assembly_pdf.py) draw it from
the same centre lines, so the screen and the print show the same wire."""
import json
import math
import re
from pathlib import Path

import numpy as np

COLOURS = {                     # wire insulation colours (IEC 60757 names and the usual words for them), linear-ish RGB 0..1
    'black': (.10, .10, .11), 'brown': (.42, .25, .13), 'red': (.80, .12, .11), 'orange': (.95, .48, .09),
    'yellow': (.95, .80, .10), 'green': (.10, .55, .24), 'blue': (.10, .32, .78), 'violet': (.50, .24, .66),
    'purple': (.50, .24, .66), 'grey': (.55, .56, .58), 'gray': (.55, .56, .58), 'white': (.93, .93, .91),
    'pink': (.95, .55, .70), 'turquoise': (.10, .70, .72), 'tan': (.80, .66, .45)}
PART_COLOUR = (.36, .40, .44)   # a wiring part the CAD model does not have: a neutral box


def colour(name, default=(.55, .56, .58)):
    """'red', 'green/yellow', '#2a7a3a' or (r, g, b) as RGB 0..1; a two-colour name takes its first colour"""
    if isinstance(name, (list, tuple)) and len(name) == 3:
        return tuple(float(v) for v in name)
    text = str(name or '').strip().lower()
    if len(text) == 7 and text.startswith('#'):
        try:
            return tuple(int(text[i:i + 2], 16) / 255 for i in (1, 3, 5))
        except ValueError:
            return default
    for word in text.replace('-', '/').replace(' ', '/').split('/'):
        if word in COLOURS:
            return COLOURS[word]
    return default


V10 = Path(__file__).resolve().parents[1]


def source(folder):
    """how a plan names a solve folder: relative to v10/ when it is inside (a published page carries no local paths)"""
    folder = Path(folder).resolve()
    try:
        return str(folder.relative_to(V10))
    except ValueError:
        return str(folder)


def resolve(name):
    return Path(name) if Path(name).is_absolute() else V10 / name


def load(folder):
    """the solve in folder (its result.json), or None when there is none or it placed nothing"""
    file = Path(folder) / 'result.json'
    if not file.is_file():
        return None
    try:
        result = json.loads(file.read_text())
    except (OSError, ValueError):
        return None
    if not isinstance(result, dict) or not result.get('steps'):
        return None
    return result


def centreline(points, radii, arc_step=math.radians(12)):
    """the wire's centre line: the straight runs between corners, each corner a circular arc of its solved radius (corner i
    has radii[i - 1], as in wiring.geometry.sections), in steps of at most 12 degrees. A corner with no turn or no radius
    stays a point. Straight runs need only their ends."""
    P = np.asarray(points, float)
    if len(P) < 3:
        return P.copy()
    out = [P[0]]
    for i in range(1, len(P) - 1):
        a, b = P[i] - P[i - 1], P[i + 1] - P[i]
        la, lb = np.linalg.norm(a), np.linalg.norm(b)
        if la < 1e-9 or lb < 1e-9:
            continue
        a, b = a / la, b / lb
        turn = math.acos(max(-1.0, min(1.0, float(a @ b))))
        r = float(radii[i - 1]) if i - 1 < len(radii) else 0.0
        if turn < 1e-6 or r <= 0:
            out.append(P[i])
            continue
        t = r * math.tan(turn / 2)
        start = P[i] - t * a
        inward = b - a * (a @ b)
        inward /= np.linalg.norm(inward)
        centre = start + r * inward
        n = max(2, math.ceil(turn / arc_step))
        for j in range(n + 1):
            phi = turn * j / n
            out.append(centre + r * (-math.cos(phi) * inward + math.sin(phi) * a))
    out.append(P[-1])
    return np.array(out)


def length(line):
    line = np.asarray(line, float)
    return float(np.linalg.norm(np.diff(line, axis=0), axis=1).sum()) if len(line) > 1 else 0.0


def tube(line, radius, sides=10):
    """(vertices, triangles) of a closed tube of the given radius along a centre line (parallel-transported rings)"""
    P = np.asarray(line, float)
    keep = np.r_[True, np.linalg.norm(np.diff(P, axis=0), axis=1) > 1e-6]
    P = P[keep]
    if len(P) < 2:
        return np.zeros((0, 3)), np.zeros((0, 3), int)
    d = np.diff(P, axis=0)
    d /= np.linalg.norm(d, axis=1)[:, None]
    T = np.vstack([d[:1], d[:-1] + d[1:], d[-1:]])
    T /= np.maximum(np.linalg.norm(T, axis=1), 1e-12)[:, None]
    seed = np.array([1.0, 0, 0]) if abs(T[0][0]) < .9 else np.array([0, 1.0, 0])
    normal = np.cross(T[0], seed)
    normal /= np.linalg.norm(normal)
    angles = np.linspace(0, 2 * math.pi, sides, endpoint=False)
    rings = []
    for k, t in enumerate(T):
        if k:
            normal = normal - t * (normal @ t)
            normal /= max(np.linalg.norm(normal), 1e-12)
        side = np.cross(t, normal)
        rings.append(P[k] + radius * (np.cos(angles)[:, None] * normal + np.sin(angles)[:, None] * side))
    V = np.vstack(rings + [P[:1], P[-1:]])
    F = []
    for k in range(len(P) - 1):
        for j in range(sides):
            a, b = k * sides + j, k * sides + (j + 1) % sides
            F += [[a, b, b + sides], [a, b + sides, a + sides]]
    first, last = len(P) * sides, len(P) * sides + 1
    for j in range(sides):
        F.append([first, (j + 1) % sides, j])
        e = (len(P) - 1) * sides
        F.append([last, e + j, e + (j + 1) % sides])
    return V, np.array(F, int)


def box(lo, hi):
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    V = np.array([[(hi if i & 1 else lo)[0], (hi if i & 2 else lo)[1], (hi if i & 4 else lo)[2]] for i in range(8)])
    F = np.array([[0, 2, 3], [0, 3, 1], [4, 5, 7], [4, 7, 6], [0, 1, 5], [0, 5, 4], [2, 6, 7], [2, 7, 3], [0, 4, 6], [0, 6, 2],
                  [1, 3, 7], [1, 7, 5]])
    return V, F


def _sentence(text):
    text = ' '.join(str(text or '').split())
    return text if not text or text[-1] in '.!?' else text + '.'


def _noun(name):
    """(10 Dec) an item's name as the noun after 'Place the': no article of its own ('the switch's button plug' printed 'Place the the ...'),
    and an order line's description cut at its colon ('Main fuse: Optifuse LPX-01B-8R ...' -> 'Main fuse'; the full name goes to the step's specs)"""
    text = ' '.join(str(name or '').split())
    text = re.sub(r'^(the|a|an)\s+', '', text, flags=re.I)
    return text.split(':', 1)[0].strip() or text


def electrical_order(steps, energy):
    """(10 Dec) a solve's buildable order is a layering order (a wire after the wires it lies on), not an electrical one: its pack leads came
    in the middle of the harness, soldered next to each other with the pack in the bay and its connector mated. With an energy spec (the
    plan's: which parts are the energy source, and the words) the chapter becomes an electrical sequence:
      1. a first step: the source stays out of the board and unconnected while the harness is made (never solder or crimp with it connected);
      2. every step that does not touch the source, in the solver's order;
      3. the bench steps the plan adds (a lead of the source's that nothing uses, insulated);
      4. the source's own wires, in the solver's order, each one lead at a time (and under the wires already laid over its route);
      5. the fuses fitted, then a meter check that sees through them; 6. the source placed last, its disconnect plugged in at that moment.
    A step of kind 'check' has no parts of its own (ids []), only words."""
    src = set(energy.get('source') or [])
    check = lambda d: dict(kind='check', ids=[], wire=None, lies_on=[], part=None, text=_sentence(d['text']), action=d['action'],
                           caption=_sentence(d['text']), notes=[], specs=[], wiring=dict(kind='check'))
    texts = energy.get('texts') or {}
    out, live, last = [], [], []
    for st in steps:
        st = dict(st)
        if st['kind'] == 'place' and st['part'] in src:
            if energy.get('connect'):
                st.update(text=_sentence(energy['connect']), caption=_sentence(energy['connect']),
                          action=energy.get('connect_action') or 'Connect the source last')
            last.append(st)
        elif st['kind'] == 'wire' and src & set(st.get('cids') or []):
            live.append(st)
        else:
            if st['kind'] == 'place' and st['part'] in texts:
                st.update(text=_sentence(texts[st['part']]), caption=_sentence(texts[st['part']]))
            out.append(st)
    for st in live:
        # the source is not in its place yet when its own leads are joined (it goes in last): its wires are drawn on their routes without it
        st['ids'] = [k for k in st['ids'] if k not in src and k.split(':')[-1] not in src]
        hold = (energy.get('hold') or {}).get(st['wiring'].get('label'))          # (a joint that must never be made with the source in place)
        if hold:
            st['hold'] = _sentence(hold)
        over = [o['wiring']['label'] for o in out if o['kind'] == 'wire' and st['wire'] in o['lies_on']]
        lead = _sentence(energy.get('live') or '')
        st['text'] = ' '.join(x for x in (lead, st['text']) if x)
        if over:          # (fitted earlier, they lie on its route: it goes under them)
            st['notes'] = st['notes'] + ['%s lie%s on its route: lift %s aside and lay %s back over it.' % (' and '.join(over), 's' if len(over) == 1 else '',
                                                                                                         'it' if len(over) == 1 else 'them', 'it' if len(over) == 1 else 'them')]
        st['caption'] = ' '.join([st['text']] + st['notes'][:1])
    first = [check(energy['start'])] if energy.get('start') else []
    bench = [check(b) for b in energy.get('bench') or []]
    # (10 Dec, final fix round) the fuses go in before the meter check (the source still out and unconnected): with empty holders the check sees only
    # the leads up to them, and a short past a fuse would first show when the source is connected
    fuses = [check(energy['fuses'])] if energy.get('fuses') else []
    meter = [check(energy['meter'])] if energy.get('meter') else []
    return first + out + bench + live + fuses + meter + last


def chapter(result, tag, model_ids, energy=None):
    """the wiring chapter of one solve, as data: dict(title, steps=[...], wires={...}, boxes={...}, meshes={...}).

    result: the solve (result.json). tag: a short name that keeps this solve's wires apart from another's (a kit).
    model_ids: the CAD model's part ids; a wiring part with the same id is that part and is not redrawn.
    energy: (10 Dec) the plan's energy spec: the steps then follow an electrical sequence (electrical_order), else the solver's order.
    Each step: dict(kind, ids (shown solid: the part placed, or the wire and the parts at its ends), wire, lies_on, text,
    action, caption, specs, notes, wiring (what the viewer and the PDF mark)). meshes: {id: (vertices, triangles, rgb 0..255)}
    for every wire tube and every box drawn in place of a part the model does not have."""
    model_ids = set(model_ids)
    parts = result.get('parts', {})
    wires = result.get('wires', {})
    cuts = {row.get('id'): row for row in result.get('cut_list', [])}

    def part_id(cid):          # (12 Dec, NEXT 5.1) a part whose solve names its CAD id ('cad': a kit whose model names it otherwise) is that CAD part
        cad = (parts.get(cid) or {}).get('cad')
        return cad if cad in model_ids else cid if cid in model_ids else 'wiring:%s:%s' % (tag, cid)

    def wire_id(wid):
        return 'wire:%s:%s' % (tag, wid)

    boxes, meshes, data = {}, {}, {}
    for cid, row in sorted(parts.items()):
        if part_id(cid) in model_ids or not row.get('box'):
            continue
        pid = part_id(cid)
        V, F = box(*row['box'])
        meshes[pid] = (V, F, np.asarray(PART_COLOUR) * 255)
        boxes[pid] = dict(id=cid, box=np.round(row['box'], 2).tolist(), color=list(PART_COLOUR))
    for wid, row in sorted(wires.items()):
        if row.get('status') != 'routed' or len(row.get('points') or []) < 2:
            continue
        line = centreline(row['points'], row.get('radii') or [])
        rgb = colour(row.get('color') or cuts.get(wid, {}).get('color'))
        radius = max(.3, float(row.get('od_mm') or cuts.get(wid, {}).get('od_mm') or 2.0) / 2)
        V, F = tube(line, radius)
        meshes[wire_id(wid)] = (V, F, np.asarray(rgb) * 255)
        data[wire_id(wid)] = dict(id=wid, color=[round(c, 3) for c in rgb], r=round(radius, 3),
                                  pts=np.round(line, 2).ravel().tolist(), length=round(length(line), 1))
    names = {}
    for cid, row in parts.items():
        names[cid] = row.get('label') or row.get('name') or cid
    steps = []
    fitted = []
    for step in result.get('steps', []):
        kind = step.get('kind')
        if kind == 'place':
            cid = step.get('part')
            if cid not in parts:
                continue
            name = step.get('name') or names.get(cid, cid)
            noun = _noun(name)
            on = step.get('on')
            text = 'Place the %s%s.' % (noun, ' on the ' + str(on).replace('_', ' ') if on else '')
            how = _sentence(step.get('how'))
            note = _sentence(step.get('note'))
            short = re.sub(r'\s*\([^)]*\)', '', noun).strip(' ,') or cid
            steps.append(dict(kind='place', ids=[part_id(cid)], part=cid, text=text, action='Place the ' + short,
                              caption=' '.join(x for x in (text, how) if x), notes=[x for x in (how, note) if x],
                              specs=[str(name)] if str(name).strip() and _noun(name) != str(name).strip() and ':' in str(name) else [],
                              wiring=dict(kind='place', part=part_id(cid), box=parts[cid].get('box'))))
            continue
        if kind != 'wire':
            continue
        wid = step.get('wire')
        pseudo = wire_id(wid)
        if pseudo not in data:
            continue
        row = wires[wid]
        cut = cuts.get(wid, {})
        frm, to = str(step.get('frm', '')), str(step.get('to', ''))
        ends = []
        for ref in (frm, to):
            cid, _, pin = ref.partition('.')
            info = parts.get(cid, {}).get('pins', {}).get(pin, {})
            ends.append(dict(part=part_id(cid), pin=pin, at=info.get('at'), dir=info.get('dir'),
                             name=cut.get('frm_name' if ref == frm else 'to_name') or ('%s %s' % (names.get(cid, cid), info.get('label') or pin))))
        if not ends[0]['at'] or not ends[1]['at']:
            pts = row['points']
            ends[0]['at'] = ends[0]['at'] or pts[0]
            ends[1]['at'] = ends[1]['at'] or pts[-1]
        terminations = list(step.get('terminations') or [])
        label = step.get('label') or wid
        colour_name = step.get('color') or row.get('color') or cut.get('color') or ''
        gauge = step.get('gauge') or cut.get('gauge') or ''
        cut_mm = cut.get('cut_mm')
        text = 'Fit wire %s (%s): from %s to %s.' % (label, ' '.join(x for x in (colour_name, gauge) if x) or 'wire', ends[0]['name'], ends[1]['name'])
        lies = [x for x in step.get('lies_on') or [] if wire_id(x) in data]
        clips = [c for c in step.get('clips') or [] if c.get('at')]
        notes = []
        lead = bool(cut.get('factory_lead'))
        # (integration, 11 Dec) a conductor that runs on past the in-line item at this wire's end (the cut list's 'through': W13's and W15c's black) is cut as ONE piece:
        #   the step says so, or the steps cut the black short at the fuse (hardware new problem: W15b's - about 50 mm short)
        thru = re.search(r'(the [+-] \([^)]*\)): ONE piece of (\d+) mm from (\w+) past (.+?) through (\w+) to its end', cut.get('spec') or '') if cut.get('through_mm') else None
        if lead:
            notes.append('A factory lead%s: route it as shown, do not cut it.' % (' (%g mm)' % cut_mm if cut_mm else ''))
        elif cut_mm and thru and thru.group(3) == wid:
            notes.append('Cut it to %g mm and mark it with its tag "%s", except %s: ONE piece of %s mm that runs on past %s as %s; leave its end free.' % (
                cut_mm, cut.get('tag') or label, thru.group(1), thru.group(2), thru.group(4), thru.group(5)))
        elif cut_mm and thru:
            notes.append('Cut it to %g mm and mark it with its tag "%s"; %s is the piece already run on from %s past %s.' % (cut_mm, cut.get('tag') or label, thru.group(1), thru.group(3), thru.group(4)))
        elif cut_mm and re.search(r"own [\w ]*lead \((\d+) mm\), soldered to (the [^,;]+ lead)", cut.get('spec') or ''):
            # (integration, 11 Dec; electrical new problem, W4: 'Cut it to 190 mm' for two factory leads joined end to end) the step says which lead gives the rest
            sp_ = re.search(r"(the [^,;]*?own [\w ]*lead) \((\d+) mm\), soldered to (the [^,;]+ lead)", cut['spec'])
            have_ = float(sp_.group(2)) if sp_ else 0.0
            notes.append('Two leads soldered end to end: %s (%s mm) and %s. Cut %s so the two make %g mm together (%g mm of it), solder them and shrink heat shrink over the joint; mark it with its tag "%s".' % (
                sp_.group(1), sp_.group(2), sp_.group(3), sp_.group(3), cut_mm, max(0.0, cut_mm - have_), cut.get('tag') or label) if sp_ else 'Cut it to %g mm and mark it with its tag "%s".' % (cut_mm, cut.get('tag') or label))
        elif cut_mm and 'if long' in (cut.get('spec') or '') and cut.get('route_mm'):
            # (integration, 11 Dec; the order lane's W8c handoff) a part's own lead that keeps its factory end (the HD75's phase leads with their bullets): its cut length adds
            #   15 mm for two new ends, so a lead shorter than it still reaches; 'cut it to 140 mm' read as too short for a 125 mm lead
            notes.append('Its own lead: longer than %g mm, cut it to %g mm and solder its end on again; shorter, use it as it is (it needs %g mm: its route plus 5 %%). Mark it with its tag "%s".' % (
                cut_mm, cut_mm, math.ceil(float(cut['route_mm']) * 1.05), cut.get('tag') or label))
        elif cut_mm:
            notes.append('Cut it to %g mm and mark it with its tag "%s".' % (cut_mm, cut.get('tag') or label))
        # (11 Dec; hardware: W15c's step gave no length for the charge fuse holder's own in lead) a holder's lead kept as a stub for the joint to the thinner wire that runs the route
        stub=re.search(r"soldered end to end to (the fuse holder's own [\w ]+? lead), that lead cut to (\d+) mm from the holder", cut.get('spec') or '')
        if stub:          # (with the cut: the card prints the step's text and its first note only)
            words_ = 'Cut %s to %s mm from the holder and solder this wire\'s red to it end to end, heat shrink over the joint.' % (stub.group(1), stub.group(2))
            if notes: notes[0] = notes[0] + ' ' + words_
            else: notes.append(words_)
        if terminations:
            notes.append('Ends: %s at %s; %s at %s.' % (terminations[0], ends[0]['name'], terminations[-1], ends[1]['name']))
        if lies:
            notes.append('It lies on %s: fit %s first.' % (', '.join(lies), 'that wire' if len(lies) == 1 else 'those wires'))
        if clips:
            notes.append('Press it into its %d clip%s on the carrier.' % (len(clips), '' if len(clips) == 1 else 's'))
        if row.get('min_bend_mm') or cut.get('min_bend_mm'):
            notes.append('Bend it no tighter than %g mm radius.' % (cut.get('min_bend_mm') or row.get('min_bend_mm')))
        line = np.asarray(data[pseudo]['pts'], float).reshape(-1, 3)
        run = np.r_[0, np.cumsum(np.linalg.norm(np.diff(line, axis=0), axis=1))]
        mid = [float(np.interp(run[-1] / 2, run, line[:, k])) for k in range(3)]
        ids = [pseudo] + [e['part'] for e in ends if e['part'] in model_ids or e['part'] in boxes]
        steps.append(dict(kind='wire', ids=list(dict.fromkeys(ids)), wire=pseudo, lies_on=[wire_id(x) for x in lies],
                          cids=[frm.partition('.')[0], to.partition('.')[0]],          # (10 Dec) the parts at its two ends: an electrical sequence needs them
                          text=text, action='Wire %s · %s → %s' % (label, ends[0]['name'], ends[1]['name']),
                          caption=' '.join([text] + notes[:1]), notes=notes,
                          specs=[x for x in (gauge, colour_name, ('lead %g mm' if lead else 'cut %g mm') % cut_mm if cut_mm else '', cut.get('tag') or '') if x],
                          wiring=dict(kind='wire', wire=pseudo, label=label, tag=cut.get('tag') or label,
                                      color='#%02x%02x%02x' % tuple(int(round(255 * c)) for c in colour(colour_name)),
                                      ends=[dict(at=np.round(e['at'], 2).tolist(), dir=e['dir'], name=e['name'], part=e['part']) for e in ends],
                                      terminations=terminations, clips=[np.round(c['at'], 2).tolist() for c in clips],
                                      cut=cut_mm, gauge=gauge, mid=[round(v, 2) for v in mid])))
        fitted.append(pseudo)
    if energy:
        steps = electrical_order(steps, energy)
    files = {k: v for k, v in (result.get('files') or {}).items() if isinstance(v, str)}
    return dict(title='Wiring', name=result.get('name', ''), steps=steps, wires=data, boxes=boxes, meshes=meshes, files=files,
                notes=list((energy or {}).get('notes') or []),
                failed=list((result.get('audit') or {}).get('failed') or []), ok=bool(result.get('ok')),
                items=[dict(qty=1, name=' · '.join(x for x in (row.get('tag') or row.get('id'), row.get('color'), 'cut %g mm' % row['cut_mm']) if x))
                       for row in result.get('cut_list', []) if row.get('cut_mm') and not row.get('factory_lead') and row.get('status', 'routed') == 'routed'])


def meshes_of(story):
    """{id: (vertices, triangles, rgb 0..255)} of every wire tube and part box a story's wiring chapters draw (for the PDF)"""
    out = {}
    for spec in (story.get('wiring') or {}).values():
        for pid, row in spec.get('wires', {}).items():
            if pid in out:
                continue
            V, F = tube(np.asarray(row['pts'], float).reshape(-1, 3), row['r'])
            out[pid] = (V, F, np.asarray(row['color']) * 255)
        for pid, row in spec.get('boxes', {}).items():
            if pid not in out:
                V, F = box(*row['box'])
                out[pid] = (V, F, np.asarray(row['color']) * 255)
    return out


def package(story, folder):
    """copy each wiring solve's schematic, cut list and carrier next to the other order files, as <tag>-<file> (the page links them)"""
    import shutil
    done = set()
    for spec in (story.get('wiring') or {}).values():
        if spec['tag'] in done:
            continue
        done.add(spec['tag'])
        source = resolve(spec.get('source', ''))
        for name in spec.get('files', {}).values():
            if (source / name).is_file() and not name.startswith('.') and '/' not in name:
                Path(folder).mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source / name, Path(folder) / ('%s-%s' % (spec['tag'], name)))


def summary(folder):
    """the BOM's view of a solve: every routed wire to cut (tag, ends, gauge, colour, cut length) and the files"""
    result = load(folder)
    if not result:
        return None
    rows = [dict(id=row.get('id'), tag=row.get('tag') or row.get('id'), frm=row.get('frm_name') or row.get('frm'), to=row.get('to_name') or row.get('to'),
                 gauge=row.get('gauge') or '', color=row.get('color') or '', cutMm=row.get('cut_mm'), lead=bool(row.get('factory_lead')),
                 hex='#%02x%02x%02x' % tuple(int(round(255 * c)) for c in colour(row.get('color'))))
            for row in result.get('cut_list', []) if row.get('status', 'routed') == 'routed']
    return dict(name=result.get('name', ''), ok=bool(result.get('ok')), failed=list((result.get('audit') or {}).get('failed') or []),
                files={k: v for k, v in (result.get('files') or {}).items() if isinstance(v, str) and '/' not in v}, cutList=rows)
