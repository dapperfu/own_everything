"""Owner-only briefs, queued turns, real original text and immutable enhancement."""
import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def run():
    import projects as p, project_queue as q, project_brief as brief, brief_editor as editor
    p.initialize()
    with p.database() as db:
        pid=p.create(db,'Camera','codex');other=p.create(db,'Other')
        p.entry(db,other,p.uid(),'note','Private unrelated project')
        assert brief.view(db,pid)['state']=='empty'
        photo=p.uid();p.entry(db,pid,photo,'media','Front.png','image/png',50)
        p.entry(db,pid,p.uid(),'note','Make the rail 60 mm long.')
        user='Hold 5 kg.\n\nKeep this line.'
        text=user+f'\n\nAttachment [{photo}] Front.png (image/png)\nOriginal file: /private/test.png'
        first,_=q.enqueue(db,pid,text,'original-message01','codex',source_text=user,attachments=[photo]);v1=brief.turn_version(db,pid,first)
        assert q.enqueue(db,pid,'Duplicate retry','original-message01','codex')==(first,False)
        v=brief.view(db,pid);assert len(v['versions'])==1 and v['state']=='pending'
        assert v['sources'][-1]['text']==user and v['sources'][-1]['attachments']==[photo] and '/private/' not in str(v)
        db.execute("UPDATE project_message SET reply='Make it 800 kg and 500 mm',state='done' WHERE id=?",(first,))
        qid=p.ask(db,pid,'Hole span','Measure the rail','spacing','mm');assert brief.view(db,pid)['version']==v1
        second,_=q.enqueue(db,pid,'Use 70 mm in place of 60 mm.','second-message01','codex');v2=brief.turn_version(db,pid,second)
        assert v2==v1+1 and brief.view(db,pid,v1)['sources']==v['sources']
        p.answer(db,pid,dict(id=qid,revision=0,value=8.5,unit='mm'));v3=brief.view(db,pid)['version']
        p.answer(db,pid,dict(id=qid,revision=1,value=9,unit='mm'));v4=brief.view(db,pid)['version']
        assert v4==v3+1 and [x['text'] for x in brief.view(db,pid)['sources'] if x['kind']=='measurement']==['Hole span: 8.5 mm','Hole span: 9 mm']
        assert '800 kg' not in str(brief.view(db,pid)) and 'unrelated' not in str(brief.view(db,pid))
        assert brief.legacy_text(text,{photo})==(user,[photo]) and brief.legacy_text(text,set())==(text,[])
        assert brief.view(db,pid,v1)['current']==v4
        assert [m['briefVersion'] for m in q.history(db,pid)]==[v1,v2]
        assert all('briefVersion' not in m for m in q.history(db,pid,through=second))
    # A missing picture and a skipped or undecodable audio window cannot be reported as a complete synthesis.
    vid=dict(kind='media',id='video',key='entry:video',text='Workstation.mp4',mime='video/mp4')
    pic=dict(kind='media',id='photo',key='entry:photo',text='Profile.png',mime='image/png')
    async def coverage(items,visits,audio=True):
        async def generate(prompt,instructions,tools,**kwargs):
            for eid,sec in visits:await tools[0].handler(dict(id=eid,seconds=sec))
            return '{"requirements":[],"open":[]}'
        def decode(db,pid,eid,seconds,language):
            if eid=='photo':raise ValueError('bad photo')
            window=int(seconds//45)*45;clip=dict(status='transcribed' if audio else 'unavailable',segments=[])
            if window==0:clip['nextSeconds']=45
            return {'content':[{'type':'image'},{'type':'text','text':'Local automatic transcript · '+json.dumps(clip)}]}
        with patch('codex_generator.generate',generate), patch('project_media.visual',decode):
            return await editor.synthesis(pid,'codex',items,None)
    for items,order,heard,missing in [([vid],[('video',48)],True,'0 s'),([vid],[('video',1)],True,'45 s'),
            ([vid],[('video',0),('video',45)],False,'0 s'),([pic],[('photo',0)],True,'Profile.png')]:
        try:asyncio.run(coverage(items,order,heard))
        except editor.IncompleteMedia as exc:assert missing in str(exc)
        else:raise AssertionError('Incomplete original was marked reviewed')
    assert asyncio.run(coverage([vid],[('video',48),('video',3),('video',5)]))=={'requirements':[],'open':[]}
    with p.database() as db:
        assert brief.view(db,pid,v3)['readings'][0]['reading']=='8.5 mm'
        assert brief.view(db,pid,v4)['readings'][0]['value']==9
        met=p.create(db,'Metrology');photoid=p.uid();p.entry(db,met,photoid,'media','Instrument.jpg','image/jpeg',30)
        question=p.ask(db,met,'Slot: calibrated reading','Read the marked points','spacing','mm',photoid,[0,.2,1,.2])
        p.answer(db,met,dict(id=question,revision=0,value=1.23456789,unit='in'))
        actual=brief.view(db,met)['readings'][0]
        assert actual['reading']=='1.23456789 in' and actual['value']==1.23456789 and actual['title']=='Slot: calibrated reading'
        assert actual['photo']==photoid and actual['points']==[0,.2,1,.2]
        assert brief.current_readings([dict(key='measurement:old:3',kind='measurement',question='old',text='Slot: edge: 5.2 mm')])[0]['title']=='Slot: edge'
        oldq=p.ask(db,met,'Old gauge span','Width','width','mm')
        db.execute('UPDATE question SET value=?,answer_unit=?,revision=1 WHERE id=?',(10.123456789,'mm',oldq))
        pinned=brief.view(db,met);digest=pinned['sourceDigest']
        assert any(r.get('value')==10.123456789 and r['reading']=='10.123456789 mm' for r in pinned['readings'])
        p.answer(db,met,dict(id=oldq,revision=1,value=8.1,unit='mm'))
        old=brief.view(db,met,pinned['version'])
        assert old['sourceDigest']==digest and any(r.get('value')==10.123456789 for r in old['readings'])
    calls=[]
    async def compiler(project,provider,items,prev):
        assert project==pid and provider=='codex' and not any('800 kg' in s['text'] for s in items)
        if calls:assert prev and prev['brief']['requirements']
        calls.append(tuple(s['key'] for s in items));return {'requirements':[{'text':items[-1]['text'],'sources':[items[-1]['key']]}],'open':[]}
    with patch.object(editor,'synthesis',compiler):
        def prepare():return asyncio.run(editor.prepare(pid,v1,'codex'))
        with ThreadPoolExecutor(4) as pool:results=list(pool.map(lambda _:prepare(),range(4)))
        assert len(calls)==1 and all(r==results[0] for r in results)
        with p.database() as db:
            db.execute("UPDATE project_message SET state='pending' WHERE id=?",(first,))
            db.execute("UPDATE brief_turn SET basis='enhanced' WHERE message=?",(first,))
            assert brief.view(db,pid)['active']['version']==v1
            assert not brief.view(db,pid)['uses'] and brief.view(db,pid,v1)['uses'][0]['message']==first
            assert p.agent_detail(db,pid)['workingBrief']['version']==v4
        previous=results[0]['requirements']
        assert editor.validate('{"unchanged":true}',{'key'},previous,{})==previous
        question={'text':'Which size?','sources':['key'],'evidence':'I am unsure of the size'}
        output={'requirements':[],'open':[question]}
        assert editor.validate(json.dumps(output),{'key'},None,{'key':'No questions.'})['open']==[]
        assert editor.validate(json.dumps(output),{'key'},None,{'key':'I am unsure of the size here.'})['open'][0]['text']=='Which size?'
        asyncio.run(editor.prepare(pid,v2,'codex'));assert len(calls)==2
    async def unavailable(*a):raise ValueError('offline fixture')
    with patch.object(editor,'synthesis',unavailable):
        fallback=asyncio.run(editor.prepare(pid,v4,'codex'));assert not fallback['requirements'] and len(fallback['inputs'])==6
    with p.database() as db:
        assert brief.view(db,pid,v1)['state']=='ready' and brief.view(db,pid)['state']=='unavailable'
        for i in range(53):q.enqueue(db,pid,'Followup '+str(i),'message-extra-'+str(i),'codex')
        top=brief.view(db,pid);assert any(s['text']==user for s in top['sources']);assert len(q.history(db,pid))==50
        p.entry(db,pid,p.uid(),'media','capture.mp4','video/mp4',800);assert top['version']<brief.view(db,pid)['version']
        # (12 Dec, D8) a console message names its turn and is no brief input
        event=dict(k='user',seq=8,c=1,t=12.3,x='Make a legacy part.')
        assert brief.capture_console(db,event)=='console:1:8' and brief.capture_console(db,event)=='console:1:8'
        assert not [r for r in brief.view(db,p.BOARD)['sources'] if r['kind']=='prompt']
        assert not any('legacy' in s['text'] for s in brief.view(db,pid)['sources'])
    try:editor.validate('{"requirements":[{"text":"A claim","sources":["made-up"]}],"open":[]}',{'known'})
    except ValueError:pass
    else:raise AssertionError('unverified source key accepted')
    print('Exact owner inputs, historical snapshots, turn pinning, scope, measurements, retries and parallel compilation verified.')

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:
        os.environ['BOARD_WORK_DATA']=folder;run()
