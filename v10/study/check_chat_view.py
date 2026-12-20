"""Parts put on a chat message carry the view they were seen in, beside the message's words, to the agent, and the
agent's render draws that view as the page drew it.

1. The chat route keeps the view and the revision beside the message: the words stored are exactly the words sent
   (the chip's line unchanged), the view keeps only known fields (unknown ones, odd ids and the like are dropped),
   and a message whose view is broken is sent all the same, without a view.
2. The agent's prompt carries the views on that message only, with the camera and the revision; its instructions and
   the render tool say how to use them; the agent's render with that view runs, and zoom draws a part of it again.
3. The camera matches the page: a part's outline in the render lies where the page's own projection (its perspective
   or orthographic matrix, look-at and docked-panel shift, written out here as the page computes them) puts the
   part's corners; hidden and isolated parts, the section plane and the revision are the ones the view had; an
   unknown position is refused."""
import asyncio
import base64
import io
import json
import math
from pathlib import Path
import sys
from unittest import mock
from urllib.parse import urlparse

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))

SECRET = 'check-secret'
CANVAS = [1000, 700]


# ------------------------------------------------------------------------------------------------
# The page, as review8.js and ui-kit.js compute it

def page_axes(yaw, pitch, z_up):
    """UIKit.nav.axes: right, up, towards the eye and the up hint, in the model's axes."""
    cp, sign = math.cos(pitch), 1 if pitch > 0 else -1
    towards = np.array([cp * math.cos(yaw), math.sin(pitch), cp * math.sin(yaw)])
    hint = np.array([-math.cos(yaw) * sign, 0, -math.sin(yaw) * sign]) if abs(pitch) > 1.56 else np.array([0., 1., 0.])
    right = np.cross(hint, towards); right /= np.linalg.norm(right)
    axes = [right, np.cross(towards, right), towards, hint]
    return [np.array([v[0], -v[2], v[1]]) if z_up else v for v in axes]


def page_view(app, **extra):
    """viewpoint() as the page builds it: the orbit (app) and the camera rounded as the page rounds it."""
    right, up, towards, _ = page_axes(app['yaw'], app['pitch'], app['upAxis'] == 'Z')
    eye = np.asarray(app['target']) + towards * app['dist']
    r = lambda a: [math.floor(v * 1000 + .5) / 1000 for v in a]
    camera = dict(type='orthogonal' if app['ortho'] else 'perspective', camera_view_point=r(eye), camera_direction=r(-towards), camera_up_vector=r(up))
    if app['ortho']:
        camera['view_to_world_scale'] = math.floor(2 * app['dist'] * math.tan(app['fov'] / 2) * 10 + .5) / 10
    else:
        camera['field_of_view'] = math.floor(math.degrees(app['fov']) * 10 + .5) / 10
    return dict(dict(camera=camera, app=app, view='free', fold=0, kit='mine', rear='frame', col='natural', style='solid', isolated=[], hidden=[],
                     selected=None, transparent=[], xray=None, units='mm · Z up · project coordinates'), **extra)


def page_pixels(points, app, W, H, shift=0.0):
    """Where the page puts model points on its canvas: drawScene's projection (persp or ortho), coverShift and lookAt."""
    right, up, towards, hint = page_axes(app['yaw'], app['pitch'], app['upAxis'] == 'Z')
    target = np.asarray(app['target'], float)
    if app['ortho']:
        ed = max(app['dist'] * 1.5, 3000)
        h, n, f = app['dist'] * math.tan(app['fov'] / 2), 1, ed * 2 + 4000
        proj = np.array([[1 / (h * W / H), 0, 0, 0], [0, 1 / h, 0, 0], [0, 0, -2 / (f - n), -(f + n) / (f - n)], [0, 0, 0, 1]])
        proj[1][3] += shift
    else:
        ed = app['dist']
        t, n, f = 1 / math.tan(app['fov'] / 2), max(5, app['dist'] / 80), app['dist'] * 12
        proj = np.array([[t / (W / H), 0, 0, 0], [0, t, 0, 0], [0, 0, (f + n) / (n - f), 2 * f * n / (n - f)], [0, 0, -1, 0]])
        proj[1][2] -= shift
    e = target + towards * ed
    z = (e - target) / np.linalg.norm(e - target)
    x = np.cross(hint, z); x /= np.linalg.norm(x)
    y = np.cross(z, x)
    look = np.array([[*x, -x @ e], [*y, -y @ e], [*z, -z @ e], [0, 0, 0, 1]])
    clip = (proj @ look @ np.c_[points, np.ones(len(points))].T).T
    ndc = clip[:, :3] / clip[:, 3:4]
    return np.c_[(ndc[:, 0] + 1) / 2 * W, (1 - ndc[:, 1]) / 2 * H]


def outline_box(image):
    ink = np.nonzero((np.asarray(image.convert('RGB')).astype(int) < 245).any(2))
    return np.array([ink[1].min(), ink[1].max() + 1, ink[0].min(), ink[0].max() + 1], float)


def corners(lo, hi):
    return np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])], float)


def run():
    from PIL import Image
    import cad_history as cad
    import chat_views
    import project_chat as chat
    import project_http as http
    import project_render as render
    import projects

    projects.initialize()
    with projects.database() as db:
        pid = projects.create(db, 'View check')
        rev1 = cad.commit(db, pid, dict(base=0, component='clamp', message='Clamp', definition=dict(name='Clamp block', tip=2, features=[
            dict(id='blank', type='block', args=dict(width=40, depth=50, height=40)),
            dict(id='bore', type='hole', plane=dict(face='+X'), args=dict(x=25, y=20, diameter=31.8))])), 'Check')
        rev = cad.commit(db, pid, dict(base=rev1, component='bar', message='Bar', definition=dict(name='Handlebar', tip=1, features=[
            dict(id='tube', type='cylinder', plane=dict(origin=[-30, 25, 20], normal='+X'), args=dict(diameter=31.8, height=100))])), 'Check')
        db.commit()
    app = dict(upAxis='Z', yaw=0.7, pitch=0.4, dist=260.0, target=[20.0, 25.0, 20.0], fov=math.radians(32), ortho=False)
    sent_view = page_view(app, hidden=['bar', 'review-copy-1', 'not an id!'], evil='drop me', review=dict(
        version=1, identity=[pid, rev, None, None, 'riding'], selection=['clamp'], display='solid', xset=[],
        section=dict(on=False, ax=2, off=0, flip=False), groupOffset=[0, 0, 0], copies=[], adjustments={}))
    chip = '[Component attached: "Clamp block" · parts clamp]'
    words = 'Why is the bore so close to the edge?\n\n' + chip

    # 1. The chat route: the words exactly as sent, the view beside them, cleaned; a broken view never stops a message.
    class Post:
        command = 'POST'

        def __init__(self, body):
            self.body, self.headers = body, {'X-Project-Token': http.scoped_token(SECRET, pid), 'Content-Length': '1'}

        def _device(self):
            return True

        def _lan(self):
            return False

        def _json_body(self):
            return self.body

        def _send(self, status, body, *args, **kwargs):
            self.status, self.payload = status, body
            return status
    item = dict(parts=['clamp'], count=1, title='Clamp block', view=sent_view, revision=rev, pose='riding', canvas=CANVAS, shell='rm -rf /')
    sent = {}
    with mock.patch('project_queue.wake'):
        for name, text, views in (('with view', words, [item]), ('broken view', 'And the bar?\n\n[Component attached: "Handlebar" · parts bar]', [{'view': {'camera': 'front'}}]),
                                  ('no view', 'Thanks.', None)):
            request = Post(dict(text=text, attachments=[], nonce='view-check-' + name.replace(' ', '-'), provider='codex', **({'views': views} if views else {})))
            http.dispatch(request, urlparse(f'/p/{pid}/chat'), SECRET, None)
            assert request.status == 202, (name, request.status, request.payload)
            sent[name] = request.payload['id']
    with projects.database() as db:
        for name, text in (('with view', words), ('no view', 'Thanks.')):
            stored = db.execute('SELECT text FROM project_message WHERE id=?', (sent[name],)).fetchone()[0]
            assert stored == text, (name, stored)
        kept = chat_views.read(db, pid, sent['with view'])
        assert chat_views.read(db, pid, sent['broken view']) == [] and chat_views.read(db, pid, sent['no view']) == []
    assert len(kept) == 1 and kept[0]['revision'] == rev and kept[0]['parts'] == ['clamp'] and kept[0]['canvas'] == CANVAS, kept
    assert kept[0]['view']['camera'] == sent_view['camera'] and kept[0]['view']['app'] == app, kept[0]['view']
    assert kept[0]['view']['hidden'] == ['bar', 'review-copy-1'] and 'evil' not in kept[0]['view'] and 'shell' not in kept[0], kept[0]
    print('route: the words stored as sent; the view and revision kept beside them, cleaned; a broken view sends the message without one')

    # 2. The turn: the view reaches the agent on its message, and the agent's render and zoom use it.
    seen = {}

    async def prepare(*args, **kwargs):
        return dict(requirements=None, readings=[], inputs=[], sourceDigest='view-check')

    async def generate(prompt, instructions, tools, **options):
        data = json.loads(prompt)
        current = data['conversation'][-1]
        handlers = {t.name: t for t in tools}
        seen[current['id']] = dict(conversation=data['conversation'], instructions=instructions, schema=handlers['render'].schema)
        if current.get('views'):
            drawn = await handlers['render'].handler({'viewpoint': current['views'][0]})
            ident = drawn['content'][0]['text'].split()[1]
            closer = await handlers['zoom'].handler({'id': ident, 'region': [0.25, 0.25, 0.75, 0.75]})
            seen[current['id']].update(drawn=drawn, closer=closer)
        return 'Seen.'
    with mock.patch('brief_editor.prepare', prepare), mock.patch('codex_generator.generate', generate):
        chat.run(pid, sent['with view'])
    assert set(seen) == set(sent.values()), (sorted(seen), sent)
    first = seen[sent['with view']]
    message = first['conversation'][-1]
    assert message['id'] == sent['with view'] and message['text'] == words and message['views'] == kept, message
    assert all('views' not in m for m in seen[sent['no view']]['conversation']), 'views ride on their own message only'
    assert 'render with viewpoint' in first['instructions'] and first['schema']['properties']['viewpoint'] == {'type': 'object'}
    text = first['drawn']['content'][0]['text']
    assert f'revision {rev}' in text and 'the view the owner attached: a perspective camera' in text and '1 components drawn' in text, text
    picture = Image.open(io.BytesIO(base64.b64decode(first['drawn']['content'][1]['data'])))
    assert picture.size == (1200, 840), picture.size          # (the page's view in its own shape)
    assert 'drawn again at full detail' in first['closer']['content'][0]['text'], first['closer']['content'][0]['text']
    print('agent: its prompt carries the view and revision on that message only; its render draws the view (the hidden bar left out); zoom draws a part again')

    # 3. The camera matches the page: outlines where the page's projection puts the corners.
    W, H = render.picture_size(CANVAS)
    with projects.database() as db:
        _, _, items, _ = render.scene(db, pid, rev, hide=['bar'])
    lo, hi = items[0]['V'].min(0), items[0]['V'].max(0)
    worst = {}
    for name, orbit, shift in (('perspective', app, 0.0), ('orthographic', dict(app, ortho=True, dist=180.0), 0.0),
                               ('perspective under a docked panel', dict(app, yaw=-2.2, pitch=0.9), 0.18)):
        view = page_view(orbit)
        image, _ = render.draw_camera(items, render.exact_camera(view), W, H, shift=shift)
        want = page_pixels(corners(lo, hi), orbit, W, H, shift)
        expected = np.array([want[:, 0].min(), want[:, 0].max(), want[:, 1].min(), want[:, 1].max()])
        found = outline_box(image)
        assert np.abs(found - expected).max() <= 2.5, (name, found.round(1), expected.round(1))
        rounded, _ = render.draw_camera(items, view['camera'], W, H, shift=shift)          # (the page's rounded camera alone: within a few pixels)
        assert np.abs(outline_box(rounded) - expected).max() <= 6, (name, 'rounded camera', outline_box(rounded), expected.round(1))
        worst[name] = float(np.abs(found - expected).max())
    print('camera: the clamp\'s outline where the page\'s own projection puts it, at most',
          ', '.join(f'{v:.1f} px off ({k})' for k, v in worst.items()))
    with projects.database() as db:
        def drawn(view, **extra):
            out = render.render(db, pid, dict(viewpoint=dict(dict(view=view, revision=rev, canvas=CANVAS), **extra)))
            ident = out['content'][0]['text'].split()[1]
            return out['content'][0]['text'], json.loads((render.render_folder(pid) / (ident + '.json')).read_text())
        text, record = drawn(page_view(app, isolated=['bar']))
        assert '1 components drawn' in text and 'clamp' in record['hide'] and 'bar' not in record['hide'], (text, record['hide'])
        text, record = drawn(page_view(app, review=dict(section=dict(on=True, ax=0, off=20, flip=False))))
        assert 'cut by the section plane through (20, 0, 0)' in text and record['section']['normal'] == [1.0, 0.0, 0.0], (text, record['section'])
        text, record = drawn(page_view(app), revision=rev1)
        assert f'revision {rev1}' in text and '1 components drawn' in text and record['revision'] == rev1, text
        text, _ = drawn(page_view(app, fold=0.5, xray='clamp'))
        assert 'not drawn: the motion position' in text and 'X-ray' in text, text
        try:
            drawn(page_view(app), pose='position-9-9')
        except ValueError as exc:
            assert 'no position' in str(exc), str(exc)
        else:
            raise AssertionError('an unknown position is drawn')
    print('view: isolated and hidden parts, the section plane, the revision as attached; what it cannot draw is named; an unknown position refused')


if __name__ == '__main__':
    run()
    print('PASS check_chat_view')
