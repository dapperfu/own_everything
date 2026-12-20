// (11 Dec) Manufacturing and the BOM: PCBs are one of the main methods, users add other methods through the chat, each component's progress in
// real life shows (ordered, printing, printed, when an order is expected, in stock), and the Manufacturing icon is a new one, above Assembly in the rail.
// (12 Dec) the BOM view merged into Manufacturing: the BOM is Manufacturing's All components: the rail has no BOM, and the BOM's Status column, counts
// and filter are that table's (check_ux_bom_table.mjs checks the rest).
// Real pointer input (CDP mouse events at the element boxes, typed keys); every test also asserts zero page exceptions.
//   node v10/study/check_ux_bom_status.mjs <scratch-dashboard-url>
// B1 (A4, A5) The rail reads Design, Analysis, Manufacturing, Assembly (12 Dec: no BOM) and the phone's workspace select the same; ONE Manufacturing
//    icon (a factory with a sawtooth roof, no other workspace's) in the rail, the phone's select (it shows the workspace's rail icon) and the Projects page.
// B2 (A1) PCB is a main method with the same two panels: no component of the tray (the whole unit in X-ray, like CNC milling), its suppliers (pick
//    one, add one, ask the chat), the delivery line, the PCB rules and what an order needs, each from the supplier's own page with the date read.
// B3 (A2) The methods are data: the tabs are the server's list; Add a method (a dialog: name, what it makes, machines or suppliers) makes a tab with the
//    same two panels; a machine added and picked; the agents' endpoint adds one too; both removed. (14 Dec) Each method's switch beside its card, all on;
//    a click turns one off and on again; the agent's off shows on the open page within seconds, without a reload, and after one; the board's CNC
//    milling switch is off (its V9 rule: no milling) and a click says so and leaves it off.
// B4 (A3) Each component's progress: a Status cell on every BOM row (the board's list and a project's tables), the counts per status at the top and a
//    filter; a chip's menu sets a status in place; Ordered… asks the supplier and the dates and shows when it is due; Received in one click;
//    Manufacturing's rows show the same chip and change it; an order recorded in a supplier's dialog sets ordered with its expected date; the
//    agents' endpoint moves one; light and dark, 1440 x 900 and 390 x 844.
// B5 (A6) The focus comes back to the control that opened the workshop settings; the divider's aria-valuenow is right from the start; the Projects
//    page's Workshop settings opens Settings at its Workshop tab over that page (11 Dec evening: the workshop settings are Settings > Workshop).
// B6 (A7) Every new pop-up (Add a method, Ordered…, the PCB rules, Add a machine) is modal over a dimmed page, closes by its X, Esc and a click outside,
//    and gives the focus back to what opened it; the status menu closes by Esc and a click outside too.
// (13 Dec) the group-by and the status under a sliders icon (not a gear); the left side split: the manufacturing methods on top, an overview below.
// The counts per status are gone (the sliders' Status dropdown filters: B4); a method's printers or suppliers are in the pop-up its
// overview line opens (B2, B3, B5, B6, B9: 'the two panels' and the line between them are gone; B5's divider is the COMPONENTS dock's edge).
// (13 Dec, later) the overview's line moved under the chosen method's card (top left): its suppliers or machines, each with its settings, which open
// that pop-up (B2, B3, B6, B9; the overview keeps cost, delivery and needed).
// The check WRITES to the scratch copy (statuses set and put back, a PCB supplier picked and put back, one added and removed, two methods added and
// removed, methods turned off and on again, the board's PCB too): run it against a scratch dashboard (ui_serve.sh), never :8765.
import assert from 'node:assert/strict';
import { execFileSync, spawn } from 'node:child_process';
import { createServer } from 'node:net';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { FIXTURES, args, launch, runTests, sleep } from './ux_cdp.mjs';
const MOCK = join(dirname(fileURLToPath(import.meta.url)), 'mock_moonraker.py'), PRINTER = {};          // (B9: a mock Moonraker printer on 127.0.0.1)
// (13 Dec, NEXT 5.10) where a K2 is looked for: BOARD_MOCK_PRINTER_PORT, else 4408 (the gate's); the scratch dashboard must be started with the same
// variable (print_devices.look_ports), so two runs at once each find their own mock K2, never the other's
const K2_PORT = +(process.env.BOARD_MOCK_PRINTER_PORT || 4408);
const freePort = () => new Promise(ok => { const s = createServer(); s.listen(0, '127.0.0.1', () => { const p = s.address().port; s.close(() => ok(p)); }); });
process.once('exit', () => { try { PRINTER.mock?.kill(); } catch {} });

const { base } = args('check_ux_bom_status.mjs');
const BOARD = 'folding-board', TRAY = FIXTURES.tray;
const page = await launch();
const { js, click, key, type, send } = page;
const W = ms => sleep(ms);
const ORDER = ['design', 'analysis', 'manufacturing', 'assembly'];          // (12 Dec: the BOM is in Manufacturing)
const pagePath = id => '/p/' + id + '/';          // (13 Dec: the board too, at its project path; '/' opens the Projects page)
const api = id => '/p/' + id + '/manufacturing/';
const fetchJSON = p => js(`fetch(${JSON.stringify(p)},{cache:'no-store'}).then(r=>r.json())`);
const post = (id, sub, body) => js(`(async()=>{const m=document.querySelector('meta[name=project-token]');
  const t=m && location.pathname==='/p/${id}/' ? m.content : (await (await fetch('/p/${id}/questions')).json()).token;
  const r=await fetch('${api(id)}${sub}',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':t},body:JSON.stringify(${JSON.stringify(body)})});return {status:r.status,body:await r.json()};})()`);
const desk = (w = 1440, h = 900) => send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: w < 700 }).then(() => W(900));
async function open(id, ws = 'manufacturing', theme = 'light') {    // a fresh load of the project page in a workspace; 'bom': Manufacturing's All components
  await send('Page.navigate', { url: 'about:blank' }); await W(200);
  await page.goto(base + pagePath(id) + '#ws=' + (ws === 'bom' ? 'manufacturing' : ws) + '&theme=' + theme);
  const css = `document.querySelector('link[href$="workshop.css"]')?.sheet`;
  if (ws === 'manufacturing' || ws === 'bom') await page.until(`document.querySelector('#method-tab-all') && ${css}`, 'the methods and the workspace styles', 60000);
  if (ws === 'bom') {          // (12 Dec: the BOM is merged into Manufacturing: All components is the bill of materials)
    if (!(await js(`document.getElementById('manufacturing-panel').dataset.method==='all'`))) await press('#method-tab-all', 'All components');
    await page.until(`document.getElementById('manufacturing-panel').dataset.method==='all' && document.querySelectorAll('#print-parts .pg-chip').length && ${css}`, 'the BOM\'s Status column', 90000);
  }
}
// (13 Dec) a method's printers or suppliers: in the pop-up its overview line's pencil opens (real click), drawn. (13 Dec, later) the pop-up opens
// from the method's one settings icon, at the right of the chosen method's card (workshop.js makers)
const MAKER_TOOL = '#ws-manufacturing .mfg-makers h4 .mfg-tool';
async function sheet() {
  if (!(await js(`!!document.querySelector('dialog[open] .mfg-sheet')`))) {
    await page.until(`document.querySelector(${JSON.stringify(MAKER_TOOL)})`, 'the method\'s settings icon', 30000);
    await press(MAKER_TOOL, 'the method\'s settings at the right of its card');
  }
  await page.until(`document.querySelector('dialog[open] .mfg-sheet [data-shop=made-head]') && !/Loading/.test(document.querySelector('dialog[open] .mfg-sheet .mfg-made').textContent)`, 'the printers or suppliers in their pop-up', 30000);
  await W(400);
}
async function closeSheet() { if (await js(`!!document.querySelector('dialog[open] .mfg-sheet')`)) { await key('Escape'); await page.until(`!document.querySelector('dialog[open] .mfg-sheet')`, 'the pop-up closed', 20000); } }
// (13 Dec) the sliders' Status dropdown: its menu opened with a real click, the dropdown set (as the checks set a select), the menu closed
async function statusSet(value) {
  if (await js(`document.getElementById('mfg-viewmenu').hidden`)) await press('#mfg-view', 'the sliders');
  await page.until(`!document.getElementById('mfg-viewmenu').hidden`, 'the sliders\' menu', 5000);
  await js(`(()=>{const s=document.getElementById('mfg-status');s.value=${JSON.stringify(value)};s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
  await W(400); await key('Escape');
}
// (12 Dec) a BOM row: the table row whose name button holds this component
const bomRow = id => `[...document.querySelectorAll('#print-parts tr.mfg-row')].find(r=>JSON.parse(r.querySelector('button[data-members]')?.dataset.members||'[]').includes(${JSON.stringify(id)}))`;
async function clickEl(expr, what) {                                  // a real click at the centre of the element an expression finds (scrolled into view)
  const p = await js(`(()=>{const e=${expr};if(!e)return null;e.scrollIntoView({block:'nearest',inline:'nearest'});const r=e.getBoundingClientRect();return r.width&&r.height?[r.x+r.width/2,r.y+r.height/2]:null;})()`);
  assert.ok(p, what + ': on screen');
  await click(p[0], p[1]);
}
const q = s => `document.querySelector(${JSON.stringify(s)})`;
const press = (s, what = s) => clickEl(q(s), what);
const byText = (s, text) => `[...document.querySelectorAll(${JSON.stringify(s)})].find(e=>e.textContent.trim()===${JSON.stringify(text)})`;
const ready = `(()=>{const r=document.querySelector('#ws-manufacturing [data-shop=workspace]');return r && !r.inert && r.getAttribute('aria-busy')!=='true' && !/^Loading/.test(r.textContent.trim());})()`;
async function method(k) {                                            // a method chosen with a real click, its panels drawn
  await press('#method-tab-' + k, k);
  // (13 Dec: who makes it, under the card, says Loading… until the method's suppliers and components came: then its list is drawn too)
  await page.until(`document.getElementById('manufacturing-panel').dataset.method===${JSON.stringify(k)} && ${ready} && !/Loading/.test(document.querySelector('#ws-manufacturing [data-shop=workspace]').textContent) && !/Loading/.test(document.querySelector('#ws-manufacturing .mfg-makers')?.textContent || '')`, 'the ' + k + ' panels', 60000);
  await W(600);
}
// (13 Dec) the topmost pop-up: a supplier's, the rules' or a machine's opens over its method's pop-up (dialogs.js: a pop-up over another dims less)
const TOP = `[...document.querySelectorAll('dialog:is(.mfg-dialog,.setp)[open]')].at(-1)`, OPEN = `document.querySelectorAll('dialog:is(.mfg-dialog,.setp)[open]').length`;          // (13 Dec: a method's suppliers are in Settings)
const dialogOpen = () => js(`(()=>{const d=${TOP};return d?{title:(d.querySelector('header h3,header h2')||{}).textContent,modal:d.matches(':modal'),nested:d.classList.contains('bd-nested'),dim:getComputedStyle(d,'::backdrop').backgroundColor,
  under:getComputedStyle(document.querySelector('dialog:is(.mfg-dialog,.setp)[open]'),'::backdrop').backgroundColor,text:d.textContent}:null;})()`);
const alpha = c => { const m = /rgba?\(([^)]+)\)/.exec(c || ''); if (!m) return 0; const v = m[1].split(/[ ,/]+/).filter(Boolean).map(Number); return v.length > 3 ? v[3] : 1; };
const lum = `s=>{const m=s.match(/\\d+(\\.\\d+)?/g).map(Number);return (0.2126*m[0]+0.7152*m[1]+0.0722*m[2])/255;}`;
async function closeDialog() { const n = await js(OPEN); await key('Escape'); await page.until(`${OPEN}<${n}`, 'the dialog closed', 20000); }
// (11 Dec evening: every setting in a tab of the Settings pop-up) the workshop settings: Settings at its Workshop tab
const settingsOpen = () => js(`(()=>{const d=document.querySelector('dialog.setp[open]');return d?{tab:d.querySelector('.set-tabs [aria-selected="true"]')?.dataset.tab,modal:d.matches(':modal'),dim:getComputedStyle(d,'::backdrop').backgroundColor,text:d.textContent}:null;})()`);
async function closeSettings() { await key('Escape'); await page.until(`!document.querySelector('dialog.setp')`, 'Settings closed', 20000); }
// (13 Dec) Settings > Workshop > 3D printing's Add a printer: its name typed, its .3mf chosen (PRINTER.file), Add printer pressed
async function addPrinter(name) {
  await js(`document.querySelector('dialog.setp[open] details[data-focus=add]').open=true`);
  await clickEl(`document.querySelector('dialog.setp[open] details[data-focus=add] input[type=text]')`, 'its name');
  await type(name);
  const { root } = await send('DOM.getDocument', { depth: -1, pierce: true });
  const { nodeId } = await send('DOM.querySelector', { nodeId: root.nodeId, selector: 'dialog.setp[open] details[data-focus=add] input[type=file]' });
  await send('DOM.setFileInputFiles', { nodeId, files: [PRINTER.file] });
  await clickEl(byText('dialog.setp[open] details[data-focus=add] button', 'Add printer'), 'Add printer');
}
async function standard(what, openIt, opener) {                       // B6: modal over a dimmed page; its X, Esc, a click outside; the focus back
  for (const how of ['its X', 'Esc', 'a click outside']) {
    const n = await js(OPEN);
    await openIt();
    await page.until(`${OPEN}>${n}`, what + ' opens', 20000);
    const d = await dialogOpen();
    assert.ok(d.modal, what + ': modal (showModal)');
    assert.ok(alpha(d.dim) > 0.2 || (d.nested && alpha(d.under) > 0.2), what + ': the page behind dimmed (' + d.dim + (d.nested ? ', under its method\'s pop-up ' + d.under : '') + ')');
    if (how === 'its X') await clickEl(`${TOP}.querySelector('header .ib')`, what + '\'s X');
    else if (how === 'Esc') await key('Escape');
    else await click(6, page.height - 6);
    await page.until(`${OPEN}===${n}`, what + ' closed by ' + how, 20000);
    await page.until(`document.activeElement && document.activeElement.matches(${JSON.stringify(opener)})`, what + ': the focus back on what opened it (' + how + ')', 20000);
  }
}
const records = id => fetchJSON(api(id) + 'progress').then(d => d.records);
const FACTORY = 'M1.5 13.5h13M2.5 13.5V7.5L6 4.5v3l3.5-3v3L13 4.5v9M7 13.5v-3h2v3';          // (11 Dec) the Manufacturing icon

const tests = [
  // ---- B1 ----
  ['B1 the rail reads Design, Analysis, Manufacturing, Assembly (top to bottom; 12 Dec: no BOM) and the phone\'s select the same (the board and a project)', async () => {
    await desk();
    for (const [id, extra] of [[BOARD, []], [TRAY, []]]) {          // (14 Dec: a project's rail is the board's: no Drawings)
      await open(id, 'design');
      const rail = await js(`[...document.querySelectorAll('#rail [data-ws]')].filter(b=>b.getClientRects().length).sort((a,b)=>a.getBoundingClientRect().top-b.getBoundingClientRect().top).map(b=>b.dataset.ws)`);
      assert.deepEqual(rail, id === BOARD ? ORDER : ['design', ...extra, ...ORDER.slice(1)], id + ': the rail, top to bottom');
      const pick = await js(`[...document.querySelectorAll('#as-mobile option')].map(o=>o.value)`);
      assert.deepEqual(pick, id === BOARD ? ORDER : ['design', ...extra, ...ORDER.slice(1)], id + ': the phone\'s workspace select');
      console.log('  ' + id + ': ' + rail.join(', '));
    }
  }],
  ['B1 one Manufacturing icon, a factory with a sawtooth roof: the rail (no other workspace\'s), the phone\'s select at 390 px, the Projects page', async () => {
    await desk(); await open(BOARD, 'manufacturing');
    const icons = await js(`Object.fromEntries([...document.querySelectorAll('#rail [data-ws]')].map(b=>[b.dataset.ws,b.querySelector('svg path').getAttribute('d')]))`);
    const d = icons.manufacturing;
    assert.notEqual(d, 'M3 13.5h10M4 13V3h8v10M3 3h10M6 6h4l-2 2.5zM6 11l2-1 2 1z', 'a new icon');
    assert.equal(d, FACTORY, 'a factory: its ground line, walls, a door and a three-tooth sawtooth roof');
    assert.equal(Object.values(icons).filter(x => x === d).length, 1, 'no other workspace has it');
    // (15 Dec) the Projects page draws it from the same kit (ui-kit.js): its Manufacturing link asks for the kit's 'manufacturing', the rail's drawing
    const projects = await js(`fetch('/projects').then(r=>r.text()).then(t=>/id="manufacturing-link"[^>]*>\\s*<svg[^>]*data-icon="manufacturing"/.test(t)?UIKit.d('manufacturing'):null)`);
    assert.equal(projects, d, 'the Projects page\'s Manufacturing icon is the same');
    await desk(390, 844);
    for (const ws of ['manufacturing']) {          // (12 Dec: the BOM is in Manufacturing)
      await open(BOARD, ws);
      const s = await js(`(()=>{const e=document.getElementById('as-mobile'),m=decodeURIComponent((e.style.backgroundImage.match(/data:image\\/svg\\+xml,([^"]+)"/)||[])[1]||'');
        const r=e.getBoundingClientRect();return {path:(m.match(/ d="([^"]+)"/)||[])[1],value:e.value,shown:!!r.width,pad:parseFloat(getComputedStyle(e).paddingLeft)};})()`);
      assert.equal(s.value, ws); assert.ok(s.shown && s.pad >= 24, 'the select on screen with room for its icon');
      assert.equal(s.path, (await js(`Object.fromEntries([...document.querySelectorAll('#rail [data-ws]')].map(b=>[b.dataset.ws,b.querySelector('svg path').getAttribute('d')]))`))[ws], ws + ': the select shows that workspace\'s rail icon');
    }
    await page.shot('b1-phone-select');
    await desk();
  }],
  // ---- B2 ----
  ['B2 PCB is a main method: no component of the tray (X-ray), its suppliers under its card, its pop-up: Suppliers with the delivery line, the PCB rules and what an order needs', async () => {
    await desk(); await open(TRAY); await method('pcb');
    await page.until(`document.querySelector('#ws-manufacturing .mfg-makers .mfg-maker[data-maker]')`, 'its suppliers under its card', 30000);
    const o = await js(`({count:document.getElementById('method-tab-pcb').dataset.count,empty:document.getElementById('print-parts').dataset.empty,xray:getComputedStyle(document.getElementById('print-parts'),'::before').content,
      head:document.querySelector('#ws-manufacturing .mfg-makers h4')?.textContent,tabs:[...document.querySelectorAll('[data-shop=methods] [role=tab]')].map(b=>b.textContent)})`);
    assert.ok(o.tabs.includes('PCB') && o.tabs.indexOf('PCB') <= 5, 'PCB is one of the main methods: ' + o.tabs.join(', '));
    assert.equal(o.count, '0'); assert.equal(o.empty, 'true'); assert.ok(o.xray.includes('X-ray'), 'the whole unit in X-ray, like CNC milling');
    assert.equal(o.head, 'Suppliers', 'its suppliers under its card (13 Dec: the list of its manufacturers or machines)');
    await sheet();          // (13 Dec: its one chosen printer or supplier in one line, its change action the existing pop-up)
    const l = await js(`(()=>{const d=document.querySelector('dialog[open] .mfg-sheet');return {title:d.querySelector('[data-shop=made-head] h3')?.textContent,n:d.querySelector('[data-shop=made-head] .mfg-count')?.textContent,
      tools:[...d.querySelectorAll('[data-shop=made-head] .mfg-act')].map(b=>b.getAttribute('aria-label')),dest:!!d.querySelector('.shop-destination'),
      lines:[...d.querySelectorAll('.mfg-pcb')].map(e=>e.textContent),shops:[...d.querySelectorAll('.sourcing-list .mfg-choice')].map(r=>r.dataset.provider)};})()`);
    assert.equal(l.title, 'Suppliers');
    assert.deepEqual(l.tools, ['Add a supplier'], 'pick, and one Add (the chat request; 11 Dec: no separate Ask the chat)');
    assert.ok(l.dest, 'the delivery line');
    assert.ok(/PCB rules/.test(l.lines[0]) && /layers/.test(l.lines[0]) && /trace/.test(l.lines[0]) && /drills/.test(l.lines[0]) && /finishes/.test(l.lines[0]), 'the PCB rules: ' + l.lines[0]);
    assert.ok(/order needs/i.test(l.lines[1]) && /Gerber/.test(l.lines[1]) && /[Dd]rill/.test(l.lines[1]) && /BOM/.test(l.lines[1]) && /(CPL|pick-and-place)/i.test(l.lines[1]), 'what an order needs: ' + l.lines[1]);
    assert.deepEqual([...l.shops].sort(), ['jlcpcb', 'pcbway'], 'JLCPCB and PCBWay deliver to the tray\'s delivery city');
    assert.equal(l.n, '2');
    await page.shot('b2-pcb-panel');
    // the rules side by side, each from the supplier's own page with the date read
    await press('dialog[open] .mfg-sheet .mfg-pcb .mfg-tool', 'the PCB rules');
    await page.until(`document.querySelector('dialog.mfg-dialog[open]:not(.mfg-sheet) .pcb-rules')`, 'the PCB rules dialog', 20000);
    const t = await js(`(()=>{const d=document.querySelector('dialog.mfg-dialog[open]:not(.mfg-sheet)');return {heads:[...d.querySelectorAll('.pcb-rules thead th')].map(t=>t.textContent).filter(Boolean),
      rows:[...d.querySelectorAll('.pcb-rules tbody th')].map(t=>t.textContent),links:[...d.querySelectorAll('a[href^="https://"]')].map(a=>({h:new URL(a.href).hostname,t:a.textContent,b:a.target})),
      files:[...d.querySelectorAll('.pcb-files li')].map(l=>l.textContent)};})()`);
    assert.deepEqual(t.heads, ['JLCPCB', 'PCBWay']);
    for (const r of ['Layers', 'Minimum trace', 'Minimum space', 'Drill sizes', 'Finishes']) assert.ok(t.rows.includes(r), 'the rules list ' + r);
    assert.ok(t.links.some(a => a.h === 'jlcpcb.com') && t.links.some(a => a.h === 'www.pcbway.com'), 'each fact links the supplier\'s own page');
    assert.ok(t.links.every(a => a.b === '_blank') && t.links.every(a => /read 20\d\d-\d\d-\d\d/.test(a.t)), 'with the date it was read, in another tab');
    for (const f of ['Gerber', 'rill', 'BOM']) assert.ok(t.files.filter(x => x.includes(f)).length >= 2, 'both list ' + f);
    assert.ok(t.files.some(x => /CPL|pick-and-place/i.test(x)) && t.files.some(x => /centroid/i.test(x)), 'pick-and-place at both');
    await page.shot('b2-pcb-rules');
    await key('Escape'); await page.until(`!document.querySelector('dialog.mfg-dialog[open]:not(.mfg-sheet)') && document.querySelector('dialog[open] .mfg-sheet')`, 'the rules closed, the pop-up still open', 20000);
    await closeSheet();
  }],
  // (11 Dec 22:10) Add supplier goes into the message to the agent as a chip, the text starting 'I would like to add a supplier'
  ['B2 PCB suppliers: pick one (kept with the project), Add supplier is a chat chip (PCB), an added supplier is removed; no separate Ask the chat', async () => {
    await open(TRAY); await method('pcb'); await sheet();
    const qs = '?kit=mine&rear=frame&process=pcb&currency=EUR&qty=1';
    await press('dialog[open] .mfg-sheet .sourcing-list [data-provider="jlcpcb"] input[type=radio]', 'JLCPCB\'s radio');
    await page.until(`fetch('${api(TRAY)}suppliers${qs}').then(r=>r.json()).then(d=>d.choice.provider==='jlcpcb')`, 'the pick saved', 40000);
    await open(TRAY); await method('pcb');
    await page.until(`/JLCPCB/.test(document.querySelector('#ws-manufacturing .mfg-makers .is-chosen')?.textContent||'')`, 'the pick marked under its card', 20000);
    await sheet();
    assert.equal(await js(`document.querySelector('dialog[open] .mfg-sheet .sourcing-list input[type=radio]:checked')?.value`), 'jlcpcb', 'still picked after a reload');
    assert.ok(/^PCB rulesJLCPCB/.test(await js(`document.querySelector('dialog[open] .mfg-sheet .mfg-pcb').textContent`)), 'the rules line follows the pick');
    await press('dialog[open] .mfg-sheet .sourcing-list [data-provider="pcbway"] .mfg-tool', 'PCBWay\'s arrow');
    await page.until(`document.querySelector('dialog.mfg-dialog[open]:not(.mfg-sheet) .pcb-rules')`, 'PCBWay\'s dialog with its PCB rules', 20000);
    assert.equal(await js(`document.querySelectorAll('dialog.mfg-dialog[open]:not(.mfg-sheet) .pcb-rules thead th').length`), 2, 'its own column');
    await closeDialog();
    await js(`document.getElementById('cht').value=''`);
    let n = page.requests.length;
    await press('dialog[open] .mfg-sheet [data-shop=made-head] .mfg-act[aria-label="Add a supplier"]', 'Add');
    await W(1200);
    const add = await js(`({value:document.getElementById('cht').value,dialog:!!document.querySelector('dialog[open]'),chips:[...document.querySelectorAll('.tchip')].filter(e=>e.getClientRects().length).map(e=>e.textContent+' '+e.title)})`);
    assert.ok(!add.dialog && add.value === 'I would like to add a supplier: ', 'no form, the pop-up closed for the chat, the request started: ' + JSON.stringify(add));
    assert.ok(add.chips.some(c => /Add supplier/.test(c) && /PCB/.test(c) && /method pcb/.test(c)), 'the chip carries PCB: ' + add.chips.join(' | '));
    assert.deepEqual(page.requests.slice(n).filter(r => r.method === 'POST').map(r => new URL(r.url).pathname), [], 'nothing was sent');
    await js(`document.getElementById('cht').value=''`);
    const x = await js(`(()=>{const b=[...document.querySelectorAll('.tchip button')].find(b=>/Add supplier/.test(b.getAttribute('aria-label')||''));if(!b)return null;b.scrollIntoView({block:'nearest'});const r=b.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2];})()`);
    if (x) await page.click(x[0], x[1]);
    const name = 'UX check PCB shop ' + Date.now().toString(36);
    const d = await fetchJSON(api(TRAY) + 'suppliers' + qs);
    assert.equal((await post(TRAY, 'supplier-own', { version: d.ownVersion || 0, add: { name, url: 'https://example.com/pcb', processes: ['pcb'], note: 'Added through the chat' } })).status, 200);
    await open(TRAY); await method('pcb'); await sheet();
    const own = (await fetchJSON(api(TRAY) + 'suppliers' + qs)).ownProviders.find(s => s.name === name);
    assert.ok(own && own.processes.includes('pcb'), 'saved with the project, for PCBs');
    await press(`dialog[open] .mfg-sheet .sourcing-list [data-provider="${own.id}"] .mfg-tool`, 'its arrow');
    await page.until(`/Remove this supplier/.test(document.querySelector('dialog.mfg-dialog[open]:not(.mfg-sheet)')?.textContent||'')`, 'its dialog', 15000);
    await clickEl(byText('dialog.mfg-dialog[open]:not(.mfg-sheet) button', 'Remove this supplier'), 'Remove this supplier');
    await page.until(`!document.querySelector('dialog.mfg-dialog[open]:not(.mfg-sheet)') && !document.querySelector('.sourcing-list [data-provider="${own.id}"]')`, 'removed', 45000);
    assert.ok(await js(`!document.querySelector('[data-shop=made-head] .mfg-act[aria-label^="Ask the chat"]')`), 'no separate Ask the chat (one Add)');
    await closeSheet();
    await post(TRAY, 'supplier-choice', { process: 'pcb', mode: 'agent', version: (await fetchJSON(api(TRAY) + 'suppliers' + qs)).choice.version });
  }],
  ['B2 PCB in dark and on a 390 px phone: the panel stacks the methods, the overview and the components; its pop-up fills the screen, nothing sticks out, the lines read light on dark', async () => {
    await desk(390, 844); await open(TRAY, 'manufacturing', 'dark');
    if (await js(`document.body.dataset.pm!=='3d'`)) await press('#ptabs [data-pm="3d"]', 'the 3D tab');
    await method('pcb');
    const p = await js(`(()=>{const t=document.getElementById('tree');return {page:document.documentElement.scrollWidth-innerWidth,panel:t.scrollWidth-t.clientWidth,dock:!!document.getElementById('mfg-dock').closest('#ws-manufacturing')};})()`);
    assert.ok(p.page <= 0 && p.panel <= 1 && p.dock, 'the panel: no sideways scroll, the components in it: ' + JSON.stringify(p));
    await sheet();
    const m = await js(`(()=>{const d=document.querySelector('dialog[open] .mfg-sheet'),r=d.closest('dialog').getBoundingClientRect(),lum=${lum};
      const over=[...d.querySelectorAll('*')].filter(e=>e.getClientRects().length && e.getBoundingClientRect().right>r.right+1 && !e.closest('.shop-scroll')).map(e=>e.tagName+'.'+e.className).slice(0,5);
      return {theme:document.documentElement.dataset.theme,page:document.documentElement.scrollWidth-innerWidth,sheet:d.scrollWidth-d.clientWidth,full:r.width>=innerWidth-1,over,line:lum(getComputedStyle(d.querySelector('.mfg-pcb strong')).color),bg:lum(getComputedStyle(d).backgroundColor)};})()`);
    assert.equal(m.theme, 'dark'); assert.ok(m.page <= 0 && m.sheet <= 1 && m.full, 'its pop-up fills the phone, no sideways scroll ' + JSON.stringify(m));
    assert.deepEqual(m.over, [], 'nothing sticks out on the right'); assert.ok(m.bg < 0.1 && m.line > 0.6, 'light on dark ' + JSON.stringify(m));
    await page.shot('b2-pcb-phone-dark');
    await closeSheet();
    await js(`localStorage.setItem('folding-board-theme','light')`);
    await desk();
  }],
  // ---- B3 ----
  ['B3 the methods are data: the tabs are the server\'s list; Add a method makes a tab with the same two panels; a machine added and picked', async () => {
    await desk(); await open(TRAY);
    const list = (await fetchJSON(api(TRAY) + 'methods')).methods;
    assert.deepEqual(list.slice(0, 5).map(m => m.id), ['printing', 'laser', 'bend', 'cnc', 'pcb'], 'the builder\'s own, from the server');
    assert.deepEqual(await js(`[...document.querySelectorAll('[data-shop=methods] [role=tab]')].map(b=>b.textContent)`), ['All components', ...list.map(m => m.name)], 'the tabs are that list (12 Dec: All components, the BOM)');
    await press('#ws-manufacturing .mfg-addmethod', 'Add a method');
    await page.until(`document.querySelector('dialog.mfg-dialog[open] form')`, 'the dialog', 15000);
    assert.equal((await dialogOpen()).title, 'Add a method');
    assert.equal(await js(`document.activeElement?.closest('label')?.textContent.trim().startsWith('Name')`), true, 'its name field has the focus');
    const name = 'UX check sanding ' + Date.now().toString(36);
    await type(name);
    await clickEl(`[...document.querySelectorAll('dialog.mfg-dialog[open] label')].find(l=>l.textContent.startsWith('What it makes')).querySelector('input')`, 'what it makes'); await type('Smooth faces on printed parts');
    await clickEl(`[...document.querySelectorAll('dialog.mfg-dialog[open] label')].find(l=>l.textContent==='Your machines').querySelector('input')`, 'Your machines');
    await clickEl(`[...document.querySelectorAll('dialog.mfg-dialog[open] label')].find(l=>l.textContent.startsWith('Its machines')).querySelector('input')`, 'its machines'); await type('Bench sander');
    await press('dialog.mfg-dialog[open] button[type=submit]', 'Add method');
    await page.until(`!document.querySelector('dialog.mfg-dialog[open]') && [...document.querySelectorAll('[data-shop=methods] [role=tab]')].some(b=>b.textContent===${JSON.stringify(name)} && b.getAttribute('aria-selected')==='true') && ${ready}`, 'its tab, chosen', 45000);
    const m = (await fetchJSON(api(TRAY) + 'methods')).methods.find(x => x.name === name);
    assert.ok(m && m.own && m.madeAt === 'machines' && m.makers.length === 1, 'saved with the project: ' + JSON.stringify(m));
    await page.until(`document.querySelector('#ws-manufacturing .mfg-makers h4')?.textContent==='Machines' && document.querySelector('#ws-manufacturing .mfg-makers [data-maker]') && document.querySelector('#manufacturing-panel').dataset.method===${JSON.stringify(m.id)}`, 'its card chosen, its machines under it', 40000);
    assert.ok(await js(`document.getElementById('print-title').textContent==='Components · '+${JSON.stringify(name)}`), 'its components in the dock, titled with its name');
    await sheet();          // (13 Dec: its machines in the pop-up its overview line opens)
    const l = await js(`(()=>{const d=document.querySelector('dialog[open] .mfg-sheet');return {head:d.querySelector('[data-shop=made-head] h3').textContent,makers:[...d.querySelectorAll('.sourcing-list .mfg-choice strong')].map(s=>s.textContent),makes:d.textContent};})()`);
    assert.ok(l.head === 'Machines' && /Smooth faces on printed parts/.test(l.makes), 'its machines and what it makes in its pop-up');
    assert.deepEqual(l.makers, ['Bench sander'], 'its machine');
    await press('dialog[open] .mfg-sheet [data-shop=made-head] .mfg-act[aria-label="Add a machine"]', 'Add a machine');
    await page.until(`document.querySelector('dialog.mfg-dialog[open]:not(.mfg-sheet) form')`, 'the machine dialog', 15000);
    await type('Belt sander'); await press('dialog.mfg-dialog[open]:not(.mfg-sheet) button[type=submit]', 'Add machine');
    await page.until(`!document.querySelector('dialog.mfg-dialog[open]:not(.mfg-sheet)') && document.querySelectorAll('dialog[open] .mfg-sheet .sourcing-list .mfg-choice').length===2`, 'two machines', 40000);
    const belt = await js(`[...document.querySelectorAll('dialog[open] .mfg-sheet .sourcing-list .mfg-choice')].find(r=>r.textContent.includes('Belt sander')).dataset.provider`);
    await press(`dialog[open] .mfg-sheet .sourcing-list [data-provider="${belt}"] input[type=radio]`, 'its radio');
    await page.until(`fetch('${api(TRAY)}suppliers?kit=mine&rear=frame&process=${m.id}&currency=EUR&qty=1').then(r=>r.json()).then(d=>d.choice.provider===${JSON.stringify(belt)})`, 'the machine picked', 40000);
    await page.shot('b3-own-method');
    await closeSheet();
    await page.until(`/Belt sander/.test(document.querySelector('#ws-manufacturing .mfg-makers .is-chosen')?.textContent||'')`, 'the machine picked, marked under its card', 20000);
  }],
  ['B3 the agents\' endpoint adds a method (it shows after a reload); both test methods removed, one from its own dialog', async () => {
    await open(TRAY);
    let all = await fetchJSON(api(TRAY) + 'methods');
    const r = await post(TRAY, 'methods', { version: all.version, add: { name: 'UX check anodizing', makes: 'Coloured aluminium', madeAt: 'suppliers', match: 'anodize, anodized', makers: 'Local anodizer' } });
    assert.equal(r.status, 200, JSON.stringify(r.body));
    await open(TRAY);
    assert.ok(await js(`[...document.querySelectorAll('[data-shop=methods] [role=tab]')].some(b=>b.textContent==='UX check anodizing')`), 'the agent\'s method is a tab');
    const sand = (await fetchJSON(api(TRAY) + 'methods')).methods.find(x => x.own && /^UX check sanding/.test(x.name));
    await method(sand.id); await sheet();
    await press(`dialog[open] .mfg-sheet [data-shop=made-head] .mfg-tool[aria-label^="About"]`, 'the method\'s own settings');
    await page.until(`/Remove this method/.test(document.querySelector('dialog.mfg-dialog[open]:not(.mfg-sheet)')?.textContent||'')`, 'its dialog', 15000);
    await clickEl(byText('dialog.mfg-dialog[open]:not(.mfg-sheet) button', 'Remove this method'), 'Remove this method');
    await page.until(`!document.querySelector('dialog.mfg-dialog[open]') && document.getElementById('manufacturing-panel').dataset.method==='all' && !document.querySelector('#method-tab-${sand.id}')`, 'removed: back to All components, its pop-up closed', 45000);
    all = await fetchJSON(api(TRAY) + 'methods');
    for (const x of all.methods.filter(x => x.own && /^UX check/.test(x.name))) all = (await post(TRAY, 'methods', { version: all.version, remove: x.id })).body;
    assert.ok(!all.methods.some(x => /^UX check/.test(x.name)), 'no test method left');
  }],
  // (14 Dec) a small on-off switch per manufacturing method, all on by default; the agent can turn them too (e.g. only 3D printing in a project)
  ['B3 each method\'s switch at the right of its card (none on All components), all on; a click turns one off (its card dims, its count stays, saved at once, nothing asked), another on; the agent\'s off shows on the open page without a reload, and after one (1440 and 390 px)', async () => {
    await desk(); await open(TRAY);
    const all = await fetchJSON(api(TRAY) + 'methods'), sw = k => `#ws-manufacturing .mfg-switch[data-method="${k}"]`;
    assert.deepEqual(all.off, [], 'all on by default');
    const rows = await js(`(()=>{const panel=document.getElementById('tree').getBoundingClientRect();return [...document.querySelectorAll('#ws-manufacturing .mfg-cards>.mfg-card')].map(c=>{
      const s=c.nextElementSibling?.matches('.mfg-switch')?c.nextElementSibling:null,a=c.getBoundingClientRect(),b=s?.getBoundingClientRect();
      return {id:c.id.slice(11),sw:!!s,role:s?.getAttribute('role'),on:s?.getAttribute('aria-checked'),label:s?.getAttribute('aria-label'),radius:s?getComputedStyle(s).borderTopLeftRadius:'',
        right:!!b&&b.left>=a.right&&b.right<=panel.right&&Math.abs((b.top+b.bottom)/2-(a.top+a.bottom)/2)<=1};});})()`);
    assert.deepEqual(rows.filter(r => r.sw).map(r => r.id), all.methods.map(m => m.id), 'a switch beside each method\'s card, none on All components: ' + JSON.stringify(rows));
    assert.ok(rows.every(r => !r.sw || (r.role === 'switch' && r.on === 'true' && r.right && r.radius === '2px')), 'each a switch, on, at the right of its card\'s row, sharp corners: ' + JSON.stringify(rows));
    assert.equal(rows.find(r => r.id === 'laser').label, 'Use Laser cutting in this project');
    await page.until(`document.getElementById('method-tab-laser').dataset.count!=null`, 'its count', 60000);
    const look = () => js(`(()=>{const c=document.getElementById('method-tab-laser'),lum=${lum},g=getComputedStyle(c);return {off:c.classList.contains('is-off'),count:c.dataset.count,
      ink:Math.abs(lum(getComputedStyle(c.querySelector('span')).color)-lum(g.backgroundColor)),on:document.querySelector(${JSON.stringify(sw('laser'))}).getAttribute('aria-checked'),
      method:document.getElementById('manufacturing-panel').dataset.method,dialog:!!document.querySelector('dialog[open]'),focus:document.activeElement?.matches(${JSON.stringify(sw('laser'))})};})()`);
    const before = await look(), n = page.requests.length;
    await press(sw('laser'), 'Laser cutting\'s switch');
    await page.until(`fetch('${api(TRAY)}methods',{cache:'no-store'}).then(r=>r.json()).then(d=>d.off.join()==='laser')`, 'saved at once: laser off', 20000);
    const off = await look();
    assert.ok(off.off && off.on === 'false' && off.ink < before.ink - 0.15, 'its card dims, its switch off: ' + JSON.stringify({ before, off }));
    assert.ok(off.count === before.count && off.method === before.method && !off.dialog && off.focus, 'its count stays, the chosen method too, nothing asked, the focus on the switch: ' + JSON.stringify(off));
    assert.equal(page.requests.slice(n).filter(r => r.method === 'POST' && new URL(r.url).pathname === api(TRAY) + 'methods').length, 1, 'one save');
    await page.shot('b3-method-off');
    await press(sw('laser'), 'Laser cutting\'s switch, again');
    await page.until(`fetch('${api(TRAY)}methods',{cache:'no-store'}).then(r=>r.json()).then(d=>!d.off.length)`, 'saved: on again', 20000);
    const on = await look();
    assert.ok(!on.off && on.on === 'true' && Math.abs(on.ink - before.ink) < 0.01, 'on again, as before: ' + JSON.stringify(on));
    // the keyboard as before: an arrow key moves along the cards, never onto a switch; Space on a switch turns its method off, Space again on
    const ids = await js(`[...document.querySelectorAll('#ws-manufacturing .mfg-cards>.mfg-card')].map(c=>c.id)`);
    await js(`document.querySelector('#ws-manufacturing .mfg-card[aria-selected=true]').focus()`);
    const from = await js(`document.activeElement.id`), to = ids[(ids.indexOf(from) + 1) % ids.length];
    await key('ArrowDown');
    await page.until(`document.activeElement?.id===${JSON.stringify(to)} && document.activeElement.getAttribute('aria-selected')==='true'`, 'ArrowDown: the next card, chosen', 20000);
    await key('ArrowUp');
    await page.until(`document.activeElement?.id===${JSON.stringify(from)} && document.activeElement.getAttribute('aria-selected')==='true'`, 'ArrowUp: the card before, chosen', 20000);
    await js(`document.querySelector(${JSON.stringify(sw('bend'))}).focus()`); await key(' ');
    await page.until(`fetch('${api(TRAY)}methods',{cache:'no-store'}).then(r=>r.json()).then(d=>d.off.join()==='bend')`, 'Space: bending off', 20000);
    await key(' ');
    await page.until(`fetch('${api(TRAY)}methods',{cache:'no-store'}).then(r=>r.json()).then(d=>!d.off.length)`, 'Space again: on', 20000);
    await page.until(`document.activeElement?.matches(${JSON.stringify(sw('bend'))}) && !document.getElementById('method-tab-bend').classList.contains('is-off')`, 'its card as before, the focus on its switch', 5000);
    // the agent turns one off (its tool calls this endpoint): (14 Dec) the open page shows it within seconds, without a reload (the same document: its
    // marker stays); after a reload too, on a phone
    await js(`window.__sameDocument=1`);
    let state = (await post(TRAY, 'methods', { version: (await fetchJSON(api(TRAY) + 'methods')).version, off: 'pcb' })).body;
    assert.deepEqual(state.off, ['pcb']);
    await page.until(`document.querySelector(${JSON.stringify(sw('pcb'))})?.getAttribute('aria-checked')==='false' && document.getElementById('method-tab-pcb').classList.contains('is-off')`, 'the agent\'s off on the open page', 15000);
    assert.equal(await js(`window.__sameDocument`), 1, 'shown without a reload');
    await desk(390, 844); await open(TRAY, 'manufacturing', 'dark');
    if (await js(`document.body.dataset.pm!=='3d'`)) await press('#ptabs [data-pm="3d"]', 'the 3D tab');
    const phone = await js(`(()=>{const c=document.getElementById('method-tab-pcb'),s=document.querySelector(${JSON.stringify(sw('pcb'))});c.scrollIntoView({block:'center'});const a=c.getBoundingClientRect(),b=s.getBoundingClientRect();
      const lum=${lum},ink=e=>Math.abs(lum(getComputedStyle(e.querySelector('span')).color)-lum(getComputedStyle(e).backgroundColor));
      return {theme:document.documentElement.dataset.theme,off:c.classList.contains('is-off'),on:s.getAttribute('aria-checked'),dim:ink(document.getElementById('method-tab-cnc'))-ink(c),
        row:b.left>=a.right&&b.right<=innerWidth&&Math.abs((b.top+b.bottom)/2-(a.top+a.bottom)/2)<=1,page:document.documentElement.scrollWidth-innerWidth};})()`);
    assert.ok(phone.theme === 'dark' && phone.off && phone.on === 'false' && phone.dim > 0.15, 'the agent\'s off, after a reload, dimmed in dark too: ' + JSON.stringify(phone));
    assert.ok(phone.row && phone.page <= 0, 'at 390 px its row whole, no sideways scroll: ' + JSON.stringify(phone));
    await W(400); await page.shot('b3-method-off-phone-dark');
    state = (await post(TRAY, 'methods', { version: state.version, on: 'pcb' })).body;
    assert.deepEqual(state.off, [], 'put back: all on');
    await page.until(`document.querySelector(${JSON.stringify(sw('pcb'))})?.getAttribute('aria-checked')==='true' && !document.getElementById('method-tab-pcb').classList.contains('is-off')`, 'the agent\'s on, shown too', 15000);
    await js(`localStorage.setItem('folding-board-theme','light')`);
    await desk();
  }],
  // (14 Dec) the folding board's V9 rule has no milling: its CNC milling switch reads off, and a click says why and leaves it off (nothing saved)
  ['B3 the board\'s CNC milling switch is off (its V9 rule: no milling); a click shows the board\'s rule and it stays off', async () => {
    await desk(); await open(BOARD);
    const sw = `#ws-manufacturing .mfg-switch[data-method="cnc"]`, before = await fetchJSON(api(BOARD) + 'methods');
    assert.ok(before.off.includes('cnc'), 'the board: CNC milling off: ' + JSON.stringify(before.off));          // (other switches as the owner left them)
    assert.ok(await js(`document.querySelector(${JSON.stringify(sw)}).getAttribute('aria-checked')==='false' && document.getElementById('method-tab-cnc').classList.contains('is-off')`), 'its switch off, its card dimmed');
    await press(sw, 'CNC milling\'s switch on the board');
    await page.until(`document.querySelector('#ws-manufacturing [data-shop=error]')?.textContent==='The board requirements are maintained with its engineering source.' && !document.querySelector('#ws-manufacturing [data-shop=error]').hidden`, 'the board\'s rule said', 20000);
    await page.until(`document.querySelector(${JSON.stringify(sw)}).getAttribute('aria-checked')==='false'`, 'its switch back off', 5000);
    const after = await fetchJSON(api(BOARD) + 'methods');
    assert.ok(after.version === before.version && after.off.join() === before.off.join(), 'nothing saved: ' + JSON.stringify(after.off));
    // (14 Dec) a later switch that saves takes that line away (it stayed until another button was used)
    // (PCB on or off as an earlier run left it: switched, then put back; CNC milling stays off throughout)
    const pcbOff = before.off.includes('pcb'), saved = off => `fetch('${api(BOARD)}methods',{cache:'no-store'}).then(r=>r.json()).then(d=>d.off.includes('pcb')===${off} && d.off.includes('cnc'))`;
    const state = async () => JSON.stringify({ off: (await fetchJSON(api(BOARD) + 'methods')).off, line: await js(`document.querySelector('#ws-manufacturing [data-shop=error]')?.textContent`),
      pcb: await js(`document.querySelector('#ws-manufacturing .mfg-switch[data-method="pcb"]')?.getAttribute('aria-checked')`) });
    await press(`#ws-manufacturing .mfg-switch[data-method="pcb"]`, 'PCB\'s switch');
    await page.until(saved(!pcbOff), 'PCB ' + (pcbOff ? 'on' : 'off') + ', saved', 20000).catch(async e => { throw Error(e.message + ' ' + await state()); });
    await page.until(`document.querySelector('#ws-manufacturing [data-shop=error]').hidden`, 'the error line gone once a switch saved', 5000);
    await press(`#ws-manufacturing .mfg-switch[data-method="pcb"]`, 'PCB\'s switch, again');
    await page.until(saved(pcbOff), 'put back: PCB ' + (pcbOff ? 'off' : 'on'), 20000).catch(async e => { throw Error(e.message + ' ' + await state()); });
  }],
  // ---- B4 ---- (12 Dec: the BOM merged into Manufacturing: its Status column, counts and filter are All components' table's)
  ['B4 the BOM\'s Status column (Manufacturing\'s All components): a cell on every row (a project, the board), no counts bar, the sliders\' Status dropdown filters', async () => {
    // (13 Dec: the status with the group-by under the sliders icon) no counts bar above the table; the Status dropdown (All, Needed, In stock) filters the rows
    await desk();
    for (const id of [TRAY, BOARD]) {
      await open(id, 'bom');
      const b = await js(`(()=>{const host=document.getElementById('print-parts'),dock=document.querySelector('#mfg-dock .mfg-scroll'),ghost=new Set(BoardViewer.parts.filter(p=>p.role==='reference').map(p=>p.id));
        const rows=[...host.querySelectorAll('tr.mfg-row[data-q]')].filter(r=>!JSON.parse(r.querySelector('button[data-members]')?.dataset.members||'[]').every(i=>ghost.has(i)) || !r.querySelector('button[data-members]'));
        return {rows:rows.length,cells:rows.filter(r=>r.querySelector('.pg-cell .pg-chip')).length,bar:!!document.querySelector('.pg-bar,.pg-count,.mfg-pgbar'),
          heads:[...host.querySelectorAll('.pg-head')].map(h=>h.textContent),overflow:dock.scrollWidth-dock.clientWidth};})()`);
      assert.ok(b.rows > 0 && b.cells === b.rows, id + ': a Status cell on every row (' + b.cells + ' of ' + b.rows + ')');
      assert.ok(!b.bar, id + ': no counts bar of big buttons');
      assert.ok(b.heads.length && b.heads.every(h => h === 'Status'), id + ': the table has a Status column');
      assert.ok(b.overflow <= 1, id + ': no sideways scroll (' + b.overflow + ')');
      console.log('  ' + id + ': ' + b.cells + ' rows with a status');
    }
  }],
  ['B4 a chip\'s menu sets a status in place (the tray\'s single tray, then all four slim inserts of a row); the counts follow; the filter shows its rows', async () => {
    await open(TRAY, 'bom');
    const row = bomRow;
    const members = await js(`JSON.parse(${row('slim-fc')}.querySelector('button[data-members]').dataset.members)`);
    assert.ok(members.length > 1, 'the slim inserts are one row of ' + members.length);
    await clickEl(`${row('slim-fc')}.querySelector('.pg-chip')`, 'the slim inserts\' chip');
    await page.until(`document.querySelector('.pg-menu[role=menu]') && document.activeElement?.closest('.pg-menu')`, 'the menu, the focus in it', 15000);
    assert.equal(await js(`document.activeElement.dataset.status`), 'needed', 'the current status is focused');
    await page.shot('b4-status-menu');
    await clickEl(`document.querySelector('.pg-menu .pg-item[data-status=stock]')`, 'In stock');
    await page.until(`!document.querySelector('.pg-menu') && ${row('slim-fc')}.querySelector('.pg-chip').textContent==='In stock'`, 'In stock on the row', 30000);
    const rec = await records(TRAY);
    assert.ok(members.every(m => rec[m]?.status === 'stock' && rec[m].by === 'owner' && rec[m].history.length), 'every instance saved, with its history');
    assert.equal(await js(`document.activeElement===${row('slim-fc')}.querySelector('.pg-chip')`), true, 'the focus back on the chip');
    await statusSet('stock');          // (13 Dec: the sliders' Status dropdown)
    const f = await js(`({shown:[...document.querySelectorAll('#print-parts tr.mfg-row')].filter(r=>r.getClientRects().length && r.querySelector('.pg-cell')).map(r=>r.querySelector('.pg-chip').textContent)})`);
    assert.deepEqual(f.shown, ['In stock'], 'the filter shows the In stock row only');
    await statusSet('');
    assert.ok(await js(`[...document.querySelectorAll('#print-parts tr.mfg-row')].filter(r=>r.querySelector('.pg-cell') && !r.getClientRects().length).length===0`), 'all rows again');
    // the menu closes with Esc and with a click outside, the focus back on the chip
    await clickEl(`${row('slim-fc')}.querySelector('.pg-chip')`, 'the chip'); await page.until(`document.querySelector('.pg-menu')`, 'the menu', 15000);
    await key('Escape'); await page.until(`!document.querySelector('.pg-menu') && document.activeElement===${row('slim-fc')}.querySelector('.pg-chip')`, 'Esc: closed, the focus back', 15000);
    await clickEl(`${row('slim-fc')}.querySelector('.pg-chip')`, 'the chip'); await page.until(`document.querySelector('.pg-menu')`, 'the menu', 15000);
    await click(900, 450); await page.until(`!document.querySelector('.pg-menu')`, 'a click outside closes it', 15000);
  }],
  ['B4 Ordered… asks the supplier and the dates (the dialog standard), the row says when it is due, Received in one click', async () => {
    await open(TRAY, 'bom');
    const chipOf = `${bomRow('tray')}.querySelector('.pg-chip')`;
    const openOrder = async () => {
      await clickEl(chipOf, 'the tray\'s chip'); await page.until(`document.querySelector('.pg-menu')`, 'the menu', 15000);
      await clickEl(`document.querySelector('.pg-menu .pg-item[data-status=ordered]')`, 'Ordered…');
    };
    await js(`${chipOf}.id='uxchip'`);
    await standard('Ordered…', openOrder, '#uxchip');
    await openOrder();
    await page.until(`document.querySelector('dialog.mfg-dialog[open] form')`, 'the order dialog', 15000);
    const d = await dialogOpen();
    assert.ok(/^Ordered · /.test(d.title), 'its title: ' + d.title);
    assert.equal(await js(`document.activeElement?.closest('label')?.textContent.trim()`), 'Supplier', 'the supplier field has the focus');
    await type('UX check print service');
    const due = new Date(Date.now() + 9 * 864e5).toISOString().slice(0, 10);
    assert.equal(await js(`[...document.querySelectorAll('dialog.mfg-dialog[open] label')].find(l=>l.textContent.startsWith('Order date')).querySelector('input').value`), new Date(Date.now() - new Date().getTimezoneOffset() * 60000).toISOString().slice(0, 10), 'ordered today, unless changed');
    await js(`(()=>{const i=[...document.querySelectorAll('dialog.mfg-dialog[open] label')].find(l=>l.textContent.startsWith('Expected')).querySelector('input');i.value=${JSON.stringify(due)};})()`);
    await press('dialog.mfg-dialog[open] button[type=submit]', 'Save the order');
    const dueText = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short' }).format(new Date(due + 'T12:00:00'));
    await page.until(`!document.querySelector('dialog.mfg-dialog[open]') && document.getElementById('uxchip')?.textContent==='Due ${dueText}'`, 'the row says when it is due', 30000);
    const rec = (await records(TRAY)).tray;
    assert.ok(rec.status === 'ordered' && rec.supplier === 'UX check print service' && rec.expected === due && rec.orderDate, 'saved: ' + JSON.stringify(rec));
    assert.ok(/UX check print service/.test(await js(`document.getElementById('uxchip').title`)), 'its title says from whom and when');
    await page.shot('b4-ordered');
    await clickEl(`document.getElementById('uxchip').parentElement.querySelector('.pg-received')`, 'Received');
    await page.until(`document.getElementById('uxchip')?.textContent==='Received' && !document.getElementById('uxchip').parentElement.querySelector('.pg-received')`, 'received in one click', 30000);
    assert.equal((await records(TRAY)).tray.status, 'made');
  }],
  ['B4 a method\'s rows show the same status as a chip and change it; All components (the BOM) follows; the agents\' endpoint moves one', async () => {
    await open(TRAY); await method('printing');
    const chip = id => `document.querySelector('#print-parts tr.mfg-row:has(button[data-part="${id}"]) .pg-chip')`;
    await page.until(`${chip('tray')}?.textContent==='Received'`, 'the tray\'s chip says Received, as in the BOM', 40000);
    assert.equal(await js(`${chip('slim-fc')}.textContent`), 'In stock', 'a slim insert: In stock');
    assert.equal(await js(`document.querySelectorAll('#print-parts tr.mfg-row .pg-chip').length===document.querySelectorAll('#print-parts tr.mfg-row').length`), true, 'a chip on every row');
    await clickEl(chip('tray'), 'the tray\'s chip'); await page.until(`document.querySelector('.pg-menu')`, 'its menu', 15000);
    await clickEl(`document.querySelector('.pg-menu .pg-item[data-status=fitted]')`, 'Fitted');
    await page.until(`${chip('tray')}.textContent==='Fitted'`, 'Fitted on the row', 30000);
    await press('#method-tab-all', 'All components (the BOM)');
    await page.until(`${bomRow('tray')}?.querySelector('.pg-chip')?.textContent==='Fitted'`, 'the BOM says Fitted too', 40000);
    const r = await post(TRAY, 'progress', { components: ['tray'], status: 'making' });
    assert.equal(r.status, 200, JSON.stringify(r.body));
    await open(TRAY); await method('printing');
    await page.until(`${chip('tray')}?.textContent==='Printing'`, 'the agents\' status on the row (a printed part: Printing)', 40000);
  }],
  ['B4 an order recorded in a supplier\'s dialog (a component\'s price tag pressed: its prices in the suppliers\' pop-up): ordered from that supplier, its row due when expected', async () => {
    await desk(); await open(BOARD); await method('laser');
    const part = await js(`document.querySelector('#print-parts [data-part]').dataset.part`), row = `#print-parts tr.mfg-row:has(button[data-part="${part}"])`;
    await press(`${row} .mfg-tool`, 'its Buy (its cart)');
    // (14 Dec: the cart opens its Buy page, not the suppliers' settings) the suppliers' prices for it: Compare suppliers there
    await page.until(`[...document.querySelectorAll('dialog.mfg-buy[open] button')].some(b=>b.textContent==='Compare suppliers')`, 'its Buy page', 20000);
    await press('dialog.mfg-buy[open] [data-buy=compare]', 'Compare suppliers');
    await page.until(`document.querySelector('dialog[open] .mfg-sheet .mfg-priced') && document.querySelector('${row} .mfg-tool[aria-pressed=true]') && document.querySelector('dialog[open] .mfg-sheet .sourcing-list')`, 'the prices of that component in the suppliers\' pop-up', 30000);
    const [shop, name] = await js(`(()=>{const r=document.querySelector('dialog[open] .mfg-sheet .sourcing-list .mfg-choice');return [r.dataset.provider,r.querySelector('strong').textContent];})()`);
    await press(`dialog[open] .mfg-sheet .sourcing-list [data-provider="${shop}"] .mfg-tool`, 'the supplier\'s arrow');
    const D = 'dialog.mfg-dialog[open]:not(.mfg-sheet)';
    await page.until(`[...document.querySelectorAll('${D} summary')].some(s=>s.textContent==='Record the order')`, 'Record the order in its dialog', 20000);
    await clickEl(byText(D + ' summary', 'Record the order'), 'Record the order');
    const due = new Date(Date.now() + 12 * 864e5).toISOString().slice(0, 10);
    await js(`[...document.querySelectorAll('${D} details[open] label')].find(l=>l.textContent.startsWith('Expected')).querySelector('input').value=${JSON.stringify(due)}`);
    await clickEl(byText(D + ' details[open] button', 'Record the order'), 'its button');
    await page.until(`!document.querySelector('${D}')`, 'recorded, the dialog closed', 40000);
    const rec = (await records(BOARD))[part];
    assert.ok(rec?.status === 'ordered' && rec.supplier === name && rec.expected === due && rec.orderDate, 'ordered from ' + name + ': ' + JSON.stringify(rec));
    await closeSheet();          // (the pop-up closed: the component's prices go, its tag lets go)
    const dueText = new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'short' }).format(new Date(due + 'T12:00:00'));
    await page.until(`document.querySelector('${row} .pg-chip')?.textContent==='Due ${dueText}' && document.querySelector('${row} .pg-received')`, 'its row says when it is due, with Received', 30000);
    await page.until(`document.querySelector('${row} .mfg-tool')?.getAttribute('aria-pressed')==='false'`, 'its tag let go with the pop-up', 30000);
    assert.equal((await post(BOARD, 'progress', { components: [part], status: 'needed' })).status, 200, 'put back');
  }],
  ['B4 the board\'s BOM: a bought line without a CAD id has its status too; dark and a 390 px phone: the column reads, nothing sticks out', async () => {
    await desk(); await open(BOARD, 'bom');
    const line = `[...document.querySelectorAll('#print-parts tr.mfg-row')].find(r=>!r.querySelector('button[data-members]') && r.querySelector('.pg-chip')?.textContent==='Needed')`;
    const [name, key] = await js(`[${line}.querySelector('.mfg-name').textContent,JSON.parse(${line}.querySelector('.pg-status').dataset.pgIds)[0]]`);
    assert.ok(key.startsWith('line:') && name.startsWith(key.slice(5)), 'a bought line is line:<its name>: ' + key);
    await js(`${line}.id='uxline'`);
    await clickEl(`document.querySelector('#uxline .pg-chip')`, 'the line\'s chip'); await page.until(`document.querySelector('.pg-menu')`, 'its menu', 15000);
    await clickEl(`document.querySelector('.pg-menu .pg-item[data-status=stock]')`, 'In stock');
    await page.until(`document.querySelector('#uxline .pg-chip').textContent==='In stock'`, 'In stock', 30000);
    assert.equal((await records(BOARD))[key]?.status, 'stock', 'kept as ' + key);
    await post(BOARD, 'progress', { components: [key], status: 'needed' });
    await desk(390, 844);
    for (const id of [TRAY, BOARD]) {
      await open(id, 'bom', 'dark');
      if (await js(`document.body.dataset.pm!=='3d'`)) await press('#ptabs [data-pm="3d"]', 'the 3D tab');
      const m = await js(`(()=>{const h=document.getElementById('tree'),lum=${lum},c=document.querySelector('#print-parts .pg-chip');h.scrollTop=0;
        const over=[...document.querySelectorAll('#print-parts .pg-cell *')].filter(e=>e.getClientRects().length && e.getBoundingClientRect().right>h.getBoundingClientRect().right+1).length;
        return {theme:document.documentElement.dataset.theme,page:document.documentElement.scrollWidth-innerWidth,list:h.scrollWidth-h.clientWidth,over,chip:lum(getComputedStyle(c).color),bg:lum(getComputedStyle(c).backgroundColor)};})()`);
      assert.equal(m.theme, 'dark'); assert.ok(m.page <= 0 && m.list <= 1 && !m.over, id + ': no sideways scroll ' + JSON.stringify(m));
      assert.ok(m.chip > 0.6 && m.bg < 0.15, id + ': the chips read light on dark ' + JSON.stringify(m));
      await page.shot('b4-bom-phone-dark-' + id);
    }
    await js(`localStorage.setItem('folding-board-theme','light')`);
    await desk();
    const moved = Object.entries(await records(TRAY)).filter(([, v]) => v.status !== 'needed').map(([k]) => k);
    if (moved.length) assert.equal((await post(TRAY, 'progress', { components: moved, status: 'needed' })).status, 200);
    assert.ok(Object.values(await records(TRAY)).every(v => v.status === 'needed'), 'the test statuses put back');
  }],
  // ---- B5 ----
  ['B5 the focus comes back to the settings icon that opened Settings at Workshop (3D printing\'s Provider and Your machines), after the panel is drawn again', async () => {
    await desk(); await open(TRAY); await method('printing');
    for (const [nth, label, part] of [[1, 'Settings of the 3D printing suppliers', 'providers'], [2, 'Settings of your printers', 'machines']]) {
      await press(`#ws-manufacturing .mfg-makers h4:nth-of-type(${nth}) .mfg-tool`, label);
      await page.until(`document.querySelector('dialog.setp[open] #shop-tab-printing[aria-selected=true]') && document.querySelector('[data-focus="printing:${part}"]')`, 'Settings at Workshop, 3D printing', 40000);
      await closeSettings();
      await page.until(`document.activeElement?.getAttribute('aria-label')===${JSON.stringify(label)} && document.activeElement.isConnected`, 'the focus back on ' + label, 40000);
      await W(1500);
      assert.equal(await js(`document.activeElement?.getAttribute('aria-label')`), label, 'still there once the panel is drawn again');
    }
  }],
  ['B5 the COMPONENTS dock\'s edge (13 Dec: the divider): its aria-valuenow is right from the start (no drag, no key), and follows the dock', async () => {
    // (13 Dec: the components' dock can still be dragged higher or lower) the line between the two panels is gone
    await closeSheet(); await open(BOARD); await js(`localStorage.removeItem('folding-board-mfg-dock-2')`); await open(BOARD); await method('laser');
    const v = await js(`(()=>{const s=document.querySelector('#mfg-dock .ew-sash'),d=document.getElementById('mfg-dock');return {now:+s.getAttribute('aria-valuenow'),want:Math.round(d.getBoundingClientRect().height),min:+s.getAttribute('aria-valuemin'),max:+s.getAttribute('aria-valuemax'),split:!!document.querySelector('.mfg-split')};})()`);
    assert.ok(v.now > 0 && Math.abs(v.now - v.want) <= 1 && v.min < v.now && v.now < v.max && !v.split, 'aria-valuenow ' + v.now + ' for a dock of ' + v.want + ' px: ' + JSON.stringify(v));
    await js(`document.querySelector('#mfg-dock .ew-sash').focus()`); await key('ArrowUp');
    const after = await js(`({now:+document.querySelector('#mfg-dock .ew-sash').getAttribute('aria-valuenow'),h:Math.round(document.getElementById('mfg-dock').getBoundingClientRect().height)})`);
    assert.ok(after.h > v.want && Math.abs(after.now - after.h) <= 1, 'ArrowUp raises it, its value follows: ' + JSON.stringify(after));
    await js(`localStorage.removeItem('folding-board-mfg-dock-2')`);
  }],
  ['B5 the Projects page\'s Workshop settings opens Settings at Workshop over that page; Esc closes it; the focus back on the button', async () => {
    await send('Page.navigate', { url: 'about:blank' }); await W(200);
    await page.goto(base + '/projects', `document.getElementById('library') && !document.getElementById('library').hidden && document.getElementById('workshop-settings')`);
    const href = await js('location.href');
    await press('#workshop-settings', 'Workshop settings');
    await page.until(`document.querySelector('dialog.setp[open]')?.textContent.includes('Your printers')`, 'the workshop settings in a dialog', 40000);
    const d = await settingsOpen();
    assert.equal(d.tab, 'workshop'); assert.ok(d.modal && alpha(d.dim) > 0.2, 'modal over the dimmed page');
    assert.equal(await js('location.href'), href, 'the page never changed (no /workshop page)');
    await page.shot('b5-projects-settings');
    await closeSettings();
    await page.until(`document.activeElement?.id==='workshop-settings'`, 'the focus back on the button', 15000);
  }],
  // ---- B6 ----
  ['B6 every new pop-up: Add a method, the PCB rules, Add a machine: modal, dimmed, X / Esc / a click outside, the focus back', async () => {
    await desk(); await open(TRAY); await method('pcb');
    await standard('Add a method', () => press('#ws-manufacturing .mfg-addmethod', 'Add a method'), '#ws-manufacturing .mfg-addmethod');
    // (13 Dec) the method's pop-up itself, then the rules over it
    await page.until(`document.querySelector(${JSON.stringify(MAKER_TOOL)})`, 'a supplier\'s settings under the card', 30000);
    await standard('The suppliers\' pop-up', () => press(MAKER_TOOL, 'a supplier\'s settings'), MAKER_TOOL);
    await sheet();
    await standard('The PCB rules', () => press('dialog[open] .mfg-sheet .mfg-pcb .mfg-tool', 'the PCB rules'), 'dialog[open] .mfg-sheet .mfg-pcb .mfg-tool');
    await closeSheet();
    let all = await fetchJSON(api(TRAY) + 'methods');
    all = (await post(TRAY, 'methods', { version: all.version, add: { name: 'UX check polishing', madeAt: 'machines' } })).body;
    const m = all.methods.find(x => x.name === 'UX check polishing');
    await open(TRAY); await method(m.id); await sheet();
    await standard('Add a machine', () => press('dialog[open] .mfg-sheet [data-shop=made-head] .mfg-act[aria-label="Add a machine"]', 'Add a machine'), 'dialog[open] .mfg-sheet [data-shop=made-head] .mfg-act[aria-label="Add a machine"]');
    await closeSheet();
    all = await fetchJSON(api(TRAY) + 'methods');
    await post(TRAY, 'methods', { version: all.version, remove: m.id });
  }],
  // ---- B9 (A9, 11 Dec: under Manufacturing's 3D printing, a printer connects by whatever protocol it speaks, as one of the ways to connect one) ----
  // (13 Dec) Settings > Workshop > 3D printing: Add a printer is its name and its slicer project; the .3mf (its JSON files)
  // gives the bed, the nozzle and the filaments; the printer is looked for on this network (a check: only where the dashboard looks on 127.0.0.1)
  // and connected; not found, its row asks for its address
  ['B9 Add a printer: its name and its .3mf (Creality Print, a K2 SE): it opens with what its .3mf says (the main settings, all on demand) and asks for its IP; nothing looked for on the network', async () => {
    await desk(); await open(TRAY); await method('printing');
    PRINTER.port = await freePort(); PRINTER.name = 'UX check K2 ' + Date.now().toString(36);
    PRINTER.file = join(tmpdir(), 'ux-k2-profile-' + Date.now() + '.3mf');
    execFileSync('python3', ['-c', `import zipfile,json,sys
with zipfile.ZipFile(sys.argv[1],'w') as z:
  z.writestr('Metadata/project_settings.config',json.dumps(dict(printable_area=['0x0','220x0','220x215','0x215'],printable_height='245',nozzle_diameter=['0.4'],layer_height='0.2',filament_type=['PLA','PETG'],print_settings_id='0.20mm Standard @Creality K2 SE 0.4 nozzle')))
  z.writestr('3D/3dmodel.model','<model><metadata name="Application">CrealityPrint-6.0</metadata></model>')`, PRINTER.file]);
    PRINTER.where = (await fetchJSON('/workshop/state')).discovery;
    if (PRINTER.where !== '127.0.0.1/32') { console.log('  not added: this dashboard would look on ' + (PRINTER.where || 'no network') + ', not on 127.0.0.1'); return; }
    await press('#ws-manufacturing .mfg-makers h4:nth-of-type(2) .mfg-tool', 'Settings of your printers');
    await page.until(`document.querySelector('dialog.setp[open] #shop-tab-printing[aria-selected=true]') && document.querySelector('dialog.setp[open] details[data-focus=add]')`, 'Settings at Workshop, 3D printing', 30000);
    await addPrinter(PRINTER.name);
    await page.until(`[...document.querySelectorAll('dialog.setp[open] [data-focus="printing:machines"] details>summary')].some(s=>s.textContent.startsWith(${JSON.stringify(PRINTER.name)}))`, 'the printer added', 45000);
    const st = await fetchJSON('/workshop/state'), p = st.printers.find(x => x.name === PRINTER.name);
    assert.ok(p && p.waiting && p.volume.join() === '220,215,245' && p.nozzle === 0.4 && 'PLA' in p.profiles && 'PETG' in p.profiles && p.slicerProfile?.app === 'Creality Print',
      'saved from its .3mf, waiting for its first connection: ' + JSON.stringify(p && { volume: p.volume, nozzle: p.nozzle, profiles: p.profiles, app: p.slicerProfile?.app }));
    PRINTER.id = p.id;
    // (14 Dec) the whole 3MF read: its main settings shown, the rest on demand; the printer's IP is never in a 3MF, so its row asks for it
    await page.until(`document.querySelector('dialog.setp[open] details[data-focus="${p.id}"][open] .shop-3mf')`, 'its row open, with what its .3mf says', 30000);
    const row = await js(`(()=>{const d=document.querySelector('dialog.setp[open] details[data-focus="${p.id}"]');return {text:d.textContent,fields:[...d.querySelectorAll('label>span')].map(s=>s.textContent),
      main:[...d.querySelectorAll('.shop-3mf-main>div')].map(x=>x.querySelector('dt').textContent+': '+x.querySelector('dd').textContent),head:d.querySelector('.shop-3mf-head').textContent,
      more:d.querySelector('.shop-3mf-more summary')?.textContent,buttons:[...d.querySelectorAll('button')].map(b=>b.textContent)};})()`);
    assert.ok(row.head.includes('Creality Print · 0.20mm Standard'), 'its project: ' + row.head);
    assert.deepEqual(row.main, ['Layer height: 0.2 mm', 'Filaments: PLA, PETG'], 'its main settings: ' + row.main);
    assert.equal(row.more, 'All 6 settings', 'every setting it holds, on demand');
    assert.ok(!/Not found|Looking/.test(row.text), 'nothing looked for on the network');
    assert.deepEqual(row.fields, ['Its IP address'], 'one field: its IP');
    // (16 Dec: a printer's bed, nozzle and G-code come only from its .3mf) Replace its .3mf beside Remove: a printer set up from a Creality Print
    // project gets its Cura project this way, with nothing else to set up again
    assert.deepEqual(row.buttons, ['Connect', 'Find on my network', 'Replace its .3mf', 'Remove printer'], 'Connect, Find on my network (a button of its own), Replace its .3mf, Remove');
    await page.shot('b9-printer-waiting');
    await closeSettings();
  }],
  ['B9 it comes online: its address and Connect: named K2 SE from its bed size, its heaters, its maker\'s page (no maker\'s material list); under 3D printing\'s Your machines', async () => {
    if (PRINTER.where !== '127.0.0.1/32') return;
    assert.ok(PRINTER.id, 'the printer of the test before');
    PRINTER.mock = spawn('python3', [MOCK, '--port', String(PRINTER.port)], { stdio: ['ignore', 'pipe', 'ignore'] });
    await new Promise((ok, no) => { PRINTER.mock.stdout.once('data', ok); PRINTER.mock.once('exit', no); });
    await open(TRAY); await method('printing');
    await press('#ws-manufacturing .mfg-makers h4:nth-of-type(2) .mfg-tool', 'Settings of your printers');
    await page.until(`document.querySelector('dialog.setp[open] details[data-focus="${PRINTER.id}"]')`, 'its row', 30000);
    await js(`document.querySelector('dialog.setp[open] details[data-focus="${PRINTER.id}"]').open=true`);
    await clickEl(`document.querySelector('dialog.setp[open] details[data-focus="${PRINTER.id}"] .mfg-connect input')`, 'its address');
    await type('127.0.0.1:' + PRINTER.port);
    await clickEl(byText(`dialog.setp[open] details[data-focus="${PRINTER.id}"] .mfg-connect button`, 'Connect'), 'Connect');
    await page.until(`/Connected · K2 SE · k2-mock · ready/.test(document.querySelector('dialog.setp[open] [data-shop=notice]')?.textContent||'')`, 'connected, named', 30000);
    const f = await js(`(()=>{const d=document.querySelector('dialog.setp[open] details[data-focus="${PRINTER.id}"]');return {summary:d.querySelector('summary').textContent,facts:d.querySelector('.mfg-facts').textContent,
      link:d.querySelector('.mfg-facts a')?.href,asks:!!d.querySelector('.mfg-connect')};})()`);
    assert.ok(f.summary.includes('K2 SE · 220 × 215 × 245 mm'), 'named from its bed size: ' + f.summary);
    for (const t of ['Connected now · K2 SE · k2-mock · Klipper v0.12.0-mock · ready', 'Build volume · 220 × 215 × 245 mm', 'Nozzle · 0.4 mm', 'Nozzle up to 300 °C · bed up to 100 °C'])
      assert.ok(f.facts.includes(t), 'what it reported and what its maker publishes: ' + t + ' in ' + f.facts);
    // (16 Dec: generic for any printer) a printer's materials are its own (Settings, its Materials), never its maker's list nor a brand's add-on
    assert.ok(!/Materials ·|CFS/.test(f.facts), 'no maker\'s material list among its facts: ' + f.facts);
    assert.ok(/^https:\/\/www\.creality\.com\//.test(f.link) && !f.asks, 'the maker\'s page; no address asked any more');
    await page.shot('b9-printer-connected');
    await closeSettings();
    await page.until(`/Connected/.test([...document.querySelectorAll('#ws-manufacturing .mfg-makers .mfg-printer')].find(r=>r.textContent.includes(${JSON.stringify(PRINTER.name)}))?.textContent||'')`, 'under Your machines, connected', 30000);
    await page.shot('b9-printers-panel');
  }],
  ['B9 Find on my network: a K2 answering on its own port (a mock K2), found and used with one click, with no address typed', async () => {
    if (PRINTER.where !== '127.0.0.1/32') return;
    const k2 = spawn('python3', [MOCK, '--k2'], { stdio: ['ignore', 'pipe', 'ignore'] });
    const up = await new Promise(ok => { k2.stdout.once('data', () => ok(true)); k2.once('exit', () => ok(false)); setTimeout(() => ok(false), 5000); });
    try {
      if (!up) { console.log('  port ' + K2_PORT + ' taken here: nothing to find'); return; }
      await open(TRAY); await method('printing');
      await press('#ws-manufacturing .mfg-makers h4:nth-of-type(2) .mfg-tool', 'Settings of your printers');
      await page.until(`document.querySelector('dialog.setp[open] details[data-focus=add]')`, 'Add a printer', 30000);
      const name = 'UX check K2 found ' + Date.now().toString(36);
      await addPrinter(name);
      await page.until(`document.querySelector('dialog.setp[open] .shop-printers details.shop-row[open] .mfg-connect')`, 'the new printer open, asking for its IP', 30000);
      await clickEl(byText('dialog.setp[open] .shop-printers details.shop-row[open] .mfg-connect button', 'Find on my network'), 'Find on my network');
      await page.until(`/k2-mock/.test(document.querySelector('dialog.setp[open] .shop-printers details.shop-row[open] .mfg-connect')?.textContent||'')`, 'found on 127.0.0.1', 45000);
      await clickEl(byText('dialog.setp[open] .shop-printers details.shop-row[open] .mfg-connect button', 'Use this one'), 'Use this one');
      await page.until(`/Connected · K2 SE · k2-mock · ready/.test(document.querySelector('dialog.setp[open] [data-shop=notice]')?.textContent||'')`, 'found and connected', 45000);
      const p = (await fetchJSON('/workshop/state')).printers.find(x => x.name === name);
      assert.ok(p && !p.waiting && p.url.endsWith('127.0.0.1:' + K2_PORT) && p.series === 'creality-k2', 'at the address found: ' + JSON.stringify(p && { url: p.url, series: p.series }));
      console.log('  found on 127.0.0.1/32 and connected: ' + name);
      await closeSettings();
    } finally { k2.kill(); }
  }],
  ['B9 clean up: the test printer removed, the mock printer stopped', async () => {
    PRINTER.mock?.kill();
    const st = await fetchJSON('/workshop/state');
    for (const p of st.printers.filter(x => /^UX check K2/.test(x.name) || /127\.0\.0\.1/.test(x.url || ""))) {
      const r = await js(`(async()=>{const t=(await (await fetch('/workshop/token')).json()).token;const r=await fetch('/workshop/remove',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':t},body:JSON.stringify({id:${JSON.stringify(p.id)},version:${p.version}})});return r.status;})()`);
      assert.equal(r, 200, 'removed ' + p.name);
    }
  }],
  // ---- B10 ---- (14 Dec) a Buy button for the components to buy: one page with everything needed, easy to go through
  ['B10 Buy in the dock\'s right quarter: nothing until a selection; the header\'s box selects them all, Buy: what is to buy on one page, by shop, each line its quantity, price and page; the list to copy, the order to record; one selected buys only it', async () => {
    await desk(); await open(BOARD, 'bom');
    await js(`window.BoardViewer.select('')`); await W(600);
    assert.ok(await js(`[...document.querySelector('#mfg-dock .mfg-printside').children].every(c=>c.hidden)`), 'nothing in the quarter before a selection');
    await press('#print-parts thead input.mfg-check-all', 'the header\'s box: all of them');
    await page.until(`window.BoardViewer.selection().length>20 && document.querySelector('#mfg-dock .mfg-printside .mps-buy')?.getClientRects().length`, 'all selected, Buy beside them', 20000);
    await press('#mfg-dock .mfg-printside .mps-buy', 'Buy');
    await page.until(`document.querySelector('dialog.mfg-buy[open] .buy-shop')`, 'its Buy page', 30000);
    const all = await js(`(()=>{const d=document.querySelector('dialog.mfg-buy[open]');return {shops:[...d.querySelectorAll('.buy-shop')].map(s=>({name:s.querySelector('h4').textContent,
      lines:[...s.querySelectorAll('.buy-lines tr')].map(t=>({qty:t.querySelector('.buy-qty').textContent,name:t.querySelector('strong').textContent,price:t.querySelector('.buy-price').textContent,
      open:!!t.querySelector('a.buy-open[target=_blank]')})),copy:[...s.querySelectorAll('.shop-tools button')].some(b=>b.textContent==='Copy the list'),
      record:[...s.querySelectorAll('summary')].some(x=>x.textContent==='Record the order')})),total:d.querySelector('.buy-total').textContent};})()`);
    const lines = all.shops.flatMap(s => s.lines);
    assert.ok(all.shops.length >= 2 && lines.length >= 5, 'shops and lines: ' + JSON.stringify(all).slice(0, 300));
    assert.ok(lines.every(l => /^×\d+$/.test(l.qty) && l.name && l.price), 'each line its quantity, name and price (— when none): ' + JSON.stringify(lines.slice(0, 3)));
    assert.ok(lines.some(l => l.open), 'a line\'s page opens in a new tab');
    assert.ok(all.shops.every(s => s.copy && s.record), 'each shop: Copy the list and Record the order');
    assert.ok(/€|EUR/.test(all.total), 'the total: ' + all.total);
    await page.shot('b10-buy-page-1440-light');
    await key('Escape'); await page.until(`!document.querySelector('dialog.mfg-buy[open]')`, 'closed', 10000);
    const id = await js(`(()=>{const b=[...document.querySelectorAll('#print-parts tr.mfg-row button[data-members]')].find(b=>/Purchased|Buy|buy/.test(b.closest('tr').textContent));return b?JSON.parse(b.dataset.members)[0]:null;})()`);
    if (id) {
      await js(`window.BoardViewer.select(${JSON.stringify(id)})`);
      await press('#mfg-dock .mfg-printside .mps-buy', 'Buy (one selected)');
      await page.until(`document.querySelector('dialog.mfg-buy[open] .buy-lines tr') || /Nothing to buy/.test(document.querySelector('dialog.mfg-buy[open]')?.textContent||'')`, 'its Buy page', 30000);
      const n = await js(`document.querySelectorAll('dialog.mfg-buy[open] .buy-lines tr').length`);
      assert.ok(n <= 1, 'only the one selected: ' + n);
      await key('Escape');
    }
  }],
];
const only = process.env.UX_ONLY ? new RegExp(process.env.UX_ONLY) : null;          // (UX_ONLY=<regex>: the tests whose name matches)
const failed = await runTests(page, only ? tests.filter(([name]) => only.test(name)) : tests);
await page.close();
process.exit(failed ? 1 : 0);
