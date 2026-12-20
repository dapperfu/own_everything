"""Generate load previews from a CAD revision's local face selections and placements."""
import json
from pathlib import Path
import sys
import tempfile
import zlib

import numpy as np
import cadquery as cq
from project_analysis_cache import load_receipt, preview_path
import cad_history as cad
import kernel_log
import project_positions as positions
import projects as P
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'page'))
from analysis_geometry import profile
from feature_cad import make

AXES={key:np.array(value) for key,value in {
    '+X':[1,0,0],'-X':[-1,0,0],'+Y':[0,1,0],'-Y':[0,-1,0],'+Z':[0,0,1],'-Z':[0,0,-1]}.items()}


def selected_face(shape,frame,load):
    """Select planar faces on the extremal supporting plane of the local solid."""
    normal=AXES[load['face']]
    bounds=shape.BoundingBox()
    support=max(np.array([x,y,z])@normal for x in (bounds.xmin,bounds.xmax) for y in (bounds.ymin,bounds.ymax) for z in (bounds.zmin,bounds.zmax))
    selected=[f for f in shape.Faces() if f.geomType()=='PLANE' and np.array(f.normalAt().toTuple())@normal>.999999
              and abs(np.array(f.Center().toTuple())@normal-support)<.00025]
    if not selected:return None
    rotation=frame[:3,:3];origin=frame[:3,3]
    rings=[];centre=np.zeros(3);area=sum(f.Area() for f in selected)
    for face in selected:
        centre+=np.array(face.Center().toTuple())*face.Area()/area
        for wire in face.Wires():
            pts,_=wire.sample(.03)
            if len(pts)>=3:rings.append((np.array([p.toTuple() for p in pts])@rotation.T+origin).tolist())
    return dict(at=(rotation@centre+origin).tolist(),force=world_force(frame,load).tolist(),rings=rings,area=area)


def world_force(frame,load):
    force=np.asarray(load['force'])
    return force if load.get('forceFrame')=='world' else frame[:3,:3]@force


def applied_load(shape,frame,load):
    if 'face' in load:
        return selected_face(shape,frame,load)
    if 'point' in load:
        point=np.array(load['point'])
    else:
        b=shape.BoundingBox()
        point=np.array([b.xmin,b.ymin,b.zmin])+np.array([b.xlen,b.ylen,b.zlen])*load['boundsPoint']
    # A force at an arbitrary point inside an AABB is not evidence that the
    # actual surface exists there. Compare against boundary faces, not volume.
    vertex=cq.Vertex.makeVertex(*point)
    if min(f.distance(vertex) for f in shape.Faces())>1e-4:
        return None
    return dict(at=(frame[:3,:3]@point+frame[:3,3]).tolist(),force=world_force(frame,load).tolist(),rings=[],application='Surface point')


def planar_contact(receiving,bearing,frame,load):
    """Measure the common trimmed face of two actually seated solids in world coordinates."""
    if receiving is None or bearing is None:return None
    local_point=load['contact']['pointMm']
    point=frame[:3,:3]@local_point+frame[:3,3]
    probe=cq.Vertex.makeVertex(*point)
    faces=[f for f in receiving.Faces() if f.geomType()=='PLANE' and f.distance(probe)<1e-6]
    if len(faces)!=1:return None
    face=faces[0];normal=np.array(face.normalAt().toTuple())
    if abs(receiving.intersect(bearing).Volume())>1e-7:return None
    patches=[]
    for candidate in bearing.Faces():
        if candidate.geomType()!='PLANE':continue
        if normal@candidate.normalAt().toTuple()>-1+1e-8:continue
        if abs(normal@(np.array(candidate.Center().toTuple())-point))>1e-6:continue
        common=face.intersect(candidate)
        if not common.isValid():          # (the kernel's common face of two seated faces: the contact is left unmodelled)
            kernel_log.record(kernel_log.attach(kernel_log.geometry_failure('The common face of two seated faces is not valid.','boolean common'),
                                                shapes=dict(face=face,candidate=candidate)),during='load preview')
            return None
        patches.extend(f for f in common.Faces() if f.Area()>1e-8)
    if not patches:return None
    area=sum(f.Area() for f in patches)
    centre=sum(np.asarray(f.Center().toTuple())*f.Area() for f in patches)/area
    # A symmetric contact on an axis can return a few floating-point ulps of
    # displacement from the CAD kernel. Avoid converting that noise into a moment.
    roundoff=8*np.finfo(float).eps*face.BoundingBox().DiagonalLength
    centre[np.abs(centre)<=roundoff]=0.
    rings=[]
    for f in patches:
        for wire in f.Wires():
            pts,_=wire.sample(.03)
            if len(pts)>=3:rings.append([list(p.toTuple()) for p in pts])
    force=world_force(frame,load)
    return dict(at=centre.tolist(),force=force.tolist(),rings=rings,area=area,application='Planar contact',
                contactPart=load['contact']['part'],normal=normal.tolist(),normalForceN=float(-force@normal))


@kernel_log.watched('load preview')
def modeled_loads(doc,pose='riding'):
    cases={};missing={};parts=doc['parts']
    keys={k for k,p in parts.items() if p.get('loads')}
    peers={load['contact']['part'] for k in keys for load in parts[k]['loads'] if 'contact' in load}
    models=positions.resolved(cad,doc,sorted(keys|(peers & parts.keys())),pose) if keys else {}
    local={};placed={}
    def solid(key,world=False):
        cache=placed if world else local
        if key not in cache:
            m=models.get(key)
            cache[key]=make(m if world else dict(m,frame=cad.IDENTITY),part=key) if m and m['tip'] else None
        return cache[key]
    for key,c in parts.items():
        if key not in keys:continue
        frame=np.asarray(models[key]['frame'])
        for load in c['loads']:
            name=load['case'];rows=cases.setdefault(name,[])
            if 'contact' in load:
                peer=load['contact']['part']
                data=planar_contact(solid(key,True),solid(peer,True),frame,load)
                anchor='contact with '+peer
            else:
                shape=solid(key);data=applied_load(shape,frame,load) if shape else None
                anchor=str(load.get('face',load.get('point',load.get('boundsPoint'))))
            if data:rows.append(dict(data,part=key))
            else:missing.setdefault(name,[]).append(key+' '+anchor)
    return cases,missing


@kernel_log.watched('load preview',project='pid',revision='data.revision')
def case_result(db,pid,data):
    rid,doc=cad.rev(db,pid,data['revision']);name=data['case']
    pose=data.get('pose','riding');positions.transforms(doc,pose)
    cases,missing=modeled_loads(doc,pose)
    from project_analysis_cache import load_receipt
    reviewed=reviewed_loads(load_receipt(pid,rid),pid,rid,doc['parts']) if pose=='riding' else {}
    if reviewed.keys()&cases.keys():raise ValueError('Reviewed and native cases must have distinct names.')
    cases.update(reviewed)
    if name not in cases:raise ValueError('Choose a saved load case.')
    ref=data.get('aboutMm',[0,0,0])
    if not isinstance(ref,list) or len(ref)!=3:raise ValueError('Use three assembly coordinates for the moment origin.')
    for x in ref:cad.scalar(x)
    from project_analysis_records import balance
    rows=cases[name]
    return dict(revision=rid,pose=pose,case=name,complete=not missing.get(name),unresolved=missing.get(name,[]),
                **balance(rows,ref),applied=[dict(part=r['part'],atMm=r['at'],forceN=r['force'],
                    **({k:r[k] for k in ('contactPart','area','normalForceN','rings')} if 'contactPart' in r else {})) for r in rows])


def reviewed_loads(payload, pid, rid, parts):
    """Read solver resultants in assembly coordinates for this exact revision and component geometry."""
    if not payload:
        return {}
    review = json.loads(payload)
    if review.get('project') != pid or review.get('revision') != rid:
        raise ValueError('Load review belongs to a different project revision.')
    hashes = review['meshes']
    if not hashes or any(parts.get(k, {}).get('mesh') != value for k, value in hashes.items()):
        raise ValueError('The load review does not match the saved component geometry.')
    def vector(v):
        if not isinstance(v, list) or len(v) != 3 or not all(type(n) in (float, int) and np.isfinite(n) for n in v):
            raise ValueError('Load point and force must have three finite coordinates.')
        return v
    cases = {}
    for case, loads in review['cases'].items():
        if not isinstance(case,str) or not case.strip() or not isinstance(loads,list) or not loads:
            raise ValueError('A reviewed load case needs a name and a load.')
        cases[case] = []
        for load in loads:
            if load['part'] not in hashes:
                raise ValueError('Unmatched component in load review.')
            cases[case].append(dict(part=load['part'], at=vector(load['at']), force=vector(load['force'])))
    return cases


@kernel_log.watched('load preview',project='pid',revision='revision')
def scene(db,pid,revision,pose='riding'):
    rid,doc=cad.rev(db,pid,revision)
    payload=load_receipt(pid,rid) if pose=='riding' else b''
    frames=positions.transforms(doc,pose)
    path=preview_path(pid,rid,payload,pose)
    path.parent.mkdir(parents=True,exist_ok=True)
    with P.guide_lock(path):
        if path.is_file():return path
        meshes={};cases={};missing={}
        for key,c in doc['parts'].items():
            geo=json.loads(zlib.decompress(db.execute('SELECT payload FROM cad_asset WHERE hash=?',(c['mesh'],)).fetchone()[0]))
            if key in frames:geo['v']=[positions.transform(frames[key],p) for p in geo['v']]
            if geo['f']:meshes[key]=(np.array(geo['v']),np.array(geo['f']),[165,168,173])
        cases,missing=modeled_loads(doc,pose)
        for name,rows in reviewed_loads(payload,pid,rid,doc['parts']).items():
            if name in cases:
                raise ValueError('A reviewed case and a modeled face load use the same name.')
            cases[name]=rows
        # Native models are Z-up. The same projection maps the mesh silhouette and its load anchors.
        xz=([1,0,0],[0,0,-1],[0,-1,0]) if pid!=P.BOARD else ([1,0,0],[0,0,1],[0,1,0])
        profiles={k:profile(meshes,*axes) for k,axes in {
            'XY':([1,0,0],[0,-1,0],[0,0,1]),'XZ':xz,
            'YZ':([0,1,0],[0,0,-1],[1,0,0])}.items()}
        with tempfile.NamedTemporaryFile(dir=path.parent,delete=False,mode='w') as t:
            json.dump(dict(profiles=profiles,cases=cases,missing=missing),t,separators=(',',':'),allow_nan=False);temp=Path(t.name)
        temp.replace(path)
    return path


if __name__=='__main__':
    with P.database() as db:
        if sys.argv[2]=='anchors':
            from project_analysis_cache import preview_path,load_receipt
            pid=sys.argv[1];rid,doc=cad.rev(db,pid,int(sys.argv[3]))
            file=preview_path(pid,rid,load_receipt(pid,rid)).with_name('load-anchors.json')
            file.parent.mkdir(parents=True,exist_ok=True)
            with P.guide_lock(file):
                if not file.exists():
                    with kernel_log.watch('load preview',project=pid,revision=rid):_,missing=modeled_loads(doc)
                    result={k:[name for name,ids in missing.items() if any(item.split(' ',1)[0]==k for item in ids)] for k,p in doc['parts'].items() if p.get('loads')}
                    with tempfile.NamedTemporaryFile('w',dir=file.parent,delete=False) as tmp:
                        json.dump(result,tmp);saved=Path(tmp.name)
                    saved.replace(file)
            print(file.read_text())
        elif sys.argv[2]=='case':print(json.dumps(case_result(db,sys.argv[1],json.load(sys.stdin))))
        else:print(scene(db,sys.argv[1],int(sys.argv[2]),sys.argv[3] if len(sys.argv)>3 else 'riding'))
