"""Batch CAD edits (9 Dec 2026): one design step saves ONE revision covering every component it changes, with the same validation and
kernel rebuild as single edits; a failing change rolls the whole step back and is named; a stale base is rebased when the revisions
since then touched none of the step's components, and refused with the components and revisions when they did. Run with the CAD
interpreter and BOARD_WORK_DATA in a scratch folder (check_builder does)."""
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))
os.environ.setdefault('BOARD_WORK_DATA', tempfile.mkdtemp(prefix='design-step-'))
import cad_batch  # noqa: E402
import cad_history as cad  # noqa: E402
import projects as P  # noqa: E402

P.initialize()
ACTOR = 'Claude project console'


def block(name, w, d, h, **extra):
    return dict(name=name, features=[dict(id='blank', type='block', args=dict(width=w, depth=d, height=h))], tip=1, **extra)


def post(name, origin):
    return dict(name=name, features=[dict(id='stock', type='cylinder', args=dict(diameter=6, height=20))], tip=1,
                placement=dict(parent='plate', origin=origin))


STEP = [dict(component='plate', definition=block('Base plate', 40, 20, 3, manufacturing=dict(material='5052-H32', process='Laser cutting'))),
        dict(component='post', definition=post('Post', [10, 10, 3])),
        dict(component='post2', definition=dict(instanceOf='post', name='Second post', placement=dict(parent='plate', origin=[30, 10, 3]))),
        dict(component='bracket', definition=block('Bracket', 10, 10, 10))]


def revisions(db, pid):
    return [r['id'] for r in db.execute('SELECT id FROM cad_revision WHERE project=? ORDER BY id', (pid,))]


with P.database() as db:
    pid = P.create(db, 'Design step fixture')
    twin = P.create(db, 'Sequential twin')
    db.commit()
    # one step, four components (an occurrence of a master among them): one revision
    out = cad_batch.commit_batch(db, pid, dict(base=0, message='Lay out the base, posts and bracket', changes=STEP), ACTOR)
    db.commit()
    assert revisions(db, pid) == [out['revision']] and out['steps'] == 4, (revisions(db, pid), out)
    assert set(out['components']) == {'plate', 'post', 'post2', 'bracket'}, out
    row = db.execute('SELECT parent,message,changed,actor FROM cad_revision WHERE id=?', (out['revision'],)).fetchone()
    assert row['parent'] is None and row['message'] == 'Lay out the base, posts and bracket' and row['actor'] == ACTOR
    rid, doc = cad.rev(db, pid)
    assert all(doc['parts'][k].get('mesh') for k in ('plate', 'post', 'post2', 'bracket')), 'every solid rebuilt by the kernel'
    # the same changes one by one give the same model: the step is only a fold of the history
    base = 0
    for change in STEP:
        base = cad.commit(db, twin, dict(change, base=base, message='one by one'), ACTOR)
    db.commit()
    _, seq = cad.rev(db, twin)
    for k in doc['parts']:
        assert doc['parts'][k]['mesh'] == seq['parts'][k]['mesh'] and doc['parts'][k]['features'] == seq['parts'][k]['features'], k
    assert len(revisions(db, twin)) == 4

    # all or nothing: the third change is invalid -> nothing is saved and the change is named
    head = rid
    bad = [dict(component='plate', definition=block('Base plate', 50, 20, 3)), dict(component='post', definition=post('Post', [12, 10, 3])),
           dict(component='post3', definition=dict(name='Broken', features=[dict(id='x', type='sphere', args=dict(d=3))], tip=1))]
    try:
        cad_batch.commit_batch(db, pid, dict(base=head, message='Widen', changes=bad), ACTOR)
        raise AssertionError('an invalid change must fail the step')
    except ValueError as exc:
        assert str(exc).startswith('change 3 (post3)'), exc
        db.rollback()
    assert revisions(db, pid) == [head] and cad.rev(db, pid)[1]['parts']['plate']['features'][0]['args']['width'] == 40, 'rolled back'
    for wrong, text in ((dict(base=head, message='x', changes=[]), '1 to'), (dict(base=head, message='x', changes=[dict(component='plate', base=1)]), 'without base'),
                        (dict(base=head, message='x', changes=[dict(restore=1)]), 'without base')):
        try:
            cad_batch.commit_batch(db, pid, wrong, ACTOR)
            raise AssertionError(text)
        except ValueError as exc:
            assert text in str(exc), exc
            db.rollback()

    # a stale base, disjoint: another change saved meanwhile touched only the bracket -> the step is rebased onto the head
    other = cad.commit(db, pid, dict(base=head, component='bracket', message='Taller bracket', definition=block('Bracket', 10, 10, 14)), ACTOR)
    db.commit()
    moved = cad_batch.commit_batch(db, pid, dict(base=head, message='Move the posts', changes=[
        dict(component='post', definition=post('Post', [8, 10, 3]))]), ACTOR)
    db.commit()
    assert moved['rebased'] == dict(base=head, onto=other, revisions=[other]), moved
    _, now = cad.rev(db, pid)
    assert now['parts']['bracket']['features'][0]['args']['height'] == 14 and now['parts']['post']['placement']['origin'] == [8, 10, 3], 'both changes kept'
    # a stale base, overlapping: the post changed since the base -> refused, naming the component and the revision
    try:
        cad_batch.commit_batch(db, pid, dict(base=other, message='Move the post again', changes=[dict(component='post', definition=post('Post', [9, 10, 3]))]), ACTOR)
        raise AssertionError('a conflicting step must be refused')
    except P.Conflict as exc:
        assert 'post' in str(exc) and ('r%d' % moved['revision']) in str(exc) and 'resend' in str(exc), exc
        db.rollback()
    # removal and a new component in one step; the next revision ids stay contiguous (the folded steps leave no gap)
    last = cad_batch.commit_batch(db, pid, dict(base=moved['revision'], message='Replace the bracket with a tab', changes=[
        dict(removeComponents=['bracket']), dict(component='tab', definition=block('Tab', 6, 4, 2))]), ACTOR)
    db.commit()
    ids = revisions(db, pid)
    assert ids[-1] == last['revision'] and ids[-1] == ids[-2] + 1 and set(last['components']) >= {'bracket', 'tab'}, (ids, last)
    _, final = cad.rev(db, pid)
    assert 'bracket' not in final['parts'] and 'tab' in final['parts']
    assert json.loads(db.execute('SELECT changed FROM cad_revision WHERE id=?', (last['revision'],)).fetchone()[0]) == last['components']
print('design step: one revision for a 4-component step (equal to the sequential history), all or nothing, rebase when disjoint, conflict when not')
