#!/usr/bin/env python3
"""bom_data.py: what Manufacturing's bill of materials needs from the server (12 Dec), and the workbook it downloads.

  GET  /p/<project>/manufacturing/bom-data?kit=&rev=&rear=   the display currency (the delivery country's) and the ECB rates it converts with
       (currency_rates.json), the catalog shops' web addresses, the countries they ship from (a row's region) and their delivery time in their own
       words (13 Dec: the overview's delivery), the installed suppliers'
       countries, the agent's recorded BOM lines of a project (project_deliverables: price, currency, per each or pack, buy quantity, source or
       basis, the day it was read) and the quotes recorded in Manufacturing for each method's chosen supplier (quantity 1)
  POST /p/<project>/manufacturing/bom-model?kit=              the rows the page shows (the page's token): kept in the project's local data
       (workspaces/<project>/bom/<kit>.json, never a tracked file), so the download below is a plain link the browser follows from the click
  GET  /p/<project>/manufacturing/bom.xlsx?kit=               that BOM as an Excel workbook (bom_xlsx.py); the statuses, suppliers and order
       dates are read again from the components' progress records at that moment

A row of the model: {section, name, spec, material, method, supplier, region, qty, unit (a price for one, in its currency, or null), currency,
basis (where the price comes from), link (https), notes, ids (CAD ids), keys (the progress records: the ids, or line:<name>), status (the default
when no record says otherwise: In stock for something owned)}.
"""
import json
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parent))
import projects as P

RATES = Path(__file__).with_name('currency_rates.json')
STATUS_IDS = ('needed', 'quoted', 'ordered', 'making', 'made', 'stock', 'fitted')
STATUS_LABEL = dict(zip(STATUS_IDS, ('Needed', 'Quoted', 'Ordered', 'Printing or making', 'Made or received', 'In stock', 'Fitted')))
_rates = {}


def rates():
    """the exchange rates (units per 1 EUR) with their date and source; read again when the file changes"""
    stamp = RATES.stat().st_mtime_ns
    if _rates.get('stamp') != stamp:
        data = json.loads(RATES.read_text())
        countries = {c: cur for cur, codes in data.get('countries', {}).items() for c in codes.split()}
        _rates.update(stamp=stamp, value=dict(date=data['date'], source=data['source'], perEUR=data['perEUR'], countries=countries))
    return _rates['value']


def currency_for(country):
    """the delivery country's currency when the rates have it, else EUR"""
    r = rates()
    cur = r['countries'].get((country or '').upper(), 'EUR')
    return cur if cur in r['perEUR'] else 'EUR'


def destination(db, pid):
    try:
        import manufacturers
        return manufacturers.location(db, pid)[1]
    except Exception:
        return {}


def _text(value, limit):
    if value is None:
        return ''
    if not isinstance(value, (str, int, float)):
        raise ValueError('A BOM cell is text or a number.')
    return re.sub(r'[\x00-\x1f\x7f]+', ' ', str(value)).strip()[:limit]


def _number(value, low, high, what):
    if value is None or value == '':
        return None
    if isinstance(value, bool) or not isinstance(value, (int, float)) or value != value or not low <= value <= high:
        raise ValueError('Enter the ' + what + ' as a number from %g to %g.' % (low, high))
    return int(value) if float(value).is_integer() and abs(value) < 1e15 else float(value)


def normal(raw):
    """the page's model, checked and clipped: {title, revision, kit, destination, generated, currency, rows}"""
    if not isinstance(raw, dict) or not isinstance(raw.get('rows'), list):
        raise ValueError('Send the BOM as {title, rows: [...]}.')
    if len(raw['rows']) > 3000:
        raise ValueError('A BOM of at most 3000 lines.')
    rows = []
    for x in raw['rows']:
        if not isinstance(x, dict):
            raise ValueError('Each BOM line is an object.')
        ids = x.get('ids') or []
        keys = x.get('keys') or ids
        if not isinstance(ids, list) or not isinstance(keys, list) or len(ids) > 400 or len(keys) > 400:
            raise ValueError('A BOM line names at most 400 components.')
        link = _text(x.get('link'), 600)
        if link and not re.match(r'^https://[^\s/]+\.[^\s]+$', link):
            link = ''
        currency = _text(x.get('currency'), 12).upper()
        if currency and not re.fullmatch(r'[A-Z]{3}', currency):
            raise ValueError('A currency is its three-letter code.')
        status = _text(x.get('status'), 12)
        rows.append(dict(section=_text(x.get('section'), 120) or 'Components', name=_text(x.get('name'), 1000) or 'Unnamed component',
                         spec=_text(x.get('spec'), 1000), material=_text(x.get('material'), 160), method=_text(x.get('method'), 80) or 'Not set',
                         supplier=_text(x.get('supplier'), 160), region=_text(x.get('region'), 60) or 'Region unknown',
                         qty=_number(x.get('qty'), 0, 1e6, 'quantity'), unit=_number(x.get('unit'), 0, 1e9, 'price'), currency=currency,
                         basis=_text(x.get('basis'), 600), link=link, notes=_text(x.get('notes'), 600),
                         ids=[_text(i, 160) for i in ids if _text(i, 160)], keys=[_text(k, 160) for k in keys if _text(k, 160)],
                         status=status if status in STATUS_IDS else ''))
    if any(r['unit'] is not None and not r['currency'] for r in rows):
        raise ValueError('A price needs its currency.')
    return dict(title=_text(raw.get('title'), 120) or 'Project', revision=_text(raw.get('revision'), 20), kit=_text(raw.get('kit'), 40),
                destination=_text(raw.get('destination'), 200), generated=_text(raw.get('generated'), 40) or time.strftime('%Y-%m-%d %H:%M'),
                currency=_text(raw.get('currency'), 3).upper() or 'EUR', rows=rows)


def folder(pid):
    return P.ROOT / 'workspaces' / pid / 'bom'


def kit_name(kit):
    if kit not in ('mine', 'public'):
        raise ValueError('Choose a kit.')
    return kit


def save_model(db, pid, kit, raw):
    """keep the rows the page shows (the last ones), for the download"""
    model = normal(raw)
    model['currency'] = currency_for(destination(db, pid).get('country'))          # (the project's own, whatever the page sent)
    target = folder(pid)
    target.mkdir(parents=True, exist_ok=True)
    path = target / (kit_name(kit) + '.json')
    text = json.dumps(model, ensure_ascii=False, sort_keys=True)
    if not path.is_file() or path.read_text() != text:
        tmp = path.with_suffix('.tmp')
        tmp.write_text(text)
        tmp.replace(path)
    return dict(ok=True, rows=len(model['rows']), currency=model['currency'])


def load_model(pid, kit):
    path = folder(pid) / (kit_name(kit) + '.json')
    if not path.is_file():
        raise LookupError('Open Manufacturing once to prepare the BOM, then download it.')
    return json.loads(path.read_text())


def _least(records, keys, default):
    """a line's status: the least advanced of its components' (a line stands for all its instances), the default where none is recorded"""
    best, record = None, None
    for k in keys or []:
        r = records.get(k)
        s = (r or {}).get('status') or default or 'needed'
        if best is None or STATUS_IDS.index(s) < STATUS_IDS.index(best):
            best, record = s, r
    return best or default or 'needed', record or {}


def with_progress(db, pid, model):
    """the statuses and order details as recorded now (component_progress.py)"""
    import component_progress
    records = component_progress.records(db, pid)
    for row in model['rows']:
        status, record = _least(records, row.get('keys'), row.get('status'))
        row['status'] = STATUS_LABEL[status]
        row['orderedFrom'] = record.get('supplier') or ''
        row['orderDate'] = record.get('orderDate') or ''
        row['expected'] = record.get('expected') or ''
        if record.get('note') and not row.get('notes'):
            row['notes'] = record['note']
    return model


def now_text(now=None):
    """the moment of a download in this computer's time, its zone said: '2026-12-12 15:31 CET (UTC+01:00)'"""
    now = (now or __import__('datetime').datetime.now()).astimezone()
    off = now.strftime('%z')
    return now.strftime('%Y-%m-%d %H:%M ') + ((now.tzname() or '') + ' ').lstrip() + '(UTC' + off[:3] + ':' + off[3:] + ')'


def workbook(db, pid, kit):
    """-> (the .xlsx bytes, its file name)"""
    import bom_xlsx
    model = with_progress(db, pid, load_model(pid, kit))
    model['currency'] = currency_for(destination(db, pid).get('country'))
    model['generated'] = now_text()          # (the download's own moment, local time with its zone: never when the page last kept the rows)
    data = bom_xlsx.workbook(model, rates())
    # (12 Dec, the checker: 'Six-vial desk tray · Builder trial' became '...tray  Builder trial': a dropped character left two spaces) one space each
    stem = re.sub(r'\s+', ' ', re.sub(r'[^\w .()-]+', ' ', ' - '.join(x for x in (model['title'], 'BOM', ('r' + model['revision']) if model['revision'] else '', model['kit']) if x)))
    return data, (stem.strip() or 'BOM')[:120] + '.xlsx'


def _shops():
    """the catalog shops: their web addresses and the countries they ship from (a row's region), and (13 Dec) their delivery time in their own
    words (leadTime, quoted from their site: Manufacturing's overview reads it as days)"""
    import manufacturers as M
    out = []
    for s in M.catalog():
        lead = s.get('leadTime')
        out.append(dict(id=s['id'], name=s['name'], hosts=sorted(M.shop_domains(s)), shipsFrom=list(s.get('shipsFrom') or []),
                        leadTime=lead if isinstance(lead, str) else ''))
    return out


def _lines(db, pid):
    """a project's recorded BOM lines (the agent's deliverables): {component: line}"""
    if pid == P.BOARD:
        return {}
    try:
        import project_deliverables
        project_deliverables.ensure(db)
        return {r[0]: json.loads(r[1]) for r in db.execute('SELECT component, data FROM bom_line WHERE project=?', (pid,))}
    except Exception:
        return {}


def _quotes(db, pid, rev, kit, rear, dest):
    """the quote recorded for each part with its method's chosen supplier (quantity 1, any currency): {part: quote}"""
    import manufacturers as M
    import workshop
    out = {}
    try:
        revision, rows = M.parts(db, pid, rev, kit, rear)
        chosen = M.choices(db, pid, rev, kit, rear)['methods']
    except Exception:
        return out
    for row in rows:
        c = chosen.get(row.get('process')) or {}
        if row.get('process') not in M.PROCESSES or not c.get('provider'):
            continue
        try:
            scope = M.quote_scope(pid, revision, kit, rear, row, dest, 1)
        except Exception:
            continue
        for cur in ('EUR', 'USD', 'GBP', 'CHF', 'CAD'):
            _, q = workshop.config(db, 'supplier-quote/' + scope + '/' + c['provider'] + '/' + cur, {})
            if isinstance(q, dict) and isinstance(q.get('amount'), (int, float)) and q['amount'] > 0:
                out[row['id']] = dict(provider=c['provider'], supplier=c.get('name', ''), amount=q['amount'], currency=cur, kind=q.get('kind', ''),
                                      validUntil=q.get('validUntil', ''), landed=bool(q.get('landed')), exact=bool(q.get('exact')))
                break
    return out


def data(db, pid, rev, kit, rear):
    import manufacturers as M
    dest = destination(db, pid)
    r = rates()
    providers = {}
    try:
        for p in M.directory():
            providers[p['id']] = dict(name=p['name'], shipsFrom=list(M._based(p['id'])))
    except Exception:
        pass
    try:
        shops = _shops()
    except Exception:
        shops = []
    return dict(currency=currency_for(dest.get('country')), destination=dest, rates=dict(date=r['date'], source=r['source'], perEUR=r['perEUR']),
                shops=shops, providers=providers, lines=_lines(db, pid), quotes=_quotes(db, pid, rev, kit, rear, dest))
