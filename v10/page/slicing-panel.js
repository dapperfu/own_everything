// slicing-panel.js (19 Dec) — the printer page's Slicing: Filament (the bed's; + adds one in Settings), Detail and Strength (each sets several of
// Cura's settings at once: slicer_settings.json panel, print_beds.plan; a load-bearing part never goes under its own recipe), and More settings:
// every other setting, grouped, by its plain name, a picture for each option where one says it better than words. (20 Dec) Detail and Strength:
// a slider each over its scale, 1 to 5, no words. Built from the workshop's state: state.slicing (the levels and the groups, from data and the
// printer's own Cura definition) and each bed's cura (its values as it prints, the speeds its max flow caps). machine-page.js gives it how to
// save (the project's settings, one change at a time), a bed's Filament and Settings at this printer.
if (!globalThis.UIKit) await import('/project-assets/ui-kit.js');
const K = globalThis.UIKit;
const ic = (name, cls) => K.icon(name, cls ? { class: cls } : null);
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' })[c]);
const f2 = n => Math.round(n * 100) / 100;

// ---- the pictures: each option drawn (supports, adhesion, the 14 infill patterns, seams, wall orders, top and bottom patterns) ----
const ln = (x1, y1, x2, y2) => 'M' + f2(x1) + ' ' + f2(y1) + 'L' + f2(x2) + ' ' + f2(y2);
const P = d => '<path d="' + d + '"/>';
function fam(deg, sp, off = 0, c = 9, R = 16) {
  const a = deg * Math.PI / 180, dx = Math.cos(a), dy = Math.sin(a), nx = -dy, ny = dx;
  let d = '';
  for (let s = -R - sp; s <= R + sp + 1e-6; s += sp) { const t = s + off, cx = c + nx * t, cy = c + ny * t; d += ln(cx - dx * R, cy - dy * R, cx + dx * R, cy + dy * R); }
  return d;
}
function waves(b, sp) {
  let d = '', i = 0;
  const L = 3, a = Math.min(1.3, sp * .32);
  for (let y = sp / 2; y < b + sp; y += sp, i++) { d += 'M-2 ' + f2(y) + 'q' + L / 2 + ' ' + f2(i % 2 ? -2 * a : 2 * a) + ' ' + L + ' 0'; for (let x = L; x < b + 2 * L; x += L) d += 't' + L + ' 0'; }
  return d;
}
const tile = inner => '<rect x="1.5" y="1.5" width="21" height="21" rx="1"/><svg x="3" y="3" width="18" height="18" viewBox="0 0 18 18">' + inner + '</svg>';
function hexes() {
  let d = '';
  const r = 4.2, w = Math.sqrt(3) * r;
  for (let row = -1; row < 6; row++) for (let col = -1; col < 4; col++) {
    const cx = col * w + (Math.abs(row) % 2 ? w / 2 : 0), cy = row * 1.5 * r;
    const v = [0, 1, 2, 3, 4, 5].map(i => { const a = (-90 + 60 * i) * Math.PI / 180; return [cx + r * Math.cos(a), cy + r * Math.sin(a)]; });
    d += 'M' + v.map(p => f2(p[0]) + ' ' + f2(p[1])).join('L') + 'Z' + ln(cx, cy, v[1][0], v[1][1]) + ln(cx, cy, v[5][0], v[5][1]) + ln(cx, cy, v[3][0], v[3][1]);
  }
  return d;
}
function nested(n) { let d = ''; for (let i = 0; i < n; i++) { const a = 1 + i * 2.6, b = 18 - 2 * a; if (b <= 0) break; d += 'M' + f2(a) + ' ' + f2(a) + 'h' + f2(b) + 'v' + f2(b) + 'h' + f2(-b) + 'z'; } return d; }
function snake(n) { let d = 'M1 1.5', y = 1.5, right = true; const st = 15 / (n - 1); for (let i = 0; i < n; i++) { d += 'H' + (right ? 17 : 1); right = !right; if (i < n - 1) { y += st; d += 'V' + f2(y); } } return d; }
function plus(cx, cy, L, a, rot) {
  const pts = [[-a, -L], [a, -L], [a, -a], [L, -a], [L, a], [a, a], [a, L], [-a, L], [-a, a], [-L, a], [-L, -a], [-a, -a]], c = Math.cos(rot), s = Math.sin(rot);
  return 'M' + pts.map(p => f2(cx + p[0] * c - p[1] * s) + ' ' + f2(cy + p[0] * s + p[1] * c)).join('L') + 'Z';
}
const QUAD = [[4.5, 4.5], [13.5, 4.5], [4.5, 13.5], [13.5, 13.5]];
const PAT = {
  gyroid: waves(18, 4.2), cubic: hexes(), tetrahedral: fam(0, 6) + fam(90, 6) + fam(45, 8.49) + fam(135, 8.49),
  quarter_cubic: fam(0, 6, 3) + fam(60, 6) + fam(120, 12), cubicsubdiv: 'M9 0V18M0 9H18M4.5 0V9M0 4.5H9M2.25 0V4.5M0 2.25H4.5M13.5 9V18M9 13.5H18',
  grid: fam(45, 4.5) + fam(135, 4.5), lines: fam(45, 3.6), triangles: fam(0, 5.2) + fam(60, 5.2) + fam(120, 5.2),
  trihexagon: fam(0, 6) + fam(60, 6) + fam(120, 6, 3), concentric: nested(4), zigzag: snake(6),
  cross: QUAD.map(p => plus(p[0], p[1], 3.9, 1.2, 0)).join(''), cross_3d: QUAD.map(p => plus(p[0], p[1], 4.2, 1.1, Math.PI / 4)).join(''),
  lightning: 'M9 18v-5.5M9 12.5 4.5 8M9 12.5 13.5 9M4.5 8 3 3.5M4.5 8l3-5M13.5 9l-1-5.5M13.5 9l3.5-3.5M9 15.5 2.5 14M9 15l6.5-1.5',
};
const dot = (x, y) => '<circle cx="' + f2(x) + '" cy="' + f2(y) + '" r="1.8" fill="currentColor" stroke="none"/>';
const BED = '<path d="M1 22.5h30"/>', SOLID = ' fill="currentColor" fill-opacity=".14"';
const OVERHANG = '<path d="M3 22.5V4h26v4H9v14.5z"' + SOLID + '/><path d="M20 22.5V15h9v7.5z"' + SOLID + '/>';
const TEE = '<path d="M3 4h26v4H19v14.5h-6V8H3z"' + SOLID + '/>';
const block = y0 => '<path d="M11 ' + y0 + 'h10v' + f2(21.6 - y0) + 'H11z"' + SOLID + '/>';
const RINGS = '<g opacity=".45"><rect x="2" y="2" width="20" height="20" rx="1"/><rect x="6" y="6" width="12" height="12" rx="1"/><rect x="10" y="10" width="4" height="4" rx=".5"/></g>';
const PICS = {
  'sup-off': BED + OVERHANG,
  'sup-buildplate': BED + OVERHANG + '<path class="sup" d="M11.5 9.5v12.5M14 9.5v12.5M16.5 9.5v12.5"/>',
  'sup-everywhere': BED + OVERHANG + '<path class="sup" d="M11.5 9.5v12.5M14 9.5v12.5M16.5 9.5v12.5M22.5 9.5V14M25 9.5V14M27.5 9.5V14"/>',
  'st-normal': BED + TEE + '<path class="sup" d="M5 9.5v13M7.5 9.5v13M10 9.5v13M22 9.5v13M24.5 9.5v13M27 9.5v13"/>',
  'st-tree': BED + TEE + '<path d="M7.5 22.5V16M7.5 16 4.5 9.5M7.5 16V9.5M7.5 16l3-6.5M24.5 22.5V16M24.5 16l-3-6.5M24.5 16V9.5M24.5 16l3-6.5"/>',
  'ad-skirt': BED + block(7) + '<path class="bead" d="M3 21.2h4M25 21.2h4"/>',
  'ad-brim': BED + block(7) + '<path class="bead" d="M4 21.2h7M21 21.2h7"/>',
  'ad-raft': BED + '<path d="M5 17.6h22v4.2H5z" fill="currentColor" fill-opacity=".35"/><path d="M11 5h10v12.6H11z"' + SOLID + '/>',
  'ad-none': BED + block(7),
  'seam-sharpest_corner': P('M12 3L19 13A7 7 0 0 1 5 13Z') + dot(12, 3),
  'seam-back': P('M7 7h10a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3H7a3 3 0 0 1-3-3v-7a3 3 0 0 1 3-3z') + dot(12, 7) + P('M12 .8v3M10.6 2.6 12 4l1.4-1.4'),
  'seam-shortest': '<circle cx="13" cy="12" r="7"/>' + dot(6, 12) + '<path d="M1.5 21.5 5 14" stroke-dasharray="1.6 1.6"/>',
  'seam-random': '<circle cx="12" cy="12" r="7"/>' + [20, 135, 230, 305].map(a => { const r = a * Math.PI / 180; return dot(12 + 7 * Math.cos(r), 12 + 7 * Math.sin(r)); }).join(''),
  'wall-inside_out': RINGS + '<path class="acc" d="M12 12h9.5M19 9.5l2.5 2.5-2.5 2.5"/>',
  'wall-outside_in': RINGS + '<path class="acc" d="M22 12h-9.5M15 9.5 12.5 12l2.5 2.5"/>',
  'tb-lines': tile(P(fam(45, 3))), 'tb-concentric': tile(P(nested(4))), 'tb-zigzag': tile(P(snake(6))),
};
for (const k in PAT) PICS['fill-' + k] = tile(P(PAT[k]));
const SQUARE = n => /^(fill|tb|seam|wall)-/.test(n);
export const pic = n => PICS[n] ? '<svg viewBox="0 0 ' + (SQUARE(n) ? '24 24' : '32 24') + '" aria-hidden="true" data-pic="' + n + '"' + (SQUARE(n) ? ' data-sq' : '') + '>' + PICS[n] + '</svg>' : '';
// ---- what levels set and how a bed sits among them ----
const DRIVES = { detail: ['layer_height'], strength: ['wall_line_count', 'infill_sparse_density', 'top_layers', 'bottom_layers'] };
// (20 Dec) what a load-bearing part's floor holds (fdm_recipe.leveled, workshop.FLOOR_JOB): a value of the owner's here may print otherwise
const FLOORED = [...DRIVES.strength, 'infill_pattern', 'magic_spiralize', 'gradual_infill_steps'];
const at = i => 'left:calc(6px + (100% - 12px) * ' + i / 4 + ')';
const ticks = [0, 1, 2, 3, 4].map(i => '<i style="' + at(i) + '"></i>').join('');
const scale = [0, 1, 2, 3, 4].map(i => '<span style="' + at(i) + '">' + (i + 1) + '</span>').join('');          // (20 Dec) the levels as a scale, 1 to 5
const num = (x, step) => typeof x !== 'number' ? (x ?? '') : String(+x.toFixed(!step || step < .01 ? 3 : step < .1 ? 2 : step < 1 ? 1 : 0));

// opts: {saveSettings(change), filament(material, bed), addFilament(origin, done), warned(key, material), run(button, fn)}
export function slicingPanel(opts) {
  const root = document.createElement('section'); root.className = 'sp'; root.setAttribute('aria-label', 'Slicing');
  root.innerHTML =
    // (20 Dec) the list and its + side by side; Detail and Strength: the slider over its scale, the whole width
    '<div class="sp-row" data-row="filament"><span class="sp-ic">' + ic('spool') + '</span><span class="sp-word">Filament</span>' +
      '<span class="sp-mat"><span class="sp-sel"><i class="sp-swatch" hidden></i><select name="filament" aria-label="Filament"></select></span>' +
      '<button type="button" class="ib" data-add title="Add filament" aria-label="Add filament">' + ic('add') + '</button></span></div>' +
    ['detail', 'strength'].map(w => '<div class="sp-row" data-row="' + w + '"><span class="sp-ic">' + ic(w) + '</span><span class="sp-word"></span>' +
      '<div class="sp-lev"><div class="sp-slider" data-state="unset"><div class="sp-ticks">' + ticks + '<b class="sp-floor" hidden></b></div>' +
      '<input type="range" name="' + w + '" min="1" max="5" step="1" value="3"></div><div class="sp-scale" aria-hidden="true">' + scale + '</div></div></div>').join('') +
    '<button type="button" class="sp-moreb" aria-expanded="false">' + ic('options') + '<span>More settings</span><b class="sp-count" hidden></b>' + ic('expand', 'sp-chev') + '</button>' +
    '<div class="sp-more" hidden><label class="sp-find">' + ic('search') + '<input type="search" name="find" aria-label="Find a setting" autocomplete="off" spellcheck="false"></label><div class="sp-groups"></div></div>';
  const $ = s => root.querySelector(s), $$ = s => [...root.querySelectorAll(s)];
  const matSel = $('select[name=filament]'), moreb = $('.sp-moreb'), more = $('.sp-more'), groupsBox = $('.sp-groups'), find = $('input[name=find]');
  let S = {}, drawn = '', open = new Set(), words = '', pop = null;

  // ---- More settings: its groups and rows, drawn again only when the panel itself changes (another printer) ----
  function rowHtml(r) {
    // (20 Dec, the review: a reason in a title alone reaches no reader or keyboard) the warning and the lock are images with their reason
    const lab = '<span class="sp-lab">' + esc(r.label) + '</span>', tools = '<span class="sp-tools"><span class="sp-warn" role="img" tabindex="0" hidden>' + ic('warn') + '</span>' +
      '<span class="sp-lock" role="img" tabindex="0" hidden>' + ic('lock') + '</span>' +
      '<button type="button" class="sp-x" data-reset="' + r.key + '" title="Reset" aria-label="Reset ' + esc(r.label) + '" hidden>' + ic('reset') + '</button></span>';
    let ctl;
    if (r.type === 'bool') ctl = '<span class="sp-c"><input type="checkbox" name="' + r.key + '" aria-label="' + esc(r.label) + '"></span>';
    else if ((r.options || []).length && r.grid) ctl = '<span class="sp-c"><button type="button" class="sp-patb" data-grid="' + r.key + '" aria-haspopup="dialog" aria-expanded="false" aria-label="' + esc(r.label) + '"></button></span>';
    else if ((r.options || []).some(o => o[2])) ctl = '<span class="sp-c sp-pics" role="radiogroup" aria-label="' + esc(r.label) + '">' + r.options.map(o => '<label title="' + esc(o[1]) + '">' +
      '<input type="radio" name="' + r.key + '" value="' + esc(o[0]) + '" aria-label="' + esc(o[1]) + '">' + (pic(o[2]) || '<span class="sp-opt">' + esc(o[1]) + '</span>') + '</label>').join('') + '</span>';
    else if ((r.options || []).length) ctl = '<span class="sp-c"><select class="sp-f" name="' + r.key + '" aria-label="' + esc(r.label) + '">' + r.options.map(o => '<option value="' + esc(o[0]) + '">' + esc(o[1]) + '</option>').join('') + '</select></span>';
    // (20 Dec, the review: a phone's decimal pad has no minus) the decimal pad only for a setting that is never negative
    else ctl = '<input class="sp-f" type="number" name="' + r.key + '" step="' + (r.step || 'any') + '"' + (r.min != null ? ' min="' + r.min + '"' : '') + (r.max != null ? ' max="' + r.max + '"' : '') +
      (r.min != null && r.min >= 0 ? ' inputmode="decimal"' : '') + ' aria-label="' + esc(r.label) + '"><small class="sp-u">' + esc(r.unit || '') + '</small>';
    return '<div class="sp-r" data-k="' + r.key + '">' + lab + ctl + tools + '</div>';
  }
  function drawGroups(panel) {
    const key = JSON.stringify(panel.groups || []);
    if (key === drawn) return;
    drawn = key;
    groupsBox.innerHTML = (panel.groups || []).map(g => '<details class="sp-group" data-group="' + g.id + '"' + (open.has(g.id) ? ' open' : '') + '><summary>' + ic(g.icon) +
      '<span>' + esc(g.label) + '</span><i class="sp-dot" hidden></i>' + ic('expand', 'sp-chev') + '</summary><div class="sp-rows">' + g.rows.map(rowHtml).join('') + '</div></details>').join('');
    for (const d of groupsBox.querySelectorAll('details')) d.ontoggle = () => { if (words) return; if (d.open) open.add(d.dataset.group); else open.delete(d.dataset.group); };
  }
  const rowOf = k => (S.panel?.groups || []).flatMap(g => g.rows).find(r => r.key === k);
  const own = () => S.settings || {};
  const mine = k => { const r = rowOf(k); return r?.perMaterial ? (own().materials?.[S.bed?.material] || {}) : own(); };
  const isOwn = k => k === 'support' ? ('support_enable' in own() || 'support_type' in own()) : k in mine(k);
  const valueOf = k => {          // as the bed prints: its own recipe value, else what its profile resolves (Supports: the choice its values make)
    const b = S.bed;
    if (!b) return undefined;
    if (k === 'bed_calibration') return !!own().bed_calibration;
    if (k === 'support') { const r = rowOf(k), c = b.cura || {}; return Object.entries(r?.sets || {}).find(([, set]) => Object.entries(set).every(([x, w]) => c[x] === w))?.[0]; }
    return k in (b.recipe || {}) ? b.recipe[k] : (b.cura || {})[k];
  };

  // ---- the levels: where the bed sits (the level saved, else the nearest to its recipe), its floor, Custom when a value it sets is the owner's ----
  function levelOf(which) {
    const b = S.bed, spec = S.panel?.[which], set = own()[which];
    if (!spec) return { lvl: 3, set: false };
    if (!b) return { lvl: set || 3, set: !!set, near: 0, floor: 0, custom: false, raised: false, none: true };
    const lv = spec.levels, r = b.recipe || {};
    const base = S.printer?.slicerProfile?.layerHeight || (S.printer?.nozzle || .4) / 2, nz = S.printer?.nozzle || .4;
    const layerOf = l => Math.min(Math.max(base * l.layer, (spec.min || 0) * nz), (spec.max || 9) * nz);
    let near = 3, fixed = false, preset = false;
    if (which === 'detail') {
      const x = r.layer_height || base;
      near = 1 + lv.reduce((best, l, i) => Math.abs(layerOf(l) - x) < Math.abs(layerOf(lv[best]) - x) ? i : best, 0);
      // (20 Dec, the review) the design fixes this part's layer height: the level chosen does not print here
      fixed = !!set && !('layer_height' in own()) && r.layer_height != null && Math.abs(layerOf(lv[set - 1]) - r.layer_height) > .004;
    } else {
      const d = l => Math.abs((r.wall_line_count ?? l.walls) - l.walls) + Math.abs((r.infill_sparse_density ?? l.infill) - l.infill) / 10;
      near = 1 + lv.reduce((best, l, i) => d(l) < d(lv[best]) ? i : best, 0);
      // (20 Dec) none chosen and the bed's own recipe is no level (as Functional's 5 walls, 40 %): named by its preset, not the nearest level
      preset = !set && !!b.preset && !lv.some(l => l.walls === r.wall_line_count && l.infill === r.infill_sparse_density);
    }
    // (the lowest level that is not under the bed's floor; above every level: the last, its lock shown)
    const fl = b.floor || {}, at = lv.findIndex(l => l.walls >= (fl.wall_line_count || 0) && l.infill >= (fl.infill_sparse_density || 0));
    // (20 Dec, the last review: above every level, as more walls of thinner lines: past the last, every level under it, locked)
    const floor = which === 'strength' && Object.keys(fl).length ? 1 + (at < 0 ? lv.length : at) : 0;
    const custom = !!set && DRIVES[which].some(k => k in own());
    return { lvl: set || near, set: !!set, near, floor, custom, raised: !!set && floor > set, fixed, preset };
  }
  function paintLevel(which) {
    const row = $('[data-row="' + which + '"]'), spec = S.panel?.[which];
    row.hidden = !spec;
    if (!spec) return;
    const L = levelOf(which), wrap = row.querySelector('.sp-slider'), input = wrap.querySelector('input'), lv = spec.levels;
    row.querySelector('.sp-word').textContent = spec.label;
    wrap.dataset.state = !L.set ? 'unset' : L.custom ? 'custom' : 'set';
    if (document.activeElement !== input) input.value = String(L.lvl);
    input.disabled = !S.bed;
    input.setAttribute('aria-label', spec.label);
    // (20 Dec, the review) what the bed prints: its own recipe where its floor holds it (named by the load-bearing preset its parts' designs
    // give: floorPreset, never a lower one chosen for the print), the nearest level where the design fixes its layer height; none without a bed
    const recipeName = S.bed?.floorPreset || S.bed?.preset;
    const top = lv[Math.min(L.floor, lv.length) - 1];
    const name = L.none ? '—' : L.custom ? 'Custom' : L.raised ? (S.bed.floorPreset || top.name) : L.fixed ? lv[L.near - 1].name
      : L.preset ? recipeName : lv[L.lvl - 1].name;
    input.setAttribute('aria-valuetext', name);
    const fl = wrap.querySelector('.sp-floor');
    fl.hidden = !(L.floor > 1);
    if (L.floor > 1) fl.style.width = 'calc((100% - 12px) * ' + Math.min(L.floor - 1, lv.length - 1) / (lv.length - 1) + ')';
    fl.title = L.floor > 1 ? (L.floor > lv.length ? S.bed?.floorPreset || top.name : top.name) : '';
    // (20 Dec) the scale: the level shown in ink; the levels under a load-bearing part's floor faint; a level chosen that does not print here
    // (under the floor, or the design fixes its layer height) a lock in place of its number
    row.querySelectorAll('.sp-scale span').forEach((s, i) => {
      const n = i + 1, lock = (L.raised || L.fixed) && n === L.lvl;
      s.innerHTML = lock ? ic('lock') : String(n);
      s.classList.toggle('on', !L.none && n === L.lvl);
      s.classList.toggle('under', L.floor > n);
    });
  }
  function paintRows() {
    const b = S.bed, caps = new Set(b?.capped || []), q = words.toLowerCase().split(/\s+/).filter(Boolean);
    const off = new Set(b?.off || []), floorBed = !!b && Object.keys(b.floor || {}).length > 0;
    let count = 0;
    for (const det of groupsBox.querySelectorAll('details')) {
      let any = false, mineIn = false;
      const g = (S.panel?.groups || []).find(x => x.id === det.dataset.group);
      for (const el of det.querySelectorAll('.sp-r')) {
        const k = el.dataset.k, r = rowOf(k), v = valueOf(k), hay = (r.label + ' ' + k + ' ' + g.label).toLowerCase(), hit = !q.length || q.every(w => hay.includes(w));
        // (20 Dec, the review) a setting Cura does not use for this bed now (as brim width with a skirt) is not shown, as in Cura
        el.hidden = !hit || off.has(k); any = any || !el.hidden;
        const o = isOwn(k);
        el.classList.toggle('own', o);
        if (o) { mineIn = true; count++; }
        // (a bed sliced with a profile set by hand takes everything but its recipe and the self-calibration from that profile: not set here)
        const fixed = !!b && !b.cura && !(k in (b.recipe || {})) && k !== 'bed_calibration';
        for (const input of el.querySelectorAll('input,select,button.sp-patb')) {
          input.disabled = !b || fixed;
          if (input.type === 'checkbox') input.checked = !!v;
          else if (input.type === 'radio') input.checked = String(input.value) === String(v);
          else if (input.classList.contains('sp-patb')) { const opt = (r.options || []).find(x => x[0] === v); input.innerHTML = (opt ? pic(opt[2]) : '') + ic('expand'); input.title = opt ? opt[1] : ''; }
          else if (input !== document.activeElement) input.value = typeof v === 'number' ? num(v, r.step) : v ?? '';
        }
        el.querySelector('[data-reset]').hidden = !o;
        // (a material's own: what the workshop said of that material's value, the one shown: the bed's)
        const warn = opts.warned(k, r.perMaterial ? b?.material : ''), w = el.querySelector('.sp-warn');
        const why = warn || (caps.has(k) ? '≤ ' + (b?.flow ? b.flow + ' mm³/s' : 'max flow') : '');
        w.hidden = !why; w.title = why; w.setAttribute('aria-label', why || 'Warning'); w.classList.toggle('sp-cap', !warn && caps.has(k));
        // (a load-bearing part's own recipe holds: the owner's value is printed as its floor allows, the row says so)
        const typed = mine(k)[k], lock = el.querySelector('.sp-lock');
        const held = floorBed && FLOORED.includes(k) && k in mine(k) && String(v) !== String(typed);
        // (20 Dec, the review) what it prints at: at least its own (walls, infill, top and bottom), exactly so where the floor forces it
        // (no vase mode, no gradual infill: workshop.FLOOR_JOB), its own pattern
        const said = !held ? '' : typeof v === 'boolean' ? (v ? 'On' : 'Off') : typeof v === 'number' ? (DRIVES.strength.includes(k) ? '≥ ' : '= ') + num(v, r.step)
          : String((r.options || []).find(o => o[0] === v)?.[1] ?? v);
        lock.hidden = !held || !!why; lock.title = said; lock.setAttribute('aria-label', said || 'Held');
      }
      det.hidden = !any;
      det.querySelector('.sp-dot').hidden = !mineIn;
      const want = q.length ? any : open.has(det.dataset.group);
      if (det.open !== want) det.open = want;
    }
    const c = $('.sp-count'); c.hidden = !count; c.textContent = String(count);
  }
  function update(s) {          // s: {panel, settings, printer, bed}
    S = s;
    drawGroups(s.panel || {});
    const mats = s.printer?.materials || [], b = s.bed;
    const key = mats.join('|');
    if (matSel.dataset.opts !== key) { matSel.replaceChildren(...mats.map(t => new Option(t, t))); matSel.dataset.opts = key; }
    if (document.activeElement !== matSel) matSel.value = b?.material || '';
    matSel.disabled = !b;
    matSel.classList.toggle('own', !!b?.prototype);
    $('[data-add]').hidden = s.printer?.slicerProfile?.app !== 'Cura';          // (20 Dec, the review: Settings adds a material only to a printer with its Cura project)
    matSel.title = b?.filament?.name || b?.material || '';
    const sw = $('.sp-swatch'), col = b && !b.prototype ? b.filamentColor : '';
    sw.hidden = !col; sw.style.background = col || ''; $('.sp-mat').classList.toggle('col', !!col);
    paintLevel('detail'); paintLevel('strength');
    moreb.hidden = !(s.panel?.groups || []).length;
    moreb.setAttribute('aria-expanded', String(!more.hidden));
    paintRows();
  }

  // ---- what a person does: each change saved over the project's settings as they are when its turn comes (machine-page.js queues them) ----
  // (20 Dec, the review) the material of the bed shown when the change is made, not when its turn comes (another bed may be shown by then)
  const setOwn = (k, v, t = S.bed?.material) => o => {
    const r = rowOf(k);
    if (r?.perMaterial) {
      if (!t) return;
      const m = { ...(o.materials || {}) }, x = { ...(m[t] || {}) };
      if (v === undefined) delete x[k]; else x[k] = v;
      if (Object.keys(x).length) m[t] = x; else delete m[t];
      if (Object.keys(m).length) o.materials = m; else delete o.materials;
    } else if (k === 'support') {
      for (const x of Object.keys(Object.values(r.sets || {})[0] || {}).concat(['support_enable', 'support_type'])) delete o[x];
      if (v !== undefined) Object.assign(o, r.sets[v] || {});
    } else if (k === 'bed_calibration') { if (v) o.bed_calibration = true; else delete o.bed_calibration; }
    else if (v === undefined) delete o[k]; else o[k] = v;
  };
  const save = (k, v, el) => opts.run(el, () => opts.saveSettings(setOwn(k, v)));
  root.addEventListener('change', e => {
    const t = e.target, k = t.name;
    if (!k || k === 'find') return;
    // (the bed shown now; 20 Dec: declined, refused, busy or done, the list then shows the bed's material: the question gives the focus back to it)
    if (k === 'filament') { const bed = S.bed; Promise.resolve(opts.run(t, () => opts.filament(t.value, bed))).finally(() => { matSel.value = S.bed?.material || ''; }); return; }
    if (k === 'detail' || k === 'strength') {
      const l = +t.value;
      opts.run(t, () => opts.saveSettings(o => { o[k] = l; for (const x of DRIVES[k]) delete o[x]; }));
      return;
    }
    const r = rowOf(k);
    if (!r) return;
    if (t.type === 'checkbox') { save(k, t.checked, t); return; }
    if (t.type === 'radio' || t.tagName === 'SELECT') { save(k, t.value, t); return; }
    const raw = t.value.trim();
    if (t.validity?.badInput) { t.classList.add('bad'); return; }          // (20 Dec, the review: text that is no number reads as empty: never a reset)
    if (raw === '') { save(k, undefined, t); return; }
    let v = t.valueAsNumber;
    if (!Number.isFinite(v) || (r.min != null && v < r.min) || (r.max != null && v > r.max)) {
      t.classList.add('bad'); t.title = (r.min ?? '') + ' – ' + (r.max ?? '') + (r.unit ? ' ' + r.unit : ''); return;
    }
    t.classList.remove('bad'); t.removeAttribute('title');
    if (r.type === 'int') v = Math.round(v);
    save(k, v, t);
  });
  root.addEventListener('click', e => {
    const x = e.target.closest('[data-reset]');
    if (x) { save(x.dataset.reset, undefined, x); return; }
    const add = e.target.closest('[data-add]');
    if (add) {
      const before = (S.printer?.materials || []).slice(), bed = S.bed;
      opts.addFilament(add, mats => { const fresh = mats.filter(t => !before.includes(t)); if (fresh.length === 1 && bed) opts.run(null, () => opts.filament(fresh[0], bed)); });
      return;
    }
    const g = e.target.closest('[data-grid]');
    if (g) gridPop(g);
  });
  moreb.onclick = () => { more.hidden = !more.hidden; moreb.setAttribute('aria-expanded', String(!more.hidden)); };          // (20 Dec: no keyboard thrown up on a phone)
  find.addEventListener('input', () => { words = find.value; paintRows(); });
  find.addEventListener('keydown', e => { if (e.key === 'Escape' && find.value) { e.preventDefault(); find.value = ''; words = ''; paintRows(); } });

  // ---- the pop-up: the infill patterns ----
  function closePop() {
    if (!pop) return;
    const a = pop.anchor;
    pop.el.remove(); a.setAttribute('aria-expanded', 'false'); pop = null;
    document.removeEventListener('pointerdown', outside, true); document.removeEventListener('keydown', escape, true);
    a.focus({ preventScroll: true });
  }
  const outside = e => { if (pop && !pop.el.contains(e.target) && !pop.anchor.contains(e.target)) closePop(); };
  const escape = e => { if (pop && e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); closePop(); } };
  function openPop(anchor, label, html) {
    if (pop) { const same = pop.anchor === anchor; closePop(); if (same) return null; }
    const el = document.createElement('div'); el.className = 'sp-pop'; el.setAttribute('role', 'dialog'); el.setAttribute('aria-label', label); el.tabIndex = -1;
    el.innerHTML = html; document.body.append(el);
    const r = anchor.getBoundingClientRect(), w = el.offsetWidth, h = el.offsetHeight;
    el.style.left = Math.max(8, Math.min(innerWidth - w - 8, r.left)) + 'px';
    el.style.top = (r.bottom + 6 + h > innerHeight - 8 ? Math.max(8, r.top - 6 - h) : r.bottom + 6) + 'px';
    anchor.setAttribute('aria-expanded', 'true'); pop = { el, anchor };
    setTimeout(() => { document.addEventListener('pointerdown', outside, true); document.addEventListener('keydown', escape, true); });
    (el.querySelector('[aria-pressed="true"]') || el).focus({ preventScroll: true });
    return el;
  }
  function gridPop(btn) {
    const k = btn.dataset.grid, r = rowOf(k), v = valueOf(k);
    const el = openPop(btn, r.label, '<div class="sp-grid">' + (r.options || []).map(o => '<button type="button" data-v="' + esc(o[0]) + '" title="' + esc(o[1]) + '" aria-label="' + esc(o[1]) +
      '" aria-pressed="' + (o[0] === v) + '">' + pic(o[2]) + '</button>').join('') + '</div>');
    if (el) el.onclick = e => { const c = e.target.closest('[data-v]'); if (!c) return; closePop(); save(k, c.dataset.v, null); };
  }
  return { el: root, update, close: closePop };
}
