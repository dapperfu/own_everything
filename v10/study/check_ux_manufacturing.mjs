// (11 Dec) Manufacturing as two panels: one list of components; in a method, its components above where they are made (the printers or the
// suppliers: pick, add, or ask the chat to add one); every setup in a pop-up, never another page; the same for every method. Real pointer input
// (CDP mouse events at the element boxes, typed keys); every test also asserts zero page exceptions.
//   node v10/study/check_ux_manufacturing.mjs <scratch-dashboard-url>
// M1 All components (12 Dec: the BOM merged into Manufacturing, as a table): ONE table, the bill of materials: every component, made or bought, once
//    (no second table of components).
// M2 Each method (3D printing, laser cutting, bending, CNC milling): its components once, in the same table.
// M3 A method is two stacked panels, each with its title row: the components on top (scrolling inside), where they are made below (the printers or
//    the suppliers: pick one, add one, ask the chat, which only writes into the chat's message box); the line between them drags; at 1440 x 900 both
//    title rows and first rows show without scrolling the page.
// M4 Nothing leaves the page: the printer setup (the workshop settings), a supplier, the rules, a part's print settings open in a dialog; the URL stays.
// M5 Any project (the board and the kart, tray and camera mount fixtures), light and dark, and a 390 px phone (the panels stack, no sideways scroll).
// M6 What worked keeps working: the X-ray per method, the BOM's delivery line and catalog shops, the print beds (a part's copies), a supplier quote.
// (13 Dec) a new layout: the left panel split, the manufacturing methods on top, below them an overview (the cost, the estimated delay, as little text
// as possible); the one list is the COMPONENTS dock's under the 3D view (M1, M2); a method is its list, its overview and the pop-up its overview line
// opens with its printers or suppliers (M3, M5: no two stacked panels, no line between them); the delivery destination is changed in Settings >
// Delivery, from the page's settings and from a method's pop-up (M6: no catalog shop list).
// (13 Dec, later) the overview's line moved under the chosen card: who makes the method (the suppliers or the machines), each with its settings, which
// open the pop-up (M1, M3, M5).
// (14 Dec: never two toggles for one setting) M4: the fabrication rules' line and dialog say nothing of CNC milling: its card's switch is the one
// place for it.
// The check WRITES to the scratch copy (a supplier picked and one added and removed, a printer added and removed, a part's copies changed and put
// back, the board's delivery postcode, a quote): run it against a scratch dashboard (ui_serve.sh), never :8765.
import assert from 'node:assert/strict';
import { CMD, FIXTURES, args, installReader, launch, readPixels, rgbDistance, runTests, sleep } from './ux_cdp.mjs';

const { base } = args('check_ux_manufacturing.mjs');
const BOARD = 'folding-board', KART = FIXTURES.kart, TRAY = FIXTURES.tray, CAM = FIXTURES.camera;
const page = await launch();
const { js, click, key, type, send } = page;
const W = ms => sleep(ms);
const pagePath = id => '/p/' + id + '/';          // (13 Dec: the board too, at its project path; '/' opens the Projects page)
const api = id => '/p/' + id + '/manufacturing/';
const fetchJSON = p => js(`fetch(${JSON.stringify(p)},{cache:'no-store'}).then(r=>r.json())`);
// a write with the project's token, as the page sends it
const post = (id, sub, body) => js(`(async()=>{const m=document.querySelector('meta[name=project-token]');
  const t=m && location.pathname==='/p/${id}/' ? m.content : (await (await fetch('/p/${id}/questions')).json()).token;
  const r=await fetch('${api(id)}${sub}',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':t},body:JSON.stringify(${JSON.stringify(body)})});return {status:r.status,body:await r.json()};})()`);
const desk = (w = 1440, h = 900) => send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: w < 700 }).then(() => W(900));
async function open(id, theme = 'light') {                            // a fresh load of the project page in Manufacturing
  await send('Page.navigate', { url: 'about:blank' }); await W(200);
  await page.goto(base + pagePath(id) + '#ws=manufacturing&theme=' + theme);
  await page.until(`document.querySelector('#method-tab-all') && document.querySelector('link[href$="workshop.css"]')?.sheet`, 'the methods and the workspace styles', 60000);
}
async function press(selector, what = selector) {                     // a real click at the element's centre (scrolled into view first)
  await js(`document.querySelector(${JSON.stringify(selector)})?.scrollIntoView({block:'nearest',inline:'nearest'})`);
  const b = await page.box(selector); assert.ok(b, what + ': on screen');
  await click(b.x, b.y);
}
const ready = `(()=>{const r=document.querySelector('#ws-manufacturing [data-shop=workspace]');return r && !r.inert && r.getAttribute('aria-busy')!=='true' && !/^Loading/.test(r.textContent.trim());})()`;
async function method(key) {                                          // a method chosen with a real click, its panels drawn
  await press('#method-tab-' + key, key);
  await page.until(`document.getElementById('manufacturing-panel').dataset.method===${JSON.stringify(key)} && ${ready} && document.querySelector('#print-parts')?.dataset.empty!=null`, 'the ' + key + ' panels', 60000);
  await W(700);
}
// the listed components (the one list: 12 Dec, a table; a BOM line holds all its instances) and every place in Manufacturing (its left panel and its
// COMPONENTS dock) a component's name is written outside it
const listed = () => js(`[...document.querySelectorAll('#print-parts button[data-members]')].flatMap(b=>JSON.parse(b.dataset.members))`);
const elsewhere = names => js(`(()=>{const names=new Set(${JSON.stringify(names)}),hits=[];
  for(const panel of [document.getElementById('ws-manufacturing'),document.getElementById('mfg-dock')]){
    for(const e of panel.querySelectorAll('*')){if(e.closest('#print-parts'))continue;const own=[...e.childNodes].filter(n=>n.nodeType===3).map(n=>n.textContent.trim()).join(' ').trim();
      if(own && names.has(own) && e.getClientRects().length)hits.push(e.tagName+':'+own);}
    for(const o of panel.querySelectorAll('option'))if(names.has(o.textContent.trim()))hits.push('OPTION:'+o.textContent.trim());}
  return hits;})()`);
// (13 Dec) a method's printers or suppliers: the pop-up its overview line's pencil opens (a real click), drawn. (13 Dec, later) it opens from a maker's
// settings, under the chosen method's card
const MAKER_TOOL = '#ws-manufacturing .mfg-makers .mfg-tool';
async function sheet() {
  if (!(await js(`!!document.querySelector('dialog.setp[open]')`))) {
    await page.until(`document.querySelector(${JSON.stringify(MAKER_TOOL)})`, 'who makes the method, with its settings', 30000);
    await press(MAKER_TOOL, 'a maker\'s settings under the chosen card');
  }
  // (14 Dec) 3D printing's printers are Settings > Workshop's own list, beside its slicer: no list of the project's is drawn there
  if (await js(`document.getElementById('manufacturing-panel')?.dataset.method==='printing'`)) {
    await page.until(`document.querySelector('dialog.setp[open] #shop-tab-printing[aria-selected=true]')`, 'Settings at Workshop, 3D printing', 30000);
  } else await page.until(`document.querySelector('dialog[open] .mfg-sheet [data-shop=made-head]') && !/Loading/.test(document.querySelector('dialog[open] .mfg-sheet .mfg-made').textContent)`, 'the suppliers in Settings', 30000);
  await W(400);
}
async function closeSheet() { if (await js(`!!document.querySelector('dialog.setp[open]')`)) { await key('Escape'); await page.until(`!document.querySelector('dialog.setp[open]')`, 'Settings closed', 20000); } }
const S = 'dialog[open] .mfg-sheet', D = 'dialog.mfg-dialog[open]:not(.mfg-sheet)';          // (the method's pop-up; a pop-up over it, or alone)
// the ids a method should list: those the 3D view shows (the kit and rear variant shown), from the server's own rows
const shown = ids => js(`(()=>{const vp=BoardViewer.viewpoint();return ${JSON.stringify(ids)}.filter(id=>{const p=BoardViewer.parts.find(q=>q.id===id);return p && !(p.kit && vp.kit && p.kit!==vp.kit) && !(p.rear && vp.rear && p.rear!==vp.rear);});})()`);
async function expectedIds(id, key) {
  const q = new URLSearchParams({ kit: 'mine', rear: 'frame' }), state = await fetchJSON(api(id) + 'state?' + q);
  const made = r => !!r.method || (!!r.process && !/^\s*(purchased|bought|buy\b|supplied|from (the )?(catalog|supplier|shop)|stock part|owner'?s|reused?\b|yours\b)/i.test(r.process));
  const sourced = async p => (await fetchJSON(api(id) + 'suppliers?' + q + '&process=' + p + '&currency=EUR&qty=1')).parts;
  if (key === 'printing') return state.rows.filter(r => r.additive || (r.prototype && r.selected)).map(r => r.id);          // (14 Dec: a 3D printed component is always listed; 'selected' is what is on the beds)
  if (key !== 'all') return id === BOARD ? (await sourced(key)).map(r => r.id) : state.rows.filter(r => r.method === key).map(r => r.id);
  // (12 Dec: the BOM merged into Manufacturing) All components: every component of the unit, made or bought (a reference object never is)
  return js(`BoardViewer.parts.filter(p=>p.role!=='reference' && !p.reviewSource).map(p=>p.id)`);
}
async function oneList(id, key) {                                     // M1/M2: the method's components, once, in the one list (a table); their names nowhere else
  const ids = await listed(), want = await shown([...new Set(await expectedIds(id, key))]);
  assert.equal(new Set(ids).size, ids.length, key + ': every component once in the list');
  assert.deepEqual([...ids].sort(), [...want].sort(), key + ': the list is the method\'s components (' + ids.length + ')');
  assert.deepEqual(await js(`[document.querySelectorAll('#mfg-dock table').length,document.querySelectorAll('#ws-manufacturing table').length]`), [ids.length ? 1 : 0, 0], key + ': one table of components, the dock\'s, no second one');
  const rows = await js(`document.querySelectorAll('#print-parts tr.mfg-row').length`);
  const names = await js(`[...document.querySelectorAll('#print-parts .mfg-name')].map(n=>n.textContent.trim())`);
  if (ids.length) assert.equal(names.length, rows, key + ': each row names its component (and its details under it)');
  assert.deepEqual(await elsewhere(names), [], key + ': no component written a second time in Manufacturing');
  assert.equal(await js(`document.getElementById('method-tab-${key}').dataset.count`), String(rows), key + ': its card counts the list');
  return ids;
}
// M3 (13 Dec): the dock's title row and its first row, the methods' cards and the overview's line on screen, the page itself not scrolled or scrollable
const layout = () => js(`(()=>{const r=s=>{const e=typeof s==='string'?document.querySelector(s):s;if(!e)return null;const b=e.getBoundingClientRect();return {top:b.top,bottom:b.bottom,left:b.left,right:b.right,h:b.height};};
  const vis=e=>{if(!e)return false;const b=e.getBoundingClientRect();if(b.height<4||b.bottom>innerHeight+0.5||b.top<0)return false;const x=document.elementFromPoint(b.left+Math.min(24,b.width/2),b.top+b.height/2);return !!x && (e.contains(x)||x.contains(e));};
  return {pageScroll:document.scrollingElement.scrollHeight-innerHeight,dock:r('#mfg-dock'),view:r('#view'),overview:r('#manufacturing-panel'),cards:r('#ws-manufacturing .mfg-cards'),
    heads:[vis(document.getElementById('print-summary')),vis(document.querySelector('#ws-manufacturing .mfg-makers h4'))],cardsShown:vis(document.querySelector('#ws-manufacturing .mfg-card[aria-selected=true]')),
    firstRow:vis(document.querySelector('#print-parts tbody tr.mfg-row')),line:[...document.querySelectorAll('#ws-manufacturing .mfg-makers h4')].map(h=>h.textContent).join(' · '),
    under:(n=>n?.matches('.mfg-switch')?n.nextElementSibling:n)(document.querySelector('#ws-manufacturing .mfg-card[aria-selected=true]')?.nextElementSibling)?.classList.contains('mfg-makers')};})()`);          // (14 Dec: under the card's row, its switch at its right)
const dialogOpen = () => js(`(()=>{const d=[...document.querySelectorAll('dialog.mfg-dialog[open]')].at(-1);return d?{title:d.querySelector('header h3').textContent,text:d.textContent}:null;})()`);
async function closeDialog() { const n = await js(`document.querySelectorAll('dialog.mfg-dialog[open]').length`); await key('Escape'); await page.until(`document.querySelectorAll('dialog.mfg-dialog[open]').length<${n}`, 'the dialog closed', 5000); }
// (11 Dec evening: every setting in a tab of the Settings pop-up) the workshop settings and the delivery: Settings' tabs
const WSET = 'dialog.setp[open] #set-panel-workshop';
async function closeSettings() { await key('Escape'); await page.until(`!document.querySelector('dialog.setp')`, 'Settings closed', 5000); }
const tests = [
  // ---- M1, M2 ----
  ['M1 All components (the BOM): one table of every component, made or bought, each once, no second table (the board, the kart, the camera mount)', async () => {
    await desk();
    for (const id of [BOARD, KART, CAM]) {
      await open(id); await method('all');
      await page.until(`document.querySelector('#print-parts table.mfg-table[aria-label="All components"]')`, 'the bill of materials', 90000);
      const ids = await oneList(id, 'all');
      const l = await js(`({line:!!document.querySelector('#ws-manufacturing .mfg-chosen,#ws-manufacturing .mfg-makers'),rows:document.querySelectorAll('#print-parts tr.mfg-row').length,
        how:[...document.querySelectorAll('#print-parts tr.mfg-row .mfg-how')].filter(e=>e.textContent.trim() && e.textContent!=='…').length,title:document.getElementById('print-title').textContent})`);
      assert.ok(!l.line, id + ': All components: no printer or supplier line in its overview');
      assert.equal(l.title, 'Components', id + ': the list is titled Components (13 Dec)');
      assert.equal(l.how, l.rows, id + ': each row says how it is made or had (its Source)');
      console.log('  ' + id + ': ' + ids.length + ' components in ' + l.rows + ' lines, listed once');
    }
    assert.ok(await js(`[...document.querySelectorAll('#print-parts tr.mfg-row .mfg-how')].some(e=>e.textContent==='Bought')`), 'the bought ones are in it (the camera mount has some)');
  }],
  ['M2 every method lists its components once (the board: 3D printing, laser cutting, bending, CNC milling; the tray: 3D printing)', async () => {
    await open(BOARD);
    for (const k of ['printing', 'laser', 'bend', 'cnc']) { await method(k); console.log('  board ' + k + ': ' + (await oneList(BOARD, k)).length); }
    await open(TRAY); await method('printing'); console.log('  tray printing: ' + (await oneList(TRAY, 'printing')).length);
  }],
  // ---- M3 ----
  ['M3 a method: its list in the COMPONENTS dock under the 3D view, who makes it under its card; at 1440 x 900 both show and the page does not scroll; its pop-up has the printers or suppliers', async () => {
    // (13 Dec) a method with printers or suppliers: its chosen one in one line, its change action the existing pop-up; the components in the dock
    // under the 3D view; later that day: who makes the method (the suppliers or the machines) under the method cards, at the top left
    await desk();
    for (const [id, k, word, title] of [[BOARD, 'printing', 'Suppliers · Your printers', 'Printers'], [BOARD, 'laser', 'Suppliers', 'Suppliers'], [BOARD, 'bend', 'Suppliers', 'Suppliers'], [TRAY, 'printing', 'Suppliers · Your printers', 'Printers']]) {
      await open(id); await method(k);
      await page.until(`document.querySelector(${JSON.stringify(MAKER_TOOL)})`, 'who makes it, with its settings', 30000);
      const l = await layout();
      assert.ok(l.line === word && l.under, k + ': who makes it, right under its card: ' + l.line);
      assert.deepEqual(l.heads, [true, true], id + ' ' + k + ': the dock\'s title row and who makes it on screen, not covered');
      assert.ok(l.firstRow && l.cardsShown, id + ' ' + k + ': the list\'s first row and the chosen card on screen');
      assert.ok(l.pageScroll <= 0, 'the page itself does not scroll (' + l.pageScroll + ')');
      assert.ok(Math.abs(l.dock.bottom - l.view.bottom) <= 1 && l.dock.top > l.view.top + 100, 'the dock at the 3D view\'s bottom');
      assert.ok(l.cards.bottom <= l.overview.top + 1, 'the methods above, the overview below');
      if (k !== 'printing') {          // (14 Dec: 3D printing's printers are Settings > Workshop's own list, beside the slicer: no list of the project's there)
        await sheet();
        assert.equal(await js(`document.querySelector('${S} [data-shop=made-head] h3').textContent`), title, k + ': its list\'s title row');
        await closeSheet();
      }
      console.log('  ' + id + ' ' + k + ': ' + l.line + ', the dock ' + Math.round(l.dock.h) + ' px');
    }
  }],
  ['M3 the pop-up: modal, its X, Esc and a click outside close it, the focus back on the settings that opened it', async () => {
    await open(BOARD); await method('laser');
    for (const how of ['its X', 'Esc', 'a click outside']) {
      await sheet();
      assert.ok(await js(`document.querySelector('${S}').closest('dialog').matches(':modal')`), 'modal');
      if (how === 'its X') await press('dialog.setp[open] .set-head [data-st=close]', 'its X');          // (13 Dec: Settings' X)
      else if (how === 'Esc') await key('Escape');
      else await click(6, page.height - 6);
      await page.until(`!document.querySelector('${S}') && document.activeElement===document.querySelector(${JSON.stringify(MAKER_TOOL)})`, 'closed by ' + how + ', the focus back on the settings', 20000);
    }
  }],
  // (11 Dec 22:10) by default the agent decides which suppliers to use: Agent decides with its pick and reason; a click on a supplier is I pick; Add
  // supplier is a chip and the start of a request on the chat's message, for the user to continue
  ['M3 suppliers: Agent decides by default (its pick and why), a click picks one (I pick, kept), Agent decides again; an added supplier is picked and removed', async () => {
    const q = '?kit=mine&rear=frame&process=laser&currency=EUR&qty=1';
    let d = await (async () => { await open(BOARD); return fetchJSON(api(BOARD) + 'suppliers' + q); })();
    if (d.choice.mode !== 'agent') await post(BOARD, 'supplier-choice', { process: 'laser', mode: 'agent', version: d.choice.version });
    await open(BOARD); await method('laser');
    d = await fetchJSON(api(BOARD) + 'suppliers' + q);
    await page.until(`document.querySelector('#ws-manufacturing .mfg-makers .is-chosen strong')?.textContent===${JSON.stringify(d.choice.name)}`, 'the agent\'s pick marked under the card', 20000);
    await sheet();
    const who = () => js(`(()=>{const l=document.querySelector('${S} .mfg-who');return l && {label:l.querySelector('small').textContent,name:l.querySelector('strong').textContent,
      why:l.querySelector('.mfg-why')?.textContent || '',pressed:[...l.querySelectorAll('.mfg-mode button')].map(b=>[b.textContent,b.getAttribute('aria-pressed')]),checked:document.querySelector('${S} .sourcing-list input[type=radio]:checked')?.value};})()`);
    let w = await who();
    assert.ok(w, 'the line that says who picks the supplier');
    assert.equal(w.label, 'Agent decides', 'Agent decides is the default');
    assert.deepEqual(w.pressed, [['Agent decides', 'true'], ['I pick', 'false']]);
    assert.ok(d.choice.provider && w.name === d.choice.name && w.checked === d.choice.provider, 'its pick is named and checked: ' + JSON.stringify(w));
    assert.ok(/delivers to DE/.test(w.why), 'with a one-line reason: ' + w.why);
    await page.shot('suppliers-agent-decides');
    const first = await js(`[...document.querySelectorAll('${S} .sourcing-list .mfg-choice')].map(r=>r.dataset.provider)`);
    assert.ok(first.length >= 2, 'suppliers listed: ' + first.join(', '));
    const target = await js(`document.querySelector('${S} .sourcing-list .mfg-choice:has(input:not(:checked))').dataset.provider`);
    await press(`${S} .sourcing-list [data-provider="${target}"] input[type=radio]`, 'the supplier\'s radio');
    await page.until(`fetch('${api(BOARD)}suppliers${q}').then(r=>r.json()).then(d=>d.choice.provider===${JSON.stringify(target)} && d.choice.mode==='owner')`, 'the pick saved as I pick', 15000);
    await open(BOARD); await method('laser');
    const picked = (await fetchJSON(api(BOARD) + 'suppliers' + q)).choice.name;
    await page.until(`document.querySelector('#ws-manufacturing .mfg-makers .is-chosen strong')?.textContent===${JSON.stringify(picked)}`, 'the owner\'s pick marked under the card', 20000);
    await sheet();
    w = await who();
    assert.equal(w.checked, target, 'still picked after a reload');
    assert.deepEqual([w.label, w.pressed[1]], ['Your pick', ['I pick', 'true']], 'I pick after a click on a supplier');
    await press(`${S} .mfg-mode [data-mode=agent]`, 'Agent decides');
    await page.until(`fetch('${api(BOARD)}suppliers${q}').then(r=>r.json()).then(d=>d.choice.mode==='agent')`, 'back to Agent decides', 15000);
    await page.until(`document.querySelector('${S} .mfg-mode [data-mode=agent]')?.getAttribute('aria-pressed')==='true'`, 'its button pressed', 15000);
    await closeSheet();
    // a supplier the agent added to the project (the way Add supplier ends): pick it, open it, remove it
    const name = 'UX check laser shop ' + Date.now().toString(36);
    d = await fetchJSON(api(BOARD) + 'suppliers' + q);
    assert.equal((await post(BOARD, 'supplier-own', { version: d.ownVersion || 0, add: { name, url: 'https://example.com/laser', processes: ['laser'], note: 'Added through the chat' } })).status, 200);
    await open(BOARD); await method('laser'); await sheet();
    const own = (await fetchJSON(api(BOARD) + 'suppliers' + q)).ownProviders.find(s => s.name === name);
    assert.ok(/Added by you/.test(await js(`document.querySelector('${S} .sourcing-list [data-provider="${own.id}"]').textContent`)), 'marked as added by you');
    await press(`${S} .sourcing-list [data-provider="${own.id}"] input[type=radio]`, 'its radio');
    await page.until(`fetch('${api(BOARD)}suppliers${q}').then(r=>r.json()).then(d=>d.choice.provider===${JSON.stringify(own.id)})`, 'the added supplier picked', 15000);
    await page.until(`document.querySelector('${S} .sourcing-list [data-provider="${own.id}"] input:checked')`, 'checked in the pop-up', 15000);
    await press(`${S} .sourcing-list [data-provider="${own.id}"] .mfg-tool`, 'its arrow');
    await page.until(`/Remove this supplier/.test(document.querySelector('${D}')?.textContent||'')`, 'its dialog', 5000);
    await js(`[...document.querySelectorAll('${D} button')].find(b=>b.textContent==='Remove this supplier').scrollIntoView({block:'nearest'})`);
    const rm = await js(`(()=>{const b=[...document.querySelectorAll('${D} button')].find(b=>b.textContent==='Remove this supplier').getBoundingClientRect();return [b.x+b.width/2,b.y+b.height/2];})()`);
    await click(rm[0], rm[1]);
    await page.until(`!document.querySelector('${D}') && !document.querySelector('.sourcing-list [data-provider="${own.id}"]')`, 'removed', 20000);
    assert.equal((await fetchJSON(api(BOARD) + 'suppliers' + q)).ownProviders.some(s => s.id === own.id), false, 'removed from the project');
    await closeSheet();
    d = await fetchJSON(api(BOARD) + 'suppliers' + q);
    await post(BOARD, 'supplier-choice', { process: 'laser', mode: 'agent', version: d.choice.version });
  }],
  ['M3 Add supplier puts an Add supplier chip and "I would like to add a supplier: " on the chat\'s message, opens no form and sends nothing', async () => {
    await open(BOARD); await method('laser'); await sheet();
    await js(`document.getElementById('cht').value=''`);
    const n = page.requests.length, href = await js('location.href');
    await press(`${S} [data-shop=made-head] .mfg-act[aria-label="Add a supplier"]`, 'Add');          // (13 Dec: its pop-up closes, the chat takes the message)
    await W(1500);
    const v = await js(`(()=>{const t=document.getElementById('cht'),c=[...document.querySelectorAll('.tchip')].filter(e=>e.getClientRects().length).map(e=>({text:e.textContent,tip:e.title}));
      return {value:t.value,focus:document.activeElement===t,caret:t.selectionStart,chips:c,dialog:!!document.querySelector('dialog[open]')};})()`);
    assert.equal(v.dialog, false, 'no form');
    assert.equal(v.value, 'I would like to add a supplier: ', 'the start of the request');
    assert.ok(v.focus && v.caret === v.value.length, 'the cursor after it, to keep writing');
    const chip = v.chips.find(c => /Add supplier/.test(c.text));
    assert.ok(chip && /Laser cutting/.test(chip.text) && /method laser/.test(chip.tip) && /delivery DE/.test(chip.tip), 'the Add supplier chip with the method and the delivery: ' + JSON.stringify(v.chips));
    await page.shot('suppliers-add-supplier-chip');
    assert.deepEqual(page.requests.slice(n).filter(r => r.method === 'POST').map(r => new URL(r.url).pathname), [], 'nothing was sent');
    assert.equal(await js('location.href'), href, 'the page never changed');
    const x = await js(`(()=>{const b=[...document.querySelectorAll('.tchip button')].find(b=>/Add supplier/.test(b.getAttribute('aria-label')||''));if(!b)return null;b.scrollIntoView({block:'nearest'});const r=b.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2];})()`);
    assert.ok(x, 'the chip can be removed');
    await click(x[0], x[1]);
    await page.until(`![...document.querySelectorAll('.tchip')].some(e=>/Add supplier/.test(e.textContent))`, 'the chip removed', 5000);
    await js(`document.getElementById('cht').value=''`);
  }],
  ['M3 one Add for suppliers: no separate Ask the chat; Add writes only the chip and "I would like to add a supplier: " (11 Dec)', async () => {
    await open(BOARD); await method('laser'); await sheet();
    assert.ok(await js(`!document.querySelector('[data-shop=made-head] .mfg-act[aria-label^="Ask the chat"]')`), 'no Ask the chat button');
    await js(`document.getElementById('cht').value=''`);
    await press(`${S} [data-shop=made-head] .mfg-act[aria-label="Add a supplier"]`, 'Add');
    await W(1200);
    assert.equal(await js(`document.getElementById('cht').value`), 'I would like to add a supplier: ', 'only the start of the request, nothing filled in');
    await js(`document.querySelectorAll('.tchip .x, .tchip [data-x], .tchip button').forEach(b=>b.click());document.getElementById('cht').value=''`);
  }],
  // (13 Dec) every setting is in Settings, at Workshop, a tab per manufacturing method; a printer is its name and its .3mf file. Your machines'
  // settings icon: Settings at Workshop, 3D printing's tab, over the page; Add a printer asks for two things only
  ['M4 Your printers\' settings icon opens Settings at Workshop over the page, at 3D printing\'s tab: Suppliers or Your printers, the slicer beside the printers (Add a printer: its name and its .3mf only); the URL never changes', async () => {
    await open(TRAY); await method('printing');
    const href = await js('location.href');
    await press('#ws-manufacturing .mfg-makers h4:nth-of-type(2) .mfg-tool', 'Settings of your printers');
    await page.until(`document.querySelector('${WSET} #shop-tab-printing[aria-selected=true]') && document.querySelector('${WSET} details[data-focus=add]')`, 'Settings at Workshop, 3D printing', 15000);
    const d = await js(`(()=>{const d=document.querySelector('dialog.setp[open]'),p=d.querySelector('#set-panel-workshop');return {tab:d.querySelector('.set-tabs [aria-selected="true"]').dataset.tab,
      tabs:[...p.querySelectorAll('.shop-tabs [role=tab]')].map(b=>b.textContent),parts:[...p.querySelectorAll('.shop-subtabs [role=tab]')].map(b=>b.textContent),
      heads:[...p.querySelectorAll('.shop-split>.shop-card .shop-head h2')].map(h=>h.textContent),plus:!!p.querySelector('.shop-tabrow>.shop-tab-add'),
      fields:[...p.querySelectorAll('details[data-focus=add] label>span')].map(s=>s.textContent),buttons:[...p.querySelectorAll('details[data-focus=add] button')].map(b=>b.textContent)};})()`);
    assert.equal(d.tab, 'workshop');
    assert.deepEqual(d.tabs.slice(0, 5), ['3D printing', 'Laser cutting', 'Bending', 'CNC milling', 'PCB'], 'a tab per method: ' + d.tabs);
    assert.ok(d.plus, 'a + beside the methods: a workshop process of the project\'s own');
    assert.deepEqual(d.parts, ['Suppliers', 'Your printers'], 'its two tabs: ' + d.parts);
    assert.deepEqual(d.heads, ['Slicer', 'Your printers'], 'the slicer beside the printers: ' + d.heads);
    assert.ok(!(await js(`/This project|Planning bed|Print beds|Turn off 3D printing/.test(document.getElementById('set-panel-workshop').textContent)`)), 'nothing of the project\'s own printing there');
    assert.ok(!(await js(`document.getElementById('set-panel-workshop').textContent.includes('Tools and machines')`)), 'no Tools and machines');
    assert.deepEqual(d.fields, ['Printer name', 'Slicer project (.3mf)'], 'Add a printer: its name and its .3mf');
    assert.deepEqual(d.buttons, ['Add printer'], 'and Add printer');
    await page.shot('m4-settings-workshop-printing');
    await closeSettings();
    assert.equal(await js('location.href'), href, 'the page never changed');
  }],
  ['M4 every setting opens in a dialog: the page\'s Settings at Workshop, a part\'s print settings, the fabrication rules, a supplier', async () => {
    await open(TRAY); await method('printing');
    const href = await js('location.href');
    await press('#psetb', 'the page\'s settings');
    await page.until(`!!document.querySelector('dialog.setp[open] .set-tabs [data-tab=workshop]')`, 'Settings with its tabs', 10000);
    await press('dialog.setp[open] .set-tabs [data-tab=workshop]', 'its Workshop tab');
    await page.until(`document.querySelector('${WSET}')?.textContent.includes('Your printers')`, 'the workshop settings in Settings', 15000);
    assert.equal(await js('location.href'), href, 'Settings > Workshop stays on the page');
    await closeSettings();          // (14 Dec: no Planning bed setting: the planning bed is the agent's, from the brief)
    await press('#print-parts tr.mfg-row .mfg-tool', 'a part\'s print settings');
    await page.until(`/^Print settings · /.test(document.querySelector('${D} header h3')?.textContent||'') && /Include on bed/.test(document.querySelector('${D}').textContent)`, 'the part\'s print settings in a dialog', 5000);
    await closeDialog();
    await open(KART); await method('laser'); await sheet();
    // (14 Dec: never two toggles for one setting) CNC milling is its card's switch only: no CNC words on the rules line, no CNC milling checkbox in the
    // rules dialog (its holes' checkbox stays)
    assert.ok(!/CNC|milling/i.test(await js(`document.querySelector('${S} .mfg-rules').textContent`)), 'no CNC on the rules line');
    await press(`${S} .mfg-rules .mfg-tool`, 'the fabrication rules\' edit');
    await page.until(`document.querySelector('${D} header h3')?.textContent==='Fabrication rules'`, 'the rules dialog', 5000);
    assert.deepEqual(await js(`[...document.querySelectorAll('${D} input[type=checkbox]')].map(i=>i.closest('label').textContent.trim())`), ['Ream, bore or grind holes'], 'its one checkbox: no CNC milling');
    await closeDialog(); await closeSheet();
    await open(BOARD); await method('laser'); await sheet();
    await press(`${S} .sourcing-list .mfg-choice .mfg-tool`, 'a supplier\'s arrow');
    await page.until(`/Design rules/.test(document.querySelector('${D}')?.textContent||'')`, 'the supplier\'s dialog', 5000);
    assert.ok(await js(`[...document.querySelectorAll('${D} a[href^="http"]')].every(a=>a.target==='_blank')`), 'its outside links open in another tab');
    await closeDialog(); await closeSheet();
    assert.equal(await js('location.pathname'), pagePath(BOARD), 'still the board\'s page');
  }],
  ['M4 no link in Manufacturing leads to another page of the dashboard (every method, the board and a project)', async () => {
    const pages = [];
    for (const id of [BOARD, TRAY]) {
      await open(id);
      for (const k of ['all', 'printing', 'laser', 'bend', 'cnc']) {
        await method(k);
        // (12 Dec, the BOM merged in: its engineering items and resolved records open over the page, a real link underneath: check_needs_inplace)
        // (13 Dec: the left panel, the COMPONENTS dock and a method's pop-up)
        if (k !== 'all') await sheet();
        const hrefs = await js(`[...document.querySelectorAll('#ws-manufacturing a[href],#mfg-dock a[href],dialog[open] .mfg-sheet a[href]')].filter(a=>!a.hasAttribute('download') && a.target!=='_blank' && !a.closest('#bom-status')).map(a=>a.href)`);
        await closeSheet();
        for (const h of hrefs) {
          const u = new URL(h); if (u.origin !== new URL(base).origin) { pages.push('outside, same tab: ' + h); continue; }
          const r = await js(`fetch(${JSON.stringify(u.pathname + u.search)},{redirect:'manual'}).then(r=>({t:r.type,ct:r.headers.get('content-type')||''}))`);
          if (r.t === 'opaqueredirect' || /text\/html/.test(r.ct)) pages.push(k + ': ' + u.pathname);
        }
      }
    }
    assert.deepEqual(pages, [], 'links that leave the page');
  }],
  // ---- M5 ----
  ['M5 every fixture: each method draws its list, its overview and its pop-up with no page error (the kart, the tray, the camera mount)', async () => {
    for (const id of [KART, TRAY, CAM]) {
      await open(id);
      for (const k of ['all', 'printing', 'laser', 'bend', 'cnc']) {
        await method(k);
        const l = await layout();
        if (k !== 'all') { assert.deepEqual(l.heads, [true, true], id + ' ' + k + ': the dock\'s title row and the overview\'s line'); assert.ok(l.pageScroll <= 0, 'no page scroll'); await sheet(); await closeSheet(); }
      }
      console.log('  ' + id + ': five methods drawn');
    }
  }],
  // (11 Dec 22:10) the dialog: Add a method's (Add supplier went to the chat)
  ['M5 dark: the cards, the overview, the dock, a method\'s pop-up and a dialog follow the dark theme', async () => {
    await open(BOARD, 'dark'); await method('laser'); await sheet();
    const c = await js(`(()=>{const lum=s=>{const m=s.match(/\\d+(\\.\\d+)?/g).map(Number);return (0.2126*m[0]+0.7152*m[1]+0.0722*m[2])/255;};const g=s=>getComputedStyle(document.querySelector(s));
      return {theme:document.documentElement.dataset.theme,body:lum(getComputedStyle(document.body).backgroundColor),head:lum(g('${S}').backgroundColor),dock:lum(g('#mfg-dock').backgroundColor),title:lum(g('${S} [data-shop=made-head] h3').color),
        name:lum(g('#print-parts .mfg-name').color),meta:lum(g('#print-parts .mfg-meta').color),choice:lum(g('${S} .sourcing-list .mfg-choice strong').color),who:lum(g('${S} .mfg-who strong').color),mode:lum(g('${S} .mfg-mode [aria-pressed=true]').backgroundColor),
        card:lum(g('#ws-manufacturing .mfg-card[aria-selected=true]').color),cost:lum(g('#ws-manufacturing .mfg-ov b').color),dockTitle:lum(g('#print-title').color)};})()`);
    assert.equal(c.theme, 'dark');
    assert.ok(c.body < 0.1 && c.head < 0.1 && c.dock < 0.1, 'dark backgrounds: ' + JSON.stringify(c));
    for (const k of ['title', 'name', 'meta', 'choice', 'who', 'mode', 'card', 'cost', 'dockTitle']) assert.ok(c[k] > 0.45, k + ' reads light on dark: ' + c[k].toFixed(2));
    await page.shot('m5-dark-sheet'); await closeSheet();
    await press('#ws-manufacturing .mfg-addmethod', 'Add a method');          // (11 Dec 22:10: Add supplier is a chat request now; a dialog with a field)
    await page.until(`document.querySelector('dialog.mfg-dialog[open]')`, 'the dialog', 5000);
    const d = await js(`(()=>{const lum=s=>{const m=s.match(/\\d+(\\.\\d+)?/g).map(Number);return (0.2126*m[0]+0.7152*m[1]+0.0722*m[2])/255;};const e=document.querySelector('dialog.mfg-dialog[open]'),i=e.querySelector('input');
      return {bg:lum(getComputedStyle(e).backgroundColor),fg:lum(getComputedStyle(e).color),input:lum(getComputedStyle(i).backgroundColor)};})()`);
    assert.ok(d.bg < 0.1 && d.fg > 0.6 && d.input < 0.1, 'the dialog is dark too: ' + JSON.stringify(d));
    await page.shot('m5-dark-dialog'); await closeDialog();
    await js(`localStorage.setItem('folding-board-theme','light')`);
  }],
  ['M5 a 390 px phone: the methods, the overview, then the components stack in the panel, no sideways scroll; a method\'s pop-up reachable (the board and the tray)', async () => {
    // (13 Dec: a phone (390 px) and narrow panels: the methods, the overview, then the components, stacked and readable; no sideways scroll)
    await desk(390, 844);
    for (const [id, k] of [[BOARD, 'printing'], [BOARD, 'laser'], [TRAY, 'printing'], [BOARD, 'all']]) {
      await open(id);
      if (await js(`document.body.dataset.pm!=='3d'`)) await press('#ptabs [data-pm="3d"]', 'the 3D tab');
      await method(k);
      const m = await js(`(()=>{const p=document.getElementById('tree'),top=s=>document.querySelector(s).getBoundingClientRect().top,
        over=[...p.querySelectorAll('*')].filter(e=>e.getClientRects().length && e.getBoundingClientRect().width && e.getBoundingClientRect().right>p.getBoundingClientRect().right+1 && !e.closest('.shop-scroll')).map(e=>e.tagName+'.'+e.className).slice(0,5);
        return {page:document.documentElement.scrollWidth-innerWidth,panel:p.scrollWidth-p.clientWidth,stacked:top('#ws-manufacturing .mfg-methods')<top('#manufacturing-panel') && top('#manufacturing-panel')<top('#mfg-dock'),over};})()`);
      assert.ok(m.page <= 0 && m.panel <= 1, id + ' ' + k + ': no sideways scroll ' + JSON.stringify(m));
      assert.deepEqual(m.over, [], 'nothing sticks out on the right');
      assert.ok(m.stacked, 'the methods, the overview, then the components');
      if (k !== 'all') {
        await page.until(`document.querySelector(${JSON.stringify(MAKER_TOOL)})`, 'who makes it', 30000);
        await js(`document.querySelector('#ws-manufacturing .mfg-makers').scrollIntoView({block:'nearest'})`);
        await sheet();
        // (14 Dec: 3D printing's are Settings > Workshop's own: its tabs on screen; another method's list, its title row on screen)
        if (k === 'printing') assert.ok(await js(`(()=>{const d=document.querySelector('dialog.setp[open]'),h=d.querySelector('.shop-subtabs').getBoundingClientRect();return h.top>=0 && h.bottom<=innerHeight && d.scrollWidth<=d.clientWidth+1;})()`), 'Settings at 3D printing, its tabs on screen, nothing sideways');
        else assert.ok(await js(`(()=>{const d=document.querySelector('${S}'),h=d.querySelector('[data-shop=made-head]').getBoundingClientRect();return h.top>=0 && h.bottom<=innerHeight && d.scrollWidth<=d.clientWidth+1;})()`), 'its pop-up\'s title row in view, nothing sideways');
        await closeSheet();
      }
    }
    await page.shot('m5-phone-laser');
    await desk();
  }],
  // ---- M6 ----
  ['M6 the X-ray per method: a method with no part shows the whole unit see-through, a method lights its parts', async () => {
    await open(TRAY); await installReader(page);
    await method('printing'); await W(800);
    const q = await js(`(()=>{const a=BoardViewer.anchor('tray'),s=a&&BoardViewer.toScreen(a);return s?[Math.round(s[0]),Math.round(s[1])]:null;})()`);
    assert.ok(q, 'the tray in view');
    const px = async () => { const r = await readPixels(page, { x: q[0], y: q[1], w: 1, h: 1 }); return r.at(r.x0, r.y0); };
    const lit = await px();
    assert.ok(lit[0] > 150 && lit[0] > lit[2] + 60, 'a printed part lit (orange): ' + lit);
    await method('cnc'); await W(800);
    const xr = await px();
    assert.ok(rgbDistance(lit, xr) >= 25, 'CNC (no part): the tray see-through, not lit: ' + xr);
    assert.equal(await js(`document.getElementById('method-tab-cnc').dataset.count`), '0', 'its card counts none');
    assert.ok(await js(`getComputedStyle(document.getElementById('print-parts'),'::before').content.includes('X-ray')`), 'the empty list says the whole unit is in X-ray');
  }],
  ['M6 a row of the one list selects its component as before (pressed, marked); its tool opens the dialog and leaves the selection', async () => {
    await open(TRAY); await method('printing');
    const id = (await listed())[1], row = `#print-parts button[data-part="${id}"]`;
    await press(row, 'the row');
    await page.until(`document.querySelector('${row}').getAttribute('aria-pressed')==='true' && document.querySelector('${row}').classList.contains('is-selected')`, 'the row pressed and marked', 5000);
    await press(`#print-parts tr.mfg-row:has(button[data-part="${id}"]) .mfg-tool`, 'its print settings');
    await page.until(`document.querySelector('dialog.mfg-dialog[open]')`, 'its dialog', 5000);
    await closeDialog();
    assert.equal(await js(`document.querySelector('${row}').getAttribute('aria-pressed')`), 'true', 'the tool left the selection as it was');
    assert.equal(await js(`document.querySelectorAll('#print-parts button.is-selected').length`), 1, 'one row marked');
    const b = await page.box(row); await click(b.x, b.y, { modifiers: CMD });          // (Cmd/Ctrl-click toggles a row, as in every list of the page)
    await page.until(`document.querySelector('${row}').getAttribute('aria-pressed')==='false'`, 'unpressed', 5000);
  }],
  ['M6 the delivery destination (13 Dec: no line in All components\' overview): a method\'s pop-up keeps its delivery line, its pencil opens Settings at Delivery', async () => {
    // (13 Dec: the overview is only the cost and the delay: the destination is a setting)
    await open(CAM); await method('all');
    // (the History line under the table, 'Resolved records', shares the delivery line's look: it is not a delivery line)
    assert.ok(await js(`!document.querySelector('#ws-manufacturing .shop-destination,#mfg-dock .shop-destination:not(.bom-review-line),.bom-catalogs')`), 'All components: no delivery line, no catalog shop list');
    await method('laser'); await sheet();
    await press(`${S} .shop-destination .ib`, 'its delivery line\'s pencil');
    await page.until(`document.querySelector('dialog.setp[open] #set-panel-delivery:not([hidden]) select')`, 'Settings at Delivery', 15000);
    await closeSettings(); await closeSheet();
  }],
  ['M6 the print beds: a part\'s copies changed in its dialog re-plan the beds; put back', async () => {
    await open(TRAY); await method('printing');          // (14 Dec: the beds are a printer's own page, check_ux_printer_page R3; here what plans them)
    const before = await fetchJSON(api(TRAY) + 'state');
    assert.ok(before.beds.length >= 1, 'the tray\'s parts planned on beds');
    const row = before.rows.find(r => r.id === 'slim-fc');
    await press('#print-parts tr.mfg-row:has(button[data-part="slim-fc"]) .mfg-tool', 'its print settings');
    await page.until(`/Include on bed/.test(document.querySelector('dialog.mfg-dialog[open]')?.textContent||'')`, 'the print settings', 5000);
    const copies = await js(`(()=>{const i=[...document.querySelectorAll('dialog.mfg-dialog[open] label')].find(l=>/^Copies/.test(l.textContent)).querySelector('input');i.select();i.scrollIntoView({block:'center'});const r=i.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2];})()`);
    await click(copies[0], copies[1], { count: 3 }); await type('2');
    const apply = await js(`(()=>{const b=[...document.querySelectorAll('dialog.mfg-dialog[open] button')].find(b=>b.textContent==='Apply');b.scrollIntoView({block:'center'});const r=b.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2];})()`);
    await click(apply[0], apply[1]);
    await page.until(`!document.querySelector('dialog.mfg-dialog[open]')`, 'applied and closed', 30000);
    const after = await fetchJSON(api(TRAY) + 'state');
    assert.equal(after.rows.find(r => r.id === 'slim-fc').qty, 2, 'two copies saved');
    await page.until(`document.querySelector('#print-parts tr.mfg-row:has(button[data-part="slim-fc"]) .mfg-qty')?.textContent==='2'`, 'the row says ×2 (20 Dec: its ×n, once)', 15000);
    const back = await post(TRAY, 'part', { version: after.partVersion, part: 'slim-fc', choice: { selected: row.selected, prototype: row.prototype, qty: row.qty, face: row.face, preset: row.preset, material: row.material || '' } });
    assert.equal(back.status, 200, 'put back: ' + JSON.stringify(back.body));
  }],
  ['M6 a supplier quote: a component\'s price tag, its quote recorded in the supplier\'s dialog, the price in the list', async () => {
    await open(BOARD); await method('laser');
    const q = '?kit=mine&rear=frame&process=laser&currency=EUR&qty=1';
    const dest = await fetchJSON(api(BOARD) + 'destination');
    if (!dest.destination.postcode) assert.equal((await post(BOARD, 'destination', { ...dest.destination, postcode: '10115', version: dest.version })).status, 200, 'a postcode for quotes');
    await open(BOARD); await method('laser');
    const part = (await listed())[0];
    await press(`#print-parts tr.mfg-row:has(button[data-part="${part}"]) .mfg-tool`, 'its Buy (its cart)');
    // (14 Dec: the cart opens its Buy page, not the suppliers' settings) the suppliers' prices for it: Compare suppliers there
    await page.until(`[...document.querySelectorAll('dialog.mfg-buy[open] button')].some(b=>b.textContent==='Compare suppliers')`, 'its Buy page', 20000);
    await press('dialog.mfg-buy[open] [data-buy=compare]', 'Compare suppliers');
    // (13 Dec: the component's prices in the suppliers' pop-up, which its tag opens)
    await page.until(`document.querySelector('${S} .mfg-priced') && document.querySelector('${S} .sourcing-list') && document.querySelector('#print-parts tr.mfg-row:has(button[data-part="${part}"]) .mfg-tool[aria-pressed=true]')`, 'the prices of that component', 30000);
    assert.ok(await js(`document.querySelectorAll('#print-parts [data-part]').length>1 && document.querySelectorAll('#print-parts [data-part]').length===Number(document.getElementById('method-tab-laser').dataset.count)`), 'the list stays whole');
    const shop = await js(`(()=>{const r=[...document.querySelectorAll('${S} .sourcing-list .mfg-choice')].find(r=>/eligible|Individuals/.test(r.textContent))||document.querySelector('${S} .sourcing-list .mfg-choice');return r.dataset.provider;})()`);
    await press(`${S} .sourcing-list [data-provider="${shop}"] .mfg-tool`, 'the supplier\'s arrow');
    await page.until(`[...document.querySelectorAll('${D} summary')].some(s=>s.textContent==='Record quote')`, 'the quote form in its dialog', 5000);
    await js(`(()=>{const d=[...document.querySelectorAll('${D} details')].find(d=>d.querySelector('summary').textContent==='Record quote');d.open=true;d.scrollIntoView({block:'start'});})()`);
    const fill = async (label, text) => {
      const at = await js(`(()=>{const l=[...document.querySelectorAll('${D} label')].find(l=>l.textContent.startsWith(${JSON.stringify(label)}));const i=l.querySelector('input');i.scrollIntoView({block:'center'});const r=i.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2];})()`);
      await click(at[0], at[1]); if (text != null) await type(text);
    };
    await fill('Total', '123.45'); await fill('Supplier quote reference', 'UX-CHECK-1');
    await js(`(()=>{const l=[...document.querySelectorAll('${D} label')].find(l=>l.textContent.startsWith('Valid through'));l.querySelector('input').value=new Date(Date.now()+20*864e5).toISOString().slice(0,10);})()`);
    const save = await js(`(()=>{const b=[...document.querySelectorAll('${D} button')].find(b=>b.textContent==='Save quote');b.scrollIntoView({block:'center'});const r=b.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2];})()`);
    await click(save[0], save[1]);
    await page.until(`!document.querySelector('${D}') && /EUR 123\\.45/.test(document.querySelector('${S} .sourcing-list [data-provider="${shop}"]')?.textContent||'')`, 'the quote in the supplier\'s row', 30000);
    await closeSheet();          // (the pop-up closed: back to all components, its tag let go)
    await page.until(`document.querySelector('#print-parts tr.mfg-row:has(button[data-part="${part}"]) .mfg-tool')?.getAttribute('aria-pressed')==='false' && ${ready}`, 'back to all components', 30000);
  }],
];
const only = process.env.UX_ONLY ? new RegExp(process.env.UX_ONLY) : null;          // (UX_ONLY=<regex>: the tests whose name matches)
const failed = await runTests(page, only ? tests.filter(([name]) => only.test(name)) : tests);
await page.close();
process.exit(failed ? 1 : 0);
