"""Both generators inspect real document content, including a scanned but dimensioned catalog page."""
import asyncio
import base64
import io
import json
import os
from pathlib import Path
import tempfile
import sys
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def run():
    from PIL import Image,ImageDraw,ImageFont
    import cad_history as cad
    import project_chat
    import projects as p
    import public_document
    import purchase_documents as d
    p.initialize()
    with p.database() as db:
        pid=p.create(db,'Purchased component source fixture')
        purchase=dict(manufacturer='Example',mpn='C-8-20',catalog='https://supplier.example/item',drawing='https://supplier.example/file',geometry='manufacturer drawing')
        part=dict(name='Straight sleeve',features=[dict(id='envelope',type='cylinder',args=dict(diameter=8,height=20))],tip=1,
                  manufacturing=dict(purchase=purchase,process='Purchased'))
        rid=cad.commit(db,pid,dict(base=0,component='part',message='Model sourced part',definition=part),'Fixture')
    for provider in ('claude','codex'):
        tool=next(t for t in project_chat.project_tools(pid,1,provider) if t.name=='product_document')
        assert tool.schema['required']==['json']
    def call(**kw):
        return asyncio.run(tool.handler(dict(json=json.dumps(dict(revision=rid,component='part',**kw)))))['content']
    url=purchase['drawing']
    with patch.object(public_document,'read',return_value=(404,url,b'','text/html')):
        unavailable=json.loads(call()[0]['text'])
        assert unavailable['status']=='unavailable' and '404' in d.source_requirement(pid,purchase,lambda:[])
    thumbnail=io.BytesIO();Image.new('RGB',(74,99),'white').save(thumbnail,'JPEG')
    with patch.object(public_document,'read',return_value=(200,url,thumbnail.getvalue(),'image/jpeg')):
        bad=call(refresh=True);info=json.loads(bad[0]['text'])
        assert info['status']=='thumbnail' and bad[1]['type']=='image'
        dismissed=json.loads(call(mode='record',sha256=info['sha256'],classification='not dimensional',reason='Certification logo without dimensions.')[0]['text'])
        assert dismissed['status']=='insufficient' and 'Certification logo' in d.source_requirement(pid,purchase,lambda:[])
    # A true scanned PDF has no text layer, so witness the marks on the actual rendered page.
    image=Image.new('RGB',(700,400),'white');draw=ImageDraw.Draw(image)
    draw.rectangle((100,105,600,280),outline='black',width=4)
    draw.text((120,120),'C-8-20   DIAMETER 8 mm   LENGTH 20 mm',fill='black',font=ImageFont.load_default(size=20))
    scanned=io.BytesIO();image.save(scanned,'PDF',resolution=100)
    with patch.object(public_document,'read',return_value=(200,url,scanned.getvalue(),'application/octet-stream')):
        content=call(refresh=True);info=json.loads(content[0]['text'])
        assert info['format']=='PDF' and info['pages']==1 and not info['text'].strip() and len(base64.b64decode(content[1]['data']))>1000
        assert info['remainingCount']==2
        evidence=dict(feature='envelope',parameter='diameter',sourceMm=8,label='DIAMETER 8 mm',region=[.14,.28,.8,.42])
        try:call(mode='record',sha256=info['sha256'],dimensions=[dict(evidence,region=[0,0,.09,.09])])
        except ValueError:pass
        else:raise AssertionError('Blank area admitted as dimension evidence.')
        partial=json.loads(call(mode='record',sha256=info['sha256'],dimensions=[evidence])[0]['text'])
        assert partial['status']=='partial'
        finished=json.loads(call(mode='record',sha256=info['sha256'],dimensions=[dict(evidence,parameter='height',sourceMm=20,label='LENGTH 20 mm')])[0]['text'])
        assert finished['status']=='reviewed' and len(finished['dimensions'])==2
        assert not d.source_requirement(pid,purchase,lambda:[dict(type=f['type'],args=f['args']) for f in part['features']])
        changed=[dict(part['features'][0],args=dict(diameter=10,height=20))]
        assert d.source_requirement(pid,purchase,lambda:changed) and not d.source_requirement(pid,purchase,lambda:[dict(type=f['type'],args=f['args']) for f in part['features']])
    from bom_tasks import get as bom
    # A manufacturer table can be the sole dimensional source; a broken attached drawing remains a finding.
    catalog=dict(purchase);catalog.pop('drawing')
    def spec(buy):
        nonlocal rid
        with p.database() as db:
            rid=cad.commit(db,pid,dict(base=rid,component='part',message='Update source',edit=dict(kind='specification',
                manufacturing=dict(process='Purchased',purchase=buy))),'Fixture')
    def tasks():
        with p.database() as db:return [r['key'] for r in bom(db,pid,rid,'mine')['items']]
    spec(catalog)
    assert 'cad-source-part' in tasks()
    html=b'<html><body><h1>C-8-20</h1><p>Outside diameter 8 mm. Axial length 20 mm.</p></body></html>'
    with patch.object(public_document,'read',return_value=(200,catalog['catalog'],html,'text/html')):
        info=json.loads(call(source='catalog')[0]['text'])
        info=json.loads(call(mode='record',source='catalog',sha256=info['sha256'],dimensions=[
            dict(feature='envelope',parameter='diameter',sourceMm=8,quote='Outside diameter 8 mm.'),
            dict(feature='envelope',parameter='height',sourceMm=20,quote='Axial length 20 mm.')])[0]['text'])
        assert info['status']=='reviewed' and 'cad-source-part' not in tasks()
    spec(dict(catalog,drawing=catalog['catalog']))
    assert not any(k in tasks() for k in ('cad-source-part','cad-drawing-source-part'))
    spec(dict(purchase,drawing='https://supplier.example/dead'))
    with patch.object(public_document,'read',return_value=(410,'https://supplier.example/dead',b'','text/html')):
        call()
        assert 'cad-drawing-source-part' in tasks()
    # Read a real supplier-like zipped STEP, record exact OCCT measurements and bind them to the model.
    import cadquery as cq
    import zipfile
    step=Path(os.environ['BOARD_WORK_DATA'])/'catalog-part.step'
    cq.exporters.export(cq.Solid.makeCylinder(4,20),str(step))
    bundle=io.BytesIO()
    with zipfile.ZipFile(bundle,'w',zipfile.ZIP_DEFLATED) as z:z.writestr('folder/model.stp',step.read_bytes())
    original=dict(catalog,cad='https://supplier.example/model',geometry='supplier CAD')
    spec(original)
    assert 'cad-model-source-part' in tasks()
    with patch.object(public_document,'read',return_value=(200,original['cad'],bundle.getvalue(),'application/octet-stream')):
        blocks=call(source='cad');info=json.loads(blocks[0]['text'])
        assert info['format']=='STEP solid' and info['solids']==1 and abs(info['volumeMm3']-3.14159265*4**2*20)<.0001
        assert blocks[1]['type']=='image' and info['measurementsMm']['cylinder.1.diameter']==8
        dims=[dict(feature='envelope',parameter='height',sourceMm=20,sourceMeasure='bounds.Z'),
              dict(feature='envelope',parameter='diameter',sourceMm=8,sourceMeasure='cylinder.1.diameter')]
        try:call(mode='record',source='cad',sha256=info['sha256'],dimensions=[dict(dims[0],sourceMm=42)])
        except ValueError:pass
        else:raise AssertionError('Invented STEP measurement was accepted.')
        ok=json.loads(call(mode='record',source='cad',sha256=info['sha256'],dimensions=dims)[0]['text'])
        assert ok['status']=='reviewed' and 'cad-model-source-part' not in tasks()
    with patch('socket.getaddrinfo',return_value=[(2,1,6,'',('127.0.0.1',443))]):
        try:public_document.read(url)
        except ValueError:pass
        else:raise AssertionError('Non-public manufacturer URL accepted.')
    for url in ('http://vendor.example/a','https://user:pw@vendor.example/a','https://vendor.example:8443/a'):
        try:public_document.read(url)
        except ValueError:pass
        else:raise AssertionError('Invalid manufacturer URL accepted.')
    print('PASS catalog-only and shared-source BOM clearance, explicit dead links, genuine zipped STEP dimensions, scanned drawings and revision-bound source evidence.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA']=tmp
        run()
