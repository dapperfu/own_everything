/* work8.js — the work dashboard inside the review page. Live only when the page is served by v10/work/serve.py (it reads /api/state, then follows
   /api/stream); opened as a file it says so in one line. The right panel (review8.js owns it and the PART tab): the chat on top, CONSOLE (5 Dec: the page's own
   Claude session, console.py through serve.py: its replies and tool steps stream in live, ALLOW / DENY cards for what it may not do alone, ■ interrupts, + a new session)
   or VS CODE (the VS Code session's transcript, mirrored); then ACTIVITY (what runs now, then the history with the engineering pictures inline, newest first: NOW, LIVE
   and TIMELINE merged) and ISSUES (an agent's issue waits for APPROVE or CLOSE). Every POST carries the token serve.py writes into the page (<meta name="board-token">). The heartbeat: a part pulses in 3D while an agent works on it: an edit of the add(...) call that makes it (hook.py) or a note
   with it in the last 10 minutes, or an agent's focus (log.py focus, 30 minutes); hovering it says who and what. LIVE: the pictures the agents make, as they
   appear (serve.py watches their folders), newest first, with the agent and the parts when a step names them; click one to enlarge. Markup: a pen on the view (2D, kept as fractions of the view) or on the model
   (3D: each point ray-cast onto a part and kept in its body's frame, so it follows orbiting and folding). An issue keeps the view, its parts, the
   markup and a snapshot (v10/work/data/issues, BCF-like); a mark on the view keeps the parts under its start, end and middle.
   NOW: each agent session's exact state from Claude Code's own hook events (NEEDS YOU, FAILING after 3 / 6 / 8 failures in a row, WORKING, DONE, QUIET), the parts
   whose geometry changed since the owner's review checkpoint (listed, and tinted in 3D), the checks on exactly this design. The tab's title counts what needs the owner.
   The part the owner selects goes to data/selection.json, for an agent when the owner says 'this part' (log.py sel).
   (10 Dec) TASKS, never agents: one circle per TASK (serve.py: common.task_view: what is being done to these parts) on its parts in its ONE tab, its ring filled to its
   progress (grey: paused); a tab's icon beats while its tasks run and lists them on hover; a task with no parts is a compact item in its tab; builder work is on no tab.
   Click: its card (what, now, tab, since when, its newest picture, its cases) and its parts in X-ray through the one selection; PAUSE / RESUME (control.py, the agents
   serving it) and MESSAGE (the task as a chip on the main chat's message, its context sent with it). ACTIVITY: NEEDS YOU, RUNNING, DONE and a History row.
   NOW: the coordinator's plan (data/plan.json), each worker by its job title (data/jobs.json) and one plain sentence. LIVE: engineering pictures (render, plot, stress,
   drawing; QA screenshots on request), each linked to its parts (a sidecar <picture>.json, else its name); a click X-rays them in 3D beside the picture. */
(function () {
  'use strict';
  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  const project=window.BOARD.project;
  const pid=project?.id || 'folding-board',base='/p/'+encodeURIComponent(pid)+'/';
  const workBase=project?base+'work/':'/api/';
  function scopedHeaders(){return project?{'X-Project-Token':TOKEN}:{'X-Board-Token':TOKEN};}
  let appearanceTag='',appearanceRequest,appearancePending=false;
  let generator=project?.generator || 'claude', projectToken='', generatorSaving=false, generatorRequest;
  let chatPollEpoch=0, projectRows=[], projectRowsRendered=null, projectMessage, projectNonce;
  const providerName=provider=>provider==='codex'?'Codex':'Claude';
  function projectConsole(){return !!project || CHAT.mode==='codex';}
  let handshake;
  function acceptProjectToken(value){
    if(typeof value!=='string' || !value)throw Error('The project connection could not be verified.');
    projectToken=value;
    if(project){
      TOKEN=value;
      const meta=document.querySelector('meta[name=project-token]');if(meta)meta.content=value;
    }
  }
  async function connectGenerator(){
    if(!handshake)handshake=fetch(base+'generator',{cache:'no-store',credentials:'same-origin'}).then(async response=>{
      const data=await response.json();if(!response.ok)throw Error(data.error);
      acceptProjectToken(data.token);return data;
    }).finally(()=>{handshake=null;});
    return handshake;
  }
  async function projectWrite(url,options){
    if(!projectToken)await connectGenerator();
    const send=()=>fetch(url,{...options,headers:{...options.headers,'X-Project-Token':projectToken},credentials:'same-origin'});
    const response=await send();
    if(response.status!==403)return response;
    const error=await response.clone().json().catch(()=>null);
    if(error?.code!=='stale_project_token')return response;
    await connectGenerator();
    return send();
  }
  var HASH = {};
  (location.hash || '').replace(/^#/, '').split('&').forEach(function (kv) { var i = kv.indexOf('='); if (kv) HASH[decodeURIComponent(i < 0 ? kv : kv.slice(0, i))] = i < 0 ? '1' : decodeURIComponent(kv.slice(i + 1)); });
  var V = null, R = window.BOARD.review, LIVE = false, EVENTS = [], SEEN = {}, ISSUES = {}, JOBS = {}, FILTER = 'active', OPEN = null, NEWF = null, TAB = 'activity', T0 = 0, CONN = 'wait';
  var TOKEN = (document.querySelector(project?'meta[name=project-token]':'meta[name=board-token]') || {}).content || '', FEEDH = '', CONS = {};          // (CONS: the console's session ids, a main session of its own)
  var DESIGN = '', CHECKED = null, REVIEWED = null, CHG = null, CHGT = {}, SHOWCHG = false, NEWPAGE = false, PTR = null, PULSED = '', PULSEBY = {}, TITLE = document.title, CHGON = false;
  var IMAGES = [], IMGSEEN = {}, WATCHED = [], LIVEL = [], LIVEI = [], NEWIMG = 0, LBI = -1, NAMES = null;
  var CTRL = { pauses: [] }, INBOX = [], PLAN = { title: 'V9 FINAL', steps: [] }, TITLES = {}, MAINS = {}, MAINSID = '', MAINT = 0, ACT = {}, PICMETA = {}, SHOWQA = false, PIC = null;
  var HALF_L = { front: 'Front half', rear: 'Rear half', plain: 'Rear half, plain plates' }, HALF_W = { front: 'front half', rear: 'rear half', plain: 'rear half with the plain plates' };
  var PH = window.matchMedia('(max-width:699px)'), PM = 'chat', PHX = false, PNEW = 0, PB = { need: 0, iss: 0 }, SRX = false;          // (6 Dec, the phone: PM its screen; PNEW pictures since ACTIVITY was seen)
  var FILTERS = { active: ['open', 'reopened', 'in progress'], ready: ['ready for review'], closed: ['closed'], all: null };
  var COL = { red: '#e0322b', orange: '#f08a1c', blue: '#2f6fe0' };
  function ink() { return V.theme() === 'dark' ? '#f2f3f4' : '#121314'; }
  function colOf(c) { return c === 'ink' ? ink() : COL[c] || '#e0322b'; }
  function now() { return Date.now() / 1000; }
  function hhmm(t, sec) { var d = new Date(t * 1000), p = function (n) { return (n < 10 ? '0' : '') + n; }, s = p(d.getHours()) + ':' + p(d.getMinutes()) + (sec ? ':' + p(d.getSeconds()) : ''); return (now() - t > 20 * 3600 ? 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ')[d.getMonth()] + ' ' + d.getDate() + ' ' : '') + s; }          // (12 Dec: an older time names its day, 'Dec 6 14:05', never '6/12')
  function ago(t) { var s = Math.max(0, now() - t); return s < 60 ? 'now' : s < 3600 ? Math.floor(s / 60) + ' min ago' : hhmm(t); }
  function iso2t(s) { var t = Date.parse(s); return isNaN(t) ? 0 : t / 1000; }
  function chips(ids, max) {
    ids = (ids || []).filter(function (i) { return V.has(i); }); if (!ids.length) return '';
    max = max || 6; return '<div class="chips">' + ids.slice(0, max).map(function (i) { return '<button type="button" data-part="' + esc(i) + '">' + esc(V.label(i)) + '</button>'; }).join('') + (ids.length > max ? '<span class="muted small">+' + (ids.length - max) + '</span>' : '') + '</div>';
  }
  var ADJ = 'amber azure brisk calm clever coral crisp dusky eager frosty gentle golden hazel ivory jolly keen lively lunar mellow misty noble olive quiet rapid rosy rustic silver snowy solar swift tidy vivid'.split(' ');
  var NOUN = 'badger beacon birch comet crane delta falcon fern finch fjord gecko harbor heron ibis jade kite lark lynx maple marlin otter pebble pine quartz raven robin sparrow spruce tern tulip wren yak'.split(' ');
  function nick(sid) { var h = 0; for (var i = 0; i < sid.length; i++) h = (h * 31 + sid.charCodeAt(i)) >>> 0; return ADJ[h % 32] + ' ' + NOUN[(h >>> 5) % 32]; }          // a session you can tell apart (not 4 hex digits)
  function stt(s) { return '<span class="stt ' + String(s).replace(/ /g, '-') + '">' + esc(s) + '</span>'; }

  // (10 Dec, round 2) start the moment the viewer is ready (its event, in the same task), never up to 100 ms later: a tap in that gap was lost.
  // The phone's tab bar works before that: it shows while the 3D loads, so it takes a tap at once (phEarly) and the rest follows at start.
  // (12 Dec, demo audit MF02) a viewer that is already ready (a slow link: this script arrives after it) starts this as a microtask: still in this task, so no
  // tap comes first, but only once the whole script has run. Called here directly, start() ran before the assignments below (MK, TASKS, CHAT, CON): no
  // Activity icons, an empty chat, and Send reloaded the page.
  phEarly();
  (function wait() { V = window.BoardViewer; if (V && V.ready) { queueMicrotask(start); return; } document.addEventListener('board-viewer-ready', function () { V = window.BoardViewer; start(); }, { once: true }); })();

  function start() {
    // (BoardWork.needs: approvals.js, on each change of the queue and the questions; 12 Dec, MF12: Activity redraws too, so its Issues row counts with the questions)
    window.BoardWork = { needs: function () { title(); if (LIVE && TAB === 'activity') render(); }, title: title, stressLive: stressLive, needMore: function () { return needMore().length; }, openTask: openTask, tasks: function () { return TASKS; }, forceTrace:forceTrace, draftAnalysis:draftAnalysis, attachFeature:attachFeature, attachParts:attachParts, tab: function (t) { TAB = t; if (t === 'activity') NEWIMG = 0; tabDot(); render(); phTab(t); }, picked: picked, live: function () { return LIVE; }, marks: function () { return MK.s2.length + MK.s3.length; }, feedback: feedback, refresh: function () { render(); mkSync(); } };
    window.BoardWork.draft = draftChat;
    composeFit();          // (11 Dec: the message box grows with the text up to twice its height, then scrolls)          // (11 Dec: Manufacturing's 'Ask the chat' for a supplier, on the board and on a project)
    window.BoardWork.request = attachRequest;          // (11 Dec 22:10: Manufacturing's Add supplier: a chip and the start of the request)
    restoreFeatureLink();
    var mb = $('mkb'), mkOff = false; try { mkOff = localStorage.getItem('folding-board-markers') === 'off'; } catch (e) { /* no storage: shown */ }          // (5 Dec: the work markers and their cards, shown or hidden; remembered)
    var mkShow = function (off) { mkOff = off; $('view').classList.toggle('nomk', off); if (MKS) pulse(); if (mb) mb.setAttribute('aria-pressed', String(!off)); try { localStorage.setItem('folding-board-markers', off ? 'off' : 'on'); } catch (e) { /* this visit only */ } };
    if (mb) { mkShow(mkOff); mb.addEventListener('click', function () { mkShow(!mkOff); }); }
    var sb = $('setb'); if (sb) sb.addEventListener('click', function () { setOpen(); }); micInit();
    TAB = V.side.current(); markupInit(); mkInit(); V.tipInfo(tipInfo); chatInit(); phInit(); snapInit();
    document.addEventListener('keydown', function (e) {               // Esc: the picture beside the 3D, then a marker's card (before the viewer's own Esc)
      if (e.key !== 'Escape' || $('lb') || /INPUT|TEXTAREA/.test((e.target || {}).tagName || '')) return;
      if ($('wpic')) { closePic(); e.stopPropagation(); } else if (CARD) { closeCard(CARD); e.stopPropagation(); }
    }, true);
    document.addEventListener('keydown', function (e) {                // the enlarged picture: the next (older) or the previous one
      var lb = $('lb'); if (!lb || !lb.getAttribute('data-live') || (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft')) return;
      var j = LBI + (e.key === 'ArrowRight' ? 1 : -1); if (LIVEL[j]) lightbox(j); e.preventDefault();
    });
    document.querySelector('.side').addEventListener('click', onClick);
    var cv = V.canvas, xy = function (e) { var r = cv.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; };
    cv.addEventListener('pointerdown', function (e) { PTR = xy(e); PTR.t = Date.now(); });
    cv.parentNode.addEventListener('pointerup', function (e) {         // a click on the model: the exact point, before a panel that opens moves the view
      if (!LIVE || e.target !== cv || !PTR) return; var q = xy(e); if (Math.hypot(q.x - PTR.x, q.y - PTR.y) > 5) return;
      PTR.h = V.raycast(q.x, q.y); PTR.t = Date.now();
    }, true);
    if (/^https?:$/.test(location.protocol)) {
      connect();
      SRV.watch(); setInterval(SRV.watch, 20000); document.addEventListener('visibilitychange', SRV.watch);          // (12 Dec) the server's own code
      document.addEventListener('visibilitychange',refreshAppearance);
      if(project){refreshAppearance();setInterval(refreshAppearance,30000);}
      if(project)setInterval(()=>{if(!document.hidden)connect();},5000);
      function updateMeasurements(){
        if(document.hidden)return;
        fetch(base+'pending').then(function(r){if(!r.ok)throw Error('offline');return r.json();}).then(function(r){
          var next=r.questions || [];if(JSON.stringify(next)===JSON.stringify(MEASUREMENTS))return;
          MEASUREMENTS=next;title();render();
          document.dispatchEvent(new CustomEvent('native-measurements-updated',{detail:{project:pid}}));
        }).catch(function(){});
      }
      document.addEventListener('measurement-saved',updateMeasurements);updateMeasurements(); setInterval(updateMeasurements, 10000);
    } else {
      document.querySelectorAll('header a[href^="/"]').forEach(function (a) {
        a.href = 'http://127.0.0.1:8765' + a.getAttribute('href');
      });
      render();
    }
    setInterval(function () { if (LIVE) { title(); mkSync(); if (TAB === 'activity') render(); } }, 15000);
  }

  // ---------------- live: the state, then the stream ----------------
  let completedStudies;
  function updateRegistry(jobs){
    REGJ=jobs || [];
    if(project){
      const completed=REGJ.filter(j=>(j.kind==='stress' || j.geometryCheck?.kind==='calculation' || ['load-case','field-of-view','support-stability'].includes(j.geometryCheck?.kind)) && j.state==='done' && Number.isInteger(j.revision));
      if(completedStudies){
        const saved=new Set(completed.filter(j=>!completedStudies.has(j.id)).map(j=>j.revision));
        saved.forEach(revision=>document.dispatchEvent(new CustomEvent('native-study-saved',{detail:{revision}})));
      }
      completedStudies=new Set(completed.map(j=>j.id));
    }
    if(travelTrace())V?.redraw();
    const surface=REGJ.find(item=>canShowTrace(item) && item.geometryCheck.kind==='surface-clearance');
    if(surface && surface.id!==lastSurfaceCheck){
      lastSurfaceCheck=surface.id;
      document.dispatchEvent(new CustomEvent('surface-check-saved',{detail:{revision:surface.revision}}));
    }
    const job=REGJ.find(item=>canShowTrace(item) && now()-item.updated<15);
    if(!job || job.id===latestTrace)return;
    latestTrace=job.id;traceJob=job.id;V.redraw();
  }
  function refreshAppearance(){
    if(document.hidden)return;
    if(appearanceRequest){appearancePending=true;return appearanceRequest;}
    const query=new URLSearchParams(project?{rev:project.revision}:{design:R.design,signature:window.BOARD.assembly?.cadSignature || ''});
    appearanceRequest=fetch(base+'appearance?'+query,{cache:'no-store',headers:appearanceTag?{'If-None-Match':appearanceTag}:{}})
      .then(async r=>{
        if(r.status!==200)return;
        V.applyAppearance(await r.json());
        appearanceTag=r.headers.get('ETag') || '';
      }).catch(()=>{}).finally(()=>{
        appearanceRequest=null;
        if(appearancePending){appearancePending=false;refreshAppearance();}
      });
    return appearanceRequest;
  }
  function connect() {
    fetch(workBase+'state').then(function (r) { return r.ok ? r.json() : Promise.reject(r.status); }).then(function (s) {
      const opening=!LIVE; LIVE = true; CONN = 'on'; T0 = s.now || now(); ingest(s.events || []); JOBS = s.jobs || {}; updateRegistry(s.registry); TASKS = tabbed(s.tasks);
      (s.issues || []).forEach(function (q) { ISSUES[q.id] = q; });
      ingestImg(s.images || []); WATCHED = s.watch || []; steerIn(s);
      if (s.approvals) document.dispatchEvent(new CustomEvent('board-approvals', { detail: s.approvals }));          // (9 Dec: the approvals queue, approvals.js)
      DESIGN = s.design || ''; CHECKED = s.checked || null; REVIEWED = s.reviewed || null;
      if (REVIEWED) changes(); else if(opening && (!project || (project.revision===project.head && V.parts.length))) reviewed(true);                     // (no checkpoint yet: this build is the first one)
      V.side.live(true);
      if (opening && V.side.current() !== 'part') V.side.tab('activity'); else render();
      if (opening) chatPoll();
      conConnect();
      if (HASH.issue && ISSUES[HASH.issue]) openIssue(HASH.issue);
      dot(); title(); mkSync(); if (V.side.current() === 'part') render();
      if (V.wsDots) V.wsDots(activity()); cardsRender();                      // (round 2: each read of the state, also a project's every 5 s: its tabs beat while their tasks run, its cards follow)
      if (project || HASH.nosse) return;                                         // (tests: a screenshot cannot wait for a stream that never ends)
      var es = new EventSource('/api/stream');
      es.addEventListener('ev', function (e) { ingest([JSON.parse(e.data)]); soon(); });
      es.addEventListener('img', function (e) { if (ingestImg([JSON.parse(e.data)])) { if (TAB !== 'activity') { NEWIMG++; tabDot(); } if (PM !== 'activity' || !PH.matches) PNEW++; } soon(); });
      es.addEventListener('issue', function (e) { var q = JSON.parse(e.data); ISSUES[q.id] = q; soon(); });
      es.addEventListener('jobs', function (e) { JOBS = JSON.parse(e.data) || {}; soon(); });
      es.addEventListener('reg', function (e) { updateRegistry(JSON.parse(e.data)); soon(); });          // (6 Dec: the job registry)
      es.addEventListener('tasks', function (e) { TASKS = tabbed(JSON.parse(e.data)); soon(); });          // (10 Dec: the tasks, what the owner sees)
      es.addEventListener('design', function (e) { var d = JSON.parse(e.data); DESIGN = d.design || ''; CHECKED = d.checked || null; soon(); });
      es.addEventListener('page', function () { NEWPAGE = true; refreshAppearance(); soon(); });
      es.addEventListener('steer', function (e) { steerIn(JSON.parse(e.data)); soon(); });
      es.addEventListener('approvals', function (e) { document.dispatchEvent(new CustomEvent('board-approvals', { detail: JSON.parse(e.data) })); soon(); });
      es.addEventListener('hello', function () { CONN = 'on'; refreshAppearance(); dot(); title(); });
      es.onerror = function () { CONN = 'off'; dot(); title(); mkSync(); };
    }).catch(function (er) { LIVE = false; render(); if (er && er.stack && !/fetch|NetworkError|Load failed/i.test(String(er))) setTimeout(function () { throw er; }); });          // (10 Dec: a bug in this page is said, not taken for 'not live')
  }
  function dot() { $('livedot').className = 'livedot ' + (LIVE ? CONN : ''); $('livedot').title = LIVE ? (CONN === 'on' ? 'Live' : 'Reconnecting') : 'Not live'; }
  var soonT = 0;
  function soon() { if (!soonT) soonT = setTimeout(function () { soonT = 0; title(); render(); mkSync(); cardsRender(); if (V.wsDots) V.wsDots(activity()); chatRender(); }, 250); }
  // ---------------- (10 Dec) TASKS: what is being done to one thing (serve.py: common.task_view). One circle per task on its parts in its tab, one row in
  // RUNNING, one card (PAUSE, MESSAGE). Agents never show: a task names the agents serving it only for PAUSE and for a MESSAGE's hidden context ----------------
  var TASKS = [];
  function taskOpen(t) { return !!t && t.state !== 'done' && t.state !== 'failed'; }
  function taskBy(id) { for (var i = 0; i < TASKS.length; i++) if (TASKS[i].id === id) return TASKS[i]; return null; }
  function taskLive() { return TASKS.filter(function (t) { return taskOpen(t) && (!project || t.revision == null || t.revision === project.revision); }); }
  // (20 Dec) what RUNNING counts: an open task neither paused, idle (no sign of life for 2 h: common.TASK_IDLE) nor waiting on the owner (blocked: NEEDS YOU)
  function taskRuns(t) { return !t.paused && !t.idle && t.state !== 'blocked'; }
  function tabTasks(ws) { return taskLive().filter(function (t) { return !t.builder && t.ws === ws; }); }
  var TABN = { design: 'Design', analysis: 'Analysis', manufacturing: 'Manufacturing', assembly: 'Assembly' };
  // (12 Dec: the BOM is in Manufacturing) a task opened on the BOM tab (ws=bom: log.py, an agent's TAGS) shows in Manufacturing: its circle, its tab, its heartbeat
  function tabbed(list) { return (list || []).map(function (t) { return t && t.ws === 'bom' ? Object.assign({}, t, { ws: 'manufacturing', bomTab: true }) : t; }); }          // (bomTab: it opens on All components)
  // ---------------- CHAT (right panel, top), two sessions: CONSOLE, the page's own (console.py: its stream /api/console/stream, newest at the bottom; what the owner types goes
  // to it at once; asks for what it may not do alone come as ALLOW / DENY cards), and VS CODE, the VS Code session mirrored (serve.py /api/chat reads its transcript:
  // The owner's messages and its replies, never its tool calls, every 4 s; what the owner types goes through the inbox: hook.py hands it over at its next step, QUEUED then DELIVERED) ----------------
  var CHAT = { msgs: [], session: '', sig: '', scrolled: false, mode: 'console', end: true };          // (end: the chat shows its newest line, MF13)
  var CON = { items: [], by: {}, conv: 0, seq: 0, st: '', ph: '', up: false, es: null, last: null, stale: false, model: '', sess: '', at: true, raf: 0, arm: 0 };
  function micInit() {                                                // (5 Dec) dictation into the chat: Chrome's speech recognition, continuous, the words as they come; click again to stop
    // (6 Dec) the browser keeps its microphone off on plain HTTP over the Wi-Fi (not a secure context): there the mic opens the keyboard, whose own mic key dictates
    var SR = window.SpeechRecognition || window.webkitSpeechRecognition, mic = $('chmic'), rec = null; SRX = !!(SR && window.isSecureContext); if (!mic) return; mic.hidden=false;mic.disabled=!(SRX || PH.matches);if(mic.disabled)mic.title='Voice dictation is unavailable in this browser';
    mic.addEventListener('click', function () {
      if (!SRX) {                                                     // (the hint where the eye is: the message box, until it is left)
        var tx = $('cht'); tx.placeholder = 'Dictate: the mic key on your keyboard'; tx.focus();
        tx.addEventListener('blur', function () { tx.placeholder = CHAT.mode === 'vscode' ? 'Message the VS Code session' : 'Message '+providerName(generator); }, { once: true }); return;
      }
      if (rec) { rec.stop(); return; }
      var ta = $('cht'), base = ta.value ? ta.value.replace(/\s*$/, ' ') : '';
      rec = new SR(); rec.continuous = true; rec.interimResults = true; rec.lang = navigator.language || 'en-US';
      rec.onresult = function (ev) { var s = ''; for (var i = 0; i < ev.results.length; i++) s += ev.results[i][0].transcript; ta.value = base + s; stopSync(); };
      rec.onerror = function (ev) { $('chs').textContent = 'DICTATION: ' + String(ev.error || 'error').toUpperCase(); };
      rec.onend = function () { rec = null; mic.classList.remove('rec'); mic.setAttribute('aria-pressed', 'false'); };
      try { rec.start(); mic.classList.add('rec'); mic.setAttribute('aria-pressed', 'true'); } catch (e) { rec = null; }
    });
  }
  // ---------------- SETTINGS (11 Dec evening: all settings in tabs of the Settings pop-up): the platform's pop-up
  // (settings.js: the dialog standard, its title row with the light/dark switch and the X, one row of tabs, one tab at a time, the tab last used
  // remembered). This page adds AGENTS (the console's model, a project's generator; approvals.js and questions.js add their rows; today's tokens; the
  // board's build), DISPLAY (markers, force units) and DEVICES; compute.js adds COMPUTE, review8.js DELIVERY; WORKSHOP is settings.js's own. One
  // short row per setting, a label and its control. What is longer (pairing a phone, the token tables, what the build has open) opens in a pop-up over it
  var SET = window.BoardSettings, SETS = null, USE = null, DEV = null, PAIRL = null, DEVT = 0, PAIRD = null;
  function setOpen() { if (SET) SET.open('', { origin: $('psetb') || $('setb') }); }
  function setRender() { if (SET) SET.redraw(); }                    // (its tabs drawn again when their data came; nothing while it is closed)
  function setRow(label, control, forId) { return '<div class="sg"><label' + (forId ? ' for="' + forId + '"' : '') + '>' + label + '</label>' + control + '</div>'; }
  function modelName(m) {                                             // (12 Dec, coherence walk 6) 'claude-opus-5-5' reads 'Claude Opus 5.5'; any other id as it is
    var p = /^claude-([a-z]+)-(\d+)-(\d+)$/.exec(String(m)); return p ? 'Claude ' + p[1][0].toUpperCase() + p[1].slice(1) + ' ' + p[2] + '.' + p[3] : String(m);
  }
  function agentsHTML() {
    var md = (SETS && SETS.model) || 'claude-opus-5-5', ms = (SETS && SETS.models) || ['claude-opus-5-5', 'claude-sonnet-5-5', 'claude-haiku-5-5'];
    return setRow('Model', '<select id="set-model"' + (LIVE ? '' : ' disabled') + ' title="The console’s model, from its next message">' + ms.map(function (m) { return '<option value="' + esc(m) + '"' + (m === md ? ' selected' : '') + '>' + esc(modelName(m)) + '</option>'; }).join('') + '</select>', 'set-model') +
      (project ? setRow('Generator', '<select id="set-gen" title="This project’s CAD agent">' + [['claude', 'Claude'], ['codex', 'Codex']].map(function (g) { return '<option value="' + g[0] + '"' + (g[0] === generator ? ' selected' : '') + '>' + g[1] + '</option>'; }).join('') + '</select>', 'set-gen') : '') +
      '<div class="sg" id="set-approvals"></div>' +
      (USE ? useHTML(USE) : setRow('Tokens', '<span class="muted">' + (LIVE ? 'reading…' : 'start v10/work/serve.py') + '</span>')) +
      (!project && R.status && R.status.text ? setRow('Build', '<span class="' + (R.status.ok ? 'g' : 'r') + '" title="' + esc(R.status.text) + '">' + esc(R.status.text) + '</span>' + ((R.status.open || []).length ? '<button class="btn" type="button" data-st="open">' + R.status.open.length + ' OPEN</button>' : '')) : '');
  }
  function displayHTML() {
    var mk = !$('view').classList.contains('nomk'), u = V && V.unit ? V.unit() : 'kN';
    return setRow('Markers', '<button type="button" class="btn set-sw" data-st="mk" role="switch" aria-checked="' + mk + '" aria-pressed="' + mk + '"><i class="apv-sw"></i>' + (mk ? 'SHOWN' : 'HIDDEN') + '</button>') +
      (project ? '' : setRow('Force units', '<span class="seg" role="group" aria-label="Force units">' + ['kN', 'kg', 'rider'].map(function (k) { return '<button type="button" data-unit="' + k + '" aria-pressed="' + (u === k) + '">' + (k === 'rider' ? '× RIDER' : k) + '</button>'; }).join('') + '</span>'));
  }
  if (SET) {
    SET.theme = {                                                     // (the title row's switch: the viewer's theme once it is there, the page's before)
      get: function () { var B = window.BoardViewer; return B && B.theme ? B.theme() : document.documentElement.getAttribute('data-theme') === 'dark' ? 'dark' : 'light'; },
      set: function (t) { var B = window.BoardViewer; if (B && B.setTheme) { B.setTheme(t); return; } document.documentElement.setAttribute('data-theme', t); try { localStorage.setItem('folding-board-theme', t); } catch (e) { /* this visit only */ } }
    };
    SET.tab('agents', { label: 'Agents', order: 10, html: agentsHTML });
    SET.tab('display', { label: 'Display', order: 20, html: displayHTML });
    SET.tab('devices', { label: 'Devices', order: 60, html: function () { return '<div id="set-dev"></div>'; } });
    document.addEventListener('board-settings', function () { devRender(); });
    document.addEventListener('board-settings-open', function (e) {
      var on = e.detail.open, d = e.detail.dialog;
      ['setb', 'psetb'].forEach(function (i) { if ($(i)) $(i).setAttribute('aria-pressed', String(on)); });
      if (!on) { clearInterval(DEVT); DEVT = 0; return; }
      d.addEventListener('click', setClick); d.addEventListener('change', setChange);
      if (!LIVE) return;
      fetch(workBase+'settings').then(function (r) { return r.json(); }).then(function (j) { SETS = j; setRender(); }).catch(function () { /* not live */ });
      fetch('/api/usage').then(function (r) { return r.json(); }).then(function (j) { USE = j; setRender(); }).catch(function () { /* not live */ });
      if(project)return;
      devLoad(); DEVT = setInterval(devLoad, 4000);
    });
  }
  // ---- DEVICES (6 Dec): the devices paired to open the dashboard over the Wi-Fi (serve.py /api/devices), REVOKE (a second tap within 3 s); PAIR A PHONE (on this
  // computer) opens the pairing link and its QR code in a pop-up (a new one when the last was used or is about to expire); the list every 4 s while Settings is open
  function devLoad() {
    fetch('/api/devices', { cache: 'no-store' }).then(function (r) { return r.ok ? r.json() : Promise.reject(new Error('HTTP ' + r.status)); }).then(function (j) {
      var was = DEV; DEV = j; devRender();
      if (PAIRD && PAIRD.open && (!PAIRL || !PAIRL.links || PAIRL.exp * 1000 < Date.now() + 60000 || (was && j.devices.length > was.devices.length))) devPair();
    }).catch(function () { /* not live */ });
  }
  function devPair() { post('/api/devices/pair', {}).then(function (j) { PAIRL = j; pairRender(); }).catch(function (er) { PAIRL = { err: er.message }; pairRender(); }); }
  function devRender() { var el = $('set-dev'); if (!el) return; var h = devHTML(); if (el.getAttribute('data-h') !== h) { el.innerHTML = h; el.setAttribute('data-h', h); } }
  function devHTML() {
    if(project)return '<div class="sg"><label>Devices</label><a href="'+base+'brief">Project devices and pairing</a></div>';
    if (!LIVE) return '<div class="sg"><label>Devices</label><span class="muted">start v10/work/serve.py</span></div>';
    if (!DEV) return '<div class="sg"><label>Devices</label><span class="muted">reading…</span></div>';
    var L = DEV.devices || [];
    var h = '<div class="sg"><label>Paired</label><span>' + (L.length ? L.length + (L.length === 1 ? ' device' : ' devices') : 'none') + '</span>' +
      (DEV.mac ? '<button class="btn" type="button" data-st="pair">PAIR A PHONE</button>' : '') + '</div>';
    // (15 Dec) a phone paired three times read "Android · Chrome" three times, nothing to tell which to revoke: a name that repeats
    // says when it was paired (and a number, if even that repeats)
    var names = {}, used = {};
    L.forEach(function (d) { names[d.name] = (names[d.name] || 0) + 1; });
    return h + L.map(function (d) {
      var label = names[d.name] > 1 ? d.name + ' · paired ' + hhmm(d.t || 0) : d.name;          // (hhmm names the day of an older one)
      used[label] = (used[label] || 0) + 1; if (used[label] > 1) label += ' (' + used[label] + ')';
      return '<div class="sg"><label title="' + esc(label) + '">' + esc(label) + '</label><span class="muted" title="paired ' + esc(hhmm(d.t)) + ' · ' + esc(d.ip || '') + '">' + (d.id === DEV.me ? 'this one · ' : '') + 'seen ' + esc(ago(d.seen || d.t)) + '</span>' +
        '<button class="btn" type="button" data-st="revoke" data-id="' + esc(d.id) + '">REVOKE</button></div>';
    }).join('');
  }
  function pairOpen(origin) {                                         // the pairing link: a QR code and its two addresses, in a pop-up over Settings
    var s = BoardDialogs.sheet('Pair a phone', { origin: origin, cls: 'set-pair', dirty: false }); PAIRD = s.dialog;
    s.body.addEventListener('click', function (e) { if (e.target.closest('[data-st=newlink]')) devPair(); });
    s.dialog.addEventListener('close', function () { if (PAIRD === s.dialog) PAIRD = null; });
    pairRender(); devPair();
  }
  function pairRender() {
    if (!PAIRD || !PAIRD.open) return; var b = PAIRD.querySelector('.bd-body'), lan = (DEV && DEV.lan) || {}, h = '';
    if (PAIRL && PAIRL.links) h = '<div class="qr">' + qrSVG(PAIRL.links[0]) + '</div><p>Scan it with the phone’s camera on the same Wi-Fi, or open:</p><code class="lnk">' + esc(PAIRL.links[0]) + '</code><code class="lnk">' + esc(PAIRL.links[1]) + '</code>' +
      (PAIRL.short ? '<p>Or type this code in the installed app: <b class="pair-short">' + esc(PAIRL.short) + '</b></p>' : '') +          // (13 Dec: an installed phone app keeps its own cookies, so it pairs with the code)
      '<div class="bd-acts"><small class="muted">One use, until ' + hhmm(PAIRL.exp) + '</small><button class="btn" type="button" data-st="newlink">NEW LINK</button></div>';
    else h = PAIRL && PAIRL.err ? '<p class="r">' + esc(PAIRL.err) + '</p>' : '<p class="muted">making a link…</p>';
    if (!lan.on) h += '<p class="w">Not on the Wi-Fi now: the link works once this computer has a Wi-Fi address.</p>';
    b.innerHTML = h + '<p class="muted small">Plain HTTP, like a printer’s page: pair on your home Wi-Fi and revoke what you no longer use.</p>';
  }
  function cn(n) { n = +n || 0; return n >= 1e9 ? (n / 1e9).toFixed(1) + 'B' : n >= 1e6 ? (n / 1e6).toFixed(1) + 'M' : n >= 1e3 ? Math.round(n / 1e3) + 'k' : String(n); }
  function useHTML(U) {                                               // today's tokens in one row; the last 7 days and today's jobs in a pop-up
    var t = U.days && U.days[U.days.length - 1] || [0, 0, 0, 0, 0];
    return '<div class="sg"><label>Tokens today</label><span>' + cn(t[1]) + ' in · ' + cn(t[2]) + ' out</span><button class="btn" type="button" data-st="tokens">7 DAYS</button></div>';
  }
  function tokensOpen(origin) {
    var U = USE || {}, s = BoardDialogs.sheet('Tokens', { origin: origin, cls: 'set-tokens', dirty: false });
    var row = function (c) { return '<tr>' + c.map(function (x) { return '<td>' + x + '</td>'; }).join('') + '</tr>'; }, hd = '<tr><th></th><th>IN</th><th>OUT</th><th>CACHE R</th><th>CACHE W</th></tr>';
    var h = '<h4>7 days</h4><table class="grid ut">' + hd + (U.days || []).map(function (d) { return row([d[0].slice(5), cn(d[1]), cn(d[2]), cn(d[3]), cn(d[4])]); }).join('') + '</table>';
    if ((U.jobs || []).length) h += '<h4>Today by job</h4><table class="grid ut">' + hd + U.jobs.map(function (j) { return row([esc(String(j[0]).slice(0, 26)), cn(j[1]), cn(j[2]), cn(j[3]), cn(j[4])]); }).join('') + '</table>';
    s.body.innerHTML = h + (U.note ? '<p class="muted small">' + esc(U.note) + '</p>' : '');
  }
  function buildOpen(origin) {
    var s = BoardDialogs.sheet('What the build has open', { origin: origin, cls: 'set-build', dirty: false });
    s.body.innerHTML = '<p class="' + (R.status.ok ? 'g' : 'r') + '">' + esc(R.status.text) + '</p><ul>' + (R.status.open || []).map(function (x) { return '<li>' + esc(x) + '</li>'; }).join('') + '</ul>';
  }
  function setChange(e) {
    if (e.target.id === 'set-gen') { var cp = $('chat-provider'); if (cp) { cp.value = e.target.value; cp.dispatchEvent(new Event('change', { bubbles: true })); } return; }
    if (e.target.id === 'set-model') post('/api/settings', { model: e.target.value }).then(function (j) { SETS = j; setRender(); }).catch(function () { setRender(); });
  }
  function setClick(e) {
    var b = e.target.closest('[data-st],[data-unit]'); if (!b || !b.closest('.set-panel')) return; var k = b.getAttribute('data-st'), u = b.getAttribute('data-unit');
    if (k === 'pair') { pairOpen(b); return; }
    if (k === 'tokens') { tokensOpen(b); return; }
    if (k === 'open') { buildOpen(b); return; }
    if (k === 'revoke') {                                             // (a second tap within 3 s: a stray tap revokes nothing)
      if (Date.now() - (+b.getAttribute('data-arm') || 0) > 3000) { b.setAttribute('data-arm', String(Date.now())); b.textContent = 'SURE?'; b.classList.add('arm'); setTimeout(function () { b.textContent = 'REVOKE'; b.classList.remove('arm'); }, 3000); return; }
      var id = b.getAttribute('data-id'); b.disabled = true;
      post('/api/devices/revoke', { id: id }).then(function (j) { if (id === (DEV && DEV.me)) { location.reload(); return; } DEV = j; devRender(); }).catch(function (er) { b.disabled = false; b.textContent = 'NOT DONE: ' + er.message; });
      return;
    }
    if (u) { if (V && V.setUnit) V.setUnit(u); } else if (k === 'mk') { if ($('mkb')) $('mkb').click(); } else return;
    setRender();
  }
  // ---------------- PHONE (6 Dec, narrower than 700 px): one screen at a time and a tab bar at the bottom: CHAT (the console, full screen), ACTIVITY, ISSUES, 3D (a selected
  // part's sheet over its lower half). PM, the screen, is remembered; a part selected anywhere opens 3D. The 3D view keeps its size behind the others and does not draw there
  // (V.pause). A text field in use hides the tab bar; the page follows the visible height (the keyboard) ----------------
  function phEarly() {                                               // (10 Dec, round 2) the screen and the tab bar from the first moment the bar shows: a tap while the 3D loads counts
    var nav = $('ptabs'); if (!nav) return;
    var saved = null; try { saved = localStorage.getItem('folding-board-pm'); } catch (e) { /* the chat */ }
    PM = saved || PM;
    if (project && !HASH.phone && !saved) PM = '3d';
    if (HASH.tab === 'issues' || PM === 'issues') PM = 'activity';
    if (!/^(chat|activity|3d)$/.test(PM)) PM = 'chat';
    if (['assembly','analysis','loads','stress','bom','design','manufacturing'].indexOf(HASH.ws)>=0) PM = '3d';
    if (nav.__early) { if (nav.__tapped) PM = nav.__tapped; nav.removeEventListener('click', nav.__early); nav.__early = null; }          // (a tap while the page loaded: review8.html's first handler kept it)
    nav.addEventListener('click', function (e) { var b = e.target.closest('[data-pm]'); if (b) phMode(b.getAttribute('data-pm')); });
    phMarks();
  }
  function phMarks() {                                               // the screen on the body and the pressed tab (all a tap needs before the viewer is ready)
    document.body.setAttribute('data-pm', PM);
    [].forEach.call(document.querySelectorAll('#ptabs [data-pm]'), function (x) { x.setAttribute('aria-pressed', String(x.getAttribute('data-pm') === PM)); });
  }
  function phInit() {
    var nav = $('ptabs'); if (!nav) return;
    if ($('psetb')) $('psetb').addEventListener('click', function () { setOpen(); });
    if (PH.addEventListener) PH.addEventListener('change', phApply); else if (PH.addListener) PH.addListener(phApply);
    var txt = function (el) { return !!el && (el.tagName === 'TEXTAREA' || (el.tagName === 'INPUT' && !/^(checkbox|radio|range|button|submit)$/.test(el.type))); };
    var vv = window.visualViewport, root = document.documentElement, vmax = 0, vw = 0;
    var kb = function () { document.body.classList.toggle('kb', !!(PH.matches && vv && txt(document.activeElement) && vv.height < vmax - 120)); };          // (the keyboard is up: a text field in use and the visible height shrank)
    if (vv) {
      var fit = function () {
        if (!PH.matches) { root.style.removeProperty('--vvh'); document.body.classList.remove('kb'); return; }
        if (Math.abs((vv.scale || 1) - 1) > 0.01) return;                 // (pinched in: the layout stays)
        if (Math.round(vv.width) !== vw) { vw = Math.round(vv.width); vmax = 0; }          // (turned: measured again)
        vmax = Math.max(vmax, vv.height); root.style.setProperty('--vvh', Math.round(vv.height) + 'px'); if (window.scrollY) window.scrollTo(0, 0); kb();
      };
      vv.addEventListener('resize', fit); vv.addEventListener('scroll', fit); fit();
      document.addEventListener('focusin', kb); document.addEventListener('focusout', function () { setTimeout(kb, 80); });
    }
    phApply();
  }
  function phMode(m) { PM = m; if (m === 'activity') PNEW = 0; try { localStorage.setItem('folding-board-pm', m); } catch (e) { /* this visit only */ } phApply(); }
  function phGo(m) { if (PH.matches && PM !== m) phMode(m); }
  function phApply() {
    phMarks();
    if (PHX || !V || !window.BoardWork) return; PHX = true;          // (before start: only the screen and the tab; start applies the rest)
    try {
      var on = PH.matches, b = document.body, mic = $('chmic');
      if (mic) mic.hidden = !(SRX || on);
      if (!on) { b.classList.remove('psheet', 'kb'); document.documentElement.style.removeProperty('--vvh'); V.pause(false); return; }
      if ($('side').classList.contains('folded')) V.side.open(true, false);
      $('side').classList.remove('tabsoff', 'chsz', 'lowfold');
      var cur = V.side.current();
      if ((PM === 'activity' || PM === 'issues') && cur !== PM) V.side.tab(PM);
      if (PM === '3d' && cur !== 'part' && V.selected()) V.side.tab('part');
      b.classList.toggle('psheet', PM === '3d' && V.side.current() === 'part');
      if (PM === 'activity') PNEW = 0;
      V.pause(PM !== '3d'); if (PM === '3d') V.redraw();
      if (PM === 'chat') { CON.at = true; CHAT.scrolled = false; CHAT.end = true; chatRender(); }
      phBadges();
    } finally { PHX = false; }
  }
  function phTab(t) {                                                 // the panel's tab changed (review8.js): a part selected opens 3D with its sheet (checked a moment later: setViewpoint passes through)
    if (!PH.matches || PHX) return;
    if (t === 'part') setTimeout(function () { if (V.side.current() === 'part') { if (PM !== '3d') phMode('3d'); else phApply(); } }, 0);
    else phApply();
  }
  function phBadges() {                                               // the tab bar: CHAT the console's open ALLOW / DENY cards, ACTIVITY the workers that need the owner (else a dot: new pictures), ISSUES to approve or review
    if (!$('ptabs')) return;
    var ask = 0; CON.items.forEach(function (q) { if (q.k === 'ask' && q.ok === undefined) ask++; });
    var one = function (k, n, dot) { var i = document.querySelector('#ptabs [data-pm="' + k + '"] i'); if (!i) return; var t = n ? (n > 99 ? '99+' : String(n)) : '', c = n ? 'on' : dot ? 'on dot' : ''; if (i.textContent !== t) i.textContent = t; if (i.className !== c) i.className = c; };
    one('chat', ask, false); one('activity', (PB.need || 0) + (PB.iss || 0), PM !== 'activity' && PNEW > 0);
  }

  // ---------------- a QR code of the pairing link (6 Dec): byte mode, error correction M, versions 1 to 10, the mask with the lowest penalty (ISO/IEC 18004); drawn as SVG ----------------
/* shared-qr */
  function chatInit() {
    if (!$('chf')) return;
    const back=document.createElement('button');back.type='button';back.id='chat-return-draft';
    back.className='chat-edit-request';back.textContent='Back to draft';back.hidden=true;
    back.addEventListener('click',()=>switchDraft(0));$('compose-status').before(back);
    $('chf').addEventListener('submit', function (e) { e.preventDefault(); if (stopShown() && composeEmpty()) chatStop(); else chatSend(); });          // (15 Dec: the one button is STOP while the agent works and nothing is written)
    $('cht').addEventListener('keydown', function (e) { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); chatSend(); } });          // (an empty box: nothing is sent, nothing stopped)
    $('cht').addEventListener('input', stopSync);
    chatFollow();
    $('chl').addEventListener('click', function (e) {
      var a = e.target.closest('[data-ca]'); if (a) { a.disabled = true; post('/api/console/decide', { id: a.getAttribute('data-id'), allow: a.getAttribute('data-ca') === 'allow' }).catch(function (er) { a.disabled = false; conSay(er.message); }); return; }
      var d = e.target.closest('.long'); if (d) { d.classList.remove('long'); d.removeAttribute('title'); }
    });
    const selector=$('chat-provider');
    if(project)selector.querySelector('[value=vscode]')?.remove();
    selector.addEventListener('change',async()=>{
      const next=selector.value;
      if(next==='vscode'){setMode('vscode');return;}
      selector.disabled=true;generatorSaving=true;++chatPollEpoch;
      try{
        const r=await projectWrite(base+'generator',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({provider:next})});
        const data=await r.json();if(!r.ok)throw Error(data.error);
        generator=data.provider;setMode(generator==='codex'?'codex':'console');
      }catch(err){
        selector.value=CHAT.mode==='vscode'?'vscode':generator;
        $('compose-status').textContent=err.message;
      }finally{generatorSaving=false;selector.disabled=false;chatPoll();}
    });
    $('chs').addEventListener('click', function () { if (CON.stale) location.reload(); });          // (SERVER RESTARTED: RELOAD, a tap away on the phone)
    $('chnew').addEventListener('click', function (e) {                // (a new session: a second click within 3 s, so a stray click keeps the conversation)
      e.stopPropagation(); var b = $('chnew');
      if (Date.now() - CON.arm > 3000) { CON.arm = Date.now(); b.classList.add('arm'); b.title = 'Click again: a new session'; conSay('CLICK + AGAIN: NEW SESSION'); setTimeout(function () { b.classList.remove('arm'); b.title = 'New session'; conStatus(); }, 3000); return; }
      CON.arm = 0; b.classList.remove('arm'); post('/api/console/new', {}).catch(function (er) { conSay(er.message); });
    });
    var m = 'console'; try { if (localStorage.getItem('folding-board-chat') === 'vscode') m = 'vscode'; } catch (e) { /* the console */ }
    if(project || generator==='codex')m=generator==='codex'?'codex':'console';
    setMode(m,false);
    if(/^https?:$/.test(location.protocol)){
      generatorRequest=connectGenerator().then(data=>{
        generator=data.provider;selector.disabled=false;
        if(CHAT.mode!=='vscode')setMode(generator==='codex'?'codex':'console',false);
      }).catch(e=>{ $('compose-status').textContent=e.message; });
    }
    chatPoll();setInterval(chatPoll,4000);
  }
  // (12 Dec, demo audit MF13) the chat keeps its newest line in view while it is at its end. Whether it is (CHAT.end) changes only with a scroll, so a chat that
  // shrinks (an Activity group opens, SEND in Needs you) or grows goes back to its end when it was there before, and the next lines follow; scrolled up
  // to read, it stays where it is. Every renderer below scrolls on CHAT.end, not on the place it finds after the size changed; a picture or a video in a
  // reply that loads after it was drawn (it grows the chat, not its box) keeps the end in view too.
  function chatFollow() {
    var el = $('chl'); if (!el) return;
    var keep = function () { if (CHAT.end && el.clientHeight) el.scrollTop = el.scrollHeight; };
    el.addEventListener('scroll', function () { if (el.clientHeight) CHAT.end = el.scrollHeight - el.scrollTop - el.clientHeight < 45; }, { passive: true });
    el.addEventListener('load', keep, true); el.addEventListener('loadedmetadata', keep, true);          // (media events do not bubble: caught on the way down)
    if (window.ResizeObserver) new ResizeObserver(keep).observe(el);
  }
  function setMode(m,remember=true) {
    CHAT.mode=m;
    if(!project && remember)try{localStorage.setItem('folding-board-chat',m==='vscode'?'vscode':'console');}catch{}
    $('chat-provider').value=m==='vscode'?'vscode':generator;
    $('side').classList.toggle('vsc',m==='vscode');
    $('chnew').hidden=projectConsole() || m==='vscode';
    $('cht').placeholder=m==='vscode'?'Message the VS Code session':'Message '+providerName(generator);
    $('chl').replaceChildren();$('chs').className='';CHAT.sig='';CHAT.scrolled=false;CHAT.end=true;projectRowsRendered=null;
    CON.items.forEach(it=>{it.el=null;});CON.at=true;chatRender();
    if(!project && m==='console')conConnect();
    stopSync();setRender();
  }
  function conConnect() {                                             // the console's stream (EventSource resumes after its last event by itself; a 403 = an old token: reload)
    if (projectConsole() || !LIVE || CON.es || !TOKEN || HASH.nosse) return;
    var es = new EventSource('/api/console/stream?token=' + encodeURIComponent(TOKEN));
    es.addEventListener('c', function (ev) { try { conIn(JSON.parse(ev.data)); } catch (er) { /* a broken line */ } conSoon(); });
    es.addEventListener('proc', function (ev) { try { CON.up = !!JSON.parse(ev.data).up; } catch (er) { /* the next one */ } conSoon(); });
    es.onopen = function () { CON.stale = false; };
    es.onerror = function () { if (es.readyState === 2) { CON.es = null; CON.stale = true; conSoon(); } };
    CON.es = es;
  }
  function requestContents(text){
    var pattern=/^Attachment \[([0-9a-f]{20})\] (.*?) \(((?:image|video)\/[a-z0-9.+-]+)\)\nOriginal file: [^\n]+(?:\nVisual preview: [^\n]+)?/gm,media=[],m;
    while((m=pattern.exec(text)))media.push({id:m[1],label:m[2],mime:m[3]});
    return {text:text.replace(pattern,'').trim(),media};
  }
  var TASKLINE=/^\[Task attached: "(.*?)" · task ([A-Za-z0-9_.-]+)(?: · ([a-z]+) tab| · builder work)?(?: · parts ([^·\]]*))?[^\]\n]*\]$/gm;
  var REQLINE=/^\[Request attached: "(.*?)"(?: · ([^\]\n]*))?\]$/gm;          // (11 Dec 22:10: a request chip's context, e.g. Add supplier)
  var PARTLINE=/^\[Component attached: "(.*?)" · parts ([^·\]]*)(?: · group ([^·\]\n]*))?(?: · count (\d+))?\]$/gm;          // (11 Dec: a component chip's context)          // (10 Dec: a chip's context in the console's words)
  function userContent(text){
    const content=requestContents(text),tasks=[];
    const words=content.text.replace(TASKLINE,function(_,title,id,ws,parts){tasks.push({id:id,title:title,ws:ws||'',parts:String(parts||'').split(',').map(function(q){return q.trim();}).filter(Boolean)});return '';})
      .replace(REQLINE,function(_,title,context){var label=/method [a-z0-9-]+ \(([^)]*)\)/.exec(context||'');tasks.push({kind:'request',id:'request',title:title,ws:'',parts:[],context:context||'',names:label?[label[1]]:[]});return '';})
      .replace(PARTLINE,function(_,title,parts,group,count){var ps=String(parts||'').split(',').map(function(q){return q.trim();}).filter(Boolean);tasks.push({kind:'part',id:'part',title:title,ws:'',group:(group||'').trim(),parts:ps,count:+count||ps.length,names:ps.length>1?nameList(ps.filter(V.known),3):[]});return '';}).trim();          // (12 Dec, MF14: the names attachParts gives it; one part: its title is its name)
    return esc(words)+(tasks.length?'<span class="tchips">'+tasks.map(function(c){return chipHTML(c);}).join('')+'</span>':'')+content.media.map(function(item){var src=base+'media/'+item.id;return '<a class="chat-reference" href="'+src+'" target="_blank" rel="noopener">'+(item.mime.startsWith('video/')?'<video muted playsinline preload="metadata" src="'+src+'"></video>':'<img loading="lazy" alt="" src="'+src+'?preview=1">')+'<span>'+esc(item.label)+'</span></a>';}).join('');
  }
  function conPush(it) { CON.items.push(it); if (it.id) CON.by[it.id] = it; it.dirty = true; return it; }
  function conIn(e) {
    if (!e || e.seq <= CON.seq) return; CON.seq = e.seq;
    if (e.c !== CON.conv) { CON.items = []; CON.by = {}; CON.conv = e.c; CON.last = null; CON.reset = true; }
    if (e.s) CON.sess = e.s; var it = e.id ? CON.by[e.id] : null;
    if (e.k === 'user') conPush({ k: 'user', t: e.t, x: e.x });
    else if (e.k === 'd') { if (!it) it = conPush({ k: 'text', id: e.id, t: e.t, x: '' }); it.x += e.x; it.live = true; it.dirty = true; }
    else if (e.k === 't') { if (!it) it = conPush({ k: 'text', id: e.id, t: e.t }); it.x = e.x; it.live = false; it.dirty = true; }
    else if (e.k === 'tool') conPush({ k: 'tool', id: e.id, t: e.t, n: e.n, x: e.x, sub: e.sub });
    else if (e.k === 'res') { if (it) { it.ok = !!e.ok; it.err = e.x || ''; it.dirty = true; } }
    else if (e.k === 'ask') conPush({ k: 'ask', id: e.id, t: e.t, n: e.n, x: e.x, d: e.d, why: e.why });
    else if (e.k === 'asked') { if (it) { it.ok = !!e.ok; it.dirty = true; } }
    else if (e.k === 'end') {
      CON.last = e; CON.items.forEach(function (q) { if ((q.k === 'tool' && q.ok === undefined) || (q.k === 'text' && q.live)) { if (q.k === 'tool') q.ok = null; q.live = false; q.dirty = true; } });
      if (!e.ok && e.x) conPush({ k: 'err', x: e.x });
    }
    else if (e.k === 'state') { CON.st = e.st; CON.ph = ''; if (e.model) CON.model = e.model; }
    else if (e.k === 'ph') CON.ph = e.x || '';
    else if (e.k === 'sys') { if (e.model) CON.model = e.model; }
    else if (e.k === 'new') { CON.items = []; CON.by = {}; CON.last = null; CON.reset = true; }
    else if (e.k === 'note' || e.k === 'err') conPush({ k: e.k, x: e.x });
  }
  function conSoon() { if (!CON.raf) CON.raf = requestAnimationFrame(function () { CON.raf = 0; if (CHAT.mode === 'console') conRender(); else conStatus(); }); }
  function toolName(n) { n = String(n || ''); var m = /^mcp__([^_]+(?:_[^_]+)*)__(.+)$/.exec(n); return m ? (m[1] === 'board' ? m[2].replace(/_.*/, '') : m[2]) : n; }
  function conItem(it, prev) {
    var e = it.el, k = it.k;
    if (k === 'user') { e.className = 'cm2 me'; e.innerHTML = '<header>YOU · ' + hhmm(it.t) + '</header><div>' + userContent(it.x) + '</div>'; }
    else if (k === 'text') {
      e.className='cm2 co';e.replaceChildren();
      if(!prev || prev.k==='user'){const h=document.createElement('header');h.textContent='CONSOLE · '+hhmm(it.t);e.append(h);}
      const body=document.createElement('div');replyContent(body,it.x);e.append(body);
      if(it.live){const caret=document.createElement('span');caret.className='caret';body.append(caret);}
    }
    else if (k === 'tool') {
      e.className = 'ct' + (it.sub ? ' sub' : '') + (it.ok === undefined ? ' run' : it.ok === false ? ' bad' : ''); e.title = it.err || it.x || '';
      e.innerHTML = '<b>' + esc(toolName(it.n)) + '</b><span>' + esc(it.x) + '</span><i>' + (it.ok === false ? '✕' : '') + '</i>';
    }
    else if (k === 'ask') {
      var dn = it.ok !== undefined, sm = [it.x !== it.d ? it.x : '', it.why].filter(Boolean).join(' · ');
      e.className = 'cask' + (dn ? ' done' : '');
      e.innerHTML = '<b>ALLOW ' + esc(toolName(it.n).toUpperCase()) + '?</b>' + (dn ? '<span class="stt" style="color:var(--' + (it.ok ? 'ok' : 'bad') + ')">' + (it.ok ? 'ALLOWED' : 'DENIED') + '</span>' : '') +
        '<code>' + esc(it.d || it.x) + '</code>' + (sm ? '<small>' + esc(sm) + '</small>' : '') +
        '<div class="acts2"><button class="btn prim" type="button" data-ca="allow" data-id="' + esc(it.id) + '">ALLOW</button><button class="btn" type="button" data-ca="deny" data-id="' + esc(it.id) + '">DENY</button></div>';
    }
    else { e.className = k === 'err' ? 'cerr' : 'cnote'; e.textContent = it.x || ''; }
  }
  function conRender() {
    var el = $('chl'); if (!el) return;
    if (!LIVE) { if (CHAT.sig !== 'off') { CHAT.sig = 'off'; el.innerHTML = '<p class="muted">start <b>v10/work/serve.py</b> for the chat</p>'; } conStatus(); return; }
    if (CHAT.sig === 'off' || CON.reset) { el.innerHTML = ''; CHAT.sig = ''; CON.reset = false; CON.items.forEach(function (it) { it.el = null; }); }
    var atEnd = el.scrollHeight - el.scrollTop - el.clientHeight < 40, em = el.querySelector('.cempty');
    if (!CON.items.length) { if (!em) el.innerHTML = '<p class="muted small cempty">Describe a change or attach a reference.</p>'; conStatus(); return; }
    if (em) em.remove();
    CON.items.forEach(function (it, i) {
      if (!it.el) { it.el = document.createElement('div'); el.appendChild(it.el); it.dirty = true; }
      if (it.dirty) { conItem(it, CON.items[i - 1]); it.dirty = false; }
    });
    if (atEnd || CON.at || CHAT.end) { el.scrollTop = el.scrollHeight; CON.at = false; }
    conStatus();
  }
  function conSay(t) { if (CHAT.mode === 'console') { $('chs').textContent = String(t || '').toUpperCase(); $('chs').className = 'nd'; } }
  function conStatus() {
    stopSync(); phBadges();
    if(projectConsole())return;
    if (CHAT.mode !== 'console' || Date.now() - CON.arm < 3000) return;
    var st = CON.st, L = CON.last, t = '', c = '';
    if (!LIVE) t = '';
    else if (CON.stale) { t = 'SERVER RESTARTED: RELOAD'; c = 'nd'; }
    else if (st === 'waiting') { t = 'NEEDS YOU'; c = 'nd'; }
    else if (st === 'working' || st === 'starting') { t = st === 'starting' ? 'STARTING' : CON.ph === 'thinking' ? 'THINKING' : CON.ph === 'writing' ? 'WRITING' : 'WORKING'; c = 'wk'; }
    else if (!CON.up) t = 'IDLE';          // (12 Dec, coherence walk 7: 'OFF' read as switched off; a message starts it)
    else if (L) t = (L.ok ? 'DONE' : 'STOPPED') + ' · ' + Math.max(1, Math.round((L.ms || 0) / 1000)) + ' S' + (L.usd != null ? ' · $' + (+L.usd).toFixed(2) : '');
    else t = 'READY';
    var s = $('chs'); s.textContent = t; s.className = c;
    s.title = (!CON.up && LIVE ? 'Not running: a message starts it. ' : '') + (CON.model ? modelName(CON.model) : '');          // (12 Dec, coherence walk 7: its model by name, no session id)
  }
  function replyLink(token){
    if(!/^https?:\/\//i.test(token) && !token.startsWith(base))return null;
    try{
      const url=new URL(token,location.origin);
      if(!['http:','https:'].includes(url.protocol) || url.username || url.password)return null;
      if(url.origin===location.origin || url.pathname.startsWith('/p/') && /^(localhost|127\.0\.0\.1|\[::1\])$/.test(url.hostname)){
        return url.pathname.startsWith(base)?url.pathname+url.search+url.hash:null;
      }
      return url.href;
    }catch{return null;}
  }
  function replyAnchor(label,href){
    const link=document.createElement('a');
    link.textContent=label;link.href=href;link.target='_blank';link.rel='noopener noreferrer';link.referrerPolicy='no-referrer';
    return link;
  }
  function replyInline(container,text){
    // Interpret only code spans, bold, and links. Every other character remains literal text.
    const fragments=/`([^`\n]+)`|\*\*([^*\n]+)\*\*|\[([^\]\n]+)\]\((<[^<>\n]+>|[^\s<>]+?)\)(?=[\s.,;:!?)]|$)|(?:https?:\/\/|\/p\/)[^\s<>"`\]]+/gi;
    let end=0;
    for(const m of text.matchAll(fragments)){
      container.append(text.slice(end,m.index));end=m.index+m[0].length;
      if(m[1] || m[2]){
        const content=document.createElement(m[1]?'code':'strong');content.textContent=m[1] || m[2];container.append(content);continue;
      }
      const raw=m[4] || m[0];
      let target=m[4] && raw.startsWith('<') ? raw.slice(1,-1) : raw;
      if(!m[4]){
        target=target.replace(/[.,;:!?]+$/,'');
        while(target.endsWith(')') && target.split(')').length>target.split('(').length)target=target.slice(0,-1);
      }
      const href=replyLink(target);
      if(href){container.append(replyAnchor(m[3] || target,href));if(!m[4])container.append(raw.slice(target.length));}
      else container.append(m[0]);
    }
    container.append(text.slice(end));
  }
  function replyCells(line){
    if(!line.includes('|'))return [];
    const cells=[];let cell='',code=false;
    for(let i=0;i<line.length;i++){
      const c=line[i];
      if(c==='\\' && line[i+1]==='|'){cell+='|';i++;continue;}
      if(c.charCodeAt(0)===96)code=!code;
      if(c==='|' && !code){cells.push(cell.trim());cell='';}else cell+=c;
    }
    cells.push(cell.trim());
    if(!cells[0])cells.shift();
    if(!cells.at(-1))cells.pop();
    return cells;
  }
  function replyContent(container,text){
    const lines=text.split(/\r?\n/);let plain=[];
    function flush(){if(plain.length){replyInline(container,plain.join('\n'));plain=[];}}
    for(let i=0;i<lines.length;){
      const fenced=lines[i].match(/^\s*(`{3,}|~{3,})[^\s]*\s*$/);
      if(fenced){
        flush();const pre=document.createElement('pre'),code=document.createElement('code');
        const end=new RegExp('^\\s*'+fenced[1][0]+'{'+fenced[1].length+',}\\s*$');
        const start=++i;while(i<lines.length && !end.test(lines[i]))i++;
        code.textContent=lines.slice(start,i).join('\n');pre.append(code);container.append(pre);i++;continue;
      }
      const header=replyCells(lines[i]),rule=replyCells(lines[i+1] || '');
      if(header.length<2 || rule.length!==header.length || !rule.every(value=>/^:?-+:?$/.test(value))){
        plain.push(lines[i++]);continue;
      }
      flush();const scroll=document.createElement('div'),table=document.createElement('table');
      scroll.className='chat-table';const head=table.createTHead().insertRow(),body=table.createTBody();
      header.forEach(name=>{const th=document.createElement('th');th.scope='col';replyInline(th,name);head.append(th);});
      i+=2;
      while(i<lines.length){
        const cells=replyCells(lines[i]);if(cells.length!==header.length)break;
        const row=body.insertRow();cells.forEach((value,k)=>{
          const td=row.insertCell();replyInline(td,value);
          td.style.textAlign=rule[k].endsWith(':')?(rule[k].startsWith(':')?'center':'right'):'left';
        });i++;
      }
      scroll.append(table);container.append(scroll);
    }
    flush();
  }
  function showArtifacts(parent,files,messageId){
    if(!files?.length)return;
    const revisions=new Map();
    for(const file of files){
      const href=replyLink(file.href);
      if(!href?.startsWith(base))continue;
      const url=new URL(href,location.href);
      const rev=Number(url.searchParams.get('rev')) || 0;
      if(!revisions.has(rev))revisions.set(rev,[]);
      revisions.get(rev).push({file,href,url});
    }
    if(!revisions.size)return;
    const nav=document.createElement('nav');nav.className='chat-outputs';nav.setAttribute('aria-label','Generated files and studies');
    function disclosure(container,label,key){
      const details=document.createElement('details');
      details.id='chat-files-'+messageId+'-'+key;
      details.open=document.getElementById(details.id)?.open || false;
      const summary=document.createElement('summary');summary.textContent=label;
      details.append(summary);container.append(details);return details;
    }
    function group(container,rev){
      const rows=revisions.get(rev);
      const drawings=rows.filter(r=>r.url.pathname.endsWith('/drawing.pdf'));
      const label=document.createElement('small');label.className='chat-output-revision';
      const traces=rows.filter(r=>new URLSearchParams(r.url.hash.slice(1)).get('ws')==='analysis');
      const heading=traces.length===rows.length?'Analysis':traces.length?'Files & analysis':'Files';
      label.textContent=heading+(rev?' · R'+rev:'');container.append(label);
      const links=document.createElement('div');links.className='chat-file-links';container.append(links);
      function add(target,r){
        const name=r.file.label.replace(/ · R[0-9]+$/,'');
        const anchor=replyAnchor(name,r.href);anchor.title=r.file.label;anchor.setAttribute('aria-label',r.file.label);
        target.append(anchor);
      }
      const groupedTraces=traces.length>4;
      for(const row of rows)if(!drawings.includes(row) && !(groupedTraces && traces.includes(row)))add(links,row);
      if(groupedTraces){
        const list=document.createElement('div');list.className='chat-file-links';
        disclosure(container,'Analysis results ('+traces.length+')','analysis-'+rev).append(list);
        for(const row of traces)add(list,row);
      }
      let target=links;
      if(drawings.length>4){
        target=document.createElement('div');target.className='chat-file-links';
        disclosure(container,'Part drawings ('+drawings.length+')','drawings-'+rev).append(target);
      }
      for(const row of drawings)add(target,row);
    }
    const ordered=Array.from(revisions.keys()).sort((a,b)=>b-a);
    group(nav,ordered[0]);
    if(ordered.length>1){
      const history=disclosure(nav,'Earlier results ('+(ordered.length-1)+' revision'+(ordered.length===2?'':'s')+')','earlier');
      for(const rev of ordered.slice(1))group(history,rev);
    }
    parent.append(nav);
  }
  // Failed requests and the regular draft have separate editable buffers. Switching
  // buffers never writes to the project, even if a failed turn saved partial CAD.
  const composerDrafts=new Map();
  let editingRequest=0;
  function loadDraft(id,initial){
    const field=$('cht');
    const draft=composerDrafts.get(id) || initial || {text:''};
    composerDrafts.delete(id);editingRequest=id;
    field.value=draft.text;SNAPS=draft.snaps || [];mediaQueue=draft.media || [];featureRef=draft.feature || null;
    field.setSelectionRange(draft.start ?? field.value.length,draft.end ?? field.value.length);
    field.dispatchEvent(new Event('input',{bubbles:true}));
    $('compose-status').textContent='';
    $('chat-return-draft').hidden=!id || !composerDrafts.has(0);
    snapChips();
  }
  function switchDraft(id,initial){
    const field=$('cht');
    if(sending || field.disabled)return;
    if(id!==editingRequest){
      if(field.value || featureRef || SNAPS.length || mediaQueue.length){
        composerDrafts.set(editingRequest,{text:field.value,start:field.selectionStart,
          end:field.selectionEnd,snaps:SNAPS,media:mediaQueue,feature:featureRef});
      }else composerDrafts.delete(editingRequest);
      loadDraft(id,initial);
    }
    phGo('chat');field.focus();
  }
  function editFailedRequest(row){
    const {text,media}=requestContents(row.text);
    switchDraft(row.id,{text,media:media.map(item=>({id:item.id,existing:true,url:base+'media/'+item.id,
                                                     file:{name:item.label,type:item.mime}}))});
  }
  // (13 Dec) a phone's line over its tab bar while the project's agent works (every screen but the chat): its phase,
  // its time, by when it expects to be done (turns.js) and what it does now; before its first step (the brief is being read): reading what you sent
  function agentLine(pending,queued){
    const b=$('pagent');if(!b)return;
    b.hidden=!(pending||queued.length);if(b.hidden)return;
    const p=pending&&pending.progress,first=p&&p.status?String(p.status).split(/(?<=[.!?])\s/)[0]:'';
    const words=!pending?'Queued':(p&&window.TurnProgress?TurnProgress.label(pending,providerName(pending.provider)):providerName(pending.provider)+' · reading what you sent')+(first?' · '+first:'');
    b.querySelector('span').textContent=words;b.setAttribute('aria-label',words+'. Open the chat');
    if(!b.onclick)b.onclick=()=>phGo('chat');
  }
  function projectChatRender(){
    const el=$('chl');
    if(!el)return;
    const pending=projectRows.find(row=>row.state==='pending'),queued=projectRows.filter(row=>row.state==='queued');
    $('chs').textContent=pending?(window.TurnProgress&&pending.progress?TurnProgress.label(pending,providerName(pending.provider)):providerName(pending.provider)+' working')+(queued.length?' · '+queued.length+' queued':''):queued.length?'Queued':'';          // (9 Dec: the turn's phase, turns.js)
    $('chs').className=pending?'wk':'';
    agentLine(pending,queued);
    if(projectRowsRendered===projectRows)return;
    const atEnd=el.scrollHeight-el.scrollTop-el.clientHeight<45;
    const items=document.createDocumentFragment();
    for(const row of projectRows){
      const user=document.createElement('div');user.className='cm2 me';
      user.innerHTML='<header>YOU · '+hhmm(row.created)+(row.state==='queued'?' · QUEUED':'')+'</header><div>'+userContent(row.text)+'</div>';
      if(row.briefVersion){
        const pin=document.createElement('a');pin.className='brief-turn-link';pin.dataset.briefVersion=row.briefVersion;
        pin.href=base+'?brief=working&briefVersion='+row.briefVersion;pin.textContent='Brief v'+row.briefVersion;
        pin.title='Open the requirements saved for this request';user.firstElementChild.append(' · ',pin);
      }
      items.append(user);
      if(window.TurnProgress&&row.progress){const tp=TurnProgress.block(row);if(tp)items.append(tp);}          // (9 Dec: the turn live: phase, status, steps, revisions, concept, done-gate, review)
      if(!row.reply && !row.artifacts?.length && row.state!=='error')continue;
      const reply=document.createElement('div');reply.className=row.state==='error'?'cm2 cerr':'cm2 co';
      const header=document.createElement('header');header.textContent=providerName(row.provider).toUpperCase();
      if(row.state==='error'){
        const use=document.createElement('button');use.type='button';use.className='chat-edit-request';
        use.textContent='Edit request';use.title='Open this request in the composer';
        use.addEventListener('click',()=>editFailedRequest(row));header.append(' · ',use);
      }
      const contents=document.createElement('div');replyContent(contents,row.reply || '');reply.append(header,contents);showArtifacts(reply,row.artifacts,row.id);items.append(reply);
    }
    if(!projectRows.length){
      // A new project starts from its brief: one click asks the agent to design it (or type your own request).
      const empty=document.createElement('div');empty.className='cempty project-start';
      const start=document.createElement('button');start.type='button';start.className='btn primary';
      start.innerHTML=svgI('play')+' Design from the brief';start.title='Ask '+providerName(generator)+' to design this project from its brief';
      start.onclick=async()=>{start.disabled=true;try{await sendProject('Design this project from the brief.');}catch(err){start.disabled=false;$('compose-status').textContent=err.message;}};
      const hint=document.createElement('p');hint.className='muted small';hint.textContent='or describe a change and attach photos.';
      empty.append(start,hint);items.append(empty);
    }
    el.replaceChildren(items);if(atEnd || CHAT.end || !projectRowsRendered)el.scrollTop=el.scrollHeight;
    projectRowsRendered=projectRows;
  }
  // (12 Dec) STOP on a project's running turn: POST chat/stop (project_queue.stop: it ends at its next safe point). (15 Dec) ONE stop, the
  // composer's own button: STOP while the agent works (a turn running or queued; the board's console working) and nothing waits to be sent (the
  // box empty, no attachment, snapshot or chip); typing turns it back into SEND (a message still queues). A project's STOP stops its agent work:
  // the running turn, the queued messages, and nothing starts by itself until the owner's next message or answer; the board's console: its interrupt.
  // The running turn's Activity card has the same Stop (taskCardHTML).
  var STOPPING = null, STOPBUSY = false, SENT = 0, CARDHELD = false;          // (the turn a STOP was sent for, 'console' for the console; the request on its way; the last send; the cards' Stop)
  function queueWork() {                                              // the project's queue: {run: the running turn, queued: how many wait}, or null
    var run = projectRows.find(function (r) { return r.state === 'pending'; }) || null, queued = projectRows.filter(function (r) { return r.state === 'queued'; }).length;
    return run || queued ? { run: run, queued: queued } : null;
  }
  function agentWork() {                                              // what the chat's agent does now (the board's console: run 'console'), or null
    if (CHAT.mode === 'vscode') return null;
    if (projectConsole()) return queueWork();
    return CHAT.mode === 'console' && (CON.st === 'working' || CON.st === 'waiting' || CON.st === 'starting') ? { run: 'console', queued: 0 } : null;
  }
  function stopping(w) { return STOPBUSY || (!!w && !!w.run && !w.queued && STOPPING === (w.run === 'console' ? 'console' : w.run.id)); }
  function composeEmpty() { var t = $('cht'); return !(t && t.value.trim()) && !(SNAPS && SNAPS.length) && !(mediaQueue && mediaQueue.length) && !(TCHIPS && TCHIPS.length); }
  function stopShown() { var b = $('chf') && $('chf').querySelector('[type=submit]'); return !!b && b.dataset.mode === 'stop'; }
  function stopSync() {
    var b = $('chf') && $('chf').querySelector('[type=submit]'); if (!b || sending) return;
    var w = agentWork(), since = Date.now() - SENT, held = stopping(queueWork());
    if (!w) STOPPING = null;
    if (held !== CARDHELD) { CARDHELD = held; cardsRender(); }          // (the running turn's card: its Stop as the chat's)
    if (w && since < 1500) setTimeout(stopSync, 1520 - since);          // (a double click on SEND never lands on STOP: SEND stays a moment after a send)
    var stop = !!w && since >= 1500 && composeEmpty(), busy = stop && stopping(w), mode = busy ? 'stopping' : stop ? 'stop' : 'send';
    if (b.dataset.mode === mode) return;
    b.dataset.mode = mode; b.classList.toggle('stop', stop); b.disabled = busy;
    b.title = busy ? 'Stopping after the current step' : stop ? 'Stop' : 'Send'; b.setAttribute('aria-label', b.title);
    b.innerHTML = UIKit.icon(stop ? 'stop' : 'send');
  }
  function chatStop(queue) {                                          // queue: the project's queue whatever the chat shows (the running turn's Activity card)
    var w = queue ? queueWork() : agentWork(); if ((!w && !queue) || stopping(w)) return;
    if (w && w.run === 'console') {
      STOPPING = 'console'; stopSync();
      post('/api/console/interrupt', {}).catch(function (er) { STOPPING = null; stopSync(); conSay(er.message); });
      return;
    }
    STOPPING = w && w.run ? w.run.id : null; STOPBUSY = true; stopSync(); cardsRender();
    projectWrite(base + 'chat/stop', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' })
      .then(function (r) { if (!r.ok && r.status !== 409) throw new Error('The project could not be stopped (' + r.status + ').'); return chatPoll(); })
      .catch(function (er) { STOPPING = null; $('compose-status').textContent = er.message; })
      .then(function () { STOPBUSY = false; stopSync(); cardsRender(); });
  }
  function chatPoll() {
    if (!LIVE) { chatRender(); return Promise.resolve(); }
    const epoch=++chatPollEpoch;
    const rows=fetch(base+'chat',{cache:'no-store'}).then(r=>r.ok?r.json():Promise.reject(r.status)).then(data=>{
      if(epoch!==chatPollEpoch || generatorSaving)return;
      if(data.token)acceptProjectToken(data.token);
      if(JSON.stringify(data.messages)!==JSON.stringify(projectRows))projectRows=data.messages;
      if(projectToken && data.provider!==generator){
        generator=data.provider;
        if(CHAT.mode!=='vscode')setMode(generator==='codex'?'codex':'console',false);
      }
      if(projectConsole())projectChatRender();
      stopSync();
    }).catch(()=>{});
    if(project || CHAT.mode==='codex')return rows;
    fetch('/api/chat', { cache: 'no-store' }).then(function (r) { return r.json(); }).then(function (j) { CHAT.msgs = j.msgs || []; CHAT.session = j.session || ''; chatRender(); }).catch(function () { /* the next poll */ });
    return rows;
  }
  function chatRender() {
    if(projectConsole()){projectChatRender();return;}
    if (CHAT.mode === 'console') { conRender(); return; }
    var el = $('chl'); if (!el) return;
    if (!LIVE) { if (CHAT.sig !== 'off') { CHAT.sig = 'off'; el.innerHTML = '<p class="muted">start <b>v10/work/serve.py</b> for the chat</p>'; } return; }
    var L = CHAT.msgs.map(function (m) { return { t: m.t, who: m.who, text: m.text }; });
    INBOX.forEach(function (q) { var to = q.to || {}; if (to.main && q.text) L.push({ t: q.t, who: 'queued', text: q.text, d: q.delivered, tasks: q.tasks }); });
    L.sort(function (a, b) { return a.t - b.t; }); L = L.slice(-80);
    var z = L[L.length - 1], sig = L.length + '|' + (z ? z.t + ':' + z.text.length : '') + '|' + INBOX.filter(function (q) { return q.delivered; }).length;
    if (sig === CHAT.sig) return; CHAT.sig = sig;
    var atEnd = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
    el.innerHTML = L.map(function (m) {
      var me = m.who !== 'coordinator', lab = m.who === 'coordinator' ? 'COORDINATOR' : m.who === 'queued' ? 'YOU · ' + (m.d ? 'DELIVERED ' + hhmm(m.d.t) : 'QUEUED') : 'YOU';
      return '<div class="cm2 ' + (me ? 'me' : 'co') + '"><header>' + lab + ' · ' + hhmm(m.t) + '</header><div' + (m.text.length > 700 ? ' class="long" title="Click to read it all"' : '') + '>' + (me?userContent(m.text):esc(m.text)) + ((m.tasks || []).length ? '<span class="tchips">' + m.tasks.map(function (c) { return chipHTML(c); }).join('') + '</span>' : '') + '</div></div>';
    }).join('') || '<p class="muted">No messages yet.</p>';
    $('chs').textContent = CHAT.session ? 'SESSION ' + CHAT.session.slice(0, 8) : '';
    if (atEnd || CHAT.end || !CHAT.scrolled) { el.scrollTop = el.scrollHeight; CHAT.scrolled = true; }
  }
  var mediaQueue=[],sending=false;
  function mediaPreview(item){
    if(item.preview)return Promise.resolve(item.preview);
    return new Promise(function(resolve){
      var video=item.file.type.startsWith('video/') || /\.(mov|mp4|webm|m4v)$/i.test(item.file.name);
      var player=video?document.createElement('video'):new Image(),done=false,canvas=document.createElement('canvas'),ctx=canvas.getContext('2d'),index=0,times=[];
      var timer=setTimeout(function(){finish(null);},9000);
      function finish(value){
        if(done)return;done=true;clearTimeout(timer);player.onerror=player.onload=player.onloadeddata=player.onseeked=null;
        if(video){player.pause();player.removeAttribute('src');player.load();}
        item.preview=value;resolve(value);
      }
      function paint(x,y,w,h){
        var width=video?player.videoWidth:player.naturalWidth,height=video?player.videoHeight:player.naturalHeight,ratio=Math.min(w/width,h/height);
        if(!isFinite(ratio))throw Error('No decoded frame');
        ctx.drawImage(player,x+(w-width*ratio)/2,y+(h-height*ratio)/2,width*ratio,height*ratio);
      }
      function frame(){
        if(done)return;
        try{
          paint(index*300,0,300,188);ctx.fillStyle='#fff';ctx.fillText(Math.floor(player.currentTime)+' s',index*300+8,204);
          if(++index>=times.length){finish(canvas.toDataURL('image/png'));return;}
          if(Math.abs(player.currentTime-times[index])<.015)frame();else player.currentTime=times[index];
        }catch(e){finish(null);}
      }
      player.onerror=function(){finish(null);};
      if(video){
        player.muted=true;player.playsInline=true;player.preload='auto';
        player.onloadeddata=function(){
          if(done||times.length)return;
          var d=player.duration;times=isFinite(d)&&d>1?[d*.1,d*.5,d*.9]:[0];
          canvas.width=300*times.length;canvas.height=212;ctx.fillStyle='#151515';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.font='12px monospace';
          player.onseeked=frame;if(times[0]>.015)player.currentTime=times[0];else frame();
        };
      }else player.onload=function(){
        try{var r=Math.min(1,1100/Math.max(player.naturalWidth,player.naturalHeight));canvas.width=Math.max(1,Math.round(player.naturalWidth*r));canvas.height=Math.max(1,Math.round(player.naturalHeight*r));paint(0,0,canvas.width,canvas.height);finish(canvas.toDataURL('image/png'));}catch(e){finish(null);}
      };
      player.src=item.url;
    });
  }
  async function uploadMedia(item){
    if(item.existing)return {id:item.id};
    if(!item.id){
      const scoped=projectConsole();
      const route=(scoped?base+'upload':'/api/console/attachment')+'?name='+encodeURIComponent(item.file.name);
      var response=await (scoped?projectWrite:fetch)(route,{method:'POST',headers:scoped?{}:scopedHeaders(),body:item.file});
      var result=await response.json();if(!response.ok)throw Error(result.error||'Upload failed');item.id=result.id;
    }
    return {id:item.id,preview:await mediaPreview(item)};
  }
  async function chatSend(){
    if(generatorRequest)await generatorRequest;
    if(generatorSaving)return;
    var ta=$('cht'),text=ta.value.trim(),mode=CHAT.mode,tasks=TCHIPS.slice();
    if(sending||(!text&&!SNAPS.length&&!mediaQueue.length&&!tasks.length))return;
    sending=true;ta.disabled=true;var controls=Array.from($('chf').querySelectorAll('button')).filter(function(b){return !b.disabled;});
    controls.forEach(function(b){b.disabled=true;});snapChips();
    try{
      var snapshots=[],media=[];
      for(var sn of SNAPS){
        if(project || mode==='codex'){
          if(!sn.id){
            const file=await (await fetch(sn.url)).blob();
            const r=await projectWrite(base+'upload?name=CAD-snapshot.png',{method:'POST',body:file});
            const data=await r.json();if(!r.ok)throw Error(data.error);sn.id=data.id;
          }
          media.push({id:sn.id});continue;
        }
        if(!sn.saved)sn.saved=await post('/api/snap',{png:sn.url});snapshots.push(sn.saved);}
      for(var i=0;i<mediaQueue.length;i++){$('compose-status').textContent='Attaching '+(i+1)+' / '+mediaQueue.length;media.push(await uploadMedia(mediaQueue[i]));}
      var msg=(text||(tasks.length&&!SNAPS.length&&!mediaQueue.length?'See the attached task'+(tasks.length>1?'s':'')+'.':'See the attached reference.'))+(snapshots.length?'\n\n'+snapshots.map(function(s){return 'Snapshot: '+s.path;}).join('\n'):'');
      for(const sn of SNAPS)if(sn.description)msg+='\n\n'+sn.description;
      if(featureRef)msg+='\n\n'+CADTimeline.message(featureRef);
      await sendText(msg,snapshots.map(function(s){return s.name;}),media,mode,tasks);
      SENT=Date.now();ta.value='';featureRef=null;SNAPS=[];TCHIPS=[];mediaQueue.forEach(function(m){URL.revokeObjectURL(m.url);});mediaQueue=[];$('compose-status').textContent='';cardsRender();
      if(editingRequest){
        // Restore only after the send was accepted; a network failure keeps the edit intact.
        loadDraft(0);
      }
    }catch(er){$('compose-status').textContent='Couldn’t send. '+er.message;}
    finally{sending=false;controls.forEach(function(b){b.disabled=false;});ta.disabled=false;snapChips();if(!PH.matches)ta.focus();}
  }
  async function sendProject(text,attachments=[],provider=generator,views=[]){          // views: where attached parts were seen (chipViews), beside the text
    if(generatorRequest)await generatorRequest;
    if(!projectToken)await connectGenerator();
    const signature=JSON.stringify([provider,text,attachments.map(a=>a.id)]);
    if(signature!==projectMessage){projectMessage=signature;projectNonce=Array.from(crypto.getRandomValues(new Uint32Array(4)),x=>x.toString(16).padStart(8,'0')).join('');}
    const response=await projectWrite(base+'chat',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text,attachments,nonce:projectNonce,provider,...(views.length?{views}:{})})});
    const result=await response.json();if(!response.ok)throw Error(result.error);
    projectMessage=projectNonce=null;chatPoll();return result;
  }
  function sendText(txt,snaps,media,mode,tasks){                     // (10 Dec) tasks: the chips attached; their hidden context goes with the message to the coordinator
    if(!TOKEN || !/^https?:$/.test(location.protocol))return Promise.reject(new Error('Open the live dashboard to send.'));
    tasks=tasks||[];var withTasks=txt+(tasks.length?'\n\n'+chipText(tasks):'');
    if(project || (mode||CHAT.mode)==='codex'){CHAT.end=true;return sendProject(withTasks,media,(mode||CHAT.mode)==='codex'?'codex':'claude',chipViews(tasks));}          // (as the console's CON.at: a message sent shows, and what follows it)
    if((mode||CHAT.mode)==='console'){CON.at=true;return post('/api/console/send',{text:withTasks,snaps:snaps||[],attachments:media||[]});}
    return post('/api/inbox',{to:mainTarget(),parts:[],text:txt,attachments:media||[],tasks:tasks.map(chipContext)}).then(function(j){INBOX.push(j);CHAT.sig='';chatRender();var el=$('chl');el.scrollTop=el.scrollHeight;return j;});
  }
  var SNAPS=[];
  function snapInit(){
    var b=$('chsnap');if(!b)return;
    function space(){if(SNAPS.length+mediaQueue.length<4)return true;$('compose-status').textContent='Four attachments per message.';return false;}
    b.onclick=function(){if(!sending&&space()){SNAPS.push({url:V.reviewImage($('mk'),1400),description:V.ws()==='design' ? V.reviewDescription() : ''});$('compose-status').textContent='';snapChips();}};
    $('chattach').onclick=function(){$('chat-files').click();};
    $('chat-files').onchange=function(){
      $('compose-status').textContent='';
      for(var file of this.files){if(!space())break;if(file.size>1024**3){$('compose-status').textContent='Choose a file up to 1 GiB.';break;}mediaQueue.push({file:file,url:URL.createObjectURL(file)});}
      this.value='';snapChips();
    };
    $('chsn').onclick=function(e){
      if(sending)return;var b=e.target.closest('button');if(!b)return;
      if(b.hasAttribute('data-tchip')){TCHIPS.splice(+b.dataset.tchip,1);cardsRender();}
      else if(b.hasAttribute('data-feature'))featureRef=null;
      else if(b.hasAttribute('data-sn'))SNAPS.splice(+b.dataset.sn,1);
      else if(b.hasAttribute('data-media'))URL.revokeObjectURL(mediaQueue.splice(+b.dataset.media,1)[0].url);
      $('compose-status').textContent='';snapChips();
    };
  }
  var featureRef=null;
  function draftAnalysis(text){
    if(project)draftChat(text);
  }
  function composeFit() {                                             // the message box: as tall as its text, from its own height up to twice it, then it scrolls
    var t = $('cht'); if (!t || t.dataset.fit) return; t.dataset.fit = '1';
    var fit = function () {
      var cs = getComputedStyle(t), base = parseFloat(cs.minHeight) || 38, cap = 2 * base;
      var extra = cs.boxSizing === 'border-box' ? (parseFloat(cs.borderTopWidth) || 0) + (parseFloat(cs.borderBottomWidth) || 0) : -((parseFloat(cs.paddingTop) || 0) + (parseFloat(cs.paddingBottom) || 0));
      t.style.maxHeight = cap + 'px'; t.style.height = 'auto';
      var want = t.scrollHeight + extra, h = Math.max(base, Math.min(want, cap));
      t.style.height = h + 'px'; t.style.overflowY = want > cap + 0.5 ? 'auto' : 'hidden';
    };
    ['input', 'focus', 'change'].forEach(function (e) { t.addEventListener(e, fit); });
    var d = Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value');          // (text the page writes in, or clears after sending, fits too)
    try { Object.defineProperty(t, 'value', { configurable: true, get: function () { return d.get.call(this); }, set: function (v) { d.set.call(this, v); requestAnimationFrame(fit); } }); } catch (e) { /* the events above still fit it */ }
    window.addEventListener('resize', fit); fit();
  }
  function chatOpen() {                                               // (11 Dec) every way into the chat ends the same: the panel open, a chat folded to its header unfolded, the cursor in its box (again until it lands: one try missed on a busy machine)
    V.side.open(true, false); if (V.side.current && V.side.current() === 'part') V.side.tab('activity'); phGo('chat');
    var o = $('chopen'); if (o && !o.hidden) o.click();
    if (PH.matches) return;
    var k = 0; (function go() { var t = $('cht'); if (t) t.focus(); if (t && document.activeElement !== t && ++k < 20) setTimeout(go, 60); })();
  }
  function draftChat(text){          // (11 Dec) a request written into the main chat's message box, for the owner to read and send: never sent from here
    if(sending || typeof text!=='string')return false;
    const input=$('cht');
    if(!input.value.includes(text))input.value+=(input.value?'\n\n':'')+text;
    input.dispatchEvent(new Event('input',{bubbles:true}));chatOpen();
    return true;
  }
  function attachRequest(r){          // (11 Dec 22:10) a request as a chip on the message being written (its context goes with it) and its first words, for the owner to finish
    if(sending || !r || typeof r.title!=='string')return false;
    var id='request.'+String(r.kind+'.'+(r.method||'')).replace(/[^A-Za-z0-9_.-]+/g,'.').slice(0,80);
    if(!TCHIPS.some(function(c){return c.id===id;}))TCHIPS.push({kind:'request',id:id,title:r.title,ws:V.ws?V.ws():'',parts:[],by:[],jobs:[],names:r.label?[r.label]:[],context:String(r.context||'').slice(0,300)});
    snapChips();
    var input=$('cht');
    if(r.text && !input.value.includes(r.text))input.value+=(input.value?'\n\n':'')+r.text;
    input.setSelectionRange(input.value.length,input.value.length);
    input.dispatchEvent(new Event('input',{bubbles:true}));chatOpen();
    return true;
  }
  function attachFeature(ref){
    if(sending)return;
    featureRef=ref;snapChips();chatOpen();
  }
  async function restoreFeatureLink(){
    const hash=new URLSearchParams(location.hash.slice(1)),fid=hash.get('cadfeature'),part=hash.get('cadpart'),rev=hash.get('cadrev');
    if(!fid || !part || !/^\d+$/.test(rev||''))return;
    try{
      const r=await fetch(base+'history/timeline?'+new URLSearchParams({part,rev}));
      if(!r.ok)throw Error('Feature unavailable');const c=await r.json(),i=c.features.findIndex(f=>f.id===fid);
      if(i<0)throw Error('Feature missing in this revision');attachFeature(CADTimeline.reference(pid,c.revision,c,i));
    }catch(e){$('compose-status').textContent=e.message;}
  }
  function snapChips(){
    var c=$('chsn');if(!c)return;c.hidden=!SNAPS.length&&!mediaQueue.length&&!featureRef&&!TCHIPS.length;
    var chip=function(content,name,attr){return '<span class="sn" title="'+esc(name)+'">'+content+'<button type="button" '+attr+(sending?' disabled':'')+' aria-label="Remove '+esc(name)+'">×</button></span>';};
    c.innerHTML=TCHIPS.map(chipHTML).join('')+(featureRef?chip('<span>'+esc(featureRef.component+' / '+featureRef.feature+' · r'+featureRef.revision)+'</span>','CAD feature','data-feature'): '')+SNAPS.map(function(s,i){return chip('<img alt="3D snapshot" src="'+s.url+'">','3D snapshot','data-sn="'+i+'"');}).concat(mediaQueue.map(function(m,i){
      var isVideo=m.file.type.startsWith('video/')||/\.(mp4|mov|webm|m4v)$/i.test(m.file.name);
      return chip((isVideo?'<video muted playsinline preload="metadata" src="'+m.url+'"></video>':'<img alt="" src="'+m.url+'">')+'<span>'+esc(m.file.name)+'</span>',m.file.name,'data-media="'+i+'"');
    })).join('');
    stopSync();          // (15 Dec: an attachment waiting to be sent: SEND, not STOP)
  }
  function activity() {                                               // (10 Dec) each tab's running tasks (its icon's heartbeat; hovering it lists them): builder work is on no tab
    var active = {};
    if (CONN !== 'on') return active;
    taskLive().forEach(function (t) { if (!t.builder && TABN[t.ws] && !t.idle && t.state !== 'blocked') (active[t.ws] = active[t.ws] || []).push({ id: t.id, title: t.title, now: t.now, paused: !!t.paused, prog: t.progress }); });
    return active;
  }
  function steerIn(s) { if (s.control) CTRL = s.control; if (s.inbox) INBOX = s.inbox; if (s.plan) PLAN = s.plan; if (s.titles) TITLES = s.titles; }
  function ingest(evs) {
    evs.forEach(function (e) {
      var k = e.t + '|' + e.actor + '|' + e.kind + '|' + (e.sid || '') + '|' + e.text; if (SEEN[k]) return; SEEN[k] = 1; EVENTS.push(e);
      if (e.sid && e.kind !== 'focus') { ACT[e.sid] = e.actor; if (e.con) { FACT[e.sid] = 'console'; CONS[e.sid] = 1; } else if (e.actor === 'claude') { MAINS[e.sid] = 1; if (e.t >= MAINT) { MAINT = e.t; MAINSID = e.sid; } } }          // (a main session's steps carry no agent type; the console's say con)
      if (e.kind === 'focus' && e.actor && e.actor !== 'claude') { var fs0 = focusSid(e); if (fs0) FACT[fs0] = e.actor; }          // (a job's name from log.py focus --actor, before its nickname)
      if (e.kind === 'pic' && e.file) PICMETA[norm(e.file)] = { parts: e.parts || [], kind: e.pkind || 'plot', what: e.text || '', agent: e.actor };          // (log.py pic)
    });
    EVENTS.sort(function (a, b) { return a.t - b.t; }); if (EVENTS.length > 1500) EVENTS = EVENTS.slice(-1200);
  }
  function pulse() {                                                  // (10 Dec) the heartbeat comes from the task circles shown: each task's parts glow in the task's colour (the newest task on a part wins)
    var by = {}, cols = {}, off = $('view').classList.contains('nomk');
    if (!off) MKS.forEach(function (m) { if (m.kind !== 'task' || m.task.paused || m.task.idle) return; m.parts.forEach(function (i) { if (!by[i] || by[i].since < m.since) { by[i] = m; cols[i] = rgb(m.jc); } }); });
    PULSEBY = by;
    var L = Object.keys(by).sort(), k = L.map(function (i) { return i + cols[i]; }).join(' ');
    if (k !== PULSED) { PULSED = k; V.pulse(L, cols); }               // (redraw only when the list changes)
  }
  function whoOf(e) { return agentName(e.sid || (e.kind === 'focus' ? focusSid(e) : ''), e.actor, e.wt); }
  function focusSid(e) {                                              // a log.py focus has no sid: the hook's step that ran it has (tagged via 'focus'), a few seconds away
    if (e.sid) return e.sid; if (e._s) return e._s;
    var best = '', bd = 121;
    var same = function (h) { return !h.fids || !(e.parts || []).length || h.fids.some(function (i) { return e.parts.indexOf(i) >= 0; }); };          // (hook.py keeps the ids it named)
    for (var i = EVENTS.length - 1; i >= 0; i--) { var h = EVENTS[i]; if (h.t < e.t - 3) break; if (h.via === 'focus' && h.sid && same(h) && Math.abs(h.t - e.t) < bd) { bd = Math.abs(h.t - e.t); best = h.sid; } }
    if (best) e._s = best; return best;
  }
  function titleOf(sid, actor, wt) {                                  // a worker's job title (log.py job): by its id's first characters, its worktree's tag or its name
    if (sid) for (var k in TITLES) if (k.length >= 4 && (sid.indexOf(k) === 0 || k.indexOf(sid) === 0)) return TITLES[k];
    return (wt && TITLES[wt]) || (actor && TITLES[actor]) || '';
  }
  function agentName(sid, actor, wt) { return titleOf(sid, actor, wt) || (sid && FACT[sid]) || (sid ? (MAINS[sid] ? 'coordinator · ' : '') + nick(sid) : actor || 'claude'); }
  function mainTarget() { var s = CHAT.session ? CHAT.session.slice(0, 8) : MAINSID; return { sid: s, actor: 'claude', main: true, label: titleOf(s, 'claude', '') || 'Coordinator' }; }          // (the VS Code session: its transcript's id)
  function pauseOf(tg) { var t = now(); return (CTRL.pauses || []).filter(function (p) { return p.until > t && (tg.sid ? p.sid === tg.sid : !p.sid && p.actor === tg.actor); })[0] || null; }
  function tipInfo(id, base) {                                        // a part's tooltip, second line: who works on it and what (escaped HTML); else what changed since the review
    if (id == null) { preview(null); return ''; }                     // (the pointer left the part)
    var m = PULSEBY[base] || PULSEBY[id]; preview(m ? m.key : null);          // (a glowing part: its task's card)
    if (m) return '<i>' + esc(m.title) + '</i>' + (m.what ? ' · ' + esc(m.what) : '') + ' · ' + esc(ago(m.since));
    return CHGT[id] ? 'changed since your review · ' + esc(CHGT[id]) : '';
  }

  // ---------------- the tabs ----------------
  function render() {                                                 // (10 Dec: the stress runs going now beside Analysis's results; 13 Dec: no ALL CASES table, the scenario selector shows one case)
    pane(TAB);
    var sl = $('stress-live'); if (sl) { var h = stressLive(); if (sl._h !== h) { sl._h = h; sl.innerHTML = h; } }
  }
  var RUNO = ['front', 'rear', 'plain'];
  function stressRuns() { return taskLive().filter(function (t) { return t.kind === 'stress' || (t.half || []).length > 0; }); }
  function stressLive() {                                             // (10 Dec) Analysis, next to the stress results: each stress run going now, its half, its cases done, whether it tests another design
    return stressRuns().map(function (t) {
      var m = taskModel(t.id), C = t.cases || {}, fail = Object.keys(C).filter(function (k) { return C[k].result === 'fail' || C[k].state === 'failed'; }).length;
      var cur = !t.design || !R.design || String(R.design).indexOf(t.design) === 0 || String(t.design).indexOf(R.design) === 0;
      // (13 Dec) text anyone can understand, even without experience: no design code, only whether it is another design
      var say = [t.target ? 'on ' + t.target : '', t.N ? (t.n || 0) + ' of ' + t.N + ' cases' : '', (t.half || []).slice().sort(function (a, b) { return RUNO.indexOf(a) - RUNO.indexOf(b); }).map(function (h) { return HALF_L[h] || h; }).join(' + '), cur ? '' : 'another design'].filter(Boolean).join(' · ');
      return '<button type="button" class="slive" data-task="' + esc(t.id) + '" title="' + esc(t.title + ' · ' + say + (t.now ? ' · ' + t.now : '')) + '"><span class="rg wmb ' + m.col + (m.auto ? ' spin' : '') + '">' + ringSVG(m, 8) + '</span><span><b>' + esc(t.title) + (t.paused ? ' · paused' : '') + '</b><small>' + esc(say) + (fail ? ' · <em>' + fail + ' fail</em>' : '') + '</small></span></button>';
    }).join('');
  }
  document.addEventListener('click', function (e) { var b = e.target.closest && e.target.closest('.slive[data-task]'); if (b) openTask(b.getAttribute('data-task')); });
  function pane(TAB) {
    var el = $('pane-' + TAB); if (!el) return;
    if (!LIVE) { el.innerHTML = '<p class="muted">start <b>v10/work/serve.py</b> for live work</p>'; return; }
    if (TAB === 'activity') { actRender(el); return; }
    if (TAB !== 'issues') return;
    var keep = typed(), sc = el.scrollTop;
    el.innerHTML = issuesHTML();
    if (keep) typed(keep); el.scrollTop = sc;
    if (NEWF && !NEWF.focused) { var ti = $('nf-title'); if (ti) { NEWF.focused = true; ti.focus({ preventScroll: true }); } }          // (once per new form, never on a live redraw)
  }
  var TYPED = ['nf-title', 'nf-text', 'rp-text'];
  function typed(k) {                                                 // what the owner is typing in an issue form, kept over a live redraw
    var key = NEWF ? 'new' : OPEN, a = document.activeElement;
    if (!k) {
      var s = { key: key, v: {}, snap: $('rp-snap') ? $('rp-snap').checked : null, f: null };
      TYPED.forEach(function (id) { if ($(id)) s.v[id] = $(id).value; });
      if (a && TYPED.indexOf(a.id) >= 0) s.f = { id: a.id, a: a.selectionStart, b: a.selectionEnd, d: a.selectionDirection, top: a.scrollTop };
      return s;
    }
    if (k.key !== key) return;
    Object.keys(k.v).forEach(function (id) { if ($(id)) $(id).value = k.v[id]; });
    if (k.snap != null && $('rp-snap')) $('rp-snap').checked = k.snap;
    var x = k.f && $(k.f.id); if (x) { x.focus({ preventScroll: true }); try { x.setSelectionRange(k.f.a, k.f.b, k.f.d); } catch (e) { /* not a text field */ } x.scrollTop = k.f.top; }
  }
  function who(e) { return esc(e.con ? 'console' : e.actor || '?') + (e.sid ? ' <span class="muted small">' + esc(nick(e.sid)) + '</span>' : ''); }
  // ---------------- (10 Dec) ACTIVITY: exactly three groups and one History row, the same on every page.
  //   NEEDS YOU   what waits for the owner's decision or answer: pending approvals and questions (approvals.js, questions.js, the #approvals section), a session
  //               waiting in VS Code, a blocked plan step, a task waiting on the owner (blocked); then the issues to approve or review (agents' issues, the
  //               engineering issues: review8.js #activity-needs).
  //   RUNNING     the tasks (the same as the 3D circles: a click goes to its tab, its card and its parts in X-ray), the approvals running, the open issues.
  //               (20 Dec) Counted only while running: a paused or idle task (no sign of life for 2 h) stays, grey and last, never counted.
  //   DONE        the results of the last 12 hours, folded: ended tasks, finished approvals, the parts changed since the owner's review, the checks.
  //   History     (the last row) everything older: withdrawn and declined approvals, closed issues, the timeline of steps and pictures. Never another page ----------------
  var MEASUREMENTS=[], activityOpen=Object.create(null), SEEND = 0;
  try { SEEND = +localStorage.getItem('folding-board-seen-done') || 0; } catch (e) { /* this visit only */ }
  function activityIcon(key){return UIKit.icon(key==='hist'?'history':key,{class:'act-icon'});}          // (the kit's icons, ui-kit.js)
  var AGC = UIKit.icon('next', { class: 'agc' });          // (a group's open/closed chevron)
  function disclosure(key,label,body,cls,initial){
    return '<details class="'+cls+'" data-fold="'+esc(key)+'"'+((key in activityOpen?activityOpen[key]:initial)?' open':'')+'><summary>'+label+'</summary>'+body+'</details>';
  }
  document.addEventListener('click',function(e){var summary=e.target.closest('summary');var d=summary&&summary.parentNode;if(d && d.dataset.fold){activityOpen[d.dataset.fold]=!d.open;if(d.id==='ag-done'&&!d.open)seenDone();}});
  document.addEventListener('toggle', function (e) { if (e.target && e.target.id === 'ag-hist' && e.target.open) render(); }, true);          // (History opened: its timeline now)
  function seenDone() { SEEND = now(); try { localStorage.setItem('folding-board-seen-done', String(SEEND)); } catch (e) { /* this visit only */ } title(); }
  function groupHead(icon, label, n, id) { return activityIcon(icon) + '<strong>' + label + '</strong>' + '<span class="agn" id="' + id + '"' + (n ? '' : ' hidden') + '>' + n + '</span>' + AGC; }
  function group(id, key, head, body, initial) { return '<details class="ag ' + id + '" id="' + id + '" data-fold="' + key + '"' + ((key in activityOpen ? activityOpen[key] : initial) ? ' open' : '') + '><summary>' + head + '</summary>' + body + '</details>'; }
  function actSkeleton(el) {                                           // built once: approvals.js, questions.js and review8.js keep their own slots in it
    if ($('ag-run') && el.contains($('ag-run')) && $('approvals') && el.contains($('approvals'))) return;
    var A = $('approvals');
    if (!A) { A = document.createElement('section'); A.id = 'approvals'; A.className = 'apv'; A.setAttribute('aria-label', 'Needs you'); }
    A.classList.add('ag', 'ag-need');
    if (!A.querySelector(':scope > #needs-questions')) A.innerHTML = '<div class="apv-top"></div><div id="needs-questions" hidden></div><div class="apv-body"></div>';
    if (!A.querySelector(':scope > #need-more')) A.insertAdjacentHTML('beforeend', '<div id="need-more"></div>' + group('need-iss', 'g-iss', activityIcon('issue') + '<strong>Issues</strong><span class="agn" id="need-iss-n" hidden></span>' + AGC, '<div id="need-issues"></div>', false) +
      '<p class="ag0" id="need-none" hidden>Nothing waits for you.</p>');          // (round 2: an empty NEEDS YOU says so)
    var needs = $('activity-needs') || document.createElement('section'); needs.id = 'activity-needs'; needs.setAttribute('aria-label', 'Engineering issues'); needs.hidden = false; $('need-iss').appendChild(needs);          // (the issues to review: one folded row when there are many)
    el.innerHTML = '<div id="act-now" hidden></div>' +
      group('ag-run', 'g-run', groupHead('work', 'Running', 0, 'ag-run-n'), '<div id="ag-run-b"></div><div id="apv-run" class="apv-slot"></div>', true) +
      group('ag-done', 'g-done', groupHead('done', 'Done', 0, 'ag-done-n'), '<div id="ag-done-b"></div><div id="apv-done" class="apv-slot"></div>', false) +
      group('ag-hist', 'g-hist', groupHead('hist', 'History', 0, 'ag-hist-n'), '<div id="apv-old" class="apv-slot"></div><div id="ag-hist-b"></div><div id="act-feed"></div>', false);
    el.insertBefore(A, el.firstChild); FEEDH = '';
    if (!A.querySelector('.apv-top').innerHTML) A.querySelector('.apv-top').innerHTML = '<header class="apv-h">' + activityIcon('need') + '<strong>NEEDS YOU</strong></header>';
    if (window.BoardApprovals && BoardApprovals.refresh) BoardApprovals.refresh();
    V.activityNeeds();
  }
  function setHTML(id, h) { var x = $(id); if (x && x._h !== h) { var f = x.contains(document.activeElement) && document.activeElement.closest('[data-fold]'), key = f && f.dataset.fold; x.innerHTML = h; x._h = h; if (key) { var s = x.querySelector('[data-fold="' + key + '"] > summary'); if (s) s.focus({ preventScroll: true }); } } }
  // (13 Dec, NEXT 5.8) RUNNING's and DONE's rows are kept by their key (a task's id) and changed in place: written anew from HTML on every tasks update (a
  // running task's 'now' changes every few seconds), the row under a press was replaced before its release and the click was lost. A row's words, ring and
  // attributes change in place (the same elements where the tags match); while a press is down on a row, that row and the order of the rows stay as they
  // are (a new row would push it from under the pointer): they are brought up to date once the press ends, after its click
  var RTPL = document.createElement('template'), PRESS = null;
  function rowEl(h) {                                                 // one row's element from its HTML (a row is one element)
    RTPL.innerHTML = h; var f = RTPL.content, e = f.firstElementChild;
    if (!e || f.childNodes.length !== 1) { e = document.createElement('div'); e.style.display = 'contents'; e.appendChild(f); }
    return e;
  }
  function morph(a, b) {                                              // a live element made like b in place: its attributes, its words, each child kept where its tag matches
    var i, n, x, y, A = a.childNodes, B = [].slice.call(b.childNodes);
    for (i = a.attributes.length - 1; i >= 0; i--) { n = a.attributes[i].name; if (!b.hasAttribute(n)) a.removeAttribute(n); }
    for (i = 0; i < b.attributes.length; i++) { n = b.attributes[i]; if (a.getAttribute(n.name) !== n.value) a.setAttribute(n.name, n.value); }
    for (i = 0; i < B.length; i++) {
      x = A[i]; y = B[i];
      if (x && x.nodeType === y.nodeType && x.nodeName === y.nodeName) { if (y.nodeType === 1) morph(x, y); else if (x.nodeValue !== y.nodeValue) x.nodeValue = y.nodeValue; }
      else if (x) a.replaceChild(y, x); else a.appendChild(y);
    }
    while (A.length > B.length) a.removeChild(a.lastChild);
  }
  function setRows(id, rows) {                                        // rows: [{k: its key, h: its HTML}], in order
    var x = $(id); if (!x) return;
    var sig = rows.map(function (r) { return r.k + '\n' + r.h; }).join('\n\n'); if (x._h === sig) return;
    var held = PRESS && PRESS.box === x && Date.now() - PRESS.t < 8000 ? PRESS : null, wait = false, have = {}, seen = {};
    var f = x.contains(document.activeElement) && document.activeElement.closest('[data-fold]'), key = f && f.dataset.fold;
    [].forEach.call(x.children, function (e) { if (e._k != null) have[e._k] = e; });
    var L = rows.map(function (r) {
      var e = seen[r.k] ? null : have[r.k]; seen[r.k] = 1;
      if (e && e._rh === r.h) return e;
      if (e && held && e === held.row) { wait = true; return e; }          // (the row under the press: as it is until the press ends)
      var n = rowEl(r.h);
      if (e && e.nodeName === n.nodeName) morph(e, n); else e = n;
      e._k = r.k; e._rh = r.h; return e;
    });
    if (held && (wait || x.children.length !== L.length || L.some(function (e, i) { return x.children[i] !== e; }))) { held.later = true; x._h = ''; return; }          // (no row comes, goes or moves under a press)
    [].slice.call(x.children).forEach(function (e) { if (L.indexOf(e) < 0) x.removeChild(e); });          // (the rows gone first: a row is moved only when the order changed)
    L.forEach(function (e, i) { if (x.children[i] !== e) x.insertBefore(e, x.children[i] || null); });
    x._h = sig;
    if (key && !x.contains(document.activeElement)) { var s = x.querySelector('[data-fold="' + key + '"] > summary'); if (s) s.focus({ preventScroll: true }); }
  }
  document.addEventListener('pointerdown', function (e) { var r = e.button === 0 && e.target.closest && e.target.closest('#ag-run-b > *, #ag-done-b > *'); PRESS = r ? { row: r, box: r.parentNode, t: Date.now() } : null; }, true);
  function pressEnd() { var p = PRESS; PRESS = null; if (p && p.later) setTimeout(render, 0); }          // (after the click itself)
  document.addEventListener('pointerup', pressEnd, true); document.addEventListener('pointercancel', pressEnd, true); window.addEventListener('blur', pressEnd);
  function setN(id, n) { var x = $(id); if (x) { x.textContent = n; x.hidden = !n; } }
  function actRender(el) {
    var sc = el.scrollTop; actSkeleton(el);
    var a = $('act-now'), issue = OPEN && ISSUES[OPEN] ? ISSUES[OPEN] : null;
    el.classList.toggle('one', !!(issue || NEWF));                     // (an issue opened, or a new issue's form: alone, with its way back)
    if (issue || NEWF) { var keep = typed(); a.innerHTML = issue ? issueHTML(issue) : newFormHTML(); a.hidden = false; typed(keep); el.scrollTop = sc; return; }
    if (!a.hidden) { a.hidden = true; a.innerHTML = ''; }
    var R1 = runningHTML(), D1 = doneHTML(), M1 = needMoreHTML(), I1 = needIssuesHTML(), H1 = histHTML(), A = window.BoardApprovals ? BoardApprovals.counts() : { run: 0, done: 0, old: 0 };
    setHTML('need-more', M1.h); setHTML('need-issues', I1.h); setRows('ag-run-b', R1.rows); setRows('ag-done-b', D1.rows); setHTML('ag-hist-b', H1.h);
    var ni = $('need-iss'), nn = I1.n + engIssues(); setN('need-iss-n', nn); ni.hidden = !nn; if (!('g-iss' in activityOpen) && ni.open !== nn <= 3) ni.open = nn <= 3;          // (a few: open; many: one row)
    setN('ag-run-n', R1.n + A.run); setN('ag-done-n', D1.n + A.done);
    var nq = $('needs-questions'), z = $('need-none'), anyNeed = !!(A.need || (nq && !nq.hidden && nq.children.length) || M1.n || nn);
    if (z) z.hidden = true;          // (11 Dec: no 'Nothing waits for you' line; the row of icons says 0)
    var ap = $('approvals'); if (ap) ap.hidden = !anyNeed;          // (an empty NEEDS YOU shows nothing at all)
    DONEN = D1.n + A.done; title();
    var hist = $('ag-hist');
    if (hist && hist.open) { var h = feedHTML(); if (h !== FEEDH) { FEEDH = h; $('act-feed').innerHTML = h; } } else if (FEEDH) { FEEDH = ''; $('act-feed').innerHTML = ''; }
    el.scrollTop = sc;
  }
  function taskRow(t, done) {                                         // one task: its ring, what is being done, what happens now, its tab
    var m = taskModel(t.id), tab = t.builder ? 'BUILDER' : (TABN[t.ws] || '').toUpperCase(), pct = m.prog != null ? Math.round(m.prog * 100) + '%' : '';
    var quiet = !done && (t.paused || t.idle);          // (20 Dec) paused or idle: grey, said first
    return '<button type="button" class="atk' + (done ? ' done' : '') + (quiet ? ' paused' : '') + '" data-task="' + esc(t.id) + '" title="' + esc(t.title + (t.now ? ' · ' + t.now : '')) + '">' +
      '<span class="rg wmb ' + m.col + (m.auto ? ' spin' : '') + '">' + (done ? '<b>' + (t.state === 'done' ? '✓' : '✕') + '</b>' : ringSVG(m, 8)) + '</span>' +
      '<span class="atk-t"><b>' + esc(t.title) + '</b><small>' + esc((quiet ? (t.paused ? 'PAUSED · ' : 'IDLE · ') : '') + (done ?t.result || t.now || t.state : t.now || STATEW[t.state] || '')) + '</small></span>' +
      '<span class="atk-w">' + (pct ? '<i>' + pct + '</i>' : '') + (tab ? '<em' + (t.builder ? ' class="bld"' : '') + '>' + esc(tab) + '</em>' : '') + (done ? '<time>' + hhmm(t.ended || t.updated) + '</time>' : '') + '</span></button>';
  }
  var STATEW = { queued: 'queued', working: 'working', testing: 'testing', blocked: 'blocked', done: 'done', failed: 'failed' }, TABO = ['design', 'analysis', 'manufacturing', 'assembly'];          // (11 Dec) the rail's order
  function runningHTML() {                                            // RUNNING: the tasks (the circles' rows), the open issues, the coordinator's plan; (13 Dec, NEXT 5.8) each row with its key
    // (20 Dec) a task waiting on the owner is in NEEDS YOU; a paused or idle one stays here, grey and last, and is not counted
    var L = taskLive().filter(function (t) { return t.state !== 'blocked'; }).sort(function (a, b) { var q = (taskRuns(a) ? 0 : 1) - (taskRuns(b) ? 0 : 1), x = a.builder ? 9 : TABO.indexOf(a.ws), y = b.builder ? 9 : TABO.indexOf(b.ws); return q || x - y || (b.since || 0) - (a.since || 0); }),
      R = L.map(function (t) { return { k: 't:' + t.id, h: taskRow(t) }; }), n = L.filter(taskRuns).length;
    Object.keys(ISSUES).forEach(function (id) { var q = ISSUES[id], T = q.topic; if (T.approved !== null && ['open', 'reopened', 'in progress'].indexOf(T.status) >= 0) { R.push({ k: 'i:' + id, h: issueCard(q, 'work') }); n++; } });
    var P = (PLAN && PLAN.steps) || [], S = P.filter(function (x) { return x.state === 'running' || x.state === 'next'; });
    if (S.length) R.push({ k: 'plan', h: disclosure('plan', activityIcon('work') + '<strong>' + esc((PLAN && PLAN.title) || 'Plan') + '</strong><span class="agn">' + S.length + '</span>', planHTML(), 'compact-job plan-row', false) });
    return { rows: R.length ? R : [{ k: 'none', h: '<p class="ag0">Nothing runs.</p>' }], n: n };
  }
  function doneHTML() {                                               // DONE: the results of the last 12 hours, newest first; the changed parts; the checks; (13 Dec, NEXT 5.8) each row with its key
    var t = now(), L = TASKS.filter(function (k) { return !taskOpen(k) && t - (k.ended || k.updated || 0) < 12 * 3600 && (!project || k.revision == null || k.revision === project.revision); })
      .sort(function (a, b) { return (b.ended || b.updated || 0) - (a.ended || a.updated || 0); }).slice(0, 40);
    var R = L.map(function (k) { var jb = project && (k.jobs || []).length ? REGJ.filter(function (j) { return j.id === k.jobs[0]; })[0] : null; return jb && jb.geometryCheck ? { k: 'j:' + jb.id, h: regCard(jb, 'done') } : { k: 't:' + k.id, h: taskRow(k, true) }; });
    var c = changedHTML(), ck = checksHTML(), nd = ((PLAN && PLAN.steps) || []).filter(function (x) { return x.state === 'done'; }).length;
    if (c) R.push({ k: 'changed', h: c });
    if (nd) R.push({ k: 'plan', h: '<p class="ag0">' + nd + ' plan step' + (nd > 1 ? 's' : '') + ' done</p>' });
    if (ck) R.push({ k: 'checks', h: ck });
    return { rows: R.length ? R : [{ k: 'none', h: '<p class="ag0">Nothing finished in the last 12 hours.</p>' }], n: L.length + (c ? 1 : 0) };
  }
  // (12 Dec) a restart after a code merge is the user's click, when it suits them: the code under the running server changed since it started
  // (serve.py CodeWatch): ONE item, 'The builder was updated' with RESTART, acted on here. The server runs again, the page waits for it and
  // reloads; it never restarts by itself. While a stress run runs, or the console with old code answers, RESTART waits and the item says why.
  // A new build of the page alone keeps its RELOAD. (13 Dec) restart.js, at the mark below: the one copy, the Projects page shows the same item.
/* shared-restart */
  var SRV = serverRestart(scopedHeaders, function () { return { project: project ? pid : null }; }, soon,
    function () { if (!NEWPAGE) { NEWPAGE = true; soon(); } });          // (restarted from another tab: this page offers its RELOAD)
  function needMore() {                                               // NEEDS YOU beyond approvals and questions: sessions waiting in VS Code or failing, blocked plan steps, measurements
    var out = [], P = (PLAN && PLAN.steps) || [];
    if (SRV.stale) out.push(SRV.item());
    else if (NEWPAGE) out.push('<div class="bc need"><div class="bt">A new build of this page is ready</div><div class="qa"><button class="btn prim" type="button" data-act="reload">RELOAD</button></div></div>');
    if (!window.BoardQuestions) MEASUREMENTS.forEach(function (q) { out.push('<button type="button" class="measurement-link" data-measure-project="' + esc(pid) + '" data-measure-id="' + esc(q.id) + '">' + activityIcon('measure') + '<span><small>Measurement requested</small><strong>' + esc(q.title) + '</strong></span><i aria-hidden="true">→</i></button>'); });
    agents().forEach(function (a) {
      if (a.s !== 'need' && a.s !== 'f2' && a.s !== 'f3') return;
      var k = TASKS.filter(function (t) { return taskOpen(t) && (t.by || []).some(function (b) { return b.sid && b.sid === a.sid; }); })[0];
      out.push('<div class="bc need"><div class="bk"><span>' + (a.s === 'need' ? 'WAITING FOR YOUR OK IN VS CODE' : 'FAILING ' + a.f + ' TIMES IN A ROW') + '</span><time>' + hhmm(a.last.t) + '</time></div><div class="bt">' + esc(k ? k.title : 'A session') + '</div><div class="ba">' + esc(String(a.plain || a.d.text || '').replace(/^Bash: /, '').slice(0, 160)) + '</div></div>');
    });
    P.forEach(function (x) { if (x.state === 'blocked') out.push(planCard(x, 'need')); });
    taskLive().forEach(function (t) { if (t.state === 'blocked') out.push(taskRow(t)); });          // (20 Dec) a task waiting on the owner: its row, its line says what for
    return out;
  }
  function needMoreHTML() { var L = needMore(); return { h: L.join(''), n: L.length }; }
  function needIssues() { return Object.keys(ISSUES).map(function (id) { return ISSUES[id]; }).filter(function (q) { var T = q.topic; return (T.approved === null && T.status !== 'closed') || T.status === 'ready for review'; }); }
  function needIssuesHTML() {                                         // the agents' issues waiting for APPROVE or a review (the engineering issues follow, in #activity-needs)
    var L = needIssues(); return { h: L.map(function (q) { return issueCard(q, 'need'); }).join(''), n: L.length };
  }
  function histHTML() {                                               // History: the closed issues (the timeline and the older approvals follow)
    var L = Object.keys(ISSUES).map(function (id) { return ISSUES[id]; }).filter(function (q) { return q.topic.status === 'closed'; });
    return { h: L.map(function (q) { return issueCard(q, 'done'); }).join(''), n: L.length };
  }
  // (12 Dec, demo audit MF12) one count per item: a number question that NEEDS YOU counts as a question (questions.js: a measurement card, or an open item of an
  // open batch) is also the BOM task 'Provide measurement' (bom_tasks.py). Activity shows and counts it once, as the question: its issue row is hidden here (it
  // stays in the list; the BOM tab keeps it). An answered one stays hidden until the list drops it, so nothing flashes; an ASSUMED one, or one left open in a
  // batch already sent, is no longer counted as a question, so its issue row shows and counts it. (16 Dec) Except one the owner skipped or answered in
  // words (the questions' pop-up): that was their answer, so its row stays hidden here too (the BOM tab keeps it) and NEEDS YOU does not ask it again.
  var ASKED = {};
  // (only the owner's Skip sets skipped and only their words set note; both stay when the agent later records a value, which is then by the agent)
  function ownerSaid(x) { var a = x && x.assumed; return !!a && (a.skipped === true || !!a.note); }
  function askedHere() {
    var A = window.BoardApprovals ? BoardApprovals.state() : null, qs = A && A.questions, wait = {}; if (!qs) return ASKED;
    (qs.legacy || []).forEach(function (q) { wait[q.id] = 1; });          // (the same set as project_questions' counts.waiting)
    (qs.batches || []).forEach(function (b) { if (b.state === 'open') (b.items || []).forEach(function (x) { if (x.state === 'open') wait[x.id] = 1; }); });
    (qs.batches || []).forEach(function (b) { (b.items || []).forEach(function (x) { if (ownerSaid(x)) wait[x.id] = 1; }); });
    (qs.assumptions || []).forEach(function (x) { if (ownerSaid(x)) wait[x.id] = 1; });
    (qs.batches || []).forEach(function (b) { (b.items || []).forEach(function (x) { if (!wait[x.id] && x.state !== 'answered') delete ASKED[x.id]; }); });
    (qs.assumptions || []).forEach(function (x) { if (!wait[x.id]) delete ASKED[x.id]; });
    Object.keys(wait).forEach(function (id) { ASKED[id] = 1; });
    return ASKED;
  }
  function engIssues() {                                              // the engineering issues shown in NEEDS YOU (review8.js #activity-needs), each once
    var asked = askedHere(), n = 0;
    [].forEach.call(document.querySelectorAll('#activity-needs > details'), function (d) {
      var k = d.dataset.task || '', dup = k.indexOf('measurement-') === 0 && !!asked[k.slice(12)];
      if (d.hidden !== dup) d.hidden = dup; if (!dup) n++;
    });
    return n;
  }
  function newResults() {                                             // what DONE shows that finished since the owner last opened it: tasks and approvals
    var n = TASKS.filter(function (k) { return !taskOpen(k) && (k.ended || 0) > SEEND && now() - k.ended < 12 * 3600; }).length, A = window.BoardApprovals ? BoardApprovals.state() : null;
    ((A && A.items) || []).forEach(function (x) { if ((x.state === 'done' || x.state === 'failed') && (x.ended || x.updated || 0) > SEEND) n++; });
    return n;
  }
  function goGroup(k) {                                               // an icon in the header or on the folded strip: the panel opens at that group
    V.side.open(true, true); V.side.tab('activity'); phGo('activity');
    var g = k === 'run' ? $('ag-run') : (k === 'new' || k === 'done') ? $('ag-done') : k === 'hist' ? $('ag-hist') : k === 'issues' ? $('need-iss') : null, t = g || $('approvals');
    // (11 Dec) one icon, one group: only that group shows (the others stay hidden); a second click on the same icon closes ACTIVITY again
    var sel = (k === 'need' || k === 'issues') ? $('approvals') : g;
    if (V.side.modeNow && V.side.modeNow() === 'one' && sel && sel.classList.contains('act-sel')) { V.side.mode('closed'); return; }
    if (V.side.mode && sel) V.side.mode('one', sel);
    if (g && !g.open) { g.open = true; activityOpen[g.dataset.fold] = true; }
    if (k === 'new' || k === 'done') seenDone();
    render(); if (!t) return;
    var go = function () { var p = $('pane-activity'); if (p && !p.hidden && t.isConnected) p.scrollTop += t.getBoundingClientRect().top - p.getBoundingClientRect().top; };
    go(); setTimeout(go, 120);                                        // (round 2: at once, the layout read now; again once the panel has opened: never waiting for a frame that may not come)
  }
  let traceJob='', latestTrace='', lastSurfaceCheck='', traceLayer=null;
  function travelTrace(){
    if(!project || !REGJ)return null;
    const id=new URLSearchParams(location.hash.slice(1)).get('travelCheck');
    if(!id)return null;
    const entry=REGJ.find(item=>item.id===id && item.revision===project.revision);
    const check=entry?.geometryCheck;
    const row=check?.kind==='adjustment-travel' && check.stations.find(item=>item.pose===project.pose);
    return row?{id:entry.id,geometryCheck:{...row,revision:check.revision,kind:'service-motion'}}:null;
  }
  window.addEventListener('hashchange',()=>V?.redraw());
  let opticalProof=null,opticalLayer=null;
  function clearOptical(){opticalProof=null;opticalLayer?.remove();opticalLayer=null;V?.redraw();}
  function drawOptical(){
    if(!opticalProof)return;
    const t=opticalProof;
    if(t.revision!==project.revision){clearOptical();return;}
    if(t.pose!==project.pose || !['design','analysis'].includes(V.ws())){
      if(opticalLayer)opticalLayer.style.display='none';
      return;
    }
    const projected=[t.originMm,...t.targetCornersMm,...t.obstructions.map(h=>h.centerMm)].map(p=>V.toScreen(p));
    if(projected.some(p=>!p || !p.slice(0,2).every(Number.isFinite))){
      if(opticalLayer)opticalLayer.style.display='none';return;
    }
    const ns='http://www.w3.org/2000/svg';
    if(!opticalLayer){
      opticalLayer=document.createElementNS(ns,'svg');opticalLayer.id='project-optical-field';
      opticalLayer.setAttribute('aria-label',t.title+' · '+t.status);
      Object.assign(opticalLayer.style,{position:'absolute',inset:'0',width:'100%',height:'100%',pointerEvents:'none',zIndex:'3',overflow:'hidden'});
      const outline=document.createElementNS(ns,'path');outline.setAttribute('fill','none');outline.setAttribute('stroke','#bf540c');outline.setAttribute('stroke-width','2');
      const area=document.createElementNS(ns,'polygon');area.setAttribute('fill','rgba(240,118,39,.14)');
      opticalLayer.append(area,outline);
      for(const hit of t.obstructions){const marker=document.createElementNS(ns,'circle');marker.setAttribute('r','5');
        marker.setAttribute('stroke','#fff');marker.setAttribute('stroke-width','2');marker.setAttribute('fill','#b52d22');opticalLayer.append(marker);}
      $('view').append(opticalLayer);
    }
    const xy=p=>p[0].toFixed(2)+' '+p[1].toFixed(2),corner=projected.slice(1,5).map(xy);
    opticalLayer.style.display='';const [area,outline,...markers]=opticalLayer.children;
    area.setAttribute('points',corner.join(' '));
    outline.setAttribute('d','M'+corner.join('L')+'Z'+corner.map(c=>'M'+xy(projected[0])+'L'+c).join(''));
    markers.forEach((node,i)=>{node.setAttribute('cx',projected[5+i][0]);node.setAttribute('cy',projected[5+i][1]);});
  }
  document.addEventListener('cad-show-geometry-check',event=>{
    clearOptical();const t=event.detail;
    if(t?.kind!=='field-of-view' || t.revision!==project?.revision || !V || !project.poses.includes(t.pose))return;
    opticalProof=t;if(project.pose!==t.pose)V.openProjectPosition(t.revision,t.pose);V.redraw();
  });
  document.addEventListener('cad-hide-geometry-check',clearOptical);
  function canShowTrace(j){
    const t=j?.geometryCheck;
    return !!(project && t && t.kind!=='support-stability' && t.revision===project.revision && t.pose===project.pose && (t.pointsMm?.length===2 || (t.kind==='load-case' && t.applied?.length)));
  }
  function forceTrace(){
    const job=REGJ.find(j=>j.id===traceJob);
    return canShowTrace(job) && job.geometryCheck.kind==='load-case'?job.geometryCheck:null;
  }
  function toggleMeasuredPoints(id){
    const address=new URL(location.href),hash=new URLSearchParams(location.hash.slice(1));
    if(hash.has('travelCheck')){
      hash.delete('travelCheck');address.hash=hash.toString();history.replaceState(null,'',address);
    }
    const job=REGJ.find(j=>j.id===id);
    if(job?.geometryCheck?.kind==='field-of-view'){
      if(opticalProof===job.geometryCheck){clearOptical();return;}
      if(!['design','analysis'].includes(V.ws()))V.setWs('design');
      document.dispatchEvent(new CustomEvent('cad-show-geometry-check',{detail:job.geometryCheck}));return;
    }
    const changeView=V.ws?.()==='assembly' || (job?.geometryCheck?.kind==='load-case' && V.ws?.()!=='design');
    if(changeView)V.setWs('design');
    traceJob=changeView || traceJob!==id?id:'';
    V.redraw();
  }
  function geometryTrace(){
    if(!V || !project)return;
    const job=travelTrace() || REGJ.find(j=>j.id===traceJob);
    if(V.ws?.()==='assembly' || !canShowTrace(job) || job.geometryCheck.kind==='load-case'){
      if(traceLayer)traceLayer.style.display='none';
      return;
    }
    const t=job.geometryCheck, screen=(t.pathMm || t.pointsMm).map(p=>V.toScreen(p));
    if(!screen.every(p=>p && p.slice(0,2).every(Number.isFinite))){
      if(traceLayer)traceLayer.style.display='none';
      return;
    }
    const ns='http://www.w3.org/2000/svg';
    if(!traceLayer){
      traceLayer=document.createElementNS(ns,'svg');traceLayer.id='project-geometry-check';
      traceLayer.setAttribute('aria-label','Measured points in the saved CAD pose');
      Object.assign(traceLayer.style,{position:'absolute',inset:'0',width:'100%',height:'100%',pointerEvents:'none',zIndex:'3',overflow:'hidden'});
      for(const tag of ['polyline','circle','circle','text']){
        const el=document.createElementNS(ns,tag);traceLayer.append(el);
        el.setAttribute('stroke','#ef702b');el.setAttribute('stroke-width','2');
        if(tag==='polyline')el.setAttribute('fill','none');
        if(tag==='circle'){el.setAttribute('r','5');el.setAttribute('fill','white');}
        if(tag==='text'){el.setAttribute('text-anchor','middle');el.setAttribute('stroke','white');el.setAttribute('stroke-width','3');el.setAttribute('paint-order','stroke');el.setAttribute('fill','#56270c');}
      }
      $('view').append(traceLayer);
    }
    traceLayer.hidden=false;traceLayer.style.display='';
    const a=screen[0],b=screen[screen.length-1],[line,at,bt,label]=traceLayer.children;
    line.setAttribute('points',screen.map(p=>p.slice(0,2).join(',')).join(' '));
    for(const [circle,pos] of [[at,a],[bt,b]]){circle.setAttribute('cx',pos[0]);circle.setAttribute('cy',pos[1]);}
    label.setAttribute('x',(a[0]+b[0])/2);label.setAttribute('y',(a[1]+b[1])/2-9);
    if(t.kind==='surface-clearance'){
      label.textContent=t.overlapMm3>0 ? t.overlapMm3.toFixed(3)+' mm³ interference' :
        t.distanceMm.toFixed(3)+' mm gap · '+t.minimumMm+' mm required';
    }else if(t.kind==='service-motion')label.textContent=t.distanceMm.toFixed(2)+' mm stroke · '+t.status;
    else label.textContent=t.distanceMm.toFixed(2)+' mm';
  }
  function regCard(jb, lane) {                                        // a registry job: its kind, title, newest step (its result once ended), n of N, its parts
    var pr = jb.progress || {}, bad = jb.state === 'failed' || jb.state === 'stopped', K = { agent: 'AGENT', script: 'SCRIPT', stress: 'STRESS RUN', check: 'CHECK ROUND' }[jb.kind] || 'JOB', tt = jb.ended || jb.updated || jb.created;
    var tx = lane === 'done' && jb.result ? jb.result : jb.step, half = ((jb.tags || {}).half || []).join(', ');
    var label='<strong>'+esc(jb.title)+'</strong><small>'+esc(bad?jb.state:pr.N?(pr.n||0)+' / '+pr.N:K.toLowerCase())+'</small>';
    var body='<div class="ba">'+esc(tx||jb.state)+(half?' · '+esc(half):'')+'</div>'+chips(((jb.tags||{}).parts||[]).filter(V.known),5);
    const checkedPose=jb.geometryCheck?.pose;
    const resultType={'support-stability':['check','Open geometric check'],'field-of-view':['check','Open geometric check'],
      'calculation':['calc','Open calculation'],'load-case':['load','Open saved load case']}[jb.geometryCheck?.kind];
    if(project && resultType && jb.state==='done'){
      const address=new URL(base,location.origin);address.searchParams.set('rev',jb.revision);
      if(checkedPose && checkedPose!=='riding')address.searchParams.set('pose',checkedPose);
      address.hash=new URLSearchParams({ws:'analysis',[resultType[0]]:jb.id});
      body+='<a href="'+esc(address.href)+'">'+resultType[1]+'</a>';
      if(jb.geometryCheck.kind==='load-case' && canShowTrace(jb))body+='<button type="button" class="btn" data-check="'+esc(jb.id)+'">Show applied forces</button>';
      if(jb.geometryCheck.kind==='field-of-view' && jb.revision===project.revision && checkedPose===project.pose)
        body+='<button type="button" class="btn" data-check="'+esc(jb.id)+'">Show field of view</button>';
    }else if(project && jb.revision!=null && (jb.revision!==project.revision || (checkedPose && checkedPose!==project.pose))){
      const query=new URLSearchParams({rev:jb.revision});
      if(checkedPose && checkedPose!=='riding')query.set('pose',checkedPose);
      const text=jb.revision===project.revision?'Open checked position':'Open revision '+jb.revision;
      body='<div class="ba">'+esc(tx||jb.state)+'</div><a href="'+base+'?'+esc(query.toString())+'">'+esc(text)+'</a>';
    }else if(canShowTrace(jb)){
      const text=jb.geometryCheck.kind==='load-case'?'Show applied forces':jb.geometryCheck.kind==='service-motion'?'Show travel':'Show measured points';
      body+='<button type="button" class="btn" data-check="'+esc(jb.id)+'">'+text+'</button>';
    }
    const check=jb.geometryCheck;
    if(check?.kind==='adjustment-travel'){
      body+='<table class="mt"><thead><tr><th>From</th><th>To</th><th>Travel</th></tr></thead><tbody>';
      for(const row of check.stations){
        const address=new URL(base,location.origin);address.searchParams.set('rev',check.revision);
        if(row.pose!=='riding')address.searchParams.set('pose',row.pose);
        address.hash=new URLSearchParams({ws:'design',travelCheck:jb.id});
        body+='<tr><td>'+esc(row.fromLabel)+'</td><td>'+esc(row.toLabel)+'</td><td><a href="'+esc(address.href)+'">'+esc(row.distanceMm.toFixed(1)+' mm · '+row.status)+'</a></td></tr>';
      }
      body+='</tbody></table>';
    }
    if(check?.kind==='calculation'){
      body+='<code>'+esc(check.expression)+'</code><table class="mt"><thead><tr><th>Input</th><th>Value</th><th>Source</th></tr></thead><tbody>';
      for(const row of check.inputs)body+='<tr><td>'+esc(row.name)+'</td><td>'+esc(row.value)+' '+esc(row.unit)+'</td><td>'+esc(row.basis || (row.study?[row.part,row.metric,'solver']: [row.part,row.feature,row.parameter]).join(' / '))+'</td></tr>';
      body+='</tbody></table>';
    }
    if(check?.kind==='load-case'){
      const vector=v=>v.map(n=>Number(n.toPrecision(4))).join(', ');
      body+='<div class="ba">Force ['+esc(vector(check.resultantN))+'] N · Moment ['+esc(vector(check.momentNm))+'] N·m about ['+esc(vector(check.aboutMm))+'] mm</div>';
    }
    return disclosure('job-'+jb.id,label,body,'bc compact-job'+(bad?' bad':''),false);
  }
  function planCard(x, lane) {
    return disclosure('plan-'+x.title,'<strong>'+esc(x.title)+'</strong>','<div class="ba">'+esc([x.note,x.who,x.eta].filter(Boolean).join(' · ') || x.state)+'</div>','bc compact-job',false);
  }
  function fade(t) { var age = now() - t; return Math.max(0.35, 1 - Math.max(0, age - 7200) / 21600).toFixed(2); }          // (History: full for 2 hours, then fading for 6)
  function issueCard(q, lane) {
    var T = q.topic, x = T.status, qb = function (a, l, pr) { return '<button class="btn' + (pr ? ' prim' : '') + '" type="button" data-qa="' + a + '" data-id="' + q.id + '">' + l + '</button>'; };
    var qa = T.approved === null && x !== 'closed' ? qb('approve', 'APPROVE', 1) + qb('close', 'CLOSE') : x === 'ready for review' ? qb('close', 'APPROVE &amp; CLOSE', 1) : x !== 'closed' ? qb('close', 'CLOSE') : '';
    return '<div class="bc iss' + (lane === 'need' ? ' need' : '') + '" data-issue="' + q.id + '" style="opacity:' + (lane === 'done' ? fade(iso2t(T.modified_date)) : 1) + '"><div class="bk"><span>ISSUE #' + (+q.id) + ' · ' + esc(String(x).toUpperCase()) + '</span><time>' + hhmm(iso2t(T.modified_date)) + '</time></div>' +
      '<div class="bt">' + esc(T.title) + '</div>' + (q.snapshot ? '<img alt="" loading="lazy" src="' + workBase + 'issues/' + q.id + '/' + q.snapshot + '">' : '') + chips(q.components.selection || [], 4) + (qa ? '<div class="qa">' + qa + '</div>' : '') + '</div>';
  }
  function evHTML(e, g) {                                             // g: a run of steps by one worker, shown as its newest ({n, f: failed, parts})
    var more = g && g.n > 1 ? ' <span class="muted small">+' + (g.n - 1) + ' step' + (g.n > 2 ? 's' : '') + '</span>' + (g.f ? ' <span class="small" style="color:var(--bad)">' + g.f + ' failed</span>' : '') : '';
    return '<div class="ev"><time>' + hhmm(e.t, true) + '</time><div><span class="who">' + who(e) + '</span>' + (e.stage ? '<span class="stg">' + esc(e.stage) + '</span>' : '') +
      '<div>' + esc(e.text) + more + '</div>' + chips(g ? g.parts : e.parts, 6) + '</div></div>';
  }
  function checksHTML() {
    var h = '';
    if(project){
      const checks=REGJ.filter(j=>j.revision===project.revision && (j.kind==='stress'||j.kind==='check'));
      if(!checks.length)return '';
      const latest=checks[0];
      return '<p class="small" title="'+esc(latest.result || latest.title)+'">'+esc(latest.title)+' · '+esc(latest.state)+' <span class="muted">r'+esc(project.revision)+' · '+hhmm(latest.updated)+'</span></p>';
    }
    var ck = CHECKED && DESIGN && CHECKED.design === DESIGN ? CHECKED : null;          // the checks count only for the design they ran on (an edit by any tool changes it)
    h += '<p class="small" style="margin-top:8px" title="design ' + esc(DESIGN) + '">CHECKS ' + (!DESIGN ? '<span class="muted">no design fingerprint</span>' : ck ? (ck.failed ? '<b style="color:var(--bad)">' + ck.failed + ' FAIL</b>' : '<b style="color:var(--ok)">PASS</b>') +
      ' <span class="muted">on this design · ' + hhmm(ck.t) + '</span>' : '<b style="color:var(--warn)">NOT RUN</b> <span class="muted">on this design</span>') + '</p>';
    return h;
  }
  function dur(s) { var m = Math.floor(s / 60); return m >= 60 ? Math.floor(m / 60) + ' h ' + (m % 60) + ' min' : m + ' min'; }
  var ST = { need: ['NEEDS YOU', 0], f3: ['FAILING', 1], f2: ['FAILING', 2], f1: ['FAILING', 3], work: ['WORKING', 4], done: ['DONE', 5], quiet: ['QUIET', 6] };          // (failing: red, orange, amber)
  function agents(win, all) {                                         // one row per session with an event in the last 30 minutes (win: seconds), its state from Claude Code's own hook events; all: the finished ones too
    var t0 = now() - (win || 1800), by = {}, L = [];
    EVENTS.forEach(function (e) { var k = e.sid || (e.kind === 'focus' ? focusSid(e) || 'a:' + e.actor : ''); if (k && e.actor !== 'dashboard' && e.actor !== 'owner') (by[k] = by[k] || []).push(e); });          // (a log.py focus: its agent's, else by its actor)
    Object.keys(by).forEach(function (sid) {
      var E = by[sid], last = E[E.length - 1], f = 0, i, d = last, parts = {}; if (last.t < t0) return;
      var lf = null; for (i = E.length - 1; i >= 0; i--) if (E[i].kind === 'focus') { lf = E[i]; break; }
      var fin = !!(lf && (lf.state === 'done' || +lf.progress >= 1) && last.t - lf.t < 120), prog = lf && lf.progress != null ? +lf.progress : null;
      if (!all && fin && now() - lf.t > 300) return;          // (a finished job: gone 5 minutes after it said so; the board keeps it in DONE)
      if (sid.slice(0, 2) === 'a:') { L.push({ sid: sid, name: agentName('', last.actor, ''), plain: last.text, s: last.parts ? 'work' : 'done', last: last, d: last, f: 0, parts: last.parts || [], fin: fin || !last.parts, prog: prog }); return; }
      for (i = E.length - 1; i >= 0; i--) { if (E[i].kind === 'start') continue; if (E[i].kind !== 'fail') break; f++; }          // failures in a row (a Bash start between two is no success)
      var s = last.kind === 'ask' ? 'need' : f > 8 ? 'f3' : f > 6 ? 'f2' : f > 3 ? 'f1' : last.kind === 'start' ? 'work' : last.kind === 'stop' || last.kind === 'end' ? 'done' : now() - last.t < 120 ? 'work' : 'quiet';
      if (!all && s === 'done' && now() - last.t > 300) return;
      if (s === 'done') for (i = E.length - 1; i >= 0; i--) if (E[i].kind !== 'stop' && E[i].kind !== 'end') { d = E[i]; break; }          // what it did last
      E.forEach(function (e) { if (e.t >= t0 && e.kind !== 'read' && e.parts) e.parts.forEach(function (q) { parts[q] = 1; }); });
      var wt = ''; E.forEach(function (e) { if (e.wt) wt = e.wt; });
      L.push({ sid: sid, name: agentName(sid, ACT[sid] || last.actor, wt), plain: plain(E), pz: pauseOf({ sid: sid }), s: s, last: last, d: d, f: f, parts: Object.keys(parts), fin: fin || s === 'done', prog: prog });
    });
    var once = {}; return L.sort(function (a, b) { return ST[a.s][1] - ST[b.s][1] || b.last.t - a.last.t; }).filter(function (a) { if (once[a.name]) return false; once[a.name] = 1; return true; });          // (one row per job)
  }
  function plain(E) {                                                 // one plain sentence: its latest focus (30 minutes), else its latest Bash description
    var i, t = now() - 1800;
    for (i = E.length - 1; i >= 0 && E[i].t > t; i--) if (E[i].kind === 'focus' && E[i].parts && E[i].parts.length && E[i].text) return E[i].text;
    for (i = E.length - 1; i >= 0; i--) if ((E[i].kind === 'run' || E[i].kind === 'start') && /^Bash: /.test(E[i].text || '')) return E[i].text.slice(6);
    return '';
  }
  function planHTML() {                                               // the coordinator's step list (log.py plan): running ●, next ○, blocked ✕; the done ones as a count ✓
    var A = (PLAN && PLAN.steps) || [], ic = { done: '✓', running: '●', next: '○', blocked: '✕' }, S = A.filter(function (x) { return x.state !== 'done'; }), nd = A.length - S.length;
    if (!A.length) return '';
    var h = '<div class="wh">' + esc((PLAN && PLAN.title) || 'PLAN') + '</div>';
    if (!S.length) return h + '<p class="muted small">All ' + nd + ' steps done.</p>';
    return h + '<ul class="plan">' + (nd ? '<li class="done"><i>✓</i><span><b>' + nd + ' done</b></span></li>' : '') + S.map(function (x) {
      return '<li class="' + esc(x.state) + '"><i>' + (ic[x.state] || '○') + '</i><span><b>' + esc(x.title) + '</b>' + (x.who || x.eta ? ' <small>' + esc([x.who, x.eta].filter(Boolean).join(' · ')) + '</small>' : '') + (x.note ? '<br><small>' + esc(x.note) + '</small>' : '') + '</span></li>';
    }).join('') + '</ul>';
  }
  function title() {                                                  // the tab says how many things wait for the owner; the header icons (and the folded strip) count what matters
    if (!NEEDI) return;          // (NEEDI: set once this file has run to it)
    var C = counts(), n = C.need + C.issues; PB = { need: C.need, iss: C.issues };          // (a new build of the page is in NEEDS YOU too)
    var w = V.ws && V.ws(), rb = w && document.querySelector('#rail [data-ws="' + w + '"]'), wn = rb ? rb.getAttribute('aria-label') : '';          // (12 Dec, coherence walk 10) the tab names its workspace, by the rail's name
    document.title = (n ? '(' + n + ') ' : '') + (wn ? wn + ' · ' : '') + TITLE; phBadges(); needIcons(C);
  }
  function counts() {                                                 // (10 Dec) needs you, issues, running, new results: the same numbers as the Activity groups
    var A = window.BoardApprovals ? BoardApprovals.state() : null, q = window.BoardQuestions && A ? BoardQuestions.waiting(A.questions) : 0, ac = window.BoardApprovals ? BoardApprovals.counts() : { run: 0 };
    var iss = Object.keys(ISSUES).filter(function (id) { var T = ISSUES[id].topic; return T.approved !== null && ['open', 'reopened', 'in progress'].indexOf(T.status) >= 0; }).length;
    return { need: (window.BoardApprovals ? BoardApprovals.pending() : 0) + q + needMore().length, issues: needIssues().length + engIssues(), run: taskLive().filter(taskRuns).length + ac.run + iss, 'new': newResults() };
  }
  // (10 Dec) what matters, as icons in the ACTIVITY header and stacked on the folded panel's strip: one per kind, with its count, only when there is one; a click
  // opens the panel at that group
  // (11 Dec) one row under the ACTIVITY title: needs you (a red '!' in a circle, 0 shown), running, done, history; a click opens that group
  var NEEDI = {
    need: ['need', 'needs you', 'need you'],          // (each: the kit's icon, ui-kit.js, and what it counts)
    run: ['work', 'task running', 'tasks running'],
    done: ['done', 'done', 'done'],
    hist: ['history', 'history', 'history']
  }, NEEDS = '', DONEN = null;
  function needIcons(C) {
    var box = $('sneeds'); if (!box) return;
    var N = { need: C.need + C.issues, run: C.run, done: DONEN == null ? C['new'] : DONEN, hist: null };
    var h = ['need', 'run', 'done', 'hist'].map(function (k) {
      var I = NEEDI[k], n = N[k], say = k === 'hist' ? 'History' : n + ' ' + (n === 1 ? I[1] : I[2]), zero = k === 'need' && !n;
      return '<button type="button" data-need="' + k + '" class="k-' + k + (zero ? ' zero' : '') + '" title="' + say + '" aria-label="' + say + '"' + (zero ? ' aria-disabled="true"' : '') + '>' + UIKit.icon(I[0]) + (n == null ? '' : (n > 99 ? '99+' : n)) + '</button>';
    }).join('');
    if (h === NEEDS) return; NEEDS = h; box.innerHTML = h; box.hidden = false;
  }
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('#sneeds [data-need]'); if (!b) return;
    e.preventDefault(); e.stopPropagation(); if (b.classList.contains('zero')) return;          // (0 needs you: nothing to open)
    goGroup(b.getAttribute('data-need'));
  }, true);
  document.addEventListener('board-needs', function () { title(); if (TAB === 'activity') render(); });          // (the engineering issues came: their count)

  // ---------------- what changed since the owner's review checkpoint (data/reviewed.json): listed in NOW, tinted in 3D ----------------
  function prints() { var P = {}; window.BOARD.parts.parts.forEach(function (q) { if (q.gh) P[q.id] = [q.gh, q.mass_g, q.cg]; }); return P; }
  function margin(id) {                                               // the part's least stress margin (safety ÷ what it needs) in the runs that count; null: no stress
    var n = id.split('@')[0], m = null;
    ['front', 'rear', 'plain'].forEach(function (k) { var r = R.runs[k], w = r && r.ok && r.rows && r.rows[n] && r.rows[n][0]; if (w && w[2]) m = Math.min(m == null ? Infinity : m, w[1] / w[2]); });
    return m;
  }
  function changes() {
    var P = prints(), O = (REVIEWED && REVIEWED.prints) || {}, L = [], tag = {};
    Object.keys(P).forEach(function (id) {
      var a = O[id], b = P[id]; if (a && a[0] === b[0]) return;
      var dm = a && a[1] != null && b[1] != null ? b[1] - a[1] : 0, dc = a && a[2] && b[2] ? Math.hypot(b[2][0] - a[2][0], b[2][1] - a[2][1], b[2][2] - a[2][2]) : 0;
      L.push({ id: id, massChange: dm, centerShift: dc, m: margin(id), w: !a ? 'new' : Math.abs(dm) < 0.05 && dc < 0.05 ? 'shape' : (dm < 0 ? '−' : '+') + Math.abs(dm).toFixed(Math.abs(dm) < 10 ? 1 : 0) + ' g · ' + dc.toFixed(1) + ' mm' });
    });
    L.sort(function (a, b) { return (a.m == null) - (b.m == null) || (a.m - b.m) || (a.id < b.id ? -1 : 1); });          // the least stress margin first
    L.forEach(function (c) { tag[c.id] = c.w; }); CHGT = tag;
    CHG = { list: L, gone: Object.keys(O).filter(function (id) { return !P[id]; }) };
    V.mark(CHGON ? Object.keys(tag) : []); V.changed(tag);
  }
  function changedHTML() {
    if (!CHG || !(CHG.list.length + CHG.gone.length)) return '';
    var L = CHG.list, t = REVIEWED && REVIEWED.t, d = new Date((t || 0) * 1000), on = SHOWCHG && V.isolated().length > 0;
    var count = L.length + CHG.gone.length;
    var heading = activityIcon('changes') + '<strong>Changed parts</strong><span>' + count + '</span>';
    var rows = L.map(function (part) {
      var name = '<button type="button" class="change-part" data-part="' + esc(part.id) + '">' + esc(V.label(part.id)) + '</button>';
      var status = part.w === 'new' ? 'Added' : part.w === 'shape' ? 'Shape changed' : '';
      var mass = part.massChange, shift = part.centerShift;
      var cells = status ? '<td colspan="2">' + status + '</td>' :
        '<td>' + (mass < 0 ? '−' : '+') + Math.abs(mass).toFixed(Math.abs(mass)<10 ? 1 : 0) + ' g</td><td>' + shift.toFixed(1) + ' mm</td>';
      return '<tr><th scope="row">' + name + '</th>' + cells + '</tr>';
    });
    CHG.gone.forEach(function (id) { rows.push('<tr><th scope="row">' + esc(V.label(id) || id) + '</th><td colspan="2">Removed</td></tr>'); });
    var since = t ? '<p class="muted small">Since your review on ' + esc(d.toLocaleDateString(undefined,{month:'short',day:'numeric'})) + ' · ' + hhmm(t).slice(-5) + '</p>' : '';
    var actions = '<div class="acts2"><button class="btn" type="button" data-act="chg-show" aria-pressed="' + on + '">' + (on ? 'Show all parts' : 'Show changes in 3D') + '</button><button class="btn" type="button" data-act="chg-ok">Mark reviewed</button></div>';
    var table = '<div class="changed-scroll" tabindex="0" role="region" aria-label="Changed parts"><table class="changed-parts"><thead><tr><th scope="col">Part</th><th scope="col">Mass change</th><th scope="col" title="Distance the centre of mass moved">Centre shift</th></tr></thead><tbody>' + rows.join('') + '</tbody></table></div>';
    return disclosure('geometry-changes',heading,since + table + actions,'lane geometry-changes',false);
  }
  function reviewed(first) {                                          // the checkpoint: this build's fingerprints become what the owner has seen
    post('/api/reviewed', { prints: prints(), first: !!first }).then(function (j) {
      REVIEWED = j; if (SHOWCHG) { SHOWCHG = false; V.isolate([]); } changes(); render();
    }).catch(function () { /* not saved: the list stays */ });
  }
  function post(url, body) {
    if(project && url.startsWith('/api/')){
      if(url==='/api/reviewed' || url==='/api/selection')body={...body,revision:project.revision};
      if(url==='/api/inbox')return sendProject(body.text,body.attachments);
      url=workBase+url.slice(5);
    }
    return fetch(url, { method: 'POST', headers: hdr(), body: JSON.stringify(body) })
      .then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error(j.reload ? 'reload the page (the server restarted)' : j.error || 'HTTP ' + r.status); return j; }); });
  }
  function hdr() { return { 'Content-Type': 'application/json', ...scopedHeaders() }; }
  function picked(id) {                                               // the part the owner has selected, the point clicked on it (mm, in its body's frame) and the view: for 'this part' (log.py sel)
    if (!INCARD) XOWN = null;                                         // (the owner picked or left a part: a card closing later leaves that view alone)
    if (!LIVE) return;
    var h = PTR && PTR.h && Date.now() - PTR.t < 400 ? PTR.h : null; if (PTR) PTR.h = null;
    post('/api/selection', { id: id, at: h && id && h.id === id ? r1(h.local) : null, vp: V.viewpoint() }).catch(function () { /* not live any more */ });
  }
  function proof(q) {                                                 // an agent's READY FOR REVIEW: were the checks run on exactly this design? (common.update_issue keeps the proof)
    if (q.topic.status !== 'ready for review') return '';
    var H = q.history || [], e = null; for (var i = H.length - 1; i >= 0 && !e; i--) if (H[i].status === 'ready for review') e = H[i];
    if (!e || e.author === 'owner') return '';
    var p = e.proof, c = !p ? ['warn', 'NOT CHECKED'] : p.design !== DESIGN ? ['warn', 'CHANGED SINCE'] : p.failed ? ['bad', p.failed + ' CHECKS FAIL'] : ['ok', 'CHECKED'];
    return ' <span class="stt" style="color:var(--' + c[0] + ')" title="' + esc(p ? 'checked on design ' + p.design + '; the board is now ' + DESIGN : 'marked ready without the checks') + '">' + c[1] + '</span>';
  }
  function issuesHTML() {
    if (NEWF) return newFormHTML();
    if (OPEN && ISSUES[OPEN]) return issueHTML(ISSUES[OPEN]);
    var h = '<div class="filters"><span class="seg">' + ['active', 'ready', 'closed', 'all'].map(function (f) { return '<button type="button" data-filter="' + f + '" aria-pressed="' + (FILTER === f) + '">' + { active: 'OPEN', ready: 'FOR REVIEW', closed: 'CLOSED', all: 'ALL' }[f] + '</button>'; }).join('') + '</span>' +
      '<button class="btn prim" type="button" data-act="new">NEW ISSUE</button></div><p class="small" id="is-err" style="color:var(--bad);margin:0"></p>';
    var L = Object.keys(ISSUES).map(function (i) { return ISSUES[i]; }).filter(function (q) { return !FILTERS[FILTER] || FILTERS[FILTER].indexOf(q.topic.status) >= 0; })
      .sort(function (a, b) { return iso2t(b.topic.modified_date) - iso2t(a.topic.modified_date); });
    if (!L.length) h += '<p class="muted small">' + (Object.keys(ISSUES).length ? 'None here.' : 'No issues yet. Draw on the view or the model (MARKUP), then NEW ISSUE.') + '</p>';
    L.forEach(function (q) {
      var p = q.components.selection || [], T = q.topic, qb = function (a, l, pr) { return '<button class="btn' + (pr ? ' prim' : '') + '" type="button" data-qa="' + a + '" data-id="' + q.id + '">' + l + '</button>'; };
      var qa = T.approved === null && T.status !== 'closed' ? qb('approve', 'APPROVE', 1) + qb('close', 'CLOSE') : T.status === 'ready for review' ? qb('close', 'APPROVE &amp; CLOSE', 1) : '';          // (6 Dec: on the phone, right on the card)
      h += '<div class="card" data-issue="' + q.id + '">' + (q.snapshot ? '<img alt="" src="' + workBase + 'issues/' + q.id + '/' + q.snapshot + '">' : '<div class="noimg"></div>') +
        '<div><b>#' + esc(+q.id) + ' ' + esc(q.topic.title) + '</b><small>' + stt(q.topic.status) + toApp(q) + proof(q) + older(q) + ' ' + esc(p.slice(0, 3).map(function (i) { return V.label(i); }).join(', ')) + (p.length > 3 ? ' +' + (p.length - 3) : '') + '</small>' +
        '<small>' + hhmm(iso2t(q.topic.modified_date)) + ' · ' + esc(q.topic.modified_author) + (q.comments.length ? ' · ' + q.comments.length + ' repl' + (q.comments.length > 1 ? 'ies' : 'y') : '') + '</small></div>' + (qa ? '<div class="qa">' + qa + '</div>' : '') + '</div>';
    });
    return h;
  }
  function issueHTML(q) {
    var T = q.topic, s = T.status, h = '<button class="btn" type="button" data-act="back">‹ BOARD</button>';
    h += '<div class="iss"><h3>#' + esc(+q.id) + ' ' + esc(T.title) + '</h3><p class="small">' + stt(s) + toApp(q) + proof(q) + older(q) + ' <span class="muted">opened ' + hhmm(iso2t(T.creation_date)) + ' by ' + esc(T.creation_author) + '</span></p>';
    if (q.work) h += '<p class="iw">FROM ' + esc(String(q.work.by || 'claude').toUpperCase()) + (q.work.sid && q.work.by !== 'console' ? ' · ' + esc(agentName(q.work.sid, 'claude', '')) : '') + (q.work.ask ? ' · <q>' + esc(q.work.ask) + '</q>' : '') + '</p>';
    if (q.snapshot) h += '<img class="shot" alt="Snapshot of the view" title="Show this view" data-act="restore" src="' + workBase + 'issues/' + q.id + '/' + q.snapshot + '">';
    if (T.description) h += '<p>' + esc(T.description).replace(/\n/g, '<br>') + '</p>';
    h += chips(q.components.selection, 12);
    h += '<div class="acts2">' + (T.approved === null && s !== 'closed' ? '<button class="btn prim" type="button" data-act="approve">APPROVE</button><button class="btn" type="button" data-status="closed" data-author="owner">CLOSE</button>' : '') + '<button class="btn" type="button" data-act="restore">SHOW ITS VIEW</button>';
    if (T.approved !== null && ['open', 'reopened', 'in progress'].indexOf(s) >= 0) h += '<button class="btn" type="button" data-status="ready for review" data-author="owner">READY FOR REVIEW</button>';
    if (s === 'ready for review') h += '<button class="btn prim" type="button" data-status="closed" data-author="owner">APPROVE &amp; CLOSE</button>';
    if (s === 'ready for review' || s === 'closed') h += '<button class="btn" type="button" data-status="reopened" data-author="owner">REOPEN</button>';
    h += '</div><p class="small" id="is-err" style="color:var(--bad)"></p>';
    q.comments.forEach(function (c) { h += '<div class="cm"><span class="who">' + esc(c.author) + '</span><time>' + hhmm(iso2t(c.date)) + '</time><div>' + esc(c.comment).replace(/\n/g, '<br>') + '</div>' + (c.snapshot ? '<img alt="" src="' + workBase + 'issues/' + q.id + '/' + esc(c.snapshot) + '">' : '') + '</div>'; });
    h += '<div class="form" style="margin-top:10px"><textarea id="rp-text" placeholder="Reply"></textarea><div class="acts2"><button class="btn prim" type="button" data-act="reply">REPLY</button><label class="small muted"><input type="checkbox" id="rp-snap"> with a snapshot of the view</label></div></div></div>';
    return h;
  }
  function newFormHTML() {
    var F = NEWF, m = F.markup, parts = F.parts;
    return '<div class="form"><div class="wh">New issue</div><input id="nf-title" placeholder="Title" maxlength="200"><textarea id="nf-text" placeholder="What is wrong, what to change"></textarea>' +
      '<img class="shot" alt="" src="' + F.snap + '" style="width:100%;border:1px solid var(--line);border-radius:2px">' +
      '<p class="small muted">' + esc(F.vp.view) + ' view · ' + m.strokes2d.length + ' on the view · ' + m.strokes3d.length + ' on the model</p>' + chips(parts, 12) +
      '<div class="acts2"><button class="btn prim" type="button" data-act="save">SAVE ISSUE</button><button class="btn" type="button" data-act="cancel">CANCEL</button></div><p class="small" id="nf-err" style="color:var(--bad)"></p></div>';
  }
  function toApp(q) { return q.topic.approved === null && q.topic.status !== 'closed' ? ' <span class="stt toapp" title="Opened by an agent from what you said: APPROVE or CLOSE it">TO APPROVE</span>' : ''; }
  function older(q) { var d = q.viewpoint && q.viewpoint.design; return d && R.design && d !== R.design ? ' <span class="stt" style="color:var(--muted)" title="Drawn on design ' + esc(d) + '; the board is now ' + esc(R.design) + '">older design</span>' : ''; }
  // ---------------- LIVE: the pictures the agents make, newest first (serve.py watches their folders: data/watch.json) ----------------
  function ingestImg(L) {
    var n = 0;
    L.forEach(function (e) { if (!e || !e.img) return; var k = e.file + '|' + e.img.m; if (IMGSEEN[k]) return; IMGSEEN[k] = 1; IMAGES.push(e); n++; });
    if (IMAGES.length > 400) IMAGES = IMAGES.slice(-300);
    return n;
  }
  function tabDot() { var b = document.querySelector('#stabs [data-t="activity"]'); if (b) b.classList.toggle('dot', NEWIMG > 0 && TAB !== 'activity'); }
  function imgURL(e, s) { if(project)return base+'media/'+encodeURIComponent(e.img.p)+(s==='t'?'?preview=1':'');return '/api/img?r=' + encodeURIComponent(e.img.r) + '&p=' + encodeURIComponent(e.img.p) + '&s=' + s + '&v=' + e.img.m; }
  function nameOf(e) { return e.img.p.slice(e.img.p.lastIndexOf('/') + 1); }
  function folderOf(e) { var p = e.img.p, i = p.lastIndexOf('/'); return e.img.r.split(':')[0] + (i > 0 ? '/' + p.slice(0, i) : ''); }
  function norm(p) { return String(p || '').replace(/^\/private\//, '/').replace(/^\.\//, '').replace(/\/+$/, ''); }
  function index() {                                                  // the steps that name a file or a folder (hook.py: a file's path; a command's pictures and folders)
    var n = {}, d = {}, put = function (o, k, e) { (o[k] = o[k] || []).push(e); };
    EVENTS.forEach(function (e) {
      if (e.file) put(n, norm(e.file).split('/').pop(), [e, norm(e.file)]);
      (e.imgs || []).forEach(function (f) { put(n, norm(f).split('/').pop(), [e, norm(f)]); });
      (e.dirs || []).forEach(function (f) { put(d, norm(f).split('/').pop(), [e, norm(f)]); });
    });
    return { n: n, d: d };
  }
  function tail(path, tok) { return tok === path || (/^[^\/~]/.test(tok) && path.slice(-tok.length - 1) === '/' + tok); }          // (a relative name: the end of the path)
  function match(I, X) {                                              // the agent that made a picture: a step naming that file (or its folder), nearest in time (30 minutes)
    var f = norm(I.file), dir = f.slice(0, f.lastIndexOf('/')), best = null, sc = 1e9;
    function consider(c, extra) { var e = c[0], dt = Math.abs(e.t - I.t), s2 = dt + extra + (e.kind === 'read' ? 900 : 0); if (dt < 1800 && s2 < sc) { sc = s2; best = e; } }
    (X.n[f.split('/').pop()] || []).forEach(function (c) { if (c[1].indexOf('/') < 0 || tail(f, c[1])) consider(c, 0); });
    (X.d[dir.split('/').pop()] || []).forEach(function (c) { if (tail(dir, c[1])) consider(c, 300); });
    return best;
  }
  function partsIn(name) {                                            // the part ids a picture's name holds ('xa_1_stress.png' -> xa_1)
    if (!NAMES) { NAMES = {}; window.BOARD.parts.parts.forEach(function (q) { NAMES[q.id.split('@')[0]] = 1; }); }
    var out = [];
    name.replace(/\.[A-Za-z]+$/, '').split(/[^A-Za-z0-9_]+/).forEach(function (tok) {
      var w = tok.split('_');
      for (var a = 0; a < w.length; a++) for (var b = a + 1; b <= Math.min(w.length, a + 4); b++) { var k = w.slice(a, b).join('_'); if (NAMES[k] && out.indexOf(k) < 0 && V.has(k)) out.push(k); }
    });
    return out;
  }
  function kindOf(e) {                                               // a picture's kind: its sidecar's, else from where it is and its name (screenshots of pages: qa)
    var mt = e.meta || PICMETA[norm(e.file)]; if (mt && mt.kind) return mt.kind;
    var r = e.img.r.split(':')[0], p = (e.img.r + '/' + e.img.p).toLowerCase(), n = nameOf(e).toLowerCase();
    if (r === 'site-qa' || /(^|[\/_.:-])(qa\w*|review\w*|dash\w*|shots?\d*|screens?\w*|chrome\w*|smoke|verify|pagetest|site)([\/_.:-]|$)/.test(p)) return 'qa';
    var w = ' ' + n.replace(/\.[a-z]+$/, '').split(/[^a-z0-9]+/).join(' ') + ' ', has = function (rx) { return rx.test(w); };          // (whole words: 'reload' is no load)
    if (has(/ (stress|fea\d*|mises|vonmises|margins?|safety) /)) return 'stress';
    if (has(/ (plot|forces?|loads?|moments?|bending|shear|deflection|torque|curves?|chart|graph|psd|spectrum|hist|bode) /)) return 'plot';
    if (has(/ (drawings?|dxf|outlines?|plates) /)) return 'drawing';
    return r === 'scratchpad' ? 'qa' : 'render';
  }
  function picInfo(e, X) {                                            // {kind, what, parts, by}: the sidecar's parts, else the part ids in its name and the step that made it
    var mt = e.meta || PICMETA[norm(e.file)] || null, m = match(e, X), own = mt && mt.parts && mt.parts.length, ps = own ? mt.parts.filter(V.known) : partsIn(nameOf(e));
    if (!own) ((m && m.parts) || []).forEach(function (q) { if (ps.indexOf(q) < 0) ps.push(q); });
    return { kind: kindOf(e), what: (mt && mt.what) || '', parts: ps, by: m };
  }
  var STEP = { run: 1, tool: 1, edit: 1, fail: 1, decide: 1 };
  function feedHTML() {                                               // the history: the steps (no reads, no Bash starts, no server restarts; a worker's steps in a row as one line) and the pictures, newest first
    var X = index(), nq = 0, ev = EVENTS.filter(function (e) { return e.kind !== 'read' && e.kind !== 'start' && e.kind !== 'pic' && e.actor !== 'dashboard'; });
    var pics = IMAGES.slice(-160).map(function (e) { var i = picInfo(e, X); if (i.kind === 'qa') nq++; return { e: e, i: i }; }).filter(function (x) { return SHOWQA || x.i.kind !== 'qa'; });
    var A = ev.map(function (e) { return { t: e.t, e: e }; }).concat(pics.map(function (x) { return { t: x.e.t, p: x }; })).sort(function (a, b) { return b.t - a.t; }), L = [], cur = null;
    for (var q = 0; q < A.length && L.length < 250; q++) {
      var x = A[q], k = x.e && STEP[x.e.kind] ? (x.e.sid || '') + '|' + x.e.actor : null;
      if (k && cur && cur.k === k && cur.last - x.t < 900) { cur.g.n++; cur.last = x.t; if (x.e.kind === 'fail') cur.g.f++; (x.e.parts || []).forEach(function (p) { if (cur.g.parts.indexOf(p) < 0) cur.g.parts.push(p); }); continue; }
      cur = k ? { k: k, last: x.t, e: x.e, g: { n: 1, f: x.e.kind === 'fail' ? 1 : 0, parts: (x.e.parts || []).slice() } } : null; L.push(cur || x);
    }
    LIVEL = []; LIVEI = [];
    var h = nq ? '<div class="fh"><span class="muted small">Steps and pictures, newest first</span><button class="btn" type="button" data-act="qa" aria-pressed="' + SHOWQA + '" title="Screenshots the agents take to check pages">QA ' + nq + '</button></div>' : '';          // (10 Dec: inside the History row: no second title)
    if (!L.length) return h + '<p class="muted small">Nothing yet.</p>';
    return h + L.map(function (x) {
      if (x.e) return evHTML(x.e, x.g);
      var e = x.p.e, inf = x.p.i, m = inf.by, j = LIVEL.length; LIVEL.push(e); LIVEI.push(inf);
      return '<div class="fp"><time>' + hhmm(e.t, true) + '</time><button type="button" data-img="' + j + '" title="' + esc(e.file) + (e.n > 1 ? ' (and ' + (e.n - 1) + ' more in this folder)' : '') + '"><img loading="lazy" alt="" src="' + esc(imgURL(e, 't')) + '">' + (e.n > 1 ? '<i>+' + (e.n - 1) + '</i>' : '') + '</button>' +
        '<div><b><span class="kt ' + inf.kind + '">' + inf.kind + '</span>' + esc(inf.what || nameOf(e)) + '</b>' + (inf.what ? '<span>' + esc(nameOf(e)) + '</span>' : '') + '<span>' + esc(m ? whoOf(m) : folderOf(e)) + '</span>' + chips(inf.parts, 3) + '</div></div>';
    }).join('');
  }
  function lightbox(i) {
    var e = LIVEL[i]; if (!e) return; LBI = i;
    var lb = lbEl(), m = match(e, index()); lb.setAttribute('data-live', '1');
    lb.innerHTML = '<img alt="" src="' + esc(imgURL(e, 'f')) + '"><p title="' + esc(e.file) + '">' + esc(folderOf(e) + '/' + nameOf(e)) + ' · ' + hhmm(e.t, true) + (m ? ' · ' + esc(whoOf(m)) : '') + (LIVEL.length > 1 ? ' · ' + (i + 1) + ' / ' + LIVEL.length + ' (← →)' : '') + '</p>' + LBX +
      (LIVEL.length > 1 ? '<button class="lbn prev" type="button" data-lb="-1" aria-label="Newer"' + (i > 0 ? '' : ' disabled') + '>' + svgI('prev') + '</button><button class="lbn next" type="button" data-lb="1" aria-label="Older"' + (i < LIVEL.length - 1 ? '' : ' disabled') + '>' + svgI('next') + '</button>' : '');
  }
  var LBX = '<button class="lbx" type="button" data-lb="x" aria-label="Close">' + UIKit.icon('close') + '</button>';
  function lbEl() {                                                   // the full-screen picture: a click closes it; on the phone ‹ › and a swipe go through ACTIVITY's pictures (6 Dec)
    var lb = $('lb'); if (lb) return lb;
    lb = document.body.appendChild(document.createElement('div')); lb.id = 'lb'; var sx = null;
    lb.addEventListener('click', function (ev) { var b = ev.target.closest('[data-lb]'), j = b ? +b.getAttribute('data-lb') : 0; if (j) { if (LIVEL[LBI + j] && lb.getAttribute('data-live')) lightbox(LBI + j); return; } lb.remove(); });
    lb.addEventListener('touchstart', function (ev) { var t = ev.touches[0]; sx = ev.touches.length === 1 ? { x: t.clientX, y: t.clientY } : null; }, { passive: true });
    lb.addEventListener('touchend', function (ev) {
      var t = ev.changedTouches[0]; if (!sx || !t || !lb.getAttribute('data-live')) return; var dx = t.clientX - sx.x, dy = t.clientY - sx.y; sx = null;
      if (Math.abs(dx) > 50 && Math.abs(dy) < 70 && LIVEL[LBI + (dx < 0 ? 1 : -1)]) { if (ev.cancelable) ev.preventDefault(); lightbox(LBI + (dx < 0 ? 1 : -1)); }
    });
    return lb;
  }

  // ---------------- clicks in the panel ----------------
  function onClick(e) {
    var b = e.target.closest('[data-qa]'); if (b) { b.disabled = true; patch(b.getAttribute('data-id'), b.getAttribute('data-qa') === 'approve' ? { approve: true, author: 'owner' } : { status: 'closed', author: 'owner' }); return; }          // (an issue card's own APPROVE / CLOSE)
    b=e.target.closest('[data-check]');if(b){toggleMeasuredPoints(b.dataset.check);return;}
    b = e.target.closest('[data-task]'); if (b) { openTask(b.getAttribute('data-task')); return; }          // (10 Dec: a task row: its tab, its card, its parts in X-ray)
    b = e.target.closest('[data-part]'); if (b) { V.select(b.getAttribute('data-part')); return; }
    b = e.target.closest('[data-img]'); if (b) { var ii = +b.getAttribute('data-img'); if (LIVEL[ii]) { if (PH.matches) lightbox(ii); else showPic(LIVEL[ii], LIVEI[ii]); } return; }          // (the phone: full screen)
    b = e.target.closest('[data-go]'); if (b) { V.side.tab(b.getAttribute('data-go')); return; }
    b = e.target.closest('[data-filter]'); if (b) { FILTER = b.getAttribute('data-filter'); render(); return; }
    b = e.target.closest('[data-issue]'); if (b) { openIssue(b.getAttribute('data-issue')); return; }
    b = e.target.closest('[data-status]'); if (b && OPEN) { patch(OPEN, { status: b.getAttribute('data-status'), author: b.getAttribute('data-author') }); return; }
    b = e.target.closest('[data-act]'); if (!b) return;
    var a = b.getAttribute('data-act');
    if (a === 'back') { OPEN = null; MK.issue = null; drawOverlay(); render(); }
    else if (a === 'restore' && OPEN) { if(restore(ISSUES[OPEN]))phGo('3d'); }
    else if (a === 'reply' && OPEN) { var t = $('rp-text').value.trim(); if (!t) return; patch(OPEN, { comment: t, author: 'owner', snapshot: $('rp-snap').checked ? V.snapshot($('mk'), 1400) : null }, function () { $('rp-text').value = ''; $('rp-snap').checked = false; }); }
    else if (a === 'reload') location.reload();
    else if (a === 'restart') SRV.restart();
    else if (a === 'qa') { SHOWQA = !SHOWQA; FEEDH = ''; render(); }
    else if (a === 'approve' && OPEN) patch(OPEN, { approve: true, author: 'owner' });
    else if (a === 'chg-show' && CHG) { var ids = CHG.list.map(function (c) { return c.id; }).filter(function (i) { return V.has(i); }); SHOWCHG = !(SHOWCHG && V.isolated().length); V.isolate(SHOWCHG ? ids : []); V.mark(SHOWCHG || CHGON ? ids : []); render(); }
    else if (a === 'chg-ok') reviewed(false);
  }
  function openIssue(id) { OPEN = id; NEWF = null; phGo('activity'); if (V.side.current() !== 'activity') V.side.tab('activity'); render();restore(ISSUES[id]); }
  function restore(q) {
    if(!q)return false;
    try{
      if(q.viewpoint?.review && V.ws()!=='design')V.setWs('design');
      V.setViewpoint(q.viewpoint);MK.issue=q.markup || null;drawOverlay();return true;
    }catch(error){
      MK.issue=null;drawOverlay();
      if($('is-err'))$('is-err').textContent=error.message;
      return false;
    }
  }
  function patch(id, body, done) {
    var err = function (t) { if ($('is-err')) $('is-err').textContent = t; };
    return fetch(workBase+'issues/' + id, { method: 'PATCH', headers: hdr(), body: JSON.stringify(body) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (x) { if (!x.ok) return err(x.j.reload ? 'Reload the page: the server restarted.' : x.j.error || 'Not saved.'); if (x.j && x.j.id) { ISSUES[x.j.id] = x.j; if (done) done(); render(); } })
      .catch(function () { err('Not saved: is serve.py running?'); });
  }
  function newIssue() {
    if (!LIVE) return;
    var vp = V.viewpoint(), parts = {}; vp.design = R.design; var add = function (i) { if (i) parts[i] = 1; };
    add(vp.selected); vp.isolated.forEach(add); MK.s3.forEach(function (s) { (s.parts || []).forEach(add); });
    var W = mk.clientWidth, H = mk.clientHeight, s2 = MK.s2.map(function (s) {          // a mark on the view: the parts under its start, its end and its middle (an agent reads parts, not pixels)
      var P = s.points, c = [0, 0], o = {}, k; P.forEach(function (q) { c[0] += q[0] / P.length; c[1] += q[1] / P.length; });
      for (k in s) o[k] = s[k]; o.hits = [];
      [['start', P[0]], ['end', P[P.length - 1]], ['mid', c]].forEach(function (x) { var h = V.raycast(x[1][0] * W, x[1][1] * H); if (h) { o.hits.push({ at: x[0], id: h.id, xyz: r1(h.local) }); add(h.id); } });
      return o;
    });
    NEWF = { vp: vp, parts: Object.keys(parts), markup: { strokes2d: s2, strokes3d: MK.s3.slice() }, snap: V.snapshot($('mk'), 1400) };
    OPEN = null; V.side.open(true, false); if (V.side.current() !== 'issues') V.side.tab('issues'); else render();
  }
  function saveIssue() {
    var t = $('nf-title').value.trim(); if (!t) { $('nf-err').textContent = 'A title, please.'; $('nf-title').focus(); return; }
    var F = NEWF, body = { title: t, text: $('nf-text').value, author: 'owner', parts: F.parts, viewpoint: F.vp, markup: F.markup, snapshot: F.snap };
    fetch(workBase+'issues', { method: 'POST', headers: hdr(), body: JSON.stringify(body) }).then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (x) {
        if (!x.ok) { $('nf-err').textContent = x.j.error || 'Not saved.'; return; }
        ISSUES[x.j.id] = x.j; NEWF = null; MK.s2 = []; MK.s3 = []; MK.order = []; penOn(false); openIssue(x.j.id);
      }).catch(function () { $('nf-err').textContent = 'Not saved: is serve.py running?'; });
  }

  // ---------------- a work picture beside the 3D: its parts in X-ray, framed with the board around them (a click on it: full screen) ----------------
  function showPic(e, inf) {
    inf = inf || picInfo(e, index()); PIC = e;
    var el = $('wpic'); if (!el) { el = document.createElement('div'); el.id = 'wpic'; el.className = 'wpic'; $('view').appendChild(el); el.addEventListener('click', picClick); }
    var ps = inf.parts || [];
    el.innerHTML = '<img alt="" src="' + esc(imgURL(e, 'f')) + '" title="Full screen" data-pa="full"><p><span><span class="kt ' + inf.kind + '">' + inf.kind + '</span>' + esc(inf.what || nameOf(e)) +
      ' · ' + (ps.length ? esc(ps.slice(0, 4).map(V.label).join(', ')) + (ps.length > 4 ? ' +' + (ps.length - 4) : '') + ' lit in 3D' : 'no parts named: only the picture') + '</span>' +
      '<button class="btn" type="button" data-pa="full">FULL SCREEN</button><button class="btn" type="button" data-pa="close">CLOSE</button></p>';
    V.xrayParts(ps.length ? ps : null);
  }
  function picClick(e) { var b = e.target.closest('[data-pa]'); if (!b) return; if (b.getAttribute('data-pa') === 'close') closePic(); else if (PIC) bigPic(PIC); }
  function closePic() { var el = $('wpic'); if (el) el.remove(); PIC = null; if (V.xset()) V.xrayParts(null); }
  function bigPic(e) {                                                // full screen: within LIVE's list (← →) when it is there, else alone
    var i = LIVEL.indexOf(e); if (i >= 0) { lightbox(i); return; }
    var lb = lbEl(); lb.removeAttribute('data-live'); LBI = -1;
    lb.innerHTML = '<img alt="" src="' + esc(imgURL(e, 'f')) + '"><p title="' + esc(e.file) + '">' + esc(folderOf(e) + '/' + nameOf(e)) + ' · ' + hhmm(e.t, true) + '</p>' + LBX;
  }

  // ---------------- 3D work markers: one per active work item (an agent's focus, a stress run per half, an open issue): a dot on its parts' centre, a thin leader to a badge
  // set outward in screen space (no overlaps), a ring for its state (green passing or done, amber working, red failing or needs the owner, grey paused) filled to its progress
  // (dashed: none declared). They follow the camera every frame; hover lights its parts; click: its card ----------------
  var XOWN = null, INCARD = false, FACT = {}, REGJ = [];          // (the selection a card made: {cards: the cards that X-rayed it, cam: the camera before}; null: none, or the owner's own)
  var WM = null, WSVG = null, WCL = null, MKS = [], MKSIG = '', MKEL = {}, CARD = null, CARDS = {}, RC = 2 * Math.PI * 15;
  function mkInit() {
    WM = document.createElement('div'); WM.className = 'wm'; WM.id = 'wm'; WM.innerHTML = '<svg class="wl" aria-hidden="true"></svg><svg class="wl" aria-hidden="true"></svg>'; $('view').appendChild(WM); WSVG = WM.firstChild; WCL = WM.children[1];          // (the cards' leaders: their own layer)
    WM.addEventListener('click', function (e) { var b = e.target.closest('.wmb'); if (b) openCard(b.getAttribute('data-mk')); });
    WM.addEventListener('mouseover', function (e) { var b = e.target.closest('.wmb'), m = b && mkBy(b.getAttribute('data-mk')); if (m) { V.hover(m.parts); preview(m.key); } });
    WM.addEventListener('mouseout', function (e) { if (e.target.closest('.wmb') && !(e.relatedTarget && e.relatedTarget.closest && e.relatedTarget.closest('.wmb'))) { V.hover(null); preview(null); } });
    V.onFrame(layout);V.onFrame(geometryTrace);V.onFrame(drawOptical);
  }
  function perGroup(j, ids, max) {                                   // (5 Dec) one marker per job per assembly: its parts by the part tree's group, split at 120 mm only where they spread over 400 mm
    var G = {}, order = [], out = [];
    (ids || []).forEach(function (id) { if (!V.known(id)) return; var g = V.group(id) || id; if (!G[g]) { G[g] = []; order.push(g); } if (G[g].indexOf(id) < 0) G[g].push(id); });
    order.forEach(function (g) { var L = G[g], b = V.box(L), big = !!b && Math.hypot(b.hi[0] - b.lo[0], b.hi[1] - b.lo[1], b.hi[2] - b.lo[2]) > 400; (big ? near(L, 120) : [L]).forEach(function (P) { if (out.length < max) out.push(P); }); });
    return out.map(function (P) { var m = dict2(j, { job: j.key, key: j.key + '|' + P[0], part: P[0], parts: P }); if (P.length > 1) m.at = P; return m; });
  }
  function near(L, d) {                                               // single-link clusters of parts whose box centres are within d mm
    var C = L.map(function (id) { var b = V.box([id]); return b ? [(b.lo[0] + b.hi[0]) / 2, (b.lo[1] + b.hi[1]) / 2, (b.lo[2] + b.hi[2]) / 2] : [0, 0, 0]; }), lab = L.map(function (_, i) { return i; });
    for (var i = 0; i < L.length; i++) for (var k = i + 1; k < L.length; k++) if (Math.hypot(C[i][0] - C[k][0], C[i][1] - C[k][1], C[i][2] - C[k][2]) < d) { var a = lab[k], b = lab[i]; lab = lab.map(function (x) { return x === a ? b : x; }); }
    var M = {}, out = []; L.forEach(function (id, i) { if (!M[lab[i]]) { M[lab[i]] = []; out.push(M[lab[i]]); } M[lab[i]].push(id); }); return out;
  }
  function markers() {
    var L = [], t = now(), w = V.ws ? V.ws() : 'design';
    tabTasks(w).forEach(function (k) {                                // (10 Dec) ONE circle per TASK in its own tab: what is being done to these parts; a click: its card and the parts in X-ray
      var m = taskModel(k.id); if (!m || !m.parts.length) return;    // (a task with no parts in the model: a compact item in its tab, partless())
      if (m.parts.length > 1) m.at = m.parts;                        // (several parts: the circle at their middle; one part: on its own surface)
      L.push(m);
    });
    if (w === 'assembly') return L.slice(0, 60);                     // (the assembly stage has its own moving parts, fit rings and insertion arrows: only its tasks' circles)
    ['front', 'rear', 'plain'].forEach(function (k) {                // a FINISHED run (this page's results): a red marker on each part that fails in it; grey: it ran on an older design
      var r = R.runs[k] || {}, F = r.fails || {}, old = oldRun(r); if (old) return;          // (an older design's results: no marker, only in ANALYSIS, tagged)
      Object.keys(F).forEach(function (id) {
        if (!V.known(id)) return;
        var rows = F[id], w = rows[0], mg = w[1] / w[2], bad = rows.filter(function (x) { return !x[3]; }).length, tag = (old ? 'older design · ' : '') + String(w[0]).split(/[:,]/)[0] + ' · ' + mg.toFixed(2) + ' of need';
        L.push({ key: 'r:' + k + '|' + id, job: 'r:' + k, kind: 'stress', ws: 'analysis', run: k, done: true, older: old, rows: rows, part: id, parts: [id], who: 'Stress run · ' + HALF_L[k], title: V.label(id), label: tag, tag: tag,
          line: (old ? 'Older design. ' : '') + 'Stress test, whole ' + HALF_W[k] + ', ' + (r.nc || rows.length) + ' cases: fails ' + bad + ', least ' + mg.toFixed(2) + ' of need',
          what: r.ok ? '' : 'does not count: ' + r.why, col: old ? 'z' : 'r', prog: Math.min(1, mg), ring: mg.toFixed(2), glyph: mg.toFixed(2),
          state: old ? 'older design' : 'fails', since: r.t || t, target: mainTarget() });
      });
    });
    Object.keys(ISSUES).forEach(function (id) {
      var q = ISSUES[id], s2 = q.topic.status; if (s2 === 'closed') return;
      L = L.concat(perGroup({ key: 'i:' + id, kind: 'issue', issue: id, who: 'Issue #' + (+id) + ' · ' + (q.topic.creation_author === 'owner' ? ((document.querySelector('meta[name="board-owner"]') || {}).content || 'You') : q.topic.creation_author), title: 'Issue #' + (+id), what: q.topic.title, line: q.topic.title,
        state: s2 === 'ready for review' ? 'needs you' : s2, col: s2 === 'in progress' ? 'a' : 'r', prog: s2 === 'in progress' ? 0.5 : s2 === 'ready for review' ? 1 : 0.1, since: iso2t(q.topic.creation_date), target: mainTarget(), glyph: '#' + (+id),
        label: '#' + (+id) + ' ' + q.topic.title }, q.components.selection, 12));
    });
    return L.filter(function (m) { return (m.ws || 'design') === w; }).slice(0, 60);          // (10 Dec: a tab shows only its own circles; what runs elsewhere beats on that tab's icon)
  }
  function oldRun(r) { return (r.old || []).length > 0 || /^run /.test(r.why || ''); }          // (a finished run of an older design: its prints, torques, model or fork are not today's)
  var JPAL = ['#2f6fe0', '#8a4fd8', '#0f9d9a', '#d0368a', '#1aa3d9', '#4b57d1', '#a0662b', '#5e8c1f'];          // (6 Dec) each job's colour: its ring and the parts it edits
  function jobCol(k) { var h = 0; for (var i = 0; i < k.length; i++) h = (h * 31 + k.charCodeAt(i)) >>> 0; return JPAL[h % JPAL.length]; }
  function rgb(x) { return [1, 3, 5].map(function (i) { return parseInt(x.slice(i, i + 2), 16) / 255; }); }
  function halfAt(m) { var v = V.posev(); if (m._v !== v || !m._c) { var b = V.box(m.at); m._c = b ? [(b.lo[0] + b.hi[0]) / 2, (b.lo[1] + b.hi[1]) / 2, (b.lo[2] + b.hi[2]) / 2] : null; m._v = v; } return m._c; }
  function dict2(a, b) { var o = {}, k; for (k in a) o[k] = a[k]; for (k in b) o[k] = b[k]; return o; }
  function mkBy(k) { for (var i = 0; i < MKS.length; i++) if (MKS[i].key === k) return MKS[i]; return null; }
  function mkSync() {
    if (!WM) return;
    var old = {}; MKS.forEach(function (m) { old[m.key] = m; }); MKS = LIVE && CONN === 'on' ? markers() : [];
    MKS.forEach(function (m) { var o = old[m.key]; if (o && o._c && String(o.anchor || o.parts) === String(m.anchor || m.parts)) { m._c = o._c; m._v = o._v; } });          // (its box: until the pose changes)
    MKS.forEach(function (m) { var o = old[m.key]; if (o && String(o.parts) === String(m.parts)) m.unplaced = o.unplaced; });          // (12 Dec, NEXT 5.8) not shown here until the next frame says otherwise: every tasks update dropped a compact item for a frame and made it anew, so a click then landed on the canvas or was lost
    var sig = MKS.map(function (m) { return [m.key, m.col, m.prog == null ? '-' : Math.round(m.prog * 100), m.glyph, m.label, m.title, m.jc, m.auto].join(','); }).join('|');
    if (sig !== MKSIG) {          // (12 Dec, NEXT 5.8) each circle is kept by its key and changed in place: all were removed and made anew, hidden until the next
      MKSIG = sig; var keep = {};  // frame, on every progress update, so the circle under a press was gone before its release and the click was lost
      MKS.forEach(function (m) { keep[m.key] = 1; mkFill(MKEL[m.key] || (MKEL[m.key] = mkMake(m.key)), m); });
      Object.keys(MKEL).forEach(function (k) { if (!keep[k]) { MKEL[k].b.remove(); MKEL[k].g.remove(); delete MKEL[k]; } });
      cardsRender();
    }
    partless(); pulse(); V.redraw();
  }
  function mkMake(k) {                                                // a new circle and its leader: hidden until the next frame places them
    var b = document.createElement('button'); b.type = 'button'; b.setAttribute('data-mk', k); b.hidden = true;
    b.innerHTML = '<svg viewBox="0 0 38 38" aria-hidden="true"><circle class="bg" cx="19" cy="19" r="15"/><circle class="pr" cx="19" cy="19" r="15"/></svg><b></b>';
    WM.appendChild(b);
    var g = document.createElementNS('http://www.w3.org/2000/svg', 'g'); g.innerHTML = '<line/><circle r="3.5"/>'; g.setAttribute('display', 'none'); WSVG.appendChild(g);
    return { b: b, g: g, l: g.firstChild, d: g.lastChild, pr: b.firstChild.lastChild, gl: b.children[1] };
  }
  function mkFill(el, m) {                                            // a circle's ring, glyph, label and leader, changed in place (never hidden, never the element under the pointer)
    var b = el.b, f = m.prog == null ? 1 : Math.max(0.04, Math.min(1, m.prog)), st = m.jc && m.col === 'a' ? 'stroke:' + m.jc : '', sp = b.querySelector('span'),
      cls = 'wmb ' + m.col + (m.prog == null ? (m.auto ? ' spin' : ' dash') : '') + (CARDS[m.key] ? ' on' : '') + (m.tag ? ' lbl' : ''), t = m.title + (m.line || m.what ? ': ' + (m.line || m.what) : '');
    if (b.className !== cls) b.className = cls;
    if (b.title !== t) { b.title = t; b.setAttribute('aria-label', t); }
    mkAttr(el.pr, 'style', st); mkAttr(el.pr, 'stroke-dasharray', m.prog == null ? '' : (f * RC).toFixed(1) + ' ' + RC.toFixed(1));
    if (el.gl.textContent !== (m.glyph == null ? '' : String(m.glyph))) el.gl.textContent = m.glyph == null ? '' : String(m.glyph);
    el.gl.classList.toggle('sm', String(m.glyph).length > 3);
    if (m.tag) { if (!sp) sp = b.appendChild(document.createElement('span')); if (sp.textContent !== m.tag) sp.textContent = m.tag; } else if (sp) sp.remove();
    mkAttr(el.l, 'class', m.col); mkAttr(el.l, 'style', st); mkAttr(el.d, 'class', 'd ' + m.col); mkAttr(el.d, 'style', st);
  }
  function mkAttr(e, a, v) { if (!v) { if (e.hasAttribute(a)) e.removeAttribute(a); } else if (e.getAttribute(a) !== v) e.setAttribute(a, v); }
  function ringIn(g, html) {                                          // a ring's progress changed in place: the svg under a press stays the same element
    var cur = g.querySelector('circle.pr'), t = document.createElement('span'); t.innerHTML = html; var nx = t.querySelector('circle.pr');
    if (!cur || !nx) { g.innerHTML = html; return; }
    mkAttr(cur, 'style', nx.getAttribute('style')); mkAttr(cur, 'stroke-dasharray', nx.getAttribute('stroke-dasharray'));
  }
  var PLS = 0;
  function partlessSoon() { if (!PLS) PLS = setTimeout(function () { PLS = 0; partless(); }, 0); }
  function partless() {                                               // (10 Dec) this tab's tasks with no parts in the model: compact items in the view's corner, never an unexplained heartbeat
    var w = V.ws ? V.ws() : 'design', el = $('wtl'), L = LIVE && CONN === 'on' ? tabTasks(w).filter(function (t) { var m = mkBy('k:' + t.id); return !(t.parts || []).some(V.known) || (m && m.unplaced); }) : [];          // (round 2: or none of them shown here)
    if (!el) {
      if (!L.length) return;
      el = document.createElement('div'); el.id = 'wtl'; el.className = 'wtl'; el.setAttribute('role', 'list'); el.setAttribute('aria-label', 'Tasks in this tab with no parts shown'); $('view').appendChild(el);
      el.addEventListener('click', function (e) { var b = e.target.closest('[data-task]'); if (b) openCard('k:' + b.getAttribute('data-task')); else if (e.target.closest('[data-more]')) goGroup('run'); });
      el.addEventListener('pointerenter', function () { el._hold = true; });          // (12 Dec, NEXT 5.8) no item comes, goes or moves under the pointer: the
      el.addEventListener('pointerleave', function () { el._hold = false; el._left = Date.now(); setTimeout(partlessSoon, 450); });          // rows change once it has left
    }
    // (12 Dec, NEXT 5.8) each item is kept and updated in place: rebuilt from HTML on every update, the button under a press was replaced before
    // its release, and the click was lost
    var rows = L.slice(0, 4).map(function (t) { var m = taskModel(t.id); return { id: t.id, cls: 'wti' + (CARDS[m.key] ? ' on' : ''), title: t.title + (t.now ? ' · ' + t.now : ''),
      rg: 'rg wmb ' + m.col + (m.auto ? ' spin' : ''), ring: ringSVG(m, 6), b: t.title, s: t.paused ? 'paused' : t.idle ? 'idle' : t.now || '' }; });
    var more = L.length > 4 ? '+' + (L.length - 4) + ' more in Activity' : '', order = w + '|' + rows.map(function (r) { return r.id; }).join(',') + '|' + more, have = {};
    [].forEach.call(el.querySelectorAll('[data-task]'), function (b) { have[b.getAttribute('data-task')] = b; });
    rows.forEach(function (r) { if (have[r.id]) wtlFill(have[r.id], r); });
    var held = (el._hold && el.matches(':hover')) || Date.now() - (el._left || 0) < 400;          // (and for a moment after it leaves: on its way to the next item)
    if (el._order === order || (held && el._order && el._order.split('|')[0] === w)) return;          // (held: the rows as they are, their words and rings up to date)
    el._order = order;
    var want = rows.map(function (r) { return have[r.id] || wtlFill(wtlItem(r.id), r); }), mb = el.querySelector('[data-more]');
    if (more) { if (!mb) { mb = document.createElement('button'); mb.type = 'button'; mb.setAttribute('role', 'listitem'); mb.className = 'wti more'; mb.setAttribute('data-more', '1'); } if (mb.textContent !== more) mb.textContent = more; want.push(mb); }
    want.forEach(function (b, i) { if (el.children[i] !== b) el.insertBefore(b, el.children[i] || null); });          // (an item already in its place is not touched: it keeps the focus)
    while (el.children.length > want.length) el.removeChild(el.lastChild);
    el.hidden = !L.length;
  }
  function wtlItem(id) {
    var b = document.createElement('button'); b.type = 'button'; b.setAttribute('role', 'listitem'); b.setAttribute('data-task', id);
    b.innerHTML = '<span></span><span><b></b><small></small></span>'; return b;
  }
  function wtlFill(b, r) {                                            // one compact item's words and ring, changed in place (never the element under the pointer)
    var g = b.firstChild, t = b.lastChild;
    if (b.className !== r.cls) b.className = r.cls;
    if (b.title !== r.title) b.title = r.title;
    if (g.className !== r.rg) g.className = r.rg;
    if (g._ring !== r.ring) { g._ring = r.ring; ringIn(g, r.ring); }
    if (t.firstChild.textContent !== r.b) t.firstChild.textContent = r.b;
    if (t.lastChild.textContent !== r.s) t.lastChild.textContent = r.s;
    return b;
  }
  function layout() {                                                 // each frame: each marker on its own part's surface (V.anchor), its ring a short leader away, rings kept apart
    if (!WM) return;
    WM.classList.toggle('pen', MK.on);
    var W = V.canvas.clientWidth, H = V.canvas.clientHeight, P = [], bc = V.centre();
    MKS.forEach(function (m) {
      var el = MKEL[m.key]; if (!el) return;
      if (m.kind === 'task') {                                        // (round 2) a task's circle sits on its parts SHOWN in this view (an assembly step, the owner's hiding):
        var vis = m.parts.filter(function (i) { return !!V.anchor(i); }), vs = vis.join(',');          // none shown: no circle, a compact item in the tab instead
        if (m._vs !== vs) { m._vs = vs; m._c = null; m.at = vis.length > 1 ? vis : null; if (vis.length) m.part = vis[0]; }
        if (!!m.unplaced !== !vis.length) { m.unplaced = !vis.length; partlessSoon(); }
        if (!vis.length) { el.b.hidden = true; el.g.setAttribute('display', 'none'); el.pos = null; return; }
      }
      var wp = m.at ? halfAt(m) : V.anchor(m.part), a = wp && V.toScreen(wp);
      if (!a || a[0] < -30 || a[1] < -30 || a[0] > W + 30 || a[1] > H + 30) { el.b.hidden = true; el.g.setAttribute('display', 'none'); el.pos = null; return; }
      P.push({ el: el, a: a, w: m.tag ? Math.max(42, Math.min(200, m.tag.length * 5.9 + 8)) : 42, h: m.tag ? 58 : 42 });          // (a label hangs under its ring)
    });
    var C = (bc && V.toScreen([(bc.lo[0] + bc.hi[0]) / 2, (bc.lo[1] + bc.hi[1]) / 2, (bc.lo[2] + bc.hi[2]) / 2])) || [W / 2, H / 2], R0 = 42;
    P.forEach(function (q, k) { var dx = q.a[0] - C[0], dy = q.a[1] - C[1], l = Math.hypot(dx, dy); if (l < 8) { dx = Math.cos(k * 2.4); dy = -0.4 - Math.abs(Math.sin(k * 2.4)); l = Math.hypot(dx, dy); } q.x = q.a[0] + dx / l * R0; q.y = q.a[1] + dy / l * R0; });
    for (var it = 0; it < 40; it++) {
      var hit = false;
      for (var i = 0; i < P.length; i++) for (var j = i + 1; j < P.length; j++) {
        var A = P[i], Bq = P[j], ox = (A.w + Bq.w) / 2 - Math.abs(A.x - Bq.x), oy = (A.h + Bq.h) / 2 - Math.abs(A.y + A.h / 2 - Bq.y - Bq.h / 2);
        if (ox > 0 && oy > 0) { hit = true; if (oy < ox) { var sy = (A.y < Bq.y || (A.y === Bq.y && i < j) ? -1 : 1) * oy / 2; A.y += sy; Bq.y -= sy; } else { var sx = (A.x < Bq.x || (A.x === Bq.x && i < j) ? -1 : 1) * ox / 2; A.x += sx; Bq.x -= sx; } }
      }
      P.forEach(function (q) { q.x = Math.max(64, Math.min(W - 24, q.x)); q.y = Math.max(24, Math.min(H - 66, q.y)); if (q.x > W - 136 && q.y < 140) q.y = 140; });
      if (!hit) break;
    }
    P.forEach(function (q) {
      var e = q.el, dx = q.x - q.a[0], dy = q.y - q.a[1], l = Math.hypot(dx, dy) || 1;
      e.b.hidden = false; e.b.style.transform = 'translate(' + q.x.toFixed(1) + 'px,' + q.y.toFixed(1) + 'px)'; e.g.removeAttribute('display');
      e.l.setAttribute('x1', q.a[0].toFixed(1)); e.l.setAttribute('y1', q.a[1].toFixed(1)); e.l.setAttribute('x2', (q.x - dx / l * Math.min(19, l)).toFixed(1)); e.l.setAttribute('y2', (q.y - dy / l * Math.min(19, l)).toFixed(1));
      e.d.setAttribute('cx', q.a[0].toFixed(1)); e.d.setAttribute('cy', q.a[1].toFixed(1)); e.pos = [q.x, q.y];
    });
    Object.keys(CARDS).forEach(function (k) {                         // each open card: a leader from its marker to the card's nearest edge (none while the marker is out of sight)
      var q = CARDS[k], el = MKEL[k], c = q.el, ln = q.ln; if (!el || !el.pos) { ln.setAttribute('display', 'none'); return; }
      var x = el.pos[0], y = el.pos[1], L = c.offsetLeft, T = c.offsetTop, nx = Math.max(L, Math.min(L + c.offsetWidth, x)), ny = Math.max(T, Math.min(T + c.offsetHeight, y));
      if (nx === x && ny === y) { ln.setAttribute('display', 'none'); return; }
      ln.removeAttribute('display'); ln.setAttribute('x1', x.toFixed(1)); ln.setAttribute('y1', y.toFixed(1)); ln.setAttribute('x2', nx.toFixed(1)); ln.setAttribute('y2', ny.toFixed(1));
    });
  }

  // ---------------- (10 Dec) a circle's CARD: the task (what is being done to these parts now, progress, since when, its newest picture) and only PAUSE and MESSAGE.
  // Opening it shows its parts in X-ray through the page's ONE selection; closing it (x, Esc, a click elsewhere) puts back the selection and the display.
  // One card at a time. A finished run's failing part and an open issue keep their own small card (MESSAGE, OPEN) ----------------
  var PREV = null, LOOK = null, DOWN = null;
  function taskModel(id) {                                            // a task as a circle or a card (also one with no circle: no parts in the model, builder work, another tab)
    var t = taskBy(id); if (!t) return null;
    var ps = (t.parts || []).filter(V.known), pz = taskOpen(t) ? t.paused : null, prog = t.progress != null ? Math.min(1, +t.progress) : null, tt = t.title || 'Task';
    var idle = taskOpen(t) && !pz && !!t.idle && t.state !== 'blocked';          // (20 Dec) no sign of life for 2 h: grey, still
    return { key: 'k:' + t.id, kind: 'task', task: t, jc: jobCol(t.id), parts: ps, part: ps[0] || null, title: tt, label: tt, tag: tt.length > 34 ? tt.slice(0, 33) + '…' : tt, what: t.now || '', line: t.now || '',
      state: pz ? 'paused' : idle ? 'idle' : t.state, col: pz || idle ? 'z' : t.state === 'blocked' || t.state === 'failed' ? 'r' : t.state === 'done' ? 'g' : 'a', prog: prog, auto: prog == null && !pz && !idle && taskOpen(t), since: t.since || now(), ws: t.ws, pause: pz,
      glyph: prog != null ? Math.round(prog * 100) + '%' : pz ? 'II' : '' };
  }
  function cardModel(k) { return mkBy(k) || (String(k).slice(0, 2) === 'k:' ? taskModel(String(k).slice(2)) : null); }
  function openTask(id) {                                             // a task from RUNNING, DONE or a compact item: its tab, then its card (its parts in X-ray)
    var t = taskBy(id); if (!t) return;
    if (!t.builder && TABN[t.ws] && V.ws && (V.ws() !== t.ws || t.bomTab) && taskOpen(t)) V.setWs(t.bomTab ? 'bom' : t.ws);          // (12 Dec: a BOM task: Manufacturing's All components)
    phGo('3d'); mkSync(); openCard('k:' + id);
  }
  function preview(k) {                                               // (6 Dec) hovering a circle or a part it makes glow: its card, until the pointer leaves; a click on the circle opens it
    if ($('view').classList.contains('nomk')) k = null; if (PREV && PREV.k === k) return; if (PREV) { PREV.el.remove(); PREV = null; } var m = k && !CARDS[k] && mkBy(k); if (!m) return;
    var c = document.createElement('div'), el = MKEL[k], vr = $('view').getBoundingClientRect(), x = 12, y = 12; c.className = 'wcard prev'; c.innerHTML = cardHTML(m); $('view').appendChild(c); PREV = { k: k, el: c };
    if (el && !el.b.hidden) { var rb = el.b.getBoundingClientRect(); x = rb.right - vr.left + 10; y = rb.top - vr.top - 10; if (x + 264 > vr.width) x = rb.left - vr.left - 270; }
    c.style.left = Math.max(8, Math.min(vr.width - 268, x)) + 'px'; c.style.top = Math.max(8, Math.min(vr.height - c.offsetHeight - 8, y)) + 'px';
  }
  function openCard(k) {
    preview(null); Object.keys(CARDS).forEach(function (j) { if (j !== k) closeCard(j); });          // (one card at a time: its X-ray is the view's)
    var m = cardModel(k); if (!m) return; var nw = !CARDS[k]; CARD = k;
    if (nw) {
      var c = document.createElement('div'), ln = document.createElementNS('http://www.w3.org/2000/svg', 'line'); c.className = 'wcard'; c.setAttribute('role', 'dialog'); c.setAttribute('aria-label', m.title); c.setAttribute('data-card', k);
      $('view').appendChild(c); c.addEventListener('click', cardClick); c.addEventListener('pointerdown', cardDrag); ln.setAttribute('class', 'cl'); WCL.appendChild(ln); CARDS[k] = { el: c, ln: ln, placed: false };
      c.addEventListener('pointerdown', function () { if (CARDS[k]) CARDS[k].down = true; }, true);
    }
    front(k); cardRender(k, true); onMarks(); partless();
    if (nw && m.kind === 'task' && m.parts.length && V.taskLook) LOOK = { k: k, was: V.taskLook(m.parts) };          // (its parts: the one selection, in X-ray)
    else if (nw && m.done) stressView(m);
    var x = CARDS[k] && CARDS[k].el.querySelector('[data-c="close"]'); if (x && nw) x.focus({ preventScroll: true });
    V.redraw();
  }
  function front(k) { Object.keys(CARDS).forEach(function (j) { CARDS[j].el.style.zIndex = j === k ? 7 : 6; }); }
  function closeCard(k) {
    var q = CARDS[k]; if (!q) return; q.el.remove(); q.ln.remove(); delete CARDS[k]; xrayBack(k);
    if (LOOK && LOOK.k === k) { var was = LOOK.was; LOOK = null; V.taskLookEnd(was); }          // (the selection and the display that were there)
    if (q.back && V.rear() !== q.back && !Object.keys(CARDS).some(function (j) { var o = mkBy(j); return o && o.done && o.run !== 'front' && (o.run === 'plain' ? 'plain' : 'frame') === V.rear(); })) V.setRear(q.back);
    if (k === CARD) { var ks = Object.keys(CARDS); CARD = ks.length ? ks[ks.length - 1] : null; }
    onMarks(); partless(); V.redraw();
  }
  document.addEventListener('pointerdown', function (e) { DOWN = { x: e.clientX, y: e.clientY }; }, true);
  document.addEventListener('pointerup', function (e) {                // a click elsewhere closes the card (before the click itself: a part clicked is then selected as usual)
    if (!CARD || !DOWN || Math.hypot(e.clientX - DOWN.x, e.clientY - DOWN.y) > 5) return;
    if (e.target.closest && e.target.closest('.wcard,.wmb,.wti,[data-task],#sneeds,#chf,#chsn,#lb')) return;
    if (e.target === V.canvas && e.button === 0) {                    // (round 2) on the bare canvas the click only closes the card: the selection put back stays (the viewer's
      var r = V.canvas.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top;          // empty-canvas click would clear it); on a part it selects that part
      if (!(V.pickMany ? V.pickMany([[x, y]])[0] : V.raycast(x, y))) e.preventDefault();
    }
    closeCard(CARD);
  }, true);
  function cardUp() { Object.keys(CARDS).forEach(function (j) { var q = CARDS[j]; if (!q.down) return; q.down = false; if (q.later) { q.later = 0; setTimeout(function () { cardRender(j); }, 0); } }); }          // (after the click itself)
  document.addEventListener('pointerup', cardUp, true); document.addEventListener('pointercancel', cardUp, true);
  function onMarks() { [].forEach.call(document.querySelectorAll('.wmb[data-mk]'), function (b) { b.classList.toggle('on', !!CARDS[b.getAttribute('data-mk')]); }); }
  function cardsRender() { Object.keys(CARDS).forEach(function (k) { cardRender(k); }); }
  function cardRender(k, force) {
    var m = cardModel(k), q = CARDS[k]; if (!q) return; if (!m) { closeCard(k); return; }
    var c = q.el; if (q.down) q.later = 1; else c.innerHTML = cardHTML(m);          // (12 Dec, NEXT 5.8) a press on the card: written anew once it ends (cardUp), never its buttons under the press
    if (q.placed) return; q.placed = true;                            // (placed once, beside its circle or its item; then where the owner drops it)
    var el = MKEL[k], it = m.kind === 'task' && document.querySelector('#wtl [data-task="' + m.task.id + '"]'), vr = $('view').getBoundingClientRect(), W = vr.width, H = vr.height, x = 12, y = 12, rb = null;
    if (el && !el.b.hidden) rb = el.b.getBoundingClientRect(); else if (it) rb = it.getBoundingClientRect();
    if (rb) { x = rb.right - vr.left + 10; y = rb.top - vr.top - 10; if (x + 264 > W) x = rb.left - vr.left - 270; }
    c.style.left = Math.max(8, Math.min(W - 268, x)) + 'px'; c.style.top = Math.max(8, Math.min(H - c.offsetHeight - 8, y)) + 'px';
    c.addEventListener('load', function () { var v = $('view').clientHeight; if (c.offsetTop + c.offsetHeight > v - 8) c.style.top = Math.max(8, v - c.offsetHeight - 8) + 'px'; }, true);          // (its picture came: still inside the view)
  }
  function cardDrag(e) {                                              // drag a card by its header anywhere inside the 3D view
    var c = e.currentTarget, id = e.pointerId; if (!e.target.closest('.wc1') || e.button !== 0) return;
    var x0 = e.clientX - c.offsetLeft, y0 = e.clientY - c.offsetTop, v = $('view'); front(c.getAttribute('data-card')); c.classList.add('drag'); e.preventDefault();
    function mv(ev) { if (ev.pointerId !== id) return; c.style.left = Math.max(0, Math.min(v.clientWidth - c.offsetWidth, ev.clientX - x0)) + 'px'; c.style.top = Math.max(0, Math.min(v.clientHeight - 30, ev.clientY - y0)) + 'px'; V.redraw(); }
    function up(ev) { if (ev.pointerId !== id) return; window.removeEventListener('pointermove', mv); window.removeEventListener('pointerup', up); c.classList.remove('drag'); }
    window.addEventListener('pointermove', mv); window.addEventListener('pointerup', up);
  }
  function stressView(m) {                                            // a finished run's part: X-ray with its stress colours, the viewer's SHOW ITS STRESS (X-ray only: no map of this design)
    var want = m.run === 'plain' ? 'plain' : 'frame', id = V.has(m.part) ? m.part : ((V.parts.filter(function (p) { return p.base === m.part; })[0] || {}).id);
    if (m.run !== 'front' && V.rear && V.rear() !== want) { if (CARDS[m.key]) CARDS[m.key].back = V.rear(); V.setRear(want); }          // (its card closed: the plates come back)
    if (!id) return;
    var sel = V.selected(), mine = !XOWN && !!sel && sel.split('@')[0] === String(m.part).split('@')[0];          // (the owner had picked this part: closing the card leaves it to the owner)
    if (!mine) { if (!XOWN) { var c = V.cam; XOWN = { cards: {}, cam: { yaw: c.yaw, pitch: c.pitch, dist: c.dist, target: c.target.slice(), fov: c.fov, ortho: !!V.state.ortho } }; } XOWN.cards[m.key] = 1; }
    INCARD = true; try { V.select(id); if (!m.older) V.showStress(true); if (V.xray() !== id) { V.setXray(true); if (V.frame) V.frame([id]); } } finally { INCARD = false; }          // (the card frames its part itself: X-ray never moves the camera)
  }
  function xrayBack(k) {                                              // the last card that X-rayed its part closes: deselect, X-ray off, the camera where it was before (as closing the part)
    if (!XOWN || !XOWN.cards[k]) return; delete XOWN.cards[k]; if (Object.keys(XOWN.cards).length) return;
    var o = XOWN.cam; XOWN = null; INCARD = true; try { V.select(null); V.setXray(false); } finally { INCARD = false; }          // (10 Dec: X-ray outlives a selection change: the card ends its own)
    V.setOrtho(o.ortho); var c = V.cam; c.yaw = o.yaw; c.pitch = o.pitch; c.dist = o.dist; c.target = o.target.slice(); c.fov = o.fov; V.redraw();
  }
  function ringSVG(m, r) {                                            // the progress ring (dashed: no progress declared)
    var c = 2 * Math.PI * r, f = m.prog == null ? 1 : Math.max(0.04, Math.min(1, m.prog)), s = 2 * r + 8;
    return '<svg viewBox="0 0 ' + s + ' ' + s + '" aria-hidden="true"><circle class="bg" cx="' + s / 2 + '" cy="' + s / 2 + '" r="' + r + '"/><circle class="pr" cx="' + s / 2 + '" cy="' + s / 2 + '" r="' + r + '"' + (m.jc && m.col === 'a' ? ' style="stroke:' + m.jc + '"' : '') + (m.prog == null ? ' stroke-dasharray="3 3"' : ' stroke-dasharray="' + (f * c).toFixed(1) + ' ' + c.toFixed(1) + '"') + '/></svg>';
  }
  function svgI(name) { return UIKit.icon(name); }          // (the kit's icons, ui-kit.js)
  var XBTN = '<button class="ib x" type="button" data-c="close" aria-label="Close" title="Close (Esc)">' + UIKit.icon('close') + '</button>';
  function cardHTML(m) {
    if (m.kind === 'task') return taskCardHTML(m);
    var att = TCHIPS.some(function (c) { return c.id === chipId(m); });          // (a finished run's failing part, an open issue: MESSAGE attaches it to the chat; OPEN)
    var h = XBTN + '<div class="wc1"><span class="rg wmb ' + m.col + '">' + ringSVG(m, 17) + '<b>' + (m.ring != null ? m.ring : m.glyph || '…') + '</b></span><div><h4>' + esc(m.title || m.who) + '</h4><p class="wnow">' + esc(m.line || m.what || '') + '</p></div></div>' +
      '<p class="wmeta">' + esc(m.who + ' · ' + String(m.state) + ' · ' + hhmm(m.since)) + '</p>';
    if (m.kind === 'stress') h += numbersHTML(m);
    return h + '<div class="wca"><button class="ib" type="button" data-c="msg" title="' + (att ? 'Attached to the chat' : 'Message: attach to the chat') + '" aria-label="Message" aria-pressed="' + att + '">' + svgI('chat') + '</button>' +
      '<button class="ib" type="button" data-c="open" title="' + (m.kind === 'stress' ? 'Open in Analysis' : 'Open the issue') + '" aria-label="Open">' + svgI('open') + '</button></div><p class="err" id="wc-err"></p>';
  }
  function taskCardHTML(m) {                                          // the task: title, what happens now, its tab, state and since when, its parts, its cases, its newest picture; PAUSE and MESSAGE
    var t = m.task, pz = m.pause, open = taskOpen(t), pct = m.prog != null ? Math.round(m.prog * 100) + '%' : pz ? 'II' : open ? '…' : t.state === 'done' ? '✓' : '✕', at = open ? t.since : t.ended || t.updated;
    var names = nameList(t.parts), att = TCHIPS.some(function (c) { return c.id === t.id; }), canPause = open && pauseTargets(t).length;
    var turn = open && /^job\.chat-\d+$/.test(t.id), held = turn && stopping(queueWork());          // (15 Dec) the running turn's card: the chat's STOP beside Pause
    var h = XBTN + '<div class="wc1"><span class="rg wmb ' + m.col + (m.auto ? ' spin' : '') + '">' + ringSVG(m, 17) + '<b>' + pct + '</b></span><div><h4>' + esc(m.title) + '</h4><p class="wnow">' + esc(open ? t.now || '' : t.result || t.now || '') + '</p></div></div>' +
      '<p class="wmeta">' + esc([t.builder ? 'Builder work' : TABN[t.ws] || '', pz ? 'paused until ' + hhmm(pz.until) : STATEW[t.state], (open ? 'since ' : 'ended ') + hhmm(at) + ' (' + ago(at) + ')'].filter(Boolean).join(' · ')) + '</p>' +
      (names.length ? '<p class="wparts" title="' + esc(names.join(', ')) + '">' + esc(names.slice(0, 6).join(', ')) + (names.length > 6 ? ' +' + (names.length - 6) : '') + '</p>' : '');
    if (t.cases || (t.half || []).length) h += taskCasesHTML(t);
    if (t.pic) h += t.pic.img ? '<button type="button" class="wpic1" data-tpic="1" title="' + esc(((t.pic.meta || {}).what || nameOf(t.pic)) + ' · full screen') + '"><img alt="' + esc((t.pic.meta || {}).what || 'The newest picture of this task') + '" src="' + esc(imgURL(t.pic, 't')) + '"></button>' : '<p class="wparts">' + esc(String(t.pic.file || '').split('/').pop()) + '</p>';
    h += '<div class="wca"><button class="ib' + (pz ? ' pz' : '') + '" type="button" data-c="' + (pz ? 'resume' : 'pause') + '" title="' + (pz ? 'Resume' : canPause ? 'Pause the work on this task' : 'Nothing to pause: no agent works on it') + '" aria-label="' + (pz ? 'Resume' : 'Pause') + '"' + (canPause || pz ? '' : ' disabled') + '>' + svgI(pz ? 'play' : 'pause') + '</button>' +
      (turn ? '<button class="ib" type="button" data-c="stop" title="' + (held ? 'Stopping after the current step' : 'Stop') + '" aria-label="' + (held ? 'Stopping after the current step' : 'Stop') + '"' + (held ? ' disabled' : '') + '>' + svgI('stop') + '</button>' : '') +
      '<button class="ib" type="button" data-c="msg" title="' + (att ? 'Attached to the chat' : 'Message: attach this task to the chat') + '" aria-label="Message" aria-pressed="' + att + '">' + svgI('chat') + '</button></div>';
    return h + '<p class="err" id="wc-err"></p>';
  }
  function taskCasesHTML(t) {                                         // a stress task: its cases done so far, the failing first (the others are solving or waiting)
    var C = t.cases || {}, O = { fail: 0, error: 1, done: 2, pass: 3 }, sh = function (n) { return String(n).replace(/, left side/g, ' L').replace(/, right side/g, ' R').replace(/, highest clamping/g, ' ↑'); };
    var all = Object.keys(C).map(function (k) { return { i: +String(k).split(':')[1] || 0, c: C[k] || {} }; }), rows = all.filter(function (r) { return r.c.state !== 'running'; }), run = all.length - rows.length;
    rows.sort(function (a, b) { return ((O[a.c.result] != null ? O[a.c.result] : 4) - (O[b.c.result] != null ? O[b.c.result] : 4)) || ((a.c.margin != null ? +a.c.margin : 9) - (b.c.margin != null ? +b.c.margin : 9)) || a.i - b.i; });
    if (!rows.length) return '<p class="mt">' + (run ? run + ' case' + (run > 1 ? 's' : '') + ' solving, none done yet' : 'No case done yet') + '</p>';
    return '<div class="sn"><div class="mt"><span>CASE</span><span>RESULT</span></div>' + rows.slice(0, 8).map(function (r) {
      var e = r.c, res = e.result === 'pass' || e.result === 'fail' ? '<span class="' + (e.result === 'pass' ? 'g' : 'r') + '">' + e.result.toUpperCase() + (e.margin != null ? ' ' + (+e.margin).toFixed(2) : '') + '</span>' : '<span class="' + (e.state === 'failed' || e.result === 'error' ? 'r' : 'z') + '">' + (e.state === 'failed' || e.result === 'error' ? 'ERROR' : 'DONE') + '</span>';
      return '<div><span title="' + esc(e.case || '') + '">' + esc(sh(e.case || 'case ' + r.i)) + '</span><span>' + res + '</span></div>';
    }).join('') + (rows.length > 8 ? '<div class="mt"><span>+' + (rows.length - 8) + ' more</span><span></span></div>' : '') + '</div>';
  }
  function numbersHTML(m) {                                           // a finished run's part: its cases (the worst first)
    var rows = [], sh = function (n) { return String(n).replace(/, left side/g, ' L').replace(/, right side/g, ' R').replace(/, highest clamping/g, ' ↑'); };
    (m.rows || []).slice(0, 10).forEach(function (q) { rows.push([q[0], '<span class="' + (q[3] ? 'g' : 'r') + '">' + (q[1] / q[2]).toFixed(2) + '</span>']); });
    if (!rows.length) return '';
    return '<div class="sn"><div class="mt"><span>CASE</span><span>OF NEED</span></div>' + rows.map(function (r) { return '<div><span title="' + esc(r[0]) + '">' + esc(sh(r[0])) + '</span><span>' + r[1] + '</span></div>'; }).join('') + '</div>';
  }
  function nameList(ids, max) {                                       // (round 2) part names, each once: two of one bought part read 'Deck bracket ×2'
    var L = [], c = {};
    (ids || []).forEach(function (i) { var n = V.known(i) ? V.label(i) : i; if (!(n in c)) { c[n] = 0; L.push(n); } c[n]++; });
    L = L.map(function (n) { return c[n] > 1 ? n + ' ×' + c[n] : n; }); return max ? L.slice(0, max) : L;
  }
  function pauseTargets(t) { return (t.by || []).filter(function (b) { return b.sid || b.actor === 'project'; }); }          // (the agents PAUSE holds: by sid; a project's own agent by its actor)
  function cardClick(e) {
    var ce = e.currentTarget, k = ce.getAttribute('data-card'), m = cardModel(k); if (!m) return;
    var b = e.target.closest('[data-tpic]'); if (b && m.task && m.task.pic && m.task.pic.img) { bigPic(m.task.pic); return; }
    b = e.target.closest('[data-check]'); if (b) { toggleMeasuredPoints(b.dataset.check); return; }
    b = e.target.closest('[data-c]'); if (!b || b.disabled) return;
    var a = b.getAttribute('data-c'), t = m.task, err = function (s) { var x = $('wc-err'); if (x) x.textContent = s; };
    if (a === 'close') { closeCard(k); return; }
    if (a === 'msg') { attachChip(m); cardRender(k, true); return; }
    if (a === 'open') { if (m.kind === 'stress') V.setWs('analysis'); else if (m.issue) openIssue(m.issue); return; }
    if (!t) return;
    if (a === 'stop') { chatStop(true); cardRender(k, true); return; }          // (15 Dec: the same STOP as the chat's: the project's agent work)
    if (a === 'pause') post('/api/control', { action: 'pause', task: t.id, targets: pauseTargets(t), label: t.title, parts: (t.parts || []).slice(0, 40), minutes: 30 })
      .then(function (j) { CTRL = j; var p = (j.pauses || []).filter(function (x) { return x.task === t.id; })[0]; if (p) t.paused = { id: p.id, until: p.until, task: t.id }; soon(); cardRender(k, true); }).catch(function (er) { err('Not paused: ' + er.message); });
    else if (a === 'resume') post('/api/control', { action: 'resume', task: t.id, targets: pauseTargets(t), label: t.title })          // (round 2: also a pause made from another task of the same agent)
      .then(function (j) { CTRL = j; t.paused = null; soon(); cardRender(k, true); }).catch(function (er) { err('Not resumed: ' + er.message); });
  }
  // ---------------- (10 Dec) MESSAGE: the task goes to the main chat (the coordinator) as a chip on the message being written, like an attached file; several can be
  // attached and each removed; on send its hidden context (the task, its tab and parts, the agents and jobs serving it) goes with the message ----------------
  var TCHIPS = [];
  function chipId(m) { return m.kind === 'task' ? m.task.id : String(m.key).replace(/[^A-Za-z0-9_.-]+/g, '.').slice(0, 90); }
  function attachParts(ids, label, group, seen) {                     // (11 Dec) right click > Chat about this: the component(s) as a chip on the message being written
    ids = (ids || []).filter(Boolean); if (!ids.length) return;          // seen: the view they were attached from, sent beside a project message (chipViews), never shown
    var id = 'part.' + ids.slice(0, 3).join('.').replace(/[^A-Za-z0-9_.-]+/g, '.').slice(0, 80) + (ids.length > 3 ? '.' + ids.length : '');
    var had = TCHIPS.filter(function (c) { return c.id === id; })[0];
    if (had) { if (seen) had.seen = seen; }          // (attached again from another view: the newest view goes)
    else TCHIPS.push({ kind: 'part', id: id, title: label || V.label(ids[0]), ws: V.ws ? V.ws() : '', parts: ids.slice(0, 40), count: ids.length, by: [], jobs: [], group: group || '',
      names: ids.length > 1 ? nameList(ids.filter(V.known), 3) : [], seen: seen || undefined });
    snapChips(); chatOpen();
  }
  function chipViews(T) {                                             // the views the attached parts were seen in: beside the message for the agent, never in its words
    return T.filter(function (c) { return c.kind === 'part' && c.seen; }).map(function (c) { return Object.assign({ parts: c.parts, count: c.count, title: c.title }, c.seen); });
  }
  function chipContext(c) { var o = Object.assign({}, c); delete o.seen; return o; }          // (a chip's context for the coordinator, as it always was)
  function attachChip(m) {
    var id = chipId(m), t = m.task || {};
    if (!TCHIPS.some(function (c) { return c.id === id; })) TCHIPS.push({ id: id, title: m.title, ws: t.builder ? 'builder' : t.ws || m.ws || '', parts: (t.parts || m.parts || []).slice(0, 20), by: (t.by || []).slice(0, 6), jobs: (t.jobs || []).slice(0, 6),
      names: nameList((t.parts || m.parts || []).filter(V.known), 3) });
    snapChips(); chatOpen();
  }
  function chipText(T) {                                              // the console and a project's chat read the same context as words under the message
    return T.map(function (c) { if (c.kind === 'request') return '[Request attached: "' + c.title + '"' + (c.context ? ' · ' + c.context : '') + ']';
      if (c.kind === 'part') return '[Component attached: "' + c.title + '" · parts ' + c.parts.join(', ') + (c.group ? ' · group ' + c.group : '') + (c.count > c.parts.length ? ' · count ' + c.count : '') + ']';
      return '[Task attached: "' + c.title + '" · task ' + c.id + (c.ws ? ' · ' + (c.ws === 'builder' ? 'builder work' : c.ws + ' tab') : '') + (c.parts.length ? ' · parts ' + c.parts.join(', ') : '') +
      (c.by.length ? ' · served by ' + c.by.map(function (b) { return b.sid + (b.label ? ' (' + b.label + ')' : ''); }).join(', ') : '') + (c.jobs.length ? ' · jobs ' + c.jobs.join(', ') : '') + ']'; }).join('\n');
  }
  function chipHTML(c, i) {                                           // a task chip: on the message being written (i: its place, removable) or on a message sent
    var said = function (n) { return String(n).replace(/ ×\d+$/, ''); }, P = c.parts || [];          // (12 Dec, MF14: a chip names each part once: never its title again)
    var nm = (c.names || nameList(P.filter(V.known), 3)).filter(function (n) { return said(n) !== said(c.title); });
    var tip = c.kind === 'request' ? c.title + (c.context ? ' · ' + c.context : '') : c.kind === 'part' ? c.title + ' · ' + (c.count > 1 ? c.count + ' components: ' : 'id ') + P.slice(0, 4).join(', ') + (P.length > 4 || c.count > P.length ? ' …' : '') + (c.group ? ' · ' + c.group : '')          // (11 Dec: the ids it carries, to check)
      : c.title + (nm.length ? ' · ' + nm.join(', ') : '');
    return '<span class="sn tchip" title="' + esc(tip) + '">' + UIKit.icon('task') + '<span><b>' + esc(c.title) + '</b>' + (nm.length ? ' · ' + esc(nm.join(', ')) : '') + '</span>' +
      (i == null ? '' : '<button type="button" data-tchip="' + i + '"' + (sending ? ' disabled' : '') + ' aria-label="Remove ' + esc(c.title) + '">×</button>') + '</span>';
  }
  function feedback(f) {                                              // MOVE's SEND AS FEEDBACK (review8.js): to the worker on that part, else the main session
    if (!LIVE) return Promise.reject(new Error('the page is not live (start v10/work/serve.py)'));
    var m = PULSEBY[f.id.split('@')[0]] || PULSEBY[f.id], by = m && m.task.by && m.task.by[0];          // (10 Dec: the task on that part: the agent serving it, else the main session)
    var tg = by && by.sid ? { sid: by.sid, actor: by.actor || 'claude', main: !!by.main, label: m.title } : mainTarget();
    if(projectConsole()){
      return fetch(f.snapshot).then(r=>r.blob()).then(file=>projectWrite(base+'upload?name=CAD-review.png',{method:'POST',body:file})).then(async r=>{
        const info=await r.json();if(!r.ok)throw Error(info.error || 'Upload failed');
        await sendProject(f.description,[{id:info.id}]);return project?.name || 'Folding Board';
      });
    }
    return post('/api/inbox',{to:tg,parts:f.sources,text:f.description,sketch:f.snapshot}).then(j=>{INBOX.push(j);soon();return tg.label;});
  }

  // ---------------- markup: a pen on the view or on the model ----------------
  var MK = { on: false, mode: 'view', color: 'red', width: 4, erase: false, s2: [], s3: [], order: [], redo: [], cur: null, issue: null, last: null };
  var mk, g2;
  function markupInit() {
    mk = $('mk'); g2 = mk.getContext('2d');
    $('pen').addEventListener('click', function () { penOn(!MK.on); });
    seg('pcol', 'data-c', function (v) { MK.color = v; }); seg('pw', 'data-w', function (v) { MK.width = +v; }); seg('pmode', 'data-m', function (v) { MK.mode = v; });
    mark('pcol', 'data-c', MK.color); mark('pw', 'data-w', String(MK.width)); mark('pmode', 'data-m', MK.mode);
    $('perase').addEventListener('click', function () { MK.erase = !MK.erase; $('perase').setAttribute('aria-pressed', MK.erase ? 'true' : 'false'); mk.classList.toggle('erase', MK.erase); });
    $('pundo').addEventListener('click', mkUndo); $('predo').addEventListener('click', mkRedo);
    $('pclear').addEventListener('click', function () { if (!MK.s2.length && !MK.s3.length) return; MK.order.push({ t: 'clear', s2: MK.s2, s3: MK.s3 }); MK.redo = []; MK.s2 = []; MK.s3 = []; drawOverlay(); });
    document.addEventListener('keydown', function (e) {               // (6 Dec) Cmd/Ctrl-Z undo, Cmd/Ctrl-Shift-Z or Ctrl-Y redo, Esc leaves MARKUP
      if (!MK.on || e.isComposing || e.composedPath().some(n=>n.isContentEditable || n.matches?.('input,textarea,select,[role=textbox]'))) return;
      var k = (e.key || '').toLowerCase(), mod = e.metaKey || e.ctrlKey;
      if (mod && k === 'z' && !e.shiftKey) mkUndo(); else if (mod && ((k === 'z' && e.shiftKey) || (k === 'y' && e.ctrlKey))) mkRedo(); else if (k === 'escape') penOn(false); else return;
      e.preventDefault(); e.stopPropagation();
    }, true);
    V.onFrame(drawOverlay);
    mk.addEventListener('pointerdown', down); mk.addEventListener('pointermove', move); mk.addEventListener('pointerup', up); mk.addEventListener('pointercancel', up);
    if (HASH.pen) penOn(true);
  }
  function mkList(s) { return s.kind === '2d' ? MK.s2 : MK.s3; }
  function mkDrop(s) { var L = mkList(s), i = L.indexOf(s); if (i >= 0) L.splice(i, 1); }
  function mkUndo() {                                                 // the last stroke, erasing or clearing, taken back
    var o = MK.order.pop(); if (!o) return;
    if (o.t === 'clear') { MK.s2 = o.s2.concat(MK.s2); MK.s3 = o.s3.concat(MK.s3); } else if (o.t === 'erase') o.items.forEach(function (s) { mkList(s).push(s); }); else mkDrop(o.s);
    MK.redo.push(o); drawOverlay();
  }
  function mkRedo() {
    var o = MK.redo.pop(); if (!o) return;
    if (o.t === 'clear') { o.s2 = MK.s2; o.s3 = MK.s3; MK.s2 = []; MK.s3 = []; } else if (o.t === 'erase') o.items.forEach(mkDrop); else mkList(o.s).push(o.s);
    MK.order.push(o); drawOverlay();
  }
  function penOn(on) { MK.on = !!on; $('pen').setAttribute('aria-pressed', on ? 'true' : 'false'); var fp = $('flyp'); fp.hidden = !on; if (on) fp.style.top = Math.max(6, $('pen').getBoundingClientRect().top - $('view').getBoundingClientRect().top) + 'px'; mk.classList.toggle('on', MK.on); if (!on) { MK.erase = false; $('perase').setAttribute('aria-pressed', 'false'); mk.classList.remove('erase'); } }
  function seg(id, attr, set) { $(id).addEventListener('click', function (e) { var b = e.target.closest('[' + attr + ']'); if (!b) return; set(b.getAttribute(attr)); mark(id, attr, b.getAttribute(attr)); }); }
  function mark(id, attr, v) { [].forEach.call($(id).querySelectorAll('[' + attr + ']'), function (b) { b.setAttribute('aria-pressed', b.getAttribute(attr) === v ? 'true' : 'false'); }); }
  function rel(e) { var r = mk.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top }; }
  function r1(a) { return a.map(function (v) { return Math.round(v * 10) / 10; }); }
  function add3(p) { var h = V.raycast(p.x, p.y); if (!h) return; var c = MK.cur; c.points.push(r1(h.world)); c.local.push(r1(h.local)); c.bodies.push(h.body); if (c.parts.indexOf(h.id) < 0) c.parts.push(h.id); }
  function down(e) {
    if (!MK.on) return; e.preventDefault(); try { mk.setPointerCapture(e.pointerId); } catch (err) { /* a pointer that is gone */ } var p = rel(e); MK.last = p;
    if (MK.erase) { MK.cur = { erasing: true, op: { t: 'erase', items: [] } }; eraseAt(p); return; }
    var W = mk.clientWidth, H = mk.clientHeight;
    MK.cur = MK.mode === 'view' ? { kind: '2d', color: MK.color, width: MK.width, points: [[Math.round(p.x / W * 1e4) / 1e4, Math.round(p.y / H * 1e4) / 1e4]] }
      : { kind: '3d', color: MK.color, width: MK.width, points: [], local: [], bodies: [], parts: [] };
    if (MK.cur.kind === '3d') add3(p);
    drawOverlay();
  }
  function move(e) {
    if (!MK.on || !MK.cur) return; var p = rel(e), d = Math.hypot(p.x - MK.last.x, p.y - MK.last.y);
    if (MK.cur.erasing) { eraseAt(p); return; }
    if (d < (MK.cur.kind === '3d' ? 4 : 1.5)) return; MK.last = p;
    if (MK.cur.kind === '2d') MK.cur.points.push([Math.round(p.x / mk.clientWidth * 1e4) / 1e4, Math.round(p.y / mk.clientHeight * 1e4) / 1e4]); else add3(p);
    drawOverlay();
  }
  function up() {
    var c = MK.cur; MK.cur = null; if (!c) return;
    if (c.erasing) { if (c.op.items.length) { MK.order.push(c.op); MK.redo = []; } return; }
    if (c.points.length) { mkList(c).push(c); MK.order.push({ t: 'add', s: c }); MK.redo = []; }
    drawOverlay();
  }
  function screenPts(s, W, H) {                                       // a stroke on the screen now: [[x, y] or null]
    if (s.kind === '2d' || !s.local) return s.points.map(function (q) { return [q[0] * W, q[1] * H]; });
    return s.local.map(function (q, i) { return V.bodyToScreen(s.bodies[i], q); });
  }
  function eraseAt(p) {
    var W = mk.clientWidth, H = mk.clientHeight, near = function (s) {
      var P = screenPts(s, W, H);
      for (var i = 0; i < P.length; i++) { var a = P[i], b = P[i + 1] || a; if (!a || !b) continue; var dx = b[0] - a[0], dy = b[1] - a[1], L = dx * dx + dy * dy, t = L ? Math.max(0, Math.min(1, ((p.x - a[0]) * dx + (p.y - a[1]) * dy) / L)) : 0; if (Math.hypot(a[0] + t * dx - p.x, a[1] + t * dy - p.y) < 9) return true; }
      return false;
    };
    var gone = MK.s2.concat(MK.s3).filter(near); if (!gone.length) return;
    gone.forEach(mkDrop); if (MK.cur && MK.cur.op) MK.cur.op.items = MK.cur.op.items.concat(gone); drawOverlay();
  }
  function drawOverlay() {
    if (!mk) return;
    var dpr = Math.min(2, window.devicePixelRatio || 1), W = mk.clientWidth, H = mk.clientHeight, w = Math.max(1, Math.round(W * dpr)), h = Math.max(1, Math.round(H * dpr));
    if (mk.width !== w || mk.height !== h) { mk.width = w; mk.height = h; }
    g2.setTransform(dpr, 0, 0, dpr, 0, 0); g2.clearRect(0, 0, W, H); g2.lineCap = 'round'; g2.lineJoin = 'round';
    function stroke(s, dim) {
      var P = screenPts(s, W, H); g2.strokeStyle = colOf(s.color); g2.fillStyle = g2.strokeStyle; g2.lineWidth = s.width || 4; g2.globalAlpha = dim ? 0.85 : 1;
      var open = false; g2.beginPath();
      P.forEach(function (q, i) { if (!q) { open = false; return; } if (!open) { g2.moveTo(q[0], q[1]); open = true; if (!P[i + 1]) g2.lineTo(q[0] + 0.01, q[1]); } else g2.lineTo(q[0], q[1]); });
      g2.stroke();
      if (s.kind === '3d') P.forEach(function (q, i) { if (q && (i === 0 || i === P.length - 1)) { g2.beginPath(); g2.arc(q[0], q[1], (s.width || 4) * 0.9, 0, 6.3); g2.fill(); } });          // a 3D stroke's ends: dots on the part
      g2.globalAlpha = 1;
    }
    if (MK.issue) (MK.issue.strokes2d || []).concat(MK.issue.strokes3d || []).forEach(function (s) { stroke(s, true); });
    MK.s2.forEach(function (s) { stroke(s); }); MK.s3.forEach(function (s) { stroke(s); }); if (MK.cur && MK.cur.points && MK.cur.points.length) stroke(MK.cur);
  }
})();
