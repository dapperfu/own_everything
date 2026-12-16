#!/usr/bin/env python3
"""serve.py — the work dashboard: serves the review page live on http://127.0.0.1:8765/ and, for paired devices only, on this Mac's Wi-Fi address (stdlib only).
  python3 v10/work/serve.py [--port 8765] [--no-browser] [--no-lan]
  GET  /                              the review page (v10/FOLDING_BOARD_V9_FINAL.html, read on every request: a rebuilt page shows at once)
  GET  /api/state                     recent events (1500), the stress server's queue (server_watch.py), the issues, this design's fingerprint and its checks, the owner's review checkpoint,
                                      the newest pictures (300) and the watched folders
  GET  /api/stream                    server-sent events: ev (a new event), img (a new picture), issue (an issue changed), jobs (the queue changed), design (the design or its checks
                                      changed), page (a new build)
  GET  /api/chat                      CHAT (v5): the coordinator's conversation, text only (the owner's messages and its replies, never tool calls): the newest session transcript
                                      straight in ~/.claude/projects/<this project>/ (subagents' are in sub-folders), the last 80
  GET  /api/casemap?half=&case=&qs=   ANALYSIS (5 Dec): one load case's own stress maps, v10/out/cases/<half>/<case>.npz (half front, rear or plain; case the loads case's id), read when the
                                      page asks, packed as build8.py packs the envelope (positions in steps of qs): a little-endian header length, the header (JSON), the data. None yet: 204
  POST /api/snap                      CHAT (6 Dec): {png: a PNG data URL of the 3D view with its markup} -> data/snaps/snap_<date>_<time>_<hex>.png, also listed in data/images.jsonl
                                      (HISTORY shows it; /api/img?r=snaps&p=<name> serves it) -> {name, path}; a message then names its path, and /api/console/send {text, snaps: [names]}
                                      hands the console those PNGs as image blocks
  GET  /api/running                   (6 Dec) the JOB REGISTRY's running and waiting jobs (data/jobs/<id>.json, each written by whoever started the job, with its tags,
                                      AT CREATION: log.py job create|update|end, job_run.py, hook.py for an Agent call, campaign_wait.sh with stress_stream.py): {now, running,
                                      counts}. A running or waiting job whose owner_pid is gone (checked when the registry changes and once a minute) becomes stopped,
                                      'owner gone'. /api/state carries the registry (the last 24 hours) and the stream sends 'reg' when it changes. Nothing is scanned.
                                      (10 Dec) TASKS, what the owner sees (common.task_view: declared tasks, log.py task; one fallback task per job no task covers;
                                      a Workflow's agents each their own job and task, never the run's): /api/state carries them (tasks) and the stream sends 'tasks'.
                                      POST /api/control {action 'pause'|'resume', task, targets} pauses the agents serving a task; POST /api/inbox {.., tasks} carries
                                      the tasks attached to a message (the page's chips) to the coordinator
  GET|POST /api/settings              SETTINGS (5 Dec): {model}, the model the in-browser console (next) starts agents with: data/settings.json (not this VS Code session)
  GET  /api/usage                     SETTINGS: tokens per day (7 days) and per job today from this project's transcripts (sessions and subagents), the stress server's hours and USD per day
  GET  /order/<folder>/<file>          BOM (5 Dec): a file of v10/ORDER (DXF, STEP, STL downloaded; a PDF opens inline): only files inside it (real paths: a link out is refused), never hidden ones; read-only
  GET  /api/img?r=<folder>&p=<path>&s=t|f   a picture inside a watched folder: s=t a small cached JPEG thumbnail (macOS sips), s=f the picture itself. Anything else: 404
  POST /api/issues                    {title, text, parts, viewpoint, markup, snapshot (PNG data URL), author} -> data/issues/<id>/issue.json + snapshot.png
  PATCH /api/issues/<id>              {status, comment, author, snapshot}: status open -> in progress -> ready for review -> closed, or reopened; comments from owner or claude
  POST /api/reviewed                  {prints: {id: [geometry crc, mass g, cg]}, first}: the owner's review checkpoint -> data/reviewed.json {t, design, prints}
  POST /api/selection                 {id, at, vp}: the part selected in the page and the point clicked on it -> data/selection.json (log.py sel)
  POST /api/control                   PAUSE {action 'pause', target {sid, actor, main, label}, parts, note, minutes} or RESUME {action 'resume', id}: data/control.json (control.py)
  POST /api/loads                     LOADS (v5): the owner's edit of a load case {case, text, feet [{x, z, kN}], g} -> data/loads_edit.json + a message to the coordinator (fea8.py unchanged)
  POST /api/inbox                     MESSAGE / SKETCH {to, parts, text, sketch (PNG data URL)}: data/inbox.jsonl (+ data/sketches/<id>.png); hook.py hands it to that agent once
  GET  /api/approvals                 (9 Dec) the APPROVALS QUEUE of the board (approvals.py: data/approvals/<id>.json): open items and those ended in 24 h, the setting, the
                                      services; /api/state carries it and the stream sends 'approvals' when the queue changes. GET /api/approvals/<id>/file/<name>: a saved result
  POST /api/approvals                 a new item (an agent or a script; approvals.py add is the usual way) · POST /api/approvals/<id>/approve|decline, /api/approvals/approve-all
                                      {ids}, /api/approvals/settings {autoQuotes}: the owner's click only (the token, and a same-origin browser request with an Origin)
  GET  /api/server                    (12 Dec) {started, stale, changed, held}: has the code under this server, or under the running console, changed since it
                                      started (CodeWatch)? NEEDS YOU then shows 'The builder was updated' with RESTART; held: why the last RESTART did not go ahead
  POST /api/restart {project}         (12 Dec) RESTART: the owner's click only (the board's token, or the project page's with its project, and an Origin);
                                      202, then a console with old code ends when idle (the next message starts the new code) and the server runs again as it
                                      was started (os.execv; launchd's job starts it if that fails); the page waits for a new 'started' and reloads. 409 {error}
                                      while a stress run runs here or that console is answering (the item says why). Never by itself while the owner works
CONSOLE (5 Dec): the page's own Claude session, console.py (its own process: the Claude Agent SDK in v10/work/.venv; started here on the first message, it outlives a restart
of this server); serve.py talks to it over its Unix socket (common.console_sock()) and streams what it writes (data/console/stream.jsonl):
  GET  /api/console/stream?token=     server-sent events 'c' (one line of the stream each, its seq as the event id: a reconnect resumes after Last-Event-ID; first the current
                                      conversation, text deltas folded into their final blocks) and 'proc' {up} every 3 s
  GET  /api/console/status            {up, st, busy, session, conv, model, asks} or {up: false, venv}
  POST /api/console/send {text} · /api/console/interrupt · /api/console/new · /api/console/decide {id, allow, note}   (send and new start console.py when it is not running)
CLOSE (15 Dec): when this server ends for real (SIGTERM, SIGINT, SIGHUP; in app mode, BOARD_PARENT_PID set by the Mac app, when that process is
gone) every agent and job it or its agents started ends too, in about 5 s: a running turn stops as with STOP ('Stopped: the builder was closed.',
its queued messages wait for the next start), then the console, the brief preparations, guide builds, question timers, board PDF builds and
approved quotes (closing.py). A RESTART (os.execv, the same process) stops nothing.
SECURITY: no CORS (no Access-Control-* header ever; a preflight gets 501). LOOPBACK (127.0.0.1:<port>, this Mac): every request Host 127.0.0.1:<port> or localhost:<port>
(no DNS rebinding) and an Origin, if sent, the same. Every POST and PATCH: a JSON body and the per-start token this server writes into the page it serves (<meta name="board-token">),
in the X-Board-Token header; the console's requests also: the token (the stream: ?token=, EventSource sends no headers), Sec-Fetch-Site same-origin when sent, and a
POST an Origin. A page from before a restart holds an old token: 403 {reload: true}. The page may not be framed (X-Frame-Options DENY).
WI-FI (6 Dec): a second listener on this Mac's Wi-Fi address, same port (looked up every 10 s, bound again when it changes; --no-lan: none), plain HTTP like a 3D printer's
page. Host must be that address, the Wi-Fi address in the local settings (BOARD_LAN_ADDRESS) or this Mac's .local name (Origin, if sent, one of them too), and every request must come from a PAIRED device: its cookie
fb_device (HttpOnly, SameSite=Strict, 400 days) holds a random 256-bit key whose SHA-256 is in data/devices.json. Anything else gets a tiny 'not paired' page (403) and no data.
On top: the same token and console checks as loopback; a revoked device's open streams end within ~2 s.
  GET  /pair?code=<22 characters>      a one-time pairing link (log.py pair, or Settings on this Mac): 128 random bits, valid 30 minutes; shows PAIR THIS DEVICE (a link
                                      preview fetching it spends nothing)
  POST /pair  code=...                 spends the code (single use), sets the cookie, opens the dashboard. 8 failed tries per address (24 from all) in 10 minutes: 429
  POST /pair  short=...                (13 Dec) the 6 characters the Projects page shows under its QR, typed on the 'not paired' page (an app on a phone's home screen keeps
                                      its own cookies): the same pairing as the link (one use spends both, the same expiry); 5 wrong ones per address (24 from all) in
                                      5 minutes: 429. Neither code is ever logged
  GET  /api/devices                   {devices: [{id, name, ip, t, seen}], me (this device's id), mac (asked on this Mac), lan {ip, name, port, on}}
  POST /api/devices/pair              this Mac only: a new pairing code {links: [with the Wi-Fi address, with the .local name], exp, short (the code to type)}
  GET  /manifest.webmanifest, /sw.js, /apple-touch-icon.png, /icon-192.png, /icon-512.png, /icon-maskable-512.png
                                      (13 Dec) the installable app (project_http.APP_FILES): no data in them, so served without pairing
  POST /api/devices/revoke {id}       unpair a device (from this Mac or a paired device)
/api/state and the stream ('steer') also carry the pauses, the messages with their delivery, the plan (data/plan.json, log.py plan) and the job titles (data/jobs.json, log.py job);
each picture carries its sidecar <picture>.json (meta: parts, kind, what, agent) when it has one.
  GET  /api/issues/<id>/<file>.png    a snapshot
The picture feed (the page's LIVE tab): a thread looks every 2.5 s through the folders in data/watch.json (written with the defaults on the first start: the repo's
v10/out and site/qa, the agents' worktrees' v10/out, the Desktop deliverables, the sessions' scratchpads; a * stands for any folder name, the 40 changed last) for pictures (png, jpg, webp,
svg) that are new or rewritten; each goes to data/images.jsonl and so to the stream within ~4 s (more than 3 at once in one folder: the newest, with how many came; new
pictures in more than 6 folders of one top folder at once, a checkout or a copy: its newest, with how many). Chrome profiles, hidden and package folders, data/ itself
and any folder holding a file named .nofeed (an agent's scratch tests) are skipped. Only pictures inside those folders are served (real paths: a link out is refused); one deleted since shows as a grey cross (not an error).
An issue write without an author, or with an unknown one, is claude's: only the page writes as 'owner'.
Only this page talks to it: Host must be one of the listener's names (above), and an Origin, if sent, the same (403 otherwise).
--inject FILE appends a script to the page (for automated tests only)."""
from functools import lru_cache
from importlib.util import find_spec
import os, sys, re, json, base64, math, time, glob, hashlib, argparse, threading, subprocess, webbrowser, datetime, secrets, hmac, socket
# (14 Dec, a first slicer Enable on a Mac: Docker 'error getting credentials - err: exec: "docker-credential-desktop": executable file
# not found in $PATH') a dashboard started at login (a LaunchAgent) has launchd's short PATH (/usr/bin:/bin:/usr/sbin:/sbin): the usual folders
# of this computer's tools join it, after it, so the tools this server and its helpers call by name (Docker and its credential store, Homebrew's
# pdftotext) are found as in a terminal
for _tools in ('/usr/local/bin', '/opt/homebrew/bin', '/Applications/Docker.app/Contents/Resources/bin'):
    if os.path.isdir(_tools) and _tools not in os.environ.get('PATH', '').split(os.pathsep):
        os.environ['PATH'] = os.environ.get('PATH', '/usr/bin:/bin') + os.pathsep + _tools
from html import escape as hesc
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote, quote
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import common as W
from pathlib import Path
import project_http
import projects
import approvals
import compute          # (11 Dec) Settings > Compute: this computer or the owner's own servers, and the stress runs on them
import codewatch, signal          # (12 Dec, D13) the code under this server and under the console (CodeWatch, RESTART)
import page_sources          # (13 Dec) the page sources as this server started: served while its own code is stale, so its pages always match its code
import closing          # (15 Dec) when this server ends for real, the agents and jobs it started end with it

PAGE = os.path.join(W.V10, 'FOLDING_BOARD_V9_FINAL.html'); INJECT = []; TOKEN = secrets.token_urlsafe(32)          # (TOKEN: new at every start, written into the page)
HOME = os.path.expanduser('~'); WATCH_JSON = os.path.join(W.DATA, 'watch.json'); THUMBS = os.path.join(W.DATA, 'thumbs')
PICS = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.svg': 'image/svg+xml'}; EXT = tuple(PICS)
SKIP = {'node_modules', '__pycache__', 'site-packages', 'venv', 'thumbs'}
SAFE = {'X-Content-Type-Options': 'nosniff', 'Content-Security-Policy': "default-src 'none'; img-src data:; style-src 'unsafe-inline'; sandbox"}          # (an SVG opened alone runs nothing)
GONE = b'<svg xmlns="http://www.w3.org/2000/svg" width="240" height="180" viewBox="0 0 240 180"><rect width="240" height="180" fill="#f4f5f6"/><path d="M104 74l32 32M136 74l-32 32" stroke="#9a9fa6" stroke-width="1.5"/></svg>'


STARTED = time.time()


class CodeWatch:
    """(12 Dec, D13: after a code merge, a restart is an item the user clicks when it suits them) Has the code under this running server changed
    since it started? Every Python module of the builder it loaded (v10/work, v10/page: not a project's CAD) is fingerprinted when first seen (at the
    start, or within 5 s of a later import) and checked again every 5 s: a changed or removed file makes the server stale. So does the console's
    code (console.py, its own process: it publishes what it loaded, codewatch.Publish), and a running console that published nothing started
    before this. NEEDS YOU then shows one item, 'The builder was updated', and RESTART (the owner's click, never by itself) runs this server
    again (/api/restart), and the console too when it is idle. held: why the last RESTART did not go ahead (the item says it)."""
    def __init__(self):
        self.mine, self.same, self.changed, self.console, self.csame, self.cpid, self.held, self.lock = codewatch.Loaded(W.V10), {}, [], [], {}, None, '', threading.Lock()

    def check(self):
        with self.lock:
            self.mine.see()
            self.changed += codewatch.changed(self.mine.base, self.same, self.changed)
            page_sources.freeze(self.changed)          # (13 Dec) its own code changed: it serves the page sources it started with until RESTART
            self.console = self.console_code()
            return self.state()

    def console_code(self):
        """the console's files that changed since it loaded them ([] when it is not running): its socket names its process, which must be
        the one that published data/console/code.json"""
        st = console_status()
        if not st.get('up'):
            if self.cpid and W.alive(self.cpid) and os.path.exists(CSOCK): return self.console          # (a busy moment, no answer this time: as it was)
            self.cpid = None; return []
        if st.get('pid') != self.cpid: self.cpid, self.csame = st.get('pid'), {}
        m = W._read(os.path.join(CDIR, 'code.json'), None)
        if not isinstance(m, dict) or m.get('pid') != st.get('pid') or not isinstance(m.get('files'), dict): return ['console.py (it started before this update)']
        return codewatch.changed(m['files'], self.csame)

    def state(self):
        root = os.path.realpath(W.REPO) + os.sep
        return dict(started=STARTED, stale=bool(self.changed or self.console), changed=[f[len(root):] if f.startswith(root) else f for f in self.changed + self.console][:12],
                    held=self.held)

    def loop(self):
        while True:
            try: self.check()
            except Exception as e: print('code watch: %s' % e, flush=True)
            time.sleep(5)


CODE = CodeWatch()


def restart_hold():
    """why RESTART waits ('' when it can go): os.execv keeps this process, so a stress run it runs would never end and the server that run
    started would never stop (compute.recover() skips this PID); and a console with old code is restarted only between its turns"""
    if compute.RUNS: return 'A stress run is running: restart after it ends, or stop it in Analysis.'
    if CODE.console:
        st = console_status()
        if st.get('up') and (st.get('busy') or st.get('asks')): return 'The console is answering: restart after its reply.'
    return ''


def console_stop(limit=40):
    """(RESTART) the console, when its code is old and it is idle, ends: SIGTERM to the process its own socket names (never another data
    folder's), which stops its CLI and leaves. The next message starts it on the new code and it resumes its session. -> '' or why not"""
    st = console_status()
    if not st.get('up'): return ''
    if st.get('busy') or st.get('asks'): return 'The console is answering: restart after its reply.'
    pid = st.get('pid')
    if not isinstance(pid, int) or pid <= 1 or pid == os.getpid(): return 'The console did not name its process: restart again.'
    try: os.kill(pid, signal.SIGTERM)
    except ProcessLookupError: return ''
    t = time.time()
    while time.time() - t < limit:
        time.sleep(0.25)
        p = CPROC.get('p')
        try:
            if p is not None and p.pid == pid: p.poll()
            else: os.waitpid(pid, os.WNOHANG)          # (a console this process started before an earlier RESTART: reaped, never a zombie)
        except (ChildProcessError, OSError): pass
        if not W.alive(pid): return ''
    return 'The console did not stop: restart again.'


def end_own_jobs():
    """(12 Dec, D13) at the start nothing runs under this process yet: a job still running in its name is from before RESTART (os.execv keeps
    the PID, so the owner sweep would think it alive forever, e.g. a stress run whose start was cut short): it ends, stopped"""
    for j in W.job_list(since=time.time()):
        if j.get('owner_pid') == os.getpid() and j.get('state') in ('queued', 'running', 'waiting'):
            try: W.job_update(j['id'], state='stopped', result='ended: the dashboard restarted', step='ended: the dashboard restarted')
            except (OSError, ValueError): pass


def restart_later(delay=0.4):
    """RESTART: this server runs again as it was started (the same Python, script and arguments, its environment), after the reply has gone.
    Under launchd the job keeps its process; if the new start cannot run, the process ends and launchd's job starts it again. First a console
    with old code ends (console_stop); no stress run can start between the last look and the new start (compute.LOCK)"""
    def go():
        time.sleep(delay)
        if CLOSING.is_set(): return          # (15 Dec) the builder is closing: no RESTART after it
        try: why = console_stop() if CODE.console else ''
        except Exception as e: why = 'The console did not stop (%s): restart again.' % W._line(e, 80)
        if why: CODE.held = why; return
        with compute.LOCK:
            if CLOSING.is_set(): return
            if compute.RUNS: CODE.held = 'A stress run started: restart after it ends.'; return
            try: W.add_event('owner', 'restart', 'dashboard', 'restart: the builder was updated (%s)' % ', '.join(os.path.basename(f) for f in (CODE.changed + CODE.console)[:6]))
            except OSError: pass
            for s in (sys.stdout, sys.stderr):
                try: s.flush()
                except Exception: pass
            args = sys.argv[1:] + ([] if '--no-browser' in sys.argv else ['--no-browser'])          # (the page that asked reloads itself: no new tab)
            try: os.execv(sys.executable, [sys.executable, os.path.abspath(__file__)] + args)
            except OSError as e:
                print('restart: %s' % e, flush=True); os._exit(75)
    threading.Thread(target=go, name='restart', daemon=False).start()


# ---------------------------------------------------------------- CLOSE (15 Dec): when this server ends for real, what it started ends too
CLOSING = threading.Event(); CLOSE = dict(sig=None, why='')


def close_on(srv):
    """(15 Dec) this server ends for real on SIGTERM, SIGINT (Ctrl-C) or SIGHUP, and in app mode when its app is gone (BOARD_PARENT_PID,
    closing.watch_parent): it stops taking requests, then close_builder() runs in the main thread. A signal it was started to ignore (nohup's
    SIGHUP, a background job's SIGINT) stays ignored. A RESTART (os.execv) is no end: nothing is stopped"""
    def ask(sig, why):
        if CLOSING.is_set(): return
        CLOSE.update(sig=sig, why=why); CLOSING.set()
        def stop():
            srv.shutdown()
            try: LANW.stop()
            except OSError: pass
        threading.Thread(target=stop, name='close', daemon=True).start()
    for name in ('SIGTERM', 'SIGINT', 'SIGHUP'):
        s = getattr(signal, name, None)
        if s is not None and signal.getsignal(s) != signal.SIG_IGN: signal.signal(s, lambda n, f: ask(n, signal.Signals(n).name))
    closing.watch_parent(lambda: ask(None, 'its app is gone'))


def close_builder():
    """(15 Dec, the Mac app: quitting it stops the agents) nothing of this run starts any more; each running turn stops as STOP stops it (its
    reply says the builder was closed and names the revisions saved; the queued messages wait for the next start); a stress run on this
    computer stops as with its Stop (one on a server is never touched here); the console and every job this server or its agents started end
    (closing.end); a worker that could not end its turn in time is ended and its turn stopped here. About 5 s at most: the Mac app waits 8 s
    before SIGKILL"""
    t0 = time.time(); turns = []; done = dict(ended=[], left=[])
    closing.mark()
    try:
        with projects.database() as db: turns = project_http.project_queue.close_turns(db, closing.ours)
    except Exception as e: print('close: the running turns: %s' % e, flush=True)
    try: compute.end_local()
    except Exception as e: print('close: the stress runs on this computer: %s' % e, flush=True)
    try: done = closing.end(busy=compute.local_running)
    except Exception as e: print('close: %s' % e, flush=True)
    try: project_http.project_queue.end_closed(turns)
    except Exception as e: print('close: the stopped turns: %s' % e, flush=True)
    msg = 'serve.py closed (%s): %d turn%s stopped, %d process%s ended in %.1f s%s' % (
        CLOSE.get('why') or 'its end', len(turns), '' if len(turns) == 1 else 's', len(done['ended']), '' if len(done['ended']) == 1 else 'es',
        time.time() - t0, ' · still there: %s' % ', '.join(map(str, done['left'])) if done['left'] else '')
    try: W.add_event('dashboard', 'stop', 'dashboard', msg)
    except OSError: pass
    print(msg, flush=True)


def page_stamp():
    """the newest of the board export and the page sources of the live shell: a change offers RELOAD in open tabs"""
    try:
        from dashboard_document import shell_stamp
        return max([_mtime(PAGE)] + [t / 1e9 for _, t in shell_stamp()])
    except (OSError, ImportError): return _mtime(PAGE)


def _mtime(f):
    try: return os.path.getmtime(f)
    except OSError: return 0


def _read(f):
    try:
        with open(f) as h: return json.load(h)
    except (OSError, ValueError): return None


def _design():
    try: return W.design_now()
    except Exception: return '', None                                           # (no study/design_hash.py in this checkout)


def _num(x): return float(x) if isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) else None


def save_reviewed(d, folder=None, design=None):
    """the owner's review checkpoint: every part's geometry fingerprint now; the page lists and tints what changed after it. The first one is taken by the page itself"""
    P = d.get('prints')
    if not isinstance(P, dict) or not P or len(P) > 5000: raise ValueError('prints: {part id: [geometry crc, mass g, cg]}')
    out = {}
    for k, v in P.items():
        if not (isinstance(k, str) and 0 < len(k) <= 80 and isinstance(v, list) and len(v) == 3 and isinstance(v[0], str) and len(v[0]) <= 16): raise ValueError('bad print: %s' % str(k)[:80])
        out[k] = [v[0], _num(v[1]), [_num(x) for x in v[2]] if isinstance(v[2], list) and len(v[2]) == 3 else None]
    target = os.path.join(folder, 'reviewed.json') if folder else W.REVIEWED
    events = os.path.join(folder, 'events.jsonl') if folder else None
    old = _read(target)
    if d.get('first') and old: return old                                     # (another tab took the first one already)
    rec = dict(t=round(time.time(), 1), design=design if folder else _design()[0], prints=out)
    os.makedirs(folder or W.DATA, exist_ok=True); W._write_json(target, rec)
    if d.get('first'): W.add_event('dashboard', 'review', 'review', 'review checkpoint: first one, %d parts' % len(out), event_path=events)
    else:
        was = (old or {}).get('prints') or {}; n = sum(1 for k, v in out.items() if (was.get(k) or [None])[0] != v[0]) + sum(1 for k in was if k not in out)
        W.add_event('owner', 'review', 'review', 'reviewed: %d changed part%s seen' % (n, '' if n == 1 else 's'), event_path=events)
    return rec


LOADS_EDIT = os.path.join(W.DATA, 'loads_edit.json')


def save_loads(d):
    """the owner's edit of a load case (the page's LOADS workspace) -> data/loads_edit.json {t, edits: {case: {t, feet, g, text}}}; the coordinator hears it through the inbox"""
    cid, text = str(d.get('case') or '')[:20], ' '.join(str(d.get('text') or '').split())[:2000]
    if not re.match(r'^LC\d(_rear|_front)?$', cid) or not text: raise ValueError('a case (LC1 to LC7) and what changed')
    feet = [dict(x=_num(f.get('x')), z=_num(f.get('z')), kN=_num(f.get('kN'))) for f in (d.get('feet') or [])[:6] if isinstance(f, dict)]
    cur = _read(LOADS_EDIT) or {}; ed = cur.get('edits') if isinstance(cur, dict) and isinstance(cur.get('edits'), dict) else {}
    ed[cid] = dict(t=round(time.time(), 1), feet=feet, g=_num(d.get('g')), text=text)
    with open(LOADS_EDIT + '.tmp', 'w') as f: json.dump(dict(t=round(time.time(), 1), edits=ed), f, indent=1)
    os.replace(LOADS_EDIT + '.tmp', LOADS_EDIT)
    m = W.message(dict(to=dict(actor='claude', main=True, label='Coordinator'), parts=[], text='The owner edited %s: %s (v10/work/data/loads_edit.json; fea8.py is unchanged, nothing ran)' % (cid, text)))
    return dict(ok=True, message=m['id'])


PROJ = W.LS.claude_folder(W.LS.workspace()); CHAT = {}          # (13 Dec: the coordinating session's Claude Code folder, from the workspace setting)
CPROJ = os.path.join(HOME, '.claude', 'projects', re.sub(r'[^A-Za-z0-9]', '-', os.path.realpath(W.REPO)))          # (the console's sessions: its cwd is the repo)
NOT_SAID = re.compile(r'^\s*<(system-reminder|command-|local-command|task-notification|bash-|user-memory|teammate)')


def _epoch(s):
    try: return datetime.datetime.fromisoformat(str(s).replace('Z', '+00:00')).timestamp()
    except ValueError: return 0.0


def chat(n=80):
    """the coordinator's conversation: its session transcript (the newest *.jsonl straight in the project's folder), the text the owner typed and the text it answered; read from the
    file's last 4 MB, cached while the file does not change"""
    fs = glob.glob(os.path.join(PROJ, '*.jsonl'))
    if not fs: return dict(session=None, msgs=[])
    f = max(fs, key=_mtime); st = os.stat(f); key = (f, st.st_size, st.st_mtime)
    if CHAT.get('key') == key: return CHAT['val']
    with open(f, 'rb') as h: h.seek(max(0, st.st_size - 4 * 1024 * 1024)); raw = h.read()
    out = []
    for ln in raw.split(b'\n')[1 if st.st_size > 4 * 1024 * 1024 else 0:]:
        try: e = json.loads(ln)
        except ValueError: continue
        if not isinstance(e, dict) or e.get('isMeta') or e.get('isSidechain') or e.get('type') not in ('user', 'assistant'): continue
        c = (e.get('message') or {}).get('content'); bl = [c] if isinstance(c, str) else [b.get('text') or '' for b in c if isinstance(b, dict) and b.get('type') == 'text'] if isinstance(c, list) else []
        t = '\n'.join(x for x in bl if x and not NOT_SAID.match(x)).strip()
        if not t or t.startswith('[Request interrupted'): continue
        out.append(dict(t=round(_epoch(e.get('timestamp')), 1), who='The owner' if e['type'] == 'user' else 'coordinator', text=t[:6000]))
    val = dict(session=os.path.basename(f)[:-6], msgs=out[-n:]); CHAT.update(key=key, val=val)
    return val


def save_selection(d, folder=None):
    """the part the owner has selected (or none), the point clicked on it (its body's frame, mm) and the view: for an agent when a message says 'this part' (log.py sel)"""
    i, at, vp = d.get('id'), d.get('at'), d.get('vp')
    if not (i is None or (isinstance(i, str) and 0 < len(i) <= 80)): raise ValueError('id: a part id (80 characters at most) or null')
    if not (at is None or (isinstance(at, list) and len(at) == 3 and all(_num(x) is not None for x in at))): raise ValueError('at: three numbers or null')
    if not (vp is None or (isinstance(vp, dict) and len(json.dumps(vp)) <= 20000)): raise ValueError('vp: a viewpoint')
    os.makedirs(folder or W.DATA, exist_ok=True)
    target = os.path.join(folder, 'selection.json') if folder else W.SELECTION
    W._write_json(target, dict(t=round(time.time(), 1), id=i, at=at, vp=vp))
    return dict(ok=True)


def images():
    """the newest pictures still in a watched folder, each with its sidecar (meta) read again: a sidecar may come after its picture"""
    out = []
    for e in W.read_events(300, W.IMAGES):
        f = WATCH.resolve(*[(e.get('img') or {}).get(k) for k in 'rp'])
        if not f: continue
        mt = W.pic_meta(f)
        if mt: e['meta'] = mt
        out.append(e)
    return out


STEER_FILES = (W.CONTROL, W.INBOX, W.INBOX_STATE, W.PLAN, W.JOBS)
def steer_t(): return tuple(_mtime(f) for f in STEER_FILES)
def steer(): return dict(control=W.read_control(), inbox=W.read_inbox(), plan=W.read_plan(), titles=W.read_titles())


# ---------------------------------------------------------------- the picture feed
def default_watch():
    return dict(note='The folders whose new pictures show in the LIVE tab. label: a-z 0-9 _ -; path: absolute or ~; a * stands for any folder name. serve.py reads this again when it changes.',
                roots=[dict(label='out', path=os.path.join(W.REPO, 'v10', 'out')), dict(label='site-qa', path=os.path.join(W.REPO, 'site', 'qa')),
                       dict(label='worktree', path=os.path.join(W.REPO, '.claude', 'worktrees', '*', 'v10', 'out')),
                       dict(label='desktop', path=W.LS.workspace()),          # (13 Dec: the workspace and its sessions' scratchpads, from the settings)
                       dict(label='scratchpad', path=W.LS.scratchpads())])


class Watch:
    """the watched folders (label -> real path), what was in them at the last look (folders by their mtime, pictures by mtime and size), the new pictures"""
    SEED = 1800                                                                 # (the first look: pictures of the last 30 minutes go to the feed, unless there already)

    def __init__(self):
        self.roots, self.dirs, self.files, self.recent = {}, {}, {}, []
        self.cfg_t, self.glob_t, self.ready, self.lock = None, 0.0, False, threading.Lock()
        self.data = os.path.realpath(W.DATA)

    def config(self):
        """data/watch.json (written with the defaults when missing): read again when it changes, its * expanded again every 30 s"""
        with self.lock:
            m = _mtime(WATCH_JSON)
            if m == self.cfg_t and time.time() - self.glob_t < 30: return self.roots
            if not m:
                os.makedirs(W.DATA, exist_ok=True); W._write_json(WATCH_JSON, default_watch()); m = _mtime(WATCH_JSON)
            cfg = _read(WATCH_JSON); rs = cfg.get('roots') if isinstance(cfg, dict) and isinstance(cfg.get('roots'), list) else default_watch()['roots']; roots = {}
            for r in rs:
                if not (isinstance(r, dict) and isinstance(r.get('label'), str) and re.match(r'^[a-z0-9_-]{1,24}$', r['label']) and isinstance(r.get('path'), str)): continue
                pat = os.path.normpath(os.path.expanduser(r['path']))
                if not os.path.isabs(pat): continue
                for g in (sorted(glob.glob(pat), key=_mtime, reverse=True)[:40] if glob.has_magic(pat) else [pat]):          # (a *: the 40 folders changed last, the new sessions)
                    if not os.path.isdir(g): continue
                    var = '/'.join(b for a, b in zip(pat.split(os.sep), g.split(os.sep)) if a != b)
                    roots[(r['label'] + (':' + var if var else ''))[:120]] = os.path.realpath(g)
            self.roots, self.cfg_t, self.glob_t = roots, m, time.time()
            return roots

    def resolve(self, label, rel):
        """the real path of a picture inside a watched folder, or None: outside it (also through a link), hidden, inside data/, not a picture, not a file"""
        root = SNAPS if label == 'snaps' else self.config().get(label)          # (6 Dec: the chat's snapshots, data/snaps, are served as pictures too)
        if not root or not isinstance(rel, str) or not rel or len(rel) > 1024 or '\x00' in rel or os.path.isabs(rel): return None
        p = os.path.realpath(os.path.join(root, rel))
        if not p.startswith(root + os.sep) or (p.startswith(self.data + os.sep) and root != SNAPS) or not p.lower().endswith(EXT): return None
        if any(c.startswith('.') for c in os.path.relpath(p, root).split(os.sep)) or not os.path.isfile(p): return None
        return p

    def gone(self, label, rel):
        """a picture that was inside a watched folder and is deleted now (the page shows a grey cross instead of an error): the same rules as resolve(), on the real
        path (a link out of the folder is refused, so nothing outside the watched folders can be probed)"""
        root = SNAPS if label == 'snaps' else self.config().get(label)
        if not root or not isinstance(rel, str) or not rel or len(rel) > 1024 or '\x00' in rel or os.path.isabs(rel): return False
        p = os.path.realpath(os.path.join(root, rel))
        if not p.startswith(root + os.sep) or p.startswith(self.data + os.sep) or not p.lower().endswith(EXT): return False
        return not any(c.startswith('.') for c in os.path.relpath(p, root).split(os.sep)) and not os.path.lexists(p)

    def scan(self):
        """one look: the pictures new or rewritten since the last one, as (label, root, path, mtime, size); the first look only learns what is there"""
        roots = self.config(); out, seen, now = [], set(), time.time()
        only = [x for x in os.environ.get('BOARD_WATCH_SCAN', '').split(',') if x]          # (12 Dec) a scratch dashboard (ui_serve.sh) looks only in its own folder: each one walked
        for label, root in sorted(roots.items(), key=lambda x: len(x[1])):                  # every root, ~223,000 folders of session scratchpads every 2.5 s, ~60 % of a core each;
            if only and label.split(':')[0] not in only: continue                          # pictures in the other roots are still served
            self._walk(root, label, root, 0, out, seen, now)
        for d in [d for d in self.dirs if d not in seen]: del self.dirs[d]
        first = not self.ready; self.ready = True
        return [] if first else out

    def _walk(self, d, label, root, depth, out, seen, now):
        if d in seen: return                                                    # (folders inside two watched folders: once)
        seen.add(d)
        try: m = os.stat(d).st_mtime_ns
        except OSError: return
        c = self.dirs.get(d)
        if c is None or c[0] != m:                                              # (a folder lists again only when something was added, removed or renamed in it)
            try:
                with os.scandir(d) as it: ents = list(it)
            except OSError: return
            if d != root and any(e.name in ('Local State', '.nofeed', 'watch.json') for e in ents): c = (m, [], [])          # a Chrome profile, a folder kept out of the feed, or
                                                                                                                            # (12 Dec) another dashboard's data folder: copies of it (~1,700 folders each) made 5/6 of a look
            else: c = (m, sorted(e.path for e in ents if not e.name.startswith('.') and e.name not in SKIP and e.path != self.data and e.is_dir(follow_symlinks=False)),
                       sorted(e.name for e in ents if not e.name.startswith('.') and e.name.lower().endswith(EXT) and e.is_file(follow_symlinks=False)))
            self.dirs[d] = c
        for n in c[2]:
            p = os.path.join(d, n)
            try: s = os.stat(p)
            except OSError: continue
            k = (s.st_mtime_ns, s.st_size); old = self.files.get(p)
            if old == k or now - s.st_mtime < 1.0: continue                    # (still being written: the next look)
            self.files[p] = k; f = (label, root, p, s.st_mtime, s.st_size)
            if self.ready: out.append(f)
            elif now - s.st_mtime < self.SEED: self.recent.append(f)
        if depth < 8:
            for sd in c[1]: self._walk(sd, label, root, depth + 1, out, seen, now)

    def events(self, found, cap=None):
        """the feed's lines: by folder, up to 3 pictures each; more than 3 at once: the newest, with how many came; new pictures in more than 6 folders of one top folder
        (a git checkout, a copy, an unzip): its newest, with how many"""
        tops, groups, evs = {}, [], []
        for f in found: r = os.path.relpath(f[2], f[1]); tops.setdefault((f[0], r.split(os.sep)[0] if os.sep in r else ''), []).append(f)
        for G in tops.values():
            by = {}
            for f in G: by.setdefault(os.path.dirname(f[2]), []).append(f)
            groups += [G] if len(by) > 6 else list(by.values())
        for L in groups:
            L.sort(key=lambda f: f[3])
            for f in (L if len(L) <= 3 else L[-1:]):
                e = dict(t=round(time.time(), 1), kind='image', file=f[2].replace(W.REPO + '/', '').replace(HOME, '~')[:300], img=dict(r=f[0], p=os.path.relpath(f[2], f[1]), m=int(f[3]), b=f[4]))
                if len(L) > 3: e['n'] = len(L)
                mt = W.pic_meta(f[2])
                if mt: e['meta'] = mt
                evs.append(e)
        evs.sort(key=lambda e: e['img']['m'])
        return evs[-cap:] if cap else evs

    def write(self, evs):
        if not evs: return
        os.makedirs(W.DATA, exist_ok=True)
        with open(W.IMAGES, 'a') as f: f.write(''.join(json.dumps(e, separators=(',', ':')) + '\n' for e in evs))
        if os.path.getsize(W.IMAGES) > 4 * 1024 * 1024:                        # (long feeds: the newest 3000)
            keep = W.read_events(3000, W.IMAGES); tmp = W.IMAGES + '.tmp'
            with open(tmp, 'w') as f: f.write(''.join(json.dumps(e, separators=(',', ':')) + '\n' for e in keep))
            os.replace(tmp, W.IMAGES)

    def run(self):
        """the thread: one look every 2.5 s (~17 ms of CPU for ~2000 folders; only one serve.py per data folder watches: the others serve the same feed)"""
        import fcntl
        global _WLOCK
        try:
            os.makedirs(W.DATA, exist_ok=True); _WLOCK = open(os.path.join(W.DATA, '.watch.lock'), 'w'); fcntl.flock(_WLOCK, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError: return
        told = False
        while True:
            try:
                new = self.scan()
                if self.recent:                                                 # the first look: the last 30 minutes, unless already in the feed
                    have = {(e.get('file'), (e.get('img') or {}).get('m')) for e in W.read_events(600, W.IMAGES)}
                    self.write([e for e in self.events(self.recent, 30) if (e['file'], e['img']['m']) not in have]); self.recent = []
                self.write(self.events(new))
            except Exception as e:                                              # (never stop the server for a picture)
                if not told: print('picture feed: %s' % e, flush=True); told = True
            time.sleep(2.5)


WATCH = Watch(); _WLOCK = None; SIPS = threading.Semaphore(2)


def thumb(f):
    """a small JPEG of a picture (360 px at most; cached in data/thumbs by its path, time and size); a small raster picture is its own thumbnail"""
    st = os.stat(f); ext = os.path.splitext(f)[1].lower()
    if ext != '.svg' and st.st_size < 60 * 1024: return open(f, 'rb').read(), PICS[ext]
    out = os.path.join(THUMBS, hashlib.sha1(('%s|%d|%d' % (f, st.st_mtime_ns, st.st_size)).encode()).hexdigest()[:24] + '.jpg')
    if not os.path.exists(out):
        os.makedirs(THUMBS, exist_ok=True)
        with SIPS:
            if not os.path.exists(out):
                tmp = '%s.%d.tmp.jpg' % (out[:-4], threading.get_ident())
                try:
                    r = subprocess.run(['/usr/bin/sips', '-s', 'format', 'jpeg', '-s', 'formatOptions', '72', '-Z', '360', f, '--out', tmp], capture_output=True, timeout=30)
                    if r.returncode == 0 and os.path.exists(tmp) and os.path.getsize(tmp) > 0:
                        os.replace(tmp, out)
                        L = os.listdir(THUMBS)
                        if len(L) > 600:                                        # (the cache stays small: the oldest go)
                            for n in sorted(L, key=lambda n: _mtime(os.path.join(THUMBS, n)))[:150]:
                                try: os.remove(os.path.join(THUMBS, n))
                                except OSError: pass
                except (OSError, subprocess.SubprocessError): pass
                finally:
                    if os.path.exists(tmp): os.remove(tmp)
    if os.path.exists(out): return open(out, 'rb').read(), 'image/jpeg'
    if ext != '.svg' and st.st_size <= 4 * 1024 * 1024: return open(f, 'rb').read(), PICS[ext]
    if ext == '.svg' and st.st_size <= 2 * 1024 * 1024: return open(f, 'rb').read(), PICS[ext]
    raise ValueError('no thumbnail for this picture')


ORDER = os.path.realpath(os.path.join(W.V10, 'ORDER')); CASES = os.path.realpath(os.path.join(W.V10, 'out', 'cases'))
DL = {'.dxf': 'application/dxf', '.step': 'application/step', '.stp': 'application/step', '.pdf': 'application/pdf', '.stl': 'model/stl',
      '.csv': 'text/csv', '.svg': 'image/svg+xml'}          # (9 Dec: a wiring solve's cut list and schematic, downloaded)


def order_file(rel):
    """the real path of a file to download inside v10/ORDER (the BOM's DOWNLOAD buttons), or None: outside it (also through a link), hidden, not a kind the shops take, not a file"""
    if not isinstance(rel, str) or not rel or len(rel) > 1024 or '\x00' in rel or os.path.isabs(rel): return None
    p = os.path.realpath(os.path.join(ORDER, rel))
    if not p.startswith(ORDER + os.sep) or any(c.startswith('.') for c in os.path.relpath(p, ORDER).split(os.sep)) or os.path.splitext(p)[1].lower() not in DL or not os.path.isfile(p): return None
    return p


def case_map(half, case, qs, digest=None):
    """one load case's stress maps (v10/out/cases/<half>/<case>.npz: <part>__p positions, __t triangles, __s stress / yield) packed as build8.py packs the envelope; None: no such map"""
    if half not in ('front', 'rear', 'plain') or not re.match(r'^[A-Za-z0-9_-]{1,40}$', case or '') or not (1e-4 <= qs <= 1): return None
    f = os.path.realpath(os.path.join(CASES, half, case + '.npz'))
    if not f.startswith(CASES + os.sep) or not os.path.isfile(f): return None
    stat=os.stat(f)
    return packed_case(f,stat.st_mtime_ns,stat.st_size,qs,digest)


@lru_cache(maxsize=6)
def packed_case(filename,mtime,size,quantum,digest):
    # File identity in the cache key invalidates results when a campaign replaces them.
    with open(filename,'rb') as source:archive=source.read()
    if digest and hashlib.sha256(archive).hexdigest()!=digest:return None
    if find_spec('numpy') is None:
        from cad_history import cad_python
        worker=os.path.join(os.path.dirname(__file__),'case_field.py')
        result=subprocess.run([cad_python(),worker,str(quantum)],input=archive,capture_output=True,timeout=45)
        if result.returncode:return None
        return result.stdout
    from case_field import pack
    return pack(archive,quantum)



SETTINGS = os.path.join(W.DATA, 'settings.json'); MODELS = ('claude-opus-5-5', 'claude-sonnet-5-5', 'claude-haiku-5-5')


SNAPS = os.path.realpath(os.path.join(W.DATA, 'snaps')); SNAP_RE = re.compile(r'^snap_\d{8}_\d{6}_[0-9a-f]{6}\.png$')          # (12 Dec, coherence walk 19: the PARAMETRIC panel's /api/parametric went, nothing called it)


def reg_sig():
    try: return os.stat(W.JOBS_DIR).st_mtime_ns
    except OSError: return None


REG = dict(sig=0, jobs=[], t=0)
def registry():
    """the job registry: the jobs running or waiting, and those of the last 24 hours (read again when data/jobs changed)"""
    sig = reg_sig()
    if sig != REG['sig'] or time.time() - REG['t'] > 30: REG.update(sig=sig, jobs=W.job_list(since=time.time() - 86400), t=time.time())
    return REG['jobs']


def owners():
    """a running or waiting job whose owner process is gone (it died without ending its job) becomes stopped, 'owner gone';
    (9 Dec) an idle agent waiting on its own jobs ends 30 minutes after the last of them ended, when it did not resume"""
    jobs = registry(); live = {j['id'] for j in jobs if j.get('state') in ('queued', 'running', 'waiting')}
    for j in jobs:
        if j.get('kind') == 'agent' and j.get('state') == 'waiting' and j.get('children') and not live & set(j['children']):
            ended = [k.get('ended') or k.get('updated') or 0 for k in jobs if k.get('id') in j['children']]
            if time.time() - max(ended or [j.get('updated') or 0]) > 1800:
                try: W.job_end(j['id'], 'done', 'idle: the jobs it waited on finished')
                except (OSError, ValueError): pass
                continue
    for j in jobs:
        if j.get('workflow_dir') and j.get('state') in ('running', 'waiting'):
            try: workflow_follow(j)
            except (OSError, ValueError): pass
    for j in jobs:
        pid = j.get('owner_pid')
        if j.get('state') not in ('running', 'waiting') or not pid: continue
        try: os.kill(int(pid), 0)
        except ProcessLookupError:
            try: W.job_owner_gone(j['id'], pid)
            except (OSError, ValueError): pass
        except (OSError, ValueError): pass


def workflow_follow(j, quiet=300, idle=7200):
    """(10 Dec) a Workflow run's job (hook.py registers it), from its journal.jsonl ('started' and 'result' records). The run is never a task the owner
    reads: each agent it starts gets its own job (common.workflow_agent_job: its own TAGS line and label, so its own task), ended when its result is in.
    The run keeps n of N in its progress (no step text); done when every started agent returned and the journal has been quiet `quiet` s (a pipeline
    starts its next agent at once), stopped when no file in its folder changed for `idle` s (no agent at work): its agents' open jobs end with it"""
    d = j['workflow_dir']; f = os.path.join(d, 'journal.jsonl')
    if not os.path.isfile(f): return
    started, returned = {}, set()
    for line in open(f, encoding='utf-8', errors='replace'):
        try: r = json.loads(line)
        except ValueError: continue
        if r.get('type') == 'started' and r.get('agentId'): started[r['agentId']] = r.get('label') or ''
        elif r.get('type') == 'result' and r.get('agentId'): returned.add(r['agentId'])
    agents = {}
    for aid, label in started.items():
        try:
            a = agents[aid] = W.workflow_agent_job(j, aid, label)
            if aid in returned and a.get('state') in ('running', 'waiting'): W.job_end(a['id'], 'done', 'returned its result')
        except (OSError, ValueError): pass
    p = j.get('progress') or {}; n = len(returned & set(started))
    if started and (p.get('n') != n or p.get('N') != len(started)): W.job_update(j['id'], n=n, N=len(started))
    newest = max([os.path.getmtime(f)] + [os.path.getmtime(os.path.join(d, x)) for x in os.listdir(d) if x.endswith('.jsonl')])
    end = ('done', 'all %d agents returned' % len(started)) if started and set(started) <= returned and time.time() - os.path.getmtime(f) > quiet else \
          ('stopped', 'no agent at work for %d min' % (idle // 60)) if time.time() - newest > idle else None
    if end:
        W.job_end(j['id'], *end)
        for a in agents.values():
            if (W.job_load(a['id']) or {}).get('state') in ('running', 'waiting'): W.job_end(a['id'], end[0], end[1])


TASKV = dict(sig=None, t=0, v=[]); IMGC = dict(m=None, v=[])
def tasks():
    """(10 Dec) the tasks the page shows (common.task_view): the declared tasks, one fallback per job no task covers, the sessions' edits; each with its
    newest picture and its pause. Made again when a task, a job, a pause or the picture feed changed, else at most every 5 s (the edits)"""
    sig = (_mtime(W.TASKS_DIR), reg_sig(), _mtime(W.CONTROL), _mtime(W.IMAGES))
    if sig != TASKV['sig'] or time.time() - TASKV['t'] > 5:
        if IMGC['m'] != sig[3]: IMGC.update(m=sig[3], v=images())
        TASKV.update(sig=sig, t=time.time(), v=W.task_view(registry(), W.task_list(since=time.time() - W.TASK_RECENT), W.read_control()['pauses'], W.read_events(400),
                                                           IMGC['v'], W.part_names()))
    return TASKV['v']


def owners_loop():
    while True:
        try: owners()
        except Exception: pass
        time.sleep(60)


def running():
    owners()
    J = [j for j in registry() if j.get('state') in ('running', 'waiting')]
    return dict(now=time.time(), running=J, counts={k: sum(1 for j in J if j.get('kind') == k) for k in W.JOB_KINDS})


def save_snap(d):
    """a snapshot from the chat (the 3D view with its markup, a PNG data URL): data/snaps/snap_<date>_<time>_<hex>.png, listed in data/images.jsonl so HISTORY shows it;
    its absolute path goes into the message (the VS Code session opens it; the console also gets it as an image)"""
    u = d.get('png')
    if not isinstance(u, str) or not u.startswith('data:image/png;base64,') or len(u) > 12 * 1024 * 1024: raise ValueError('png: a PNG data URL under 9 MB')
    b = base64.b64decode(u.split(',', 1)[1], validate=True)
    if b[:8] != b'\x89PNG\r\n\x1a\n': raise ValueError('png: not a PNG')
    os.makedirs(SNAPS, exist_ok=True); n = 'snap_%s_%s.png' % (time.strftime('%Y%m%d_%H%M%S'), os.urandom(3).hex()); f = os.path.join(SNAPS, n)
    open(f, 'wb').write(b); st = os.stat(f)
    with open(W.IMAGES, 'a') as h: h.write(json.dumps(dict(t=round(time.time(), 1), kind='image', file=f, img=dict(r='snaps', p=n, m=int(st.st_mtime), b=st.st_size), n=1), separators=(',', ':')) + '\n')
    return dict(name=n, path=f)



def settings(d=None, folder=None):
    """the model the in-browser console (next) starts agents with (data/settings.json); this VS Code session is not changed"""
    path = os.path.join(folder, "settings.json") if folder else SETTINGS
    s = _read(path) or _read(SETTINGS) or {}; s = dict(model=s.get('model') if s.get('model') in MODELS else MODELS[0])
    if d is not None:
        if d.get('model') not in MODELS: raise ValueError('model: one of %s' % ', '.join(MODELS))
        s['model'] = d['model']; os.makedirs(W.DATA, exist_ok=True); W._write_json(path, s)
    return dict(s, models=list(MODELS))


U_RE = re.compile(r'"usage":\s*\{"input_tokens":\s*(\d+),\s*"cache_creation_input_tokens":\s*(\d+),\s*"cache_read_input_tokens":\s*(\d+),\s*"output_tokens":\s*(\d+)')
MID_RE = re.compile(r'"id":\s*"(msg_[A-Za-z0-9_]+)"'); TS_RE = re.compile(r'"timestamp":\s*"([^"]+)"'); _USE = {}


def _file_use(f):
    """{day: [input, output, cache read, cache write]} of one transcript: its assistant messages' usage, each message once (its blocks repeat it); re-read only when it changed"""
    st = os.stat(f); key = (st.st_mtime, st.st_size); c = _USE.get(f)
    if c and c[0] == key: return c[1]
    days, seen = {}, set()
    with open(f, 'rb') as fh:
        for raw in fh:
            if b'"usage"' not in raw or (b'"type":"assistant"' not in raw and b'"type": "assistant"' not in raw): continue
            line = raw.decode('utf-8', 'replace'); u = U_RE.search(line); t = TS_RE.search(line)
            if not u or not t: continue
            m = MID_RE.search(line); k = m.group(1) if m else None
            if k in seen: continue
            if k: seen.add(k)
            try: d = datetime.datetime.fromisoformat(t.group(1).replace('Z', '+00:00')).astimezone().date().isoformat()
            except ValueError: continue
            v = days.setdefault(d, [0, 0, 0, 0]); i, cw, cr, o = (int(x) for x in u.groups()); v[0] += i; v[1] += o; v[2] += cr; v[3] += cw
    _USE[f] = (key, days); return days


def _job_name(f, titles):
    """a transcript's job: its title (log.py job), else a subagent's description, else its id"""
    b = os.path.basename(f)[:-6]; aid = b.replace('agent-', '')
    t = next((v for k, v in titles.items() if len(k) >= 4 and (aid.startswith(k) or k.startswith(aid))), '')
    if t: return t
    if os.sep + 'subagents' + os.sep in f: return (_read(f[:-6] + '.meta.json') or {}).get('description') or 'agent ' + aid[:8]
    if f.startswith(CPROJ + os.sep): return 'console'
    return 'session ' + b[:8]


def wait_span(lines, end):
    """(10 Dec) one wait log's first and last time as datetimes. Lines run forward in time; a later tool sometimes appends a line stamped earlier
    ('10:24' then '04:13'), which the old backward walk took for midnight and so counted a whole extra day (8 Dec showed 22.9 h that never ran).
    Here only a drop of more than 12 h is midnight; a smaller step back is such an appended note and is skipped. The last line is on the file's day."""
    mins, day = [], 0
    for hm in lines:
        m = int(hm[:2]) * 60 + int(hm[3:5])
        if mins and m < mins[-1][1]:
            if mins[-1][1] - m > 12 * 60: day += 1
            else: continue
        mins.append((day, m))
    if not mins: return None
    last = end.replace(hour=mins[-1][1] // 60, minute=mins[-1][1] % 60, second=0, microsecond=0)
    if last > end: last -= datetime.timedelta(days=1)
    at = lambda q: last - datetime.timedelta(days=mins[-1][0] - q[0], minutes=mins[-1][1] - q[1])
    return at(mins[0]), last


def usage(claude=None):
    """tokens per day (the last 7) and per job today, from this project's transcripts on this Mac (its sessions and their subagents); at most every minute.
    (11 Dec) A server's hours and cost are Settings > Compute's (compute.py: the runs' ledger), never a server named in this code
    claude: the folder of Claude Code's sessions (default ~/.claude/projects; a check gives its own)"""
    c = _USE.get('_all')
    if claude is None and c and time.time() - c[0] < 60: return c[1]
    claude = claude or os.path.join(HOME, '.claude', 'projects')
    today = datetime.date.today(); days = [(today - datetime.timedelta(days=i)).isoformat() for i in range(6, -1, -1)]
    tot = dict((k, [0, 0, 0, 0]) for k in days); jobs = {}; titles = W.read_titles() or {}
    # (12 Dec) the AI brief's agent runs in <data>/projects/workspaces/<pid>/briefs (brief_editor.agent_folder): its sessions sit under that folder's name
    BRF = [os.path.join(claude, re.sub(r'[^A-Za-z0-9]', '-', os.path.realpath(d))) for d in glob.glob(os.path.join(str(projects.ROOT), 'workspaces', '*', 'briefs'))]
    for f in [g for P in [os.path.join(claude, os.path.basename(PROJ)), os.path.join(claude, os.path.basename(CPROJ))] + BRF
              for g in glob.glob(os.path.join(P, '*.jsonl')) + glob.glob(os.path.join(P, '*', 'subagents', '*.jsonl'))]:
        try:
            if os.path.getmtime(f) < time.time() - 8 * 86400: continue
            per = _file_use(f)
        except OSError: continue
        for k, v in per.items():
            if k in tot: tot[k] = [x + y for x, y in zip(tot[k], v)]
        if days[-1] in per: nm = 'brief' if any(f.startswith(b + os.sep) for b in BRF) else _job_name(f, titles); jobs[nm] = [x + y for x, y in zip(jobs.get(nm, [0, 0, 0, 0]), per[days[-1]])]
    out = dict(days=[[k] + tot[k] for k in days], jobs=sorted(([k] + v for k, v in jobs.items()), key=lambda q: -sum(q[1:]))[:16],
               note="The account's weekly usage % is not readable from here: it is not written to this Mac.")
    if claude == os.path.join(HOME, '.claude', 'projects'): _USE['_all'] = (time.time(), out)
    return out


# ---------------------------------------------------------------- CONSOLE: console.py, its socket and its stream
CDIR = os.path.join(W.DATA, 'console'); CSTREAM = os.path.join(CDIR, 'stream.jsonl'); CSOCK = W.console_sock()
VENV_PY = os.path.join(W.WORK, '.venv', 'bin', 'python'); CONSOLE_PY = os.path.join(W.WORK, 'console.py'); CPROC = {}; CLOCK = threading.Lock()


def console_cmd(d, timeout=8):
    """one command to console.py and its answer (OSError: it is not running)"""
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM); s.settimeout(timeout); buf = b''
    try:
        s.connect(CSOCK); s.sendall((json.dumps(d) + '\n').encode())
        while not buf.endswith(b'\n'):
            ch = s.recv(65536)
            if not ch: break
            buf += ch
    finally: s.close()
    try: return json.loads(buf or b'{}')
    except ValueError: raise OSError('no answer from console.py')


def console_status():
    p = CPROC.get('p')
    if p is not None and p.poll() is not None: CPROC.pop('p', None)          # (reaped)
    try: return dict(console_cmd(dict(cmd='status'), 3), up=True)
    except OSError: return dict(up=False, venv=os.path.exists(VENV_PY))


def console_start():
    """console.py's status, starting it first when it is not running (its own process group: it outlives a RESTART of this server; (15 Dec) the
    close ends it, closing.py); ValueError: no venv, or it did not come up"""
    with CLOCK:
        st = console_status()
        if st.get('up'): return st
        if not os.path.exists(VENV_PY): raise ValueError('the console needs its venv: /opt/homebrew/bin/python3.12 -m venv v10/work/.venv && v10/work/.venv/bin/pip install claude-agent-sdk')
        os.makedirs(CDIR, exist_ok=True)
        with open(os.path.join(CDIR, 'console.log'), 'a') as log:
            CPROC['p'] = subprocess.Popen([VENV_PY, CONSOLE_PY], cwd=W.REPO, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True, close_fds=True)
        closing.own(CPROC['p'], 'console')          # (15 Dec) it outlives a RESTART, never the close
        for _ in range(100):
            time.sleep(0.15); st = console_status()
            if st.get('up'): return st
            if CPROC['p'].poll() is not None: break
        raise ValueError('console.py did not start: see v10/work/data/console/console.log')


def console_post(path, d):
    k = path.rsplit('/', 1)[-1]
    if k in ('send', 'new') and os.environ.get('BOARD_CONSOLE') == 'off':          # (12 Dec) a scratch dashboard (ui_serve.sh) never starts console.py, a real agent in this checkout
        raise ValueError('the console is off on this dashboard (BOARD_CONSOLE=off)')
    if k == 'send':
        text, previews = project_http.message_assets(d,20000)
        if not text: raise ValueError('an empty message')
        imgs = [os.path.join(SNAPS, n) for n in (d.get('snaps') or [])[:4] if isinstance(n, str) and SNAP_RE.match(n) and os.path.isfile(os.path.join(SNAPS, n))]
        if len(imgs)+len(previews)>4: raise ValueError('Choose up to four attachments.')
        console_start(); return console_cmd(dict(cmd='send', text=text, images=imgs+previews))
    if k == 'new': console_start(); return console_cmd(dict(cmd='new'))
    if k == 'interrupt':
        try: return console_cmd(dict(cmd='interrupt'))
        except OSError: return dict(ok=True, up=False)
    if k == 'decide':
        try: return console_cmd(dict(cmd='decide', id=str(d.get('id') or '')[:40], allow=d.get('allow') is True, note=str(d.get('note') or '')[:300]))
        except OSError: raise ValueError('the console is not running')
    raise ValueError('not a console command')


def console_history(since):
    """the current conversation's lines after seq since (the newest 3000 lines' last conversation), text deltas left out where the final block is there"""
    try:
        with open(CSTREAM, 'rb') as f: f.seek(0, 2); n = f.tell(); at = max(0, n - 4 * 1024 * 1024); f.seek(at); raw = f.read()
    except OSError: return [], 0
    raw = raw[:raw.rfind(b'\n') + 1]; n = at + len(raw); L = []                   # (whole lines only: the stream goes on from n)
    for line in raw.decode('utf-8', 'replace').splitlines()[-3000:]:
        try: e = json.loads(line)
        except ValueError: continue
        if isinstance(e, dict) and isinstance(e.get('seq'), int): L.append(e)
    if not L: return [], n
    c = L[-1].get('c'); L = [e for e in L if e.get('c') == c and e['seq'] > since]; fin = {e.get('id') for e in L if e.get('k') == 't'}
    return [e for e in L if not (e.get('k') == 'd' and e.get('id') in fin)], n


# ---------------------------------------------------------------- THE WI-FI (6 Dec): a second listener for paired devices, the pairing pages, failed tries
class LanListener:
    """the Wi-Fi listener: this Mac's Wi-Fi address (common.wifi_ip), the same port; looked up every 10 s, bound again when the address changes, none while there is none"""
    def __init__(self): self.port, self.ip, self.srv = W.PORT, '', None

    def run(self):
        told = ''
        while True:
            try:
                ip = W.wifi_ip()
                if ip != self.ip or (ip and not self.srv):
                    self.stop(); self.ip = ''
                    if ip:
                        s = ThreadingHTTPServer((ip, self.port), LanHandler); s.daemon_threads = True; s.lan = True
                        threading.Thread(target=s.serve_forever, name='wifi-serve', daemon=True).start(); self.srv = s
                        print('Wi-Fi: http://%s:%d/ and http://%s:%d/ (paired devices only)' % (ip, self.port, W.local_name(), self.port), flush=True)
                    self.ip = ip; told = ''
            except OSError as e:                                                # (the address is not ready yet, or the port is taken there: the next look)
                if str(e) != told: told = str(e); print('Wi-Fi listener: %s' % e, flush=True)
            time.sleep(10)

    def stop(self):
        s, self.srv = self.srv, None
        if s: s.shutdown(); s.server_close()


LANW = LanListener(); SEEN = {}; SAVED = {}; REFUSED = [0.0]


def lan_names():
    """the names the Wi-Fi listener answers to (lower case): this Mac's Wi-Fi address now, the Wi-Fi address in the local settings (BOARD_LAN_ADDRESS), its .local name"""
    return {x.lower() for x in (LANW.ip, W.HOME_IP, W.local_name(), W.HOME_NAME) if x}


class Tries:
    """failed pairing tries: at most `per` from an address and `total` from all in `window` seconds, then 429. A pairing link (a used, expired or
    wrong code): 8 and 24 in 10 minutes. (13 Dec) A code typed on the Not paired page: 5 and 24 in 5 minutes, so after 5 wrong codes a device waits"""
    def __init__(self, per=8, total=24, window=600): self.per, self.total, self.window, self.t, self.lock = per, total, window, {}, threading.Lock()

    def blocked(self, ip):
        with self.lock:
            now = time.time(); self.t = {k: L for k, L in ((k, [x for x in v if now - x < self.window]) for k, v in self.t.items()) if L}
            return len(self.t.get(ip, ())) >= self.per or sum(len(v) for v in self.t.values()) >= self.total

    def fail(self, ip):
        with self.lock: self.t.setdefault(ip, []).append(time.time())


TRIES = Tries(); TYPED = Tries(5, 24, 300)


def device_name(ua):
    """'iPhone · Safari' from a User-Agent"""
    u = str(ua or '')
    o = next((n for k, n in (('iPhone', 'iPhone'), ('iPad', 'iPad'), ('Android', 'Android'), ('Macintosh', 'Mac'), ('Windows', 'Windows'), ('Linux', 'Linux')) if k in u), 'device')
    b = next((n for k, n in (('HeadlessChrome', 'headless Chrome'), ('EdgiOS', 'Edge'), ('Edg/', 'Edge'), ('CriOS', 'Chrome'), ('FxiOS', 'Firefox'), ('Firefox/', 'Firefox'),
                             ('SamsungBrowser', 'Samsung Internet'), ('Chrome/', 'Chrome'), ('Safari/', 'Safari')) if k in u), 'browser')
    return o + ' · ' + b


TINY_CSS = ("body{margin:0;padding:calc(48px + env(safe-area-inset-top)) max(24px,env(safe-area-inset-right)) 32px max(24px,env(safe-area-inset-left));background:#fff;color:#121314;"
            "font:300 15px/1.55 'JetBrains Mono',ui-monospace,Menlo,monospace;-webkit-font-smoothing:antialiased;-webkit-text-size-adjust:100%}"
            "h1{font:800 21px/1.2 'Gabarito',system-ui,sans-serif;letter-spacing:.08em;text-transform:uppercase;margin:0 0 14px}p{margin:0 0 14px;max-width:34em}b{font-weight:500}"
            "small{color:#6a6e74;font-size:12.5px}form{margin:0}.b{display:block;box-sizing:border-box;width:100%;max-width:420px;margin:24px 0 18px;padding:16px;border:1px solid #121314;"
            "border-radius:2px;background:#121314;color:#fff;font:500 14px 'JetBrains Mono',ui-monospace,Menlo,monospace;letter-spacing:.08em;text-align:center;text-decoration:none;cursor:pointer}"
            "label{display:block;font-weight:500;margin:22px 0 8px}input{display:block;box-sizing:border-box;width:100%;max-width:420px;padding:13px 14px;border:1px solid #121314;"
            "border-radius:2px;background:#fff;color:#121314;font:500 22px/1.2 'JetBrains Mono',ui-monospace,Menlo,monospace;letter-spacing:.14em;text-transform:uppercase}"
            "input:focus{outline:2px solid #2973f2;outline-offset:2px}.e{color:#c0262d;border-left:2px solid #c0262d;padding:4px 10px}")
TINY_H = {'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; manifest-src 'self'; img-src 'self'; form-action 'self'; base-uri 'none'; frame-ancestors 'none'",
          'X-Frame-Options': 'DENY', 'Referrer-Policy': 'same-origin', 'X-Content-Type-Options': 'nosniff'}          # (same-origin, not no-referrer: under no-referrer a form's POST says Origin: null)
# (13 Dec, the installable app) an app on a phone's home screen keeps its own cookies, apart from the browser's: it pairs by typing the code the Mac's
# Projects page shows under its QR (the same pairing as the QR's link: one use, the same expiry)
NOT_PAIRED = ('<h1>Not paired</h1><p>This device is not paired with the work dashboard.</p>%s'
              '<form method="post" action="/pair"><label for="short">Enter the code shown on your Mac</label><input id="short" name="short" required maxlength="9" '
              'autocomplete="one-time-code" autocapitalize="characters" autocorrect="off" spellcheck="false" enterkeyhint="go">'
              '<button class="b" type="submit">PAIR THIS DEVICE</button></form><p><small>Pair it from the Mac: scan the code on its Projects page.</small></p>')
WRONG_CODE = '<p class="e" role="alert">That code is not valid: it was used already, has expired (30 minutes) or is mistyped.</p>'
NOT_VALID = ('<h1>Link not valid</h1><p>This pairing link was used already, has expired (30 minutes) or is mistyped.</p>'
             '<p><small>Scan the new code on the Mac’s Projects page, or make one with python3 v10/work/log.py pair.</small></p>')
TOO_MANY = '<h1>Too many tries</h1><p>Wait 10 minutes, then open the pairing link again.</p>'
TOO_MANY_TYPED = '<h1>Too many tries</h1><p>Wait 5 minutes, then type the code shown on your Mac again.</p>'
PAIR_FORM = ('<h1>Pair this device</h1><p>It will open the folding-board work dashboard on this Mac, over the Wi-Fi, until you revoke it.</p>'
             '<form method="post" action="/pair"><input type="hidden" name="code" value="%s"><button class="b" type="submit">PAIR THIS DEVICE</button></form>'
             '<p><small>One use, valid until %s. Plain HTTP on your home Wi-Fi, like a 3D printer’s page.</small></p>')
PAIRED = '<h1>Paired</h1><p><b>%s</b> opens your projects now.</p><a class="b" href="/">OPEN YOUR PROJECTS</a><p><small>Remove it any time: the Projects page, DEVICES.</small></p>'
MAC_PAGE = '<h1>This Mac</h1><p>This Mac needs no pairing.</p><a class="b" href="/">OPEN THE DASHBOARD</a>'


def tiny(title, body, head=''):
    """a page of a few lines (pairing, not paired): no script, no data; the installable app's tags, as on every page a phone opens"""
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
            '<meta name="referrer" content="same-origin">' + project_http.APP_HEAD + head + '<title>' + title + '</title><style>' + TINY_CSS + '</style></head><body>' + body + '</body></html>')


class Handler(BaseHTTPRequestHandler):
    server_version = 'board-work/1'
    dev = None                                                                  # (the Wi-Fi listener: this request's paired device)

    def log_message(self, fmt, *args): pass                                     # quiet: the dashboard is the log

    def _send(self, code, body, ctype='application/json', extra=None, cache='no-store'):
        b = body if isinstance(body, bytes) else (json.dumps(body) if ctype == 'application/json' else body).encode()
        self.send_response(code); self.send_header('Content-Type', ctype + ('; charset=utf-8' if ctype.startswith(('text/', 'application/json')) else ''))
        self.send_header('Content-Length', str(len(b))); self.send_header('Cache-Control', cache)
        for k, v in (extra or {}).items(): self.send_header(k, v)
        self.end_headers(); self.wfile.write(b)

    def _body(self):
        n = int(self.headers.get('Content-Length') or 0)
        if n > 40 * 1024 * 1024: raise ValueError('request too large')
        return json.loads(self.rfile.read(n) or b'{}')

    def _lan(self): return bool(getattr(self.server, 'lan', False))

    def _ours(self):
        """only this page: Host one of this listener's names (loopback: 127.0.0.1:<port> or localhost:<port>; the Wi-Fi: lan_names()), and an Origin, if any, the same
        (no other site, no DNS rebinding)"""
        p = self.server.server_address[1]; h = self.headers.get('Host'); o = self.headers.get('Origin')
        if self._lan(): ok = {'%s:%d' % (x, p) for x in lan_names()}; h = (h or '').lower(); o = o.lower() if o else o
        else: ok = {'127.0.0.1:%d' % p, 'localhost:%d' % p}
        return h in ok and (o is None or o in {'http://' + x for x in ok})

    def _device(self):
        """loopback (this Mac): True. The Wi-Fi: the paired device whose key is in the request's cookie fb_device, else None"""
        if not self._lan(): return True
        for c in (self.headers.get('Cookie') or '').split(';'):
            k, _, v = c.strip().partition('=')
            d = W.device_of(v.strip()) if k == W.DEV_COOKIE else None
            if not d: continue
            self.dev = d; now = time.time(); ip = self.client_address[0]; SEEN[d['id']] = (now, ip)
            if now - SAVED.get(d['id'], 0) > 600 or d.get('ip') != ip:          # (its last request: written at most every 10 minutes)
                SAVED[d['id']] = now
                try: W.device_seen(d['id'], now, ip)
                except OSError: pass
            return d
        return None

    def _tiny(self, code, title, body, head='', extra=None):
        return self._send(code, tiny(title, body, head), 'text/html', dict(TINY_H, **(extra or {})))

    def _notpaired(self):
        """the Wi-Fi without a paired device's cookie (or with a wrong Host): no data, ever"""
        if urlparse(self.path).path.startswith('/api/'): return self._send(403, dict(error='not paired'), extra=TINY_H)
        return self._tiny(403, 'Not paired', NOT_PAIRED % '')

    def _pair(self, post):
        """GET /pair?code=: PAIR THIS DEVICE (nothing spent: a link preview cannot use the code up); POST /pair code=: the code spent, the cookie set, the dashboard next.
        (13 Dec) POST /pair short=: the code typed on the Not paired page pairs the same way (one use with its link); after 5 wrong ones from an address
        it waits 5 minutes. Neither code is ever logged"""
        if not self._lan(): return self._tiny(200, 'This Mac', MAC_PAGE)
        ip = self.client_address[0]
        if TRIES.blocked(ip): return self._tiny(429, 'Too many tries', TOO_MANY)
        typed = False
        if post:
            try: n = int(self.headers.get('Content-Length') or 0)
            except ValueError: n = -1
            if self.headers.get('Sec-Fetch-Site') not in (None, 'same-origin') or not 0 <= n <= 2048: return self._notpaired()
            form = parse_qs(self.rfile.read(n).decode('ascii', 'replace'), keep_blank_values=True); typed = 'short' in form
            if typed and TYPED.blocked(ip): return self._tiny(429, 'Too many tries', TOO_MANY_TYPED)
            name = device_name(self.headers.get('User-Agent'))
            r = W.pair_redeem_short(form['short'][0], name, ip) if typed else W.pair_redeem((form.get('code') or [''])[0], name, ip)
            if r:
                dev, key = r; SEEN[dev['id']] = (time.time(), ip); SAVED[dev['id']] = time.time()
                W.add_event('owner', 'pair', 'dashboard', 'paired %s (%s)' % (dev['name'], ip))
                return self._tiny(200, 'Paired', PAIRED % hesc(dev['name']), '<meta http-equiv="refresh" content="1;url=/">',
                                  {'Set-Cookie': '%s=%s; Path=/; Max-Age=%d; HttpOnly; SameSite=Strict' % (W.DEV_COOKIE, key, 400 * 86400)})
        else:
            if self._device():
                if parse_qs(urlparse(self.path).query).get('workspace')==['board']:
                    return self._send(303,b'',extra={'Location':project_http.workspace(projects.BOARD)})
                return self._tiny(200, 'Paired', PAIRED % hesc(self.dev['name']) + '<p><small>This device was paired already: the link is not used up.</small></p>')
            code = (parse_qs(urlparse(self.path).query).get('code') or [''])[0]; exp = W.pair_exp(code)
            if exp: return self._tiny(200, 'Pair this device', PAIR_FORM % (code, time.strftime('%H:%M', time.localtime(exp))))
        (TYPED if typed else TRIES).fail(ip)
        if time.time() - REFUSED[0] > 60:                                         # (in the log at most once a minute)
            REFUSED[0] = time.time(); W.add_event('dashboard', 'pair', 'dashboard', 'pairing refused from %s: a used, expired or wrong code' % ip)
        if typed: return self._tiny(403, 'Not paired', NOT_PAIRED % WRONG_CODE)          # (the field again, to type the code anew)
        return self._tiny(403, 'Link not valid', NOT_VALID)

    def _devices(self):
        L = W.devices()
        for x in L:
            s = SEEN.get(x['id'])
            if s and s[0] > float(x.get('seen') or 0): x['seen'], x['ip'] = round(s[0], 1), s[1]
        return dict(devices=L, me=self.dev['id'] if isinstance(self.dev, dict) else None, mac=not self._lan(), lan=dict(ip=LANW.ip, name=W.local_name(), port=LANW.port, on=bool(LANW.srv)))

    def _tok(self, q=None):
        """the page's per-start token: the X-Board-Token header (or ?token= on the console's stream)"""
        t = self.headers.get('X-Board-Token') or ((q or {}).get('token') or [''])[0]
        return bool(t) and hmac.compare_digest(str(t).encode(), TOKEN.encode())

    def _console_ok(self, post):
        """the console's requests: also same-origin by the browser's own word (Sec-Fetch-Site, when sent), and a POST names its Origin"""
        sf = self.headers.get('Sec-Fetch-Site')
        return (sf is None or sf == 'same-origin') and (not post or self.headers.get('Origin') is not None)

    def _refuse(self, why='a stale page: reload it (the server restarted)'):
        return self._send(403, dict(error=why, reload=True))

    def _json_body(self):
        if (self.headers.get('Content-Type') or '').split(';')[0].strip().lower() != 'application/json': raise ValueError('a JSON body (Content-Type: application/json)')
        return self._body()

    def _order(self, rel, download=False, name=''):
        f = order_file(rel)
        if not f: return self._send(404, dict(error='not a file of v10/ORDER'))
        # (12 Dec, NEXT 5.4) saved under the name the page gives it (?name=, the link's download name, same kind of file), else the file's own
        want = re.sub(r'[\x00-\x1f\x7f"\\/:*?<>|]+', ' ', name or '').strip()[:140]
        base = want if want and os.path.splitext(want)[1].lower() == os.path.splitext(f)[1].lower() else os.path.basename(f).replace('"', '')
        plain = base.encode('ascii', 'replace').decode().replace('?', '_')
        how = 'inline' if not download and f.lower().endswith('.pdf') else 'attachment'
        disposition = '%s; filename="%s"' % (how, plain) + ("; filename*=UTF-8''" + quote(base, safe='') if plain != base else '')
        return self._send(200, open(f, 'rb').read(), DL[os.path.splitext(f)[1].lower()], {'X-Content-Type-Options': 'nosniff', 'Content-Disposition': disposition})          # (no CSP sandbox here: Chrome drops a download whose response is sandboxed)

    settings = staticmethod(settings)
    save_selection = staticmethod(save_selection)
    save_reviewed = staticmethod(save_reviewed)

    def dashboard_file(self):
        return Path(PAGE)

    def board(self):
        """(13 Dec: the board is a project like any other, opened at its project path) the board's page at /p/folding-board/ (project_http.route),
        as '/' served it before: its dashboard document with the dashboard's token; no board export, the Projects page"""
        if not self.dashboard_file().is_file(): return self._send(302, b'', 'text/plain', {'Location': '/projects'})
        from dashboard_document import board_document
        return self.dashboard(board_document(PAGE) + ''.join(INJECT), 'board-token', TOKEN)

    def dashboard(self, html, token_name, token):
        # (13 Dec) the board and a project's page as served carry the installable app's tags (not the page built into a file: it opens offline)
        html = html.replace('<head>', f'<head>\n<meta name="{token_name}" content="{token}">' + project_http.APP_HEAD + project_http.APP_SCRIPT, 1)
        return self._send(200, html, 'text/html', {'Referrer-Policy':'no-referrer', 'X-Frame-Options':'DENY',
            'Content-Security-Policy':"frame-ancestors 'none'; object-src 'none'; base-uri 'none'",
            'X-Content-Type-Options':'nosniff'})

    def do_GET(self):
        u = urlparse(self.path); path = u.path
        if not self._ours(): return self._notpaired() if self._lan() else self._send(403, dict(error='only http://127.0.0.1:%d/ or http://localhost:%d/' % ((self.server.server_address[1],) * 2)))
        if project_http.matches(path): return project_http.dispatch(self, urlparse(self.path), TOKEN, LANW)
        if path == '/pair': return self._pair(False)
        if not self._device(): return self._notpaired()
        try:
            if path in ('/', '/index.html'):
                # (13 Dec: the Projects page is the default path) '/' opens the Projects page on every device. An old
                # address of the board ('/?board' from earlier today, '/?brief=open', '/?rev=…') opens the board's own, /p/folding-board/, with its
                # query; the browser keeps the hash (#ws=…) on the way
                rest = '&'.join(p for p in u.query.split('&') if p and p.split('=')[0] != 'board')
                if u.query: return self._send(302, b'', 'text/plain', {'Location': project_http.workspace(projects.BOARD) + ('?' + rest if rest else '')})
                return self._send(303, b'', 'text/plain', {'Location': '/projects'})
            if path == '/api/devices': return self._send(200, self._devices())
            if path == '/api/server': return self._send(200, CODE.state())          # (12 Dec, D13) has the server's own code changed since it started?
            if path.startswith('/api/console/'):
                q = parse_qs(u.query)
                if not self._tok(q) or not self._console_ok(False): return self._refuse()
                if path == '/api/console/stream': return self._cstream(q)
                if path == '/api/console/status': return self._send(200, console_status())
                return self._send(404, dict(error='not found'))
            if path == '/api/state':
                owners()
                jobs = json.load(open(W.SERVER)) if os.path.exists(W.SERVER) else {}
                h, ck = _design()
                return self._send(200, dict(now=time.time(), events=W.read_events(1500), jobs=jobs, issues=W.list_issues(), design=h, checked=ck, reviewed=_read(W.REVIEWED),
                                            images=images(), watch=sorted(WATCH.config()), registry=registry(), tasks=tasks(), approvals=approvals.safe_state(projects.BOARD), **steer()))
            if path == '/api/approvals' or path.startswith('/api/approvals/'): return approvals.http(self, 'GET', path[len('/api/approvals'):], projects.BOARD)
            if path == '/api/stream': return self._stream()
            if path == '/api/chat': return self._send(200, chat())
            if path == '/api/img':
                q = parse_qs(u.query); r, p = q.get('r', [''])[0], q.get('p', [''])[0]; f = WATCH.resolve(r, p)
                if not f and WATCH.gone(r, p): return self._send(200, GONE, 'image/svg+xml', SAFE)
                if not f: return self._send(404, dict(error='not a picture in a watched folder'))
                if q.get('s', ['f'])[0] == 't': b, ct = thumb(f)
                elif os.path.getsize(f) > 80 * 1024 * 1024: return self._send(413, dict(error='larger than 80 MB'))
                else: b, ct = open(f, 'rb').read(), PICS[os.path.splitext(f)[1].lower()]
                return self._send(200, b, ct, SAFE, cache='private, max-age=604800')          # (the page asks with the picture's time in the address)
            if path == '/api/casemap':
                q = parse_qs(u.query); b = case_map(q.get('half', [''])[0], q.get('case', [''])[0], float(q.get('qs', ['0'])[0] or 0),q.get('digest',[None])[0])
                return self._send(200, b, 'application/octet-stream') if b else self._send(204, b'', 'application/octet-stream')          # (none yet: the page shows the envelope)
            if path == '/api/wiring/electrical':          # (11 Dec) the guide's Electronics: a board wiring solve's electrical model, for a page built before it (page/wiring_model.py)
                q = parse_qs(u.query); pages = os.path.join(W.V10, 'page')
                if pages not in sys.path: sys.path.insert(0, pages)
                import wiring_model
                m = wiring_model.for_source(q.get('source', [''])[0], q.get('tag', [''])[0])
                return self._send(200, m) if m else self._send(404, dict(error='no wiring solve there'))
            if path.startswith('/order/'): q = parse_qs(u.query); return self._order(unquote(path[7:]), q.get('download') == ['1'], q.get('name', [''])[0])
            if path == '/api/settings': return self._send(200, settings())
            if path == '/api/usage': return self._send(200, usage())
            if path == '/api/compute' or path.startswith('/api/compute/'):          # (12 Dec: /runs and /map, Analysis's finished named runs: compute.py)
                return compute.http(self, 'GET', path[len('/api/compute'):], {k: v[0] for k, v in parse_qs(u.query).items()})
            if path == '/api/running': return self._send(200, running())
            if path == '/api/issues': return self._send(200, W.list_issues())
            parts = path.strip('/').split('/')
            if len(parts) == 3 and parts[:2] == ['api', 'issues']: return self._send(200, W.load_issue(parts[2]))
            if len(parts) == 4 and parts[:2] == ['api', 'issues']:
                f = W.issue_path(parts[2], parts[3])
                if os.path.exists(f): return self._send(200, open(f, 'rb').read(), 'image/png')
            if path == '/favicon.ico': return self._send(204, b'', 'image/x-icon')
            return self._send(404, dict(error='not found'))
        except (ValueError, OSError) as e:
            return self._send(400, dict(error=str(e)))

    def do_POST(self):
        path = urlparse(self.path).path; con = path in ('/api/console/attachment', '/api/console/send', '/api/console/interrupt', '/api/console/new', '/api/console/decide')
        if not self._ours(): return self._notpaired() if self._lan() else self._send(403, dict(error='only this page writes here'))
        if project_http.matches(path): return project_http.dispatch(self, urlparse(self.path), TOKEN, LANW)
        if path == '/pair': return self._pair(True)
        if not self._device(): return self._notpaired()
        if path == '/api/restart':          # (12 Dec, D13) RESTART in NEEDS YOU: the owner's click only (the page's token, the board's or its project's, and an Origin)
            try: d = self._json_body()
            except ValueError as e: return self._send(400, dict(error=str(e)))
            pid = str(d.get('project') or '') if isinstance(d, dict) else ''
            mine = bool(re.fullmatch(r'folding-board|[0-9a-f]{20}', pid)) and hmac.compare_digest(project_http.scoped_token(TOKEN, pid).encode(), (self.headers.get('X-Project-Token') or '').encode())
            if not (self._tok() or mine) or not self.headers.get('Origin'): return self._refuse()
            CODE.check(); CODE.held = ''
            why = restart_hold()          # (a stress run, or a console with old code that is answering: the item says why, nothing restarts)
            if why: return self._send(409, dict(error=why))
            restart_later()
            return self._send(202, dict(restarting=True, started=STARTED))
        apv = path == '/api/approvals' or path.startswith('/api/approvals/'); cmp = path.startswith('/api/compute/')
        if not con and not apv and not cmp and path not in ('/api/issues', '/api/reviewed', '/api/selection', '/api/control', '/api/inbox', '/api/loads', '/api/settings', '/api/devices/pair', '/api/devices/revoke', '/api/snap'):
            return self._send(404, dict(error='not found'))
        if not self._tok() or (con and not self._console_ok(True)): return self._refuse()
        if apv: return approvals.http(self, 'POST', path[len('/api/approvals'):], projects.BOARD)          # (9 Dec: the approvals queue; approve and decline: the owner's click only)
        if cmp:
            try: return compute.http(self, 'POST', path[len('/api/compute'):], self._json_body())
            except (ValueError, OSError) as e: return self._send(400, dict(error=str(e)))
        try:
            if path == '/api/console/attachment':
                with projects.database() as db:
                    return project_http.upload(self, db, projects.BOARD, parse_qs(urlparse(self.path).query))
            d = self._json_body()
            if not isinstance(d, dict): raise ValueError('a JSON object')
            if con: return self._send(202 if path.endswith('/send') else 200, console_post(path, d))
            if path == '/api/devices/pair':
                if self._lan(): return self._send(403, dict(error='pairing links are made on the Mac'))
                code, exp, short = W.pair_code(short=True); W.add_event('dashboard', 'pair', 'dashboard', 'pairing link made (Settings, one use, 30 min)')
                return self._send(201, dict(links=W.pair_links(code, self.server.server_address[1], LANW.ip), exp=exp, short=short))
            if path == '/api/devices/revoke':
                g = W.revoke(str(d.get('id') or '')[:16]); W.add_event('owner', 'revoke', 'dashboard', 'unpaired %s' % g['name'])
                return self._send(200, self._devices())
            if path == '/api/control': return self._send(200, W.control(d))
            if path == '/api/inbox':
                if d.get('attachments'): d['text'], _ = project_http.message_assets(d,4000)
                return self._send(201, W.message(d))
            if path == '/api/loads': return self._send(201, save_loads(d))
            if path == '/api/settings': return self._send(200, settings(d))
            if path == '/api/snap': return self._send(201, save_snap(d))
            if path == '/api/reviewed': return self._send(200, save_reviewed(d))
            if path == '/api/selection': return self._send(200, save_selection(d))
            q = W.new_issue(d.get('title'), d.get('text'), d.get('author', 'claude'), d.get('parts'), d.get('viewpoint'), d.get('markup'), d.get('snapshot'))
            return self._send(201, q)
        except (ValueError, OSError) as e:
            return self._send(400, dict(error=str(e)))

    def do_PATCH(self):
        parts = urlparse(self.path).path.strip('/').split('/')
        if not self._ours(): return self._notpaired() if self._lan() else self._send(403, dict(error='only this page writes here'))
        url = urlparse(self.path)
        if project_http.matches(url.path): return project_http.dispatch(self, url, TOKEN, LANW)
        if not self._device(): return self._notpaired()
        if len(parts) != 3 or parts[:2] != ['api', 'issues']: return self._send(404, dict(error='not found'))
        if not self._tok(): return self._refuse()
        try:
            d = self._json_body()
            return self._send(200, W.update_issue(parts[2], status=d.get('status'), comment=d.get('comment'), author=d.get('author', 'claude'), snapshot=d.get('snapshot'), approve=d.get('approve') is True))
        except FileNotFoundError: return self._send(404, dict(error='no such issue'))
        except (ValueError, OSError) as e: return self._send(400, dict(error=str(e)))

    def _cstream(self, q):
        """the console's stream: the current conversation (after the page's last seq: Last-Event-ID or ?since=), then each new line as console.py writes it (~0.1 s);
        'proc' {up} every 3 s (console.py's pid alive)"""
        try: since = int(self.headers.get('Last-Event-ID') or (q.get('since') or ['0'])[0] or 0)
        except ValueError: since = 0
        self.send_response(200); self.send_header('Content-Type', 'text/event-stream'); self.send_header('Cache-Control', 'no-store'); self.send_header('Connection', 'close'); self.end_headers()
        def send(e): self.wfile.write(('id: %d\nevent: c\ndata: %s\n\n' % (e['seq'], json.dumps(e, ensure_ascii=False, separators=(',', ':')))).encode()); self.wfile.flush()
        def alive():
            try: pid = int(open(os.path.join(CDIR, 'console.pid')).read().strip()); os.kill(pid, 0); return os.path.exists(CSOCK)
            except (OSError, ValueError): return False
        try:
            L, pos = console_history(since); last = since
            for e in L: send(e); last = e['seq']
            up = alive(); self.wfile.write(('event: proc\ndata: {"up":%s}\n\n' % ('true' if up else 'false')).encode()); self.wfile.flush(); tp = beat = tdv = time.time()
            while True:
                if self.dev and time.time() - tdv > 2:                           # (a device revoked meanwhile: its stream ends)
                    tdv = time.time()
                    if not W.device_alive(self.dev['id']): return
                n = os.path.getsize(CSTREAM) if os.path.exists(CSTREAM) else 0
                if n < pos: pos = 0                                               # (cut short by console.py: read again, after the last seq sent)
                if n > pos:
                    with open(CSTREAM, 'rb') as h: h.seek(pos); chunk = h.read(n - pos)
                    keep = chunk.rfind(b'\n') + 1; pos += keep
                    for line in chunk[:keep].decode('utf-8', 'replace').splitlines():
                        try: e = json.loads(line)
                        except ValueError: continue
                        if isinstance(e, dict) and isinstance(e.get('seq'), int) and e['seq'] > last: send(e); last = e['seq']
                if time.time() - tp > 3:
                    tp = time.time(); u = alive()
                    if u != up: up = u; self.wfile.write(('event: proc\ndata: {"up":%s}\n\n' % ('true' if up else 'false')).encode()); self.wfile.flush()
                if time.time() - beat > 15: self.wfile.write(b': ping\n\n'); self.wfile.flush(); beat = time.time()
                time.sleep(0.1)
        except (BrokenPipeError, ConnectionResetError, OSError):
            return

    def _stream(self):
        """new events and pictures, changed issues and the queue, as they appear on disk (whoever wrote them: the page, log.py, the hook, the picture feed, server_watch.py);
        every 10 s the design's fingerprint and its checks (a 'design' event when either changes); a 'page' event when the page is rebuilt (the open tab offers RELOAD)"""
        self.send_response(200); self.send_header('Content-Type', 'text/event-stream'); self.send_header('Cache-Control', 'no-store'); self.send_header('Connection', 'close'); self.end_headers()
        size = lambda f: os.path.getsize(f) if os.path.exists(f) else 0
        pos, ipos = size(W.EVENTS), size(W.IMAGES); seen = W.issue_mtimes(); jm = _mtime(W.SERVER); beat = time.time(); sm = steer_t(); rm = reg_sig(); am = approvals.signature()
        dz, dt, pm = _design(), time.time(), page_stamp()
        def send(kind, obj): self.wfile.write(('event: %s\ndata: %s\n\n' % (kind, json.dumps(obj, separators=(',', ':')))).encode()); self.wfile.flush()
        def tail(f, at, kind, restart):
            n = size(f)
            if n < at: at = 0 if restart else n                               # (a new events file: from its start; the picture feed cut short: from its end)
            if n > at:
                with open(f, 'rb') as h: h.seek(at); chunk = h.read(n - at)
                keep = chunk.rfind(b'\n') + 1; at += keep
                for line in chunk[:keep].decode('utf-8', 'replace').splitlines():
                    try: send(kind, json.loads(line))
                    except ValueError: pass
            return at
        try:
            send('hello', dict(now=time.time())); tdv = time.time()
            owners()
            send('reg', registry()); tk = json.dumps(tasks(), sort_keys=True); send('tasks', json.loads(tk))          # (10 Dec: the tasks, then each change)
            send('approvals', approvals.safe_state(projects.BOARD))          # (9 Dec: the queue as the stream starts: an item queued between /api/state and here is not missed)
            while True:
                if self.dev and time.time() - tdv > 2:                           # (a device revoked meanwhile: its stream ends)
                    tdv = time.time()
                    if not W.device_alive(self.dev['id']): return
                pos = tail(W.EVENTS, pos, 'ev', True); ipos = tail(W.IMAGES, ipos, 'img', False)
                now = W.issue_mtimes()
                for iid, mt in now.items():
                    if seen.get(iid) != mt:
                        try: send('issue', W.load_issue(iid))
                        except (ValueError, OSError): pass
                seen = now
                m = os.path.getmtime(W.SERVER) if os.path.exists(W.SERVER) else 0
                if m != jm:
                    jm = m
                    try: send('jobs', json.load(open(W.SERVER)))
                    except (ValueError, OSError): pass
                m = reg_sig()
                if m != rm: rm = m; owners(); send('reg', registry())          # (6 Dec: the job registry, read when it changed)
                m = json.dumps(tasks(), sort_keys=True)
                if m != tk: tk = m; send('tasks', json.loads(m))
                m = approvals.signature()
                if m != am: am = m; send('approvals', approvals.safe_state(projects.BOARD))          # (9 Dec: the approvals queue, read when it changed)
                m = steer_t()
                if m != sm: sm = m; send('steer', steer())
                if time.time() - dt > 10:
                    dt = time.time(); d2 = _design()
                    if d2 != dz: dz = d2; send('design', dict(design=d2[0], checked=d2[1]))
                m = page_stamp()
                if m != pm: pm = m; send('page', dict(t=m))
                if time.time() - beat > 15: self.wfile.write(b': ping\n\n'); self.wfile.flush(); beat = time.time()
                time.sleep(0.5)
        except (BrokenPipeError, ConnectionResetError, OSError):
            return


class LanHandler(Handler):
    timeout = 120                                                               # (the Wi-Fi: a connection that sends nothing, or stops reading, is closed)


def main():
    global PAGE
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0]); ap.add_argument('--port', type=int, default=8765); ap.add_argument('--no-browser', action='store_true')
    ap.add_argument('--no-lan', action='store_true', help='loopback only (tests)')
    ap.add_argument('--page', default=PAGE); ap.add_argument('--inject', action='append', default=[]); a = ap.parse_args()
    PAGE = a.page; INJECT.extend(open(f).read() for f in a.inject)
    closing.started()          # (15 Dec) this run's name for everything it starts (BOARD_SERVER_PID, BOARD_SERVER_RUN): before a worker starts
    projects.initialize()
    project_http.project_queue.resume()
    os.makedirs(W.ISSUES, exist_ok=True)
    if not os.path.exists(W.PLAN): W.write_plan(dict(title='V9 FINAL', steps=[]))                # (the coordinator fills it: log.py plan)
    try: W.part_map()                                                             # for hook.py: which parts each CAD file defines
    except Exception as e: print('part map not built: %s' % e)
    try: end_own_jobs()          # (12 Dec, D13) a job in this PID's name is from before RESTART
    except Exception as e: print('jobs of the last start: %s' % e, flush=True)
    srv = ThreadingHTTPServer(('127.0.0.1', a.port), Handler); srv.daemon_threads = True; srv.lan = False
    threading.Thread(target=WATCH.run, name='pictures', daemon=True).start(); threading.Thread(target=owners_loop, name='owners', daemon=True).start(); threading.Thread(target=compute.recover, name='compute-recover', daemon=True).start()
    page_stamp()          # (13 Dec) the page's own code (dashboard_document, review_page: its SHELL_FILES) loaded now, with the page sources kept at the start
    CODE.check(); threading.Thread(target=CODE.loop, name='code-watch', daemon=True).start()          # (12 Dec, D13) the code it started with
    if not a.no_lan: LANW.port = a.port; threading.Thread(target=LANW.run, name='wifi', daemon=True).start()
    url = 'http://127.0.0.1:%d/' % a.port; print('work dashboard: %s  (Ctrl-C stops it)' % url, flush=True)
    W.add_event('dashboard', 'start', 'dashboard', 'serve.py started')
    if not a.no_browser: threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    close_on(srv)          # (15 Dec) a signal, or in app mode the app gone: the close below
    try: srv.serve_forever()
    except KeyboardInterrupt: CLOSE.update(sig=signal.SIGINT, why='SIGINT')
    close_builder()
    for s in (sys.stdout, sys.stderr):
        try: s.flush()
        except Exception: pass
    if CLOSE.get('sig'):          # (it ends by the signal it got, as before: launchd and systemd read its end so)
        signal.signal(CLOSE['sig'], signal.SIG_DFL); os.kill(os.getpid(), CLOSE['sig']); time.sleep(5)
    os._exit(0)


if __name__ == '__main__':
    main()
