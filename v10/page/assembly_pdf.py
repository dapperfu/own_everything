"""Generate printable assembly steps from the same plan and meshes as the viewer."""
import hashlib
import html
import json
import re
import textwrap
import tempfile
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.font_manager import FontProperties
from matplotlib.lines import Line2D
from matplotlib.backends.backend_pdf import PdfPages
import numpy as np
from PIL import Image, ImageDraw


BG = (248, 249, 250)
FONT_DIR = Path(__file__).resolve().parents[2] / 'v7/study/fonts'
TITLE_FONT = FontProperties(fname=FONT_DIR/'Gabarito-800.ttf')
BODY_FONT = FontProperties(fname=FONT_DIR/'JetBrainsMono-300.ttf')
MEDIUM_FONT = FontProperties(fname=FONT_DIR/'JetBrainsMono-500.ttf')
INK = '#121314'
RULE = '#e2e4e7'
ACCENT = '#6a6e74'
STEP_COLOR = np.array([222, 91, 48])
RENDER_SOURCE = Path(__file__).read_bytes()


def print_text(value):
    return value.replace('→', ' to ').replace('↔', ' / ')


def plain(value):
    return print_text(html.unescape(re.sub(r'<[^>]+>', '', value)))


def load_meshes(data, blob):
    def geometry(spec):
        pos_end = (spec['off'] + spec['nv'] * 6 + 3) & ~3
        idx_start = (pos_end + spec['nv'] * 3 + 3) & ~3
        vertices = np.frombuffer(blob, '<i2', spec['nv'] * 3, spec['off']).reshape(-1, 3) * data['qs']
        triangles = np.frombuffer(blob, '<u4' if spec['big'] else '<u2', spec['nt'] * 3, idx_start).reshape(-1, 3)
        return vertices, triangles

    prototypes = {key: geometry(spec) for key, spec in data['protos'].items()}
    output = {}
    for p in data['parts']:
        if p.get('proto'):
            vertices, triangles = prototypes[p['proto']]
            mx = np.array(p['m']).reshape(3, 4)
            vertices = vertices @ mx[:, :3].T + mx[:, 3]
        elif p.get('mesh'):
            vertices, triangles = geometry(p['mesh'])
        else:
            continue
        output[p['id']] = vertices, triangles, np.array(p.get('color') or [0.66, 0.69, 0.73]) * 255
    return output


from numba import njit


@njit
def paint(image, depth, owners, part_index, points, indices, color):
    height,width=depth.shape
    for tri in indices:
        a,b,c=points[tri[0]],points[tri[1]],points[tri[2]]
        ab,ac=b-a,c-a
        det=ab[0]*ac[1]-ab[1]*ac[0]
        if abs(det)<.001: continue
        x0=max(0,int(np.floor(min(a[0],b[0],c[0]))))
        y0=max(0,int(np.floor(min(a[1],b[1],c[1]))))
        x1=min(width-1,int(np.ceil(max(a[0],b[0],c[0]))))
        y1=min(height-1,int(np.ceil(max(a[1],b[1],c[1]))))
        normal=np.cross(ab,ac)
        shade=.61+.39*abs(normal@np.array([-.36,-.44,.81]))/max(1e-8,np.linalg.norm(normal))
        for y in range(y0,y1+1):
            for x in range(x0,x1+1):
                u=((x+.5-a[0])*ac[1]-(y+.5-a[1])*ac[0])/det
                v=(ab[0]*(y+.5-a[1])-ab[1]*(x+.5-a[0]))/det
                if u<0 or v<0 or u+v>1: continue
                z=a[2]+u*ab[2]+v*ac[2]
                if z>depth[y,x]:
                    depth[y,x]=z
                    owners[y,x]=part_index
                    for n in range(3): image[y,x,n]=color[n]*shade


def projection_axes(camera,up_axis):
    """Stored station angles describe a world direction. Roll the image to the project's vertical."""
    yaw,pitch=np.deg2rad(camera)
    eye=np.array([np.cos(pitch)*np.cos(yaw),np.sin(pitch),np.cos(pitch)*np.sin(yaw)])
    pole=np.array([0,0,1]) if up_axis=='Z' else np.array([0,1,0])
    right=np.cross(pole,eye)
    if np.linalg.norm(right)<1e-8:
        right=np.cross([1,0,0],eye)
    right/=np.linalg.norm(right)
    return np.stack((right,-np.cross(eye,right),eye)).T


def panel_window(boxes,active,receivers,leaders,size,joint):
    """Frame projected silhouettes; retain the full station whenever the action remains legible."""
    def cover(items):
        return np.array([np.min([b[0] for b in items],axis=0),np.max([b[1] for b in items],axis=0)])
    def fit(b):
        return min(.88*size/np.maximum(b[1]-b[0],.001))
    station=cover([*boxes.values(),*leaders])
    focus=[boxes[k] for k in active if k in boxes]
    if not joint or not focus:return station,fit(station)
    # A small nut on a long rail needs a joint detail. A sleeve in a compact
    # tray can share its panel with the entire tray. Measure this on the page.
    smallest=min(np.max(b[1]-b[0]) for b in focus)
    readable=.16*min(size)
    if smallest*fit(station)>=readable:return station,fit(station)
    attachments=[boxes[k] for k in receivers if k in boxes]
    full_joint=cover([*focus,*attachments,*leaders])
    if smallest*fit(full_joint)>=readable:return full_joint,fit(full_joint)
    # Keep every moving part, path endpoint and reachable edge of a large
    # receiver. Only remote portions of the stationary assembly can be cropped.
    core=cover([*focus,*leaders])
    pad=max(.65*np.max(core[1]-core[0]),.001)
    local=[core]
    for b in attachments:
        lo=np.maximum(b[0],core[0]-pad);hi=np.minimum(b[1],core[1]+pad)
        if np.all(hi>=lo):local.append(np.array([lo,hi]))
    detail=cover(local)
    return detail,fit(detail)


def illustration(meshes,op,visible,frame,at_start=False,size=(640,330),locate=False,up_axis='Y',framing='station',ghosts=()):
    """Project the actual station, with a separate leader for each insertion. ghosts: reference objects (the owner's handlebar),
    drawn faint with a dashed outline: context for fit, never a part to install."""
    phantom=[k for k in visible if k in ghosts];visible=[k for k in visible if k not in ghosts]
    axes=projection_axes(op['camera'],up_axis)
    box=np.asarray(frame);size=np.asarray(size)
    centre=(box[:3]+box[3:])/2
    canvas=np.full((size[1],size[0],3),249,np.uint8)
    depth=np.full((size[1],size[0]),-np.inf)
    moving=set(op.get('mechanismIds') or op['ids']);receivers=set(op['context'])
    offset=np.array((op.get('waypoints') or [op.get('offset') or [0,0,0]])[0]) if at_start else np.zeros(3)
    if op.get('inspectionOffset'):
        offset = np.asarray(op['inspectionOffset'])
    # Resolve all stationary surfaces against one another at their true depths. An
    # installed washer must remain visible over its receiving plate. Inspection
    # can still reveal the incoming piece or tool through the assembly.
    if at_start and op.get('benchPrep') and op.get('prepare'):visible=[k for k in visible if k in moving]
    extra={r['id']:np.asarray(r['fromTip']) for r in op.get('prepare',[])} if at_start else {}
    marked={t['id'] for t in op.get('toolChecks',[])} if not moving else set()
    if op.get('preloadCarrier'):
        marked.add(op['preloadCarrier'])
    inspect=moving|marked
    positions={}
    boxes={}
    own=op.get('offsets') if at_start else None          # (a mirrored pair: each part starts along its own approach)
    for k in [*visible,*phantom]:
        delta=(np.asarray(own[k]) if own and k in own else offset if k in moving else 0)+extra.get(k,0)
        points=(meshes[k][0]-centre+delta)@axes
        positions[k]=points
        xy=points[:,:2]
        boxes[k]=np.array([xy.min(axis=0),xy.max(axis=0)])
    if framing=='crop' or not boxes:
        extent=np.abs(axes).T@(box[3:]-box[:3])
        scale=min((size-18)/np.maximum(extent[:2],1))
        pan=np.zeros(2)
    else:
        paths=list(op.get('prepArrows') or op.get('arrows') or []) if at_start else []
        if not locate:paths.extend(t['toolPath'] for t in op.get('toolChecks',[]) if t.get('toolPath'))
        leaders=[]
        for path in paths:
            xy=((np.asarray(path)-centre)@axes)[:,:2]
            leaders.append(np.array([xy.min(axis=0),xy.max(axis=0)]))
        window,scale=panel_window(boxes,inspect,receivers,leaders,size,framing=='joint')
        pan=window.mean(axis=0)
    highlighted=set(op.get('highlightRings',[]))
    owners=np.full(depth.shape,-1,dtype=np.int32)
    indices={k:i for i,k in enumerate(visible)}
    def draw_group(keys):
      for k in keys:
        _,triangles,material=meshes[k]
        points=positions[k]*scale
        points[:,:2]+=size/2-pan*scale
        if np.any(points[:,:2].max(axis=0)<0) or np.any(points[:,:2].min(axis=0)>size): continue
        colour=([240,165,55] if k in highlighted else [225,91,46] if k in moving or k in marked else [47,111,185] if k==op.get('obstruction')
                else [146,158,167] if k in receivers else [183,193,199])
        if op.get('materialView'):colour=material
        if k in op.get('colors',{}):colour=op['colors'][k]          # (a wire: its insulation colour)
        paint(canvas,depth,owners,indices[k],points,triangles,np.asarray(colour,dtype=float))
    def outline():
      # Outline only visible boundaries between CAD instances, including washers seated face-to-face.
      edge=np.zeros(depth.shape,dtype=bool)
      dx=owners[:,:-1]!=owners[:,1:];dy=owners[:-1,:]!=owners[1:,:]
      edge[:,:-1]|=dx;edge[:,1:]|=dx;edge[:-1,:]|=dy;edge[1:,:]|=dy
      edge&=owners>=0;canvas[edge]=(canvas[edge]*.57).astype(np.uint8)
    if (locate or op['mode']=='overview' or len(visible)<=2) and not op.get('showPacket'):
        draw_group(visible);outline()
    else:
        draw_group(k for k in visible if k in receivers and k not in inspect)
        seat_depth=depth.copy()
        draw_group(k for k in visible if k not in inspect and k not in receivers)
        outline()
        # The target can be highlighted through unrelated components. Its own
        # receiver still conceals buried geometry, unless the step explicitly
        # calls for an X-ray of the entire fastener packet.
        if op.get('showPacket'):depth.fill(-np.inf)
        else:depth[:]=seat_depth
        owners.fill(-1)
        draw_group(k for k in visible if k in inspect);outline()
    if phantom:
        # (10 Dec) the reference objects over the drawing: a faint fill (fainter behind solid parts) and a dashed silhouette
        layer=np.full_like(canvas,255);ghost_depth=np.full(depth.shape,-np.inf);ghost_owner=np.full(depth.shape,-1,dtype=np.int32)
        for i,k in enumerate(phantom):
            points=positions[k]*scale
            points[:,:2]+=size/2-pan*scale
            if np.any(points[:,:2].max(axis=0)<0) or np.any(points[:,:2].min(axis=0)>size):continue
            paint(layer,ghost_depth,ghost_owner,i,points,meshes[k][1],np.array([128.,140.,152.]))
        mask=ghost_owner>=0;front=mask&(ghost_depth>depth)
        for region,alpha in ((front,.34),(mask&~front,.12)):
            canvas[region]=(canvas[region]*(1-alpha)+layer[region]*alpha).astype(np.uint8)
        edge=np.zeros(mask.shape,dtype=bool)
        dx=mask[:,:-1]!=mask[:,1:];dy=mask[:-1,:]!=mask[1:,:]
        edge[:,:-1]|=dx;edge[:-1,:]|=dy
        rows,cols=np.indices(mask.shape)
        canvas[edge&(((rows+cols)//6)%2==0)]=(84,96,110)
    wiring=op.get('wiring') or {}
    if wiring.get('kind')=='wire' and wiring.get('wire') in positions:
        # The wire being fitted is drawn over everything (an X-ray of the route), with its own outline.
        depth.fill(-np.inf);owners.fill(-1);draw_group([wiring['wire']]);outline()
    im=Image.fromarray(canvas)
    draw=ImageDraw.Draw(im)
    def project(x): return (((np.asarray(x)-centre)@axes)[:2]-pan)*scale+size/2
    if at_start:
        for path in op.get('prepArrows',[]) or op.get('arrows',[]):
            pts=[project(q) for q in path]
            for a,b in zip(pts,pts[1:]):
                length=np.linalg.norm(b-a)
                if length<3: continue
                u=(b-a)/length; normal=np.array([-u[1],u[0]])
                # A white keyline keeps the guide visible against the incoming screw.
                draw.line([tuple(a),tuple(b)],fill='white',width=8)
                draw.line([tuple(a),tuple(b)],fill='#15171a',width=3)
                tip=min(16.,length*.45)
                head=[tuple(b),tuple(b-u*tip+normal*tip*.5),tuple(b-u*tip-normal*tip*.5)]
                draw.polygon(head,fill='#15171a',outline='white')
    if op.get('ringLabels'):
        # Leaders identify each actual washer face without changing the model scale.
        dots=[]
        for number,k in enumerate(op['ringLabels'],1):
            v=meshes[k][0];target=project((v.min(axis=0)+v.max(axis=0))/2+extra.get(k,0))
            dots.append((number,target))
        ordered=sorted(dots,key=lambda item:item[1][0])
        last=-40.
        for n,target in ordered:
            x=min(size[0]-23,max(22.,target[0],last+42));last=x
            y=max(23.,target[1]-min(100.,size[1]*.19))
            draw.line([(x,y+17),tuple(target)],fill='#32424d',width=2)
            draw.ellipse((x-17,y-17,x+17,y+17),fill='white',outline='#344551',width=2)
            from PIL import ImageFont
            font=ImageFont.truetype(str(FONT_DIR/'Gabarito-800.ttf'),23)
            draw.text((x,y),str(n),anchor='mm',font=font,fill='#19252d')
    if not locate:
        for tool in op.get('toolChecks',[]):
            if tool.get('toolPath'):
                pts=[tuple(project(q)) for q in tool['toolPath']];draw.line(pts,fill=(40,100,170),width=3)
                x,y=pts[-1];draw.ellipse((x-3,y-3,x+3,y+3),fill=(40,100,170))
    if wiring.get('kind')=='wire' and not locate:
        # Its clips (squares), its start (open dot) and end (filled dot), and a tag: the wire's label on the route, the
        # end's name and termination in the close-up.
        from PIL import ImageFont
        font=ImageFont.truetype(str(FONT_DIR/'JetBrainsMono-500.ttf'),15)
        closeup=wiring.get('closeup')
        for c in wiring.get('clips',[]):
            x,y=project(c);draw.rectangle((x-5,y-5,x+5,y+5),fill='white',outline='#15171a',width=2)
        ends=wiring.get('ends',[])
        for n,end in enumerate(ends):
            x,y=project(end['at']);draw.ellipse((x-6,y-6,x+6,y+6),fill='#15171a' if n else 'white',outline='#15171a',width=2)
        kinds=wiring.get('terminations') or []
        text=(ends[-1]['name']+(' · '+kinds[-1] if kinds else '')) if closeup and ends else wiring.get('tag')
        anchor=project(ends[-1]['at']) if closeup and ends else project(wiring['mid']) if wiring.get('mid') else None
        if text and anchor is not None:
            w=draw.textlength(text,font=font);x,y=anchor
            x=min(size[0]-w/2-8,max(w/2+8,x));y=min(size[1]-14,max(14,y-30))
            draw.line([(x,y+11),tuple(anchor)],fill='#15171a',width=2)
            draw.rectangle((x-w/2-6,y-11,x+w/2+6,y+11),fill='white',outline='#15171a',width=2)
            draw.text((x,y),text,anchor='mm',font=font,fill='#15171a')
    if locate and moving:
        local=np.asarray(op['frame'])
        paths=op.get('arrows') or [None]
        if not op.get('repeated'):paths=paths[:1]          # (9 Dec) a merged step: a ring at every position
        rings=[]
        for path in paths:
            target=path[0 if op.get('withdraw') else -1] if path else (local[:3]+local[3:])/2
            a=project(target)
            if any(np.hypot(*(a-b))<12 for b in rings):continue
            rings.append(a)
            draw.ellipse((a[0]-10,a[1]-10,a[0]+10,a[1]+10),outline='white',width=5)
            draw.ellipse((a[0]-10,a[1]-10,a[0]+10,a[1]+10),outline='#a44821',width=2)
    return im


def fixture_sheets(pdf,spec,title):
    """Two overlapping A4 drawings; axes extents and figure dimensions use the same physical mm."""
    from matplotlib.patches import Circle
    points=[('Axle',spec['axle']),*[(f'P{i}',pt) for i,pt in enumerate(spec['posts'],1)]]
    all_xy=np.array([p for _,p in points]+spec['sockets'])
    left=float(all_xy[:,0].min())-14;bottom=float(all_xy[:,1].min())-28
    width,height,overlap=180.,112.,20.
    tiles=max(1,int(np.ceil((all_xy[:,0].max()+14-left-overlap)/(width-overlap))))
    for n in range(tiles):
        origin=left+n*(width-overlap)
        fig=plt.figure(figsize=(210/25.4,297/25.4))
        fig.text(.07,.945,title.upper(),size=17,fontproperties=TITLE_FONT)
        fig.text(.07,.907,f'BELT-SETTING FIXTURE   ·   {n+1} / {tiles}   ·   ACTUAL SIZE',size=10,fontproperties=MEDIUM_FONT)
        fig.text(.07,.855,'Print A4 at 100%. Verify both 50 mm bars with a ruler.\nOverlay adjacent sheets at the two crosses and tape.',va='top',size=9,fontproperties=BODY_FONT)
        ax=fig.add_axes([15/210,90/297,width/210,height/297])
        ax.set(xlim=(origin,origin+width),ylim=(bottom,bottom+height),aspect='equal');ax.axis('off')
        for j in range(1,tiles):
            register=left+j*(width-overlap)+overlap/2
            for y in (bottom+5,bottom+height-5):
                ax.plot([register-4,register+4],[y,y],color=ACCENT,lw=.7)
                ax.plot([register,register],[y-4,y+4],color=ACCENT,lw=.7)
        for name,(x,y) in points:
            if origin<=x<=origin+width:
                ax.add_patch(Circle((x,y),3,fill=False,lw=.75));ax.plot([x-5,x+5],[y,y],color=INK,lw=.6)
                ax.plot([x,x],[y-5,y+5],color=INK,lw=.6);ax.text(x+3,y+5,name,size=8,fontproperties=MEDIUM_FONT)
        for x,y in spec['sockets']:
            if origin<=x<=origin+width:ax.add_patch(Circle((x,y),9,fill=False,edgecolor=ACCENT,linestyle='--',lw=1))
        belt=spec.get('tension')          # (10 Dec) the belt's tension target and how to measure it (assembly8.belt_tension, from Gates' HTD 5M data)
        tension=(f"the actual belt: pluck the span at its middle; it must ring at {belt['f_lo']:.0f} to {belt['f_hi']:.0f} Hz\n"
                 f"(span {belt['span']:.1f} mm; a phone app that shows a sound's frequency), or press it\n"
                 f"{belt['defl']:.1f} mm down at mid-span with {belt['F_lo']:.1f} to {belt['F_hi']:.1f} N. Recheck it in the frame."
                 if belt else "the actual belt and recheck in the frame.")
        reach=spec.get('toolReach')          # (10 Dec, final fix round) the torque screwdriver on its long bit, up through the ports
        # (one paragraph wrapped to the sheet's width, so the added line does not run into the 50 mm square below)
        instructions=textwrap.fill(f"Use a {spec['thickness']:g} mm panel, supported at its edges for access from below"
                                   +(f": keep {reach:.0f} mm free under the motor screws' heads (the torque screwdriver on its long bit). " if reach else ". ")+
                                   f"Set the motor plate on three Ø12 mm or narrower supports, {spec['plateStand']:g} mm high, "
                                   f"and the near wheel bearing face {spec['bearingStand']:g} mm above the panel. "
                                   "Locate the axle and plate on the solid centres. Cut Ø18 mm access ports at the dashed circles. "
                                   "Verify both pulley tooth midplanes align; tension "+tension.replace('\n',' '),96)
        fig.text(.07,.305,instructions,va='top',size=8.3,fontproperties=BODY_FONT)
        cal=fig.add_axes([15/210,12/297,65/210,52/297]);cal.set(xlim=(0,65),ylim=(0,52),aspect='equal');cal.axis('off')
        cal.plot([3,3,53],[51,1,1],color=INK,lw=1);cal.text(5,6,'50 × 50 mm',size=8,fontproperties=BODY_FONT)
        pdf.savefig(fig);plt.close(fig)


def bounds_frame(meshes,ids,margin=5):
    verts=[meshes[k][0] for k in ids]
    lo=np.min([v.min(axis=0) for v in verts],axis=0);hi=np.max([v.max(axis=0) for v in verts],axis=0)
    return np.r_[lo-margin,hi+margin].tolist()


def washer_views(op,meshes):
    """Two equal-scale camera crops of the actual free tip and head. Only the washers translate."""
    rings=op['prepare'];ids=[r['id'] for r in rings]
    direction=np.array(rings[0]['fromTip'],dtype=float);direction/=np.linalg.norm(direction)
    view=np.array([.48,.63,.61]);side=view-direction*(view@direction)
    if np.linalg.norm(side)<.15:
        view=np.array([0.,1.,0.]);side=view-direction*(view@direction)
    eye=.44*direction+side/np.linalg.norm(side)
    camera=[float(np.degrees(np.arctan2(eye[2],eye[0]))),float(np.degrees(np.arctan2(eye[1],np.hypot(eye[0],eye[2]))))]
    delta={r['id']:np.asarray(r['fromTip']) for r in rings}
    formed=np.array(bounds_frame(meshes,ids,0)).reshape(2,3)
    incoming=np.array([np.min([meshes[k][0].min(axis=0)+delta[k] for k in ids],axis=0),
                       np.max([meshes[k][0].max(axis=0)+delta[k] for k in ids],axis=0)])
    # Keep part proportions identical between views and include the neighbouring length of shank.
    span=max(15.,float(np.max(incoming[1]-incoming[0])),float(np.max(formed[1]-formed[0])))
    half=span*.87
    def crop(box):
        centre=box.mean(axis=0)-direction*span*.10
        return np.r_[centre-half,centre+half].round(4).tolist()
    bench=dict(op,camera=camera,offset=[0,0,0],offsets=None,waypoints=[],benchPrep=False,arrows=[],prepArrows=[],
               context=[],toolChecks=[],ringLabels=ids,highlightRings=ids)          # (a joint step's parts stay seated on the bench view)
    lead=np.asarray(op['prepArrows'][0])-np.asarray((op.get('waypoints') or [op['offset']])[0])
    # Illustrate the initial travel to the free tip inside this zoomed camera.
    bench['prepArrows']=[[lead[0].tolist(),(lead[0]-direction*span*.8).tolist()]]
    return bench,crop(incoming),crop(formed)


def rows(section):
    """a chapter's printed entries: its overview, then each step (a loaded washer stack first as its own loading picture)"""
    yield None,section['overview'],'overview'
    for n,op in enumerate(section['ops'],1):
        if op.get('prepare') and op.get('offset') and not (op.get('obstruction') or op.get('accessHold')):
            yield n,op,'load'
        yield n,op,'fit'


def loaded_packet(op):
    # the screw and the washers loaded on it: what the bench pictures show (a joint step's nuts come later)
    return [op.get('carrier') or op['ids'][0]]+[r['id'] for r in op.get('prepare',[])]


def load_name(op):
    # (9 Dec) a merged step loads the same washers on each of its screws; the picture shows the first
    # (10 Dec, assembly-guide:F13, fasteners: the motor step) its screws counted from the step's own screws (it said 2 for a card of 4), and the
    # washers named in the order they go on when they are not all one kind (a hardened M4 washer, then a large DIN 9021 one)
    n=len(op['prepare'])
    each=sum(1 for k in op.get('leads') or [] if re.match(r'(?:shcs|bhcsf?|fhcs|lhcs|hbolt)_M',k.split('@')[0]))          # (the card's screws: its leads may hold its nuts too)
    if each<2:each=op.get('prepareEach') or 0
    kinds=[re.sub(r'^\d+ × ','',k).strip() for k in str(op.get('pick') or '').replace(' (mirrored)','').split(' + ')[1:]]
    kinds=[k for k in kinds if 'washer' in k]
    what=(', then '.join('the '+k for k in kinds) if len(set(kinds))>1 and len(kinds)==n else f"{n} washer{'s' if n>1 else ''}")
    return f"Load {what} on "+(f'each of the {each} screws' if each>1 else 'the screw')


def step_text(op):
    """(10 Dec) the words printed under a step's picture: the agent's step text (with its hold note), else the planned instruction"""
    return plain(str(op.get('caption') or op.get('text') or '')).strip()


def step_name(op):
    # the step's title: its action or part; a check without parts gets its first sentence
    name=(op.get('action') or op['pick'] or '').replace(' · ×2 mirrored','')
    if not name and op.get('text'):
        name=re.split(r'(?<=[.!?])\s+',op['text'].strip(),maxsplit=1)[0].rstrip('.')
    return name or 'Check the assembly'


def close_up(op):
    """(9 Dec) a merged step spread over a large area (a deck's ten screws): its first position, near, and all of them in an inset"""
    first=op.get('firstIds')
    if not (op.get('repeated') and first and op.get('offset')) or set(first)>=set(op['ids']):return None
    whole=np.ptp(np.reshape(op['frame'],(2,3)),axis=0)
    ids=[k for k in first if k in op['ids']]
    near=dict(op,ids=ids,arrows=[a for a,k in zip(op.get('arrows',[]),op.get('arrowIds',[])) if k in ids],
              offsets={k:v for k,v in (op.get('offsets') or {}).items() if k in ids} or None)
    return near,whole


ROWS=4          # (9 Dec) rows a page: two plain steps a row, or one step with two pictures
PITCH=.214      # (a row's height, as a share of the page)
CELL=(880,440)  # (a picture's pixels: the cells are about twice as wide as tall)
# (10 Dec, final fix round: guide items 'no step text may be cut') every word a step prints is printed: a row grows by the lines its text needs and
# the page takes fewer rows. Until 10 Dec a wide row printed two lines and a half row three, cut with '…' (the wiring chapter's safety steps lost
# their ends: 'Never solder or crimp with the pack'). Heights are shares of the A4 page (297 mm).
WIDE_CHARS,HALF_CHARS=118,60          # (characters a line: 7.4 pt JetBrains Mono over the row's 0.89 of the page; 6.9 pt over a half row)
WIDE_LINE,HALF_LINE=.0101,.0095       # (a line of each, linespacing 1.15)
CHIP_UP,CHIP_DOWN=.0105,.0025         # (the tool row above and below its baseline: 8.6 pt text and the 4 mm icons)
TEXT_GAP=.007                         # (from the step text to the tool row: 2 mm)
BASELINE=.2065                        # (the tool row's baseline below the row's top when the text leaves it room)
PAGE_SPAN=ROWS*PITCH                  # (from the first row's top, .886, to the footer)
HALF_MAX=4                            # (a plain step whose text needs more lines than this at half width gets a full row)


def simple(op,mode):
    # (9 Dec) one picture tells a plain step (IKEA): the part, its arrow and where it goes; a washer stack loaded
    # on its screw too (the loading picture, then the loaded screw going in)
    return (mode in ('fit','load') and not (op.get('obstruction') or op.get('accessHold') or op.get('poseClose')
                                            or op.get('withdraw') or op.get('fixture') or op.get('wiring') or op.get('holdCue'))
            and len(half_lines(op,mode))<=HALF_MAX)


def said_text(op):
    """(10 Dec) the agent's fastener and tool for a step: printed with its text, whole (it was shortened to the room left on the tool row)"""
    return ' · '.join(filter(None,[op.get('fastener'),op.get('authoredTool')]))


def wide_lines(op,mode):
    """every line a full-width step row prints under its pictures: its hold, then its text (a fit step), whole"""
    cue=('HOLD   '+op['holdCue']) if mode=='fit' and op.get('holdCue') else ''
    lines=textwrap.wrap(print_text(cue),WIDE_CHARS)
    if mode=='fit':
        lines+=textwrap.wrap(step_text(op),WIDE_CHARS)+textwrap.wrap(print_text(said_text(op)),WIDE_CHARS)
    return lines


def half_lines(op,mode):
    """every line a half-row step prints under its picture, whole"""
    if mode!='fit':return []
    return textwrap.wrap(step_text(op),HALF_CHARS)+textwrap.wrap(print_text(said_text(op)),HALF_CHARS)


def wide_geometry(op,mode):
    """(lines, picture height, tool-row baseline below the row's top, row height) of a full-width row"""
    lines=wide_lines(op,mode)
    tall=.117 if lines else .127          # (the pictures give the text its room above the tool row)
    bottom=.049+tall+len(lines)*WIDE_LINE
    base=max(BASELINE,bottom+TEXT_GAP+CHIP_UP) if mode=='fit' else BASELINE
    return lines,tall,base,max(PITCH,base+CHIP_DOWN+.005)


def half_geometry(op,mode):
    """(lines, picture height, tool-row baseline below the row's top, row height) of a half-row step"""
    lines=half_lines(op,mode)
    if mode!='fit' or not lines:return lines,.15,BASELINE,PITCH          # (a loading picture has no tool row; a step with no words keeps the whole picture)
    # (10 Dec) the picture gives each line of text its height, down to .10 of the page, and leaves TEXT_GAP above the tool row (the old .0115 a line left
    # one line of text touching the tool row); past that the row grows
    tall=max(.10,BASELINE-TEXT_GAP-CHIP_UP-.047-len(lines)*HALF_LINE)
    bottom=.047+tall+len(lines)*HALF_LINE
    base=max(BASELINE,bottom+TEXT_GAP+CHIP_UP)
    return lines,tall,base,max(PITCH,base+CHIP_DOWN+.005)


def row_geometry(entries):
    """(tool-row baseline, height) of a row: its tallest step decides both, so the two halves' tool rows line up"""
    if len(entries)==1 and not simple(entries[0][1],entries[0][2]):
        _,_,base,height=wide_geometry(entries[0][1],entries[0][2])
        return base,height
    shapes=[half_geometry(op,mode) for _,op,mode in entries]
    return max(s[2] for s in shapes),max(s[3] for s in shapes)


def chapter_rows(section):
    """the chapter's rows: two plain steps side by side, or one step with two pictures"""
    rows_=[];pending=None
    for entry in rows(section):
        if simple(entry[1],entry[2]):
            if pending:rows_.append([pending,entry]);pending=None
            else:pending=entry
        else:
            if pending:rows_.append([pending]);pending=None
            rows_.append([entry])
    if pending:rows_.append([pending])
    return rows_


def flow(sections):
    """(9 Dec) the step pages: chapters follow on the same page when two rows are still free (IKEA: no half-empty pages).
    (10 Dec) a page holds rows by their heights: a row whose text needs more lines is taller, so the page takes fewer.
    Each page is a list of (chapter number, section, row)."""
    pages=[];page=None;used=0.
    for ch,section in enumerate(sections,1):
        if page is None or PAGE_SPAN-used<2*PITCH-1e-9:
            page=[];pages.append(page);used=0.
        for row in chapter_rows(section):
            height=row_geometry(row)[1]
            if page and used+height>PAGE_SPAN+1e-9:
                page=[];pages.append(page);used=0.
            page.append((ch,section,row));used+=height
    return pages


def build_guides(plan,meshes,mesh_blob,directory):
    directory=Path(directory)
    directory.mkdir(exist_ok=True,parents=True)
    up_axis=plan.get('upAxis','Y')
    signature=hashlib.sha256(RENDER_SOURCE+up_axis.encode()+mesh_blob+json.dumps(plan.get('harness',{}),sort_keys=True).encode()+json.dumps({k:plan.get(k) for k in ('brand','title','design','labels','variants','hingeBodies','story','torqueNote','tools')},sort_keys=True).encode()).hexdigest()[:20]
    # (integration, 10 Dec; assembly-guide:F8) the one tools and supplies list (assembly8.tools_list, from sourcing8.TOOLS) on the pages after the contents: (text, style) lines
    tool_lines=[]
    for kind,title in (('tool','Tools'),('supply','Supplies'),('jig','Jigs and helpers')):
        rows=[r for r in plan.get('tools') or [] if r['kind']==kind]
        if not rows:continue
        tool_lines.append((title.upper(),'h'))
        for r in rows:
            head=r['item']+'   ·   '+r['have']+(('   ·   '+r['price']) if r['price'] else '')
            tool_lines.extend((x,'b') for x in textwrap.wrap(print_text(head),96))          # (10 Dec: whole, it was cut at two lines)
            body=(r['mpn']+(' ('+r['shop']+')' if r['shop'] else '')+': ' if r['mpn'] else '')+r['use']
            tool_lines.extend((x,'n') for x in textwrap.wrap(print_text(body),104))
        tool_lines.append(('','n'))
    tool_pages=[tool_lines[i:i+47] for i in range(0,len(tool_lines),47)]
    links={k:f'assembly-{k}-{signature}.pdf' for k in plan['variants']}
    from wiring_guide import meshes_of
    wiring=meshes_of(plan['story'])
    if wiring:meshes=dict(meshes,**{k:v for k,v in wiring.items() if k not in meshes})
    open_meshes=meshes
    if plan['hingeBodies']:
        from assembly_pose import posed_meshes
        open_meshes=posed_meshes(meshes,[dict(id=k,body=v) for k,v in plan['hingeBodies'].items()])
    from assembly_story import unpack_scene
    from io import BytesIO
    import base64
    images={}
    plan['story']['thumbnails']={}
    thumb_dir=directory.parent.parent/'cad/cache/guide-thumbnails'
    thumb_dir.mkdir(parents=True,exist_ok=True)
    pixel_size=(768,576)
    ghosts=set(plan.get('references') or ())          # (10 Dec) reference objects: drawn as ghosts
    def picture(fig,rect,op,frame,start=False,locator=False,pose=None,ids=None,thumb=False,framing='station',px=None):
        visible=ids if ids is not None else unpack_scene(plan['story'],op)
        pose=op.get('pose') if pose is None else pose
        size=px or (pixel_size if thumb or rect is None or rect[2]>.6 else CELL)
        key=hashlib.sha256(json.dumps([size,visible,op['ids'],op['context'],op.get('mechanismIds'),op.get('obstruction'),op['frame'],frame,op['camera'],op.get('arrows'),op.get('prepare'),op.get('ringLabels'),op.get('highlightRings'),op.get('preloadCarrier'),op.get('prepArrows'),op.get('benchPrep'),op.get('toolChecks'),op.get('offset'),op.get('waypoints'),op.get('inspectionOffset'),start,locator,pose,framing,op.get('showPacket',False),op.get('materialView',False),op.get('wiring'),op.get('colors'),op.get('offsets')],separators=(',',':')).encode()).digest()
        if key not in images:
            im=illustration(open_meshes if pose=='hingeOpen' else meshes,op,visible,frame,start,size,locator,up_axis,framing,ghosts)
            stream=BytesIO();im.save(stream,format='PNG');images[key]=stream.getvalue()
        im=Image.open(BytesIO(images[key]))
        if rect is not None:
            ax=fig.add_axes(rect);ax.imshow(im,interpolation='none');ax.axis('off')
        if thumb:
            token=key.hex()[:24];op['thumbnail']=token
            if token not in thumbnails:
                im.thumbnail((300,225));buf=BytesIO();im.save(buf,format='WEBP',quality=78)
                thumbnails[token]=base64.b64encode(buf.getvalue()).decode()

    for key,chapters in plan['variants'].items():
        dest=directory/links[key]
        sections=plan['story']['variants'][key]
        cards=[o for sec in sections for o in sec['ops']]
        thumb_file=thumb_dir/(dest.stem+'.json')
        if dest.exists() and thumb_file.exists():
            saved=json.loads(thumb_file.read_text())
            if len(cards)==len(saved['keys']):
                for card,ref in zip(cards,saved['keys']):card['thumbnail']=ref
                for card in cards:
                    if card.get('fixture'):card['fixturePage']=saved['fixturePage']
                plan['story']['thumbnails'].update(saved['images'])
                continue
        thumbnails={}

        with tempfile.NamedTemporaryFile(dir=directory,suffix='.pdf',delete=False) as handle:
            temp=Path(handle.name)
        try:
            with PdfPages(temp,metadata={'Title':plan['title']+' assembly · '+plan['labels'][key]}) as pdf:
                def sheet(section):
                    fig=plt.figure(figsize=(210/25.4,297/25.4))
                    fig.text(.055,.957,plan['brand']+'   /   '+plan['title'].upper(),size=10,fontproperties=TITLE_FONT)
                    fig.text(.945,.957,plan['labels'][key],ha='right',size=8,fontproperties=BODY_FONT)
                    fig.add_artist(Line2D([.055,.945],[.939,.939],transform=fig.transFigure,color=RULE,lw=.8))
                    fig.text(.055,.913,section.upper(),size=9.4,color=INK,fontproperties=MEDIUM_FONT)
                    fig.text(.055,.018,'ASSEMBLY   /   '+plan['design'],size=7,color=ACCENT,fontproperties=BODY_FONT)
                    fig.text(.945,.018,str(pdf.get_pagecount()+1),ha='right',size=8,fontproperties=MEDIUM_FONT)
                    return fig

                def icon(fig,x,y,kind):
                    # a 4 mm pictogram: hex key (L), spanner (ring and handle), torque (arc and arrow head)
                    k=.011
                    if kind=='hex':
                        fig.add_artist(Line2D([x,x,x+k*1.1],[y+k*.9,y,y],transform=fig.transFigure,color=INK,lw=1.6,solid_capstyle='round'))
                    elif kind=='spanner':          # (10 Dec: its handle ends just under the baseline; it reached 0.6 of an icon below it, into the rule under the row)
                        fig.add_artist(Line2D([x+k*.4,x+k*1.25],[y+k*.45,y-k*.12],transform=fig.transFigure,color=INK,lw=1.6,solid_capstyle='round'))
                        fig.add_artist(matplotlib.patches.Circle((x+k*.25,y+k*.68),k*.3,transform=fig.transFigure,fill=False,lw=1.3,color=INK))
                    elif kind=='screwdriver':          # (a handle and a long blade)
                        fig.add_artist(matplotlib.patches.FancyBboxPatch((x+k*.55,y+k*.55),k*.5,k*.5,boxstyle='round,pad=0,rounding_size=0.002',
                                                                         transform=fig.transFigure,fill=False,lw=1.3,color=INK))
                        fig.add_artist(Line2D([x+k*.55,x-k*.05],[y+k*.55,y-k*.05],transform=fig.transFigure,color=INK,lw=1.4,solid_capstyle='round'))
                    elif kind=='drop':          # (10 Dec) a drop: the thread locker a step names
                        fig.add_artist(matplotlib.patches.Polygon([[x+k*.5,y+k*1.05],[x+k*.15,y+k*.45],[x+k*.85,y+k*.45]],closed=True,transform=fig.transFigure,fill=True,lw=.8,color=INK))
                        fig.add_artist(matplotlib.patches.Circle((x+k*.5,y+k*.35),k*.36,transform=fig.transFigure,fill=True,lw=.8,color=INK))
                    elif kind=='mirror':
                        fig.add_artist(Line2D([x+k*.55,x+k*.55],[y-k*.1,y+k*1.0],transform=fig.transFigure,color=INK,lw=.9,ls=(0,(1.5,1.2))))
                        for side in (-1,1):
                            c=x+k*.55
                            fig.add_artist(matplotlib.patches.Polygon([[c+side*k*.12,y+k*.05],[c+side*k*.12,y+k*.85],[c+side*k*.62,y+k*.45]],
                                                                      closed=True,transform=fig.transFigure,fill=side<0,lw=1,color=INK))
                    else:
                        fig.add_artist(matplotlib.patches.Arc((x+k*.5,y+k*.3),k*1.1,k*1.1,theta1=20,theta2=300,transform=fig.transFigure,lw=1.3,color=INK))
                        fig.add_artist(Line2D([x+k*.95,x+k*1.08,x+k*.82],[y+k*.62,y+k*.42,y+k*.44],transform=fig.transFigure,color=INK,lw=1.3))

                def tool_row(fig,x,y,op,right=None):
                    # one icon row per step: the turning tool and size, the counterhold, the torque
                    items=[]
                    for t in op.get('toolChecks',[]):          # (a joint card: the screw's key and the nut's spanner)
                        if t.get('tool')=='long bit':          # (10 Dec) the long bit the torque tool drives: its size and length
                            items.append(('screwdriver',f"{t['hexMm']:g} × {t['bitLength']:g} mm"));continue
                        if t.get('hexMm'):items.append(('screwdriver' if t.get('tool')=='hex screwdriver' else 'hex' if t.get('tool') in ('hex bit','driver','bit ratchet') else 'spanner',f"{t['hexMm']:g} mm"))
                        if t.get('counterhold') and t.get('driverHexMm'):items.append(('hex',f"{t['driverHexMm']:g} mm"))
                    items=list(dict.fromkeys(items))[:3]
                    if op.get('torqueNm'):items.append(('torque',f"{op['torqueNm']:g} N·m"))
                    if op.get('locker'):items.append(('drop',op['locker']))          # (10 Dec) the thread locker this step needs
                    if op.get('mirrorIds'):items.append(('mirror','×2 mirrored'))
                    span=lambda rows:sum(.016+.012*len(t)+.012 for _,t in rows)
                    for kind_,short in (('drop',lambda t:t.split()[-1]),('mirror',lambda t:'×2')):          # (a full row keeps every chip in its own cell: shorter words)
                        if span(items)>(right or .425):items=[(k_,short(t) if k_==kind_ else t) for k_,t in items]
                    for kind,text in items:
                        icon(fig,x,y,kind);fig.text(x+.016,y,text,size=8.6,color=INK,fontproperties=MEDIUM_FONT,va='bottom');x+=.016+.012*len(text)+.012
                    return x          # (10 Dec: the agent's fastener and tool print whole with the step's text, said_text; they were shortened here)

                def images_for(fig,rects,op,mode):
                    left,right=rects;active=op.get('mechanismIds') or op['ids']
                    posed=open_meshes if op.get('pose')=='hingeOpen' else meshes
                    wide=op['wideFrame'];near=op['frame'];held=op.get('obstruction') or op.get('accessHold')
                    if mode=='load':
                        bench,tip_frame,head_frame=washer_views(op,posed)
                        station=[k for k in unpack_scene(plan['story'],op) if k not in active]
                        if station:
                            packet=dict(op,benchPrep=False,prepArrows=[],showPacket=True,
                                        prepare=[] if op.get('prepOffStation') else op['prepare'])
                            picture(fig,left,packet,wide,start=True,locator=True)
                            picture(fig,right,bench,tip_frame,start=True,ids=loaded_packet(op),framing='crop')
                            return 'Insertion point','Slide on in order'
                        picture(fig,left,bench,tip_frame,start=True,ids=loaded_packet(op),framing='crop')
                        picture(fig,right,dict(bench,ringLabels=[]),head_frame,ids=loaded_packet(op),framing='crop')
                        return 'Slide on in order','Against the head'
                    if mode=='overview':
                        base=op.get('baseIds') or op['context'] or op['ids']
                        if section.get('inspectionIds'):
                            sample=section['inspectionIds'][:3]
                            picture(fig,left,dict(op,ids=sample,context=[],camera=[42,22]),bounds_frame(posed,sample,10),ids=sample)
                            first='Parts to gather'
                        else:
                            picture(fig,left,dict(op,ids=[],context=base),bounds_frame(posed,base,8),ids=base)
                            first='Start here'
                        picture(fig,right,dict(op,materialView=True),near)
                        return first,'Assembled section'
                    # The viewer locator uses the very same station as the print. It is not a third print panel.
                    picture(fig,None,op,wide,locator=True,thumb=True)
                    if held:
                        picture(fig,left,op,wide,locator=True)
                        first=(op.get('fitEvidence') or [{}])[0]
                        if first.get('centre'):
                            c=np.asarray(first['centre']);frame=np.r_[c-14,c+14].tolist()
                            picture(fig,right,op,frame,ids=[first['moving'],first['obstacle']],framing='crop')
                        else:picture(fig,right,op,near,framing='joint')
                        return 'Location','Check clearance'
                    if op.get('poseClose'):
                        picture(fig,left,op,wide,pose='hingeOpen');picture(fig,right,op,near,pose='')
                        return 'Released','Locked'
                    if op.get('offset'):
                        loaded=dict(op,highlightRings=[r['id'] for r in op.get('prepare',[])],prepare=[],prepArrows=[],benchPrep=False)
                        if op.get('withdraw'):
                            picture(fig,left,loaded,wide,locator=True);picture(fig,right,loaded,near,start=True,framing='joint')
                            return 'Seated','Withdraw'
                        picture(fig,left,loaded,wide,start=True);picture(fig,right,loaded,near,framing='joint')
                        return ('Insert loaded fastener' if op.get('prepare') else 'Approach'),'Seated'
                    wiring=op.get('wiring') or {}
                    if wiring.get('kind')=='wire' and wiring.get('ends'):
                        picture(fig,left,op,near)
                        end=np.asarray(wiring['ends'][-1]['at'],float)
                        closeup=dict(op,ids=[wiring['wire']],context=[e['part'] for e in wiring['ends']],wiring=dict(wiring,closeup=True))
                        picture(fig,right,closeup,np.r_[end-12,end+12].tolist(),framing='crop')
                        kinds=wiring.get('terminations') or []
                        return 'Route','Termination'+(' · '+str(kinds[-1]) if kinds else '')
                    picture(fig,left,op,wide,locator=True)
                    checked=op.get('toolChecks')
                    picture(fig,right,op,near,framing='joint')
                    return 'Location','Tool access' if checked else 'Detail'

                def small_parts(op,detail):
                    # one position would print smaller than about a tenth of the picture: show it near, the rest in the inset
                    near,whole=detail
                    one=np.array(bounds_frame(open_meshes if op.get('pose')=='hingeOpen' else meshes,near['ids'],0)).reshape(2,3)
                    return float(np.linalg.norm(one[1]-one[0]))<.1*float(np.linalg.norm(whole))

                def heading(fig,x,top,label,name,width):
                    # (10 Dec) the step's whole name, never cut: smaller and wider lines until it fits in three (four at the smallest)
                    for scale,size in ((1.0,None),(1.25,8.2),(1.6,6.6),(2.0,5.4)):
                        lines=textwrap.wrap(print_text(name),int(width*scale))
                        if len(lines)<=(2 if size is None else 3):break
                    if size is None:size=min(11.5,20/max(1,len(lines)))
                    fig.text(x,top,label,size=11,color=ACCENT,fontproperties=MEDIUM_FONT,va='top')
                    fig.text(x+.075,top,'\n'.join(lines),va='top',size=size,fontproperties=TITLE_FONT)

                def wide_row(fig,ch,section,top,n,op,mode,base):
                    # a step that needs two pictures (an overview, a loaded washer stack, a hold, a hinge pose, a wire)
                    label=f'{ch}.{n}' if n else f'{ch:02}'
                    if n and op.get('prepare') and op.get('offset') and not (op.get('obstruction') or op.get('accessHold')):label+=('a' if mode=='load' else 'b')
                    if mode=='load':name=load_name(op)
                    elif mode=='overview':name=section['title']          # (chapters follow on: the overview opens each one)
                    else:name=step_name(op)
                    heading(fig,.055,top,label,name,70)
                    # (10 Dec) its hold and its whole text under the pictures (wide_geometry: the row grows by the lines it needs)
                    lines,tall,_,_=wide_geometry(op,mode)
                    rects=[(x,top-.045-tall,.435,tall) for x in (.055,.51)]
                    captions=images_for(fig,rects,op,mode)
                    for x,t in zip((.055,.51),captions):fig.text(x,top-.04,t.upper(),size=7.2,fontproperties=MEDIUM_FONT,color=ACCENT)
                    if lines:fig.text(.055,top-.049-tall,'\n'.join(lines),va='top',size=7.4,linespacing=1.15,fontproperties=BODY_FONT)
                    if mode=='fit':tool_row(fig,.055,top-base,op,.89)

                def single(fig,ch,top,x,n,op,mode='fit',base=BASELINE):
                    # a plain step in half a row: its number, its name, one picture with the arrow, and the tool row
                    words,tall,_,_=half_geometry(op,mode)          # (10 Dec) the step's whole text under the picture
                    rect=(x,top-.044-tall,.425,tall)
                    if words:fig.text(x,top-.047-tall,'\n'.join(words),va='top',size=6.9,linespacing=1.15,fontproperties=BODY_FONT)
                    if mode=='load':
                        heading(fig,x,top,f'{ch}.{n}a',load_name(op),34)
                        bench,tip_frame,_=washer_views(op,open_meshes if op.get('pose')=='hingeOpen' else meshes)
                        picture(fig,rect,bench,tip_frame,start=True,ids=loaded_packet(op),framing='crop')
                        return
                    heading(fig,x,top,f'{ch}.{n}'+('b' if op.get('prepare') and op.get('offset') else ''),step_name(op),34)
                    picture(fig,None,op,op['wideFrame'],locator=True,thumb=True)
                    detail=close_up(op)
                    if detail and small_parts(op,detail):
                        near,_=detail;others=set(op['ids'])-set(near['ids'])
                        visible=[k for k in unpack_scene(plan['story'],op) if k not in others]
                        picture(fig,rect,dict(near,highlightRings=[],prepare=[],prepArrows=[],benchPrep=False),op['frame'],start=True,framing='joint',ids=visible)
                        inset=(rect[0]+rect[2]*.66,rect[1]+rect[3]*.58,rect[2]*.34,rect[3]*.42)
                        picture(fig,inset,op,op['wideFrame'],locator=True,px=(330,210))          # (small pixels: its rings print large)
                        fig.add_artist(matplotlib.patches.Rectangle(inset[:2],inset[2],inset[3],transform=fig.transFigure,fill=False,lw=.6,color=RULE))
                    elif op.get('offset'):
                        picture(fig,rect,dict(op,highlightRings=[],prepare=[],prepArrows=[],benchPrep=False),op['frame'],start=True,framing='joint')
                    else:
                        picture(fig,rect,op,op['frame'],framing='joint')
                    tool_row(fig,x,top-base,op)

                steps=flow(sections)
                if len(sections)>1:
                    # Reserve the upper half of the first contents page for the assembled CAD model.
                    chunks=[sections[:11]]+[sections[i:i+30] for i in range(11,len(sections),30)]
                    starts=[]
                    for i in range(len(sections)):
                        starts.append(1+len(chunks)+len(tool_pages)+next(n for n,page in enumerate(steps) if any(ch==i+1 for ch,_,_ in page)))
                    shown=0
                    for index,chunk in enumerate(chunks):
                        fig=sheet('Contents')
                        fig.text(.055,.846,'Assembly guide',size=25,fontproperties=TITLE_FONT)
                        if index==0:
                            present={k for sec in sections for card in [sec['overview'],*sec['ops']]
                                     for k in unpack_scene(plan['story'],card) if k in meshes}
                            ids=sorted(present)
                            if ids:
                                frame=bounds_frame(meshes,ids,0)
                                span=max(np.array(frame[3:])-frame[:3])
                                frame=bounds_frame(meshes,ids,max(.05,.022*span))
                                cover=dict(mode='overview',ids=[],context=[],frame=frame,camera=[34,24],materialView=True)
                                picture(fig,[.055,.415,.89,.405],cover,frame,ids=ids)
                        if index==0 and plan.get('torqueNote'):          # (10 Dec) the thread condition every torque in the guide assumes
                            fig.text(.055,.398,textwrap.fill(print_text(plan['torqueNote']),120),size=6.8,va='center',linespacing=1.1,fontproperties=MEDIUM_FONT)
                        top=.376 if index==0 else .79
                        for j,sec in enumerate(chunk):
                            i=shown+j;y=top-.024*j
                            fig.text(.058,y,f'{i+1:02}',size=9,color=ACCENT,fontproperties=MEDIUM_FONT)
                            fig.text(.13,y,sec['title'],size=10,fontproperties=TITLE_FONT)
                            fig.text(.945,y,str(starts[i]),ha='right',size=9,fontproperties=BODY_FONT)
                        shown+=len(chunk)
                        pdf.savefig(fig);plt.close(fig)
                for index,page in enumerate(tool_pages):          # (10 Dec, assembly-guide:F8) the tools and supplies, before the first step
                    fig=sheet('Tools and supplies')
                    if index==0:
                        fig.text(.055,.846,'Tools and supplies',size=25,fontproperties=TITLE_FONT)
                        fig.text(.055,.812,textwrap.fill('Everything the build steps use, one list (the order pack\'s tools_and_supplies.csv, read on each shop\'s page on 10 Dec 2026, prices with VAT). '
                                                         'A tool says "to buy unless you have one"; a supply that is an order line names it.',118),size=6.8,va='top',linespacing=1.1,fontproperties=MEDIUM_FONT)
                    y0=.77 if index==0 else .86
                    for j,(line,style) in enumerate(page):
                        fig.text(.055,y0-j*.0158,line,size=9.2 if style=='h' else 7.6,fontproperties=TITLE_FONT if style=='h' else MEDIUM_FONT if style=='b' else BODY_FONT)
                    pdf.savefig(fig);plt.close(fig)

                for page_rows in steps:
                    ch,section,_=page_rows[0]
                    fig=sheet(f"{ch:02}   {section['title']}")
                    top=.886
                    for row,(ch,section,entries) in enumerate(page_rows):
                        base,height=row_geometry(entries)          # (10 Dec) a row as tall as its text needs
                        if row and entries[0][2]=='overview':          # (a chapter starting under another: a heavier rule, below the row above's tool row)
                            fig.add_artist(Line2D([.055,.945],[top+.0025]*2,transform=fig.transFigure,color=INK,lw=1.2))
                        if len(entries)==1 and not simple(entries[0][1],entries[0][2]):
                            wide_row(fig,ch,section,top,*entries[0],base)
                        else:
                            for column,(n,op,mode) in enumerate(entries):
                                single(fig,ch,top,.055+.4625*column,n,op,mode,base)
                        if row<len(page_rows)-1 and page_rows[row+1][2][0][2]!='overview':
                            fig.add_artist(Line2D([.055,.945],[top-height+.0025]*2,transform=fig.transFigure,color=RULE,lw=.7))
                        top-=height
                    pdf.savefig(fig);plt.close(fig)

                # Manufacturing and torque references belong after the illustrated sequence.
                reference=[];printed=set()
                for ch,chapter in enumerate(chapters,1):
                    notes=[plain(note) for note in chapter['detail'] if note not in printed]
                    printed.update(chapter['detail'])
                    if notes:reference.append((f"{ch:02}   {chapter['title']}",notes))
                lines=[]
                for title,notes in reference:
                    lines.append((title,True))
                    for note in notes:lines.extend((x,False) for x in textwrap.wrap(note,85))
                    lines.append(('',False))
                for start in range(0,len(lines),49):
                    fig=sheet('Workshop reference')
                    for j,(line,bold) in enumerate(lines[start:start+49]):
                        fig.text(.055,.86-j*.0165,line,size=9.2 if bold else 8.3,fontproperties=TITLE_FONT if bold else BODY_FONT)
                    pdf.savefig(fig);plt.close(fig)
                fixture_page=None
                for card in cards:
                    if card.get('fixture'):
                        fixture_page=pdf.get_pagecount()+1;card['fixturePage']=fixture_page
                        fixture_sheets(pdf,card['fixture'],plan['title'])
            temp.replace(dest)
            saved={'keys':[c['thumbnail'] for c in cards],'images':thumbnails,'fixturePage':fixture_page}
            with tempfile.NamedTemporaryFile(dir=thumb_dir,mode='w',delete=False) as out:
                json.dump(saved,out);tmp_thumb=Path(out.name)
            tmp_thumb.replace(thumb_file)
            plan['story']['thumbnails'].update(thumbnails)
        finally: temp.unlink(missing_ok=True)
        print('Assembly PDF:',dest,flush=True)
    # (integration, 10 Dec; order review assembly-guide:F12) only this build's four guides stay in the folder: older signatures go, and a killed run's temp PDF (older than 10 min)
    import time
    keep=set(links.values())
    for old in directory.glob('assembly-*.pdf'):
        if old.name not in keep:old.unlink(missing_ok=True)
    for stale in directory.glob('tmp*.pdf'):
        if time.time()-stale.stat().st_mtime>600:stale.unlink(missing_ok=True)
    return links
