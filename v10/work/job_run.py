#!/usr/bin/env python3
"""job_run.py — runs a command as a job of the dashboard's JOB REGISTRY (data/jobs/<id>.json): registered with its title and tags when it starts, ended with the
command's exit code (0 done, killed stopped, else failed). The command gets BOARD_JOB (its job's id: a nested job_run.py or log.py job names it as its parent).
  python3 v10/work/job_run.py --title "Check round" --kind check --tags "ws=design parts=a,b" [--changed-parts] [--id ID] -- bash v10/study/check_all.sh
--changed-parts adds the parts of the CAD files changed against git HEAD. If this process itself is killed (-9), serve.py finds its owner gone and marks the job stopped."""
import os, sys, argparse, signal, subprocess
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as W


def main():
    if '--' not in sys.argv: sys.exit('job_run.py: -- <command> is missing')
    k = sys.argv.index('--'); cmd = sys.argv[k + 1:]
    if not cmd: sys.exit('job_run.py: an empty command')
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0]); ap.add_argument('--title', required=True); ap.add_argument('--tags', default='')
    ap.add_argument('--kind', default='script', choices=['script', 'check', 'stress', 'agent']); ap.add_argument('--id', default=None); ap.add_argument('--changed-parts', action='store_true')
    ap.add_argument('--project', default=os.environ.get('BOARD_PROJECT_ID'), help='Register this run in the named CAD project')
    a = ap.parse_args(sys.argv[1:k]); tags = W.job_tags(a.tags)
    project_changed=None
    if a.project:
        import projects
        with projects.database() as db:
            projects.project(db,a.project)
            import cad_history
            revision,_=cad_history.rev(db,a.project,os.environ.get('BOARD_JOB_REVISION'))
            os.environ.update(BOARD_PROJECT_ID=a.project,BOARD_JOB_REVISION=str(revision))
            if a.changed_parts and a.project!=projects.BOARD:
                import cad_history
                records=cad_history.revisions(db,a.project)
                project_changed=records[0]['changed'] if records else []
        if a.project!=projects.BOARD:
            folder=projects.ROOT/'workspaces'/a.project/'work'
            W.JOBS_DIR=str(folder/'jobs')
            os.environ.update(BOARD_JOB_DIRECTORY=W.JOBS_DIR, BOARD_WORK_EVENTS=str(folder/'events.jsonl'))
    if a.changed_parts: tags['parts'] = sorted(set(tags.get('parts') or []) | set(project_changed if project_changed is not None else W.changed_parts()))
    j = W.job_create(a.title, kind=a.kind, tags=tags, parent=os.environ.get('BOARD_JOB', ''), owner_pid=os.getpid(), state='running', step=' '.join(cmd)[:160], id=a.id, revision=revision if a.project else None)
    try:
        p = subprocess.Popen(cmd, env=dict(os.environ, BOARD_JOB=j['id']))
    except OSError as e:
        W.job_end(j['id'], state='failed', result=str(e))
        print(e, file=sys.stderr)
        return 127

    def forward(signum, _frame):
        if p.poll() is None:
            p.send_signal(signum)

    for sg in (signal.SIGTERM, signal.SIGINT, signal.SIGHUP):
        signal.signal(sg, forward)
    rc = p.wait()
    W.job_end(j['id'], state='done' if rc == 0 else 'stopped' if rc < 0 else 'failed', result='exit %d' % rc)
    return rc if rc >= 0 else 128 - rc


if __name__ == '__main__':
    sys.exit(main())
