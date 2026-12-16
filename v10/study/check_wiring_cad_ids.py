"""check_wiring_cad_ids.py (12 Dec 2026, NEXT 5.1) — a wiring solve's parts are the kit's CAD parts in its guide and its schematic.
The public kit's solve names its parts as the solver's design does (ctrl, pack_1, bul_a ...), while its CAD parts are 'pub_ctrl', 'pub_pack_1',
'pub_bul_pa' ...: the guide drew a grey box for each ('wiring:public:ctrl'), placed the packs and the controller a second time, showed the personal kit's
button and XT90-S (hidden in the public kit), and 'Install the electronics' was not in Electronics (wiring.js finds its chapters by the parts the
wires end at). A part whose solve names its CAD id ('cad', v10/wiring) is now that CAD part.
  C1 generic: a solve part with 'cad' is that CAD part in the guide's steps (no box drawn for it) and in the electrical model; one without stays as before
  C2 the public kit (out/wiring/public): every part is a CAD part of the published board, none the personal kit's own (tagged kit 'mine'), no placeholder left
  C3 the solver keeps a component's 'cad' in result.json (v10/wiring/solve.py), and study/wiring8.py gives the public kit's components theirs
  <CAD Python> v10/study/check_wiring_cad_ids.py"""
import json
from pathlib import Path
import re
import sys

V10 = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(V10 / 'page'))
sys.path.insert(0, str(V10))          # (the solver package, v10/wiring)
sys.path.insert(0, str(V10 / 'study'))
import wiring_guide as WG  # noqa: E402
import wiring_model as WM  # noqa: E402

# C1 a synthetic solve: two parts and one wire, one part with the CAD id the model has under another name
box = [[0, 0, 0], [10, 10, 10]]
pin = lambda x: dict(at=[x, 5, 5], dir=[1, 0, 0], label='p')
result = dict(name='t', ok=True, parts=dict(ctl=dict(box=box, pins={'a': pin(10)}, cad='kit_ctl'), plug=dict(box=[[20, 0, 0], [30, 10, 10]], pins={'a': pin(20)})),
              wires=dict(W1=dict(status='routed', points=[[10, 5, 5], [20, 5, 5]], radii=[0, 0], od_mm=2.0, color='red')),
              cut_list=[dict(id='W1', frm='ctl.a', to='plug.a', cut_mm=12.0, gauge='18 AWG', color='red', status='routed')],
              steps=[dict(kind='place', part='ctl'), dict(kind='place', part='plug'), dict(kind='wire', wire='W1', frm='ctl.a', to='plug.a')])
ch = WG.chapter(result, 'kit', {'kit_ctl', 'other'})
places = [s['ids'] for s in ch['steps'] if s['kind'] == 'place']
assert places == [['kit_ctl'], ['wiring:kit:plug']], places
ends = [e['part'] for s in ch['steps'] if s['kind'] == 'wire' for e in s['wiring']['ends']]
assert ends == ['kit_ctl', 'wiring:kit:plug'], ends
assert set(ch['boxes']) == {'wiring:kit:plug'}, 'no box is drawn for a part the model has under its CAD id: %s' % sorted(ch['boxes'])
m = WM.model(result, 'kit', {'kit_ctl'})
assert {c['id']: c['part'] for c in m['components']} == {'ctl': 'kit_ctl', 'plug': 'wiring:kit:plug'}, m['components']
assert all(c['part'] is None for c in WM.model(result, 'kit')['components']), 'unmapped (the dashboard\'s served model) as before'
print('PASS C1 a solve part with its CAD id is that CAD part in the guide and the electrical model (no box drawn); others as before')

# C2 the public kit against the published board's parts
page = (V10 / 'FOLDING_BOARD_V9_FINAL.html').read_text(encoding='utf-8')
parts = json.loads(re.search(r'<script>window\.BOARD\s*=\s*(.*?);</script>', page, re.S).group(1))['parts']['parts']
kit = {p['id']: p.get('kit') for p in parts}
public = WG.load(V10 / 'out' / 'wiring' / 'public')
ch = WG.chapter(public, 'public', set(kit))
ids = {k for s in ch['steps'] for k in s['ids'] if not k.startswith('wire:')}
assert not [k for k in ids if k.startswith('wiring:')], 'C2 placeholders left: %s' % sorted(k for k in ids if k.startswith('wiring:'))
assert not [k for k in ids if kit.get(k) == 'mine'], 'C2 the personal kit\'s parts in the public guide: %s' % sorted(k for k in ids if kit.get(k) == 'mine')
model = {c['id']: c['part'] for c in WM.model(public, 'public', set(kit))['components']}
assert all(p in kit and kit[p] != 'mine' for p in model.values()), model
assert model['ctrl'] == 'pub_ctrl' and model['xt90_hrn'] == 'pub_xt90_hrn' and model['button'] == 'pub_button' and model['bul_a'] == 'pub_bul_pa', model
print('PASS C2 the public kit\'s wiring: %d parts, each a CAD part of the published board (%s), none of the personal kit, no placeholder'
      % (len(model), ', '.join('%s=%s' % kv for kv in sorted(model.items()) if kv[0] != kv[1])))

# C3 the solver and the public kit's solve keep the CAD ids
from wiring import spec as S  # noqa: E402
import wiring8  # noqa: E402
solve_src = (V10 / 'wiring' / 'solve.py').read_text()
assert "'cad': comp.cad" in solve_src, 'C3 the solver writes a component\'s cad into result.json'
assert S.Component('x', dict(size=[1, 1, 1], cad='kit_x')).cad == 'kit_x' and S.Component('y', dict(size=[1, 1, 1])).cad is None
design = wiring8.with_cad(dict(components={k: {} for k in public['parts']}), wiring8.PUBLIC_CAD)
assert {k: v.get('cad') for k, v in design['components'].items()} == {k: v.get('cad') for k, v in public['parts'].items()}, 'C3 wiring8 gives the solve the CAD ids it has'
print('PASS C3 the solver keeps a component\'s CAD id in result.json; wiring8.py gives the public kit\'s components the ids its solve carries')
