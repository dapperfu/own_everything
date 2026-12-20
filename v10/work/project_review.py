"""The independent review (9 Dec 2026): before a project agent's reply goes out, a fresh-context reviewer (the same model, read-only
tools, none of the agent's conversation) checks the draft's claims against the saved records: false or unsupported claims, fitness for
the purpose in the brief, simplicity. Its findings go back to the agent once (project_chat.respond); what stays unresolved is added
to the reply as open items. The findings are kept per turn (project_deliverables.review_finding)."""
import json
import re
import time

import cad_history as cad
import common as W
import projects as P

READ_ONLY = ('design', 'component', 'brief_source', 'reference', 'read_page', 'inspect_export', 'review')
KINDS = ('false-claim', 'unsupported', 'fitness', 'simplicity', 'safety')
INSTRUCTIONS = '''You are an independent senior engineer reviewing another engineer's work for a client before the reply goes out. You did not do the work and you change nothing: your tools only read (records: the saved project records of this turn; design and component: the CAD; inspect_export: open a drawing or the assembly guide; review: the assembly and BOM review; brief_source and reference: the owner's inputs; read_page: a live web page).
Check, in this order:
1 FALSE OR UNSUPPORTED CLAIMS. Every factual claim of the draft reply (a number, a margin, a part number, a price, "checked", "inspected", "correct", "done", "in stock", an order of steps) against the records. False: a record contradicts it. Unsupported: no record shows it (for example "the order is correct" when no inspected guide exists).
2 FITNESS FOR PURPOSE. Does the design do what the brief asks in the owner's real situation (the object they have, the load, the environment, the destination, the tools they have)? Is anything required missing? Are ASSUMED values that decide the design recorded (the records list them; a short reply need not repeat them)? Every made part uses one of the owner's processes (records.allowedProcesses); every curve is a true curve, never stacked thin pads or a stepped outline (look with design, or a render); a reference object (records.components with role reference: what the owner has, or what is modelled only to design around) is never made, bought, drawn, listed in the BOM or installed in a guide step: each of these is a finding.
3 SIMPLICITY. Is there a clearly simpler, cheaper or buyable solution, or parts, steps, special orders or masses beyond what the brief needs (a made-to-order or non-returnable part where a stock one fits; ballast far heavier than the load needs)?
Report at most 8 findings, the most consequential first. Never restate a check that passed, never invent evidence, say what you could not verify.
Reply with JSON only: {"findings":[{"id":"R1","kind":"false-claim|unsupported|fitness|simplicity|safety","claim":"the draft's words","problem":"what is wrong","evidence":"the record, revision, job ref or page you checked","severity":"high|medium|low","fix":"one line"}],"verdict":"pass|issues"}'''


def records(db, pid, mid, gate=None):
    """what the reviewer reads first: this turn's revisions, checks and calculations, inspected exports, the concept, the questions and
    assumptions, the BOM lines and requirement links, the definition of done"""
    import project_concepts, project_deliverables as D, project_progress, project_questions as Q
    rid, doc = cad.rev(db, pid)
    jobs = []
    for j in W.job_list(since=time.time() - 3 * 86400, directory=D.jobs_dir(pid)):
        if j.get('parent') == 'chat-%s' % mid or (j.get('kind') == 'check' and j.get('state') == 'done'):
            jobs.append(dict(ref=j['id'], title=j.get('title'), kind=j.get('kind'), state=j.get('state'), result=j.get('result'), revision=j.get('revision'),
                             check={k: v for k, v in (j.get('geometryCheck') or {}).items() if k in ('kind', 'title', 'value', 'unit', 'status', 'expression', 'inputs', 'revision', 'distanceMm', 'minimumMm')} or None))
    listing = D.listing(db, pid, mid)
    import project_requirements, project_rules
    # (a claimed margin is read against the computed one: each requirement in numbers with its proofs, results and freshness, judged on
    # this turn's brief as the agent and the definition of done read it)
    try:
        measured = dict(requirementTable=project_requirements.report(db, pid, mid)) if project_requirements.records(db, pid) else {}
    except Exception as exc:          # (the review reads on without it, and says so)
        measured = dict(requirementTable=dict(error='could not be read (%s: %s)' % (type(exc).__name__, str(exc)[:160])))
    return dict(measured, revision=rid, components=[dict(id=k, name=p['name'], role=project_rules.role(p), process=(p.get('manufacturing') or {}).get('process'),
                                               material=(p.get('manufacturing') or {}).get('material'), purchase=(p.get('manufacturing') or {}).get('purchase'),
                                               instanceOf=p.get('instanceOf')) for k, p in doc['parts'].items()][:120],
                allowedProcesses=project_rules.allowed(db, pid, mid), staircases=project_rules.staircases(doc),
                turnRevisions=project_progress.turn_revisions(db, pid, mid), jobs=jobs[:80],
                inspected=[dict(component=e['key'], revision=e['revision'], step=e['data'].get('step'), dxf=e['data'].get('dxf')) for e in D.evidence(db, pid, 'drawing')][:60],
                guideInspected=[e['revision'] for e in D.evidence(db, pid, 'guide', '')],
                pagesRead=[e['data'].get('url') for e in D.evidence(db, pid, 'page')][:60],
                concept=project_concepts.latest(db, pid), questions=Q.listing(db, pid), requirements=listing['requirements'], bom=listing['bom'],
                definitionOfDone=[dict(label=x['label'], ok=x['ok'], detail=x['detail']) for x in (gate or {}).get('items', [])])


def records_tool(pid, mid, ProjectTool, gate_ref):
    async def handler(args):
        with P.database() as db:
            data = records(db, pid, mid, gate_ref.get('gate'))
        return {'content': [{'type': 'text', 'text': json.dumps(data, ensure_ascii=False, default=str)[:180000]}]}
    return ProjectTool('records', 'Read the saved records of this turn: revisions, jobs (checks and calculations with their refs), inspected drawings and guide, '
                       'web pages read, the concept, questions and ASSUMED values, requirement links, BOM lines and the definition-of-done result.', {}, handler)


def parse(text):
    """the reviewer's JSON (tolerant: the first JSON object in the text) -> findings; an unreadable answer is itself a finding"""
    raw = str(text or '').strip()
    match = re.search(r'\{.*\}', raw, re.S)
    try:
        data = json.loads(match.group(0) if match else raw)
        rows = data.get('findings') if isinstance(data, dict) else None
        if not isinstance(rows, list):
            raise ValueError
    except (ValueError, AttributeError):
        return [dict(id='R1', kind='unsupported', claim='', problem='The independent review returned no readable findings: the reply is not independently verified.',
                     evidence='', severity='medium', fix='')]
    out = []
    for i, f in enumerate(rows[:8], 1):
        if not isinstance(f, dict):
            continue
        out.append(dict(id='R%d' % i, kind=f.get('kind') if f.get('kind') in KINDS else 'unsupported', claim=W._line(f.get('claim'), 300),
                        problem=W._line(f.get('problem'), 600), evidence=W._line(f.get('evidence'), 400),
                        severity=f.get('severity') if f.get('severity') in ('high', 'medium', 'low') else 'medium', fix=W._line(f.get('fix'), 300)))
    return [f for f in out if f['problem']]


def prompt(db, pid, mid, reply, gate, brief):
    history = db.execute("SELECT text FROM project_message WHERE project=? AND id<=? ORDER BY id DESC LIMIT 4", (pid, mid)).fetchall()
    return json.dumps(dict(draftReply=reply, brief=brief, ownerMessages=[r['text'][:4000] for r in reversed(history)],
                           definitionOfDone=[dict(label=x['label'], ok=x['ok'], detail=x['detail']) for x in (gate or {}).get('items', [])]),
                      ensure_ascii=False)


def followup(findings):
    """the agent's one chance to answer the review (14 Dec: its final reply keeps the three short lines the system prompt asks for; the open
    findings are listed under it by the builder, project_turn.compose)"""
    rows = '\n'.join('- %s [%s, %s] %s%s%s' % (f['id'], f['kind'], f['severity'], f['problem'], (' Claim: "%s".' % f['claim']) if f['claim'] else '',
                                               (' Fix: ' + f['fix']) if f['fix'] else '') for f in findings)
    return ('INDEPENDENT REVIEW of your draft reply (once). Findings:\n' + rows +
            '\nFor each: fix it now (CAD and records), or correct the claim, or dispute it with evidence. Answer every finding with deliverables '
            '{"findings":[{"id":"R1","status":"fixed|corrected|disputed|open","evidence":"what you changed or checked, with the revision or record"}]}. '
            'Then write your final reply in at most three short lines: what is done, the key numbers, and what is still open.')
