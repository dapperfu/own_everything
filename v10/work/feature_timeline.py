"""Read-only, revision-scoped CAD feature playback."""
import gzip
import json
from hashlib import sha256
from pathlib import Path
import subprocess
import sys
import tempfile

import cad_history as cad
import projects as P

HERE=Path(__file__).resolve().parent
VERSION=sha256(b''.join(p.read_bytes() for p in (Path(__file__),HERE/'feature_cad.py',HERE/'cad_history.py',HERE/'feature_schema.py',HERE/'cad_script.py',HERE.parent/'model/cadlib.py'))).hexdigest()[:16]


def version():
    """The previews' folder: this code and the CAD engine that replays the features (another engine's stages are made again)."""
    import cad_engine
    return sha256((VERSION+' '+cad_engine.stamp()).encode()).hexdigest()[:16]


def history_state(db,pid,revision,design,signature=None):
    if design and revision is None:
        # The published assembly can remain open while the project acquires a working revision.
        revision=cad.published_revision(db,pid,design,signature)
    rid,doc=cad.rev(db,pid,revision)
    return dict(revision=rid,parts=[dict(id=k,name=c['name'],steps=len(c['features'])) for k,c in doc['parts'].items() if c['features']])


def component(db,pid,rid,key):
    rid,doc=cad.rev(db,pid,rid)
    if key not in doc['parts']:raise LookupError('Component missing in this revision.')
    c=doc['parts'][key]
    return rid,doc,c


def markers(c):
    return [dict(id=f['id'],type=f['type'],args={k:v for k,v in f['args'].items() if k!='rings'}) for f in c['features']]


def preview(db,pid,rid,key,tip):
    rid,doc,c=component(db,pid,rid,key)
    count=len(c['features'])
    if not count or not 0<=tip<=count:raise ValueError('Choose a feature on this timeline.')
    folder=P.ROOT/'previews'/pid/str(rid)/cad.identifier(key)/version()
    folder.mkdir(parents=True,exist_ok=True)
    file=folder/f'{tip}.json.gz'
    if file.exists():return file
    with P.guide_lock(folder/'stages'):
        if file.exists():return file
        if tip==0:
            write_stage(file,dict(v=[],f=[],volume=0))
        elif tip==c['tip']:
            import zlib
            raw=db.execute('SELECT payload FROM cad_asset WHERE hash=?',(c['mesh'],)).fetchone()[0]
            write_stage(file,json.loads(zlib.decompress(raw)))
        else:
            error=folder/'error.json'
            if error.exists():
                fail=json.loads(error.read_bytes())
                if tip>=fail['step']:raise ValueError(fail['message'])
            # Build small trees in one kernel session. Longer trees look two operations ahead.
            upto=count if count<=24 else min(count,tip+2)
            saved_tip=c['tip'];c['tip']=upto
            try:job=cad.resolve(doc['parts'],[key])[key]
            except ValueError:
                c['tip']=tip;job=cad.resolve(doc['parts'],[key])[key]
            job['savedTip']=saved_tip
            import kernel_log
            proc=subprocess.run([cad.cad_python(),__file__,str(folder)],input=cad.encode(job),capture_output=True,timeout=240,
                                env=kernel_log.child_env(project=pid,revision=rid,part=key))
            if not file.exists():
                if error.exists():raise ValueError(json.loads(error.read_bytes())['message'])
                raise ValueError('Feature preview could not rebuild.' if proc.returncode else 'Feature preview unavailable.')
    return file


def write_stage(path,geometry):
    with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as tmp:
        tmp.write(gzip.compress(cad.encode(geometry),compresslevel=3,mtime=0))
    Path(tmp.name).replace(path)


def render(folder,job):
    from feature_cad import apply_feature,placed_solid,mesh
    import kernel_log
    solid=None;history=[]
    with kernel_log.watch('timeline preview'):
        kernel_log.note(component=dict(features=job['features'],tip=len(job['features']),frame=job['frame']))
        for index,f in enumerate(job['features'],1):
            try:
                solid=apply_feature(solid,f,history)
                path=folder/f'{index}.json.gz'
                if index!=job['savedTip'] and not path.exists():write_stage(path,mesh(placed_solid(solid,job['frame'])))
            except Exception as exc:
                kernel_log.record(exc,feature=dict(index=index,id=f.get('id'),type=f.get('type')),
                                  inputs=dict(component=dict(features=job['features'][:index],tip=index,frame=job['frame'])))
                (folder/'error.json').write_text(json.dumps(dict(step=index,message=f'Feature {index} could not rebuild. {str(exc)[:180]}')))
                return


if __name__=='__main__':render(Path(sys.argv[1]),json.load(sys.stdin))
