"""Plan real CAD meshes on a project-owned build envelope with no equipment connection."""
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def run():
    import cad_history as cad
    import planning_printer as planning
    import project_chat
    import projects
    import workshop

    projects.initialize()
    brief='Limit the component to 100 × 35 × 20 mm. My printer bed is 15 × 15 × 15 cm with a 0.4 mm nozzle and PETG.'
    with projects.database() as db:
        workshop.schema(db)
        pid=projects.create(db,'Bed preview')
        other=projects.create(db,'Other fixture')
        entry=projects.uid()
        projects.entry(db,pid,entry,'note',brief)
        definition=dict(name='Coupon',tip=1,features=[dict(id='blank',type='block',args=dict(width=100,depth=35,height=20))],
                        manufacturing=dict(material='PETG',process='FDM',print=dict(face='-Z',preset='Functional',reason='On the flat base.')))
        rev=cad.commit(db,pid,dict(base=0,component='coupon',message='Coupon',definition=definition),'Test')
        rev=cad.commit(db,pid,dict(base=rev,component='second',message='Second coupon',definition=dict(name='Second',instanceOf='coupon',placement={'origin':[0,45,0]})),'Test')
        db.commit()
        state,items,machine=workshop.prepare(db,pid,rev,'mine')
        declared=state['planningPrinter']
        assert declared==dict(volume=[150.,150.,150.],nozzle=.4,materials=['PETG'],clearance=3.,source='brief',sourceId=entry)
        assert not state['enabled'] and not state['canSlice'] and not state['printers'] and machine is None
        assert state['planningOnly'] and len(state['beds'])==1 and len(state['beds'][0]['placed'])==2
        assert workshop.beds.stl(db,items,state['beds'][0])
        assert not planning.read(db,other)[1] and 'planningPrinter' not in workshop.builder_context(db,other)
        with patch.object(workshop,'enabled_engine',side_effect=AssertionError('Accessed Cura in preview')):
            try:
                workshop.slice_bed(db,pid,{},state,items,machine)
            except ValueError as exc:
                assert 'workshop printer' in str(exc)
            else:
                raise AssertionError('Planning preview attempted real slicing.')
        # An owner override is project local and optimistic; it does not register a network device.
        planning.save(db,other,dict(version=0,volume=[150,150,150],nozzle=.4,materials=[],clearance=3))
        other_rev=cad.commit(db,other,dict(base=0,component='coupon',message='Coupon',definition=definition),'Test')
        preview,actual,equipment=workshop.prepare(db,other,other_rev,'mine')
        assert preview['planningOnly'] and not preview['canSlice'] and equipment is None
        bed,=preview['beds'];assert bed['material']=='PETG' and 'Confirm PETG' in bed['materialCheck']
        workshop.archive_bed(db,other,preview,equipment,bed)
        export=workshop.exported_bed(db,other,other_rev,'mine',bed['stamp'])
        assert export['purpose']=='Planning' and export['profile'] is None and export['materialCheck']==bed['materialCheck']
        assert preview['planningPrinter']['materials']==[]
        manual=dict(version=0,volume=[90,90,90],materials=['PLA'],nozzle=.6,clearance=5)
        planning.save(db,pid,manual)
        state,_,_=workshop.prepare(db,pid,rev,'mine')
        assert not state['beds'] and all(row['reason']=='Filament unavailable' for row in state['rows'])
        try:
            planning.save(db,pid,manual)
        except projects.Conflict:
            pass
        else:
            raise AssertionError('A concurrent edit silently overwrote the project bed.')
        planning.save(db,pid,dict(version=1,reset=True))
        assert not workshop.machines(db) and planning.read(db,pid)[1]==declared
    for provider in ('codex','claude'):
        tool=next(t for t in project_chat.project_tools(pid,101,provider) if t.name=='print_plan')
        receipt=asyncio.run(tool.handler({'revision':rev}))
        plan=json.loads(receipt['content'][0]['text'])
        assert plan['planningOnly'] and {x['id'] for x in plan['beds'][0]['placed']}=={'coupon','second'}
    described=planning.read_text('I have a 180 × 180 × 180 mm PETG printer with a 0.4 mm nozzle.')
    assert described['volume']==[180.]*3 and described['materials']==['PETG']
    # A queued owner correction must not silently resize an ongoing generator's bed.
    import project_queue
    with projects.database() as db:
        first,_=project_queue.enqueue(db,pid,'Prepare my files.','fixture-printer-one')
        before=planning.read(db,pid)[1]
        next_turn,_=project_queue.enqueue(db,pid,'My replacement printer bed is 80 × 80 × 80 mm. Its nozzle is 0.6 mm. It supports PLA.','fixture-printer-two')
        assert planning.read(db,pid)[1]['materials']==['PLA']
    for turn,expected,has_bed in ((first,before['volume'],True),(next_turn,[80.,80.,80.],False)):
        plan_tool=next(t for t in project_chat.project_tools(pid,turn,'codex') if t.name=='print_plan')
        receipt=asyncio.run(plan_tool.handler({'revision':rev}))
        plan=json.loads(receipt['content'][0]['text'])
        assert plan['planningPrinter']['volume']==expected and bool(plan['beds'])==has_bed
    assert planning.read_text('A box 123 × 45 × 6 mm of PETG.') is None
    assert planning.read_text('I might buy a 150 × 150 × 150 mm printer with a 0.4 mm nozzle and PETG.') is None
    assert planning.read_text('My 6 x 6 x 6 inch printer uses a 0.5 mm nozzle and PLA-CF.')['volume']==[152.4]*3
    product=planning.read_text('Make me a 40 × 30 × 20 mm box on my PETG printer with a 0.4 mm nozzle.')
    assert product['volume']==[None]*3 and product['materials']==['PETG'] and product['nozzle']==.4
    partial=planning.read_text('My printer bed is 120 × 90 mm. Make the tray out of ABS.')
    assert partial['volume']==[120.,90.,None] and partial['nozzle'] is None and partial['materials']==[]
    assert planning.capability(partial) is None
    limited=planning.read_text('My 150 × 150 × 150 mm printer uses a 0.4 mm nozzle and I want a box made from ABS.')
    assert limited['volume']==[150]*3 and limited['nozzle']==.4 and limited['materials']==[]
    complete=planning.read_text('My printer bed measures 15 × 15 × 15 cm. Its nozzle is 0.4 mm. It supports PETG.')
    assert complete['nozzle']==.4 and complete['materials']==['PETG'] and complete['volume']==[150.]*3
    with projects.database() as db:
        planning.save(db,pid,dict(version=2,volume=partial['volume'],nozzle=None,materials=[],clearance=3))
        state,_,machine=workshop.prepare(db,pid,rev,'mine')
        assert state['planningOnly'] and not state['beds'] and machine is None
        assert all('build volume and filaments' in r['reason'] for r in state['rows'])
        planning.save(db,pid,dict(version=3,reset=True))
    print('Local profiles, actual shared CAD placement, both generator tools, isolation and disabled machine dispatch passed.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA']=tmp
        os.environ['BOARD_WORK_EVENTS']=str(Path(tmp)/'events.jsonl')
        run()
