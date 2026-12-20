// (16 Dec) A printer's materials and any slicer setting, generic for every printer Cura knows and every material. In Settings > Workshop > 3D
// printing > the printer: its Materials (its own from its .3mf, one added from Cura's library, one made from another's values and checked by the
// person first), each with its main values to change and every other value on demand; Its settings (every other setting, found by Cura's own
// words; the ones changed listed with their reset; one that lives elsewhere says where). On the printer's page (19 Dec: its Slicing, slicing-
// panel.js): the bed's Filament, the project's settings in More settings (Supports and Bed adhesion among them, as pictures), the settings icon
// that opens the printer's every other setting, a bed that cannot slice yet saying why. Each slice uses a profile made for exactly that job.
// Real pointer input and typing (CDP mouse and key events at the element boxes; a native select is set as the other checks set one); every test
// also asserts zero page exceptions. A mock Moonraker printer (mock_moonraker.py) and a mock of the slicer's API (mock_cura.py) on 127.0.0.1;
// the printer's Cura project is the checks' fixture (cura_fixture.py).
//   node v10/study/check_ux_printer_materials.mjs <scratch-dashboard-url>
// M1 Settings > Workshop > 3D printing > the printer: Replace its .3mf (its file chosen) gives it its Cura project; its .3mf's own material with
//    its temperatures, ready; what its .3mf fixes (layer height, the filament it takes), nothing it never slices with
// M2 Add a material: Cura's Generic PETG with Cura's values for this printer (215 / 70 °C)
// M3 Its Nozzle typed: 240 saved, in bold, its row 240 / 70 °C; its More settings never list the Nozzle's own setting again; 400 refused on
//    its own line, 240 kept; Back to Generic PETG's values: 215
// M4 Its settings: Find 'speed' lists Cura's own labels; Print Speed typed: listed as changed with its reset, the reset puts it back; Find
//    'layer height': Layer Height says where it lives (per project, on the printer's page)
// M5 A material made from another's values (PLA-CF from Generic PLA) says what to check first; no prototype material in Settings (19 Dec: the
//    printer page's Filament chooses it); PLA-CF first of the printer's list (the agent's printing tool), where a prototype starts
// M6 The printer's page: Print from the components makes prototypes in it, its Filament says so; its bed cannot slice yet and says why; the
//    settings icon opens Settings at this printer, Use these values there, and the bed slices; a PETG bed's Filament PETG · Generic PETG, its
//    Printing temperature 240; Supports Everywhere and Bed adhesion Brim (pictures) saved for this project, in bold
// M7 Slice: a profile made for that job on the slicer (oe-…), the slice ready, its start line heats to 240, Print reaches the mock printer; a raft
//    bed slices too
// M8 No unnamed field on the printer's page or in the printer's settings; pictures light and dark
// The check WRITES to the scratch copy (a printer added and removed, the slicer's address set and put back, the tray's printer, parts, settings
// and printing switch set and put back): run it against a scratch dashboard (ui_serve.sh), never :8765.
import assert from 'node:assert/strict';
import { execFileSync, spawn } from 'node:child_process';
import { rmSync } from 'node:fs';
import { createServer } from 'node:net';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { CMD, FIXTURES, args, launch, runTests, sleep } from './ux_cdp.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const { base } = args('check_ux_printer_materials.mjs');
const TRAY = FIXTURES.tray;
const page = await launch();
const { js, click, key, type, send } = page;
const W = ms => sleep(ms);
const freePort = () => new Promise(ok => { const s = createServer(); s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => ok(p)); }); });
const MOCKS = {};
process.once('exit', () => { for (const m of Object.values(MOCKS)) try { m.kill(); } catch {} });
async function mock(name, script, port) {          // a mock on 127.0.0.1, up once it says 'listening'
  const child = spawn('python3', [join(HERE, script), '--port', String(port)], { stdio: ['ignore', 'pipe', 'ignore'] });
  await new Promise((ok, no) => { child.stdout.once('data', ok); child.once('exit', () => no(Error(name + ' did not start'))); });
  MOCKS[name] = child;
  return child;
}
const desk = (w = 1440, h = 900) => send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: w < 700 }).then(() => W(900));
const api = id => '/p/' + id + '/manufacturing/';
const fetchJSON = p => js(`fetch(${JSON.stringify(p)},{cache:'no-store'}).then(r=>r.json())`);
const projectPost = (id, sub, body) => js(`(async()=>{const m=document.querySelector('meta[name=project-token]');
  const t=m && location.pathname==='/p/${id}/' ? m.content : (await (await fetch('/p/${id}/questions')).json()).token;
  const r=await fetch('${api(id)}${sub}',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':t},body:JSON.stringify(${JSON.stringify(body)})});return {status:r.status,body:await r.json()};})()`);
const workshopPost = (action, body, raw = null, query = '') => js(`(async()=>{const t=(await (await fetch('/workshop/token')).json()).token;
  const r=await fetch('/workshop/${action}${query}',{method:'POST',headers:{'X-Project-Token':t${raw ? '' : ",'Content-Type':'application/json'"}},body:${raw ? `Uint8Array.from(atob(${JSON.stringify(raw)}),c=>c.charCodeAt(0))` : `JSON.stringify(${JSON.stringify(body)})`}});
  return {status:r.status,body:await r.json()};})()`);
async function open(id, theme = 'light') {
  await send('Page.navigate', { url: 'about:blank' }); await W(200);
  await page.goto(base + '/p/' + id + '/#ws=manufacturing&theme=' + theme);
  await page.until(`document.querySelector('#method-tab-all') && document.querySelector('link[href$="workshop.css"]')?.sheet`, 'the methods and the workspace styles', 60000);
}
async function clickEl(expr, what) {                                  // a real click at the centre of the element an expression finds (scrolled into view)
  const p = await js(`(()=>{const e=${expr};if(!e)return null;e.scrollIntoView({block:'center',inline:'nearest'});const r=e.getBoundingClientRect();return r.width&&r.height?[r.x+r.width/2,r.y+r.height/2]:null;})()`);
  assert.ok(p, what + ': on screen');
  await click(p[0], p[1]);
}
const q = s => `document.querySelector(${JSON.stringify(s)})`;
const press = (s, what = s) => clickEl(q(s), what);
const byText = (s, text) => `[...document.querySelectorAll(${JSON.stringify(s)})].find(e=>e.textContent.trim()===${JSON.stringify(text)})`;
async function typeInto(expr, text, what) {                           // a field clicked, its text selected and typed over, then Tab (its change)
  await clickEl(expr, what);
  await key('a', CMD, { commands: ['selectAll'] }); await type(String(text)); await key('Tab');
}
async function choose(expr, words, what) {                            // a native select set to the option with these words (as the other checks set one), its change sent
  const ok = await js(`(()=>{const s=${expr};const o=s&&[...s.options].find(o=>o.textContent===${JSON.stringify(words)});if(!o)return false;s.focus();s.value=o.value;s.dispatchEvent(new Event('change',{bubbles:true}));return true;})()`);
  assert.ok(ok, what + ': the choice ' + words);
}
const ready = `(()=>{const r=document.querySelector('#ws-manufacturing [data-shop=workspace]');return r && !r.inert && r.getAttribute('aria-busy')!=='true';})()`;
async function method(k) {
  await press('#method-tab-' + k, k);
  await page.until(`document.getElementById('manufacturing-panel').dataset.method===${JSON.stringify(k)} && ${ready} && document.querySelector('#ws-manufacturing .mfg-makers') && !/Loading/.test(document.querySelector('#ws-manufacturing .mfg-makers').textContent)`, 'the ' + k + ' card with who makes it', 60000);
  await W(500);
}
const P = {};          // the test printer: id, name, port; the mocks' ports; what to put back
const printerNow = async () => (await fetchJSON('/workshop/state')).printers.find(p => p.id === P.id);
const typeOf = async t => (await printerNow()).materialRows.find(m => m.type === t);
const CARD = () => `document.querySelector('dialog.setp[open] details[data-focus="${P.id}"]')`;
const MAT = mid => `${CARD()}?.querySelector('details.shop-material[data-material="${mid}"]')`;
const rowOf = (box, label) => `[...(${box})?.querySelectorAll('.shop-set')||[]].find(r=>r.querySelector('label>span')?.firstChild?.textContent===${JSON.stringify(label)})`;
const card = () => js(`(()=>{const d=${CARD()};if(!d)return null;return {open:d.open,
  materials:[...d.querySelectorAll('.shop-materials details.shop-material')].map(m=>({id:m.dataset.material,open:m.open,summary:m.querySelector('summary strong').textContent,check:m.querySelector('summary small')?.textContent||''})),
  prototypes:d.querySelector('.shop-materials select[name=prototypes]')?.selectedOptions[0]?.textContent||null,
  add:[...(d.querySelector('select[name=add-material]')?.options||[])].map(o=>o.textContent),
  head:d.querySelector('.shop-3mf-head')?.textContent,main:[...d.querySelectorAll('.shop-3mf-main>div')].map(x=>x.querySelector('dt').textContent+': '+x.querySelector('dd').textContent),
  all:!!d.querySelector('.shop-3mf-more'),buttons:[...d.querySelectorAll(':scope>.shop-tools button')].map(b=>b.textContent),
  unnamed:d.querySelectorAll('input:not([name]):not([type=file]),select:not([name])').length};})()`);
async function settingsHere(cura = true, theme = 'light') {           // Settings > Workshop at 3D printing's printers, from Your printers' settings icon (a real click)
  await open(TRAY, theme); await method('printing');
  await press('#ws-manufacturing .mfg-makers h4:nth-of-type(2) .mfg-tool', 'Settings of your printers');
  await page.until(`document.querySelector('dialog.setp[open] #shop-tab-printing[aria-selected=true]') && ${CARD()}`, 'Settings at Workshop, the printer\'s row', 30000);
  if (!(await js(`${CARD()}.open`))) await clickEl(`${CARD()}.querySelector('summary')`, 'the printer\'s row');
  await page.until(`${CARD()}?.open && ${cura ? `${CARD()}.querySelector('.shop-materials')` : 'true'}`, 'the printer open' + (cura ? ', its materials' : ''), 20000);
}
async function openMaterial(mid, what) {
  if (!(await js(`${MAT(mid)}?.open`))) await clickEl(`${MAT(mid)}.querySelector('summary')`, what);
  await page.until(`${MAT(mid)}?.open && ${MAT(mid)}.querySelector('.shop-set')`, what + ': open', 10000);
}
async function closeSettings() { await key('Escape'); await page.until(`!document.querySelector('dialog.setp[open]')`, 'Settings closed', 20000); }
const mockState = () => fetch('http://127.0.0.1:' + P.port + '/mock/state').then(r => r.json());
async function untilMock(test, what, ms = 30000) { for (let t = 0; t < ms; t += 300) { try { if (test(await mockState())) return; } catch {} await W(300); } throw Error('Timed out: ' + what); }
async function confirm(what) {
  await page.until(`document.querySelector('dialog.bd-confirm[open] [data-bd-ok]')`, what + ': its question', 10000);
  await press('dialog.bd-confirm[open] [data-bd-ok]', what + ': yes');
}
const ROW = () => `#ws-manufacturing .mfg-printer[data-maker="${P.id}"]`;
async function enter() {                                              // the printer's own page, from Enter under the 3D printing card (a real click)
  await open(TRAY); await method('printing');
  await page.until(`document.querySelector('${ROW()}')?.dataset.state==='on'`, 'the printer answered', 20000);
  await press(`${ROW()} [data-enter]`, 'Enter');
  await page.until(`document.querySelector('#machine-panel .mm-name')?.textContent===${JSON.stringify(P.name)} && document.querySelector('#machine-bed')`, 'the printer\'s page', 30000);
  await W(600);
}
async function showBed(material) {                                     // the printer page's bed of that material, chosen on its card (a real click)
  const at = await js(`[...document.querySelectorAll('#machine-panel .mm-bedcard')].findIndex(c=>c.querySelector('small').textContent.startsWith(${JSON.stringify(material + ' ')}))`);
  assert.ok(at >= 0, 'a ' + material + ' bed on the printer\'s page');
  await clickEl(`document.querySelectorAll('#machine-panel .mm-bedcard')[${at}]`, 'the ' + material + ' bed');
  await page.until(`document.querySelectorAll('#machine-panel .mm-bedcard')[${at}].getAttribute('aria-pressed')==='true'`, 'the ' + material + ' bed shown', 10000);
  return at;
}
const stepNow = () => js(`(()=>{const s=document.querySelector('#mfg-dock .mm-acts .mm-step');return {label:s.textContent,off:s.disabled,hidden:s.hidden,msg:document.querySelector('#mfg-dock .mm-msg').textContent};})()`);
// (19 Dec) the bed's Filament on the printer page (slicing-panel.js): its material, its name, whether its parts print as prototypes in it
const materialRow = () => js(`(()=>{const s=document.querySelector('#machine-panel .sp select[name=filament]');return s&&{value:s.value,name:s.title,prototype:s.classList.contains('own')};})()`);

const tests = [
  ['setup: a mock printer and a mock slicer on 127.0.0.1, the slicer pointed at it; the printer connected (its Cura project comes in M1); the tray planned on it', async () => {
    await desk(); await open(TRAY);
    P.port = await freePort(); P.cura = await freePort(); P.name = 'UX materials ' + Date.now().toString(36);
    await mock('printer', 'mock_moonraker.py', P.port); await mock('slicer', 'mock_cura.py', P.cura);
    const st = await fetchJSON('/workshop/state');
    P.engine = st.engine; P.local = st.local?.phase || 'off';
    const e = await workshopPost('engine', { version: st.engine.version, enabled: true, url: 'http://127.0.0.1:' + P.cura, key: null });
    assert.equal(e.status, 200, 'the slicer pointed at the mock: ' + JSON.stringify(e.body).slice(0, 200));
    // (a printer connected with no material of its own yet: its .3mf gives it the one it has)
    const c = await workshopPost('connect', { name: P.name, driver: 'moonraker', url: '127.0.0.1:' + P.port, key: null, volume: [220, 220, 250], nozzle: 0.4, clearance: 5,
      origin: 'corner', series: 'klipper', model: '', version: 0 });
    assert.ok(c.status === 200 && c.body.result?.ok, 'connected: ' + JSON.stringify(c.body.result || c.body).slice(0, 300));
    P.id = c.body.result.id;
    P.file = join(tmpdir(), 'ux-materials-' + Date.now() + '.3mf');
    execFileSync('python3', [join(HERE, 'cura_fixture.py'), P.file]);          // (the checks' small Cura project: a PLA material at 200 / 60 °C; M1 gives it to the printer)
    const s = await fetchJSON(api(TRAY) + 'state');
    P.prefs = { enabled: s.enabled, printer: s.printer }; P.settings = s.settings || {};
    P.parts = Object.fromEntries(s.rows.filter(r => r.additive || r.prototype || r.selected).map(r => [r.id, { selected: !!r.selected, prototype: !!r.prototype, qty: r.qty, face: r.face, preset: r.preset, material: r.prototype ? r.material || '' : '' }]));
    P.progress = (await fetchJSON(api(TRAY) + 'progress')).records || {};
    P.off = (await fetchJSON(api(TRAY) + 'methods')).off || [];
    const pr = await projectPost(TRAY, 'preferences', { version: s.version, enabled: true, printer: P.id });
    assert.equal(pr.status, 200, 'the tray planned on it: ' + JSON.stringify(pr.body).slice(0, 200));
  }],
  ['M1 Settings > Workshop > 3D printing > the printer: Replace its .3mf (a real click, its file chosen) gives it its Cura project; its .3mf\'s own material with its temperatures, ready; what its .3mf fixes, nothing it never slices with', async () => {
    await settingsHere(false);
    assert.ok(!(await js(`!!${CARD()}.querySelector('.shop-materials')`)), 'no Cura project yet: no materials to set');
    // (the page's own button opens the file chooser; the check answers it with the fixture, as a person picks a file)
    await send('Page.setInterceptFileChooserDialog', { enabled: true });
    const chosen = new Promise(ok => page.listeners.push(m => { if (m.method === 'Page.fileChooserOpened') ok(m.params); }));
    await clickEl(byText(`dialog.setp[open] details[data-focus="${P.id}"] .shop-tools button`, 'Replace its .3mf'), 'Replace its .3mf');
    const chooser = await Promise.race([chosen, W(10000).then(() => null)]);
    assert.ok(chooser?.backendNodeId, 'Replace its .3mf opens a file chooser');
    await send('DOM.setFileInputFiles', { files: [P.file], backendNodeId: chooser.backendNodeId });
    await send('Page.setInterceptFileChooserDialog', { enabled: false });
    await page.until(`${CARD()}?.open && ${CARD()}.querySelector('.shop-materials details.shop-material')`, 'its Cura project read: its materials', 30000);
    rmSync(P.file, { force: true });
    assert.equal((await printerNow()).slicerProfile?.app, 'Cura', 'its Cura project kept');
    const own = (await printerNow()).materialRows;
    assert.equal(own.length, 1, 'one material, its .3mf\'s: ' + JSON.stringify(own).slice(0, 300));
    const c = await card();
    assert.ok(/^PLA · .+ · 200 \/ 60 °C$/.test(c.materials[0]?.summary) && !c.materials[0].check, 'PLA with its name and 200 / 60 °C, nothing to check: ' + JSON.stringify(c.materials));
    assert.ok(/^From its \.3mf\s*Cura/.test(c.head) && c.main.includes('Filament: 1.75 mm') && c.main.some(m => /^Layer height: /.test(m)) && !c.all,
      'its .3mf: Cura, its layer height and filament, no list of values it never slices with: ' + JSON.stringify(c));
    assert.ok(c.prototypes === null && c.add[0] === 'Add a material' && c.add.at(-1) === 'From a Cura material file…', 'one material: no choice for prototypes; Add a material: ' + c.add.slice(0, 4));
    assert.deepEqual(c.buttons, ['Replace its .3mf', 'Remove printer'], 'its own buttons');
    assert.ok(!(await js(`/CFS|Materials ·/.test(${CARD()}.querySelector('.mfg-facts').textContent)`)), 'no maker\'s material list');
    await page.shot('m1-printer-materials-light');
  }],
  ['M2 Add a material: Cura\'s Generic PETG, with Cura\'s values for this printer', async () => {
    const c = await card(), want = c.add.find(t => /^PETG · Generic PETG/.test(t));
    assert.ok(want, 'Cura\'s Generic PETG offered: ' + c.add.join(' | '));
    await choose(`${CARD()}.querySelector('select[name=add-material]')`, want, 'Add a material');
    await page.until(`[...${CARD()}.querySelectorAll('details.shop-material summary strong')].some(s=>s.textContent==='PETG · Generic PETG · 215 / 70 °C')`, 'PETG added: 215 / 70 °C', 30000);
    const petg = await typeOf('PETG');
    assert.ok(petg && /Generic PETG/.test(petg.sourceLabel), 'from Cura\'s Generic PETG: ' + JSON.stringify(petg).slice(0, 300));
    P.petg = petg.id;
  }],
  ['M3 Its Nozzle typed: 240 saved, in bold, its row 240 / 70 °C; 400 refused on its own line; Back to Generic PETG\'s values: 215', async () => {
    await openMaterial(P.petg, 'PETG');
    const nozzle = rowOf(MAT(P.petg), 'Nozzle');
    assert.ok(await js(`!!${nozzle}?.querySelector('input')`), 'its Nozzle field');
    await typeInto(`${nozzle}.querySelector('input')`, 240, 'its Nozzle');
    await page.until(`[...${CARD()}.querySelectorAll('details.shop-material summary strong')].some(s=>s.textContent==='PETG · Generic PETG · 240 / 70 °C')`, 'saved: 240 / 70 °C', 20000);
    await page.until(`${nozzle}?.classList.contains('shop-own') && ${nozzle}.querySelector('input').value==='240' && getComputedStyle(${nozzle}.querySelector('input')).fontWeight==='500'`, 'its own value, in bold', 10000);
    const n = (await typeOf('PETG')).main.find(f => f.label === 'Nozzle');
    assert.ok(n.value === 240 && n.own, 'saved for this printer\'s PETG: ' + JSON.stringify(n));
    await page.shot('m3-material-edited-light');
    // its More settings: its other values, never a main field's own setting a second time (one control each), its changed value included
    await clickEl(`${MAT(P.petg)}.querySelector('details.shop-more>summary')`, 'More settings');
    await typeInto(`${MAT(P.petg)}.querySelector('details.shop-more input[name=find]')`, 'temperature', 'More settings: Find');
    await page.until(`${MAT(P.petg)}.querySelector('details.shop-more .shop-setting[data-key=material_print_temperature]')`, 'its other temperatures found', 20000);
    assert.equal(await js(`${MAT(P.petg)}.querySelectorAll('details.shop-more .shop-setting[data-key=default_material_print_temperature]').length`), 0,
      'the Nozzle field\'s own setting not listed again under More settings');
    await clickEl(`${MAT(P.petg)}.querySelector('details.shop-more>summary')`, 'More settings closed');
    await typeInto(`${nozzle}.querySelector('input')`, 400, 'its Nozzle');
    await page.until(`(()=>{const l=${nozzle}?.querySelector('.shop-bad[role=alert]');return l && !l.hidden && l.textContent.length>3;})()`, '400 refused on its own line', 15000);
    const said = await js(`({line:${nozzle}.querySelector('.shop-bad').textContent,value:${nozzle}.querySelector('input').value})`);
    assert.ok(said.value === '240' && (await typeOf('PETG')).main.find(f => f.label === 'Nozzle').value === 240, '240 kept: ' + JSON.stringify(said));
    console.log('  400 °C: ' + said.line);
    await clickEl(byText(`dialog.setp[open] details[data-focus="${P.id}"] details.shop-material[data-material="${P.petg}"] .shop-tools button`, 'Back to Generic PETG\'s values'), 'Back to Generic PETG\'s values');
    await page.until(`[...${CARD()}.querySelectorAll('details.shop-material summary strong')].some(s=>s.textContent==='PETG · Generic PETG · 215 / 70 °C')`, 'Generic PETG\'s 215 again', 20000);
    assert.ok(!(await typeOf('PETG')).main.some(f => f.own), 'none of its own values left');
    await typeInto(`${nozzle}.querySelector('input')`, 240, 'its Nozzle');          // (240 again: the PETG bed below prints at it)
    await page.until(`[...${CARD()}.querySelectorAll('details.shop-material summary strong')].some(s=>s.textContent==='PETG · Generic PETG · 240 / 70 °C')`, '240 again', 20000);
  }],
  ['M4 Its settings: Find \'speed\' lists Cura\'s labels; Print Speed typed: listed as changed with its reset, which puts it back; Find \'layer height\': where Layer Height lives', async () => {
    const box = `${CARD()}.querySelector('.shop-settings')`;
    await typeInto(`${box}.querySelector('input[name=find]')`, 'speed', 'Find a setting');
    await page.until(`!!${rowOf(box, 'Print Speed')}`, 'Print Speed found', 20000);
    const labels = await js(`[...${box}.querySelectorAll('.shop-setting')].map(r=>r.querySelector('label>span').firstChild.textContent)`);
    assert.ok(labels.length >= 3 && labels.every(l => !/_/.test(l)), 'Cura\'s own labels, no keys: ' + labels.slice(0, 8).join(', '));
    const was = +(await js(`${rowOf(box, 'Print Speed')}.querySelector('input').value`)), now = Math.max(10, Math.round(was * 0.8));
    await typeInto(`${rowOf(box, 'Print Speed')}.querySelector('input')`, now, 'Print Speed');
    await page.until(`fetch('/workshop/state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.printers.find(p=>p.id===${JSON.stringify(P.id)}).changed.some(r=>r.label==='Print Speed' && r.value===${now}))`, 'Print Speed saved for this printer', 20000);
    const listed = `[...${box}.querySelectorAll('.shop-setlist')][0]`;
    await page.until(`(()=>{const r=${rowOf(listed, 'Print Speed')};return !!r && r.classList.contains('shop-own') && !!r.querySelector('.shop-reset') && r.querySelector('input').value==='${now}';})()`, 'listed as changed, in bold, with its reset', 15000);
    const row = (await printerNow()).changed.find(r => r.label === 'Print Speed');
    if (row.also?.length) assert.ok(await js(`/^Also changes: /.test([...${rowOf(listed, 'Print Speed')}.querySelectorAll('.shop-note')].map(n=>n.textContent).join(' '))`), 'what else it changes, said on its row');
    await page.shot('m4-settings-found-light');
    await clickEl(`${rowOf(listed, 'Print Speed')}.querySelector('.shop-reset')`, 'Print Speed\'s reset');
    await page.until(`fetch('/workshop/state',{cache:'no-store'}).then(r=>r.json()).then(s=>!s.printers.find(p=>p.id===${JSON.stringify(P.id)}).changed.some(r=>r.label==='Print Speed'))`, 'Print Speed as its .3mf has it again', 20000);
    await typeInto(`${box}.querySelector('input[name=find]')`, 'layer height', 'Find a setting');
    await page.until(`!!${rowOf(box, 'Layer Height')}`, 'Layer Height found', 20000);
    const lh = await js(`(()=>{const r=${rowOf(box, 'Layer Height')};return {control:!!r.querySelector('input,select'),value:r.querySelector('.shop-value')?.textContent,note:[...r.querySelectorAll('.shop-note')].map(n=>n.textContent).join(' ')};})()`);
    assert.ok(!lh.control && lh.value && /Per project, on the printer's page/.test(lh.note), 'locked, saying where it lives: ' + JSON.stringify(lh));
  }],
  ['M5 A material made from another\'s values (PLA-CF from Generic PLA) says what to check first; Prototypes print in it', async () => {
    const c = await card(), want = c.add.find(t => /^PLA-CF · /.test(t));
    assert.ok(want, 'PLA-CF offered, from another material\'s values: ' + c.add.join(' | '));
    await choose(`${CARD()}.querySelector('select[name=add-material]')`, want, 'Add a material');
    await page.until(`fetch('/workshop/state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.printers.find(p=>p.id===${JSON.stringify(P.id)}).materialRows.some(m=>m.type==='PLA-CF'))`, 'PLA-CF added', 20000);
    const cf = await typeOf('PLA-CF');
    P.cf = cf.id;
    assert.ok(cf.check, 'its values are another material\'s: to check first: ' + JSON.stringify(cf).slice(0, 300));
    await page.until(`${MAT(cf.id)}?.querySelector('summary small')?.textContent===${JSON.stringify(cf.check)}`, 'its reason on its row', 10000);
    // (19 Dec) what a print is made of is chosen where it prints (the printer page's Filament): no prototype material in Settings; the agent's
    // printing tool still orders the list (the first: what a prototype starts in), as here
    assert.equal(await js(`!!${CARD()}.querySelector('select[name=prototypes]')`), false, 'no prototype material in Settings');
    const pr = await printerNow();
    assert.equal((await workshopPost('material', { op: 'prototypes', material: cf.id, id: P.id, version: pr.version })).status, 200, 'PLA-CF first');
    await page.until(`fetch('/workshop/state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.printers.find(p=>p.id===${JSON.stringify(P.id)}).materialRows[0].type==='PLA-CF')`, 'PLA-CF first: prototypes start in it', 20000);
    assert.equal((await fetchJSON(api(TRAY) + 'state')).printers.find(p => p.id === P.id).materials[0], 'PLA-CF', 'the project\'s plan: PLA-CF first');
    await page.shot('m5-prototypes-light');
    assert.equal((await card()).unnamed, 0, 'every field of its settings named');
    await closeSettings();
  }],
  ['M6 The printer\'s page: prototypes in PLA-CF from Print; its bed cannot slice yet and says why; the settings icon opens Settings at this printer, Use these values, the bed slices; the PETG bed\'s Material row; Supports Everywhere and Bed adhesion Brim saved, in bold', async () => {
    // components first (as on main): two rows selected in the dock (their boxes), Print: those on this printer's beds, prototypes in its first material
    await press('#method-tab-all', 'All components');
    await page.until(`document.querySelectorAll('#print-parts tr.mfg-row').length`, 'the components in the dock', 30000);
    await js(`window.BoardViewer.select('')`); await W(600);
    const ROWS = `[...document.querySelectorAll('#print-parts tr.mfg-row button[data-members]')]`;
    await clickEl(`${ROWS}[0].closest('tr').querySelector('input.mfg-check')`, 'the first row\'s box');
    await clickEl(`${ROWS}[1].closest('tr').querySelector('input.mfg-check')`, 'the second row\'s box');
    await page.until(`!document.querySelector('#mfg-dock .mfg-printside .mm-step').hidden && !document.querySelector('#mfg-dock .mfg-printside .mm-step').disabled`, 'Print ready', 15000);
    await press('#mfg-dock .mfg-printside .mm-step', 'Print');
    await page.until(`document.querySelector('#machine-panel .mm-name')?.textContent===${JSON.stringify(P.name)}`, 'the printer\'s page', 30000);
    let s = await fetchJSON(api(TRAY) + 'state');
    const protos = s.rows.filter(r => r.selected && r.prototype);
    assert.ok(protos.every(r => r.material === 'PLA-CF'), 'a prototype prints in the printer\'s first material: ' + JSON.stringify(protos.map(r => [r.id, r.material])));
    // (as a part's print settings in Manufacturing would: one of them a PLA-CF prototype, the other a PETG one, so a bed of each)
    const chosen = s.rows.filter(r => r.selected).slice(0, 2);
    assert.equal(chosen.length, 2, 'two components on the beds');
    for (const [r, m] of [[chosen[0], 'PLA-CF'], [chosen[1], 'PETG']]) {
      s = await fetchJSON(api(TRAY) + 'state');
      const res = await projectPost(TRAY, 'part', { version: s.partVersion, part: r.id, choice: { selected: true, prototype: true, qty: r.qty, face: r.face, preset: r.preset, material: m } });
      assert.equal(res.status, 200, r.id + ' a ' + m + ' prototype: ' + JSON.stringify(res.body).slice(0, 200));
    }
    await enter();
    s = await fetchJSON(api(TRAY) + 'state');
    assert.ok(['PLA-CF', 'PETG'].every(m => s.beds.some(b => b.material === m)), 'a PLA-CF bed and a PETG bed: ' + s.beds.map(b => b.material));
    await showBed('PLA-CF');
    const blocked = s.beds.find(b => b.material === 'PLA-CF').sliceBlock;
    assert.ok(blocked, 'the PLA-CF bed cannot slice yet: its material is to check');
    await page.until(`(()=>{const s=document.querySelector('#mfg-dock .mm-acts .mm-step');return s.textContent==='Slice' && s.disabled && document.querySelector('#mfg-dock .mm-msg').textContent===${JSON.stringify(blocked)};})()`, 'Slice off, its reason under it', 15000);
    const fil = await materialRow();
    assert.ok(fil.value === 'PLA-CF' && fil.prototype, 'its Filament: PLA-CF, its parts prototypes in it: ' + JSON.stringify(fil));
    await page.shot('m6-bed-blocked-light');
    // the settings icon beside Slicing: Settings at this printer; Use these values on PLA-CF
    await press('#machine-panel .mm-printer .mm-more', 'Settings of ' + P.name);
    await page.until(`document.querySelector('dialog.setp[open] #shop-tab-printing[aria-selected=true]') && ${CARD()}?.open`, 'Settings at this printer, open', 30000);
    await openMaterial(P.cf, 'PLA-CF');
    await clickEl(byText(`dialog.setp[open] details[data-focus="${P.id}"] details.shop-material[data-material="${P.cf}"] .shop-tools button`, 'Use these values'), 'Use these values');
    await page.until(`fetch('/workshop/state',{cache:'no-store'}).then(r=>r.json()).then(s=>!s.printers.find(p=>p.id===${JSON.stringify(P.id)}).materialRows.find(m=>m.type==='PLA-CF').check)`, 'PLA-CF checked', 20000);
    await page.until(`!${MAT(P.cf)}?.querySelector('summary small')`, 'nothing to check on its row', 10000);
    await closeSettings();
    await page.until(`(()=>{const s=document.querySelector('#mfg-dock .mm-acts .mm-step');return s.textContent==='Slice' && !s.disabled;})()`, 'the PLA-CF bed slices now', 20000);
    // the PETG bed: its Filament, its name, and its temperature as it is sliced (More settings, Material)
    await showBed('PETG');
    await page.until(`document.querySelector('#machine-panel .sp select[name=filament]')?.value==='PETG' && document.querySelector('#machine-panel .sp select[name=filament]').title==='Generic PETG'`, 'PETG · Generic PETG', 15000);
    await press('#machine-panel .sp-moreb', 'More settings');
    for (const g of ['material', 'support', 'adhesion']) await js(`document.querySelector('#machine-panel .sp-group[data-group=${g}]').open=true`);
    await page.until(`document.querySelector('#machine-panel .sp-r[data-k=material_print_temperature] input')?.value==='240'`, 'its Printing temperature 240', 15000);
    // (19 Dec) Supports Everywhere, Bed adhesion Brim, each a picture: this project's own, every bed sliced with them, in bold
    await clickEl(`document.querySelector('#machine-panel .sp-r[data-k=support] input[value=everywhere]').closest('label')`, 'Supports: Everywhere');
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.settings.support_enable===true && s.settings.support_type==='everywhere')`, 'Supports Everywhere saved', 20000);
    await clickEl(`document.querySelector('#machine-panel .sp-r[data-k=adhesion_type] input[value=brim]').closest('label')`, 'Bed adhesion: Brim');
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.settings.adhesion_type==='brim' && s.beds.every(b=>!b.cura || b.cura.adhesion_type==='brim'))`, 'Bed adhesion Brim saved, every bed', 20000);
    await page.until(`['support','adhesion_type'].every(n=>{const r=document.querySelector('#machine-panel .sp-r[data-k='+n+']');return r.classList.contains('own') && getComputedStyle(r.querySelector('.sp-lab')).fontWeight==='500';}) && document.querySelector('#machine-panel .sp-r[data-k=support] input[value=everywhere]').checked`, 'shown as its own, in bold', 15000);
    await page.shot('m6-printer-page-light');
  }],
  ['M7 Slice: a profile made for that job (oe-…), the slice ready, its start line heats to 240, Print reaches the mock printer; a raft bed slices too', async () => {
    const at = await showBed('PETG');
    let c = await stepNow();
    assert.ok(c.label === 'Slice' && !c.off, 'Slice ready: ' + JSON.stringify(c));
    await press('#mfg-dock .mm-acts .mm-step', 'Slice');
    await page.until(`/^Print/.test(document.querySelector('#mfg-dock .mm-acts .mm-step')?.textContent||'') && !document.querySelector('#mfg-dock .mm-acts .mm-step').disabled`, 'sliced: Print', 60000);
    const made = (await fetch('http://127.0.0.1:' + P.cura + '/profiles').then(r => r.json())).profiles.map(p => p.id);
    assert.ok(made.some(id => /^oe-[0-9a-f]{24}$/.test(id)), 'a profile made for this job on the slicer: ' + made.join(', '));
    const s = await fetchJSON(api(TRAY) + 'state'), bed = s.beds.filter(b => b.material === 'PETG')[0] || s.beds[at], job = s.jobs.find(j => j.stamp === bed.stamp && j.state === 'ready');
    assert.ok(job && /^oe-/.test(bed.profile || ''), 'the bed\'s job, sliced with its own profile: ' + JSON.stringify({ job, profile: bed.profile }));
    const code = await js(`fetch('${api(TRAY)}gcode?id=${job.id}').then(r=>r.text())`);
    assert.ok(/EXTRUDER_TEMP=240\b/.test(code), 'its start line heats the nozzle to 240: ' + (code.match(/^START_PRINT.*$/m) || ['no start line'])[0]);
    await press('#mfg-dock .mm-acts .mm-step', 'Print');
    await confirm('Print');
    await untilMock(m => m.print === 'printing' && /^oe-[0-9a-f]{24}\.gcode$/.test(m.file), 'the mock printer printing the sent file', 45000);
    await page.until(`/^Printing/.test(document.querySelector('#mfg-dock .mm-doing')?.textContent||'')`, 'the controller: Printing', 20000);
    await press('#mfg-dock .mm-stop', 'Stop');
    await confirm('Stop');
    await untilMock(m => m.print === 'cancelled', 'the mock printer stopped');
    // (a raft's layers come before the first: a bed with one slices and is checked as any other) (19 Dec: its picture in More settings)
    await js(`(()=>{const m=document.querySelector('#machine-panel .sp-more');if(m.hidden)document.querySelector('#machine-panel .sp-moreb').click();document.querySelector('#machine-panel .sp-group[data-group=adhesion]').open=true;})()`);
    await clickEl(`document.querySelector('#machine-panel .sp-r[data-k=adhesion_type] input[value=raft]').closest('label')`, 'Bed adhesion: Raft');
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.settings.adhesion_type==='raft')`, 'Bed adhesion Raft saved', 20000);
    await page.until(`(()=>{const s=document.querySelector('#mfg-dock .mm-acts .mm-step');return s.textContent==='Slice' && !s.disabled;})()`, 'the raft bed: Slice', 20000);
    await press('#mfg-dock .mm-acts .mm-step', 'Slice');
    await page.until(`/^Print/.test(document.querySelector('#mfg-dock .mm-acts .mm-step')?.textContent||'') || /fail/i.test(document.querySelector('#mfg-dock .mm-slicer')?.textContent||'')`, 'the raft bed sliced', 60000);
    c = await stepNow();
    assert.ok(/^Print/.test(c.label), 'the raft bed sliced and its G-code checked: ' + JSON.stringify(c));
  }],
  ['M8 No unnamed field on the printer\'s page; pictures light and dark', async () => {
    assert.equal(await js(`document.querySelectorAll('#machine-panel input:not([name]), #machine-panel select:not([name])').length`), 0, 'the printer\'s page: every field named');
    await page.shot('m8-printer-page-1440-light');
    // (the dark picture is taken in the dark theme: Settings opened on a page loaded dark, its materials light on a dark ground)
    await desk(1440, 900); await settingsHere(true, 'dark');
    await openMaterial(P.petg, 'PETG');
    const look = await js(`(()=>{const l=s=>{const m=s.match(/\\d+(\\.\\d+)?/g).map(Number);return (0.2126*m[0]+0.7152*m[1]+0.0722*m[2])/255;};const m=${MAT(P.petg)};
      const ground=e=>{for(;e;e=e.parentElement){const c=getComputedStyle(e).backgroundColor;if(!/^rgba\\(.*, 0\\)$|^transparent$/.test(c))return c;}return 'rgb(255, 255, 255)';};
      return {theme:document.documentElement.dataset.theme,ground:l(ground(m)),
        summary:l(getComputedStyle(m.querySelector('summary strong')).color),field:l(getComputedStyle(${rowOf(MAT(P.petg), 'Nozzle')}.querySelector('input')).color)};})()`);
    assert.ok(look.theme === 'dark' && look.ground < 0.1 && look.summary > 0.5 && look.field > 0.5, 'dark: its materials read light on a dark ground: ' + JSON.stringify(look));
    await page.shot('m8-printer-materials-1440-dark');
    await closeSettings();
    await js(`localStorage.setItem('folding-board-theme','light')`);
  }],
  ['clean up: the tray\'s printer, parts, settings and printing switch put back, the test printer removed, the slicer put back, the mocks stopped', async () => {
    await open(TRAY);
    let s = await fetchJSON(api(TRAY) + 'state');
    for (const r of s.rows) {
      const was = P.parts?.[r.id] || (r.selected || r.prototype ? { selected: false, prototype: false, qty: r.qty, face: r.face, preset: r.preset, material: '' } : null);
      if (!was || (!!r.selected === was.selected && !!r.prototype === was.prototype && (r.prototype ? r.material || '' : '') === was.material)) continue;
      s = await fetchJSON(api(TRAY) + 'state');
      const res = await projectPost(TRAY, 'part', { version: s.partVersion, part: r.id, choice: { ...was, qty: r.qty, face: r.face, preset: r.preset } });
      assert.equal(res.status, 200, 'put back: ' + r.id + ' ' + JSON.stringify(res.body).slice(0, 200));
    }
    if (P.settings) {
      s = await fetchJSON(api(TRAY) + 'state');
      const res = await projectPost(TRAY, 'settings', { version: s.version, settings: P.settings });
      assert.equal(res.status, 200, 'the tray\'s settings put back: ' + JSON.stringify(res.body).slice(0, 200));
    }
    if (P.progress) {          // the parts the sent bed marked printing: their status as it was
      const now = (await fetchJSON(api(TRAY) + 'progress')).records || {};
      for (const [id, rec] of Object.entries(now)) {
        const was = P.progress[id];
        if ((was?.status || 'needed') === rec.status) continue;
        const res = await projectPost(TRAY, 'progress', { component: id, status: was?.status || 'needed',
          ...(was?.status === 'ordered' ? { supplier: was.supplier || '', orderDate: was.orderDate || '', expected: was.expected || '' } : {}) });
        assert.equal(res.status, 200, 'its status put back: ' + id + ' ' + JSON.stringify(res.body).slice(0, 200));
      }
    }
    if (P.prefs) {
      s = await fetchJSON(api(TRAY) + 'state');
      const res = await projectPost(TRAY, 'preferences', { version: s.version, enabled: P.prefs.enabled, printer: P.prefs.printer === P.id ? '' : P.prefs.printer });
      assert.equal(res.status, 200, 'the tray\'s printing put back: ' + JSON.stringify(res.body));
    }
    if (P.off?.includes('printing')) {
      const m = await fetchJSON(api(TRAY) + 'methods');
      if (!m.off.includes('printing')) assert.equal((await projectPost(TRAY, 'methods', { version: m.version, off: 'printing' })).status, 200, '3D printing off again, as it was');
    }
    const st = await fetchJSON('/workshop/state');
    for (const p of st.printers.filter(x => x.id === P.id || /^UX materials /.test(x.name))) {
      assert.equal((await workshopPost('remove', { id: p.id, version: p.version })).status, 200, 'removed ' + p.name);
    }
    if (P.engine) {          // (a local slicer that runs keeps its own setting: switching the engine off would stop it)
      const now = (await fetchJSON('/workshop/state')).engine, keepOn = !P.engine.enabled && ['on', 'starting'].includes(P.local);
      const res = await workshopPost('engine', { version: now.version, enabled: keepOn || P.engine.enabled, url: P.engine.url, key: null });
      assert.equal(res.status, 200, 'the slicer put back');
    }
    if (P.file) rmSync(P.file, { force: true });
    for (const m of Object.values(MOCKS)) m.kill();
  }],
];
const only = process.env.UX_ONLY ? new RegExp(process.env.UX_ONLY) : null;          // (UX_ONLY=<regex>: the tests whose name matches)
const failed = await runTests(page, only ? tests.filter(([name]) => only.test(name)) : tests);
await page.close();
process.exit(failed ? 1 : 0);
