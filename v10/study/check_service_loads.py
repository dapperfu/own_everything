"""Verify surface-anchored forces and service strokes against independent simple solids."""
import math
import os
from pathlib import Path
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def run():
    import numpy as np
    import projects as store
    import cad_history as cad
    import project_analysis as analysis
    import project_motion as motion
    import project_checks
    import native_stress
    store.initialize()
    with store.database() as db:
        pid=store.create(db,'Roller pull')
        fixed=dict(type='cylinder',id='stock',args=dict(diameter=20,height=4))
        load=dict(case='Pull',boundsPoint=[.5,1,.5],forceFrame='world',force=[2,0,0])
        model=dict(name='Roller',features=[fixed],tip=1,placement=dict(origin=[20,10,5],rotation=[90,0,0]),loads=[load])
        rid=cad.commit(db,pid,dict(base=0,component='roll',definition=model,message='Rotated roller'),'Trial')
        def check(rid):return analysis.case_result(db,pid,dict(revision=rid,case='Pull',aboutMm=[20,8,5]))
        report=check(rid)
        assert report['complete'] and np.allclose(report['applied'][0]['atMm'],[20,8,15])
        assert np.allclose(report['resultantN'],[2,0,0]) and np.allclose(report['momentNm'],[0,.02,0])
        assert not cad.rev(db,pid,rid)[1]['parts']['roll']['loadAnchorIssues']
        invalid=cad.commit(db,pid,dict(base=rid,component='roll',definition=dict(loads=[dict(load,boundsPoint=[.5,.5,.5])]),
                           message='Interior point'),'Trial')
        assert not check(invalid)['complete'] and cad.rev(db,pid,invalid)[1]['parts']['roll']['loadAnchorIssues']==['Pull']
        assert check(rid)['complete']
        try:native_stress.study(db,pid,dict(revision=rid,case='Pull',part='roll',fixedFace='-Z'))
        except ValueError as exc:assert 'distributed load' in str(exc)
        else:raise AssertionError('A point force was analyzed as a planar traction')
        pid=store.create(db,'Service pin')
        ring=dict(name='Receiver',features=[dict(id='blank',type='cylinder',args=dict(diameter=20,height=8)),dict(id='guide',type='hole',args=dict(x=0,y=0,diameter=6.4))],tip=2)
        r=cad.commit(db,pid,dict(base=0,component='ring',definition=ring,message='Guide'),'Trial')
        pin=dict(name='Pin',features=[dict(id='pin',type='cylinder',args=dict(diameter=6,height=12))],tip=1,placement=dict(parent='ring',origin=[0,0,-2]))
        r=cad.commit(db,pid,dict(base=r,component='pin',definition=pin,message='Removable pin'),'Trial')
        def test(name,offset):
            return motion.sweep(db,pid,dict(revision=r,name=name,moving=['pin'],purpose='remove',offsetMm=offset))
        passed=test('Withdraw',[0,0,20])
        test('Lift the pin clear',[0,0,20])
        try:test('Withdraw',[4,0,0])
        except ValueError as exc:assert 'different motion' in str(exc)
        else:raise AssertionError('A name collision replaced a distinct motion.')
        partial=test('Partial',[0,0,1]);blocked=test('Sideways',[8,0,0])
        assert passed['verified'] and passed['stationary']==['ring'] and passed['pairsChecked']==1
        assert not partial['verified'] and not blocked['verified'] and blocked['status']=='interference'
        # Migrate both historical addition conventions without changing a checked solid.
        from project_checks import sequential_sum, compensated_sum, solid_signature, evidence_current
        _,saved=cad.rev(db,pid,r)
        components=saved['parts']
        for accumulator in (sequential_sum,compensated_sum):
            resolved=cad.resolve(components,list(components),transform_sum=accumulator)
            previous=solid_signature(dict(native=resolved,meshes={k:p['mesh'] for k,p in components.items()}))
            assert evidence_current(db,pid,components,dict(revision=r,signature=previous),None,{})
        assert not evidence_current(db,pid,components,dict(revision=r,signature='0'*64),None,{})
        assert len(list(project_checks.motion_tasks(db,pid,r,cad.rev(db,pid,r)[1]['parts'])))==2
        later=cad.commit(db,pid,dict(base=r,component='pin',edit=dict(kind='parameter',feature='pin',field='height',value=11),message='Shorter pin'),'Trial')
        reviews=list(project_checks.motion_tasks(db,pid,later,cad.rev(db,pid,later)[1]['parts']))
        assert len(reviews)==3 and all(c[2]=='Recheck service travel' for c in reviews)
        # Reproduce historical tests by immutable motion identity, including their
        # exact stroke and removed-part basis, even after an unrelated feature edit.
        from project_checks import saved_motion_request,rerun_motion
        tasks=list(project_checks.motion_tasks(db,pid,later,cad.rev(db,pid,later)[1]['parts'],include_request=True))
        good=next(t for t in tasks if t[4]['operation']['offsetMm']==[0,0,20])
        desired=saved_motion_request(db,pid,later,good[0])
        assert desired['moving']==['pin'] and desired['purpose']=='remove' and desired['revision']==later
        db.commit()
        assert rerun_motion(pid,later,good[0])['verified']
        assert good[0] not in {t[0] for t in project_checks.motion_tasks(db,pid,later,cad.rev(db,pid,later)[1]['parts'])}
        tight=cad.commit(db,pid,dict(base=later,component='ring',edit=dict(kind='parameter',feature='guide',field='diameter',value=5),message='Reduce bore'),'Trial')
        db.commit()
        collision=rerun_motion(pid,tight,good[0])
        assert not collision['verified'] and collision['status']=='interference'
        ongoing=next(t for t in project_checks.motion_tasks(db,pid,tight,cad.rev(db,pid,tight)[1]['parts']) if t[0]==good[0])
        assert ongoing[2]=='Verify service travel' and 'Seated overlap' in ongoing[3]
        extra=cad.commit(db,pid,dict(base=tight,component='cover',definition=dict(name='Cover',features=[dict(id='cover',type='block',args=dict(width=10,depth=20,height=2))],tip=1),message='Removable cover'),'Trial')
        motion.sweep(db,pid,dict(revision=extra,name='Open cover first',moving=['pin'],purpose='remove',offsetMm=[0,0,23.75],
                                 removed=['cover'],removalBasis='Release the cover and put it aside.'))
        db.commit()
        modified=cad.commit(db,pid,dict(base=extra,component='ring',edit=dict(kind='parameter',feature='guide',field='diameter',value=6.4),message='Restore guide bore'),'Trial')
        details=next(t for t in project_checks.motion_tasks(db,pid,modified,cad.rev(db,pid,modified)[1]['parts'],include_request=True) if t[1]=='Open cover first')
        assert details[4]['sourceRevision']==extra and details[4]['previousStatus']=='interference'
        replay=saved_motion_request(db,pid,modified,details[0])
        assert replay['removed']==['cover'] and replay['removalBasis']=='Release the cover and put it aside.' and replay['offsetMm']==[0,0,23.75]
        db.commit()
        outcome=rerun_motion(pid,modified,details[0])
        assert outcome['verified'] and outcome['stationary']==['ring'] and outcome['removed']==['cover'] and outcome['distanceMm']==23.75
        try:saved_motion_request(db,store.create(db,'Unrelated project'),modified,details[0])
        except (ValueError,LookupError):pass
        else:raise AssertionError('Cross-project service operation was exposed')
        # A smaller steel foot loads only its footprint on a recessed shelf, not the top rim.
        puckproj=store.create(db,'Pocket contact');rr=0
        def put(key,model):
            nonlocal rr
            rr=cad.commit(db,puckproj,dict(base=rr,component=key,message=key,definition=model),'Fixture')
        put('nest',dict(name='Nest',features=[dict(id='outside',type='cylinder',args=dict(diameter=40,height=13)),
                 dict(id='recess',type='counterbore',args=dict(x=0,y=0,diameter=32.8,depth=10,top=True))],tip=2))
        put('puck',dict(name='Puck',features=[dict(id='steel',type='cylinder',args=dict(diameter=32,height=18))],tip=1,
                        placement=dict(parent='nest',origin=[.2,0,3])))
        force=dict(case='Resting weight',force=[0,0,-1.0787315],contact=dict(part='puck',pointMm=[0,0,3]))
        put('nest',dict(loads=[force]))
        data=dict(revision=rr,case='Resting weight');exact=analysis.case_result(db,puckproj,data)
        assert exact['complete'] and len(exact['applied'])==1
        footprint=exact['applied'][0];assert abs(footprint['area']-math.pi*16**2)<1e-6
        assert math.dist(footprint['atMm'],[.2,0,3])<1e-6 and abs(footprint['normalForceN']-1.0787315)<1e-7 and footprint['rings']
        assert abs(exact['momentNm'][1]-1.0787315*.2/1000)<1e-8
        assert footprint['atMm'][1]==0. and exact['momentNm'][0]==0.
        from project_analysis_records import balance
        loads=[dict(at=[100,0,0],force=[0,v,0]) for v in (1e5,1e-12,-1e5)]
        for order in (loads,loads[::-1],[loads[2],loads[0],loads[1]]):
            total=balance(order,[0,0,0])
            assert total['resultantN'][1]==1e-12 and math.isclose(total['momentNm'][2],1e-13)
        elevated=rr
        for z in (3.4,2.9):
            put('puck',dict(placement=dict(parent='nest',origin=[.2,0,z])))
            missing=analysis.case_result(db,puckproj,dict(data,revision=rr));assert not missing['complete'] and not missing['applied']
        assert analysis.case_result(db,puckproj,dict(data,revision=elevated))['complete']
        try:cad.commit(db,puckproj,dict(base=rr,removeComponents=['puck'],message='Remove bearing reference'),'Fixture')
        except ValueError as exc:assert 'nest' in str(exc)
        else:raise AssertionError('The contact target was removed without resolving its dependency')
        print('Tangent load on a real curved face, world force/moment, missing anchor, straight withdrawal, partial stroke, collision and revision invalidation passed.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA']=tmp
        run()
