"""The concept step before CAD (9 Dec 2026): two to four concepts, always "buy an existing product or the original spare part" and
"the simplest single-part solution", scored on part count, delivered cost, tools needed, sourcing risk and safety, screened for
feasibility (space/envelope and load sanity) before one is chosen. The record is kept per project (concept_record) and shown as a
compact card in the chat. When the owner's preference decides, the choice becomes a choice question in the turn's batch."""
import json
import re
import time

import projects as P

SCHEMA = '''CREATE TABLE IF NOT EXISTS concept_record(id INTEGER PRIMARY KEY, project TEXT NOT NULL REFERENCES project(id), message INTEGER,
 created REAL NOT NULL, data TEXT NOT NULL, chosen TEXT, question TEXT)'''
KINDS = ('buy', 'single-part', 'custom')
RISKS = ('low', 'medium', 'high')
SAFETY = ('ok', 'concern')
RESULTS = ('pass', 'fail', 'unknown')
EXAMPLE = dict(problem='Hold a 180 g camera on a 25 mm desk edge', concepts=[
    dict(id='buy', name='SmallRig desk clamp 1/4-20', kind='buy', parts=1, cost=dict(amount=24.9, currency='EUR', source='https://www.smallrig.com/...'),
         tools=['none'], sourcingRisk='low', safety='ok', available=True, link='https://www.smallrig.com/...'),
    dict(id='single', name='One printed PETG C-clamp with a thumbscrew', kind='single-part', parts=2, cost=dict(amount=1.8, currency='EUR', basis='45 g PETG at 25 EUR/kg + M6 thumbscrew'),
         tools=['3D printer'], sourcingRisk='low', safety='ok', process='fdm')],
    feasibility=[dict(concept='buy', check='envelope', result='pass', evidence='jaw opens 10-60 mm; desk 25 mm'),
                 dict(concept='buy', check='load', result='pass', evidence='0.18 kg x 3 g = 5.3 N, rated 1.5 kg'),
                 dict(concept='single', check='envelope', result='pass', evidence='fits 25 mm desk with 2 mm clearance'),
                 dict(concept='single', check='load', result='pass', evidence='5.3 N at 80 mm = 0.42 N m on a 6 x 20 mm PETG section')],
    chosen='buy', why='Cheapest delivered, no tools, in stock with the destination shop')


def ensure(db):
    P.create_missing(db, SCHEMA)          # (16 Dec) only when missing: no write, and no write lock, when the table is there


def _text(value, limit, label, required=True):
    if value in (None, '') and not required:
        return ''
    return P.clean(value, limit, label)


def _url(value, label):
    url = P.clean(value, 1600, label)
    if not re.match(r'^https://[^\s/]+\.[^\s]+$', url):
        raise ValueError(label + ': a public https URL.')
    return url


def validate(data):
    if not isinstance(data, dict):
        raise ValueError('concept: a JSON object (see the example).')
    extra = set(data) - {'problem', 'concepts', 'feasibility', 'chosen', 'why', 'askOwner', 'deadlineMin'}
    if extra:
        raise ValueError('concept: unknown fields ' + ', '.join(sorted(extra)) + '.')
    out = dict(problem=_text(data.get('problem'), 300, 'the problem in one line'))
    concepts = data.get('concepts')
    if not isinstance(concepts, list) or not 2 <= len(concepts) <= 4:
        raise ValueError('concepts: 2 to 4 (always one "buy" and one "single-part").')
    seen, rows = set(), []
    for c in concepts:
        if not isinstance(c, dict):
            raise ValueError('Each concept is an object.')
        bad = set(c) - {'id', 'name', 'kind', 'parts', 'cost', 'tools', 'sourcingRisk', 'safety', 'available', 'link', 'notes', 'riskNote', 'safetyNote', 'process'}
        if bad:
            raise ValueError('concept: unknown fields ' + ', '.join(sorted(bad)) + '.')
        cid = str(c.get('id') or '')
        if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,30}', cid) or cid in seen:
            raise ValueError('Each concept needs a distinct short id (a-z, 0-9, -).')
        seen.add(cid)
        if c.get('kind') not in KINDS:
            raise ValueError('kind: buy (an existing product or the original spare part), single-part or custom.')
        if type(c.get('parts')) is not int or not 1 <= c['parts'] <= 500:
            raise ValueError(cid + ': parts is the part count (a whole number).')
        cost = c.get('cost')
        if not isinstance(cost, dict) or type(cost.get('amount')) not in (int, float) or cost['amount'] < 0 or not re.fullmatch(r'[A-Z]{3}', str(cost.get('currency') or '')):
            raise ValueError(cid + ': cost {amount, currency (EUR, USD...), source or basis} delivered to the owner.')
        if not cost.get('source') and not cost.get('basis'):
            raise ValueError(cid + ': the cost needs its source (https) or basis.')
        tools = c.get('tools')
        if not isinstance(tools, list) or len(tools) > 10 or not all(isinstance(t, str) and 0 < len(t) <= 60 for t in tools):
            raise ValueError(cid + ': tools is the list of tools needed (["none"] when none).')
        if c.get('sourcingRisk') not in RISKS or c.get('safety') not in SAFETY:
            raise ValueError(cid + ': sourcingRisk low|medium|high and safety ok|concern.')
        row = dict(id=cid, name=_text(c.get('name'), 120, 'a concept name'), kind=c['kind'], parts=c['parts'],
                   cost=dict(amount=float(cost['amount']), currency=cost['currency'], source=_url(cost['source'], cid + ' cost.source') if cost.get('source') else '',
                             basis=_text(cost.get('basis'), 240, 'the cost basis', False)),
                   tools=tools, sourcingRisk=c['sourcingRisk'], safety=c['safety'], riskNote=_text(c.get('riskNote'), 200, 'a risk note', False),
                   safetyNote=_text(c.get('safetyNote'), 200, 'a safety note', False), notes=_text(c.get('notes'), 300, 'notes', False))
        if c['kind'] != 'buy':
            import project_rules
            keys = project_rules.canonical(c.get('process'))
            if not keys:
                raise ValueError(cid + ': process, how its made parts are made (' + ', '.join(project_rules.PROCESSES) + ').')
            row['process'] = keys[0]
        if c['kind'] == 'buy':
            row['available'] = c.get('available') is not False
            row['link'] = _url(c['link'], cid + ' link') if c.get('link') else ''
        rows.append(row)
    kinds = {r['kind'] for r in rows}
    if 'buy' not in kinds:
        raise ValueError('Include the concept "buy an existing product or the original spare part" (kind buy), even when none fits: then available=false and notes say what you searched.')
    if 'single-part' not in kinds:
        raise ValueError('Include the simplest single-part solution (kind single-part).')
    out['concepts'] = rows
    checks = data.get('feasibility')
    if not isinstance(checks, list) or not checks or len(checks) > 24:
        raise ValueError('feasibility: the screen of each concept [{concept, check: envelope|load|..., result: pass|fail|unknown, evidence}].')
    screened = []
    for f in checks:
        if not isinstance(f, dict) or f.get('concept') not in seen or f.get('result') not in RESULTS:
            raise ValueError('feasibility entry: {concept (an id), check, result pass|fail|unknown, evidence}.')
        screened.append(dict(concept=f['concept'], check=_text(f.get('check'), 40, 'the check (envelope, load, ...)'), result=f['result'],
                             evidence=_text(f.get('evidence'), 300, 'the evidence: numbers or a source')))
    for cid in seen:
        if not any(f['concept'] == cid for f in screened):
            raise ValueError('Screen every concept: ' + cid + ' has no feasibility entry.')
    out['feasibility'] = screened
    chosen = data.get('chosen')
    if chosen not in seen:
        raise ValueError('chosen: the id of the concept you choose (or recommend, when you ask the owner).')
    mine = [f for f in screened if f['concept'] == chosen]
    for need in ('envelope', 'load'):
        hit = [f for f in mine if f['check'].lower().startswith(need)]
        if not hit or any(f['result'] != 'pass' for f in hit):
            raise ValueError(f'The chosen concept needs a passing {need} screen (space/envelope and load sanity, with numbers).')
    if any(f['result'] == 'fail' for f in mine):
        raise ValueError('The chosen concept fails a feasibility check: choose another or fix the concept.')
    pick = next(r for r in rows if r['id'] == chosen)
    if pick['kind'] == 'buy' and (not pick.get('available') or not pick.get('link')):
        raise ValueError('A chosen purchase needs available=true and its product link (https) that you read.')
    out.update(chosen=chosen, why=_text(data.get('why'), 240, 'why, in one line'), askOwner=data.get('askOwner') is True)
    return out


def record(db, pid, mid, data):
    """-> {id, chosen, question (when the owner chooses)}"""
    ensure(db)
    value = validate(data)
    import project_rules
    permitted = project_rules.allowed(db, pid, mid)
    foreign = [c for c in value['concepts'] if c.get('process') and c['process'] not in permitted['processes']]
    pick = next(c for c in value['concepts'] if c['id'] == value['chosen'])
    if permitted['known'] and pick in foreign:
        raise ValueError('The chosen concept is made by %s, which the owner does not have (%s): choose a concept made with those or bought; '
                         'offer the other process only as an option of a choice question (askOwner).' % (
                             project_rules.PROCESSES[pick['process']][0], ', '.join(project_rules.PROCESSES[k][0] for k in permitted['processes'])))
    if permitted['known'] and foreign and not value['askOwner']:
        raise ValueError(', '.join(c['id'] for c in foreign) + ': not a process the owner has. Drop it, or let the owner choose it (askOwner).')
    value['allowedProcesses'] = sorted(permitted['processes'])
    value['warning'] = '' if permitted['known'] or pick['kind'] == 'buy' else (
        'The owner never said which processes they have: ask them (questions); a made part fails the definition of done until they do.')
    question = None
    if value['askOwner']:
        import project_questions as Q
        names = [c['name'] for c in value['concepts']]
        pick = next(c for c in value['concepts'] if c['id'] == value['chosen'])
        asked = Q.ask(db, pid, mid, [dict(kind='choice', title='Which solution do you prefer?', options=names,
                                          instructions='Recommended: ' + pick['name'] + '. ' + value['why'] + ' ' + ' · '.join(
                                              '%s: %d parts, %s %.2f, tools: %s' % (c['name'], c['parts'], c['cost']['currency'], c['cost']['amount'], ', '.join(c['tools']))
                                              for c in value['concepts']),
                                          assume=dict(value=pick['name'], basis='The agent\'s recommendation: ' + value['why']))],
                      deadline_min=data.get('deadlineMin'), why='The owner\'s preference decides the concept')
        question = asked['items'][0]['id']
    cur = db.execute('INSERT INTO concept_record(project,message,created,data,chosen,question) VALUES(?,?,?,?,?,?)',
                     (pid, mid, time.time(), json.dumps(value, ensure_ascii=False), value['chosen'], question))
    return dict(id=cur.lastrowid, chosen=value['chosen'], question=question, warning=value['warning'] or None)


def on_choice(db, pid, item_id, option):
    """the owner answered a concept's choice question: a concept made by a process outside theirs is now their explicit choice"""
    ensure(db)
    row = db.execute('SELECT data FROM concept_record WHERE project=? AND question IN (SELECT coalesce(question,id) FROM ask_item WHERE id=?) ORDER BY id DESC LIMIT 1',
                     (pid, item_id)).fetchone()
    if not row:
        return None
    concept = next((c for c in json.loads(row['data'])['concepts'] if c['name'] == option), None)
    if concept and concept.get('process'):
        import project_rules
        project_rules.grant(db, pid, concept['process'], 'the owner chose "%s"' % option[:120])
        return concept['process']
    return None


def latest(db, pid):
    ensure(db)
    row = db.execute('SELECT * FROM concept_record WHERE project=? ORDER BY id DESC LIMIT 1', (pid,)).fetchone()
    if not row:
        return None
    return dict(json.loads(row['data']), id=row['id'], message=row['message'], created=row['created'], question=row['question'])


def card(value):
    """the compact card the chat shows"""
    if not value:
        return None
    return dict(problem=value['problem'], chosen=value['chosen'], why=value['why'], question=value.get('question'),
                concepts=[dict(id=c['id'], name=c['name'], kind=c['kind'], parts=c['parts'], cost='%s %.2f' % (c['cost']['currency'], c['cost']['amount']),
                               tools=', '.join(c['tools']), risk=c['sourcingRisk'], safety=c['safety'],
                               feasible=all(f['result'] == 'pass' for f in value['feasibility'] if f['concept'] == c['id']),
                               link=c.get('link') or '') for c in value['concepts']])
