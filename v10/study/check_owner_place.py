"""check_owner_place.py (16 Dec 2026) — where the owner is (country and region) is asked only when something in the project is bought or made by
a supplier, once, and kept for every project. In a throwaway data folder (no model, no network, no worker):
  O1 nothing made yet and the processes unknown: it matters (the first batch asks it, the agent reads 'unknown'; the agent's own location
     question is taken, with its batch's reason line)
  O2 the owner answers it in their own words: the place stays unknown and it is never asked again in that project (no card, the question refused,
     the agent reads 'declined', no destinationNeeded, nothing in the definition of done). (17 Dec) Only the country and region are kept: the agent
     reads the words once, in its news, and nothing keeps them after that (no owner input, no follow-up text, no record in the database); the
     place they name, saved with the agent's destination tool, is its country and region only
  O3 a print-only project with a printer in the workshop (and the workshop's general tool list), before its CAD and after (a printed part and
     references): not asked (no card; the location question and a sourcing aim refused), the agent reads 'not needed', no destinationNeeded,
     nothing in the definition of done
  O4 it matters for a bought part, a supplier's process (laser), stock that is bought (wood, hand tools), a chosen buy concept (the agent's choice
     or the owner's pick), a brief with laser or wood, printing switched off for the project; always for the board
  O5 before any record of the person's place, the newest location question answered with a country in any project counts; words do not
  O6 asked once, kept: an answer in one project, then the next project asks nothing, refuses the question as known and reads the place
  O7 the person's place: a save with profile (Settings > Delivery, a location answer) writes the country and region only; a save without it (the
     agent's destination tool) does not; a project's own place wins, an empty one stays empty; the board keeps BOARD_SHIP_TO first
  O8 the rule only reads: no write and no transaction, even when the owner's inputs changed since the last brief version
  python3 v10/study/check_owner_place.py     exit 0 when every case passes"""
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))
os.environ.setdefault('BOARD_WORK_DATA', tempfile.mkdtemp(prefix='owner-place-'))
os.environ['BOARD_QUESTIONS_TIMER'] = 'off'
import cad_history as cad  # noqa: E402
import manufacturers as m  # noqa: E402
import projects as P  # noqa: E402
import project_brief  # noqa: E402
import project_concepts as C  # noqa: E402
import project_deliverables as D  # noqa: E402
import project_queue  # noqa: E402
import project_questions as Q  # noqa: E402
import workshop as w  # noqa: E402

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
            print('FAIL', name, '·', type(exc).__name__, str(exc)[:600])
        return fn
    return run


def refused(fn, *a, text=''):
    try:
        fn(*a)
    except ValueError as exc:
        assert text.lower() in str(exc).lower(), (text, str(exc))
        return str(exc)
    raise AssertionError('not refused' + (': ' + text if text else ''))


def project(db, name, note='A small part for the house.'):
    pid = P.create(db, name)
    P.entry(db, pid, P.uid(), 'note', note)
    db.commit()
    return pid


def turn(db, pid, text='Design it', state='pending'):
    mid, _ = project_queue.enqueue(db, pid, text, 'fixture-%d' % time.time_ns())
    db.execute('UPDATE project_message SET state=? WHERE id=?', (state, mid))
    db.commit()
    return mid


def part(name, process=None, **manufacturing):
    if process:
        manufacturing['process'] = process
    return dict(name=name, features=[dict(id='body', type='block', args=dict(width=30, depth=20, height=4))], tip=1, manufacturing=manufacturing)


def save(db, pid, **parts):
    rid = cad.rev(db, pid)[0]
    for key, definition in parts.items():
        rid = cad.commit(db, pid, dict(base=rid, component=key, message='Add ' + key, definition=definition), 'Test')
    db.commit()
    return rid


def processes(db, pid, *keys):
    """the brief's processes as the brief agent writes them (its synthesis of the owner's words)"""
    mid = turn(db, pid, 'Brief', 'done')
    version = db.execute('SELECT version FROM brief_turn WHERE message=?', (mid,)).fetchone()[0]
    found = [dict(process=k, text='I have one', sources=[]) for k in keys]
    db.execute('UPDATE brief_version SET synthesis=? WHERE project=? AND version=?',
               (json.dumps(dict(requirements=[], open=[], missing=[], processes=found)), pid, version))
    db.commit()


def gate_rows(db, pid):
    return D.check_questions(db, pid)['rows']


SCREW = dict(manufacturer='Bossard', mpn='BN 610 M4x10', catalog='https://www.bossard.com/eshop/')


@case('O1 nothing made yet and the processes unknown: it matters (the first batch asks it, the agent reads "unknown"; its own location question '
      'is taken with its reason line)')
def o1():
    with P.database() as db:
        pid = project(db, 'Drawer knob')
        mid = turn(db, pid)
        assert m.sourcing_needed(db, pid) is True
        got = Q.ask(db, pid, mid, [dict(kind='yesno', title='Round knob?', instructions='Round or square?')])
        assert got['added'] == ['location'], got
        assert str(Q.turn_context(db, pid, mid)['destination']).startswith('unknown'), 'the agent reads: ask it'
        other = project(db, 'Drawer pull')          # (the agent's own location question, allowed here, keeps its batch's reason line)
        got = Q.ask(db, other, turn(db, other), [dict(kind='location')], why='Picks the shops that deliver to you')
        assert db.execute('SELECT why FROM ask_batch WHERE id=?', (got['batch'],)).fetchone()[0] == 'Picks the shops that deliver to you', got
        db.rollback()


def holds(db, text):
    """the tables of the database where this text is still kept"""
    tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    return [t for t in tables if any(text in json.dumps(list(r), default=str, ensure_ascii=False) for r in db.execute('SELECT * FROM "%s"' % t))]


@case('O2 an answer in words instead of a place: only the country and region are kept (the agent reads the words once); never asked again here')
def o2():
    with P.database() as db:
        pid = project(db, 'Lamp bracket')
        save(db, pid, screw=part('Screw M4x10', purchase=SCREW))
        mid = turn(db, pid, state='done')
        got = Q.ask(db, pid, mid, [dict(kind='yesno', title='Ceiling lamp?', instructions='Ceiling or wall?')])
        assert got['added'] == ['location'], got
        db.commit()
        loc = next(i['id'] for i in got['items'] if i['kind'] == 'location')
        lamp = next(i['id'] for i in got['items'] if i['kind'] == 'yesno')
        words = 'Near the coast, in the north'
        said = Q.respond(db, pid, dict(id=loc, revision=0, other=words))
        Q.answer(db, pid, dict(id=lamp, revision=0, answer=dict(yes=True)))          # (its batch is READY: its answers go to the agent)
        db.commit()
        assert said['state'] == 'answered' and said['display'] == Q.PLACE_IN_WORDS, said
        assert not m.location(db, pid)[1]['country'] and m.person(db) == {}, 'words are no place'
        assert Q.place_declined(db, pid) == 'words'
        assert not any(words in s['text'] for s in project_brief.sources(db, pid)), 'no owner input holds the words'
        follow = Q.ensure_followup(pid)
        text = db.execute('SELECT text FROM project_message WHERE id=?', (follow,)).fetchone()[0]
        assert words not in text and 'Where will you buy and use this? = %s' % Q.PLACE_IN_WORDS in text, 'the follow-up shown in the chat: ' + text
        news = Q.turn_context(db, pid, follow)['news']
        db.commit()
        assert '"%s"' % words in news and 'save its country and region with the destination tool' in news, 'the agent reads them once: ' + news
        assert holds(db, words) == [], 'then nothing keeps them: %s' % holds(db, words)
        assert json.loads(db.execute('SELECT answer FROM ask_item WHERE id=?', (loc,)).fetchone()[0]) == dict(other='', display=Q.PLACE_IN_WORDS)
        later = turn(db, pid, 'Again')
        ctx = Q.turn_context(db, pid, later)
        assert not ctx['news'] and words not in json.dumps(ctx, ensure_ascii=False), 'once: a later turn reads nothing of them'
        assert ctx['destination'].startswith('declined') and 'save its country and region with the destination tool' in ctx['destination'], ctx['destination']
        assert Q.ask(db, pid, later, [dict(kind='text', title='Lamp model', instructions='Which lamp?')])['added'] == [], 'no second card'
        refused(Q.ask, db, pid, later, [dict(kind='location')], text='only the country and region are kept')
        refused(Q.ask, db, pid, later, [dict(kind='location', title='Your country?')], text='save its country and region with the destination tool')
        assert m.context(db, pid)['destinationNeeded'] is None
        assert not any('destination is unknown' in r for r in gate_rows(db, pid)), gate_rows(db, pid)
        # the agent saves the place the words name with its destination tool: its country and region only, and, as the person said it and
        # no place is known for every project yet, kept for every project too (asked once)
        m.agent_destination(db, pid, dict(version=m.location(db, pid)[0], country='ES', subdivision='ES-CT'))
        assert w.config(db, 'ship-to/' + pid, None)[1] == dict(buyerType='unspecified', country='ES', subdivision='ES-CT', postcode='')
        assert m.person(db) == dict(country='ES', subdivision='ES-CT'), 'a place the person gave in words is kept for every project: %s' % m.person(db)
        assert Q.turn_context(db, pid, later)['destination'] == dict(country='ES', subdivision='ES-CT')
        refused(Q.ask, db, pid, later, [dict(kind='location')], text='Known: the owner is in ES · ES-CT')
        assert holds(db, words) == [], holds(db, words)
        db.rollback()
        db.execute('DELETE FROM workshop_config WHERE id=?', (m.PERSON,))          # (the place saved for every project above: the later cases start without one)
        db.commit()


def print_only(db, pid, stage):
    mid = turn(db, pid)
    assert m.sourcing_needed(db, pid) is False, stage
    got = Q.ask(db, pid, mid, [dict(kind='yesno', title='Two cables?', instructions='One or two?')])
    assert got['added'] == [], (stage, got)
    refused(Q.ask, db, pid, mid, [dict(kind='location')], text='Not asked: nothing in this project is bought or made by a supplier')
    refused(Q.ask, db, pid, mid, [dict(aim='quantity')], text='sourcing aims rank suppliers')
    destination = Q.turn_context(db, pid, mid)['destination']
    assert str(destination).startswith('not needed'), (stage, destination)
    assert m.context(db, pid)['destinationNeeded'] is None, stage
    assert not any('destination is unknown' in r for r in gate_rows(db, pid)), (stage, gate_rows(db, pid))
    db.rollback()


@case('O3 a print-only project with a printer in the workshop, before its CAD and after: not asked, "not needed", no destinationNeeded, no gate row')
def o3():
    with P.database() as db:
        w.schema(db)
        w.save(db, 'machine/printer-1', 0, dict(name='Workshop printer'))
        w.save(db, 'tools', 0, dict(items=['Cordless drill', 'Hand saw', 'Wood router']))          # (the general tool list: the same for every project)
        pid = project(db, 'Cable clip', 'A printed clip for the desk cables.')
        print_only(db, pid, 'before its CAD')
        save(db, pid, clip=part('Cable clip', 'FDM printing, PETG', material='PETG', print=dict(face='-Z', preset='Functional', reason='Clip load along the layers')),
             desk=dict(part('Desk edge (reference)'), role='reference'), cable=dict(part('Cable bundle (reference)'), role='reference'))
        print_only(db, pid, 'after its CAD: a printed part and references')


@case('O4 it matters for a bought part, a laser part, bought stock (wood, hand tools), a buy concept (the agent\'s or the owner\'s pick), a brief '
      'with laser or wood, printing switched off; always for the board')
def o4():
    with P.database() as db:
        made = dict(bought=part('Screw M3x8', purchase=SCREW), laser=part('Plate', 'Laser cutting', material='EN AW-5754-H111 3 mm'),
                    wood=part('Shelf board', 'Plywood 12 mm, cut to size'), hand=part('Bar', 'Hand-cut and drilled from 3 mm aluminium sheet'))
        for name, definition in made.items():
            pid = project(db, 'Needs ' + name)
            save(db, pid, thing=definition)
            assert m.sourcing_needed(db, pid) is True, name
        # the concept: the agent's buy choice, or the owner's pick of it in the concept's choice question
        pid = project(db, 'Camera clamp')
        mid = turn(db, pid)
        assert m.sourcing_needed(db, pid) is False, 'a printer in the workshop, nothing made yet'
        C.record(db, pid, mid, C.EXAMPLE)
        db.commit()
        assert m.sourcing_needed(db, pid) is True, "the agent's buy concept"
        pid = project(db, 'Desk clamp')
        mid = turn(db, pid)
        C.record(db, pid, mid, dict(C.EXAMPLE, chosen='single', why='Printed in an hour', askOwner=True))
        db.commit()
        assert m.sourcing_needed(db, pid) is False, 'the agent recommends the printed one'
        card = C.latest(db, pid)['question']
        Q.answer(db, pid, dict(id=card, revision=0, answer=dict(choice='SmallRig desk clamp 1/4-20')))
        db.commit()
        assert m.sourcing_needed(db, pid) is True, 'the owner picked buying'
        # the brief's processes
        for key in ('laser', 'wood'):
            pid = project(db, 'Brief ' + key)
            processes(db, pid, 'fdm', key)
            assert m.sourcing_needed(db, pid) is True, key
        pid = project(db, 'Brief print')
        processes(db, pid, 'fdm')
        assert m.sourcing_needed(db, pid) is False, 'printing only'
        m.save_method(db, pid, dict(version=m.methods(db, pid)['version'], off='printing'))
        db.commit()
        assert m.sourcing_needed(db, pid) is True, 'printing switched off: no process left'
        assert m.sourcing_needed(db, P.BOARD) is True


@case("O5 before any record of the person's place, the newest location answered with a country in any project counts; words do not")
def o5():
    with P.database() as db:
        assert m.person(db) == {}, 'nothing known yet'
        pid = project(db, 'Earlier answers')
        t = time.time()
        for answer, at in ((dict(country='ES', region='ES-CT', display='ES · ES-CT'), t - 100), (dict(other='Somewhere warm', display='Somewhere warm'), t - 10)):
            db.execute("INSERT INTO ask_item(id,project,batch,kind,title,instructions,answer,answered,created) VALUES(?,?,NULL,'location',?,?,?,?,?)",
                       (P.uid(), pid, Q.LOCATION_TITLE, Q.LOCATION_TEXT, json.dumps(answer), at, at))
        assert m.person(db) == dict(country='ES', subdivision='ES-CT'), m.person(db)
        fresh = P.create(db, 'Next project')
        assert m.location(db, fresh) == (0, dict(buyerType='unspecified', country='ES', subdivision='ES-CT', postcode='')), m.location(db, fresh)
        db.rollback()


@case('O6 asked once, kept: an answer in one project; the next project asks nothing, refuses the question as known and reads the place')
def o6():
    with P.database() as db:
        first = project(db, 'Coat hook')
        save(db, first, screw=part('Screw 4x30', purchase=SCREW))
        mid = turn(db, first)
        got = Q.ask(db, first, mid, [dict(kind='yesno', title='Two hooks?', instructions='One or two?')])
        assert got['added'] == ['location'], got
        loc = next(i['id'] for i in got['items'] if i['kind'] == 'location')
        Q.answer(db, first, dict(id=loc, revision=0, answer=dict(country='DE', region='DE-BY')))
        db.commit()
        assert w.config(db, m.PERSON, None)[1] == dict(country='DE', subdivision='DE-BY'), "the person's place: the country and region"
        second = project(db, 'Key rack')
        save(db, second, screw=part('Screw 4x30', purchase=SCREW))
        later = turn(db, second)
        assert Q.ask(db, second, later, [dict(kind='yesno', title='Six keys?', instructions='How many keys?')])['added'] == [], 'known: not asked again'
        refused(Q.ask, db, second, later, [dict(kind='location')], text='Known: the owner is in DE · DE-BY')
        assert Q.turn_context(db, second, later)['destination'] == dict(country='DE', subdivision='DE-BY')
        assert m.context(db, second)['destinationNeeded'] is None
        db.rollback()


@case("O7 profile writes the person's place (country and region only), a save without it does not; its own place wins, an empty one stays; "
      "the board keeps BOARD_SHIP_TO")
def o7():
    with P.database() as db:
        a = project(db, 'Settings save')
        saved = m.save_destination(db, a, dict(version=m.location(db, a)[0], country='NL', subdivision='', postcode='1011 AB', buyerType='business', profile=True))
        assert saved == dict(country='NL', subdivision='', postcode='1011 AB', buyerType='business'), saved
        assert w.config(db, m.PERSON, None)[1] == dict(country='NL', subdivision=''), "the person: the country and region only"
        b = project(db, 'No place of its own')
        assert m.location(db, b) == (0, dict(buyerType='unspecified', country='NL', subdivision='', postcode='')), m.location(db, b)
        c = project(db, 'Agent destination')
        m.agent_destination(db, c, dict(version=0, country='FR', profile=True))          # (the agent's tool: its profile is dropped)
        assert w.config(db, m.PERSON, None)[1]['country'] == 'NL' and m.location(db, c)[1]['country'] == 'FR', 'its own place wins'
        e = project(db, 'Empty place')
        w.save(db, 'ship-to/' + e, 0, m.destination({}))
        assert m.location(db, e)[1]['country'] == '', 'an empty place of its own stays empty'
        with mock.patch.dict(os.environ, BOARD_SHIP_TO='US'):
            assert m.location(db, P.BOARD)[1]['country'] == 'US', 'the board: BOARD_SHIP_TO first'
        with mock.patch.dict(os.environ, BOARD_SHIP_TO=''):
            assert m.location(db, P.BOARD)[1]['country'] == 'NL', "without it, the person's place"


@case("O8 the rule only reads: no write and no transaction, even when the owner's inputs changed since the last brief version")
def o8():
    with P.database() as db:
        pid = project(db, 'Read only', 'Laser-cut or printed, whichever is simpler.')
        processes(db, pid, 'fdm', 'laser')
        project_brief.remember(db, pid, 'answer', 'answer:fixture:1', dict(question='fixture', title='Colour', kind='text', answer=dict(text='red'), text='Colour: red'))
        db.commit()
        assert P.would_write(db, project_brief.snapshot, pid), "the owner's inputs changed since the last brief version: a snapshot would write"
        before = db.total_changes
        assert m.sourcing_needed(db, pid) is True and db.total_changes == before and not db.in_transaction
        for read in (m.sourcing_needed, Q.destination_needed, Q.place_status, m.context):
            assert not P.would_write(db, read, pid), read.__name__ + ' wrote'


print('owner place: %d of 8 cases passed' % (8 - len(failed)))
sys.exit(1 if failed else 0)
