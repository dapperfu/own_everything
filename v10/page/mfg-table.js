// (12 Dec) The BOM view merged into Manufacturing: a table rather than lists, with what each thing costs and the main columns of a traditional BOM,
// subtotals by group and the whole unit's total; clear to experienced CAD and manufacturing users and easy for new ones.
// Manufacturing's bill of materials: the model (the page's rows completed with the server's: each method's chosen supplier, the region a supplier
// ships from, a project's recorded prices and quotes, one currency), one table renderer for All components and for each method's components, the
// grouping (section, method, region) with subtotals and the unit total, and the workbook's model (bom_data.py, bom_xlsx.py: the Excel download).
// review8.js gives the rows (bomRows: the Design tree's sections and families, the board's order lines); workshop.js the methods and the plan.
// (13 Dec: a simpler, clearer Manufacturing tab) the table is the COMPONENTS dock's under
// the 3D view; the methods are cards on the left (methodCards here, so the page opened from a file draws its one card too), above the chosen method's
// overview: what it costs and when its suppliers deliver (delivery: their own words in the catalog).
// A plain script inlined in the page (review_page.py), so the page opened from a file (build8.py's one offline file) has its bill of materials too:
// window.MfgTable. The ECB rates it converts with offline are written in at that moment (FILE_RATES, from v10/work/currency_rates.json).
(function () {
  'use strict';
  const el = (t, x, c) => { const n = document.createElement(t); if (x != null) n.textContent = x; if (c) n.className = c; return n; };
  const REGION = new Intl.DisplayNames(['en'], { type: 'region' });
  // (20 Dec: one calm list, no blocks) no groups by default; Section, Method or Region with their subtotals when chosen behind the sliders icon
  // (a new key: a grouping remembered from before gives way once)
  const GROUPS = [['none', 'None'], ['section', 'Section'], ['method', 'Method'], ['region', 'Region']];
  const GROUP_KEY = 'folding-board-mfg-group-2';
  const DAY = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short', year: 'numeric' });
  const day = iso => { try { return DAY.format(new Date(String(iso).slice(0, 10) + 'T12:00:00')); } catch { return iso || ''; } };
  const MADE = new Set(['printing', 'laser', 'bend', 'cnc', 'pcb', 'workshop']);
  // the builder's own methods (v10/manufacturing/methods.json; the page opened from a file has no server to ask), and how a component is had when no method makes it
  const METHOD_NAMES = { printing: '3D printing', laser: 'Laser cutting', bend: 'Bending', cnc: 'CNC milling', pcb: 'PCB' };
  const HAD = { buy: 'Bought', owned: 'Owned', included: 'With its part', workshop: 'Your workshop', unknown: 'Not set' };
  const TLD = { de: 'DE', uk: 'GB', fr: 'FR', nl: 'NL', es: 'ES', it: 'IT', at: 'AT', ch: 'CH', pl: 'PL', be: 'BE', dk: 'DK', se: 'SE', fi: 'FI', cz: 'CZ',
    pt: 'PT', ie: 'IE', no: 'NO', cn: 'CN', jp: 'JP', hk: 'HK', tw: 'TW', kr: 'KR', au: 'AU', ca: 'CA', us: 'US', eu: 'EU' };
  const FILE_RATES = /*ECB_RATES*/null;

  function groupBy() { try { const g = localStorage.getItem(GROUP_KEY); return GROUPS.some(([k]) => k === g) ? g : 'none'; } catch { return 'none'; } }
  function keepGroup(g) { try { localStorage.setItem(GROUP_KEY, g); } catch {} }

  // ---------------- money: one currency, the delivery country's; the others converted with the ECB rates of a stated day ----------------
  function money(v, cur, unit = false) {
    if (v == null || !isFinite(v)) return '—';
    const small = unit && Math.abs(v) > 0 && Math.abs(v) < 1;
    try { return new Intl.NumberFormat('en', { style: 'currency', currency: cur, currencyDisplay: 'narrowSymbol', minimumFractionDigits: 2, maximumFractionDigits: small ? 4 : 2 }).format(v); }
    catch { return cur + ' ' + v.toFixed(small ? 4 : 2); }
  }
  function converter(rates, display) {
    const per = rates?.perEUR || {}, used = new Set();
    return {
      display,
      converted: () => used.size > 0,
      convert(amount, cur) {
        if (amount == null || !isFinite(amount) || !cur) return null;
        if (cur === display) return amount;
        if (!per[cur] || !per[display]) return null;
        used.add(cur); return amount * per[display] / per[cur];
      },
      note() {
        if (!used.size) return 'Prices in ' + display + '.';
        const list = [...used].sort().map(c => display === 'EUR' ? '1 EUR = ' + per[c] + ' ' + c : '1 ' + c + ' = ' + (per[display] / per[c]).toFixed(4) + ' ' + display);
        return 'Prices in ' + display + '. ' + [...used].sort().join(', ') + ' converted at ' + list.join(', ') + ' (ECB reference rate' + (used.size > 1 ? 's' : '') + ', ' + day(rates.date) + ').';
      }
    };
  }

  // ---------------- where a supplier ships from: the catalog's shop (by its web address) or the installed supplier, else its own country mark ----------------
  function hostOf(url) { try { return new URL(url).hostname.toLowerCase().replace(/^www\./, ''); } catch { return ''; } }
  function regionOf(data, { provider, url, label }) {
    const from = provider && data.providers?.[provider]?.shipsFrom;
    if (from?.length) return from[0];
    const host = hostOf(url);
    if (host) {
      const shop = (data.shops || []).find(s => s.hosts.some(h => host === h || host.endsWith('.' + h)));
      if (shop?.shipsFrom?.length) return shop.shipsFrom[0];
    }
    const mark = /\((?:[^)]*?[\s,(])?(CN|DE|UK|GB|US|EU|FR|NL|ES|IT|AT|PL|CH|JP|HK|TW|KR|CA|AU)\b[^)]*\)/.exec(label || '');
    if (mark) return mark[1] === 'UK' ? 'GB' : mark[1];
    if (host) { const t = host.split('.').pop(); if (TLD[t]) return TLD[t]; }
    return '';
  }
  function regionName(code) {
    if (code === 'local') return 'Your workshop';
    if (code === 'owned') return 'Owned';
    if (code === 'EU') return 'European Union';
    if (!code) return 'Region unknown';
    try { return REGION.of(code) || code; } catch { return code; }
  }
  // two names of one supplier ('PCBWay' and 'PCBWay sheet metal'): the price's supplier is said on its row only when it is another
  const sameSupplier = (a, b) => { const k = s => String(s || '').toLowerCase().replace(/[^a-z0-9]+/g, ''); const x = k(a), y = k(b); return !!x && !!y && (x.includes(y) || y.includes(x)); };

  // ---------------- the model: the page's rows (review8.js bomRows) completed with the server's ----------------
  // ctx: {base: '/p/<id>/manufacturing/', query: {kit, rear, rev}, rows: the page's rows, state: Manufacturing's plan (workshop.js), methods: its list}
  async function buildModel(ctx) {
    const q = new URLSearchParams(Object.entries(ctx.query).filter(([, v]) => v != null && v !== ''));
    const get = async (path, fallback) => {
      try { const r = await fetch(ctx.base + path + '?' + q, { cache: 'no-store' }); return r.ok ? await r.json() : fallback; } catch { return fallback; }
    };
    const [data, choices] = await Promise.all([get('bom-data', {}), get('choices', { methods: {} })]);
    return completeModel(ctx, data, choices);
  }
  // the page opened from a file: its own rows, in euros at the rates written into the page (no supplier choices, no recorded quotes: there is no server)
  function fileModel(ctx) { return completeModel(ctx, { currency: 'EUR', rates: FILE_RATES }, { methods: {} }); }
  function completeModel(ctx, data, choices) {
    const cash = converter(data.rates, data.currency || 'EUR'), methods = ctx.methods || [], names = Object.fromEntries(methods.map(m => [m.id, m.name]));
    const state = ctx.state || {}, planned = new Map((state.rows || []).map(r => [r.id, r]));
    const supplierOf = new Map();          // a part's supplier method and its chosen supplier
    for (const [process, c] of Object.entries(choices?.methods || {})) for (const id of c.parts || []) supplierOf.set(id, { process, ...c });
    const own = methods.filter(m => m.own && (m.match || []).length).map(m => [m, new RegExp('(?<!\\w)(?:' + m.match.map(w => w.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')).join('|') + ')(?!\\w)', 'i')]);
    const printer = (state.printers || []).find(p => p.id === state.printer);
    const rows = [];
    for (const raw of ctx.rows) {
      const r = { ...raw }, first = r.ids.find(id => supplierOf.has(id)), choice = first ? supplierOf.get(first) : null;
      const plan = r.ids.map(id => planned.get(id)).find(Boolean);
      if (r.kind === 'made' || r.kind === 'unknown') {          // its method
        const ownMethod = r.process && own.find(([, re]) => re.test(r.process));
        if (plan && (plan.method === 'printing' || (plan.selected && (plan.additive || plan.prototype)))) r.method = 'printing';
        else if (choice) r.method = choice.process;
        else if (ownMethod) r.method = ownMethod[0].id;
        else if (r.madeHint) r.method = r.madeHint;
        else r.method = r.kind === 'made' ? 'workshop' : 'unknown';
      } else r.method = r.kind;          // buy, owned, included
      r.methodLabel = names[r.method] || METHOD_NAMES[r.method] || HAD[r.method] || r.method;
      r.made = MADE.has(r.method) || !!names[r.method];
      if (choice && r.method === choice.process) {          // who makes or sells it, and where from
        r.supplier = { name: choice.name || '', provider: choice.provider, url: '',
          pick: choice.mode === 'owner' ? 'Your pick' : choice.by === 'agent' ? 'The agent\'s pick' : 'Ranked until the agent picks' };
        r.region = regionOf(data, { provider: choice.provider });
      } else if (r.method === 'printing' && !r.supplier?.name && printer && !state.planningOnly) { r.supplier = { name: printer.name, pick: 'Your printer' }; r.region = 'local'; }
      else if (r.method === 'workshop') r.region = 'local';
      else if (r.method === 'owned') r.region = 'owned';
      else r.region = r.supplier?.name || r.supplier?.url ? regionOf(data, { url: r.supplier.url, label: r.supplier.name }) : '';
      // its price: a quote recorded with the chosen supplier, else the agent's recorded BOM line, else what the page knows (the board's order lists)
      const quote = r.made ? r.ids.map(id => data.quotes?.[id]).find(Boolean) : null;
      const line = !quote && [...r.ids, r.bomKey].map(id => id && data.lines?.[id]).find(Boolean);
      if (quote) r.price = { amount: quote.amount * r.qty, currency: quote.currency, supplier: quote.supplier || '', estimate: quote.kind !== 'firm',
        basis: (quote.kind === 'firm' ? 'Firm quote' : 'Estimate') + ' from ' + (quote.supplier || 'the supplier') + (quote.validUntil ? ', valid until ' + day(quote.validUntil) : '') + (quote.landed ? ', delivered' : '') };
      else if (line?.price) {
        const p = line.price, amount = p.amount * (line.buyQty || 1) * (p.per === 'pack' ? 1 : line.packQty || 1);
        r.price = { amount, currency: p.currency, basis: 'Recorded ' + day(p.checked) + (p.source ? ' · ' + hostOf(p.source) : p.basis ? ' · ' + p.basis : '') +
          (line.buyQty ? ' · buys ' + line.buyQty + (line.packQty > 1 ? ' × ' + line.packQty : '') : '') };
        if (line.link && !r.supplier?.url) r.supplier = { ...(r.supplier || {}), url: line.link, name: r.supplier?.name || hostOf(line.link) };
      }
      if (!r.price && r.orderKind === 'material') r.price = { amount: 0, currency: cash.display, basis: 'Cut from its material: priced in Materials to buy' };
      // (a price quoted by another supplier than the one in Source, e.g. PCBWay's for a part JLCCNC is chosen to cut: said on the row, an estimate)
      if (r.price?.supplier && r.price.amount > 0 && !sameSupplier(r.price.supplier, r.supplier?.name)) r.otherQuote = r.price.supplier;
      r.estimate = !!(r.price && (r.price.estimate || r.otherQuote));
      r.totalD = r.price ? cash.convert(r.price.amount, r.price.currency) : null;
      if (r.price && r.totalD == null) r.noPrice = 'No exchange rate for ' + r.price.currency;
      r.unitD = r.totalD != null && r.qty ? r.totalD / r.qty : null;
      r.lead = leadDays(shopOf(data, r)?.leadTime);          // (13 Dec) its supplier's delivery, in days (the overview's)
      rows.push(r);
    }
    return { rows, currency: cash.display, note: cash.note(), converted: cash.converted(), rates: data.rates, destination: data.destination, byId: new Map(rows.flatMap(r => r.ids.map(id => [id, r]))) };
  }
  // a method's row: one CAD instance, its share of its family's price (a printed part's copies count)
  function instanceRow(model, id, name, qty = 1) {
    const f = model?.byId.get(id);
    if (!f) return { key: 'p:' + id, ids: [id], name, qty };
    const per = f.price && f.qty ? f.price.amount / f.qty : null, n = qty || 1;
    return { ...f, key: 'p:' + id, ids: [id], pgIds: [id], name, qty: n, price: f.price ? { ...f.price, amount: per * n } : null,
      totalD: f.unitD != null ? f.unitD * n : null, unitD: f.unitD, files: [] };
  }

  // ---------------- the table ----------------
  // rows: the model's rows (All components) or one row per CAD instance (a method); opts: {group, footLabel, label, tools, describe, status (false: no
  // Status column, the page opened from a file has no progress records), onPlan}
  // (20 Dec) one calm line per component: its name, how many, how it is had (an icon), its price where it has one, its
  // status (a dot, its words on hover). The rest (its spec, its maker, who makes or sells it and from where, the price's basis, its files) shows
  // under its name when its row is open: the one row chosen (a click on it), or a click on a row with no part of its own. The headings are for screen
  // readers only; no blocks unless a grouping is chosen behind the sliders icon; the total once, the overview's (the foot shows when rows are hidden
  // by Find or the status filter, or in a grouping with its subtotals)
  const COLS = [['Component', ''], ['Qty', 'num'], ['Source', ''], ['Unit', 'num mfg-unit'], ['Total', 'num'], ['Status', 'pg-head']];
  // how a component is had, as the kit's icon (ui-kit.js): a method's own, else bought, owned, with its part, your workshop, not set
  const HOW_ICON = { buy: 'cart', owned: 'check', included: 'attach', workshop: 'own', unknown: 'question' };
  const howIcon = r => HOW_ICON[r.method] || methodIcon(r.method);
  const BY_NAME = new Intl.Collator('en', { numeric: true, sensitivity: 'base' });
  function renderTable(host, rows, model, opts = {}) {
    const cur = model?.currency || 'EUR', group = opts.group && opts.group !== 'none' ? opts.group : null, status = opts.status !== false;
    if (!group) rows = [...rows].sort((a, b) => BY_NAME.compare(a.name || '', b.name || ''));          // (one list, no blocks: by name)
    const wrap = el('div', null, 'mfg-bom'), table = el('table', null, 'mfg-table' + (group ? '' : ' mfg-flat'));
    table.setAttribute('aria-label', opts.label || 'Components');
    const head = el('thead'), hr = el('tr');
    for (const [name, cls] of COLS) {
      if (!status && name === 'Status') continue;
      const th = el('th', null, cls); th.scope = 'col';
      if (name === 'Component') { const all = el('input', null, 'mfg-check mfg-check-all'); all.type = 'checkbox'; all.setAttribute('aria-label', 'Select all of them'); th.append(all); }          // (14 Dec)
      th.append(el('span', name, 'mfg-vh')); hr.append(th);
    }
    if (opts.tools) { const th = el('th', null, 'mfg-toolcol'); th.scope = 'col'; th.append(el('span', 'Actions', 'mfg-vh')); hr.append(th); }
    head.append(hr); table.append(head);
    const order = [], groups = new Map();
    for (const r of rows) {
      const k = group === 'method' ? r.methodLabel || 'Not set' : group === 'region' ? regionName(r.region) : group === 'section' ? r.section : '';
      if (!groups.has(k)) { groups.set(k, []); order.push(k); }
      groups.get(k).push(r);
    }
    if (group === 'method' || group === 'region') {          // (where the money goes: the largest subtotal first; what is not known last)
      const sum = k => groups.get(k).reduce((s, r) => s + (r.totalD || 0), 0), last = k => k === 'Region unknown' || k === 'Not set';
      order.sort((a, b) => last(a) - last(b) || sum(b) - sum(a) || a.localeCompare(b));
    }
    const end = () => { const out = [el('td', null, 'num mfg-sub')]; if (status) out.push(el('td')); if (opts.tools) out.push(el('td')); return out; };
    for (const k of order) {
      const body = el('tbody');
      if (group) {
        body.dataset.group = k;
        const tr = el('tr', null, 'mfg-grouprow'), th = el('th');
        th.colSpan = 4; th.scope = 'rowgroup';
        th.append(el('span', k, 'mfg-gname'), el('small', null, 'mfg-gcount'));
        tr.append(th, ...end()); body.append(tr);
      }
      for (const r of groups.get(k)) body.append(rowOf(r, cur, opts, status));
      table.append(body);
    }
    const foot = el('tfoot'), fr = el('tr'), fth = el('th'), label = el('span', opts.footLabel || 'Total', 'mfg-gname');
    label.dataset.label = opts.footLabel || 'Total';
    fth.colSpan = 4; fth.scope = 'row';
    fth.append(label, el('small', null, 'mfg-gcount'));
    fr.append(fth, ...end()); foot.append(fr); table.append(foot);
    wrap.append(table, el('p', model?.converted ? model.note : '', 'mfg-cur'));          // (the conversion said only when a price was converted)
    host.replaceChildren(wrap);
    host.dataset.currency = cur;
    totals(host);
    watchOpen(host, table);
    return table;
  }
  // the row open: a row chosen alone opens (review8.js marks a chosen row's button .is-selected, from the list or the 3D view) and stays open while
  // it is chosen (another row added with ⌘ or its box moves nothing under the pointer); a row no longer chosen closes, the row just chosen kept where
  // it was on the screen; a row with no part of its own opens and closes on a click
  const scrollerOf = el => { for (let a = el.parentElement; a; a = a.parentElement) if (/auto|scroll/.test(getComputedStyle(a).overflowY) && a.scrollHeight > a.clientHeight) return a; return document.scrollingElement; };
  function watchOpen(host, table) {
    host.__mfgOpen?.disconnect();
    const sync = () => {
      const chosen = [...table.querySelectorAll('tbody tr.mfg-row button[data-members].is-selected')].map(b => b.closest('tr')), one = chosen.length === 1 ? chosen[0] : null;
      const stale = [...table.querySelectorAll('tbody tr.mfg-row.is-open')].filter(tr => tr.querySelector('button[data-members]') && !chosen.includes(tr));
      if (!stale.length && (!one || one.classList.contains('is-open'))) return;
      const top = one?.getBoundingClientRect().top;
      for (const tr of stale) tr.classList.remove('is-open');
      if (one) one.classList.add('is-open');
      const moved = one ? one.getBoundingClientRect().top - top : 0;
      if (Math.abs(moved) > 1) { const s = scrollerOf(table); if (s) s.scrollTop += moved; }
    };
    const watch = new MutationObserver(sync);
    watch.observe(table, { subtree: true, attributes: true, attributeFilter: ['class'] });
    host.__mfgOpen = watch;
    table.addEventListener('click', e => {
      const tr = e.target.closest('tbody tr.mfg-row');
      if (!tr || tr.querySelector('button[data-members]') || e.target.closest('a,button,input,select,summary')) return;
      tr.classList.toggle('is-open');
    });
    sync();
  }
  // a link that opens in a new tab, only to an https page (a supplier's, a maker's); else its words
  function outLink(text, href) {
    let url = null; try { url = href ? new URL(href) : null; } catch {}
    return url && url.protocol === 'https:' ? Object.assign(el('a', text), { href: url.href, target: '_blank', rel: 'noopener noreferrer' }) : el('span', text);
  }
  // (12 Dec, the checker: main's BOM linked a bought part's maker page) its part number, a link to the maker's page, then the maker: under its name,
  // outside the row's button (a link is never inside a button); the part number first, so a narrow column never cuts the link off
  function makerLine(r) {
    const m = el('small', null, 'mfg-meta mfg-maker'), a = outLink(r.maker.mpn, r.maker.url);
    a.title = 'The maker\'s page of ' + r.maker.mpn + (r.maker.name ? ' (' + r.maker.name + ')' : '');
    m.append(a); if (r.maker.name) m.append(' · ' + r.maker.name);
    m.title = r.maker.mpn + (r.maker.name ? ' · ' + r.maker.name : '');
    return m;
  }
  function rowOf(r, cur, opts, status) {
    const tr = el('tr', null, 'mfg-row');
    tr.dataset.key = r.key;
    tr.dataset.pgIds = JSON.stringify(r.pgIds || r.ids);
    if (r.statusDefault) tr.dataset.pgDefault = r.statusDefault;
    const name = el('th');
    name.scope = 'row';
    const maker = !opts.describe && r.maker?.mpn && /^https:\/\//i.test(r.maker.url || '');
    if (r.ids.length) {
      const b = el('button', null, 'mfg-pick');
      b.type = 'button'; b.dataset.part = r.ids[0]; b.dataset.members = JSON.stringify(r.ids); b.setAttribute('aria-pressed', 'false');
      b.title = r.name + (r.spec ? ' · ' + r.spec : '');
      if (opts.describe) b.textContent = r.name;          // (a method's row: workshop.js adds its details under the name, shown when the row is open)
      else b.append(el('span', r.name, 'mfg-name'));
      // (14 Dec: a checkbox to select more than one component) its box: the page's one selection, as a ⌘-click
      const box = el('input', null, 'mfg-check'); box.type = 'checkbox'; box.setAttribute('aria-label', 'Select ' + r.name);
      name.append(box, b);
    } else {
      const t = el('span', null, 'mfg-plain'); t.title = r.name + (r.spec ? ' · ' + r.spec : '');
      t.append(el('span', r.name, 'mfg-name'));
      name.append(t);
    }
    // its details, under its name when its row is open: its spec (or its maker, the part number a link to the maker's page), who makes or sells it
    // and from where, the price's basis (both filled by fill), its files
    const more = el('div', null, 'mfg-more');
    if (r.spec && !maker && !opts.describe) more.append(el('small', r.spec, 'mfg-meta'));
    if (maker) more.append(makerLine(r));
    more.append(el('small', null, 'mfg-srcmore'), el('small', null, 'mfg-pricemore'));
    name.append(more);
    if (r.files?.length || (r.plan && opts.onPlan)) {
      const f = el('span', null, 'mfg-files');
      for (const x of r.files || []) {
        const a = el('a', x.label, 'bdl'); a.href = x.href; a.setAttribute('aria-label', r.name + ' · ' + x.label);
        if (x.download) a.download = ''; else { a.target = '_blank'; a.rel = 'noopener'; }
        f.append(a);
      }
      if (r.plan && opts.onPlan) {          // (a bar's cut list, a sheet's cutting diagrams: in a pop-up, the panel keeps one list)
        const b = el('button', r.plan.label, 'bdl'); b.type = 'button'; b.setAttribute('aria-haspopup', 'dialog'); b.setAttribute('aria-label', r.plan.label + ' · ' + r.name);
        b.onclick = e => { e.stopPropagation(); opts.onPlan(r, b); };
        f.append(b);
      }
      more.append(f);
    }
    tr.append(name, el('td', null, 'num mfg-qty'), el('td', null, 'mfg-src'), el('td', null, 'num mfg-unit'), el('td', null, 'num mfg-total'));
    if (status) tr.append(el('td', null, 'pg-cell'));
    if (opts.tools) tr.append(el('td', null, 'mfg-tools'));
    fill(tr, r, cur);
    tr.classList.toggle('is-lit', opts.tools ? true : !!r.made);          // (the orange of the parts lit in the 3D view: a method's all, the BOM's made ones)
    return tr;
  }
  // a row's quantity, source and prices (again when the model comes after the row: a method's rows show at once)
  function fill(tr, r, cur) {
    const [, qty, src, unit, total] = tr.children;
    tr.dataset.q = r.q || [r.name, r.spec, r.methodLabel, r.supplier?.name, ...(r.shops || []).map(s => s.name), r.section].filter(Boolean).join(' ').toLowerCase();
    tr.dataset.pgKind = r.method === 'printing' ? 'printed' : r.made || r.kind === 'made' ? 'made' : 'bought';
    tr.dataset.priced = r.price && r.totalD != null ? '1' : '0';
    if (r.totalD != null) tr.dataset.total = String(r.totalD); else delete tr.dataset.total;
    if (r.estimate) tr.dataset.estimate = '1'; else delete tr.dataset.estimate;
    qty.textContent = r.qty != null ? String(r.qty) : '';
    // how it is had: its icon (its words for screen readers; on hover with who makes or sells it and from where)
    const how = el('span', null, 'mfg-how');
    if (r.methodLabel) how.innerHTML = globalThis.UIKit?.icon(howIcon(r)) || '';
    how.append(el('span', r.methodLabel || '…', 'mfg-vh'));
    src.replaceChildren(how);
    const far = r.region && r.region !== 'local' && r.region !== 'owned' ? regionName(r.region) : '';
    src.title = r.methodLabel ? [r.methodLabel, r.supplier?.name, far].filter(Boolean).join(' · ') : '';
    // its open row: who makes or sells it, from where, and (12 Dec, the checker: main listed every shop of a bought line) every other shop of its line
    const who = tr.querySelector('.mfg-srcmore');
    if (who) {
      const vendor = s => { const n = outLink(s.name, s.url); n.classList.add('mfg-vendor'); n.title = s.pick || s.name; return n; };          // (not mfg-who: that is the supplier choice line's)
      const bits = [r.methodLabel ? el('span', r.methodLabel, 'mfg-howword') : null, r.supplier?.name ? vendor(r.supplier) : null, far ? el('span', far, 'mfg-region') : null,
        ...(r.shops || []).filter(s => s.name).map(vendor)].filter(Boolean);
      who.replaceChildren();
      bits.forEach((b, i) => who.append(...(i ? [' · ', b] : [b])));
    }
    unit.replaceChildren(); total.replaceChildren();
    // (no cost of its own: said in its open row; 'in line': an order line bought with another line of the same article, whose cost is counted there)
    const word = r.method === 'owned' ? 'owned' : r.method === 'included' ? 'incl.' : r.orderKind === 'material' ? 'in material' : r.inLine ? 'in line' : null;
    const free = !!word && r.totalD === 0;
    if (r.methodLabel && !free) unit.textContent = money(r.unitD, cur, true);
    if (r.totalD != null && !free) total.textContent = money(r.totalD, cur);          // (its price only where it has one: no dash)
    total.classList.toggle('mfg-est', !!r.estimate && r.totalD != null && !free);
    const why = r.price ? r.price.basis + (r.price.currency !== cur && r.price.amount ? ' · ' + money(r.price.amount, r.price.currency) + ' for ' + r.qty : '') +
      (r.otherQuote ? ' · an estimate until ' + (r.supplier?.name || 'the chosen supplier') + ' quotes it' : '') : r.noPrice || (r.methodLabel ? 'No price yet' : '');
    unit.title = total.title = why;
    // its open row: what it costs and why (the unit price for more than one, another supplier's quote, the basis), or why it costs nothing here
    const pm = tr.querySelector('.mfg-pricemore');
    if (pm) {
      const bits = free ? [el('span', word, 'mfg-word')] : [r.unitD != null && r.qty > 1 && r.totalD != null ? el('span', r.qty + ' × ' + money(r.unitD, cur, true), 'mfg-x') : null,
        r.otherQuote && r.totalD != null ? el('span', r.otherQuote + ' quote', 'mfg-x mfg-from') : null, why ? el('span', why, 'mfg-basis') : null].filter(Boolean);
      pm.replaceChildren();
      bits.forEach((b, i) => pm.append(...(i ? [' · ', b] : [b])));
    }
  }
  // nothing priced: one rule for a group, the foot, the summary and the workbook. A total is "—" ("No prices yet" above the table) when none of its
  // rows costs anything and some are still to price: never a total of nothing. Rows that are known to cost nothing (owned, with its part, cut from its
  // material, in another line) and nothing left to price: 0.00.
  const nothingPriced = (anyCost, toPrice, n) => !anyCost && (toPrice > 0 || n === 0);
  // the subtotals of each group and the footer count the rows shown (Find and the status filter hide rows: the totals follow, as Excel's SUBTOTAL does)
  function totals(host) {
    const table = host.querySelector('table.mfg-table');
    if (!table) return;
    const cur = host.dataset.currency || 'EUR', shown = r => !r.hidden && !r.classList.contains('pg-out');
    const all = [...table.querySelectorAll('tbody tr.mfg-row')], vis = all.filter(shown);
    const sum = list => list.reduce((s, r) => s + (+r.dataset.total || 0), 0), unpriced = list => list.filter(r => r.dataset.priced !== '1').length;
    const put = (cell, list) => {
      const n = unpriced(list), none = nothingPriced(list.some(r => +r.dataset.total > 0), n, list.length);
      cell.textContent = none ? '—' : money(sum(list), cur);
      cell.title = none ? 'Nothing priced here yet' : n ? n + ' still to price: not in this total' : '';
    };
    for (const body of table.tBodies) {
      const g = body.querySelector('.mfg-grouprow');
      if (!g) continue;
      const mine = [...body.querySelectorAll('tr.mfg-row')].filter(shown), n = unpriced(mine);
      body.hidden = !mine.length;
      put(g.querySelector('.mfg-sub'), mine);
      g.querySelector('.mfg-gcount').textContent = mine.length + (n ? ' · ' + n + ' to price' : '');
    }
    const f = table.tFoot.querySelector('tr'), filtered = vis.length !== all.length, n = unpriced(vis), label = f.querySelector('.mfg-gname');
    table.tFoot.hidden = table.classList.contains('mfg-flat') && !filtered;          // (20 Dec: the whole total once, the overview's: the foot for the rows shown, or under groups)
    label.textContent = filtered ? 'Total · shown' : label.dataset.label;
    f.querySelector('.mfg-gcount').textContent = (filtered ? vis.length + ' of ' + all.length : all.length) + (all.length === 1 ? ' line' : ' lines') + (n ? ' · ' + n + ' to price' : '');
    put(f.querySelector('.mfg-sub'), vis);
    // (13 Dec) kept on the list too: the overview's cost is its total of every row ('none': nothing priced, the same rule as the foot)
    host.mfgTotals = { total: sum(vis), all: sum(all), rows: all.length, shown: vis.length, unpriced: unpriced(all), none: nothingPriced(all.some(r => +r.dataset.total > 0), unpriced(all), all.length) };
    host.dispatchEvent(new CustomEvent('mfg-totals', { detail: host.mfgTotals }));
  }
  // the rows Find shows: those whose text has it, or one of whose parts it matched (review8.js gives the matched parts)
  function filter(host, q, matched) {
    for (const r of host.querySelectorAll('table.mfg-table tbody tr.mfg-row')) {
      let ok = !q || (r.dataset.q || '').includes(q);
      if (!ok && matched) { const b = r.querySelector('button[data-members]'); try { ok = JSON.parse(b?.dataset.members || '[]').some(id => matched.has(id)); } catch {} }
      r.hidden = !ok;
    }
    totals(host);
  }

  // ---------------- (13 Dec: the methods always in sight, easier to choose than tabs) the methods: a vertical list of cards, each its icon, its name
  // and how many components its list holds (data-count, drawn after the name); the chosen one marked; a click chooses it, the arrow keys move along
  // them. methods: [{key, name}]; onChoose(key). workshop.js draws them from the server's methods; the page opened from a file, All components alone
  // each method's icon, the kit's (ui-kit.js): All components a list, printing a nozzle over its layers, laser a beam on a sheet, bend a bent
  // plate, cnc a cutter over the bed, pcb a board with its chip and traces; a project's own method a tool
  const methodIcon = key => key === 'all' ? 'list' : ['printing', 'laser', 'bend', 'cnc', 'pcb'].includes(key) ? key : 'own';
  // (14 Dec: a small on-off switch per method, all on by default) onSwitch(key, on):
  // each method's switch beside its card (a sibling: a button inside the card's button is invalid), m.off dims the card; none on All components
  function methodCards(nav, methods, current, onChoose, onSwitch) {
    const a = document.activeElement, restore = nav.contains(a), list = el('div', null, 'mfg-cards');
    const keep = restore && a.classList.contains('mfg-switch') ? a.dataset.method : null;          // (a switch had the focus: its new one gets it)
    list.setAttribute('role', 'tablist'); list.setAttribute('aria-orientation', 'vertical'); list.setAttribute('aria-label', 'Manufacturing methods');
    for (const m of methods) {
      const b = el('button', null, 'mfg-card' + (m.off ? ' is-off' : ''));
      b.type = 'button'; b.id = 'method-tab-' + m.key; b.setAttribute('role', 'tab'); b.setAttribute('aria-controls', 'manufacturing-panel');
      b.setAttribute('aria-selected', String(m.key === current)); b.tabIndex = m.key === current ? 0 : -1;
      b.innerHTML = UIKit.icon(methodIcon(m.key));
      b.append(el('span', m.name));
      b.onclick = () => onChoose(m.key, b);
      list.append(b);
      if (onSwitch && m.key !== 'all') {
        const s = el('button', null, 'shop-switch mfg-switch');
        s.type = 'button'; s.dataset.method = m.key; s.setAttribute('role', 'switch'); s.setAttribute('aria-checked', String(!m.off));
        s.setAttribute('aria-label', 'Use ' + m.name + ' in this project');
        s.onclick = () => onSwitch(m.key, s.getAttribute('aria-checked') !== 'true');
        list.append(s);
        if (keep === m.key) requestAnimationFrame(() => s.focus({ preventScroll: true }));
      }
      if (m.key === current && restore && !keep) requestAnimationFrame(() => b.focus({ preventScroll: true }));
    }
    list.onkeydown = e => {
      const cards = [...list.querySelectorAll(':scope > .mfg-card')], i = cards.indexOf(e.target), on = (i + 1) % cards.length, back = (i + cards.length - 1) % cards.length;          // (13 Dec: who makes the chosen one sits under its card: workshop.js)
      const next = { ArrowDown: on, ArrowRight: on, ArrowUp: back, ArrowLeft: back, Home: 0, End: cards.length - 1 }[e.key];
      if (next != null && i >= 0) { e.preventDefault(); cards[next].focus(); cards[next].click(); }
    };
    nav.replaceChildren(list);
    return list;
  }
  // a card's count: the rows its list shows (null: not known yet)
  function methodCount(nav, key, n) {
    const b = nav && nav.querySelector('#method-tab-' + CSS.escape(key));
    if (!b) return;
    if (n == null) delete b.dataset.count; else b.dataset.count = String(n);
  }
  // a method turned off (its card dimmed, its switch off) or on, in place
  function methodOff(nav, key, off) {
    nav?.querySelector('#method-tab-' + CSS.escape(key))?.classList.toggle('is-off', !!off);
    nav?.querySelector('.mfg-switch[data-method="' + CSS.escape(key) + '"]')?.setAttribute('aria-checked', String(!off));
  }

  // ---------------- (13 Dec: the cost and the estimated delivery time) when the suppliers deliver: each supplier's own words in the catalog
  // (its shop.json leadTime: "3 working days on average, at the latest 8 working days", "transit 3-7 business days", "within 48 hours"), read as
  // days: the most it names; a part made and then sent ("completed parts in as fast as 5 business days; transit 3-7 business days"), both added.
  // null: its words name no time (a page that could not be read) ----------------
  const WORDS = { one: 1, two: 2, three: 3, four: 4, five: 5, six: 6, seven: 7, eight: 8, nine: 9, ten: 10, eleven: 11, twelve: 12, fourteen: 14, twenty: 20, thirty: 30 };
  const NUMBER = '(\\d+(?:[.,]\\d+)?|' + Object.keys(WORDS).join('|') + ')';
  const SPAN = new RegExp('\\b' + NUMBER + '(?:\\s*(?:-|–|to|or)\\s*' + NUMBER + ')?\\s*(?:\\+\\s*)?(?:(?:or\\s+more|extra|more|working|business|calendar)\\s+)*(hours?|days?|weeks?)\\b', 'gi');
  const number = t => WORDS[String(t).toLowerCase()] ?? parseFloat(String(t).replace(',', '.'));
  function clauseDays(text) {
    let most = /\bnext(?:[ -]working)?[ -]day\b/i.test(text) ? 1 : /\bsame(?:[ -]working)?[ -]day\b/i.test(text) ? 0 : null;
    for (const m of text.matchAll(SPAN)) {
      const v = Math.max(number(m[1]), m[2] ? number(m[2]) : 0), unit = m[3].toLowerCase();
      if (!isFinite(v)) continue;
      const days = unit.startsWith('hour') ? Math.ceil(v / 24) : unit.startsWith('week') ? v * 7 : v;
      most = most == null ? days : Math.max(most, days);
    }
    return most;
  }
  function leadDays(text) {
    if (!text || typeof text !== 'string') return null;
    let made = null, sent = null, other = null;
    for (const clause of text.split(/;|\.\s+(?=[A-Z][a-z])/)) {          // (its clauses: never at 'e.g. DHL')
      const d = clauseDays(clause);
      if (d == null) continue;
      if (/transit|shipping|courier|parcel|arriv|delivery/i.test(clause)) sent = Math.max(sent ?? 0, d);
      else if (/produc|complet|manufactur|dispatch|despatch|ship(?:s|ped)?\s+(?:within|the|in)\b/i.test(clause)) made = Math.max(made ?? 0, d);
      else other = Math.max(other ?? 0, d);
    }
    if (made != null && sent != null) return Math.max(made + sent, other ?? 0);
    const all = [made, sent, other].filter(v => v != null);
    return all.length ? Math.max(...all) : null;
  }
  // a row's supplier in the catalog: its installed supplier (by id), else the shop of its link, else of its name
  function shopOf(data, r) {
    const shops = data.shops || [], s = r.supplier;
    if (!s) return null;
    if (s.provider) { const byId = shops.find(x => x.id === s.provider); if (byId) return byId; }
    const host = hostOf(s.url);
    if (host) { const byHost = shops.find(x => (x.hosts || []).some(h => host === h || host.endsWith('.' + h))); if (byHost) return byHost; }
    return s.name ? shops.find(x => sameSupplier(x.name, s.name)) || null : null;
  }
  // what a list's rows wait for: {any: rows that come from a supplier, most: the longest delivery known (days), unknown: those whose supplier names
  // none}. Made by you, owned, with its part, cut from its material, bought in another line: nothing to deliver
  function delivery(rows) {
    let any = 0, most = null, unknown = 0;
    for (const r of rows) {
      if (!r || !(r.qty > 0) || ['owned', 'included', 'workshop'].includes(r.method) || r.region === 'local' || r.region === 'owned' || r.orderKind === 'material' || r.inLine) continue;
      any++;
      if (r.lead == null) unknown++; else most = Math.max(most ?? 0, r.lead);
    }
    return { any, most, unknown };
  }

  // ---------------- the workbook: the rows as the table shows them, kept by the server for the Excel link (bom_data.py) ----------------
  function workbookModel(model, rows, meta) {
    return {
      title: meta.title, revision: meta.revision == null ? '' : String(meta.revision), kit: meta.kit || '', destination: meta.destination || '',
      generated: new Date().toISOString().slice(0, 16).replace('T', ' '), currency: model.currency,          // (the server writes the download's own time)
      rows: rows.map(r => ({
        section: r.section, name: r.name, spec: r.spec || '', material: r.material || '', method: r.methodLabel || '', supplier: r.supplier?.name || '',
        region: regionName(r.region), qty: r.qty, unit: r.price && r.qty && r.totalD != null ? r.price.amount / r.qty : null, currency: r.price && r.totalD != null ? r.price.currency : '',
        basis: r.price ? r.price.basis + (r.otherQuote ? ' (an estimate until ' + (r.supplier?.name || 'the chosen supplier') + ' quotes it)' : '') : r.noPrice || '',
        link: r.supplier?.url || '', notes: r.notes || '',
        ids: r.ids, keys: r.pgIds || r.ids, status: r.statusDefault || ''
      }))
    };
  }
  async function keepWorkbook(base, kit, body, token) {
    const r = await fetch(base + 'bom-model?' + new URLSearchParams({ kit }), { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Project-Token': await token() }, body: JSON.stringify(body) });
    const d = await r.json().catch(() => ({}));
    if (!r.ok) throw Error(d.error || 'Could not prepare the Excel file.');
    return d;
  }

  window.MfgTable = Object.freeze({ GROUPS, FILE_RATES, groupBy, money, regionName, buildModel, fileModel, completeModel, instanceRow, renderTable, fill, totals,
    filter, keepGroup, methodCards, methodCount, methodOff, leadDays, delivery, workbookModel, keepWorkbook });
})();
