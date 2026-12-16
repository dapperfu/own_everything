"""Read back the actual drawing, assembly PDF, and native study returned to a project conversation."""
import asyncio
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def run():
    import cad_history as cad
    import project_chat as chat
    import project_queue as queue
    import projects

    projects.initialize()
    with projects.database() as db:
        pid = projects.create(db,'Artifact and reconnect test')
        other = projects.create(db,'Other project')
        bar = dict(name='Coupon',tip=1,
                   features=[dict(id='blank',type='block',args=dict(width=40,depth=10,height=6))],
                   loads=[dict(case='Axial test',face='+X',force=[600,0,0])])
        rev = cad.commit(db,pid,dict(base=0,component='bar',message='Coupon',definition=bar),'Test')
        seat = dict(name='Seat',tip=1,placement={'parent':'bar','origin':[0,0,6]},
                    features=[dict(id='seat',type='block',args=dict(width=6,depth=7,height=5))],
                    mates=[dict(part='bar',axis=[0,0,1],travel=10,retention='held',support='Hold the coupon upright.')])
        rev = cad.commit(db,pid,dict(base=rev,component='seat',message='Seat',definition=seat),'Test')
        mid,_ = queue.enqueue(db,pid,'Inspect my part and its stress case.','artifact-check-normal-001','codex')
        db.execute("UPDATE project_message SET state='pending' WHERE id=?",(mid,))

    tools = {t.name:t for t in chat.project_tools(pid,mid,'codex')}
    async def verify_tools():
        for kind in ('drawing','assembly','drawing'):
            args = dict(kind=kind,revision=rev,component='bar' if kind=='drawing' else '',page=1)
            reply = await tools['inspect_export'].handler(args)
            assert not reply.get('isError'), reply
        study = dict(revision=rev,part='bar',case='Axial test',fixedFace='-X',supportBasis='Clamped test end',
                     modulusMPa=70000.,poisson=0.,materialSource='https://example.org/synthetic-test-material')
        reply = await tools['static_study'].handler({'json':json.dumps(study)})
        assert not reply.get('isError'), reply
        saved=json.loads(reply['content'][0]['text'])
        assert saved['viewerUrl']==f"/p/{pid}/?rev={rev}#ws=analysis&study={saved['study']['id']}"
        return saved['viewerUrl']

    viewer_url=asyncio.run(verify_tools())
    with projects.database() as db:
        links = queue.history(db,pid)[0]['artifacts']
        assert viewer_url in {item['href'] for item in links}
        assert len(links)==3 and all(f'/p/{pid}/' in a['href'] and f'rev={rev}' in a['href'] for a in links)
        assert 'artifacts' not in queue.history(db,pid,through=mid)[0] and not queue.history(db,other)
    try:
        asyncio.run(tools['inspect_export'].handler(dict(kind='drawing',revision=rev,component='missing',page=1)))
    except ValueError:
        pass
    else:
        raise AssertionError('An unknown component received a drawing.')
    with projects.database() as db:
        assert queue.history(db,pid)[0]['artifacts']==links
    print('Drawings, guide, and stress study tied to the generating turn, saved revision and correct project.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA'] = tmp
        os.environ['BOARD_WORK_EVENTS'] = str(Path(tmp)/'events.jsonl')
        run()
