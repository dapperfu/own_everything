"""Replay a project's ordered solid features. Runs in the project's CadQuery environment.

Saved features without a plane or another 3D key take the original code paths unchanged. Features with
a plane, and the 3D kinds (pocket, revolve, sweep, shell, patterns, mirror, combine, script and edge-selected
fillets), are built by feature3d on any face or axis. Every feature appends what it made to a history:
its tools, through-axes and located marks, so patterns repeat it, fillets find its edges and drawings
dimension it."""
import json
import math
from pathlib import Path
import sys
import cadquery as cq
import numpy as np
from OCP.gp import gp_Trsf
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'model'))
import cadlib
import cad_history as cad
import feature_schema as schema
import kernel_log

BOOLEANS={'cut':'boolean cut','fuse':'boolean fuse','intersect':'boolean common'}


def broken(*shapes):
    """Whether a boolean was given a null or invalid solid: then the kernel made a bad solid before it, and the placement is not at fault."""
    try:return any(s is None or s.wrapped.IsNull() or not s.isValid() for s in shapes)
    except Exception:return False


def missed(message,op,*operands):
    """The error for a boolean that changed no material or split the part: the same ValueError, marked as the kernel's failure when an
    operand was broken (kernel_log.geometry_failure), else the placement's."""
    if broken(*operands):
        return kernel_log.attach(kernel_log.geometry_failure(message,BOOLEANS[op],'broken input'),shapes=dict(zip(('solid','tool'),operands)))
    return ValueError(message)


def positive(args,name):
    x=args[name]
    if type(x) not in (int,float) or not math.isfinite(x) or not 0<x<=100000:
        raise ValueError(f'{name} must be a positive length in mm.')
    return x


def apply_feature(solid,feature,history=None):
    """Apply one resolved feature. Callers that replay a tree pass one history list so later
    features can refer to earlier ones."""
    if history is None:history=[]
    if schema.is_new(feature):
        solid,entry=feature3d(solid,feature,history)
        history.append(entry)
        return solid
    f=feature['type'];a=feature['args'];entry=dict(type=f,op=None,items=[])
    if f=='block':
        solid=cq.Solid.makeBox(*(positive(a,k) for k in ('width','depth','height')))
    elif f=='cylinder':
        solid=cq.Solid.makeCylinder(positive(a,'diameter')/2,positive(a,'height'))
    elif f in ('profile','pad'):
        t=positive(a,'height');rings=a['rings']
        prism=cadlib._extrude_prof(cq.Workplane('XY'),rings[0],t)
        for ring in rings[1:]:
            cutter=cadlib._extrude_prof(cq.Workplane('XY'),ring,t+2).translate((0,0,-1))
            prism=prism.cut(cutter)
        if f=='profile':solid=prism
        else:
            bounds=solid.BoundingBox()
            prism=prism.translate((0,0,bounds.zmax if a['top'] else bounds.zmin-t))
            base=solid;before=solid.Volume();solid=solid.fuse(prism)
            if solid.Volume()<=before+1e-7 or len(solid.Solids())!=1:
                raise missed('The sketch pad must meet the selected end face and produce one connected solid.','fuse',base,prism)
            entry.update(op='fuse',items=[item('fuse',prism)])
    elif f in ('boss','counterbore'):
        # top selects the current extreme of the local solid along its Z axis.
        bounds=solid.BoundingBox()
        side=1 if a['top'] else -1
        face=bounds.zmax if a['top'] else bounds.zmin
        adding=f=='boss'
        height=positive(a,'height' if adding else 'depth')
        if not adding and height>=bounds.zlen:
            raise ValueError('A counterbore must stop within the part thickness. Use a hole for a through cut.')
        tool=cq.Solid.makeCylinder(positive(a,'diameter')/2,height,(a['x'],a['y'],face),(0,0,side if adding else -side))
        base=solid;before=solid.Volume()
        solid=solid.fuse(tool) if adding else solid.cut(tool)
        if abs(solid.Volume()-before)<1e-7 or len(solid.Solids())!=1:
            raise missed('The feature must meet a solid face and change the material in a single connected part.','fuse' if adding else 'cut',base,tool)
        op='fuse' if adding else 'cut'
        entry.update(op=op,items=[item(op,tool,mark=dict(kind=f,point=[a['x'],a['y'],face],normal=[0,0,side],diameter=a['diameter'],
                                                         **({'height':height} if adding else {'depth':height})))])
    elif f in ('hole','countersink'):
        b=solid.BoundingBox()
        if f=='hole':
            tool=cq.Solid.makeCylinder(positive(a,'diameter')/2,b.zlen+2,(a['x'],a['y'],b.zmin-1))
            made=item('cut',tool,through=dict(point=[a['x'],a['y'],0],direction=[0,0,1],radius=a['diameter']/2),
                      mark=dict(kind='hole',point=[a['x'],a['y'],b.zmax],normal=[0,0,1],diameter=a['diameter'],depth=None))
        else:
            r=positive(a,'diameter')/2;h=positive(a,'depth')
            sign=-1 if a.get('top',True) else 1
            face=b.zmax if sign<0 else b.zmin
            if r<h: raise ValueError('Countersink depth exceeds its radius.')
            tool=cq.Solid.makeCone(r+.5,r-h,h+.5,(a['x'],a['y'],face-sign*.5),(0,0,sign))
            made=item('cut',tool,mark=dict(kind='countersink',point=[a['x'],a['y'],face],normal=[0,0,-sign],diameter=a['diameter'],depth=h))
        base=solid;before=solid.Volume();solid=solid.cut(tool)
        if before-solid.Volume()<1e-7: raise missed('The cut misses the solid or removes no material.','cut',base,tool)
        entry.update(op='cut',items=[made])
    elif f in ('chamfer','fillet'):
        value=positive(a,'size')
        face={'top':'>Z','bottom':'<Z','left':'<X','right':'>X','front':'<Y','back':'>Y'}[a['face']]
        edges=cq.Workplane(obj=solid).faces(face).edges()
        entry['edges']=len(edges.vals())
        solid=(edges.chamfer(value) if f=='chamfer' else edges.fillet(value)).val()
    else:
        raise ValueError('Unsupported solid feature '+f)
    history.append(entry)
    return solid


# ------------------------------------------------------------------------------------------------
# Workplanes

def vec(v):
    return np.asarray(v,dtype=float)


def direction(v):
    return vec(schema.AXES[v]) if isinstance(v,str) else vec(v)/np.linalg.norm(v)


def in_plane_axes(n,x_dir=None):
    """Plane x and y. On a component axis they follow the other two component axes in order."""
    if x_dir is not None:
        x=vec(x_dir)-np.dot(x_dir,n)*n;x/=np.linalg.norm(x)
        return x,np.cross(n,x)
    for i in range(3):
        if abs(abs(n[i])-1)<1e-12:
            j,k=[m for m in range(3) if m!=i]
            return np.eye(3)[j],np.eye(3)[k]
    ref=np.eye(3)[0] if abs(n[0])<1-1e-9 else np.eye(3)[1]
    x=ref-np.dot(ref,n)*n;x/=np.linalg.norm(x)
    return x,np.cross(n,x)


class Frame:
    """origin with right-handed axes x, yr = n x x and n. Authored in-plane y is s*yr (s = +1 or -1)."""
    def __init__(self,origin,x,y,n):
        self.origin=vec(origin);self.x=vec(x);self.n=vec(n);self.yr=np.cross(self.n,self.x)
        self.y=vec(y);self.s=1. if np.dot(self.yr,self.y)>0 else -1.

    def point(self,u=0.,v=0.,w=0.):
        return self.origin+u*self.x+v*self.y+w*self.n

    def plane(self):
        return cq.Plane(origin=tuple(self.origin),xDir=tuple(self.x),normal=tuple(self.n))

    def flat(self,ring):
        """Authored (u, v) points in the right-handed cq.Plane of this frame."""
        return [[p[0],self.s*p[1]] for p in ring]

    def trsf(self):
        """Canonical X, Y, Z to plane x, normal x x, normal at the origin (a rigid motion)."""
        t=gp_Trsf();m=np.column_stack([self.x,self.yr,self.n])
        t.SetValues(*m[0],self.origin[0],*m[1],self.origin[1],*m[2],self.origin[2])
        return t

    def place(self,shape):
        return shape.moved(cq.Location(self.trsf()))


def planar_faces(solid,n):
    out=[]
    for face in solid.Faces():
        if face.geomType()!='PLANE':continue
        normal=vec(face.normalAt().toTuple())
        if np.dot(normal,n)>1-1e-9:out.append(face)
    return out


def point_distance(shape,p):
    return shape.distance(cq.Vertex.makeVertex(*map(float,p)))


def support(solid,n):
    """max over the solid of n . p (exact, also on curved faces)."""
    b=solid.BoundingBox();c=vec(b.center.toTuple());radius=b.DiagonalLength/2+1
    far=float(np.dot(n,c))+radius+10
    face=cq.Face.makePlane(4*radius+20,4*radius+20,tuple(c+n*(far-np.dot(n,c))),tuple(n))
    return far-solid.distance(face)


def frame(solid,plane):
    """The workplane of a feature on the current solid (None before the first solid)."""
    if 'face' in plane:
        if solid is None:raise ValueError('There is no solid yet to select a face on: give the plane an origin and normal.')
        n=direction(plane['face'])
        if 'near' in plane:
            faces=planar_faces(solid,n)
            if not faces:
                raise ValueError(f"No planar face of the current solid faces {plane['face']}.")
            face=min(faces,key=lambda f:point_distance(f,plane['near']))
            level=float(np.dot(n,face.Center().toTuple()))
        elif isinstance(plane['face'],str):
            b=solid.BoundingBox()
            level={'+X':b.xmax,'-X':-b.xmin,'+Y':b.ymax,'-Y':-b.ymin,'+Z':b.zmax,'-Z':-b.zmin}[plane['face']]
        else:
            level=support(solid,n)
        origin=level*n
    else:
        origin=vec(plane['origin']);n=direction(plane['normal'])
    if 'offset' in plane:origin=origin+plane['offset']*n
    x,y=in_plane_axes(n,plane.get('xDir'))
    return Frame(origin,x,y,n)


def default_plane(top=True):
    return {'face':'+Z' if top else '-Z'}


def span(solid,p):
    """A half-length from p that reaches beyond the whole solid in every direction."""
    b=solid.BoundingBox()
    return float(np.linalg.norm(vec(p)-vec(b.center.toTuple())))+b.DiagonalLength/2+1


def through_tool(solid,axis):
    p=vec(axis['point']);d=vec(axis['direction']);L=span(solid,p)
    return cq.Solid.makeCylinder(axis['radius'],2*L,tuple(p-d*L),tuple(d))


def thickness_along(solid,n):
    return support(solid,n)+support(solid,-n)


def change(solid,tool,op,what):
    """Apply a boolean and insist it changed the material and left one connected solid."""
    before=solid.Volume()
    try:result={'cut':solid.cut,'fuse':solid.fuse,'intersect':solid.intersect}[op](tool)
    except Exception as exc:
        kernel_log.attach(exc,shapes=dict(solid=solid,tool=tool));raise
    if result.Volume()<=0 or abs(result.Volume()-before)<1e-7:
        raise missed(f'{what} misses the solid or changes no material.',op,solid,tool)
    if len(result.Solids())!=1:
        raise missed(f'{what} must leave one connected solid; it makes {len(result.Solids())}.',op,solid,tool)
    return result


def prism(F,rings,height):
    """Rings drawn on the frame, extruded height along its normal (negative: against it)."""
    wp=cq.Workplane(F.plane())
    body=cadlib._extrude_prof(wp,F.flat(rings[0]),height)
    for ring in rings[1:]:
        sign=1 if height>0 else -1
        cutter=cadlib._extrude_prof(wp,F.flat(ring),height+2*sign).translate(tuple(-F.n*sign))
        body=body.cut(cutter)
    return body


def revolved(F,rings,angle):
    """[radius, axial] rings revolved about the frame normal through its origin, starting along x."""
    for ring in rings:
        if any(p[0]< -1e-9 for p in ring):raise ValueError('A revolve profile must not cross its axis: every radius is >= 0.')
    wp=cq.Workplane(cq.Plane(origin=tuple(F.origin),xDir=tuple(F.x),normal=tuple(np.cross(F.x,F.n))))
    body=cadlib.profile_wp(wp,[[max(p[0],0.),p[1]] for p in rings[0]]).revolve(angle,(0,0,0),(0,1,0)).val()
    for ring in rings[1:]:
        body=body.cut(cadlib.profile_wp(wp,ring).revolve(angle,(0,0,0),(0,1,0)).val())
    if not body.isValid() or body.Volume()<=1e-9:
        raise kernel_log.attach(kernel_log.geometry_failure('The revolve profile makes no valid solid.','revolve','empty' if body.isValid() else 'invalid'),
                                shapes=dict(result=body))
    return body


def path_wire(points,radius):
    """A polyline through the points; with a bend radius each corner becomes a tangent arc."""
    pts=[vec(p) for p in points]
    if any(np.linalg.norm(b-a)<1e-6 for a,b in zip(pts,pts[1:])):raise ValueError('Sweep path points must be distinct.')
    edges=[];start=pts[0]
    for i in range(1,len(pts)-1):
        a,b,c=pts[i-1],pts[i],pts[i+1]
        d1=(b-a)/np.linalg.norm(b-a);d2=(c-b)/np.linalg.norm(c-b)
        turn=math.acos(max(-1.,min(1.,float(np.dot(d1,d2)))))
        if not radius or turn<1e-9:
            if not radius and turn>1e-9:pass
            continue
        if turn>math.pi-1e-6:raise ValueError('A sweep path cannot reverse on itself.')
        t=radius*math.tan(turn/2)
        if t>np.linalg.norm(b-a)/(1 if i==1 else 2)+1e-9 or t>np.linalg.norm(c-b)/(1 if i==len(pts)-2 else 2)+1e-9:
            raise ValueError(f'The bend radius {radius:g} mm does not fit the path segments at point {i+1}.')
        p1=b-d1*t;p2=b+d2*t;m=(d2-d1)/np.linalg.norm(d2-d1)
        middle=b+m*(radius/math.cos(turn/2)-radius)
        if np.linalg.norm(p1-start)>1e-9:edges.append(cq.Edge.makeLine(cq.Vector(*start),cq.Vector(*p1)))
        edges.append(cq.Edge.makeThreePointArc(cq.Vector(*p1),cq.Vector(*middle),cq.Vector(*p2)))
        start=p2
    if not radius:
        edges=[cq.Edge.makeLine(cq.Vector(*a),cq.Vector(*b)) for a,b in zip(pts,pts[1:])]
    elif np.linalg.norm(pts[-1]-start)>1e-9:
        edges.append(cq.Edge.makeLine(cq.Vector(*start),cq.Vector(*pts[-1])))
    return cq.Wire.assembleEdges(edges)


def swept(feature):
    a=feature['args'];pts=[vec(p) for p in feature['path']]
    n=(pts[1]-pts[0])/np.linalg.norm(pts[1]-pts[0])
    x,y=in_plane_axes(n);F=Frame(pts[0],x,y,n)
    path=path_wire(feature['path'],a.get('bendRadius',0))
    if 'diameter' in a:
        outer=cq.Wire.makeCircle(positive(a,'diameter')/2,cq.Vector(*pts[0]),cq.Vector(*n))
        inner=[]
        if 'innerDiameter' in a:
            if not 0<a['innerDiameter']<a['diameter']:raise ValueError('innerDiameter must be positive and smaller than diameter.')
            inner=[cq.Wire.makeCircle(a['innerDiameter']/2,cq.Vector(*pts[0]),cq.Vector(*n))]
    else:
        wires=[cq.Wire.makePolygon([cq.Vector(*F.point(u,v)) for u,v in ring],close=True) for ring in a['rings']]
        outer,inner=wires[0],wires[1:]
    body=cq.Solid.sweep(outer,inner,path,True,False,None,'round' if not a.get('bendRadius') else 'right')
    body=body.Solids()[0] if body.Solids() else body
    if not body.isValid() or body.Volume()<=1e-9:
        raise kernel_log.attach(kernel_log.geometry_failure('The sweep makes no valid solid: check the section size against the bends.','sweep',
                                                           'empty' if body.isValid() else 'invalid'),shapes=dict(result=body))
    return body


def primitive(F,shape,a):
    """A tool body on the frame: box and cylinder centred on its origin and growing along its normal."""
    if shape=='box':
        w,d,h=(positive(a,k) for k in ('width','depth','height'))
        body=cq.Solid.makeBox(w,d,h,cq.Vector(-w/2,-d/2,0))
    elif shape=='cylinder':
        body=cq.Solid.makeCylinder(positive(a,'diameter')/2,positive(a,'height'))
    elif shape=='sphere':
        body=cq.Solid.makeSphere(positive(a,'diameter')/2,angleDegrees1=-90,angleDegrees2=90)
    else:
        top=a['topDiameter']
        if type(top) not in (int,float) or not 0<=top<=100000:raise ValueError('topDiameter must be a length of 0 or more in mm.')
        body=cq.Solid.makeCone(positive(a,'diameter')/2,top/2,positive(a,'height'))
    return F.place(body)


# ------------------------------------------------------------------------------------------------
# Selections that are evaluated again on every rebuild

def interior_points(face,count=3):
    from OCP.BRepTools import BRepTools
    from OCP.BRepClass import BRepClass_FaceClassifier
    from OCP.gp import gp_Pnt2d
    from OCP.TopAbs import TopAbs_IN
    from OCP.BRep import BRep_Tool
    umin,umax,vmin,vmax=BRepTools.UVBounds_s(face.wrapped)
    surface=BRep_Tool.Surface_s(face.wrapped)
    found=[]
    for fu,fv in ((.5,.5),(.31,.43),(.67,.29),(.23,.77),(.81,.63),(.45,.12),(.12,.38),(.58,.88),(.9,.1),(.05,.95)):
        u=umin+(umax-umin)*fu;v=vmin+(vmax-vmin)*fv
        if BRepClass_FaceClassifier(face.wrapped,gp_Pnt2d(u,v),1e-7).State()==TopAbs_IN:
            p=surface.Value(u,v);found.append((p.X(),p.Y(),p.Z()))
            if len(found)==count:break
    return found or [face.Center().toTuple()]


def item(op,tool,through=None,mark=None):
    """One body a feature added or removed, with its re-extendable through-axis and its located mark."""
    return dict(op=op,tool=tool,through=through,mark=mark)


def items_of(history,index):
    """Every body an earlier feature made; a pattern or feature mirror also brings its sources."""
    entry=history[index]
    own=list(entry['items'])
    if entry['type'] in ('linear_pattern','circular_pattern') or (entry['type']=='mirror' and 'of' in entry.get('info',{})):
        return [i for s in entry['info']['of'] for i in items_of(history,s)]+own
    return own


def feature_faces(solid,history,index):
    """Faces of the current solid lying on the boundary of the bodies of one earlier feature."""
    tools=[i['tool'] for i in items_of(history,index)]
    if not tools:raise ValueError('That feature made no body to select faces from.')
    shells=[cq.Compound.makeCompound(t.Faces()) for t in tools]
    chosen=[]
    for face in solid.Faces():
        pts=interior_points(face)
        if any(all(point_distance(shell,p)<1e-5 for p in pts) for shell in shells):chosen.append(face)
    return chosen


def select_face(solid,selector):
    n=direction(selector['face'])
    faces=planar_faces(solid,n)
    if not faces:raise ValueError(f"No planar face faces {selector['face']}.")
    if 'near' in selector:return min(faces,key=lambda f:point_distance(f,selector['near']))
    return max(faces,key=lambda f:np.dot(n,f.Center().toTuple()))


def within(shapes,box,center):
    lo=vec(box['min'])-1e-6;hi=vec(box['max'])+1e-6
    return [s for s in shapes if np.all(vec(center(s))>=lo) and np.all(vec(center(s))<=hi)]


def describe(selector):
    return json.dumps(selector,separators=(',',':'))


def select_edges(solid,selectors,history):
    chosen=[];seen=set()
    for i,s in enumerate(selectors,1):
        if 'feature' in s:
            faces=feature_faces(solid,history,s['feature'])
            edges=[e for f in faces for e in f.Edges()]
            if s.get('rim'):
                outside={e for f in solid.Faces() if not any(f.isSame(g) for g in faces) for e in f.Edges()}
                edges=[e for e in edges if e in outside]
        elif 'face' in s:
            edges=select_face(solid,s).Edges()
        elif 'near' in s:
            edges=[min(solid.Edges(),key=lambda e:point_distance(e,s['near']))]
        elif 'parallel' in s:
            d=vec(s['parallel'])
            edges=[e for e in solid.Edges() if e.geomType()=='LINE' and
                   abs(np.dot(d,(e.endPoint()-e.startPoint()).normalized().toTuple()))>1-1e-9]
        else:
            edges=[e for e in solid.Edges() if e.geomType()=='CIRCLE' and abs(2*e.radius()-s['diameter'])<1e-4]
        if 'within' in s:edges=within(edges,s['within'],lambda e:e.positionAt(.5).toTuple())
        if not edges:raise ValueError(f'Edge selector {i} {describe(s)} matches no edge of the current solid.')
        for e in edges:
            if e not in seen:seen.add(e);chosen.append(e)
    return chosen


def select_faces(solid,selectors,history):
    chosen=[]
    for i,s in enumerate(selectors,1):
        if 'feature' in s:faces=feature_faces(solid,history,s['feature'])
        elif 'face' in s:faces=[select_face(solid,s)]
        else:faces=[min(solid.Faces(),key=lambda f:point_distance(f,s['near']))]
        if not faces:raise ValueError(f'Face selector {i} {describe(s)} matches no face of the current solid.')
        chosen.extend(f for f in faces if not any(f.isSame(g) for g in chosen))
    return chosen


# ------------------------------------------------------------------------------------------------
# Repeating features

def moved_point(trsf,p):
    from OCP.gp import gp_Pnt
    q=gp_Pnt(*map(float,p)).Transformed(trsf);return [q.X(),q.Y(),q.Z()]


def moved_direction(trsf,d):
    from OCP.gp import gp_Dir
    q=gp_Dir(*map(float,d)).Transformed(trsf);return [q.X(),q.Y(),q.Z()]


def transforms(feature):
    """The rigid motions that place each added instance of a pattern."""
    from OCP.gp import gp_Ax1,gp_Pnt,gp_Dir,gp_Vec
    a=feature['args'];count=a['count']
    if type(count) not in (int,float) or count!=int(count) or not 2<=count<=1000:
        raise ValueError('count is a whole number of instances from 2 to 1000, the original included.')
    out=[]
    for k in range(1,int(count)):
        t=gp_Trsf()
        if feature['type']=='linear_pattern':
            t.SetTranslation(gp_Vec(*(vec(feature['direction'])*a['spacing']*k)))
        else:
            axis=feature['axis']
            t.SetRotation(gp_Ax1(gp_Pnt(*axis['origin']),gp_Dir(*axis['direction'])),math.radians(a['angle']*k))
        out.append(t)
    return out


def mirror_trsf(F):
    from OCP.gp import gp_Ax2,gp_Pnt,gp_Dir
    t=gp_Trsf();t.SetMirror(gp_Ax2(gp_Pnt(*F.origin),gp_Dir(*F.n)));return t


def mirrored(tool,motion):
    from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
    return cq.Shape.cast(BRepBuilderAPI_Transform(tool.wrapped,motion,True).Shape())


def repeat(solid,feature,history,entry):
    """Add instances of earlier features: their bodies moved or mirrored, through-holes re-extended."""
    if feature['type']=='mirror':
        F=frame(solid,feature['plane'])
        motions=[mirror_trsf(F)]
        entry['info']=dict(plane=dict(origin=F.origin.tolist(),normal=F.n.tolist()))
    else:
        motions=transforms(feature);a=feature['args']
        entry['info']=(dict(count=int(a['count']),spacing=a['spacing'],direction=feature['direction'])
                       if feature['type']=='linear_pattern' else dict(count=int(a['count']),angle=a['angle'],axis=feature['axis']))
    entry['info']['of']=feature['of']
    sources=[i for index in feature['of'] for i in items_of(history,index)]
    if any(i['op'] not in ('cut','fuse','intersect') for i in sources):
        raise ValueError('Only features that add or remove material can be repeated.')
    label=feature['type'].replace('_',' ')
    for k,motion in enumerate(motions,1):
        for source in sources:
            through=source['through']
            if through:
                through=dict(point=moved_point(motion,through['point']),direction=moved_direction(motion,through['direction']),radius=through['radius'])
                placed=through_tool(solid,through)
            elif feature['type']=='mirror':
                placed=mirrored(source['tool'],motion)
            else:
                placed=source['tool'].moved(cq.Location(motion))
            solid=change(solid,placed,source['op'],f'Instance {k+1} of the {label}')
            mark=None
            if source['mark']:
                mark=dict(source['mark'],point=moved_point(motion,source['mark']['point']),
                          normal=moved_direction(motion,source['mark']['normal']),instance=k+1)
            entry['items'].append(item(source['op'],placed,through,mark))
    entry['op']='mixed' if len({i['op'] for i in sources})>1 else sources[0]['op']
    return solid


# ------------------------------------------------------------------------------------------------
# A script's solid, kept per CAD engine

def script_key(source,params):
    """The key of a script's kept solid: the script runner's own key (the script, its parameters, the runner) and the CAD
    engine, so another engine (a new CadQuery or OCP) runs the script again instead of reading the old engine's solid."""
    import hashlib,cad_engine,cad_script
    return hashlib.sha256((cad_script.cache_key(source,params)+' · '+cad_engine.local_stamp()).encode()).hexdigest()


def script_solid(source,params):
    """The script's validated solid: run in its sandbox once per script_key, then read back from the data folder."""
    import os,tempfile,cad_script
    cad_script.check_source(source,params)
    script=dict(script=source,params=params)          # (the agent's script and its parameters: what a logged failure is made again from)
    folder=cad_script.cache_folder()
    if folder is None:
        try:return cad_script.solid(source,params,cache=False)
        except Exception as exc:kernel_log.attach(exc,inputs=script);raise
    key=script_key(source,params);kept=folder/key[:2]/(key+'.brep')
    if kept.is_file():
        try:return cad_script.validated(cq.Shape.importBrep(str(kept)))
        except Exception as exc:
            kernel_log.record(exc,during='agent script',operation='import',inputs=script)
            kept.unlink(missing_ok=True)
    try:body=cad_script.solid(source,params,cache=False)
    except Exception as exc:kernel_log.attach(exc,inputs=script);raise
    kept.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=kept.parent,delete=False,suffix='.part') as out:stage=out.name
    try:
        body.exportBrep(stage);os.replace(stage,kept)
    finally:
        if os.path.exists(stage):os.unlink(stage)
    return body


# ------------------------------------------------------------------------------------------------
# The 3D features

def feature3d(solid,feature,history):
    kind=feature['type'];a=feature['args'];entry=dict(type=kind,op=None,items=[])
    first=solid is None
    if first and kind not in schema.STARTS:raise ValueError(f'A {kind} needs an existing solid.')
    if not first and kind in schema.BASE_ONLY:raise ValueError(f'A {kind} only starts a component.')
    plane=feature.get('plane')

    if kind in ('block','cylinder','profile'):
        F=frame(None,plane or {'origin':[0,0,0],'normal':'+Z'})
        if kind=='block':
            w,d,h=(positive(a,k) for k in ('width','depth','height'))
            solid=F.place(cq.Solid.makeBox(w,d,h,cq.Vector(0,0 if F.s>0 else -d,0)))
        elif kind=='cylinder':
            solid=F.place(cq.Solid.makeCylinder(positive(a,'diameter')/2,positive(a,'height')))
        else:
            solid=prism(F,a['rings'],positive(a,'height'))
        entry['info']=dict(origin=F.origin.tolist(),normal=F.n.tolist(),x=F.x.tolist(),y=F.y.tolist())
        return solid,entry

    if kind in ('hole','boss','counterbore','countersink','pad','pocket'):
        F=frame(solid,plane if plane else default_plane(a.get('top',True)))
        top=a.get('top',True) if plane else True
        outward=F.n if top else -F.n          # material grows along it or is removed against it
        P=F.point(a.get('x',0),a.get('y',0))
        if kind=='hole':
            r=positive(a,'diameter')/2
            if 'depth' in a:
                depth=positive(a,'depth');through=None
                tool=cq.Solid.makeCylinder(r,depth,tuple(P),tuple(-outward))
            else:
                depth=None;through=dict(point=P.tolist(),direction=F.n.tolist(),radius=r)
                tool=through_tool(solid,through)
            solid=change(solid,tool,'cut','The hole')
            mark=dict(kind='hole',point=P.tolist(),normal=outward.tolist(),diameter=a['diameter'],depth=depth)
            if 'thread' in feature:mark['thread']=feature['thread']
            entry.update(op='cut',items=[item('cut',tool,through,mark)])
        elif kind=='boss':
            h=positive(a,'height')
            tool=cq.Solid.makeCylinder(positive(a,'diameter')/2,h,tuple(P),tuple(outward))
            solid=change(solid,tool,'fuse','The boss')
            entry.update(op='fuse',items=[item('fuse',tool,mark=dict(kind='boss',point=P.tolist(),normal=outward.tolist(),diameter=a['diameter'],height=h))])
        elif kind=='counterbore':
            depth=positive(a,'depth')
            if depth>=thickness_along(solid,F.n)-1e-9:
                raise ValueError('A counterbore must stop within the part thickness. Use a hole for a through cut.')
            tool=cq.Solid.makeCylinder(positive(a,'diameter')/2,depth,tuple(P),tuple(-outward))
            solid=change(solid,tool,'cut','The counterbore')
            entry.update(op='cut',items=[item('cut',tool,mark=dict(kind='counterbore',point=P.tolist(),normal=outward.tolist(),diameter=a['diameter'],depth=depth))])
        elif kind=='countersink':
            r=positive(a,'diameter')/2;h=positive(a,'depth')
            if r<h:raise ValueError('Countersink depth exceeds its radius.')
            tool=cq.Solid.makeCone(r+.5,r-h,h+.5,tuple(P+outward*.5),tuple(-outward))
            solid=change(solid,tool,'cut','The countersink')
            entry.update(op='cut',items=[item('cut',tool,mark=dict(kind='countersink',point=P.tolist(),normal=outward.tolist(),diameter=a['diameter'],depth=h))])
        else:
            height=positive(a,'height' if kind=='pad' else 'depth')
            op='fuse' if kind=='pad' else 'cut'
            tool=prism(F,a['rings'],(1 if top else -1)*(height if kind=='pad' else -height))
            solid=change(solid,tool,op,'The sketch '+kind)
            entry.update(op=op,items=[item(op,tool)])
        entry['info']=dict(origin=F.origin.tolist(),normal=outward.tolist(),x=F.x.tolist(),y=F.y.tolist())
        return solid,entry

    if kind=='revolve':
        F=frame(solid,plane or {'origin':[0,0,0],'normal':'+Z'})
        angle=a.get('angle',360)
        if type(angle) not in (int,float) or not 0<angle<=360:raise ValueError('A revolve angle is more than 0 and at most 360 degrees.')
        tool=revolved(F,a['rings'],angle)
        entry['info']=dict(origin=F.origin.tolist(),axis=F.n.tolist(),x=F.x.tolist(),rings=a['rings'],angle=angle)
        return combine_result(solid,tool,feature,entry,'The revolve')

    if kind=='sweep':
        tool=swept(feature)
        entry['info']=dict(path=feature['path'],diameter=a.get('diameter'),innerDiameter=a.get('innerDiameter'),bendRadius=a.get('bendRadius',0))
        return combine_result(solid,tool,feature,entry,'The sweep')

    if kind=='script':
        body=script_solid(feature['source'],a)
        if plane:body=frame(solid,plane).place(body)
        entry['info']=dict(parameters=dict(a))
        return combine_result(solid,body,feature,entry,'The script body')

    if kind=='combine':
        tool=feature['tool']
        if 'part' in tool:
            body=make(dict(features=tool['features'],tip=tool['tip'],frame=tool['frame']))
            if body is None:raise ValueError(f"Component {tool['part']} has no active solid to combine.")
            entry['info']=dict(part=tool['part'])
        else:
            F=frame(solid,plane or {'origin':[0,0,0],'normal':'+Z'})
            F=Frame(F.point(a.get('x',0),a.get('y',0)),F.x,F.y,F.n if feature['op']=='add' else -F.n)   # cutting tools go into the material
            body=primitive(F,tool['shape'],a)
            entry['info']=dict(shape=tool['shape'],origin=F.origin.tolist(),normal=F.n.tolist())
        op={'add':'fuse','cut':'cut','intersect':'intersect'}[feature['op']]
        solid=change(solid,body,op,'The '+feature['op']+' with the tool body')
        entry.update(op=op,items=[item(op,body)])
        return solid,entry

    if kind=='shell':
        t=positive(a,'thickness')
        faces=select_faces(solid,feature['faces'],history)
        before=solid.Volume()
        try:result=cq.Shape.cast(solid.hollow(faces,-t).wrapped)
        except Exception as exc:
            kernel_log.attach(exc,shapes=dict(solid=solid))
            raise ValueError(f'The shell of {t:g} mm failed ({type(exc).__name__}); try a thinner wall or other faces.') from exc
        solids=result.Solids()
        if len(solids)!=1 or not solids[0].isValid() or not 0<solids[0].Volume()<before-1e-7:
            problem='null' if not solids else 'empty' if len(solids)==1 and solids[0].isValid() and solids[0].Volume()<=0 else 'invalid'
            raise kernel_log.attach(kernel_log.geometry_failure(f'The shell of {t:g} mm makes no valid single solid; try a thinner wall or other faces.',
                                                               'shell',problem),shapes=dict(solid=solid))
        entry['info']=dict(thickness=t,openFaces=len(faces))
        return solids[0],entry

    if kind in ('linear_pattern','circular_pattern'):
        return repeat(solid,feature,history,entry),entry

    if kind=='mirror':
        if 'of' in feature:return repeat(solid,feature,history,entry),entry
        F=frame(solid,feature['plane'])
        image=mirrored(solid,mirror_trsf(F))
        result=solid.fuse(image).clean()
        if len(result.Solids())!=1:
            raise ValueError('The mirrored half does not touch the original: put the mirror plane on a face of the solid.')
        entry.update(op='fuse',items=[item('fuse',image)],info=dict(plane=dict(origin=F.origin.tolist(),normal=F.n.tolist()),body=True))
        return result.Solids()[0],entry

    if kind in ('fillet','chamfer'):
        size=positive(a,'size')
        edges=select_edges(solid,feature['edges'],history)
        try:
            result=solid.fillet(size,edges) if kind=='fillet' else solid.chamfer(size,None,edges)
        except Exception as exc:
            kernel_log.attach(exc,shapes=dict(solid=solid))
            raise ValueError(f'The {kind} of {size:g} mm on {len(edges)} edges failed ({type(exc).__name__}); try a smaller size or fewer edges.') from exc
        if not result.isValid():
            raise kernel_log.attach(kernel_log.geometry_failure(f'The {kind} of {size:g} mm makes an invalid solid; try a smaller size.',kind),
                                    shapes=dict(solid=solid))
        entry['info']=dict(size=size,edges=len(edges),selectors=feature['edges'])
        entry['edges']=len(edges)
        return result,entry

    raise ValueError('Unsupported solid feature '+kind)


def combine_result(solid,tool,feature,entry,what):
    op=feature.get('op','add')
    if solid is None:
        if op!='add':raise ValueError('The first feature creates the solid; it cannot cut.')
        entry.update(op=None,items=[item(None,tool)])
        return tool,entry
    op={'add':'fuse','cut':'cut'}[op]
    solid=change(solid,tool,op,what)
    entry.update(op=op,items=[item(op,tool)])
    return solid,entry


def build(features):
    """Replay resolved features; return the local solid and what each feature made."""
    solid=None;history=[]
    for index,feature in enumerate(features,1):
        try:solid=apply_feature(solid,feature,history)
        except Exception as exc:
            kernel_log.attach(exc,feature=dict(index=index,id=feature.get('id'),type=feature.get('type')));raise
    return solid,history


def placed_solid(solid,frame):
    if solid is None: return None
    solid=solid.clean()
    if not solid.isValid() or len(solid.Solids())!=1 or solid.Volume()<=1e-8:
        message='The features must produce one valid solid.'
        if not solid.isValid():raise kernel_log.attach(kernel_log.geometry_failure(message,'validity check'),shapes=dict(result=solid))
        if solid.Volume()<=1e-8:raise kernel_log.geometry_failure(message,'null or empty result','empty')
        raise ValueError(message)
    tr=gp_Trsf();tr.SetValues(*[v for row in frame[:3] for v in row])
    return solid.moved(cq.Location(tr))


def make(component,part=None):
    """The component's solid where its frame places it. part: its key, named in a kernel failure's record (kernel_log.py)."""
    try:
        solid,_=build(component['features'][:component['tip']])
        return placed_solid(solid,component['frame'])
    except Exception as exc:
        kernel_log.attach(exc,inputs=dict(component=component),part=part);raise


def fabrication_metrics(component):
    from blank_topology import setup
    return setup(component['features'][:component['tip']])


def mesh(shape):
    vertices,faces=shape.tessellate(.12,.25)
    return dict(v=np.round([p.toTuple() for p in vertices],3).tolist(),f=[list(f) for f in faces],
                volume=round(shape.Volume(),5))


def surface_clearance(job):
    """Measure finished solids in their saved world frames and retain the actual witness points."""
    from OCP.BRepExtrema import BRepExtrema_DistShapeShape
    first, second = [make(component) for component in job]
    try:
        contact = first.intersect(second)
    except Exception as exc:
        kernel_log.attach(exc, shapes=dict(first=first, second=second)); raise
    volume = sum(solid.Volume() for solid in contact.Solids())
    if not math.isfinite(volume) or volume < 0:
        raise kernel_log.attach(kernel_log.geometry_failure('Could not measure the common material.', 'boolean common',
                                                           'not finite' if not math.isfinite(volume) else 'invalid'), shapes=dict(first=first, second=second))
    if volume > 1e-8:
        common = max(contact.Solids(), key=lambda solid:solid.Volume())
        point = list(common.Vertices()[0].Center().toTuple())
        return dict(pointsMm=[point,point], distanceMm=0.0, overlapMm3=volume)
    closest = BRepExtrema_DistShapeShape(first.wrapped, second.wrapped)
    closest.Perform()
    if not closest.IsDone() or not closest.NbSolution():
        raise kernel_log.attach(kernel_log.geometry_failure('The CAD kernel found no closest points.', 'other', 'not done'),
                                shapes=dict(first=first, second=second))
    points = [closest.PointOnShape1(1), closest.PointOnShape2(1)]
    return dict(pointsMm=[[p.X(),p.Y(),p.Z()] for p in points],
                distanceMm=float(closest.Value()), overlapMm3=0.0)


def rebuild(job):
    out={}
    for key,component in job.items():
        try:
            shape=make(component)
            out[key]=mesh(shape) if shape is not None else dict(v=[],f=[],volume=0)
            # A contact footprint depends on another placed body. Its revision-wide audit runs
            # after both solids are saved, including when only the other part moved.
            if component.get('loads') and not any('contact' in load for load in component['loads']):
                from project_analysis import applied_load
                local=make(dict(component,frame=cad.IDENTITY))
                frame=np.asarray(component['frame'])
                out[key]['loadAnchorIssues']=[load['case'] for load in component['loads']
                    if local is None or applied_load(local,frame,load) is None]
            if shape is not None:
                out[key]['fabricationMetrics'] = fabrication_metrics(component)
        except Exception as exc:
            kernel_log.attach(exc,part=key)
            raise ValueError(key+' · '+str(exc)) from exc
    return out


if __name__=='__main__':
    mode=sys.argv[1:]
    try:
        with kernel_log.watch('surface clearance' if mode==['--surface-clearance'] else 'cut topology' if mode==['--cut-topology'] else 'rebuild'):
            job=json.load(sys.stdin)
            kernel_log.note(job=job)
            if mode==['--surface-clearance']:
                out=surface_clearance(job)
            elif mode==['--cut-topology']:
                from blank_topology import setup
                out={key:setup(features) for key,features in job.items()}
            else:
                out=rebuild(job)
        json.dump(out,sys.stdout,allow_nan=False,separators=(',',':'))
    except Exception as exc:
        print(str(exc),file=sys.stderr);sys.exit(1)
