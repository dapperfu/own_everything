/* load-edit.js (12 Dec) — the board's Analysis, as an agentic CAD: requests go to the agent in the chat; the one direct action is on the forces,
   grabbed and moved in the 3D, with a small bar over it (as X-ray's) that runs that case as a stress test, named, and shows when it will finish.
   (13 Dec) nothing on the left asks or runs: a new test is asked in the chat.
   THE FORCES (review8.js draws and drags them): a press on a force, its grip or its patch takes that foot; (13 Dec) once a force or its patch
   moved, this bar shows over the 3D, under the display buttons
   where X-ray's bar is (on a phone at the bottom of the 3D: at the top it covered the foot): the foot (1, 2: only the feet drawn), its numbers to type (x from
   the rear wheel's contact, z right of the centre, its force, its patch's length along and width across), RESET (the case's own loads), RUN THIS CASE
   (Compute's pop-up, compute.js: a name for the run, where it runs, how long it should take; compute.py runs this case with these feet) and EXIT (Esc: the
   moved loads stay until RESET, also over a reload of the tab). Back to no change (RESET, Cmd+Z: review8.js), the bar goes. The run then shows in Analysis
   under its name, with its cases done and when it should end; once it ends it is listed under RESULTS, where it can be shown (review8.js). */
(function () {
  'use strict';
  if (!window.BoardLoads || !BoardLoads.state || (window.BOARD || {}).project) return;          // (the board's loads)
  var L = window.BoardLoads, view = document.getElementById('view'), ws = document.getElementById('ws-analysis');
  if (!view || !ws) return;
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }

  // ---------------- the bar over the 3D ----------------
  var bar = document.createElement('div');
  bar.id = 'le-bar'; bar.className = 'hud le-bar'; bar.hidden = true; bar.setAttribute('role', 'toolbar'); bar.setAttribute('aria-label', 'Move the forces');
  bar.innerHTML = '<div class="le-row"><b class="le-t">LOADS</b><span class="seg le-feet" role="group" aria-label="Foot"></span>' +
    '<button class="ib" type="button" data-le-act="reset" title="Reset: the case\'s own loads" aria-label="Reset the loads">' + UIKit.icon('reset') + '</button>' +          // (the Move tool's reset: one function, one icon)
    '<button class="btn primary" type="button" data-le-act="run" id="le-run" aria-haspopup="dialog" title="Run this case with these loads: a name, where it runs and how long it takes">RUN THIS CASE</button>' +
    '<button class="btn" type="button" data-le-act="exit" id="le-exit" title="Exit (Esc): the moved loads stay until Reset, also over a reload of this tab">EXIT</button></div>' +
    '<div class="le-row le-nums">' +
    '<label class="le-f" title="From the rear wheel\'s contact, mm"><span>X</span><input data-le="x" type="number" step="5" inputmode="decimal" aria-label="Foot distance from the rear wheel, mm"></label>' +
    '<label class="le-f" title="Right of the centre line, mm"><span>Z</span><input data-le="z" type="number" step="5" inputmode="decimal" aria-label="Foot offset right of the centre, mm"></label>' +
    '<label class="le-f" title="Its downward force, kN"><span>KN</span><input data-le="f" type="number" step="0.05" min="0" max="20" inputmode="decimal" aria-label="Foot force, kN"></label>' +
    '<label class="le-f le-pad" title="The pad it presses on: length along the board × width across, mm"><span>PAD</span><input data-le="l" type="number" step="5" inputmode="decimal" aria-label="Pad length along the board, mm"><i>×</i><input data-le="w" type="number" step="5" inputmode="decimal" aria-label="Pad width across the board, mm"></label>' +
    '<small class="le-u">MM</small></div>';
  view.append(bar);
  var feetBox = bar.querySelector('.le-feet'), fields = [].slice.call(bar.querySelectorAll('[data-le]'));
  // (ANA2, checker: at 1280 x 800 the bar wrapped to three rows) centred over the 3D when it fits there, clear of the tool column and the view cube; when the
  // 3D is too narrow for that, it sits in the band between them, centred there, so its two rows stay two (a phone: at the bottom of the 3D, its CSS)
  function place() {
    bar.style.left = bar.style.right = bar.style.margin = bar.style.maxWidth = '';
    if (bar.hidden || innerWidth < 700) return;
    var v = view.getBoundingClientRect(), vt = document.getElementById('vt'), vc = document.getElementById('vc');
    bar.style.maxWidth = 'none'; var b = bar.getBoundingClientRect(); bar.style.maxWidth = '';
    var r = vt && vt.getClientRects().length ? vt.getBoundingClientRect() : null, q = vc && vc.getClientRects().length ? vc.getBoundingClientRect() : null;
    var lo = (r && r.bottom > b.top ? r.right - v.left : 0) + 8, hi = (q && q.bottom > b.top && q.top < b.bottom ? q.left - v.left : v.width) - 8, mid = v.width / 2;
    if (mid - b.width / 2 >= lo - 0.5 && mid + b.width / 2 <= hi + 0.5) return;          // (centred: the CSS)
    if (b.width > hi - lo) return;          // (no room for one line of each row anywhere: the CSS, its rows wrap)
    bar.style.margin = '0'; bar.style.right = 'auto'; bar.style.maxWidth = Math.floor(hi - lo) + 'px'; bar.style.left = Math.round(lo + (hi - lo - b.width) / 2) + 'px';
  }
  if (window.ResizeObserver) new ResizeObserver(function () { place(); }).observe(view);
  addEventListener('resize', place);
  function num(v, k) { return k === 'f' ? (v / 1000).toFixed(2) : String(Math.round(v * 10) / 10); }
  // the foot being edited is kept clear of the bar (review8.js reveal(): the view pans when the bar would cover it, as on a phone); once the press that
  // opened it is over, so a drag that starts on a grip is never moved under the finger
  var down = false, owe = false, shown = '';
  document.addEventListener('pointerdown', function () { down = true; }, true);
  ['pointerup', 'pointercancel'].forEach(function (k) { document.addEventListener(k, function () { down = false; if (owe) reveal(); }, true); });
  function reveal() { owe = false; requestAnimationFrame(function () { if (!bar.hidden && L.reveal) L.reveal(bar.getBoundingClientRect()); }); }
  function render(s) {
    s = s || L.state();
    var show = !!(s.on && s.moved && s.case && document.body.classList.contains('in-analysis'));          // (13 Dec: only once a force or its patch moved)
    var was = !bar.hidden; bar.hidden = !show;
    var key = show ? s.case.id + ':' + s.foot : '';
    var f = show ? s.feet[s.foot] || s.feet[0] : null;
    // (12 Dec, checker) only the feet drawn on the model: a half's own case loads only that half's foot (the other one only sets the wheel forces)
    var h = show ? s.feet.map(function (q, i) { return q.shown === false ? '' : '<button type="button" data-le-foot="' + i + '" aria-pressed="' + (i === s.foot) + '" title="Foot ' + (i + 1) + ' · ' + esc(q.half) + ' half' + (q.moved ? ' · moved' : '') + '">' + (i + 1) + '</button>'; }).join('') : '';
    var grew = false; if (show && feetBox.getAttribute('data-h') !== h) { feetBox.innerHTML = h; feetBox.setAttribute('data-h', h); grew = true; }
    if (show && (!was || grew || key !== shown)) place();          // (its place before the foot is kept clear of it)
    if (key && key !== shown) { if (down) owe = true; else reveal(); }
    shown = key; if (!show) return;
    fields.forEach(function (el) { var k = el.getAttribute('data-le'); if (el !== document.activeElement) el.value = num(f[k], k); });
    bar.title = s.case.name + ' · moved loads, not run yet';
  }
  document.addEventListener('board-loads', function (e) { render(e.detail); });
  bar.addEventListener('input', function (e) {
    var k = e.target.getAttribute && e.target.getAttribute('data-le'); if (!k) return;
    var v = e.target.value; if (v === '' || !isFinite(+v)) return;
    var o = {}; o[k] = k === 'f' ? +v * 1000 : +v; L.set(L.state().foot, o);
  });
  bar.addEventListener('change', function (e) { if (e.target.getAttribute && e.target.getAttribute('data-le')) { e.target.blur(); render(); } });          // (the value as kept: within its deck, its pad within limits)
  bar.addEventListener('keydown', function (e) { if (e.key === 'Enter' && e.target.getAttribute && e.target.getAttribute('data-le')) { e.target.blur(); render(); } });
  bar.addEventListener('click', function (e) {
    var b = e.target.closest('button'); if (!b || b.disabled) return;
    if (b.hasAttribute('data-le-foot')) { L.select(+b.getAttribute('data-le-foot')); return; }
    var a = b.getAttribute('data-le-act');
    if (a === 'reset') L.reset();
    else if (a === 'exit') L.exit();
    else if (a === 'run') {
      if (!window.BoardCompute || !BoardCompute.runDialog) { bar.title = 'Compute is still opening on this page: try again in a moment'; return; }
      BoardCompute.runDialog(b, { named: true, onStart: function (j) { L.exit(); if (L.ran && j && j.run) L.ran(j.run, j.name); } });          // (its results show by themselves once it ends)
    }
  });
  // (the bar belongs to Analysis: another workspace hides it; review8.js ends the editing there)
  new MutationObserver(function () { render(); }).observe(document.body, { attributes: true, attributeFilter: ['class'] });

  // ---------------- when a run ends: its own line says it (compute.py: 'ends about 14:32'); shown beside its progress in Analysis (work8.js draws that line) ----------------
  var going = '';
  function ends() {
    var host = document.getElementById('stress-live'), T = window.BoardWork && BoardWork.tasks ? BoardWork.tasks() || [] : [];
    if (!host) return;
    // (12 Dec) a run that leaves this list has ended: the scenario's runs are read again, so a named run is there to be shown under RESULTS
    var now = [].map.call(host.querySelectorAll('.slive[data-task]'), function (b) { return b.getAttribute('data-task'); }).sort().join(' ');
    if (now !== going) { var gone = going.split(' ').some(function (id) { return id && (' ' + now + ' ').indexOf(' ' + id + ' ') < 0; }); going = now; if (gone && L.refresh) setTimeout(L.refresh, 400); }
    [].forEach.call(host.querySelectorAll('.slive[data-task]'), function (b) {
      var t = T.find(function (x) { return x.id === b.getAttribute('data-task'); }), m = t && /ends about (\d\d:\d\d)/.exec(t.now || ''), s = b.querySelector('small');
      if (!s) return; var want = m ? ' · ends about ' + m[1] : '', cur = s.querySelector('.slive-ends');
      if (!want) { if (cur) cur.remove(); return; }
      if (!cur) { cur = document.createElement('span'); cur.className = 'slive-ends'; s.append(cur); }
      if (cur.textContent !== want) cur.textContent = want;
    });
  }
  new MutationObserver(ends).observe(ws, { childList: true, subtree: true });

  function start() { render(); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();
