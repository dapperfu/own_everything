"""Positive material intersections across all physical occurrences and all saved stations."""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
from urllib.parse import urlencode

import cad_history as cad
import joint_model
import kernel_log
import project_positions as positions
import projects

VOLUME_RESOLUTION_MM3=1e-6


def output_file(pid,revision):
    import cad_engine          # (the overlaps come from the kernel: another engine measures again)
    version=hashlib.sha256(Path(__file__).read_bytes()+cad_engine.stamp().encode()).hexdigest()[:12]
    return cad.review_folder(pid,revision)/('installed-fit-'+version+'.json')


def read(pid,revision):
    path=output_file(pid,revision)
    return json.loads(path.read_bytes()) if path.is_file() else None


def outdated(pid,revision):
    """This revision was measured, but only by other code or another CAD engine: its findings no longer hold, the check runs again."""
    path=output_file(pid,revision)
    return not path.is_file() and any(path.parent.glob('installed-fit-*.json'))


@kernel_log.watched('installed fit',project='pid',revision='revision')
def measure(db,pid,revision):
    import cadquery as cq
    import numpy as np
    from OCP.gp import gp_Trsf
    from feature_cad import make
    if type(revision) is not int or revision<1:raise ValueError('Choose a saved CAD revision.')
    rid,doc=cad.rev(db,pid,revision);parts=doc['parts']
    poses=list(positions.stations(joint_model.axes(doc))) or ['riding']
    missing=[key for key,part in parts.items() if not part.get('tip')]
    result=dict(kind='installed-fit',revision=rid,poses=poses,parts=len(parts),pairsPerPose=len(parts)*(len(parts)-1)//2,
                volumeResolutionMm3=VOLUME_RESOLUTION_MM3,overlaps=[],unavailable=missing)
    if not parts or missing or (cad.review_folder(pid,rid)/'riding.json.gz').is_file():
        result.update(status='unavailable',reason='Every occurrence and selected position needs a native solid.')
        return result
    native=cad.resolve(parts,list(parts))
    shapes={key:make(value,part=key) for key,value in native.items()}
    volumes={};areas={};findings={};fits={};squeeze,designed=cad.squeeze,cad.designed
    for pose in poses:
        matrices=positions.transforms(doc,pose);entries=[]
        for key,original in shapes.items():
            shape=original;signature=()
            if key in matrices:
                matrix=np.array(matrices[key])[:3,:].ravel()
                transform=gp_Trsf();transform.SetValues(*matrix.tolist())
                shape=original.moved(cq.Location(transform))
                signature=tuple(matrix)
            box=shape.BoundingBox()
            entries.append((key,shape,signature,np.array([box.xmin,box.ymin,box.zmin]),np.array([box.xmax,box.ymax,box.zmax])))
        entries.sort(key=lambda item:item[3][0])
        for i,(a,first,apos,lo,hi) in enumerate(entries):
            for b,second,bpos,low,high in entries[i+1:]:
                if low[0]>=hi[0]:break
                common_box=np.minimum(hi,high)-np.maximum(lo,low)
                if np.any(common_box<=0) or np.prod(common_box)<=VOLUME_RESOLUTION_MM3:continue
                keys=tuple(sorted((a,b)))
                # Rigidly moving pairs have identical intersection volume. Preserve exact
                # transforms for independently moving parts, including compounded pivots.
                pose_key=() if apos==bpos else (apos,bpos) if a==keys[0] else (bpos,apos)
                identity=(keys,pose_key)
                if identity not in volumes:
                    given=dict(shapes=dict(first=first,second=second),inputs=dict(components={k:native[k] for k in (a,b)},pose=pose))
                    try:common=first.intersect(second)
                    except Exception as exc:
                        kernel_log.attach(exc,**given);raise
                    volume=abs(common.Volume())
                    if not np.isfinite(volume) or (volume>VOLUME_RESOLUTION_MM3 and not common.isValid()):
                        raise kernel_log.attach(kernel_log.geometry_failure('An exact intersection could not be verified for '+' / '.join(keys)+'.',
                                                                           'boolean common','not finite' if not np.isfinite(volume) else 'invalid',
                                                                           'An exact intersection could not be verified.'),**given)
                    volumes[identity]=volume
                    areas[identity]=abs(common.Area()) if volume>VOLUME_RESOLUTION_MM3 else 0.
                volume=volumes[identity]
                interference=squeeze(parts,*keys)
                if volume>VOLUME_RESOLUTION_MM3 and designed(volume,areas[identity],interference):
                    # (9 Dec) the snap or press fit declared on their mate: its own squeeze, reported apart
                    record=fits.setdefault(keys,dict(parts=list(keys),interferenceMm=interference,positions=[]))
                    record['positions'].append(dict(pose=pose,volumeMm3=volume,depthMm=round(2*volume/areas[identity],3)))
                    continue
                if volume>VOLUME_RESOLUTION_MM3:
                    record=findings.setdefault(keys,dict(parts=list(keys),positions=[]))
                    record['positions'].append(dict(pose=pose,volumeMm3=volume))
    result['overlaps']=list(findings.values())
    result['designedFits']=list(fits.values())
    result['status']='interference' if findings else 'clear'
    return result


def view_link(pid,revision,parts,pose):
    query={'rev':revision}
    if pose!='riding':query['pose']=pose
    return '/p/'+pid+'/?'+urlencode(query)+'#'+urlencode({'ws':'design','fitFirst':parts[0],'fitSecond':parts[1]})


def run(db,pid,revision):
    # Validate project ownership even when an existing proof is available.
    cad.rev(db,pid,revision)
    path=output_file(pid,revision);path.parent.mkdir(exist_ok=True,parents=True)
    with projects.guide_lock(path):
        result=read(pid,revision)
        if result is None:
            result=measure(db,pid,revision)
            for record in result['overlaps']:
                worst=max(record['positions'],key=lambda item:item['volumeMm3'])
                record['viewerUrl']=view_link(pid,revision,record['parts'],worst['pose'])
            with tempfile.NamedTemporaryFile('wb',dir=path.parent,delete=False) as out:
                out.write(cad.encode(result));stage=Path(out.name)
            stage.replace(path)
        return result


if __name__=='__main__':
    with projects.database() as db:print(json.dumps(run(db,sys.argv[1],int(sys.argv[2])),allow_nan=False))
