"""Adapter from the board's production CAD and verified assembly to project CAD history."""
import hashlib
import json
from pathlib import Path
import tempfile
import zipfile
import sys

ROOT=Path(__file__).resolve().parents[1]
CACHE=ROOT/'cad/cache'
def outlines(plates,library,design):
    import numpy as np
    result={}
    for p in plates:
        g=p.flat()
        rings=[[list(x) for x in list(r.coords)[:-1]] for r in [g.exterior,*g.interiors]]
        features=[dict(id='outline',type='profile',args=dict(height=p.t,rings=rings))]
        for i,(u,v,d,kind) in enumerate(p.holes,1):
            features.append(dict(id=f'hole-{i}',type='hole',label=kind,args=dict(x=u,y=v,diameter=d)))
        for i,(x,y,m,top,*override) in enumerate(p.csks,1):
            dk,depth=library.ISO10642[m][:2]
            # cad8_base.csk starts the 90-degree tool 0.5 mm outside the face.
            diameter=float(override[0] if override else dk+1.3)-1.
            features.append(dict(id=f'countersink-{i}',type='countersink',args=dict(x=x,y=y,diameter=diameter,depth=depth,top=bool(top))))
        frame=np.eye(4);frame[:3,:3]=np.column_stack([p.eu,p.ev,p.ew]);frame[:3,3]=p.o
        result[p.id]=dict(frame=frame.tolist(),features=features,tip=len(features))
    CACHE.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=CACHE,mode='w',delete=False) as out:
        json.dump({'design':design,'parts':result},out,allow_nan=False)
    Path(out.name).replace(CACHE/'plate-features.json')


def prepare(design,parts,meshes,assembly,blob):
    import numpy as np
    from subprocess import run
    file=CACHE/'plate-features.json'
    if not file.exists() or json.loads(file.read_text())['design']!=design:
        run([sys.executable,__file__,'outlines'],check=True)
    natives=json.loads(file.read_text())['parts']
    source={p['id']:p for p in parts};moves={k:[] for k in source};mates={k:{} for k in source}
    holes=json.loads((ROOT/'out/holes8.json').read_text())
    for variant,chapters in assembly['story']['variants'].items():
        def key(raw):
            if variant.startswith('public-') and raw+'@public' in source:return raw+'@public'
            alt=raw+'@plain'
            return alt if variant.endswith('-plain') and alt in source else raw
        for row in holes:
            bolt,part=key(row['fid']),key(row['part'])
            if bolt in mates and part in mates:
                mates[bolt][part]=row['role'];mates[part][bolt]=row['role']
        for ch,section in enumerate(chapters,1):
            for n,op in enumerate(section['ops'],1):
                hardware={t['id']:t for t in op.get('toolChecks',[])}
                for part in dict.fromkeys([*op['ids'],*hardware]):
                    item=dict(variant=variant,section=ch,step=n,station=op['station'],mode=op['mode'],targets=op['context'])
                    if op.get('offset'):
                        item['fromOffset']=op['offset'];item['path']=op.get('waypoints') or [op['offset'],[0,0,0]]
                    if part in hardware:item['toolAccess']=hardware[part]
                    if op.get('carrier'):item['carrier']=op['carrier']
                    for ring in op.get('prepare',[]):
                        if ring['id']==part:item['preloadFromTip']=ring['fromTip']
                    if op.get('obstruction') or op.get('accessHold'):item['hold']=op.get('holdCue') or op.get('accessHold') or op['obstruction']
                    if part in moves:moves[part].append(item)          # (a wiring chapter's tubes and boxes are no components)
    doc={'parts':{},'release':design,'working':False}
    for key,p in source.items():
        native=natives.get(key)
        fit='Open fit check' if any(m.get('hold') for m in moves[key]) else 'Published'
        mate=dict(mates[key])
        for neighbor in p.get('allow',[]):
            alt=neighbor+'@plain'
            other=alt if key.endswith('@plain') and alt in source else neighbor
            if other in source and other!=key:mate.setdefault(other,'CAD contact allowance')
        c=dict(id=key,name=p['name'],policy='parametric' if native else ('source model' if p['src']=='MAKE' else 'fixed'),fit=fit,
               material=p.get('mat'),source=p.get('file') or p.get('bom'),body=p.get('body'),
               mates=[dict(part=k,role=v) for k,v in sorted(mate.items())],moves=moves[key],features=[],tip=0)
        if native:c.update(native)
        doc['parts'][key]=c
    ser=lambda d:json.dumps(d,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
    manifest=ser(doc);sig=hashlib.sha256(manifest+blob).hexdigest()
    dest=CACHE/'board-history.zip'
    if dest.exists():
        with zipfile.ZipFile(dest) as z:
            if z.read('signature').decode()==sig:return sig
    with tempfile.NamedTemporaryFile(dir=CACHE,suffix='.zip',delete=False) as handle: tmp=Path(handle.name)
    try:
        with zipfile.ZipFile(tmp,'w',zipfile.ZIP_DEFLATED,compresslevel=3) as z:
            z.writestr('signature',sig);z.writestr('project.json',manifest)
            for key,(v,f,_) in meshes.items():
                z.writestr('mesh/'+key,ser(dict(v=np.round(v,3).tolist(),f=f.tolist(),volume=source[key].get('vol_mm3'))))
        tmp.replace(dest)
    finally:tmp.unlink(missing_ok=True)
    return sig

if __name__=='__main__':
    sys.path[:0]=[str(ROOT/'model'),str(ROOT/'study')]
    import cad8,cad8_base,cadlib
    from design_hash import design_hash
    cad8.build()
    outlines(cad8_base.PLATES,cadlib,design_hash())
