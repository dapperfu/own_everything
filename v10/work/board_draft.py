"""Rebuild board assembly illustrations against the component solids saved in a working revision.

(12 Dec) A PDF built for the dashboard (board_pdf.py starts it in the background) reports its progress to the status file named in
BOARD_DRAFT_STATUS: queued (another PDF first), building (the pages drawn out of those expected), ready or failed."""
import base64
from contextlib import contextmanager
import fcntl
import gzip
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import zlib

import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'page'),str(ROOT/'model')]
from assembly_pdf import load_meshes,build_guides
from assembly_story import make_story
from review_page import review_page, SHELL_FILES
from viewer_mesh import mesh_record
import cad_history as cad
import projects as P
import board_pdf

DATA=re.compile(r'window\.BOARD\s*=\s*(?=\{)')
BINARY=re.compile(r'(<script id="meshdata" type="application/octet-stream">)([^<]+)(</script>)')
OPTIONS={'mine-frame','mine-plain','public-frame','public-plain'}


def affected_moves(plan,edited,old,new):
    """Reuse a published move only outside the edited geometry and its swept envelope."""
    def bounds(vertices):return np.array([vertices.min(axis=0),vertices.max(axis=0)])
    boxes={k:bounds(v[0]) for k,v in new.items()}
    modified={k:np.array([np.minimum(boxes[k][0],old[k][0].min(axis=0)),np.maximum(boxes[k][1],old[k][0].max(axis=0))]) for k in edited}
    for chapters in plan['variants'].values():
        stations={}
        for chapter in chapters:
            for op in chapter['ops']:
                if op.get('inspectIds'):continue
                moving=op['ids'];station=op['station']
                here={k for k in edited if stations.get(k)==station}
                near=edited.intersection(moving+op['context'])
                # A changed obstacle can affect tool reach or a preloaded washer outside the normal insertion stroke.
                if op.get('toolChecks') or op.get('prepare') or op.get('fixture'):near.update(here)
                if here and (op.get('pose') or op.get('poseClose') or op.get('turn') or op.get('mechanismIds')):
                    near.update(here)
                elif here and moving:
                    path=np.array(op.get('waypoints') or [op.get('offset') or op.get('entryOffset') or [0,0,0],[0,0,0]])
                    low=path.min(axis=0);high=path.max(axis=0)
                    for k in moving:
                        for changed in here:
                            v=modified[changed]
                            if np.all(boxes[k][1]+high>=v[0]-.1) and np.all(boxes[k][0]+low<=v[1]+.1):near.add(changed)
                foundation=(len(moving)==1 and op['mode']=='place' and moving[0] not in stations and station not in stations.values())
                if near and not foundation:
                    names=', '.join(sorted(near))
                    reference=next(iter(sorted(near)))
                    if reference not in moving and reference not in op['context']:op['context'].append(reference)
                    for field in ('offset','waypoints','poseClose','turn','entryOffset','fitEvidence','fitPairs','torqueNm','prepare','toolChecks','fixture','fixturePage','accessHold'):
                        op.pop(field,None)
                    op.update(mode='seated',obstruction=reference,obstructionName=reference,fitMessage='Recheck the fit after the CAD change to '+names+'.',
                              fitNote='Confirm the seated position and insertion path for this working revision.')
                stations.update(dict.fromkeys(moving,station))


def derive(db,revision,variant=None):
    _,doc=cad.rev(db,P.BOARD,revision);sig=doc['signature'];source=P.ROOT/'guides/releases'/sig
    if not (source/'page.html').is_file():
        # (10 Dec) say why: the release archive is the published page of this exact design, kept when the CAD bundle is imported
        page=ROOT/'FOLDING_BOARD_V9_FINAL.html'
        shown=re.search(rb'"design":"([0-9a-f]{16})"',page.read_bytes()) if page.is_file() else None
        why=(' FOLDING_BOARD_V9_FINAL.html shows design '+shown[1].decode()+', not this revision\'s release '+str(doc.get('release'))+
             ': publish the page for this release (page/build8.py) and import the CAD again.') if shown and shown[1].decode()!=doc.get('release') else ''
        raise ValueError('The published assembly source for this revision is unavailable.'+why)
    page=(source/'page.html').read_text()
    start=DATA.search(page).end();data,end=json.JSONDecoder().raw_decode(page[start:])
    plan=data['assembly'];release_story=plan.pop('story')
    plan['releaseSteps']={key:[[op['source'] for op in section['ops']] for section in sections] for key,sections in release_story['variants'].items()}
    if variant:plan['variants']={variant:plan['variants'][variant]};plan['labels']={variant:plan['labels'][variant]}
    source_geometry=json.loads((source/'geometry.json').read_text())
    empty=[k for k,v in doc['parts'].items() if k in source_geometry and v['features'] and v['tip']==0]
    if empty:raise ValueError('Restore the base solid before reviewing the assembly: '+', '.join(empty))
    edited={k for k,mesh in source_geometry.items() if k in doc['parts'] and mesh!=doc['parts'][k]['mesh']}
    extra=set(doc['parts'])-source_geometry.keys()
    match=BINARY.search(page);original=base64.b64decode(match[2]);binary=bytearray(gzip.decompress(original))
    meta=data['parts'];before=load_meshes(meta,bytes(binary))
    for p in meta['parts']:
        k=p['id']
        if k not in edited:continue
        row=db.execute('SELECT payload FROM cad_asset WHERE hash=?',(doc['parts'][k]['mesh'],)).fetchone()
        geometry=json.loads(zlib.decompress(row[0]))
        if not geometry['v']:raise ValueError('Restore the base solid for '+k)
        p['mesh']=mesh_record(binary,geometry,meta['qs']);p.pop('m',None);p.pop('proto',None)
    meshes=load_meshes(meta,bytes(binary));affected_moves(plan,edited,before,meshes)
    plan['archivedPublished']=not bool(doc.get('working'))
    plan['design']=doc['release']+(' / published r' if plan['archivedPublished'] else ' / working r')+str(revision)
    plan['projectRevision']=revision;plan['cleared']=False
    plan['unassigned']=sorted(extra)
    if extra:
        for chapters in plan['variants'].values():chapters[0]['detail'].append('Components awaiting a board installation step: '+', '.join(sorted(extra))+'.')
    if variant is None and data['review'].get('loads'):
        from board_analysis import profiles
        loads=data['review']['loads']
        if not loads.get('analysis') and not (edited or extra):
            # Archived HTML may predate the CAD profile renderer. Borrow results
            # only when design, solver asset and full geometry records agree.
            current=(ROOT/'FOLDING_BOARD_V9_FINAL.html').read_text()
            live=json.JSONDecoder().raw_decode(current[DATA.search(current).end():])[0]
            if (live['review']['design']==data['review']['design'] and live['parts']==meta and BINARY.search(current)[2]==BINARY.search(page)[2] and
                re.search(r'<script id="stressdata"[^>]*>([^<]*)',current)[1]==re.search(r'<script id="stressdata"[^>]*>([^<]*)',page)[1]):
                loads=live['review']['loads'];data['review']['loads']=loads
        if edited or extra or not loads.get('analysis'):
            loads['analysis']={'profiles':profiles(meta['parts'],meshes),'runs':{}}
        if edited or extra:
            for run in data['review']['runs'].values():run.update(ok=False,maps=False,why='Geometry changed since the saved analysis.')
            data['review']['maps']=[]
    plan['story']=make_story(plan,meta['parts'],meshes)
    return page,start,end,data,bytes(binary),meshes


def revision_page(source,data,binary):
    # Keep the measurements, analysis and geometry from the selected revision.
    # Presentation is shared with the current guide for both new and archived revisions.
    data['assembly']['story']['thumbnails']={}
    title=re.search(r'<title>(.*?)</title>',source).group(1)
    stress=re.search(r'<script id="stressdata" type="application/octet-stream">([^<]*)</script>',source).group(1)
    fonts=''.join(re.findall(r'@font-face\s*\{[^}]*\}',source.split('</style>',1)[0]))
    packed=base64.b64encode(gzip.compress(binary,compresslevel=3,mtime=0)).decode()
    return review_page(title,data,packed,stress,fonts)


STATUS=os.environ.get('BOARD_DRAFT_STATUS')          # (12 Dec) a PDF built for the dashboard: its progress for the page (board_pdf.py reads it)
STARTED=time.time();BEGAN=[]          # (BEGAN: when this build had its turn, after any other PDF)


def report(**fields):
    if not STATUS:return
    fields.update(pid=os.getpid(),started=STARTED,updated=time.time())
    if BEGAN:fields['began']=BEGAN[0]
    target=Path(STATUS)
    with tempfile.NamedTemporaryFile('w',dir=target.parent,delete=False,suffix='.tmp') as out:
        json.dump(fields,out);temp=Path(out.name)
    temp.replace(target)


@contextmanager
def counting_pages(expected):
    """the pages drawn so far, out of the pages expected, as the PDF's progress (every page is one PdfPages.savefig)"""
    from matplotlib.backends.backend_pdf import PdfPages
    original=PdfPages.savefig
    def savefig(pdf,*args,**kwargs):
        result=original(pdf,*args,**kwargs);n=pdf.get_pagecount()
        report(state='building',phase='Drawing the pages',progress=round(.1+.88*min(1,n/max(1,expected)),3),page=n,pages=max(n,expected))
        return result
    PdfPages.savefig=savefig
    try:yield
    finally:PdfPages.savefig=original


def expected_pages(plan,variant,stats):
    """the last build's page count of this variant, else the step pages and the pages around them"""
    if (stats.get(variant) or {}).get('pages'):return stats[variant]['pages']
    from assembly_pdf import flow
    sections=plan['story']['variants'][variant]
    return len(flow(sections))+1+max(0,-(-(len(sections)-11)//30))+3


def run():
    revision=int(sys.argv[1]);fmt=sys.argv[2];variant=sys.argv[3] if len(sys.argv)>3 else 'mine-frame'
    if fmt not in ('view','pdf') or variant not in OPTIONS:raise ValueError('Unknown guide format or kit.')
    if fmt=='pdf':stamp=board_pdf.stamp()          # (12 Dec: the one list of what a PDF is drawn by, board_pdf.PDF_CODE)
    else:
        paths=[Path(__file__),*(ROOT/'page'/n for n in ('assembly_pdf.py','assembly_story.py','assembly_pose.py'))]
        paths.extend([ROOT/'page/analysis_geometry.py',ROOT/'page/board_analysis.py'])
        paths.extend(ROOT/'page'/n for n in ('review_page.py',*SHELL_FILES))
        stamp=hashlib.sha256(b''.join(p.read_bytes() for p in paths)).hexdigest()[:16]
    folder=P.ROOT/'guides'/P.BOARD/str(revision)/stamp;folder.mkdir(parents=True,exist_ok=True)
    file=folder/('guide.html' if fmt=='view' else variant+'.pdf')
    try:
        with P.guide_lock(file):
            if not file.exists():
                if fmt=='view':
                    with P.database() as db:page,start,end,data,binary,meshes=derive(db,revision,None)
                    page=revision_page(page,data,binary)
                    with tempfile.NamedTemporaryFile(dir=folder,delete=False) as tmp:
                        tmp.write(page.encode());name=Path(tmp.name)
                    name.replace(file)
                else:
                    report(state='queued',phase='Waiting for its turn',progress=0)
                    # (12 Dec) one PDF at a time on this Mac: a build takes about 100 s of one core and its memory
                    with (P.ROOT/'guides'/P.BOARD/'.pdf-build.lock').open('a') as slot:
                        fcntl.flock(slot,fcntl.LOCK_EX)
                        if not file.exists():
                            began=time.time();BEGAN.append(began)
                            report(state='building',phase='Reading the revision',progress=.02)
                            with P.database() as db:page,start,end,data,binary,meshes=derive(db,revision,variant)
                            stats_file=P.ROOT/'guides'/P.BOARD/'pdf-stats.json'
                            try:stats=json.loads(stats_file.read_text())
                            except (OSError,ValueError):stats={}
                            expected=expected_pages(data['assembly'],variant,stats)
                            report(state='building',phase='Drawing the pages',progress=.1,page=0,pages=expected)
                            directory=folder/'ORDER/Assembly'
                            with counting_pages(expected):names=build_guides(data['assembly'],meshes,binary,directory)
                            pages=len(re.findall(rb'/Type\s*/Page\b',(directory/names[variant]).read_bytes()))
                            (directory/names[variant]).replace(file)
                            try:stats=json.loads(stats_file.read_text())
                            except (OSError,ValueError):stats={}
                            stats[variant]=dict(pages=pages,seconds=round(time.time()-began,1),revision=revision)
                            with tempfile.NamedTemporaryFile('w',dir=stats_file.parent,delete=False) as out:
                                json.dump(stats,out);temp=Path(out.name)
                            temp.replace(stats_file)
        if fmt=='pdf':report(state='ready',phase='Ready',progress=1)
    except BaseException as exc:
        if fmt=='pdf':report(state='failed',error=(str(exc).strip().split('\n')[-1] or type(exc).__name__)[:350])
        raise
    print(file)


if __name__=='__main__':run()
