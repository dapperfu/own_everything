"""Fewer, fuller guide steps (9 Dec): the generator folds repeated work into one step without losing an operation.

The board's guide was 275 pages: one step per screw, per washer and per nut, each side of the board drawn twice. Now
(assembly_story.make_story, for the board and every project):
1. identical washer-loaded screws are one step ("Load 1 washer on each of the 4 screws");
2. a joint is one step: the screws and what goes on them along their own axes (washers, nuts), each with its own arrow;
3. a left and a right sub-assembly built the same way, mirrored, are the first side's steps marked x2 mirrored;
4. the same operation along different approaches is one step when no two of them meet on the way; parts pressed on
   (tape, pads) with the same words are one step;
5. a held step (a clearance or access hold) is never merged.
Every source operation stays in the merged step's sources and notes. The PDF (assembly_pdf.flow) puts four rows on a page
and lets a chapter follow on a page with two free rows."""
from pathlib import Path
import sys

import numpy as np

PAGE = Path(__file__).resolve().parents[1] / 'page'
sys.path.insert(0, str(PAGE))
from assembly_story import make_story  # noqa: E402
from assembly_pdf import ROWS, flow, load_name  # noqa: E402


def box(lo, hi):
    lo, hi = np.asarray(lo, float), np.asarray(hi, float)
    v = np.array([[x, y, z] for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])
    f = np.array([[0, 1, 3], [0, 3, 2], [4, 6, 7], [4, 7, 5], [0, 4, 5], [0, 5, 1], [2, 3, 7], [2, 7, 6], [0, 2, 6], [0, 6, 4], [1, 5, 7], [1, 7, 3]])
    return v, f, np.array([.6, .6, .6])


def rod(radius, start, end, n=12):
    """a cylinder from start to end (a screw, a nut, a washer)"""
    start, end = np.asarray(start, float), np.asarray(end, float)
    axis = (end - start) / np.linalg.norm(end - start)
    a = np.cross(axis, [1, 0, 0] if abs(axis[0]) < .9 else [0, 1, 0]); a /= np.linalg.norm(a); b = np.cross(axis, a)
    ring = [radius * (np.cos(t) * a + np.sin(t) * b) for t in np.linspace(0, 2 * np.pi, n, endpoint=False)]
    v = np.array([start + p for p in ring] + [end + p for p in ring])
    f = [[i, (i + 1) % n, n + i] for i in range(n)] + [[(i + 1) % n, n + (i + 1) % n, n + i] for i in range(n)]
    return v, np.array(f), np.array([.4, .4, .4])


meshes, rows = {}, []


def part(pid, mesh, kind, origin=None):
    meshes[pid] = mesh
    row = dict(id=pid, name=kind.replace('_', ' '), proto=kind)
    if origin is not None:
        row['m'] = [1, 0, 0, origin[0], 0, 1, 0, origin[1], 0, 0, 1, origin[2]]
    rows.append(row)


def op(mode, ids, text, station, pick, offset=None, context=(), **extra):
    o = dict(mode=mode, ids=list(ids), text=text, station=station, pick=pick, context=list(context), camera=[34, 24], files=[])
    if offset is not None:
        o['offset'] = list(offset)
    o.update(extra)
    return o


HEX = lambda pid: [dict(id=pid, hexMm=3, shaftMm=40, handleDiameter=24, tool='hex bit')]

# 1. a cover plate: four washer-loaded screws from above, four locknuts from below
part('plate', box((0, 0, -5), (100, 60, 0)), 'cover_plate')
cover = [op('place', ['plate'], 'Lay the cover plate on the bench.', 'bench', 'Cover plate')]
spots = [(20, 15), (80, 15), (20, 45), (80, 45)]
for n, (x, y) in enumerate(spots, 1):
    part(f's{n}', rod(3.5, (x, y, -12), (x, y, 5)), 'shcs_M4x12', (x, y, 0))
    part(f'w{n}', rod(4.5, (x, y, 0), (x, y, .8)), 'washer_M4', (x, y, 0))
    part(f'n{n}', rod(3.5, (x, y, -9), (x, y, -5)), 'nyloc_M4', (x, y, -5))
for n in range(1, 5):
    cover.append(op('slide', [f's{n}', f'w{n}'], 'On the bench, slide the washer over the free tip to the head. Insert the screw. Start the thread by hand.',
                    'bench', 'M4 × 12 socket-head screw + M4 washer', (0, 0, 30), ['plate'], carrier=f's{n}',
                    prepare=[dict(id=f'w{n}', fromTip=[0, 0, -14])], toolChecks=HEX(f's{n}')))
for n in range(1, 5):
    cover.append(op('slide', [f'n{n}'], 'Start the M4 locknut by hand.', 'bench', 'M4 locknut', (0, 0, -30), [f's{n}', 'plate']))

# 2. the same bracket joint on the left rail and, mirrored, on the right one
rails = []
for side, z in (('left', -1), ('right', 1)):
    part(f'rail_{side}', box((0, 0, min(50 * z, 60 * z)), (200, 20, max(50 * z, 60 * z))), 'rail')
    part(f'bracket_{side}', box((90, 20, min(40 * z, 60 * z)), (110, 40, max(40 * z, 60 * z))), 'bracket')
    part(f'screw_{side}', rod(4, (100, 30, 64 * z), (100, 30, 44 * z)), 'bhcs_M5x20', (100, 30, 64 * z))
    part(f'nut_{side}', rod(4, (100, 30, 44 * z), (100, 30, 40 * z)), 'nyloc_M5', (100, 30, 44 * z))
    rails += [op('place', [f'rail_{side}'], f'Lay the {side} rail on the bench.', side + ' rail', 'Rail'),
              op('slide', [f'bracket_{side}'], 'Fit the deck bracket to the rail.', side + ' rail', 'Deck bracket', (0, 30, 0), [f'rail_{side}']),
              op('slide', [f'screw_{side}'], 'Insert the screw from outside.', side + ' rail', 'M5 × 20 button-head screw', (0, 0, 30 * z),
                 [f'rail_{side}', f'bracket_{side}'], toolChecks=HEX(f'screw_{side}')),
              op('slide', [f'nut_{side}'], 'Start the locknut by hand.', side + ' rail', 'M5 locknut', (0, 0, -30 * z), [f'screw_{side}'])]

# 3. one operation along two approaches far apart (merged), two whose approaches cross (kept), two held steps (kept), tape
part('block', box((0, 0, 0), (100, 100, 20)), 'block')
part('a1', rod(2, (10, 10, 2), (10, 10, 24)), 'bhcs_M4x20', (10, 10, 24))
part('a2', rod(2, (102, 90, 10), (80, 90, 10)), 'bhcs_M4x20', (102, 90, 10))
part('c1', rod(2, (50, 50, 2), (50, 50, 24)), 'bhcs_M4x16', (50, 50, 24))
part('c2', rod(2, (54, 50, 2), (54, 50, 24)), 'bhcs_M4x16', (54, 50, 24))
part('d1', box((20, 60, 20), (26, 66, 24)), 'fnut_M6')
part('d2', box((30, 60, 20), (36, 66, 24)), 'fnut_M6')
for n in range(1, 4):
    part(f't{n}', box((10 + 25 * n, 0, 20), (30 + 25 * n, 5, 20.5)), 'tape')
block = [op('place', ['block'], 'Set the block down.', 'block', 'Block'),
         op('slide', ['a1'], 'Insert the corner screw.', 'block', 'M4 × 20 screw', (0, 0, 30), ['block'], toolChecks=HEX('a1')),
         op('slide', ['a2'], 'Insert the corner screw.', 'block', 'M4 × 20 screw', (30, 0, 0), ['block'], toolChecks=HEX('a2')),
         op('slide', ['c1'], 'Insert the centre screw.', 'block', 'M4 × 16 screw', (0, 0, 30), ['block'], toolChecks=HEX('c1')),
         op('slide', ['c2'], 'Insert the centre screw.', 'block', 'M4 × 16 screw', (-8, 0, 30), ['block'], toolChecks=HEX('c2')),
         op('slide', ['d1'], 'Seat the flange nut.', 'block', 'M6 flange nut', (0, 0, 20), ['block'], obstruction='block'),
         op('slide', ['d2'], 'Seat the flange nut.', 'block', 'M6 flange nut', (0, 0, 20), ['block'], obstruction='block')]
block += [op('flex', [f't{n}'], 'Press the tape patch on.', 'block', 'Tape') for n in range(1, 4)]

# 4. a project's left and right parts are kinds of their own (each its own feature hash): the same name but for left and
#    right, the same size, mirrored places
wheels = [op('place', ['beam'], 'Lay the axle beam down.', 'beam', 'Axle beam')]
part('beam', box((-200, 0, 0), (200, 40, 40)), 'beam')
for side, x in (('left', -1), ('right', 1)):
    for name, lo, hi in (('Bearing cover', (150, 0, 0), (170, 40, 40)), ('Wheel disc', (175, -60, -60), (185, 100, 100))):
        pid = f"{name.split()[0].lower()}_{side}"
        meshes[pid] = box((lo[0] * x if x > 0 else -hi[0], lo[1], lo[2]), (hi[0] if x > 0 else -lo[0], hi[1], hi[2]))
        rows.append(dict(id=pid, name=f'{name} front {side}', bom=f'{len(rows):040x}'))          # (a feature hash: no side in it)
        wheels.append(op('slide', [pid], f'Fit the {name.lower()} front {side} on the axle.', 'beam', f'{name} front {side}', (40 * x, 0, 0), ['beam']))

chapters = [dict(title='Fit the cover', ops=cover, detail=[]), dict(title='Prepare both rails', ops=rails, detail=[]),
            dict(title='Fit the block', ops=block, detail=[]), dict(title='Fit the wheels', ops=wheels, detail=[])]
plan = dict(variants={'test': chapters}, hingeBodies={})
cover_cards, rail_cards, block_cards, wheel_cards = [s['ops'] for s in make_story(plan, rows, meshes)['variants']['test']]
assert [c['pick'] for c in wheel_cards] == ['Bearing cover front left · ×2 mirrored', 'Wheel disc front left · ×2 mirrored'], [c['pick'] for c in wheel_cards]
assert wheel_cards[1]['mirrorIds'] == ['wheel_right'], wheel_cards

# 1 + 2: the four washer-loaded screws are one step, then the joint (screws and nuts) is one step with arrows on both sides
assert len(cover_cards) == 1, [c['pick'] for c in cover_cards]
joint = cover_cards[0]
assert sorted(joint['ids']) == sorted([f'{k}{n}' for k in 'swn' for n in range(1, 5)]), joint['ids']
assert joint['source'] == list(range(9)), joint['source']          # (the plate's set-down and all eight operations)
assert joint['prepareEach'] == 4 and load_name(joint) == 'Load 1 washer on each of the 4 screws', load_name(joint)
assert joint['offsets']['s1'] == [0, 0, 30] and joint['offsets']['n4'] == [0, 0, -30], joint['offsets']
assert len(joint['arrows']) == 8 and {a[0][2] > a[-1][2] for a in joint['arrows']} == {True, False}, joint['arrows']
assert joint['pick'] == '4 × M4 × 12 socket-head screw + M4 washer + locknut', joint['pick']          # (one locknut a screw: no count)
assert any('locknut' in n for n in joint['notes']) and any('slide the washer' in n for n in joint['notes']), joint['notes']

# 3: the right rail's steps are the left rail's, mirrored
assert len(rail_cards) == 2, [c['pick'] for c in rail_cards]
bracket, rail_joint = rail_cards
assert bracket['ids'] == ['bracket_left'] and bracket['mirrorIds'] == ['bracket_right'], bracket
assert sorted(rail_joint['ids']) == ['nut_left', 'screw_left'] and sorted(rail_joint['mirrorIds']) == ['nut_right', 'screw_right'], rail_joint
assert all(c['pick'].endswith(' · ×2 mirrored') for c in rail_cards)
assert sorted(n for c in rail_cards for n in c['source']) == list(range(8)), [c['source'] for c in rail_cards]
assert sorted(n for c in rail_cards for n in c['mirrorSource']) == [4, 5, 6, 7], [c['mirrorSource'] for c in rail_cards]

# 4 + 5: far-apart approaches merge, crossing ones do not, held steps never, the three tape patches are one step
picks = [c['pick'] for c in block_cards]
assert picks == ['2 × M4 × 20 screw', 'M4 × 16 screw', 'M4 × 16 screw', 'M6 flange nut', 'M6 flange nut', '3 × Tape'], picks
assert block_cards[0]['offsets'] == {'a1': [0, 0, 30], 'a2': [30, 0, 0]}, block_cards[0]['offsets']
assert all(c.get('obstruction') for c in block_cards[3:5])

# the PDF: four rows a page; a chapter follows on a page with two free rows, else it starts a new page
section = lambda n: dict(overview=dict(mode='overview', ids=[]), ops=[dict(ids=['x'], mode='slide')] * n)
pages = flow([section(5), section(2), section(9), section(1)])          # rows: 1+3, 1+1, 1+5, 1+1
assert ROWS == 4 and [[ch for ch, _, _ in page] for page in pages] == [[1, 1, 1, 1], [2, 2, 3, 3], [3, 3, 3, 3], [4, 4]], pages
assert [[ch for ch, _, _ in page] for page in flow([section(5), section(4), section(1)])] == [[1, 1, 1, 1], [2, 2, 2], [3, 3]]          # (one free row: a new page)
print('guide merges: washer-loaded screws, joints, mirrored sides, spread approaches and tape are one step each; holds stay; '
      'every operation kept; four rows a page, chapters follow on')
