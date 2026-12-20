"""Seed a scratch dashboard for check_ux_tasks.mjs (10 Dec 2026, the tasks lane): the board's tasks as the owner sees them, made with the real helpers.
  BOARD_WORK_DATA=<scratch data> BOARD_WORK_EVENTS=<scratch events> python3 v10/study/seed_tasks_ui.py <png> <a watched scratch folder>   -> JSON (the ids)
It refuses the real data folder and the real event log. What it makes:
  one agent with TWO tasks (Design: the front deck, the deck brackets), TWO tasks on ONE part (Design: bayf, two agents), a BOM task on a part and a BOM task with
  NO parts, a builder job (kind=builder: never on a tab), a Workflow run whose stress-campaign agent has its own TAGS line: its front campaign finished this
  morning (DONE) and its rear campaign runs now (with the agent ONE task: 6 of 44 cases, one case solving) with a stress picture of its part; an Assembly task on
  a part the first assembly step does not show; the kart project's own agent with a Design and an Analysis task; approvals in every state (pending quote and
  decision, running, done, failed, declined, withdrawn), a measurement question and an agent's issue waiting for APPROVE."""
import json
import os
from pathlib import Path
import shutil
import sys
import time

WORK = Path(__file__).resolve().parents[1] / 'work'
sys.path.insert(0, str(WORK))
data = os.environ.get('BOARD_WORK_DATA', '')
assert data and not data.rstrip('/').endswith('folding-board/v10/work/data'), 'a scratch BOARD_WORK_DATA, never the real data folder'
assert os.environ.get('BOARD_WORK_EVENTS'), 'a scratch BOARD_WORK_EVENTS (the scratch dashboard reads <its folder>/events.jsonl): unset, the seeded events go into the live log'
os.environ['BOARD_QUESTIONS_TIMER'] = 'off'; os.environ['BOARD_APPROVALS_OFFLINE'] = '1'
import common as W  # noqa: E402
assert os.path.realpath(W.EVENTS) != os.path.realpath(os.path.join(W.MAIN_WORK, 'events.jsonl')), 'a scratch BOARD_WORK_EVENTS, never the live event log'          # (12 Dec)
import approvals as A  # noqa: E402

png, pics = sys.argv[1], Path(sys.argv[2])
out, now = {}, time.time()
design = os.environ.get('UX_DESIGN') or '13c84d61'          # (the design the run is on: the check reads the page's own to say current or not)


def bind(tid, sid, actor, label, job=None):
    W.task_bind(tid, dict(sid=sid, actor=actor, main=False, label=label), job=job)


# one agent, two tasks (Design)
deck = W.job_create('Deck work', kind='agent', tags='kind=cad ws=design', owner_pid=None, id='agent_qa_deck', agent='a1b2c3d4e5f60718', subagent_type='general-purpose')
t1 = W.task_start('Widen the front deck', 'design', 'Moving the deck edge 2 mm out', ['deck_f'], 0.4)
t2 = W.task_start('Check the deck brackets', 'design', 'Reading the bracket datasheet', ['clip_1', 'clip_2'])
for t in (t1, t2): bind(t['id'], 'a1b2c3d4', 'general-purpose', 'Deck work', deck['id'])
# two tasks on one part (Design), two agents
t3 = W.task_start('Seal the battery box', 'design', 'Fitting the lid gasket', ['bayf'], 0.7); bind(t3['id'], 'b2c3d4e5', 'general-purpose', 'Box seal')
t4 = W.task_start('Move the fuse holder', 'design', 'Clearing the fuse from the lid', ['bayf'], None, 'testing'); bind(t4['id'], 'c3d4e5f6', 'general-purpose', 'Fuse')
# BOM: one on a part, one with no parts
t5 = W.task_start('Find a cheaper fuse holder', 'bom', 'Comparing two shops', ['fuse_main'], 0.5); bind(t5['id'], 'd4e5f607', 'general-purpose', 'Prices')
t6 = W.task_start('Update the fuse prices', 'bom', 'Reading 3 shop listings', []); bind(t6['id'], 'd4e5f607', 'general-purpose', 'Prices')
# builder work: kind=builder, no tab
W.job_create('Build: tasks lane', kind='agent', tags='kind=builder', owner_pid=None, id='agent_qa_builder', agent='bd11bd11bd11bd11', step='Bash: Seed the scratch dashboard')
# (20 Dec) RUNNING shows only live work: a task with no sign of life for 3 h (IDLE: grey, last, not counted) and one waiting on the owner (NEEDS YOU)
t8 = W.task_start('Tidy the old exports', 'builder', 'Last step three hours ago', [])
W._write_json(W.task_path(t8['id']), dict(W.task_load(t8['id']), created=round(now - 4 * 3600, 1), updated=round(now - 3 * 3600, 1)))
t9 = W.task_start('Publish the release', 'builder', 'Waits on your OK to publish', [], None, 'blocked')
# a Workflow run: its stress-campaign agent has its own TAGS line (the run's own line is never a task). It ran the FRONT half this morning (finished: DONE,
# its results kept in Analysis) and runs the REAR half with the plain plates now: with the agent, one task of 6 of 44 cases, one solving
wdir = pics / 'wf_qa-stress'; wdir.mkdir(parents=True, exist_ok=True)
aid = 'a9f8e7d6c5b4a392'
(wdir / 'journal.jsonl').write_text(json.dumps(dict(type='launched')) + '\n' + json.dumps(dict(type='started', agentId=aid, label='stress campaign')) + '\n')
(wdir / ('agent-%s.meta.json' % aid)).write_text(json.dumps(dict(description='stress campaign', worktreePath='/tmp/wt/wf_qa-stress-1')))
(wdir / ('agent-%s.jsonl' % aid)).write_text(json.dumps(dict(type='user', message=dict(role='user', content='Run the campaign.\n  TAGS: kind=fea ws=analysis parts=P0,crown,deck_r\nThe front half first.'))) + '\n')
run = W.job_create('Workflow: V9 finish (design, stress, cost)', kind='agent', tags='kind=review ws=analysis', owner_pid=None, id='workflow_qa-stress', step='started',
                   workflow_run='wf_qa-stress', workflow_dir=str(wdir))
agent = W.workflow_agent_job(run, aid, 'stress campaign')
early = round(time.time() - 6 * 3600, 1)
front = W.job_create('Stress campaign 10 Dec: front half, 22 cases on design %s (waiter qa0)' % design, kind='stress', owner_pid=None, id='stress_qa_front',
                     tags=dict(half=['front'], base='qa0', parts=['P0', 'crown'], worktree='wf_qa-stress-1', workspace='analysis'))
W.job_create('Stress run qa0', kind='stress', owner_pid=None, id='stress_qa0', parent=front['id'], tags=dict(base='qa0', half=['front'], parts=['P0', 'crown'], workspace='analysis'),
             progress=dict(n=22, N=22), cases={'front:%d' % i: dict(state='done', result='pass', margin=round(1.9 - 0.03 * i, 2), case='LC%d' % (i + 1)) for i in range(22)})
for i, said in (('stress_qa0', 'all 22 cases'), ('stress_qa_front', 'merged and fetched')):
    W.job_end(i, 'done', said); W.job_update(i, created=early, ended=round(early + 7200, 1))          # (this morning)
waiter = W.job_create('Stress campaign 10 Dec: rear and plain rear plates, 44 cases on design %s (waiter qa1)' % design, kind='stress', owner_pid=None, id='stress_qa_campaign',
                      tags=dict(half=['rear', 'plain'], base='qa1', parts=['deck_r', 'rail_rl'], worktree='wf_qa-stress-1', workspace='analysis'), step='waiting for the server')
names = ['LC1 bump 3 g', 'LC2 side load', 'LC3 brake over a bump', 'LC4 stand toward the front', 'LC5 side load in reverse', 'LC6 twist']
cases = {'rear:%d' % i: dict(state='done', result='pass', margin=round(1.6 - 0.12 * i, 2), case=names[i]) for i in range(5)}
cases['rear:5'] = dict(state='running', case=names[5]); cases['plain:0'] = dict(state='done', result='pass', margin=1.31, case=names[0])
W.job_create('Stress run qa1', kind='stress', owner_pid=None, id='stress_qa1', parent=waiter['id'], tags=dict(base='qa1', half=['rear', 'plain'], parts=['deck_r', 'rail_rl'], workspace='analysis'),
             progress=dict(n=6, N=44), step='rear 6 running: LC6 twist', cases=cases)
# Assembly: a task on a part the first assembly step does not show (its circle cannot sit on it: a compact item in the tab)
asm_part = os.environ.get('UX_ASM_PART') or 'rail_fl'
t7 = W.task_start('Check the rail screw access', 'assembly', 'Checking the hex key reaches', [asm_part]); bind(t7['id'], 'e5f60718', 'general-purpose', 'Assembly check')
# a project's own agent (the kart): its CAD tool calls are its tasks, one in Design and one in Analysis (its tabs beat; its PAUSE holds the agent)
proj = None
try:
    import cad_history as cad
    import projects as P0
    kart = os.environ.get('UX_KART') or '7da6624172abd9a7db09'
    P0.initialize()
    with P0.database() as db: kp = sorted(cad.rev(db, kart)[1]["parts"])[:1]
    pj = str(P0.ROOT / 'workspaces' / kart / 'work' / 'jobs')
    W.job_create('Claude conversation', kind='agent', id='chat-qa9001', directory=pj, owner_pid=None)
    tj = W.job_create('Rebuild component', kind='script', tags=dict(workspace='design', parts=kp), parent='chat-qa9001', owner_pid=None, directory=pj, step='Rebuilding the component',
                      task_title='Raise the backrest by 20 mm')
    sj = W.job_create('Solve component stress', kind='stress', tags=dict(workspace='analysis', parts=kp), parent='chat-qa9001', owner_pid=None, directory=pj, step='Solving')
    proj = dict(id=kart, part=kp[0] if kp else '', design='job.' + tj['id'], analysis='job.' + sj['id'])
except Exception as e:  # (no kart project in this data: the check says so)
    proj = 'error: %s' % e
# the stress picture of the rear deck (a sidecar: kind stress, its part), in a watched folder, and in the picture feed: the running task's card shows it
pic = pics / 'stress_deck_r_lc3.png'; shutil.copy(png, pic)
W.pic_note(str(pic), ['deck_r'], 'stress', 'LC3 von Mises, rear half', 'stress campaign')
root = pics.parent if pics.name == 'pics' else pics
label = 'scratchpad:' + Path(str(pics).split('/scratchpad/')[0]).name if '/scratchpad/' in str(pics) else 'out'
rel = str(pic).split('/scratchpad/', 1)[1] if '/scratchpad/' in str(pic) else pic.name
with open(W.IMAGES, 'a') as f:
    f.write(json.dumps(dict(t=round(time.time(), 1), kind='image', file=str(pic), img=dict(r=label, p=rel, m=int(pic.stat().st_mtime), b=pic.stat().st_size),
                            meta=W.pic_meta(str(pic)))) + '\n')
# approvals in every state
def item(d, state=None, **set_):
    it = A.create(dict(project='folding-board', **d), dict(actor='claude', agent='qa'))
    if state:
        x = A.load(it['id']); x.update(state=state, **set_); x['history'].append(dict(state=state, at=round(time.time(), 1), by='qa')); A.save(x); it = x
    return it
ap = dict(
    pending=item(dict(kind='browser_submit', service='mock', title='Mock RFQ: deck sheets', fields={'material': '5052-H32', 'qty': '2'}, why='a supplier form', parts=['deck_f'])),
    decision=item(dict(kind='decision', title='Keep the plain rear plates as an option?', parts=['left_plate'], why='the owner decides')),
    running=item(dict(kind='browser_submit', service='mock', title='Mock RFQ: spacers', fields={'qty': '4'}), 'running', started=round(now, 1), job='script_qa'),
    done=item(dict(kind='browser_submit', service='mock', title='Mock RFQ: brackets', fields={'qty': '8'}), 'done', ended=round(now, 1), result=dict(status='MOCK, not a price', total=12.5, currency='USD')),
    failed=item(dict(kind='browser_submit', service='mock', title='Mock RFQ: fuse holder', fields={'qty': '1'}), 'failed', ended=round(now, 1), error='the form changed'),
    declined=item(dict(kind='browser_submit', service='mock', title='Mock RFQ: belt guard', fields={'qty': '1'}), 'declined', decided=dict(by='owner', at=round(now, 1))),
    withdrawn=item(dict(kind='browser_submit', service='mock', title='Mock RFQ: old flat parts', fields={'qty': '7'}), 'withdrawn', withdrawn=dict(by='claude', at=round(now, 1), why='replaced by the corrected quote')),
)
# a question (the board's measurement card) and an agent's issue waiting for APPROVE
question = None
try:
    import projects as P
    P.initialize()
    with P.database() as db:
        if not db.execute('SELECT 1 FROM entry WHERE project=? LIMIT 1', (P.BOARD,)).fetchone():
            P.entry(db, P.BOARD, P.uid(), 'note', 'The folding board V9.')
        question = P.ask(db, P.BOARD, 'Deck width at the hinge', 'Measure across the deck where the hinge sits.', 'width')
        db.commit()
except Exception as e:  # (a board without its project record: the check says the question is missing)
    question = 'error: %s' % e
issue = W.new_issue('Thread locker on the belt guard screws', 'From your note: the M6 screws need medium thread locker.', 'claude', ['deck_r'], status='open', work=dict(by='qa', sid='a1b2c3d4'))
out.update(design=design, tasks=dict(two_a=t1['id'], two_b=t2['id'], same_a=t3['id'], same_b=t4['id'], bom_part=t5['id'], bom_partless=t6['id'], assembly=t7['id'], idle=t8['id'], wait=t9['id']),
           stress=dict(job=waiter['id'], run='stress_qa1', agent=agent['id'], workflow=run['id'], pic=str(pic), front='stress_qa_front', front_run='stress_qa0'), builder='agent_qa_builder',
           project=proj, asm_part=asm_part,
           approvals={k: v['id'] for k, v in ap.items()}, question=question, issue=issue['id'])
print(json.dumps(out))
