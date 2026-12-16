"""check_confirmed_final.py (12 Dec 2026) — D9: an assumed measurement counts once as an issue until it is confirmed; a confirmed value is
remembered and never asked again. Every place a confirmed value could be asked again, in a throwaway data folder (no model, no network, no worker):
  C1 the agent's question tool (a batch) refuses a confirmed measurement and a confirmed typed answer (any case or end mark), names the
     value, and refuses one question twice in a batch; a choice with other options (a concept's new solutions) is another question
  C2 a measurement request (the console's, the CLI's: projects.ask) refuses it too, and a card that already waits
  C3 an ASSUMED value is never recorded over a confirmed one; the same question ASSUMED twice counts once (one card, one register row)
  C4 twins asked before this rule: the open one takes the owner's one answer (no second card, no BOM 'Provide measurement', no extra brief
     input, shown once), and at its batch's deadline it is answered, never ASSUMED, and not told twice
  C5 the agent sees them: turn.questions.confirmed, {"list": true}, the console's project_brief tool (agent_detail)
  C6 the owner's Edit changes a confirmed value; the new one is final too
  C7 the delivery country is final while it is set; cleared by the owner, it is asked again
  C8 a twin that took the owner's answer follows a later Edit (a measurement and a typed answer): one fact, one value, not told twice
  C9 a typed question that became ASSUMED at its deadline is never asked again as a second card (it counts once, as a measurement does)
  python3 v10/study/check_confirmed_final.py     exit 0 when every case passes"""
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))
os.environ['BOARD_WORK_DATA'] = tempfile.mkdtemp(prefix='confirmed-final-')
os.environ['BOARD_QUESTIONS_TIMER'] = 'off'
import projects as P  # noqa: E402
import project_brief  # noqa: E402
import project_queue  # noqa: E402
import project_questions as Q  # noqa: E402

project_queue.wake = lambda pid: None
P.initialize()
failed = []


def case(name):
    def run(fn):
        try:
            fn()
            print('PASS', name)
        except Exception as exc:          # (every case runs; the exit code counts the failures)
            failed.append(name)
            print('FAIL', name, '·', type(exc).__name__, str(exc)[:400])
        return fn
    return run


def refused(fn, *a, text=''):
    try:
        fn(*a)
    except ValueError as exc:
        assert text.lower() in str(exc).lower(), (text, str(exc))
        return str(exc)
    raise AssertionError('not refused' + (': ' + text if text else ''))


def turn(db, pid, text, state='pending'):
    mid, _ = project_queue.enqueue(db, pid, text, 'fixture-%d' % time.time_ns())
    db.execute('UPDATE project_message SET state=? WHERE id=?', (state, mid))
    return mid


with P.database() as db:
    pid = P.create(db, 'Shelf bracket')
    P.entry(db, pid, P.uid(), 'note', 'A bracket for a round rail.')
    mid = turn(db, pid, 'Design it')
    asked = Q.ask(db, pid, mid, [
        dict(kind='number', title='Rail diameter', instructions='Measure across the rail.', guide='diameter', unit='mm',
             assume=dict(value=22, unit='mm', basis='Common towel rail')),
        dict(kind='yesno', title='Outdoors?', instructions='Will it be outside?', assume=dict(value=False, basis='A bathroom rail')),
        dict(kind='location')], 30)
    db.commit()
    ids = {i['kind']: i['id'] for i in asked['items']}
    P.answer(db, pid, dict(id=ids['number'], revision=0, value=25.4, unit='mm'))
    Q.after_number_answer(db, pid, ids['number'])
    Q.answer(db, pid, dict(id=ids['yesno'], revision=0, answer=dict(yes=True)))
    Q.answer(db, pid, dict(id=ids['location'], revision=0, answer=dict(country='ES', region='')))
    db.commit()


@case('C1 a batch never asks a confirmed value again; it names the value; one question once per batch; a choice with other options is another')
def c1():
    with P.database() as db:
        later = turn(db, pid, 'Make it stronger')
        why = refused(Q.ask, db, pid, later, [dict(kind='number', title='rail  DIAMETER?', instructions='Again.', guide='diameter')], text='confirmed by the owner')
        assert '25.4 mm' in why and ids['number'] in why, why
        refused(Q.ask, db, pid, later, [dict(kind='yesno', title='Outdoors', instructions='Again?')], text='confirmed by the owner')
        refused(Q.ask, db, pid, later, [dict(kind='location')], text='confirmed by the owner')
        # (12 Dec, the re-check) the same title as ANOTHER kind is the same fact: a confirmed measurement is not asked again as text or yes/no
        refused(Q.ask, db, pid, later, [dict(kind='text', title='Rail diameter', instructions='Type it.')], text='confirmed by the owner')
        refused(Q.ask, db, pid, later, [dict(kind='yesno', title='rail diameter?', instructions='Is it known?')], text='confirmed by the owner')
        refused(Q.ask, db, pid, later, [dict(kind='text', title='Finish', instructions='a'), dict(kind='text', title='finish.', instructions='b')], text='twice')
        assert not db.execute('SELECT count(*) FROM ask_item WHERE message=?', (later,)).fetchone()[0], 'a refused batch saves nothing'
        first = Q.ask(db, pid, later, [dict(kind='choice', title='Which solution do you prefer?', instructions='Pick.', options=['Clamp', 'Hook'])])
        Q.answer(db, pid, dict(id=first['items'][0]['id'], revision=0, answer=dict(choice='Hook')))
        other = Q.ask(db, pid, later, [dict(kind='choice', title='Which solution do you prefer?', instructions='New ones.', options=['Strap', 'Bolt-on'])])
        assert other['items'], 'other options: another question'
        refused(Q.ask, db, pid, later, [dict(kind='choice', title='Which solution do you prefer?', instructions='Same.', options=['hook', 'CLAMP'])], text='= Hook')
        db.rollback()


@case('C2 a measurement request (the console, the CLI) refuses a confirmed measurement and a card that already waits')
def c2():
    with P.database() as db:
        refused(P.ask, db, pid, 'Rail diameter', 'Measure it again.', 'diameter', text='confirmed by the owner')
        q = P.ask(db, pid, 'Wall plug depth', 'Measure the hole.', 'spacing')
        refused(P.ask, db, pid, 'Wall plug depth.', 'Again.', 'spacing', text='already asked and open')
        db.rollback()
        board = P.ask(db, P.BOARD, 'Deck width at the hinge', 'Measure across the deck.', 'width')
        P.answer(db, P.BOARD, dict(id=board, revision=0, value=240, unit='mm'))
        refused(P.ask, db, P.BOARD, 'Deck width at the hinge', 'Again.', 'width', text='240 mm')
        db.rollback()
        assert q


@case('C3 never ASSUMED over a confirmed value; the same question ASSUMED twice counts once')
def c3():
    with P.database() as db:
        later = turn(db, pid, 'Lighter')
        refused(Q.assume, db, pid, later, [dict(kind='number', title='Rail diameter', instructions='x', guide='diameter', value=25, unit='mm', basis='b')], text='confirmed by the owner')
        refused(Q.assume, db, pid, later, [dict(id=ids['number'], value=25, unit='mm', basis='b')], text='answered')
        refused(Q.assume, db, pid, later, [dict(kind='yesno', title='Outdoors?', instructions='x', value=False, basis='b')], text='confirmed')
        Q.assume(db, pid, later, [dict(kind='number', title='Rail length', instructions='Measure the rail.', guide='width', value=600, unit='mm', basis='Typical')])
        Q.assume(db, pid, later, [dict(kind='number', title='rail length', instructions='Again.', guide='width', value=650, unit='mm', basis='Better guess')])
        cards = db.execute("SELECT id FROM question WHERE project=? AND lower(title)='rail length'", (pid,)).fetchall()
        reg = [x for x in Q.listing(db, pid)['assumptions'] if x['title'].lower() == 'rail length']
        assert len(cards) == 1 and len(reg) == 1 and reg[0]['assumed']['display'] == '650 mm', (len(cards), reg)
        refused(Q.ask, db, pid, later, [dict(kind='number', title='Rail length', instructions='Measure.', guide='width')], text='already assumed')
        db.commit()


@case('C4 twins asked before this rule take the one answer: no second card, no BOM task, no extra input, shown once; never ASSUMED at the deadline')
def c4():
    with P.database() as db:
        # a legacy card and a batch card that ask the confirmed 'Rail diameter' again (made before the rule: straight into the tables)
        legacy, card, item = P.uid(), P.uid(), P.uid()
        db.execute("INSERT INTO question(id,project,title,instructions,guide,unit,created) VALUES(?,?,?,?,?,?,?)", (legacy, pid, 'Rail Diameter', 'x', 'diameter', 'mm', time.time()))
        db.execute("INSERT INTO question(id,project,title,instructions,guide,unit,created) VALUES(?,?,?,?,?,?,?)", (card, pid, 'rail diameter?', 'y', 'diameter', 'mm', time.time()))
        later = turn(db, pid, 'Recheck')
        bid = 'b' + P.uid()[:15]
        db.execute("INSERT INTO ask_batch(id,project,message,created,deadline,why,blocking,state) VALUES(?,?,?,?,?,?,?,?)", (bid, pid, later, time.time(), time.time() + 60, '', 1, 'open'))
        db.execute("INSERT INTO ask_item(id,project,batch,kind,title,instructions,question,fallback,created,message) VALUES(?,?,?,?,?,?,?,?,?,?)",
                   (item, pid, bid, 'number', 'rail diameter?', 'y', card, json.dumps(dict(value=20, unit='mm', basis='guess', display='20 mm')), time.time(), later))
        typed = P.uid()
        db.execute("INSERT INTO ask_item(id,project,batch,kind,title,instructions,fallback,created,message) VALUES(?,?,?,?,?,?,?,?,?)",
                   (typed, pid, bid, 'yesno', 'OUTDOORS', 'z', json.dumps(dict(value=False, basis='guess', display='no')), time.time(), later))
        db.commit()
        before = project_brief.snapshot(db, pid)['version']
        with mock.patch.object(Q, 'now', lambda: time.time() + 3600):          # (the deadline passes)
            Q.due(db, pid)
        db.commit()
        rows = {r['id']: r for r in db.execute('SELECT id,value,answer_unit FROM question WHERE project=?', (pid,))}
        assert rows[legacy]['value'] == 25.4 and rows[card]['value'] == 25.4 and rows[card]['answer_unit'] == 'mm', 'both twins take the answer'
        items = {x['item']: x for x in Q.batch_items(db, bid)}
        assert items[item]['state'] == 'answered' and items[typed]['state'] == 'answered' and items[typed]['display'] == 'yes', items
        assert not any(x['title'].lower().startswith(('rail diameter', 'outdoors')) for x in Q.listing(db, pid)['assumptions']), 'never ASSUMED'
        assert db.execute('SELECT state FROM ask_batch WHERE id=?', (bid,)).fetchone()[0] == 'answered', 'the batch is READY'
        open_cards = [r['title'] for r in db.execute('SELECT title FROM question WHERE project=? AND value IS NULL', (pid,))]
        assert not any('diameter' in t.lower() for t in open_cards), 'no BOM "Provide measurement" left: ' + str(open_cards)
        shown = [q['title'] for q in P.detail(db, pid)['questions'] if 'diameter' in q['title'].lower()]
        assert shown == ['Rail diameter'], 'shown once: ' + str(shown)
        assert project_brief.snapshot(db, pid)['version'] == before, 'a twin taking the answer is no new owner input'
        answers, _ = Q.pending_news(db, pid, running=True)
        assert not any(a['item'] in (item, typed) for a in answers), 'not told as a new answer'
        assert not any(p['id'] in (legacy, card, item, typed) for p in Q.pending(db, pid)), 'nothing waits'
        assert {r[0] for r in db.execute('SELECT same_as FROM ask_same WHERE project=?', (pid,))} == {ids['number'], ids['yesno']}


@case('C5 the agent sees them: turn.questions.confirmed, {"list": true} and the console tool (agent_detail)')
def c5():
    with P.database() as db:
        nxt = turn(db, pid, 'Continue')
        ctx = Q.turn_context(db, pid, nxt)
        seen = {c['title']: c['value'] for c in ctx['confirmed']}
        assert seen.get('Rail diameter') == '25.4 mm' and seen.get('Outdoors?') == 'yes' and 'ES' in seen.get('Where will you buy and use this?', ''), seen
        assert {c['title'] for c in Q.listing(db, pid)['confirmed']} == set(seen)
        assert any(c['title'] == 'Rail diameter' for c in P.agent_detail(db, pid)['confirmed'])
        assert len([c for c in ctx['confirmed'] if c['title'].lower().startswith('rail diameter')]) == 1, 'one row per question'
        db.rollback()


@case('C6 the owner changes a confirmed value with Edit; the new one is final too')
def c6():
    with P.database() as db:
        rev = db.execute('SELECT revision FROM question WHERE id=?', (ids['number'],)).fetchone()[0]
        P.answer(db, pid, dict(id=ids['number'], revision=rev, value=25, unit='mm'))
        db.commit()
        later = turn(db, pid, 'Again')
        refused(Q.ask, db, pid, later, [dict(kind='number', title='Rail diameter', instructions='x', guide='diameter')], text='= 25 mm')
        assert {c['title']: c['value'] for c in Q.listing(db, pid)['confirmed']}['Rail diameter'] == '25 mm'
        db.rollback()


@case('C7 the delivery country: final while it is set; when the owner clears it (a later change) it is asked again and not closed from the old answer')
def c7():
    with P.database() as db:
        later = turn(db, pid, 'Ship it')
        refused(Q.ask, db, pid, later, [dict(kind='location')], text='confirmed by the owner')
        with mock.patch.object(Q, 'destination_needed', lambda db_, pid_: True):
            again = Q.ask(db, pid, later, [dict(kind='text', title='Strap colour', instructions='Which colour?')])
            assert 'location' in again['added'], again
            Q.settle(db, pid)
            item = next(x for x in Q.batch_items(db, again['batch']) if x['kind'] == 'location')
            assert item['state'] == 'open', 'asked, not closed from the old answer'
        db.rollback()


@case("C8 a twin follows the owner's later Edit of the original (a measurement and a typed answer): one fact, one value, not told twice")
def c8():
    with P.database() as db:
        twins = {r['id']: r['same_as'] for r in db.execute('SELECT id,same_as FROM ask_same WHERE project=?', (pid,))}
        numbers = [i for i, o in twins.items() if o == ids['number']]
        typed = [i for i, o in twins.items() if o == ids['yesno']]
        assert len(numbers) == 2 and len(typed) == 1, twins          # (C4's two measurement twins and its typed one)
        L = Q.listing(db, pid)          # (C6 changed the original to 25 mm: every read settles)
        values = {r['id']: (r['value'], r['answer_unit']) for r in db.execute('SELECT id,value,answer_unit FROM question WHERE project=?', (pid,))}
        assert all(values[i] == (25.0, 'mm') for i in numbers), [values[i] for i in numbers]
        shown = {x['display'] for b in L['batches'] for x in b['items'] if x['title'].lower().strip('?') == 'rail diameter'}
        assert shown == {'25 mm'}, 'one fact, one value: ' + str(shown)
        row = db.execute('SELECT revision FROM ask_item WHERE id=?', (ids['yesno'],)).fetchone()
        Q.answer(db, pid, dict(id=ids['yesno'], revision=row['revision'], answer=dict(yes=False)))          # (an Edit of a typed answer)
        twin = next(x for b in Q.listing(db, pid)['batches'] for x in b['items'] if x['item'] == typed[0])
        assert twin['display'] == 'no' and twin['answer'].get('sameAs') == ids['yesno'], twin
        assert {c['title']: c['value'] for c in Q.listing(db, pid)['confirmed']}['Outdoors?'] == 'no'
        answers, _ = Q.pending_news(db, pid, running=True)
        told = [a['item'] for a in answers]
        assert typed[0] not in told and not any(i in told for i in numbers), 'a twin is not told as a new answer: ' + str(told)
        db.rollback()


@case('C9 a typed question ASSUMED at its deadline is never asked again as a second card; a better guess goes to its one card')
def c9():
    with P.database() as db:
        first = turn(db, pid, 'Window?')
        asked = Q.ask(db, pid, first, [dict(kind='yesno', title='Will it hang by a window?', instructions='Sun on it?', assume=dict(value=False, basis='an inner wall'))], 5)
        db.commit()
        with mock.patch.object(Q, 'now', lambda: time.time() + 3600):          # (its deadline passes: ASSUMED)
            Q.due(db, pid)
        db.commit()
        card = asked['items'][0]['id']
        assert [x['state'] for x in Q.listing(db, pid)['assumptions'] if x['item'] == card] == ['assumed']
        again = turn(db, pid, 'Window, again?')
        why = refused(Q.ask, db, pid, again, [dict(kind='yesno', title='will it hang by a window', instructions='Again?', assume=dict(value=False, basis='x'))], text='already assumed')
        assert card in why, why
        assert not db.execute('SELECT count(*) FROM ask_item WHERE message=?', (again,)).fetchone()[0], 'no second card'
        Q.assume(db, pid, again, [dict(kind='yesno', title='Will it hang by a window?', instructions='x', value=True, basis='a better guess')])
        reg = [x for x in Q.listing(db, pid)['assumptions'] if x['title'].lower().startswith('will it hang by a window')]
        assert len(reg) == 1 and reg[0]['item'] == card and reg[0]['assumed']['display'] == 'yes', reg
        assert not [p for p in Q.pending(db, pid) if p['title'].lower().startswith('will it hang by a window')], 'nothing new waits'
        db.rollback()


print('confirmed values: %d of 9 cases passed' % (9 - len(failed)))
sys.exit(1 if failed else 0)
