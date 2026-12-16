"""Reversible removal is scoped to the current project and preserves all surviving references."""
import gzip
import json
import os
from pathlib import Path
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'work'))


def run():
    import cad_history as cad
    import projects
    projects.initialize()
    with projects.database() as db:
        pid=projects.create(db,'Configurable fixture')
        solid=dict(name='Stand',tip=1,features=[dict(id='blank',type='block',args=dict(width=10,depth=8,height=4))])
        r=cad.commit(db,pid,dict(base=0,component='plate',definition=solid,message='Base'),'Test')
        r=cad.commit(db,pid,dict(base=r,component='shim',definition=dict(solid,name='Shim',placement=dict(origin=[0,0,4],parent='plate')),message='Shim'),'Test')
        r=cad.commit(db,pid,dict(base=r,component='next',definition=dict(name='Next shim',instanceOf='shim',placement=dict(origin=[0,0,8],parent='plate')),message='Spare shim'),'Test')
        original=r
        def fail(keys,expected):
            try:cad.commit(db,pid,dict(base=r,message='Removal',removeComponents=keys),'Test')
            except ValueError as exc:assert expected in str(exc),exc
            else:raise AssertionError(keys)
        fail(['plate'],'shim');fail(['shim'],'next');fail(['absent'],'existing')
        axes=[dict(id='travel',label='Travel',kind='slide',axis=[1,0,0],roots=['shim'],reference=0,stations=[0,10])]
        r=cad.commit(db,pid,dict(base=r,message='Movable shim',adjustments=axes),'Test')
        fail(['shim','next'],'Operating adjustment Travel')
        r=cad.commit(db,pid,dict(base=r,message='Retire adjustment',adjustments=[]),'Test')
        before=r;r=cad.commit(db,pid,dict(base=r,message='Remove redundant shims',removeComponents=['shim','next']),'Test')
        assert set(cad.rev(db,pid,r)[1]['parts'])=={'plate'}
        assert set(cad.rev(db,pid,before)[1]['parts'])=={'plate','shim','next'}
        assert [o['id'] for o in json.loads(gzip.decompress(cad.project_scene(db,pid,r,'riding')))]==['plate']
        r=cad.move_history(db,pid,r,'undo','Test')
        assert set(cad.rev(db,pid,r)[1]['parts'])=={'plate','shim','next'}
        r=cad.move_history(db,pid,r,'redo','Test');assert set(cad.rev(db,pid,r)[1]['parts'])=={'plate'}
        empty=cad.commit(db,pid,dict(base=r,message='Restart design',removeComponents=['plate']),'Test')
        assert cad.rev(db,pid,empty)[1]['parts']=={} and len(cad.rev(db,pid,original)[1]['parts'])==3
    print('Dependent and adjusted occurrences protected; bulk removal, empty revision, original history and undo/redo verified.')


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as d:
        os.environ['BOARD_WORK_DATA']=d
        run()
