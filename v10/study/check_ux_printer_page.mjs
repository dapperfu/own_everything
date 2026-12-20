// (13 Dec) The 3D printer page in Manufacturing. Under the method selectors (top left), who makes each method: its suppliers or your own machines,
// their settings in a pop-up. A connected printer can be entered: a sub page in the left panel (a small back arrow at its top left returns to
// Manufacturing) that works as a slicer: the slicing settings on the left, the build bed, and the bottom panel split between the components (left)
// and the machine's controller (right: connected in green; send to print, pause, stop). 3D printers only, for now.
// Real pointer input (CDP mouse events at the element boxes); every test also asserts zero page exceptions. A mock Moonraker printer
// (mock_moonraker.py) and a mock of the slicer's API (mock_cura.py) on 127.0.0.1, so Send to print runs end to end: slice, the G-code checked
// (validate_gcode), uploaded, started.
//   node v10/study/check_ux_printer_page.mjs <scratch-dashboard-url>
// R1 Under the 3D printing card, who makes it: its provider and your printers, the mock printer's dot green, Connected, Check and Enter; another
//    method's suppliers under its card (the chosen one marked); the overview keeps only its numbers.
// R2 A settings icon opens the method's pop-up (the printers, the suppliers); Esc closes it, the focus back on that icon.
// R3 Enter opens the printer's page: the back arrow and its name, its slicing settings (its profile from the .3mf), its bed at its real size in the 3D
//    view, the dock in two halves (the components it can print, its controller: Connected in green, Send to print, Pause, Resume, Stop and no other
//    button); the back arrow returns to the methods as they were. (14 Dec) 3D printing switched off (as the agent does) is on again once a printer's
//    page was entered, on its card too. (16 Dec: a printer's material and any slicer setting chosen per printer and material) its main settings
//    are the workshop's list (Supports and Bed adhesion added: on a bed sliced with a profile set by hand they are that profile's, 'From its
//    profile'); 'From its profile' shows the profile and the bed's material with where it is chosen (no Supports row: Supports is in the form); the
//    settings icon beside Slicing opens the printer's every other setting.
// R4 Choosing a component puts it on the bed (the plan's bed and the bed drawn), taking it off takes it away.
// R5 Send to print reaches the mock printer (the checked G-code uploaded and started) and the controller shows it printing.
// R6 Pause, Resume and Stop reach the mock printer and the controller follows.
// R7 The mock printer stops: the dot turns grey and says Offline, on the page and under the card (where Connect replaces Check); slicing
//    needs no printer: Slice stays ready and Enter still opens its page.
// R8 Pictures: 1440 and 1280 wide, light and dark, and a 390 px phone.
// R9 The sliced bed's G-code; a click picks a part (the left panel stays the print settings); Rotate's fly-out takes its Z typed, Scale's its size
//    typed; the Delete key takes it off the bed.
// R10 (15 Dec) The bed's tools are Design's own (ui-kit.js: the same buttons); its Z ring turns a part, its X arrow moves it along X, the part itself
//    dragged into free room keeps every other part where it was and never lands over another; Scale by 5 % steps; the resets and Arrange.
// R11 (15 Dec) The bed moves as the main 3D view: a right-button drag (a two-finger click on a trackpad) moves the plate with the pointer; the wheel zooms.
// The check WRITES to the scratch copy (a printer added and removed, the slicer's address set and put back, the tray's printing preference set and put
// back, its 3D printing switched off and on again, its print selection changed and put back): run it against a scratch dashboard (ui_serve.sh), never :8765.
import assert from 'node:assert/strict';
import { execFileSync, spawn } from 'node:child_process';
import { readFileSync, rmSync } from 'node:fs';
import { createServer } from 'node:net';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { FIXTURES, args, launch, runTests, sleep } from './ux_cdp.mjs';

const HERE = dirname(fileURLToPath(import.meta.url));
const { base } = args('check_ux_printer_page.mjs');
const TRAY = FIXTURES.tray, BOARD = 'folding-board';
const page = await launch();
const { js, click, key, send } = page;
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
const pagePath = id => '/p/' + id + '/';          // (13 Dec: the board too, at its project path; '/' opens the Projects page)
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
  await page.goto(base + pagePath(id) + '#ws=manufacturing&theme=' + theme);
  await page.until(`document.querySelector('#method-tab-all') && document.querySelector('link[href$="workshop.css"]')?.sheet`, 'the methods and the workspace styles', 60000);
}
async function clickEl(expr, what) {                                  // a real click at the centre of the element an expression finds (scrolled into view)
  const p = await js(`(()=>{const e=${expr};if(!e)return null;e.scrollIntoView({block:'nearest',inline:'nearest'});const r=e.getBoundingClientRect();return r.width&&r.height?[r.x+r.width/2,r.y+r.height/2]:null;})()`);
  assert.ok(p, what + ': on screen');
  await click(p[0], p[1]);
}
const q = s => `document.querySelector(${JSON.stringify(s)})`;
const press = (s, what = s) => clickEl(q(s), what);
const ready = `(()=>{const r=document.querySelector('#ws-manufacturing [data-shop=workspace]');return r && !r.inert && r.getAttribute('aria-busy')!=='true';})()`;
async function method(k) {
  await press('#method-tab-' + k, k);
  await page.until(`document.getElementById('manufacturing-panel').dataset.method===${JSON.stringify(k)} && ${ready} && document.querySelector('#ws-manufacturing .mfg-makers') && !/Loading/.test(document.querySelector('#ws-manufacturing .mfg-makers').textContent)`, 'the ' + k + ' card with who makes it', 60000);
  await W(500);
}
const ROW = () => `#ws-manufacturing .mfg-printer[data-maker="${P.id}"]`;
// (13 Dec) each title of who makes it (the suppliers; in 3D printing also your printers) with its settings icon at its right end, which opens that
// title's settings; none on a row, none beside the card
async function titleGears(k, want) {
  const g = await js(`(()=>{const nav=document.querySelector('#ws-manufacturing [data-shop=methods]'),card=document.getElementById('method-tab-${k}'),box=nav.querySelector('.mfg-makers');
    return {titles:[...box.querySelectorAll('h4')].map(h=>{const t=h.querySelector('.mfg-tool'),a=h.getBoundingClientRect(),b=t?.getBoundingClientRect();
        return [h.textContent,t?.getAttribute('aria-label'),!!b&&a.right-b.right<=2&&Math.abs((b.top+b.bottom)/2-(a.top+a.bottom)/2)<=2];}),
      tools:nav.querySelectorAll('.mfg-tool').length,inRows:box.querySelectorAll('.mfg-maker .mfg-tool').length,under:(n=>n?.matches('.mfg-switch')?n.nextElementSibling:n)(card.nextElementSibling)===box};})()`);          // (14 Dec: under the card's row, its switch at its right)
  assert.deepEqual(g.titles, want.map(([t, l]) => [t, l, true]), 'each title, its settings icon at its right end: ' + JSON.stringify(g.titles));
  assert.ok(g.tools === want.length && g.inRows === 0 && g.under, 'no other settings icon (none on a row, none beside the card): ' + JSON.stringify(g));
}
// (13 Dec: every setting lives in Settings) an icon opens Settings at Workshop, at its method's tab and part
async function settingsAt(k, part) {
  await page.until(`document.querySelector('dialog.setp[open] #set-tab-workshop[aria-selected=true]') && document.querySelector('#shop-tab-${k}[aria-selected=true]')
    && document.querySelector('[data-focus="${k}:${part}"]')`, 'Settings at Workshop, ' + k + ', ' + part, 30000);
}
const P = {};          // the test printer: id, name, port; the mocks' ports; what to put back
const mockState = () => fetch('http://127.0.0.1:' + P.port + '/mock/state').then(r => r.json());
async function untilMock(test, what, ms = 30000) { for (let t = 0; t < ms; t += 300) { try { if (test(await mockState())) return; } catch {} await W(300); } throw Error('Timed out: ' + what); }
const control = () => js(`(()=>{const c=document.querySelector('#mfg-dock .mm-control');if(!c)return null;
  const b=s=>{const e=c.querySelector(s);return e&&{label:e.getAttribute('aria-label')||e.textContent,off:e.disabled,hidden:e.hidden};};
  return {conn:c.querySelector('.mm-conn').textContent,state:c.querySelector('.mm-conn').dataset.state,dot:getComputedStyle(c.querySelector('.mm-dot')).backgroundColor,
    doing:c.querySelector('.mm-doing').textContent,msg:c.querySelector('.mm-msg').textContent,step:b('.mm-step'),hold:b('.mm-hold'),stop:b('.mm-stop'),
    printerShown:!!c.querySelector('.mm-conn').closest('.mm-row').getClientRects().length,doingShown:!!c.querySelector('.mm-doing').getClientRects().length,
    slicerShown:!!c.querySelector('.mm-slicer').closest('.mm-row').getClientRects().length};})()`);
// (14 Dec) ONE step button, Slice then Print; Pause/Resume and Stop as icons while this project's print runs
async function enter() {
  await press(`${ROW()} [data-enter]`, 'Enter');
  await page.until(`document.querySelector('#machine-panel .mm-name')?.textContent===${JSON.stringify(P.name)} && document.querySelector('#machine-bed')`, 'the printer\'s page', 30000);
  await page.until(`document.querySelector('#mfg-dock .mm-conn')?.dataset.state==='on'`, 'its controller: Connected', 30000);
  await W(800);
}
const okColor = () => js(`(()=>{const d=document.createElement('i');d.style.color='var(--ok)';document.body.append(d);const c=getComputedStyle(d).color;d.remove();return c;})()`);
async function confirm(what) {
  await page.until(`document.querySelector('dialog.bd-confirm[open] [data-bd-ok]')`, what + ': its question', 10000);
  await press('dialog.bd-confirm[open] [data-bd-ok]', what + ': yes');
}

const tests = [
  ['setup: a mock printer (connected, its Creality Print profile) and a mock slicer on 127.0.0.1, the slicer pointed at it', async () => {
    await desk(); await open(TRAY);
    P.port = await freePort(); P.cura = await freePort(); P.name = 'UX printer ' + Date.now().toString(36);
    await mock('printer', 'mock_moonraker.py', P.port); await mock('slicer', 'mock_cura.py', P.cura);
    const st = await fetchJSON('/workshop/state');
    P.engine = st.engine; P.local = st.local?.phase || 'off';
    const e = await workshopPost('engine', { version: st.engine.version, enabled: true, url: 'http://127.0.0.1:' + P.cura, key: null });
    assert.equal(e.status, 200, 'the slicer pointed at the mock: ' + JSON.stringify(e.body).slice(0, 200));
    const c = await workshopPost('connect', { name: P.name, driver: 'moonraker', url: '127.0.0.1:' + P.port, key: null, volume: [220, 220, 250], nozzle: 0.4, clearance: 5,
      origin: 'corner', profiles: { PETG: 'ux-mock', PLA: 'ux-mock' }, series: 'creality-k2', model: '', version: 0 });
    assert.ok(c.status === 200 && c.body.result?.ok, 'connected: ' + JSON.stringify(c.body.result || c.body).slice(0, 300));
    P.id = c.body.result.id;
    const file = join(tmpdir(), 'ux-printer-profile-' + Date.now() + '.3mf');
    execFileSync('python3', ['-c', `import zipfile,json,sys
with zipfile.ZipFile(sys.argv[1],'w') as z:
  z.writestr('Metadata/project_settings.config',json.dumps(dict(printable_area=['0x0','220x0','220x215','0x215'],printable_height='245',nozzle_diameter=['0.4'],layer_height='0.2',filament_type=['PETG'],enable_support='0',print_settings_id='0.20mm Standard')))
  z.writestr('3D/3dmodel.model','<model><metadata name="Application">CrealityPrint-6.0</metadata></model>')`, file]);
    const rec = (await fetchJSON('/workshop/state')).printers.find(p => p.id === P.id);
    const im = await workshopPost('import-printer-profile', null, readFileSync(file).toString('base64'), '?' + new URLSearchParams({ id: P.id, version: rec.version }));
    rmSync(file, { force: true });
    assert.ok(im.status === 200 && im.body.result?.profile?.supports === false, 'its slicer profile (supports off): ' + JSON.stringify(im.body).slice(0, 300));
    const s = await fetchJSON(api(TRAY) + 'state');
    P.prefs = { enabled: s.enabled, printer: s.printer };
    P.selected = Object.fromEntries(s.rows.filter(r => r.additive || r.prototype).map(r => [r.id, r.selected]));
    P.progress = (await fetchJSON(api(TRAY) + 'progress')).records || {};          // (a bed sent marks its parts printing: put back at the end)
  }],
  // ---- R1 ----
  ['R1 under the 3D printing card: its provider and your printers, the mock printer\'s dot green with Connected, Check and Enter; the overview keeps its numbers only', async () => {
    await open(TRAY); await method('printing');
    await page.until(`document.querySelector('${ROW()}')?.dataset.state==='on'`, 'the printer answered: its dot', 20000);
    const m = await js(`(()=>{const box=document.querySelector('#ws-manufacturing .mfg-makers'),card=document.getElementById('method-tab-printing'),row=box.querySelector('[data-maker="${P.id}"]');
      return {after:(n=>n?.matches('.mfg-switch')?n.nextElementSibling:n)(card.nextElementSibling)===box,heads:[...box.querySelectorAll('h4')].map(h=>h.textContent),provider:box.querySelector('h4+.mfg-maker').textContent,
        row:row.textContent,dot:getComputedStyle(row.querySelector('.mm-dot')).backgroundColor,buttons:[...row.querySelectorAll('button')].filter(b=>!b.hidden).map(b=>b.getAttribute('aria-label')||b.textContent),
        overview:[...document.querySelectorAll('#ws-manufacturing .mfg-ov>div')].map(d=>d.dataset.k),line:!!document.querySelector('#manufacturing-panel .mfg-chosen,#manufacturing-panel .mfg-makers')};})()`);
    assert.ok(m.after, 'right under the chosen card');
    assert.deepEqual(m.heads, ['Suppliers', 'Your printers']);
    assert.equal(m.provider, 'None yet', 'no 3D printing provider in the builder yet');
    assert.ok(m.row.includes(P.name) && m.row.includes('Connected'), 'the printer, connected: ' + m.row);
    assert.equal(m.dot, await okColor(), 'its dot is green');
    assert.deepEqual(m.buttons, ['Check ' + P.name, 'Enter ' + P.name], 'Check and Enter, no settings of its own');
    await titleGears('printing', [['Suppliers', 'Settings of the 3D printing suppliers'], ['Your printers', 'Settings of your printers']]);
    assert.ok(m.overview.every(k => ['cost', 'delivery', 'needed'].includes(k)) && !m.line, 'the overview: cost, delivery and needed only (' + m.overview + ')');
    await press(`${ROW()} [data-check]`, 'Check');
    await page.until(`document.querySelector('${ROW()}')?.dataset.state==='on'`, 'still connected after Check', 10000);
    await page.shot('r1-makers-printing');
    console.log('  ' + m.row);
  }],
  ['R1 another method: its suppliers under its card, the chosen one marked (the board\'s laser cutting)', async () => {
    await open(BOARD); await method('laser');
    await page.until(`document.querySelectorAll('#ws-manufacturing .mfg-makers .mfg-maker[data-maker]').length`, 'its suppliers', 30000);
    const d = await fetchJSON(api(BOARD) + 'suppliers?kit=mine&rear=frame&process=laser&currency=EUR&qty=1');
    const m = await js(`(()=>{const box=document.querySelector('#ws-manufacturing .mfg-makers');return {head:box.querySelector('h4').textContent,rows:[...box.querySelectorAll('.mfg-maker[data-maker]')].map(r=>r.dataset.maker),
      chosen:[...box.querySelectorAll('.mfg-maker.is-chosen')].map(r=>r.querySelector('strong').textContent)};})()`);
    assert.equal(m.head, 'Suppliers');
    assert.deepEqual(m.rows, [...d.providers, ...(d.ownProviders || [])].map(s => s.id), 'every supplier of the method');
    assert.deepEqual(m.chosen, d.choice?.provider ? [d.choice.name] : [], 'the chosen one marked');
    await titleGears('laser', [['Suppliers', 'Settings of the Laser cutting suppliers']]);
    await page.shot('r1-makers-laser');
  }],
  // ---- R2 ----
  ['R2 a title\'s settings icon opens Settings at Workshop, at its method\'s tab and part (your machines: the printer; the suppliers: the project\'s list); Esc closes it, the focus back on that icon', async () => {
    for (const [id, k, nth, part] of [[TRAY, 'printing', 2, 'machines'], [BOARD, 'laser', 1, 'providers']]) {
      await open(id); await method(k);
      const sel = `#ws-manufacturing .mfg-makers h4:nth-of-type(${nth}) .mfg-tool`, label = await js(`${q(sel)}.getAttribute('aria-label')`);
      await press(sel, label);
      await settingsAt(k, part);
      const s = await js(`(()=>{const p=document.getElementById('set-panel-workshop');return {tabs:[...p.querySelectorAll('.shop-tabs [role=tab]')].map(b=>b.textContent),
        parts:[...p.querySelectorAll('.shop-subtabs [role=tab]')].map(b=>b.textContent+(b.getAttribute('aria-selected')==='true'?'*':'')),
        cards:[...p.querySelectorAll('.shop-split>.shop-card .shop-head h2')].map(h=>h.textContent),
        printer:[...p.querySelectorAll('[data-focus="printing:machines"] details>summary')].map(s=>s.textContent).join(' | ')};})()`);
      assert.deepEqual(s.tabs.slice(0, 5), ['3D printing', 'Laser cutting', 'Bending', 'CNC milling', 'PCB'], 'a tab per method');
      if (k === 'printing') {          // (14 Dec) two tabs, Suppliers and Your printers; in Your printers the slicer on the left, the printers on the right
        assert.deepEqual(s.parts, ['Suppliers', 'Your printers*'], 'its two tabs, Your printers open: ' + s.parts);
        assert.deepEqual(s.cards, ['Slicer', 'Your printers'], 'the slicer beside the printers: ' + s.cards);
        assert.ok(s.printer.includes(P.name) && s.printer.includes('Add a printer'), 'your printers, and Add a printer: ' + s.printer);
      } else {
        await page.until(`document.querySelector('[data-focus="laser:providers"] .mfg-sheet [data-shop=made-head]')`, 'the project\'s suppliers', 30000);
        assert.equal(await js(`document.querySelector('[data-focus="laser:providers"] [data-shop=made-head] h3').textContent`), 'Suppliers', 'its suppliers in Settings');
      }
      await key('Escape');
      await page.until(`!document.querySelector('dialog.setp[open]') && document.activeElement?.getAttribute('aria-label')===${JSON.stringify(label)}`, 'closed, the focus back on ' + label, 20000);
    }
  }],
  // ---- R3 ----
  ['R3 Enter: the back arrow, its name and facts, its slicing settings to edit (a change saved, bold; reset), its beds, its bed at its real size, the dock in two halves (its parts; Connected and ONE step button); 3D printing switched off is on again', async () => {
    // (14 Dec) 3D printing switched off (as the agent does): entering a printer's page switches it on again (workshop.change), its card shows it
    const was = await fetchJSON(api(TRAY) + 'methods');
    assert.equal((await projectPost(TRAY, 'methods', { version: was.version, off: 'printing' })).status, 200, '3D printing off');
    await open(TRAY); await method('printing');
    assert.ok(await js(`document.querySelector('#ws-manufacturing .mfg-switch[data-method="printing"]').getAttribute('aria-checked')==='false'`), 'its switch off');
    await page.until(`document.querySelector('${ROW()}')?.dataset.state==='on'`, 'connected', 20000);
    await enter();
    const v = await js(`(()=>{const r=e=>{const b=e.getBoundingClientRect();return {l:b.left,r:b.right,t:b.top,b:b.bottom,w:b.width,h:b.height};},panel=document.getElementById('machine-panel');
      return {first:document.getElementById('ws-manufacturing').firstElementChild===panel,back:panel.querySelector('.mm-head').firstElementChild.getAttribute('aria-label'),
        methods:document.querySelector('#ws-manufacturing .mfg-methods').getClientRects().length,overview:document.getElementById('manufacturing-panel').getClientRects().length,
        facts:!!panel.querySelector('.mm-facts'),title:panel.querySelector('.mm-head h3').textContent,
        rows:[...panel.querySelectorAll('.sp-row')].filter(x=>!x.hidden).map(x=>x.querySelector('.sp-word').textContent),
        inputs:Object.fromEntries([...panel.querySelectorAll('.sp-r input.sp-f')].map(i=>[i.name,i.value])),
        pattern:panel.querySelector('.sp-r[data-k=infill_pattern] .sp-patb')?.title,calib:panel.querySelector('.sp-r[data-k=bed_calibration] input')?.checked,
        fromProfile:[...panel.querySelectorAll('.sp-r')].filter(x=>x.querySelector('input,select,button.sp-patb')?.disabled).map(x=>x.dataset.k),
        filament:panel.querySelector('.sp select[name=filament]').value,moreOpen:!panel.querySelector('.sp-more').hidden,
        more:panel.querySelector('.mm-printer .mm-more:not([hidden])')?.getAttribute('aria-label'),
        beds:panel.querySelectorAll('.mm-bedcard').length,pressed:panel.querySelector('.mm-bedcard[aria-pressed=true] b')?.textContent,
        bed:r(document.getElementById('machine-bed')),view:r(document.getElementById('view')),dock:r(document.getElementById('mfg-dock')),nav:document.querySelector('.mm-bednav').textContent,
        parts:r(document.querySelector('#mfg-dock .mm-parts')),control:r(document.querySelector('#mfg-dock .mm-control')),table:document.querySelector('#mfg-dock .mfg-scroll').getClientRects().length,
        side:document.querySelector('#mfg-dock .mfg-printside')?.getClientRects().length||0,
        boardTools:document.getElementById('vt').checkVisibility({visibilityProperty:true})};})()`);
    assert.ok(v.first && v.back === 'Back to the methods', 'the back arrow at the top left, then its name');
    assert.equal(v.methods + v.overview, 0, 'the methods and the overview step aside');
    const me = (await fetchJSON(api(TRAY) + 'state')).printers.find(p => p.id === P.id);
    // (20 Dec: each thing said once) the head says Slicing; the build size is the 3D view's (nav, below), no facts line repeats it
    assert.ok(v.title === 'Slicing' && !v.facts && me.volume.length === 3, 'Slicing, no facts line: ' + JSON.stringify([v.title, v.facts]));
    const plan = await fetchJSON(api(TRAY) + 'state'), r = plan.beds[0].recipe, b0 = plan.beds[0];          // (the bed's recipe: the printer's profile and the parts' preset, fdm_recipe.py)
    // (19 Dec) its Slicing: three rows (Filament: the bed's; Detail; Strength), More settings folded; there, the recipe's values as the bed is
    // sliced, and Supports and Bed adhesion, which a bed sliced with a profile set by hand takes from that profile (its Creality Print printer's
    // beds here): not changed here
    assert.deepEqual(v.rows, ['Filament', 'Detail', 'Strength'], 'three rows: ' + JSON.stringify(v.rows));
    assert.ok(v.filament === b0.material && !v.moreOpen, 'the bed\'s filament, More settings folded: ' + v.filament);
    const n = x => String(+(+x).toFixed(2));
    assert.deepEqual(Object.fromEntries(Object.entries(v.inputs).map(([k, x]) => [k, n(x)])), { layer_height: n(r.layer_height), line_width: n(r.line_width), wall_line_count: n(r.wall_line_count),
      top_layers: n(r.top_layers), bottom_layers: n(r.bottom_layers), infill_sparse_density: n(r.infill_sparse_density) }, 'its recipe, as the bed is sliced: ' + JSON.stringify(v.inputs));
    assert.ok(v.pattern && v.pattern.toLowerCase().replace(/\s+/g, '') === r.infill_pattern.replace(/_/g, ''), 'its infill pattern as a picture: ' + v.pattern);
    assert.deepEqual(v.fromProfile.sort(), ['adhesion_type', 'support'], 'Supports and Bed adhesion are its profile\'s: ' + JSON.stringify(v.fromProfile));
    assert.equal(v.more, 'Settings of ' + P.name, 'its own values and materials: the settings icon on the printer at the bottom');
    assert.ok(v.beds === plan.beds.length && v.pressed === 'Bed 1', 'its beds as cards, the first shown: ' + v.beds);
    assert.equal(v.calib, !!plan.settings.bed_calibration, 'the bed self-calibration as saved (off unless turned on: 14 Dec)');
    assert.ok(Math.abs(v.bed.t - v.view.t) <= 1 && Math.abs(v.bed.b - v.dock.t) <= 2 && v.bed.w >= v.view.w - 1, 'the bed fills the 3D view down to the dock');
    assert.ok(v.nav.includes(me.volume.slice(0, 2).join(' × ') + ' mm'), 'its real size: ' + v.nav);
    assert.ok(!v.boardTools, 'the board\'s own tools step aside');
    assert.ok(v.table === 0 && v.side === 0 && v.parts.r <= v.control.l + 1 && Math.abs(v.parts.t - v.control.t) <= 1, 'the dock in two halves: the parts left, the controller right');
    const c = await control();
    assert.ok(c.conn === 'Connected' && c.state === 'on' && c.dot === await okColor(), 'Connected, green: ' + JSON.stringify(c));
    assert.ok(c.step && !c.step.hidden && ['Slice', 'Print', 'Print again'].includes(c.step.label) && c.hold.hidden && c.stop.hidden, 'ONE step button, no pause or stop: ' + JSON.stringify(c));
    // (20 Dec: slicing needs no printer) at Slice the controller shows the button only (no printer row, no slicer row while it is ready);
    // once there is something to print, the printer's row and what it does
    if (c.step.label === 'Slice') assert.ok(!c.printerShown && !c.doingShown && !c.slicerShown, 'Slice: the button only: ' + JSON.stringify(c));
    else assert.ok(c.printerShown && /Ready/.test(c.doing), 'Print: the printer\'s row, what it does: ' + JSON.stringify(c));
    // a setting changed like in a slicer (More settings opened): saved for this project, every bed sliced with it, shown bold; its reset puts the
    // design's back
    await press('#machine-panel .sp-moreb', 'More settings');
    await js(`(()=>{const d=document.querySelector('#machine-panel .sp-group[data-group=infill]');d.open=true;const i=d.querySelector('input[name=infill_sparse_density]');i.focus();i.value='15';i.dispatchEvent(new Event('change',{bubbles:true}));i.blur();})()`);
    // (19 Dec) every bed with it, a load-bearing one (Functional) never under its own recipe
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.settings.infill_sparse_density===15 && s.beds.every(b=>b.recipe.infill_sparse_density===Math.max(15,(b.floor||{}).infill_sparse_density||0)))`, 'infill 15 % saved, every bed (a load-bearing one at its own)', 20000);
    await page.until(`document.querySelector('#machine-panel .sp-r[data-k=infill_sparse_density]').classList.contains('own') && !document.querySelector('#machine-panel .mm-reset').hidden && document.querySelector('#machine-panel .sp-count').textContent==='1'`, 'shown as its own, counted, with the reset', 15000);
    // (19 Dec) Strength: one move sets several settings at once (walls, infill, top and bottom), the value it names; the reset again after
    await js(`(()=>{const i=document.querySelector('#machine-panel .sp-row[data-row=strength] input');i.value='5';i.dispatchEvent(new Event('change',{bubbles:true}));})()`);
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.settings.strength===5 && !('infill_sparse_density' in s.settings) && s.beds.every(b=>b.recipe.wall_line_count>=5 && b.recipe.infill_sparse_density>=50))`, 'Strength Max: 5 walls, 50 %, every bed', 20000);
    await page.until(`document.querySelector('#machine-panel .sp-row[data-row=strength] input').getAttribute('aria-valuetext')==='Max' && document.querySelector('#machine-panel .sp-row[data-row=strength] .sp-slider').dataset.state==='set'`, 'named Max', 15000);
    await press('#machine-panel .mm-reset', 'the reset');
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>!Object.keys(s.settings).length && s.beds[0].recipe.infill_sparse_density===${r.infill_sparse_density})`, 'the design\'s settings again', 20000);
    await page.until(`+document.getElementById('machine-bed').dataset.triangles>0`, 'the bed drawn with its parts', 20000);
    await page.shot('r3-printer-page-1440-light');
    await press('#machine-panel .mm-back', 'the back arrow');
    await page.until(`!document.getElementById('machine-panel') && !document.getElementById('machine-bed') && document.querySelector('#method-tab-printing[aria-selected=true]') && document.querySelector('${ROW()}')`, 'the methods as they were', 15000);
    assert.ok(await js(`document.activeElement===document.querySelector('${ROW()} [data-enter]')`), 'the focus back on Enter');
    assert.ok(await js(`document.querySelector('#mfg-dock .mfg-scroll').getClientRects().length>0 && !document.querySelector('#mfg-dock .mm-dock')`), 'the components\' table back in the dock');
    assert.ok(await js(`document.querySelector('#ws-manufacturing .mfg-switch[data-method="printing"]').getAttribute('aria-checked')==='true' && !document.getElementById('method-tab-printing').classList.contains('is-off')`), '3D printing on again, on its card');
    assert.deepEqual((await fetchJSON(api(TRAY) + 'methods')).off, was.off.filter(k => k !== 'printing'), 'and saved');
  }],
  // ---- R4 ----
  ['R4 components first: two rows selected in the dock (a click, then ⌘ and a click), Print on its right: exactly those on the beds, the printer\'s page open; one turned onto another face; one taken off', async () => {
    await open(TRAY); await press('#method-tab-all', 'All components');
    await page.until(`document.querySelectorAll('#print-parts tr.mfg-row').length`, 'the components in the dock', 30000);
    // (14 Dec) the quarter is there, empty, until a selection
    await js(`window.BoardViewer.select('')`); await W(600);
    const side = await js(`(()=>{const a=document.querySelector('#mfg-dock .mfg-printside'),s=document.querySelector('#mfg-dock .mfg-scroll').getBoundingClientRect(),b=a.getBoundingClientRect();
      return {shown:[...a.children].filter(c=>!c.hidden).map(c=>c.className),right:s.right<=b.left+1,share:b.width/(b.right-s.left)};})()`);
    assert.ok(side.shown.length === 0 && side.right && side.share <= 0.34, 'the right quarter, nothing in it before a selection: ' + JSON.stringify(side));
    // (14 Dec: checkboxes to select more than one component) two rows' boxes checked: their components selected
    const st0 = await fetchJSON(api(TRAY) + 'state'), ROWS = `[...document.querySelectorAll('#print-parts tr.mfg-row button[data-members]')]`;
    const members = await js(`${ROWS}.slice(0,2).map(b=>JSON.parse(b.dataset.members))`);
    assert.equal(members.length, 2, 'two rows of components in the dock');
    const want = [...new Set(members.flat())].filter(id => st0.rows.some(r => r.id === id)).sort();
    await clickEl(`${ROWS}[0].closest('tr').querySelector('input.mfg-check')`, 'the first row\'s box');
    await clickEl(`${ROWS}[1].closest('tr').querySelector('input.mfg-check')`, 'the second row\'s box');
    await page.until(`window.BoardViewer.selection().length===${want.length} && /^${want.length} components? selected/.test(document.querySelector('#mfg-dock .mps-count').textContent) && !document.querySelector('#mfg-dock .mfg-printside .mm-step').hidden && !document.querySelector('#mfg-dock .mfg-printside .mm-step').disabled`, want.length + ' selected, Print ready', 15000);
    assert.ok(await js(`${ROWS}.slice(0,2).every(b=>b.closest('tr').querySelector('input.mfg-check').checked)`), 'both boxes checked');
    await page.shot('r4-components-print-quarter-1440-light');
    const chosen = (await js(`window.BoardViewer.selection()`)).filter(id => st0.rows.some(r => r.id === id)).sort();
    assert.deepEqual(chosen, want, 'the two rows\' components selected');
    await press('#mfg-dock .mfg-printside .mm-step', 'Print');
    await page.until(`document.querySelector('#machine-panel .mm-name')?.textContent===${JSON.stringify(P.name)} && document.querySelector('#mfg-dock .mm-part[data-part]')`, 'the printer\'s page, on them', 30000);
    let s = await fetchJSON(api(TRAY) + 'state');
    assert.deepEqual([...new Set(s.beds.flatMap(b => b.placed.map(p => p.id)))].sort(), chosen, 'exactly the chosen ones on the beds');
    assert.ok(s.enabled && s.printer === P.id, 'planned on this printer');
    const listed = await js(`[...document.querySelectorAll('#mfg-dock .mm-part[data-part]')].map(l=>({id:l.dataset.part,face:l.querySelector('select.mm-face')?.value,off:!!l.querySelector('.mfg-tool')}))`);
    assert.ok(listed.length >= 1 && listed.every(l => l.face && l.off), 'the bed\'s parts, each with how it lies and its cross: ' + JSON.stringify(listed));
    const turn = listed[0].id;
    await js(`(()=>{const s=document.querySelector('#mfg-dock .mm-part[data-part="${turn}"] select.mm-face');s.value='+Z';s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.rows.find(r=>r.id===${JSON.stringify(turn)}).face==='+Z')`, turn + ' on its top', 20000);
    await js(`(()=>{const s=document.querySelector('#mfg-dock .mm-part[data-part="${turn}"] select.mm-face');s.value='auto';s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.rows.find(r=>r.id===${JSON.stringify(turn)}).face==='auto')`, turn + ' back to Auto', 20000);
    await W(1500);          // (14 Dec: the second change was sent over the first's version: 'Settings changed on another device'; now sent again over the new one)
    assert.ok(!/another device/.test(await js(`document.querySelector('#mfg-dock .mm-msg').textContent`)), 'two changes in a row: no version error');
    if (chosen.length > 1) {
      const gone = chosen.find(id => id !== turn) || chosen[1];
      await page.until(`document.querySelector('#mfg-dock .mm-part[data-part="${gone}"] .mfg-tool')`, gone + ' listed', 15000);
      await press(`#mfg-dock .mm-part[data-part="${gone}"] .mfg-tool`, 'take ' + gone + ' off');
      await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>!s.beds.some(b=>b.placed.some(p=>p.id===${JSON.stringify(gone)})))`, gone + ' off the beds', 20000);
    }
    await page.until(`+document.getElementById('machine-bed').dataset.triangles>0`, 'the bed drawn', 20000);
    await page.shot('r4-printer-page-from-components-1440-light');
    console.log('  printed from the components: ' + chosen.join(', '));
  }],
  // ---- R5, R6 ----
  ['R5 the step button: Slice (the G-code checked), then Print reaches the mock printer and the controller shows it printing', async () => {
    let c = await control();
    if (c.step.label !== 'Slice') {          // (a bed sliced before: this check slices it again from a fresh plan)
      assert.ok(['Print', 'Print again'].includes(c.step.label), 'Slice or Print: ' + JSON.stringify(c.step));
    } else {
      assert.ok(!c.step.off, 'Slice ready: ' + JSON.stringify(c));
      await press('#mfg-dock .mm-acts .mm-step', 'Slice');
      // (15 Dec: a slice still running must not look failed) while it slices: its time and a moving bar
      await page.until(`/^Slicing · \\d+:\\d\\d$/.test(document.querySelector('#mfg-dock .mm-slicer')?.textContent||'') && !document.querySelector('#mfg-dock .mm-wait').hidden`, 'the slicer row: Slicing, its time, the moving bar', 15000);
      await page.until(`/^Print/.test(document.querySelector('#mfg-dock .mm-acts .mm-step')?.textContent||'') && !document.querySelector('#mfg-dock .mm-acts .mm-step').disabled`, 'sliced: the button says Print', 45000);
      // (15 Dec) the print's time and filament from the sliced file itself (its header, as the printer reads it), kept once it is sent
      const sliced = await js(`document.querySelector('#mfg-dock .mm-slicer').textContent`), job0 = (await fetchJSON(api(TRAY) + 'state')).jobs.find(j => j.state === 'ready');
      assert.ok(/^Sliced · \d+ (h \d\d )?min print( · \d+ g)?$/.test(sliced) && job0?.printTime > 0, 'the slicer row: Sliced, the print\'s time: ' + sliced + ' ' + JSON.stringify(job0));
    }
    // (15 Dec: the slicer and the printer apart) two named rows: the slicer says Sliced, the printer its own state
    const rows = await js(`[...document.querySelectorAll('#mfg-dock .mm-control .mm-row')].map(r=>[r.querySelector('.mm-lab').textContent,r.lastElementChild.className,r.lastElementChild.textContent,r.lastElementChild.dataset.state])`);
    assert.ok(rows.length === 2 && rows[0][0] === 'Slicer' && rows[0][1] === 'mm-slicer' && rows[0][3] === 'done' && /^Sliced/.test(rows[0][2]) && rows[1][0] === 'Printer' && rows[1][1] === 'mm-conn',
      'Slicer: Sliced; Printer: its own row: ' + JSON.stringify(rows));
    await press('#mfg-dock .mm-acts .mm-step', 'Print');
    await confirm('Print');
    await untilMock(s => s.print === 'printing' && /^oe-[0-9a-f]{24}\.gcode$/.test(s.file), 'the mock printer printing the sent file', 45000);
    const s = await mockState();
    assert.ok(s.files.includes(s.file), 'the file uploaded is the one it prints');
    await page.until(`/^Printing/.test(document.querySelector('#mfg-dock .mm-doing')?.textContent||'')`, 'the controller: Printing', 20000);
    c = await control();
    assert.ok(/Printing · bed \d+ · 10 %/.test(c.doing) && c.step.hidden && !c.hold.hidden && c.hold.label === 'Pause' && !c.hold.off && !c.stop.hidden && !c.stop.off, 'printing: Pause and Stop as icons, no step: ' + JSON.stringify(c));
    const job = (await fetchJSON(api(TRAY) + 'state')).jobs.find(j => 'oe-' + j.id + '.gcode' === s.file);
    assert.equal(job?.state, 'sent', 'the job of this project, sent');
    assert.ok(job.printTime > 0, 'a sent job keeps its print time: ' + JSON.stringify(job));
    // (15 Dec: the print time in the printer's row) under the bar: the time left, when it ends, the layer, from what the printer says (a K2's
    // record: 1200 s printed of the file's 4000 s at 30 %: 47 min left)
    await fetch('http://127.0.0.1:' + P.port + '/mock/state?print=printing&progress=0.3&printed=1200&layer=20&layers=305&estimate=4000');
    await page.until(`/^47 min left · ends (?:[A-Z][a-z]{2} )?\\d\\d:\\d\\d · layer 20 \\/ 305$/.test(document.querySelector('#mfg-dock .mm-when')?.textContent||'')`, 'the printer row: 47 min left, its end, the layer', 30000)
      .catch(async e => {          // (15 Dec: a gate under load timed out here once; say what the page and the printer showed)
        const seen = await js(`({when:document.querySelector('#mfg-dock .mm-when')?.textContent,doing:document.querySelector('#mfg-dock .mm-doing')?.textContent,conn:document.querySelector('#mfg-dock .mm-conn')?.textContent})`).catch(() => null);
        const m = await mockState().catch(() => ({}));
        throw Error(e.message + ' · the page: ' + JSON.stringify(seen) + ' · the printer: ' + JSON.stringify({ print: m.print, file: m.file, progress: m.progress, printed: m.printed, layer: m.layer, layers: m.layers, estimate: m.estimate }));
      });
    await page.shot('r5-printing-1440-light');
  }],
  ['R5b the printing card in Manufacturing: the small printer at work, how far and the time left, Pause and Resume from it, a click on it opens the printer', async () => {
    // (15 Dec: show clearly that it prints) the printer's controls and a miniature printer at work; a click on it opens the printer
    await press('#machine-panel .mm-back', 'the back arrow');
    await page.until(`!document.getElementById('machine-panel')`, 'back on the methods', 15000);
    const card = '#mfg-dock .mfg-printside .mps-printer.mps-card';
    await page.until(`(()=>{const c=document.querySelector('${card}');return !!c && !c.hidden && c.getClientRects().length>0 && /^Printing$/.test(c.querySelector('strong').textContent)
      && /^bed \\d+ · 30 %$/.test(c.querySelector('.mps-what span').textContent) && /^47 min left · ends (?:[A-Z][a-z]{2} )?\\d\\d:\\d\\d$/.test(c.querySelector('small').textContent);})()`, 'the printing card: Printing, bed, 30 %, the time left', 30000);
    const look = await js(`(()=>{const c=document.querySelector('${card}'),m=c.querySelector('.mps-mini').getBoundingClientRect(),h=c.querySelector('.mps-mini .mps-head');
      return {what:c.querySelector('.mps-what span').textContent,mini:[Math.round(m.width),Math.round(m.height)],moving:getComputedStyle(h).animationName,bar:c.querySelector('.mm-bar i').style.width,
        part:+c.querySelector('.mps-part').getAttribute('height'),hold:c.querySelector('.mps-hold').getAttribute('aria-label'),stop:!c.querySelector('.mps-stop').hidden,
        open:c.querySelector('.mps-open').tagName+' '+c.querySelector('.mps-open').textContent,role:c.getAttribute('role')};})()`);
    const fits = await js(`(()=>{const c=document.querySelector('${card}').getBoundingClientRect(),d=document.querySelector('#mfg-dock').getBoundingClientRect();return c.top>=d.top && c.bottom<=Math.min(d.bottom,innerHeight)+0.5;})()`);
    assert.ok(fits, 'the card fits in the dock, nothing cut off');
    assert.ok(/^bed \d+ · 30 %$/.test(look.what) && look.mini[0] === 48 && look.mini[1] === 42 && look.moving === 'mps-head' && look.bar === '30%' && Math.abs(look.part - 7.8) < 0.05
      && look.hold === 'Pause' && look.stop && look.open === 'BUTTON Open printer' && look.role === 'group', 'the card: ' + JSON.stringify(look));
    await page.shot('r5b-printing-card-1440-light');
    await press(card + ' .mps-hold', 'Pause on the card');
    await untilMock(s => s.print === 'paused', 'the mock printer paused from the card');
    await page.until(`(()=>{const c=document.querySelector('${card}');return c?.dataset.print==='paused' && c.querySelector('strong').textContent==='Paused' && c.querySelector('.mps-hold').getAttribute('aria-label')==='Resume'
      && getComputedStyle(c.querySelector('.mps-head')).animationPlayState==='paused';})() && !document.getElementById('machine-panel')`, 'the card: Paused, its head still, Resume, still in Manufacturing', 15000);
    await press(card + ' .mps-hold', 'Resume on the card');
    await untilMock(s => s.print === 'printing', 'the mock printer printing again from the card');
    await page.until(`document.querySelector('${card}')?.dataset.print==='printing'`, 'the card: Printing again', 15000);
    await press(card + ' .mps-what', 'the card');
    await page.until(`document.querySelector('#machine-panel .mm-name')?.textContent===${JSON.stringify(P.name)} && document.querySelector('#machine-bed')`, 'its printer page, from the card', 30000);
    await page.until(`/^Printing/.test(document.querySelector('#mfg-dock .mm-doing')?.textContent||'')`, 'the controller: Printing', 20000);
  }],
  ['R6 Pause, Resume and Stop (icons) reach the mock printer and the controller follows', async () => {
    await press('#mfg-dock .mm-hold', 'Pause');
    await untilMock(s => s.print === 'paused', 'the mock printer paused');
    await page.until(`/^Paused/.test(document.querySelector('#mfg-dock .mm-doing')?.textContent||'')`, 'the controller: Paused', 15000);
    let c = await control();
    assert.ok(c.hold.label === 'Resume' && !c.hold.off, 'Resume ready: ' + JSON.stringify(c.hold));
    await press('#mfg-dock .mm-hold', 'Resume');
    await untilMock(s => s.print === 'printing', 'the mock printer printing again');
    await page.until(`/^Printing/.test(document.querySelector('#mfg-dock .mm-doing')?.textContent||'')`, 'the controller: Printing again', 15000);
    await press('#mfg-dock .mm-stop', 'Stop');
    await confirm('Stop');
    await untilMock(s => s.print === 'cancelled', 'the mock printer stopped');
    await page.until(`/^Stopped/.test(document.querySelector('#mfg-dock .mm-doing')?.textContent||'')`, 'the controller: Stopped', 15000);
    c = await control();
    assert.ok(!c.step.hidden && c.step.label === 'Print again' && !c.step.off && c.hold.hidden && c.stop.hidden, 'ready to print again: ' + JSON.stringify(c));
  }],
  // ---- R9 ---- (14 Dec) the G-code shown once sliced, the component more transparent or turned off; a click selects a component, to rotate or
  // scale it; the Delete key deletes it. (15 Dec) the left panel stays the print settings; beside the rotate icon in the 3D view, a small pop-up
  // for a precise rotation in X, Y or Z
  ['R9 the sliced bed shows its G-code (its layers, the parts a ghost or hidden); a click picks a part, the left panel stays the print settings; Rotate\'s fly-out: its Z typed; Scale\'s: 150 % typed; the Delete key takes it off the bed', async () => {
    await page.until(`!document.querySelector('#machine-bed .mm-path').hidden && +document.getElementById('machine-bed').dataset.layers>0`, 'the toolpaths on the sliced bed', 30000);
    const layers = +(await js(`document.getElementById('machine-bed').dataset.layers`));
    assert.ok(layers >= 2 && await js(`document.querySelector('#machine-bed .mm-path input[type=range]').max==='${layers}'`), 'its layers on the slider: ' + layers);
    await js(`(()=>{const b=[...document.querySelectorAll('#machine-bed .mm-path input[type=checkbox]')][0];b.click();})()`);          // (the parts hidden, then back)
    await js(`(()=>{const b=[...document.querySelectorAll('#machine-bed .mm-path input[type=checkbox]')][0];b.click();})()`);
    await page.shot('r9-toolpaths-1440-light');
    let s = await fetchJSON(api(TRAY) + 'state');
    const q = s.beds[0].placed[0], at = await js(`document.getElementById('machine-bed').__bed.screenOf(${q.x + q.w / 2},${q.y + q.d / 2},0)`);
    await click(at[0], at[1]);
    await page.until(`document.getElementById('machine-bed')?.dataset.picked===${JSON.stringify(q.id)}`, 'the part picked', 10000);
    assert.equal(await js(`document.querySelectorAll('#machine-panel').length + ':' + document.querySelectorAll('#machine-bed').length`), '1:1', 'one printer page open');
    assert.equal(await js(`document.querySelectorAll('#machine-panel .mm-edit, #machine-panel input:not([name]), #machine-panel select:not([name])').length`), 0, 'the left panel: the print settings only');
    const tool = async t => {
      await press(`#machine-bed .vt [data-tool=${t}]`, t);
      await page.until(`document.querySelector('#machine-bed .vt [data-tool=${t}]').getAttribute('aria-pressed')==='true' && !document.querySelector('#machine-bed .fly').hidden`, t + ': its fly-out beside it', 5000);
    };
    const type = (sel, v) => js(`(()=>{const i=document.querySelector('#machine-bed .fly ${sel}');i.focus();i.value='${v}';i.dispatchEvent(new Event('change',{bubbles:true}));i.blur();})()`);
    // (as an earlier run may have left it; as it lies, with a quarter the packer gave it while the owner had not set it)
    const r0 = s.rows.find(r => r.id === q.id), turn0 = ((r0.turn || 0) + (q.rotate ? 90 : 0)) % 360, scale0 = r0.scale || 1;
    await tool('rotate');
    assert.equal(await js(`document.querySelector('#machine-bed .fly #bed-f2').value`), String(turn0), 'Rotate\'s fly-out: its Z as it lies');
    const z = (turn0 + 90) % 360;
    await type('#bed-f2', z);
    // (as it lies: its part's turn and that copy's own quarter, kept as it lay: workshop.py quarters)
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>{const r=s.rows.find(r=>r.id===${JSON.stringify(q.id)}),c=s.beds.flatMap(b=>b.placed).find(p=>p.id===${JSON.stringify(q.id)}&&p.copy===${q.copy});return !!c && ((r.turn||0)+(c.rotate?90:0))%360===${z};})`, 'turned to ' + z + '° as it lies, typed', 20000);
    const target = scale0 === 1.5 ? 1 : 1.5;
    await tool('scale');
    await type('#bed-fs', target * 100);
    // (the bed itself at the new scale: its row and its bed read in one answer)
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.rows.find(r=>r.id===${JSON.stringify(q.id)}).scale===${target} && s.beds.some(b=>b.placed.some(p=>p.id===${JSON.stringify(q.id)} && p.scale===${target})))`, 'scaled ' + target * 100 + ' %, typed, on its bed', 20000);
    s = await fetchJSON(api(TRAY) + 'state');
    const p2 = s.beds.flatMap(b => b.placed).find(p => p.id === q.id), ratio = target / scale0;
    assert.ok(p2 && Math.abs(p2.h - ratio * q.h) < 0.5, 'its height follows its scale (' + ratio.toFixed(3) + ' times): ' + JSON.stringify({ q, p2 }).slice(0, 400));
    await js(`document.activeElement?.blur?.()`);
    await key('Delete');
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>!s.beds.some(b=>b.placed.some(p=>p.id===${JSON.stringify(q.id)})))`, 'the Delete key: off the bed', 20000);
    await press('#machine-bed .vt [data-tool=select]', 'select');
  }],
  // ---- R10 ---- (14 Dec) Design's own icons on the bed: grab a part and move it around the build plate. (15 Dec) the move, rotate and scale
  // buttons the same as Design's
  ['R10 Design\'s own tools on the bed (ui-kit.js): its buttons are Design\'s; the Z ring turns the part; the X arrow moves it along X; the part itself dragged into free room, every other part where it was and never over another; Scale by 5 % steps; Arrange gives the bed back to code', async () => {
    const drag = async (from, to, steps = [to]) => {
      await page.mouse('mouseMoved', from[0], from[1]); await page.mouse('mousePressed', from[0], from[1], { button: 'left', buttons: 1, clickCount: 1 });
      const way = steps.length > 1 ? steps : Array.from({ length: 6 }, (_, i) => [from[0] + (to[0] - from[0]) * (i + 1) / 6, from[1] + (to[1] - from[1]) * (i + 1) / 6]);
      for (const p of way) await page.mouse('mouseMoved', p[0], p[1], { buttons: 1 });
      await page.mouse('mouseReleased', to[0], to[1], { button: 'left', buttons: 0, clickCount: 1 });
    };
    // (15 Dec: the gate's run pressed where the server's new plan has the part while the page still drew the one before, and dragged the view)
    // a part's centre on screen once the page shows the plan the server has (the bed's data-version)
    const centre = async id => {
      const s = await fetchJSON(api(TRAY) + 'state'), q = s.beds.flatMap(b => b.placed).find(p => p.id === id);
      await page.until(`document.getElementById('machine-bed')?.dataset.version===${JSON.stringify(String(s.partVersion))}`, 'the page shows the server\'s plan (' + s.partVersion + ')', 20000);
      return { q, s, at: await js(`document.getElementById('machine-bed').__bed.screenOf(${q.x + q.w / 2},${q.y + q.d / 2},0)`) };
    };
    const row = (s, id) => s.rows.find(r => r.id === id), toScreen = (x, y, z = 0) => js(`document.getElementById('machine-bed').__bed.screenOf(${x},${y},${z})`);
    const card = '#machine-panel .mm-beds .mm-bedcard';
    if (await js(`document.querySelector('${card}')?.getAttribute('aria-pressed')!=='true'`)) await press(card, 'the first bed');
    let { q, s, at } = await centre((await fetchJSON(api(TRAY) + 'state')).beds[0].placed[0].id);
    await click(at[0], at[1]);
    await page.until(`document.getElementById('machine-bed')?.dataset.picked===${JSON.stringify(q.id)}`, 'the part picked', 10000);
    // the bed's tool buttons ARE Design's (one source, ui-kit.js): the same title (and key), name and icon
    const pairs = await js(`(()=>{const n=b=>b?[b.title,b.getAttribute('aria-label'),b.querySelector('svg')?.outerHTML]:null;return ['select','move','rotate'].map(t=>[n(document.querySelector('#vt [data-tool='+t+']')),n(document.querySelector('#machine-bed .vt [data-tool='+t+']'))]);})()`);
    for (const [d, b] of pairs) assert.ok(d && b && JSON.stringify(d) === JSON.stringify(b), 'the bed\'s tool is Design\'s: ' + JSON.stringify([d, b]));
    assert.deepEqual(await js(`[...document.querySelectorAll('#machine-bed .vt [data-tool]')].map(b=>b.dataset.tool)`), ['select', 'move', 'rotate', 'scale'], 'the bed\'s tools');
    // (14 Dec: the bed once carried the tool's name as data-tool=rotate, which the page's rule hiding Design's tools outside Design matched: the
    // bed vanished as Rotate was pressed) each tool pressed, the bed is still on screen
    const use = async t => {
      await press(`#machine-bed .vt [data-tool=${t}]`, t);
      assert.ok(await js(`document.querySelector('#machine-bed canvas').getBoundingClientRect().width>0 && document.querySelector('#machine-bed .vt [data-tool=${t}]').getAttribute('aria-pressed')==='true'`), t + ': on, the bed still on screen');
    };
    // Rotate: its Z ring (blue) dragged a quarter round, counter-clockwise on the screen as seen from above: a positive turn about Z (Design's rings)
    const turn0 = ((row(s, q.id).turn || 0) + (q.rotate ? 90 : 0)) % 360;          // (as it lies: its part's turn and that copy's own quarter)
    await use('rotate');
    const ring = await js(`(()=>{const h=document.querySelector('#machine-bed .gz [data-g=r][data-i="2"]'),r=document.querySelector('#machine-bed canvas').getBoundingClientRect();if(!h)return null;return h.getAttribute('points').trim().split(/\\s+/).map(p=>p.split(',').map(Number)).map(p=>[p[0]+r.left,p[1]+r.top]);})()`);
    assert.ok(ring && ring.length === 73 && await js(`document.querySelectorAll('#machine-bed .gz [data-g=r]').length`) === 3, 'Rotate: its X, Y and Z rings on the part');
    await page.shot('r10-rotate-rings-1440-light');
    // (Design's rings turn by the angle the pointer sweeps round the gizmo's middle on the screen; a ring facing you the other way: seen from above,
    // counter-clockwise on the screen is a positive turn about Z) the turn expected from the very points dragged through
    const via = [0, 3, 6, 9, 12, 15, 18].map(k => ring[k]);
    const mid = await js(`(()=>{const d=document.querySelector('#machine-bed .gz .dot'),r=document.querySelector('#machine-bed canvas').getBoundingClientRect();return [+d.getAttribute('cx')+r.left,+d.getAttribute('cy')+r.top];})()`);
    let swept = 0;
    for (let k = 1; k < via.length; k++) { const a = Math.atan2(via[k][1] - mid[1], via[k][0] - mid[0]) - Math.atan2(via[k - 1][1] - mid[1], via[k - 1][0] - mid[0]); swept += Math.atan2(Math.sin(a), Math.cos(a)); }
    const expect = ((turn0 + Math.round(-swept * 180 / Math.PI)) % 360 + 360) % 360, v1 = s.partVersion;
    assert.ok(Math.abs(swept) > .3, 'the drag sweeps round the ring: ' + swept);
    await drag(via[0], via.at(-1), via.slice(1));
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.partVersion>${v1})`, 'the Z ring dragged: a change', 20000);
    const s3 = await fetchJSON(api(TRAY) + 'state'), c3 = s3.beds.flatMap(b => b.placed).find(p => p.id === q.id && p.copy === q.copy);
    const turned = ((row(s3, q.id).turn || 0) + (c3?.rotate ? 90 : 0)) % 360;          // (as it lies)
    assert.ok(Math.abs(((turned - expect) % 360 + 540) % 360 - 180) <= 1, 'turned round Z as far as the pointer swept, counter-clockwise positive: ' + JSON.stringify({ turn0, swept, expect, turned }));
    ({ q, s, at } = await centre(q.id));
    await use('move');
    const rest = s.beds.find(b => b.placed.some(x => x.id === q.id && x.copy === q.copy)).placed.filter(x => !(x.id === q.id && x.copy === q.copy));
    const pr = s.printers.find(x => x.id === s.printer), [W, D] = pr.volume, cl = (pr.clearance ?? 5) + 1;
    const fits = (cx, cy) => { const x = cx - q.w / 2, y = cy - q.d / 2; return x >= cl && y >= cl && x + q.w + cl <= W && y + q.d + cl <= D &&
      rest.every(o => x + q.w + cl <= o.x || o.x + o.w + cl <= x || y + q.d + cl <= o.y || o.y + o.d + cl <= y); };
    // Move: its X arrow (red) dragged along itself: its middle along X only, every other part where it was
    const c0 = [q.x + q.w / 2, q.y + q.d / 2], dx = fits(c0[0] + 15, c0[1]) ? 15 : fits(c0[0] - 15, c0[1]) ? -15 : 0;
    if (dx) {
      // (the arrow from the gizmo's dot to its tip is GIZMO_PX / pxPerMm millimetres of X on the screen: a drag of dx times its pixels per mm)
      const arrow = await js(`(()=>{const h=document.querySelector('#machine-bed .gz [data-g=m][data-i="0"]'),d=document.querySelector('#machine-bed .gz .dot'),r=document.querySelector('#machine-bed canvas').getBoundingClientRect();return h&&d?[+d.getAttribute('cx')+r.left,+d.getAttribute('cy')+r.top,+h.getAttribute('x2')+r.left,+h.getAttribute('y2')+r.top]:null;})()`);
      assert.ok(arrow && await js(`document.querySelectorAll('#machine-bed .gz [data-g=m]').length`) === 2, 'Move: its X and Y arrows on the part (a part lies on the plate: no Z)');
      await page.shot('r10-move-arrows-1440-light');
      const k = await js(`document.getElementById('machine-bed').__bed.pxPerMm([${c0[0]},${c0[1]},${q.h / 2}])`), u = [arrow[2] - arrow[0], arrow[3] - arrow[1]], ul = Math.hypot(u[0], u[1]), kx = ul * k / 84;
      const from = [arrow[2] - u[0] / ul * 4, arrow[3] - u[1] / ul * 4], to = [from[0] + u[0] / ul * dx * kx, from[1] + u[1] / ul * dx * kx];
      const v = s.partVersion;
      await drag(from, to);
      await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.partVersion>${v})`, 'moved along X by its arrow', 20000);
      s = await fetchJSON(api(TRAY) + 'state');
      const p = s.beds.flatMap(b => b.placed).find(x => x.id === q.id && x.copy === q.copy);
      assert.ok(p && Math.abs(p.x + p.w / 2 - (c0[0] + dx)) < 1 && Math.abs(p.y + p.d / 2 - c0[1]) < .2, 'along X only, ' + dx + ' mm: ' + JSON.stringify({ c0, p }));
      for (const o of rest) {
        const n = s.beds.flatMap(b => b.placed).find(z => z.id === o.id && z.copy === o.copy);
        assert.ok(n && Math.abs(n.x - o.x) < .2 && Math.abs(n.y - o.y) < .2, 'nothing else moved: ' + JSON.stringify({ o, n }));
      }
      ({ q, s, at } = await centre(q.id));
    }
    if (rest.length) {          // (15 Dec) the part dropped over another part: refused and said, nothing moves
      const o = rest[0], v = s.partVersion, to = await toScreen(o.x + o.w / 2, o.y + o.d / 2);
      // (15 Dec, the gate timed out here once, never on its own) where the press lands, and the page's state if the refusal is not said
      const under = p => js(`(()=>{const b=document.getElementById('machine-bed').__bed,c=b.bedPoint(${p[0]},${p[1]}),q=c&&b.partAt(c[0],c[1]);return q?q.id+'#'+q.copy:null})()`);
      assert.equal(await under(at), q.id + '#' + q.copy, 'the press lands on the part to move');
      // (what the bed's canvas hears and what the page sends during the drop, for the report below)
      await js(`(()=>{const c=document.querySelector('#machine-bed canvas'),log=window.__drop=[];for(const t of ['pointerdown','pointerup','pointercancel','lostpointercapture','gotpointercapture'])c.addEventListener(t,e=>log.push(t+':'+e.button+':'+e.buttons),{capture:true});
        if(!window.__fetch0){window.__fetch0=window.fetch;window.fetch=(...a)=>{(window.__drop||[]).push('fetch '+String(a[0]).replace(/^.*\\/(?=[^/]+$)/,''));return window.__fetch0(...a)};}})()`);
      await drag(at, to);
      try { await page.until(`/^Not moved/.test(document.querySelector('#mfg-dock .mm-msg')?.textContent||'')`, 'a drop over another part: refused, said', 20000); }
      catch (e) {
        const seen = await js(`(()=>{const m=document.getElementById('machine-bed');return {msg:document.querySelector('#mfg-dock .mm-msg')?.textContent,picked:m?.dataset.picked,version:m?.dataset.version,
          tool:document.querySelector('#machine-bed .vt [aria-pressed=true]')?.dataset.tool,hint:document.querySelector('#machine-bed .mm-hint')?.textContent,heard:window.__drop}})()`);
        throw Error(e.message + ' ' + JSON.stringify({ seen, server: (await fetchJSON(api(TRAY) + 'state')).partVersion, before: v, from: at, to, onto: await under(to), o: o.id + '#' + o.copy }));
      }
      assert.equal((await fetchJSON(api(TRAY) + 'state')).partVersion, v, 'nothing changed');
    }
    // (15 Dec, the review: a click with Move pinned the part where it lay) a click on it changes nothing; then the part itself dragged into free
    // room on the plate: its middle kept where it prints, lying as it did, and every other part on its bed exactly where it was
    const v0 = s.partVersion, pin0 = JSON.stringify(row(s, q.id).at ?? null), look = { turn: row(s, q.id).turn, w: q.w, d: q.d };          // (an earlier run may have pinned it: the new pin is another)
    const others = rest.map(x => [x.id, x.copy, x.x + x.w / 2, x.y + x.d / 2]), c1 = [q.x + q.w / 2, q.y + q.d / 2];
    await click(at[0], at[1]);
    let free = null;
    for (let cx = cl + q.w / 2; cx <= W - cl - q.w / 2; cx += 5) for (let cy = cl + q.d / 2; cy <= D - cl - q.d / 2; cy += 5) {
      const dd = Math.hypot(cx - c1[0], cy - c1[1]);
      if (dd >= 15 && fits(cx, cy) && (!free || dd < free.dd)) free = { cx, cy, dd };
    }
    assert.ok(free, 'free room on the bed for the move');
    await drag(at, await toScreen(free.cx, free.cy));
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>{const a=s.rows.find(r=>r.id===${JSON.stringify(q.id)}).at;return Array.isArray(a) && JSON.stringify(a)!==${JSON.stringify(pin0)};})`, 'its place kept (a pin)', 20000);
    s = await fetchJSON(api(TRAY) + 'state');
    assert.equal(s.partVersion, v0 + 1, 'one change: the click before the drag changed nothing');
    const pin = row(s, q.id).at[q.copy - 1], p = s.beds.flatMap(b => b.placed).find(x => x.id === q.id && x.copy === q.copy);
    assert.ok(p.pinned && Math.abs(p.x + p.w / 2 - pin[0]) < .2 && Math.abs(p.y + p.d / 2 - pin[1]) < .2, 'at its place, where it prints: ' + JSON.stringify({ pin, p }));
    for (const [id, copy, x, y] of others) {
      const o = s.beds.flatMap(b => b.placed).find(z => z.id === id && z.copy === copy);
      assert.ok(o && Math.abs(o.x + o.w / 2 - x) < .2 && Math.abs(o.y + o.d / 2 - y) < .2, 'nothing else moved: ' + JSON.stringify({ id, copy, x, y, o }));
    }
    assert.ok(row(s, q.id).turn === look.turn && Math.abs(p.w - look.w) < .5 && Math.abs(p.d - look.d) < .5,
      'it lies as it did: ' + JSON.stringify({ look, turn: row(s, q.id).turn, w: p.w, d: p.d }));
    ({ q, s, at } = await centre(q.id));
    const scale0 = row(s, q.id).scale || 1;
    await use('scale');
    await drag(at, [at[0], at[1] - 60]);
    const want = Math.round(Math.max(.1, Math.min(10, scale0 * Math.exp(60 * .006))) * 20) / 20;
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.rows.find(r=>r.id===${JSON.stringify(q.id)}).scale===${want})`, 'scaled to ' + want * 100 + ' % by a drag', 20000);
    await page.shot('r10-tools-1440-light');
    // Scale's reset, Rotate's reset, then Move's Arrange: every part on its bed back to code
    await press('#machine-bed .fly [data-a=reset]', 'Scale: its size back to 100 %');
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.rows.find(r=>r.id===${JSON.stringify(q.id)}).scale===1)`, 'its size back to 100 %', 20000);
    await use('rotate');
    await press('#machine-bed .fly [data-a=reset]', 'Rotate: its angles back to code');
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>{const r=s.rows.find(r=>r.id===${JSON.stringify(q.id)});return r.turn===0 && !r.tilt;})`, 'its angles back to code', 20000);
    await use('move');
    const onBed = (await fetchJSON(api(TRAY) + 'state')).beds.find(b => b.placed.some(x => x.id === q.id)).placed.map(x => x.id);
    await press('#machine-bed .fly [data-a=all]', 'Move: Arrange this bed');
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>${JSON.stringify(onBed)}.every(id=>!s.rows.find(r=>r.id===id).at))`, 'the bed arranged by code again', 20000);
    await use('select');
  }],
  // ---- R11 ---- (15 Dec: a two-finger drag moved the bed the opposite way) the bed moves as the main 3D view (ui-kit.js UIKit.nav, Design's own code)
  ['R11 the bed moves as the main 3D view: a right-button drag (a two-finger click on a trackpad) moves the plate with the pointer; the wheel zooms in and out', async () => {
    // (the point the view turns round, at the middle of the screen, ends where the pointer took it: as the main view, the model follows the pointer)
    const c = await js(`(()=>{const r=document.querySelector('#machine-bed canvas').getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2];})()`);
    const w = await js(`document.getElementById('machine-bed').__bed.cam.target.slice()`), s0 = await js(`document.getElementById('machine-bed').__bed.screenOf(${w[0]},${w[1]},${w[2]})`);
    assert.ok(Math.abs(s0[0] - c[0]) < 2 && Math.abs(s0[1] - c[1]) < 2, 'the view turns round the middle of the screen: ' + JSON.stringify({ c, s0 }));
    await page.mouse('mouseMoved', c[0], c[1]); await page.mouse('mousePressed', c[0], c[1], { button: 'right', buttons: 2, clickCount: 1 });
    for (let i = 1; i <= 6; i++) await page.mouse('mouseMoved', c[0] + 10 * i, c[1] + 5 * i, { buttons: 2 });
    await page.mouse('mouseReleased', c[0] + 60, c[1] + 30, { button: 'right', buttons: 0, clickCount: 1 });
    const s2 = await js(`document.getElementById('machine-bed').__bed.screenOf(${w[0]},${w[1]},${w[2]})`);
    assert.ok(Math.abs(s2[0] - (c[0] + 60)) < 2 && Math.abs(s2[1] - (c[1] + 30)) < 2, 'the model followed the pointer: ' + JSON.stringify({ c, s2 }));
    const span = async () => { const a = await js(`document.getElementById('machine-bed').__bed.screenOf(0,0,0)`), b = await js(`document.getElementById('machine-bed').__bed.screenOf(100,0,0)`); return Math.hypot(b[0] - a[0], b[1] - a[1]); };
    const before = await span();
    await send('Input.dispatchMouseEvent', { type: 'mouseWheel', x: c[0], y: c[1], deltaX: 0, deltaY: -200 });
    const nearer = await span();
    assert.ok(nearer > before * 1.1, 'the wheel zooms in: ' + JSON.stringify({ before, nearer }));
    await js(`document.querySelector('#machine-bed canvas').dispatchEvent(new MouseEvent('dblclick',{bubbles:true,clientX:5,clientY:5}))`);          // (the whole bed again)
  }],
  // ---- R8 (the pictures, while the page is printing-ready) ----
  ['R8 pictures: 1440 and 1280 wide, light and dark, and a 390 px phone (the printer page)', async () => {
    for (const [w, h, theme] of [[1440, 900, 'dark'], [1280, 800, 'light'], [1280, 800, 'dark']]) {
      await desk(w, h); await open(TRAY, theme); await method('printing');
      await page.until(`document.querySelector('${ROW()}')?.dataset.state==='on'`, 'connected', 20000);
      await enter();
      await page.until(`+document.getElementById('machine-bed').dataset.triangles>0`, 'the bed drawn', 20000);
      const lay = await js(`(()=>{const p=document.querySelector('#mfg-dock .mm-parts').getBoundingClientRect(),c=document.querySelector('#mfg-dock .mm-control').getBoundingClientRect(),
        acts=[...document.querySelectorAll('#mfg-dock .mm-acts :is(.mm-step,.ib):not([hidden])')].map(b=>b.getBoundingClientRect());return {split:p.right<=c.left+1,shown:acts.every(r=>r.width>0&&r.bottom<=innerHeight+0.5),
        page:document.scrollingElement.scrollHeight-innerHeight,dark:document.documentElement.dataset.theme};})()`);
      assert.ok(lay.split && lay.shown && lay.page <= 0, w + ' ' + theme + ': two halves, the buttons on screen, no page scroll: ' + JSON.stringify(lay));
      if (theme === 'dark') {
        const lum = await js(`(()=>{const l=s=>{const m=s.match(/\\d+(\\.\\d+)?/g).map(Number);return (0.2126*m[0]+0.7152*m[1]+0.0722*m[2])/255;};const g=e=>getComputedStyle(document.querySelector(e));
          return {bg:l(g('#machine-bed').backgroundColor),panel:l(g('#machine-panel .sp-word').color),name:l(g('#machine-panel .mm-name').color),doing:l(g('#mfg-dock .mm-doing').color)};})()`);
        assert.ok(lum.bg < 0.1 && lum.panel > 0.5 && lum.name > 0.5 && lum.doing > 0.5, 'dark: ' + JSON.stringify(lum));
      }
      await page.shot('r8-printer-page-' + w + '-' + theme);
    }
    await desk(390, 844); await open(TRAY);
    if (await js(`document.body.dataset.pm!=='3d'`)) await press('#ptabs [data-pm="3d"]', 'the 3D tab');
    await method('printing');
    await page.until(`document.querySelector('${ROW()}')?.dataset.state==='on'`, 'connected', 20000);
    await enter();
    const ph = await js(`(()=>{const p=document.getElementById('tree');return {page:document.documentElement.scrollWidth-innerWidth,panel:p.scrollWidth-p.clientWidth,
      order:[document.getElementById('machine-panel'),document.getElementById('mfg-dock')].map(e=>Math.round(e.getBoundingClientRect().top))};})()`);
    assert.ok(ph.page <= 0 && ph.panel <= 1 && ph.order[0] < ph.order[1], 'the phone: its settings, then the components and the controller, no sideways scroll: ' + JSON.stringify(ph));
    await page.shot('r8-printer-page-390-panel');
    await js(`document.querySelector('#mfg-dock .mm-control').scrollIntoView({block:'start'})`); await W(400);
    await page.shot('r8-printer-page-390-controller');
    await desk();
    await js(`localStorage.setItem('folding-board-theme','light')`);
  }],
  // ---- R7 ----
  ['R7 the mock printer stops: the dot turns grey and says Offline, on the page and under the card (Connect replaces Check); Slice and Enter still work', async () => {
    await open(TRAY); await method('printing');
    await page.until(`document.querySelector('${ROW()}')?.dataset.state==='on'`, 'connected', 20000);
    await enter();
    MOCKS.printer.kill(); delete MOCKS.printer;
    await page.until(`document.querySelector('#mfg-dock .mm-conn')?.dataset.state==='off'`, 'the controller: Offline', 20000);
    const c = await control();
    assert.ok(c.conn === 'Offline' && c.dot !== await okColor() && (c.step.hidden || c.step.off || c.step.label === 'Slice'), 'grey, Offline, nothing to print (slicing is local): ' + JSON.stringify(c));
    // (15 Dec: Offline is the printer's state, not the slicer's) the slicer's row says nothing of it
    const sl = await js(`(()=>{const s=document.querySelector('#mfg-dock .mm-slicer');return {text:s.textContent,state:s.dataset.state,label:s.closest('.mm-row').querySelector('.mm-lab').textContent};})()`);
    assert.ok(sl.label === 'Slicer' && !/offline|unavailable/i.test(sl.text) && ['idle', 'done'].includes(sl.state), 'the slicer row: its own state: ' + JSON.stringify(sl));
    await page.shot('r7-printer-offline');
    // (20 Dec: slicing needs no printer) a bed not sliced yet (Strength changed): Slice, ready with the printer off, and no printer row
    await js(`(()=>{const i=document.querySelector('#machine-panel .sp-row[data-row=strength] input');i.value='4';i.dispatchEvent(new Event('change',{bubbles:true}));})()`);
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.settings.strength===4)`, 'Strength 4 saved', 15000);
    await page.until(`document.querySelector('#mfg-dock .mm-acts .mm-step')?.textContent==='Slice'`, 'Slice for the bed changed', 15000);
    const c2 = await control();
    assert.ok(!c2.step.off && !c2.printerShown && !c2.doingShown, 'Slice ready with the printer off, no printer row: ' + JSON.stringify(c2));
    await press('#machine-panel .mm-reset', 'the reset');
    await page.until(`fetch('${api(TRAY)}state',{cache:'no-store'}).then(r=>r.json()).then(s=>!Object.keys(s.settings).length)`, 'the design\'s settings again', 15000);
    await press('#machine-panel .mm-back', 'the back arrow');
    await page.until(`document.querySelector('${ROW()}')?.dataset.state==='off'`, 'its dot under the card: grey', 20000);
    const r = await js(`(()=>{const row=document.querySelector('${ROW()}');return {text:row.textContent,dot:getComputedStyle(row.querySelector('.mm-dot')).backgroundColor,check:row.querySelector('[data-check]').textContent,enter:row.querySelector('[data-enter]').hidden};})()`);
    // (20 Dec: slicing needs no printer) Enter stays: the page opens with the printer off, its Slicing there
    assert.ok(/Offline/.test(r.text) && r.dot !== await okColor() && r.check === 'Connect' && !r.enter, 'Offline, grey, Connect, Enter still there: ' + JSON.stringify(r));
    await press(`${ROW()} [data-enter]`, 'Enter, the printer off');
    await page.until(`document.querySelector('#machine-panel .sp .sp-row') && document.querySelector('#machine-bed') && document.querySelector('#mfg-dock .mm-conn')?.dataset.state==='off'`, 'its page, offline', 30000);
    await press('#machine-panel .mm-back', 'the back arrow');
  }],
  ['clean up: the tray\'s printing and selection put back, the test printer removed, the slicer put back, the mocks stopped', async () => {
    await open(TRAY);
    let s = await fetchJSON(api(TRAY) + 'state');
    for (const r of s.rows.filter(r => (r.additive || r.prototype) && P.selected && r.id in P.selected && r.selected !== P.selected[r.id])) {
      s = await fetchJSON(api(TRAY) + 'state');
      const res = await projectPost(TRAY, 'part', { version: s.partVersion, part: r.id, choice: { selected: P.selected[r.id], prototype: !!r.prototype, qty: r.qty, face: r.face, preset: r.preset, material: r.prototype ? r.material || '' : '' } });
      assert.equal(res.status, 200, 'put back: ' + r.id);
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
    const st = await fetchJSON('/workshop/state');
    for (const p of st.printers.filter(x => x.id === P.id || /^UX printer /.test(x.name))) {
      assert.equal((await workshopPost('remove', { id: p.id, version: p.version })).status, 200, 'removed ' + p.name);
    }
    if (P.engine) {          // (a local slicer that runs keeps its own setting: switching the engine off would stop it)
      const now = (await fetchJSON('/workshop/state')).engine, keepOn = !P.engine.enabled && ['on', 'starting'].includes(P.local);
      const res = await workshopPost('engine', { version: now.version, enabled: keepOn || P.engine.enabled, url: P.engine.url, key: null });
      assert.equal(res.status, 200, 'the slicer put back');
    }
    for (const m of Object.values(MOCKS)) m.kill();
  }],
];
const only = process.env.UX_ONLY ? new RegExp(process.env.UX_ONLY) : null;          // (UX_ONLY=<regex>: the tests whose name matches)
const failed = await runTests(page, only ? tests.filter(([name]) => only.test(name)) : tests);
await page.close();
process.exit(failed ? 1 : 0);
