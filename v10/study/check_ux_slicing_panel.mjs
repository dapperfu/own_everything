// (19 Dec) The printer page's Slicing (slicing-panel.js) on a printer with its Cura project: three rows (Filament, Detail, Strength: an icon and a
// word each), More settings folded under them (its groups: an icon and a word; its rows by their plain names; a picture for each option of a
// choice), and what each does, through the page as a person uses it (real clicks at the element boxes; every test asserts zero page exceptions):
//   node v10/study/check_ux_slicing_panel.mjs <scratch-dashboard-url>
// S1 Enter: the three rows; the Filament list is the printer's materials, the bed's own chosen; More settings folded; opened: its groups, the
//    printer's own settings by name, pictures for the choices (wall ordering, seam, top and bottom, supports, adhesion), the infill pattern a
//    picture that opens all its patterns.
// S2 Strength: one move sets the walls, the infill and the top and bottom of every bed; a load-bearing part (its preset Functional) never goes
//    under its own: the levels under it hatched, a lock on the name. Detail: the layer height of every bed.
// S3 More settings: a material's own value (Printing temperature) for the beds in it only, bold and counted, its reset; a setting the slicer forced
//    before (Top surface skin layers) changed and saved; a number outside its bounds refused in place.
// S4 Filament: the bed's parts print in another material (prototypes), and back; a material's value above Cura's usual range warned on that
//    material's rows only; + opens Settings at the printer's Add a material.
// S4b a bed whose part has a copy on another bed: asked first (Bed N too?); No changes nothing, Change both beds, and back.
// S6 a part's print settings (Copies changed) keep it as designed on its printer, and planned only on a bed naming no filaments never make it a
//    prototype.
// S5 Pictures: 1440 light and dark, More settings open; a 390 px phone with no sideways scroll.
// S7 a slicer server elsewhere older than the builder needs: its refusal said in place, Slice stays; the next slice it takes clears it.
// (20 Dec) S1 also: the head says Slicing only, the printer at the bottom (its name, its settings), the + beside the list, icon buttons one
// size, Detail and Strength a slider over its 1 to 5 scale with no words.
// The check WRITES to the scratch copy (a printer added and removed, the slicer's address set and put back, the tray's printing put back): run it
// against a scratch dashboard (ui_serve.sh), never :8765.
import assert from 'node:assert/strict';
import { execFileSync, spawn } from 'node:child_process';
import { readFileSync, rmSync } from 'node:fs';
import { createServer } from 'node:net';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { FIXTURES, args, launch, runTests, sleep } from './ux_cdp.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const { base } = args('check_ux_slicing_panel.mjs');
const TRAY = FIXTURES.tray;
const page = await launch();
const { js, click, send } = page;
const W = ms => sleep(ms);
const freePort = () => new Promise(ok => { const s = createServer(); s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => ok(p)); }); });
const MOCKS = {};
process.once('exit', () => { for (const m of Object.values(MOCKS)) try { m.kill(); } catch {} });
async function mock(name, script, port) {
  const child = spawn('python3', [join(HERE, script), '--port', String(port)], { stdio: ['ignore', 'pipe', 'ignore'] });
  await new Promise((ok, no) => { child.stdout.once('data', ok); child.once('exit', () => no(Error(name + ' did not start'))); });
  MOCKS[name] = child;
}
const api = id => '/p/' + id + '/manufacturing/';
const fetchJSON = p => js(`fetch(${JSON.stringify(p)},{cache:'no-store'}).then(r=>r.json())`);
const state = () => fetchJSON(api(TRAY) + 'state');
const projectPost = (id, sub, body) => js(`(async()=>{const m=document.querySelector('meta[name=project-token]');
  const t=m && location.pathname==='/p/${id}/' ? m.content : (await (await fetch('/p/${id}/questions')).json()).token;
  const r=await fetch('${api(id)}${sub}',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':t},body:JSON.stringify(${JSON.stringify(body)})});return {status:r.status,body:await r.json()};})()`);
const workshopPost = (action, body, raw = null, query = '') => js(`(async()=>{const t=(await (await fetch('/workshop/token')).json()).token;
  const r=await fetch('/workshop/${action}${query}',{method:'POST',headers:{'X-Project-Token':t${raw ? '' : ",'Content-Type':'application/json'"}},body:${raw ? `Uint8Array.from(atob(${JSON.stringify(raw)}),c=>c.charCodeAt(0))` : `JSON.stringify(${JSON.stringify(body)})`}});
  return {status:r.status,body:await r.json()};})()`);
async function open(theme = 'light') {
  await send('Page.navigate', { url: 'about:blank' }); await W(200);
  await page.goto(base + '/p/' + TRAY + '/#ws=manufacturing&theme=' + theme);
  await page.until(`document.querySelector('#method-tab-all') && document.querySelector('link[href$="workshop.css"]')?.sheet`, 'the methods and the workspace styles', 60000);
}
async function clickEl(expr, what) {
  const p = await js(`(()=>{const e=${expr};if(!e)return null;e.scrollIntoView({block:'nearest',inline:'nearest'});const r=e.getBoundingClientRect();return r.width&&r.height?[r.x+r.width/2,r.y+r.height/2]:null;})()`);
  assert.ok(p, what + ': on screen');
  await click(p[0], p[1]);
}
const q = s => `document.querySelector(${JSON.stringify(s)})`;
const press = (s, what = s) => clickEl(q(s), what);
const P = {};
const ROW = () => `#ws-manufacturing .mfg-printer[data-maker="${P.id}"]`;
async function enter() {
  await press('#method-tab-printing', 'printing');
  await page.until(`document.querySelector('${ROW()}')?.dataset.state==='on'`, 'connected', 30000);
  await press(`${ROW()} [data-enter]`, 'Enter');
  await page.until(`document.querySelector('#machine-panel .sp .sp-row') && document.querySelector('#machine-bed')`, 'the printer\'s page', 30000);
  await W(600);
}
const change = (sel, value) => js(`(()=>{const i=document.querySelector(${JSON.stringify(sel)});i.focus();i.value=${JSON.stringify(String(value))};i.dispatchEvent(new Event('change',{bubbles:true}));i.blur();})()`);

const tests = [
  ['setup: a mock printer added with a Cura project (PLA its own, PETG added), the slicer a mock, the tray printing on it', async () => {
    await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false }); await open();
    P.port = await freePort(); P.cura = await freePort(); P.name = 'Slicing printer ' + Date.now().toString(36);
    await mock('printer', 'mock_moonraker.py', P.port); await mock('slicer', 'mock_cura.py', P.cura);
    const st = await fetchJSON('/workshop/state');
    P.engine = st.engine;
    assert.equal((await workshopPost('engine', { version: st.engine.version, enabled: true, url: 'http://127.0.0.1:' + P.cura, key: null })).status, 200, 'the slicer: the mock');
    const c = await workshopPost('connect', { name: P.name, driver: 'moonraker', url: '127.0.0.1:' + P.port, key: null, volume: [220, 215, 245], nozzle: 0.4, clearance: 5,
      origin: 'corner', series: 'creality-k2', model: 'K2 SE', version: 0 });
    assert.ok(c.status === 200 && c.body.result?.ok, 'connected: ' + JSON.stringify(c.body).slice(0, 300));
    P.id = c.body.result.id;
    const file = join(tmpdir(), 'ux-slicing-' + Date.now() + '.3mf');
    execFileSync('python3', [join(HERE, 'cura_fixture.py'), file]);
    let rec = (await fetchJSON('/workshop/state')).printers.find(p => p.id === P.id);
    const im = await workshopPost('import-printer-profile', null, readFileSync(file).toString('base64'), '?' + new URLSearchParams({ id: P.id, version: rec.version }));
    rmSync(file, { force: true });
    assert.equal(im.status, 200, 'its Cura project: ' + JSON.stringify(im.body).slice(0, 300));
    rec = (await fetchJSON('/workshop/state')).printers.find(p => p.id === P.id);
    if (!rec.materialRows.some(m => m.type === 'PETG')) {
      const add = await workshopPost('material', { op: 'add', type: 'PETG', id: P.id, version: rec.version });
      assert.equal(add.status, 200, 'PETG added: ' + JSON.stringify(add.body).slice(0, 300));
      rec = (await fetchJSON('/workshop/state')).printers.find(p => p.id === P.id);
    }
    P.materials = rec.materialRows.map(m => m.type);
    const petg = rec.materialRows.find(m => m.type === 'PETG');
    if (petg?.check) assert.equal((await workshopPost('material', { op: 'set', material: petg.id, checked: true, id: P.id, version: rec.version })).status, 200, 'its values used');
    const s = await state();
    P.prefs = { enabled: s.enabled, printer: s.printer };
    P.selected = Object.fromEntries(s.rows.filter(r => r.additive || r.prototype).map(r => [r.id, r.selected]));
    const comps = s.rows.filter(r => r.additive).map(r => r.id);
    const pr = await projectPost(TRAY, 'print', { components: comps, printer: P.id, version: s.version, partVersion: s.partVersion });
    assert.equal(pr.status, 200, 'printed on it: ' + JSON.stringify(pr.body).slice(0, 300));
    const after = await state();
    assert.ok(after.printer === P.id && after.beds.length && after.slicing.groups.length >= 8, 'its beds and its Slicing: ' + JSON.stringify(after.slicing.groups.map(g => g.id)));
    P.panel = after.slicing;
  }],
  ['S1 Enter: Filament, Detail and Strength (an icon and a word each); the Filament list the printer\'s materials; More settings folded, then its groups, names and pictures', async () => {
    await open(); await enter();
    const s = await state(), b = s.beds[0];
    const v = await js(`(()=>{const p=document.getElementById('machine-panel');
      return {rows:[...p.querySelectorAll('.sp-row')].filter(r=>!r.hidden).map(r=>[r.querySelector('.sp-ic svg')?.dataset.icon,r.querySelector('.sp-word').textContent]),
        options:[...p.querySelectorAll('select[name=filament] option')].map(o=>o.value),value:p.querySelector('select[name=filament]').value,
        folded:p.querySelector('.sp-more').hidden,moreWords:p.querySelector('.sp-moreb span').textContent.trim()};})()`);
    assert.deepEqual(v.rows, [['spool', 'Filament'], ['detail', 'Detail'], ['strength', 'Strength']], 'three rows, an icon and a word each: ' + JSON.stringify(v.rows));
    assert.ok(v.options.join() === P.materials.join() && v.value === b.material, 'the printer\'s materials, the bed\'s chosen: ' + JSON.stringify(v));
    assert.ok(v.folded && v.moreWords === 'More settings', 'More settings folded: ' + v.moreWords);
    // (20 Dec) the head: Slicing only (its build size is the 3D view's, said once); the printer at the bottom of the panel, by its name, with
    // its settings; the Filament list and its + side by side; every icon button one size; Detail and Strength a slider over its scale, 1 to 5,
    // no words beside them
    const h = await js(`(()=>{const p=document.getElementById('machine-panel'),r=e=>e.getBoundingClientRect(),sel=p.querySelector('select[name=filament]'),add=p.querySelector('[data-add]'),
      card=p.querySelector('.mm-printer'),sizes=[...p.querySelectorAll('.mm-head .ib:not([hidden]),.mm-printer .ib,[data-add]')].map(x=>[Math.round(r(x).width),Math.round(r(x).height)]);
      return {title:p.querySelector('.mm-head h3').textContent,head:p.querySelector('.mm-head').textContent.trim(),facts:!!p.querySelector('.mm-facts'),
        name:card?.querySelector('.mm-name')?.textContent,more:card?.querySelector('.mm-more')?.getAttribute('aria-label'),
        cardBottom:Math.round(r(p).bottom-r(card).bottom),gap:Math.round(r(add).left-r(sel).right),sizes,
        scales:[...p.querySelectorAll('.sp-row[data-row=detail] .sp-scale span,.sp-row[data-row=strength] .sp-scale span')].map(s=>s.textContent).join(''),
        ends:p.querySelectorAll('.sp-lvn,.sp-end').length,
        slider:Math.round(r(p.querySelector('.sp-row[data-row=detail] input')).width),row:Math.round(r(p.querySelector('.sp-row[data-row=detail]')).width)};})()`);
    assert.ok(h.title === 'Slicing' && h.head === 'Slicing' && !h.facts, 'the head says Slicing only: ' + JSON.stringify(h));
    assert.ok(h.name === P.name && h.more === 'Settings of ' + P.name && h.cardBottom <= 16, 'the printer at the bottom, its name and its settings: ' + JSON.stringify(h));
    assert.ok(h.gap >= 2 && h.gap <= 6, 'the + beside the list: ' + h.gap + ' px');
    assert.ok(h.sizes.length >= 3 && h.sizes.every(([w, hh]) => w === 28 && hh === 28), 'every icon button 28 px: ' + JSON.stringify(h.sizes));
    assert.ok(h.scales === '1234512345' && h.ends === 0 && h.slider >= h.row - 100, 'a scale under each slider, no words beside it, the slider the rest of the row: ' + JSON.stringify(h));
    // (20 Dec) nothing chosen: a load-bearing bed's Strength is named (for a screen reader) by its own recipe (5 walls, 40 %: no level's), not by the nearest level
    const named = await js(`document.querySelector('#machine-panel .sp-row[data-row=strength] input').getAttribute('aria-valuetext')`);
    assert.ok(b.preset === 'Functional' && named === 'Functional', 'Strength named by the bed\'s own recipe: ' + b.preset + ' / ' + named);
    await press('#machine-panel .sp-moreb', 'More settings');
    for (const g of ['walls', 'topbottom', 'support', 'adhesion']) await js(`document.querySelector('#machine-panel .sp-group[data-group=${g}]').open=true`);
    const m = await js(`(()=>{const p=document.getElementById('machine-panel');
      return {groups:[...p.querySelectorAll('.sp-group')].map(d=>[d.dataset.group,d.querySelector('summary svg')?.dataset.icon,d.querySelector('summary span').textContent]),
        labels:[...p.querySelectorAll('.sp-r .sp-lab')].map(l=>l.textContent),
        pics:Object.fromEntries([...p.querySelectorAll('.sp-r')].filter(r=>r.querySelector('.sp-pics')).map(r=>[r.dataset.k,[...r.querySelectorAll('svg[data-pic]')].length])),
        icons:p.querySelectorAll('.sp-r .sp-lab svg').length,pattern:!!p.querySelector('.sp-r[data-k=infill_pattern] .sp-patb svg[data-pic]')};})()`);
    assert.deepEqual(m.groups.map(g => g[0]), P.panel.groups.map(g => g.id), 'its groups: ' + JSON.stringify(m.groups));
    assert.ok(m.groups.every(g => g[1] && g[2]), 'each group an icon and a word');
    assert.ok(m.labels.includes('Printing temperature') && m.labels.includes('Top surface skin layers') && m.icons === 0, 'rows by their plain names, no icon: ' + JSON.stringify(m.labels.slice(0, 12)));
    const has = k => P.panel.groups.some(g => g.rows.some(r => r.key === k));          // (a row only for a setting the printer's definition has)
    assert.ok(m.pics.support === 3 && m.pics.adhesion_type === 4 && m.pattern && ['top_bottom_pattern', 'inset_direction', 'z_seam_type'].every(k => !has(k) || m.pics[k] >= 2),
      'a picture per option: ' + JSON.stringify(m.pics));
    await js(`document.querySelector('#machine-panel .sp-group[data-group=infill]').open=true`);
    await press('#machine-panel .sp-r[data-k=infill_pattern] .sp-patb', 'the infill pattern');
    await page.until(`document.querySelectorAll('.sp-pop .sp-grid button svg[data-pic]').length>=6`, 'its patterns as pictures', 10000);
    const pick = await js(`(()=>{const b=[...document.querySelectorAll('.sp-pop .sp-grid button')].find(x=>x.getAttribute('aria-pressed')!=='true');return b.dataset.v;})()`);
    await press(`.sp-pop .sp-grid button[data-v="${pick}"]`, 'another pattern');
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.settings.infill_pattern===${JSON.stringify(pick)})`, 'saved: ' + pick, 15000);
    await press('#machine-panel .mm-reset', 'reset');
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>!Object.keys(s.settings).length)`, 'the design\'s settings again', 15000);
  }],
  ['S2 Strength sets walls, infill, top and bottom at once; a load-bearing part never under its own (hatched, a lock); Detail sets the layer height', async () => {
    // (20 Dec, the review) the tray's parts are load-bearing (Functional): the hatch and the locks below are always tested, never skipped
    assert.ok((await state()).beds.some(b => b.preset === 'Functional'), 'a load-bearing part on the tray\'s beds');
    await change('#machine-panel .sp-row[data-row=strength] input', 1);
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.settings.strength===1)`, 'Strength Light saved', 15000);
    const s = await state();
    for (const b of s.beds) {
      if (b.preset === 'Functional') assert.ok(b.recipe.wall_line_count >= 5 && b.recipe.infill_sparse_density >= 40, 'a load-bearing bed keeps its own: ' + JSON.stringify(b.recipe));
      else assert.ok(b.recipe.wall_line_count === 2 && b.recipe.infill_sparse_density === 10, 'Light: ' + JSON.stringify(b.recipe));
    }
    const i = s.beds.findIndex(b => b.preset === 'Functional');
    if (i > 0) await js(`document.querySelectorAll('#machine-panel .mm-bedcard')[${i}].click()`);
    // (20 Dec) the scale: the levels under its own faint, a lock in place of the number of the level chosen (1: it does not print here)
    await page.until(`!document.querySelector('#machine-panel .sp-row[data-row=strength] .sp-floor').hidden && document.querySelector('#machine-panel .sp-row[data-row=strength] .sp-scale span:first-child svg[data-icon=lock]')
      && document.querySelector('#machine-panel .sp-row[data-row=strength] .sp-scale span:first-child').classList.contains('under')`, 'hatched under its own, a lock on the scale', 15000);
    const lh0 = s.beds[0].recipe.layer_height;
    await change('#machine-panel .sp-row[data-row=detail] input', 5);
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.settings.detail===5 && s.beds.every(b=>b.recipe.layer_height<${lh0}))`, 'Detail Ultra: thinner layers on every bed', 15000);
    await page.until(`document.querySelector('#machine-panel .sp-row[data-row=detail] input').getAttribute('aria-valuetext')==='Ultra' && document.querySelector('#machine-panel .sp-row[data-row=detail] .sp-scale span.on')?.textContent==='5'`, 'Ultra: 5 in ink on the scale', 10000);
    // (a click on the slider's track at its third mark, as a person does)
    const tr = await js(`(()=>{const r=document.querySelector('#machine-panel .sp-row[data-row=detail] input').getBoundingClientRect();return [r.left+6+(r.width-12)*2/4,r.top+r.height/2];})()`);
    await click(tr[0], tr[1]);
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.settings.detail===3)`, 'Detail Standard from a click on its third mark', 15000);
    // (a value typed under a load-bearing part's own: printed at its own, the row says so with a lock)
    await js(`(()=>{const m=document.querySelector('#machine-panel .sp-more');if(m.hidden)document.querySelector('#machine-panel .sp-moreb').click();document.querySelector('#machine-panel .sp-group[data-group=walls]').open=true;})()`);
    await change('#machine-panel .sp-r[data-k=wall_line_count] input', 2);
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.settings.wall_line_count===2)`, 'two walls saved', 15000);
    await page.until(`!document.querySelector('#machine-panel .sp-r[data-k=wall_line_count] .sp-lock').hidden && +document.querySelector('#machine-panel .sp-r[data-k=wall_line_count] input').value>=5`, 'held at its own, a lock', 15000);
    await press('#machine-panel .sp-r[data-k=wall_line_count] [data-reset]', 'its reset');
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>!('wall_line_count' in s.settings))`, 'given back', 15000);
  }],
  ['S3 More settings: a material\'s own Printing temperature for its beds only, bold and counted, reset; Top surface skin layers saved; a number out of bounds refused in place', async () => {
    const s = await state(), b = s.beds[0], other = s.beds.find(x => x.material !== b.material);
    await js(`document.querySelector('#machine-panel .sp-group[data-group=material]').open=true`);
    await change('#machine-panel .sp-r[data-k=material_print_temperature] input', 215);
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.settings.materials?.[${JSON.stringify(b.material)}]?.material_print_temperature===215 && s.beds[0].cura.material_print_temperature===215)`, 'saved for ' + b.material, 15000);
    if (other) assert.notEqual((await state()).beds.find(x => x.material === other.material).cura.material_print_temperature, 215, 'not for ' + other.material);
    await page.until(`document.querySelector('#machine-panel .sp-r[data-k=material_print_temperature]').classList.contains('own') && document.querySelector('#machine-panel .sp-count').textContent!==''`, 'bold, counted', 10000);
    const rb = await js(`(()=>{const r=document.querySelector('#machine-panel .sp-r[data-k=material_print_temperature]'),x=r.querySelector('[data-reset]'),b=x.getBoundingClientRect();
      return {hidden:x.hidden,w:b.width,h:b.height,open:r.closest('details').open,display:getComputedStyle(x).display,html:r.outerHTML.slice(0,300)};})()`);
    assert.ok(!rb.hidden && rb.w > 0 && rb.h > 0, 'its reset shown: ' + JSON.stringify(rb));
    await press('#machine-panel .sp-r[data-k=material_print_temperature] [data-reset]', 'its reset');
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>!s.settings.materials)`, 'given back', 15000);
    await js(`document.querySelector('#machine-panel .sp-group[data-group=topbottom]').open=true`);
    await change('#machine-panel .sp-r[data-k=roofing_layer_count] input', 1);
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.settings.roofing_layer_count===1 && s.beds.every(b=>b.cura.roofing_layer_count===1))`, 'top surface skins saved', 15000);
    await js(`document.querySelector('#machine-panel .sp-group[data-group=quality]').open=true`);
    await change('#machine-panel .sp-r[data-k=layer_height] input', 50);
    await page.until(`document.querySelector('#machine-panel .sp-r[data-k=layer_height] input').classList.contains('bad')`, 'refused in place', 5000);
    assert.ok(!('layer_height' in (await state()).settings), 'nothing saved');
  }],
  ['S4 Filament: the bed\'s parts print in another material and back (a material\'s warning on its own rows only); + opens Settings at the printer\'s Add a material', async () => {
    const s = await state(), b = s.beds[0], to = b.material === 'PLA' ? 'PETG' : 'PLA';
    // (20 Dec, the fourth review) a material's value above Cura's usual range: saved, its warning on that material's rows only
    const warn = `!document.querySelector('#machine-panel .sp-r[data-k=material_print_temperature] .sp-warn').hidden`;
    await js(`document.querySelector('#machine-panel .sp-group[data-group=material]').open=true`);
    await change('#machine-panel .sp-r[data-k=material_print_temperature] input', 290);
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.settings.materials?.[${JSON.stringify(b.material)}]?.material_print_temperature===290)`, 'saved above the usual range', 15000);
    await page.until(warn, 'its warning on ' + b.material + '\'s row', 10000);
    await change('#machine-panel select[name=filament]', to);
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.beds.some(x=>x.material===${JSON.stringify(to)} && x.placed.some(q=>${JSON.stringify(b.placed.map(q => q.id))}.includes(q.id))))`, 'its parts in ' + to, 15000);
    const after = await state(), moved = after.beds.find(x => x.material === to && x.placed.some(q => b.placed.some(p => p.id === q.id)));
    const i = after.beds.indexOf(moved);
    await js(`document.querySelectorAll('#machine-panel .mm-bedcard')[${i}].click()`);
    await page.until(`document.querySelector('#machine-panel select[name=filament]').value===${JSON.stringify(to)}`, 'shown on its bed', 10000);
    assert.ok(!(await js(warn)), 'no ' + b.material + ' warning on ' + to + '\'s row');
    await change('#machine-panel select[name=filament]', b.material);
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.rows.filter(r=>${JSON.stringify(b.placed.map(q => q.id))}.includes(r.id)).every(r=>r.material===${JSON.stringify(b.material)}))`, 'back in ' + b.material, 15000);
    await page.until(`document.querySelector('#machine-panel select[name=filament]').value===${JSON.stringify(b.material)} && ${warn}`, 'its warning again on ' + b.material + '\'s row', 10000);
    await js(`document.querySelector('#machine-panel .sp-group[data-group=material]').open=true`);
    await press('#machine-panel .sp-r[data-k=material_print_temperature] [data-reset]', 'its reset');
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>!s.settings.materials)`, 'given back', 15000);
    await page.until(`!(${warn})`, 'no warning once given back', 10000);
    await press('#machine-panel .sp-row[data-row=filament] [data-add]', '+');
    await page.until(`document.querySelector('dialog.setp[open]') && document.activeElement?.name==='add-material'`, 'Settings at Add a material, focused', 30000);
    await send('Input.dispatchKeyEvent', { type: 'keyDown', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 });
    await send('Input.dispatchKeyEvent', { type: 'keyUp', key: 'Escape', code: 'Escape', windowsVirtualKeyCode: 27 });
    await page.until(`!document.querySelector('dialog.setp[open]')`, 'closed', 15000);
  }],
  ['S4b Filament of a bed whose part has copies on another bed: asked first; No keeps every bed, Change moves them all, and back', async () => {
    let s = await state();
    const tr = s.rows.find(r => r.id === 'tray');
    assert.ok(tr, 'the tray part');
    P.tray = { qty: tr.qty, face: tr.face, preset: tr.preset, prototype: tr.prototype, material: tr.material };
    // (more copies than one bed's area holds: they go on two beds or more)
    const fp = s.beds.flatMap(b => b.placed).find(q => q.id === 'tray'), many = Math.min(40, Math.floor(220 * 215 / (fp.w * fp.d)) + 1);          // (w, d: its footprint)
    const more = await projectPost(TRAY, 'part', { version: s.partVersion, part: 'tray', choice: { qty: many, face: tr.face, preset: tr.preset, selected: true,
      prototype: !!tr.prototype, material: tr.prototype ? tr.material || '' : '' } });
    assert.equal(more.status, 200, many + ' copies: ' + JSON.stringify(more.body).slice(0, 300));
    s = await state();
    const on = s.beds.map((b, i) => b.placed.some(q => q.id === 'tray') ? i : -1).filter(i => i >= 0);
    assert.ok(on.length >= 2, 'its copies on two beds or more: ' + JSON.stringify(s.beds.map(b => b.placed.map(q => q.id))));
    const was = s.beds[on[0]].material, to = was === 'PLA' ? 'PETG' : 'PLA';
    // (the bed shown: the first with a copy; asked: the others with one, as the page numbers them, 1 the first)
    const pick = async (material) => {
      const st = await state(), at = st.beds.findIndex(b => b.placed.some(q => q.id === 'tray'));
      await page.until(`document.getElementById('machine-bed')?.dataset.version===${JSON.stringify(String(st.partVersion))}`, 'the page shows the server\'s plan', 20000);
      await js(`document.querySelectorAll('#machine-panel .mm-bedcard')[${at}].click()`);
      await page.until(`document.querySelector('#machine-panel select[name=filament]').value===${JSON.stringify(st.beds[at].material)}`, 'its bed shown', 10000);
      await change('#machine-panel select[name=filament]', material);
      return 'Bed ' + st.beds.map((b, i) => i !== at && b.placed.some(q => q.id === 'tray') ? i + 1 : 0).filter(Boolean).join(', ') + ' too?';
    };
    const asked = async (text, answer) => {
      await page.until(`document.querySelector('dialog.bd-confirm[open]')?.textContent.includes(${JSON.stringify(text)})`, 'asked: ' + text, 10000);
      await press(`dialog.bd-confirm[open] [data-bd-${answer}]`, answer);
    };
    await open(); await enter();
    await asked(await pick(to), 'no');
    await page.until(`document.querySelector('#machine-panel select[name=filament]').value===${JSON.stringify(was)}`, 'No: the list back at ' + was, 10000);
    assert.ok((await state()).beds.filter(b => b.placed.some(q => q.id === 'tray')).every(b => b.material === was), 'No: nothing changed');
    await asked(await pick(to), 'ok');
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.beds.filter(b=>b.placed.some(q=>q.id==='tray')).every(b=>b.material===${JSON.stringify(to)}))`, 'every bed of it in ' + to, 15000);
    await asked(await pick(was), 'ok');
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.rows.find(r=>r.id==='tray').material===${JSON.stringify(was)})`, 'back in ' + was, 15000);
    s = await state();
    const one = await projectPost(TRAY, 'part', { version: s.partVersion, part: 'tray', choice: { qty: tr.qty, face: tr.face, preset: tr.preset, selected: true,
      prototype: !!tr.prototype, material: tr.prototype ? tr.material || '' : '' } });
    assert.equal(one.status, 200, 'one copy again');
    delete P.tray;
  }],
  ['S6 a part\'s print settings keep what it prints in: as designed on its printer; planned only on a bed naming no filaments, never a prototype', async () => {
    const gear = `#print-parts tr.mfg-row:has(button.mfg-pick[data-part="tray"]) .mfg-tool`, D = 'dialog.mfg-dialog[open]:not(.mfg-sheet)';
    const copies = async (n, what) => {
      await open(); await press('#method-tab-printing', 'printing');
      await press(gear, 'its print settings');
      await page.until(`/^Print settings · /.test(document.querySelector('${D} header h3')?.textContent||'')`, 'its print settings', 10000);
      await js(`(()=>{const q=[...document.querySelectorAll('${D} label')].find(l=>/^Copies/.test(l.textContent)).querySelector('input');q.value='${n}';q.dispatchEvent(new Event('input',{bubbles:true}));})()`);
      await press(`${D} button.btn.primary`, 'Apply');
      await page.until(`!document.querySelector('${D}')`, 'applied ' + what, 10000);
    };
    await copies(2, 'on its printer');
    let r = (await state()).rows.find(x => x.id === 'tray');
    assert.ok(r.qty === 2 && !r.prototype && r.material === r.specified, 'two copies, as designed: ' + JSON.stringify(r));
    // (20 Dec, the reviews) planned only (printing off: whatever printers the workshop has) on a planning bed naming no filaments: the layout
    // plans each part in its own, never a prototype in none
    let st = await state();
    assert.equal((await projectPost(TRAY, 'preferences', { version: st.version, enabled: false, printer: st.printer })).status, 200, 'printing off');
    st = await state();
    P.planning = true;          // (clean up puts its planning bed back if this stops early)
    const bed = await projectPost(TRAY, 'planning-profile', { version: st.planningVersion, volume: [220, 215, 245], nozzle: 0.4, materials: [], clearance: 5 });
    assert.equal(bed.status, 200, 'a planning bed naming no filaments: ' + JSON.stringify(bed.body).slice(0, 300));
    st = await state();
    assert.ok(st.planningOnly && !(st.planningPrinter?.materials || []).length,
      'the path tested: planned only, on a planning bed naming no filaments: ' + JSON.stringify({ only: st.planningOnly, bed: st.planningPrinter }));
    await copies(1, 'with no filaments named');
    r = (await state()).rows.find(x => x.id === 'tray');
    assert.ok(r.qty === 1 && !r.prototype && !r.reason, 'one copy, as designed, on its bed: ' + JSON.stringify(r));
    st = await state();
    assert.equal((await projectPost(TRAY, 'planning-profile', { version: st.planningVersion, reset: true })).status, 200, 'its planning bed as it was');
    delete P.planning;
    st = await state();
    assert.equal((await projectPost(TRAY, 'preferences', { version: st.version, enabled: true, printer: P.id })).status, 200, 'printing on its printer again');
  }],
  ['S5 pictures: 1440 light and dark, More settings open; a 390 px phone', async () => {
    for (const theme of ['light', 'dark']) {
      await open(theme); await enter();
      await page.shot('s5-slicing-1440-' + theme + '-top');
      await press('#machine-panel .sp-moreb', 'More settings');
      for (const g of ['walls', 'infill']) await js(`document.querySelector('#machine-panel .sp-group[data-group=${g}]').open=true`);
      await W(500);
      const over = await js(`(()=>{const p=document.getElementById('machine-panel');return [...p.querySelectorAll('.sp-r')].filter(r=>!r.hidden&&r.getClientRects().length).filter(r=>r.scrollWidth>r.clientWidth+1).map(r=>r.dataset.k);})()`);
      assert.deepEqual(over, [], theme + ': no row wider than the panel: ' + JSON.stringify(over));
      await page.shot('s5-slicing-1440-' + theme);
    }
    // (20 Dec) a 390 px phone: the Slicing above the components, no sideways scroll
    await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 1, mobile: true }); await W(900);
    await open();
    if (await js(`document.body.dataset.pm!=='3d'`)) await press('#ptabs [data-pm="3d"]', 'the 3D tab');
    await enter();
    await page.shot('s5-slicing-390');
    // (20 Dec, the reviews: the page itself never scrolls (overflow hidden), so the panel and its rows are measured against the screen, with
    // More settings and every group open)
    await press('#machine-panel .sp-moreb', 'More settings');
    await js(`document.querySelectorAll('#machine-panel .sp-group').forEach(d=>{d.open=true;})`); await W(500);
    const ph = await js(`(()=>{const p=document.getElementById('machine-panel'),r=p.getBoundingClientRect(),shown=[...p.querySelectorAll('.sp-row,.sp-moreb,.sp-r')].filter(e=>e.getClientRects().length);
      const out=shown.filter(e=>{const b=e.getBoundingClientRect();return b.left<r.left-1||b.right>r.right+1||e.scrollWidth>e.clientWidth+1;}).map(e=>e.dataset.k||e.dataset.row||e.className);
      return {right:Math.round(r.right),screen:innerWidth,scroll:p.scrollWidth-p.clientWidth,rows:shown.filter(e=>e.classList.contains('sp-r')).length,out};})()`);
    assert.ok(ph.right <= ph.screen && ph.scroll <= 1 && ph.rows >= 10 && !ph.out.length, 'the phone: the panel within the screen, no sideways scroll, every row inside: ' + JSON.stringify(ph));
    await page.shot('s5-slicing-390-more');
    await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false }); await W(900);
  }],
  ['S7 a slicer server elsewhere older than the builder needs: its refusal said in place, Slice stays (no Update offered here); the next slice it takes clears it', async () => {
    // (this computer's own slicer, whose Update the page offers instead, is never driven from a check: check_printer_materials.py M12 covers it)
    const old = on => fetch('http://127.0.0.1:' + P.cura + '/mock/corrupt', { method: 'POST', body: JSON.stringify({ old: on }) });
    const step = `document.querySelector('#mfg-dock .mm-acts .mm-step')`;
    await open(); await enter();
    await page.until(`${step}?.textContent==='Slice' && !${step}.disabled`, 'Slice', 20000);
    await old(true);
    try {
      await press('#mfg-dock .mm-acts .mm-step', 'Slice');
      await page.until(`/older than the builder needs/.test(document.querySelector('#mfg-dock .mm-msg')?.textContent||'')`, 'the refusal, said in place', 30000);
      const c = await js(`(()=>{const c=document.querySelector('#mfg-dock .mm-control'),s=c.querySelector('.mm-step');return {label:s.textContent,off:s.disabled,
        printer:!!c.querySelector('.mm-conn').closest('.mm-row').getClientRects().length};})()`);
      assert.ok(c.label === 'Slice' && !c.off && !c.printer, 'Slice stays, no printer row: ' + JSON.stringify(c));
      const s = await state();
      assert.ok(s.sliceOutdated === true && s.sliceUpdate === false, 'outdated, no Update offered for a server elsewhere: ' + JSON.stringify([s.sliceOutdated, s.sliceUpdate]));
    } finally { await old(false); }
    // (updated where it runs) the next slice it takes clears it: sliced, the old refusal gone
    await press('#mfg-dock .mm-acts .mm-step', 'Slice');
    await page.until(`/^Print/.test(${step}?.textContent||'')`, 'sliced: Print', 45000);
    const s = await state(), msg = await js(`document.querySelector('#mfg-dock .mm-msg').textContent`);
    assert.ok(s.sliceOutdated === false && !/older than/.test(msg), 'cleared by the slice it took: ' + JSON.stringify([s.sliceOutdated, msg]));
  }],
  ['clean up: the tray\'s printing and selection put back, the test printer removed, the slicer put back, the mocks stopped', async () => {
    await open();
    let s = await state();
    if (P.planning) await projectPost(TRAY, 'planning-profile', { version: s.planningVersion, reset: true });          // (S6 stopped early)
    s = await state();
    if (Object.keys(s.settings || {}).length) await projectPost(TRAY, 'settings', { version: s.version, settings: {} });
    s = await state();
    for (const [id, sel] of Object.entries(P.selected || {})) {
      const r = s.rows.find(x => x.id === id);
      if (r && id === 'tray' && P.tray) Object.assign(r, P.tray);          // (S4b stopped early: the tray part as it was)
      if (r && (r.selected !== sel || id === 'tray' && P.tray)) await projectPost(TRAY, 'part', { version: (await state()).partVersion, part: id, choice: { selected: sel, prototype: r.prototype, qty: r.qty, face: r.face, preset: r.preset, material: r.prototype ? r.material || '' : '' } });
    }
    s = await state();
    if (P.prefs) await projectPost(TRAY, 'preferences', { version: s.version, enabled: P.prefs.enabled, printer: P.prefs.printer || '' });
    const st = await fetchJSON('/workshop/state'), rec = st.printers.find(p => p.id === P.id);
    if (rec) await workshopPost('remove', { id: P.id, version: rec.version });
    if (P.engine) await workshopPost('engine', { version: (await fetchJSON('/workshop/state')).engine.version, enabled: P.engine.enabled, url: P.engine.url, key: null });
    for (const m of Object.values(MOCKS)) m.kill();
    assert.ok(!(await fetchJSON('/workshop/state')).printers.some(p => p.id === P.id), 'the test printer removed');
  }],
];
const only = process.env.UX_ONLY ? new RegExp(process.env.UX_ONLY) : null;          // (UX_ONLY=<regex>: the tests whose name matches)
const failed = await runTests(page, only ? tests.filter(([name]) => only.test(name)) : tests);
await page.close();
process.exit(failed ? 1 : 0);
