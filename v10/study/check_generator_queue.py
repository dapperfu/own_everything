"""Check durable ordering, generator selection and project-scoped phone access."""
import asyncio
import fcntl
import subprocess
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import sqlite3
import sys
import tempfile
import threading
from urllib.parse import urlparse

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def run():
    import project_queue as queue
    from unittest.mock import patch
    with patch.dict(os.environ, {'BOARD_GENERATOR_PYTHON':'test-worker-python'}):
        assert queue.generator_python()=='test-worker-python'
    with patch.dict(os.environ, clear=False), patch.object(queue, '__file__', '/no-local-worker/project_queue.py'):
        os.environ.pop('BOARD_GENERATOR_PYTHON',None)
        assert queue.generator_python()==sys.executable

    import projects as p
    import project_http as http

    # Start with a database from before the selector existed.
    p.ROOT.mkdir(parents=True)
    with p.database() as db:
        db.execute('CREATE TABLE project(id TEXT PRIMARY KEY,name TEXT,created REAL)')
        db.execute('CREATE TABLE project_message(id INTEGER PRIMARY KEY,project TEXT,nonce TEXT,text TEXT,reply TEXT,state TEXT,created REAL,UNIQUE(project,nonce))')
        db.execute("INSERT INTO project VALUES('folding-board','Board',0)")
        db.execute("INSERT INTO project_message VALUES(1,'folding-board','legacy','old','old reply','done',0)")
    p.initialize();p.initialize()
    with p.database() as db:
        assert queue.history(db,p.BOARD)[0]['provider']=='claude' and p.project(db,p.BOARD)['generator']=='claude'
        pid=p.create(db,'Queue fixture','codex')
        other=p.create(db,'Other project')
        first,_=queue.enqueue(db,pid,'First','fixture-first-001')
        duplicate,fresh=queue.enqueue(db,pid,'First','fixture-first-001')
        assert duplicate==first and not fresh
    entered=threading.Event();release=threading.Event();calls=[]
    async def simulate(project,mid):
        with p.database() as db:
            rows=queue.history(db,project,through=mid)
            calls.append((mid,queue.message_provider(db,project,mid),[row['text'] for row in rows]))
        if mid==first:
            entered.set()
            assert await asyncio.to_thread(release.wait,10)
        return 'Complete'
    with ThreadPoolExecutor(2) as pool:
        running=pool.submit(queue.drain,pid,simulate)
        assert entered.wait(10)
        with p.database() as db:
            db.execute("UPDATE project SET generator='claude' WHERE id=?",(pid,))
            second,_=queue.enqueue(db,pid,'Second','fixture-second-02')
            third,_=queue.enqueue(db,pid,'Third','fixture-third-003','codex')
            assert [r['state'] for r in queue.history(db,pid)]==['pending','queued','queued']
        duplicate_worker=pool.submit(queue.drain,pid,simulate)
        release.set();running.result(10);duplicate_worker.result(10)
    assert calls==[(first,'codex',['First']),(second,'claude',['First','Second']),(third,'codex',['First','Second','Third'])]
    with p.database() as db:
        # Simulate a dead new-style worker AFTER it might have saved an edit.
        lost,_=queue.enqueue(db,pid,'Interrupted','fixture-lost-0001')
        db.execute("UPDATE project_message SET worker_pid=99,state='pending' WHERE id=?",(lost,))
        final,_=queue.enqueue(db,pid,'Next brief','fixture-next-0001')
    queue.drain(pid,simulate)
    with p.database() as db:
        assert calls[-1][0]==final and all(c[0]!=lost for c in calls)
        assert queue.history(db,pid)[-2]['state']=='error'
        capture=p.redeem(db,pid,p.access_key(db,pid,'invite',60))
        paired=p.redeem(db,pid,p.access_key(db,pid,'workspace-invite',60))
    # A release arriving during the first turn must be picked up by the already
    # queued second turn. This test crosses a real process boundary with no provider.
    with tempfile.TemporaryDirectory() as test_dir:
        folder=Path(test_dir);script=folder/'worker.py';version=folder/'version'
        version.write_text('v1')
        script.write_text(
            "import sys\nfrom pathlib import Path\n"
            f"sys.path.insert(0,{str(Path(queue.__file__).parent)!r})\n"
            "import project_queue as queue\n"
            "stamp=Path(__file__).with_name('version')\nloaded=stamp.read_text()\n"
            "async def respond(pid,mid):\n"
            "    stamp.write_text('v2')\n    return loaded\n"
            "queue.drain(sys.argv[1],respond,int(sys.argv[3]),worker_entry=__file__)\n"
        )
        with p.database() as db:
            fresh=p.create(db,'Updated generator')
            queue.enqueue(db,fresh,'One','fixture-handoff-one')
            queue.enqueue(db,fresh,'Two','fixture-handoff-two')
        with queue.worker_file(fresh) as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            subprocess.run([sys.executable,str(script),fresh,'--worker',str(lock.fileno())],
                           pass_fds=(lock.fileno(),),check=True,timeout=20)
        with p.database() as db:
            assert [(m['state'],m['reply']) for m in queue.history(db,fresh)]==[('done','v1'),('done','v2')]
    class Request:
        def __init__(self,key,project,method):
            self.command=method;self.headers={'Cookie':'project_phone='+key,'X-Project-Token':http.scoped_token('test-secret',project),'Content-Length':'20'}
        def _device(self):return None
        def _lan(self):return True
        def _send(self,status,body,*args,**kwargs):return status,body
        def _json_body(self):return {'provider':'claude'}
    for key,project,action,method,status in (
        (capture,pid,'generator','POST',403),(capture,pid,'chat','GET',403),
        (capture,pid,'chat','POST',403),(paired,other,'generator','GET',403),
        (paired,pid,'generator','POST',200),(paired,pid,'chat','GET',200),
    ):
        result=http.route(Request(key,project,method),urlparse('/p/'+project+'/'+action),'test-secret',None)
        assert result[0]==status,(action,result[0],status)
    print('Legacy migration, per-project providers, concurrent queue, crash recovery and phone permissions passed.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA']=tmp
        os.environ['BOARD_WORK_EVENTS']=str(Path(tmp)/'events.jsonl')
        run()
