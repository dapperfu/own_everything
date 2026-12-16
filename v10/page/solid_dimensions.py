"""Drawing definitions of the boundaries of a solid supplied without a feature tree."""
import math
from OCP.BRepAdaptor import BRepAdaptor_Curve


def edge_rows(shape, number):
    def point(p):
        return '('+', '.join(number(v) for v in p.Coord())+')'

    rows=[]
    for i,edge in enumerate(shape.Edges(),1):
        cv=BRepAdaptor_Curve(edge.wrapped)
        a,b=cv.FirstParameter(),cv.LastParameter()
        start,end=cv.Value(a),cv.Value(b)
        kind=edge.geomType()
        spec=[]
        if kind in ('CIRCLE','ELLIPSE'):
            conic=cv.Circle() if kind=='CIRCLE' else cv.Ellipse()
            sizes=('R '+number(conic.Radius()) if kind=='CIRCLE' else
                   'Major R '+number(conic.MajorRadius())+' · minor R '+number(conic.MinorRadius()))
            spec=[sizes+' · centre '+point(conic.Location()),
                  'Normal '+point(conic.Axis().Direction())+' · zero angle along '+point(conic.XAxis().Direction()),
                  'Parameter '+number(math.degrees(a))+'° to '+number(math.degrees(b))+'°']
        elif kind!='LINE':
            if kind in ('BSPLINE','BEZIER'):
                curve=cv.BSpline() if kind=='BSPLINE' else cv.Bezier()
            else:
                from OCP.BRep import BRep_Tool
                from OCP.Geom import Geom_TrimmedCurve
                from OCP.GeomConvert import GeomConvert
                segment=Geom_TrimmedCurve(BRep_Tool.Curve_s(edge.wrapped,a,b),a,b)
                curve=GeomConvert.CurveToBSplineCurve_s(segment)
                a,b=curve.FirstParameter(),curve.LastParameter()
            spec=[f'Degree {curve.Degree()} · active parameter {number(a)} to {number(b)}']
            spec.extend(f'Pole {j}  '+point(curve.Pole(j))+' · weight '+number(curve.Weight(j))
                        for j in range(1,curve.NbPoles()+1))
            if hasattr(curve,'NbKnots'):
                spec.append('Periodic: '+('yes' if curve.IsPeriodic() else 'no'))
                spec.extend(f'Knot {j}  {number(curve.Knot(j))} · multiplicity {curve.Multiplicity(j)}'
                            for j in range(1,curve.NbKnots()+1))
        rows.append((i,kind,point(start),point(end),spec))
    return rows


def cylinders(shape):
    """Bores and round bosses of a solid from its B-rep: one record per coaxial cylinder of one diameter,
    with its axis, the axial extent of its faces and whether material surrounds it (a bore)."""
    import numpy as np
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    found=[]
    for face in shape.Faces():
        if face.geomType()!='CYLINDER':continue
        cylinder=BRepAdaptor_Surface(face.wrapped).Cylinder()
        axis=np.array(cylinder.Axis().Direction().Coord());origin=np.array(cylinder.Location().Coord());radius=cylinder.Radius()
        k=int(np.argmax(np.abs(axis)))
        if axis[k]<0:axis=-axis
        point=np.array(face.Center().toTuple())
        try:
            from OCP.BRepTools import BRepTools
            from OCP.BRep import BRep_Tool
            umin,umax,vmin,vmax=BRepTools.UVBounds_s(face.wrapped)
            p=BRep_Tool.Surface_s(face.wrapped).Value((umin+umax)/2,(vmin+vmax)/2);point=np.array([p.X(),p.Y(),p.Z()])
        except Exception:
            pass
        import cadquery as cq
        normal=np.array(face.normalAt(cq.Vector(*point)).toTuple())   # outward, at a point on the surface (not the centroid on the axis)
        radial=point-(origin+axis*np.dot(point-origin,axis))
        bore=bool(np.dot(normal,radial)<0)
        ends=[float(np.dot(np.array(v.toTuple())-origin,axis)) for v in face.Vertices()]
        if len(ends)>=2 and max(ends)-min(ends)>1e-9:
            lo,hi=min(ends),max(ends)
        else:
            bounds=face.BoundingBox()
            corners=np.array([[x,y,z] for x in (bounds.xmin,bounds.xmax) for y in (bounds.ymin,bounds.ymax) for z in (bounds.zmin,bounds.zmax)])
            along=(corners-origin)@axis
            lo,hi=float(along.min()),float(along.max())
        base=origin-axis*np.dot(origin,axis)   # the axis point nearest the STEP origin
        for item in found:
            if (abs(item['radius']-radius)<1e-6 and np.allclose(item['axis'],axis,atol=1e-9)
                    and np.linalg.norm(item['base']-base)<1e-6):
                item['lo']=min(item['lo'],lo);item['hi']=max(item['hi'],hi);break
        else:
            found.append(dict(radius=radius,axis=axis,base=base,lo=lo,hi=hi,bore=bore))
    for item in found:
        item['start']=item['base']+item['axis']*item['lo']
        item['length']=item['hi']-item['lo']
    return found


def face_rows(shape,number):
    """Tie each supporting surface to the edge loops that trim it."""
    from OCP.BRep import BRep_Tool
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.Geom import Geom_RectangularTrimmedSurface
    from OCP.GeomConvert import GeomConvert

    def point(p):
        return '('+', '.join(number(v) for v in p.Coord())+')'

    edge_numbers={edge:i for i,edge in enumerate(shape.Edges(),1)}
    for index,face in enumerate(shape.Faces(),1):
        surface=BRepAdaptor_Surface(face.wrapped)
        kind=face.geomType()
        spec=[]
        if kind in ('PLANE','CYLINDER','CONE','SPHERE','TORUS'):
            data={'PLANE':surface.Plane,'CYLINDER':surface.Cylinder,'CONE':surface.Cone,
                  'SPHERE':surface.Sphere,'TORUS':surface.Torus}[kind]()
            pos=data.Position()
            spec.append('Origin '+point(pos.Location())+' · axis '+point(pos.Direction()))
            if kind in ('CYLINDER','SPHERE'):
                spec.append('Diameter '+number(2*data.Radius())+' mm')
            elif kind=='CONE':
                spec.append('Reference Ø'+number(2*data.RefRadius())+' · half angle '+number(math.degrees(data.SemiAngle()))+'°')
            elif kind=='TORUS':
                spec.append('Major radius '+number(data.MajorRadius())+' · minor radius '+number(data.MinorRadius()))
            if kind!='PLANE':
                spec.append('Zero angle along '+point(pos.XDirection()))
        else:
            if kind in ('BSPLINE','BEZIER'):
                net=surface.BSpline() if kind=='BSPLINE' else surface.Bezier()
            else:
                bounded=Geom_RectangularTrimmedSurface(BRep_Tool.Surface_s(face.wrapped),
                    surface.FirstUParameter(),surface.LastUParameter(),surface.FirstVParameter(),surface.LastVParameter())
                net=GeomConvert.SurfaceToBSplineSurface_s(bounded)
            spec.append(f'Control net · degree U {net.UDegree()}, V {net.VDegree()}')
            for u in range(1,net.NbUPoles()+1):
                for v in range(1,net.NbVPoles()+1):
                    spec.append(f'Pole {u},{v}  '+point(net.Pole(u,v))+' · weight '+number(net.Weight(u,v)))
            if hasattr(net,'NbUKnots'):
                for axis in ('U','V'):
                    spec.append(axis+' periodic: '+('yes' if getattr(net,'Is'+axis+'Periodic')() else 'no'))
                    for i in range(1,getattr(net,'Nb'+axis+'Knots')()+1):
                        spec.append(f'{axis} knot {i}  '+number(getattr(net,axis+'Knot')(i))+
                                    ' · multiplicity '+str(getattr(net,axis+'Multiplicity')(i)))
        for loop,wire in enumerate([face.outerWire(),*face.innerWires()]):
            ids=[str(edge_numbers[edge]) for edge in wire.Edges()]
            label='Outer boundary' if loop==0 else f'Inner boundary {loop}'
            spec.extend(label+' · edges '+', '.join(ids[i:i+10]) for i in range(0,len(ids),10))
        yield from ((index,kind,'','',value) for value in spec)
