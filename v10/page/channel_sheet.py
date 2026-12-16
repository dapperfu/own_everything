"""Drawing details for repeated, flat-ended branches in an enclosed cut path."""
from collections import defaultdict
from dataclasses import dataclass

import numpy as np
from shapely.geometry import LineString,Polygon
from shapely.geometry.polygon import orient


@dataclass
class FlatEnd:
    center: np.ndarray
    width: float


@dataclass
class Channel:
    outline: np.ndarray
    ends: list
    passage: tuple


def segment_key(a,b):
    return tuple(sorted((tuple(np.round(a,5)),tuple(np.round(b,5)))))


def section_between_flanks(points):
    """Measure a local void between substantial overlapping, opposing straight walls."""
    void=Polygon(points)
    spans=[]
    for i,a in enumerate(points):
        b=points[(i+1)%len(points)]
        tangent=(b-a)/np.linalg.norm(b-a)
        inward=np.array([-tangent[1],tangent[0]])
        for j in range(i+1,len(points)):
            c,d=points[j],points[(j+1)%len(points)]
            if np.linalg.norm((d-c)/np.linalg.norm(d-c)+tangent)>1e-5:
                continue
            width=np.dot(c-a,inward)
            if width<1e-5:
                continue
            low=max(0,np.dot(d-a,tangent));high=min(np.linalg.norm(b-a),np.dot(c-a,tangent))
            overlap=high-low
            if overlap<2*width:
                continue
            start=a+tangent*(low+high)/2
            end=start+inward*width
            inset=min(.0001,width/100)
            if void.covers(LineString([start+inward*inset,end-inward*inset])):
                spans.append((overlap/width,start,end))
    if not spans:
        return ()
    _,a,b=max(spans,key=lambda row:row[0])
    return (a,b)


def repeated_flat_ends(material,edges):
    if material is None:
        return []
    straight={segment_key(edge.start,edge.end) for edge in edges if edge.kind=='LINE'}
    channels=[]
    for ring in material.interiors:
        points=np.asarray(orient(Polygon(ring),sign=1).exterior.coords)[:-1]
        if len(points)<6 or any(segment_key(a,b) not in straight for a,b in zip(points,np.roll(points,-1,axis=0))):
            continue
        # Coalesce collinear cuts before measuring an end or its two flanks.
        vectors=np.roll(points,-1,axis=0)-points
        unit=vectors/np.linalg.norm(vectors,axis=1)[:,None]
        points=points[np.linalg.norm(unit-np.roll(unit,1,axis=0),axis=1)>1e-5]
        grouped=defaultdict(list)
        for i,a in enumerate(points):
            b=points[(i+1)%len(points)]
            width=np.linalg.norm(b-a)
            inward=np.array([a[1]-b[1],b[0]-a[0]])/width
            flanks=(points[i-1]-a,points[(i+2)%len(points)]-b)
            # Both walls extend into the actual cutout at least one end width.
            if all(np.dot(v,inward)>=width-1e-5 and
                   np.linalg.norm(v/np.linalg.norm(v)-inward)<1e-5 for v in flanks):
                direction=tuple(np.round(inward,4))
                grouped[direction].append(FlatEnd((a+b)/2,width))
        ends=[end for group in grouped.values() if len(group)>=2 for end in group]
        if ends:
            channels.append(Channel(np.vstack((points,points[0])),sorted(ends,key=lambda e:(e.center[1],e.center[0])),section_between_flanks(points)))
    return sorted(channels,key=lambda c:tuple(c.outline.min(axis=0)))


def channel_details(pdf,meta,layout,page):
    from matplotlib import pyplot as plt
    from profile_sheet import full_view
    from part_drawing import DIM,DIM_LW,INK,THIN,WIDE,nominal,sheet
    panels=[(i,channel,start) for i,channel in enumerate(layout.channels,1) for start in range(0,len(channel.ends),6)]
    for first in range(0,len(panels),2):
        fig,ax=sheet(pdf,meta,'CLOSED CHANNEL DETAILS',page,'NTS')
        ax.text(29,268,'Flat-end centres in mm from the left and bottom limits of the full profile.  +X right, +Y up.',fontsize=9)
        for j,(i,ch,start) in enumerate(panels[first:first+2]):
            x=29+190*j
            ax.text(x,257,f'C{i}  ·  ENCLOSED CUTOUT',fontsize=10,weight='bold')
            ax.text(x+4,245,'FULL PROFILE',fontsize=7.5,color=DIM)
            origin,scale=full_view(ax,layout,(x+3,143,53,95),grey=True)
            ax.plot(*(origin+scale*ch.outline).T,color=INK,lw=WIDE)
            limits=np.array([ch.outline.min(axis=0),ch.outline.max(axis=0)])
            corner,far=origin+scale*limits
            ax.add_patch(plt.Rectangle(corner-2,*(far-corner+4),fill=False,edgecolor=DIM,lw=DIM_LW,linestyle='dashed'))
            ax.text(x+68,245,f'DETAIL C{i}',fontsize=7.5,color=DIM)
            scale=min(71/max(limits[1,0]-limits[0,0],.001),102/max(limits[1,1]-limits[0,1],.001))
            at=lambda xy:np.array([x+100,187])+scale*(xy-limits.mean(axis=0))
            ax.plot(*at(ch.outline).T,color=INK,lw=WIDE)
            if ch.passage:
                a,b=ch.passage
                p,q=at(a),at(b)
                ax.annotate('',q,p,arrowprops=dict(arrowstyle='<->',color=DIM,lw=DIM_LW,shrinkA=0,shrinkB=0,mutation_scale=5))
                y=(p[1]+q[1])/2
                ax.annotate(nominal(np.linalg.norm(b-a))+' mm',xy=(p+q)/2,xytext=(x+68,y+6),
                            ha='right',va='center',fontsize=8,
                            arrowprops=dict(arrowstyle='-',color=DIM,lw=DIM_LW))
            ends=ch.ends[start:start+6]
            # Sorted label gutter keeps the identifiers distinct even when ends share a height.
            heights=[at(end.center)[1] for end in ends]
            for k in range(1,len(heights)):heights[k]=max(heights[k-1]+6,heights[k])
            heights=np.array(heights)-max(0,heights[-1]-240)
            for k,(end,h) in enumerate(zip(ends,heights),start+1):
                p=at(end.center)
                ax.plot(*p,'+',color=DIM,mew=.7,ms=5)
                ax.annotate(f'{i}.{k}',p,xytext=(x+148,h),fontsize=8,ha='left',va='center',
                            arrowprops=dict(arrowstyle='-',lw=DIM_LW,color=DIM,shrinkB=1))
            top,step=126,8
            cols=[x,x+32,x+75,x+118,x+172]
            for cx in cols:ax.plot([cx,cx],[top-step*(len(ends)+1),top],color=DIM,lw=DIM_LW)
            for r in range(len(ends)+2):ax.plot([cols[0],cols[-1]],[top-step*r]*2,color=DIM,lw=DIM_LW)
            for cx,title in zip(cols,('End','Centre X','Centre Y','End width')):
                ax.text(cx+2,top-step/2,title,weight='bold',fontsize=8,va='center')
            for k,end in enumerate(ends,1):
                cx,cy=end.center-layout.lo
                for left,value in zip(cols,(f'{i}.{start+k}',nominal(cx),nominal(cy),nominal(end.width))):
                    ax.text(left+2,top-step*(k+.5),value,fontsize=9,va='center')
        pdf.savefig(fig)
        plt.close(fig)
        page+=1
    return page
