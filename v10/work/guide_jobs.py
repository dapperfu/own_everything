"""One detached guide build per format/revision, shared by the console, viewer and download."""
import fcntl
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

import cad_history as cad

FORMATS={'viewer','posed-viewer','view','pdf'}
WORKER_LIMIT=30*60


def atomic_json(path,data):
    with tempfile.NamedTemporaryFile('w',dir=path.parent,delete=False) as out:
        temporary=Path(out.name)
        try:
            json.dump(data,out,allow_nan=False,separators=(',',':'))
            out.flush()
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:temporary.replace(path)
    finally:temporary.unlink(missing_ok=True)


def result(folder,fmt):
    marker=folder/(fmt+'.json')
    if not marker.is_file():return None
    if fmt!='pdf':return marker
    name=json.loads(marker.read_bytes()).get('pdf')
    if not name:raise ValueError('Connect two components before exporting assembly instructions.')
    path=(folder/name).resolve()
    if folder.resolve() not in path.parents or not path.is_file():raise ValueError('The completed assembly PDF is unavailable.')
    with path.open('rb') as pdf:
        if pdf.read(5)!=b'%PDF-':raise ValueError('The completed assembly PDF is unavailable.')
        pdf.seek(max(0,path.stat().st_size-1024))
        if b'%%EOF' not in pdf.read():raise ValueError('The completed assembly PDF is incomplete.')
    return path


def superseded(pid,revision,explicit):
    if explicit.is_file():return False
    import projects
    with projects.database() as db:
        head=db.execute('SELECT max(id) FROM cad_revision WHERE project=?',(pid,)).fetchone()[0]
    return head is not None and head!=revision


def ensure(pid,revision,fmt,folder,*,retry=False,latest_only=False):
    if fmt not in FORMATS:raise ValueError('Unsupported assembly format.')
    folder.mkdir(parents=True,exist_ok=True)
    state_file=folder/(fmt+'.status.json')
    explicit=folder/(fmt+'.requested')
    if not latest_only and not explicit.is_file():explicit.touch()

    with (folder/(fmt+'.worker.lock')).open('a') as lock:
        try:fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            status=json.loads(state_file.read_bytes()) if state_file.is_file() else {}
            phase='queued' if status.get('state')=='queued' else 'building'
            details={}
            if phase=='building' and not (folder/'stations.json').is_file() and (folder/'checking.json').is_file():
                details=json.loads((folder/'checking.json').read_bytes())
            return dict(state=phase,revision=revision,**details),None
        try:file=result(folder,fmt)
        except (ValueError,TypeError):
            if not retry:return dict(state='failed',revision=revision,error='The saved guide output is incomplete. Retry to rebuild it.'),None
            # Only discard our generated format marker. A new job can safely
            # reuse the revision's checked stations and recreate the export.
            (folder/(fmt+'.json')).unlink(missing_ok=True)
            file=None
        if file:return dict(state='ready',revision=revision),file
        if latest_only and superseded(pid,revision,explicit):return dict(state='superseded',revision=revision),None
        previous=json.loads(state_file.read_bytes()) if state_file.is_file() else {}
        if previous.get('state') in ('queued','building'):
            previous=dict(state='failed',revision=revision,error='The assembly worker stopped before publishing a result.')
            atomic_json(state_file,previous)
        if previous.get('state')=='failed' and not retry:return previous,None
        status=dict(state='queued',revision=revision)
        atomic_json(state_file,status)
        try:
            import closing          # (15 Dec) it ends when the builder closes, and builds again at the next request
            closing.own(subprocess.Popen([sys.executable,__file__,pid,str(revision),fmt,str(folder),str(lock.fileno())],
                                         pass_fds=(lock.fileno(),),start_new_session=True,stdin=subprocess.DEVNULL,
                                         stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL),'guide',pid)
        except OSError:
            status=dict(state='failed',revision=revision,error='Could not start the assembly worker.')
            atomic_json(state_file,status)
        return status,None


def request(pid,revision,fmt,*,wait=0,retry=False,latest_only=False):
    folder,_=cad.assembly_cache(pid,revision)
    deadline=time.monotonic()+wait
    delay=.12
    while True:
        status,file=ensure(pid,revision,fmt,folder,retry=retry,latest_only=latest_only)
        retry=False
        remaining=deadline-time.monotonic()
        if status['state'] not in ('building','queued') or remaining<=0:return status,file
        time.sleep(min(delay,remaining))
        delay=min(1.,delay*1.6)


def work(pid,revision,fmt,folder,lock):
    state=folder/(fmt+'.status.json')
    try:
        # Keep the lock in the kernel process too. An interrupted supervisor
        # cannot start a second solve while the first one still has the geometry.
        with (folder.parent.parent/'guide-render.lock').open('a') as slot:
            fcntl.flock(slot,fcntl.LOCK_EX)
            if superseded(pid,revision,folder/(fmt+'.requested')):
                atomic_json(state,dict(state='superseded',revision=revision))
                return
            atomic_json(state,dict(state='building',revision=revision))
            run=subprocess.run([cad.cad_python(),str(Path(__file__).with_name('project_assembly.py')),pid,str(revision),fmt,folder.name],
                               stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE,
                               pass_fds=(lock.fileno(),slot.fileno()),timeout=WORKER_LIMIT)
        if run.returncode:
            last=run.stderr.decode(errors='replace').strip().splitlines()
            detail=last[-1].removeprefix('ValueError: ') if last and last[-1].startswith('ValueError: ') else 'Could not complete the CAD calculation.'
            raise ValueError(detail[:350])
        if not result(folder,fmt):raise ValueError('The worker finished without publishing an assembly result.')
        atomic_json(state,dict(state='ready',revision=revision))
    except subprocess.TimeoutExpired:
        atomic_json(state,dict(state='failed',revision=revision,error='The assembly calculation reached its 30-minute limit. Review the project geometry before retrying.'))
    except (ValueError,OSError) as exc:
        error=str(exc) if isinstance(exc,ValueError) else 'Could not store the assembly result.'
        atomic_json(state,dict(state='failed',revision=revision,error=error))
    finally:lock.close()


if __name__=='__main__':
    pid,r,fmt,directory,descriptor=sys.argv[1:]
    import closing
    # (15 Dec) ended by the builder's close: 'stopped', so the next request builds it again (a worker that just disappeared reads as failed)
    closing.on_close(lambda:atomic_json(Path(directory)/(fmt+'.status.json'),dict(state='stopped',revision=int(r))))
    closing.follow()          # (app mode) its server gone: it ends the same way
    work(pid,int(r),fmt,Path(directory),os.fdopen(int(descriptor),'a'))
