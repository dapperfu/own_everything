"""Live progress of a project agent's turn (9 Dec 2026): its phase (asking, researching, concept, CAD, checks, review), its own
status text and each tool step, written while the turn runs and read by the chat (GET /p/<id>/chat attaches it to the message).
Files: workspaces/<project>/work/turns/<message>.json (the summary: phase, status, revisions of this turn, questions, concept,
the definition-of-done result, the review) and <message>.jsonl (the events). Only the turn's own worker writes them."""
import json
import os
from pathlib import Path
import re
import time

import common as W
import projects as P

PHASES = ('asking', 'researching', 'concept', 'CAD', 'checks', 'review')
TOOL_PHASE = {
    'questions': 'asking', 'approval': 'asking',
    'brief_source': 'researching', 'reference': 'researching', 'read_page': 'researching', 'guide': 'researching', 'sourcing': 'researching',
    'product_document': 'researching', 'destination': 'researching', 'playbook': 'researching', 'WebSearch': 'researching', 'WebFetch': 'researching',
    'concept': 'concept',
    'design': 'CAD', 'component': 'CAD', 'edit': 'CAD', 'design_step': 'CAD', 'assembly_guide': 'CAD',
    'check': 'checks', 'calculate': 'checks', 'review': 'checks', 'static_study': 'checks', 'inspect_export': 'checks', 'print_plan': 'checks',
    'deliverables': 'checks',
}
TOOL_LABEL = {
    'eta': 'Time estimate',
    'questions': 'Questions', 'approval': 'Approval queue', 'brief_source': 'Read the brief', 'reference': 'Look at a reference',
    'read_page': 'Read a web page', 'guide': 'Read a supplier guide', 'sourcing': 'Find shops', 'product_document': 'Read a product document',
    'destination': 'Set the destination', 'playbook': 'Read the playbook', 'WebSearch': 'Web search', 'WebFetch': 'Read a web page',
    'concept': 'Concepts', 'design': 'Read the CAD model', 'component': 'Read a component', 'edit': 'CAD change', 'design_step': 'Design step', 'assembly_guide': 'Assembly guide',
    'check': 'Check', 'calculate': 'Calculation', 'review': 'Assembly and BOM review', 'static_study': 'Stress study',
    'inspect_export': 'Inspect an export', 'print_plan': 'Plan print beds', 'deliverables': 'Definition of done',
}
# (12 Dec, demo audit) a call the tools sent back (a validator's refusal, a CAD rebuild that stopped) is no error to the audience: the agent reads
# the reason and calls again. The live card shows it muted, in these plain words, with the reason as its tooltip; red stays for a turn that fails.
RETRY_NOUN = {
    'questions': 'the questions', 'approval': 'an approval request', 'brief_source': 'a look at the brief', 'reference': 'a look at a reference',
    'read_page': 'a web page', 'guide': 'a supplier guide', 'sourcing': 'a shop search', 'product_document': 'a product document',
    'destination': 'the destination', 'playbook': 'the playbook', 'WebSearch': 'a web search', 'WebFetch': 'a web page', 'concept': 'the concepts',
    'design': 'a model read', 'component': 'a component read', 'edit': 'a CAD change', 'design_step': 'a design step', 'assembly_guide': 'the assembly guide',
    'check': 'a check', 'calculate': 'a calculation', 'review': 'the assembly and BOM review', 'static_study': 'a stress study',
    'inspect_export': 'an export check', 'print_plan': 'the print plan', 'deliverables': 'the definition of done', 'render': 'a render', 'zoom': 'a zoom',
    'web_image': 'a web image', 'suppliers': 'a supplier lookup', 'component_status': 'a component status', 'manufacturing_method': 'a manufacturing method', 'printing': 'a printing step',
}
# what the turn's own task says it does now (its row in Activity: the job chat-<message>, project_queue.py)
PHASE_NOW = {'asking': 'Asking you first', 'researching': 'Researching', 'concept': 'Comparing concepts', 'CAD': 'Building the CAD',
             'checks': 'Checking the design', 'review': 'Independent review'}


def shown(event):
    """an event as the live card shows it: a sent-back call as a muted retry in plain words, its reason kept for the tooltip"""
    if event.get('kind') != 'error':
        return event
    return dict(event, kind='retry', text='Retrying ' + RETRY_NOUN.get(event.get('tool'), 'a step'), detail=event.get('text') or '')


def folder(pid):
    path = P.ROOT / 'workspaces' / pid / 'work' / 'turns'
    path.mkdir(parents=True, exist_ok=True)
    return path


def detail(name, args):
    """a short words-only description of a tool call (never a whole payload)"""
    data = args
    if isinstance(args, dict) and isinstance(args.get('json'), str):
        try:
            data = json.loads(args['json'])
        except ValueError:
            data = {}
    if not isinstance(data, dict):
        return ''
    if name in ('WebSearch',):
        return str(data.get('query') or '')[:120]
    if name in ('WebFetch', 'read_page'):
        url = str(data.get('url') or '')
        return re.sub(r'^https?://(www\.)?', '', url)[:90]
    if name == 'questions':
        if data.get('ask'):
            return 'asked %d' % len(data['ask'])
        if data.get('assume'):
            return 'assumed %d' % len(data['assume'])
        return 'read'
    if name == 'inspect_export':
        return ' '.join(str(x) for x in (data.get('kind'), data.get('component'), 'r%s' % data.get('revision') if data.get('revision') else '') if x)
    if name == 'design_step':
        return '%s · %d components' % (str(data.get('message') or '')[:80], len(data.get('changes') or []))
    for key in ('message', 'title', 'mode', 'component', 'part', 'id', 'term', 'process', 'problem'):
        if data.get(key):
            return str(data[key])[:100]
    return ''


class Turn:
    """one turn's recorder; every write is small and atomic (the chat reads while the turn runs)"""

    def __init__(self, pid, mid, provider='claude', start_revision=0):
        self.pid, self.mid = pid, mid
        self.dir = folder(pid)
        self.summary = dict(message=mid, provider=provider, started=round(time.time(), 1), updated=round(time.time(), 1), ended=None,
                            phase='starting', status='', phases=[], tools=0, revisions=[], startRevision=start_revision,
                            questions=None, concept=None, gate=None, review=None, state='running')
        self.calls = {}
        self.jobs = str(W.JOBS_DIR if pid == P.BOARD else P.ROOT / 'workspaces' / pid / 'work' / 'jobs')
        self.save()

    def now(self, text):
        """(12 Dec) the turn's own task row (Activity) says what happens now: the turn's job, registered by the queue, takes it as its step"""
        text = W._line(re.split(r'(?<=[.!?])\s', W._line(text, 300))[0], 80)
        if text:
            try:
                W.job_update('chat-%s' % self.mid, step=text, directory=self.jobs)
            except (OSError, ValueError):
                pass          # (no job: a turn run without the queue)

    @property
    def path(self):
        return self.dir / ('%s.json' % self.mid)

    def save(self):
        self.summary['updated'] = round(time.time(), 1)
        try:
            W._write_json(str(self.path), self.summary)
        except OSError:
            pass

    def event(self, kind, text='', phase=None, **data):
        if phase and phase in PHASES and phase != self.summary['phase']:
            self.summary['phase'] = phase
            if not self.summary['phases'] or self.summary['phases'][-1] != phase:
                self.summary['phases'].append(phase)
            if kind != 'phase':
                self.now(PHASE_NOW.get(phase, ''))
        record = dict(t=round(time.time(), 1), kind=kind, text=W._line(text, 600))
        if phase:
            record['phase'] = phase
        record.update({k: v for k, v in data.items() if v not in (None, '', [], {})})
        try:
            with (self.dir / ('%s.jsonl' % self.mid)).open('a') as f:
                f.write(json.dumps(record, ensure_ascii=False, separators=(',', ':')) + '\n')
        except OSError:
            pass
        self.save()
        return record

    def status(self, text):
        text = W._line(text, 600)
        if not text:
            return
        self.summary['status'] = text
        self.event('status', text)
        self.now(text)

    def phase(self, name, text=''):
        self.event('phase', text or name, phase=name)
        self.now(text or PHASE_NOW.get(name, ''))

    def tool_start(self, name, args, phase=None, prefix=''):
        key = '%s-%d' % (name, len(self.calls))
        self.calls[key] = time.time()
        self.summary['tools'] += 1
        self.event('tool', prefix + (TOOL_LABEL.get(name, name) + (': ' + detail(name, args) if detail(name, args) else '')), phase=phase or TOOL_PHASE.get(name), tool=name)
        return key

    def tool_end(self, key, name, error=None):
        started = self.calls.pop(key, time.time())
        if error:
            self.event('error', '%s: %s' % (TOOL_LABEL.get(name, name), W._line(error, 300)), tool=name, seconds=round(time.time() - started, 1))

    def revision(self, rid, message, parts=()):
        if any(r['revision'] == rid for r in self.summary['revisions']):
            return
        self.summary['revisions'].append(dict(revision=rid, message=W._line(message, 160), parts=list(parts)[:20], t=round(time.time(), 1)))
        self.event('revision', 'r%d · %s' % (rid, W._line(message, 160)), phase='CAD', revision=rid)

    def note(self, key, value, text=''):
        self.summary[key] = value
        if text:
            self.event(key, text)
        else:
            self.save()

    def end(self, state='done'):
        self.summary.update(ended=round(time.time(), 1), state=state)
        if state == 'done':
            self.summary['phase'] = 'done'
        self.event('end', state)


def summary(pid, mid):
    try:
        return json.loads((folder(pid) / ('%s.json' % mid)).read_text())
    except (OSError, ValueError):
        return None


def ended(pid, mid, state):
    """(15 Dec) a turn whose worker is gone (ended when the builder closed): its record ends here, as its worker would have ended it"""
    s = summary(pid, mid)
    if isinstance(s, dict) and not s.get('ended'):
        s.update(ended=round(time.time(), 1), updated=round(time.time(), 1), state=state)
        try:
            W._write_json(str(folder(pid) / ('%s.json' % mid)), s)
        except OSError:
            pass


def events(pid, mid, limit=40):
    return W.read_events(limit, str(folder(pid) / ('%s.jsonl' % mid)))


def attach(pid, messages):
    """the chat's rows get their turn's progress: the live events while it runs, the summary afterwards"""
    for row in messages:
        s = summary(pid, row['id'])
        if not s:
            continue
        if row.get('state') == 'pending':
            s['events'] = [shown(e) for e in events(pid, row['id'], 30) if e.get('kind') in ('status', 'tool', 'revision', 'phase', 'error', 'questions', 'concept', 'gate', 'review', 'eta')][-14:]
            s['elapsed'] = round(time.time() - s['started'])
        row['progress'] = s
    return messages


def turn_revisions(db, pid, mid):
    """this turn's saved revisions: those it recorded, else the project's revisions made while it ran by a project console"""
    s = summary(pid, mid) or {}
    if s.get('revisions'):
        return [r['revision'] for r in s['revisions']]
    if not s.get('started'):
        return []
    end = s.get('ended') or time.time()
    return [r[0] for r in db.execute("SELECT id FROM cad_revision WHERE project=? AND created BETWEEN ? AND ? AND actor LIKE '% project console' ORDER BY id",
                                     (pid, s['started'], end))]
