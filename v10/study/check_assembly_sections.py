"""Verify the illustrated sequence. Add --pdf to inspect the exported images with Poppler."""
import json,re,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'page'))
from assembly_story import unpack_scene


def check_pdf_packets(path, story, sections, meshes, open_meshes):
    """(9 Dec layout) each loaded washer stack prints its own half-row bench picture: the screw and its washers only, the
    first washer at the free tip; the PDF's raster must be exactly that picture"""
    import subprocess
    import tempfile
    import numpy as np
    from PIL import Image
    from assembly_pdf import CELL, illustration, loaded_packet, washer_views

    text = subprocess.check_output(['pdftotext','-layout',str(path),'-']).decode().split('\f')
    labels = {label: n for n,page in enumerate(text,1) for label in re.findall(r'(\d+\.\d+a)\s',page)}
    checked = 0
    with tempfile.TemporaryDirectory() as tmp:
        for ch,section in enumerate(sections,1):
            for step,op in enumerate(section['ops'],1):
                if not (op.get('prepare') and op.get('offset') and not (op.get('obstruction') or op.get('accessHold'))):
                    continue
                number = labels[f'{ch}.{step}a']
                prefix = Path(tmp)/str(number)
                if not list(Path(tmp).glob(prefix.name+'-*.png')):
                    subprocess.run(['pdfimages','-f',str(number),'-l',str(number),'-png',str(path),str(prefix)],check=True)
                geometry = open_meshes if op.get('pose')=='hingeOpen' else meshes
                bench,tip,_ = washer_views(op,geometry)
                expected = np.asarray(illustration(geometry,bench,loaded_packet(op),tip,True,CELL,framing='crop'))
                tiles = sorted(Path(tmp).glob(prefix.name+'-*.png'))
                assert any(np.array_equal(np.asarray(Image.open(t).convert('RGB'))[::-1],expected) or
                           np.array_equal(np.asarray(Image.open(t).convert('RGB')),expected) for t in tiles), (path,number,op['pick'])
                checked+=1
    return checked


def check_rotated_pocket():
    import cadquery as cq
    import numpy as np
    from assembly_clearance import Clearance
    from assembly_ops import Guide

    # A rotated sheet with a square pocket has two legal entry directions.
    angle = 31.
    normal = np.array([np.sin(np.radians(angle)), 0., np.cos(np.radians(angle))])
    solids = {
        'receiver': cq.Workplane('XY').box(40, 30, 2).cut(cq.Workplane('XY').box(9, 9, 4)),
        'nut': cq.Workplane('XY').box(6, 6, 2),
        'lid': cq.Workplane('XY').box(20, 20, 2).translate((0, 0, 8)),
        'base': cq.Workplane('XY').box(20, 20, 2).translate((0, 0, -8)),
    }
    meshes = {}
    parts = []
    for key, solid in solids.items():
        vertices, triangles = solid.rotate((0, 0, 0), (0, 1, 0), angle).val().tessellate(.05)
        meshes[key] = (np.array([v.toTuple() for v in vertices]), np.array(triangles), None)
        parts.append(dict(id=key, mesh=True, proc='LASER' if key=='receiver' else '',
                          allow=['receiver'] if key=='nut' else [], m=[1,0,0,0,0,0,1,0,0,1,0,0]))
    check = Clearance(meshes, parts, [])
    guide = Guide(parts, {}, check)
    preferred = np.array([0., 1., 0.])
    guide.where = {'receiver': 'board', 'lid': 'board', 'base': 'other bench'}
    choice = guide.pocket_entry('nut', preferred, 18)
    assert np.dot(choice, -normal) > .999
    assert not check.path(['nut'], {'receiver', 'lid'}, choice*18)
    guide.where['base'] = 'board'
    assert np.array_equal(guide.pocket_entry('nut', preferred, 18), preferred)
    assert check.path(['nut'], set(guide.where), preferred*18)


def main():
    check_rotated_pocket()
    html=(ROOT/'FOLDING_BOARD_V9_FINAL.html').read_text()
    m=re.search(r'window\.BOARD\s*=\s*(?=\{)',html)
    doc=json.JSONDecoder().raw_decode(html[m.end():])[0];plan=doc['assembly'];story=plan['story']
    if '--pdf' in sys.argv:
        import base64,gzip
        from assembly_pdf import load_meshes
        from assembly_pose import posed_meshes
        sys.path.insert(0,str(ROOT/'model'))
        blob=re.search(r'<script id="meshdata" type="application/octet-stream">([^<]+)',html)[1]
        meshes=load_meshes(doc['parts'],gzip.decompress(base64.b64decode(blob)))
        posed=posed_meshes(meshes,[dict(id=k,body=v) for k,v in plan['hingeBodies'].items()])
    for key,sections in story['variants'].items():
        raw=plan['variants'][key];placed={}
        for number,(section,chapter) in enumerate(zip(sections,raw)):
            assert len(unpack_scene(story,section['overview']))>1
            claimed=set();later={}
            for step in section['ops']:
                if 'mirrorSource' not in step:placed.update(later);later={}          # (9 Dec) a mirrored side is built after the first side's steps
                if not step['source']:placed.update(dict.fromkeys(step['ids'],step['station']))          # (10 Dec) a chapter's own step (the wiring chapter) places its parts
                for index in step['source']:
                    assert index not in claimed,(key,number,index)
                    claimed.add(index)
                    op=chapter['ops'][index]
                    (later if index in step.get('mirrorSource',[]) else placed).update(dict.fromkeys(op['ids'],op['station']))
                visible=set(unpack_scene(story,step))
                assert len(visible)>1 and set(step['ids'])<=visible and visible<=placed.keys(),(key,number,step['pick'])
                assert {k for k,s in placed.items() if s==step['station']}<=visible
                if step.get('repeated') and step.get('offset'):          # (one arrow a screw, a nut, a part: not one a washer)
                    assert len(step['arrows'])==len(step.get('leads') or step['ids'])>1 and not step.get('obstruction'),(key,number,step['pick'])
                if step.get('obstruction'):
                    assert not step.get('offset') and step['obstruction'] in visible
                assert step['thumbnail'] in story['thumbnails']
            placed.update(later)
            assert claimed=={i for i,o in enumerate(chapter['ops']) if not o.get('inspectIds')},(key,number)
        motor=next(o for s in sections for o in s['ops'] if 'shcs_M4x16_1' in o['ids'])          # (10 Dec: the motor's screws are M4 x 16 since the order review)
        assert len([i for i in motor['ids'] if i.startswith('shcs_M4x16_')])==len(motor['arrows'])==4 and {'motor','mplate'}<=set(motor['context'])          # (10 Dec: each screw now carries its two washers in the card)
        assert not motor.get('torqueNm')
        # (10 Dec) four screws, two washers each. (integration, 11 Dec; fasteners reviewer: '8 × M4 washer' lumped a hardened ISO 7089 and a large DIN 9021 under one
        #   name) the guide lane's loaded() names each kind in the order they slide on: the card must name both
        assert motor['pick'].endswith(' + M4 washer + M4 large washer'),(key,motor['pick'])
        assert motor['station']=='motor unit' and not ({'drv','bguard','rail_rl'} & set(unpack_scene(story,motor)))
        steps=[op for section in sections for op in section['ops']]
        for packet in (op for op in steps if op.get('prepare') and op.get('offset')):
            rings=[r['id'] for r in packet['prepare']];head=packet.get('firstIds') or packet['ids']          # (a merged step loads its first screw)
            assert head[1:1+len(rings)]==rings and (packet.get('firstIds') or len(head)==1+len(rings)),(packet['pick'],head,rings)
            assert packet['carrier']==head[0] and len(packet['prepArrows'])==len(packet['prepare'])
        cross=next(op for op in steps if op.get('carrier')=='hbolt_M12x220_1')
        assert not cross.get('torqueNm') and 'washerKeys' not in story and cross['caption']
        fixture=next(o for o in steps if o.get('fixture'));assert fixture['fixturePage']>5
        assert len(fixture['fixture']['sockets'])==4 and len(fixture['fixture']['posts'])==3
        assert all(not row['blockedBy'] or op.get('accessHold') for op in steps for row in op.get('toolChecks',[]))
        assert not any(o.get('obstruction') or o.get('accessHold') for sec in sections[:7] for o in sec['ops']),key
        driver=next(o for o in steps if o.get('action')=='Tighten the four motor screws on the bench')
        assert len(driver['toolChecks'])==4 and 'bguard' not in unpack_scene(story,driver)
        dock=next(o for o in steps if {'motor','mplate','mpulley'}<=set(o['ids']) and o['station']=='drive carrier')
        assert {'drv','bguard'}<={k.split('@')[0] for k in unpack_scene(story,dock)} and steps.index(driver)<steps.index(dock)
        # (10 Dec, assembly-guide:F13 a, b) a merged step's name: no screw name cut down to '× 25 ...' ('2 × M5 × 25 ... + × 25 button-head screw' was
        # printed for four screws), and parts of two names are not 'n × the first name' ('2 × Grip tape, front deck' for the front and the rear deck's)
        cut=[o['pick'] for o in steps if re.search(r'(?:^|\+ )× ',o['pick'])]
        assert not cut,(key,cut)
        assert not any(re.match(r'\d+ × Grip tape, front deck$',o['pick']) for o in steps),key
        # (10 Dec, assembly-guide:F1, F7) every step that needs thread locker says so where it prints its torque
        assert sum(bool(o.get('locker')) for o in steps)>=8,(key,sum(bool(o.get('locker')) for o in steps))
        # (10 Dec, assembly-guide:F5, F4, F9) the steering pin's bolt is tightened at its own step, the pin held in a soft-jawed vise; the hinge pin's
        # two end screws are tightened and thread-locked; the belt has a tension target
        # (integration, 11 Dec; assembly-guide F5 and fasteners: the vise set-up was given two ways) the guide lane kept the one hand8 checks: the disc held in the vise
        #   by its edge, the pin hanging down ('Clamp the pin in a soft-jawed vise' is gone)
        vise=[o for o in steps if 'in the vise' in (o.get('action') or '')]
        assert len(vise)==1 and vise[0].get('torqueNm') and vise[0].get('locker') and 'disc' in vise[0]['action'] and 'pin hanging down' in vise[0]['action'],(key,[o.get('action') for o in vise])
        ends=[o for o in steps if 'pin-end screws' in (o.get('action') or '')]
        assert len(ends)==1 and ends[0].get('torqueNm') and ends[0].get('locker') and 'Ø20' in ends[0]['text'],(key,ends)
        assert any(re.search(r'rings at \d+-\d+ Hz',o.get('text','')) for o in steps),key
        if key.startswith('mine'):
            # (10 Dec, electrical:F2) the personal kit's wiring chapter is an electrical sequence: first the pack is kept out, then every other wire, then
            # the pack's own leads, a meter check, and the pack placed last with the XT90-S plugged in; (electrical:F3) then the first power-up
            titles=[s['title'] for s in sections];wiring=sections[titles.index('Wiring')]['ops']
            pack=lambda o:any(e['part']=='battery' for e in o['wiring'].get('ends',[]))          # (the pack's own leads: drawn without the pack, it goes in last)
            live=[i for i,o in enumerate(wiring) if o['mode']=='wire' and pack(o)]
            other=[i for i,o in enumerate(wiring) if o['mode']=='wire' and not pack(o)]
            assert not any('battery' in o['ids'] for o in wiring[:-1]),(key,'the pack is drawn in its bay before it goes in')
            # (10 Dec, the box follows the personal kit's electronics) the pack's charge leads end in the XT30's female half (W15), which flies at the pan like the XT90-S: the pack comes out
            #   without a soldering iron, so the old hold on W15 ('never with the pack in its bay', electrical:F6) is gone, and no wire step of the pack's carries one
            assert not any(o.get('holdCue','').startswith('Never with the pack in its bay') for o in wiring if o['mode']=='wire'),(key,'the W15 hold is back')
            assert any(o['mode']=='wire' and pack(o) and any(e['part'] in ('xt30','xt30_f','wiring:mine:xt30') for e in o['wiring'].get('ends',[])) for o in wiring),(key,'the pack\'s charge leads do not end in the XT30')
            assert live and other and max(other)<min(live),(key,[o['pick'] for o in wiring])
            assert wiring[0]['mode']=='check' and wiring[-2]['mode']=='check' and wiring[-1]['ids']==['battery'],(key,[o['pick'] for o in wiring])
            assert titles[titles.index('Wiring')+1]=='Power up and set up the controller',titles
        print(key,len(sections),'sections',sum(len(s['ops']) for s in sections),'illustrated actions')
        if '--pdf' in sys.argv:
            count=check_pdf_packets(ROOT/'ORDER'/doc['review'].get('orderPrefix','')/'Assembly'/plan['pdf'][key],story,sections,meshes,posed)
            print(key,count,'printed fastener preparations matched both 3D views')
if __name__=='__main__':main()
