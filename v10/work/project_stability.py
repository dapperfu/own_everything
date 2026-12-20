"""Conservative rigid-body tip and slide thresholds under an arbitrary horizontal pull."""
import hashlib
import itertools
import json
import math
from pathlib import Path
import sys
import tempfile

import cadquery as cq
import numpy as np
from OCP.gp import gp_Trsf
import cad_history as cad
from feature_cad import make
import joint_model
import kernel_log
import project_positions
import projects


def vector(value,label):
    if not isinstance(value,list) or len(value)!=3:raise ValueError('Specify three coordinates for '+label+'.')
    return np.array([cad.scalar(v) for v in value],dtype=float)


def interval(value,label):
    endpoints=value if isinstance(value,list) else [value,value]
    if len(endpoints)!=2 or any(type(v) not in (int,float) or not math.isfinite(v) for v in endpoints) or not 0<=endpoints[0]<=endpoints[1]:
        raise ValueError('Use a nonnegative value or ordered [minimum, maximum] for '+label+'.')
    return np.array(endpoints,dtype=float)


def hull(points):
    """Monotone chain; the vertices of each sampled contact boundary lie on the true face."""
    p=sorted(set(points))
    def half(seq):
        chain=[]
        for x,y in seq:
            while len(chain)>1:
                a,b=chain[-2:]
                if (b[0]-a[0])*(y-b[1])-(b[1]-a[1])*(x-b[0])>1e-10:break
                chain.pop()
            chain.append((x,y))
        return chain
    return half(p)[:-1]+half(reversed(p))[:-1]


def plane_frame(spec):
    if not isinstance(spec,dict):raise ValueError('Specify the planar support using pointMm and upward normal.')
    origin=vector(spec.get('pointMm'),'a world point on the support')
    n=vector(spec.get('normal'),'the upward support normal')
    if abs(np.linalg.norm(n)-1)>1e-6:raise ValueError('Use a unit normal pointing away from the support.')
    n=n/np.linalg.norm(n);ref=np.eye(3)[np.argmin(np.abs(n))]
    u=np.cross(ref,n);u/=np.linalg.norm(u)
    axes=np.stack([u,np.cross(n,u),n]);t=gp_Trsf();t.SetValues(*np.column_stack([axes,-axes@origin]).flatten().tolist())
    return origin,axes,cq.Location(t)


def body_mass(rows,shapes,frames):
    selected={};sources=[]
    if not isinstance(rows,list) or not rows:raise ValueError('Supply a mass or density and its evidence for every solid.')
    for row in rows:
        if not isinstance(row,dict):raise ValueError('Each mass group needs parts and a recorded basis.')
        members=row.get('parts')
        basis=projects.clean(row.get('basis'),400,'the mass or density source')
        if not isinstance(members,list) or not members or any(not isinstance(k,str) or k not in shapes or k in selected for k in members) or len(set(members))!=len(members):
            raise ValueError('Assign each native solid to exactly one mass group.')
        use_density='densityKgM3' in row
        if use_density==('massKg' in row):raise ValueError('Supply either per-occurrence massKg or densityKgM3.')
        key='densityKgM3' if use_density else 'massKg'
        values=interval(row[key],key)
        if 'centreBoundsMm' in row:
            limits=row['centreBoundsMm']
            if not isinstance(limits,list) or len(limits)!=2:raise ValueError('Use two local XYZ corners for centreBoundsMm.')
            low,high=[vector(v,'the local center of mass bounds') for v in limits]
            if np.any(low>high):raise ValueError('The minimum center of mass must precede the maximum.')
        for part in members:
            shape=shapes[part];weight=values*shape.Volume()*1e-9 if use_density else values
            if 'centreBoundsMm' in row:
                M=np.array(frames[part]['frame'])
                positions=np.array([M[:3,:3]@p+M[:3,3] for p in itertools.product(*zip(low,high))])
            else:positions=np.array([shape.Center().toTuple()])
            selected[part]=(weight,positions)
        sources.append({k:row[k] for k in ('parts',key,'basis','centreBoundsMm') if k in row})
    missing=sorted(shapes.keys()-selected.keys())
    if missing:raise ValueError('Assign a mass to '+', '.join(missing)+'.')
    return selected,sources


def native_model(db,pid,revision):
    if type(revision) is not int or revision<1:raise ValueError('Choose a saved CAD revision.')
    rid,doc=cad.rev(db,pid,revision);parts=doc['parts']
    if not parts or any(not v.get('tip') for v in parts.values()) or (cad.review_folder(pid,rid)/'riding.json.gz').is_file():
        raise ValueError('The support check requires native solids in the selected operating position.')
    frames=cad.resolve(parts,list(parts))
    return rid,doc,frames,{k:make(v,part=k) for k,v in frames.items()}


def solve(db,pid,data,model=None):
    rid,doc,source,rest=model or native_model(db,pid,data.get('revision'))
    pose=data.get('pose','riding');title=projects.clean(data.get('title'),120,'a support check title')
    frames=dict(source);shapes=dict(rest)
    for k,matrix in project_positions.transforms(doc,pose).items():
        tr=gp_Trsf();tr.SetValues(*np.array(matrix)[:3,:].ravel().tolist())
        shapes[k]=rest[k].moved(cq.Location(tr))
        frames[k]=dict(source[k],frame=project_positions.matmul(matrix,source[k]['frame']))
    plane,axes,level=plane_frame(data.get('supportPlane'))
    contact=[];xy=[]
    for k,s in shapes.items():
        surface=s.moved(level)
        if surface.BoundingBox().zmin<-.002:raise ValueError(k+' penetrates the specified support plane.')
        active=False
        for f in surface.Faces():
            if f.geomType()!='PLANE' or abs(f.normalAt().z+1)>.000001 or abs(f.Center().z)>.002:continue
            vertices,_=f.outerWire().sample(.02)
            xy.extend((round(p.x,9),round(p.y,9)) for p in vertices);active=True
        if active:contact.append(k)
    boundary=hull(xy)
    if len(boundary)<3:raise ValueError('The modeled planar foot contacts do not span a support polygon. Model or measure the actual support.')
    pull=data.get('pull')
    if not isinstance(pull,dict) or pull.get('part') not in shapes:raise ValueError('Identify the body and local point where the pull acts.')
    part=pull['part'];point=vector(pull.get('pointMm'),'the local force application');frame=np.array(frames[part]['frame']);wp=frame[:3,:3]@point+frame[:3,3]
    if min(f.distance(cq.Vertex.makeVertex(*wp)) for f in shapes[part].Faces())>1e-4:raise ValueError('The pull point must lie on an actual modeled surface.')
    tug=cad.scalar(pull.get('magnitudeN'));height=float(axes[2]@(wp-plane))
    if tug<=0 or height<=0:raise ValueError('Use a positive horizontal pull above the support plane.')
    masses,sources=body_mass(data.get('masses'),shapes,frames)
    total=sum(item[0] for item in masses.values())
    if total[0]<=0:raise ValueError('Positive lower-bound total mass is needed for stability.')
    coordinates={k:((pos-plane)@axes[:2].T) for k,(_,pos) in masses.items()}
    applied=tug*height/1000;worst=None
    for i,edge in enumerate(boundary):
        a,b=np.array(edge),np.array(boundary[(i+1)%len(boundary)]);d=b-a
        inward=np.array([-d[1],d[0]])/np.linalg.norm(d)
        restoring=0.
        for k,pos in coordinates.items():
            leverage=float(np.min((pos-a)@inward));lo,hi=masses[k][0]
            restoring+=(lo if leverage>=0 else hi)*9.80665*leverage/1000
        if worst is None or restoring<worst[0]:worst=(restoring,i)
    moment,index=worst
    required=float(tug/(total[0]*9.80665))
    friction=data.get('frictionLowerBound')
    if friction is not None:
        friction=cad.scalar(friction)
        if friction<0:raise ValueError('The lower bound on static friction must be nonnegative.')
        basis=projects.clean(data.get('frictionBasis'),400,'the surface friction evidence')
    margin=float(moment-applied)
    status='fails inputs' if margin<=1e-10 or (friction is not None and friction<required) else 'conditional' if friction is None else 'meets inputs'
    boundary_world=[(plane+axes[:2].T@p).tolist() for p in boundary]
    result=dict(kind='support-stability',revision=rid,pose=pose,title=title,status=status,parts=sorted(set(contact+[part])),
                supportHullMm=boundary_world,pointsMm=[boundary_world[index],boundary_world[(index+1)%len(boundary)]],pullPointMm=wp.tolist(),
                massKg=total.tolist(),gravityMomentNm=float(moment),appliedMomentNm=float(applied),tipMarginNm=margin,tipFactor=float(moment/applied),
                tugN=tug,minFrictionRequired=required,frictionLowerBound=friction,contacts=sorted(contact),massInputs=sources,
                assumptions=['Rigid assembly on a horizontal planar support; gravity is opposite the supplied upward normal.',
                             'The pull can point in any horizontal direction. Each tipping edge uses the least restoring mass and center allowed by the inputs.',
                             'A component without explicit center bounds uses its uniform-density solid centroid. Verify actual mass distribution, friction and compliance on the assembled product.'])
    if friction is not None:result['frictionBasis']=basis
    return result


@kernel_log.watched('stability check',project='pid',revision='data.revision')
def run_checks(db,pid,data):
    model=native_model(db,pid,data.get('revision'))
    if 'poses' in data:
        if data['poses']!='all' or 'pose' in data:raise ValueError('Choose a single pose or poses="all".')
        rid,doc,_,_=model
        poses=list(project_positions.stations(joint_model.axes(doc))) or ['riding']
    else:poses=[data.get('pose','riding')]
    # All checks are completed before receipts are published. A failing input never
    # returns a partial set of apparently verified operating positions.
    reports=[];requests=[]
    for pose in poses:
        request=dict(data,pose=pose);request.pop('poses',None)
        reports.append(solve(db,pid,request,model));requests.append(request)
    root=cad.review_folder(pid,reports[0]['revision'])/'stability'
    root.mkdir(parents=True,exist_ok=True)
    for result,request in zip(reports,requests):
        path=root/(hashlib.sha256(cad.encode(request)).hexdigest()[:20]+'.json')
        with tempfile.NamedTemporaryFile('wb',dir=root,delete=False) as t:t.write(cad.encode(result));stage=Path(t.name)
        stage.replace(path)
    return dict(checks=reports) if 'poses' in data else reports[0]


if __name__=='__main__':
    with projects.database() as db:print(json.dumps(run_checks(db,sys.argv[1],json.load(sys.stdin)),allow_nan=False))
