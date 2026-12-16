"""Regression test of the wiring package on a design that is not the board: the bench box, then the same box with its
supply swapped for a bigger one with its terminals elsewhere. Passes when both solve with no overlaps, no failed wire and
no bend under its minimum, when the same input gives the same result twice, and when the swap moves the parts, the
routes and the schematic.        python wiring/examples/bench_box/test_bench_box.py   (from v10/)"""
import json
import os
import sys
import tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', '..', '..'))
sys.path.insert(0, HERE)
import make                                          # noqa: E402
from wiring.solve import solve                       # noqa: E402


def run(v, out):
    return solve(make.design(v), out, log=lambda *a: None)


def strip(p):
    d = json.load(open(os.path.join(p, 'result.json')))
    d.pop('seconds', None)
    return d


def main():
    bad = []
    with tempfile.TemporaryDirectory() as t:
        a1, a2, b = os.path.join(t, 'a1'), os.path.join(t, 'a2'), os.path.join(t, 'b')
        ra = run('a', a1); run('a', a2); rb = run('b', b)
        for nm, r in (('A', ra), ('B', rb)):
            if not r.ok:
                bad.append('%s: not solved: %s %s' % (nm, r.audit, (r.place_report or {}).get('failed')))
        if strip(a1) != strip(a2):
            bad.append('the same input gave two different results')
        for f in ('schematic.svg', 'cut_list.csv', 'cables.stl'):
            if open(os.path.join(a1, f), 'rb').read() != open(os.path.join(a2, f), 'rb').read():
                bad.append('%s differs between two runs of the same input' % f)
        if ra.ok and rb.ok:
            pa, pb = ra.poses['psu'], rb.poses['psu']
            moved = [c for c in ra.poses if c in rb.poses and (ra.poses[c].surface != rb.poses[c].surface or abs(ra.poses[c].t - rb.poses[c].t).max() > 0.5)]
            changed = [w for w in ra.routes if ra.routes[w].status == 'routed' and rb.routes[w].status == 'routed' and
                       (len(ra.routes[w].pts) != len(rb.routes[w].pts) or abs(ra.routes[w].pts - rb.routes[w].pts).max() > 0.5 if len(ra.routes[w].pts) == len(rb.routes[w].pts) else True)]
            sa, sb = open(os.path.join(a1, 'schematic.svg')).read(), open(os.path.join(b, 'schematic.svg')).read()
            print('swap: the supply went from %s at %s to %s at %s; parts moved: %s; wires rerouted: %d of %d; schematic changed: %s' % (
                pa.surface, pa.t.round(1).tolist(), pb.surface, pb.t.round(1).tolist(), ', '.join(moved), len(changed), len(ra.routes), sa != sb))
            if not moved or 'psu' not in moved:
                bad.append('the swap did not move the supply')
            if not changed:
                bad.append('the swap changed no route')
            if sa == sb:
                bad.append('the swap did not change the schematic')
    for q in bad:
        print('FAIL: ' + q)
    print('WIRING EXAMPLE: %s' % ('pass' if not bad else '%d problems' % len(bad)))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
