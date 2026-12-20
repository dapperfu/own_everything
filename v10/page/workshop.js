// (11 Dec) every pop-up here opens by the platform's one dialog standard (dialogs.js): a page that did not load it gets it now
if (!window.BoardDialogs) await import('/project-assets/dialogs.js');
const ask = (text, ok = 'Yes') => window.BoardDialogs.confirm(text, { ok, cancel: 'No' });
import { hasMachinePage, openMachinePage } from './machine-page.js';          // (13 Dec: a connected printer's own page; which methods have one)

export function isPrintPart(row) {
  // (14 Dec: selecting one component for print made the others disappear) a 3D printed component is always 3D printing's; a prototype print
  // of another one while it is chosen; "selected" says only what is on the beds now
  return !!row.additive || (!!row.prototype && !!row.selected);
}

// (10 Dec, layout) Manufacturing is for MADE components: a making method, or a process that is not buying the part (bought parts are in the BOM).
export function isMadePart(row) {
  return !!row.method || (!!row.process && !/^\s*(purchased|bought|buy\b|supplied|from (the )?(catalog|supplier|shop)|stock part|owner'?s|reused?\b|yours\b)/i.test(row.process));
}

// (10 Dec, layout) The delivery destination is ONE project setting (country, region, postcode, individual or business): one plain line where prices
// and suppliers depend on it (the BOM, a making method's suppliers), its pencil opening Settings at Delivery, where it is changed (11 Dec evening:
// settings.js; no dialog of its own any more).
const REGION = new Intl.DisplayNames(['en'], { type: 'region' });
const BUYING = [['individual', 'Individual'], ['business', 'Business'], ['unspecified', 'Buyer not set']];
export function destinationText(dest) {
  if (!dest?.country) return 'No delivery country set';
  return [REGION.of(dest.country), dest.subdivision, dest.postcode].filter(Boolean).join(' · ') + ' · ' + Object.fromEntries(BUYING)[dest.buyerType || 'unspecified'];
}
// (11 Dec evening) one place per setting: Settings at its tab (settings.js), over the page; a page without it opens the workshop's own page
export function openSettings(tab, o = {}) {
  if (window.BoardSettings) return window.BoardSettings.open(tab, o);
  if (tab === 'workshop') location.href = '/workshop';
  return null;
}
// state: {destination, version, countries}; note: what depends on it
export function destinationLine(parent, state, note = '') {
  const line = document.createElement('p'), label = document.createElement('span'), edit = document.createElement('button');
  line.className = 'shop-destination'; line.dataset.country = state.destination?.country || '';
  label.append(Object.assign(document.createElement('small'), { textContent: 'Delivery' }), Object.assign(document.createElement('strong'), { textContent: destinationText(state.destination) }));
  edit.type = 'button'; edit.className = 'ib'; edit.title = 'Change the delivery destination'; edit.setAttribute('aria-label', edit.title); edit.setAttribute('aria-haspopup', 'dialog');
  edit.innerHTML = UIKit.icon('edit');          // (the kit's icon, ui-kit.js)
  edit.onclick = () => openSettings('delivery', { origin: edit, focus: 'country' });
  line.append(label, edit);
  if (note) line.append(Object.assign(document.createElement('small'), { className: 'shop-destination-note', textContent: note }));
  parent.append(line);
  return line;
}
// Settings > Delivery: one short row per field (country, state or region, postcode, buying as) and SAVE; save(payload) posts it and returns the new
// state, drawn again here with 'Saved' (the fields typed and not saved make Settings ask before it closes: the dialog standard)
export function destinationForm(host, state, save, { focus = false, said = '' } = {}) {
  const dest = state.destination || {}, el = (t, x, c) => { const n = document.createElement(t); if (x != null) n.textContent = x; if (c) n.className = c; return n; };
  const form = el('form', null, 'set-dest'); form.noValidate = true;
  const row = (name, input, id) => { const r = el('div', null, 'sg'), l = el('label', name); input.id = id; l.htmlFor = id; r.append(l, input); form.append(r); return input; };
  const country = row('Country', el('select'), 'set-dest-country');
  country.add(new Option('Choose a country', ''));
  for (const [code, name] of (state.countries || []).map(c => [c, REGION.of(c)]).sort((a, b) => a[1].localeCompare(b[1]))) country.add(new Option(name, code));
  country.value = dest.country || '';
  const sub = row('State / region', el('input'), 'set-dest-sub'); sub.value = dest.subdivision || ''; sub.maxLength = 6; sub.placeholder = 'Optional, e.g. US-GA'; sub.autocomplete = 'off';
  const post = row('Postcode', el('input'), 'set-dest-post'); post.value = dest.postcode || ''; post.maxLength = 16; post.placeholder = 'Optional'; post.autocomplete = 'off';
  const buyer = row('Buying as', el('select'), 'set-dest-buyer');
  for (const [v, l] of BUYING) buyer.add(new Option(l, v));
  buyer.value = dest.buyerType || 'unspecified';
  const acts = el('div', null, 'sg set-acts'), status = el('span', said, 'muted'), ok = el('button', 'SAVE', 'btn primary');
  ok.type = 'submit'; status.setAttribute('role', 'status'); acts.append(el('label'), status, ok); form.append(acts);
  form.onsubmit = async e => {
    e.preventDefault(); ok.disabled = true; status.className = 'muted'; status.textContent = 'Saving…';
    try {
      const next = await save({ country: country.value, subdivision: sub.value, postcode: post.value, buyerType: buyer.value, version: state.version });
      if (!host.isConnected) return;
      const mine = form.contains(document.activeElement);
      const again = destinationForm(host, next || state, save, { said: 'Saved' });          // (fresh fields: nothing left unsaved)
      if (mine) again.querySelector('button[type=submit]').focus({ preventScroll: true });
    } catch (err) { status.className = 'r'; status.textContent = err.message; ok.disabled = false; }
  };
  host.replaceChildren(form);
  if (focus) country.focus({ preventScroll: true });
  return form;
}
// (13 Dec) Manufacturing on the project page: the methods as cards on the left, always in view (mfg-table.js methodCards), under the chosen one who makes it (its
// printers or suppliers, here: 'makers'), the chosen method's overview below (its cost and delivery: review8.js), its components in the page's COMPONENTS dock (#print-parts,
// which this module describes row by row). Each maker's settings open the printers or the suppliers in a pop-up, where they are picked, added and set
// up (with the delivery line, the rules, the print beds); every setting opens in a dialog over the page. A connected printer's Enter opens its own
// page inside Manufacturing (machine-page.js: its slicing settings, its bed, its controller); its back arrow returns here.
export function workshopCss() {                                      // the panels' and dialogs' styles: a page that embeds them loads workshop.css once
  let link = document.querySelector('link[rel=stylesheet][href$="workshop.css"]');
  if (link) return link.ready || Promise.resolve();
  link = Object.assign(document.createElement('link'), { rel: 'stylesheet', href: '/project-assets/workshop.css' });
  link.ready = new Promise(done => { link.onload = link.onerror = done; setTimeout(done, 4000); });
  document.head.append(link);
  return link.ready;
}
// (11 Dec) The focus goes back to the control that opened a dialog. A dialog that saves draws its panel again, so the opener can be gone: then the
// control drawn in its place (the same label) takes the focus, as soon as it is there (within 10 s, unless the owner has moved on meanwhile).
export function focusBack(origin) {
  if (!origin) return;
  const key = origin.getAttribute?.('aria-label') || origin.textContent?.trim(), until = Date.now() + 10000;
  if (origin.isConnected) origin.focus({ preventScroll: true });
  const tick = () => {
    const a = document.activeElement;
    if (a && a !== document.body && a !== origin) return;
    if (!origin.isConnected && key) {
      const again = [...document.querySelectorAll('button,a[href]')].find(b => (b.getAttribute('aria-label') || b.textContent.trim()) === key && b.getClientRects().length);
      if (again) { again.focus({ preventScroll: true }); return; }
    }
    if (Date.now() < until) setTimeout(tick, 100);
  };
  setTimeout(tick, 100);
}
export function sheet(title, origin, cls = '') {                    // a dialog by the platform's standard (dialogs.js): its title and X; Esc or a click outside closes it; the focus goes back to what opened it, or to the control drawn in its place
  const { dialog: d, body } = window.BoardDialogs.sheet(title, { origin, cls: 'mfg-dialog' + (cls ? ' ' + cls : '') });          // (a field typed and not saved asks first)
  const alert = document.createElement('p');
  body.classList.add('mfg-dialog-body'); alert.className = 'mfg-dialog-error'; alert.setAttribute('role', 'alert'); alert.hidden = true; body.append(alert);
  d.addEventListener('close', () => focusBack(origin));          // (A, 11 Dec: a dialog that saves draws its panel again)
  return { dialog: d, body };
}
// The workshop's settings (its printers, other tools, the slicer), what the /workshop page shows, in Settings > Workshop (11 Dec evening: settings.js,
// one place on every page: Manufacturing's Add, a printer's settings and the slicing hint open it there). focus: a printer's id, 'add' or 'cura'.
export async function mountWorkshopSettings(panel, { focus = '', dialog = null } = {}) {
  await workshopCss();
  if (!panel.isConnected) return null;
  panel.classList.add('shop-embed');
  panel.innerHTML = '<div data-shop="error" role="alert" hidden></div><div data-shop="notice" role="status" hidden></div><div data-shop="workspace"><div class="sg"><label>Workshop</label><span class="muted">reading…</span></div></div>';
  const shop = mountWorkshop(panel, { project: '', mode: 'settings', focus, token: async () => {
    const r = await fetch('/workshop/token'), d = await r.json().catch(() => ({}));
    if (!r.ok || !d.token) throw Error(d.error || 'Pair this device with the workshop to change it.');
    return d.token;
  } });
  dialog?.addEventListener('close', () => shop.close());
  panel.__focus = what => shop.focus(what);          // (13 Dec: Settings opened again at another method's part: settings.js)
  panel.__redraw = () => shop.redraw();          // (13 Dec: its project's Manufacturing mounted again: its lists drawn by the new panel)
  shop.ready.catch(e => { const a = panel.querySelector('[data-shop=error]'); a.hidden = false; a.textContent = e.message; });
  return shop;
}

// (12 Dec) what a project's Manufacturing keeps while the page is open: the method open (the panel mounted again, after a saved delivery, a kit or
// another workspace, opens on it)
const openMethod = new Map();
// (13 Dec: every setting, the providers too, goes in Settings, organized) Settings > Workshop has a tab per method, each with its PROVIDERS and YOUR
// MACHINES. A project's Manufacturing that opened it from a settings icon draws its own list there: { methods: [[key, name, part]], draw(key, el) }
// (part: 'providers', a method made by suppliers; 'machines', a method of its own made on its machines; 3D printing's machines are your printers)
const attached = { project: null };
const BUILT_IN = [['printing', '3D printing'], ['laser', 'Laser cutting'], ['bend', 'Bending'], ['cnc', 'CNC milling'], ['pcb', 'PCB']];
// the method a project's Manufacturing had open on this page ('' before it opened): the page shows that list while the panel mounts again
export function openedMethod(pid) { return openMethod.get(pid) || ''; }

export function mountWorkshop(host, options) {
  const { project: pid, mode, token } = options;
  const embedded = host !== document;
  const by = id => embedded ? host.querySelector('[data-shop="'+id+'"]') : document.getElementById(id);
  const base = pid ? '/p/'+encodeURIComponent(pid)+'/manufacturing' : '/workshop';
  if (pid && options.method) openMethod.set(pid, options.method);          // (12 Dec) the page asks for a method: an old BOM link or a BOM task opens All components
  let data,
    version = 0,
    timer,
    locked = false,
    notice = '',
    connectResult = null;                                             // (11 Dec) the last Connect's result, shown in that printer's settings once they are drawn again
  let kit = options.kit || 'mine';          // (13 Dec: the kit chosen on the Design page; no kit choice here)
  let rev = embedded && options.revision === 0 ? '0' : options.revision || '';
  let disposed = false;
  const reads = new AbortController();
  let writeToken = typeof token === "function" ? null : token;
  const qs = () => '?' + new URLSearchParams({ kit, rear:options.rear||'frame', ...(rev ? { rev } : options.release || {}) });
  function node(tag, text, cls) {
    const n = document.createElement(tag);
    if (text != null) n.textContent = text;
    if (cls) n.className = cls;
    return n;
  }
  function put(tag, parent, text, cls) {
    const n = node(tag, text, cls);
    parent.append(n);
    return n;
  }
  function link(parent, label, url) {
    const a = put('a', parent, label, 'btn');
    a.href = url;
    return a;
  }
  function say(err) {
    if (disposed) return;
    const e = sheetBody?.isConnected && sheetBody.parentNode.querySelector(':scope>.mfg-dialog-error') || by('error');          // (13 Dec: its list's own line in Settings while it shows there)
    e.textContent = err?.message || '';
    e.hidden = !err;
  }
  function message(s) {
    if (disposed) return;
    const n = sheetBody?.isConnected && sheetBody.parentNode.querySelector(':scope>.mfg-dialog-notice') || by('notice');          // (13 Dec: its list's own line in Settings while it shows there)
    n.textContent = s;
    n.hidden = !s;
  }
  async function api(action, payload, raw = false) {
    if (payload !== undefined && !writeToken && typeof token === "function") writeToken = await token();
    const res = await fetch(
      base + '/' + action + (pid ? qs() : ''),
      payload === undefined
        ? { signal: reads.signal }
        : {
            method: 'POST',
            headers: { 'X-Project-Token': writeToken, ...(!raw ? { 'Content-Type': 'application/json' } : {}) },
            body: raw ? payload : JSON.stringify(payload),
          },
    );
    const d = await res.json().catch(() => ({ error: res.ok ? 'The workshop sent an unreadable reply.' : 'Pair this device with the workshop to open it.' }));
    if (!res.ok) throw Object.assign(Error(d.error || 'Request failed.'), { status: res.status, body: d });          // (14 Dec: 409, a save over an older version, retried by its caller; its answer kept: a material file's 409 names what it would replace)
    return d;
  }
  function action(parent, label, fn, primary = false) {
    const b = put('button', parent, label, 'btn' + (primary ? ' primary' : ''));
    b.type = 'button';
    b.onclick = async () => {
      if (locked) return;
      locked = true;
      b.disabled = true;
      say();
      const alert = b.closest('.mfg-host, dialog.mfg-dialog')?.querySelector('.mfg-dialog-error');          // (11 Dec) in a dialog, its own error line: the panel's is behind it; (13 Dec) a project's list in Settings, its own
      if (alert) alert.hidden = true;
      try {
        await fn(b);
      } catch (e) {
        if (alert) { alert.textContent = e.message; alert.hidden = false; } else say(e);
      } finally {
        locked = false;
        b.disabled = false;
      }
    };
    return b;
  }
  function section(root, title) {
    const s = put('section', root, null, 'shop-card');
    const h = put('div', s, null, 'shop-cardhead');
    put('h2', h, title);
    return s;
  }
  function field(parent, name, type, value, opts) {
    const label = put('label', parent, null, 'shop-field');
    put('span', label, name);
    const x = put(opts ? 'select' : 'input', label);
    if (opts) {
      for (const pair of opts) {
        const [v, l] = Array.isArray(pair) ? pair : [pair, pair];
        x.add(new Option(l, v));
      }
      x.value = value ?? '';
    } else {
      x.type = type;
      if (type === 'checkbox') x.checked = !!value;
      else x.value = value ?? '';
    }
    return x;
  }
  function table(parent, heads) {
    const shell = put('div', parent, null, 'shop-scroll'),
      t = put('table', shell, null, 'shop-table');
    const tr = put('tr', put('thead', t));
    heads.forEach((x) => {
      put('th', tr, x).scope = 'col';
    });
    return put('tbody', t);
  }
  function details(parent, title) {
    let d = put('details', parent);
    put('summary', d, title);
    return d;
  }
  // (11 Dec) the panels' parts: a small titled block of the pop-up, an icon button, the pop-up's title row
  const ui = new AbortController(), cssReady = embedded ? workshopCss() : Promise.resolve();
  // the icons: the kit's (ui-kit.js), by this page's names. (13 Dec: icons that show what they do) Settings >
  // Workshop's: a printer (a nozzle over its layers), the slicer (its layers), connect, look again, remove, watch how; (14 Dec) Buy: tag, cart
  const ICON_NAME = { gear: 'options', printer: 'printing', slicer: 'slice', remove: 'delete' }, iconName = name => ICON_NAME[name] || name;
  const icon = name => UIKit.element(iconName(name));
  function group(root, title) {
    const s = put('section', root, null, 'shop-card mfg-group');
    if (title) put('h4', s, title);
    return s;
  }
  function tool(parent, label, icon, fn, text = '') {
    const b = put('button', parent, null, text ? 'btn mfg-act' : 'ib mfg-tool');
    b.type = 'button'; b.title = label; b.setAttribute('aria-label', label);
    b.innerHTML = UIKit.icon(iconName(icon));
    if (text) put('span', b, text);
    b.onclick = e => { e.stopPropagation(); fn(b); };
    return b;
  }
  function processPanel() { return embedded ? host.querySelector('#manufacturing-panel') : null; }
  function madeHead(root, title, count, tools = []) {                 // the pop-up's title row, like the Chat's: what it lists, how many, its actions
    const head = put('div', root, null, 'mfg-head');
    head.dataset.shop = 'made-head';
    put('h3', head, title);
    if (count != null) put('span', head, String(count), 'mfg-count');
    const box = put('span', head, null, 'mfg-head-tools');
    for (const [label, icon, fn, text] of tools) tool(box, label, icon, fn, text);
  }
  function panels(which) {                                            // the overview says which method it is of
    const panel = processPanel();
    if (panel) panel.dataset.method = which;
  }
  // (13 Dec) who makes the chosen method, under its card: 3D printing's provider and your printers (each with its dot, green when it answers,
  // Connect or Check, and Enter once it is connected: its own page), another method's suppliers (or a project's own method's machines). The
  // overview keeps only its numbers. (3D printing has no supplier in the builder's sourcing yet: its provider says None yet.)
  // (13 Dec) a settings icon at the right of each title (Provider, Your machines; Suppliers; a method of the project's own: Machines) opens
  // Settings > Workshop at that method and part (openSheet); the rows have none.
  let sheetBody = null, sheetMethod = '', makersBox = null, machinePage = null, statusTimer = 0;
  const printerStatus = new Map();          // printer id -> what it answered last (workshop.py status): its dot, its Connect or Check, its Enter
  function makers(list) {
    const card = list?.querySelector(':scope > .mfg-card[aria-selected=true]');
    if (!card || method === 'all' || !data) return;
    const at = card.nextElementSibling?.classList.contains('mfg-switch') ? card.nextElementSibling : card;          // (14 Dec: under the card's row: the card, its switch)
    const own = ownMethod(method), chosen = sourcing?.choice?.provider || '';
    const rows = method === 'printing' ? data.printers.map(p => [p.id, p.name])
      : !sourcing ? null : own ? (own.makers || []).map(k => [k.id, k.name]) : [...sourcing.providers, ...(sourcing.ownProviders || [])].map(s => [s.id, s.name]);
    const key = JSON.stringify([method, rows, chosen, !!data.manage]);
    if (makersBox?.__panel === ui && makersBox.__key === key) { at.after(makersBox); if (method === 'printing') watchPrinters(); return; }          // (kept: the settings icon that opened Settings gets the focus back)
    const box = node('div', null, 'mfg-makers'); box.__panel = ui; box.__key = key; makersBox = box;
    box.setAttribute('role', 'group'); box.setAttribute('aria-label', 'Who makes it: ' + labelOf(method));
    at.after(box);
    const title = (words, part, label) => tool(put('h4', box, words), label, 'gear', b => openSheet(b, part));
    const row = (id, name, meta = '') => {
      const r = put('div', box, null, 'mfg-maker'); if (id) r.dataset.maker = id;
      const words = put('span', r, null, 'mfg-maker-name'); put('strong', words, name).title = name; put('small', words, meta);
      return r;
    };
    if (method === 'printing') {          // (14 Dec: the same words as their two tabs in Settings > Workshop > 3D printing)
      title('Suppliers', 'providers', 'Settings of the 3D printing suppliers');
      row('', 'None yet').classList.add('mfg-none');
      title('Your printers', 'machines', 'Settings of your printers');
      // (14 Dec: no 'This project', planning-bed, print-bed or turn-off lines here) who makes it, nothing else: the planning bed is the agent's (from the
      // brief), the beds are a printer's own page, and turning a method off for a project is said to the agent (or its card's switch: switchMethod)
      if (!rows.length) row('', 'None yet').classList.add('mfg-none');
      for (const p of data.printers) {
        const r = row(p.id, p.name), acts = put('span', r, null, 'mfg-maker-acts');
        r.classList.add('mfg-printer'); r.prepend(node('i', null, 'mm-dot'));
        const check = put('button', acts, 'Check', 'btn'); check.type = 'button'; check.dataset.check = p.id;
        check.onclick = () => checkPrinter(p, check).catch(e => { printerStatus.set(p.id, { connected: false, reason: e.message }); paintPrinter(p.id); });
        if (data.manage && hasMachinePage(method)) {          // (13 Dec: a connected printer's own page; the method's machines with a page: machine-page.js)
          const enter = put('button', acts, 'Enter', 'btn'); enter.type = 'button'; enter.dataset.enter = p.id; enter.setAttribute('aria-label', 'Enter ' + p.name);
          enter.onclick = () => enterMachine(p).catch(say);
        }
        paintPrinter(p.id);
      }
      watchPrinters();
      return;
    }
    const mine = own?.madeAt === 'machines';
    title(mine ? 'Machines' : 'Suppliers', mine ? 'machines' : 'providers', 'Settings of the ' + labelOf(method) + (mine ? ' machines' : ' suppliers'));
    if (!rows) { row('', 'Loading…').classList.add('mfg-none'); return; }
    if (!rows.length) { row('', 'None yet').classList.add('mfg-none'); return; }
    for (const [id, name] of rows) {
      const r = row(id, name, id === chosen ? 'Chosen' : '');
      if (id === chosen) r.classList.add('is-chosen');
    }
  }
  // a printer's dot (green: it answered), its words, Connect (not connected) or Check (connected), Enter (connected), in place
  function paintPrinter(id) {
    const st = printerStatus.get(id), p = data?.printers.find(x => x.id === id), on = !!st?.connected;
    for (const r of document.querySelectorAll('.mfg-makers .mfg-printer[data-maker="' + CSS.escape(id) + '"]')) {
      r.querySelector('.mm-dot').classList.toggle('on', on); r.dataset.state = st ? (on ? 'on' : 'off') : '';
      const state = String(st?.state || '').toLowerCase();
      r.querySelector('small').textContent = !st ? (p?.waiting ? 'Waiting for its first connection' : 'Checking…')
        : on ? 'Connected · ' + ({ standby: 'ready', printing: 'printing', paused: 'paused', complete: 'done', cancelled: 'stopped', error: 'error' }[state] || state || 'ready')
        : p?.waiting ? 'Waiting for its first connection' : 'Offline' + (st.reason ? ' · ' + st.reason : '');
      const check = r.querySelector('[data-check]');
      if (check) { check.textContent = on ? 'Check' : 'Connect'; check.setAttribute('aria-label', (on ? 'Check ' : 'Connect ') + (p?.name || 'the printer')); }
      // (20 Dec: slicing needs no printer) Enter whether it answers or not: its page slices offline, and asks for the printer only to print
    }
  }
  async function readStatus(id) {          // the printer read now (GET /workshop/status: paired devices only)
    let st;
    try { const r = await fetch('/workshop/status?' + new URLSearchParams({ id }), { cache: 'no-store' }); st = await r.json(); if (!r.ok) st = { connected: false, reason: st.error || 'Pair this device with the workshop to read its printers.' }; }
    catch (e) { st = { connected: false, reason: e.message }; }
    if (!disposed) { printerStatus.set(id, st); paintPrinter(id); }
    return st;
  }
  function watchPrinters() {          // every printer under the 3D printing card, read every 5 s while it shows (the printer page reads its own)
    if (statusTimer || disposed) return;
    const tick = async () => {
      statusTimer = 0;
      const ids = !disposed && !machinePage && method === 'printing' && data ? data.printers.map(p => p.id) : [];
      if (!ids.length) return;
      statusTimer = -1;
      await Promise.all(ids.map(readStatus));
      if (!disposed) statusTimer = setTimeout(tick, 5000);
    };
    statusTimer = setTimeout(tick, 0);
  }
  // (13 Dec) Connect: a printer not answering is connected again (saved and read: workshop.py connect; one with no address yet opens its settings,
  // where it is typed or found); Check: a connected one read now
  async function checkPrinter(p, origin) {
    if (printerStatus.get(p.id)?.connected) { await readStatus(p.id); return; }
    const all = await (await fetch('/workshop/state', { cache: 'no-store' })).json(), rec = (all.printers || []).find(x => x.id === p.id);
    if (!rec) throw Error('This printer is no longer set up.');
    if (!rec.url) { openWorkshop(p.id, origin); return; }
    const t = await (await fetch('/workshop/token')).json();
    if (!t.token) throw Error(t.error || 'Pair this device with the workshop to connect its printers.');
    const r = await fetch('/workshop/connect', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Project-Token': t.token },
      body: JSON.stringify({ id: rec.id, version: rec.version, name: rec.name, url: rec.url, key: null, driver: rec.driver, volume: rec.volume, nozzle: rec.nozzle,
        clearance: rec.clearance, origin: rec.origin, series: rec.series, model: rec.model }) });
    const d = await r.json();
    if (!r.ok) throw Error(d.error || 'The printer could not be connected.');
    if (!d.result?.ok) printerStatus.set(p.id, { connected: false, reason: d.result?.reason || 'No answer.' });
    await readStatus(p.id);
    await refresh();          // (its first connection names it and fills its bed)
  }
  // (13 Dec) Enter opens a printer's page (20 Dec: connected or not): the beds are planned on it from now on (the printer this project plans with), its
  // slicing settings, its bed, its controller (machine-page.js)
  async function enterMachine(p) {
    if (machinePage || disposed) return;
    if (!data.enabled || data.planningOnly || data.printer !== p.id || methodsOff.has('printing')) await prefs(true, p.id);          // (14 Dec: 3D printing's switch on again too: workshop.change)
    if (disposed || machinePage) return;
    machinePage = openMachinePage({ printer: p.id, state: () => data, api, refresh, ask, partDialog, status: readStatus,
      // (16 Dec) its every other setting and its materials: Settings > Workshop at this printer; (19 Dec) at one part of it (its Add a material),
      // closed: told once the plan is read again
      settings: (origin, part, closed) => openWorkshop(part ? p.id + '/' + part : p.id, origin, closed),
      slicer: origin => openWorkshop('cura', origin),          // (20 Dec) a slicer older than the builder needs: Settings at the slicer, its Update
      stl: stamp => base + '/bed.stl' + qs() + '&stamp=' + encodeURIComponent(stamp), gcode: id => base + '/gcode' + qs() + '&id=' + encodeURIComponent(id),          // (14 Dec: the sliced bed's G-code, drawn on it)
      onBack: focus => {
        machinePage = null;
        if (disposed) return;
        render();
        if (focus) by('methods')?.querySelector('[data-enter="' + CSS.escape(p.id) + '"]')?.focus({ preventScroll: true });
      } });
  }
  function adopt() {                                                  // this panel draws the project's lists in Settings > Workshop (its suppliers, a method of its own's machines)
    attached.project = { pid, panel: ui,
      methods: methods.filter(([k]) => k !== 'all').map(([k, n]) => [k, n, k === 'printing' || ownMethod(k)?.madeAt === 'machines' ? 'machines' : 'providers']),
      draw: (k, el) => { if (disposed) return; sheetBody = el; sheetMethod = k; if (k !== method) chooseMethod(k).catch(say); else render(); },
      add: (origin, done) => addMethod(origin, id => { adopt(); done(id); }),          // (14 Dec: Settings > Workshop's +, a workshop process of the project's own)
    };
  }
  function openSheet(origin, part = 'providers') {                    // Settings > Workshop at this method's tab and part; its suppliers (or its own machines) drawn there by render()
    adopt();
    openWorkshop(method + ':' + part, origin);
  }
  function made() {                                                   // where the method's suppliers or machines are drawn: its part of Settings > Workshop while it shows there (else none)
    const root = sheetBody?.isConnected && sheetMethod === method ? sheetBody : null;
    if (root) root.replaceChildren();
    return root;
  }
  function openWorkshop(focus, origin, closed) {                      // Settings > Workshop (settings.js); this panel reads the printers again when it closes
    // (11 Dec) the panel is drawn again when it closes: focusBack gives the focus to the control drawn in the opener's place
    openSettings('workshop', { origin, focus, onClose: () => {
      attached.project = null;
      sheetBody = null; sheetMethod = '';
      if (selected && !disposed) { selected = ''; loadSources().catch(say); }          // (a component's prices show in Settings only: its tag lets go)
      if (!disposed) refresh().then(() => closed?.()).catch(say);
      focusBack(origin);
    } });
  }
  function settings(root) {
    if (embedded) return workshopSettings(root);                      // (in a dialog over a page that has its own appearance and model settings)
    const general = section(root, 'Workspace');
    const g = put('div', general, null, 'shop-tools'),
      theme = field(
        g,
        'Appearance on this device',
        '',
        document.documentElement.dataset.theme || 'light',
        [
          ['light', 'Light'],
          ['dark', 'Dark'],
        ],
      );
    theme.onchange = () => {
      document.documentElement.dataset.theme = theme.value;
      try {
        localStorage.setItem('folding-board-theme', theme.value);
      } catch {}
    };
    fetch('/api/settings')
      .then(async (res) => {
        if (!res.ok || !g.isConnected) return;
        const cfg = await res.json(),
          model = field(g, 'CAD assistant model', '', cfg.model, cfg.models);
        model.onchange = async () => {
          model.disabled = true;
          try {
            const r = await fetch('/api/settings', {
              method: 'POST',
              headers: {
                'Content-Type': 'application/json',
                'X-Board-Token': document.querySelector('[name=workshop-board-token]').content,
              },
              body: JSON.stringify({ model: model.value }),
            });
            if (!r.ok) throw Error('Could not save the CAD assistant model.');
            cfg.model = (await r.json()).model;
            message('CAD assistant model saved.');
          } catch (e) {
            model.value = cfg.model;
            say(e);
          } finally {
            model.disabled = false;
          }
        };
      })
      .catch(say);
    workshopSettings(root);
  }
  // (13 Dec) Settings > Workshop: a tab per method (the project's own too, opened from its Manufacturing).
  // (14 Dec) the methods' tabs and their +; under them two tabs, Suppliers and Your printers (Your machines for another method); 3D printing's
  // printers beside their slicer; little to read. ("Tools and machines" is gone.)
  let focused = false, shopTab = '', shopPart = '', openRow = '', looked = null;          // (looked: the last look on this network for a printer, { id, found, looked, ports })
  const tabOf = what => /:/.test(what || '') ? what.split(':')[0] : what ? 'printing' : '';          // ('<method>:<part>'; a printer's id, 'add', 'cura': 3D printing's)
  const partOf = what => /:/.test(what || '') ? what.split(':')[1] : what ? 'machines' : '';          // (a printer's id, 'add', 'cura': its printers)
  function tabs(parent, cls, label, items, current, choose) {         // a row of tabs (Left / Right, Home / End move along it)
    const bar = put('div', parent, null, cls);
    bar.setAttribute('role', 'tablist'); bar.setAttribute('aria-label', label);
    for (const [k, words, id] of items) {
      const b = put('button', bar, words); b.type = 'button'; b.id = id; b.dataset.key = k;
      b.setAttribute('role', 'tab'); b.setAttribute('aria-selected', String(k === current)); b.tabIndex = k === current ? 0 : -1;
      b.onclick = () => { if (k !== current) { choose(k); render(); by('workspace')?.querySelector('#' + CSS.escape(id))?.focus({ preventScroll: true }); } };
    }
    bar.onkeydown = e => {
      const all = [...bar.querySelectorAll('[role=tab]')], i = all.indexOf(e.target), n = all.length, j = { ArrowRight: (i + 1) % n, ArrowLeft: (i + n - 1) % n, Home: 0, End: n - 1 }[e.key];
      if (i < 0 || j == null) return;
      e.preventDefault(); e.stopPropagation(); all[j].click();
    };
    return bar;
  }
  function workshopSettings(root) {
    const host = attached.project, list = host ? host.methods : BUILT_IN.map(([k, n]) => [k, n, k === 'printing' ? 'machines' : 'providers']);
    if (!focused && options.focus) { shopTab = tabOf(options.focus) || shopTab; shopPart = partOf(options.focus) || shopPart; }
    if (!list.some(([k]) => k === shopTab)) shopTab = 'printing';
    const m = shopTab, kind = list.find(([k]) => k === m)[2], row = put('div', root, null, 'shop-tabrow');
    tabs(row, 'shop-tabs', 'Manufacturing methods', list.map(([k, n]) => [k, n, 'shop-tab-' + k]), m, k => { shopTab = k; shopPart = ''; });
    if (host?.add) {          // (a workshop process of the project's own: its name, what it makes, its machines or suppliers)
      const plus = tool(row, 'Add a workshop process', 'add', b => host.add(b, id => { if (id) { shopTab = id; shopPart = ''; } render(); }));
      plus.classList.add('shop-tab-add');
    }
    const part = shopPart === 'providers' || shopPart === 'machines' ? shopPart : m === 'printing' || kind === 'machines' ? 'machines' : 'providers';
    tabs(root, 'shop-subtabs', labelOf(m) + ': suppliers or yours', [['providers', 'Suppliers', 'shop-part-providers'], ['machines', m === 'printing' ? 'Your printers' : 'Your machines', 'shop-part-machines']],
      part, k => { shopPart = k; });
    const panel = put('div', root, null, 'shop-part');
    panel.dataset.focus = m + ':' + part; panel.setAttribute('role', 'tabpanel'); panel.setAttribute('aria-labelledby', 'shop-part-' + part);
    if (part === 'providers') {
      if (host && kind === 'providers' && m !== 'printing') drawn(panel, m);
      else put('div', panel, m === 'printing' || !BUILT_IN.some(([k]) => k === m) ? 'None yet' : 'Chosen in each project\'s Manufacturing', 'shop-none');
    } else if (m === 'printing') {          // (the slicer on the left, the printers on the right; one column on a phone)
      const split = put('div', panel, null, 'shop-split');
      slicer(put('section', split, null, 'shop-card shop-slicer'));
      printers(put('section', split, null, 'shop-card shop-printers'));
    } else if (host && kind === 'machines') drawn(panel, m);
    else put('div', panel, 'None yet', 'shop-none');
    focusAsked(root);
  }
  // a card's head: its icon, its title, then what it holds (a count, a state, its tools)
  function cardHead(card, name, title) {
    const head = put('div', card, null, 'shop-cardhead shop-head');
    head.append(icon(name)); put('h2', head, title);
    return head;
  }
  function drawn(parent, m) {                                         // the project's own list of this method (its suppliers, its machines), drawn by its Manufacturing (attached)
    const box = put('div', parent, null, 'mfg-sheet mfg-host'), err = put('p', box, null, 'mfg-dialog-error'), note = put('p', box, null, 'mfg-dialog-notice');
    box.dataset.method = m;
    err.setAttribute('role', 'alert'); err.hidden = true; note.setAttribute('role', 'status'); note.hidden = true;
    attached.project.draw(m, put('div', box, null, 'mfg-made'));
  }
  // (13 Dec) a printer is added with its name and its .3mf only, everything else read from the files in it (as the open-source Clarvis does): the
  // .3mf gives the bed, the nozzle and the filaments; the printer is looked for on this network and connected (it names its model there); its
  // address is asked only when it is not found
  function printers(sec) {
    const head = cardHead(sec, 'printer', 'Your printers');
    if (data.printers.length) put('span', head, String(data.printers.length), 'mfg-count');
    const list = put('div', sec, null, 'shop-rows');
    for (const p of data.printers) {          // (one line each: its dot, its name, its model and bed; open: what it is, its address if it waits, Remove)
      const d = put('details', list, null, 'shop-row'), sum = put('summary', d);
      sum.append(node('i', null, 'mm-dot' + (p.waiting ? '' : ' on')));
      const words = put('span', sum, null, 'shop-row-words');
      put('strong', words, p.name);
      put('small', words, p.waiting ? 'Waiting for its first connection' : [p.model, p.volume.join(' × ') + ' mm'].filter(Boolean).join(' · '));
      d.dataset.focus = p.id;
      if (p.id === openRow) d.open = true;
      d.ontoggle = () => { if (d.open) openRow = p.id; else if (openRow === p.id) openRow = ''; };          // (16 Dec: it stays open while its settings are changed)
      printerFacts(d, p);
      if (p.waiting) reach(d, p);
      if (p.cura) { materials(d, p); printerSettings(d, p); }          // (16 Dec: a printer with its Cura project: its materials and its every setting)
      const alert = put('p', d, null, 'shop-bad'), tools = put('div', d, null, 'shop-tools');
      alert.setAttribute('role', 'alert'); alert.hidden = true;
      replaceProject(tools, p, alert);
      action(tools, 'Remove printer', async () => {
        if (await ask('Remove ' + p.name + ' from this workshop?', 'Remove')) { await api('remove', { id: p.id, version: p.version }); await refresh(); }
      }).prepend(icon('remove'));
    }
    const add = put('details', sec, null, 'shop-add');
    put('summary', add).append(icon('add'), node('span', 'Add a printer'));
    add.dataset.focus = 'add';
    if (!data.printers.length) add.open = true;
    const g = put('div', add, null, 'shop-grid'), name = field(g, 'Printer name', 'text', ''), file = field(g, 'Slicer project (.3mf)', 'file', '');
    file.accept = '.3mf';
    file.title = 'Cura: File > Export > Universal Cura Project. Creality Print or OrcaSlicer: the project saved with your printer.';
    const out = put('div', add, null, 'mfg-connect');
    out.setAttribute('role', 'status');
    action(put('div', add, null, 'shop-tools'), 'Add printer', async () => {
      try { await addPrinter(); } catch (e) { out.replaceChildren(node('div', e.message, 'shop-warning')); throw e; }          // (its line says why, where the user looks)
    }, true).prepend(icon('printer'));
    async function addPrinter() {
      const words = name.value.trim(), f = file.files[0], before = new Set(data.printers.map(p => p.id));
      if (!words) throw Error('Name the printer.');
      if (!f) throw Error('Choose its slicer project (.3mf).');
      out.replaceChildren(node('div', 'Reading its .3mf…', 'shop-mini'));
      // (16 Dec) saved first with no material: its .3mf gives it the ones it has
      const made = (await api('machine', { version: 0, name: words, driver: 'moonraker', volume: [220, 220, 250], nozzle: 0.4, clearance: 5, origin: 'corner', series: '', model: '' }))
        .printers.find(p => !before.has(p.id));
      if (!made) throw Error('The printer was not saved: try again.');
      const im = await api('import-printer-profile?' + new URLSearchParams({ id: made.id, version: made.version }), f, true), pr = im.result.profile;
      const series = /\bK2\b/i.test([pr.name, pr.app, pr.printer].join(' ')) ? 'creality-k2' : 'klipper';          // (its series, from its .3mf: the ports it is looked for on, how it is read)
      const p = (await api('machine', record(im.printers.find(x => x.id === made.id), { series }))).printers.find(x => x.id === made.id);          // (kept: a Connect later reads it the same way)
      // (14 Dec: the printer's IP is the user's to give) read, it opens with what its .3mf says and asks for its IP; looking on the network is a
      // button of its own, never a step of Add
      looked = null; connectResult = null; openRow = p.id;
      out.replaceChildren();
      message(words + ' added from its .3mf: type its IP to connect it.' + (im.result.refused ? ' ' + im.result.refused : ''));          // (a material it could not take, said)
      await refresh();
    }
  }
  function reach(parent, p) {                                         // a printer not connected yet: the printers this network has, else its address
    const box = put('div', parent, null, 'mfg-connect'), seen = looked?.id === p.id ? looked : null, series = seen?.series || p.series || 'klipper';
    for (const f of seen?.found || []) {
      const row = put('div', box, null, 'shop-tools');
      put('span', row, [f.hostname || 'A printer', f.url, f.state].filter(Boolean).join(' · '));
      action(row, 'Use this one', () => join({ ...p, series }, f.url));
    }
    if (seen && !seen.found.length) put('div', box, 'Not found on ' + seen.looked + ' (port' + (seen.ports.length > 1 ? 's ' : ' ') + seen.ports.join(', ') + ').', 'shop-warning');
    const g = put('div', box, null, 'shop-tools'), at = field(g, 'Its IP address', 'text', p.address || '');
    at.placeholder = '192.168.1.25:' + (series === 'creality-k2' ? 4408 : 7125);
    at.title = 'On the printer\'s own screen: its network settings. With the port its series uses (' + (series === 'creality-k2' ? '4408 for a Creality K2' : '7125 for Moonraker') + ').';
    action(g, 'Connect', () => join({ ...p, series }, at.value), true).prepend(icon('connect'));
    action(g, 'Find on my network', async () => { looked = { id: p.id, series, ...(await api('discover', { series })) }; openRow = p.id; render(); }).prepend(icon('again'));
  }
  // a saved printer as the workshop takes it back (machine, connect): what it holds, with what changes (16 Dec: never its materials, which have
  // their own place, below: the workshop keeps them as they are)
  const record = (p, change = {}) => ({ id: p.id, version: p.version, name: p.name, url: p.url || '', key: null, driver: p.driver || 'moonraker', volume: p.volume, nozzle: p.nozzle,
    clearance: p.clearance, origin: p.origin, series: p.series || '', model: p.model || '', ...change });
  async function join(p, url) {                                       // the printer at that address: saved there and read (its model, its bed and its heaters, on its first connection)
    if (!String(url || '').trim()) throw Error('Type its address, like 192.168.1.25:4408.');
    const r = (await api('connect', record(p, { url }))).result;
    connectResult = r; looked = null; openRow = r.ok ? '' : p.id;
    message(r.ok ? 'Connected · ' + [r.found.model, r.found.hostname, r.found.state].filter(Boolean).join(' · ') : r.reason);
    await refresh();
  }
  // (14 Dec) the slicer, on the left: Cura on this computer
  // (a local service of the platform, off by default: workshop_cura.py's guided setup, Docker, its download agreed once) on or off with one switch;
  // its steps only while it is set up, a failure with why and what to do; the 3 steps of a printer's profile (the Clarvis README) with the GIF
  // (the Clarvis project's own demo, here cura-profile.gif); another Cura server on the network folded below.
  function slicer(card) {
    card.dataset.focus = 'cura';
    const e = data.engine, l = data.local, mine = !!(data.localOwner && l), phase = mine ? l.phase : e.enabled ? 'on' : 'off';
    const state = phase === 'on' ? 'on' : l?.busy ? 'busy' : phase === 'error' || phase === 'docker-missing' ? 'bad' : phase === 'off' ? 'off' : 'wait';
    const head = cardHead(card, 'slicer', 'Slicer'), box = put('div', card, null, 'slicer-setup');
    box.dataset.phase = phase;
    const line = put('div', box, null, 'slicer-head');
    put('strong', line, mine ? 'Cura · this computer' : 'Cura');
    put('span', line, { on: 'running', busy: 'setting up', bad: 'stopped', off: 'off', wait: 'waiting for you' }[state], 'slicer-state');
    if (mine) {
      const local = a => async () => { await api('local-' + a, {}); await refresh(); };
      const sw = put('button', head, null, 'shop-switch');          // (one switch: on runs its whole setup; off stops it)
      sw.type = 'button'; sw.setAttribute('role', 'switch'); sw.setAttribute('aria-checked', String(phase !== 'off'));
      sw.setAttribute('aria-label', 'Cura on this computer'); sw.title = phase === 'off' ? 'Turn the slicer on' : 'Turn the slicer off';
      sw.onclick = () => { if (locked) return; locked = true; local(phase === 'off' ? 'enable' : 'disable')().catch(say).finally(() => { locked = false; }); };
      const acts = put('div', box, null, 'shop-tools');
      if (phase === 'needs-consent') {          // (its size said once, before anything downloads)
        put('small', acts, 'About ' + l.downloadMB + ' MB to download, ' + Math.round(l.diskMB / 100) / 10 + ' GB on disk', 'slicer-line');
        action(acts, 'Download and set up', local('consent'), true); action(acts, 'Not now', local('disable'));
      } else if (phase === 'docker-missing') {
        Object.assign(link(acts, 'Get Docker', l.getDocker), { target: '_blank', rel: 'noopener noreferrer' });
        action(acts, 'Check again', local('check'), true).prepend(icon('again'));
      } else if (phase === 'error') action(acts, 'Try again', local('enable'), true).prepend(icon('again'));
      // (19 Dec) a slicer older than the builder's pin (a slice found it): removed and set up again from the pin (its profiles stay)
      // (20 Dec, the review) only while the workshop slices with this computer's own slicer (another server is updated where it runs)
      else if (phase === 'on' && e.outdated && l.url && e.url === l.url) action(acts, 'Update', async () => { await api('local-disable', {}); await api('local-enable', {}); await refresh(); }, true).prepend(icon('again'));
      if (phase !== 'on' && phase !== 'off' && l.steps?.length) {          // (setting up: its steps, each with its state)
        const ol = put('ol', box, null, 'slicer-steps'), words = { done: 'done', active: 'in progress', failed: 'failed', waiting: 'waiting for you', todo: 'to do' };
        for (const st of l.steps) { const li = put('li', ol, st.label); li.dataset.state = st.state; li.setAttribute('aria-label', st.label + ': ' + words[st.state]); }
      }
      if (l.message) put('div', box, l.message, 'slicer-msg' + (state === 'bad' ? ' slicer-bad' : '')).setAttribute('role', state === 'bad' ? 'alert' : 'status');
      if (phase === 'error' && l.log) put('small', box, 'Docker\'s log: ' + l.log, 'slicer-log');
      if (l.busy) { clearTimeout(timer); timer = setTimeout(() => { timer = null; refresh().catch(say); }, 2000); }
    }
    // (14 Dec) how to create your printer's profile: the steps as the GIF shows them; the GIF ends on Cura's File Saved, the .3mf exported (its
    // caption to another AI and the chat after it cut, the saved path erased); the IP is asked when the printer is added (14 Dec), never looked
    // for on the Wi-Fi
    const how = put('details', box, null, 'slicer-profile');
    put('summary', how).append(icon('play'), node('span', 'How to create your printer\'s profile'));
    const ol = put('ol', how);
    for (const step of ['In Cura: select your printer, then File › Save Universal Cura Project (.3mf)', 'Add a printer here: its name and that .3mf',
      'Type its IP to connect it']) put('li', ol, step);
    Object.assign(put('img', how, null, 'slicer-gif'), { src: '/project-assets/cura-profile.gif', alt: 'Cura: a printer selected, then saved as a Universal Cura Project (.3mf)',
      loading: 'lazy', width: 400, height: 369 });
    const other = put('details', card, null, 'slicer-other');          // (a Cura API server elsewhere on the network)
    put('summary', other, mine ? 'Another Cura server' : 'Cura server');
    if (!data.localOwner || (e.enabled && l?.phase !== 'on')) other.open = true;
    const form = put('div', other, null, 'shop-grid');
    const on = field(form, 'Enable Cura API', 'checkbox', e.enabled), url = field(form, 'Cura server address', 'text', e.url);
    const key = field(form, e.hasKey ? 'API key · saved' : 'API key · optional', 'password', '');
    key.autocomplete = 'new-password';
    action(other, 'Save slicing settings', async () => {
      await api('engine', { version: e.version, enabled: on.checked, url: url.value, key: key.value || null });
      message('Slicing settings saved.');
      await refresh();
    }, true);
  }
  function topInView(e) {                                             // its top edge inside the box that scrolls it (Settings' body), with room under it
    let box = e.parentElement;
    while (box && !/(auto|scroll)/.test(getComputedStyle(box).overflowY)) box = box.parentElement;
    const r = e.getBoundingClientRect(), b = box ? box.getBoundingClientRect() : { top: 0, bottom: innerHeight };
    return r.top >= b.top && r.top <= b.bottom - 48;
  }
  function focusAsked(root) {                                         // the part of Settings > Workshop it was opened at (once per opening, or per focus asked)
    const target = !focused && options.focus && root.querySelector('[data-focus="' + CSS.escape(options.focus) + '"]');
    if (target) {                                                     // (11 Dec) opened from a printer's row or an Add button: that part of the settings, open
      focused = true;
      // (19 Dec) a field itself asked for (a printer's Add a material, from the printer page's +): its printer's row opened round it
      for (let d = target.tagName === 'DETAILS' ? target : target.closest('details'); d; d = d.parentElement?.closest('details')) d.open = true;
      // (12 Dec) the focus at once (a frame later it came up to 2.7 s late while the 3D view was busy: check_ux_manufacturing M4), on the first
      // VISIBLE field, else the first visible button (Cura slicing's first input sits in its folded 'Another Cura server', so the focus fell back
      // to the theme button); the scroll in the next frame
      const shown = e => !e.disabled && (e.checkVisibility ? e.checkVisibility() : !!e.offsetParent);
      (target.matches('input,select') ? target : [...target.querySelectorAll('input:not([type=checkbox]),select')].find(shown) || [...target.querySelectorAll('button')].find(shown))?.focus({ preventScroll: true });
      // (14 Dec) the scroll only when its top is out of sight: a method's part sits right under its tabs, and scrolling it to the top hid the tabs
      // and moved its list under the pointer up to a second later (check_ux_bom_status B4, check_ux_manufacturing M6: the next supplier opened)
      requestAnimationFrame(() => { if (!topInView(target)) target.scrollIntoView({ block: 'start' }); });
    }
  }
  // (14 Dec) everything a printer's slicer project says: its main settings in a short grid and every setting it holds on demand. (16 Dec) A Cura
  // project shows only what it fixes for the printer (its layer height, the filament it takes): its settings are changed under Its settings, its
  // materials under Materials, its bed, nozzle and G-code by replacing its .3mf
  function profileFacts(parent, sp) {
    const s = sp.settings || {}, pick = (...keys) => keys.map(k => s[k]).find(v => v != null && v !== '');
    const box = put('div', parent, null, 'shop-3mf'), head = put('div', box, null, 'shop-3mf-head');
    put('strong', head, 'From its .3mf'); put('span', head, [sp.app, sp.name].filter(Boolean).join(' · '));
    if (sp.app === 'Cura') {
      const dia = sp.diameter ?? pick('material_diameter'), dl = put('dl', box, null, 'shop-3mf-main');
      for (const [k, v] of [['Layer height', sp.layerHeight ? sp.layerHeight + ' mm' : ''], ['Filament', dia ? dia + ' mm' : '']].filter(([, v]) => v)) { const d = put('div', dl); put('dt', d, k); put('dd', d, v); }
      if (sp.extruders > 1) put('div', box, 'Only its first extruder is used.', 'shop-mini');
      return;
    }
    const infill = pick('infill_sparse_density', 'sparse_infill_density'), pattern = pick('infill_pattern', 'sparse_infill_pattern'), dia = pick('material_diameter', 'filament_diameter');
    const rows = [['Layer height', sp.layerHeight ? sp.layerHeight + ' mm' : ''], ['Filaments', (sp.materials || []).join(', ') + (dia ? ' · ' + dia + ' mm' : '')],
      ['Infill', infill ? String(infill).replace(/%$/, '') + ' %' + (pattern ? ' ' + pattern : '') : ''], ['Walls', pick('wall_line_count', 'wall_loops') || ''],
      ['Supports', sp.supports == null ? '' : sp.supports ? 'on' : 'off'], ['Adhesion', pick('adhesion_type', 'brim_type') || ''],
      ['Speed', pick('speed_print', 'outer_wall_speed') ? pick('speed_print', 'outer_wall_speed') + ' mm/s' : '']].filter(([, v]) => v);
    const dl = put('dl', box, null, 'shop-3mf-main');
    for (const [k, v] of rows) { const d = put('div', dl); put('dt', d, k); put('dd', d, v); }
    const all = Object.entries(s);
    if (all.length) {
      const more = put('details', box, null, 'shop-3mf-more');
      put('summary', more, 'All ' + all.length + ' settings');
      const list = put('dl', more, null, 'shop-3mf-all');
      for (const [k, v] of all) { const d = put('div', list); put('dt', d, k.replace(/_/g, ' ')); put('dd', d, v); }
    }
  }
  // (11 Dec) What a printer is: waiting for its first connection (with what to try), or what it reported (model, firmware, bed, nozzle, heaters),
  // and what its maker publishes for that model (materials, temperatures) with the page and the date read; the last Connect's result on top
  function printerFacts(parent, p) {
    const box = put('div', parent, null, 'mfg-facts');
    const r = connectResult && connectResult.id === p.id ? connectResult : null;
    if (r && !r.ok) put('div', box, r.reason, 'shop-warning');          // (14 Dec: its one line, no tips or assumptions)
    const f = p.found || {};
    if (!p.waiting) put('div', box, (r?.ok ? 'Connected now · ' : 'Last read · ') + [p.model, f.hostname, f.firmware && 'Klipper ' + f.firmware, f.state].filter(Boolean).join(' · '), 'shop-mini');
    const caps = printerCaps(p), sp = p.slicerProfile;
    if (caps.length) { const ul = put('ul', box, null, 'mfg-caps'); for (const c of caps) put('li', ul, c); }
    if (sp) profileFacts(box, sp);
    if (p.maker?.source) Object.assign(put('a', put('p', box, null, 'shop-mini'), p.model + ' · its maker\'s page, read ' + p.maker.source.read), { href: p.maker.source.url, target: '_blank', rel: 'noopener noreferrer' });
  }
  function printerCaps(p) {                                            // build volume, nozzle, the heaters' limits (16 Dec: its materials are its own, below)
    const f = p.found || {}, mk = p.maker || {}, out = [];
    out.push('Build volume · ' + p.volume.join(' × ') + ' mm');
    out.push('Nozzle · ' + p.nozzle + ' mm');
    const nz = f.maxNozzleC || mk.maxNozzleC, bd = f.maxBedC || mk.maxBedC;
    if (nz || bd) out.push([nz ? 'nozzle up to ' + nz + ' °C' : '', bd ? 'bed up to ' + bd + ' °C' : ''].filter(Boolean).join(' · ').replace(/^./, c => c.toUpperCase()));
    return out;
  }
  // (16 Dec) A printer's materials and its every setting, in its row of Settings > Workshop > 3D printing (a printer with its Cura project). Each
  // change is saved at once, one after another, each made on the printer as the workshop has it when its turn comes (changed meanwhile by the agent
  // or another device, 409: sent once more on the printer read again); a refusal is said on its own line, where the person looks
  const openMaterials = new Set(), openMore = new Set(), warned = new Map(), finds = new Map();          // (kept while Settings shows: drawn again after each change)
  let saving = Promise.resolve();
  function inTurn(fn) { const next = saving.then(fn, fn); saving = next.catch(() => {}); return next; }
  // (a 409 that is a material of that type already there, the one it would replace named, is a question for the person, never sent again)
  const replacing = e => e.status !== 409 ? '' : e.body?.replaces || (/^It replaces (.+?)\.?$/.exec(e.message || '') || [])[1] || '';
  async function saveTo(p, send) {
    const at = () => { const now = data.printers.find(x => x.id === p.id); if (!now) throw Error('This printer is no longer set up.'); return send(now.version); };
    try { return await at(); }
    catch (e) { if (e.status !== 409 || replacing(e)) throw e; await refresh(); return at(); }
  }
  async function change(p, action, body, keys = []) {          // a material's change (setup 'material') or the printer's (setup 'printer-settings'), then all drawn again
    const res = await saveTo(p, v => api(action, { id: p.id, version: v, ...body }));
    heard(p, body.material || res.result?.material || '', res, keys);
    if (body.op === 'add' && res.result?.material) openMaterials.add(p.id + '/' + res.result.material);
    await refresh();
    return res;
  }
  function heard(p, mid, res, keys) {          // what the workshop said of the values saved: above Cura's usual range for this printer, shown on their rows
    for (const k of keys) warned.delete(p.id + '|' + mid + '|' + k);
    for (const w of res?.result?.warnings || []) warned.set(p.id + '|' + mid + '|' + w.key, w.text);
  }
  function guarded(alert, b, fn) {          // a change made with a button or a choice, in its turn; refused, its section's line says why
    if (b) b.disabled = true;
    if (alert) alert.hidden = true;
    return inTurn(fn).catch(e => { if (alert?.isConnected) { alert.textContent = e.message; alert.hidden = false; } else say(e); })
      .finally(() => { if (b?.isConnected) b.disabled = false; });
  }
  function button(parent, label, alert, fn, primary = false) {
    const b = put('button', parent, label, 'btn' + (primary ? ' primary' : ''));
    b.type = 'button'; b.onclick = () => guarded(alert, b, fn);
    return b;
  }
  // a setting's row: its name, its control, its unit (the person's own value in bold); its notes and its refusal on lines of their own under it
  function setRow(parent, label, control, unit = '', own = false) {
    const row = put('div', parent, null, 'shop-set' + (own ? ' shop-own' : '')), lab = put('label', row);
    put('span', lab, label); lab.append(control); put('small', lab, unit, 'shop-unit');
    return row;
  }
  function refused(row, x, e) {          // its own line says why; the field shows what is saved again
    const line = row.querySelector(':scope>.shop-bad') || put('p', row, null, 'shop-bad');
    line.setAttribute('role', 'alert'); line.textContent = e.message; line.hidden = false;
    if (x.type === 'checkbox') x.checked = x.defaultChecked; else if (x.tagName === 'SELECT') x.value = x.dataset.was ?? x.value; else x.value = x.defaultValue;
    delete x.dataset.saving;
  }
  function fieldSave(p, m, x, row, body) {          // a value changed in place, a material's or the printer's
    x.dataset.saving = '1';
    const line = row.querySelector(':scope>.shop-bad');
    if (line) line.hidden = true;
    return inTurn(() => change(p, m ? 'material' : 'printer-settings', m ? { op: 'set', material: m.id, ...body } : body, Object.keys(body.changes || {})))
      .catch(e => { if (row.isConnected) refused(row, x, e); else say(e); });
  }
  function notes(row, p, mid, r) {          // under a setting: what else its change changes, Cura's usual range it is out of
    if (r.also?.length) put('small', row, 'Also changes: ' + r.also.join(', '), 'shop-note');
    const w = r.warning || warned.get(p.id + '|' + (mid || '') + '|' + r.key);
    if (w) put('small', row, w, 'shop-note shop-warning');
  }
  const sourceName = m => m.sourceName || String(m.sourceLabel || '').replace(/^From (Cura's )?/, '') || 'its source';
  // a material in words: its type and its name (one made from another material's values has no name of its own: from that one), or the profile
  // set by hand it slices with
  const titleOf = m => [m.type, m.hand ? 'profile ' + m.hand : m.name ? (m.name.toUpperCase() === m.type ? '' : m.name)          // (a name that is its type: said once)
    : m.derivedFrom ? 'from ' + m.derivedFrom : String(m.sourceLabel || '').replace(/^From /, 'from ')].filter(Boolean).join(' · ');
  // (16 Dec) Materials: each a Cura material profile with its values, one per material type (a bed of PETG parts prints with this printer's
  // PETG). Opened: its name, its main values (emptied, the value it came with again), every other value of it on demand, where its values come
  // from. One the workshop chose itself is checked by the person before it slices (its reason, Use these values). (19 Dec) What a print is
  // printed in is chosen where it prints: the printer page's Filament, per bed (no prototype material here any more)
  function materials(parent, p) {
    const sec = put('section', parent, null, 'shop-sec shop-materials'), rows = p.materialRows || [];
    put('h4', sec, 'Materials');
    const alert = node('p', null, 'shop-bad');
    alert.setAttribute('role', 'alert'); alert.hidden = true;
    if (!rows.length) put('p', sec, 'None yet: add the one it prints with.', 'shop-mini');
    for (const m of rows) material(sec, p, m, rows.length, alert);
    addMaterial(sec, p, alert);
    sec.append(alert);
  }
  function material(parent, p, m, count, alert) {
    const d = put('details', parent, null, 'shop-material'), sum = put('summary', d), at = p.id + '/' + m.id, main = m.main || [];
    d.dataset.material = m.id;
    d.open = openMaterials.has(at);
    d.ontoggle = () => { if (d.open) openMaterials.add(at); else openMaterials.delete(at); };
    const temps = main.filter(f => f.unit === '°C').map(f => f.value ?? '—');
    put('strong', sum, [titleOf(m), !m.hand && temps.length ? temps.join(' / ') + ' °C' : ''].filter(Boolean).join(' · '));
    if (m.check || m.why) put('small', sum, m.check || m.why, 'shop-warning');
    if (m.hand) put('p', d, 'Sliced with the slicer profile ' + m.hand + ', as it is.', 'shop-mini');          // (set by hand: none of its values made here)
    else {
      const name = node('input', null, 'shop-wide');
      Object.assign(name, { type: 'text', name: 'name', maxLength: 60, autocomplete: 'off' });
      name.defaultValue = m.name;
      const row = setRow(d, 'Name', name);
      name.onchange = () => { const v = name.value.trim(); if (!v) { name.value = name.defaultValue; return; } fieldSave(p, m, name, row, { name: v }); };
      for (const f of main) mainField(d, p, m, f);
      more(d, p, m);
    }
    if (m.sourceLabel) put('p', d, m.sourceLabel, 'shop-mini shop-source');
    const tools = put('div', d, null, 'shop-tools'), changed = Array.isArray(m.changed) ? m.changed.length : m.changed;
    if (m.check) button(tools, 'Use these values', alert, () => change(p, 'material', { op: 'set', material: m.id, checked: true }), true);
    if (!m.hand && (changed ?? main.some(f => f.own))) button(tools, 'Back to ' + sourceName(m) + '\'s values', alert, () => change(p, 'material', { op: 'reset', material: m.id }));
    if (count > 1) button(tools, 'Remove material', alert, async () => {          // (never its last: it would have nothing to print with)
      if (await ask('Remove ' + titleOf(m) + ' from ' + p.name + '?', 'Remove')) await change(p, 'material', { op: 'remove', material: m.id });
    }).prepend(icon('remove'));
  }
  function mainField(parent, p, m, f) {          // one of a material's main values (Cura's material editor's, and Max flow: empty is no limit)
    const x = node('input'), flow = f.builder || f.unit === 'mm³/s', peak = f.peak ?? (flow ? m.peakFlow : null);          // (the builder's own max volumetric flow)
    Object.assign(x, { type: 'number', name: f.key, step: f.step ?? 'any', inputMode: 'decimal' });
    if (f.min != null) x.min = f.min;
    if (f.max != null) x.max = f.max;
    if (flow) x.placeholder = 'No limit';
    x.defaultValue = f.value == null ? '' : String(f.value);
    const row = setRow(parent, f.label, x, f.unit || '', !!f.own);
    notes(row, p, m.id, f);
    if (peak != null) put('small', row, 'This printer\'s speeds reach ' + (Math.round(peak * 10) / 10) + ' ' + (f.unit || ''), 'shop-note');          // (what a max flow would cap)
    x.onchange = () => {
      const empty = x.value.trim() === '';
      if (!empty && !Number.isFinite(x.valueAsNumber)) { refused(row, x, Error(f.label + ': a number.')); return; }
      fieldSave(p, m, x, row, { changes: { [f.key]: empty ? null : x.valueAsNumber } });
    };
  }
  function more(parent, p, m) {          // a material's every other value, found by its name (Cura's words), the ones changed for it listed first
    const d = put('details', parent, null, 'shop-more'), at = p.id + '/' + m.id;
    put('summary', d, 'More settings');
    d.open = openMore.has(at);
    const go = search(d, p, m, null);
    d.ontoggle = () => { if (d.open) { openMore.add(at); go(); } else openMore.delete(at); };
    if (d.open) go();
  }
  function addMaterial(sec, p, alert) {          // one more: one of Cura's own this printer takes, one made from another, or a Cura material file
    const add = node('select', null, 'shop-addmat'), file = node('input'), list = p.addable || [];
    add.name = 'add-material'; add.setAttribute('aria-label', 'Add a material to ' + p.name);
    add.dataset.focus = p.id + '/add-material';          // (19 Dec: the printer page's + beside its Filament opens Settings here)
    add.add(new Option('Add a material', ''));
    list.forEach((a, i) => add.add(new Option(a.label + (a.replaces ? ' · replaces ' + a.replaces : ''), String(i))));
    add.add(new Option('From a Cura material file…', 'file'));
    Object.assign(file, { type: 'file', accept: '.fdm_material,.xml', hidden: true });
    file.setAttribute('aria-label', 'A Cura material file');
    sec.append(add, file);
    const from = a => { const v = String(a.value ?? ''); return /^[a-z0-9_.-]+$/.test(v) ? { from: v } : { type: v }; };          // (a Cura material's id is lower case, a material type upper case)
    add.onchange = async () => {
      const v = add.value, a = v === '' || v === 'file' ? null : list[+v];
      add.value = '';
      if (v === 'file') { file.click(); return; }
      if (!a || (a.replaces && !(await ask('Replace ' + a.replaces + ' on ' + p.name + '?', 'Replace')))) return;
      guarded(alert, add, () => change(p, 'material', { op: 'add', ...from(a), ...(a.replaces ? { replace: true } : {}) }));
    };
    file.onchange = () => {
      const f = file.files[0];
      file.value = '';
      if (f) guarded(alert, add, () => importMaterial(p, f, false));
    };
  }
  async function importMaterial(p, f, replace) {          // a Cura material file, read by the workshop; one of a type the printer has: asked first
    try {
      const res = await saveTo(p, v => api('import-material?' + new URLSearchParams({ id: p.id, version: v, replace: replace ? '1' : '0', file: f.name }), f, true));          // (its name: where its values come from)
      heard(p, res.result?.material || '', res, []);
      if (res.result?.material) openMaterials.add(p.id + '/' + res.result.material);
      await refresh();
    } catch (e) {
      const old = replacing(e);
      if (!old || replace) throw e;
      if (await ask('Replace ' + old + ' on ' + p.name + ' with the material in ' + f.name + '?', 'Replace')) await importMaterial(p, f, true);
    }
  }
  // (16 Dec) Its settings: every other setting of the printer, found by its name (Cura's own words); the ones changed for this printer listed
  // first, each with its reset; one that lives elsewhere (per project on the printer's page, per material, from its .3mf) says where
  function printerSettings(parent, p) {
    const sec = put('section', parent, null, 'shop-sec shop-settings');
    put('h4', sec, 'Its settings');
    search(sec, p, null, p.changed || []);
  }
  function search(box, p, m, changed) {          // -> a function that reads its rows again (the material's: when it opens)
    const at = p.id + '/' + (m ? m.id : ''), f = finds.get(at) || { q: '', rows: null, changed: null, seq: 0 };
    finds.set(at, f);
    const find = put('input', box, null, 'shop-find'), mine = put('div', box, null, 'shop-setlist'), found = put('div', box, null, 'shop-setlist');
    Object.assign(find, { type: 'search', name: 'find', placeholder: 'Find a setting', autocomplete: 'off', spellcheck: false });
    find.defaultValue = f.q;
    find.dataset.dialogInstant = '';          // (a search, nothing to save: Settings closes without asking)
    find.setAttribute('aria-label', 'Find a setting of ' + (m ? m.type : p.name));
    f.draw = () => {
      if (!mine.isConnected) return;
      const own = m ? f.changed || [] : changed, keys = new Set(own.map(r => r.key));
      mine.replaceChildren(); found.replaceChildren();
      for (const r of own) settingRow(mine, p, m, r);
      if (f.error) put('p', found, f.error, 'shop-bad').setAttribute('role', 'alert');
      else if (f.q && f.rows) {
        const rows = f.rows.filter(r => !keys.has(r.key));
        if (!rows.length && !f.rows.length) put('p', found, 'No setting found.', 'shop-mini');
        for (const r of rows) settingRow(found, p, m, r);
      }
    };
    const go = async () => {
      const seq = ++f.seq;
      if (!f.q && !m) { f.rows = null; f.error = ''; f.draw(); return; }
      let res;
      try { res = await api('settings?' + new URLSearchParams({ id: p.id, level: m ? 'material' : 'printer', ...(m ? { material: m.id } : {}), q: f.q })); }
      catch (e) { res = { error: e.message }; }
      if (seq !== f.seq || disposed) return;
      f.rows = res.results || []; f.error = res.error || '';
      if (m) f.changed = res.changed || f.changed || [];
      f.draw();
    };
    find.oninput = () => { f.q = find.value.trim(); clearTimeout(f.timer); f.timer = setTimeout(go, 250); };
    f.draw();
    if (f.q && !m) go();          // (drawn again after a change: the rows read again, a value may have followed it)
    return go;
  }
  function settingRow(parent, p, m, r) {          // one setting: Cura's label, a control by its type, its unit; a locked one says where it lives
    const x = r.locked ? node('span', shown(r), 'shop-value') : control(r);
    const row = setRow(parent, r.label, x, r.unit || '', !!r.own && !r.locked);
    row.classList.add('shop-setting'); row.dataset.key = r.key;
    if (r.enabled === false) put('small', row.querySelector('label>span'), 'not used now', 'shop-off');
    if (r.locked) { put('small', row, r.locked, 'shop-note'); return row; }
    if (r.own) {
      const b = put('button', row, null, 'ib shop-reset'), word = 'Reset ' + r.label;
      b.type = 'button'; b.title = word; b.setAttribute('aria-label', word); b.append(icon('reset'));
      b.onclick = () => fieldSave(p, m, x, row, { changes: { [r.key]: null } });
    }
    notes(row, p, m?.id, r);
    x.onchange = () => {
      const v = typed(r, x);
      if (v === undefined) { refused(row, x, Error(r.label + ': a number.')); return; }
      fieldSave(p, m, x, row, { changes: { [r.key]: v } });
    };
    return row;
  }
  const choicesOf = r => { const o = Array.isArray(r.options) ? r.options.map(x => Array.isArray(x) ? x : [x, x]) : r.options ? Object.entries(r.options) : []; return o.length ? o : null; };
  function shown(r) {          // a locked setting's value, in words
    const o = choicesOf(r)?.find(([v]) => String(v) === String(r.value));
    return r.value == null ? '—' : o ? o[1] : typeof r.value === 'boolean' ? (r.value ? 'On' : 'Off') : String(r.value);
  }
  function control(r) {          // by the setting's type: a box (on or off), a choice of Cura's options, a number, a short text
    const opts = choicesOf(r);
    let x;
    if (r.type === 'bool') { x = node('input'); x.type = 'checkbox'; x.defaultChecked = !!r.value; }
    else if (opts) { x = node('select'); for (const [v, l] of opts) x.add(new Option(l, v)); x.value = x.dataset.was = String(r.value ?? ''); }
    else {
      x = node('input');
      if (r.type === 'int' || r.type === 'float') Object.assign(x, { type: 'number', step: r.type === 'int' ? 1 : 'any', inputMode: 'decimal' });
      else Object.assign(x, { type: 'text', maxLength: 200 });
      if (r.min != null) x.min = r.min;
      if (r.max != null) x.max = r.max;
      x.defaultValue = r.value == null ? '' : String(r.value);
    }
    x.name = r.key; x.autocomplete = 'off';
    return x;
  }
  function typed(r, x) {          // the value to save: emptied, the value it came with again (null); not a number where one is needed: undefined
    if (x.type === 'checkbox') return x.checked;
    if (x.tagName === 'SELECT' || x.type === 'text') return x.value;
    if (x.value.trim() === '') return null;
    return Number.isFinite(x.valueAsNumber) ? x.valueAsNumber : undefined;
  }
  // (16 Dec) a printer's slicer project replaced (its bed, nozzle, filament size and G-code come only from it): its materials keep what was changed
  // in them; a setting changed for it that its new project no longer has is named
  function replaceProject(tools, p, alert) {
    const file = put('input', tools), b = put('button', tools, 'Replace its .3mf', 'btn');
    Object.assign(file, { type: 'file', accept: '.3mf', hidden: true });
    file.setAttribute('aria-label', 'Its new slicer project (.3mf)');
    b.type = 'button'; b.prepend(icon('upload'));
    b.onclick = () => file.click();
    file.onchange = () => {
      const f = file.files[0];
      file.value = '';
      if (f) guarded(alert, b, async () => {
        const res = await saveTo(p, v => api('import-printer-profile?' + new URLSearchParams({ id: p.id, version: v }), f, true)), gone = res.result?.dropped || [];
        openRow = p.id;
        message(p.name + ': its .3mf replaced.' + (gone.length ? ' Not in the new .3mf, so no longer set: ' + gone.join(', ') + '.' : '')
          + (res.result?.refused ? ' ' + res.result.refused : ''));
        await refresh();
      });
    };
  }
  // (16 Dec) Settings drawn again (a change saved, the slicer's setup moving on) keeps the person where they were: the field they were in, found
  // again by its printer, material, setting and name, with what they had typed there and not saved yet
  function holdFocus(root) {
    const a = document.activeElement;
    if (!a || a === document.body || !root.contains(a)) return () => {};
    const self = a.name ? a.tagName.toLowerCase() + '[name="' + CSS.escape(a.name) + '"]' : a.getAttribute('aria-label') ? '[aria-label="' + CSS.escape(a.getAttribute('aria-label')) + '"]'
      : a.tagName === 'SUMMARY' && a.parentElement.classList[0] ? '.' + a.parentElement.classList[0] + '>summary' : '';
    if (!self) return () => {};
    const text = a.matches('input:not([type=checkbox]):not([type=radio]):not([type=file]),textarea');
    const kept = text && !a.dataset.saving && a.value !== a.defaultValue ? a.value : null, caret = text ? [a.selectionStart, a.selectionEnd] : null;
    const path = n => { const h = []; for (let e = n.parentElement; e && e !== root; e = e.parentElement) for (const k of ['focus', 'material', 'key']) if (e.dataset[k] != null) h.push(k + '=' + e.dataset[k]); return h.join('|'); };
    const where = path(a);          // (the same printer, material and setting: a material's own Find is not the printer's)
    return () => {
      const n = [...root.querySelectorAll(self)].find(x => path(x) === where && x.getClientRects().length);
      if (!n || n === document.activeElement) return;
      if (kept != null) n.value = kept;
      n.focus({ preventScroll: true });
      if (caret?.[0] != null) try { n.setSelectionRange(caret[0], caret[1]); } catch { /* a number field has no caret */ }
    };
  }
  function bedDimensions(profile){
    return profile.volume.some(Number.isFinite)?profile.volume.map(x=>x ?? '—').join(' × ')+' mm':'Size unspecified';
  }
  function selectedLayoutMachine() {
    return data.planningOnly ? data.planningPrinter : data.printers.find(p=>p.id===data.printer);
  }
  function planningDialog(origin) {                                  // (11 Dec) the bed size the parts are planned on without a workshop printer: in a dialog
    const current = data.planningPrinter, { dialog, body } = sheet('Planning bed', origin);
    put('p', body, 'Without a workshop printer, the parts are laid out on a bed of this size.', 'shop-mini');
    if (current) put('p', body, [current.materials.join(', ') || 'Filaments unspecified', current.nozzle ? current.nozzle + ' mm nozzle' : 'Nozzle unspecified', current.clearance + ' mm spacing',
      current.source === 'dashboard' ? 'Saved in this project' : current.source === 'message' ? 'From your message' : current.source === 'video' ? 'From your video' : 'From your brief'].join(' · '), 'shop-mini');
    const form = put('div', body, null, 'shop-grid');
    const dims = ['Width (mm)', 'Depth (mm)', 'Height (mm)'].map((name, i) => field(form, name, 'number', current?.volume[i] ?? ''));
    const nozzle = field(form, 'Nozzle (mm)', 'number', current?.nozzle ?? '');
    const gap = field(form, 'Bed spacing (mm)', 'number', current?.clearance ?? 3);
    const filaments = field(form, 'Filaments', 'text', current?.materials.join(', ') ?? '');
    filaments.placeholder = 'PLA, PETG';
    [...dims, nozzle, gap].forEach(input => { input.min = '0.1'; input.step = 'any'; });
    const row = put('div', body, null, 'shop-tools');
    action(row, 'Save planning bed', async () => {
      await api('planning-profile', { version: data.planningVersion, volume: dims.map(input => input.value ? Number(input.value) : null),
        nozzle: nozzle.value ? Number(nozzle.value) : null, clearance: Number(gap.value), materials: filaments.value.split(',').map(s => s.trim().toUpperCase()).filter(Boolean) });
      await refresh(); dialog.close();
    }, true);
    if (current?.source === 'dashboard') action(row, 'Use project brief', async () => {
      await api('planning-profile', { version: data.planningVersion, reset: true }); await refresh(); dialog.close();
    });
    dims[0].focus();
  }
  function prefs(enabled, printer) {
    return api('preferences', { version: data.version, enabled, printer }).then(refresh);
  }
  // (11 Dec) 3D printing: the printed components in the list (each with its print settings), the owner's printers with the beds they print; (13 Dec)
  // the printers under its card (makers), the printers and the beds' layout in its pop-up (root: its body, null while it is closed). Slicing, sending
  // and controlling a print are the printer's own page's (machine-page.js): the beds' Slice, Print, Pause and Cancel and the previous jobs are gone
  function printing(root) {
    panels('printing');
    const printers = data.printers, rowOf = new Map(data.rows.map(r => [r.id, r]));
    showMethodParts(data.rows.filter(isPrintPart).map(p => p.id), labelOf('printing'), id => {
      const r = rowOf.get(id);
      if (!r) return '';
      const material = r.prototype ? 'Prototype · ' + (r.material || 'filament unspecified') : r.specified || 'Material unspecified', process = r.process && r.process !== r.specified ? r.process : '';
      return [process.includes(material) ? '' : material, process, r.reason && r.reason !== r.process ? r.reason : ''].filter(Boolean).join(' · ');          // (20 Dec: how many: its row's ×n, said once)
    }, (item, id) => { const r = rowOf.get(id); if (r) tool(item, 'Print settings of ' + r.name, 'gear', b => partDialog(r, b)); }, () => 'printed');
    if (!root) return;
    madeHead(root, 'Printers', printers.length, data.manage ? [['Add or connect a printer', 'add', b => openWorkshop('add', b), 'Add'],
      ['Workshop settings: printers, tools and slicer', 'gear', b => openWorkshop('', b)]] : []);
    const mine = group(root, null);
    if (!printers.length) {
      put('p', mine, 'No printer yet. Add yours, or connect one on the Wi-Fi (Klipper or OctoPrint): its bed plans these parts and it prints them.', 'shop-mini');
      if (data.manage) { const b = action(mine, 'Add or connect a printer', () => openWorkshop('add', b), true); }
    } else {
      const list = put('div', mine, null, 'mfg-choices');
      list.setAttribute('role', 'radiogroup'); list.setAttribute('aria-label', 'The printer this project plans with');
      const planned = data.enabled && !data.planningOnly ? data.printer : '';          // (12 Dec) checked only when the beds are planned on it
      for (const p of printers) {                                       // the one checked plans the beds of this project; picking one plans them on it
        const row = put('div', list, null, 'mfg-choice'), label = put('label', row), radio = put('input', label), text = put('span', label);
        Object.assign(radio, { type: 'radio', name: 'mfg-printer', value: p.id, checked: p.id === planned });
        radio.onchange = () => { if (radio.checked) prefs(true, p.id).catch(say); };
        put('strong', text, p.name);
        const f = p.found || {}, mk = p.maker || {}, heat = [f.maxNozzleC || mk.maxNozzleC, f.maxBedC || mk.maxBedC];          // (11 Dec) its capabilities, or that it waits
        put('small', text, p.waiting ? ['Waiting for its first connection', p.seriesName, (p.id === planned ? 'planned on ' : '') + p.volume.join(' × ') + ' mm'].filter(Boolean).join(' · ')
          : [p.model, p.volume.join(' × ') + ' mm', p.nozzle + ' mm nozzle', heat[0] ? '≤ ' + heat[0] + ' °C nozzle' : '', heat[1] ? '≤ ' + heat[1] + ' °C bed' : '',
            (p.materials || []).join(', ')].filter(Boolean).join(' · '));          // (16 Dec: its own materials, in the order set in its settings; never its maker's list)
        if (data.planningOnly) action(row, 'Use workshop printer', () => prefs(true, p.id));          // (the beds are on the planning bed below)
        if (data.manage) tool(row, 'Settings of ' + p.name, 'gear', b => openWorkshop(p.id, b));
      }
    }
    if (data.planningOnly || !printers.length) {
      const current = data.planningPrinter, line = put('p', mine, null, 'mfg-line mfg-plan'), label = put('span', line);
      put('small', label, 'Planning bed');
      put('strong', label, current ? bedDimensions(current) + ' · ' + (current.materials.join(', ') || 'filaments unspecified') : 'None: plan with a bed size');
      if (printers.length) put('small', label, 'The beds below are planned on it.', 'mfg-why');          // (12 Dec) not on a printer above
      tool(line, current ? 'Change the planning bed' : 'Plan with a bed size', 'edit', b => planningDialog(b));
    }
    const carrier=data.wiringCarrier;
    if(carrier && pid){                                                // (9 Dec) the wiring solve's printable carrier: nests for its parts, clips for its wires
      const box=group(root,'Wire carrier'),line=[carrier.nests?carrier.nests+(carrier.nests===1?' nest':' nests'):'',carrier.clips?carrier.clips+(carrier.clips===1?' clip':' clips'):'',
        carrier.volumeMm3?Math.round(carrier.volumeMm3/1000)+' cm³':'',carrier.surface?'on the '+carrier.surface:''].filter(Boolean).join(' · ');
      if(line)put('p',box,line);
      const a=put('a',box,'Download STL','btn');a.href='/p/'+encodeURIComponent(pid)+'/history/wiring/'+encodeURIComponent(carrier.file)+'?'+new URLSearchParams(pid==='folding-board'?{kit:data.kit||'mine'}:{rev:data.revision});a.download='';
    }
    // (14 Dec) no 'Enable for this project' or 'Turn off 3D printing for this project' here: 3D printing's switch beside its card is the one place
    const s = group(root, 'Print beds' + (data.beds.length ? ' · ' + data.beds.length : ''));
    if (!data.beds.length) put('p', s, 'No part is on a bed. Check a part\'s process and filament, or print a prototype of it (its print settings above).', 'shop-mini');
    const container = put('div', s, null, 'beds');
    data.beds.forEach((b, i) => bedCard(container, b, i));
    if (data.planningOnly) {
      put('small', s, 'Layout preview · ' + bedDimensions(data.planningPrinter) + ' · ' + (data.planningPrinter.materials.join(', ') || 'Filaments unspecified'), 'shop-mini');
    }
    const more = put('div', root, null, 'shop-tools mfg-foot');
    if (data.rows.some(r => !isPrintPart(r))) { const b = action(more, 'Print another component', () => partDialog(null, b)); }
  }
  function partDialog(row, origin) {                                  // a component's print settings: on the beds, a prototype in filament, copies, preset, face on the bed
    const { dialog, body } = sheet(row ? 'Print settings · ' + row.name : 'Print another component', origin);
    if (row) { partForm(body, row, dialog); return; }
    const others = data.rows.filter(r => !isPrintPart(r)), slot = node('div');
    const pick = field(body, 'Component', '', '', [['', 'Choose a component'], ...others.map(r => [r.id, r.name])]);
    body.append(slot);
    pick.onchange = () => { slot.replaceChildren(); const r = others.find(x => x.id === pick.value); if (r) partForm(slot, r, dialog); };
    pick.focus();
  }
  function partForm(parent, row, dialog) {
    // (19 Dec) what it prints in is chosen on the printer page, its bed's Filament: kept here as it is
    const g = put('div', parent, null, 'shop-grid');
    const sel = field(g, 'Include on bed', 'checkbox', row.selected);
    const qty = field(g, 'Copies', 'number', row.qty);
    qty.min = 1;
    qty.max = 100;
    const preset = field(g, 'Print preset', '', row.preset, ['Standard', 'Fine detail', 'Functional']);
    const face = field(g, row.localAxes ? 'Part face on bed' : 'Face on bed', '', row.face, [
      ['auto', 'Auto · stable face'],
      '-Z',
      '+Z',
      '-Y',
      '+Y',
      '-X',
      '+X',
    ]);
    // (19 Dec) a component that is not 3D printed as designed (another process, on hold, its filament not on this printer) prints as a
    // prototype, at first in the printer's first material (its bed's Filament changes it); one that prints as designed keeps what its bed's
    // Filament chose. (20 Dec, the final review) a layout that names no materials (a planning bed with its filaments unspecified) plans each
    // part in its own: as designed there, and never a prototype without a material to print it in
    const ms = selectedLayoutMachine()?.materials || [], stock = ms[0] || '';
    const asDesigned = !!row.fdm && !row.hold && (!ms.length || ms.includes(row.specified));
    const kept = !!row.prototype && !!row.material && (!ms.length || ms.includes(row.material));          // (one saved in no material: as designed again)
    const proto = kept || (!asDesigned && !!stock), mat = kept ? row.material : proto ? stock : '';
    put(
      'p',
      parent,
      'Design preset · ' +
        row.recommended +
        '. ' +
        (row.buildReason || (row.recommended === 'Functional'
          ? 'This CAD component has a recorded load. Verify the printed part for its intended load.'
          : row.recommended === 'Fine detail'
            ? 'The CAD contains holes or countersinks.'
            : 'Uses the selected nozzle and filament profile.')),
    );
    action(
      parent,
      'Apply',
      async () => {
        await api('part', {
          version: data.partVersion,
          part: row.id,
          choice: {
            selected: sel.checked,
            prototype: proto,
            qty: +qty.value,
            face: face.value,
            preset: preset.value,
            material: mat,
          },
        });
        await refresh();
        dialog?.close();
      },
      true,
    );
  }
  function bedCard(root, bed, i) {
    const machine = selectedLayoutMachine(),
      c = put('article', root, null, 'print-bed');
    const filament=bed.material+(bed.filamentColor?' · '+bed.filamentColor:'');
    const heading=put('h3',c,'Bed '+(i+1)+' · '+filament);
    if(bed.filamentColor){
      const swatch=put('span',heading,null,'filament-swatch');
      swatch.style.backgroundColor=bed.filamentColor;swatch.setAttribute('aria-hidden','true');
    }
    if(bed.materialCheck)put('p',c,bed.materialCheck,'shop-mini');
    const canvas = put('canvas', c);
    canvas.width = 450;
    canvas.height = 260;
    canvas.style.width = '100%';
    canvas.style.height = 'auto';
    canvas.setAttribute('aria-label', '3D print bed ' + (i + 1));
    drawBed(canvas, machine, bed);
    const counts=new Map();
    for(const placed of bed.placed){
      const row=data.rows.find(item=>item.id===placed.id),id=row?.definition || placed.id;
      counts.set(id,(counts.get(id) || 0)+1);
    }
    const labels=Array.from(counts,([id,quantity])=>{
      const source=data.rows.find(row=>row.id===id);
      return (source?.name || id)+' ×'+quantity;
    });
    put('p',c,labels.join(' · '));
    const r=bed.recipe;
    const size=value=>value==null?'unspecified':value+' mm';
    put('small',c,[
      (bed.prototype?'Prototype · ':'')+bed.preset,
      'Layer '+size(r.layer_height),'line '+size(r.line_width),
      r.wall_line_count+' walls',r.top_layers+'/'+r.bottom_layers+' top/bottom',
      r.infill_sparse_density+'% '+r.infill_pattern
    ].join(' · '),'shop-mini');
    const b = put('div', c, null, 'shop-tools');
    link(b,'Download bed',base+'/bed.zip'+qs()+'&stamp='+encodeURIComponent(bed.stamp)).download='';          // (13 Dec: slicing and printing it: its printer's page)
  }
  async function drawBed(canvas, machine, bed) {
    const ctx = canvas.getContext('2d');
    const [w, d] = machine.volume;
    const rgb=/^#[0-9a-f]{6}$/i.test(bed.filamentColor || '')?bed.filamentColor.slice(1).match(/../g).map(x=>parseInt(x,16)):null;
    const scale = Math.min(440 / (w + d), 190 / (0.48 * (w + d)));
    const xy = (x, y, z = 0) => [
      225 + (x - w / 2 - y + d / 2) * scale,
      150 + (x - w / 2 + y - d / 2) * 0.48 * scale - z * scale * 0.9,
    ];
    function path(points, fill, line) {
      ctx.beginPath();
      points.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
      ctx.closePath();
      if (fill) {
        ctx.fillStyle = fill;
        ctx.fill();
      }
      if (line) {
        ctx.strokeStyle = line;
        ctx.stroke();
      }
    }
    path([xy(0, 0), xy(w, 0), xy(w, d), xy(0, d)], '#f1f3f4', '#8d979f');
    for (let n = 10; n < w; n += 10) path([xy(n, 0), xy(n, d)], null, '#dde2e4');
    for (let n = 10; n < d; n += 10) path([xy(0, n), xy(w, n)], null, '#dde2e4');
    try {
      const res = await fetch(base + '/bed.stl' + qs() + '&stamp=' + bed.stamp);
      if (!res.ok) throw Error();
      const arr = new DataView(await res.arrayBuffer()),
        tris = [];
      for (let i = 0, n = arr.getUint32(80, true); i < n; i++) {
        const o = 84 + i * 50;
        const pts = [];
        for (let j = 0; j < 3; j++) {
          const v = o + 12 + j * 12;
          pts.push([arr.getFloat32(v, true), arr.getFloat32(v + 4, true), arr.getFloat32(v + 8, true)]);
        }
        const normal = [0, 4, 8].map((j) => arr.getFloat32(o + j, true));
        if (normal[0] + normal[1] + normal[2] * 1.07 < 0) continue;
        const shade = Math.round(100 + 66 * Math.max(0, normal[2]) + 30 * Math.max(0, normal[0]));
        tris.push([
          pts.reduce((s, p) => s + p[0] + p[1] + p[2] * 1.07, 0),
          pts.map((p) => xy(...p)),
          rgb?'rgb('+rgb.map(v=>Math.min(255,Math.round(v*shade/195))).join(',')+')':
            'rgb(' + (shade - 25) + ',' + shade + ',' + (shade + 9) + ')',
        ]);
      }
      tris.sort((a, b) => a[0] - b[0]);
      for (const [, pts, color] of tris) path(pts, color, color);
    } catch {
      canvas.setAttribute('aria-label', 'Bed preview unavailable');
    }
  }
  function bom(root) {          // (13 Dec: configuration only on the Design page: the records of the kit its link names, no kit choice here)
    const t = section(root, 'Needs attention · ' + data.items.filter((x) => !x.resolution).length);
    const closed = details(root, 'Resolved · ' + data.items.filter((x) => x.resolution).length);
    for (const target of [t, closed]) {
      const rows = data.items.filter((x) => Boolean(x.resolution) === (target === closed));
      if (!rows.length) continue;
      const body = table(target, ['Part', 'Next action', 'Evidence']);
      body.closest('table').classList.add('shop-bom-actions');
      for (const row of rows) {
        const tr = put('tr', body);
        put('td', tr, row.part);
        put('td', tr, row.task);
        tr.id = 'task-' + row.key;
        const toggle = put('button', put('td', tr), row.resolution ? 'View record' : 'Review', 'bom-review-toggle');
        toggle.type = 'button';
        toggle.setAttribute('aria-label', (row.resolution ? 'View record for ' : 'Review ') + row.part);
        const record = put('tr', body, '', 'bom-review-row');
        record.id = tr.id + '-record';
        toggle.setAttribute('aria-controls', record.id);
        const showRecord = open => {
          record.hidden = !open;
          toggle.setAttribute('aria-expanded', String(open));
        };
        toggle.onclick = () => showRecord(record.hidden);
        const selected = location.hash.slice(1) === encodeURIComponent(row.key);
        if (selected && target === closed) closed.open = true;
        showRecord(selected);
        if (selected) requestAnimationFrame(() => tr.scrollIntoView({ block: 'start' }));
        const d = put('td', record);
        d.colSpan = 3;
        for (const doc of row.documents || []) link(d, doc.title, doc.url);
        put('p', d, row.evidence);
        if (row.comparison?.rows?.length) {
          const records = table(d, row.comparison.columns);
          const comparison = records.closest('table');
          comparison.classList.add('shop-comparison');
          comparison.setAttribute('aria-label', row.part);
          const scroller = comparison.parentElement;
          scroller.tabIndex = 0;
          scroller.setAttribute('role','region');
          scroller.setAttribute('aria-label',row.part);
          for (const cells of row.comparison.rows) {
            const item = put('tr', records);
            for (const value of cells) put('td', item, value);
          }
        }
        if (row.url) link(d, row.key.startsWith('cad-assembly-')?'Open assembly step':'Source', row.url);
        if (row.recheck) {
          const saved=row.recheck, op=saved.operation;
          const name=id=>data.components?.find(part=>part.id===id)?.name || id;
          const info=table(d,['Saved motion','R'+saved.sourceRevision]);
          const relative=op.mode==='adjustment-travel';
          const context=relative ? [['Adjustment',op.axis],['Release offsets',op.releaseOffsetsMm.length ? op.releaseOffsetsMm.map(point=>point.join(', ')).join(' → ')+' mm' : 'Straight slide']] :
            [['Moving',op.moving.map(name).join(', ')],['World travel (X, Y, Z)',(op.waypointsMm || [op.offsetMm]).map(point=>point.join(', ')).join(' → ')+' mm']];
          if(op.removed?.length)context.push(['Already removed',op.removed.map(name).join(', ')],['Removal sequence',op.removalBasis]);
          context.forEach(([label,value])=>{const line=put('tr',info);put('th',line,label).scope='row';put('td',line,value);});
          const run=action(d,'Recheck this motion',async()=>{
            run.textContent='Checking motion…';
            try {
              const result=await api('recheck-motion',{revision:data.revision,task:row.key});
              await refresh();
              message(relative ? result.axis+' · '+result.stations.length+' station paths · '+result.status : result.name+' · '+result.status+' · '+result.distanceMm.toFixed(1)+' mm');
            } finally {run.textContent='Recheck this motion';}
          });
        }
        if (row.resolution) put('p', d, row.resolution);
        if (row.price) put('p', d, row.price.currency + ' ' + row.price.amount + ' · ' + row.price.terms);
        if(row.automatic)continue;
        if (row.key.startsWith('measurement-')) {
          const b = put('button', d, 'Enter measurement', 'btn');
          b.type = 'button';
          b.onclick = () => ProjectMeasurements.open(pid);
        } else {
          const n = field(d, 'Confirmation and source', 'text', row.resolution);
          let price;
          if (row.quote && !row.resolution) {
            const group = put('div', d, null, 'shop-grid'),
              amount = field(group, 'Quoted total', 'number', ''),
              currency = field(group, 'Currency', '', 'EUR', ['EUR', 'USD', 'GBP']),
              terms = field(group, 'Quote covers', '', 'Delivered incl. tax', [
                'Delivered incl. tax',
                'Delivered excl. tax',
                'Parts only',
              ]);
            amount.min = 0;
            amount.step = '.01';
            price = () => {
              if (!amount.value.trim()) throw Error('Enter the quoted price.');
              return { amount: +amount.value, currency: currency.value, terms: terms.value };
            };
          }
          action(d, row.resolution ? 'Reopen' : 'Record confirmation', async () => {
            if (!row.resolution && !n.value.trim()) throw Error('Enter the result and its source.');
            await api('resolve', {
              record: row.record,
              version: row.version,
              evidence: row.resolution ? '' : n.value.trim(),
              price: price?.(),
            });
            await refresh();
          });
        }
      }
    }
    // (12 Dec: the BOM is in Manufacturing) this page holds the engineering records only: the components and the materials to buy are All components'
  }
  // (11 Dec) The methods are data: the builder's own come from the server (manufacturing/methods.json: 3D printing, laser cutting, bending, CNC
  // milling, PCB), then the project's own (added here or by its agent); each draws the same two panels. (10 Dec, layout: the catalog shops are in
  // the BOM, with the bought parts.)
  let methodList=[],methodVersion=0,methods=[['all','All components']],methodsOff=new Set(),switching=Promise.resolve();
  const wantOff=new Map();          // (14 Dec) a method switched on its card, until saved: key -> {off}
  async function loadMethods(){setMethods(await api('methods'));}
  // (14 Dec) the methods as the server has them now (switched by the agent, log.py or another device): a newer version only, never over a switch's
  // save in flight -> whether they changed
  async function newerMethods(){
    const d=await api('methods');
    if(disposed || wantOff.size || d.version<=methodVersion)return false;
    setMethods(d);
    if(method && !methods.some(([k])=>k===method)){method='all';openMethod.set(pid,'all');selected='';sourcing=null;requestId++;}          // (the method open was removed: All components, drawn next)
    else if(sourcing)loadSources().catch(say);          // (14 Dec, the review) a switch changes the suppliers' warnings and which quotes compare: read again
    return true;
  }
  const methodOf=key=>methodList.find(m=>m.id===key);
  const ownMethod=key=>{const m=methodOf(key);return m?.own?m:null;};
  const labelOf=key=>(methods.find(([k])=>k===key)||[key,key])[1];
  let method=null, sourcing=null, selected='', currency='EUR', quantity=1, requestId=0;
  // (11 Dec) each component's real-life progress on its row: a chip, changed in place (component-progress.js keeps the records)
  const progress=pid && embedded ? import('./component-progress.js').catch(()=>null) : null;
  const progressToken=async()=>{ if(!writeToken && typeof token==='function')writeToken=await token(); return writeToken; };
  function showMethodParts(ids,name,describe,tools,kind=()=> 'made'){       // (11 Dec) the page's ONE list of the method's components: each row gets its details (and tools) here
    options.onComponents?.(ids,name,(item,id,button)=>{
      const text=describe?.(id) || '';
      if(button && text && !button.querySelector('.mfg-meta')){
        const label=button.textContent;button.textContent='';
        button.append(node('span',label,'mfg-name'),node('small',text,'mfg-meta'));button.title=label+' · '+text;
      }
      tools?.(item,id);
      const cell=item?.closest?.('tr')?.querySelector('.pg-cell') || item;          // (12 Dec) a row of the table: its chip in the Status cell, its tools in the last
      progress?.then(m=>{ if(m && !disposed && cell.isConnected && !cell.querySelector('.pg-status'))m.chip(m.progressStore(pid,progressToken),cell,[id],kind(id),cell===item?button?.nextSibling:null); });
    });
  }
  async function partsOf(process){                                     // a method's components and suppliers, from the server
    const query=new URLSearchParams({kit,rev,process,rear:options.rear||'frame',component:selected,currency,qty:quantity});
    const response=await fetch(base+'/suppliers?'+query,{signal:reads.signal});
    const result=await response.json();
    if(!response.ok)throw Error(result.error||'Could not load suppliers.');
    return result;
  }
  async function loadSources() {
    const id=++requestId,part=selected;
    const result=await partsOf(method);
    if(disposed || id!==requestId)return;
    sourcing=result;sourcing.forPart=part;          // (14 Dec) the component these prices are for: the list waits for them (render)
    render();
  }
  async function chooseMethod(value){
    method=value;openMethod.set(pid,value);selected='';sourcing=null;requestId++;
    render();if(method!=='printing' && method!=='all')await loadSources();          // (12 Dec: All components is the BOM, drawn by the page from its own model)
  }
  // (13 Dec) the methods always in view, as cards (mfg-table.js methodCards), All components first, each with how many components its list
  // shows; then Add a method
  function methodNav(){
    const nav=by('methods'),panel=processPanel();
    if(!nav || !globalThis.MfgTable)return;
    const a=document.activeElement,keep=a?.closest?.('.mfg-makers,.mfg-method-gear')&&nav.contains(a)?a.getAttribute('aria-label')||a.textContent:null;          // (13 Dec: a maker's button, the method's settings icon had the focus: it keeps it)
    const list=MfgTable.methodCards(nav,methods.map(([key,name])=>({key,name,off:wantOff.has(key)?wantOff.get(key).off:methodsOff.has(key)})),method,key=>{
      // (12 Dec) a card drawn by a panel closed since (Manufacturing mounted again): the choice goes to the panel that replaces it, which opens on it
      if(disposed){openMethod.set(pid,key);return;}
      if(key!==method)chooseMethod(key).catch(say);
    },pid?switchMethod:null);
    makers(list);
    if(keep)requestAnimationFrame(()=>[...nav.querySelectorAll('.mfg-makers button,.mfg-method-gear')].find(b=>(b.getAttribute('aria-label')||b.textContent)===keep)?.focus({preventScroll:true}));
    if(panel){panel.setAttribute('role','tabpanel');panel.setAttribute('aria-labelledby','method-tab-'+method);}
    if(pid){                                                           // (11 Dec) a method of the project's own, in a dialog (the chat can add one too)
      const add=put('button',nav,null,'mfg-addmethod');add.type='button';add.title='Add a method: its name, what it makes, its machines or suppliers';
      add.setAttribute('aria-label','Add a method');          // (12 Dec: the add icon, as every Add, and its words: a bare '+' said nothing)
      add.innerHTML=UIKit.icon('add');put('span',add,'Add a method');
      add.onclick=()=>addMethod(add);
    }
    paintCounts();
  }
  // (14 Dec) a method's on-off switch, beside its card, all on by default: shown at once, saved at once (one save after another; changed meanwhile
  // by the agent or another device: read again, saved once more). The agent is told which are off (manufacturers.context) and switches them too.
  // (14 Dec) saved: an earlier switch's error line goes; 3D printing's also changed the project's printing (workshop.py: its beds' printer), read again
  function switchMethod(key,on){
    const mine={off:!on};wantOff.set(key,mine);MfgTable.methodOff(by('methods'),key,mine.off);
    switching=switching.then(async()=>{
      for(let n=0,failed=false;n<4 && wantOff.get(key) && methodsOff.has(key)!==wantOff.get(key).off;n++){
        const off=wantOff.get(key).off;
        try{setMethods(await api('methods',{version:methodVersion,[off?'off':'on']:key}));}
        catch(err){if(failed)throw err;failed=true;setMethods(await api('methods'));}
      }
      say();
      if(key==='printing')await refresh();
      else if(sourcing)await loadSources();          // (14 Dec, the review: Settings showed CNC's suppliers without 'This project excludes CNC milling.' after the switch)
    }).catch(say).finally(()=>{
      if(wantOff.get(key)!==mine)return;          // (clicked again since: that save shows the end)
      wantOff.delete(key);if(!disposed)MfgTable.methodOff(by('methods'),key,methodsOff.has(key));
    });
  }
  // each card's count: the rows its list shows (the page counts them: options.countOf), from each method's components: 3D printing's from the print
  // plan, a builder's method's from the suppliers' choices (the same parts its list shows), a project's own method's from its own list
  let methodIds={};
  async function loadCounts(){
    const ids={printing:(data?.rows || []).filter(isPrintPart).map(r=>r.id)},builder=methodList.filter(m=>!m.own && m.id!=='printing'),own=methodList.filter(m=>m.own);
    try{
      const [chosen,...mine]=await Promise.all([builder.length?api('choices'):null,...own.map(m=>partsOf(m.id).catch(()=>null))]);
      for(const m of builder)ids[m.id]=chosen?.methods?.[m.id]?.parts || [];
      own.forEach((m,i)=>{ids[m.id]=(mine[i]?.parts || []).map(p=>p.id);});
    }catch{ /* the counts stay as they were */ }
    if(disposed)return;
    methodIds=ids;paintCounts();
  }
  function paintCounts(){
    const nav=by('methods');if(!nav || !options.countOf || !globalThis.MfgTable)return;
    for(const [key] of methods){const n=key==='all' || methodIds[key]?options.countOf(key,key==='all'?null:methodIds[key]):null;if(n!=null)MfgTable.methodCount(nav,key,n);}
  }
  // (11 Dec) a method of the project's own: its name, what it makes, where it is made (the owner's machines or suppliers) and their names, the words
  // that find its components; then it is a tab like the others, with the same two panels
  function addMethod(origin,done){          // (14 Dec: done(id) once added: Settings > Workshop shows its tab)
    const {dialog,body}=sheet('Add a method',origin),form=put('form',body,null,'mfg-form');
    const name=field(form,'Name','text','');name.required=true;name.maxLength=60;name.placeholder='e.g. Waterjet cutting';
    const makes=field(form,'What it makes','text','');makes.maxLength=200;makes.placeholder='e.g. Flat parts cut from thick plate';
    const where=put('fieldset',form,null,'mfg-makes');put('legend',where,'Made on');
    const radios=[['machines','Your machines'],['suppliers','Suppliers']].map(([v,l],i)=>{const r=field(where,l,'radio',v);r.name='mfg-made-at';r.checked=i===1;return r;});
    const makers=field(form,'Its machines or suppliers','text','');makers.maxLength=400;makers.placeholder='Optional: names, comma separated';
    const match=field(form,'Components whose process mentions','text','');match.maxLength=200;match.placeholder='Optional: words, comma separated (default: its name)';
    put('p',form,'A component whose process mentions one of these words is listed under it.','shop-mini');
    const ok=put('button',put('div',form,null,'shop-tools'),'Add method','btn primary');ok.type='submit';
    const alert=body.querySelector('.mfg-dialog-error');
    form.onsubmit=async e=>{
      e.preventDefault();ok.disabled=true;alert.hidden=true;
      try{
        const before=new Set(methodList.map(m=>m.id));
        await api('methods',{version:methodVersion,add:{name:name.value,makes:makes.value,madeAt:radios.find(r=>r.checked).value,match:match.value,makers:makers.value}});
        await loadMethods();
        const added=methodList.find(m=>!before.has(m.id));
        dialog.close();
        await chooseMethod(added?added.id:method);if(done)done(added?.id);
        if(added)by('methods')?.querySelector('#method-tab-'+CSS.escape(added.id))?.focus({preventScroll:true});
      }catch(err){alert.textContent=err.message;alert.hidden=false;ok.disabled=false;}
    };
    name.focus();
  }
  // (12 Dec: the BOM view merged into Manufacturing) All components is the bill of materials: every component, made or bought, in
  // the page's table with its price, subtotals and the unit's total (review8.js, mfg-table.js); no printer or supplier line
  function allMethods(){
    panels('all');
    by('workspace')?.replaceChildren();
    options.onBom?.();
  }
  function sourcingPanel(root){
    if(ownMethod(method))return ownPanel(root);                       // (11 Dec) a project's own method: its machines or suppliers
    panels(method);
    const label=labelOf(method);
    const parts=sourcing?.parts || (data.rows || []).filter(row=>row.method===method),partOf=new Map(parts.map(p=>[p.id,p]));
    showMethodParts(parts.map(p=>p.id),label,id=>{
      const p=partOf.get(id);
      return p?[p.material || p.specified,p.thicknessMm?p.thicknessMm+' mm':'',p.operations].filter(Boolean).join(' · '):'';
    },(item,id)=>{                                                     // (11 Dec) a row's price tag: the suppliers show that component's prices and quotes (13 Dec: in their pop-up)
      const p=partOf.get(id);if(!p || !sourcing)return;
      // (14 Dec: the cart opened the supplier's settings, not a page to buy) its Buy page; comparing the suppliers' prices for it (their quotes,
      // their pop-up) is one click there
      const compare=b=>{const on=selected!==id;selected=on?id:'';if(on)openSheet(b);loadSources().catch(say);};
      tool(item,'Buy '+p.name,'cart',b=>buyPage(b,[id],{compare:()=>compare(b)}).catch(say)).setAttribute('aria-pressed',String(selected===id));
    });
    if(!root)return;
    const own=sourcing?.ownProviders || [];
    madeHead(root,'Suppliers',sourcing?sourcing.providers.length+own.length:null,[['Add a supplier','add',b=>addSupplier(b),'Add']]);          // (11 Dec: one button; Add puts the chip and 'I would like to add a supplier: ' in the chat, nothing more)
    if(!sourcing){put('p',root,'Loading…');return;}
    const dest=sourcing.destination;
    // (10 Dec, layout) the project's delivery destination: one line, edited in a small dialog; the suppliers and quotes below follow it
    destinationLine(root,sourcing,'Suppliers, delivery and quotes below are for this destination.');          // (its pencil: Settings > Delivery; a save draws Manufacturing again)
    choiceLine(root);
    if(method==='pcb')pcbLines(root);                                  // (11 Dec) a board's rules and what an order needs, from the suppliers' own pages
    else{
    const policy=sourcing.policy,rules=put('p',root,null,'mfg-line mfg-rules'),ruleText=put('span',rules);          // (11 Dec) the fabrication rules: one line, changed in a dialog
    put('small',ruleText,'Fabrication rules');          // (14 Dec: CNC milling is its card's switch, the one place for it: no CNC words here)
    put('strong',ruleText,policy.editable?(policy.finishBores?'Reamed, bored or ground holes allowed':'No reamed, bored or ground holes')
      :'Stock parts, profile cutting, bending · no finish-machined holes');
    if(policy.source)rules.title=policy.source;
    if(policy.editable)tool(rules,'Change the fabrication rules','edit',b=>rulesDialog(policy,b));
    }
    for(const issue of sourcing.policyIssues)put('p',root,issue,'shop-warning');
    if(selected){                                                      // the prices of the component whose tag is pressed in the list: its quantity, the currency
      const p=sourcing.parts.find(p=>p.id===selected),line=put('p',root,null,'mfg-line mfg-priced'),lab=put('span',line);
      put('small',lab,'Prices for');put('strong',lab,p?.name || selected);
      tool(line,'Prices for no single component','close',()=>{selected='';loadSources().catch(say);});
      const filters=put('div',root,null,'shop-grid mfg-filters');
      const q=field(filters,'Quantity','number',quantity);q.min=1;q.max=100000;
      q.onchange=()=>{if(q.reportValidity()){quantity=Number(q.value);loadSources().catch(say);}};
      const c=field(filters,'Currency','',currency,['EUR','USD','CAD','GBP','CHF']);c.onchange=()=>{currency=c.value;loadSources().catch(say);};
      if(p)put('p',root,[p.material,p.thicknessMm?p.thicknessMm+' mm':'',p.operations,p.finish,p.tolerance].filter(Boolean).join(' · '),'shop-mini');
      if(p?.finishedBores?.length){
        const body=table(root,['Hole','Finish','Limits (mm)']);
        for(const bore of p.finishedBores){
          const row=put('tr',body);put('th',row,bore.feature).scope='row';
          put('td',row,bore.operation);put('td',row,bore.minimumMm+' – '+bore.maximumMm);
        }
      }
    }
    // (14 Dec) a price tag just pressed: the list waits for that component's prices; the last list drawn and then replaced moved its rows under the pointer
    if(selected && sourcing.forPart!==selected){put('p',root,'Loading prices…','shop-mini');return;}
    if(!dest.country){put('p',root,'Set a destination to find suppliers.');return;}
    if(!sourcing.providers.length && !own.length)put('p',root,'No matching supplier for this destination, buyer and process. Add one, or ask the chat to find one.','shop-mini');
    else{
      const list=put('div',root,null,'mfg-choices sourcing-list'),chosen=sourcing.choice?.provider || '';
      list.setAttribute('role','radiogroup');list.setAttribute('aria-label','The '+label.toLowerCase()+' supplier of this project');
      const choice=(shop,text,open)=>{                                 // a supplier: checked = the one this project uses for this method; the arrow opens its dialog
        const row=put('div',list,null,'mfg-choice'),lab=put('label',row),radio=put('input',lab),words=put('span',lab);
        Object.assign(radio,{type:'radio',name:'mfg-supplier',value:shop.id,checked:shop.id===chosen});
        radio.onchange=()=>{if(radio.checked)pickSupplier(shop.id).catch(e=>{say(e);loadSources().catch(say);});};
        put('strong',words,shop.name);put('small',words,text);
        row.dataset.provider=shop.id;tool(row,shop.name+': '+open,'open',b=>shop.own?ownDialog(shop,b):supplierDialog(shop,b));
      };
      for(const shop of sourcing.providers){
        const q=Number.isFinite(shop.quote?.amount)?shop.quote:null;
        choice(shop,[shop.buyer.label,selected?[shop.stock,q?currency+' '+q.amount.toFixed(2):'No quote',q?(shop.comparable?'Delivered · confirmed':'Unconfirmed / expired'):'',
          sourcing.lowest?.includes(shop.id)?'Lowest comparable total':''].filter(Boolean).join(' · '):shop.delivery].filter(Boolean).join(' · '),'design rules, documents'+(selected?' and quote':''));
      }
      for(const shop of own)choice({...shop,own:true},['Added by you · design rules not checked',shop.note].filter(Boolean).join(' · '),'website and note');
    }
    const excluded=sourcing.excludedProviders || [];
    if(excluded.length){
      const drawer=details(root,'Unavailable for this buyer · '+excluded.length);
      for(const shop of excluded)Object.assign(link(put('p',drawer),shop.name+' · '+shop.buyer.label,shop.buyer.url),{target:'_blank',rel:'noopener noreferrer'});
    }
  }
  async function pickSupplier(id){                                     // (11 Dec) the supplier this project uses for this method, kept with the project: picking one is 'I pick'
    await api('supplier-choice',{process:method,mode:'owner',provider:id,version:sourcing.choice?.version || 0});
    try{await loadSources();}
    finally{document.dispatchEvent(new Event('supplier-choice-saved'));}          // (the BOM's 'Made by' follows; 12 Dec: once this list is drawn again, so the BOM's reads never delay it)
  }
  // (11 Dec 22:10) who picks this method's supplier: 'Agent decides' (the default: the agent's pick with its one-line reason, a ranking of the
  // installed suppliers by the project's aims until the agent has picked) or 'I pick' (the radio below). The pick feeds the BOM and the order list.
  function choiceLine(root){
    const c=sourcing.choice || {},line=put('div',root,null,'mfg-line mfg-who'),words=put('span',line);
    put('small',words,c.mode==='owner'?'Your pick':'Agent decides');
    put('strong',words,c.name || (c.by==='none'?'No supplier yet':'—'));
    const why=put('small',words,c.mode==='owner'?'Picked by you: the BOM and the order list use it':c.reason || '','mfg-why');
    if(c.by==='ranking' && c.mode!=='owner')why.title='Ranked from the delivery country, the method\'s stock and your aims until the agent picks';
    const seg=put('div',line,null,'mfg-mode');seg.setAttribute('role','group');seg.setAttribute('aria-label','Who picks the supplier');
    for(const [mode,text] of [['agent','Agent decides'],['owner','I pick']]){
      const b=put('button',seg,text);b.type='button';b.dataset.mode=mode;b.setAttribute('aria-pressed',String((c.mode || 'agent')===mode));
      b.onclick=async()=>{
        if((c.mode || 'agent')===mode)return;
        if(mode==='owner' && !c.provider){say(Error('Pick a supplier in the list.'));return;}
        try{await api('supplier-choice',mode==='agent'?{process:method,mode,version:c.version || 0}:{process:method,mode,provider:c.provider,version:c.version || 0});try{await loadSources();}finally{document.dispatchEvent(new Event('supplier-choice-saved'));}}
        catch(e){say(e);loadSources().catch(say);}
      };
    }
  }
  // (11 Dec) PCB: the board rules (layers, minimum trace and space, drill sizes, finishes) and what an order needs (Gerber files, the drill file, for
  // assembly a BOM and a pick-and-place file), from the suppliers' own published pages: one line each here, the suppliers side by side in a dialog
  const mmText=v=>String(+(+v).toFixed(3))+' mm';
  function pcbSummary(p){
    return [p.layers[0]===p.layers[1]?p.layers[0]+' layers':p.layers[0]+'–'+p.layers[1]+' layers',
      p.minSpaceMm===p.minTraceMm?mmText(p.minTraceMm)+' trace and space':mmText(p.minTraceMm)+' trace, '+mmText(p.minSpaceMm)+' space',
      'drills '+p.drillMm[0]+'–'+mmText(p.drillMm[1]),p.finishes.length+' finishes'].join(' · ');
  }
  function orderSummary(files){
    const short=f=>f.file.split(/[(:]/)[0].trim(),bare=files.filter(f=>!f.assembly).map(short),asm=files.filter(f=>f.assembly).map(short);
    return [bare.join(' · '),asm.length?'for assembly: '+asm.join(', '):''].filter(Boolean).join(' · ');
  }
  function pcbLines(root){                                             // the picked supplier's (else the first that delivers here, else the first listed)
    const all=sourcing.pcbSuppliers || [],here=new Set((sourcing.providers || []).map(s=>s.id));
    const chosen=all.find(s=>s.id===sourcing.choice?.provider) || all.find(s=>here.has(s.id)) || all[0];
    const away=chosen && !here.has(chosen.id)?' · delivery here not listed':'';
    const rules=put('p',root,null,'mfg-line mfg-pcb'),a=put('span',rules);
    put('small',a,'PCB rules');put('strong',a,chosen?chosen.name+' · '+pcbSummary(chosen.pcb)+away:'No PCB supplier listed yet');
    if(all.length)tool(rules,'The PCB rules of each supplier, with their sources','open',b=>pcbDialog(all,b));
    const order=put('p',root,null,'mfg-line mfg-pcb'),o=put('span',order);
    put('small',o,'An order needs');put('strong',o,chosen?orderSummary(chosen.orderFiles):'No PCB supplier listed yet');
    if(all.length)tool(order,'What a PCB order needs at each supplier, with their sources','open',b=>pcbDialog(all,b));
  }
  function pcbTables(body,shops){                                       // the suppliers side by side: each fact from its own page, with the date it was read
    put('h4',body,'PCB rules');
    const t=put('table',put('div',body,null,'shop-scroll'),null,'pcb-rules'),hr=put('tr',put('thead',t));
    put('th',hr,'').scope='col';for(const s of shops)put('th',hr,s.name).scope='col';
    const tb=put('tbody',t),line=(label,fn)=>{const r=put('tr',tb);put('th',r,label).scope='row';for(const s of shops)put('td',r,fn(s.pcb,s));};
    line('Layers',p=>p.layers[0]+'–'+p.layers[1]);
    line('Minimum trace',p=>mmText(p.minTraceMm));line('Minimum space',p=>mmText(p.minSpaceMm));
    line('Drill sizes',p=>p.drillMm[0]+'–'+mmText(p.drillMm[1]));
    line('Board thickness',p=>p.thicknessMm?p.thicknessMm[0]+'–'+mmText(p.thicknessMm[1]):'—');
    line('Material',(p,s)=>(s.listed || []).join(', '));
    line('Finishes',p=>p.finishes.join(', '));
    const src=put('tr',tb);put('th',src,'Source').scope='row';
    for(const s of shops)Object.assign(put('a',put('td',src),'Capabilities · read '+s.pcb.reviewed),{href:s.pcb.url,target:'_blank',rel:'noopener noreferrer'});
    for(const s of shops)if(s.pcb.note)put('p',body,s.name+' · '+s.pcb.note,'shop-mini');
    put('h4',body,'What an order needs');
    for(const s of shops){
      if(shops.length>1)put('p',body,s.name).className='pcb-shop';
      const ul=put('ul',body,null,'pcb-files');
      for(const f of s.orderFiles){
        const li=put('li',ul);li.append((f.assembly?'For assembly: ':'')+f.file+' · ');
        Object.assign(put('a',li,'source, read '+f.reviewed),{href:f.url,target:'_blank',rel:'noopener noreferrer'});
      }
    }
  }
  function pcbDialog(shops,origin){const {body}=sheet('PCB rules',origin,'wide');pcbTables(body,shops);}
  // (11 Dec) a project's own method: its components above, below the machines or suppliers it named (pick one, add one, ask the chat), what it makes
  function setMethods(d){methodList=d.methods;methodVersion=d.version;methods=[['all','All components'],...methodList.map(m=>[m.id,m.name])];methodsOff=new Set(d.off||[]);}
  function ownPanel(root){
    const m=ownMethod(method),word=m.madeAt==='machines'?'machine':'supplier';
    panels(method);
    const parts=sourcing?.parts || [],partOf=new Map(parts.map(p=>[p.id,p]));
    showMethodParts(parts.map(p=>p.id),m.name,id=>{const p=partOf.get(id);return p?[p.material,p.operations].filter(Boolean).join(' · '):'';});
    const makers=m.makers || [];
    if(!root)return;
    madeHead(root,m.madeAt==='machines'?'Machines':'Suppliers',makers.length,[['Add a '+word,'add',b=>m.madeAt==='machines'?addMaker(m,b):addSupplier(b),'Add'],['About '+m.name+': what it makes, remove it','gear',b=>methodDialog(m,b)]]);
    if(!sourcing){put('p',root,'Loading…');return;}
    if(m.makes){const l=put('p',root,null,'mfg-line'),s=put('span',l);put('small',s,'Makes');put('strong',s,m.makes);}
    if(m.madeAt==='suppliers')destinationLine(root,sourcing,'The suppliers below are for this destination.');
    if(!makers.length){put('p',root,'No '+word+' yet. Add one, or ask the chat to find one.','shop-mini');return;}
    const list=put('div',root,null,'mfg-choices sourcing-list'),chosen=sourcing.choice?.provider || '';
    list.setAttribute('role','radiogroup');list.setAttribute('aria-label','The '+word+' this project uses for '+m.name.toLowerCase());
    for(const k of makers){
      const row=put('div',list,null,'mfg-choice'),lab=put('label',row),radio=put('input',lab),words=put('span',lab);
      Object.assign(radio,{type:'radio',name:'mfg-supplier',value:k.id,checked:k.id===chosen});
      radio.onchange=()=>{if(radio.checked)pickSupplier(k.id).catch(e=>{say(e);loadSources().catch(say);});};
      let site='';try{site=k.url?new URL(k.url).hostname:'';}catch{}
      put('strong',words,k.name);put('small',words,[site,k.note].filter(Boolean).join(' · ') || 'Added by you');
      row.dataset.provider=k.id;tool(row,k.name+': its note, remove it','open',b=>makerDialog(m,k,b));
    }
  }
  function addMaker(m,origin){
    const word=m.madeAt==='machines'?'machine':'supplier',{dialog,body}=sheet('Add a '+word+' · '+m.name,origin),form=put('form',body,null,'mfg-form');
    const name=field(form,'Name','text','');name.required=true;name.maxLength=80;
    const url=field(form,'Website','url','');url.placeholder='Optional: https://';
    const note=field(form,'Note','text','');note.maxLength=300;note.placeholder=m.madeAt==='machines'?'Optional: where it is, what it takes':'Optional: pick-up, contact, lead time';
    const ok=put('button',put('div',form,null,'shop-tools'),'Add '+word,'btn primary');ok.type='submit';
    const alert=body.querySelector('.mfg-dialog-error');
    form.onsubmit=async e=>{
      e.preventDefault();ok.disabled=true;alert.hidden=true;
      try{setMethods(await api('methods',{version:methodVersion,method:m.id,addMaker:{name:name.value,url:url.value.trim(),note:note.value}}));await loadSources();dialog.close();}
      catch(err){alert.textContent=err.message;alert.hidden=false;ok.disabled=false;}
    };
    name.focus();
  }
  function makerDialog(m,k,origin){
    const {dialog,body}=sheet(k.name,origin);
    if(k.url){const site=put('p',body);Object.assign(put('a',site,k.url),{href:k.url,target:'_blank',rel:'noopener noreferrer'});}
    put('p',body,(m.madeAt==='machines'?'Machine':'Supplier')+' for '+m.name.toLowerCase()+' · added by you','shop-mini');
    if(k.note)put('p',body,k.note);
    action(put('div',body,null,'shop-tools'),'Remove it',async()=>{
      setMethods(await api('methods',{version:methodVersion,method:m.id,removeMaker:k.id}));await loadSources();dialog.close();
    });
  }
  function methodDialog(m,origin){
    const {dialog,body}=sheet(m.name,origin);
    if(m.makes)put('p',body,'Makes · '+m.makes);
    put('p',body,'Made on · '+(m.madeAt==='machines'?'your machines':'suppliers'),'shop-mini');
    put('p',body,'Its components · those whose process mentions '+(m.match || []).join(', '),'shop-mini');
    put('p',body,'Added for this project: the chat can add machines, suppliers or another method too.','shop-mini');
    action(put('div',body,null,'shop-tools'),'Remove this method',async()=>{
      setMethods(await api('methods',{version:methodVersion,remove:m.id}));dialog.close();
      await chooseMethod('all');by('methods')?.querySelector('#method-tab-all')?.focus({preventScroll:true});
    });
  }
  // (14 Dec: never two toggles for one thing in different places) no CNC milling checkbox: its card's switch is the one place for it (the
  // save sends no milling, so a switch the agent changed meanwhile stays)
  function rulesDialog(policy,origin){
    const {dialog,body}=sheet('Fabrication rules',origin);
    put('p',body,'What this project\'s parts may need from a supplier. The suppliers\' checks and quotes follow it.','shop-mini');
    const finishing=field(body,'Ream, bore or grind holes','checkbox',policy.finishBores);
    action(put('div',body,null,'shop-tools'),'Save rules',async()=>{
      await api('fabrication-policy',{version:policy.version,finishBores:finishing.checked});
      await loadSources();dialog.close();
    },true);
    finishing.focus();
  }
  function supplierDialog(shop,origin){                               // a supplier's note, buyer terms, design rules checked on these parts, its documents and (one component chosen) its quote
    const {dialog,body}=sheet(shop.name,origin,'wide');
    put('p',body,shop.note);
    const buyer=put('p',body,null,'shop-mini');buyer.append('Buyer · ');
    if(shop.buyer.url)Object.assign(put('a',buyer,shop.buyer.label),{href:shop.buyer.url,target:'_blank',rel:'noopener noreferrer'});else buyer.append(shop.buyer.label);
    put('p',body,'Delivery · '+shop.delivery,'shop-mini');
    if(shop.listed.length)put('p',body,'Documented stock · '+shop.listed.join(', '),'shop-mini');
    for(const flag of (shop.flags||[]).filter(f=>f.level==='warn'))put('p',body,flag.text,'shop-warning');
    if(shop.pcb)pcbTables(body,[shop]);                                // (11 Dec) a PCB supplier: its board rules and what an order needs
    else{
    put('h4',body,'Design rules');
    const rows=table(body,['Check','Result']);rows.closest('table').classList.add('sourcing-rules');
    for(const r of shop.rules){
      const row=put('tr',rows);Object.assign(link(put('td',row),r.description,r.url),{target:'_blank',rel:'noopener noreferrer'});
      put('td',row,r.valueMm==null?r.state:r.state+' · '+r.valueMm+' mm / '+r.limitMm+' mm');
    }
    }
    const refs=details(body,'Source documents');
    for(const [key,ref] of Object.entries(shop.sources)){
      const row=put('div',refs,null,'shop-tools');Object.assign(link(row,key+' · '+ref.reviewed,ref.url),{target:'_blank',rel:'noopener noreferrer'});
      const saved=base+'/guide?'+new URLSearchParams({provider:shop.id,source:key});
      const showSaved=()=>{
        Object.assign(link(row,'Read',saved),{target:'_blank',rel:'noopener'});
        link(row,'Download original',saved+'&original=1').download='';
      };
      if(ref.archived)showSaved();
      else{
        const button=action(row,'Save guide',async()=>{
          await api('guide',{provider:shop.id,source:key});
          ref.archived=true;
          button.remove();
          showSaved();
        });
      }
    }
    if(selected){quoteForm(body,shop,dialog);orderForm(body,shop,dialog);}
    else put('p',body,'To record this supplier\'s quote, press a component\'s price tag in the list.','shop-mini');
  }
  // (14 Dec) Buy: ONE page for the components to buy (the BOM's rows: review8.js bomModel): by shop or supplier, each line's quantity, its part
  // number, its price, its page to open (a part a supplier makes: its drawing files to send too); the shop's list to copy; its order recorded
  const toBuy=r=>r && r.kind!=='owned' && !['printing','workshop','owned','included'].includes(r.method);
  async function buyPage(origin,ids,{compare}={}){
    const model=await window.BoardViewer?.bom?.();
    if(!model)throw Error('The bill of materials is still loading: try again in a moment.');
    const rows=(ids?.length?[...new Set(ids.map(id=>model.byId.get(id)).filter(Boolean))]:model.rows).filter(toBuy);
    const {dialog,body}=sheet('Buy',origin,'mfg-buy');
    if(!rows.length){put('p',body,'Nothing to buy here: printed, made in your workshop or already yours.','shop-mini');return;}
    const money=v=>v==null?'—':new Intl.NumberFormat(undefined,{style:'currency',currency:model.currency || 'EUR'}).format(v);
    const groups=new Map();
    for(const r of rows){const k=r.supplier?.name || '';if(!groups.has(k))groups.set(k,[]);groups.get(k).push(r);}
    const total=rows.reduce((s,r)=>s+(r.totalD || 0),0),unpriced=rows.filter(r=>r.totalD==null).length;
    put('p',body,[money(total)+(unpriced?' + '+unpriced+' without a price':''),model.note].filter(Boolean).join(' · '),'buy-total');
    for(const [name,list] of [...groups].sort((a,b)=>!a[0]-!b[0])){
      const sec=put('section',body,null,'buy-shop'),head=put('header',sec),site=list.find(r=>r.supplier?.url)?.supplier.url,h=put('h4',head);
      if(site)Object.assign(put('a',h,name || hostName(site)),{href:site,target:'_blank',rel:'noopener noreferrer'});else h.textContent=name || 'No shop yet';
      put('small',head,[[...new Set(list.map(r=>r.methodLabel))].join(', '),money(list.reduce((s,r)=>s+(r.totalD || 0),0))].filter(Boolean).join(' · '));
      const tb=put('tbody',put('table',sec,null,'buy-lines'));
      for(const r of list){
        const tr=put('tr',tb),what=put('td',tr);
        put('td',tr,'×'+r.qty,'buy-qty');tr.prepend(tr.lastChild);
        put('strong',what,r.name);
        const ref=r.maker?.mpn?[r.maker.name,r.maker.mpn].filter(Boolean).join(' '):r.spec || '';
        if(ref)put('small',what,ref);
        put('td',tr,money(r.totalD),'buy-price').title=r.price?.basis || 'No price recorded yet';
        const go=put('td',tr,null,'buy-go'),url=r.maker?.url || r.supplier?.url || '';
        for(const f of r.made?r.files || []:[])Object.assign(put('a',go,f.label),{href:f.href,...(f.download?{download:''}:{target:'_blank',rel:'noopener'})});
        if(url){const a=Object.assign(put('a',go,null,'buy-open'),{href:url,target:'_blank',rel:'noopener noreferrer',title:'Its page at '+hostName(url)});a.append(icon('open'),'Open');}
      }
      const tools=put('div',sec,null,'shop-tools');
      action(tools,'Copy the list',async()=>{
        await navigator.clipboard.writeText(list.map(r=>[r.qty+' ×',r.name,r.maker?.mpn || r.spec || '',r.maker?.url || r.supplier?.url || ''].filter(Boolean).join('  ')).join('\n'));
        put('small',tools,'Copied','shop-mini');
      });
      if(compare && list.some(r=>r.made))action(tools,'Compare suppliers',async()=>{dialog.close();compare();}).dataset.buy='compare';
      if(progress){
        const f=details(sec,'Record the order'),g=put('div',f,null,'shop-grid');
        const placed=field(g,'Order date','date',new Date(Date.now()-new Date().getTimezoneOffset()*6e4).toISOString().slice(0,10)),due=field(g,'Expected','date','');
        action(f,'Record the order',async()=>{
          const m=await progress;if(!m)throw Error('This page cannot record the order: set it from the component\'s status.');
          await m.record(m.progressStore(pid,progressToken),list.flatMap(r=>r.pgIds || r.ids),'ordered',{supplier:name || hostName(site || ''),orderDate:placed.value,expected:due.value});
          f.open=false;put('p',sec,'Recorded: ordered'+(name?' from '+name:'')+'.','shop-mini');
        },true);
      }
    }
  }
  const hostName=url=>{try{return new URL(url).hostname.replace(/^www\./,'');}catch{return '';}};
  function orderForm(root,shop,dialog){                                // (11 Dec) the order placed with this supplier: the component is ordered, with when it should arrive
    if(!progress)return;
    const f=details(root,'Record the order'),g=put('div',f,null,'shop-grid');
    const placed=field(g,'Order date','date',new Date(Date.now()-new Date().getTimezoneOffset()*6e4).toISOString().slice(0,10)),due=field(g,'Expected','date','');
    action(f,'Record the order',async()=>{
      const m=await progress;if(!m)throw Error('This page cannot record the order: set it from the component\'s status.');
      await m.record(m.progressStore(pid,progressToken),[selected],'ordered',{supplier:shop.name,orderDate:placed.value,expected:due.value});
      dialog?.close();
    },true);
  }
  // (11 Dec 22:10) Add supplier goes to the chat: its tag and the start of the message, for the user to go on writing; no form; the agent
  // researches the supplier on its own site and writes it into the user's local catalog (docs/CAD_PLAYBOOK.md, Suppliers)
  function addSupplier(origin){
    const own=ownMethod(method),label=method==='pcb'?'PCB':own?own.name:labelOf(method),dest=sourcing?.destination || {};
    const request=window.BoardWork?.request;
    if(typeof request!=='function'){say(Error('The chat is still opening on this page: try again in a moment.'));return;}
    const context=['method '+method+' ('+label+')','project '+(pid || 'the folding board'),dest.country?'delivery '+dest.country:'delivery not set'].join(' · ');
    const ask=()=>{if(request({kind:'add-supplier',title:'Add supplier',label,method,context,text:'I would like to add a supplier: '})===false)say(Error('The chat is sending a message: try again when it is done.'));};
    // (13 Dec) from the suppliers in Settings: it closes first, then the chat takes the rest of the message (after Settings gave the focus back)
    const open=sheetBody?.isConnected && window.BoardSettings?.dialog();
    if(open){open.addEventListener("close",ask,{once:true});open.close();}
    else{ask();origin?.blur();}
  }
  function ownDialog(shop,origin){
    const {dialog,body}=sheet(shop.name,origin);
    const site=put('p',body);Object.assign(put('a',site,shop.url),{href:shop.url,target:'_blank',rel:'noopener noreferrer'});
    put('p',body,'Makes · '+shop.processes.map(k=>Object.fromEntries(methods)[k]).join(', '),'shop-mini');
    if(shop.note)put('p',body,shop.note);
    put('p',body,'Added by you: its design rules and delivery are not checked here.','shop-mini');
    action(put('div',body,null,'shop-tools'),'Remove this supplier',async()=>{
      await api('supplier-own',{version:sourcing.ownVersion || 0,remove:shop.id});
      await loadSources();dialog.close();
    });
  }
  function quoteForm(root,shop,dialog){
    const f=details(root,'Record quote'),g=put('div',f,null,'shop-grid'),old=shop.quote||{};
    const amount=field(g,'Total ('+currency+')','number',old.amount),kind=field(g,'Quote type','',old.kind||'estimate',[['estimate','Estimate'],['firm','Firm quote']]);
    amount.min=.01;amount.step='any';
    const expires=field(g,'Valid through','date',old.validUntil),evidence=field(g,'Supplier quote reference','text',old.evidence);
    const exact=field(f,'Matches drawing, stock, finish and all operations','checkbox',old.exact);
    const named=!shop.buyer.sourceId ? field(f,'Supplier addressed this quote to the project buyer','checkbox',old.buyerConfirmed) : null;
    const landed=field(f,'Includes freight, taxes and duties to this postcode','checkbox',old.landed);
    action(f,'Save quote',async()=>{
      if(!writeToken && typeof token==='function')writeToken=await token();
      const qs=new URLSearchParams({kit,rev,rear:options.rear||'frame',process:method,component:selected,qty:quantity,currency});
      const res=await fetch(base+'/supplier-quote?'+qs,{method:'POST',headers:{'X-Project-Token':writeToken,'Content-Type':'application/json'},
        body:JSON.stringify({provider:shop.id,scope:sourcing.scope,version:shop.quoteVersion,amount:Number(amount.value),kind:kind.value,validUntil:expires.value,evidence:evidence.value,exact:exact.checked,landed:landed.checked,buyerConfirmed:!!named?.checked})});
      const result=await res.json();if(!res.ok)throw Error(result.error||'Could not save quote.');await loadSources();dialog?.close();
    },true);
  }
  const measurementSaved = () => refresh().catch(say);
  if (mode === 'bom') document.addEventListener('measurement-saved', measurementSaved);
  function render() {
    if (disposed) return;          // (a closed panel never draws again: the page holds the panel that replaced it)
    const root = by('workspace');
    if (mode === 'settings') { const back = holdFocus(root); root.replaceChildren(); settings(root); back(); }
    else if (mode === 'bom') { root.replaceChildren(); bom(root); }
    else {          // (13 Dec) the cards with who makes the chosen one, the method's list; its printers or suppliers' pop-up while it is open
      if (machinePage) { machinePage.update(); return; }          // (13 Dec: a printer's own page is open: it draws the plan as it is now)
      methodNav();
      const sheetRoot = made();
      if(method==='printing')printing(sheetRoot);
      else if(method==='all')allMethods();
      else sourcingPanel(sheetRoot);
      printSide();
    }
  }
  // (14 Dec) printing starts from the components, not from the printer: the dock's right quarter: the printer and Print
  // for the components selected (in the list or the 3D view, ⇧ or ⌘ for several): workshop.py change: print puts them, and only them, on its
  // beds (oriented and packed by code: print_beds), then its page opens on them. No printer: no quarter (the suppliers' way stays)
  let printAside = null;
  const printable = () => { const known = new Set((data?.rows || []).map(r => r.id)); return (window.BoardViewer?.selection?.() || []).filter(id => known.has(id)); };
  function printSide() {
    const dockEl = document.getElementById('mfg-dock'), scroll = dockEl?.querySelector('.mfg-scroll');
    if (!dockEl || !scroll || disposed || !pid || mode === 'settings' || mode === 'bom') return;
    // (14 Dec: drawn at the mount, before the plan comes: the table is laid out once at its width; drawn later, its rows moved under a click)
    const p = data ? (data.printers || []).find(x => x.id === data.printer) || (data.printers || [])[0] : null;
    dockEl.classList.add('mfg-has-print');          // (14 Dec: the page's markup has it already: its quarter is there from the start)
    if (!printAside) {
      printAside = document.getElementById('mfg-printside') || node('aside', null, 'mfg-printside'); printAside.replaceChildren(); printAside.setAttribute('aria-label', 'Print or buy the selected components');
      const go = node('button', null, 'btn primary mm-step'); go.type = 'button'; go.append(icon('printer'), 'Print');
      const buy = node('button', null, 'btn mm-step mps-buy'); buy.type = 'button'; buy.append(icon('cart'), 'Buy');
      printAside.append(node('div', null, 'mps-printer'), node('p', null, 'mps-count'), go, buy);
      go.onclick = () => printSelected(go).catch(say);
      buy.onclick = () => buyPage(buy, window.BoardViewer?.selection?.() || []).catch(say);          // (nothing selected: everything to buy)
      if (!printSide.listening) {
        printSide.listening = true;
        const sync = () => requestAnimationFrame(() => { if (!disposed && printAside) printSide(); });
        for (const type of ['pointerup', 'keyup']) document.addEventListener(type, sync, { capture: true, signal: ui.signal });
      }
    }
    if (!printAside.isConnected) scroll.after(printAside);
    // (14 Dec) nothing until a component is selected; then how many, Print for the printable ones (a printer in the workshop), Buy for those to buy
    const [who, count, go, buy] = printAside.children, sel = window.BoardViewer?.selection?.() || [], n = printable().length;
    if (!bomCache && !bomAsked) { bomAsked = true; window.BoardViewer?.bom?.()?.then(m => { bomCache = m; if (!disposed && printAside) printSide(); }).catch(() => {}); }
    const buyable = sel.filter(id => toBuy(bomCache?.byId?.get(id))).length;
    // (14 Dec) the printer read every 5 s: while it prints, which bed and how far, even with nothing selected, and no Print
    // (the server refuses a start on a busy printer anyway: dispatch_print); a click on it opens its page
    if (p && !printPoll) {
      readStatus(p.id).then(() => { if (!disposed && printAside) printSide(); }).catch(() => {});
      printPoll = setInterval(() => { if (!document.hidden && !disposed && printAside) readStatus(p.id).then(() => printSide()).catch(() => {}); }, 5000);
    }
    const st = p ? printerStatus.get(p.id) : null, state = String(st?.state || '').toLowerCase(), busy = !!st?.connected && /^(printing|paused|pausing)$/.test(state);
    const job = busy ? (data?.jobs || []).find(j => 'oe-' + j.id + '.gcode' === st.file) : null, bedNo = job ? (data?.beds || []).findIndex(b => b.stamp === job.stamp) : -1;
    // (20 Dec: slicing needs no printer) choosing what to print, the printer's state shows only while it prints (its page says it once there is
    // something to print)
    const doing = !st ? '' : busy ? (state === 'printing' ? 'Printing' : 'Paused') + (job ? (bedNo >= 0 ? ' bed ' + (bedNo + 1) : ' a bed of this project') : ' a file from elsewhere') + ' · ' + Math.round(st.progress || 0) + ' %'
      : '';
    who.hidden = !(p && (n || busy));
    go.hidden = !(p && n) || busy;
    buy.hidden = !buyable; count.hidden = !sel.length;
    if (p && busy) printingCard(who, p, st, state, job, bedNo);
    else if (p) { who.__card = null; who.classList.remove('mps-card'); delete who.dataset.print; who.replaceChildren(icon('printer'), node('strong', p.name), node('small', doing)); }
    if (p) {
      who.dataset.state = busy ? 'busy' : st?.connected ? 'on' : 'off';
      who.title = 'Open ' + p.name + '\'s page';
      if (who.__card) { who.setAttribute('role', 'group'); who.setAttribute('aria-label', p.name + ': ' + who.__card.title.textContent); who.removeAttribute('tabindex'); }          // (its own buttons inside: Open printer is the keyboard's way in)
      else { who.setAttribute('role', 'button'); who.removeAttribute('aria-label'); who.tabIndex = 0; }
      who.onclick = () => { const now = (data?.printers || []).find(x => x.id === p.id); if (now) enterMachine(now).catch(say); };
      who.onkeydown = e => { if (e.key === 'Enter' || e.key === ' ') { e.preventDefault(); who.onclick(); } };
    }
    count.replaceChildren(node('b', String(sel.length)), sel.length === 1 ? ' component selected' : ' components selected');
    go.disabled = !n;
  }
  // (15 Dec: a bed number and 0 % did not show clearly that it prints) while the printer prints:
  // a small printer at work (its head going to and fro, the part growing on a bed that lowers with it, as a K2's does), what it prints and how far,
  // the time left and when it ends, Pause or Resume and Stop for a print of this project, and Open printer: the whole card opens its page.
  // Built once and then only updated (the 5 s read would restart the head's movement)
  function printingCard(who, p, st, state, job, bedNo) {
    let c = who.__card;
    if (!c) {
      c = who.__card = {};
      const ns = 'http://www.w3.org/2000/svg', mk = (tag, a) => { const e = document.createElementNS(ns, tag); for (const k in a) e.setAttribute(k, a[k]); return e; };
      const mini = mk('svg', { viewBox: '0 0 64 56', class: 'mps-mini', 'aria-hidden': 'true' }), head = mk('g', { class: 'mps-head' });          // (drawn at 48 × 42)
      head.append(mk('rect', { x: 27, y: 8, width: 10, height: 8, rx: 1 }), mk('path', { d: 'M30 16h4l-2 3.5z', class: 'mps-nozzle' }));
      c.part = mk('rect', { x: 23, y: 20, width: 18, height: 1, class: 'mps-part' });
      c.plate = mk('line', { x1: 11, x2: 53, y1: 21, y2: 21, class: 'mps-plate' });
      mini.append(mk('rect', { x: 2.5, y: 2.5, width: 59, height: 51, rx: 2, class: 'mps-frame' }), mk('line', { x1: 7, x2: 57, y1: 12, y2: 12, class: 'mps-rail' }), c.part, c.plate, head);
      c.title = node('strong'); c.what = node('span'); c.bar = node('div', null, 'mm-bar'); c.fill = node('i'); c.bar.append(c.fill);
      c.bar.setAttribute('role', 'progressbar'); c.bar.setAttribute('aria-valuemin', '0'); c.bar.setAttribute('aria-valuemax', '100'); c.bar.setAttribute('aria-label', 'Print progress');
      c.times = node('small');
      const iconBtn = (cls, label, name) => { const b = node('button', null, 'ib ' + cls); b.type = 'button'; b.title = label; b.setAttribute('aria-label', label); b.append(icon(name)); return b; };
      c.hold = iconBtn('mps-hold', 'Pause', 'pause'); c.stop = iconBtn('mps-stop', 'Stop the print', 'stop');
      const open = node('button', 'Open printer', 'mps-open'); open.type = 'button'; open.append(icon('next'));          // (a click anywhere on the card does the same)
      const what = node('div', null, 'mps-what'), acts = node('div', null, 'mps-acts');
      what.append(c.title, c.what); acts.append(c.hold, c.stop, open);
      who.replaceChildren(mini, what, c.bar, c.times, acts); who.classList.add('mps-card');
      const send = async (b, cmd) => {          // (the printer page's own commands: workshop.py printer_action)
        if (!c.job) return;
        c.hold.disabled = c.stop.disabled = true;
        try { await api('printer', { id: c.job.id, command: cmd }); }
        catch (e) { say(e); }
        finally { c.hold.disabled = c.stop.disabled = false; await readStatus(p.id).catch(() => {}); if (!disposed && printAside) printSide(); }
      };
      c.hold.onclick = e => { e.stopPropagation(); send(c.hold, c.hold.dataset.cmd); };
      c.stop.onclick = async e => { e.stopPropagation(); if (await ask('Stop this print?', 'Stop the print')) send(c.stop, 'cancel'); };
      for (const b of [c.hold, c.stop]) b.onkeydown = e => e.stopPropagation();          // (Enter on a button is the button's, not the card's)
    }
    const paused = state !== 'printing', pct = Math.max(0, Math.min(100, Math.round(st.progress || 0))), h = Math.max(1, 26 * pct / 100);
    c.job = job;
    who.dataset.print = paused ? 'paused' : 'printing';
    c.title.textContent = paused ? 'Paused' : 'Printing';
    c.what.textContent = (job ? (bedNo >= 0 ? 'bed ' + (bedNo + 1) : 'a bed of this project') : 'a file from elsewhere') + ' · ' + pct + ' %';          // (the printer's name: the card's title, its page's)
    c.fill.style.width = pct + '%'; c.bar.setAttribute('aria-valuenow', String(pct));
    c.times.textContent = UIKit.printTimes({ left: st.left, endsAt: st.endsAt });          // (the quarter is narrow: the layer is on the printer's page)
    c.times.hidden = !c.times.textContent;
    c.part.setAttribute('height', h.toFixed(1)); c.plate.setAttribute('y1', (20 + h).toFixed(1)); c.plate.setAttribute('y2', (20 + h).toFixed(1));
    c.hold.dataset.cmd = paused ? 'resume' : 'pause'; c.hold.replaceChildren(icon(paused ? 'play' : 'pause'));
    c.hold.title = paused ? 'Resume' : 'Pause'; c.hold.setAttribute('aria-label', c.hold.title);
    c.hold.hidden = c.stop.hidden = !job;          // (a file this project did not send: its own screen's)
  }
  let bomCache = null, bomAsked = false, printPoll = 0;          // (the BOM's rows: which selected components are to buy; the printer read every 5 s)
  document.addEventListener('supplier-choice-saved', () => { bomCache = null; bomAsked = false; }, { signal: ui.signal });
  async function printSelected(go) {
    const ids = printable(), p = (data.printers || []).find(x => x.id === data.printer) || (data.printers || [])[0];
    if (!ids.length || !p) return;
    go.disabled = true;
    try {
      await api('print', { components: ids, printer: p.id, version: data.version, partVersion: data.partVersion });
      await refresh();
      const now = (data.printers || []).find(x => x.id === p.id);
      if (now && !disposed) await enterMachine(now);
    } finally { go.disabled = !printable().length; }
  }
  async function refresh() {
    if (disposed) return;
    const id = ++version;
    const d = await api(mode === 'bom' ? 'tasks' : 'state');
    if (mode !== 'bom' && mode !== 'settings' && pid) await (methodList.length ? newerMethods().catch(() => false) : loadMethods());          // (11 Dec) the methods, from the server (14 Dec: switched since: as they are now)
    await cssReady;
    if (disposed || id !== version) return;
    // Older workshop servers accept a revision number but may ignore a release signature.
    // Resolve the release explicitly before exposing any of their controls.
    if (!rev && options.release && (d.release?.signature !== options.release.signature || d.release?.design !== options.release.design)) {
      rev = String(await options.resolveRevision());
      if (!disposed && id === version) return refresh();
      return;
    }
    data = d;
    if (embedded && pid && mode !== 'bom' && mode !== 'settings' && attached.project?.pid === pid && attached.project.panel !== ui && window.BoardSettings?.dialog()) {
      adopt();          // (13 Dec) mounted again while Settings shows its project's lists (a delivery saved there): this panel draws them, with what changed,
      setTimeout(() => document.getElementById('set-panel-workshop')?.__redraw?.());          // once it has drawn itself (below)
    }
    if (pid && d.revision != null) rev = String(d.revision);
    if (options.onState) options.onState(d, methodList);          // (12 Dec: the methods too, for the BOM's model)
    if (!embedded) by('crumb').textContent = pid
      ? (d.name || 'Project') + ' · revision ' + (d.revision || '—')
      : 'Workspace';
    if (mode === 'printing' && pid && embedded) loadCounts();          // (13 Dec: each method card's count)
    if(mode!=='settings' && mode!=='bom' && method===null){
      // (12 Dec) the method that was open before the panel was mounted again; else a project's one route; else All methods, the board's too (its
      // rows are only its printed parts; opening it on 3D printing came with unverified work of 6-8 Dec)
      const routes=new Set((data.rows || []).flatMap(row=>[row.method,row.prototype && row.selected?'printing':'']).filter(Boolean)),kept=openMethod.get(pid);
      method=methods.some(([k])=>k===kept)?kept:pid!=='folding-board' && routes.size===1?[...routes][0]:'all';
      if(pid)openMethod.set(pid,method);          // (the method open: the page shows its list while the panel mounts again, openedMethod)
      render();
      if(method!=='printing' && method!=='all')await loadSources();
    }else render();
    if(mode==='bom' && d.assemblyPending){
      let checked;
      do {
        checked=await api('assembly-tasks');
        if(disposed || id!==version)return;
      } while(checked.assemblyPending);
      const expanded=Array.from(by('workspace').querySelectorAll('tr[id] button[aria-expanded="true"]')).map(b=>b.closest('tr').id);
      data=checked;
      render();
      for(const rowId of expanded){
        const toggle=by('workspace').querySelector('#'+CSS.escape(rowId)+' button');
        if(toggle && toggle.getAttribute('aria-expanded')==='false')toggle.click();
      }
    }
  }
  if (!embedded) {
  by('title').textContent =
    mode === 'settings' ? 'Workshop settings' : mode === 'bom' ? 'Resolved records' : 'Manufacturing';          // (12 Dec: 'bom' is the engineering records' page; the BOM is Manufacturing's All components)
  if (!pid) {
    by('settings-link').hidden = true;
  } else {
    by('back').href =          // (10 Dec, layout: back to the project page, never the retired CAD history page)
      pid === 'folding-board'
        ? '/p/folding-board/'
        : '/p/' + pid + '/' + (rev ? '?rev=' + encodeURIComponent(rev) : '');
    by('back').textContent = '‹ Project';
    if (mode === 'bom' && pid === 'folding-board') {
      by('back').href = '/p/folding-board/#ws=manufacturing';          // (12 Dec: the BOM is in Manufacturing)
      by('back').textContent = '‹ Manufacturing';
    }
  }
  }
  printSide();          // (14 Dec: its Print and Buy quarter, drawn before the plan comes: the table is laid out once at its width)
  const ready = refresh();
  // (14 Dec) an open Manufacturing shows a switch the agent (its tool, log.py) or another device
  // changed within 5 s, without a reload: the methods read again while the page shows; a changed list or 3D printing's switch draws it all again
  let methodsReading = false;
  const methodsPoll = pid && mode !== 'bom' && mode !== 'settings' ? setInterval(async () => {
    if (disposed || document.hidden || wantOff.size || !data || !methodList.length || methodsReading) return;
    methodsReading = true;
    try {
      const ids = methodList.map(m => m.id).join(), printing = methodsOff.has('printing');
      if (!(await newerMethods())) return;
      if (ids !== methodList.map(m => m.id).join() || printing !== methodsOff.has('printing')) await refresh();
      else if (globalThis.MfgTable) for (const [k] of methods) MfgTable.methodOff(by('methods'), k, methodsOff.has(k));
    } catch { /* the next tick */ } finally { methodsReading = false; }
  }, 5000) : 0;
  return {
    ready,
    redraw() { if (data && !disposed) render(); },                    // (13 Dec) drawn again as it is (Settings > Workshop: its project's lists, by the panel that draws them now)
    focus(what) {                                                     // (13 Dec) Settings > Workshop asked again at a part of it (settings.js): that method's tab, that part
      options.focus = what; focused = false; shopTab = tabOf(what) || shopTab;
      if (data) render();
      return true;
    },
    counts: () => paintCounts(),          // (13 Dec: the page's model came: All components' card counts its lines)
    close() {
      disposed = true;
      reads.abort();
      ui.abort();
      clearTimeout(timer);
      printAside?.replaceChildren(); printAside = null; clearInterval(printPoll);          // (14 Dec: its Print and Buy go with it; the quarter stays, the table keeps its width)
      clearInterval(methodsPoll);
      if (statusTimer > 0) clearTimeout(statusTimer);
      // (13 Dec) Settings stays open (a delivery saved there mounts Manufacturing again): the panel that replaces this one draws its lists there (adopt)
      machinePage?.close();          // (13 Dec: a printer's page too: the page is as it was)
      document.removeEventListener('measurement-saved', measurementSaved);
    },
  };
}

if (document.getElementById('shop')) {
  try {
    document.documentElement.dataset.theme =
      localStorage.getItem('folding-board-theme') === 'dark' ? 'dark' : 'light';
  } catch {}
  window.addEventListener('storage', (e) => {
    if (e.key === 'folding-board-theme')
      document.documentElement.dataset.theme = e.newValue === 'dark' ? 'dark' : 'light';
  });
}

if (document.body.dataset.view && document.getElementById('shop')) {
  const params = new URLSearchParams(location.search);
  const exampleKits = (document.querySelector('[name=example-kits]')?.content || '').split(',').filter(k => k === 'mine' || k === 'public');          // (12 Dec: the example's edition)
  const exampleRear = document.querySelector('[name=example-rear]')?.content || '';
  mountWorkshop(document, {
    project: document.body.dataset.project, mode: document.body.dataset.view,
    token: document.querySelector('[name=project-token]').content, kits: exampleKits.length ? [['mine', 'Personal'], ['public', 'Public']].filter(([v]) => exampleKits.includes(v)) : undefined,
    kit: params.get('kit') === 'public' || (!params.get('kit') && exampleKits[0] === 'public') ? 'public' : 'mine', revision: params.get('rev'),
    rear: params.get('rear') === 'plain' || (!params.get('rear') && exampleRear === 'plain') ? 'plain' : 'frame',
  }).ready.catch(e => {
    const alert = document.getElementById('error');
    alert.hidden = false;
    alert.textContent = e.message;
  });
}
