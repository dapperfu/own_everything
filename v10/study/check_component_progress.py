"""(11 Dec) Each component's real-life progress and a project's own manufacturing methods, on a temporary data folder (never the live data):
statuses and their history, stale writes refused, an order's supplier and dates, needed clears an order, the hooks only move a part forward (a quote,
a print job sent to a printer and the printer reporting it complete), the agents' command (log.py progress / method), the methods as data (the
builder's from methods.json, a project's own added, a machine added and removed, the words that find its components; 14 Dec: any method turned off
and on again, by the page's switch, the agent's tool and command, the agent told which are off; the switch the one record: CNC milling's is the
project's milling, the board's stays off, a method switched off is not one of the owner's processes), and the PCB facts of the
supplier directory (JLCPCB and PCBWay: layers, trace and space, drills, finishes and what an order needs, each with its source page and date).
  python3 v10/study/check_component_progress.py"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

WORK = Path(__file__).resolve().parents[1] / 'work'
sys.path.insert(0, str(WORK))


def run(tmp):
    import component_progress as C
    import manufacturers as M
    import projects as P
    import workshop as W
    P.initialize()
    with P.database() as db:
        pid = P.create(db, 'Progress check', 'claude')
        db.commit()
        # statuses, history, stale writes, the order's details
        assert [s['id'] for s in C.statuses()] == ['needed', 'quoted', 'ordered', 'making', 'made', 'stock', 'fitted']
        saved = C.set_status(db, pid, ['a', 'b'], 'ordered', supplier='JLCPCB', expected='2099-01-02', by='owner')
        assert saved['a']['status'] == 'ordered' and saved['a']['supplier'] == 'JLCPCB' and saved['a']['orderDate'] and saved['a']['expected'] == '2099-01-02'
        assert saved['a']['history'][-1]['by'] == 'owner' and saved['a']['version'] == 1
        for bad in (dict(status='lost'), dict(status='ordered', expected='2000-01-01'), dict(status='made', expected='2099-01-01'),
                    dict(status='needed', supplier='X')):
            try:
                C.set_status(db, pid, ['a'], **bad)
            except ValueError:
                continue
            raise AssertionError('accepted ' + repr(bad))
        try:
            C.set_status(db, pid, ['a'], 'made', version=7)
            raise AssertionError('a stale write went through')
        except P.Conflict:
            pass
        C.set_status(db, pid, ['a'], 'made', version=1)
        assert C.records(db, pid)['a']['supplier'] == 'JLCPCB', 'received keeps who it came from'
        C.set_status(db, pid, ['b'], 'needed')
        assert 'supplier' not in C.records(db, pid)['b'] and 'orderDate' not in C.records(db, pid)['b'], 'back to needed: the order is gone'
        # the hooks move a part forward only
        C.quoted(db, pid, 'b', 'PCBWay')
        assert C.records(db, pid)['b']['status'] == 'quoted' and C.records(db, pid)['b']['history'][-1]['note'] == 'Quote from PCBWay'
        C.quoted(db, pid, 'a', 'PCBWay')
        assert C.records(db, pid)['a']['status'] == 'made', 'a quote never moves a received part back'
        C.set_status(db, pid, ['c'], 'fitted')
        W.schema(db)
        db.execute("INSERT INTO workshop_job VALUES('job1',?,1,'stamp1','printer1',0,'','','sent','',0)", (pid,))
        state = dict(beds=[dict(stamp='stamp1', placed=[dict(id='d'), dict(id='e'), dict(id='c')])])
        C.printer_hook(db, pid, dict(id='job1', command='print'), state, {'ok': True})
        have = C.records(db, pid)
        assert have['d']['status'] == have['e']['status'] == 'making' and have['d']['by'] == 'printer', 'a sent job: its parts printing'
        assert have['c']['status'] == 'fitted', 'a fitted part stays fitted'
        C.printer_hook(db, pid, dict(id='job1', command='status'), state, dict(state='printing', file='oe-other.gcode'))
        assert C.records(db, pid)['d']['status'] == 'making', 'another file on the printer changes nothing'
        C.printer_hook(db, pid, dict(id='job1', command='status'), state, dict(state='complete', file='oe-job1.gcode'))
        assert C.records(db, pid)['d']['status'] == C.records(db, pid)['e']['status'] == 'made', 'the printer reports the file complete: printed'
        assert db.execute("SELECT state FROM component_progress_job WHERE job='job1'").fetchone()[0] == 'printed'
        # the HTTP action
        out = C.http(db, pid, dict(components=['f'], status='stock'))
        assert out['records']['f']['status'] == 'stock' and C.http(db, pid)['records']['f']['by'] == 'owner'
        # the methods are data, a project adds its own
        assert [m['id'] for m in M.METHODS] == ['printing', 'laser', 'bend', 'cnc', 'pcb'] and M.PROCESSES == ('laser', 'bend', 'cnc', 'pcb')
        assert M.route('2-layer PCB, ENIG') == 'pcb' and M.route('PCBWay laser cut') == 'laser' and M.route('printed circuit board') == 'pcb'
        listed = M.save_method(db, pid, dict(version=0, add=dict(name='Waterjet cutting', makes='Thick plate', madeAt='suppliers', makers='Local jet, Hall 2')))
        own = next(m for m in listed['methods'] if m.get('own'))
        assert own['match'] == ['Waterjet'] and [k['name'] for k in own['makers']] == ['Local jet', 'Hall 2'] and own['id'].startswith('m-waterjet-cutting-')
        assert M.method_router(own)('waterjet cut 12 mm') == own['id'] and M.method_router(own)('laser cut') == ''
        for bad in (dict(add=dict(name='PCB')), dict(add=dict(name='Sanding', madeAt='elsewhere')), dict(remove='m-none')):
            try:
                M.save_method(db, pid, dict(version=listed['version'], **bad))
            except ValueError:
                continue
            raise AssertionError('accepted ' + repr(bad))
        # (14 Dec) an on-off switch per method, all on by default, the agent can turn them too: any
        # method off and on again (the builder's, a project's own; never All components), its version as the rest, the agent told which are off
        assert listed['off'] == [] and M.context(db, pid)['methods']['off'] == [], 'all on by default'
        v = listed['version']
        listed = M.save_method(db, pid, dict(version=v, off='laser'))
        assert listed['off'] == ['laser'] and listed['version'] == v + 1, listed['off']
        assert M.save_method(db, pid, dict(version=v, off='laser'))['version'] == v + 1, 'off already: nothing saved, nothing refused'
        listed = M.save_method(db, pid, dict(version=listed['version'], off=own['id']))
        context = M.context(db, pid)['methods']
        assert listed['off'] == context['off'] == ['laser', own['id']], context
        assert context['rule'] == 'Design only with the methods that are on. When the owner says to use only some methods, turn the others off.'
        for bad in (dict(off='all'), dict(off='m-none'), dict(on='lasers'), dict(off='laser', on='pcb'), dict(off=['laser'])):
            try:
                M.save_method(db, pid, dict(version=listed['version'], **bad))
            except ValueError:
                continue
            raise AssertionError('accepted ' + repr(bad))
        try:
            M.save_method(db, pid, dict(version=v, on='laser'))
            raise AssertionError('a stale switch went through')
        except P.Conflict:
            pass
        listed = M.save_method(db, pid, dict(version=listed['version'], on='laser'))
        assert listed['off'] == [own['id']]
        listed = M.save_method(db, pid, dict(version=listed['version'], method=own['id'], addMaker=dict(name='Third', url='https://example.com')))
        assert listed['off'] == [own['id']], 'another change keeps what is off'
        maker = next(m for m in listed['methods'] if m.get('own'))['makers'][-1]
        choice = M.save_choice(db, pid, dict(process=own['id'], provider=maker['id'], version=0))
        assert choice['provider'] == maker['id'], 'a machine or supplier of the project\'s own method is picked like a supplier'
        listed = M.save_method(db, pid, dict(version=listed['version'], method=own['id'], removeMaker=maker['id']))
        listed = M.save_method(db, pid, dict(version=listed['version'], remove=own['id']))
        assert not any(m.get('own') for m in listed['methods'])
        assert listed['off'] == [] and json.loads(db.execute("SELECT data FROM workshop_config WHERE id=?", ('methods/' + pid,)).fetchone()[0])['off'] == [], \
            'a removed method leaves nothing behind'
        switch_is_one_record(db, pid)
    # the agents' command: the same records
    env = dict(os.environ, BOARD_WORK_DATA=tmp)
    out = subprocess.run([sys.executable, str(WORK / 'log.py'), 'progress', pid, 'g', '--status', 'ordered', '--supplier', 'PCBWay', '--expected', '2099-02-03',
                          '--by', 'check agent'], env=env, capture_output=True, text=True, check=True)
    assert json.loads(out.stdout)['g']['expected'] == '2099-02-03'
    out = subprocess.run([sys.executable, str(WORK / 'log.py'), 'method', pid, 'add', 'Anodizing', '--made-at', 'suppliers', '--match', 'anodize, anodized'],
                         env=env, capture_output=True, text=True, check=True)
    assert any(m['name'] == 'Anodizing' and m['match'] == ['anodize', 'anodized'] for m in json.loads(out.stdout)['methods'])
    out = subprocess.run([sys.executable, str(WORK / 'log.py'), 'method', pid, 'off', 'cnc'], env=env, capture_output=True, text=True, check=True)
    assert json.loads(out.stdout)['off'] == ['cnc'], 'the agents\' command turns a method off'
    # (14 Dec) the project agent's tool: a method off and on, as the page's switch
    import asyncio
    import project_chat
    tool = next(t for t in project_chat.project_tools(pid, 0, 'claude') if t.name == 'manufacturing_method')
    call = lambda request: json.loads(asyncio.run(tool.handler(dict(json=json.dumps(request))))['content'][0]['text'])
    assert call({'off': 'pcb'})['off'] == ['cnc', 'pcb'] and call({})['off'] == ['cnc', 'pcb']
    assert call({'on': 'cnc'})['off'] == ['pcb'] and call({'on': 'pcb'})['off'] == []
    assert '{"off":"<id>"}' in tool.description and '{"on":"<id>"}' in tool.description
    with P.database() as db:
        assert C.records(db, pid)['g']['by'] == 'check agent'
    # the PCB facts of the directory, each from the supplier's own pages
    pcb = {p['id']: next(c for c in p['capabilities'] if c['process'] == 'pcb') for p in M.directory() if any(c['process'] == 'pcb' for c in p['capabilities'])}
    assert set(pcb) == {'jlcpcb', 'pcbway'}, pcb.keys()
    for sid, cap in pcb.items():
        shop = next(p for p in M.directory() if p['id'] == sid)
        facts = M.pcb_facts(shop, cap)
        assert facts['pcb']['layers'][0] == 1 and facts['pcb']['minTraceMm'] > 0 and facts['pcb']['finishes'] and facts['pcb']['url'].startswith('https://')
        names = ' '.join(f['file'] for f in facts['orderFiles'])
        assert 'Gerber' in names and 'rill' in names and 'BOM' in names and any(f['assembly'] for f in facts['orderFiles'])
        assert all(f['url'].split('/')[2].endswith(sid.replace('jlcpcb', 'jlcpcb.com').replace('pcbway', 'pcbway.com')) for f in facts['orderFiles']), 'the supplier\'s own pages'
    import supplier_catalog as S          # (12 Dec) JLCPCB's provider.json in the supplier catalog in use: v10/manufacturing/providers/ went on 11 Dec
    broken = json.loads(next(p for p in S.addon_files('provider.json') if p.parent.name == 'jlcpcb').read_text())
    broken['capabilities'][0]['pcb']['layers'] = [4, 2]
    try:
        M.validate(broken)
        raise AssertionError('a reversed layer range went through')
    except ValueError:
        pass
    printers(pid)


def switch_is_one_record(db, pid):
    """(14 Dec: never two switches for one thing in different places) the switch is the one record of a method being off: CNC
    milling's is the project's milling (its policy, its suppliers' issues, the agent's context; a policy posted with milling switches it, the rules
    dialog's save without it leaves it; a 'No CNC milling' saved before the switch reads off until switched on); the folding board's CNC milling is
    off (its V9 rule) and refused on; a method switched off is not one of the owner's processes (project_rules.allowed: the done gate, the concepts,
    the reviewer) until the owner chooses a concept made by it."""
    import manufacturers as M
    import project_rules as R
    import projects as P
    import workshop as W
    listed = M.save_method(db, pid, dict(version=M.methods(db, pid)['version'], off='cnc'))
    policy = M.fabrication_policy(db, pid)
    assert listed['off'] == ['cnc'] and policy['milling'] is False and policy['finishBores'] is True, policy
    assert M.policy_issues(policy, 'cnc') == ['This project excludes CNC milling.'], 'its suppliers\' issues'
    assert M.context(db, pid)['fabrication']['milling'] is False and M.context(db, pid)['methods']['off'] == ['cnc'], 'the agent: one answer'
    policy = M.save_policy(db, pid, dict(version=policy['version'], finishBores=False))
    assert policy['milling'] is False and policy['finishBores'] is False and M.methods(db, pid)['off'] == ['cnc'], 'the rules dialog\'s save leaves the switch'
    policy = M.save_policy(db, pid, dict(version=policy['version'], milling=True, finishBores=True))
    assert policy['milling'] is True and M.methods(db, pid)['off'] == [], 'a policy posted with milling switches CNC milling on'
    policy = M.save_policy(db, pid, dict(version=policy['version'], milling=False, finishBores=True))
    assert policy['milling'] is False and M.methods(db, pid)['off'] == ['cnc'], 'and off'
    for bad in (dict(version=policy['version'], milling=False), dict(version=policy['version'], finishBores='no'), dict(version=policy['version'], finishBores=True, cnc=False)):
        try:
            M.save_policy(db, pid, bad)
            raise AssertionError('accepted ' + repr(bad))
        except ValueError:
            pass
    listed = M.save_method(db, pid, dict(version=M.methods(db, pid)['version'], on='cnc'))
    assert listed['off'] == [] and M.fabrication_policy(db, pid)['milling'] is True
    W.save(db, 'fabrication/' + pid, M.fabrication_policy(db, pid)['version'], dict(milling=False, finishBores=True))          # (saved before the switch)
    assert M.methods(db, pid)['off'] == ['cnc'] and M.fabrication_policy(db, pid)['milling'] is False, 'an earlier No CNC milling reads off'
    M.save_policy(db, pid, dict(version=M.fabrication_policy(db, pid)['version'], finishBores=True))
    assert M.methods(db, pid)['off'] == ['cnc'], 'a rules save keeps it'
    listed = M.save_method(db, pid, dict(version=M.methods(db, pid)['version'], on='cnc'))
    assert listed['off'] == [] and M.fabrication_policy(db, pid)['milling'] is True and 'milling' not in W.config(db, 'fabrication/' + pid, {})[1], 'switched on: gone'
    board = M.methods(db, P.BOARD)
    assert board['off'] == ['cnc'] and M.fabrication_policy(db, P.BOARD)['milling'] is False, 'the board: CNC milling off, as its V9 rule'
    try:
        M.save_method(db, P.BOARD, dict(version=board['version'], on='cnc'))
        raise AssertionError('the board\'s CNC milling was switched on')
    except ValueError as exc:
        assert str(exc) == 'The board requirements are maintained with its engineering source.', exc
    assert M.save_method(db, P.BOARD, dict(version=board['version'], off='cnc')) == board, 'off already: nothing saved'
    # a method switched off is not one of the owner's processes; the owner choosing a concept made by it switches it on
    R.grant(db, pid, 'laser', 'the owner chose "Laser-cut plate"')
    assert 'laser' in R.allowed(db, pid)['processes']
    M.save_method(db, pid, dict(version=M.methods(db, pid)['version'], off='laser'))
    permitted = R.allowed(db, pid)
    assert 'laser' not in permitted['processes'] and permitted['known'], permitted
    plate = dict(parts=dict(plate=dict(name='Plate', role='made', tip=1, manufacturing=dict(process='Laser cutting'))))
    rows = R.process_misuse(plate, permitted)
    assert len(rows) == 1 and rows[0].startswith('plate: laser, plasma or waterjet cutting is switched off for this project'), rows
    R.grant(db, pid, 'laser', 'the owner chose "Laser-cut plate"')
    assert M.methods(db, pid)['off'] == [] and 'laser' in R.allowed(db, pid)['processes'] and not R.process_misuse(plate, R.allowed(db, pid)), 'the owner\'s choice: on'
    db.execute('DELETE FROM allowed_process WHERE project=?', (pid,))
    db.commit()


def printers(pid):
    """(A9) A printer of a known series added while it is off (waiting, with what to try), then coming online (named from its bed size, its
    volume, nozzle and heaters filled in, the owner's later edits kept), found on the network, and a job's progress read from it (mock Moonraker)."""
    import socket
    import component_progress as C
    import print_devices as dev
    import projects as P
    import workshop as W
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import mock_moonraker
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    port = s.getsockname()[1]
    s.close()                                                            # a free port: nothing answers there yet
    base = dict(name='Workshop K2', driver='moonraker', url='127.0.0.1:%d' % port, key=None, volume=[220, 220, 250], nozzle=0.4, clearance=5,
                origin='corner', profiles={'PLA': ''}, series='creality-k2', model='', version=0)
    with P.database() as db:
        W.schema(db)
        off = W.connect(db, dict(base))
        r = off['result']
        mid = r['id']
        assert not r['ok'] and r['reason'].startswith('No printer answered at 127.0.0.1') and not r['tips'], r          # (14 Dec: one short line, no tips)
        rec = next(p for p in off['printers'] if p['id'] == mid)
        assert rec['waiting'] and rec['series'] == 'creality-k2' and rec['seriesName'] == 'Creality K2 series', rec
        server, state = mock_moonraker.serve(port)
        try:
            on = W.connect(db, dict(base, id=mid, version=rec['version']))
            r = on['result']
            assert r['ok'] and r['first'] and r['found']['model'] == 'K2 SE' and r['found']['maxNozzleC'] == 300 and r['found']['hostname'] == 'k2-mock', r
            rec = next(p for p in on['printers'] if p['id'] == mid)
            assert not rec['waiting'] and rec['model'] == 'K2 SE' and rec['volume'] == [220, 215, 245], rec
            assert rec['maker']['materials'] == ['PLA', 'PETG', 'TPU 95A', 'PLA-CF'] and rec['maker']['source']['url'].startswith('https://www.creality.com/'), rec
            again = W.connect(db, dict(base, id=mid, version=rec['version'], volume=[210, 205, 240], model='My K2'))
            rec = next(p for p in again['printers'] if p['id'] == mid)
            assert again['result']['ok'] and rec['volume'] == [210, 205, 240] and rec['model'] == 'My K2', 'the owner\'s edits are kept: ' + repr(rec)
            # (13 Dec, NEXT 5.10) found where this run's mock K2 answers: a scratch dashboard (BOARD_PRINTER_DISCOVERY) looks on
            # BOARD_MOCK_PRINTER_PORT instead of 4408, so two runs at once never find each other's; the live dashboard (no BOARD_PRINTER_DISCOVERY)
            # never reads it
            os.environ.pop('BOARD_PRINTER_DISCOVERY', None)
            os.environ['BOARD_MOCK_PRINTER_PORT'] = str(port)
            assert dev.look_ports(dev.series('creality-k2')) == [4408, 7125], 'the live dashboard looks on the K2\'s own ports'
            os.environ['BOARD_PRINTER_DISCOVERY'] = '127.0.0.1'
            try:
                seen = dev.discover('creality-k2')
            finally:
                os.environ.pop('BOARD_MOCK_PRINTER_PORT', None)
            assert seen['ports'] == [port, 7125], seen
            assert [(f['url'], f['hostname'], f['state']) for f in seen['found']] == [('127.0.0.1:%d' % port, 'k2-mock', 'ready')], seen
            # a job sent to it: its bed's parts printing; the printer reporting the file complete: printed, by itself
            db.execute("INSERT INTO workshop_job VALUES('job2',?,1,'stamp2',?,0,'','','sent','',0)", (pid, mid))
            C.printer_hook(db, pid, dict(id='job2', command='print'), dict(beds=[dict(stamp='stamp2', placed=[dict(id='k1'), dict(id='k2')])]), {'ok': True})
            assert C.records(db, pid)['k1']['status'] == 'making'
            state.update(print='complete', file='oe-job2.gcode', progress=1.0)
            C._WATCHED.clear()
            C.watch(pid)
            for _ in range(50):
                if C.records(db, pid)['k1']['status'] == 'made':
                    break
                time.sleep(0.1)
            assert C.records(db, pid)['k1']['status'] == C.records(db, pid)['k2']['status'] == 'made', C.records(db, pid)['k1']
        finally:
            server.shutdown()
        # a scratch dashboard never asks a printer on the network for a job's progress (component_progress skips what may_read refuses)
        asked, real_telemetry, real_find = [], dev.telemetry, W.find_machine
        dev.telemetry = lambda machine, **kw: asked.append(machine['url'])
        W.find_machine = lambda db_, mid_: dict(id=mid_, url='192.0.2.10:4408', driver='moonraker')
        try:
            os.environ['BOARD_PRINTER_DISCOVERY'] = '127.0.0.1'
            C._ask_printers(pid, [('job-net', mid)])
            assert not asked, 'a scratch dashboard asked a printer on the network: %s' % asked
        finally:
            dev.telemetry, W.find_machine = real_telemetry, real_find
        # its slicer profile from a .3mf: OrcaSlicer or Creality Print (Metadata/project_settings.config) and Cura (Cura/ stacks)
        orca = threemf({'Metadata/project_settings.config': json.dumps(dict(printable_area=['0x0', '220x0', '220x215', '0x215'], printable_height='245',
                        nozzle_diameter=['0.4'], layer_height='0.2', filament_type=['PLA', 'PETG'], print_settings_id='0.20mm Standard @Creality K2 SE')),
                        '3D/3dmodel.model': '<model><metadata name="Application">CrealityPrint-6.0</metadata></model>'})
        prof = W.read_3mf_profile(orca)
        assert prof == dict(app='Creality Print', name='0.20mm Standard @Creality K2 SE', volume=[220.0, 215.0, 245.0], nozzle=0.4, layerHeight=0.2,
                            materials=['PLA', 'PETG']), prof
        cura = threemf({'Cura/K2 SE.global.cfg': '[general]\nname = K2 SE fine\n[values]\nlayer_height = 0.12\n',
                        'Cura/K2 SE_settings.inst.cfg': '[values]\nmachine_width = 220\nmachine_depth = 215\nmachine_height = 245\nmachine_nozzle_size = 0.4\n'})
        assert W.read_3mf_profile(cura)['volume'] == [220.0, 215.0, 245.0] and W.read_3mf_profile(cura)['app'] == 'Cura'
        try:
            W.read_3mf_profile(threemf({'3D/3dmodel.model': '<model/>'}))
            raise AssertionError('a project with no slicer settings went through')
        except ValueError:
            pass
        rec = next(p for p in W.workshop_state(db)['printers'] if p['id'] == mid)
        out = W.import_printer_profile(db, mid, rec['version'], orca)
        rec = next(p for p in out['printers'] if p['id'] == mid)
        assert rec['volume'] == [220, 215, 245] and set(rec['profiles']) >= {'PLA', 'PETG'} and rec['slicerProfile']['app'] == 'Creality Print', rec


def threemf(files):
    import io
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, 'w') as z:
        for name, text in files.items():
            z.writestr(name, text)
    return buf.getvalue()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA'] = tmp
        run(tmp)
    print('PASS component progress (statuses, history, stale writes, orders, the quote and printer hooks, the agents\' command), the methods as data (any one off and on again: the page, the agent\'s tool and command, its context; the switch the one record: CNC milling\'s policy, the board, the owner\'s processes), PCB facts, a printer added while off then connected and found (mock Moonraker), a job printed by itself.')
