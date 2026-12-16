"""Project-local build envelopes from an owner's recorded printer specification."""
import re

import print_beds as beds

NUMBER = r'(\d+(?:[.,]\d+)?)'
UNIT = r'(millimet(?:er|re)s?|centimet(?:er|re)s?|mm|cm|inches|inch|in|″)'
SEP = r'\s*(?:×|x|by)\s*'
TRIPLE = re.compile(NUMBER+r'\s*'+UNIT+r'?'+SEP+NUMBER+r'\s*'+UNIT+r'?'+SEP+NUMBER+r'\s*'+UNIT+r'(?!\w)',re.I)
PAIR = re.compile(NUMBER+r'\s*'+UNIT+r'?'+SEP+NUMBER+r'\s*'+UNIT+r'(?!\w)',re.I)
NOZZLE = re.compile(NUMBER+r'\s*'+UNIT+r'\s*(?:[-‐]\s*)?(?:nozzle|düse)\b|(?:nozzle|düse)(?:\s+diameter)?\s*(?:of|is|:|=)?\s*'+NUMBER+r'\s*'+UNIT+r'\b',re.I)
BED = r'(?:(?:print(?:er|able)? |build |heated )?bed|build (?:volume|area|plate|envelope)|print(?:able)? (?:volume|area)|bauraum|druckbett)'
MACHINE = re.compile(r'\b(?:printer|drucker|'+BED+r')\b',re.I)
MATERIAL = re.compile(r'(?<![A-Z0-9-])('+'|'.join(re.escape(m) for m in sorted(beds.MATERIALS,key=len,reverse=True))+r')(?![A-Z0-9-])',re.I)
UNCERTAIN = re.compile(r'\b(?:without (?:a )?printer|cannot print|can.t print|might (?:buy|get|use)|considering|hypothetical|if (?:I|we) had|no printer|wish I had|looking (?:to buy|for) a printer)\b',re.I)


def millimeters(value, unit):
    unit=unit.lower()
    factor=10. if unit=='cm' or unit.startswith('centimet') else 25.4 if unit in ('in','inch','inches','″') else 1.
    return round(float(value.replace(',','.'))*factor,4)


def envelope(sentence):
    triples=list(TRIPLE.finditer(sentence))
    pairs=[p for p in PAIR.finditer(sentence) if not any(t.start()<=p.start()<t.end() for t in triples)]
    found=[]
    for match in sorted(triples+pairs,key=lambda m:m.start()):
        before,after=sentence[:match.start()],sentence[match.end():]
        bed_before=re.search(r'\b'+BED+r'(?:\s+(?:size|dimensions?))?\s*(?:(?:of|is|are|measures?|up to|at most)\s+|[:=]\s*)?$',before,re.I)
        bed_after=re.match(r'\s*'+BED+r'\b(?!\s+(?:cover|model|mockup|protector|sample|drawing))',after,re.I)
        owned=re.search(r'\b(?:my|our|I (?:have|own|use)|we (?:have|own|use))\s+(?:an?\s+)?$',before,re.I)
        printer_after=re.match(r'\s*(?:(?:desktop|FDM|3D|'+MATERIAL.pattern+r')\s+){0,3}printer\b',after,re.I)
        if not (bed_before or bed_after or owned and printer_after):continue
        groups=match.groups();default=groups[-1];values=[]
        for i in range(0,len(groups),2):
            values.append(millimeters(groups[i],groups[i+1] or default))
        if all(10<=n<=2500 for n in values):
            found.append(values+[None]*(3-len(values)))
    return found[0] if len(found)==1 else None


def filaments(text, machine_context):
    materials=[]
    for m in MATERIAL.finditer(text):
        before=text[:m.start()];after=text[m.end():]
        adjective=re.match(r'\s+(?:(?:3D|FDM)\s+)?printer\b',after,re.I)
        # Treat only the material list belonging to the printer as capabilities.
        clause=re.split(r'[.;!?]|\b(?:make|design|build the|print the|case|tray|part should)\b',before,flags=re.I)[-1]
        indicators=list(re.finditer(r'\b(?:filaments?(?:\s+(?:are|is|available))?|(?:printer|it)\s+(?:can\s+)?(?:uses?|prints?|supports?|accepts?)|I (?:have|stock|use)|loaded with|nozzle(?=\s*(?:and|,|with))|prints? with)\b',clause,re.I))
        connected=False
        if indicators:
            tail=MATERIAL.sub('',clause[indicators[-1].end():])
            tail=re.sub(r'\b(?:and|or|with|only|ordinary|regular|standard|black|white|grey|gray|both|filament)\b','',tail,flags=re.I)
            connected=not re.sub(r'[\s,:/+-]','',tail)
        if re.search(r'\b(?:except|unavailable|unsupported|not|cannot|can.t)\b',clause,re.I):continue
        if adjective or machine_context and connected:
            name=m.group(1).upper()
            if name not in materials:materials.append(name)
    return materials


def read_text(text):
    sentences=re.split(r'(?<=[.!?;])\s+|\n+',text)
    candidates=[]
    for pos,sentence in enumerate(sentences):
        if not MACHINE.search(sentence) or UNCERTAIN.search(sentence):continue
        previous=sentences[pos-1] if pos else ''
        if UNCERTAIN.search(previous) and not re.search(r'\b(?:my|our|I own|we own)\b',sentence,re.I):continue
        volume=envelope(sentence)
        context=sentence
        for following in sentences[pos+1:pos+3]:
            if UNCERTAIN.search(following):break
            if re.match(r'\s*(?:its |it (?:uses|supports|prints|accepts)|the nozzle|filaments?:|I (?:have|stock) .*filament)',following,re.I):
                context+=' '+following
            else:break
        nozzle=NOZZLE.search(context)
        diameter=None
        if nozzle:
            n,u,n2,u2=nozzle.groups()
            diameter=millimeters(n or n2,u or u2)
            if not .1<=diameter<=2.4:diameter=None
        materials=filaments(context,True)
        if volume or diameter or materials:
            candidates.append(dict(volume=volume or [None,None,None],nozzle=diameter,materials=materials,clearance=3.0))
    if not candidates:return None
    profiles={tuple(p['volume']) for p in candidates if any(p['volume'])}
    nozzles={p['nozzle'] for p in candidates if p['nozzle']}
    material_sets={tuple(p['materials']) for p in candidates if p['materials']}
    if max(map(len,(profiles,nozzles,material_sets)))>1:return None
    return dict(volume=list(next(iter(profiles),(None,None,None))),nozzle=next(iter(nozzles),None),
                materials=list(next(iter(material_sets),())),clearance=3.0)


def recorded(db,pid,owner_sources=None):
    if owner_sources is None:
        rows=db.execute("""SELECT id,content,'brief' AS origin,created FROM entry WHERE project=? AND kind='note'
            UNION ALL SELECT id,text,'message',created FROM project_message WHERE project=?
            ORDER BY created DESC""",(pid,pid))
        videos=db.execute("SELECT id,created FROM entry WHERE project=? AND mime LIKE 'video/%' ORDER BY created DESC",(pid,))
    else:
        latest_first=sorted(owner_sources,key=lambda s:s.get('created') or 0,reverse=True)
        rows=((s['key'].partition(':')[2],s['text'],'message' if s['kind']=='prompt' else 'brief',s.get('created') or 0)
              for s in latest_first if s['kind'] in ('note','prompt'))
        videos=((s['id'],s.get('created') or 0) for s in latest_first if s['kind']=='media' and s['mime'].startswith('video/'))
    latest=None
    for key,text,origin,created in rows:
        result=read_text(text)
        if result:
            latest=(created,dict(result,source=origin,sourceId=str(key)))
            break
    # Spoken owner requirements are already cached by the scoped reference tool.
    import json
    import projects
    clips={}
    folder=projects.ROOT/'workspaces'/pid/'narration'
    for cached in folder.glob('*.json'):
        try:
            if cached.stat().st_size>500_000:continue
            chunk=json.loads(cached.read_bytes())
            if chunk.get('status')=='transcribed' and chunk.get('sourceEntry'):
                clips.setdefault(chunk['sourceEntry'],[]).extend(chunk.get('segments',[]))
        except (OSError,ValueError):
            continue
    for row in videos:
        if latest and row[1]<=latest[0]:break
        segments=sorted(clips.get(row[0],[]),key=lambda x:x.get('start',0))
        result=read_text(' '.join(s.get('text','') for s in segments))
        if result:return dict(result,source='video',sourceId=row[0])
    return latest[1] if latest else None


def read(db,pid,owner_sources=None):
    import workshop
    version,settings=workshop.config(db,'planning-bed/'+pid,{})
    return version,settings or recorded(db,pid,owner_sources)


def save(db,pid,data):
    import workshop
    if set(data)-{'version','volume','nozzle','materials','clearance','reset'}:
        raise ValueError('A planning profile accepts build dimensions, nozzle, bed spacing and filaments.')
    version=data.get('version')
    if data.get('reset') is True:
        workshop.save(db,'planning-bed/'+pid,version,{})
        return
    volume=data.get('volume')
    mats=data.get('materials')
    if not isinstance(volume,list) or len(volume)!=3:
        raise ValueError('Enter the printable width, depth and height in mm.')
    volume=[workshop.scalar(x,10,2500,'build volume') if x is not None else None for x in volume]
    nozzle=data.get('nozzle')
    if nozzle is not None:nozzle=workshop.scalar(nozzle,.1,2.4,'nozzle diameter')
    gap=workshop.scalar(data.get('clearance'),1,min([n/3 for n in volume[:2] if n] or [100]),'bed clearance')
    if not isinstance(mats,list) or any(m not in beds.MATERIALS for m in mats):
        raise ValueError('Choose supported filaments for the planning bed.')
    if not any(volume) and not nozzle and not mats:
        raise ValueError('Enter at least one printer specification.')
    workshop.save(db,'planning-bed/'+pid,version,dict(volume=volume,nozzle=nozzle,materials=list(dict.fromkeys(mats)),clearance=gap,source='dashboard'))


def save_researched(db,pid,spec):
    """A planning bed from the maker's published data for the printer the owner named (no workshop printer and no bed in the brief).
    It never replaces a profile the owner saved or stated."""
    import workshop
    version,settings=workshop.config(db,'planning-bed/'+pid,{})
    if settings and settings.get('source')!='maker data':return
    if recorded(db,pid):return
    url=str(spec.get('source') or '')
    if not re.match(r'^https://',url):raise ValueError('Cite the printer maker\'s page (https) for its build volume.')
    volume=spec.get('volumeMm')
    if not isinstance(volume,list) or len(volume)!=3:raise ValueError('Give the printer\'s build volume as [x,y,z] mm.')
    volume=[workshop.scalar(x,10,2500,'build volume') for x in volume]
    nozzle=spec.get('nozzleMm')
    if nozzle is not None:nozzle=workshop.scalar(nozzle,.1,2.4,'nozzle diameter')
    mats=[str(m).upper() for m in spec.get('materials') or []]
    if any(m not in beds.MATERIALS for m in mats):raise ValueError('Choose supported filaments for the planning bed.')
    name=str(spec.get('name') or 'Owner printer')[:80]
    workshop.save(db,'planning-bed/'+pid,version,dict(volume=volume,nozzle=nozzle,materials=list(dict.fromkeys(mats)),clearance=3.0,
                                                       source='maker data',name=name,url=url[:300]))


def capability(profile, items=None):
    if not all(profile['volume']):
        return None
    materials=profile['materials']
    if not materials and items:
        # A known build envelope permits a geometric layout even when printer or spool
        # compatibility is unknown. A named, incompatible capability still rejects the part.
        materials=sorted({item['material'] for item in items.values() if item['fdm'] and item['material']})
    if not materials:return None
    return dict(name=profile.get('name') or 'Project planning bed',volume=profile['volume'],nozzle=profile['nozzle'],
                clearance=profile['clearance'],origin='corner',profiles=dict.fromkeys(materials,''))
