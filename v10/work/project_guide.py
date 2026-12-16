"""The assembly guide a project agent authors (10 Dec 2026): the order of its chapters (a station each: the part everything in it is
fitted to) and steps, the text of every step (what to do, which fastener, which tool, the torque when known) and how to hold or
clamp a part meanwhile. It is saved in the CAD revision (cad_history.commit {"guide": ...}) and travels with later revisions.
project_assembly builds the illustrated guide (viewer and PDF) in that order with that text, and still checks every step on the CAD:
a part goes in only after what it sits on, along a clear path, with a tool that reaches (the planner's insertion and tool-access
checks, on the authored order). A reference object is never installed: it is a station that is already there, or context."""
import projects as P

LIMITS = dict(chapters=60, steps=80, parts=40)
STEP_FIELDS = ('parts', 'text', 'title', 'fastener', 'tool', 'torqueNm', 'hold')
HELP = ('guide: {"chapters":[{"title", "base": the part the chapter fits everything to (a reference such as the owner\'s handlebar is '
        'already there), "steps":[{"parts":[ids installed in this step], "text": what to do, optional "title" (a short heading), '
        '"fastener", "tool", "torqueNm", "hold" (how to hold or clamp it meanwhile)}]}]}. A chapter\'s base listed in a later step moves '
        'that prepared unit. null clears it (the planned order again).')
EXAMPLE = {'chapters': [
    {'title': 'Prepare the upper clamp', 'base': 'clamp-upper',
     'steps': [{'parts': ['nut-front', 'nut-rear'], 'text': 'Press an M5 nut into each hex pocket until it sits flush.', 'tool': 'flat-nose pliers'}]},
    {'title': 'Clamp it to the handlebar', 'base': 'handlebar',
     'steps': [{'parts': ['clamp-upper'], 'text': 'Lay the upper clamp on the bar, nuts facing down.', 'hold': 'Hold it on the bar by hand.'},
               {'parts': ['clamp-lower'], 'text': 'Close the lower half under the bar.', 'hold': 'Hold both halves closed.'},
               {'parts': ['screw-front', 'screw-rear'], 'text': 'Drive both M5x40 screws through the lower half into the nuts, alternating, until the '
                'halves meet.', 'fastener': 'ISO 4762 M5x40 A2-70', 'tool': '4 mm hex key', 'torqueNm': 4}]}]}


def _text(value, limit, label, required=False):
    if value is None and not required:
        return None
    return P.clean(value, limit, label)


def validate(guide, parts):
    """the saved form of an authored guide (None clears it); ValueError names the first problem"""
    import project_rules
    if guide is None or guide == {} or guide == [] or (isinstance(guide, dict) and guide.get('chapters') == []):
        return None
    if not isinstance(guide, dict) or set(guide) - {'chapters'} or not isinstance(guide.get('chapters'), list):
        raise ValueError(HELP)
    chapters = guide['chapters']
    if not 1 <= len(chapters) <= LIMITS['chapters']:
        raise ValueError('guide: 1 to %d chapters.' % LIMITS['chapters'])

    def solid(key, where):
        if not isinstance(key, str) or key not in parts:
            raise ValueError('%s: %s is not a component of this revision.' % (where, str(key)[:60]))
        if not parts[key].get('tip'):
            raise ValueError('%s: %s has no active solid in this revision.' % (where, key))
        return key

    out, placed = [], {}
    for n, chapter in enumerate(chapters, 1):
        where = 'chapter %d' % n
        if not isinstance(chapter, dict) or set(chapter) - {'title', 'base', 'steps'} or not isinstance(chapter.get('steps'), list):
            raise ValueError(where + ': ' + HELP)
        title = _text(chapter.get('title'), 120, 'a chapter title (%s)' % where, True)
        base = solid(chapter.get('base'), where + ' base')
        if not 1 <= len(chapter['steps']) <= LIMITS['steps']:
            raise ValueError('%s: 1 to %d steps.' % (where, LIMITS['steps']))
        steps = []
        for s, step in enumerate(chapter['steps'], 1):
            here = 'chapter %d step %d' % (n, s)
            if not isinstance(step, dict) or set(step) - set(STEP_FIELDS) or not isinstance(step.get('parts'), list):
                raise ValueError(here + ': ' + HELP)
            ids = step['parts']
            if not 1 <= len(ids) <= LIMITS['parts'] or len(set(map(str, ids))) != len(ids):
                raise ValueError('%s: parts, 1 to %d distinct component IDs.' % (here, LIMITS['parts']))
            for key in ids:
                solid(key, here)
                if project_rules.role(parts[key]) == 'reference':
                    raise ValueError('%s: %s is a reference object: it is never installed. Make it a chapter base (the station that is already '
                                     'there) or leave it out; it shows as context.' % (here, key))
                if key == base:
                    raise ValueError('%s: %s is this chapter\'s base: it is already in place.' % (here, key))
                if key in placed:
                    raise ValueError('%s: %s is already installed in %s.' % (here, key, placed[key]))
                placed[key] = here
            row = dict(parts=list(ids), text=_text(step.get('text'), 600, 'the step text (%s)' % here, True))
            for field, limit in (('title', 80), ('fastener', 160), ('tool', 120), ('hold', 300)):
                value = _text(step.get(field), limit, field + ' (' + here + ')')
                if value:
                    row[field] = value
            if step.get('torqueNm') is not None:
                torque = step['torqueNm']
                if type(torque) not in (int, float) or not 0 < torque <= 2000:
                    raise ValueError('%s: torqueNm, the tightening torque in N·m (more than 0, at most 2000).' % here)
                row['torqueNm'] = torque
            steps.append(row)
        out.append(dict(title=title, base=base, steps=steps))
    return dict(chapters=out)


def prerequisites(keys, parents, mates):
    """{part: the parts that must be in place before it}: what it sits on, its other receivers and its counterhold; a retainer waits
    for what it retains (the planner's rules)"""
    members = set(keys)
    need = {k: set() for k in members}
    for k in members:
        parent = parents.get(k)
        if parent in members:
            need[k].add(parent)
        contacts = mates.get(k, [])
        retainers = {m['retainedBy'] for m in contacts if m.get('retainedBy') in members}
        for target in retainers - {parent}:
            need[target].add(k)
        for m in contacts:
            hold = (m.get('counterhold') or {}).get('part')
            if hold in members:
                need[k].add(hold)
            if m.get('part') in members and m['part'] not in retainers:
                need[k].add(m['part'])
    return need


def stations(guide, keys, parents, inspect, *, mates, references, parts):
    """the authored chapters as the planner's stations, checked in the authored order: yields (station, [(unit, check, step, before)],
    chapter, start) where before is what is in place at the station, and start is a station that begins here"""
    members = set(keys)
    need = prerequisites(keys, parents, mates)
    name = lambda k: parts[k]['name']
    station_of, installed = {}, {}
    for n, chapter in enumerate(guide['chapters']):
        base = chapter['base']
        start = base not in station_of
        if start:
            station_of[base] = base
            installed[base] = [base]
        station = station_of[base]
        rows = []
        for s, step in enumerate(chapter['steps']):
            listed = [k for k in step['parts'] if k in members]
            meta = dict(step, key='%d.%d' % (n + 1, s + 1))
            for k in [k for k in listed if parents.get(k) not in listed]:
                if installed.get(k) and station_of.get(k) == k and k != station:
                    unit = [k] + [p for p in installed.pop(k) if p != k]          # (a unit prepared in an earlier chapter)
                else:
                    unit = [k]
                    for part in unit:
                        unit.extend(c for c in listed if parents.get(c) == part and c not in unit)
                here = installed[station]
                check = inspect(k, unit, set(here))
                absent = sorted(set().union(*(need.get(u, set()) for u in unit)) - set(here) - set(unit) - set(references))
                if absent:
                    check = dict(check, accessHold='Fit %s first: %s needs it in place. Reorder the authored guide.'
                                 % (', '.join(name(a) for a in absent), name(k)))
                rows.append((unit, check, meta, set(here)))
                here.extend(u for u in unit if u not in here)
                station_of.update(dict.fromkeys(unit, station))
        yield station, rows, chapter, start


def apply(op, step):
    """the authored words on a checked step: its text, heading, fastener, tool, torque and hold note"""
    op.update(authored=True, authoredStep=step['key'], text=step['text'])
    if step.get('title'):
        op['action'] = step['title']
    for field, key in (('fastener', 'fastener'), ('tool', 'authoredTool'), ('hold', 'holdNote')):
        if step.get(field):
            op[key] = step[field]
    if step.get('torqueNm') is not None:
        op['torqueNm'] = step['torqueNm']


def summary(db, pid, revision=None):
    """what the agent authors against: the parts (role, what each sits on), the saved guide, the rules and an example"""
    import cad_history as cad
    import project_rules
    rid, doc = cad.rev(db, pid, revision)
    rows = []
    for key, part in doc['parts'].items():
        if not part.get('tip'):
            continue
        primary = next((m['part'] for m in part.get('mates', []) if m.get('primary')), None)
        rows.append(dict(id=key, name=part['name'], role=project_rules.role(part),
                         sitsOn=primary or (part.get('placement') or {}).get('parent'),
                         receivers=[m['part'] for m in part.get('mates', []) if isinstance(m, dict) and m.get('part')]))
    return dict(revision=rid, guide=doc.get('guide'), parts=rows, example=EXAMPLE,
                rules=['Every installed part in exactly one step; a reference object (role reference) is never installed: make it a chapter base '
                       '(already there) or leave it out, it shows as a ghost.',
                       'A part goes in only after what it sits on and its other receivers; the guide is still checked on the CAD (clear path, '
                       'tool reach) and a step that fails shows a hold.',
                       'Write each step as one instruction a person can follow: what to do, which fastener, which tool, the torque when known, '
                       'and how to hold or clamp it meanwhile.'],
                format=HELP)
