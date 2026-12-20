"""Typed questions with a deadline (9 Dec 2026): every kind and its validation, answers reaching a running turn, partial answers (SEND),
the deadline (fallbacks become ASSUMED, a follow-up turn starts), a late answer (a recheck turn), the timer, the settings, the
assumptions register, the destination signal and the queue state the page reads. No model call, no network, no worker process:
project_queue.wake is recorded, not run. Run with BOARD_WORK_DATA in a scratch folder (check_builder does)."""
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))
os.environ.setdefault('BOARD_WORK_DATA', tempfile.mkdtemp(prefix='typed-questions-'))
os.environ['BOARD_QUESTIONS_TIMER'] = 'off'
import projects as P  # noqa: E402
import project_queue  # noqa: E402
import project_questions as Q  # noqa: E402
import project_brief  # noqa: E402

woken = []
project_queue.wake = lambda pid: woken.append(pid)
P.initialize()


def raises(kind, fn, *a, text=''):
    try:
        fn(*a)
    except kind as exc:
        assert text.lower() in str(exc).lower(), (text, str(exc))
        return str(exc)
    raise AssertionError('expected %s%s' % (kind.__name__, ' ' + text if text else ''))


def turn(db, pid, text, state):
    mid, _ = project_queue.enqueue(db, pid, text, 'fixture-%s-%d' % (state, time.time_ns()))
    db.execute('UPDATE project_message SET state=? WHERE id=?', (state, mid))
    db.commit()
    return mid


with P.database() as db:
    pid = P.create(db, 'Bike lock holder')
    P.entry(db, pid, P.uid(), 'note', 'Hold my U-lock under the bike frame.')
    photo = P.uid()
    P.entry(db, pid, photo, 'media', 'frame.jpg', 'image/jpeg', 1000)
    db.commit()
    running = turn(db, pid, 'Design the holder', 'pending')
    items = [
        dict(kind='number', title='Lock shackle width', instructions='Measure across the inside of the U.', guide='width', unit='mm',
             assume=dict(value=98, unit='mm', source='https://www.abus.com/eng/u-lock', basis='ABUS Granit 460 datasheet')),
        dict(kind='choice', title='Which frame tube?', instructions='Where should it mount?', options=['Down tube', 'Seat tube', 'Top tube'],
             assume=dict(value='Down tube', basis='Most bikes have bottle bosses there')),
        dict(kind='yesno', title='Bottle bosses free?', instructions='Are the two bottle-cage screws on that tube unused?', assume=dict(value=True, basis='Usually free')),
        dict(kind='text', title='Lock brand and model', instructions='Read the label on the lock.'),
        dict(kind='photo', title='Photo of the tube', instructions='One photo of the tube with the lock beside it.', photo=photo),
        dict(kind='location'),
    ]
    # validation: each refusal names the field
    raises(ValueError, Q.ask, db, pid, running, [dict(kind='slider', title='x', instructions='y')], text='kind')
    raises(ValueError, Q.ask, db, pid, running, [dict(kind='choice', title='One option', instructions='y', options=['a'])], text='2 to 8')
    raises(ValueError, Q.ask, db, pid, running, [dict(kind='number', title='Gap', instructions='y', guide='width', unit='kg')], text='unit')
    raises(ValueError, Q.ask, db, pid, running, [dict(kind='choice', title='Pick', instructions='y', options=['a', 'b'], assume=dict(value='c', basis='x'))], text='one of the options')
    raises(ValueError, Q.ask, db, pid, running, [dict(kind='yesno', title='Ok?', instructions='y', assume=dict(value='yes', basis='x'))], text='true or false')
    raises(ValueError, Q.ask, db, pid, running, [dict(kind='text', title='t%d' % i, instructions='y') for i in range(6)], text='at most 5')
    raises(ValueError, Q.ask, db, pid, running, [dict(kind='location', assume=dict(value='XX', basis='x'))], text='country')
    raises(ValueError, Q.ask, db, pid, running, [dict(kind='text', title='Hi', instructions='y', assume=dict(value='x', source='http://insecure.example', basis='b'))], text='https')
    raises(ValueError, Q.ask, db, pid, running, [dict(kind='number', title='Gap', instructions='y', guide='width', points=[0.1, 0.1, 0.5, 0.5])], text='photo')
    raises(ValueError, Q.ask, db, pid, running, items, 1, text='deadlineMin')
    assert not db.execute('SELECT count(*) FROM ask_item').fetchone()[0], 'a refused batch saves nothing'
    asked = Q.ask(db, pid, running, items, 45, 'pick the clamp and the shop')
    db.commit()
    assert asked['minutes'] == 45 and len(asked['items']) == 6 and not asked['added'], asked
    kinds = {i['kind']: i['id'] for i in asked['items']}
    assert set(kinds) == set(Q.KINDS)
    raises(ValueError, Q.ask, db, pid, running, [dict(kind='text', title='Lock brand and model', instructions='again')], text='already asked')
    # the number item is a real measurement card (readings, calculations and the BOM keep working)
    card = db.execute('SELECT * FROM question WHERE id=?', (kinds['number'],)).fetchone()
    assert card and card['guide'] == 'width' and card['value'] is None
    state = Q.listing(db, pid)
    assert state['counts']['waiting'] == 6 and state['batches'][0]['state'] == 'open', state['counts']
    detail = P.detail(db, pid)['questions']
    assert {q['kind'] for q in detail} == set(Q.KINDS) and all(q['value'] is None for q in detail), 'the phone page and dialog list every open kind'
    assert next(p for p in P.projects(db) if p['id'] == pid)['pending'] == 6

    # answers: every kind, its validation and the stale-revision conflict
    raises(ValueError, Q.answer, db, pid, dict(id=kinds['choice'], revision=0, answer=dict(choice='Fork')), text='options')
    raises(P.Conflict, Q.answer, db, pid, dict(id=kinds['choice'], revision=3, answer=dict(choice='Seat tube')))
    Q.answer(db, pid, dict(id=kinds['choice'], revision=0, answer=dict(choice=1)))
    assert Q.item_row(db, pid, kinds['choice'])['answer'] and json.loads(Q.item_row(db, pid, kinds['choice'])['answer'])['choice'] == 'Seat tube'
    raises(ValueError, Q.answer, db, pid, dict(id=kinds['yesno'], revision=0, answer=dict(yes='no')), text='yes or no')
    Q.answer(db, pid, dict(id=kinds['yesno'], revision=0, answer=dict(yes=False)))
    Q.answer(db, pid, dict(id=kinds['text'], revision=0, answer=dict(text='Kryptonite Evolution Mini-7')))
    raises(ValueError, Q.answer, db, pid, dict(id=kinds['photo'], revision=0, answer=dict(entry='0' * 20)), text='upload')
    shot = P.uid()
    P.entry(db, pid, shot, 'media', 'tube.heic', 'image/heic', 2000)
    Q.answer(db, pid, dict(id=kinds['photo'], revision=0, answer=dict(entry=shot)))
    raises(ValueError, Q.answer, db, pid, dict(id=kinds['location'], revision=0, answer=dict(country='ES', region='FR-75')), text='region')
    raises(ValueError, Q.answer, db, pid, dict(id=kinds['location'], revision=0, answer=dict(country='ES', postcode='08001')), text='nothing else')
    Q.answer(db, pid, dict(id=kinds['location'], revision=0, answer=dict(country='ES', region='ES-CT')))
    db.commit()
    import manufacturers
    _, dest = manufacturers.location(db, pid)
    assert dest['country'] == 'ES' and dest['subdivision'] == 'ES-CT' and not dest['postcode'], 'the destination: country and region only'
    raises(ValueError, Q.answer, db, pid, dict(id=kinds['number'], revision=0, answer=dict(value=1)), text='value and unit')
    sources = project_brief.sources(db, pid)
    assert any(s['kind'] == 'answer' and s['text'] == 'Lock brand and model: Kryptonite Evolution Mini-7' for s in sources), 'an answer is an owner input'

# a running turn hears the answers after its next tool step (and only once); its pinned owner inputs move to the newest
before = None
with P.database() as db:
    before = db.execute('SELECT version FROM brief_turn WHERE message=?', (running,)).fetchone()[0]
news = Q.news(pid, running)
assert 'OWNER ANSWERS' in news and 'Which frame tube? = Seat tube' in news and 'Bottle bosses free? = no' in news and 'ES · ES-CT' in news, news
assert Q.news(pid, running) == '', 'told once'
with P.database() as db:
    after = db.execute('SELECT version FROM brief_turn WHERE message=?', (running,)).fetchone()[0]
    assert after > before, 'the running turn reads the new answers with its tools'
    # the measurement card answered last completes the batch: it is READY and the running turn hears that too
    P.answer(db, pid, dict(id=kinds['number'], revision=0, value=92, unit='mm'))
    db.commit()
    assert Q.after_number_answer(db, pid, kinds['number'])
    db.commit()
    assert db.execute('SELECT state FROM ask_batch WHERE id=?', (asked['batch'],)).fetchone()[0] == 'answered'
news = Q.news(pid, running)
assert 'Lock shackle width = 92 mm' in news and 'all answered' in news, news
with P.database() as db:
    db.execute("UPDATE project_message SET state='done' WHERE id=?", (running,))
    db.commit()
assert Q.ensure_followup(pid) is None, 'everything was told in the turn: no follow-up'

# partial answers: SEND continues with what is there; the unanswered take their fallbacks (ASSUMED) and stay answerable
with P.database() as db:
    second = turn(db, pid, 'Make it lighter', 'pending')
    batch2 = Q.ask(db, pid, second, [
        dict(kind='number', title='Frame tube diameter', instructions='Measure across the tube.', guide='diameter', assume=dict(value=35, unit='mm', basis='Typical aluminium down tube')),
        dict(kind='yesno', title='Ride in the rain?', instructions='Will it get wet?', assume=dict(value=True, basis='Commuter bike')),
        dict(kind='text', title='Weight limit', instructions='Any weight limit for the holder?')], why='size the clamp')
    db.execute("UPDATE project_message SET state='done' WHERE id=?", (second,))
    db.commit()
    ids2 = {i['kind']: i['id'] for i in batch2['items']}
    assert Q.settings(pid)['deadlineMin'] == 30 and 1790 < batch2['deadline'] - time.time() <= 1801, 'the default deadline: 30 min'
    Q.answer(db, pid, dict(id=ids2['yesno'], revision=0, answer=dict(yes=False)))
    db.commit()
assert Q.ensure_followup(pid) is None, 'a partial batch waits for SEND or its deadline'
with P.database() as db:
    Q.send_now(db, pid, batch2['batch'], 'owner')
    db.commit()
    assumed = {x['title']: x for x in Q.listing(db, pid)['assumptions']}
    assert assumed['Frame tube diameter']['assumed']['display'] == '35 mm' and assumed['Frame tube diameter']['assumed']['by'] == 'owner'
    assert 'Weight limit' not in assumed, 'no fallback: the next turn researches it'
woken.clear()
followup = Q.ensure_followup(pid)
assert followup and woken == [pid], 'SEND starts the next turn'
with P.database() as db:
    row = db.execute('SELECT text,state FROM project_message WHERE id=?', (followup,)).fetchone()
    assert row['state'] == 'queued' and 'Ride in the rain? = no' in row['text'] and 'sent' in row['text'], dict(row)
    assert Q.ensure_followup(pid) is None, 'one follow-up at a time'
    ctx = Q.turn_context(db, pid, followup)
    db.commit()
    assert 'Frame tube diameter = 35 mm' in ctx['news'] and 'Weight limit' in ctx['news'] and 'No answer and no fallback' in ctx['news'], ctx['news']
    assert ctx['destination'] == {'country': 'ES', 'subdivision': 'ES-CT'} and ctx['deadlineDefaultMin'] == 30
    # the agent records the researched value; it joins the register, answerable
    rec = Q.assume(db, pid, followup, [dict(id=ids2['text'], value='No limit: the lock is 1.6 kg', source='https://www.kryptonitelock.com/', basis='lock mass')])
    reg = Q.assume(db, pid, followup, [dict(kind='number', title='Lock mass', instructions='Weigh the lock.', guide='mass', value=1.6, unit='kg', basis='Maker listing')])
    raises(ValueError, Q.assume, db, pid, followup, [dict(id=ids2['yesno'], value=True, basis='x')], text='answered')
    raises(ValueError, Q.assume, db, pid, followup, [dict(id=ids2['text'], value='x')], text='source')
    db.execute("UPDATE project_message SET state='done' WHERE id=?", (followup,))
    db.commit()
    register = Q.listing(db, pid)['assumptions']
    assert {'Frame tube diameter', 'Weight limit', 'Lock mass'} <= {x['title'] for x in register}, register
assert Q.ensure_followup(pid) is None, 'told at the start of the follow-up: nothing new'

# a late answer to an ASSUMED value starts a recheck turn that names what it replaces
with P.database() as db:
    P.answer(db, pid, dict(id=ids2['number'], revision=0, value=38, unit='mm'))
    db.commit()
    Q.after_number_answer(db, pid, ids2['number'])
    db.commit()
recheck = Q.ensure_followup(pid)
assert recheck, 'a late answer: a recheck turn'
with P.database() as db:
    assert 'Frame tube diameter = 38 mm' in db.execute('SELECT text FROM project_message WHERE id=?', (recheck,)).fetchone()[0]
    ctx = Q.turn_context(db, pid, recheck)
    assert 'replaces ASSUMED 35 mm' in ctx['news'], ctx['news']
    assert 'Frame tube diameter' not in {x['title'] for x in Q.listing(db, pid)['assumptions']}, 'an answer leaves the register'
    db.execute("UPDATE project_message SET state='done' WHERE id=?", (recheck,))
    db.commit()

# the deadline: an open batch whose time passed expires on any read; fallbacks become ASSUMED; the follow-up turn continues the work
with P.database() as db:
    third = turn(db, pid, 'Add a strap', 'pending')
    b3 = Q.ask(db, pid, third, [dict(kind='choice', title='Strap colour', instructions='Pick one.', options=['Black', 'Red'], assume=dict(value='Black', basis='Matches the frame')),
                                 dict(kind='text', title='Strap length', instructions='How long?')], 2)
    db.execute("UPDATE project_message SET state='done' WHERE id=?", (third,))
    db.commit()
    raises(ValueError, Q.set_deadline, db, pid, b3['batch'], 1, text='minutes')
    Q.set_deadline(db, pid, b3['batch'], 10)
    db.commit()
assert Q.ensure_followup(pid) is None, 'before the deadline nothing happens'
later = time.time() + 11 * 60
with mock.patch.object(Q, 'now', lambda: later):
    with P.database() as db:
        expired = Q.due(db, pid)
        db.commit()
    assert [e['id'] for e in expired] == [b3['batch']]
    deadline_turn = Q.ensure_followup(pid)
assert deadline_turn, 'the deadline starts the next turn'
with P.database() as db:
    item = next(x for x in Q.batch_items(db, b3['batch']) if x['title'] == 'Strap colour')
    assert item['state'] == 'assumed' and item['assumed']['by'] == 'deadline' and item['assumed']['display'] == 'Black'
    ctx = Q.turn_context(db, pid, deadline_turn)
    assert 'the deadline passed' in ctx['news'] and 'Strap colour = Black' in ctx['news'] and 'Strap length' in ctx['news'], ctx['news']
    db.execute("UPDATE project_message SET state='error' WHERE id=?", (deadline_turn,))
    db.commit()
    # a follow-up that failed is not repeated by itself (the owner sees the error and retries)
    Q.answer(db, pid, dict(id=item['id'], revision=0, answer=dict(choice='Red')))
    db.commit()
assert Q.ensure_followup(pid) is None, 'no loop after a failed follow-up'

# the timer process: sleeps to the deadline, expires the batch and queues the follow-up; it ends on any end state
with P.database() as db:
    db.execute("UPDATE project_message SET state='done' WHERE project=?", (pid,))
    fourth = turn(db, pid, 'Add a reflector', 'done')
    b4 = Q.ask(db, pid, fourth, [dict(kind='yesno', title='Reflector?', instructions='Add a reflector?', assume=dict(value=True, basis='Safety'))], 2)
    db.execute('UPDATE ask_batch SET deadline=? WHERE id=?', (time.time() + 0.4, b4['batch']))
    db.commit()
woken.clear()
assert Q.timer(pid, b4['batch'], limit=20) == 'done'
with P.database() as db:
    assert db.execute('SELECT state FROM ask_batch WHERE id=?', (b4['batch'],)).fetchone()[0] == 'expired'
    assert db.execute("SELECT count(*) FROM project_message WHERE project=? AND state='queued'", (pid,)).fetchone()[0] == 1 and woken == [pid]
assert Q.timer(pid, b4['batch'], limit=5) == 'done', 'an ended batch ends its timer at once'

# no timer (the Mac slept): the page's read expires the batch and continues the work
with P.database() as db:
    db.execute("UPDATE project_message SET state='done' WHERE project=?", (pid,))
    fifth = turn(db, pid, 'Add a bell', 'done')
    b5 = Q.ask(db, pid, fifth, [dict(kind='yesno', title='Bell?', instructions='Add a bell mount?', assume=dict(value=False, basis='Not asked for'))], 2)
    db.execute('UPDATE ask_batch SET deadline=? WHERE id=?', (time.time() - 1, b5['batch']))
    db.commit()
woken.clear()
assert Q.safe_state(pid)['counts']['assumed'] >= 1 and woken == [pid], 'the read expired the batch and queued the follow-up'
with P.database() as db:
    assert db.execute("SELECT count(*) FROM project_message WHERE project=? AND state='queued'", (pid,)).fetchone()[0] == 1

# (16 Dec) where the owner is is asked once and kept for every project: the next project knows it from the first project's answer, so its
# first batch asks nothing about it and its agent reads the place
with P.database() as db:
    other = P.create(db, 'Dishwasher clip')
    P.entry(db, other, P.uid(), 'note', 'The rack clip broke.')
    mid = turn(db, other, 'Fix it', 'pending')
    got = Q.ask(db, other, mid, [dict(kind='yesno', title='Have a 3D printer?', instructions='Do you have one?')])
    assert got['added'] == [] and not any(i['kind'] == 'location' for i in got['items']), got
    assert Q.turn_context(db, other, mid)['destination'] == {'country': 'ES', 'subdivision': 'ES-CT'}, 'the place of the earlier answer'
    db.commit()
    with mock.patch('manufacturers.destination_needed', create=True, side_effect=lambda dest_: None):
        third_project = P.create(db, 'Signal says no')
        P.entry(db, third_project, P.uid(), 'note', 'x')
        assert Q.ask(db, third_project, None, [dict(kind='text', title='Colour?', instructions='Which colour?')])['added'] == [], 'the sourcing signal decides when present'

# settings: the default deadline (Settings) is used by the next batch
raises(ValueError, Q.set_settings, other, dict(deadlineMin=0), text='deadlineMin')
assert Q.set_settings(other, dict(deadlineMin=90))['deadlineMin'] == 90
with P.database() as db:
    nxt = Q.ask(db, other, None, [dict(kind='text', title='Rack brand?', instructions='Read the label.')])
    assert 89 <= nxt['minutes'] <= 90, nxt
    db.commit()

# (14 Dec) a measurement question's picture made from a frame of the owner's video: an entry of its own kind, shown and marked, never one of the
# brief's inputs
import project_activity  # noqa: E402
import project_media  # noqa: E402
import project_narration  # noqa: E402
import project_render  # noqa: E402
decoded = []


def full_frame(original, mime, seconds, output):          # (the frame decoder, project_render.full_frame: the frame at that time written as a JPEG)
    decoded.append((original.name, mime, seconds))
    output.write_bytes(b'\xff\xd8\xff\xe0 a frame')


with P.database() as db:
    video, clip = P.uid(), P.uid()
    P.entry(db, other, clip, 'media', 'clip.jpg', 'image/jpeg', 1000)          # (the owner's own photo: the Projects page shows it)
    P.entry(db, other, video, 'media', 'hook.mp4', 'video/mp4', 1000)
    db.commit()
    before = [s['key'] for s in project_brief.sources(db, other)]
    media = lambda: sorted(p.name for p in (P.ROOT / 'media').iterdir())  # noqa: E731
    frames = lambda: db.execute("SELECT count(*) FROM entry WHERE project=? AND kind='frame'", (other,)).fetchone()[0]  # noqa: E731
    kept = media()
    strip = dict(kind='number', title='Strip thickness', instructions='', guide='width', unit='mm', frame=dict(entry=video, seconds=3.2), points=[0.3, 0.5, 0.6, 0.5])
    # (14 Dec, after review) the frame alone: the reference tool and the video's speech transcript (up to 180 s) are never run for a question's picture
    with mock.patch.object(project_render, 'full_frame', side_effect=full_frame), \
            mock.patch.object(project_media, 'visual', side_effect=AssertionError('a question\'s frame ran the reference tool (frame and transcript)')) as visual, \
            mock.patch.object(project_narration, 'narration', side_effect=AssertionError('a question\'s frame waited for a transcript')) as narration:
        # (14 Dec, after review) a refused item, a refused batch or a retry keeps no picture: no file and no entry behind (projects.delete finds entries only)
        raises(ValueError, Q.ask, db, other, None, [dict(strip, points=[[0.3, 0.5], [0.6, 0.5]])], text='flat list of numbers from 0 to 1 (length: [x1, y1, x2, y2])')
        raises(ValueError, Q.ask, db, other, None, [strip, dict(kind='text', title='Rack brand?', instructions='Again.')], text='already asked')
        raises(ValueError, Q.ask, db, other, None, [strip] + [dict(kind='text', title='Clip part %d' % i, instructions='y') for i in range(5)], text='at most 5')
        raises(ValueError, Q.assume, db, other, None, [dict(strip, value=2, unit='mm', basis='a 2 mm strip'), dict(kind='text', title='Clip colour', value='white')], text='basis')
        db.rollback()          # (the refused tool call's transaction)
        assert media() == kept and frames() == 0, 'a refused item, batch or retry leaves no picture behind'
        got = Q.ask(db, other, None, [strip])
        db.commit()
    assert decoded == [(video, 'video/mp4', 3.2)] * 5 and not visual.called and not narration.called, 'each frame taken alone, no transcript'
    item = dict(photo=db.execute("SELECT photo FROM question WHERE project=? AND title='Strip thickness'", (other,)).fetchone()[0])
    row = db.execute('SELECT kind,mime,content FROM entry WHERE id=? AND project=?', (item['photo'], other)).fetchone()
    assert row and (row['kind'], row['mime'], row['content']) == ('frame', 'image/jpeg', 'frame-3.2s.jpg'), dict(row) if row else None
    assert (P.ROOT / 'media' / item['photo']).read_bytes().startswith(b'\xff\xd8'), 'its picture kept with the project'
    assert media() == sorted(kept + [item['photo']]), 'one file: the accepted question\'s picture'
    assert [s['key'] for s in project_brief.sources(db, other)] == before and 'entry:' + video in before, 'the frame is not an input of the brief'
    assert all(e['kind'] != 'frame' for e in P.detail(db, other)['entries']), 'nor listed with the owner\'s inputs'
    # (14 Dec, after review) nor the project's picture on the Projects page, nor a reference picture of its activity
    assert next(p for p in P.projects(db) if p['id'] == other)['preview'] == clip, 'the Projects page shows the owner\'s photo, never a question\'s frame'
    folder = P.ROOT / 'workspaces' / other / 'work'
    folder.mkdir(parents=True, exist_ok=True)
    assert [i['file'] for i in project_activity.state(db, other, folder)['images']] == [clip], 'the activity\'s pictures: the owner\'s only'
    raises(ValueError, Q.ask, db, other, None, [dict(kind='number', title='Gap', guide='width', unit='mm', frame=dict(entry=P.uid(), seconds=1))], text='frame')
    db.rollback()

# the page's state rides with the approvals queue: one NEEDS YOU list
import approvals  # noqa: E402
queue = approvals.safe_state(other)
assert queue['questions']['counts']['waiting'] >= 3 and queue['questions']['settings']['deadlineMin'] == 90, queue['questions']['counts']
assert approvals.signature()[1] is not None
print('typed questions: 6 kinds with validation, answers in the running turn, SEND, deadline, late-answer recheck, timer, settings, destination, '
      'a frame picture taken without a transcript and kept only for an accepted item (never the preview or an activity picture)')
