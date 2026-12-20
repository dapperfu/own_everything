"""The joint model (v10/work/joint_model.py), without the CAD kernel. It asks:
1. Does a revision saved with the earlier station axes ('adjustments') read as the same joints, give the same server poses (riding,
   position-i-j) and the same station records byte for byte, so its travel and pose signatures do not change? Do joints win over
   adjustments whenever the field exists, even empty?
2. Are fixed, continuous, planar and floating project joints, unknown parents, stations without home, a parent listed after the joint it
   carries, roots that do not ride with their parent and needs on a project refused, each in plain words?
3. Does pose() put a revolute, a prismatic, a ratio follower, a table follower, a rest and a spring exactly where matrices worked out by
   hand put them (within 1e-9 mm)?
4. Do needs (one value or one of several), motions (linear between keys, positions as keys) and named positions behave as documented,
   and does validate_model refuse a loop, a link moved twice, an unknown leader, a table that does not increase, motion times that do not
   increase and a value outside its limits?"""
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))
import joint_model as J
import project_positions as positions


def refused(fn, *args, words=''):
    try: fn(*args)
    except ValueError as exc:
        assert words.lower() in str(exc).lower(), (words, str(exc)); return str(exc)
    raise AssertionError('not refused: %s' % words)


def close(a, b, tol=1e-9):
    return all(abs(a[i][j] - b[i][j]) <= tol for i in range(4) for j in range(4))


def encode(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()          # (as cad_history.encode: what signatures hash)


def stations_read_alike():
    parts = dict(base=dict(tip=1), carriage=dict(tip=1, placement=dict(parent='base')), sensor=dict(tip=1, placement=dict(parent='carriage')))
    stored = positions.validate([dict(id='turn', label='Yaw', kind='pivot', axis=[0, 0, 1], pivot=[0, 0, 0], roots=['carriage'], stations=[0, 90.0], reference=0),
                                 dict(id='reach', label=' Reach ', kind='slide', axis=[1, 0, 0.0], roots=['sensor'], stations=[5, 15, 25], reference=5)], parts)
    old = dict(parts=parts, adjustments=stored)
    joints = J.of(old)
    assert [j['type'] for j in joints] == ['revolute', 'prismatic'] and joints[0]['origin'] == [0, 0, 0] and joints[1]['parent'] == 'carriage', joints
    assert joints[1]['name'] == 'Reach' and joints[0]['home'] == 0 and joints[0]['limits'] == [0, 90.0], joints
    saved, _ = J.validate_document(joints, parts)
    new = dict(parts=parts, joints=saved)
    assert J.axes(old) is stored, 'an old revision is read as stored'
    assert encode(J.axes(new)) == encode(stored), 'the station records (what the travel and pose signatures hash) are byte-identical'
    assert list(positions.stations(J.axes(new))) == list(positions.stations(stored)) == ['riding', 'position-0-1', 'position-0-2', 'position-1-0', 'position-1-1', 'position-1-2']
    for pose in positions.stations(stored):
        assert positions.transforms(new, pose) == positions.transforms(old, pose), pose
    both = dict(parts=parts, adjustments=stored, joints=saved[:1])
    assert [a['id'] for a in J.axes(both)] == ['turn'], 'joints win over adjustments'
    assert J.axes(dict(parts=parts, adjustments=stored, joints=[])) == [], 'an empty joints list retires the old axes'
    assert J.axes(None) == [] and J.of({}) == []
    return parts, saved


def project_refusals(parts, saved):
    base = dict(saved[0])
    for kind in ('fixed', 'continuous', 'planar', 'floating'):
        refused(J.validate_document, [dict(base, type=kind)], parts, words='slides (prismatic) or turns (revolute)')
    refused(J.validate_document, [dict(base, parent='nowhere')], parts, words='existing component')
    refused(J.validate_document, [dict(base, stations=[10, 90])], parts, words='include the home value')
    refused(J.validate_document, [dict(base, stations=[90, 0])], parts, words='must increase')
    refused(J.validate_document, [dict(base, child=['ghost'])], parts, words='native geometry')
    refused(J.validate_document, [dict(base, axis=[0, 0, 2])], parts, words='unit vector')
    refused(J.validate_document, [dict(saved[1], origin=[0, 0, 0])], parts, words='no origin')
    refused(J.validate_document, [dict(base, needs=[])], parts, words='do not take needs')
    refused(J.validate_document, [dict(base, colour='red')], parts, words='Unknown joint field')
    refused(J.validate_document, [dict(base, parent='carriage')], parts, words='moves its own parent')
    refused(J.validate_document, list(reversed(saved)), parts, words='List joint Yaw before Reach')
    refused(J.validate_document, [saved[0], dict(saved[1], parent='')], parts, words='hangs from the assembly frame')
    loose = dict(parts, spare=dict(tip=1))
    refused(J.validate_document, [saved[0], dict(saved[1], child=['sensor', 'spare'])], loose, words='spare must be placed on carriage')
    refused(J.validate_document, saved, parts, [dict(id='far', name='Far', joints=dict(turn=45))], words='one of that joint')
    refused(J.validate_document, saved + [dict(saved[1], id='again', name='Again')], parts, words='but sensor moves with joint Again')          # (one root, two joints: no tree)
    many = dict(parts, **{'p%d' % i: dict(tip=1) for i in range(6)})
    grid = [dict(id='p%d' % i, name='P%d' % i, type='prismatic', parent='', child=['p%d' % i], axis=[1, 0, 0], home=0, stations=[0, 1, 2]) for i in range(6)]
    refused(J.validate_document, grid, many, words='At most 256')
    refused(J.validate_document, grid + [dict(grid[0], id='p6')], many, words='at most six')
    named = [dict(id='far', name='Far out', joints=dict(turn=90, reach=25))]
    kept = J.validate_document(saved, parts, None, named)[1]
    assert kept == named, 'positions left out of a save keep the earlier ones that still fit'
    shrunk = [saved[0], dict(saved[1], stations=[5, 15], limits=[5, 15])]
    assert J.validate_document(shrunk, parts, None, named)[1] == [], 'an earlier position off the new stations is dropped'


def hand_poses():
    r2 = math.sqrt(0.5)
    model = dict(joints=[
        dict(id='turn', name='Turn', type='revolute', parent='ground', child='arm', origin=[10, 0, 0], axis=[0, 0, 1], limits=[-180, 180]),
        dict(id='slide', name='Slide', type='prismatic', parent='arm', child='slider', axis=[1, 0, 0], limits=[0, 50], home=5),
        dict(id='twin', type='revolute', parent='ground', child='twin', origin=[0, 0, 0], axis=[0, 1, 0], limits=[-360, 360], follows=dict(joint='turn', ratio=2)),
        dict(id='cam', type='prismatic', parent='ground', child='cam', axis=[0, 0, 1], limits=[0, 10], follows=dict(joint='slide', table=[[5, 0], [15, 10], [25, 10]])),
        dict(id='pin', name='Pin', type='prismatic', parent='ground', child='pin', axis=[0, 1, 0], limits=[0, 8], rests=dict(joint='slide', table=[[0, 0], [10, 6]])),
        dict(id='spin', name='Spin', type='continuous', parent='slider', child='wheel', origin=[30, 0, 0], axis=[0, 0, -1])],
        springs=[dict(link='coil', **{'from': dict(link='ground', point=[0, 0, 0]), 'to': dict(link='slider', point=[10, 0, 0])})])
    J.validate_model(model)
    B = J.pose(model, dict(turn=90, slide=15, pin=2, spin=90))
    rz90 = [[0, -1, 0, 10], [1, 0, 0, -10], [0, 0, 1, 0], [0, 0, 0, 1]]          # (90 degrees about z through (10, 0, 0))
    assert close(B['arm'], rz90), B['arm']
    assert close(B['slider'], J.mul(rz90, [[1, 0, 0, 10], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]])), 'the slide carried by the turn, 10 mm from its home'
    assert close(B['twin'], [[-1, 0, 0, 0], [0, 1, 0, 0], [0, 0, -1, 0], [0, 0, 0, 1]]), 'a ratio follower: twice the turn'
    assert close(B['cam'], [[1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 10], [0, 0, 0, 1]]), 'a table follower at its table value'
    assert close(B['pin'], [[1, 0, 0, 0], [0, 1, 0, 6], [0, 0, 1, 0], [0, 0, 0, 1]]), 'a rest lifts the set value 2 to its floor 6'
    assert close(J.pose(model, dict(slide=0, pin=2))['pin'], [[1, 0, 0, 0], [0, 1, 0, 2], [0, 0, 1, 0], [0, 0, 0, 1]]), 'above its floor the set value counts'
    spin = J.mul(J.mul(rz90, [[1, 0, 0, 10], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]), [[0, 1, 0, 30], [-1, 0, 0, 30], [0, 0, 1, 0], [0, 0, 0, 1]])
    assert close(B['wheel'], spin), 'a continuous joint turns about -z through its origin, after its parent'
    coil = J.pose(model, dict(turn=0, slide=25))['coil']          # (the slider 20 mm out: its end at x 30, so the coil from 0 to 10 stretches 3 times)
    assert close(coil, [[3, 0, 0, 0], [0, 1, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]), coil
    assert close(J.pose(model, {})['coil'], J.ident()), 'at home the coil is as drawn'
    carried = J.pose(model, dict(turn=90, slide=5))['coil']          # (the slider's end turned to (10, 0, 0) -> (10, 0, 0) about (10, 0, 0): unmoved)
    assert close(carried, J.ident()), carried
    tilt = J.stretch([0, 0, 0], [10, 0, 0], [0, 10, 0])
    assert close(tilt, [[0, -1, 0, 0], [1, 0, 0, 0], [0, 0, 1, 0], [0, 0, 0, 1]]), 'a spring turned onto its new end without stretching'
    assert abs(J.apply(J.rotation([0, 0, 0], [r2, r2, 0], 180), [1, 0, 0])[1] - 1) < 1e-12, 'half a turn about the diagonal swaps x and y'
    return model


def needs_motions(model):
    m = dict(model)
    m['joints'] = [dict(j, needs=[dict(joint='slide', at=[5, 25], hint='Out'), dict(joint='pin', at=0, hint='Lower')]) if j['id'] == 'turn' else j for j in model['joints']]
    J.validate_model(m)
    assert J.blocked(m, 'turn', {}) is None and J.blocked(m, 'turn', dict(slide=25)) is None, 'one of several values is enough'
    assert J.blocked(m, 'turn', dict(slide=15)) == 'Out' and J.blocked(m, 'turn', dict(slide=25, pin=3)) == 'Lower', 'the first unmet need shows its hint'
    assert J.blocked(m, 'turn', dict(slide=25.0004)) is None, 'within the stated tolerance'
    m['positions'] = [dict(id='out', name='Out', joints=dict(slide=25))]
    m['motions'] = [dict(id='go', name='Go', keys=[dict(t=0, joints={}), dict(t=2, position='out'), dict(t=4, joints=dict(slide=25, turn=90))])]
    J.validate_model(m)
    assert J.at(m, 'go', 1) == dict(slide=15.0), J.at(m, 'go', 1)
    assert J.at(m, 'go', 3) == dict(slide=25.0, turn=45.0) and J.at(m, 'go', 9) == dict(slide=25, turn=90) and J.at(m, 'go', -1) == {}
    assert J.leaders(m) and all(not j.get('follows') for j in J.leaders(m))
    bad = lambda **change: dict(m, **change)
    joints, plain = m['joints'], model['joints']
    refused(J.validate_model, bad(joints=joints + [dict(joints[0], id='turn2')]), words='moved by two joints')
    loop = [dict(plain[0], parent='slider'), dict(plain[1], parent='arm')]
    refused(J.validate_model, dict(joints=loop), words='loop')
    refused(J.validate_model, bad(joints=[dict(j, follows=dict(joint='nobody', ratio=1)) if j['id'] == 'twin' else j for j in joints]), words='follows is')
    refused(J.validate_model, bad(joints=[dict(j, rests=dict(joint='slide', table=[[10, 0], [0, 6]])) if j['id'] == 'pin' else j for j in joints]), words='must increase')
    refused(J.validate_model, bad(motions=[dict(id='go', name='Go', keys=[dict(t=0, joints={}), dict(t=0, joints={})])]), words='times start at 0 and increase')
    refused(J.validate_model, bad(positions=[dict(id='far', name='Far', joints=dict(slide=80))]), words='outside joint slide')
    refused(J.validate_model, bad(positions=[dict(id='twin', name='Twin', joints=dict(twin=10))]), words='not a joint with a row')
    for kind in J.LATER:
        refused(J.validate_model, bad(joints=[dict(joints[0], type=kind)] + joints[1:]), words='not supported yet')


if __name__ == '__main__':
    parts, saved = stations_read_alike()
    project_refusals(parts, saved)
    needs_motions(hand_poses())
    print('joint model: earlier station axes read as the same joints, server poses and signature bytes; joints win over adjustments, an empty list too; '
          'project refusals in plain words (types, parents, order, roots, home, needs, grid); hand-worked poses for a turn, a slide, ratio and table '
          'followers, a rest, a spin and a spring; needs, positions and motions as documented; page-model refusals')
