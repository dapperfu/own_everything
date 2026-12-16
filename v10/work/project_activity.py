"""Supply the shared dashboard with work records owned by the open CAD project."""
import json
import os
import re
import time

import approvals
import cad_history as cad
import common as work
import projects


def state(db, pid, folder):
    head = db.execute('SELECT max(id) FROM cad_revision WHERE project=?', (pid,)).fetchone()[0] or 0
    events = work.read_events(1500, str(folder / 'events.jsonl'))
    images = []
    steps = []
    for row in reversed(cad.revisions(db, pid)):
        rid = row['id']
        event = dict(t=row['created'], actor=row['actor'], kind='edit', stage='design',
                     text=f"r{rid} · {row['message']}", revision=rid, parts=row['changed'][:40])
        events.append(event)
        sheet = cad.design_review(pid, rid)['drafter']
        if sheet:
            steps.append(dict(title=sheet['title'], state='done', who=row['actor'], note=sheet['summary']))
            if sheet.get('image'):
                key = sheet['image']
                images.append(dict(t=row['created'], kind='image', file=key, actor=row['actor'],
                                   meta=dict(kind='drawing', what=sheet['title'], parts=[]),
                                   img=dict(r='project', p=key, m=row['created'], b=0)))
    drawing_ids = {image['file'] for image in images}
    entries = db.execute(          # (14 Dec, after review) a question's frame or render (kind 'frame') is the agent's picture, never one of the project's reference images
        "SELECT id, kind, content, mime, size, created FROM entry WHERE project=? AND kind!='frame' ORDER BY created DESC LIMIT 1500",
        (pid,))
    for row in entries:
        if row['kind'] == 'note':
            events.append(dict(t=row['created'], kind='note', actor='project', stage='design',
                               text=row['content'], parts=[]))
        elif (row['mime'] or '').startswith('image/') and row['id'] not in drawing_ids:
            images.append(dict(t=row['created'], kind='image', file=row['id'], actor='project',
                               meta=dict(kind='reference', what=row['content'], parts=[]),
                               img=dict(r='project', p=row['id'], m=row['created'], b=row['size'] or 0)))
    events.sort(key=lambda event: event['t'])
    images.sort(key=lambda image: image['t'])
    saved = folder / 'plan.json'
    plan = json.loads(saved.read_text()) if saved.is_file() else dict(title=projects.project(db,pid)['name'],steps=steps)
    checkpoint = folder / 'reviewed.json'
    directory=folder/'jobs'
    registry=work.job_list(since=time.time()-86400, directory=directory)
    for index,job in enumerate(registry):
        owner=job.get('owner_pid')
        if owner and job.get('state') in ('running','waiting'):
            try:
                os.kill(int(owner),0)
            except ProcessLookupError:
                current=work.job_owner_gone(job['id'],owner,directory)
                if current:registry[index]=current
            except (OSError,ValueError):
                pass
    control = work.read_control(str(folder))          # (10 Dec: the owner's PAUSE on the project's own agent, common.task_tools holds it)
    tasks = work.task_view(registry, work.task_list(since=time.time() - work.TASK_RECENT, directory=str(folder / 'tasks')), control['pauses'], events, images)          # (10 Dec: what the owner sees)
    return dict(now=time.time(), registry=registry, tasks=tasks, control=control, events=events, images=images, plan=plan, issues=work.list_issues(data=folder),
                design=f'r{head}', reviewed=json.loads(checkpoint.read_text()) if checkpoint.is_file() else None,
                approvals=approvals.safe_state(pid))


def dispatch(h, db, pid, action, query):
    folder = projects.ROOT / 'workspaces' / pid / 'work'
    folder.mkdir(exist_ok=True, parents=True)
    if action == 'compute' or action.startswith('compute/'):          # (11 Dec) Settings > Compute and the stress runs, from a project's page: the one set of targets
        import compute
        return compute.http(h, h.command, action[len('compute'):], h._json_body() if h.command == 'POST' else None)
    if action == 'approvals' or action.startswith('approvals/'):
        # (9 Dec) the project's approvals queue: approve and decline are the owner's click only (approvals.owner_click)
        return approvals.http(h, h.command, action[len('approvals'):], pid)
    if action == 'settings' and h.command in ('GET','POST'):
        with work.locked(folder):
            return h._send(200, h.settings(h._json_body() if h.command=='POST' else None, folder))
    if action == 'state' and h.command == 'GET':
        return h._send(200, state(db, pid, folder))
    if action == 'control' and h.command == 'POST':          # (10 Dec) a task's PAUSE / RESUME: the project's own agent (actor 'project') holds its tool calls
        return h._send(200, work.control(h._json_body(), data=str(folder)))
    if action == 'issues' and h.command == 'POST':
        d = h._json_body()
        result = work.new_issue(d.get('title'), d.get('text'), 'owner', d.get('parts'), d.get('viewpoint'),
                                d.get('markup'), d.get('snapshot'), data=folder)
        return h._send(201, result)
    match = re.fullmatch(r'issues/(\d{4})(?:/(snapshot\.png|comment_\d+\.png))?', action)
    if match:
        issue, filename = match.groups()
        if h.command == 'GET' and filename:
            from pathlib import Path
            path = Path(work.issue_path(issue, filename, data=folder))
            if not path.is_file(): raise LookupError('Issue image missing.')
            return h._send(200, path.read_bytes(), 'image/png')
        if h.command == 'PATCH' and filename is None:
            d = h._json_body()
            return h._send(200, work.update_issue(issue, d.get('status'), d.get('comment'), 'owner',
                                                 d.get('snapshot'), d.get('approve') is True, data=folder))
    if h.command == 'POST' and action in ('reviewed','selection'):
        d = h._json_body()
        rid = d.pop('revision', None)
        current, doc = cad.rev(db, pid, rid if rid else None)
        if current != rid or (action == 'selection' and d.get('id') and d['id'] not in doc['parts']):
            raise ValueError('Select a component from this project revision.')
        with work.locked(folder):
            if action == 'selection':
                d.setdefault('vp', {})
                if isinstance(d['vp'],dict): d['vp']['revision'] = current
                result = h.save_selection(d, folder)
            else:
                if set(d.get('prints', {})) - doc['parts'].keys(): raise ValueError('Unknown component.')
                result = h.save_reviewed(d, folder, f'r{current}')
        return h._send(200, result)
    raise LookupError('Unknown project work record.')
