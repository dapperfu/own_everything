"""The regression example (not a board): a small mains-to-USB bench box. Sizes are illustrative, not an order list.

    python examples/bench_box/make.py            writes design_a.json (compact supply) and design_b.json (the swap: a bigger
                                                 supply with its terminals on its long side)"""
import json
import os

HERE = os.path.dirname(os.path.abspath(__file__))
L, H, D, T = 160.0, 60.0, 100.0, 2.0          # inside length (x), height (y), depth (z); wall thickness


def walls():
    return [dict(id='floor', box=[[-T, -T, -T], [L + T, 0, D + T]]), dict(id='lid', box=[[-T, H, -T], [L + T, H + T, D + T]]),
            dict(id='left', box=[[-T, 0, -T], [0, H, D + T]]), dict(id='right', box=[[L, 0, -T], [L + T, H, D + T]]),
            dict(id='front', box=[[0, 0, -T], [L, H, 0]]), dict(id='back', box=[[0, 0, D], [L, H, D + T]]),
            dict(id='boss', box=[[76, 0, 46], [84, 12, 54]], clearance='hard')]


def supply(variant):
    if variant == 'a':                       # compact supply: input pins on one end, output pins on the other
        return dict(name='AC-DC supply 12 V 15 W (compact, illustrative)', label='PSU', size=[52, 27, 24], heat=dict(W=2.5, max_C=70, R_case_KW=2.0),
                    mount=dict(surfaces=['floor', 'back'], pad_mm=0.0), role='convert',
                    pins={'L': dict(at=[0, 8, 12], dir=[-1, 0, 0], label='AC L'), 'N': dict(at=[0, 19, 12], dir=[-1, 0, 0], label='AC N'),
                          'V+': dict(at=[52, 8, 12], dir=[1, 0, 0], label='+12 V'), 'V-': dict(at=[52, 19, 12], dir=[1, 0, 0], label='0 V')})
    return dict(name='AC-DC supply 12 V 25 W (bigger, terminals on its long side, illustrative)', label='PSU', size=[85, 50, 30],
                heat=dict(W=4.0, max_C=70, R_case_KW=1.5), mount=dict(surfaces=['floor', 'back'], pad_mm=0.0), role='convert',
                pins={'L': dict(at=[10, 0, 15], dir=[0, -1, 0], label='AC L'), 'N': dict(at=[22, 0, 15], dir=[0, -1, 0], label='AC N'),
                      'V+': dict(at=[63, 0, 15], dir=[0, -1, 0], label='+12 V'), 'V-': dict(at=[75, 0, 15], dir=[0, -1, 0], label='0 V')})


def design(variant):
    comps = {
        'inlet': dict(name='IEC inlet with fuse drawer (illustrative)', label='INLET', role='source', size=[20, 28, 18],
                      mount=dict(fixed=dict(origin=[0, 44, 30], x=[0, 0, 1], z=[1, 0, 0])),
                      pins={'L': dict(at=[6, 8, 18], dir=[0, 0, 1], label='L'), 'N': dict(at=[14, 8, 18], dir=[0, 0, 1], label='N')}),
        'switch': dict(name='rocker switch, 2-pole (illustrative)', label='SW', size=[13, 20, 22],
                       mount=dict(fixed=dict(origin=[40, 20, 0], x=[1, 0, 0], z=[0, 0, 1])), role='switch',
                       pins={'A': dict(at=[4, 10, 22], dir=[0, 0, 1], label='in'), 'B': dict(at=[9, 10, 22], dir=[0, 0, 1], label='out')}),
        'fuse': dict(name='in-line fuse holder 5x20 (illustrative)', label='F1', size=[30, 10, 10], role='protection',
                     mount=dict(surfaces=['floor', 'left', 'back'], pad_mm=0.0),
                     pins={'a': dict(at=[0, 5, 5], dir=[-1, 0, 0], label='line'), 'b': dict(at=[30, 5, 5], dir=[1, 0, 0], label='load')}),
        'psu': supply(variant),
        'buck': dict(name='12 V to 5 V converter 3 A (illustrative)', label='DC-DC', size=[40, 22, 12], heat=dict(W=1.5, max_C=80, R_case_KW=6.0), role='convert',
                     mount=dict(surfaces=['floor', 'back'], pad_mm=0.0),
                     pins={'IN+': dict(at=[0, 6, 6], dir=[-1, 0, 0], label='IN+'), 'IN-': dict(at=[0, 16, 6], dir=[-1, 0, 0], label='IN-'),
                           'OUT+': dict(at=[40, 6, 6], dir=[1, 0, 0], label='OUT+'), 'OUT-': dict(at=[40, 16, 6], dir=[1, 0, 0], label='OUT-')}),
        'usb': dict(name='panel USB outlet (illustrative)', label='USB', size=[22, 16, 20], role='load',
                    mount=dict(fixed=dict(origin=[118, 22, 0], x=[1, 0, 0], z=[0, 0, 1])),
                    pins={'+': dict(at=[6, 8, 20], dir=[0, 0, 1], label='5 V'), '-': dict(at=[16, 8, 20], dir=[0, 0, 1], label='GND')}),
    }
    AC = dict(gauge='18 AWG', od_mm=2.4, current_A=1.0)
    DC = dict(gauge='18 AWG', od_mm=2.2, current_A=3.0)
    wires = [dict(id='A1', **{'from': 'inlet.L', 'to': 'fuse.a'}, color='brown', **AC), dict(id='A2', **{'from': 'fuse.b', 'to': 'switch.A'}, color='brown', **AC),
             dict(id='A3', **{'from': 'switch.B', 'to': 'psu.L'}, color='brown', **AC), dict(id='A4', **{'from': 'inlet.N', 'to': 'psu.N'}, color='blue', **AC),
             dict(id='D1', **{'from': 'psu.V+', 'to': 'buck.IN+'}, color='red', **DC), dict(id='D2', **{'from': 'psu.V-', 'to': 'buck.IN-'}, color='black', **DC),
             dict(id='D3', **{'from': 'buck.OUT+', 'to': 'usb.+'}, color='red', **DC), dict(id='D4', **{'from': 'buck.OUT-', 'to': 'usb.-'}, color='black', **DC)]
    return dict(name='Bench box %s' % variant.upper(), subtitle='regression example: %s' % supply(variant)['name'],
                space=dict(bounds=[[-T, -T, -T], [L + T, H + T, D + T]], voxel_mm=1.0, obstacles=walls(),
                           surfaces=dict(floor=dict(normal='+y', at=0.0, region=[[0, 0], [L, D]], R_KW=6.0),
                                         back=dict(normal='-z', at=D, region=[[0, 0], [L, H]], R_KW=5.0, name='aluminium back panel'),
                                         left=dict(normal='+x', at=0.0, region=[[0, 0], [H, D]], R_KW=8.0))),
                components=comps, wires=wires, rules=dict(stub_mm=3.0, bend_factor=1.0),
                priorities=dict(length=1.0, heat=1.0, safety=1.0, tidy=0.3), assembly=dict(open_dir='+y'),
                carrier=dict(surface='floor', thickness_mm=1.6, spacing_mm=25, max_reach_mm=30),
                search=dict(step_mm=1.0, beam=6, per_state=6, rounds=3))


if __name__ == '__main__':
    for v in 'ab':
        json.dump(design(v), open(os.path.join(HERE, 'design_%s.json' % v), 'w'), indent=1)
    print('written design_a.json, design_b.json')
