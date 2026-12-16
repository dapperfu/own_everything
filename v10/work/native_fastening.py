"""Plan fastening at the station where the threaded pair is actually engaged."""
import math
import re
import numpy as np


def primary(part):
    mates=part.get('mates',[])
    return next((m for m in mates if m.get('primary')),next(iter(mates),{}))


def kind(key,parts):
    p=parts[key]
    master=parts.get(p.get('instanceOf'),p)
    if not (master.get('manufacturing',{}).get('purchase') or primary(p).get('fastening')):
        return ''
    name=' '.join((master.get('name',''),p.get('name',''))).lower()
    if re.search(r'\b(?:thumb|wing|hand)[ -]?(?:screw|nut|knob)\b',name):return 'hand'
    # Pins, clips and ties fitted and locked by hand or with pliers (8 Dec: a split pin was held as a 'loose screw').
    if re.search(r'\b(?:split|cotter|hitch|linch|lynch|r|hair|safety|quick[ -]?release|ball[ -]?lock)[ -]?(?:pins?|clips?)\b|\bcirclips?\b|\bretaining rings?\b|\b(?:zip|cable)[ -]?ties?\b',name):return 'hand'
    # The item's own noun comes first: 'Washer ISO 7089 5, lower bottle bolt' is a washer, 'Hex nut with washer face' a nut (9 Dec).
    nouns=[(m.start(),{'washer':'washer','washers':'washer','nut':'nut','nuts':'nut'}.get(m.group(1),'screw'))
           for m in re.finditer(r'\b(?:lock|cap|set|grub|hex|machine|wood|shoulder)?[ -]?(washers?|nuts?|bolts?|screws?)\b',name)]
    return min(nouns)[1] if nouns else ''


def hex_seat(kernel):
    """Recognize a finished regular hex extrusion with a concentric cylindrical through-hole."""
    fs=kernel.get('features',[])
    if [f['type'] for f in fs]!=['profile','hole'] or any('plane' in f or 'depth' in f['args'] for f in fs):return None
    stock,hole=[f['args'] for f in fs]
    if len(stock['rings'])!=1 or len(stock['rings'][0])!=6:return None
    corners=np.asarray(stock['rings'][0],float)
    center=corners.mean(axis=0)
    radial=corners-center
    radii=np.linalg.norm(radial,axis=1)
    sides=np.linalg.norm(corners-np.roll(corners,1,axis=0),axis=1)
    radius=radii.mean()
    if radius<.1 or max(np.max(abs(radii-radius)),np.max(abs(sides-radius)))>.001:return None
    if np.linalg.norm(center-[hole['x'],hole['y']])>.001:return None
    width=math.sqrt(3)*radius
    if hole['diameter']>=width:return None
    return (center,float(stock['height']),round(width,5))


def to_world(frame,point,axis):
    frame=np.asarray(frame,float)
    return frame[:3,:3]@point+frame[:3,3],frame[:3,:3]@axis


def restrained_hex(shape,receiver,center,direction):
    # A circular pocket permits a hex to spin. Require a clear seated fit and
    # positive material at both half-index rotations around the nut's bore.
    if shape.intersect(receiver).Volume()>1e-4:return False
    return all(shape.rotate(tuple(center),tuple(center+direction),angle).intersect(receiver).Volume()>1e-4
               for angle in (-30,30))


def holds(op,reason):
    previous=op.get('toolHold','')
    if reason and reason not in previous:op['toolHold']=' '.join(filter(None,[previous,reason]))


def axial_span(check,spec,axis):
    """(9 Dec) the interval a checked tool envelope covers along the fastener axis, or None when it is not bounded there.
    A straight driver: its shaft and handle cylinder from the drive face outwards, at any angle (a spanner slid in from the side
    authored as a straight envelope too); a ring or open-end spanner: its head and handle swing in a slab at the hex; a deep
    socket: from its engagement out past its extension and handle."""
    face=np.asarray(check['face'],float);a=np.asarray(check['axis'],float);a/=np.linalg.norm(a)
    f=float(face@axis);c=float(a@axis);eng=float(spec.get('socketEngagement') or 0)
    if check.get('straightApproach'):
        radius=max(float(spec.get('diameter') or 0),float(spec.get('handleDiameter') or 0))/2
        side=radius*math.sqrt(max(0.,1-c*c));ends=(f-c*eng,f+float(spec.get('length',check.get('shaftMm',150)))*c)
        return min(ends)-side,max(ends)+side
    if abs(c)<.99999:return None
    tool=check.get('tool')
    if tool in ('ring spanner','open spanner'):
        inner=-min(eng-.035,7.);ends=(f+c*inner,f+c*(inner+8+(0 if tool=='open spanner' else 24)))
    elif tool=='deep socket':ends=(f-c*eng,f+c*(float(check.get('socketLengthMm',50))+float(check.get('extensionMm',150))+20))
    elif tool=='bit ratchet':ends=(f,f+c*23)
    else:return None
    return min(ends),max(ends)


def check_tool(space,installed,key,tool,frame,names):
    face,axis=to_world(frame,tool['face'],tool['axis'])
    check=dict(id=key,face=face.tolist(),axis=axis.tolist(),shaftMm=tool['length'],blockedBy=[])
    if 'socketEngagement' in tool:
        info={}
        socket=space.deep_socket(installed,face,axis,tool['hexMm'],tool['socketEngagement'],info)
        if not socket:
            # (9 Dec) no measured deep socket of this size, or no room for one: a ring spanner dropped on, else an open-end
            # spanner slid on from the side, each checked through its whole swing (the board guide's fallback).
            for open_end in (False,True):
                socket=space.indexed_tool(installed,face,axis,tool['hexMm'],True,tool['socketEngagement'],open_end=open_end)
                if socket:
                    socket.update(hexMm=tool['hexMm'],shaftMm=tool['length'],socketBlocked=info.get('reason',''))
                    break
        if socket:check.update(socket)
        else:
            check.update(tool='socket',hexMm=tool['hexMm'],blockedBy=info['blockedBy'])
            blockers=', '.join(names[k]['name'] for k in info['blockedBy'])
            return check,info['reason']+(' '+blockers+'.' if blockers else '')+' A ring or open-end spanner has no room to swing either.'
    else:
        radius=tool['diameter']/2
        blockers=space.blockers(installed,face,axis,radius,tool['length'],tool.get('handleDiameter',tool['diameter'])/2)
        check.update(tool='driver',blockedBy=blockers)
        if tool.get('hexMm'):
            check.update(tool='hex bit',hexMm=tool['hexMm'],handleDiameter=tool.get('handleDiameter',tool['diameter']))
            alternate=space.indexed_tool(installed,face,axis,tool['hexMm'],False) if blockers else None
            if alternate:check.update(alternate,straightBlockedBy=blockers,blockedBy=[])
        if check['blockedBy']:
            # (9 Dec) a straight driver envelope only: with the hex size and its engagement a socket, a ring spanner and an
            # open-end spanner slid on from the side are checked too (the kart's clamp nuts were authored as 250 mm rods)
            hint='' if tool.get('hexMm') else ' To check a socket or a spanner slid on from the side instead, give the tool hexMm and socketEngagement.'
            return check,'The driver approach is blocked by '+', '.join(names[k]['name'] for k in blockers)+'.'+hint
    if 'toolPath' not in check:
        reach=min(38,check.get('socketLengthMm',check['shaftMm']))
        check['toolPath']=[(face+axis*reach).round(5).tolist(),face.round(5).tolist()]
        check['straightApproach']=True
    return check,''


class Fastening:
    def __init__(self,parts,resolved,shapes,joints):
        self.parts=parts
        self.resolved=resolved
        self.shapes=shapes
        self.kinds={key:kind(key,parts) for key in parts}
        self.screws_with_nuts={m['part'] for key,c in parts.items() if self.kinds[key]=='nut' for m in [primary(c)] if 'part' in m}
        self.steps={}
        self.tools={}
        for key,joint in joints.items():
            parent=joint.get('part')
            if parent not in resolved or key not in resolved:continue
            category=self.kinds[key]
            if not (category or joint.get('tool') or joint.get('fastening')):continue
            mode=joint.get('fastening')
            if category=='washer' and not joint.get('tool'):continue          # clamped by its screw: never tightened, captured or keyed itself
            if mode=='bond':
                self.steps[key]='bond'          # (9 Dec) glued or bonded: no tool, clamped while the adhesive sets
                continue
            if category=='hand' and mode in (None,'insert','hand'):
                self.steps[key]='hand'          # a split pin, clip or thumb screw is fitted and locked by hand at its own step
                continue
            if mode=='insert' or (not mode and category=='screw' and key in self.screws_with_nuts):
                self.steps[key]='insert' if key in self.screws_with_nuts else 'unassigned'
                continue
            if mode=='hand' or (not mode and category=='hand'):
                # (9 Dec) a part that is no screw or nut (a bearing slid on, a wooden arm, a glued disc) declared 'hand' is simply fitted
                # by hand; only a screw or nut said to be 'hand' still needs its hand-operated fitting described
                self.steps[key]='hand' if category in ('hand','') else 'unknown-hand'
                continue
            self.steps[key]='tighten'
            hexagon=hex_seat(resolved[key]) if category=='nut' or mode=='capture' else None
            if mode=='capture' or (category=='nut' and joint.get('retention')=='preload' and not joint.get('tool')):
                captured=False
                if hexagon:
                    center,_,_=hexagon
                    center,axis=to_world(resolved[key]['frame'],[*center,0],[0,0,1])
                    captured=restrained_hex(shapes[key],shapes[parent],center,axis)
                self.steps[key]='capture' if captured else 'unknown-capture'
                continue
            if category=='nut' and not mode and not joint.get('tool') and hexagon and parent in shapes:
                # (9 Dec) any hex nut whose slot or pocket walls jam it when turned (within about 0.3 mm of its flats) is held by
                # them: no spanner on it, the screw is turned from the other side
                center,_,_=hexagon
                center,axis=to_world(resolved[key]['frame'],[*center,0],[0,0,1])
                if restrained_hex(shapes[key],shapes[parent],center,axis):
                    self.steps[key]='capture'
                    continue
            authored=joint.get('tool')
            if authored:
                self.tools[key]=authored
                continue
            if not hexagon or not joint.get('axis'):continue
            center,height,width=hexagon
            approach=np.asarray(resolved[parent]['frame'])[:3,:3]@joint['axis']
            local=np.asarray(resolved[key]['frame'])[:3,:3].T@approach
            if abs(local[2])<.99999:continue
            sign=1 if local[2]>0 else -1
            self.tools[key]=dict(face=[*map(float,center),height if sign>0 else 0],axis=[0,0,sign],
                                 diameter=width,length=150,hexMm=width,socketEngagement=height)

    def verify(self,key,joint,space,installed,op):
        # This is also called for alternative bench sequences the planner evaluates.
        tool=self.tools.get(key)
        if not tool:return
        check,reason=check_tool(space,installed,key,tool,self.resolved[key]['frame'],self.parts)
        check['basis']='Authored tool envelope' if 'tool' in joint else 'Measured CAD hex and registered socket'
        op['toolChecks']=[check]
        if reason:op['accessHold']=' '.join(filter(None,(op.get('accessHold'),reason)))

    def finish(self,key,joint,op,space,installed):
        mode=self.steps.get(key)
        if not mode:return
        op['fasteningMode']=mode
        if mode=='capture':
            op['fasteningCue']='Seat the nut in the keyed pocket. Its flats resist rotation here.'
            return
        if mode=='insert':
            op['fasteningCue']='Insert the screw. Tighten when its mating nut is fitted.'
            return
        if mode=='hand':
            op['fasteningCue']='Operate by hand.' if self.kinds[key]=='hand' else 'Fit it by hand.'
            return
        if mode=='bond':
            op['fasteningCue']='Glue it in place and clamp it until the adhesive has set.'
            return
        if mode=='unknown-hand':
            return holds(op,'Specify the hand-operated fitting or provide the tightening tool for this hardware.')
        if mode=='unknown-capture':
            return holds(op,'Specify how this part is held against rotation. The modeled receiver does not establish a keyed seat.')
        if mode=='unassigned':
            return holds(op,'Identify the later step that retains this loose fastener (its nut, pin or clip).')
        if not op.get('toolChecks'):
            if self.tools.get(key):self.verify(key,joint,space,installed,op)
            else:holds(op,'Specify the drive face, tool axis, shaft and handle envelope to check tightening access.')
        tool=self.tools.get(key,{})
        if (self.kinds[key] or joint.get('fastening')) and tool and not tool.get('socketEngagement') and not tool.get('handleDiameter'):
            holds(op,'Specify the tightening tool handle diameter. Only its shaft approach has been checked.')
        parent=joint.get('part')
        opposite=joint.get('counterhold')
        if not opposite and self.kinds[key]=='nut' and parent:
            receiver=primary(self.parts[parent])
            if self.kinds[parent]=='screw' and receiver.get('tool'):
                opposite=dict(part=parent,tool=receiver['tool'])
            elif self.kinds[parent]=='screw':
                holds(op,'Specify the driver face, shaft and handle envelope on the mating screw for its counterhold.')
            else:
                holds(op,'Specify how the mating screw or shaft is held against rotation while tightening.')
        if not opposite:return
        other=opposite['part']
        if other not in installed:
            return holds(op,'Fit the opposing component before checking its counterhold.')
        check,reason=check_tool(space,(installed|{key})-{other},other,opposite['tool'],self.resolved[other]['frame'],self.parts)
        check['role']='counterhold'
        if not opposite['tool'].get('socketEngagement') and not opposite['tool'].get('handleDiameter'):
            holds(op,'Specify the counterhold handle diameter. Only its shaft approach has been checked.')
        drives=op.get('toolChecks',[])
        if not reason and drives:
            # Opposed, axially separated envelopes cannot hit each other when both
            # approach straight from the exterior. Other setups need a joint envelope.
            main=drives[0];axis=np.asarray(main['axis']);gap=np.asarray(main['face'])-check['face']
            engagement=sum(t.get('socketEngagement') or 0 for t in (self.tools[key],opposite['tool']))
            opposed=(main.get('straightApproach') and check.get('straightApproach') and
                     np.dot(axis,check['axis'])<-.99999 and np.dot(gap,axis)>engagement+.05)
            # (9 Dec) or each envelope lies in its own slab across the fastener axis (a ring spanner on the nut, a spanner
            # slid in from the side on the far nut of an axle): two disjoint slabs never meet, whatever swings inside them
            spans=None
            if not opposed and joint.get('axis') and parent in self.resolved:
                n=np.asarray(self.resolved[parent]['frame'])[:3,:3]@np.asarray(joint['axis'],float);n=n/np.linalg.norm(n)
                spans=[axial_span(main,self.tools[key],n),axial_span(check,opposite['tool'],n)]
            if not opposed and not (spans and all(spans) and (spans[0][0]>spans[1][1]+.05 or spans[1][0]>spans[0][1]+.05)):
                reason='Check simultaneous clearance of the turning tool and counterhold.'
        op.setdefault('toolChecks',[]).append(check)
        if reason:holds(op,'Counterhold: '+reason)
