"""Known reaction moments, marginal tipping, crooked support planes and unavailable friction."""
import math
import os
from pathlib import Path
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def run():
    import cad_history as cad
    import projects,project_stability as checks
    projects.initialize()
    with projects.database() as db:
        pid=projects.create(db,'Adjustable balance fixture');r=0
        def block(key,xyz,origin,parent=None):
            nonlocal r
            r=cad.commit(db,pid,dict(base=r,component=key,message=key,definition=dict(name=key,tip=1,
                        features=[dict(id='blank',type='block',args=dict(zip(['width','depth','height'],xyz)))],
                        placement=dict(origin=origin,**({'parent':parent} if parent else {})))),'Test')
        block('base',[100,80,10],[-50,-40,0]);block('probe',[20,20,20],[40,30,10],'base')
        r=cad.commit(db,pid,dict(base=r,message='Extend probe',adjustments=[dict(id='reach',label='Reach',kind='slide',axis=[1,0,0],stations=[0,60],reference=0,roots=['probe'])]),'Test')
        q=dict(revision=r,title='Tug stability',supportPlane=dict(pointMm=[0,0,0],normal=[0,0,1]),
               pull=dict(part='probe',pointMm=[10,10,20],magnitudeN=2),masses=[dict(parts=['base'],densityKgM3=[5000,7500],basis='Known fixture'),dict(parts=['probe'],massKg=[.5,1.0],basis='Payload range')])
        home=checks.solve(db,pid,q)
        assert home['status']=='conditional' and all(math.isclose(a,b) for a,b in zip(home['massKg'],[.9,1.6])) and home['contacts']==['base']
        assert math.isclose(home['gravityMomentNm'],.9*9.80665*.040)
        ext=checks.solve(db,pid,dict(q,pose='position-1'))
        assert math.isclose(ext['gravityMomentNm'],(.4*.050-1*.010)*9.80665) and math.isclose(ext['appliedMomentNm'],.060)
        assert math.isclose(ext['minFrictionRequired'],2/(.9*9.80665))
        passed=checks.solve(db,pid,dict(q,frictionLowerBound=.3,frictionBasis='Measured on fixture'))
        assert passed['status']=='meets inputs'
        assert checks.solve(db,pid,dict(q,frictionLowerBound=.01,frictionBasis='Test surface'))['status']=='fails inputs'
        farchecks=[q['masses'][0],dict(q['masses'][1],centreBoundsMm=[[0,10,10],[25,10,10]])]
        far=checks.solve(db,pid,dict(q,pose='position-1',masses=farchecks))
        assert math.isclose(far['gravityMomentNm'],(.4*.05-1*.025)*9.80665)
        batch=checks.run_checks(db,pid,dict(q,poses='all'))
        assert {k['pose'] for k in batch['checks']}=={'riding','position-1'}
        assert len(list((cad.review_folder(pid,r)/'stability').glob('*.json')))==2
        for changes in [dict(masses=q['masses'][:1]),dict(pull=dict(q['pull'],pointMm=[10,10,10])),dict(supportPlane=dict(pointMm=[0,0,1],normal=[0,0,1]))]:
            try:checks.solve(db,pid,dict(q,**changes))
            except ValueError:pass
            else:raise AssertionError(changes)
    print('Exact support contacts, loaded mass ranges, pose dependence, overhanging centers, unknown friction and invalid assumptions verified.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:
        os.environ['BOARD_WORK_DATA']=d
        run()
