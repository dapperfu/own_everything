"""board_joints.py — the folding board's joints, named positions, motions, springs and floor (the joint model of v10/work/joint_model.py),
read from its checked kinematics: v10/model/kin8.py after set_lock and set_latch, as build8.py sets them. Also the fold sequence's states,
which build8.py bakes into the page's frames, so both use one list.

The rows a person can move reach only poses the clash check already ran (kin8.motions(): collide8.py and gaps8.py run every one of its
states), as v10/study/check_board_joints.py proves. Needs keep them in the checked order:
  the latch moves only with the wheel in the middle or fully out, the hinge locked, the board open and the steering straight;
  the wheel moves only with the latch held fully up (it rests on the head's slope as soon as it is let go: its rest table);
  the hinge lock turns only with the wheel out and the latch let go; the fold only with the hinge unlocked; the lean only when folded;
  the steering only when riding (the wheel in the middle, the latch down, the hinge locked).
The wheel's row stops at its middle position: only the fold-and-open motion pushes it against its left stop, to show the latch drop in.
Followers have no row: the struts turn with the hinge lock, the yoke and its two springs follow the steering, the front wheel spins with
the rear one, and both halves swing about the hinge by half the fold angle (the board hangs from the grip)."""
import json
import math
import os
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.join(HERE, '..')
STEER_STEP = 0.5          # (degrees between the points of the yoke's table: a sine read linearly, at most 0.0001 mm off)


def kinematics():
    """kin8, set up as build8.py sets it (the hinge lock's struts, the latch's travel and lift table), and the lean onto the feet that the
    stand check found (new tyres)"""
    for p in (os.path.join(ROOT, 'model'), os.path.join(ROOT, 'study')):
        if p not in sys.path: sys.path.insert(0, p)
    import kin8, cad8_mid as MID, cad8_latch as LATCH
    kin8.set_lock(MID.LOCK_A, MID.LK['rel'], MID.LOCK_TWIST); kin8.set_latch(LATCH.LT['travel'], LATCH.LT['moves'])
    stand = json.load(open(os.path.join(ROOT, 'out', 'folded_stand8.json')))
    return kin8, float(stand['feet new tyres']['lean_deg'])


def steps(kin8):
    """[(step name, kin8 states, tilts or None)]: the page's fold sequence, one frame per state (tilt: the share of the lean onto the feet)"""
    lin = np.linspace; out_ = dict(wheel=1); home = kin8.LATCH['home'] / kin8.SHIFT
    return [('RIDE', [{}], None),
            ('PULL THE LATCH UP', [dict(latch=float(k)) for k in lin(0, 1, 8)], None),
            ('THE WHEEL MOVES OUT', [dict(latch=1, wheel=float(k)) for k in lin(0, 1, 30)], None),
            ('LET GO: IT HOLDS', [dict(latch=float(k), **out_) for k in lin(1, kin8.lift(1.0), 6)], None),
            ('TWIST THE GRIP', [dict(hlock=float(k), **out_) for k in lin(0, 1, 8)], None),
            ('FOLD', [dict(hlock=1, fold=float(f), **out_) for f in lin(0, 180, 73)], None),
            ('LEAN IT BACK ON ITS FEET', [dict(hlock=1, fold=180, **out_)] * 16, list(lin(0, 1, 16))),
            ('UPRIGHT AGAIN', [dict(hlock=1, fold=180, **out_)] * 12, list(lin(1, 0, 12))),
            ('OPEN', [dict(hlock=1, fold=float(f), **out_) for f in lin(180, 0, 73)], None),
            ('TWIST BACK: LOCKED', [dict(hlock=float(k), **out_) for k in lin(1, 0, 8)], None),
            ('PUSH THE WHEEL HOME: IT CLICKS', [dict(wheel=float(k)) for k in lin(1, 0.004, 40)] +
             [dict(latch=float(k), wheel=home) for k in lin(kin8.lift(0.004), 0, 5)] + [{}], None)]


def values(kin8, state, tilt=0.0, lean=0.0):
    """the rows' values (only those away from home) for a kin8 state: a latch kin8 leaves out rests where the parts under it hold it, so
    it is let go (0); tilt is the share of the lean as the page keeps it (4 decimals), so the joints give the page's own frames"""
    v = dict(latch=kin8.LATCH['travel'] * state['latch'] if state.get('latch') is not None else 0.0, wheel_aside=float(kin8.SHIFT) * state.get('wheel', 0.0),
             hinge_lock=float(kin8.LOCK['twist']) * state.get('hlock', 0.0), fold=float(state.get('fold', 0.0)), lean=lean * round(float(tilt), 4),
             steer=float(state.get('steer', 0.0)))
    return {k: float(x) for k, x in v.items() if x}


def _keys(states, model_rows, dt=0.05):
    """motion keys, one per state every dt seconds, without the keys that lie on a straight line between their neighbours"""
    full = [{k: s.get(k, 0.0) for k in model_rows} for s in states]
    def between(a, b, c, ta, tb, tc):
        f = (tb - ta) / (tc - ta)
        return all(abs(a[k] + f * (c[k] - a[k]) - b[k]) <= 1e-9 for k in model_rows)
    kept = [0]
    for i in range(1, len(states) - 1):
        a = kept[-1]
        if not between(full[a], full[i], full[i + 1], a * dt, i * dt, (i + 1) * dt): kept.append(i)
    kept.append(len(states) - 1)
    return [dict(t=round(i * dt, 2), joints=states[i]) for i in kept]


def build(kin8, lean):
    """{joints, positions, motions, springs, base}: the board as a joint model (the page's window.BOARD.kin carries these beside its frames)"""
    f = lambda v: [float(x) for x in v]
    XH, Y0, W = float(kin8.XH), float(kin8.Y0), float(kin8.W)
    H, A, G0, U, N = [XH, Y0, 0.0], f(kin8.LOCK['A']), f(kin8.G0), f(kin8.U), f(kin8.N)
    S, T, TW, REL, RP, DM = float(kin8.SHIFT), float(kin8.LATCH['travel']), float(kin8.LOCK['twist']), float(kin8.LOCK['rel']), float(kin8.RP), float(kin8.DES['DELTA_MAX'])
    lift = [[S * float(w), float(y)] for w, y in kin8.LATCH['table']]          # (the latch's floor, mm, at the wheel's travel, mm)
    need = lambda joint, at, hint: dict(joint=joint, at=at, hint=hint)
    ride = [need('fold', 0, 'Ride'), need('hinge_lock', 0, 'Ride'), need('wheel_aside', 0, 'Ride'), need('latch', 0, 'Ride')]
    angles = [round(-DM + STEER_STEP * i, 6) for i in range(int(round(2 * DM / STEER_STEP)) + 1)]
    joints = [
        dict(id='latch', name='Latch', type='prismatic', parent='front', child='latch', axis=N, limits=[0.0, T], home=0.0,
             rests=dict(joint='wheel_aside', table=lift),
             needs=[need('fold', 0, 'Unfold'), need('hinge_lock', 0, 'Lock'), need('steer', 0, 'Straighten'), need('wheel_aside', [0, S], 'Shift')]),
        dict(id='wheel_aside', name='Front wheel shift', type='prismatic', parent='front', child='car', axis=[0.0, 0.0, 1.0],
             limits=[float(kin8.LATCH['home']), S], reach=[0.0, S], home=0.0,
             needs=[need('fold', 0, 'Unfold'), need('hinge_lock', 0, 'Lock'), need('steer', 0, 'Straighten'), need('latch', T, 'Latch')]),
        dict(id='hinge_lock', name='Hinge lock', type='revolute', parent='rear', child='grip', origin=H, axis=[0.0, 0.0, 1.0], limits=[0.0, TW], home=0.0,
             needs=[need('fold', 0, 'Unfold'), need('wheel_aside', S, 'Shift'), need('latch', 0, 'Release')]),
        dict(id='fold', name='Fold', type='revolute', parent='rear', child='front', origin=H, axis=[0.0, 0.0, -1.0], limits=[0.0, 180.0], home=0.0,
             needs=[need('wheel_aside', S, 'Shift'), need('latch', 0, 'Release'), need('hinge_lock', TW, 'Unlock'), need('lean', 0, 'Upright')]),
        dict(id='lean', name='Lean on its feet', type='revolute', parent='board', child='rear', origin=[0.0, Y0, 0.0], axis=[0.0, 0.0, 1.0],
             limits=[0.0, float(lean)], home=0.0, needs=[need('fold', 180, 'Fold')]),
        dict(id='steer', name='Steering', type='revolute', parent='car', child='steer', origin=G0, axis=[-u for u in U], limits=[-DM, DM], home=0.0, needs=ride),
        dict(id='rear_wheel', name='Wheel spin', type='continuous', parent='rear', child='rwheel', origin=[0.0, Y0, 0.0], axis=[0.0, 0.0, -1.0], home=0.0),
        dict(id='strut_left', type='revolute', parent='rear', child='hookl', origin=A, axis=[0.0, 0.0, -1.0], limits=[0.0, REL], home=0.0,
             follows=dict(joint='hinge_lock', ratio=REL / TW)),
        dict(id='strut_right', type='revolute', parent='rear', child='hookr', origin=A, axis=[0.0, 0.0, -1.0], limits=[0.0, REL], home=0.0,
             follows=dict(joint='hinge_lock', ratio=REL / TW)),
        dict(id='yoke', type='prismatic', parent='car', child='yoke', axis=[0.0, 0.0, 1.0], limits=[-RP, RP], home=0.0,
             follows=dict(joint='steer', table=[[a, -RP * math.sin(math.radians(a))] for a in angles])),
        dict(id='spring_left', type='prismatic', parent='car', child='espr_l', axis=[0.0, 0.0, 1.0], limits=[0.0, RP], home=0.0,
             follows=dict(joint='yoke', table=[[-RP, 0.0], [0.0, 0.0], [RP, RP]])),
        dict(id='spring_right', type='prismatic', parent='car', child='espr_r', axis=[0.0, 0.0, 1.0], limits=[-RP, 0.0], home=0.0,
             follows=dict(joint='yoke', table=[[-RP, -RP], [0.0, 0.0], [RP, 0.0]])),
        dict(id='front_wheel', type='continuous', parent='steer', child='fwheel', origin=[W, Y0, 0.0], axis=[0.0, 0.0, -1.0], home=0.0,
             follows=dict(joint='rear_wheel', ratio=1.0)),
        dict(id='hang', type='revolute', parent='floor', child='board', origin=H, axis=[0.0, 0.0, 1.0], limits=[0.0, 90.0], home=0.0,
             follows=dict(joint='fold', ratio=0.5))]
    springs = []
    for side, k in (('l', 'lspr_l'), ('r', 'lspr_r')):          # (the latch's two springs, from their posts on the front deck to the latch)
        if side in kin8.LATCH['springs']:
            post, hook = (f(q) for q in kin8.LATCH['springs'][side])
            springs.append(dict(link=k, **{'from': dict(link='front', point=post), 'to': dict(link='latch', point=hook)}))
        else: joints.append(dict(id='spring_' + side + '_fixed', type='fixed', parent='front', child=k))
    zc, za = (float(z) for z in kin8.LATCH['band'])          # (the push-out spring's band, from its coil on the front to the steering head)
    springs.append(dict(link='ribbon', **{'from': dict(link='front', point=[0.0, 0.0, zc]), 'to': dict(link='car', point=[0.0, 0.0, za])}))
    rows = [j['id'] for j in joints if not j.get('follows') and j['type'] != 'fixed']
    out_ = dict(wheel_aside=S); unlocked = dict(out_, hinge_lock=TW); folded = dict(unlocked, fold=180.0)
    positions = [dict(id='riding', name='Riding', joints={}), dict(id='wheel_out', name='Wheel out', joints=out_),
                 dict(id='unlocked', name='Unlocked', joints=unlocked), dict(id='folded', name='Folded', joints=folded),
                 dict(id='on_its_feet', name='On its feet', joints=dict(folded, lean=float(lean)))]
    states = [values(kin8, s, (tilts or [0.0] * len(sts))[i], lean) for _, sts, tilts in steps(kin8) for i, s in enumerate(sts)]
    motions = [dict(id='fold_and_open', name='Fold and open', keys=_keys(states, rows)),
               dict(id='steer_lock_to_lock', name='Steer lock to lock', keys=[dict(t=0, joints={}), dict(t=1, joints=dict(steer=DM)),
                                                                            dict(t=3, joints=dict(steer=-DM)), dict(t=4, joints={})])]
    base = dict(floor=True, up=[0.0, 1.0, 0.0], round=[dict(link='rwheel', centre=[0.0, Y0, 0.0], radius=Y0), dict(link='fwheel', centre=[W, Y0, 0.0], radius=Y0)],
                skip=['small', 'wiring'])
    return dict(joints=joints, positions=positions, motions=motions, springs=springs, base=base)
