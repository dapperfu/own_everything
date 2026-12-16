"""The project conversation's CAD tools in the agent's own Python (no CadQuery, no numpy): design describes the
3D feature schema, edit saves placed features and a CadQuery script, and render, zoom and web_image are
registered and answer with images through the CAD worker. No agent turn is started."""
import asyncio
import base64
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))


def run():
    try:
        import numpy  # noqa: F401
        has_numpy = True
    except ModuleNotFoundError:
        has_numpy = False
    import project_chat as chat
    import project_queue as queue
    import projects
    projects.initialize()
    with projects.database() as db:
        pid = projects.create(db, 'Agent tools')
        mid, _ = queue.enqueue(db, pid, 'Make a bar clamp.', 'agent-cad-tools-0001', 'codex')
        db.execute("UPDATE project_message SET state='pending' WHERE id=?", (mid,))
    tools = {t.name: t for t in chat.project_tools(pid, mid, 'codex')}
    for name in ('render', 'zoom', 'web_image'):
        schema = tools[name].schema
        assert schema['type'] == 'object' and schema['additionalProperties'] is False
        json.dumps(schema)
    assert tools['render'].schema['required'] == [] and tools['zoom'].schema['required'] == ['id'] and tools['web_image'].schema['required'] == ['url']
    assert 'render' in tools['edit'].description and 'plane' in tools['edit'].description

    def call(name, **args):
        reply = asyncio.run(tools[name].handler(args))
        assert not reply.get('isError'), reply
        return reply['content']

    design = json.loads(call('design')[0]['text'])
    guide = design['features3d']
    assert design['featureFields']['hole']['argsWithPlane'] == ['diameter'] and 'thread' in design['featureFields']['hole']['keys']
    assert {'crossBore', 'revolve', 'circularPattern', 'script', 'filletEdges', 'cutByComponent'} <= set(guide['examples'])
    clamp = dict(id='clamp', type='script', source=guide['examples']['script']['source'], args=dict(bar=31.8, wall=5, width=24))
    saved = json.loads(call('edit', json=json.dumps(dict(base=0, component='clamp', message='Scripted bar clamp', definition=dict(
        name='Bar clamp', tip=2, features=[clamp, dict(guide['examples']['crossBore'], id='m4', plane=dict(face='+Z'), args=dict(x=12, y=0, diameter=4))]))))[0]['text'])
    revision = saved['revision']
    text, image = call('render', revision=revision, view='iso')
    assert text['type'] == 'text' and 'revision ' + str(revision) in text['text'] and image['type'] == 'image'
    assert base64.b64decode(image['data'])[:8] == b'\x89PNG\r\n\x1a\n'
    render_id = text['text'].split()[1]
    text, image = call('zoom', id=render_id, region=[.25, .25, .75, .75])
    assert 'drawn again' in text['text'] and image['type'] == 'image'
    try:
        asyncio.run(tools['web_image'].handler({'url': 'ftp://example.org/a.png'}))
    except ValueError as exc:
        assert 'https' in str(exc)
    else:
        raise AssertionError('web_image accepted a non-https URL')
    print('Agent Python' + ('' if has_numpy else ' (without numpy)') + ': design lists the 3D schema and examples; '
          'edit saved a script clamp with a placed hole; render and zoom returned images through the CAD worker; web_image refused ftp.')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA'] = tmp
        os.environ['BOARD_WORK_EVENTS'] = str(Path(tmp) / 'events.jsonl')
        os.environ['BOARD_JOB_DIRECTORY'] = str(Path(tmp) / 'jobs')
        run()
