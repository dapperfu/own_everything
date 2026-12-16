"""The assembly guide the project agent authors (10 Dec 2026): its chapters, order and step text (fastener, tool, torque, hold
note) are saved with the revision through the assembly_guide tool; the guide JSON and the PDF follow that order and print that text
under each picture; every step is still checked on the CAD (a part after what it sits on), and a reference object is never installed.
Also: the tool library knows metric sockets 14 to 32 mm from the maker's data, and the PDF draws a reference object as a ghost."""
import asyncio
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'work'), str(ROOT / 'page')]


def run(tmp):
    import cad_history as cad
    import project_assembly as guides
    import project_turn
    import projects as store
    store.initialize()
    with store.database() as db:
        pid = store.create(db, 'Bar collars')

    def f(i, t, **args):
        return dict(id=i, type=t, args=args)

    def save(base, part, definition):
        with store.database() as db:
            return cad.commit(db, pid, dict(base=base, component=part, definition=definition, message='Add ' + part), 'Test')

    def collar(name, z):
        return dict(name=name, tip=4, placement=dict(parent='bar', origin=[-30, -30, z]), manufacturing=dict(material='PETG', process='FDM printing'),
                    features=[f('blank', 'block', width=60, depth=60, height=10), f('bore', 'hole', x=30, y=30, diameter=32),
                              f('hole-a', 'hole', x=8, y=30, diameter=5.5), f('hole-b', 'hole', x=52, y=30, diameter=5.5)],
                    mates=[dict(part='bar', axis=[0, 0, 1], travel=100, retention='fixed', primary=True)])

    def screw(x):
        return dict(name='Screw ISO 4762 M5x25', features=[f('stock', 'cylinder', diameter=5, height=25)], tip=1, placement=dict(parent='bar', origin=[x, 0, 38]),
                    manufacturing=dict(purchase=dict(manufacturer='Bossard', mpn='BN 610 M5x25', catalog='https://www.bossard.com/eshop/')),
                    mates=[dict(part='lower', axis=[0, 0, 1], travel=40, retention='fixed', primary=True, fastening='tighten',
                                tool=dict(face=[0, 0, 25], axis=[0, 0, 1], hexMm=4, diameter=4, length=75, handleDiameter=20)), dict(part='upper')])

    r = save(0, 'bar', dict(name='Seat post 31.8 mm', role='reference', features=[f('tube', 'cylinder', diameter=31.8, height=120)], tip=1))
    r = save(r, 'lower', collar('Lower collar', 40))
    r = save(r, 'upper', collar('Upper collar', 50))
    r = save(r, 'screw-a', screw(-22))
    r = save(r, 'screw-b', dict(instanceOf='screw-a', name='Screw ISO 4762 M5x25', placement=dict(parent='bar', origin=[22, 0, 38]),
                                mates=screw(22)['mates']))

    def story(rev):
        with store.database() as db:
            viewer = guides.generate(db, pid, rev, Path(tmp) / 'guides' / str(rev), False, viewer=True)
        return [op for section in viewer['story']['variants']['project'] for op in section['ops']], viewer

    # the planned guide (nothing authored): the reference bar is the station, never installed
    planned, viewer = story(r)
    assert not any('bar' in op['ids'] for op in planned) and viewer['unassignedParts'] == [], viewer['unassignedParts']
    with store.database() as db:
        chapters, _, _ = guides.compile_chapters(db, pid, r, cad.rev(db, pid, r)[1]['parts'], b'')
    assert chapters[0]['title'] == 'Fit to Seat post 31.8 mm' and all(op['mode'] != 'place' or op['ids'] != ['bar'] for op in chapters[0]['ops'])

    # the agent's tool: read the parts, save the guide (one revision), refuse what cannot be built
    outputs = lambda obj: {'content': [{'type': 'text', 'text': json.dumps(obj)}]}
    tracked = lambda title, kind, ws, operation, ids=(), revision=None, media=False: outputs(operation())

    class Tool:
        def __init__(self, name, description, fields, handler, optional=()):
            self.name, self.description, self.handler = name, description, handler
    tool = {t.name: t for t in project_turn.tools(pid, 1, 'claude', Tool, tracked, outputs)}['assembly_guide']
    call = lambda request: json.loads(asyncio.run(tool.handler({'json': json.dumps(request)}))['content'][0]['text'])
    read = call({'read': True})
    assert read['revision'] == r and {p['id']: p['role'] for p in read['parts']}['bar'] == 'reference' and read['example']['chapters']
    assert {p['id']: p['sitsOn'] for p in read['parts']}['screw-b'] == 'lower'
    steps = [dict(parts=['lower'], text='Slide the lower collar down the bar to the mark.', hold='Hold it at the mark by hand.'),
             dict(parts=['upper'], text='Slide the upper collar on top, holes over holes.'),
             dict(parts=['screw-a', 'screw-b'], title='Screw the collars together', text='Drive both screws down through the upper collar into the lower one, alternating.',
                  fastener='ISO 4762 M5x25 A2-70', tool='4 mm hex key', torqueNm=4)]
    guide = dict(chapters=[dict(title='Clamp the collars to the seat post', base='bar', steps=steps)])
    for wrong, words in ((dict(chapters=[dict(title='x', base='bar', steps=[dict(parts=['bar'], text='Fit the bar.')])]), 'never installed'),
                         (dict(chapters=[dict(title='x', base='bar', steps=[dict(parts=['nut'], text='Fit the nut.')])]), 'not a component'),
                         (dict(chapters=[dict(title='x', base='bar', steps=steps[:2] + [dict(parts=['lower'], text='Again.')])]), 'already installed'),
                         (dict(chapters=[dict(title='x', base='bar', steps=[dict(parts=['upper'], text='Fit it.', torqueNm=-1)])]), 'torqueNm')):
        try:
            call(dict(base=r, message='A wrong guide', guide=wrong))
        except ValueError as exc:
            assert words in str(exc), (words, str(exc))
        else:
            raise AssertionError('accepted a guide that ' + words)
    saved = call(dict(base=r, message='Author the guide', guide=guide))
    r2 = saved['revision']
    assert r2 == r + 1 and 'inspect_export' in saved['next']
    with store.database() as db:
        assert cad.rev(db, pid, r2)[1]['guide'] == guide, 'saved with the revision as authored'

    # the guide JSON follows the authored order and words; the check still runs on every step
    ops, viewer = story(r2)
    sections = viewer['story']['variants']['project']
    assert [s['title'] for s in sections] == ['Clamp the collars to the seat post'], [s['title'] for s in sections]
    assert [op['ids'] for op in ops] == [['lower'], ['upper'], ['screw-a', 'screw-b']], [op['ids'] for op in ops]
    assert [op['text'] for op in ops] == [s['text'] for s in steps]
    assert ops[0]['caption'] == 'Slide the lower collar down the bar to the mark. Hold: Hold it at the mark by hand.', ops[0]['caption']
    last = ops[-1]
    assert last['action'] == 'Screw the collars together' and last['torqueNm'] == 4 and {'ISO 4762 M5x25 A2-70', '4 mm hex key', '4 N·m'} <= set(last['specs']), last
    assert last['toolChecks'] and all(t['hexMm'] == 4 for t in last['toolChecks']), 'the tool reach is checked on the authored order'
    assert not any(op.get('accessHold') or op.get('obstruction') for op in ops), [(op['ids'], op.get('accessHold')) for op in ops]
    assert all('bar' in op['context'] or 'bar' in viewer['story']['parts'] for op in ops) and not any('bar' in op['ids'] for op in ops)

    # the PDF prints the step text under each picture, with the fastener, tool and torque
    with store.database() as db:
        pdf = guides.generate(db, pid, r2, Path(tmp) / 'pdf', True)['pdf']
    text = ' '.join(subprocess.check_output(['pdftotext', '-layout', str(Path(tmp) / 'pdf' / pdf), '-'], text=True).split())
    for words in ('Slide the lower collar down the bar to the mark.', 'Hold: Hold it at the mark by hand.', 'Slide the upper collar on top, holes over holes.',
                  'Drive both screws down through the upper collar', 'Screw the collars together', 'ISO 4762 M5x25 A2-70', '4 N·m', 'Clamp the collars to the seat post'):
        assert words in text, (words, text[:1500])

    # an authored order that is not buildable shows a hold on that step (the screws before the upper collar they pass through)
    with store.database() as db:
        r3 = cad.commit(db, pid, dict(base=r2, message='Screws first', guide=dict(chapters=[dict(title='Wrong order', base='bar', steps=[steps[0], steps[2], steps[1]])])), 'Test')
    held = [op for op in story(r3)[0] if op.get('accessHold')]
    assert [op['ids'] for op in held] == [['screw-a'], ['screw-b']] and all('Fit Upper collar first' in op['accessHold'] for op in held), [(op['ids'], op.get('accessHold')) for op in held]
    print('authored guide: order', [op['ids'] for op in ops], '· text, fastener, tool and torque in the guide JSON and the PDF · a wrong order holds')


def sockets():
    import cadquery as cq
    import numpy as np
    from assembly_access import DEEP_SOCKETS, SOCKET_FAMILIES, ToolSpace, socket_family
    from assembly_pdf import illustration
    metric = [14, 15, 16, 17, 18, 19, 21, 22, 24, 26, 27, 30, 32]
    assert all(size in DEEP_SOCKETS and socket_family(size)['model'] == 'STAHLWILLE 51' for size in metric)
    assert DEEP_SOCKETS[17] == (24., 16., 35., 64.3) and DEEP_SOCKETS[32] == (42.4, 29., 35., 63.9)
    assert SOCKET_FAMILIES['51']['socketLengthMm'] == 83 and SOCKET_FAMILIES['51']['source'].startswith('https://stahlwille.com/')
    assert socket_family(13)['model'] == 'STAHLWILLE 40L', 'the 1/4-inch sizes are unchanged'
    # a 17 mm nut on an M10 bolt standing 12 mm proud: the socket clears; a wall 10 mm from the axis stops its 24 mm wall
    plate = cq.Workplane('XY').box(200, 200, 10, centered=(True, True, False)).val()
    wall = cq.Workplane('XY').box(10, 80, 120, centered=(True, True, False)).translate((15, 0, 10)).val()
    face, axis = np.array([0., 0., 18.]), np.array([0., 0., 1.])
    found = ToolSpace({'plate': plate}).deep_socket({'plate'}, face, axis, 17, 8)
    assert found and found['model'] == 'STAHLWILLE 51 17' and found['outerDiameterMm'] == 24. and found['extension'] == '509/5', found
    info = {}
    assert ToolSpace({'plate': plate, 'wall': wall}).deep_socket({'plate', 'wall'}, face, axis, 17, 8, info) is None and info['blockedBy'] == ['wall'], info
    # the PDF draws a reference object as a ghost: a faint fill and a dashed outline, never in the step colours
    tri = np.array([[0, 1, 2], [0, 2, 3]], dtype=np.int32)
    panel = lambda x, half: np.array([[x, -half, -half], [x, half, -half], [x, half, half], [x, -half, half]], float)
    scene = {'bar': (panel(0, 40), tri, [150, 160, 165]), 'nut': (panel(3, 5), tri, [150, 160, 165])}
    op = dict(ids=['nut'], context=['bar'], mode='slide', camera=[0, 0], frame=[-5, -45, -45, 5, 45, 45])
    plain = np.asarray(illustration(scene, op, list(scene), op['frame'], size=(240, 240), up_axis='Z'))
    ghost = np.asarray(illustration(scene, op, list(scene), op['frame'], size=(240, 240), up_axis='Z', ghosts={'bar'}))
    dashed = np.all(ghost == (84, 96, 110), axis=-1).sum()
    assert dashed > 40 and not np.all(plain == (84, 96, 110), axis=-1).any(), dashed
    orange = lambda im: ((im[:, :, 0] > im[:, :, 1] * 1.8) & (im[:, :, 1] > im[:, :, 2] * 1.5)).sum()
    assert orange(ghost) > .8 * orange(plain) > 0, (orange(ghost), orange(plain))
    receiver = np.all(plain == plain[30, 120], axis=-1).sum()
    assert np.all(ghost[30, 120] > plain[30, 120]) and receiver > 1000, 'the reference is a faint ghost, lighter than a receiver'
    print('sockets 14-32 mm: STAHLWILLE 51 (%d sizes) with the maker\'s diameters and lengths; the PDF draws a reference as a dashed ghost' % len(metric))


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA'] = tmp
        os.environ.setdefault('BOARD_WORK_EVENTS', os.path.join(tmp, 'events.jsonl'))
        sockets()
        run(tmp)
