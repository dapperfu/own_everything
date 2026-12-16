"""Use the board's checked hinge kinematics for assembly poses."""
from functools import lru_cache
import numpy as np


@lru_cache(maxsize=1)
def hinge_open():
    import kin8
    import cad8_mid as mid
    kin8.set_lock(mid.LOCK_A, mid.LK['rel'], mid.LOCK_TWIST)
    matrices=kin8.poses({'hlock':1})
    return {body:matrices[body] for body in ('grip','hookl','hookr')}


def posed_meshes(meshes, parts):
    matrices=hinge_open()
    result=meshes.copy()
    for part in parts:
        key=part['id']
        matrix=matrices.get(part['body'])
        if matrix is None or key not in meshes:
            continue
        vertices,triangles,colour=meshes[key]
        result[key]=(vertices@matrix[:3,:3].T+matrix[:3,3],triangles,colour)
    return result


def posed_parts(parts):
    matrices=hinge_open()
    result=[]
    for part in parts:
        matrix=matrices.get(part['body'])
        if matrix is None:
            result.append(part)
            continue
        moved=dict(part,cg=(matrix[:3]@np.r_[part['cg'],1]).tolist())
        if 'm' in part:
            before=np.vstack((np.asarray(part['m']).reshape(3,4),[0,0,0,1]))
            moved['m']=(matrix[:3]@before).ravel().tolist()
        result.append(moved)
    return result
