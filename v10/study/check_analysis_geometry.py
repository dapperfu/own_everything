"""Check historical fields and a rotated parametric fixture against independent geometry."""
from pathlib import Path
import os,json,re,sys,tempfile
import numpy as np
ROOT=Path(__file__).resolve().parents[1]
sys.path[:0]=[str(ROOT/'work'),str(ROOT/'page'),str(ROOT/'model'),str(ROOT/'study')]


def check_board(html):
    text=Path(html).read_text()
    d=json.JSONDecoder().raw_decode(text[re.search(r'window\.BOARD\s*=\s*(?=\{)',text).end():])[0]
    loads=d['review']['loads'];data=loads['analysis']
    assert len(data['profiles'])==4
    from shapely.geometry import Polygon
    for run,cases in data['runs'].items():
        assert len(cases)==7
        half='front' if run=='front' else 'rear'
        for c in loads['cases']:
            if c['id'] not in cases:assert c['half'] not in (half,'both');continue
            entries=cases[c['id']]['feet']
            assert set(entries)=={str(i) for i,f in enumerate(c['feet']) if f['half']==half}
            for i,rec in entries.items():
                foot=c['feet'][int(i)]
                assert np.allclose(rec['force'],foot['F'],atol=.001) and np.allclose(np.array(rec['at'])[[0,2]],[foot['x'],foot['z']],atol=.002)
                faces=rec['rings'];assert len(faces)>0 and rec['area']>100
                polygon=Polygon(np.array(faces[0])[:,[0,2]])
                for hole in faces[1:]:polygon=polygon.symmetric_difference(Polygon(np.array(hole)[:,[0,2]]))
                assert polygon.is_valid and polygon.area<=rec['area']*1.001
        assert ('LC4_front' in cases)==(half=='front')
    front=data['runs']['front']['LC4_front']['feet'];assert len(front)==2
    assert min(p['at'][0] for p in front.values())>loads['XH']
    assert max(p['at'][1] for p in front.values())>loads['YT']+10
    assert min(p['width'] for p in front.values())>200
    print('21 case/run fields, pressure resultants, deck outlines and the raised forward contact verified.')


def check_project(tmp):
    os.environ['BOARD_WORK_DATA']=tmp
    import projects as P,cad_history as cad
    from project_analysis import scene
    P.initialize()
    with P.database() as db:
        pid=P.create(db,'Fixture analysis')
        defn=dict(name='Load plate',tip=2,features=[
            dict(id='base',type='block',args=dict(width=60,depth=30,height=6)),
            dict(id='bore',type='hole',args=dict(x=30,y=15,diameter=8))],
            placement=dict(origin=[120,30,10],rotation=[0,90,0]),
            loads=[dict(case='Clamp',face='+Z',force=[0,0,-85])])
        first=cad.commit(db,pid,dict(base=0,component='plate',definition=defn,message='Place fixture'),'Test')
        second=cad.commit(db,pid,dict(base=first,component='plate',edit=dict(kind='parameter',feature='base',field='height',value=10),message='Thicken fixture'),'Test')
        for rid,x in [(first,126),(second,130)]:
            data=json.loads(scene(db,pid,rid).read_text())
            load=data['cases']['Clamp'][0]
            assert np.allclose(load['at'],[x,45,-20]) and np.allclose(load['force'],[-85,0,0])
            assert len(load['rings'])==2 and all(abs(p[0]-x)<.001 for r in load['rings'] for p in r)
            assert abs(load['area']-(1800-np.pi*16))<.001
            assert all(data['profiles'][k]['image'] for k in ('XY','XZ','YZ'))
            for key in ('XZ','YZ'):
                view=data['profiles'][key]
                def screen_height(point):
                    return np.dot(view['down'],point)*view['scale']+view['offset'][1]
                assert screen_height([0,0,30])<screen_height([0,0,0]),key
        assert scene(db,pid,first)!=scene(db,pid,second)
        print('Two revisions of a rotated, perforated fixture retain the correct contact face, void and force vector.')


def check_map_binding(folder):
    from case_maps import digest,verified_split
    directory=Path(folder)
    archive=directory/'fea8_maps_front_m.npz'
    np.savez_compressed(archive,values=np.array([.15,.29]))
    row={'case':'LC1','loadEvidence':{'inputs':{'half':'front'}}}
    (directory/'fea8_front_m.json').write_text(json.dumps({'cases':[row],'surfaceMapSha256':digest(archive)}))
    assert verified_split(archive,row)
    assert not verified_split(archive,dict(row,case='LC2'))
    np.savez_compressed(archive,values=np.array([.8,.91]))
    assert not verified_split(archive,row)


if __name__=='__main__':
    check_board(ROOT/'FOLDING_BOARD_V9_FINAL.html')
    with tempfile.TemporaryDirectory() as tmp:check_project(tmp);check_map_binding(tmp)
