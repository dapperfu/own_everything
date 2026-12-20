"""Generate a project manual from the saved components, placements, and insertion directions."""
import hashlib
import json
from pathlib import Path
import sys
import zlib

ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'page'),str(ROOT/'model')]
from cad_history import rev,resolve,encode,review_folder,assembly_cache,outside_assembly,squeeze,designed
from projects import BOARD,ROOT as PROJECTS,database,project,guide_lock
from assembly_story import make_story
from assembly_pdf import build_guides
from assembly_sweep import path_proof
from feature_cad import make
from native_fastening import Fastening, kind, holds, primary
import kernel_log
import numpy as np


class ReviewedMotion:
    """Check each translated stroke against parts already on the receiving bench."""

    def __init__(self, parts, meshes, locations, solids):
        self.parts = parts
        self.meshes = meshes
        self.solids = dict(solids)
        self.mesh_solids = {}
        self.sweeps = {}
        self.locations = dict(locations)

    def shape(self, key):
        if key not in self.solids:
            part = self.parts[key]
            self.solids[key] = make(resolve(self.parts, [key])[key], part=key) if part.get('tip') else None
        return self.solids[key]

    def mesh_solid(self, key):
        if key not in self.mesh_solids:
            import manifold3d as md
            vertices, faces, _ = self.meshes[key]
            mesh = md.Mesh64(np.ascontiguousarray(vertices, dtype=np.float64),
                             np.ascontiguousarray(faces, dtype=np.uint64))
            mesh.merge()
            solid = md.Manifold(mesh)
            self.mesh_solids[key] = solid if solid.status() == md.Error.NoError and solid.volume() > 0 else None
        return self.mesh_solids[key]

    def contact(self, moving, fixed, path, clearance):
        a, b = self.shape(moving), self.shape(fixed)
        if a is not None and b is not None:
            ba, bb = a.BoundingBox(), b.BoundingBox()
            low = [ba.xmin, ba.ymin, ba.zmin]
            high = [ba.xmax, ba.ymax, ba.zmax]
            fixed_low, fixed_high = [bb.xmin, bb.ymin, bb.zmin], [bb.xmax, bb.ymax, bb.zmax]
        else:
            va, vb = self.meshes[moving][0], self.meshes[fixed][0]
            low, high, fixed_low, fixed_high = va.min(0), va.max(0), vb.min(0), vb.max(0)
        # Work backwards so a seated interference is always reported before a path conflict.
        for n in range(len(path)-1, -1, -1):
            end = path[n]
            start = path[max(n-1, 0)]
            if (np.any(high + np.maximum(start, end) < fixed_low) or
                    np.any(low + np.minimum(start, end) > fixed_high)):
                continue
            native = a is not None and b is not None
            if native:
                def measure(position, area=False):
                    piece = a.translate(tuple(position)) if np.any(position) else a
                    overlap = piece.intersect(b)
                    size = overlap.Volume()
                    centre = list(overlap.Center().toTuple()) if size > 1e-4 else None
                    return (float(size), centre, float(overlap.Area())) if area else (float(size), centre)
            else:
                first, second = self.mesh_solid(moving), self.mesh_solid(fixed)
                if first is None or second is None:
                    return dict(moving=moving, obstacle=fixed, reason='The saved mesh is not a closed solid.')

                def measure(position):
                    overlap = first.translate(tuple(position)) ^ second
                    size = overlap.volume()
                    centre = None
                    if size > 1e-4:
                        bounds = np.asarray(overlap.bounding_box()).reshape(2, 3)
                        centre = bounds.mean(axis=0).tolist()
                    return float(size), centre

            interference = squeeze(self.parts, moving, fixed)
            if interference and native and n == len(path)-1:
                volume, centre, area = measure(end, area=True)
                if volume > 1e-4 and designed(volume, area, interference):
                    return None          # (the declared snap or press fit: seated in its squeeze, pushed in over the last stroke)
            volume, centre = measure(end)
            if not np.isfinite(volume):
                if native:          # (the kernel's common of two placed solids: the step is shown as unverified)
                    kernel_log.record(kernel_log.attach(kernel_log.geometry_failure('The common of two placed solids has no finite volume.', 'boolean common',
                                                                                   'not finite'), shapes=dict(moving=a, obstacle=b)), part=moving)
                return dict(moving=moving, obstacle=fixed, reason='Could not measure the solid intersection.')
            if volume > 1e-4:
                return dict(moving=moving, obstacle=fixed, volume=volume, waypoint=n, centre=centre,
                            displayOffset=end.tolist(), seated=n == len(path)-1)
            if np.array_equal(start, end):
                continue
            if native:
                placed = a.translate(tuple(end)) if np.any(end) else a
                proof = path_proof(placed, b, start-end, self.sweeps, (moving, tuple(end)), fixed)
                clear = proof['status']=='clear'
            else:
                clear = not clearance.path([moving], {fixed}, start, end=end)
            if clear:
                continue
            # The continuous test rejected this stroke. Find an actual intersection for the picture.
            # Unsuccessful sampling never clears a rejected stroke.
            witness = [proof['atFraction']] if native and 'atFraction' in proof else []
            for fraction in [*witness, .5, .25, .75, .125, .375, .625, .875]:
                pos = end + fraction*(start-end)
                volume, centre = measure(pos)
                if np.isfinite(volume) and volume > 1e-4:
                    return dict(moving=moving, obstacle=fixed, pathVolume=volume, segment=n,
                                centre=centre, displayOffset=pos.tolist())
            reason='The swept solids intersect.' if native and proof['status']=='interference' else 'The continuous insertion clearance could not be verified.'
            return dict(moving=moving, obstacle=fixed, segment=n, reason=reason)
        return None

    def apply(self, op, path):
        from assembly_clearance import Clearance
        station, moving = op['station'], set(op['ids'])
        fixed = {k for k, s in self.locations.items() if s == station} | set(op['context'])
        fixed.add(station)
        fixed -= moving
        if not fixed and op['mode'] == 'slide':
            op['accessHold'] = 'Identify the receiving part before checking the insertion.'
        elif fixed:
            involved = sorted(moving | fixed)
            check = Clearance({k: self.meshes[k] for k in involved}, [dict(id=k) for k in involved], [])
            hits = [hit for k in sorted(moving) for other in sorted(fixed)
                    if (hit := self.contact(k, other, path, check))]
            if hits:
                hits.sort(key=lambda hit: (hit.get('seated', False), max(hit.get('volume', 0), hit.get('pathVolume', 0))), reverse=True)
                first = hits[0]
                other = first['obstacle']
                if other not in op['context']:
                    op['context'].append(other)
                if first.get('displayOffset') and any(first['displayOffset']):
                    op['inspectionOffset'] = first['displayOffset']
                op.pop('offset', None)
                op.pop('waypoints', None)
                message = first.get('reason') or ('Check the seated fit.' if first.get('seated') else
                                                  'The path could not be verified at this position.')
                for hit in hits:
                    if not hit.get('seated') and 'volume' in hit:
                        hit['pathVolume'] = hit.pop('volume')
                if first.get('reason'):
                    op['accessHold'] = message
                op.update(mode='seated', obstruction=other, obstructionName=self.parts[other]['name'],
                          fitMessage=message, fitNote=message, fitEvidence=hits)
        self.locations.update(dict.fromkeys(moving, station))


def reviewed_chapters(db,pid,rid,parts,payload,meshes,description, *, locations=None, solids=None):
    """Compile measured insertion paths with the same assembly story and exporter used for feature joints."""
    if not payload:
        return []
    receipt=json.loads(payload)
    if receipt['project']!=pid or receipt['revision']!=rid:
        raise ValueError('Assembly evidence belongs to another revision.')
    if receipt['meshes']!={key:c['mesh'] for key,c in parts.items()}:
        raise ValueError('Assembly evidence does not match the saved component geometry.')
    def vec(value,n):
        if not isinstance(value,list) or len(value)!=n or any(type(v) not in (int,float) or not np.isfinite(v) for v in value):
            raise ValueError('Assembly view or path contains invalid coordinates.')
        return value
    def label(value):
        if not isinstance(value,str) or not value.strip():
            raise ValueError('Assembly step needs a description.')
        return value.strip()
    chapters=[]
    motion=ReviewedMotion(parts, meshes, locations or {}, solids or {})
    from assembly_access import ToolSpace
    for group in receipt['chapters']:
        station=group['station']
        ops=[]
        for item in group['steps']:
            keys=item['parts']
            context=list(item.get('context',[]))
            if not isinstance(keys,list) or not keys or len(set(keys))!=len(keys):
                raise ValueError('Assembly step needs distinct component IDs.')
            for k in [station,*keys,*context]:
                if k not in parts:raise ValueError('Unknown component in reviewed assembly.')
                if k not in meshes:
                    c=parts[k]
                    asset=db.execute('SELECT payload FROM cad_asset WHERE hash=?',(c['mesh'],)).fetchone()
                    geom=json.loads(zlib.decompress(asset[0]))
                    meshes[k]=(np.array(geom['v']),np.array(geom['f']),c.get('color',(.7,.74,.77)))
                    description.append(dict(id=k,name=c['name'],bom=c['mesh']))
            mode=item['mode']
            if mode not in ('place','slide','alignment'):
                raise ValueError('Unknown insertion instruction.')
            op=dict(ids=keys,station=station,pick=label(item.get('pick',parts[keys[0]]['name'])),
                    text=label(item['instruction']),mode=mode,context=context,files=[],camera=vec(item['camera'],2))
            path=[[0., 0., 0.]]
            if mode=='slide':
                path=[vec(v,3) for v in item['path']]
                if len(path)<2 or np.linalg.norm(path[0])<1e-6 or any(path[-1]):
                    raise ValueError('The insertion path must start outside the seat and end at zero displacement.')
                op.update(offset=path[0],waypoints=path)
            fixed={k for k,s in motion.locations.items() if s==station}|set(context)|{station}
            fixed-=set(keys)
            recognized=[k for k in keys if kind(k,parts) or primary(parts[k]).get('tool') or primary(parts[k]).get('fastening')]
            before=dict(motion.locations)
            motion.apply(op, np.asarray(path, dtype=float))
            for k in recognized:
                joint=primary(parts[k])
                if joint.get('part') in keys and k in before and before[k]==before.get(joint['part']):
                    # Moving a prepared joint as one unit does not tighten it a second time.
                    continue
                involved=fixed|{k}
                if joint.get('part') in fixed and all(parts[pid].get('tip') for pid in involved):
                    native={pid:motion.shape(pid) for pid in involved}
                    specification=Fastening(parts,resolve(parts,sorted(involved)),native,{k:joint})
                    state={}
                    specification.finish(k,joint,state,ToolSpace(native),fixed)
                    if state.get('fasteningMode'):
                        op['fasteningMode']=state['fasteningMode']
                        if state.get('fasteningCue'):op['fasteningCue']=state['fasteningCue']
                        op.setdefault('toolChecks',[]).extend(state.get('toolChecks',[]))
                        if state.get('accessHold'):op['accessHold']=' '.join(filter(None,[op.get('accessHold'),state['accessHold']]))
                        if state.get('toolHold'):holds(op,state['toolHold'])
                        continue
                holds(op,'Specify the joint and checked tool or keyed seat for this reviewed hardware.')
            if item.get('hold'):op['accessHold']=label(item['hold'])
            ops.append(op)
        if not ops:raise ValueError('Empty assembly chapter.')
        members=list(dict.fromkeys(k for op in ops for k in op['ids']))
        chapters.append(dict(title=label(group['title']),detail=[],items=[dict(qty=1,name=parts[k]['name'],file='') for k in members],ops=ops))
    return chapters


HAND_HELD_MM=300.          # a loose part up to this size is held by hand until it is retained


def loads_onto_shaft(incoming, receiver, offset):
    """Distinguish a ring placed on a carrier from a rigid piece inserted into a fixed frame."""
    from OCP.BRepAdaptor import BRepAdaptor_Surface
    from OCP.TopAbs import TopAbs_REVERSED
    if offset is None:
        return False
    axis = np.asarray(offset,dtype=float)
    length = np.linalg.norm(axis)
    if length <= 1e-7:
        return False
    axis = axis/length

    def axial_faces(shape, inside):
        for face in shape.Faces():
            if face.geomType() != 'CYLINDER' or (face.wrapped.Orientation() == TopAbs_REVERSED) != inside:
                continue
            surface = BRepAdaptor_Surface(face.wrapped)
            cylinder = surface.Cylinder()
            direction = np.asarray(cylinder.Axis().Direction().Coord())
            alignment = axis @ direction
            if abs(alignment) < 1.-1e-7 or surface.LastUParameter()-surface.FirstUParameter() < np.pi:
                continue
            centre = np.asarray(cylinder.Location().Coord())
            along = centre @ axis
            ends = sorted(along + alignment*np.asarray([surface.FirstVParameter(),surface.LastVParameter()]))
            yield centre-axis*along, cylinder.Radius(), ends

    shafts = list(axial_faces(receiver, False))
    for centre, bore_radius, hole in axial_faces(incoming, True):
        for origin, shaft_radius, span in shafts:
            if (shaft_radius <= bore_radius+1e-5 and np.linalg.norm(origin-centre) <= 1e-5 and
                    min(hole[1],span[1])-max(hole[0],span[0]) > 1e-5):
                return True
    return False


def saved_mesh(db,component):
    asset=db.execute('SELECT payload FROM cad_asset WHERE hash=?',(component['mesh'],)).fetchone()
    geom=json.loads(zlib.decompress(asset[0]))
    return np.asarray(geom['v']),np.asarray(geom['f']),component.get('color',(.7,.74,.77))


def compile_chapters(db,pid,rid,parts,payload,progress=None,authored=None):
    import project_rules
    references=project_rules.references(parts)
    parents={}
    for key,component in parts.items():
        if not component['tip']:continue
        parent=component.get('placement',{}).get('parent')
        primary=next((m['part'] for m in component.get('mates',[]) if m.get('primary')),None)
        receivers={m['part'] for m in component.get('mates',[])}
        if not primary and receivers and parent not in receivers:
            if len(receivers)>1:
                raise ValueError('Choose the primary receiving mate for '+component['name']+' before exporting.')
            parent=next(iter(receivers))
        parents[key]=primary or parent
    # (10 Dec) a reference object (the owner's handlebar, the camera) is already where it is: never installed, it is a station the
    # parts that sit on it are fitted to, and context in the pictures
    for key in references&parents.keys():parents[key]=None
    missing=sorted({parent for parent in parents.values() if parent and parent not in parents})
    if missing:raise ValueError('Restore the receiving solid before reviewing the assembly: '+', '.join(missing))
    roots={}
    for key in parents:
        k=key
        trail=set()
        while parents.get(k):
            if k in trail:raise ValueError('The assembly relationships form a cycle. Choose a primary receiver for each installed part.')
            trail.add(k);k=parents[k]
        roots.setdefault(k,[]).append(key)
    chapters=[];shapes={};meshes={};description=[]
    from assembly_planner import stations
    from assembly_access import ToolSpace,nearby
    guide_issue=None
    if authored:
        import project_guide
        try:project_guide.validate(authored,parts)
        except ValueError as exc:
            guide_issue='The authored assembly guide no longer matches this revision: '+str(exc).rstrip('.')+'. Update it with the assembly_guide tool.'
            authored=None

    def build(keys,plan,title):
        resolved=resolve(parts,keys);joints={};cache={}
        for k in keys:
            c=parts[k];meshes[k]=saved_mesh(db,c)
            shapes[k]=make(resolved[k],part=k);joints[k]=next((m for m in c.get('mates',[]) if m['part']==parents[k]),{})
            description.append(dict(id=k,name=c['name'],bom=hashlib.sha256(encode(c['features'])).hexdigest()))
        space=ToolSpace({k:shapes[k] for k in keys})
        fastening=Fastening(parts,resolved,shapes,joints)
        seated={}
        strokes={}
        def inspect(k,unit,fixed):
            parent=parents[k];joint=joints[k]
            if progress:progress(parts[k]['name'],len(strokes))
            scene={k:meshes[k][0] for k in [*unit,*sorted(fixed)]}
            axis=joint.get('axis');offset=None;hits=[];snaps=[]
            if axis is not None:
                axis=np.asarray(resolved[parent]['frame'])[:3,:3] @ axis
                # Clear the entire stack before the first frame, even when an owner gives a short minimum travel.
                distance=max(float(joint.get('travel',20)),max((scene[i]@axis).max() for i in fixed)-min((scene[i]@axis).min() for i in unit)+5.)
                offset=(axis*distance).tolist()
            for item in unit:
                for other in sorted(fixed):
                    a,b=shapes[item],shapes[other];volume=0.;centre=None
                    pair=tuple(sorted((item,other)))
                    if pair not in seated:
                        area=0.
                        if nearby(space.bounds[item],space.bounds[other]):
                            common=a.intersect(b);volume=common.Volume()
                            if volume>1e-4:centre=list(common.Center().toTuple());area=common.Area()
                        seated[pair]=(volume,centre,area)
                    volume,centre,area=seated[pair];blocked=volume>1e-4;proof={}
                    interference=squeeze(parts,item,other)
                    if interference and (not blocked or designed(volume,area,interference)):
                        if blocked:snaps.append(dict(part=item,receiver=other,interferenceMm=interference,depthMm=round(2*volume/area,3)))
                        continue          # (a declared snap or press fit: the squeeze is the fit, the last stroke pushes it in)
                    if offset and not blocked:
                        moving_box,fixed_box=space.bounds[item],space.bounds[other]
                        # Conservative CAD bounds include curved extrema between mesh vertices.
                        enters=all(getattr(moving_box,d+'max')+max(0,offset[i])>=getattr(fixed_box,d+'min')
                                   and getattr(moving_box,d+'min')+min(0,offset[i])<=getattr(fixed_box,d+'max')
                                   for i,d in enumerate('xyz'))
                        if enters:
                            stroke=(item,other,tuple(offset))
                            if stroke not in strokes:strokes[stroke]=path_proof(a,b,offset,cache,item,other)
                            proof=strokes[stroke];blocked=proof['status']!='clear'
                    if blocked:
                        hit=dict(moving=item,obstacle=other,volume=volume,centre=centre)
                        if proof:hit['pathStatus']=proof['status']
                        if 'atFraction' in proof:
                            hit['pathVolume']=proof['volumeMm3'];hit['displayOffset']=[v*proof['atFraction'] for v in offset]
                        hits.append(hit)
            receivers = [m['part'] for m in parts[k].get('mates', [])]
            op=dict(mode='alignment',context=list(dict.fromkeys(r for r in [parent, *(r for r in receivers if r in fixed)] if r)),camera=[35,25])
            if hits:
                hits.sort(key=lambda hit:-hit['volume']);first=hits[0];ob=first['obstacle'];value=first['volume']
                op.update(mode='seated',obstruction=ob,fitEvidence=hits,obstructionName=parts[ob]['name'],
                          fitMessage=(f'The seated parts overlap by {value:.3g} mm³.' if value>1e-4 else 'The swept solids intersect on the straight insertion path.' if first.get('pathStatus')=='interference' else 'The straight insertion path could not be verified.'),
                          fitNote='Review the joint or its approach before assembly.')
                if ob not in op['context']:op['context'].append(ob)
            elif offset:
                eye=axis+np.array([.56,.36,.19]);op.update(mode='slide',offset=offset,camera=[float(np.degrees(np.arctan2(eye[2],eye[0]))),float(np.degrees(np.arctan2(eye[1],np.hypot(eye[0],eye[2]))))])
            else:op['accessHold']='Specify the insertion direction and check the fit.'
            if snaps and not hits:op['designedInterference']=snaps
            contacts = parts[k].get('mates', [])
            retaining=joint.get('retainedBy')
            outside = sorted({v for m in contacts for v in (m['part'], m.get('retainedBy')) if v and v not in keys and v not in references})          # (a reference is always there)
            if outside:op['accessHold']='Connect the receiving or retaining component to this assembly: '+', '.join(outside)+'.'
            elif joint.get('retention')=='held' and not joint.get('support'):
                box=shapes[k].BoundingBox()
                if max(box.xlen,box.ylen,box.zlen)<=HAND_HELD_MM:
                    # A small part is simply held by hand until its retainer is in: a note, not a hold on the whole guide.
                    op.setdefault('notes',[]).append('Hold it in place by hand until '+(parts[retaining]['name'] if retaining in parts else 'its retaining part')+' is fitted.')
                else:
                    op['accessHold']='Specify how this loose part is supported until the retaining joint is engaged.'
            elif joint.get('retention','review')=='review' and not retaining:
                op.setdefault('accessHold','Specify what retains this component after installation.')
            fastening.verify(k,joint,space,set(unit[1:])|fixed,op)
            return op
        contacts = {key: parts[key].get('mates', []) for key in keys}
        for station,steps,chapter,start in plan(keys,joints,inspect,contacts):
            ops=[dict(ids=[station],station=station,pick=parts[station]['name'],mode='place',files=[],camera=[35,25],context=[],text='Support '+parts[station]['name']+' on the bench in the orientation shown.')] if start and station not in references else []
            for unit,check,step,station_installed in steps:
                k=unit[0];joint=joints[k];target=parts[parents[k] or station]['name'];name=parts[k]['name']
                op=dict(check,ids=unit,station=station,files=[],pick=('Prepared '+name if len(unit)>1 else name))
                fastening.finish(k,joint,op,space,station_installed|set(unit[1:]))
                op.setdefault('camera',[35,25]);op.setdefault('context',[parents[k] or station])
                prep=joint.get('retention')=='preload'
                carrier=prep and loads_onto_shaft(shapes[k],shapes[parents[k]],op.get('offset'))
                if carrier:
                    op['preloadCarrier']=parents[k]
                if prep or any(joints[member].get('retention')=='preload' for member in unit):
                    op['detailIds']=[*unit,parents[k]] if prep else list(unit)
                op['text']=('Slide '+name+' onto '+target+' on the bench.' if carrier else 'Fit '+op['pick']+' to '+target+'.')
                if op.get('designedInterference'):
                    most=max(snap['interferenceMm'] for snap in op['designedInterference'])
                    op['text']+=f' Press it in until it seats: a designed {most:g} mm snap or press fit.'
                receivers=list(dict.fromkeys(m['part'] for m in contacts[k] if m['part'] in op['context']))
                if len(receivers)>1:
                    op['cue']='Fit to both receivers.' if len(receivers)==2 else 'Fit to the receiving components.'
                support=joint.get('support')
                if not support and (prep or (len(unit)>1 and op.get('detailIds'))):
                    support='Keep the prepared pieces together until the unit is seated.'
                retaining=joint.get('retainedBy')
                if support:
                    # Some removable objects simply rest on their receiver in use.
                    # "held" alone does not establish a later fastening or clamping step.
                    if joint.get('retention')=='held' and not retaining and not prep:
                        op['seatingNote']=support.strip().rstrip('.')+'.'
                        op['text']+=' '+op['seatingNote']
                    else:
                        op['text']+=' Temporary support: '+support.strip().rstrip('.')+'.'
                if retaining:op['text']+=' Keep it supported until '+parts[retaining]['name']+' captures it.'
                elif joint.get('retention','review') in ('review','held') and not joint.get('support'):
                    op['text']+=' Keep the part supported. Its retaining method has not been specified.'
                if step:
                    import project_guide
                    project_guide.apply(op,step)          # (10 Dec) the agent's order and words, on the checked step
                ops.append(op)
            if not ops:continue
            chapter_parts=list(dict.fromkeys(k for op in ops for k in op['ids']))
            chapters.append(dict(title=chapter['title'] if chapter else title(station),detail=[],
                                 items=[dict(qty=1,name=parts[k]['name'],file='') for k in chapter_parts],ops=ops))

    def planned(root):
        def plan(keys,joints,inspect,contacts):
            for station,steps in stations(root,keys,parents,joints,inspect,mates=contacts):
                installed={station};rows=[]
                for unit,check in steps:
                    rows.append((unit,check,None,set(installed)));installed.update(unit)
                yield station,rows,None,True
        return plan

    def title(root):
        return lambda station:('Fit to ' if station in references else 'Prepare ' if station!=root else 'Assemble ')+parts[station]['name']

    if authored:
        # (10 Dec) the agent's guide: its chapters and steps in its order, every step checked like a planned one
        build(sorted(parents),lambda keys,joints,inspect,contacts:project_guide.stations(authored,keys,parents,inspect,mates=contacts,
                                                                                         references=references,parts=parts),title(None))
    else:
        for root,keys in roots.items():
            if len(keys)<2:continue
            build(keys,planned(root),title(root))
    if guide_issue:
        target=next((op for ch in chapters for op in ch['ops'] if op['mode']!='place'),None)
        if target is not None:target['accessHold']=' '.join(filter(None,[target.get('accessHold'),guide_issue]))
        elif chapters:chapters[0]['detail'].append(guide_issue)
    if payload is None:
        receipt=review_folder(pid,rid)/'assembly_steps.json'
        payload=receipt.read_bytes() if receipt.is_file() else b''
    installed = {key: op['station'] for ch in chapters for op in ch['ops'] for key in op['ids']}
    chapters.extend(reviewed_chapters(db,pid,rid,parts,payload,meshes,description,locations=installed,solids=shapes))
    return chapters,description,meshes


def checked_chapters(db,pid,rid,parts,payload,cache,authored=None):
    if cache is None:return compile_chapters(db,pid,rid,parts,payload,authored=authored)
    from guide_jobs import atomic_json
    file=cache/'stations.json'
    with guide_lock(file):
        if file.is_file():
            saved=json.loads(file.read_bytes())
            return saved['chapters'],saved['description'],{k:saved_mesh(db,parts[k]) for k in saved['parts']}
        import time
        last=0.
        def progress(name,strokes):
            nonlocal last
            now=time.monotonic()
            if now-last>=1:
                atomic_json(cache/'checking.json',dict(component=name,paths=strokes))
                last=now
        chapters,description,meshes=compile_chapters(db,pid,rid,parts,payload,progress,authored)
        atomic_json(file,dict(chapters=chapters,description=description,parts=list(meshes)))
        return chapters,description,meshes


@kernel_log.watched('assembly guide',project='pid',revision='revision')
def generate(db,pid,revision,folder,pdf,*,viewer=False,posed=False,payload=None,cache=None):
    if pid==BOARD:raise ValueError('Open the published board Assembly workspace.')
    rid,doc=rev(db,pid,revision);parts=doc['parts']
    chapters,description,meshes=checked_chapters(db,pid,rid,parts,payload,cache,doc.get('guide'))
    import project_rules
    plan=dict(brand='OWN·EVERYTHING',title=project(db,pid)['name'],design='r'+str(rid),hingeBodies={},variants={'project':chapters},labels={'project':'Working revision '+str(rid)},
              references=sorted(project_rules.references(parts)&set(meshes)))          # (10 Dec) ghosts: context in the pictures, never installed
    # (9 Dec) a wiring solve kept with this revision (reviews/<pid>/<rev>/wiring/result.json) adds its wiring chapter
    import wiring_guide
    wiring=wiring_guide.load(review_folder(pid,rid)/'wiring')
    if wiring:plan['wiring']={'project':dict(source=wiring_guide.source(review_folder(pid,rid)/'wiring'),tag='project')}
    referred={item for ch in chapters for op in ch['ops'] for field in ('ids','context','inspectIds') for item in op.get(field,[])}
    if wiring:referred|={k for k in wiring.get('parts',{}) if k in parts}
    outside=outside_assembly(db,parts,referred)
    if outside:
        plan['labels']['project']=f"r{rid} · Partial assembly · {len(outside)} outside guide"
    scope=dict(unattached=len(outside),unassignedParts=outside)
    if not chapters and not wiring:return dict(sections=[],revision=rid,**scope)
    story=make_story(plan,description,meshes);plan['story']=story
    if pdf:
        if outside:
            from html import escape
            chapters[-1]['detail'].append('Components outside this guide')
            chapters[-1]['detail'].extend(escape(item['name']) for item in outside)
        from material_appearance import project_part_color
        from project_view import model_up_axis
        review=review_folder(pid,rid)
        plan['upAxis']=model_up_axis(pid,doc,review)
        appearance=review/'appearance.json'
        styles=json.loads(appearance.read_bytes()) if appearance.is_file() else {}
        for key,(vertices,faces,_) in meshes.items():
            color=project_part_color(parts[key],styles.get(key,{}))
            meshes[key]=(vertices,faces,np.asarray(color)*255)
        directory=folder/'ORDER'/'Assembly'
        link=build_guides(plan,meshes,encode([(k,c['mesh']) for k,c in sorted(parts.items())]),directory)
        return {'pdf':str((directory/link['project']).relative_to(folder))}
    if viewer:
        # The review stays on the project's existing WebGL canvas. Default CAD views already have these meshes.
        result=dict(revision=rid,story=story,hingeBodies={},variants={'project':[
            {'items':ch['items'],'detail':ch['detail']} for ch in chapters
        ]},**scope)
        if posed:
            from project_view import pack
            records=[{'id':k,'v':v.tolist(),'f':tri.tolist()} for k,(v,tri,_) in meshes.items()]
            model,blob=pack(records,parts)
            result['model']=model;result['meshData']=blob
        return result
    from assembly_story import unpack_scene
    sections=story['variants']['project']
    for section in sections:
        for p in [section['overview'],*section['ops']]:
            p['visible']=unpack_scene(story,p);del p['scene']
    from wiring_guide import meshes_of
    drawn=dict(meshes,**{k:m for k,m in meshes_of(story).items() if k not in meshes})          # (a wiring chapter's tubes and boxes too)
    return dict(sections=sections,revision=rid,**scope,
                meshes={k:dict(v=np.asarray(v).round(3).tolist(),f=np.asarray(t).tolist()) for k,(v,t,_) in drawn.items()})


def render(pid,revision,fmt,stamp=None):
    folder,payload=assembly_cache(pid,revision)
    if stamp and folder.name!=stamp:raise ValueError('The guide inputs changed. Open the current guide to retry.')
    folder.mkdir(parents=True,exist_ok=True)
    file=folder/(fmt+'.json')
    with guide_lock(file):
        if not file.exists():
            with database() as db:
                result=generate(db,pid,revision,folder,fmt=='pdf',
                                viewer=fmt in ('viewer','posed-viewer'),posed=fmt=='posed-viewer',payload=payload,cache=folder)
            if fmt=='pdf' and 'pdf' not in result:raise ValueError('Connect two components before exporting assembly instructions.')
            from guide_jobs import atomic_json
            atomic_json(file,result)
    if fmt=='pdf':
        info=json.loads(file.read_text())
        if 'pdf' not in info:raise ValueError('Connect two components before exporting assembly instructions.')
        file=folder/info['pdf']
    return file


if __name__=='__main__':
    pid,r,fmt,*stamp=sys.argv[1:]
    print(render(pid,int(r),fmt,*stamp))
