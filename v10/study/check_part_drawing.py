"""Generate two revision-specific drawings and measure the embedded neutral solids."""
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
import cadquery as cq
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'work'))


def run(tmp):
    import projects as p,cad_history as cad
    from project_drawing import drawing
    from part_drawing import view_layout
    from shop_note_review import dimensional_notes
    assert dimensional_notes({'manufacturing':{'notes':['Remove burrs.','Cut R4 at the corner.','Tap M6.']}})=={2:'Cut R4 at the corner.',3:'Tap M6.'}

    for x,y,z,picture in [(78.001,74.001,8,(86,72)),(498,140,27,(418,235)),(7,8,90,(71,65))]:
        sizes=[(x,y),(z,y),(x,z),picture]
        k,kp,centers=view_layout(sizes)
        if x==78.001:assert k==2
        assert centers[0][0]==centers[2][0] and centers[0][1]==centers[1][1]
        assert centers[0][0]<centers[1][0] and centers[0][1]<centers[2][1]
        boxes=[]
        for i,((w,h),(cx,cy)) in enumerate(zip(sizes,centers)):
            s=kp if i==3 else k
            box=(cx-w*s/2-(12 if i==0 else .5),cy-h*s/2-(10 if i in (0,1) else .5),cx+w*s/2+.5,cy+h*s/2+9)
            assert box[0]>=20 and box[1]>=54 and box[2]<=410 and box[3]<=275
            assert all(min(b[2],box[2])<=max(b[0],box[0]) or min(b[3],box[3])<=max(b[1],box[1]) for b in boxes)
            boxes.append(box)
    from cut_profile import drawing_entities,elements,open_slots
    from solid_dimensions import face_rows
    import ezdxf
    doc=ezdxf.new()
    block=doc.blocks.new('plate')
    block.add_lwpolyline([(0,0),(10,0),(10,8),(30,8),(30,0),(40,0),(40,20),(0,20)],close=True)
    doc.modelspace().add_blockref('plate',(13,17))
    profile=list(elements(drawing_entities(doc.modelspace())))
    assert len(profile)==8
    slots=open_slots(profile)
    assert len(slots)==1
    a,b,floor,width,depth,_=slots[0]
    assert width==20 and depth==8 and tuple(floor)==(33,25)
    assert {tuple(a),tuple(b)}=={(23,17),(43,17)}
    tube=cq.Workplane('XY').circle(8).circle(3).extrude(12).val()
    faces=list(face_rows(tube,lambda x:format(x,'.6g')))
    assert {int(r[0]) for r in faces}==set(range(1,1+len(tube.Faces())))
    assert {r[4] for r in faces if r[4].startswith('Diameter')}=={'Diameter 16 mm','Diameter 6 mm'}
    assert any('Inner boundary' in r[4] for r in faces)
    p.initialize()
    with p.database() as db:
        pid=p.create(db,'Drawing check')
        definition=dict(name='Locating plate',manufacturing=dict(material='Aluminium 6061-T6',process='Machine',tolerance='±0.1 mm',finish='Deburr'),
            tip=2,features=[dict(id='base',type='block',args=dict(width=74,depth=46,height=8)),dict(id='hole',type='hole',args=dict(x=49,y=14,diameter=6))])
        first=cad.commit(db,pid,dict(base=0,component='plate',definition=definition,message='Create plate'),'Check')
        second=cad.commit(db,pid,dict(base=first,component='plate',edit=dict(kind='parameter',feature='base',field='width',value=81),message='Widen plate'),'Check')
        paths=[drawing(db,pid,r,'plate') for r in (first,second)]
        for idx,(path,width) in enumerate(zip(paths,[74,81])):
            body=subprocess.check_output(['pdftotext','-layout',path,'-'],text=True)
            assert all(x in body for x in ('FRONT','RIGHT','TOP','ISOMETRIC','Aluminium 6061-T6','Ø6 through','49','14','±0.1 mm'))
            sheets=[s for s in body.split('\f') if s.strip()]
            for i,sheet in enumerate(sheets,1):
                assert all(x in sheet for x in ('DOCUMENT OWNER','APPROVAL','ISSUE DATE','DRAWING ID','PROJECTION','Third angle','MATERIAL','SHEETS','Unissued','FOR REVIEW','OWN','EVERYTHING'))
                assert re.search(rf'\b{i}\s*/\s*{len(sheets)}\b',sheet)
            assert 'REVISION AUTHOR' in body and 'Check' in body
            dest=Path(tmp)/f'model{idx}.step';subprocess.run(['pdfdetach','-savefile','plate.step','-o',dest,path],check=True)
            solid=cq.importers.importStep(str(dest)).val()
            assert abs(solid.BoundingBox().xlen-width)<1e-5
            assert abs(solid.Volume()-(width*46*8-3.14159265359*3**2*8))<.001
        from part_drawing import shop_confirmation_notes
        notes=[f'Shop confirmation · [csk_std] countersink M5 at ({x}, 27): Ø11.5 (PCBWay standard 10.8): the drawing calls out the size' for x in (-34,34)]
        ops=[(i,'A',float(i),27,'Ø5.5 through + 90° countersink Ø11.5 for M5 on the back face') for i in (3,4)]
        translated,summary=shop_confirmation_notes(notes,ops)
        assert len(translated)==1 and 'A3, A4' in summary[0] and 'Ø10.8' in summary[0]
        assert shop_confirmation_notes(notes[:1],ops)==(notes[:1],[])
        notch=dict(name='Laser coupon',manufacturing=definition['manufacturing'],tip=1,features=[dict(id='base',type='profile',
            args=dict(height=4,rings=[[(-20,0),(0,0),(0,10),(12,10),(12,0),(36,0),(36,25),(-20,25)]]))])
        rev=cad.commit(db,pid,dict(base=second,component='coupon',definition=notch,message='Add notched blank'),'Check')
        coupon=drawing(db,pid,rev,'coupon')
        pages=subprocess.check_output(['pdftotext','-layout',coupon,'-'],text=True).split('\f')
        assert 'ORTHOGRAPHIC VIEWS' in pages[0] and 'Base profile 2' in pages[0]
        assert 'BASE PROFILE' in pages[1] and '56' in pages[1] and '25' in pages[1]
        svg=Path(tmp)/'coupon-cut.svg'
        subprocess.run(['pdftocairo','-f','2','-l','2','-svg',coupon,svg],check=True)
        strokes=[node.attrib for node in ET.parse(svg).getroot().iter() if 'stroke-width' in node.attrib]
        def pen(stroke,mm):
            return abs(float(stroke['stroke-width'])*25.4/72-mm)<.001 and stroke.get('stroke-opacity','1')=='1'
        assert any(pen(line,.5) and line.get('stroke-linejoin')=='round' for line in strokes)
        assert any(pen(line,.18) and line.get('stroke','').startswith('rgb(49.') for line in strokes), 'thin grey dimension lines (0.18 mm, #7d858b)'
        detail=next(pg for pg in pages if 'OPEN SLOT DETAILS' in pg)
        assert 'Width 12' in detail and 'depth 10' in detail
        assert 'Full profile origin (0,0)' in detail and 'Base profile thickness 4 mm' in ''.join(pages)
        walls=[tuple(map(float,pair)) for pair in re.findall(r'(?:First wall|Second wall)\s+([-\d.]+)\s+([-\d.]+)',detail)]
        assert set(walls)=={(20,0),(32,0)} and re.search(r'Floor centre\s+26\s+10\b',detail)
        from types import SimpleNamespace
        import numpy as np
        from profile_sheet import bend_rows
        offset=SimpleNamespace(lo=np.array([-20.,7.]),bends=[np.array([[-10.,12.],[20.,12.]])],labels=[(5,12,'Up 90°')])
        assert bend_rows(offset,lambda v:f'{v:g}')==[('B1','FLAT','10','5','To (40, 5) · Up 90°')]
        bevel=dict(name='Chamfer coupon',manufacturing=definition['manufacturing'],tip=2,features=[
            definition['features'][0],dict(id='rim',type='chamfer',args=dict(face='front',size=1))])
        bevel_rev=cad.commit(db,pid,dict(base=rev,component='bevel',definition=bevel,message='Cut front face bevel'),'Check')
        text=subprocess.check_output(['pdftotext','-layout',drawing(db,pid,bevel_rev,'bevel'),'-'],text=True)
        assert '−Y face edges in the STEP frame' in text and '1 × 45°' in text
        assert 'PROFILE ELEMENTS 1–8' in pages[-2]
        assert paths[0]!=paths[1] and drawing(db,pid,first,'plate')==paths[0]
        laser=dict(name='Laser-cut bracket',manufacturing=dict(material='DC01',process='Laser cutting',tolerance='±0.2 mm',finish='Deburr'),tip=3,
            features=[dict(id='base',type='block',args=dict(width=60,depth=25,height=4)),
                      dict(id='bore',type='hole',args=dict(x=16,y=10,diameter=6)),
                      dict(id='seat',type='countersink',args=dict(x=16,y=10,diameter=10,depth=2,top=True))])
        laser['manufacturing'].update(supplier='laserteile4you',tolerance='247TailorSteel cut table, ±0.20 mm below 35 mm and ±0.25 mm for 35–125 mm.')
        p0=cad.commit(db,pid,dict(base=bevel_rev,component='laser',definition=laser,message='Laser blank and countersink'),'Check')
        f=drawing(db,pid,p0,'laser')
        data=subprocess.check_output(['pdftotext','-layout',f,'-'],text=True)
        assert 'CUT PROFILE' in data and 'laser-laser-cut.dxf' in data
        public=data.split('\f')
        for sheet_name in ('CUT PROFILE','MANUFACTURING REQUIREMENTS'):
            target=next(page for page in public if re.search(r'^\s*'+sheet_name+r'\s*$',page,re.M))
            assert all(value in target for value in ('SELECTED FABRICATOR','Laserteile4you','247TailorSteel','DRAWING TOLERANCES','±0.20','±0.25'))
        assert 'SHOP REFERENCE IN SPECIFICATION' in data and 'REFERENCED SHOP' in data
        from project_drawing import shop_labels
        assert not shop_labels({'supplier':'247tailorsteel','tolerance':'247TailorSteel ±0.20 mm'})['toleranceReferences']
        assert shop_labels({'tolerance':'±0.20 mm'})=={}
        assert 'A1 / A2' in data and 'Base stock contour' not in data and 'Use the 1:1 DXF' in data
        out=Path(tmp)/'cut.dxf'
        subprocess.run(['pdfdetach','-savefile','laser-laser-cut.dxf','-o',out,f],check=True)
        cut=list(elements(drawing_entities(ezdxf.readfile(out).modelspace())))
        circles=[e for e in cut if e.kind=='CIRCLE']
        assert len(circles)==1 and all(abs(x-y)<1e-5 for x,y in zip(circles[0].center,(16,10)))
        assert abs(max(x[0] for x in circles[0].xy)-min(x[0] for x in circles[0].xy)-6)<.02
        laser['features'][1]['diameterTolerance']=dict(lower=0,upper=.012,operation='ream')
        laser['manufacturing']['hold']='Confirm the pilot bore and finishing allowance.'
        p1=cad.commit(db,pid,dict(base=p0,component='pilot',definition=laser,message='Ream the finished bore'),'Check')
        pfile=drawing(db,pid,p1,'pilot')
        assert '.dxf' not in subprocess.check_output(['pdfdetach','-list',pfile],text=True)
        ptext=subprocess.check_output(['pdftotext','-layout',pfile,'-'],text=True)
        assert 'FABRICATION HOLD' in ptext and 'Confirm the pre-cut profile' in ptext
        chosen=laser['features'][1]['diameterTolerance']
        chosen['pilotDiameter']=5.75
        p2=cad.commit(db,pid,dict(base=p1,component='pilot',definition=laser,message='Specify the pre-cut pilot'),'Check')
        pfile=drawing(db,pid,p2,'pilot')
        ptext=subprocess.check_output(['pdftotext','-layout',pfile,'-'],text=True)
        assert 'Pre-cut Ø5.75' in ptext and re.search(r'ream Ø6[–-]6.012',ptext)
        subprocess.run(['pdfdetach','-savefile','pilot-laser-cut.dxf','-o',out,pfile],check=True)
        bores=list(ezdxf.readfile(out).modelspace().query('CIRCLE'))
        assert len(bores)==1 and abs(bores[0].dxf.radius*2-5.75)<1e-6
        from bom_tasks import get
        assert 'cad-pilot-pilot' in {x['key'] for x in get(db,pid,p1,'mine')['items']}
        assert 'cad-pilot-pilot' not in {x['key'] for x in get(db,pid,p2,'mine')['items']}
        printed=dict(notch,name='Powder-bed coupon',manufacturing=dict(material='PA12',process='Selective laser sintering',finish='Natural',tolerance='±0.2 mm'))
        from manufacturers import route
        assert route(printed['manufacturing']['process'])=='' and route('Laser cutting')=='laser'
        p3=cad.commit(db,pid,dict(base=p2,component='printed',definition=printed,message='Print a notched coupon'),'Check')
        paper=drawing(db,pid,p3,'printed')
        ptext=subprocess.check_output(['pdftotext','-layout',paper,'-'],text=True)
        assert all(term in ptext for term in ('REFERENCE OUTLINE','finished 3D model for slicing','Nominal profile extrusion 4 mm','printed.step'))
        assert all(term not in ptext for term in ('STOCK OUTLINE','machining views','DXF for the cut path','printed-laser-cut'))
        from shop_note_review import stale_notes
        def status(rev):
            _,snapshot=cad.rev(db,pid,rev)
            return stale_notes(db,pid,rev,snapshot['parts']).get('note_plate',[])
        def save(base,**payload):
            return cad.commit(db,pid,dict(base=base,component='note_plate',message='Verify shop notes',**payload),'Check')
        notes=['Deburr the faces.','Bore centre (12,8) from drawing origin.','Allow 3 mm installation clearance.']
        spec=dict(material='Aluminium',process='CNC milling',tolerance='±0.1 mm',finish='Deburr',notes=notes)
        definition=dict(name='Note plate',tip=2,manufacturing=spec,features=[
            dict(id='base',type='block',args=dict(width=40,depth=25,height=4)),
            dict(id='bore',type='hole',args=dict(x=12,y=8,diameter=5))])
        start=save(p3,definition=definition)
        placed=save(start,definition=dict(placement=dict(origin=[30,5,0],rotation=[0,0,45])))
        assert status(placed)==[]
        moved=save(placed,edit=dict(kind='parameter',feature='bore',field='x',value=15))
        assert status(moved)==[2,3]
        proof=subprocess.check_output(['pdftotext','-layout',drawing(db,pid,moved,'note_plate'),'-'],text=True)
        assert 'FABRICATION HOLD' in proof and 'Deburr the faces.' in proof and 'Bore centre (12,8)' not in proof
        assert 'cad-drawing-notes-note_plate' in {x['key'] for x in get(db,pid,moved,'mine')['items']}
        updated=dict(spec,notes=[notes[0],'Bore centre (15,8) from drawing origin.',notes[2],'Keep the label visible.'])
        edited=save(moved,edit=dict(kind='specification',manufacturing=updated))
        assert status(edited)==[3]
        checked=save(edited,edit=dict(kind='reviewShopNotes',checks=[dict(number=3,evidence='Measured the unchanged 3 mm installation gap in this setup.')]))
        assert not status(checked)
        oldshape=cad.commit(db,pid,dict(base=checked,restore=start,message='Return to the first documented dimensions'),'Check')
        assert not status(oldshape) and status(moved)==[2,3]
    print('Revision-specific views, hole dimensions, material and two extracted STEP solids verified.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as tmp:
        os.environ['BOARD_WORK_DATA']=tmp;run(tmp)
