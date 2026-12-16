// (11 Dec) Each component's real-life progress in the page, one record per component per project (component_progress.py keeps them in the local
// data and documents the endpoint): a chip on each Manufacturing row and the BOM's Status column (13 Dec: the page filters the rows by status, its
// sliders' menu; 'pg-change' tells it a chip was drawn or changed), changed in place from a small menu on the chip; an ordered part is received in one click; recording an order asks its supplier, order
// date and expected date in the platform's dialog (workshop.js sheet: modal, the page dimmed, closed by its X, Esc or a click outside, the focus
// back where it was). The page, the agents (log.py progress) and the project chat (component_status) write through the same endpoint.
import { sheet, workshopCss } from './workshop.js';

export const STATUSES = ['needed', 'quoted', 'ordered', 'making', 'made', 'stock', 'fitted'];
const GROUP = { needed: 'Needed', quoted: 'Quoted', ordered: 'Ordered', making: 'Printing or making', made: 'Made or received', stock: 'In stock', fitted: 'Fitted' };
const DAY = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short' });
const TIME = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' });
const day = iso => { try { return DAY.format(new Date(iso + 'T12:00:00')); } catch { return iso; } };
const today = () => { const d = new Date(); return new Date(d.getTime() - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); };
const el = (t, x, c) => { const n = document.createElement(t); if (x != null) n.textContent = x; if (c) n.className = c; return n; };
const rank = s => STATUSES.indexOf(s);
const stores = new Map();

// One store per project: its records, read once and every 30 s while a chip of it is on the page (a printer, an agent or another device may move one).
export function progressStore(project, token) {
  let s = stores.get(project);
  if (!s) {
    s = { project, url: '/p/' + encodeURIComponent(project) + '/manufacturing/progress', records: {}, token: null, loading: null };
    stores.set(project, s);
    setInterval(() => {
      if (!document.hidden && document.querySelector('[data-pg-project="' + CSS.escape(project) + '"]')) load(s).catch(() => {});
    }, 30000);
  }
  if (token && !s.token) s.token = token;
  if (!s.loading) s.loading = load(s).catch(() => { s.loading = null; });
  return s;
}
async function load(s) {
  const r = await fetch(s.url, { cache: 'no-store' }), d = await r.json().catch(() => ({}));
  if (!r.ok) throw Error(d.error || 'Could not read the components\' progress.');
  s.records = d.records || {};
  paintAll(s);
}
async function save(s, ids, status, extra = {}) {
  const token = typeof s.token === 'function' ? await s.token() : s.token;
  const body = { components: ids, status, ...extra }, one = ids.length === 1 ? s.records[ids[0]] : null;
  if (one) body.version = one.version;                                 // (a single record: refused when another device changed it meanwhile)
  const r = await fetch(s.url, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Project-Token': token || '' }, body: JSON.stringify(body) });
  const d = await r.json().catch(() => ({}));
  if (!r.ok) {
    if (r.status === 409) await load(s).catch(() => {});
    throw Error(d.error || 'Could not save the status.');
  }
  Object.assign(s.records, d.records || {});
  paintAll(s);
}

// A status written from elsewhere on the page (an order recorded in a supplier's dialog): saved, and every chip of these components follows.
export async function record(s, ids, status, extra = {}) { await save(s, ids, status, extra); }

// The status of a row: the least advanced of its components (a BOM row stands for all its instances), and whether they differ. fallback: a
// component without a record (12 Dec: an owned item is In stock, never Needed, until set otherwise)
export function statusOf(s, ids, fallback = 'needed') {
  let least = null, record = null;
  const seen = new Set();
  for (const id of ids) {
    const r = s.records[id], st = r?.status || fallback;
    seen.add(st);
    if (least === null || rank(st) < rank(least)) { least = st; record = r || null; }
  }
  return { status: least || fallback, record, mixed: seen.size > 1, ahead: ids.filter(id => (s.records[id]?.status || fallback) !== least).length };
}
const fallbackOf = box => STATUSES.includes(box.dataset.pgDefault) ? box.dataset.pgDefault : 'needed';
function label(st, rec, kind) {
  if (st === 'making') return kind === 'printed' ? 'Printing' : 'Making';
  if (st === 'made') return rec?.orderDate || kind === 'bought' ? 'Received' : kind === 'printed' ? 'Printed' : 'Made';
  if (st === 'ordered') return rec?.expected ? 'Due ' + day(rec.expected) : 'Ordered';
  return GROUP[st];
}
function explain(st, rec, kind, mixed, ahead, count) {
  const parts = [st === 'ordered' ? 'Ordered' + (rec?.supplier ? ' from ' + rec.supplier : '') + (rec?.orderDate ? ' on ' + day(rec.orderDate) : '') +
    (rec?.expected ? ', expected ' + day(rec.expected) : '') : label(st, rec, kind) + (st === 'quoted' && rec?.supplier ? ' by ' + rec.supplier : '')];
  if (mixed) parts.push(ahead + ' of ' + count + ' further on');
  if (rec?.by && rec?.updated) parts.push('set by ' + rec.by + ' ' + TIME.format(new Date(rec.updated * 1000)));
  return parts.join(' · ');
}
const nameOf = box => {
  const row = box.closest('li,tr,.br');
  const own = n => n ? [...n.childNodes].filter(c => c.nodeType === 3).map(c => c.textContent).join('').trim() : '';
  return row?.querySelector('.mfg-name')?.textContent || own(row?.querySelector(':scope > th, :scope > span')) || row?.querySelector('button')?.textContent || 'This component';
};

// A chip: the status of these components on their row (a Manufacturing row, a BOM cell); a click opens the status menu; Received in one click.
export function chip(s, parent, ids, kind = 'made', before = null, fallback = 'needed') {
  const box = el('span', null, 'pg-status'), b = el('button', null, 'pg-chip');
  box.dataset.pgProject = s.project; box.dataset.pgIds = JSON.stringify(ids); box.dataset.pgKind = kind;
  if (fallback !== 'needed') box.dataset.pgDefault = fallback;
  b.type = 'button'; b.setAttribute('aria-haspopup', 'menu'); b.setAttribute('aria-expanded', 'false');
  b.onclick = e => { e.stopPropagation(); openMenu(s, b, box); };
  b.onkeydown = e => { if (e.key === 'ArrowDown') { e.preventDefault(); openMenu(s, b, box); } };
  box.append(b);
  parent.insertBefore(box, before && before.parentNode === parent ? before : null);
  paint(s, box);
  changed();
  return box;
}
// (13 Dec) the page hears that a chip was drawn or changed (its status filter and the overview's count of what is still needed), once a frame
let pending = false;
function changed() {
  if (pending) return;
  pending = true;
  requestAnimationFrame(() => { pending = false; document.dispatchEvent(new CustomEvent('pg-change')); });
}
function paint(s, box) {
  const ids = JSON.parse(box.dataset.pgIds), kind = box.dataset.pgKind, { status, record, mixed, ahead } = statusOf(s, ids, fallbackOf(box)), b = box.querySelector('.pg-chip');
  const why = explain(status, record, kind, mixed, ahead, ids.length);
  box.dataset.status = status; b.dataset.status = status;
  b.textContent = label(status, record, kind) + (mixed ? ' +' : '');
  b.title = why + ' · change it'; b.setAttribute('aria-label', 'Status: ' + why + '. Change it');
  let got = box.querySelector('.pg-received');
  if (status === 'ordered' && !got) {
    got = el('button', null, 'pg-received');
    got.type = 'button'; got.title = 'Received: it is here'; got.setAttribute('aria-label', 'Received');
    got.innerHTML = globalThis.UIKit.icon('check'); got.append(el('span', 'Received'));          // (the kit's icon: ui-kit.js)
    got.onclick = async e => { e.stopPropagation(); got.disabled = true; await setStatus(s, ids, 'made', b); if (b.isConnected) b.focus({ preventScroll: true }); };
    box.append(got);
  } else if (status !== 'ordered' && got) got.remove();
}
function paintAll(s) {
  const mine = '[data-pg-project="' + CSS.escape(s.project) + '"]';
  for (const box of document.querySelectorAll('.pg-status' + mine)) paint(s, box);
  changed();
}
async function setStatus(s, ids, status, origin, extra) {
  try { await save(s, ids, status, extra); }
  catch (e) {
    const box = origin?.closest('.pg-status');
    if (!box) return;
    box.querySelector('.pg-error')?.remove();
    const note = el('span', e.message, 'pg-error'); note.setAttribute('role', 'alert'); box.append(note);
    setTimeout(() => note.remove(), 6000);
  }
}

// The status menu: one item per status, the current one checked; Ordered… asks the order's details; the last steps of its history under them.
let menu = null;
function closeMenu(focus = true) {
  if (!menu) return;
  const { node, chip: b, off } = menu;
  menu = null; off.abort(); node.remove(); b.setAttribute('aria-expanded', 'false');
  if (focus && b.isConnected) b.focus({ preventScroll: true });
}
function openMenu(s, b, box) {
  if (menu?.chip === b) { closeMenu(); return; }
  closeMenu(false);
  const ids = JSON.parse(box.dataset.pgIds), kind = box.dataset.pgKind, now = statusOf(s, ids, fallbackOf(box));
  const node = el('div', null, 'pg-menu');
  node.setAttribute('role', 'menu'); node.setAttribute('aria-label', 'Status of ' + nameOf(box));
  for (const st of STATUSES) {
    const item = el('button', null, 'pg-item');
    item.type = 'button'; item.dataset.status = st; item.setAttribute('role', 'menuitemradio'); item.tabIndex = -1;
    item.setAttribute('aria-checked', String(st === now.status && !now.mixed));
    item.append(el('span', null, 'pg-dot'), el('span', st === 'ordered' ? 'Ordered…' : label(st, st === 'made' ? now.record : null, kind)));
    item.onclick = () => { closeMenu(); if (st === 'ordered') orderDialog(s, ids, b, box); else setStatus(s, ids, st, b); };
    node.append(item);
  }
  const steps = (now.record?.history || []).slice(-3).reverse();
  if (steps.length) {
    const h = el('div', null, 'pg-history');
    for (const step of steps) h.append(el('small', [GROUP[step.status], step.by, TIME.format(new Date(step.at * 1000))].join(' · ')));
    node.append(h);
  }
  document.body.append(node);
  const place = () => {                                                // beside its chip; a scroll that takes the chip off the screen closes it
    const a = b.getBoundingClientRect(), m = node.getBoundingClientRect(), pad = 8;
    if (!b.isConnected || a.bottom < 0 || a.top > innerHeight) { closeMenu(false); return; }
    let top = a.bottom + 4;
    if (top + m.height > innerHeight - pad) top = Math.max(pad, a.top - 4 - m.height);
    node.style.left = Math.max(pad, Math.min(a.left, innerWidth - pad - m.width)) + 'px'; node.style.top = top + 'px';
  };
  place();
  const off = new AbortController(), items = [...node.querySelectorAll('.pg-item')];
  document.addEventListener('pointerdown', e => { if (!node.contains(e.target) && !b.contains(e.target)) closeMenu(false); }, { capture: true, signal: off.signal });
  node.addEventListener('keydown', e => {
    const i = items.indexOf(document.activeElement);
    const next = { ArrowDown: (i + 1) % items.length, ArrowUp: (i + items.length - 1) % items.length, Home: 0, End: items.length - 1 }[e.key];
    if (next != null) { e.preventDefault(); items[next].focus(); }
    else if (e.key === 'Escape' || e.key === 'Tab') { e.preventDefault(); e.stopPropagation(); closeMenu(); }
  }, { signal: off.signal });
  for (const [target, type] of [[window, 'resize'], [document, 'scroll']]) target.addEventListener(type, e => { if (!node.contains(e.target)) place(); }, { capture: true, signal: off.signal });
  menu = { node, chip: b, off };
  b.setAttribute('aria-expanded', 'true');
  (node.querySelector('[aria-checked=true]') || items[0]).focus({ preventScroll: true });
}

// Recording an order: who it was ordered from, when, when it should arrive (the dialog standard; the page behind stays as it is).
function orderDialog(s, ids, origin, box) {
  const now = statusOf(s, ids, fallbackOf(box)), rec = now.record || {}, { dialog, body } = sheet('Ordered · ' + nameOf(box), origin);
  const form = el('form', null, 'mfg-form'), alert = body.querySelector('.mfg-dialog-error');
  const field = (name, type, value) => { const l = el('label', null, 'shop-field'), i = el('input'); l.append(el('span', name), i); i.type = type; i.value = value || ''; form.append(l); return i; };
  const supplier = field('Supplier', 'text', rec.supplier); supplier.maxLength = 80; supplier.placeholder = 'Who it is ordered from';
  const ordered = field('Order date', 'date', rec.orderDate || today()), expected = field('Expected', 'date', rec.expected);
  ordered.required = true;
  if (ids.length > 1) form.append(el('p', 'For all ' + ids.length + ' of this row.', 'shop-mini'));
  const tools = el('div', null, 'shop-tools'), ok = el('button', 'Save the order', 'btn primary');
  ok.type = 'submit'; tools.append(ok); form.append(tools); body.append(form);
  form.onsubmit = async e => {
    e.preventDefault(); ok.disabled = true; alert.hidden = true;
    try { await save(s, ids, 'ordered', { supplier: supplier.value.trim(), orderDate: ordered.value, expected: expected.value }); dialog.close(); }
    catch (err) { alert.textContent = err.message; alert.hidden = false; ok.disabled = false; }
  };
  supplier.focus();
}

// The BOM: a Status cell on every row (bought and made; a bought line with no CAD id is 'line:<its name>'). Called after each BOM render: it adds
// what the new rows lack. (12 Dec) The BOM is Manufacturing's table (mfg-table.js): a row brings its empty Status cell and says its records
// (data-pg-ids), its kind (data-pg-kind) and its status when none is recorded (data-pg-default). (13 Dec) No counts bar of big buttons: the
// page's sliders' menu filters the rows by status.
const ownText = n => n ? [...n.childNodes].filter(c => c.nodeType === 3).map(c => c.textContent).join('').replace(/\s+/g, ' ').trim() : '';
const cellOf = row => row.querySelector(':scope > .pg-cell, :scope > .bx > .pg-cell');
function bomRows(host) { return [...host.querySelectorAll('[data-q]')].filter(r => !r.closest('.cut-list,.sheet-plans')); }
function idsOf(row) { try { const ids = JSON.parse(row.dataset.pgIds || 'null'); if (Array.isArray(ids) && ids.length) return ids.map(String); } catch {} return rowIds(row); }
function rowIds(row) {
  if (row.dataset.members) { try { const ids = JSON.parse(row.dataset.members); if (Array.isArray(ids) && ids.length) return ids.map(String); } catch {} }
  const name = ownText(row.querySelector(':scope > th, :scope > span'));
  return name ? ['line:' + name.slice(0, 150)] : [];
}
function rowKind(row) {
  const t = ((row.dataset.q || '') + ' ' + row.textContent).toLowerCase();
  if (/\b(print|printed|fdm|sla|sls|mjf|petg|pla|pa12)\b/.test(t)) return 'printed';
  if (!row.dataset.members || /\b(bought|buy|owned|purchased)\b/.test(t)) return 'bought';
  return 'made';
}
export async function decorateBom(host, { project, token }) {
  if (!host) return;
  workshopCss();                                                       // (the chips' and the menu's styles: workshop.css, once per page)
  const s = progressStore(project, token);
  host.classList.add('pg-bom'); host.dataset.pgProject = project;
  const ghost = new Set((window.BoardViewer?.parts || []).filter(p => p.role === 'reference').map(p => p.id));          // (never made or bought: no status)
  for (const row of bomRows(host)) {
    let cell = cellOf(row);
    if (cell?.querySelector('.pg-status')) continue;
    const ids = idsOf(row);
    if (!ids.length || ids.every(id => ghost.has(id))) continue;
    if (!cell) {
      cell = el(row.tagName === 'TR' ? 'td' : 'span', null, 'pg-cell');
      if (row.tagName === 'TR') {                                      // a table: its own column, headed Status
        const table = row.closest('table'), head = table?.querySelector('thead tr');
        if (head && !head.querySelector('.pg-head')) { const th = el('th', 'Status', 'pg-head'); th.scope = 'col'; head.append(th); table.classList.add('pg-table'); }
        row.append(cell);
      } else {                                                         // the board's list rows: at the right end of the row's second line, under the price
        const line = row.querySelector(':scope > span.bx') || row.appendChild(el('span', null, 'bx'));
        row.classList.add('pg-row'); line.append(cell);
      }
    }
    chip(s, cell, ids, row.dataset.pgKind || rowKind(row), null, STATUSES.includes(row.dataset.pgDefault) ? row.dataset.pgDefault : 'needed');
  }
}
