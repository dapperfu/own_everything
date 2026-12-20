"""Generate a revision-pinned drawing in local component coordinates."""
import hashlib
import json
import re
from pathlib import Path
import sys
import tempfile

import cad_history as cad
import kernel_log
import projects as P
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'page'))
from part_drawing import write_drawing,n
from feature_cad import placed_solid, apply_feature
import feature_schema as schema
from conical_relief import finished_cone
from blank_topology import cut_blank, profile_centres
from decimal import Decimal
from drawing_notes import public_notes
import shop_note_review
import fdm_recipe
from print_beds import is_additive


def dimension_limit(mm):
    return format(Decimal(str(mm)).normalize(), "f")


def laser_blank(kernel, authored):
    """Build the toolpath blank from stock and all active through-cuts. Face finishing follows cutting."""
    import cadquery as cq
    features=kernel['features']
    blank=cut_blank(features,authored)
    if blank is None:return None
    return blank_section(blank)


def blank_section(blank):
    import cadquery as cq
    box=blank.BoundingBox()
    mid=(box.zmin+box.zmax)/2
    return cq.Workplane('XY').newObject([blank.clean()]).section(mid).translate((0,0,-mid))


def shop_labels(specs):
    """Keep the chosen fabricator separate from references in the drawing limits."""
    from manufacturers import directory
    selected=specs.get('supplier')
    if not selected:
        return {}
    providers=directory()
    names={shop['id']:shop['name'] for shop in providers}
    tolerance=specs.get('tolerance','')
    referenced=[]
    for key,name in names.items():
        if key==selected:
            continue
        aliases={key,name,name.split(' · ')[0]}
        if any(re.search(r'(?<!\w)'+re.escape(alias)+r'(?!\w)',tolerance,re.IGNORECASE) for alias in aliases):
            referenced.append(name)
    return dict(fabricator=names.get(selected,selected),toleranceReferences=', '.join(referenced))


def model_family(parts,key):
    """Count active physical occurrences of the same native master in this revision."""
    master=parts[key].get('instanceOf') or key
    count=sum(1 for identifier,part in parts.items()
              if part.get('tip') and (part.get('instanceOf') or identifier)==master)
    return dict(familyId=master,modelQuantity=count)


def face_name(normal):
    """+X ... -Z for a component axis, otherwise the unit vector."""
    for name,axis in schema.AXES.items():
        if sum(a*b for a,b in zip(normal,axis))>1-1e-9:return name.replace('-','−')
    return '('+', '.join(n(round(v,4)) for v in normal)+')'


def located(point,normal,box):
    """The view that shows an axis end-on, with the position from that view's lower-left limits."""
    axis=[abs(v) for v in normal]
    if axis[2]>1-1e-9:return 'A',point[0]-box.xmin,point[1]-box.ymin
    if axis[0]>1-1e-9:return 'B',box.zmax-point[2],point[1]-box.ymin
    if axis[1]>1-1e-9:return 'C',point[0]-box.xmin,box.zmax-point[2]
    return None


def mark_text(mark,raw):
    """Feature schedule wording for a located hole, boss, counterbore or countersink."""
    face=face_name(mark['normal']);kind=mark['kind'];size='Ø'+n(mark['diameter'])
    if kind=='hole':
        axis=face_name([abs(v) for v in mark['normal']]).lstrip('+')
        if mark.get('depth') is None:text=size+' through · axis '+axis
        else:text=size+' × '+n(mark['depth'])+' deep · from the '+face+' face'
        if mark.get('thread'):text=mark['thread']+' thread · tap drill '+text
        limits=cad.diameter_limits(raw,mark['diameter']) if raw.get('type')=='hole' else None
        if limits:text+=f" · {limits['operation']} Ø{dimension_limit(limits['minimumMm'])}–{dimension_limit(limits['maximumMm'])} mm"
        return text
    if kind=='boss':return 'Boss '+size+' × '+n(mark['height'])+' high · '+face+' face'
    if kind=='counterbore':return 'Counterbore '+size+' × '+n(mark['depth'])+' deep · '+face+' face'
    return '90° countersink '+size+' · tool depth '+n(mark['depth'])+' · '+face+' face'


def point_text(p):
    return '('+', '.join(n(round(v,4)) for v in p)+')'


def selector_text(selector,authored):
    if 'feature' in selector:
        return ('rim of ' if selector.get('rim') else 'edges of ')+authored[selector['feature']]['id']
    if 'face' in selector:
        face=face_name(schema.AXES[selector['face']] if isinstance(selector['face'],str) else selector['face'])
        return face+' face'+(' near '+point_text(selector['near']) if 'near' in selector else '')
    if 'near' in selector:return 'edge nearest '+point_text(selector['near'])
    if 'parallel' in selector:return 'edges along '+face_name(selector['parallel']).lstrip('+')
    return 'circular edges Ø'+n(selector['diameter'])


def placed_rows(features,notes,sketches,meta,raw,feature,history,i,authored,box,shape,key):
    """Schedule rows and notes for a feature placed on any face or axis, read from what the kernel built."""
    entry=history[i];kind=feature['type'];a=feature['args'];info=entry.get('info',{});fid=raw['id']
    def add(mark,suffix=''):
        where=located(mark['point'],mark['normal'],box)
        text=mark_text(mark,raw)+suffix
        if where:features.append((len(features)+1,*where,text))
        else:features.append((len(features)+1,'3D',mark['point'][0]-box.xmin,mark['point'][1]-box.ymin,
                              text+' · axis point '+point_text(mark['point'])+' in the STEP frame'))
    if kind in ('linear_pattern','circular_pattern','mirror') and 'of' in info:
        sources=', '.join(authored[s]['id'] for s in info['of'])
        if kind=='linear_pattern':
            notes.append(f"{fid} · linear pattern of {sources}: {info['count']} × {n(info['spacing'])} mm along {face_name(info['direction'])}")
            label=lambda k:f" · {fid} {k}/{info['count']}"
        elif kind=='circular_pattern':
            notes.append(f"{fid} · circular pattern of {sources}: {info['count']} × {n(info['angle'])}° about the axis through "
                         f"{point_text(info['axis']['origin'])} along {face_name(info['axis']['direction'])}")
            label=lambda k:f" · {fid} {k}/{info['count']}"
        else:
            notes.append(f"{fid} · mirror image of {sources} in the plane through {point_text(info['plane']['origin'])} normal {face_name(info['plane']['normal'])}")
            label=lambda k:f' · {fid} mirror image'
        for made in entry['items']:
            if made['mark']:add(made['mark'],label(made['mark'].get('instance',2)))
        return
    for made in entry['items']:
        if made['mark']:add(made['mark'])
    if kind in ('pad','pocket'):
        plane=f"x along {face_name(info['x'])}, y along {face_name(info['y'])}, normal {face_name(info['normal'])}"
        depth=a['height'] if kind=='pad' else a['depth']
        notes.append(f"Sketch {kind} {fid}: {n(depth)} mm {'out of' if kind=='pad' else 'into'} the face through {point_text(info['origin'])} "
                     f"({plane}); use the embedded {key}-{fid}-sketch.dxf at 1:1 in those plane coordinates.")
        sketches.append((fid,a['rings']))
    elif kind=='revolve':
        meta['turned'].append(dict(id=fid,rings=a['rings'],axis=info['axis'],origin=info['origin'],angle=info['angle'],cut=feature.get('op')=='cut'))
        notes.append(f"{fid} · {'revolved cut' if feature.get('op')=='cut' else 'revolved profile'} about {face_name(info['axis'])}: diameters and lengths on its TURNED PROFILE sheet")
    elif kind=='sweep':
        section=('Ø'+n(a['diameter'])+(' with bore Ø'+n(a['innerDiameter']) if a.get('innerDiameter') else '')) if 'diameter' in a else 'profile section'
        bend=f", bends R{n(a['bendRadius'])}" if a.get('bendRadius') else ', sharp corners'
        notes.append(f"{fid} · {'swept cut' if feature.get('op')=='cut' else 'swept'} {section} along the path "+' → '.join(point_text(p) for p in feature['path'][:12])+bend+' (STEP frame, mm)')
    elif kind=='shell':
        opened=', '.join(selector_text(s,authored) for s in feature['faces']) or 'none (closed hollow)'
        notes.append(f"{fid} · shell: {n(a['thickness'])} mm walls inside the outer surface; open faces: {opened}")
    elif kind=='combine':
        tool=feature['tool']
        if 'part' in tool:body='component '+tool['part']+' in its assembly position'
        else:body=tool['shape']+' '+' × '.join(n(a[k]) for k in sorted(schema.TOOL_SHAPES[tool['shape']]))+f" at {point_text(info['origin'])} along {face_name(info['normal'])}"
        notes.append(f"{fid} · {feature['op']} with {body}")
    elif kind=='script':
        notes.append(f"{fid} · CadQuery script feature run in the sandbox; parameters in the PARAMETERS schedule; bores and round bosses located from the solid")
        for name,value in a.items():meta['parameters'].append((name,'','',n(value),fid+' · mm'))
        from solid_dimensions import cylinders
        for c in cylinders(entry['items'][0]['tool']):   # the script's own solid; later features have their own rows
            axis=list(c['axis']);start=list(c['start'])
            text=('Bore Ø' if c['bore'] else 'Round boss Ø')+n(2*c['radius'])+' × '+n(c['length'])+' long · axis '+face_name(axis).lstrip('+')
            where=located(start,axis,box)
            if where:features.append((len(features)+1,*where,text+' · recognized from the solid'))
            else:features.append((len(features)+1,'3D',start[0]-box.xmin,start[1]-box.ymin,text+' · starts at '+point_text(start)))
    elif kind in ('fillet','chamfer'):
        size=('R'+n(a['size'])) if kind=='fillet' else n(a['size'])+' × 45°'
        notes.append(f"{fid} · {kind} {size} on {entry.get('edges',0)} edges: "+'; '.join(selector_text(s,authored) for s in feature['edges']))
    if kind in ('block','cylinder','profile') and i==0 and 'plane' in feature:
        notes.append(f"{fid} · base {kind} on the plane through {point_text(info['origin'])} normal {face_name(info['normal'])}")


@kernel_log.watched('drawing',project='pid',revision='revision',part='key')
def drawing(db,pid,revision,key):
    rid,doc=cad.rev(db,pid,revision);part=doc['parts'].get(key)
    if not part:raise ValueError('Component unavailable for this revision.')
    import project_rules
    if pid!=cad.P.BOARD and project_rules.role(part)=='reference':          # (10 Dec) never made: no drawing, STEP or DXF of it, so none can be quoted
        raise ValueError(key+' is a reference object (fit and clearance only): it has no drawing, STEP or DXF and is never quoted.')
    if not part.get('tip') or not part.get('features'):
        raise ValueError('This revision has no editable solid. Use its published supplier or fabrication drawing.')
    kernel=cad.resolve(doc['parts'],[key])[key];kernel['frame']=cad.IDENTITY
    kernel_log.note(component=kernel)
    solid=None;cone_mouth={};pad_planes={};history=[]
    for i,feature in enumerate(kernel['features'][:kernel['tip']]):
        legacy=not schema.is_new(feature)
        if legacy and feature['type']=='countersink':
            extent=solid.BoundingBox()
            cone_mouth[i]=extent.zmax if feature['args'].get('top',True) else extent.zmin
        if legacy and feature['type']=='pad':
            extent=solid.BoundingBox()
            pad_planes[i]=extent.zmax if feature['args']['top'] else extent.zmin
        solid=apply_feature(solid,feature,history)
    shape=placed_solid(solid,kernel['frame']);box=shape.BoundingBox()
    specs=part.get('manufacturing',{});required=[v for v in ('material','process','tolerance','finish') if not specs.get(v)]
    specs={k:v for k,v in specs.items() if v and k!='provenance'}
    actor=db.execute("SELECT actor FROM cad_revision WHERE project=? AND id=?",(pid,rid)).fetchone()[0]
    labels=shop_labels(specs)
    meta=dict(specs,**labels,**model_family(doc['parts'],key),featureTree=True,creator=actor,id=key,name=part['name'],project=P.project(db,pid)['name'],revision=f'r{rid}',
              status='Review required · '+', '.join(required) if required else 'Design dimensions · verify release with drawing owner')
    stale=shop_note_review.stale_notes(db,pid,rid,doc['parts']).get(key,[])
    notes=[val for i,val in enumerate(specs.get('notes',[]),1) if i not in stale]
    if specs.get('hold'):notes.insert(0,specs['hold'])
    if stale:
        message=shop_note_review.explanation(stale)
        meta['hold']=message
        notes.insert(0,message)
    notes=public_notes(db,pid,notes);features=[]
    if specs.get('print'):
        notes=fdm_recipe.drawing_notes(notes,specs['print'])
    additive=is_additive(specs.get('process','')) or bool(specs.get('print'))
    if additive:meta['cutStage']='additive'
    stock=kernel['features'][0];a=stock['args']
    solid_label='Base solid' if additive else 'Stock'
    along=''
    if schema.is_new(stock) and 'normal' in history[0].get('info',{}):
        along=' · axis '+face_name(history[0]['info']['normal'])
    if stock['type']=='cylinder':
        if not along:meta['viewOrigins']={'A':(-box.xmin,-box.ymin)}
        notes.append(solid_label+' Ø'+n(a['diameter'])+' × '+n(a['height'])+' mm'+along)
    elif stock['type']=='block':notes.append(solid_label+' '+ ' × '.join(n(a[k]) for k in ('width','depth','height'))+' mm'+along)
    authored=part['features'][:kernel['tip']]
    resolved=kernel['features'][:kernel['tip']]
    cuts=cad.laser_cuts(resolved,authored)
    if cuts is not None:
        topology=part.get('fabricationMetrics',{})
        if topology.get('version')!=cad.CUT_TOPOLOGY_VERSION:
            from blank_topology import setup
            topology=setup(resolved)
        cut_info=iter(zip(topology['cuts'],topology.get('finishedCuts',topology['cuts'])))
    else:
        cut_info=iter(())
    sketches=[];meta['turned']=[];meta['parameters']=[]
    for i,(raw,feature) in enumerate(zip(authored,resolved)):
        kind=feature['type'];a=feature['args']
        if schema.is_new(feature):
            placed_rows(features,notes,sketches,meta,raw,feature,history,i,authored,box,shape,key)
            continue
        if kind in ('hole','countersink'):
            label=raw.get('label','')
            op='Ø'+n(a['diameter'])+' through'
            if kind=='countersink':
                cone=finished_cone(shape,a,cone_mouth[i])
                side='front' if a.get('top',True) else 'back'
                if cone is None:
                    notes.append(f"{raw['id']} · no conical surface remains in the finished solid.")
                    continue
                if cone['kind']=='seat':
                    op='90° countersink Ø'+n(a['diameter'])+' · tool depth '+n(a['depth'])+' · '+side
                else:
                    kinds={'edge':'Partial conical edge relief','interrupted':'Interrupted conical relief',
                           'recess':'Conical recess Ø'+n(cone['diameter'])}
                    op=f"{kinds[cone['kind']]} · 90° · axial extent {n(cone['height'])} · {side}"
                    op+=' · reference cone Ø'+n(a['diameter'])+' × '+n(a['depth'])
                    wx,wy,_=cone['witness']
                    meta.setdefault('featureLeaders',{})[len(features)+1]=(wx-box.xmin,wy-box.ymin)
            elif label.startswith('tap') and label[3:].isdigit():op+=' · tap M'+label[3:]+' through'
            limits=cad.diameter_limits(raw,a['diameter'])
            if limits:
                if 'pilotDiameterMm' in limits:
                    op='Pre-cut Ø'+dimension_limit(limits['pilotDiameterMm'])+' through'
                op+=f" · {limits['operation']} Ø{dimension_limit(limits['minimumMm'])}–{dimension_limit(limits['maximumMm'])} mm"
            if kind=='hole':
                cut,final=next(cut_info,(None,None))
                if final and final['kind']!='bore':
                    labels={'perimeter':'Open perimeter','cutout':'Internal cutout','subsumed':'No remaining circular edge'}
                    op=labels[final['kind']]
                    if final['kind']!='subsumed':
                        op+=' R'+n(final['radiusMm'])
                    if 'throatMm' in final:
                        op+=' · throat '+n(final['throatMm'])+' mm'
                    if limits:
                        op+=' · REVIEW: finished bore is open'
                if cut and limits and 'pilotDiameterMm' in limits and cut['kind']!='bore':
                    op+=' · pre-cut pilot is open'
            features.append((len(features)+1,'A',a['x']-box.xmin,a['y']-box.ymin,op))
        if kind=='pad':
            origin=pad_planes[i];end=origin+(a['height'] if a['top'] else -a['height'])
            notes.append(f"Sketch pad {raw['id']}: Z{n(origin)} to Z{n(end)} mm in the STEP frame; use the embedded {key}-{raw['id']}-pad-sketch.dxf at 1:1 for its XY contour.")
        if kind in ('boss','counterbore'):
            side='+Z' if a['top'] else '−Z'
            if kind=='boss':
                op='Boss Ø'+n(a['diameter'])+' × '+n(a['height'])+' high · '+side+' face'
            else:
                op='Counterbore Ø'+n(a['diameter'])+' × '+n(a['depth'])+' deep · '+side+' face'
            features.append((len(features)+1,'A',a['x']-box.xmin,a['y']-box.ymin,op))
        if kind in ('fillet','chamfer'):
            # CAD editing face names refer to the component's STEP frame.
            face={'top':'+Z','bottom':'−Z','right':'+X','left':'−X','back':'+Y','front':'−Y'}[a['face']]
            notes.append(f"{raw['id']} · {face} face edges in the STEP frame · "+('R'+n(a['size']) if kind=='fillet' else n(a['size'])+' × 45°'))
    inputs=[Path(__file__),Path(cad.__file__),ROOT/'work/feature_schema.py',ROOT/'work/cad_script.py',ROOT/'work/manufacturers.py',ROOT/'page/part_drawing.py',ROOT/'page/cut_profile.py',ROOT/'page/profile_sheet.py',ROOT/'page/channel_sheet.py',ROOT/'page/solid_dimensions.py',ROOT/'work/feature_cad.py',ROOT/'work/blank_topology.py',ROOT/'work/conical_relief.py',ROOT/'work/drawing_notes.py',ROOT/'work/print_beds.py',Path(fdm_recipe.__file__),Path(shop_note_review.__file__)]
    import cad_engine          # (its STEP, DXF and views come from the kernel: another engine draws it again)
    sig=hashlib.sha256(b''.join(p.read_bytes() for p in inputs)+cad.encode(labels)+cad_engine.local_stamp().encode()).hexdigest()[:16]
    path=P.ROOT/'guides'/pid/str(rid)/sig/(key+'.pdf');path.parent.mkdir(parents=True,exist_ok=True)
    with P.guide_lock(path):
        if not path.exists():
            with tempfile.TemporaryDirectory() as folder:
                profile=None
                from manufacturers import route
                if not additive and route(specs.get('process',''))=='laser':
                    import cadquery as cq
                    blank=cut_blank(resolved,authored)
                    if blank is None:
                        notes.append('Laser blank requires process planning. Confirm the pre-cut profile and any pilot sizes before fabrication.')
                    else:
                        section=blank_section(blank)
                        cut_centres=[(f['args']['x'],f['args']['y'],f.get('cutDiameterMm',f['args']['diameter'])) for f in (cuts or [])]
                        for item in profile_centres(blank):
                            x,y,r=item['x'],item['y'],item['radiusMm']
                            if any(abs(x-cx)<1e-5 and abs(y-cy)<1e-5 and abs(2*r-diameter)<1e-5 for cx,cy,diameter in cut_centres):continue
                            if item['kind']=='bore':op='Ø'+n(2*r)+' through'
                            else:
                                radius='R'+n(r)
                                op='Open perimeter '+('('+radius+')' if item['reference'] else radius)+' · throat '+n(item['throatMm'])+' mm'
                            features.append((len(features)+1,'A',x-box.xmin,y-box.ymin,op))
                        profile=Path(folder)/(key+'-laser-cut.dxf')
                        cq.exporters.export(section,str(profile))
                        meta['cutStage']='laser'
                        notes.append('Laser cut the embedded 1:1 DXF in millimetres. Apply face finishing operations from the feature schedule.')
                elif stock['type']=='profile':
                    import cadquery as cq
                    blank=apply_feature(None,stock)
                    section=blank_section(blank)
                    profile=Path(folder)/(key+'-base-profile.dxf')
                    cq.exporters.export(section,str(profile))
                    if additive:
                        notes.append('Nominal profile extrusion '+n(stock['args']['height'])+' mm. Print the finished solid.')
                    else:
                        notes.append('Base profile thickness '+n(stock['args']['height'])+' mm before the holes and edge features.')
                pad_sketches=[]
                for i in pad_planes:
                    import cadquery as cq
                    a=resolved[i]['args']
                    sketch=apply_feature(None,dict(type='profile',args=dict(rings=a['rings'],height=a['height'])))
                    sheet=Path(folder)/(key+'-'+authored[i]['id']+'-pad-sketch.dxf')
                    cq.exporters.export(blank_section(sketch),str(sheet))
                    pad_sketches.append(sheet)
                for name,rings in sketches:
                    import cadquery as cq
                    # The contour in its own plane coordinates (x, y as noted on the drawing).
                    sketch=apply_feature(None,dict(type='profile',args=dict(rings=rings,height=1)))
                    sheet=Path(folder)/(key+'-'+name+'-sketch.dxf')
                    cq.exporters.export(blank_section(sketch),str(sheet))
                    pad_sketches.append(sheet)
                write_drawing(path,shape,meta,features,notes,profile,extra=pad_sketches)
    return path


if __name__=='__main__':
    with P.database() as db:print(drawing(db,sys.argv[1],int(sys.argv[2]),sys.argv[3]))
