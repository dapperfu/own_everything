"""Exercise a second project through a hole, chamfer, driven pin, rollback and physical insertion."""
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def check_reviewed_paths(db, pid, rid, folder, guides, cad):
    _, doc = cad.rev(db, pid, rid)
    parts = doc['parts']
    base = dict(parts=['fixture'], context=[], mode='place', instruction='Support the fixture.', camera=[30,25])
    # The seated pin clears the bore, but the second route crosses the fixture halfway along.
    clear = [[30,0,30],[0,0,30],[0,0,0]]
    blocked = [[30,0,30],[30,0,4],[0,0,4],[0,0,0]]
    insert = dict(parts=['pin'], context=['fixture'], mode='slide',
                  instruction='Insert the pin.', camera=[30,25])
    receipt = dict(project=pid, revision=rid, meshes={k:c['mesh'] for k,c in parts.items()},
                   chapters=[dict(station='fixture', title='Install the pin', steps=[base,insert])])
    for features in (True, False):
        variant = parts if features else {k:dict(c,tip=0) for k,c in parts.items()}
        for path, should_pass in ((clear,True), (blocked,False)):
            insert['path'] = path
            payload = json.dumps(receipt).encode()
            chapters = guides.reviewed_chapters(db,pid,rid,variant,payload,{},[])
            op = chapters[0]['ops'][-1]
            if should_pass:
                assert op['mode']=='slide' and op['waypoints']==path
            else:
                assert op['obstruction']=='fixture' and 'waypoints' not in op
                hit = op['fitEvidence'][0]
                assert not hit.get('seated') and hit['pathVolume'] > 1
                assert op['inspectionOffset'] == hit['displayOffset'] and len(hit['centre']) == 3
    # A missing triangle cannot prove enclosure or certify an insertion.
    bad = {k:dict(c,tip=0) for k,c in parts.items()}
    insert['path'] = clear
    meshes = {}
    guides.reviewed_chapters(db,pid,rid,bad,json.dumps(receipt),meshes,[])
    v, triangles, colour = meshes['fixture']
    meshes['fixture'] = (v, triangles[1:], colour)
    chapter = guides.reviewed_chapters(db,pid,rid,bad,json.dumps(receipt),meshes,[])[0]
    assert 'closed solid' in chapter['ops'][-1]['accessHold']
    insert['path'] = blocked
    # Carry the obstruction into the actual illustrated viewer and its revision-specific BOM.
    file = cad.review_folder(pid,rid)/'assembly_steps.json'
    file.parent.mkdir(parents=True,exist_ok=True)
    file.write_text(json.dumps(receipt))
    try:
        viewer = guides.generate(db,pid,rid,folder,False,viewer=True)
        step = viewer['story']['variants']['project'][-1]['ops'][-1]
        assert step['obstruction']=='fixture' and 'waypoints' not in step and 'during insertion' in step['holdCue']
        assert step['inspectionOffset'] and step['fitEvidence'][0]['pathVolume'] > 1
        import bom_tasks
        actions = bom_tasks.get(db,pid,rid,'mine',check_assembly=True)
        assert any(row['key'].startswith('cad-assembly-') and step['holdCue'] in row['evidence']
                   for row in actions['items'])
        from part_fit import report
        for key in ('pin','fixture'):
            evidence=report(db,pid,rid,key)
            assert any(row['hold']==step['holdCue'] for row in evidence['steps'])
    finally:
        file.unlink()


def check_station_order():
    from assembly_planner import stations
    def plan(parents, contacts, obstacle=None):
        joints={key:next((m for m in contacts.get(key,[]) if m['part']==parent),{}) for key,parent in parents.items()}
        def inspect(key,unit,fixed):
            if obstacle and obstacle[0] in unit and obstacle[1] in fixed:
                return dict(mode='seated',obstruction=obstacle[1])
            return dict(mode='slide')
        return stations('frame',list(parents),parents,joints,inspect,mates=contacts)
    parents=dict(frame=None,left='frame',right='frame',bolt='left',nut='right',carrier='left',
                 ring='carrier',shaft='left',bush='right',cap='bush')
    def mate(part,retention='fixed',retainer=None):
        c=dict(part=part,retention=retention)
        if retention=='held':c['support']='Support on a bench fixture.'
        if retainer:c['retainedBy']=retainer
        return c
    contacts={'left':[mate('frame','held','nut')],'right':[mate('frame','held','nut')],
              'bolt':[mate('left','held'),mate('right','held')],'nut':[mate('right'),mate('bolt')],
              'carrier':[mate('left','held','shaft'),mate('right','held','shaft')],
              'ring':[mate('carrier','preload')],
              'shaft':[mate('left','held','bush'),mate('carrier','held','bush'),mate('right','held','bush')],
              'bush':[mate('right','held','cap'),mate('shaft','held')],'cap':[mate('bush'),mate('shaft')]}
    staged=plan(parents,contacts)
    steps=staged[-1][1];order=[unit[0] for unit,check in steps]
    assert set(order[:2])=={'left','right'} and order[2:]==['bolt','nut','carrier','shaft','bush','cap'],order
    assert staged[0][0]=='carrier' and steps[4][0]==['carrier','ring']
    assert steps[1][1]['supportGroup']==['left','right'] and 'left' in steps[1][1]['context']
    assert all(not c.get('obstruction') and not c.get('accessHold') for _,ops in staged for _,c in ops)
    # A geometric hold cannot be cleared by silently dropping a secondary mate.
    blocked=plan(parents,contacts,obstacle=('carrier','right'))
    step=next(c for u,c in blocked[-1][1] if u[0]=='carrier')
    assert step.get('obstruction')=='right' or step.get('accessHold')
    # Component IDs should not send a user past tall, already loaded parts while a
    # whole row of equivalent sockets remains to be fitted. Swept access still wins.
    fixture={'frame':None,'a_socket':'frame','z_socket':'frame','b_item':'a_socket','y_item':'z_socket'}
    connections={part:[mate(parent)] for part,parent in fixture.items() if parent}
    order=[unit[0] for unit,op in plan(fixture,connections)[-1][1]]
    assert max(map(order.index,('a_socket','z_socket')))<min(map(order.index,('b_item','y_item'))),order
    # Both targets cannot go first. Neither operation may be shown as proven.
    cyclic={'frame':None,'a':'frame','b':'frame'}
    contacts={'a':[mate('frame'),mate('b')],'b':[mate('frame'),mate('a')]}
    result=plan(cyclic,contacts)[-1][1]
    assert len(result)==2 and all(c.get('accessHold') for _,c in result)
    # Independent placement order can still change if one part blocks another.
    clear=plan(cyclic,{'a':[mate('frame')],'b':[mate('frame')]},obstacle=('b','a'))[-1][1]
    assert [u[0] for u,c in clear]==['b','a'] and not any(c.get('obstruction') for _,c in clear)


def run():
    import projects as p
    import cad_history as cad
    import project_assembly as guides
    p.initialize()
    with p.database() as db:
        pid=p.create(db,'Bench fixture')
    def save(base,part,definition=None,edit=None):
        data={'base':base,'component':part,'message':'Edit fixture '+part}
        data.update({'definition':definition} if definition else {'edit':edit})
        with p.database() as db:return cad.commit(db,pid,data,'Fixture agent')
    def read(rev,key):
        with p.database() as db:return cad.detail(db,pid,key,rev)
    def f(i,t,**args):return dict(id=i,type=t,args=args)
    features=[f('blank','block',width=50,depth=32,height=8),f('bore','hole',x=22,y=16,diameter=8),f('rim','chamfer',face='top',size=.6)]
    r1=save(0,'fixture',dict(name='Drilled fixture',features=features,tip=3))
    # A tab opened before the first save remains pinned to the original project.
    from project_view import document
    with p.database() as db:
        initial=document(db,pid,'0','riding')['data']
        assert initial['project']['revision']==0 and initial['project']['head']==r1
        assert not initial['parts']['parts'] and not cad.brief(db,pid,0)['components']
        assert cad.rev(db,pid)[0]==r1
        assert 'fit' not in cad.rev(db,pid,r1)[1]['parts']['fixture']
        try:cad.commit(db,pid,{'base':r1,'restore':0,'message':'Restore a saved revision'},'Fixture agent')
        except LookupError:pass
        else:raise AssertionError('An empty workspace was accepted as a saved revision.')
        assert cad.rev(db,pid)[0]==r1
    pin=[f('stock','cylinder',diameter=dict(part='fixture',feature='bore',parameter='diameter',offset=-.3),height=16)]
    r2=save(r1,'pin',dict(name='Gauge pin',features=pin,tip=1,placement={'parent':'fixture','origin':[22,16,-3]},mates=[{'part':'fixture','axis':[0,0,1],'role':'slip fit','travel':24}]))
    import math, project_checks, bom_tasks
    with p.database() as db:
        assert all(part['fit']=='Recheck assembly' for part in cad.rev(db,pid,r2)[1]['parts'].values())
        graph=cad.assembly_neighbors({
            'driver':{}, 'follower':{'features':[{'args':{'diameter':{'part':'driver'}}}],'tip':1},
            'receiver':{},'pin':{'mates':[{'part':'receiver','retainedBy':'clip'}]},'clip':{},
            'mounted':{'placement':{'parent':'receiver'}},'moving':{'moves':[{'targets':['mounted']}]}})
        assert not graph['driver'] and not graph['follower'] and graph['pin']=={'receiver','clip'}
        assert graph['mounted']=={'receiver','moving'} and graph['receiver']=={'pin','mounted'}
        gap=project_checks.surface_clearance(db,pid,r2,'pin','fixture',.2)
        assert abs(gap['distanceMm']-.15)<1e-6 and gap['status']=='below minimum'
        assert abs(math.dist(*gap['pointsMm'])-.15)<1e-6 and not gap['meetsMinimum']
        def holds(revision):
            return [a for a in bom_tasks.get(db,pid,revision,'mine')['items'] if a['key'].startswith('cad-clearance-')]
        assert len(holds(r2))==1 and not holds(r1)
        assert holds(r2)[0]['automatic'] and not holds(r2)[0]['resolution']
        swapped=project_checks.surface_clearance(db,pid,r2,'fixture','pin',.2)
        assert not swapped['meetsMinimum'] and len(holds(r2))==1
    from feature_cad import surface_clearance
    def box(width, origin):
        return dict(tip=1,features=[dict(type='block',args=dict(width=width,depth=width,height=width))],
                    frame=[[1,0,0,origin],[0,1,0,origin],[0,0,1,origin],[0,0,0,1]])
    nested=surface_clearance([box(10,0),box(3,2)])
    assert nested['distanceMm']==0 and abs(nested['overlapMm3']-27)<1e-6
    touching=surface_clearance([box(10,0),box(4,10)])
    assert touching['distanceMm']<1e-7 and touching['overlapMm3']==0
    old=read(r2,'pin')['geometry']['volume']
    r3=save(r2,'fixture',edit=dict(kind='parameter',feature='bore',field='diameter',value=10))
    with p.database() as db:
        assert holds(r3)[0]['task']=='Recheck surface clearance'
        from part_fit import report
        previous=report(db,pid,r2,'pin')['clearances'][0]
        assert previous['current'] and not previous['meetsMinimum'] and previous['revision']==r2
        outdated=report(db,pid,r3,'fixture')['clearances'][0]
        assert not outdated['current'] and outdated['revision']==r2
        assert report(db,pid,r1,'fixture')['assembly']=='none'

        assert project_checks.surface_clearance(db,pid,r3,'fixture','pin',.1)['meetsMinimum']
        assert holds(r3)==[] and len(holds(r2))==1
        current=report(db,pid,r3,'pin')['clearances'][0]
        assert current['current'] and current['meetsMinimum'] and current['revision']==r3

    assert read(r3,'pin')['geometry']['volume']>old and read(r2,'pin')['geometry']['volume']==old
    assert read(r3,'fixture')['component']['features'][-1]['type']=='chamfer'
    assert read(r3,'fixture')['drives']==['pin']
    try:save(r2,'fixture',edit=dict(kind='tip',tip=2))
    except p.Conflict:pass
    else:raise AssertionError('stale base accepted')
    try:save(r3,'fixture',edit=dict(kind='tip',tip=1))
    except ValueError:pass
    else:raise AssertionError('dependent used a suppressed hole')
    r4=save(r3,'fixture',edit=dict(kind='tip',tip=2))
    assert read(r4,'fixture')['geometry']['volume']>read(r3,'fixture')['geometry']['volume']
    try:save(r4,'fixture',edit=dict(kind='parameter',feature='blank',field='height',value=-6))
    except ValueError:pass
    else:raise AssertionError('invalid solid accepted')
    with p.database() as db:
        assert cad.rev(db,pid)[0]==r4
        r5=cad.commit(db,pid,{'restore':r2,'base':r4,'message':'Restore original fit'},'Fixture agent')
    assert read(r5,'pin')['geometry']==read(r2,'pin')['geometry']
    with p.database() as db:
        folder=Path(os.environ['BOARD_WORK_DATA'])/'prints'
        check_reviewed_paths(db,pid,r5,folder,guides,cad)
        guide=guides.generate(db,pid,r5,folder,False)
        compact=guides.generate(db,pid,r5,folder,False,viewer=True)
        assert compact['revision']==r5 and 'meshes' not in compact and 'meshData' not in compact
        assert compact['story']['variants']['project'][0]['ops'][0]['scene']
        assert compact['variants']['project'][0]['items']
        step=guide['sections'][0]['ops'][0]
        assert set(step['visible'])=={'fixture','pin'} and step.get('offset')==[0,0,24] and len(step['arrows'])==1,step
        # The default camera contains every installed vertex plus both ends of the moving pin's stroke.
        low,high=step['wideFrame'][:3],step['wideFrame'][3:]
        for key in step['visible']:
            offsets=([0,0,0],step['offset']) if key in step['ids'] else ([0,0,0],)
            for vertex in guide['meshes'][key]['v']:
                assert all(low[i]<=vertex[i]+delta[i]<=high[i] for delta in offsets for i in range(3))
        from unittest.mock import patch
        with patch('assembly_pose.hinge_open',side_effect=AssertionError('Native project requested board hinge kinematics')):
            pdf=guides.generate(db,pid,r5,folder,True)['pdf']
        assert (folder/pdf).read_bytes()[:4]==b'%PDF'
    r6=save(r5,'pin',edit=dict(kind='freeze'))
    r7=save(r6,'fixture',edit=dict(kind='parameter',feature='bore',field='diameter',value=12))
    assert read(r7,'pin')['geometry']['volume']==old
    try:save(r7,'pin',edit=dict(kind='parameter',feature='stock',field='height',value=18))
    except ValueError:pass
    else:raise AssertionError('fixed dimensions accepted edits')
    r8=save(r7,'pin',edit=dict(kind='unfreeze'))
    assert read(r8,'pin')['geometry']['volume']>old
    r9=save(r8,'fixture',dict(placement={'origin':[12,0,9],'rotation':[0,90,0]}))
    with p.database() as db:
        rotated=guides.generate(db,pid,r9,folder,False)['sections'][0]['ops'][0]
        assert abs(rotated['offset'][0]-24)<1e-7 and abs(rotated['offset'][2])<1e-7
    # A joint can be defined in world coordinates with a single named receiver.
    # Moving the datum frame is a separate operation from choosing an assembly parent.
    r10=save(r9,'fixture',dict(placement={'origin':[0,0,0]}))
    r11=save(r10,'pin',dict(placement={'origin':[22,16,-3]}))
    with p.database() as db:
        material=guides.generate(db,pid,r11,folder,False)
        step=material['sections'][0]['ops'][0]
        assert step['ids']==['pin'] and set(step['visible'])=={'fixture','pin'} and step['offset']==[0,0,24]
        guide=guides.generate(db,pid,r11,folder,True)
        assert (folder/guide['pdf']).read_bytes().startswith(b'%PDF')
    # The BOM uses this same illustrated assembly and its geometry revision.
    from bom_tasks import get as bom
    with p.database() as db:
        tasks=bom(db,pid,r11,'mine',check_assembly=True)
        actions=[row for row in tasks['items'] if row['key'].startswith('cad-assembly-')]
        assert not tasks['assemblyPending'] and any('retains this component' in row['evidence'] and
            row['automatic'] and f'?rev={r11}#ws=assembly&chapter=' in row['url'] for row in actions)
    from bom_tasks import attach_pdf,pdf_for_project
    with p.database() as db:
        docfile=folder/guide['pdf'];key=actions[0]['key']
        first=attach_pdf(db,pid,r11,'mine',key,docfile,'Fixture assembly PDF')
        attach_pdf(db,pid,r11,'mine',key,docfile,'Fixture assembly PDF')
        assert pdf_for_project(db,pid,r11,'mine',first['sha256'])==docfile.read_bytes()
        docs=next(row for row in bom(db,pid,r11,'mine')['items'] if row['key']==key)['documents']
        assert len(docs)==1 and first['sha256'] in docs[0]['url']
        for other,rev,kit in ((pid,r11,'public'),(pid,r5,'mine'),('another-project',r11,'mine')):
            try:pdf_for_project(db,other,rev,kit,first['sha256'])
            except LookupError:pass
            else:raise AssertionError('The review PDF escaped its project, kit or revision.')
    fixed=save(r11,'pin',dict(mates=[dict(part='fixture',axis=[0,0,1],travel=24,retention='fixed')]))
    with p.database() as db:
        assert not any(row['key'].startswith('cad-assembly-') for row in bom(db,pid,fixed,'mine',check_assembly=True)['items'])
        assert any(row['key'].startswith('cad-assembly-') for row in bom(db,pid,r11,'mine')['items'])
    # The receiver blocks a tool from below. The fastener must be installed on a separate bench first.
    # A printable kit can contain a separate spare that never enters any assembly station.
    with p.database() as db:pid=p.create(db,'Assembly scope fixture')
    r=save(0,'receiver',dict(name='Back',features=[f('blank','block',width=20,depth=12,height=6)],tip=1))
    with p.database() as db:
        lonely=guides.generate(db,pid,r,folder,False,viewer=True)
        assert not lonely['sections'] and lonely['unassignedParts']==[{'id':'receiver','name':'Back'}]
    r=save(r,'cap',dict(name='Cap',features=[f('blank','block',width=12,depth=8,height=4)],tip=1,
                         placement=dict(parent='receiver',origin=[2,2,6]),mates=[dict(part='receiver',axis=[0,0,1],retention='fixed')]))
    r=save(r,'spare',dict(name='Spare cap',features=[f('blank','block',width=12,depth=8,height=4)],tip=1))
    with p.database() as db:
        guide=guides.generate(db,pid,r,folder,False,viewer=True)
        assert guide['unassignedParts']==[dict(id='spare',name='Spare cap')]
        assert guide['unattached']==1 and guide['story']['variants']['project'][0]['ops']
        from bom_tasks import assembly_actions
        from unittest.mock import patch
        (folder/'viewer.json').write_text(json.dumps(guide))
        with patch.object(cad,'assembly_cache',return_value=(folder,b'')):
            rows,pending=assembly_actions(db,pid,r,cad.rev(db,pid,r)[1]['parts'],False)
        assert not pending and [(row[0],row[1]) for row in rows if row[0].startswith('assembly-scope-')]==[
            ('assembly-scope-spare','Spare cap')]
        lonely_parts={'receiver':dict(name='Back',tip=1,mesh='a')}
        assert assembly_actions(db,pid,r,lonely_parts,False)==([],False)
        independent=dict(lonely_parts,cap=dict(name='Cap',tip=1,mesh='b'),rolled_back=dict(name='Hidden',tip=0,mesh='c'))
        assert {a[0] for a in assembly_actions(db,pid,r,independent,False)[0]}=={'assembly-scope-receiver','assembly-scope-cap'}
        solid_import=dict(name='Imported bracket',tip=0,mesh=cad.store_asset(db,dict(v=[[0,0,0],[1,0,0],[0,1,0]],f=[[0,1,2]])))
        no_faces=dict(name='Rolled back',tip=0,mesh=cad.store_asset(db,dict(v=[],f=[])))
        extras=cad.outside_assembly(db,dict(imported=solid_import,empty=no_faces,missing=dict(name='Missing',tip=0)))
        assert extras==[dict(id='imported',name='Imported bracket')]
    r=save(r,'spare',edit=dict(kind='tip',tip=0))
    with p.database() as db:
        assert not guides.generate(db,pid,r,folder,False,viewer=True)['unassignedParts']
    with p.database() as db:pid=p.create(db,'Tool access fixture')
    r=save(0,'base',dict(name='Base',features=[f('blank','block',width=40,depth=30,height=4)],tip=1))
    r=save(r,'carrier',dict(name='Carrier',features=[f('blank','block',width=30,depth=24,height=4),f('bore','hole',x=10,y=10,diameter=12)],tip=2,
                            placement=dict(parent='base',origin=[0,0,8]),mates=[dict(part='base',axis=[0,0,1],retention='fixed')]))
    r=save(r,'fastener',dict(name='Gauge fastener',features=[f('blank','cylinder',diameter=4,height=3)],tip=1,
                             placement=dict(parent='carrier',origin=[10,10,0]),
                             mates=[dict(part='carrier',axis=[0,0,1],retention='fixed',tool=dict(face=[0,0,0],axis=[0,0,-1],diameter=3,length=30))]))
    with p.database() as db:
        sections=guides.generate(db,pid,r,folder,False)['sections']
        assert [x['title'] for x in sections]==['Prepare Carrier','Assemble Base']
        fastening=sections[0]['ops'][0];assert fastening['toolChecks'][0]['blockedBy']==[] and not fastening.get('accessHold')
        dock=sections[1]['ops'][0];assert set(dock['ids'])=={'fastener','carrier'} and 'base' in dock['context'] and dock.get('offset')
    # A socket must admit a projecting screw while clearing the housing, drive end and handle.
    import cadquery as cq
    from assembly_access import ToolSpace
    box=cq.Solid.makeBox
    obstacles={
        'thread':cq.Solid.makeCylinder(2.5,12),
        'wall':box(1,3,7,cq.Vector(5.5,-1.5,1)),
        'long thread':cq.Solid.makeCylinder(2.5,55),
        'handle stop':box(5,5,5,cq.Vector(50,0,170)),
    }
    space=ToolSpace(obstacles)
    def socket(installed,hex_mm=8,height=5):
        detail={}
        result=space.deep_socket(set(installed),[0,0,0],[0,0,1],hex_mm,height,detail)
        return result,detail
    assert socket(['thread'])[0]['extension']=='405/6'
    for obstacle in ('wall','long thread','handle stop'):
        model,detail=socket([obstacle])
        assert model is None and detail['blockedBy']==[obstacle] and detail['reason']
    assert 'accepts 8 mm' in socket([],height=9)[1]['reason']
    assert '20 mm' in socket([],hex_mm=20)[1]['reason']          # (10 Dec: 14 to 32 mm are registered, the STAHLWILLE 51 family has no 20 mm)
    assert socket([],hex_mm=17)[0]['model']=='STAHLWILLE 51 17'
    # Preserve the selected real tool or its exact blocking reason through a saved joint and manual.
    tool=dict(face=[0,0,3],axis=[0,0,1],diameter=12,length=150,hexMm=8,socketEngagement=3)
    r=save(r,'fastener',dict(mates=[dict(part='carrier',axis=[0,0,1],retention='fixed',tool=tool)]))
    def fastening(revision):
        with p.database() as db:
            sections=guides.generate(db,pid,revision,folder,False)['sections']
        return next(op for sec in sections for op in sec['ops'] if op['ids'][0]=='fastener')
    blocked=fastening(r)
    assert 'carrier' in blocked['toolChecks'][0]['blockedBy'] and 'wall' in blocked['accessHold']
    r=save(r,'carrier',edit=dict(kind='parameter',feature='bore',field='diameter',value=14))
    assert fastening(r)['toolChecks'][0]['model']=='STAHLWILLE 40L 8'
    tool['socketEngagement']=9
    r=save(r,'fastener',dict(mates=[dict(part='carrier',axis=[0,0,1],retention='fixed',tool=tool)]))
    assert 'accepts 8 mm' in fastening(r)['accessHold']
    check_station_order()
    # Preload defines the assembly order. Only a fixed coaxial shaft carrying an incoming bore is highlighted.
    peg=cq.Solid.makeCylinder(3,30)
    ring=cq.Solid.makeCylinder(7,3).cut(cq.Solid.makeCylinder(3.2,3))
    plate=cq.Solid.makeBox(30,20,3,(-9,-7,0)).cut(cq.Solid.makeCylinder(3.5,3))
    from math import radians,cos,sin
    for angle in (0,38):
        tilt=lambda s:s.rotate((0,0,0),(0,1,0),angle)
        direction=[20*sin(radians(angle)),0,20*cos(radians(angle))]
        assert guides.loads_onto_shaft(tilt(ring),tilt(peg),direction)
        assert not guides.loads_onto_shaft(tilt(peg),tilt(plate),direction)
        assert not guides.loads_onto_shaft(tilt(ring.translate((1,0,0))),tilt(peg),direction)
        assert not guides.loads_onto_shaft(tilt(ring.translate((0,0,35))),tilt(peg),direction)
    from assembly_story import presentation
    card=dict(text='Fit the prepared packet. Temporary support: the stud by hand. Keep the nut against the plate. Keep it supported until the clamp captures it.')
    presentation(card,[],{})
    assert card['caption']=='Fit the prepared packet. Temporary support: the stud by hand. Keep the nut against the plate. Keep supported until the clamp captures it.'
    rest=dict(cue='Lower into the guide.',text='Lower into the guide. The base rests on the tray.',seatingNote='The base rests on the tray.')
    presentation(rest,[],{})
    assert rest['caption']=='Lower into the guide. The base rests on the tray.'
    # A same-axis washer must stay with its fastener for transport.
    from assembly_planner import stations
    joints={'frame':{},'bolt':{'retention':'fixed'},'washer':{'retention':'preload'}}
    result=stations('frame',list(joints),{'frame':None,'bolt':'frame','washer':'bolt'},joints,lambda *_:{'mode':'slide'})
    assert [r[0] for r in result]==['bolt','frame'] and set(result[-1][1][0][0])=={'bolt','washer'}
    from unittest.mock import patch
    from bom_tasks import get as bom
    shop=dict(kind='part',label='Retail shop',url='https://supplier.example.org/items/pin')
    with patch('public_document.public_addresses',return_value=['8.8.8.8']) as addresses:
        a=save(r,'fastener',edit=dict(kind='supplier',manufacturing=dict(orderSource=shop)))
        addresses.assert_called_once_with('supplier.example.org')
        c=save(a,'fastener_copy',dict(name='Second fastener',instanceOf='fastener'))
        d=save(c,'fastener',edit=dict(kind='supplier',manufacturing=dict(provenance=['Private reference: in-house photograph'])))
        assert addresses.call_count==1
    with p.database() as db:
        data=bom(db,pid,d,'mine')
        ordered={part['id']:part['orderSource'] for part in data['components'] if part['orderSource']}
        assert ordered=={'fastener':shop,'fastener_copy':shop}
    from project_view import pack
    with p.database() as db:
        _,doc=cad.rev(db,pid,d)
        payload=db.execute('SELECT payload FROM cad_asset WHERE hash=?',(doc['parts']['fastener']['mesh'],)).fetchone()[0]
        import zlib
        record=json.loads(zlib.decompress(payload))
        preview,_=pack([dict(id='fastener',v=record['v'],f=record['f'])],doc['parts'])
        assert preview['parts'][0]['manufacturing']['orderSource']==shop and 'provenance' not in preview['parts'][0]['manufacturing']
    for url in ('http://shop.example.org/x','https://user@shop.example.org/x','https://127.0.0.1/pin',
                'https://workshop.local/pin','https://2130706433/pin','https://shop.example.org:9876/x'):
        try:cad.validate_manufacturing(dict(orderSource=dict(shop,url=url)))
        except ValueError:pass
        else:raise AssertionError(url)
    removed=save(d,'fastener',edit=dict(kind='supplier',manufacturing=dict(orderSource=None)))
    assert 'orderSource' not in read(removed,'fastener_copy')['component']['manufacturing']
    print('PASS second project: edit before chamfer, dependent diameter, rollback, restore, failed rebuild, verified insertion, cumulative drawing and PDF.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA']=tmp
        run()
