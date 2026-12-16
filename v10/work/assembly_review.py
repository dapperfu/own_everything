"""Attach a compiled assembly and its mesh to a revision's BOM task, for read-only replay."""
import base64
import copy
import gzip
import hashlib
from html import escape
import json
from pathlib import Path
import re
import struct
import sys
from urllib.parse import quote, urlencode

import projects as P

ROOT=Path(__file__).resolve().parents[1]
HEX=re.compile(r'[a-f0-9]{64}')
IDENTITY=struct.pack('<12f',1,0,0,0,1,0,0,0,1,0,0,0)


def snapshot(parts,mesh,plan):
    """Use the exact exported meshes and compiled stations. Assembly pose transforms live in the plan."""
    design=plan.get('design')
    if not design or not mesh or not parts.get('parts') or not plan.get('variants'):
        raise ValueError('A reviewed design, complete assembly plan and mesh are required.')
    plan=copy.deepcopy(plan)
    variants=plan['variants']
    if set(variants)!=set(plan.get('story',{}).get('variants',{})):
        raise ValueError('Illustrations and assembly variants must match.')
    ids={p['id'] for p in parts['parts']}
    if any(key not in ids for chapters in variants.values() for chapter in chapters for op in chapter['ops'] for key in op['ids']):
        raise ValueError('An assembly operation refers to a part missing from this mesh.')
    # Details can contain compiler-generated formatting. Standalone replay treats them as text.
    for chapters in list(variants.values())+list(plan['story']['variants'].values()):
        for chapter in chapters:
            chapter['detail']=[escape(re.sub(r'<[^>]+>',' ',str(note))) for note in chapter.get('detail',[])]
    plan={**plan,'cleared':False}
    bodies=sorted({p['body'] for p in parts['parts']})
    frame=base64.b64encode(IDENTITY*len(bodies)).decode('ascii')
    kin=dict(XH=0,Y0=0,W=100,bodies=bodies,seq=frame,steer=frame,steerFrom=0,steerStep=1,steps=[],mech=[],fold=[0],tilt=[0],LEAN={'tilt':0})
    data=dict(parts=parts,kin=kin,assembly=plan,
              review=dict(confirm='',design=design,status=dict(ok=False,open=[],plain=True,text='Engineering review'),
                          loads={},evidence={},runs={},maps=[],lines=[],plines=[],made={},pi={},how={}))
    packed=base64.b64encode(gzip.compress(mesh,compresslevel=5,mtime=0)).decode('ascii')
    return gzip.compress(json.dumps(dict(data=data,mesh=packed),separators=(',',':'),allow_nan=False).encode(),mtime=0)


def attach(db,pid,revision,kit,task,title,content,pdfs):
    from bom_tasks import get
    if type(revision) is not int or revision<0 or kit not in ('mine','public'):
        raise ValueError('Choose a project revision and kit.')
    if len(content)>48*1024**2:raise ValueError('Assembly reviews must be under 48 MiB.')
    title=P.clean(title,100,'an assembly review title')
    view=get(db,pid,revision,kit,check_assembly=task.startswith('cad-assembly-'))
    if view['revision']!=revision or not any(a['key']==task for a in view['items']):
        raise LookupError('The selected review task does not belong to this revision and kit.')
    payload=json.loads(gzip.decompress(content))
    variants=payload['data']['assembly']['variants']
    if set(variants)!=set(pdfs):raise ValueError('Attach the matching PDF for every reviewed configuration.')
    for key,digest in pdfs.items():
        owner=kit if key=='project' else key.partition('-')[0]
        if owner not in ('public','mine') or not HEX.fullmatch(digest) or not db.execute(
            'SELECT 1 FROM bom_document WHERE project=? AND revision=? AND kit=? AND task=? AND digest=?',
            (pid,revision,owner,task,digest)).fetchone():
            raise ValueError('The matching assembly PDF is missing for '+key)
    payload['pdfs']=pdfs
    content=gzip.compress(json.dumps(payload,separators=(',',':'),allow_nan=False).encode(),mtime=0)
    digest=hashlib.sha256(content).hexdigest()
    db.execute('INSERT OR IGNORE INTO assembly_review_data VALUES (?,?)',(digest,content))
    db.execute('INSERT INTO bom_assembly_review VALUES (?,?,?,?,?,?) ON CONFLICT(project,revision,kit,task) DO UPDATE SET digest=excluded.digest,title=excluded.title',
               (pid,revision,kit,task,digest,title))
    return digest


def render(db,pid,revision,kit,task,digest):
    if not HEX.fullmatch(digest):raise ValueError('Invalid assembly review.')
    row=db.execute('SELECT f.content FROM assembly_review_data f JOIN bom_assembly_review v ON v.digest=f.digest WHERE v.project=? AND v.revision=? AND v.kit=? AND v.task=? AND v.digest=?',
                   (pid,revision,kit,task,digest)).fetchone()
    if not row:raise LookupError('Assembly review not found for this project, revision and kit.')
    record=json.loads(gzip.decompress(row[0]));data=record['data']
    a=data['assembly'];base=f'/p/{pid}/';pdfs={}
    for key,sha in record['pdfs'].items():
        owner=kit if key=='project' else key.partition('-')[0]
        pdfs[key]=base+'manufacturing/review.pdf?'+urlencode(dict(rev=revision,kit=owner,id=sha))
    title=a.get('title') or 'Assembly review'
    a['reviewSnapshot']=dict(title=title+' · '+a['design'][:8],downloads=pdfs,
        back=base+'bom?'+urlencode(dict(rev=revision,kit=kit))+'#'+quote(task,safe=''))
    if str(ROOT/'page') not in sys.path:
        sys.path.insert(0,str(ROOT/'page'))
    from review_page import review_page
    source=(ROOT/'FOLDING_BOARD_V9_FINAL.html').read_text().partition('</style>')[0]
    fonts=''.join(re.findall(r'@font-face\s*\{[^}]*\}',source))
    return review_page(escape(title),data,record['mesh'],'',fonts,assembly_only=True).encode()

def main():
    """Publish the complete engineering review from a local CAD export as one database transaction."""
    import argparse
    from bom_tasks import attach_pdf
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('project')
    parser.add_argument('revision',type=int)
    parser.add_argument('task')
    parser.add_argument('parts',type=Path,help='Exported parts/mesh index JSON')
    parser.add_argument('mesh',type=Path,help='Indexed mesh binary')
    parser.add_argument('plan',type=Path,help='Compiled assembly JSON including its illustrated story')
    parser.add_argument('--pdf',action='append',required=True,metavar='VARIANT=PATH')
    parser.add_argument('--kit',choices=('mine','public'),default='mine',help='Kit for a single-configuration project')
    parser.add_argument('--title',default='Open 3D assembly')
    args=parser.parse_args()
    plan=json.loads(args.plan.read_bytes())
    files={}
    for item in args.pdf:
        variant,sep,filename=item.partition('=')
        if not sep or variant in files or variant not in plan['variants']:parser.error('Each PDF must name one reviewed variant.')
        files[variant]=Path(filename)
    if set(files)!=set(plan['variants']):parser.error('Supply one PDF for each configuration.')
    content=snapshot(json.loads(args.parts.read_bytes()),args.mesh.read_bytes(),plan)
    P.initialize()
    with P.database() as db:
        kits={k:(args.kit if k=='project' else k.partition('-')[0]) for k in files}
        pdfs={k:attach_pdf(db,args.project,args.revision,kits[k],args.task,file,
                     plan.get('labels',{}).get(k,k)+' · Assembly PDF')['sha256'] for k,file in files.items()}
        for kit in sorted(set(kits.values())):
            print(kit,attach(db,args.project,args.revision,kit,args.task,args.title,content,pdfs))


if __name__=='__main__':
    main()
