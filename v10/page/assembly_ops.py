"""Compile station-based assembly instructions. Each operation has one moving item or joined unit."""
import re
from fnmatch import fnmatchcase
import numpy as np


def natural(key):
    return [int(s) if s.isdigit() else s for s in re.split(r'(\d+)', key)]


# Fastener kinds by the catalogue prototype the model gives each instance (cad8_base.fastener: proto 'kind_Md[xL]').
SCREWS = ('shcs', 'bhcs', 'bhcsf', 'fhcs', 'lhcs', 'hbolt')
HARDWARE = ('washer', 'washerL', 'nyloc', 'hnut', 'fnut', 'tnut', 'rivnut')
NUMBERS = {1: 'one', 2: 'two', 3: 'three', 4: 'four', 5: 'five', 6: 'six', 7: 'seven', 8: 'eight', 9: 'nine', 10: 'ten', 11: 'eleven', 12: 'twelve'}

FAST = dict(shcs='socket-head screw', bhcs='button-head screw', bhcsf='flanged button-head screw', fhcs='countersunk screw',
            hbolt='hex bolt', hnut='hex nut', fnut='flange nut', nyloc='locknut',
            washer='washer', washerL='large washer')


def label(p):
    proto = p.get('proto', '').split('_')
    if len(proto) == 2 and proto[0] in FAST:
        return proto[1].replace('x',' × ') + ' ' + FAST[proto[0]]
    return p['name'].split(' (')[0].split(':')[0]


class Guide:
    def __init__(self, parts, variant, check):
        self.parts = {p['id'].split('@')[0]:p for p in parts if (p.get('mesh') or p.get('proto'))
                      and all(p.get(k) in (None,'',v) for k,v in variant.items())}
        self.check = self.base_check = check
        self.pose = ''

        self.where = {}
        self.chapters = []
        self.station = 'board'


    def set_hinge_open(self,on):
        self.check=self.base_check.hinge_open() if on else self.base_check
        self.pose='hingeOpen' if on else ''
        self.parts={key:self.check.parts[part['id']] for key,part in self.parts.items()}

    def lock_hinge(self):
        self.set_hinge_open(False)
        near=self.keys('grip endp_l endp_r strut_l strut_r leaf_l leaf_r pin')+self.fasteners('strut_l strut_r',placed=True)
        op=self.op([], 'Turn the grip to its locked stop. Watch both strut tips enter their hinge-leaf notches together. Check that the hinge pin turns freely.',near=near,manual='articulate')
        op.update(poseClose=True, action='Lock the hinge')
        op['mechanismIds']=[key for key in op['context'] if self.base_check.parts[key]['body'] in ('grip','hookl','hookr')]
        boxes=[self.base_check.hinge_open().bounds[key] for key in op['context']]
        op['frame'][:3]=np.minimum(op['frame'][:3],np.min([b[:3] for b in boxes],axis=0)-8).tolist()
        op['frame'][3:]=np.maximum(op['frame'][3:],np.max([b[3:] for b in boxes],axis=0)+8).tolist()

    # ---- (9 Dec) fasteners come from the model's joint data, never from their ids: a renamed or resized screw cannot break the guide ----
    def kind(self, key):
        return self.parts[key].get('proto', '').split('_')[0]

    def hardware(self, key):
        """A washer, nut or pressed-in nut: rides on a screw; everything else a screw passes through is a joined part."""
        return self.kind(key) in HARDWARE or key.startswith('pem')

    def fasteners(self, *groups, exact=False, placed=False):
        """The screws that join these parts. Each group is a space-separated set of part patterns (never fastener ids). A screw
        qualifies when every group names one of the parts its shank passes through (its 'allow' list in the model, washers and nuts
        left out); exact: and each of those parts is in a group. placed: screws already in the guide (default: the ones still to fit)."""
        wanted = [group.split() for group in groups]
        found = []
        for key, part in self.parts.items():
            if self.kind(key) not in SCREWS or (key in self.where) != placed:
                continue
            joined = [a.split('@')[0] for a in part.get('allow', []) if a.split('@')[0] in self.parts and not self.hardware(a.split('@')[0])]
            if not all(any(fnmatchcase(a, pat) for a in joined for pat in group) for group in wanted):
                continue
            if exact and not all(any(fnmatchcase(a, pat) for group in wanted for pat in group) for a in joined):
                continue
            found.append(key)
        # None is an answer, not an error: these parts may be bonded, slipped on or captured by a later part. A fastener the recipe
        # never reaches still fails the guide in finish() ('Missing from guide'), so nothing is lost silently.
        return sorted(found, key=natural)

    def stack(self, screw):
        """The washers and nuts on this screw, from the model's links (their 'allow' names the screw, or the screw's names them),
        ordered from the head: head-side washers, then the far-side washers and the nuts."""
        p = self.parts[screw]
        axis = self.axis(screw); origin = np.array(p['m'][3::4])
        hardware = [k for k, q in self.parts.items() if k != screw and self.kind(k) in HARDWARE and
                    (screw in q.get('allow', []) or k in p.get('allow', []))]
        depth = lambda k: float((np.array(self.parts[k]['cg']) - origin) @ axis)
        washers = [k for k in hardware if 'washer' in self.kind(k)]
        head = sorted([k for k in washers if self.axis(k) @ axis > 0.95], key=depth, reverse=True)
        far = sorted(set(washers) - set(head), key=depth, reverse=True)
        nuts = sorted([k for k in hardware if k not in washers], key=depth, reverse=True)
        return dict(head=head, far=far, nuts=nuts)

    def keys(self, patterns):
        result = []
        for pat in patterns.split():
            hits = sorted((k for k in self.parts if fnmatchcase(k,pat)),key=natural)
            if not hits: raise ValueError('Missing selector: '+pat)
            result.extend(hits)
        return result

    def chapter(self,title,notes):
        self.chapters.append(dict(title=title,detail=notes,ops=[]))

    def ids(self, keys):
        return [self.parts[k]['id'] for k in keys]

    def op(self, keys, text, axis=None, near=(), travel=32, manual='', transfer=False, cue=None, path=None):
        keys=list(keys)
        if not transfer and set(keys) & self.where.keys():
            raise ValueError('Part already placed: '+str(keys))
        prior={k for k,s in self.where.items() if s==self.station} - set(keys)
        if isinstance(near,str): near=self.keys(near)
        mates={k for key in keys for k in self.parts[key].get('allow',[]) if k in prior}
        context=sorted((set(near)|mates)&prior,key=natural)
        if keys and not context and prior:
            c=np.mean([self.parts[k]['cg'] for k in keys],axis=0)
            context=sorted(prior,key=lambda k: (np.linalg.norm(np.array(self.parts[k]['cg'])-c), natural(k)))[:2]
        ids=self.ids(keys)
        meta=[self.parts[k] for k in keys]
        pick=label(meta[0]) if len(meta)==1 else ('Prepared '+self.where[keys[0]] if transfer and keys else ' + '.join(label(q) for q in meta[:2])) if meta else ''
        if len(meta)>2 and not transfer: pick+=' assembly'
        if len(meta)>1 and not transfer and len({label(q) for q in meta})==1:
            # (10 Dec, hardware:F12) parts of one name placed together: their count ('3 × Spacer sleeve M6', not 'Spacer sleeve M6 + Spacer sleeve
            # M6 assembly'), or, when they are the pieces of one bought part (one order line, a name each: a bearing's two rings), that part once
            names={q.get('name','') for q in meta}
            pick=(label(meta[0])+' (one part: '+', '.join(sorted(n.rsplit(': ',1)[-1] for n in names))+')'
                  if len({q.get('bom') for q in meta})==1 and len(names)==len(meta) and all(': ' in n for n in names) else f'{len(meta)} × {label(meta[0])}')
        # The source station stays visible during a removal.
        if manual=='remove' and keys:
            source=self.where[keys[0]]
            prior={k for k,s in self.where.items() if s==source}-set(keys)
            context=sorted((set(near)|set(self.parts[keys[0]].get('allow',[])))&prior,key=natural)

        op=dict(text=text,ids=ids,station=self.station,context=self.ids(context),mode=manual or 'place',pick=pick,files=sorted({q['file'] for q in meta if q.get('file')}))
        if cue:op['cue']=cue
        if self.pose: op['pose']=self.pose
        if path is not None and prior:
            # (9 Dec) An authored multi-segment approach: cumulative offsets from the seated position, start first, ending at 0
            # (lift, push, drop). Every segment is checked against the station; the guide draws it as one bent arrow.
            points=[np.asarray(q,dtype=float).round(5) for q in path]
            if np.linalg.norm(points[-1])>1e-9:points.append(np.zeros(3))
            obstacles=set(self.ids(prior))
            blocked=next((hit for a,b in zip(points,points[1:]) if (hit:=self.check.path(ids,obstacles,a.tolist(),end=b.tolist()))),None)
            if blocked:
                pairs=[[m,n] for m in ids for n in sorted(obstacles)
                       if any(self.check.path([m],{n},a.tolist(),end=b.tolist()) for a,b in zip(points,points[1:]))]
                op.update(mode='seated',obstruction=blocked,obstructionName=label(self.parts[blocked.split('@')[0]]),
                          fitPairs=pairs or [[ids[0],blocked]],entryOffset=points[0].tolist())
            else:
                op.update(mode='slide',offset=points[-2].tolist(),waypoints=[q.tolist() for q in points])
            axis=None
        if axis is not None and prior:
            direction=np.array(axis,dtype=float)
            direction/=np.linalg.norm(direction)
            offset=(direction*travel).round(5).tolist()
            obstacles=set(self.ids(prior))
            blocked=self.check.path(ids,obstacles,offset)
            if blocked and not self.check.path(ids,obstacles,(direction*.35).tolist()):
                # Try an entry through a side opening, followed by the authored
                # final insertion. Both complete segments must clear the assembly.
                lateral=[]
                for a in ((0,1,0),(1,0,0),(0,0,1)):
                    side=np.array(a)-direction*(direction@a)
                    if np.linalg.norm(side)>.8:
                        side=side/np.linalg.norm(side)
                        lateral.extend([side,-side])
                tip_seats=[]
                if len(meta)==1 and meta[0].get('proto','').split('_')[0] in ('washer','washerL'):
                    # To enter sideways, the closest face of the washer must first clear the tip.
                    washer_vertices=self.check.meshes[ids[0]][0]
                    for mate in sorted(mates):
                        bolt=self.parts[mate]
                        if not re.fullmatch(r'(?:fhcs|shcs|hbolt|bhcsf?|lhcs)_M[0-9.]+x[0-9.]+',bolt.get('proto','')):
                            continue
                        if abs(self.axis(mate)@direction)<.999:
                            continue
                        separation=np.array(bolt['m'][3::4])-np.array(meta[0]['m'][3::4])
                        if np.linalg.norm(np.cross(separation,direction))>.08:
                            continue
                        bolt_vertices=self.check.meshes[bolt['id']][0]
                        clear_tip=float((bolt_vertices@direction).max()-(washer_vertices@direction).min())+1.
                        if clear_tip>1.:
                            tip_seats.append(clear_tip)
                entry_distance={}
                if tip_seats:
                    obstacle_bounds=np.array([self.check.bounds[obj] for obj in obstacles])
                    for side in lateral:
                        outside=np.where(side>=0,obstacle_bounds[:,3:],obstacle_bounds[:,:3])@side
                        first=float(outside.max()-(washer_vertices@side).min())+1.
                        entry_distance[tuple(side)]=max(0.,first)
                    lateral.sort(key=lambda side:entry_distance[tuple(side)])
                # (9 Dec) also longer side approaches from outside the assembly and a shorter last stroke (a nut's own height):
                # a deck nut comes in 50 mm from outside, then 6.6 mm along its screw.
                for seat in [*tip_seats,24,16,10,8,6]:
                    last=(direction*seat).round(5)
                    if self.check.path(ids,obstacles,last): continue
                    for side in lateral:
                        for reach in sorted({max(36,travel,entry_distance.get(tuple(side),0.)),60.,100.}):
                            start=(last+side*reach).round(5)
                            if not self.check.path(ids,obstacles,start,end=last):
                                op['waypoints']=[start.tolist(),last.tolist(),[0,0,0]]
                                if seat in tip_seats:op['washerPastTip']=True
                                op['text']+=' Bring it in from the side first, then line it up and seat it.'
                                blocked,offset=None,last.tolist()
                                break
                        if not blocked: break
                    if not blocked: break
            if not blocked and not op.get('waypoints') and len(meta)==1 and meta[0].get('proto','').split('_')[0] in ('hnut','nyloc','fnut') and abs(self.axis(keys[0])@direction)>.999:
                # The last nut on a stop can be inverted. Use the actual travel
                # direction and the tip of its coaxial bolt for thread engagement.
                centre=np.array(meta[0]['m'][3::4])
                possible=[]
                for b in prior:
                    bp=self.parts[b]
                    if 'x' not in bp.get('proto','') or abs(self.axis(b)@direction)<.999: continue
                    v=np.array(bp['m'][3::4])-centre
                    if np.linalg.norm(np.cross(v,direction))<.08 and self.axis(b)@direction<-.999:
                        possible.append(b)
                if possible:
                    bolt=min(possible,key=lambda b:np.linalg.norm(np.array(self.parts[b]['cg'])-centre))
                    depth=max(0.,((self.check.meshes[self.parts[bolt]['id']][0]-centre)@direction).max())
                    if depth>0 and not self.check.path(ids,obstacles,offset,spin=True):
                        diameter=int(meta[0]['proto'].split('_M')[1])
                        op['turn']=dict(axis=direction.tolist(),centre=centre.tolist(),pitch={3:.5,4:.7,5:.8,6:1,8:1.25,10:1.5,12:1.75}[diameter],depth=round(depth,2))
            if blocked:
                pairs=[[m,n] for m in ids for n in sorted(obstacles) if self.check.path([m],{n},offset)]
                if not pairs: raise ValueError('Missing obstruction for '+str(ids))
                op.update(mode='seated',obstruction=blocked,obstructionName=label(self.parts[blocked.split('@')[0]]),fitPairs=pairs,entryOffset=offset)
            else:
                op.update(mode='slide',offset=offset)
                if manual=='remove': op['withdraw']=True
        if manual=='remove': op['removal']=True
        if keys and not transfer and keys[0] in ('axr','axf'):
            # (10 Dec, final fix round; order review fasteners:F6, assembly-guide:F7) what the CAD needs of either axle bolt, as its order line's arrival check
            # says it (sourcing8 axbolt100 / axbolt130; cad8_rear, cad8_front): a full Ø10 shank to 66 mm below the head's top face. Until 10 Dec the rear
            # one asked for 95 mm of plain shank, more than a standard DIN 7991 M10 x 130 has (about 90); and the check printed nowhere on its step
            check=('Check the axle bolt first: its head at most 20 mm across, and a full Ø10 shank (the caliper reads 9.8 to 10.0) to at least 66 mm '
                   'below the head\'s top face. Its head must sit flush.')
            op['text']+=' '+check
            op['seatingNote']=check
        frame_ids=ids or self.ids(context)
        op['frame']=None
        direction=np.array(axis if axis is not None else (1,.6,1),dtype=float)
        if frame_ids:
            boxes=[self.check.bounds[k] for k in frame_ids]
            lo=np.min([b[:3] for b in boxes],axis=0)
            hi=np.max([b[3:] for b in boxes],axis=0)
            path=np.array(op.get('waypoints',[[0,0,0],op.get('offset',[0,0,0])]))
            op['frame']=np.r_[lo+path.min(axis=0)-8,hi+path.max(axis=0)+8].round(2).tolist()
        # View the exposed face obliquely so axial movement remains legible.
        eye=direction+.65*np.array([1.,.55, .4 if abs(direction[2])<.6 else 0])
        op['camera']=[round(np.degrees(np.arctan2(eye[2],eye[0])),1),round(np.degrees(np.arctan2(eye[1],np.hypot(eye[0],eye[2]))),1)]
        self.chapters[-1]['ops'].append(op)
        for k in keys: self.where[k]=self.station
        return op

    def inspect(self,key,text):
        """Show one loose part without moving it into the assembly state."""
        op=self.op([],text,manual='inspect')
        p=self.parts[key]
        item=p['id']
        bounds=self.check.bounds[item]
        op.update(station='parts tray',inspectIds=[item],pick=label(p),files=[p['file']] if p.get('file') else [],
                  frame=np.r_[bounds[:3]-3,bounds[3:]+3].round(2).tolist())

    def add(self, patterns,text,axis=None,near=(),travel=32,group=False,manual='',cue=None):
        keys=self.keys(patterns)
        for item in ([keys] if group else [[k] for k in keys]):
            self.op(item,text,axis,near,travel,manual,cue=cue)

    def transfer(self, source,text,axis=None,near=(),travel=60,cue=None,path=None):
        keys=[k for k,s in self.where.items() if s==source]
        if not keys: raise ValueError('Empty bench station '+source)
        return self.op(keys,text,axis,near,travel,'alignment',True,cue=cue,path=path)

    def note(self,text,near='',cue=None):
        self.op([],text,near=near,manual='check',cue=cue)

    def axis(self,k):
        return np.array(self.parts[k]['m'][2::4])

    def loaded(self,screw,washers,text,near=(),travel=None,cue=None):
        """Load loose head-side rings on a supported screw on the bench, then insert the packet."""
        p=self.parts[screw];origin=np.asarray(p['m'][3::4]);axis=self.axis(screw);axis=axis/np.linalg.norm(axis)
        vertices=self.check.meshes[p['id']][0]
        tip=((vertices-origin)@axis).min()
        ordered=sorted(washers,key=lambda k:float((np.asarray(self.parts[k]['cg'])-origin)@axis),reverse=True)
        prepare=[];installed={p['id']};next_start=tip-6.;seat=0.
        for key in ordered:
            part=self.parts[key];points=self.check.meshes[part['id']][0];z=(points-origin)@axis
            centre=(points.min(axis=0)+points.max(axis=0))*.5
            if np.linalg.norm(np.cross(centre-origin,axis))>.12 or abs(z.max()-seat)>.12 or z.min()<tip-.12:
                raise ValueError(f'{key} is not a continuous coaxial head-side stack on {screw}.')
            seat=z.min()
            offset=(axis*(next_start-z.max())).round(5).tolist()
            if self.check.path([part['id']],installed,offset):
                raise ValueError(f'{key} cannot slide onto {screw} from the free end.')
            prepare.append(dict(id=part['id'],fromTip=offset))
            next_start-=float(z.max()-z.min())+5.
            installed.add(part['id'])
        travel=max(travel or 0.,-next_start+16.)
        op=self.op([screw,*ordered],text,axis,near,travel=travel,cue=cue)
        op['carrier']=p['id'];op['prepare']=prepare
        names=[label(self.parts[k]) for k in ordered]          # (in the order they slide on: the first ends under the head)
        if len(set(names))>1:
            # (10 Dec, fasteners: the motor step) washers of different kinds are named one by one ('+ M4 washer + M4 large washer'), never counted
            # as one kind ('+ 2 × M4 washer' read as two of the same)
            op['pick']=label(p)+' + '+' + '.join(names)
            op['text']='On the bench, slide '+', then '.join('the '+n for n in names)+', one at a time, over the free tip to the head. '+op['text']          # (' to the head. ' ends the loading words: the step card keeps the fitting words after it)
        else:
            op['pick']=label(p)+' + '+(str(len(ordered))+' × ' if len(ordered)>1 else '')+names[0]
            op['text']='On the bench, slide '+('the washer' if len(ordered)==1 else f'all {len(ordered)} washers, one at a time')+' over the free tip to the head. '+op['text']
        return op

    def tools(self,op,fasteners,final=False):
        # Geometry checks run on the station state at this operation, before later parts obscure it.
        op['toolRequest']=dict(ids=self.ids(fasteners),installed=self.ids([k for k,s in self.where.items() if s==self.station]),final=final)

    def pocket_entry(self,nut,preferred,travel):
        """Try the open faces of a cut pocket against the complete station assembly."""
        installed = {key for key, station in self.where.items() if station == self.station}
        obstacles = set(self.ids(installed))
        moving = self.ids([nut])
        if not self.check.path(moving, obstacles, np.asarray(preferred) * travel):
            return preferred

        for key in self.parts[nut].get('allow', []):
            if key not in installed or self.parts[key].get('proc') != 'LASER':
                continue
            vertices, triangles, _ = self.check.meshes[self.parts[key]['id']]
            surface = vertices[triangles]
            normals = np.cross(surface[:, 1] - surface[:, 0], surface[:, 2] - surface[:, 0])
            areas = np.linalg.norm(normals, axis=1)
            valid = areas > 1.e-7
            if not np.any(valid):
                continue
            normals = normals[valid] / areas[valid, None]
            # Group both faces of each parallel plane regardless of triangle winding.
            major = np.abs(normals).argmax(axis=1)
            normals[normals[np.arange(len(normals)), major] < 0] *= -1
            directions, indices = np.unique(normals.round(3), axis=0, return_inverse=True)
            dominant = directions[np.bincount(indices, weights=areas[valid]).argmax()]
            dominant /= np.linalg.norm(dominant)
            if abs(dominant @ self.axis(nut)) > .01:
                continue
            for candidate in (dominant, -dominant):
                if not self.check.path(moving, obstacles, candidate * travel):
                    return candidate
        return preferred

    def joint(self, screws, target, tee=None, tools=False):
        # (9 Dec) Phase by phase across the joint's screws, as a builder works and as IKEA draws it: all pocket nuts, then all
        # screws, then all far-side washers, then all nuts. Identical steps sit together, so the guide shows each once ("4 x").
        plans=[];claimed=set()
        for screw in (self.keys(screws) if isinstance(screws, str) else screws):
            p=self.parts[screw]
            hardware=[k for k,q in self.parts.items() if k not in self.where and k not in claimed and k!=screw and
                      q.get('proto','').split('_')[0] in ('washer','washerL','fnut','hnut','nyloc') and
                      (screw in q.get('allow',[]) or k in p.get('allow',[]))]
            claimed.update(hardware)
            axis=self.axis(screw)
            origin=np.array(p['m'][3::4])
            def depth(k,origin=origin,axis=axis): return (np.array(self.parts[k]['cg'])-origin)@axis
            washers=[k for k in hardware if 'washer' in self.parts[k]['proto']]
            head=sorted([k for k in washers if self.axis(k)@axis>0.95],key=depth)
            nuts=[k for k in hardware if k not in washers]
            pocket=nuts[:] if tee is not None else []
            plans.append(dict(screw=screw,p=p,axis=axis,depth=depth,washers=washers,head=head,
                              nuts=[k for k in nuts if k not in pocket],pocket=pocket))
        for plan in plans:
            for k in plan['pocket']:
                text=('Seat the flange nut sideways in the open pocket of '+target+'.' if self.kind(k)=='fnut' else
                      'Seat the '+label(self.parts[k])+' in the open pocket of '+target+'.')
                self.op([k],text+' Keep its bore aligned with the screw hole.',self.pocket_entry(k,tee,18),travel=18)
        for plan in plans:
            p=plan['p']
            length=re.search(r'x(\d+(?:\.\d+)?)',p['proto'])
            travel=(float(length[1]) if length else 20)+12
            text=('Insert the '+label(p)+' into '+target+' from the head side. Start the thread by hand.' if not plan['nuts'] else
                  'Feed the '+label(p)+' through '+target+' until its head seats.')
            op=self.loaded(plan['screw'],plan['head'],text,travel=travel) if plan['head'] else self.op([plan['screw']],text,plan['axis'],travel=travel)
            if tools:
                self.tools(op,[plan['screw']])
        for plan in plans:
            for k in sorted(set(plan['washers'])-set(plan['head']),key=plan['depth'],reverse=True):
                self.op([k],'Slip the '+label(self.parts[k])+' over the exposed thread on the far side of '+target+'.',-plan['axis'],[plan['screw']])
        for plan in plans:
            for k in sorted(plan['nuts'],key=plan['depth'],reverse=True):
                self.op([k],'Start the '+label(self.parts[k])+' on the exposed thread of '+target+'. Hold the head while turning the nut.',-plan['axis'],[plan['screw']])

    def finish(self):
        missing=self.parts.keys()-self.where.keys()
        if missing: raise ValueError('Missing from guide: '+', '.join(sorted(missing)))
        if set(self.where.values())!={'board'}: raise ValueError('Unjoined subassembly')
        seen=set()
        for chapter in self.chapters:
            items={}
            for op in chapter['ops']:
                for key in op['ids']:
                    if key in seen: continue
                    seen.add(key)
                    part=self.parts[key.split('@')[0]]
                    k=(label(part),part.get('file') or '')
                    items[k]=items.get(k,0)+1
            chapter['items']=[dict(name=k[0],file=k[1],qty=n) for k,n in sorted(items.items())]
        return self.chapters
