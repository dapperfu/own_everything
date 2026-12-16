"""Measure the seated CAD solids for every part pair blocking a planned approach."""
import json
import math
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
MIN_VOLUME = .001  # mm³


def configuration_solids(native, records):
    """Use exactly the solid exported for each full viewer ID in the selected rear configuration."""
    import cad8_public
    import cad8_rear

    solids = {part.id: part.shape for part in native}
    if 'bayf@public' in records:
        panel = cad8_public.BAY.front_panel(public=True)
        if panel.id != 'bayf@public':
            raise ValueError('Public front-panel geometry does not match the mesh identifier.')
        solids[panel.id] = panel.shape
    solids.update({'pub_' + key: shape for key, shape in cad8_public.parts().items()})
    solids.update({'pub_' + wire['id']: wire['shape'] for wire in cad8_public.harness()})
    if cad8_rear.KIND == 'plain':
        # The plain build substitutes its rear parts under their unsuffixed native names.
        for key, record in records.items():
            base, separator, variant = key.partition('@')
            if separator and variant == 'plain' and record.get('rear') == 'plain':
                solids[key] = solids[base]
        for key, record in records.items():
            if record.get('rear') == 'frame':
                solids.pop(key, None)
    return solids


def mesh_records():
    return {part['id']: part for part in json.loads((ROOT / 'out/parts.json').read_text())['parts']}


def measure_paths(paths):
    sys.path.insert(0, str(ROOT / 'model'))
    import cad8
    records=mesh_records()
    shapes=configuration_solids(cad8.build(),records)
    results = []
    sweeps = {}
    from assembly_pose import hinge_open
    import cad8_base
    shapes_open={}
    for moving, obstacle, offset, pose in paths:
        a,b=shapes[moving],shapes[obstacle]
        if pose=='hingeOpen':
            for key,shape in ((moving,a),(obstacle,b)):
                if key not in shapes_open:
                    matrix=hinge_open().get(records[key]['body'])
                    shapes_open[key]=shape if matrix is None else shape.moved(cad8_base.mloc(matrix[:3].tolist()))
            a,b=shapes_open[moving],shapes_open[obstacle]
        bounds_a, bounds_b = a.BoundingBox(), b.BoundingBox()
        separate = any(getattr(x, axis+'min') > getattr(y, axis+'max') + .001
                       for x, y in ((bounds_a, bounds_b), (bounds_b, bounds_a)) for axis in 'xyz')
        contact = None if separate else a.intersect(b)
        volume = 0 if contact is None else contact.Volume()
        if not math.isfinite(volume) or volume < -1e-7:
            raise ValueError(f'Invalid CAD intersection for {moving} and {obstacle}: {volume}')
        centre = None
        if volume >= MIN_VOLUME:
            # Separate patches can be far apart. Zoom to the largest actual contact.
            patch = max(contact.Solids(), key=lambda solid: solid.Volume())
            centre = [round(x, 3) for x in patch.Center().toTuple()]
        clear = seated_contact_ok(contact, volume) and clear_approach(a, b, offset, sweeps, moving, obstacle, pose, volume)
        results.append([moving, obstacle, offset, pose, round(max(0, volume), 7), centre, clear])
    return results


# (9 Dec) A seated contact within the cut tolerance is not a fit failure: below 0.5 mm³ and on average no more than 0.2 mm deep
# (twice the volume over the surface area of each overlapping patch), e.g. a DIN 6923 flange rim on a pocket's R0.8 corner fillet.
TOLERANCE_VOLUME = .5    # mm³
TOLERANCE_DEPTH = .2     # mm: the ±0.2 mm cut tolerance of the shops in this project


def seated_contact_ok(contact, volume):
    from assembly_sweep import GRAZE
    if volume <= GRAZE:
        return True
    if volume > TOLERANCE_VOLUME or contact is None:
        return False
    depth = max(2 * solid.Volume() / max(solid.Area(), 1e-9) for solid in contact.Solids())
    return depth <= TOLERANCE_DEPTH


def clear_approach(a, b, offset, sweeps, moving, obstacle, pose, volume):
    """Sweep the approach. With a tolerance contact at the seat, sweep from 0.25 mm before it: the seat itself is judged above.
    A stroke the strict proof rejects still passes when it only rubs within the cut tolerance (tolerance_path)."""
    from assembly_sweep import clear_path
    if volume <= 1e-7:
        return clear_path(a, b, offset, sweeps, (moving, pose), (obstacle, pose)) or tolerance_path(a, b, offset)
    length = math.dist(offset, (0, 0, 0))
    if length <= .25:
        return True
    back = [x * .25 / length for x in offset]
    start, stroke = a.translate(tuple(back)), [x - y for x, y in zip(offset, back)]
    return clear_path(start, b, stroke, sweeps, (moving + '#backed', pose), (obstacle, pose)) or tolerance_path(start, b, stroke)


def tolerance_path(a, b, offset):
    """(9 Dec) The stroke only rubs within the cut tolerance: every overlap the swept boundary faces of the moving part make with the
    obstacle is a sliver no deeper than TOLERANCE_DEPTH (2 V / A of each patch), e.g. a flange nut's rim along a T-pocket's corner
    fillet as it slides in. A real collision makes a thick overlap and still fails."""
    from assembly_sweep import boundary_sweep, distance_proof, GRAZE
    if not any(offset):
        return False
    for shape, other, delta in ((a, b, offset), (b, a, [-x for x in offset])):
        prisms = boundary_sweep(shape, delta)
        if prisms is None:
            continue
        for prism in prisms:
            for patch in prism.intersect(other).Solids():
                volume = patch.Volume()
                if volume > GRAZE and 2 * volume / max(patch.Area(), 1e-9) > TOLERANCE_DEPTH:
                    return False
        return True
    # Faces the prism sweep does not support (cones, tori, splines): a continuous distance proof against the obstacle shrunk
    # by the tolerance. Clear means no point of the moving part ever goes deeper into the obstacle than TOLERANCE_DEPTH.
    core = shrunk(b, TOLERANCE_DEPTH)
    return core is not None and distance_proof(a, core, offset)['status'] == 'clear'


def shrunk(shape, depth):
    """the solid offset inwards by depth (None when the kernel cannot make it a valid solid)"""
    import cadquery as cq
    from OCP.BRepOffsetAPI import BRepOffsetAPI_MakeOffsetShape
    from OCP.BRepOffset import BRepOffset_Skin
    from OCP.GeomAbs import GeomAbs_Intersection
    try:
        maker = BRepOffsetAPI_MakeOffsetShape()
        maker.PerformByJoin(shape.wrapped, -depth, 1e-4, BRepOffset_Skin, False, False, GeomAbs_Intersection)
        if not maker.IsDone():
            return None
        core = cq.Shape.cast(maker.Shape())
        volume = core.Volume()
    except Exception:
        return None
    return core if core.isValid() and 0 < volume < shape.Volume() else None


def describe_fits(plan, parts):
    from assembly_ops import label
    names = {p['id']: label(p) for p in parts}
    data = {p['id']: p for p in parts}
    for rear, cad_variant in [('frame', 'mount'), ('plain', 'plain')]:
        ops = [op for key, chapters in plan['variants'].items() if key.endswith('-' + rear)
               for chapter in chapters for op in chapter['ops'] if op.get('fitPairs')]
        pairs = sorted({(m, b, tuple(op['entryOffset']), op.get('pose','')) for op in ops for m,b in op['fitPairs']})
        if not pairs:
            continue
        result = subprocess.run([sys.executable, __file__], input=json.dumps(pairs),
                                capture_output=True, text=True, env=dict(os.environ, REAR_PLATES=cad_variant))
        if result.returncode:
            raise RuntimeError(f'{rear} seated fit check failed:\n{result.stderr}')
        measured = {(a,b,tuple(delta),pose): (v,centre,clear) for a,b,delta,pose,v,centre,clear in json.loads(result.stdout.splitlines()[-1])}
        for op in ops:
            offset = op.pop('entryOffset')
            evidence = []
            for moving, obstacle in op.pop('fitPairs'):
                volume, centre, clear = measured[moving, obstacle, tuple(offset), op.get('pose','')]
                if not clear:
                    evidence.append(dict(moving=moving, obstacle=obstacle, volume=volume, centre=centre))
            if not evidence:
                op.pop('obstruction')
                op.pop('obstructionName')
                op.update(mode='slide', offset=offset, verifiedBy='swept CAD')
                if op.get('removal'):
                    op['withdraw']=True
                for i, d in enumerate(offset):
                    op['frame'][i] += min(0,d)
                    op['frame'][i+3] += max(0,d)
                continue
            evidence.sort(key=lambda hit: -hit['volume'])
            a, b, volume = (evidence[0][field] for field in ('moving','obstacle','volume'))
            op.update(obstruction=b, obstructionName=names[b], fitPart=a)
            if b not in op['context']:
                op['context'].append(b)
            if volume >= MIN_VOLUME:
                op['fitMessage'] = f'{names[a]} and {names[b]} overlap by {volume:.3g} mm³ when seated.'
            else:
                op['fitMessage'] = f'{names[b]} intersects the approach check for {names[a]}. All tested pairs have less than 0.001 mm³ of overlap when seated.'
            # (9 Dec) notes by the fastener's kind, never by its id: the per-id notes for the M8 hinge-leaf countersink and the M5 deck
            # side screws described CAD that the V9 release changed (Ø16.3 seats, M4 deck hardware).
            kind = (data.get(a, {}).get('proto') or '').split('_')[0]
            if kind == 'fnut':
                op['fitNote'] = 'Check that the flange edge clears the rounded pocket and that the bearing face seats flat.'
            elif a=='seal_pan' and b.startswith('seal_t'):
                op['fitNote'] = 'The hatch seal meets the taped seam here. Check the compressed corner and inspect the paper after the leak test.'
            elif b=='vesc':
                op['fitNote'] = 'The CAD controller is an outside envelope. Check its two mounting holes against the rail before fitting the bolts.'
            op['fitEvidence'] = evidence


def pocket_capture(nut, pocket, origin, axis):
    """Check seating and interference against rotation in both directions at this clocking."""
    import math
    try:
        if not nut.isValid() or not pocket.isValid():return None
        def common(s):
            hit=s.intersect(pocket)
            if not hit.isValid():raise ValueError('Invalid solid intersection')
            return hit.Volume()
        seated=common(nut)
        end=tuple(a+b for a,b in zip(origin,axis))
        rotated=[common(nut.rotate(tuple(origin),end,angle)) for angle in (-10,10)]
        if all(math.isfinite(x) for x in [seated,*rotated]) and abs(seated)<.001 and min(rotated)>.01:
            return dict(seatedMm3=seated,rotationDegrees=[-10,10],rotationMm3=rotated)
    except (ValueError,RuntimeError):
        pass
    return None


def slot_capture(nut, walls, origin, axis):
    """(9 Dec) a hex nut held by the walls of its slot or pocket: clear when seated, jammed when turned 20 degrees either way (walls
    within about 0.3 mm of its flats). It needs no spanner: the slot holds it while the screw is turned from the other side."""
    end=tuple(a+b for a,b in zip(origin,axis))
    def overlap(shape):return sum(shape.intersect(w).Volume() for w in walls)
    try:
        seated=overlap(nut);turned=[overlap(nut.rotate(tuple(origin),end,angle)) for angle in (-20,20)]
    except (ValueError,RuntimeError):
        return None
    if seated<.001 and min(turned)>.01:
        return dict(seatedMm3=seated,rotationDegrees=[-20,20],rotationMm3=turned)
    return None


def long_bit_tool(af,torque):
    """(10 Dec, final fix round) the listed torque screwdriver for a torque (the narrowest listed range that holds it) and the listed long hex bit of a
    size, from the tools list (model/sourcing8.TOOLS, their 'envelope'), as (bit, driver) dicts; None without a torque or without both"""
    if not torque:return None
    import sourcing8
    drivers=[dict(t['envelope'],name=t['mpn'].split(' (')[0],torque=t['torque']) for t in sourcing8.TOOLS
             if (t.get('envelope') or {}).get('kind')=='torque screwdriver' and t['torque'][0]<=torque<=t['torque'][1]]
    bits=[t for t in sourcing8.TOOLS if (t.get('envelope') or {}).get('kind')=='long bits']
    size=next((dict(b['envelope']['sizes'][k],shank=b['envelope']['shank']) for b in bits for k in b['envelope']['sizes'] if abs(float(k)-af)<1e-6),None)
    if not drivers or not size:return None
    return size,min(drivers,key=lambda d:d['torque'][1]-d['torque'][0])


def measure_tools(requests):
    from assembly_access import ToolSpace,tool_face
    sys.path.insert(0,str(ROOT/'model'))
    import cad8,cad8_base,cadlib,re
    import numpy as np
    from assembly_pose import hinge_open
    native=cad8.build()
    parts=mesh_records()
    shapes=configuration_solids(native,parts)
    spaces={'':ToolSpace(shapes)}
    matrices=hinge_open()
    opened=dict(shapes)
    for key,shape in shapes.items():
        body=parts.get(key,{}).get('body')
        if body in matrices:opened[key]=shape.moved(cad8_base.mloc(matrices[body][:3].tolist()))
    spaces['hingeOpen']=ToolSpace(opened)
    sizes={'shcs':cadlib.ISO4762,'bhcs':cadlib.ISO7380,'bhcsf':cadlib.ISO7380,'fhcs':cadlib.ISO10642,
           'hbolt':cadlib.ISO4014,'hnut':cadlib.ISO4032,'nyloc':cadlib.DIN985,'fnut':cadlib.ISO4161}
    import cadquery as cq
    def add_fixture(spec):
        xy=[spec['axle'],*spec['posts'],*spec['sockets']]
        xs,ys=zip(*xy);z=spec['topZ'];thick=spec['thickness']
        plate=cq.Solid.makeBox(max(xs)-min(xs)+34,max(ys)-min(ys)+34,thick,cq.Vector(min(xs)-17,min(ys)-17,z-thick))
        for x,y in spec['sockets']:
            plate=plate.cut(cq.Solid.makeCylinder(9,thick+2,cq.Vector(x,y,z-thick-1)))
        pillars=[cq.Solid.makeCylinder(6,spec['plateStand'],cq.Vector(x,y,z)) for x,y in spec['posts']]
        x,y=spec['axle'];pillars.append(cq.Solid.makeCylinder(5,spec['bearingStand'],cq.Vector(x,y,z)))
        fixture=cq.Compound.makeCompound([plate,*pillars]);space.shapes['bench fixture']=fixture
        space.bounds['bench fixture']=fixture.BoundingBox()
    cache={};rows=[]
    for req in requests:
        checks=[];fixture=req.get('fixture');pose=req.get('pose','');space=spaces[pose]
        if fixture:add_fixture(fixture)
        for full in req['ids']:
            key=full;p=parts[key]
            typ,d=re.match(r'(\w+)_M(\d+)',p['proto']).groups();d=int(d)
            external=typ in ('hbolt','hnut','nyloc','fnut')
            af=sizes[typ][d][0 if external else 2]
            population=set(req['installed'])-{key}
            if fixture:population.add('bench fixture')
            extra=3. if fixture else 0.
            face,axis=tool_face(p,shapes[key])
            if pose and p['body'] in matrices:
                matrix=matrices[p['body']];face=(matrix[:3,:3]@face+matrix[:3,3]).tolist();axis=(matrix[:3,:3]@axis).tolist()
            capture=req.get('capturedBy')
            if typ=='hnut' and capture and capture['receiver'] in population:
                receiver=capture['receiver']
                proof=pocket_capture(space.shapes[key],space.shapes[receiver],face,axis)
                if proof:
                    checks.append(dict(id=full,receiver=receiver,driver=capture['driver'],capture=proof))
                    continue
            if typ=='hnut' and not fixture:
                # (9 Dec) a hex nut dropped into a slot or pocket of a made part: the slot holds it (hnut_M4_3 in the filler arm)
                walls=[k for k in population if (k in p.get('allow',[]) or key in parts.get(k,{}).get('allow',[]))
                       and not re.match(r'(?:shcs|bhcsf?|fhcs|lhcs|hbolt|washerL?|nyloc|hnut|fnut)_M',parts.get(k,{}).get('proto',''))]
                proof=slot_capture(space.shapes[key],[space.shapes[k] for k in walls],face,axis) if walls else None
                if proof:
                    checks.append(dict(id=full,receiver=walls[0],capture=proof))
                    continue
            ring=req.get('ringCounterhold',{})
            memo=key,pose,tuple(sorted(population)),req.get('torqueNm'),ring.get('bolt'),tuple(ring.get('side',[]))
            if memo not in cache:
                reach=75;torque_blocked=False
                if external:
                    height=(sizes[typ][d][2]-sizes[typ][d][3] if typ=='fnut' else sizes[typ][d][1])
                    blockers=space.socket(population,face,axis,af/math.sqrt(3)+2.25,height)
                else:
                    radius=af/math.sqrt(3)+.25+extra
                    blockers=space.blockers(population,face,axis,radius,75)
                    if not blockers:
                        for reach in (75,100,125,150):
                            blockers=space.blockers(population,face,axis,radius,reach,12+extra)
                            if not blockers:break
                    slim=None
                    held=space.bit_holder(population,face,axis,reach,extra) if not blockers else []
                    if held:
                        # (9 Dec) only the slim shaft passes (the carriage rib's Ø6.5 access holes): a hex screwdriver or a long key
                        slim=dict(tool='hex screwdriver',model=f'{af:g} mm hex screwdriver or long {af:g} mm hex key, blade at least {reach:g} mm',
                                  bitHolderBlockedBy=held)
                        tool=long_bit_tool(af,req.get('torqueNm'))
                        if tool:
                            # (10 Dec, final fix round) a torque-specified screw there: the listed torque screwdriver on its listed long bit, checked
                            # whole (a long key cannot measure the torque, and no listed tool had been checked there)
                            bit,driver=tool
                            hits,clear_from=space.long_bit(population,face,axis,bit,driver,extra)
                            if hits:blockers=hits;torque_blocked=True          # (a hold: no other tool may stand in for the torque tool here)
                            else:slim=dict(tool='long bit',model=f"{driver['name']} on a {af:g} mm × {bit['length']:g} mm hex bit",bit=bit['name'],driver=driver['name'],
                                           bitLength=bit['length'],bladeDiameter=bit['blade'],clearFromMm=round(clear_from,1),bitHolderBlockedBy=held,
                                           driverEnvelope=dict(d=driver['d'],length=driver['length']+driver['adapter'],tee=driver.get('tee')))
                alternate=None
                if torque_blocked:blockers=list(blockers)
                elif blockers and external and not fixture:
                    alternate=space.deep_socket(population,face,axis,af,height)
                if blockers and not fixture and not alternate and not torque_blocked:
                    alternate=space.indexed_tool(population,face,axis,af,external,height if external else 0)
                if blockers and not fixture and not alternate and external:
                    # A nut a ring cannot drop onto can still take an open-end spanner from the side.
                    alternate=space.indexed_tool(population,face,axis,af,True,height,open_end=True)
                if blockers and not alternate and not fixture and typ=='hnut' and af in (18,19) and req.get('torqueNm'):          # (10 Dec: the M12 nuts are DIN 934, 19 across flats)
                    from assembly_torque_tool import lateral_torque_socket
                    candidates=[k for k in p['allow'] if k in population and parts.get(k,{}).get('proto','').startswith(f'hbolt_M{d}x')]
                    if len(candidates)==1 and cadlib.ISO4014[d][0]==af:
                        bolt=candidates[0];bolt_face,bolt_axis=tool_face(parts[bolt],shapes[bolt])
                        if pose and parts[bolt]['body'] in matrices:
                            m=matrices[parts[bolt]['body']];bolt_face=m[:3,:3]@bolt_face+m[:3,3];bolt_axis=m[:3,:3]@bolt_axis
                        alternate=lateral_torque_socket(space,population,key,bolt,(face,axis),(bolt_face,bolt_axis),
                                                        height,cadlib.ISO4014[d][1],req['torqueNm'],af=af)
                if blockers and not alternate and not fixture and not pose and ring and external:
                    from assembly_access import ring_counterhold
                    bolt=ring['bolt'];bolt_type,bolt_d=re.match(r'(\w+)_M(\d+)',parts[bolt].get('proto','x_M0')).groups()
                    # (9 Dec) any nut held by a ring while a hex driver turns the screw: sizes from the catalogue, not an M5 deck screw.
                    if (bolt in population and bolt.partition('@')[0] in p['allow'] and bolt_type in ('fhcs','shcs','bhcs','bhcsf')
                            and int(bolt_d) in sizes[bolt_type]):
                        alternate=ring_counterhold(space,population,key,bolt,(face,axis),tool_face(parts[bolt],shapes[bolt]),height,ring['side'],
                                                   af=af,driver_hex=sizes[bolt_type][int(bolt_d)][2])
                        if not alternate:
                            # (9 Dec) no ring over the screw tip: an open-end spanner slid on from the same side
                            from assembly_access import open_counterhold
                            alternate=open_counterhold(space,population,key,bolt,(face,axis),tool_face(parts[bolt],shapes[bolt]),height,ring['side'],
                                                       af=af,driver_hex=sizes[bolt_type][int(bolt_d)][2])
                cache[memo]=reach,blockers,alternate,(None if external else slim)
            reach,blockers,alternate,slim=cache[memo]
            result=dict(id=full,face=face,axis=axis,hexMm=af,shaftMm=reach,handleDiameter=24,blockedBy=blockers,
                        tool='socket' if external else 'hex bit')
            if slim:result.update(slim)
            if alternate:result.update(alternate,straightBlockedBy=blockers,blockedBy=[])
            checks.append(result)
        rows.append(checks)
    return rows


def describe_tools(plan,parts):
    import re
    data={p['id']:p for p in parts}
    for rear,kind in [('frame','mount'),('plain','plain')]:
        ops=[]
        for key,chapters in plan['variants'].items():
            if not key.endswith('-'+rear):continue
            stations={}
            for chapter in chapters:
                for op in chapter['ops']:
                    new=[k for k in op['ids'] if k not in stations]
                    stations.update(dict.fromkeys(op['ids'],op['station']))
                    drivers=[k for k in new if re.fullmatch(r'(?:shcs|bhcsf?|fhcs|hbolt|hnut|nyloc)_M\d+(?:x[\d.]+)?',data[k].get('proto',''))]
                    if op.get('turn'):
                        drivers.extend(k for k in new if data[k].get('proto','').startswith('fnut_M'))
                    if op['mode']=='check' and re.search(r'\btighten(?:ing)?\b',op['text'],re.I):
                        drivers.extend(k for k in op['context'] if re.fullmatch(r'(?:shcs|bhcsf?|fhcs|hbolt|hnut|nyloc)_M\d+(?:x[\d.]+)?',data[k].get('proto','')))
                    if 'toolRequest' not in op and drivers:
                        op['toolRequest']=dict(ids=drivers,installed=[k for k,v in stations.items() if v==op['station']])
                    capture=op.get('capturedBy')
                    if capture and not op.get('obstruction') and len(new)==1:
                        nut=new[0];receiver=capture['receiver'];driver=capture['driver']
                        checked_driver=any(driver in later.get('toolRequest',{}).get('ids',[]) for ch in chapters for later in ch['ops'])
                        if (nut in op.get('toolRequest',{}).get('ids',[]) and receiver in stations
                            and receiver in data[nut].get('allow',[]) and nut in data.get(driver,{}).get('allow',[]) and checked_driver):
                            op['toolRequest']['capturedBy']=capture
                    if 'toolRequest' in op:
                        op['toolRequest']['pose']=op.get('pose','')
                        if op.get('ringCounterhold'):op['toolRequest']['ringCounterhold']=op['ringCounterhold']
                        if op.get('torqueNm'):op['toolRequest']['torqueNm']=op['torqueNm']
                        ops.append(op)
        if not ops:continue
        r=subprocess.run([sys.executable,__file__,'tools'],input=json.dumps([o['toolRequest'] for o in ops]),
                         capture_output=True,text=True,env=dict(os.environ,REAR_PLATES=kind),check=True)
        for op,checks in zip(ops,json.loads(r.stdout.splitlines()[-1])):
            op.pop('toolRequest')
            for capture in checks:
                if 'capture' in capture:op['captureEvidence']=capture
            checks=[row for row in checks if 'capture' not in row]
            op['toolChecks']=checks
            blockers=sorted({key for row in checks for key in row['blockedBy']})
            if blockers:
                op['accessHold']='The modelled '+checks[0]['tool']+' approach is blocked by '+', '.join(blockers)+'. Verify an alternative tool or change the assembly order before tightening.'

if __name__ == '__main__':
    payload=json.load(sys.stdin)
    print(json.dumps(measure_tools(payload) if sys.argv[1:]==['tools'] else measure_paths(payload)))
