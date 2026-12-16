"""Verify CAD feature scrubbing and historical anchors against analytic volumes."""
import gzip
import json
import math
import os
from pathlib import Path
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'work'))


def run():
    import projects as p,cad_history as cad,feature_timeline as timeline
    p.initialize()
    with p.database() as db:
        pid=p.create(db,'Feature history test')
        f=[dict(id='blank',type='block',args=dict(width=60,depth=30,height=8)),
           dict(id='bore',type='hole',args=dict(x=42,y=14,diameter=6)),
           dict(id='rim',type='chamfer',args=dict(face='top',size=1))]
        first=cad.commit(db,pid,dict(base=0,component='plate',definition=dict(name='Plate',features=f,tip=3),message='Machine plate'),'Test')
        second=cad.commit(db,pid,dict(base=first,component='plate',edit=dict(kind='parameter',feature='rim',field='size',value=2),message='Increase chamfer'),'Test')
        def stages(r):return [json.loads(gzip.decompress(timeline.preview(db,pid,r,'plate',i).read_bytes())) for i in range(4)]
        a,b=stages(first),stages(second)
        expected=60*30*8-math.pi*9*8
        assert a[0]==dict(v=[],f=[],volume=0) and a[1]['volume']==14400
        assert abs(a[2]['volume']-expected)<.001 and b[3]['volume']<a[3]['volume']<expected
        assert a[:3]==b[:3] and cad.rev(db,pid)[0]==second and len(cad.revisions(db,pid))==2
        frozen=cad.commit(db,pid,dict(base=second,component='plate',edit=dict(kind='tip',tip=2),message='Keep at bore'),'Test')
        assert stages(frozen)[3]['volume']==b[3]['volume'] and cad.rev(db,pid)[1]['parts']['plate']['tip']==2
        other=p.create(db,'Separate project')
        try:timeline.preview(db,other,first,'plate',2)
        except LookupError:pass
        else:raise AssertionError('Cross-project revision exposed')
        print('Empty stock, bore, chamfer, two historical sizes, suppressed future feature and project isolation verified.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA']=tmp;run()
