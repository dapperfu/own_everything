"""Known all-pair interference, planar contact, station motion and evidence isolation."""
import json
import os
from pathlib import Path
import tempfile
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def run():
    import cad_history as cad,projects,installed_fit as fit
    projects.initialize()
    with projects.database() as db:
        pid=projects.create(db,'Moving carriage fixture');r=0
        for key,x in [('frame',0),('shoe',4),('cap',12)]:
            definition=dict(name=key,tip=1,features=[dict(id='blank',type='block',args=dict(width=4,depth=3,height=2))],placement=dict(origin=[x,0,0]))
            r=cad.commit(db,pid,dict(base=r,component=key,message=key,definition=definition),'Test')
        db.commit()
        original=fit.run(db,pid,r);assert original['pairsPerPose']==3 and original['status']=='clear'
        r=cad.commit(db,pid,dict(base=r,message='Slide shoe',adjustments=[dict(id='reach',label='Reach',kind='slide',axis=[1,0,0],reference=0,stations=[0,5,8],roots=['shoe'])]),'Test')
        proof=fit.run(db,pid,r);assert proof['status']=='interference' and len(proof['overlaps'])==1
        item=proof['overlaps'][0];assert item['parts']==['cap','shoe']
        assert [(x['pose'],round(x['volumeMm3'],6)) for x in item['positions']]==[('position-1',6),('position-2',24)]
        assert 'pose=position-2' in item['viewerUrl'] and 'fitFirst=cap' in item['viewerUrl']
        assert fit.read(pid,r)==proof and fit.run(db,pid,r)==proof
        assert original['overlaps']==[] and fit.read(pid,original['revision'])==original
        unrelated=projects.create(db,'Unrelated fixture')
        try:fit.run(db,unrelated,r)
        except LookupError:pass
        else:raise AssertionError('Cross-project revision accepted')
    print('All installed pairs, zero-volume contact, position-specific intersections, revision isolation and viewer links verified.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as td:
        os.environ['BOARD_WORK_DATA']=td;run()
