"""The definition of done in code (9 Dec 2026): project_deliverables.check fails on each missing deliverable (concept, questions and the
destination, inspected drawings of the current geometry, STEP/DXF/print beds, the assembly guide built with no holds and step text,
the BOM with maker part numbers, live local links, prices, quantities with spares and totals, requirements linked to evidence, open
review items, running jobs) and passes when everything is complete. The guide and the inspected exports are recorded as the tools
record them (synthetic receipts: no PDF build here). Run with the CAD interpreter and BOARD_WORK_DATA in a scratch folder."""
import datetime
import json
import os
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))
os.environ.setdefault('BOARD_WORK_DATA', tempfile.mkdtemp(prefix='done-gate-'))
os.environ['BOARD_QUESTIONS_TIMER'] = 'off'
import cad_batch  # noqa: E402
import cad_history as cad  # noqa: E402
import common as W  # noqa: E402
import projects as P  # noqa: E402
import project_concepts  # noqa: E402
import project_deliverables as D  # noqa: E402
import project_queue  # noqa: E402
import project_questions as Q  # noqa: E402
import project_turn  # noqa: E402

project_queue.wake = lambda pid: None
P.initialize()
TODAY = datetime.date.today().isoformat()


def gate(db, pid, mid):
    result = D.check(db, pid, mid)
    return result, {x['key']: x for x in result['items']}


def failing(db, pid, mid, key, *texts):
    result, items = gate(db, pid, mid)
    assert not items[key]['ok'], (key, items[key])
    assert key in result['failing'] and not result['ok']
    for text in texts:
        assert text in items[key]['detail'] or any(text in r for r in items[key]['rows']), (key, text, items[key])
    return items[key]


def passing(db, pid, mid, key):
    _, items = gate(db, pid, mid)
    assert items[key]['ok'], (key, items[key])
    return items[key]


def receipt(rid, *names):
    return dict(inspected=True, revision=rid, pages=2, sha256='0' * 64, attachments=[dict(name=n, valid=True) for n in names])


with P.database() as db:
    pid = P.create(db, 'Knob plate')
    note = P.uid()
    P.entry(db, pid, note, 'note', 'A laser-cut plate with a printed knob, held by two M4 screws; it must carry 50 N.')
    db.commit()
    mid, _ = project_queue.enqueue(db, pid, 'Design it', 'fixture-done-gate-01')
    db.execute("UPDATE project_message SET state='pending' WHERE id=?", (mid,))
    version = db.execute('SELECT version FROM brief_turn WHERE message=?', (mid,)).fetchone()[0]
    reqs = [dict(text='Laser-cut aluminium plate with a printed knob', sources=['entry:' + note]), dict(text='Carries 50 N', sources=['entry:' + note])]
    owned = [dict(process='fdm', text='I have a 3D printer', sources=['entry:' + note]), dict(process='hand', text='a drill and a hacksaw', sources=['entry:' + note])]
    db.execute('UPDATE brief_version SET synthesis=? WHERE project=? AND version=?', (json.dumps(dict(requirements=reqs, open=[], missing=[], processes=owned)), pid, version))
    db.commit()
    first = D.check(db, pid, mid)
    assert all(x['na'] for x in first['items'] if x['key'] in ('drawings', 'exports', 'guide', 'bom', 'concept', 'review')), 'no CAD: nothing to deliver yet'

    screw = dict(name='Screw ISO 7380 M4x10 A2', features=[dict(id='stock', type='cylinder', args=dict(diameter=4, height=10))], tip=1,
                 placement=dict(parent='plate', origin=[8, 10, 3]), mates=[dict(part='plate', axis=[0, 0, 1], travel=12, retention='fixed', primary=True)],
                 manufacturing=dict(purchase=dict(manufacturer='Bossard', mpn='BN 4986 M4x10', catalog='https://www.bossard.com/eshop/')))
    step = [dict(component='plate', definition=dict(name='Plate', features=[dict(id='blank', type='block', args=dict(width=40, depth=20, height=3))], tip=1,
                                                    manufacturing=dict(material='Aluminium 5052-H32', process='Laser cutting'))),
            dict(component='knob', definition=dict(name='Knob', features=[dict(id='body', type='cylinder', args=dict(diameter=14, height=12))], tip=1,
                                                   placement=dict(parent='plate', origin=[20, 10, 3]), mates=[dict(part='plate', axis=[0, 0, 1], travel=15, retention='fixed', primary=True)],
                                                   manufacturing=dict(material='PETG', process='FDM printing', print=dict(face='-Z', preset='Functional', reason='Load along the layers')))),
            dict(component='screw', definition=screw),
            dict(component='desk', definition=dict(name='Desk top 25 mm (reference)', features=[dict(id='top', type='block', args=dict(width=120, depth=60, height=25))], tip=1,
                                                   placement=dict(origin=[-40, -20, -25]))),
            dict(component='screw2', definition=dict(instanceOf='screw', name='Screw 2', placement=dict(parent='plate', origin=[32, 10, 3]),
                                                     mates=[dict(part='plate', axis=[0, 0, 1], travel=12, retention='fixed', primary=True)]))]
    rid = cad_batch.commit_batch(db, pid, dict(base=0, message='First layout', changes=step), 'Claude project console')['revision']
    db.commit()

    # the review's open items are known defects: a note does not close them, the CAD fix does (the plate is cut in the owner's
    # workshop instead of an unchosen laser shop; the screws' geometry basis is a measured sample)
    failing(db, pid, mid, 'review', 'Plate: Select a manufacturer', 'Check the catalog dimensions')
    import bom_tasks, workshop
    for row in bom_tasks.get(db, pid, rid, 'mine')['items']:
        version_, _ = workshop.config(db, row['record'], '')
        workshop.save(db, row['record'], version_, dict(note='Looks fine'))
    failing(db, pid, mid, 'review', 'Select a manufacturer')
    step[0]['definition']['manufacturing']['process'] = 'Hand-cut and drilled from 3 mm 5052 sheet'
    screw['manufacturing']['purchase']['geometry'] = 'measured sample'
    rid = cad_batch.commit_batch(db, pid, dict(base=rid, message='Shop and screw basis', changes=[step[0], dict(component='screw', definition=screw)]),
                                 'Claude project console')['revision']
    db.commit()
    passing(db, pid, mid, 'review')

    # 1 concept: the step was skipped -> fails; recorded -> passes
    failing(db, pid, mid, 'concept', 'No concept')
    project_concepts.record(db, pid, mid, project_concepts.EXAMPLE)
    passing(db, pid, mid, 'concept')

    # 2 questions: an expired item without a fallback, and an unknown destination
    failing(db, pid, mid, 'questions', 'destination is unknown')
    asked = Q.ask(db, pid, mid, [dict(kind='text', title='Plate finish?', instructions='Anodised or raw?')], 2)
    db.execute('UPDATE ask_batch SET deadline=? WHERE id=?', (time.time() - 1, asked['batch']))
    loc = next(i for i in asked['items'] if i['kind'] == 'location')
    Q.answer(db, pid, dict(id=loc['id'], revision=0, answer=dict(country='ES', region='')))
    failing(db, pid, mid, 'questions', 'Plate finish?')
    Q.assume(db, pid, mid, [dict(id=asked['items'][0]['id'], value='Raw', basis='Cheapest; indoor use')])
    passing(db, pid, mid, 'questions')

    # 3 drawings and 4 exports: none inspected -> both fail; the knob changes after its inspection -> fails again
    failing(db, pid, mid, 'drawings', 'plate', 'knob')
    D.record_inspection(db, pid, receipt(rid, 'plate.step'), 'drawing', 'plate')
    D.record_inspection(db, pid, receipt(rid, 'knob.step'), 'drawing', 'knob')
    passing(db, pid, mid, 'drawings')
    failing(db, pid, mid, 'exports', 'plate: a flat part without a 1:1 DXF', 'print beds')
    D.record_inspection(db, pid, receipt(rid, 'plate.step', 'plate-laser-cut.dxf'), 'drawing', 'plate')
    D.record_print_plan(db, pid, dict(revision=rid, beds=[{}], parts=[dict(id='knob')]))
    passing(db, pid, mid, 'exports')
    rid2 = cad.commit(db, pid, dict(base=rid, component='knob', message='Bigger knob', definition=dict(
        features=[dict(id='body', type='cylinder', args=dict(diameter=16, height=12))])), 'Claude project console')
    db.commit()
    failing(db, pid, mid, 'drawings', 'knob')
    failing(db, pid, mid, 'exports', 'print beds')
    D.record_inspection(db, pid, receipt(rid2, 'knob.step'), 'drawing', 'knob')
    D.record_print_plan(db, pid, dict(revision=rid2, beds=[{}], parts=[dict(id='knob')]))
    passing(db, pid, mid, 'drawings')
    passing(db, pid, mid, 'exports')

    # 5 the assembly guide: not checked, a hold, a step without text, a loose part, not built, not opened
    failing(db, pid, mid, 'guide', 'has not run')
    folder, _ = cad.assembly_cache(pid, rid2)
    folder.mkdir(parents=True, exist_ok=True)
    ops = [dict(text='Fit Knob to Plate.', ids=['knob']), dict(text='Insert Screw.', ids=['screw'], accessHold='The driver is blocked by Knob.'), dict(text='', ids=['screw2'])]
    (folder / 'viewer.json').write_text(json.dumps(dict(story=dict(variants=dict(project=[dict(title='Assemble Plate', ops=ops)])), unassignedParts=[dict(id='x', name='Loose washer')])))
    item = failing(db, pid, mid, 'guide', 'hold: The driver is blocked by Knob.', 'outside the guide: Loose washer', 'step without text', 'not built')
    ops[1].pop('accessHold')
    ops[2]['text'] = 'Insert Screw 2.'
    (folder / 'viewer.json').write_text(json.dumps(dict(story=dict(variants=dict(project=[dict(title='Assemble Plate', ops=ops)])), unassignedParts=[])))
    (folder / 'ORDER').mkdir(exist_ok=True)
    (folder / 'ORDER' / 'guide.pdf').write_bytes(b'%PDF-1.4\n1 0 obj<<>>endobj\n%%EOF\n')
    (folder / 'pdf.json').write_text(json.dumps(dict(pdf='ORDER/guide.pdf')))
    failing(db, pid, mid, 'guide', 'was not opened')
    D.record_inspection(db, pid, dict(inspected=True, revision=rid2, pages=4, sha256='1' * 64), 'assembly', '')
    passing(db, pid, mid, 'guide')

    # 6 the BOM: no lines; a link not read live; a region that does not reach the destination; too few screws; then complete
    failing(db, pid, mid, 'bom', 'screw: no BOM line', 'plate: no BOM line')
    link = 'https://www.bossard.com/eshop/es-es/bn-4986-m4x10'
    for bad, text in ((dict(component='screw2', link=link, region='ES', price=dict(amount=1, currency='EUR', basis='x', checked=TODAY)), 'master'),
                      (dict(component='screw', link='http://x.example', region='ES', price=dict(amount=1, currency='EUR', basis='x', checked=TODAY)), 'https'),
                      (dict(component='screw', link=link, region='Spain', price=dict(amount=1, currency='EUR', basis='x', checked=TODAY)), 'region'),
                      (dict(component='screw', link=link, region='ES', price=dict(amount=1, currency='EUR', checked=TODAY)), 'source'),
                      (dict(component='plate', price=dict(amount=1, currency='EUR', basis='x', checked=TODAY)), 'made'),
                      (dict(component='desk', link=link, region='ES', price=dict(amount=1, currency='EUR', basis='x', checked=TODAY)), 'reference object')):
        try:
            D.record(db, pid, mid, dict(bom=[bad]))
            raise AssertionError(text)
        except ValueError as exc:
            assert text in str(exc), (text, exc)
    lines = [dict(component='screw', link=link, region='DE', buyQty=1, packQty=1, price=dict(amount=4.2, currency='EUR', per='pack', source=link, checked=TODAY)),
             dict(component='plate', made=dict(process='Hand-cut 3 mm 5052', where='own workshop'), price=dict(amount=6.5, currency='EUR', basis='200 x 100 mm offcut, shop price', checked=TODAY)),
             dict(component='knob', made=dict(process='FDM PETG', where='own printer'), price=dict(amount=0.4, currency='EUR', basis='16 g PETG at 25 EUR/kg', checked=TODAY))]
    D.record(db, pid, mid, dict(bom=lines))
    failing(db, pid, mid, 'bom', 'ships to DE, not ES', 'not read live', 'buys 1×1 for 2 needed')
    lines[0].update(region='EU', buyQty=1, packQty=10)
    D.record(db, pid, mid, dict(bom=lines))
    D.record_page(db, pid, link + '/', title='BN 4986')
    bom = passing(db, pid, mid, 'bom')
    assert 'total EUR 11.10' in bom['detail'], bom

    # 7 requirements linked to evidence: unknown keys and evidence refs are refused; an open link keeps the gate open
    failing(db, pid, mid, 'requirements', 'Carries 50 N')
    keys = [k for k, _ in D.requirements(db, pid, mid)]
    jobs = str(P.ROOT / 'workspaces' / pid / 'work' / 'jobs')
    calc = W.job_create('Knob bending margin', kind='check', parent='chat-%s' % mid, directory=jobs)
    W.job_end(calc['id'], 'done', '2.4', directory=jobs)
    for bad, text in ((dict(requirement='R000', status='met', evidence=[]), 'Unknown requirement'),
                      (dict(requirement=keys[1], status='met', evidence=[]), 'evidence items'),
                      (dict(requirement=keys[1], status='met', evidence=[dict(kind='calculation', ref='check_nope')]), 'finished job'),
                      (dict(requirement=keys[0], status='met', evidence=[dict(kind='drawing', ref='screw')]), 'inspected')):
        try:
            D.record(db, pid, mid, dict(links=[bad]))
            raise AssertionError(text)
        except ValueError as exc:
            assert text in str(exc), (text, exc)
    D.record(db, pid, mid, dict(links=[dict(requirement=keys[0], status='met', evidence=[dict(kind='drawing', ref='plate'), dict(kind='drawing', ref='knob')]),
                                        dict(requirement=keys[1], status='open', evidence=[], note='needs the pull test')]))
    failing(db, pid, mid, 'requirements', 'Open by the agent')
    D.record(db, pid, mid, dict(links=[dict(requirement=keys[1], status='met', evidence=[dict(kind='calculation', ref=calc['id'], note='margin 2.4')])]))
    passing(db, pid, mid, 'requirements')

    # 8 the review stays clean on the final revision
    passing(db, pid, mid, 'review')

    # 10-13 the three project rules on this design: a phantom desk for fit only, made by the owner's processes, no staircase; and the render
    references = passing(db, pid, mid, 'references')
    assert '1 reference object' in references['detail'], references
    passing(db, pid, mid, 'geometry')
    passing(db, pid, mid, 'processes')
    db.execute('UPDATE brief_version SET synthesis=? WHERE project=? AND version=?', (json.dumps(dict(requirements=reqs, open=[], missing=[], processes=owned[1:])), pid, version))
    failing(db, pid, mid, 'processes', "knob: 3D printing (FDM) is not one of the owner's processes")
    db.execute('UPDATE brief_version SET synthesis=? WHERE project=? AND version=?', (json.dumps(dict(requirements=reqs, open=[], missing=[], processes=[])), pid, version))
    failing(db, pid, mid, 'processes', 'never said which processes')
    db.execute('UPDATE brief_version SET synthesis=? WHERE project=? AND version=?', (json.dumps(dict(requirements=reqs, open=[], missing=[], processes=owned)), pid, version))
    failing(db, pid, mid, 'render', 'never rendered')
    D.record_render(db, pid, rid, 'iso')
    failing(db, pid, mid, 'render', 'never rendered')          # (an older geometry: the knob grew since)
    D.record_render(db, pid, rid2, 'iso')
    passing(db, pid, mid, 'render')
    ops.append(dict(text='Fit Desk top to Plate.', ids=['desk']))
    (folder / 'viewer.json').write_text(json.dumps(dict(story=dict(variants=dict(project=[dict(title='Assemble Plate', ops=ops)])), unassignedParts=[])))
    failing(db, pid, mid, 'references', 'the guide installs reference object desk')
    ops.pop()
    (folder / 'viewer.json').write_text(json.dumps(dict(story=dict(variants=dict(project=[dict(title='Assemble Plate', ops=ops)])), unassignedParts=[])))

    # 9 a job still running keeps the turn open
    running = W.job_create('Stress study', kind='stress', parent='chat-%s' % mid, owner_pid=os.getpid(), directory=jobs)
    failing(db, pid, mid, 'jobs', 'Stress study')
    W.job_end(running['id'], 'done', 'ok', directory=jobs)
    final = D.check(db, pid, mid)
    assert final['ok'] and final['summary'] == 'done', [x for x in final['items'] if not x['ok']]
    db.commit()

    # the gate's words: what the agent is sent back with, and what the reply carries when it stays open
    W.job_create('Guide build', kind='script', parent='chat-%s' % mid, owner_pid=os.getpid(), directory=jobs)
    left = D.check(db, pid, mid)
    prompt = project_turn.gate_prompt(left, 1)
    assert 'DEFINITION OF DONE NOT MET' in prompt and 'No job still running' in prompt and '1 more round' in prompt
    reply = project_turn.compose('The plate and knob are done.', left, [dict(id='R1', kind='unsupported', problem='No pull test', fix='Run it', status='open'),
                                                                        dict(id='R2', kind='simplicity', problem='x', status='fixed')], [])
    assert 'DEFINITION OF DONE · 12 of 13 met' in reply and 'INDEPENDENT REVIEW · 1 open' in reply and 'R2' not in reply, reply
# the rules on synthetic designs (no kernel): staircases, stepped outlines, rings outside, roles, processes
import project_rules as R  # noqa: E402
ring = lambda w, d: [[0, 0], [w, 0], [w, d], [0, d]]
layers = [dict(id='l%d' % i, type='pad', args=dict(rings=[ring(30 - 4 * i, 10)], height=1.5, top=True)) for i in range(5)]
saddle = dict(parts=dict(saddle=dict(name='Saddle', tip=6, features=[dict(id='b', type='block', args=dict(width=30, depth=10, height=3))] + layers)))
assert any('5 thin stacked pad layers' in r for r in R.staircases(saddle)), R.staircases(saddle)
ribs = dict(parts=dict(ribs=dict(name='Ribs', tip=6, features=[dict(id='b', type='block', args=dict(width=30, depth=10, height=3))] +
                                 [dict(id='r%d' % i, type='pad', args=dict(rings=[ring(2, 10)], height=1.5, top=True)) for i in range(5)])))
assert R.staircases(ribs) == [], 'equal ribs are not a curve'
steps = [[0, 0], [20, 0], [20, 2]] + [pt for i in range(4) for pt in ([18 - 2 * i, 2 + 2 * i], [18 - 2 * i, 4 + 2 * i])] + [[0, 10]]
stepped = dict(parts=dict(cut=dict(name='Cut', tip=1, features=[dict(id='p', type='profile', args=dict(rings=[steps], height=3))])))
assert any('stepped outline' in r for r in R.staircases(stepped)), R.staircases(stepped)
teeth = [[0, 0], [20, 0], [20, 4]] + [pt for i in range(5) for pt in ([18 - 4 * i, 4], [18 - 4 * i, 6], [16 - 4 * i, 6], [16 - 4 * i, 4])] + [[0, 4]]
comb = dict(parts=dict(comb=dict(name='Comb', tip=1, features=[dict(id='p', type='profile', args=dict(rings=[teeth], height=3))])))
assert R.staircases(comb) == [], ('battlements are not a staircase', R.staircases(comb))
outside = dict(parts=dict(clamp=dict(name='Clamp', tip=1, features=[dict(id='p', type='profile', args=dict(rings=[ring(20, 10), [[15, 2], [25, 2], [25, 8], [15, 8]]], height=3))])))
assert any('ring 2 lies outside the outer ring' in r for r in R.staircases(outside)), R.staircases(outside)
assert R.role(dict(name='Handlebar 31.8 mm (reference)')) == 'reference' and R.role(dict(name='Camera', role='phantom')) == 'reference'
assert R.role(dict(name="Owner's camera")) == 'reference' and R.role(dict(name='Bar', manufacturing=dict(owner='yes'))) == 'reference'
assert R.role(dict(name='Clamp', manufacturing=dict(process='FDM'))) == 'made' and R.role(dict(name='Screw', manufacturing=dict(purchase=dict(mpn='x')))) == 'bought'
assert R.canonical('FDM printing PETG') == ['fdm'] and R.canonical('Laser-cut plywood') == ['laser'] and R.canonical('Hand-cut and drilled') == ['hand']
doc = dict(parts=dict(bar=dict(name='Bar', tip=1, manufacturing=dict(process='CNC milled 6061')), clip=dict(name='Clip', tip=1, manufacturing=dict(print=dict(face='-Z')))))
rows = R.process_misuse(doc, dict(known=True, processes=dict(fdm='printer')))
assert len(rows) == 1 and rows[0].startswith('bar: CNC machining'), rows
bar = dict(parts=dict(bar=dict(name='Handlebar (reference)', tip=1, manufacturing=dict(print=dict(face='-Z'), purchase=dict(mpn='x')))))
misuse = R.reference_misuse(bar, [dict(ids=['bar'], text='Fit the handlebar')])
assert len(misuse) == 3 and 'never be made' in misuse[0] and 'never be bought' in misuse[1] and 'installs reference object bar' in misuse[2], misuse
print('done gate: fails on each missing deliverable (concept, questions, drawings, exports, guide, bom, requirements, review, jobs, real curves, render, '
      'processes, references) and passes when complete')
