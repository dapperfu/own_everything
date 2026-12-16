"""Verify phone access and project-scoped console writes without a model account."""
import argparse
from importlib.util import find_spec
import os
import subprocess
import json
from pathlib import Path
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))


def run(provider):
    import cad_history as cad
    import projects as p
    from common import cad_playbook
    import project_chat as chat

    p.initialize()
    with p.database() as db:
        project = p.create(db, 'Fixture plate', provider)
        other = p.create(db, 'Separate fixture')
        capture = p.redeem(db, project, p.access_key(db, project, 'invite', 60))
        assert p.authorized(db, project, capture, 'phone')
        assert not p.authorized(db, project, capture, 'workspace')
        p.entry(db, project, p.uid(), 'note', 'Build a drilling jig.')
        workspace = p.redeem(db, project, p.access_key(db, project, 'workspace-invite', 60))
        assert p.authorized(db, project, workspace, 'workspace')
        assert not p.authorized(db, other, workspace, 'workspace')
        message, fresh = chat.enqueue(db, project, 'Ask for the width.', 'fixture-nonce-123')
        assert fresh
        assert chat.enqueue(db, project, 'Ask for the width.', 'fixture-nonce-123') == (message, False)

    def test_server(name, tools):
        assert name in ('project', 'review')          # (9 Dec: the independent reviewer's read-only server)
        return {tool.name: tool for tool in tools}

    async def exercise(prompt,instructions,handlers):
        assert cad_playbook([]) in instructions and 'V9 hinge' not in instructions          # (9 Dec: the core; modules by relevance)
        assert 'Separate fixture' not in prompt
        assert set(handlers) == {'approval','assembly_guide','brief_source','calculate','check','component','component_status','concept','deliverables','design','design_step','destination','edit','eta','guide','inspect_export','manufacturing_method','printing','playbook','print_plan','product_document','questions','read_page','reference','render','review','sourcing','static_study','suppliers','web_image','zoom'}, sorted(handlers)          # (12 Dec: + component_status and manufacturing_method (06380b3), suppliers (a49f578))
        async def call(name,args):
            result=await handlers[name].handler(args)
            return json.loads(result['content'][0]['text'])
        shops=await call('sourcing',dict(process='laser',component='',provider=''))
        assert not shops['shops']
        await call('destination',dict(version=shops['version'],country='DE',subdivision='',postcode='10115'))
        # A local helper can fail after earlier CAD is already saved. Both providers receive a tool
        # response, and the same conversation can inspect the saved design before continuing.
        with patch.object(cad,'rev',side_effect=AttributeError('missing backend function')):
            failed=await handlers['design'].handler({})
            assert failed['isError'] and 'AttributeError' in failed['content'][0]['text']
        doc=await call('design',{})
        assert doc['revision']==0
        data=doc['editExample']
        # (9 Dec) the concept step comes before the first CAD revision
        refused=await handlers['edit'].handler({'json':json.dumps(data)})
        assert refused['isError'] and 'concept step first' in refused['content'][0]['text']
        example=await call('concept',{'json':json.dumps({'example':True})})
        await call('concept',{'json':json.dumps(example)})
        rid=(await call('edit',{'json':json.dumps(data)}))['revision']
        part=await call('component',{'id':'plate'})
        # (9 Dec) the approvals queue: the agent queues a quote of the saved plate's STEP and a decision, and keeps working; nothing runs until the owner answers
        queued=await call('approval',{'json':json.dumps(dict(kind='quote_upload',service='mock',revision=rid,files=[dict(component='plate',format='step')],
                                                              fields=dict(material='5052-H32',qty=2),parts=['plate'],why='price the plate'))})
        assert queued['state']=='pending' and queued['sends']['files'][0]['name']=='plate-r%d.step'%rid and queued['sends']['files'][0]['size']>0,queued
        asked=await call('approval',{'json':json.dumps(dict(kind='decision',title='Accept the drilled plate?',parts=['plate'],why='only the owner decides'))})
        queue=await call('approval',{'json':json.dumps({'list':True})})
        assert {x['id'] for x in queue['items']}=={queued['id'],asked['id']} and all(x['state']=='pending' for x in queue['items']),queue
        assert part['part']['manufacturing']['material']=='5052-H32'
        shops=await call('sourcing',dict(process='laser',component='plate',provider='jlccnc'))
        assert shops['shops'][0]['rules'] and shops['revision']==rid
        with patch('public_document.read',return_value=(503,'',b'','')):
            section=await call('guide',dict(provider='jlccnc',source='sheet',term='thickness',start=1))
        assert section['url'].startswith('https:') and len(section['sha256'])==64
        segment=await call('check',dict(json=json.dumps(dict(revision=rid,first=dict(part='plate',anchor='vertex:0'),
                        second=dict(part='plate',anchor='bounds-center'),force=[0,10,0]))))
        check=segment['check']
        a,b=check['pointsMm']
        assert check['momentNm']==[-(b[2]-a[2])*.01,0,(b[0]-a[0])*.01]
        probe=dict(base=rid,component='probe',message='Position the inspection block',definition=dict(
            name='Inspection block',features=[dict(id='stock',type='block',args=dict(width=10,depth=8,height=4))],
            tip=1,placement=dict(origin=[5,4,3.035])))
        next_rev=(await call('edit',{'json':json.dumps(probe)}))['revision']
        spec=dict(mode='surface-clearance',revision=next_rev,first=dict(part='plate'),second=dict(part='probe'),minimumMm=.2)
        measured=(await call('check',{'json':json.dumps(spec)}))['check']
        assert abs(measured['distanceMm']-.035)<1e-6 and measured['status']=='below minimum'
        await call('questions',{'json':json.dumps({'ask':[{'kind':'number','title':'Width','instructions':'Measure from edge to edge.','guide':'width'}]})})
        return 'Requested the width.'

    async def compile_owner(pid,choice,items,previous):
        assert pid==project and choice==provider
        return {'requirements':[{'text':items[-1]['text'],'sources':[items[-1]['key']]}],'open':[]}
    import project_review
    REVIEW='{"findings":[],"verdict":"pass"}'          # (9 Dec) the independent reviewer runs on a turn that changed the CAD
    from unittest import mock
    compiler=mock.patch('brief_editor.synthesis',compile_owner)
    compiler.start()
    if provider=='claude':
        import claude_agent_sdk as sdk

        async def simulated_claude(prompt,options):
            if 'review' in options.mcp_servers:
                assert options.system_prompt==project_review.INSTRUCTIONS and options.tools==['WebFetch']
                yield sdk.ResultMessage(subtype='success', duration_ms=1, duration_api_ms=1, is_error=False, num_turns=1, session_id='review', result=REVIEW)
                return
            assert options.tools == ['WebSearch','WebFetch'] and options.setting_sources == []
            handlers=options.mcp_servers['project']
            assert set(options.allowed_tools) == {'WebSearch','WebFetch'} | {'mcp__project__'+name for name in handlers}
            reply=await exercise(prompt,options.system_prompt,handlers)
            yield sdk.ResultMessage(subtype='success', duration_ms=1, duration_api_ms=1, is_error=False,
                                    num_turns=1, session_id='fixture', result=reply)

        with patch.object(sdk,'query',simulated_claude),patch.object(sdk,'create_sdk_mcp_server',test_server):
            chat.run(project,message)
    else:
        async def simulated_codex(prompt,instructions,tools,**options):
            if instructions==project_review.INSTRUCTIONS:return REVIEW
            reply=await exercise(prompt,instructions,{t.name:t for t in tools})
            assert await options['followup'](reply) is None, 'waiting on its question: no done-gate round; a clean review: no follow-up'
            return reply

        with patch('codex_generator.generate',simulated_codex):
            chat.run(project,message)
    compiler.stop()
    with p.database() as db:
        reply=chat.history(db, project)[0]['reply']
        assert reply.startswith('Requested the width.\n\nWAITING FOR YOU · 1 question until '),reply          # (9 Dec: the reply says what waits for the owner)
        assert len(p.detail(db, project)['questions']) == 1
        assert not p.detail(db, other)['questions']
        records=chat.W.job_list(directory=p.ROOT/'workspaces'/project/'work/jobs')
        assert len(records)==13 and all(r['state']=='done' for r in records),[r['title'] for r in records]          # (9 Dec: the question batch replaces the measurement request; + the concept record)
        assert any(r.get('parent')=='chat-'+str(message) for r in records)
        traces=[r for r in records if r.get('geometryCheck')]
        assert len(traces)==2 and all(r['revision']==r['geometryCheck']['revision'] for r in traces)
        assert any(r['geometryCheck'].get('status')=='below minimum' for r in traces)
        assert p.detail(db,other)['entries']==[]
        assert not chat.W.job_list(directory=p.ROOT/'workspaces'/other/'work/jobs')
    print(provider+': phone scopes, duplicate sends, shared replies and scoped measurement requests verified.')


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--provider',choices=['codex','claude'])
    provider=parser.parse_args().provider
    if provider:
        with tempfile.TemporaryDirectory() as tmp:
            os.environ['BOARD_WORK_DATA']=tmp
            os.environ['BOARD_WORK_EVENTS']=str(Path(tmp)/'events.jsonl')
            run(provider)
    else:
        providers=['codex']
        if find_spec('claude_agent_sdk') is not None:
            providers.append('claude')
        else:
            print('Claude SDK fixture skipped: claude-agent-sdk is not installed.',flush=True)
        for provider in providers:
            subprocess.run([sys.executable,__file__,'--provider',provider],check=True)
