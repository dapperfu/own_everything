"""Measure the portion of a native conical cut that survives in the finished component."""
import math

import cadquery as cq
from OCP.BRepAdaptor import BRepAdaptor_Surface


def finished_cone(shape, args, mouth_z):
    x,y=args['x'],args['y']
    radius,depth=args['diameter']/2,args['depth']
    sign=1 if args.get('top',True) else -1
    apex=mouth_z-sign*radius
    zlo,zhi=sorted((mouth_z,mouth_z-sign*depth))
    tol=1e-5
    faces=[]
    for face in shape.Faces():
        if face.geomType()!='CONE':continue
        cone=BRepAdaptor_Surface(face.wrapped).Cone()
        cx,cy,cz=cone.Apex().Coord()
        if math.hypot(cx-x,cy-y)>tol or abs(cz-apex)>tol:continue
        if abs(abs(cone.Axis().Direction().Z())-1)>1e-9 or abs(abs(cone.SemiAngle())-math.pi/4)>1e-8:continue
        bounds=face.BoundingBox()
        if bounds.zmin>=zhi-tol or bounds.zmax<=zlo+tol:continue
        point=max((e.positionAt(.5) for e in face.Edges()),key=lambda p:math.hypot(p.x-x,p.y-y))
        if face.normalAt(point).dot(cq.Vector(point.x-x,point.y-y,0))>=0:
            continue  # An external taper on the same axis is a different surface.
        # Coaxial cuts at the same slope can share an unbroken final face.
        if bounds.zmin<zlo-tol or bounds.zmax>zhi+tol:
            pad=radius+1
            slab=cq.Solid.makeBox(2*pad,2*pad,zhi-zlo,(x-pad,y-pad,zlo))
            faces.extend(face.intersect(slab).Faces())
        else:
            faces.append(face)
    if not faces:return None
    low=min(f.BoundingBox().zmin for f in faces)
    high=max(f.BoundingBox().zmax for f in faces)
    outer_z,inner_z=(high,low) if sign>0 else (low,high)
    outer,inner=abs(outer_z-apex),abs(inner_z-apex)
    complete_area=math.pi*(outer+inner)*math.hypot(outer-inner,high-low)
    full_band=math.isclose(sum(f.Area() for f in faces),complete_area,abs_tol=1e-7,rel_tol=1e-6)
    if full_band and abs(outer-radius)<=tol:
        return {'kind':'seat','diameter':2*outer,'height':high-low}
    edges=[e for f in faces for e in f.Edges()]
    rim=[e for e in edges if e.geomType()=='CIRCLE' and max(abs(e.BoundingBox().zmin-outer_z),abs(e.BoundingBox().zmax-outer_z))<=tol]
    # The midpoint of a surviving rim arc is on the solid. A face centroid can
    # sit inside the theoretical cone, well away from its actual trimmed face.
    witness=max(rim or edges,key=lambda e:e.Length()).positionAt(.5).toTuple()
    rim_complete=math.isclose(sum(e.Length() for e in rim),2*math.pi*outer,abs_tol=1e-6,rel_tol=1e-6)
    kind='recess' if full_band else ('interrupted' if rim_complete else 'edge')
    return {'kind':kind,'diameter':2*outer,'height':high-low,'witness':witness}
