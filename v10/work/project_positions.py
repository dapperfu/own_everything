"""Named operating stations for rigid slides and pivots, expressed in the assembled CAD frame."""
import itertools
import math
import re

import joint_model

ID = re.compile(r'^[a-z][a-z0-9_-]{0,39}$')
REF = 'riding'  # The existing URL for the authored assembly.
IDENTITY = [[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]


def number(value):
    if type(value) not in (int,float) or not math.isfinite(value) or abs(value)>1e6:
        raise ValueError('Use finite dimensions in mm or angles in degrees.')
    return value


def vector(value):
    if not isinstance(value,list) or len(value)!=3:
        raise ValueError('Supply a three-component vector.')
    return [number(n) for n in value]


def label(value):
    if not isinstance(value,str) or not value.strip() or len(value)>80:
        raise ValueError('Give each adjustment a short descriptive label.')
    return value.strip()


def validate(raw,parts):
    """Validate against this revision. The authored CAD is every axis at its reference station."""
    if not isinstance(raw,list) or len(raw)>6:
        raise ValueError('Supply at most six independent adjustments.')
    axes=[];seen=set()
    for a in raw:
        if not isinstance(a,dict) or set(a)-{'id','label','kind','axis','pivot','roots','stations','reference'}:
            raise ValueError('Unknown operating-adjustment field.')
        key=a.get('id');kind=a.get('kind')
        if not isinstance(key,str) or not ID.fullmatch(key) or key in seen or kind not in ('slide','pivot'):
            raise ValueError('Each adjustment needs a distinct ID and a slide or pivot kind.')
        roots=a.get('roots')
        if not isinstance(roots,list) or not roots or any(not isinstance(k,str) or k not in parts or not parts[k].get('tip') for k in roots) or len(set(roots))!=len(roots):
            raise ValueError('Supply distinct moving root component IDs with native geometry.')
        unit=vector(a.get('axis'));length=math.hypot(*unit)
        if abs(length-1)>1e-6:raise ValueError('The operating axis must be a unit vector in the authored assembly frame.')
        if kind=='slide' and 'pivot' in a:raise ValueError('A slide has no pivot point.')
        positions=a.get('stations')
        if not isinstance(positions,list) or not 2<=len(positions)<=32:
            raise ValueError('Specify between two and 32 ordered station values per axis.')
        positions=[number(v) for v in positions];reference=number(a.get('reference'))
        if reference not in positions or any(v>=w for v,w in zip(positions,positions[1:])):
            raise ValueError('Station values must increase and include the authored reference value.')
        res=dict(id=key,label=label(a.get('label')),kind=kind,axis=unit,roots=roots[:],stations=positions,reference=reference)
        if kind=='pivot':res['pivot']=vector(a.get('pivot'))
        axes.append(res);seen.add(key)
    if math.prod(len(a['stations']) for a in axes)>256:
        raise ValueError('At most 256 combined operating positions can be saved per revision.')
    return axes


def position_id(axes,values):
    return REF if all(v==a['reference'] for a,v in zip(axes,values)) else 'position-'+'-'.join(str(a['stations'].index(v)) for a,v in zip(axes,values))


def stations(axes):
    if not axes:return {}
    return {position_id(axes,values):values for values in itertools.product(*(a['stations'] for a in axes))}


def matmul(a,b):
    return [[math.fsum(a[i][k]*b[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def transform(matrix,p):
    return [math.fsum(row[k]*p[k] for k in range(3))+row[3] for row in matrix[:3]]


def movement(axis,value):
    amt=value-axis['reference'];u=axis['axis']
    if axis['kind']=='slide':
        return [row[:3]+[amt*u[i]] for i,row in enumerate(IDENTITY[:3])]+[IDENTITY[3]]
    x,y,z=u;c=math.cos(math.radians(amt));s=math.sin(math.radians(amt));d=1-c;p=axis['pivot']
    rotation=[[c+x*x*d,x*y*d-z*s,x*z*d+y*s],[x*y*d+z*s,c+y*y*d,y*z*d-x*s],[x*z*d-y*s,y*z*d+x*s,c+z*z*d]]
    return [row+[p[i]-sum(row[k]*p[k] for k in range(3))] for i,row in enumerate(rotation)]+[IDENTITY[3]]


def transforms(doc,pose):
    if pose==REF:return {}
    axes=joint_model.axes(doc)          # (a revision's joints, or its earlier adjustments: the same station records)
    values=stations(axes).get(pose)
    if values is None:raise ValueError('This revision has no requested operating position.')
    parts=doc['parts'];parents={k:(p.get('placement') or {}).get('parent') for k,p in parts.items()};result={}
    for axis,value in zip(axes,values):
        if value==axis['reference']:continue
        roots=set(axis['roots']);matrix=movement(axis,value)
        for k in parts:
            node=k;visited=set()
            while node and node not in roots:
                if node in visited:raise ValueError('Cyclic placement in adjustable project.')
                visited.add(node);node=parents.get(node)
            if node:result[k]=matmul(result[k],matrix) if k in result else matrix
    return result


def resolved(cad,doc,keys,pose):
    frames=transforms(doc,pose);models=cad.resolve(doc['parts'],keys)
    for k,m in models.items():
        if k in frames:m['frame']=matmul(frames[k],m['frame'])
    return models
