"""Manufacturing rules, measured and judged (cnc_measure, process_rules, process_check): an undercut that a side cutter reaches
is a warning that cites the guide, never an impossible part; its corners running square to the cutter's shaft are the
cutter's own, and those running along the shaft keep the corner rule, sharp or rounded; a sealed surface, or one behind too
narrow an opening, stays an error; the largest milled part follows the material (soft or hard metal), and a part whose metal
is not named is decided only where both sizes agree; parts are measured one at a time and kept as they come, so one slow
part holds up no other and is not waited for again before its time to try again, parts never measured go before those
tried again, and the agent's check measures printed and milled parts within one time limit."""
import os
from pathlib import Path
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))


def codes(result, severity=None):
    return {f['code'] for f in result['findings'] if severity is None or f['severity'] == severity}


def undercuts():
    import cadquery as cq
    import cnc_measure as C
    import process_rules as R
    W = cq.Workplane

    def judge(wp, axes):
        return R.evaluate('cnc', C.measure_shape(wp.val().clean().wrapped), dict(materialClass='metal', axes=axes))
    bore = (W().box(40, 40, 20).cut(W().circle(10).extrude(30).translate((0, 0, -15)))
               .cut(W().circle(10.8).circle(10).extrude(1.2).translate((0, 0, -0.6))))          # a 20 mm bore with a circlip groove
    for axes in (3, 5):          # a side cutter reaches the groove from the bore: a special tool, not a part that cannot be made
        r = judge(bore, axes)
        assert r['status'] == 'ok' and not codes(r, 'error'), (axes, r['summary'])
    r = judge(bore, 3)
    groove = max((f for f in r['findings'] if f['code'] == 'cnc.undercut'), key=lambda f: f['depth'])
    assert groove['severity'] == 'warning' and abs(groove['depth'] - 0.8) < 0.02 and groove['hint'], groove
    assert groove['source']['url'] == 'https://www.hubs.com/knowledge-base/how-design-parts-cnc-machining/', groove['source']
    assert r['rules']['undercut_room'] == 'passed' and r['rules']['corner_radius'] == 'passed', r['rules']          # its corners: the cutter's
    tslot = W().box(40, 30, 20).cut(W().box(20, 6, 6).translate((0, 0, 7))).cut(W().box(20, 14, 4).translate((0, 0, 2)))
    for axes in (3, 5):          # a closed T-slot: no head through its 6 mm neck reaches the 4 mm deep sides, and nearer too little room
        r = judge(tslot, axes)
        room = min((f for f in r['findings'] if f['code'] == 'cnc.undercut_room'), key=lambda f: f['value'])
        assert r['status'] == 'failed' and 'cnc.reach' in codes(r, 'error') and room['severity'] == 'error', (axes, r['summary'])
        assert room['limit'] == 4 and 2 < room['value'] < 4 and abs(room['room'] - 6) < 0.1, room
    for axes in (3, 5):          # a sealed cavity: no cutter of any kind reaches it
        r = judge(W().box(30, 30, 30).cut(W().box(10, 10, 10)), axes)
        assert 'cnc.reach' in codes(r, 'error') and 'cnc.undercut' not in codes(r), (axes, r['summary'])
    r = judge(W().box(40, 30, 10).cut(W().box(10, 20, 5).translate((0, 0, 2.5))), 3)          # an open pocket's corners stay the end mill's
    assert 'cnc.corner_radius' in codes(r, 'error') and 'cnc.undercut' not in codes(r), r['summary']
    pocket = W().box(50, 50, 20).cut(W().box(30, 30, 10).edges('|Z').fillet(3).translate((0, 0, 5)))          # its own corners rounded 3 mm
    recess = W().box(10, 2, 3).translate((0, 16, 1.5))          # 2 mm into the pocket's wall at its floor, its ends sharp
    rounded = W().box(10, 3, 3).edges('|Z and >Y').fillet(0.1).translate((0, 15.5, 1.5))          # the same, its far corners rounded 0.1 mm
    for axes in (3, 5):          # the side cutter turns about its upright shaft: its head's radius stays in the recess's upright corners
        r = judge(pocket.cut(recess), axes)
        found = sorted(tuple(f['location']['at']) for f in r['findings'] if f['code'] == 'cnc.corner_radius')
        assert r['status'] == 'failed' and found == [(-5.0, 17.0, 1.5), (5.0, 17.0, 1.5)], (axes, r['summary'], found)
        assert 'cnc.undercut' in codes(r, 'warning'), r['summary']          # the corners along the floor and roof: the cutter's own
        r = judge(pocket.cut(rounded), axes)
        found = [f for f in r['findings'] if f['code'] == 'cnc.corner_radius']
        assert r['status'] == 'failed' and len(found) == 2 and all(abs(f['value'] - 0.1) < 1e-3 for f in found), (axes, r['summary'])
        assert sorted(round(abs(f['location']['at'][0]), 1) for f in found) == [5.0, 5.0], found


def envelope():
    import process_check as P
    import process_rules as R

    def verdict(material, *size):
        kind = P.material_class(material)
        measured = dict(kind='brep', version=0, figures=dict(sizeMm=dict(value=list(size), tolerance=1e-4)), unmeasured={})
        r = R.evaluate('cnc', measured, dict(materialClass=kind, metalClass=R.metal_class(material, kind)))
        return r['rules']['envelope'], r
    state, r = verdict('S355JR steel', 300, 300, 300)          # inside the hard-metal size, over the soft-metal size's 200 mm
    assert state == 'passed' and r['limits']['envelope']['limit'] == [1200, 800, 500], r['limits']
    assert r['limits']['envelope']['source']['url'] == 'https://www.hubs.com/cnc-machining/', r['limits']['envelope']
    state, r = verdict('EN AW-6061-T6', 300, 300, 300)
    assert state == 'failed' and next(f for f in r['findings'] if f['code'] == 'cnc.envelope')['limit'] == [2000, 1500, 200], r['summary']
    for material in ('metal', 'POM-C'):          # a metal not named, or a plastic (the page gives no size for plastics)
        state, r = verdict(material, 300, 300, 300)
        assert state == 'not_checked' and 'soft metal 2000 x 1500 x 200 mm' in r['unchecked']['envelope'], r['unchecked']
        assert verdict(material, 100, 100, 100)[0] == 'passed' and verdict(material, 2500, 100, 100)[0] == 'failed'
    names = {'EN AW-6061-T6': 'soft metal', 'Brass CuZn39Pb3': 'soft metal', 'Stainless steel 1.4301': 'hard metal',
             'Titanium Ti-6Al-4V': 'hard metal', 'metal': None, 'PA12': None, 'Aluminium with steel inserts': None}
    assert {n: R.metal_class(n, P.material_class(n)) for n in names} == names
    rows = [dict(id='bar', process='cnc', material='S355JR steel')]          # the Manufacturing data names the class to the rules
    features = [dict(id='b', type='block', args=dict(width=10, depth=10, height=10))]
    with patch.object(P.cad, 'rev', return_value=(1, {'parts': {'bar': dict(features=features, tip=1)}})), \
            patch.object(P.cad, 'resolve', return_value={'bar': dict(features=features, frame=None)}):
        P.cnc(None, 'fixture', 1, rows)
    assert rows[0]['processRules'][0]['context']['metalClass'] == 'hard metal', rows[0]['processRules'][0]['context']


def measuring():
    import process_check as P
    me = str(Path(__file__).resolve())          # this file stands in for the measuring process (see the end)
    job = lambda name, slow=False: (lambda: dict(kind='mesh', name=name, slow=slow))
    jobs = {'slow': job('slow', True), 'first': job('first'), 'second': job('second')}
    with patch.object(P, '__file__', me), patch.object(P, 'PART_TIMEOUT', 4), patch.object(P, 'TIMEOUT', 30):
        began = time.monotonic()
        found = P._gather(jobs, 'wait')
        took = time.monotonic() - began
        assert found['first'].get('name') == 'first' and found['second'].get('name') == 'second', found
        assert 'longer than 4 s' in found['slow']['error'] and found['slow']['retry'] > time.time(), found['slow']
        assert took < 4 + 20, f'the slow part held the others up: {took:.0f} s'
        assert all(P._load(k) == found[k] for k in jobs), 'each part is kept as it comes, the one that ran out of time too'
        with patch.object(P, '_measure', side_effect=AssertionError('measured again before its time to try again')):
            assert P._gather(jobs, 'wait') == found          # the next call answers at once
        r = P._judge('cnc', found['slow'], dict(materialClass='metal'))
        assert r['status'] == 'not_checked' and 'longer than 4 s' in r['summary'], r['summary']
        P._store('slow', dict(found['slow'], retry=time.time() - 1))          # its time to try again has come
        with patch.object(P, '_measure', return_value={}) as again:
            P._gather(dict(jobs, third=job('third')), 'wait')          # with a part never measured, which goes first
        assert list(again.call_args[0][0]) == ['third', 'slow'], again.call_args
    with patch.object(P, '__file__', me), patch.object(P, 'PART_TIMEOUT', 60):
        later = {'a': job('a'), 'b': job('b', True), 'c': job('c')}
        began = time.monotonic()
        found = P._gather(later, 'wait', deadline=time.monotonic() + 5)          # the call's own limit comes first
        assert time.monotonic() - began < 5 + 10 and set(found) == {'a'}, found
        assert P._load('b') is None and P._load('c') is None, 'what a call did not finish is left for the next one'


def shared_deadline():
    """The agent's check measures printed and milled parts within one time limit: both get the same deadline, never one each."""
    import cad_history as cad
    import process_check as P
    import projects as p
    import workshop as w
    p.initialize()
    block = dict(id='blank', type='block', args=dict(width=20, depth=20, height=10))
    parts = {'printed': dict(name='Printed block', tip=1, manufacturing=dict(process='FDM', material='PETG'), features=[block]),
             'milled': dict(name='Milled block', tip=1, manufacturing=dict(process='CNC milled', material='EN AW-6061-T6'), features=[block])}
    with p.database() as db:
        w.schema(db)
        pid = p.create(db, 'Shared deadline fixture')
        rid = 0
        for i, (key, part) in enumerate(parts.items()):
            rid = cad.commit(db, pid, dict(base=rid, component=key, message='Add ' + key,
                                           definition=dict(part, placement={'origin': [0, 40 * i, 0]})), 'Test')
        db.commit()
        given = []

        def measure(jobs, deadline=None):
            given.append((next(iter(jobs.values()))['kind'], deadline))
            return {}
        with patch.object(P, '_measure', side_effect=measure):
            P.check(db, pid, rid)
    assert sorted(kind for kind, _ in given) == ['brep', 'mesh'], given          # one printed part, one milled part
    assert given[0][1] is not None and given[0][1] == given[1][1], given


def run():
    undercuts()
    envelope()
    measuring()
    shared_deadline()
    print('PASS manufacturing rules measured: undercuts a side cutter reaches warn, closed-in surfaces and corners along its shaft '
          'fail, the milling size follows the material, and parts are measured one at a time, kept as they come, within one limit.')


if __name__ == '__main__':
    if sys.argv[1:] == ['--measure']:          # standing in for the measuring process in measuring(): a job marked slow never ends
        import process_check
        process_check._one = lambda job: (time.sleep(3600) if job.get('slow') else
                                          dict(kind='stand-in', version=0, figures={}, unmeasured={}, name=job['name']))
        process_check.serve()
    else:
        with tempfile.TemporaryDirectory() as tmp:
            os.environ['BOARD_WORK_DATA'] = tmp
            os.environ['BOARD_WORK_EVENTS'] = str(Path(tmp) / 'events.jsonl')
            run()
