"""Check an explicitly defined translation against every remaining native solid."""
import json
import math
from pathlib import Path
import sys

import numpy as np
import cad_history as cad
import joint_model
import kernel_log
import project_positions as positions
import projects
from feature_cad import make
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'page'))
from assembly_sweep import path_proof


def box(shape):
    b=shape.BoundingBox()
    return np.array([b.xmin,b.ymin,b.zmin]),np.array([b.xmax,b.ymax,b.zmax])


def travel_path(data):
    path=data.get('waypointsMm',[data.get('offsetMm')])
    if not isinstance(path,list) or not 1<=len(path)<=12:
        raise ValueError('Specify one to 12 cumulative translation endpoints in assembly-world mm.')
    prior=[0,0,0]
    for v in path:
        if not isinstance(v,list) or len(v)!=3 or any(type(x) not in (int,float) or not math.isfinite(x) or abs(x)>100000 for x in v) or v==prior:
            raise ValueError('Each endpoint must be a finite XYZ vector different from the preceding point.')
        prior=v
    if 'offsetMm' in data and data['offsetMm']!=path[-1]:raise ValueError('The final waypoint must match offsetMm.')
    return path


def leg_obstruction(moving,fixed,delta,cache,moving_id,fixed_id):
    common=abs(moving.intersect(fixed).Volume())
    if common>1e-7:return dict(reason='Seated overlap',volumeMm3=common)
    proof=path_proof(moving,fixed,delta.tolist(),cache,moving_id,fixed_id)
    if 'atFraction' in proof:return dict(reason='Collision',atFraction=proof['atFraction'],volumeMm3=proof['volumeMm3'])
    if proof['status']=='clear':return None
    for fraction in (1.,.5,.25,.75,.125,.375,.625,.875):
        common=abs(moving.translate(tuple(delta*fraction)).intersect(fixed).Volume())
        if common>1e-7:return dict(reason='Collision',atFraction=fraction,volumeMm3=common)
    return dict(reason='Swept solid intersects' if proof['status']=='interference' else 'Continuous clearance unverified')


@kernel_log.watched('motion clash check',project='pid',revision='data.revision')
def sweep(db,pid,data):
    if type(data.get('revision')) is not int or data['revision']<1:raise ValueError('Choose a saved revision.')
    rid,doc=cad.rev(db,pid,data['revision'])
    parts=doc['parts']
    for key in ('moving','removed'):
        ids=data.get(key,[])
        if not isinstance(ids,list) or any(not isinstance(i,str) or i not in parts for i in ids) or len(set(ids))!=len(ids):
            raise ValueError(key+' must contain distinct component IDs from the selected revision.')
    moving=data['moving'];removed=data.get('removed',[])
    if not moving or set(moving)&set(removed):raise ValueError('Choose moving components distinct from items already removed.')
    reason=projects.clean(data.get('removalBasis'),400,'how the excluded items were removed') if removed else ''
    purpose=data.get('purpose')
    if purpose not in ('translate','remove'):raise ValueError('Choose translate or remove.')
    path=travel_path(data)
    fixed=sorted(parts.keys()-set(moving)-set(removed))
    if not fixed:raise ValueError('Leave at least one stationary component in the check.')
    keys=moving+fixed
    if len(keys)>160 or len(moving)*len(fixed)>3000:raise ValueError('This assembly exceeds the local sweep budget.')
    if any(not parts[k].get('tip') for k in keys) or (cad.review_folder(pid,rid)/'riding.json.gz').is_file():
        raise ValueError('A continuous service check needs native solids in their saved CAD placements.')
    pose=data.get('pose','riding')
    resolved=positions.resolved(cad,doc,keys,pose)
    shapes={k:make(resolved[k],part=k) for k in keys}
    result=measure(shapes,moving,fixed,path,rid,pose,purpose,removed,reason)
    result['name']=projects.clean(data.get('name'),100,'a name for this service operation')
    if result['name'].startswith(':adjustment:'):raise ValueError('Choose a different service motion name.')
    save(db,rid,doc,result)
    return result


def measure(shapes,moving,fixed,path,rid,pose,purpose,removed,reason,frames=None,memo=None):
    raw=path[-1]
    bounds={k:box(s) for k,s in shapes.items()};issues=[];end_overlap=[]
    start=np.zeros(3);length=0.
    for index,position in enumerate(path,1):
        end=np.array(position);delta=end-start;cache={}
        for k in moving:
            low,high=bounds[k];a=shapes[k] if index==1 else shapes[k].translate(tuple(start))
            for j in fixed:
                lo,hi=bounds[j]
                if np.any(low+np.minimum(start,end)>hi+1e-6) or np.any(high+np.maximum(start,end)<lo-1e-6):continue
                if index==len(path) and np.all(high+end>=lo-1e-6) and np.all(low+end<=hi+1e-6):end_overlap.append([k,j])
                if memo is None:
                    hit=leg_obstruction(a,shapes[j],delta,cache,k,j)
                else:
                    # For a pair translated equally, the relative geometry and stroke
                    # are identical. Keep rotations and the exact relative offset.
                    km=frames[k];jm=frames[j]
                    relative=km[:3,3]-jm[:3,3]+start
                    key=(k,j,km[:3,:3].tobytes(),jm[:3,:3].tobytes(),tuple(relative),tuple(delta))
                    if key not in memo:memo[key]=leg_obstruction(a,shapes[j],delta,cache,k,j)
                    hit=memo[key]
                if hit:issues.append(dict(moving=k,fixed=j,**({'segment':index} if len(path)>1 else {}),**hit))
        start=end;length+=float(np.linalg.norm(delta))
    # A clear straight travel alone cannot establish disengagement from a bore.
    if purpose=='remove' and end_overlap:
        issues.append(dict(reason='Final position still intersects a stationary bounding box; increase travel to verify full withdrawal.',pairs=end_overlap))
    centers=[shapes[k].Center().toTuple() for k in moving];origin=np.mean(centers,axis=0)
    result=dict(kind='service-motion',pose=pose,revision=rid,parts=moving,pairsChecked=len(fixed)*len(moving),
                purpose=purpose,removed=removed,removalBasis=reason,stationary=fixed,offsetMm=raw,issues=issues,
                status='clear' if not issues else 'interference' if any('volumeMm3' in i or i['reason']=='Swept solid intersects' for i in issues) else 'unverified',
                verified=not issues,pointsMm=[origin.tolist(),(origin+start).tolist()],distanceMm=length)
    if len(path)>1:
        result['waypointsMm']=path
        result['pathMm']=[origin.tolist()]+[(origin+np.array(q)).tolist() for q in path]

    return result


def save(db,rid,doc,result):
    from project_checks import motion_identity, pose_signature
    name=result['name'];pose=result['pose']
    if not db.in_transaction:db.execute('BEGIN IMMEDIATE')
    previous=db.execute('SELECT result FROM cad_service_check WHERE revision=? AND name=?',(rid,name)).fetchone()
    if previous and motion_identity(json.loads(previous[0]))!=motion_identity(result):
        raise ValueError('This name already identifies a different motion on this revision. Name the new group or stroke separately.')
    db.execute('INSERT INTO cad_service_check VALUES(?,?,?,?) ON CONFLICT(revision,name) DO UPDATE SET signature=excluded.signature,result=excluded.result',
               (rid,name,pose_signature(doc,None,pose),cad.encode(result).decode()))
    return result


def station_paths(doc,axis_id,release):
    axes=joint_model.axes(doc)
    index=next((i for i,a in enumerate(axes) if a['id']==axis_id),None)
    if index is None or axes[index]['kind']!='slide':
        raise ValueError('Choose a declared slide. This operation proves translational paths only.')
    if not isinstance(release,list) or len(release)>5:
        raise ValueError('Supply up to five cumulative release offsets in the authored assembly frame.')
    release=[np.array(positions.vector(v),dtype=float) for v in release]
    if any(np.linalg.norm(v-p)<1e-9 for v,p in zip(release,[np.zeros(3)]+release)):
        raise ValueError('Consecutive release offsets must describe a nonzero movement.')
    parts=doc['parts'];axis=axes[index];refs=[a['reference'] for a in axes]
    identity=np.eye(4);roots=set(axis['roots'])
    def moves(part):
        visited=set()
        while part and part not in roots:
            if part in visited:raise ValueError('Cyclic component placement.')
            visited.add(part)
            part=(parts[part].get('placement') or {}).get('parent')
        return bool(part)
    moving=sorted(k for k in parts if moves(k));fixed=sorted(set(parts)-set(moving))
    if not fixed:raise ValueError('A slide needs a fixed receiver.')
    if len(parts)>160 or len(moving)*len(fixed)>3000:raise ValueError('This assembly exceeds the local sweep budget.')
    for pose,values in positions.stations(axes).items():
        n=axis['stations'].index(values[index])
        if n==len(axis['stations'])-1:continue
        targets=list(values);targets[index]=axis['stations'][n+1]
        target=positions.position_id(axes,targets)
        source_frames=positions.transforms(doc,pose);target_frames=positions.transforms(doc,target)
        upstream=positions.transforms(doc,positions.position_id(axes,list(values[:index])+refs[index:]))
        matrices={k:np.asarray(source_frames.get(k,identity),dtype=float) for k in parts}
        delta=None;unlocked=None
        for key in parts:
            start=matrices[key];end=np.asarray(target_frames.get(key,identity))
            if key not in moving:
                if not np.allclose(end,start,rtol=0,atol=1e-9):raise ValueError('A component outside the slide group moves between these stations.')
                continue
            shift=end[:3,3]-start[:3,3]
            vectors=[np.asarray(upstream.get(key,identity))[:3,:3] @ v for v in release]
            if not np.allclose(start[:3,:3],end[:3,:3],rtol=0,atol=1e-10) or (delta is not None and
               (not np.allclose(delta,shift,rtol=0,atol=1e-9) or not np.allclose(vectors,unlocked,rtol=0,atol=1e-9))):
                raise ValueError('Slide members must move together throughout this translation.')
            delta=shift;unlocked=vectors
        if np.linalg.norm(delta)<1e-9:raise ValueError('The adjacent stations do not give a resolvable translation.')
        path=unlocked+[delta+offset for offset in reversed(unlocked)]+[delta]
        yield pose,target,moving,fixed,travel_path({'waypointsMm':[v.tolist() for v in path]}),matrices


@kernel_log.watched('motion clash check',project='pid',revision='data.revision')
def adjustment_travel(db,pid,data):
    import cadquery as cq
    from OCP.gp import gp_Trsf
    if type(data.get('revision')) is not int or data['revision']<1:raise ValueError('Choose a saved revision.')
    rid,doc=cad.rev(db,pid,data['revision'])
    if any(not p.get('tip') for p in doc['parts'].values()) or (cad.review_folder(pid,rid)/'riding.json.gz').is_file():
        raise ValueError('Adjustment travel needs native solids in their saved placements.')
    axis=data.get('axis');release=data.get('releaseOffsetsMm',[])
    paths=list(station_paths(doc,axis,release))
    resolved=cad.resolve(doc['parts'],list(doc['parts']))
    originals={k:make(v,part=k) for k,v in resolved.items()}
    located={};memo={};proofs=[]
    axes=joint_model.axes(doc);station_values=positions.stations(axes)
    def station_label(pose):
        return ', '.join(a['label']+' '+format(v,'g')+('°' if a['kind']=='pivot' else ' mm')
                         for a,v in zip(axes,station_values[pose]))
    for pose,target,moving,fixed,path,matrices in paths:
        shapes={}
        for key,matrix in matrices.items():
            shape=originals[key];cache_key=(key,matrix.tobytes())
            if cache_key not in located:
                if not np.array_equal(matrix,np.eye(4)):
                    transform=gp_Trsf();transform.SetValues(*matrix[:3,:].ravel().tolist())
                    shape=shape.moved(cq.Location(transform))
                located[cache_key]=shape
            shapes[key]=located[cache_key]
        result=measure(shapes,moving,fixed,path,rid,pose,'translate',[],'',frames=matrices,memo=memo)
        result.update(targetPose=target,fromLabel=station_label(pose),toLabel=station_label(target))
        proofs.append(result)
    severity={'clear':0,'unverified':1,'interference':2}
    result=dict(kind='adjustment-travel',revision=rid,axis=axis,parts=proofs[0]['parts'],releaseOffsetsMm=release,
                status=max((r['status'] for r in proofs),key=severity.get),
                stations=[{k:r[k] for k in ('pose','targetPose','fromLabel','toLabel','status','distanceMm','pairsChecked','issues','offsetMm','pathMm','pointsMm')
                           if k in r} for r in proofs])

    from project_checks import adjustment_signature
    # Retain this explicitly chosen release path as the current recipe for this
    # axis. Its agent activity preserves prior attempts at the same revision.
    db.execute('INSERT INTO cad_service_check VALUES(?,?,?,?) ON CONFLICT(revision,name) DO UPDATE SET signature=excluded.signature,result=excluded.result',
               (rid,':adjustment:'+axis,adjustment_signature(doc),cad.encode(result).decode()))
    return result


if __name__=='__main__':
    with projects.database() as db:
        data=json.load(sys.stdin)
        if sys.argv[2:]==['recheck']:
            from project_checks import saved_motion_request
            data=saved_motion_request(db,sys.argv[1],data['revision'],data['task'])
        operation=adjustment_travel if data.get("mode")=="adjustment-travel" else sweep
        print(json.dumps(operation(db,sys.argv[1],data),allow_nan=False))
