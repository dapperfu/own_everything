"""A whole project turn with the model mocked (9 Dec 2026), for Claude and for Codex: the playbook core and only the relevant modules in the
system prompt; the agent asks first (a location question added for an unknown destination), is refused CAD before its concept, hears the
owner's answers in its next tool result, saves a design step; its status text and phases stream to the turn's progress record; the
definition of done sends it back twice (bounded), then a fresh-context reviewer with read-only tools checks the draft; its findings go
back once and what stays unresolved is appended to the reply with the open deliverables. No real model call (the SDK's query and the
Codex app-server are replaced), no network. Run with BOARD_WORK_DATA in a scratch folder (check_builder does)."""
import argparse
from importlib.util import find_spec
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))
FINDINGS = {'findings': [
    {'id': 'X1', 'kind': 'unsupported', 'claim': 'checked', 'problem': 'No inspected drawing of the clamp body backs "checked".', 'evidence': 'records: inspected=[]', 'severity': 'high', 'fix': 'Inspect the drawing'},
    {'id': 'X2', 'kind': 'simplicity', 'claim': '', 'problem': 'A stock clamp from the destination shop would do.', 'evidence': 'concept record', 'severity': 'medium', 'fix': 'Compare'}],
    'verdict': 'issues'}


def run(provider):
    os.environ['BOARD_QUESTIONS_TIMER'] = 'off'
    import common as W
    import projects as P
    import project_chat as chat
    import project_deliverables as D
    import project_progress
    import project_questions as Q
    import project_queue
    import project_review
    project_queue.wake = lambda pid: None
    P.initialize()
    with P.database() as db:
        pid = P.create(db, 'Camera mount', provider)
        P.entry(db, pid, P.uid(), 'note', 'A PETG 3D-printed clamp that holds my 180 g camera on the desk edge.')
        mid, _ = chat.enqueue(db, pid, 'Design it.', 'fixture-turn-flow-0001')

    async def compile_owner(pid_, choice, items, previous):
        return {'requirements': [{'text': 'Hold a 180 g camera on a 25 mm desk edge', 'sources': [items[-1]['key']]}], 'open': [],
                'missing': [{'text': 'Where will you buy the parts?', 'why': 'the shops'}]}

    log = []          # (what, prompt) for every model call, in order
    seen = {}
    failures = []     # (a mocked run's own assertion: the queue turns any exception into an error reply)

    def traced(fn):
        async def wrapper(*a, **k):
            try:
                return await fn(*a, **k)
            except BaseException:
                import traceback
                failures.append(traceback.format_exc())
                raise
        return wrapper

    async def agent(prompt, instructions, handlers):
        """the first run: what a well-behaved agent does in this turn"""
        core = W.cad_playbook([])
        assert core in instructions, 'the playbook core'
        assert W.playbook_module('fdm').split('-->', 1)[1].strip()[:200] in instructions, 'the FDM module: a printed part'
        assert 'For a gated joint, model the pin' not in instructions and 'Generate assembly wiring' not in instructions, 'not mechanisms or electrical'
        assert 'OTHER PLAYBOOK MODULES' in instructions and 'mechanisms: Mechanisms and load-bearing joints' in instructions, 'an index of the others'
        assert len(instructions) < len(W.cad_playbook()) + len(chat.METHOD), 'smaller than the whole playbook'
        assert '1 ASK FIRST' in instructions and '7 PROVE IT IS DONE' in instructions
        # (14 Dec: agents tend to write more text than needed) every reply instruction of the turn agrees: three short lines, never the
        # seven-part report METHOD's step 8 used to ask for
        assert 'replies of at most three short lines' in instructions and 'End with at most three short lines' in instructions, 'the reply: three short lines'
        assert 'what you identified (with sources)' not in instructions and 'Report the margins' not in instructions, 'no long report asked'
        data = json.loads(prompt)
        assert data['turn']['playbookModules'] == ['fdm'] and 'unknown' in str(data['turn']['questions']['destination'])
        assert data['project']['workingBrief']['requirements']['missing'][0]['text'] == 'Where will you buy the parts?'
        assert {'questions', 'concept', 'deliverables', 'design_step', 'playbook'} <= set(handlers) and 'measure' not in handlers

        async def call(name, args, error=False):
            result = await handlers[name].handler(args)
            assert bool(result.get('isError')) == error, (name, result)
            seen.setdefault(name, []).append(result)
            return result
        asked = json.loads((await call('questions', {'json': json.dumps(dict(ask=[dict(kind='yesno', title='Clamp on a glass desk?', instructions='Is the desk top glass?',
                                                                                      assume=dict(value=False, basis='Most desks are wood'))], why='pads or not'))}))['content'][0]['text'])
        assert asked['added'] == ['location'], asked
        # (13 Dec) the agent's estimate of by what time it is done, on the owner's screen
        before = time.time()
        told = json.loads((await call('eta', {'minutes': 25, 'what': 'First 3D model'}))['content'][0]['text'])
        assert told['what'] == 'First 3D model' and abs(told['eta'] - before - 1500) <= 5, told
        assert project_progress.summary(pid, mid)['eta'] == {'t': told['eta'], 'what': 'First 3D model'}, 'the turn shows it: ' + str(project_progress.summary(pid, mid).get('eta'))
        try:
            await handlers['eta'].handler({'minutes': 0, 'what': 'x'})
            raise AssertionError('0 minutes taken')
        except ValueError:
            pass
        blocked = await call('design_step', {'json': json.dumps(dict(base=0, message='x', changes=[]))}, error=True)
        assert 'concept step first' in blocked['content'][0]['text']
        example = json.loads((await call('concept', {'json': json.dumps({'example': True})}))['content'][0]['text'])
        await call('concept', {'json': json.dumps(example)})
        # the owner answers both questions while the agent works (the page's clicks)
        with P.database() as db:
            for item in asked['items']:
                answer = dict(country='ES', region='ES-CT') if item['kind'] == 'location' else dict(yes=False)
                Q.answer(db, pid, dict(id=item['id'], revision=0, answer=answer))
            db.commit()
        step = dict(base=0, message='Clamp body and thumbscrew', changes=[
            dict(component='body', definition=dict(name='Clamp body', features=[dict(id='c', type='block', args=dict(width=30, depth=40, height=20))], tip=1,
                                                  manufacturing=dict(material='PETG', process='FDM printing', print=dict(face='-Z', preset='Functional', reason='Jaw load along the layers')))),
            dict(component='thumbscrew', definition=dict(name='Thumbscrew M6', features=[dict(id='s', type='cylinder', args=dict(diameter=6, height=30))], tip=1,
                                                        placement=dict(parent='body', origin=[15, 20, 20]), mates=[dict(part='body', axis=[0, 0, 1], travel=30, retention='fixed', primary=True)],
                                                        manufacturing=dict(purchase=dict(manufacturer='Ganter', mpn='GN 7336.5-M6-30', catalog='https://www.ganternorm.com/'))))])
        saved = await call('design_step', {'json': json.dumps(step)})
        texts = [c['text'] for c in saved['content']]
        assert json.loads(texts[0])['revision'] and any(t.startswith('Evidence ref: ') for t in texts), texts
        assert any('OWNER ANSWERS' in t and 'ES · ES-CT' in t and 'all answered' in t for t in texts), 'the answers arrive in the next tool result'
        listing = json.loads((await call('deliverables', {'json': json.dumps({'list': True})}))['content'][0]['text'])
        assert listing['requirements'][0]['text'] == 'Hold a 180 g camera on a 25 mm desk edge' and {b['component'] for b in listing['bom']} == {'body', 'thumbscrew'}
        return 'The clamp is done and checked.'

    async def agent_again(prompt, handlers):
        """each later run in the same conversation (the gate twice, then the review once)"""
        if prompt.startswith('INDEPENDENT REVIEW'):
            assert 'R1 [unsupported, high]' in prompt and 'R2 [simplicity, medium]' in prompt and 'X1' not in prompt, prompt   # (renumbered R1..)
            assert 'final reply in at most three short lines' in prompt, 'the review asks for the same short reply: ' + prompt[-200:]
            result = await handlers['deliverables'].handler({'json': json.dumps(dict(findings=[dict(id='R2', status='disputed', evidence='The concept record compares the stock clamp: 24.90 EUR vs 1.80 EUR printed')]))})
            assert not result.get('isError'), result
            try:
                await handlers['deliverables'].handler({'json': json.dumps(dict(findings=[dict(id='R1', status='fixed')]))})
                raise AssertionError('a fixed finding needs its evidence')
            except ValueError as exc:
                assert 'evidence' in str(exc)
            return 'Final: body and thumbscrew saved; the drawing is still to inspect.'
        assert prompt.startswith('DEFINITION OF DONE NOT MET') and 'Drawings of made parts' in prompt and 'Bill of materials' in prompt, prompt[:300]
        assert 'Then write your reply, at most three short lines.' in prompt, 'the gate asks for the same short reply: ' + prompt[-200:]
        return 'Still working on the drawings.'

    def check_reviewer(prompt, instructions, handlers):
        assert instructions == project_review.INSTRUCTIONS
        assert set(handlers) == set(project_review.READ_ONLY) | {'records'}, sorted(handlers)
        data = json.loads(prompt)
        assert data['draftReply'] == 'Still working on the drawings.' and any(not x['ok'] for x in data['definitionOfDone'])

    async def reviewer(prompt, instructions, handlers):
        check_reviewer(prompt, instructions, handlers)
        records = json.loads((await handlers['records'].handler({}))['content'][0]['text'])
        assert records['turnRevisions'] and records['concept']['chosen'] == 'buy' and records['questions']['counts']['waiting'] == 0, records.keys()
        design = await handlers['design'].handler({})
        assert not any('OWNER ANSWERS' in c.get('text', '') for c in design['content']), 'the reviewer does not take the agent\'s news'
        return 'Here is my review: ' + json.dumps(FINDINGS)

    agent, agent_again, reviewer = traced(agent), traced(agent_again), traced(reviewer)

    async def compile_patch(*a, **k):
        return await compile_owner(*a, **k)
    compiler = patch('brief_editor.synthesis', compile_patch)
    compiler.start()
    if provider == 'claude':
        import claude_agent_sdk as sdk

        def server(name, tools):
            return {t.name: t for t in tools}

        async def query(prompt, options):
            name = next(iter(options.mcp_servers))
            handlers = options.mcp_servers[name]
            assert set(options.allowed_tools) == set(options.tools) | {'mcp__%s__%s' % (name, t) for t in handlers}
            if name == 'review':
                assert options.tools == ['WebFetch'] and options.resume is None and options.system_prompt == project_review.INSTRUCTIONS
                log.append(('review', prompt))
                text = await reviewer(prompt, options.system_prompt, handlers)
                yield sdk.ResultMessage(subtype='success', duration_ms=1, duration_api_ms=1, is_error=False, num_turns=1, session_id='review-1', result=text)
                return
            assert name == 'project' and options.tools == ['WebSearch', 'WebFetch']
            if options.resume is None:
                log.append(('agent', prompt))
                yield sdk.AssistantMessage(content=[sdk.TextBlock(text='Asking the owner first, then the concept.')], model='fixture')
                yield sdk.AssistantMessage(content=[sdk.ToolUseBlock(id='fetch-1', name='WebFetch', input={'url': 'https://www.ganternorm.com/en/products/GN-7336.5'})], model='fixture')
                yield sdk.UserMessage(content=[sdk.ToolResultBlock(tool_use_id='fetch-1', content='GN 7336.5 thumbscrew', is_error=False)])
                text = await agent(prompt, options.system_prompt, handlers)
            else:
                assert options.resume == seen['session'], (options.resume, seen['session'])          # (the agent's own conversation, never the reviewer's)
                log.append(('again', prompt))
                yield sdk.AssistantMessage(content=[sdk.TextBlock(text='Back to the open items.')], model='fixture')
                text = await agent_again(prompt, handlers)
            seen['session'] = 'session-%d' % len(log)
            yield sdk.ResultMessage(subtype='success', duration_ms=1, duration_api_ms=1, is_error=False, num_turns=1, session_id=seen['session'], result=text)

        with patch.object(sdk, 'query', query), patch.object(sdk, 'create_sdk_mcp_server', server):
            chat.run(pid, mid)
    else:
        async def generate(prompt, instructions, tools, **options):
            handlers = {t.name: t for t in tools}
            if instructions == project_review.INSTRUCTIONS:
                log.append(('review', prompt))
                return await reviewer(prompt, instructions, handlers)
            log.append(('agent', prompt))
            options['activity'](dict(type='agentMessage', phase='commentary', text='Asking the owner first, then the concept.'))
            options['activity'](dict(type='webSearch', action=dict(query='GN 7336.5 thumbscrew')))
            reply = await agent(prompt, instructions, handlers)
            while True:
                following = await options['followup'](reply)
                if not following:
                    return reply
                log.append(('again', following))
                reply = await agent_again(following, handlers)

        with patch('codex_generator.generate', generate):
            chat.run(pid, mid)
    compiler.stop()

    # the conversation: the first run, the gate twice (bounded), the reviewer (fresh), the review's answer once
    assert not failures, failures[0]
    with P.database() as db:
        stored = db.execute('SELECT reply,state FROM project_message WHERE id=?', (mid,)).fetchone()
    assert [k for k, _ in log] == ['agent', 'again', 'again', 'review', 'again'], ([k for k, _ in log], dict(stored))
    with P.database() as db:
        row = db.execute('SELECT reply,state FROM project_message WHERE id=?', (mid,)).fetchone()
        reply = row['reply']
        assert row['state'] == 'done', dict(row)
        assert reply.startswith('Final: body and thumbscrew saved'), reply
        assert 'DEFINITION OF DONE ·' in reply and 'Drawings of made parts' in reply, reply
        assert 'INDEPENDENT REVIEW · 1 open' in reply and 'X1' not in reply and 'R1 (unsupported)' in reply and 'R2' not in reply, reply
        findings = D.findings(db, pid, mid)
        assert [(f['id'], f['status']) for f in findings] == [('R1', 'open'), ('R2', 'disputed')], findings
        if provider == 'claude':
            assert D.evidence(db, pid, 'page', 'ganternorm.com/en/products/GN-7336.5'), 'a WebFetch the agent read is a live page'
        messages = chat.history(db, pid)
        project_progress.attach(pid, messages)
    # the live record: phases, status text, the revision of the design step, the questions, the concept, the gate and the review
    s = project_progress.summary(pid, mid)
    assert s['state'] == 'done' and s['ended'] and s['phase'] == 'done', s
    assert {'asking', 'concept', 'CAD', 'checks', 'review'} <= set(s['phases']), s['phases']
    assert s['status'] in ('Back to the open items.', 'Asking the owner first, then the concept.') or provider == 'codex', s['status']
    assert len(s['revisions']) == 1 and s['revisions'][0]['message'] == 'Clamp body and thumbscrew' and set(s['revisions'][0]['parts']) == {'body', 'thumbscrew'}, s['revisions']
    assert s['questions']['count'] == 2 and s['concept']['chosen'] == 'buy' and not s['gate']['ok'] and s['review']['findings'] == 2 and s['review']['open'] == 1, s
    events = project_progress.events(pid, mid, 400)
    kinds = [e['kind'] for e in events]
    assert {'status', 'tool', 'revision', 'questions', 'concept', 'gate', 'review', 'error'} <= set(kinds), set(kinds)
    assert any(e['kind'] == 'status' and e['text'] == 'Asking the owner first, then the concept.' for e in events)
    assert any(e['kind'] == 'error' and 'concept step first' in e['text'] for e in events), 'the refused CAD shows'
    assert any(e['kind'] == 'tool' and e['text'].startswith('Reviewer · ') and e.get('phase') == 'review' for e in events)
    assert messages[0]['progress']['revisions'] and 'events' not in messages[0]['progress'], 'a finished turn: its summary'
    print(provider + ': playbook core + fdm, ask first, concept gate, answers mid-turn, design step, live progress, done-gate x2, review once -> open items')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--provider', choices=['codex', 'claude'])
    provider = parser.parse_args().provider
    if provider:
        with tempfile.TemporaryDirectory() as tmp:
            os.environ['BOARD_WORK_DATA'] = tmp
            os.environ['BOARD_WORK_EVENTS'] = str(Path(tmp) / 'events.jsonl')
            run(provider)
    else:
        providers = ['codex']
        if find_spec('claude_agent_sdk') is not None:
            providers.append('claude')
        else:
            print('Claude SDK fixture skipped: claude-agent-sdk is not installed.', flush=True)
        for provider in providers:
            subprocess.run([sys.executable, __file__, '--provider', provider], check=True)
