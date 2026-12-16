"""Verify native conical cuts, on-solid leaders and printed/machined drawing schedules."""
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile

import cadquery as cq

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'work'))


def run(folder):
    import cad_history as cad
    import projects as p
    from feature_cad import apply_feature
    from conical_relief import finished_cone
    from project_drawing import drawing

    base=dict(id='stock',type='block',args=dict(width=40,depth=25,height=8))
    def cut(x,y,diameter,depth,top=True):
        return dict(id='cone',type='countersink',args=dict(x=x,y=y,diameter=diameter,depth=depth,top=top))
    stock=apply_feature(None,base)
    for top,z in ((True,8),(False,0)):
        edge=cut(20,-3,10,5,top)
        partial=apply_feature(stock,edge).clean()
        evidence=finished_cone(partial,edge['args'],z)
        assert evidence['kind']=='edge' and abs(evidence['height']-2)<1e-6
        assert math.dist(evidence['witness'],(20,2,z))<1e-6
        full=cut(20,12,10,4,top)
        seat=apply_feature(stock,full)
        # A coaxial through bore leaves an intact annular seat at its mouth.
        seat=apply_feature(seat,dict(type='hole',args=dict(x=20,y=12,diameter=5))).clean()
        assert finished_cone(seat,full['args'],z)['kind']=='seat'
        # Facing off the top of an otherwise complete cone changes its effective mouth.
        trimmed=seat.cut(cq.Solid.makeBox(40,25,1,(0,0,7 if top else 0))).clean()
        recess=finished_cone(trimmed,full['args'],z)
        assert recess['kind']=='recess' and abs(recess['diameter']-8)<1e-5
        erased=apply_feature(seat,dict(type='hole',args=dict(x=20,y=12,diameter=12))).clean()
        assert finished_cone(erased,full['args'],z) is None
        # The axis is inside the stock, while one side of the rim still breaks out.
        internal=cut(2,12,10,3,top)
        assert finished_cone(apply_feature(stock,internal),internal['args'],z)['kind']=='edge'
    p.initialize()
    with p.database() as db:
        pid=p.create(db,'Conical feature check');head=0
        for key,process in [('printed','FDM 3D printing'),('machined','CNC milling')]:
            full=dict(cut(20,12,8,2),id='seat')
            edge=dict(cut(20,-3,10,5),id='edge')
            spec=dict(material='PETG' if key=='printed' else 'Aluminium',process=process,tolerance='±0.2 mm',finish='Natural')
            definition=dict(name=key,tip=3,features=[base,full,edge],manufacturing=spec)
            head=cad.commit(db,pid,dict(base=head,component=key,definition=definition,message='Check conical features'),'Check')
            pdf=drawing(db,pid,head,key)
            text=' '.join(subprocess.check_output(['pdftotext','-layout',pdf,'-'],text=True).split())
            assert '90° countersink Ø8' in text and 'countersink Ø10' not in text
            assert 'Partial conical edge relief · 90° · axial extent 2 · front · reference cone Ø10 × 5' in text
            assert '2 Axis X 20 Y -3' in text
            step=Path(folder)/(key+'.step')
            subprocess.run(['pdfdetach','-savefile',step.name,'-o',step,pdf],check=True)
            actual=cq.importers.importStep(str(step)).val()
            assert math.dist(finished_cone(actual,edge['args'],8)['witness'],(20,2,8))<1e-6


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:
        os.environ['BOARD_WORK_DATA']=folder
        run(folder)
    print('Conical feature geometry and drawing checks passed.')
