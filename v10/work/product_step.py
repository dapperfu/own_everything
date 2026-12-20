"""Inspect a public supplier STEP in its own coordinate system and label exact kernel measurements."""
from pathlib import Path
import sys
import cadquery as cq
import numpy as np
import kernel_log


@kernel_log.watched('import')
def inspect(file,preview):
    try:solid=cq.importers.importStep(str(file)).val()
    except Exception as exc:
        kernel_log.attach(exc,shapes=dict(step=file));raise
    if not solid or not solid.isValid() or not solid.Solids():
        if not solid or not solid.Solids():raise ValueError('The STEP contains no valid solid.')          # (a file of surfaces only)
        raise kernel_log.attach(kernel_log.geometry_failure('The STEP contains no valid solid.','import'),shapes=dict(step=file))
    box=solid.BoundingBox()
    measures={k:round(v,8) for k,v in zip(('bounds.X','bounds.Y','bounds.Z'),(box.xlen,box.ylen,box.zlen))}
    cylinder_data=set()
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    for face in solid.Faces():
        if face.geomType()!='CYLINDER':continue
        cyl=BRepAdaptor_Surface(face.wrapped).Cylinder()
        axis=np.array(cyl.Axis().Direction().Coord())
        # Rotate the actual trimmed face into an axial frame. Vertex-only ranges can miss curved extrema.
        rotation=np.cross(axis,[0.,0.,1.])
        aligned=face
        if np.linalg.norm(rotation)>1e-10:
            angle=float(np.degrees(np.arccos(np.clip(axis[2],-1,1))))
            aligned=face.rotate((0,0,0),tuple(rotation),angle)
        cylinder_data.add((round(2*cyl.Radius(),8),round(aligned.BoundingBox().zlen,8)))
    for i,(diameter,length) in enumerate(sorted(cylinder_data)[:120],1):
        measures[f'cylinder.{i}.diameter']=diameter
        measures[f'cylinder.{i}.axialExtent']=length
    maximum=max(box.xlen,box.ylen,box.zlen)
    verts,tris=solid.tessellate(max(.01,maximum/400),.3)
    if not tris or len(tris)>400000:raise ValueError('Choose a single component STEP for a bounded preview.')
    sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'page'))
    from assembly_pdf import illustration,bounds_frame
    mesh={'part':(np.array([v.toTuple() for v in verts]),np.asarray(tris),np.array([153,174,183]))}
    frame=bounds_frame(mesh,['part'],max(.02,maximum*.02))
    op=dict(camera=[34,24],ids=[],context=[],frame=frame,mode='overview',materialView=True)
    view=illustration(mesh,op,['part'],frame,size=(960,680),up_axis='Z')
    view.save(preview,'JPEG',quality=84)
    return dict(format='STEP solid',pages=1,visual=True,text='',solids=len(solid.Solids()),volumeMm3=round(solid.Volume(),8),measurementsMm=measures)
