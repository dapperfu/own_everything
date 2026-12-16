/* compute.js (11 Dec) — where heavy work runs, in the page (the server side: v10/work/compute.py).
   SETTINGS > COMPUTE: This computer (its cores, its memory, what runs on it now), the default; then the servers the owner added, one row each
   (its cost per hour, its spending against its cap, its state; TEST, START or STOP for a cloud server, edit); ADD A SERVER opens a pop-up: an SSH host,
   or a cloud instance its provider starts and stops (AWS with the owner's own profile, or the owner's own commands). A fresh install shows only This computer and
   ADD A SERVER: nothing else here speaks of servers. (12 Dec) Under This computer, the platform's services it runs: the slicer, once enabled in
   Settings > Workshop (its gear opens it there).
   ANALYSIS (the board): (12 Dec) the force bar over the 3D (load-edit.js: RUN THIS CASE) opens a pop-up that asks for the run's name, then says where the run
   goes (This computer, or a server), how long it should take and what it
   should cost (from past runs: seconds per case and the cost per hour), and what the server has cost so far against its cap; its settings icon opens
   Settings at COMPUTE over it (11 Dec evening: settings.js, one place per setting), read again when Settings closes. The run itself is a task
   (Activity, and its line in Analysis says where it runs and how far it is: work8.js). Pop-ups by the dialog standard (dialogs.js).
   (12 Dec) A place that cannot take the run (This computer with less memory than a case needs, a server at its cap) shows why and cannot be chosen;
   START is then disabled, and CANCEL has the focus whenever the chosen place is blocked or warned about. */
(function () {
  'use strict';
  if (!/^https?:$/.test(location.protocol) || !window.BoardDialogs) return;
  var project = (window.BOARD || {}).project || null, pid = (project && project.id) || '';
  var API = project ? '/p/' + encodeURIComponent(pid) + '/work/compute' : '/api/compute';
  var S = null, SETEL = null, BUSY = {}, NOTE = {};
  var D = window.BoardDialogs;
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function svg(name) { return UIKit.icon(name); }          // (the kit's icons, ui-kit.js)
  var I = { edit: 'edit', test: 'test', power: 'power', gear: 'options' };          // (gear: the settings icon of Manufacturing, one function one icon)
  function token() { var m = document.querySelector(project ? 'meta[name=project-token]' : 'meta[name=board-token]'); return (m && m.content) || ''; }
  function get() {
    return fetch(API, { cache: 'no-store', credentials: 'same-origin' }).then(function (r) { return r.json().then(function (j) { if (!r.ok) throw new Error(j.error || 'HTTP ' + r.status); return j; }); });
  }
  function post(path, body) {
    var h = { 'Content-Type': 'application/json' }; h[project ? 'X-Project-Token' : 'X-Board-Token'] = token();
    return fetch(API + path, { method: 'POST', headers: h, body: JSON.stringify(body || {}), credentials: 'same-origin' }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) { if (!r.ok) throw new Error(j.reload ? 'reload the page (the server restarted)' : j.error || 'HTTP ' + r.status); return j; });
    });
  }
  function money(v) { return v == null ? '' : '$' + (v >= 100 ? Math.round(v).toLocaleString('en-US') : (+v).toFixed(2)); }
  function dur(s) {
    if (s == null) return '';
    if (s < 90) return 'about ' + Math.max(1, Math.round(s)) + ' s';
    if (s < 5400) return 'about ' + Math.round(s / 60) + ' min';
    var h = Math.floor(s / 3600), m = Math.round((s - h * 3600) / 60); return 'about ' + h + ' h' + (m ? ' ' + m + ' min' : '');
  }
  function kindLabel(t) { return t.kind === 'ssh' ? 'SSH host' : t.kind === 'cloud' ? (t.provider === 'aws' ? 'AWS instance' : 'cloud instance') : t.kind === 'mock' ? 'mock server' : ''; }

  // ---------------- Settings > Compute (its tab: settings.js) ----------------
  if (window.BoardSettings) BoardSettings.tab('compute', { label: 'Compute', order: 50, html: function () {
    return '<div id="set-compute"><div class="cp-rows"><div class="sg"><label>This computer</label><span class="muted">reading…</span></div></div></div>';
  } });
  function load() { return get().then(function (j) { S = j; render(); return j; }); }
  function render() {
    var host = SETEL && SETEL.isConnected ? SETEL.querySelector('#set-compute .cp-rows') : null; if (!host || !S) return;
    var a = document.activeElement, keep = a && host.contains(a) ? a.getAttribute('data-cp') + '|' + (a.getAttribute('data-id') || '') : '';
    var m = S.machine || {}, here = (m.running || []).map(function (j) { return j.title; }).join('\n');
    var h = '<div class="sg cp-local"><label>This computer</label><span title="' + esc(here) + '">' + esc([m.cores ? m.cores + ' cores' : '', m.memory_gb ? m.memory_gb + ' GB' : '', m.n_running ? m.n_running + ' running' : 'idle'].filter(Boolean).join(' · ')) + '</span><span class="cp-tag">DEFAULT</span></div>';
    // (12 Dec) what this computer runs for the platform: the slicer once it is enabled (Settings > Workshop sets it up; the gear opens it there)
    (m.services || []).forEach(function (v) {
      h += '<div class="sg cp-service" data-service="' + esc(v.id) + '"><label>' + esc(v.name) + '</label><span title="' + esc(v.detail + ' · ' + v.state) + '">' +
        esc(v.detail + ' · ' + v.state) + '</span><span class="cp-acts"><button class="ib" type="button" data-cp="service" data-id="' + esc(v.id) +
        '" title="Its settings, in Workshop" aria-label="' + esc(v.name) + ' settings">' + svg(I.gear) + '</button></span></div>';
    });
    (S.targets || []).forEach(function (t) {
      var cap = t.cap_usd != null ? money(t.spent_usd) + ' of ' + money(t.cap_usd) : money(t.spent_usd) + ' spent', st = t.busy ? 'running a stress test' : t.power || '';
      var note = NOTE[t.id] || (t.tested ? (t.tested.ok ? '' : '✕ ') + t.tested.message : '');
      h += '<div class="sg cp-server" data-server="' + esc(t.id) + '"><label title="' + esc(t.name + ' · ' + kindLabel(t)) + '">' + esc(t.name) + '</label>' +
        '<span title="' + esc([t.usd_h ? money(t.usd_h) + '/h' : '', cap, st, note].filter(Boolean).join(' · ')) + '">' + esc([t.usd_h ? money(t.usd_h) + '/h' : '', cap, st].filter(Boolean).join(' · ')) + '</span><span class="cp-acts">' +
        '<button class="ib" type="button" data-cp="test" data-id="' + esc(t.id) + '" title="Test the connection" aria-label="Test the connection to ' + esc(t.name) + '"' + (BUSY[t.id] ? ' disabled' : '') + '>' + svg(I.test) + '</button>' +
        (t.kind === 'cloud' || t.kind === 'mock' ? '<button class="ib" type="button" data-cp="power" data-id="' + esc(t.id) + '" data-on="' + (t.power === 'running' ? '0' : '1') + '" title="' + (t.power === 'running' ? 'Stop it' : 'Start it') + '" aria-label="' + (t.power === 'running' ? 'Stop ' : 'Start ') + esc(t.name) + '"' + (BUSY[t.id] || t.busy ? ' disabled' : '') + '>' + svg(I.power) + '</button>' : '') +
        '<button class="ib" type="button" data-cp="edit" data-id="' + esc(t.id) + '" title="Change it" aria-label="Change ' + esc(t.name) + '">' + svg(I.edit) + '</button></span>' +
        (note ? '<small class="' + (/^✕/.test(note) ? 'cp-bad' : '') + '">' + esc(note) + '</small>' : '') + '</div>';
    });
    h += '<div class="sg cp-add"><label></label><button class="btn" type="button" data-cp="add">ADD A SERVER</button></div>';
    if (host.getAttribute('data-h') !== h) { host.innerHTML = h; host.setAttribute('data-h', h); }
    if (keep) { var p = keep.split('|'), f = host.querySelector('[data-cp="' + p[0] + '"]' + (p[1] ? '[data-id="' + p[1] + '"]' : '')); if (f) f.focus({ preventScroll: true }); }
  }
  document.addEventListener('board-settings', function (e) { SETEL = e.detail || null; if (S) render(); load().catch(function (er) { var host = SETEL && SETEL.querySelector('#set-compute .cp-rows'); if (host) host.innerHTML = '<div class="sg"><label>This computer</label><span class="muted">' + esc(er.message) + '</span></div>'; }); });
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('[data-cp]'); if (!b || !SETEL || !SETEL.contains(b) || b.disabled) return;
    var k = b.getAttribute('data-cp'), id = b.getAttribute('data-id'), t = S && (S.targets || []).find(function (x) { return x.id === id; });
    if (k === 'add') { serverDialog(null, b); return; }
    if (k === 'service' && window.BoardSettings) { BoardSettings.open('workshop', { focus: 'cura', origin: b }); return; }
    if (k === 'edit' && t) { serverDialog(t, b); return; }
    if (k === 'test' && t) { BUSY[id] = true; NOTE[id] = 'testing…'; render(); post('/test', { id: id }).then(function (j) { delete BUSY[id]; NOTE[id] = (j.ok ? '' : '✕ ') + j.message; S = j.state; render(); }, function (er) { delete BUSY[id]; NOTE[id] = '✕ ' + er.message; render(); }); return; }
    if (k === 'power' && t) {
      var on = b.getAttribute('data-on') === '1'; BUSY[id] = true; NOTE[id] = on ? 'starting…' : 'stopping…'; render();
      post('/power', { id: id, on: on }).then(function (j) { delete BUSY[id]; delete NOTE[id]; S = j; render(); }, function (er) { delete BUSY[id]; NOTE[id] = '✕ ' + er.message; render(); });
    }
  });

  // ---- a server: added or changed in a pop-up over Settings (its keys stay in their files; a token goes to the keychain)
  function field(label, html, cls) { return '<label class="cp-f' + (cls ? ' ' + cls : '') + '"><span>' + label + '</span>' + html + '</label>'; }
  function input(name, v, attrs) { return '<input name="' + name + '" value="' + esc(v == null ? '' : v) + '"' + (attrs || '') + '>'; }
  function serverDialog(t, origin) {
    var s = D.sheet(t ? t.name : 'Add a server', { origin: origin, cls: 'cp-dialog' }), v = t || {}, kinds = (S && S.kinds) || ['ssh', 'cloud'];
    var kindOpt = function (k) { return '<option value="' + k + '"' + ((v.kind || 'ssh') === k ? ' selected' : '') + '>' + ({ ssh: 'SSH host', cloud: 'Cloud instance', mock: 'Mock (tests)' })[k] + '</option>'; };
    s.body.innerHTML = '<form class="cp-form" novalidate>' +
      field('Name', input('name', v.name, ' maxlength="40" required autocomplete="off" placeholder="Stress box"')) +
      field('Type', '<select name="kind">' + kinds.map(kindOpt).join('') + '</select>') +
      '<div class="cp-g" data-for="cloud">' + field('Provider', '<select name="provider"><option value="aws"' + (v.provider !== 'command' ? ' selected' : '') + '>AWS</option><option value="command"' + (v.provider === 'command' ? ' selected' : '') + '>My own commands</option></select>') +
        '<div class="cp-g" data-for="aws">' + field('Instance', input('instance', v.instance, ' placeholder="i-0123456789abcdef0" autocomplete="off"')) + field('Region', input('region', v.region, ' placeholder="us-east-1" autocomplete="off"')) + field('Profile', input('profile', v.profile, ' placeholder="default" autocomplete="off"')) + '</div>' +
        '<div class="cp-g" data-for="command">' + field('Start', input('start', v.start, ' placeholder="a command that starts it"')) + field('Stop', input('stop', v.stop, ' placeholder="a command that stops it"')) + field('State', input('state', v.state, ' placeholder="prints running or stopped"')) + field('Address', input('address', v.address, ' placeholder="prints its address"')) + '</div></div>' +
      '<div class="cp-g" data-for="ssh cloud">' + field('Host', input('host', v.host, ' placeholder="name or address" autocomplete="off"')) + field('User', input('user', v.user, ' placeholder="ubuntu" autocomplete="off"')) +
        field('Port', input('port', v.port || 22, ' type="number" min="1" max="65535"')) + field('Key file', input('key', v.key, ' placeholder="~/.ssh/id_ed25519" autocomplete="off"')) + '</div>' +
      '<div class="cp-g" data-for="mock">' + field('Seconds a case', input('mock_case_s', v.mock_case_s || 0.6, ' type="number" min="0.05" max="30" step="0.05"')) + field('Cores', input('mock_cores', v.mock_cores || 16, ' type="number" min="1"')) + field('Memory GB', input('mock_memory_gb', v.mock_memory_gb || 64, ' type="number" min="1"')) + '</div>' +
      field('Cost per hour', input('usd_h', v.usd_h || '', ' type="number" min="0" step="0.01" placeholder="USD"')) +
      field('Spending cap', input('cap_usd', v.cap_usd == null ? '' : v.cap_usd, ' type="number" min="0" step="1" placeholder="USD, none if empty"')) +
      field('Spent before', input('spent_before_usd', v.spent_before_usd || '', ' type="number" min="0" step="0.01" placeholder="USD already spent on it"')) +
      field('Cases at once', input('slots', v.slots || 1, ' type="number" min="1" max="256"')) +
      '<div class="cp-g" data-for="ssh cloud">' + field('Token', '<input name="token" type="password" autocomplete="new-password" placeholder="' + (v.token ? 'kept in the keychain' : 'optional, kept in the keychain') + '">') +
        '<details class="cp-more"><summary>Advanced</summary>' + field('Work folder', input('workdir', v.workdir, ' placeholder="~/own-everything-runs"')) + field('Python', input('python', v.python, ' placeholder="python3"')) +
        field('Before connecting', input('hook_up', v.hook_up, ' placeholder="a command run here first"')) + field('After stopping', input('hook_down', v.hook_down, ' placeholder="a command run here after"')) + '</details></div>' +
      '<p class="cp-status" role="status"></p><div class="bd-acts">' + (t ? '<button class="btn cp-remove" type="button">REMOVE</button>' : '') + '<button class="btn cp-cancel" type="button">CANCEL</button><button class="btn primary" type="submit">' + (t ? 'SAVE' : 'ADD') + '</button></div></form>';
    var f = s.body.querySelector('form'), status = f.querySelector('.cp-status'), F = function (n) { return f.elements.namedItem(n); };
    f.querySelector('.cp-cancel').addEventListener('click', function () { s.dialog.close(); });          // (Cancel is a choice: it never asks)
    var sync = function () {
      var k = F('kind').value, p = F('provider').value;
      [].forEach.call(f.querySelectorAll('.cp-g'), function (g) { var on = g.getAttribute('data-for').split(' ').some(function (x) { return x === k || (x === p && k === 'cloud'); }); g.hidden = !on; [].forEach.call(g.querySelectorAll('input,select'), function (i) { i.disabled = !on || (i.closest('.cp-g[hidden]') != null); }); });
    };
    F('kind').addEventListener('change', sync); F('provider').addEventListener('change', sync); sync();
    f.addEventListener('submit', function (e) {
      e.preventDefault(); var d = { id: t ? t.id : undefined };
      [].forEach.call(f.querySelectorAll('input,select'), function (i) { if (!i.disabled && i.name) d[i.name] = i.value; });
      var go = f.querySelector('[type=submit]'); go.disabled = true; status.textContent = 'Saving…';
      post('/target', d).then(function (j) { S = j; render(); s.dialog.close(); }, function (er) { go.disabled = false; status.textContent = er.message; });
    });
    var rm = f.querySelector('.cp-remove');
    if (rm) rm.addEventListener('click', function () {
      D.confirm('Remove ' + t.name + '?', { ok: 'Remove', cancel: 'Keep', detail: 'Its past runs stay in the record.', origin: rm }).then(function (yes) {
        if (!yes) return; post('/remove', { id: t.id }).then(function (j) { S = j; render(); s.dialog.close(); }, function (er) { status.textContent = er.message; });
      });
    });
    F('name').focus();
  }

  // ---------------- Analysis: the stress run's pop-up (the board) ----------------
  // (12 Dec) no run button on the left any more: asking for
  // a new test goes to the chat (load-edit.js). This pop-up opens from the force bar over the 3D (load-edit.js: RUN THIS CASE), NAMED: it asks for the run's name
  // first, runs this case only, with the loads as moved on the model (BoardLoads.solver(): compute.py checks them, fea8.py reads them), on the place chosen as
  // before (This computer, refused when a case needs more memory than it has; or a server), with its estimate; its name is its task's title.
  function loads() { return window.BoardLoads && BoardLoads.current ? BoardLoads.current() : null; }
  function runDialog(origin, opts) {
    opts = opts || {};
    var c = loads(), named = !!opts.named, feet = named && window.BoardLoads && BoardLoads.solver ? BoardLoads.solver() : null;
    var scope = 'case', P = null, pick = 'local', name = c ? (c.name + (feet ? ', moved loads' : '')).slice(0, 40) : '', s = D.sheet('Run a stress test', { origin: origin, cls: 'cp-run', dirty: false });
    s.body.innerHTML = '<p class="muted">Reading where it can run…</p>';
    var body = function () { var b = { study: 'board', scope: scope, case: c && c.id, runs: c && c.runs, name: named ? name.trim() : c && c.name }; if (feet) b.feet = feet; return b; };
    var req = function () {
      return post('/plan', body()).then(function (p) { P = p; if (!P.targets.some(function (x) { return x.id === pick && !x.blocked; })) pick = 'local'; draw(); }, function (er) { s.body.innerHTML = '<p class="cp-bad">' + esc(er.message) + '</p>'; });
    };
    var startOK = function (ch) { return !ch.blocked && (!named || !!name.trim()); };
    var draw = function () {
      var T = P.targets, ch = T.find(function (x) { return x.id === pick; }) || T[0], est = ch.estimate || {}, local = ch.id === 'local';
      var h = '<div class="cp-rows2">' + (named ? '<div class="sg"><label for="cp-name">Name</label><input id="cp-name" maxlength="40" autocomplete="off" required value="' + esc(name) + '" placeholder="what this run tries"></div>' +
          '<div class="sg"><label>Case</label><span id="cp-case">' + esc((c && c.name) || 'This case') + ' · ' + P.cases.length + ' cases' + (feet ? ' · <b>moved loads</b>' : '') + '</span></div>'
        : '<div class="sg"><label for="cp-scope">Cases</label><select id="cp-scope"><option value="case"' + (scope === 'case' ? ' selected' : '') + '>' + esc((c && c.name) || 'This case') + (scope === 'case' ? ' · ' + P.cases.length : '') + '</option><option value="all"' + (scope === 'all' ? ' selected' : '') + '>Every case' + (scope === 'all' ? ' · ' + P.cases.length : '') + '</option></select></div>');
      h += '<div class="sg cp-where"><label>Runs on</label><div class="cp-targets" role="radiogroup" aria-label="Where it runs">' + T.map(function (x) {
        var meta = x.id === 'local' ? [x.cores ? x.cores + ' cores' : '', x.memory_gb ? x.memory_gb + ' GB' : ''].filter(Boolean).join(' · ') : [x.usd_h ? money(x.usd_h) + '/h' : '', x.cores ? x.cores + ' cores' : '', x.busy ? 'in use' : ''].filter(Boolean).join(' · ');
        return '<label class="cp-t' + (x.blocked ? ' off' : '') + '"><input type="radio" name="cp-target" value="' + esc(x.id) + '"' + (x.id === pick ? ' checked' : '') + (x.blocked ? ' disabled' : '') + '><b>' + esc(x.name) + '</b><small' + (x.blocked ? ' class="cp-warn"' : '') + '>' + esc(x.blocked || meta) + '</small></label>';
      }).join('') + '</div>' + (window.BoardSettings ? '<button class="ib" type="button" id="cp-where-set" title="Change where it runs" aria-label="Change where it runs">' + svg(I.gear) + '</button>' : '') + '</div>';
      h += '<div class="sg"><label>Estimate</label><span id="cp-est"><b>' + esc(est.seconds != null ? dur(est.seconds) : 'unknown') + '</b>' + (local ? '' : est.usd != null ? ' · <b>' + money(est.usd) + '</b>' : '') + '</span></div><div class="sg cp-basis"><label></label><small>' + esc(est.basis ? (est.basis === 'no past run yet' ? 'no past run yet: the first run sets it' : 'from ' + est.basis + (est.case_s ? ', ' + dur(est.case_s).replace('about ', '') + ' a case' : '')) : '') + '</small></div>';
      if (!local) h += '<div class="sg"><label>Spent</label><span id="cp-spent">' + esc(money(ch.spent_usd)) + (ch.cap_usd != null ? ' of the ' + esc(money(ch.cap_usd)) + ' cap' : ' so far') + '</span></div>' +
        (ch.kind === 'cloud' || ch.kind === 'mock' ? '<div class="sg cp-basis"><label></label><small>started for the run, stopped after it</small></div>' : '');
      h += (ch.warn || []).map(function (w) { return '<div class="sg cp-basis"><label></label><small class="cp-warn">' + esc(w) + '</small></div>'; }).join('') + '</div>';
      h += '<p class="cp-status" role="status"></p><div class="bd-acts"><button class="btn" type="button" data-cp-cancel>CANCEL</button><button class="btn primary" type="button" id="cp-start"' + (startOK(ch) ? '' : ' disabled') + '>START</button></div>';
      var a = document.activeElement, keep = a && s.body.contains(a) ? (a.id || (a.name === 'cp-target' ? 'radio' : '')) : (named ? 'cp-name' : ''), sel = keep === 'cp-name' && a !== document.getElementById('cp-name');
      s.body.innerHTML = h;
      // (12 Dec) START has the first focus only when the chosen place runs it as it is; blocked or warned, CANCEL has it: one Enter never starts that run.
      // A named run asks for its name first: the name has the focus, and Enter there only moves on (to START, or to CANCEL when the place is blocked or warned)
      var f = keep === 'radio' ? s.body.querySelector('input[name=cp-target]:checked') : keep ? document.getElementById(keep) : null;
      if (!f || f.disabled) f = s.body.querySelector(ch.blocked || (ch.warn || []).length ? '[data-cp-cancel]' : '#cp-start');
      if (f.disabled) f = s.body.querySelector('[data-cp-cancel]');
      f.focus(); if (sel && f.id === 'cp-name') f.select();
    };
    s.body.addEventListener('change', function (e) {
      if (e.target.id === 'cp-scope') { scope = e.target.value; s.body.querySelector('#cp-start').disabled = true; req(); }
      if (e.target.name === 'cp-target') { pick = e.target.value; draw(); }
    });
    s.body.addEventListener('input', function (e) {
      if (e.target.id !== 'cp-name') return; name = e.target.value;
      var ch = P && (P.targets.find(function (x) { return x.id === pick; }) || P.targets[0]); if (ch) s.body.querySelector('#cp-start').disabled = !startOK(ch);
    });
    s.body.addEventListener('keydown', function (e) {
      if (e.key !== 'Enter' || e.target.id !== 'cp-name') return; e.preventDefault();
      var ch = P && (P.targets.find(function (x) { return x.id === pick; }) || P.targets[0]), go = s.body.querySelector('#cp-start');
      (ch && startOK(ch) && !(ch.warn || []).length ? go : s.body.querySelector('[data-cp-cancel]')).focus();
    });
    s.body.addEventListener('click', function (e) {
      if (e.target.closest('[data-cp-cancel]')) { s.dialog.close(); return; }
      var ws = e.target.closest('#cp-where-set');                       // Settings > Compute over this pop-up; the places read again when it closes
      if (ws) { BoardSettings.open('compute', { origin: ws, onClose: function () { if (s.dialog.open) req(); } }); return; }
      var go = e.target.closest('#cp-start'); if (!go || go.disabled) return;
      go.disabled = true; var st = s.body.querySelector('.cp-status'); st.textContent = 'Starting…';
      post('/run', Object.assign(body(), { target: pick })).then(function (j) {
        s.dialog.close(); if (window.BoardWork && BoardWork.refresh) BoardWork.refresh();
        if (opts.onStart) opts.onStart(Object.assign({ name: body().name }, j));          // (12 Dec: a named run's id and name: Analysis shows it once it ends)
        document.dispatchEvent(new CustomEvent('compute-run', { detail: j }));
      }, function (er) { go.disabled = false; st.textContent = er.message; });
    });
    if (!c) { s.body.innerHTML = '<p class="cp-bad">Choose a riding scenario in Analysis first.</p>'; return; }
    req();
  }
  window.BoardCompute = { load: load, runDialog: runDialog, state: function () { return S; } };
})();
