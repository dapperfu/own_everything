"""Follow durable project chat and Activity results to their own CAD revision and position."""
import asyncio
import json
import math
import os
from pathlib import Path
import sys
import tempfile
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def run():
    import cad_history as cad
    import common, project_analysis_records as records, project_chat, project_queue, projects
    projects.initialize()
    names=['Pull +X / A&B (Ø)','Push? #2 +Z']
    with projects.database() as db:
        pid=projects.create(db,'Two-position result links')
        model=dict(name='Coupon',features=[dict(id='blank',type='block',args=dict(width=60,depth=20,height=3))],tip=1,
                   loads=[dict(case=names[0],face='+X',force=[120,0,0]),dict(case=names[1],face='+Z',force=[0,0,-12])])
        r=cad.commit(db,pid,dict(base=0,component='bar',message='Coupon',definition=model),'Test')
        r=cad.commit(db,pid,dict(base=r,message='Slide',adjustments=[dict(id='travel',label='Travel',kind='slide',axis=[0,1,0],
                     roots=['bar'],stations=[0,10],reference=0)]),'Test')
        mid,_=project_queue.enqueue(db,pid,'Verify the two calculations and both load cases.','exact-result-regression','codex')
    tools={t.name:t for t in project_chat.project_tools(pid,mid,'codex')}
    def invoke(tool,payload):
        reply=asyncio.run(tools[tool].handler({'json':json.dumps(dict(payload,revision=r))}))
        assert not reply.get('isError'),reply
        return json.loads(reply['content'][0]['text'])
    inputs=dict(F=dict(value=120,unit='N',basis='Specified bench load'),
                arm=dict(part='bar',feature='blank',parameter='width'))
    moment=dict(title='Moment + force / M&F (Ø)',expression='F*arm',inputs=inputs,outputUnit='N*m')
    a=invoke('calculate',moment);b=invoke('calculate',dict(moment,title='Half? #2 + M',expression='F*arm/2'))
    alias=invoke('calculate',moment)
    c=invoke('check',dict(mode='load-case',case=names[0],aboutMm=[0,5,0]))
    d=invoke('check',dict(mode='load-case',case=names[1],pose='position-1',aboutMm=[5,5,2]))
    directory=projects.ROOT/'workspaces'/pid/'work'/'jobs'
    jobs=common.job_list(directory=directory)
    traces={j['id']:j['geometryCheck'] for j in jobs}
    receipts=[]
    for result in (a,b,alias,c,d):
        url=urlsplit(result['viewerUrl'])
        params=parse_qs(url.fragment)
        result_kind='calc' if 'calc' in params else 'load'
        key=params[result_kind][0];trace=traces[key]
        assert url.path==f'/p/{pid}/' and parse_qs(url.query)['rev']==[str(r)]
        assert parse_qs(url.query).get('pose',['riding'])==[trace.get('pose','riding')]
        receipts.append(dict(href=result['viewerUrl'],id=key,trace=trace))
    assert math.isclose(a['value'],7.2) and math.isclose(b['value'],3.6)
    assert c['resultantN']==[120,0,0] and c['momentNm']==[0,.18,-.6],c
    assert d['resultantN']==[0,0,-12] and d['momentNm']==[-.18,.3,0],d
    with projects.database() as db:
        db.execute("UPDATE project_message SET state='done',reply='Both cases and calculations are saved.' WHERE id=?",(mid,))
        history=project_queue.history(db,pid)
        assert [p['href'] for p in history[-1]['artifacts']]==[p['href'] for p in receipts]
        db.execute('DELETE FROM project_message_artifact WHERE message=?',(mid,))
        restored=project_queue.history(db,pid)[-1]['artifacts']
        assert {v['href'] for v in restored}=={v['href'] for v in receipts}
        assert any('about [5, 5, 2] mm' in v['label'] for v in restored)
        newer=cad.commit(db,pid,dict(base=r,component='bar',message='Wider',edit=dict(kind='parameter',feature='blank',field='depth',value=24)),'Test')
        calcs,_,loads=records.evidence(db,pid,r)
        assert len(calcs)==2 and len(loads)==2
        assert {j for row in calcs for j in [row['id'],*row.get('aliases',[])]}=={v['id'] for v in receipts[:3]}
        assert records.evidence(db,pid,newer)[2]==[]
        other=projects.create(db,'Independent project')
        assert records.evidence(db,other,r)==([],[],[]) and project_queue.history(db,other)==[]
    return dict(pid=pid,revision=r,newer=newer,items=receipts)


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as sandbox:
        os.environ['BOARD_WORK_DATA']=sandbox
        run()
    print('Two calculations, alias, two applied cases, moment pivots, earlier chat restoration and project isolation passed.')
