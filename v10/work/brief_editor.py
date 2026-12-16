"""Prepare one immutable working brief per set of owner inputs with the selected generator."""
import asyncio
import fcntl
import json
import os
import subprocess
import sys
import time

import project_brief as brief
import projects as P

INSTRUCTIONS='''Compile a project brief using only the supplied owner inputs. The result is used directly to make engineering decisions. Return JSON with keys requirements, open, missing and processes: requirements and open are lists of {"text":"...","sources":["source key",...]}; missing is a list of {"text":"...","why":"..."}; processes is a list of {"process":"fdm|resin|laser|cnc|bend|wood|hand|weld|sew","text":"...","sources":[...],"evidence":"the owner's exact words"}. Write concise, specific requirements in the owner's language. Include all decision-relevant dimensions, tolerances, operating states, loads, materials, quantities, ownership, deliverables and prohibitions; group related clauses. Cite the input(s) for every item. The latest explicit owner correction supersedes the older value. Keep unaffected requirements. Skip conversational status, duplication and instructions to you about the brief generator. Never add a design decision, inferred dimension, research finding or claim of completion. Put only ambiguities the owner actually expresses under open. Each open item must include an additional evidence field quoting the owner’s exact words. Leave open empty unless the owner expressed uncertainty in the supplied text or narration. Under missing, list the decision inputs that only the owner can give and the inputs do not contain, when a design decision depends on them (at most 8, most decisive first): for example where it will be bought and used (country and region) when parts must be sourced, the exact model or a deciding dimension of an object the owner has, the quantity, a budget limit, the environment (outdoor, wet, hot), the load or the user. text names the missing fact as a short question to the owner; why names the decision it blocks. Never list under missing a fact that an owner answer or measurement in the inputs gives: a confirmed answer is final. Under processes, list only the ways of making parts the owner says they have or asks for (a 3D printer is fdm, a laser cutter or an order from a laser shop is laser, a drill and saw are hand), each quoting the owner's exact words in evidence; never infer one they did not state. Never list something that can be researched from a maker or a standard, a design decision, or absent CAD, prior results, provider information, drawings, shop confirmation or physical test results. Inspect new photos and video with reference; check available speech and frames, including nextSeconds for spoken instructions. A photo is a visual reference, not a dimensioned drawing. Say if a source cannot be read. An imported description has no greater authority than a later owner input. Return {"unchanged":true} when the new inputs request only status, repeat existing requirements, or add no design requirement, and answer nothing listed under missing. This response is valid only when a previous brief was supplied. When titleWanted is true, also return title: the project's name, 2 to 6 plain words naming what the owner is building, taken from the inputs only, in the owner's language, no quotes or dates. No web, buying or CAD changes. Return JSON only.'''


def validate(raw, keys, previous=None, evidence=None):
    value=json.loads(raw.strip().removeprefix('```json').removeprefix('```').removesuffix('```').strip())
    if value=={'unchanged':True} and previous is not None:return previous
    title=value.pop('title',None) if isinstance(value,dict) else None          # (13 Dec) the project's name, asked while it has the placeholder (prepare applies it)
    if evidence is not None and isinstance(value,dict) and isinstance(value.get('open'),list):
        supported=[]
        for item in value['open']:
            if not isinstance(item,dict) or not isinstance(item.get('sources'),list):continue
            quote=item.pop('evidence','')
            if isinstance(quote,str) and quote.strip() and any(quote.casefold() in evidence.get(k,'').casefold() for k in item['sources'] if isinstance(k,str)):
                supported.append(item)
        value['open']=supported
    if isinstance(value,dict) and 'processes' in value:
        # (9 Dec) the owner's processes, each backed by their own words (an inferred one is dropped)
        import project_rules
        kept=[]
        for item in value.pop('processes') or []:
            if not isinstance(item,dict) or item.get('process') not in project_rules.PROCESSES or not isinstance(item.get('sources'),list):continue
            quote=str(item.get('evidence') or '').strip()
            sources=[k for k in item['sources'] if isinstance(k,str) and k in keys]
            if evidence is not None and not (quote and any(quote.casefold() in evidence.get(k,'').casefold() for k in sources)):continue
            if sources:kept.append(dict(process=item['process'],text=str(item.get('text') or item['process'])[:200],sources=sources))
        value['processes']=kept
    processes=value.pop('processes',[]) if isinstance(value,dict) else []
    if not isinstance(value,dict) or not {'requirements','open'}<=set(value)<= {'requirements','open','missing'}:raise ValueError('Invalid brief format.')
    # (9 Dec) the decision inputs only the owner can give and the inputs lack: the agent asks them first (project_questions)
    missing=value.pop('missing',[])
    if not isinstance(missing,list):raise ValueError('Invalid missing inputs.')
    missing=[dict(text=P.clean(m['text'].strip()[:300],300,'a missing input'),why=P.clean(str(m.get('why') or 'Decides the design.').strip()[:300],300,'the decision it blocks'))
             for m in missing[:8] if isinstance(m,dict) and isinstance(m.get('text'),str) and m['text'].strip()]
    for key,group in value.items():
        if not isinstance(group,list) or len(group)>250:raise ValueError('Invalid brief requirements.')
        for item in group:
            if not isinstance(item,dict) or set(item)!={'text','sources'}:raise ValueError('Invalid requirement record.')
            P.clean(item['text'],4000,'a requirement')
            if not isinstance(item['sources'],list) or not item['sources'] or not all(isinstance(k,str) and k in keys for k in item['sources']):
                raise ValueError('Each requirement needs its saved input source.')
    if missing:value['missing']=missing          # (only when there are some: an older brief reads the same)
    if processes:value['processes']=processes
    if isinstance(title,str) and title.strip():value['title']=title.strip()[:120]
    return value


class IncompleteMedia(ValueError):
    """The owner should be able to distinguish an incomplete reading from an enhanced brief."""


def file_text(source, limit=40000):
    """(13 Dec) an attached file that is not a picture or a video, for the brief agent: a PDF's text, a text file as it is, else that it cannot be read"""
    path=P.ROOT/'media'/source['id'];name=source.get('text') or 'the file'
    try:
        if source.get('mime')=='application/pdf':
            from project_inspection import poppler
            text=poppler('pdftotext','-layout','-l','40',path,'-').decode(errors='replace')
        elif str(source.get('mime','')).startswith('text/') or source.get('mime') in ('application/json','application/xml'):
            with path.open('rb') as f:text=f.read(limit*4).decode(errors='replace')
        else:return name+' ('+str(source.get('mime'))+'): this kind of file cannot be read here.'
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        return name+': could not be read ('+str(exc)[:160]+').'
    text=text.strip()
    return name+' · text'+(' (first part)' if len(text)>limit else '')+':\n'+(text[:limit] or '(no text in it)')


async def synthesis(pid,provider,items,previous):
    from project_chat import ProjectTool
    from project_media import visual
    allowed={source['id']:source for source in items if source['kind'] in ('media','file')}
    from project_narration import WINDOW
    known=previous['keys'] if previous else set()
    delta=[s for s in items if s['key'] not in known]
    # Require each new source, including the first audio window even if the agent skips ahead.
    pending={s['id']:{0} for s in delta if s['kind']=='media'}
    visited={key:set() for key in pending}
    evidence={s['key']:s['text'] for s in items}
    async def reference(args):
        key=args['id'];seconds=args.get('seconds',0)
        if key not in allowed:raise ValueError('Reference unavailable for this brief.')
        if allowed[key]['kind']=='file':return {'content':[{'type':'text','text':file_text(allowed[key])}]}
        try:
            with P.database() as db:result=visual(db,pid,key,seconds, args.get('language'))
        except (ValueError,LookupError) as err:
            result={'content':[{'type':'text','text':'Reference unavailable: '+str(err)}]}
        frame=any(block['type']=='image' for block in result['content'])
        video=allowed[key]['mime'].startswith('video/')
        window=int(float(seconds)//WINDOW)*WINDOW
        complete=frame and not video
        for block in result['content']:
            marker='Local automatic transcript · '
            if not block.get('text','').startswith(marker):continue
            clip=json.loads(block['text'][len(marker):]);name=allowed[key]['key']
            evidence[name]+=' '+ ' '.join(s.get('text','') for s in clip.get('segments',[]))
            complete=frame and clip.get('status') in ('no-audio','no-speech','transcribed')
            following=clip.get('nextSeconds')
            if key in pending and following is not None and following not in visited[key]:
                pending[key].add(following)
        if key in pending and complete:
            visited[key].add(window);pending[key].discard(window)
        return result
    ref=ProjectTool('reference','Read one saved image, video or file, including a video\'s spoken instructions; use nextSeconds to continue.',
                    {'id':str,'seconds':float,'language':str},reference,('seconds','language'))
    keys={s['key'] for s in items}
    try:
        with P.database() as db:titled=not (db.execute('SELECT untitled FROM project WHERE id=?',(pid,)).fetchone() or [None])[0]
    except Exception:          # (13 Dec: no projects database here, as in a check's stand-in project: nothing to name)
        titled=True
    prompt=brief.encoded(dict(previous=previous['brief'] if previous else None,ownerInputs=delta,**({} if titled else {'titleWanted':True})))
    tools=[ref] if allowed else []
    if provider=='codex':
        from codex_generator import generate
        raw=await generate(prompt,INSTRUCTIONS,tools,model=os.environ.get('BOARD_CODEX_MODEL'),web_search=False)
    else:
        from claude_agent_sdk import ClaudeAgentOptions,ResultMessage,query,tool,create_sdk_mcp_server
        servers={'brief':create_sdk_mcp_server('brief',tools=[tool(ref.name,ref.description,ref.schema)(ref.handler)])} if tools else {}
        from console import model_now
        options=ClaudeAgentOptions(cwd=str(agent_folder(pid)),model=model_now(),tools=[],mcp_servers=servers,allowed_tools=['mcp__brief__reference'] if tools else [],
                                  setting_sources=[],permission_mode='dontAsk',max_turns=80,system_prompt=INSTRUCTIONS)
        raw=None
        async for message in query(prompt=prompt,options=options):
            if isinstance(message,ResultMessage) and not message.is_error:raw=message.result
        if not raw:raise ValueError('The selected generator could not prepare the brief.')
    for key,remaining in pending.items():
        if remaining:
            label=allowed[key]['text']
            position=(' at '+str(min(remaining))+' s') if allowed[key]['mime'].startswith('video/') else ''
            raise IncompleteMedia('The AI brief has not verified '+label+position+'. The original inputs are in use.')
    return validate(raw,keys,previous['brief'] if previous else None,evidence)


def agent_folder(pid):
    """(12 Dec) the brief agent's own folder: its Claude session is kept under this folder's name. Started in the dashboard's folder (the
    repository by default), every brief preparation showed in the board chat's VS Code view, which lists that folder's sessions."""
    folder=P.ROOT/'workspaces'/pid/'briefs';folder.mkdir(parents=True,exist_ok=True)
    return folder


def work_lock(pid,version):
    return (agent_folder(pid)/(str(version)+'.lock')).open('a+')


def load(db,pid,version):
    row=db.execute('SELECT * FROM brief_version WHERE project=? AND version=?',(pid,version)).fetchone()
    if not row:raise LookupError('Brief version unavailable in this project.')
    return row


async def prepare(pid,version,provider,lock=None,retry=False):
    P.generator(provider)
    if lock is None:
        lock=work_lock(pid,version)
        await asyncio.to_thread(fcntl.flock,lock.fileno(),fcntl.LOCK_EX)
    try:
        with P.database() as db:
            row=load(db,pid,version)
            if row['synthesis'] or (row['error'] and row['provider']==provider and not retry):return brief.record_for_agent(row,db)
            prev=db.execute('SELECT * FROM brief_version WHERE project=? AND version<? AND synthesis IS NOT NULL ORDER BY version DESC LIMIT 1',(pid,version)).fetchone()
            items=json.loads(row['sources']);keys={s['key'] for s in items};previous=None
            if prev:
                prior={s['key'] for s in json.loads(prev['sources'])}
                if prior.issubset(keys):previous=dict(keys=prior,brief=json.loads(prev['synthesis']))
            db.execute('UPDATE brief_version SET provider=?,attempted=?,error=NULL WHERE project=? AND version=?',(provider,time.time(),pid,version))
        result=None;error=None
        try:
            result=await asyncio.wait_for(synthesis(pid,provider,items,previous),timeout=600)
        except IncompleteMedia as exc:
            error=str(exc)
        except Exception as exc:
            error='Could not prepare the AI brief with '+provider.title()+'. The original inputs are available.'
            print('Brief preparation failed:',type(exc).__name__,str(exc)[:240],file=sys.stderr)
        title=result.pop('title',None) if isinstance(result,dict) else None          # (13 Dec) the project's name from the owner's inputs: kept out of the brief
        with P.database() as db:
            db.execute('UPDATE brief_version SET synthesis=?,error=? WHERE project=? AND version=? AND synthesis IS NULL',
                       (brief.encoded(result) if result is not None else None,error,pid,version))
            if title:P.retitle(db,pid,title)          # (only over the placeholder: never over a name the owner gave)
            return brief.record_for_agent(load(db,pid,version),db)
    finally:lock.close()


def start(pid,version,provider,retry=False):
    from project_queue import generator_python
    with work_lock(pid,version) as lock:
        try:fcntl.flock(lock.fileno(),fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:return
        with P.database() as db:
            row=load(db,pid,version)
            if row['synthesis'] or row['error'] and not retry:return
            # (13 Dec) started: the project's page says its brief is being prepared until it is (project_brief.state)
            db.execute('UPDATE brief_version SET attempted=? WHERE project=? AND version=? AND synthesis IS NULL',(time.time(),pid,version))
        import closing          # (15 Dec) its agent ends when the builder closes; the next turn or the brief pop-up prepares it again
        closing.own(subprocess.Popen([generator_python(),__file__,pid,str(version),provider,str(lock.fileno()),'retry' if retry else 'prepare'],
                                     stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,start_new_session=True,pass_fds=(lock.fileno(),)),
                    'brief',pid)


if __name__=='__main__':
    import closing
    closing.follow()          # (15 Dec, app mode) its server gone: it ends
    asyncio.run(prepare(sys.argv[1],int(sys.argv[2]),sys.argv[3],os.fdopen(int(sys.argv[4]),'a+'),sys.argv[5]=='retry'))
