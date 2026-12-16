/* turns.js — a project agent's turn, live in the chat (9 Dec 2026): its phase (ASK, RESEARCH, CONCEPT, CAD, CHECKS, REVIEW), its own status
   text and latest steps while it runs, the revisions it saved (grouped under the turn), the concept card, the definition of done and the
   independent review. The chat rows carry it (GET /p/<id>/chat: row.progress, project_progress.py). work8.js and project-tools.js call
   TurnProgress.block(row) under each request and TurnProgress.label(row) for the header line. */
(function () {
  'use strict';
  var OPEN = {}, PHASES = [['asking', 'ASK'], ['researching', 'RESEARCH'], ['concept', 'CONCEPT'], ['CAD', 'CAD'], ['checks', 'CHECKS'], ['review', 'REVIEW']];
  function el(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function dur(s) { s = Math.max(0, Math.round(s || 0)); return s < 60 ? s + ' s' : s < 3600 ? Math.floor(s / 60) + ' min' : Math.floor(s / 3600) + ' h ' + Math.round(s % 3600 / 60) + ' min'; }
  function hhmm(t) { var d = new Date(t * 1000), p = function (n) { return (n < 10 ? '0' : '') + n; }; return p(d.getHours()) + ':' + p(d.getMinutes()); }
  function phaseName(k) { var f = PHASES.find(function (x) { return x[0] === k; }); return f ? f[1] : String(k || '').toUpperCase(); }
  function strip(p, live) {
    var s = el('div', 'tp-ph'), seen = p.phases || [];
    PHASES.forEach(function (x) {
      var c = el('span', 'tp-c', x[1]);
      if (live && p.phase === x[0]) c.className += ' now'; else if (seen.indexOf(x[0]) >= 0) c.className += ' was';
      s.append(c);
    });
    return s;
  }
  function conceptCard(c) {
    var box = el('div', 'tp-concept'), t = el('table', 'tp-tb'), head = t.createTHead().insertRow();
    box.append(el('p', 'tp-k', 'CONCEPTS · ' + (c.problem || '')));
    ['', 'PARTS', 'COST', 'TOOLS', 'RISK', 'SAFETY'].forEach(function (h) { head.append(el('th', '', h)); });
    var b = t.createTBody();
    (c.concepts || []).forEach(function (x) {
      var r = b.insertRow(); if (x.id === c.chosen) r.className = 'pick'; if (!x.feasible) r.className += ' nf';
      var name = r.insertCell(); name.textContent = (x.id === c.chosen ? '▸ ' : '') + x.name + (x.kind === 'buy' ? ' (buy)' : '');
      if (x.link) { var a = el('a', '', '↗'); a.href = x.link; a.target = '_blank'; a.rel = 'noopener noreferrer'; name.append(' ', a); }
      [x.parts, x.cost, x.tools, x.risk, x.safety].forEach(function (v) { r.insertCell().textContent = v; });
    });
    box.append(t, el('p', 'tp-why', (c.question ? 'Your choice is asked (Needs you). ' : 'Chosen: ') + (c.why || '')));
    return box;
  }
  function block(row) {
    var p = row.progress; if (!p) return null;
    var live = row.state === 'pending' && !p.ended, id = String(row.id);
    var box = el('details', 'tp' + (live ? ' live' : '')); box.dataset.mid = id;
    box.open = OPEN[id] != null ? OPEN[id] : live;
    box.addEventListener('toggle', function () { OPEN[id] = box.open; });
    var sum = el('summary'), line = [];
    if (live) line.push(phaseName(p.phase) + ' · ' + dur(p.elapsed));
    else line.push(dur((p.ended || p.updated) - p.started));
    if ((p.revisions || []).length) line.push(p.revisions.length + ' revision' + (p.revisions.length === 1 ? '' : 's') + ' r' + p.revisions[0].revision + (p.revisions.length > 1 ? '–r' + p.revisions[p.revisions.length - 1].revision : ''));
    if (p.questions) line.push(p.questions.count + ' question' + (p.questions.count === 1 ? '' : 's') + ' asked');
    if (p.concept) line.push('concept: ' + p.concept.chosen);
    if (p.gate) line.push(p.gate.ok ? 'done ✓' : 'open: ' + (p.gate.failing || []).length);
    if (p.review) line.push('review: ' + p.review.findings + (p.review.open != null ? ' (' + p.review.open + ' open)' : ''));
    sum.append(strip(p, live), el('span', 'tp-line', line.join(' · ')));
    if (!live && p.state === 'error') sum.append(el('span', 'tp-bad', 'failed'));          // (12 Dec: red only for a turn that really failed)
    else if (!live && p.state === 'stopped') sum.append(el('span', 'tp-line', 'stopped by you'));          // (the owner's STOP: no failure)
    box.append(sum);
    if (live && p.eta) box.append(el('p', 'tp-eta', eta(p)));          // (13 Dec: by what time the agent expects to be done: its own estimate, project_turn.py eta)
    if (live && p.status) box.append(el('p', 'tp-status', p.status));
    if (live && (p.events || []).length) {
      var ul = el('ul', 'tp-ev');
      p.events.slice(-8).forEach(function (e) {          // (12 Dec) a call the tools sent back ('retry', project_progress.shown): muted, plain words, its reason on hover
        var li = el('li', 'k-' + e.kind); if (e.detail) li.title = e.detail;
        li.append(el('time', '', hhmm(e.t)), el('span', '', e.text)); ul.append(li);
      });
      box.append(ul);
    }
    if ((p.revisions || []).length) {
      var rv = el('div', 'tp-rev'); rv.append(el('p', 'tp-k', 'REVISIONS THIS TURN · ' + p.revisions.length));
      p.revisions.forEach(function (r) {
        var a = el('a', '', 'r' + r.revision); a.href = '?rev=' + r.revision; a.title = 'Open this revision';
        var li = el('p', 'tp-r'); li.append(a, el('span', '', r.message + (r.parts && r.parts.length ? ' · ' + r.parts.length + ' component' + (r.parts.length === 1 ? '' : 's') : '')));
        rv.append(li);
      });
      box.append(rv);
    }
    if (p.concept) box.append(conceptCard(p.concept));
    if (p.questions) box.append(el('p', 'tp-q', 'Asked ' + p.questions.count + ' question' + (p.questions.count === 1 ? '' : 's') + (p.questions.deadline ? ' · answer by ' + hhmm(p.questions.deadline) : '') + ' (Needs you, on the right)'));
    if (p.gate) {
      var g = el('div', 'tp-gate' + (p.gate.ok ? ' ok' : '')); g.append(el('p', 'tp-k', 'DEFINITION OF DONE · r' + p.gate.revision + ' · ' + (p.gate.ok ? 'met' : p.gate.summary)));
      (p.gate.items || []).filter(function (x) { return !x.ok; }).forEach(function (x) { g.append(el('p', 'tp-gi', x.label + ': ' + x.detail)); });
      box.append(g);
    }
    if (p.review && (p.review.items || []).length) {
      var rr = el('div', 'tp-gate'); rr.append(el('p', 'tp-k', 'INDEPENDENT REVIEW · ' + p.review.findings));
      p.review.items.forEach(function (f) { rr.append(el('p', 'tp-gi' + (f.status && f.status !== 'open' ? ' res' : ''), f.id + ' ' + f.kind + (f.status ? ' · ' + f.status : '') + ': ' + f.problem)); });
      box.append(rr);
    }
    return box;
  }
  function eta(p) { return (p.eta.what || 'Done') + ' by ' + hhmm(p.eta.t); }
  function label(row, provider) {
    var p = row.progress || {};
    return (provider || 'Agent') + ' · ' + phaseName(p.phase === 'starting' ? 'starting' : p.phase) + (p.elapsed != null ? ' · ' + dur(p.elapsed) : '') + (p.eta ? ' · ' + eta(p) : '');
  }
  window.TurnProgress = { block: block, label: label, eta: function (p) { return p && p.eta ? eta(p) : ''; } };
})();
