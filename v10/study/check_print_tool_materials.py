"""check_print_tool_materials.py (16 Dec 2026) — the chat agent's printing tool does what Settings > Workshop and the printer's page do with a
printer's materials and its slicer settings, through the same server functions and in their words, and changes nothing printer-wide that the
owner's message in this turn does not name (such a change reaches every project printed on that printer). Offline: a throwaway data folder,
the fixture Cura project (cura_fixture.py) and the mock slicer (mock_cura.py); no printer, no agent turn.
  T1 {} lists the planned printer's materials (type, name, temperatures, max flow, why) and each bed's material line
  T2 {"materials":{}}: each main value with its key, the material prototypes print in, what the printer can add
  T3 a printer-wide change the owner's message does not name is refused and nothing is saved: a material added, changed or reset, the
     material prototypes print in, a printer setting (one word of its label, as print, is not its name)
  T4 named, a material is added from Cura's library with its values; a part prints in it as a prototype, or as designed again; a type the
     printer lacks is refused
  T5 a material's values: changed, refused out of bounds in the page's own words, back to its source's; remove is not offered; a derived
     material waits until its values are confirmed
  T6 the material prototypes print in is the one the next print's stand-ins use
  T7 find: Cura's labels and values at the printer's and the material's level; a project setting is locked with where it lives
  T8 a printer setting: changed, refused in the page's own words when it lives elsewhere, given back with null
  T9 the project's settings: supports and bed adhesion kept, null clears one, a bad option refused in the page's own words
  T10 a blocked bed's slice says why; once its values are confirmed it slices through the mock slicer
  T11 a hand-set slicer profile is named on its bed; its material's own settings kept or removed, never new
  python3 v10/study/check_print_tool_materials.py      exit 0 when every case passes"""
import asyncio
import itertools
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'work'))
OWN = None
if not os.environ.get('BOARD_WORK_DATA'):          # (run by hand: its own throwaway data folder; check_builder.py gives each check one)
    OWN = tempfile.mkdtemp(prefix='print-tool-materials-')
    os.environ.update(BOARD_WORK_DATA=str(Path(OWN) / 'data'), BOARD_WORK_EVENTS=str(Path(OWN) / 'events.jsonl'))
import cad_history as CAD  # noqa: E402
import mock_cura  # noqa: E402
import project_chat as chat  # noqa: E402
import project_queue as queue  # noqa: E402
import projects as P  # noqa: E402
import workshop as W  # noqa: E402

failed = []
S = {}          # what the cases share, in their order: the project, the printer, the library's PETG
NONCE = itertools.count(1)


def case(name):
    def run(fn):
        try:
            fn()
            print('PASS', name)
        except Exception as exc:
            failed.append(name)
            print('FAIL', name, '·', type(exc).__name__, str(exc)[:600])
        return fn
    return run


def block(x, y, z):          # (a box, as check_workshop's components)
    return {'v': [[i * x, j * y, k * z] for k in (0, 1) for i, j in ((0, 0), (1, 0), (1, 1), (0, 1))],
            'f': [[0, 2, 1], [0, 3, 2], [4, 5, 6], [4, 6, 7], [0, 1, 5], [0, 5, 4], [1, 2, 6], [1, 6, 5], [2, 3, 7], [2, 7, 6], [3, 0, 4], [3, 4, 7]],
            'volume': x * y * z}


def tool(said):
    """the printing tool of a turn the owner started with this message: request -> its answer; a refusal is the ValueError the agent reads"""
    with P.database() as db:
        mid, _ = queue.enqueue(db, S['pid'], said, 'print-materials-%04d' % next(NONCE), 'codex')
        db.commit()
    printing = next(t for t in chat.project_tools(S['pid'], mid, 'codex') if t.name == 'printing')

    def call(request):
        reply = asyncio.run(printing.handler({'json': json.dumps(request)}))
        if reply.get('isError'):          # (a failure inside the tool, never a refusal)
            raise AssertionError(reply['content'][0]['text'])
        return json.loads(reply['content'][0]['text'])
    return call


def refused(call, request, *words):
    try:
        call(request)
    except ValueError as exc:
        assert all(w in str(exc) for w in words), str(exc)
        return str(exc)
    raise AssertionError('accepted: ' + json.dumps(request))


def printer():
    with P.database() as db:
        return next(p for p in W.machines(db) if p['id'] == S['printer'])


def page_says(action, d):
    """the words Settings > Workshop answers the same change with (the function behind its setup action: material_action,
    printer_settings_action)"""
    with P.database() as db:
        try:
            action(db, d)
        except ValueError as exc:
            return str(exc)
    raise AssertionError('the page took ' + json.dumps(d))


def on_bed(out):
    return {n: b for b in out['beds'] for n in b['parts']}


def setup():
    P.initialize()
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'printer.3mf'
        made = subprocess.run([sys.executable, str(HERE / 'cura_fixture.py'), str(path)], capture_output=True, text=True)
        if made.returncode:
            raise SystemExit('cura_fixture.py did not write its Cura project: ' + made.stderr[-600:])
        data = path.read_bytes()
    S['server'] = mock_cura.serve(0)[0]
    with P.database() as db:
        W.schema(db)
        W.setup(db, 'engine', dict(enabled=True, url='http://127.0.0.1:%d' % S['server'].server_address[1], version=0))
        W.setup(db, 'machine', dict(name='Bench', driver='moonraker', url='', volume=[220, 220, 250], nozzle=0.4, clearance=5, origin='corner',
                                    series='', model='', version=0))          # (added with its name and its .3mf only, as the page does)
        p = W.machines(db)[0]
        W.import_printer_profile(db, p['id'], p['version'], data)
        pid = P.create(db, 'Print tool materials')
        doc, meshes = {'parts': {}, 'working': True}, {}
        for k, name, material, size in (('bracket', 'Bracket', 'PLA', (40, 30, 8)), ('clip', 'Clip', 'PETG', (20, 10, 6)), ('shell', 'Shell', 'ASA', (30, 20, 10))):
            doc['parts'][k] = dict(id=k, name=name, policy='parametric', manufacturing={'material': material, 'process': 'FDM'}, features=[], tip=0)
            meshes[k] = block(*size)
        CAD.append(db, pid, 0, doc, 'Test', 'Add components', list(meshes), meshes)
        db.commit()
    S.update(pid=pid, printer=p['id'])


setup()


@case("T1 {} lists the planned printer's materials and each bed's material line with its temperatures")
def t1():
    out = tool('Print the bracket, the clip and the shell on the bench.')({'plan': {'components': ['Bracket', 'Clip', 'Shell'], 'printer': 'Bench'}})
    assert [m['type'] for m in out['materials']] == ['PLA'], out['materials']          # (the material its .3mf was saved with)
    pla = out['materials'][0]
    assert {'type', 'name', 'nozzle', 'bed', 'maxFlow', 'why'} <= set(pla) and (pla['nozzle'], pla['bed'], pla['why']) == (200, 60, ''), pla
    assert all(out['components'][i]['onBed'] for i in range(3)), out['components']
    assert all(b['material'] == 'PLA' and b['materialLine'].startswith('PLA · ') and '200 / 60 °C' in b['materialLine'] and not b.get('sliceBlock')
               for b in out['beds']), out['beds']
    assert on_bed(out)['Clip']['materialLine'].endswith(' · prototype') and not on_bed(out)['Bracket']['materialLine'].endswith(' · prototype'), out['beds']


@case('T2 {"materials":{}}: each main value with its key, the material prototypes print in, what the printer can add')
def t2():
    out = tool('What can the bench print in?')({'materials': {}})
    main = {f['key']: f for f in out['materials'][0]['main']}
    assert main['default_material_print_temperature']['label'] == 'Nozzle' and main['default_material_print_temperature']['value'] == 200, main
    assert main['default_material_bed_temperature']['value'] == 60, main
    assert out['prototypes'] == 'PLA', out
    petg = next((a for a in out['addable'] if a.get('type') == 'PETG' and str(a.get('label')).startswith('PETG · ')), None)
    assert petg and '_' in petg['from'], out['addable']          # (Cura's library entry, by its file's name)
    S['petg'] = petg['from']


@case("T3 a printer-wide change the owner's message does not name is refused, and nothing is saved")
def t3():
    before = printer()['version']
    call = tool('Print the bracket again, please.')
    for request in ({'material': {'type': 'PETG', 'add': S['petg']}}, {'material': {'type': 'PLA', 'set': {'default_material_print_temperature': 205}}},
                    {'material': {'type': 'PLA', 'reset': True}}, {'prototypes': 'PLA'}, {'printerSettings': {'speed_print': 150}}):
        refused(call, request, 'for every project', 'Ask them first')
    assert printer()['version'] == before, 'a refused change was saved'


@case("T4 named, a material is added from Cura's library with its values; a part prints in it as a prototype or as designed; a type the printer lacks is refused")
def t4():
    call = tool('Add PETG to the bench and print the clip in PETG.')
    petg = {m['type']: m for m in call({'material': {'type': 'PETG', 'add': S['petg']}})['materials']}['PETG']
    assert (petg['nozzle'], petg['bed']) == (215, 70) and 'Generic PETG' in petg['source'], petg          # (Cura's generic PETG, open data)
    out = call({'part': 'Clip', 'material': ''})          # (as designed: PETG, on the printer now)
    assert on_bed(out)['Clip']['material'] == 'PETG' and not on_bed(out)['Clip']['materialLine'].endswith('prototype'), on_bed(out)['Clip']
    out = call({'part': 'Bracket', 'material': 'petg'})
    assert on_bed(out)['Bracket']['materialLine'] == 'PETG · Generic PETG · 215 / 70 °C · prototype', on_bed(out)['Bracket']
    refused(call, {'part': 'Shell', 'material': 'TPU'}, 'Bench has no TPU', 'PLA, PETG')


@case("T5 a material's values: changed, refused out of bounds in the page's words, back to its source's; no remove; a derived one waits")
def t5():
    call = tool("Set PETG's nozzle to 240 °C on the bench and its max flow to 200.")
    petg = {m['type']: m for m in call({'material': {'type': 'PETG', 'set': {'default_material_print_temperature': 240}}})['materials']}['PETG']
    nozzle = next(f for f in petg['main'] if f['key'] == 'default_material_print_temperature')
    assert nozzle['value'] == 240 and nozzle.get('own'), nozzle
    assert on_bed(call({}))['Clip']['materialLine'] == 'PETG · Generic PETG · 240 / 70 °C', on_bed(call({}))['Clip']
    said = refused(call, {'material': {'type': 'PETG', 'set': {'material_max_flowrate': 200}}})          # (Max flow: 0.5 to 100 mm³/s)
    p = printer()
    mid = next(m['id'] for m in p['materials'] if m['type'] == 'PETG')
    assert said == page_says(W.material_action, dict(id=p['id'], version=p['version'], op='set', material=mid, changes={'material_max_flowrate': 200})), said
    refused(tool('Remove PETG from the bench.'), {'material': {'type': 'PETG', 'remove': True}}, 'add, set')
    out = tool("Put PETG back to Cura's values.")({'material': {'type': 'PETG', 'reset': True}})
    assert {m['type']: m for m in out['materials']}['PETG']['nozzle'] == 215, out['materials']
    cf = {m['type']: m for m in tool('Add PLA-CF to the bench.')({'material': {'type': 'PLA-CF', 'add': 'PLA-CF'}})['materials']}['PLA-CF']
    assert cf['why'] and 'Generic PLA' in cf['source'], cf          # (its values are Generic PLA's: they wait for a look)


@case("T6 the material prototypes print in is the one the next print's stand-ins use")
def t6():
    call = tool('Prototypes should print in PETG on the bench; print the shell.')
    out = call({'prototypes': 'PETG'})
    assert out['prototypes'] == 'PETG' and out['materials'][0]['type'] == 'PETG', out['materials']
    shell = on_bed(call({'plan': {'components': ['Shell'], 'printer': 'Bench'}}))['Shell']
    assert shell['material'] == 'PETG' and shell['materialLine'].endswith(' · prototype'), shell          # (ASA is not on the printer)


@case("T7 find: Cura's labels and values at the printer's and the material's level; a project setting is locked with where it lives")
def t7():
    call = tool('Which settings does the bench have?')
    rows = call({'find': 'print speed'})['results']
    speed = next((r for r in rows if r['key'] == 'speed_print'), None)
    assert speed and speed['level'] == 'printer' and speed['label'] == 'Print Speed' and 'value' in speed and not speed.get('locked'), rows
    layer = next((r for r in call({'find': 'layer height'})['results'] if r['key'] == 'layer_height'), None)
    assert layer and "Per project, on the printer's page" in str(layer.get('locked')), layer
    rows = call({'find': 'temperature', 'material': 'PETG'})['results']
    assert any(r['level'] == 'material' and r['material'] == 'PETG' for r in rows), rows


@case("T8 a printer setting: changed, refused in the page's words where it lives elsewhere, given back with null")
def t8():
    out = tool('Lower the print speed on the bench to 150 mm/s.')({'printerSettings': {'speed_print': 150}})
    assert any(r.get('key') == 'speed_print' for r in out['changed']), out
    said = refused(tool('Set the layer height to 0.3 mm on the bench.'), {'printerSettings': {'layer_height': 0.3}})
    p = printer()
    assert said == page_says(W.printer_settings_action, dict(id=p['id'], version=p['version'], changes={'layer_height': 0.3})), said
    out = tool('Give the bench its own print speed back.')({'printerSettings': {'speed_print': None}})
    assert not any(r.get('key') == 'speed_print' for r in out['changed']), out


@case("T9 the project's settings: supports and bed adhesion kept, null clears one, a bad option refused in the page's words")
def t9():
    call = tool('Print the shell with supports everywhere, a brim and 15 % infill.')
    out = call({'settings': {'infill_sparse_density': 15, 'support_enable': True, 'support_type': 'everywhere', 'adhesion_type': 'brim'}})
    assert out['settings'] == {'infill_sparse_density': 15, 'support_enable': True, 'support_type': 'everywhere', 'adhesion_type': 'brim'}, out['settings']
    assert call({'settings': {'infill_sparse_density': None}})['settings'] == {'support_enable': True, 'support_type': 'everywhere', 'adhesion_type': 'brim'}
    # (20 Dec, the review) a material's own settings, per material: another material's kept, null clears one, a material null all of its own;
    # at the project's level refused
    # (the second review) by the printer's own type ('petg' is PETG), a type it lacks refused, "materials": null clears them all
    out = call({'settings': {'materials': {'PLA': {'material_print_temperature': 205}, 'petg': {'material_print_temperature': 235}}}})
    assert out['settings'].get('materials') == {'PLA': {'material_print_temperature': 205}, 'PETG': {'material_print_temperature': 235}}, out['settings']
    out = call({'settings': {'materials': {'PLA': {'material_print_temperature': None}}}})
    assert out['settings'].get('materials') == {'PETG': {'material_print_temperature': 235}}, out['settings']
    assert 'materials' not in call({'settings': {'materials': {'PETG': None}}})['settings']
    refused(call, {'settings': {'materials': {'ABS': {'material_print_temperature': 240}}}}, 'has no ABS')
    call({'settings': {'materials': {'PLA': {'material_print_temperature': 205}, 'PETG': {'material_print_temperature': 235}}}})
    assert 'materials' not in call({'settings': {'materials': None}})['settings']
    refused(call, {'settings': {'material_print_temperature': 205}}, 'set per material')
    # (the third review) one kept for a material the printer lost: cleared by null, never changed
    call({'settings': {'materials': {'PLA-CF': {'material_print_temperature': 225}}}})
    p = printer()
    with P.database() as db:
        W.setup(db, 'material', dict(op='remove', material=next(m['id'] for m in p['materials'] if m['type'] == 'PLA-CF'), id=p['id'], version=p['version']))
        db.commit()
    refused(call, {'settings': {'materials': {'PLA-CF': {'material_print_temperature': 230}}}}, 'has no PLA-CF')
    assert 'materials' not in call({'settings': {'materials': {'PLA-CF': None}}})['settings']
    tool('Add PLA-CF to the bench.')({'material': {'type': 'PLA-CF', 'add': 'PLA-CF'}})          # (back, as T5 left it)
    # (the fourth review) what the workshop says of a value saved reaches the chat too, as the page shows it under its row
    out = call({'settings': {'speed_print': 200}})          # (each by its key: the usual range's own words name none)
    assert any(w.startswith('speed_print: ') and 'usual range' in w for w in out.get('warnings') or []), out.get('warnings')
    assert 'warnings' not in call({'settings': {'speed_print': None}})
    out = call({'settings': {'materials': {'PETG': {'material_print_temperature': 290}}}})          # (a material's: named with it)
    assert any(w.startswith('PETG material_print_temperature: ') and 'usual range' in w for w in out.get('warnings') or []), out.get('warnings')
    assert 'warnings' not in call({'settings': {'materials': {'PETG': None}}})
    # (the fifth review) a setting of the whole project is never a material's own
    refused(call, {'settings': {'materials': {'PETG': {'speed_print': 40}}}}, 'not per material')
    said = refused(call, {'settings': {'adhesion_type': 'glue'}})
    with P.database() as db:
        state, items, _ = W.prepare(db, S['pid'], None, 'mine')
        try:
            W.change(db, S['pid'], 'settings', dict(version=state['version'], settings=dict(state['settings'], adhesion_type='glue')), state, items)
        except ValueError as exc:
            assert str(exc) == said, (str(exc), said)
        else:
            raise AssertionError('the printer page took adhesion glue')


@case("T10 a blocked bed's slice says why; once its values are confirmed it slices through the mock slicer")
def t10():
    call = tool('Print the bracket in PLA-CF.')
    call({'plan': {'components': ['Bracket'], 'printer': 'Bench'}})
    bed = on_bed(call({'part': 'Bracket', 'material': 'pla cf'}))['Bracket']          # (its type spelled with a space: PLA-CF, never PLA)
    assert bed['material'] == 'PLA-CF' and bed.get('sliceBlock'), bed
    refused(call, {'slice': bed['bed']}, bed['sliceBlock'])
    out = tool('Use these values for pla cf.')({'material': {'type': 'PLA-CF', 'checked': True}})
    assert not {m['type']: m for m in out['materials']}['PLA-CF']['why'], out['materials']
    out = call({'slice': bed['bed']})
    assert out['sliced']['state'] == 'ready', out['sliced']
    sliced = on_bed(out)['Bracket']          # (its material line and its sliced file's own figures, side by side)
    assert sliced['materialLine'].startswith('PLA-CF · ') and sliced.get('printTime') and 'm' in str(sliced.get('filament')), sliced


@case('T11 a hand-set slicer profile is named on its bed; its material\'s own settings kept or removed, never new')
def t11():
    call = tool('Print PLA at 205 °C with 95 % flow.')
    call({'settings': {'materials': {'PLA': {'material_print_temperature': 205, 'material_flow': 95}}}})
    p = printer()
    with P.database() as db:          # (the page's save: each type with its hand-set profile id, PLA's set by hand)
        W.setup(db, 'machine', dict(id=p['id'], version=p['version'], name=p['name'], url='', key=None, driver=p['driver'], volume=p['volume'],
                                    nozzle=p['nozzle'], clearance=p['clearance'], origin=p['origin'], series=p.get('series', ''), model=p.get('model', ''),
                                    profiles={m['type']: 'hand-pla' if m['type'] == 'PLA' else (m.get('profile') or '') for m in p['materials']}))
    out = tool('Print the bracket as designed.')({'part': 'Bracket', 'material': ''})
    assert on_bed(out)['Bracket']['materialLine'] == 'PLA · profile hand-pla', on_bed(out)['Bracket']
    # (20 Dec, the third and fourth reviews) its profile set by hand gives all its values: one kept can be removed, a new or changed one refused
    out = call({'settings': {'materials': {'PLA': {'material_flow': None}}}})
    assert out['settings'].get('materials') == {'PLA': {'material_print_temperature': 205}}, out['settings']
    refused(call, {'settings': {'materials': {'PLA': {'material_print_temperature': 210}}}}, 'profile set by hand')
    assert 'materials' not in call({'settings': {'materials': {'PLA': None}}})['settings']


S['server'].shutdown()
if OWN:
    shutil.rmtree(OWN, ignore_errors=True)
print('print tool materials: %d of 11 cases passed' % (11 - len(failed)))
sys.exit(1 if failed else 0)
