"""One checked geometry plan survives independent requests and supplies every guide format."""
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def run():
    import cad_history as cad
    import guide_jobs as jobs
    import projects as p
    p.initialize()
    with p.database() as db:
        pid=p.create(db,'Assembly worker fixture')
        def save(base,key,definition):
            return cad.commit(db,pid,dict(base=base,component=key,message='Add '+key,definition=definition),'Fixture')
        block=dict(id='stock',type='block',args=dict(width=10,depth=10,height=3))
        first=save(0,'base',dict(name='Base',features=[block],tip=1))
        second=save(first,'cap',dict(name='Cap',features=[block],tip=1,
                    placement=dict(parent='base',origin=[0,0,3]),mates=[dict(part='base',axis=[0,0,1],travel=10,retention='fixed')]))
    folder,_=cad.assembly_cache(pid,second)
    from bom_tasks import assembly_actions
    with p.database() as db:
        parts=cad.rev(db,pid,second)[1]['parts']
        for state in ('queued','building','failed','superseded'):
            with patch.object(jobs,'request',return_value=(dict(state=state),None)):
                tasks,active=assembly_actions(db,pid,second,parts,True)
                assert active==(state in ('queued','building')) and tasks[0][0]=='cad-assembly-review'
    with patch.object(jobs.subprocess,'Popen',wraps=subprocess.Popen) as starts:
        with ThreadPoolExecutor(max_workers=6) as pool:
            replies=list(pool.map(lambda n:jobs.request(pid,second,'viewer'),range(6)))
        assert all(v[0]['state'] in ('queued','building','ready') for v in replies)
        assert starts.call_count==1
        status,viewer=jobs.request(pid,second,'viewer',wait=90)
        assert status['state']=='ready' and json.loads(viewer.read_bytes())['revision']==second
        assert starts.call_count==1
    plan=folder/'stations.json';identity=plan.stat().st_mtime_ns
    import project_inspection
    # Agent inspection and a simultaneous browser download use the same detached owner.
    with patch.object(jobs.subprocess,'Popen',wraps=subprocess.Popen) as starts:
        with p.guide_lock(folder.parent.parent/'guide-render'):
            pending=project_inspection.inspect(pid,second,'assembly','',1,wait=0)
            request=json.loads(pending['content'][0]['text'])
            assert request['inspected'] is False and request['state'] in ('queued','building') and len(pending['content'])==1
            assert jobs.request(pid,second,'pdf')[0]['state'] in ('queued','building')
            assert starts.call_count==1
        status,pdf=jobs.request(pid,second,'pdf',wait=90)
        assert starts.call_count==1
    read=project_inspection.inspect(pid,second,'assembly','',1)
    import hashlib
    record=json.loads(read['content'][0]['text'])
    assert record['inspected'] and record['sha256']==hashlib.sha256(pdf.read_bytes()).hexdigest() and read['content'][1]['type']=='image'
    assert status['state']=='ready' and pdf.read_bytes().startswith(b'%PDF-') and plan.stat().st_mtime_ns==identity
    # Loss of an output marker's target is distinct from a successful job.
    pdf.unlink()
    assert jobs.request(pid,second,'pdf')[0]['state']=='failed'
    assert jobs.request(pid,second,'pdf',retry=True,wait=90)[1].read_bytes().startswith(b'%PDF-')
    # A supervisor or CAD process lost during a request must leave a truthful retryable state.
    jobs.atomic_json(folder/'view.status.json',dict(state='building',revision=second))
    with patch.object(jobs.subprocess,'Popen',wraps=subprocess.Popen) as starts:
        stale,_=jobs.request(pid,second,'view')
        assert stale['state']=='failed' and 'stopped' in stale['error'] and not starts.called
        assert jobs.request(pid,second,'view',retry=True,wait=90)[0]['state']=='ready' and starts.call_count==1
    failed,missing=jobs.request(pid,first,'pdf',wait=90)
    assert missing is None and failed['state']=='failed' and 'Connect two components' in failed['error']
    with patch.object(jobs.subprocess,'Popen',side_effect=AssertionError('a poll started another job')):
        assert jobs.request(pid,first,'pdf')[0]==failed
    # A passive activity check can be dropped while it waits on another job. An
    # explicitly opened older revision still gets its own complete illustrated guide.
    with p.guide_lock(folder.parent.parent/'guide-render'):
        assert jobs.request(pid,second,'posed-viewer',latest_only=True)[0]['state']=='queued'
        with p.database() as db:
            cad.commit(db,pid,dict(base=second,component='cap',message='Rename cap',definition={'name':'Sleeve'}),'Fixture')
    assert jobs.request(pid,second,'posed-viewer',latest_only=True,wait=20)[0]['state']=='superseded'
    status,file=jobs.request(pid,second,'posed-viewer',wait=60)
    assert status['state']=='ready' and json.loads(file.read_bytes())['revision']==second
    # Deadline test is injected into the subprocess call, without waiting thirty minutes.
    empty=Path(os.environ['BOARD_WORK_DATA'])/'deadline/project/revision/stamp';empty.mkdir(parents=True)
    (empty/'view.requested').touch()
    with (empty/'fixture.lock').open('a') as lock,patch.object(jobs.subprocess,'run',side_effect=subprocess.TimeoutExpired('fixture',1)):
        jobs.work(pid,second,'view',empty,lock)
    assert json.loads((empty/'view.status.json').read_bytes())['state']=='failed'
    print('Shared CAD jobs, saved guide/PDF reuse, missing outputs, interrupted workers, timeout and explicit retries passed.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA']=tmp
        run()
