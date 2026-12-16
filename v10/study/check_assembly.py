"""Check published assembly order, physical fits, and axle, rail and hinge motion."""
import json
import re
import sys
import numpy as np
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT / 'page'))
from assembly_clearance import Clearance
from assembly_pdf import load_meshes, washer_views
from assembly_story import make_story, unpack_scene


def check_washer_preparation(plan, meshes, rows, clearance):
    story = plan['story']
    for sections in story['variants'].values():
        for section in sections:
            for op in section['ops']:
                if not op.get('prepare') or not op.get('offset') or op.get('accessHold') or op.get('obstruction'):
                    continue
                station = set(unpack_scene(story,op)) - set(op['ids'])
                parked = np.array((op.get('waypoints') or [op['offset']])[0])
                checker = clearance.hinge_open() if op.get('pose')=='hingeOpen' else clearance
                hits = [checker.path([ring['id']],station,parked+ring['fromTip'],end=parked) for ring in op['prepare']]
                assert op.get('prepOffStation') == next((hit for hit in hits if hit),None), (op['ids'],hits)

    # Put a fixed stop halfway along a real washer loading stroke, then move it clear.
    op = next(o for c in story['variants']['mine-frame'] for o in c['ops'] if o.get('prepare') and o.get('offset'))
    ring = op['prepare'][0]
    vertices, faces, colour = meshes[ring['id']]
    ids = op['ids']
    packet = dict(op,context=['stop'],station='bench')
    for field in ('prepOffStation','benchPrep'):
        packet.pop(field,None)
    fixture = dict(variants={'test':[dict(title='Fit the fastener',ops=[
        dict(mode='place',ids=['stop'],context=[],text='Set down the stop.',station='bench'), packet
    ])]})
    parked = np.array((op.get('waypoints') or [op['offset']])[0])
    position = parked + np.array(ring['fromTip'])*.5
    for shift, expected in ((0, 'stop'), (1000, None)):
        shapes = {k:meshes[k] for k in ids}
        shapes['stop'] = (vertices+position+shift,faces,colour)
        story = make_story(fixture,[rows[k] for k in ids]+[dict(id='stop')],shapes)
        assert story['variants']['test'][0]['ops'][0].get('prepOffStation') == expected


def main():
    html=(ROOT/'FOLDING_BOARD_V9_FINAL.html').read_text()
    match=re.search(r'window\.BOARD\s*=\s*(?=\{)',html)
    data=json.JSONDecoder().raw_decode(html[match.end():])[0]
    plan=data['assembly']
    export=json.loads((ROOT/'out/parts.json').read_text())
    meshes=load_meshes(export,(ROOT/'out/viewer_meshes.bin').read_bytes())
    clearance=Clearance(meshes,export['parts'],json.loads((ROOT/'out/holes8.json').read_text()))
    # Inspect the rendered screw geometry independently of the CAD constructor.
    rows = {p['id']:p for p in export['parts']}
    for axle,length,journal in [('axf',100,66),('axr',130,95)]:
        row=rows[axle]
        transform=np.asarray(row['m']).reshape(3,4)
        local=(meshes[axle][0]-transform[:,3])@transform[:,:3]
        radial=np.linalg.norm(local[:,:2],axis=1)
        assert abs(2*radial.max()-20)<.08, axle
        assert abs(local[:,2].min()+length)<.05, axle
        shoulder=local[np.abs(radial-5)<.04,2]
        assert abs(shoulder.min()+journal+5)<.06 and abs(shoulder.max()+5)<.06, axle
    sys.path.insert(0,str(ROOT/'model'))
    check_washer_preparation(plan,meshes,rows,clearance)
    import cad8
    import kin8
    import cad8_mid as mid
    from assembly_sweep import clear_path
    shapes={p.id:p.shape for p in cad8.build()}
    kin8.set_lock(mid.LOCK_A, mid.LK['rel'], mid.LOCK_TWIST)
    assert set(plan['hingeJoints'])=={'grip','hookl','hookr'}
    for amount in (0, .5, 1):
        cad_pose=kin8.poses({'hlock':amount})
        for body,joint in plan['hingeJoints'].items():
            transform=kin8.rot_axis(joint['centre'], [0,0,1], amount*joint['angle'])
            assert np.allclose(transform,cad_pose[body],atol=1e-8), (body,amount)
    # A true-path control and a known impossible insertion on unchanged rail stock.
    cache={}
    for distance,expected in [(32,True),(-32,False)]:
        assert clear_path(shapes['hnut_M12_3'],shapes['rail_rr'],[0,0,distance],cache,'nut','rail')==expected
    # Compare independently measured seated pairs with the guide, regardless of which part goes in first.
    deck_contacts={}
    # (9 Dec) the deck brackets' side screws and their washers and nuts found by the parts they join, never by id (the V9
    # release renamed them: M5 to flanged M4)
    from assembly_ops import Guide
    guide=Guide(export['parts'],dict(kit='mine',rear='frame'),None)
    clips=sorted({p['id'] for p in export['parts'] if re.fullmatch(r'clip_\d+',p['id'])})
    assert len(clips)==10, clips
    for clip in clips:
        for side in guide.fasteners(clip,'rail_*'):
            stack=guide.stack(side)
            # (a nut's overlap with its own screw is the thread's engagement, not a clash: check_guide_fasteners covers it)
            for other in stack['head']+stack['far']:
                volume=shapes[side].intersect(shapes[other]).Volume()
                if volume>=.001:
                    deck_contacts[frozenset((side,other))]=volume
    corner=shapes['clip_1']
    assert corner.isValid() and abs(corner.Volume()-1835.17036)<.01
    for key,chapters in plan['variants'].items():
        kit,rear=key.split('-')
        active={p['id'] for p in export['parts'] if p['id'] in meshes and
                p.get('kit',kit)==kit and p.get('rear',rear)==rear}
        placed={}
        for chapter in chapters:
            for k in chapter.get('placed',()):          # (10 Dec) a chapter that fits parts with no step of their own (a wiring chapter: its solve's wires, plugs and splices) declares them
                placed[k]='board'
            for op in chapter['ops']:
                assert set(op['context']) <= placed.keys(), (key,op)
                if op.get('obstruction'):
                    assert op['mode']=='seated' and op.get('obstructionName'), (key,op)
                    evidence = op['fitEvidence']
                    assert evidence and op['obstruction'] in op['context'] and op['fitMessage'], (key,op)
                    assert (op['fitPart'],op['obstruction'])==(evidence[0]['moving'],evidence[0]['obstacle']), (key,op)
                    assert [e['volume'] for e in evidence]==sorted([e['volume'] for e in evidence],reverse=True)
                    for e in evidence:
                        assert e['moving'] in op['ids'] and e['obstacle'] in placed, (key,e)
                        assert np.isfinite(e['volume']) and e['volume']>=0
                        if e['volume']>=.001:
                            assert len(e['centre'])==3 and np.isfinite(e['centre']).all(), (key,e)
                    assert not op.get('offset') and not op.get('waypoints'), (key,op)
                if op.get('offset'):
                    assert op['ids'] and op['frame'] and all(len(point)==3 for point in op.get('waypoints',[]))
                if op.get('turn'):
                    assert op.get('offset') and op['turn']['pitch']>0 and op['turn']['depth']>0
                for k in op['ids']: placed[k]=op['station']
        assert placed.keys()==active and set(placed.values())=={'board'},key
        ops=[o for c in chapters for o in c['ops']]
        # (10 Dec, final fix round; order review fasteners:F6) both axles' arrival check as their order lines give it: a full Ø10 shank to 66 mm below the
        # head's top face (the rear one asked for 95 mm of plain shank, more than a standard DIN 7991 M10 x 130 has)
        for axle,minimum,sign in [('axf',66,-1),('axr',66,1)]:
            op=next(o for o in ops if o['ids'] and o['ids'][0].split('@')[0]==axle)
            assert op['offset'][2]*sign > 100 and not op.get('obstruction'), (key,axle)
            assert f'{minimum} mm' in op['text'] and '20 mm' in op['text'] and '95 mm' not in op['text'], (key,axle)
        found={frozenset((e['moving'],e['obstacle'])):e['volume'] for o in ops for e in o.get('fitEvidence',[])}
        for pair,volume in deck_contacts.items():
            assert pair in found and abs(found[pair]-volume)<.001, (key,pair,volume)
        assert not any('three 2 mm' in text for c in chapters for text in c['detail'])
        assert all(op.get('torqueNm',1)>0 for op in ops)
        assert plan['cleared']==(data['review']['status']['engineeringChecksPassed'] and not any(o.get('obstruction') or o.get('accessHold') for ch in plan['variants'].values() for c in ch for o in c['ops']))
        hinge=next(c for c in chapters if c['title']=='Join the halves and fit the lock struts')
        assert not any(o.get('obstruction') for o in hinge['ops']), key
        lower=next(o for o in hinge['ops'] if 'grip' in o['ids'] and 'strut_l' in o['ids'])
        assert lower.get('pose')=='hingeOpen' and lower['offset'][1]>0, key
        leaves={'leaf_l','leaf_r'}
        assert clearance.path(lower['ids'],leaves,lower['offset']) is not None, key
        assert clearance.hinge_open().path(lower['ids'],leaves,lower['offset']) is None, key
        assert hinge['ops'][-1].get('poseClose') and 'strut_l' in hinge['ops'][-1]['mechanismIds'], key
        assert all(o['mode']=='inspect' and o['inspectIds'] and not o['ids'] for o in chapters[0]['ops']), key
        # Printed preparation crops follow the actual CAD washers at a single drawing scale.
        card=next(o for c in plan['story']['variants'][key] for o in c['ops'] if o.get('carrier')=='hbolt_M12x220_1')
        bench,tip_frame,head_frame=washer_views(card,meshes)
        free,seated=[np.array(f).reshape(2,3) for f in (tip_frame,head_frame)]
        assert np.allclose(free[1]-free[0],seated[1]-seated[0]) and np.linalg.norm(free.mean(axis=0)-seated.mean(axis=0))>210
        for ring in card['prepare']:
            points=meshes[ring['id']][0]
            assert np.all(points>=seated[0]) and np.all(points<=seated[1])
            loose=points+ring['fromTip']
            assert np.all(loose>=free[0]) and np.all(loose<=free[1])
        assert bench['ringLabels']==[r['id'] for r in card['prepare']]
        frame=next(c for c in chapters if c['title']=='Build the rear frame')
        ops={op['ids'][0].split('@')[0]:(i,op) for i,op in enumerate(frame['ops']) if op['ids']}
        assert all('obstruction' not in op for op in frame['ops'])
        for n,nut,washer in [(1,'hnut_M12_3','washer_M12_4'),(2,'hnut_M12_4','washer_M12_8')]:
            bolt=ops[f'hbolt_M12x220_{n}']
            i,op=ops[nut]
            first=4*(n-1)+1
            assert bolt[0]<ops['dsp_1'][0]<ops['rail_rr'][0]<ops[washer][0]<i
            assert set(bolt[1]['ids'][1:])=={f'washer_M12_{j}' for j in range(first,first+3)}
            assert [r['id'] for r in bolt[1]['prepare']]==[f'washer_M12_{j}' for j in reversed(range(first,first+3))]
            assert bolt[1]['offset'][2]<-220
            assert {f'hbolt_M12x220_{n}' for n in (1,2)}<=set(ops['dsp_1'][1]['context'])
            assert op['offset'][2]>0 and op['turn']['pitch']==1.75
            rail=ops['rail_rr'][1]['ids'][0]
            assert clearance.path(op['ids'],{rail},[0,0,-32])==rail
            assert clearance.path(op['ids'],{rail},op['offset'],spin=True) is None
        assert (ROOT/'ORDER'/data['review'].get('orderPrefix','')/'Assembly'/plan['pdf'][key]).read_bytes().startswith(b'%PDF')
        print(key, sum(len(c['ops']) for c in chapters),'operations, rear rail regression passed')


if __name__=='__main__':
    main()
