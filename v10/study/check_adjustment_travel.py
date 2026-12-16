"""Verify adjacent travel at every held setting and a release inside a pivoted frame."""
from pathlib import Path
import sqlite3
import sys
import zlib

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))
import numpy as np
import cad_history as cad
import project_motion as motion
import project_positions as positions
import project_checks


def block(origin,parent=None):
    placement=dict(origin=origin)
    if parent:placement['parent']=parent
    return dict(tip=1,features=[dict(id='blank',type='block',args=dict(width=1,depth=1,height=1))],
                placement=placement)


def database(doc):
    db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row;db.executescript(cad.SCHEMA)
    db.execute('INSERT INTO cad_revision VALUES(1,?,NULL,?,?,0,?,?)',
               ('qa-slide-transitions','test','Fixture',zlib.compress(cad.encode(doc)),'[]'))
    db.commit()
    return db


def check():
    parts={'carriage':block([0,0,0]),'cap':block([0,2,0],'carriage'),'stop':block([15,0,0])}
    slide=dict(id='reach',label='Reach',kind='slide',axis=[1,0,0],roots=['carriage'],stations=[0,10,20],reference=0)
    lift=dict(id='height',label='Height',kind='slide',axis=[0,0,1],roots=['stop'],stations=[0,12],reference=0)
    doc=dict(parts=parts,adjustments=positions.validate([slide,lift],parts));db=database(doc)
    request=dict(revision=1,axis='reach')
    straight=motion.adjustment_travel(db,'qa-slide-transitions',request)
    assert straight['status']=='interference' and len(straight['stations'])==4
    failed=[row for row in straight['stations'] if row['status']!='clear']
    assert len(failed)==1 and (failed[0]['pose'],failed[0]['targetPose'])==('position-1-0','position-2-0')
    assert [(i['moving'],i['fixed']) for i in failed[0]['issues']]==[('carriage','stop')]
    dogleg=motion.adjustment_travel(db,'qa-slide-transitions',dict(request,releaseOffsetsMm=[[0,4,0]]))
    assert dogleg['status']=='clear' and len(dogleg['stations'])==4 and dogleg['parts']==['cap','carriage']
    assert all(r['distanceMm']==18 and r['pairsChecked']==2 for r in dogleg['stations'])
    assert db.execute('SELECT count(*) FROM cad_service_check').fetchone()[0]==1
    assert [r[0] for r in project_checks.adjustment_tasks(db,'qa-slide-transitions',1,doc)]==['cad-adjustment-height']
    changed=dict(doc,adjustments=positions.validate([dict(slide,stations=[0,12,20]),lift],parts))
    db.execute('INSERT INTO cad_revision VALUES(2,?,1,?,?,0,?,?)',
               ('qa-slide-transitions','test','Change the middle stop only',zlib.compress(cad.encode(changed)),'[]'))
    again=project_checks.saved_motion_request(db,'qa-slide-transitions',2,'cad-adjustment-reach')
    assert again==dict(mode='adjustment-travel',revision=2,axis='reach',releaseOffsetsMm=[[0,4,0]])
    rechecked=motion.adjustment_travel(db,'qa-slide-transitions',again)
    assert rechecked['status']=='clear' and {r['distanceMm'] for r in rechecked['stations']}=={16,20}
    assert [r[0] for r in project_checks.adjustment_tasks(db,'qa-slide-transitions',2,changed)]==['cad-adjustment-height']
    for row in dogleg['stations']:
        reverse=motion.sweep(db,'qa-slide-transitions',dict(revision=1,name='back from '+row['targetPose'],
                pose=row['targetPose'],moving=dogleg['parts'],purpose='translate',waypointsMm=[[0,4,0],[-10,4,0],[-10,0,0]]))
        assert reverse['status']==row['status'] and reverse['distanceMm']==row['distanceMm']
    nested={'carrier':block([0,0,0]),'shoe':block([3,0,0],'carrier'),'desk':block([80,0,0])}
    rotate=dict(id='turn',label='Turn',kind='pivot',axis=[0,0,1],pivot=[0,0,0],roots=['carrier'],stations=[0,90],reference=0)
    extend=dict(slide,roots=['shoe'],stations=[0,10])
    doc=dict(parts=nested,adjustments=positions.validate([rotate,extend],nested))
    results=list(motion.station_paths(doc,'reach',[[0,2,0]]))
    assert len(results)==2 and np.allclose(results[1][4],[[-2,0,0],[-2,10,0],[0,10,0]])
    for axis,release in [('turn',[]),('made-up',[]),('reach',[[0,0,0]])]:
        try:list(motion.station_paths(doc,axis,release))
        except ValueError:pass
        else:raise AssertionError((axis,release))
    print('Four adjacent travel paths include the middle interference, reverse release, complete moving group and upstream pivot.')

if __name__=='__main__':check()
