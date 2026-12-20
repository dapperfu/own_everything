"""The limits a made part is held to for 3D printing and CNC milling, and the record of one part judged against them.

process_check.py calls evaluate() with what print_measure.py found on a printed part's mesh, or cnc_measure.py on a milled
part's solid, and with the part's facts: its printing technology, metal or plastic, the side a print lies on, the machine's
axes. The record it gets back holds the part's status, one outcome per row of the method's table (passed, failed,
not_checked or not_applicable), the number each row was compared with and the guide that number comes from (publisher, page
title, address and the day it was read), and for a broken row up to SHOWN places with the row's hint. The status is 'failed'
as soon as an 'error' row is broken; otherwise 'not_checked' while a row still lacks its figure, holds a figure within its
measuring accuracy of the number, or turns on a fact nobody gave (metal or plastic, say); otherwise 'ok'. An 'error' row
marks a shape the method cannot produce until the design changes; a 'warning' row, one it still produces, more slowly, at a
higher price or with work afterwards.

The tables at the end of this file are general published practice. A shop's record (provider_limits) or a printer's
(printer_limits) puts its own number in place of a row's for that shop or printer alone. Standard library only: the
dashboard server imports this file as well as the CAD Python."""

import math
import re

READ = '2026-12-18'          # the day the guides below were read
SHOWN = 5          # places listed per failing rule; the rest are counted on the last one

# The published guides the limits come from: key -> (publisher, page title, address)
SOURCES = {}

# method -> its rules (the tables are below the engine)
RULES = {}

# method -> facts a limit may be scaled by when no shop gives its own: {name: (value, source key)}
DEFAULTS = {}


def source(key, read=READ):
    publisher, title, url = SOURCES[key]
    return dict(publisher=publisher, title=title, url=url, read=read)


def rule(code, figure, op, limit, unit, severity, src, what, hint, *, by=None, only=None, scale=None, select=None, say=None,
         depends=None):
    """One rule. figure: the measured figure it reads; op: min (the value may not be smaller), max (not larger) or fits (a size
    that must fit inside another, turned any way on its axes); limit: a number, a size, or a table chosen by `by` (technology,
    materialClass or metalClass); src: a guide key, or a table of them by technology; scale: (fact, factor) when the limit is a
    fact times a factor (a milled corner's radius is half the smallest cutter); select: (key, fact) when the figure is measured
    for several setups and the context names which one; only: the technologies it applies to; say: the finding's words when the
    plain '<what> <value>, under the <limit> minimum' would not read well ({value} and {limit} are filled in); depends: the
    words when the verdict turns on a fact nobody gave ({choices} is filled in with each choice's limit)."""
    if op not in ('min', 'max', 'fits') or severity not in ('error', 'warning'):
        raise ValueError('A rule compares with min, max or fits and is an error or a warning.')
    return dict(code=code, figure=figure, op=op, limit=limit, unit=unit, severity=severity, source=src, what=what, hint=hint,
                by=by, only=tuple(only) if only else None, scale=scale, select=select, say=say, depends=depends)


def table(method, rules, defaults=None):
    """Register a method's rules (and the published facts its scaled limits fall back on)."""
    codes = [r['code'] for r in rules]
    if len(codes) != len(set(codes)):
        raise ValueError('Rule codes repeat in ' + method + '.')
    for r in rules:
        r['method'] = method
        for key in (r['source'].values() if isinstance(r['source'], dict) else [r['source']]):
            if key is not None and key not in SOURCES:
                raise ValueError('Rule ' + r['code'] + ' cites an unknown guide: ' + str(key))
    RULES[method] = rules
    DEFAULTS[method] = dict(defaults or {})


def _number(v):
    return type(v) in (int, float) and math.isfinite(v)


def _limit(r, context, overrides):
    """The rule's limit for this part and where it comes from: (limit, source, choices). limit is None when the rule has no
    figure for this technology; choices ({name: limit}) when it depends on a fact the context does not give."""
    data = (overrides or {}).get(r['code'])
    if data is not None:          # a shop's or a printer's own figure replaces the published one
        lim = data['limit']
        if isinstance(lim, dict) and r['by']:
            key = context.get(r['by'])
            return (lim[key], data['source'], None) if key in lim else (None, data['source'], dict(lim))
        return lim, data['source'], None
    if r['scale']:
        fact, factor = r['scale']
        given = (context.get('given') or {}).get(fact)
        if given:
            return given['value'] * factor, given['source'], None
        value, key = DEFAULTS.get(r['method'], {}).get(fact, (None, None))
        return (None, None, None) if value is None else (value * factor, source(key), None)
    lim, src = r['limit'], r['source']
    if r['by'] == 'technology':
        tech = context.get('technology')
        if not isinstance(lim, dict) or tech not in lim:
            return None, None, None
        return lim[tech], source(src[tech] if isinstance(src, dict) else src), None
    if isinstance(lim, dict) and r['by']:
        key = context.get(r['by'])
        return (lim[key], source(src), None) if key in lim else (None, source(src), dict(lim))
    if lim is None:          # a rule with no published figure: only a shop's own limit (data) brings it in
        return None, None, None
    return lim, source(src), None


def _verdict(op, item, limit, tol):
    """True when the item surely breaks the limit, False when it surely keeps it, None when it cannot tell.

    tol: how finely the figure is stored (a value that close to the limit meets it); the item's own tol: how far the measured
    value may be from the true one (a faceted curve), which never counts in the part's favour; below: for a figure known only
    as a range, the true value is at least value and less than below."""
    value, unsure = item['value'], item.get('tol', 0.0)
    if op == 'fits':
        over = [x - y for x, y in zip(sorted(value), sorted(limit))]
        return True if max(over) > tol + unsure else False if max(over) <= tol - unsure else None
    below = item.get('below')
    if op == 'min':
        if value - unsure >= limit - tol:
            return False
        if below is not None:
            return True if below <= limit + tol else None
        return True if value + unsure < limit - tol else None
    if value + unsure <= limit + tol:
        return False
    return True if value - unsure > limit + tol else None


def _faces(figures, context, overrides):
    """The side a print lies on: the one the design or the person chose, else the one needing the least support for this
    technology's overhang limit. Every rule measured per side reads that same side."""
    options = (figures.get('overhangDeg') or {}).get('byFace') or {}
    wanted = context.get('face')
    if not options or wanted in options:
        return wanted, ''
    r = next((x for x in RULES.get('printing', []) if x['figure'] == 'overhangDeg'), None)
    limit = _limit(r, context, overrides)[0] if r else None
    if limit is None:
        return (wanted if wanted in options else next(iter(options))), ''
    area = lambda f: sum(options[f].get('areaByDeg', [])[:int(math.ceil(limit))])
    return min(options, key=lambda f: (round(area(f), 3), list(options).index(f))), 'the side needing the least support'


def _figure(r, figures, context):
    fig = figures.get(r['figure'])
    if fig is None or not r['select']:
        return fig, None
    key, fact = r['select']
    wanted = context.get(fact)
    if fact == 'axes':
        wanted = '5' if wanted == 5 else '3'          # a 4-axis machine is judged as a 3-axis one: no credit for an axis it may lack
    return (fig.get(key) or {}).get(wanted), wanted


def _fmt(v):
    if isinstance(v, (list, tuple)):
        return ' x '.join(_fmt(x) for x in v)
    return format(round(v, 3), 'g')


def _message(r, value, limit):
    if r['say']:
        return r['say'].format(value=_fmt(value), limit=_fmt(limit))
    unit = r['unit']
    if r['op'] == 'fits':
        return f"{r['what']} {_fmt(value)} {unit}, larger than {_fmt(limit)} {unit}"
    need = 'needs at least' if r['op'] == 'min' else 'allowed up to'
    return f"{r['what']} {_fmt(value)} {unit} ({need} {_fmt(limit)} {unit})".replace(' )', ')').replace('  (', ' (')


def _round(v):
    return [round(x, 3) for x in v] if isinstance(v, (list, tuple)) else round(v, 3)


def evaluate(method, measured, context=None, overrides=None):
    """Judge one part's measured figures with the method's rules.

    measured: what the measuring code returned ({kind, version, figures: {name: {value, items: [{value, at | ref}],
    tolerance}}, unmeasured: {name: reason}}), or None when the part was not measured. context: technology (fdm, sla, sls,
    mjf) for printing, materialClass (metal or plastic), metalClass (soft metal or hard metal), face (the side a print lies
    on), axes, and given facts from a shop's data ({toolDiameterMm: {value, source}}). overrides: {rule code: {limit, source}}
    from a shop's or a printer's record.

    Returns {status: ok | failed | not_checked, summary, findings: [{code, severity, value, limit, unit, op, message, hint,
    source, location}], rules: {code: passed | failed | not_checked | not_applicable}, unchecked: {code: why}, limits}."""
    context = {k: v for k, v in (context or {}).items() if v is not None}
    rules = RULES.get(method)
    if rules is None:
        raise ValueError('No manufacturing rules for ' + str(method) + '.')
    measured = measured or {}
    figures = measured.get('figures') or {}
    missing = dict(measured.get('unmeasured') or {})
    if not measured:
        missing['*'] = 'This part has not been measured yet.'
    if method == 'printing':
        context['face'], chosen = _faces(figures, context, overrides)
        if chosen:
            context['faceChosen'] = chosen
    tech = context.get('technology')
    outcomes, findings, unchecked, used, failed_at = {}, [], {}, {}, {}
    for r in sorted(rules, key=lambda x: x['severity'] != 'error'):          # errors first: a warning never repeats an error's place
        code = r['code']
        if r['only'] and tech not in r['only']:
            outcomes[code] = 'not_applicable'
            continue
        limit, src, choices = _limit(r, context, overrides)
        if limit is None and not choices:
            outcomes[code] = 'not_applicable'
            continue
        fig, setup = _figure(r, figures, context)
        if fig is None:
            outcomes[code] = 'not_checked'
            unchecked[code] = missing.get(r['figure']) or missing.get('*') or 'Not measured for this part.'
            continue
        if fig.get('applies') is False:
            outcomes[code] = 'not_applicable'
            continue
        tol = fig.get('tolerance', 1e-6)
        exact = fig.get('exactAt')          # a figure found by trying given sizes decides only at those sizes
        if exact is not None and not choices and not any(abs(limit - e) < 1e-9 for e in exact):
            outcomes[code] = 'not_checked'
            unchecked[code] = 'Measured at ' + ', '.join(_fmt(e) for e in exact) + ' mm only, not at ' + _fmt(limit) + ' mm.'
            continue
        items = fig.get('items')
        if items is None:
            items = [] if fig.get('value') is None else [dict(value=fig['value'], **{k: fig[k] for k in ('at', 'ref') if k in fig})]
        # each place is judged within its own measuring accuracy (item tol): True breaks the limit, False keeps it, None
        # cannot tell. A rule fails on the places that surely break it; with none, a place it cannot tell leaves it unchecked.
        trials = choices or {None: limit}
        verdicts = {name: [_verdict(r['op'], i, lim, i.get('tol', tol)) for i in items] for name, lim in trials.items()}
        state = {name: 'fail' if True in vs else 'unsure' if None in vs else 'pass' for name, vs in verdicts.items()}
        if len(set(state.values())) > 1 or 'unsure' in state.values():
            outcomes[code] = 'not_checked'
            if choices and 'fail' in state.values():
                listed = ', '.join(f"{n} {_fmt(v)} {r['unit']}" for n, v in choices.items())
                name = {'materialClass': 'the material (metal or plastic)'}.get(r['by'], r['by'])
                unchecked[code] = (r['depends'].format(choices=listed) if r['depends']
                                   else 'Depends on ' + name + ': ' + listed + '. Name it on the component.')
            else:
                unchecked[code] = 'Measured within its measuring accuracy of the limit; a finer measurement is needed to decide.'
            continue
        if choices:          # every choice agrees: the most lenient one is the limit named
            name = (min if r['op'] == 'min' else max)(choices, key=choices.get)
            limit = choices[name]
            verdicts = {None: verdicts[name]}
        bad = [i for i, broke in zip(items, verdicts[next(iter(verdicts))]) if broke]
        used[code] = dict(limit=_round(limit), source=src, **({'setup': setup} if setup else {}))
        if not bad:
            outcomes[code] = 'passed'
            continue
        outcomes[code] = 'failed'
        place = lambda i: repr(i.get('at') or i.get('ref'))
        if r['severity'] == 'error':
            failed_at.setdefault(r['figure'], set()).update(place(i) for i in bad)
        else:
            bad = [i for i in bad if place(i) not in failed_at.get(r['figure'], ())]
        if r['op'] != 'fits':
            bad.sort(key=lambda i: i['value'], reverse=r['op'] == 'max')
        for n, item in enumerate(bad[:SHOWN]):
            finding = dict(code=method + '.' + code, severity=r['severity'], value=_round(item['value']), limit=_round(limit),
                           unit=r['unit'], op=r['op'], message=_message(r, item['value'], limit), hint=r['hint'], source=src,
                           location={k: item[k] for k in ('at', 'ref') if k in item})
            if setup:
                finding['setup'] = setup
            if r['scale'] and r['source']:          # the limit's number comes from a fact; the guide states the relation
                finding['basis'] = source(r['source'])
            for key in ('depth', 'room', 'holds'):
                if key in item:
                    finding[key] = item[key]
            if n == SHOWN - 1 and len(bad) > SHOWN:
                finding['more'] = len(bad) - SHOWN
            findings.append(finding)
    errors = [f for f in findings if f['severity'] == 'error']
    status = 'failed' if errors else 'not_checked' if unchecked else 'ok'
    return dict(method=method, status=status, summary=_summary(status, findings, unchecked), findings=findings, rules=outcomes,
                unchecked=unchecked, limits=used, context={k: v for k, v in context.items() if k != 'given'},
                measured=dict(kind=measured.get('kind'), version=measured.get('version')) if measured else None)


def _summary(status, findings, unchecked):
    words = {'ok': 'OK', 'failed': 'FAILED', 'not_checked': 'NOT CHECKED'}[status]
    errors = [f['message'] for f in findings if f['severity'] == 'error']
    warnings = [f for f in findings if f['severity'] == 'warning']
    parts = [words]
    if errors:
        parts.append('; '.join(list(dict.fromkeys(errors))[:3]))
    if unchecked and len(set(unchecked.values())) == 1 and not findings:
        parts.append(next(iter(unchecked.values())))          # one reason for all (not measured yet, an open mesh): said once
    elif unchecked:          # not measured, measured too close to the limit to tell, or waiting on a fact: unchecked says which
        parts.append('not checked: ' + ', '.join(sorted(unchecked)))
    if warnings:
        parts.append(f'{len(warnings)} warning' + ('s' if len(warnings) > 1 else ''))
    return ' · '.join(parts)


def provider_limits(provider, method):
    """A shop's own limits for a method, from its record (suppliers/<id>/provider.json): (overrides, given facts).

    Two kinds of data are read. A design rule with a metric the rules measure (wallMm, with its metal or plastic condition)
    replaces that rule's published minimum. A capability may carry `limits` (toolDiameterMm: its smallest cutter; envelopeMm:
    its largest part [x, y, z]; axes: 3, 4 or 5; pocketDepthMm: its deepest cut; buildVolumeMm: a print service's machine),
    each read from that capability's own source page."""
    overrides, given = {}, {}
    refs = provider.get('sources') or {}

    def ref(key, section=''):
        info = refs.get(key) or {}
        return dict(publisher=provider.get('name') or provider.get('id', ''), title=section or key, url=info.get('url', ''),
                    read=info.get('reviewed', ''))
    walls = {}
    for r in provider.get('rules') or []:
        if r.get('process') == method and r.get('metric') == 'wallMm' and r.get('predicate') == 'min' and _number(r.get('floorMm')):
            walls[r.get('condition') or '*'] = (float(r['floorMm']), ref(r.get('source', ''), r.get('section', '')))
    if walls:
        table_ = {k: v[0] for k, v in walls.items() if k in ('metal', 'plastic')}
        if '*' in walls:
            table_ = {'metal': walls['*'][0], 'plastic': walls['*'][0], **table_}
        overrides['wall'] = dict(limit=table_, source=next(iter(walls.values()))[1])
    cap = next((c for c in provider.get('capabilities') or [] if c.get('process') == method), None) or {}
    limits = cap.get('limits') or {}
    src = ref(cap.get('source', ''), 'capabilities')
    if _number(limits.get('toolDiameterMm')) and limits['toolDiameterMm'] > 0:
        given['toolDiameterMm'] = dict(value=float(limits['toolDiameterMm']), source=src)
    if limits.get('axes') in (3, 4, 5):
        given['axes'] = dict(value=limits['axes'], source=src)
    for key, code in (('envelopeMm', 'envelope'), ('buildVolumeMm', 'build_volume')):
        size = limits.get(key)
        if isinstance(size, list) and len(size) == 3 and all(_number(v) and v > 0 for v in size):
            overrides[code] = dict(limit=[float(v) for v in size], source=src)
    if _number(limits.get('pocketDepthMm')) and limits['pocketDepthMm'] > 0:
        overrides['pocket_depth_mm'] = dict(limit=float(limits['pocketDepthMm']), source=src)
    return overrides, given


def printer_limits(printer):
    """A printer's own limits from its record: its build volume (read from its slicer project, or from the maker's page for a
    planning bed) replaces the published typical machine."""
    volume = (printer or {}).get('volume')
    if not (isinstance(volume, list) and len(volume) == 3 and all(_number(v) and v > 0 for v in volume)):
        return {}
    return {'build_volume': dict(limit=[float(v) for v in volume],
                                 source=dict(publisher=printer.get('name') or 'This printer', title='build volume',
                                             url=printer.get('source') or '', read=''))}


def context_from(given, **context):
    """The context for evaluate: the named facts plus a shop's given facts (a shop's axes count unless the caller names them)."""
    given = dict(given or {})
    if 'axes' in given and context.get('axes') is None:
        context['axes'] = given['axes']['value']
    return dict(context, given=given)


# ---- 3D printing (fdm, sla, sls, mjf), measured on the part's mesh by print_measure.py ----
# Every limit is from the pages below, read on READ; a printer's own build volume replaces the typical machine (printer_limits).

SOURCES.update({
    'hubs-fdm': ('Hubs (Protolabs Network)', 'FDM 3D printing: design guidelines', 'https://www.hubs.com/3d-printing/fdm/'),
    'hubs-fdm-design': ('Hubs (Protolabs Network)', 'How to design parts for FDM 3D printing',
                        'https://www.hubs.com/knowledge-base/how-design-parts-fdm-3d-printing/'),
    'hubs-sla': ('Hubs (Protolabs Network)', 'SLA 3D printing: design guidelines', 'https://www.hubs.com/3d-printing/sla-dlp/'),
    'hubs-sla-design': ('Hubs (Protolabs Network)', 'How to design parts for SLA 3D printing',
                        'https://www.hubs.com/knowledge-base/how-design-parts-sla-3d-printing/'),
    'hubs-sls': ('Hubs (Protolabs Network)', 'SLS 3D printing: design guidelines', 'https://www.hubs.com/3d-printing/sls/'),
    'hubs-sls-design': ('Hubs (Protolabs Network)', 'How to design parts for SLS 3D printing',
                        'https://www.hubs.com/knowledge-base/how-design-parts-sls-3d-printing/'),
    'hubs-mjf': ('Hubs (Protolabs Network)', 'MJF 3D printing: design guidelines', 'https://www.hubs.com/3d-printing/mjf/'),
    'hubs-mjf-design': ('Hubs (Protolabs Network)', 'How do you design parts for MJF 3D printing?',
                        'https://www.hubs.com/knowledge-base/how-to-design-parts-for-mjf/'),
    'hubs-enclosure': ('Hubs (Protolabs Network)', 'How do you design enclosures for 3D printing?',
                       'https://www.hubs.com/knowledge-base/enclosure-design-3d-printing-step-step-guide/'),
    'protolabs-am': ('Protolabs', 'Design for 3D printing toolkit', 'https://www.protolabs.com/resources/design-for-3d-printing-toolkit/'),
})

TECH = 'technology'
table('printing', [
    rule('wall', 'wallMm', 'min', {'fdm': 0.8, 'sla': 0.5, 'sls': 0.8, 'mjf': 0.7}, 'mm', 'error',
         {'fdm': 'hubs-fdm', 'sla': 'hubs-sla', 'sls': 'hubs-sls', 'mjf': 'hubs-mjf'}, 'Wall',
         'Thicken the wall to at least the minimum, or make the part by a process that prints thinner walls.', by=TECH),
    rule('wall_free', 'wallMm', 'min', {'fdm': 0.8, 'sla': 1.0, 'sls': 1.0, 'mjf': 1.0}, 'mm', 'warning',
         {'fdm': 'hubs-fdm', 'sla': 'hubs-sla', 'sls': 'hubs-sls', 'mjf': 'hubs-mjf'}, 'Wall',
         'A wall that is free along most of its edges (attached on fewer than two) needs the thicker free-standing minimum: '
         'make it thicker, or connect another of its edges to the part.', by=TECH),
    rule('feature', 'featureMm', 'min', {'fdm': 2.0, 'sla': 0.2, 'sls': 0.8, 'mjf': 0.25}, 'mm', 'error',
         {'fdm': 'hubs-fdm', 'sla': 'hubs-sla', 'sls': 'hubs-sls', 'mjf': 'hubs-mjf'}, 'Pin or small detail',
         'Make the pin or detail at least the minimum across, or leave it off and fit a bought pin or insert.', by=TECH),
    rule('hole', 'holeMm', 'min', {'fdm': 2.0, 'sla': 0.5, 'sls': 1.0, 'mjf': 1.0}, 'mm', 'error',
         {'fdm': 'hubs-fdm', 'sla': 'hubs-sla', 'sls': 'hubs-sls', 'mjf': 'hubs-mjf'}, 'Hole',
         'Open the hole to at least the minimum, or print it closed and drill it afterwards.', by=TECH),
    rule('hole_recommended', 'holeMm', 'min', {'sla': 0.8, 'sls': 1.5}, 'mm', 'warning',
         {'sla': 'hubs-sla-design', 'sls': 'hubs-sls-design'}, 'Hole',
         'Holes this small may close up while printing: open it, or drill it afterwards.', by=TECH),
    rule('clearance', 'clearanceMm', 'min', {'fdm': 0.5, 'sla': 0.2, 'sls': 0.3, 'mjf': 0.5}, 'mm', 'error',
         {'fdm': 'hubs-enclosure', 'sla': 'hubs-sla-design', 'sls': 'hubs-sls-design', 'mjf': 'hubs-mjf'},
         'Gap between separate parts', 'At this gap the parts print joined as one piece: space them further apart.', by=TECH),
    rule('clearance_moving', 'clearanceMm', 'min', {'sla': 0.5, 'sls': 0.5, 'mjf': 0.9}, 'mm', 'warning',
         {'sla': 'hubs-sla-design', 'sls': 'hubs-sls', 'mjf': 'hubs-mjf-design'}, 'Gap between separate parts',
         'Parts that must move after printing need this gap: widen it.', by=TECH),
    rule('trapped', 'voids', 'max', {'sla': 0, 'sls': 0, 'mjf': 0}, 'mm³', 'error',
         {'sla': 'hubs-sla-design', 'sls': 'hubs-sls-design', 'mjf': 'protolabs-am'}, 'Closed cavity',
         'Resin or powder stays inside a closed cavity: add escape holes, or make that region solid.', by=TECH,
         say='Closed cavity of {value} mm³: what fills it cannot get out'),
    rule('escape', 'escapeMm', 'min', {'sla': 3.5, 'sls': 3.5}, 'mm', 'error',
         {'sla': 'hubs-sla-design', 'sls': 'hubs-sls-design'}, 'Way out of a cavity',
         'Make the cavity\'s escape hole at least the minimum across, so the resin or powder can be cleared.', by=TECH,
         say='A cavity\'s way out is narrower than {limit} mm (about {value} mm or more)'),
    rule('escape_recommended', 'escapeMm', 'min', {'sla': 4.0}, 'mm', 'warning', {'sla': 'hubs-sla'}, 'Way out of a cavity',
         'A wider escape hole drains the resin more surely.', by=TECH,
         say='A cavity\'s way out is narrower than {limit} mm (about {value} mm or more)'),
    rule('overhang', 'overhangDeg', 'min', {'fdm': 45, 'sla': 19}, '°', 'warning',
         {'fdm': 'hubs-fdm-design', 'sla': 'hubs-sla-design'}, 'Downward surface',
         'It needs support as the part lies: turn the part, or make the surface steeper.', by=TECH, select=('byFace', 'face'),
         say='Downward surface {value}° from level, flatter than {limit}°: it needs support'),
    rule('bridge', 'bridgeMm', 'max', {'fdm': 5, 'sla': 21}, 'mm', 'warning', {'fdm': 'hubs-fdm-design', 'sla': 'hubs-sla-design'},
         'Flat downward span', 'A longer span sags unless supported: support it, narrow it, or turn the part.', by=TECH,
         select=('byFace', 'face'), say='Flat downward span of {value} mm, over the {limit} mm that bridges without support'),
    rule('build_volume', 'sizeMm', 'fits', {'fdm': [500, 500, 500], 'sla': [500, 500, 500], 'sls': [395, 500, 395], 'mjf': [380, 284, 380]},
         'mm', 'error', {'fdm': 'hubs-fdm', 'sla': 'hubs-sla', 'sls': 'hubs-sls', 'mjf': 'hubs-mjf'}, 'Part',
         'Choose a printer with a bigger build volume, or print the part in pieces joined afterwards.', by=TECH),
])


# ---- CNC milling, measured on the part's exact solid by cnc_measure.py ----
# The limits are from the pages below, read on READ. A shop's own figures (its smallest cutter, its machine's travel and axes,
# its deepest cut, its wall minimums) replace them for that shop (provider_limits).

SOURCES.update({
    'hubs-cnc-design': ('Hubs (Protolabs Network)', 'How to design parts for CNC machining',
                        'https://www.hubs.com/knowledge-base/how-design-parts-cnc-machining/'),
    'hubs-cnc': ('Hubs (Protolabs Network)', 'CNC machining service: capabilities', 'https://www.hubs.com/cnc-machining/'),
    'protolabs-cnc': ('Protolabs', 'CNC milling design guidelines', 'https://www.protolabs.com/services/cnc-machining/cnc-milling/design-guidelines/'),
})

MATERIAL = 'materialClass'

# The capabilities page gives the largest milled part for soft metals and for hard metals without naming either group. Hard
# here: the steels, titanium and the nickel alloys (Protolabs' milling guide names titanium, stainless and alloy steels as its
# hard metals); soft: the aluminium, magnesium, zinc and copper alloys. Any other name leaves the group open.
SOFT_METALS = (r'\b(alumin\w*|brass|bronze|copper|magnesium|zinc|6061|6063|6082|7075|5052|5083|5754|2007|2011|2014|2017A?|2024'
               r'|AW-?\d{4}|AlMg\w*|AlSi\w*|AlZn\w*|AlCu\w*|CuZn\w*|CuSn\w*)\b')
HARD_METALS = (r'\b(steel|stainless|inox|titanium|Ti-?6Al-?4V|iron|inconel|invar|nickel|S235\w*|S275\w*|S355\w*|C45|42CrMo4'
               r'|1\.[04]\d{3}|17-4 ?PH)\b')


def metal_class(text, material_class):
    """soft metal or hard metal for a part whose material class is metal and whose material's name says which, else None."""
    if material_class != 'metal':
        return None
    soft, hard = (re.search(p, str(text or ''), re.I) for p in (SOFT_METALS, HARD_METALS))
    return 'soft metal' if soft and not hard else 'hard metal' if hard and not soft else None


table('cnc', [
    rule('wall', 'wallMm', 'min', {'metal': 0.5, 'plastic': 1.0}, 'mm', 'error', 'hubs-cnc-design', 'Wall',
         'Thicken the wall: thinner walls flex and chatter under the cutter.', by=MATERIAL),
    rule('wall_recommended', 'wallMm', 'min', {'metal': 0.8, 'plastic': 1.5}, 'mm', 'warning', 'hubs-cnc-design', 'Wall',
         'Thicker walls machine faster and truer.', by=MATERIAL),
    rule('corner_radius', 'cornerRadiusMm', 'min', None, 'mm', 'error', 'protolabs-cnc', 'Internal corner radius',
         'Round the inside corner to at least the smallest cutter\'s radius; where a square part must sit in it, cut a relief '
         '(a dog-bone) into the corner instead.', scale=('toolDiameterMm', 0.5),
         say='Internal corner radius {value} mm, under the {limit} mm the smallest cutter leaves'),
    rule('corner_depth', 'cornerRatio', 'min', 1 / 3, 'x depth', 'warning', 'hubs-cnc-design', 'Corner radius',
         'Make the corner radius at least a third of its depth, so a stiff enough cutter reaches the bottom.',
         say='Internal corner radius {value} of its depth, under the recommended {limit}'),
    rule('pocket_ratio', 'pocketRatio', 'max', 4, 'x width', 'warning', 'hubs-cnc-design', 'Pocket',
         'Keep a pocket or slot no deeper than four times its width: deeper needs long, slow cutters.',
         say='Pocket {value} times as deep as wide, over the recommended {limit}'),
    rule('pocket_limit', 'pocketRatio', 'max', 30, 'x width', 'error', 'hubs-cnc-design', 'Pocket',
         'Cutters this slim are not made this long: open the pocket wider, or raise its floor.',
         say='Pocket {value} times as deep as wide, beyond the {limit} that special cutters reach'),
    rule('pocket_depth_mm', 'pocketDepthMm', 'max', None, 'mm', 'error', None, 'Pocket depth',
         'Deeper than this shop mills: make the pocket shallower, or machine it from both sides.'),
    rule('hole_ratio', 'holeRatio', 'max', 4, 'x diameter', 'warning', 'hubs-cnc-design', 'Hole',
         'Holes deeper than four diameters need slower drilling: shorten it or widen it.',
         say='Hole depth {value} times its diameter, over the recommended {limit}'),
    rule('hole_limit', 'holeRatio', 'max', 40, 'x diameter', 'error', 'hubs-cnc-design', 'Hole',
         'Deeper than any drill of this diameter goes: use a bigger diameter, or make the hole less deep.',
         say='Hole depth {value} times its diameter, past the {limit} times that drills are made for'),
    rule('hole_small', 'holeMm', 'min', 1.0, 'mm', 'error', 'hubs-cnc-design', 'Hole',
         'Make the hole at least the minimum, or have it drilled by a shop that drills smaller.'),
    rule('hole_recommended', 'holeMm', 'min', 2.5, 'mm', 'warning', 'hubs-cnc-design', 'Hole',
         'Holes under 2.5 mm are micro-machining: slower and dearer.'),
    rule('reach', 'unreachableMm2', 'max', 0, 'mm²', 'error', 'hubs-cnc-design', 'Unreachable surface',
         'No cutter reaches it, straight from the part\'s sides or sideways from an opening beside it: turn the feature to face '
         'one side, open it up, or have it made on a 5-axis machine.', select=('byAxes', 'axes'),
         say='{value} mm² of surface no cutter reaches from the sides it is milled from'),
    # an undercut: no straight cutter reaches it, a side cutter does from the opening beside it (the guide: special tools)
    rule('undercut', 'undercutMm2', 'max', 0, 'mm²', 'warning', 'hubs-cnc-design', 'Undercut',
         'Only a special side cutter (a T-slot or dovetail cutter) reaches it, which adds cost and lead time: leave it out '
         'where the design allows.', select=('byAxes', 'axes'),
         say='{value} mm² of undercut that only a special side cutter reaches'),
    rule('undercut_room', 'undercutRoom', 'min', 4, 'x depth', 'error', 'hubs-cnc-design', 'Room at an undercut',
         'The side cutter has to fit in the open space in front of the undercut: make that space at least four times the '
         'undercut\'s depth, or make the undercut shallower.', select=('byAxes', 'axes'),
         say='Room in front of an undercut {value} times its depth, under the {limit} a side cutter needs'),
    rule('setups', 'setups', 'max', 4, 'sides', 'warning', 'hubs-cnc-design', 'Setups',
         'The part is clamped again for every side the cutter has to reach: move features so fewer sides need cutting.',
         select=('byAxes', 'axes'),
         say='Milled from {value} sides, over the {limit} that keep it affordable'),
    # the capabilities page's largest part for 3-axis milling, a row for soft metals and one for hard metals (none for plastics)
    rule('envelope', 'sizeMm', 'fits', {'soft metal': [2000, 1500, 200], 'hard metal': [1200, 800, 500]}, 'mm', 'error', 'hubs-cnc',
         'Part', 'Too big for the machine: ask a shop with a bigger one, or make it as parts joined afterwards.', by='metalClass',
         depends='Depends on the material: {choices} (the guide gives one size for soft metals and one for hard metals, '
                 'none for plastics).'),
], defaults={'toolDiameterMm': (0.5, 'hubs-cnc')})
