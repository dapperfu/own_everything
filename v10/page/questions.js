/* questions.js — the owner's QUESTIONS in the dashboard (9 Dec 2026): typed question cards (number, choice, yes/no, text, photo, location) in
   batches with a deadline, SEND (continue with the answers so far), the batch's deadline, and the ASSUMED values the owner can still answer.
   They live in the same NEEDS YOU box as the approvals (approvals.js hosts them: it calls BoardQuestions.render(slot, state) with the
   questions that ride on its queue state, and counts BoardQuestions.waiting(state) in its header and on the ACTIVITY tab).
   BoardQuestions.form(item, base, save) is also the typed form of the measurement dialog and the phone page (measurements.js).
   Answers go to /p/<id>/answer (the project token from /p/<id>/questions); a photo is uploaded first (/p/<id>/upload).
   (16 Dec) What the agent asks also comes up at once in a pop-up, one question a page, with Skip and an answer in the person's own words
   (popup below); the same answers, the same endpoint. */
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
        if (!r.ok) { var e = new Error(j.error || 'HTTP ' + r.status); e.status = r.status; throw e; }          // (16 Dec: the pop-up tells a 409 apart)
        return j;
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
  // '≈ 2 mm if you skip'; where it comes from on hover and behind its source's ↗, never a paragraph. (16 Dec) The value in use when there is
  // one; with none yet, the person's own words where a value is needed (a measurement), else SKIPPED
  function assumedText(a) { return a.value != null ? a.display : a.note ? '“' + a.note + '”' : 'SKIPPED'; }
  // (16 Dec) the person closed it from the pop-up: Skip, or their own words where a value is needed (the mark stays when the agent later records one)
  function ownerSaid(q) { var a = q && q.assumed; return !!a && (a.skipped === true || !!a.note); }
  function fallbackNote(card, q) {
    var fb = q.assumed || q.fallback, a = q.assumed, own = !!a && a.value == null;
    if (!fb || !(fb.display || own)) return card;
    var note = el('p', 'q-fb'); note.innerHTML = (own ? (a.note ? esc(assumedText(a)) : '<b>SKIPPED</b>') : a ? '<b>ASSUMED</b> ' + esc(fb.display) : '≈ ' + esc(fb.display) + ' if you skip') +
      (fb.source && !own ? ' <a href="' + esc(fb.source) + '" target="_blank" rel="noopener noreferrer" aria-label="Its source" title="Its source">↗</a>' : '');
    if (fb.basis && !own) note.title = fb.basis;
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
    if (q.state === 'assumed' && ownerSaid(q)) {          // (16 Dec) skipped, or words given, in the pop-up: one line like an answer; a late answer is in the register
      wrap.dataset.sig = key + ':' + (q.assumed.note || '');
      wrap.innerHTML = '<p class="q-done q-own">' + svg(I.a) + '<span>' + esc(q.title) + '</span>' + (q.assumed.note ? '<b>' + esc('“' + q.assumed.note + '”') + '</b>' : '<b class="q-sk">SKIPPED</b>') + '</p>';
      return wrap;
    }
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
  // (16 Dec) the label of what waits ('3 QUESTIONS', 'MEASUREMENTS') opens the pop-up at its first question: the way back to it after a close
  function opener(h, bid) { var b = h.querySelector('.q-open'); if (b) b.onclick = function () { openAt(bid); }; return h; }
  function batchHead(b) {
    var h = el('header', 'q-bh'), open = b.items.filter(function (x) { return x.state === 'open'; }).length, done = b.items.length - open;
    if (b.state !== 'open') { h.innerHTML = svg(I.q) + '<strong>' + esc(b.state === 'expired' ? 'DEADLINE PASSED' : b.state === 'sent' ? 'SENT' : 'ANSWERED') + '</strong><span class="q-when">' + hhmm(b.ready || b.deadline) + '</span>'; return h; }
    h.innerHTML = '<button type="button" class="q-open">' + svg(I.clock) + '<strong>' + open + ' QUESTION' + (open === 1 ? '' : 'S') + '</strong></button><span class="q-when" title="Then the agent continues with ASSUMED values">by ' + hhmm(b.deadline) + ' · ' + left(b.deadline) + '</span>';
    var sel = el('select', 'q-dl'); sel.setAttribute('aria-label', 'Change the deadline'); sel.add(new Option('deadline…', ''));
    [[10, '10 min'], [30, '30 min'], [60, '1 h'], [240, '4 h'], [1440, '24 h']].forEach(function (o) { sel.add(new Option('in ' + o[1], o[0])); });
    // (16 Dec) the header stays while nothing in it changed (render): the select and SEND come back by themselves after a click
    sel.onchange = function () { if (!sel.value) return; post('questions/deadline', { batch: b.id, minutes: +sel.value }).then(function () { sel.value = ''; refresh(); }, function (e) { sel.value = ''; fail(e); }); };
    var send = el('button', 'q-send'); send.type = 'button'; send.dataset.batch = b.id;
    send.innerHTML = svg(I.send) + '<span>' + (done ? 'SEND ' + done : 'CONTINUE') + '</span>';
    send.title = done ? 'Continue now with these answers; the rest become ASSUMED' : 'Continue now: every question becomes an ASSUMED value';
    send.onclick = function () { send.disabled = true; post('questions/send', { batch: b.id }).then(refresh, function (e) { send.disabled = false; fail(e); }); };
    h.append(sel, send);
    return opener(h, b.id);
  }
  function fail(e) { ERR = e.message; if (LAST) render(ROOT, LAST); }
  function render(slot, state) {
    ROOT = slot; LAST = state;
    try { popup(state); } catch (e) { setTimeout(function () { throw e; }); }          // (16 Dec: the pop-up; a fault there never keeps NEEDS YOU from drawing)
    if (!slot) return;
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
      var head = b.legacy ? (function () { var h = el('header', 'q-bh'); h.innerHTML = '<button type="button" class="q-open">' + svg(I.q) + '<strong>MEASUREMENTS</strong></button><span class="q-when">no deadline</span>'; return opener(h, 'legacy'); })() : batchHead(b);
      var hs = head.outerHTML.replace(/ in \d+ (min|h)[^<]*/, '');
      if (box.firstChild.dataset.hs !== hs) { head.dataset.hs = hs; box.firstChild.replaceWith(head); }          // (16 Dec: kept while unchanged, its label's focus too; the countdown below)
      box.querySelector('.q-why').textContent = b.why || ''; box.querySelector('.q-why').hidden = !b.why;
      keep(box.querySelector('.q-items'), b.items.map(itemNode));
    });
    var r = slot.querySelector(':scope > .q-reg');
    if (!reg.length) { if (r) r.remove(); return; }
    if (!r) { r = el('details', 'q-reg'); r.append(el('summary'), el('div', 'q-items')); slot.append(r); }
    r.firstChild.innerHTML = svg(I.a) + '<strong>ASSUMED</strong><span class="q-n">' + reg.length + '</span><span class="q-when">the agent’s values until you answer</span>';
    keep(r.querySelector('.q-items'), reg.map(function (q) {
      var w = el('div', 'q-item s-assumed'); w.dataset.q = q.id; w.dataset.sig = q.id + ':' + q.revision + ':assumed:' + (q.assumed || {}).display + ':' + (q.assumed || {}).note + ':' + (q.assumed || {}).value;
      var row = el('p', 'q-arow'), a = q.assumed || {}, own = a.value == null;          // (16 Dec: no value yet after the person's Skip or words: those, no source)
      row.innerHTML = '<span>' + esc(q.title) + '</span><b>' + esc(assumedText(a)) + '</b>' + (own ? '' : a.source ? '<a href="' + esc(a.source) + '" target="_blank" rel="noopener noreferrer" title="' + esc(a.basis || 'source') + '">source</a>' : '<i title="' + esc(a.basis) + '">' + esc(a.basis) + '</i>');
      var b = el('button', 'q-ans', 'ANSWER'); b.type = 'button'; b.setAttribute('aria-expanded', String(!!OPEN[q.id]));
      var body = el('div', 'q-abody'); body.hidden = !OPEN[q.id];
      b.onclick = function () { OPEN[q.id] = !OPEN[q.id]; body.hidden = !OPEN[q.id]; b.setAttribute('aria-expanded', String(!!OPEN[q.id])); if (OPEN[q.id] && !body.firstChild) body.append(itemNode(Object.assign({}, q, { state: 'open' }))); };
      if (OPEN[q.id]) body.append(itemNode(Object.assign({}, q, { state: 'open' })));
      row.append(b); w.append(row, body); return w;
    }));
  }
  // ---------------- (16 Dec) the pop-up: what the agent asks comes up at once, one question a page ----------------
  // It holds what NEEDS YOU counts as questions (counts.waiting): the open items of open batches and the measurement cards asked outside a batch;
  // (17 Dec) and what went past its deadline without the person (ASSUMED by the deadline or the agent, or still with no value), until they deal
  // with it: its page shows the value in use, Next answers it late, Other gives words, Skip keeps that value (the server records it, so it never
  // comes back; project_questions.dealt). Approvals and issues stay in NEEDS YOU. A page is the item's own card (its picture, words and answer
  // control; its own Save hidden), an answer in the person's own words (Other; not on a text question, already words), Skip and Next (Done on
  // the last page): the same answers, the same endpoint as NEEDS YOU. Closing it answers nothing: the questions stay in NEEDS YOU, come back
  // behind the next new question, and once by themselves (10 minutes after the close, or 5 minutes before their deadline when that is sooner and
  // more than 5 minutes were left at the close; 17 Dec: the close is kept per project, localStorage 'questions-later:<project>', so a reload or a
  // visit to another project keeps it); closed again, they wait in NEEDS YOU, where the batch's label opens the pop-up again. It never
  // interrupts: it waits while another pop-up or the picture viewer is open, a pointer button is held, a key was pressed in the last 4 s, or the
  // tab is hidden. This browser keeps, per project, the ids that waited in the last state it handled (localStorage 'questions-seen:<project>'):
  // a question is new when it waits and is not among them; the first state only records them, so what already waits when a page opens stays in
  // NEEDS YOU and a reload opens nothing but a return that is due.
  var SEEN = 'questions-seen:' + pid, SEENMEM = null, BACK = 'questions-later:' + pid, BACKMEM, POP = null, LATERT = 0, RETRYT = 0, HELD = false, KEYED = 0;
  var QUIET = 4000, RETRY = 1500, LAST_CALL = 300;
  function clock() { return Date.now() / 1000 + SKEW; }
  function seenGet() {
    try { var s = localStorage.getItem(SEEN); if (s != null) { var a = JSON.parse(s); if (Array.isArray(a)) return a; } } catch (e) { /* below */ }
    return SEENMEM;
  }
  function seenSet(ids) { SEENMEM = ids.slice(); try { localStorage.setItem(SEEN, JSON.stringify(ids)); } catch (e) { /* this visit only */ } }
  // (17 Dec) the questions left at a close: {ids, at and after (server seconds), dl (their batches' deadlines then)}, or null; this page's copy
  // only when the browser refused to keep it
  function laterGet() {
    var v = BACKMEM;
    if (v === undefined) try { var s = localStorage.getItem(BACK); v = s == null ? null : JSON.parse(s); } catch (e) { v = null; }
    if (!v || !Array.isArray(v.ids) || typeof v.at !== 'number' || typeof v.after !== 'number') return null;
    if (!v.dl || typeof v.dl !== 'object') v.dl = {};
    return v;
  }
  function laterSet(v) {
    BACKMEM = v;
    try { if (v) localStorage.setItem(BACK, JSON.stringify(v)); else localStorage.removeItem(BACK); BACKMEM = undefined; } catch (e) { /* this visit only */ }
  }
  // (17 Dec) the person dealt with this ASSUMED value: Skip or words in the pop-up, SEND, Skip on the value in use (project_questions.dealt)
  function dealt(a) { return !!a && (!!a.acknowledged || a.by === 'owner' || a.skipped === true || !!a.note); }
  function owed(x, b) {                  // waiting, or past its deadline without the person: ASSUMED by the deadline or the agent, or no value yet
    if (x.state === 'open') return !b || b.state === 'open' || b.state === 'expired';
    return x.state === 'assumed' && !!x.batch && !dealt(x.assumed);
  }
  function queue(state) {                // what the person has not dealt with, oldest first: a batch by its time, then its own order; an ASSUMED one
    var rows = [], got = {};             // outside the batches the state lists (a day old), and a card outside a batch, by its own time
    (state && state.batches || []).forEach(function (b) { (b.items || []).forEach(function (x, i) { if (owed(x, b)) { got[x.id] = 1; rows.push({ q: x, b: b, t: b.created || 0, i: i }); } }); });
    (state && state.assumptions || []).forEach(function (x) { if (!got[x.id] && owed(x, null)) rows.push({ q: x, b: null, t: x.created || 0, i: 0 }); });
    (state && state.legacy || []).forEach(function (x) { rows.push({ q: x, b: null, t: x.created || 0, i: 0 }); });
    return rows.sort(function (a, b) { return a.t - b.t || a.i - b.i; });
  }
  function idsOf(rows) { return rows.map(function (r) { return r.q.id; }); }
  function find(state, id) {             // an item by its id wherever the state has it (waiting, answered, ASSUMED) -> {q, b} or null
    var hit = null;
    (state && state.batches || []).some(function (b) { return (b.items || []).some(function (x) { if (x.id === id) hit = { q: x, b: b }; return !!hit; }); });
    if (!hit) (state && state.legacy || []).concat(state && state.assumptions || []).some(function (x) { if (x.id === id) hit = { q: x, b: null }; return !!hit; });
    return hit;
  }
  function blocked() { return document.hidden || HELD || Date.now() - KEYED < QUIET || !!document.querySelector('dialog[open]') || !!document.getElementById('lb'); }
  function retry() { if (!RETRYT && !document.hidden) RETRYT = setTimeout(function () { RETRYT = 0; if (LAST) popup(LAST); }, RETRY); }
  document.addEventListener('visibilitychange', function () {          // (back on the tab: the state is read again first, a project page reads none while hidden)
    if (document.hidden || !LAST) return;
    if (window.BoardApprovals && BoardApprovals.reload) BoardApprovals.reload(); else popup(LAST);
  });
  document.addEventListener('pointerdown', function (e) { if (!(POP && POP.d.contains(e.target))) HELD = true; }, true);
  document.addEventListener('pointermove', function (e) { if (HELD && !e.buttons) HELD = false; }, true);
  document.addEventListener('pointerup', function () { HELD = false; }, true);
  document.addEventListener('pointercancel', function () { HELD = false; }, true);
  window.addEventListener('blur', function () { HELD = false; });
  document.addEventListener('keydown', function (e) { if (!(POP && POP.d.contains(e.target))) KEYED = Date.now(); }, true);
  function popup(state) {                // every state the page reads (render): open, add to or move the pop-up
    if (!state || state.error || !window.BoardDialogs || (state.project && state.project !== pid)) return;
    SKEW = (state.now || Date.now() / 1000) - Date.now() / 1000;
    var now = idsOf(queue(state)), seen = seenGet();
    if (seen === null) { seenSet(now); return; }
    var fresh = now.filter(function (id) { return seen.indexOf(id) < 0; });
    if (POP) { take(fresh); seenSet(now); return; }
    if (fresh.length) {
      if (blocked()) { retry(); return; }          // (the ids stay as they were: it opens once nothing is in the way)
      laterSet(null); arm(); seenSet(now);
      open('new', fresh.concat(now.filter(function (id) { return fresh.indexOf(id) < 0; })));          // (the new ones first, then what waited)
      return;
    }
    seenSet(now);
    var later = laterGet();
    if (!later) return;
    var left = later.ids.filter(function (id) { return now.indexOf(id) >= 0; });
    if (!left.length) { laterSet(null); arm(); return; }
    if (left.length < later.ids.length) { later.ids = left; laterSet(later); }
    if (clock() < due(state, later)) { arm(); return; }
    if (blocked()) { retry(); return; }
    laterSet(null); arm(); open('back', left);          // (in the order they had when closed: it opens where the person left it; once per close)
  }
  function due(state, later) {           // when the questions closed come back by themselves (server seconds)
    var t = later.at + later.after;
    later.ids.forEach(function (id) {    // (17 Dec: a last call only while its batch still waits; past its deadline, the return after the close)
      var h = find(state, id), was = h && h.b ? later.dl[h.b.id] : null;
      if (was != null && was - later.at > LAST_CALL && h.b.state === 'open') t = Math.min(t, h.b.deadline - LAST_CALL);
    });
    return t;
  }
  function arm() {                       // one timer for that moment (the deadline may move: each state sets it again)
    clearTimeout(LATERT); LATERT = 0;
    var later = laterGet();
    if (!later || !LAST) return;
    LATERT = setTimeout(function () { LATERT = 0; if (LAST) popup(LAST); }, Math.max(0, Math.min((due(LAST, later) - clock()) * 1000 + 50, 2e9)));
  }
  function openAt(bid) {                 // the label in NEEDS YOU: its questions first, then the rest that waits
    if (POP || !LAST || !window.BoardDialogs) return;
    var rows = queue(LAST), mine = idsOf(rows.filter(function (r) { return bid === 'legacy' ? !r.b : !!r.b && r.b.id === bid; })), all = idsOf(rows);
    if (!mine.length) return;
    laterSet(null); arm(); seenSet(all);
    open('label', mine.concat(all.filter(function (id) { return mine.indexOf(id) < 0; })));
  }
  function open(kind, pages) {
    var s = BoardDialogs.sheet('Question', { cls: 'q-pop', full: true, dirty: typed, onClose: closed });
    var page = el('div', 'q-page'), err = el('p', 'q-perr'), acts = el('div', 'bd-acts'), skipB = el('button', 'btn q-skip', 'Skip'), nextB = el('button', 'btn primary q-next', 'Next');
    err.setAttribute('role', 'alert'); skipB.type = nextB.type = 'button';
    acts.append(skipB, nextB); s.body.append(page, err, acts);
    POP = { d: s.dialog, title: s.title, page: page, err: err, next: nextB, pages: pages.slice(), at: 0, kind: kind, id: null, q: null, sig: '', busy: false, other: null };
    skipB.onclick = skip; nextB.onclick = next;
    s.dialog.addEventListener('keydown', enter, true);
    draw();
  }
  function sigOf(h) { return [h.q.state, h.q.revision, h.b ? h.b.state : '', JSON.stringify(h.q.assumed || null)].join('|'); }
  function title() {
    var p = POP, n = p.pages.length;
    p.title.textContent = n > 1 ? 'Question ' + (p.at + 1) + ' of ' + n : 'Question';
    p.next.textContent = p.at >= n - 1 ? 'Done' : 'Next';
  }
  function draw(msg, words) {            // the page shown: the item's own card, Other, the error line
    var p = POP; if (!p) return;
    var id = p.pages[p.at], h = find(LAST, id);
    if (!h) { step(); return; }
    p.id = id; p.q = h.q; p.sig = sigOf(h); p.other = null;
    p.page.textContent = ''; p.err.textContent = msg || '';
    var card = form(h.q, BASE, function (a) { return save(id, a); });
    if (h.q.state === 'assumed' || (h.b && h.b.state !== 'open')) inUse(card, h.q);
    p.page.append(card);
    if (h.q.kind !== 'text') {
      var o = el('input', 'q-other'), f = card.querySelector('form');
      o.type = 'text'; o.maxLength = 500; o.placeholder = 'Other: your own answer'; o.setAttribute('aria-label', 'Other answer');
      o.oninput = function () { if (f) f.classList.toggle('q-off', !!o.value.trim()); };
      if (words) { o.value = words; o.oninput(); }
      p.page.append(o); p.other = o;
    }
    title();
    var phone = window.matchMedia && matchMedia('(max-width:700px)').matches;
    var first = phone ? null : card.querySelector('form :is(input,select,textarea,button):not(.primary)');
    try { (first || p.next).focus({ preventScroll: true }); } catch (e) { /* not focusable */ }
  }
  // (17 Dec) a question past its deadline or ASSUMED: the value the design uses now, in plain words, above its answer (its source behind ↗)
  function inUse(card, q) {
    var a = q.assumed, has = !!a && a.value != null, line = card.querySelector('.q-fb');
    if (!line) { line = el('p', 'q-fb'); card.insertBefore(line, card.querySelector('form') || null); }
    line.innerHTML = 'In use: <b>' + esc(has ? a.display : 'nothing yet') + '</b>' +
      (has && a.source ? ' <a href="' + esc(a.source) + '" target="_blank" rel="noopener noreferrer" aria-label="Its source" title="Its source">↗</a>' : '');
    if (has && a.basis) line.title = a.basis; else line.removeAttribute('title');
  }
  function typed() {                     // what the person entered on this page and did not send
    var p = POP; if (!p) return false;
    if (DIRTY[p.id] || (p.other && p.other.value.trim())) return true;
    return [].some.call(p.page.querySelectorAll('form input:not([type]), form input[type=number], form input[type=text], form textarea'), function (x) { return x.value !== x.defaultValue; });
  }
  function busy() { var p = POP, b = p && p.page.querySelector('form > button.btn.primary'); return !p || p.busy || !!(b && b.disabled); }
  function prune() {                     // a page not shown yet whose question the person dealt with elsewhere (answered, skipped) goes
    var p = POP, w = idsOf(queue(LAST));
    p.pages = p.pages.filter(function (id, i) { return i <= p.at || w.indexOf(id) >= 0; });
  }
  function take(fresh) {                 // a state while it is open: new questions at the end; the page shown is never replaced under the person
    var p = POP;
    fresh.forEach(function (id) { if (p.pages.indexOf(id) < 0) p.pages.push(id); });
    prune();
    var h = find(LAST, p.id);
    if (busy() || typed()) { title(); return; }          // (its Next or Skip says what happened: a 409 moves on)
    if (!h || h.q.state === 'answered') { step(); return; }
    if (sigOf(h) !== p.sig) { draw(); return; }          // (ASSUMED meanwhile: its page shows the value in use; Next answers it, Skip keeps it)
    title();
  }
  function step() {                      // the next page, or the end: the pop-up closes itself
    var p = POP; if (!p) return;
    delete DIRTY[p.id];
    prune();
    if (p.at >= p.pages.length - 1) { p.finished = true; p.d.close(); return; }
    p.at++; draw();
  }
  function done(id) { var p = POP; if (!p || p.id !== id) return; delete DIRTY[id]; refresh(); step(); }
  function failed(e, id, words) {
    var p = POP; if (!p || p.id !== id) return;
    if (e.status !== 409) { p.err.textContent = e.message; return; }
    Promise.resolve(window.BoardApprovals && BoardApprovals.reload ? BoardApprovals.reload() : null).catch(function () {}).then(function () {
      if (!POP || POP.id !== id) return;
      var h = find(LAST, id);
      delete DIRTY[id];
      if (!h || h.q.state === 'answered') step(); else draw(e.message, words);          // (answered meanwhile: on; else the page with its new revision)
    });
  }
  function save(id, a) {                 // the card's own save, its checks passed: the answer NEEDS YOU sends
    if (!POP || POP.id !== id) return Promise.resolve();
    POP.err.textContent = '';
    return post('answer', a).then(function () { done(id); }, function (e) { failed(e, id); throw new Error(''); });          // (the error in the pop-up's line)
  }
  function next() {
    var p = POP; if (busy()) return;
    var q = p.q, words = p.other ? p.other.value.trim() : '', f = p.page.querySelector('form');
    p.err.textContent = '';
    if (words) {
      p.busy = true;
      post('answer', { id: q.id, revision: q.revision, other: words }).then(function () { p.busy = false; done(q.id); }, function (e) { p.busy = false; failed(e, q.id, words); });
      return;
    }
    if (!f) return;
    var valid = f.checkValidity();
    if (!valid || (q.kind === 'yesno' && !f.querySelector('.q-yn [aria-pressed="true"]'))) { p.err.textContent = 'Answer first.'; if (!valid) f.reportValidity(); return; }
    f.requestSubmit();
  }
  function skip() {                      // an open question takes its fallback; (17 Dec) on a value in use, the person keeps it (recorded: it never comes back)
    var p = POP; if (busy()) return;
    var q = p.q;
    p.err.textContent = '';
    p.busy = true;
    post('answer', { id: q.id, revision: q.revision, skip: true }).then(function () { p.busy = false; done(q.id); }, function (e) { p.busy = false; failed(e, q.id); });
  }
  function enter(e) {                    // Enter is Next, except in a text box, on a button, or with a modifier
    if (e.key !== 'Enter' || e.isComposing || e.shiftKey || e.altKey || e.ctrlKey || e.metaKey || !POP) return;
    var t = e.target;
    if (!t || !t.closest || !POP.d.contains(t) || t.closest('textarea,button,a,summary,input[type=file]')) return;
    e.preventDefault(); next();
  }
  function closed() {                    // closed by the person: what is left waits in NEEDS YOU (it closed itself after the last page: nothing)
    var p = POP; POP = null; if (!p) return;
    delete DIRTY[p.id];
    if (p.finished) return;
    var w = idsOf(queue(LAST)), left = p.pages.slice(p.at).filter(function (id) { return w.indexOf(id) >= 0; }), later = null;
    if (p.kind === 'new' && left.length) {          // (only after it came up for new questions: closed when it came back, or from the label, they wait in NEEDS YOU)
      var dl = {}; left.forEach(function (id) { var h = find(LAST, id); if (h && h.b) dl[h.b.id] = h.b.deadline; });
      later = { ids: left, at: clock(), after: +((window.BoardQuestions || {}).returnAfter) || 600, dl: dl };
    }
    laterSet(later); arm();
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
  // returnAfter: seconds after a close until the questions come back by themselves (a check shortens it)
  window.BoardQuestions = { render: render, waiting: waiting, form: form, state: function () { return LAST; }, returnAfter: 600 };
  window.ProjectQuestions = window.BoardQuestions;
})();
