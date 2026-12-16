"""A tilted target and a moving optical frame checked against actual CAD intersections."""
import math
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def run():
    import cad_history as cad
    import project_field,projects
    projects.initialize()
    with projects.database() as db:
        pid=projects.create(db,'Moving inspection camera');rid=0
        def add(key,size,at):
            nonlocal rid
            model=dict(name=key.capitalize(),tip=1,features=[dict(id='blank',type='block',args=dict(zip(('width','depth','height'),size)))],
                       placement=dict(origin=at))
            rid=cad.commit(db,pid,dict(base=rid,component=key,message=key,definition=model),'Test')
        add('sensor',[4,4,3],[8,-2,20]);add('rail',[2,2,2],[9,-1,8]);add('paper',[50,50,1],[-25,-25,-1])
        axes=[dict(id='turn',label='Rotate camera',kind='pivot',axis=[0,0,1],pivot=[0,0,0],
                   roots=['sensor'],stations=[0,90],reference=0)]
        rid=cad.commit(db,pid,dict(base=rid,message='Two stations',adjustments=axes),'Test')
        req=dict(revision=rid,sensor='sensor',name='Inspection field',originMm=[2,2,0],direction=[0,0,-1],right=[1,0,0],horizontalDeg=40,verticalDeg=20,
                 targetPlane=dict(part='paper',pointMm=[0,0,1],normal=[0,0,1]))
        r=project_field.check(db,pid,req)
        assert r['status']=='obstructed' and r['checkedParts']==3 and [h['part'] for h in r['obstructions']]==['rail']
        assert math.isclose(r['obstructions'][0]['volumeMm3'],8) and r['originMm']==[10,0,20] and r['depthMm']==20
        def span(corners,axis):return max(c[axis] for c in corners)-min(c[axis] for c in corners)
        assert abs(span(r['targetCornersMm'],0)-40*math.tan(math.radians(20)))<1e-6
        batch=project_field.evaluate(db,pid,dict(req,poses='all'))
        assert {k['pose']:k['status'] for k in batch['checks']}=={'riding':'obstructed','position-1':'clear'}
        turn=project_field.check(db,pid,dict(req,pose='position-1'))
        assert turn['status']=='clear' and math.dist(turn['originMm'],[0,10,20])<1e-7
        assert abs(span(turn['targetCornersMm'],1)-span(r['targetCornersMm'],0))<1e-7
        normal=[0,2**-.5,2**-.5]
        angled=project_field.check(db,pid,dict(req,targetPlane=dict(pointMm=[0,0,0],normal=normal)))
        assert all(abs(p[1]+p[2])<1e-6 for p in angled['targetCornersMm'])
        reason=[dict(part='rail',reason='Removed for the second station test')]
        skip=project_field.check(db,pid,dict(req,excluded=reason))
        assert skip['status']=='clear' and skip['checkedParts']==2 and skip['excluded']==reason
        for changes in [dict(pose='bad'),dict(right=[0,0,1]),dict(horizontalDeg=180),dict(excluded=[dict(part='rail',reason='')]),
                        dict(targetPlane=dict(pointMm=[0,0,30],normal=[0,0,1]))]:
            try:project_field.check(db,pid,dict(req,**changes))
            except ValueError:pass
            else:raise AssertionError(changes)
    # Run the same CAD helper, save real Activity records and reopen the same project-scoped artifact as the console.
    import asyncio,json,project_chat,project_queue,common
    with projects.database() as db:
        mid,_=project_queue.enqueue(db,pid,'Check the actual viewing field in both positions.','optical-fixture-msg01','codex')
    tool=next(t for t in project_chat.project_tools(pid,mid,'codex') if t.name=='check')
    saved=json.loads(asyncio.run(tool.handler({'json':json.dumps(dict(req,mode='field-of-view',poses='all'))}))['content'][0]['text'])
    from urllib.parse import urlsplit,parse_qs
    assert len(saved['stations'])==2
    for station in saved['stations']:
        url=urlsplit(station['viewerUrl']);query=parse_qs(url.query)
        assert url.path==f'/p/{pid}/' and query['rev']==[str(rid)] and query.get('pose',['riding'])==[station['pose']]
        assert parse_qs(url.fragment)['ws']==['analysis']
    with projects.database() as db:
        assert project_queue.history(db,pid)[0]['artifacts'][0]['href']==saved['stations'][0]['viewerUrl']
    jobs=projects.ROOT/'workspaces'/pid/'work'/'jobs'
    for station in saved['stations']:
        key=station['viewerUrl'].split('check=')[-1];job=common.job_load(key,directory=jobs)
        assert job['geometryCheck']['status']==station['status'] and job['geometryCheck']['pose']==station['pose']
    print('Optical footprint, solid occlusion, tilted target, actual rotating sensor, revision and exclusions verified.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:
        os.environ['BOARD_WORK_DATA']=folder;run()
