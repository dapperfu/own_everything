"""Run a project-scoped CAD turn using the installed Codex app-server."""
import asyncio
import json
import os
from pathlib import Path
import shutil
import signal
import tempfile


def executable():
    configured = os.environ.get('BOARD_CODEX_BIN')
    candidates = [configured] if configured else [
        shutil.which('codex'), '/opt/homebrew/bin/codex', '/usr/local/bin/codex',
        Path.home()/'.local/bin/codex', '/Applications/Codex.app/Contents/Resources/codex',
        '/Applications/ChatGPT.app/Contents/Resources/codex',
    ]
    if not configured:
        import platform
        build = {'Darwin': 'macos', 'Linux': 'linux'}.get(platform.system())
        arch = {'arm64':'aarch64','aarch64':'aarch64','x86_64':'x86_64'}.get(platform.machine())
        if build and arch:
            extensions = (Path.home()/'.vscode/extensions').glob('openai.chatgpt-*/bin/'+build+'-'+arch+'/codex')
            candidates.extend(sorted(extensions, key=lambda p:p.stat().st_mtime, reverse=True))
    for item in candidates:
        if item and Path(item).is_file() and os.access(item, os.X_OK):
            return str(Path(item).resolve())
    raise ValueError('Install Codex CLI on the dashboard host or set BOARD_CODEX_BIN.')


def response_error(value):
    text = str(value.get('message') or value.get('code') or 'Unknown provider error') if isinstance(value, dict) else str(value)
    return ValueError('Codex: '+text[:400])


async def generate(prompt, instructions, tools, *, model=None, activity=None, web_search=True, followup=None):
    """Expose just the scoped CAD operations. Public web search is hosted by Codex. activity(item) sees each web search and each
    interim commentary message; followup(final) may return the next prompt for the same thread (the done-gate, the review)."""
    switches = {'features.apps':False, 'features.plugins':False, 'features.hooks':False,
                'features.shell_tool':False, 'features.unified_exec':False, 'features.multi_agent':False,
                'features.computer_use':False, 'features.memories':False, 'features.skip_host_skill_discovery':True,
                'project_doc_max_bytes':0, 'web_search':'live' if web_search else 'disabled'}
    argv = [executable(), 'app-server']
    for key,value in switches.items():
        argv.extend(['-c',key+'='+json.dumps(value)])
    # Keep the application process, physical project files and any user's current CLI session separate.
    with tempfile.TemporaryDirectory(prefix='cad-agent-') as folder:
        process = await asyncio.create_subprocess_exec(*argv, cwd=folder, stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, limit=8*1024*1024, start_new_session=True)
        index = 0
        async def send(payload):
            process.stdin.write(json.dumps(payload,separators=(',',':'),allow_nan=False).encode()+b'\n')
            await process.stdin.drain()

        async def receive():
            line = await process.stdout.readline()
            if not line:
                raise ValueError('Codex disconnected before completing the project turn.')
            return json.loads(line)

        async def request(method, params):
            nonlocal index
            index += 1
            await send(dict(id=index, method=method, params=params))
            while True:
                message=await receive()
                if message.get('id')==index and 'method' not in message:
                    if 'error' in message:raise response_error(message['error'])
                    return message['result']
                if 'id' in message and 'method' in message:
                    await deny(message)

        async def deny(message):
            await send(dict(id=message['id'],error={'code':-32601,'message':'Unavailable in the project workspace.'}))

        try:
            await asyncio.wait_for(request('initialize',dict(clientInfo=dict(name='own_everything_cad',title='Own Everything CAD',version='1.0'),capabilities=dict(experimentalApi=True))),30)
            await send(dict(method='initialized'))
            config=await asyncio.wait_for(request('config/read',dict(includeLayers=False)),30)
            external=config.get('config',{}).get('mcp_servers') or {}
            scoped_config={**switches, **{'mcp_servers.'+name+'.enabled':False for name in external}}
            options=dict(cwd=folder,approvalPolicy='never',sandbox='read-only',ephemeral=True,environments=[],
                         selectedCapabilityRoots=[], config=scoped_config,developerInstructions=instructions,
                         dynamicTools=[dict(type='function',name=t.name,description=t.description,inputSchema=t.schema,deferLoading=False) for t in tools])
            if model:options['model']=model
            started=await asyncio.wait_for(request('thread/start',options),60)
            thread=started['thread']['id']
            await asyncio.wait_for(request('turn/start',dict(threadId=thread,environments=[],input=[dict(type='text',text=prompt)])),60)
            handlers={tool.name:tool for tool in tools}
            final=''
            while True:
                message=await receive()
                method=message.get('method');params=message.get('params',{})
                if 'id' in message and method=='item/tool/call' and params.get('threadId')==thread:
                    try:
                        tool=handlers[params['tool']]
                        result=await tool.handler(params['arguments'])
                        items=[]
                        for item in result['content']:
                            if item.get('type')=='text':items.append(dict(type='inputText',text=item['text']))
                            elif item.get('type')=='image':items.append(dict(type='inputImage',imageUrl='data:'+item['mimeType']+';base64,'+item['data']))
                        output=dict(success=not result.get('isError',False),contentItems=items)
                    except (ValueError,TypeError,KeyError,LookupError,RuntimeError) as exc:
                        output=dict(success=False,contentItems=[dict(type='inputText',text=str(exc)[:700])])
                    await send(dict(id=message['id'],result=output))
                elif method and 'id' in message:
                    await deny(message)
                elif params.get('threadId')==thread and method=='item/completed':
                    item=params['item']
                    if item['type']=='agentMessage' and item.get('phase')!='commentary':final=item.get('text','')
                    if activity and (item['type']=='webSearch' or (item['type']=='agentMessage' and item.get('phase')=='commentary')):activity(item)
                elif params.get('threadId')==thread and method=='turn/completed':
                    turn=params['turn']
                    if turn['status']!='completed':raise response_error(turn.get('error') or turn['status'])
                    if not final:raise ValueError('Codex ended the turn without a reply.')
                    following=await followup(final) if followup else None
                    if not following:return final
                    # (9 Dec) the same thread continues: the definition of done or the independent review sends the agent back
                    final=''
                    await asyncio.wait_for(request('turn/start',dict(threadId=thread,environments=[],input=[dict(type='text',text=following)])),60)
        finally:
            if process.returncode is None:
                process.stdin.close()
                try:await asyncio.wait_for(process.wait(),3)
                except asyncio.TimeoutError:
                    try:os.killpg(process.pid,signal.SIGTERM)
                    except ProcessLookupError:pass
                    try:await asyncio.wait_for(process.wait(),3)
                    except asyncio.TimeoutError:
                        try:os.killpg(process.pid,signal.SIGKILL)
                        except ProcessLookupError:pass
                        await process.wait()
