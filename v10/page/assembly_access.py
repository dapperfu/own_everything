"""Straight tool access from a socket face through the installed CAD solids, in millimetres."""
import numpy as np
import cadquery as cq


def nearby(a,b):
    return all(getattr(a,k+'min')<=getattr(b,k+'max') and getattr(b,k+'min')<=getattr(a,k+'max') for k in 'xyz')


# STAHLWILLE 40L metric family and 405/6 extension. Dimensions in millimetres:
# max OD at either socket end, internal clearance diameter, hex depth, usable depth.
DEEP_SOCKETS={
    3.2:(10.7,2.5,2.,37.5), 4:(10.7,3.2,3.5,42.), 4.5:(10.7,3.7,4.,42.),
    5:(10.7,4.,4.5,42.), 5.5:(10.7,4.5,6.,42.), 6:(10.7,5.,6.,42.),
    7:(10.7,6.,6.5,40.9), 8:(11.6,7.,8.,40.1), 9:(12.8,8.,8.,39.8),
    10:(14.3,9.,9.,41.9), 11:(15.5,10.,10.5,41.6), 12:(16.5,11.,12.,41.3),
    13:(17.8,12.,12.,41.),
}
# (10 Dec) 14 to 32 mm: STAHLWILLE 51 (1/2-inch square drive, bi-hex AS-Drive, long version, L 83 mm), read on the maker's page
# https://stahlwille.com/en_de/products/detail/888838 on 10 Dec 2026: max(d1, d2), d3, t1, t2 as published (the same columns the
# 40L rows above come from, product detail 889762). The family has no 20, 23, 25, 28, 29 or 31 mm socket: those sizes stay unknown.
DEEP_SOCKETS.update({
    14:(22.7,13.,35.,65.2), 15:(22.7,14.,35.,64.9), 16:(23.7,15.,35.,64.6), 17:(24.,16.,35.,64.3), 18:(24.7,17.,35.,64.1),
    19:(26.2,18.,35.,66.7), 21:(28.7,20.,35.,66.2), 22:(29.7,21.,35.,65.5), 24:(32.,21.,35.,66.1), 26:(34.4,23.,35.,65.3),
    27:(36.2,27.,20.,60.), 30:(39.7,30.2,35.,65.), 32:(42.4,29.,35.,63.9),
})
# The socket family per size: the drive behind it (extension, its diameter) and the handle's working area from the socket mouth.
# 40L: 405/6 extension (150 mm) and a 1/4-inch ratchet, as checked since 7 Dec. 51: 509/5 extension, L 130 mm, d 23.2 mm (maker page
# https://stahlwille.com/en_gb/p/13010002, read 10 Dec 2026), then a 1/2-inch ratchet or T-bar: a conservative envelope of 270 mm
# working radius from 40 mm inside the end of the extension (a common 1/2-inch ratchet is about 250 to 270 mm long; not a maker figure).
SOCKET_FAMILIES={
    '40L':dict(model='STAHLWILLE 40L',drive='1/4"',socketLengthMm=50,extension='405/6',extensionMm=150,extensionDiameterMm=11.6,
               handleFromMm=160.,workingRadiusMm=130,source='https://stahlwille.com/en_gb/products/detail/889762',
               extensionSource='https://stahlwille.com/en_gb/products/detail/895288'),
    '51':dict(model='STAHLWILLE 51',drive='1/2"',socketLengthMm=83,extension='509/5',extensionMm=130,extensionDiameterMm=23.2,
              handleFromMm=173.,workingRadiusMm=270,source='https://stahlwille.com/en_de/products/detail/888838',
              extensionSource='https://stahlwille.com/en_gb/p/13010002'),
}


def socket_family(af):
    return SOCKET_FAMILIES['51' if af>=14 else '40L']


class ToolSpace:
    def __init__(self,shapes):
        self.shapes=shapes
        self.bounds={key:shape.BoundingBox() for key,shape in shapes.items()}

    def collisions(self,tool,keys):
        box=tool.BoundingBox()
        from assembly_sweep import GRAZE
        return {key for key in keys if nearby(box,self.bounds[key]) and tool.intersect(self.shapes[key]).Volume()>GRAZE}

    def blockers(self,installed,face,axis,radius,length,handle_radius=None):
        """Sweep the bit to the outside, plus the wider drive beyond its exposed shaft."""
        axis=np.asarray(axis,dtype=float);axis/=np.linalg.norm(axis);face=np.asarray(face)
        far=length+1
        for key in installed:
            box=self.bounds[key]
            point=[getattr(box,k+('max' if a>=0 else 'min')) for k,a in zip('xyz',axis)]
            far=max(far,(np.asarray(point)-face)@axis+1)
        def cylinder(r,begin,end):
            return cq.Solid.makeCylinder(float(r),float(end-begin),cq.Vector(*(face+begin*axis)),cq.Vector(*axis))
        tools=[cylinder(radius,.015,far)]
        if handle_radius and handle_radius>radius:tools.append(cylinder(handle_radius,length,far))
        hits=set()
        for tool in tools:hits.update(self.collisions(tool,installed-hits))
        return sorted(hits)

    def bit_holder(self,installed,face,axis,reach,extra=0.):
        """(9 Dec) the parts a 1/4-inch bit in its holder (Ø12.5 from 10 mm out to the reach) would meet. Where it meets any and
        the slim shaft passes, only a hex screwdriver or a long hex key does the job (the carriage rib's Ø6.5 access holes)."""
        axis=np.asarray(axis,dtype=float);axis=axis/np.linalg.norm(axis);start=np.asarray(face,dtype=float)+axis*10
        holder=cq.Solid.makeCylinder(6.25+extra,float(reach-10),cq.Vector(*start),cq.Vector(*axis))
        return sorted(self.collisions(holder,installed))

    def long_bit(self,installed,face,axis,bit,driver,extra=0.):
        """(10 Dec, final fix round; order review assembly-guide:F8, fasteners:F4) a torque tool on a long 1/4-inch hex bit, where only a slim blade
        reaches the screw (bit_holder): the bit's round blade at its maker's diameter out to its 1/4-inch shank, the shank (Ø7.33 across corners) to
        the bit's end, then the driver's bit adapter and body as one coaxial cylinder of their envelope diameter, and its T-handle (when it has one)
        as a disc of the handle's length at its end. Returns (the parts any of it meets, where its first part wider than the blade starts)."""
        import math
        axis=np.asarray(axis,dtype=float);axis=axis/np.linalg.norm(axis);face=np.asarray(face,dtype=float)
        def cylinder(r,begin,end):
            return cq.Solid.makeCylinder(float(r),float(end-begin),cq.Vector(*(face+begin*axis)),cq.Vector(*axis))
        length=float(bit['length']);shank=float(bit['shank'])
        solids=[cylinder(bit['blade']/2+.25+extra,.015,length-shank),cylinder(6.35/math.sqrt(3)+.25+extra,length-shank,length)]
        start=length-float(driver['insert']);end=start+float(driver['adapter'])+float(driver['length'])
        solids.append(cylinder(driver['d']/2+extra,start,end))
        if driver.get('tee'):solids.append(cylinder(driver['tee']/2,end,end+15.))
        hits=set()
        for solid in solids:hits.update(self.collisions(solid,set(installed)-hits))
        return sorted(hits),length-shank

    def socket(self,installed,face,axis,radius,engagement,depth=35.,shaft=75.):
        """Straight socket with a central through-clearance for the projecting bolt up to its drive end."""
        face=np.asarray(face);axis=np.asarray(axis);axis=axis/np.linalg.norm(axis)
        p=cq.Vector(*(face-axis*max(0.,engagement-.035)));direction=cq.Vector(*axis)
        outside=cq.Solid.makeCylinder(radius,depth+engagement,p,direction)
        # An annular envelope includes the rotating socket wall and all head corners.
        bore=cq.Solid.makeCylinder(radius-2,depth+engagement+.1,p-cq.Vector(*(axis*.05)),direction)
        hits=self.collisions(outside.cut(bore),installed)
        # Entry sweeps the same rotating wall towards the operator. A bolt projecting
        # beyond the socket depth would bottom out against the solid drive extension.
        # The free end of the extension is checked at its real diameter.
        front=face+axis*depth
        hits.update(self.blockers(installed,front,axis,radius,shaft,max(radius,12)))
        return sorted(hits)

    def deep_socket(self,installed,face,axis,af,engagement,diagnostic=None):
        """Check the socket wall during entry, the bolt inside it and space for the handle."""
        def blocked(message,parts=()):
            if diagnostic is not None:
                diagnostic.update(reason=message,blockedBy=sorted(parts))
            return None
        dimensions=DEEP_SOCKETS.get(af)
        if not dimensions:return blocked(f'No measured deep socket is registered for the {af:g} mm hex.')
        outside_mm,through_mm,hex_depth,cavity_depth=dimensions
        if not 0<engagement<=hex_depth:
            return blocked(f'The hex needs {engagement:g} mm engagement. This socket accepts {hex_depth:g} mm.')
        axis=np.asarray(axis,dtype=float);axis=axis/np.linalg.norm(axis)
        mouth=np.asarray(face)-axis*(engagement-.035)
        # Enlarge the tool by 0.25 mm radially and axially. Reduce clearance
        # inside its through hole by 0.20 mm radially.
        direction=cq.Vector(*axis)
        family=socket_family(af)
        radius=max(outside_mm,family['extensionDiameterMm'])/2+.25
        depth=cavity_depth-.25
        outer=cq.Solid.makeCylinder(radius,depth,cq.Vector(*mouth),direction)
        cavity=cq.Solid.makeCylinder(through_mm/2-.20,depth+.20,cq.Vector(*(mouth-.1*axis)),direction)
        hits=self.collisions(outer.cut(cavity),installed)
        if hits:return blocked('The rotating socket wall touches installed geometry.',hits)
        # Reserve the handle's working area (40L: Ø260 beyond 160 mm) inside the combined exposed length of the socket and
        # its extension (40L: 50 + 150 mm; 51: 83 + 130 mm).
        hits=self.blockers(installed,mouth+depth*axis,axis,radius,family['handleFromMm']-depth,float(family['workingRadiusMm']))
        if hits:return blocked('The projecting bolt, drive extension or handle does not clear.',hits)
        return dict(tool='deep socket',model=f"{family['model']} {af:g}",extension=family['extension'],
                    socketLengthMm=family['socketLengthMm'],outerDiameterMm=outside_mm,extensionMm=family['extensionMm'],
                    handleDiameter=2*family['workingRadiusMm'],workingRadiusMm=family['workingRadiusMm'],hexMm=af,shaftMm=family['extensionMm'],
                    source=family['source'],extensionSource=family['extensionSource'])

    def indexed_tool(self,installed,face,axis,af,external,engagement=0,open_end=False,reach=None,turn=None):
        """Check lateral entry, axial engagement and handle swing within conservative solid envelopes.
        open_end: an open-end spanner slides onto the nut sideways at its own height (no axial lift); its jaw is enclosed by the ring.
        reach, turn: (10 Dec) a listed spanner's own length and swing (a counterhold that only holds: turn 0)"""
        import math
        # The ring spanner reindexes every 30 degrees. The bit ratchet requires a 15 degree return.
        turn=(30 if external else 15) if turn is None else turn;lift=(0 if open_end else 24) if external else 4
        # (integration, 10 Dec; the ORDER lane's tools check) the bit ratchet is the slimmest one sold: Proxxon 23158 (reichelt, read 10 Dec 2026), head 23 across and
        #   12 thick, 120 long; until 10 Dec a Ø18 x 9 head on an 85 mm handle that no listed tool has
        reach=(130 if external else 120) if reach is None else float(reach);halfwidth=max(5.,af*.42) if external else 7.
        radius=af*.69+2 if external else max(11.5,af*.7+5)
        axis=np.asarray(axis,dtype=float);axis/=np.linalg.norm(axis);face=np.asarray(face)
        def cylinder(r,begin,end):
            return cq.Solid.makeCylinder(float(r),float(end-begin),cq.Vector(*(face+begin*axis)),cq.Vector(*axis))
        if external:
            z0=-min(engagement-.035,7.);head=(z0,z0+8);arm=(z0+.5,z0+7.5)
            swept=cylinder(radius,head[0],head[1]+lift).cut(cylinder(af/math.sqrt(3)+.2,head[0]-.05,head[1]+lift+.05))
            entry=[(radius,head[0]+lift,head[1]+lift)]
        else:
            tool_radius=af/math.sqrt(3)+.25
            head=(10,22);arm=(11,21)          # (10 Dec: the Proxxon 23158's 12 mm head, its handle 10 thick)
            if self.collisions(cylinder(tool_radius,.015,head[0]+lift),installed):return None
            swept=cylinder(radius,head[0],head[1]+lift)
            entry=[(tool_radius,lift,head[0]+lift),(radius,head[0]+lift,head[1]+lift)]
        if self.collisions(swept,installed):return None
        x=np.cross([0,1,0] if abs(axis[1])<.9 else [1,0,0],axis);x/=np.linalg.norm(x)
        y=np.cross(axis,x)
        options=[]
        for angle in range(0,360,30):
            r=math.radians(angle);direction=x*math.cos(r)+y*math.sin(r)
            end=20.
            for k in installed:
                box=self.bounds[k];far=[getattr(box,n+('max' if a>=0 else 'min')) for n,a in zip('xyz',direction)]
                end=max(end,(np.asarray(far)-face)@direction+radius+2)
            options.append((end,angle,direction))
        for end,angle,side in sorted(options,key=lambda item:item[:2]):
            plane=cq.Plane(cq.Vector(*face),cq.Vector(*side),cq.Vector(*axis))
            def slab(a,b,half,z0,z1):
                return cq.Workplane(plane).workplane(offset=float(z0)).center(float((a+b)/2),0).rect(float(b-a),float(2*half)).extrude(float(z1-z0)).val()
            # This rectangular sector encloses even the furthest handle corner throughout the turn.
            sweep=halfwidth+(reach+halfwidth)*math.sin(math.radians(turn/2))
            if self.collisions(slab(-halfwidth,reach+halfwidth,sweep,*arm),installed):continue
            if self.collisions(slab(-halfwidth,reach+halfwidth,halfwidth,arm[0],arm[1]+lift),installed):continue
            if any(self.collisions(slab(-r,end+r,r,lo,hi),installed) for r,lo,hi in entry):continue
            if self.collisions(slab(-halfwidth,end+reach+halfwidth,halfwidth,arm[0]+lift,arm[1]+lift),installed):continue
            approach=(face+axis*lift+side*min(end,55)).round(3).tolist()
            return dict(tool=('open spanner' if open_end else 'ring spanner') if external else 'bit ratchet',side=side.round(5).tolist(),swing=turn,
                        toolLength=reach,headDiameter=round(2*radius,2),toolWidth=round(2*halfwidth,2),
                        toolPath=[approach,(face+axis*lift).round(3).tolist(),face.round(3).tolist()],**({} if external else {'model':'Proxxon 23158 micro bit ratchet'}))
        return None



def tool_face(p,shape):
    axis=np.asarray(p['m'][2::4],dtype=float);origin=np.asarray(p['m'][3::4],dtype=float)
    vertices,_=shape.tessellate(.05)
    height=max((np.array(v.toTuple())-origin)@axis for v in vertices)
    return (origin+height*axis).round(5).tolist(),axis.round(6).tolist()

def ring_counterhold(space, installed, nut_id, bolt_id, nut_face, bolt_face, nut_height, side, af=8., driver_hex=3.):
    """Sweep a straight ring spanner for this nut over the screw tip, plus the opposing hex driver in the screw head."""
    import math
    n=np.asarray(nut_face[1],dtype=float)
    o=np.asarray(nut_face[0])-n*nut_height
    driver_origin,driver_axis=map(np.asarray,bolt_face)
    side=np.asarray(side,dtype=float)
    if (abs(np.linalg.norm(side)-1.)>.001 or abs(side@n)>.001 or driver_axis@n>-.999
            or np.linalg.norm(np.cross(driver_origin-o,n))>.05):
        return None
    tip=max((np.asarray(v.toTuple())-o)@n for v in space.shapes[bolt_id].Vertices())
    # The projecting thread must emerge from the locking insert. Verify purchased thread leads separately.
    if tip<=nut_height:return None
    if space.blockers((installed|{nut_id})-{bolt_id},driver_origin,driver_axis,driver_hex/math.sqrt(3)+.25,85.,19.):
        return None
    # STAHLWILLE 41050809: 115 mm long, 12.5/14 mm ring diameters, 5.5 mm thick.
    # Enclose the outside profile including +0.1 mm radially and +0.2 mm in thickness. A smaller nut keeps this envelope
    # (a 7 mm ring is smaller still, so the check stays conservative); a larger one scales it.
    k=max(1.,af/8.)
    radius,thickness,width=6.35*k,5.7*k,14.2*k
    seat,entry=.50,tip+1.
    travel=50.
    for key in installed:
        box=space.bounds[key]
        far=np.array([getattr(box,a+('max' if d>=0 else 'min')) for a,d in zip('xyz',side)])
        travel=max(travel,(far-o)@side+radius+2.)
    def vec(x):return cq.Vector(*map(float,x))
    def envelopes(at,stroke,rise):
        wp=cq.Workplane(cq.Plane(origin=vec(at),xDir=vec(side),normal=vec(n)))
        ring=(wp.moveTo(stroke/2,0).slot2D(stroke+2*radius,2*radius) if stroke else wp.circle(radius))
        outer=ring.extrude(thickness+rise).val()
        shank=wp.moveTo((110.+stroke)/2,0).rect(110.+stroke,width).extrude(thickness+rise).val()
        hand=wp.workplane(offset=-10.).moveTo((75.+112.+stroke)/2,0).rect(37.+stroke,34.).extrude(26.+rise).val()
        return outer,shank,hand
    def clear(body,keys):
        b=body.BoundingBox()
        for key in keys:
            q=space.bounds[key]
            if any(getattr(b,a+'min')>getattr(q,a+'max')+.25 or getattr(q,a+'min')>getattr(b,a+'max')+.25 for a in 'xyz'):
                continue
            if body.distance(space.shapes[key])<.25:return False
        return True
    for at,stroke,rise in ((entry,travel,0.),(seat,0.,entry-seat)):
        ring,shank,hand=envelopes(o+n*at,stroke,rise)
        # Axial engagement intentionally surrounds the coaxial screw. The hand stays outside it.
        against=installed if stroke else installed-{bolt_id}
        if not (clear(ring,against) and clear(shank,against) and clear(hand,installed)):
            return None
    path=[o+entry*n+side*travel,o+entry*n,o+seat*n]
    return dict(tool='ring spanner',model='STAHLWILLE 21 41050809' if af==8 else f'{af:g} mm ring spanner',counterhold=bolt_id,
                driverHexMm=driver_hex,driverReachMm=85,minToolClearanceMm=.25,
                toolPath=[p.round(4).tolist() for p in path])


def open_counterhold(space, installed, nut_id, bolt_id, nut_face, bolt_face, nut_height, side, af=7., driver_hex=2.5,
                     thickness=3.5, width=13.5, past=2.5, slide=40.):
    """(9 Dec) An open-end spanner holds the nut from the side while a hex driver turns the screw from its head: the jaw
    (thickness along the nut axis, width across it, its tips `past` mm beyond the nut centre) slides on from `side` over `slide`
    mm and its handle leaves outwards; the driver must reach the screw head. Where a ring cannot drop over the screw tip."""
    import math
    n=np.asarray(nut_face[1],dtype=float);n=n/np.linalg.norm(n)
    side=np.asarray(side,dtype=float)
    if abs(np.linalg.norm(side)-1.)>.001 or abs(side@n)>.001:return None
    driver_origin,driver_axis=map(np.asarray,bolt_face)
    if space.blockers((installed|{nut_id})-{bolt_id},driver_origin,driver_axis,driver_hex/math.sqrt(3)+.25,85.,19.):
        return None
    centre=np.asarray(nut_face[0])-n*(nut_height/2.)
    reach=past+af*1.1+slide                                   # the jaw from its tips back past the head, plus its slide-out
    def vec(x):return cq.Vector(*map(float,x))
    plane=cq.Plane(origin=vec(centre-n*(thickness/2.)),xDir=vec(side),normal=vec(n))
    jaw=cq.Workplane(plane).center(-past+reach/2.,0).rect(reach,width).extrude(thickness).val()
    against=installed-{nut_id,bolt_id}
    b=jaw.BoundingBox()
    for key in against:
        q=space.bounds[key]
        if any(getattr(b,a+'min')>getattr(q,a+'max')+.25 or getattr(q,a+'min')>getattr(b,a+'max')+.25 for a in 'xyz'):
            continue
        if jaw.distance(space.shapes[key])<.25:return None
    path=[centre+side*(slide+af),centre]
    return dict(tool='open-end spanner',model=f'{af:g} mm open-end spanner',counterhold=bolt_id,driverHexMm=driver_hex,driverReachMm=85,
                minToolClearanceMm=.25,toolPath=[p.round(4).tolist() for p in path])

