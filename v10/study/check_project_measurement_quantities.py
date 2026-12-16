"""Fresh-workspace quantities, saved owner values and unit-safe calculation sources."""
import asyncio
from contextlib import ExitStack
import json
import math
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


class MeasurementTests(unittest.TestCase):
    def setUp(self):
        import projects,project_brief,project_chat,project_queue
        self.p=projects;self.brief=project_brief;self.chat=project_chat;self.queue=project_queue
        contexts=ExitStack();self.addCleanup(contexts.close)
        self.db=contexts.enter_context(projects.database())
        self.pid=projects.create(self.db,'Fresh owner measurement workspace')
        self.p.entry(self.db,self.pid,'note-'+self.pid,'note','Use the objects and surface I already own.')
        self.db.commit()
    def ask(self,provider,guide,title=None,**options):
        # (9 Dec) the measurement card is the number kind of the questions tool; each request here is its own turn's batch (five at most a batch)
        self.turn=getattr(self,'turn',0)+1
        request=next(t for t in self.chat.project_tools(self.pid,self.turn,provider) if t.name=='questions')
        data=dict(kind='number',title=title or 'Fixture '+guide,instructions='Record the actual reading.',guide=guide,**options)
        return json.loads(asyncio.run(request.handler({'json':json.dumps({'ask':[data]})}))['content'][0]['text'])['items'][0]['id']
    def answer(self,id,value,unit,revision=0):
        self.p.answer(self.db,self.pid,dict(id=id,unit=unit,value=value,revision=revision));self.db.commit()

    def test_domains_photo_and_compatibility(self):
        self.p.entry(self.db,self.pid,'photo-'+self.pid,'media','Owner reference','image/jpeg',30);self.db.commit()
        img='photo-'+self.pid
        groups=[('width','in',.25,4),('mass','lb',1.125,2),('force','lbf',0,4),('angle','deg',-12.5,6),('friction','1',0,2)]
        for guide,unit,value,n in groups:
            args=dict(unit=unit,photo=img,points=[.1,.2,.3,.4,.7,.8][:n])
            id=self.ask('claude',guide,**args)
            self.answer(id,value,unit)
            q=next(x for x in self.p.detail(self.db,self.pid)['questions'] if x['id']==id)
            self.assertEqual((q['value'],q['unit'],q['answer_unit']),(value,unit,unit))
            self.assertIn(unit,q['quantity']['units'])
            with self.assertRaises(ValueError):self.answer(id,1,'mm' if guide!='width' else 'kg',1)
        # (12 Dec, D9: a confirmed value is never asked again) each further request is its own fact, with its own title
        id=self.ask('codex','angle',title='Hinge angle');self.answer(id,0,'rad')
        id=self.ask('codex','friction',photo=img,title='Pad friction');self.answer(id,1.25,'1')
        with self.assertRaises(ValueError):self.answer(id,-1,'1',1)
        id=self.ask('codex','mass',title='Battery mass')
        with self.assertRaises(ValueError):self.answer(id,0,'kg')
        self.assertRaises(ValueError,self.ask,'codex','mass',unit='mm',title='Cell mass')
        self.assertRaises(ValueError,self.ask,'codex','width',photo=img,title='Rail width')
        self.assertRaises(ValueError,self.ask,'codex','angle',photo=img,points=[.1,.2,.3,.4],title='Fork angle')
        self.assertRaises(ValueError,self.ask,'codex','friction',photo='not-owned',points=[.1,.2],title='Tyre friction')
        self.assertRaises(ValueError,self.ask,'codex','force',points=[0,0],title='Spring force')

    def test_pinned_numbers_and_units_flow_into_both_generators_calculator(self):
        from project_calculations import calculate
        values=[('mass',2.5,'lb','kg',1.133980925),('force',1.25,'lbf','N',5.560277019075625),
                ('angle',-90,'deg','rad',-math.pi/2),('friction',0,'1','1',0),('width',.25,'in','mm',6.35)]
        ids={}
        for guide,value,unit,_,_ in values:
            id=self.ask('codex',guide);self.answer(id,value,unit);ids[guide]=id
        first,_=self.queue.enqueue(self.db,self.pid,'Use my first measured readings.','fixture-original-source','claude')
        self.db.commit();self.answer(ids['mass'],365,'g',1)
        second,_=self.queue.enqueue(self.db,self.pid,'Use my corrected mass.','fixture-corrected-source','codex')
        self.db.commit()
        def calc(mid,provider,guide,r,output):
            tool=next(t for t in self.chat.project_tools(self.pid,mid,provider) if t.name=='calculate')
            body=dict(revision=0,title='Read '+guide,inputs={'x':{'measurement':f'measurement:{ids[guide]}:{r}'}},expression='x',outputUnit=output)
            return json.loads(asyncio.run(tool.handler({'json':json.dumps(body)}))['content'][0]['text'])
        for guide,value,unit,out,converted in values:
            got=calc(first,'claude',guide,1,out)
            self.assertAlmostEqual(got['value'],converted)
            self.assertEqual((got['inputs'][0]['value'],got['inputs'][0]['unit']),(value,unit))
        self.assertAlmostEqual(calc(second,'codex','mass',2,'kg')['value'],.365)
        from project_analysis_records import panel
        result=panel(self.db,self.pid,0,dict(cases={},missing={}))
        ownerInputs=[i for record in result['calculations'] for i in record['inputs'] if i.get('measurement','').startswith(f"measurement:{ids['mass']}:")]
        earlier=next(i for i in ownerInputs if i['measurement'].endswith(':1'))
        self.assertEqual(earlier['newerReading'],dict(value=365,unit='g',revision=2))
        self.assertEqual((earlier['value'],earlier['unit']),(2.5,'lb'))
        self.assertNotIn('newerReading',next(i for i in ownerInputs if i['measurement'].endswith(':2')))
        self.assertRaises(ValueError,calc,second,'codex','mass',1,'kg')
        self.assertRaises(ValueError,calc,first,'claude','mass',2,'kg')
        with self.assertRaises(ValueError):calc(second,'codex','mass',2,'N')
        other=self.p.create(self.db,'Different project')
        with self.assertRaises(ValueError):
            calculate(self.db,other,dict(revision=0,title='Cross project',inputs={'x':{'measurement':f"measurement:{ids['mass']}:2"}},expression='x',outputUnit='kg'),message=second)
        self.assertEqual(next(row['reading'] for row in self.brief.view(self.db,self.pid)['readings'] if row['source']==f"measurement:{ids['friction']}:1"),'0 unitless')
        self.assertEqual(next(row['reading'] for row in self.brief.view(self.db,self.pid)['readings'] if row['source']==f"measurement:{ids['angle']}:1"),'-90°')

    def test_lever_trial_cites_the_original_answer_for_each_followup(self):
        manifest=Path(__file__).parent/'generator_trials'/'briefs.json'
        trial=next(item for item in json.loads(manifest.read_text()) if item['name']=='Bench lever calibration')
        pid=self.p.create(self.db,trial['name'])
        self.p.entry(self.db,pid,self.p.uid(),'note',trial['brief'])
        initial,_=self.queue.enqueue(self.db,pid,trial['request'],self.p.uid(),'codex')
        self.db.commit()
        self.assertEqual(len(trial['followups']),2)
        readings=trial['ownerReadings']
        self.assertEqual([(r['beforeFollowup'],r['value'],r['unit']) for r in readings],[(1,2.5,'lb'),(2,365,'g')])
        self.assertEqual(readings[0]['question'],readings[1]['question'])
        q=self.p.ask(self.db,pid,readings[0]['question'],'Weigh the removable piece.',readings[0]['guide'])
        turns=[]
        for number,reading in enumerate(readings,1):
            self.p.answer(self.db,pid,dict(id=q,revision=number-1,value=reading['value'],unit=reading['unit']))
            mid,_=self.queue.enqueue(self.db,pid,trial['followups'][reading['beforeFollowup']-1],self.p.uid(),'codex')
            self.db.commit();turns.append((mid,reading,'measurement:'+q+':'+str(number)))
        def call(mid,name,args):
            tool=next(t for t in self.chat.project_tools(pid,mid,'codex') if t.name==name)
            return json.loads(asyncio.run(tool.handler(args))['content'][0]['text'])
        self.assertRaises(ValueError,call,initial,'brief_source',{'key':turns[0][2]})
        self.assertRaises(ValueError,call,turns[0][0],'brief_source',{'key':turns[1][2]})
        for (mid,reading,key),expected in zip(turns,[1.3344664845781502,.42953127]):
            source=call(mid,'brief_source',{'key':key})
            self.assertEqual((source['question'],source['value'],source['unit']),(q,reading['value'],reading['unit']))
            result=call(mid,'calculate',{'json':json.dumps(dict(revision=0,title='Bench lever torque',inputs={
                'mass':{'measurement':key},'gravity':dict(value=9.80665,unit='m/s2',basis='Specified in brief'),
                'arm':dict(value=120,unit='mm',basis='Horizontal arm in brief')},expression='mass*gravity*arm',outputUnit='N*m'))})
            self.assertAlmostEqual(result['value'],expected,places=12)
            mass=result['inputs'][0]
            self.assertEqual(mass['measurement'],source['key'])
            snapshot=self.brief.view(self.db,pid,mass['briefVersion'])
            self.db.commit()  # view() may save a brief snapshot; the dashboard commits when its request ends
            self.assertEqual(snapshot['readings'][0]['source'],key)



if __name__=='__main__':
    os.environ['BOARD_QUESTIONS_TIMER']='off'          # (no detached deadline timers writing into the temporary folder while it is removed)
    with tempfile.TemporaryDirectory() as folder:
        os.environ['BOARD_WORK_DATA']=folder
        import projects
        projects.initialize()
        unittest.main()
