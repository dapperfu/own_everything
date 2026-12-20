"""Small-strain isotropic elasticity on one native solid, with opposing or adjacent planar boundary faces."""
import hashlib
import json
import math
import os
from pathlib import Path
import sys
import tempfile
from urllib.parse import urlsplit

import gmsh
import numpy as np
from scipy.sparse.linalg import spsolve
from skfem import Basis, ElementTetP2, ElementVector, FacetBasis, LinearForm, MeshTet
from skfem.helpers import sym_grad
from skfem.models.elasticity import linear_elasticity, linear_stress

import cad_history as cad
import kernel_log
import projects
from feature_cad import make
from project_analysis import AXES, selected_face
from project_studies import folder
from stress_section import section_result


def volume_mesh(shape, size):
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'component.brep'
        shape.exportBrep(str(path))
        gmsh.initialize([],readConfigFiles=False)
        try:
            gmsh.option.setNumber('General.Terminal',0)
            gmsh.option.setNumber('General.NumThreads',1)
            gmsh.option.setNumber('Mesh.MeshSizeMax',size)
            gmsh.option.setNumber('Mesh.MeshSizeMin',size*.5)
            gmsh.option.setNumber('Mesh.MeshSizeFromCurvature',15)
            gmsh.model.add('component')
            gmsh.model.occ.importShapes(str(path))
            gmsh.model.occ.synchronize()
            if len(gmsh.model.getEntities(3))!=1:          # (the part comes as one valid solid: a read that changes that is the mesher's)
                raise kernel_log.attach(kernel_log.geometry_failure('A component study requires one closed solid.','import'),shapes=dict(part=shape))
            gmsh.model.mesh.generate(3)
            tags,xyz,_=gmsh.model.mesh.getNodes()
            _,tet_nodes=gmsh.model.mesh.getElementsByType(4)
            if not len(tet_nodes):
                raise kernel_log.attach(kernel_log.geometry_failure('No linear geometry tetrahedra in the CAD mesh.','meshing','empty'),shapes=dict(part=shape))
            tags=np.asarray(tags)
            ordering=np.argsort(tags)
            iv=ordering[np.searchsorted(tags[ordering],tet_nodes)].reshape(-1,4)
            used,ix=np.unique(iv,return_inverse=True)
            points=np.asarray(xyz).reshape(-1,3)[used]
            cells=ix.reshape(-1,4)
            return MeshTet(points.T.copy(),cells.T.copy())
        finally:
            gmsh.finalize()


def boundary(mesh, face):
    normal=AXES[face]
    coords=normal @ mesh.p
    outside=mesh.boundary_facets()
    facets=outside[np.all(np.isclose(coords[mesh.facets[:,outside]],coords.max(),atol=2e-5,rtol=0),axis=0)]
    if not len(facets):raise ValueError(f'No external mesh face on {face}.')
    return facets


def solve_mesh(shape, size, fixed, load, fixed_area, load_area, E, nu):
    mesh=volume_mesh(shape,size)
    element=ElementVector(ElementTetP2())
    basis=Basis(mesh,element,intorder=2)
    if basis.N>95000:raise ValueError('The refined component exceeds the local solver size limit.')
    fixed_ids=boundary(mesh,fixed)
    loaded=FacetBasis(mesh,element,facets=boundary(mesh,load['face']),intorder=2)
    clamped=FacetBasis(mesh,element,facets=fixed_ids,intorder=2)
    area=loaded.dx.sum()
    if abs(area-load_area)>load_area*.02 or abs(clamped.dx.sum()-fixed_area)>fixed_area*.02:
        raise ValueError('The mesh and CAD face areas disagree by more than 2 percent.')
    force=np.asarray(load['force'])
    lam=E*nu/((1+nu)*(1-2*nu));mu=E/(2*(1+nu))

    @LinearForm
    def traction(v,w):
        return np.einsum('i,i...->...',force/area,v)

    rhs=traction.assemble(loaded)
    K=linear_elasticity(lam,mu).assemble(basis).tocsr()
    constrained=basis.get_dofs(facets=fixed_ids).flatten()
    free=np.setdiff1d(np.arange(basis.N),constrained)
    u=np.zeros(basis.N)
    u[free]=spsolve(K[free][:,free].tocsc(),rhs[free])
    if not np.isfinite(u).all():raise ValueError('The elastic solution is singular.')
    reaction=np.zeros_like(rhs)
    reaction[constrained]=(K@u-rhs)[constrained]
    components=basis.split_indices()
    r=np.array([reaction[i] for i in components]).T
    f=np.array([rhs[i] for i in components]).T
    points=basis.doflocs[:,components[0]].T
    ref_point=points.mean(axis=0)
    residual_m=np.cross(points-ref_point,f+r).sum(axis=0)
    length=np.linalg.norm(np.ptp(points,axis=0))
    if (np.linalg.norm(r.sum(axis=0)+force)>np.linalg.norm(force)*1.e-6
            or np.linalg.norm(residual_m)>length*np.linalg.norm(force)*1.e-6):
        raise ValueError('Force or moment balance failed for this component mesh.')
    stress=linear_stress(lam,mu)(sym_grad(basis.interpolate(u)))
    dev=stress - np.einsum('ii...->...',stress)[None,None,:,:]*np.eye(3)[:,:,None,None]/3.
    vm=np.sqrt(1.5*np.einsum('ij...,ij...->...',dev,dev))
    peak=np.unravel_index(np.argmax(vm),vm.shape)
    volume=basis.dx.sum(axis=1)
    if abs(volume.sum()-shape.Volume())>.02*shape.Volume():
        raise ValueError('Tetrahedral mesh volume differs from CAD by more than 2 percent.')
    outside=mesh.boundary_facets()
    triangles=mesh.facets[:,outside].T.copy()
    surface=mesh.p.T[triangles]
    owners=mesh.t[:,mesh.f2t[0,outside]].T
    inward=mesh.p.T[owners].mean(axis=1)-surface.mean(axis=1)
    normals=np.cross(surface[:,1]-surface[:,0],surface[:,2]-surface[:,0])
    reverse=np.einsum('ij,ij->i',normals,inward)>0
    triangles[reverse]=triangles[reverse][:,[0,2,1]]
    nodes,tri_indices=np.unique(triangles,return_inverse=True)
    smoothed=np.zeros(mesh.p.shape[1]);weights=np.zeros_like(smoothed)
    vm_volume=(vm*basis.dx).sum(axis=1)
    for indices in mesh.t:
        np.add.at(smoothed,indices,vm_volume);np.add.at(weights,indices,volume)
    displacements=np.stack([u[i] for i in components])
    mean_end=(np.asarray(loaded.interpolate(u))*loaded.dx[None,:,:]).sum(axis=(1,2))/area
    def centroid(boundary):
        return (boundary.global_coordinates()*boundary.dx[None,:,:]).sum(axis=(1,2))/boundary.dx.sum()
    section=section_result(mesh,basis.global_coordinates(),stress,centroid(clamped),centroid(loaded))
    stats=dict(meanLoadedAlongForceMm=float(mean_end@force/np.linalg.norm(force)),section=section,peakMPa=float(vm[peak]),displacementMm=float(np.linalg.norm(displacements,axis=0).max()),
               peakPointMm=basis.global_coordinates()[:,peak[0],peak[1]].tolist(),
               reactionN=r.sum(axis=0).tolist(),momentResidualNmm=residual_m.tolist(),
               tetrahedra=mesh.t.shape[1],degreesOfFreedom=int(basis.N),elementSizeMm=size)
    return stats, (mesh.p[:,nodes].T,tri_indices.reshape(-1,3),(smoothed[nodes]/weights[nodes]))


def material(data):
    E,nu=data.get('modulusMPa'),data.get('poisson')
    if type(E) not in (int,float) or not math.isfinite(E) or not 0<E<=2_000_000:
        raise ValueError('Supply Young’s modulus in MPa from the material specification.')
    if type(nu) not in (int,float) or not math.isfinite(nu) or not -1<nu<.495:
        raise ValueError('Supply Poisson’s ratio for a compressible isotropic solid.')
    source=projects.clean(data.get('materialSource'),1200,'the source for the material properties')
    if urlsplit(source).scheme!='https' or not urlsplit(source).hostname:raise ValueError('Provide the public HTTPS material source.')
    return E,nu,source


def code_version():
    """What a study's result depends on besides its inputs: this solver, its section reading and the CAD engine that
    makes the solid it meshes (another engine solves it again)."""
    import cad_engine
    return hashlib.sha256(Path(__file__).read_bytes()+Path(__file__).with_name('stress_section.py').read_bytes()+cad_engine.local_stamp().encode()).hexdigest()


@kernel_log.watched('stress study',project='pid',revision='data.revision',part='data.part')
def study(db,pid,data):
    if type(data.get('revision')) is not int or data['revision']<=0:raise ValueError('Choose a saved CAD revision.')
    rid,doc=cad.rev(db,pid,data['revision'])
    key=cad.identifier(data['part']);part=doc['parts'].get(key)
    if not part or not part.get('tip'):raise ValueError('The component needs a native solid in this revision.')
    name=projects.clean(data.get('case'),80,'the saved load case')
    loads=[x for x in part.get('loads',[]) if x['case']==name]
    if len(loads)!=1:raise ValueError('Save one resultant force on a named planar face for this component case.')
    load=loads[0];fixed=data['fixedFace']
    if 'contact' in load:raise ValueError('The selected patch supports a measured contact area and resultant. This single-part solver supports whole external planar faces only.')
    if 'face' not in load:raise ValueError('A point resultant can verify force and moment. The elastic solver requires a distributed load on an actual planar face.')
    if fixed not in AXES or fixed==load['face']:raise ValueError('Choose a distinct supported face.')
    E,nu,source=material(data)
    support_basis=projects.clean(data.get('supportBasis'),500,'the physical basis for the fixed face')
    definition=dict(project=pid,revision=rid,mesh=part['mesh'],part=key,name=name,fixedFace=fixed,loadedFace=load['face'],
                    modulusMPa=E,poisson=nu,materialSource=source,supportBasis=support_basis)
    ident=hashlib.sha256(cad.encode([definition,load,code_version()])).hexdigest()
    dest=folder(pid,rid)/ident;dest.mkdir(parents=True,exist_ok=True)
    result=dest/'result.json'
    with projects.guide_lock(result):
        if result.is_file():return json.loads(result.read_bytes())
        resolved=cad.resolve(doc['parts'],[key])[key];frame=np.array(resolved['frame'])
        shape=make(dict(resolved,frame=cad.IDENTITY),part=key)
        clamp=selected_face(shape,frame,dict(face=fixed,force=[0,0,0]))
        applied=selected_face(shape,frame,load)
        if not clamp or not applied:raise ValueError('Both boundaries must have actual planar faces at the stated local extreme.')
        b=shape.BoundingBox();dims=[b.xlen,b.ylen,b.zlen]
        size=min(max(dims)/8,min(dims)*1.20)
        if size<=0 or shape.Volume()/(size/1.6)**3>12000:
            raise ValueError('The required mesh exceeds the local component-study budget.')
        local_load=dict(load,force=(frame[:3,:3].T@applied['force']).tolist())
        coarse,_=solve_mesh(shape,size,fixed,local_load,clamp['area'],applied['area'],E,nu)
        fine,field=solve_mesh(shape,size/1.6,fixed,local_load,clamp['area'],applied['area'],E,nu)
        rotation=frame[:3,:3];origin=frame[:3,3]
        stress_delta=abs(coarse['peakMPa']-fine['peakMPa'])/max(fine['peakMPa'],1e-14)
        deflection_delta=abs(coarse['displacementMm']-fine['displacementMm'])/max(fine['displacementMm'],1e-14)
        section=fine['section']
        if section:
            section=dict(section,pointMm=(rotation@section['pointMm']+origin).tolist(),
                         normal=(rotation@section['normal']).tolist(),resultantN=(rotation@section['resultantN']).tolist())
        info=dict(definition,meanLoadedAlongForceMm=fine['meanLoadedAlongForceMm'],section=section,scope='Single component · linear static',id=ident,forceN=applied['force'],
                  peakMPa=fine['peakMPa'],displacementMm=fine['displacementMm'],
                  stressChange=stress_delta,displacementChange=deflection_delta,
                  converged=stress_delta<=.10 and deflection_delta<=.05,reactionN=(rotation@fine['reactionN']).tolist(),
                  supportPointMm=clamp['at'],loadPointMm=applied['at'],supportRingsMm=clamp['rings'],loadRingsMm=applied['rings'],
                  peakPointMm=(rotation@fine['peakPointMm']+origin).tolist(),meshes=[coarse,fine],
                  fieldMethod='Volume-weighted nodal von Mises; reported peak is the maximum sampled at quadrature points.')
        points,triangles,values=field
        geometry=dict(project=pid,revision=rid,part=key,id=ident,verticesMm=(points@rotation.T+origin).round(7).tolist(),
                      triangles=triangles.tolist(),vonMisesMPa=values.tolist(),maxMPa=fine['peakMPa'])
        for output,content in [(dest/'field.json',geometry),(result,info)]:
            with tempfile.NamedTemporaryFile('w',dir=dest,delete=False) as t:
                json.dump(content,t,separators=(',',':'),allow_nan=False);temp=Path(t.name)
            os.replace(temp,output)
        return info


if __name__=='__main__':
    with projects.database() as db:print(json.dumps(study(db,sys.argv[1],json.load(sys.stdin)),allow_nan=False))
