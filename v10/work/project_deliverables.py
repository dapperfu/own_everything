"""The definition of done, enforced in code (9 Dec 2026). Before a project agent may reply that a design is done, check() reads the
saved records of the current revision:
  concept       the concept step was recorded (buy / simplest single part, scored, screened)
  questions     every READY question answered or ASSUMED with a source; the delivery destination known
  drawings      a drawing per made part, generated and inspected (inspect_export) on geometry equal to the current part
  exports       STEP for every made part (inside its inspected drawing), DXF for flat parts (a bent part's STEP when its solid has bends),
                print beds for printed parts
  guide         the assembly guide built (not pending) with 0 holds, every part in it and text on every step
  bom           maker part numbers, live local links, prices, quantities with spares and totals (the agent's bom lines)
  requirements  every requirement of the turn's brief linked to its evidence: a calculation, check, drawing, study, answer or source
  review        no open item of the assembly and BOM review (known defects are fixed, not left as notes)
  jobs          no job of this project still running
  geometry      real curves: no thin stacked layers or stepped outline approximating a curve, no ring outside its outer ring
  render        the current geometry was looked at with the render tool
  processes     every made part uses a process the owner has (their words, their workshop, a choice they made)
  references    reference objects (what the owner has, or what is modelled to design around) are never made, bought or installed
The conversation loop (project_chat.respond) sends the agent back with the failing list (bounded retries); whatever stays open is
reported in the reply. The agent writes its links, BOM lines and review-finding answers with the deliverables tool (record())."""
import datetime
import hashlib
import json
import re
import time
from urllib.parse import urlsplit

import cad_history as cad
import common as W
import projects as P

SCHEMA = '''
CREATE TABLE IF NOT EXISTS deliverable_evidence(project TEXT NOT NULL, kind TEXT NOT NULL, key TEXT NOT NULL, revision INTEGER NOT NULL,
 data TEXT NOT NULL, at REAL NOT NULL, PRIMARY KEY(project,kind,key,revision));
CREATE TABLE IF NOT EXISTS requirement_link(project TEXT NOT NULL, rkey TEXT NOT NULL, text TEXT NOT NULL, status TEXT NOT NULL,
 evidence TEXT NOT NULL, at REAL NOT NULL, PRIMARY KEY(project,rkey));
CREATE TABLE IF NOT EXISTS bom_line(project TEXT NOT NULL, component TEXT NOT NULL, data TEXT NOT NULL, at REAL NOT NULL,
 PRIMARY KEY(project,component));
CREATE TABLE IF NOT EXISTS review_finding(project TEXT NOT NULL, message INTEGER NOT NULL, fid TEXT NOT NULL, data TEXT NOT NULL,
 status TEXT NOT NULL DEFAULT 'open', resolution TEXT, at REAL NOT NULL, PRIMARY KEY(project,message,fid));
'''
EU = set('AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE'.split())
FLAT = re.compile(r'laser|plasma|water ?jet|sheet|bend|punch|router|cnc[- ]cut|profile cut|cut from|flat', re.I)
PRINTED = re.compile(r'print|fdm|fff|sla\b|sls\b|mjf', re.I)
LINK_DAYS, PRICE_DAYS = 30, 60
EVIDENCE_KINDS = ('calculation', 'check', 'study', 'drawing', 'source', 'answer', 'test')
STATUSES = ('met', 'open', 'n/a')


def ensure(db):
    P.create_missing(db, SCHEMA)          # (16 Dec) only what is missing: no write, and no write lock, when the tables are there


# ---------------------------------------------------------------- what the agent's tools leave behind (the tool wrapper records it)
def record_evidence(db, pid, kind, key, revision, data):
    ensure(db)
    db.execute('INSERT OR REPLACE INTO deliverable_evidence VALUES(?,?,?,?,?,?)', (pid, kind, key, int(revision or 0), json.dumps(data, ensure_ascii=False), time.time()))


def evidence(db, pid, kind, key=None):
    ensure(db)
    sql = 'SELECT * FROM deliverable_evidence WHERE project=? AND kind=?' + (' AND key=?' if key is not None else '') + ' ORDER BY at DESC'
    return [dict(r, data=json.loads(r['data'])) for r in db.execute(sql, (pid, kind, key) if key is not None else (pid, kind))]


def page_key(url):
    try:
        u = urlsplit(str(url).strip())
    except ValueError:
        return ''
    if not u.hostname:
        return ''
    host = u.hostname.lower().removeprefix('www.')
    return host + (u.path.rstrip('/') or '')


def part_signature(part):
    keep = {k: part.get(k) for k in ('features', 'tip', 'manufacturing', 'mesh', 'policy', 'drivers', 'instanceOf')}
    return hashlib.sha256(json.dumps(keep, sort_keys=True, default=str).encode()).hexdigest()[:20]


def record_inspection(db, pid, receipt, kind, component):
    """inspect_export read a drawing or the assembly guide: keep what it saw (STEP and DXF attachments) against the part's geometry"""
    if not isinstance(receipt, dict) or receipt.get('inspected') is False or not receipt.get('revision'):
        return
    rid = receipt['revision']
    if kind == 'drawing':
        _, doc = cad.rev(db, pid, rid)
        part = doc['parts'].get(component)
        if not part:
            return
        names = [a.get('name', '') for a in receipt.get('attachments') or []]
        steps = [a for a in receipt.get('attachments') or [] if a.get('name', '').lower().endswith(('.step', '.stp'))]
        record_evidence(db, pid, 'drawing', component, rid, dict(
            signature=part_signature(part), pages=receipt.get('pages'), sha256=receipt.get('sha256'),
            step=any(n.lower().endswith(('.step', '.stp')) for n in names),
            stepValid=all(a.get('valid') is not False for a in steps),
            bends=max((len(a.get('bends') or []) for a in steps), default=0),          # (the bends the inspection found in the STEP)
            dxf=any(n.lower().endswith('.dxf') for n in names), attachments=names[:12]))
    elif kind == 'assembly':
        record_evidence(db, pid, 'guide', '', rid, dict(pages=receipt.get('pages'), sha256=receipt.get('sha256')))


def geometry_signature(doc):
    """what a render shows: every solid and where it is"""
    return hashlib.sha256(json.dumps({k: [p.get('mesh'), p.get('placement'), p.get('instanceOf'), p.get('tip')] for k, p in doc['parts'].items()},
                                     sort_keys=True, default=str).encode()).hexdigest()[:20]


def record_render(db, pid, rid, view=''):
    _, doc = cad.rev(db, pid, rid)
    record_evidence(db, pid, 'render', view or 'views', rid, dict(signature=geometry_signature(doc)))


def record_print_plan(db, pid, result):
    if not isinstance(result, dict) or not result.get('revision'):
        return
    _, doc = cad.rev(db, pid, result['revision'])
    parts = [r.get('id') or r.get('part') for r in result.get('parts') or [] if isinstance(r, dict)]
    record_evidence(db, pid, 'print_plan', '', result['revision'], dict(
        beds=len(result.get('beds') or []), parts=[p for p in parts if p],
        signatures={k: part_signature(p) for k, p in doc['parts'].items() if printed(p)}))


def record_page(db, pid, url, blocked=False, title=''):
    key = page_key(url)
    if key:
        record_evidence(db, pid, 'page', key, 0, dict(url=str(url)[:600], blocked=bool(blocked), title=W._line(title, 160)))


# ---------------------------------------------------------------- the design's parts
def mfg(part):
    return part.get('manufacturing') or {}


def bought(part):
    import project_rules
    return project_rules.role(part) == 'bought'


def printed(part):
    return bool(mfg(part).get('print')) or bool(PRINTED.search(str(mfg(part).get('process') or '')))


def flat(part):
    source = mfg(part).get('orderSource') or {}
    return bool(source.get('sheetStock')) or bool(FLAT.search(str(mfg(part).get('process') or '')))


def bent(part):
    """the process bends the sheet, read by the router the drawing reads (whose drawing then embeds no laser DXF): the shop quotes a bent
    part from its 3D solid and develops the blank itself, so its STEP is its fabrication file (PCBWay,
    https://www.pcbway.com/blog/Sheet_Metal/Sheet_Cutting_Design_Guidelines_b0e8981b.html: vector files for flat parts, a 3D solid for
    bent parts, one sheet-metal body a file)"""
    from manufacturers import route
    return route(str(mfg(part).get('process') or '')) == 'bend'


def masters(doc):
    """{key: part} of every physical kind of part to make or buy (an occurrence counts as its master; a reference object is neither)"""
    import project_rules
    return {k: p for k, p in doc['parts'].items() if not p.get('instanceOf') and project_rules.role(p) != 'reference' and (p.get('tip') or bought(p))}


def occurrences(doc, key):
    return sum(1 for k, p in doc['parts'].items() if k == key or p.get('instanceOf') == key)


def made(doc):
    return {k: p for k, p in masters(doc).items() if not bought(p) and p.get('tip')}


def assembly(doc, pid, rid):
    if (cad.review_folder(pid, rid) / 'assembly_steps.json').is_file():
        return True
    return sum(1 for p in doc['parts'].values() if p.get('tip') or bought(p)) > 1 and any(
        p.get('placement', {}).get('parent') or p.get('mates') for p in doc['parts'].values())


# ---------------------------------------------------------------- the agent's records (the deliverables tool)
def requirements(db, pid, mid):
    """[(key, text)] of the turn's brief: the AI brief's requirements, or each owner note and prompt when only the originals exist"""
    import project_brief
    version = project_brief.turn_version(db, pid, mid) if mid is not None else (project_brief.snapshot(db, pid) or {'version': None})['version']
    row = db.execute('SELECT synthesis,sources FROM brief_version WHERE project=? AND version=?', (pid, version)).fetchone() if version else None
    if row is None:
        return []
    if not row['synthesis']:
        # an answer delivered mid-turn re-pins the turn to a newer input snapshot that has no AI brief yet: the turn's requirements
        # are still those of the newest AI brief before it
        prior = db.execute('SELECT synthesis,sources FROM brief_version WHERE project=? AND version<? AND synthesis IS NOT NULL ORDER BY version DESC LIMIT 1',
                           (pid, version)).fetchone()
        row = prior or row
    return keyed(row)


def keyed(row):
    """[(key, text)] of one brief version row: the AI brief's requirements, else the owner's own notes and prompts (project_requirements
    reads the newest row the same way without pinning a turn)"""
    if row['synthesis']:
        items = [r['text'] for r in json.loads(row['synthesis']).get('requirements', [])]
        prefix = 'R'
    else:
        items = [s['text'] for s in json.loads(row['sources']) if s['kind'] in ('note', 'prompt', 'import') and str(s.get('text') or '').strip()]
        prefix = 'I'
    return [(prefix + hashlib.sha256(' '.join(t.split()).casefold().encode()).hexdigest()[:10], t) for t in items]


def clean_link(db, pid, raw, known):
    if not isinstance(raw, dict) or set(raw) - {'requirement', 'status', 'evidence', 'note'}:
        raise ValueError('links: [{requirement (its key from list), status met|open|n/a, evidence [{kind, ref, note}], note}].')
    key = raw.get('requirement')
    if key not in known:
        raise ValueError('Unknown requirement key %s: read deliverables {"list": true} for the keys.' % str(key)[:20])
    status = raw.get('status')
    if status not in STATUSES:
        raise ValueError('status: met, open or n/a.')
    rows = raw.get('evidence') or []
    if not isinstance(rows, list) or len(rows) > 12 or (status == 'met' and not rows):
        raise ValueError('A met requirement needs 1 to 12 evidence items.')
    out = []
    jobs = {j['id']: j for j in W.job_list(directory=jobs_dir(pid))}
    for e in rows:
        if not isinstance(e, dict) or e.get('kind') not in EVIDENCE_KINDS or not isinstance(e.get('ref'), str) or not e['ref'].strip():
            raise ValueError('evidence: {kind: ' + '|'.join(EVIDENCE_KINDS) + ', ref, note}.')
        ref, kind = e['ref'].strip(), e['kind']
        if kind in ('calculation', 'check', 'study'):
            if ref not in jobs or jobs[ref].get('state') != 'done':
                raise ValueError(f'{kind} {ref[:40]}: the id of a finished job of this project (each tool result gives its evidence ref).')
        elif kind == 'drawing':
            if not evidence(db, pid, 'drawing', ref):
                raise ValueError(f'drawing {ref[:40]}: a component whose drawing you inspected with inspect_export.')
        elif kind == 'source':
            if not re.match(r'^https://[^\s/]+\.[^\s]+$', ref):
                raise ValueError('source: an https URL.')
        elif kind == 'answer':
            if not db.execute('SELECT 1 FROM ask_item WHERE project=? AND (id=? OR question=?) AND answered IS NOT NULL', (pid, ref, ref)).fetchone():
                raise ValueError(f'answer {ref[:40]}: an answered owner question.')
        out.append(dict(kind=kind, ref=ref[:600], note=W._line(e.get('note'), 300)))
    return dict(status=status, evidence=out, note=W._line(raw.get('note'), 300))


def clean_bom(db, pid, doc, raw):
    if not isinstance(raw, dict) or not isinstance(raw.get('component'), str):
        raise ValueError('bom: [{component, ...}] (see the example).')
    key = raw['component']
    parts = masters(doc)
    if key not in parts:
        if key in doc['parts'] and __import__('project_rules').role(doc['parts'][key]) == 'reference':
            raise ValueError(f'{key[:60]} is a reference object (the owner has it, or it is modelled to design around): it is never bought or listed.')
        raise ValueError(f'{key[:60]}: a component of the current revision (a master, not an occurrence).')
    part = parts[key]
    allowed = {'component', 'link', 'region', 'price', 'buyQty', 'packQty', 'made', 'note'}
    if set(raw) - allowed:
        raise ValueError('bom line: unknown fields ' + ', '.join(sorted(set(raw) - allowed)) + '.')
    out = dict(component=key, note=W._line(raw.get('note'), 300), signature=part_signature(part))
    buy = bought(part)
    for field in ('buyQty', 'packQty'):
        if field in raw and (type(raw[field]) is not int or not 1 <= raw[field] <= 100000):
            raise ValueError(field + ': a whole number of at least 1.')
    out.update(buyQty=raw.get('buyQty', occurrences(doc, key)), packQty=raw.get('packQty', 1))
    if buy:
        link = raw.get('link') or (mfg(part).get('orderSource') or {}).get('url')
        if not link or not re.match(r'^https://[^\s/]+\.[^\s]+$', str(link)):
            raise ValueError(key + ': link, the https page where the owner buys it locally.')
        region = str(raw.get('region') or '').strip()
        if not re.fullmatch(r'(worldwide|EU|[A-Z]{2})(,(EU|[A-Z]{2}))*', region):
            raise ValueError(key + ': region it ships to: a country code (ES), EU, worldwide, or a list (ES,PT).')
        out.update(link=link, region=region)
    else:
        m = raw.get('made')
        if not isinstance(m, dict) or not m.get('where'):
            raise ValueError(key + ': made {process, where (the shop or the owner\'s machine)}, and price with its basis.')
        out['made'] = dict(process=W._line(m.get('process') or mfg(part).get('process'), 120), where=W._line(m['where'], 160))
    price = raw.get('price')
    if not isinstance(price, dict) or type(price.get('amount')) not in (int, float) or price['amount'] < 0 or not re.fullmatch(r'[A-Z]{3}', str(price.get('currency') or '')):
        raise ValueError(key + ': price {amount, currency, per each|pack, source (https) or basis, checked YYYY-MM-DD}.')
    if price.get('per', 'each') not in ('each', 'pack'):
        raise ValueError(key + ': price.per each or pack.')
    if not price.get('source') and not price.get('basis'):
        raise ValueError(key + ': the price needs its source (https) or basis.')
    try:
        checked = datetime.date.fromisoformat(str(price.get('checked')))
    except ValueError:
        raise ValueError(key + ': price.checked, the date you read it (YYYY-MM-DD).') from None
    out['price'] = dict(amount=float(price['amount']), currency=price['currency'], per=price.get('per', 'each'), source=str(price.get('source') or '')[:600],
                        basis=W._line(price.get('basis'), 240), checked=checked.isoformat())
    return out


# the deliverables tool's writes, in the order record() makes them: a requirement first and its proofs last, so one call may save a
# requirement, record the BOM lines and prove its cost by their total
WRITES = ('requirements', 'links', 'bom', 'findings', 'proofs')


def record(db, pid, mid, request):
    """the deliverables tool's writes: links (requirement -> evidence), bom lines, findings (answers to the reviewer); requirements as
    numbers and the checks that prove them (project_requirements)"""
    ensure(db)
    out = {}
    if request.get('requirements') is not None:
        import project_requirements as RQ
        out['requirements'] = RQ.save(db, pid, mid, request['requirements'])
    if request.get('links') is not None:
        known = dict(requirements(db, pid, mid))
        if not isinstance(request['links'], list) or len(request['links']) > 200:
            raise ValueError('links: a list.')
        saved = []
        for raw in request['links']:
            link = clean_link(db, pid, raw, known)
            db.execute('INSERT OR REPLACE INTO requirement_link VALUES(?,?,?,?,?,?)',
                       (pid, raw['requirement'], known[raw['requirement']], link['status'], json.dumps(link, ensure_ascii=False), time.time()))
            saved.append(raw['requirement'])
        out['linked'] = saved
    if request.get('bom') is not None:
        _, doc = cad.rev(db, pid)
        if not isinstance(request['bom'], list) or len(request['bom']) > 300:
            raise ValueError('bom: a list of lines.')
        lines = [clean_bom(db, pid, doc, raw) for raw in request['bom']]
        for line in lines:
            db.execute('INSERT OR REPLACE INTO bom_line VALUES(?,?,?,?)', (pid, line['component'], json.dumps(line, ensure_ascii=False), time.time()))
        out['bom'] = [line['component'] for line in lines]
    if request.get('findings') is not None:
        if not isinstance(request['findings'], list):
            raise ValueError('findings: [{id, status fixed|corrected|disputed|open, evidence}].')
        answered = []
        for f in request['findings']:
            if not isinstance(f, dict) or f.get('status') not in ('fixed', 'corrected', 'disputed', 'open'):
                raise ValueError('findings: [{id, status fixed|corrected|disputed|open, evidence}].')
            if f['status'] != 'open' and not str(f.get('evidence') or '').strip():
                raise ValueError(f"finding {f.get('id')}: {f['status']} needs its evidence (what you changed or checked, with the revision or record).")
            hit = db.execute('UPDATE review_finding SET status=?,resolution=? WHERE project=? AND message=? AND fid=?',
                             (f['status'], W._line(f.get('evidence'), 600), pid, mid, str(f.get('id'))))
            if not hit.rowcount:
                raise ValueError(f"No finding {str(f.get('id'))[:20]} in this turn's review.")
            answered.append(f.get('id'))
        out['findings'] = answered
    if request.get('proofs') is not None:
        import project_requirements as RQ
        out['proofs'] = RQ.prove(db, pid, mid, request['proofs'])
    return out


def save_findings(db, pid, mid, findings):
    ensure(db)
    for f in findings:
        db.execute('INSERT OR REPLACE INTO review_finding(project,message,fid,data,status,resolution,at) VALUES(?,?,?,?,?,?,?)',
                   (pid, mid, f['id'], json.dumps(f, ensure_ascii=False), 'open', None, time.time()))


def findings(db, pid, mid):
    ensure(db)
    return [dict(json.loads(r['data']), status=r['status'], resolution=r['resolution'])
            for r in db.execute('SELECT * FROM review_finding WHERE project=? AND message=? ORDER BY fid', (pid, mid))]


# ---------------------------------------------------------------- the check
def jobs_dir(pid):
    return W.JOBS_DIR if pid == P.BOARD else str(P.ROOT / 'workspaces' / pid / 'work' / 'jobs')


def item(key, label, ok, detail='', fix='', na=False, rows=None):
    return dict(key=key, label=label, ok=bool(ok), na=na, detail=W._line(detail, 900), fix=W._line(fix, 400), rows=(rows or [])[:12])


def check_concept(db, pid, doc):
    import project_concepts
    if not doc['parts']:
        return item('concept', 'Concept step', True, 'No CAD yet.', na=True)
    record_ = project_concepts.latest(db, pid)
    if not record_:
        return item('concept', 'Concept step', False, 'No concept was recorded before the CAD.',
                    'Record 2-3 concepts with concept (buy / simplest single part, scored, screened) and say which one the design is.')
    return item('concept', 'Concept step', True, 'Chosen: %s. %s' % (next((c['name'] for c in record_['concepts'] if c['id'] == record_['chosen']), record_['chosen']), record_['why']))


def check_questions(db, pid):
    import project_questions as Q
    state = Q.listing(db, pid)
    missing = [x for b in state['batches'] if b['state'] != 'open' for x in b['items'] if x['state'] == 'open']
    rows = ['%s [%s]: no answer and no ASSUMED value' % (x['title'], x['id']) for x in missing]
    for x in state['assumptions']:          # (16 Dec) the owner skipped it, or answered in words, and it has no value yet (a skipped place is never asked)
        a = x['assumed'] or {}
        if a.get('value') is None and x['kind'] != 'location':
            rows.append('%s [%s]: %s' % (x['title'], x['id'], 'skipped by the owner, no value yet' if a.get('skipped') else 'answered in words, no value yet'))
    asked = any(x['kind'] == 'location' and x['state'] in ('open', 'assumed') for b in state['batches'] for x in b['items']) or any(
        x['kind'] == 'location' for x in state['assumptions'])
    # (16 Dec) only when it matters: something here is bought or made by a supplier, and the owner did not decline it (Q.destination_needed)
    if pid != P.BOARD and not asked and Q.destination_needed(db, pid):
        rows.append('The delivery destination is unknown: ask for it (a location question) or record an ASSUMED one with its basis.')
    waiting = [x['title'] for b in state['batches'] if b['state'] == 'open' for x in b['items'] if x['state'] == 'open']
    detail = ('%d open question(s) wait for the owner until their deadline: %s. ' % (len(waiting), ', '.join(waiting)) if waiting else '') + \
             ('%d ASSUMED value(s) in the register.' % len(state['assumptions']) if state['assumptions'] else '')
    return item('questions', 'Questions and assumptions', not rows, '; '.join(rows) if rows else detail or 'Nothing open.',
                'Record an ASSUMED value with its source for each: questions {"assume": [...]}.' if rows else '', rows=rows)


def check_drawings(db, pid, rid, doc):
    parts = made(doc)
    if not parts:
        return item('drawings', 'Drawings of made parts', True, 'No made part (bought parts only).', na=True), {}
    missing, seen = [], {}
    for key, part in parts.items():
        sig = part_signature(part)
        hit = next((e for e in evidence(db, pid, 'drawing', key) if e['data'].get('signature') == sig), None)
        if hit:
            seen[key] = hit
        else:
            missing.append(key)
    return item('drawings', 'Drawings of made parts', not missing,
                '%d of %d made parts have an inspected drawing of their current geometry.' % (len(seen), len(parts)) +
                (' Missing: ' + ', '.join(missing[:12]) if missing else ''),
                'inspect_export kind=drawing for each, on revision %d, and read the page.' % rid if missing else '', rows=missing), seen


def check_exports(db, pid, rid, doc, seen):
    parts = made(doc)
    if not parts:
        return item('exports', 'Fabrication files', True, 'No made part.', na=True)
    rows = []
    for key, part in parts.items():
        hit = seen.get(key)
        if hit and not (hit['data'].get('step') and hit['data'].get('stepValid', True)):
            rows.append(key + ': no valid STEP in its drawing package')
        if hit and flat(part) and not hit['data'].get('dxf') and not (bent(part) and hit['data'].get('bends')):
            rows.append(key + ': a flat part without a 1:1 DXF')
    printable = {k: p for k, p in parts.items() if printed(p)}
    if printable:
        plans = evidence(db, pid, 'print_plan', '')
        if not any(all(plan['data'].get('signatures', {}).get(k) == part_signature(p) for k, p in printable.items()) for plan in plans):
            rows.append('print beds: print_plan not run on the current printed geometry (%s)' % ', '.join(list(printable)[:8]))
    unchecked = [k for k in parts if k not in seen]
    detail = ('Files of %d made parts checked.' % (len(parts) - len(unchecked))) + (' Not yet inspected: ' + ', '.join(unchecked[:8]) if unchecked else '')
    return item('exports', 'Fabrication files (STEP, DXF, print beds)', not rows and not unchecked, '; '.join(rows) or detail,
                'Inspect each drawing (its STEP and DXF are read back) and run print_plan for printed parts.' if rows or unchecked else '', rows=rows + unchecked)


def check_guide(db, pid, rid, doc):
    if pid == P.BOARD or not rid or not assembly(doc, pid, rid):
        return item('guide', 'Assembly guide', True, 'A single part: no assembly guide.', na=True)
    folder, _ = cad.assembly_cache(pid, rid)
    import guide_jobs
    status = {}
    try:
        status = json.loads((folder / 'pdf.status.json').read_bytes())
    except (OSError, ValueError):
        pass
    try:
        built = guide_jobs.result(folder, 'pdf') is not None
    except ValueError:
        built = False
    rows = []
    if not built:
        rows.append('the guide PDF of revision %d is %s' % (rid, status.get('state') or 'not built'))
    viewer = folder / 'viewer.json'
    if viewer.is_file():
        data = json.loads(viewer.read_bytes())
        sections = data.get('story', {}).get('variants', {}).get('project', [])
        ops = [op for s in sections for op in s.get('ops', [])]
        holds = [' '.join(filter(None, [op.get('holdCue'), op.get('accessHold')])) for op in ops if op.get('holdCue') or op.get('accessHold')]
        rows += ['hold: ' + h for h in holds]
        rows += ['outside the guide: ' + str(p.get('name') or p.get('id')) for p in data.get('unassignedParts') or []]
        rows += ['step without text in %s' % s.get('title') for s in sections for op in s.get('ops', []) if not str(op.get('text') or '').strip()]
        detail = '%d steps, %d holds' % (len(ops), len(holds))
    else:
        rows.append('the assembly check of revision %d has not run' % rid)
        detail = 'not checked'
    if not evidence(db, pid, 'guide', '') or not any(e['revision'] == rid for e in evidence(db, pid, 'guide', '')):
        rows.append('the guide of revision %d was not opened (inspect_export kind=assembly)' % rid)
    return item('guide', 'Assembly guide', not rows, ('; '.join(rows[:6]) + ('…' if len(rows) > 6 else '')) if rows else 'Built and inspected: ' + detail,
                'Call inspect_export kind=assembly until it is built, read it, and fix each hold (mates, tools, retention).' if rows else '', rows=rows)


def destination(db, pid):
    try:
        import manufacturers
        _, dest = manufacturers.location(db, pid)
        return dest
    except Exception:
        return {}


def covers(region, country):
    regions = set(region.split(','))
    return 'worldwide' in regions or country in regions or (country in EU and 'EU' in regions)


def check_bom(db, pid, rid, doc):
    parts = masters(doc)
    if not parts:
        return item('bom', 'Bill of materials', True, 'No CAD parts yet.', na=True), None
    ensure(db)
    lines = {r['component']: json.loads(r['data']) for r in db.execute('SELECT * FROM bom_line WHERE project=?', (pid,))}
    dest = destination(db, pid)          # (12 Dec: the example board's too: Settings > Delivery, else BOARD_SHIP_TO)
    country = (dest or {}).get('country') or ''
    today = datetime.date.today()
    rows, totals = [], {}
    for key, part in parts.items():
        need = occurrences(doc, key)
        line = lines.get(key)
        if not line:
            rows.append(f'{key}: no BOM line (price, quantity, link)')
            continue
        if line.get('signature') != part_signature(part):
            rows.append(f'{key}: the part changed since its BOM line: check the price and link again')
        if line['buyQty'] * line['packQty'] < need:
            rows.append(f"{key}: buys {line['buyQty']}×{line['packQty']} for {need} needed")
        price = line['price']
        if (today - datetime.date.fromisoformat(price['checked'])).days > PRICE_DAYS:
            rows.append(f"{key}: price read on {price['checked']} (over {PRICE_DAYS} days ago)")
        amount = price['amount'] * line['buyQty'] * (1 if price['per'] == 'pack' else line['packQty'])
        totals[price['currency']] = totals.get(price['currency'], 0.0) + amount
        if bought(part):
            p = mfg(part).get('purchase') or {}
            if not p.get('manufacturer') or not p.get('mpn'):
                rows.append(f'{key}: no maker part number (manufacturing.purchase manufacturer and mpn)')
            if not country:
                rows.append(f'{key}: the destination is unknown, so the link cannot be checked as local')
            elif not covers(line['region'], country):
                rows.append(f"{key}: the link ships to {line['region']}, not {country}")
            pages = [e for e in evidence(db, pid, 'page', page_key(line['link'])) if not e['data'].get('blocked')]
            if not pages or time.time() - pages[0]['at'] > LINK_DAYS * 86400:
                rows.append(f"{key}: the link {line['link'][:80]} was not read live in the last {LINK_DAYS} days (read_page)")
    total = ' + '.join('%s %.2f' % (c, v) for c, v in sorted(totals.items()))
    return item('bom', 'Bill of materials', not rows, ('; '.join(rows[:8]) + ('…' if len(rows) > 8 else '')) if rows else
                '%d lines, total %s (delivered prices as recorded)' % (len(parts), total),
                'Record the lines with deliverables {"bom": [...]}: link read live, region, price with source and date, buyQty (and packQty) covering the need plus spares.' if rows else '',
                rows=rows), totals


def check_requirements(db, pid, mid, rid=None):
    import project_requirements as RQ
    known = requirements(db, pid, mid)
    # (the requirements saved as numbers, when there are any: each must be met by a check of the current design; a brief requirement
    # one of them cites counts as linked, judged against this turn's brief like the keys above. A project without them reads exactly
    # as before)
    unreadable = ''
    try:
        measured = RQ.table(db, pid, rid, mid)['requirements'] if RQ.records(db, pid) else []
    except Exception as exc:          # (a record that cannot be read keeps this item open with why; it never stops the definition of done)
        measured, unreadable = [], 'the requirements in numbers could not be read (%s: %s)' % (type(exc).__name__, str(exc)[:160])
    if not known and not measured and not unreadable:
        return item('requirements', 'Requirements linked to evidence', True, 'The brief has no requirement list yet.', na=True)
    ensure(db)
    links = {r['rkey']: json.loads(r['evidence']) for r in db.execute('SELECT * FROM requirement_link WHERE project=?', (pid,))}
    cited = {r['source']['ref'] for r in measured if r['source']['kind'] == 'brief'}
    rows, opened = [], []
    for key, text in known:
        link = links.get(key)
        if not link and key not in cited:
            rows.append(f'{key}: {text[:90]}')
        elif link and link['status'] == 'open':
            opened.append(f'{key}: {text[:90]}')
    unmet = ['%s: %s (%s)' % (r['id'], r['status'], r['reason'][:160]) for r in measured if r['status'] != 'met']
    unproven = unmet + ([unreadable] if unreadable else [])
    ok = not rows
    detail = (('%d of %d requirements have evidence.' % (len(known) - len(rows), len(known))) + (
        ' Open by the agent\'s own account: ' + '; '.join(opened[:6]) if opened else '') + (' Unlinked: ' + '; '.join(rows[:6]) if rows else '')) if known else ''
    if measured:
        detail = (detail + ' ' if detail else '') + '%d of %d requirements in numbers met by a check of this design.' % (len(measured) - len(unmet), len(measured)) + (
            ' Not proven: ' + '; '.join(unmet[:6]) if unmet else '')
    if unreadable:
        detail = (detail + ' ' if detail else '') + unreadable[0].upper() + unreadable[1:] + '.'
    fix = 'Link each with deliverables {"links": [{requirement, status, evidence}]}; keys from deliverables {"list": true}.' if rows or opened else ''
    if unproven:
        fix = (fix + ' ' if fix else '') + 'Check each again on this revision and set its proofs (deliverables {"table": true} says why each is not met).'
    return item('requirements', 'Requirements linked to evidence', ok and not opened and not unproven, detail, fix, rows=rows + opened + unproven)


def check_review(db, pid, rid):
    if not rid:
        return item('review', 'Assembly and BOM review', True, 'No CAD yet.', na=True)
    try:
        import bom_tasks
        view = bom_tasks.get(db, pid, rid, 'mine')
    except Exception as exc:
        return item('review', 'Assembly and BOM review', False, 'The review could not be read (%s).' % type(exc).__name__, 'Run review on the revision.')
    # (the guide's holds and loose parts are the guide item; a measurement card waiting for its deadline is the questions item; a
    # reference object needs no process or purchase: the references item checks it; the delivery country is the questions item)
    import project_rules
    _, doc = cad.rev(db, pid, rid)
    phantoms = {n for p in doc['parts'].values() if project_rules.role(p) == 'reference' for n in (p['name'], p['name'].split(' (')[0])} | {
        k for k, p in doc['parts'].items() if project_rules.role(p) == 'reference'}
    open_ = [x for x in view['items'] if not x.get('resolution') and not x['key'].startswith(('cad-assembly-', 'assembly-scope-', 'measurement-', 'cad-destination'))
             and x['part'] not in phantoms and not any(x['key'].endswith('-' + k) for k in phantoms)]
    rows = ['%s: %s' % (x['part'], x['task']) for x in open_]
    return item('review', 'Assembly and BOM review', not rows, '%d open review item(s)%s' % (len(rows), (': ' + '; '.join(rows[:6])) if rows else ''),
                'Fix each (or record the physical test still needed) and run review again.' if rows else '', rows=rows)


def check_jobs(pid, mid):
    running = []
    for j in W.job_list(since=time.time() - 172800, directory=jobs_dir(pid)):
        if j.get('state') not in ('queued', 'running', 'waiting') or j.get('id') == 'chat-%s' % mid or j.get('kind') == 'agent':
            continue
        if j.get('owner_pid') and not W.alive(j['owner_pid']):
            continue
        running.append('%s (%s)' % (j.get('title'), j.get('state')))
    return item('jobs', 'No job still running', not running, ('Still running: ' + '; '.join(running[:8])) if running else 'Nothing running.',
                'Wait for each to finish (call the same tool again) and report its result.' if running else '', rows=running)


def guide_ops(pid, rid):
    try:
        folder, _ = cad.assembly_cache(pid, rid)
        data = json.loads((folder / 'viewer.json').read_bytes())
        return [op for s in data.get('story', {}).get('variants', {}).get('project', []) for op in s.get('ops', [])]
    except (OSError, ValueError):
        return []


def check_rules(db, pid, mid, rid, doc):
    """the three project rules (project_rules.py): real curves, only the owner's processes, phantom reference objects; and the render that looked at it"""
    import project_rules as R
    if not doc['parts']:
        return [item(k, label, True, 'No CAD yet.', na=True) for k, label in (('geometry', 'Real curves'), ('render', 'Looked at the model'),
                                                                               ('processes', "Only the owner's processes"), ('references', 'Reference objects stay phantoms'))]
    rows = R.staircases(doc)
    out = [item('geometry', 'Real curves', not rows, '; '.join(rows[:6]) if rows else 'No stepped or stacked approximation of a curve.',
                'Model each curve as a true curve: a hole or bore on its axis (a feature plane), a revolve, a sweep or a script.' if rows else '', rows=rows)]
    sig = geometry_signature(doc)
    looked = [e for e in evidence(db, pid, 'render') if e['data'].get('signature') == sig]
    out.append(item('render', 'Looked at the model', bool(looked), 'Rendered and seen: revision %d.' % looked[0]['revision'] if looked else
                    'The current geometry was never rendered.', '' if looked else 'render the saved revision (and zoom) and check every round feature and face.'))
    if pid == P.BOARD:
        out.append(item('processes', "Only the owner's processes", True, 'The board has its own rules.', na=True))
    else:
        permitted = R.allowed(db, pid, mid)
        rows = R.process_misuse(doc, permitted)
        out.append(item('processes', "Only the owner's processes", not rows, '; '.join(rows[:6]) if rows else
                        'Made with: ' + (', '.join(R.PROCESSES[k][0] for k in permitted['processes']) or 'nothing (bought only)') + '.',
                        'Change those parts to a process the owner has, buy them, or ask with a choice question.' if rows else '', rows=rows))
    ensure(db)
    listed = {r['component'] for r in db.execute('SELECT component FROM bom_line WHERE project=?', (pid,))}
    rows = R.reference_misuse(doc, guide_ops(pid, rid)) + ['%s is a reference object but has a BOM line' % k for k, p in doc['parts'].items()
                                                          if k in listed and R.role(p) == 'reference']
    out.append(item('references', 'Reference objects stay phantoms', not rows, '; '.join(rows[:6]) if rows else
                    '%d reference object(s), used for fit only.' % sum(1 for p in doc['parts'].values() if R.role(p) == 'reference'),
                    'Keep the owner\'s things and design-around objects as references: no process, purchase, drawing, BOM line or install step.' if rows else '', rows=rows))
    return out


def check(db, pid, mid=None, rid=None):
    """the definition of done for the current (or given) revision -> {ok, revision, items, failing, totals}"""
    ensure(db)
    rid, doc = cad.rev(db, pid, rid)
    items = [check_concept(db, pid, doc), check_questions(db, pid)]
    drawings, seen = check_drawings(db, pid, rid, doc)
    items += [drawings, check_exports(db, pid, rid, doc, seen), check_guide(db, pid, rid, doc)]
    bom, totals = check_bom(db, pid, rid, doc)
    items += [bom, check_requirements(db, pid, mid, rid), check_review(db, pid, rid), check_jobs(pid, mid)] + check_rules(db, pid, mid, rid, doc)
    failing = [x for x in items if not x['ok']]
    return dict(ok=not failing, revision=rid, items=items, failing=[x['key'] for x in failing], totals=totals,
                summary='done' if not failing else '%d of %d open: %s' % (len(failing), len(items), ', '.join(x['label'] for x in failing)))


def listing(db, pid, mid):
    """what the agent links against: requirement keys and texts with their links, the BOM masters with their lines"""
    ensure(db)
    rid, doc = cad.rev(db, pid)
    links = {r['rkey']: dict(status=r['status'], evidence=json.loads(r['evidence'])['evidence']) for r in db.execute('SELECT * FROM requirement_link WHERE project=?', (pid,))}
    lines = {r['component']: json.loads(r['data']) for r in db.execute('SELECT * FROM bom_line WHERE project=?', (pid,))}
    return dict(revision=rid, requirements=[dict(key=k, text=t, link=links.get(k)) for k, t in requirements(db, pid, mid)],
                bom=[dict(component=k, name=p['name'], kind='buy' if bought(p) else 'make', needed=occurrences(doc, k),
                          purchase=mfg(p).get('purchase'), orderSource=(mfg(p).get('orderSource') or {}).get('url'), process=mfg(p).get('process'),
                          line=lines.get(k)) for k, p in masters(doc).items()],
                destination=destination(db, pid) if pid != P.BOARD else None,
                example=dict(links=[dict(requirement='R0123456789', status='met', evidence=[dict(kind='calculation', ref='check_20261209_101500_ab12', note='bending margin 2.4')])],
                             bom=[dict(component='thumbscrew', link='https://www.example-shop.es/m6-thumbscrew', region='ES', buyQty=1, packQty=10,
                                       price=dict(amount=4.95, currency='EUR', per='pack', source='https://www.example-shop.es/m6-thumbscrew', checked=datetime.date.today().isoformat())),
                                  dict(component='clamp-body', made=dict(process='FDM PETG', where='own printer'), price=dict(amount=1.1, currency='EUR', basis='44 g PETG at 25 EUR/kg', checked=datetime.date.today().isoformat()))]))


def report(gate):
    """the failing list as the agent and the owner read it"""
    return '\n'.join('- %s: %s%s' % (x['label'], x['detail'], (' → ' + x['fix']) if x['fix'] else '') for x in gate['items'] if not x['ok'])
