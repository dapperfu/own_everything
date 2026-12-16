"""Where a solid feature acts and what it refers to: workplanes, face and edge selectors, patterns,
tool bodies and CadQuery scripts. Pure Python: the revision store validates and resolves with it,
the CAD kernel (feature_cad.py) builds from its resolved form.

A feature is {id, type, args, ...}. args hold its editable dimensions (numbers or parameter
references); the other keys say where and how it acts. Saved features without any of the new keys
resolve to exactly the job they always did."""
import keyword
import math
import re

AXES = {'+X':(1.,0.,0.),'-X':(-1.,0.,0.),'+Y':(0.,1.,0.),'-Y':(0.,-1.,0.),'+Z':(0.,0.,1.),'-Z':(0.,0.,-1.)}
# Required args of each kind when it has no plane (the original schema for the first ten).
FIELDS = {'block':{'width','depth','height'},'cylinder':{'diameter','height'},'profile':{'height','rings'},
          'pad':{'rings','height','top'},'boss':{'x','y','diameter','height','top'},'counterbore':{'x','y','diameter','depth','top'},
          'hole':{'x','y','diameter'},'countersink':{'x','y','diameter','depth','top'},
          'chamfer':{'face','size'},'fillet':{'face','size'},
          'pocket':{'rings','depth','top'},'revolve':{'rings'},'sweep':set(),'shell':{'thickness'},
          'linear_pattern':{'count','spacing'},'circular_pattern':{'count','angle'},'mirror':set(),
          'combine':set(),'script':set()}
LEGACY = {'block','cylinder','profile','pad','boss','counterbore','hole','countersink','chamfer','fillet'}
BASE_ONLY = {'block','cylinder','profile'}
STARTS = BASE_ONLY | {'revolve','sweep','script'}
PATTERNABLE = {'hole','boss','counterbore','countersink','pad','pocket','revolve','sweep','combine','script',
               'linear_pattern','circular_pattern','mirror'}
RINGS = {'profile','pad','pocket','revolve','sweep'}
TOOL_SHAPES = {'box':{'width','depth','height'},'cylinder':{'diameter','height'},'sphere':{'diameter'},
               'cone':{'diameter','topDiameter','height'}}
# Keys found on saved features before this schema; still accepted on every kind.
TOLERATED = {'id','type','args','label','name','dimensions','diameterTolerance'}
KEYS = {'block':{'plane'},'cylinder':{'plane'},'profile':{'plane'},'pad':{'plane'},'pocket':{'plane'},
        'boss':{'plane'},'counterbore':{'plane'},'countersink':{'plane'},'hole':{'plane','thread'},
        'chamfer':{'edges'},'fillet':{'edges'},'revolve':{'plane','op'},'sweep':{'path','op'},'shell':{'faces'},
        'linear_pattern':{'of','direction'},'circular_pattern':{'of','axis'},'mirror':{'plane','of'},
        'combine':{'op','tool','plane'},'script':{'source','op','plane'}}
NEW_KEYS = set().union(*KEYS.values())
SCRIPT_NAME = re.compile(r'^[A-Za-z_][A-Za-z0-9_]{0,63}$')
SCRIPT_RESERVED = {'cq','cadquery','math','np','numpy','params','result','show_object','debug'}


def is_new(feature):
    """True when the kernel needs the 3D placement path for this resolved or authored feature."""
    return (feature['type'] not in LEGACY or any(k in feature for k in NEW_KEYS)
            or (feature['type']=='hole' and 'depth' in feature['args']))


def arg_rules(f):
    """(required, optional) argument names. A plane makes the in-plane position and side optional."""
    kind=f['type'];placed='plane' in f
    if kind in ('boss','counterbore','countersink'):
        size={'diameter','height' if kind=='boss' else 'depth'}
        return (size,{'x','y','top'}) if placed else (size|{'x','y','top'},set())
    if kind=='hole':
        return ({'diameter'},{'x','y','depth','top'}) if placed else ({'x','y','diameter'},{'depth','top'})
    if kind in ('pad','pocket'):
        size={'rings','height' if kind=='pad' else 'depth'}
        return (size,{'top'}) if placed else (size|{'top'},set())
    if kind in ('chamfer','fillet'):
        return ({'size'},set()) if 'edges' in f else ({'face','size'},set())
    if kind=='revolve':return {'rings'},{'angle'}
    if kind=='sweep':return set(),{'diameter','innerDiameter','rings','bendRadius'}
    if kind=='combine':
        tool=f.get('tool') if isinstance(f.get('tool'),dict) else {}
        return (set(TOOL_SHAPES[tool['shape']]),{'x','y'}) if tool.get('shape') in TOOL_SHAPES else (set(),set())
    return set(FIELDS[kind]),set()


def unit(v,label='direction'):
    """A named axis or a nonzero vector of three plain numbers, normalized."""
    if isinstance(v,str):
        if v not in AXES:raise ValueError(f'Use +X, -X, +Y, -Y, +Z, -Z or three numbers for the {label}.')
        return list(AXES[v])
    if not isinstance(v,list) or len(v)!=3 or any(type(n) not in (int,float) or not math.isfinite(n) for n in v):
        raise ValueError(f'Use +X, -X, +Y, -Y, +Z, -Z or three numbers for the {label}.')
    length=math.sqrt(sum(n*n for n in v))
    if length<1e-9:raise ValueError(f'The {label} needs a nonzero length.')
    return [n/length for n in v]


def axis(v,label='direction'):
    """Like unit, also accepting X, Y and Z for the positive axes."""
    return unit('+'+v if isinstance(v,str) and v in ('X','Y','Z') else v,label)


def check_point(p,dim,label='point'):
    if not isinstance(p,list) or len(p)!=3:raise ValueError(f'Give the {label} as three coordinates in mm.')
    for v in p:dim(v)


def check_plane(p,first,dim):
    if not isinstance(p,dict):raise ValueError('plane is {"face": "+X"} or {"origin": [x,y,z], "normal": [nx,ny,nz]}.')
    if 'face' in p:
        if first:raise ValueError('The first feature has no solid to select a face on: give its plane an origin and normal.')
        allowed={'face','near','offset','xDir'};normal=unit(p['face'],'plane face')
        if 'near' in p:check_point(p['near'],dim,'plane near point')
    elif 'origin' in p:
        allowed={'origin','normal','xDir','offset'}
        if 'normal' not in p:raise ValueError('A plane with an origin also needs its normal.')
        check_point(p['origin'],dim,'plane origin');normal=unit(p['normal'],'plane normal')
    else:
        raise ValueError('A plane needs face (+X, -X, +Y, -Y, +Z, -Z or a vector) or origin and normal.')
    if set(p)-allowed:raise ValueError('Unknown plane keys: '+', '.join(sorted(set(p)-allowed))+'. Allowed: '+', '.join(sorted(allowed))+'.')
    if 'offset' in p:dim(p['offset'])
    if 'xDir' in p:
        x=unit(p['xDir'],'plane xDir')
        cross=[normal[1]*x[2]-normal[2]*x[1],normal[2]*x[0]-normal[0]*x[2],normal[0]*x[1]-normal[1]*x[0]]
        if math.sqrt(sum(c*c for c in cross))<1e-6:raise ValueError('The plane xDir must not be parallel to its normal.')


def check_within(w,dim):
    if not isinstance(w,dict) or set(w)!={'min','max'}:raise ValueError('within is {"min": [x,y,z], "max": [x,y,z]} in local mm.')
    check_point(w['min'],dim,'within min');check_point(w['max'],dim,'within max')


def check_selector(s,earlier,dim,faces=False):
    """An edge (or, for shell, face) selector that is evaluated again on every rebuild."""
    kinds=('feature','face','near') if faces else ('feature','face','near','parallel','diameter')
    if not isinstance(s,dict):raise ValueError('Each selector is an object such as {"face": "+Z"}.')
    primary=[k for k in kinds if k in s]
    if not primary or (len(primary)>1 and set(primary)!={'face','near'}):
        raise ValueError('A selector uses one of: '+', '.join(kinds)+(' (face may add near)' if faces else ' (face may add near; any may add within)')+'.')
    allowed=set(kinds)|({'rim'} if 'feature' in s and not faces else set())|(set() if faces else {'within'})
    if set(s)-allowed:raise ValueError('Unknown selector keys: '+', '.join(sorted(set(s)-allowed))+'.')
    if 'feature' in s and s['feature'] not in earlier:raise ValueError(f"Selector feature {s['feature']!r} must be an earlier feature of this component.")
    if 'rim' in s and type(s['rim']) is not bool:raise ValueError('rim is true or false.')
    if 'face' in s:unit(s['face'],'selector face')
    if 'near' in s:check_point(s['near'],dim,'selector near point')
    if 'parallel' in s:axis(s['parallel'],'parallel direction')
    if 'diameter' in s:
        dim(s['diameter'])
        if type(s['diameter']) in (int,float) and s['diameter']<=0:raise ValueError('A selector diameter is a positive length in mm.')
    if 'within' in s:check_within(s['within'],dim)


def check_script_args(args,dim):
    if not isinstance(args,dict) or len(args)>64:raise ValueError('A script takes up to 64 named parameters in args.')
    for name,value in args.items():
        if not SCRIPT_NAME.fullmatch(name) or keyword.iskeyword(name) or name in SCRIPT_RESERVED or name.startswith('__'):
            raise ValueError(f'Script parameter {name!r}: use a Python identifier other than '+', '.join(sorted(SCRIPT_RESERVED))+'.')
        dim(value)


def check_keys(f,first,earlier,dim):
    """Validate the placement and reference keys of one feature. earlier maps prior feature IDs to their kinds."""
    kind=f['type'];key=f['id']
    extra=set(f)-TOLERATED-KEYS[kind]
    if extra:
        raise ValueError(f'Feature {key} ({kind}) does not take '+', '.join(sorted(extra))+'; '
                         +('it takes '+', '.join(sorted(KEYS[kind])) if KEYS[kind] else 'it takes only id, type and args')+'.')
    if 'plane' in f:check_plane(f['plane'],first,dim)
    elif kind in ('mirror',):raise ValueError(f'Feature {key}: a mirror needs its plane.')
    if 'thread' in f and (not isinstance(f['thread'],str) or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 ./×x:'-]{0,39}",f['thread'])):
        raise ValueError(f'Feature {key}: thread is a short designation such as M6x1 or 1/4-20 UNC.')
    ops={'combine':('add','cut','intersect')}.get(kind,('add','cut'))
    if 'op' in f and f['op'] not in ops:raise ValueError(f'Feature {key}: op is '+' or '.join(ops)+'.')
    if kind=='combine' and 'op' not in f:raise ValueError(f'Feature {key}: a combine needs op (add, cut or intersect).')
    if first and f.get('op','add')!='add':raise ValueError(f'Feature {key}: the first feature creates the solid; it cannot cut.')
    if 'of' in f:
        of=f['of']
        if not isinstance(of,list) or not 0<len(of)<=32 or len(set(map(str,of)))!=len(of):
            raise ValueError(f'Feature {key}: of lists 1 to 32 distinct earlier feature IDs.')
        for ref in of:
            if ref not in earlier:raise ValueError(f'Feature {key}: {ref!r} is not an earlier feature of this component.')
            if earlier[ref] not in PATTERNABLE:
                raise ValueError(f'Feature {key}: a {earlier[ref]} cannot be repeated; pattern or mirror holes, bosses, counterbores, countersinks, pads, pockets, revolves, sweeps, combines, scripts and patterns.')
    elif kind in ('linear_pattern','circular_pattern'):raise ValueError(f'Feature {key}: a pattern needs of (the feature IDs to repeat).')
    if kind=='linear_pattern':
        if 'direction' not in f:raise ValueError(f'Feature {key}: a linear pattern needs its direction.')
        axis(f['direction'],'pattern direction')
    if kind=='circular_pattern':
        about=f.get('axis')
        if not isinstance(about,dict) or set(about)!={'origin','direction'}:raise ValueError(f'Feature {key}: a circular pattern needs axis {{"origin": [x,y,z], "direction": "+Z"}}.')
        check_point(about['origin'],dim,'pattern axis origin');axis(about['direction'],'pattern axis direction')
    if kind in ('linear_pattern','circular_pattern'):
        count=f['args']['count']
        if type(count) in (int,float) and (count!=int(count) or not 2<=count<=1000):
            raise ValueError(f'Feature {key}: count is a whole number of instances from 2 to 1000, the original included.')
    if 'edges' in f:
        if not isinstance(f['edges'],list) or not 0<len(f['edges'])<=32:raise ValueError(f'Feature {key}: edges lists 1 to 32 selectors.')
        for s in f['edges']:check_selector(s,earlier,dim)
    if 'faces' in f:
        if not isinstance(f['faces'],list) or len(f['faces'])>32:raise ValueError(f'Feature {key}: faces lists up to 32 face selectors to open.')
        for s in f['faces']:check_selector(s,earlier,dim,faces=True)
    if kind=='shell' and 'faces' not in f:raise ValueError(f'Feature {key}: a shell needs faces (the faces to open; [] for a closed hollow).')
    if kind=='combine':
        tool=f.get('tool')
        if not isinstance(tool,dict) or len(tool)!=1 or not ('part' in tool or tool.get('shape') in TOOL_SHAPES):
            raise ValueError(f'Feature {key}: tool is {{"part": "<component ID>"}} or {{"shape": "box" | "cylinder" | "sphere" | "cone"}}.')
        if 'part' in tool and 'plane' in f:raise ValueError(f'Feature {key}: a component tool keeps its assembly position; remove plane.')
    if kind=='sweep':
        path=f.get('path')
        if not isinstance(path,list) or not 2<=len(path)<=256:raise ValueError(f'Feature {key}: a sweep needs path, 2 to 256 points [x,y,z] in local mm.')
        for p in path:check_point(p,dim,'path point')
        a=f['args']
        if ('diameter' in a)==('rings' in a):raise ValueError(f'Feature {key}: a sweep takes diameter (round section) or rings (any section).')
        if 'innerDiameter' in a and 'diameter' not in a:raise ValueError(f'Feature {key}: innerDiameter belongs to a round section.')
    if kind=='script':
        if not isinstance(f.get('source'),str) or not 0<len(f['source'])<=20000:
            raise ValueError(f'Feature {key}: a script needs source, CadQuery Python up to 20000 characters that assigns result.')
        import cad_script
        cad_script.check_source(f['source'],f['args'])
    if kind=='hole' and 'top' in f['args'] and 'depth' not in f['args']:raise ValueError(f'Feature {key}: top chooses the side of a blind hole; add depth or remove top.')


def _inside(point,ring):
    x,y=point;hit=False
    for (x1,y1),(x2,y2) in zip(ring,ring[1:]+ring[:1]):
        if (y1>y)!=(y2>y) and x<x1+(y-y1)*(x2-x1)/(y2-y1):hit=not hit
    return hit


def _crossing(a,b):
    def side(p,q,r):return (q[0]-p[0])*(r[1]-p[1])-(q[1]-p[1])*(r[0]-p[0])
    for p1,p2 in zip(a,a[1:]+a[:1]):
        for q1,q2 in zip(b,b[1:]+b[:1]):
            if side(p1,p2,q1)*side(p1,p2,q2)<0 and side(q1,q2,p1)*side(q1,q2,p2)<0:return True
    return False


def check_rings(authored,resolved,only=None):
    """Refuse a ring after the first that lies wholly outside the first: rings after the first are cut-outs, so it
    would remove nothing and the island it was meant to add would silently be missing (as in two saved projects).
    only limits the check to these feature IDs (the ones an edit adds or changes)."""
    for raw,feature in zip(authored,resolved):
        if only is not None and raw['id'] not in only:continue
        rings=feature['args'].get('rings') if feature['type'] in RINGS else None
        if not rings or len(rings)<2 or sum(map(len,rings))>4000:continue
        outer=[tuple(p) for p in rings[0]]
        for k,ring in enumerate(rings[1:],2):
            inner=[tuple(p) for p in ring]
            if not any(_inside(p,outer) for p in inner) and not any(_inside(p,inner) for p in outer) and not _crossing(outer,inner):
                raise ValueError(f"Feature {raw['id']}: ring {k} lies wholly outside ring 1. Rings after the first are cut-outs, so it would remove "
                                 'nothing and that island would be missing. Draw each separate island as its own feature, '
                                 'or make a round seat with one hole or revolve on its axis.')


def reference_values(f):
    """Every authored value that may hold a parameter reference or a component reference."""
    yield from f['args'].values()
    p=f.get('plane')
    if isinstance(p,dict):
        for k in ('origin','near','offset'):
            if k in p:yield p[k]
    axis=f.get('axis')
    if isinstance(axis,dict) and 'origin' in axis:yield axis['origin']
    if isinstance(f.get('path'),list):yield f['path']
    for s in (f.get('edges') or [])+(f.get('faces') or []):
        if isinstance(s,dict):
            for k in ('near','diameter'):
                if k in s:yield s[k]
            if isinstance(s.get('within'),dict):yield from s['within'].values()
    tool=f.get('tool')
    if isinstance(tool,dict) and 'part' in tool:yield tool


def resolve_keys(f,number,index):
    """The kernel form of the new keys: numbers for dimensions, unit vectors, and feature positions for IDs."""
    out={}
    def point(p):return [number(v) for v in p]
    def selector(s):
        r={}
        if 'feature' in s:r['feature']=index[s['feature']]
        for k in ('rim',):
            if k in s:r[k]=s[k]
        if 'face' in s:r['face']=s['face'] if isinstance(s['face'],str) else unit(s['face'])
        if 'near' in s:r['near']=point(s['near'])
        if 'parallel' in s:r['parallel']=axis(s['parallel'])
        if 'diameter' in s:r['diameter']=number(s['diameter'])
        if 'within' in s:r['within']=dict(min=point(s['within']['min']),max=point(s['within']['max']))
        return r
    if 'plane' in f:
        p=f['plane'];r={}
        if 'face' in p:r['face']=p['face'] if isinstance(p['face'],str) else unit(p['face'])
        if 'near' in p:r['near']=point(p['near'])
        if 'origin' in p:r['origin']=point(p['origin'])
        if 'normal' in p:r['normal']=unit(p['normal'])
        if 'xDir' in p:r['xDir']=unit(p['xDir'])
        if 'offset' in p:r['offset']=number(p['offset'])
        out['plane']=r
    for k in ('thread','op','source'):
        if k in f:out[k]=f[k]
    if 'of' in f:out['of']=[index[i] for i in f['of']]
    if 'direction' in f:out['direction']=axis(f['direction'])
    if 'axis' in f:out['axis']=dict(origin=point(f['axis']['origin']),direction=axis(f['axis']['direction']))
    if 'edges' in f:out['edges']=[selector(s) for s in f['edges']]
    if 'faces' in f:out['faces']=[selector(s) for s in f['faces']]
    if 'path' in f:out['path']=[point(p) for p in f['path']]
    if 'tool' in f:out['tool']=dict(f['tool'])
    return out


def field_guide():
    """Required and optional args and the extra keys of every feature kind, for the project agent."""
    guide={}
    for kind in FIELDS:
        unplaced=arg_rules(dict(type=kind,args={}))
        placed=arg_rules(dict(type=kind,args={},plane={})) if 'plane' in KEYS[kind] else None
        row=dict(args=sorted(unplaced[0]))
        if unplaced[1]:row['optionalArgs']=sorted(unplaced[1])
        if placed and placed!=unplaced:row['argsWithPlane']=sorted(placed[0]);row['optionalArgsWithPlane']=sorted(placed[1])
        if KEYS[kind]:row['keys']=sorted(KEYS[kind])
        guide[kind]=row
    guide['fillet']['argsWithEdges']=guide['chamfer']['argsWithEdges']=['size']
    guide['combine']['argsByToolShape']={k:sorted(v) for k,v in TOOL_SHAPES.items()}
    guide['script']['args']='named numeric parameters, each a Python identifier'
    guide['sweep']['args']='diameter (optional innerDiameter) or rings; optional bendRadius'
    return guide


GUIDE = dict(
    rule='Place every feature where it physically is: on the face or along the axis it belongs to, never as stacked Z steps. '
         'A round bore, pin or shaft along X or Y is one hole, boss, cylinder or revolve on a plane with that normal, not a stack of pads.',
    plane=('plane puts a feature on any face or axis. {"face":"+X"} is the current solid\'s extreme along +X (it follows later edits); '
           'add "near":[x,y,z] to take the planar face with that outward normal nearest the point, for a stepped part. '
           '{"origin":[x,y,z],"normal":[nx,ny,nz]} is an explicit workplane (also allowed on the first feature). Optional offset (mm, along the normal) and xDir. '
           'In-plane x,y: on a face or normal along a component axis they are the two other component coordinates in order: '
           '+X/-X face: x=Y, y=Z; +Y/-Y: x=X, y=Z; +Z/-Z: x=X, y=Y. For any other normal, x is the component X axis projected on the plane '
           '(Y when the normal is along X) and y = normal x x; with xDir, y = normal x xDir. The normal points out of the material: '
           'boss, pad and revolve grow along it; hole, counterbore, countersink and pocket cut against it (top=false flips). '
           'A hole without depth goes through everything on its axis; with depth it is blind.'),
    exampleBase=('The face examples act on one block 120 wide (X), 60 deep (Y) and 50 high (Z) from the origin; '
                 'axisCylinder (then chamferNear), revolve (then groove), sweep and script start their own parts.'),
    examples=dict(
        base=dict(id='blank',type='block',args=dict(width=120,depth=60,height=50)),
        crossBore=dict(id='bar-bore',type='hole',plane=dict(face='+X'),args=dict(x=30,y=25,diameter=31.8)),
        sideBoss=dict(id='pin',type='boss',plane=dict(face='-Y'),args=dict(x=12,y=6,diameter=5,height=8)),
        tappedHole=dict(id='m5',type='hole',plane=dict(face='+Z',near=[100,10,50]),args=dict(x=100,y=10,diameter=4.2,depth=10),thread='M5x0.8'),
        pocket=dict(id='window',type='pocket',plane=dict(face='+Y'),args=dict(depth=3,rings=[[[5,2],[25,2],[25,12],[5,12]]])),
        linearPattern=dict(id='hole-row',type='linear_pattern',of=['m5'],direction='-X',args=dict(count=4,spacing=25)),
        vent=dict(id='vent',type='hole',plane=dict(face='+Z'),args=dict(x=75,y=30,diameter=6)),
        circularPattern=dict(id='vent-circle',type='circular_pattern',of=['vent'],axis=dict(origin=[60,30,0],direction='+Z'),args=dict(count=6,angle=60)),
        mirror=dict(id='mirror-pin',type='mirror',of=['pin'],plane=dict(origin=[60,0,0],normal='+X')),
        mirrorBody=dict(id='other-half',type='mirror',plane=dict(face='+X')),
        cutBox=dict(id='slot',type='combine',op='cut',tool=dict(shape='box'),plane=dict(face='+Z'),args=dict(x=20,y=25,width=6,depth=30,height=4)),
        cutByComponent=dict(id='tube-seat',type='combine',op='cut',tool=dict(part='handlebar')),
        shell=dict(id='hollow',type='shell',faces=[dict(face='+Z')],args=dict(thickness=2)),
        filletEdges=dict(id='edge-round',type='fillet',edges=[dict(feature='bar-bore',rim=True),dict(parallel='Z',within=dict(min=[-1,-1,-1],max=[1,61,51]))],args=dict(size=1)),
        axisCylinder=dict(id='shaft',type='cylinder',plane=dict(origin=[0,0,0],normal='+X'),args=dict(diameter=8,height=40)),
        chamferNear=dict(id='lead-in',type='chamfer',edges=[dict(near=[40,0,4])],args=dict(size=0.5)),
        revolve=dict(id='turned',type='revolve',plane=dict(origin=[0,0,0],normal='+Z'),args=dict(rings=[[[0,0],[6,0],[6,20],[4,20],[4,35],[0,35]]],angle=360)),
        groove=dict(id='groove',type='revolve',op='cut',plane=dict(origin=[0,0,0],normal='+Z'),args=dict(rings=[[[3.4,10],[7,10],[7,11.2],[3.4,11.2]]])),
        sweep=dict(id='wire',type='sweep',path=[[0,0,0],[0,0,30],[40,0,30]],args=dict(diameter=4,bendRadius=8)),
        script=dict(id='clamp',type='script',args=dict(bar=31.8,wall=5,width=24),
                    source='result = (cq.Workplane("YZ").rect(bar + 2*wall, bar + 2*wall).extrude(width)\n'
                           '          .faces(">X").workplane().hole(bar))')),
    edges=('Fillet and chamfer edges are re-selected on every rebuild, so they survive edits: '
           '{"feature":"bore","rim":true} the edges where a feature\'s faces meet the rest (omit rim for all its edges); '
           '{"face":"+Z"} (optionally with near) the edges bounding that planar face; {"near":[x,y,z]} the one edge nearest the point; '
           '{"parallel":"Z"} straight edges along a direction; {"diameter":d} circular edges of that diameter. '
           'Any selector may add "within":{"min":[x,y,z],"max":[x,y,z]} (edge midpoints, local mm). The old face:"top" form still works.'),
    patterns=('linear_pattern repeats features (of) count times, original included, spacing mm apart along direction; '
              'circular_pattern repeats them count times, angle degrees apart, about axis {origin, direction}; mirror reflects them '
              '(of) or, without of, the whole solid about its plane and joins both halves.'),
    revolve='rings are [radius, axial] points about the plane normal through the plane origin; radius starts along the plane x. op cut makes grooves.',
    shell='thickness is the wall left inside the current outside; faces are the faces removed (same selectors, [] gives a closed hollow).',
    sweep='A round (diameter, optional innerDiameter) or ringed section along path points in local mm; bendRadius rounds the corners.',
    combine='op add, cut or intersect with a tool: {"part": id} is that component in its assembly position (it rebuilds when the tool moves or changes); '
            '{"shape": box|cylinder|sphere|cone} is placed by plane: box, cylinder and cone centred on the in-plane point x,y (default 0,0), growing along the normal '
            'for add and into the material (against the normal) for cut and intersect; a sphere is centred on the origin.',
    script=('A script feature runs CadQuery in a sandbox (separate process, time, memory and CPU limits, no network, no files). '
            'Only import cadquery (as cq), math and numpy; cq, math and np are already defined. args are named numeric parameters, '
            'available as variables and in params; they are editable dimensions and drawing values. Assign result (a Workplane or Solid) in mm. '
            'It may start the component or, with op add or cut, act as a tool placed by plane (script X, Y, Z map to plane x, normal x x, normal).'),
    check=('After each geometry edit call render for the saved revision (iso and views; section through bores and seats) and look: '
           'round features must look round, every feature must sit on the intended face. Use zoom on renders and photos to check details.'),
)
