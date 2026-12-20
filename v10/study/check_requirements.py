"""check_requirements.py (18 Dec 2026): each project's requirements in numbers, each tied to the check that proves it, with a status
computed from the records (project_requirements.py). In a throwaway data folder, on a coupon pulled along its length and a guard beside
it (the CAD built by the kernel, every check run by the agent's own tools):
  Q1 a project with no requirement saved reads an empty table, writes nothing to read it, and its definition of done reads as before
  Q2 saving refuses what cannot be measured or traced (an unknown unit, crossed limits, a yes/no with a unit, an unknown source, a derived
     requirement without how), and a refused call saves nothing
  Q3 a current check inside its limit is met with its margin in the requirement's own unit (a calculation in MPa and in kPa, a surface
     clearance, a stress study); a link to what cannot prove it is refused (no such check, a load case, a number for a yes/no, a clearance's
     own pass for a yes/no, another unit); two parts that overlap never meet a gap requirement, not even 'at least 0 mm', and the
     requirement then shows no margin, not the margin of another pair that is clear
  Q4 (seeded fault: a missing check) a requirement with no proof, or whose check is gone or not finished, is not checked, never met
  Q5 (seeded fault: a stale result) after a thinner coupon every check that read it is stale, never met, even where its number would still
     pass; the guard's own check stays met; a stale check cannot be linked; the check run again is linked and counts
  Q6 a changed load case on the same solid makes the stress study stale and leaves the calculations current; a new limit is compared again;
     a reworded requirement makes its proofs stale; a changed brief makes the requirements citing it stale, while a brief rewritten during
     a turn leaves that turn's definition of done, the agent's table read through its tool and the reviewer's records on the turn's own
     brief; a study of several parts depends on every one of them
  Q7 the cost requirement reads the BOM total in its own currency (a USD line at the BOM's rates); a missing line is not checked, one call
     records it and proves the cost by the total it completes (its table read after both), a part changed since its line is stale, the line
     recorded again counts at once
  Q8 a calculation on an owner reading goes stale when the owner gives a newer reading
  Q9 the definition of done stays open while a requirement in numbers is not met, stale or not checked, counts a brief requirement one of
     them cites as linked, and closes when all are met
  Q10 the route serves the same table to this computer (an older revision on request) and refuses a write itself, also with the project token;
      the independent reviewer reads it
  Q11 one requirement takes a proof for each position of the largest station grid (a check run with poses='all'); the worst one governs
  Q12 until the owner's screen review no instruction or tool text tells the agent to save requirements in numbers or tells its reviewer
      about them, and a project without them shows none of the new text in its definition of done; the held words save as numbers only
      what a check can prove
  python v10/study/check_requirements.py     exit 0 when every case passes (the CAD Python: it builds CAD and solves a stress study)"""
import asyncio
import datetime
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))
scratch = tempfile.mkdtemp(prefix='requirements-')
os.environ.setdefault('BOARD_WORK_DATA', scratch)
os.environ.setdefault('BOARD_WORK_EVENTS', os.path.join(scratch, 'events.jsonl'))
os.environ['BOARD_QUESTIONS_TIMER'] = 'off'
os.environ.update(BOARD_CONSOLE='off', BOARD_GENERATOR_PYTHON='/usr/bin/false')          # (Q10: the loopback server starts no agent)
import bom_data  # noqa: E402
import cad_history as cad  # noqa: E402
import common as W  # noqa: E402
import projects as P  # noqa: E402
import project_chat  # noqa: E402
import project_deliverables as D  # noqa: E402
import project_queue  # noqa: E402
import project_requirements as RQ  # noqa: E402

project_queue.wake = lambda pid: None
P.initialize()
failed = []
S = {}          # what the cases build on, in order
TODAY = datetime.date.today().isoformat()
MATERIAL = 'https://example.org/synthetic-test-material'


def case(name):
    def run(fn):
        try:
            fn()
            print('PASS', name, flush=True)
        except Exception as exc:          # (every case runs; the exit code counts the failures)
            failed.append(name)
            print('FAIL', name, '·', type(exc).__name__, str(exc)[:900], flush=True)
        return fn
    return run


def call(name, payload, mid=None, pid=None):
    """one of the agent's own tools, as the agent calls it (in the coupon's project unless another is named)"""
    tools = {t.name: t for t in project_chat.project_tools(pid or S['pid'], mid or S['mid'], 'codex')}
    out = asyncio.run(tools[name].handler({'json': json.dumps(payload)}))
    assert not out.get('isError'), out
    return json.loads(out['content'][0]['text'])


def refused(payload, text, mid=None):
    try:
        call('deliverables', payload, mid)
    except ValueError as exc:
        assert text.lower() in str(exc).lower(), (text, str(exc))
        return str(exc)
    raise AssertionError('not refused: ' + text)


def newest(kind, title=None, pid=None):
    """the evidence ref of the newest finished check of this kind (and title)"""
    for job in W.job_list(directory=D.jobs_dir(pid or S['pid'])):
        trace = job.get('geometryCheck') or {}
        if RQ.job_kind(trace) == kind and (title is None or trace.get('title') == title):
            return job['id']
    raise AssertionError('no %s check %s' % (kind, title or ''))


def table(rev=None):
    with P.database() as db:
        return RQ.table(db, S['pid'], rev)


def row(data, key):
    return next(r for r in data['requirements'] if r['id'] == key)


def close(a, b, tol=1e-9):
    return abs(a - b) <= tol * max(1.0, abs(b))


def commit(change):
    with P.database() as db:
        revision = cad.commit(db, S['pid'], dict(change, base=S['rev']), 'Check')
        db.commit()
    S['rev'] = revision
    return revision


def block(width, depth, height):
    return [dict(id='blank', type='block', args=dict(width=width, depth=depth, height=height))]


def nominal_stress(revision, title='Nominal axial stress'):
    inputs = dict(F=dict(value=600, unit='N', basis='The pull in the brief'), w=dict(part='bar', feature='blank', parameter='depth'),
                  t=dict(part='bar', feature='blank', parameter='height'))
    value = call('calculate', dict(revision=revision, title=title, expression='F/(w*t)', inputs=inputs, outputUnit='MPa'))['value']
    return value, newest('calculation', title)


def study(revision):
    out = call('static_study', dict(revision=revision, part='bar', case='Pull', fixedFace='-X', supportBasis='Clamped test end',
                                    modulusMPa=70000., poisson=0., materialSource=MATERIAL))
    return out['study']


@case('Q1 no requirement saved: an empty table, nothing written to read it, the definition of done as before')
def q1():
    with P.database() as db:
        pid = P.create(db, 'Pull coupon')
        note = P.uid()
        P.entry(db, pid, note, 'note', 'A coupon that carries a 600 N pull, 1 mm clear of its guard, for under 30 EUR, kept dry.')
        db.commit()
        mid, _ = project_queue.enqueue(db, pid, 'Design it', 'fixture-requirements-01')
        version = db.execute('SELECT version FROM brief_turn WHERE message=?', (mid,)).fetchone()[0]
        brief = [dict(text=t, sources=['entry:' + note]) for t in ('Carries a 600 N pull', 'Stays 1 mm clear of its guard', 'Costs under 30 EUR', 'No water gets in')]
        db.execute('UPDATE brief_version SET synthesis=? WHERE project=? AND version=?', (json.dumps(dict(requirements=brief, open=[])), pid, version))
        db.commit()
        S.update(pid=pid, mid=mid, version=version, brief=brief, rev=0)
        S['bar'] = dict(name='Coupon', features=block(40, 10, 6), tip=1, loads=[dict(case='Pull', face='+X', force=[600, 0, 0])])
        commit(dict(component='bar', message='Coupon', definition=S['bar']))
        commit(dict(component='guard', message='Guard', definition=dict(name='Guard', features=block(10, 10, 6), tip=1, placement=dict(origin=[42, 0, 0]))))
        S['first'] = S['rev']
        S['keys'] = keys = [k for k, _ in D.requirements(db, pid, mid)]
    data = table()
    assert data['requirements'] == [] and data['revision'] == S['rev'] and data['summary'] == 'no requirement saved', data
    assert [b['key'] for b in data['brief']] == keys and not any(b['requirements'] for b in data['brief']), data['brief']
    with P.database() as db:
        item = D.check_requirements(db, pid, mid, S['rev'])
        before = '0 of 4 requirements have evidence. Unlinked: ' + '; '.join('%s: %s' % (k, b['text']) for k, b in zip(keys, brief))
        assert not item['ok'] and item['detail'] == before and 'in numbers' not in item['detail'], item
        assert not RQ.present(db), 'reading the table or the definition of done created the requirement tables'


@case('Q2 saving refuses what cannot be measured or traced; a refused call saves nothing')
def q2():
    keys = S['keys']
    good = dict(id='stress', text='The coupon carries the 600 N pull', quantity='nominal axial stress', unit='MPa', max=12, source=dict(kind='brief', ref=keys[0]))
    S['good'] = good
    for bad, text in ((dict(good, unit='furlong'), 'unit, one of'), (dict(good, min=20), 'min above max'), (dict(good, max=None), 'max, min'),
                      (dict(good, max=float('nan')), 'finite number'), (dict(good, **{'pass': True}), 'no unit'), (dict(good, id='a b'), 'letters'),
                      (dict(good, extra=1), 'unknown fields'), (dict(good, source=dict(kind='brief', ref='R0000000000')), 'requirement key of the brief'),
                      (dict(good, source=dict(kind='standard', ref='http://www.example.org/x')), 'https'),
                      (dict(good, source=dict(kind='answer', ref='nothing')), 'answered owner question'),
                      (dict(good, source=dict(kind='input', ref='entry:nothing')), 'owner input')):
        refused(dict(requirements=[bad]), text)
    derived = dict(good, id='peak', source=dict(kind='derived', ref='stress'))
    refused(dict(requirements=[good, derived]), 'note says how')
    refused(dict(requirements=[good, dict(derived, source=dict(kind='derived', ref='nothing', note='x'))]), 'another requirement')
    refused(dict(requirements=[good, good]), 'listed twice')
    with P.database() as db:
        assert not RQ.records(db, S['pid']), 'a refused call saved something'
    saved = call('deliverables', dict(requirements=[
        good,
        dict(good, id='stress-kpa', unit='kPa', max=12000),
        dict(id='peak', text='The coupon carries the 600 N pull without yielding', quantity='peak stress in the coupon', unit='MPa', max=15,
             source=dict(kind='derived', ref='stress', note='the solid\'s peak under the same pull, below a quarter of the yield')),
        dict(id='gap', text='Stays 1 mm clear of its guard', quantity='gap between the coupon and the guard', unit='mm', min=1, source=dict(kind='brief', ref=keys[1])),
        dict(id='guard-width', text='The guard is at most 12 mm wide', quantity='guard width', unit='mm', max=12, source=dict(kind='standard', ref='https://www.iso.org/standards.html')),
        dict(id='cost', text='Costs under 30 EUR', quantity='parts cost', unit='EUR', max=30, source=dict(kind='brief', ref=keys[2])),
        dict(id='water', text='No water gets in', quantity='water ingress test', source=dict(kind='brief', ref=keys[3]), **{'pass': True})]))
    assert saved['requirements'] == ['stress', 'stress-kpa', 'peak', 'gap', 'guard-width', 'cost', 'water'], saved
    data = table()
    assert [r['status'] for r in data['requirements']] == ['not checked'] * 7, [(r['id'], r['status']) for r in data['requirements']]
    assert row(data, 'peak')['source']['current'] and row(data, 'peak')['version'] == 1


@case('Q3 a current check inside its limit is met with its margin in the requirement\'s unit; what cannot prove it is refused')
def q3():
    rev = S['rev']
    value, S['calc'] = nominal_stress(rev)
    assert close(value, 10), value
    width = call('calculate', dict(revision=rev, title='Guard width', expression='w', inputs=dict(w=dict(part='guard', feature='blank', parameter='width')), outputUnit='mm'))
    assert close(width['value'], 10)
    S['width'] = newest('calculation', 'Guard width')
    clear = call('check', dict(mode='surface-clearance', revision=rev, first=dict(part='bar'), second=dict(part='guard'), minimumMm=1))
    assert close(clear['check']['distanceMm'], 2, 1e-6), clear
    S['gap'] = newest('surface-clearance')
    call('check', dict(mode='load-case', revision=rev, case='Pull'))
    S['load'] = newest('load-case')
    S['study'] = solved = study(rev)
    assert solved['converged'] and close(solved['peakMPa'], 10, 1e-6), solved
    for proof, text in ((dict(requirement='stress', checks=[dict(ref='check_20260101_000000_0000')]), 'no check'),
                        (dict(requirement='stress', checks=[dict(ref=S['load'])]), 'keeps no result'),
                        (dict(requirement='water', checks=[dict(ref=S['calc'])]), 'yes/no'),
                        (dict(requirement='water', checks=[dict(ref=S['gap'], metric='pass')]), 'has no pass'),          # (its limit is the requirement's)
                        (dict(requirement='stress', checks=[dict(ref=S['gap'], metric='distanceMm')]), 'distanceMm is in mm'),
                        (dict(requirement='stress', checks=[dict(ref=S['gap'])]), 'gives nothing in MPa'),
                        (dict(requirement='stress', checks=[dict(ref='study:' + '0' * 64)]), 'not saved'),
                        (dict(requirement='stress', checks=[dict(ref=S['calc'], metric='peakMPa')]), 'has no peakMPa'),
                        (dict(requirement='nothing', checks=[]), 'unknown requirement')):
        refused(dict(proofs=[proof]), text)
    out = call('deliverables', dict(proofs=[dict(requirement='stress', checks=[dict(ref=S['calc'])]),
                                            dict(requirement='stress-kpa', checks=[dict(ref=S['calc'], metric='value')]),
                                            dict(requirement='peak', checks=[dict(ref='study:' + solved['id'], metric='peakMPa')]),
                                            dict(requirement='gap', checks=[dict(ref=S['gap'], metric='distanceMm')]),
                                            dict(requirement='guard-width', checks=[dict(ref=S['width'])])]))
    assert [p['status'] for p in out['proofs']] == ['met'] * 5, out
    data = table()
    stress, kpa, peak, gap, guard = (row(data, k) for k in ('stress', 'stress-kpa', 'peak', 'gap', 'guard-width'))
    assert stress['status'] == 'met' and close(stress['margin'], 2) and close(stress['marginRatio'], 2 / 12) and close(stress['value'], 10), stress
    assert kpa['status'] == 'met' and close(kpa['margin'], 2000) and close(kpa['value'], 10000), 'converted into the requirement\'s kPa: %s' % kpa
    assert peak['status'] == 'met' and close(peak['margin'], 5, 1e-6), peak
    assert gap['status'] == 'met' and close(gap['margin'], 1, 1e-6) and close(gap['marginRatio'], 1, 1e-6), gap
    assert guard['status'] == 'met' and close(guard['margin'], 2), guard
    proof = stress['proofs'][0]
    assert proof['current'] and proof['checkedRevision'] == S['rev'] and proof['ref'] == S['calc'] and proof['checkedAt'], proof
    assert data['counts'] == {'met': 5, 'not met': 0, 'stale': 0, 'not checked': 2}, data['counts']
    # (in a project of their own, a middle block with one block 2 mm clear of it and one that overlaps it by 300 mm3: the kernel gives a
    # gap of 0 mm for touching and for overlapping solids alike, so even 'at least 0 mm' is not met by an overlap, and the clear pair's
    # margin is no margin of a requirement that is not met)
    with P.database() as db:
        pid = P.create(db, 'Overlapping blocks')
        P.entry(db, pid, P.uid(), 'note', 'Blocks side by side, never running into each other.')
        db.commit()
        mid, _ = project_queue.enqueue(db, pid, 'Check the gap', 'fixture-requirements-03')
        db.commit()
        rev = 0
        for key, x, width in (('left', 0, 40), ('right', 35, 40), ('clear', -12, 10)):
            rev = cad.commit(db, pid, dict(component=key, message=key, base=rev, definition=dict(name=key, features=block(width, 10, 6), tip=1, placement=dict(origin=[x, 0, 0]))), 'Check')
            db.commit()
    refs = {}
    for other in ('clear', 'right'):
        refs[other] = (call('check', dict(mode='surface-clearance', revision=rev, first=dict(part='left'), second=dict(part=other), minimumMm=0), mid, pid)['check'],
                       newest('surface-clearance', pid=pid))
    (spaced, clear_ref), (clash, clash_ref) = refs['clear'], refs['right']
    assert spaced['status'] == 'clear' and close(spaced['distanceMm'], 2, 1e-6) and not spaced['overlapMm3'] and clear_ref != clash_ref, (spaced, clear_ref, clash_ref)
    assert clash['status'] == 'interference' and clash['distanceMm'] < 1e-9 and close(clash['overlapMm3'], 300, 1e-6), clash
    out = call('deliverables', dict(requirements=[dict(id='apart', text='The blocks never run into each other', quantity='gap between the blocks', unit='mm', min=0,
                                                       source=dict(kind='standard', ref='https://www.iso.org/standards.html'))],
                                    proofs=[dict(requirement='apart', checks=[dict(ref=clear_ref, metric='distanceMm'), dict(ref=clash_ref, metric='distanceMm')])]), mid, pid)
    assert out['proofs'] == [dict(requirement='apart', status='not met', margin=None, unit='mm')], 'an overlap never proves a gap, and no other margin stands for it: %s' % out
    with P.database() as db:
        apart = row(RQ.table(db, pid), 'apart')
    alone = next(p for p in apart['proofs'] if p['ref'] == clear_ref)
    assert alone['status'] == 'met' and close(alone['margin'], 2, 1e-6), 'the clear pair on its own is met by 2 mm: %s' % alone
    assert apart['status'] == 'not met' and 'the parts overlap by 300 mm3' in apart['reason'], apart
    assert (apart['margin'], apart['marginRatio'], apart['value']) == (None, None, None), 'not met with no margin, not the clear pair\'s 2 mm: %s' % apart


@case('Q4 (seeded fault) no proof, a check that is gone, a check not finished: not checked, never met')
def q4():
    data = table()
    water = row(data, 'water')
    assert water['status'] == 'not checked' and 'no check is linked' in water['reason'] and water['margin'] is None, water
    assert row(data, 'cost')['status'] == 'not checked'
    path = Path(W.job_path(S['width'], D.jobs_dir(S['pid'])))
    kept = path.read_bytes()
    path.unlink()
    try:
        guard = row(table(), 'guard-width')
        assert guard['status'] == 'not checked' and 'no check' in guard['reason'] and guard['margin'] is None, guard
    finally:
        path.write_bytes(kept)
    assert row(table(), 'guard-width')['status'] == 'met', 'the record back: met again'
    W.job_update(S['width'], state='running', directory=D.jobs_dir(S['pid']))
    try:
        guard = row(table(), 'guard-width')
        assert guard['status'] == 'not checked' and 'is running' in guard['reason'], guard
    finally:
        W.job_update(S['width'], state='done', directory=D.jobs_dir(S['pid']))
    assert row(table(), 'guard-width')['status'] == 'met'


@case('Q5 (seeded fault) after a thinner coupon its checks are stale, never met; the guard\'s stays met; the check run again counts')
def q5():
    before = S['rev']
    after = commit(dict(component='bar', message='Thinner coupon', edit=dict(kind='parameter', feature='blank', field='height', value=5)))
    data = table()
    for key in ('stress', 'stress-kpa', 'peak', 'gap'):
        r = row(data, key)
        assert r['status'] == 'stale' and r['margin'] is None and r['value'] is None, r
        assert 'since revision %d' % before in r['reason'] and 'bar' in r['reason'], r
        assert r['proofs'][0]['result'] == 'met' and not r['proofs'][0]['current'], 'its number alone would pass: stale all the same: %s' % r['proofs'][0]
    assert 'guard' not in row(data, 'stress')['reason'], 'only what changed is named'
    assert row(data, 'guard-width')['status'] == 'met', 'a check that read only the guard is still current'
    assert data['counts'] == {'met': 1, 'not met': 0, 'stale': 4, 'not checked': 2}, data['counts']
    refused(dict(proofs=[dict(requirement='stress', checks=[dict(ref=S['calc'])])]), 'run the check again')
    value, S['calc'] = nominal_stress(after, 'Nominal axial stress, thinner')
    assert close(value, 12), value
    call('deliverables', dict(proofs=[dict(requirement='stress', checks=[dict(ref=S['calc'])]), dict(requirement='stress-kpa', checks=[dict(ref=S['calc'])])]))
    data = table()
    stress = row(data, 'stress')
    assert stress['status'] == 'met' and abs(stress['margin']) < 1e-9 and stress['proofs'][0]['checkedRevision'] == after, 'at the limit is met: %s' % stress
    assert len(stress['proofs']) == 1, 'the proofs set again replace the stale one'
    assert row(data, 'stress-kpa')['status'] == 'met'


@case('Q6 a new load case stales the study only; a new limit is compared again; a reworded requirement or a changed brief is stale')
def q6():
    S['study'] = solved = study(S['rev'])
    assert close(solved['peakMPa'], 12, 1e-6), solved
    call('deliverables', dict(proofs=[dict(requirement='peak', checks=[dict(ref='study:' + solved['id'], metric='peakMPa')])]))
    assert row(table(), 'peak')['status'] == 'met'
    S['bar'] = dict(S['bar'], features=block(40, 10, 5), loads=[dict(case='Pull', face='+X', force=[700, 0, 0])])
    commit(dict(component='bar', message='Harder pull', definition=S['bar']))
    data = table()
    peak = row(data, 'peak')
    assert peak['status'] == 'stale' and 'the load case Pull of bar' in peak['reason'], peak
    assert row(data, 'stress')['status'] == 'met', 'the calculation read only dimensions, which did not change'
    good = S['good']
    call('deliverables', dict(requirements=[dict(good, max=11)]))
    stress = row(table(), 'stress')
    assert stress['status'] == 'not met' and close(stress['margin'], -1) and stress['version'] == 2, 'a new limit is compared again: %s' % stress
    call('deliverables', dict(requirements=[dict(good, text='The coupon carries the 600 N pull at room temperature')]))
    stress = row(table(), 'stress')
    assert stress['status'] == 'stale' and 'reworded' in stress['reason'], stress
    call('deliverables', dict(proofs=[dict(requirement='stress', checks=[dict(ref=S['calc'])])]))
    assert row(table(), 'stress')['status'] == 'met', 'linked again to the reworded requirement'
    with P.database() as db:
        changed = [dict(S['brief'][0], text='Carries a 700 N pull')] + S['brief'][1:]
        db.execute('UPDATE brief_version SET synthesis=? WHERE project=? AND version=?', (json.dumps(dict(requirements=changed, open=[])), S['pid'], S['version']))
        db.commit()
    stress = row(table(), 'stress')
    assert stress['status'] == 'stale' and not stress['source']['current'] and 'brief requirement' in stress['reason'], stress
    assert stress['proofs'][0]['status'] == 'met', 'its check is current: the requirement itself is out of date'
    with P.database() as db:
        db.execute('UPDATE brief_version SET synthesis=? WHERE project=? AND version=?', (json.dumps(dict(requirements=S['brief'], open=[])), S['pid'], S['version']))
        db.commit()
    assert row(table(), 'stress')['status'] == 'met'
    # (the brief rewritten while the turn runs: the turn's definition of done, the agent's table through its own tool and the reviewer's
    # records read the turn's own brief, which the agent can still cite in that turn; the page reads the newest brief)
    import project_review
    with P.database() as db:
        turn = db.execute('SELECT sources FROM brief_version WHERE project=? AND version=?', (S['pid'], S['version'])).fetchone()
        db.execute('INSERT INTO brief_version(project,version,digest,sources,created,synthesis) VALUES(?,?,?,?,?,?)',
                   (S['pid'], S['version'] + 1, 'rewritten-during-the-turn', turn['sources'], time.time(), json.dumps(dict(requirements=changed, open=[]))))
        db.commit()
    try:
        assert row(table(), 'stress')['status'] == 'stale', 'the page reads the newest brief'
        with P.database() as db:
            item = D.check_requirements(db, S['pid'], S['mid'], S['rev'])
            reviewed = project_review.records(db, S['pid'], S['mid'])['requirementTable']
        reads = {'the agent\'s table': call('deliverables', dict(table=True)),
                 'the agent\'s table after the writes of its call': call('deliverables', dict(requirements=[], table=True))['table'], 'the reviewer\'s records': reviewed}
        assert not any(r.startswith('stress: ') for r in item['rows']), 'the definition of done judges the turn\'s own brief: %s' % item['rows']
        wrong = {name: row(read, 'stress')['status'] + ' · ' + row(read, 'stress')['reason'] for name, read in reads.items() if row(read, 'stress')['status'] != 'met'}
        assert not wrong, 'each read of the turn judges its own brief: %s' % wrong
    finally:
        with P.database() as db:
            db.execute('DELETE FROM brief_version WHERE project=? AND version=?', (S['pid'], S['version'] + 1))
            db.commit()
    # (a stress study of several bonded parts depends on every one of them, not only on its weakest part)
    assert RQ.dependencies('study', dict(part='bar', partMeshes={'guard': 'm2', 'bar': 'm1'})) == (['bar', 'guard'], 'riding'), 'every bonded part'
    assert RQ.dependencies('study', dict(part='bar')) == (['bar'], 'riding'), 'a study of one part depends on it alone'


@case('Q7 the cost requirement reads the BOM total in its currency; a missing line is not checked; a changed part is stale')
def q7():
    lines = [dict(component='bar', made=dict(process='CNC milled 6061', where='a local shop'), price=dict(amount=12.5, currency='EUR', basis='Shop quote', checked=TODAY)),
             dict(component='guard', made=dict(process='CNC milled 6061', where='a local shop'), price=dict(amount=10.0, currency='USD', basis='Shop quote', checked=TODAY))]
    call('deliverables', dict(bom=lines[:1]))
    refused(dict(proofs=[dict(requirement='cost', checks=[dict(ref='bom')])]), 'no BOM line for guard')
    # (one call records the missing line, proves the cost by the total it completes and reads the table after both)
    out = call('deliverables', dict(bom=lines[1:], proofs=[dict(requirement='cost', checks=[dict(ref='bom')])], table=True))
    assert out['bom'] == ['guard'] and out['proofs'][0]['status'] == 'met', 'the proof reads the BOM line of its own call: %s' % out
    assert row(out['table'], 'cost')['status'] == 'met', 'the table asked with writes is read after them: %s' % out.get('table')
    rates = bom_data.rates()['perEUR']
    total = 12.5 + 10.0 / rates['USD'] * rates['EUR']
    cost = row(table(), 'cost')
    assert cost['status'] == 'met' and close(cost['value'], total) and close(cost['margin'], 30 - total), (cost, total)
    commit(dict(component='guard', message='Wider guard', edit=dict(kind='parameter', feature='blank', field='width', value=11)))
    cost = row(table(), 'cost')
    assert cost['status'] == 'stale' and 'guard changed since its BOM line' in cost['reason'] and cost['margin'] is None, cost
    call('deliverables', dict(bom=lines[1:]))
    assert row(table(), 'cost')['status'] == 'met', 'the BOM total is read live: the line recorded again counts at once'


@case('Q8 a calculation on an owner reading goes stale when the owner gives a newer reading')
def q8():
    with P.database() as db:
        qid = P.ask(db, S['pid'], 'Guard gap', 'Measure the gap to the guard.', 'width')
        P.answer(db, S['pid'], dict(id=qid, value=8, unit='mm', revision=0))
        db.commit()
        mid, _ = project_queue.enqueue(db, S['pid'], 'Use my reading', 'fixture-requirements-02')
        db.commit()
    reading = 'measurement:%s:1' % qid
    call('calculate', dict(revision=S['rev'], title='Measured gap', expression='g', inputs=dict(g=dict(measurement=reading)), outputUnit='mm'), mid)
    call('deliverables', dict(requirements=[dict(id='measured-gap', text='The measured gap is at least 5 mm', quantity='measured gap', unit='mm', min=5,
                                                 source=dict(kind='input', ref=reading))],
                              proofs=[dict(requirement='measured-gap', checks=[dict(ref=newest('calculation', 'Measured gap'))])]), mid)
    gap = row(table(), 'measured-gap')
    assert gap['status'] == 'met' and close(gap['margin'], 3), gap
    with P.database() as db:
        P.answer(db, S['pid'], dict(id=qid, value=4, unit='mm', revision=1))
        db.commit()
    gap = row(table(), 'measured-gap')
    assert gap['status'] == 'stale' and 'newer reading of Guard gap' in gap['reason'] and not gap['source']['current'], gap


@case('Q9 the definition of done: open while one is not met, stale or not checked; a cited brief requirement is linked; closed when all are met')
def q9():
    with P.database() as db:
        item = D.check_requirements(db, S['pid'], S['mid'])
    assert not item['ok'] and 'water: not checked' in item['detail'] and any(r.startswith('peak: stale') for r in item['rows']), item
    assert 'Unlinked' not in item['detail'], 'every brief requirement is cited by a requirement in numbers: %s' % item['detail']
    call('deliverables', dict(requirements=[{'id': k, 'remove': True} for k in ('peak', 'gap', 'guard-width', 'water', 'measured-gap')]))
    with P.database() as db:
        item = D.check_requirements(db, S['pid'], S['mid'])
        assert not item['ok'] and 'Unlinked' in item['detail'] and S['keys'][1] in item['detail'] and S['keys'][0] not in item['detail'], item
        assert not db.execute('SELECT 1 FROM requirement_proof WHERE project=? AND requirement=?', (S['pid'], 'peak')).fetchone(), 'its proofs go with it'
    call('deliverables', dict(links=[dict(requirement=S['keys'][1], status='n/a', evidence=[], note='the guard moved out of the design'),
                                     dict(requirement=S['keys'][3], status='n/a', evidence=[], note='an indoor part')]))
    with P.database() as db:
        item = D.check_requirements(db, S['pid'], S['mid'])
        assert item['ok'] and '3 of 3 requirements in numbers met' in item['detail'], item
        gate = D.check(db, S['pid'], S['mid'])
    assert next(x for x in gate['items'] if x['key'] == 'requirements')['ok'], 'the definition of done reads the same item'


@case('Q10 the route serves the same table to this computer (an older revision on request) and refuses a write; the reviewer reads it')
def q10():
    import http.client
    from http.server import ThreadingHTTPServer
    import project_review
    import serve
    mac = ThreadingHTTPServer(('127.0.0.1', 0), serve.Handler)
    mac.daemon_threads = True
    mac.lan = False
    threading.Thread(target=mac.serve_forever, daemon=True).start()

    def get(path, method='GET', token=None):
        c = http.client.HTTPConnection('127.0.0.1', mac.server_address[1], timeout=120)
        c.request(method, '/p/%s/%s' % (S['pid'], path), b'{}' if method == 'POST' else None,
                  dict({'Content-Type': 'application/json'}, **({'X-Project-Token': token} if token else {})))
        r = c.getresponse()
        body = r.read()
        c.close()
        return r.status, json.loads(body or b'{}')
    try:
        status, served = get('requirements')
        assert status == 200 and served == json.loads(json.dumps(table())), (status, served)
        status, older = get('requirements?rev=%d' % S['first'])
        assert status == 200 and older['revision'] == S['first'] and row(older, 'stress')['status'] == 'stale', (status, older.get('revision'))
        status, _ = get('requirements', 'POST')
        assert status == 403, 'a write without the project token is refused before any route: %s' % status
        status, _ = get('requirements', 'POST', serve.project_http.scoped_token(serve.TOKEN, S['pid']))
        assert status == 405, 'with the project token, the route itself refuses a write: %s' % status
        status, _ = get('requirements?rev=999')
        assert status == 404
    finally:
        mac.shutdown()
        mac.server_close()
    with P.database() as db:
        seen = project_review.records(db, S['pid'], S['mid'])
        assert [r['id'] for r in seen['requirementTable']['requirements']] == ['stress', 'stress-kpa', 'cost'], seen.get('requirementTable')
        other = P.create(db, 'Plain shelf')
        P.entry(db, other, P.uid(), 'note', 'A shelf.')
        db.commit()
        assert 'requirementTable' not in project_review.records(db, other, None), 'a project without requirements: the reviewer reads as before'


@case('Q11 a requirement over every position takes one proof per position, up to the largest station grid; the worst position governs')
def q11():
    import project_positions

    def grid(*sizes):
        return project_positions.validate([dict(id='a%d' % i, label='Axis %d' % i, kind='slide', axis=[1, 0, 0], roots=['bar'], stations=list(range(n)),
                                                reference=0) for i, n in enumerate(sizes)], {'bar': dict(tip=1)})
    largest = len(project_positions.stations(grid(16, 16)))
    try:
        grid(13, 20)          # (260: the next grid above 256 that whole station counts can make)
        raise AssertionError('a revision now saves more than %d positions: let one requirement take a proof for each' % largest)
    except ValueError:
        pass
    assert largest == 256 and RQ.MAX_PROOFS >= largest, (largest, RQ.MAX_PROOFS)
    refs = []
    for i in range(9):          # (a 3 × 3 station grid, as a check run with poses='all' saves it: one result per position)
        title = 'Tip margin · position-%d' % i
        call('calculate', dict(revision=S['rev'], title=title, expression='m', outputUnit='N*m',
                               inputs=dict(m=dict(value=13 - i, unit='N*m', basis='Stability at this position'))))
        refs.append(newest('calculation', title))
    out = call('deliverables', dict(requirements=[dict(id='upright', text='Stays standing in every position', quantity='tip margin', unit='N*m', min=2,
                                                       source=dict(kind='standard', ref='https://www.iso.org/standards.html'))],
                                    proofs=[dict(requirement='upright', checks=[dict(ref=r) for r in refs])]))
    assert out['proofs'][0]['status'] == 'met', out
    upright = row(table(), 'upright')
    assert upright['status'] == 'met' and len(upright['proofs']) == 9 and close(upright['margin'], 3), 'the worst position governs: %s' % upright
    call('deliverables', dict(requirements=[dict(id='upright', remove=True)]))


GATE_TEXT = ('in numbers', 'Not proven', 'set its proofs', '"table"')
PROMPT_TEXT = ('requirements in numbers', 'REQUIREMENTS IN NUMBERS', 'deliverables requirements', 'deliverables proofs', '{"requirements"', '{"proofs"', '{"table"')


@case('Q12 dormant until the screen review: no instruction or tool text tells the agent to save requirements in numbers, and a project without them shows no new text')
def q12():
    with P.database() as db:
        pid = P.create(db, 'Plain bracket')
        P.entry(db, pid, P.uid(), 'note', 'A bracket that holds 5 kg on a wall.')
        db.commit()
        mid, _ = project_queue.enqueue(db, pid, 'Design it', 'fixture-requirements-04')
        db.commit()
        cad.commit(db, pid, dict(component='plate', message='Plate', base=0, definition=dict(name='Plate', features=block(40, 10, 6), tip=1)), 'Check')
        db.commit()
        assert RQ.present(db) and RQ.records(db, S['pid']) and not RQ.records(db, pid), 'the coupon keeps its requirements; this project has none'
        gate = D.check(db, pid, mid)
    # (what the chat reply under the agent's words and the turn card show: the open items' labels, details and fixes, and the summary)
    shown = [D.report(gate), gate['summary']] + [str(x.get(k) or '') for x in gate['items'] for k in ('label', 'detail', 'fix')] + [
        str(r) for x in gate['items'] for r in x.get('rows') or []]
    hits = sorted({t for t in GATE_TEXT for s in shown if t in s})
    assert not hits and not next(x for x in gate['items'] if x['key'] == 'requirements')['ok'], 'new text for a project without requirements: %s' % hits
    import project_review
    texts = [project_chat.METHOD, project_review.INSTRUCTIONS, project_review.records_tool(pid, mid, project_chat.ProjectTool, {}).description] + [
        t.description for t in project_chat.project_tools(pid, mid, 'codex')]
    hits = sorted({t[:60] for t in PROMPT_TEXT + tuple(text.strip(' ;') for _, text in RQ.HELD) for s in texts if t in s})
    assert not hits, 'the agent or its reviewer is told about requirements in numbers before the screen review: %s' % hits
    # (the held words, for after the review: only what a check of this builder can prove is saved as a number; a physical test such as
    # water stays a brief link with status open and the test it needs)
    method = next(text for where, text in RQ.HELD if 'safety factor' in where)
    tool = next(text for where, text in RQ.HELD if 'DELIVERABLES' in where)
    examples = method[method.index('(') + 1:method.index(')')]
    assert 'water' not in examples and 'cost' in examples, 'a deciding number is one a check can prove: %s' % examples
    for text in (method, tool):
        assert 'what a check of this builder can prove' in text and 'water or tug test stays a brief link with status open' in text, text


print('%d of 12 cases passed' % (12 - len(failed)) + (': failed ' + ', '.join(f.split(' ')[0] for f in failed) if failed else ''))
sys.exit(1 if failed else 0)
