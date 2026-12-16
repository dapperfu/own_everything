"""A resize changes the driving sketch, holes and repeated placements while old revisions remain exact."""
import math
import os
from pathlib import Path
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def run():
    import cad_history as cad
    import projects,feature_cad
    import cadquery as cq
    projects.initialize()
    with projects.database() as db:
        pid=projects.create(db,'Parametric clipped plate')
        def change(base,key,**what):
            return cad.commit(db,pid,dict(base=base,component=key,message='Set sketch size',**what),'QA')
        length=dict(dim='length');width=dict(dim='width');clip=dict(dim='clip',scale=-1)
        ring=[[0,0],[length,0],[length,{'sum':[width,clip]}],[{'sum':[length,clip]},width],[0,width]]
        outline=dict(id='outline',type='profile',dimensions=dict(length=80,width=32,clip=8),args=dict(height=3,rings=[ring]))
        dims=lambda p,**extras:dict(part='plate',feature='outline',parameter=p,**extras)
        bore=dict(id='bore',type='hole',args=dict(x=dims('length',offset=-18),y=dims('width',scale=.5),diameter=12))
        r=change(0,'plate',definition=dict(name='Plate',features=[outline,bore],tip=2))
        r=change(r,'copy',definition=dict(name='Second plate',instanceOf='plate',placement=dict(origin=[dims('length',offset=10),0,0])))
        other=[dict(id='track',type='profile',args=dict(height=1,rings=[[[0,0],[dims('length'),0],[dims('length'),2],[0,2]]]))]
        r=change(r,'rail',definition=dict(name='Rail',features=other,tip=1))
        r0=r
        r=change(r,'plate',edit=dict(kind='parameter',feature='outline',field='length',value=95))
        def verify(r,length,clip):
            parts=cad.rev(db,pid,r)[1]['parts'];ks=cad.resolve(parts,['plate','copy','rail'])
            for k,x in [('plate',0),('copy',length+10)]:
                solid=feature_cad.make(ks[k]);box=solid.BoundingBox()
                assert math.isclose(box.xlen,length) and math.isclose(solid.Volume(),3*(length*32-clip**2/2-math.pi*36),abs_tol=1e-6)
                assert math.isclose(box.xmin,x,abs_tol=1e-6) and ks[k]['features'][1]['args']['x']==length-18
            assert math.isclose(feature_cad.make(ks['rail']).Volume(),length*2)
            return ks
        verify(r0,80,8);verify(r,95,8)
        r=change(r,'plate',edit=dict(kind='parameter',feature='outline',field='clip',value=11))
        shapes=verify(r,95,11)
        path=Path(os.environ['BOARD_WORK_DATA'])/'copy.step'
        cq.exporters.export(feature_cad.make(shapes['copy']),str(path))
        assert math.isclose(cq.importers.importStep(str(path)).val().Volume(),3*(95*32-121/2-math.pi*36),abs_tol=1e-6)
        for value in (float('inf'),'not a length'):
            try:change(r,'plate',edit=dict(kind='parameter',feature='outline',field='width',value=value))
            except ValueError:pass
            else:raise AssertionError('Invalid sketch accepted')
        assert cad.rev(db,pid)[0]==r
        r=change(r,'plate',edit=dict(kind='freeze'));verify(r,95,11)
        r=change(r,'plate',edit=dict(kind='unfreeze'))
        r=change(r,'plate',edit=dict(kind='parameter',feature='outline',field='length',value=100));verify(r,100,11)
    print('Driven sketch points, opposing-edge hole, linked dimensions, component copies, archived STEP and freeze/restore passed.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:
        os.environ['BOARD_WORK_DATA']=d
        run()
