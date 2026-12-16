/* dialogs.js (11 Dec) — THE dialog standard of the builder, one helper for every pop-up on every page (the review shell inlines it; /workshop and
   /projects load it from /project-assets/; a module that opens dialogs can import it): a pop-up opens modal over the page, which is dimmed a little (one
   backdrop, tuned for light and dark: dialogs.css); it closes by its X, by Esc and by a click outside it; when it holds input the person typed and has
   not saved, it asks before closing; and the focus goes back to what opened it. Context menus and tooltips are not pop-ups: they never come here.
     BoardDialogs.open(dialog, {origin, x, dirty, onClose, full})  shows a <dialog> the caller built, by the standard; returns it
         origin: what opened it (default: the focused element), focus goes back there; x: its own close button (else one is added);
         dirty: false (everything in it applies at once) or a function that says it holds unsaved input (default: a field the person edited);
         full: on a phone it fills the screen
     BoardDialogs.sheet(title, {origin, cls, full, tag}) -> {dialog, head, title, body, x}   a new dialog: a title row with its X, then its body;
         removed from the page when it closes
     BoardDialogs.confirm(text, {ok, cancel, detail, origin}) -> Promise<boolean>              the standard question (the safe answer has the focus)
     BoardDialogs.request(dialog)   a close the person asked for (X, Esc, a click outside): asks first when it holds unsaved input. dialog.close() never asks
     BoardDialogs.top()             the topmost open dialog of the standard
   Esc first fires the dialog's 'cancel' event (cancelable): a dialog's content that has its own layer open (a picture inside the brief) keeps the
   dialog by calling preventDefault there, as it would with the browser's own Esc. */
(function () {
  'use strict';
  if (window.BoardDialogs) return;
  var STACK = [], N = 0;
  function css() {                                                    // (a page that did not inline dialogs.css loads it once)
    try { if (getComputedStyle(document.documentElement).getPropertyValue('--bd-std').trim()) return; } catch (e) { return; }
    if (document.querySelector('link[href$="/dialogs.css"]') || !/^https?:$/.test(location.protocol)) return;
    var l = document.createElement('link'); l.rel = 'stylesheet'; l.href = '/project-assets/dialogs.css'; document.head.append(l);
  }
  function el(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text != null) n.textContent = text; return n; }
  function xButton() { var b = el('button', 'ib bd-x'); b.type = 'button'; b.title = 'Close · Esc'; b.setAttribute('aria-label', 'Close'); b.setAttribute('data-dialog-close', ''); b.innerHTML = UIKit.icon('close'); return b; }          // (the kit's icon: ui-kit.js)
  // (15 Dec) the element that opened a pop-up, found again when the page drew it anew meanwhile (a list re-rendered while the pop-up was open:
  // the old button gone, an equal one in its place): the same tag, classes and name, in the nearest part of the page with an id
  function sameAs(el) {
    var root = el.parentElement && el.parentElement.closest('[id]'), rootId = root ? root.id : '', tag = el.tagName.toLowerCase();
    var cls = typeof el.className === 'string' ? el.className.trim() : '', nameOf = function (n) { return n.getAttribute('aria-label') || n.getAttribute('title') || n.textContent.trim(); }, name = nameOf(el);
    return function () {
      var scope = (rootId && document.getElementById(rootId)) || document;
      var all = scope.querySelectorAll(tag + (cls ? '.' + cls.split(/\s+/).map(function (c) { return CSS.escape(c); }).join('.') : ''));
      for (var i = 0; i < all.length; i++) if (nameOf(all[i]) === name) return all[i];
      return null;
    };
  }
  function top() { for (var i = STACK.length - 1; i >= 0; i--) if (STACK[i].open && STACK[i].isConnected) return STACK[i]; return null; }
  function outside(d, e) { var r = d.getBoundingClientRect(); return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom; }
  // ---- unsaved input: a field the person edited (a trusted input event) whose value is no longer what it was before; a select, checkbox or radio
  //      outside a form applies at once (a view switch), and so does anything inside [data-dialog-instant] ----
  function counts(f) {
    if (!f.matches || !f.matches('input,textarea,select') || f.disabled || f.closest('[data-dialog-instant]')) return false;
    if (f.matches('input[type=hidden],input[type=button],input[type=submit],input[type=reset],input[type=file],input[type=range],input[type=color]')) return false;
    return !f.matches('select,input[type=checkbox],input[type=radio]') || !!f.closest('form');
  }
  function val(f) { return f.type === 'checkbox' || f.type === 'radio' ? String(f.checked) : f.multiple ? [].map.call(f.selectedOptions, function (o) { return o.value; }).join('\n') : String(f.value); }
  function dirty(d) {
    var o = d.__bd; if (!o) return false;
    if (o.dirty === false) return false;
    if (typeof o.dirty === 'function') { try { return !!o.dirty(); } catch (e) { return false; } }
    var hit = false; o.touched.forEach(function (f) { if (!hit && f.isConnected && d.contains(f) && counts(f) && val(f) !== o.before.get(f)) hit = true; });
    return hit;
  }
  function request(d) {
    if (!d || !d.open || !d.__bd) { if (d && d.open) d.close(); return; }
    if (!dirty(d)) { d.close(); return; }
    if (d.__bd.asking) return; d.__bd.asking = true;
    confirm('Close without saving?', { detail: 'What you typed here is not saved.', ok: 'Discard', cancel: 'Keep editing' }).then(function (yes) {
      d.__bd.asking = false; if (yes && d.open) d.close();
    });
  }
  function escape(d) {                                                // Esc: the dialog's content may keep it ('cancel' prevented); else a close request
    var ev = new Event('cancel', { cancelable: true }); ev.__bd = true; d.dispatchEvent(ev);
    if (!ev.defaultPrevented) request(d);
  }
  function open(d, o) {
    css(); o = o || {};
    if (d.__bd && d.open) return d;
    var origin = o.origin || document.activeElement;
    if (origin === document.body || origin === document.documentElement || (origin && d.contains(origin))) origin = null;
    var nested = !!top();
    var st = d.__bd = { origin: origin, again: origin ? sameAs(origin) : null, dirty: o.dirty, onClose: o.onClose, touched: new Set(), before: new WeakMap(), asking: false, seq: ++N };
    d.classList.add('bd-dialog'); d.classList.toggle('bd-nested', nested); d.classList.toggle('bd-full', !!o.full);
    var x = o.x || d.querySelector('[data-dialog-close]');
    if (!x) { x = xButton(); d.append(x); d.classList.add('bd-xadded'); }          // (after the content: the first field keeps the first focus)
    x.setAttribute('data-dialog-close', '');
    if (!d.__bdWired) {
      d.__bdWired = true;
      d.addEventListener('click', function (e) {                       // (capture: an X's own close never skips the question)
        var c = e.target.closest && e.target.closest('[data-dialog-close]');
        if (c && d.contains(c) && c.closest('dialog') === d) { e.preventDefault(); e.stopImmediatePropagation(); request(d); }
      }, true);
      var down = false;
      d.addEventListener('pointerdown', function (e) { down = e.target === d && outside(d, e); });
      d.addEventListener('click', function (e) { var was = down; down = false; if (was && e.target === d && outside(d, e)) request(d); });
      d.addEventListener('focusin', function (e) { var s = d.__bd, f = e.target; if (s && f && f.matches && f.matches('input,textarea,select') && !s.before.has(f)) s.before.set(f, val(f)); });
      d.addEventListener('input', function (e) { var s = d.__bd, f = e.target; if (!s || !e.isTrusted || !f || !f.matches) return; if (!s.before.has(f)) s.before.set(f, f.defaultValue != null && f.type !== 'checkbox' ? f.defaultValue : val(f)); s.touched.add(f); }, true);
      d.addEventListener('cancel', function (e) {                      // (the browser's own close request: the same rules; ours is escape()'s)
        if (e.__bd || e.defaultPrevented || !dirty(d)) return;
        e.preventDefault(); request(d);
      });
      d.addEventListener('close', function () {
        var s = d.__bd; d.__bd = null; var i = STACK.indexOf(d); if (i >= 0) STACK.splice(i, 1);
        if (!s) return;
        var g = s.origin;
        if (g && !g.isConnected && s.again) g = s.again();          // (15 Dec: drawn anew while the pop-up was open: its equal)
        if (g && g.isConnected && !g.closest('[inert]') && typeof g.focus === 'function') { try { g.focus({ preventScroll: true }); } catch (e) { /* not focusable */ } }
        if (typeof s.onClose === 'function') { try { s.onClose(); } catch (e) { setTimeout(function () { throw e; }); } }
      });
      [].forEach.call(d.querySelectorAll('iframe'), function (f) {    // (a same-origin page inside: Esc there closes too)
        f.addEventListener('load', function () { try { f.contentWindow.addEventListener('keydown', function (e) { if (e.key === 'Escape' && top() === d) { e.preventDefault(); escape(d); } }); } catch (er) { /* another origin */ } });
      });
    }
    if (!d.isConnected) document.body.append(d);
    STACK.push(d);
    if (!d.open) d.showModal();
    return d;
  }
  function sheet(title, o) {
    o = o || {};
    var d = el('dialog', 'bd-sheet' + (o.cls ? ' ' + o.cls : '')), head = el('header', 'bd-head'), h = el(o.tag || 'h3', 'bd-title', title), x = xButton(), body = el('div', 'bd-body');
    h.id = 'bd-title-' + (++N); d.setAttribute('aria-labelledby', h.id);
    head.append(h, x); d.append(head, body);
    d.addEventListener('close', function () { if (!o.keep) d.remove(); });
    open(d, { origin: o.origin, x: x, dirty: o.dirty, full: o.full, onClose: o.onClose });
    return { dialog: d, head: head, title: h, body: body, x: x };
  }
  function confirm(text, o) {
    o = o || {};
    return new Promise(function (done) {
      var s = sheet(text, { cls: 'bd-confirm', origin: o.origin, dirty: false }), yes = false;
      if (o.detail) s.body.append(el('p', 'bd-detail', o.detail));
      var acts = el('div', 'bd-acts'), no = el('button', 'btn', o.cancel || 'Cancel'), ok = el('button', 'btn primary', o.ok || 'OK');
      no.type = ok.type = 'button'; ok.setAttribute('data-bd-ok', ''); no.setAttribute('data-bd-no', '');
      no.onclick = function () { s.dialog.close(); }; ok.onclick = function () { yes = true; s.dialog.close(); };
      acts.append(no, ok); s.body.append(acts);
      s.dialog.addEventListener('close', function () { done(yes); });
      no.focus();
    });
  }
  // Esc: the topmost dialog of the standard, by its rules (a page's own Esc handlers never see it while a pop-up is open). A dialog outside the
  // standard on top of it keeps the browser's own Esc; a field with its own open list keeps its Esc.
  window.addEventListener('keydown', function (e) {
    if (e.key !== 'Escape' || e.isComposing) return;
    var d = top(); if (!d) return;
    var modal = [].filter.call(document.querySelectorAll('dialog[open]'), function (x) { try { return x.matches(':modal'); } catch (er) { return true; } });
    if (modal.some(function (x) { return !x.__bd; })) return;
    var a = document.activeElement; if (a && d.contains(a) && a.closest('[aria-expanded="true"]')) return;
    e.preventDefault(); e.stopImmediatePropagation(); escape(d);
  }, true);
  window.BoardDialogs = { open: open, sheet: sheet, confirm: confirm, request: request, top: top, dirty: dirty };
})();
