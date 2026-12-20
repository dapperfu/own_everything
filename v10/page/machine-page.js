// machine-page.js (13 Dec) — a machine's own page inside Manufacturing: a connected machine can be entered, and its page holds the slicer. The
// left panel becomes a sub page of Manufacturing (a small arrow at its top left goes back) with the slicing settings; the view shows the build bed
// and all the builds; the bottom panel has the components list on its left and the machine's controller on its right: connected or not (green
// when connected), send to print, pause, stop. 3D printers only for now; laser cutters may follow once set up.
//
// workshop.js opens it from a connected printer's Enter (under the 3D printing card) and gives it what it needs (ctx below); it draws over the page
// it finds: the left panel (#ws-manufacturing: the methods and the overview step aside), the 3D view (#view: the printer's bed at its real size, the
// chosen components on it, from the bed plan's bed.stl), the COMPONENTS dock (#mfg-dock: its list steps aside for the two halves). Back puts the
// page back as it was. Nothing here talks to a printer or the slicer itself: the workshop's routes do (workshop_http.py), as before.

// The one place that says which methods' machines have a page: 3D printing's printers today. A laser cutter's page joins here later, with its own
// cutting settings in the left panel; the bed view and the controller stay the same.
export const MACHINE_PAGES = ['printing'];
export const hasMachinePage = method => MACHINE_PAGES.includes(method);

// (15 Dec: a control's design changed once, e.g. the rotate button, changes everywhere) the icons, the tool buttons, the fly-outs, the gizmo and
// how the 3D view moves: ui-kit.js, the one source Design takes too (the project page inlines it)
if (!globalThis.UIKit) await import('/project-assets/ui-kit.js');
const K = globalThis.UIKit;
// (19 Dec) its Slicing: Filament, Detail, Strength, the last slice's figures, More settings (slicing-panel.js)
const { slicingPanel } = await import('/project-assets/slicing-panel.js');
const el = (tag, text, cls) => { const n = document.createElement(tag); if (text != null) n.textContent = text; if (cls) n.className = cls; return n; };
const FACES = [['auto', 'Auto'], ['-Z', 'Bottom'], ['+Z', 'Top'], ['-Y', 'Front'], ['+Y', 'Back'], ['-X', 'Left'], ['+X', 'Right']];

function iconButton(label, icon, cls = 'ib') {
  const b = el('button', null, cls); b.type = 'button'; b.title = label; b.setAttribute('aria-label', label); b.innerHTML = K.icon(icon); return b;
}
const sleep = ms => new Promise(r => setTimeout(r, ms));
// what the printer is doing, in plain words (Moonraker's print_stats states; OctoPrint's in lower case)
const DOING = { standby: 'Ready', ready: 'Ready', operational: 'Ready', printing: 'Printing', paused: 'Paused', pausing: 'Paused', complete: 'Done',
  completed: 'Done', cancelled: 'Stopped', canceled: 'Stopped', cancelling: 'Stopping', error: 'Error' };
const IDLE = new Set(['standby', 'ready', 'operational', 'complete', 'completed', 'cancelled', 'canceled']);

// ctx: {printer: its id, state(): the plan (workshop state: printers, rows, beds, jobs, canSlice, partVersion), api(action, payload), refresh(),
// ask(text, ok), stl(stamp): the bed's STL address, partDialog(row, origin), status(id): the printer read now, onBack()}
export function openMachinePage(ctx) {
  const left = document.getElementById('ws-manufacturing'), dock = document.getElementById('mfg-dock'), view = document.getElementById('view');
  const title = document.getElementById('print-title'), oldTitle = title?.textContent || '';
  let closed = false, shown = 0, busy = '', note = '', last = null, poll = 0, stamp = '';
  const printer = () => (ctx.state().printers || []).find(p => p.id === ctx.printer);

  // ---- the left panel: the back arrow and Slicing, the slicing settings its slicer uses, its beds; the printer at the bottom ----
  // (20 Dec: one title, each thing said once: its build size is the 3D view's) the slicing settings of this project over every bed (workshop.py
  // change: settings; the reset beside the title puts the design's back); its beds; at the bottom, the printer by its name, its own values and
  // materials in Settings at this printer (its settings icon). Its Slicing: the bed's Filament, Detail and Strength (each several settings at
  // once), More settings (slicing-panel.js)
  const panel = el('section', null, 'mfg-machine'); panel.id = 'machine-panel'; panel.setAttribute('aria-labelledby', 'machine-title');
  const head = el('header', null, 'mm-head'), back = iconButton('Back to the methods', 'back', 'ib mm-back'), heading = el('h3', 'Slicing', 'mm-title');
  heading.id = 'machine-title';
  const reset = iconButton('The design\'s settings again', 'reset', 'ib mm-reset');
  head.append(back, heading, reset);
  const card = el('footer', null, 'mm-printer'), name = el('b', '', 'mm-name');
  const more = iconButton('Settings of this printer', 'settings', 'ib mm-more');
  card.innerHTML = K.icon('print'); card.append(name, more);
  // (16 Dec: two settings changed in a row, the second was made on the settings read before the first was saved, and took it away) a change is
  // what it does to the project's settings, made on them as they are when its turn comes, one after another (queue), and again on a 409
  const sp = slicingPanel({
    saveSettings: change => queue(() => saveSettings(change)),
    // (19 Dec) the bed's Filament: every part on it prints in that material (workshop.py change: filament); (20 Dec, the review) on the bed it
    // was chosen on (its stamp), and, when those parts have copies on other beds, those beds change too: asked first
    filament: async (m, b0) => {
      const beds = ctx.state().beds || [], ids = new Set((b0?.placed || []).map(q => q.id));
      const also = beds.map((x, i) => x.stamp !== b0?.stamp && x.placed.some(q => ids.has(q.id)) ? i + 1 : 0).filter(Boolean);
      if (also.length && !(await ctx.ask('Bed ' + also.join(', ') + ' too?', 'Change'))) { update(); return; }
      return queue(async () => {
        await fresh(() => {
          const now = ctx.state().beds || [], i = now.findIndex(x => x.stamp === b0?.stamp);
          if (i < 0) throw Object.assign(Error('The plan changed: choose again.'), { status: 0 });
          return ctx.api('filament', { bed: i, stamp: b0.stamp, material: m, partVersion: ctx.state().partVersion });
        });
        await ctx.refresh();
      });
    },
    addFilament: (origin, done) => ctx.settings?.(origin, 'add-material', () => done((printer()?.materials || []).slice())),
    warned: (k, material) => (material && warned.get(material + '|' + k)) || warned.get(k) || '',
    run: (b, fn) => run(b, fn),
  });
  const bedsBox = el('ol', null, 'mm-beds'); bedsBox.setAttribute('aria-label', 'Print beds');
  const subhead = (text, ...tools) => { const h = el('h4', text, 'mm-sub'); if (tools.length) { const t = el('span', null, 'mm-tools'); t.append(...tools); h.append(t); } return h; };
  panel.append(head, sp.el, subhead('Beds'), bedsBox, card);
  left.prepend(panel); left.classList.add('mm-on');
  back.onclick = () => close(true);
  more.hidden = !ctx.settings;
  more.onclick = () => ctx.settings?.(more);
  reset.onclick = () => run(reset, () => queue(() => saveSettings(own => { for (const x of Object.keys(own)) delete own[x]; })));
  // the part picked on the bed: its controls (choose: workshop.py change: part keeps what a change leaves out)
  let picked = '', saving = Promise.resolve();
  const pickedRow = () => (ctx.state().rows || []).find(r => r.id === picked);
  // (14 Dec: a turn and a scale in a row, the first one's retry wrote its old scale over the new one) one change at a time, each built from
  // the part as it is when its turn comes, after the one before it is saved and read back; (15 Dec, the review) on the part it was made on,
  // even when another one is picked by then
  const queue = fn => { const next = saving.then(fn, fn); saving = next.catch(() => {}); return next; };
  const rowOf = id => (ctx.state().rows || []).find(r => r.id === id);
  const edit = extra => { const id = picked; return queue(async () => { const r = rowOf(id); if (r) await choose(r, true, extra.face, extra); }); };
  // (15 Dec) a copy moved on the bed (workshop.py change: place): it goes where it was dropped, and the server keeps every other copy on that bed
  // exactly where it lies (the review: the page's rounded numbers brought neighbours a hair too close, and the move was refused); built when its
  // turn comes, its place given or worked out from the copy as it lies then (a typed X, then a typed Y)
  const placeOnBed = (q0, centre) => queue(async () => {
    await fresh(() => {
      const b = (ctx.state().beds || []).find(x => x.placed.some(q => q.id === q0.id && q.copy === q0.copy)), now = b?.placed.find(q => q.id === q0.id && q.copy === q0.copy);
      if (!now) return null;
      return ctx.api('place', { version: ctx.state().partVersion, places: [{ part: now.id, copy: now.copy, bed: b.k ?? 0, at: typeof centre === 'function' ? centre(now) : centre }] });
    });
    await ctx.refresh();
  });
  // (15 Dec) every copy on that bed given back to code: packed and centred again (Move's fly-out, as Design's Reset all)
  const arrangeBed = q0 => queue(async () => {
    await fresh(() => {
      const b = (ctx.state().beds || []).find(x => x.placed.some(q => q.id === q0.id && q.copy === q0.copy));
      return b ? ctx.api('place', { version: ctx.state().partVersion, places: b.placed.map(q => ({ part: q.id, copy: q.copy, bed: b.k ?? 0, at: null })) }) : null;
    });
    await ctx.refresh();
  });
  // the picked part off the bed (its other choices kept): the Delete key, or its cross in the components' list
  const takeOff = () => { const id = picked; return queue(async () => { const r = rowOf(id); if (r) { if (picked === id) picked = ''; await choose(r, false); } }); };
  // the keys, as Design's (ui-kit.js TOOLS: V Select, G Move, R Rotate; review8.js leaves them to this page while it is open): Delete or Backspace
  // takes the picked part off the bed, Escape lets it go; never while typing
  const onKey = e => {
    if (closed || e.metaKey || e.ctrlKey || e.altKey || e.target.closest?.('input,select,textarea,[contenteditable]') || document.querySelector('dialog[open]')) return;
    const t = Object.keys(K.TOOLS).find(k => K.TOOLS[k][1] && K.TOOLS[k][1].toLowerCase() === e.key.toLowerCase() && toolOn(k));
    if (t) { e.preventDefault(); setTool(t); return; }
    if (e.key === 'Escape' && picked) { e.preventDefault(); picked = ''; update(); return; }
    if (picked && ['Delete', 'Backspace'].includes(e.key)) { e.preventDefault(); run(null, takeOff); }
  };
  document.addEventListener('keydown', onKey);
  // (16 Dec) what the workshop said of a value saved (outside Cura's usual range for this printer), under its field until it is changed again;
  // (20 Dec, the fourth review) every save answers for every value saved, a material's own on that material's rows only ('PETG|key')
  const warned = new Map();
  async function saveSettings(change) {
    const res = await fresh(() => { const own = { ...(ctx.state().settings || {}) }; change(own); return ctx.api('settings', { version: ctx.state().version, settings: own }); });
    warned.clear();
    for (const w of res?.warnings || []) warned.set((w.material ? w.material + '|' : '') + w.key, w.text);
    await ctx.refresh();
  }

  // ---- the 3D view: the printer's bed, real size, the chosen components on it ----
  const stage = el('div', null, 'mm-bed'); stage.id = 'machine-bed';
  const canvas = el('canvas'); canvas.setAttribute('aria-label', 'The printer\'s bed with the chosen components'); canvas.tabIndex = 0;
  const bedNav = el('div', null, 'mm-bednav'), bedText = el('span'), prev = iconButton('Previous bed', 'prev'), next = iconButton('Next bed', 'next');
  bedNav.append(prev, bedText, next);
  const empty = el('p', 'Nothing to print yet: select components in Manufacturing, then Print.', 'mm-empty');
  // (14 Dec) the sliced bed's toolpaths: the layers shown (a slider), the parts as a ghost or hidden, the travel moves (off, as the Clarvis app)
  const pathBar = el('div', null, 'mm-path'), layer = el('input'), layerText = el('span', '', 'mm-layer');
  const modelBox = el('input'), travelBox = el('input'), lab = (box, text) => { const l = el('label'); box.type = 'checkbox'; l.append(box, text); return l; };
  Object.assign(layer, { type: 'range', min: 1, max: 1, value: 1, step: 1 }); layer.setAttribute('aria-label', 'Layers shown');
  modelBox.checked = true; pathBar.hidden = true;
  pathBar.append(layer, layerText, lab(modelBox, 'Model'), lab(travelBox, 'Travel'));
  // (15 Dec: the same move, rotate and scale buttons as the design tabs, a small pop-up beside each for exact X, Y and Z, as any 3D software)
  // Design's own tool column, fly-out and gizmo (ui-kit.js; review8.html's .vt, .fly, .gz): Select picks a part; Move: its X and Y arrows, or the
  // part itself, dragged on the plate, its place to type; Rotate: its X, Y and Z rings (Shift: 15° steps), its angles to type, the face it lies
  // on; Scale: the part dragged up or down (5 % steps), its size to type. A drag off the part turns the view, as Design's
  const column = el('div', null, 'vt'); column.setAttribute('role', 'toolbar'); column.setAttribute('aria-label', 'Tools');
  column.innerHTML = K.toolColumn(['select', 'move', 'rotate', 'scale']);
  const fly = el('div', null, 'fly hud'); fly.hidden = true;
  const gz = document.createElementNS('http://www.w3.org/2000/svg', 'svg'); gz.setAttribute('class', 'gz'); gz.setAttribute('aria-hidden', 'true');
  const hint = el('div', '', 'mm-hint'); hint.hidden = true;
  stage.append(canvas, gz, bedNav, empty, pathBar, column, fly, hint); view.append(stage);
  prev.onclick = () => { picked = ''; shown = Math.max(0, shown - 1); update(); };          // (another bed chosen: the part picked is let go)
  next.onclick = () => { picked = ''; shown = Math.min((ctx.state().beds || []).length - 1, shown + 1); update(); };
  document.body.classList.add('in-machine');
  window.BoardViewer?.pause?.(true);          // (the board is behind the bed: it is not drawn meanwhile)
  const bed = bedView(canvas, stage);
  layer.oninput = () => { touchedLayer = true; bed.show({ layer: +layer.value }); layerText.textContent = 'Layer ' + layer.value + ' / ' + layer.max; };
  modelBox.onchange = () => bed.show({ model: modelBox.checked });
  travelBox.onchange = () => bed.show({ travel: travelBox.checked });
  let tool = 'select', pickedN = 1, flyKey = '';          // (pickedN: which copy of the picked part was clicked)
  const toolOn = t => !!column.querySelector('[data-tool="' + t + '"]');
  function setTool(t) {
    if (!toolOn(t)) return;
    tool = t; stage.dataset.using = t;
    for (const b of column.querySelectorAll('[data-tool]')) b.setAttribute('aria-pressed', String(b.dataset.tool === t));
    flyKey = ''; update();
  }
  column.onclick = e => { const b = e.target.closest('[data-tool]'); if (b) setTool(b.dataset.tool); };
  stage.dataset.using = tool;
  // the picked copy as the bed shows it
  const lying = () => { const p = (ctx.state().beds || [])[shown]?.placed || []; return p.find(q => q.id === picked && q.copy === pickedN) || p.find(q => q.id === picked) || null; };
  // ---- the fly-out beside the tool in use, as Design's: the picked copy's exact place, angles or size (typed: Enter or leaving the field) ----
  const FACE_OPTS = FACES.map(([v, t]) => '<option value="' + v + '">' + (t === 'Auto' ? 'Auto' : 'On its ' + t.toLowerCase()) + '</option>').join('');
  function flyUI() {
    const r = pickedRow(), q = lying();
    const h = tool === 'select' ? '' : !r || !q ? '<small>SELECT A PART</small>'
      : tool === 'move' ? [0, 1].map(i => K.axisField(i, { id: 'bed-f' + i, step: '0.1', title: 'mm, its middle on the plate' })).join('') + '<small>MM</small>' +
        K.flyButton('reset', 'Back where code places it') + K.flyButton('all', 'Arrange this bed', 'resetAll', 'Every part on this bed back where code places it')
      : tool === 'rotate' ? [0, 1, 2].map(i => K.axisField(i, { id: 'bed-f' + i, step: '1', title: 'degrees' })).join('') + '<small>DEG</small>' +
        '<span class="fr"><small>ON</small><select id="bed-face" data-f="face" aria-label="The face it lies on">' + FACE_OPTS + '</select></span>' + K.flyButton('reset', 'Its angles back to code')
      : '<span class="fr"><input id="bed-fs" data-f="s" type="number" step="1" min="10" max="1000" title="percent" aria-label="Its size in percent"><small>%</small></span>' +
        [0, 1, 2].map(i => K.axisField(i, { id: 'bed-fm' + i, f: 'm' + i, step: '0.1', title: 'mm' })).join('') + '<small>MM</small>' + K.flyButton('reset', 'Its size back to 100 %');
    fly.innerHTML = h; fly.hidden = !h;
    const b = column.querySelector('[data-tool="' + tool + '"]');
    fly.style.top = column.offsetTop + (b ? b.offsetTop : 0) + 'px';
    flyVals();
  }
  const r1 = v => String(Math.round(v * 10) / 10);
  function flyVals() {          // (the numbers, unless the owner is typing in that field)
    const r = pickedRow(), q = lying(), ae = document.activeElement;
    if (!r || !q || fly.hidden) return;
    const set = (id, v) => { const f = fly.querySelector('#' + id); if (f && f !== ae) f.value = v; };
    if (tool === 'move') { set('bed-f0', r1(q.x + q.w / 2)); set('bed-f1', r1(q.y + q.d / 2)); }
    else if (tool === 'rotate') { const tl = r.tilt || [0, 0]; set('bed-f0', String(Math.round(tl[0]))); set('bed-f1', String(Math.round(tl[1]))); set('bed-f2', String(Math.round(turnSeen(r, q.copy)))); set('bed-face', r.face); }
    else if (tool === 'scale') { set('bed-fs', String(Math.round((r.scale || 1) * 100))); set('bed-fm0', r1(q.w)); set('bed-fm1', r1(q.d)); set('bed-fm2', r1(q.h)); }
  }
  const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
  const onPlate = (q, c) => { const pr = printer(), [W, D] = pr?.volume || [Infinity, Infinity], cl = pr?.clearance ?? 0;          // (a middle held on the plate, within the packer's gap)
    return [clamp(c[0], cl + q.w / 2, W - cl - q.w / 2), clamp(c[1], cl + q.d / 2, D - cl - q.d / 2)].map(v => Math.round(v * 10) / 10); };
  fly.addEventListener('change', e => {
    const f = e.target.dataset?.f, r = pickedRow(), q = lying();
    if (f == null || !r || !q) return;
    const v = e.target.type === 'number' ? e.target.valueAsNumber : e.target.value;
    run(null, async () => {
      try {
        // (each worked out when its turn comes, from the copy as it lies then: the review, an X then a Y typed fast)
        if (tool === 'move') {
          if (!Number.isFinite(v)) throw Error('Its place: a number in mm.');
          await placeOnBed(q, now => { const c = [now.x + now.w / 2, now.y + now.d / 2]; c[+f] = v; return onPlate(now, c); });
        } else if (tool === 'rotate') {
          if (f === 'face') await edit({ face: v, copy: q.copy });
          else {
            if (!Number.isFinite(v)) throw Error('An angle: a number in degrees.');
            await edit(f === '2' ? { turn: v, copy: q.copy } : { tiltAxis: +f, tiltValue: v, copy: q.copy });
          }
        } else {
          if (!Number.isFinite(v) || v <= 0) throw Error('Its size: a number above 0.');
          await edit(f === 's' ? { scale: Math.round(clamp(v / 100, .1, 10) * 10000) / 10000, copy: q.copy } : { scaleMm: { axis: +f.slice(1), mm: v }, copy: q.copy });
        }
      } catch (err) { flyVals(); throw err; }
    });
  });
  fly.addEventListener('click', e => {
    const b = e.target.closest('[data-a]'), q = lying();
    if (!b || !q) return;
    const a = b.dataset.a;
    run(b, () => tool === 'move' ? (a === 'all' ? arrangeBed(q) : placeOnBed(q, null)) : edit({ clear: tool === 'rotate' ? ['turn', 'tilt'] : ['scale'], copy: q.copy }));
  });
  // ---- the gizmo over the picked copy, as Design's: Move its X and Y arrows (a part lies on the plate: no Z), Rotate its X, Y and Z rings ----
  const AX3 = [[1, 0, 0], [0, 1, 0], [0, 0, 1]], add = (a, b, k) => [a[0] + b[0] * k, a[1] + b[1] * k, a[2] + b[2] * k];
  let held = null;          // (a drag on an arrow or a ring)
  function gizmoBasis() {
    const q = lying();
    if (!q || !['move', 'rotate'].includes(tool)) return null;
    const c = [q.x + q.w / 2, q.y + q.d / 2, q.h / 2], s = bed.toCanvas(c), k = bed.pxPerMm(c);
    return s && k > 1e-6 ? { q, c, s, L: K.GIZMO_PX / k } : null;
  }
  function drawGizmo() {
    const g = held ? held.basis : gizmoBasis();
    let h = '';
    if (g && tool === 'move') [0, 1].forEach(i => { const t = bed.toCanvas(add(g.c, AX3[i], g.L)); if (t) h += K.arrow(g.s, t, K.AXES.color[i], 'm', i); });
    if (g && tool === 'rotate') [0, 1, 2].forEach(i => {
      const u = AX3[(i + 1) % 3], v = AX3[(i + 2) % 3], R = g.L * .8, P = [];
      for (let n = 0; n <= 72; n++) { const a = n / 72 * 2 * Math.PI, p = bed.toCanvas(add(add(g.c, u, R * Math.cos(a)), v, R * Math.sin(a))); if (!p) return; P.push(p); }
      h += K.ring(P, K.AXES.color[i], i);
    });
    if (g) h += K.dot(g.s);
    gz.innerHTML = h;
  }
  bed.onFrame = drawGizmo;
  gz.addEventListener('pointerdown', e => {
    const hd = e.target.closest?.('[data-g]'), basis = hd && !busy && e.button === 0 ? gizmoBasis() : null;
    if (!basis) return;
    e.preventDefault(); e.stopPropagation();
    try { gz.setPointerCapture(e.pointerId); } catch (er) { /* the window still hears a mouse */ }
    const i = +hd.dataset.i, m0 = bed.canvasPoint(e.clientX, e.clientY);
    held = { k: hd.dataset.g, i, m0, last: m0, basis, pid: e.pointerId, value: null, moved: 0 };
    if (held.k === 'm') { const t = bed.toCanvas(add(basis.c, AX3[i], basis.L)); held.u = [t[0] - basis.s[0], t[1] - basis.s[1]]; }
    else { held.ang = Math.atan2(m0[1] - basis.s[1], m0[0] - basis.s[0]); held.acc = 0; held.sg = K.nav.vec.dot(AX3[i], bed.axes()[2]) > 0 ? -1 : 1; }          // (a ring facing you turns the other way on the screen)
    hint.hidden = false; hint.textContent = held.k === 'm' ? 'Along ' + K.AXES.label[i] : 'Round ' + K.AXES.label[i] + ' · Shift: 15° steps';
  });
  // (15 Dec) as the bed's own drags: the moves and the release heard on the whole window, wherever the pointer is let go
  const gzMove = e => {
    const G = held;
    if (!G || e.pointerId !== G.pid) return;
    const m = bed.canvasPoint(e.clientX, e.clientY), q = G.basis.q;
    G.moved += Math.abs(m[0] - G.last[0]) + Math.abs(m[1] - G.last[1]); G.last = m;
    if (G.k === 'm') {
      const u = G.u, l2 = u[0] * u[0] + u[1] * u[1];
      if (l2 < 9) return;
      let mm = ((m[0] - G.m0[0]) * u[0] + (m[1] - G.m0[1]) * u[1]) / l2 * G.basis.L;
      mm = e.shiftKey ? Math.round(mm) : Math.round(mm * 10) / 10;
      const c = [q.x + q.w / 2, q.y + q.d / 2]; c[G.i] += mm;
      G.value = onPlate(q, c);
      bed.mark(((ctx.state().beds || [])[shown]?.placed || []).filter(x => x.id === picked).map(x => x === q ? { ...x, x: G.value[0] - q.w / 2, y: G.value[1] - q.d / 2 } : x));
      hint.textContent = K.AXES.label[G.i] + ' ' + r1(G.value[G.i]) + ' mm';
    } else {
      const a = Math.atan2(m[1] - G.basis.s[1], m[0] - G.basis.s[0]);
      let d = a - G.ang; d = Math.atan2(Math.sin(d), Math.cos(d)); G.ang = a; G.acc += d;
      const deg = G.sg * G.acc * 180 / Math.PI;
      G.value = e.shiftKey ? Math.round(deg / 15) * 15 : Math.round(deg);
      hint.textContent = K.AXES.label[G.i] + ' ' + (G.value > 0 ? '+' : '') + G.value + '°';
    }
  };
  const gzUp = e => {
    const G = held;
    if (!G || e.pointerId !== G.pid) return;
    held = null; hint.hidden = true;
    // (15 Dec, the review) a click (under 5 px), or a drag the system cut off, changes nothing
    if (e.type !== 'pointerup' || G.moved < K.nav.CLICK || G.value == null || (G.k === 'r' && !G.value)) { update(); return; }
    const q = G.basis.q;
    run(null, async () => {          // (refused: the part back as it was)
      try {
        if (G.k === 'm') await placeOnBed(q, G.value);
        else await edit({ spin: { axis: G.i, deg: G.value }, copy: q.copy });          // (round the ring's own axis on the bed, however the part lies)
      } catch (err) { update(); throw err; }
    });
  };
  const gzEars = [['pointermove', gzMove], ['pointerup', gzUp], ['pointercancel', gzUp]];
  for (const [t, f] of gzEars) window.addEventListener(t, f);
  // the part itself dragged: with Move, around the build plate (14 Dec); with Scale, up or down (5 % steps). With Rotate its rings turn it; a drag
  // off the picked part turns the view
  bed.onDragStart = e => {
    if (busy || !['move', 'scale'].includes(tool) || !picked || e.button !== 0 || K.nav.pans(e)) return null;          // (15 Dec, the reviews: not while slicing or sending; a right, middle, Shift or a Mac's Ctrl drag pans, as everywhere)
    const at0 = bed.bedPoint(e.clientX, e.clientY), b = (ctx.state().beds || [])[shown], mine = (b?.placed || []).filter(q => q.id === picked);
    const q0 = mine.find(q => at0 && at0[0] >= q.x && at0[0] <= q.x + q.w && at0[1] >= q.y && at0[1] <= q.y + q.d);
    if (!q0) return null;
    const r = pickedRow(), y0 = e.clientY;
    let value = null, step = null;          // (step: the factor sent, from the part as it is then: choose)
    hint.hidden = false; hint.textContent = tool === 'move' ? 'Move it on the plate' : 'Drag up or down to scale it';
    return {
      move(ev) {
        if (tool === 'move') {
          const at = bed.bedPoint(ev.clientX, ev.clientY);
          if (!at || !at0) return;
          // (15 Dec) its middle held on the plate within the gap the packer keeps from its edge, where it prints (print_beds.anchors)
          value = onPlate(q0, [q0.x + q0.w / 2 + at[0] - at0[0], q0.y + q0.d / 2 + at[1] - at0[1]]);
          bed.mark(mine.map(q => q === q0 ? { ...q, x: value[0] - q0.w / 2, y: value[1] - q0.d / 2 } : q));
          hint.textContent = 'X ' + r1(value[0]) + '  Y ' + r1(value[1]) + ' mm';
        } else {
          step = Math.exp(-(ev.clientY - y0) * .006); value = Math.round(clamp((r?.scale || 1) * step, .1, 10) * 20) / 20;
          hint.textContent = 'Scale ' + Math.round(value * 100) + ' %';
        }
      },
      end(e, moved) {
        hint.hidden = true;
        // (15 Dec, the review) a click (under 5 px: a tap always moves a little), or a drag the system cut off (pointercancel), changes nothing
        const same = e?.type !== 'pointerup' || moved < K.nav.CLICK || value == null || (tool === 'scale' && value === (r?.scale || 1));
        if (same) { if (moved < K.nav.CLICK) pickedN = q0.copy; update(); return; }          // (a click on another copy picks that one)
        run(null, async () => {          // (refused: the outline back where the part is)
          try { await (tool === 'move' ? placeOnBed(q0, value) : edit({ scaleBy: step, copy: q0.copy })); }
          catch (err) { update(); throw err; }
        });
      } };
  };
  bed.onPick = (x, y) => {
    const b = (ctx.state().beds || [])[shown], hit = b && [...b.placed].reverse().find(q => x >= q.x && x <= q.x + q.w && y >= q.y && y <= q.y + q.d);
    picked = hit ? hit.id : ''; pickedN = hit ? hit.copy : 1; update();
  };
  // a double click on a part frames it, elsewhere the whole bed again (as Design's: a part flown to, or everything)
  bed.partAt = (x, y) => { const b = (ctx.state().beds || [])[shown]; return b && [...b.placed].reverse().find(q => x >= q.x && x <= q.x + q.w && y >= q.y && y <= q.y + q.d) || null; };

  // ---- the dock: the components it can print on the left, its controller on the right ----
  const halves = el('div', null, 'mm-dock'), partsBox = el('section', null, 'mm-parts'), list = el('ul', null, 'mm-list');
  partsBox.setAttribute('aria-label', 'Components on the bed'); partsBox.append(list);
  const control = el('section', null, 'mm-control'); control.setAttribute('aria-label', 'Slicer and printer');
  // (15 Dec: the slicer and the printer are two things, the printer's offline state not shown as the slicer's; a slice shows its progress) two
  // rows, each named: the slicer (ready, slicing with the time it has taken and a moving bar: the slicer API reports no percentage, done, failed,
  // off) and the printer
  const slicer = el('p', null, 'mm-slicer'), slicerWord = el('b', 'Ready'), waitBar = el('div', null, 'mm-bar mm-wait');
  slicer.innerHTML = K.icon('slice'); slicer.append(slicerWord); waitBar.append(el('i')); waitBar.hidden = true;
  waitBar.setAttribute('role', 'progressbar'); waitBar.setAttribute('aria-label', 'Slicing');
  const conn = el('p', null, 'mm-conn'), dot = el('i', null, 'mm-dot'), connWord = el('b', 'Checking…');
  conn.append(dot, connWord);
  const statusRow = (label, what) => { const r = el('div', null, 'mm-row'); r.append(el('span', label, 'mm-lab'), what); return r; };
  // (15 Dec) the print time on the printer's row: under the bar while it prints, the time left, when it ends, the layer
  const doing = el('p', '', 'mm-doing'), bar = el('div', null, 'mm-bar'), fill = el('i'), when = el('p', '', 'mm-when');
  bar.append(fill); bar.setAttribute('role', 'progressbar'); bar.setAttribute('aria-valuemin', '0'); bar.setAttribute('aria-valuemax', '100'); bar.setAttribute('aria-label', 'Progress');
  // (14 Dec: a single button on the right, one logical step at a time, with icons) ONE step button: Slice, then Print (Print again once sent);
  // while this project's print runs: Pause or Resume, and Stop, as icons beside it
  const acts = el('div', null, 'mm-acts'), say = el('p', '', 'mm-msg'); say.setAttribute('role', 'status');
  const step = el('button', null, 'btn primary mm-step'); step.type = 'button';
  const hold = iconButton('Pause', 'pause', 'ib mm-hold'), stop = iconButton('Stop the print', 'stop', 'ib mm-stop');
  acts.append(step, hold, stop);
  // (20 Dec) a slicer older than the builder needs: the step opens Settings at the slicer, where its Update is
  step.onclick = () => run(step, () => (step.dataset.step === 'print' ? printBed() : step.dataset.step === 'update' ? ctx.slicer?.(step) : sliceBed()));
  hold.onclick = () => run(hold, () => command(hold.dataset.cmd));
  stop.onclick = () => run(stop, async () => { if (await ctx.ask('Stop this print?', 'Stop the print')) await command('cancel'); });
  // (20 Dec: slicing needs no printer) the printer's row only once there is something to print or a print of this project runs; the slicer's
  // only when it has something to say (slicing, sliced, failed)
  const slicerRow = statusRow('Slicer', slicer), printerRow = statusRow('Printer', conn);
  control.append(slicerRow, waitBar, printerRow, doing, bar, when, acts, say);
  halves.append(partsBox, control);
  dock.append(halves); dock.classList.add('mm-on');
  if (title) title.textContent = 'Components';

  async function run(b, fn) {
    if (busy) return;
    say.className = 'mm-msg'; say.textContent = '';
    try { await fn(b); }
    catch (e) { if (!closed) { busy = ''; say.className = 'mm-msg mm-bad'; say.textContent = e.message; paint(last); } }
  }
  // the job the printer is printing, when this project sent it ('oe-<job>.gcode': workshop.py dispatch_print)
  function ourJob(st) {
    const m = /^oe-([0-9a-f]{24})\.gcode$/.exec(st?.file || '');
    return m ? (ctx.state().jobs || []).find(j => j.id === m[1]) || null : null;
  }
  // the bed's live job (workshop_job: starting, slicing, ready = sliced and its G-code checked, sending, sent, check printer)
  const jobOf = b => b ? (ctx.state().jobs || []).find(j => j.stamp === b.stamp && !['failed', 'cancelled'].includes(j.state)) || null : null;
  // Slice: the bed shown, by the workshop's slicer; its G-code is checked (validate_gcode) when the slice comes back
  // (15 Dec: a slice could not be told failed from still working) the slice of the bed shown is watched until it is done or failed, also one
  // started before this page was opened or left: update() picks it up; one at a time; the slicer row counts its time
  let startingSlice = false, watching = '';
  const gaveUp = new Set();          // (a job whose watch failed: not taken up again by itself; Slice tries again)
  async function sliceBed() {
    const b = (ctx.state().beds || [])[shown];
    if (!b) return;
    startingSlice = true; paint(last);
    let job;
    const was = !!ctx.state().sliceUpdate;
    // (20 Dec) a slice refused at once is read again with the plan, so the step says what now; refused by this computer's own slicer as older
    // than the builder needs, the step itself says Update the slicer: no message besides it
    try { job = jobOf(b) || { id: (await ctx.api('slice', { bed: shown, stamp: b.stamp })).id, state: 'starting' }; }
    catch (e) { await ctx.refresh().catch(() => {}); if (!was && ctx.state().sliceUpdate) return; throw e; }
    finally { startingSlice = false; }
    gaveUp.delete(job.id);
    await ctx.refresh();
    await watch(job);
  }
  // (15 Dec, the review: one status read that failed froze the row on 'Slicing' and kept Slice off) a read that fails is tried again (2, 4,
  // 8 s); a slicer still not answering then is said so, the plan read again (a slice it marked failed shows Failed), and Slice tries again
  const silent = new Map();          // (job: what the last read said when the slicer stopped answering)
  async function watch(job) {
    if (watching === job.id) return;
    watching = job.id; silent.delete(job.id);
    try {
      let misses = 0;
      while (!closed && ['starting', 'slicing'].includes(job.state)) {
        await sleep(misses ? 1000 * 2 ** misses : 1200);
        if (closed || watching !== job.id) return;
        try { job = { ...job, ...(await ctx.api('poll', { id: job.id })) }; misses = 0; }
        catch (e) { if (++misses > 3) { gaveUp.add(job.id); silent.set(job.id, e.message || 'No answer.'); if (!closed) await ctx.refresh(); throw e; } }
      }
    } finally { if (watching === job.id) watching = ''; }
    if (!closed) await ctx.refresh();
    if (job.state === 'failed') throw Error(job.message || 'The slice failed: slice it again.');
  }
  // the slicer row: off, ready, slicing (its time), not answering, sliced (the print's time, while it waits to print: what comes after is the
  // printer's row), failed (why)
  function paintSlicer() {
    if (closed) return;
    const data = ctx.state(), b = (data.beds || [])[shown], bj = jobOf(b), newest = b ? (data.jobs || []).find(j => j.stamp === b.stamp) : null;
    const sec = bj?.created ? Math.max(0, Math.round(Date.now() / 1000 - bj.created)) : 0, slicing = bj && ['starting', 'slicing'].includes(bj.state);
    const [state, word, why] = !data.canSlice ? ['off', 'Off', '']
      : startingSlice ? ['busy', 'Starting…', '']
      : slicing && gaveUp.has(bj.id) ? ['bad', 'Not answering', silent.get(bj.id) || '']
      : slicing ? ['busy', 'Slicing · ' + Math.floor(sec / 60) + ':' + String(sec % 60).padStart(2, '0'), '']
      : bj ? ['done', 'Sliced' + (bj.printTime ? ' · ' + K.duration(bj.printTime) + ' print' + (bj.grams ? ' · ' + Math.round(bj.grams) + ' g' : '')
        : bj.state === 'ready' && bj.message ? ' · ' + bj.message + ' print' : ''), '']          // (15 Dec: the file's own time and filament, kept once sent)
      : newest?.state === 'failed' && !(newest.oldSlicer && !data.sliceOutdated) ? ['bad', 'Failed', newest.message || '']          // (an old slicer's refusal, once it is updated: history)
      : ['idle', 'Ready', ''];
    slicer.dataset.state = state; slicerWord.textContent = word; slicer.title = why; waitBar.hidden = state !== 'busy';
    slicerRow.hidden = state === 'idle' || state === 'off';
  }
  const ticker = setInterval(paintSlicer, 1000);
  // Print: the sliced bed uploaded and started (dispatch_print checks it again first); a bed printed before: the same checked file again
  async function printBed() {
    const b = (ctx.state().beds || [])[shown], p = printer(), job = jobOf(b);
    if (!b || !p || !job) return;
    const name = b.filament?.name, loaded = name && name !== b.material ? b.material + ' (' + name + ')' : b.material;          // (16 Dec: the material it was sliced with, by its name)
    if (!(await ctx.ask('Start bed ' + (shown + 1) + ' on ' + p.name + ' with ' + loaded + ' loaded and the bed clear?', 'Start'))) return;
    busy = 'Sending to the printer…'; paint(last);
    try { await ctx.api('printer', { id: job.id, command: job.state === 'sent' ? 'repeat' : 'print' }); }
    finally { busy = ''; }
    await ctx.refresh();
    await tick();
  }
  async function command(cmd) {
    const job = ourJob(last);
    if (!job) throw Error('This printer is printing a file this project did not send.');
    busy = { pause: 'Pausing…', resume: 'Resuming…', cancel: 'Stopping…' }[cmd]; paint(last);
    try { await ctx.api('printer', { id: job.id, command: cmd }); }
    finally { busy = ''; }
    await tick();
  }

  // ---- what the controller shows: its connection (green: Connected), what it does and how far, which buttons apply ----
  function paint(st) {
    if (closed) return;
    last = st;
    const on = !!st?.connected, job = on ? ourJob(st) : null, state = String(st?.state || '').toLowerCase(), data = ctx.state();
    dot.classList.toggle('on', on); connWord.textContent = st ? (on ? 'Connected' : 'Offline') : 'Checking…';
    conn.dataset.state = st ? (on ? 'on' : 'off') : '';
    const pct = on && /print|paus|complete/.test(state) ? Math.max(0, Math.min(100, Math.round(st.progress || 0))) : null;
    // (14 Dec) which bed of this project it prints, also when another bed is shown
    const jobBed = job ? (data.beds || []).findIndex(b => b.stamp === job.stamp) : -1;
    doing.textContent = busy || (!st ? '' : !on ? st.reason || '' : (DOING[state] || state || 'Ready') + (/print|paus/.test(state) && !job ? ' · a file this project did not send'
      : /print|paus/.test(state) && job ? (jobBed >= 0 ? ' · bed ' + (jobBed + 1) : ' · a bed of this project') : '') + (pct != null ? ' · ' + pct + ' %' : ''));
    // the step: while this project's print runs, Pause or Resume and Stop; else Slice the bed shown, then Print it
    const b = (data.beds || [])[shown], mine = job && ['printing', 'paused'].includes(state), bedJob = jobOf(b);
    const free = !!b && !!data.canSlice && !b.sliceBlock;          // (16 Dec: a bed that cannot slice yet says why: its material to check, its Cura project to add)
    // (20 Dec: slicing needs no printer) the printer's row, what it does, its progress and times: only once there is something to print
    const toPrint = !!busy || !!mine || (!!job && /print|paus/.test(state)) || (!!bedJob && !['starting', 'slicing'].includes(bedJob.state));
    printerRow.hidden = !toPrint; doing.hidden = !toPrint;
    bar.hidden = pct == null || !toPrint; fill.style.width = (pct || 0) + '%'; bar.setAttribute('aria-valuenow', String(pct || 0));
    when.textContent = !busy && on && /print|paus/.test(state) ? K.printTimes(st) : ''; when.hidden = !when.textContent || !toPrint;
    // (20 Dec) this computer's own slicer needs its Update (a bed sliced with a profile the builder makes: a profile set by hand still slices)
    const old = !!data.sliceUpdate && !!data.canSlice && !!b?.cura && (!bedJob || gaveUp.has(bedJob.id));
    const [label, icon, kind, ready] = mine ? [] : busy ? [busy, 'print', '', false] : startingSlice ? ['Slicing…', 'slice', '', false]
      : old ? ['Update the slicer', 'again', 'update', !!ctx.slicer]
      : !bedJob ? ['Slice', 'slice', 'slice', free]
      : ['starting', 'slicing'].includes(bedJob.state) ? (gaveUp.has(bedJob.id) ? ['Slice', 'slice', 'slice', free] : ['Slicing…', 'slice', '', false])
      : bedJob.state === 'ready' ? ['Print', 'print', 'print', on && IDLE.has(state)]
      : bedJob.state === 'sent' ? ['Print again', 'print', 'print', on && IDLE.has(state)]
      : ['Check the printer', 'print', '', false];
    step.hidden = !!mine;
    if (!mine) { step.innerHTML = K.icon(icon); step.append(label); step.dataset.step = kind; step.disabled = !ready; }
    hold.hidden = stop.hidden = !mine;
    if (mine) {
      const paused = state === 'paused';
      hold.dataset.cmd = paused ? 'resume' : 'pause'; hold.innerHTML = K.icon(paused ? 'play' : 'pause');
      hold.title = paused ? 'Resume' : 'Pause'; hold.setAttribute('aria-label', hold.title);
      hold.disabled = stop.disabled = !!busy;
      // (as the Clarvis app: the layers shown follow the print's progress; the owner's own slider position wins)
      if (!touchedLayer && !pathBar.hidden && pct != null && job.stamp === b?.stamp) { const n = Math.max(1, Math.round(+layer.max * pct / 100)); layer.value = String(n); bed.show({ layer: n }); layerText.textContent = 'Layer ' + n + ' / ' + layer.max; }
    }
    // (20 Dec: a failed slice says why on the page, not in a tooltip; an old slicer: its button says it)
    const newest = b ? (data.jobs || []).find(j => j.stamp === b.stamp) : null;
    note = !b || old ? '' : !data.canSlice ? 'Turn on the slicer in Settings > Workshop to slice.' : (!bedJob || gaveUp.has(bedJob.id)) && b.sliceBlock ? b.sliceBlock
      : !bedJob && newest?.state === 'failed' && !(newest.oldSlicer && !data.sliceOutdated) ? newest.message || ''          // (an old slicer's refusal, once it takes slices again: history)
      : bedJob?.state === 'ready' && !on ? 'Sliced. The printer is offline: turn it on to print.'
      : bedJob && ['sending', 'check printer'].includes(bedJob.state) ? 'The last send was not confirmed: check the printer.' : '';
    if (!say.classList.contains('mm-bad')) say.textContent = note;
    paintSlicer();
  }
  async function tick() {
    const id = ++poll;
    let st;
    try { st = await ctx.status(ctx.printer); } catch (e) { st = { connected: false, reason: e.message }; }
    if (!closed && id === poll) paint(st);
    return st;
  }
  (async function loop() { while (!closed) { await tick(); await sleep(2000); } })();

  // ---- the plan as it is now: the slicing settings, the components, the bed ----
  function update() {
    if (closed) return;
    const data = ctx.state(), p = printer();
    if (!p) { close(false); return; }          // (removed meanwhile in Settings)
    name.textContent = p.name;
    const beds = data.beds || [];
    // (15 Dec) the part picked stays in sight: moved (its pin is on its group's first bed), turned or scaled onto another bed, that bed is shown
    if (picked && !(beds[shown]?.placed || []).some(q => q.id === picked)) { const i = beds.findIndex(x => x.placed.some(q => q.id === picked)); if (i >= 0) shown = i; }
    shown = Math.max(0, Math.min(shown, beds.length - 1));
    stage.dataset.version = String(data.partVersion ?? '');          // (the plan the bed shows, for the checks: check_ux_printer_page.mjs)
    const b = beds[shown], own = data.settings || {};
    more.title = 'Settings of ' + p.name; more.setAttribute('aria-label', more.title);
    // (19 Dec) the Slicing of the bed shown: its filament, its levels, its values as it prints (the owner's own: bold); its last slice's
    // figures are the slicer row's (20 Dec, the review: shown once)
    sp.update({ panel: data.slicing || {}, settings: own, printer: p, bed: b });
    reset.hidden = !Object.keys(own).length;
    // its beds: each a card with its parts' footprints at the bed's scale (print_beds.nest: x, y, w, h in mm from the lower-left corner)
    bedsBox.replaceChildren(...beds.map((bed, i) => {
      const li = el('li'), card = el('button', null, 'mm-bedcard'); card.type = 'button'; card.setAttribute('aria-pressed', String(i === shown));
      const [W, H] = p.volume, ns = 'http://www.w3.org/2000/svg', pic = document.createElementNS(ns, 'svg');
      pic.setAttribute('viewBox', '0 0 ' + W + ' ' + H); pic.setAttribute('aria-hidden', 'true');
      for (const q of bed.placed) {
        const rect = document.createElementNS(ns, 'rect');
        for (const [k, v] of Object.entries({ x: q.x, y: H - q.y - q.d, width: q.w, height: q.d })) rect.setAttribute(k, String(v));          // (d: its depth on the bed; h is its height)
        pic.append(rect);
      }
      const n = bed.placed.length;
      card.append(pic, el('b', 'Bed ' + (i + 1)), el('small', bed.material + (bed.prototype ? ' prototype' : '') + ' · ' + n + (n === 1 ? ' part' : ' parts')));
      card.onclick = () => { picked = ''; shown = i; update(); };
      li.append(card); return li;
    }));
    if (!beds.length) bedsBox.append(el('li', 'None yet', 'mm-none'));
    // the dock's list: the parts on the bed shown, each as it lies (Auto: code finds its best face; a design's face keeps its reason) and its
    // copies, removed with its cross; under them, a component chosen to print that cannot go on a bed, with why
    const focused = document.activeElement?.closest?.('.mm-part')?.dataset.part;
    const rowOf = new Map((data.rows || []).map(row => [row.id, row])), here = new Map();
    for (const q of b?.placed || []) here.set(q.id, (here.get(q.id) || 0) + 1);
    const items = [...here].map(([id, copies]) => {
      const row = rowOf.get(id), li = el('li', null, 'mm-part'); li.dataset.part = id;
      if (!row) return li;
      // (20 Dec: said once) its material is the bed's Filament, above: a row names only a prototype and its copies
      const words = el('span'), tag = [row.prototype ? 'Prototype' : '', copies > 1 ? '×' + copies : ''].filter(Boolean).join(' · ');
      words.append(el('b', row.name)); if (tag) words.append(el('small', tag));
      const lies = el('select', null, 'mm-face'); lies.setAttribute('aria-label', 'How ' + row.name + ' lies on the bed');
      for (const [v, t] of FACES) lies.add(new Option(t === 'Auto' ? 'Auto' : 'On its ' + t.toLowerCase(), v));
      lies.value = row.face; lies.title = row.buildReason || 'The face it lies on';
      lies.onchange = () => run(lies, () => queue(async () => { const now = (ctx.state().rows || []).find(x => x.id === row.id); if (now) await choose(now, true, lies.value); }));
      const off = iconButton('Take ' + row.name + ' off the bed', 'remove', 'ib mfg-tool'); off.onclick = () => run(off, () => queue(async () => { const now = (ctx.state().rows || []).find(x => x.id === row.id); if (now) await choose(now, false); }));
      li.append(words, lies, off); return li;
    });
    const stuck = (data.rows || []).filter(row => row.selected && row.reason);
    if (stuck.length) {
      items.push(el('li', 'Not on a bed', 'mm-part mm-head'));
      for (const row of stuck) { const li = el('li', null, 'mm-part mm-cannot'), w = el('span'); w.append(el('b', row.name), el('small', row.reason)); li.append(w); items.push(li); }
    }
    list.replaceChildren(...items);
    if (!items.length) list.append(el('li', 'Nothing on this bed.', 'mm-part mm-cannot'));
    if (focused) list.querySelector('.mm-part[data-part="' + CSS.escape(focused) + '"] select')?.focus({ preventScroll: true });
    // the bed: its size, which of several, its parts (bed.stl)
    bedNav.hidden = false; prev.hidden = next.hidden = beds.length < 2;
    prev.disabled = shown <= 0; next.disabled = shown >= beds.length - 1;
    bedText.textContent = (beds.length > 1 ? 'Bed ' + (shown + 1) + ' of ' + beds.length + ' · ' : '') + p.volume.slice(0, 2).join(' × ') + ' mm';
    empty.hidden = !!b;
    const want = b ? b.stamp : '';
    if (want !== stamp || bed.size !== p.volume.join()) {
      stamp = want;
      bed.set(p.volume, null, b?.filamentColor);
      if (b) fetch(ctx.stl(b.stamp)).then(res => res.ok ? res.arrayBuffer() : null).then(buf => { if (!closed && stamp === want && buf) { bed.set(p.volume, buf, b.filamentColor); loadPath(true); } }).catch(() => {});
    }
    // the part picked: its copies outlined on the bed, the tool's fly-out and gizmo on it (a part no longer on this bed lets go)
    const row = picked && (b?.placed || []).some(q => q.id === picked) ? pickedRow() : null;
    if (!row) picked = '';
    stage.dataset.picked = picked;          // (for the checks: check_ux_printer_page.mjs)
    bed.mark(row ? b.placed.filter(q => q.id === picked) : []);
    const key = tool + '|' + picked + '|' + pickedN;
    if (key !== flyKey) { flyKey = key; flyUI(); } else flyVals();
    drawGizmo();
    loadPath(false);
    // (15 Dec) a slice of this bed still running (started before, or before the page was left): watched again until it is done
    const sj = jobOf(b);
    if (sj && ['starting', 'slicing'].includes(sj.state) && watching !== sj.id && !gaveUp.has(sj.id))
      watch(sj).catch(e => { if (!closed) { say.className = 'mm-msg mm-bad'; say.textContent = e.message; paint(last); } });
    paint(last);
  }
  // (14 Dec) the bed sliced: its G-code drawn on it (bedView.gcode, parseGcode); a new slice, a new bed: drawn again
  let pathJob = '', touchedLayer = false;
  function loadPath(again) {
    const bj = jobOf((ctx.state().beds || [])[shown]), id = bj && ['ready', 'sent', 'sending', 'check printer'].includes(bj.state) ? bj.id : '';
    if (id === pathJob && !again) return;
    pathJob = id; touchedLayer = false; bed.gcode(null); pathBar.hidden = true;
    if (!id) return;
    fetch(ctx.gcode(id)).then(r => r.ok ? r.text() : null).then(text => {
      if (closed || pathJob !== id || !text) return;
      const pr = printer(), n = bed.gcode(text, pr?.origin === 'center' ? [pr.volume[0] / 2, pr.volume[1] / 2] : [0, 0]);
      layer.max = String(Math.max(1, n)); layer.value = String(n); bed.show({ layer: n, model: modelBox.checked, travel: travelBox.checked });
      layerText.textContent = 'Layer ' + n + ' / ' + n; pathBar.hidden = !n;
    }).catch(() => {});
  }
  // a component on the bed or off it, lying on another face, turned, scaled or moved (workshop.py change: part keeps what a change leaves out),
  // built on the part as the page has it (read again after each change: queue); a turn or a scale given as a step (turnBy, scaleBy) is taken
  // from it, a moved copy's place (place: its copy, its middle, its bed in its group) goes in with the other copies' places. (15 Dec, the review)
  // The first time the owner sets how a part lies, a quarter turn the packer had given it (its copy's rotate) goes into its own turn, so it keeps
  // its look, and from then on the packer gives it none (print_beds.owned); reset gives its turn, size and places back to code. Changed elsewhere
  // meanwhile (the agent's printing tool, another device: 409), it is built again on the part read now and sent once more (fresh)
  async function choose(row, on, face, extra = {}) {
    await fresh(() => {
      const r = rowOf(row.id) || row, deg = v => ((Math.round(v) % 360) + 360) % 360;
      const choice = { selected: on, prototype: !!r.prototype, qty: r.qty, face: face ?? r.face, preset: r.preset, material: r.prototype ? r.material || '' : '' };
      for (const k of extra.clear || []) choice[k] = null;          // (15 Dec: given back to code: its angles, or its size)
      // (15 Dec) built when its turn comes, from the part as it is then (the review: an X then a Y typed fast put the X back). Its turn about Z
      // typed as the copy lies (a quarter the packer gave that copy is that copy's own: workshop.py keeps it, quarters); its tilt about X or Y
      // typed; a ring's step about the bed's axis it is drawn round, composed with how the part lies (spin); its size
      const quarter = (lyingOf(r.id, extra.copy)?.rotate ? 90 : 0);
      if (extra.turn != null) choice.turn = deg(extra.turn - quarter);
      if (extra.tiltAxis != null) { const t = (r.tilt || [0, 0]).slice(); t[extra.tiltAxis] = deg(extra.tiltValue); choice.tilt = t; }
      if (extra.spin) { const a = anglesOf(spun(r, extra.spin.axis, extra.spin.deg, quarter)); choice.tilt = [deg(a[0]), deg(a[1])]; choice.turn = deg(a[2]); }
      if (extra.scale != null || extra.scaleBy != null) choice.scale = extra.scaleBy != null ? Math.round(clamp((r.scale || 1) * extra.scaleBy, .1, 10) * 20) / 20 : extra.scale;
      if (extra.scaleMm) { const q = lyingOf(r.id, extra.copy), size = q ? [q.w, q.d, q.h][extra.scaleMm.axis] : 0;
        if (size > 0) choice.scale = Math.round(clamp((r.scale || 1) * extra.scaleMm.mm / size, .1, 10) * 10000) / 10000; }
      return ctx.api('part', { version: ctx.state().partVersion, part: r.id, choice });
    });
    await ctx.refresh();
  }
  // a copy as the bed shows it; how it lies: its part's turn, and a quarter more when that copy lies turned (the packer's, or its own kept one)
  const lyingOf = (id, copy = 1) => (ctx.state().beds || []).flatMap(b => b.placed).find(q => q.id === id && q.copy === copy) || null;
  function turnSeen(r, copy = 1) { return r ? ((r.turn || 0) + (lyingOf(r.id, copy)?.rotate ? 90 : 0)) % 360 : 0; }
  // (15 Dec, the review: a ring turned a tilted part about its own tilted axis) how a part lies as a rotation, R = Ry(tilt Y) · Rx(tilt X) ·
  // Rz(turn) (print_beds.shape), a ring's step about the bed's axis it is drawn round composed onto it (a copy's own quarter kept apart), and
  // the angles of a rotation read back in that order
  const rot = (axis, d) => { const a = d * Math.PI / 180, c = Math.cos(a), s = Math.sin(a);
    return axis === 0 ? [[1, 0, 0], [0, c, -s], [0, s, c]] : axis === 1 ? [[c, 0, s], [0, 1, 0], [-s, 0, c]] : [[c, -s, 0], [s, c, 0], [0, 0, 1]]; };
  const mm3 = (A, B) => A.map(row => [0, 1, 2].map(j => row[0] * B[0][j] + row[1] * B[1][j] + row[2] * B[2][j]));
  function spun(r, axis, d, quarter) {
    const t = r.tilt || [0, 0], R = mm3(rot(1, t[1]), mm3(rot(0, t[0]), rot(2, r.turn || 0)));
    return mm3(rot(2, -quarter), mm3(rot(axis, d), mm3(rot(2, quarter), R)));
  }
  function anglesOf(R) {          // [tilt X, tilt Y, turn] in degrees
    const D = 180 / Math.PI, sa = -R[1][2];
    if (Math.abs(sa) > .99999) return [sa > 0 ? 90 : -90, (sa > 0 ? Math.atan2(R[0][1], R[0][0]) : Math.atan2(-R[0][1], R[0][0])) * D, 0];
    return [Math.asin(sa) * D, Math.atan2(R[0][2], R[2][2]) * D, Math.atan2(R[1][0], R[1][1]) * D];
  }
  // (14 Dec) two changes in a row: the second was sent with the plan's version before the first came back (409, 'Settings changed on another
  // device'); it is sent again once over the plan read now
  async function fresh(save) {
    try { return await save(); }
    catch (e) { if (e.status !== 409) throw e; await ctx.refresh(); return save(); }
  }
  function close(focusBack) {
    if (closed) return;
    closed = true; poll++; clearInterval(ticker); document.removeEventListener('keydown', onKey); sp.close();
    for (const [t, f] of gzEars) window.removeEventListener(t, f);
    panel.remove(); left.classList.remove('mm-on');
    stage.remove(); bed.dispose(); document.body.classList.remove('in-machine');
    halves.remove(); dock.classList.remove('mm-on');
    if (title) title.textContent = oldTitle;
    window.BoardViewer?.pause?.(false);
    ctx.onBack(focusBack);
  }
  update();
  return { update, close: () => close(false), id: ctx.printer, paint, get shown() { return shown; }, bedStats: () => bed.stats() };
}

// ---- the bed in 3D: its plate at the printer's size (a 10 mm grid, 50 mm lines darker), its build volume's outline, the parts from bed.stl; drag
// turns it, the wheel zooms, a right drag (or Shift) moves it, a double click frames it again. WebGL, drawn only when something changed ----
function bedView(canvas, stage) {
  const gl = canvas.getContext('webgl', { antialias: true });
  let volume = [220, 220, 250], top = 0, color = null, parts = null, lines = null, plate = null, frame = null, tris = 0, dirty = true, raf = 0;
  // (15 Dec: a two-finger drag moved the opposite way; one interaction everywhere) the camera as the main 3D view's: its yaw and pitch in a Y-up
  // frame taken into the bed's Z-up world, turned, moved and zoomed by the same code (ui-kit.js UIKit.nav)
  const cam = { yaw: 2.1, pitch: .62, dist: 600, target: [110, 110, 0] }, FOV = .62;
  const axes = () => K.nav.axes(cam.yaw, cam.pitch, K.nav.zUp);          // ([right, up, towards the eye, up hint])
  const viewOf = aspect => { const A = axes(), t = cam.target, eye = t.map((v, i) => v + A[2][i] * cam.dist);
    return { A, eye, m: mul(perspective(FOV, aspect, Math.max(1, cam.dist / 100), cam.dist * 8), lookAt(eye, t, A[3])) }; };
  const api = { size: '', set, dispose, stats: () => ({ triangles: tris, volume: volume.slice(), top }) };
  if (!gl) { stage.classList.add('mm-nogl'); return Object.assign(api, { set(vol) { api.size = vol.join(); }, dispose() {} }); }
  const prog = program(gl, 'attribute vec3 p;attribute vec3 n;uniform mat4 m;uniform vec3 l;varying float s;void main(){s=abs(dot(normalize(n),l));gl_Position=m*vec4(p,1.0);}',
    'precision mediump float;uniform vec3 c;uniform float k;uniform float a;varying float s;void main(){gl_FragColor=vec4(c*(k>0.5?0.38+0.62*s:1.0),a);}');
  const at = { p: gl.getAttribLocation(prog, 'p'), n: gl.getAttribLocation(prog, 'n'), m: gl.getUniformLocation(prog, 'm'), l: gl.getUniformLocation(prog, 'l'),
    c: gl.getUniformLocation(prog, 'c'), k: gl.getUniformLocation(prog, 'k'), a: gl.getUniformLocation(prog, 'a') };
  // (14 Dec) the sliced bed's toolpaths (parseGcode): printed red, support yellow, travel cyan as in the Clarvis app; up to a layer; the parts a ghost
  let path = null;
  const show = { model: true, travel: false, layer: Infinity };
  // (15 Dec) the paths where the G-code puts them: since the corner particles (print_beds.anchors) the slicer moves nothing, so the paths and the
  // parts meet as they print; a printer whose G-code's 0,0 is the plate's middle (origin 'center') is offset by half the plate. (Until 15 Dec the
  // paths' box was laid on the parts' box, which a start macro's purge line at the plate's edge pulled aside.)
  api.gcode = (text, origin = [0, 0]) => {
    if (path) for (const k of ['ext', 'sup', 'trav']) drop(path[k]);
    path = null;
    if (text) {
      const g = parseGcode(text), [dx, dy] = origin;
      const shift = a => { const f = new Float32Array(a); for (let i = 0; i < f.length; i += 3) { f[i] += dx; f[i + 1] += dy; } return f; };
      path = { ext: buffer(shift(g.ext)), sup: buffer(shift(g.sup)), trav: buffer(shift(g.trav)), ends: g.ends, layers: g.layers };
    }
    stage.dataset.layers = String(path ? path.layers : 0);
    redraw();
    return path ? path.layers : 0;
  };
  api.show = o => { Object.assign(show, o); redraw(); };
  function buffer(pos, nrm) {
    const b = { count: pos.length / 3, p: gl.createBuffer(), n: gl.createBuffer() };
    gl.bindBuffer(gl.ARRAY_BUFFER, b.p); gl.bufferData(gl.ARRAY_BUFFER, pos, gl.STATIC_DRAW);
    gl.bindBuffer(gl.ARRAY_BUFFER, b.n); gl.bufferData(gl.ARRAY_BUFFER, nrm || new Float32Array(pos.length), gl.STATIC_DRAW);
    return b;
  }
  const drop = b => { if (b) { gl.deleteBuffer(b.p); gl.deleteBuffer(b.n); } };
  function set(vol, stl, filament) {
    const size = vol.join();
    if (size !== api.size) {          // a new printer size: the plate, its grid and outline, framed again
      api.size = size; volume = vol.slice();
      const [w, d, h] = volume, g = [], major = [];
      for (let x = 0; x <= w + 1e-6; x += 10) (x % 50 ? g : major).push(x, 0, .05, x, d, .05);
      for (let y = 0; y <= d + 1e-6; y += 10) (y % 50 ? g : major).push(0, y, .05, w, y, .05);
      drop(plate); drop(lines); drop(frame);
      plate = buffer(new Float32Array([0, 0, -.3, w, 0, -.3, w, d, -.3, 0, 0, -.3, w, d, -.3, 0, d, -.3]), new Float32Array(18).map((_, i) => i % 3 === 2 ? 1 : 0));
      lines = { minor: buffer(new Float32Array(g)), major: buffer(new Float32Array(major)) };
      const e = [0, 0, .1, w, 0, .1, w, 0, .1, w, d, .1, w, d, .1, 0, d, .1, 0, d, .1, 0, 0, .1], up = [];
      for (const [x, y] of [[0, 0], [w, 0], [w, d], [0, d]]) up.push(x, y, 0, x, y, h);
      for (const [a, b] of [[[0, 0], [w, 0]], [[w, 0], [w, d]], [[w, d], [0, d]], [[0, d], [0, 0]]]) up.push(a[0], a[1], h, b[0], b[1], h);
      frame = { edge: buffer(new Float32Array(e)), box: buffer(new Float32Array(up)) };
      top = 0; reset();
    }
    color = /^#[0-9a-f]{6}$/i.test(filament || '') ? filament.slice(1).match(/../g).map(x => parseInt(x, 16) / 255) : null;
    drop(parts); parts = null; tris = 0;
    if (stl && stl.byteLength >= 84) {
      const dv = new DataView(stl), n = Math.min(dv.getUint32(80, true), Math.floor((stl.byteLength - 84) / 50));
      const pos = new Float32Array(n * 9), nrm = new Float32Array(n * 9);
      let zmax = 0;
      for (let i = 0; i < n; i++) {
        const o = 84 + i * 50, nx = dv.getFloat32(o, true), ny = dv.getFloat32(o + 4, true), nz = dv.getFloat32(o + 8, true);
        for (let j = 0; j < 9; j++) { pos[i * 9 + j] = dv.getFloat32(o + 12 + j * 4, true); nrm[i * 9 + j] = [nx, ny, nz][j % 3]; }
        zmax = Math.max(zmax, pos[i * 9 + 2], pos[i * 9 + 5], pos[i * 9 + 8]);
      }
      parts = buffer(pos, nrm); tris = n; top = zmax;
    }
    stage.dataset.triangles = String(tris);          // (what the bed shows, for the checks: check_ux_printer_page.mjs)
    dirty = true; schedule();
  }
  function reset() {
    const [w, d, h] = volume, r = .5 * Math.hypot(w, d, h);          // (the whole build volume in view, as a slicer shows it)
    const aspect = Math.max(.3, canvas.clientWidth / Math.max(1, canvas.clientHeight)), fov = FOV, half = Math.min(fov / 2, Math.atan(Math.tan(fov / 2) * aspect));
    Object.assign(cam, { yaw: 2.1, pitch: .5, dist: .98 * r / Math.sin(half), target: [w / 2, d / 2, h * .32] });
    dirty = true; schedule();
  }
  function colors() {
    const cs = getComputedStyle(stage), rgb = v => { const s = cs.getPropertyValue(v).trim(); let m = /^#([0-9a-f]{3}|[0-9a-f]{6})$/i.exec(s);
      if (m) { const h = m[1].length === 3 ? m[1].replace(/./g, c => c + c) : m[1]; return h.match(/../g).map(x => parseInt(x, 16) / 255); }
      m = /rgba?\(([^)]+)\)/.exec(s); return m ? m[1].split(/[ ,/]+/).slice(0, 3).map(x => +x / 255) : [.5, .5, .5]; };
    return { bg: rgb('--bg'), plate: rgb('--soft'), minor: rgb('--line'), major: rgb('--muted'), edge: rgb('--ink') };
  }
  function draw() {
    raf = 0;
    const dpr = Math.min(2, window.devicePixelRatio || 1), W = Math.max(1, Math.round(canvas.clientWidth * dpr)), H = Math.max(1, Math.round(canvas.clientHeight * dpr));
    if (canvas.width !== W || canvas.height !== H) { canvas.width = W; canvas.height = H; }
    const c = colors();
    gl.viewport(0, 0, W, H); gl.clearColor(c.bg[0], c.bg[1], c.bg[2], 1); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT);
    gl.enable(gl.DEPTH_TEST); gl.useProgram(prog);
    const t = cam.target, { eye, m } = viewOf(W / H);
    gl.uniformMatrix4fv(at.m, false, m);
    const dir = norm([eye[0] - t[0] - 40, eye[1] - t[1] + 30, eye[2] - t[2] + 120]);
    gl.uniform3fv(at.l, dir);
    const paint = (b, rgb, mode, lit, count = b?.count, alpha = 1) => {
      if (!b || !count) return;
      gl.uniform3fv(at.c, rgb); gl.uniform1f(at.k, lit ? 1 : 0); gl.uniform1f(at.a, alpha);
      gl.bindBuffer(gl.ARRAY_BUFFER, b.p); gl.enableVertexAttribArray(at.p); gl.vertexAttribPointer(at.p, 3, gl.FLOAT, false, 0, 0);
      gl.bindBuffer(gl.ARRAY_BUFFER, b.n); gl.enableVertexAttribArray(at.n); gl.vertexAttribPointer(at.n, 3, gl.FLOAT, false, 0, 0);
      gl.drawArrays(mode, 0, Math.min(count, b.count));
    };
    const below = eye[2] < 0;          // (14 Dec: from under the plate: the plate see-through, what lies on it seen from below)
    if (below) { gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false); }
    paint(plate, c.plate, gl.TRIANGLES, false, plate?.count, below ? .3 : 1);
    if (below) { gl.depthMask(true); gl.disable(gl.BLEND); }
    paint(lines?.minor, c.minor, gl.LINES, false); paint(lines?.major, mix(c.minor, c.major, .45), gl.LINES, false);
    paint(frame?.box, mix(c.bg, c.major, .35), gl.LINES, false); paint(frame?.edge, mix(c.major, c.edge, .5), gl.LINES, false);
    let pc = color || [.929, .384, .118];
    const lum = v => .2126 * v[0] + .7152 * v[1] + .0722 * v[2];
    if (lum(c.bg) < .3 && lum(pc) < .35) pc = mix(pc, [1, 1, 1], .32);          // (a dark filament on the dark theme, a white one on the light: lifted to be seen)
    else if (lum(c.bg) > .7 && lum(pc) > .85) pc = mix(pc, [0, 0, 0], .25);
    paint(marks, c.edge, gl.LINES, false);          // (the picked part's outline on the plate)
    if (!path) { paint(parts, pc, gl.TRIANGLES, true); return; }
    // the toolpaths up to the layer shown, then the parts as a ghost over them (or hidden)
    const L = Math.min(show.layer, path.layers) - 1, upto = k => L < 0 ? 0 : path.ends[k][L];
    paint(path.ext, [1, .3, .3], gl.LINES, false, upto('ext'));
    paint(path.sup, [1, .8, .2], gl.LINES, false, upto('sup'));
    if (show.travel) paint(path.trav, [.2, .8, 1], gl.LINES, false, upto('trav'));
    if (show.model) {
      gl.enable(gl.BLEND); gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA); gl.depthMask(false);
      paint(parts, pc, gl.TRIANGLES, true, parts?.count, .22);
      gl.depthMask(true); gl.disable(gl.BLEND);
    }
  }
  function schedule() { if (!raf && dirty) raf = requestAnimationFrame(() => { dirty = false; draw(); api.onFrame?.(); }); }          // (onFrame: the gizmo follows the camera)
  const redraw = () => { dirty = true; schedule(); };
  let drag = null;
  // (14 Dec: a component selected by clicking on it) a click that does not move picks what lies under it on the bed (api.onPick with the bed
  // point: the ray from the eye through the pointer, met with the plate); its copies outlined (api.mark)
  function bedPoint(cx, cy) {
    const r = canvas.getBoundingClientRect(), { A, eye } = viewOf(r.width / Math.max(1, r.height)), [right, up] = A, f = A[2].map(v => -v);
    const k = Math.tan(FOV / 2), nx = (2 * (cx - r.left) / r.width - 1) * k * (r.width / Math.max(1, r.height)), ny = (1 - 2 * (cy - r.top) / r.height) * k;
    const dir = f.map((v, i) => v + right[i] * nx + up[i] * ny);
    if (dir[2] > -1e-6) return null;
    const s = -eye[2] / dir[2];
    return [eye[0] + dir[0] * s, eye[1] + dir[1] * s];
  }
  // a bed point on the canvas (px from its corner; null behind the eye), and on the page (the checks click a part where it lies)
  api.toCanvas = p => {
    const r = canvas.getBoundingClientRect(), { m } = viewOf(r.width / Math.max(1, r.height));
    const c = [0, 1, 2, 3].map(i => m[i] * p[0] + m[4 + i] * p[1] + m[8 + i] * (p[2] || 0) + m[12 + i]);
    return c[3] > 1e-6 ? [(c[0] / c[3] + 1) / 2 * r.width, (1 - c[1] / c[3]) / 2 * r.height] : null;
  };
  api.screenOf = (x, y, z = 0) => { const r = canvas.getBoundingClientRect(), p = api.toCanvas([x, y, z]); return p ? [r.left + p[0], r.top + p[1]] : null; };
  api.canvasPoint = (cx, cy) => { const r = canvas.getBoundingClientRect(); return [cx - r.left, cy - r.top]; };
  api.pxPerMm = p => { const a = api.toCanvas(p), b = api.toCanvas(p.map((v, i) => v + axes()[0][i])); return a && b ? Math.hypot(b[0] - a[0], b[1] - a[1]) : 0; };          // (as Design's pxmm)
  api.axes = axes; api.cam = cam;          // (the camera, read by the checks: check_ux_printer_page.mjs R11)
  stage.__bed = api;
  let marks = null;
  api.mark = rects => {
    drop(marks);
    marks = rects.length ? buffer(new Float32Array(rects.flatMap(q => { const a = q.x, b = q.y, c = q.x + q.w, d = q.y + q.d, z = .4; return [a, b, z, c, b, z, c, b, z, c, d, z, c, d, z, a, d, z, a, d, z, a, b, z]; }))) : null;
    redraw();
  };
  api.bedPoint = bedPoint;
  // the pointer, as the main 3D view's (ui-kit.js UIKit.nav): the main button turns the view, the right button (a two-finger click), the middle
  // or Shift moves it with the model following the pointer, two fingers pinch and move it, the wheel (a two-finger scroll) zooms; under 5 px a
  // press is a click (it picks); a drag that starts on the picked part with a tool moves or scales it (api.onDragStart)
  const ptrs = new Map(), spot = e => ({ x: e.clientX, y: e.clientY });
  let pinch = null;
  const panBy = (dx, dy) => { const [right, up] = axes(); K.nav.pan(cam, dx, dy, right, up, 2 * cam.dist * Math.tan(FOV / 2) / Math.max(1, canvas.clientHeight)); };
  canvas.addEventListener('pointerdown', e => {
    canvas.setPointerCapture(e.pointerId); e.preventDefault(); ptrs.set(e.pointerId, spot(e));
    if (ptrs.size === 2) {          // (a second finger: a tool's drag is let go, nothing saved; the two pinch)
      if (drag?.h) drag.h.end({ type: 'pointercancel' }, 0);
      const [a, b] = ptrs.values(); pinch = K.nav.pinch(null, a, b); drag = null; return;
    }
    if (drag?.h) drag.h.end({ type: 'pointercancel' }, 0);          // (a drag whose end never came: let go, nothing saved)
    drag = { x: e.clientX, y: e.clientY, pan: K.nav.pans(e), id: e.pointerId, moved: 0, h: api.onDragStart?.(e) || null };
  });
  // (15 Dec, the gate: a drop over another part was never sent: the bed's canvas heard the press and the moves but not the release, which came
  // over what lies on the bed (its arrows, the fly-out), the pointer's capture not held) the moves and the release are heard on the whole window
  // while a press that began on the bed is down, wherever the pointer is let go
  const move = e => {
    if (ptrs.has(e.pointerId)) ptrs.set(e.pointerId, spot(e));
    if (pinch && ptrs.size === 2) {
      const [a, b] = ptrs.values(), pz = K.nav.pinch(pinch, a, b);
      cam.dist = Math.max(30, Math.min(8000, cam.dist * pz.k)); panBy(pz.dx, pz.dy); pinch = pz; redraw(); return;
    }
    if (!drag || e.pointerId !== drag.id) return;
    const dx = e.clientX - drag.x, dy = e.clientY - drag.y; drag.x = e.clientX; drag.y = e.clientY; drag.moved += Math.abs(dx) + Math.abs(dy);
    if (drag.h) { drag.h.move(e); return; }          // (a tool's drag on the picked part: Move, Scale)
    if (drag.pan) panBy(dx, dy); else K.nav.orbit(cam, dx, dy);
    redraw();
  };
  const up = e => {
    ptrs.delete(e.pointerId);
    if (ptrs.size < 2) pinch = null;
    if (!drag || e.pointerId !== drag.id) return;
    if (drag.h) { const h = drag.h, moved = drag.moved; drag = null; h.end(e, moved); return; }          // (under 5 px a click: nothing changes)
    const click = drag.moved < K.nav.CLICK && !drag.pan && e.type === 'pointerup';
    drag = null;
    if (click && api.onPick) { const p = bedPoint(e.clientX, e.clientY); if (p) api.onPick(p[0], p[1]); }
  };
  for (const [t, f] of [['pointermove', move], ['pointerup', up], ['pointercancel', up]]) window.addEventListener(t, f);
  canvas.addEventListener('contextmenu', e => e.preventDefault());
  canvas.addEventListener('wheel', e => { e.preventDefault(); cam.dist = Math.max(30, Math.min(8000, K.nav.zoom(cam.dist, e.deltaY))); redraw(); }, { passive: false });
  // a double click on a part frames it, elsewhere the whole bed (as the main view's: a part flown to, or everything)
  canvas.addEventListener('dblclick', e => {
    const p = bedPoint(e.clientX, e.clientY), q = p && api.partAt?.(p[0], p[1]);
    if (!q) { reset(); return; }
    const size = Math.max(q.w, q.d, q.h, 10), half = FOV / 2;
    Object.assign(cam, { target: [q.x + q.w / 2, q.y + q.d / 2, q.h / 2], dist: 1.4 * size / Math.tan(half) });
    redraw();
  });
  const ro = new ResizeObserver(redraw); ro.observe(stage);
  const mo = new MutationObserver(redraw); mo.observe(document.documentElement, { attributes: true, attributeFilter: ['data-theme', 'class'] });
  function dispose() { for (const [t, f] of [['pointermove', move], ['pointerup', up], ['pointercancel', up]]) window.removeEventListener(t, f);
    ro.disconnect(); mo.disconnect(); if (raf) cancelAnimationFrame(raf); drop(parts); drop(plate); if (lines) { drop(lines.minor); drop(lines.major); } if (frame) { drop(frame.edge); drop(frame.box); } }
  return api;
}
// (14 Dec: the G-code shown once sliced, the component over it more transparent or turned off; the logic as the Clarvis iOS app's G-code parser)
// the sliced file's moves by layer: ;LAYER:n starts a layer, ;TYPE: says what it prints (support, brim, skirt and raft are support), M82/M83 the
// extruder's mode, G92 its reset; a G1 that extrudes is printed, any other move is travel; moves under 0.1 mm skipped; a huge file sampled
export function parseGcode(text) {
  const lines = text.split('\n'), sample = Math.max(1, Math.ceil(lines.length / 1500000));
  const out = { ext: [], sup: [], trav: [], ends: { ext: [], sup: [], trav: [] }, layers: 0, box: [Infinity, Infinity, -Infinity, -Infinity] };
  let x = 0, y = 0, z = 0, e = 0, abs = true, type = 'ext', layer = -1, n = 0;
  const close = () => { for (const k of ['ext', 'sup', 'trav']) out.ends[k].push(out[k].length / 3); out.layers++; };
  for (const raw of lines) {
    const line = raw.trim();
    if (!line) continue;
    if (line[0] === ';') {
      if (line.startsWith(';LAYER:')) { if (layer >= 0) close(); layer++; }
      else if (line.startsWith(';TYPE:')) type = /SUPPORT|BRIM|SKIRT|RAFT/.test(line.slice(6).toUpperCase()) ? 'sup' : 'ext';
      continue;
    }
    const w = line.split(';')[0].trim().split(/\s+/), g = w[0];          // (the command without its comment: 'M82 ;absolute extrusion mode')
    if (g === 'M82') { abs = true; continue; }
    if (g === 'M83') { abs = false; continue; }
    if (g === 'G92') { for (const t of w.slice(1)) if (t[0] === 'E') e = +t.slice(1) || 0; continue; }
    if (g !== 'G0' && g !== 'G1') continue;
    let nx = x, ny = y, nz = z, ne = null;
    for (const t of w.slice(1)) { const v = +t.slice(1); if (!Number.isFinite(v)) continue; if (t[0] === 'X') nx = v; else if (t[0] === 'Y') ny = v; else if (t[0] === 'Z') nz = v; else if (t[0] === 'E') ne = v; }
    let de = 0;
    if (ne != null) { de = abs ? ne - e : ne; if (abs) e = ne; }
    if (layer >= 0 && Math.hypot(nx - x, ny - y, nz - z) >= 0.1 && ++n % sample === 0) {
      const kind = g === 'G1' && de > 0.0001 ? type : 'trav';
      out[kind].push(x, y, z, nx, ny, nz);
      if (kind === 'ext') { const b = out.box; b[0] = Math.min(b[0], x, nx); b[1] = Math.min(b[1], y, ny); b[2] = Math.max(b[2], x, nx); b[3] = Math.max(b[3], y, ny); }
    }
    x = nx; y = ny; z = nz;
  }
  if (layer >= 0) close();
  return out;
}
function program(gl, vs, fs) {
  const p = gl.createProgram();
  for (const [type, src] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); gl.attachShader(p, s); }
  gl.linkProgram(p); return p;
}
const norm = v => { const l = Math.hypot(...v) || 1; return v.map(x => x / l); };
const mix = (a, b, t) => a.map((x, i) => x + (b[i] - x) * t);
function perspective(fov, aspect, near, far) {
  const f = 1 / Math.tan(fov / 2), nf = 1 / (near - far);
  return [f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) * nf, -1, 0, 0, 2 * far * near * nf, 0];
}
function lookAt(eye, target, up) {
  const z = norm(eye.map((v, i) => v - target[i])), x = norm([up[1] * z[2] - up[2] * z[1], up[2] * z[0] - up[0] * z[2], up[0] * z[1] - up[1] * z[0]]);
  const y = [z[1] * x[2] - z[2] * x[1], z[2] * x[0] - z[0] * x[2], z[0] * x[1] - z[1] * x[0]], d = v => -(v[0] * eye[0] + v[1] * eye[1] + v[2] * eye[2]);
  return [x[0], y[0], z[0], 0, x[1], y[1], z[1], 0, x[2], y[2], z[2], 0, d(x), d(y), d(z), 1];
}
function mul(a, b) {          // column-major 4x4: a * b
  const o = new Array(16);
  for (let c = 0; c < 4; c++) for (let r = 0; r < 4; r++) { let s = 0; for (let k = 0; k < 4; k++) s += a[k * 4 + r] * b[c * 4 + k]; o[c * 4 + r] = s; }
  return new Float32Array(o);
}
