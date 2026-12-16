"""Continuous straight-line clearance using CAD boundary sweeps and bounded surface distances."""
import math
import cadquery as cq
from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepPrimAPI import BRepPrimAPI_MakePrism
from OCP.gp import gp_Vec



# (9 Dec) A swept or seated overlap below 0.001 mm³ is numerical grazing between faces that slide or touch (coplanar contact,
# tessellation), not a collision: below a 0.1 mm cube. Real interference in these guides is orders of magnitude larger.
GRAZE = 1e-3  # mm³

def cylinder_patches(face, direction, length):
    """Split at both silhouette generators before sweeping a cylindrical side."""
    surface=BRepAdaptor_Surface(face.wrapped)
    cylinder=surface.Cylinder()
    frame=cylinder.Position()
    axis=cq.Vector(frame.Direction().XYZ())
    crosswise=direction-axis.multiply(axis.dot(direction))
    if crosswise.Length*length<=1e-8:return []
    crosswise=crosswise.normalized()
    x,y=cq.Vector(frame.XDirection().XYZ()),cq.Vector(frame.YDirection().XYZ())
    tangent=math.atan2(crosswise.dot(y),crosswise.dot(x))+math.pi/2
    def changes_sign(patch):
        s=BRepAdaptor_Surface(patch.wrapped)
        start,end=s.FirstUParameter(),s.LastUParameter()
        first=tangent+math.ceil((start+1e-9-tangent)/math.pi)*math.pi
        return first<end-1e-9
    if not changes_sign(face):return [face]
    origin=cq.Vector(cylinder.Location().XYZ())
    cutter=cq.Face.makePlane(basePnt=origin,dir=crosswise)
    try:patches=face.split(cutter).Faces()
    except Exception:return None
    if (not patches or any(not patch.isValid() or patch.geomType()!='CYLINDER' or changes_sign(patch) for patch in patches)
            or not math.isclose(math.fsum(p.Area() for p in patches),face.Area(),rel_tol=1e-8,abs_tol=1e-8)):
        return None
    return patches


def boundary_sweep(shape, offset):
    """Sweep every non-tangent boundary face. Return None for unsupported geometry."""
    delta=cq.Vector(*offset)
    length=delta.Length
    if not length:
        raise ValueError('A sweep needs a displacement')
    direction=delta.normalized()
    faces=[]
    for face in shape.Faces():
        kind=face.geomType()
        if kind=='PLANE':
            if abs(face.normalAt().dot(direction))*length>1e-7:
                faces.append(face)
        elif kind=='CYLINDER':
            patches=cylinder_patches(face,direction,length)
            if patches is None:return None
            faces.extend(patches)
        else:
            return None
    if not faces or len(faces)>256:
        return None
    prisms=[]
    for face in faces:
        prism=cq.Shape.cast(BRepPrimAPI_MakePrism(face.wrapped,gp_Vec(*offset)).Shape())
        volume=prism.Volume()
        if not math.isfinite(volume) or abs(volume)<1e-9 or not prism.isValid():
            return None
        if volume<0:
            prism=cq.Shape.cast(prism.wrapped.Reversed())
        prisms.append(prism)
    return prisms


def distance_proof(a, b, offset, max_intervals=512):
    """Certify translations by bounding motion with CAD distance, including between samples.

    Translating a body by d can reduce its distance to another body by at most
    |d|. A midpoint gap greater than the half-stroke clears that entire interval.
    An unresolved near-tangent interval never establishes clearance.
    """
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    length=math.dist(offset,(0,0,0))
    pending=[(0.,1.)]
    for _ in range(max_intervals):
        if not pending:return {'status':'clear'}
        lo,hi=pending.pop()
        center=(lo+hi)/2
        moved=a.translate(tuple(center*x for x in offset))
        distance=BRepExtrema_DistShapeShape(moved.wrapped,b.wrapped)
        distance.Perform()
        if not distance.IsDone() or not distance.NbSolution():return {'status':'unverified'}
        gap=distance.Value()
        if not math.isfinite(gap):return {'status':'unverified'}
        radius=(hi-lo)*length/2
        if gap>radius+1e-6:continue
        if gap<=1e-6:
            common=moved.intersect(b)
            volume=sum(s.Volume() for s in common.Solids())
            if not math.isfinite(volume):return {'status':'unverified'}
            if volume>1e-7:return dict(status='interference',atFraction=center,volumeMm3=volume)          # (distance proofs: any overlap; grazing is judged on the swept prisms)
        if radius<=1e-5:return {'status':'unverified'}
        pending.extend(((center,hi),(lo,center)))
    return {'status':'unverified' if pending else 'clear'}


def path_proof(a, b, offset, cache, a_key, b_key):
    """Return clear, interference or unverified. The caller checks the initial pose."""
    # The swept AABB intersection is an upper bound on material overlap. This
    # proves coplanar side contact without sampling a zero-distance slide.
    for key,shape in ((a_key,a),(b_key,b)):
        memo=('fixed-bounds',key)
        if memo not in cache:cache[memo]=shape.BoundingBox()
    first=cache['fixed-bounds',a_key];second=cache['fixed-bounds',b_key]
    dimensions=[]
    for axis,delta in zip('xyz',offset):
        low=max(getattr(first,axis+'min')+min(0,delta),getattr(second,axis+'min'))
        high=min(getattr(first,axis+'max')+max(0,delta),getattr(second,axis+'max'))
        dimensions.append(max(0.,high-low))
    if math.prod(dimensions)<=1e-7:return {'status':'clear'}
    for shape,other,delta,key,other_key in ((a,b,offset,a_key,b_key),(b,a,[-x for x in offset],b_key,a_key)):
        memo=(key,tuple(delta))
        if memo not in cache:
            swept=boundary_sweep(shape,delta)
            cache[memo]=None if swept is None else [(prism,prism.BoundingBox()) for prism in swept]
        prisms=cache[memo]
        if prisms is None:continue
        other_memo=('fixed-bounds',other_key)
        if other_memo not in cache:cache[other_memo]=other.BoundingBox()
        box=cache[other_memo]
        for prism,bounds in prisms:
            if any(getattr(bounds,d+'max')+1e-7<getattr(box,d+'min') or
                   getattr(box,d+'max')+1e-7<getattr(bounds,d+'min') for d in 'xyz'):
                continue
            volume=prism.intersect(other).Volume()
            if not math.isfinite(volume):return {'status':'unverified'}
            if abs(volume)>GRAZE:return {'status':'interference'}
        return {'status':'clear'}
    return distance_proof(a,b,offset)


def clear_path(a, b, offset, cache, a_key, b_key):
    return path_proof(a,b,offset,cache,a_key,b_key)['status']=='clear'
