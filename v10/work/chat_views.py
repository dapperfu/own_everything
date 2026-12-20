"""The view a person was looking at when they put parts on a chat message: the camera, the design revision and pose,
what was hidden, isolated or cut. It travels beside the message (never in its text, which the chat shows), is kept
with it and reaches the agent with that message, so the agent can draw exactly that view (project_render, render
with viewpoint). Only known fields of the right types are kept, ids are plain identifiers and lists are capped: the
view is data from a page, and it goes into an agent's prompt."""
import json
import math
import re

SCHEMA = ('CREATE TABLE IF NOT EXISTS message_view(message INTEGER PRIMARY KEY REFERENCES project_message(id), '
          'project TEXT NOT NULL, views TEXT NOT NULL)')
ID = re.compile(r'[A-Za-z0-9_.:@/+-]{1,160}')
WORD = re.compile(r'[A-Za-z0-9 _.:+/-]{1,60}')
VIEWS = 4          # (per message, as its four attachments)
IDS = 2000          # (per list: hidden, isolated, selected ...)
EDITS = 200          # (preview copies and moves)


def number(value, low=-1e9, high=1e9):
    return float(value) if type(value) in (int, float) and math.isfinite(value) and low <= value <= high else None


def vector(value):
    if not isinstance(value, list) or len(value) != 3:
        return None
    out = [number(v) for v in value]
    return None if None in out else out


def ids(value):
    return [v for v in value[:IDS] if isinstance(v, str) and ID.fullmatch(v)] if isinstance(value, list) else []


def word(value):
    return value if isinstance(value, str) and WORD.fullmatch(value) else None


def camera(value):
    """The page's BCF-style camera: eye, direction, up and a field of view (perspective) or a visible height (orthogonal)."""
    if not isinstance(value, dict):
        return None
    out = {k: vector(value.get(k)) for k in ('camera_view_point', 'camera_direction', 'camera_up_vector')}
    if None in out.values() or not any(out['camera_direction']) or not any(out['camera_up_vector']):
        return None
    if value.get('type') in ('perspective', 'orthogonal'):
        out['type'] = value['type']
    fov, height = number(value.get('field_of_view'), 0.01, 179.9), number(value.get('view_to_world_scale'), 1e-6, 1e9)
    if out.get('type') != 'orthogonal' and fov:
        out['field_of_view'] = fov
    elif out.get('type') != 'perspective' and height:
        out['view_to_world_scale'] = height
    else:
        return None
    return out


def review(value):
    """Design's review state: the selection, the display, the section plane, preview copies and moves."""
    out = {}
    identity = value.get('identity')
    if isinstance(identity, list):
        out['identity'] = [v if v is None or type(v) in (int, float) else (word(v) if isinstance(v, str) else None) for v in identity[:6]]
    for key in ('selection', 'xset'):
        if ids(value.get(key)):
            out[key] = ids(value.get(key))
    if word(value.get('display')):
        out['display'] = value['display']
    cut = value.get('section')
    if isinstance(cut, dict) and type(cut.get('on')) is bool and cut.get('ax') in (0, 1, 2) and number(cut.get('off')) is not None:
        out['section'] = dict(on=cut['on'], ax=cut['ax'], off=number(cut['off']), flip=cut.get('flip') is True)
    offset = vector(value.get('groupOffset'))
    if offset and any(offset):
        out['groupOffset'] = offset
    copies = [dict(id=c['id'], source=c['source']) for c in (value.get('copies') or [])[:EDITS] if isinstance(value.get('copies'), list)
              and isinstance(c, dict) and isinstance(c.get('id'), str) and ID.fullmatch(c['id']) and isinstance(c.get('source'), str) and ID.fullmatch(c['source'])]
    if copies:
        out['copies'] = copies
    moves = value.get('adjustments')
    if isinstance(moves, dict):
        kept = {}
        for key, move in list(moves.items())[:EDITS]:
            if ID.fullmatch(str(key)) and isinstance(move, dict) and vector(move.get('d')) and vector(move.get('r')) and number(move.get('s'), 1e-6, 1e6):
                kept[key] = dict(d=vector(move['d']), r=vector(move['r']), s=number(move['s']))
        if kept:
            out['adjustments'] = kept
    return out


def view(value):
    """A viewpoint() of the page, its known fields only."""
    out = {}
    seen = camera(value.get('camera'))
    if seen:
        out['camera'] = seen
    app = value.get('app')
    if isinstance(app, dict):
        kept = {k: number(app.get(k)) for k in ('yaw', 'pitch', 'dist', 'fov') if number(app.get(k)) is not None}
        if vector(app.get('target')):
            kept['target'] = vector(app['target'])
        if app.get('upAxis') in ('Y', 'Z'):
            kept['upAxis'] = app['upAxis']
        if type(app.get('ortho')) is bool:
            kept['ortho'] = app['ortho']
        out['app'] = kept
    for key in ('view', 'kit', 'rear', 'col', 'style'):
        if word(value.get(key)):
            out[key] = value[key]
    for key in ('fold', 'frame', 'steer', 'spin'):
        if number(value.get(key)) is not None:
            out[key] = number(value[key])
    for key in ('isolated', 'hidden', 'transparent'):
        if ids(value.get(key)):
            out[key] = ids(value.get(key))
    for key in ('selected', 'xray'):
        if isinstance(value.get(key), str) and ID.fullmatch(value[key]):
            out[key] = value[key]
    if value.get('xrayStress') is True:
        out['xrayStress'] = True
    if isinstance(value.get('review'), dict):
        out['review'] = review(value['review'])
    return out


def clean(views):
    """The attached views worth keeping: each with a camera; the parts, revision, pose and canvas it came with."""
    out = []
    for item in views[:VIEWS] if isinstance(views, list) else []:
        if not isinstance(item, dict) or not isinstance(item.get('view'), dict):
            continue
        entry = dict(view=view(item['view']))
        if 'camera' not in entry['view']:
            continue          # (without a camera it is no view to draw again)
        if ids(item.get('parts')):
            entry['parts'] = ids(item['parts'])
        if type(item.get('count')) is int and 0 <= item['count'] <= 1_000_000:
            entry['count'] = item['count']
        if isinstance(item.get('title'), str) and item['title'].strip():
            entry['title'] = item['title'].strip()[:200]
        if type(item.get('revision')) is int and item['revision'] >= 0:
            entry['revision'] = item['revision']
        if isinstance(item.get('pose'), str) and ID.fullmatch(item['pose']):
            entry['pose'] = item['pose']
        canvas = item.get('canvas')
        if isinstance(canvas, list) and len(canvas) == 2 and all(type(v) is int and 1 <= v <= 20000 for v in canvas):
            entry['canvas'] = canvas
        if number(item.get('shift'), -0.95, 0.95):
            entry['shift'] = number(item['shift'])
        out.append(entry)
    return out


def save(db, pid, mid, views):
    """Keep a message's views (cleaned); returns what was kept. A message without a valid view keeps none."""
    kept = clean(views)
    if kept:
        db.execute(SCHEMA)
        db.execute('INSERT OR REPLACE INTO message_view(message,project,views) VALUES(?,?,?)',
                   (mid, pid, json.dumps(kept, separators=(',', ':'), ensure_ascii=False)))
    return kept


def read(db, pid, mid):
    """A message's views, [] when it has none (the table is made by the first message that carries one)."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='message_view'").fetchone():
        return []
    row = db.execute('SELECT views FROM message_view WHERE project=? AND message=?', (pid, mid)).fetchone()
    return json.loads(row[0]) if row else []
