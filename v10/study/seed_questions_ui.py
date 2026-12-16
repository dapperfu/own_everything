"""Seed a scratch dashboard for check_questions_ui.mjs (9 Dec 2026): one project with a CAD revision, a reference photo, a question batch of
every kind (with the agent's fallbacks), a recorded concept and a running turn with live progress. It refuses the real data folder.
  BOARD_WORK_DATA=<scratch copy> BOARD_CAD_PYTHON=<cad python> python3 v10/study/seed_questions_ui.py <png file>   -> JSON {project, batch}"""
import json
import os
from pathlib import Path
import shutil
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))
data = os.environ.get('BOARD_WORK_DATA', '')
assert data and not data.rstrip('/').endswith('folding-board/v10/work/data'), 'a scratch BOARD_WORK_DATA, never the real data folder'
os.environ['BOARD_QUESTIONS_TIMER'] = 'off'
import cad_batch  # noqa: E402
import projects as P  # noqa: E402
import project_concepts  # noqa: E402
import project_progress  # noqa: E402
import project_queue  # noqa: E402
import project_questions as Q  # noqa: E402

project_queue.wake = lambda pid: None
P.initialize()
with P.database() as db:
    pid = P.create(db, 'Handlebar camera mount')
    P.entry(db, pid, P.uid(), 'note', 'A printed mount for my camera on the 31.8 mm handlebar. I have a Prusa 3D printer.')
    photo = P.uid()
    shutil.copy(sys.argv[1], P.ROOT / 'media' / photo)
    P.entry(db, pid, photo, 'media', 'handlebar.png', 'image/png', os.path.getsize(sys.argv[1]))
    db.commit()
    first, _ = project_queue.enqueue(db, pid, 'Design the mount.', 'seed-ui-first-0001')
    db.execute("UPDATE project_message SET state='pending' WHERE id=?", (first,))
    db.commit()
    batch = Q.ask(db, pid, first, [
        dict(kind='number', title='Handlebar diameter at the clamp', instructions='Measure across the bar where the mount goes.', guide='diameter', unit='mm',
             photo=photo, points=[0.3, 0.5, 0.7, 0.5], assume=dict(value=31.8, unit='mm', source='https://en.wikipedia.org/wiki/Bicycle_handlebar', basis='The common road and MTB clamp size')),
        dict(kind='choice', title='Which camera?', instructions='Pick the camera that goes on the mount.', options=['GoPro HERO12', 'Insta360 X4', 'DJI Osmo Action 4'],
             assume=dict(value='GoPro HERO12', basis='The most common action camera')),
        dict(kind='yesno', title='Carbon handlebar?', instructions='Carbon bars need a wider clamp and a torque limit.', assume=dict(value=False, basis='Most bars are aluminium')),
        dict(kind='text', title='Where on the bar?', instructions='Left, right or centre, and how far from the stem?'),
        dict(kind='photo', title='Photo of the bar near the stem', instructions='One photo of the bar with the cables, from above.'),
        dict(kind='location')], 30, 'the clamp size, the camera interface and the shops')
    project_concepts.record(db, pid, first, dict(project_concepts.EXAMPLE, problem='Hold an action camera on a 31.8 mm handlebar'))
    rid = cad_batch.commit_batch(db, pid, dict(base=0, message='Clamp ring and camera fork', changes=[
        dict(component='clamp', definition=dict(name='Clamp ring', features=[dict(id='ring', type='cylinder', args=dict(diameter=40, height=20)),
                                                                           dict(id='bore', type='hole', args=dict(x=0, y=0, diameter=31.8))], tip=2,
                                                manufacturing=dict(material='PETG', process='FDM printing'))),
        dict(component='fork', definition=dict(name='Camera fork', features=[dict(id='b', type='block', args=dict(width=14, depth=20, height=18))], tip=1,
                                               placement=dict(parent='clamp', origin=[13, -10, 20]), mates=[dict(part='clamp', axis=[0, 0, 1], travel=10, retention='fixed', primary=True)],
                                               manufacturing=dict(material='PETG', process='FDM printing'))),
        # (10 Dec) the owner's handlebar, modelled only to design around: a reference object, a ghost in the workbench
        dict(component='handlebar', definition=dict(name='Handlebar 31.8 mm', role='reference', features=[dict(id='tube', type='cylinder', args=dict(diameter=31.8, height=140))],
                                                    tip=1, placement=dict(origin=[0, 0, -60])))]), 'Claude project console')['revision']
    db.commit()
turn = project_progress.Turn(pid, first, 'claude', 0)
turn.phase('asking', 'Asking first')
turn.status('Asking the owner first: the bar, the camera and where to buy.')
turn.note('questions', dict(batch=batch['batch'], count=len(batch['items']), deadline=batch['deadline']), 'Asked 6 questions · answer by ' + batch['deadlineLocal'])
for name, args in (('WebSearch', {'query': 'GoPro mount fingers dimensions'}), ('read_page', {'url': 'https://gopro.com/en/us/shop/mounts-accessories'}), ('concept', {'json': '{}'})):
    turn.tool_end(turn.tool_start(name, args), name)
with P.database() as db:
    card = project_concepts.card(project_concepts.latest(db, pid))
turn.note('concept', card, 'Concept: buy')
turn.revision(rid, 'Clamp ring and camera fork', ['clamp', 'fork'])
turn.status('Checking the clamp bore against the 31.8 mm bar while the owner answers.')
turn.tool_start('check', {'json': json.dumps({'mode': 'surface-clearance'})})
print(json.dumps(dict(project=pid, batch=batch['batch'], message=first, revision=rid)))
