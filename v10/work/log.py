#!/usr/bin/env python3
"""log.py — the work dashboard from the command line (for the owner, Claude and the agents; stdlib only; works with or without serve.py running).
  log.py event --actor claude --kind edit --stage CAD --text "rear plate: 2 mm wider" [--parts drv,rplt] [--file v10/model/cad8_rear.py] [--case "LC2 side load"] [--result pass]
  log.py issues [--status open]          the issues, newest change first
  log.py show 0003                       one issue with its thread, and the parts its pen marks point at
  log.py reply 0003 "text" [--status "ready for review"] [--snapshot shot.png]
  log.py status 0003 "in progress"
  log.py job create --title "Stress run v10d" --kind stress|script|check|agent --tags "parts=a,b ws=analysis half=front base=v10d" [--N 22] [--owner-pid PID] [--id ID]
                                  (prints the job's id: the JOB REGISTRY, data/jobs/<id>.json, read by the dashboard; the owner is this command's parent unless given)
  log.py job update ID [--state running|waiting] [--n 5] [--N 22] [--step "short text"] [--tags "parts=c"]   ·   log.py job end ID [--state done|failed|stopped] [--result "..."]
  log.py changed                  the part ids of the CAD files changed against git HEAD
  log.py issue create "belt guard: thread locker on the M6 screws" --parts belt_guard --status open [--text "the owner's words"] [--by "box agent"] [--snapshot data/snaps/snap_….png]
                                         an issue from what the owner said (author claude): it shows in ISSUES as TO APPROVE until they press APPROVE (or CLOSE);
                                         linked to the work that wrote it (--by, --sid: your agent or session id's first 8 characters)
  log.py sel                             the part the owner has selected in the page: its id, name, the point they clicked (mm), the view, its CAD file
TASKS ON THE DASHBOARD (10 Dec; the platform's standard, also in AGENTS.md): the owner sees TASKS, never agents: what is being done to which parts.
  log.py task start "Stress test the front half" --ws analysis --parts P0,crown --now "LC3 of 22 solving" [--progress 0.1] [--state working|testing|blocked]
                                         opens a task and prints its id (several open tasks per agent are fine: one per real piece of work). It is one circle on
                                         its parts in its tab and one row in Activity. The standard (refused otherwise, with what to add): a title of at most 6 plain
                                         words (no ids, files or internal labels), the ONE tab (design, analysis, bom, assembly, manufacturing; builder: work on the
                                         dashboard itself), the parts when the work is on components, --now: what happens now, at most 80 characters
  log.py task update <id> [--now "..."] [--progress 0.6] [--state testing] [--parts a,b] [--title "..."]      log.py task end <id> [--state done|failed] [--now "result"]
  log.py task list                       the open tasks and those ended in 12 h
  log.py pic out/case3_stress.png --task <id> --parts P0 --kind stress --what "LC3 von Mises"
                                         a picture on the task's card (the newest shows; e.g. the first stress map as soon as the run has one). Without --task a picture
                                         goes to the open task on the same parts
  log.py focus display dcjack --what "moving the display 1.3 mm" [--actor "box agent"] [--ws design]
                                         (the older note) one task per actor on these parts, its title the first 6 plain words of --what: it pulses in the page while it is
                                         open. log.py focus --actor "box agent" (no ids) ends it. Optional: --progress 0..1 --state working|testing|blocked|done
  log.py pic out/forces_bar2.png --parts bar_2,rail_fl --kind plot --what "bending along bar 2, LC2"
                                         a picture's sidecar (<picture>.json): its parts, its kind (render, plot, stress, drawing, qa) and what it shows. The LIVE tab
                                         shows render / plot / stress / drawing pictures (qa ones only on request); a click lights its parts up in 3D
  log.py plan plan.json   (or: ... | log.py plan -)    the coordinator's step list for NOW: [{title, state done|running|next|blocked, who, eta, note}] or {title, steps}
  log.py job a1b2c3d4 "Dashboard v4"     a worker's job title in NOW and on its marker (an agent id prefix or a worktree tag; "" removes it)
  log.py pair [--port 8765]              (6 Dec) a pairing link for a phone on the home Wi-Fi: one use, valid 30 minutes, printed with this Mac's Wi-Fi address
                                         and with its .local name (the same code: whichever opens first pairs). The phone keeps a device key in a cookie until
                                         it is revoked (the page's Settings, DEVICES). Pairing links are made only on this Mac.
MANUFACTURING (11 Dec; the same records the BOM's Status column and Manufacturing's chips show, component_progress.py documents the endpoint):
  log.py progress <project> [<component> ...] [--status needed|quoted|ordered|making|made|stock|fitted] [--supplier JLCPCB] [--order-date 2026-12-11]
                  [--expected 2026-12-20] [--note "..."] [--by "<agent>"]      a component's real-life progress (no --status: prints the records)
  log.py method <project> [list | add "<name>" --makes "..." --made-at machines|suppliers --match "words" --makers "a, b" | remove <id>
                  | add-maker <id> --name "..." [--url https://...] | remove-maker <id> --name <maker id> | off <id> | on <id>]      a project's own manufacturing
                  method; off / on: any method turned off or on for the project (the agent designs only with those on)
The owner can PAUSE a task from its card (control.py denies the tool calls of the agents serving it until they resume). Their MESSAGE about a task goes to the main
chat, the coordinator, with the task attached ('Message from <owner> about the task "<title>" (...)'): the coordinator decides and tells the agents. Do what it says, or say why not.
When the owner says 'this part', 'this one' or 'here', run python3 v10/work/log.py sel first. Before working on parts, open a task with log.py task start.
An edit pulses only the part whose add(...) call it changed (hook.py; allow= / into= / holes= lists name neighbours, not the part); an edit outside every part's call pulses nothing.
Statuses: open, in progress, ready for review, closed, reopened. Agents write as claude; only the owner closes, in the page. 'ready for review' needs
v10/study/check_all.sh run on exactly this design (the issue keeps that proof)."""
import sys, os, re, argparse, json, base64, math, time
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as W


def _png(path):
    return ('data:image/png;base64,' + base64.b64encode(open(path, 'rb').read()).decode()) if path else None


def _xyz(p): return '(%.1f, %.1f, %.1f)' % tuple(p)


def _joints(vp):
    """(18 Dec) a saved view's named position and joint values, when it carries them; '' for a view that carries only its fold"""
    named = ['position %s' % vp['position']] if vp.get('position') else []
    if isinstance(vp.get('joints'), dict) and vp['joints']: named.append('joints ' + ', '.join('%s %s' % kv for kv in sorted(vp['joints'].items())))
    return ' · '.join(named)


def _ago(t):
    s = max(0, time.time() - t)
    return 'just now' if s < 60 else '%d min ago' % (s // 60) if s < 3600 else '%d h %d min ago' % (s // 3600, s % 3600 // 60)


def marks(mk):
    """one line per pen mark: the parts under a view mark's start, end and middle (ray-cast in the page when the issue was made), a model mark's parts"""
    out = []
    for n, s in enumerate(mk.get('strokes2d') or [], 1):
        H = {h['at']: h for h in s.get('hits') or []}; P = s.get('points') or []; a, b = H.get('start'), H.get('end')
        span = max((math.dist(p, q) for p in P[::4] for q in P[::4]), default=0) if len(P) > 2 else 0
        loop = len(P) >= 8 and span > 0 and math.dist(P[0], P[-1]) < 0.25 * span           # it ends where it began: drawn around something
        if loop and H.get('mid'): w = 'around %s %s' % (H['mid']['id'], _xyz(H['mid']['xyz']))
        elif a and b and a['id'] != b['id']: w = 'from %s %s to %s %s, %.0f mm apart' % (a['id'], _xyz(a['xyz']), b['id'], _xyz(b['xyz']), math.dist(a['xyz'], b['xyz']))
        elif a or b or H.get('mid'): h = a or b or H['mid']; w = 'on %s %s' % (h['id'], _xyz(h['xyz']))
        else: w = 'on nothing (no part under it)' if 'hits' in s else 'not resolved (an issue from before 4 Dec)'
        out.append('view mark %d: %s' % (n, w))
    for n, s in enumerate(mk.get('strokes3d') or [], 1): out.append('model mark %d: on %s' % (n, ', '.join(s.get('parts') or []) or 'nothing'))
    return out


def sel():
    s = json.load(open(W.SELECTION)) if os.path.exists(W.SELECTION) else {}
    if not s.get('id'): print('nothing selected'); return 0
    i = s['id']; base = i.split('@')[0]; name = ''
    if os.path.exists(W.PARTS_JSON): name = next((p.get('name') or '' for p in json.load(open(W.PARTS_JSON))['parts'] if p['id'] == i), '')
    name = re.split(r'[(:]', name)[0].strip(' ,')
    print(i + (' · ' + name if name else ''))
    if s.get('at'): print('at %s mm (CAD frame: x from the rear axle forward, y up, z to the right; riding pose)' % _xyz(s['at']))
    vp = s.get('vp') or {}
    print('view: %s · %s%s' % (vp.get('view') or 'free', _joints(vp) or 'fold %.2f' % float(vp.get('fold') or 0), (' · isolated ' + ', '.join(vp['isolated'][:12])) if vp.get('isolated') else ''))
    try: files = sorted(f for f, ids in W.part_map().items() if base in ids)
    except (OSError, ValueError): files = []
    print('CAD file: ' + (', '.join(files) if files else 'not in the part map (data/cad_parts.json)'))
    print('selected ' + _ago(s.get('t') or 0))
    return 0


def focus(a):
    """the parts an agent works on now (kind 'focus'): the page pulses them with its name and what it does; no ids clears its focus"""
    ids = [i for x in a.ids for i in x.split(',') if i.strip()]; ids = list(dict.fromkeys(i.strip() for i in ids))
    bad = [i for i in ids if not re.match(r'^[A-Za-z0-9_@-]{1,80}$', i)]
    if bad: raise ValueError('not part ids: %s' % ', '.join(bad))
    what = ' '.join(a.what.split())
    if ids and not what: raise ValueError('say what you do to them: --what "<one line>"')
    known = set()
    if ids and os.path.exists(W.PARTS_JSON): known = {q for p in json.load(open(W.PARTS_JSON))['parts'] for q in (p['id'], p['id'].split('@')[0])}
    pr = None if a.progress in (None, '') else float(a.progress)
    if pr is not None and not 0 <= pr <= 1: raise ValueError('--progress: a number from 0 to 1')
    if a.state and a.state not in W.FOCUS_STATES: raise ValueError('--state: one of %s' % ', '.join(W.FOCUS_STATES))
    t = W.focus_task(a.actor, ids, what, pr, a.state, a.stage, a.ws or None)          # (10 Dec) the focus is a task (one per actor): the dashboard shows tasks
    W.add_event(a.actor, 'focus', a.stage, what or 'focus cleared', parts=ids[:80], progress=pr, state=a.state if ids else None, task=t['id'] if t else None)
    print('%s: %s' % (a.actor, ('%s · %s%s' % (', '.join(ids), what, ' · %s%s' % (a.state or 'working', ' %d %%' % round(pr * 100) if pr is not None else ''))) if ids else 'focus cleared') + (' · task %s' % t['id'] if t else ''))
    new = [i for i in ids if known and i not in known]
    if new: print('not in the page\'s model yet (they pulse once it is rebuilt): %s' % ', '.join(new), file=sys.stderr)
    return 0


def _task_line(t):
    return 'task %s · %s · %s · %s · %s%s' % (t['id'], t['title'], t.get('ws') or '-', ', '.join(t.get('parts') or []) or 'no parts', t.get('state'),
                                             ' %d %%' % round(t['progress'] * 100) if t.get('progress') is not None else '')


def task(a):
    """(10 Dec) log.py task start|update|end|list: the tasks the owner sees (THE TASK STANDARD: common.task_standard refuses what breaks it)"""
    v, rest = a.args[0], a.args[1:]
    if v == 'start':
        title = a.title or ' '.join(rest)
        t = W.task_start(title, a.ws, a.now, W.task_standard(parts=a.parts or '', need=())['parts'], a.progress, a.state or 'working', actor=a.actor)
        known = set()
        if t['parts'] and os.path.exists(W.PARTS_JSON): known = {q for p in json.load(open(W.PARTS_JSON))['parts'] for q in (p['id'], p['id'].split('@')[0])}
        new = [i for i in t['parts'] if known and i not in known]
        if new: print('not in the page\'s model yet (they show once it is rebuilt): %s' % ', '.join(new), file=sys.stderr)
        print(_task_line(t)); return 0
    if v in ('update', 'end'):
        if not rest: raise ValueError('log.py task %s <id> ... (log.py task start prints the id)' % v)
        if v == 'end': t = W.task_end(rest[0], a.state or 'done', a.now)
        else: t = W.task_update(rest[0], title=a.title, ws=a.ws, now=a.now, parts=a.parts, progress=a.progress, state=a.state)
        print(_task_line(t)); return 0
    if v == 'list':
        L = [t for t in W.task_list(since=time.time() - W.TASK_RECENT)]
        for t in L: print(_task_line(t) + (' · now: ' + t['now'] if t.get('now') and t.get('state') not in W.TASK_END else ''))
        if not L: print('no tasks')
        return 0
    raise ValueError('log.py task start|update|end|list')


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] in (['progress'], ['method']):          # (11 Dec) a component's real-life progress and a project's own methods: component_progress.py
        import component_progress
        return component_progress.main(['status' if argv[0] == 'progress' else 'method'] + argv[1:])
    if argv[:1] == ['suppliers']:          # (11 Dec 22:10) the supplier catalog, installed suppliers, sourcing aims, the agent's pick: supplier_catalog.py
        import supplier_catalog
        return supplier_catalog.main(argv[1:])
    ap = argparse.ArgumentParser(prog='log.py', description=__doc__.split('\n')[0]); sub = ap.add_subparsers(dest='cmd', required=True)
    e = sub.add_parser('event'); e.add_argument('--actor', default='claude'); e.add_argument('--kind', default='note'); e.add_argument('--stage', default='')
    e.add_argument('--text', required=True); e.add_argument('--parts', default=''); e.add_argument('--file', default=''); e.add_argument('--case', default=''); e.add_argument('--result', default='')
    i = sub.add_parser('issues'); i.add_argument('--status', default=''); i.add_argument('--json', action='store_true')
    s = sub.add_parser('show'); s.add_argument('id')
    r = sub.add_parser('reply'); r.add_argument('id'); r.add_argument('text'); r.add_argument('--author', default='claude', choices=['claude']); r.add_argument('--status', default=None); r.add_argument('--snapshot', default='')
    t = sub.add_parser('status'); t.add_argument('id'); t.add_argument('status'); t.add_argument('--author', default='claude', choices=['claude'])
    ic = sub.add_parser('issue'); ic.add_argument('action', choices=['create']); ic.add_argument('title'); ic.add_argument('--text', default=''); ic.add_argument('--parts', default='')
    ic.add_argument('--status', default='open', choices=['open', 'in progress']); ic.add_argument('--snapshot', default=None); ic.add_argument('--by', default=os.environ.get('BOARD_AGENT') or 'claude'); ic.add_argument('--sid', default='')
    sub.add_parser('sel')
    f = sub.add_parser('focus'); f.add_argument('ids', nargs='*'); f.add_argument('--what', default=''); f.add_argument('--stage', default='')
    f.add_argument('--actor', default=os.environ.get('BOARD_AGENT') or 'claude'); f.add_argument('--progress', default=None); f.add_argument('--state', default=''); f.add_argument('--ws', default='')
    g = sub.add_parser('pic'); g.add_argument('path'); g.add_argument('--parts', default=''); g.add_argument('--kind', default='plot', choices=list(W.PIC_KINDS)); g.add_argument('--what', default='')
    g.add_argument('--actor', default=os.environ.get('BOARD_AGENT') or 'claude'); g.add_argument('--task', default='')
    tk = sub.add_parser('task'); tk.add_argument('args', nargs='+'); tk.add_argument('--ws', default=None); tk.add_argument('--now', default=None); tk.add_argument('--parts', default=None)
    tk.add_argument('--progress', default=None); tk.add_argument('--state', default=None); tk.add_argument('--title', default=None); tk.add_argument('--actor', default=os.environ.get('BOARD_AGENT') or 'claude')
    pl = sub.add_parser('plan'); pl.add_argument('file', nargs='?', default='-')
    j = sub.add_parser('job'); j.add_argument('args', nargs='+'); j.add_argument('--title', default=''); j.add_argument('--kind', default='script'); j.add_argument('--tags', default='')
    j.add_argument('--parent', default=os.environ.get('BOARD_JOB', '')); j.add_argument('--owner-pid', type=int, default=0); j.add_argument('--state', default=''); j.add_argument('--n', type=int, default=None)
    j.add_argument('--N', type=int, default=None); j.add_argument('--step', default=''); j.add_argument('--result', default=None); j.add_argument('--id', default='')
    sub.add_parser('changed')
    pr = sub.add_parser('pair'); pr.add_argument('--port', type=int, default=W.PORT)
    a = ap.parse_args(argv)
    if a.cmd == 'pair':
        code, exp = W.pair_code(); ip = W.wifi_ip()
        W.add_event('dashboard', 'pair', 'dashboard', 'pairing link made (log.py pair, one use, 30 min)')
        print('pairing link: one use, valid until %s (30 minutes)' % time.strftime('%H:%M', time.localtime(exp)))
        for x in W.pair_links(code, a.port, ip): print('  ' + x)
        if not ip: print('the Wi-Fi has no address now: the link works once it has one', file=sys.stderr)
        return 0
    if a.cmd == 'pic':
        rec = W.pic_note(a.path, W._parts(a.parts), a.kind, a.what, a.actor)
        tid = a.task
        if not tid and rec['parts'] and a.kind != 'qa':                  # (10 Dec) no --task: the open task on the same parts, the newest
            P = set(rec['parts']); tid = next((t['id'] for t in sorted(W.task_list(), key=lambda t: -(t.get('created') or 0)) if t.get('state') not in W.TASK_END and P & set(t.get('parts') or [])), '')
        if tid: W.task_pic(tid, a.path)
        W.add_event(a.actor, 'pic', '', rec['what'] or os.path.basename(a.path), parts=rec['parts'][:40], file=os.path.abspath(a.path).replace(W.REPO + '/', '').replace(os.path.expanduser('~'), '~'), pkind=a.kind, task=tid or None)
        print('%s: %s · %s%s%s' % (os.path.basename(a.path), a.kind, ', '.join(rec['parts']) or 'no parts', ' · ' + rec['what'] if rec['what'] else '', ' · on task %s' % tid if tid else '')); return 0
    if a.cmd == 'task': return task(a)
    if a.cmd == 'plan':
        rec = W.write_plan(json.load(sys.stdin if a.file == '-' else open(a.file)))
        W.add_event(a.actor if hasattr(a, 'actor') else 'claude', 'plan', 'planning', '%s: %d steps (%s)' % (rec['title'], len(rec['steps']), ', '.join('%d %s' % (sum(1 for s in rec['steps'] if s['state'] == k), k) for k in W.PLAN_STATES)))
        for s in rec['steps']: print({'done': '✓', 'running': '●', 'next': '○', 'blocked': '✕'}[s['state']], s['title'], ('· ' + s['who']) if s['who'] else '', ('· ' + s['eta']) if s['eta'] else '')
        if not rec['steps']: print('%s: no steps' % rec['title'])
        return 0
    if a.cmd == 'changed': print(','.join(W.changed_parts())); return 0
    if a.cmd == 'job':
        v = a.args[0]
        if v == 'create':                                                  # (6 Dec) the registry: data/jobs/<id>.json; prints the id
            j = W.job_create(a.title or ' '.join(a.args[1:]), kind=a.kind, tags=a.tags, parent=a.parent, owner_pid=a.owner_pid or os.getppid(), state=a.state or 'running',
                             progress={k: x for k, x in (('n', a.n), ('N', a.N)) if x is not None}, step=a.step, id=a.id or None); print(j['id']); return 0
        if v in ('update', 'end'):
            if len(a.args) < 2: print('log.py job %s <id> ...' % v, file=sys.stderr); return 2
            if v == 'end': j = W.job_update(a.args[1], state=a.state or 'done', step=a.step or None, result=a.result if a.result is not None else '', n=a.n, N=a.N)
            else: j = W.job_update(a.args[1], state=a.state or None, n=a.n, N=a.N, step=a.step or None, tags=a.tags or None, result=a.result)
            print('%s %s %s' % (j['id'], j['state'], j.get('progress') or '')); return 0
        if len(a.args) != 2: print('log.py job create|update|end ..., or log.py job <agent id or worktree tag> <title>', file=sys.stderr); return 2
        d = W.set_title(a.args[0], a.args[1]); print('%s: %s' % (a.args[0], d.get(a.args[0], 'removed'))); return 0
    if a.cmd == 'event':
        ev = W.add_event(a.actor, a.kind, a.stage, a.text, parts=[p for p in a.parts.split(',') if p], file=a.file, case=a.case, result=a.result)
        print(json.dumps(ev)); return 0
    if a.cmd == 'sel': return sel()
    if a.cmd == 'issue':
        q = W.new_issue(a.title, a.text, 'claude', W._parts(a.parts), snapshot=_png(a.snapshot), status=a.status, work=dict(by=a.by, sid=a.sid))          # (6 Dec: --snapshot, a PNG: e.g. one from the chat, data/snaps)
        print('#%s %s: %s%s · waits for %s APPROVE in the page' % (q['id'], q['topic']['status'], q['topic']['title'], ' [%s]' % ', '.join(q['components']['selection']) if q['components']['selection'] else '', W.LS.owners())); return 0
    if a.cmd == 'focus': return focus(a)
    if a.cmd == 'issues':
        L = sorted(W.list_issues(), key=lambda q: q['topic']['modified_date'], reverse=True)
        if a.status: L = [q for q in L if q['topic']['status'] == a.status]
        if a.json: print(json.dumps(L, indent=1)); return 0
        for q in L:
            last = q['comments'][-1] if q['comments'] else None
            print('#%s  %-16s %s  %s%s' % (q['id'], q['topic']['status'], q['topic']['modified_date'][:16].replace('T', ' '), q['topic']['title'],
                                         ('   [%s]' % ', '.join(q['components']['selection'][:6])) if q['components']['selection'] else ''))
            if last: print('       last: %s: %s' % (last['author'], last['comment'][:120]))
        if not L: print('no issues')
        return 0
    if a.cmd == 'show':
        q = W.load_issue(a.id); T = q['topic']
        print('#%s %s\nstatus: %s · opened %s by %s · changed %s by %s' % (q['id'], T['title'], T['status'], T['creation_date'], T['creation_author'], T['modified_date'], T['modified_author']))
        if T['description']: print('\n' + T['description'])
        if q['components']['selection']: print('\nparts: ' + ', '.join(q['components']['selection']))
        vp = q.get('viewpoint') or {}
        print('view: %s · %s · kit %s · rear %s · colour %s%s' % (vp.get('view') or 'free', _joints(vp) or 'fold %s' % vp.get('fold'), vp.get('kit'), vp.get('rear'), vp.get('col'), (' · isolated ' + ', '.join(vp['isolated'])) if vp.get('isolated') else ''))
        mk = q.get('markup') or {}; print('markup: %d strokes on the view, %d on the model; snapshot: %s' % (len(mk.get('strokes2d', [])), len(mk.get('strokes3d', [])), W.issue_path(q['id'], q['snapshot']) if q.get('snapshot') else 'none'))
        for line in marks(mk): print('  ' + line)
        for c in q['comments']: print('\n%s · %s%s\n  %s' % (c['author'], c['date'][:16].replace('T', ' '), ' · ' + W.issue_path(q['id'], c['snapshot']) if c.get('snapshot') else '', c['comment']))
        return 0
    if a.cmd in ('reply', 'status') and a.status == 'closed': raise ValueError('only %s closes, in the page' % W.LS.owner())
    if a.cmd == 'reply':
        q = W.update_issue(a.id, status=a.status, comment=a.text, author=a.author, snapshot=_png(a.snapshot)); print('#%s %s · %d comments' % (q['id'], q['topic']['status'], len(q['comments']))); return 0
    if a.cmd == 'status':
        q = W.update_issue(a.id, status=a.status, author=a.author); print('#%s %s' % (q['id'], q['topic']['status'])); return 0


if __name__ == '__main__':
    try: sys.exit(main())
    except (ValueError, OSError) as ex: print('log.py: %s' % ex, file=sys.stderr); sys.exit(2)
