"""Intersect a rectangular optical field with the positioned native CAD at one station."""
import json
import math
import sys

import cadquery as cq
import numpy as np

import cad_history
import joint_model
import kernel_log
import project_positions
import projects
from feature_cad import make,placed_solid


def unit(value):
    vector=np.asarray(project_positions.vector(value))
    if abs(np.linalg.norm(vector)-1)>1e-6:
        raise ValueError('Specify a unit direction.')
    return vector


def field_geometry(origin,direction,right,angles,plane_point,normal):
    horizontal,vertical=angles
    if any(type(a) not in (int,float) or not math.isfinite(a) or not 0<a<180 for a in angles):
        raise ValueError('Both full angles must lie strictly between 0 and 180 degrees.')
    if abs(right@direction)>1e-6:
        raise ValueError('The horizontal axis must be perpendicular to the optical axis.')
    up=np.cross(right,direction)
    half_x,half_y=(math.tan(math.radians(a/2)) for a in (horizontal,vertical))
    numerator=normal@(plane_point-origin)
    def reach(ray):
        denom=normal@ray
        if abs(denom)<1e-10 or numerator/denom<=1e-6:
            raise ValueError('The target plane must intersect every corner ray in front of the sensor.')
        return numerator/denom
    depth=reach(direction);corners=[]
    for x,y in ((-1,-1),(1,-1),(1,1),(-1,1)):
        ray=direction+right*(x*half_x)+up*(y*half_y)
        corners.append(origin+ray*reach(ray))
    def face(points):
        wire=cq.Wire.makePolygon([cq.Vector(*p) for p in points],close=True)
        return cq.Face.makeFromWires(wire)
    faces=[face(corners)]+[face([origin,corners[(i+1)%4],corners[i]]) for i in range(4)]
    solid=cq.Solid.makeSolid(cq.Shell.makeShell(faces))
    if solid.Volume()<0:solid=cq.Solid(solid.wrapped.Reversed())
    if not solid.isValid() or solid.Volume()<=1e-7:
        message='The optical field did not form a valid finite volume.'
        if solid.isValid():raise ValueError(message)          # (no volume: the field asked for is flat)
        raise kernel_log.attach(kernel_log.geometry_failure(message,'validity check'),shapes=dict(field=solid))
    return solid,corners,depth


def check(db,pid,request,local_shapes=None):
    rid=request.get('revision')
    if type(rid) is not int or rid<1:raise ValueError('Choose a saved project revision.')
    _,doc=cad_history.rev(db,pid,rid);parts=doc['parts']
    pose=request.get('pose','riding');sensor=request.get('sensor')
    title=projects.clean(request.get('name'),100,'a name for this field check')
    if sensor not in parts or not parts[sensor].get('tip'):raise ValueError('Choose a native component for the optical frame.')
    excluded=request.get('excluded',[]);skip=set()
    if not isinstance(excluded,list):raise ValueError('List each optical exclusion and its reason.')
    for item in excluded:
        if not isinstance(item,dict) or set(item)!={'part','reason'} or item['part'] not in parts or item['part'] in skip:
            raise ValueError('Identify a distinct project component and its optical exclusion reason.')
        projects.clean(item['reason'],400,'the reason to omit this solid');skip.add(item['part'])
    plane=request.get('targetPlane')
    if not isinstance(plane,dict) or set(plane)-{'part','normal','pointMm'}:
        raise ValueError('Give the target plane point and unit normal, optionally in a named part frame.')
    receiver=plane.get('part')
    if receiver is not None and (receiver not in parts or not parts[receiver].get('tip')):
        raise ValueError('The target plane needs an existing native component frame.')
    if (cad_history.review_folder(pid,rid)/'riding.json.gz').is_file():
        raise ValueError('A reviewed mesh alone cannot prove an optical clearance.')
    keys=sorted(set(parts)-skip)
    if not keys or any(not parts[k].get('tip') for k in keys):
        raise ValueError('Every included component must have a native solid.')
    resolved=project_positions.resolved(cad_history,doc,sorted(set(keys)|{sensor}|({receiver} if receiver else set())),pose)
    frame=np.array(resolved[sensor]['frame'])
    origin=frame[:3,:3]@project_positions.vector(request.get('originMm'))+frame[:3,3]
    direction=frame[:3,:3]@unit(request.get('direction'))
    right=frame[:3,:3]@unit(request.get('right'))
    point=np.array(project_positions.vector(plane.get('pointMm')));normal=unit(plane.get('normal'))
    if receiver:
        target=np.array(resolved[receiver]['frame'])
        normal=target[:3,:3]@normal;point=target[:3,:3]@point+target[:3,3]
    angles=[request.get('horizontalDeg'),request.get('verticalDeg')]
    field,corners,depth=field_geometry(origin,direction,right,angles,point,normal)
    envelope=field.BoundingBox();hits=[]
    if local_shapes is None:local_shapes={}
    for key in keys:
        model=resolved[key];features=model['features'][:model['tip']]
        signature=cad_history.encode(features)
        if signature not in local_shapes:local_shapes[signature]=make(dict(model,frame=project_positions.IDENTITY),part=key)
        shape=placed_solid(local_shapes[signature],model['frame']);b=shape.BoundingBox()
        if any(getattr(b,a+'max')<getattr(envelope,a+'min')-1e-7 or getattr(b,a+'min')>getattr(envelope,a+'max')+1e-7 for a in 'xyz'):continue
        common=shape.intersect(field)
        if not common.isValid():
            raise kernel_log.attach(kernel_log.geometry_failure('The intersection could not be verified for '+key+'.','boolean common','invalid',
                                                               'The intersection could not be verified.'),part=key,shapes=dict(part=shape,field=field))
        volume=abs(common.Volume())
        if volume>1e-7:hits.append(dict(part=key,volumeMm3=volume,centerMm=list(common.Center().toTuple())))
    return dict(kind='field-of-view',title=title,revision=rid,pose=pose,sensor=sensor,parts=list(dict.fromkeys([sensor]+[h['part'] for h in hits])),
                status='obstructed' if hits else 'clear',horizontalDeg=angles[0],verticalDeg=angles[1],originMm=origin.tolist(),
                opticalFrame={k:request[k] for k in ('originMm','direction','right')},targetFrame=plane,
                targetCornersMm=[p.tolist() for p in corners],targetPlane=dict(pointMm=point.tolist(),normal=normal.tolist(),part=receiver),
                depthMm=float(depth),checkedParts=len(keys),excluded=excluded,obstructions=hits)


@kernel_log.watched('field of view',project='pid',revision='request.revision')
def evaluate(db,pid,request):
    if 'poses' not in request:return check(db,pid,request)
    rid=request.get('revision')
    if type(rid) is not int or rid<1:raise ValueError('Choose a saved project revision.')
    if 'pose' in request:raise ValueError('Choose one pose or a set of poses.')
    _,doc=cad_history.rev(db,pid,rid)
    supported=list(project_positions.stations(joint_model.axes(doc))) or ['riding']
    poses=supported if request['poses']=='all' else request['poses']
    if not isinstance(poses,list) or not poses or any(p not in supported for p in poses) or len(poses)!=len(set(poses)):
        raise ValueError('Choose distinct saved operating positions, or all.')
    cache={}
    return {'checks':[check(db,pid,dict(request,pose=pose),cache) for pose in poses]}


if __name__=='__main__':
    with projects.database() as db:
        print(json.dumps(evaluate(db,sys.argv[1],json.load(sys.stdin)),allow_nan=False))
