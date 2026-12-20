"""Each project's engineering requirements as numbers, each traced to the saved check that proves it.

A requirement record is the measurable form of what the brief asks: its words, the quantity that is measured, its unit, the limit
(max, min, both, or pass for a yes/no requirement) and its source (a requirement of the brief, an owner input or answer, a published
standard, or another requirement it is derived from). A proof links a requirement to one result of a saved check (a calculation, a
geometry check, a stress study, or the BOM total) by the check's id, the result read from it (the metric) and the signature of the
design inputs that check read.

The status is computed here from the records, never claimed:
  met          every proof is current and within the limit (the margin is the smallest of them)
  not met      a current proof is outside the limit (no margin when that proof states none: parts that overlap)
  stale        a proof read a design, a requirement statement or an owner reading that has changed since, or the requirement's own
               source changed: the result describes another design, so it never counts as met
  not checked  no proof yet, or a proof whose record is missing, unfinished or holds no such result
A check is current while the design inputs it read are unchanged: the same signatures the review uses to ask for a recheck
(project_checks.geometry_signature, pose_signature, adjustment_signature), computed on the check's own revision and on the revision
shown. A project without requirement records reads an empty table: nothing here writes unless the agent saves a requirement."""
import datetime
import hashlib
import json
import math
import re
import sqlite3
import time

import cad_history as cad
import common as W
import projects as P

SCHEMA = '''
CREATE TABLE IF NOT EXISTS requirement_record(project TEXT NOT NULL, id TEXT NOT NULL, data TEXT NOT NULL, version INTEGER NOT NULL,
 created REAL NOT NULL, at REAL NOT NULL, PRIMARY KEY(project,id));
CREATE TABLE IF NOT EXISTS requirement_proof(project TEXT NOT NULL, requirement TEXT NOT NULL, ref TEXT NOT NULL, metric TEXT NOT NULL,
 data TEXT NOT NULL, at REAL NOT NULL, PRIMARY KEY(project,requirement,ref,metric));
'''
TABLES = ('requirement_record', 'requirement_proof')
STATUSES = ('met', 'not met', 'stale', 'not checked')
RANK = {'not met': 0, 'stale': 1, 'not checked': 2, 'met': 3}          # (a requirement takes the worst of its proofs)
ID = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,47}$')
STUDY = re.compile(r'^study:([a-f0-9]{64})$')
SOURCES = ('brief', 'input', 'answer', 'standard', 'derived')
# A requirement such as 'stable in every position' is proved by a check run with poses='all', which saves one result per position: one
# requirement takes as many proofs as the largest station grid a revision can save (project_positions.validate)
MAX_PROOFS = 256
# Units that share their dimensions with another kind of quantity keep their own kind: a dimensionless factor is no angle, a turn
# rate is no frequency, a torque is no energy. Everything else converts by its dimensions (project_calculations.UNITS).
KINDS = {'deg': 'angle', 'rad': 'angle', 'rpm': 'turn rate', 'Hz': 'frequency', 'J': 'energy', 'kJ': 'energy', 'N*m': 'moment', 'N*mm': 'moment'}


def present(db):
    """both tables are there: a project that never saved a requirement reads an empty table, without a write"""
    names = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' AND name IN (?,?)", TABLES)}
    return names == set(TABLES)


def ensure(db):
    P.create_missing(db, SCHEMA)


# ---------------------------------------------------------------- units
def units():
    import project_calculations
    return project_calculations.UNITS


def currencies():
    import bom_data
    return bom_data.rates()['perEUR']


def family(unit):
    """what a unit measures; two units can be compared only within one family"""
    if unit in currencies():
        return ('money',)
    if unit in KINDS:
        return ('kind', KINDS[unit])
    return ('dimension', units()[unit][1])


def known_unit(unit):
    return isinstance(unit, str) and (unit in units() or unit in currencies())


def convert(value, source, target):
    """value from one unit into another of the same family (money at the rates the BOM uses)"""
    if source == target:
        return value
    if family(source) != family(target):
        raise ValueError('%s cannot be read as %s.' % (source, target))
    if family(source) == ('money',):
        rates = currencies()
        return value / rates[source] * rates[target]
    table = units()
    return value * table[source][0] / table[target][0]


# ---------------------------------------------------------------- the records
def normal(text):
    return ' '.join(str(text or '').split()).casefold()


def statement(record):
    """what a proof was checked against: the words, the quantity and the unit (a new limit is compared again, a new statement is
    linked again)"""
    return hashlib.sha256(cad.encode([normal(record['text']), normal(record['quantity']), record.get('unit') or ''])).hexdigest()[:16]


def records(db, pid):
    if not present(db):
        return []
    return [dict(json.loads(r['data']), version=r['version'], created=r['created'], at=r['at'])
            for r in db.execute('SELECT * FROM requirement_record WHERE project=? ORDER BY created,id', (pid,))]


def proofs(db, pid):
    if not present(db):
        return {}
    out = {}
    for r in db.execute('SELECT * FROM requirement_proof WHERE project=? ORDER BY at,ref', (pid,)):
        out.setdefault(r['requirement'], []).append(json.loads(r['data']))
    return out


def number(value, what):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value) or abs(value) > 1e15:
        raise ValueError(what + ': a finite number.')
    return float(value)


def brief_items(db, pid, mid=None):
    """[(key, text)] of the brief: the turn's own brief for the agent's tool, else the newest saved one, read only (a page's
    request must not wait on an agent's write lock to snapshot the inputs)"""
    import project_deliverables as D
    if mid is not None:
        return D.requirements(db, pid, mid)
    row = db.execute('SELECT version,synthesis,sources FROM brief_version WHERE project=? ORDER BY version DESC LIMIT 1', (pid,)).fetchone()
    if row is None:
        return []
    if not row['synthesis']:
        prior = db.execute('SELECT synthesis,sources FROM brief_version WHERE project=? AND version<? AND synthesis IS NOT NULL ORDER BY version DESC LIMIT 1',
                           (pid, row['version'])).fetchone()
        row = prior or row
    return D.keyed(row)


def answer_state(db, pid, ref):
    """(answer revision) of an answered owner question, or None"""
    try:
        row = db.execute('SELECT revision FROM ask_item WHERE project=? AND (id=? OR question=?) AND answered IS NOT NULL ORDER BY answered DESC LIMIT 1',
                         (pid, ref, ref)).fetchone()
    except sqlite3.OperationalError:
        row = None
    if row is None:
        row = db.execute('SELECT revision FROM question WHERE project=? AND id=? AND value IS NOT NULL', (pid, ref)).fetchone()
    return None if row is None else int(row[0] or 0)


def newer_reading(db, pid, key):
    """the newer answer revision of an owner reading 'measurement:<question>:<revision>', or None while it is the newest"""
    parts = str(key).split(':')
    if len(parts) != 3 or parts[0] != 'measurement' or not parts[2].isdecimal():
        return None
    row = db.execute('SELECT revision,title FROM question WHERE project=? AND id=? AND value IS NOT NULL', (pid, parts[1])).fetchone()
    return (int(row['revision']), row['title']) if row and int(row['revision']) > int(parts[2]) else None


def clean_source(db, pid, mid, raw, own_id, batch, saved):
    if not isinstance(raw, dict) or raw.get('kind') not in SOURCES or not isinstance(raw.get('ref'), str) or not raw['ref'].strip():
        raise ValueError('source: {kind: ' + '|'.join(SOURCES) + ', ref, note}.')
    kind, ref, note = raw['kind'], raw['ref'].strip(), W._line(raw.get('note'), 300)
    out = dict(kind=kind, ref=ref[:600], note=note)
    if kind == 'brief':
        if ref not in dict(brief_items(db, pid, mid)):
            raise ValueError('source brief %s: a requirement key of the brief (deliverables {"list": true}).' % ref[:20])
    elif kind == 'input':
        import project_brief
        if ref not in {s['key'] for s in project_brief.sources(db, pid)}:
            raise ValueError('source input %s: the key of an owner input (brief_source lists them).' % ref[:40])
    elif kind == 'answer':
        seen = answer_state(db, pid, ref)
        if seen is None:
            raise ValueError('source answer %s: an answered owner question.' % ref[:40])
        out['seen'] = seen
    elif kind == 'standard':
        if not re.match(r'^https://[^\s/]+\.[^\s]+$', ref):
            raise ValueError('source standard: the https address of the standard, guide or datasheet.')
    else:
        parent = batch.get(ref) or saved.get(ref)
        if ref == own_id or parent is None:
            raise ValueError('source derived %s: another requirement of this project, saved before or in this call.' % ref[:48])
        if not note:
            raise ValueError('source derived: note says how it follows from %s.' % ref[:48])
        out['seen'] = statement(parent)
    return out


def clean_requirement(raw):
    allowed = {'id', 'text', 'quantity', 'unit', 'max', 'min', 'pass', 'source'}
    if not isinstance(raw, dict) or not isinstance(raw.get('id'), str) or not ID.match(raw['id']):
        raise ValueError('requirements: [{id (letters, digits, - _ .), text, quantity, unit, max|min or pass, source}].')
    if set(raw) - allowed:
        raise ValueError('requirement %s: unknown fields %s.' % (raw['id'], ', '.join(sorted(set(raw) - allowed))))
    out = dict(id=raw['id'], text=P.clean(raw.get('text'), 300, 'the requirement in words'), quantity=P.clean(raw.get('quantity'), 120, 'the quantity that is measured'))
    if raw.get('pass') is True:
        if 'max' in raw or 'min' in raw or raw.get('unit'):
            raise ValueError('requirement %s: pass (a yes/no requirement) has no unit, max or min.' % raw['id'])
        out.update(unit='', limit=dict(passes=True))
        return out
    if 'pass' in raw:
        raise ValueError('requirement %s: pass is true or absent.' % raw['id'])
    if not known_unit(raw.get('unit')):
        raise ValueError('requirement %s: unit, one of %s, or a currency code such as EUR.' % (raw['id'], ', '.join(units())))
    limit = {k: number(raw[k], 'requirement %s: %s' % (raw['id'], k)) for k in ('max', 'min') if raw.get(k) is not None}
    if not limit:
        raise ValueError('requirement %s: max, min (or both), or pass true.' % raw['id'])
    if 'max' in limit and 'min' in limit and limit['min'] > limit['max']:
        raise ValueError('requirement %s: min above max.' % raw['id'])
    out.update(unit=raw['unit'], limit=limit)
    return out


def save(db, pid, mid, items):
    """the deliverables tool's requirements: save (by id) or remove ({id, remove: true}) -> the ids written"""
    if not isinstance(items, list) or len(items) > 100:
        raise ValueError('requirements: a list.')
    ensure(db)
    saved = {r['id']: r for r in records(db, pid)}
    batch, removed, clean = {}, [], []
    for raw in items:
        if isinstance(raw, dict) and raw.get('remove') is True:
            if set(raw) != {'id', 'remove'} or raw.get('id') not in saved:
                raise ValueError('remove: {id, remove: true} of a saved requirement.')
            removed.append(raw['id'])
            continue
        record = clean_requirement(raw)
        if record['id'] in batch:
            raise ValueError('requirement %s is listed twice.' % record['id'])
        batch[record['id']] = record
        clean.append((record, raw.get('source')))
    for record, source in clean:          # (sources last: a derived requirement may cite one saved in the same call)
        record['source'] = clean_source(db, pid, mid, source, record['id'], batch, {k: v for k, v in saved.items() if k not in removed})
        record['statement'] = statement(record)
    now = time.time()
    for key in removed:
        db.execute('DELETE FROM requirement_proof WHERE project=? AND requirement=?', (pid, key))
        db.execute('DELETE FROM requirement_record WHERE project=? AND id=?', (pid, key))
    for index, (record, _) in enumerate(clean):
        old = saved.get(record['id'])
        body = {k: record[k] for k in ('id', 'text', 'quantity', 'unit', 'limit', 'source', 'statement')}
        if old and {k: old.get(k) for k in body} == body:
            continue
        created = old['created'] if old else now + index * 1e-6          # (the table lists them in the order they were first given)
        db.execute('INSERT OR REPLACE INTO requirement_record VALUES(?,?,?,?,?,?)', (pid, record['id'], json.dumps(body, ensure_ascii=False),
                                                                                    (old['version'] + 1) if old else 1, created, now))
    return [r['id'] for r, _ in clean] + ['removed ' + k for k in removed]


# ---------------------------------------------------------------- the checks a proof can read
def job_kind(trace):
    """the kind of check a job's result records (the distance and moment check names none)"""
    if not isinstance(trace, dict):
        return None
    return trace.get('kind') or ('distance' if 'distanceMm' in trace and 'anchors' in trace else None)


def interval(value):
    """a result given as one number, or as [lower, upper] bounds (a mass known within limits)"""
    if isinstance(value, list) and len(value) == 2 and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in value):
        return [float(value[0]), float(value[1])]
    if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value):
        return float(value)
    return None


def magnitude(vector):
    return math.sqrt(sum(float(v) ** 2 for v in vector)) if isinstance(vector, list) and len(vector) == 3 else None


# metric -> (unit, reader) per kind of check; 'pass' reads the check's own verdict (a yes/no requirement). A load case only applies
# forces, a definition of done only lists: neither proves a requirement. A clearance proves by its gap and overlap only: its own
# pass holds for the minimum it was run with, which the requirement's limit states instead. Its gap is 0 mm for touching and for
# overlapping solids alike, so parts that overlap never meet a gap requirement, whatever its limit (evaluate).
METRICS = {
    'calculation': {'value': (None, lambda r: r.get('value'))},
    'distance': {'distanceMm': ('mm', lambda r: r.get('distanceMm')), 'momentNm': ('N*m', lambda r: magnitude(r.get('momentNm')))},
    'surface-clearance': {'distanceMm': ('mm', lambda r: r.get('distanceMm')), 'overlapMm3': ('mm3', lambda r: r.get('overlapMm3'))},
    'support-stability': {'tipMarginNm': ('N*m', lambda r: r.get('tipMarginNm')), 'tipFactor': ('1', lambda r: r.get('tipFactor')),
                          'massKg': ('kg', lambda r: r.get('massKg')), 'minFrictionRequired': ('1', lambda r: r.get('minFrictionRequired')),
                          'pass': (None, lambda r: r.get('status') == 'meets inputs' if r.get('status') else None)},
    'field-of-view': {'pass': (None, lambda r: r.get('status') == 'clear' if r.get('status') else None)},
    'service-motion': {'pass': (None, lambda r: r.get('verified') if isinstance(r.get('verified'), bool) else None)},
    'adjustment-travel': {'pass': (None, lambda r: r.get('status') == 'clear' if r.get('status') else None)},
    'study': {'peakMPa': ('MPa', lambda r: r.get('peakMPa')), 'displacementMm': ('mm', lambda r: r.get('displacementMm')),
              'meanLoadedAlongForceMm': ('mm', lambda r: r.get('meanLoadedAlongForceMm')),
              'midplaneMeanNormalMPa': ('MPa', lambda r: (r.get('section') or {}).get('meanNormalMPa'))},
    'bom': {'total': (None, None)},
}


class Unchecked(Exception):
    """a proof that yields no result now (missing, unfinished, no such value): the requirement is not checked"""


def study_record(pid, study):
    for path in sorted((P.ROOT / 'reviews' / pid).glob('*/component-studies/%s/result.json' % study)):
        try:
            item = json.loads(path.read_bytes())
        except (OSError, ValueError):
            continue
        if item.get('project') == pid and item.get('id') == study and type(item.get('revision')) is int:
            return item, path.stat().st_mtime
    return None, None


def load(db, pid, ref):
    """-> (kind, record, revision, checked at, title) of a proof's check; Unchecked when it yields no result"""
    if ref == 'bom':
        return 'bom', None, None, None, 'Bill of materials total'
    match = STUDY.match(ref)
    if match:
        item, at = study_record(pid, match.group(1))
        if item is None:
            raise Unchecked('the stress study %s is not saved in this project' % match.group(1)[:12])
        return 'study', item, item['revision'], at, 'Stress study · %s · %s' % (item.get('part'), item.get('name'))
    import project_deliverables as D
    try:
        job = W.job_load(ref, directory=D.jobs_dir(pid))
    except ValueError:
        job = None
    if not job:
        raise Unchecked('no check %s in this project' % ref[:40])
    if job.get('state') != 'done':
        raise Unchecked('the check %s is %s' % (ref[:40], job.get('state') or 'not finished'))
    trace = job.get('geometryCheck')
    kind = job_kind(trace)
    if kind not in METRICS or kind == 'bom':
        raise Unchecked('the record %s keeps no result that can prove a requirement' % ref[:40])
    if type(trace.get('revision')) is not int:
        raise Unchecked('the check %s names no revision' % ref[:40])
    return kind, trace, trace['revision'], job.get('ended') or job.get('updated'), trace.get('title') or job.get('title') or ref


# ---------------------------------------------------------------- what a check read, as a signature
def dependencies(kind, record):
    """(the components a result depends on, or None for the whole design; its position). A calculation that reads no CAD value may
    still describe this design through typed constants: it is bound to the whole design of its revision, so it never outlives a
    change it cannot see."""
    pose = (record.get('pose') if isinstance(record, dict) else None) or 'riding'
    if kind in ('calculation', 'distance', 'surface-clearance'):
        parts = sorted({p for p in record.get('parts') or [] if isinstance(p, str)})
        return (parts or None), pose
    if kind == 'study':          # (a study of several bonded parts names its weakest part and lists every part it solved in partMeshes)
        return sorted(record.get('partMeshes') or [record['part']]), 'riding'
    return None, pose


def study_cases(db, pid, kind, record):
    """the saved load case each stress study used: a changed case makes its result stale even when the solid is the same"""
    if kind == 'study':
        return [(record['part'], record.get('name'))]
    if kind != 'calculation':
        return []
    out = []
    for row in record.get('inputs') or []:
        if isinstance(row, dict) and isinstance(row.get('study'), str):
            item, _ = study_record(pid, row['study']) if re.fullmatch('[a-f0-9]{64}', row['study']) else (None, None)
            out.append((item['part'], item.get('name')) if item else ('?', row['study']))
    return out


def snapshot(db, pid, revision, cache):
    """one revision's design, read once per table (keyed by its number: a signature is never taken from another revision's copy)"""
    key = ('doc', revision)
    if key not in cache:
        cache[key] = cad.rev(db, pid, revision)[1]
    return cache[key]


UNREADABLE = ('missing:', 'unresolved:', 'no position:')


def basis(db, pid, kind, record, revision, cache):
    """the signature of the design inputs a check read, evaluated on one revision ('missing:<part>' when one is gone)"""
    import project_checks
    if kind == 'bom':
        return ''
    doc = snapshot(db, pid, revision, cache)
    if kind == 'adjustment-travel':
        key = ('adjust', revision)
        if key not in cache:
            cache[key] = project_checks.adjustment_signature(doc)
        return cache[key]
    deps, pose = dependencies(kind, record)
    gone = [p for p in deps or [] if p not in doc['parts']]
    if gone:
        return 'missing:' + ','.join(gone)
    key = ('pose', revision, tuple(deps) if deps else None, pose)
    if key not in cache:
        try:
            cache[key] = project_checks.pose_signature(doc, deps, pose) or 'no position:' + pose
        except ValueError as exc:          # (a broken reference in that revision: nothing it read can be shown to be the same)
            cache[key] = 'unresolved:' + str(exc)[:80]
    value = cache[key]
    cases = study_cases(db, pid, kind, record)
    if cases:
        loads = [[part, case, [x for x in (doc['parts'].get(part) or {}).get('loads', []) if x.get('case') == case]] for part, case in cases]
        value = 's1:' + hashlib.sha256(cad.encode([value, loads])).hexdigest()
    return value


def changed_parts(db, pid, kind, record, first, second, cache):
    """the components whose own signature differs between two revisions (for the stale reason)"""
    import project_checks
    before, after = snapshot(db, pid, first, cache), snapshot(db, pid, second, cache)
    deps, _ = dependencies(kind, record)
    keys = sorted(set(deps) if deps else set(before['parts']) | set(after['parts']))
    out = []
    for k in keys:
        if (k in before['parts']) != (k in after['parts']):
            out.append(k + (' (removed)' if k in before['parts'] else ' (added)'))
            continue
        sig = []
        for revision, doc in ((first, before), (second, after)):
            index = ('part', revision, k)
            if index not in cache:
                try:
                    cache[index] = project_checks.geometry_signature(doc['parts'], [k])
                except ValueError:
                    cache[index] = None
            sig.append(cache[index])
        if sig[0] != sig[1]:
            out.append(k)
    return out


# ---------------------------------------------------------------- one proof, evaluated
def metric_unit(kind, metric, record, requirement):
    unit, _ = METRICS[kind][metric]
    if kind == 'calculation':
        unit = record.get('unit')
    if kind == 'bom':
        unit = requirement.get('unit')
    return unit


def compatible(kind, metric, record, requirement):
    """'' when this metric can prove this requirement, else why not"""
    if metric not in METRICS[kind]:
        return 'a %s check has no %s (it has %s)' % (kind, metric, ', '.join(METRICS[kind]))
    if requirement['limit'].get('passes'):
        return '' if metric == 'pass' else 'a yes/no requirement reads the check\'s verdict: metric pass'
    if metric == 'pass':
        return 'a requirement with a limit needs a number, not a yes/no verdict'
    unit = metric_unit(kind, metric, record, requirement)
    if kind == 'bom':
        return '' if family(requirement['unit']) == ('money',) else 'the BOM total proves a cost (a currency unit)'
    if not known_unit(unit) or family(unit) != family(requirement['unit']):
        return '%s is in %s, the requirement in %s' % (metric, unit, requirement['unit'])
    return ''


def default_metric(kind, record, requirement):
    usable = [m for m in METRICS[kind] if not compatible(kind, m, record, requirement)]
    if len(usable) == 1:
        return usable[0]
    if usable:
        raise ValueError('name the metric: ' + ', '.join(usable))
    if requirement['limit'].get('passes'):
        raise ValueError('a yes/no requirement reads a check\'s verdict (metric pass), and a %s check gives none' % kind)
    gives = ', '.join(m if m == 'pass' else '%s in %s' % (m, metric_unit(kind, m, record, requirement)) for m in METRICS[kind])
    raise ValueError('a %s check gives nothing in %s (it gives %s)' % (kind, requirement['unit'], gives))


def bom_total(db, pid, doc, currency):
    """the BOM lines' total in one currency -> (total, oldest price date, stale reasons); Unchecked while a line is missing or short"""
    import bom_data
    import project_deliverables as D
    parts = D.masters(doc)
    if not parts:
        raise Unchecked('the design has no part to buy or make')
    if not present_lines(db):
        raise Unchecked('no BOM line is recorded')
    lines = {r['component']: json.loads(r['data']) for r in db.execute('SELECT * FROM bom_line WHERE project=?', (pid,))}
    missing = [k for k in parts if k not in lines]
    if missing:
        raise Unchecked('no BOM line for ' + ', '.join(missing[:6]))
    short = [k for k, line in ((k, lines[k]) for k in parts) if line['buyQty'] * line['packQty'] < D.occurrences(doc, k)]
    if short:
        raise Unchecked('the BOM buys fewer than needed of ' + ', '.join(short[:6]))
    rates, total, stale, oldest = bom_data.rates()['perEUR'], 0.0, [], None
    today = datetime.date.today()
    for key, part in parts.items():
        line, price = lines[key], lines[key]['price']
        if line.get('signature') != D.part_signature(part):
            stale.append(key + ' changed since its BOM line')
        checked = datetime.date.fromisoformat(price['checked'])
        if (today - checked).days > D.PRICE_DAYS:
            stale.append('the price of %s was read on %s' % (key, price['checked']))
        oldest = min(oldest or checked, checked)
        if price['currency'] not in rates:
            raise Unchecked('no exchange rate for %s' % price['currency'])
        amount = price['amount'] * line['buyQty'] * (1 if price['per'] == 'pack' else line['packQty'])
        total += amount / rates[price['currency']] * rates[currency]
    return total, oldest.isoformat(), stale


def present_lines(db):
    return bool(db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='bom_line'").fetchone())


def margin_of(value, limit):
    """(margin in the requirement's unit, margin as a fraction of the limit that governs); positive: inside the limit. A value known
    only within bounds is judged by its worst bound"""
    lo, hi = (value, value) if not isinstance(value, list) else value
    candidates = []
    if 'max' in limit:
        candidates.append((limit['max'] - hi, limit['max']))
    if 'min' in limit:
        candidates.append((lo - limit['min'], limit['min']))
    margin, governing = min(candidates)
    return margin, (margin / abs(governing) if governing else None)


def evaluate(db, pid, requirement, proof, rid, cache):
    """one proof against the revision shown -> its row: value, margin, status and, when it does not count, why"""
    row = dict(ref=proof['ref'], metric=proof['metric'], kind=proof.get('kind'), title=proof.get('title'), checkedRevision=proof.get('revision'))
    try:
        kind, record, revision, at, title = load(db, pid, proof['ref'])
    except Unchecked as why:
        return dict(row, status='not checked', current=False, reason=str(why))
    row.update(kind=kind, title=title, checkedRevision=revision if revision is not None else rid, checkedAt=at)
    why = compatible(kind, proof['metric'], record, requirement)
    if why:
        return dict(row, status='not checked', current=False, reason=why)
    stale = []
    if kind == 'bom':
        try:
            total, oldest, stale = bom_total(db, pid, snapshot(db, pid, rid, cache), requirement['unit'])
        except Unchecked as exc:
            return dict(row, status='not checked', current=False, reason=str(exc))
        value, unit = total, requirement['unit']
        row.update(pricesReadFrom=oldest)
    else:
        if kind == 'study' and not record.get('converged'):
            return dict(row, status='not checked', current=False, reason='the stress study did not converge between its two meshes')
        unit = metric_unit(kind, proof['metric'], record, requirement)
        value = interval(METRICS[kind][proof['metric']][1](record)) if proof['metric'] != 'pass' else METRICS[kind]['pass'][1](record)
        if value is None:
            return dict(row, status='not checked', current=False, reason='the check recorded no %s' % proof['metric'])
        try:
            then = basis(db, pid, kind, record, revision, cache)
        except LookupError:
            return dict(row, status='stale', current=False, value=value, unit=unit, reason='its revision %s is no longer in this project' % revision)
        if then.startswith(UNREADABLE):
            return dict(row, status='not checked', current=False, reason='its own revision %s cannot be read (%s)' % (revision, then))
        if then != proof.get('basis'):
            stale.append('the check record changed after it was linked: link it again')
        else:
            now = basis(db, pid, kind, record, rid, cache)
            if now != then:
                names = changed_parts(db, pid, kind, record, revision, rid, cache) or [
                    'the load case %s of %s' % (case, part) for part, case in study_cases(db, pid, kind, record)]
                stale.append('the design changed since revision %s%s' % (revision, (': ' + ', '.join(names[:6]) + (' …' if len(names) > 6 else '')) if names else ''))
        inputs = record.get('inputs') if kind == 'calculation' else None
        for item in inputs or []:
            newer = newer_reading(db, pid, item.get('measurement')) if isinstance(item, dict) else None
            if newer:
                stale.append('the owner gave a newer reading of %s' % newer[1])
    if proof.get('statement') != requirement['statement']:
        stale.append('the requirement was reworded after this proof was linked')
    row.update(value=value, unit=unit)
    overlap = record.get('overlapMm3') if kind == 'surface-clearance' and proof['metric'] == 'distanceMm' else None
    because = ''
    if proof['metric'] == 'pass':
        verdict = 'met' if value else 'not met'
    elif isinstance(overlap, (int, float)) and not isinstance(overlap, bool) and overlap > 0:          # (the check's own interference rule)
        verdict, because = 'not met', 'the parts overlap by %s mm3' % amount(overlap)          # (no gap margin: the solids run into each other)
    else:
        shown = [convert(v, unit, requirement['unit']) for v in value] if isinstance(value, list) else convert(value, unit, requirement['unit'])
        margin, ratio = margin_of(shown, requirement['limit'])
        tolerance = 1e-9 * max([1.0] + [abs(v) for v in requirement['limit'].values()])
        verdict = 'met' if margin >= -tolerance else 'not met'
        row.update(valueInUnit=shown, margin=margin, marginRatio=ratio)
    if stale:
        return dict(row, status='stale', current=False, result=verdict, reason='; '.join(stale))
    return dict(row, status=verdict, current=True, reason=because)


def amount(value):
    """a measured amount in plain digits, at most four of them significant (300, 12350, 0.0001234)"""
    return format(float('%.4g' % value), 'g')


def governing(rows):
    """the proof whose margin is the requirement's: the smallest margin among the results that count. None when a result that is not met
    states no margin (parts that overlap): another proof's margin would then read as the requirement's while it is not met"""
    counted = [r for r in rows if r['status'] in ('met', 'not met')]
    if any(r['status'] == 'not met' and 'margin' not in r for r in counted):
        return None
    counted = [r for r in counted if 'margin' in r]
    return min(counted, key=lambda r: r['margin']) if counted else None


# ---------------------------------------------------------------- the table
def source_current(db, pid, source, brief_keys, saved, cache):
    """'' while the requirement's source is as it was when the requirement was saved, else what changed"""
    kind, ref = source['kind'], source['ref']
    if kind == 'brief':
        return '' if ref in brief_keys else 'its brief requirement %s changed or was removed' % ref
    if kind == 'input':
        if 'inputs' not in cache:
            import project_brief
            cache['inputs'] = {s['key'] for s in project_brief.sources(db, pid)}
        if ref not in cache['inputs']:
            return 'the owner input %s was removed' % ref
        newer = newer_reading(db, pid, ref)
        return 'the owner gave a newer reading of %s' % newer[1] if newer else ''
    if kind == 'answer':
        seen = answer_state(db, pid, ref)
        return '' if seen == source.get('seen') else 'the owner answer %s changed' % ref
    if kind == 'derived':
        parent = saved.get(ref)
        if parent is None:
            return 'the requirement %s it is derived from was removed' % ref
        return '' if parent['statement'] == source.get('seen') else 'the requirement %s it is derived from changed' % ref
    return ''


def table(db, pid, wanted=None, mid=None):
    """every requirement of the project with its proofs, result, margin, status and freshness, on the current revision (or the one
    asked for) -> {revision, requirements, counts, summary, brief}. A brief requirement a requirement cites is judged against the
    turn's own brief when a turn reads (mid: the brief its requirements were saved from, while the brief may be rewritten during the
    turn), else against the newest saved brief. Reads only."""
    rid, doc = cad.rev(db, pid, wanted)
    saved = records(db, pid)
    linked = proofs(db, pid)
    by_id = {r['id']: r for r in saved}
    items = brief_items(db, pid, mid)
    keys = {k for k, _ in items}
    cache, rows = {('doc', rid): doc}, []
    for requirement in saved:
        checks = [evaluate(db, pid, requirement, proof, rid, cache) for proof in linked.get(requirement['id'], [])]
        source = dict(requirement['source'])
        moved = source_current(db, pid, source, keys, by_id, cache)
        source['current'] = not moved
        status = min((c['status'] for c in checks), key=RANK.get) if checks else 'not checked'
        reasons = [c['ref'] + ': ' + c['reason'] for c in checks if c['reason']]
        if moved and status != 'not met':
            status = 'stale'
        if moved:
            reasons.insert(0, 'source: ' + moved)
        if not checks:
            reasons.append('no check is linked to prove it')
        worst = governing(checks) if status in ('met', 'not met') else None
        rows.append(dict({k: requirement[k] for k in ('id', 'text', 'quantity', 'unit', 'limit', 'version')}, source=source, status=status,
                         margin=worst['margin'] if worst else None, marginRatio=worst['marginRatio'] if worst else None,
                         value=worst['valueInUnit'] if worst else None, reason='; '.join(reasons), proofs=checks))
    counts = {s: sum(1 for r in rows if r['status'] == s) for s in STATUSES}
    cited = {}
    for r in saved:
        if r['source']['kind'] == 'brief':
            cited.setdefault(r['source']['ref'], []).append(r['id'])
    return dict(revision=rid, requirements=rows, counts=counts,
                summary=' · '.join('%d %s' % (n, s) for s, n in counts.items() if n) or 'no requirement saved',
                brief=[dict(key=k, text=t, requirements=cited.get(k, [])) for k, t in items])


# ---------------------------------------------------------------- linking proofs (the deliverables tool)
def prove(db, pid, mid, items):
    """sets the checks that prove each requirement ({requirement, checks: [{ref, metric}]}, an empty list clears them). A proof is
    taken only when it yields a current result now; the signature of what its check read is kept with it -> [{requirement, status,
    margin, unit}]"""
    if not isinstance(items, list) or len(items) > 100:
        raise ValueError('proofs: [{requirement, checks: [{ref, metric}]}].')
    ensure(db)
    saved = {r['id']: r for r in records(db, pid)}
    rid, doc = cad.rev(db, pid)
    cache, out, writes = {('doc', rid): doc}, [], []
    for raw in items:
        if not isinstance(raw, dict) or set(raw) != {'requirement', 'checks'} or not isinstance(raw['checks'], list):
            raise ValueError('proofs: [{requirement, checks: [{ref, metric}]}].')
        requirement = saved.get(raw['requirement'])
        if requirement is None:
            raise ValueError('Unknown requirement %s: save it first with requirements, or read deliverables {"table": true}.' % str(raw['requirement'])[:48])
        if len(raw['checks']) > MAX_PROOFS:
            raise ValueError('At most %d checks prove one requirement.' % MAX_PROOFS)
        chosen = []
        for check in raw['checks']:
            if not isinstance(check, dict) or set(check) - {'ref', 'metric'} or not isinstance(check.get('ref'), str):
                raise ValueError('checks: [{ref (a check\'s evidence ref, study:<id> or bom), metric}].')
            ref = check['ref'].strip()
            try:
                kind, record, revision, _, title = load(db, pid, ref)
            except Unchecked as why:
                raise ValueError('%s cannot prove %s: %s.' % (ref[:40], requirement['id'], why)) from None
            metric = check.get('metric') or default_metric(kind, record, requirement)
            why = compatible(kind, metric, record, requirement)
            if why:
                raise ValueError('%s cannot prove %s: %s.' % (ref[:40], requirement['id'], why))
            proof = dict(ref=ref, kind=kind, metric=metric, revision=revision, title=W._line(title, 160), statement=requirement['statement'])
            if kind != 'bom':
                proof['basis'] = basis(db, pid, kind, record, revision, cache)
            row = evaluate(db, pid, requirement, proof, rid, cache)
            if row['status'] in ('stale', 'not checked'):
                raise ValueError('%s cannot prove %s on revision %d: %s. Run the check again on this revision and link the new result.' % (
                    ref[:40], requirement['id'], rid, row['reason']))
            chosen.append((proof, row))
        writes.append((requirement['id'], chosen))
        statuses = [row['status'] for _, row in chosen]
        worst = governing([row for _, row in chosen])
        out.append(dict(requirement=requirement['id'], status=min(statuses, key=RANK.get) if statuses else 'not checked',
                        margin=worst['margin'] if worst else None, unit=requirement['unit'] or None))
    now = time.time()
    for key, chosen in writes:
        db.execute('DELETE FROM requirement_proof WHERE project=? AND requirement=?', (pid, key))
        for proof, _ in chosen:
            db.execute('INSERT OR REPLACE INTO requirement_proof VALUES(?,?,?,?,?,?)', (pid, key, proof['ref'], proof['metric'],
                                                                                         json.dumps(proof, ensure_ascii=False), now))
    return out


def report(db, pid, mid=None):
    """the table as the agent reads it: each requirement's status, value, margin and why it does not count"""
    data = table(db, pid, None, mid)
    keep = ('ref', 'metric', 'status', 'value', 'unit', 'valueInUnit', 'margin', 'checkedRevision', 'reason')
    return dict(revision=data['revision'], summary=data['summary'], counts=data['counts'],
                requirements=[dict({k: r[k] for k in ('id', 'text', 'quantity', 'unit', 'limit', 'status', 'value', 'margin', 'reason')},
                                   source=r['source'], proofs=[{k: c[k] for k in keep if k in c} for c in r['proofs']]) for r in data['requirements']],
                briefWithoutRequirement=[dict(key=b['key'], text=b['text']) for b in data['brief'] if not b['requirements']],
                next='Stale or not checked: run the check again on revision %d (or the check it lacks) and set the requirement\'s proofs to the new '
                     'result; not met: change the design, then check again.' % data['revision'])


# ---------------------------------------------------------------- held for the owner's screen review
# No agent is told to save requirements in numbers until the owner has seen them on screen: the engineering method, the deliverables
# tool and the reviewer's records tool keep their earlier words, so no project saves one and none shows the new lines of the definition
# of done (check_requirements Q12 holds this). Switching on inserts each text where its first item says. Only what a check of this
# builder can prove is saved as a number; a physical test stays a brief link with status open until it is done.
HELD = (
    ('project_chat.METHOD, step 4, after "the target safety factor"',
     '; save as numbers only what a check of this builder can prove: each deciding one (load, weight, cost, clearance ...) as a requirement '
     'with its unit, limit and source (deliverables requirements); a physical test such as a water or tug test stays a brief link with status '
     'open and the test it needs (deliverables links)'),
    ('project_chat.METHOD, step 4, after "iterate until every margin passes"',
     '; link each requirement to the check that proves it (deliverables proofs) and run it again after a change makes it stale'),
    ('project_turn.DELIVERABLES, at its end',
     ' REQUIREMENTS IN NUMBERS, only for what a check of this builder can prove: {"requirements":[{id, text, quantity, unit, max and/or min '
     '(or pass: true for a yes/no requirement), source:{kind brief|input|answer|standard|derived, ref, note}}]} saves each requirement as a '
     'number to prove (ref: a brief requirement key, an owner input key, an answered question id, the https address of a standard, or the id '
     'of the requirement it is derived from with how in note; {id, remove: true} removes one). A physical test such as a water or tug test '
     'stays a brief link with status open and the test it needs. {"proofs":[{requirement, checks:[{ref, metric}]}]} sets the checks that '
     'prove a requirement (ref: the evidence ref of a calculation or check, study:<study id> for a stress study, or bom for the BOM total; '
     'metric: the result read, such as value, distanceMm, peakMPa, massKg, total or pass; only a check of the current design is taken). '
     '{"table": true}: each requirement with its result, margin and status (met, not met, stale, not checked), computed from the records '
     'after the writes of the same call: a check of an older design is stale until it is run again and linked again.'),
    ('project_review.records_tool, its description, after "requirement links"',
     ', the requirements in numbers with their computed status'),
)
