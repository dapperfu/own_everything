"""Round shoulders and bores remain editable, exportable and physically connected."""
import math
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def run():
    import cad_history as cad
    import projects as store
    from feature_cad import make
    import project_inspection
    import json
    store.initialize()
    with store.database() as db:
        pid=store.create(db,'Stepped coupling')
        def feature(id,kind,**args):
            return dict(id=id,type=kind,args=args)
        features=[feature('body','cylinder',diameter=20,height=8),
                  feature('journal','boss',diameter=12,height=3,x=0,y=0,top=False),
                  feature('axial','hole',diameter=4,x=0,y=0),
                  feature('seat','counterbore',diameter=8,depth=2,x=0,y=0,top=True)]
        model=dict(name='Coupling',features=features,tip=4)
        rid=cad.commit(db,pid,dict(base=0,component='coupling',definition=model,message='Seat and shoulder'),'Test')
        db.commit()
        kernel=cad.resolve(cad.rev(db,pid,rid)[1]['parts'],['coupling'])['coupling']
        shape=make(kernel)
        expected=math.pi*(10**2*8+6**2*3-2**2*11-(4**2-2**2)*2)
        assert math.isclose(shape.Volume(),expected,rel_tol=1e-9) and len(shape.Solids())==1
        assert abs(shape.BoundingBox().zmin+3)<1e-6 and abs(shape.BoundingBox().zmax-8)<1e-6
        read=project_inspection.inspect(pid,rid,'drawing','coupling',1)
        info=json.loads(read['content'][0]['text'])
        exported=next(i for i in info['attachments'] if i['name'].endswith('.step'))
        assert exported['valid'] and exported['sizeMm']==[20,20,11] and abs(exported['volumeMm3']-expected)<1e-3
        revised=cad.commit(db,pid,dict(base=rid,component='coupling',message='Lengthen',edit=dict(kind='parameter',feature='journal',field='height',value=5)),'Test')
        now=make(cad.resolve(cad.rev(db,pid,revised)[1]['parts'],['coupling'])['coupling'])
        assert math.isclose(now.Volume()-expected,2*math.pi*(6**2-2**2),rel_tol=1e-8)
        bad=dict(model,features=[features[0],feature('bad','boss',x=20,y=20,diameter=1,height=3,top=True)],tip=2)
        try:cad.commit(db,pid,dict(base=revised,component='loose',definition=bad,message='Reject disconnected boss'),'Test')
        except ValueError:pass
        else:raise AssertionError('Accepted disconnected material')
        assert cad.rev(db,pid)[0]==revised
    print('Stepped annular coupling volume, blind seat, exported STEP, rollback and disconnected-feature rejection passed.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA']=tmp
        run()
