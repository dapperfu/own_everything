"""One definition drives distinct, independently placed, revisioned physical parts."""
import math
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def run(folder):
    import cadquery as cq
    import cad_history as cad
    import feature_cad
    import projects
    from project_view import document

    projects.initialize()
    with projects.database() as db:
        pid=projects.create(db,'Three printing fixtures')
        def change(base,key,**what):
            return cad.commit(db,pid,dict(base=base,component=key,message='Fixture change',**what),'QA')
        def reject(r,key,**what):
            try:change(r,key,**what)
            except ValueError:pass
            else:raise AssertionError('Invalid shared part change accepted')
            assert cad.rev(db,pid)[0]==r
        def volume(r,key):
            return cad.detail(db,pid,key,r)['geometry']['volume']
        feature=dict(id='blank',type='cylinder',args=dict(diameter=20,height=4))
        ref=dict(part='washer',feature='blank',parameter='diameter',scale=.5)
        bore=dict(id='bore',type='hole',args=dict(x=0,y=0,diameter=ref))
        spec=dict(material='PETG',process='FDM',print=dict(face='-Z',preset='Functional',reason='Print the washer flat.'))
        r=change(0,'washer',definition=dict(name='Retaining washer',features=[feature,bore],tip=2,manufacturing=spec))
        r=change(r,'left',definition=dict(name='Left washer',instanceOf='washer',placement=dict(origin=[30,0,0])))
        r0=change(r,'right',definition=dict(name='Right washer',instanceOf='left',placement=dict(parent='left',origin=[30,0,0])))
        keys=['washer','left','right']
        before=[volume(r0,k) for k in keys]
        assert all(abs(n-math.pi*300)<1e-5 for n in before),before
        reject(r0,'unknown',definition=dict(instanceOf='missing'))
        reject(r0,'left',edit=dict(kind='parameter',feature='blank',field='height',value=3))
        reject(r0,'left',definition=dict(manufacturing=dict(material='brass')))
        reject(r0,'washer',edit=dict(kind='parameter',feature='blank',field='height',value=dict(part='right',feature='blank',parameter='height')))
        r=change(r0,'washer',edit=dict(kind='parameter',feature='blank',field='diameter',value=24))
        parts=cad.rev(db,pid,r)[1]['parts']
        solids=cad.resolve(parts,keys)
        for key,x in zip(keys,[0,30,60]):
            assert solids[key]['frame'][0][3]==x and solids[key]['features'][1]['args']['diameter']==12
            assert abs(volume(r,key)-math.pi*432)<1e-5 and abs(volume(r0,key)-before[0])<1e-5
            assert parts[key]['features'][1]['args']['diameter']['part']==key
        shape=feature_cad.make(solids['right'])
        step=Path(folder)/'washer.step'
        cq.exporters.export(shape,str(step))
        solid=cq.importers.importStep(str(step)).val()
        assert abs(solid.Volume()-math.pi*432)<1e-5
        assert abs(solid.BoundingBox().xmin-48)<1e-5
        rows=document(db,pid,r,'riding')['data']['parts']['parts']
        assert len(rows)==3 and {p['bom'] for p in rows}=={'washer'} and {p['familyName'] for p in rows}=={'Retaining washer'}
        richer=dict(spec,finish='Deburr')
        r=change(r,'washer',edit=dict(kind='specification',manufacturing=richer))
        assert all(cad.rev(db,pid,r)[1]['parts'][k]['manufacturing']==richer for k in keys)
        reject(r,'washer',edit=dict(kind='supplier',manufacturing=dict(supplier='pcbway',material='Aluminium')))
        r=change(r,'washer',edit=dict(kind='supplier',manufacturing=dict(supplier='pcbway',hold='Verify the specified stock.')))
        supplied=dict(richer,supplier='pcbway',hold='Verify the specified stock.')
        assert all(cad.rev(db,pid,r)[1]['parts'][k]['manufacturing']==supplied for k in keys)
        r=change(r,'left',edit=dict(kind='independent'))
        r=change(r,'washer',edit=dict(kind='parameter',feature='blank',field='height',value=6))
        assert all(abs(volume(r,k)-math.pi*area)<.0000051 for k,area in [('washer',648),('left',432),('right',648)]), {k:volume(r,k) for k in keys}
        assert cad.rev(db,pid,r)[1]['parts']['right']['instanceOf']=='washer'
        assert 'instanceOf' not in cad.rev(db,pid,r)[1]['parts']['left']
        restored=cad.commit(db,pid,dict(base=r,restore=r0,message='Return to shared definition'),'QA')
        assert cad.rev(db,pid,restored)[1]['parts']==cad.rev(db,pid,r0)[1]['parts']
    print('Shared geometry, print specifications, distinct poses, BOM family, STEP, edit propagation, detaching and revision restore passed.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:
        os.environ['BOARD_WORK_DATA']=folder
        run(folder)
