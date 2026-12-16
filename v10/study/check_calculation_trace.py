"""CAD-driven hand checks and applied forces reach the same project Activity shown in the viewer."""
import asyncio
import json
import math
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def run():
    import cad_history as cad
    import common, project_calculations as calc, project_chat, projects
    projects.initialize()
    with projects.database() as db:
        pid=projects.create(db,'Measured coupon')
        model=dict(name='Coupon',features=[dict(id='blank',type='block',args=dict(width=60,depth=20,height=3))],tip=1,
                   loads=[dict(case='Pull',face='+X',force=[120,0,0])])
        r=cad.commit(db,pid,dict(base=0,component='bar',message='Coupon',definition=model),'Test')
        new=cad.commit(db,pid,dict(base=r,component='bar',message='Wider',edit=dict(kind='parameter',feature='blank',field='depth',value=24)),'Test')
        def parameter(n):return dict(part='bar',feature='blank',parameter=n)
        inputs=dict(F=dict(value=120,unit='N',basis='Specified bench load'),width=parameter('depth'),thickness=parameter('height'))
        stress=dict(revision=r,title='Nominal axial stress',expression='F/(width*thickness)',inputs=inputs,outputUnit='MPa')
        assert abs(calc.calculate(db,pid,stress)['value']-2)<1e-10
        assert abs(calc.calculate(db,pid,dict(stress,revision=new))['value']-5/3)<1e-10
        for bad in (dict(stress,expression='F+width+thickness'),dict(stress,expression='F**2000'),dict(stress,outputUnit='mm'),
                    dict(stress,expression='getattr(F,"a")'),dict(stress,expression='1/0'),dict(stress,revision=0)):
            try:calc.calculate(db,pid,bad)
            except ValueError:pass
            else:raise AssertionError(bad)
        extra=dict(inputs,L=parameter('width'),E=dict(value=70.5,unit='GPa',basis='Published 5754 data'))
        extension=dict(stress,title='Uniform extension',inputs=extra,expression='F*L/(width*thickness*E)',outputUnit='mm')
        assert math.isclose(calc.calculate(db,pid,extension)['value'],.001702127659574468)
        pre=dict(revision=0,title='Applied moment',inputs=dict(F=inputs['F'],arm=dict(value=50,unit='mm',basis='Brief')),
                 expression='F*arm',outputUnit='N*m')
        assert math.isclose(calc.calculate(db,pid,pre)['value'],6.)
    tools={t.name:t for t in project_chat.project_tools(pid,101,'codex')}
    for name,payload in [('calculate',stress),('check',dict(revision=r,mode='load-case',case='Pull'))]:
        reply=asyncio.run(tools[name].handler({'json':json.dumps(payload)}))
        assert not reply.get('isError'),reply
        public=json.loads(reply['content'][0]['text'])
        assert '_trace' not in public
    directory=projects.ROOT/'workspaces'/pid/'work'/'jobs'
    jobs=common.job_list(directory=directory)
    traces={j['geometryCheck']['kind']:j for j in jobs}
    assert traces['calculation']['geometryCheck']['value']==2 and traces['calculation']['tags']['parts']==['bar']
    force=traces['load-case']['geometryCheck']
    assert force['parts']==['bar'] and force['revision']==r and force['applied'][0]['atMm']==[60,10,1.5]
    print('Project Activity retains exact revision inputs, dimensional arithmetic, solved numeric results and force anchor coordinates.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:
        os.environ['BOARD_WORK_DATA']=d
        run()
