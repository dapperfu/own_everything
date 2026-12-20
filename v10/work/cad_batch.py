"""One revision per design step (9 Dec 2026): a project agent saves every component a step changes in ONE revision.

  {base, message, changes: [ {component, definition} | {component, edit} | {removeComponents: [...]} | {joints: [...], positions: [...]} ]}
  (the earlier {adjustments: [...]} is still taken and saved as joints: cad_history.save_joints)

Each change goes through cad_history.commit (the same validation, kernel rebuild and dependants as a single edit), in order, inside
one write transaction; the intermediate revisions are then folded into a single one (its parent: the head the step started from,
its changed set: the union). A failing change rolls the whole step back and names the change. Conflict handling: a stale base is
rebased onto the head when the revisions saved since then touched none of the step's components; otherwise the step is refused
with the components and the revisions that changed them, so the agent reads only those again."""
import json
import time

import cad_history as cad
import projects as P

MAX_CHANGES = 60


def touched(change):
    keys = set()
    if isinstance(change.get('component'), str):
        keys.add(change['component'])
    if isinstance(change.get('removeComponents'), list):
        keys.update(k for k in change['removeComponents'] if isinstance(k, str))
    for axis in change.get('adjustments') or []:
        if isinstance(axis, dict):
            keys.update(k for k in axis.get('roots') or [] if isinstance(k, str))
    for joint in change.get('joints') or []:          # (a joint's moving roots, as the earlier axes' roots)
        if isinstance(joint, dict) and isinstance(joint.get('child'), list):
            keys.update(k for k in joint['child'] if isinstance(k, str))
    return keys


def commit_batch(db, pid, payload, actor):
    """-> {revision, components, steps, rebased}"""
    if not isinstance(payload, dict) or set(payload) - {'base', 'message', 'changes'}:
        raise ValueError('design_step: {base, message, changes: [...]} (each change as for edit, without base and message).')
    changes = payload.get('changes')
    if not isinstance(changes, list) or not 1 <= len(changes) <= MAX_CHANGES:
        raise ValueError(f'changes: 1 to {MAX_CHANGES} component changes.')
    for i, change in enumerate(changes, 1):
        if not isinstance(change, dict) or {'base', 'message', 'restore'} & set(change):
            raise ValueError(f'change {i}: an edit without base, message or restore (one step saves one revision).')
    message = P.clean(payload.get('message'), 180, 'a change description')
    keys = set().union(*(touched(c) for c in changes))
    if not db.in_transaction:
        db.execute('BEGIN IMMEDIATE')
    head = db.execute('SELECT max(id) FROM cad_revision WHERE project=?', (pid,)).fetchone()[0] or 0
    base = payload.get('base')
    rebased = None
    if base != head:
        if type(base) is not int or base < 0 or base > head:
            raise P.Conflict(f'base: the revision you read (the head is r{head}).')
        since = [dict(id=r['id'], message=r['message'], changed=set(json.loads(r['changed'])))
                 for r in db.execute('SELECT id,message,changed FROM cad_revision WHERE project=? AND id>? ORDER BY id', (pid, base))]
        clash = [(r['id'], r['message'], sorted(keys & r['changed'])) for r in since if keys & r['changed']]
        if clash:
            raise P.Conflict('Conflict: since r%d, ' % base + '; '.join('r%d (%s) changed %s' % (rid, msg[:60], ', '.join(k[:40] for k in ks[:6]))
                                                                        for rid, msg, ks in clash[:6]) +
                             '. Read those components again with component and resend the step on base r%d.' % head)
        rebased = dict(base=base, onto=head, revisions=[r['id'] for r in since])
    start = db.execute('SELECT max(id) FROM cad_revision').fetchone()[0] or 0
    current = head
    for i, change in enumerate(changes, 1):
        label = change.get('component') or ('remove ' + ', '.join(change.get('removeComponents') or [])[:60] if change.get('removeComponents') else
                                            'joints' if 'joints' in change else 'adjustments')
        try:
            current = cad.commit(db, pid, dict(change, base=current, message=message), actor)
        except P.Conflict as exc:
            raise P.Conflict(f'change {i} ({label}): {exc}') from exc
        except KeyError as exc:
            raise ValueError(f'change {i} ({label}): the field {exc} is missing (edit.kind, definition.features[].type, a mate\'s part...). '
                             'Compare it with editExample from design.') from exc
        except (ValueError, LookupError, TypeError) as exc:
            raise ValueError(f'change {i} ({label}): {exc}') from exc
    rows = db.execute('SELECT id,changed FROM cad_revision WHERE project=? AND id>? ORDER BY id', (pid, start)).fetchall()
    changed = sorted(set().union(*(set(json.loads(r['changed'])) for r in rows)))
    if len(rows) > 1:
        snapshot = db.execute('SELECT snapshot FROM cad_revision WHERE id=?', (rows[-1]['id'],)).fetchone()[0]
        db.execute('DELETE FROM cad_revision WHERE project=? AND id>?', (pid, start))
        current = db.execute('INSERT INTO cad_revision(project,parent,actor,message,created,snapshot,changed) VALUES(?,?,?,?,?,?,?)',
                             (pid, head or None, P.clean(actor, 80, 'an author'), message, time.time(), snapshot, json.dumps(changed))).lastrowid
    return dict(revision=current, components=changed, steps=len(changes), rebased=rebased)
