/* approvals.js — the APPROVALS QUEUE in the dashboard (9 Dec 2026), on the right side, at the top of ACTIVITY: what the agents of this project want
   to send out of the Mac (quote uploads, browser forms) and the decisions only the owner may take (v10/work/approvals.py). A compact card each: the
   service, the parts, the files and what is sent; APPROVE or DECLINE (a decision: its local effect on approve); APPROVE ALL takes the quotes and forms
   shown (a second tap within 3 s; never a decision); a ring while it runs; the price or the error when it ends. The count is on the ACTIVITY tab.
   Settings (the gear): ALWAYS ALLOW QUOTE UPLOADS (never orders, payment or personal data), off by default, kept by the server.
   Hooks into work8.js (kept small on purpose): it dispatches 'board-approvals' {detail: the queue} from /api/state, a project's work/state and the
   stream's 'approvals' event; 'board-settings' {detail: the Settings element} after each Settings render, which holds <div id="set-approvals">; and
   its title() adds window.BoardApprovals.pending() to what waits for the owner. Over file:// it does nothing.
   (9 Dec) The owner's QUESTIONS share this box: one NEEDS YOU list, one count, one badge. The queue state carries them (state.questions);
   questions.js renders them into the box's own slot (#needs-questions), which this file never rewrites (an answer being typed survives).
   (10 Dec) This box is ACTIVITY's NEEDS YOU group: only what waits for the owner stays in it. An item approved or running moves to RUNNING (#apv-run), a
   finished one to DONE (#apv-done), a withdrawn or declined one to History (#apv-old): work8.js makes those slots. */
(function () {
  'use strict';
  if (!/^https?:$/.test(location.protocol)) return;
  var project = (window.BOARD || {}).project || null, pid = (project && project.id) || 'folding-board';
  var API = project ? '/p/' + encodeURIComponent(pid) + '/work/approvals' : '/api/approvals';
  var Q = { items: [], settings: { autoQuotes: false }, services: {}, counts: { pending: 0 } }, SIG = '', BOX = null, OPENED = {}, BUSY = {}, ARM = 0, ERR = '', SETBUSY = false;
  function $(id) { return document.getElementById(id); }
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function V() { return window.BoardViewer || null; }
  function svg(name, cls) { return UIKit.icon(name, { class: cls || 'apv-i' }); }          // (the kit's icons, ui-kit.js)
  var I = { stack: 'stack', ok: 'check', no: 'no', all: 'checkAll', up: 'upload', form: 'form', file: 'file', eye: 'eye', warn: 'warn', dec: 'decision', person: 'person' };
  function token() { var m = document.querySelector(project ? 'meta[name=project-token]' : 'meta[name=board-token]'); return (m && m.content) || ''; }
  function post(path, body, retried) {
    var h = { 'Content-Type': 'application/json' }; h[project ? 'X-Project-Token' : 'X-Board-Token'] = token();
    return fetch(API + path, { method: 'POST', headers: h, body: JSON.stringify(body || {}), credentials: 'same-origin' }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (r.status === 403 && project && j.code === 'stale_project_token' && !retried) {          // (a project's token went stale: the generator handshake gives a new one)
          return fetch('/p/' + encodeURIComponent(pid) + '/generator', { cache: 'no-store', credentials: 'same-origin' }).then(function (g) { return g.json(); }).then(function (g) {
            var m = document.querySelector('meta[name=project-token]'); if (m && g.token) m.content = g.token; return post(path, body, true);
          });
        }
        if (!r.ok) throw new Error(j.reload ? 'reload the page (the server restarted)' : j.error || 'HTTP ' + r.status);
        return j;
      });
    });
  }
  function load() { return fetch(API, { cache: 'no-store', credentials: 'same-origin' }).then(function (r) { return r.ok ? r.json() : null; }).then(function (s) { if (s) take(s); }).catch(function () { /* not live */ }); }
  function take(s) {
    if (!s || !Array.isArray(s.items) || (s.project && s.project !== pid)) return;
    Q = s; render(); badge(); settingsRender();
  }
  function questions() { return Q.questions || null; }
  function waitingQ() { return window.BoardQuestions ? window.BoardQuestions.waiting(questions()) : 0; }
  function hasQ() {
    var qs = questions(); if (!qs) return false;
    return (qs.batches || []).some(function (b) { return b.state === 'open' || b.items.some(function (x) { return x.state === 'open'; }); }) || !!(qs.legacy || []).length || !!(qs.assumptions || []).length || !!qs.error;
  }
  // ---------------- the cards ----------------
  function kb(n) { n = +n || 0; return n >= 1048576 ? (n / 1048576).toFixed(1) + ' MB' : n >= 1024 ? Math.round(n / 1024) + ' KB' : n + ' B'; }
  function hhmm(t) { var d = new Date(t * 1000), p = function (n) { return (n < 10 ? '0' : '') + n; }; return (Date.now() / 1000 - t > 20 * 3600 ? 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ')[d.getMonth()] + ' ' + d.getDate() + ' ' : '') + p(d.getHours()) + ':' + p(d.getMinutes()); }          // (12 Dec: 'Dec 6 14:05', as work8.js)
  function label(id) { var v = V(); try { return v && v.has && v.has(id) ? v.label(id) : String(id).replace(/_/g, ' '); } catch (e) { return id; } }          // (a part this model does not show: its id, readable)
  function parts(x, max) {
    var P = ((x.why || {}).parts || []), h = P.slice(0, max).map(function (p) { return '<button type="button" class="apv-p" data-part="' + esc(p) + '">' + esc(label(p)) + '</button>'; }).join('');
    return h + (P.length > max ? '<span class="apv-more">+' + (P.length - max) + '</span>' : '');
  }
  function fieldsLine(f) {
    var out = [], k;
    if (f.material) out.push(esc(String(f.material).replace(/^Alumin(i)?um\s*/i, 'Al ')));
    if (f.thickness_mm != null) out.push(esc(f.thickness_mm) + ' mm');
    if (f.qty != null) out.push('×' + esc(f.qty));
    for (k in f) if (out.length < 4 && ['material', 'thickness_mm', 'qty', 'currency'].indexOf(k) < 0 && !/^mock_/.test(k)) out.push(esc(f[k]));
    return out.join(' · ');
  }
  function money(r) { return r && r.total != null ? '<b class="apv-price">' + esc(r.currency || '') + ' ' + (+r.total).toFixed(2) + '</b>' : ''; }
  function fileURL(x, n) { return API + '/' + encodeURIComponent(x.id) + '/file/' + encodeURIComponent(n); }
  function details(x) {
    var s = x.sends || {}, f = s.fields || {}, r = x.result || {}, rb = x.requested_by || {}, h = '';
    if ((s.files || []).length) h += '<table class="apv-tb"><tr><th colspan="3">' + svg(I.up) + ' FILES</th></tr>' + s.files.map(function (y) { return '<tr><td>' + esc(y.name) + '</td><td>' + kb(y.size) + '</td><td title="sha256 ' + esc(y.sha256) + '"><code>' + esc(y.sha256.slice(0, 10)) + '…</code></td></tr>'; }).join('') + '</table>';
    var ks = Object.keys(f); if (ks.length) h += '<table class="apv-tb"><tr><th colspan="2">' + svg(I.form) + ' FIELDS</th></tr>' + ks.map(function (k) { return '<tr><td>' + esc(k) + '</td><td>' + esc(f[k]) + (x.personal && x.personal.indexOf(k) >= 0 ? ' ' + svg(I.person, 'apv-i warn') : '') + '</td></tr>'; }).join('') + '</table>';
    if (x.effect) h += '<p class="apv-eff">' + svg(I.dec) + ' <b>' + esc(x.effect.key) + '</b> = ' + esc(JSON.stringify(x.effect.value)) + '<br><span>' + esc(x.effect.file) + '</span></p>';
    if ((r.lines || []).length) h += '<table class="apv-tb"><tr><th colspan="3">' + esc(r.status || 'QUOTE') + '</th></tr>' + r.lines.map(function (l) { return '<tr><td>' + esc(label(l.part || l.file)) + '</td><td>×' + esc(l.qty) + '</td><td>' + esc(l.currency || '') + ' ' + (+l.amount).toFixed(2) + '</td></tr>'; }).join('') + '</table>';
    if (r.key && x.kind === 'decision') h += '<p class="apv-eff">' + svg(I.ok) + ' ' + esc(r.key) + ' = ' + esc(JSON.stringify(r.value)) + '</p>';
    var meta = [];
    if (x.why && x.why.text) meta.push(esc(x.why.text));
    if (x.url) meta.push(/^https:/.test(x.url) ? '<a href="' + esc(x.url) + '" target="_blank" rel="noopener noreferrer">' + esc(x.url.replace(/^https:\/\//, '').slice(0, 48)) + '</a>' : esc(x.url));
    if (x.revision) meta.push('rev ' + esc(String(x.revision).slice(0, 16)));
    meta.push(esc(rb.actor || 'agent') + (rb.agent ? ' ' + esc(rb.agent) : '') + (rb.job ? ' · ' + esc(rb.job) : '') + ' · ' + hhmm(x.created));
    if (x.decided) meta.push((x.decided.by === 'setting' ? 'AUTO' : esc(x.state === 'declined' ? 'declined' : 'approved')) + ' · ' + hhmm(x.decided.at));
    if (x.withdrawn) meta.push('withdrawn by ' + esc(x.withdrawn.by) + ' · ' + hhmm(x.withdrawn.at) + ': ' + esc(x.withdrawn.why));
    if (r.reference) meta.push(esc(r.reference) + (r.valid_until ? ' · valid to ' + esc(r.valid_until) : ''));
    (r.files || []).forEach(function (n) { meta.push('<a href="' + esc(fileURL(x, n)) + '" target="_blank" rel="noopener">' + svg(I.file) + ' ' + esc(n) + '</a>'); });
    if (r.register) meta.push(svg(I.file) + ' ' + esc(r.register));
    if (x.error) meta.push('<span class="apv-err">' + esc(x.error) + '</span>');
    return h + '<p class="apv-meta">' + meta.join('<br>') + '</p>';
  }
  function status(x) {
    var r = x.result || {};
    if (BUSY[x.id] || x.state === 'approved' || x.state === 'running') return '<span class="apv-run" title="' + esc(x.state === 'running' ? 'running: ' + (x.job || '') : 'starting') + '"><i class="apv-ring"></i>' + (x.state === 'running' ? 'RUNNING' : 'STARTING') + '</span>';
    if (x.state === 'done') return x.kind === 'decision' ? '<span class="apv-done">' + svg(I.ok) + 'DONE</span>' : (money(r) || '<span class="apv-done">' + svg(I.ok) + 'SENT</span>') + ((r.files || [])[0] ? '<a class="apv-q" href="' + esc(fileURL(x, r.files[0])) + '" target="_blank" rel="noopener" title="The saved quote" aria-label="The saved quote">' + svg(I.file) + '</a>' : '');
    if (x.state === 'failed') return '<span class="apv-fail" title="' + esc(x.error || '') + '">' + svg(I.warn) + esc(String(x.error || 'FAILED').slice(0, 90)) + '</span>';
    if (x.state === 'declined') return '<span class="apv-dec">DECLINED</span>';
    if (x.state === 'withdrawn') return '<span class="apv-dec" title="' + esc((x.withdrawn || {}).why || '') + '">WITHDRAWN</span>';
    return '';
  }
  function card(x) {
    var s = x.sends || {}, nf = (s.files || []).length, dec = x.kind === 'decision', pend = x.state === 'pending' && !BUSY[x.id];
    var icon = dec ? '<i class="apv-svc dec" title="Decision">' + svg(I.dec) + '</i>' : '<i class="apv-svc" title="' + esc(x.service_name || x.service) + '">' + esc(x.icon || String(x.service).slice(0, 2).toUpperCase()) + '</i>';
    var title = dec ? '<span class="apv-tt">' + esc(x.title) + '</span>' : (parts(x, 2) || '<span class="apv-tt">' + esc(x.title) + '</span>');
    var what, eye = '<button type="button" class="apv-eye" data-apv="eye" data-id="' + esc(x.id) + '" aria-expanded="' + !!OPENED[x.id] + '" title="What is sent" aria-label="What is sent">' + svg(I.eye) + '</button>';
    if (dec) {                                                         // (a decision: what its approval changes on this Mac; its parts are in the details)
      what = (x.effect ? svg(I.dec) + '<span title="' + esc(x.effect.file) + '">' + esc(x.effect.key) + ' · ' + esc(String(x.effect.file).split('/').pop()) + '</span>' : '<span>no local effect</span>');
    } else {
      var fl = fieldsLine(s.fields || {});
      what = (x.kind === 'browser_submit' ? svg(I.form) : svg(I.up)) + '<span>' + (nf ? nf + ' · ' + kb(x.bytes) : Object.keys(s.fields || {}).length + ' fields') + (fl ? ' · ' + fl : '') + '</span>';
    }
    var flags = (x.auto ? '<span class="apv-tag" title="Approved by your setting">AUTO</span>' : '') + ((x.personal || []).length ? '<span class="apv-tag warn" title="Looks personal: ' + esc(x.personal.join(', ')) + '">' + svg(I.person) + '</span>' : '') + (x.service === 'mock' ? '<span class="apv-tag" title="A mock service: nothing leaves this Mac">MOCK</span>' : '') + (!dec && Q.services[x.service] && !Q.services[x.service].driver ? '<span class="apv-tag warn" title="No driver for this service is installed: approving runs nothing">NO DRIVER</span>' : '');
    var acts = pend ? '<div class="apv-a"><button type="button" class="apv-ok" data-apv="approve" data-id="' + esc(x.id) + '" title="Approve" aria-label="Approve ' + esc(x.title) + '">' + svg(I.ok) + '</button><button type="button" class="apv-no" data-apv="decline" data-id="' + esc(x.id) + '" title="Decline" aria-label="Decline ' + esc(x.title) + '">' + svg(I.no) + '</button></div>' : '';
    var why = dec && ((x.why || {}).parts || []).length ? '<p class="apv-dparts">' + parts(x, 12) + '</p>' : '';
    return '<article class="apv-c s-' + esc(BUSY[x.id] ? 'approved' : x.state) + (dec ? ' k-dec' : '') + '" data-apv-id="' + esc(x.id) + '">' + icon +
      '<div class="apv-b"><div class="apv-t">' + title + flags + '</div><div class="apv-s">' + what + eye + '</div>' + (status(x) ? '<div class="apv-r">' + status(x) + '</div>' : '') +
      '<div class="apv-d"' + (OPENED[x.id] ? '' : ' hidden') + '>' + why + details(x) + '</div></div>' + acts + '</article>';
  }
  function pendingAll() { return Q.items.filter(function (x) { return x.state === 'pending' && x.kind !== 'decision' && !BUSY[x.id]; }); }
  // (10 Dec) ACTIVITY's groups (work8.js builds them): NEEDS YOU is this box (pending items and questions only), the items approved and running go to RUNNING
  // (#apv-run), the finished ones to DONE (#apv-done), the withdrawn and declined ones to History (#apv-old): never mixed with what waits for the owner
  function slotOf(x) { return BUSY[x.id] || x.state === 'approved' || x.state === 'running' ? 'run' : x.state === 'pending' ? 'need' : x.state === 'done' || x.state === 'failed' ? 'done' : 'old'; }
  function render() {
    var pane = $('pane-activity'); if (!pane) return;
    if (!BOX || !BOX.isConnected) { BOX = $('approvals') || document.createElement('section'); BOX.id = 'approvals'; BOX.className = 'apv ag ag-need'; BOX.setAttribute('aria-label', 'Needs you'); }
    if (BOX.parentNode !== pane || pane.firstElementChild !== BOX) pane.insertBefore(BOX, pane.firstChild);
    var L = Q.items || [], more = window.BoardWork && BoardWork.needMore ? BoardWork.needMore() : 0, n = L.filter(function (x) { return x.state === 'pending'; }).length + waitingQ() + more, all = pendingAll();
    var msg = ERR || Q.error || '';                                    // (a failed click, or a queue the server could not read: said, not hidden)
    if (!BOX.querySelector(':scope > #needs-questions')) { BOX.innerHTML = '<div class="apv-top"></div><div id="needs-questions" hidden></div><div class="apv-body"></div>'; SIG = ''; }
    BOX.hidden = false;
    if (window.BoardQuestions) window.BoardQuestions.render(BOX.querySelector('#needs-questions'), questions());
    var head = '<header class="apv-h">' + svg(I.stack, 'act-icon') + '<strong>NEEDS YOU</strong>' + (n ? '<span class="apv-n" title="Waiting for you">' + n + '</span>' : '') +
      (Q.settings && Q.settings.autoQuotes ? '<span class="apv-tag" title="Quote uploads approve themselves (Settings)">AUTO</span>' : '') +
      (all.length > 1 ? '<button type="button" class="apv-all' + (ARM ? ' arm' : '') + '" data-apv="all" title="Approve the ' + all.length + ' quotes and forms shown (decisions need their own click)">' + svg(I.all) + '<span>' + (ARM ? 'SURE? ' : 'ALL ') + all.length + '</span></button>' : '') + '</header>';
    var S = { need: [], run: [], done: [], old: [] }; L.forEach(function (x) { S[slotOf(x)].push(x); });
    var top = head + (msg ? '<p class="apv-err">' + esc(msg) + '</p>' : ''), list = function (k) { return S[k].length ? '<div class="apv-l">' + S[k].map(card).join('') + '</div>' : ''; };
    var parts = [top, list('need'), list('run'), list('done'), list('old')], sig = parts.join('\u0001') + '|' + ['apv-run', 'apv-done', 'apv-old'].map(function (i) { return $(i) ? 1 : 0; }).join('');
    if (sig === SIG) return;
    SIG = sig; BOX.querySelector(':scope > .apv-top').innerHTML = top; BOX.querySelector(':scope > .apv-body').innerHTML = parts[1];
    [['apv-run', 2], ['apv-done', 3], ['apv-old', 4]].forEach(function (s) { var el = $(s[0]); if (el && el.innerHTML !== parts[s[1]]) el.innerHTML = parts[s[1]]; });
  }
  function badge() {
    var n = (Q.items || []).filter(function (x) { return x.state === 'pending'; }).length + waitingQ(), tab = document.querySelector('#stabs [data-t="activity"]');
    if (window.BoardWork && window.BoardWork.needs) { var old = tab && tab.querySelector('.apv-tabn'); if (old) old.remove(); window.BoardWork.needs(); return; }          // (9 Dec 23:40: one icon per kind in the header instead)
    if (tab) { var b = tab.querySelector('.apv-tabn'); if (!b && n) { b = document.createElement('i'); b.className = 'apv-tabn'; tab.appendChild(b); } if (b) { b.textContent = n ? String(n) : ''; b.hidden = !n; } }
  }
  // ---------------- the owner's clicks ----------------
  function act(kind, id) {
    if (kind === 'eye') { if (OPENED[id]) delete OPENED[id]; else OPENED[id] = 1; SIG = ''; render(); return; }          // (what is sent: open or close)
    ERR = '';
    if (kind === 'all') {
      var ids = pendingAll().map(function (x) { return x.id; }); if (!ids.length) return;
      if (!ARM) { ARM = setTimeout(function () { ARM = 0; SIG = ''; render(); }, 3000); SIG = ''; render(); return; }          // (a second tap within 3 s: a stray tap approves nothing)
      clearTimeout(ARM); ARM = 0; ids.forEach(function (i) { BUSY[i] = 1; }); SIG = ''; render();
      return post('/approve-all', { ids: ids }).then(done(ids), fail(ids));
    }
    if (kind === 'approve') BUSY[id] = 1; SIG = ''; render();
    return post('/' + encodeURIComponent(id) + '/' + kind, {}).then(done([id]), fail([id]));
  }
  function done(ids) { return function (s) { ids.forEach(function (i) { delete BUSY[i]; }); take(s); }; }
  function fail(ids) { return function (e) { ids.forEach(function (i) { delete BUSY[i]; }); ERR = e.message; SIG = ''; render(); load(); }; }
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('[data-apv]'), p = $('pane-activity'); if (!b || !p || !p.contains(b)) return;
    e.preventDefault(); e.stopPropagation(); act(b.getAttribute('data-apv'), b.getAttribute('data-id'));
  }, true);
  document.addEventListener('board-needs', function () { if (BOX) { SIG = ''; render(); } });          // (10 Dec: what else waits for the owner changed: the count follows)
  // ---------------- Settings: always allow quote uploads ----------------
  var SETEL = null;
  function settingsRender() {
    var el = SETEL && SETEL.isConnected ? SETEL.querySelector('#set-approvals') : document.getElementById('set-approvals'); if (!el) return;
    var on = !!(Q.settings && Q.settings.autoQuotes);
    var h = '<label>Approvals</label><button type="button" class="btn apv-set" data-apv-set role="switch" aria-checked="' + on + '" aria-pressed="' + on + '"' + (SETBUSY ? ' disabled' : '') + '><i class="apv-sw"></i>Always allow quote uploads</button>' +
      '<small>never orders, payments or personal data</small>';          // (11 Dec: one row of Settings, one line of hint)
    if (el.getAttribute('data-h') !== h) { el.innerHTML = h; el.setAttribute('data-h', h); }
  }
  document.addEventListener('board-settings', function (e) { SETEL = e.detail || null; settingsRender(); });
  document.addEventListener('click', function (e) {
    var b = e.target.closest && e.target.closest('[data-apv-set]'); if (!b) return;
    e.preventDefault(); SETBUSY = true; settingsRender();
    post('/settings', { autoQuotes: !(Q.settings && Q.settings.autoQuotes) }).then(function (s) { SETBUSY = false; take(s); }, function (er) { SETBUSY = false; ERR = er.message; SIG = ''; render(); settingsRender(); });
  });
  // ---------------- live ----------------
  document.addEventListener('board-approvals', function (e) { take(e.detail); });
  var pane = null;
  (function mount(n) {                                                 // (the pane exists once the page is built; work8.js may rebuild its content: the queue goes back on top)
    pane = $('pane-activity'); if (!pane) { if (n < 600) setTimeout(function () { mount(n + 1); }, 100); return; }
    new MutationObserver(function () { if (BOX && Q.items && (Q.items.length || hasQ()) && (!BOX.isConnected || pane.firstElementChild !== BOX)) { SIG = ''; render(); } }).observe(pane, { childList: true });
    load();
  })(0);
  window.BoardApprovals = { pending: function () { return (Q.items || []).filter(function (x) { return x.state === 'pending'; }).length; }, state: function () { return Q; }, reload: load,
    refresh: function () { SIG = ''; if (Q.items) render(); },          // (10 Dec: work8.js built Activity's groups: the items go to their slots)
    counts: function () { var c = { need: 0, run: 0, done: 0, old: 0 }; (Q.items || []).forEach(function (x) { c[slotOf(x)]++; }); return c; } };
})();
