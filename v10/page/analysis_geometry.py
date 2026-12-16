"""Orthographic CAD profiles and boundaries of selected mesh facets, in model coordinates."""
import base64
from io import BytesIO

import numpy as np
from PIL import Image
from assembly_pdf import paint


def profile(meshes, right, down, toward):
    basis=np.asarray([right,down,toward],dtype=float)
    if not np.allclose(basis@basis.T,np.eye(3)):raise ValueError('Profile axes must be orthonormal.')
    visible=[(np.asarray(vertices)@basis.T,faces,color) for vertices,faces,color in meshes.values() if len(faces)]
    if not visible:return None
    low=np.min([v.min(axis=0) for v,_,_ in visible],axis=0)
    high=np.max([v.max(axis=0) for v,_,_ in visible],axis=0)
    w,h=320,123
    scale=min((w-55)/max(high[0]-low[0],.001),(h-50)/max(high[1]-low[1],.001))
    offset=np.array([w/2,h/2])-scale*(high+low)[:2]/2
    image=np.full((2*h,2*w,3),255,np.uint8)
    depth=np.full((2*h,2*w),-np.inf)
    owners=np.full((2*h,2*w),-1,np.int32)
    for i,(v,faces,color) in enumerate(visible):
        screen=v*scale
        screen[:,:2]+=offset
        intensity=float(np.clip(np.mean(color),55,235))*.42+100
        paint(image,depth,owners,i,2*screen,faces,np.full(3,intensity))
    rgba=np.dstack((image,np.where(owners>=0,255,0).astype(np.uint8)))
    stream=BytesIO();Image.fromarray(rgba).save(stream,format='PNG')
    return dict(image=base64.b64encode(stream.getvalue()).decode('ascii'),size=[w,h],
                right=list(right),down=list(down),scale=scale,offset=offset.tolist())
