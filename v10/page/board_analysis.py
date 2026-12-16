"""Publish the board's FEA boundary conditions on its CAD profiles, using saved case meshes."""
import hashlib
import json
from pathlib import Path
import numpy as np
from skfem.quadrature import get_quadrature_tri

from analysis_geometry import profile

RUNS={'front':'front_m','rear':'rear_m','plain':'rear_plain'}


def foot_region(vertices,triangles,foot):
    import fea8 as solver
    from fem8 import boundary_rings
    # Exported FEA faces are sorted node triples. Orient their connected skin
    # before selecting the deck top, including inclined portions of the shell.
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import breadth_first_order
    directed=triangles[:,[0,1,1,2,2,0]].reshape(-1,2)
    undirected=np.sort(directed,axis=1);order=np.lexsort((undirected[:,1],undirected[:,0]))
    if len(order)%2 or not np.array_equal(undirected[order[::2]],undirected[order[1::2]]):raise ValueError('The deck surface is open.')
    pairs=order.reshape(-1,2);a,b=(pairs[:,i]//3 for i in (0,1))
    sign=np.where(directed[:,0]<directed[:,1],1,-1)
    relation=-sign[pairs[:,0]]*sign[pairs[:,1]]
    graph=coo_matrix((np.r_[relation,relation],(np.r_[a,b],np.r_[b,a])),shape=(len(triangles),len(triangles))).tocsr()
    queue,parents=breadth_first_order(graph,0,directed=False)
    if len(queue)!=len(triangles):raise ValueError('The analysis deck must have a single closed skin.')
    signs=np.ones(len(queue));children=queue[1:];mult=np.asarray(graph[parents[children],children]).ravel()
    for child,value in zip(children,mult):signs[child]=signs[parents[child]]*value
    v=vertices.astype(float);points=v[triangles]
    cross=np.cross(points[:,1]-points[:,0],points[:,2]-points[:,0])*signs[:,None]
    if np.einsum('ij,ij->',cross,points[:,0])<0:cross=-cross
    area2=np.linalg.norm(cross,axis=1);normals=cross[:,1]/area2
    faces=triangles;m=points.mean(axis=1).T
    x,y,z=foot['x'],foot['y'],foot['z'];force=-foot['F'][1]
    ref,weights=get_quadrature_tri(3);bary=np.vstack([1-ref.sum(axis=0),ref])
    for width,limit in solver.foot_windows():
        mask=solver.foot_facets(m,normals,x,z,width)
        if not mask.any():continue
        tri=faces[mask];q=np.einsum('tvc,vk->ctk',v[tri],bary)
        w=area2[mask,None]*weights
        k,peak,ok=solver.foot_pressure(q,w,x,z,force,limit)
        if ok:
            # Resultant and first moments use exactly the solver's integration rule.
            pressure=np.maximum(0,k[0]+k[1]*(q[0]-x)+k[2]*(q[2]-z))
            measured=float(np.sum(w*pressure))
            anchor=np.einsum('ctk,tk->c',q,w*pressure)/measured
            return dict(rings=boundary_rings(v,tri),facets=len(tri),area=float(area2[mask].sum()/2),
                        at=anchor.tolist(),force=[0,-measured,0],width=2*width)
    raise ValueError('The case pressure cannot be balanced on this deck surface.')


def profiles(parts,meshes):
    cache={};out={}
    for kit in ('mine','public'):
        for rear in ('frame','plain'):
            keys=tuple(p['id'] for p in parts if p['id'] in meshes and p.get('kit') in (None,kit) and p.get('rear') in (None,rear))
            if keys not in cache:
                set_={key:meshes[key] for key in keys}
                cache[keys]={view:profile(set_,[1,0,0],down,axis) for view,down,axis in
                            [('side',[0,-1,0],[0,0,1]),('top',[0,0,1],[0,1,0])]}
            out[kit+'-'+rear]=cache[keys]
    return out


def attach(loads,parts,meshes,out,runs,files=None):
    from case_maps import page_id
    legacy=json.loads(Path(__file__).with_name('legacy_load_maps.json').read_text())
    data=dict(profiles=profiles(parts,meshes),runs={})
    out=Path(out)
    for run,suffix in RUNS.items():
        valid=runs.get(run,{})
        if not valid.get('ok') or not valid.get('maps'):continue
        half='front' if run=='front' else 'rear'
        deck='deck_'+half[0];directory=out/'cases'/run
        if not (directory/'index.json').is_file():continue
        index=json.loads((directory/'index.json').read_text())
        report_path=out/('fea8_'+suffix+'.json')
        envelope_path=out/('fea8_maps_'+suffix+'.npz')
        if files:
            report_path,envelope_path=map(Path,files(run))
        if not report_path.is_file() or not envelope_path.is_file():continue
        report_hash=hashlib.sha256(report_path.read_bytes()).hexdigest()
        registered=legacy.get(report_hash,{})
        manifest_path=directory/'manifest.json'
        manifest=json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
        report=json.loads(report_path.read_text());rows=report['cases']
        if report.get('surfaceMapSha256') and hashlib.sha256(envelope_path.read_bytes()).hexdigest()!=report['surfaceMapSha256']:continue
        sets={};surface_cache={}
        with np.load(envelope_path,allow_pickle=False) as envelope:
            for c in loads['cases']:
                key=c['id'];path=directory/(key+'.npz')
                if c['half'] not in (half,'both') or not path.is_file() or key not in index:continue
                matched=[row for row in rows if page_id(row['case'],run)==key]
                if not matched or sorted(index[key])!=sorted(row['case'] for row in matched):continue
                digest=hashlib.sha256(path.read_bytes()).hexdigest()
                records=[row.get('loadEvidence') for row in matched]
                if manifest.get('report')==report_hash and manifest.get('maps',{}).get(key)==digest and all(records):
                    if any(r['inputs']!=c['inputs'][half] or r['feet']!=records[0]['feet'] for r in records):continue
                    from fem8 import split_pinched          # (10 Dec) a run's recorded outlines as simple loops (older runs traced pinches as figure eights)
                    feet={i:dict(f,rings=[loop for ring in f.get('rings',[]) for loop in split_pinched(ring)]) for i,f in records[0]['feet'].items()}
                    for f in feet.values():          # (and their contact width across the deck, measured, where the record has none: a run's evidence carries none)
                        if 'width' not in f and f['rings']:f['width']=round(float(np.ptp(np.array([p for ring in f['rings'] for p in ring])[:,2])),3)
                    sets[key]=dict(feet=feet,digest=digest);continue
                inputs=hashlib.sha256(json.dumps(c['inputs'][half],sort_keys=True).encode()).hexdigest()
                if registered.get(key)!=[digest,inputs]:continue
                with np.load(path,allow_pickle=False) as saved:
                    if set(saved.files)!=set(envelope.files) or any(not np.array_equal(saved[k],envelope[k]) for k in saved.files if not k.endswith('__s')):continue
                    xyz=saved[deck+'__p'];tri=saved[deck+'__t'];feet={}
                    for i,f in enumerate(c['feet']):
                        if f['half']!=half:continue
                        cachekey=(f['x'],f['z'],f['F'][1])
                        if cachekey not in surface_cache:surface_cache[cachekey]=foot_region(xyz,tri,f)
                        feet[str(i)]=surface_cache[cachekey]
                sets[key]=dict(feet=feet,digest=digest)
        data['runs'][run]=sets
    loads['analysis']=data
    return loads
