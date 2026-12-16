"""The part drawing of a revolved, patterned part with holes on several faces: diameters and lengths of the
turned profile, n x spacing of the pattern, hole positions, sizes and threads per view, the fillet radius,
and the unchanged sheet standard (views, datum, title block, embedded STEP)."""
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def text_of(pdf):
    return ' '.join(subprocess.check_output(['pdftotext','-layout',str(pdf),'-'],text=True).split()).replace('−','-')


def run(folder):
    import cadquery as cq
    import cad_history as cad
    import projects
    from project_drawing import drawing
    projects.initialize()
    with projects.database() as db:
        pid=projects.create(db,'Turned flange drawing')
        features=[
            dict(id='body',type='revolve',plane=dict(origin=[0,0,0],normal='+Z'),
                 args=dict(rings=[[[0,0],[35,0],[35,8],[10,8],[10,38],[0,38]]])),
            dict(id='bore',type='hole',plane=dict(face='+Z'),args=dict(x=0,y=0,diameter=8)),
            dict(id='bolt',type='hole',plane=dict(face='+Z',near=[25,0,8]),args=dict(x=25,y=0,diameter=6.6)),
            dict(id='pcd',type='circular_pattern',of=['bolt'],axis=dict(origin=[0,0,0],direction='+Z'),args=dict(count=6,angle=60)),
            dict(id='cross',type='hole',plane=dict(face='+X'),args=dict(x=0,y=25,diameter=4)),
            dict(id='grub',type='hole',plane=dict(origin=[0,-10,30],normal='-Y'),thread='M4x0.7',args=dict(x=0,y=0,diameter=3.3,depth=8)),
            dict(id='root',type='fillet',edges=[dict(diameter=20,within=dict(min=[-11,-11,7.9],max=[11,11,8.1]))],args=dict(size=2))]
        rev=cad.commit(db,pid,dict(base=0,component='flange',message='Turned flange',definition=dict(
            name='Turned flange',tip=len(features),features=features,
            manufacturing=dict(material='6061-T6',process='CNC turning and drilling',tolerance='ISO 2768-m',finish='Deburr')),),'Check')
        pdf=drawing(db,pid,rev,'flange')
        text=text_of(pdf)
        # Sheet standard kept: orthographic views, datum note, title block with the maker's mark.
        assert 'CREATED BY' in text and 'OWN · EVERYTHING' in text and 'Third angle' in text,text[:400]
        assert 'FEATURE LOCATIONS' in text and 'Origin (0,0) at the intersection of the left and bottom limits' in text
        # Turned profile: every diameter and length from the datum end.
        assert 'TURNED PROFILE · body' in text
        for item in ('Ø70','Ø20','8 long','30 long','38 long','from 0 to 8','from 8 to 38'):
            assert item in text,(item,text[text.index('TURNED PROFILE'):][:600])
        # Pattern: n x spacing, and every instance located.
        assert 'circular pattern of bolt: 6 × 60° about the axis through (0, 0, 0) along +Z' in text,text
        bolts=re.findall(r'Ø6\.6 through · axis Z',text)
        assert len(bolts)==6,len(bolts)
        assert all(f'pcd {k}/6' in text for k in range(2,7))
        # Holes on other faces: the cross hole in view B, the tapped radial hole with its thread.
        assert re.search(r'\b\d+ B [\d.]+ [\d.]+ Ø4 through · axis X',text),text
        assert re.search(r'\b\d+ C [\d.]+ [\d.]+ M4x0\.7 thread · tap drill Ø3\.3 × 8 deep · from the -Y face',text),text
        # The cross hole sits 25 mm above the flange underside: view B measures from the right (+Z) limit.
        row=re.search(r'\b\d+ B ([\d.]+) ([\d.]+) Ø4 through',text)
        assert abs(float(row[1])-(38-25))<1e-6 and abs(float(row[2])-35)<1e-6,row.groups()
        assert 'root · fillet R2 on 1 edges: circular edges Ø20' in text
        # The embedded STEP is the finished solid.
        out=folder/'parts';out.mkdir()
        subprocess.run(['pdfdetach','-saveall','-o',str(out),str(pdf)],check=True)
        step=cq.importers.importStep(str(next(out.glob('*.step')))).val()
        import feature_cad
        _,doc=cad.rev(db,pid,rev)
        saved=feature_cad.make(dict(cad.resolve(doc['parts'],['flange'])['flange'],frame=cad.IDENTITY))
        turned_only=math.pi*(35**2*8+10**2*30)-math.pi*16*38-6*math.pi*3.3**2*8
        assert step.isValid() and abs(step.Volume()-saved.Volume())<1e-6*saved.Volume(),(step.Volume(),saved.Volume())
        assert 0<turned_only-step.Volume()<200   # the cross hole and the grub hole, less the fillet's added root
        # A bored clamp: its X bore located in view B with its diameter.
        block=dict(id='blank',type='block',args=dict(width=40,depth=50,height=40))
        rev=cad.commit(db,pid,dict(base=rev,component='clamp',message='Clamp',definition=dict(name='Bar clamp',tip=2,features=[
            block,dict(id='bar-bore',type='hole',plane=dict(face='+X'),args=dict(x=25,y=20,diameter=31.8))])),'Check')
        text=text_of(drawing(db,pid,rev,'clamp'))
        row=re.search(r'\b1 B ([\d.]+) ([\d.]+) Ø31\.8 through · axis X',text)
        assert row and abs(float(row[1])-20)<1e-6 and abs(float(row[2])-25)<1e-6,text
    print('Turned flange drawing: Ø70/Ø20 profile lengths from the datum, 6 × 60° bolt circle with every instance, '
          'cross hole in view B, M4 tapped radial hole in view C, R2 fillet, embedded STEP; clamp bore located in view B.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as temp:
        os.environ['BOARD_WORK_DATA']=temp
        os.environ.setdefault('BOARD_WORK_EVENTS',str(Path(temp)/'events.jsonl'))
        run(Path(temp))
