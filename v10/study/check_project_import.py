"""Verify that saved CAD imports as native project history with its motion and configuration."""
import copy
import json
import os
from pathlib import Path
import tempfile
import sys

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'work'))


def run(folder):
    import cad_history as cad
    import projects
    from project_import import document, import_if_needed
    from project_view import pack, IDENTITY

    projects.initialize()
    triangle=dict(id='main',v=[[0,0,0],[4,0,0],[0,2,0]],f=[[0,1,2]])
    model,packed=pack([triangle],{'main':{'kit':'public','rear':'plain','mass_g':1.4}})
    template=model['parts'][0]
    second=copy.deepcopy(template)
    second.update(id='detail+',proto='fitting',m=[1,0,0,10,0,1,0,20,0,0,1,30])
    model['protos']['fitting']=second.pop('mesh')
    model['parts'].append(second)
    kin=dict(bodies=['project'],seq=IDENTITY,steer=IDENTITY,fold=[0],tilt=[0],steerFrom=0,steerStep=1,steps=[],mech=[])
    source=folder/'original.html'
    def archive(up_axis=None):
        data=dict(parts=model,kin=kin)
        if up_axis:data['project']={'upAxis':up_axis}
        return ('<script>window.BOARD='+json.dumps(data)+';</script>'
                '<script id="meshdata" type="application/octet-stream">'+packed+'</script>').encode()
    source.write_bytes(archive())
    parts,geo,motion=document(source.read_bytes())
    assert motion['upAxis']=='Y' and document(archive('Z'))[2]['upAxis']=='Z'
    try:document(archive('invalid'))
    except ValueError:pass
    else:raise AssertionError('Unknown coordinate convention entered the model.')
    key=next(k for k in parts if parts[k].get('source_id')=='detail+')
    assert geo[key]['v']==[[10,20,30],[14,20,30],[10,22,30]]
    assert parts[key]['kit']=='public' and parts[key]['rear']=='plain' and motion['kin']==kin
    with projects.database() as db:
        pid=projects.create(db,'Imported assembly')
        link=projects.attach_model(db,pid,source)
        head,doc=cad.rev(db,pid)
        assert link['viewer']==f'/p/{pid}/' and set(doc['parts'])==set(parts)
        assert json.loads((cad.review_folder(pid,head)/'motion.json').read_text())==motion
        assert import_if_needed(db,pid,source)==head
        assert projects.model_path(pid).read_bytes()==source.read_bytes()
        kin['steer']=''
        source.write_bytes(archive())
        try:
            projects.attach_model(db,pid,source)
        except ValueError:
            pass
        else:
            raise AssertionError('Incomplete motion entered project history')
        assert cad.rev(db,pid)[0]==head and projects.model_path(pid).read_bytes()!=source.read_bytes()
        kin['steer']=IDENTITY
        source.write_bytes(archive('Z'))
        native_pid=projects.create(db,'Native coordinate round trip')
        native_head=import_if_needed(db,native_pid,source)
        assert cad.rev(db,native_pid,native_head)[1]['upAxis']=='Z'
        native=cad.append(db,pid,head,doc,'Designer','Saved native edit',set())
        assert import_if_needed(db,pid,source)==native
    print('Archived placement, configuration, native project links, invalid motion and independent edits verified.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as temp:
        os.environ['BOARD_WORK_DATA']=temp
        run(Path(temp))
