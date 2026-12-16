"""Check append-only project undo, redo, new branches and stale requests."""
import os
from pathlib import Path
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'work'))


def run():
    import cad_history as cad
    import projects as p
    p.initialize()
    with p.database() as db:
        pid=p.create(db,'Undo fixture')
        def change(base,name):
            # Real revisions keep their immutable snapshot, including the empty project.
            _,doc=cad.rev(db,pid,base)
            doc['release']=name
            return cad.append(db,pid,base,doc,'Generator',name,[])
        def move(base,action):
            return cad.move_history(db,pid,base,action,'Dashboard')
        a=change(0,'first');b=change(a,'second')
        first=move(b,'undo');blank=move(first,'undo')
        assert cad.rev(db,pid,blank)[1]['release']==''
        assert not cad.navigation(db,pid,blank)['undo']
    with p.database() as db:
        assert cad.navigation(db,pid,blank)['redo']['label']=='first'
        ra=move(blank,'redo');rb=move(ra,'redo')
        assert cad.rev(db,pid,rb)[1]==cad.rev(db,pid,b)[1]
        assert not cad.navigation(db,pid,rb)['redo']
        try:move(ra,'undo')
        except p.Conflict:pass
        else:raise AssertionError('A stale client changed the project.')
        fresh=change(move(rb,'undo'),'branch')
        assert not cad.navigation(db,pid,fresh)['redo']
        unbranch=move(fresh,'undo')
        assert cad.rev(db,pid,unbranch)[1]==cad.rev(db,pid,a)[1]
        assert cad.navigation(db,pid,unbranch)['redo']['label']=='branch'
        assert cad.rev(db,pid,b)[1]['release']=='second'


if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:
        os.environ['BOARD_WORK_DATA']=folder;run()
    print('CAD undo/redo history verified.')
