"""The approvals queue (9 Dec): agents queue outward actions and owner decisions; only the owner's click answers them; an approved item runs as a
registered job through its service's driver (here the MOCK: no network, a guard refuses every connection) and tells the agent that asked.

Covers: create (CLI and HTTP) and what it refuses, approve, decline, approve all (only the ids shown, never a decision), the owner-only rule (no token,
no same-origin browser request, no CLI command: refused), the setting (persisted; a new quote approves itself and runs at once; personal fields and
browser forms still wait), the decision's local effect (joint_approved.json in a scratch repository), the executor with the mock (job tags and parent,
the saved quote file, the project's quote register, the inbox message and its delivery by hook.py), the network guard, a dead executor, and a project's
own routes. Everything runs on scratch data: nothing reaches the real dashboard, the repository's register or any shop."""
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import tempfile
import threading
import time

WORK = Path(__file__).resolve().parents[1] / 'work'
tmp = Path(tempfile.mkdtemp(prefix='approvals-check-'))
(tmp / 'repo' / 'v10' / 'study').mkdir(parents=True)
(tmp / 'repo' / 'v10' / 'study' / 'joint_approved.json').write_text('{}\n')
(tmp / 'drivers').mkdir()
os.environ.update(BOARD_WORK_DATA=str(tmp / 'data'), BOARD_WORK_EVENTS=str(tmp / 'events.jsonl'), BOARD_QUOTE_REGISTERS=str(tmp / 'registers'),
                  BOARD_DECISION_ROOT=str(tmp / 'repo'), BOARD_JOB_DIRECTORY=str(tmp / 'data' / 'jobs'), CLAUDE_CODE_SESSION_ID='5e55100000000000000000000000000000000000',
                  PYTHONPATH=str(tmp / 'drivers'), BOARD_QUOTE_DRIVERS='nettest', BOARD_QUOTE_OFFLINE='1')          # (9 Dec: the live PCBWay and JLCCNC drivers never run here)
os.environ.pop('BOARD_JOB', None)
sys.path.insert(0, str(WORK)); sys.path.insert(0, str(tmp / 'drivers'))
import common as W  # noqa: E402
import approvals as A  # noqa: E402

# a driver that says it needs no network and tries to connect anyway (to a local listener of this test: even without the guard nothing leaves this Mac)
listener = socket.socket(); listener.bind(('127.0.0.1', 0)); listener.listen(1); port_l = listener.getsockname()[1]
(tmp / 'drivers' / 'quote_driver_nettest.py').write_text(
    'import socket\nclass D:\n    network = False\n    def run(self, it, out, files):\n        socket.create_connection(("127.0.0.1", %d), 2)\n        return dict(lines=[], status="connected")\nDRIVER = D()\n' % port_l)

step = tmp / 'carriage_rib.step'; step.write_text('ISO-10303-21;\nDATA;\n#1=CARTESIAN_POINT((0.,0.,0.));\nENDSEC;\nEND-ISO-10303-21;\n')
pdf = tmp / 'carriage_rib.pdf'; pdf.write_bytes(b'%PDF-1.4 drawing\n')
leg = tmp / 'fork_leg_left.step'; leg.write_text('ISO-10303-21;\nDATA;\n#1=CARTESIAN_POINT((1.,2.,3.));\nENDSEC;\nEND-ISO-10303-21;\n')
AGENT = 'a1234567abcdef0123'
W.job_create('Pricing agent', kind='agent', id='agent_test_pricing', agent=AGENT, owner_pid=os.getpid(), state='running')


def add(*args):
    """approvals.py add as an agent runs it (its own process), -> the new record"""
    out = subprocess.run([sys.executable, str(WORK / 'approvals.py'), 'add', '--json', '--sid', AGENT[:8], *args], capture_output=True, text=True, env=os.environ, timeout=60)
    assert out.returncode == 0, out.stderr
    return json.loads(out.stdout)


def refused(*args):
    out = subprocess.run([sys.executable, str(WORK / 'approvals.py'), *args], capture_output=True, text=True, env=os.environ, timeout=60)
    assert out.returncode != 0, out.stdout
    return out.stderr


QUOTE = ['--service', 'mock', '--parts', 'carriage_rib,fork_leg_left', '--file', str(step), '--file', str(pdf), '--file', str(leg),
         '--field', 'material=Aluminum 6061-T6', '--field', 'thickness_mm=8', '--field', 'qty=10', '--field', 'process=Sheet metal',
         '--why', 'delivered price for the order list', '--revision', '8ae9fa21a93cfad4']

# 1. create: frozen files (sha256, size), fields, why, the requester (its agent job found by its id), pending; nothing ran
q1 = add(*QUOTE)
assert q1['state'] == 'pending' and q1['kind'] == 'quote_upload' and q1['service'] == 'mock' and q1['project'] == 'folding-board', q1
assert [f['name'] for f in q1['sends']['files']] == ['carriage_rib.step', 'carriage_rib.pdf', 'fork_leg_left.step']
import hashlib  # noqa: E402
assert q1['sends']['files'][0]['sha256'] == hashlib.sha256(step.read_bytes()).hexdigest() and q1['sends']['files'][0]['size'] == step.stat().st_size
assert q1['sends']['fields'] == {'material': 'Aluminum 6061-T6', 'thickness_mm': 8, 'qty': 10, 'process': 'Sheet metal'}, q1['sends']['fields']
assert q1['why']['parts'] == ['carriage_rib', 'fork_leg_left'] and q1['requested_by']['agent'] == AGENT[:8] and q1['requested_by']['job'] == 'agent_test_pricing', q1
assert not q1['job'] and not (tmp / 'data' / 'jobs' / ('quote_' + q1['id'][3:] + '.json')).exists()
step.write_text(step.read_text() + '/* edited after queueing */\n')          # (what leaves is the frozen copy the owner saw)

# what create refuses: an order or payment field on a quote, a file a shop does not take, a hidden file, an effect outside v10/ or inside v10/work
assert 'never carries order or payment data' in refused('add', '--service', 'mock', '--file', str(leg), '--field', 'card_number=4111111111111111')
secret = tmp / 'id_rsa'; secret.write_text('KEY')
assert 'not a file a shop takes' in refused('add', '--service', 'mock', '--file', str(secret))
hid = tmp / '.hidden'; hid.mkdir(); (hid / 'x.step').write_text('x')
assert 'hidden' in refused('add', '--service', 'mock', '--file', str(hid / 'x.step'))
assert 'effect file' in refused('decide', '--title', 'x', '--set-json', 'v10/work/data/approvals/settings.json:autoQuotes=true')
assert 'effect file' in refused('decide', '--title', 'x', '--set-json', '../outside.json:k=v')
assert 'invalid choice' in refused('approve', q1['id'])          # (the command has no approve: only the owner's click)

# the dashboard, served from this checkout on scratch data
import serve  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402
srv = ThreadingHTTPServer(('127.0.0.1', 0), serve.Handler); srv.daemon_threads = True; srv.lan = False
threading.Thread(target=srv.serve_forever, daemon=True).start(); PORT = srv.server_address[1]


def call(method, path, body=None, owner=True, token=True, extra=None):
    c = http.client.HTTPConnection('127.0.0.1', PORT, timeout=30)
    h = {'Host': '127.0.0.1:%d' % PORT}
    if body is not None: h['Content-Type'] = 'application/json'
    if token: h['X-Board-Token'] = serve.TOKEN
    if owner: h.update({'Origin': 'http://127.0.0.1:%d' % PORT, 'Sec-Fetch-Site': 'same-origin'})
    h.update(extra or {})
    c.request(method, path, json.dumps(body).encode() if body is not None else None, h)
    r = c.getresponse(); data = r.read(); c.close()
    try: return r.status, json.loads(data)
    except ValueError: return r.status, data


st, s = call('GET', '/api/approvals')
assert st == 200 and [x['id'] for x in s['items']] == [q1['id']] and s['counts']['pending'] == 1 and s['settings']['autoQuotes'] is False, s
assert s['services']['mock']['driver'] and not s['services']['pcbway']['driver']
st, s = call('GET', '/api/state')
assert st == 200 and s['approvals']['items'][0]['id'] == q1['id']

# 2. only the owner's click answers: no token, or a script's request (no same-origin browser headers): refused; the item stays pending
assert call('POST', '/api/approvals/%s/approve' % q1['id'], {}, token=False)[0] == 403
assert call('POST', '/api/approvals/%s/approve' % q1['id'], {}, owner=False)[0] == 403
assert call('POST', '/api/approvals/%s/approve' % q1['id'], {}, extra={'Sec-Fetch-Site': 'cross-site'})[0] == 403
assert call('POST', '/api/approvals/settings', {'autoQuotes': True}, owner=False)[0] == 403
assert A.load(q1['id'])['state'] == 'pending' and A.settings()['autoQuotes'] is False

# 3. APPROVE: the executor runs it as a registered job through the mock (no network), keeps the quote, fills the register, tells the agent
old = tmp / 'registers' / 'folding-board' / '8ae9fa21a93cfad4.mock.csv'; old.parent.mkdir(parents=True)          # (a register of the older layout: its rows stay)
old.write_text('revision,process,part,kit,rear,qty,line_USD,status,material,thickness_mm,finish,file,file_sha256,drawing_sha256,basket\n'
               '8ae9fa21a93cfad4,Sheet metal,hinge_leaf,Both,Both,1,12.45,Automatic prequotation,Aluminum 6061-T6,10.0,Standard,hinge_leaf.step,ab,cd,sheet0\n')
st, s = call('POST', '/api/approvals/%s/approve' % q1['id'], {})
assert st == 200 and next(x for x in s['items'] if x['id'] == q1['id'])['state'] in ('approved', 'running', 'done'), s
it = A.wait(q1['id'], 60)
assert it['state'] == 'done', it
r = it['result']
assert r['status'] == 'MOCK, not a price' and [l['part'] for l in r['lines']] == ['carriage_rib', 'fork_leg_left'] and r['currency'] == 'USD', r
assert abs(r['total'] - sum(l['amount'] for l in r['lines'])) < 1e-6 and all(l['qty'] == 10 for l in r['lines'])
assert it['decided']['by'] == 'owner' and it['decided']['device'] == 'this Mac' and it['auto'] is False
quote = json.loads((tmp / 'data' / 'approvals' / 'results' / q1['id'] / 'quote.json').read_text())
assert quote['approval'] == q1['id'] and quote['total'] == r['total']
job = W.job_load('quote_' + q1['id'][3:])
assert job['state'] == 'done' and job['parent'] == 'agent_test_pricing' and job['tags']['parts'] == ['carriage_rib', 'fork_leg_left'], job
assert job['tags']['approval'] == q1['id'] and job['tags']['kind'] == 'quote' and job['tags']['service'] == 'mock' and job['tags']['workspace'] == 'bom', job['tags']
import csv  # noqa: E402
reg = tmp / 'registers' / 'folding-board' / '8ae9fa21a93cfad4.mock.csv'
rows = list(csv.DictReader(reg.open()))
assert rows[0]['part'] == 'hinge_leaf' and rows[0]['line_USD'] == '12.45' and rows[0]['approval'] == '', rows[0]          # (the older row, kept, under the new columns)
rows = rows[1:]
assert [x['part'] for x in rows] == ['carriage_rib', 'fork_leg_left'] and rows[0]['approval'] == q1['id'] and rows[0]['status'] == 'MOCK, not a price', rows
assert rows[0]['drawing_sha256'] == q1['sends']['files'][1]['sha256'] and rows[0]['file_sha256'] == q1['sends']['files'][0]['sha256'] and rows[0]['line_USD'] == str(r['lines'][0]['amount'])
assert r['register'].endswith('8ae9fa21a93cfad4.mock.csv')
st, raw = call('GET', '/api/approvals/%s/file/quote.json' % q1['id'])
assert st == 200 and raw['approval'] == q1['id']
assert call('GET', '/api/approvals/%s/file/run.log' % q1['id'])[0] == 404          # (only the result files it lists)
msgs = [json.loads(x) for x in Path(W.INBOX).read_text().splitlines()]
m = next(x for x in msgs if x.get('approval') == q1['id'])
assert m['to']['sid'] == AGENT[:8] and m['src'] == 'approvals' and 'is DONE' in m['text'] and 'USD' in m['text'] and 'not a price' in m['text'], m
# the agent is told after its next tool step (hook.py PostToolUse): no polling, nothing to wait on
hook = subprocess.run([sys.executable, str(WORK / 'hook.py')], input=json.dumps(dict(hook_event_name='PostToolUse', tool_name='Read', agent_id=AGENT, session_id='s-test',
                      tool_input=dict(file_path='/tmp/x'))), capture_output=True, text=True, env=os.environ, timeout=60)
told = json.loads(hook.stdout)['hookSpecificOutput']['additionalContext']
assert told.startswith('From the approvals queue about carriage_rib, fork_leg_left:') and q1['id'] in told, told
evs = [json.loads(x) for x in Path(os.environ['BOARD_WORK_EVENTS']).read_text().splitlines()]
assert any(e.get('kind') == 'approval' and e.get('approval') == q1['id'] and e.get('state') == 'done' for e in evs)

# 4. DECLINE: nothing runs; the agent is told
q2 = add(*QUOTE[:-2])
assert q2['revision'] != '' and q2['state'] == 'pending'
st, s = call('POST', '/api/approvals/%s/decline' % q2['id'], {})
it = A.load(q2['id'])
assert st == 200 and it['state'] == 'declined' and not it.get('job') and it['decided']['by'] == 'owner', it
assert call('POST', '/api/approvals/%s/approve' % q2['id'], {})[0] == 400          # (answered: it stays declined)
assert any(x.get('approval') == q2['id'] and 'DECLINED' in x['text'] for x in map(json.loads, Path(W.INBOX).read_text().splitlines()))

# 5. a DECISION: its local effect applies on approve only, at once; APPROVE ALL never takes one
d1 = A.create(dict(kind='decision', title='Bond the four guide bushes (LOCTITE 660)', parts=['bush_1l', 'bush_1r', 'bush_2l', 'bush_2r'],
                   why='the only screws-only exception of V9', effect=dict(op='json_set', file='v10/study/joint_approved.json', key='bonded_bushes',
                                                                            value="{date}: the owner's OK, approved in the builder")), dict(agent=AGENT[:8]))
q3 = add(*QUOTE); q4 = add(*QUOTE)
seen = [d1['id'], q3['id'], q4['id']]
q5 = add(*QUOTE)          # (it arrives after the page showed the others: approve all leaves it)
st, s = call('POST', '/api/approvals/approve-all', {'ids': seen})
assert st == 200 and sorted(s['approved']) == sorted([q3['id'], q4['id']]), s
assert A.load(d1['id'])['state'] == 'pending' and A.load(q5['id'])['state'] == 'pending'
for i in (q3['id'], q4['id']): assert A.wait(i, 60)['state'] == 'done'
assert json.loads((tmp / 'repo' / 'v10' / 'study' / 'joint_approved.json').read_text()) == {}
st, s = call('POST', '/api/approvals/%s/approve' % d1['id'], {})
it = A.load(d1['id'])
import datetime  # noqa: E402
want = "%s: the owner's OK, approved in the builder" % datetime.date.today().isoformat()
assert st == 200 and it['state'] == 'done' and it['result']['value'] == want and it['result']['before'] is None, it
assert json.loads((tmp / 'repo' / 'v10' / 'study' / 'joint_approved.json').read_text()) == {'bonded_bushes': want}
assert any(x.get('approval') == d1['id'] and 'APPROVED' in x['text'] and 'bonded_bushes' in x['text'] for x in map(json.loads, Path(W.INBOX).read_text().splitlines()))

# 6. the SETTING (persisted): a new quote approves itself and runs at once; a personal field or a browser form still waits for the click
st, s = call('POST', '/api/approvals/settings', {'autoQuotes': True})
assert st == 200 and s['settings']['autoQuotes'] is True and json.loads((tmp / 'data' / 'approvals' / 'settings.json').read_text())['autoQuotes'] is True
assert A.load(q5['id'])['state'] == 'pending'          # (only new ones)
q6 = add(*QUOTE)
assert q6['state'] == 'approved' and q6['auto'] is True and q6['decided']['by'] == 'setting', q6
it = A.wait(q6['id'], 60)
assert it['state'] == 'done' and W.job_load('quote_' + q6['id'][3:])['state'] == 'done'
q7 = add(*QUOTE, '--field', 'contact_email=someone@example.com')
assert q7['state'] == 'pending' and q7['personal'] == ['contact_email'], q7
f1 = add('--kind', 'browser_submit', '--service', 'mock', '--field', 'material=6061', '--title', 'Mock form')
assert f1['state'] == 'pending'
st, s = call('POST', '/api/approvals/settings', {'autoQuotes': False})
assert st == 200 and A.settings()['autoQuotes'] is False and add(*QUOTE)['state'] == 'pending'

# 7. the network guard: a driver that says it needs none cannot connect (here to this test's own local listener)
n1 = A.create(dict(kind='quote_upload', service='nettest', url='https://example.invalid/quote', files=[str(leg)], parts=['fork_leg_left']), dict(agent=AGENT[:8]))
call('POST', '/api/approvals/%s/approve' % n1['id'], {})
it = A.wait(n1['id'], 60)
assert it['state'] == 'failed' and 'network blocked' in it['error'], it
listener.settimeout(0.2)
try: listener.accept(); raise AssertionError('the guarded driver reached the listener')
except socket.timeout: pass
# a service with no driver installed fails at once and says so: nothing was sent
p1 = A.create(dict(kind='quote_upload', service='pcbway', files=[str(leg)], parts=['fork_leg_left']), dict(agent=AGENT[:8]))
call('POST', '/api/approvals/%s/approve' % p1['id'], {})
it = A.wait(p1['id'], 60)
assert it['state'] == 'failed' and 'no driver for PCBWay' in it['error'] and 'nothing was sent' in it['error'], it

# 8. a running item whose executor is gone fails when the queue is read; its agent is told
g1 = add(*QUOTE)
with A.lock():
    rec = A.load(g1['id']); rec.update(state='running', runner=999999, decided=dict(by='owner', at=time.time())); A.save(rec)
st, s = call('GET', '/api/approvals')
assert A.load(g1['id'])['state'] == 'failed' and 'executor stopped' in A.load(g1['id'])['error']
# a broken record (by hand, an older format) is left out: the queue, /api/state and the routes stay up
(tmp / 'data' / 'approvals' / 'ap_20990101_000000_dead.json').write_text('{"id": "ap_20990101_000000_dead", "state": "pending", "kind": "quote_upload"}')
(tmp / 'data' / 'approvals' / 'ap_20990101_000000_beef.json').write_text('{not json')
st, s = call('GET', '/api/state')
assert st == 200 and all(x['id'] not in ('ap_20990101_000000_dead', 'ap_20990101_000000_beef') for x in s['approvals']['items']), s.get('approvals')
assert call('POST', '/api/approvals/ap_20990101_000000_dead/approve', {})[0] == 404

# 9. a project's own queue, behind its own routes and token
import projects as P  # noqa: E402
P.initialize()
with P.database() as db:
    pid = P.create(db, 'Fixture bracket', 'claude')
    db.commit()
pq = A.create(dict(kind='quote_upload', service='mock', project=pid, files=[str(leg)], parts=['bracket'], revision='3'), dict(agent=AGENT[:8]))
assert pq['revision'] == 'r3' and pq['project'] == pid
ptoken = __import__('project_http').scoped_token(serve.TOKEN, pid)
st, s = call('GET', '/p/%s/work/approvals' % pid)
assert st == 200 and [x['id'] for x in s['items']] == [pq['id']] and s['project'] == pid, s
st, s = call('GET', '/api/approvals')
assert pq['id'] not in [x['id'] for x in s['items']]          # (the board's queue shows the board's)
assert call('POST', '/api/approvals/%s/approve' % pq['id'], {})[0] == 404          # (not through the board's routes)
assert call('POST', '/p/%s/work/approvals/%s/approve' % (pid, pq['id']), {}, token=False, extra={'X-Project-Token': ptoken}, owner=False)[0] == 403
st, s = call('POST', '/p/%s/work/approvals/%s/approve' % (pid, pq['id']), {}, token=False, extra={'X-Project-Token': ptoken})
assert st == 200, s
it = A.wait(pq['id'], 60)
assert it['state'] == 'done' and (tmp / 'registers' / pid / 'r3.mock.csv').is_file()
assert W.job_load('quote_' + pq['id'][3:], str(tmp / 'data' / 'projects' / 'workspaces' / pid / 'work' / 'jobs'))['state'] == 'done'
st, s = call('GET', '/p/%s/work/state' % pid)
assert st == 200 and s['approvals']['items'][0]['id'] == pq['id']
# (10 Dec) the requester takes back its own pending item (a quote found wrong before the owner answered): never as the owner, always with
# a reason, only while pending; the record says who and why, and the queue lists it as ended
wq = A.create(dict(kind='quote_upload', service='mock', files=[str(leg)], parts=['fork_leg_left']), dict(agent=AGENT[:8]))
for by, why, words in (('owner', 'x', 'the owner declines'), ('coordinator', '', 'needs a reason')):
    try:
        A.withdraw(wq['id'], by, why)
        raise AssertionError('withdrew as %r with %r' % (by, why))
    except ValueError as e:
        assert words in str(e), e
out = subprocess.run([sys.executable, str(WORK / 'approvals.py'), 'withdraw', wq['id'], '--by', 'coordinator', '--why', 'superseded by a corrected quote'],
                     capture_output=True, text=True, env=os.environ, timeout=60)
assert out.returncode == 0 and 'WITHDRAWN' in out.stdout, out.stdout + out.stderr
w = A.load(wq['id'])
assert w['state'] == 'withdrawn' and w['withdrawn']['why'] == 'superseded by a corrected quote' and w['ended'] and w['history'][-1]['state'] == 'withdrawn', w
assert A.public(w)['withdrawn']['by'] == 'coordinator'
try:
    A.withdraw(wq['id'], 'coordinator', 'again')
    raise AssertionError('withdrew twice')
except ValueError as e:
    assert 'only a pending item' in str(e), e
st, s = call('GET', '/api/approvals')
assert st == 200 and next(x for x in s['items'] if x['id'] == wq['id'])['state'] == 'withdrawn', s
srv.shutdown(); listener.close()
print('approvals: create (frozen files, refusals), owner-only answers, approve -> mock job (tags, parent, quote file, register, inbox -> hook), decline, '
      'approve all (shown ids, no decision), decision effect, setting (auto, persisted; personal and forms wait), network guard, no driver, dead executor, project routes')
