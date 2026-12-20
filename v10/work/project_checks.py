"""Measure geometry and applied moments between two points in one saved project pose."""
import gzip
import hashlib
import json
import math
from pathlib import Path
import cad_history as cad
import joint_model
import project_positions as positions


def point(mesh, anchor):
    vertices=mesh['v']
    if not vertices:
        raise ValueError('The selected component has no geometry.')
    if anchor=='bounds-center':
        return [(min(axis)+max(axis))/2 for axis in zip(*vertices)]
    if isinstance(anchor,str) and anchor.startswith('vertex:') and anchor[7:].isdigit():
        i=int(anchor[7:])
        if i<len(vertices):
            return list(vertices[i])
    raise ValueError('Use bounds-center or vertex:<index> from this saved mesh.')


def calculate(db,pid,revision,first,second,force,pose='riding'):
    if type(revision) != int or revision<=0:
        raise ValueError('Choose an existing CAD revision.')
    if not isinstance(force,list) or len(force)!=3 or any(type(n) not in (int,float) or not math.isfinite(n) or abs(n)>1e12 for n in force):
        raise ValueError('Supply three finite force components in newtons.')
    scene={m['id']:m for m in json.loads(gzip.decompress(cad.project_scene(db,pid,revision,pose)))}
    anchors=[]
    for item in (first,second):
        if not isinstance(item,dict) or item.get('part') not in scene:
            raise ValueError('Choose two points in this revision of this project.')
        anchors.append(point(scene[item['part']],item.get('anchor')))
    r=[b-a for a,b in zip(*anchors)]
    moment=[(r[(i+1)%3]*force[(i+2)%3]-r[(i+2)%3]*force[(i+1)%3])/1000 for i in range(3)]
    return dict(revision=revision,pose=pose,parts=[first['part'],second['part']],anchors=[first['anchor'],second['anchor']],
                pointsMm=anchors,distanceMm=math.hypot(*r),forceN=force,momentNm=moment)


def surface_clearance(db,pid,revision,first,second,minimum,pose='riding'):
    if type(revision) is not int or revision<=0:
        raise ValueError('Choose an existing CAD revision.')
    if type(minimum) not in (int,float) or not math.isfinite(minimum) or minimum<0:
        raise ValueError('Specify a finite, non-negative required clearance in millimetres.')
    _,doc=cad.rev(db,pid,revision)
    keys=[first,second]
    if first==second or any(not isinstance(key,str) or key not in doc['parts'] for key in keys):
        raise ValueError('Select two distinct components from the same saved revision.')
    if pose=='folded' or (cad.review_folder(pid,revision)/'riding.json.gz').is_file():
        raise ValueError('This pose has no matching native surface definition. Check the original solids in the saved pose.')
    if any(not doc['parts'][key].get('tip') for key in keys):
        raise ValueError('The selected parts need native CAD solids for an exact clearance check.')
    components=positions.resolved(cad,doc,keys,pose)
    measurement=cad.kernel([components[key] for key in keys],surface_clearance=True,project=pid,revision=revision)
    gap=measurement['distanceMm']
    if measurement['overlapMm3']>0: status='interference'
    elif gap<1e-7: status='contact'
    elif gap+1e-7<minimum: status='below minimum'
    else: status='clear'
    result=dict(kind='surface-clearance',revision=revision,parts=keys,pose=pose,minimumMm=minimum,
                status=status,meetsMinimum=status!='interference' and gap+1e-7>=minimum,**measurement)
    db.execute('INSERT INTO cad_surface_check VALUES(?,?,?,?,?,?) '
               'ON CONFLICT(revision,first_part,second_part,pose) DO UPDATE SET '
               'signature=excluded.signature,result=excluded.result',
               (revision,*sorted(keys),pose,pose_signature(doc,keys,pose),cad.encode(result).decode()))
    return result


def solid_signature(components):
    # A sub-micron placement or radius change can disappear when its display mesh is rounded.
    return hashlib.sha256(json.dumps(components,sort_keys=True,separators=(',',':')).encode()).hexdigest()


def geometry_signature(parts,selected=None):
    """Hash authored CAD inputs, exact dependencies and saved meshes without recomputing trigonometry."""
    keys=sorted(parts if selected is None else selected)
    models=cad.resolve(parts,keys,source_frames=True)
    identity={k:dict(features=models[k]['features'],frames=models[k]['sourceFrames'],mesh=parts[k].get('mesh')) for k in keys}
    return 'g2:'+hashlib.sha256(cad.encode(identity)).hexdigest()


def pose_signature(doc,selected,pose):
    parts=doc['parts'];geometry=geometry_signature(parts,selected)
    if pose=='riding':return geometry
    axes=joint_model.axes(doc)          # (the same station records from joints or earlier adjustments: saved signatures stay valid)
    if pose not in positions.stations(axes):return None
    parents={k:(p.get('placement') or {}).get('parent') for k,p in parts.items()}
    return 'p1:'+hashlib.sha256(cad.encode([geometry,axes,parents,pose])).hexdigest()


def sequential_sum(values):
    # CPython through 3.11 accumulated floating-point transforms left to right.
    total=0
    for v in values:total+=v
    return total


def compensated_sum(values):
    # A matrix column of integers stayed integers in older CPython signatures.
    values=list(values)
    return sum(values) if all(type(v) is int for v in values) else math.fsum(values)


def evidence_current(db,pid,parts,row,keys,cache,*,rid=None,pose='riding'):
    if pose!='riding':
        if ('doc',rid) not in cache:cache['doc',rid]=cad.rev(db,pid,rid)[1]
        key=('posed',rid,tuple(sorted(keys)) if keys is not None else None,pose)
        if key not in cache:cache[key]=pose_signature(cache['doc',rid],keys,pose)
        return bool(cache[key]) and cache[key]==row['signature']
    selected=tuple(sorted(keys)) if keys is not None else None
    def signature(snapshot,revision):
        index=(revision,selected)
        if index not in cache:cache[index]=geometry_signature(snapshot,selected)
        return cache[index]
    check=row['signature']
    current=signature(parts,'current')
    if check.startswith('g2:'):return check==current
    rid=row['revision']
    if rid not in cache:cache[rid]=cad.rev(db,pid,rid)[1]['parts']
    prior=cache[rid]
    if current!=signature(prior,rid):return False
    # Receipts from older builders hashed evaluated transforms. Verify that
    # original digest against the recorded revision before it can carry forward.
    key=(rid,selected,'legacy',check)
    if key not in cache:
        native=selected if selected is not None else [k for k,p in prior.items() if p.get('tip')]
        for accumulation in (compensated_sum,sequential_sum,sum):
            resolved=cad.resolve(prior,native,transform_sum=accumulation)
            value=resolved if selected is not None else dict(native=resolved,meshes={k:p.get('mesh') for k,p in prior.items()})
            if solid_signature(value)==check:
                cache[key]=True;break
        else:cache[key]=False
    return cache[key]


def clearance_evidence(db,pid,rid,parts,key=None):
    """The latest required checks in this ancestry, with evidence bound to exact solids."""
    rows=db.execute(
        'WITH RECURSIVE history(id,parent) AS ('
        ' SELECT id,parent FROM cad_revision WHERE project=? AND id=?'
        ' UNION ALL SELECT r.id,r.parent FROM cad_revision r JOIN history h ON r.id=h.parent WHERE r.project=?) '
        'SELECT c.* FROM cad_surface_check c JOIN history h ON c.revision=h.id ORDER BY c.revision DESC',
        (pid,rid,pid))
    seen=set();cache={}
    for row in rows:
        a,b,pose=row['first_part'],row['second_part'],row['pose']
        pair=(a,b,pose)
        if pair in seen or a not in parts or b not in parts or (key is not None and key not in (a,b)):continue
        seen.add(pair)
        result=json.loads(row['result'])
        valid=evidence_current(db,pid,parts,row,[a,b],cache,rid=rid,pose=pose) and not (cad.review_folder(pid,rid)/(pose+'.json.gz')).is_file()
        yield pair, result, valid, row['revision']


def clearance_tasks(db,pid,rid,parts):
    """Use the last explicit requirement for a pair in this revision's own ancestry."""
    for pair,result,valid,_ in clearance_evidence(db,pid,rid,parts):
        a,b,pose=pair
        identity=hashlib.sha256(cad.encode(pair)).hexdigest()[:20]
        names=' / '.join(parts[key]['name'] for key in (a,b))
        threshold=result['minimumMm']
        if not valid:
            yield ('cad-clearance-'+identity,names,'Recheck surface clearance',
                   f'The saved geometry or pose changed. Recheck the {threshold:g} mm requirement on revision {rid}.')
        elif not result['meetsMinimum']:
            observed=(f"{result['overlapMm3']:.3f} mm³ of common material" if result['overlapMm3']
                      else f"a {result['distanceMm']:.3f} mm gap")
            yield ('cad-clearance-'+identity,names,'Review surface clearance',
                   f'The exact solids have {observed}. Required clearance is {threshold:g} mm.')



def motion_signature(parts):
    return geometry_signature(parts)


def motion_identity(result):
    basic=(result['pose'],result['purpose'],tuple(sorted(result['parts'])),tuple(sorted(result.get('removed',[]))),
            tuple(float(v) for v in result['offsetMm']))
    legs=result.get('waypointsMm',[])
    return basic+(tuple(tuple(float(v) for v in point) for point in legs),) if len(legs)>1 else basic


def adjustment_signature(doc):
    geometry=geometry_signature(doc['parts'])
    parents={k:(p.get('placement') or {}).get('parent') for k,p in doc['parts'].items()}
    return 'a1:'+hashlib.sha256(cad.encode([geometry,joint_model.axes(doc),parents])).hexdigest()


def adjustment_tasks(db,pid,rid,doc):
    axes=[a for a in joint_model.axes(doc) if a['kind']=='slide']
    if not axes:return
    rows=db.execute(
        'WITH RECURSIVE history(id,parent) AS (SELECT id,parent FROM cad_revision WHERE project=? AND id=? '
        'UNION ALL SELECT r.id,r.parent FROM cad_revision r JOIN history h ON r.id=h.parent WHERE r.project=?) '
        "SELECT c.* FROM cad_service_check c JOIN history h ON c.revision=h.id WHERE c.name LIKE ':adjustment:%' ORDER BY c.revision DESC",(pid,rid,pid))
    latest={}
    for row in rows:
        result=json.loads(row['result'])
        if result.get('kind')=='adjustment-travel':latest.setdefault(result['axis'],(row,result))
    signature=adjustment_signature(doc) if latest else None
    for axis in axes:
        key='cad-adjustment-'+axis['id'];name=axis['label']
        if axis['id'] not in latest:
            yield key,name,'Verify travel between settings','Check every adjacent slide setting with the other adjustments locked in each position.',None
            continue
        row,result=latest[axis['id']]
        replay=dict(sourceRevision=row['revision'],previousStatus=result['status'],operation=dict(mode='adjustment-travel',
                axis=axis['id'],releaseOffsetsMm=result['releaseOffsetsMm']))
        if row['signature']!=signature:
            yield key,name,'Recheck adjustment travel','The solid geometry, moving groups or operating stations changed after this check.',replay
        elif result['status']!='clear':
            blocked=[r for r in result['stations'] if r['status']!='clear'];first=blocked[0];issue=first['issues'][0]
            text=f"{len(blocked)} of {len(result['stations'])} paths need review. {first['pose']} → {first['targetPose']}: {issue['reason']}."
            if issue.get('moving') and issue.get('fixed'):text+=' '+issue['moving']+' / '+issue['fixed']+'.'
            yield key,name,'Verify adjustment travel',text,replay


def motion_tasks(db,pid,rid,parts,*,include_request=False):
    rows=db.execute(
        'WITH RECURSIVE history(id,parent) AS (SELECT id,parent FROM cad_revision WHERE project=? AND id=? '
        'UNION ALL SELECT r.id,r.parent FROM cad_revision r JOIN history h ON r.id=h.parent WHERE r.project=?) '
        'SELECT c.* FROM cad_service_check c JOIN history h ON c.revision=h.id ORDER BY c.revision DESC,c.rowid DESC',(pid,rid,pid))
    seen=set();cache={}
    for row in rows:
        name=row['name'];result=json.loads(row['result'])
        if result.get('kind')=='adjustment-travel':continue
        motion=motion_identity(result)
        if motion in seen:continue
        seen.add(motion)
        if not any(k in parts for k in result['parts']):continue
        key='cad-motion-'+hashlib.sha256(cad.encode(motion)).hexdigest()[:20]
        current=evidence_current(db,pid,parts,row,None,cache,rid=rid,pose=result['pose'])
        if current and result['verified']:
            continue
        required=set(result['parts']) | set(result.get('removed',[]))
        missing=sorted(required - parts.keys())
        request=None
        if missing:
            task='Update the service operation'
            detail='The saved operation refers to removed components: '+', '.join(missing)+'. Define its intended replacement.'
        else:
            if current:
                issue=result['issues'][0]
                task='Verify service travel'
                detail=(issue['reason']+' '+', '.join(issue[k] for k in ('moving','fixed') if k in issue)).strip()
            else:
                task='Recheck service travel'
                detail='The assembly changed after the recorded removal or motion check.'
            request=dict(name=name,moving=result['parts'],removed=result.get('removed',[]),
                         removalBasis=result.get('removalBasis',''),offsetMm=result['offsetMm'],purpose=result['purpose'])
            if result['pose']!='riding':request['pose']=result['pose']
            if 'waypointsMm' in result:request['waypointsMm']=result['waypointsMm']
        row_data=(key,name,task,detail)
        if include_request:
            repeat=dict(sourceRevision=row['revision'],previousStatus=result.get('status','clear' if result['verified'] else 'unverified'),operation=request) if request else None
            yield row_data+(repeat,)
        else:
            yield row_data


def saved_motion_request(db,pid,revision,key):
    if type(revision) is not int or revision < 1 or not isinstance(key,str) or not key.startswith(('cad-motion-','cad-adjustment-')):
        raise ValueError('Choose a saved service operation and revision.')
    _,doc=cad.rev(db,pid,revision)
    if key.startswith('cad-adjustment-'):
        for task,_,_,_,replay in adjustment_tasks(db,pid,revision,doc):
            if task==key and replay:return dict(replay['operation'],revision=revision)
        raise LookupError('No outstanding adjustment has a saved release path for this task.')
    for task,_,_,_,replay in motion_tasks(db,pid,revision,doc['parts'],include_request=True):
        if task!=key:continue
        if not replay:raise ValueError('The moving or removed parts changed. Define the intended service operation.')
        operation=dict(replay['operation'],revision=revision)
        existing=db.execute('SELECT result FROM cad_service_check WHERE revision=? AND name=?',(revision,operation['name'])).fetchone()
        if existing:
            prior=json.loads(existing[0])
            requested=dict(operation,parts=operation['moving'],pose=operation.get('pose','riding'))
            if motion_identity(prior)!=motion_identity(requested):
                operation['name']=operation['name'][:77]+' · '+key.removeprefix('cad-motion-')
        return operation
    raise LookupError('This service operation has no outstanding check on this revision.')


def rerun_motion(pid,revision,key):
    import subprocess
    try:
        run=subprocess.run([cad.cad_python(),str(Path(__file__).with_name('project_motion.py')),pid,'recheck'],
                           input=cad.encode(dict(revision=revision,task=key)),capture_output=True,timeout=420)
    except subprocess.TimeoutExpired as exc:
        raise ValueError('The service check exceeded its time limit.') from exc
    if run.returncode:
        lines=run.stderr.decode(errors='replace').strip().splitlines()
        raise ValueError(lines[-1].partition(': ')[-1][:400] if lines else 'The service check could not run.')
    return json.loads(run.stdout)
