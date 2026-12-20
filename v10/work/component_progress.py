#!/usr/bin/env python3
"""component_progress.py: each component's real-life progress (11 Dec), one record per component per project.

Kept in the local data (the projects database under v10/work/data, never a tracked file): needed, quoted, ordered (the supplier, the order date and
the expected date), printing or making, made or received, in stock, fitted, with a short history (who, when). The BOM shows it as its Status column
(the counts per status at its top, a filter by status); each Manufacturing row shows it as a chip; both change it in place. A component without a
record is needed. Nothing moves a status backwards by itself: the hooks below only move a part forward.

  - A print job sent to a connected printer puts its bed's parts in printing; the printer reporting the job's file complete makes them printed
    (job_sent from the printer route; watch reads the printer of every unfinished job, at most once every 30 s per project, in the background).
  - A supplier quote recorded for a component moves it from needed to quoted (quoted, from the quote route).
  - Recording an order (the status menu's Ordered…, or --status ordered below) sets ordered with its supplier, order date and expected date.

The one documented way in, for the page, the agents and the project chat (all three call set_status):
  GET  /p/<project>/manufacturing/progress
       -> {statuses: [{id, label}], records: {<component>: {status, supplier, orderDate, expected, note, by, updated, history, version}}}
  POST /p/<project>/manufacturing/progress   (the page's X-Project-Token)
       {"component": "<id>" or "components": ["<id>", ...], "status": "<id>", "supplier": "", "orderDate": "YYYY-MM-DD",
        "expected": "YYYY-MM-DD", "note": "", "version": <the record's version, refuses a stale write; leave it out to write over the latest>}
  python3 v10/work/component_progress.py status <project> [<component> ...] [--status ordered --supplier JLCPCB --order-date 2026-12-11
                                           --expected 2026-12-20 --note "..." --by "<agent>"]      (no --status: prints the records)
  python3 v10/work/log.py progress ...   (the same command)
  the project chat: its component_status tool (project_chat.py)
A component is its CAD id (a BOM row stands for all its instances: the page writes each of them); a bought line with no CAD id is 'line:<its name>'
(the first 150 characters of the name).
"""
import json
import re
import sys
import threading
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import projects as P

STATUSES = (('needed', 'Needed'), ('quoted', 'Quoted'), ('ordered', 'Ordered'), ('making', 'Printing or making'),
            ('made', 'Made or received'), ('stock', 'In stock'), ('fitted', 'Fitted'))
ORDER = {key: i for i, (key, _) in enumerate(STATUSES)}
HISTORY = 12                 # the short history kept per record
COMPONENT = re.compile(r'[^\x00-\x1f\x7f]{1,160}')


def schema(db):
    db.execute("""CREATE TABLE IF NOT EXISTS component_progress(project TEXT NOT NULL, component TEXT NOT NULL, version INTEGER NOT NULL,
        data TEXT NOT NULL, PRIMARY KEY(project, component))""")
    db.execute("""CREATE TABLE IF NOT EXISTS component_progress_job(job TEXT PRIMARY KEY, project TEXT NOT NULL, printer TEXT NOT NULL,
        file TEXT NOT NULL, parts TEXT NOT NULL, state TEXT NOT NULL, created REAL NOT NULL)""")


def statuses():
    return [dict(id=key, label=label) for key, label in STATUSES]


def records(db, pid):
    schema(db)
    out = {}
    for row in db.execute('SELECT component, version, data FROM component_progress WHERE project=?', (pid,)):
        out[row[0]] = dict(json.loads(row[2]), version=row[1])
    return out


def read(db, pid):
    watch(pid)
    return dict(statuses=statuses(), records=records(db, pid))


def _day(value, label):
    if value in (None, ''):
        return ''
    try:
        return date.fromisoformat(value).isoformat()
    except (TypeError, ValueError):
        raise ValueError(f'Enter the {label} as a date (YYYY-MM-DD).')


def _text(value, limit, label):
    if value in (None, ''):
        return ''
    return P.clean(value, limit, label)


def set_status(db, pid, components, status, *, supplier=None, orderDate=None, expected=None, note=None, by='owner', version=None, step_note=''):
    """Set one status on these components (a BOM row: all its instances). Returns their records. step_note: a line in the history only."""
    schema(db)
    if status not in ORDER:
        raise ValueError('Choose a status: ' + ', '.join(ORDER) + '.')
    if isinstance(components, str):
        components = [components]
    if not isinstance(components, list) or not 1 <= len(components) <= 400 or not all(isinstance(c, str) and COMPONENT.fullmatch(c) for c in components):
        raise ValueError('Name the component (its CAD id, or line:<name> for a bought line).')
    components = list(dict.fromkeys(components))
    if version is not None and (type(version) is not int or len(components) != 1):
        raise ValueError('Reload the status before changing it.')
    supplier, note = _text(supplier, 80, 'the supplier'), _text(note, 300, 'a note')
    ordered, expected = _day(orderDate, 'order date'), _day(expected, 'expected date')
    if status == 'ordered':
        ordered = ordered or date.today().isoformat()
        if expected and expected < ordered:
            raise ValueError('The expected date is before the order date.')
    elif (ordered or expected) and status != 'ordered':
        raise ValueError('An order date and an expected date go with ordered.')
    if supplier and status == 'needed':
        raise ValueError('A needed component has no supplier yet: set quoted or ordered with it.')
    who = _text(by, 60, 'who changed it') or 'owner'
    now = time.time()
    saved = {}
    for component in components:
        row = db.execute('SELECT version, data FROM component_progress WHERE project=? AND component=?', (pid, component)).fetchone()
        current, data = (row[0], json.loads(row[1])) if row else (0, {})
        if version is not None and version != current:
            raise P.Conflict('This status changed on another device. Reload it before changing it.')
        if status == 'needed':                                         # back to needed: the order is gone
            for key in ('supplier', 'orderDate', 'expected'):
                data.pop(key, None)
        if supplier:
            data['supplier'] = supplier
        if status == 'ordered':
            data['orderDate'] = ordered
            if expected or 'expected' in data:
                data['expected'] = expected
        if note:
            data['note'] = note
        step = dict(status=status, at=round(now), by=who)
        if note or step_note:
            step['note'] = note or step_note
        if status == 'ordered':
            step.update({k: v for k, v in (('supplier', data.get('supplier', '')), ('expected', data.get('expected', ''))) if v})
        data.update(status=status, by=who, updated=round(now), history=(data.get('history', []) + [step])[-HISTORY:])
        raw = json.dumps(data, allow_nan=False)
        if row:
            cur = db.execute('UPDATE component_progress SET data=?, version=version+1 WHERE project=? AND component=? AND version=?',
                             (raw, pid, component, current))
        else:
            cur = db.execute('INSERT OR IGNORE INTO component_progress VALUES(?,?,1,?)', (pid, component, raw))
        if not cur.rowcount:
            raise P.Conflict('This status changed on another device. Reload it before changing it.')
        saved[component] = dict(data, version=current + 1)
    db.commit()
    return saved


def advance(db, pid, components, status, by, note=''):
    """Move these components forward to status (never backwards: a part already further on keeps its own). Returns the ids it moved."""
    schema(db)
    have = records(db, pid)
    moving = [c for c in dict.fromkeys(components) if ORDER[have.get(c, {}).get('status', 'needed')] < ORDER[status]]
    if moving:
        set_status(db, pid, moving, status, by=by, step_note=note)
    return moving


def http(db, pid, payload=None):
    """The manufacturing route's progress action: GET reads every record, POST sets one status."""
    if payload is None:
        return read(db, pid)
    if not isinstance(payload, dict) or set(payload) - {'component', 'components', 'status', 'supplier', 'orderDate', 'expected', 'note', 'version'}:
        raise ValueError('Send component (or components), status and the order details.')
    components = payload.get('components') if 'components' in payload else payload.get('component')
    saved = set_status(db, pid, components, payload.get('status'), supplier=payload.get('supplier'), orderDate=payload.get('orderDate'),
                       expected=payload.get('expected'), note=payload.get('note'), by='owner', version=payload.get('version'))
    return dict(statuses=statuses(), records=saved)


# ---- the hooks: a supplier quote, a print job -------------------------------------------------------------------------------------------------
def quoted(db, pid, component, supplier=''):
    try:
        if component:
            advance(db, pid, [component], 'quoted', 'quote', ('Quote from ' + supplier) if supplier else '')
    except Exception as error:          # the quote is saved; its status waits for the owner
        print('component_progress: quote of %s: %s' % (component, error), file=sys.stderr)


def printer_hook(db, pid, d, state, result):
    """After the printer route acted on a job: sent (print, repeat) -> its bed's parts printing; status -> what the printer reports for it."""
    try:
        row = db.execute('SELECT id, stamp, printer FROM workshop_job WHERE project=? AND id=?', (pid, d.get('id'))).fetchone()
        if not row:
            return
        command = d.get('command')
        if command in ('print', 'repeat'):
            job = row[0] if command == 'print' else db.execute(          # (a repeat is a new job of the same bed)
                'SELECT id FROM workshop_job WHERE project=? AND stamp=? ORDER BY created DESC LIMIT 1', (pid, row[1])).fetchone()[0]
            bed = next((b for b in state.get('beds', []) if b.get('stamp') == row[1]), None)
            job_sent(db, pid, job, row[2], [p['id'] for p in (bed or {}).get('placed', [])])
        elif command == 'status':
            job_status(db, pid, row[0], result)
    except Exception as error:          # the printer did what it was asked; a status that could not be written waits for the next report
        print('component_progress: job %s: %s' % (d.get('id'), error), file=sys.stderr)


def job_sent(db, pid, job, printer, parts):
    """A bed sent to a printer: its parts are printing; watch() makes them printed when the printer reports the job's file complete."""
    schema(db)
    parts = sorted({p for p in parts if isinstance(p, str) and p})
    if not parts:
        return
    db.execute('INSERT OR REPLACE INTO component_progress_job VALUES(?,?,?,?,?,?,?)',
               (job, pid, printer, 'oe-' + job + '.gcode', json.dumps(parts), 'printing', time.time()))
    db.commit()
    advance(db, pid, parts, 'making', 'printer', 'Print job sent')


def job_status(db, pid, job, actual):
    """What a printer reported for a job's file (its telemetry: state, file): printed when complete, stopped when cancelled."""
    schema(db)
    row = db.execute('SELECT parts, file, state FROM component_progress_job WHERE job=? AND project=?', (job, pid)).fetchone()
    if not row or row[2] != 'printing' or not isinstance(actual, dict) or actual.get('file') != row[1]:
        return
    state = str(actual.get('state', '')).lower()
    parts = json.loads(row[0])
    if state in ('complete', 'completed'):
        advance(db, pid, parts, 'made', 'printer', 'Printed')
        db.execute("UPDATE component_progress_job SET state='printed' WHERE job=?", (job,))
    elif state in ('cancelled', 'canceled', 'error'):
        db.execute("UPDATE component_progress_job SET state=? WHERE job=?", (state, job))
    elif state == 'printing':
        advance(db, pid, parts, 'making', 'printer', 'Printing')
    db.commit()


_WATCHED = {}
_WATCH_LOCK = threading.Lock()


def watch(pid, every=30):
    """Ask the printer of each unfinished job of this project how its file is doing, in the background, at most once every 30 s."""
    with _WATCH_LOCK:
        if time.time() - _WATCHED.get(pid, 0) < every:
            return
        _WATCHED[pid] = time.time()
    with P.database() as db:
        schema(db)
        jobs = db.execute("SELECT job, printer FROM component_progress_job WHERE project=? AND state='printing' AND created>?",
                          (pid, time.time() - 3 * 86400)).fetchall()
    if jobs:
        threading.Thread(target=_ask_printers, args=(pid, [tuple(j) for j in jobs]), daemon=True).start()


def _ask_printers(pid, jobs):
    import print_devices as dev
    import workshop as W
    for job, printer in jobs:
        try:
            with P.database() as db:
                machine = W.find_machine(db, printer)
            if not machine.get("url") or not dev.may_read(machine["url"]):
                continue                       # (a scratch copy of the dashboard reads printers on this computer only, as workshop.status does)
            actual = dev.telemetry(machine)
            with P.database() as db:
                job_status(db, pid, job, actual)
        except Exception as error:             # an unreachable printer leaves the parts as they are; the next read asks again
            print('component_progress: printer of job %s: %s' % (job, error), file=sys.stderr)


# ---- the command line (agents) -----------------------------------------------------------------------------------------------------------
def main(argv=None):
    import argparse
    ap = argparse.ArgumentParser(prog='component_progress.py', description='A component\'s real-life progress (needed, quoted, ordered, '
                                 'making, made, stock, fitted), the same records the BOM and Manufacturing show.')
    sub = ap.add_subparsers(dest='cmd', required=True)
    st = sub.add_parser('status', help='print or set the status of components of a project')
    st.add_argument('project', help='the project id (folding-board for the board)')
    st.add_argument('components', nargs='*', help='CAD ids (or line:<name> for a bought line); none: every record')
    st.add_argument('--status', choices=list(ORDER), help='the new status (leave out to print)')
    st.add_argument('--supplier', default=None)
    st.add_argument('--order-date', default=None, help='YYYY-MM-DD (ordered: today when left out)')
    st.add_argument('--expected', default=None, help='YYYY-MM-DD, when the order should arrive')
    st.add_argument('--note', default=None)
    st.add_argument('--by', default='agent', help='who sets it (an agent name)')
    me = sub.add_parser('method', help='list, add or remove a project\'s own manufacturing methods (manufacturers.save_method)')
    me.add_argument('project')
    me.add_argument('action', nargs='?', choices=['list', 'add', 'remove', 'add-maker', 'remove-maker', 'off', 'on'], default='list')
    me.add_argument('value', nargs='?', help='add: the method\'s name; remove, add-maker, remove-maker, off, on: its id (off, on: any method)')
    me.add_argument('--makes', default='', help='what it makes')
    me.add_argument('--made-at', choices=['machines', 'suppliers'], default='suppliers', help='the owner\'s machines or suppliers')
    me.add_argument('--match', default='', help='words that find its components in their process, comma separated (default: its name\'s first word)')
    me.add_argument('--makers', default='', help='its machines or suppliers, comma separated')
    me.add_argument('--name', default='', help='add-maker: the machine\'s or supplier\'s name; remove-maker: its id')
    me.add_argument('--url', default='', help='add-maker: its https website')
    me.add_argument('--note', default='')
    a = ap.parse_args(argv)
    with P.database() as db:
        P.project(db, a.project)
        if a.cmd == 'method':
            import manufacturers as M
            version, _ = M.project_methods(db, a.project)
            if a.action != 'list' and not a.value:
                ap.error('name the method')
            if a.action == 'add':
                result = M.save_method(db, a.project, dict(version=version, add=dict(name=a.value, makes=a.makes, madeAt=a.made_at, match=a.match,
                                                                                      makers=a.makers)))
            elif a.action == 'remove':
                result = M.save_method(db, a.project, dict(version=version, remove=a.value))
            elif a.action == 'add-maker':
                result = M.save_method(db, a.project, dict(version=version, method=a.value, addMaker=dict(name=a.name, url=a.url, note=a.note)))
            elif a.action == 'remove-maker':
                result = M.save_method(db, a.project, dict(version=version, method=a.value, removeMaker=a.name))
            elif a.action in ('off', 'on'):          # (14 Dec) a method turned off or on for this project
                result = M.save_method(db, a.project, {'version': version, a.action: a.value})
            else:
                result = M.methods(db, a.project)
            print(json.dumps(result, indent=1, ensure_ascii=False))
            return 0
        if not a.status:
            have = records(db, a.project)
            print(json.dumps({c: r for c, r in have.items() if not a.components or c in a.components}, indent=1, ensure_ascii=False))
            return 0
        if not a.components:
            ap.error('name the components to change')
        saved = set_status(db, a.project, a.components, a.status, supplier=a.supplier, orderDate=a.order_date, expected=a.expected,
                           note=a.note, by=a.by)
        print(json.dumps(saved, indent=1, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    sys.exit(main())
