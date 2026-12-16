"""The project agent's eyes: renders of a saved revision (view sheet, single views, exploded, section) and of
one component, zoom into renders and project photos at full resolution, and web images saved with their
source. Called through the registered conversation tools, without starting an agent turn."""
import asyncio
import base64
import io
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def picture(block):
    from PIL import Image
    assert block['type']=='image' and block['mimeType'] in ('image/png','image/jpeg')
    return Image.open(io.BytesIO(base64.b64decode(block['data']))).convert('RGB')


def run():
    import numpy as np
    from PIL import Image
    import cad_history as cad
    import project_chat as chat
    import project_queue as queue
    import project_render as render
    import projects

    projects.initialize()
    with projects.database() as db:
        pid=projects.create(db,'Render check')
        block=dict(id='blank',type='block',args=dict(width=40,depth=50,height=40))
        rev=cad.commit(db,pid,dict(base=0,component='clamp',message='Clamp',definition=dict(name='Clamp block',tip=3,features=[
            block,dict(id='bar-bore',type='hole',plane=dict(face='+X'),args=dict(x=25,y=20,diameter=31.8)),
            dict(id='m5',type='hole',plane=dict(face='+Z'),args=dict(x=8,y=8,diameter=5))])),'Check')
        rev=cad.commit(db,pid,dict(base=rev,component='bar',message='Bar',definition=dict(name='Handlebar',tip=1,features=[
            dict(id='tube',type='cylinder',plane=dict(origin=[-30,25,20],normal='+X'),args=dict(diameter=31.8,height=100))])),'Check')
        # An owner photo: 4000 x 3000 with a red mark in the lower-right corner only.
        photo=Image.new('RGB',(4000,3000),(240,240,240));photo.paste((200,0,0),(3800,2850,3900,2950))
        eid=projects.uid();buffer=io.BytesIO();photo.save(buffer,'PNG')
        (projects.ROOT/'media'/eid).write_bytes(buffer.getvalue())
        projects.entry(db,pid,eid,'media','Owner photo of the mount',mime='image/png',size=len(buffer.getvalue()))
        mid,_=queue.enqueue(db,pid,'Show me the clamp.','render-check-0001','codex')
        db.execute("UPDATE project_message SET state='pending' WHERE id=?",(mid,))

    tools={t.name:t for t in chat.project_tools(pid,mid,'codex')}
    assert {'render','zoom','web_image'}<=set(tools)
    assert tools['render'].schema['properties']['view']['enum'][0]=='views'

    def call(name,**args):
        reply=asyncio.run(tools[name].handler(args))
        assert not reply.get('isError') and set(reply)=={'content'},reply
        return reply['content'][0]['text'],picture(reply['content'][1])

    def colours(image):
        pixels=np.asarray(image).reshape(-1,3)
        return {tuple(c) for c in pixels[::7]}

    # The view sheet: 8 tiles, both parts drawn, orthographic tiles at one scale.
    text,sheet=call('render',revision=rev)
    assert sheet.size==(1568,784) and 'Sheet of 8 views' in text and 'revision 2' in text,text
    pixels=np.asarray(sheet)
    clamp_colour=np.array(render.PALETTE[0]);bar_colour=np.array(render.PALETTE[1])
    def share(image,colour):
        p=np.asarray(image).reshape(-1,3).astype(int)
        return float(np.mean(np.all(np.abs(p-colour)<=60,axis=1)))
    assert share(sheet,clamp_colour)>.01 and share(sheet,bar_colour)>.01
    render_id=text.split()[1];assert render_id.startswith('render-')
    # Single views: iso, exploded and a section through the bore with hatched cut faces.
    text,iso=call('render',revision=rev,view='iso')
    assert iso.size==(1200,900) and 'Isometric' in text
    text,exploded=call('render',revision=rev,view='exploded')
    assert 'Exploded' in text
    text,section=call('render',revision=rev,view='section',section={'normal':'+Y'})
    assert 'Section' in text and 'cut faces hatched' in text,text
    dark=np.asarray(section).astype(int)
    hatch_clamp=np.all(np.abs(dark-clamp_colour*.45)<=14,axis=2).mean()
    hatch_bar=np.all(np.abs(dark-bar_colour*.45)<=14,axis=2).mean()
    assert hatch_clamp>.002 and hatch_bar>.002,(hatch_clamp,hatch_bar)
    # One component in its own frame, hiding nothing else.
    text,component=call('render',revision=rev,component='clamp',view='right')
    assert 'clamp · Clamp block in its own STEP frame' in text and 'Right' in text
    middle=np.asarray(component)[450,600]
    assert np.all(middle>240),middle   # looking along X through the Ø31.8 bore: the background shows in its centre
    # Zoom: renders are drawn again; photos are cropped from the original pixels.
    zoom_id=text.split()[1]
    text,closer=call('zoom',id=zoom_id,region=[.3,.3,.7,.7])
    assert 'drawn again at full detail' in text and closer.size[0]==1200
    text,crop=call('zoom',id=eid,region=[.9,.9,1,1])
    assert 'original 4000 × 3000 px' in text and 'pixels [3600, 2700, 4000, 3000]' in text,text
    assert crop.size==(768,576) and .07<share(crop,np.array([200,0,0]))<.1   # the 100 px mark is 1/12 of the 400 x 300 crop
    text,sheet_crop=call('zoom',id=render_id,region=[0,0,.25,.5])
    assert sheet_crop.size==(768,768) and 'original 1568 × 784 px' in text
    # Web images: image types only, size-limited, saved with the source URL, then zoomable.
    def served(content,mime):
        return lambda url:(200,url,content,mime)
    png=io.BytesIO();Image.new('RGB',(640,480),(10,120,200)).save(png,'PNG');png=png.getvalue()
    jpeg=io.BytesIO();Image.new('RGB',(64,48),(9,9,9)).save(jpeg,'JPEG');jpeg=jpeg.getvalue()
    with projects.database() as db:
        result=render.web_image(db,pid,{'url':'https://maker.example/clamp.png'},fetch=served(png,'image/png'),message=mid)
        web_id=result['content'][0]['text'].split()[2]
        row=db.execute('SELECT url,mime,size,width,height,message FROM research_media WHERE id=? AND project=?',(web_id,pid)).fetchone()
        assert tuple(row)==('https://maker.example/clamp.png','image/png',len(png),640,480,mid)
        assert (projects.ROOT/'media'/web_id).read_bytes()==png
        assert not db.execute('SELECT 1 FROM entry WHERE id=?',(web_id,)).fetchone()   # research is not an owner input
        for url,fetch,words in [('http://maker.example/a.png',served(png,'image/png'),'https'),
                                ('https://maker.example/page',served(b'<html>','text/html'),'Only JPEG, PNG, WebP and GIF'),
                                ('https://maker.example/a.svg',served(b'<svg/>','image/svg+xml'),'Only JPEG, PNG, WebP and GIF'),
                                ('https://maker.example/big.png',served(png+b'0'*(10*1024*1024),'image/png'),'larger than 10 MiB'),
                                ('https://maker.example/fake.png',served(jpeg,'image/png'),'the file is JPEG'),
                                ('https://maker.example/junk.png',served(b'not an image','image/png'),'not a readable image'),
                                ('https://maker.example/gone.png',lambda url:(404,url,b'','text/html'),'HTTP 404')]:
            try:render.web_image(db,pid,{'url':url},fetch=fetch)
            except ValueError as exc:assert words in str(exc),(words,str(exc))
            else:raise AssertionError('admitted '+url)
    text,web_crop=call('zoom',id=web_id,region=[0,0,.5,.5])
    assert 'web image' in text and 'https://maker.example/clamp.png' in text and web_crop.size==(768,576)
    try:asyncio.run(tools['web_image'].handler({'url':'http://maker.example/a.png'}))
    except ValueError as exc:assert 'https' in str(exc)
    else:raise AssertionError('The tool fetched a plain http URL.')
    for bad in ({'id':'render-0000','region':[0,0,1,1]},{'id':eid,'region':[.5,.5,.4,.9]}):
        try:asyncio.run(tools['zoom'].handler(bad))
        except (ValueError,LookupError):pass
        else:raise AssertionError('zoom accepted '+json.dumps(bad))
    # (14 Dec) a measurement asked about, marked on a render of the model: its 3D ends (mm) land on the part's own corners in that picture, the
    # render kept as the question's picture
    import project_questions as questions
    text,front=call('render',revision=rev,component='clamp',view='front')
    front_id=text.split()[1]
    media=lambda:sorted(p.name for p in (projects.ROOT/'media').iterdir())
    kept=media()
    block_width={'kind':'number','title':'Block width','guide':'width','render':front_id,'marks':[[0,0,40],[40,0,40]]}
    with projects.database() as db:
        spec=questions.clean_item(db,pid,block_width)
        assert spec['instructions']=='' and len(spec['points'])==4 and 'photo' not in spec,spec   # (14 Dec, after review) checked here, kept once accepted
        # (14 Dec, after review) a refused item or batch keeps no picture: one mark on a width (it takes two ends), a batch with a refused choice
        for items,words in (([dict(block_width,marks=[[0,0,40]])],'marks for a length: 2 point(s) of the model, nested'),
                            ([block_width,{'kind':'choice','title':'Finish','instructions':'Pick one.','options':['Raw']}],'2 to 8')):
            try:questions.ask(db,pid,mid,items)
            except ValueError as exc:assert words in str(exc),(words,str(exc))
            else:raise AssertionError('asked '+json.dumps(items))
        assert media()==kept and not db.execute("SELECT 1 FROM entry WHERE project=? AND kind='frame'",(pid,)).fetchone(),'a refused item leaves no picture'
        asked=questions.ask(db,pid,mid,[block_width])
        photo=db.execute('SELECT photo FROM question WHERE id=?',(next(i['id'] for i in asked['items'] if i['kind']=='number'),)).fetchone()[0]
        assert tuple(db.execute('SELECT kind,content,mime FROM entry WHERE id=?',(photo,)).fetchone())==('frame',front_id+'.png','image/png')
        assert (projects.ROOT/'media'/photo).read_bytes()==(projects.ROOT/'renders'/pid/(front_id+'.png')).read_bytes()
        assert media()==sorted(kept+[photo]),'one file: the accepted question\'s render'
    x1,y1,x2,y2=spec['points'];width,height=front.size;px=np.asarray(front).astype(int)
    assert abs(y1-y2)<1e-3 and x2>x1,spec['points']   # the top edge seen from the front: level, X to the right
    for (fx,fy),side in (((x1,y1),1),((x2,y2),-1)):   # each corner: white outside it, the part inside it
        x,y=fx*width,fy*height
        assert np.all(px[int(y-7),int(x-7*side)]>235),('outside',fx,fy,px[int(y-7),int(x-7*side)])
        assert not np.all(px[int(y+7),int(x+7*side)]>235),('inside',fx,fy,px[int(y+7),int(x+7*side)])
    with projects.database() as db:
        for bad,words in (({'render':front_id,'marks':[[0,0,40],[40,0,40]],'points':[.1,.1,.2,.2]},'no points'),
                          ({'marks':[[0,0,40],[40,0,40]]},'give render'),
                          ({'render':render_id,'marks':[[0,0,40],[40,0,40]]},'one view'),
                          ({'render':front_id,'marks':[[0,0,40],[4000,0,40]]},'outside render'),
                          ({'render':'render-0000','marks':[[0,0,40],[40,0,40]]},'render id'),
                          ({'render':front_id,'photo':eid},'one picture')):
            try:questions.clean_item(db,pid,dict({'kind':'number','title':'Block width','guide':'width'},**bad))
            except ValueError as exc:assert words in str(exc),(words,str(exc))
            else:raise AssertionError('accepted '+json.dumps(bad))
    assert media()==sorted(kept+[photo]),'no picture kept by a refused item'
    print('Renders: 8-view sheet, iso, exploded, hatched section of both parts, component view through its bore; '
          'zoom re-draws renders and crops a 4000 px photo at full resolution; web image saved with its URL and zoomable; '
          'non-images, SVG, oversize, mislabelled, unreadable, 404 and http URLs refused; '
          'a measurement marked on a front render lands on the block\'s corners, its render kept as the question\'s picture once asked '
          '(a refused item or batch keeps none).')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA']=tmp
        os.environ['BOARD_WORK_EVENTS']=str(Path(tmp)/'events.jsonl')
        run()
