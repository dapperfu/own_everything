"""One physical flange with two attached noncircular steps, rebuilt from its portable drawing."""
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def run(folder):
    import cadquery as cq
    import cad_history as cad
    import projects,project_drawing
    projects.initialize()
    with projects.database() as db:
        pid=projects.create(db,'Stepped instrument flange')
        p=dict(name='Flange',tip=4,features=[
            dict(id='base',type='block',args=dict(width=50,depth=30,height=4)),
            dict(id='top-rail',type='pad',dimensions=dict(endX=38),
                 args=dict(height=8,top=True,rings=[[[5,4],[{'dim':'endX'},4],[{'dim':'endX'},18],[25,18],[25,26],[5,26]]])),
            dict(id='foot',type='pad',args=dict(height=2,top=False,rings=[[[3,3],[8,3],[8,8],[3,8]]])),
            dict(id='hole',type='hole',args=dict(x=33,y=10,diameter=4))],
            manufacturing=dict(material='PETG',process='FDM printing',tolerance='±0.2 mm',finish='Natural'))
        old=cad.commit(db,pid,dict(base=0,component='flange',definition=p,message='Flange'),'Test')
        new=cad.commit(db,pid,dict(base=old,component='flange',message='Lengthen top rail',edit=dict(kind='parameter',feature='top-rail',field='endX',value=42)),'Test')
        for rid,end in [(new,42),(old,38)]:
            pdf=project_drawing.drawing(db,pid,rid,'flange')
            artifacts=folder/str(rid);artifacts.mkdir();subprocess.run(['pdfdetach','-saveall','-o',str(artifacts),str(pdf)],check=True)
            steps=list(artifacts.glob('*.step'));assert len(steps)==1
            shape=cq.importers.importStep(str(steps[0])).val();extent=shape.BoundingBox()
            assert shape.isValid() and len(shape.Solids())==1 and abs(extent.zmax-12)<1e-6 and abs(extent.zmin+2)<1e-6
            wire=cq.importers.importDXF(str(artifacts/'flange-top-rail-pad-sketch.dxf')).wires().val()
            assert abs(wire.BoundingBox().zmin)<1e-7 and abs(wire.BoundingBox().zmax)<1e-7
            area=(end-5)*14+20*8;expect=50*30*4+area*8+5*5*2-math.pi*2**2*12
            assert abs(cq.Face.makeFromWires(wire).Area()-area)<1e-5 and abs(shape.Volume()-expect)<1e-4
            text=' '.join(subprocess.check_output(['pdftotext','-layout',str(pdf),'-'],text=True).split())
            assert 'top-rail: Z4 to Z12 mm' in text and 'foot: Z0 to Z-2 mm' in text.replace('−','-')
        inv=dict(name='Disconnected',tip=2,features=[p['features'][0],dict(id='miss',type='pad',args=dict(height=3,top=True,rings=[[[70,0],[75,0],[75,10],[70,10]]]))])
        try:cad.commit(db,pid,dict(base=new,component='miss',definition=inv,message='Detached test'),'Test')
        except ValueError as exc:assert 'connected' in str(exc),exc
        else:raise AssertionError('Disconnected pad was admitted')
        assert cad.rev(db,pid)[0]==new
    print('Independent stepped flange STEP, both sketch DXFs, Z levels, through bore and prior dimension verified.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as temp:
        os.environ['BOARD_WORK_DATA']=temp
        run(Path(temp))
