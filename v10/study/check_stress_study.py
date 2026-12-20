"""A project's stress study in the study form, through the agent's static_study tool: its record, its page fields and its field.

The single-component form the tool always took must keep working beside it."""
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))


def page_field_ok(field, study):
    """The checks the Analysis page makes before it draws a stress field (review8.js studyGeometry)."""
    import numpy as np
    assert field['project'] == study['project'] and field['revision'] == study['revision'] and field['part'] == study['part'] and field['id'] == study['id']
    vertices, triangles, values, top = field['verticesMm'], field['triangles'], field['vonMisesMPa'], field['maxMPa']
    assert vertices and all(len(v) == 3 for v in vertices) and len(values) == len(vertices) and top >= 0
    assert all(0 <= v <= top + max(1e-8, 1e-6 * top) for v in values)
    assert triangles and all(len(t) == 3 and all(0 <= i < len(vertices) for i in t) for t in triangles)
    p = np.array(vertices)[np.array(triangles)]
    return float(np.einsum('ij,ij->i', p[:, 0], np.cross(p[:, 1], p[:, 2])).sum() / 6)          # enclosed volume: > 0 when outward


def run():
    import cad_history as cad
    import native_stress
    import stress_study
    import project_chat as chat
    import project_queue as queue
    import project_studies
    import projects
    import numpy as np
    projects.initialize()
    with projects.database() as db:
        pid = projects.create(db, 'Bracket study')
        base = dict(name='Base', tip=1, features=[dict(id='blank', type='block', args=dict(width=60, depth=40, height=10))])
        rev = cad.commit(db, pid, dict(base=0, component='base', message='Base', definition=base), 'Test')
        post = dict(name='Post', tip=1, features=[dict(id='blank', type='block', args=dict(width=20, depth=20, height=40))],
                    placement=dict(origin=[20, 10, 10]))
        rev = cad.commit(db, pid, dict(base=rev, component='post', message='Post', definition=post), 'Test')
        bar = dict(name='Coupon', tip=1, features=[dict(id='blank', type='block', args=dict(width=40, depth=10, height=6))],
                   placement=dict(origin=[0, 100, 0]), loads=[dict(case='Axial test', face='+X', force=[600, 0, 0])])
        rev = cad.commit(db, pid, dict(base=rev, component='bar', message='Coupon', definition=bar), 'Test')
        arm = dict(name='Arm', tip=1, features=[dict(id='blank', type='block', args=dict(width=40, depth=8, height=8))],
                   placement=dict(origin=[0, -100, 0], rotation=[0, 0, 90]))
        rev = cad.commit(db, pid, dict(base=rev, component='arm', message='Arm', definition=arm), 'Test')
        for key, name, y in (('rail', 'Rail', 200), ('deck', 'Deck', 300)):
            strip = dict(name=name, tip=1, features=[dict(id='blank', type='block', args=dict(width=100, depth=10, height=10))], placement=dict(origin=[0, y, 0]))
            rev = cad.commit(db, pid, dict(base=rev, component=key, message=name, definition=strip), 'Test')
        mid, _ = queue.enqueue(db, pid, 'Check the bracket under a side push.', 'stress-study-check-001', 'codex')
        db.execute("UPDATE project_message SET state='pending' WHERE id=?", (mid,))
    tools = {t.name: t for t in chat.project_tools(pid, mid, 'codex')}

    def call(data):
        reply = asyncio.run(tools['static_study'].handler({'json': json.dumps(data)}))
        assert not reply.get('isError'), reply
        return json.loads(reply['content'][0]['text'])

    # Does the agent get every face of the parts it names, numbered, with what each is and where it sits in the assembly?
    listing = call(dict(revision=rev, listFaces=['base', 'post']))
    top = [f for f in listing['parts']['post']['faces'] if f.get('normal') == [0, 0, 1]]
    assert len(listing['parts']['base']['faces']) == 6 and len(top) == 1 and top[0]['worldCentreMm'] == [30, 20, 50], listing
    job = dict(revision=rev, name='Side push',
               parts=dict(base=dict(material='6061-T6'), post=dict(material='S235')),
               supports=[dict(type='fixed', faces=[dict(part='base', side='-Z')], basis='Bolted flat to a rigid bench')],
               loads=[dict(type='force', faces=[dict(part='post', face=top[0]['face'])], forceN=[100., 0, 0]),
                      dict(type='gravity', g=[0, 0, -1.])],
               meshSizeMm=6, convergence=dict(maxMeshes=2))
    # Does the study form run through the same tool, link the Analysis view and give the agent the factor of safety?
    saved = call(job)
    study = saved['study']
    assert saved['viewerUrl'] == f"/p/{pid}/?rev={rev}#ws=analysis&study={study['id']}", saved['viewerUrl']
    assert study['safetyFactor'] > 0 and study['weakestPart'] in ('base', 'post'), study
    # ... and does the single-component form the tool always took still work beside it?
    old = call(dict(revision=rev, part='bar', case='Axial test', fixedFace='-X', supportBasis='Clamped test end',
                    modulusMPa=70000., poisson=0., materialSource='https://example.org/synthetic-test-material'))
    assert np.isclose(old['study']['peakMPa'], 10, rtol=1e-6) and 'form' not in old['study'], old['study']
    # Does Activity show only the task titles and the result line it already showed for these tools: reading the
    # faces is inspecting the components, and a study's line is its highest stress and largest movement?
    import common
    jobs = common.job_list(directory=projects.ROOT / 'workspaces' / pid / 'work' / 'jobs')
    assert sorted(j['title'] for j in jobs) == ['Inspect component', 'Solve component stress', 'Solve component stress'], [j['title'] for j in jobs]
    lines = {j['result'] for j in jobs if j['title'] == 'Solve component stress'}
    assert lines == {f"{x['study']['peakMPa']:.3g} MPa · {x['study']['displacementMm']:.3g} mm" for x in (saved, old)}, lines
    assert [j['result'] for j in jobs if j['title'] == 'Inspect component'] == ['Inspect component'], jobs
    with projects.database() as db:
        # Is the study form kept out of the single-component worker, whose code is part of its saved studies' ids, so
        # those keep their ids and are not solved again?
        try:
            native_stress.study(db, pid, job)
        except (KeyError, ValueError):
            pass
        else:
            raise AssertionError('native_stress.py ran the study form: every saved single-component study would get a new id.')
        rid, doc = cad.rev(db, pid, rev)
        listed = {s['id']: s for s in project_studies.summaries(pid, rid, doc['parts'])}
        assert set(listed) == {study['id'], old['study']['id']}, list(listed)
        # Does the result carry every field the Analysis page reads, so it shows as the old studies do?
        s = listed[study['id']]
        assert s['part'] in ('base', 'post') and s['mesh'] == doc['parts'][s['part']]['mesh'] and s['scope'] == '2 bonded parts · linear static'
        for key in ('peakMPa', 'displacementMm'):
            assert isinstance(s[key], float) and s[key] > 0, key
        for key in ('forceN', 'reactionN', 'loadPointMm', 'supportPointMm'):
            assert len(s[key]) == 3 and all(np.isfinite(s[key])), key
        assert np.allclose(np.add(s['forceN'], s['reactionN']), 0, atol=1e-6) and np.isclose(s['forceN'][0], 100)
        assert s['loadedFace'] == f"post face {top[0]['face']}; weight" and s['fixedFace'] == 'fixed: base face 5', (s['loadedFace'], s['fixedFace'])
        assert isinstance(s['converged'], bool) and s['supportBasis'] == 'Bolted flat to a rigid bench' and s['materialSource']
        assert s['loadRingsMm'] and s['supportRingsMm'] and s['section'] is None and s['fieldUrl'].endswith(study['id'])
        assert s['safetyFactor'] == min(p['safetyFactor'] for p in s['parts']) and {p['part'] for p in s['parts']} == {'base', 'post'}
        # Does the reply say which faces each selection matched, so the agent can confirm them?
        held, pushed = study['matched'][:2]
        assert held['what'] == 'fixed support' and [(f['part'], f['face'], f['surface']) for f in held['faces']] == [('base', 5, 'plane')], held
        assert pushed['what'] == 'force load' and pushed['faces'][0]['worldCentreMm'] == [30, 20, 50] and np.allclose(pushed['resultantN'], [100, 0, 0]), pushed
        # Is its stress field one the page accepts, with outward faces round both parts?
        field = json.loads(project_studies.field(db, pid, rid, study['id']))
        volume = page_field_ok(field, s)
        assert abs(volume - (60 * 40 * 10 + 20 * 20 * 40)) < 1, volume
        # Does the record keep what was loaded, held and assumed, what each face selection matched, and how it was solved?
        folder = project_studies.folder(pid, rid) / study['id']
        record = json.loads((folder / 'study.json').read_bytes())
        assert record['form'] == 'stress-study 1' and record['definition']['parts']['post']['material']['yieldMPa'] == 235
        [held] = record['supports']
        assert held['type'] == 'fixed' and held['basis'] == 'Bolted flat to a rigid bench' and [(f['part'], f['face']) for f in held['faces']] == [('base', 5)]
        assert np.allclose(held['reactionN'], s['reactionN'])
        push, weight = record['loads']
        assert push['faces'][0]['part'] == 'post' and np.isclose(push['faces'][0]['exposedAreaMm2'], 400) and np.allclose(push['resultantN'], [100, 0, 0]), push
        assert np.isclose(-weight['resultantN'][2], (24000 * 2700 + 16000 * 7850) * 1e-12 * 9806.65, rtol=1e-6), weight
        assert [b['parts'] for b in record['bonds']] == [['base', 'post']] and abs(record['bonds'][0]['areaMm2'] - 400) < 1e-6
        assert len(record['meshes']) == 2 and record['balance']['balanced'] and record['convergence']['maxMeshes'] == 2
        assert len(record['assumptions']) >= 5 and set(record['software']) == {'gmsh', 'scikitFem', 'scipy', 'pyamg'}
        # Is the same study answered from its saved result, without solving again?
        stamp = (folder / 'result.json').stat().st_mtime_ns
        started = time.monotonic()
        again = stress_study.project_study(db, pid, job)
        assert again['id'] == study['id'] and (folder / 'result.json').stat().st_mtime_ns == stamp and time.monotonic() - started < 5
        # Does a several-part study disappear when any one of its parts no longer has the solved geometry?
        for part in ('base', 'post'):
            changed = {k: dict(v, mesh='0' * 64) if k == part else v for k, v in doc['parts'].items()}
            assert study['id'] not in {x['id'] for x in project_studies.summaries(pid, rid, changed)}, part
        # Is a force given in a part's own axes turned with the part (an arm turned 90 degrees about Z), and recorded both ways?
        turned = stress_study.project_study(db, pid, dict(revision=rev, name='Arm tip', parts=dict(arm=dict(material='6061-T6', meshSizeMm=4)),
                                                   supports=[dict(type='fixed', faces=[dict(part='arm', side='-X')], basis='Welded to the frame')],
                                                   loads=[dict(type='force', faces=[dict(part='arm', side='+X')], forceN=[0, 0, -10.], frame='part'),
                                                          dict(type='force', faces=[dict(part='arm', side='+X')], forceN=[10., 0, 0], frame='part')],
                                                   convergence=dict(maxMeshes=2)))
        arm_record = json.loads((project_studies.folder(pid, rid) / turned['id'] / 'study.json').read_bytes())
        along = arm_record['loads'][1]
        assert np.allclose(along['forceN'], [0, 10, 0], atol=1e-9) and along['partAxesForceN'] == [10, 0, 0] and along['frame'] == 'assembly', along
        assert np.allclose(turned['forceN'], [0, 10, -10], atol=1e-9) and np.allclose(turned['reactionN'], [0, -10, 10], atol=1e-6), turned['forceN']
        # Is the highest stress the page shows the highest of every part, also when the weakest part (closest to its
        # yield) is a less stressed one of a weaker material: a 5052-H32 deck at 8 MPa beside a 6061-T6 rail at 10 MPa?
        strips = stress_study.project_study(db, pid, dict(
            revision=rev, name='Deck and rail', parts=dict(rail=dict(material='6061-T6'), deck=dict(material='5052-H32')), meshSizeMm=5,
            supports=[dict(type='roller', faces=[dict(part=k, side=side) for k in ('rail', 'deck')], basis='Held square on three faces')
                      for side in ('-X', '-Y', '-Z')],
            loads=[dict(type='force', faces=[dict(part='rail', side='+X')], forceN=[1000., 0, 0]),
                   dict(type='force', faces=[dict(part='deck', side='+X')], forceN=[800., 0, 0])]))
        rows = {p['part']: p for p in strips['parts']}
        assert np.isclose(rows['rail']['peakMPa'], 10, rtol=1e-6) and np.isclose(rows['deck']['peakMPa'], 8, rtol=1e-6), rows
        assert strips['weakestPart'] == 'deck' and np.isclose(strips['safetyFactor'], 20, rtol=1e-6) and np.isclose(strips['weakestPeakMPa'], 8, rtol=1e-6), strips
        assert np.isclose(strips['peakMPa'], 10, rtol=1e-6) and strips['peakPart'] == 'rail' and 200 <= strips['peakPointMm'][1] <= 210, strips
        strip_field = json.loads(project_studies.field(db, pid, rid, strips['id']))
        page_field_ok(strip_field, strips)
        assert strip_field['maxMPa'] == strips['peakMPa'] and np.isclose(max(strip_field['vonMisesMPa']), 10, rtol=1e-6), strip_field['maxMPa']
        strip_results = json.loads((project_studies.folder(pid, rid) / strips['id'] / 'study.json').read_bytes())['results']
        assert (strip_results['peakMPa'], strip_results['peakPart'], strip_results['weakestPart']) == (strips['peakMPa'], 'rail', 'deck'), strip_results
        assert strip_results['weakestPeakMPa'] == strips['weakestPeakMPa'], strip_results
        # Is a mesh far too fine refused before any meshing starts?
        started = time.monotonic()
        try:
            stress_study.project_study(db, pid, dict(job, meshSizeMm=.2))
        except ValueError as exc:
            assert 'elements, more than the 150,000 a study meshes' in str(exc) and time.monotonic() - started < 20, exc
        else:
            raise AssertionError('A mesh of millions of elements was attempted.')
        # Is a wrong study refused with what to fix?
        for wrong, expected in ((dict(job, colour='red'), 'Unknown stress study keys: colour'),
                                (dict(job, supports=[dict(job['supports'][0], basis='')]), 'the basis'),
                                (dict(job, parts=dict(base=dict(material='Unobtainium'))), 'Unknown material'),
                                (dict(job, loads=[dict(type='force', faces=[dict(part='post', surface='plane')], forceN=[1, 0, 0])]), 'matches 6 face(s) of part post, not 1')):
            try:
                stress_study.project_study(db, pid, wrong)
            except ValueError as exc:
                assert expected in str(exc), (expected, exc)
            else:
                raise AssertionError('Accepted a wrong study: ' + expected)
    print(f"Study form through static_study: {len(listing['parts']['post']['faces'])} faces listed, factor of safety "
          f"{s['safetyFactor']:.3g} ({s['weakestPart']}), record with {len(record['assumptions'])} assumptions, the page's field "
          f"rules met (enclosed {volume:.1f} mm3), cached; the old form still gives 10 MPa.")


def inner_peak():
    """Is the top of the page's stress legend the highest stress the study serves, also when that stress lies inside,
    off the outside surface the field draws: a stiff core bonded inside a hollow block? The study's own code makes
    the summary and the field together (stress_study._outputs)."""
    import cadquery as cq
    import numpy as np
    import stress_faces as faces
    import stress_materials as materials
    import stress_study as st

    def made(name, modulus, yield_mpa):
        return materials.material(dict(name=name, modulusMPa=modulus, poisson=.3, yieldMPa=yield_mpa, densityKgM3=2700,
                                       source='https://example.org/' + name))
    inside = cq.Solid.makeBox(20, 10, 10).moved(cq.Location(cq.Vector(5, 5, 5)))
    hollow = cq.Solid.makeBox(30, 20, 20).cut(inside).Solids()[0]
    parts = [st.Part.made_of('shell', hollow, np.eye(4), made('shell', 70000, 240)), st.Part.made_of('core', inside, np.eye(4), made('core', 700000, 2400))]
    side = lambda s: faces.checked(dict(part='shell', side=s), {'shell', 'core'})
    study = st.Study(parts, [dict(type='roller', faces=[side(s)], basis='Held square on three faces') for s in ('-X', '-Y', '-Z')],
                     [dict(type='force', faces=[side('+X')], forceN=[3000., 0, 0])])
    outcome = study.run({'shell': 3., 'core': 3.}, max_levels=2)
    definition = dict(name='Core in a hollow block', bondToleranceMm=.01,
                      convergence=dict(peakChangePercent=5., movementChangePercent=2., refineBelowSafetyFactor=3., maxMeshes=2))
    _, result, field = st._outputs('test', 1, '0' * 64, definition, {'shell': '1' * 64, 'core': '2' * 64}, study, outcome)
    volume = page_field_ok(field, result)
    outside = max(field['vonMisesMPa'])
    assert abs(volume - 30 * 20 * 20) < 1, volume          # the field is the block's outside only: the core has no outside surface
    assert result['peakPart'] == 'core' and field['maxMPa'] == result['peakMPa'] and outside < .5 * result['peakMPa'], (result['peakPart'], field['maxMPa'], result['peakMPa'], outside)
    print(f"Inner peak: the core's {result['peakMPa']:.1f} MPa tops the legend, above the outside surface's highest {outside:.1f} MPa.")


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA'] = tmp
        os.environ['BOARD_WORK_EVENTS'] = str(Path(tmp) / 'events.jsonl')
        run()
    inner_peak()
