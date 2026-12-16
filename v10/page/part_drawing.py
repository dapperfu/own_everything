"""Vector working drawings from a local B-rep, dimensioned features and process data."""
from pathlib import Path
import math
import re
import shutil
import subprocess
import tempfile
import textwrap

import cadquery as cq
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
from matplotlib.collections import LineCollection
import numpy as np
from OCP.BRepLib import BRepLib
from OCP.HLRAlgo import HLRAlgo_Projector
from OCP.HLRBRep import HLRBRep_Algo, HLRBRep_HLRToShape
from OCP.gp import gp_Ax2, gp_Pnt, gp_Dir

# Third angle. The first three views share their horizontal or vertical axis.
VIEWS = [('A · FRONT',(0,0,1),(1,0,0)), ('B · RIGHT',(1,0,0),(0,0,-1)),
         ('C · TOP',(0,1,0),(1,0,0)), ('ISOMETRIC',(1,.8,1),(1,0,-1))]
INK='#172126'
DIM='#7d858b'  # Thin grey dimension and extension lines (ISO 128 thin lines), still clear in monochrome print.
DIM_LW=.18*72/25.4
def n(v):
    return f'{v:.4f}'.rstrip('0').rstrip('.') if abs(v)>.00005 else '0'


def nominal(value):
    # OCCT's shape bounds include numerical padding at spline extrema.
    at_micron=round(value,3)
    return n(at_micron if abs(value-at_micron)<.00015 else value)


def overall(meta,value):
    places=meta.get('overallPlaces')
    return nominal(value) if places is None else n(round(value,places))


def projection(shape, normal, right):
    hlr=HLRBRep_Algo();hlr.Add(shape.wrapped)
    hlr.Projector(HLRAlgo_Projector(gp_Ax2(gp_Pnt(),gp_Dir(*normal),gp_Dir(*right))))
    hlr.Update();hlr.Hide();drawing=HLRBRep_HLRToShape(hlr)
    def paths(compounds):
        result=[]
        for compound in compounds:
            if compound.IsNull():continue
            BRepLib.BuildCurves3d_s(compound)
            for e in cq.Shape.cast(compound).Edges():
                if e.Length()<1e-6:continue
                if e.geomType()=='LINE':pts=[e.startPoint(),e.endPoint()]
                else:pts,_=e.sample(.016)
                if len(pts)>1:result.append(np.array([p.toTuple()[:2] for p in pts]))
        return result
    visible=paths([drawing.VCompound(),drawing.OutLineVCompound(),drawing.Rg1LineVCompound()])
    hidden=paths([drawing.HCompound(),drawing.OutLineHCompound()])
    return visible,hidden


def scale_for(limit):
    power=math.floor(math.log10(limit))
    return max(a*10**k for k in (power-1,power) for a in (1,2,5) if a*10**k<=limit+1e-9)


PT=72/25.4
WIDE=.5*PT
THIN=.25*PT


class DrawingSheets:
    """Resolve the sheet count once all optional views and schedules are laid out."""
    def __init__(self):
        self.figures=[]

    def savefig(self,fig):
        self.figures.append(fig)

    def write(self,output):
        sections=[]
        for prefix,label in [('FEATURE LOCATIONS','Features'),('SECTION DETAILS','Sections'),('TURNED PROFILE','Turned profile'),('PARAMETERS','Parameters'),
                             ('CUT PROFILE','Cut profile'),('BASE PROFILE','Base profile'),('DEVELOPED BLANK','Developed blank'),('BEND SCHEDULE','Bends'),
                             ('OPEN SLOT','Slots'),('CLOSED CHANNEL','Channels'),
                             ('SOLID EDGES','Edges'),('SOLID CURVES','Curves'),('SOLID SURFACES','Surfaces'),('MANUFACTURING REQUIREMENTS','Requirements'),('PROFILE ELEMENTS','Profile register'),('PROFILE CURVE DEFINITIONS','Curve parameters')]:
            pages=[i for i,f in enumerate(self.figures,1) if f.sheet_title.startswith(prefix)]
            if pages:sections.append((pages[0],f'{label} {pages[0]}'+(f'–{pages[-1]}' if len(pages)>1 else '')))
        index='\n'.join(textwrap.wrap('   /   '.join(s for _,s in sorted(sections)),78)[:2])
        for figure in self.figures:figure.sheet_index.set_text(index)
        for index,fig in enumerate(self.figures,1):
            fig.sheet_number.set_text(f'{index} / {len(self.figures)}')
            output.savefig(fig)
        self.figures.clear()


def sheet(pdf,meta,title,page,scale='',status=''):
    fig=plt.figure(figsize=(420/25.4,297/25.4))
    ax=fig.add_axes([0,0,1,1]);ax.set(xlim=(0,420),ylim=(0,297),aspect='equal');ax.axis('off')
    def line(x1,y1,x2,y2,width=.25):
        ax.plot([x1,x2],[y1,y2],color=INK,lw=width*PT,solid_capstyle='butt')
    def rect(x,y,w,h,linewidth):
        ax.add_patch(plt.Rectangle((x,y),w,h,fill=False,lw=linewidth*PT,edgecolor=INK))
    def txt(x,y,text,size,**kw):
        return ax.text(x,y,text,fontsize=size,color=INK,va='center',**kw)
    # ISO 5457 A3 landscape, zones measured from the trimmed sheet centre.
    rect(20,10,390,277,.7)
    rect(15,5,400,287,.35)
    xs=[20,60,110,160,210,260,310,360,410]
    ys=[287,248.5,198.5,148.5,98.5,48.5,10]
    for i,(l,r) in enumerate(zip(xs,xs[1:]),1):
        for y in (7.5,289.5):txt((l+r)/2,y,str(i),10,ha='center')
    for ch,(u,d) in zip('ABCDEF',zip(ys,ys[1:])):
        for x in (17.5,412.5):txt(x,(u+d)/2,ch,10,ha='center')
    for x in xs[1:-1]:
        major=x==210;line(x,5,x,20 if major else 10,.7 if major else .35)
        line(x,292,x,277 if major else 287,.7 if major else .35)
    for y in ys[1:-1]:
        major=y==148.5;line(15,y,30 if major else 20,y,.7 if major else .35)
        line(415,y,400 if major else 410,y,.7 if major else .35)
    for x,dx in ((0,1),(420,-1)):
        for y,dy in ((0,1),(297,-1)):
            for wx,hy in ((10,5),(5,10)):
                ax.add_patch(plt.Rectangle((x,y),dx*wx,dy*hy,facecolor=INK,lw=0))
    # A 180 mm title block. Full identity values remain in the document schedule.
    rect(230,10,180,44,.5)
    def cell(left,right,bottom,caption,value,height=11):
        line(left,bottom,left,bottom+height)
        txt(left+1.6,bottom+height-2.25,caption,6.6)
        value=str(value)
        # Fit by measured glyph width. Avoid cutting serials or revision hashes.
        from matplotlib.textpath import TextPath
        size=9
        length=TextPath((0,0),value,size=size).get_extents().width/PT if value.strip() else 0
        if length>right-left-3.2:size=max(6,9*(right-left-3.2)/length)
        if length*size/9>right-left-3.2:
            while len(value)>1 and TextPath((0,0),value+'…',size=size).get_extents().width/PT>right-left-3.2:value=value[:-1]
            value=value.rstrip()+'…'
        return txt(left+1.6,bottom+3.4,value,size,weight='normal')
    for y in (21,32,43):line(230,y,410,y)
    cell(230,297,43,'PROJECT',meta['project']);cell(297,360,43,'DOCUMENT OWNER',meta.get('owner') or 'Unspecified')
    cell(360,410,43,'STATUS','FABRICATION HOLD' if meta.get('hold') else 'FOR REVIEW')
    from matplotlib.font_manager import FontProperties
    brand_font=Path(__file__).resolve().parents[2]/'v7/study/fonts/Gabarito-800.ttf'
    mark=cell(230,297,32,'CREATED BY','OWN · EVERYTHING')
    if brand_font.is_file():mark.set_fontproperties(FontProperties(fname=brand_font,size=11))
    else:mark.set_weight('bold')
    cell(297,353,32,'APPROVAL','Pending');cell(353,386,32,'ISSUE DATE','Unissued');cell(386,410,32,'LANGUAGE','EN')
    cell(230,270,21,'TYPE','Part drawing');cell(270,294,21,'SCALE',scale);cell(294,317,21,'FORMAT','A3 · mm')
    cell(317,410,21,'TITLE',meta['name'])
    cell(230,276,10,'REVISION',meta['revision']);fig.sheet_number=cell(276,299,10,'SHEET','1 / 1')
    if 'modelQuantity' in meta:
        cell(299,377,10,'DRAWING ID',meta['id'])
        cell(377,410,10,'QTY IN MODEL',meta['modelQuantity'])
    else:
        cell(299,410,10,'DRAWING ID',meta['id'])
    # The sheet's own data sits in a table left of the title block (ISO 7200 style): no floating text.
    rect(20,10,208,44,.5)
    for y in (21,43):line(20,y,228,y)
    line(140,43,140,54);line(120,10,120,21)
    def label(x,y,caption):txt(x+1.6,y-2.25,caption,6.6)
    label(20,54,'MATERIAL');label(140,54,'SIZE  X × Y × Z  ·  mm');label(20,43,'SHEETS');label(20,21,'PROJECTION');label(120,21,'UNITS')
    field=meta.get('material') or 'Unspecified'
    from matplotlib.textpath import TextPath
    def fitted(x,y,value,width,size=9):
        length=TextPath((0,0),value,size=size).get_extents().width/PT if value.strip() else 0
        if length>width:size=max(6,size*width/length)
        return txt(x,y,value,size)
    fitted(21.6,46.4,field,116);fitted(141.6,46.4,meta['extent'],84)
    fig.sheet_index=txt(21.6,30.5,'',8.2,weight='bold')
    fig.sheet_title=title
    txt(121.6,13.4,'mm',9)
    if page>1:txt(28,277,title,12,weight='bold')
    else:
        txt(28,277,title if title in ('CUT PROFILE','BASE PROFILE','DEVELOPED BLANK') else 'ORTHOGRAPHIC VIEWS',11,weight='bold')
    # The third-angle symbol (ISO 128-30) inside its cell.
    for radius in (1.6,3.2):ax.add_patch(plt.Circle((27,14.5),radius,fill=False,color=INK,lw=THIN))
    ax.plot([33,33,40,40,33],[12.9,16.1,17.7,11.3,12.9],color=INK,lw=THIN)
    ax.plot([22.5,42],[14.5,14.5],color=INK,linestyle='dashdot',lw=.18*PT)
    txt(45,13.4,'Third angle',9)
    return fig,ax


def dim(ax,a,b,offset,label):
    p,q=np.asarray(a),np.asarray(b);delta=q-p
    if np.linalg.norm(delta)<.01:return
    normal=np.array([-delta[1],delta[0]])/np.linalg.norm(delta)
    x,y=p+offset*normal,q+offset*normal
    for end,org in ((x,p),(y,q)):
        ax.plot(*np.stack([org+np.sign(offset)*normal*1.1,end+np.sign(offset)*normal*1.6]).T,color=DIM,lw=DIM_LW)
    ax.annotate('',y,x,arrowprops=dict(arrowstyle='<|-|>',color=DIM,lw=DIM_LW,shrinkA=0,shrinkB=0,mutation_scale=7))
    mid=(x+y)/2;vertical=abs(delta[1])>abs(delta[0])
    ax.text(*mid,label,ha='center',va='center',rotation=90 if vertical else 0,fontsize=9,color=INK,
            bbox=dict(facecolor='white',edgecolor='none',pad=.8))


def view_layout(sizes):
    """Fit aligned third-angle views and a separately scaled pictorial in A3 paper coordinates."""
    (x,y),(z,_),_,(iw,ih)=sizes
    # Reserve paper for ordinate origins, dimension extensions, view labels and sections.
    left,right,bottom,top=28.,402.,57.,269.
    width,height=right-left,top-bottom
    scale=scale_for(min((width-52)/max(.001,x+z),(height-46)/max(.001,y+z)))
    while True:
        front_w=max(36,x*scale+24);side_w=max(32,z*scale+16)
        front_h=y*scale+29;top_h=z*scale+17
        free_w=width-front_w-side_w;free_h=height-front_h-top_h
        choices=[]
        if free_w>=0 and free_h>=0:
            # One arrangement puts the pictorial next to the top view. The other
            # uses the full height of a third column, particularly effective for plates.
            for third in (False,True):
                if third:
                    iso_w,iso_h=free_w-6,height-18
                    a_x=left+front_w/2;b_x=left+front_w+side_w/2
                    iso_x=right-free_w/2;iso_y=(bottom+top)/2
                else:
                    iso_w,iso_h=width-front_w-10,height-front_h-16
                    a_x=left+front_w/2;b_x=left+front_w+(width-front_w)/2
                    iso_x=b_x;iso_y=top-(height-front_h)/2
                if iso_w<=0 or iso_h<=0:continue
                k=scale_for(min(iso_w/max(.001,iw),iso_h/max(.001,ih)))
                if k*max(iw,ih)<36:continue
                # Keep the projection rows together; distribute excess paper between and around them.
                inset=free_h*(.33 if third else .16)
                front_y=bottom+inset+front_h/2+2
                top_y=top-free_h*.17-top_h/2-2
                if not third:
                    iso_h=top-(front_y+y*scale/2+11)-15
                    if iso_h<=0:continue
                    k=min(k,scale_for(iso_h/max(.001,ih)))
                    iso_y=(top+front_y+y*scale/2+11)/2-2
                if k*max(iw,ih)<36:continue
                centers=[(a_x,front_y),(b_x,front_y),(a_x,top_y),(iso_x,iso_y)]
                choices.append((k,centers))
        if choices:
            picture,centers=max(choices,key=lambda item:item[0])
            return scale,picture,centers
        scale=scale_for(scale*.99)


def ratio(scale):
    return n(scale)+':1' if scale>=1 else '1:'+n(1/scale)


def coordinate_base(meta,letter):
    # All callers submit centres from projected minima; display ordinates in
    # the specified setup frame. A cylindrical blank uses its manufactured axis.
    return np.asarray(meta.get('viewOrigins',{}).get(letter,(0.,0.)))


def location_note(meta,letter):
    if letter in meta.get('viewOrigins',{}):
        axis='cylinder' if meta.get('cutStage')=='additive' else 'stock'
        return f'Origin (0,0) at the {axis} axis, looking at the end face.'
    return 'Origin (0,0) at the intersection of the left and bottom limits in this view.'


def main_views(pdf,shape,meta,features,cuts,page=1):
    projections=[projection(shape,d,x) for _,d,x in VIEWS]
    boxes=[(np.concatenate(v).min(axis=0),np.concatenate(v).max(axis=0)) for v,h in projections]
    b=shape.BoundingBox()
    boxes[:3]=[(np.array(a),np.array(z)) for a,z in [((b.xmin,b.ymin),(b.xmax,b.ymax)),((-b.zmax,b.ymin),(-b.zmin,b.ymax)),((b.xmin,-b.zmax),(b.xmax,-b.zmin))]]
    sizes=[hi-lo for lo,hi in boxes]
    sc,pictorial,centers=view_layout(sizes)
    fig,ax=sheet(pdf,meta,meta['name'][:75] if page==1 else 'ORTHOGRAPHIC VIEWS',page,ratio(sc),meta.get('status',''))
    for i,((name,_,_),(vis,hid),(lo,hi),center) in enumerate(zip(VIEWS,projections,boxes,centers)):
        k=pictorial if i==3 else sc
        origin=np.asarray(center)-(lo+hi)*k/2
        for paths,color,lw,style in [(hid,INK,THIN,(0,(5,2.4))), (vis,INK,WIDE,'solid')]:
            if paths and (i<3 or paths is vis):ax.add_collection(LineCollection([p*k+origin for p in paths],colors=color,linewidths=lw,linestyles=style))
        a,b=lo*k+origin,hi*k+origin
        ax.text(center[0],b[1]+5.5,name+(' · '+ratio(k) if i==3 and k!=sc else ''),ha='center',fontsize=9,color=INK)
        if i==0:
            dim(ax,a,[b[0],a[1]],-7,overall(meta,hi[0]-lo[0]));dim(ax,[a[0],b[1]],a,-9,overall(meta,hi[1]-lo[1]))
        if i==1:dim(ax,a,[b[0],a[1]],-7,overall(meta,hi[0]-lo[0]))
        if i<3:
            label=('A','B','C')[i]
            holes=[r for r in features if r[1]==label]
            # Coordinate origin is the lower-left of the projected part envelope.
            if holes:
                zero=a+k*coordinate_base(meta,label)
                ax.plot(*zero,'+',ms=6,mew=THIN,color=DIM)
                ax.text(zero[0]-1,zero[1]-1,'0,0',fontsize=7,ha='right',va='top',color=INK)
            marked=[]
            if holes and len(holes)<=24:
                polylines=[p*k+origin for p in vis+hid if len(p)>1]
                starts=np.concatenate([p[:-1] for p in polylines])
                edges=np.concatenate([np.diff(p,axis=0) for p in polylines])
                lengths=np.maximum(np.einsum('ij,ij->i',edges,edges),1e-12)
            for idx,_,x,y,_ in holes:
                leaders=meta.get('featureLeaders',{})
                pos=a+k*np.asarray(leaders.get(idx,(x,y)))
                ax.plot(*pos,'.' if idx in leaders else '+',ms=4 if idx in leaders else 5,mew=THIN,color=DIM)
                if len(holes)>24:continue
                # Score label positions on paper against the actual projected edges.
                # This keeps identifiers legible when the same feature prints at 1:5 or 5:1.
                best=None
                for radius in (4.,7.,10.,14.,18.):
                    for direction in ((.7,.7),(.7,-.7),(-.7,.7),(-.7,-.7),(1,0),(-1,0),(0,1),(0,-1)):
                        end=pos+radius*np.array(direction)
                        if np.any(end<a-3) or np.any(end>b+3):continue
                        delta=end-starts
                        u=np.clip(np.einsum('ij,ij->i',delta,edges)/lengths,0,1)
                        gap=np.min(np.linalg.norm(delta-u[:,None]*edges,axis=1))
                        others=min((np.linalg.norm(end-pt) for pt in marked),default=100.)
                        score=min(gap,2.4)+min(others,5.)-.035*radius
                        if best is None or score>best[0]:best=(score,end)
                    if best and best[0]>7:break
                end=best[1] if best else pos+[3,3]
                marked.append(end);ax.annotate(str(idx),pos,end,fontsize=8,ha='center',va='center',color=INK,
                    bbox=dict(facecolor='white',edgecolor='none',pad=.3),
                    arrowprops=dict(arrowstyle='-',lw=THIN,color=DIM,shrinkA=1.2,shrinkB=1))
            for cut in cuts:
                idx,view,tag,_,radius,_,_=cut
                if view!=label:continue
                _,_,x,y,_=next(f for f in holes if f[0]==idx)
                mark=a+k*np.array([x,y]);r=max(6,min(18,radius*k*1.35))
                # Short local cutting plane, looking along the positive view Y.
                ax.plot([mark[0]-r,mark[0]+r],[mark[1]]*2,ls='dashdot',lw=THIN,color=INK)
                for side in (-1,1):
                    end=mark+[side*r,0];ax.annotate('',end,end+[0,-4],arrowprops=dict(arrowstyle='-|>',lw=THIN,color=INK,mutation_scale=6))
                    ax.text(*(end+[side*1.9,-4.4]),tag,ha='center',fontsize=8,weight='bold')
    pdf.savefig(fig);plt.close(fig)


def schedule(pdf,meta,title,head,rows,page):
    for start in range(0,len(rows),27):
        fig,ax=sheet(pdf,meta,title,page,'—')
        if title=='BEND SCHEDULE':
            ax.text(27,268,'Bend endpoints in mm from the left and bottom limits of the developed blank.  +X right, +Y up.',fontsize=9)
        if title=='FEATURE LOCATIONS':
            note='Feature centres in mm from the origin marked on each location view.  +X right, +Y up.'
            if meta.get('featureLeaders'):
                note='For conical reliefs, X/Y locate the generating axis and leaders touch the finished contour.  +X right, +Y up.  Dimensions in mm.'
            ax.text(27,268,note,fontsize=9)
        bounds=[27,57,90,121,153,402]
        for x,t in zip(bounds,head):ax.text(x,259,t,fontsize=8,weight='bold')
        ax.plot([26,404],[256,256],color=INK,lw=.8)
        for j,row in enumerate(rows[start:start+27]):
            y=250-7.15*j
            for x,t in zip(bounds,row):ax.text(x,y,str(t),fontsize=8,va='center')
            ax.plot([26,404],[y-3.5]*2,color='#bcc3c5',lw=.32)
        pdf.savefig(fig);plt.close(fig);page+=1
    return page


def slot_features(shape,features):
    """Recognize planar obround openings on the solid, including rotated slots."""
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    found=list(features);b=shape.BoundingBox()
    lower=[(b.xmin,b.ymin),(-b.zmax,b.ymin),(b.xmin,-b.zmax)]
    span=2*max(b.xlen,b.ylen,b.zlen)+1
    for face in shape.Faces():
        if face.geomType()!='PLANE':continue
        axis=np.array(face.normalAt().toTuple())
        for view,(_,d,u) in enumerate(VIEWS[:3]):
            d=np.array(d);u=np.array(u);v=np.cross(d,u)
            if axis@d<.99999:continue
            for wire in face.innerWires():
                edges=wire.Edges();arcs=[e for e in edges if e.geomType()=='CIRCLE']
                lines=[e for e in edges if e.geomType()=='LINE']
                if len(edges)!=4 or len(arcs)!=2 or len(lines)!=2:continue
                circles=[BRepAdaptor_Curve(e.wrapped).Circle() for e in arcs]
                r=circles[0].Radius()
                if any(abs(c.Radius()-r)>.001 or abs(e.Length()-math.pi*r)>.002 for e,c in zip(arcs,circles)):continue
                c0,c1=(np.array(c.Location().Coord()) for c in circles)
                delta=c1-c0;dist=np.linalg.norm(delta)
                if dist<.001 or any(abs(e.Length()-dist)>.002 for e in lines):continue
                center=(c0+c1)/2;x=center@u-lower[view][0];y=center@v-lower[view][1];label='ABC'[view]
                if any(a==label and math.hypot(x-p,y-q)<.01 for _,a,p,q,_ in found):continue
                ray=cq.Edge.makeLine(cq.Vector(*(center+d*span)),cq.Vector(*(center-d*span)))
                clear=not shape.intersect(ray).Edges()
                angle=math.degrees(math.atan2(delta@v,delta@u))%180
                if angle>179.9995:angle=0
                kind='Through slot' if clear else 'Slot'
                spec=f'{kind} · {nominal(2*r)} wide × {nominal(dist+2*r)} overall · {nominal(angle)}° from view X'
                found.append((len(found)+1,label,x,y,spec))
    return found


def feature_maps(pdf,meta,shape,features,page):
    for letter,(_,direction,right) in zip('ABC',VIEWS):
        holes=[r for r in features if r[1]==letter]
        if not holes:continue
        paths,_=projection(shape,direction,right);b=shape.BoundingBox()
        lo,hi={'A':((b.xmin,b.ymin),(b.xmax,b.ymax)),'B':((-b.zmax,b.ymin),(-b.zmin,b.ymax)),
               'C':((b.xmin,-b.zmax),(b.xmax,-b.zmin))}[letter]
        sc=scale_for(min(250/max(.01,hi[0]-lo[0]),158/max(.01,hi[1]-lo[1])))
        center=np.array([215,158]);origin=center-(np.array(lo)+hi)*sc/2
        base=coordinate_base(meta,letter)
        corner=origin+np.array(lo)*sc
        zero=corner+base*sc
        for start in range(0,len(holes),10):
            group=holes[start:start+10]
            fig,ax=sheet(pdf,meta,f'FEATURE LOCATIONS · VIEW {letter} · {group[0][0]}–{group[-1][0]}',page,ratio(sc))
            ax.text(27,267,location_note(meta,letter)+'   +X right, +Y up.   Dimensions in mm.',fontsize=9)
            ax.add_collection(LineCollection([p*sc+origin for p in paths],colors=INK,linewidths=WIDE))
            for axis,delta in [('X',np.array([12,0])),('Y',np.array([0,12]))]:
                ax.annotate('',zero+delta,zero,arrowprops=dict(arrowstyle='->',color=DIM,lw=THIN))
                ax.text(*(zero+1.15*delta),axis,ha='center',va='center',fontsize=8)
            ax.text(*(zero-1),'0,0',ha='right',va='top',fontsize=8)
            leaders=meta.get('featureLeaders',{})
            positions=[(row,corner+np.asarray(leaders.get(row[0],row[2:4]))*sc) for row in group]
            for side in (-1,1):
                group_side=sorted([(row,pt) for row,pt in positions if (pt[0]<center[0])==(side<0)],key=lambda it:it[1][1])
                for y,(row,point) in zip(np.linspace(78,232,len(group_side)) if len(group_side)>1 else [150],group_side):
                    idx,_,x,yval,_=row
                    x,yval=np.array([x,yval])-base
                    end=np.array([81 if side<0 else 346,y])
                    ax.plot(*point,'.' if idx in leaders else '+',ms=4 if idx in leaders else 6,mew=THIN,color=DIM)
                    prefix=f'{idx}   Axis' if idx in leaders else str(idx)
                    ax.annotate(f'{prefix}   X {nominal(x)}   Y {nominal(yval)}',point,end,va='center',ha='right' if side<0 else 'left',fontsize=8,
                                bbox=dict(facecolor='white',edgecolor='none',pad=1.5),
                                arrowprops=dict(arrowstyle='-',color=DIM,lw=THIN,shrinkB=1))
            pdf.savefig(fig);plt.close(fig);page+=1
    return page


def section_cuts(shape,features):
    """Cut through the real seat. Group identical callouts and label the sampled feature."""
    from matplotlib.path import Path as PlotPath
    from matplotlib.patches import PathPatch
    from OCP.BRepAdaptor import BRepAdaptor_Curve
    circles=[]
    for edge in shape.Edges():
        if edge.geomType()=='CIRCLE':
            c=BRepAdaptor_Curve(edge.wrapped).Circle()
            circles.append((np.array(c.Location().Coord()),np.array(c.Axis().Direction().Coord()),c.Radius()))
    seen=set();sections=[]
    b=shape.BoundingBox()
    for i,view,x,y,label in features:
        if 'countersink' not in label.lower() or (view,label) in seen or view not in ('A','B','C'):continue
        normal=np.array(VIEWS['ABC'.index(view)][1]);right=np.array(VIEWS['ABC'.index(view)][2]);up=np.cross(normal,right)
        lo={'A':(b.xmin,b.ymin),'B':(-b.zmax,b.ymin),'C':(b.xmin,-b.zmax)}[view]
        matches=[(r,c) for c,d,r in circles if abs(d@normal)>.999 and math.hypot(c@right-lo[0]-x,c@up-lo[1]-y)<.09]
        if not matches:continue
        radius,centre=max(matches,key=lambda item:item[0]);span=2.7*radius
        points=[cq.Vector(*(centre+right*rx*span+normal*ry*span)) for rx,ry in [(-1,-1),(1,-1),(1,1),(-1,1)]]
        crop=cq.Face.makeFromWires(cq.Wire.makePolygon(points,close=True))
        loops=[]
        for face in shape.intersect(crop).Faces():
            vertices=[];codes=[]
            for wire in face.Wires():
                pts,_=wire.sample(.015)
                if len(pts)<3:continue
                xyz=np.array([p.toTuple() for p in pts])-centre
                path=np.column_stack([xyz@right,xyz@normal])
                vertices.extend([*path,path[0]]);codes.extend([PlotPath.MOVETO]+[PlotPath.LINETO]*(len(path)-1)+[PlotPath.CLOSEPOLY])
            if vertices:loops.append(PlotPath(vertices,codes))
        if loops:
            seen.add((view,label))
            tag=chr(65+len(sections)%26)*(1+len(sections)//26)
            sections.append((i,view,tag,label,radius,span,loops))
    return sections


def section_details(pdf,meta,sections,page,shape,features):
    from matplotlib.patches import PathPatch
    views={}
    bounds=shape.BoundingBox()
    lower={'A':(bounds.xmin,bounds.ymin),'B':(-bounds.zmax,bounds.ymin),'C':(bounds.xmin,-bounds.zmax)}
    for _,view,*_ in sections:
        if view not in views:
            views[view]=projection(shape,*VIEWS['ABC'.index(view)][1:])[0]
    for start in range(0,len(sections),4):
        fig,ax=sheet(pdf,meta,'SECTION DETAILS',page,'As shown')
        group=sections[start:start+4]
        columns=1 if len(group)<=2 else 2
        rows=math.ceil(len(group)/columns)
        cell_w,cell_h=372/columns,210/rows
        for j,(i,view,tag,label,radius,span,loops) in enumerate(group):
            left=30+cell_w*(j%columns);bottom=58+cell_h*(rows-1-j//columns)
            ax.text(left,bottom+cell_h-9,f'SECTION {tag}–{tag}    /    FEATURE {i}, VIEW {view}',fontsize=10,weight='bold')
            ax.text(left,bottom+4,label,fontsize=9)
            verts=np.concatenate([loop.vertices for loop in loops])
            low,high=verts[:,1].min(),verts[:,1].max()
            k=scale_for(min((cell_w*.58-12)/(2*span),(cell_h-43)/max(.01,high-low)))
            # The crop is wide and shallow. Fit the material section, then centre it.
            width=2*span*k;height=max(28,(high-low)*k+10);mid=(high+low)/2
            # Show the cutting location on the whole part in this exact projection.
            paths=views[view];pts=np.concatenate(paths);lo,hi=pts.min(axis=0),pts.max(axis=0)
            loc_scale=min((cell_w*.35-6)/max(.01,hi[0]-lo[0]),(cell_h-60)/max(.01,hi[1]-lo[1]))
            origin=np.array([left+cell_w*.18,bottom+cell_h*.49])-(lo+hi)*loc_scale/2
            ax.add_collection(LineCollection([p*loc_scale+origin for p in paths],colors='#68757a',linewidths=.65))
            feature=next(row for row in features if row[0]==i and row[1]==view)
            at=origin+loc_scale*(np.array(lower[view])+feature[2:4])
            ax.plot(*at,'o',mfc='none',mec=INK,ms=10);ax.plot(*at,'+',mew=THIN,color=DIM,ms=7)
            ax.text(left,bottom+cell_h-24,f'View {view}  ·  section location',fontsize=8)
            box=fig.add_axes([(left+cell_w*.70-width/2)/420,(bottom+cell_h/2-4-height/2)/297,width/420,height/297])
            box.axis('off');box.set_xlim(-span,span);box.set_ylim(mid-height/(2*k),mid+height/(2*k))
            ax.text(left,bottom+cell_h-17,(n(k)+':1' if k>=1 else '1:'+n(1/k)),fontsize=8)
            for loop in loops:box.add_patch(PathPatch(loop,facecolor='#f3f4f4',edgecolor=INK,hatch='///',linewidth=WIDE))
            box.axvline(0,color=DIM,linestyle='dashdot',lw=THIN)
        pdf.savefig(fig);plt.close(fig);page+=1
    return page


def turned_steps(ring):
    """Cylindrical steps (constant radius) and axial stations of a [radius, axial] profile."""
    steps=[];stations=set()
    for (r0,z0),(r1,z1) in zip(ring,ring[1:]+ring[:1]):
        stations.update((round(z0,6),round(z1,6)))
        if abs(r1-r0)<1e-9 and r0>1e-9 and abs(z1-z0)>1e-9:
            steps.append((r0,min(z0,z1),max(z0,z1)))
    merged={}
    for r,lo,hi in steps:
        key=round(r,6)
        if key not in merged or hi-lo>merged[key][2]-merged[key][1]:merged[key]=(r,lo,hi)
    return sorted(merged.values(),key=lambda s:s[1]),sorted(stations)


def turned_profiles(pdf,meta,page):
    """Dimension each revolved profile: every diameter and the axial lengths from its datum end face."""
    for item in meta.get('turned',[]):
        rings=item['rings'];outer=rings[0]
        pts=np.array([[p[1],p[0]] for p in outer],dtype=float)   # (axial, radius)
        lo_z,hi_z=pts[:,0].min(),pts[:,0].max();r_max=max(pts[:,1].max(),.01)
        k=scale_for(min(215/max(.01,hi_z-lo_z),120/max(.01,2*r_max)))
        fig,ax=sheet(pdf,meta,'TURNED PROFILE · '+item['id'][:60],page,ratio(k))
        axis=', '.join(nominal(v) for v in item['axis']);origin=', '.join(nominal(v) for v in item['origin'])
        ax.text(27,267,f"{'Revolved cut (groove)' if item.get('cut') else 'Revolved profile'} {item['angle']:g}° about the axis through ({origin}) along ({axis}), STEP frame. "
                'Datum: the left end face on the axis.  Dimensions in mm.',fontsize=9)
        centre=np.array([158.,172.]);o=centre-np.array([(lo_z+hi_z)/2,0])*k
        def paper(z,r):return o+np.array([z,r])*k
        for ring in rings:
            loop=np.array([[p[1],p[0]] for p in ring+ring[:1]],dtype=float)
            for sign in (1,-1):
                ax.plot(*np.stack([paper(z,sign*r) for z,r in loop]).T,color=INK,lw=WIDE)
        ax.plot(*np.stack([paper(lo_z-3,0),paper(hi_z+3,0)]).T,color=INK,lw=THIN,linestyle='dashdot')
        steps,stations=turned_steps(outer)
        for r,a,b in steps:
            mid=(a+b)/2
            dim(ax,paper(mid,-r),paper(mid,r),0,'Ø'+nominal(2*r))
        bottom=paper(lo_z,-r_max)[1]
        for j,z in enumerate([s for s in stations if s>lo_z+1e-9][-7:]):
            a=paper(lo_z,-r_max);b=paper(z,-r_max)
            dim(ax,[a[0],bottom],[b[0],bottom],-(7+6*j),nominal(z-lo_z))
        rows=[(f'Ø{nominal(2*r)}',f'{nominal(b-a)} long',f'from {nominal(a-lo_z)} to {nominal(b-lo_z)}') for r,a,b in steps]
        rows.append(('Overall',f'{nominal(hi_z-lo_z)} long',f'max Ø{nominal(2*r_max)}'))
        rows=rows[:24]+rows[-1:] if len(rows)>25 else rows
        ax.text(285,252,'DIAMETER',fontsize=7.5,weight='bold');ax.text(318,252,'LENGTH',fontsize=7.5,weight='bold');ax.text(348,252,'FROM DATUM',fontsize=7.5,weight='bold')
        for j,(d,length,where) in enumerate(rows):
            y=245-6.6*j
            ax.text(285,y,d,fontsize=8,weight='bold');ax.text(318,y,length,fontsize=8);ax.text(348,y,where,fontsize=8)
        pdf.savefig(fig);plt.close(fig);page+=1
    return page


def solid_boundary(pdf,meta,shape,page):
    """Dimension a solid-only component in its STEP frame, including non-through features."""
    from solid_dimensions import edge_rows,face_rows
    edges=shape.Edges();definitions=edge_rows(shape,nominal)
    bbox=shape.BoundingBox()
    direction=np.array(VIEWS[3][1],dtype=float);direction/=np.linalg.norm(direction)
    right=np.array(VIEWS[3][2],dtype=float);right/=np.linalg.norm(right)
    up=np.cross(direction,right)
    outlines,_=projection(shape,*VIEWS[3][1:])
    for start in range(0,len(edges),12):
        batch=definitions[start:start+12]
        fig,ax=sheet(pdf,meta,f'SOLID EDGES {start+1}–{start+len(batch)}',page,'NTS')
        ax.text(27,267,'STEP frame in mm. In view A, +X is right, +Y is up and +Z points toward the reader.',fontsize=9)
        ax.text(27,259,f'View A envelope origin: X {nominal(bbox.xmin)}, Y {nominal(bbox.ymin)}. Front limit: Z {nominal(bbox.zmax)}.',fontsize=8)
        local=fig.add_axes([.10,.28,.35,.48]);local.axis('off');local.set_aspect('equal',adjustable='datalim')
        local.add_collection(LineCollection(outlines,colors='#adb2b4',linewidths=.65))
        drawn=[]
        for j,(idx,kind,p0,p1,_) in enumerate(batch):
            points,_=edges[start+j].sample(.02)
            pts=np.array([v.toTuple() for v in points])
            path=np.column_stack([pts@right,pts@up])
            local.plot(path[:,0],path[:,1],color=INK,lw=WIDE)
            drawn.append(path[len(path)//2] if len(path)>2 else path.mean(axis=0))
            y=237-j*13
            ax.text(208,y,f'{idx}   {kind}',fontsize=8,weight='bold')
            ax.text(241,y,f'{p0}   to   {p1}',fontsize=8)
        local.autoscale();local.margins(.13)
        for side in (-1,1):
            ids=sorted((j for j,pt in enumerate(drawn) if (pt[0]<np.median(np.array(drawn)[:,0]))==(side<0)),key=lambda j:drawn[j][1])
            for j,y in zip(ids,np.linspace(.06,.94,len(ids)) if len(ids)>1 else [.5]):
                local.annotate(str(batch[j][0]),drawn[j],xytext=(-.08 if side<0 else 1.08,y),textcoords='axes fraction',
                               fontsize=8,ha='center',va='center',arrowprops=dict(arrowstyle='-',color=DIM,lw=THIN))
        ax.text(208,248,'EDGE                              START (X, Y, Z)    /    END (X, Y, Z)',fontsize=8)
        pdf.savefig(fig);plt.close(fig);page+=1
    rows=[(idx,kind,'','',value) for idx,kind,_,_,spec in definitions for value in spec]
    page=schedule(pdf,meta,'SOLID CURVES',['EDGE','TYPE','','','DEFINITION IN THE STEP FRAME'],rows,page)
    return schedule(pdf,meta,'SOLID SURFACES',['FACE','TYPE','','','SURFACE AND BOUNDARY EDGES IN THE STEP FRAME'],list(face_rows(shape,nominal)),page)


def shop_confirmation_notes(notes,features):
    # A complete, uniquely sized group can be identified on the drawing without
    # making a machinist transform rounded coordinates from the design frame.
    pattern=re.compile(r'Shop confirmation · \[csk_std\] countersink (M[\d.]+) at (\([^)]*\)): Ø([\d.]+) \(([^()]+) standard ([\d.]+)\): the drawing calls out the size$')
    groups={}
    for note in notes:
        hit=pattern.fullmatch(note)
        if hit:
            screw,xy,size,shop,standard=hit.groups()
            groups.setdefault((screw,size,shop,standard),[]).append((note,xy))
    replacements={};summary=[]
    for (screw,size,shop,standard),entries in groups.items():
        matches=[f'{v}{i}' for i,v,x,y,op in features if re.search(r'countersink Ø'+re.escape(size)+r' for '+re.escape(screw)+r'\b',op)]
        if len(entries)!=len(matches) or len({xy for _,xy in entries})!=len(entries):continue
        text=', '.join(matches)+f' · Confirm Ø{size} countersink with the shop. The listed {shop} standard is Ø{standard}.'
        for note,_ in entries:replacements[note]=None
        replacements[entries[0][0]]='Shop confirmation · '+text
        summary.append(text)
    result=[replacements.get(note,note) for note in notes]
    return [note for note in result if note],summary


def write_drawing(path,shape,meta,features=(),notes=(),profile=None,master=None,extra=()):
    from channel_sheet import channel_details
    from profile_sheet import CutLayout, cover, slot_details, register, bend_rows
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    bbox=shape.BoundingBox()
    meta=dict(meta,extent=' × '.join(overall(meta,v) for v in (bbox.xlen,bbox.ylen,bbox.zlen)))
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        tmp=Path(tmp);source=tmp/'sheet.pdf'
        if master is None:
            master=tmp/(meta['id']+'.step');cq.exporters.export(shape,str(master))
        coordinates=tmp/(meta['id']+'-profile-coordinates.csv')
        with PdfPages(source,metadata={'Title':meta['name'],'Subject':meta['id']+' · '+meta['revision']}) as output:
            pdf=DrawingSheets()
            features=slot_features(shape,features)
            cuts=section_cuts(shape,features)
            notes,confirmations=shop_confirmation_notes(notes,features)
            layout=CutLayout(Path(profile)) if profile else None
            main_views(pdf,shape,meta,features,cuts)
            covered=cover(pdf,meta,layout,shape,features,confirmations) if layout else False
            page=len(pdf.figures)+1
            if not covered:
                page=feature_maps(pdf,meta,shape,features,page)
                rows=[(i,v,nominal(x-coordinate_base(meta,v)[0]),nominal(y-coordinate_base(meta,v)[1]),op) for i,v,x,y,op in features]
                if rows:page=schedule(pdf,meta,'FEATURE LOCATIONS',['ID','VIEW','X','Y','FEATURE · FROM THE VIEW ORIGIN'],rows,page)
            page=section_details(pdf,meta,cuts,page,shape,features)
            page=turned_profiles(pdf,meta,page)
            if meta.get('parameters'):
                page=schedule(pdf,meta,'PARAMETERS',['NAME','','','VALUE','FEATURE · UNIT'],meta['parameters'],page)
            if layout:
                page=slot_details(pdf,meta,layout,page)
                page=channel_details(pdf,meta,layout,page)
                page=schedule(pdf,meta,'BEND SCHEDULE',['ID','VIEW','X','Y','END OF BEND LINE · DIRECTION · ANGLE · INSIDE RADIUS'],bend_rows(layout,nominal),page)
            if not profile and not meta.get('featureTree'):
                page=solid_boundary(pdf,meta,shape,page)
            lines=[('MATERIAL',meta.get('material') or 'Unspecified — engineering review required.'),('PROCESS',meta.get('process') or 'Unspecified — engineering review required.'),
                   *([('COMPONENT FAMILY',meta['familyId'])] if meta.get('modelQuantity',0)>1 else []),
                   *([('SELECTED FABRICATOR',meta['fabricator'])] if meta.get('fabricator') else []),
                   *([('REFERENCED SHOP',meta['toleranceReferences']+' · source cited in drawing tolerances')] if meta.get('toleranceReferences') else []),
                   ('DRAWING TOLERANCES' if meta.get('fabricator') else 'TOLERANCES',meta.get('tolerance','Unspecified — engineering review required.')),
                   ('FINISH',meta.get('finish','Unspecified — engineering review required.')),
                   *[('NOTE',note) for note in notes],('EXACT GEOMETRY',Path(master).name+' · embedded in this PDF')]
            if meta.get('owner'):lines.append(('DOCUMENT OWNER',meta['owner']))
            if meta.get('creator'):lines.append(('REVISION AUTHOR',meta['creator']))
            if layout:lines.append(('BASE PROFILE' if meta.get('featureTree') and meta.get('cutStage')!='laser' else 'CUT PROFILE',Path(profile).name+' and '+coordinates.name+' embedded.'))
            if any(note.startswith('Shop confirmation') and ' at (' in note for note in notes):
                lines.append(('REFERENCE','Shop-confirmation notes use rounded design-frame coordinates. Use the numbered views for feature coordinates.'))
            records=[]
            for label,value in lines:
                for j,chunk in enumerate(textwrap.wrap(value,104)):records.append((label if j==0 else '','','','',chunk))
            page=schedule(pdf,meta,'MANUFACTURING REQUIREMENTS',['ITEM','','','','SPECIFICATION'],records,page)
            if layout:register(pdf,meta,layout,page,coordinates)
            pdf.write(output)
        # Portable attachments can be extracted in Acrobat or with Poppler pdfdetach.
        attach=shutil.which('pdfattach')
        if not attach:
            attach=next((str(p) for p in (Path('/opt/homebrew/bin/pdfattach'),Path('/usr/local/bin/pdfattach')) if p.is_file()),None)
        if not attach:raise RuntimeError('Install Poppler to embed the manufacturing geometry in the drawing.')
        for i,item in enumerate([master,*([profile] if profile else []),*([coordinates] if coordinates.is_file() else []),*extra]):
            out=tmp/f'with-{i}.pdf'
            subprocess.run([attach,str(source),str(item),str(out)],check=True,capture_output=True)
            source=out
        source.replace(path)
