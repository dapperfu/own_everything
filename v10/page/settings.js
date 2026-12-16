/* settings.js (11 Dec evening) — THE Settings pop-up of the builder: every setting has a tab here (the delivery location too: clicking it opens its
   tab). One pop-up by the dialog standard (dialogs.js): its title row (the page's light/dark switch, the X), ONE row of tabs
   (Gabarito capitals; sideways on a phone), then one tab's rows at a time, one short row per setting. The tab last used is remembered on this device.
   Every place that edits a setting opens Settings at its tab: one place per setting, no other dialog for it.
     BoardSettings.open(tab, {focus, origin, onClose})  Settings at that tab (else the last used, else the first); focus: what to focus there (a printer's
         id, 'add', 'cura'; 'country'); origin: what opened it (the focus goes back there, or to the control drawn in its place); onClose: after it closes
     BoardSettings.tab(id, {label, order, when, html, mount, focus})  a page's tab: html() its rows, drawn again by redraw(); or mount(panel, {focus,
         dialog}) once per opening, the first time it shows; focus(panel, what) when it is opened again at a part of it; when(): shown only while true
     BoardSettings.redraw()   the html tabs drawn again (their data came); then 'board-settings' {detail: the dialog} (approvals.js, questions.js and
         compute.js fill their rows). 'board-settings-open' {detail: {open, dialog}} when it opens and when it closes.
     BoardSettings.theme = {get, set}   the page's light/dark switch, in the title row (one place, whatever the tab)
     '#settings=<tab>' in the address opens it too (on load and when the address changes); it leaves the address when Settings closes.
   WORKSHOP is this file's own tab (a tab per manufacturing method: its providers and your machines, 3D printing's slicer; workshop.js): every page with Settings has it. */
(function () {
  'use strict';
  if (window.BoardSettings || !window.BoardDialogs) return;
  var TABS = {}, D = null, CUR = '', MOUNTED = {}, AFTER = [], ORIGIN = null, KEY = 'folding-board-settings-tab';
  var I = { x: 'close', light: 'light', dark: 'dark' };          // (the kit's icons, ui-kit.js)
  function esc(s) { return String(s == null ? '' : s).replace(/[&<>"']/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]; }); }
  function svg(name) { return UIKit.icon(name); }
  function shown() {
    return Object.keys(TABS).map(function (k) { return TABS[k]; }).filter(function (t) { try { return !t.when || t.when(); } catch (e) { return false; } })
      .sort(function (a, b) { return a.order - b.order; });
  }
  function last() { try { return localStorage.getItem(KEY) || ''; } catch (e) { return ''; } }
  function remember(id) { try { localStorage.setItem(KEY, id); } catch (e) { /* this visit only */ } }
  function tab(id, def) { def.id = id; def.order = def.order == null ? 50 : def.order; TABS[id] = def; return api; }
  function themeHTML() {
    if (!api.theme) return '';
    var dark = api.theme.get() === 'dark';
    return '<span class="seg ic set-theme" role="group" aria-label="Light or dark">' + ['light', 'dark'].map(function (t) {
      return '<button type="button" data-th="' + t + '" title="' + (t === 'dark' ? 'Dark' : 'Light') + '" aria-label="' + (t === 'dark' ? 'Dark' : 'Light') + '" aria-pressed="' + ((t === 'dark') === dark) + '">' + svg(I[t]) + '</button>';
    }).join('') + '</span>';
  }
  function themeMark() {
    if (!D || !api.theme) return; var t = api.theme.get();
    [].forEach.call(D.querySelectorAll('.set-head [data-th]'), function (b) { b.setAttribute('aria-pressed', String(b.getAttribute('data-th') === t)); });
  }
  function open(id, o) {
    o = o || {};
    var tabs = shown(), has = function (k) { return !!k && tabs.some(function (t) { return t.id === k; }); };
    if (!tabs.length) return null;
    if (D && D.open) { if (o.onClose) AFTER.push(o.onClose); if (has(id)) select(id, o.focus); return D; }
    var first = has(id) ? id : has(last()) ? last() : tabs[0].id;
    MOUNTED = {}; AFTER = o.onClose ? [o.onClose] : []; ORIGIN = o.origin || document.activeElement;
    var d = D = document.createElement('dialog'); d.className = 'setp'; d.setAttribute('aria-labelledby', 'set-title');
    d.innerHTML = '<header class="set-head"><h2 id="set-title">Settings</h2><span class="set-tools">' + themeHTML() +
      '<button class="ib x" type="button" data-st="close" data-dialog-close aria-label="Close" title="Close · Esc">' + svg(I.x) + '</button></span></header>' +
      '<div class="set-tabs" role="tablist" aria-label="Settings">' + tabs.map(function (t) {
        return '<button type="button" role="tab" id="set-tab-' + t.id + '" data-tab="' + t.id + '" aria-controls="set-panel-' + t.id + '" aria-selected="false" tabindex="-1">' + esc(t.label) + '</button>';
      }).join('') + '</div><div class="set-body">' + tabs.map(function (t) {
        return '<section class="set-panel" role="tabpanel" id="set-panel-' + t.id + '" data-panel="' + t.id + '" aria-labelledby="set-tab-' + t.id + '" hidden></section>';
      }).join('') + '</div>';
    d.addEventListener('click', onClick); d.addEventListener('keydown', onKey);
    d.addEventListener('close', function () {
      if (D === d) D = null; MOUNTED = {}; d.remove(); unhash();
      document.dispatchEvent(new CustomEvent('board-settings-open', { detail: { open: false, dialog: d } }));
    });
    BoardDialogs.open(d, { origin: ORIGIN, full: true, onClose: function () {          // (typed and not saved, in Delivery or Workshop: it asks first)
      var g = ORIGIN, fs = AFTER; ORIGIN = null; AFTER = [];
      if (g && g.isConnected === false) refind(g);
      fs.forEach(function (f) { try { f(); } catch (e) { setTimeout(function () { throw e; }); } });
    } });
    document.dispatchEvent(new CustomEvent('board-settings-open', { detail: { open: true, dialog: d } }));
    draw(); select(first, o.focus, true);
    return d;
  }
  function select(id, what, opening) {
    var d = D, t = TABS[id], p = d && d.querySelector('#set-panel-' + id), b = d && d.querySelector('#set-tab-' + id); if (!t || !p || !b) return;
    CUR = id; remember(id);
    [].forEach.call(d.querySelectorAll('.set-tabs [role=tab]'), function (x) { var on = x === b; x.setAttribute('aria-selected', String(on)); x.tabIndex = on ? 0 : -1; });
    [].forEach.call(d.querySelectorAll('.set-panel'), function (x) { x.hidden = x !== p; });
    var row = b.parentNode;                                           // (a phone: the row scrolls sideways to show the chosen tab)
    if (b.offsetLeft < row.scrollLeft || b.offsetLeft + b.offsetWidth > row.scrollLeft + row.clientWidth) row.scrollLeft = Math.max(0, b.offsetLeft - 24);
    d.querySelector('.set-body').scrollTop = 0;
    if (t.mount && !MOUNTED[id]) { MOUNTED[id] = true; try { t.mount(p, { focus: what || '', dialog: d }); } catch (e) { p.textContent = String(e && e.message || e); } }
    else if (what && t.focus) t.focus(p, what);
    if (opening && !what) b.focus({ preventScroll: true });
  }
  function onClick(e) {
    var b = e.target.closest && e.target.closest('.set-tabs [role=tab]'); if (b) { select(b.getAttribute('data-tab')); return; }
    var th = e.target.closest && e.target.closest('.set-head [data-th]'); if (th && api.theme) { api.theme.set(th.getAttribute('data-th')); themeMark(); }
  }
  function onKey(e) {                                                 // the tabs: Left / Right, Home / End (the chosen tab shows at once)
    var b = e.target.closest && e.target.closest('.set-tabs [role=tab]'); if (!b || !D) return;
    var all = [].slice.call(D.querySelectorAll('.set-tabs [role=tab]')), i = all.indexOf(b), n = all.length;
    var j = e.key === 'ArrowRight' ? (i + 1) % n : e.key === 'ArrowLeft' ? (i - 1 + n) % n : e.key === 'Home' ? 0 : e.key === 'End' ? n - 1 : -1;
    if (j < 0) return; e.preventDefault(); e.stopPropagation(); select(all[j].getAttribute('data-tab')); all[j].focus();          // (the page's own arrow keys never see it)
  }
  function keyOf(a) {
    if (a.id) return '#' + CSS.escape(a.id);
    return ['data-st', 'data-th', 'data-unit', 'data-cp', 'data-id'].map(function (k) { var v = a.getAttribute(k); return v ? '[' + k + '="' + CSS.escape(v) + '"]' : ''; }).join('');
  }
  function draw() {
    var d = D; if (!d) return;
    var a = document.activeElement, sel = a && d.contains(a) && a.closest('.set-panel') ? keyOf(a) : '', body = d.querySelector('.set-body'), top = body.scrollTop;
    shown().forEach(function (t) {
      var p = t.html && d.querySelector('#set-panel-' + t.id); if (!p) return;
      var h; try { h = t.html(); } catch (e) { h = '<div class="sg"><label>' + esc(t.label) + '</label><span class="r">' + esc(e && e.message || e) + '</span></div>'; }
      if (p.getAttribute('data-h') !== h) { p.innerHTML = h; p.setAttribute('data-h', h); }
    });
    themeMark();
    document.dispatchEvent(new CustomEvent('board-settings', { detail: d }));
    body.scrollTop = top;
    if (sel && !d.contains(document.activeElement)) { var f = d.querySelector(sel); if (f) f.focus({ preventScroll: true }); }
  }
  function refind(g) {                                                // the opener was drawn again while Settings was open: the control in its place
    var k = g.getAttribute && (g.getAttribute('aria-label') || (g.textContent || '').trim()); if (!k) return;
    var n = [].find.call(document.querySelectorAll('button,a[href]'), function (x) { return (x.getAttribute('aria-label') || x.textContent.trim()) === k && x.getClientRects().length; });
    if (n) n.focus({ preventScroll: true });
  }
  function fromHash() { var q = new URLSearchParams((location.hash || '').slice(1)); if (q.has('settings')) open(q.get('settings'), {}); }
  function unhash() {
    var q = new URLSearchParams((location.hash || '').slice(1)); if (!q.has('settings')) return;
    q.delete('settings'); var h = q.toString();
    history.replaceState(history.state, '', location.pathname + location.search + (h ? '#' + h : ''));
  }
  var api = window.BoardSettings = { open: open, tab: tab, redraw: draw, select: function (id) { if (D) select(id); }, close: function () { if (D && D.open) D.close(); },
    dialog: function () { return D && D.open ? D : null; }, current: function () { return D ? CUR : ''; }, theme: null };
  // WORKSHOP: the workshop's printers, other tools and slicer (workshop.js), on every page served by the dashboard
  tab('workshop', { label: 'Workshop', order: 40, when: function () { return /^https?:$/.test(location.protocol); },
    mount: function (p, o) {
      p.innerHTML = '<div class="sg"><label>Workshop</label><span class="muted">reading…</span></div>';
      import('/project-assets/workshop.js').then(function (m) { if (p.isConnected) return m.mountWorkshopSettings(p, o); })
        .catch(function (e) { var s = p.querySelector('.sg>span'); if (s) { s.className = 'r'; s.textContent = String(e && e.message || e); } });
    },
    focus: function (p, what) {
      if (p.__focus && p.__focus(what)) return;          // (13 Dec: the workshop shows that method's tab first: workshop.js)
      var t = p.querySelector('[data-focus="' + CSS.escape(what) + '"]'); if (!t) return;
      if (t.tagName === 'DETAILS') t.open = true;
      t.scrollIntoView({ block: 'start' }); var f = t.querySelector('input:not([type=checkbox]),select'); if (f) f.focus({ preventScroll: true });
    } });
  // LOGINS (12 Dec): the supplier logins the agent may use for quotes, kept in this computer's system keychain (logins.js; the server: logins.py)
  tab('logins', { label: 'Logins', order: 35, when: function () { return /^https?:$/.test(location.protocol); },
    mount: function (p, o) {
      p.innerHTML = '<div class="sg"><label>Logins</label><span class="muted">reading…</span></div>';
      import('/project-assets/logins.js').then(function (m) { if (p.isConnected) return m.mountLogins(p, o); })
        .catch(function (e) { var s = p.querySelector('.sg>span'); if (s) { s.className = 'r'; s.textContent = String(e && e.message || e); } });
    },
    focus: function (p, what) {
      var t = p.querySelector('[data-focus="' + CSS.escape(what) + '"]'); if (!t) return;
      t.scrollIntoView({ block: 'nearest' }); var f = t.querySelector('select,input,button'); if (f) f.focus({ preventScroll: true });
    } });
  window.addEventListener('hashchange', fromHash);
  if (document.readyState === 'complete') setTimeout(fromHash); else window.addEventListener('load', fromHash, { once: true });
})();
