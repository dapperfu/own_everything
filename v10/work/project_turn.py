"""A project agent's turn, the parts beyond the CAD tools (9 Dec 2026): the questions, concept, deliverables, design_step and playbook
tools; the wrapper every tool runs through (live progress, evidence for the definition of done, the owner's answers in the next tool
result, the concept step before the first CAD revision); and what the conversation loop needs for the done-gate and the reply."""
import json
import time

import cad_history as cad
import common as W
import projects as P
import project_progress

MAX_GATE_RETRIES = 2

QUESTIONS = ('Ask the owner FIRST, in one batch, and keep working; or record ASSUMED values. JSON {"ask":[...], "deadlineMin", "why", "blocking"}: '
             'items {"kind":"number","title","instructions","guide":width|height|spacing|diameter|radius|mass|force|angle|friction,"unit","photo"|"frame"|"render","points"|"marks"} '
             '(a measurement card), {"kind":"choice","title","instructions","options":[2-8]}, {"kind":"yesno",...}, {"kind":"text",...}, '
             # (14 Dec) a measurement drawn on a frame of the video, from here to there; always short and to the point
             'A measurement ALWAYS shows where on a picture: "photo" (an image entry of the project) or "frame":{"entry": a video entry, "seconds"} '
             # (14 Dec, after review) points are ONE flat list (project_measurements.validate_points): [[x,y],[x,y]] was refused; only marks are nested
             '(that frame becomes its picture), with "points" marking the span on it: ONE flat list of fractions 0 to 1 of the picture, [x1,y1,x2,y2] '
             'for a span\'s two ends, [x,y] for one spot, [x1,y1,x2,y2,x3,y3] for an angle\'s three points; never pairs [[x,y],[x,y]]. '
             # (14 Dec) or on the 3D model itself: a render with the span marked, asking what it measures
             'Or "render": a render id of your model (one view: iso, front, ... or a section) with "marks": [[x,y,z],[x,y,z]] (nested, unlike points), the '
             'span\'s ends on the model in mm in that render\'s frame (drawn exactly on it): best when the owner has no picture of that part. '
             'Pick the frame where the part is clearest (look with reference first). Words: title 2-4 words ("Strip thickness"), instructions one '
             'short line or none, why one short line, the assumption\'s basis a few words. The picture explains; the text does not. '
             # (16 Dec) where the owner is, and the sourcing aims, only when something is bought or made by a supplier (project_questions.place_refusal)
             '{"kind":"photo","title","instructions"} (the owner uploads one), {"kind":"location"} (country and region only; only while turn.questions.destination '
             'says unknown: refused when known or not needed), {"aim":"priority|quantity|reach|speed|special"} '
             '(a sourcing aim the brief left open, only when parts are bought or made by a supplier: the card is built for you and its answer sets the aim; '
             'answer the others from the brief with the suppliers tool); each with '
             '"assume":{"value","unit","source":"https://...","basis"}: your researched fallback, used if unanswered. Only facts the owner alone can give, '
             'at most 5 per batch, never what you can research or decide. deadlineMin defaults to the owner\'s setting; blocking=false means you continue on '
             'the fallbacks. A location question is added when something is bought or ordered and the owner\'s place is unknown. Answers arrive in later '
             'tool results (the owner may also skip a question or answer in their own words); at the deadline the '
             'unanswered items become ASSUMED and the next turn starts. {"assume":[{"id","value","unit","source","basis"}]} records ASSUMED values (a new '
             'one: kind and title instead of id) the owner can still answer. {"list": true}: batches, answers, the assumptions register.')
CONCEPT = ('Record the concept step (required before the first CAD revision). JSON {problem, concepts:[2-4 of {id, name, kind: buy|single-part|custom, parts, '
           'cost:{amount, currency, source|basis} delivered, tools:[...], sourcingRisk: low|medium|high, safety: ok|concern, available and link for buy, notes}], '
           'feasibility:[{concept, check: envelope|load|..., result: pass|fail|unknown, evidence with numbers or a source}], chosen, why (one line), '
           'askOwner (true only when the owner\'s preference decides: it becomes a choice question)}. Always include buying an existing product or the '
           'original spare part, and the simplest single-part solution. {"example": true}: an example. {"list": true}: the current record.')
DELIVERABLES = ('The definition of done. {"check": true} runs it on the current revision and returns what is open (it also runs before your reply goes out). '
                '{"list": true}: the brief\'s requirement keys, the BOM masters, an example. {"links":[{requirement, status met|open|n/a, evidence:[{kind '
                'calculation|check|study|drawing|source|answer|test, ref, note}]}]} links requirements to evidence (ref: the evidence ref of a tool result, a '
                'component whose drawing you inspected, an https source, an answered question id). {"bom":[{component, link, region (ES, EU, worldwide), '
                'price:{amount, currency, per each|pack, source|basis, checked YYYY-MM-DD}, buyQty, packQty} or {component, made:{process, where}, price}]} '
                'records the BOM lines (quantities cover the need plus spares). {"findings":[{id, status fixed|corrected|disputed|open, evidence}]} answers the '
                'independent review.')          # (requirements in numbers: the text held for the screen review is project_requirements.HELD)
DESIGN_STEP = ('Save ONE design step as ONE revision covering every component it changes. JSON {base, message, changes:[{component, definition} | '
               '{component, edit} | {removeComponents:[...]} | {joints:[...], positions:[...]}]}: each change as for edit, without base and message. All or nothing: a '
               'failing change is named and nothing is saved. A stale base is rebased when the revisions since then touched none of these components; '
               'otherwise the conflict names them.')
ASSEMBLY_GUIDE = ('Author the assembly guide (10 Dec): the order of its chapters and steps and the words of each step. A chapter fits parts to its '
                  'base: a part on the bench, or a reference object (role reference, such as the owner\'s handlebar) that is already there. Each step: '
                  'parts (the IDs installed in it), text (what to do, as one instruction a person can follow), optional title, fastener, tool, torqueNm '
                  'when known, and hold (how to hold or clamp it meanwhile). A reference object is never installed: it is a base or context. '
                  '{"read": true}: the parts with their role and what each sits on, the saved guide, the format and an example. '
                  '{"base": revision, "message", "guide": {"chapters": [...]}} saves it as a new revision (guide null returns to the planned order). '
                  'Every step is still checked on the CAD (a part after what it sits on, a clear path, a tool that reaches): a failing step shows a hold. '
                  'Then inspect_export kind=assembly: the PDF prints your text under each picture.')


def tools(pid, mid, provider, ProjectTool, tracked, output):
    import project_concepts as C, project_deliverables as D, project_questions as Q

    def parse(args):
        request = json.loads(args['json'])
        if not isinstance(request, dict):
            raise ValueError('Send a JSON object.')
        return request

    async def questions(args):
        request = parse(args)
        if request.get('list'):
            with P.database() as db:
                state = Q.listing(db, pid)
            return output(state)
        if request.get('ask') is not None:
            def run():
                with P.database() as db:
                    result = Q.ask(db, pid, mid, request['ask'], request.get('deadlineMin'), request.get('why') or '', request.get('blocking') is not False)
                return dict(result, summary='%d question(s) for the owner until %s' % (len(result['items']), result['deadlineLocal']),
                            next='Keep researching everything else. Answers arrive in later tool results. If the concept or CAD depends on them, end the turn '
                                 'with a short status: the deadline or the answers start the next turn.')
            result = tracked('Ask the owner', 'script', 'design', run)
            try:
                Q.arm(pid, json.loads(result['content'][0]['text'])['batch'])
            except (ValueError, KeyError, OSError):
                pass
            return result
        if request.get('assume') is not None:
            def run():
                with P.database() as db:
                    done = Q.assume(db, pid, mid, request['assume'])
                return dict(assumed=done, summary='%d ASSUMED value(s) recorded' % len(done))
            return tracked('Record ASSUMED values', 'script', 'design', run)
        raise ValueError('questions: {"ask": [...]}, {"assume": [...]} or {"list": true}.')

    async def concept(args):
        request = parse(args)
        if request.get('example'):
            return output(C.EXAMPLE)
        if request.get('list'):
            with P.database() as db:
                return output(C.latest(db, pid) or {})

        def run():
            with P.database() as db:
                saved = C.record(db, pid, mid, request)
            return dict(saved, summary='Concept: ' + saved['chosen'] + (' (the owner chooses)' if saved['question'] else ''))
        result = tracked('Record concepts', 'check', 'design', run)
        asked = (first_json(result) or {}).get('question')
        if asked:          # (the owner's choice: its batch's deadline timer)
            with P.database() as db:
                row = db.execute('SELECT batch FROM ask_item WHERE project=? AND (id=? OR question=?)', (pid, asked, asked)).fetchone()
            if row and row['batch']:
                Q.arm(pid, row['batch'])
        return result

    async def deliverables(args):
        request = parse(args)
        if request.get('check'):
            def run():
                with P.database() as db:
                    gate = D.check(db, pid, mid)
                return dict(ok=gate['ok'], revision=gate['revision'], summary='Definition of done: ' + gate['summary'],
                            items=[{k: x[k] for k in ('key', 'label', 'ok', 'na', 'detail', 'fix', 'rows')} for x in gate['items']], totals=gate['totals'])
            return tracked('Definition of done', 'check', 'bom', run)
        if request.get('list'):
            with P.database() as db:
                return output(D.listing(db, pid, mid))
        import project_requirements
        if request.get('table') and not any(request.get(k) is not None for k in D.WRITES):
            with P.database() as db:
                return output(project_requirements.report(db, pid, mid))

        def run():
            with P.database() as db:
                saved = D.record(db, pid, mid, request)
                table = dict(table=project_requirements.report(db, pid, mid)) if request.get('table') else {}          # (asked with writes: read after them)
            return dict(saved, summary='Recorded ' + ', '.join('%d %s' % (len(v), k) for k, v in saved.items()), **table)
        return tracked('Record deliverables', 'script', 'bom', run)

    async def design_step(args):
        payload = parse(args)
        import cad_batch

        def save():
            with P.database() as db:
                result = cad_batch.commit_batch(db, pid, payload, provider.title() + ' project console')
            return dict(result, summary=payload.get('message', 'Design step') + ' · %d component(s)' % len(result['components']))
        ids = sorted(set().union(*(cad_batch.touched(c) for c in payload.get('changes') or [] if isinstance(c, dict)))) if isinstance(payload.get('changes'), list) else []
        return tracked('Design step', 'script', 'design', save, ids, payload.get('base') if type(payload.get('base')) is int else None)

    async def playbook(args):
        return output(dict(module=args['module'], text=W.playbook_module(args['module'])))

    async def eta(args):          # (13 Dec) by what time the agent expects to be done
        minutes, what = args.get('minutes'), ' '.join(str(args.get('what') or '').split())[:80]
        if type(minutes) is not int or not 1 <= minutes <= 720:
            raise ValueError('eta: minutes from now, 1 to 720.')
        done = round(time.time()) + minutes * 60
        return output(dict(eta=done, what=what or 'Done', summary='Shown to the owner: %s by %s' % (what or 'Done', time.strftime('%H:%M', time.localtime(done)))))

    async def assembly_guide(args):
        request = parse(args)
        import project_guide
        if 'guide' not in request:
            if not (request.get('read') or request.get('example')):
                raise ValueError('assembly_guide: {"read": true}, or {"base", "message", "guide": {"chapters": [...]}} to save.')
            with P.database() as db:
                return output(project_guide.summary(db, pid))

        def save():
            with P.database() as db:
                revision = cad.commit(db, pid, dict(base=request.get('base'), message=request.get('message') or 'Assembly guide', guide=request['guide']),
                                      provider.title() + ' project console')
            steps = sum(len(c['steps']) for c in (request['guide'] or {}).get('chapters') or [])
            return dict(revision=revision, summary=('Assembly guide: %d step(s)' % steps) if steps else 'Assembly guide cleared: the planned order',
                        next='Open it with inspect_export kind=assembly on revision %d and fix every hold.' % revision)
        return tracked('Author the assembly guide', 'script', 'assembly', save, revision=request.get('base') if type(request.get('base')) is int else None)

    out = [ProjectTool('questions', QUESTIONS, {'json': str}, questions), ProjectTool('concept', CONCEPT, {'json': str}, concept),
           ProjectTool('deliverables', DELIVERABLES, {'json': str}, deliverables), ProjectTool('design_step', DESIGN_STEP, {'json': str}, design_step),
           ProjectTool('assembly_guide', ASSEMBLY_GUIDE, {'json': str}, assembly_guide),
           ProjectTool('playbook', 'Read one domain module of the CAD playbook that was not loaded.', {'module': {'type': 'string', 'enum': list(W.PLAYBOOK_MODULES)}}, playbook),
           ProjectTool('eta', 'Tell the owner by when you expect to deliver what this turn is for (a new project: the first 3D model), in minutes from now, with '
                       'what it is in a few words. Call it once near the start of any turn that takes more than a few minutes, and again if your estimate '
                       'changes. Their screen shows "<what> by HH:MM".', {'minutes': int, 'what': str}, eta)]
    return out


# ---------------------------------------------------------------- the wrapper every tool of the turn runs through
def first_json(result):
    try:
        return json.loads(result['content'][0]['text'])
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def concept_ready(pid):
    """the first CAD revision of a project waits for the concept step"""
    import project_concepts
    with P.database() as db:
        return cad.rev(db, pid)[0] > 0 or project_concepts.latest(db, pid) is not None


def after(pid, mid, turn, name, args, result):
    """what a finished tool call leaves for the definition of done and the live progress"""
    import project_deliverables as D
    data = first_json(result)
    try:
        request = json.loads(args['json']) if isinstance(args.get('json'), str) else args
    except ValueError:
        request = {}
    with P.database() as db:
        if name == 'inspect_export' and isinstance(data, dict):
            D.record_inspection(db, pid, data, args.get('kind'), args.get('component') or '')
        elif name == 'print_plan' and isinstance(data, dict):
            D.record_print_plan(db, pid, data)
        elif name == 'read_page' and isinstance(data, dict):
            D.record_page(db, pid, args.get('url'), data.get('blocked'), data.get('title') or '')
        elif name == 'render':
            import re
            seen = re.search(r'\brevision (\d+)\b', str((result.get('content') or [{}])[0].get('text') or ''))
            if seen:          # (the rule: look at the result before replying; this geometry was rendered)
                D.record_render(db, pid, int(seen.group(1)), args.get('view') or '')
    if name in ('edit', 'design_step') and isinstance(data, dict) and data.get('revision'):
        turn.revision(data['revision'], (request or {}).get('message') or data.get('summary') or '', data.get('components') or [(request or {}).get('component')])
    elif name == 'concept' and isinstance(data, dict) and data.get('chosen'):
        import project_concepts
        with P.database() as db:
            turn.note('concept', project_concepts.card(project_concepts.latest(db, pid)), 'Concept: ' + data['chosen'])
    elif name == 'eta' and isinstance(data, dict) and data.get('eta'):
        turn.note('eta', dict(t=data['eta'], what=data['what']), '%s by %s' % (data['what'], time.strftime('%H:%M', time.localtime(data['eta']))))
    elif name == 'questions' and isinstance(data, dict) and data.get('batch'):
        turn.note('questions', dict(batch=data['batch'], count=len(data.get('items') or []), deadline=data.get('deadline')),
                  'Asked %d question(s) · answer by %s' % (len(data.get('items') or []), data.get('deadlineLocal')))


def instrument(tools, pid, mid, turn, reviewer=False):
    """wrap each tool: progress events, evidence records, evidence refs and the owner's answers in the result, the concept gate.
    The reviewer's read-only tools only show as review steps: the owner's news stays for the agent."""
    import project_questions as Q
    directory = str(P.ROOT / 'workspaces' / pid / 'work' / 'jobs') if pid != P.BOARD else W.JOBS_DIR
    for t in tools:
        original = t.handler

        async def handler(args, _t=t, _original=original):
            key = turn.tool_start(_t.name, args, phase='review' if reviewer else None, prefix='Reviewer · ' if reviewer else '')
            started = time.time() - 0.5
            if _t.name in ('edit', 'design_step') and pid != P.BOARD and not concept_ready(pid):
                turn.tool_end(key, _t.name, error='concept step first')
                return {'isError': True, 'content': [{'type': 'text', 'text': 'Record the concept step first (concept): 2-3 concepts including buying an '
                                                      'existing product or the original spare part and the simplest single-part solution, scored and screened '
                                                      'for feasibility. Then build the chosen one.'}]}
            try:
                result = await _original(args)
            except Exception as exc:
                turn.tool_end(key, _t.name, error=str(exc))
                raise
            error = isinstance(result, dict) and result.get('isError')
            turn.tool_end(key, _t.name, error=(result['content'][0].get('text') if error else None))
            extra = []
            if not error:
                try:
                    after(pid, mid, turn, _t.name, args, result)
                except Exception as exc:
                    print('turn record:', _t.name, type(exc).__name__, str(exc)[:200])
                refs = [j['id'] for j in W.job_list(since=started, recent=True, directory=directory)
                        if j.get('parent') == 'chat-%s' % mid and (j.get('created') or 0) >= started]
                if refs:
                    extra.append('Evidence ref: ' + ', '.join(refs[:6]))
            news = Q.news(pid, mid) if pid != P.BOARD and not reviewer else ''
            if news:
                extra.append(news)
                turn.event('questions', news[:500])
            if extra and isinstance(result, dict):
                result = dict(result, content=list(result.get('content') or []) + [{'type': 'text', 'text': '\n'.join(extra)}])
            return result
        t.handler = handler
    return tools


# ---------------------------------------------------------------- the done-gate and the reply
def waiting(db, pid, mid):
    """the open batch this turn asked (the owner has until its deadline)"""
    import project_questions as Q
    Q.ensure(db)
    rows = db.execute("SELECT * FROM ask_batch WHERE project=? AND message=? AND state='open'", (pid, mid)).fetchall()
    out = []
    for b in rows:
        items = [x for x in Q.batch_items(db, b['id']) if x['state'] == 'open']
        if items:
            out.append(dict(batch=b['id'], deadline=b['deadline'], blocking=bool(b['blocking']), items=[x['title'] for x in items]))
    return out


def gate_applies(db, pid, mid, turn):
    """the definition of done binds a turn that changed the design and does not wait on its own blocking questions"""
    head = cad.rev(db, pid)[0]
    changed = head != turn.summary.get('startRevision') or bool(turn.summary.get('revisions'))
    blocked = [w for w in waiting(db, pid, mid) if w['blocking']]
    return changed and not blocked, changed, blocked


def gate_prompt(gate, left):
    import project_deliverables as D
    # (14 Dec: agents tend to write more text than needed) the reply stays three short lines here too; what stays open is listed under it by
    # compose
    return ('DEFINITION OF DONE NOT MET on revision %d (%d more round%s before the reply goes out with these items open):\n' % (gate['revision'], left, '' if left == 1 else 's') +
            D.report(gate) + '\nFix each item now with the tools (finish what is building, inspect what you claim, record the BOM lines and the '
            'requirement links). An item you cannot close in this turn is listed under your reply by the builder; give why and the evidence it needs '
            'in a few words on your reply\'s last line. Then write your reply, at most three short lines.')


def compose(reply, gate, findings, wait):
    """the reply as it goes out: the agent's words, then what is still open by the code's check and the independent review"""
    import project_deliverables as D
    out = [str(reply or '').strip()]
    if gate and not gate['ok']:
        met = sum(1 for x in gate['items'] if x['ok'])
        out.append('DEFINITION OF DONE · %d of %d met on r%d. Still open:\n%s' % (met, len(gate['items']), gate['revision'], D.report(gate)))
    open_findings = [f for f in findings or [] if f.get('status') not in ('fixed', 'corrected', 'disputed')]
    if open_findings:
        out.append('INDEPENDENT REVIEW · %d open:\n' % len(open_findings) + '\n'.join(
            '- %s (%s): %s%s' % (f['id'], f['kind'], f['problem'], (' Fix: ' + f['fix']) if f.get('fix') else '') for f in open_findings))
    for w in wait or []:
        out.append('WAITING FOR YOU · %d question%s until %s (Needs you, on the right). Unanswered ones then continue as ASSUMED values.' % (
            len(w['items']), '' if len(w['items']) == 1 else 's', time.strftime('%H:%M', time.localtime(w['deadline']))))
    return '\n\n'.join(x for x in out if x)
