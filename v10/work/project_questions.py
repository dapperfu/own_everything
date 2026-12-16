"""Typed questions with a deadline (9 Dec 2026): a project agent asks the owner FIRST, in one batch, and keeps researching.

Kinds: number (the measurement card: units, photo points; its row lives in the question table so readings, calculations and the
BOM keep working), choice, yesno, text, photo (the owner uploads one) and location (country and region only: nothing more personal
is stored; it also sets the project's delivery destination). Each batch has a deadline (default 30 min: the project's Settings, or
the agent's deadlineMin, or the owner's change on the card). A batch is READY when every item is answered, when the owner presses
SEND (partial answers) or when its deadline passes. Unanswered items then become ASSUMED: the agent's researched fallback with its
source, or a value the next turn researches and records. ASSUMED values stay in the assumptions register, answerable; a late answer
starts a recheck turn.

Answers reach a running turn in its next tool result (news); when no turn runs, a READY batch or a late answer queues one follow-up
turn (ensure_followup). A detached timer per batch (python3 project_questions.py timer <project> <batch>) fires the deadline; the
dashboard's reads also expire overdue batches, and project_queue.resume re-arms the timers when the server starts.
(12 Dec) An answer the owner gave is CONFIRMED and final: the same question (its kind and title, a choice
also its options) is never asked again (a batch, a measurement card, the console's request) and never recorded as ASSUMED; a card asked
twice takes that one answer (settle: at every read, at the deadline and with each answer) instead of waiting or becoming ASSUMED, and an
ASSUMED value recorded twice counts once. Only the owner changes a confirmed value (Edit). The agent reads them in turn.questions.confirmed
and in {"list": true}.
Tables (projects index.sqlite): ask_batch, ask_item, ask_same (a card that took the owner's answer to its twin). Settings:
workspaces/<project>/work/questions.json {deadlineMin}."""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import math
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
import time

import common as W
import projects as P
import project_measurements as quantities

KINDS = ('number', 'choice', 'yesno', 'text', 'photo', 'location')
DEFAULT_DEADLINE_MIN = 30
MIN_DEADLINE_MIN, MAX_DEADLINE_MIN = 2, 7 * 24 * 60
MAX_PER_BATCH = 5
READY = ('answered', 'sent', 'expired')
SCHEMA = '''
CREATE TABLE IF NOT EXISTS ask_batch(id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES project(id), message INTEGER,
 created REAL NOT NULL, deadline REAL NOT NULL, why TEXT NOT NULL DEFAULT '', blocking INTEGER NOT NULL DEFAULT 1,
 state TEXT NOT NULL DEFAULT 'open', ready REAL, delivered INTEGER, sent_by TEXT);
CREATE INDEX IF NOT EXISTS ask_batch_project ON ask_batch(project,state);
CREATE TABLE IF NOT EXISTS ask_item(id TEXT PRIMARY KEY, project TEXT NOT NULL REFERENCES project(id), batch TEXT REFERENCES ask_batch(id),
 kind TEXT NOT NULL, title TEXT NOT NULL, instructions TEXT NOT NULL DEFAULT '', options TEXT, photo TEXT, question TEXT,
 purpose TEXT, fallback TEXT, answer TEXT, revision INTEGER NOT NULL DEFAULT 0, answered REAL, assumed TEXT,
 delivered INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL, message INTEGER);
CREATE INDEX IF NOT EXISTS ask_item_project ON ask_item(project,batch);
CREATE TABLE IF NOT EXISTS ask_same(id TEXT PRIMARY KEY, project TEXT NOT NULL, same_as TEXT NOT NULL, at REAL NOT NULL);
'''
LOCATION_TITLE = 'Where will you buy and use this?'
LOCATION_TEXT = ('Your country, and your region if prices or shipping differ there. Only these are stored: they pick the shops '
                 'and the delivered prices.')
EU = set('AT BE BG HR CY CZ DK EE FI FR DE GR HU IE IT LV LT LU MT NL PL PT RO SK SI ES SE'.split())


def ensure(db):
    P.create_missing(db, SCHEMA)          # (16 Dec) only what is missing: no write, and no write lock, when the tables are there


def frame_photo(db, pid, frame):
    """(14 Dec: a measurement asked on a video frame) a frame of the owner's video as a question's picture -> (its JPEG, its name, its type);
    save_picture keeps it once the item is accepted (entry kind 'frame': served like a picture, never one of the brief's inputs, deleted with the
    project). (14 Dec, after review) the frame alone, as recorded (project_render.full_frame): never project_media.visual, which also runs the
    video's speech transcript (up to 180 s) for nothing."""
    if not isinstance(frame, dict) or not isinstance(frame.get('entry'), str) or type(frame.get('seconds')) not in (int, float):
        raise ValueError('frame: {"entry": a video of this project (its entry id), "seconds": the time of the frame}.')
    row = db.execute("SELECT mime FROM entry WHERE id=? AND project=? AND kind='media' AND mime LIKE 'video/%'", (frame['entry'], pid)).fetchone()
    if row is None:
        raise ValueError('frame: a video of this project (its entry id).')
    seconds = float(frame['seconds'])
    if not math.isfinite(seconds) or not 0 <= seconds <= 86400:
        raise ValueError('frame: "seconds", the time of the frame in that video.')
    import tempfile
    import project_render
    with tempfile.TemporaryDirectory() as tmp:
        output = Path(tmp) / 'frame.jpg'
        try:
            project_render.full_frame(P.ROOT / 'media' / frame['entry'], row['mime'], seconds, output)
            data = output.read_bytes()
        except ValueError as exc:
            raise ValueError('frame: ' + str(exc)) from None
        except (OSError, subprocess.SubprocessError):          # (a decoder that timed out or is missing)
            data = b''
    if not data:
        raise ValueError('frame: no picture at %s s of that video: choose another time.' % frame['seconds'])
    return data, 'frame-%.1fs.jpg' % seconds, 'image/jpeg'


def render_photo(db, pid, ident, points=None):
    """(14 Dec: a measurement asked on a picture of the 3D model) a render of the model (the render tool's id) as the question's picture (kept by
    save_picture, like a video frame); points: model points in mm, projected onto it exactly (project_render.marks). Returns ((its PNG, its name,
    its type), the marks as fractions or None)."""
    import project_render
    marked, png = project_render.marks(pid, ident, points)
    return (png.read_bytes(), ident + '.png', 'image/png'), marked


def save_picture(db, pid, spec, made):
    """(14 Dec, after review) the picture of an ACCEPTED item (clean_item's frame or render) kept now: its file and its entry (kind 'frame'), the
    item's photo. A refused item, a refused batch or a retry keeps none, so no file is left that projects.delete cannot find (it removes the files
    of entries only). made: the files written in this call (pictures removes them if anything after fails; the rollback removes their entries)."""
    picture = spec.pop('picture', None)
    if picture is None:
        return
    data, name, mime = picture
    eid = P.uid()
    path = P.ROOT / 'media' / eid
    path.parent.mkdir(parents=True, exist_ok=True)
    made.append(path)
    path.write_bytes(data)
    P.entry(db, pid, eid, 'frame', name, mime, len(data))
    spec['photo'] = eid


@contextmanager
def pictures():
    """the files save_picture writes in one ask or assume: removed again when that call fails after them"""
    made = []
    try:
        yield made
    except BaseException:
        for path in made:
            path.unlink(missing_ok=True)
        raise


def now():
    return time.time()


# ---------------------------------------------------------------- settings and the change marker
def work_folder(pid):
    folder = P.ROOT / 'workspaces' / pid / 'work'
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def settings(pid):
    try:
        data = json.loads((work_folder(pid) / 'questions.json').read_text())
    except (OSError, ValueError):
        data = {}
    minutes = data.get('deadlineMin') if isinstance(data, dict) else None
    ok = type(minutes) is int and MIN_DEADLINE_MIN <= minutes <= MAX_DEADLINE_MIN
    return dict(deadlineMin=minutes if ok else DEFAULT_DEADLINE_MIN)


def set_settings(pid, data):
    minutes = (data or {}).get('deadlineMin')
    if type(minutes) is not int or not MIN_DEADLINE_MIN <= minutes <= MAX_DEADLINE_MIN:
        raise ValueError(f'deadlineMin: whole minutes from {MIN_DEADLINE_MIN} to {MAX_DEADLINE_MIN}.')
    W._write_json(str(work_folder(pid) / 'questions.json'), dict(deadlineMin=minutes, changed=round(now(), 1)))
    touch(pid)
    return settings(pid)


def marker():
    return P.ROOT / 'questions.sig'


def touch(pid=None):
    """every change of any project's questions moves this file's time (the dashboard's stream and the running turn's news read it)"""
    try:
        P.ROOT.mkdir(parents=True, exist_ok=True)
        marker().write_text(f'{now():.6f} {pid or ""}')
    except OSError:
        pass


def signature():
    try:
        return marker().stat().st_mtime_ns
    except OSError:
        return None


# ---------------------------------------------------------------- what an item may be
def https(url, label):
    url = P.clean(url, 1600, label)
    if not re.match(r'^https://[^\s/]+\.[^\s]+$', url):
        raise ValueError(label + ': a public https URL.')
    return url


def location_value(value):
    """'ES', 'ES-CT', {country, region} -> {country, region} (ISO 3166: nothing more personal)"""
    if isinstance(value, str):
        value = value.strip().upper()
        value = dict(country=value[:2], region=value if '-' in value else '')
    if not isinstance(value, dict) or set(value) - {'country', 'region'}:
        raise ValueError('A location is {country, region}: an ISO country code such as ES, and optionally a region such as ES-CT. Nothing else is stored.')
    country = str(value.get('country') or '').strip().upper()
    region = str(value.get('region') or '').strip().upper()
    try:
        from manufacturers import COUNTRIES
    except Exception:          # (a checkout without the sourcing module: the shape is still checked)
        COUNTRIES = None
    if not re.fullmatch(r'[A-Z]{2}', country) or (COUNTRIES is not None and country not in COUNTRIES):
        raise ValueError('Choose a country (an ISO code such as ES, DE or US).')
    if region and (not re.fullmatch(r'[A-Z]{2}-[A-Z0-9]{1,3}', region) or not region.startswith(country + '-')):
        raise ValueError('A region is an ISO code of that country, such as ' + country + '-XX, or empty.')
    return dict(country=country, region=region)


def check_fallback(kind, raw, spec):
    """the agent's researched fallback for an unanswered item: {value, unit (number), source (https), basis}"""
    if raw in (None, {}):
        return None
    if not isinstance(raw, dict) or set(raw) - {'value', 'unit', 'source', 'basis'}:
        raise ValueError('assume: {value, unit (number only), source (https URL) and basis (why this value)}.')
    basis = P.clean(raw.get('basis'), 360, 'the basis of the assumed value (why this value)')
    source = https(raw['source'], 'assume.source') if raw.get('source') else ''
    value = raw.get('value')
    out = dict(basis=basis, source=source)
    if kind == 'number':
        quantity = quantities.spec(spec['guide'])
        unit = raw.get('unit') or spec.get('unit') or quantity['units'][0]
        quantities.validate_value(value, unit, quantity)
        out.update(value=value, unit=unit)
    elif kind == 'choice':
        if value not in spec['options']:
            raise ValueError('assume.value: one of the options.')
        out['value'] = value
    elif kind == 'yesno':
        if type(value) is not bool:
            raise ValueError('assume.value: true or false.')
        out['value'] = value
    elif kind == 'location':
        out['value'] = location_value(value)
    else:
        out['value'] = P.clean(value, 500, 'the assumed value')
    out['display'] = display(kind, out['value'], out.get('unit'))
    return out


def clean_item(db, pid, raw):
    if not isinstance(raw, dict):
        raise ValueError('Each question is an object with kind, title and instructions.')
    aim = raw.get('aim')
    if aim is not None:          # (11 Dec 22:10) a sourcing aim the brief left open (supplier_catalog.AIMS): its card, the answer becomes the aim
        import supplier_catalog
        if aim not in supplier_catalog.AIMS:
            raise ValueError('aim: one of ' + ', '.join(supplier_catalog.AIMS) + '.')
        raw = dict(supplier_catalog.question(aim), **{k: v for k, v in raw.items() if k in ('instructions', 'assume')})
    kind = raw.get('kind')
    if kind not in KINDS:
        raise ValueError('kind: ' + ', '.join(KINDS) + '.')
    allowed = {'kind', 'title', 'instructions', 'photo', 'frame', 'render', 'assume', 'aim'} | {
        'number': {'guide', 'unit', 'points', 'marks'}, 'choice': {'options'}, 'location': {'purpose'}}.get(kind, set())
    if set(raw) - allowed:
        raise ValueError(kind + ' question: unknown fields ' + ', '.join(sorted(set(raw) - allowed)) + '. Allowed: ' + ', '.join(sorted(allowed)) + '.')
    title = raw.get('title') or (LOCATION_TITLE if kind == 'location' else None)
    words = raw.get('instructions') or (LOCATION_TEXT if kind == 'location' else None)
    if sum(raw.get(k) is not None for k in ('photo', 'frame', 'render')) > 1:
        raise ValueError('one picture: photo, frame or render.')
    if raw.get('marks') is not None and (raw.get('render') is None or raw.get('points') is not None):
        raise ValueError('marks are points of the model on a render: give render, and no points.')
    # (14 Dec) the picture explains: a question with its picture may have no words beyond its title
    spec = dict(kind=kind, title=P.clean(title, 160, 'a question title'),
                instructions='' if not words and (raw.get('photo') or raw.get('frame') or raw.get('render')) else P.clean(words, 2000, 'short instructions for the owner'))
    photo, marked, picture = raw.get('photo'), None, None
    if raw.get('frame') is not None:          # (14 Dec: a frame of the owner's video as the question's picture: frame_photo)
        picture = frame_photo(db, pid, raw['frame'])
    if raw.get('render') is not None:          # (14 Dec: a render of the model as the question's picture, its marks drawn exactly: render_photo)
        picture, marked = render_photo(db, pid, raw['render'], raw.get('marks'))
    if photo is not None:
        if not isinstance(photo, str) or not db.execute("SELECT 1 FROM entry WHERE id=? AND project=? AND mime LIKE 'image/%'", (photo, pid)).fetchone():
            raise ValueError('photo: an image of this project (its entry id).')
        spec['photo'] = photo
    if picture is not None:          # (14 Dec, after review) checked, not kept yet: save_picture keeps it once the item and its batch are accepted
        spec['picture'] = picture
    if kind == 'number':
        quantity = quantities.spec(raw.get('guide'))
        unit = raw.get('unit') or quantity['units'][0]
        if unit not in quantity['units']:
            raise ValueError('unit for ' + quantity['title'].lower() + ': ' + ', '.join(quantity['units']) + '.')
        spec.update(guide=raw['guide'], unit=unit, points=raw.get('points') if marked is None else marked)
        if spec['points'] is not None or photo is not None or picture is not None:
            if photo is None and picture is None:
                raise ValueError('points mark a project photo: give photo too.')
            try:
                quantities.validate_points(quantity['kind'], spec['points'])
            except ValueError:
                if marked is None:
                    raise
                # (14 Dec, after review) a render's marks are refused in their own format (nested 3D points in mm), not the photo's flat fractions
                counts = {'length': (2,), 'mass': (1,), 'friction': (1,), 'force': (1, 2), 'angle': (1, 3)}[quantity['kind']]
                raise ValueError('marks for a %s: %s point(s) of the model, nested [[x1, y1, z1], [x2, y2, z2]] in mm (the frame of that render), '
                                 'apart from each other.' % (quantity['kind'], ' or '.join(map(str, counts)))) from None
    if kind == 'choice':
        options = raw.get('options')
        if not isinstance(options, list) or not 2 <= len(options) <= 8:
            raise ValueError('choice: 2 to 8 options.')
        options = [P.clean(o, 120, 'an option') for o in options]
        if len({o.casefold() for o in options}) != len(options):
            raise ValueError('choice: distinct options.')
        spec['options'] = options
    if kind == 'location':
        spec['purpose'] = 'destination'
    if aim is not None:
        spec['purpose'] = 'aim:' + aim
    spec['fallback'] = check_fallback(kind, raw.get('assume'), spec)
    return spec


def display(kind, value, unit=None):
    if value is None:
        return ''
    if kind == 'number':
        return quantities.display(value, unit)
    if kind == 'yesno':
        return 'yes' if value else 'no'
    if kind == 'location':
        value = value if isinstance(value, dict) else location_value(value)
        return value['country'] + (' · ' + value['region'] if value.get('region') else '')
    if kind == 'photo' and isinstance(value, dict):
        return 'photo · ' + str(value.get('name') or value.get('entry'))
    return str(value)


def destination_needed(db, pid):
    """True while the project's delivery country is unknown: the regional sourcing's manufacturers.destination_needed(dest) on the
    destination saved for this project (None once the country is known, else what to ask)"""
    if pid == P.BOARD:
        return False
    try:
        import manufacturers
        _, dest = manufacturers.location(db, pid)
    except Exception:
        return False
    signal = getattr(manufacturers, 'destination_needed', None)
    return bool(signal(dest)) if callable(signal) else not (dest or {}).get('country')


# ---------------------------------------------------------------- (12 Dec, D9) a confirmed value is final
def ident(kind, title, options=None):
    """what makes two questions the same one: the kind and the title (case, spacing and end marks aside); a choice also its options
    (a concept's 'Which solution do you prefer?' with other solutions is another question)"""
    plain = lambda t: ' '.join(str(t or '').casefold().split()).strip(' ?.:!')
    key = (kind, plain(title))
    return key + (tuple(sorted(plain(o) for o in options or ())),) if kind == 'choice' else key


def confirmed(db, pid):
    """every answer the owner gave in this project, the newest per question: a measurement's value or a typed answer
    -> {ident: {id, kind, title, display, at, value and unit (a number) or answer (a typed one)}}"""
    ensure(db)
    copies = {r[0] for r in db.execute('SELECT id FROM ask_same WHERE project=?', (pid,))}
    stamps = {}
    try:
        for r in db.execute("SELECT source,created FROM brief_input WHERE project=? AND kind='measurement'", (pid,)):
            parts = r['source'].split(':')
            if len(parts) == 3:
                stamps[parts[1]] = max(stamps.get(parts[1], 0), r['created'] or 0)
    except sqlite3.OperationalError:          # (a database before the owner inputs existed)
        pass
    found, place = {}, []

    def keep(key, item):
        if key not in found or item['at'] >= found[key]['at']:
            found[key] = item
    for q in db.execute('SELECT id,title,value,answer_unit,created FROM question WHERE project=? AND value IS NOT NULL', (pid,)):
        if q['id'] not in copies:
            keep(ident('number', q['title']), dict(id=q['id'], kind='number', title=q['title'], value=q['value'], unit=q['answer_unit'],
                                                   display=quantities.display(q['value'], q['answer_unit']), at=stamps.get(q['id']) or q['created']))
    for r in db.execute("SELECT * FROM ask_item WHERE project=? AND kind<>'number' AND answer IS NOT NULL AND answered IS NOT NULL", (pid,)):
        if r['id'] not in copies:
            answer = json.loads(r['answer'])
            key = ident(r['kind'], r['title'], json.loads(r['options']) if r['options'] else None)
            keep(key, dict(id=r['id'], kind=r['kind'], title=r['title'], answer=answer, display=answer.get('display'), at=r['answered']))
            if r['kind'] == 'location':
                place.append(key)
    if place and destination_needed(db, pid):          # (the delivery country, changed later: unknown again, so it is asked again)
        for key in place:
            found.pop(key, None)
    return found


def confirmed_list(db, pid):
    """the owner's confirmed answers as the agent reads them: final, never asked again"""
    return sorted((dict(id=c['id'], kind=c['kind'], title=c['title'], value=c['display']) for c in confirmed(db, pid).values()),
                  key=lambda c: c['title'].casefold())


def refuse_again(db, pid, kind, title, options=None, final=None):
    """a question that may not be asked (again): one the owner confirmed, or a measurement card that already waits for the owner or holds an
    ASSUMED value (it counts once until confirmed)"""
    key = ident(kind, title, options)
    final = confirmed(db, pid) if final is None else final
    c = final.get(key)
    if not c:          # (12 Dec, the re-check) the same title asked as another kind is the same fact: a confirmed number is not asked again as text
        c = next((v for k, v in final.items() if k[1] == key[1] and k[0] != kind and not (k[0] == 'choice' and kind == 'choice')), None)
    if c:
        raise ValueError('Confirmed by the owner: %s = %s [id %s]. A confirmed value is final: use it; never ask it again or record it as '
                         'ASSUMED. Only the owner changes it. A different fact needs a title that says what differs.' % (c['title'], c['display'], c['id']))
    if kind != 'number':          # (a typed question too: the same one already ASSUMED at its deadline, or still open, is never a second card)
        for r in db.execute('SELECT * FROM ask_item WHERE project=? AND kind=? AND answered IS NULL', (pid, kind)).fetchall():
            if ident(r['kind'], r['title'], json.loads(r['options']) if r['options'] else None) != key:
                continue
            if r['assumed']:
                raise ValueError('Already ASSUMED: %s [id %s]. It counts once and stays answerable until the owner confirms it: record a better '
                                 'value with {"assume":[{"id":"%s", ...}]} instead of asking again.' % (r['title'], r['id'], r['id']))
            raise ValueError("Already asked and open: %s [id %s]: it waits for the owner's answer." % (r['title'], r['id']))
        return
    for q in db.execute('SELECT id,title FROM question WHERE project=? AND value IS NULL', (pid,)).fetchall():
        if ident('number', q['title']) != key:
            continue
        row = db.execute('SELECT assumed FROM ask_item WHERE project=? AND question=?', (pid, q['id'])).fetchone()
        if row and row['assumed']:
            raise ValueError('Already ASSUMED: %s [id %s]. It counts once and stays answerable until the owner confirms it: record a better '
                             'value with {"assume":[{"id":"%s", ...}]} instead of asking again.' % (q['title'], q['id'], q['id']))
        raise ValueError("Already asked and open: %s [id %s]: it waits for the owner's answer." % (q['title'], q['id']))


def same_open(db, pid, spec):
    """the unanswered item (open or ASSUMED) that asks this same question, by its public id, or None"""
    key = ident(spec['kind'], spec['title'], spec.get('options'))
    for r in db.execute('SELECT * FROM ask_item WHERE project=? AND kind=? AND answered IS NULL', (pid, spec['kind'])).fetchall():
        if ident(r['kind'], r['title'], json.loads(r['options']) if r['options'] else None) == key and public_item(db, r)['state'] != 'answered':
            return r['question'] or r['id']
    return None


def settle(db, pid=None):
    """a card asked again before the owner's answer reached it (twins asked before this rule, or the console and a batch asking the same
    thing) takes the confirmed answer at once: it never waits for a second answer or becomes ASSUMED at its deadline. Marked as told (the
    agent reads the confirmed list); a batch it completes is READY; after the owner's Edit it follows the new value (follow). -> the ids settled"""
    ensure(db)
    pids = [pid] if pid else [r[0] for r in db.execute('SELECT project FROM question WHERE value IS NULL UNION SELECT project FROM ask_item WHERE answered IS NULL '
                                                       'UNION SELECT project FROM ask_same')]
    done = []
    for p in pids:
        final = confirmed(db, p)
        if not final:
            continue
        mine = len(done)
        for q in db.execute('SELECT id,title FROM question WHERE project=? AND value IS NULL', (p,)).fetchall():
            c = final.get(ident('number', q['title']))
            if not c:
                continue
            db.execute('UPDATE question SET value=?,answer_unit=?,revision=revision+1 WHERE id=? AND value IS NULL', (c['value'], c['unit'], q['id']))
            db.execute('INSERT OR REPLACE INTO ask_same(id,project,same_as,at) VALUES(?,?,?,?)', (q['id'], p, c['id'], now()))
            row = db.execute('SELECT id,batch FROM ask_item WHERE project=? AND question=?', (p, q['id'])).fetchone()
            if row:
                revision = db.execute('SELECT revision FROM question WHERE id=?', (q['id'],)).fetchone()[0]
                db.execute('UPDATE ask_item SET answered=?,delivered=? WHERE id=?', (now(), revision, row['id']))
                mark_ready(db, row['batch'])
            done.append(q['id'])
        for r in db.execute("SELECT * FROM ask_item WHERE project=? AND kind<>'number' AND answered IS NULL", (p,)).fetchall():
            c = final.get(ident(r['kind'], r['title'], json.loads(r['options']) if r['options'] else None))
            if not c:
                continue
            revision = r['revision'] + 1
            db.execute('UPDATE ask_item SET answer=?,revision=?,answered=?,delivered=? WHERE id=? AND answered IS NULL',
                       (json.dumps(dict(c['answer'], sameAs=c['id']), ensure_ascii=False), revision, now(), revision, r['id']))
            db.execute('INSERT OR REPLACE INTO ask_same(id,project,same_as,at) VALUES(?,?,?,?)', (r['id'], p, c['id'], now()))
            mark_ready(db, r['batch'])
            done.append(r['id'])
        done += follow(db, p, final)
        if len(done) > mine:
            touch(p)
    return done


def follow(db, pid, final):
    """a card that took the owner's answer to its twin keeps following it: after an Edit of that value it shows the new one (one fact, one
    value), marked as told (the agent reads the change on the edited card) -> the ids changed"""
    out = []
    for s in db.execute('SELECT id FROM ask_same WHERE project=?', (pid,)).fetchall():
        q = db.execute('SELECT title,value,answer_unit FROM question WHERE id=?', (s['id'],)).fetchone()
        if q is not None:
            c = final.get(ident('number', q['title']))
            if not c or (q['value'], q['answer_unit']) == (c['value'], c['unit']):
                continue
            db.execute('UPDATE question SET value=?,answer_unit=?,revision=revision+1 WHERE id=?', (c['value'], c['unit'], s['id']))
            revision = db.execute('SELECT revision FROM question WHERE id=?', (s['id'],)).fetchone()[0]
            db.execute('UPDATE ask_item SET delivered=? WHERE project=? AND question=?', (revision, pid, s['id']))
        else:
            r = db.execute('SELECT * FROM ask_item WHERE id=?', (s['id'],)).fetchone()
            if r is None or not r['answer']:
                continue
            c = final.get(ident(r['kind'], r['title'], json.loads(r['options']) if r['options'] else None))
            if not c or {k: v for k, v in json.loads(r['answer']).items() if k != 'sameAs'} == c['answer']:
                continue
            revision = r['revision'] + 1
            db.execute('UPDATE ask_item SET answer=?,revision=?,delivered=? WHERE id=?',
                       (json.dumps(dict(c['answer'], sameAs=c['id']), ensure_ascii=False), revision, revision, r['id']))
        db.execute('UPDATE ask_same SET same_as=?,at=? WHERE id=?', (c['id'], now(), s['id']))
        out.append(s['id'])
    return out


def ask(db, pid, mid, items, deadline_min=None, why='', blocking=True):
    """one batch per turn: a second call in the same turn adds to it. -> {batch, deadline, items, added}"""
    ensure(db)
    if pid == P.BOARD:
        raise ValueError('The folding board asks through its console.')
    if not isinstance(items, list) or not items:
        raise ValueError('ask: a list of 1 to 5 questions.')
    if deadline_min is not None and (type(deadline_min) not in (int, float) or not MIN_DEADLINE_MIN <= deadline_min <= MAX_DEADLINE_MIN):
        raise ValueError(f'deadlineMin: {MIN_DEADLINE_MIN} to {MAX_DEADLINE_MIN} minutes.')
    if not db.execute('SELECT 1 FROM entry WHERE project=? LIMIT 1', (pid,)).fetchone():
        raise ValueError('Add the project brief first.')
    specs = [clean_item(db, pid, raw) for raw in items]
    settle(db, pid)
    final, seen = confirmed(db, pid), set()
    for spec in specs:          # (12 Dec, D9) never a confirmed value again, never one question twice in a batch
        key = ident(spec['kind'], spec['title'], spec.get('options'))
        if key in seen:
            raise ValueError('Asked twice in this batch: ' + spec['title'] + '.')
        seen.add(key)
        refuse_again(db, pid, spec['kind'], spec['title'], spec.get('options'), final)
    batch = db.execute("SELECT * FROM ask_batch WHERE project=? AND message IS ? AND state='open'", (pid, mid)).fetchone()
    present = [] if not batch else [dict(r) for r in db.execute('SELECT kind,title,purpose FROM ask_item WHERE batch=?', (batch['id'],))]
    open_titles = {x['title'].casefold() for x in (public_item(db, r) for r in db.execute(          # (a measurement card's answer is its question's value)
        "SELECT * FROM ask_item WHERE project=? AND assumed IS NULL", (pid,))) if x['state'] == 'open'}
    for spec in specs:
        if spec['title'].casefold() in open_titles:
            raise ValueError('Already asked and open: ' + spec['title'] + '. Read questions {"list": true}.')
    counted = [s for s in present + specs if s.get('purpose') != 'destination']
    if len(counted) > MAX_PER_BATCH:
        raise ValueError(f'Ask at most {MAX_PER_BATCH} user-only facts in a batch: research or decide the rest yourself.')
    added = []
    has_location = any(s['kind'] == 'location' for s in present + specs) or db.execute(
        "SELECT 1 FROM ask_item WHERE project=? AND kind='location' AND answered IS NULL", (pid,)).fetchone()
    if not has_location and destination_needed(db, pid):
        specs.append(dict(kind='location', title=LOCATION_TITLE, instructions=LOCATION_TEXT, purpose='destination', fallback=None))
        added.append('location')
    t = now()
    minutes = deadline_min if deadline_min is not None else settings(pid)['deadlineMin']
    if batch is None:
        bid = 'b' + P.uid()[:15]
        db.execute('INSERT INTO ask_batch(id,project,message,created,deadline,why,blocking,state) VALUES(?,?,?,?,?,?,?,?)',
                   (bid, pid, mid, t, t + minutes * 60, W._line(why, 600), 1 if blocking else 0, 'open'))
    else:
        bid = batch['id']
        if deadline_min is not None:
            db.execute('UPDATE ask_batch SET deadline=? WHERE id=?', (t + minutes * 60, bid))
        if why:
            db.execute('UPDATE ask_batch SET why=? WHERE id=?', (W._line(why, 600), bid))
    ids = []
    with pictures() as made:
        for spec in specs:
            save_picture(db, pid, spec, made)          # (14 Dec, after review) kept only now: every item and the batch accepted
            iid = P.uid()
            qid = None
            if spec['kind'] == 'number':
                qid = P.ask(db, pid, spec['title'], spec['instructions'], spec['guide'], spec['unit'], spec.get('photo'), spec.get('points'))
            db.execute('''INSERT INTO ask_item(id,project,batch,kind,title,instructions,options,photo,question,purpose,fallback,created,message)
                          VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)''',
                       (iid, pid, bid, spec['kind'], spec['title'], spec['instructions'], json.dumps(spec.get('options')) if spec.get('options') else None,
                        spec.get('photo'), qid, spec.get('purpose'), json.dumps(spec['fallback']) if spec.get('fallback') else None, t, mid))
            ids.append(dict(id=qid or iid, item=iid, kind=spec['kind'], title=spec['title']))
    deadline =db.execute('SELECT deadline FROM ask_batch WHERE id=?', (bid,)).fetchone()[0]
    touch(pid)
    return dict(batch=bid, deadline=round(deadline), deadlineLocal=time.strftime('%H:%M', time.localtime(deadline)),
                minutes=round((deadline - t) / 60), items=ids, added=added)


def assume(db, pid, mid, entries):
    """ASSUMED values: on open questions ({id, value, unit, source, basis}) or new register entries the owner can answer
    ({kind, title, instructions, guide (number), options (choice), value, unit, source, basis})"""
    ensure(db)
    if not isinstance(entries, list) or not entries or len(entries) > 20:
        raise ValueError('assume: a list of 1 to 20 values.')
    settle(db, pid)
    final = confirmed(db, pid)
    done = []
    with pictures() as made:          # (14 Dec, after review) a picture is kept for an accepted new entry only; a later refusal in this call removes it again
        for raw in entries:
            if not isinstance(raw, dict):
                raise ValueError('Each assumed value is an object.')
            fallback = {k: raw[k] for k in ('value', 'unit', 'source', 'basis') if k in raw}
            if not fallback.get('source') and not fallback.get('basis'):
                raise ValueError('Each ASSUMED value needs its source (https) or basis.')
            spec = None
            if not raw.get('id'):
                # (12 Dec, D9) never over a confirmed value; the same question already open or ASSUMED takes this value (it counts once)
                spec = clean_item(db, pid, {k: v for k, v in raw.items() if k not in ('value', 'unit', 'source', 'basis')})
                twin = same_open(db, pid, spec)
                if twin is None:
                    refuse_again(db, pid, spec['kind'], spec['title'], spec.get('options'), final)
                else:
                    raw = dict(fallback, id=twin)          # (its picture is never kept: the twin keeps its own)
            if raw.get('id'):
                row = item_row(db, pid, raw['id'])
                if public_item(db, row)['state'] == 'answered':
                    raise ValueError(row['title'] + ' is answered by the owner: confirmed and final. Use the answer; never record it as ASSUMED.')
                spec = dict(kind=row['kind'], options=json.loads(row['options']) if row['options'] else None)
                if row['kind'] == 'number':
                    q = db.execute('SELECT guide,unit FROM question WHERE id=?', (row['question'],)).fetchone()
                    spec.update(guide=q['guide'], unit=q['unit'])
                value = check_fallback(row['kind'], fallback, spec)
                db.execute('UPDATE ask_item SET assumed=? WHERE id=?', (json.dumps(dict(value, at=round(now(), 1), by='agent', message=mid)), row['id']))
                apply_aim(db, pid, row, value['value'], 'assumed', value.get('basis', ''))
                done.append(dict(id=raw['id'], title=row['title'], assumed=value['display']))
                continue
            value = check_fallback(spec['kind'], fallback, spec)
            save_picture(db, pid, spec, made)
            iid = P.uid()
            qid = None
            if spec['kind'] == 'number':
                qid = P.ask(db, pid, spec['title'], spec['instructions'], spec['guide'], spec['unit'], spec.get('photo'), spec.get('points'))
            db.execute('''INSERT INTO ask_item(id,project,batch,kind,title,instructions,options,photo,question,purpose,assumed,created,message)
                          VALUES(?,?,NULL,?,?,?,?,?,?,?,?,?,?)''',
                       (iid, pid, spec['kind'], spec['title'], spec['instructions'], json.dumps(spec.get('options')) if spec.get('options') else None,
                        spec.get('photo'), qid, spec.get('purpose'), json.dumps(dict(value, at=round(now(), 1), by='agent', message=mid)), now(), mid))
            done.append(dict(id=qid or iid, title=spec['title'], assumed=value['display']))
    touch(pid)
    return done


# ---------------------------------------------------------------- reading
def item_row(db, pid, key):
    """an item by its own id or, for a number item, by its question id"""
    row = db.execute('SELECT * FROM ask_item WHERE project=? AND (id=? OR question=?)', (pid, key, key)).fetchone()
    if row is None:
        raise LookupError('No such question in this project.')
    return row


def public_item(db, row):
    item = dict(id=row['question'] or row['id'], item=row['id'], kind=row['kind'], title=row['title'], instructions=row['instructions'],
                batch=row['batch'], photo=row['photo'], purpose=row['purpose'], created=row['created'], message=row['message'],
                options=json.loads(row['options']) if row['options'] else None, revision=row['revision'], answered=row['answered'],
                answer=None, display=None, value=None, unit=None, points=None)
    if row['kind'] == 'number':
        q = db.execute('SELECT * FROM question WHERE id=?', (row['question'],)).fetchone()
        if q is not None:
            item.update(revision=q['revision'], guide=q['guide'], unit=q['unit'], points=json.loads(q['points']) if q['points'] else None,
                        quantity=quantities.spec(q['guide']), value=q['value'], answer_unit=q['answer_unit'], photo=q['photo'])
            if q['value'] is not None:
                item.update(display=quantities.display(q['value'], q['answer_unit']), answered=row['answered'] or q['created'])
    elif row['answer']:
        item['answer'] = json.loads(row['answer'])
        item['display'] = item['answer'].get('display')
    for key in ('fallback', 'assumed'):
        item[key] = json.loads(row[key]) if row[key] else None
    item['state'] = 'answered' if item['display'] is not None else 'assumed' if item['assumed'] else 'open'
    return item


def batch_items(db, bid):
    return [public_item(db, r) for r in db.execute('SELECT * FROM ask_item WHERE batch=? ORDER BY created,rowid', (bid,))]


def listing(db, pid):
    """the questions of one project for the page and the agent: open and recent batches, the legacy measurement cards, the
    assumptions register, the settings"""
    ensure(db)
    due(db, pid)
    t = now()
    batches = []
    for b in db.execute("""SELECT * FROM ask_batch WHERE project=? AND (state='open' OR coalesce(ready,created)>? OR id IN
                           (SELECT batch FROM ask_item WHERE project=? AND answered IS NULL AND assumed IS NULL AND batch IS NOT NULL))
                           ORDER BY created DESC LIMIT 20""", (pid, t - 86400, pid)):
        items = batch_items(db, b['id'])
        batches.append(dict(id=b['id'], message=b['message'], created=b['created'], deadline=b['deadline'], why=b['why'], blocking=bool(b['blocking']),
                            state=b['state'], ready=b['ready'], items=items, open=sum(1 for x in items if x['state'] == 'open'),
                            answered=sum(1 for x in items if x['state'] == 'answered'), assumed=sum(1 for x in items if x['state'] == 'assumed')))
    legacy = []
    for q in db.execute("""SELECT * FROM question WHERE project=? AND value IS NULL AND id NOT IN
                           (SELECT question FROM ask_item WHERE project=? AND question IS NOT NULL) ORDER BY created DESC""", (pid, pid)):
        legacy.append(dict(id=q['id'], kind='number', title=q['title'], instructions=q['instructions'], guide=q['guide'], unit=q['unit'],
                           photo=q['photo'], points=json.loads(q['points']) if q['points'] else None, revision=q['revision'], value=None,
                           quantity=quantities.spec(q['guide']), created=q['created'], state='open', batch=None, fallback=None, assumed=None))
    assumptions = [public_item(db, r) for r in db.execute(
        "SELECT * FROM ask_item WHERE project=? AND assumed IS NOT NULL ORDER BY created DESC LIMIT 60", (pid,))]
    assumptions = [x for x in assumptions if x['state'] == 'assumed']
    waiting = sum(b['open'] for b in batches if b['state'] == 'open') + len(legacy)
    return dict(project=pid, now=t, batches=batches, legacy=legacy, assumptions=assumptions, settings=settings(pid), confirmed=confirmed_list(db, pid),
                counts=dict(waiting=waiting, assumed=len(assumptions), open=sum(b['open'] for b in batches) + len(legacy)))


def safe_state(pid):
    try:
        with P.database() as db:
            expired = due(db, pid)
            state = listing(db, pid)
        if expired and pid != P.BOARD:
            ensure_followup(pid)          # (a deadline whose timer was gone, e.g. the Mac slept: the page's read continues the work)
        return state
    except Exception as exc:
        return dict(project=pid, now=now(), batches=[], legacy=[], assumptions=[], settings=dict(deadlineMin=DEFAULT_DEADLINE_MIN),
                    counts=dict(waiting=0, assumed=0, open=0), error='The questions could not be read: ' + str(exc)[:200])


def open_for_detail(db, pid):
    """open typed items (not numbers: those are already measurement cards) for the phone capture page and the measurement dialog"""
    ensure(db)
    out = []
    for r in db.execute("SELECT * FROM ask_item WHERE project=? AND kind<>'number' AND answered IS NULL ORDER BY created DESC", (pid,)):
        item = public_item(db, r)
        item.update(guide=item['kind'], unit='', value=None, answer_unit=None)
        out.append(item)
    return out


def pending(db, pid):
    """what waits for the owner (the badges and the phone's button): the open items of batches still before their deadline and the
    measurement cards asked before batches existed; a sent or expired batch's unanswered items continue as ASSUMED values instead"""
    ensure(db)
    settle(db, pid)          # (12 Dec, D9) a card whose question the owner confirmed waits no more
    rows = [dict(id=r['id'], title=r['title'], guide=r['guide'], kind='number') for r in db.execute(
        '''SELECT id,title,guide FROM question WHERE project=? AND value IS NULL AND id NOT IN
           (SELECT question FROM ask_item WHERE project=? AND question IS NOT NULL) ORDER BY created DESC''', (pid, pid))]
    for b in db.execute("SELECT id FROM ask_batch WHERE project=? AND state='open' ORDER BY created DESC", (pid,)).fetchall():
        rows += [dict(id=x['id'], title=x['title'], guide=x.get('guide') or x['kind'], kind=x['kind']) for x in batch_items(db, b['id']) if x['state'] == 'open']
    return rows


def open_count(db, pid):
    ensure(db)
    return db.execute("SELECT count(*) FROM ask_item WHERE project=? AND kind<>'number' AND answered IS NULL", (pid,)).fetchone()[0]


# ---------------------------------------------------------------- the owner's answers
def answer(db, pid, data):
    """a typed answer: {id, revision, answer} -> the item. choice {choice}, yesno {yes}, text {text}, photo {entry}, location {country, region}"""
    ensure(db)
    row = item_row(db, pid, data.get('id'))
    if row['kind'] == 'number':
        raise ValueError('Answer a measurement with value and unit.')
    if type(data.get('revision')) is not int or data['revision'] != row['revision']:
        raise P.Conflict('This question changed. Review the saved answer and try again.')
    raw = data.get('answer')
    if not isinstance(raw, dict):
        raise ValueError('answer: an object.')
    kind = row['kind']
    if kind == 'choice':
        options = json.loads(row['options'])
        value = raw.get('choice')
        if type(value) is int and 0 <= value < len(options):
            value = options[value]
        if value not in options:
            raise ValueError('Choose one of the options.')
        stored = dict(choice=value)
    elif kind == 'yesno':
        if type(raw.get('yes')) is not bool:
            raise ValueError('Answer yes or no.')
        value, stored = raw['yes'], dict(yes=raw['yes'])
    elif kind == 'text':
        value = P.clean(raw.get('text'), 2000, 'your answer')
        stored = dict(text=value)
    elif kind == 'photo':
        entry = db.execute("SELECT id,content FROM entry WHERE id=? AND project=? AND kind='media' AND mime LIKE 'image/%'",
                           (raw.get('entry'), pid)).fetchone()
        if entry is None:
            raise ValueError('Upload the photo first (an image of this project).')
        value = stored = dict(entry=entry['id'], name=entry['content'][:120])
    else:
        value = stored = location_value(raw)
    text = display(kind, value)
    stored['display'] = text
    revision = row['revision'] + 1
    updated = db.execute('UPDATE ask_item SET answer=?,revision=?,answered=? WHERE id=? AND revision=?',
                         (json.dumps(stored, ensure_ascii=False), revision, now(), row['id'], row['revision']))
    if not updated.rowcount:
        raise P.Conflict('This question changed. Review the saved answer and try again.')
    import project_brief
    project_brief.remember(db, pid, 'answer', f"answer:{row['id']}:{revision}",
                           dict(question=row['id'], title=row['title'], kind=kind, answer=stored, text=f"{row['title']}: {text}"))
    if kind == 'location' and row['purpose'] == 'destination':
        apply_destination(db, pid, value)
    apply_aim(db, pid, row, value, 'answer')
    if kind == 'choice':
        try:          # (a concept's choice question: the process of the option the owner picked becomes theirs)
            import project_concepts
            project_concepts.on_choice(db, pid, row['id'], value)
        except Exception:
            pass
    mark_ready(db, row['batch'])
    settle(db, pid)          # (12 Dec, D9) the same question asked again elsewhere takes this answer
    touch(pid)
    return public_item(db, item_row(db, pid, row['id']))


def apply_aim(db, pid, row, value, source, basis=''):
    """(11 Dec 22:10) a card tied to a sourcing aim: its answer (or the value assumed at its deadline) becomes the project's aim"""
    if (row['purpose'] or '').startswith('aim:'):
        import supplier_catalog
        supplier_catalog.from_answer(db, pid, row['purpose'][4:], value, source, basis)


def apply_destination(db, pid, value):
    """the owner's country and region become the project's delivery destination (no postcode: it is not asked)"""
    try:
        import manufacturers
        version, saved = manufacturers.location(db, pid)
        if saved.get('country') == value['country'] and saved.get('subdivision', '') == value['region']:
            return
        manufacturers.save_destination(db, pid, dict(version=version, country=value['country'], subdivision=value['region']))
    except (ImportError, ValueError, P.Conflict):
        pass


def after_number_answer(db, pid, qid):
    """a measurement card that belongs to a batch was answered (P.answer): note the time and whether its batch is complete"""
    ensure(db)
    row = db.execute('SELECT * FROM ask_item WHERE project=? AND question=?', (pid, qid)).fetchone()
    if row is None:
        return False
    db.execute('UPDATE ask_item SET answered=? WHERE id=?', (now(), row['id']))
    mark_ready(db, row['batch'])
    touch(pid)
    return True


def mark_ready(db, bid):
    if not bid:
        return
    b = db.execute('SELECT * FROM ask_batch WHERE id=?', (bid,)).fetchone()
    if b is None or b['state'] != 'open':
        return
    if all(x['state'] == 'answered' for x in batch_items(db, bid)):
        db.execute("UPDATE ask_batch SET state='answered',ready=? WHERE id=?", (now(), bid))


def send_now(db, pid, bid, by='owner'):
    """SEND: the owner continues with the answers given so far; the unanswered items take their ASSUMED fallbacks"""
    ensure(db)
    b = db.execute('SELECT * FROM ask_batch WHERE id=? AND project=?', (bid, pid)).fetchone()
    if b is None:
        raise LookupError('No such question batch.')
    if b['state'] != 'open':
        return dict(state=b['state'])
    db.execute("UPDATE ask_batch SET state='sent',ready=?,sent_by=? WHERE id=?", (now(), W._line(by, 80), bid))
    assume_fallbacks(db, bid, 'owner')
    touch(pid)
    return dict(state='sent')


def set_deadline(db, pid, bid, minutes):
    ensure(db)
    if type(minutes) is not int or not MIN_DEADLINE_MIN <= minutes <= MAX_DEADLINE_MIN:
        raise ValueError(f'minutes: {MIN_DEADLINE_MIN} to {MAX_DEADLINE_MIN}.')
    b = db.execute('SELECT * FROM ask_batch WHERE id=? AND project=?', (bid, pid)).fetchone()
    if b is None:
        raise LookupError('No such question batch.')
    if b['state'] != 'open':
        raise ValueError('This batch is no longer waiting.')
    deadline = now() + minutes * 60
    db.execute('UPDATE ask_batch SET deadline=? WHERE id=?', (deadline, bid))
    touch(pid)
    return dict(deadline=deadline)


def assume_fallbacks(db, bid, by):
    for r in db.execute('SELECT * FROM ask_item WHERE batch=? AND answered IS NULL AND assumed IS NULL AND fallback IS NOT NULL', (bid,)).fetchall():
        if r['kind'] == 'number' and db.execute('SELECT value FROM question WHERE id=?', (r['question'],)).fetchone()[0] is not None:
            continue
        fallback = json.loads(r['fallback'])
        db.execute('UPDATE ask_item SET assumed=? WHERE id=?', (json.dumps(dict(fallback, at=round(now(), 1), by=by)), r['id']))
        apply_aim(db, r['project'], r, fallback.get('value'), 'assumed', fallback.get('basis', ''))


def due(db, pid=None):
    """expire every open batch whose deadline passed (their unanswered items take the agent's fallbacks) -> the expired batch ids.
    (12 Dec, D9) first, a card whose question the owner already confirmed takes that answer: it never becomes ASSUMED"""
    ensure(db)
    settle(db, pid)
    rows = db.execute("SELECT id,project FROM ask_batch WHERE state='open' AND deadline<=?" + (' AND project=?' if pid else ''),
                      (now(), pid) if pid else (now(),)).fetchall()
    for r in rows:
        db.execute("UPDATE ask_batch SET state='expired',ready=? WHERE id=? AND state='open'", (now(), r['id']))
        assume_fallbacks(db, r['id'], 'deadline')
        touch(r['project'])
    return [dict(id=r['id'], project=r['project']) for r in rows]


# ---------------------------------------------------------------- telling the agent: in its running turn, or with a follow-up turn
def pending_news(db, pid, running):
    """what the agent has not been told: answers (any batch while its turn runs; else only of READY batches and late answers)
    and READY batches not delivered"""
    answers = []
    for r in db.execute("SELECT * FROM ask_item WHERE project=? AND (answered IS NOT NULL OR kind='number')", (pid,)).fetchall():
        item = public_item(db, r)
        if item['state'] != 'answered' or item['revision'] <= r['delivered']:
            continue
        b = db.execute('SELECT state FROM ask_batch WHERE id=?', (r['batch'],)).fetchone() if r['batch'] else None
        if running or b is None or b['state'] != 'open':
            answers.append(item)
    batches = [dict(b) for b in db.execute("SELECT * FROM ask_batch WHERE project=? AND state IN ('answered','sent','expired') AND delivered IS NULL", (pid,))]
    return answers, batches


def news_text(db, answers, batches, *, running):
    lines = []
    if answers:
        parts = []
        for a in answers:
            was = a['assumed'] or a['fallback']
            parts.append(f"{a['title']} = {a['display']}" + (f" (replaces ASSUMED {was['display']})" if a['assumed'] else ''))
        lines.append('OWNER ANSWERS: ' + '; '.join(parts) + '.')
    for b in batches:
        items = batch_items(db, b['id'])
        how = {'answered': 'all answered', 'sent': 'the owner sent the answers so far', 'expired': 'the deadline passed'}[b['state']]
        assumed = [x for x in items if x['state'] == 'assumed']
        missing = [x for x in items if x['state'] == 'open']
        text = f"QUESTION BATCH {b['id']}: {how}."
        if assumed:
            text += ' Now ASSUMED (the owner can still answer): ' + '; '.join(
                f"{x['title']} = {x['assumed']['display']} ({x['assumed'].get('source') or x['assumed'].get('basis')})" for x in assumed) + '.'
        if missing:
            text += (' No answer and no fallback: ' + '; '.join(x['title'] + ' [id ' + x['id'] + ']' for x in missing) +
                     '. Research a value for each and record it with questions {"assume":[{id, value, unit, source, basis}]}.')
        lines.append(text)
    if lines:
        lines.append('Replace the matching ASSUMED values, recheck everything that depends on them' +
                     (' and continue.' if running else ', then continue the design.'))
        if answers:          # (12 Dec, D9)
            lines.append('Owner answers are confirmed and final: never ask them again or record them as ASSUMED.')
    return ' '.join(lines)


def deliver(db, pid, mid, answers, batches):
    for a in answers:
        db.execute('UPDATE ask_item SET delivered=? WHERE id=?', (a['revision'], a['item']))
    for b in batches:
        db.execute("UPDATE ask_batch SET delivered=? WHERE id=?", (mid, b['id']))
    if answers and mid is not None:
        # the running turn's pinned owner inputs move to the newest snapshot: its tools (calculate, brief_source) read the new answers
        import project_brief
        row = project_brief.snapshot(db, pid)
        if row is not None:
            db.execute('UPDATE brief_turn SET version=? WHERE project=? AND message=?', (row['version'], pid, mid))


_SEEN = {}


def news(pid, mid):
    """for the running turn, after a tool step: the answers and READY batches it has not been told, as one text (marked delivered)"""
    sig = signature()
    if sig is None or _SEEN.get((pid, mid)) == sig:
        return ''
    try:
        with P.database() as db:
            ensure(db)
            db.execute('BEGIN IMMEDIATE')
            due(db, pid)
            answers, batches = pending_news(db, pid, running=True)
            text = news_text(db, answers, batches, running=True)
            if text:
                deliver(db, pid, mid, answers, batches)
        _SEEN[(pid, mid)] = signature()
        return text
    except Exception:
        return ''


def turn_context(db, pid, mid):
    """the questions part of a turn's prompt (marks what it tells as delivered): new answers, READY batches, what is still open,
    the assumptions register, the destination and the default deadline"""
    ensure(db)
    due(db, pid)
    answers, batches = pending_news(db, pid, running=False)
    text = news_text(db, answers, batches, running=False)
    deliver(db, pid, mid, answers, batches)
    state = listing(db, pid)
    waiting = [dict(batch=b['id'], deadline=time.strftime('%H:%M', time.localtime(b['deadline'])), items=[x['title'] for x in b['items'] if x['state'] == 'open'])
               for b in state['batches'] if b['state'] == 'open' and b['open']]
    try:
        import manufacturers
        _, dest = manufacturers.location(db, pid)
        destination = {k: dest.get(k) for k in ('country', 'subdivision')} if dest.get('country') else 'unknown: ask for it (location) in your first batch'
    except Exception:
        destination = None
    waiting += [dict(batch=None, deadline=None, items=[q['title']]) for q in state['legacy']]          # (measurement cards asked before batches: no deadline)
    return dict(news=text or None, waitingForOwner=waiting,
                assumptions=[dict(id=x['id'], title=x['title'], value=x['assumed']['display'], source=x['assumed'].get('source') or x['assumed'].get('basis'))
                             for x in state['assumptions']],
                # (12 Dec, D9) the owner's answers: confirmed and final, never asked again or ASSUMED over
                confirmed=state['confirmed'],
                destination=destination, deadlineDefaultMin=state['settings']['deadlineMin'])


def ensure_followup(pid, wake=True):
    """when no turn is queued or running: one follow-up turn for what the agent has not been told (READY batches, late answers).
    A follow-up that just failed is not repeated by itself, nor one after the owner's STOP (project_queue.held). -> the new message id or None"""
    if pid == P.BOARD:
        return None
    import project_queue
    with P.database() as db:
        ensure(db)
        db.execute('BEGIN IMMEDIATE')
        due(db, pid)
        if project_queue.held(pid):
            return None          # (15 Dec) the owner stopped the project: nothing starts by itself until the next message or answer (read in the transaction STOP writes in)
        if db.execute("SELECT 1 FROM project_message WHERE project=? AND state IN ('queued','pending') LIMIT 1", (pid,)).fetchone():
            return None
        if not db.execute('SELECT 1 FROM project_message WHERE project=? LIMIT 1', (pid,)).fetchone():
            return None
        last = db.execute('SELECT state,nonce FROM project_message WHERE project=? ORDER BY id DESC LIMIT 1', (pid,)).fetchone()
        if last['state'] == 'error' and last['nonce'].startswith('followup-'):
            return None
        answers, batches = pending_news(db, pid, running=False)
        # a non-blocking batch that only expired into the agent's own fallbacks adds nothing: it is closed without a turn
        quiet = [b for b in batches if not b['blocking'] and b['state'] == 'expired'
                 and all(x['state'] in ('assumed', 'answered') for x in batch_items(db, b['id']))
                 and not any(a['batch'] == b['id'] for a in answers)]
        for b in quiet:
            db.execute("UPDATE ask_batch SET delivered=0 WHERE id=?", (b['id'],))
        batches = [b for b in batches if b not in quiet]
        if not answers and not batches:
            return None
        parts = []
        if answers:
            parts.append('Answers to your questions: ' + '; '.join(f"{a['title']} = {a['display']}" for a in answers) + '.')
        for b in batches:
            how = {'answered': 'all answered', 'sent': 'sent with the answers so far', 'expired': 'deadline passed'}[b['state']]
            parts.append(f"Question batch {how}.")
        text = ' '.join(parts) + ' Use them, replace the matching ASSUMED values, recheck what depends on them and continue the design.' + (
            ' The answers are confirmed and final: never ask them again.' if answers else '')
        nonce = 'followup-%d-%s' % (int(now()), hashlib.sha256(text.encode()).hexdigest()[:10])
        mid, _ = project_queue.enqueue(db, pid, text, nonce)
        db.commit()
    touch(pid)
    if wake:
        try:
            project_queue.wake(pid)
        except OSError:
            pass
    return mid


def after_turn(pid):
    """the conversation loop calls this when a turn ends: a follow-up for what arrived meanwhile, and timers for open batches"""
    try:
        ensure_followup(pid, wake=False)
    except Exception as exc:
        print('questions follow-up:', type(exc).__name__, str(exc)[:200], file=sys.stderr)
    resume(pid)


# ---------------------------------------------------------------- the deadline timers
def timers_folder(pid):
    folder = work_folder(pid) / 'timers'
    folder.mkdir(exist_ok=True)
    return folder


def armed(pid, bid):
    try:
        with (timers_folder(pid) / (bid + '.lock')).open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            fcntl.flock(lock, fcntl.LOCK_UN)
            return False
    except BlockingIOError:
        return True
    except OSError:
        return False


def arm(pid, bid):
    """a detached timer for one batch (it outlives the request or the turn that asked)"""
    if os.environ.get('BOARD_QUESTIONS_TIMER') == 'off' or armed(pid, bid):
        return False
    import closing          # (15 Dec) it ends when the builder closes (it would start a turn later); the next start arms it again
    closing.own(subprocess.Popen([sys.executable, str(Path(__file__).resolve()), 'timer', pid, bid], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL, start_new_session=True, close_fds=True, env=dict(os.environ, PYTHONDONTWRITEBYTECODE='1')),
                'timer', pid)
    return True


def timer(pid, bid, limit=8 * 86400):
    """sleeps until the batch's deadline (re-read every 30 s: the owner may change it), expires it and queues the follow-up;
    ends on any end state of the batch, a missing batch or the limit"""
    with (timers_folder(pid) / (bid + '.lock')).open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return 'armed elsewhere'
        end, missing = now() + limit, 0
        while now() < end:
            try:
                with P.database() as db:
                    ensure(db)
                    row = db.execute('SELECT state,deadline FROM ask_batch WHERE id=? AND project=?', (bid, pid)).fetchone()
            except Exception:
                row = None
            if row is None:
                missing += 1
                if missing > 20:
                    return 'missing'
                time.sleep(1)
                continue
            if row['state'] != 'open':
                break
            left = row['deadline'] - now()
            if left <= 0:
                with P.database() as db:
                    db.execute('BEGIN IMMEDIATE')
                    due(db, pid)
                break
            time.sleep(min(left, 30) + 0.05)
        ensure_followup(pid)
        return 'done'


def resume(pid=None):
    """re-arm the timers of every open batch (the server's start, a turn's end) and expire what is overdue"""
    try:
        with P.database() as db:
            ensure(db)
            expired = []
            # (16 Dec) the server's start (and a RESTART) during an agent's CAD step, which holds the write lock up to 240 s, waited 10 s here
            # on every start and armed no timer: the lock now only when a card or an overdue batch has something to write (read-only first)
            if P.would_write(db, due, pid):
                db.execute('BEGIN IMMEDIATE')
                expired = due(db, pid)
            rows = db.execute("SELECT id,project FROM ask_batch WHERE state='open'" + (' AND project=?' if pid else ''), (pid,) if pid else ()).fetchall()
        for r in rows:
            arm(r['project'], r['id'])
        for project in sorted({e['project'] for e in expired}):
            ensure_followup(project)          # (a deadline passed while nothing watched it: the work continues now)
    except Exception as exc:
        print('questions resume:', type(exc).__name__, str(exc)[:200], file=sys.stderr)


if __name__ == '__main__':
    if len(sys.argv) == 4 and sys.argv[1] == 'timer':
        import closing
        closing.follow()          # (15 Dec, app mode) its server gone: it ends; the next start arms it again
        print(timer(sys.argv[2], sys.argv[3]))
    else:
        print('usage: project_questions.py timer <project> <batch>', file=sys.stderr)
        sys.exit(2)
