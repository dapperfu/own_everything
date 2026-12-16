"""Shop views and exact contour registers derived from the same planar cut file."""
import csv
import math
import textwrap

import ezdxf
import numpy as np
from matplotlib.collections import LineCollection
from shapely import affinity
from shapely.geometry import LineString, Point
from shapely.ops import polygonize

from cut_profile import drawing_entities, elements, definition, open_slots
from part_drawing import DIM, DIM_LW, INK, THIN, WIDE, nominal, overall, schedule, sheet
from matplotlib import pyplot as plt


class CutLayout:
    def __init__(self,file):
        from ezdxf.path import make_path
        self.file=file
        model=list(drawing_entities(ezdxf.readfile(file).modelspace()))
        self.edges=list(elements(model))
        if not self.edges:raise ValueError(f'No cut geometry in {file.name}')
        self.paths=[e.xy for e in self.edges]
        cloud=np.concatenate(self.paths)
        self.lo=cloud.min(axis=0);self.hi=cloud.max(axis=0)
        self.slots=sorted(open_slots(self.edges),key=lambda s:-s[4])
        rings=list(polygonize(LineString(np.round(e.xy,5)) for e in self.edges))
        material=max(rings,key=lambda r:r.area) if rings else None
        self.outer=material.exterior if material is not None else None
        from channel_sheet import repeated_flat_ends
        self.channels=repeated_flat_ends(material,self.edges)
        self.bends=[];self.labels=[]
        for e in model:
            if e.dxftype()=='TEXT' and e.dxf.layer.upper()=='NOTES':
                pt=e.dxf.insert;self.labels.append((pt.x,pt.y,e.dxf.text))
            elif e.dxf.layer.upper().startswith('BEND') and e.dxftype()!='TEXT':
                self.bends.append(np.array([(p.x,p.y) for p in make_path(e).flattening(.035)]))

    def face_features(self,shape,features):
        """Overlay machining callouts only after registering the front silhouette and all hole centres."""
        if self.outer is None or self.bends or not 0<len(features)<=6 or any(f[1]!='A' for f in features):return []
        box=shape.BoundingBox()
        if max(abs((self.hi-self.lo)-[box.xlen,box.ylen]))>.06:return []
        shift=self.lo-np.array([box.xmin,box.ymin])
        centers={kind:[np.array(e.center) for e in self.edges if e.kind==kind] for kind in ('ARC','CIRCLE')}
        for _,_,x,y,op in features:
            kind='ARC' if op.startswith(('Open perimeter ','Internal cutout R')) else 'CIRCLE'
            if not any(np.linalg.norm(self.lo+[x,y]-center)<.03 for center in centers[kind]):
                return []
        for face in shape.Faces():
            if face.geomType()!='PLANE' or abs(face.normalAt().z)<.99999:continue
            wire=face.outerWire();points,_=wire.sample(.015)
            if len(points)<3:continue
            xy=[(p.x,p.y) for p in points];line=LineString([*xy,xy[0]])
            if self.outer.hausdorff_distance(affinity.translate(line,*shift))<.08:
                return features
        return []

    def records(self,number):
        return [(i,e.kind,number((e.center or e.start)[0]),number((e.center or e.start)[1]),definition(e,number))
                for i,e in enumerate(self.edges,1)]


def full_view(ax,layout,rect,highlight=(),grey=False):
    """Fit the entire part to a paper rectangle, optionally indicating specific source edges."""
    x,y,w,h=rect
    span=np.maximum(layout.hi-layout.lo,1e-8)
    k=min(w/span[0],h/span[1]);origin=np.array([x+w/2,y+h/2])-(layout.lo+layout.hi)*k/2
    ax.add_collection(LineCollection([origin+k*p for p in layout.paths],colors='#899499' if grey else '#172126',linewidths=THIN if grey else WIDE))
    if highlight:ax.add_collection(LineCollection([origin+k*e.xy for e in highlight],colors='#172126',linewidths=WIDE))
    return origin,k


def label(ax,point,text,shift):
    ax.annotate(text,point,xytext=point+shift,fontsize=8,ha='center',va='center',
                bbox=dict(facecolor='white',edgecolor='none',pad=.4),
                arrowprops=dict(arrowstyle='-',lw=DIM_LW,color=DIM,shrinkB=1))


def clockwise(point):
    point=np.asarray(point)
    return np.stack((point[...,1],-point[...,0]),axis=-1)


def landscape_blank(source):
    """Fit tall cut blanks sideways on paper while preserving their native DXF frame."""
    from copy import copy
    from dataclasses import replace
    width,height=np.maximum(source.hi-source.lo,1e-8)
    gain=min(296/height,88/width)/min(296/width,88/height)
    if gain<1.6 or source.slots or source.bends:
        return source
    view=copy(source)
    view.paths=[clockwise(path) for path in source.paths]
    points=clockwise(np.array((source.lo,source.hi)))
    view.lo=points.min(axis=0);view.hi=points.max(axis=0)
    view.edges=[replace(e,xy=path,start=tuple(clockwise(e.start)),end=tuple(clockwise(e.end)),
                        center=tuple(clockwise(e.center)) if e.center else ())
                for e,path in zip(source.edges,view.paths)]
    if source.outer is not None:view.outer=affinity.rotate(source.outer,-90,origin=(0,0))
    return view


def cover(pdf,meta,layout,shape,features,confirmations):
    additive=meta.get('cutStage')=='additive'
    # A base or laser blank cannot locate a relief on the finished conical surface.
    registered=[] if meta.get('featureLeaders') else layout.face_features(shape,features)
    title='DEVELOPED BLANK' if layout.bends else ('BASE PROFILE' if meta.get('featureTree') and meta.get('cutStage')!='laser' else 'CUT PROFILE')
    fig,ax=sheet(pdf,meta,title,len(pdf.figures)+1,'NTS')
    # File identification and inherited tolerances belong to the same cutting setup.
    ax.plot([28,399],[249,249],lw=.55,color=INK)
    outline='STOCK OUTLINE' if title=='BASE PROFILE' else 'CUT FILE'
    ax.text(29,266,('REFERENCE OUTLINE' if additive else outline)+'  ·  mm',fontsize=8,weight='bold')
    ax.text(29,257,layout.file.name,fontsize=9)
    if meta.get('fabricator'):
        ax.text(29,251,'SELECTED FABRICATOR  ·  '+meta['fabricator'],fontsize=8,va='bottom')
    limits='DRAWING TOLERANCES' if meta.get('fabricator') else 'TOLERANCES'
    if meta.get('toleranceReferences'):
        limits+='  ·  SHOP REFERENCE IN SPECIFICATION'
    ax.text(210,266,limits,fontsize=8,weight='bold')
    ax.text(210,259,'\n'.join(textwrap.wrap(meta.get('tolerance') or 'See requirements sheet.',83)),fontsize=8,va='top')
    source=layout
    layout=landscape_blank(source)
    turned=layout is not source
    lower=142 if registered and layout.slots else 133
    origin,k=full_view(ax,layout,(63,lower,296,221-lower))
    at=lambda pt:origin+k*np.asarray(pt)
    lo,hi=layout.lo,layout.hi
    small,big=at(lo),at(hi)
    if turned:
        datum=at(clockwise(source.lo))
        ax.plot(*datum,'+',color=DIM,mew=DIM_LW,ms=5)
        ax.text(*(datum+[-2,3]),'0,0',ha='right',va='bottom',fontsize=8)
        ax.text(29,237,'PROFILE AXES',fontsize=7.5,weight='bold')
        for end,text,offset in [((43,228),'+Y',(2,-.8)),((32,217),'+X',(-3,-4))]:
            ax.annotate('',end,(32,228),arrowprops=dict(arrowstyle='-|>',lw=DIM_LW,color=DIM,shrinkA=0,shrinkB=0))
            ax.text(end[0]+offset[0],end[1]+offset[1],text,fontsize=8)
    # Overall and subordinate dimensions use separate dimension lines.
    def horizontal(a,b,y,value):
        x1,x2=at(a),at(b)
        for q in (x1,x2):
            sign=1 if y>=q[1] else -1
            ax.plot([q[0],q[0]],[q[1]+sign,y+sign*1.5],color=DIM,lw=DIM_LW)
        arrows(ax,(x1[0],y),(x2[0],y),value)
    def vertical(a,b,x,value):
        y1,y2=at(a),at(b)
        for q in (y1,y2):
            sign=1 if x>=q[0] else -1
            ax.plot([q[0]+sign,x+sign*1.5],[q[1],q[1]],color=DIM,lw=DIM_LW)
        arrows(ax,(x,y1[1]),(x,y2[1]),value)
    arr=np.concatenate(layout.paths)
    # When a straight edge shares an extremum, extend its nearest endpoint toward the
    # dimension. A witness from the opposite endpoint would trace over the part edge.
    def extremum(axis,value,toward_high):
        points=arr[np.isclose(arr[:,axis],value,rtol=0,atol=1e-8)]
        choose=np.argmax if toward_high else np.argmin
        return points[choose(points[:,1-axis])]
    left_low=extremum(0,lo[0],False);right_low=extremum(0,hi[0],False)
    left_high=extremum(0,lo[0],True);right_high=extremum(0,hi[0],True)
    horizontal(left_low,right_low,small[1]-(24 if layout.slots else 10),overall(meta,hi[0]-lo[0]))
    vertical(extremum(1,lo[1],False),extremum(1,hi[1],False),small[0]-15,overall(meta,hi[1]-lo[1]))
    # Round only ancillary read-off dimensions. Their full values are on the register.
    def reference(v):
        return '('+f'{v:.2f}'.rstrip('0').rstrip('.')+')'
    runs=[];inclines=[]
    if layout.outer is not None:
        for e in layout.edges:
            if e.kind!='LINE':continue
            a,b=sorted([np.array(e.start),np.array(e.end)],key=lambda p:p[0]);mid=(a+b)/2
            if layout.outer.distance(Point(mid))>.001:continue
            if mid[1]<hi[1] and LineString([mid+[0,.002],[mid[0],hi[1]+1]]).intersects(layout.outer):continue
            if abs(a[1]-b[1])<.0001 and (b[0]-a[0])*k>=20:
                runs.append((b[0]-a[0],a,b))
            elif min(abs(b[1]-a[1]),abs(b[0]-a[0]))*k>5 and np.linalg.norm(b-a)*k>14:
                inclines.append((np.linalg.norm(b-a),a,b))
    runs=sorted(sorted(runs,key=lambda v:-v[0])[:3],key=lambda v:v[1][0])
    for width,a,b in runs:
        if width<hi[0]-lo[0]-.01:horizontal(a,b,big[1]+8,reference(width))
    # Locate a raised land from the left-hand envelope and call out its shoulder elevation.
    if runs:
        _,a,b=max(runs,key=lambda v:v[1][1])
        if (a[0]-lo[0])*k>18:horizontal(left_high,a,big[1]+18,nominal(a[0]-lo[0]))
        shoulders=[v for v in runs if min(hi[1]-v[2][1],v[2][1]-lo[1])*k>5]
        if shoulders:
            _,_,end=max(shoulders,key=lambda v:v[2][0])
            vertical(extremum(1,lo[1],True),end,big[0]+10,nominal(end[1]-lo[1]))
    if runs:
        begin,end=runs[0][1],runs[-1][2]
        if (begin[0]-lo[0])*k>12:horizontal(left_high,begin,big[1]+8,reference(begin[0]-lo[0]))
        if (hi[0]-end[0])*k>12:horizontal(end,right_high,big[1]+8,reference(hi[0]-end[0]))
    from matplotlib.patches import Arc
    drawn=[]
    for _,a,b in sorted(inclines,key=lambda s:-s[0]):
        lower,upper=sorted((at(a),at(b)),key=lambda p:p[1]);d=upper-lower
        if any(np.linalg.norm(lower-p)<27 for p in drawn):continue
        angle=math.degrees(math.atan2(d[1],d[0]));base=0 if d[0]>0 else 180
        if min(angle,180-angle)<10:continue
        rad=min(10,np.linalg.norm(d)*.55);side=1 if d[0]>0 else -1
        ax.plot([lower[0],lower[0]+side*(rad+5)],[lower[1]]*2,color=DIM,lw=DIM_LW)
        ax.add_patch(Arc(lower,2*rad,2*rad,theta1=min(angle,base),theta2=max(angle,base),lw=DIM_LW,color=DIM))
        half=math.radians((angle+base)/2)
        ax.text(*(lower+(rad+4)*np.array([math.cos(half),math.sin(half)])),f'({abs(angle-base):.1f}°)',fontsize=8,
                ha='center',va='center',bbox=dict(facecolor='white',edgecolor='none',pad=.3))
        drawn.append(lower)
        if len(drawn)==2:break
    for j,line in enumerate(layout.bends,1):
        ax.plot(*(origin+line*k).T,color=DIM,lw=DIM_LW,linestyle='dashdot')
        ax.text(*at((line[0]+line[-1])/2),f'B{j}',fontsize=7.5)
    for i,(l,r,f,w,d,angle) in enumerate(layout.slots,1):
        mid=(l+r)/2;xy=at((mid+f)/2)
        if i==1 and abs(angle-90)<.01 and min(w,d)*k>12:
            horizontal(l,r,small[1]-6,nominal(w))
            near=l if l[0]<r[0] else r
            if (near[0]-lo[0])*k>15:horizontal(left_low,near,small[1]-15,nominal(near[0]-lo[0]))
            arrows(ax,at(mid),at(f),nominal(d))
            ax.text(*(at(mid)+[3,3]),'S1',fontsize=8,weight='bold')
            # Radius at a floor-to-wall blend, verified from the two actual arcs.
            flank=(r-l)/w
            ends=[f+(w/2)*sign*flank for sign in (-1,1)]
            arcs=[]
            for endpoint in ends:
                choices=[e for e in layout.edges if e.kind=='ARC' and max(np.linalg.norm(np.asarray(pt)-endpoint) for pt in [e.start,e.end])<=e.radius*1.03 and e.radius<w/2]
                if choices:arcs.append(min(choices,key=lambda e:np.linalg.norm(np.asarray(e.center)-endpoint)))
            if len(arcs)==2 and abs(arcs[0].radius-arcs[1].radius)<.00001:
                p=at(arcs[1].xy[len(arcs[1].xy)//2]);label(ax,p,'2 × R'+nominal(arcs[1].radius),np.array([13,-6]))
        else:
            label(ax,xy,'S'+str(i),np.array([6 if xy[0]<(small[0]+big[0])/2 else -6,-12]))
    # Labels and callouts are in the same orientation as the overview.
    labels={}
    for i,_,x,y,_ in registered:
        labels.setdefault((x,y),[]).append('A'+str(i))
    for xy,ids in labels.items():
        point=source.lo+xy
        p=at(clockwise(point) if turned else point);ax.plot(*p,'+',ms=6,color=DIM,mew=DIM_LW)
        ax.text(*(p+[2,3]),' / '.join(ids),fontsize=8,weight='bold',bbox=dict(facecolor='white',edgecolor='none',pad=.2))
    if registered:
        # The same reference letter appears on the profile and in the table (ISO 129-1).
        top=104;step=5.8;columns=(28,51,79,107,399)
        origin_note='X down from top limit, Y right from left limit' if turned else 'X from left limit, Y from bottom limit'
        ax.text(28,top+3,'FEATURE TABLE  ·  '+origin_note+'  ·  mm',fontsize=8.5,weight='bold')
        bottom=top-step*(len(registered)+1)
        for cx in columns:ax.plot([cx,cx],[bottom,top],lw=.4,color=INK)
        for j in range(len(registered)+2):ax.plot([columns[0],columns[-1]],[top-j*step]*2,lw=.4,color=INK)
        for col,title in zip(columns,('ID','X','Y','Feature' if additive else 'Operation')):
            ax.text(col+2,top-step/2,title,fontsize=8,weight='bold',va='center')
        for j,(idx,_,x,y,op) in enumerate(registered,1):
            for col,value in zip(columns,(f'A{idx}',nominal(x),nominal(y),op)):
                ax.text(col+2,top-step*(j+.5),value,fontsize=8,va='center')
    else:
        datum='DXF coordinates at the marked origin' if turned else 'DXF origin of the lower-left envelope'
        ax.text(28,90,datum+'    X '+nominal(source.lo[0])+'   Y '+nominal(source.lo[1]),fontsize=9)
        if features:
            note='See the numbered views for finished feature locations.' if additive else 'See the numbered machining views for feature locations and secondary operations.'
            ax.text(28,82,note,fontsize=9)
    instruction=('Base stock contour. Use the finished STEP and numbered machining views for subsequent operations.'
                 if meta.get('featureTree') and meta.get('cutStage')!='laser' else 'Use the 1:1 DXF for the cut path. Check secondary operations and tolerances on the following sheets.')
    if additive:instruction='Use the finished 3D model for slicing. The DXF describes the base sketch.'
    if registered and len(registered)<=4 and len(confirmations)==1:
        ax.text(28,65,confirmations[0],fontsize=8.5,weight='bold')
    ax.text(28,58,instruction+' Parentheses indicate reference dimensions.',fontsize=8)
    fig.axes[0].text(125,40,'PROCESS',fontsize=7)
    ax.text(125,34,'\n'.join(textwrap.wrap(meta.get('process',''),45)),fontsize=8.5)
    pdf.savefig(fig)
    plt.close(fig)
    return bool(registered)


def arrows(ax,a,b,value):
    a,b=np.array(a),np.array(b)
    ax.annotate('',b,a,arrowprops=dict(arrowstyle='<|-|>',color=DIM,lw=DIM_LW,shrinkA=0,shrinkB=0,mutation_scale=7))
    ax.text(*((a+b)/2),value,ha='center',va='center',fontsize=9,
            rotation=90 if abs(b[1]-a[1])>abs(b[0]-a[0]) else 0,bbox=dict(facecolor='white',edgecolor='none',pad=.6))


def slot_details(pdf,meta,layout,page):
    for start in range(0,len(layout.slots),3):
        slots=layout.slots[start:start+3]
        fig,ax=sheet(pdf,meta,'OPEN SLOT DETAILS',page,'NTS')
        ax.text(28,269,'Full profile origin (0,0) at its left and bottom limits.  +X right, +Y up.',fontsize=9)
        for j,(left,right,floor,width,depth,angle) in enumerate(slots):
            x=29+j*126;idx=start+j+1;mid=(left+right)/2
            ax.text(x,260,f'S{idx}   OPEN SLOT',fontsize=10,weight='bold')
            # Keep each detail tied to its position on the complete part.
            origin,k=full_view(ax,layout,(x+4,225,101,23),grey=True)
            ax.plot(*(origin+k*(mid+floor)/2),'o',mfc='white',mec=INK,ms=7)
            ax.plot(*(origin+k*(mid+floor)/2),'+',color=DIM,mew=DIM_LW,ms=5)
            local=fig.add_axes([(x+3)/420,140/297,108/420,74/297],aspect='equal');local.axis('off')
            local.add_collection(LineCollection(layout.paths,colors=INK,linewidths=WIDE))
            lo=np.minimum.reduce([left,right,floor]);hi=np.maximum.reduce([left,right,floor])
            pad=max(width,depth)*.24
            local.set_xlim(lo[0]-pad,hi[0]+pad);local.set_ylim(lo[1]-pad,hi[1]+pad)
            local.annotate('',right,left,arrowprops=dict(arrowstyle='<|-|>',color=DIM,lw=DIM_LW))
            normal=(floor-mid)/depth
            local.text(*(mid-normal*pad*.55),nominal(width),ha='center',va='center',fontsize=9)
            local.plot([mid[0],floor[0]],[mid[1],floor[1]],linestyle='dashdot',color=DIM,lw=DIM_LW)
            # Use the same origin as the dimensions on the full profile, even when
            # the DXF was exported in an offset or centred model coordinate frame.
            top=132;step=7;cols=(x,x+43,x+76,x+112)
            for cx in cols:ax.plot([cx,cx],[top-4*step,top],lw=.4,color=INK)
            for r in range(5):ax.plot([cols[0],cols[-1]],[top-r*step]*2,lw=.4,color=INK)
            for cx,title in zip(cols,('Location','X (mm)','Y (mm)')):
                ax.text(cx+2,top-step/2,title,fontsize=8,weight='bold',va='center')
            for r,(name,pt) in enumerate((('First wall',left),('Second wall',right),('Floor centre',floor)),1):
                dx,dy=pt-layout.lo
                for cx,value in zip(cols,(name,nominal(dx),nominal(dy))):
                    ax.text(cx+2,top-step*(r+.5),value,fontsize=8,va='center')
            ax.text(x,93,'Width '+nominal(width)+'   ·   depth '+nominal(depth)+' mm',fontsize=8.7,weight='bold')
            ax.text(x,84,'Direction '+nominal(angle)+'° from +X',fontsize=8.3)
        pdf.savefig(fig);plt.close(fig);page+=1
    return page


def register(pdf,meta,layout,page,coordinate_file):
    rows=layout.records(nominal)
    with coordinate_file.open('w',newline='',encoding='utf-8-sig') as file_out:
        writer=csv.writer(file_out);writer.writerow(['ID','ELEMENT','X0 or Xc (mm)','Y0 or Yc (mm)','Endpoint or circle/arc definition']);writer.writerows(rows)
    per=25
    for start in range(0,len(rows),2*per):
        end=min(start+2*per,len(rows))
        fig,ax=sheet(pdf,meta,f'PROFILE ELEMENTS {start+1}–{end}',page,'NTS')
        for j in range(2):
            a=start+per*j;b=min(a+per,len(rows))
            if a>=b:continue
            x=28+190*j
            full_view(ax,layout,(x+8,236,161,26),layout.edges[a:b],grey=True)
            ax.text(x,224,f'Edges {a+1}–{b}   ·   DXF coordinates in mm',fontsize=9,weight='bold')
            ax.text(x,216,'ID       Type              X, Y (start or centre)          End / curve definition',fontsize=8)
            for num,kind,px,py,detail in rows[a:b]:
                y=208-(num-1-a)*5.95
                for off,t in ((0,num),(10,kind),(31,px+', '+py),(71,detail)):
                    ax.text(x+off,y,str(t),fontsize=7.5)
        pdf.savefig(fig);plt.close(fig);page+=1
    curves=[(i,e.kind,'','',entry[0]+'    '+', '.join(format(v,'.12g') for v in entry[1:]))
            for i,e in enumerate(layout.edges,1) for entry in e.parameters]
    return schedule(pdf,meta,'PROFILE CURVE DEFINITIONS',['ID','TYPE','','','PARAMETERS IN DXF MODEL COORDINATES'],curves,page)


def bend_rows(layout,number):
    rows=[]
    for i,pts in enumerate(layout.bends,1):
        start,end=pts[0],pts[-1];mid=(start+end)/2
        label=next((t for x,y,t in layout.labels if np.linalg.norm(mid-[x,y])<.01),'See bend specification')
        start=start-layout.lo;end=end-layout.lo
        rows.append((f'B{i}','FLAT',number(start[0]),number(start[1]),f'To ({number(end[0])}, {number(end[1])}) · '+label))
    return rows
