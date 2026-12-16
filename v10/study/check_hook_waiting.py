"""An agent that goes idle while its own background jobs still run waits on them; it is not closed (9 Dec).

SubagentStop used to end the agent's job at once, so an agent waiting on its stress run or export vanished from
/api/running. Now: with a running child job (a registry child, one tagged with its worktree, or one whose owner process
works inside its worktree) the agent's job becomes 'waiting' and lists the children; it runs again when the agent works
again, and it ends when the agent stops with nothing pending (or when its owner process is gone, as before)."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

WORK = Path(__file__).resolve().parents[1] / 'work'
tmp = tempfile.mkdtemp(prefix='hook-waiting-')
env = dict(os.environ, BOARD_JOB_DIRECTORY=os.path.join(tmp, 'jobs'), BOARD_WORK_DATA=os.path.join(tmp, 'data'),
           BOARD_WORK_EVENTS=os.path.join(tmp, 'events.jsonl'))
os.environ.update(env)
sys.path.insert(0, str(WORK))
import common as W  # noqa: E402
import hook  # noqa: E402

AID = 'a1111111111111111'
sleeper = subprocess.Popen(['sleep', '120'])
helper = subprocess.Popen(['sleep', '120'], cwd=tmp)
try:
    def stop(aid=AID):
        payload = json.dumps(dict(hook_event_name='SubagentStop', agent_id=aid, session_id='s-test', cwd=str(WORK.parents[1])))
        out = subprocess.run([sys.executable, str(WORK / 'hook.py')], input=payload, text=True, env=env, capture_output=True, timeout=60)
        assert out.returncode == 0, out.stderr

    # 1. a waiting agent: its stress run (tagged with its worktree) still runs
    W.job_create('Mechanical release', kind='agent', id='agent_test_mech', agent=AID, owner_pid=os.getpid(), state='running')
    child = W.job_create('Stress run v9rel', kind='stress', owner_pid=sleeper.pid, tags={'worktree': 'agent-' + AID})
    other = W.job_create('Someone else\'s export', kind='script', owner_pid=sleeper.pid, tags={'worktree': 'agent-b2222222222222222'})
    stop()
    job = W.job_load('agent_test_mech')
    assert job['state'] == 'waiting' and job['children'] == [child['id']], job
    assert job['step'] == 'waiting on Stress run v9rel', job['step']
    assert any(j['id'] == 'agent_test_mech' for j in W.job_list(since=0) if j['state'] in ('running', 'waiting')), 'still on /api/running'

    # 2. it works again (its next tool step): running; its job finished and it stops again: done
    hook.agent_step(AID, json.dumps(dict(agent_id=AID, session_id='s-test')), dict(text='Read results'))
    assert W.job_load('agent_test_mech')['state'] == 'running'
    W.job_end(child['id'], 'done', 'finished')
    stop()
    job = W.job_load('agent_test_mech')
    assert job['state'] == 'done' and 'SubagentStop' in job['result'], job

    # 3. a registry child (parent = the agent's job) counts too; a job of another worktree never does
    W.job_create('Second agent', kind='agent', id='agent_test_two', agent='c3333333333333333', owner_pid=os.getpid(), state='running')
    nested = W.job_create('Export', kind='script', owner_pid=sleeper.pid, parent='agent_test_two')
    stop('c3333333333333333')
    job = W.job_load('agent_test_two')
    assert job['state'] == 'waiting' and job['children'] == [nested['id']], job

    # 4. a job with a dead owner is not pending; an agent with nothing pending ends at once
    W.job_create('Third agent', kind='agent', id='agent_test_three', agent='d4444444444444444', owner_pid=os.getpid(), state='running')
    W.job_create('Old run', kind='script', owner_pid=999999, tags={'worktree': 'agent-d4444444444444444'})
    stop('d4444444444444444')
    assert W.job_load('agent_test_three')['state'] == 'done'

    # 5. an older job with no worktree tag or cwd: its owner process works inside the agent's worktree folder
    legacy = W.job_create('Legacy export', kind='script', owner_pid=helper.pid)
    record = W.job_load(legacy['id'])
    record.pop('cwd', None)
    record['tags'].pop('worktree', None)
    W.job_save(record)
    kids = W.job_children(dict(id='agent_x', agent='e5555555555555555'), worktree=tmp)
    assert [k['id'] for k in kids] == [legacy['id']], kids
    assert other['id'] not in [k['id'] for k in kids]
    # 6. the dashboard's sweep: a waiting agent whose jobs all ended over 30 minutes ago and that never resumed ends; one with a live job waits
    import time
    import serve
    W.job_create('Idle agent', kind='agent', id='agent_test_idle', agent='f6666666666666666', owner_pid=os.getpid(), state='waiting', children=['old_child'])
    W.job_create('Old child', kind='script', id='old_child', owner_pid=os.getpid())
    old = W.job_end('old_child', 'done', 'finished')
    old['ended'] = time.time() - 3600
    W.job_save(old)
    W.job_create('Busy agent', kind='agent', id='agent_test_busy', agent='g7777777777777777', owner_pid=os.getpid(), state='waiting', children=['live_child'])
    W.job_create('Live child', kind='script', id='live_child', owner_pid=sleeper.pid)
    serve.REG.update(sig=0, t=0)
    serve.owners()
    assert W.job_load('agent_test_idle')['state'] == 'done' and W.job_load('agent_test_busy')['state'] == 'waiting'
finally:
    sleeper.kill()
    helper.kill()
print('hook waiting: an idle agent waits on its own running jobs (worktree, registry child or process folder), runs again when it works, ends when nothing is pending')
