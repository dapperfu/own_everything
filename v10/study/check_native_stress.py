"""Verify component FEA against uniform axial extension, force balance, revision and project scope."""
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def run():
    import cad_history as cad
    import native_stress
    import projects as store
    import project_studies
    import numpy as np
    store.initialize()
    with store.database() as db:
        pid=store.create(db,'Axial extension');other=store.create(db,'Other assembly')
        model=dict(name='Coupon',features=[dict(id='blank',type='block',args=dict(width=40,depth=10,height=6))],
                   tip=1,placement=dict(origin=[8,-13,1],rotation=[0,0,90]),
                   loads=[dict(case='Axial test',face='+X',force=[600,0,0])])
        rev=cad.commit(db,pid,dict(base=0,component='bar',message='Coupon',definition=model),'Test');db.commit()
        job=dict(revision=rev,part='bar',case='Axial test',fixedFace='-X',supportBasis='Clamped test end',
                 modulusMPa=70000.,poisson=0.,materialSource='https://example.org/synthetic-test-material')
        result=native_stress.study(db,pid,job)
        assert np.isclose(result['peakMPa'],10,rtol=1.e-6)
        assert np.isclose(result['displacementMm'],40*10/70000.,rtol=1.e-6)
        assert np.isclose(result['meanLoadedAlongForceMm'],40*10/70000.,rtol=1.e-6)
        assert np.isclose(result['section']['areaMm2'],60) and np.isclose(result['section']['meanNormalMPa'],10)
        assert np.allclose(result['section']['normal'],[0,1,0]) and np.allclose(result['section']['resultantN'],[0,600,0],atol=1e-5)
        part,value,unit=project_studies.recorded_metric(pid,rev,{'bar':cad.rev(db,pid,rev)[1]['parts']['bar']},result['id'],'midplaneMeanNormalMPa')
        assert part=='bar' and unit=='MPa' and np.isclose(value,10)
        assert np.allclose(result['reactionN'],[0,-600,0],atol=1e-5)
        assert result['converged'] and result['stressChange']<1e-6 and result['displacementChange']<1e-6
        field=json.loads(project_studies.field(db,pid,rev,result['id']))
        vertices=np.array(field['verticesMm']);triangles=np.array(field['triangles'])
        assert triangles.max()<len(vertices) and triangles.min()==0
        faces=vertices[triangles]
        normals=np.cross(faces[:,1]-faces[:,0],faces[:,2]-faces[:,0])
        assert (np.einsum('ij,ij->i',normals,faces.mean(axis=1)-vertices.mean(axis=0))>0).all()
        assert np.allclose(np.array(field['vonMisesMPa']),10,rtol=1e-6)
        assert np.allclose(np.ptp(vertices,axis=0),[10,40,6],atol=1e-6)
        # End-loaded cantilever, loaded normal to its short dimension. Compare tip
        # deflection against bending + shear. Peak clamp stresses can be singular.
        from feature_cad import make
        bend=dict(model,features=[dict(id='blank',type='block',args=dict(width=60,depth=8,height=6))],
                  placement={},frame=cad.IDENTITY)
        shape=make(bend)
        load=dict(face='+X',force=[0,0,-10])
        inertia=8*6**3/12
        expected=10*60**3/(3*70000*inertia)+10*60/((5/6)*35000*48)
        result_bend,_=native_stress.solve_mesh(shape,3.8,'-X',load,48,48,70000,0)
        assert np.isclose(result_bend['displacementMm'],expected,rtol=.035),result_bend
        assert np.allclose(result_bend['reactionN'],[0,0,10],atol=1.e-5)
        for args in [(other,rev),(pid,rev+10)]:
            try:project_studies.field(db,*args,result['id']);raise AssertionError('Exposed wrong revision')
            except LookupError:pass
        new=cad.commit(db,pid,dict(base=rev,component='bar',message='Longer',edit=dict(kind='parameter',feature='blank',field='width',value=50)),'Test')
        assert not project_studies.summaries(pid,new,cad.rev(db,pid,new)[1]['parts'])
        for wrong in [dict(fixedFace='+X'),dict(case='Missing case'),dict(modulusMPa=0)]:
            try:native_stress.study(db,pid,dict(job,**wrong));raise AssertionError('Accepted invalid input')
            except ValueError:pass
        print('Axial stress 10 MPa, displacement %.8f mm and 600 N reaction verified on two meshes; historical and cross-project fields isolated.'%result['displacementMm'])


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA']=tmp
        run()
