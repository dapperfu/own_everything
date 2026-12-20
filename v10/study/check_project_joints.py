"""Projects save joints in their feature document, and the server reads them everywhere it read the earlier station axes. It asks:
1. Does a {joints, positions} save store joints and named positions, with their station records beside them under 'adjustments' (the
   field a server still running the earlier code reads), and does the project page's data serve project.joints, project.positions (each
   with its server pose) and still project.adjustments, the stations the page reads today?
2. Does an {adjustments} save, as agents sent before, still work, stored as the same joints, giving the same poses, scenes and the
   same travel and pose signatures byte for byte as the earlier field, while a revision saved before keeps its adjustments as they were?
3. Do joints win over adjustments whenever the field exists, an empty joints save retiring them (no removal blocker, no station left)?
   Does a removal of the component a joint hangs from stop with the joint named? Do positions left out of a later save stay when they
   still fit, and go when their stations do not?
4. Does an export whose kin carries joints import (with or without its frames), and does its page data serve those joints, still
   frames for the page when it has none, and refuse joints that do not form a tree?
5. Do the agent's tools speak joints: design lists joints, poses (pose ID -> values), positions, a joint example and instructions
   (no adjustments fields), edit saves that example as given, a design step saves {joints, positions} in one revision counting the
   joints' moving roots as touched, and edit still takes the earlier {adjustments}?
6. Are the page document's cache file and the posed analysis preview keyed to joint_model.py, so a change to it alone makes new ones?
7. Between a merge and the restart of a server still running the earlier code (which reads only 'adjustments'), does that server read a
   revision saved with joints as this code does: the same poses, transforms, travel tasks, and pose and travel signatures?"""
import asyncio
import contextlib
import copy
import gzip
import io
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))


def run(folder):
    import cad_history as cad
    import joint_model as J
    import projects, project_checks as checks
    import project_view as view
    from project_import import document
    projects.initialize()
    with projects.database() as db:
        pid = projects.create(db, 'Jointed stage'); rid = 0
        def box(key, origin, parent=None):
            nonlocal rid
            shape = dict(name=key.capitalize(), features=[dict(id='blank', type='block', args=dict(width=2, depth=2, height=2))], tip=1,
                         placement=dict(origin=origin, **({'parent': parent} if parent else {})))
            rid = cad.commit(db, pid, dict(base=rid, component=key, message=key, definition=shape), 'Test')
        box('base', [0, 0, 0]); box('carriage', [10, 0, 0], 'base'); box('sensor', [3, 0, 0], 'carriage')
        joints = [dict(id='turn', name='Yaw', type='revolute', parent='base', child=['carriage'], axis=[0, 0, 1], origin=[0, 0, 0], home=0, stations=[0, 90]),
                  dict(id='reach', name='Reach', type='prismatic', parent='carriage', child=['sensor'], axis=[1, 0, 0], home=5, stations=[5, 15, 25])]
        named = [dict(id='far', name='Far out', joints=dict(turn=90, reach=25))]
        bare = rid
        rid = jointed = cad.commit(db, pid, dict(base=rid, message='Joints', joints=joints, positions=named), 'Test')
        _, doc = cad.rev(db, pid, rid)
        assert doc.get('adjustments') == [J.station(r) for r in doc['joints']], 'the station records beside the joints'
        assert [j['id'] for j in doc['joints']] == ['turn', 'reach'] and doc['positions'] == named, doc.keys()
        assert doc['joints'][0]['limits'] == [0, 90] and doc['joints'][1]['parent'] == 'carriage'
        page = view.document(db, pid, rid, 'riding')['data']['project']
        assert page['joints'] == doc['joints'] and page['positions'] == [dict(named[0], pose='position-1-2')], page['positions']
        assert page['adjustments'] == J.axes(doc) and [a['kind'] for a in page['adjustments']] == ['pivot', 'slide'] and len(page['poses']) == 6
        try: cad.commit(db, pid, dict(base=rid, message='Again', joints=joints, positions=named), 'Test')
        except ValueError as exc: assert 'already saved' in str(exc), exc
        else: raise AssertionError('the same joints saved twice')
        # 2. the earlier input, on a second project with the same parts: the same records, poses, scenes and signatures
        other = projects.create(db, 'Station stage'); orid = 0
        for key, origin, parent in (('base', [0, 0, 0], None), ('carriage', [10, 0, 0], 'base'), ('sensor', [3, 0, 0], 'carriage')):
            shape = dict(name=key.capitalize(), features=[dict(id='blank', type='block', args=dict(width=2, depth=2, height=2))], tip=1,
                         placement=dict(origin=origin, **({'parent': parent} if parent else {})))
            orid = cad.commit(db, other, dict(base=orid, component=key, message=key, definition=shape), 'Test')
        axes = [dict(id='turn', label='Yaw', kind='pivot', axis=[0, 0, 1], pivot=[0, 0, 0], roots=['carriage'], stations=[0, 90], reference=0),
                dict(id='reach', label='Reach', kind='slide', axis=[1, 0, 0], roots=['sensor'], stations=[5, 15, 25], reference=5)]
        before = orid
        orid = cad.commit(db, other, dict(base=orid, message='Stations', adjustments=axes), 'Test')
        _, odoc = cad.rev(db, other, orid)
        assert odoc.get('adjustments') == axes == J.axes(odoc) and 'joints' not in cad.rev(db, other, before)[1]
        legacy = dict(copy.deepcopy(odoc), adjustments=axes); legacy.pop('joints')          # (a revision saved before joints: its adjustments as stored)
        assert checks.adjustment_signature(legacy) == checks.adjustment_signature(odoc) == checks.adjustment_signature(doc), 'travel signatures'
        for pose in cad.positions.stations(axes):
            assert checks.pose_signature(legacy, None, pose) == checks.pose_signature(odoc, None, pose), pose
            assert cad.positions.transforms(legacy, pose) == cad.positions.transforms(odoc, pose) == cad.positions.transforms(doc, pose), pose
        scene = lambda p, r, pose: sorted((m['id'], m['v']) for m in json.loads(gzip.decompress(cad.project_scene(db, p, r, pose))))
        assert scene(other, orid, 'position-1-2') == scene(pid, rid, 'position-1-2') != scene(pid, rid, 'riding'), 'the same scene from either input'
        assert view.document(db, other, orid, 'position-1-1')['data']['project']['adjustments'] == axes
        stored = dict(copy.deepcopy(odoc), adjustments=axes); stored.pop('joints')          # (a head saved before joints existed, as the old code stored it)
        orid = cad.append(db, other, orid, stored, 'Test', 'Saved before joints', [])
        assert cad.design_review(other, orid, cad.rev(db, other, orid)[1])['adjustments'] == axes
        assert view.document(db, other, orid, 'riding')['data']['project']['joints'] == J.of(odoc), 'old adjustments are served as joints'
        orid = cad.commit(db, other, dict(base=orid, message='Wider reach', joints=[joints[0], dict(joints[1], stations=[5, 15, 30])]), 'Test')
        _, odoc = cad.rev(db, other, orid)
        assert odoc.get('adjustments') == J.axes(odoc) and J.axes(odoc)[1]['stations'] == [5, 15, 30], 'a joints save writes its own stations over the earlier field'
        try: cad.commit(db, other, dict(base=orid, message='Mixed', adjustments=axes, joints=joints), 'Test')
        except ValueError as exc: assert 'not both' in str(exc), exc
        else: raise AssertionError('joints and adjustments together')
        # 3. precedence, an empty save, the parent's removal, positions kept or dropped
        both = dict(copy.deepcopy(doc), adjustments=axes[:1]); both['joints'] = doc['joints'][1:]
        assert [a['id'] for a in J.axes(both)] == ['reach'], 'joints win over adjustments'
        try: cad.commit(db, pid, dict(base=rid, message='Removal', removeComponents=['base']), 'Test')
        except ValueError as exc: assert 'Operating adjustment Yaw → base' in str(exc), exc
        else: raise AssertionError('the component a joint hangs from was removed')
        rid = cad.commit(db, pid, dict(base=rid, message='Longer reach', joints=[joints[0], dict(joints[1], stations=[5, 15, 25, 35])]), 'Test')
        assert cad.rev(db, pid, rid)[1]['positions'] == named, 'a position that still fits stays'
        rid = cad.commit(db, pid, dict(base=rid, message='Short reach', joints=[joints[0], dict(joints[1], stations=[5, 15])]), 'Test')
        assert 'positions' not in cad.rev(db, pid, rid)[1], 'a position off the new stations goes'
        rid = cad.commit(db, pid, dict(base=rid, message='Fixed again', joints=[]), 'Test')
        _, doc = cad.rev(db, pid, rid)
        assert doc['joints'] == [] and doc.get('adjustments') == [] and J.axes(dict(doc, adjustments=axes)) == [] and cad.design_review(pid, rid, doc)['poses'] == ['riding']
        assert list(checks.adjustment_tasks(db, pid, rid, doc)) == []
        rid = cad.commit(db, pid, dict(base=rid, message='Remove the sensor', removeComponents=['sensor']), 'Test')
        assert bare < rid and 'joints' not in cad.rev(db, pid, bare)[1], 'the revision before the joints keeps none'
        # 4. imports: joints with frames, joints only, joints that do not form a tree
        from project_view import pack, IDENTITY
        tri = dict(id='main', v=[[0, 0, 0], [4, 0, 0], [0, 2, 0]], f=[[0, 1, 2]])
        model, packed = pack([tri], {'main': {}})
        model['parts'][0]['body'] = 'arm'
        kin_joints = dict(joints=[dict(id='swing', name='Swing', type='revolute', parent='frame', child='arm', origin=[0, 0, 0], axis=[0, 0, 1], limits=[0, 90])],
                          positions=[dict(id='up', name='Up', joints=dict(swing=90))], motions=[], springs=[], base=dict(floor=False))
        def archive(kin):
            return ('<script>window.BOARD=' + json.dumps(dict(parts=model, kin=kin)) + ';</script>'
                    '<script id="meshdata" type="application/octet-stream">' + packed + '</script>').encode()
        framed = dict(bodies=['arm'], seq=IDENTITY, steer=IDENTITY, fold=[0], tilt=[0], steerFrom=0, steerStep=1, steps=[], mech=[], **kin_joints)
        assert document(archive(framed))[2]['kin']['joints'] == kin_joints['joints']
        only = dict(bodies=['arm'], **kin_joints)
        source = folder / 'jointed.html'; source.write_bytes(archive(only))
        imported = projects.create(db, 'Imported joints'); projects.attach_model(db, imported, source)
        head, _ = cad.rev(db, imported)
        served = view.document(db, imported, head, 'riding')['data']
        kin = served['kin']
        assert kin['joints'] == kin_joints['joints'] and kin['positions'] == kin_joints['positions'] and kin['mech'] == [] and kin['fold'] == [0]
        assert kin['bodies'] == ['arm'] and kin['seq'] == IDENTITY and served['parts']['parts'][0]['body'] == 'arm', 'still frames beside the joints'
        loop = dict(only, joints=[dict(kin_joints['joints'][0], parent='arm', child='arm')])
        try: document(archive(loop))
        except ValueError as exc: assert 'moves its own parent' in str(exc), exc
        else: raise AssertionError('joints that are no tree were imported')
        earlier_server(db, pid, jointed)
    cache_keys(pid, jointed)
    agent_tools()
    print('project joints: a joints save stores joints and positions, their station records beside them, and serves them beside the stations '
          'the page reads; the earlier adjustments still save, as the same joints, poses, scenes and signature bytes; joints win over adjustments, '
          'an empty save retires them; the parent blocks its removal; positions stay or go with their stations; exports with joints import and '
          'serve them; the agent\'s design, edit and design step speak joints and edit still takes adjustments; the page document and the posed '
          'analysis preview are keyed to joint_model.py; a server running the earlier code reads a joints revision with the same poses, '
          'transforms, travel tasks and signatures')


def cache_keys(pid, rid):
    """6. the page document's cache file (project_view.run) and the posed analysis preview (preview_path), with joint_model.py as it is
    and with it changed (read as one more line), in this process only"""
    import joint_model as J
    import project_view as view
    from project_analysis_cache import preview_path
    model = Path(J.__file__).resolve(); real = Path.read_bytes
    def keys():
        out = io.StringIO(); argv = sys.argv; sys.argv = ['project_view.py', pid, str(rid), 'riding']
        try:
            with contextlib.redirect_stdout(out): view.run()
        finally: sys.argv = argv
        return Path(out.getvalue().split()[-1]).name, preview_path(pid, rid, b'', 'position-1-1')
    before = keys()
    Path.read_bytes = lambda self: real(self) + (b'\n# changed\n' if self.resolve() == model else b'')
    try: after = keys()
    finally: Path.read_bytes = real
    assert before[0] != after[0], 'the page document is keyed to joint_model.py'
    assert before[1] != after[1], 'the posed analysis preview is keyed to joint_model.py'
    assert keys() == before, 'the same keys once joint_model.py reads as it is'


def earlier_server(db, pid, rid):
    """7. the earlier code reads only 'adjustments' (it knows no joints): this revision as it sees it against this code reading its joints"""
    import cad_history as cad
    import joint_model as J
    import project_checks as checks
    _, doc = cad.rev(db, pid, rid)
    earlier = {k: v for k, v in doc.items() if k not in ('joints', 'positions')}
    assert doc['joints'] and doc.get('adjustments') == J.axes(doc) == J.axes(earlier), 'the earlier code reads the joints\' station records'
    review = cad.design_review(pid, rid, doc)
    assert cad.design_review(pid, rid, earlier) == review and len(review['poses']) == 6, review['poses']
    for pose in review['poses']:
        assert checks.pose_signature(earlier, None, pose) == checks.pose_signature(doc, None, pose), ('pose signature', pose)
        assert cad.positions.transforms(earlier, pose) == cad.positions.transforms(doc, pose), ('transforms', pose)
    assert checks.adjustment_signature(earlier) == checks.adjustment_signature(doc), 'travel signature'
    tasks = list(checks.adjustment_tasks(db, pid, rid, doc))
    assert tasks and list(checks.adjustment_tasks(db, pid, rid, earlier)) == tasks, 'the BOM\'s travel tasks'


def agent_tools():
    import cad_history as cad
    import cad_batch
    import joint_model as J
    import project_chat as chat
    import project_queue as queue
    import projects
    with projects.database() as db:
        pid = projects.create(db, 'Agent joints')
        mid, _ = queue.enqueue(db, pid, 'Make a sliding stage.', 'agent-joints-0001', 'codex')
        db.execute("UPDATE project_message SET state='pending' WHERE id=?", (mid,))
    tools = {t.name: t for t in chat.project_tools(pid, mid, 'codex')}
    def call(name, **args):
        reply = asyncio.run(tools[name].handler(args)); assert not reply.get('isError'), reply
        return json.loads(reply['content'][0]['text'])
    assert 'joints' in tools['edit'].description and 'adjustments' not in tools['edit'].description
    rid = 0
    for key, origin, parent in (('base', [0, 0, 0], None), ('carriage', [10, 0, 0], 'base'), ('sensor', [3, 0, 0], 'carriage')):
        shape = dict(name=key.capitalize(), features=[dict(id='blank', type='block', args=dict(width=2, depth=2, height=2))], tip=1,
                     placement=dict(origin=origin, **({'parent': parent} if parent else {})))
        rid = call('edit', json=json.dumps(dict(base=rid, component=key, message=key, definition=shape)))['revision']
    design = call('design')
    assert {'joints', 'poses', 'positions', 'jointExample', 'jointInstructions'} <= set(design) and not {'adjustments', 'adjustmentExample', 'adjustmentInstructions'} & set(design), sorted(design)
    assert design['joints'] == [] and design['poses'] == {} and 'stations' in design['jointInstructions'] and 'prismatic' in design['jointInstructions']
    example = design['jointExample']
    rid = call('edit', json=json.dumps(dict(example, base=rid)))['revision']
    design = call('design')
    assert [j['id'] for j in design['joints']] == ['height'] and design['positions'] == example['positions'], design['joints']
    assert design['poses'] == {'riding': [40], 'position-1': [60], 'position-2': [80]}, design['poses']
    step = dict(joints=[example['joints'][0], dict(id='reach', name='Reach', type='prismatic', parent='carriage', child=['sensor'], axis=[1, 0, 0], home=0, stations=[0, 5])],
                positions=[dict(id='out', name='Out', joints=dict(height=80, reach=5))])
    assert cad_batch.touched(step) == {'carriage', 'sensor'}, 'a joints change touches its moving roots'
    with projects.database() as db:
        done = cad_batch.commit_batch(db, pid, dict(base=rid, message='Joints in one step', changes=[step]), 'Test')
        doc = cad.rev(db, pid, done['revision'])[1]
    assert done['steps'] == 1 and [j['id'] for j in doc['joints']] == ['height', 'reach'] and doc['positions'] == step['positions']
    assert doc.get('adjustments') == J.axes(doc), 'a design step keeps the station records beside the joints'
    old = [dict(id='height', label='Height', kind='slide', axis=[0, 0, 1], roots=['carriage'], stations=[40, 70], reference=40)]
    rid = call('edit', json=json.dumps(dict(base=done['revision'], message='Earlier stations', adjustments=old)))['revision']
    with projects.database() as db:
        doc = cad.rev(db, pid, rid)[1]
    assert doc.get('adjustments') == old == J.axes(doc) and 'positions' not in doc, 'the earlier input, saved as joints; the step\'s position no longer fits'


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as temp:
        os.environ['BOARD_WORK_DATA'] = temp
        run(Path(temp))
