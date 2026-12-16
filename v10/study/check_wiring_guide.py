"""The wiring chapter of an assembly guide comes from a wiring solve, for any project (9 Dec).

The example is the wiring package's non-board regression design, the bench box (fixtures/wiring_bench_box: design.json is
its input, the rest its solve: result.json, cut list, schematic, carrier). Checks:
1. every routed wire becomes a tube along its exact straight runs and bends: its centre line lies within 0.15 mm of the
   package's own geometry (when v10/wiring is present) and its length within 0.3 % of the solve's;
2. one step per 'place' or 'wire' entry, in the solver's order; a wire never before a wire it lies on; a part the CAD model
   has is that part (shown, not redrawn); colours, tags, cut lengths, clips and terminations carried;
3. make_story puts the chapter after the chapter that places the model's wiring parts (before the lid), skips placing a part
   the guide placed already, keeps the plan's chapters and the story's sections aligned, and making the story again still
   gives one wiring chapter;
4. the PDF draws each wire in its own colour, with its tag."""
import json
import os
import sys
import tempfile
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
V10 = HERE.parent
FIXTURE = HERE / 'fixtures' / 'wiring_bench_box'
sys.path.insert(0, str(V10 / 'page'))
import wiring_guide as W  # noqa: E402
from assembly_story import make_story, unpack_scene  # noqa: E402

result = W.load(FIXTURE)
assert result and result['ok'], 'the bench box fixture must be a solved result'
routed = {k: v for k, v in result['wires'].items() if v['status'] == 'routed'}
assert len(routed) == 8, sorted(routed)

# 1. centre lines
try:
    sys.path.insert(0, str(V10))
    from wiring import geometry as G  # the package, once it is on this branch
except ImportError:
    G = None
for wid, row in routed.items():
    line = W.centreline(row['points'], row['radii'])
    assert abs(W.length(line) - row['length_mm']) <= .003 * row['length_mm'], (wid, W.length(line), row['length_mm'])
    assert np.allclose(line[0], row['points'][0]) and np.allclose(line[-1], row['points'][-1]), wid
    if G is not None:
        from scipy.spatial import cKDTree
        dense, _ = G.sample(G.sections(np.array(row['points']), np.array(row['radii'])), .05)
        assert cKDTree(dense).query(line)[0].max() < .15, wid
    V, F = W.tube(line, row['od_mm'] / 2)
    assert len(F) and F.max() < len(V)

# 2. the steps
model = {'floor', 'back', 'boss', 'lid', 'psu'}
data = W.chapter(result, 'bench', model)
steps = data['steps']
assert [s['kind'] for s in steps] == [s['kind'] for s in result['steps']], 'one step per solver entry, in its order'
order = [s['wire'] for s in steps if s['kind'] == 'wire']
for s in steps:
    if s['kind'] == 'wire':
        assert all(order.index(w) < order.index(s['wire']) for w in s['lies_on']), s['wire']
psu = next(s for s in steps if s['kind'] == 'place' and s['part'] == 'psu')
assert psu['ids'] == ['psu'] and 'wiring:bench:psu' not in data['meshes'], 'a part the model has is that part'
assert 'wiring:bench:buck' in data['meshes'], 'a part the model lacks is drawn as its solved box'
a1 = next(s for s in steps if s['kind'] == 'wire' and s['wiring']['label'] == 'A1')
assert a1['ids'][0] == 'wire:bench:A1' and a1['specs'][:3] == ['18 AWG', 'brown', 'cut 70 mm'], a1['specs']
assert a1['wiring']['tag'] == 'A1 INLET>F1 18 AWG' and a1['wiring']['color'] == '#6b4021', a1['wiring']
assert a1['wiring']['ends'][0]['name'] == 'INLET L' and a1['wiring']['terminations'] == ['terminal', 'terminal']
assert np.allclose(a1['wiring']['ends'][0]['at'], result['parts']['inlet']['pins']['L']['at'])
assert len(data['items']) == 8 and data['items'][0]['name'] == 'A1 INLET>F1 18 AWG · brown · cut 70 mm', data['items'][0]

# 2b. (10 Dec, electrical:F2) with the plan's energy spec the chapter is an electrical sequence, not the solver's layering order: a first step
#     that keeps the source out, every other step in the solver's order, the bench steps, the source's own wires (one lead at a time), a meter
#     check, and the source placed (its disconnect plugged in) last. Without a spec (above) nothing moves.
spec = dict(source=['inlet'], start=dict(action='Keep the supply unplugged', text='The mains cord stays unplugged while you wire'),
            live='One lead at a time.', bench=[dict(action='Insulate the spare lead', text='Insulate the spare lead.')],
            meter=dict(action='Check with a meter', text='No short between L and N.'), connect='Last, plug the inlet in.')
seq = W.chapter(result, 'bench', model, energy=spec)['steps']
names = [s.get('part') or s['wiring'].get('label') or s['action'] for s in seq]
live = [s for s in seq if s['kind'] == 'wire' and 'inlet' in s['cids']]
assert seq[0]['kind'] == 'check' and seq[0]['ids'] == [] and seq[0]['text'].endswith('.'), names
assert seq[-1]['kind'] == 'place' and seq[-1]['part'] == 'inlet' and seq[-1]['text'] == 'Last, plug the inlet in.' and seq[-2]['action'] == 'Check with a meter', names
assert [s['wiring']['label'] for s in live] == ['A1', 'A4'] and all(s['text'].startswith('One lead at a time. ') for s in live), names
assert not any(k.split(':')[-1] == 'inlet' for s in seq[:-1] for k in s['ids']), 'the source is drawn only once it is placed, last'
assert not any(s['kind'] == 'wire' and 'inlet' not in s['cids'] for s in seq[seq.index(live[0]):]), 'no other wire after the source\'s own: %s' % names
assert names.index('Insulate the spare lead') < seq.index(live[0]), names
assert [n for n, s in zip(names, seq) if s['kind'] != 'check' and s.get('part') != 'inlet' and 'inlet' not in (s.get('cids') or [])] == \
       [s.get('part') or s.get('wire') for s in result['steps'] if s.get('part') != 'inlet' and 'inlet' not in (s.get('frm', '') + s.get('to', ''))], 'the rest keeps the solver\'s order'
# (10 Dec, final fix round) with fuses in the spec they go in after the source's own wires and BEFORE the meter check, so the check sees past them
fused = [s['action'] for s in W.chapter(result, 'bench', model, energy=dict(spec, fuses=dict(action='Fit the fuses', text='Fuses in.')))['steps']]
assert fused[-3:-1] == ['Fit the fuses', 'Check with a meter'], fused

# 3. the story: the box's floor, back and boss, then the supply, then the lid; the wiring goes before the lid
design = json.loads((FIXTURE / 'design.json').read_text())
walls = {o['id']: o['box'] for o in design['space']['obstacles'] if 'box' in o}
meshes = {k: (*W.box(*walls[k]), np.array([180, 180, 180])) for k in ('floor', 'back', 'boss', 'lid')}
meshes['psu'] = (*W.box(*result['parts']['psu']['box']), np.array([90, 90, 90]))
parts = [dict(id=k, name=k.title()) for k in meshes]


def op(ids, text, offset=None, mode='place'):
    o = dict(ids=ids, station='box', context=[], mode=mode, pick=text, text=text, files=[], camera=[35, 25])
    if offset:
        o['offset'] = offset
    return o


def plan():
    return dict(brand='OWN·EVERYTHING', title='Bench box', design='r1', hingeBodies={}, labels={'project': 'r1'},
                wiring={'project': dict(source=W.source(FIXTURE), tag='bench')},
                variants={'project': [
                    dict(title='Box', detail=[], items=[], ops=[op(['floor'], 'Lay the floor down.'), op(['back'], 'Fit the back.', [0, 0, 30]),
                                                                op(['boss'], 'Fit the boss.', [0, 30, 0])]),
                    dict(title='Supply', detail=[], items=[], ops=[op(['psu'], 'Set the supply on the floor.', [0, 40, 0])]),
                    dict(title='Lid', detail=[], items=[], ops=[op(['lid'], 'Close the lid.', [0, 40, 0])])]})


p = plan()
story = make_story(p, parts, meshes)
sections = story['variants']['project']
assert [s['title'] for s in sections] == ['Box', 'Supply', 'Wiring', 'Lid'], [s['title'] for s in sections]
assert [c['title'] for c in p['variants']['project']] == ['Box', 'Supply', 'Wiring', 'Lid'], 'plan and story stay aligned'
wiring = sections[2]
assert len(wiring['ops']) == len(steps) - 1, 'the supply is placed by the guide already: no second place step'
assert not any(o['mode'] == 'place' and o['ids'] == ['psu'] for o in wiring['ops'])
a1 = next(o for o in wiring['ops'] if o.get('wiring', {}).get('label') == 'A1')
shown = set(unpack_scene(story, a1))
assert {'wire:bench:A1', 'floor', 'back', 'boss', 'psu', 'wiring:bench:inlet', 'wiring:bench:fuse'} <= shown, shown
assert 'lid' not in shown and 'wire:bench:D1' in shown and 'wire:bench:D3' not in shown, 'the lid comes later; D1 is in, D3 comes after A1'
last = wiring['ops'][-1]
assert {'wire:bench:' + w for w in routed} <= set(unpack_scene(story, last)), 'every wire fitted by the last step'
lid = sections[3]['ops'][0]
assert {'wire:bench:' + w for w in routed} | {'wiring:bench:inlet', 'wiring:bench:fuse'} <= set(unpack_scene(story, lid)), \
    'a chapter after the wiring shows what the wiring fitted (10 Dec: the board guide closed the hatch over an empty bay)'
assert all(np.isfinite(o['frame']).all() and np.isfinite(o['wideFrame']).all() for o in wiring['ops'])
assert story['wiring']['project']['wires']['wire:bench:A1']['color'] == [round(c, 3) for c in W.COLOURS['brown']]
again = make_story(p, parts, meshes)
assert [s['title'] for s in again['variants']['project']] == ['Box', 'Supply', 'Wiring', 'Lid'], 'made again: one wiring chapter'

# 4. the PDF: the wire in its colour, its tag
from assembly_pdf import illustration  # noqa: E402
everything = dict(meshes, **W.meshes_of(story))
image = np.asarray(illustration(everything, a1, sorted(unpack_scene(story, a1)), a1['frame']))
brown = np.array([round(255 * c) for c in W.COLOURS['brown']])
assert (np.abs(image.astype(int) - brown).max(axis=2) < 40).sum() > 40, 'A1 drawn in brown'
with tempfile.TemporaryDirectory() as folder:
    from assembly_pdf import build_guides
    p['story'] = story
    links = build_guides(p, meshes, b'bench', Path(folder) / 'Assembly')
    pdf = Path(folder) / 'Assembly' / links['project']
    assert pdf.is_file() and pdf.stat().st_size > 20000, pdf

# 5. a project revision with a wiring solve kept beside it (reviews/<pid>/<rev>/wiring) gets the chapter through the project guide
if os.environ.get('BOARD_WORK_DATA'):
    import shutil
    sys.path.insert(0, str(V10 / 'work'))
    import cad_history as cad
    import projects as store
    import project_assembly as guides
    store.initialize()
    with store.database() as db:
        pid = store.create(db, 'Bench box')

    def block(name, size, origin, mates=()):
        return dict(name=name, features=[dict(id='blank', type='block', args=dict(width=size[0], depth=size[1], height=size[2]))], tip=1,
                    placement=dict(origin=list(origin)), mates=list(mates))
    with store.database() as db:
        r1 = cad.commit(db, pid, dict(base=0, component='floor', definition=block('Floor', (164, 2, 104), (-2, -2, -2)), message='Floor'), 'Test')
        r2 = cad.commit(db, pid, dict(base=r1, component='back', definition=dict(block('Back panel', (160, 60, 2), (0, 0, 100),
                        [dict(part='floor', axis=[0, 1, 0], travel=20, retention='fixed', primary=True)]), placement=dict(parent='floor', origin=[0, 0, 100])), message='Back'), 'Test')
    target = cad.review_folder(pid, r2) / 'wiring'
    target.mkdir(parents=True, exist_ok=True)
    for name in ('result.json', 'cut_list.csv', 'schematic.svg', 'schematic.pdf', 'carrier.stl'):
        shutil.copyfile(FIXTURE / name, target / name)
    with store.database() as db, tempfile.TemporaryDirectory() as out:
        viewer = guides.generate(db, pid, r2, Path(out), False, viewer=True)
        titles = [s['title'] for s in viewer['story']['variants']['project']]
        assert titles[-1] == 'Wiring' and len(viewer['variants']['project']) == len(titles), titles
        assert viewer['story']['wiring']['project']['wires'], 'the viewer gets the tubes'
        plain = guides.generate(db, pid, r2, Path(out), False)
        assert all(k in plain['meshes'] for s in plain['sections'] for o in s['ops'] for k in o['visible']), 'every drawn id has a mesh'
        pdf = guides.generate(db, pid, r2, Path(out), True)['pdf']
        assert (Path(out) / pdf).read_bytes().startswith(b'%PDF')
        import workshop
        assert workshop.wiring_carrier(pid, r2)['file'] == 'carrier.stl'
        from wiring_guide import summary
        assert len(summary(target)['cutList']) == 8
    print('project path: the revision\'s solve adds the Wiring chapter (viewer, JSON and PDF), the carrier and the wires to cut')
print('wiring guide: %d steps from the bench box solve, tubes on the exact bends, after the supply and before the lid, PDF in colour' % len(wiring['ops']))
