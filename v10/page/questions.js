/* questions.js — the owner's QUESTIONS in the dashboard (9 Dec 2026): typed question cards (number, choice, yes/no, text, photo, location) in
   batches with a deadline, SEND (continue with the answers so far), the batch's deadline, and the ASSUMED values the owner can still answer.
   They live in the same NEEDS YOU box as the approvals (approvals.js hosts them: it calls BoardQuestions.render(slot, state) with the
   questions that ride on its queue state, and counts BoardQuestions.waiting(state) in its header and on the ACTIVITY tab).
   BoardQuestions.form(item, base, save) is also the typed form of the measurement dialog and the phone page (measurements.js).
   Answers go to /p/<id>/answer (the project token from /p/<id>/questions); a photo is uploaded first (/p/<id>/upload). */
(function () {
  'use strict';
  if (!/^https?:$/.test(location.protocol)) return;
  var project = (window.BOARD || {}).project || null;
  var pathId = (location.pathname.match(/^\/p\/([a-z0-9-]+)\//) || [])[1];
  var pid = (project && project.id) || pathId || 'folding-board', BASE = '/p/' + encodeURIComponent(pid) + '/';
  var TOKEN = '', DIRTY = {}, OPEN = {}, SIG = {}, SKEW = 0, ERR = '', BUSY = false, ROOT = null, LAST = null;
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function el(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function svg(name) { return UIKit.icon(name, { class: 'q-i' }); }          // (the kit's icons, ui-kit.js)
  var I = { q: 'question', clock: 'clock', send: 'send', a: 'answer' };
  function token() {
    if (TOKEN) return Promise.resolve(TOKEN);
    var m = document.querySelector('meta[name=project-token]');
    if (m && m.content && project) { TOKEN = m.content; return Promise.resolve(TOKEN); }
    return fetch(BASE + 'questions', { cache: 'no-store', credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (d) { TOKEN = d.token || ''; return TOKEN; });
  }
  function post(path, body, raw) {
    return token().then(function (t) {
      var h = { 'X-Project-Token': t }; if (!raw) h['Content-Type'] = 'application/json';
      return fetch(BASE + path, { method: 'POST', headers: h, body: raw || JSON.stringify(body), credentials: 'same-origin' });
    }).then(function (r) {
      return r.json().catch(function () { return {}; }).then(function (j) {
        if (r.status === 403 && j.code === 'stale_project_token') { TOKEN = ''; return post(path, body, raw); }
        if (!r.ok) throw new Error(j.error || 'HTTP ' + r.status); return j;
      });
    });
  }
  function refresh() { if (window.BoardApprovals) window.BoardApprovals.reload(); document.dispatchEvent(new CustomEvent('measurement-saved', { detail: { project: pid } })); }
  function hhmm(t) { var d = new Date(t * 1000), p = function (n) { return (n < 10 ? '0' : '') + n; }; return p(d.getHours()) + ':' + p(d.getMinutes()); }
  function left(deadline) {
    var s = Math.round(deadline - (Date.now() / 1000 + SKEW));
    if (s <= 0) return 'now'; if (s < 3600) return 'in ' + Math.ceil(s / 60) + ' min';
    return 'in ' + Math.floor(s / 3600) + ' h ' + Math.round((s % 3600) / 60) + ' min';
  }
  // ---------------- one typed form (also the measurement dialog's and the phone's) ----------------
  var COUNTRY = null;
  function countries() {
    if (COUNTRY) return COUNTRY;
    var codes = 'AD AE AR AT AU BE BG BR CA CH CL CN CO CY CZ DE DK EE EG ES FI FR GB GR HK HR HU ID IE IL IN IS IT JP KE KR LI LT LU LV MA MT MX MY NG NL NO NZ PE PH PL PT RO RS SA SE SG SI SK TH TR TW UA US UY VN ZA'.split(' '), names;
    try { names = new Intl.DisplayNames([navigator.language || 'en'], { type: 'region' }); } catch (e) { names = null; }
    COUNTRY = codes.map(function (c) { return [c, names ? names.of(c) : c]; }).sort(function (a, b) { return a[1].localeCompare(b[1]); });
    return COUNTRY;
  }
  // (the agent's researched value: used if unanswered; ASSUMED once the batch is ready). (14 Dec: short and to the point) one short line:
  // '≈ 2 mm if you skip'; where it comes from on hover and behind its source's ↗, never a paragraph
  function fallbackNote(card, q) {
    var fb = q.assumed || q.fallback;
    if (!fb || !fb.display) return card;
    var note = el('p', 'q-fb'); note.innerHTML = (q.assumed ? '<b>ASSUMED</b> ' + esc(fb.display) : '≈ ' + esc(fb.display) + ' if you skip') +
      (fb.source ? ' <a href="' + esc(fb.source) + '" target="_blank" rel="noopener noreferrer" aria-label="Its source" title="Its source">↗</a>' : '');
    if (fb.basis) note.title = fb.basis;
    card.insertBefore(note, card.querySelector('form') || null);
    return card;
  }
  function form(q, base, save) {
    if (q.kind === 'number' || !q.kind) return fallbackNote(window.ProjectMeasurements ? window.ProjectMeasurements.form(q, base, save) : el('p', '', q.title), q);
    var card = el('article', 'question q-card k-' + q.kind), f = el('form', 'actions q-form'), err = el('p', 'measure-error'), btn = el('button', 'btn primary', q.display ? 'Update' : 'Save');
    err.setAttribute('role', 'alert'); btn.type = 'submit';
    card.append(el('h3', '', q.title)); if (q.instructions) card.append(el('p', 'q-ins', q.instructions));
    if (q.photo) { var img = el('img', 'q-ref'); img.src = base + 'media/' + q.photo + '?preview=1'; img.alt = q.title; card.append(img); }
    var read, mark = function () { DIRTY[q.id] = 1; };
    if (q.kind === 'choice') {
      var group = el('div', 'q-opts'); group.setAttribute('role', 'radiogroup'); group.setAttribute('aria-label', q.title);
      (q.options || []).forEach(function (o, i) {
        var l = el('label', 'q-opt'), r = el('input'); r.type = 'radio'; r.name = 'q-' + q.id; r.value = o; r.required = true; r.checked = (q.answer || {}).choice === o; r.onchange = mark;
        l.append(r, el('span', '', o)); group.append(l);
      });
      f.append(group); read = function () { var c = f.querySelector('input:checked'); return c ? { choice: c.value } : null; };
    } else if (q.kind === 'yesno') {
      var chosen = null, seg = el('span', 'seg q-yn');
      [['Yes', true], ['No', false]].forEach(function (v) {
        var b = el('button', 'btn', v[0]); b.type = 'button'; b.setAttribute('aria-pressed', String((q.answer || {}).yes === v[1]));
        b.onclick = function () { chosen = v[1]; mark(); seg.querySelectorAll('button').forEach(function (x) { x.setAttribute('aria-pressed', String(x === b)); }); };
        seg.append(b);
      });
      f.append(seg); read = function () { return chosen === null ? null : { yes: chosen }; };
    } else if (q.kind === 'text') {
      var t = el('textarea', 'q-text'); t.rows = 2; t.maxLength = 2000; t.required = true; t.value = (q.answer || {}).text || ''; t.setAttribute('aria-label', q.title); t.oninput = mark;
      f.append(t); read = function () { return t.value.trim() ? { text: t.value.trim() } : null; };
    } else if (q.kind === 'photo') {
      var file = el('input', 'q-file'); file.type = 'file'; file.accept = 'image/*'; file.setAttribute('capture', 'environment'); file.required = true; file.setAttribute('aria-label', q.title); file.onchange = mark;
      f.append(file);
      read = function () {
        var x = file.files && file.files[0]; if (!x) return null;
        return post('upload?name=' + encodeURIComponent(x.name || 'photo.jpg'), null, x).then(function (j) { return { entry: j.id }; });
      };
    } else if (q.kind === 'location') {
      var sel = el('select', 'q-country'), reg = el('input', 'q-region'), cur = (q.answer || {}).country || '';
      sel.required = true; sel.setAttribute('aria-label', 'Country'); sel.add(new Option('Country…', ''));
      countries().forEach(function (c) { sel.add(new Option(c[1] + ' · ' + c[0], c[0])); }); sel.value = cur; sel.onchange = mark;
      reg.placeholder = 'Region (optional), e.g. ES-CT'; reg.pattern = '[A-Za-z]{2}-[A-Za-z0-9]{1,3}'; reg.setAttribute('aria-label', 'Region code'); reg.value = (q.answer || {}).region || ''; reg.oninput = mark;
      f.append(sel, reg); card.append(el('small', 'q-priv', 'Only the country and region are stored: they choose the shops and the delivered prices.'));
      read = function () { return sel.value ? { country: sel.value, region: reg.value.trim().toUpperCase() } : null; };
    }
    f.append(btn); card.append(f, err); fallbackNote(card, q);
    f.onsubmit = function (e) {
      e.preventDefault(); err.textContent = ''; var got = read();
      if (!got) { err.textContent = 'Answer first.'; return; }
      btn.disabled = true;
      Promise.resolve(got).then(function (answer) { return save({ id: q.id, revision: q.revision, answer: answer }); })
        .then(function () { delete DIRTY[q.id]; }, function (x) { err.textContent = x.message; }).then(function () { btn.disabled = false; });
    };
    return card;
  }
  function saveAnswer(answer) {
    var body = answer.answer ? answer : answer;
    return post('answer', body).then(function () { refresh(); });
  }
  // ---------------- the NEEDS YOU part: batches, legacy measurement cards, the assumptions register ----------------
  function itemNode(q) {
    var key = q.id + ':' + q.revision + ':' + q.state, wrap = el('div', 'q-item s-' + q.state); wrap.dataset.q = q.id; wrap.dataset.sig = key;
    if (q.state === 'answered') { wrap.innerHTML = '<p class="q-done">' + svg('check') + '<span>' + esc(q.title) + '</span><b>' + esc(q.display) + '</b></p>'; return wrap; }
    wrap.append(form(q, BASE, function (a) {
      if (q.kind === 'number' || !q.kind) return post('answer', a).then(refresh);
      return saveAnswer(a);
    }));
    return wrap;
  }
  function keep(container, nodes) {          // (a card being typed in is never replaced; the others only when their state changed)
    var want = nodes.map(function (n) { return n.dataset.q; });
    Array.prototype.slice.call(container.children).forEach(function (c) { if (want.indexOf(c.dataset.q) < 0) c.remove(); });
    nodes.forEach(function (n, i) {
      var cur = container.querySelector('[data-q="' + n.dataset.q + '"]');
      if (cur && (cur.dataset.sig === n.dataset.sig || ((DIRTY[n.dataset.q] || cur.contains(document.activeElement)) && n.dataset.sig.split(':')[2] !== 'answered'))) n = cur;
      else if (cur) cur.replaceWith(n);
      if (container.children[i] !== n) container.insertBefore(n, container.children[i] || null);
    });
  }
  function batchHead(b) {
    var h = el('header', 'q-bh'), open = b.items.filter(function (x) { return x.state === 'open'; }).length, done = b.items.length - open;
    if (b.state !== 'open') { h.innerHTML = svg(I.q) + '<strong>' + esc(b.state === 'expired' ? 'DEADLINE PASSED' : b.state === 'sent' ? 'SENT' : 'ANSWERED') + '</strong><span class="q-when">' + hhmm(b.ready || b.deadline) + '</span>'; return h; }
    h.innerHTML = svg(I.clock) + '<strong>' + open + ' QUESTION' + (open === 1 ? '' : 'S') + '</strong><span class="q-when" title="Then the agent continues with ASSUMED values">by ' + hhmm(b.deadline) + ' · ' + left(b.deadline) + '</span>';
    var sel = el('select', 'q-dl'); sel.setAttribute('aria-label', 'Change the deadline'); sel.add(new Option('deadline…', ''));
    [[10, '10 min'], [30, '30 min'], [60, '1 h'], [240, '4 h'], [1440, '24 h']].forEach(function (o) { sel.add(new Option('in ' + o[1], o[0])); });
    sel.onchange = function () { if (!sel.value) return; post('questions/deadline', { batch: b.id, minutes: +sel.value }).then(refresh, fail); };
    var send = el('button', 'q-send'); send.type = 'button'; send.dataset.batch = b.id;
    send.innerHTML = svg(I.send) + '<span>' + (done ? 'SEND ' + done : 'CONTINUE') + '</span>';
    send.title = done ? 'Continue now with these answers; the rest become ASSUMED' : 'Continue now: every question becomes an ASSUMED value';
    send.onclick = function () { send.disabled = true; post('questions/send', { batch: b.id }).then(refresh, fail); };
    h.append(sel, send);
    return h;
  }
  function fail(e) { ERR = e.message; if (LAST) render(ROOT, LAST); }
  function render(slot, state) {
    ROOT = slot; LAST = state; if (!slot) return;
    if (!state || state.error) { slot.hidden = !(state && state.error); slot.textContent = state && state.error ? state.error : ''; return; }
    SKEW = (state.now || Date.now() / 1000) - Date.now() / 1000;
    var batches = (state.batches || []).filter(function (b) { return b.state === 'open' || b.items.some(function (x) { return x.state === 'open'; }); });
    var legacy = state.legacy || [], reg = state.assumptions || [];
    slot.hidden = !batches.length && !legacy.length && !reg.length && !ERR;
    if (slot.hidden) { slot.innerHTML = ''; return; }
    var err = slot.querySelector(':scope > .q-err') || el('p', 'q-err'); err.textContent = ERR; err.hidden = !ERR; if (!err.parentNode) slot.prepend(err);
    var list = slot.querySelector(':scope > .q-batches') || el('div', 'q-batches'); if (!list.parentNode) slot.append(list);
    var want = batches.map(function (b) { return b.id; }).concat(legacy.length ? ['legacy'] : []);
    Array.prototype.slice.call(list.children).forEach(function (c) { if (want.indexOf(c.dataset.batch) < 0) c.remove(); });
    batches.concat(legacy.length ? [{ id: 'legacy', legacy: true, items: legacy, state: 'open' }] : []).forEach(function (b) {
      var box = list.querySelector('[data-batch="' + b.id + '"]');
      if (!box) { box = el('section', 'q-batch'); box.dataset.batch = b.id; box.append(el('header'), el('p', 'q-why'), el('div', 'q-items')); list.append(box); }
      var head = b.legacy ? (function () { var h = el('header', 'q-bh'); h.innerHTML = svg(I.q) + '<strong>MEASUREMENTS</strong><span class="q-when">no deadline</span>'; return h; })() : batchHead(b);
      var hs = head.outerHTML.replace(/ in \d+ (min|h)[^<]*/, '');
      if (box.firstChild.dataset.hs !== hs || !b.legacy) { head.dataset.hs = hs; box.firstChild.replaceWith(head); }
      box.querySelector('.q-why').textContent = b.why || ''; box.querySelector('.q-why').hidden = !b.why;
      keep(box.querySelector('.q-items'), b.items.map(itemNode));
    });
    var r = slot.querySelector(':scope > .q-reg');
    if (!reg.length) { if (r) r.remove(); return; }
    if (!r) { r = el('details', 'q-reg'); r.append(el('summary'), el('div', 'q-items')); slot.append(r); }
    r.firstChild.innerHTML = svg(I.a) + '<strong>ASSUMED</strong><span class="q-n">' + reg.length + '</span><span class="q-when">the agent’s values until you answer</span>';
    keep(r.querySelector('.q-items'), reg.map(function (q) {
      var w = el('div', 'q-item s-assumed'); w.dataset.q = q.id; w.dataset.sig = q.id + ':' + q.revision + ':assumed:' + (q.assumed || {}).display;
      var row = el('p', 'q-arow'), a = q.assumed || {};
      row.innerHTML = '<span>' + esc(q.title) + '</span><b>' + esc(a.display) + '</b>' + (a.source ? '<a href="' + esc(a.source) + '" target="_blank" rel="noopener noreferrer" title="' + esc(a.basis || 'source') + '">source</a>' : '<i title="' + esc(a.basis) + '">' + esc(a.basis) + '</i>');
      var b = el('button', 'q-ans', 'ANSWER'); b.type = 'button'; b.setAttribute('aria-expanded', String(!!OPEN[q.id]));
      var body = el('div', 'q-abody'); body.hidden = !OPEN[q.id];
      b.onclick = function () { OPEN[q.id] = !OPEN[q.id]; body.hidden = !OPEN[q.id]; b.setAttribute('aria-expanded', String(!!OPEN[q.id])); if (OPEN[q.id] && !body.firstChild) body.append(itemNode(Object.assign({}, q, { state: 'open' }))); };
      if (OPEN[q.id]) body.append(itemNode(Object.assign({}, q, { state: 'open' })));
      row.append(b); w.append(row, body); return w;
    }));
  }
  function waiting(state) { return state && state.counts ? state.counts.waiting || 0 : 0; }
  // ---------------- Settings: the default deadline of a new batch ----------------
  document.addEventListener('board-settings', function (e) {
    var host = e.detail && e.detail.querySelector ? e.detail.querySelector('#set-approvals') : null; if (!host) return;
    var box = host.parentNode.querySelector('#set-questions') || el('div', 'sg'); box.id = 'set-questions'; if (!box.parentNode) host.after(box);
    var cur = LAST && LAST.settings ? LAST.settings.deadlineMin : 30;
    box.innerHTML = '<label for="set-qdl">Questions</label><select id="set-qdl">' + [[10, '10 min'], [30, '30 min'], [60, '1 hour'], [240, '4 hours'], [1440, '24 hours']].map(function (o) {
      return '<option value="' + o[0] + '"' + (o[0] === cur ? ' selected' : '') + '>answer within ' + o[1] + '</option>'; }).join('') + '</select><small>then the agent goes on with assumed values</small>';
    box.querySelector('select').onchange = function (ev) { post('questions/settings', { deadlineMin: +ev.target.value }).then(refresh, fail); };
  });
  setInterval(function () { if (ROOT && LAST && !document.hidden) ROOT.querySelectorAll('.q-batch').forEach(function (b) {          // (the countdown, every 20 s)
    var x = (LAST.batches || []).find(function (y) { return y.id === b.dataset.batch; }), w = b.querySelector('.q-when');
    if (x && x.state === 'open' && w) w.textContent = 'by ' + hhmm(x.deadline) + ' · ' + left(x.deadline);
  }); }, 20000);
  window.BoardQuestions = { render: render, waiting: waiting, form: form, state: function () { return LAST; } };
  window.ProjectQuestions = window.BoardQuestions;
})();
