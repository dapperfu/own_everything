"""Integrate quadratic-tetrahedron stress across the plane halfway between boundaries."""
import itertools
import numpy as np


def section_result(mesh, quadrature, stress, support_center, load_center):
    direction=load_center-support_center
    length=np.linalg.norm(direction)
    if length<1.e-9:return None
    normal=direction/length
    origin=(support_center+load_center)/2
    # Stable in-plane axes for ordering the vertices of each convex section.
    axis=np.eye(3)[np.argmin(np.abs(normal))]
    right=np.cross(normal,axis);right/=np.linalg.norm(right)
    up=np.cross(normal,right)
    cells=mesh.p.T[mesh.t.T]
    signed=(cells-origin)@normal
    tolerance=1.e-10*max(1.,np.ptp(mesh.p,axis=1).max())
    # Half-open convention counts a plane exactly on a shared face once.
    candidates=np.where((signed.min(axis=1)<=tolerance)&(signed.max(axis=1)>tolerance))[0]
    traction=np.zeros(3);area=0.
    for cell in candidates:
        corners=cells[cell];distances=signed[cell]
        points=list(corners[np.abs(distances)<=tolerance])
        for a,b in itertools.combinations(range(4),2):
            u,v=distances[a],distances[b]
            if min(u,v)<-tolerance and max(u,v)>tolerance:
                points.append(corners[a]+(corners[b]-corners[a])*u/(u-v))
        if len(points)<3:continue
        points=np.asarray(points);center=points.mean(axis=0)
        delta=points-center
        p=points[np.argsort(np.arctan2(delta@up,delta@right))]
        # P2 displacements on an affine tetrahedron give affine stresses.
        # Integrate each polygon triangle at its centroid, then evaluate the
        # affine stress just once at the combined area centroid.
        weights=np.linalg.norm(np.cross(p[1:-1]-p[0],p[2:]-p[0]),axis=1)*.5
        polygon_area=weights.sum()
        if polygon_area<=tolerance*tolerance:continue
        centroid=np.average((p[0]+p[1:-1]+p[2:])/3,axis=0,weights=weights)
        q=quadrature[:,cell,:]
        weights=np.linalg.solve((q[:,1:]-q[:,0,None]),centroid-q[:,0])
        interpolation=np.r_[1-weights.sum(),weights]
        tensor=stress[:,:,cell,:]@interpolation
        traction+=polygon_area*(tensor@normal)
        area+=polygon_area
    if not area:return None
    return dict(pointMm=origin.tolist(),normal=normal.tolist(),areaMm2=float(area),
                resultantN=traction.tolist(),meanNormalMPa=float(traction@normal/area))
