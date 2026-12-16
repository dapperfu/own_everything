"""Continuous translating-triangle interference check in the exported ride pose (mm)."""
import re
import numpy as np
from numba import njit

# Coincident faces are intentional at seats. Geometry is quantized for the viewer.
TOL = 0.06


def tree(vertices, indices):
    triangles = np.ascontiguousarray(vertices[indices], dtype=float)
    low, high = triangles.min(axis=1), triangles.max(axis=1)
    centres = (low + high) / 2
    boxes, nodes, order = [], [], []

    def build(ids):
        i = len(nodes)
        lo, hi = low[ids].min(axis=0), high[ids].max(axis=0)
        boxes.append(np.r_[lo, hi])
        nodes.append(None)
        if len(ids) <= 10:
            nodes[i] = (-1, -1, len(order), len(ids))
            order.extend(ids)
        else:
            coord = centres[ids, np.argmax(np.ptp(centres[ids], axis=0))]
            mid = len(ids) // 2
            ids = ids[np.argpartition(coord, mid)]
            nodes[i] = (build(ids[:mid]), build(ids[mid:]), 0, 0)
        return i

    build(np.arange(len(indices)))
    return np.array(boxes), np.array(nodes), triangles[order]


@njit
def overlap(a, b, delta):
    # Intersect the time intervals of overlap on all three world axes.
    t0, t1 = 0., 1.
    for i in range(3):
        lo, hi, speed = b[i] - a[i+3], b[i+3] - a[i], delta[i]
        if abs(speed) < 1e-10:
            if lo > 0 or hi < 0:
                return False
        else:
            u, v = lo / speed, hi / speed
            t0, t1 = max(t0, min(u,v)), min(t1, max(u,v))
            if t0 > t1:
                return False
    return True


@njit
def interval(a, b, axis, delta, t0, t1):
    length = np.sqrt(axis @ axis)
    if length < 1e-9:
        return t0, t1
    amin, amax, bmin, bmax = 1e20, -1e20, 1e20, -1e20
    for k in range(3):
        x, y = a[k] @ axis, b[k] @ axis
        amin, amax, bmin, bmax = min(amin,x), max(amax,x), min(bmin,y), max(bmax,y)
    low, high = bmin - amax + TOL*length, bmax - amin - TOL*length
    if low >= high:
        return 2., -1.
    speed = delta @ axis
    if abs(speed) < 1e-10 * length:
        return (2., -1.) if low >= 0 or high <= 0 else (t0,t1)
    u,v = low/speed, high/speed
    return max(t0,min(u,v)), min(t1,max(u,v))


@njit
def crosses(a,b,delta):
    ea = np.empty((3,3))
    eb = np.empty((3,3))
    for k in range(3):
        ea[k], eb[k] = a[(k+1)%3]-a[k], b[(k+1)%3]-b[k]
    na=np.cross(ea[0],ea[1])
    nb=np.cross(eb[0],eb[1])
    lengths=np.linalg.norm(na)*np.linalg.norm(nb)
    # Parallel faces can meet for a single instant. Positive-area crossing
    # inside the stroke also blocks, even when the side faces coincide.
    if lengths>1e-10 and abs(na@nb)>lengths*(1-1e-10):
        speed=delta@na
        if abs(speed)<1e-9: return False
        t=((b[0]-a[0])@na)/speed
        if t<=0 or t>=1 or min(t,1-t)*abs(speed)<=TOL*np.linalg.norm(na): return False
        for edges in (ea,eb):
            for edge in edges:
                axis=np.cross(na,edge)
                x=a@axis+(delta@axis)*t
                y=b@axis
                if min(x.max(),y.max())-max(x.min(),y.min())<=TOL*np.linalg.norm(axis): return False
        return True
    t0,t1 = interval(a,b,np.cross(ea[0],ea[1]),delta,0.,1.)
    if t0 >= t1: return False
    t0,t1 = interval(a,b,np.cross(eb[0],eb[1]),delta,t0,t1)
    if t0 >= t1: return False
    for i in range(3):
        for j in range(3):
            t0,t1 = interval(a,b,np.cross(ea[i],eb[j]),delta,t0,t1)
            if t0 >= t1: return False
    return True


@njit
def interferes(at, bt, delta):
    ab, an, atr = at
    bb, bn, btr = bt
    stack = [(0,0)]
    while stack:
        i,j = stack.pop()
        if not overlap(ab[i],bb[j],delta): continue
        a,b = an[i],bn[j]
        if a[0] >= 0 and (b[0] < 0 or (ab[i,3:]-ab[i,:3]).sum() >= (bb[j,3:]-bb[j,:3]).sum()):
            stack.append((a[0],j)); stack.append((a[1],j))
        elif b[0] >= 0:
            stack.append((i,b[0])); stack.append((i,b[1]))
        else:
            for ai in range(a[2],a[2]+a[3]):
                for bi in range(b[2],b[2]+b[3]):
                    if crosses(atr[ai],btr[bi],delta): return True
    return False


class Clearance:
    def __init__(self, meshes, parts, holes):
        self.parts={p["id"]:p for p in parts}
        self.threads={(h["fid"],h["part"]) for h in holes if h["ok"] and h["role"]=="tap"}
        self.meshes = meshes
        self.bounds = {k:np.r_[v.min(axis=0),v.max(axis=0)] for k,(v,_,_) in meshes.items()}
        self.trees = {}
        self.cache = {}
        self.open_setup = None

    def hinge_open(self):
        if self.open_setup is None:
            from assembly_pose import posed_meshes,posed_parts
            rows=list(self.parts.values())
            self.open_setup=Clearance(posed_meshes(self.meshes,rows),posed_parts(rows),[])
            self.open_setup.threads=self.threads
        return self.open_setup

    def contact_mesh(self, key, mate, delta):
        p,q=self.parts[key],self.parts[mate]
        spec=re.fullmatch(r'(?:fhcs|shcs|hbolt|bhcsf?|lhcs)_M(\d+)x[\d.]+',p.get('proto',''))          # (9 Dec: every screw kind, the flanged button head too)
        if spec:
            diameter=int(spec[1])
            axis=np.array(p['m'][2::4])
            origin=np.array(p['m'][3::4])
        elif p.get('bom')=='thumbM5' and mate.split('@')[0] in p.get('allow',[]) and mate.startswith('pemh_'):
            # DIN 653 M5 knob, exported as a solid instead of a prototype.
            v=self.meshes[key][0]
            axis=np.array([0.,-1.,0.])
            origin=(v.min(axis=0)+v.max(axis=0))/2
            origin[1]=v[:,1].min()+4
            diameter=5
        else: return key
        if abs(axis@delta)/np.linalg.norm(delta)<.99999: return key
        nut=q.get('proto','') in [f'{t}_M{diameter}' for t in ('nyloc','hnut','fnut')]
        if nut:
            other=np.array(q['m'][3::4])-origin
            nut=abs(np.array(q['m'][2::4])@axis)>.99999 and np.linalg.norm(np.cross(other,axis))<.07
        pair=(key.split('@')[0],mate.split('@')[0])
        pem=pair[1].startswith('pem') and pair[1] in p.get('allow',[])
        bought=(pair[1] in ('st_pin','pin','bar_1','bar_2','brg_i') and pair[1] in p.get('allow',[]))
        if not (nut or pem or bought or pair in self.threads): return key
        virtual=(key,'thread-core')
        if virtual not in self.trees:
            v,t,_=self.meshes[key]
            self.trees[virtual]=tree(thread_core(v,origin,axis,diameter),t)
        return virtual

    def path(self, moving, installed, offset, spin=False, end=(0,0,0)):
        end=np.asarray(end,dtype=float)
        delta = np.array(offset,dtype=float)-end
        shift=np.r_[end,end]
        for k in moving:
            a = self.bounds[k]
            if spin:
                p=self.parts[k]
                turn=(k,'turn')
                if turn not in self.trees:
                    self.trees[turn]=nut_envelope(self.meshes[k][0],np.array(p['m'][3::4]),np.array(p['m'][2::4]),int(p['proto'].split('_M')[1]))
                a=self.trees[turn][0][0]
            nearby = [j for j in sorted(installed - set(moving))
                      if overlap(a+shift,self.bounds[j],delta)]
            for j in nearby:
                key = (k,j,tuple(offset),tuple(end),spin)
                if key not in self.cache:
                    for part in (k,j):
                        if part not in self.trees:
                            self.trees[part] = tree(*self.meshes[part][:2])
                    mk=self.contact_mesh(k,j,delta)
                    mj=self.contact_mesh(j,k,delta)
                    if spin:
                        mk=(k,'turn')
                    at=self.trees[mk]
                    if np.any(end):
                        at=(at[0]+shift,at[1],at[2]+end)
                    self.cache[key] = interferes(at,self.trees[mj],delta)
                if self.cache[key]: return j
        return None


def thread_core(vertices, origin, axis, diameter):
    """Thread crests are smooth cylinders in this CAD. Preserve head and reduce
    only the cylindrical shank for its own matching internal thread."""
    rel=vertices-origin
    axial=rel@axis
    radial=rel-axial[:,None]*axis
    mask=(np.linalg.norm(radial,axis=1)<=diameter*.5+.035) & (axial<=.035)
    out=vertices.copy()
    out[mask]-=.18*radial[mask]
    return out


def nut_envelope(vertices, origin, axis, diameter):
    """Circumscribed annulus contains the entire turning nut, including its corners."""
    u=np.cross(axis,[1,0,0] if abs(axis[0])<.9 else [0,1,0])
    u/=np.linalg.norm(u)
    v=np.cross(axis,u)
    rel=vertices-origin
    z=rel@axis
    count=36
    outer=np.linalg.norm(rel-z[:,None]*axis,axis=1).max()/np.cos(np.pi/count)
    inner=diameter*.42
    angles=np.arange(count)*2*np.pi/count
    cir=np.cos(angles)[:,None]*u+np.sin(angles)[:,None]*v
    points=np.vstack([origin+h*axis+r*cir for r,h in [(outer,z.min()),(outer,z.max()),(inner,z.max()),(inner,z.min())]])
    triangles=[]
    for i in range(4):
        for j in range(count):
            a=i*count+j; b=i*count+(j+1)%count
            c=((i+1)%4)*count+j; d=((i+1)%4)*count+(j+1)%count
            triangles.extend([[a,b,c],[b,d,c]])
    return tree(points,np.array(triangles))
