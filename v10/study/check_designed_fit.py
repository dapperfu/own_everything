"""A declared snap or press fit is the fit, not a collision; any other overlap still fails (9 Dec).

The bike lock holder's printed seats squeeze the lock's bar by 0.1 mm on purpose; the guide reported that squeeze as an
obstruction, so its planner could not find the order (the saddle went on after the bolts that block its slide). A mate may
now declare interferenceMm: the assembly check accepts a seated overlap no thicker than it (mean depth 2 V / A of the
overlap solid), tells the builder to press it in, and the installed-fit check lists it apart. A thicker overlap, or one
with no declaration, is still an obstruction."""
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))


def run():
    import cad_history as cad
    import projects as store
    import project_assembly as guides
    import installed_fit
    store.initialize()
    with store.database() as db:
        pid = store.create(db, 'Press fit')

    def f(i, t, **args):
        return dict(id=i, type=t, args=args)

    def save(base, part, definition):
        with store.database() as db:
            return cad.commit(db, pid, dict(base=base, component=part, definition=definition, message='Fit ' + part), 'Test')

    block = dict(name='Seat block', features=[f('blank', 'block', width=40, depth=30, height=8), f('bore', 'hole', x=20, y=15, diameter=8)], tip=2)
    r1 = save(0, 'seat', block)

    def pin(diameter, squeeze=None):
        mate = dict(part='seat', axis=[0, 0, 1], travel=24, retention='fixed', primary=True)
        if squeeze:
            mate['interferenceMm'] = squeeze
        return dict(name='Pressed pin', features=[f('stock', 'cylinder', diameter=diameter, height=16)], tip=1,
                    placement=dict(parent='seat', origin=[20, 15, -3]), mates=[mate])

    def pin_op(rev):
        with store.database() as db:
            folder = Path(os.environ['BOARD_WORK_DATA']) / 'guides-test' / str(rev)
            guide = guides.generate(db, pid, rev, folder, False)
        return next(op for s in guide['sections'] for op in s['ops'] if 'pin' in op['ids'])

    undeclared = save(r1, 'pin', pin(8.2))
    assert pin_op(undeclared).get('obstruction') == 'seat', 'an undeclared 0.1 mm squeeze is an obstruction'
    declared = save(undeclared, 'pin', pin(8.2, .1))
    op = pin_op(declared)
    assert not op.get('obstruction') and not op.get('fitEvidence'), op
    assert op['designedInterference'][0]['receiver'] == 'seat' and abs(op['designedInterference'][0]['depthMm'] - .1) < .01, op
    assert 'Press it in until it seats: a designed 0.1 mm snap or press fit.' in op['text'], op['text']
    too_much = save(declared, 'pin', pin(9.0, .1))
    assert pin_op(too_much).get('obstruction') == 'seat', 'a 0.5 mm overlap is not the declared 0.1 mm fit'
    with store.database() as db:
        fit = installed_fit.measure(db, pid, declared)
        assert fit['status'] == 'clear' and fit['designedFits'][0]['parts'] == ['pin', 'seat'], fit
        assert installed_fit.measure(db, pid, too_much)['status'] == 'interference'
        try:
            cad.commit(db, pid, dict(base=too_much, component='pin', definition=pin(8.2, 3), message='Too much'), 'Test')
        except ValueError:
            pass
        else:
            raise AssertionError('accepted a 3 mm designed interference')
    print('designed fit: a declared snap or press fit is pressed in, not an obstruction; a thicker or undeclared overlap still is')


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA'] = tmp
        run()
