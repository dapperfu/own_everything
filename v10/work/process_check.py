"""Manufacturing rules per part and method, for the Manufacturing data and the agent: measured in the CAD Python, judged here.

A made part is measured once per geometry. A printed part's mesh (print_measure.py) is keyed by the mesh's hash and its print
frame; a milled part's exact solid (cnc_measure.py, rebuilt from its features) by its resolved features. Results are kept
under guides/process-rules/<code>/, where <code> is a hash of the measuring code, so a change to that code measures again.
Judging (process_rules) is quick and runs on every call, so a shop's or a printer's own limits apply without measuring again.

measure: 'cached' only reads what was measured (the page's data: a part not measured yet is not_checked, never ok); 'wait'
measures what is missing before it answers (the agent's check, its print plan and its shop lookup for one component). Each
part gets processRules: one result per technology its process names (FDM, SLA, SLS, MJF) for printing, one for CNC milling,
and for a milled part one more per shop whose record carries its own limits (processRulesByShop).

Measuring runs one part after another in a CAD Python process, and each result is kept as soon as it comes, so the other
parts still get their results: a part that runs past PART_TIMEOUT is kept as timed out (not_checked; it never counts as ok) and
measured again on a call that waits once RETRY has passed, and the next parts go on in a new process. One call waits at most
TIMEOUT for measuring; the parts it did not reach are left for the next call."""

import hashlib
import json
import math
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import tempfile
import threading
import time
import zlib
from functools import lru_cache
from tempfile import NamedTemporaryFile

import cad_history as cad
import process_rules as rules
import projects

HERE = Path(__file__).resolve().parent
MEASURERS = (HERE / 'print_measure.py', HERE / 'cnc_measure.py', HERE / 'feature_cad.py', HERE / 'feature_schema.py',
             HERE.parent / 'model' / 'cadlib.py')
FACES = ('-Z', '+Z', '-X', '+X', '-Y', '+Y')
STATES = ('ok', 'failed', 'not_checked')
TIMEOUT = 300          # s: the longest one call waits for measuring
PART_TIMEOUT = 120          # s: the longest one part may take (the board's printed parts took 0.3 to 4.8 s each)
RETRY = 3600          # s: a part that ran out of time is measured again after this
TECHNOLOGIES = (('fdm', r'\b(FDM|FFF|filament|fused (deposition|filament))'), ('sla', r'\b(SLA|DLP|stereolithograph\w*|resin)\b'),
                ('sls', r'\b(SLS|selective laser sintering)\b'), ('mjf', r'\b(MJF|multi ?jet fusion)\b'))
METALS = (r'\b(alumin\w*|steel|stainless|inox|brass|bronze|copper|titanium|magnesium|zinc|iron|metal|6061|6063|6082|7075|5052|5083|2024'
          r'|AW-?\d{4}|AlMg\w*|S235\w*|S355\w*|C45|42CrMo4|1\.4\d{3})\b')
PLASTICS = (r'\b(POM\w*|acetal|delrin|nylon|PA\d*|polyamide|ABS|PC|polycarbonate|PEEK|PTFE|teflon|HDPE|UHMW\w*|PE|PP|polypropylene'
            r'|PMMA|acrylic|PVC|PETG?|PEI|ultem|PBT|PPS|plastic|polymer)\b')
NOT_YET = {'unmeasured': {'*': 'Not measured yet: the agent\'s manufacturing check measures it.'}}


def technologies(process, fdm=False):
    """The printing technologies a process names, in the rules' words (PA12 'SLS or MJF' names both)."""
    found = [t for t, words in TECHNOLOGIES if re.search(words, process or '', re.I)]
    if fdm and 'fdm' not in found:
        found.insert(0, 'fdm')
    return found


def material_class(text):
    """Classify a material name as metal or plastic by keyword; None when it names neither or both (a rule that depends on it then
    says so)."""
    metal, plastic = (re.search(p, str(text or ''), re.I) for p in (METALS, PLASTICS))
    return 'metal' if metal and not plastic else 'plastic' if plastic and not metal else None


@lru_cache(maxsize=4)
def _code(stamps):
    digest = hashlib.sha256()
    for path in MEASURERS:
        if path.is_file():
            digest.update(path.read_bytes())
    return digest.hexdigest()[:16]


def code():
    """A hash of the measuring code: measurements are kept per version of it."""
    return _code(tuple(p.stat().st_mtime_ns if p.is_file() else 0 for p in MEASURERS))


def folder():
    path = projects.ROOT / 'guides' / 'process-rules' / code()
    path.mkdir(parents=True, exist_ok=True)
    return path


def _load(key):
    path = folder() / (key + '.json')
    return json.loads(path.read_bytes()) if path.is_file() else None


def _store(key, measured):
    with NamedTemporaryFile(dir=folder(), delete=False, suffix='.tmp') as out:
        out.write(json.dumps(measured, separators=(',', ':')).encode())
    Path(out.name).replace(folder() / (key + '.json'))


def _due(measured):
    """Whether a kept result is measured again: one that ran out of time or stopped the measuring, once its time has come."""
    return 'retry' in measured and time.time() >= measured['retry']


def _later(why):
    return dict(error=why + '; a later check measures it again.', retry=time.time() + RETRY)


def _lines(stream, into):
    for line in iter(stream.readline, b''):
        into.put(line)
    into.put(None)


def _last(errors):
    errors.seek(0)
    lines = errors.read().decode(errors='replace').strip().splitlines()
    return lines[-1][:300] if lines else 'no reason given'


def _session(jobs, deadline):
    """One measuring process over jobs, in order: ({key: result} for the parts it finished, why it ended early). Why: None when
    every part came back, 'deadline' when the call's time ran out, 'part' when a part ran past PART_TIMEOUT or stopped the
    process (its result then says so, with a time to try again), or the reason the process stopped before its first part."""
    done = {}
    with tempfile.TemporaryFile() as errors:
        child = subprocess.Popen([cad.cad_python(), str(Path(__file__)), '--measure'], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                 stderr=errors)
        said = queue.Queue()
        threading.Thread(target=_lines, args=(child.stdout, said), daemon=True).start()
        try:
            try:
                child.stdin.write(json.dumps(jobs).encode())
                child.stdin.close()
            except OSError:
                pass          # it stopped before reading them all: why is read below
            current = started = None
            while True:
                limit = deadline if current is None else min(deadline, started + PART_TIMEOUT)
                try:
                    line = said.get(timeout=max(0.0, limit - time.monotonic()))
                except queue.Empty:
                    if current is not None and time.monotonic() >= started + PART_TIMEOUT:
                        done[current] = _later(f'Measuring took longer than {PART_TIMEOUT} s')
                        return done, 'part'
                    return done, 'deadline'
                if line is None:          # the process ended
                    if current is not None:
                        done[current] = _later('Measuring stopped on this part: ' + _last(errors))
                        return done, 'part'
                    return done, None if len(done) == len(jobs) else 'Measuring stopped: ' + _last(errors)
                try:
                    event = json.loads(line)
                except ValueError:
                    continue
                if event.get('start') in jobs:
                    current, started = event['start'], time.monotonic()
                elif event.get('key') in jobs:
                    done[event['key']] = event['measured']
                    current = None
        finally:
            if child.poll() is None:
                child.kill()
            child.wait()


def _measure(jobs, deadline=None):
    """Measure in the CAD Python, one part after another, and keep each result as soon as it comes: an error too, so a part
    that cannot be measured is not measured again on every call; a part that ran out of time or stopped the process with a time
    to try again, and the next parts go on in a new process. Parts not reached by the deadline (TIMEOUT from now unless given)
    are left for a later call, and so is everything when the process stops before its first part."""
    deadline = time.monotonic() + TIMEOUT if deadline is None else deadline
    out, left = {}, dict(jobs)
    while left and time.monotonic() < deadline:
        done, why = _session(left, deadline)
        for key, measured in done.items():
            _store(key, measured)
            out[key] = measured
            left.pop(key, None)
        if why != 'part':
            if why not in (None, 'deadline'):
                out.update({key: dict(error=why) for key in left})
            break
    return out


def _gather(jobs, measure, only=None, deadline=None):
    """{key: measured} for jobs ({key: a function making the job, called only when it must be measured}); with only (a set of
    keys), waiting measures just those. A part kept as timed out answers so until its time to try again; when a call waits,
    parts never measured go first."""
    if measure not in ('cached', 'wait'):
        raise ValueError('measure is cached or wait.')
    found, fresh, again = {}, {}, {}
    for key, make in jobs.items():
        cached = _load(key)
        if cached is not None:
            found[key] = cached
        if measure == 'wait' and (only is None or key in only) and (cached is None or _due(cached)):
            (fresh if cached is None else again)[key] = make()
    if fresh or again:
        found.update(_measure({**fresh, **again}, deadline))
    return found


def _world(point, frame):
    """A point in a part's own axes, placed where the part is (frame: its 4 x 4 placement, rows of [R | t])."""
    if not frame:
        return point
    return [round(sum(frame[i][j] * point[j] for j in range(3)) + frame[i][3], 4) for i in range(3)]


def _judge(method, measured, context, overrides=None, frame=None, where=''):
    """One result; a measurement that stopped is given as the reason, not as a result. Places are given where the part is in the design."""
    if measured is None:
        measured = NOT_YET
    elif 'error' in measured:
        measured = {'unmeasured': {'*': 'Could not be measured: ' + measured['error']}}
    result = rules.evaluate(method, measured, context, overrides)
    for finding in result['findings']:
        if 'at' in finding['location']:
            finding['location']['at'] = _world(finding['location']['at'], frame)
    if where:
        result['limitsFrom'] = where
    return result


def _unknown(method, why, **context):
    return dict(method=method, status='not_checked', summary='NOT CHECKED · ' + why, findings=[], rules={}, unchecked={'*': why},
                limits={}, context=context, measured=None)


def _mesh_job(db, item):
    """A printed part's measuring job: its mesh, to be measured in the planner's axes (its print frame when it has one)."""
    row = db.execute('SELECT payload FROM cad_asset WHERE hash=?', (item['mesh'],)).fetchone()
    geo = json.loads(zlib.decompress(row[0]))
    return dict(kind='mesh', v=geo['v'], f=geo['f'], frame=item.get('printFrame'))


def printing(db, items, rows, printer=None, measure='cached', deadline=None):
    """processRules on each printed row of the bed planner (workshop.prepare's rows; items: print_beds.catalog's): one result
    per technology its process names. An FDM part is judged against the printer it is planned on (its build volume).
    deadline: when a waiting call stops measuring (time.monotonic(); TIMEOUT from now unless given)."""
    plan, jobs = [], {}
    for row in rows:
        item = items.get(row['id'])
        if not item or not (row.get('additive') or row.get('method') == 'printing'):
            continue
        has_mesh = bool(item.get('mesh')) and db.execute('SELECT 1 FROM cad_asset WHERE hash=?', (item['mesh'],)).fetchone()
        key = hashlib.sha256(cad.encode(['mesh', item['mesh'], item.get('printFrame')])).hexdigest() if has_mesh else None
        if key:
            jobs[key] = lambda item=item: _mesh_job(db, item)
        plan.append((row, item, key))
    measured = _gather(jobs, measure, deadline=deadline)
    for row, item, key in plan:
        techs = technologies(item.get('process', ''), item.get('fdm'))
        if not key:
            row['processRules'] = [_unknown('printing', 'This part has no mesh in this revision.')]
        elif not techs:
            row['processRules'] = [_unknown('printing', 'Its process names no printing technology the rules cover (FDM, SLA, SLS '
                                                        'or MJF): name it on the component.', process=item.get('process', ''))]
        else:
            face = row.get('face') if row.get('face') in FACES else None
            row['processRules'] = [
                _judge('printing', measured.get(key), dict(technology=tech, face=face),
                       rules.printer_limits(printer) if tech == 'fdm' and printer else {}, item.get('printFrame'),
                       (printer or {}).get('name', '') if tech == 'fdm' and printer else '')
                for tech in techs]
    return rows


def cnc(db, pid, rid, rows, providers=(), measure='cached', only='', deadline=None):
    """processRules on each milled row of the Manufacturing data (manufacturers.stores' parts): the published rules, and in
    processRulesByShop one result per shop whose record carries its own milling limits. only: the one component a wait
    measures (the others answer from what was measured); deadline: as for printing."""
    _, doc = cad.rev(db, pid, rid)
    plan, jobs, mine = [], {}, set()
    for row in rows:
        if row.get('process') != 'cnc':
            continue
        part = doc['parts'].get(row['id']) or {}
        if not part.get('features') or not part.get('tip'):
            plan.append((row, None, None))
            continue
        resolved = cad.resolve(doc['parts'], [row['id']])[row['id']]
        key = hashlib.sha256(cad.encode(['brep', resolved['features']])).hexdigest()
        jobs[key] = lambda features=resolved['features'], part=row['id']: dict(kind='brep', features=features,
                                                                               about=dict(project=pid, revision=rid, part=part))
        if row['id'] == only:
            mine.add(key)
        plan.append((row, key, resolved['frame']))
    measured = _gather(jobs, measure, mine if only else None, deadline)
    shops = [(p['id'], p['name']) + rules.provider_limits(p, 'cnc') for p in providers]
    shops = [s for s in shops if s[2] or s[3]]
    for row, key, frame in plan:
        kind = material_class(row.get('material'))
        context = dict(materialClass=kind, metalClass=rules.metal_class(row.get('material'), kind))
        if not key:
            row['processRules'] = [_unknown('cnc', 'This part has no exact geometry (only a mesh): milling is checked on its CAD '
                                                   'features.', **context)]
            continue
        row['processRules'] = [_judge('cnc', measured.get(key), context, frame=frame)]
        if shops:
            row['processRulesByShop'] = {sid: _judge('cnc', measured.get(key), rules.context_from(given, **context), overrides,
                                                     frame, name) for sid, name, overrides, given in shops}
    return rows


def check(db, pid, revision=None, component='', method='', *, provider='', technology='', measure='wait', kit='mine'):
    """The agent's check: every made part of a method (or one component) with its processRules, measured before answering.
    technology replaces the process words for printing (to judge a part for another kind of printer); provider applies one
    shop's own milling limits. Printing and milling share one TIMEOUT for measuring."""
    import manufacturers
    import print_beds
    import workshop
    deadline = time.monotonic() + TIMEOUT
    rid, doc = cad.rev(db, pid, revision)
    if component and component not in doc['parts']:
        raise ValueError('Choose a component of this revision.')
    if method not in ('', 'printing', 'cnc'):
        raise ValueError('Choose method printing or cnc, or leave it empty for both.')
    if technology and technology not in ('fdm', 'sla', 'sls', 'mjf'):
        raise ValueError('Choose technology fdm, sla, sls or mjf.')
    parts = []
    if method in ('', 'printing'):
        _, items = print_beds.catalog(db, pid, rid, kit)
        items = {k: v for k, v in items.items() if not component or k == component}
        if technology:
            items = {k: dict(v, process=technology.upper(), fdm=technology == 'fdm', additive=True) for k, v in items.items()}
        workshop.schema(db)
        machines = workshop.machines(db)
        project, _, choices, _, _ = workshop.project_settings(db, pid, rid, kit)
        printer = next((m for m in machines if m['id'] == project.get('printer')), machines[0] if len(machines) == 1 else None)
        rows = [dict(id=k, name=v['name'], process=v['process'], material=v['material'], additive=v['additive'],
                     face=(choices.get(k) or {}).get('face', v.get('designFace', '-Z')))
                for k, v in items.items() if v['additive']]
        for row in printing(db, items, rows, printer, measure, deadline):
            parts.append(dict(id=row['id'], name=row['name'], method='printing', process=row['process'], material=row['material'],
                              results=row['processRules']))
    if method in ('', 'cnc'):
        _, rows = manufacturers.parts(db, pid, rid, kit, 'frame')
        rows = [r for r in rows if r['process'] == 'cnc' and (not component or r['id'] == component)]
        shops = [p for p in manufacturers.directory() if p['id'] == provider] if provider else []
        if provider and not shops:
            raise ValueError('No supplier record named ' + provider + '.')
        for row in cnc(db, pid, rid, rows, shops, measure, deadline=deadline):
            results = list(row['processRules']) + [dict(r, shop=sid) for sid, r in (row.get('processRulesByShop') or {}).items()]
            parts.append(dict(id=row['id'], name=row['name'], method='cnc', process=row['operations'], material=row['material'],
                              results=results))
    if component and not parts:
        raise ValueError('This component is neither 3D printed nor CNC milled in this revision (its process names neither).')
    counts = {s: sum(r['status'] == s for p in parts for r in p['results']) for s in STATES}
    return dict(revision=rid, parts=parts,
                summary=f'{len(parts)} parts · ' + (', '.join(f'{n} {s.replace("_", " ")}' for s, n in counts.items() if n) or 'nothing to check'))


def _finite(value):
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {k: _finite(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_finite(v) for v in value]
    return value


def _one(job):
    """In the CAD Python: one job's figures (a part that fails is reported with its error). A job's about (project, revision, part: the
    first that asked for these figures) goes into a kernel failure's record."""
    import kernel_log
    try:
        about = job.get('about') if isinstance(job.get('about'), dict) else {}
        with kernel_log.watch('shop-rule measuring', **{k: about.get(k) for k in kernel_log.CONTEXT_FIELDS}):
            if job['kind'] == 'mesh':
                import numpy as np
                import print_measure
                v = np.asarray(job['v'], float)
                if job.get('frame'):          # the planner's axes: undo the part's placement, as print_beds.read_mesh does
                    frame = np.asarray(job['frame'], float)[:3]
                    v = (v - frame[:, 3]) @ frame[:, :3]
                return print_measure.measure(v, job['f'])
            if job['kind'] == 'brep':
                import cnc_measure
                kernel_log.note(job=dict(kind=job['kind'], features=job['features']))          # (a mesh job is left out: its triangles come from the saved part)
                return cnc_measure.measure(job['features'])
            raise ValueError('Unknown measuring job.')
    except Exception as exc:
        return dict(error=(type(exc).__name__ + ': ' + str(exc))[:300])


def serve():
    """In the CAD Python: measure the jobs on the input one after another, and say each one's start and then its result on a
    line of their own as soon as they are known (anything else printed goes with the errors)."""
    report = os.fdopen(os.dup(1), 'w')
    os.dup2(2, 1)
    for key, job in json.load(sys.stdin).items():
        report.write(json.dumps({'start': key}) + '\n')
        report.flush()
        report.write(json.dumps({'key': key, 'measured': _finite(_one(job))}, separators=(',', ':')) + '\n')
        report.flush()


if __name__ == '__main__':
    if sys.argv[1:] != ['--measure']:
        raise SystemExit('Usage: process_check.py --measure < jobs.json')
    serve()
