"""Turn validated station operations into illustrated sections shared by the viewer and PDF."""
import base64
import re
import numpy as np


def unpack_scene(story, panel):
    bits = base64.b64decode(panel['scene'])
    return [key for i, key in enumerate(story['parts']) if bits[i // 8] & (1 << (i % 8))]


def presentation(card, setup_cues, parts):
    """Keep the physical instruction on the step; detailed evidence remains in notes."""
    import re
    def first_sentence(value):
        return re.split(r'(?<=[.!?])\s+',value.strip(),maxsplit=1)[0]
    text=card['text']
    if card.get('cue'):cue=card['cue']
    elif card.get('prepare'):
        # The loading stroke is shown separately. Keep the actual fitting instruction.
        rest=text.partition(' to the head. ')[2] or text
        if 'rest its head on a block' in rest.lower():cue='Feed from underneath. Rest the bolt head on a block.'
        elif 'guide stud' in rest.lower():cue=('Keep both guide studs in place.' if rest.startswith('With') else 'Remove one guide stud.')+' Start the screw by hand.'
        else:cue=first_sentence(rest)
    elif card.get('washerPastTip'):
        cue='Bring the washer in from the side beyond the screw tip. Align the bore and slide it onto the screw.'
    elif text.startswith('Identify and route '):cue='Follow the highlighted route. Keep the battery disconnected.'
    elif text.startswith('Insert the ') and 'Start the thread by hand.' in text:cue='Start the thread by hand.'
    elif text.startswith('Feed the ') and 'until its head seats.' in text:cue='Seat the head against the receiving face.'
    elif text.startswith('Start the ') and 'Hold the head while turning the nut.' in text:cue='Hold the bolt head. Start the nut by hand.'
    elif text.startswith('Seat the flange nut sideways'):cue='Slide sideways into the open pocket. Align the thread.'
    else:cue=first_sentence(text)
    if card.get('seatingNote') and card['seatingNote'] not in cue:
        cue+=' '+card['seatingNote']
    if 'Temporary support: ' in text:
        support=text.partition('Temporary support: ')[2].partition(' Keep it supported until ')[0]
        cue+=' Temporary support: '+support.strip().rstrip('.')+'.'
    if 'Keep it supported until ' in text:cue+=' Keep supported until '+text.partition('Keep it supported until ')[2].split('. ')[0].strip().rstrip('.')+'.'
    if card.get('supportGroup'):
        names=[parts[k]['name'] for k in card['supportGroup']]
        together=', '.join(names[:-1])+' and '+names[-1]
        cue+=' Keep '+together+' supported together.'
    if card.get('fasteningCue'):cue=card['fasteningCue']
    if card.get('authored'):          # (10 Dec) the agent's step text, and how to hold or clamp the part meanwhile
        cue=' '.join(filter(None,[text,('Hold: '+card['holdNote'].rstrip('.')+'.') if card.get('holdNote') else '']))
    card['caption']=' '.join(dict.fromkeys([*setup_cues,cue]))
    tools=card.get('toolChecks',[])
    labels=[]
    # (10 Dec, final fix round) a counterhold's own words replace the step's only when the step has no cue of its own: the deck nuts' cue carries
    # the rubber washer's squeeze (it printed only 'Hold it with the open-end spanner ...')
    own=bool(card.get('cue'))
    for tool in tools:
        size=tool.get('hexMm');kind=tool.get('tool')
        if not size:continue
        if kind=='torque wrench' and tool.get('counterhold'):
            labels.append(f"{tool['model']} · {tool['swing']}° swing")
            # (10 Dec, fasteners: 15.22 asked for a second 19 mm socket the tools list does not have) the counterhold the check cleared, by name
            hold=tool.get('counterholdTool') or f'a second {size:g} mm socket'
            if not own:card['caption']=f'Hold the bolt head with {hold}. Lower the torque wrench\'s socket beside the nut, then slide it onto the hex.'
        elif kind=='ring spanner' and tool.get('counterhold'):
            labels.append(f"8 mm ring · {tool['model']} / 3 mm hex")
            if not own:card['caption']='Start the nut by hand. Hold it with the ring underneath and turn the screw from above.'
        elif kind=='open-end spanner' and tool.get('counterhold'):
            # (9 Dec) a generic operation: hold the nut with an open-end spanner while turning the screw
            labels.append(f"{size:g} mm open-end spanner / {tool.get('driverHexMm',3):g} mm hex")
            if not own:card['caption']='Start the nut by hand. Hold it with the open-end spanner from the side and turn the screw from its head.'
        elif kind=='long bit':          # (10 Dec) the torque tool on a long bit the check cleared (assembly_access.long_bit)
            labels.append(f"{size:g} mm × {tool['bitLength']:g} bit · {tool['driver']}")
        elif tool.get('toolPath') and not tool.get('straightApproach'):
            labels.append(f"{size:g} mm {kind}"+(f" · {tool['swing']}° swing" if tool.get('swing') else ''))
        elif kind=='deep socket':labels.append(f"{size:g} mm deep socket · {tool['model']} + {tool['extension']}")
        elif kind=='socket': labels.append(f'{size:g} mm socket')
        elif kind=='hex bit':labels.append(f"{size:g} mm hex · {tool['shaftMm']:g} mm reach")
        elif kind=='hex screwdriver':labels.append(f"{size:g} mm hex screwdriver · {tool['shaftMm']:g} mm blade")
    if card.get('torqueNm'):labels.append(f"{card['torqueNm']:g} N·m")
    if card.get('locker'):labels.append(card['locker'])          # (10 Dec) the thread locker at its step
    labels=[x for x in (card.get('fastener'),card.get('authoredTool')) if x]+labels
    card['specs']=list(dict.fromkeys(labels))
    if card.get('obstruction'):
        evidence=card.get('fitEvidence') or [{}];hit=evidence[0]
        obstacle=card.get('obstructionName') or parts.get(card['obstruction'],{}).get('name') or card['obstruction']
        card['holdCue']=f"{obstacle} · {hit['volume']:.3g} mm³ overlap" if hit.get('volume',0)>=.001 else 'Check the approach past '+obstacle+'.'
        if hit.get('pathVolume',0)>=.001:
            card['holdCue']=f"{obstacle} · {hit['pathVolume']:.3g} mm³ overlap during insertion."
        note=card.get('fitNote','')
        if '15 mm countersink' in note and '16 mm' in note:card['holdCue']='15 mm countersink · screw head up to 16 mm. Check flush seating.'
    elif card.get('accessHold'):
        blockers=list(dict.fromkeys(parts.get(k,{}).get('name',k) for t in tools for k in t.get('blockedBy',[])))
        card['holdCue']='Tool blocked by '+', '.join(blockers[:2])+(' and other parts.' if len(blockers)>2 else '.') if blockers else card['accessHold']

    if card.get('toolHold'):
        card['holdCue']=' '.join(dict.fromkeys(filter(None,[card.get('holdCue'),card['toolHold']])))


def make_story(plan, parts, meshes):
    # (9 Dec) a variant with a wiring solve gets its wiring chapter (wiring_guide.py); its tubes and boxes are story parts too
    from wiring_guide import chapter as wiring_chapter, load as wiring_load, resolve as wiring_resolve
    wiring = {}
    solves = {}
    for variant, spec in (plan.get('wiring') or {}).items():
        result = wiring_load(wiring_resolve(spec.get('source', ''))) if variant in plan['variants'] else None
        if result:
            wiring[variant] = wiring_chapter(result, spec.get('tag') or variant, set(meshes), energy=spec.get('energy'))          # (10 Dec) an electrical sequence
            solves[variant] = result
    for variant, chapters in plan['variants'].items():
        chapters[:] = [c for c in chapters if not c.get('wiring')]          # (a story made again: the chapter goes in once)
    extra = {key:mesh for w in wiring.values() for key,mesh in w['meshes'].items() if key not in meshes}
    keys = sorted(meshes) + sorted(extra)
    indices = {key:i for i,key in enumerate(keys)}
    data = {part['id']:part for part in parts}
    bounds = {key:np.array([value[0].min(axis=0), value[0].max(axis=0)]) for key,value in list(meshes.items())+list(extra.items())}
    meshes_all = dict(meshes, **extra)
    from assembly_pose import hinge_open
    released = dict(bounds)
    for key,body in plan.get('hingeBodies', {}).items():
        vertices=meshes[key][0]
        matrix=hinge_open()[body]
        vertices=vertices @ matrix[:3,:3].T + matrix[:3,3]
        released[key]=np.array([vertices.min(axis=0),vertices.max(axis=0)])
    def pack(ids):
        bits=bytearray((len(keys)+7)//8)
        for key in ids:
            i=indices[key]
            bits[i//8] |= 1 << (i%8)
        return base64.b64encode(bits).decode()
    def box(ids,boxes):
        shapes=np.array([boxes[key] for key in ids])
        return np.array([shapes[:,0].min(axis=0),shapes[:,1].max(axis=0)])
    def frame(b):
        return np.r_[b[0]-4,b[1]+4].round(2).tolist()

    clearance = None

    def diagrams(card,station_ids):
        nonlocal clearance
        moving=card['ids'] or card.get('mechanismIds',[])
        boxes=released if card.get('pose')=='hingeOpen' else bounds
        focus=moving or card['context'] or station_ids
        local=box(focus,boxes)
        route=card.get('waypoints') or [card.get('inspectionOffset') or card.get('offset',[0,0,0]),[0,0,0]]
        span=list(route)+[list(v) for v in card.get('offsets',{}).values()]          # (a mirrored pair: both starts in view)
        lo,hi=np.min(span,axis=0),np.max(span,axis=0)
        local=np.array([local[0]+lo,local[1]+hi])
        if card.get('prepare') and card.get('offset'):
            parked=np.asarray(route[0])
            card['prepArrows']=[]
            parked_obstacles=set(station_ids)-set(moving)

            for ring in card['prepare']:
                delta=np.asarray(ring['fromTip']);bb=boxes[ring['id']]
                centre=bb.mean(axis=0)+parked
                card['prepArrows'].append([(centre+delta).round(2).tolist(),centre.round(2).tolist()])
                # The overview keeps the loaded packet at its insertion point when a loose
                # washer can be threaded only on a separate bench. The inset shows that motion.
                swept=bb+parked+np.array([np.minimum(0,delta),np.maximum(0,delta)])
                if any(np.all(swept[1]>=boxes[q][0]-.05) and np.all(swept[0]<=boxes[q][1]+.05) for q in parked_obstacles):
                    card['benchPrep']=True
                    if np.any(delta) and not card.get('prepOffStation'):
                        if clearance is None:
                            from assembly_clearance import Clearance
                            clearance=Clearance(meshes,parts,[])
                        posed=clearance.hinge_open() if card.get('pose')=='hingeOpen' else clearance
                        blocker=posed.path([ring['id']],parked_obstacles,parked+delta,end=parked)
                        if blocker:
                            card['prepOffStation']=blocker
                local[0]=np.minimum(local[0],bb[0]+parked+delta);local[1]=np.maximum(local[1],bb[1]+parked+delta)
        if card.get('poseClose'):
            alt=box(focus,released)
            local=np.array([np.minimum(local[0],alt[0]),np.maximum(local[1],alt[1])])
        # Include enough of the receiver to recognize it even when the active item is a washer.
        context=set(card['context'])-set(moving)
        if context:
            receivers=box(context,boxes)
            reach=max(42.,.35*np.linalg.norm(local[1]-local[0]))
            local=np.array([np.minimum(local[0],np.maximum(receivers[0],local[0]-reach)),
                            np.maximum(local[1],np.minimum(receivers[1],local[1]+reach))])
        card['frame']=frame(local)
        wide=box(station_ids,boxes);card['wideFrame']=frame([np.minimum(wide[0],local[0]),np.maximum(wide[1],local[1])])
        card['scene']=pack(station_ids)
        arrows=[]
        if 'offset' in card:
            for key in ((card.get('leads') or moving) if card.get('repeated') else moving[:1]):
                offset=np.asarray(card.get('offsets',{}).get(key,card['offset']))
                unit=offset/np.linalg.norm(offset)
                own=[offset if not card.get('offsets') or key not in card['offsets'] else np.asarray(card['offsets'][key]),[0,0,0]]
                part=data[key]
                if part.get('m') and not card.get('pose'):
                    target=np.array(part['m'][3::4])
                else:
                    vertices=meshes[key][0]
                    if card.get('pose') and key in plan.get('hingeBodies',{}):
                        m=hinge_open()[plan['hingeBodies'][key]]
                        vertices=vertices@m[:3,:3].T+m[:3,3]
                    proj=vertices@unit
                    target=vertices[proj < proj.min()+.35].mean(axis=0)
                path=[(target+np.asarray(delta)).round(2).tolist() for delta in (own if card.get('offsets') else route)]
                arrows.append(path[::-1] if card.get('withdraw') else path)
        card['arrows']=arrows
        if 'offset' in card:card['arrowIds']=list((card.get('leads') or moving) if card.get('repeated') else moving[:1])[:len(arrows)]

    def same_rings(first,other,flip=(1,1,1)):
        # (9 Dec) the same washers loaded on the same screw, from the same side (mirrored for a mirrored pair): one loading picture
        a,b=first.get('prepare') or [],other.get('prepare') or []
        if len(a)!=len(b):return False
        kind=lambda k:data[k].get('proto') or data[k].get('file') or data[k].get('bom')
        return all(kind(x['id']) and kind(x['id'])==kind(y['id']) and np.allclose(np.multiply(x['fromTip'],flip),y['fromTip'],atol=1e-3) for x,y in zip(a,b))

    def mirrored(first,other):
        # (9 Dec) the same step on the other side of the board: the same text and parts, its approach mirrored across z = 0
        if any(o.get(k) for o in (first,other) for k in ('accessHold','toolHold','obstruction','removal','waypoints','turn','offsets')):return False
        if first.get('authoredStep')!=other.get('authoredStep'):return False
        if not (first.get('offset') and other.get('offset') and first['ids'] and len(other['ids'])==len(first['ids'])):return False
        for field in ('text','station','mode','pose','torqueNm','locker'):
            if first.get(field)!=other.get(field):return False
        a,b=np.asarray(first['offset'],float),np.asarray(other['offset'],float)
        if abs(a[2])<1e-6 or not np.allclose(b,[a[0],a[1],-a[2]],atol=1e-4):return False
        if not same_rings(first,other,(1,1,-1)):return False
        kinds=lambda o:sorted(data[k].get('proto') or data[k].get('file') or data[k].get('bom') or '' for k in o['ids'])
        return all(kinds(first)) and kinds(first)==kinds(other)

    def repeatable(first,other,used):
        # (9 Dec) One step per operation, not per screw (IKEA): identical consecutive operations become one card with "n x".
        # They move along the same vector, so parts that do not overlap when seated never meet on the way; a nut's spin
        # animation is dropped from such a card (see merged below).
        if any(o.get('accessHold') or o.get('toolHold') for o in (first,other)):return False
        if first.get('authoredStep')!=other.get('authoredStep'):return False          # (10 Dec) never across the steps the agent wrote
        if not (first.get('offset') and first['ids'] and len(other['ids'])==len(first['ids'])): return False
        for field in ('text','station','offset','mode','pose','torqueNm','locker'):
            if first.get(field)!=other.get(field): return False
        if any(o.get(k) for o in (first,other) for k in ('obstruction','waypoints')): return False
        if any(bool(first.get(k))!=bool(other.get(k)) for k in ('removal','withdraw')): return False          # (4 screws out: one card)
        if bool(first.get('turn'))!=bool(other.get('turn')) or not same_rings(first,other): return False
        def kind(o):
            return [data[k].get('proto') or data[k].get('file') or data[k].get('bom') for k in o['ids']]
        def tool_kinds(o):
            return [(t.get('tool'),t.get('hexMm'),t.get('shaftMm'),t.get('handleDiameter')) for t in o.get('toolChecks',[])]
        if tool_kinds(first)!=tool_kinds(other): return False
        return all(kind(first)) and kind(first)==kind(other)

    def wiring_at(variant,chapters):
        """(10 Dec) where wiring_section will put the wiring chapter, from the plan's own chapters (the same rule): the chapters after it
        must show what it fitted, so the story knows the place before it builds them"""
        w=wiring[variant];spec=plan['wiring'][variant]
        model={k for st in w['steps'] for k in st['ids'] if k in data}
        titles=[c['title'] for c in chapters]
        if spec.get('before') in titles:return titles.index(spec['before'])
        return 1+max((i for i,c in enumerate(chapters) if any(k in model for op in c['ops'] for k in op['ids'])),default=len(chapters)-1)

    def wiring_section(variant,sections,placed_after):
        """the wiring chapter after the chapter that places the last of its parts the model has (else after the last), or
        before the chapter its plan names; its steps show the station as it stands then, the parts placed and the wires fitted"""
        w=wiring[variant];spec=plan['wiring'][variant];chapters=plan['variants'][variant]
        model={k for st in w['steps'] for k in st['ids'] if k in data}
        titles=[s['title'] for s in sections]
        if spec.get('before') in titles:at=titles.index(spec['before'])
        else:at=1+max((i for i,s in enumerate(sections) if any(k in model for op in s['ops'] for k in op['ids'])),default=len(sections)-1)
        then=placed_after[at-1] if at>0 else {}
        last=next((op for s in reversed(sections[:at]) for op in reversed(s['ops'])),None)
        station=last['station'] if last else 'wiring'
        camera=list(last['camera']) if last and last.get('camera') else [34,24]
        base={k for k,s in then.items() if s==station} or set(then)
        placed,fitted,ops=set(),[],[]
        for st in w['steps']:
            if st['kind']=='place' and all(k in then for k in st['ids']):continue          # (the guide placed it already)
            if st['kind']=='place':placed.update(st['ids'])
            elif st['kind']=='wire':fitted.append(st['wire'])          # (10 Dec: a 'check' step has words only)
            visible=sorted((base|placed|set(fitted)|set(st['ids']))&set(indices))
            focus=[k for k in st['ids'] if k in bounds] or visible
            op=dict(mode=st['kind'],ids=st['ids'],context=[k for k in st.get('lies_on',[]) if k in indices],pick=st['action'],action=st['action'],
                    text=st['text'],caption=st['caption'],notes=st['notes'],specs=st['specs'],camera=camera,station=station,source=[],arrows=[],
                    wiring=st['wiring'],frame=frame(box(focus,bounds)),wideFrame=frame(box(visible,bounds)),scene=pack(visible))
            if st['kind']=='wire':op['colors']={st['wire']:[round(255*c) for c in w['wires'][st['wire']]['color']]}
            if st.get('hold'):op['holdCue']=st['hold']          # (10 Dec) a hold point: the PDF prints it first ('HOLD'), before the step's words
            ops.append(op)
        if not ops:return None
        final=sorted((base|placed|set(fitted))&set(indices));active=sorted(placed|set(fitted))
        overview=dict(ids=active,context=sorted(base),scene=pack(final),mode='overview',pick=w['title'],camera=[34,24],text='',notes=[],
                      station=station,source=[],arrows=[],baseIds=sorted(base),frame=frame(box(active or final,bounds)),wideFrame=frame(box(final,bounds)))
        detail=list(w.get('notes') or [])+(['Wiring solve: '+w['name']] if w['name'] else [])          # (10 Dec) the plan's words for the chapter first
        if w['failed']:detail.append('Not routed (the solve reports them): '+', '.join(map(str,w['failed']))+'.')
        chapters.insert(at,dict(title=w['title'],ops=[],items=w['items'],detail=detail,wiring=True,placed=list(spec.get('placed') or [])))          # (10 Dec) the parts it fits
        sections.insert(at,dict(title=w['title'],ops=ops,inventory=[],inspectionIds=[],overview=overview,wiring=spec.get('tag') or variant))
        return at

    # (9 Dec) Fewer, fuller steps (IKEA): after the per-operation merges above, three passes over a chapter's cards. Each
    # keeps every operation (its text in the notes, its part in the picture, its arrow) and never merges a held step.
    HELD=('accessHold','toolHold','obstruction','holdCue','removal','waypoints','withdraw','poseClose','pose','fixture','wiring',
          'inspectIds','inspectionOffset','mechanismIds')
    scene_of={}

    def kind(k):
        part=data.get(k,{})
        return part.get('proto') or part.get('file') or part.get('bom') or part.get('name') or k

    def free(card,modes=('slide','flex')):
        return bool(card.get('offset') and card['ids'] and card['mode'] in modes and not any(card.get(k) for k in HELD))

    def own(card,k):
        return np.asarray(card.get('offsets',{}).get(k,card['offset']),float)

    def leads(card):
        return card.get('leads') or [card.get('carrier') or card['ids'][0]]

    def swept(card,k):
        b=bounds[k];d=own(card,k)
        return np.array([np.minimum(b[0],b[0]+d),np.maximum(b[1],b[1]+d)])

    def apart(a,b):
        # no part of one card meets a part of the other anywhere along their approaches: either order works
        boxes=[swept(b,k) for k in b['ids']]
        for k in a['ids']:
            p=swept(a,k)
            if any(np.all(p[1]>q[0]-.05) and np.all(p[0]<q[1]+.05) for q in boxes):return False
        return True

    def combined(cards,station_ids,**fields):
        """one card for several: all parts, each along its own approach, every note, tool and source operation"""
        first=cards[0];card={k:v for k,v in first.items() if k not in ('prepOffStation','benchPrep','prepArrows','arrows')}          # (worked out again below)
        ids=[k for c in cards for k in c['ids']]
        card.update(ids=ids,offsets={k:own(c,k).round(5).tolist() for c in cards for k in c['ids']},
                    source=sorted(n for c in cards for n in c['source']),
                    context=list(dict.fromkeys(k for c in cards for k in c['context'] if k not in ids)),
                    notes=list(dict.fromkeys(n for c in cards for n in c['notes'] if not n.startswith('Repeat at all '))),
                    specs=list(dict.fromkeys(x for c in cards for x in c.get('specs',[]))),
                    caption=' '.join(dict.fromkeys(c['caption'] for c in cards if c.get('caption'))),repeated=True)
        tools=[t for c in cards for t in c.get('toolChecks',[])]
        if tools:card['toolChecks']=tools
        torque=next((c['torqueNm'] for c in cards if c.get('torqueNm')),None)
        if torque:card['torqueNm']=torque
        locker=next((c['locker'] for c in cards if c.get('locker')),None)          # (10 Dec) the thread locker a step names prints with it
        if locker:card['locker']=locker
        card.pop('turn',None)
        card.update(fields)
        diagrams(card,station_ids);scene_of[id(card)]=station_ids
        return card

    def pressed(card):
        # a part pressed or stuck on where it lies (tape, pads, foam): nothing moves
        return bool(card['mode']=='flex' and card['ids'] and not card.get('offset') and not any(card.get(k) for k in HELD))

    def spread(cards):
        # the same operation at several places, each along its own approach (a deck's kick, a box's sides): one card when
        # no two of them meet on the way, so the order does not matter
        out=[]
        for card in cards:
            last=out[-1] if out else None
            if last is not None and last.get('authoredStep')!=card.get('authoredStep'):out.append(card)
            elif last is not None and pressed(last) and pressed(card) and last['station']==card['station'] and last['text']==card['text']:
                # (10 Dec) the same kind under two names (the front and the rear deck's grip tape) is not '2 × Grip tape, front deck'
                same=last['unitKinds']==card['unitKinds'] and last['unitPick']==card['unitPick'];n=len(last['ids'])//max(1,len(last['unitKinds']))+len(card['ids'])//max(1,len(card['unitKinds']))
                merged=dict(last,ids=last['ids']+card['ids'],source=sorted(last['source']+card['source']),repeated=True,firstIds=last.get('firstIds') or list(last['ids']),
                            context=list(dict.fromkeys(k for c in (last,card) for k in c['context'] if k not in last['ids']+card['ids'])),
                            pick=f"{n} × {last['unitPick']}" if same else last['pick']+' + '+card['pick'],
                            unitPick=last['unitPick'] if same else last['pick']+' + '+card['pick'])
                if not same:merged['unitKinds']=last['unitKinds']+card['unitKinds']
                diagrams(merged,scene_of[id(card)]);scene_of[id(merged)]=scene_of[id(card)]
                out[-1]=merged
            elif (last is not None and free(last) and free(card) and last['station']==card['station'] and last['text']==card['text'] and last['mode']==card['mode']
                    and last.get('torqueNm')==card.get('torqueNm') and last.get('locker')==card.get('locker') and last['unitKinds']==card['unitKinds'] and same_rings(last,card)
                    and {(t.get('tool'),t.get('hexMm')) for t in last.get('toolChecks',[])}=={(t.get('tool'),t.get('hexMm')) for t in card.get('toolChecks',[])}
                    and apart(last,card)):
                n=len(leads(last))+len(leads(card))
                merged=combined([last,card],scene_of[id(card)],leads=leads(last)+leads(card),pick=f"{n} × {last['unitPick']}",
                                unitPick=last['unitPick'],unitKinds=last['unitKinds'],firstIds=last.get('firstIds') or list(last['ids']))
                if last.get('prepare'):merged['prepareEach']=n
                merged['notes'].append(f'Repeat at all {n} marked positions.')
                out[-1]=merged
            else:out.append(card)
        return out

    def axis(k,u):
        # a point on the part's axis: the model's own origin when it gives one, else its box centre
        m=data.get(k,{}).get('m')
        return np.array(m[3::4],float) if m else bounds[k].mean(axis=0)

    def extent(k,point,u):
        # (length along the axis, radius about it) of the part
        v=meshes_all[k][0]-point
        along=v@u
        return float(np.ptp(along)),float(np.linalg.norm(v-np.outer(along,u),axis=1).max())

    def stacks(cards):
        # a joint as one step: the screws (slender, the lead) and what goes on them along their own axes (washers, spacers,
        # nuts), each part with its own arrow side
        out=[];i=0
        while i<len(cards):
            group=[cards[i]];lines=[]
            if free(cards[i],('slide',)):
                j=i
                while (j<len(cards) and free(cards[j],('slide',)) and cards[j]['station']==cards[i]['station']
                       and cards[j].get('authoredStep')==cards[i].get('authoredStep')):
                    card=cards[j];new=[]
                    for k in leads(card):
                        u=own(card,k);u=u/np.linalg.norm(u);p=axis(k,u);length,radius=extent(k,p,u)
                        # (fastener-sized: a screw, a bolt, a pin, up to an M16 head; a motor or a tube is no lead)
                        if length<.9*2*radius or radius>12 or any(np.linalg.norm(np.cross(p-q,a))<.5 and abs(u@a)>.999 for q,a,_ in lines):new=None;break
                        new.append((p,u,radius))
                    if new is None:break
                    lines+=new;j+=1
                leads_end=j
                first_line=[]
                while (lines and j<len(cards) and free(cards[j],('slide',)) and cards[j]['station']==cards[i]['station']
                       and cards[j].get('authoredStep')==cards[i].get('authoredStep')):
                    on=True;here=[]
                    for k in cards[j]['ids']:
                        u=own(cards[j],k);u=u/np.linalg.norm(u);c=axis(k,u)
                        hit=next((n for n,(q,a,r) in enumerate(lines) if abs(u@a)>.999 and np.linalg.norm(np.cross(c-q,a))<.5 and extent(k,q,a)[1]<=2*r),None)
                        if hit is None:on=False;break
                        if hit==0:here.append(k)
                    if not on:break
                    first_line+=here;j+=1
                group=cards[i:j] if j>leads_end else [cards[i]]
            if len(group)>1:
                card=combined(group,scene_of[id(group[-1])],leads=[k for c in (group[0],group[-1]) for k in leads(c)],
                              pick=stack_pick(group[:leads_end-i],group[leads_end-i:],len(lines)),
                              unitPick=' + '.join(c['unitPick'] for c in group),unitKinds=[k for c in group for k in c['unitKinds']],
                              firstIds=list(group[0].get('firstIds') or group[0]['ids'])+first_line)
                if group[0].get('prepare') and group[0].get('prepareEach'):card['prepareEach']=group[0]['prepareEach']
                n=len(lines)
                if n>1:card['notes'].append(f'Repeat at all {n} marked positions.')
                out.append(card);i+=len(group)
            else:out.append(cards[i]);i+=1
        return out

    def stack_pick(heads,rest,lines):
        # "3 × M4 × 20 flanged button-head screw + washer + locknut": the screws in full, then what goes on each of them
        # (its count only when it is not one a screw, its thread size only when the screws do not name it)
        # (10 Dec) a screw among the rest (the other side's screws on the same axes) keeps its size and joins the same screws' count:
        # '2 × M5 × 25 button-head screw + 4 × washer + 4 × locknut + × 25 button-head screw' was printed for four screws
        sizes=set(re.findall(r'\bM\d+(?:\.\d+)?\b',' '.join(c['pick'] for c in heads)))
        own=[]
        for c in heads:
            hit=re.match(r'^(\d+) × (.+)$',c['pick'])
            own.append([int(hit[1]),hit[2]] if hit else [1,c['pick']])
        counts={}
        for c in rest:
            name=c['unitPick']
            if not re.match(r'^M\d+(?:\.\d+)?\s+×',name):
                for size in sizes:name=re.sub(r'^'+re.escape(size)+r'\s+','',name)
            n=len(c['ids'])//max(1,len(c['unitKinds']))
            same=next((h for h in own if h[1]==name),None)
            if same:same[0]+=n
            else:counts[name]=counts.get(name,0)+n
        names=[f'{n} × {name}' if n>1 else name for n,name in own]+[name if n==lines else f'{n} × {name}' for name,n in counts.items()]
        return ' + '.join(dict.fromkeys(names))

    def side_free(text):
        return re.sub(r'(?i)left|right','side',str(text))

    def alike(k,q):
        # the same part, or its left/right twin: the same kind, or (a project's parts are kinds of their own) the same name
        # but for left and right and the same size
        if side_free(kind(k))==side_free(kind(q)):return True
        named=lambda x:data.get(x,{}).get('name') or ''
        return bool(named(k)) and side_free(named(k))==side_free(named(q)) and np.allclose(np.ptp(bounds[k],axis=0),np.ptp(bounds[q],axis=0),atol=.3)

    def twin(a,b):
        """the mirror planes (axis, coordinate) across which b is a's mirror image (the other side's sub-assembly): a set,
        empty when it is none ('any' for a check without parts, said the same way on each side)"""
        if a['mode']!=b['mode'] or len(a['ids'])!=len(b['ids']) or a.get('torqueNm')!=b.get('torqueNm') or a.get('locker')!=b.get('locker') or a.get('pose')!=b.get('pose'):return set()
        if any(c.get(k) for c in (a,b) for k in HELD if k!='pose') or side_free(a['text'])!=side_free(b['text']) or a.get('authored') or b.get('authored'):return set()
        if bool(a.get('offset'))!=bool(b.get('offset')):return set()
        if not a['ids']:return 'any'          # (a check done on each side: the same words)
        ca=np.array([bounds[k].mean(axis=0) for k in a['ids']]);cb=np.array([bounds[k].mean(axis=0) for k in b['ids']])
        planes=set()
        for d in range(3):
            flip=np.ones(3);flip[d]=-1
            plane=(ca[:,d].mean()+cb[:,d].mean())/2
            image=ca*flip;image[:,d]+=2*plane
            used=set();ok=True
            for i,k in enumerate(a['ids']):
                j=next((j for j,q in enumerate(b['ids']) if j not in used and alike(k,q) and np.linalg.norm(cb[j]-image[i])<.5),None)
                if j is None or (a.get('offset') and not np.allclose(own(a,k)*flip,own(b,b['ids'][j]),atol=1e-3)):ok=False;break
                used.add(j)
            if ok and same_rings(a,b,flip):planes.add((d,round(float(plane),1)))
        return planes

    def mirror_blocks(cards):
        # a left and a right sub-assembly built the same way, mirrored: the first side's steps, each marked x2 (mirrored)
        out=[];i=0;known={}
        def pair(x,y):
            if (x,y) not in known:known[x,y]=twin(cards[x],cards[y])
            return known[x,y]
        while i<len(cards):
            size=0
            for k in range((len(cards)-i)//2,0,-1):
                common=None
                for t in range(k):
                    planes=pair(i+t,i+k+t)
                    if not planes:common=set();break
                    if planes!='any':common=set(planes) if common is None else common&planes          # (one plane for the whole side)
                    if common is not None and not common:break
                if common:size=k;break
            if not size:
                out.append(cards[i]);i+=1;continue
            for t in range(size):
                a=dict(cards[i+t]);b=cards[i+size+t]
                a.update(mirrorIds=b['ids'],mirrorSource=list(b['source']),source=sorted(a['source']+b['source']),pick=a['pick']+' · ×2 mirrored' if a['pick'] else '',
                         notes=a['notes']+['Then the same on the other side, mirrored.'])
                out.append(a)
            i+=2*size
        return out

    references=set(plan.get('references') or ())          # (10 Dec) reference objects: already in place, context (ghosts), never installed

    def together(first,other):
        # (10 Dec) the units of one authored step make one card, each part along its own approach, unless one of them holds
        if first.get('authoredStep') is None or other.get('authoredStep')!=first['authoredStep'] or first['station']!=other['station']:return False
        return not any(o.get(k) for o in (first,other) for k in ('accessHold','toolHold','obstruction','waypoints','turn','removal','withdraw','poseClose','prepare'))

    all_variants={}
    for variant,chapters in plan['variants'].items():
        stations={}
        placed_after=[]
        sections=[]
        wired=wiring_at(variant,chapters) if variant in wiring else None
        for number,chapter in enumerate(chapters):
            if number==wired and sections:          # (10 Dec) the wiring chapter goes in here: what it places and the wires it fits stay in every later picture
                last=next((op for s in reversed(sections) for op in reversed(s['ops'])),None)
                for st in wiring[variant]['steps']:
                    for k in list(st['ids'])+([st['wire']] if st['kind']=='wire' else []):
                        if k in indices:stations.setdefault(k,last['station'] if last else 'wiring')
            raw=chapter['ops']; order=list(range(len(raw))); ops=[raw[n] for n in order]; panels=[]; setup={}; changed=set(); inspections=[]
            index=0;initial=[];inspection_ids=[]
            while index<len(ops):
                first=ops[index]; station=first['station']; start=index
                if first.get('inspectIds'):
                    inspections.append(first['text']);inspection_ids.extend(first['inspectIds']);index+=1; continue
                members=list(first['ids'])
                before=[k for k,s in stations.items() if s==station]
                if not before and len(members)==1 and first['mode']=='place' and members[0] not in stations:
                    setup[station]=(order[index],first['text'],members[0],first.get('cue'))
                    stations[members[0]]=station; changed.update(members); index+=1; continue
                index+=1
                while index<len(ops) and (repeatable(first,ops[index],members) or together(first,ops[index])):
                    members.extend(ops[index]['ids']); index+=1
                mirror=None
                if index-start==1 and index<len(ops) and mirrored(first,ops[index]):
                    mirror=ops[index]; members.extend(mirror['ids']); index+=1
                phases=ops[start:index]
                card={k:v for k,v in first.items() if k not in ('context','frame','entryOffset')}
                if mirror is not None:
                    card['offsets']={**{k:first['offset'] for k in first['ids']},**{k:mirror['offset'] for k in mirror['ids']}}
                card.update(ids=members,source=order[start:index],context=list(dict.fromkeys(k for o in phases for k in o['context'] if k not in members and (k in stations or k in references))))
                for k in card['context']:
                    if k in references:stations.setdefault(k,station)          # (the owner's part stays in view at this station)
                prefixes=[];setup_cues=[]
                for location,(n,instruction,key,setup_cue) in list(setup.items()):
                    if location==station or key in members:
                        prefixes.append(instruction);setup_cues.append(setup_cue or instruction.split('. ')[0].rstrip('.')+'.');card['source'].append(n);del setup[location]
                card['source'].sort()
                if first.get('ringCounterhold') and not plan.get('cleared'):
                    card['text']=card['text'].replace('Tighten until the rubber washer just bulges.',
                        'For the trial fit, start the nut by hand. Final deck-fastener preload requires joint testing.')
                card['notes']=prefixes+[card['text']]
                if len(phases)>1:
                    if any('toolChecks' in o for o in phases):card['toolChecks']=[t for o in phases for t in o.get('toolChecks',[])]
                    pick=first['pick']
                    if first.get('prepare'):          # (10 Dec) 'n × screw + k × washer' counts every washer of the n screws, as a stack's name does ('4 × M4 × 16 ... + 2 × M4 washer' read as two washers in all)
                        pick=re.sub(r'(\+ )(\d+) × ',lambda m:m[1]+str(int(m[2])*len(phases))+' × ',pick)
                    card['repeated']=True; card['pick']=str(len(phases))+' × '+pick+(' (mirrored)' if mirror is not None else '')
                    card['leads']=[o.get('carrier') or o['ids'][0] for o in phases]          # (one arrow per screw, not per washer)
                    card['firstIds']=list(first['ids'])          # (the PDF's close-up of one position)
                    if first.get('prepare'):card['prepareEach']=len(phases)          # (the first stack's loading shows them all)
                    card.pop('turn',None)          # (one spin centre cannot serve n nuts)
                    card['notes']+=['Repeat at all '+str(len(phases))+' marked positions.']
                    if first.get('authoredStep') is not None and not all(repeatable(first,o,members) for o in phases[1:]):
                        # (10 Dec) one authored step of different parts: their names, each along its own approach
                        card['pick']=' + '.join(dict.fromkeys(o['pick'] for o in phases))
                        card['notes']=[n for n in card['notes'] if not n.startswith('Repeat at all ')]
                        moved=[o for o in phases if o.get('offset')]
                        if moved:
                            card['offset']=moved[0]['offset']
                            card['offsets']={k:o['offset'] for o in moved for k in o['ids']}
                            card['leads']=[o.get('carrier') or o['ids'][0] for o in moved]
                tools=card.get('toolChecks',[])
                if tools and not card.get('accessHold'):
                    size=tools[0].get('hexMm');reach=max(t['shaftMm'] for t in tools)
                    if len({(t.get('tool'),t.get('hexMm')) for t in tools})>1:
                        card['notes'].append('Use the verified approach for each position. Follow any blue side-entry arrows and check swing room for your torque handle.')
                    elif tools[0].get('tool')=='open-end spanner' and tools[0].get('counterhold'):
                        card['notes'].append(f"Hold the nut with a {tools[0].get('model','open-end spanner')} from the side shown (jaw toward the part, handle outwards) and turn the screw with a {tools[0].get('driverHexMm',3):g} mm hex key.")
                    elif tools[0].get('tool')=='ring spanner' and tools[0].get('counterhold'):
                        card['notes'].append('Bring the ring in from the outer deck edge, beyond the screw tip. Slide it onto the hand-started nut and hold it steady. Turn the screw with a 3 mm hex driver. Withdraw the ring along the same path.')
                    elif tools[0].get('toolPath') and not tools[0].get('straightApproach') and tools[0].get('swing'):
                        t=tools[0]
                        card['notes'].append(f"Use a {size:g} mm {t['tool']}. The side entry and {t['swing']}° swing clear for a head up to Ø{t['headDiameter']:g} mm and a handle up to {t['toolLength']:g} × {t['toolWidth']:g} mm. Follow the blue tool arrow.")
                    elif tools[0].get('tool')=='deep socket':
                        card['notes'].append(f"Use {tools[0]['model']} on the {tools[0]['extensionMm']} mm extension ({tools[0]['extension']}). Insert along the nut axis.")
                    elif tools[0].get('tool')=='socket':card['notes'].append(f'Straight clearance checked for a {size:g} mm socket. Check handle swing with your wrench.')
                    elif tools[0].get('tool')=='long bit':
                        # (10 Dec, final fix round) the torque tool the check cleared on its long bit (assembly_access.long_bit): its words, its sizes
                        t=tools[0]
                        card['notes'].append(f"Use the {size:g} mm × {t['bitLength']:g} mm hex bit ({t['bit']}) in the {t['driver']}: its Ø{t['bladeDiameter']:g} blade reaches "
                                             f"the screw where a bit holder does not; nothing else of the tool comes nearer than {t['clearFromMm']:g} mm along the screw's axis.")
                    elif tools[0].get('tool')=='hex screwdriver':
                        # (9 Dec) the slim blade passes where a 1/4-inch bit holder does not (the carriage rib's Ø6.5 access holes)
                        card['notes'].append(f'Use a {size:g} mm hex screwdriver or a long {size:g} mm hex key with at least {reach:g} mm of blade. '
                                             f'It reaches through the access hole; a 1/4-inch bit holder is too thick.')
                    elif size:
                        diameter=tools[0].get('handleDiameter',24)
                        card['notes'].append(f'Use a {size:g} mm hex bit with {reach:g} mm of clear shaft before the wider drive (up to Ø{diameter:g} mm).')
                presentation(card,setup_cues,data)
                old=dict(stations)
                stations.update(dict.fromkeys(members,station))
                changed.update(members)
                scene=set(k for k,s in stations.items() if s==station)|set(card['context'])
                if card.get('removal') and members:
                    scene.update(k for k,s in old.items() if s==old.get(members[0]))
                if not scene:
                    raise ValueError('Missing assembly context for '+card['text'])
                if not panels:initial=sorted(set(before)|set(card['context']))
                diagrams(card,sorted(scene))
                scene_of[id(card)]=sorted(scene);card['unitPick']=first['pick'];card['unitKinds']=[kind(k) for k in first['ids']]
                panels.append(card)
            if setup:
                raise ValueError('Unpaired loose component in '+chapter['title']+': '+str(setup))
            placed_after.append(dict(stations))
            section=dict(title=chapter['title'],ops=panels,inventory=inspections,inspectionIds=inspection_ids)
            if panels:
                # A closure tested and then reopened is illustrated in its assembled test position.
                result=next((p for p in reversed(panels) if not p.get('removal') and p['ids']),panels[-1])
                ids=set(unpack_scene({'parts':keys},result)); active=sorted(ids & changed)
                targets=set(active)|{k for p in panels for k in p['context'] if k in ids}
                overview=dict(ids=active,context=sorted(ids-set(active)),scene=pack(ids),
                              mode='overview',pick=chapter['title'],camera=[34,24],text='',notes=[],
                              station=result['station'],source=[],arrows=[])
                overview['baseIds']=initial;overview['frame']=frame(box(targets or ids,bounds)); overview['wideFrame']=frame(box(ids,bounds))
                section['overview']=overview
            section['ops']=mirror_blocks(stacks(spread(panels)))
            for card in section['ops']:
                for field in ('unitPick','unitKinds'):card.pop(field,None)
            sections.append(section)
        if variant in wiring:wiring_section(variant,sections,placed_after)
        for i,s in enumerate(sections):
            if 'overview' not in s:
                target=next((q for q in sections[i+1:] if q['ops']),None)
                if not target: raise ValueError('Preparation needs a receiving section')
                s['overview']=dict(target['overview'],pick=target['title'])
        all_variants[variant]=sections
    story=dict(parts=keys,variants=all_variants)
    if wiring:
        story['wiring']={variant:dict(tag=plan['wiring'][variant].get('tag') or variant,wires=w['wires'],boxes=w['boxes'],files=w['files'],
                                      source=plan['wiring'][variant].get('source',''),ok=w['ok'],failed=w['failed'])
                         for variant,w in wiring.items()}
        # (11 Dec) the electrical model the guide's Electronics draws its schematic and electrical steps from (wiring_model.py)
        from wiring_model import model as electrical_model, load_design
        cad_wires={p['id']:p.get('name','') for p in parts if isinstance(p,dict) and p.get('bom')=='wiring'}
        for variant,spec in story['wiring'].items():
            try:
                spec['electrical']=electrical_model(solves[variant],spec['tag'],keys,energy=plan['wiring'][variant].get('energy'),wiring_parts=cad_wires,
                                                    design=load_design(wiring_resolve(spec['source'])))
            except Exception as error:          # (a model it cannot make never stops the guide: the section says so)
                import sys
                print('wiring_model: %s: %s' % (variant, error), file=sys.stderr)
    return story
