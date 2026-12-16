"""Exercise both positional adjustments, CAD kernel evidence and prior-revision preservation."""
import gzip
import json
import math
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def run():
    import cad_history as cad
    import projects, project_checks as checks, project_motion as motion, project_analysis as analysis,project_view as view
    projects.initialize()
    with projects.database() as db:
        pid=projects.create(db,'Instrument stage')
        rid=0
        def box(key,origin,parent=None,loads=None):
            nonlocal rid
            shape=dict(name=key.capitalize(),features=[dict(id='blank',type='block',args=dict(width=2,depth=2,height=2))],tip=1,
                       placement=dict(origin=origin,**({'parent':parent} if parent else {})))
            if loads:shape['loads']=loads
            rid=cad.commit(db,pid,dict(base=rid,component=key,message=key,definition=shape),'Test')
        box('base',[0,0,0]);box('carriage',[10,0,0],'base');box('sensor',[3,0,0],'carriage',[
            dict(case='Local load',point=[2,1,1],force=[1,0,0]),dict(case='World pull',face='+X',force=[1,0,0],forceFrame='world')])
        box('obstacle',[-1,23,0])
        axes=[dict(id='turn',label='Yaw',kind='pivot',axis=[0,0,1],pivot=[0,0,0],roots=['carriage'],stations=[0,90],reference=0),
              dict(id='reach',label='Reach',kind='slide',axis=[1,0,0],roots=['sensor'],stations=[5,15,25],reference=5)]
        previous=rid
        rid=cad.commit(db,pid,dict(base=rid,message='Document stations',adjustments=axes),'Test')
        _,doc=cad.rev(db,pid,rid);positions=cad.design_review(pid,rid,doc)['poses'];assert len(positions)==6
        assert 'adjustments' not in cad.rev(db,pid,previous)[1]
        assert view.document(db,pid,rid,'position-1-1')['data']['project']['adjustments']==axes
        def center(pose,key):return checks.point(next(m for m in json.loads(gzip.decompress(cad.project_scene(db,pid,rid,pose))) if m['id']==key),'bounds-center')
        for pose in positions:
            deg,h=cad.positions.stations(axes)[pose];ang=math.radians(deg)
            def fitted(point,expected):assert math.dist(point,expected)<1e-5,(point,expected)
            fitted(center(pose,'base'),[1,1,1]);fitted(center(pose,'carriage'),[11*math.cos(ang)-math.sin(ang),11*math.sin(ang)+math.cos(ang),1])
            fitted(center(pose,'sensor'),[(14+h-5)*math.cos(ang)-math.sin(ang),(14+h-5)*math.sin(ang)+math.cos(ang),1])
        pose='position-1-1'
        result=checks.surface_clearance(db,pid,rid,'sensor','obstacle',0,pose)
        assert not result['meetsMinimum'] and abs(result['overlapMm3']-4)<1e-5,result
        assert checks.surface_clearance(db,pid,rid,'sensor','obstacle',3)['meetsMinimum']
        assert len(list(checks.clearance_tasks(db,pid,rid,doc['parts'])))==1
        for case,expected in [('World pull',[1,0,0]),('Local load',[0,1,0])]:
            result=analysis.case_result(db,pid,dict(revision=rid,pose=pose,case=case))
            fitted(result['applied'][0]['atMm'],[-1,25,1]);fitted(result['resultantN'],expected)
        preview=json.loads(analysis.scene(db,pid,rid,pose).read_text());fitted(preview['cases']['Local load'][0]['at'],[-1,25,1])
        assert analysis.scene(db,pid,rid,pose)!=analysis.scene(db,pid,rid)
        stroke=dict(revision=rid,name='Slide from selected station',pose='position-0-1',moving=['sensor'],purpose='translate',offsetMm=[2,0,0])
        assert motion.sweep(db,pid,stroke)['verified']
        bend=dict(revision=rid,moving=['sensor'],purpose='translate',pose='position-1-0')
        straight=motion.sweep(db,pid,dict(bend,name='Straight to fixture',offsetMm=[0,14,0]))
        assert not straight['verified']
        around=motion.sweep(db,pid,dict(bend,name='Detour around fixture',waypointsMm=[[4,0,0],[4,14,0],[0,14,0]]))
        assert around['verified'] and around['distanceMm']==22 and len(around['pathMm'])==4
        wrong=motion.sweep(db,pid,dict(bend,name='Blocked second leg',waypointsMm=[[0,4,0],[0,14,0]]))
        assert not wrong['verified'] and any(i['segment']==2 for i in wrong['issues'])
        assert checks.motion_identity(straight)!=checks.motion_identity(around)
        bad=dict(axes[0],roots=['unrelated'])
        try:cad.commit(db,pid,dict(base=rid,message='Invalid roots',adjustments=[bad]),'Test')
        except ValueError:pass
        else:raise AssertionError('Unknown component accepted')
        changed=[axes[0],dict(axes[1],stations=[5,16,25])]
        rid=cad.commit(db,pid,dict(base=rid,message='Revised station',adjustments=changed),'Test')
        assert any(t[2]=='Recheck surface clearance' for t in checks.clearance_tasks(db,pid,rid,doc['parts']))
        todo=list(checks.motion_tasks(db,pid,rid,doc['parts'],include_request=True))
        todo=[item for item in todo if item[1]=='Slide from selected station']
        assert len(todo)==1 and todo[0][-1]['operation']['pose']=='position-0-1'
        assert motion.sweep(db,pid,checks.saved_motion_request(db,pid,rid,todo[0][0]))['verified']
        historical=cad.rev(db,pid,previous)[1]
        try:cad.positions.transforms(historical,pose)
        except ValueError:pass
        else:raise AssertionError('A station appeared before its authored revision')
        try:cad.project_scene(db,pid,rid,'../../outside')
        except ValueError:pass
        else:raise AssertionError('Invalid position identifier accepted')
    print('Six operating settings, nested pivot/slide, actual intersections, moments, toolpath, exact CAD and historical proof invalidation verified.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:
        os.environ['BOARD_WORK_DATA']=folder
        run()
