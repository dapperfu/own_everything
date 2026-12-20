"""check_questions_skip.py (16 Dec 2026) — the owner closes a question without a value of its kind, from the question pop-up: Skip, or an answer
in their own words (Other). In a throwaway data folder (no model, no network, no worker: project_queue.wake is recorded, not run):
  S1 Skip, with and without the agent's fallback: the question leaves what waits (the page's count, the badges, the Projects page) and joins the
     assumptions register, answerable
  S2 the definition of done lists a skipped question with no value until the agent records one (the mark stays with the value); never a skipped
     place, and where the owner is is never asked again in that project (the question, a new batch's card, an ASSUMED place)
  S3 words for a choice: a confirmed answer and an owner input, never applied as a concept's choice, an aim or a place; the news says they are the
     owner's own words; the same question is not asked again
  S4 words for a measurement: ASSUMED with the words as a note (not skipped) and no value; the definition of done says so; the agent records a
     value and the note stays
  S5 a batch is READY once nothing in it is open: sent by the owner when some were skipped, answered when all are; one follow-up turn whose news
     names what was skipped or answered in words; a question that became ASSUMED meanwhile keeps its value on Skip, which records that the owner
     dealt with it, and words still answer it
  S6 a measurement card asked outside a batch: Skip gives it an item (it leaves what waits and joins the register); a later reading still works
  S7 refusals: both or neither of skip and other, empty or too long words, a stale revision, an answered question, an unknown one; a typed
     answer's own refusals stay as they were
  S8 the route as the page posts it (a loopback server of this checkout): 200 {item}, the STOP hold released, 409 on a stale revision, 400 on
     another shape; a skipped last measurement card sends the readings given before it to the agent in one follow-up
  S9 (17 Dec) a value the deadline or the agent set without the owner no longer waits (the count keeps its meaning) and is not dealt with (the
     pop-up keeps it); Skip keeps the value and records that the owner dealt with it, for good (a second Skip changes nothing, a later value of
     the agent keeps the mark); words join a measurement's value; a late answer still works; SEND deals with what the agent recorded before it
     and with what it leaves with no value, also once the agent records one
  python3 v10/study/check_questions_skip.py     exit 0 when every case passes"""
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))
scratch = tempfile.mkdtemp(prefix='questions-skip-')
os.environ.setdefault('BOARD_WORK_DATA', scratch)
os.environ.setdefault('BOARD_WORK_EVENTS', os.path.join(scratch, 'events.jsonl'))
os.environ['BOARD_QUESTIONS_TIMER'] = 'off'
os.environ.update(BOARD_CONSOLE='off', BOARD_GENERATOR_PYTHON='/usr/bin/false')          # (S8: the server's wake starts no agent)
import projects as P  # noqa: E402
import project_brief  # noqa: E402
import project_deliverables as D  # noqa: E402
import project_queue  # noqa: E402
import project_questions as Q  # noqa: E402

woken = []
project_queue.wake = lambda pid: woken.append(pid)
P.initialize()
failed = []


def case(name):
    def run(fn):
        try:
            fn()
            print('PASS', name)
        except Exception as exc:          # (every case runs; the exit code counts the failures)
            failed.append(name)
            print('FAIL', name, '·', type(exc).__name__, str(exc)[:600])
        return fn
    return run


def refused(kind, fn, *a, text=''):
    try:
        fn(*a)
    except kind as exc:
        assert text.lower() in str(exc).lower(), (text, str(exc))
        return str(exc)
    raise AssertionError('not refused' + (': ' + text if text else ''))


def turn(db, pid, text, state='pending'):
    mid, _ = project_queue.enqueue(db, pid, text, 'fixture-%d' % time.time_ns())
    db.execute('UPDATE project_message SET state=? WHERE id=?', (state, mid))
    return mid


def item(db, pid, key):
    return Q.public_item(db, Q.item_row(db, pid, key))


def waiting(db, pid):
    return Q.listing(db, pid)['counts']['waiting']


def projects_count(db, pid):
    return next(p for p in P.projects(db) if p['id'] == pid)['pending']


def rows(db, pid):
    return D.check_questions(db, pid)['rows']


with P.database() as db:
    pid = P.create(db, 'Towel hook')
    P.entry(db, pid, P.uid(), 'note', 'A hook for the bathroom wall.')
    mid = turn(db, pid, 'Design it')
    db.commit()
    asked = Q.ask(db, pid, mid, [
        dict(kind='yesno', title='Outdoors?', instructions='Will it be outside?', assume=dict(value=False, basis='A bathroom hook')),
        dict(kind='text', title='Hook colour', instructions='Which colour?'),
        dict(kind='choice', title='Which wall?', instructions='Pick one.', options=['Tile', 'Plaster'], assume=dict(value='Tile', basis='A bathroom')),
        dict(kind='number', title='Rail width', instructions='Measure across the rail.', guide='width', unit='mm')], 30)
    db.commit()
    ids = {i['kind']: i['id'] for i in asked['items']}


@case('S1 Skip, with and without a fallback: it leaves what waits (the count, the badges, the Projects page) and joins the register')
def s1():
    with P.database() as db:
        assert waiting(db, pid) == 5 and len(Q.pending(db, pid)) == 5 and projects_count(db, pid) == 5, (waiting(db, pid), Q.pending(db, pid))
        got = Q.respond(db, pid, dict(id=ids['yesno'], revision=0, skip=True))
        a = got['assumed']
        assert got['state'] == 'assumed' and a['by'] == 'owner' and a['skipped'] is True and a['value'] is False and a['display'] == 'no', a
        got = Q.respond(db, pid, dict(id=ids['text'], revision=0, skip=True))
        a = got['assumed']
        assert got['state'] == 'assumed' and a['value'] is None and a['skipped'] is True and a['by'] == 'owner', a
        db.commit()
        assert waiting(db, pid) == 3 and len(Q.pending(db, pid)) == 3 and projects_count(db, pid) == 3, (waiting(db, pid), projects_count(db, pid))
        assert {'Outdoors?', 'Hook colour'} <= {x['title'] for x in Q.listing(db, pid)['assumptions']}, 'both in the register, answerable'
        assert db.execute('SELECT state FROM ask_batch WHERE id=?', (asked['batch'],)).fetchone()[0] == 'open', 'others still wait: the batch stays open'


@case('S2 the definition of done lists a skipped question with no value until a value is recorded; a skipped place is never asked again here')
def s2():
    with P.database() as db:
        assert asked['added'] == ['location'], asked['added']
        found = rows(db, pid)
        assert any(r.startswith('Hook colour [%s]: skipped by the owner, no value yet' % ids['text']) for r in found), found
        assert not any(r.startswith('Outdoors?') for r in found), 'skipped with its fallback: it has a value'
        Q.respond(db, pid, dict(id=ids['location'], revision=0, skip=True))
        db.commit()
        found = rows(db, pid)
        assert not any('Where will you' in r or 'destination is unknown' in r for r in found), found
        later = turn(db, pid, 'Make it bigger')
        refused(ValueError, Q.ask, db, pid, later, [dict(kind='location')], text='chose not to give where they are')
        refused(ValueError, Q.ask, db, pid, later, [dict(kind='location', title='Your country?')], text='chose not to give where they are')
        refused(ValueError, Q.assume, db, pid, later, [dict(id=ids['location'], value='ES', basis='a guess')], text='chose not to give')
        refused(ValueError, Q.assume, db, pid, later, [dict(kind='location', title='Country', value='ES', basis='a guess')], text='chose not to give')
        assert Q.ask(db, pid, later, [dict(kind='text', title='Hook size', instructions='Small or large?')])['added'] == [], 'no location card after a skip'
        assert str(Q.turn_context(db, pid, later)['destination']).startswith('declined'), 'the agent reads that the owner declined it'
        Q.assume(db, pid, later, [dict(id=ids['text'], value='White', basis='the bathroom tiles are white')])
        a = item(db, pid, ids['text'])['assumed']
        assert a['by'] == 'agent' and a['skipped'] is True and a['display'] == 'White', 'the value is the agent\'s, the mark stays: %s' % a
        assert not any(r.startswith('Hook colour') for r in rows(db, pid)), 'a value recorded: no row'
        db.rollback()


@case("S3 words for a choice: confirmed and an owner input, never a concept's choice, an aim or a place; the news says they are the owner's words")
def s3():
    import project_concepts
    with P.database() as db, mock.patch.object(project_concepts, 'on_choice', side_effect=AssertionError('applied as a concept choice')), \
            mock.patch.object(Q, 'apply_aim', side_effect=AssertionError('applied as an aim')), \
            mock.patch.object(Q, 'apply_destination', side_effect=AssertionError('applied as a place')):
        got = Q.respond(db, pid, dict(id=ids['choice'], revision=0, other='Behind the door, on wood'))
        db.commit()
        assert got['state'] == 'answered' and got['answer'] == dict(other='Behind the door, on wood', display='Behind the door, on wood'), got
        assert {c['title']: c['value'] for c in Q.listing(db, pid)['confirmed']}['Which wall?'] == 'Behind the door, on wood', 'confirmed'
        assert any(s['kind'] == 'answer' and s['text'] == 'Which wall?: Behind the door, on wood' for s in project_brief.sources(db, pid)), 'an owner input'
        answers, _ = Q.pending_news(db, pid, running=True)
        news = Q.news_text(db, answers, [], running=True)
        assert "Which wall? = Behind the door, on wood (in the owner's own words)" in news, news
        later = turn(db, pid, 'Again')
        refused(ValueError, Q.ask, db, pid, later, [dict(kind='choice', title='Which wall?', instructions='Again.', options=['Tile', 'Plaster'])],
                text='confirmed by the owner')
        db.rollback()


@case('S4 words for a measurement: ASSUMED with the words as a note and no value; the definition of done says so; a value recorded keeps the note')
def s4():
    with P.database() as db:
        got = Q.respond(db, pid, dict(id=ids['number'], revision=0, other='About three fingers wide'))
        db.commit()
        a = got['assumed']
        assert got['state'] == 'assumed' and a['note'] == 'About three fingers wide' and a['by'] == 'owner' and a['value'] is None and not a.get('skipped'), a
        assert db.execute('SELECT value FROM question WHERE id=?', (ids['number'],)).fetchone()[0] is None, 'a measurement holds a number: still none'
        found = rows(db, pid)
        assert any(r.startswith('Rail width [%s]: answered in words, no value yet' % ids['number']) for r in found), found
        assert any(s['text'] == 'Rail width: About three fingers wide' for s in project_brief.sources(db, pid)), 'an owner input'
        Q.assume(db, pid, mid, [dict(id=ids['number'], value=50, unit='mm', basis='three fingers are about 50 mm')])
        a = item(db, pid, ids['number'])['assumed']
        assert a['display'] == '50 mm' and a['note'] == 'About three fingers wide' and a['by'] == 'agent', a
        assert not any(r.startswith('Rail width') for r in rows(db, pid)), 'a value recorded: no row'
        db.commit()


@case('S5 READY once nothing is open (sent by the owner, or answered); one follow-up that names what was skipped; an ASSUMED question meanwhile')
def s5():
    with P.database() as db:
        b = db.execute('SELECT state,sent_by FROM ask_batch WHERE id=?', (asked['batch'],)).fetchone()
        assert (b['state'], b['sent_by']) == ('sent', 'owner'), dict(b)
        db.execute("UPDATE project_message SET state='done' WHERE id=?", (mid,))
        db.commit()
    woken.clear()
    follow = Q.ensure_followup(pid)
    assert follow and woken == [pid] and Q.ensure_followup(pid) is None, 'one follow-up turn'
    with P.database() as db:
        assert 'sent with the answers so far' in db.execute('SELECT text FROM project_message WHERE id=?', (follow,)).fetchone()[0]
        ctx = Q.turn_context(db, pid, follow)
        db.commit()
        news = ctx['news']
        assert 'Outdoors? = no (A bathroom hook) (skipped by the owner)' in news, news
        assert 'No answer and no fallback: Hook colour [id %s] (skipped by the owner)' % ids['text'] in news, news
        assert 'Rail width = 50 mm' in news and 'answered in words: "About three fingers wide"' in news, news
        assert 'Skipped by the owner: where they are. Never ask it again here' in news, news
        assert "Which wall? = Behind the door, on wood (in the owner's own words)" in news, news
        colour = next(x for x in ctx['assumptions'] if x['title'] == 'Hook colour')
        assert colour['value'] is None and colour['skippedByOwner'] is True, colour
        rail = next(x for x in ctx['assumptions'] if x['title'] == 'Rail width')
        assert rail['value'] == '50 mm' and rail['ownerWords'] == 'About three fingers wide', rail
        # every question answered: 'answered', as before
        third = turn(db, pid, 'Gloss?', 'done')
        b3 = Q.ask(db, pid, third, [dict(kind='yesno', title='Gloss finish?', instructions='Shiny?')])
        Q.answer(db, pid, dict(id=b3['items'][0]['id'], revision=0, answer=dict(yes=True)))
        assert db.execute('SELECT state FROM ask_batch WHERE id=?', (b3['batch'],)).fetchone()[0] == 'answered'
        # a question that became ASSUMED while it was shown: Skip keeps its value; words still answer it
        fourth = turn(db, pid, 'A shelf', 'done')
        b4 = Q.ask(db, pid, fourth, [dict(kind='yesno', title='Glass shelf?', instructions='Glass or wood?', assume=dict(value=False, basis='Wood is common')),
                                     dict(kind='text', title='Shelf depth', instructions='How deep?', assume=dict(value='12 cm', basis='A small shelf'))], 5)
        db.commit()
        with mock.patch.object(Q, 'now', lambda: time.time() + 3600):
            Q.due(db, pid)
        db.commit()
        glass, depth = [i['id'] for i in b4['items']]
        kept = Q.respond(db, pid, dict(id=glass, revision=0, skip=True))
        assert kept['state'] == 'assumed' and kept['assumed']['by'] == 'deadline' and not kept['assumed'].get('skipped'), kept['assumed']
        assert kept['assumed']['acknowledged']['by'] == 'owner' and Q.dealt(kept['assumed']), 'Skip on the value in use: dealt with'
        late = Q.respond(db, pid, dict(id=depth, revision=0, other='Deep enough for a shampoo bottle'))
        assert late['state'] == 'answered' and late['display'] == 'Deep enough for a shampoo bottle', late
        db.commit()


@case('S6 a measurement card asked outside a batch: Skip gives it an item (it leaves what waits, joins the register); a later reading still works')
def s6():
    with P.database() as db:
        card = P.ask(db, pid, 'Wall plug depth', 'Measure the hole.', 'spacing')
        db.commit()
        before = waiting(db, pid)
        assert any(x['id'] == card for x in Q.listing(db, pid)['legacy'])
        got = Q.respond(db, pid, dict(id=card, revision=0, skip=True))
        db.commit()
        assert got['id'] == card and got['batch'] is None and got['state'] == 'assumed' and got['assumed']['skipped'] is True, got
        state = Q.listing(db, pid)
        assert not any(x['id'] == card for x in state['legacy']) and any(x['id'] == card for x in state['assumptions'])
        assert state['counts']['waiting'] == before - 1 and not any(x['id'] == card for x in Q.pending(db, pid))
        assert projects_count(db, pid) == state['counts']['waiting'], 'the Projects page counts what NEEDS YOU counts'
        refused(ValueError, P.ask, db, pid, 'Wall plug depth', 'Again.', 'spacing', text='already assumed')
        P.answer(db, pid, dict(id=card, revision=0, value=40, unit='mm'))
        assert Q.after_number_answer(db, pid, card)
        db.commit()
        assert item(db, pid, card)['state'] == 'answered' and not any(x['id'] == card for x in Q.listing(db, pid)['assumptions'])


@case("S7 refusals: both or neither, empty or too long words, a stale revision, an answered or unknown question; a typed answer's refusals stay")
def s7():
    with P.database() as db:
        fifth = turn(db, pid, 'Refusals')
        b = Q.ask(db, pid, fifth, [dict(kind='choice', title='Screw size', instructions='Pick.', options=['M3', 'M4']),
                                   dict(kind='yesno', title='Drill tiles?', instructions='Can you drill?')])
        one, two = [i['id'] for i in b['items']]
        shapes = [dict(id=one, revision=0, skip=True, other='x'), dict(id=one, revision=0), dict(id=one, revision=0, skip=False),
                  dict(id=one, revision=0, other=3), dict(id=one, revision=0, skip=True, answer=dict(choice='M3'))]
        for bad in shapes:
            refused(ValueError, Q.respond, db, pid, bad, text='Send skip: true, or other')
        refused(ValueError, Q.respond, db, pid, dict(id=one, revision=0, other='   '), text='your answer')
        refused(ValueError, Q.respond, db, pid, dict(id=one, revision=0, other='x' * 501), text='up to 500')
        refused(P.Conflict, Q.respond, db, pid, dict(id=one, revision=4, skip=True), text='changed')
        Q.answer(db, pid, dict(id=two, revision=0, answer=dict(yes=True)))
        refused(P.Conflict, Q.respond, db, pid, dict(id=two, revision=1, other='never mind'), text='answered meanwhile')
        refused(LookupError, Q.respond, db, pid, dict(id='0' * 20, revision=0, skip=True))
        refused(LookupError, Q.respond, db, pid, dict(id=dict(x=1), revision=0, skip=True))
        refused(ValueError, Q.answer, db, pid, dict(id=one, revision=0, answer=dict(other='M5')), text='one of the options')
        refused(ValueError, Q.answer, db, pid, dict(id=one, revision=0, skip=True), text='answer: an object')
        assert item(db, pid, one)['state'] == 'open', 'a refusal saves nothing'
        db.rollback()


@case('S8 the route: 200 {item}, the STOP hold released, 409 stale, 400 another shape; a skipped last card sends the readings before it')
def s8():
    import http.client
    from http.server import ThreadingHTTPServer
    import serve
    with P.database() as db:
        other = P.create(db, 'Mirror shelf')
        P.entry(db, other, P.uid(), 'note', 'A shelf under the mirror.')
        turn(db, other, 'Design the shelf', 'done')
        db.commit()
        b = Q.ask(db, other, None, [dict(kind='yesno', title='Glass shelf?', instructions='Glass?', assume=dict(value=False, basis='Wood is common'))])
        first = P.ask(db, other, 'Mirror width', 'Measure the mirror.', 'width')
        second = P.ask(db, other, 'Mirror height', 'Measure the mirror.', 'height')
        db.commit()
    mac = ThreadingHTTPServer(('127.0.0.1', 0), serve.Handler)
    mac.daemon_threads = True
    mac.lan = False
    threading.Thread(target=mac.serve_forever, daemon=True).start()
    token = serve.project_http.scoped_token(serve.TOKEN, other)

    def call(path, payload):
        c = http.client.HTTPConnection('127.0.0.1', mac.server_address[1], timeout=60)
        c.request('POST', '/p/%s/%s' % (other, path), json.dumps(payload).encode(), {'Content-Type': 'application/json', 'X-Project-Token': token})
        r = c.getresponse()
        data = r.read()
        c.close()
        return r.status, json.loads(data or b'{}')

    def queued():
        with P.database() as db:
            return [dict(r) for r in db.execute("SELECT id,text,nonce FROM project_message WHERE project=? AND state='queued' ORDER BY id", (other,))]
    try:
        assert call('answer', dict(id=first, revision=0, value=600, unit='mm'))[0] == 200 and not queued(), 'another card waits: no turn yet'
        woken.clear()
        st, got = call('answer', dict(id=second, revision=0, skip=True))
        assert st == 200 and got['item']['state'] == 'assumed' and got['item']['assumed']['skipped'] is True, (st, got)
        follow = queued()
        assert len(follow) == 1 and follow[0]['nonce'] == 'answer-%s-1' % first and 'Mirror width = 600 mm' in follow[0]['text'] and other in woken, follow
        hold = project_queue.hold_path(other)
        hold.parent.mkdir(parents=True, exist_ok=True)
        hold.write_text(json.dumps(dict(t=time.time())))
        typed = b['items'][0]['id']
        st, got = call('answer', dict(id=typed, revision=0, skip=True))
        assert st == 200 and got['item']['state'] == 'assumed' and got['item']['assumed']['skipped'] is True, (st, got)
        assert not project_queue.held(other), "Skip is the owner's own answer: the hold is released"
        st, got = call('answer', dict(id=typed, revision=3, other='Glass after all'))
        assert st == 409 and got.get('error'), (st, got)
        st, got = call('answer', dict(id=typed, revision=0, skip=True, other='x'))
        assert st == 400 and 'Send skip' in got.get('error', ''), (st, got)
        assert call('answer', dict(id=['not', 'an id'], revision=0, skip=True))[0] == 404, 'an id that is no text: no such question'
        st, got = call('answer', dict(id=typed, revision=0, other='Glass after all'))
        assert st == 200 and got['item']['state'] == 'answered' and got['item']['display'] == 'Glass after all', (st, got)
    finally:
        mac.shutdown()
        mac.server_close()


@case('S9 a value in use the owner never dealt with stays for the pop-up (not waiting); Skip keeps it and records that, for good; SEND deals with '
      'the rest of its batch')
def s9():
    with P.database() as db:
        dish = P.create(db, 'Soap dish')
        P.entry(db, dish, P.uid(), 'note', 'A soap dish for the shower.')
        first = turn(db, dish, 'Design it', 'done')
        db.commit()
        b = Q.ask(db, dish, first, [
            dict(kind='yesno', title='Drain holes?', instructions='Holes in the base?', assume=dict(value=True, basis='The soap stays dry')),
            dict(kind='text', title='Soap size', instructions='How big is the bar?'),
            dict(kind='number', title='Shelf depth', instructions='Measure the shelf.', guide='width', unit='mm',
                 assume=dict(value=60, unit='mm', basis='A common shower shelf'))], 5)
        db.commit()
        holes, size, depth = [i['id'] for i in b['items'] if i['kind'] != 'location']          # (and the automatic location card)
        with mock.patch.object(Q, 'now', lambda: time.time() + 3600):
            Q.due(db, dish)
        db.commit()
        assert waiting(db, dish) == 0 and projects_count(db, dish) == 0, 'past its deadline: nothing waits (the count keeps its meaning)'
        a = item(db, dish, holes)['assumed']
        assert a['by'] == 'deadline' and not Q.dealt(a), 'the deadline set it alone: not dealt with, so the pop-up keeps it: %s' % a
        assert item(db, dish, size)['state'] == 'open' and item(db, dish, size)['assumed'] is None, 'no fallback: no value in use yet'
        got = Q.respond(db, dish, dict(id=holes, revision=0, skip=True))
        a = got['assumed']
        assert got['state'] == 'assumed' and a['value'] is True and a['by'] == 'deadline' and a['acknowledged']['by'] == 'owner' and Q.dealt(a), a
        assert Q.respond(db, dish, dict(id=holes, revision=0, skip=True))['assumed'] == a, 'a second Skip changes nothing'
        refused(P.Conflict, Q.respond, db, dish, dict(id=holes, revision=2, skip=True), text='changed')
        Q.assume(db, dish, first, [dict(id=holes, value=False, basis='A solid base with a slope')])
        a = item(db, dish, holes)['assumed']
        assert a['by'] == 'agent' and a['value'] is False and a['acknowledged']['by'] == 'owner' and Q.dealt(a), 'a later value keeps the mark: %s' % a
        Q.assume(db, dish, first, [dict(id=size, value='9 x 6 cm', basis='A common bar of soap')])
        a = item(db, dish, size)['assumed']
        assert a['by'] == 'agent' and not Q.dealt(a), 'the agent\'s value for one with no fallback: not dealt with until the owner acts: %s' % a
        got = Q.respond(db, dish, dict(id=depth, revision=0, other='A bit deeper than my hand'))
        assert got['assumed']['value'] == 60 and got['assumed']['note'] == 'A bit deeper than my hand' and Q.dealt(got['assumed']), got['assumed']
        assert Q.answer(db, dish, dict(id=size, revision=0, answer=dict(text='Small, 7 cm')))['state'] == 'answered', 'a late answer, as before'
        second = turn(db, dish, 'A second dish', 'done')
        b2 = Q.ask(db, dish, second, [
            dict(kind='yesno', title='Wall mounted?', instructions='On the wall?', assume=dict(value=True, basis='Shower shelves are full')),
            dict(kind='choice', title='Finish', instructions='Pick one.', options=['Matte', 'Gloss']),
            dict(kind='text', title='Colour', instructions='Which colour?')])
        wall, finish, colour = [i['id'] for i in b2['items'] if i['kind'] != 'location']
        Q.assume(db, dish, second, [dict(id=finish, value='Matte', basis='It hides water marks')])          # (the agent, before the owner's SEND)
        assert not Q.dealt(item(db, dish, finish)['assumed'])
        Q.send_now(db, dish, b2['batch'], 'owner')
        assert Q.dealt(item(db, dish, wall)['assumed']) and Q.dealt(item(db, dish, finish)['assumed']), 'SEND deals with the rest of its batch'
        assert item(db, dish, colour)['state'] == 'open', 'no fallback: open in the sent batch'
        Q.assume(db, dish, second, [dict(id=colour, value='White', basis='It matches the tiles')])
        a = item(db, dish, colour)['assumed']
        assert a['by'] == 'agent' and a['acknowledged']['by'] == 'owner' and Q.dealt(a), 'SEND left it with no value: dealt with: %s' % a
        db.commit()


print('questions skip: %d of 9 cases passed' % (9 - len(failed)))
sys.exit(1 if failed else 0)
