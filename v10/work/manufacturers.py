"""Supplier evidence and manufacturing constraints shared by the panel and CAD tools."""
from contextlib import ExitStack
from datetime import date
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
from tempfile import NamedTemporaryFile
import re
import sqlite3
from urllib.parse import urlsplit

import cad_history as cad
import common as W
import projects
import workshop
from print_beds import is_additive

DIRECTORY = Path(__file__).resolve().parents[1] / 'manufacturing'
# (11 Dec) The methods are data: manufacturing/methods.json lists the builder's own (3D printing, laser cutting, bending, CNC milling, PCB) in the
# order Manufacturing shows them; the supplier-made ones are the processes a provider record can list. A project adds its own (save_method).
METHODS = tuple(json.loads((DIRECTORY / 'methods.json').read_bytes())['methods'])
PROCESSES = tuple(m['id'] for m in METHODS if m['madeAt'] == 'suppliers')
BUYERS = ('individual', 'business')
METRICS = {'holeDiameterMm', 'holeWebMm', 'edgeWebMm', 'uOpeningMm', 'outsideBendRadiusMm', 'flangeMm', 'wallMm'}
SLUG = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
# ISO 3166 alpha-2, public-domain tzdata country table.
COUNTRIES = set('AD AE AF AG AI AL AM AO AQ AR AS AT AU AW AX AZ BA BB BD BE BF BG BH BI BJ BL BM BN BO BQ BR BS BT BV BW BY BZ CA CC CD CF CG CH CI CK CL CM CN CO CR CU CV CW CX CY CZ DE DJ DK DM DO DZ EC EE EG EH ER ES ET FI FJ FK FM FO FR GA GB GD GE GF GG GH GI GL GM GN GP GQ GR GS GT GU GW GY HK HM HN HR HT HU ID IE IL IM IN IO IQ IR IS IT JE JM JO JP KE KG KH KI KM KN KP KR KW KY KZ LA LB LC LI LK LR LS LT LU LV LY MA MC MD ME MF MG MH MK ML MM MN MO MP MQ MR MS MT MU MV MW MX MY MZ NA NC NE NF NG NI NL NO NP NR NU NZ OM PA PE PF PG PH PK PL PM PN PR PS PT PW PY QA RE RO RS RU RW SA SB SC SD SE SG SH SI SJ SK SL SM SN SO SR SS ST SV SX SY SZ TC TD TF TG TH TJ TK TL TM TN TO TR TT TV TW TZ UA UG UM US UY UZ VA VC VE VG VI VN VU WF WS YE YT ZA ZM ZW'.split())
SUBDIVISION = re.compile(r'[A-Z]{2}-[A-Z0-9]{1,3}')


def number(value):
    return type(value) in (float, int) and math.isfinite(value) and value >= 0


def validate(record):
    """Reject ambiguous geography, undocumented rules, and invalid units at import."""
    if record.get('version') != 1 or not SLUG.fullmatch(record['id']) or not record['name'].strip():
        raise ValueError('Invalid provider identity.')
    sources = record['sources']
    for info in sources.values():
        u = urlsplit(info['url'])
        if u.scheme != 'https' or not u.hostname or not re.fullmatch('[a-f0-9]{64}', info['sha256']):
            raise ValueError('A source needs an HTTPS URL and its SHA-256.')
        if info.get('format', 'html') not in ('html', 'pdf'):
            raise ValueError('Specify an HTML or PDF source document.')
        date.fromisoformat(info['reviewed'])
    if 'buyerEligibility' in record:
        policy = record['buyerEligibility']
        if not isinstance(policy, dict) or set(policy) != {'accepted', 'sourceId'}:
            raise ValueError('Specify accepted buyer types and their sourceId.')
        accepted = policy['accepted']
        if (not isinstance(accepted, list) or not accepted or any(kind not in BUYERS for kind in accepted)
                or len(set(accepted)) != len(accepted) or not isinstance(policy['sourceId'], str)
                or policy['sourceId'] not in sources):
            raise ValueError('Buyer restrictions need distinct recognized buyer types and a registered source.')
    delivery = record['delivery']
    if not delivery['regions'] or delivery['source'] not in sources:
        raise ValueError('Missing delivery evidence.')
    for area in delivery['regions']:
        country = area['country']
        if country not in COUNTRIES or area.get('verification') not in (None, 'quote', 'postcode'):
            raise ValueError('Use a two-letter destination country and an explicit coverage condition.')
        for code in area.get('subdivisions', []):
            if not SUBDIVISION.fullmatch(code) or not code.startswith(country+'-'):
                raise ValueError('Use a subdivision belonging to the specified country.')
    processes = set()
    for cap in record['capabilities']:
        process = cap['process']
        if process not in PROCESSES or process in processes or cap['source'] not in sources:
            raise ValueError('Invalid or duplicate process.')
        processes.add(process)
        if not isinstance(cap['stock'], list) or not all(isinstance(s, str) and s.strip() for s in cap['stock']):
            raise ValueError('List exact stock specifications.')
        for key in ('thicknessMm', 'thicknessRangeMm'):
            if key in cap and (not cap[key] or not all(number(v) and v > 0 for v in cap[key])):
                raise ValueError('Invalid stock thickness.')
        if 'thicknessRangeMm' in cap and (len(cap['thicknessRangeMm']) != 2 or sorted(cap['thicknessRangeMm']) != cap['thicknessRangeMm']):
            raise ValueError('Invalid thickness range.')
        if 'stockThicknessMm' in cap:
            listed = cap['stockThicknessMm']
            if (not isinstance(listed, dict) or set(listed) != set(cap['stock']) or
                    'thicknessMm' in cap or 'thicknessRangeMm' in cap):
                raise ValueError('List each material and its own gauges in stockThicknessMm.')
            for gauges in listed.values():
                if not isinstance(gauges, list) or not gauges or any(not number(t) or t <= 0 for t in gauges):
                    raise ValueError('Specify positive gauges in millimetres for each material.')
        if process == 'pcb':
            validate_pcb(cap, sources)
        elif 'pcb' in cap or 'orderFiles' in cap:
            raise ValueError('Only a PCB capability lists board rules and order files.')
    seen = set()
    for rule in record['rules']:
        if rule['process'] not in processes or rule['source'] not in sources or not rule['section'] or not rule['description']:
            raise ValueError('A rule needs a process and a source section.')
        if rule['id'] in seen or not SLUG.fullmatch(rule['id']):
            raise ValueError('Duplicate or invalid rule ID.')
        seen.add(rule['id'])
        if 'materials' in rule:
            stocks = next(cap['stock'] for cap in record['capabilities'] if cap['process']==rule['process'])
            if not isinstance(rule['materials'],list) or not rule['materials'] or any(g not in stocks for g in rule['materials']):
                raise ValueError('Use exact listed materials in a material-specific rule.')
        if 'metric' in rule:
            if rule['metric'] not in METRICS or rule['predicate'] not in ('min','nominal'):
                raise ValueError('Unknown rule quantity or comparison.')
            threshold = [rule[k] for k in ('floorMm','thicknessFactor') if k in rule]
            for t, v in rule.get('byThicknessMm', {}).items():
                if not number(float(t)) or float(t) <= 0:
                    raise ValueError('Invalid thickness table.')
                threshold.append(v)
            if not threshold or not all(number(v) for v in threshold):
                raise ValueError('Missing or invalid rule threshold.')
    if 'quote' in record:
        validate_quote(record['quote'])
    return record


# (12 Dec) How a maker quotes: provider.json's quote block, from its own site. how: api (a public price API any buyer may use), calculator (an
# instant price on its site), login-flow (a price inside a signed-in account), request (a quote by request), unknown. login: required, some (only
# some quotes need one), none, unknown; loginFor says what needs it. driver: the builder's quote driver (v10/work/quote_driver_<id>.py, or mock)
# or null. evidence: the site's own sentences [{url, says, read}]. Settings, LOGINS offers a supplier whose login is required or some (logins.py);
# rank_suppliers prefers one it can quote now (quote_now).
QUOTE_HOW = ('api', 'calculator', 'login-flow', 'request', 'unknown')
QUOTE_LOGIN = ('required', 'some', 'none', 'unknown')


def validate_quote(q):
    if (not isinstance(q, dict) or set(q) - {'how', 'login', 'loginFor', 'driver', 'evidence', 'note'} or q.get('how') not in QUOTE_HOW
            or q.get('login') not in QUOTE_LOGIN):
        raise ValueError('quote: {how: '+'|'.join(QUOTE_HOW)+', login: '+'|'.join(QUOTE_LOGIN)+', loginFor, driver, evidence, note}.')
    if q['login'] in ('required', 'some') and not (isinstance(q.get('loginFor'), str) and 0 < len(q['loginFor'].strip()) <= 200):
        raise ValueError('quote.loginFor: what needs the login, up to 200 characters.')
    drv = q.get('driver')
    if drv is not None and not (isinstance(drv, str) and re.fullmatch(r'[a-z0-9_]{2,30}', drv)):
        raise ValueError('quote.driver: the id of a quote driver (pcbway, jlccnc, mock) or null.')
    evidence = q.get('evidence')
    if not isinstance(evidence, list) or (not evidence and (q['how'], q['login']) != ('unknown', 'unknown')):
        raise ValueError('quote.evidence: the supplier\'s own sentences that say how it quotes.')
    for e in evidence:
        u = urlsplit(e.get('url', '')) if isinstance(e, dict) and isinstance(e.get('url'), str) else None
        if (not u or set(e) != {'url', 'says', 'read'} or u.scheme != 'https' or not u.hostname or not isinstance(e['says'], str)
                or not 0 < len(e['says'].strip()) <= 400):
            raise ValueError('quote.evidence: {url (https), says (its own sentence), read (the date)}.')
        date.fromisoformat(e['read'])
    if 'note' in q and not (isinstance(q['note'], str) and len(q['note']) <= 300):
        raise ValueError('quote.note: up to 300 characters.')
    return q


def signs_in(provider):
    """(12 Dec) the maker's quote driver has a sign-in step (check_login): only then can a saved login be used, by the driver, for a quote"""
    drv = (provider.get('quote') or {}).get('driver')
    if not drv:
        return False
    try:
        import approvals
        return callable(getattr(approvals.driver(drv), 'check_login', None))
    except Exception:
        return False


def quote_now(provider, saved=None):
    """(12 Dec) can the agent get this maker's price now? -> (0 yes | 1 not known | 2 no, the short reason). Yes: an API or a calculator that needs
    no login for a price, or a saved login (Settings, LOGINS) for one that needs it, whose quote driver can sign in with it"""
    q = provider.get('quote') or {}
    how, login = q.get('how', 'unknown'), q.get('login', 'unknown')
    if saved is None:
        import logins
        saved = logins.saved()
    if how == 'request':
        return 2, 'quotes by request only'
    if login in ('required', 'some') and provider['id'] in saved:
        if signs_in(provider):
            return 0, 'quoted with your saved login'
        if login == 'required':
            return 2, 'login saved, but no driver signs in with it yet'
    if login == 'required':
        return 2, 'quotes need a login: none saved'
    if how in ('api', 'calculator') and login in ('none', 'some'):
        return 0, 'priced online'
    if how in ('api', 'calculator'):
        return 1, 'priced online, login need not stated'
    return 1, 'how it quotes not stated'


PCB_RULES = {'layers', 'minTraceMm', 'minSpaceMm', 'drillMm', 'thicknessMm', 'finishes', 'note'}


def validate_pcb(cap, sources):
    """(11 Dec) A PCB capability: the board rules (layers, minimum trace and space, drill sizes, board thickness, finishes) from the supplier's
    published capability page (the capability's source), and what an order needs (Gerber files, the drill file, for assembly a BOM and a
    pick-and-place file), each from the supplier's own page."""
    rules = cap.get('pcb')
    if not isinstance(rules, dict) or set(rules) - PCB_RULES:
        raise ValueError('List the PCB rules: layers, minTraceMm, minSpaceMm, drillMm, finishes.')
    layers = rules.get('layers')
    if not (isinstance(layers, list) and len(layers) == 2 and all(type(n) is int and n >= 1 for n in layers) and layers[0] <= layers[1]):
        raise ValueError('Give the PCB layer range as [fewest, most].')
    if not all(number(rules.get(k)) and rules[k] > 0 for k in ('minTraceMm', 'minSpaceMm')):
        raise ValueError('Give the minimum trace and space in millimetres.')
    for key in ('drillMm', 'thicknessMm'):
        span = rules.get(key)
        if span is None and key == 'thicknessMm':
            continue
        if not (isinstance(span, list) and len(span) == 2 and all(number(v) and v > 0 for v in span) and span[0] <= span[1]):
            raise ValueError('Give drill sizes and board thickness as [smallest, largest] in millimetres.')
    if not isinstance(rules.get('finishes'), list) or not rules['finishes'] or not all(isinstance(f, str) and f.strip() for f in rules['finishes']):
        raise ValueError('List the surface finishes.')
    files = cap.get('orderFiles')
    if not isinstance(files, list) or not files or any(
            not isinstance(f, dict) or set(f) - {'file', 'source', 'assembly'} or not isinstance(f.get('file'), str) or not f['file'].strip()
            or f.get('source') not in sources or type(f.get('assembly', False)) is not bool for f in files):
        raise ValueError('List what a PCB order needs, each with its source.')


def directory():
    # (11 Dec) the makers' add-ons in the supplier catalog (supplier_catalog.py): <id>/provider.json of the catalog in use and installed copies.
    # (12 Dec) Kept per catalog in use and installed suppliers (supplier_catalog.signature): a refresh of the suppliers repository's copy, or a
    # supplier another process installed, is read without a restart.
    import supplier_catalog
    return _directory(supplier_catalog.signature())


@lru_cache(maxsize=2)
def _directory(_key):
    import supplier_catalog
    records = []
    for path in supplier_catalog.addon_files('provider.json'):
        record = validate(json.loads(path.read_bytes()))
        if path.parent.name != record['id']:
            raise ValueError('Provider filename must match its ID.')
        records.append(record)
    return records


directory.cache_clear = _directory.cache_clear


def destination(data):
    kind = data.get('buyerType', 'unspecified')
    if kind not in (*BUYERS, 'unspecified'):
        raise ValueError('Choose an individual, registered business, or unspecified buyer.')
    result = {'buyerType': kind}
    for key, limit in [('country',2), ('subdivision',6), ('postcode',16)]:
        value = data.get(key, '')
        if not isinstance(value, str) or len(value.strip()) > limit:
            raise ValueError('Invalid delivery '+key+'.')
        result[key] = value.strip().upper()
    c, sub = result['country'], result['subdivision']
    if (c and c not in COUNTRIES) or ((sub or result['postcode']) and not c) or (sub and (not SUBDIVISION.fullmatch(sub) or not sub.startswith(c+'-'))):
        raise ValueError('Use a country such as DE or US and a subdivision such as US-GA.')
    if result['postcode'] and not re.fullmatch(r'[A-Z0-9 -]{1,16}',result['postcode']):
        raise ValueError('Invalid postcode.')
    return result


PERSON = 'ship-to'          # (16 Dec) where the person using this builder is: one record for every project, the country and region only


def location(db, pid):
    """-> (the version of the project's own place, 0 when it has none; its place). (16 Dec) A project with no place of its own takes the
    example board's BOARD_SHIP_TO (local settings, the board only, 12 Dec), else where the person is (person): asked once, kept for every
    project, with no postcode and an unspecified buyer (those stay with the project that set them)"""
    workshop.schema(db)
    version, saved = workshop.config(db, 'ship-to/'+pid, None)
    if saved is None:
        board = W.LS.ship_to() if pid==projects.BOARD else ''
        place = {} if board else person(db)
        saved = dict(country=board or place.get('country', ''), subdivision=place.get('subdivision', ''), postcode='')
    return version, dict(buyerType='unspecified') | saved


def person(db):
    """(16 Dec) where the person is, for every project: {country, subdivision}, or {} while unknown. The record PERSON (a location answer and
    Settings > Delivery write it); before it exists, the newest location question answered with a country in any project (an answer in the
    owner's own words is no place). It only reads"""
    _, saved = workshop.config(db, PERSON, None)
    if isinstance(saved, dict) and saved.get('country'):
        return dict(country=saved['country'], subdivision=saved.get('subdivision') or '')
    try:
        rows = db.execute("SELECT answer FROM ask_item WHERE kind='location' AND answered IS NOT NULL AND answer IS NOT NULL ORDER BY answered DESC").fetchall()
    except sqlite3.OperationalError:          # (a database without the questions' tables yet)
        rows = []
    for row in rows:
        try:
            answer = json.loads(row[0])
        except ValueError:
            continue
        if isinstance(answer, dict) and answer.get('country') in COUNTRIES:
            return dict(country=answer['country'], subdivision=answer.get('region') or '')
    return {}


def save_person(db, dest):
    """(16 Dec) the person's place becomes this country and region (a postcode and Buying as stay with the project that set them)"""
    place = dict(country=dest['country'], subdivision=dest.get('subdivision') or '')
    for _ in range(2):          # (another device saved between the read and the write: read again once)
        version, saved = workshop.config(db, PERSON, None)
        if saved == place:
            return
        try:
            return workshop.save(db, PERSON, version, place)
        except projects.Conflict:
            continue


def save_destination(db, pid, data):
    """the project's own place; (16 Dec) with profile: true (a location answer, Settings > Delivery) also where the person is, for every project
    with no place of its own. The agent's destination tool goes through agent_destination"""
    _, previous = location(db, pid)
    fields = ('country', 'subdivision', 'postcode', 'buyerType')
    entered = {key: data[key] for key in fields if key in data}
    if 'country' in entered and isinstance(entered['country'], str) and entered['country'].strip().upper() != previous['country']:
        previous.update(subdivision='', postcode='')
    dest = destination(previous | entered)
    workshop.save(db, 'ship-to/'+pid, data.get('version'), dest)
    if data.get('profile') is True and dest['country']:
        save_person(db, dest)
    return dest


def agent_destination(db, pid, args):
    """the agent's destination tool: its project's place only (the agent never writes where the person is by itself), except a place the
    person gave in words to a location question while no place is known for every project: that one is kept for every project too"""
    import project_questions
    data = {key: value for key, value in args.items() if key != 'profile'}
    if project_questions.place_declined(db, pid) == 'words' and not person(db).get('country'):
        data['profile'] = True
    return save_destination(db, pid, data)


def buyer_scope(pid, dest):
    return hashlib.sha256(cad.encode([pid, dest])).hexdigest()


def buyer_receipts(db, pid, dest):
    rows = db.execute("""SELECT data FROM workshop_config
        WHERE id GLOB 'supplier-quote/*' AND json_extract(data,'$.buyerScope') = ?
        ORDER BY json_extract(data,'$.validUntil') DESC, id""", (buyer_scope(pid,dest),))
    result = {}
    for item in rows:
        quote = json.loads(item[0])
        if quote['kind'] == 'firm' and quote['validUntil'] >= date.today().isoformat():
            result.setdefault(quote['providerId'], quote['evidence'])
    return result


def buyer_eligibility(shop, dest, receipts=None):
    policy = shop.get('buyerEligibility')
    if not policy:
        quote = (receipts or {}).get(shop['id'])
        if quote:
            return dict(status='eligible', label='Quote to project buyer', accepted=[], sourceId=None, url=None, quote=quote)
        return dict(status='unverified', label='Buyer eligibility unverified', accepted=[], sourceId=None, url=None)
    accepted = policy['accepted']
    buyer = dest.get('buyerType', 'unspecified')
    label = ('Individuals and businesses' if len(accepted) == len(BUYERS) else
             'Registered businesses only' if accepted == ['business'] else 'Individuals only')
    if len(accepted) == len(BUYERS) or buyer in accepted:
        status = 'eligible'
    else:
        status = 'needs-buyer' if buyer == 'unspecified' else 'ineligible'
    return dict(status=status, label=label, accepted=accepted, sourceId=policy['sourceId'],
                url=shop['sources'][policy['sourceId']]['url'])


def coverage(provider, dest):
    if not dest['country']:
        return 'Set destination'
    regions = [a for a in provider['delivery']['regions'] if a['country']==dest['country']]
    for region in regions:
        subs = region.get('subdivisions', [])
        if subs and dest['subdivision'] not in subs:
            continue
        return {'quote':'Previous delivery quote', 'postcode':'Confirm postcode'}.get(region.get('verification'),'Listed destination')
    if not dest.get('subdivision') and any(a.get('subdivisions') for a in regions):
        return 'Set subdivision'
    return ''


@lru_cache(maxsize=4)
def archived_specifications(path, release, stamp):
    text = Path(path).read_text()
    match = re.search(r'window\.BOARD\s*=\s*(?=\{)', text)
    if not match:
        raise ValueError('Invalid archived CAD publication.')
    data = json.JSONDecoder().raw_decode(text, match.end())[0]
    review = data['review']
    if review['design'] != release:
        raise ValueError('The manufacturing schedule belongs to a different CAD release.')
    result = {}
    for obj in data['parts']['parts']:
        key = review['pi'].get(obj['id'], {}).get('m')
        made = review['made'].get(key)
        if made:
            result[obj['id']] = (made, obj.get('kit'), obj.get('rear'))
    return result


def route(text):
    if re.search(r'\b(pcba?s?|printed circuit boards?|circuit boards?)\b', text, re.I):          # (11 Dec) a circuit board, bare or assembled
        return 'pcb'
    if re.search(r'\b(bend|bending|bent|press brake|folded sheet)\b', text, re.I):
        return 'bend'
    if re.search(r'\b(cnc|mill|milling|milled)\b', text, re.I):
        return 'cnc'
    if not is_additive(text) and re.search(r'\blaser\b|\bcut flat\b', text, re.I):
        return 'laser'
    return ''


def historical_cut_topologies(jobs, project=None, revision=None):
    """Reuse completed CAD measurements across unchanged snapshots, placements and instances. project and revision: what asks, named in
    a kernel failure's record (kernel_log.py)."""
    if not jobs:
        return {}
    import cad_engine, hashlib          # (measured by the kernel: another engine measures again)
    folder = projects.ROOT/'guides'/'cut-topology'/(str(cad.CUT_TOPOLOGY_VERSION)+'-'+hashlib.sha256(cad_engine.stamp().encode()).hexdigest()[:12])
    folder.mkdir(parents=True, exist_ok=True)
    results, missing = {}, {}
    with ExitStack() as locks:
        # Consistent lock order also handles concurrent requests for overlapping part sets.
        for key in sorted(jobs):
            path = folder/(key+'.json')
            if not path.exists():
                locks.enter_context(projects.guide_lock(path))
            if path.exists():
                results[key] = json.loads(path.read_bytes())
            else:
                missing[key] = jobs[key]
        if missing:
            for key, result in cad.kernel(missing, cut_topology=True, project=project, revision=revision).items():
                with NamedTemporaryFile(dir=folder, delete=False) as out:
                    out.write(cad.encode(result))
                Path(out.name).replace(folder/(key+'.json'))
                results[key] = result
    return results


def apply_cut_topology(row, topology, holes):
    row['metrics'] = topology['metrics']
    final = topology.get('finishedCuts', topology['cuts'])
    bound = {h['id']:item for h,item in zip(holes,final)}
    for bore in row.get('finishedBores', []):
        if bound[bore['feature']]['kind'] != 'bore':
            row.setdefault('topologyIssues', []).append(
                'Feature '+bore['feature']+' has a finished bore specification but does not form a closed bore.')


def parts(db, pid, rid, kit, rear, router=None):
    """The revision's made parts and their process (router: a process text -> a method id; route by default, a project's own method's words)."""
    revision, doc = cad.rev(db,pid,rid)
    legacy = {}
    if pid == projects.BOARD and doc.get('signature'):
        path = projects.ROOT/'guides/releases'/doc['signature']/'page.html'
        if path.is_file():
            legacy = archived_specifications(str(path),doc['release'],path.stat().st_mtime_ns)
    rows = []
    pending, jobs = [], {}
    import project_rules
    for key, part in doc['parts'].items():
        if projects.BOARD != pid and project_rules.role(part) == 'reference':continue          # (10 Dec) never made: no fabrication route or quote
        made, variant, rear_type = legacy.get(key, ({},None,None))
        if variant in ('mine','public') and variant != kit or rear_type in ('plain','frame') and rear_type != rear:
            continue
        spec = part.get('manufacturing') or {}
        process = spec.get('process') or made.get('proc','')
        kind = (router or route)(process)
        if not kind or not part.get('mesh'):
            continue
        features = cad.resolve(doc['parts'],[key])[key]['features'] if part.get('features') else []
        base = features[0] if features else {}
        stock = spec.get('material') or made.get('mat') or part.get('material') or ''
        # A profile extrusion is sheet thickness. A bend's bounding box is not.
        thick = base.get('args',{}).get('height') if base.get('type') in ('block','profile','cylinder') and kind=='laser' else None
        if thick is None:
            thick = made.get('t')
        holes = [dict(f['args'],diameter=f.get('cutDiameterMm',f['args']['diameter'])) if kind=='laser' else f['args']
                 for f in features if f['type']=='hole' and 'plane' not in f]
        unresolved_pilot=any(h['diameter'] is None for h in holes)
        if unresolved_pilot:holes=[]
        finish_bores=[]
        for raw,feature in zip(part.get('features',[]),features):
            limits=cad.diameter_limits(raw,feature['args'].get('diameter'))
            if limits:finish_bores.append(limits)
        metrics = {}
        if kind!='laser' and holes:
            metrics['holeDiameterMm'] = min(h['diameter'] for h in holes)
            if len(holes)>1:
                metrics['holeWebMm'] = min(math.hypot(a['x']-b['x'],a['y']-b['y'])-(a['diameter']+b['diameter'])/2
                                           for i,a in enumerate(holes) for b in holes[i+1:])
        rows.append(dict(id=key,name=part.get('name',key).split(' (')[0],material=stock,process=kind,
                         operations=process,thicknessMm=thick,metrics=metrics,mesh=part['mesh'],
                         finish=spec.get('finish',''),tolerance=spec.get('tolerance',''),hold=spec.get('hold','')))
        row=rows[-1]
        if finish_bores:
            row['finishedBores']=finish_bores
        authored=part.get('features',[])[:len(features)]
        if kind=='laser' and cad.laser_cuts(features,authored) is not None:
            hole_features=[f for f in authored if f['type']=='hole']
            topology=part.get('fabricationMetrics',{})
            if topology.get('version')==cad.CUT_TOPOLOGY_VERSION:
                apply_cut_topology(row,topology,hole_features)
            else:
                digest=hashlib.sha256(cad.encode(features)).hexdigest()
                jobs[digest]=features
                pending.append((row,digest,hole_features))
    measured=historical_cut_topologies(jobs,project=pid,revision=revision)
    for row,digest,holes in pending:
        apply_cut_topology(row,measured[digest],holes)
    return revision,rows


def verify_rules(provider, part):
    rules = [r for r in provider['rules'] if r['process']==part['process'] or
             part['process']=='bend' and r['process']=='laser']
    results = []
    for rule in rules:
        if 'materials' in rule and normal_material(part.get('material','')) not in {normal_material(g) for g in rule['materials']}:
            continue
        row = dict(id=rule['id'],description=rule['description'],section=rule['section'],
                   url=provider['sources'][rule['source']]['url'],state='Review')
        thick = part.get('thicknessMm')
        value = part.get('metrics',{}).get(rule.get('metric'))
        if value is not None and (not rule.get('condition') or rule['condition'] in part.get('conditions',[])):
            limit = rule.get('floorMm',0.)
            if 'thicknessFactor' in rule:
                limit = max(limit,thick*rule['thicknessFactor']) if thick else None
            if 'byThicknessMm' in rule:
                limit = rule['byThicknessMm'].get(format(thick,'g')) if thick else None
            if limit is not None:
                passed = math.isclose(value,limit,abs_tol=1e-8) if rule['predicate']=='nominal' else value>=limit-1e-8
                row.update(state='Pass' if passed else 'Outside rule',valueMm=round(value,4),limitMm=limit)
        results.append(row)
    return results


def normal_material(name):
    return ' '.join(name.upper().split())


def stock_status(cap, part):
    grade = next((g for g in cap['stock'] if normal_material(g) == normal_material(part['material'])), None)
    if not grade:
        return 'Verify exact material'
    t = part.get('thicknessMm')
    gauges = cap.get('stockThicknessMm', {}).get(grade, cap.get('thicknessMm'))
    if t and (gauges is not None and t not in gauges or
              'thicknessRangeMm' in cap and not cap['thicknessRangeMm'][0] <= t <= cap['thicknessRangeMm'][1]):
        return 'Thickness outside listing'
    if not t or gauges is None:
        return 'Verify exact stock'
    return 'Listed stock'


def fabrication_policy(db,pid):
    if pid==projects.BOARD:
        return dict(milling=False,finishBores=False,source='V9 fabrication requirements',version=0,editable=False)
    version,rules=workshop.config(db,'fabrication/'+pid,dict(finishBores=True))
    # (14 Dec: never two controls for the same thing) milling is CNC milling's switch in Manufacturing (methods/<project>, the one
    # record); the rules keep the finish-machined holes
    return dict(milling='cnc' not in _methods_record(db,pid)[2],finishBores=rules.get('finishBores',True),version=version,editable=True)


def save_policy(db,pid,data):
    if pid==projects.BOARD:raise ValueError('The board requirements are maintained with its engineering source.')
    # (14 Dec) {version, finishBores} (the rules dialog), or with milling (the API, an agent): milling switches CNC milling (save_method), so the switch
    # and the policy always agree; a 'No CNC milling' saved here before the switch stays until CNC milling is switched (_methods_record)
    if not isinstance(data,dict) or set(data)-{'milling'}!={'version','finishBores'} or any(type(data[k]) is not bool for k in ('milling','finishBores') if k in data):
        raise ValueError('Select the project’s permitted fabrication processes.')
    _,rules=workshop.config(db,'fabrication/'+pid,{})
    kept={'milling':False} if rules.get('milling') is False and 'milling' not in data else {}
    workshop.save(db,'fabrication/'+pid,data['version'],dict(kept,finishBores=data['finishBores']))
    if 'milling' in data:
        save_method(db,pid,{'version':_methods_record(db,pid)[0],('on' if data['milling'] else 'off'):'cnc'})
    return fabrication_policy(db,pid)


# (11 Dec) Manufacturing's suppliers panel: the supplier the owner picks for a method (one per project and process) and the suppliers the owner adds
# (a name, its https website, the processes it takes, a note). An added supplier has no reviewed design rules or delivery evidence.
def _saved_choice(db,pid,process):
    version,saved=workshop.config(db,'supplier-choice/'+pid+'/'+process,dict(provider=''))
    mode=saved.get('mode') or ('owner' if saved.get('provider') else 'agent')          # (a pick saved before 11 Dec 22:10 is the owner's)
    return version,dict(mode=mode,provider=saved.get('provider',''),agent=saved.get('agent') or {})


def supplier_choice(db,pid,process):
    version,saved=_saved_choice(db,pid,process)
    return dict(saved,version=version)


def own_suppliers(db,pid):
    version,saved=workshop.config(db,'supplier-own/'+pid,dict(items=[]))
    return version,saved.get('items',[])


def save_choice(db,pid,data):
    """(11 Dec 22:10) {process, version, mode: agent|owner, provider}: the owner's 'Agent decides' (the default) or 'I pick' and the owner's pick; the
    agent's pick is {process, version, by: 'agent', provider, reason} (kept beside the owner's; it counts while the mode is 'Agent decides').
    A bare {process, provider} (before modes) is the owner's pick, or 'Agent decides' when the provider is empty."""
    process=data.get('process')
    own=None if process in PROCESSES else project_method(db,pid,process)          # (11 Dec) a project's own method: one of its machines or suppliers
    if process not in PROCESSES and not own:raise ValueError('Choose a manufacturing process.')
    provider=data.get('provider','')
    if not isinstance(provider,str):raise ValueError('Choose a supplier.')
    valid={m['id'] for m in own['makers']} if own else {p['id'] for p in directory() if any(c['process']==process for c in p['capabilities'])}|\
        {s['id'] for s in own_suppliers(db,pid)[1] if process in s['processes']}
    if provider and provider not in valid:
        raise ValueError('Choose a supplier that takes this process.')
    _,saved=_saved_choice(db,pid,process)
    if data.get('by')=='agent':
        reason=projects.clean(data.get('reason'),160,'a one-line reason for the pick')
        if not provider:raise ValueError('Name the supplier the agent picks.')
        saved['agent']=dict(provider=provider,reason=reason,at=date.today().isoformat())
    else:
        mode=data.get('mode') or ('owner' if provider else 'agent')
        if mode not in ('agent','owner'):raise ValueError('Choose Agent decides or I pick.')
        if mode=='owner' and not provider:raise ValueError('Pick the supplier.')
        saved.update(mode=mode,provider=provider if mode=='owner' else saved['provider'])
    workshop.save(db,'supplier-choice/'+pid+'/'+process,data.get('version'),saved)
    return supplier_choice(db,pid,process)


# (11 Dec 22:10) Who makes a method's parts. 'Agent decides' is the default: the project agent's pick with its one-line reason, and until the
# agent has picked, this deterministic ranking of the installed suppliers (supplier_catalog.py) that take the process and deliver to the
# destination, ordered by the project's sourcing aims, so a choice always exists. 'I pick' is the owner's own. The choice feeds the
# Manufacturing panel, the BOM's rows, the order list and the quote requests (choices below).
def ensure_installed(db,pid,processes):
    import supplier_catalog as S
    _,dest=location(db,pid)
    try:
        return S.install(S.match(dest,processes,S.aims(db,pid)['aims']),'project '+pid+' needs '+', '.join(processes))
    except (OSError,ValueError):          # (a remote catalog that cannot be read: the installed suppliers still work)
        return []


def _based(sid):
    shop=next((s for s in catalog() if s['id']==sid),None)
    if (shop or {}).get('shipsFrom'):return shop['shipsFrom']
    import supplier_catalog          # (12 Dec, NEXT 2.5) a maker without a shop add-on (one the owner added): where its manifest says it is based
    return supplier_catalog.based(sid)


def rank_suppliers(db,pid,process,rows,dest=None):
    """the installed suppliers that take the process and deliver to the destination, best first -> [(provider, facts)]"""
    import supplier_catalog as S
    if dest is None:dest=location(db,pid)[1]
    country=dest.get('country')
    if not country:return []
    aims=S.aims(db,pid)['aims'];value=lambda k:S.value(aims,k)
    local_first=value('reach')!='Anywhere that delivers' or value('speed')!='No rush' or value('priority')=='Lowest cost'
    small=value('quantity')=='One' or value('priority')=='Lowest cost'
    have=set(S.installed())
    receipts=buyer_receipts(db,pid,dest)
    import logins
    saved=logins.saved()          # (12 Dec) the suppliers with a login saved in Settings, LOGINS (no secret: the index)
    out=[]
    for provider in directory():
        cap=next((c for c in provider['capabilities'] if c['process']==process),None)
        if cap is None or provider['id'] not in have:continue
        area=coverage(provider,dest)
        if not area or area=='Set destination':continue
        buyer=buyer_eligibility(provider,dest,receipts)
        if buyer['status']=='ineligible':continue
        based=_based(provider['id'])
        reach=0 if country in based else 1 if S.area(country) in {S.area(c) for c in based} else 2
        stock=[stock_status(cap,r) for r in rows if r.get('material')]
        shop=next((s for s in catalog() if s['id']==provider['id']),{})
        minimum=1 if small and shop.get('minimumOrder') else 0
        finish=-len([r for r in provider['rules'] if r['process']==process]) if value('priority')=='Best finish' else 0
        quotable,quote_why=quote_now(provider,saved)          # (12 Dec: prefer the makers the agent can quote itself; after the aims, buyer, delivery and stock)
        facts=dict(area=area,buyer=buyer['status'],reach=reach,based=based,listed=stock.count('Listed stock'),material=stock.count('Verify exact stock'),
                   outside=stock.count('Thickness outside listing'),parts=len(stock),minimum=bool(minimum),local=local_first,quote=quote_why,quotable=quotable)
        key=(reach if local_first else 0,0 if buyer['status']=='eligible' else 1,{'Listed destination':0,'Previous delivery quote':0,'Confirm postcode':1}.get(area,2),
             -facts['listed'],-facts['material'],facts['outside'],quotable,minimum,finish,reach,provider['name'].casefold())
        out.append((key,provider,facts))
    return [(p,f) for _,p,f in sorted(out,key=lambda t:t[0])]


def _reason(facts,rows,dest):
    from supplier_catalog import area as customs
    country=dest['country'];bits=[]
    if facts['reach']==0:bits.append('based in '+country)
    elif facts['reach']==1 and facts['local']:bits.append('ships within '+customs(country))
    bits.append('delivers to '+country+(' (confirm postcode)' if facts['area']=='Confirm postcode' else ''))
    stocks={(r['material'],r.get('thicknessMm')) for r in rows if r.get('material')}
    if facts['parts'] and facts['listed']==facts['parts'] and len(stocks)==1:
        m,t=next(iter(stocks));bits.append('takes '+m+(' '+format(t,'g')+' mm' if t else ''))
    elif facts['listed']:bits.append('lists the stock of '+str(facts['listed'])+' of '+str(facts['parts'])+' parts')
    elif facts['material']:bits.append('lists the material of '+str(facts['material'])+' of '+str(facts['parts'])+' parts, thickness to confirm')
    elif facts['parts']:bits.append('no listed stock for its '+str(facts['parts'])+' parts yet')
    if facts.get('quote'):bits.append(facts['quote'])
    if facts['buyer']!='eligible':bits.append('buyer terms to confirm')
    if facts['minimum']:bits.append('has a minimum order')
    text=', '.join(bits)
    return text[:1].upper()+text[1:]


def resolve_choice(db,pid,process,rows,dest=None):
    """the supplier that makes this method's parts: {mode, provider, name, url, reason, by: owner|agent|ranking|none, version, ranked}"""
    version,saved=_saved_choice(db,pid,process)
    if dest is None:dest=location(db,pid)[1]
    own=None if process in PROCESSES else project_method(db,pid,process)
    named=[dict(id=m['id'],name=m['name'],url=m.get('url','')) for m in own['makers']] if own else \
        [dict(id=s['id'],name=s['name'],url=s['url']) for s in own_suppliers(db,pid)[1] if process in s['processes']]
    ranked=[] if own else rank_suppliers(db,pid,process,rows,dest)
    pool={p['id']:dict(id=p['id'],name=p['name'],url=next(iter(p['sources'].values()))['url']) for p,_ in ranked}|{n['id']:n for n in named}
    out=dict(mode=saved['mode'],version=version,owner=saved['provider'],agent=saved['agent'],ranked=[p['id'] for p,_ in ranked])
    def pick(sid,by,reason):
        item=pool.get(sid) or {}
        return dict(out,provider=sid,name=item.get('name',''),url=item.get('url',''),by=by,reason=reason)
    if saved['mode']=='owner' and saved['provider'] in pool:
        return pick(saved['provider'],'owner','Your pick')
    agent=saved['agent']
    if saved['mode']=='agent' and agent.get('provider') in pool:
        return pick(agent['provider'],'agent',agent.get('reason',''))
    if ranked:
        p,facts=ranked[0];return pick(p['id'],'ranking',_reason(facts,rows,dest))
    if named:
        return pick(named[0]['id'],'ranking','The only '+('maker' if own and own['madeAt']=='machines' else 'supplier')+' named for this method: added by you, its rules not checked')
    return dict(out,provider='',name='',url='',by='none',reason='Set the delivery country first' if not dest.get('country') else
                'No installed supplier takes this method and delivers to '+dest['country']+': ask the chat to find one')


def choices(db,pid,rid=None,kit='mine',rear='frame'):
    """(11 Dec 22:10) the supplier of every method the revision's parts need: {process: resolve_choice + parts} for the BOM, the order list
    and the quote requests"""
    revision,rows=parts(db,pid,rid,kit,rear)
    by={}
    for r in rows:by.setdefault(r['process'],[]).append(r)
    ensure_installed(db,pid,[k for k in by if k in PROCESSES])
    dest=location(db,pid)[1]
    out={}
    for process,group in by.items():
        c=resolve_choice(db,pid,process,group,dest);c.pop('ranked',None)
        out[process]=dict(c,parts=[r['id'] for r in group])
    return dict(revision=revision,destination=dest,methods=out)


def save_own(db,pid,data):
    version,items=own_suppliers(db,pid)
    if data.get('remove') is not None:
        if not any(s['id']==data['remove'] for s in items):raise ValueError('This supplier was removed already.')
        items=[s for s in items if s['id']!=data['remove']]
    else:
        add=data.get('add')
        if not isinstance(add,dict):raise ValueError('Enter the supplier.')
        name=projects.clean(add.get('name'),80,'the supplier name')
        url=add.get('url')
        parts=urlsplit(url) if isinstance(url,str) and len(url)<=300 else None
        if not parts or parts.scheme!='https' or '.' not in (parts.hostname or '') or parts.username or parts.password or parts.port:
            raise ValueError('Enter the supplier website as an https:// address.')
        processes=add.get('processes')
        if not isinstance(processes,list) or not processes or any(p not in PROCESSES for p in processes):raise ValueError('Choose what the supplier makes.')
        note=projects.clean(add['note'],300,'a note') if isinstance(add.get('note'),str) and add['note'].strip() else ''
        if len(items)>=40:raise ValueError('Remove a supplier first: up to 40.')
        items=items+[dict(id='own-'+hashlib.sha256((name+url+str(len(items))+str(version)).encode()).hexdigest()[:10],name=name,url=url,
                          processes=[p for p in PROCESSES if p in processes],note=note)]
    workshop.save(db,'supplier-own/'+pid,data.get('version'),dict(items=items))
    return dict(version=version+1,items=items)


# (11 Dec) A project's own methods, beside the builder's (methods.json): added from Manufacturing ('Add a method') or by the project's agent, kept
# with the project in the local data. Each: its name, what it makes, where it is made (the owner's machines or suppliers) and their names, and the
# words that find its components (a component whose process mentions one of them is made by it). Manufacturing shows it with the same two panels.
#   GET  /p/<project>/manufacturing/methods                    -> {version, methods: [{id, name, makes, madeAt, own?, match?, makers?}], off: [<id>]}
#   POST /p/<project>/manufacturing/methods  {version, add: {name, makes, madeAt: machines|suppliers, match: "words, ...", makers: ["name", ...]}}
#        {version, remove: <id>} · {version, method: <id>, addMaker: {name, url?, note?}} · {version, method: <id>, removeMaker: <maker id>}
#        {version, off: <id>} · {version, on: <id>}
#   python3 v10/work/log.py method <project> [add "<name>" --makes "..." --made-at machines|suppliers --match "words" --makers "a, b" | remove <id> | off <id> | on <id>]
#   the project chat: its manufacturing_method tool (project_chat.py)
# (14 Dec) a small on/off switch per method, all on by default, which the agent may switch too (a project told to use only 3D printing turns
# the others off) off: the methods this project does not use
# (any method, the builder's or its own; none by default), switched on its card in Manufacturing or by the agent, which designs with the others (context)
# (14 Dec) the switch is the one record of it: CNC milling's is the project's milling (fabrication_policy, never a second control), 3D printing's is the
# agent's printingEnabled (workshop.builder_context), and the processes the definition of done allows leave out those switched off (project_rules.allowed)
MADE_AT = ('machines', 'suppliers')


def _methods_record(db,pid):
    version,saved=workshop.config(db,'methods/'+pid,dict(items=[]))
    items=saved.get('items',[])
    ids=[m['id'] for m in METHODS]+[m['id'] for m in items]
    off=set(saved.get('off',[]))
    # (14 Dec) CNC milling is off on the board (its V9 rule: no milling), and for a project whose fabrication rules said 'No CNC milling' before the
    # switch, until it is switched on (save_method): the switch is the one place the project's milling is read from (fabrication_policy)
    if pid==projects.BOARD or workshop.config(db,'fabrication/'+pid,{})[1].get('milling') is False:off.add('cnc')
    return version,items,[k for k in ids if k in off]          # (off in Manufacturing's order; a removed method's id never stays)


def project_methods(db,pid):
    version,items,_=_methods_record(db,pid)
    return version,items


def project_method(db,pid,method_id):
    return next((m for m in project_methods(db,pid)[1] if m['id']==method_id),None) if isinstance(method_id,str) else None


def methods(db,pid):
    version,items,off=_methods_record(db,pid)
    return dict(version=version,methods=[dict(m) for m in METHODS]+[dict(m,own=True) for m in items],off=off)


def method_router(method):
    """A process text -> this method's id when it mentions one of the method's words."""
    words=[w for w in method.get('match',[]) if w]
    pattern=re.compile(r'(?<!\w)(?:'+'|'.join(re.escape(w) for w in words)+r')(?!\w)',re.I) if words else None
    return lambda text: method['id'] if pattern and pattern.search(text or '') else ''


def _maker(add,count,salt):
    if not isinstance(add,dict) or set(add)-{'name','url','note'}:raise ValueError('Enter the machine or supplier: its name, a website, a note.')
    name=projects.clean(add.get('name'),80,'its name')
    url=add.get('url') or ''
    if url:
        parts=urlsplit(url) if isinstance(url,str) and len(url)<=300 else None
        if not parts or parts.scheme!='https' or '.' not in (parts.hostname or '') or parts.username or parts.password or parts.port:
            raise ValueError('Enter the website as an https:// address, or leave it empty.')
    note=projects.clean(add['note'],300,'a note') if isinstance(add.get('note'),str) and add['note'].strip() else ''
    return dict(id='mk-'+hashlib.sha256((name+url+str(count)+salt).encode()).hexdigest()[:8],name=name,url=url,note=note)


def save_method(db,pid,data):
    version,items,off=_methods_record(db,pid)
    if not isinstance(data,dict):raise ValueError('Send the method.')
    if data.get('off') is not None or data.get('on') is not None:          # (14 Dec) a method switched off or on for this project
        if data.get('off') is not None and data.get('on') is not None:raise ValueError('Turn one method off or on.')
        key=data['off'] if data.get('off') is not None else data['on']
        ids=[m['id'] for m in METHODS]+[m['id'] for m in items]
        if not isinstance(key,str) or key not in ids:raise ValueError('Choose one of this project\'s methods.')
        if key=='cnc' and pid==projects.BOARD and data.get('on') is not None:          # (14 Dec: the board's V9 rule, no milling)
            raise ValueError('The board requirements are maintained with its engineering source.')
        want=set(off)|{key} if data.get('off') is not None else set(off)-{key}
        if want==set(off):return methods(db,pid)          # (it is so already: nothing to save)
        off=[k for k in ids if k in want]
    elif data.get('remove') is not None:
        if not any(m['id']==data['remove'] for m in items):raise ValueError('This method was removed already.')
        items=[m for m in items if m['id']!=data['remove']]
        off=[k for k in off if k!=data['remove']]
    elif data.get('method') is not None:
        method=next((m for m in items if m['id']==data['method']),None)
        if not method:raise ValueError('Choose one of this project\'s own methods.')
        if data.get('removeMaker') is not None:
            if not any(k['id']==data['removeMaker'] for k in method['makers']):raise ValueError('This one was removed already.')
            method=dict(method,makers=[k for k in method['makers'] if k['id']!=data['removeMaker']])
        else:
            if len(method['makers'])>=20:raise ValueError('Remove one first: up to 20.')
            method=dict(method,makers=method['makers']+[_maker(data.get('addMaker'),len(method['makers']),str(version))])
        items=[method if m['id']==method['id'] else m for m in items]
    else:
        add=data.get('add')
        if not isinstance(add,dict) or set(add)-{'name','makes','madeAt','match','makers'}:raise ValueError('Enter the method: its name, what it makes, where it is made.')
        name=projects.clean(add.get('name'),60,'the method\'s name')
        if any(m['name'].lower()==name.lower() for m in METHODS)or any(m['name'].lower()==name.lower() for m in items):
            raise ValueError('This project already has a method with that name.')
        makes=projects.clean(add['makes'],200,'what it makes') if isinstance(add.get('makes'),str) and add['makes'].strip() else ''
        made_at=add.get('madeAt','suppliers')
        if made_at not in MADE_AT:raise ValueError('Choose where it is made: your machines or suppliers.')
        match=add.get('match')
        words=[w.strip() for w in (match.split(',') if isinstance(match,str) else match if isinstance(match,list) else []) if isinstance(w,str) and w.strip()]
        if not words:words=[name.split()[0]] if len(name.split()[0])>2 else [name]
        if len(words)>8 or any(len(w)>40 for w in words):raise ValueError('Give up to 8 words of up to 40 characters.')
        names=add.get('makers') or []
        if isinstance(names,str):names=[n for n in re.split(r'[,\n]',names)]
        if not isinstance(names,list) or len(names)>20:raise ValueError('Name up to 20 machines or suppliers.')
        if len(items)>=20:raise ValueError('Remove a method first: up to 20.')
        slug=re.sub(r'[^a-z0-9]+','-',name.lower()).strip('-')[:24] or 'method'
        mid='m-'+slug+'-'+hashlib.sha256((pid+name+str(version)).encode()).hexdigest()[:4]
        makers=[_maker(dict(name=n) if isinstance(n,str) else n,i,mid) for i,n in enumerate(n for n in names if not isinstance(n,str) or n.strip())]
        items=items+[dict(id=mid,name=name,makes=makes,madeAt=made_at,match=words,makers=makers)]
    workshop.save(db,'methods/'+pid,data.get('version'),dict(items=items,off=off))
    if data.get('on')=='cnc':          # (14 Dec) CNC milling on: a 'No CNC milling' its fabrication rules kept from before the switch goes with it
        version,rules=workshop.config(db,'fabrication/'+pid,{})
        if rules.get('milling') is False:workshop.save(db,'fabrication/'+pid,version,{k:v for k,v in rules.items() if k!='milling'})
    if data.get('off')=='printing':          # (14 Dec) 3D printing off: its beds are no longer planned on a workshop printer (a printer's page opened turns both on: workshop.change)
        version,prefs=workshop.config(db,'project/'+pid,{})
        if prefs.get('enabled'):workshop.save(db,'project/'+pid,version,dict(prefs,enabled=False,wasEnabled=True))
    if data.get('on')=='printing':          # (14 Dec, the review) on again: its beds go back on the workshop printer they were planned on before the off
        version,prefs=workshop.config(db,'project/'+pid,{})
        if prefs.get('wasEnabled'):workshop.save(db,'project/'+pid,version,dict({k:v for k,v in prefs.items() if k!='wasEnabled'},enabled=True))
    return methods(db,pid)


def policy_issues(policy,process,bores=()):
    issues=[]
    if process=='cnc' and not policy['milling']:issues.append('This project excludes CNC milling.')
    if not policy['finishBores']:
        for b in bores:
            if b['operation'] in ('ream','bore','grind'):
                issues.append('Hole '+b['feature']+' requires '+b['operation']+' finishing, which this project excludes.')
    return issues


def method_off_issues(db,pid,process,part=None):
    """(14 Dec) a method switched off for this project (its card's switch, or the agent): the suppliers panel and the agent's sourcing tool name it, with
    the component asked, and its quotes are not comparable (CNC milling: policy_issues says so, through the fabrication policy)"""
    if process=='cnc' or process not in _methods_record(db,pid)[2]:return []
    name=next((m['name'] for m in METHODS if m['id']==process),None) or (project_method(db,pid,process) or {}).get('name') or process
    said='this project excludes '+(name if name[:2].isupper() else name[:1].lower()+name[1:])+' (its switch in Manufacturing is off).'
    return [part['name']+': '+said if part else said[:1].upper()+said[1:]]


def pcb_facts(provider, cap):
    """(11 Dec) A PCB supplier's board rules and what an order needs, each with its source page and the date it was read."""
    ref = lambda key: dict(url=provider['sources'][key]['url'], reviewed=provider['sources'][key]['reviewed'])
    return dict(pcb=dict(cap['pcb'], **ref(cap['source'])),
                orderFiles=[dict(file=f['file'], assembly=f.get('assembly', False), **ref(f['source'])) for f in cap['orderFiles']])


def stores(db, pid, rid, kit, rear, process, component='', measure='cached'):
    """A method's parts and the shops that make them for this project. CNC parts carry processRules (process_check): the
    manufacturing rules judged on what was measured (measure='wait' measures first, as the agent's lookup of one part does)."""
    own_method = None if process in PROCESSES else project_method(db, pid, process)          # (11 Dec) or one of the project's own methods
    if process not in PROCESSES and not own_method:
        raise ValueError(f'Unknown manufacturing process {process!r}: use one of '+', '.join(sorted(PROCESSES))+' or a method this project added (3D printing is planned with print_plan).')
    if rear not in ('frame','plain') or kit not in ('mine','public'):
        raise ValueError('Unknown kit or rear plate variant.')
    revision,rows = parts(db,pid,rid,kit,rear,method_router(own_method) if own_method else None)
    rows = [r for r in rows if r['process']==process]
    part = next((r for r in rows if r['id']==component), None)
    if component and not part:
        raise ValueError('Select a part made by this process in the displayed revision.')
    version,dest = location(db,pid)
    from supplier_guides import archived
    choices, excluded = [], []
    receipts = buyer_receipts(db,pid,dest)
    if not own_method:ensure_installed(db,pid,[process])          # (11 Dec 22:10) the catalog's matching suppliers, installed into the local data
    import supplier_catalog
    have = set(supplier_catalog.installed())
    for provider in directory():
        if provider['id'] not in have:continue
        cap = next((p for p in provider['capabilities'] if p['process']==process),None)
        area = coverage(provider,dest)
        if cap is None or not area or area == 'Set destination':
            continue
        buyer = buyer_eligibility(provider, dest, receipts)
        if buyer['status'] == 'ineligible':
            excluded.append(dict(id=provider['id'], name=provider['name'], buyer=buyer))
            continue
        basis = part or dict(process=process)
        choices.append(dict(id=provider['id'],name=provider['name'],buyer=buyer,delivery=area,note=provider['delivery']['note'],
                            stock=stock_status(cap,part) if part else '',listed=cap['stock'],flags=provider_flags(provider,dest,buyer),
                            rules=verify_rules(provider,basis),sources={k:dict(ref,archived=archived(provider['id'],k)) for k,ref in provider['sources'].items()},
                            **(pcb_facts(provider,cap) if process=='pcb' else {})))
    policy=fabrication_policy(db,pid)
    shops=catalog_choices(dest)
    own_version,own=own_suppliers(db,pid)
    if process=='cnc':          # each milled part against the published rules, and against each listed shop's own limits where it publishes them
        import process_check
        listed={c['id'] for c in choices}
        process_check.cnc(db,pid,revision,rows,[p for p in directory() if p['id'] in listed],measure,only=component)
    return dict(revision=revision,parts=rows,providers=choices,excludedProviders=excluded,destination=dest,version=version,policy=policy,
                **({'method':own_method} if own_method else {}),
                **({'pcbSuppliers':[dict(id=p['id'],name=p['name'],listed=cap['stock'],**pcb_facts(p,cap)) for p in directory()          # (11 Dec) every PCB supplier's
                                    for cap in p['capabilities'] if cap['process']=='pcb']} if process=='pcb' else {}),          # rules, whatever the destination
                choice=resolve_choice(db,pid,process,rows,dest),aims=supplier_catalog.aims(db,pid),ownProviders=[s for s in own if process in s['processes']],ownVersion=own_version,
                destinationNeeded=destination_needed(dest),
                policyIssues=policy_issues(policy,process,(part or {}).get('finishedBores',[]))+(part or {}).get('topologyIssues',[])+method_off_issues(db,pid,process,part),
                countries=sorted(COUNTRIES),catalogs=shops['shops']+[dict(row,offers=[],flags=[dict(code='unreadable',level='warn',text=row['reason'])])
                                                                     for row in shops['unreadable']])


def quote_scope(pid, rid, kit, rear, part, dest, quantity):
    if type(quantity) != int or not 1 <= quantity <= 100000:
        raise ValueError('Enter a positive whole quantity up to 100000.')
    # the manufacturing rules' results are findings about the part, not what is quoted: a quote's scope stays as it was
    part = {k: v for k, v in part.items() if k not in ('processRules', 'processRulesByShop')}
    # Keep historical quotes reachable for their original, unspecified buyer.
    if dest.get('buyerType') == 'unspecified':
        dest = {key: value for key, value in dest.items() if key != 'buyerType'}
    return hashlib.sha256(cad.encode([pid,rid,kit,rear,part,dest,quantity])).hexdigest()


def quote_data(db, pid, state, kit, rear, component, qty, currency, payload=None):
    if currency not in ('EUR','USD','CAD','GBP','CHF'):
        raise ValueError('Choose a comparison currency.')
    part = next((p for p in state['parts'] if p['id']==component),None)
    if not part:
        raise ValueError('Choose a CAD component to compare.')
    scope = quote_scope(pid,state['revision'],kit,rear,part,state['destination'],qty)
    for shop in state['providers']:
        key = 'supplier-quote/'+scope+'/'+shop['id']+'/'+currency
        version, row = workshop.config(db,key,{})
        if payload and shop['id']==payload['provider']:
            if payload.get('scope')!=scope:
                raise projects.Conflict('The part, quantity or destination changed. Reload the comparison.')
            if not state['destination']['country'] or not state['destination']['postcode']:
                raise ValueError('Set the delivery country and postcode first.')
            total = payload.get('amount')
            if not number(total) or not 0 < total <= 1e9:
                raise ValueError('Enter a positive total in the selected currency.')
            if payload.get('kind') not in ('estimate','firm') or type(payload.get('exact')) is not bool or type(payload.get('landed')) is not bool:
                raise ValueError('Specify quote status, exact drawing scope and delivery terms.')
            try:
                expiry=date.fromisoformat(payload.get('validUntil',''))
            except (TypeError,ValueError):
                raise ValueError('Enter the validity date shown on the quote.')
            evidence=projects.clean(payload.get('evidence'),500,'a quote reference')
            if type(payload.get('buyerConfirmed', False)) is not bool:
                raise ValueError('Specify whether the quote is addressed to this buyer.')
            row=dict(buyerConfirmed=payload.get('buyerConfirmed',False),amount=total,validUntil=expiry.isoformat(),evidence=evidence,kind=payload['kind'],exact=payload['exact'],landed=payload['landed'])
            if row['buyerConfirmed']:
                row.update(providerId=shop['id'],buyerScope=buyer_scope(pid,state['destination']))
            workshop.save(db,key,payload.get('version'),row)
            provider = next(p for p in directory() if p['id'] == shop['id'])
            shop['buyer'] = buyer_eligibility(provider,state['destination'],buyer_receipts(db,pid,state['destination']))
            version+=1
        shop['quoteVersion']=version
        shop['quote']=row or None
        shop['comparable']=bool(shop['buyer']['status'] == 'eligible' and not state['policyIssues'] and row and row['kind']=='firm' and row['landed'] and row['exact'] and
                                row['validUntil']>=date.today().isoformat() and shop['delivery'] not in ('Set subdivision','Set destination') and not part['hold'] and
                                shop['stock']!='Thickness outside listing' and not any(r['state']=='Outside rule' for r in shop['rules']))
    if payload and payload.get('provider') not in {shop['id'] for shop in state['providers']}:
        raise ValueError('Choose a provider serving the project destination and buyer.')
    priced=[shop for shop in state['providers'] if shop['comparable']]
    state.update(scope=scope,currency=currency,quantity=qty,
                 lowest=[shop['id'] for shop in priced if shop['quote']['amount']==min(s['quote']['amount'] for s in priced)])
    return state


def context(db,pid):
    _,dest=location(db,pid)
    candidates = [(p, coverage(p,dest)) for p in directory()] if dest['country'] else []
    receipts = buyer_receipts(db,pid,dest)
    buyers = {p['id']: buyer_eligibility(p,dest,receipts) for p,area in candidates if area}
    delivery = {p['id']: area for p,area in candidates if area and buyers[p['id']]['status'] != 'ineligible'}
    labels={key:status for key,status in delivery.items() if status and status!='Set subdivision'}
    needed=destination_needed(dest)
    if needed and pid!=projects.BOARD:
        # (16 Dec) where the owner is is asked only when something here is bought or made by a supplier, and never after the owner declined it
        # (project_questions.destination_needed: the same rule as the location question)
        try:
            import project_questions
            if not project_questions.destination_needed(db,pid):needed=None
        except Exception:
            pass
    return dict(destination=dest,destinationNeeded=needed,fabrication=fabrication_policy(db,pid),providers=list(labels),delivery=labels,buyerEligibility=buyers,
                needsSubdivision=[key for key,status in delivery.items() if status=='Set subdivision'],processes=list(PROCESSES),
                methods=dict(off=_methods_record(db,pid)[2],          # (14 Dec) the methods the owner or the agent turned off for this project
                             rule='Design only with the methods that are on. When the owner says to use only some methods, turn the others off.'))


PRINTED = ('fdm', 'resin')          # (project_rules' process keys of 3D printing)


def sourcing_needed(db, pid):
    """(16 Dec) does where the owner is matter for this project: is anything here bought, or made by a supplier? It only reads (page reads
    call it too: no write and no wait on the write lock). Always for the board. True when
    (a) a part of the latest revision that is not a reference is bought (its role, a purchase, an order source or a supplier), made by a
        supplier's process (route: circuit boards, bending, CNC, laser), or made from stock that is bought (a process that is not 3D printing:
        wood, welding, sewing, hand tools);
    (b) the chosen concept buys a product (the agent's choice, or the owner's pick in that concept's choice question);
    (c) nothing is made or bought yet and the project's processes are unknown or go beyond 3D printing: the brief's, the owner's choices and the
        workshop's printer, less the methods switched off; never the workshop's general tool list, which is the same for every project."""
    if pid == projects.BOARD:
        return True
    import project_rules
    _, doc = cad.rev(db, pid)
    parts = [p for p in (doc.get('parts') or {}).values() if project_rules.role(p) != 'reference']
    for part in parts:
        spec = part.get('manufacturing') or {}
        process = str(spec.get('process') or '')
        keys = set(project_rules.canonical(process))
        if (project_rules.role(part) == 'bought' or spec.get('purchase') or spec.get('orderSource') or spec.get('supplier') or route(process)
                or (keys and not keys & set(PRINTED))):
            return True
    concept = chosen_concept(db, pid)
    if concept and concept.get('kind') == 'buy':
        return True
    if parts:
        return False
    processes = set(project_rules.allowed(db, pid, owner_tools=False, pinned=False)['processes'])
    return not processes or bool(processes - set(PRINTED))


def chosen_concept(db, pid):
    """(16 Dec) the concept the project goes with: the option the owner picked in its choice question, else the agent's choice; None before the
    concept step. It only reads"""
    import project_concepts
    latest = project_concepts.latest(db, pid)
    if not latest:
        return None
    concepts = latest.get('concepts') or []
    if latest.get('question'):
        row = db.execute('SELECT answer FROM ask_item WHERE project=? AND (id=? OR question=?) AND answered IS NOT NULL',
                         (pid, latest['question'], latest['question'])).fetchone()
        try:
            picked = (json.loads(row[0]) or {}).get('choice') if row and row[0] else None
        except (ValueError, AttributeError):
            picked = None
        concept = next((c for c in concepts if c.get('name') == picked), None)
        if concept:
            return concept
    return next((c for c in concepts if c.get('id') == latest.get('chosen')), None)


# Shop catalog (9 Dec 2026). A German clip project got UK hardware because the agent knew no German shop and the
# delivery country was unknown; minimum orders and made-to-order terms surprised the owner after choosing. Each shop's
# shop.json in the supplier catalog (12 Dec: its own repository, supplier_catalog.py) records what it sells, who may
# buy, where it delivers from and to, its minimum order, lead time, returns of custom items and how its prices can be
# read, each with a quote from the shop's own site. Selection below:
# destination first, individual buyers by default, flags before choosing, one shop for many lines, no marketplace
# where a maker or distributor sells the item.
def __getattr__(name):
    # (12 Dec) CATALOG: the supplier catalog folder in use (supplier_catalog.folder(): the copy of the suppliers repository, else the fallback)
    if name == 'CATALOG':
        import supplier_catalog
        return supplier_catalog.folder()
    raise AttributeError(name)


EU = frozenset('AT BE BG CY CZ DE DK EE ES FI FR GR HR HU IE IT LT LU LV MT NL PL PT RO SE SI SK'.split())
ITEMS = {
    'fasteners': ('screws', 'nuts', 'washers', 'threaded-rod', 'pins', 'retaining-rings', 'threaded-inserts', 'rivets', 'standoffs'),
    'machine-elements': ('ball-bearings', 'plain-bearings', 'linear-motion', 'shafts', 'gears', 'belts-pulleys', 'couplings', 'springs',
                         'operating-parts', 'clamps', 'extrusions', 'hinges-latches', 'castors-wheels', 'seals', 'magnets'),
    'electronics': ('components', 'connectors', 'wire-cable', 'batteries', 'motors', 'power-supplies', 'dev-boards'),
    'materials': ('metal-stock', 'plastic-sheet', 'timber', 'sheet-panels', 'cut-to-size'),
    'general': ('adhesives', 'tools'),
    'print': ('fdm', 'sla', 'sls', 'mjf', 'metal-print'),
    'sheet-metal': ('laser-cutting', 'bending', 'cnc-machining'),
}
ITEM_GROUP = {item: group for group, items in ITEMS.items() for item in items}
# Common words for the item kinds; plurals are handled separately.
WORDS = {
    'bolt': 'screws', 'machine screw': 'screws', 'nut': 'nuts', 'washer': 'washers', 'studding': 'threaded-rod', 'threaded rod': 'threaded-rod',
    'dowel': 'pins', 'dowel pin': 'pins', 'clevis pin': 'pins', 'split pin': 'pins', 'spring pin': 'pins', 'circlip': 'retaining-rings',
    'retaining ring': 'retaining-rings', 'insert': 'threaded-inserts', 'heat-set insert': 'threaded-inserts', 'spacer': 'standoffs',
    'bearing': 'ball-bearings', 'ball bearing': 'ball-bearings', 'bush': 'plain-bearings', 'bushing': 'plain-bearings',
    'linear guide': 'linear-motion', 'linear rail': 'linear-motion', 'belt': 'belts-pulleys', 'pulley': 'belts-pulleys',
    'knob': 'operating-parts', 'handle': 'operating-parts', 'lever': 'operating-parts', 'indexing plunger': 'operating-parts',
    'toggle clamp': 'clamps', 'aluminium profile': 'extrusions', 'aluminum extrusion': 'extrusions', 'hinge': 'hinges-latches',
    'latch': 'hinges-latches', 'castor': 'castors-wheels', 'caster': 'castors-wheels', 'wheel': 'castors-wheels', 'o-ring': 'seals',
    'seal': 'seals', 'resistor': 'components', 'capacitor': 'components', 'sensor': 'components', 'wire': 'wire-cable',
    'cable': 'wire-cable', 'battery': 'batteries', 'power supply': 'power-supplies', 'psu': 'power-supplies',
    'dev board': 'dev-boards', 'microcontroller': 'dev-boards', 'metal': 'metal-stock', 'aluminium': 'metal-stock',
    'aluminum': 'metal-stock', 'steel': 'metal-stock', 'acrylic': 'plastic-sheet', 'plastic': 'plastic-sheet', 'wood': 'timber',
    'lumber': 'timber', 'batten': 'timber', 'plywood': 'sheet-panels', 'mdf': 'sheet-panels', 'osb': 'sheet-panels',
    'panel': 'sheet-panels', 'cut to size': 'cut-to-size', 'glue': 'adhesives', 'pla': 'fdm', 'petg': 'fdm', 'resin': 'sla',
    'laser': 'laser-cutting', 'laser cut': 'laser-cutting', 'bend': 'bending', 'press brake': 'bending', 'cnc': 'cnc-machining',
    'milling': 'cnc-machining', 'machining': 'cnc-machining', '3d print': 'print', '3d printing': 'print', 'printing': 'print',
    'hardware': 'fasteners', 'machine element': 'machine-elements', 'electronic': 'electronics', 'sheet metal': 'sheet-metal',
    'diy store': 'diy', 'hardware store': 'diy', 'home improvement': 'diy', 'baumarkt': 'diy',
}
SHOP_KINDS = ('maker', 'distributor', 'diy-store', 'service', 'marketplace')
PRICE_READING = ('html', 'javascript', 'blocked', 'login', 'quote')
IMPORT_TERMS = ('included', 'buyer-pays', 'depends')
CUSTOM_RETURNS = ('excluded', 'restricted', 'case-by-case')
SHOP_FIELDS = {'id', 'name', 'kind', 'url', 'market', 'sites', 'domains', 'sells', 'items', 'shipsFrom', 'shipsTo', 'businessShipsTo',
               'buyers', 'refuses', 'minimumOrder', 'smallOrderFee', 'importCharges', 'importNote', 'leadTime', 'madeToOrder',
               'madeToOrderItems', 'returns', 'returnsCustom', 'prices', 'priceCheck', 'marketplaceSellers', 'caution', 'lookup', 'notes',
               'unverified', 'evidence', 'category'}
# A recorded policy needs a quote from the shop's own site for the field it supports.
EVIDENCE_FOR = {'items': 'items', 'shipsFrom': 'shipsFrom', 'shipsTo': 'shipsTo', 'businessShipsTo': 'shipsTo', 'buyers': 'buyers',
                'refuses': 'buyers', 'minimumOrder': 'minimumOrder', 'smallOrderFee': 'smallOrderFee', 'importCharges': 'importCharges',
                'leadTime': 'leadTime', 'returns': 'returns'}
# Third-party marketplaces, by the first label of the registrable domain (ebay.de, amazon.co.uk, de.aliexpress.com).
MARKETPLACES = frozenset('ebay amazon aliexpress alibaba temu wish etsy kleinanzeigen manomano banggood dhgate joom kaufland allegro '
                         'cdiscount mercadolibre'.split())
REACH_ORDER = {'domestic': 0, 'single-market': 1, 'unknown': 2, 'import': 3}
REACH_CLASS = {'domestic': 0, 'single-market': 0, 'unknown': 1, 'import': 2}
BUYER_ORDER = {'eligible': 0, 'unverified': 1, 'needs-buyer': 2}
DELIVERY_ORDER = {'listed': 0, 'business': 0, 'storefront': 1}
SELECTION_RULES = ('Only shops that deliver to the destination. Order: the buyer is accepted, delivery is verified, the shop ships from '
                   'inside the destination\'s customs area (same country, then the EU single market), it covers more of the needed '
                   'lines, fewer warnings. A shop shipping from outside the customs area is hidden for a line that a local shop sells '
                   '(wider=true lists it, flagged). A marketplace is never listed for a line that a maker or distributor sells. The plan '
                   'puts all lines at the fewest shops. Read each flag before choosing and tell the owner about minimum orders, '
                   'made-to-order items that cannot be returned, business-only terms and import charges.')


def registrable(host):
    """example.co.uk, shop.de: enough to tell one shop's subdomains from another's."""
    labels = host.lower().rstrip('.').split('.')
    if len(labels) >= 3 and len(labels[-1]) == 2 and labels[-2] in ('co', 'com', 'org', 'net', 'ac', 'gov', 'ltd', 'plc'):
        return '.'.join(labels[-3:])
    return '.'.join(labels[-2:])


def shop_domains(shop):
    hosts = [urlsplit(u).hostname for u in [shop['url'], *shop.get('sites', {}).values()]]
    return {registrable(h) for h in hosts} | {registrable(d) for d in shop.get('domains', [])}


def fee_rows(shop):
    fee = shop.get('smallOrderFee')
    return [] if fee is None else fee if isinstance(fee, list) else [fee]


def validate_shop(shop):
    """Reject a catalog shop whose recorded policies lack a quote from its own site."""
    if not isinstance(shop, dict) or set(shop) - SHOP_FIELDS:
        raise ValueError('Unknown catalog shop field in '+str(shop.get('id') if isinstance(shop, dict) else shop)+'.')
    sid = shop.get('id', '')
    if (not isinstance(sid, str) or not SLUG.fullmatch(sid) or not isinstance(shop.get('name'), str) or not shop['name'].strip()
            or shop.get('kind') not in SHOP_KINDS):
        raise ValueError('A catalog shop needs an id, a name and a kind: '+repr(sid))
    def https(url):
        u = urlsplit(url) if isinstance(url, str) else None
        if not u or u.scheme != 'https' or not u.hostname:
            raise ValueError(sid+': use HTTPS shop links.')
    https(shop['url'])
    for code, url in shop.get('sites', {}).items():
        https(url)
        if code not in COUNTRIES:
            raise ValueError(sid+': a regional storefront needs a country code.')
    if 'market' in shop and shop['market'] not in COUNTRIES:
        raise ValueError(sid+': market is the storefront\'s country code.')
    if not isinstance(shop.get('domains', []), list) or not all(isinstance(d, str) and '.' in d for d in shop.get('domains', [])):
        raise ValueError(sid+': list extra shop domains as host names.')
    for key in ('items', 'shipsFrom', 'shipsTo', 'buyers'):
        if not isinstance(shop.get(key), list):
            raise ValueError(sid+': '+key+' must be a list.')
    if any(item not in ITEM_GROUP for item in shop['items']):
        raise ValueError(sid+': unknown item kind '+', '.join(i for i in shop['items'] if i not in ITEM_GROUP)+'.')
    if 'madeToOrderItems' in shop and (not isinstance(shop['madeToOrderItems'], list) or shop.get('madeToOrder') != 'some'
                                       or any(i not in shop['items'] for i in shop['madeToOrderItems'])):
        raise ValueError(sid+': madeToOrderItems lists which of its item kinds a shop with some made-to-order goods cuts or configures.')
    # A shop whose range could not be read keeps the category its name and storefront announce, so it is mentioned only
    # for matching requests; its range stays unverified.
    if 'category' in shop and (shop['items'] or shop['category'] not in (*ITEMS, 'diy')):
        raise ValueError(sid+': category is only for a shop whose range could not be read; use a category name or diy.')
    if any(c not in COUNTRIES for c in shop['shipsFrom']):
        raise ValueError(sid+': shipsFrom takes country codes.')
    for key in ('shipsTo', 'businessShipsTo'):
        if any(c not in COUNTRIES and c not in ('EU', 'WORLD') for c in shop.get(key, [])):
            raise ValueError(sid+': '+key+' takes country codes, EU or WORLD.')
    refused = shop.get('refuses', [])
    if any(b not in BUYERS for b in shop['buyers'] + refused) or set(shop['buyers']) & set(refused):
        raise ValueError(sid+': buyers and refuses take individual or business, never both for one class.')
    minimum = shop.get('minimumOrder')
    if minimum is not None and (not isinstance(minimum, dict) or not number(minimum.get('amount'))
                                or minimum['amount'] > 0 and not re.fullmatch('[A-Z]{3}', str(minimum.get('currency')))):
        raise ValueError(sid+': a minimum order needs an amount and its currency.')
    for fee in fee_rows(shop):
        if (not isinstance(fee, dict) or not (fee.get('amount') is None or number(fee['amount']))
                or not re.fullmatch('[A-Z]{3}', str(fee.get('currency'))) or not (fee.get('below') is None or number(fee['below']))):
            raise ValueError(sid+': a small-order fee needs an amount (or null when unpublished), a currency and its threshold.')
        if 'from' in fee:
            date.fromisoformat(fee['from'])
    for key, allowed in (('importCharges', IMPORT_TERMS), ('madeToOrder', ('never', 'some', 'always')),
                         ('returnsCustom', CUSTOM_RETURNS), ('prices', PRICE_READING)):
        if key in shop and shop[key] not in allowed:
            raise ValueError(sid+': '+key+' must be one of '+', '.join(allowed)+'.')
    if 'marketplaceSellers' in shop and type(shop['marketplaceSellers']) is not bool:
        raise ValueError(sid+': marketplaceSellers is true or false.')
    own = shop_domains(shop)
    quoted = set()
    for item in shop.get('evidence', []):
        https(item.get('url'))
        if registrable(urlsplit(item['url']).hostname) not in own:
            raise ValueError(sid+': evidence must come from the shop\'s own site, not '+urlsplit(item['url']).hostname+'.')
        if not isinstance(item.get('quote'), str) or not item['quote'].strip() or not isinstance(item.get('field'), str):
            raise ValueError(sid+': each evidence entry quotes the shop for one field.')
        date.fromisoformat(item['reviewed'])
        quoted.add(item['field'])
    for key, field in EVIDENCE_FOR.items():
        if shop.get(key) not in (None, [], '') and field not in quoted:
            raise ValueError(sid+': '+key+' is recorded without a quote from the shop\'s site.')
    if shop.get('madeToOrder') in ('some', 'always') and not {'madeToOrder', 'items'} & quoted:
        raise ValueError(sid+': made-to-order items need a quote from the shop\'s site.')
    if not isinstance(shop.get('unverified', {}), dict):
        raise ValueError(sid+': unverified maps each field to the reason it could not be verified.')
    return shop


def catalog():
    import supplier_catalog          # (11 Dec) each shop's add-on <id>/shop.json in the supplier catalog (supplier_catalog.py), in id order
    return _catalog(supplier_catalog.signature())          # (12 Dec: kept per catalog in use and installed suppliers, as directory())


@lru_cache(maxsize=2)
def _catalog(_key):
    import supplier_catalog
    shops = []
    for path in supplier_catalog.addon_files('shop.json'):
        shop = validate_shop(json.loads(path.read_bytes()))
        if shop['id'] != path.parent.name:
            raise ValueError(path.parent.name+'/shop.json: its id must match its folder.')
        shops.append(shop)
    if len({s['id'] for s in shops}) != len(shops):
        raise ValueError('Duplicate catalog shop id.')
    return shops


catalog.cache_clear = _catalog.cache_clear


def destination_needed(dest):
    """None once the delivery country is known; otherwise what to ask the owner first."""
    if dest.get('country'):
        return None
    return dict(field='country', fields=['country', 'postcode', 'buyerType'], tool='destination',
                question='Which country should the parts be delivered to, and do you buy as an individual or as a registered business?',
                reason='Shops, delivery, import charges and buyer rules depend on the delivery country. Ask the owner for it before '
                       'choosing any shop or shop link; until then specify bought parts by standard, size and material only.')


def need_items(text):
    """Item kinds, categories or 'diy' from a comma-separated request such as 'screws, dowel pins, plywood'."""
    if text in (None, ''):
        return []
    if not isinstance(text, str) or len(text) > 600:
        raise ValueError('List the item kinds in need, comma separated.')
    wanted = []
    for raw in re.split(r'[,;\n]+', text):
        word = ' '.join(raw.lower().replace('_', ' ').split())
        if not word:
            continue
        forms = [word, word.replace(' ', '-')]
        forms += [f[:-1] for f in forms if f.endswith('s')] + [f+'s' for f in forms]
        token = next((f for f in forms if f in ITEM_GROUP or f in ITEMS or f == 'diy'), None) or next((WORDS[f] for f in forms if f in WORDS), None)
        if token is None:
            raise ValueError('Unknown item kind '+repr(raw.strip())+'. Use: '+'; '.join(g+': '+', '.join(i) for g, i in ITEMS.items())+
                             '; or a category name, or diy for DIY stores.')
        if token not in wanted:
            wanted.append(token)
    return wanted


def _countries(codes):
    out = set()
    for code in codes:
        out |= COUNTRIES if code == 'WORLD' else EU if code == 'EU' else {code}
    return out


def customs_area(country):
    return 'EU' if country in EU else country


def shop_reach(shop, country):
    """domestic, single-market (EU to EU), import (across a customs border) or unknown dispatch."""
    origins = shop.get('shipsFrom') or []
    if not origins:
        return 'unknown'
    if country in origins:
        return 'domestic'
    return 'single-market' if customs_area(country) in {customs_area(c) for c in origins} else 'import'


def shop_delivery(shop, country):
    """listed (the shop's delivery terms name the country), business (business addresses only), storefront (a storefront
    for that country, delivery unverified) or ''."""
    if country in _countries(shop['shipsTo']):
        return 'listed'
    if country in _countries(shop.get('businessShipsTo', [])):
        return 'business'
    return 'storefront' if country == shop.get('market') or country in shop.get('sites', {}) else ''


def evidence_url(shop, field):
    return next((e['url'] for e in shop.get('evidence', []) if e['field'] == field), shop['url'])


def shop_buyer(shop, dest, delivery):
    buyer = dest.get('buyerType', 'unspecified')
    refused = set(shop.get('refuses', []))
    if delivery == 'business':
        refused.add('individual')
    accepted = [b for b in shop['buyers'] if b not in refused]
    if 'individual' in refused:
        label = ('Business addresses only in '+dest['country'] if 'individual' not in shop.get('refuses', [])
                 else 'Registered businesses only')
    elif 'business' in refused:
        label = 'Individuals only (personal or household use)'
    elif set(accepted) == set(BUYERS):
        label = 'Individuals and businesses'
    elif accepted == ['individual']:
        label = 'Individuals (business buyers unverified)'
    elif accepted == ['business']:
        label = 'Businesses (individual buyers unverified)'
    else:
        label = 'Buyer eligibility unverified'
    if buyer in refused:
        status = 'ineligible'
    elif buyer == 'unspecified':
        status = 'needs-buyer' if 'individual' in refused else 'eligible' if 'individual' in accepted else 'unverified'
    else:
        status = 'eligible' if buyer in accepted else 'unverified'
    return dict(status=status, label=label, url=evidence_url(shop, 'shipsTo' if delivery == 'business' else 'buyers'))


def _money(amount, currency):
    return currency+' '+format(amount, 'g') if amount is not None else 'an unpublished amount'


def custom_lines(shop, lines):
    """Whether the lines bought at this shop can be cut, configured or made to order. lines=None: item unknown."""
    made = shop.get('madeToOrder')
    if made != 'some':
        return made == 'always'
    if 'madeToOrderItems' not in shop:
        return True  # any kind it sells may be cut or configured
    if lines is None:
        return False  # only some kinds are made to order, and the item is unknown
    kinds = set()
    for token in lines:
        kinds |= {token} if token in ITEM_GROUP else set(ITEMS.get(token, shop['items']))
    return bool(kinds & set(shop['madeToOrderItems']))


def shop_flags(shop, dest, delivery, reach, buyer, *, buyer_flags=True, lines=None):
    """What the owner should know before choosing this shop for the destination (lines: the item kinds bought there)."""
    flags = []
    def add(code, text, level='warn'):
        flags.append(dict(code=code, text=text, level=level))
    country = dest['country']
    if buyer_flags:
        if buyer['label'] == 'Registered businesses only':
            add('business-only', 'Sells only to registered businesses (shop terms).')
        elif buyer['label'].startswith('Business addresses only'):
            add('business-only', 'Delivers to '+country+' only to business addresses (shop terms).')
        elif buyer['label'].startswith('Individuals only'):
            add('consumer-only', 'Sells for personal or household use only (shop terms).')
        if buyer['status'] == 'unverified':
            add('buyer-unverified', buyer['label']+': its site does not say, or could not be read.')
    if delivery == 'storefront':
        add('delivery-unverified', 'Delivery to '+country+' is unverified: '+
            shop.get('unverified', {}).get('shipsTo', 'the terms of its '+country+' storefront were not read').rstrip('.')+'.')
    minimum = shop.get('minimumOrder') or {}
    if minimum.get('amount'):
        add('minimum-order', 'Minimum order '+_money(minimum['amount'], minimum['currency'])+
            (' ('+minimum['basis']+')' if minimum.get('basis') else '')+'.')
    fees = [f for f in fee_rows(shop) if f.get('amount') != 0]
    if fees:
        add('small-order-fee', 'Small-order fee: '+'; '.join(
            _money(f.get('amount'), f['currency'])+(' below '+_money(f['below'], f['currency']) if f.get('below') is not None else '')+
            (' from '+f['from'] if f.get('from') else '') for f in fees)+'.')
    made = shop.get('madeToOrder')
    if custom_lines(shop, lines):
        returns = shop.get('returnsCustom')
        add('made-to-order', ('Made to your file or dimensions.' if made == 'always' else
                              'Also sells cut, configured or made-to-order items.')+
            {'case-by-case': ' Returns of custom parts are decided case by case (shop terms).',
             None: ' Its terms do not say whether custom items can be returned.'}.get(returns, ''))
        if returns in ('excluded', 'restricted'):
            add('non-returnable', 'Cut, configured or made-to-order items '+
                ('cannot be returned (shop terms).' if returns == 'excluded' else 'are taken back only by agreement and with fees (shop terms).'))
    if reach == 'import':
        add('import', 'Ships from '+'/'.join(shop['shipsFrom'])+' to '+country+' across a customs border: '+{
            'included': 'the shop states duties and import VAT are prepaid.',
            'buyer-pays': 'import VAT, duties and carrier fees are charged to you on delivery (shop terms).',
            'depends': 'who pays import charges depends on the shipping option (shop terms).',
            None: 'import VAT and duties may be due on delivery; the shop does not say who pays.'}[shop.get('importCharges')]+
            (' '+shop['importNote'] if shop.get('importNote') else ''))
    elif reach == 'unknown':
        add('dispatch-unverified', 'Dispatch country not published: the parcel may come from outside '+
            ('the EU' if country in EU else country)+' with import charges.')
    prices = shop.get('prices')
    if prices == 'blocked':
        add('bot-blocked', 'Blocks automated reading: read_page cannot check its prices or stock. Verify the listing in a browser '
            'or prefer another shop.')
    elif prices == 'login':
        add('login-prices', 'Prices only after creating an account and signing in.')
    elif prices == 'quote':
        add('quote-only', 'Prices only from its quote tool or on request.', 'info')
    elif prices == 'javascript':
        add('javascript-prices', 'Prices render with JavaScript: read listings with read_page.', 'info')
    else:
        add('prices-unverified', 'How its prices can be read is unverified.', 'info')
    if shop.get('marketplaceSellers'):
        add('marketplace-sellers', 'Third-party sellers list on this site: choose items sold and shipped by '+shop['name']+' itself.')
    if shop['kind'] == 'marketplace':
        add('marketplace', 'Marketplace: use only when no maker or distributor sells the item.')
    if shop.get('caution'):
        add('caution', shop['caution'])
    return flags


def _offers(shop, wanted):
    items = set(shop['items'])
    if not wanted:
        return sorted(items)
    return [t for t in wanted if (t in items if t in ITEM_GROUP else shop['kind'] == 'diy-store' if t == 'diy'
                                  else bool(items & set(ITEMS[t])))]


def _warnings(row):
    return sum(f['level'] == 'warn' for f in row['flags'])


def catalog_choices(dest, need='', wider=False):
    """Catalog shops for bought parts and stock, ranked for the destination and buyer, with a shopping plan."""
    wanted = need_items(need)
    result = dict(destination=dest, destinationNeeded=destination_needed(dest), need=wanted, plan=[], uncovered=[], shops=[],
                  unreadable=[], excluded=[], hiddenOutsideCustomsArea=0, rules=SELECTION_RULES)
    country = dest.get('country')
    if not country:
        result['uncovered'] = wanted
        return result
    rows = []
    for shop in catalog():
        delivery = shop_delivery(shop, country)
        if not delivery:
            continue
        url = shop.get('sites', {}).get(country, shop['url'])
        if not shop['items']:
            groups = {ITEM_GROUP.get(t, t) for t in wanted}
            category = shop.get('category')
            if not wanted or category in groups or category == 'diy' and groups & {'fasteners', 'materials', 'general'}:
                result['unreadable'].append(dict(id=shop['id'], name=shop['name'], kind=shop['kind'], url=url, reason=(
                    shop.get('unverified', {}).get('items') or 'its range could not be read')))
            continue
        offers = _offers(shop, wanted)
        if not offers:
            continue
        buyer = shop_buyer(shop, dest, delivery)
        if buyer['status'] == 'ineligible':
            result['excluded'].append(dict(id=shop['id'], name=shop['name'], reason=buyer['label'], url=buyer['url']))
            continue
        reach = shop_reach(shop, country)
        rows.append(dict(id=shop['id'], name=shop['name'], kind=shop['kind'], url=url, sells=shop.get('sells', ''), offers=offers,
                         reach=reach, shipsFrom=shop['shipsFrom'], delivery={
                             'listed': 'Delivers to '+country, 'business': 'Delivers to '+country+' (business addresses only)',
                             'storefront': country+' storefront; delivery unverified'}[delivery],
                         buyer=buyer, flags=shop_flags(shop, dest, delivery, reach, buyer, lines=offers), leadTime=shop.get('leadTime', ''),
                         lookup=shop.get('lookup', ''), deliveryTerms=delivery))
    local = set().union(*(r['offers'] for r in rows if REACH_CLASS[r['reach']] == 0 and r['buyer']['status'] == 'eligible'
                          and r['deliveryTerms'] == 'listed' and r['kind'] != 'marketplace'))
    sold = set().union(*(r['offers'] for r in rows if r['kind'] != 'marketplace' and r['buyer']['status'] != 'needs-buyer'))
    kept = []
    for row in rows:
        if row['kind'] == 'marketplace':
            row['offers'] = [t for t in row['offers'] if t not in sold]
        elif row['reach'] == 'import' and not wider:
            row['offers'] = [t for t in row['offers'] if t not in local]
        if row['offers']:
            kept.append(row)
        else:
            result['hiddenOutsideCustomsArea'] += row['kind'] != 'marketplace'
    def rank(row, lines):
        return (BUYER_ORDER[row['buyer']['status']], DELIVERY_ORDER[row['deliveryTerms']], REACH_CLASS[row['reach']], -len(lines),
                REACH_ORDER[row['reach']], _warnings(row), row['name'].lower())
    kept.sort(key=lambda row: rank(row, row['offers']))
    remaining = list(wanted)
    while remaining:
        best = min(((rank(row, [t for t in row['offers'] if t in remaining]), row) for row in kept
                    if any(t in remaining for t in row['offers'])), key=lambda pair: pair[0], default=None)
        if best is None:
            break
        row = best[1]
        lines = [t for t in remaining if t in row['offers']]
        result['plan'].append(dict(shop=row['id'], name=row['name'], url=row['url'], lines=lines,
                                   warnings=[f['code'] for f in row['flags'] if f['level'] == 'warn']))
        remaining = [t for t in remaining if t not in lines]
    result['uncovered'] = remaining
    for row in kept:
        row.pop('deliveryTerms')
    result['shops'] = kept
    return result


def catalog_summary(result):
    dest = result['destination']
    if result['destinationNeeded']:
        return 'Delivery country needed before choosing shops'
    plan = '; '.join(p['name']+' ('+', '.join(p['lines'])+')'+(' · '+', '.join(p['warnings']) if p['warnings'] else '')
                     for p in result['plan'])
    return (dest['country']+' · '+(plan or str(len(result['shops']))+' shops')+
            (' · not covered: '+', '.join(result['uncovered']) if result['uncovered'] else ''))[:360]


def link_shop(url):
    """The catalog shop a product link belongs to (exact storefront host first, then its registered domain)."""
    host = (urlsplit(url).hostname or '').lower() if isinstance(url, str) else ''
    if not host:
        return None
    bare = host.removeprefix('www.')
    shops = catalog()
    exact = [s for s in shops if bare in {(urlsplit(u).hostname or '').lower().removeprefix('www.')
                                          for u in [s['url'], *s.get('sites', {}).values()]}]
    if exact:
        return exact[0]
    same = [s for s in shops if registrable(host) in shop_domains(s)]
    return same[0] if len(same) == 1 else None


def is_marketplace(url):
    host = (urlsplit(url).hostname or '') if isinstance(url, str) else ''
    return bool(host) and registrable(host).split('.')[0] in MARKETPLACES


def provider_flags(provider, dest, buyer):
    """Catalog terms for a fabrication provider: minimum order, made to order, returns, import, price reading."""
    shop = next((s for s in catalog() if s['id'] == provider['id']), None)
    if shop is None:
        return [dict(code='terms-unverified', level='warn', text='Minimum order, lead time and returns are not in the shop catalog.')]
    flags = shop_flags(shop, dest, 'listed', shop_reach(shop, dest['country']), buyer, buyer_flags=False)
    if buyer.get('label') == 'Registered businesses only':
        flags.insert(0, dict(code='business-only', level='warn', text='Sells only to registered businesses (shop terms).'))
    return flags


def sourcing_actions(parts, dest):
    """BOM rows (key, part, task, evidence, url) for shop links and suppliers on a project's parts."""
    linked, markets, rows = {}, {}, []
    made = False
    import project_rules
    for key, part in parts.items():
        if project_rules.role(part) == 'reference':continue          # (10 Dec) a reference object is never bought: no shop link to check
        spec = part.get('manufacturing') or {}
        name = part.get('name', key).split(' (')[0]
        made = made or bool(spec.get('purchase') or spec.get('orderSource') or route(spec.get('process', '')) or spec.get('supplier'))
        for url in dict.fromkeys(u for u in ((spec.get('orderSource') or {}).get('url'), (spec.get('purchase') or {}).get('catalog')) if u):
            if is_marketplace(url):
                markets.setdefault(url, []).append(name)
                continue
            shop = link_shop(url)
            if shop:
                linked.setdefault(shop['id'], [shop, [], False])[1].append(name)
        if spec.get('supplier') and route(spec.get('process', '')):
            shop = next((s for s in catalog() if s['id'] == spec['supplier']), None)
            if shop:
                entry = linked.setdefault(shop['id'], [shop, [], True])
                entry[1].append(name)
                entry[2] = True
    country = dest.get('country')
    for url, names in markets.items():
        rows.append(('shop-marketplace-'+hashlib.sha256(url.encode()).hexdigest()[:16], ', '.join(dict.fromkeys(names)),
                     'Replace the marketplace link',
                     urlsplit(url).hostname+' is a marketplace. Buy from a maker, distributor or DIY store that delivers to '+
                     (country or 'the owner\'s country')+' (sourcing with process=catalog); keep a marketplace only when none '
                     'sells the item, and record why in the part notes.', url))
    if not country:
        if made:
            rows.insert(0, ('cad-destination', 'Delivery', 'Set the delivery country',
                            'Shops, delivery, import charges and buyer rules depend on the delivery country. Set it, and whether you '
                            'buy as an individual or a registered business, before choosing shops.', ''))
        return rows
    for shop, names, provider in linked.values():
        listed = ', '.join(dict.fromkeys(names))
        delivery = shop_delivery(shop, country)
        if not delivery:
            # A fabrication provider's coverage is checked by its own route task.
            if not provider:
                rows.append(('cad-shop-delivery-'+shop['id'], shop['name'], 'Choose a shop that delivers to '+country,
                             shop['name']+' does not list '+country+' among its delivery countries (shop terms). Parts: '+listed+'.',
                             evidence_url(shop, 'shipsTo')))
            continue
        buyer = shop_buyer(shop, dest, delivery)
        if buyer['status'] == 'ineligible' and not provider:
            rows.append(('cad-shop-buyer-'+shop['id'], shop['name'], 'Choose a shop that sells to this buyer',
                         buyer['label']+' (shop terms). Parts: '+listed+'.', buyer['url']))
            continue
        reach = shop_reach(shop, country)
        warnings = [f['text'] for f in shop_flags(shop, dest, delivery, reach, buyer, buyer_flags=not provider) if f['level'] == 'warn']
        if reach == 'import':
            nearby = sorted((-len(set(s['items']) & set(shop['items'])), s['name']) for s in catalog()
                            if set(s['items']) & set(shop['items']) and shop_delivery(s, country) == 'listed' and s['kind'] != 'marketplace'
                            and REACH_CLASS[shop_reach(s, country)] == 0 and shop_buyer(s, dest, 'listed')['status'] == 'eligible')
            if nearby:
                warnings.append('Shops in '+('the EU' if country in EU else country)+' that sell such items: '+
                                ', '.join(name for _, name in nearby[:4])+'.')
        if warnings:
            rows.append(('shop-terms-'+shop['id'], shop['name'], 'Check the shop terms before ordering',
                         ' '.join(warnings)+' Parts: '+listed+'.', shop.get('sites', {}).get(country, shop['url'])))
    return rows
