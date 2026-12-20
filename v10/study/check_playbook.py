"""The CAD playbook a project agent receives (docs/CAD_PLAYBOOK.md and docs/playbook/): every module the selection table in
v10/work/playbook.py names is a module that loads, with its title, its summary and a link from the core; a module's own words
select it and look-alike words do not; the core's evidence rules say what keeps an item open before how a figure is measured; the
rules for judging a stress study stay in their module, out of the core every turn receives; the FDM figures say what their guide
says; and the sheet-metal module's worked example builds, in the feature schema, the true bends and the sizes the module says it
does, and passes the definition of done's fabrication-files row on its STEP alone."""
import json
import math
import os
from pathlib import Path
import re
import sys
import tempfile

import numpy as np

STUDY = Path(__file__).resolve().parent
REPO = STUDY.parents[1]
os.environ.setdefault('BOARD_WORK_DATA', tempfile.mkdtemp(prefix='playbook-check-'))          # (never the dashboard's own data or events)
os.environ.setdefault('BOARD_WORK_EVENTS', str(Path(os.environ['BOARD_WORK_DATA']) / 'events.jsonl'))
sys.path.insert(0, str(STUDY.parent / 'work'))


def modules():
    import common as W
    import playbook
    listed = set(W.PLAYBOOK_MODULES)
    named = set(playbook.SIGNS)
    assert named <= listed, 'the selection table names modules that do not load: ' + ', '.join(sorted(named - listed))
    files = {p.stem for p in (REPO / 'docs' / 'playbook').glob('*.md')}
    assert files == listed, 'a module file nothing loads, or a listed module without a file: ' + ', '.join(sorted(files ^ listed))
    core = (REPO / 'docs' / 'CAD_PLAYBOOK.md').read_text(encoding='utf-8')
    index = {name: (title, summary) for name, title, summary in W.playbook_index()}
    for name in W.PLAYBOOK_MODULES:
        text = W.playbook_module(name)
        assert text.startswith('# ') and all(index[name]), name + ': a module opens with its title and a summary comment'
        assert '(playbook/%s.md)' % name in core, name + ': the core links every module'
    # The core's evidence rules say first what keeps an item open, then how a figure is measured.
    block = core.split('\nReading the evidence:\n', 1)[1].split('\n\n', 1)[0]
    titles = re.findall(r'^- \*\*(.+?)\*\*', block, re.M)
    open_first = ['A record belongs to its revision.', 'What nothing measured stays open.', 'A failed edit keeps what was asked.']
    measured = ['Seats meet on the intended faces.', 'A new check first proves itself on a known answer.', 'Sizes are measured on the solid.']
    assert set(open_first + measured) <= set(titles), 'the core lists its evidence rules: %s' % titles
    assert max(map(titles.index, open_first)) < min(map(titles.index, measured)), \
        'the evidence rules say what keeps an item open before how a figure is measured: %s' % titles
    # Machining words select the CNC module and no longer the sheet-metal one; a millimetre or a sheet's mill finish is not machining.
    chosen = playbook.select('p', 'A bracket milled from an acetal block on a CNC mill, then a spacer turned on a lathe')
    assert chosen == ['cnc'], chosen
    chosen = playbook.select('p', 'Machined spacers by JLCCNC')
    assert chosen == ['sheet_metal', 'cnc'], chosen          # (the shop cuts and bends sheet too)
    assert 'cnc' not in playbook.select('p', 'A 2 mm aluminium sheet, mill finish, 25 millimetre flanges'), 'not machining words'
    assert 'cnc' in playbook.select('p', '', dict(parts={'block': dict(name='Block', manufacturing=dict(process='CNC milling'))}))
    loaded = playbook.instructions(['cnc'])
    assert W.playbook_module('cnc').split('-->', 1)[1].strip()[:200] in loaded and 'OTHER PLAYBOOK MODULES' in loaded
    assert 'cnc: CNC machining' in playbook.instructions(['fdm']), 'the index offers a module that was not loaded'
    # Judging a stress study is a module of its own: a load, a stress word, the study tool or a part with a saved load selects it; a
    # printed clamp, an upload or a download does not, and the core every turn receives only points to it.
    assert playbook.select('p', 'A wall shelf that must carry a 30 kg load') == ['wood', 'stress']
    assert playbook.select('p', 'Is the arm stressed past yield? Run a static_study.') == ['stress']
    assert playbook.select('p', '', dict(parts={'arm': dict(name='Arm', loads=[dict(case='ride')])})) == ['stress'], 'a saved load case'
    reach = dict(id='reach', name='Reach', type='prismatic', parent='base', child=['slider'], axis=[1, 0, 0], home=0, stations=[0, 5])
    assert 'joints' in playbook.select('p', '', dict(parts={}, joints=[reach])), 'saved joints select the joints module'
    assert playbook.select('p', 'A PETG 3D-printed clamp that holds my 180 g camera on the desk edge.') == ['fdm']
    assert playbook.select('p', 'Download the STEP, then upload it to the shop') == [], 'upload and download are no load'
    rules = W.playbook_module('stress').split('-->', 1)[1].strip()
    assert rules[:200] in playbook.instructions(['stress']) and rules[:200] not in playbook.instructions(['fdm'])
    kept = [field for field in ('reactionN', 'stressChange', 'peakPointMm', 'section.resultantN', 'Peterson') if field in core]
    assert not kept, 'the core holds rules of the stress module (%s): it only links it' % ', '.join(kept)
    assert all(field in rules for field in ('reactionN', 'stressChange', 'peakPointMm', 'section.resultantN', 'Peterson'))
    return len(W.PLAYBOOK_MODULES)


def fdm_figures():
    """the FDM figures as their cited guide gives them: a desktop printer holds about ±0.5 to ±1.0 mm (the guide gives both lower
    limits), and the 50 % infill floor is for self-tapped screws and drilled holes, not a bolt's clearance hole; no inserts figure"""
    import common as W
    core = (REPO / 'docs' / 'CAD_PLAYBOOK.md').read_text(encoding='utf-8')
    fdm = W.playbook_module('fdm')
    for name, text in (('the core', core), ('the FDM module', fdm)):
        assert '±0.5 to ±1.0 mm on a desktop printer' in text, name + ': the desktop tolerance, both of the guide\'s figures'
    infill = next(s for s in re.split(r'(?<=[.;]) ', fdm) if '50 %' in s)
    assert 'insert' not in infill and 'self-tapping' in infill and 'drilled' in infill, infill
    assert 'a bolt through a clearance hole does not' in fdm, 'clearance holes need no 50 % infill'


def bend_example():
    """the sheet-metal module's worked example, as written there: accepted by the feature schema, and one sheet of even thickness whose
    bends are coaxial arcs with the inside radius bendRadius - t/2 (the section centred on the path), never a sharp fused corner"""
    import cad_history as cad
    import feature_cad
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.gp import gp_Lin
    text = (REPO / 'docs' / 'playbook' / 'sheet_metal.md').read_text(encoding='utf-8')
    block = re.search(r'```json\n(.*?)\n```', text, re.S)
    assert block, 'the sheet-metal module shows its worked example as a JSON block'
    features = json.loads(block.group(1))
    part = dict(id='example', name='example', policy='parametric', features=features, tip=len(features), frame=cad.IDENTITY, mates=[], moves=[])
    cad.check_features(part)          # (refuses what an agent's edit would be refused)
    solid = feature_cad.make(cad.resolve({'example': part}, ['example'])['example'])
    holes = [f['args']['diameter'] / 2 for f in features if f['type'] == 'hole']
    kinds = {f.geomType() for f in solid.Faces()}
    assert kinds <= {'PLANE', 'CYLINDER'}, 'planes and cylinders only (a shop unfolds analytic faces): %s' % sorted(kinds)
    cylinders = [BRepAdaptor_Surface(f.wrapped).Cylinder() for f in solid.Faces() if f.geomType() == 'CYLINDER']
    bends = [c for c in cylinders if all(abs(c.Radius() - r) > 1e-6 for r in holes)]
    assert bends, 'a bent part bends on arcs, never at a sharp fused corner'
    sweep = features[0]
    assert sweep['type'] == 'sweep' and 'rings' in sweep['args'], 'the sheet is a swept section'
    assert len(holes) == len(features) - 1, 'after the sheet, holes only'
    u = [p[0] for p in sweep['args']['rings'][0]]; v = [p[1] for p in sweep['args']['rings'][0]]
    t, width, R = max(v) - min(v), max(u) - min(u), sweep['args']['bendRadius']
    assert abs(max(v) + min(v)) < 1e-9, 'the section is centred on the path, the middle of the sheet'
    path = [np.array(p, float) for p in sweep['path']]
    corners = len(path) - 2
    inner = [c for c in bends if abs(c.Radius() - (R - t / 2)) < 1e-6]
    outer = [c for c in bends if abs(c.Radius() - (R + t / 2)) < 1e-6]
    assert len(inner) == len(outer) == corners == len(bends) / 2, 'one inside and one outside arc a bend: %s' % [round(c.Radius(), 4) for c in bends]
    def line(c):
        d, p = c.Axis().Direction(), c.Axis().Location()
        return round(c.Radius(), 6), [round(x, 9) for x in (d.X(), d.Y(), d.Z())], [round(x, 6) for x in (p.X(), p.Y(), p.Z())]
    for a in inner:          # (each inside arc has its outside arc on the same line, either way along it: the sheet keeps its thickness round the bend)
        assert any(a.Axis().IsParallel(b.Axis(), 1e-9) and gp_Lin(a.Axis()).Distance(b.Axis().Location()) < 1e-6 for b in outer), \
            'the arcs of a bend are coaxial: %s' % [line(c) for c in bends]
    length = sum(np.linalg.norm(b - a) for a, b in zip(path, path[1:]))
    for a, b, c in zip(path, path[1:], path[2:]):
        turn = math.acos(np.clip(np.dot((b - a) / np.linalg.norm(b - a), (c - b) / np.linalg.norm(c - b)), -1, 1))
        length += R * turn - 2 * R * math.tan(turn / 2)          # (the middle of the sheet takes the arc instead of the corner)
    expected = length * width * t - sum(math.pi * r * r * t for r in holes)
    assert abs(solid.Volume() - expected) < 1e-6 * expected, (solid.Volume(), expected)
    # The sizes the module states about its example are the solid's: the outside reach, where the bend starts, the base hole's distance.
    stated = re.search(r'reach ([\d.]+) mm along X and ([\d.]+) mm up Z; the bend starts .*? at X ([\d.]+), so the base hole.s edge is '
                       r'([\d.]+) mm from it', text)
    assert stated, 'the module states the example\'s outside reach, where its bend starts and its base hole\'s distance from the bend'
    reach_x, reach_z, start, distance = (float(x) for x in stated.groups())
    box = solid.BoundingBox()
    base = next(f['args'] for f in features if f.get('plane') == {'face': '-Z'})
    axis_x = inner[0].Axis().Location().X()
    measured = [box.xlen, box.zlen, axis_x, axis_x - base['x'] - base['diameter'] / 2]
    assert all(abs(a - b) < 1e-6 for a, b in zip(measured, [reach_x, reach_z, start, distance])), (measured, stated.groups())
    return features, solid, t, R - t / 2, corners


def example_gate(features, solid, t, r):
    """the worked example, saved as a part that is laser cut and bent, passes the definition of done's fabrication-files row on its STEP
    alone (the shop develops a bent part's blank from its 3D solid): its STEP, written and read back, has the bend the drawing's
    inspection reports (sheet_bends, as project_inspection measures an embedded STEP), and the gate takes it without a DXF. Every word
    the module gives for a bent process is one the drawing's router reads as bending (so its drawing embeds no DXF), and the gate takes
    the STEP alone for it too. The same part cut flat and never bent, or a STEP with no bend, still needs its 1:1 DXF."""
    import cadquery as cq
    import cad_history as cad
    import projects as P
    import project_deliverables as D
    from manufacturers import route
    from sheet_bends import bends
    with tempfile.TemporaryDirectory() as tmp:
        step = Path(tmp) / 'bracket.step'
        cq.exporters.export(solid, str(step))
        found = bends(cq.importers.importStep(str(step)).val())
    assert found == [dict(insideMm=r, outsideMm=r + t, angleDeg=90.0)], found
    block = cq.Workplane().box(40, 20, 8).faces('>Z').workplane()
    assert bends(block.cboreHole(5.5, 9, 3).val()) == [], 'a counterbore is no bend'
    assert bends(block.center(0, 10).cboreHole(5.5, 9, 3).val()) == [], 'nor the two half steps of one cut through an edge'
    P.initialize()
    with P.database() as db:
        pid = P.create(db, 'Bent bracket')
        definition = dict(name='Bracket', features=features, tip=len(features), manufacturing=dict(material='Aluminium 5052-H32', process='Laser cut and bent'))
        bent = cad.commit(db, pid, dict(base=0, component='bracket', definition=definition, message='Bracket'), 'Test')
        cut = cad.commit(db, pid, dict(base=bent, component='bracket', message='Cut only', definition=dict(
            definition, manufacturing=dict(definition['manufacturing'], process='Laser cutting'))), 'Test')
        db.commit()

        def exports(rid, measured):
            receipt = dict(inspected=True, revision=rid, pages=1, sha256='0' * 64, attachments=[dict(name='bracket.step', valid=True, solids=1, bends=measured)])
            D.record_inspection(db, pid, receipt, 'drawing', 'bracket')
            _, doc = cad.rev(db, pid, rid)
            drawings, seen = D.check_drawings(db, pid, rid, doc)
            assert drawings['ok'], drawings
            return D.check_exports(db, pid, rid, doc, seen)
        passed = exports(bent, found)
        assert passed['ok'] and not passed['rows'], passed
        assert exports(bent, [])['rows'] == ['bracket: a flat part without a 1:1 DXF'], 'a STEP with no bend in it'
        assert exports(cut, found)['rows'] == ['bracket: a flat part without a 1:1 DXF'], 'a part cut flat and never bent'
        text = (REPO / 'docs' / 'playbook' / 'sheet_metal.md').read_text(encoding='utf-8')
        said = re.search(r'the part.s process says ([a-z ,]+?) \(the words the drawing reads as bending', text)
        assert said, 'the sheet-metal module names the process words that make a part bent'
        words = [w.strip() for w in re.split(r',| or ', said.group(1)) if w.strip()]
        assert 'folded sheet' in words and all(route(w) == 'bend' for w in words), words
        base = cut
        for process in ('Laser cut, folded sheet', 'Folded sheet steel', 'Laser cut, press brake'):
            base = cad.commit(db, pid, dict(base=base, component='bracket', message=process, definition=dict(
                definition, manufacturing=dict(definition['manufacturing'], process=process))), 'Test')
            db.commit()
            assert route(process) == 'bend', process + ': the drawing reads it as bending and embeds no DXF'
            assert exports(base, found)['rows'] == [], process + ': its drawing has no DXF, so the gate takes the bent STEP alone'
    return len(found)


if __name__ == '__main__':
    count = modules()
    fdm_figures()
    features, solid, t, r, corners = bend_example()
    found = example_gate(features, solid, t, r)
    print('Playbook: the selection table names only loadable modules (%d, each titled, summarised and linked from the core), machining words '
          'select CNC and not sheet metal, stress words, a saved load or the study tool select the stress module, which stays out of the '
          'core, and the sheet-metal example builds a %g mm sheet with %d true bend of inside radius %g mm, found again in its STEP (%d), '
          'which the done gate takes without a DXF.' % (count, t, corners, r, found))
