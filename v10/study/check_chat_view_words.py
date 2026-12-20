"""The agent's render of a view attached to a chat message puts no words of its own on the screen, and tells the agent
what it could not draw.

1. Activity: its task title and result are any render's ('Render CAD · views', 'views render · R<n>').
2. Its picture has no title of its own (a render can become a question's picture); the text beside it says what it is.
3. What the page showed and the render cannot draw is named: an X-ray part, an X-ray set or the X-ray display (the
   other parts as ghosts), see-through parts or the see-through display."""
import asyncio
import base64
import io
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))


def run():
    from PIL import Image
    import cad_history as cad
    import project_render as render
    import projects

    projects.initialize()
    with projects.database() as db:
        pid = projects.create(db, 'View words check')
        rev = cad.commit(db, pid, dict(base=0, component='block', message='Block', definition=dict(name='Block', tip=1, features=[
            dict(id='blank', type='block', args=dict(width=40, depth=30, height=20))])), 'Check')
        db.commit()
    eye, target = np.array([160.0, -200.0, 140.0]), np.array([20.0, 15.0, 10.0])
    camera = dict(type='perspective', camera_view_point=eye.tolist(), camera_direction=((target - eye) / np.linalg.norm(target - eye)).tolist(),
                  camera_up_vector=[0.0, 0.0, 1.0], field_of_view=32.0)

    def attached(**view):
        return dict(view=dict(view, camera=camera), revision=rev, canvas=[1000, 700])

    # 1. The render tool as the project conversation registers it: the task's title and result in a render's usual words.
    handlers, tasks = {}, []

    def tool(name, description, fields, optional=()):
        def keep(handler):
            handlers[name] = handler
            return handler
        return keep

    def tracked(title, kind, ws, operation, ids=(), revision=None, media=False):
        result = operation()
        tasks.append((title, result.get('summary', title)))
        return result

    def worker(script, args, data):
        with projects.database() as db:
            return render.render(db, pid, data)
    render.register(tool, tracked, worker, pid, 1)
    out = asyncio.run(handlers['render']({'viewpoint': attached()}))
    assert tasks == [('Render CAD · views', f'views render · R{rev}')], tasks
    print('Activity:', ' / '.join(tasks[0]))

    # 2. No title drawn on the picture: its top strip is the page white; the text names the view.
    picture = Image.open(io.BytesIO(base64.b64decode(out['content'][1]['data']))).convert('L')
    strip = np.asarray(picture)[:30, :picture.size[0] // 2]
    assert strip.min() >= 250, ('a title drawn on the picture', int(strip.min()))
    assert 'the view the owner attached: a perspective camera' in out['content'][0]['text'], out['content'][0]['text']
    print('picture: no title of its own; the text says what it shows')

    # 3. What it cannot draw is named.
    with projects.database() as db:
        for view, words in ((dict(xray='block'), 'not drawn: X-ray'), (dict(review=dict(xset=['block'])), 'not drawn: X-ray'),
                            (dict(review=dict(display='xray', selection=['block'])), 'not drawn: X-ray'),
                            (dict(transparent=['block']), 'not drawn: see-through parts'), (dict(review=dict(display='see')), 'not drawn: see-through parts')):
            text = render.render(db, pid, dict(viewpoint=attached(**view)))['content'][0]['text']
            assert words in text, (view, text)
        plain = render.render(db, pid, dict(viewpoint=attached(review=dict(display='solid'))))['content'][0]['text']
        assert 'not drawn' not in plain, plain
    print('not drawn: an X-ray part, set or display and see-through parts or display are named; a plain view names nothing')


if __name__ == '__main__':
    run()
    print('PASS check_chat_view_words')
