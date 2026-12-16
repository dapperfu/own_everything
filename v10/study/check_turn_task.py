"""A project agent's turn as the audience sees it (12 Dec 2026, demo audit MF04 and MF22), without a model:
1 the turn is a task: titled by the request (attachment lines left out), on the Design tab, served by the project's agent (PAUSE holds it), working
  while it runs with what happens now, then done; an older turn registered without its tab stays no task of its own (as before);
2 a call the tools send back (here a calculation adding kg to mm) is no failed task: its record stays (failed, rejected) and the tasks skip it; a
  calculation that runs is a done task;
3 the live card shows the sent-back call muted in plain words ('Retrying a calculation'), the validator's reason as its tooltip, never as an error;
4 STOP (POST /p/<id>/chat/stop): a long turn ends between tool calls, the model's CLI it started is ended and no other child (a guide build
  it handed off keeps running), it is stopped (not failed); (15 Dec) STOP, from the chat, stops the whole project: the queued
  message is stopped too, unrun ("Not run: you stopped the project.");
5 (15 Dec) after a STOP nothing starts by itself: a READY question batch queues no follow-up (the hold); the owner's chat message clears the hold
  and queues; STOP with only a queued message stops it at once, and 409 "Nothing is running." when nothing runs or waits; a typed answer clears
  the hold and the follow-up turn is queued; a measurement answer clears it and its follow-up is queued (on a loopback server of this checkout;
  no agent starts: the generator is /usr/bin/false here).
Run it on its own (it makes its own scratch data folder) or with BOARD_WORK_DATA in a scratch folder."""
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))
scratch = tempfile.mkdtemp(prefix='turn-task-')
os.environ.setdefault('BOARD_WORK_DATA', scratch)
os.environ.setdefault('BOARD_WORK_EVENTS', os.path.join(scratch, 'events.jsonl'))
os.environ['BOARD_QUESTIONS_TIMER'] = 'off'
os.environ.update(BOARD_CONSOLE='off', BOARD_GENERATOR_PYTHON='/usr/bin/false')          # (5: the server's wake starts no agent)
import common as W  # noqa: E402
import projects as P  # noqa: E402
import project_chat as chat  # noqa: E402
import project_progress  # noqa: E402
import project_queue as Q  # noqa: E402
import project_turn  # noqa: E402

P.initialize()
with P.database() as db:
    pid = P.create(db, 'Phone stand', 'claude')
    mid, _ = Q.enqueue(db, pid, 'Design a phone stand for my desk, printed in PETG.\nAttachment [0123456789abcdef0123] desk.jpg (image/jpeg)\n'
                       'Original file: desk.jpg', 'fixture-turn-task-0001')
jobs = str(P.ROOT / 'workspaces' / pid / 'work' / 'jobs')
AGENT = [dict(sid='', actor='project', main=False, label='Project agent')]


def view():
    return {t['id']: t for t in W.task_view(W.job_list(directory=jobs), [])}


def calc(a_unit):
    return {'json': json.dumps(dict(revision=0, title='Stand mass', expression='a + b', outputUnit='kg',
                                    inputs=dict(a=dict(value=0.2, unit=a_unit, basis='Owner load brief'), b=dict(value=0.1, unit='kg', basis='Owner load brief'))))}


seen = {}


async def respond(pid_, mid_):
    turn = project_progress.Turn(pid_, mid_)
    turn.status('Reading the brief first. Then the concepts.')
    tools = {t.name: t for t in project_turn.instrument(chat.project_tools(pid_, mid_, 'claude'), pid_, mid_, turn)}
    seen['live'] = view()['job.chat-%d' % mid_]
    try:
        await tools['calculate'].handler(calc('mm'))
        raise AssertionError('adding kg to mm is sent back')
    except ValueError as exc:
        seen['refusal'] = str(exc)
    await tools['calculate'].handler(calc('kg'))
    with P.database() as db:
        rows = Q.history(db, pid_)
    seen['card'] = project_progress.attach(pid_, rows)[-1]['progress']
    seen['during'] = view()
    turn.end('done')
    return 'A 0.3 kg stand.'


Q.drain(pid, respond)
live = seen['live']
assert (live['title'], live['ws'], live['state'], live['by'], live['parts']) == ('Design a phone stand', 'design', 'working', AGENT, []), live
assert live['now'] == 'Reading the brief first.', live['now']
records = {j['id']: j for j in W.job_list(directory=jobs)}
calcs = [j for j in records.values() if j.get('parent') == 'chat-%d' % mid]
refused = [j for j in calcs if j.get('rejected')]
assert len(calcs) == 2 and len(refused) == 1 and refused[0]['state'] == 'failed' and 'matching dimensions' in refused[0]['result'], calcs
during = seen['during']
assert 'job.' + refused[0]['id'] not in during, 'a sent-back call is no task: %s' % during.get('job.' + refused[0]['id'])
done = [t for t in during.values() if t['id'] != 'job.chat-%d' % mid]
assert [(t['state'], t['ws'], t['by']) for t in done] == [('done', 'analysis', AGENT)], done
assert during['job.chat-%d' % mid]['state'] == 'working', during['job.chat-%d' % mid]
after = view()['job.chat-%d' % mid]
assert (after['state'], after['result'], after['title']) == ('done', 'Answered', 'Design a phone stand'), after
card = seen['card']['events']
retry = [e for e in card if e['kind'] == 'retry']
assert not [e for e in card if e['kind'] == 'error'], 'no error lines in the live card: %s' % card
assert len(retry) == 1 and retry[0]['text'] == 'Retrying a calculation' and 'matching dimensions' in retry[0]['detail'], retry
assert 'matching dimensions' in seen['refusal'], seen['refusal']
raw = [e for e in project_progress.events(pid, mid, 100) if e['kind'] == 'error']
assert len(raw) == 1 and raw[0]['tool'] == 'calculate', 'the turn record keeps what happened: %s' % raw
# an older turn, registered without its tab: no task of its own (its calls are tasks, served by the project's agent), as before
W.job_create('Claude conversation', kind='agent', id='chat-999', directory=jobs, owner_pid=None)
W.job_create('Rebuild component', kind='script', tags=dict(workspace='design', parts=['plate']), parent='chat-999', owner_pid=None, directory=jobs)
V = view()
assert 'job.chat-999' not in V and [t['by'] for t in V.values() if t['parts'] == ['plate']] == [AGENT], V
# 4 STOP (POST chat/stop: project_queue.stop): a long turn ends at its next safe point (never inside a tool call), the model's CLI it started is
# ended and nothing else (a guide build the turn handed off finishes), the turn is stopped (not failed: its message, its record, its task done
# 'Stopped by you'); (15 Dec) the queued message is stopped with it, unrun
import shutil  # noqa: E402
import subprocess  # noqa: E402
import threading  # noqa: E402
import time  # noqa: E402
with P.database() as db:
    long_mid, _ = Q.enqueue(db, pid, 'Keep refining the stand until I stop you.', 'fixture-turn-task-0002')
    next_mid, _ = Q.enqueue(db, pid, 'Then check the stand.', 'fixture-turn-task-0003')
trace = dict(inside=None, kids=[])
cli = Path(scratch) / 'bin' / 'claude'          # (the model's CLI: an executable named claude, here a sleep)
cli.parent.mkdir(parents=True, exist_ok=True)
cli.symlink_to(shutil.which('sleep'))


async def looping(pid_, mid_):
    turn = project_progress.Turn(pid_, mid_)
    if mid_ == next_mid:
        turn.end('done')
        return 'Checked.'
    trace['kids'].append(subprocess.Popen([str(cli), '600']))          # (the model's CLI: the turn never ends it itself)
    trace['kids'].append(subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(600)']))          # (a guide build the turn handed off)
    try:
        for i in range(600):
            trace['inside'] = True
            time.sleep(0.3)          # (a tool call: it blocks the thread, as the real tools do)
            trace['inside'] = False
            await asyncio.sleep(0.2)
    except BaseException as exc:
        trace['ended'] = (type(exc).__name__, trace['inside'])
        turn.end('stopped' if isinstance(exc, asyncio.CancelledError) else 'error')
        raise


def press_stop():
    time.sleep(1.5)
    with P.database() as db:
        trace['stopped'] = Q.stop(db, pid)


threading.Thread(target=press_stop).start()
t0 = time.time()
try:
    Q.drain(pid, looping)
    took = time.time() - t0
    with P.database() as db:
        rows = {r['id']: dict(r) for r in db.execute('SELECT id,state,reply FROM project_message WHERE id IN (?,?)', (long_mid, next_mid))}
    assert trace['stopped'] == dict(running=long_mid, queued=[next_mid]) and trace['ended'] == ('CancelledError', False), trace
    assert rows[long_mid]['state'] == 'stopped' and rows[long_mid]['reply'] == 'Stopped by you. Nothing was saved in this turn.', rows
    assert rows[next_mid]['state'] == 'stopped' and rows[next_mid]['reply'] == 'Not run: you stopped the project.', 'the queued message is stopped, unrun: %s' % rows
    assert Q.held(pid), 'the project is held: nothing starts by itself'
    assert trace['kids'][0].poll() is not None, 'the stopped turn\'s model CLI is ended'
    assert trace['kids'][1].poll() is None, 'a child that is not the model\'s CLI (a guide build the turn handed off) keeps running'
    assert project_progress.summary(pid, long_mid)['state'] == 'stopped' and not Q.stop_path(pid).exists()
    V = view()
    assert (V['job.chat-%d' % long_mid]['state'], V['job.chat-%d' % long_mid]['result']) == ('done', 'Stopped by you'), V['job.chat-%d' % long_mid]
    assert took < 15, 'stopped within seconds: %.1f s' % took
    with P.database() as db:
        assert Q.stop(db, pid) is None, 'no turn runs or waits: nothing to stop'
finally:
    for kid in trace['kids']:
        if kid.poll() is None:
            kid.kill()
            kid.wait()

# 5 (15 Dec) the hold: after the owner's STOP no turn starts by itself (a READY question batch, its deadline timer, the server's resume: all through
# ensure_followup) until their own message or answer, which clears it (project_http 'chat', 'answer', the measurement answer). On a loopback server of
# this checkout, as the page posts; no agent starts (the generator is /usr/bin/false)
import http.client  # noqa: E402
from http.server import ThreadingHTTPServer  # noqa: E402
import project_questions as QQ  # noqa: E402
import serve  # noqa: E402

mac = ThreadingHTTPServer(('127.0.0.1', 0), serve.Handler)
mac.daemon_threads = True
mac.lan = False
threading.Thread(target=mac.serve_forever, daemon=True).start()
TOKEN = serve.project_http.scoped_token(serve.TOKEN, pid)


def call(path, body):
    c = http.client.HTTPConnection('127.0.0.1', mac.server_address[1], timeout=60)
    c.request('POST', '/p/%s/%s' % (pid, path), json.dumps(body).encode(), {'Content-Type': 'application/json', 'X-Project-Token': TOKEN})
    r = c.getresponse()
    data = r.read()
    c.close()
    return r.status, json.loads(data or b'{}')


def messages():
    with P.database() as db:
        return [dict(r) for r in db.execute('SELECT id,state,reply,nonce FROM project_message WHERE project=? ORDER BY id', (pid,))]


def answer_all(asked, post=None):
    for item in asked['items']:
        reply = {'yesno': dict(yes=True), 'location': dict(country='ES', region='ES-CT'), 'text': dict(text='Black PETG')}[item['kind']]
        if post:
            st, got = post('answer', dict(id=item['id'], revision=0, answer=reply))
            assert st == 200, (st, got)
        else:
            with P.database() as db:
                QQ.answer(db, pid, dict(id=item['id'], revision=0, answer=reply))


with P.database() as db:
    P.entry(db, pid, P.uid(), 'note', 'A phone stand for my desk.')
    batch_a = QQ.ask(db, pid, long_mid, [dict(kind='yesno', title='Landscape too?', instructions='Should it hold the phone sideways as well?')])
answer_all(batch_a)
before = messages()
assert QQ.ensure_followup(pid) is None and messages() == before, 'held: a READY batch queues no follow-up turn'
st, got = call('chat', dict(text='Make it 5 mm taller.', nonce='fixture-turn-task-0004', attachments=[]))
assert st == 202 and got['state'] == 'queued' and not Q.held(pid), 'a chat message clears the hold and queues: %s %s' % (st, got)
said = got['id']
st, got = call('chat/stop', {})
assert (st, got) == (202, dict(id=None, queued=[said], state='stopped')), 'a STOP with only a queued message stops it at once: %s %s' % (st, got)
assert [(m['state'], m['reply']) for m in messages() if m['id'] == said] == [('stopped', 'Not run: you stopped the project.')] and Q.held(pid)
assert call('chat/stop', {}) == (409, {'error': 'Nothing is running.'}), 'nothing runs or waits: 409'
with P.database() as db:
    batch_b = QQ.ask(db, pid, long_mid, [dict(kind='text', title='Which colour?', instructions='The filament colour you have.')])
answer_all(batch_b, call)
follow = [m for m in messages() if m['state'] == 'queued']
assert not Q.held(pid) and len(follow) == 1 and follow[0]['nonce'].startswith('followup-'), 'a typed answer clears the hold; the follow-up is queued: %s' % follow
with P.database() as db:
    stopped = Q.stop(db, pid)
    card = P.ask(db, pid, 'Desk lip thickness', 'Measure the desk top at its edge.', 'height')
assert stopped == dict(running=None, queued=[follow[0]['id']]) and Q.held(pid), stopped
st, got = call('answer', dict(id=card, revision=0, value=24, unit='mm'))
measured = [m for m in messages() if m['state'] == 'queued']
assert st == 200 and not Q.held(pid) and len(measured) == 1 and measured[0]['nonce'].startswith('answer-'), \
    'a measurement answer clears the hold; its follow-up is queued: %s %s %s' % (st, got, measured)
mac.shutdown()
print('turn task: the turn is a task (request title, Design tab, the project agent, now, done); a sent-back call is no failed task and shows '
      'as "Retrying a calculation" with its reason on hover; an untagged older turn is no task; STOP ends a long turn between tool calls '
      '(%.1f s), ends its model CLI only (a handed-off guide build keeps running), marks it stopped and its queued message stopped unrun; held, a '
      'READY batch queues nothing; the owner\'s chat message, typed answer and measurement answer each clear the hold and queue' % took)
