"""The quote drivers (9 Dec): PCBWay's and JLCCNC's quote pages in the drivers' own headless Chrome, here against copies of those pages on this Mac
(fixtures/quote_drivers: mock forms with the live pages' structure, and the live forms saved by the dry runs of 9 Dec). No network: Chrome's name
lookups fail and the request guard passes only 127.0.0.1; the drivers' prices come from this check's own server (not prices).

Covers: the record's fields (plan: parts, drawings, per-part keys, quantities, materials; personal data refused); the request guard (a dry run: no
upload, no PUT, no file body, no POST off the service's read-only list; every run: no cart, order, payment, sign-in or tracker; a POST only to the
shop's own hosts); the UPLOAD STEP REFUSING to run in a dry run (DryRunRefused, before any lookup) and a dry run of each mock form (every selector
found, no file reaching the server although the page itself tries to upload); the selectors on the saved live forms; a whole approved PCBWay item
through the approvals executor (material, thickness, the drawing window with threads and Custom ±0.2, inserts, the remark, 1 and 10 sets, a DXF
that stays RFQ -> manual quote only, shipping to Germany with every carrier, the evidence, the register's columns, the job); a whole JLCCNC item
(Ship to Germany, the Edit Specifications window for a galvanized part with its finish, customs description and remark, 5052-H32 refused for its
unstated temper, a Manual Quote row, 1 and 10 sets, shipping); and the clear failure states: needs an account, form changed: field X missing,
blocked, manual quote only, with their evidence kept."""
import csv
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile
import threading
import time
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler

STUDY = Path(__file__).resolve().parent
WORK = STUDY.parent / 'work'
FIX = STUDY / 'fixtures' / 'quote_drivers'
tmp = Path(tempfile.mkdtemp(prefix='quote-drivers-check-'))
os.environ.setdefault('BOARD_WORK_DATA', str(tmp / 'data'))
os.environ.update(BOARD_WORK_EVENTS=str(tmp / 'events.jsonl'), BOARD_QUOTE_REGISTERS=str(tmp / 'registers'), BOARD_QUOTE_PROFILE=str(tmp / 'profiles'),
                  BOARD_QUOTE_OFFLINE='1', BOARD_QUOTE_TIME_SCALE='0.3', BOARD_QUOTE_DRIVERS='pcbway,jlccnc', CLAUDE_CODE_SESSION_ID='c0ffee' + '0' * 34,
                  BOARD_JOB_DIRECTORY=str(Path(os.environ['BOARD_WORK_DATA']) / 'jobs'))
os.environ.pop('BOARD_JOB', None); os.environ.pop('BOARD_APPROVALS_OFFLINE', None)
os.environ['BOARD_SHIP_TO'] = 'DE'          # (12 Dec) the fixture shops quote for Germany; the drivers no longer assume a country of their own
sys.path.insert(0, str(WORK))
import quote_browser as Q  # noqa: E402
from quote_browser import Browser, DryRunRefused, Stop  # noqa: E402
import quote_driver_pcbway as PW  # noqa: E402
import quote_driver_jlccnc as JL  # noqa: E402
import approvals as A  # noqa: E402
import common as W  # noqa: E402
assert str(W.DATA).startswith(str(Path(os.environ['BOARD_WORK_DATA']))), 'scratch data only'

# ---------------------------------------------------------------- the shops' server, on this Mac (records every request it is sent)
LOG, LOCK = [], threading.Lock()


def files_in(body):
    return re.findall(rb'filename="([^"]+)"', body)


class Shop(BaseHTTPRequestHandler):
    def log_message(self, *a): pass

    def send(self, code, data, ctype='application/json'):
        b = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(code); self.send_header('Content-Type', ctype); self.send_header('Content-Length', str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        p = self.path.split('?')[0]
        if p.startswith('/live/'):
            f = FIX / 'live' / (Path(p).name + '.gz')
            return self.send(200, gzip.decompress(f.read_bytes()), 'text/html; charset=utf-8') if f.is_file() else self.send(404, b'none', 'text/plain')
        if p == '/login': return self.send(200, b'<html><body><h1>Sign in</h1><input type=text name=account><input type=password name=password></body></html>', 'text/html')
        if p == '/captcha/challenge.html': return self.send(200, b'<html><body>Verify you are human</body></html>', 'text/html')
        f = FIX / Path(p).name
        if f.is_file() and f.suffix == '.html': return self.send(200, f.read_bytes(), 'text/html; charset=utf-8')
        return self.send(404, b'none', 'text/plain')

    def do_POST(self):
        n = int(self.headers.get('Content-Length') or 0); body = self.rfile.read(n) if n else b''
        p = self.path.split('?')[0]; ct = self.headers.get('Content-Type', '')
        rec = dict(path=p, ctype=ct.split(';')[0], files=[x.decode() for x in files_in(body)], t=time.time())
        try: data = json.loads(body) if 'json' in ct else {}
        except ValueError: data = {}
        rec['json'] = data
        with LOCK: LOG.append(rec)
        if p == '/common/upfile/':
            name = rec['files'][0] if rec['files'] else 'x'
            return self.send(200, dict(state='SUCCESS', url='/files/' + name, original=name))
        if p == '/Quote/GetThreeDFileDetail/':
            flat = re.search(r'\.(dxf|dwg|pdf)$', data.get('filename', ''), re.I)
            return self.send(200, dict(result=True, msg=dict(volume=0 if flat else 1500.0, sizeX=0 if flat else 120, sizeY=80, sizeZ=8)))
        if p == '/Quote/GetDeliveryDays/':
            pr = pcbway_price(data)
            return self.send(200, dict(OrderType=9, Price=pr, ListQty=[data.get('qty', 1)], CurrencySymbol='$', Data='3-5 Business Days', DeliveryDays=72, EndDeliveryDays=120))
        if p == '/Order/GetShipTypeIncludePrice':
            pieces = sum(int(x.get('qty') or 1) for x in data.get('parts') or []) or 1
            base = {'DE': (29.58, 22.10), 'US': (31.00, 25.00), 'FR': (30.00, 23.00)}.get(data.get('code') or 'US', (40, 35))
            w = round(0.5 * pieces, 2)
            return self.send(200, dict(ok=True, data=[dict(Id=1, ClassName='DHL', ShipMoney=round(base[0] + 0.5 * pieces, 2), ShipDays='2-4', TotalBoxVolumeWeight=w),
                                                       dict(Id=5, ClassName='FedEx-IP', ShipMoney=round(base[1] + 0.4 * pieces, 2), ShipDays='4-6', TotalBoxVolumeWeight=w),
                                                       dict(Id=9, ClassName='Global Standard Shipping', ShipMoney=-1, Msg="Global Standard Shipping isn't available for the parcel over 2.8kg weight.")]))
        if p == '/web/GetSubMaterialNote/': return self.send(200, dict(ok=True))
        if p == '/api/overseas3dpOrderPlatform/file/uploadFile': return self.send(200, dict(code=200, data=dict(dims='120 × 80 × 3 mm, Volume: 2400 mm³')))
        if p == '/api/overseas3dpOrderPlatform/plateMetal/fileOffer/quote':
            g = (data.get('goodsList') or [{}])[0]
            return self.send(200, dict(code=200, data=dict(totalPrice=jlccnc_price(g))))
        if p == '/api/overseas3dpOrderPlatform/cncCart/calculateShippingCost':
            pcs = int(data.get('pieces') or 1)
            return self.send(200, dict(code=200, weight=round(0.13 * pcs, 2), data=[dict(name='UPS Express Saver(DDP)', cost=round(25.51 + 0.3 * pcs, 2), days='2-4 business days', restriction='≤10000kg ≤270cm'),
                                                                                    dict(name='DHL Express (DDP)', cost=round(31.23 + 0.3 * pcs, 2), days='2-4 business days', restriction='≤10000kg ≤295x195cm'),
                                                                                    dict(name='My DHL Account', cost=2.0, days='--', restriction='≤10000kg'),
                                                                                    dict(name='Sea Shipment', cost=None, days='—', restriction='100-10000kg')]))
        return self.send(404, dict(error='no such address here'))


def pcbway_price(d):
    """the fixture shop's price (not a price): a per-piece figure from the row's settings, 40 % off from 10 pieces"""
    if d.get('variant') == 'rfq': return 'RFQ'
    t = float(d['thickness']) if re.match(r'^\d+(\.\d+)?$', str(d.get('thickness') or '')) else 3.0
    unit = 8 + 0.9 * t + (2.5 if d.get('threads') == 'Yes' else 0) + (1.5 if d.get('inserts') == 'Yes' else 0) + (3.0 if 'Zinc' in (d.get('finish') or '') else 0) + (1.0 if d.get('tolerance_type') == 'Yes' else 0)
    unit *= 1.2 if '6061' in d.get('material', '') else 0.8 if 'steel' in d.get('material', '').lower() else 1.0
    q = int(d.get('qty') or 1)
    return round(unit * q * (0.6 if q >= 10 else 1.0), 2)


def jlccnc_price(g):
    if re.search(r'\.dxf$|manual', g.get('name', ''), re.I): return 0
    unit = 2.0 + (1.5 if 'Steel' in g.get('type', '') else 0) + (0.8 if 'Stainless' in g.get('type', '') else 0) + (2.0 if g.get('finish') else 0)
    q = int(g.get('quantity') or 1)
    return round(unit * q * (0.55 if q >= 10 else 1.0) * (0.92 if g.get('currency') == 'EUR' else 1.0), 2)


srv = ThreadingHTTPServer(('127.0.0.1', 0), Shop); srv.daemon_threads = True
threading.Thread(target=srv.serve_forever, daemon=True).start()
BASE = 'http://127.0.0.1:%d/' % srv.server_address[1]
os.environ['BOARD_QUOTE_URL_PCBWAY_SHEET'] = BASE + 'pcbway_form.html?type=3'
os.environ['BOARD_QUOTE_URL_JLCCNC_SHEET'] = BASE + 'jlccnc_form.html'


def posts(path=None, since=0.0):
    with LOCK: return [r for r in LOG if r['t'] >= since and (path is None or r['path'] == path)]


def uploaded(since=0.0):
    return sorted(f for r in posts(since=since) for f in r['files'])


T0 = time.time()


def lap(what): print('%6.1f s  %s' % (time.time() - T0, what), flush=True)


# ---------------------------------------------------------------- 1. the record's fields
def item(fields, files, parts, iid='ap_20261209_120000_beef'):
    return dict(id=iid, sends=dict(fields=fields, files=files), why=dict(parts=parts))


def ff(name, data):
    p = tmp / 'cad' / name; p.parent.mkdir(exist_ok=True); p.write_bytes(data if isinstance(data, bytes) else data.encode())
    return dict(name=name, size=p.stat().st_size, sha256=hashlib.sha256(p.read_bytes()).hexdigest(), path=str(p))


STEP = 'ISO-10303-21;\nHEADER;\nFILE_NAME(\'%s\');\nENDSEC;\nDATA;\n#1=CARTESIAN_POINT((0.,0.,%d.));\nENDSEC;\nEND-ISO-10303-21;\n'
bracket, bracket_pdf, plate, panel = ff('bracket.step', STEP % ('bracket', 1)), ff('bracket.pdf', b'%PDF-1.4 bracket drawing\n'), ff('plate.step', STEP % ('plate', 2)), ff('panel.dxf', '0\nSECTION\n2\nENTITIES\n0\nENDSEC\n0\nEOF\n')
F = {'material': 'Aluminium 6061-T6', 'thickness_mm': 8, 'qty': 1, 'threads.bracket': 2, 'inserts.plate': 1, 'tolerance_mm': 0.2, 'finish': 'none, deburred',
     'remark': 'Tolerance +/-0.2 mm on cut edges.', 'process': 'Sheet metal', 'ship_to': 'DE'}
P = Q.plan(item(F, [bracket, bracket_pdf, plate, panel], ['bracket', 'plate', 'panel']), [bracket, bracket_pdf, plate, panel])
assert [p['part'] for p in P] == ['bracket', 'plate', 'panel'] and P[0]['drawing']['name'] == 'bracket.pdf' and P[2]['flat']['name'] == 'panel.dxf' and not P[2]['model'], P
assert P[0]['threads'] == 2 and P[1]['threads'] == 0 and P[1]['inserts'] == 1 and P[0]['inserts'] == 0 and P[0]['family'] == 'aluminum' and P[0]['grade'] == '6061-T6', P[0]
assert P[0]['qtys'] == [1, 10] and P[0]['tolerance'] == 0.2 and P[0]['thickness'] == 8.0
assert Q.quantities({'qty': 2}, 'x') == [2, 20] and Q.quantities({'qtys': '5,50,5'}, 'x') == [5, 50] and Q.quantities({'qty.x': 4, 'sets': '1'}, 'x') == [4]
assert Q.material_of('Aluminium 5052-H32') == ('aluminum', '5052-H32') and Q.material_of('Mild steel 1018')[0] == 'mild steel' and Q.material_of('Galvanized steel')[0] == 'galvanized steel'
assert Q.material_of('Stainless steel 304') == ('stainless steel', '304') and Q.process_of({}, [dict(name='a.stl')]) == 'print' and Q.process_of({'process': 'CNC machining'}, []) == 'cnc'
assert Q.money('$1,234.50') == (1234.5, 'USD') and Q.money('€3,94') == (3.94, 'EUR') and Q.money('RFQ') == (None, '') and Q.money('Manual Quote') == (None, '')
assert Q.country('de') == ('DE', 'Germany') and Q.country('Germany') == ('DE', 'Germany') and Q.plain_finish('none, deburred') and not Q.plain_finish('zinc plated')
for bad in ({'remark': 'call me at +49 170 1234567'}, {'note': 'ana@example.com'}):
    try: Q.plan(item(bad, [bracket], ['bracket']), [bracket]); raise AssertionError('personal data passed')
    except Stop as e: assert e.state == Q.PERSONAL and 'nothing was sent' in str(e), e

lap('fields')
# ---------------------------------------------------------------- 2. the request guard
prof = str(tmp / 'profiles' / 'guard')
dry = Browser(prof, dry_run=True, deny=PW.PCBWay.DENY, dry_allow=PW.PCBWay.DRY_ALLOW, post_hosts=PW.PCBWay.POST_HOSTS)
assert dry.decide('https://www.pcbway.com/common/upfile/', 'POST', 'multipart/form-data; boundary=x').startswith('dry run: no upload')
assert dry.decide('https://www.pcbway.com/common/upfile/', 'POST', 'application/x-www-form-urlencoded').startswith('dry run: no upload')
assert dry.decide('https://www.pcbway.com/Quote/GetDeliveryDays/?cncIndexSingle=1', 'POST', 'application/x-www-form-urlencoded') == 'dry run: no POST'
assert dry.decide('https://www.pcbway.com/web/GetSubMaterialNote/', 'POST', 'application/x-www-form-urlencoded') is None          # (a read-only option list)
assert dry.decide('https://bucket.oss-eu-central-1.aliyuncs.com/a.step', 'PUT', 'application/octet-stream').startswith('dry run: no upload')
assert dry.decide('https://www.pcbway.com/rapid-prototyping/manufacture/?type=3') is None and dry.decide('https://www.googletagmanager.com/gtag/js') == 'tracker or chat'
live = Browser(prof, deny=PW.PCBWay.DENY, post_hosts=PW.PCBWay.POST_HOSTS)
assert live.decide('https://member.pcbway.com/Order/AddToCartCNC/', 'POST') == 'cart, order or payment'
assert live.decide('https://www.pcbway.com/common/upfile/', 'POST', 'multipart/form-data') is None
assert "not the shop's own host" in live.decide('https://files.example.com/upload', 'POST', 'multipart/form-data')
assert live.decide('https://login.pcbway.com/Login.aspx') == 'sign-in' and live.decide('https://login.pcbway.com/VisitorJS.aspx') is None
jl = Browser(prof, deny=JL.JLCCNC.DENY, post_hosts=JL.JLCCNC.POST_HOSTS)
assert jl.decide('https://jlccnc.com/api/overseas3dpOrderPlatform/plateMetal/fileOffer/addShopCart', 'POST', 'application/json') == 'cart or order'
assert jl.decide('https://jlccnc.com/api/overseas3dpOrderPlatform/cartOrder/checkoutCart', 'POST', 'application/json') == 'cart or order'
assert jl.decide('https://overseas-plate-metal.oss-eu-central-1.aliyuncs.com/x.step', 'PUT', 'application/octet-stream') is None
assert jl.decide('https://passport.jlcpcb.com/login?x=1') == 'sign-in' and jl.decide('https://overseas-datasink.jlcpcb.com/datacollect/dataAccess/logs', 'POST') == 'tracker or chat'
jdry = Browser(prof, dry_run=True, deny=JL.JLCCNC.DENY, dry_allow=JL.JLCCNC.DRY_ALLOW, post_hosts=JL.JLCCNC.POST_HOSTS)
assert jdry.decide('https://jlccnc.com/api/overseas3dpOrderPlatform/plateMetal/fileOffer/quote', 'POST', 'application/json') is None          # (the site's own demo part)
assert jdry.decide('https://jlccnc.com/api/overseas3dpOrderPlatform/file/uploadFile', 'POST', 'multipart/form-data').startswith('dry run: no upload')
assert jdry.decide('https://jlccnc.com/api/overseas3dpOrderPlatform/file/getUploadFileUrl', 'POST', 'application/json').startswith('dry run: no upload')
off = Browser(prof, offline=True)
assert off.decide('https://www.pcbway.com/') == 'offline: only this Mac answers' and off.decide(BASE + 'pcbway_form.html') is None

lap('guard')
# ---------------------------------------------------------------- 3. the upload step refuses to run in a dry run (before anything: no browser even started)
try: Browser(prof, dry_run=True).set_files('document.querySelector("input")', [bracket['path']]); raise AssertionError('a dry run uploaded')
except DryRunRefused as e: assert e.state == Q.DRY_RUN and 'bracket.step' in str(e) and 'never uploads' in str(e), e

lap('upload refused in a dry run')
# a dry run of each mock form: every selector found, the upload refused, no file reaches the shop although the page's own script tries to upload one
t0 = time.time()
r = PW.PCBWay(offline=True, urls=dict(sheet=BASE + 'pcbway_form.html?type=3&variant=autoupload')).dry_run('sheet', str(tmp / 'dry'))
assert r['state'] == 'ok' and not r['missing'] and r['upload_refused'] and not r['uploads_sent'], r
assert any(x['why'].startswith('dry run: no upload') and x['url'].endswith('/common/upfile/') for x in r['blocked_requests']), r['blocked_requests']
assert any(x['why'] == 'dry run: no POST' and '/Quote/GetDeliveryDays/' in x['url'] for x in r['blocked_requests'])
assert not uploaded(t0) and not posts('/common/upfile/', t0) and not posts('/Quote/GetDeliveryDays/', t0), posts(since=t0)
assert {'drawing window: tolerance', 'finish window: zinc plating (mild steel 1018)'} <= set(r['extra_checked'])
assert (tmp / 'dry' / 'pcbway_sheet.png').is_file() and (tmp / 'dry' / 'pcbway_sheet.html').is_file()
t0 = time.time()
r = JL.JLCCNC(offline=True).dry_run('sheet', str(tmp / 'dry'))
assert r['state'] == 'ok' and not r['missing'] and r['upload_refused'] and not r['uploads_sent'], r
assert r['demo']['price'] == '$2.00' and r['demo_window']['price'] == '$2.00' and r['country']['germany'], r          # (the fixture shop's figure for its demo part)
assert not uploaded(t0), posts(since=t0)

lap('mock dry runs')
# the saved live forms of 9 Dec (dry runs; scripts removed): the selectors the drivers need are on them. (12 Dec) They are copies of the
# shops' own pages, so the public repository leaves them out: without the folder this part is skipped and says so.
LIVE_FORMS = ((PW.PCBWay, 'sheet', 'pcbway_sheet.html'), (PW.PCBWay, 'cnc', 'pcbway_cnc.html'), (PW.PCBWay, 'print', 'pcbway_print.html'),
              (JL.JLCCNC, 'sheet', 'jlccnc_sheet.html'), (JL.JLCCNC, 'cnc', 'jlccnc_cnc.html'))
if (FIX / 'live').is_dir():
    for drv, proc, name in LIVE_FORMS:
        with Browser(str(tmp / 'profiles' / 'live'), dry_run=True, offline=True) as b:
            assert b.goto(BASE + 'live/' + name, 60), name
            miss = drv(offline=True).missing(b, proc)
            assert not miss, (name, miss)
    lap('saved live forms')
else: print('saved live forms: skipped (fixtures/quote_drivers/live is not in this copy)', flush=True)
# ---------------------------------------------------------------- 4. a whole approved PCBWay item, through the approvals executor
AGENT = '0a1b2c3d'          # (a made-up agent id)
t0 = time.time()
it = A.create(dict(kind='quote_upload', service='pcbway', files=[bracket['path'], bracket_pdf['path'], plate['path'], panel['path']], fields=F,
                   parts=['bracket', 'plate', 'panel'], revision='8ae9fa21a93cfad4', why='the check: a whole sheet-metal item'), dict(agent=AGENT))
assert it['state'] == 'pending'
A.approve(it['id'], 'folding-board', 'the check')
it = A.wait(it['id'], 600)
assert it['state'] == 'done', it.get('error')
res = it['result']; L = res['lines']
want = {('bracket', 1): 22.44, ('bracket', 10): 134.64, ('plate', 1): 20.04, ('plate', 10): 120.24}
assert {(l['part'], l['qty']): l['amount'] for l in L} == want, [(l['part'], l['qty'], l['amount']) for l in L]
assert all(l['currency'] == 'USD' and l['material'] == 'Aluminum 6061-T6' and l['lead_time'] == '3-5 Business Days' for l in L), L
assert next(l for l in L if l['part'] == 'bracket' and l['qty'] == 10)['sets'] == 10 and abs(next(l for l in L if l['part'] == 'plate' and l['qty'] == 10)['unit'] - 12.024) < 1e-6
assert res['total'] == round(22.44 + 20.04, 2) and res['totals_by_sets'] == {'1': 42.48, '10': 254.88}, res['totals_by_sets']
assert [(u['part'], u['state']) for u in res['unpriced']] == [('panel', 'manual quote only')] and 'RFQ' in res['unpriced'][0]['why'], res['unpriced']
assert 'pre-quotation' in res['status'] and 'not priced: panel (manual quote only)' in res['status'] and res['reference'] == ''
rb = res['readback']
assert rb['bracket']['tolerance'] == '0.2' and rb['bracket']['tolerance_type'] == 'Yes' and rb['bracket']['threads'] == 'Yes' and rb['bracket']['drawing'] == 'bracket.pdf', rb['bracket']
assert rb['bracket']['thickness'] == '8.0' and rb['plate']['inserts'] == 'Yes' and rb['plate']['threads'] == 'No' and rb['bracket']['note_chars'] == len(F['remark']), rb
nip = next(l for l in L if l['part'] == 'plate')['not_in_price']
assert any('only with a drawing PDF' in n for n in nip) and any('Inserts set to Yes' in n for n in nip), nip
s1 = res['shipping']['set1']
assert s1['applied_country'] == 'DE' and not s1['error'] and s1['side_panel']['country'] == 'GERMANY', s1
assert {o['carrier']: o['price'] for o in s1['options'] if o['available']} == {'DHL': 30.58, 'FedEx-IP': 22.9}, s1['options']          # (2 pieces: the DXF's row left out)
assert s1['cheapest']['carrier'] == 'FedEx-IP' and any(not o['available'] and "isn't available" in o['note'] for o in s1['options'])
assert res['shipping']['set10']['cheapest']['price'] == round(22.10 + 0.4 * 20, 2) and 'ships 2026/12/14' in res['lead_time'], (res['shipping']['set10'], res['lead_time'])
out = Path(W.DATA) / 'approvals' / 'results' / it['id']
assert res['files'][0] == 'quote.json' and {'pcbway_set1.html', 'pcbway_set1.png', 'pcbway_set10.html', 'pcbway_set10.png'} <= set(res['files']), res['files']
assert all((out / n).is_file() and (out / n).stat().st_size > 1000 for n in res['files'])
assert (out / 'pcbway_set1.png').read_bytes()[:8] == b'\x89PNG\r\n\x1a\n' and 'GERMANY' in (out / 'pcbway_set1.html').read_text()
q = json.loads((out / 'quote.json').read_text())
assert q['signed_in'] is False and q['submitted'] is False and q['ordered'] is False and len(q['uploads']) == 4, q['uploads']          # (bracket's STEP and its drawing, plate's STEP, panel's DXF)
assert uploaded(t0) == ['bracket.pdf', 'bracket.step', 'panel.dxf', 'plate.step'], uploaded(t0)          # (the item's files, nothing else; the drawing once, into its window)
assert not [r for r in posts(since=t0) if 'Cart' in r['path'] or 'Order/Add' in r['path']]
reg = list(csv.DictReader((tmp / 'registers' / 'folding-board' / '8ae9fa21a93cfad4.csv').open()))
assert sorted((r['part'], r['qty'], r['line_USD'], r['sets']) for r in reg) == sorted([('bracket', '1', '22.44', '1'), ('bracket', '10', '134.64', '10'), ('plate', '1', '20.04', '1'), ('plate', '10', '120.24', '10')]), reg
b1 = next(r for r in reg if r['part'] == 'bracket' and r['qty'] == '1')
assert b1['service'] == 'pcbway' and b1['ship_to'] == 'DE' and b1['unit'] == '22.44' and b1['lead_time'] == '3-5 Business Days' and 'pre-quotation' in b1['status'], b1
assert b1['file_sha256'] == bracket['sha256'] and b1['drawing_sha256'] == bracket_pdf['sha256'] and b1['evidence'].split() == ['approvals/results/%s/pcbway_set1.html' % it['id'], 'approvals/results/%s/pcbway_set1.png' % it['id']], b1
assert W.job_load('quote_' + it['id'][3:])['state'] == 'done' and W.job_load('quote_' + it['id'][3:])['tags']['service'] == 'pcbway'

lap('PCBWay item')
# ---------------------------------------------------------------- 5. a whole approved JLCCNC item
cover, clip, bezel, manual = ff('cover.step', STEP % ('cover', 3)), ff('clip.step', STEP % ('clip', 4)), ff('bezel.step', STEP % ('bezel', 5)), ff('manual_part.step', STEP % ('manual', 6))
JF = {'material': 'Aluminum 5052', 'material.clip': 'Galvanized steel', 'material.bezel': 'Aluminium 5052-H32', 'qty.cover': 2, 'threads.clip': 2,
      'finish.clip': 'Powder Coating', 'remark.clip': 'Please confirm the bend radius.', 'bent.clip': True, 'process': 'sheet metal', 'ship_to': 'Germany', 'currency': 'USD'}
t0 = time.time()
jt = A.create(dict(kind='quote_upload', service='jlccnc', files=[cover['path'], clip['path'], bezel['path'], manual['path']], fields=JF,
                   parts=['cover', 'clip', 'bezel', 'manual_part'], revision='8ae9fa21a93cfad4', why='the check: a JLCCNC item'), dict(agent=AGENT))
A.approve(jt['id'], 'folding-board', 'the check')
jt = A.wait(jt['id'], 600)
assert jt['state'] == 'done', jt.get('error')
res = jt['result']; L = res['lines']
want = {('cover', 2): 4.0, ('cover', 20): 22.0, ('clip', 1): 5.5, ('clip', 10): 30.25}
assert {(l['part'], l['qty']): l['amount'] for l in L} == want, [(l['part'], l['qty'], l['amount']) for l in L]
assert next(l for l in L if l['part'] == 'clip')['material'] == 'Galvanized Steel Sheet' and next(l for l in L if l['part'] == 'clip')['finish'] == 'Powder Coating'
assert any('not in the price' in n for n in next(l for l in L if l['part'] == 'clip')['not_in_price'])
un = {u['part']: u for u in res['unpriced']}
assert un['bezel']['state'] == 'not offered' and 'states no H32 temper' in un['bezel']['why'] and '>90' in un['bezel']['why'], un['bezel']
assert un['manual_part']['state'] == 'manual quote only' and 'Manual Quote' in un['manual_part']['why'] and 'needs an account' in un['manual_part']['why'], un['manual_part']
s1 = res['shipping']['set1']
assert s1['to'] == 'Germany' and not s1['error'] and s1['cheapest']['carrier'] == 'UPS Express Saver(DDP)' and s1['cheapest']['price'] == round(25.51 + 0.3 * 3, 2), s1
assert not any(o['available'] for o in s1['options'] if o['carrier'] in ('My DHL Account', 'Sea Shipment')) and s1['charges']['build_time'] in ('2 days', 'Standard: 2 days'), s1
assert res['total'] == 9.5 and 'instant price' in res['status'] and {'jlccnc_set1.png', 'jlccnc_set10.png'} <= set(res['files']), (res['total'], res['files'])
assert uploaded(t0) == ['bezel.step', 'clip.step', 'cover.step', 'manual_part.step'], uploaded(t0)
assert not posts('/api/overseas3dpOrderPlatform/plateMetal/fileOffer/addShopCart', t0)
sent = [r['json']['goodsList'][0] for r in posts('/api/overseas3dpOrderPlatform/plateMetal/fileOffer/quote', t0) if r['json'].get('goodsList')]
assert any(g['name'] == 'clip.step' and g['type'] == 'Galvanized Steel Sheet' and g['finish'] == 'Powder Coating' for g in sent)

lap('JLCCNC item')
# ---------------------------------------------------------------- 6. the clear failure states (each keeps its evidence)
def fail(drv, url, files, fields, parts, state, text):
    out = tmp / ('fail_' + state.replace(' ', '_') + '_' + str(len(os.listdir(tmp))))
    out.mkdir()
    t1 = time.time()
    try: drv(offline=True, urls=dict(sheet=url)).run(item(fields, files, parts), str(out), files); raise AssertionError('no stop: ' + state)
    except Stop as e:
        assert e.state == state and str(e).startswith(state + ': ') and text in str(e), (state, str(e))
        assert e.result and 'quote.json' in e.result['files'] and (out / 'quote.json').is_file(), e.result
        return e, out, uploaded(t1)


e, out, up = fail(PW.PCBWay, BASE + 'pcbway_form.html?type=3&variant=login', [plate], {'material': 'Aluminium 6061-T6'}, ['plate'], 'needs an account', 'asks to sign in')
assert not up and (out / 'pcbway_stopped.png').is_file()
e, out, up = fail(PW.PCBWay, BASE + 'pcbway_form.html?type=3&variant=changed', [plate], {}, ['plate'], 'form changed', 'field quantity missing')
assert not up and str(e).startswith('form changed: field quantity missing')
e, out, up = fail(PW.PCBWay, BASE + 'pcbway_form.html?type=3&variant=captcha', [plate], {}, ['plate'], 'blocked', 'captcha')
assert not up
e, out, up = fail(PW.PCBWay, BASE + 'pcbway_form.html?type=3&variant=rfq', [plate, bracket], {'material': 'Aluminium 6061-T6'}, ['plate', 'bracket'], 'manual quote only', 'RFQ')
assert up == ['bracket.step', 'plate.step'] and 'plate:' in str(e) and 'bracket:' in str(e)
e, out, up = fail(JL.JLCCNC, BASE + 'jlccnc_form.html?variant=login', [cover], {}, ['cover'], 'needs an account', 'sign in')
assert not up
e, out, up = fail(JL.JLCCNC, BASE + 'jlccnc_form.html?variant=changed', [cover], {}, ['cover'], 'form changed', 'field upload missing')
e, out, up = fail(JL.JLCCNC, BASE + 'jlccnc_form.html', [cover], {'material': 'Aluminium 6061-T6'}, ['cover'], 'not offered', '6061')
class Broken(PW.PCBWay):          # (a fault of the driver itself: reported as such, the page kept)
    def quote(self, b, parts, ctx):
        b.goto(ctx['url'], 30); raise KeyError('qty-price')


e, out, up = fail(Broken, BASE + 'pcbway_form.html?type=3', [plate], {}, ['plate'], 'driver error', "KeyError: 'qty-price'")
assert not up and (out / 'pcbway_stopped.html').is_file() and (out / 'pcbway_stopped.png').is_file()
try: JL.JLCCNC(offline=True).url('print'); raise AssertionError('JLCCNC printing')
except Stop as e: assert e.state == 'not offered' and '3D printing' in str(e)

lap('failure states')
# the approvals queue keeps a failed run's evidence for the dashboard
ft = A.create(dict(kind='quote_upload', service='pcbway', files=[plate['path']], fields={'material': 'Aluminium 6061-T6'}, parts=['plate'], revision='3'), dict(agent=AGENT))
os.environ['BOARD_QUOTE_URL_PCBWAY_SHEET'] = BASE + 'pcbway_form.html?type=3&variant=login'
A.approve(ft['id'], 'folding-board', 'the check')
ft = A.wait(ft['id'], 300)
assert ft['state'] == 'failed' and ft['error'].startswith('needs an account:') and 'pcbway_stopped.png' in ft['result']['files'], ft
assert 'Evidence:' in A.message_text(ft)
srv.shutdown(); shutil.rmtree(tmp, ignore_errors=True)
print('quote drivers: fields, guard (dry run: no upload, no PUT, no file body, no POST off its list; cart, order, payment, sign-in, trackers; own hosts), '
      'upload refused in a dry run, mock dry runs (page\'s own upload failed), saved live forms, PCBWay item (drawing window, ±0.2, threads, inserts, 1 and 10 sets, '
      'DXF -> manual quote only, shipping to Germany, evidence, register, job), JLCCNC item (Ship to, Edit Specifications, H32 refused, Manual Quote, shipping), '
      'needs an account, form changed: field X missing, blocked, manual quote only, not offered, failed evidence kept')
