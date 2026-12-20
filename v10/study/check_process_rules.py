"""Manufacturing rules for 3D printing and CNC milling (process_rules, print_measure, cnc_measure, process_check): known parts
give known verdicts, every finding carries its value, limit, unit, source, hint and place, a part that was not or cannot be
measured comes back not_checked (never ok), a shop's or a printer's own limits replace the published ones, and the Manufacturing data and the
agent's check return the same results."""
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))


def mesh(shape):
    """A solid as the builder stores a component's mesh (feature_cad.mesh: tessellated at 0.12 mm and 0.25 rad, 0.001 mm points)."""
    vertices, faces = shape.tessellate(.12, .25)
    return [[round(c, 3) for c in p.toTuple()] for p in vertices], [list(f) for f in faces]


def codes(result, severity=None):
    return {f['code'] for f in result['findings'] if severity is None or f['severity'] == severity}


def complete(finding):
    """A finding names what was measured, against what, where it comes from, what to do and where on the part."""
    assert {'code', 'severity', 'value', 'limit', 'unit', 'source', 'hint', 'location', 'message'} <= set(finding), finding
    assert finding['severity'] in ('error', 'warning') and finding['hint'] and finding['message']
    assert finding['source']['url'].startswith('https://') and finding['source']['publisher'], finding['source']
    assert finding['location'].get('at') or finding['location'].get('ref'), finding


def tables():
    import process_rules as R
    for method, rules in R.RULES.items():
        for r in rules:          # every published limit names its guide and the day it was read
            keys = list(r['source'].values()) if isinstance(r['source'], dict) else [r['source']]
            for key in keys:
                if key is None:
                    assert r['limit'] is None, r['code'] + ': a published limit without its source'
                    continue
                assert R.SOURCES[key][2].startswith('https://') and R.source(key)['read'], key
    assert R.evaluate('printing', None, dict(technology='fdm'))['status'] == 'not_checked'          # never measured: never ok
    assert R.evaluate('cnc', None, dict(materialClass='metal'))['status'] == 'not_checked'


def printing():
    import cadquery as cq
    import print_measure as M
    import process_rules as R
    W = cq.Workplane

    def judge(shape, tech, overrides=None):
        return R.evaluate('printing', M.measure(*mesh(shape)), dict(technology=tech, face='-Z'), overrides)
    fin = W().box(30, 20, 4).faces('>Z').workplane().rect(20, 0.5).extrude(10).val()
    for tech, limit in (('fdm', 0.8), ('sls', 0.8)):
        r = judge(fin, tech)
        assert r['status'] == 'failed' and 'printing.wall' in codes(r, 'error'), (tech, r['summary'])
        wall = next(f for f in r['findings'] if f['code'] == 'printing.wall')
        complete(wall)
        assert (wall['value'], wall['limit'], wall['unit']) == (0.5, limit, 'mm') and 'hubs.com' in wall['source']['url'], wall
    exact = W().box(30, 20, 4).faces('>Z').workplane().rect(20, 0.8).extrude(10).val()          # at the minimum: met, no false error
    assert judge(exact, 'fdm')['status'] == 'ok', judge(exact, 'fdm')['summary']
    hole = W().box(20, 20, 5).faces('>Z').workplane().hole(1.0).val()
    r = judge(hole, 'fdm')
    assert r['status'] == 'failed' and 'printing.hole' in codes(r, 'error'), r['summary']
    found = next(f for f in r['findings'] if f['code'] == 'printing.hole')
    complete(found)
    assert abs(found['value'] - 1.0) < 0.01 and found['limit'] == 2.0, found
    r = judge(hole, 'sls')          # 1.0 mm against SLS's 1.0 mm, measured on facets: within its accuracy, so undecided
    assert r['rules']['hole'] == 'not_checked' and r['status'] == 'not_checked', r['rules']
    clean = W().box(20, 20, 10).val()
    for tech in ('fdm', 'sla', 'sls', 'mjf'):
        r = judge(clean, tech)
        assert r['status'] == 'ok' and not r['findings'], (tech, r['summary'])
    pin = W().box(20, 20, 4).faces('>Z').workplane().circle(0.75).extrude(6).val()
    r = judge(pin, 'fdm')
    assert 'printing.feature' in codes(r, 'error') and judge(pin, 'sls')['status'] == 'ok', r['summary']
    closed = W().box(20, 20, 20).cut(W().box(10, 10, 10)).val()
    r = judge(closed, 'sls')
    assert r['status'] == 'failed' and codes(r) == {'printing.trapped'}, r['summary']
    narrow = W().box(20, 20, 20).cut(W().box(10, 10, 10)).cut(W().circle(1.0).extrude(20)).val()
    r = judge(narrow, 'sls')
    assert r['status'] == 'failed' and 'printing.escape' in codes(r, 'error'), r['summary']
    assert judge(closed, 'fdm')['rules']['trapped'] == 'not_applicable'          # a closed cavity prints in FDM
    first, second = mesh(W().box(10, 10, 10).val()), mesh(W().box(10, 10, 10).translate((10.2, 0, 0)).val())
    pair = (first[0] + second[0], first[1] + [[i + len(first[0]) for i in f] for f in second[1]])
    r = R.evaluate('printing', M.measure(*pair), dict(technology='sls'))
    gap = next(f for f in r['findings'] if f['code'] == 'printing.clearance')
    assert r['status'] == 'failed' and abs(gap['value'] - 0.2) < 1e-3 and gap['limit'] == 0.3, r['summary']
    vertices, faces = mesh(clean)
    r = R.evaluate('printing', M.measure(vertices, faces[:-1]), dict(technology='fdm'))          # a hole in the mesh
    assert r['status'] == 'not_checked' and r['rules']['wall'] == 'not_checked' and 'not closed' in r['unchecked']['wall'], r
    window = W().box(30, 10, 20).cut(W().box(12, 20, 6)).val()          # a 12 mm span held at both ends
    r = judge(window, 'fdm')
    span = next(f for f in r['findings'] if f['code'] == 'printing.bridge')
    assert r['status'] == 'ok' and span['severity'] == 'warning' and span['value'] > 11.5, r['summary']
    big = W().box(120, 40, 20).val()
    printer = dict(name='Fixture printer', volume=[100, 100, 100])
    assert judge(big, 'fdm')['status'] == 'ok'
    r = judge(big, 'fdm', R.printer_limits(printer))          # the printer's own volume replaces the published machine
    found = next(f for f in r['findings'] if f['code'] == 'printing.build_volume')
    assert r['status'] == 'failed' and found['limit'] == [100, 100, 100] and found['source']['publisher'] == 'Fixture printer', found


def milling():
    import cadquery as cq
    import cnc_measure as C
    import process_rules as R
    W = cq.Workplane

    def judge(wp, context=None, overrides=None):
        return R.evaluate('cnc', C.measure_shape(wp.val().clean().wrapped), dict(dict(materialClass='metal'), **(context or {})), overrides)
    block = lambda: W().box(40, 30, 10)
    round_pocket = block().cut(W().box(10, 20, 5).edges('|Z').fillet(3).translate((0, 0, 2.5)))
    r = judge(round_pocket)
    assert r['status'] == 'ok' and not r['findings'], r['summary']
    sharp = judge(block().cut(W().box(10, 20, 5).translate((0, 0, 2.5))))
    corner = next((f for f in sharp['findings'] if f['code'] == 'cnc.corner_radius'), None)
    assert corner, 'a pocket\'s sharp inside corners must fail the cutter radius: ' + sharp['summary']
    complete(corner)
    assert sharp['status'] == 'failed' and corner['value'] == 0 and corner['limit'] == 0.25 and corner['location']['ref'].startswith('edge'), sharp
    assert 'hubs.com' in corner['source']['url'] and 'protolabs.com' in corner['basis']['url'], corner
    slot = judge(W().box(30, 40, 50).cut(W().workplane(offset=-20).slot2D(20, 1).extrude(45)))
    deep = next(f for f in slot['findings'] if f['code'] == 'cnc.pocket_limit')
    complete(deep)
    assert slot['status'] == 'failed' and deep['value'] == 45 and deep['limit'] == 30, slot['summary']
    assert 'cnc.corner_radius' not in codes(slot), 'a round-ended slot has no sharp corner'
    thin = (block().cut(W().box(10, 20, 5).edges('|Z').fillet(3).translate((-5.15, 0, 2.5)))
                   .cut(W().box(10, 20, 5).edges('|Z').fillet(3).translate((5.15, 0, 2.5))))
    r = judge(thin)
    assert r['status'] == 'failed' and 'cnc.wall' in codes(r, 'error'), r['summary']
    between = (block().cut(W().box(10, 20, 5).edges('|Z').fillet(3).translate((-5.35, 0, 2.5)))
                      .cut(W().box(10, 20, 5).edges('|Z').fillet(3).translate((5.35, 0, 2.5))))          # 0.7 mm: metal yes, plastic no
    r = judge(between, dict(materialClass=None))
    assert r['rules']['wall'] == 'not_checked' and 'material' in r['unchecked']['wall'] and r['status'] == 'not_checked', r['unchecked']
    assert judge(between)['rules']['wall'] == 'passed' and judge(between, dict(materialClass='plastic'))['rules']['wall'] == 'failed'
    tslot = W().box(40, 30, 20).cut(W().box(20, 6, 6).translate((0, 0, 7))).cut(W().box(20, 14, 4).translate((0, 0, 2)))
    for axes in (3, 5):          # a closed T-slot's undercut faces no side, on any machine
        r = judge(tslot, dict(axes=axes))
        assert 'cnc.reach' in codes(r, 'error'), (axes, r['summary'])
    drilled = judge(W().box(10, 10, 100).faces('>Z').workplane().hole(2, 100))
    assert drilled['status'] == 'failed' and 'cnc.hole_limit' in codes(drilled, 'error'), drilled['summary']
    shop = dict(id='fixture-mill', name='Fixture mill', sources=dict(milling=dict(url='https://mill.example/guide', reviewed='2026-12-18')),
                capabilities=[dict(process='cnc', stock=[], source='milling', limits=dict(toolDiameterMm=8, envelopeMm=[30, 30, 30]))], rules=[])
    overrides, given = R.provider_limits(shop, 'cnc')
    r = R.evaluate('cnc', C.measure_shape(round_pocket.val().clean().wrapped), R.context_from(given, materialClass='metal'), overrides)
    corner = next(f for f in r['findings'] if f['code'] == 'cnc.corner_radius')
    assert r['status'] == 'failed' and corner['limit'] == 4 and corner['source']['url'] == 'https://mill.example/guide', corner
    assert 'cnc.envelope' in codes(r, 'error'), 'the shop\'s own machine is smaller than the part'


def hooked():
    """The Manufacturing data (workshop.prepare, manufacturers.stores) and the agent's check give each made part its rules."""
    import cad_history as cad
    import manufacturers as m
    import process_check
    import project_chat
    import project_queue
    import projects as p
    import workshop as w
    p.initialize()
    block = lambda x, y, z: dict(id='blank', type='block', args=dict(width=x, depth=y, height=z))
    parts = {
        'fin': dict(name='Fin plate', tip=2, manufacturing=dict(process='FDM', material='PETG'), features=[
            block(30, 20, 4), dict(id='fin', type='pad', args=dict(rings=[[[5, 9.75], [25, 9.75], [25, 10.25], [5, 10.25]]], height=10, top=True))]),
        'pinhole': dict(name='Pin hole plate', tip=2, manufacturing=dict(process='FDM', material='PETG'), features=[
            block(20, 20, 5), dict(id='h', type='hole', args=dict(x=10, y=10, diameter=1.0))]),
        'loose': dict(name='Unnamed print', tip=1, manufacturing=dict(process='3D printing', material='PLA'), features=[block(20, 20, 10)]),
        'deep': dict(name='Deep drilled bar', tip=2, manufacturing=dict(process='CNC milled', material='EN AW-6061-T6'), features=[
            block(10, 10, 100), dict(id='h', type='hole', args=dict(x=5, y=5, diameter=2.0))]),
        'plain': dict(name='Plain block', tip=2, manufacturing=dict(process='CNC milled', material='EN AW-6061-T6'), features=[
            block(40, 30, 10), dict(id='h', type='hole', args=dict(x=20, y=15, diameter=6.0))]),
    }
    with p.database() as db:
        w.schema(db)
        pid = p.create(db, 'Manufacturing rules fixture')
        m.save_destination(db, pid, dict(version=0, country='DE', postcode='10115'))          # shops are listed where they deliver
        rid = 0
        for i, (key, part) in enumerate(parts.items()):
            rid = cad.commit(db, pid, dict(base=rid, component=key, message='Add ' + key,
                                           definition=dict(part, placement={'origin': [0, 60 * i, 0]}) if i else part), 'Test')
        db.commit()
        state, _, _ = w.prepare(db, pid, rid, 'mine')          # the page's read: nothing measured yet, so nothing passed
        rules = {r['id']: r.get('processRules') for r in state['rows']}
        assert [x['status'] for x in rules['fin']] == ['not_checked'] and 'Not measured yet' in rules['fin'][0]['summary'], rules['fin']
        assert rules['deep'] is None, 'a milled part gets no printing rules'
        state, _, _ = w.prepare(db, pid, rid, 'mine', measure='wait')
        rules = {r['id']: r.get('processRules') for r in state['rows']}
        assert rules['fin'][0]['status'] == 'failed' and 'printing.wall' in codes(rules['fin'][0]), rules['fin'][0]['summary']
        assert rules['pinhole'][0]['status'] == 'failed' and 'printing.hole' in codes(rules['pinhole'][0])
        assert rules['loose'][0]['status'] == 'not_checked' and 'names no printing technology' in rules['loose'][0]['summary']
        at = next(f for f in rules['pinhole'][0]['findings'] if f['code'] == 'printing.hole')['location']['at']
        assert 60 < at[1] < 80, 'a place is given where the part sits in the design: ' + str(at)
        s = m.stores(db, pid, rid, 'mine', 'frame', 'cnc')
        assert {r['id']: r['processRules'][0]['status'] for r in s['parts']} == {'deep': 'not_checked', 'plain': 'not_checked'}
        s = m.stores(db, pid, rid, 'mine', 'frame', 'cnc', 'deep', measure='wait')          # the agent's lookup of one part measures that part
        row = {r['id']: r for r in s['parts']}
        assert row['deep']['processRules'][0]['status'] == 'failed' and 'cnc.hole_limit' in codes(row['deep']['processRules'][0])
        assert row['plain']['processRules'][0]['status'] == 'not_checked'
        jlc = row['deep']['processRulesByShop']['jlccnc']          # its published metal and plastic wall minimums, read from its own page
        assert jlc['limits']['wall']['limit'] == 0.5 and 'jlccnc.com' in jlc['limits']['wall']['source']['url'], jlc['limits'].get('wall')
        bare = {k: v for k, v in row['deep'].items() if k not in ('processRules', 'processRulesByShop')}
        dest = m.location(db, pid)[1]
        assert m.quote_scope(pid, rid, 'mine', 'frame', row['deep'], dest, 1) == m.quote_scope(pid, rid, 'mine', 'frame', bare, dest, 1), \
            'a recorded quote stays found: the findings are not part of its scope'
        mid, _ = project_queue.enqueue(db, pid, 'Check the parts can be made.', 'process-rules-0001', 'codex')
        db.execute("UPDATE project_message SET state='pending' WHERE id=?", (mid,))
        db.commit()
    tools = {t.name: t for t in project_chat.project_tools(pid, mid, 'codex')}
    reply = asyncio.run(tools['check'].handler({'json': json.dumps(dict(mode='manufacturing-rules', revision=rid))}))
    assert not reply.get('isError'), reply
    out = json.loads(reply['content'][0]['text'])
    status = {part['id']: [r['status'] for r in part['results'] if 'shop' not in r] for part in out['parts']}
    assert status == {'fin': ['failed'], 'pinhole': ['failed'], 'loose': ['not_checked'], 'deep': ['failed'], 'plain': ['ok']}, status
    assert out['revision'] == rid and '3 failed' in out['summary'], out['summary']
    reply = asyncio.run(tools['check'].handler({'json': json.dumps(dict(mode='manufacturing-rules', revision=rid, component='fin',
                                                                          technology='sla'))}))
    part, = json.loads(reply['content'][0]['text'])['parts']
    assert part['results'][0]['context']['technology'] == 'sla' and part['results'][0]['status'] == 'ok', part['results'][0]['summary']
    from unittest.mock import patch
    with p.database() as db, patch.object(process_check, '_measure', side_effect=AssertionError('measured the same geometry again')):
        state, _, _ = w.prepare(db, pid, rid, 'mine', measure='wait')          # kept per geometry: a second read only judges
        assert {r['id']: r['processRules'][0]['status'] for r in state['rows'] if r.get('processRules')} == \
            {'fin': 'failed', 'pinhole': 'failed', 'loose': 'not_checked'}


def run():
    tables()
    printing()
    milling()
    hooked()
    print('PASS manufacturing rules: printing and milling verdicts on known parts, unmeasured parts not_checked, shop and printer limits, '
          'the Manufacturing data and the agent\'s check.')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA'] = tmp
        os.environ['BOARD_WORK_EVENTS'] = str(Path(tmp) / 'events.jsonl')
        os.environ['BOARD_SUPPLIER_CATALOG'] = 'fallback'          # the shipped supplier records: offline, never the network
        run()
