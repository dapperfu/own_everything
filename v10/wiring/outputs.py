"""outputs.py - the cut list and the assembly steps, from the placed parts and the routed wires."""
import csv
import io
import math
import numpy as np
from .spec import axis_of, evec
from . import geometry as G


def cut_list(design, routes):
    r = design.rules
    rows = []
    for w in design.wires:
        rt = routes[w.id]
        L = rt.length if rt.status == 'routed' else float('nan')
        a = design.comps[w.a[0]]; b = design.comps[w.b[0]]
        lead = a.pins[w.a[1]].lead or b.pins[w.b[1]].lead
        if lead:                                                   # a factory lead: not cut, its length is the part's
            cut = float(lead.get('length_mm', L))
        elif math.isnan(L):
            cut = float('nan')
        else:          # (10 Dec) a wire's designed slack (a part that flies on its leads) is cut on top of its route
            cut = math.ceil(((L + w.slack) * r['cut_factor'] + r['cut_allowance_mm']) / r['round_to_mm']) * r['round_to_mm']
        rows.append(dict(id=w.id, label=w.label, name=w.name, frm='%s.%s' % w.a, to='%s.%s' % w.b, frm_name='%s %s' % (a.label, a.pins[w.a[1]].label),
                         **({'slack_mm': w.slack} if w.slack else {}),
                         to_name='%s %s' % (b.label, b.pins[w.b[1]].label), gauge=w.gauge, color=w.color, od_mm=w.od, route_mm=None if math.isnan(L) else round(L, 1),
                         cut_mm=None if math.isnan(cut) else round(cut, 0), bends=0 if rt.radii is None else len(rt.radii),
                         min_bend_mm=None if rt.radii is None or not len(rt.radii) else round(float(np.min(rt.radii)), 1), status=rt.status,
                         factory_lead=bool(lead), net=w.net, current_A=w.current, spec=w.spec, cond_mm=round(w.cond, 2),
                         tag='%s %s>%s %s' % (w.label, a.label.upper(), b.label.upper(), w.gauge)))
    # (10 Dec) a conductor that does not stop at the in-line item between two wires (a fuse in the + only: the - runs on past it) is cut as ONE piece: both wires' routes and slack,
    #   the item's length, one allowance for its two ends. Both rows carry it ('through_mm') and say so in their spec, so the cut list and the steps cut the same length
    byid = {q['id']: q for q in rows}
    for w in design.wires:
        t = w.through
        if not t or t.get('next') not in byid: continue
        r1, r2 = byid[w.id], byid[t['next']]
        if r1['route_mm'] is None or r2['route_mm'] is None: continue
        w2 = next(x for x in design.wires if x.id == t['next'])
        L = r1['route_mm'] + w.slack + float(t.get('item_mm', 0.0)) + r2['route_mm'] + w2.slack
        cut = math.ceil((L * r['cut_factor'] + r['cut_allowance_mm']) / r['round_to_mm']) * r['round_to_mm']
        txt = '%s: ONE piece of %d mm from here past %s through %s to its end' % (t.get('what', 'one conductor'), cut, t.get('item', 'the item'), t['next'])
        for q in (r1, r2):
            q['through_mm'] = round(cut, 0); q['spec'] = (q['spec'] + '; ' if q['spec'] else '') + txt.replace('from here', 'from %s' % w.id)
    return rows


def cut_csv(rows):
    f = io.StringIO()
    cols = ['id', 'tag', 'frm_name', 'to_name', 'gauge', 'color', 'od_mm', 'route_mm', 'cut_mm', 'bends', 'min_bend_mm', 'factory_lead', 'status', 'slack_mm', 'through_mm', 'spec']          # (10 Dec: a wire's slack and its spec, e.g. W12's splice)
    wr = csv.DictWriter(f, fieldnames=cols, extrasaction='ignore', lineterminator='\n')
    wr.writeheader()
    for r in rows:
        wr.writerow(r)
    return f.getvalue()


def _depth(design, pt):
    """how deep a point lies seen through the opening the box is built from (bigger = farther in: goes in first)"""
    od = design.assembly.get('open_dir')
    if not od:
        return 0.0
    k, s = axis_of(od)
    return -s * float(pt[k])


def steps(design, poses, routes, carrier=None):
    """an assembly order: parts from the deepest (farthest from the opening) out, then every wire after the wires it lies on.
    Each step is data for an assembly guide: what, where, the parts to show, the wire's ends and length, the carrier clips it goes in."""
    out = []
    comps = sorted(poses, key=lambda c: (design.comps[c].fixed is None, -_depth(design, 0.5 * sum(poses[c].box(*design.comps[c].local_box()))), c))
    n = 0
    for cid in comps:
        c = design.comps[cid]
        lo, hi = poses[cid].box(*c.local_box())
        n += 1
        out.append(dict(n=n, kind='place', part=cid, name=c.name, on=poses[cid].surface, box=[lo.round(2).tolist(), hi.round(2).tolist()],
                        how=c.d.get('fix', ''), show=[cid], note='fixed by the design' if c.fixed is not None else 'placed by the solver'))
    # wires: a precedence graph - a wire that lies deeper where two wires cross (seen from the opening) goes first
    ids = [w.id for w in design.wires if routes[w.id].status == 'routed']
    od = design.assembly.get('open_dir')
    prec = {k: set() for k in ids}
    if od:
        k_, s_ = axis_of(od)
        uv = [a for a in range(3) if a != k_]
        for i, a in enumerate(ids):
            A = routes[a]
            for b in ids[i + 1:]:
                B = routes[b]
                from scipy.spatial import cKDTree
                ta = cKDTree(A.samples[:, uv]); pairs = ta.query_ball_point(B.samples[:, uv], A.wire.r + B.wire.r + 0.5)
                da, db = [], []
                for jb, lst in enumerate(pairs):
                    for ja in lst:
                        da.append(-s_ * A.samples[ja, k_]); db.append(-s_ * B.samples[jb, k_])
                if not da:
                    continue
                if np.mean(da) > np.mean(db) + 0.5:
                    prec[b].add(a)                                   # a lies deeper: a first
                elif np.mean(db) > np.mean(da) + 0.5:
                    prec[a].add(b)
    done = []; left = set(ids)
    depth = {k: float(np.mean([_depth(design, p) for p in routes[k].samples])) for k in ids}
    while left:
        ready = sorted([k for k in left if not (prec[k] & left)], key=lambda k: (-depth[k], k))
        if not ready:                                                  # a cycle: the deepest first
            ready = sorted(left, key=lambda k: (-depth[k], k))[:1]
        k = ready[0]; done.append(k); left.discard(k)
    clips = (carrier or {}).get('clips', {})
    wmap = {w.id: w for w in design.wires}
    for k in done:
        w = wmap[k]; rt = routes[k]
        n += 1
        out.append(dict(n=n, kind='wire', wire=k, label=w.label, name=w.name, frm='%s.%s' % w.a, to='%s.%s' % w.b, gauge=w.gauge, color=w.color,
                        length_mm=round(rt.length, 1), clips=clips.get(k, []), lies_on=sorted(prec[k]), show=[w.a[0], w.b[0]], wires_shown=[k],
                        terminations=[design.comps[w.a[0]].pins[w.a[1]].kind, design.comps[w.b[0]].pins[w.b[1]].kind]))
    return out
