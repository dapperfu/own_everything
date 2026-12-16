"""Part roles (10 Dec 2026): made, bought or reference, saved on every component and read back; a reference object (the owner's
handlebar, their camera) is a ghost for fit and clearance: collision checks and the guide's insertion check still use it, and it is
never in the BOM, the print plan or its files, a drawing (STEP, DXF), a quote, an install step of the guide, or the cost."""
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))


def refused(call, words):
    try:
        call()
    except ValueError as exc:
        assert words in str(exc), (words, str(exc))
        return str(exc)
    raise AssertionError('accepted: expected an error saying ' + words)


def run(tmp):
    import approvals
    import bom_tasks
    import cad_history as cad
    import print_beds
    import project_assembly as guides
    import project_deliverables as D
    import project_drawing
    import project_rules as R
    import project_view
    import installed_fit
    import projects as store
    store.initialize()
    with store.database() as db:
        pid = store.create(db, 'Handlebar mount roles')

    def f(i, t, **args):
        return dict(id=i, type=t, args=args)

    def save(base, part, message='Save', **payload):
        with store.database() as db:
            return cad.commit(db, pid, dict(base=base, component=part, message=message, **payload), 'Test')

    printed = dict(material='PETG', process='FDM printing', print=dict(face='-Z', preset='Functional', reason='Clamp load along the layers'))
    camera_buy = dict(purchase=dict(manufacturer='Fujifilm', mpn='X100V', catalog='https://www.fujifilm-x.com/global/products/cameras/x100v/'),
                      material='Magnesium alloy body', process='Purchased complete')
    # 1 the role is saved and read back: given (phantom is a reference), the made default, bought from a purchase record
    r = save(0, 'bar', definition=dict(name='Road handlebar 31.8 mm', role='phantom', features=[f('tube', 'cylinder', diameter=31.8, height=120)], tip=1))
    # (the clamp's bore is 0.8 mm under the bar: a real interference the fit checks must still see on the reference)
    r = save(r, 'clamp', definition=dict(name='Bar clamp', features=[f('blank', 'block', width=50, depth=50, height=20), f('bore', 'hole', x=25, y=25, diameter=31.0)],
                                         tip=2, placement=dict(parent='bar', origin=[-25, -25, 50]), manufacturing=printed,
                                         mates=[dict(part='bar', axis=[0, 0, 1], travel=80, retention='fixed', primary=True)]))
    r = save(r, 'clamp2', definition=dict(instanceOf='clamp', name='Spare clamp', placement=dict(origin=[90, 0, 0])))
    r = save(r, 'screw', definition=dict(name='Screw ISO 4762 M5x16', features=[f('stock', 'cylinder', diameter=5, height=16)], tip=1,
                                         placement=dict(origin=[160, 0, 0]),
                                         manufacturing=dict(purchase=dict(manufacturer='Bossard', mpn='BN 610 M5x16', catalog='https://www.bossard.com/eshop/'))))
    with store.database() as db:
        _, doc = cad.rev(db, pid, r)
    roles = {k: p.get('role') for k, p in doc['parts'].items()}
    assert roles == dict(bar='reference', clamp='made', clamp2='made', screw='bought'), roles
    # 2 a reference is never made or bought; an unknown role is refused; an occurrence takes its master's role
    refused(lambda: save(r, 'desk', definition=dict(name='Desk top', role='reference', features=[f('top', 'block', width=80, depth=40, height=20)], tip=1,
                                                     placement=dict(origin=[0, 200, 0]), manufacturing=dict(process='Laser cutting'))), 'reference object')
    refused(lambda: save(r, 'desk', definition=dict(name='Desk top', role='ghost', features=[f('top', 'block', width=80, depth=40, height=20)], tip=1)), 'role: made')
    refused(lambda: save(r, 'clamp2', edit=dict(kind='role', role='reference')), 'Edit that master')
    # 3 edit kind role: the camera was saved as a bought part; as a reference its maker and source move to provenance
    r = save(r, 'camera', definition=dict(name='Camera', features=[f('body', 'block', width=128, depth=33, height=75)], tip=1,
                                          placement=dict(origin=[-64, 40, 90]), manufacturing=camera_buy))
    with store.database() as db:
        assert cad.rev(db, pid, r)[1]['parts']['camera']['role'] == 'bought'
    r = save(r, 'camera', message='The owner has this camera', edit=dict(kind='role', role='reference'))
    refused(lambda: save(r, 'camera', edit=dict(kind='role', role='reference')), 'unchanged')
    with store.database() as db:
        rid, doc = cad.rev(db, pid, r)
    camera = doc['parts']['camera']
    assert camera['role'] == 'reference' and not set(R.MAKING) & set(camera['manufacturing']), camera
    assert any('Fujifilm X100V' in line and 'fujifilm-x.com' in line for line in camera['manufacturing']['provenance']), camera
    assert R.role(dict(name='Owner’s slim vial')) == 'reference' and R.role(dict(name='Owned camera • ear')) == 'reference'
    assert R.role(dict(name='SKF 6204', manufacturing=dict(process='Purchased - owner already has 4 pcs', purchase=dict(mpn='6204')))) == 'bought'
    assert R.role(dict(name="Owner's bar", role='made')) == 'made', 'the field is the single source; the hints only fill a missing one'
    print('roles saved and read back:', {k: p['role'] for k, p in doc['parts'].items()})

    references = {'bar', 'camera'}
    with store.database() as db:
        # 4 the BOM, its lines and the cost
        bom = bom_tasks.get(db, pid, rid, 'mine')
        listed = {c['id'] for c in bom['components']}
        assert listed == {'clamp', 'clamp2', 'screw'}, listed
        assert not any(row['part'].startswith(('Road handlebar', 'Camera')) for row in bom['items']), [row['part'] for row in bom['items']]
        assert set(D.masters(doc)) == {'clamp', 'screw'}
        refused(lambda: D.clean_bom(db, pid, doc, dict(component='bar', link='https://shop.example.es/bar', region='ES')), 'reference object')
        # 5 the print plan and its bed files, the drawings (with their STEP and DXF), the quotes
        _, items = print_beds.catalog(db, pid, rid, 'mine')
        assert not references & set(items) and 'clamp' in items, sorted(items)
        refused(lambda: project_drawing.drawing(db, pid, rid, 'bar'), 'reference object')
    refused(lambda: approvals.component_file(pid, rid, 'camera', 'step', tmp), 'reference object')
    step = Path(tmp) / 'clamp.step'
    step.write_text('ISO-10303-21;')
    refused(lambda: approvals.create(dict(kind='quote_upload', project=pid, service='mock', files=[str(step)], parts=['bar', 'clamp'], revision=str(rid),
                                          why='price the clamp')), 'never quoted')
    # 6 the guide: never installed, always in view as context; the insertion check sees the clamp's interference on the bar
    with store.database() as db:
        guide = guides.generate(db, pid, rid, Path(tmp) / 'guide', False)
    ops = [op for section in guide['sections'] for op in section['ops']]
    assert not any(references & set(op['ids']) for op in ops), [op['ids'] for op in ops]
    clamp_op = next(op for op in ops if 'clamp' in op['ids'])
    assert 'bar' in clamp_op['visible'] and clamp_op.get('obstruction') == 'bar', clamp_op
    assert {p['id'] for p in guide['unassignedParts']} == {'clamp2', 'screw'}, guide['unassignedParts']
    assert not R.reference_misuse(doc, ops), R.reference_misuse(doc, ops)
    with store.database() as db:
        fit = installed_fit.measure(db, pid, rid)
        assert any(sorted(o['parts']) == ['bar', 'clamp'] for o in fit['overlaps']), fit['overlaps']
        # 7 the page data: a ghost, labelled, with no drawing
        page = project_view.document(db, pid, rid, 'riding')['data']['parts']['parts']
    records = {p['id']: p for p in page}
    for key in references:
        assert records[key]['role'] == 'reference' and not records[key]['drawingAvailable'] and records[key]['group'] == 'Reference objects', records[key]
    assert records['clamp']['role'] == 'made' and records['clamp']['drawingAvailable'] and records['screw']['role'] == 'bought'
    print('a reference object: not in the BOM (%s), the print plan, a drawing, a quote or an install step; a ghost in the page data; '
          'its interference with the clamp still found' % ', '.join(sorted(listed)))


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA'] = tmp
        os.environ.setdefault('BOARD_WORK_EVENTS', os.path.join(tmp, 'events.jsonl'))
        run(tmp)
