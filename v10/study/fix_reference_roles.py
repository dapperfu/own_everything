"""Give saved projects' owned and design-around objects their role (10 Dec 2026): the owner's handlebar in the camera mount, the vials
of the desk tray, the lock and frame of the lock holder... were saved as ordinary parts before the role field existed, so they reached
the BOM, the print plan and the drawings. This saves ONE new revision per project in which every master the old hints call a
reference (an owner's, owned, reference, phantom or existing name; an owner-supplied, existing or not-manufactured process;
manufacturing.owner) gets role reference; its maker and source move into its provenance (cad_history edit kind role).
Parts the owner already holds in stock and that are built in (the kart's bearings: "owner already has 4 pcs") keep their role.

  BOARD_WORK_DATA=<data folder> BOARD_WORK_EVENTS=<activity log> python3 v10/study/fix_reference_roles.py [--apply] [project ids]

Without --apply it only lists what it would change. It refuses to run without BOARD_WORK_DATA set explicitly."""
import argparse
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'work'))


def main():
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('projects', nargs='*', help='project ids (default: every project but the board)')
    parser.add_argument('--apply', action='store_true', help='save the revisions (default: list only)')
    args = parser.parse_args()
    if not os.environ.get('BOARD_WORK_DATA') or not os.environ.get('BOARD_WORK_EVENTS'):
        parser.error('set BOARD_WORK_DATA and BOARD_WORK_EVENTS explicitly (the data folder and the activity log this run may change)')
    import cad_batch
    import cad_history as cad
    import project_rules as R
    import projects as P
    P.initialize()
    saved = []
    with P.database() as db:
        ids = args.projects or [r['id'] for r in db.execute('SELECT id FROM project WHERE id!=? ORDER BY created', (P.BOARD,))]
        for pid in ids:
            head, doc = cad.rev(db, pid)
            if not head:
                continue
            parts = doc['parts']
            masters = sorted({p.get('instanceOf') or k for k, p in parts.items() if R.role(p) == 'reference'})
            todo = [k for k in masters if k in parts and parts[k].get('role') != 'reference']
            name = db.execute('SELECT name FROM project WHERE id=?', (pid,)).fetchone()['name']
            for k in todo:
                m = parts[k].get('manufacturing') or {}
                moved = [f for f in R.MAKING if m.get(f)]
                print('%s · %s · r%d · %s "%s"%s' % (pid, name, head, k, parts[k]['name'], (' · moves ' + ', '.join(moved) + ' to provenance') if moved else ''))
            if not (args.apply and todo):
                continue
            result = cad_batch.commit_batch(db, pid, dict(base=head, message="The owner's items are reference objects: fit and clearance only",
                                                          changes=[dict(component=k, edit=dict(kind='role', role='reference')) for k in todo]),
                                            'Builder fix (part roles)')
            db.commit()
            cad.publish_change(db, pid, result['revision'])
            saved.append((pid, head, result['revision'], todo))
            print('  saved r%d (from r%d): %s' % (result['revision'], head, ', '.join(todo)))
    print('%d project revision(s) saved.' % len(saved) if args.apply else 'List only: rerun with --apply to save.')


if __name__ == '__main__':
    main()
