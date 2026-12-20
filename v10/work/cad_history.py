"""Project-level CAD revisions. Geometry and assembly evidence have separate dependencies."""
import copy
from decimal import Decimal
import gzip
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import tempfile
import sys
import time
import zlib

import projects as P
import project_positions as positions
import joint_model
import feature_schema as schema

SCHEMA="""
CREATE TABLE IF NOT EXISTS cad_source(project TEXT PRIMARY KEY, signature TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cad_asset(hash TEXT PRIMARY KEY, payload BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS cad_revision(id INTEGER PRIMARY KEY, project TEXT NOT NULL REFERENCES project(id),
 parent INTEGER, actor TEXT NOT NULL, message TEXT NOT NULL, created REAL NOT NULL, snapshot BLOB NOT NULL, changed TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS cad_undo_move(
 revision INTEGER PRIMARY KEY REFERENCES cad_revision(id), cursor INTEGER NOT NULL,
 redo INTEGER REFERENCES cad_revision(id));
CREATE TABLE IF NOT EXISTS cad_surface_check(
 revision INTEGER NOT NULL REFERENCES cad_revision(id), first_part TEXT NOT NULL, second_part TEXT NOT NULL,
 pose TEXT NOT NULL, signature TEXT NOT NULL, result TEXT NOT NULL,
 PRIMARY KEY(revision,first_part,second_part,pose));
CREATE TABLE IF NOT EXISTS cad_service_check(
 revision INTEGER NOT NULL REFERENCES cad_revision(id), name TEXT NOT NULL, signature TEXT NOT NULL, result TEXT NOT NULL,
 PRIMARY KEY(revision,name));
CREATE INDEX IF NOT EXISTS cad_project_history ON cad_revision(project,id);
"""
CUT_TOPOLOGY_VERSION = 1
IDENTITY=[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]]
ID=re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.@-]{0,95}$')
FIELDS=schema.FIELDS
BASE=schema.BASE_ONLY


def encode(obj):
    return json.dumps(obj,sort_keys=True,separators=(',',':'),allow_nan=False).encode()


def store_asset(db,obj):
    data=encode(obj);key=hashlib.sha256(data).hexdigest()
    db.execute('INSERT OR IGNORE INTO cad_asset VALUES(?,?)',(key,zlib.compress(data,3)))
    return key


def rev(db,pid,wanted=None):
    # Zero identifies the initial, empty workspace, even after its first CAD save.
    if pid != P.BOARD and wanted in (0, '0'):
        row = None
    elif wanted is None: row=db.execute('SELECT * FROM cad_revision WHERE project=? ORDER BY id DESC LIMIT 1',(pid,)).fetchone()
    else:
        row=db.execute('SELECT * FROM cad_revision WHERE project=? AND id=?',(pid,wanted)).fetchone()
        if row is None: raise LookupError('Revision not found in this project.')
    if not row:
        return 0,{'parts':{},'release':''}
    rid=row['id'];doc=json.loads(zlib.decompress(row['snapshot']))
    # Old native snapshots marked even isolated parts as needing assembly review.
    if pid != P.BOARD and any(part.get('fit')=='Recheck assembly' for part in doc['parts'].values()):
        related=assembly_neighbors(doc['parts'])
        if not (review_folder(pid,rid)/'assembly_steps.json').is_file():
            for key,part in doc['parts'].items():
                if part.get('fit')=='Recheck assembly' and not related[key]:
                    part.pop('fit')
    return rid,doc


def published_revision(db, pid, design, signature=None):
    rows = db.execute("SELECT id, snapshot FROM cad_revision WHERE project=? AND actor='CAD exporter' ORDER BY id DESC", (pid,))
    for row in rows:
        doc = json.loads(zlib.decompress(row['snapshot']))
        if doc.get('release') == design and (not signature or doc.get('signature') == signature):
            return row['id']
    raise LookupError('The CAD revision for this published model is unavailable.')


def revisions(db,pid):
    return [dict(row,changed=json.loads(row['changed'])) for row in db.execute('SELECT id,parent,actor,message,created,changed FROM cad_revision WHERE project=? ORDER BY id DESC',(pid,))]


def append(db,pid,expected,doc,actor,message,changed,assets=None):
    message=P.clean(message,180,'a change description');actor=P.clean(actor,80,'an author')
    if not db.in_transaction: db.execute('BEGIN IMMEDIATE')
    head=db.execute('SELECT max(id) FROM cad_revision WHERE project=?',(pid,)).fetchone()[0] or 0
    if type(expected) is not int or expected!=head: raise P.Conflict('Another change was saved. Reload the current revision before editing.')
    for id_,geo in (assets or {}).items():
        geometry = dict(geo)
        metrics = geometry.pop('fabricationMetrics', {})
        component = doc['parts'][id_]
        if 'loadAnchorIssues' in geometry:component['loadAnchorIssues']=geometry.pop('loadAnchorIssues')
        else:component.pop('loadAnchorIssues',None)
        if metrics:
            component['fabricationMetrics'] = metrics
        else:
            component.pop('fabricationMetrics', None)
        component['mesh'] = store_asset(db,geometry)
    row=db.execute('INSERT INTO cad_revision(project,parent,actor,message,created,snapshot,changed) VALUES(?,?,?,?,?,?,?)',
                   (pid,head or None,actor,message,time.time(),zlib.compress(encode(doc),3),json.dumps(sorted(changed))))
    return row.lastrowid


def validate_tool(t):
    if not isinstance(t,dict) or not {'face','axis','diameter','length'}<=set(t):raise ValueError('Specify the driver face, axis, diameter and length.')
    for attr in ('face','axis'):
        if not isinstance(t[attr],list) or len(t[attr])!=3:raise ValueError('Specify three local tool coordinates.')
        for v in t[attr]:scalar(v)
    if abs(sum(v*v for v in t['axis'])-1)>.0001:raise ValueError('The tool axis must have unit length.')
    if any(not 0<scalar(t[attr])<=10000 for attr in ('diameter','length')):raise ValueError('Specify positive tool dimensions.')
    if 'hexMm' in t and not 0<scalar(t['hexMm'])<=t['diameter']:raise ValueError('Specify a positive hex size within the shaft diameter.')
    if 'socketEngagement' in t:
        if not 0<scalar(t['socketEngagement'])<=1000 or not t.get('hexMm'):
            raise ValueError('Specify the external hex width and the axial engagement of the socket.')
    if 'handleDiameter' in t and not t['diameter']<=scalar(t['handleDiameter'])<=10000:raise ValueError('The drive must clear its shaft.')


def identifier(value):
    if not isinstance(value,str) or not ID.fullmatch(value): raise ValueError('Use a stable component or feature ID.')
    return value


def scalar(v):
    if type(v) not in (int,float) or not math.isfinite(v) or abs(v)>1000000: raise ValueError('Expected a finite dimension.')
    return v


def parameter_refs(value):
    """Yield references held by scalar arguments, profile points and short sums."""
    if isinstance(value,list):
        for item in value:yield from parameter_refs(item)
    elif isinstance(value,dict):
        if 'part' in value:yield value
        elif 'sum' in value:yield from parameter_refs(value['sum'])


def feature_refs(component):
    for feature in component.get('features',[])[:component.get('tip',0)]:
        for value in schema.reference_values(feature):yield from parameter_refs(value)


def dependencies(c):
    refs={v['part'] for v in feature_refs(c)}
    if c.get('instanceOf'):refs.add(c['instanceOf'])
    pose=c.get('placement',{})
    if pose.get('parent'):refs.add(pose['parent'])
    refs.update(v['part'] for v in parameter_refs(pose.get('origin',[])))
    return refs


def check_dimension(value, local=None, *, allow_sum=True):
    if not isinstance(value,dict):return scalar(value)
    if 'sum' in value:
        terms=value['sum']
        if not allow_sum or set(value)!={'sum'} or not isinstance(terms,list) or not 2<=len(terms)<=8:
            raise ValueError('A dimension sum needs 2 to 8 signed terms.')
        for term in terms:check_dimension(term,local,allow_sum=False)
        return
    if 'dim' in value:
        if set(value)-{'dim','scale','offset'} or identifier(value['dim']) not in (local or {}):
            raise ValueError('Unknown local sketch dimension.')
    else:
        if not {'part','feature','parameter'}<=value.keys() or set(value)-{'part','feature','parameter','scale','offset'}:
            raise ValueError('Invalid parameter reference.')
        for k in ('part','feature','parameter'):identifier(value[k])
    scalar(value.get('scale',1));scalar(value.get('offset',0))


def assembly_neighbors(parts):
    """Physical relations are bidirectional. A shared dimension alone is not a joint."""
    neighbors={key:set() for key in parts}
    for key,part in parts.items():
        targets={part.get('placement',{}).get('parent')}
        for mate in part.get('mates',[]):
            targets.update((mate.get('part'),mate.get('retainedBy'),mate.get('counterhold',{}).get('part')))
        for move in part.get('moves',[]):
            targets.update(move.get('targets',[]))
        for target in targets:
            if target in parts and target!=key:
                neighbors[key].add(target)
                neighbors[target].add(key)
    return neighbors


def impact(parts,seeds):
    affected=set(seeds)
    while True:
        extra={k for k,c in parts.items() if k not in affected and dependencies(c)&affected}
        if not extra:return affected
        affected.update(extra)


def resolve(parts,keys,*,transform_sum=math.fsum,source_frames=False):
    done={};visiting=set()
    def component(key):
        if key in done:return done[key]
        if key in visiting:raise ValueError('A component dependency forms a cycle at '+key)
        if key not in parts:raise ValueError('Missing component '+key)
        visiting.add(key);raw=parts[key];values={}
        def number(v,local=None):
            if not isinstance(v,dict):return scalar(v)
            if 'sum' in v:return scalar(math.fsum(number(x,local) for x in v['sum']))
            if 'dim' in v:
                if v['dim'] not in (local or {}):raise ValueError('Missing sketch dimension '+v['dim'])
                value=local[v['dim']]
            else:
                owner=v['part']; fid=v['feature'];field=v['parameter']
                available=values if owner==key else component(owner)['values']
                if (fid,field) not in available:raise ValueError('Missing or rolled-back parameter '+owner+'/'+fid+'/'+field)
                value=available[fid,field]
            return scalar(value*scalar(v.get('scale',1))+scalar(v.get('offset',0)))
        features=[];index={}
        for f in raw['features'][:raw['tip']]:
            args={};local=f.get('dimensions',{})
            values.update({(f['id'],field):value for field,value in local.items()})
            for name,v in f['args'].items():
                if name in ('face','top'):args[name]=v
                elif name=='rings':args[name]=[[[number(x,local) for x in point] for point in ring] for ring in v]
                else:
                    args[name]=number(v,local);values[f['id'],name]=args[name]
            limits=diameter_limits(f,args.get('diameter'))
            resolved=dict(type=f['type'],args=args)
            if limits and limits['operation']!='inspect':
                resolved['cutDiameterMm']=limits.get('pilotDiameterMm')
            # Placement and reference keys exist only on 3D features; older features resolve exactly as before.
            if schema.NEW_KEYS&f.keys():resolved.update(schema.resolve_keys(f,lambda v,local=local:number(v,local),index))
            index[f['id']]=len(features)
            features.append(resolved)
        pose=raw.get('placement',{})
        frame=copy.deepcopy(raw.get('frame',IDENTITY))
        if pose:
            origin=[number(v) for v in pose['origin']]
            if 'rotation' in pose:
                x,y,z=[math.radians(scalar(v)) for v in pose['rotation']]
                cx,cy,cz=math.cos(x),math.cos(y),math.cos(z)
                sx,sy,sz=math.sin(x),math.sin(y),math.sin(z)
                rotation=[[cz*cy,cz*sy*sx-sz*cx,cz*sy*cx+sz*sx],
                          [sz*cy,sz*sy*sx+cz*cx,sz*sy*cx-cz*sx],[-sy,cy*sx,cy*cx]]
                basis=[[transform_sum(rotation[i][k]*frame[k][j] for k in range(3)) for j in range(3)] for i in range(3)]
                for i,row in enumerate(basis):frame[i][:3]=row
            for i,v in enumerate(origin):frame[i][3]=v
            if pose.get('parent'):
                parent=component(pose['parent'])['frame']
                frame=[[transform_sum(parent[i][k]*frame[k][j] for k in range(4)) for j in range(4)] for i in range(4)]
        for resolved in features:
            tool=resolved.get('tool')
            if tool and 'part' in tool:
                # A component tool body acts in its assembly position, expressed in this component's frame.
                other=component(tool['part'])
                tool.update(features=other['features'],tip=other['tip'],frame=relative(frame,other['frame'],transform_sum))
        done[key]=dict(features=features,tip=len(features),frame=frame,values=values)
        if source_frames:
            signature=dict(basis=raw.get('frame',IDENTITY))
            if pose:signature.update(origin=origin,rotation=pose.get('rotation',[0,0,0]))
            parent=pose.get('parent')
            done[key]['sourceFrames']=(done[parent]['sourceFrames'] if parent else [])+[signature]
        visiting.remove(key);return done[key]
    for key in keys:component(key)
    return {k:{f:v for f,v in done[k].items() if f!='values'} for k in keys}


def relative(this,other,transform_sum=math.fsum):
    """other's 4x4 frame expressed in this frame: inverse(this) . other."""
    m=[row[:3] for row in this[:3]];t=[row[3] for row in this[:3]]
    cof=[[m[(i+1)%3][(j+1)%3]*m[(i+2)%3][(j+2)%3]-m[(i+1)%3][(j+2)%3]*m[(i+2)%3][(j+1)%3] for i in range(3)] for j in range(3)]
    det=transform_sum(m[0][k]*cof[k][0] for k in range(3))
    if abs(det)<1e-12:raise ValueError('A component frame cannot be inverted.')
    inv=[[cof[i][j]/det for j in range(3)] for i in range(3)]
    shift=[-transform_sum(inv[i][k]*t[k] for k in range(3)) for i in range(3)]
    back=[inv[i]+[shift[i]] for i in range(3)]+[[0,0,0,1]]
    return [[transform_sum(back[i][k]*other[k][j] for k in range(4)) for j in range(4)] for i in range(4)]


def laser_cuts(features, authored):
    """Through-cut operations defined by this prismatic blank, before face finishing."""
    if not features or features[0]['type'] not in ('block','cylinder','profile'):
        return None
    if any(f.get('label','').startswith('tap') or 'thread' in f for f in authored):
        return None
    if any(schema.is_new(f) for f in features):
        return None   # a feature on another face or axis is not a cut through the sheet
    holes=[f for f in features[1:] if f['type']=='hole']
    if any('cutDiameterMm' in h and h['cutDiameterMm'] is None for h in holes):
        return None
    for feature in features[1:]:
        if feature['type']=='hole':
            continue
        if feature['type'] not in ('countersink','counterbore'):
            return None
        a=feature['args']
        if a['depth']>=features[0]['args']['height'] or not any(
                abs(h['args']['x']-a['x'])<1e-6 and abs(h['args']['y']-a['y'])<1e-6 for h in holes):
            return None
    return holes


def diameter_limits(feature, diameter):
    """Finished bore limits follow the feature's driven nominal diameter, in mm."""
    spec=feature.get('diameterTolerance')
    if spec is None:return None
    if feature['type']!='hole' or not isinstance(spec,dict) or not {'lower','upper','operation'}<=set(spec) or set(spec)-{'lower','upper','operation','pilotDiameter'}:
        raise ValueError('Specify a through hole, two signed diameter deviations in mm and a finishing operation.')
    lower,upper=scalar(spec['lower']),scalar(spec['upper'])
    if lower>=upper or spec['operation'] not in ('drill','ream','bore','grind','inspect'):
        raise ValueError('Choose ordered diameter limits and a supported finishing operation.')
    pilot=None
    if 'pilotDiameter' in spec:
        pilot=scalar(spec['pilotDiameter'])
        if pilot<=0 or spec['operation']=='inspect':
            raise ValueError('Specify a positive pre-cut diameter for a subsequent machining operation.')
    if diameter is None:return None
    nominal=Decimal(str(diameter))
    minimum=float(nominal+Decimal(str(lower)))
    maximum=float(nominal+Decimal(str(upper)))
    if minimum<=0 or minimum>=maximum:
        raise ValueError('The finished hole needs two distinct positive diameter limits.')
    result=dict(feature=feature['id'],operation=spec['operation'],minimumMm=minimum,maximumMm=maximum)
    if pilot is not None:
        if pilot>=minimum or pilot>=diameter:raise ValueError('The pre-cut diameter must leave material for the finished bore.')
        result['pilotDiameterMm']=pilot
    return result


def check_features(c):
    features=c['features'];tip=c['tip']
    if not isinstance(features,list) or not 0<len(features)<=512 or type(tip) is not int or not 0<=tip<=len(features):
        raise ValueError('Choose a valid feature or rollback position.')
    ids={}
    for i,f in enumerate(features):
        if isinstance(f,dict) and 'args' not in f and f.get('type') in ('mirror','combine','sweep','script'):
            f['args']={}   # kinds that may need no dimensions; the saved feature keeps an empty args object
        key=identifier(f['id']);kind=f['type'];args=f['args']
        # (9 Dec) say which rule the feature breaks, so the agent fixes it in one edit
        if key in ids:raise ValueError(f'Feature ID {key} is used twice in this component.')
        if kind not in FIELDS:raise ValueError(f'Feature {key}: unknown type {kind!r}; use one of '+', '.join(sorted(FIELDS))+'.')
        if (i==0 and kind not in schema.STARTS) or (i>0 and kind in BASE):
            raise ValueError(f'Feature {key}: the first feature must create the solid ('+', '.join(sorted(schema.STARTS))+') and no later feature may be '
                             +', '.join(sorted(BASE))+(f'; {kind} only starts a component.' if kind in BASE else f'; {kind} cannot start a component.'))
        if kind=='script':
            schema.check_script_args(args,check_dimension)
        else:
            required,optional=schema.arg_rules(f)
            given=set(args) if isinstance(args,dict) else set()
            if not isinstance(args,dict) or not required<=given<=required|optional:
                raise ValueError(f'Feature {key} ({kind}) takes '+('exactly these args: ' if not optional else 'these args: ')+', '.join(sorted(required))
                                 +(' (optional: '+', '.join(sorted(optional))+')' if optional else '')
                                 +('; missing: '+', '.join(sorted(required-given)) if required-given else '')
                                 +('; not allowed: '+', '.join(sorted(given-required-optional)) if given-required-optional else '')+'.')
        diameter_limits(f,None)
        local=f.get('dimensions',{})
        if not isinstance(local,dict) or len(local)>64:raise ValueError('Supply up to 64 named sketch dimensions.')
        if local and kind not in schema.RINGS:raise ValueError('Named sketch dimensions belong on a feature with rings (profile, pad, pocket, revolve, sweep).')
        if local.keys()&args.keys():raise ValueError('Sketch dimension names must be distinct from feature arguments: '+', '.join(sorted(local.keys()&args.keys())))
        for field,value in local.items():identifier(field);scalar(value)
        for field,v in args.items():
            if kind=='script':continue
            if field=='face':
                if v not in ('top','bottom','left','right','front','back'):raise ValueError('Choose a named face.')
            elif field=='top':
                if type(v) is not bool:raise ValueError('Choose a side of the solid.')
            elif field=='rings':
                if not isinstance(v,list) or not v or sum(map(len,v))>100000: raise ValueError('Invalid profile.')
                for ring in v:
                    if len(ring)<3:raise ValueError('A profile ring needs three points.')
                    for pt in ring:
                        if len(pt)!=2:raise ValueError('Invalid profile point.')
                        for n in pt:check_dimension(n,local)
            else:check_dimension(v,local)
        schema.check_keys(f,i==0,ids,lambda v,local=local:check_dimension(v,local))
        ids[key]=kind
    place=c.get('placement',{})
    if place and (not isinstance(place,dict) or len(place.get('origin',[]))!=3 or set(place)-{'origin','parent','rotation'}):
        raise ValueError('Placement needs an origin in mm.')
    for coordinate in place.get('origin',[]):check_dimension(coordinate)
    if 'rotation' in place:
        if not isinstance(place['rotation'],list) or len(place['rotation'])!=3:raise ValueError('Enter three rotation angles in degrees.')
        for v in place['rotation']:scalar(v)


def cad_python():
    """the CAD Python (local settings: BOARD_CAD_PYTHON, else ~/.venvs/boardcad/bin/python, else python3.12, else this Python)"""
    import local_settings
    interpreter=local_settings.cad_python()
    if not Path(interpreter).is_file():interpreter=sys.executable
    return interpreter


def kernel(job, *, surface_clearance=False, cut_topology=False, project=None, revision=None):
    """The CAD worker's answer (feature_cad.py). project and revision name the work in its kernel failure log (kernel_log.py)."""
    import kernel_log
    args=[cad_python(),str(Path(__file__).with_name('feature_cad.py'))]
    if surface_clearance:args.append('--surface-clearance')
    if cut_topology:args.append('--cut-topology')
    proc=subprocess.run(args,input=encode(job),env=kernel_log.child_env(project=project,revision=revision),
                        stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=240)
    if proc.returncode:
        raise ValueError('CAD rebuild stopped. '+proc.stderr.decode(errors='replace').strip().split('\n')[-1][:350])
    return json.loads(proc.stdout)


PURCHASE_REQUIRED={'manufacturer','mpn','catalog'}
PURCHASE_FIELDS=PURCHASE_REQUIRED | {'drawing','cad','geometry','verified'}
GEOMETRY_BASES=('supplier CAD','manufacturer drawing','measured sample','envelope')


def validate_order_source(source, before):
    """Only explicitly supplied public product or service links can enter the shopping BOM."""
    from urllib.parse import urlsplit
    from public_document import public_addresses
    if not isinstance(source, dict) or not {'kind','label','url'}<=set(source) or set(source)-{'kind','label','url','linearStock','sheetStock'}:
        raise ValueError('manufacturing.orderSource needs kind, label and a public HTTPS product URL.')
    if 'linearStock' in source:
        import cut_stock
        if source['kind']!='material':raise ValueError('Linear stock needs an order source of kind material.')
        cut_stock.validate(source['linearStock'])
    if 'sheetStock' in source:
        import cut_stock
        if source['kind']!='material':raise ValueError('Sheet stock needs an order source of kind material.')
        if 'linearStock' in source:raise ValueError('A part is cut from a bar (linearStock) or a sheet (sheetStock), not both.')
        cut_stock.validate_sheet(source['sheetStock'])
    if source['kind'] not in ('part','material','fabrication'):
        raise ValueError('Choose part, material or fabrication as the order source kind.')
    label=P.clean(source['label'],100,'a public shop label')
    url=P.clean(source['url'],1600,'a public shop URL')
    if (url!=source['url'] or label!=source['label'] or any(c.isspace() or ord(c)<32 or ord(c)==127 for c in url)
            or any(ord(c)<32 or ord(c)==127 for c in label) or chr(92) in url):
        raise ValueError('Use a shop label and HTTPS URL without control characters or surrounding spaces.')
    target=urlsplit(url)
    if (target.scheme!='https' or not target.hostname or target.port not in (443,None)
            or target.username is not None or target.password is not None):
        raise ValueError('Choose a public HTTPS shop URL on the standard port, without sign-in details.')
    host=target.hostname.rstrip('.').encode('idna').decode('ascii').lower()
    if (not re.fullmatch(r'(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+(?:[a-z]{2,63}|xn--[a-z0-9-]+)',host)
            or host.rsplit('.',1)[-1] in ('localhost','local','lan','internal','test','invalid','example','onion')):
        raise ValueError('Use a public shop domain for the purchase link.')
    if not before or before.get('url')!=url:
        try:public_addresses(host)
        except OSError as exc:raise ValueError('The public shop domain could not be resolved. Check the URL.') from exc


def validate_manufacturing(m, before=None):
    if not isinstance(m,dict) or set(m)-{'material','process','tolerance','finish','color','notes','provenance','hold','owner','purchase','supplier','print','orderSource'}:
        raise ValueError('Unknown drawing specification.')
    for name,value in m.items():
        if name=='color':
            if not isinstance(value,str) or not re.fullmatch(r'#[0-9A-Fa-f]{6}',value):raise ValueError('Specify the physical color as #RRGGBB.')
        elif name in ('notes','provenance'):
            if not isinstance(value,list) or len(value)>50:raise ValueError('Choose up to 50 entries for '+name+'.')
            for note in value:P.clean(note,500,'a '+('drawing note' if name=='notes' else 'project source reference'))
        elif name=='print':
            from fdm_recipe import PRESETS, validated
            if not isinstance(value,dict) or not {'face','preset','reason'}<=set(value) or set(value)-{'face','preset','reason','overrides'}:
                raise ValueError('manufacturing.print needs face, preset and reason, with optional Cura overrides.')
            if 'overrides' in value:validated(value['overrides'])
            if value['face'] not in ('-Z','+Z','-Y','+Y','-X','+X') or value['preset'] not in PRESETS:
                raise ValueError('Select a component-local print face (+/-X/Y/Z) and Standard, Fine detail or Functional.')
            P.clean(value['reason'],320,'a short reason for the print orientation and preset')
        elif name=='orderSource':
            validate_order_source(value,(before or {}).get(name))
        elif name=='purchase':
            from urllib.parse import urlsplit
            if not isinstance(value,dict):raise ValueError('manufacturing.purchase must be an object with manufacturer, mpn and catalog.')
            missing=PURCHASE_REQUIRED-value.keys()
            extra=value.keys()-PURCHASE_FIELDS
            if missing or extra:
                problems=[]
                if missing:problems.append('missing '+', '.join(sorted(missing)))
                if extra:problems.append('unsupported '+', '.join(sorted(extra)))
                raise ValueError('manufacturing.purchase: '+'; '.join(problems)+'. Required: manufacturer, mpn, catalog (HTTPS). Optional: drawing, cad, geometry, verified. Record project sources in manufacturing.provenance.')
            for key in ('manufacturer','mpn'):P.clean(value[key],160,key)
            for key in ('catalog','drawing','cad'):
                if key in value:
                    url=P.clean(value[key],1600,key)
                    loc=urlsplit(url)
                    if loc.scheme!='https' or not loc.hostname or loc.username or loc.password:
                        raise ValueError('manufacturing.purchase.'+key+' must be a public HTTPS URL.')
            if 'geometry' in value and value['geometry'] not in GEOMETRY_BASES:
                raise ValueError('manufacturing.purchase.geometry must be one of: '+', '.join(GEOMETRY_BASES)+'.')
            if 'verified' in value:
                from datetime import date
                try:date.fromisoformat(value['verified'])
                except (TypeError, ValueError):raise ValueError('manufacturing.purchase.verified must be an ISO date (YYYY-MM-DD).') from None
        elif name=='supplier':
            import manufacturers
            if value not in {r['id'] for r in manufacturers.directory()}:raise ValueError('Choose a registered manufacturer.')
        elif not isinstance(value,str) or len(value)>500:raise ValueError('Invalid drawing specification.')


def sync_occurrence(part,source):
    # Snapshot identical material and features under each occurrence so older
    # drawings, pre-programmed workbenches and pinned revisions stay reproducible.
    key,master=part['id'],source['id']
    part['features']=copy.deepcopy(source['features'])
    for feature in part['features']:
        for value in schema.reference_values(feature):
            for ref in parameter_refs(value):
                if ref['part']==master and 'feature' in ref:ref['part']=key
    part['tip']=source['tip']
    if 'manufacturing' in source:part['manufacturing']=copy.deepcopy(source['manufacturing'])
    else:part.pop('manufacturing',None)
    if 'role' in source:part['role']=source['role']          # (an occurrence is what its master is: made, bought or a reference)
    else:part.pop('role',None)


def sync_family(parts,key):
    copies=[k for k,p in parts.items() if p.get('instanceOf')==key]
    for k in copies:sync_occurrence(parts[k],parts[key])
    return [key,*copies]


def _undo_cursor(db, pid, revision):
    if not revision:return 0,None
    row=db.execute("""SELECT coalesce(m.cursor,r.id),m.redo FROM cad_revision r
        LEFT JOIN cad_undo_move m ON m.revision=r.id WHERE r.id=? AND r.project=?""",(revision,pid)).fetchone()
    if not row:raise LookupError('Revision not found in this project.')
    return row[0],row[1]


def navigation(db, pid, head):
    """The logical branch is independent of the immutable timeline of saved changes."""
    cursor,forward=_undo_cursor(db,pid,head)
    undo=redo=None
    if cursor:
        row=db.execute('SELECT parent,message,actor FROM cad_revision WHERE project=? AND id=?',(pid,cursor)).fetchone()
        if pid!=P.BOARD or row['actor']!='CAD exporter':
            undo=dict(revision=cursor,label=row['message'],target=_undo_cursor(db,pid,row['parent'])[0])
    if forward:
        target,_=_undo_cursor(db,pid,forward)
        row=db.execute('SELECT message FROM cad_revision WHERE project=? AND id=?',(pid,target)).fetchone()
        redo=dict(revision=target,label=row['message'],target=target)
    return dict(undo=undo,redo=redo)


def move_history(db,pid,base,direction,actor):
    if direction not in ('undo','redo'):raise ValueError('Choose undo or redo.')
    if not db.in_transaction:db.execute('BEGIN IMMEDIATE')
    head,doc=rev(db,pid)
    if type(base) is not int or base!=head:raise P.Conflict('Another change was saved. Review the latest revision and try again.')
    action=navigation(db,pid,head)[direction]
    if not action:raise ValueError('No CAD change to '+direction+'.')
    target=action['target']
    _,saved=rev(db,pid,target)
    if pid==P.BOARD:
        current=db.execute('SELECT signature FROM cad_source WHERE project=?',(pid,)).fetchone()
        if current and saved.get('signature')!=current[0]:saved['working']=True
    before,after=doc['parts'],saved['parts']
    changed=[key for key in before.keys()|after.keys() if before.get(key)!=after.get(key)]
    revision=append(db,pid,head,saved,actor,direction.title()+' · '+action['label'],changed)
    if direction=='undo':
        forward=head
    else:
        _,previous=_undo_cursor(db,pid,head)
        _,forward=_undo_cursor(db,pid,previous)
    db.execute('INSERT INTO cad_undo_move(revision,cursor,redo) VALUES(?,?,?)',(revision,target,forward))
    return revision


def remove_components(db,pid,head,doc,payload,actor):
    if set(payload)-{'base','message','removeComponents'}:raise ValueError('Save a component removal as its own revision.')
    selected=payload['removeComponents'];parts=doc['parts']
    if not isinstance(selected,list) or not selected or any(not isinstance(k,str) or k not in parts for k in selected) or len(set(selected))!=len(selected):
        raise ValueError('Choose distinct existing occurrence IDs to remove.')
    remove=set(selected);blockers=[]
    for key,p in parts.items():
        if key in remove:continue
        refs=dependencies(p)
        for f in p.get('features',[]):
            for value in schema.reference_values(f):refs.update(v['part'] for v in parameter_refs(value))
        for mate in p.get('mates',[]):refs.update([mate.get('part'),mate.get('retainedBy'),mate.get('counterhold',{}).get('part')])
        refs.update(load['contact']['part'] for load in p.get('loads',[]) if 'contact' in load)
        for move in p.get('moves',[]):refs.update(move.get('targets',[]))
        required=sorted(remove&refs)
        if required:blockers.append(key+' → '+', '.join(required))
    for axis in joint_model.axes(doc):
        roots=sorted(remove.intersection(axis['roots']))
        if roots:blockers.append('Operating adjustment '+axis['label']+' → '+', '.join(roots))
    for joint in doc.get('joints',[]):          # (a saved joint also names the component it hangs from)
        if joint.get('parent') in remove:blockers.append('Operating adjustment '+joint['name']+' → '+joint['parent'])
    if blockers:raise ValueError('Update these references first, or include their dependent occurrences: '+'; '.join(blockers))
    for key in selected:del parts[key]
    doc['working']=True
    return append(db,pid,head,doc,actor,payload['message'],remove)


def save_joints(db,pid,head,doc,payload,actor):
    """(18 Dec) the moving joints and their named positions, as their own revision (joint_model.py). The earlier station axes
    ('adjustments') are still taken, checked as before, and saved as the same joints. A save stores doc['joints'] and, beside them,
    their station records as doc['adjustments'], the field a server still running the earlier code reads until its restart (the same
    poses and signatures). Every reader of this code takes the joints whenever the field exists (joint_model.axes), so an empty list
    retires them all."""
    old='adjustments' in payload
    if old and 'joints' in payload:raise ValueError('Save joints, or the earlier adjustments, not both.')
    if set(payload)-{'base','message'}-({'adjustments'} if old else {'joints','positions'}):
        raise ValueError('Save operating adjustments separately from a component edit.' if old else 'Save joints and their positions separately from a component edit.')
    raw=[joint_model.from_adjustment(a,doc['parts']) for a in positions.validate(payload['adjustments'],doc['parts'])] if old else payload['joints']
    joints,named=joint_model.validate_document(raw,doc['parts'],payload.get('positions'),joint_model.positions_of(doc))
    if joints==joint_model.of(doc) and named==joint_model.positions_of(doc):
        raise ValueError('These operating adjustments are already saved.' if old else 'These joints and positions are already saved.')
    doc['joints']=joints;doc['adjustments']=[joint_model.station(r) for r in joints]
    if named:doc['positions']=named
    else:doc.pop('positions',None)
    doc['working']=True
    return append(db,pid,head,doc,actor,payload['message'],[])


def commit(db,pid,payload,actor):
    head,doc=rev(db,pid)
    if payload.get('base')!=head: raise P.Conflict('This revision has changed. Reload before saving.')
    if 'restore' in payload:
        revision = int(payload['restore'])
        if revision < 1:
            raise LookupError('Choose a saved revision to restore.')
        _,saved=rev(db,pid,revision)
        if pid==P.BOARD:
            current=db.execute('SELECT signature FROM cad_source WHERE project=?',(pid,)).fetchone()
            if current and saved.get('signature')!=current[0]:saved['working']=True
        changed=[k for k in set(doc['parts'])|set(saved['parts']) if doc['parts'].get(k)!=saved['parts'].get(k)]
        return append(db,pid,head,saved,actor,payload['message'],changed)
    if 'removeComponents' in payload:return remove_components(db,pid,head,doc,payload,actor)
    if 'joints' in payload or 'adjustments' in payload:return save_joints(db,pid,head,doc,payload,actor)
    if 'guide' in payload:
        # (10 Dec) the assembly guide the project agent authors: its order, step text, fasteners, tools, torques and hold notes
        if set(payload)-{'base','message','guide'}:
            raise ValueError('Save the assembly guide separately from a component edit.')
        import project_guide
        guide=project_guide.validate(payload['guide'],doc['parts'])
        if guide==doc.get('guide'):raise ValueError('This assembly guide is already saved.')
        if guide:doc['guide']=guide
        else:doc.pop('guide',None)
        doc['working']=True
        return append(db,pid,head,doc,actor,payload['message'],[])
    parts=doc['parts'];key=identifier(payload['component']);old=parts.get(key)
    kind=payload.get('edit',{}).get('kind')
    if old and old.get('instanceOf') and kind:
        if kind=='independent':
            old.pop('instanceOf')
            doc['working']=True
            return append(db,pid,head,doc,actor,payload['message'],[key])
        raise ValueError('This placement shares its features and manufacturing with '+old['instanceOf']+'. Edit that master, or make this copy independent first.')
    if old and kind=='reviewShopNotes':
        from shop_note_review import confirm
        old['shopNoteReview']=confirm(db,pid,head,parts,key,payload['edit'].get('checks'))
        doc['working']=True
        return append(db,pid,head,doc,actor,payload['message'],sync_family(parts,key))
    if old and kind=='role':
        # (10 Dec) made, bought or reference. A reference keeps what describes the object; its maker and source move to provenance.
        import project_rules as R
        before=copy.deepcopy(old)
        old['role']=R.normalize(payload['edit'].get('role'))
        if old['role']=='reference' and old.get('manufacturing'):
            old['manufacturing']=R.as_reference(old['manufacturing'])
            validate_manufacturing(old['manufacturing'])
        problem=R.conflict(key,old)
        if problem:raise ValueError(problem)
        if before==old:raise ValueError('The role is unchanged.')
        doc['working']=True
        return append(db,pid,head,doc,actor,payload['message'],sync_family(parts,key))
    if old and kind in ('specification','supplier'):
        import project_rules as R
        spec=payload['edit']['manufacturing']
        if kind=='supplier':
            if not isinstance(spec,dict) or not spec or set(spec)-{'supplier','notes','provenance','hold','orderSource'}:
                raise ValueError('A supplier edit can update the shop, public order source, notes, provenance and hold. Preserve the fabrication requirements when changing shops.')
            spec={**(old.get('manufacturing') or {}), **spec}
            if spec.get('orderSource') is None:spec.pop('orderSource',None)
        validate_manufacturing(spec,old.get('manufacturing'))
        if old.get('manufacturing')==spec:raise ValueError('The manufacturing specification is unchanged.')
        prior=copy.deepcopy(old)
        old['manufacturing']=copy.deepcopy(spec)
        if pid!=P.BOARD:
            old['role']=R.settle(old,prior)
            problem=R.conflict(key,old)
            if problem:raise ValueError(problem)
        members=sync_family(parts,key)
        for k in members:parts[k]['fit']='Recheck manufacturing'
        doc['working']=True
        return append(db,pid,head,doc,actor,payload['message'],members)
    if old and kind=='freeze' and old['policy']=='parametric':
        c=copy.deepcopy(old)
        resolved=resolve(parts,[key])[key]['features']
        c['drivers']=copy.deepcopy(c['features'])
        for feature,constant in zip(c['features'],resolved):
            feature['args']=constant['args']
            for name in ('plane','path','axis'):
                if name in constant:feature[name]=constant[name]
        c['policy']='dimensions fixed';parts[key]=c
        return append(db,pid,head,doc,actor,payload['message'],sync_family(parts,key))
    if old and kind=='unfreeze' and old['policy']=='dimensions fixed':
        old['policy']='parametric'
        payload=dict(payload,definition={'features':old.pop('drivers')})
        del payload['edit']
    elif old and old['policy']!='parametric':
        raise ValueError('Make the dimensions editable or change the component in its source model.')
    if 'edit' in payload:
        if not old:raise LookupError('Component not found.')
        edit=payload['edit'];features=copy.deepcopy(old['features'])
        if edit['kind']=='parameter':
            feature=next((f for f in features if f['id']==edit['feature']),None)
            if not feature:raise ValueError('Choose an editable feature parameter.')
            fields=feature.get('dimensions',{}) if edit['field'] in feature.get('dimensions',{}) else feature['args']
            if edit['field'] not in fields or edit['field']=='rings':raise ValueError('Choose an editable feature parameter.')
            fields[edit['field']]=edit['value']
            payload=dict(payload,definition={'features':features})
        elif edit['kind']=='append':
            if old['tip']!=len(features):raise ValueError('Restore the end of the feature tree before adding another feature.')
            features.append(edit['feature'])
            payload=dict(payload,definition={'features':features,'tip':len(features)})
        elif edit['kind']=='tip':
            payload=dict(payload,definition={'tip':edit['tip']})
        else:raise ValueError('Unknown feature edit.')
    inputs=payload['definition']
    allowed={'name','features','tip','placement','mates','manufacturing','loads','instanceOf','role'}
    if not isinstance(inputs,dict):raise ValueError('definition needs a component object.')
    if set(inputs)-allowed:
        raise ValueError('Unknown component fields: '+', '.join(sorted(set(inputs)-allowed))+'. Supported: '+', '.join(sorted(allowed))+'.')
    if 'loads' in inputs:
        loads=inputs['loads']
        if not isinstance(loads,list) or len(loads)>64:raise ValueError('Choose up to 64 face loads per component.')
        for load in loads:
            if not isinstance(load,dict) or set(load)-{'case','force','forceFrame','face','point','boundsPoint','contact'} or not {'case','force'}<=load.keys():
                raise ValueError('Supply a case, force and one face, point, boundsPoint or contact anchor.')
            anchors=load.keys() & {'face','point','boundsPoint','contact'}
            if len(anchors)!=1:raise ValueError('Choose one load anchor: face, point in local mm, boundsPoint in local bounding-box fractions, or a mating contact.')
            anchor=next(iter(anchors))
            load['case']=P.clean(load['case'],80,'a load case')
            force=load['force']
            if load.get('forceFrame','local') not in ('local','world') or not isinstance(force,list) or len(force)!=3 or any(type(n) not in (int,float) or not math.isfinite(n) or abs(n)>1e12 for n in force) or not any(force):
                raise ValueError('Supply a nonzero force vector in N and forceFrame local or world.')
            if anchor=='face':
                if load[anchor] not in ('+X','-X','+Y','-Y','+Z','-Z'):raise ValueError('Select a local planar face.')
            else:
                point=load[anchor]
                if anchor=='contact':
                    if not isinstance(point,dict) or set(point)!={'part','pointMm'} or not isinstance(point['part'],str) or point['part']==key or point['part'] not in parts:
                        raise ValueError('Choose an existing different bearing component and a local pointMm on the receiving face.')
                    point=point['pointMm']
                if not isinstance(point,list) or len(point)!=3:raise ValueError('Choose a point with three coordinates.')
                for x in point:
                    scalar(x)
                    if anchor=='boundsPoint' and not 0<=x<=1:raise ValueError('Bounds fractions must be between zero and one.')
    if 'manufacturing' in inputs:validate_manufacturing(inputs['manufacturing'],(old or {}).get('manufacturing'))
    c=copy.deepcopy(old or dict(id=key,policy='parametric',mates=[],moves=[],frame=IDENTITY))
    c.update(inputs)
    if 'instanceOf' in c:
        master=identifier(c['instanceOf'])
        if master not in parts or master==key:raise ValueError('Choose an existing different native component as the master.')
        master=parts[master].get('instanceOf',master)
        if master==key or not parts[master].get('features') or not parts[master].get('tip'):
            raise ValueError('The master needs an active native solid and cannot refer back to this occurrence.')
        if any(k in inputs for k in ('features','tip','manufacturing','role')):
            raise ValueError('Edit features, manufacturing and role on the shared master '+master+'.')
        if any(p.get('instanceOf')==key for p in parts.values()):
            raise ValueError('This component is already the master for other placements.')
        c['instanceOf']=master;c.setdefault('name',parts[master]['name'])
        sync_occurrence(c,parts[master])
    c['name']=P.clean(c['name'],500,'a component name');check_features(c)
    if not c.get('instanceOf') and pid!=P.BOARD:          # (the board's CAD keeps its own release rules)
        # (10 Dec) the role field is the single source of made / bought / reference; a reference is never made or bought
        import project_rules as R
        c['role']=R.settle(c,old,inputs.get('role'))
        problem=R.conflict(key,c)
        if problem:raise ValueError(problem)
    for f in c['features']:
        tool=f.get('tool')
        if isinstance(tool,dict) and 'part' in tool and (tool['part']==key or tool['part'] not in parts):
            raise ValueError(f"Feature {f['id']}: the tool component {tool['part']} must be another existing component of this project.")
    if sum(1 for m in c.get('mates',[]) if isinstance(m,dict) and m.get('primary') is True)>1:
        raise ValueError('Only one mate may be the primary installation receiver.')
    for m in c.get('mates',[]):
        if not isinstance(m,dict) or m.get('part') not in parts or m['part']==key:raise ValueError('Choose an existing mating component.')
        if 'primary' in m and type(m['primary']) is not bool:raise ValueError('Mate primary must be true or false.')
        if 'retention' in m and m['retention'] not in ('review','fixed','held','preload'):raise ValueError('Choose a supported retention method.')
        if 'retainedBy' in m and (m['retainedBy'] not in parts or m['retainedBy']==key):raise ValueError('mates[].retainedBy needs the ID of an existing different component. For a later retainer, save the carrier first with retention=held and a physical support description, add the retainer, then update the carrier mates with its ID.')
        if 'support' in m:P.clean(m['support'],240,'temporary support')
        if 'fastening' in m and m['fastening'] not in ('tighten','capture','insert','hand','bond'):
            raise ValueError('Specify tighten, capture, insert, hand or bond for the fastening operation.')
        if 'tool' in m:validate_tool(m['tool'])
        if 'counterhold' in m:
            opposite=m['counterhold']
            if not isinstance(opposite,dict) or set(opposite)!={'part','tool'} or not isinstance(opposite['part'],str) or opposite['part'] not in parts or opposite['part']==key:
                raise ValueError('Identify the installed opposing component and its counterhold tool.')
            validate_tool(opposite['tool'])
        if 'travel' in m and not 0<scalar(m['travel'])<=10000:raise ValueError('Insertion travel must be a positive distance in mm.')
        if 'interferenceMm' in m and not 0<scalar(m['interferenceMm'])<=2:
            raise ValueError('mates[].interferenceMm is the designed squeeze of a snap or press fit: more than 0 and at most 2 mm.')
        if 'axis' in m:
            axis=m['axis']
            if not isinstance(axis,list) or len(axis)!=3 or abs(sum(scalar(n)**2 for n in axis)-1)>.0001:raise ValueError('Mate axis must be a unit direction.')
    if old==c and kind!='unfreeze':raise ValueError('No feature or placement changed.')
    parts[key]=c
    family=sync_family(parts,key)
    if len(family)>1 and any(v['part'] in family[1:] for v in feature_refs(c)):
        raise ValueError('A shared feature cannot depend on a placement of itself.')
    affected=impact(parts,set(family))
    solids=resolve(parts,sorted(affected))
    before={f['id']:f for f in (old or {}).get('features',[])}
    edited={f['id'] for f in c['features'] if before.get(f['id'])!=f}
    for k in family:   # only features new or changed in this edit; saved components rebuild exactly as before
        schema.check_rings(parts[k]['features'][:parts[k]['tip']],solids[k]['features'],edited)
    for k,data in solids.items():
        if parts[k].get('loads'):data['loads']=parts[k]['loads']
    geom=kernel(solids,project=pid,revision=head)
    neighbors=assembly_neighbors(parts)
    reviewed=(review_folder(pid,head)/'assembly_steps.json').is_file()
    for k,item in parts.items():
        if (k in affected and (neighbors[k] or reviewed or pid==P.BOARD)) or neighbors[k]&affected:
            item['fit']='Recheck assembly'
        elif not neighbors[k] and not reviewed and pid!=P.BOARD and item.get('fit')=='Recheck assembly':
            item.pop('fit')
    doc['working']=True
    return append(db,pid,head,doc,actor,payload['message'],affected,geom)


def squeeze(parts, a, b):
    """(9 Dec) the designed interference (mm) of a snap or press fit declared on the mate between a and b, else 0: their seated
    overlap is the fit itself, when it is no thicker than that, and the last stroke into it is the snap or the press"""
    for x, y in ((a, b), (b, a)):
        for m in (parts.get(x) or {}).get('mates', []):
            if m.get('part') == y and m.get('interferenceMm'):
                return float(m['interferenceMm'])
    return 0.


def designed(volume, area, interference):
    """a seated overlap that is the declared squeeze: its mean depth (2 V / A of the overlap solid) within it, plus 0.05 mm"""
    return bool(interference) and area > 0 and 2 * volume / area <= interference + .05


def review_folder(pid, rid):
    return P.ROOT / 'reviews' / pid / str(rid)


def outside_assembly(db,parts,in_guide=()):
    """Identify physical parts that have no step, including imported solids and excluding rolled-back meshes. A reference object is
    never installed, so it is never outside the guide."""
    import project_rules
    result=[];checked={}
    for key,part in parts.items():
        if key in in_guide or not part.get('mesh') or project_rules.role(part)=='reference':continue
        if not part.get('tip'):
            mesh=part['mesh']
            if mesh not in checked:
                row=db.execute('SELECT payload FROM cad_asset WHERE hash=?',(mesh,)).fetchone()
                checked[mesh]=bool(row and json.loads(zlib.decompress(row[0])).get('f'))
            if not checked[mesh]:continue
        result.append(dict(id=key,name=part['name']))
    return result


def assembly_cache(pid,rid):
    """Key the illustrated guide and its BOM findings to the same revision and compiler."""
    work=Path(__file__).resolve().parent
    dependencies=[work/name for name in ('project_assembly.py','native_fastening.py','cad_history.py','feature_cad.py','feature_schema.py','project_view.py','project_guide.py','project_rules.py')]
    dependencies.extend(work.parent/'page'/name for name in
                        ('assembly_story.py','assembly_sweep.py','assembly_clearance.py','assembly_pdf.py','assembly_access.py','assembly_planner.py','viewer_mesh.py'))
    receipt=review_folder(pid,rid)/'assembly_steps.json'
    payload=receipt.read_bytes() if receipt.is_file() else b''
    electrical=b''
    dependencies.append(work.parent/'page'/'wiring_guide.py')
    solve=review_folder(pid,rid)/'wiring'/'result.json'          # (9 Dec) a wiring solve adds the wiring chapter
    wiring=solve.read_bytes() if solve.is_file() else b''
    import cad_engine          # (the guide's sweeps and clearances come from the kernel: another engine builds it again)
    stamp=hashlib.sha256(payload+electrical+wiring+b''.join(f.read_bytes() for f in dependencies)+cad_engine.stamp().encode()).hexdigest()[:16]
    return P.ROOT/'guides'/pid/str(rid)/stamp,payload


def design_review(pid, rid, doc=None):
    folder = review_folder(pid, rid)
    path = folder / 'drafter.json'
    drafter = json.loads(path.read_text()) if path.is_file() else None
    poses = ['riding', 'folded'] if (folder / 'folded.json.gz').is_file() else ['riding']
    axes=joint_model.axes(doc)
    return dict(drafter=drafter, poses=poses+[key for key in positions.stations(axes) if key not in poses], adjustments=axes)


def project_scene(db, pid, wanted, pose):
    rid, doc = rev(db, pid, wanted)
    adjusted=pose not in ('riding','folded')
    frames=positions.transforms(doc,pose) if adjusted else {}
    if adjusted and (review_folder(pid,rid)/'riding.json.gz').is_file():
        raise ValueError('The position requires the original native CAD placements.')
    path = review_folder(pid, rid) / (pose + '.json.gz')
    if path.is_file():
        return path.read_bytes()
    if pose == 'folded':
        raise LookupError('This revision has no folded view.')
    meshes = []
    assets = {}
    for key, part in doc['parts'].items():
        digest = part['mesh']
        if digest not in assets:
            row = db.execute('SELECT payload FROM cad_asset WHERE hash=?', (digest,)).fetchone()
            geometry = json.loads(zlib.decompress(row[0]))
            assets[digest] = {field: geometry[field] for field in ('v', 'f')}
        mesh=dict(id=key, **assets[digest])
        if key in frames:mesh['v']=[positions.transform(frames[key],p) for p in mesh['v']]
        meshes.append(mesh)
    return gzip.compress(encode(meshes), compresslevel=3, mtime=0)


def brief(db,pid,wanted=None):
    id_,doc=rev(db,pid,wanted)
    head=db.execute('SELECT max(id) FROM cad_revision WHERE project=?',(pid,)).fetchone()[0] or 0
    return dict(revision=id_,head=head,navigation=navigation(db,pid,head),
                release=doc.get('release'),working=bool(doc.get('working')),
                components=[dict({k:c.get(k) for k in ('id','name','policy','fit','instanceOf')},role=__import__('project_rules').role(c)) for c in doc['parts'].values()],history=revisions(db,pid))


def published_drawing(db,pid,doc,key):
    if pid!=P.BOARD:return None
    c=doc['parts'][key];sig=doc.get('signature','')
    current=db.execute('SELECT signature FROM cad_source WHERE project=?',(pid,)).fetchone()
    if not sig or c.get('manufacturing'):return None
    geometry=P.ROOT/'guides/releases'/sig/'geometry.json'
    if not geometry.is_file() or json.loads(geometry.read_text()).get(key)!=c['mesh']:return None
    name=c.get('source') or ''
    if not re.fullmatch(r'[A-Za-z0-9_-]+',name):return None
    plain=key.endswith('@plain')
    filename=name+('_PLAIN' if plain else '')+'.pdf'
    archived=geometry.parent/'drawings'/filename
    if archived.is_file():return archived
    release=doc.get('release','')
    if re.fullmatch('[0-9a-f]{16}',release):
        reviewed=Path(__file__).resolve().parents[1]/'ORDER'/'reviews'/release
        if (reviewed/'ENGINEERING_REVIEW.txt').is_file():
            matches=list(reviewed.glob('*/'+filename))
            return matches[0] if len(matches)==1 else None
    if not current or sig!=current[0]:return None
    path=Path(__file__).resolve().parents[1]/'cad'/('plain' if plain else 'pdf')/(name+('_PLAIN' if plain else '')+'.pdf')
    return path if path.is_file() else None


def detail(db,pid,key,wanted=None):
    rev_id,doc=rev(db,pid,wanted);c=doc['parts'].get(key)
    if not c:raise LookupError('Component not found in this revision.')
    driven=sorted(k for k in impact(doc['parts'],{key}) if k!=key)
    row=db.execute('SELECT payload FROM cad_asset WHERE hash=?',(c['mesh'],)).fetchone()
    published=published_drawing(db,pid,doc,key)
    return dict(revision=rev_id,component=c,publishedDrawing=bool(published),hasDrawing=bool((c.get('features') and c.get('tip')) or published),geometry=json.loads(zlib.decompress(row[0])),drives=driven)


def archive_guide(db,sig):
    root=P.ROOT/'guides/releases'/sig
    if (root/'page.html').is_file():return
    page=Path(__file__).resolve().parents[1]/'FOLDING_BOARD_V9_FINAL.html'
    if not page.is_file():return
    for row in db.execute("SELECT snapshot FROM cad_revision WHERE project=? AND actor='CAD exporter' ORDER BY id DESC",(P.BOARD,)):
        saved=json.loads(zlib.decompress(row[0]))
        if saved.get('signature')!=sig:continue
        root.mkdir(parents=True,exist_ok=True)
        # Keep the actual edition available after a new design replaces the published dashboard.
        raw=page.read_bytes()
        if ('"design":"'+saved['release']+'"').encode() not in raw:return
        for name,value in [('geometry.json',encode({k:c['mesh'] for k,c in saved['parts'].items()})),('page.html',raw)]:
            with tempfile.NamedTemporaryFile(dir=root,delete=False) as tmp:
                tmp.write(value);temp=Path(tmp.name)
            temp.replace(root/name)
        return


def import_board(db, explicit=False,expected=None):
    """Preserve a working revision when a new production design arrives."""
    import zipfile
    bundle=Path(__file__).resolve().parents[1]/'cad/cache/board-history.zip'
    if not bundle.is_file():return False
    pid=P.BOARD
    with zipfile.ZipFile(bundle) as z:
        sig=z.read('signature').decode()
        last=db.execute('SELECT signature FROM cad_source WHERE project=?',(pid,)).fetchone()
        if last and last[0]==sig and not explicit:
            archive_guide(db,sig);return False
        head,old=rev(db,pid)
        if explicit and expected!=head:raise P.Conflict('Reload the current revision before importing.')
        if old.get('working') and not explicit:return True
        doc=json.loads(z.read('project.json'));doc['signature']=sig
        if not db.in_transaction:db.execute('BEGIN IMMEDIATE')
        if (db.execute('SELECT max(id) FROM cad_revision WHERE project=?',(pid,)).fetchone()[0] or 0)!=head:
            raise P.Conflict('Another revision was saved during import. Reload.')
        for key,c in doc['parts'].items():c['mesh']=store_asset(db,json.loads(z.read('mesh/'+key)))
        changed=[k for k in set(old['parts'])|set(doc['parts']) if old['parts'].get(k)!=doc['parts'].get(k)]
        append(db,pid,head,doc,'CAD exporter','Published model '+doc['release'],changed)
        db.execute('INSERT OR REPLACE INTO cad_source VALUES(?,?)',(pid,sig))
        archive_guide(db,sig)
    return False


def publish_change(db,pid,revision):
    row=db.execute('SELECT actor,message,changed FROM cad_revision WHERE project=? AND id=?',(pid,revision)).fetchone()
    changed=json.loads(row['changed'])
    db.commit()
    try:
        P.W.add_event(row['actor'],'edit','CAD',row['message'],project=pid,cad_revision=revision,
                      parts=changed if pid==P.BOARD else [],components=changed)
    except OSError:
        pass  # The committed revision remains available in the project history.


def command():
    import argparse
    parser=argparse.ArgumentParser(description='Read project CAD, save an agent change, or restore a revision.')
    parser.add_argument('action',choices=['list','part','apply','restore','import-board'])
    parser.add_argument('project');parser.add_argument('arg',nargs='?')
    parser.add_argument('--summary',action='store_true',help='Only return the revision and component count.')
    parser.add_argument('--revision',type=int);parser.add_argument('--base',type=int)
    parser.add_argument('--actor',default='CAD agent');parser.add_argument('--message')
    args=parser.parse_args();P.initialize()
    with P.database() as db:
        P.project(db,args.project)
        if args.action=='import-board':
            if args.project!=P.BOARD:parser.error('The adapter belongs to the Folding Board.')
            import_board(db,True,args.base);return
        if args.project==P.BOARD:import_board(db)
        if args.action=='list':
            if args.summary:
                n,doc=rev(db,args.project,args.revision);result=dict(revision=n,components=len(doc['parts']),release=doc.get('release'))
            else:result=brief(db,args.project,args.revision)
        elif args.action=='part':
            result=detail(db,args.project,args.arg,args.revision);result.pop('geometry')
        else:
            change=json.loads(Path(args.arg).read_text()) if args.action=='apply' else {'restore':int(args.arg)}
            if args.base is not None:change['base']=args.base
            if args.message:change['message']=args.message
            result={'revision':commit(db,args.project,change,args.actor)}
            publish_change(db,args.project,result['revision'])
        print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':command()
