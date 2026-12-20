// (12 Dec) The BOM view merged into Manufacturing: a button at the top downloads the BOM as an Excel file (a tab per main section); the list is a
// table (what each thing costs, a traditional BOM's columns, with manufacturing) with subtotals by group (region, section of the unit or manufacturing
// method) and the whole unit's total, clear to experienced CAD and manufacturing users and easy for new ones. And: only the public kit will be
// published, so the kit choice shows only where a project defines more than one kit.
// Fixed on the way: the totals mixed EUR and USD (one currency, converted and labelled); the owned charger read 'Needed' (an owned item is In stock).
// Real pointer input (CDP mouse events at the element boxes); every test also asserts zero page exceptions.
//   node v10/study/check_ux_bom_table.mjs <scratch-dashboard-url>
// T1 No BOM workspace: the rail and the phone's select have none; #ws=bom (an old link) opens Manufacturing on All components, the bill of materials.
// T2 All components is one table with the BOM's columns (Component, Qty, Source, Unit, Total, Status): every component, made or bought, once (the
//    board, the camera mount, the kart); a header row per section with its subtotal; the foot 'Total · one unit' = the sum of the rows = the number
//    above the table; one currency, the delivery country's, the conversion said under the table.
// T3 The board: one currency (no '$' total), its unit total = its bought lines in EUR + its cut and bent parts' USD quote converted at the stated ECB
//    rate; the owned charger reads In stock; the kit choice (Personal, Public) shows the public kit's lines and back; a project shows no kit choice.
// T4 Group by Method and by Region: other groups and subtotals, the same total; the choice is kept after a reload.
// T5 Find and the status filter hide rows: each subtotal and the foot count the rows shown ('Total · shown'); cleared, the unit's total again.
// T6 A click anywhere on a row (its Total cell) chooses its parts, Cmd/Ctrl adds a row; right-click is the component menu; a bought part chosen shows
//    solid in the 3D view among the ghosts.
// T7 Excel at the top of Manufacturing (every tab): a plain link that downloads; the file is a workbook whose tabs are Summary, All components and one
//    per section, whose All components rows are the table's rows, and whose Summary total is the table's total.
// T8 A method tab: its components in the same table (one row per CAD instance, its chip, its tool), the method's Subtotal in the foot; the printers or
//    suppliers below as before.
// T9 Dark and a 390 px phone: the table reads light on dark; on the phone each row is a card, nothing sticks out, no sideways scroll.
// (12 Dec, the checker of lane MFG) T1 also: a one-route project (the tray) opens on All components from #ws=bom, and a hash change to it switches there.
// T2 also: one rule for nothing priced (the kart read 'No prices yet' above a foot of €0.00): a group, the foot and the number above the table read "—"
// ("No prices yet") when none of their rows costs anything and some are to price. T3 also: the expected total counts the quotes recorded for the chosen
// supplier (run order: check_ux_manufacturing records one); a row priced by another supplier's quote than its Source's says whose (PCBWay quote) and
// is counted as estimated; an order line bought in another line reads 'in line', never a price of 0. T4 also: back to Section without a reload.
// T10 The widths (the BOM was cards at 1280 and 1366 px): at 1280 x 800 a table under its header row (the status under each name), each cell under its
//    heading; at 1366 and 1440 a table with its Status column; at 1920 the six columns; the Component column 160 px or more everywhere, a method's too.
// T11 The page opened from a file (build8.py's one offline file): Manufacturing shows All components from the page's own rows, in euros at the ECB rates
//    written into the page, grouped and totalled; no Status column and no Excel file there (the page says to open the live project for them).
// (12 Dec, lane MFG2, the checker's findings on lane MFG)
// T12 Opening Manufacturing on All components draws no other list first (the board drew its 3D-printed parts, then All components 0.2 s later: a click
//    on the first list chose a part that was gone); back from another workspace the same table stays (it was drawn again, the same rows, a moment after
//    it showed: a click in that moment was lost), and a click on a row while the panel mounts again chooses that row's parts.
// T13 What main's BOM showed: a bought line lists every shop it has (the board: as many shop links as its order line has shops); a project's bought
//    part names its maker with the part number a link to the maker's page, and every component has its drawing files (PDF, STEP).
// T14 Dragging the panel's edge as far as it goes takes the room from the 3D view only: Activity and Chat keep their width (never under 280 px), the 3D
//    view keeps its minimum.
// T15 The header and the table stay in place when the status counts arrive (they moved 41 px down): measured from the unit's total (what needs the owner,
//    above it, fills in its own time).
// T16 '+ Add a method' says what it adds (not a bare '+'); no price basis says 'estimate · an estimate'; the Excel file of a project whose name holds
//    a '·' is named with one space between words.
// (13 Dec: Manufacturing's panel could not be made as narrow as the other tabs')
// T17 Dragged inwards as far as it goes (1440, 1280, 1100 px), Manufacturing's panel narrows as far as Design's, and there its table still shows with
//    nothing sticking out or cut off (Region's button read 'Re'), nothing scrolling sideways but the methods' row, and that row at least 150 px wide with
//    the chosen method's tab whole in it (it was 9 px beside Add and Excel). (The case reported was the live server not restarted after the merge: its
//    page build had no mfg-table.css, so the table had no narrow layout; check_page_sources.py checks that a server serves the pages of its own code.)
// (13 Dec) A simpler Manufacturing, split like the wiring's 3D view: the components in a dock under it, the configuration on the Design page only.
// So the table is the COMPONENTS dock's under the 3D view (T1, T2, T9, T10, T15, T17), Group by and Status are two dropdowns behind the sliders
// icon at the right of its title (T4, T5), the kit is the Design page's only (T3), Download is the icon at the far right of the title (T7, T16), and
// the left panel holds the methods' cards and the chosen method's overview; and new:
// T18 The dock: under the 3D view, a quarter of it by default, the board framed in what it leaves free; its edge and its title row drag it
//    up and down with the pointer; kept after a reload; all the way down its title line only; a double click on its edge resets it.
// T19 The sliders' menu: its two dropdowns, Group by (Section, Method, Region) and Status (All, Needed, In stock), change the list at once; Esc closes
//    it, the focus back on the sliders; no big buttons anywhere.
// T20 Download (a real click on the icon) downloads the workbook the Excel link did: Summary, All components and a tab per section.
// T21 The methods' cards: All components first, then each method, each with its icon and how many components its list holds; a click chooses one
//    (marked), the dock's title names it and its list is that method's.
// T22 The overview: what one unit costs is the table's total (for All components and for a method, and still the whole unit while Find hides rows);
//    the delivery line and what is still needed agree with the rows; no paragraph.
// (20 Dec) One calm line per component: its name, how many (×n), how it is had (an icon),
// its price where it has one (≈ an estimate), its status (a dot; its words on hover and for screen readers). Its spec or maker, who makes or sells it
// and from where (every shop of its line), what it costs and why, its files: under its name when its row is open (the one row chosen, or a click on
// a line with no part of its own). The headings are for screen readers only; no groups by default (Group by None, then Section, Method, Region with
// their subtotals behind the sliders icon); the total once, the overview's (the foot shows for the rows Find or the status filter shows, or under
// groups); the conversion said only when a price was converted; by name when there are no groups; the same line from a desk to a phone (its name
// whole on the first line there). So: T2 (one line per row, the details closed, no blocks, no foot), T3 and T13 (what an open row says), T4, T7, T11,
// T19, T20 (Group by None by default and put back), T5 and T22 (the foot for the rows shown), T8 (a method's foot), T9 (the phone's rows), T10 (the
// columns that show).
import assert from 'node:assert/strict';
import { inflateRawSync } from 'node:zlib';
import { mkdtemp, readFile, readdir, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { CMD, FIXTURES, args, launch, runTests, sleep } from './ux_cdp.mjs';

const { base, board } = args('check_ux_bom_table.mjs');
const BOARD = 'folding-board', CAM = FIXTURES.camera, KART = FIXTURES.kart, TRAY = FIXTURES.tray;
const page = await launch();
const { js, click, key, send } = page;
const W = ms => sleep(ms);
const pagePath = id => '/p/' + id + '/';          // (13 Dec: the board too, at its project path; '/' opens the Projects page)
const fetchJSON = p => js(`fetch(${JSON.stringify(p)},{cache:'no-store'}).then(r=>r.json())`);
const desk = (w = 1440, h = 900) => send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: w < 700 }).then(() => W(800));
const BOM = `document.querySelector('#mfg-dock #print-parts table.mfg-table') && document.getElementById('manufacturing-panel').dataset.method==='all' && document.querySelector('#ws-manufacturing .mfg-ov [data-k=cost]') && document.querySelectorAll('#print-parts .pg-chip').length===document.querySelectorAll('#print-parts tr.mfg-row').length`;
async function open(id, hash = 'ws=manufacturing', theme = 'light') {          // a fresh load, Manufacturing on All components, its table, statuses and overview drawn
  await send('Page.navigate', { url: 'about:blank' }); await W(200);
  await page.goto(base + pagePath(id) + '#' + hash + '&theme=' + theme);
  await page.until(`document.querySelector('#method-tab-all')`, 'the methods', 60000);
  if (!(await js(`document.getElementById('manufacturing-panel').dataset.method==='all'`))) await press('#method-tab-all', 'All components');
  await page.until(BOM, 'the bill of materials', 90000);
  await W(800);
}
// (13 Dec) the sliders' menu: opened with a real click on its icon, a dropdown set (as the checks set a select) and the menu closed again
async function viewSet(which, value) {
  if (await js(`document.getElementById('mfg-viewmenu').hidden`)) await press('#mfg-view', 'the sliders');
  await page.until(`!document.getElementById('mfg-viewmenu').hidden`, 'the sliders\' menu', 5000);
  await js(`(()=>{const s=document.getElementById(${JSON.stringify(which === 'group' ? 'mfg-group' : 'mfg-status')});s.value=${JSON.stringify(value)};s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
  await W(500);
  await key('Escape'); await page.until(`document.getElementById('mfg-viewmenu').hidden`, 'the menu closed', 5000);
}
const grouped = () => js(`document.getElementById('mfg-group').value`);
async function press(selector, what = selector) {
  await js(`document.querySelector(${JSON.stringify(selector)})?.scrollIntoView({block:'nearest',inline:'nearest'})`);
  const b = await page.box(selector); assert.ok(b, what + ': on screen');
  await click(b.x, b.y);
}
const table = () => js(`(()=>{const rows=[...document.querySelectorAll('#print-parts tr.mfg-row')],num=s=>{const v=parseFloat(String(s).replace(/[^0-9.\\-]/g,''));return isNaN(v)?null:v;};
  return {heads:[...document.querySelectorAll('#print-parts thead th')].map(t=>t.textContent).filter(Boolean),
    rows:rows.map(r=>({key:r.dataset.key,ids:JSON.parse(r.querySelector('button[data-members]')?.dataset.members||'[]'),name:r.querySelector('.mfg-name')?.textContent,
      total:r.dataset.total==null?null:+r.dataset.total,shown:!r.hidden && !r.classList.contains('pg-out'),how:r.querySelector('.mfg-how')?.textContent,chip:r.querySelector('.pg-chip')?.textContent,
      cells:[...r.children].map(c=>c.textContent.replace(/\\s+/g,' ').trim())})),
    groups:[...document.querySelectorAll('#print-parts tbody')].filter(b=>!b.hidden && b.querySelector('.mfg-grouprow')).map(b=>({name:b.querySelector('.mfg-gname')?.textContent,sub:num(b.querySelector('.mfg-grouprow .mfg-sub')?.textContent),
      subText:b.querySelector('.mfg-grouprow .mfg-sub')?.textContent,priced:[...b.querySelectorAll('tr.mfg-row')].some(r=>!r.hidden && !r.classList.contains('pg-out') && r.dataset.priced==='1'),
      rows:[...b.querySelectorAll('tr.mfg-row')].filter(r=>!r.hidden && !r.classList.contains('pg-out')).map(r=>r.dataset.total==null?0:+r.dataset.total),
      toPrice:[...b.querySelectorAll('tr.mfg-row')].filter(r=>!r.hidden && !r.classList.contains('pg-out') && r.dataset.priced!=='1').length})),
    footText:document.querySelector('#print-parts tfoot .mfg-sub')?.textContent,estimated:[...document.querySelectorAll('#print-parts tr.mfg-row[data-estimate]')].filter(r=>r.dataset.total!=null).length,
    foot:document.querySelector('#print-parts tfoot .mfg-gname')?.textContent,footSum:num(document.querySelector('#print-parts tfoot .mfg-sub')?.textContent),
    footShown:!!document.querySelector('#print-parts tfoot')?.getClientRects().length,blocks:document.querySelectorAll('#print-parts .mfg-grouprow').length,
    rowSum:rows.filter(r=>!r.hidden && !r.classList.contains('pg-out')).reduce((s,r)=>s+(+r.dataset.total||0),0),
    big:num(document.querySelector('#ws-manufacturing .mfg-ov [data-k=cost] b')?.textContent),bigText:document.querySelector('#ws-manufacturing .mfg-ov [data-k=cost] b')?.textContent,note:document.querySelector('#print-parts .mfg-cur')?.textContent,
    currency:document.getElementById('print-parts').dataset.currency,count:document.querySelector('#ws-manufacturing .mfg-card[aria-selected=true]')?.dataset.count};})()`);
const near = (a, b, what) => assert.ok(Math.abs(a - b) <= 0.011, what + ': ' + a + ' vs ' + b);
// a zip read the plain way (the central directory, then each entry), so the check needs nothing installed
function unzip(buf) {
  let end = buf.length - 22; while (end >= 0 && buf.readUInt32LE(end) !== 0x06054b50) end--;
  const count = buf.readUInt16LE(end + 10), out = {}; let at = buf.readUInt32LE(end + 16);
  for (let i = 0; i < count; i++) {
    const method = buf.readUInt16LE(at + 10), size = buf.readUInt32LE(at + 20), nameLen = buf.readUInt16LE(at + 28), extra = buf.readUInt16LE(at + 30), comment = buf.readUInt16LE(at + 32);
    const local = buf.readUInt32LE(at + 42), name = buf.toString('utf8', at + 46, at + 46 + nameLen);
    const start = local + 30 + buf.readUInt16LE(local + 26) + buf.readUInt16LE(local + 28), data = buf.subarray(start, start + size);
    out[name] = (method === 8 ? inflateRawSync(data) : data).toString('utf8');
    at += 46 + nameLen + extra + comment;
  }
  return out;
}
const unescape = s => s.replace(/&lt;/g, '<').replace(/&gt;/g, '>').replace(/&quot;/g, '"').replace(/&apos;/g, "'").replace(/&amp;/g, '&');
function sheetCells(xml, strings) {
  const out = {};
  for (const m of xml.matchAll(/<c ([^>]*?)(?:\/>|>(.*?)<\/c>)/gs)) {
    const [, attrs, body = ''] = m, ref = / r="([A-Z]+\d+)"/.exec(' ' + attrs)?.[1], t = / t="(\w+)"/.exec(' ' + attrs)?.[1], v = /<v>(.*?)<\/v>/s.exec(body)?.[1];
    out[ref] = t === 's' ? strings[+v] : t === 'str' ? unescape(v || '') : v == null ? null : +v;
  }
  return out;
}

const tests = [
  ['T1 no BOM workspace: none in the rail or the phone\'s select; #ws=bom (an old link) opens Manufacturing on All components', async () => {
    await desk();
    await send('Page.navigate', { url: 'about:blank' }); await W(200);
    await page.goto(board + '#ws=bom');
    await page.until(`BoardViewer.ws()==='manufacturing' && document.querySelector('#method-tab-all')`, 'Manufacturing from #ws=bom', 60000);
    const t = await js(`({rail:[...document.querySelectorAll('#rail [data-ws]')].map(b=>b.dataset.ws),pick:[...document.querySelectorAll('#as-mobile option')].map(o=>o.value),
      tab:document.querySelector('[data-shop=methods] [aria-selected=true]')?.textContent})`);
    assert.ok(!t.rail.includes('bom') && !t.pick.includes('bom'), 'no BOM workspace: ' + JSON.stringify(t));
    await page.until(BOM, 'the bill of materials', 90000);
    // (13 Dec) the dock's title for All components: COMPONENTS, no method's name
    assert.equal(await js(`document.getElementById('print-title').textContent`), 'Components');
    // (12 Dec, the checker: a one-route project landed on its route, 3D printing) the tray: #ws=bom opens All components; Manufacturing opened on its
    // route, a hash change to #ws=bom switches to All components
    await send('Page.navigate', { url: 'about:blank' }); await W(200);
    await page.goto(base + pagePath(TRAY) + '#ws=bom');
    await page.until(`BoardViewer.ws()==='manufacturing' && document.querySelector('#method-tab-all')`, 'the tray\'s Manufacturing from #ws=bom', 60000);
    await page.until(BOM, 'the tray\'s bill of materials', 90000);
    assert.equal(await js(`document.querySelector('[data-shop=methods] [aria-selected=true]')?.id`), 'method-tab-all', 'the tray opens on All components');
    await send('Page.navigate', { url: 'about:blank' }); await W(200);
    await page.goto(base + pagePath(TRAY) + '#ws=manufacturing');
    await page.until(`document.querySelector('[data-shop=methods] [aria-selected=true]') && document.getElementById('manufacturing-panel').dataset.method!=='all'`, 'the tray on its one route', 60000);
    await js(`location.hash='ws=bom'`);
    await page.until(`document.getElementById('manufacturing-panel').dataset.method==='all' && ${BOM}`, 'a hash change to #ws=bom: All components', 60000);
  }],
  ['T2 All components is one calm list: a line per component (its name, ×n, an icon, its price, a dot), every component once, by name, no blocks; the total once, the overview\'s', async () => {
    await desk();
    for (const id of [BOARD, CAM, KART]) {
      await open(id);
      if (await grouped() !== 'none') await viewSet('group', 'none');
      const t = await table();
      assert.deepEqual(t.heads, ['Component', 'Qty', 'Source', 'Unit', 'Total', 'Status'], id + ': the columns (their headings for screen readers)');
      // (13 Dec: the components in the split screen) one table, the dock's; none on the left
      assert.deepEqual(await js(`[document.querySelectorAll('#mfg-dock table').length,document.querySelectorAll('#ws-manufacturing table').length]`), [1, 0], id + ': one table, in the COMPONENTS dock');
      const ids = t.rows.flatMap(r => r.ids);
      assert.equal(new Set(ids).size, ids.length, id + ': every component once');
      const want = await js(`(()=>{const vp=BoardViewer.viewpoint();return BoardViewer.parts.filter(p=>p.role!=='reference' && !p.reviewSource && !(p.kit && vp.kit && p.kit!==vp.kit) && !(p.rear && vp.rear && p.rear!==vp.rear)).map(p=>p.id);})()`);
      assert.deepEqual([...ids].sort(), [...want].sort(), id + ': the rows hold every component shown, made or bought (' + ids.length + ')');
      assert.equal(t.count, String(t.rows.length), id + ': All components\' card counts the rows');
      // (20 Dec) no blocks: no group rows, the rows by name; no foot under the list: the total is the overview's, once
      assert.equal(t.blocks, 0, id + ': no blocks');
      assert.equal(t.footShown, false, id + ': no foot under the list');
      const names = t.rows.map(r => r.name), byName = new Intl.Collator('en', { numeric: true, sensitivity: 'base' });
      assert.deepEqual(names, [...names].sort((a, b) => byName.compare(a || '', b || '')), id + ': the rows by name');
      const nothing = (rows, toPrice) => !rows.some(v => v > 0) && (toPrice > 0 || !rows.length);          // (the page's one rule: mfg-table.js, bom_xlsx.py)
      const toPrice = await js(`[...document.querySelectorAll('#print-parts tr.mfg-row')].filter(r=>r.dataset.priced!=='1').length`);
      if (nothing(t.rows.map(r => r.total || 0), toPrice)) assert.equal(t.bigText, 'No prices yet', id + ': nothing priced: the overview\'s cost says so');
      else { assert.notEqual(t.bigText, 'No prices yet', id + ': priced lines: their total in the overview'); near(t.big, t.rowSum, id + ': the overview\'s cost is the rows\''); }
      // a calm line: the headings for screen readers only; each closed row one line, nothing open before a row is chosen; beside the name only
      // numbers and an icon (×n, its price where it has one) and the status's dot (its words hidden)
      const look = await js(`(()=>{const rows=[...document.querySelectorAll('#print-parts tr.mfg-row')].filter(r=>!r.hidden).slice(0,80),thin=e=>e.getBoundingClientRect().width<=1;
        return {heads:[...document.querySelectorAll('#print-parts thead th .mfg-vh')].length===6 && [...document.querySelectorAll('#print-parts thead th .mfg-vh')].every(thin),
          tall:rows.filter(r=>r.getBoundingClientRect().height>40).map(r=>r.querySelector('.mfg-name').textContent).slice(0,3),
          open:rows.filter(r=>r.querySelector('.mfg-more')?.getClientRects().length).length,
          words:rows.map(r=>[r.querySelector('.mfg-qty').innerText,r.querySelector('.mfg-total').innerText].join(' ')).filter(s=>/[A-Za-z]{2,}/.test(s.replace(/\\b[A-Z]{3}\\b/,''))).slice(0,3),
          how:rows.every(r=>r.querySelector('.mfg-src svg') && thin(r.querySelector('.mfg-src .mfg-vh'))),
          dots:rows.filter(r=>r.querySelector('.pg-chip')).every(r=>parseFloat(getComputedStyle(r.querySelector('.pg-chip')).fontSize)===0)};})()`);
      assert.ok(look.heads, id + ': the headings for screen readers only');
      assert.deepEqual(look.tall, [], id + ': each closed row one line');
      assert.equal(look.open, 0, id + ': nothing open before a row is chosen');
      assert.deepEqual(look.words, [], id + ': beside the names, numbers only');
      assert.ok(look.how, id + ': how each is had, an icon (its words for screen readers)');
      assert.ok(look.dots, id + ': each status a dot (its words on hover and for screen readers)');
      assert.ok(!t.note || /^Prices in [A-Z]{3}\. .* converted at /.test(t.note), id + ': the conversion said only when a price was converted: ' + t.note);
      const bought = t.rows.filter(r => r.how === 'Bought').length;
      if (id === CAM) assert.ok(bought >= 5, 'the camera mount\'s bought parts are in the table: ' + bought);
      console.log('  ' + id + ': ' + t.rows.length + ' lines, ' + t.bigText + ' (' + bought + ' bought)');
      await page.shot('t2-' + id);
      const plan = `[...document.querySelectorAll('#print-parts .mfg-files button')].find(b=>/^(Cut plan|Cut list)$/.test(b.textContent))`;
      if (await js(`!!(${plan})`)) {          // (a sheet's cutting diagrams open from its row in Materials to buy: the panel keeps one list; 20 Dec: its row open)
        await js(`(${plan}).id='uxplan';(${plan}).closest('tr').querySelector('.mfg-qty').id='uxplanrow'`); await press('#uxplanrow', 'its row');
        await page.until(`document.getElementById('uxplan').getClientRects().length`, 'its row open, its cut plan in it', 10000);
        await press('#uxplan', 'the cut plan');
        await page.until(`document.querySelector('dialog.mfg-dialog[open] :is(svg,p)')`, 'the cut plan in a pop-up', 15000);
        assert.ok(await js(`document.querySelector('dialog.mfg-dialog[open]').matches(':modal')`), 'modal');
        await key('Escape'); await page.until(`!document.querySelector('dialog.mfg-dialog[open]') && document.activeElement?.id==='uxplan'`, 'closed, the focus back on its button', 15000);
        console.log('  ' + id + ': its cut plan opens over the page');
      }
    }
  }],
  ['T3 the board: one currency, its total = bought (EUR) + quoted cut parts (USD at the stated rate); the owned charger is In stock; the kit choice', async () => {
    await open(BOARD);
    // (the server's data as the page read it: the same kit, rear plates and revision, so a quote recorded on this revision is in it)
    const asked = [...page.requests].reverse().find(r => /\/p\/folding-board\/manufacturing\/bom-data\?/.test(r.url))?.url;
    assert.ok(asked, 'the page read its BOM data');
    const t = await table(), d = await fetchJSON(new URL(asked).pathname + new URL(asked).search);
    assert.equal(t.currency, 'EUR', 'Germany: euros');
    assert.ok(!/\$/.test(t.bigText) && !t.rows.some(r => /\$/.test(r.cells[4])), 'no dollar total');
    assert.ok(t.note.includes('USD converted at 1 EUR = ' + d.rates.perEUR.USD + ' USD') && t.note.includes('ECB'), 'the conversion said: ' + t.note);
    // (12 Dec, the checker: a quote recorded for the chosen supplier, by check_ux_manufacturing's M6 or the owner, prices its row: counted here too)
    const quotes = d.quotes || {}, quoted = t.rows.filter(r => r.ids.some(id => quotes[id]));
    const quotedEUR = quoted.reduce((s, r) => { const q = r.ids.map(id => quotes[id]).find(Boolean); return s + q.amount * r.ids.length * d.rates.perEUR.EUR / d.rates.perEUR[q.currency]; }, 0);
    const R = await js(`((skip)=>{const R=BOARD.review,pi=R.pi,vp=BoardViewer.viewpoint(),shown=new Set(BoardViewer.parts.filter(p=>!(p.kit&&p.kit!==vp.kit)&&!(p.rear&&p.rear!==vp.rear)).map(p=>p.id));
      const made=new Set(),lines=new Set();for(const [id,e] of Object.entries(pi)){if(!shown.has(id))continue;if(e.m)made.add(e.m);else if(e.l!==undefined)lines.add(e.l);}
      const usd=[...made].reduce((s,m)=>s+(R.made[m].usd1||0)*[...shown].filter(id=>pi[id]?.m===m && !skip.includes(id)).length/(R.made[m].qty||1),0);
      const free=R.lines.filter((l,i)=>l.qty>0 && !Object.values(pi).some(e=>e.l===i)).reduce((s,l)=>s+(+l.cost||0),0);
      return {usd,eur:[...lines].reduce((s,i)=>s+(+R.lines[i].cost||0),0)+free};})(${JSON.stringify(quoted.flatMap(r => r.ids))})`);
    near(t.big, R.eur + R.usd / d.rates.perEUR.USD + quotedEUR, 'the unit total: €' + R.eur.toFixed(2) + ' bought + $' + R.usd.toFixed(2) + ' made at ' + d.rates.perEUR.USD +
      (quoted.length ? ' + €' + quotedEUR.toFixed(2) + ' quoted (' + quoted.length + ' rows)' : ''));
    // a row priced by PCBWay's quote while its Source names another supplier says so, and counts as estimated above the table
    const other = await js(`[...document.querySelectorAll('#print-parts tr.mfg-row')].filter(r=>/^PCBWay quote/.test(r.querySelector('.mfg-total')?.title||'') && !/pcbway/i.test(r.querySelector('.mfg-vendor')?.textContent||'pcbway'))
      .map(r=>({name:r.querySelector('.mfg-name').textContent,from:r.querySelector('.mfg-from')?.textContent,est:r.dataset.estimate}))`);
    assert.ok(other.length > 0 && other.every(r => r.from === 'PCBWay quote' && r.est === '1'), 'rows priced by PCBWay\'s quote under another supplier say so: ' + JSON.stringify(other.slice(0, 3)));
    assert.ok(t.estimated > 0, 'those rows are marked as estimated (' + t.estimated + ')');          // (13 Dec: no count line above the table: the least text possible)
    // (20 Dec) on its line its price with ≈; open, whose quote it is
    const est = await js(`(()=>{const r=[...document.querySelectorAll('#print-parts tr.mfg-row')].find(r=>r.querySelector('.mfg-from') && r.querySelector('button[data-members]'));r.scrollIntoView({block:'center'});
      r.querySelector('.mfg-qty').id='uxestrow';return {mark:getComputedStyle(r.querySelector('.mfg-total'),'::before').content,name:r.querySelector('.mfg-name').textContent};})()`);
    assert.ok(/≈/.test(est.mark), 'an estimate\'s price reads ≈: ' + JSON.stringify(est));
    await press('#uxestrow', est.name);
    await page.until(`document.querySelector('#print-parts tr.mfg-row.is-open .mfg-from')?.getClientRects().length`, 'its row open: whose quote it is', 10000);
    await key('Escape');
    const inLine = await js(`[...document.querySelectorAll('#print-parts tr.mfg-row')].filter(r=>/^IN LINE\\b/.test(r.querySelector('.mfg-meta')?.textContent||'')).map(r=>[r.querySelector('.mfg-total').textContent,r.querySelector('.mfg-more .mfg-word')?.textContent].join('|'))`);
    assert.ok(inLine.length > 0 && inLine.every(x => x === '|in line'), 'an order line bought in another line: no price of 0.00 on its line, "in line" when open: ' + JSON.stringify(inLine));
    console.log('  the board: ' + t.bigText + ' = €' + R.eur.toFixed(2) + ' bought + $' + R.usd.toFixed(2) + ' made at ' + d.rates.perEUR.USD + (quoted.length ? ' + €' + quotedEUR.toFixed(2) + ' quoted (' + quoted.length + ' rows)' : '') +
      '; ' + other.length + ' rows priced by PCBWay under another supplier, ' + t.estimated + ' estimated; ' + inLine.length + ' in line');
    const charger = t.rows.find(r => r.name === 'Personal battery charger (10S)');
    assert.ok(charger && charger.chip === 'In stock' && charger.how === 'Owned', 'the owned charger: ' + JSON.stringify(charger));
    // (13 Dec: configuration only on the Design page, every other page follows it) no kit switch in Manufacturing; the kit chosen on the Design page
    // is the one Manufacturing lists
    assert.ok(await js(`!document.querySelector('#ws-manufacturing [data-kit],#mfg-dock [data-kit],#mfg-viewmenu [data-kit],.mfg-kit')`), 'no kit switch in Manufacturing');
    const designKit = async v => {          // (the Design page's Configurations: KIT, with real clicks)
      await js(`BoardViewer.setWs('design')`); await W(600);
      if (await js(`document.getElementById('kcb').hidden`)) await press('#kin .kh[data-ks=c]', 'Configurations');
      await press(`#kit [data-v=${v}]`, 'the Design page\'s kit: ' + v);
      await js(`BoardViewer.setWs('manufacturing')`);
    };
    await designKit('public');
    await page.until(`BoardViewer.viewpoint().kit==='public' && ${BOM} && /NPB-240-48TB/.test(document.getElementById('print-parts').textContent)`, 'the public kit\'s lines', 90000);
    assert.ok(!(await js(`/Personal battery charger/.test(document.getElementById('print-parts').textContent)`)), 'no personal charger in the public kit');
    await page.shot('t3-board-public-kit');
    await designKit('mine');
    await page.until(`BoardViewer.viewpoint().kit==='mine' && ${BOM} && !/NPB-240-48TB/.test(document.getElementById('print-parts').textContent)`, 'the personal kit again', 90000);
    await open(CAM);
    assert.ok(await js(`!document.querySelector('.mfg-kit,#ws-manufacturing [data-kit],#mfg-dock [data-kit]')`), 'a project with one kit: no kit choice');
  }],
  ['T4 group by Method and by Region (13 Dec: the sliders\' Group by dropdown): other groups and subtotals, the same total; kept after a reload', async () => {
    await open(BOARD);
    if (await grouped() !== 'section') await viewSet('group', 'section');
    const before = await table();
    for (const g of ['method', 'region']) {
      await viewSet('group', g);
      const t = await table();
      near(t.footSum, before.footSum, g + ': the same total');
      for (const x of t.groups) near(x.sub, x.rows.reduce((s, v) => s + v, 0), g + ' ' + x.name);
      assert.notDeepEqual(t.groups.map(x => x.name), before.groups.map(x => x.name), g + ': other groups');
      console.log('  ' + g + ': ' + t.groups.map(x => x.name + ' ' + (x.sub == null ? x.subText : x.sub.toFixed(2))).join(' · '));          // (nothing priced in a group: "—")
      if (g === 'method') assert.ok(t.groups.some(x => x.name === 'Bought') && t.groups.some(x => x.name === 'Laser cutting'), 'the methods: ' + t.groups.map(x => x.name));
      if (g === 'region') assert.ok(t.groups.some(x => x.name === 'China') && t.groups.some(x => x.name === 'Germany'), 'the countries: ' + t.groups.map(x => x.name));
      await page.shot('t4-group-' + g);
    }
    // (12 Dec, the checker: after a change, Section did nothing until a reload) back to Section, at once
    await viewSet('group', 'section');
    let back = await table();
    assert.deepEqual(back.groups.map(x => x.name), before.groups.map(x => x.name), 'Section again: the unit\'s sections, without a reload');
    near(back.footSum, before.footSum, 'Section again: the same total');
    await viewSet('group', 'region');
    await open(BOARD);
    await press('#mfg-view', 'the sliders'); await page.until(`!document.getElementById('mfg-viewmenu').hidden`, 'the menu', 5000);
    assert.equal(await grouped(), 'region', 'kept on this device');
    await key('Escape');
    await viewSet('group', 'section');
    back = await table();
    assert.deepEqual(back.groups.map(x => x.name), before.groups.map(x => x.name), 'Section after a reload');
    // (20 Dec) None again: one list, no blocks, the same total in the overview
    await viewSet('group', 'none');
    back = await table();
    assert.ok(back.blocks === 0 && !back.footShown, 'Group by None: no blocks, no foot');
    near(back.big, before.footSum, 'None: the overview\'s total is the same');
  }],
  ['T5 Find and the status filter: a foot for the rows shown, their total (and each subtotal under groups); cleared, no foot: the unit\'s total is the overview\'s', async () => {
    await open(BOARD);
    const all = await table();
    assert.ok(!all.footShown && all.blocks === 0, 'one list, no foot before Find');
    await press('#q', 'Find'); await page.type('screw'); await W(1500);
    let t = await table();
    const shown = t.rows.filter(r => r.shown);
    assert.ok(shown.length > 0 && shown.length < t.rows.length, 'Find shows some rows: ' + shown.length);
    assert.ok(t.footShown, 'Find: the foot shows'); assert.equal(t.foot, 'Total · shown');
    near(t.footSum, shown.reduce((s, r) => s + (r.total || 0), 0), 'the foot: the rows shown');
    near(t.big, all.big, 'the overview keeps the whole unit\'s');
    await viewSet('group', 'section');          // (under groups each subtotal counts the rows shown too)
    t = await table();
    assert.ok(t.groups.length > 0, 'Find under Section: its groups');
    for (const g of t.groups) near(g.sub, g.rows.reduce((s, v) => s + v, 0), 'Find: ' + g.name);
    await viewSet('group', 'none');
    await js(`(()=>{const q=document.getElementById('q');q.value='';q.dispatchEvent(new Event('input',{bubbles:true}));})()`); await W(1200);
    t = await table(); assert.ok(!t.footShown, 'Find cleared: no foot'); near(t.rowSum, all.rowSum, 'Find cleared: every row');
    await viewSet('status', 'stock');          // (13 Dec: the sliders' Status dropdown)
    t = await table();
    assert.ok(t.rows.filter(r => r.shown).length > 0 && t.rows.filter(r => r.shown).every(r => r.chip === 'In stock'), 'In stock rows only');
    assert.ok(t.footShown, 'the status filter: the foot shows'); assert.equal(t.foot, 'Total · shown');
    await viewSet('status', '');
    t = await table(); assert.ok(!t.footShown, 'all rows again: no foot'); near(t.rowSum, all.rowSum, 'all rows again');
  }],
  ['T6 a click on a row\'s Total chooses its parts, Cmd adds a row; right-click is the component menu; a bought part chosen shows solid among the ghosts', async () => {
    await open(CAM);
    const pick = name => js(`(()=>{const r=[...document.querySelectorAll('#print-parts tr.mfg-row')].find(r=>r.querySelector('.mfg-name')?.textContent.startsWith(${JSON.stringify(name)}));if(!r)return null;
      r.scrollIntoView({block:'center'});const c=r.querySelector('.mfg-total').getBoundingClientRect();return [c.x+c.width/2,c.y+c.height/2,JSON.parse(r.querySelector('button[data-members]').dataset.members)];})()`);
    const nut = await pick('Hex nut DIN 934 M5');
    assert.ok(nut && nut[2].length === 2, 'the two M5 nuts are one line: ' + JSON.stringify(nut));
    await click(nut[0], nut[1]);
    assert.deepEqual((await js('BoardViewer.selection()')).sort(), [...nut[2]].sort(), 'its parts chosen');
    const plunger = await pick('Indexing plunger');
    await click(plunger[0], plunger[1], { modifiers: CMD });
    assert.deepEqual((await js('BoardViewer.selection()')).sort(), [...nut[2], ...plunger[2]].sort(), 'Cmd adds the other line');
    assert.equal(await js(`document.querySelectorAll('#print-parts tr.mfg-row:has(button.is-selected)').length`), 2, 'both rows marked');
    assert.ok(await js(`BoardViewer.lit().length>0 && !BoardViewer.lit().includes(${JSON.stringify(plunger[2][0])})`), 'the plunger is bought: not lit');
    assert.ok(await js(`BoardViewer.xray && true`), 'the view in X-ray');
    await click(plunger[0], plunger[1], { button: 'right' });
    await page.until(`document.querySelector('#component-menu:not([hidden])')`, 'the component menu', 10000);
    await key('Escape');
    await page.shot('t6-rows-selected');
  }],
  ['T7 Download at the far right of the COMPONENTS title (every method): a plain link that downloads a workbook: Summary, All components, a tab per section; its rows and total are the table\'s', async () => {
    // (13 Dec) a download icon at the far right of its title, not even the word Excel
    await open(BOARD);
    await page.until(`document.querySelector('#mfg-dock #mfg-xlsx[href]')`, 'the Download link ready', 60000);
    const link = await js(`(()=>{const a=document.getElementById('mfg-xlsx'),h=document.getElementById('print-summary'),r=a.getBoundingClientRect(),n=h.getBoundingClientRect(),s=document.getElementById('mfg-view').getBoundingClientRect();
      return {href:a.getAttribute('href'),download:a.hasAttribute('download'),label:a.getAttribute('aria-label'),title:a.title,text:a.textContent.trim(),icon:!!a.querySelector('svg'),
        right:Math.round(n.right-r.right),afterSliders:r.left>=s.right-1,inTitle:r.top>=n.top-1 && r.bottom<=n.bottom+1,last:a===[...h.querySelectorAll('button,a')].at(-1)};})()`);
    assert.ok(link.download && /\/manufacturing\/bom\.xlsx\?kit=mine$/.test(link.href), 'a plain link that downloads: ' + JSON.stringify(link));
    assert.ok(link.text === '' && link.icon && /bill of materials/i.test(link.title) && /Excel/.test(link.title), 'an icon, no word; its title says what it downloads: ' + JSON.stringify(link));
    assert.ok(link.inTitle && link.last && link.afterSliders && link.right <= 16, 'in the title row, all the way to the right, after the sliders: ' + JSON.stringify(link));
    assert.ok(!(await js(`document.querySelector('#ws-manufacturing a[href*="bom.xlsx"],.mfg-xlsx')`)), 'no Excel button in the left panel');
    if (await grouped() !== 'section') await viewSet('group', 'section');          // (the workbook's tabs are the unit's sections, whatever the page groups by)
    const t = await table();
    const got = await js(`fetch(${JSON.stringify(link.href)}).then(async r=>{const a=new Uint8Array(await r.arrayBuffer());let s='';for(let i=0;i<a.length;i+=8192)s+=String.fromCharCode.apply(null,a.subarray(i,i+8192));
      return {status:r.status,type:r.headers.get('content-type'),disp:r.headers.get('content-disposition'),b64:btoa(s)};})`);
    assert.equal(got.status, 200);
    assert.equal(got.type, 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet');
    assert.ok(/attachment; filename=".*BOM.*\.xlsx"/.test(got.disp), got.disp);
    const files = unzip(Buffer.from(got.b64, 'base64'));
    const strings = [...files['xl/sharedStrings.xml'].matchAll(/<si><t[^>]*>(.*?)<\/t><\/si>/gs)].map(m => unescape(m[1]));
    const names = [...files['xl/workbook.xml'].matchAll(/<sheet name="([^"]+)"/g)].map(m => unescape(m[1]));
    const sections = [...new Set(t.groups.map(g => g.name))];
    assert.deepEqual(names, ['Summary', 'All components', ...sections.map(s => s.replace(/[\[\]:*?/\\]/g, '-').slice(0, 31))], 'the tabs: ' + names.join(', '));
    const master = sheetCells(files['xl/worksheets/sheet2.xml'], strings), summary = sheetCells(files['xl/worksheets/sheet1.xml'], strings);
    const rows = []; for (let y = 3; master['C' + y] != null; y++) rows.push({ name: master['C' + y], total: master['M' + y] });
    assert.deepEqual(rows.map(r => r.name), t.rows.map(r => r.name), 'All components: the table\'s rows, in its order');
    rows.forEach((r, i) => { if (t.rows[i].total != null) near(r.total, t.rows[i].total, r.name); });
    near(summary.B4, t.footSum, 'the Summary\'s unit total');
    for (const id of ['laser', 'printing']) { await press('#method-tab-' + id, id); await page.until(`document.getElementById('manufacturing-panel').dataset.method===${JSON.stringify(id)}`, id, 30000);
      assert.ok(await js(`!!document.querySelector('#mfg-dock #mfg-xlsx[href][download]')`), id + ': Download is there too'); }
    await page.shot('t7-download-in-the-title');
    await viewSet('group', 'none');          // (20 Dec: the default again)
  }],
  ['T8 a method card: its components in the same table, one row per CAD instance, its chip and tool; the method\'s Subtotal; its suppliers under its card, their settings in Settings at Workshop', async () => {
    await open(BOARD); await press('#method-tab-laser', 'Laser cutting');
    await page.until(`document.getElementById('manufacturing-panel').dataset.method==='laser' && document.querySelector('#print-parts tr.mfg-row .mfg-tool') && document.querySelector('#ws-manufacturing .mfg-makers h4')?.textContent==='Suppliers' && document.querySelector('#ws-manufacturing .mfg-makers h4 .mfg-tool') && document.querySelector('#ws-manufacturing .mfg-makers [data-maker]')`, 'the laser list and its suppliers', 90000);
    assert.equal(await js(`document.querySelectorAll('#ws-manufacturing .mfg-makers [data-maker] .mfg-tool').length`), 0, 'no settings icon on a supplier\'s row');
    await page.until(`[...document.querySelectorAll('#print-parts tr.mfg-row .mfg-how')].every(e=>e.textContent==='Laser cutting')`, 'its rows\' source from the BOM', 60000);
    const t = await table();
    assert.deepEqual(t.heads, ['Component', 'Qty', 'Source', 'Unit', 'Total', 'Status', 'Actions'], 'the same columns, and the row\'s tool');
    assert.ok(t.rows.every(r => r.ids.length === 1), 'one row per CAD instance');
    assert.equal(t.foot, 'Subtotal');
    near(t.footSum, t.rows.reduce((s, r) => s + (r.total || 0), 0), 'the method\'s subtotal');
    assert.ok(!t.footShown && t.blocks === 0, 'one list, its subtotal the overview\'s (no foot, no blocks)');
    near(t.big, t.rowSum, 'the overview: the method\'s subtotal');
    assert.ok(await js(`[...document.querySelectorAll('#print-parts tr.mfg-row')].every(r=>r.querySelector('.pg-cell .pg-chip') && r.querySelector('.mfg-tools .mfg-tool'))`), 'a chip and a tool on each row');
    assert.equal(await js(`document.getElementById('print-title').textContent`), 'Components · Laser cutting', 'the dock\'s title names the method');
    // (13 Dec: every setting in Settings) the Suppliers title's settings icon opens Settings at Workshop, Laser cutting
    await press('#ws-manufacturing .mfg-makers h4 .mfg-tool', 'the Suppliers\' settings');
    await page.until(`document.querySelector('dialog.setp[open] #shop-tab-laser[aria-selected=true]') && document.querySelector('dialog.setp[open] [data-focus="laser:providers"] .mfg-sheet .sourcing-list')`, 'the suppliers in Settings at Workshop', 30000);
    assert.equal(await js(`document.querySelector('dialog.setp[open] [data-focus="laser:providers"] [data-shop=made-head] h3').textContent`), 'Suppliers', 'Settings lists the suppliers');
    await page.shot('t8-laser');
    await key('Escape'); await page.until(`!document.querySelector('dialog.setp')`, 'Settings closed', 10000);
  }],
  ['T9 dark and a 390 px phone: the table reads light on dark; on the phone each row is a card, nothing sticks out, no sideways scroll', async () => {
    await desk(); await open(BOARD, 'ws=manufacturing', 'dark');
    const lum = `s=>{const m=s.match(/\\d+(\\.\\d+)?/g).map(Number);return (0.2126*m[0]+0.7152*m[1]+0.0722*m[2])/255;}`;
    const c = await js(`(()=>{const lum=${lum},g=s=>getComputedStyle(document.querySelector(s));return {bg:lum(g('#print-parts tr.mfg-row>td').backgroundColor),name:lum(g('#print-parts .mfg-name').color),
      head:lum(g('#print-parts thead th').color),total:lum(g('#ws-manufacturing .mfg-ov [data-k=cost] b').color),price:lum(g('#print-parts tr.mfg-row .mfg-total').color),
      how:lum(g('#print-parts tr.mfg-row .mfg-how').color),dock:lum(g('#mfg-dock').backgroundColor),title:lum(g('#print-title').color),card:lum(g('#ws-manufacturing .mfg-card').color)};})()`);
    assert.ok(c.bg < 0.1 && c.dock < 0.1 && c.name > 0.6 && c.total > 0.6 && c.price > 0.6 && c.how > 0.35 && c.title > 0.6 && c.card > 0.6 && c.head > 0.35, 'light on dark: ' + JSON.stringify(c));
    await page.shot('t9-board-dark');
    // (13 Dec, the layout on a phone: the methods, the overview, then the components, stacked in the panel; no sideways scroll)
    await desk(390, 844);
    for (const id of [BOARD, CAM]) {
      await open(id);
      if (await js(`document.body.dataset.pm!=='3d'`)) await press('#ptabs [data-pm="3d"]', 'the 3D tab');
      await page.until(`document.getElementById('mfg-dock').closest('#ws-manufacturing') && document.getElementById('tree').getClientRects().length`, 'the panel with the dock in it', 10000);
      const m = await js(`(()=>{const p=document.getElementById('tree'),r=document.querySelector('#print-parts tr.mfg-row'),pr=p.getBoundingClientRect();
        const over=[...p.querySelectorAll('*')].filter(e=>e.getClientRects().length && e.getBoundingClientRect().width && e.getBoundingClientRect().right>pr.right+1).map(e=>e.tagName+'.'+e.className).slice(0,5);
        const top=s=>document.querySelector(s).getBoundingClientRect().top;
        const b=s=>r.querySelector(s).getBoundingClientRect(),list=document.getElementById('print-parts').getBoundingClientRect();
        return {page:document.documentElement.scrollWidth-innerWidth,panel:p.scrollWidth-p.clientWidth,over,card:getComputedStyle(r).display,
          heads:[...document.querySelectorAll('#print-parts thead th')].filter(t=>t.getClientRects().length).length,wide:list.width>=pr.width-40,
          name:b('th').width/list.width,under:b('.mfg-qty').top>=b('.mfg-name').bottom-1 && b('.mfg-total').top>=b('.mfg-name').bottom-1,
          order:top('#ws-manufacturing .mfg-methods')<top('#manufacturing-panel') && top('#manufacturing-panel')<top('#mfg-dock'),download:document.getElementById('mfg-xlsx').getBoundingClientRect().right<=pr.right+1};})()`);
      assert.ok(m.order, id + ': the methods, the overview, then the components');
      assert.ok(m.page <= 0 && m.panel <= 1, id + ': no sideways scroll ' + JSON.stringify(m));
      assert.deepEqual(m.over, [], id + ': nothing sticks out');
      assert.ok(m.download, id + ': Download in view at the right of the COMPONENTS title');
      // (20 Dec) the list the panel's width; each row its name on the first line, whole width, its numbers under it; the header its box only
      assert.ok(m.wide, id + ': the list the panel\'s width ' + JSON.stringify(m));
      assert.equal(m.card, 'grid', id + ': each row two short lines'); assert.ok(m.name > 0.8 && m.under, id + ': its name the whole width, its numbers under it ' + JSON.stringify(m));
      assert.equal(m.heads, 1, id + ': the header row: the box that selects them all');
      await page.shot('t9-phone-' + id);
      await js(`document.getElementById('tree').scrollTop=document.getElementById('mfg-dock').offsetTop`); await W(300); await page.shot('t9-phone-' + id + '-components');
    }
    await js(`localStorage.setItem('folding-board-theme','light')`);
    await desk();
  }],
  ['T10 the widths (13 Dec: the table in the COMPONENTS dock, the 3D view\'s width): from 1280 to 1920 the six columns under their header row, each cell under its heading; a method\'s with its tool', async () => {
    // (12 Dec, the checker: at 1280 and 1366 every row was a card and the column headings were gone; a table is wanted, not lists)
    // (13 Dec: the components in the split screen) the dock has the centre's width
    const layout = () => js(`(()=>{const t=document.querySelector('#print-parts table.mfg-table'),vis=e=>e && getComputedStyle(e).display!=='none' && e.getBoundingClientRect().width>0;
      const heads=[...t.querySelectorAll('thead th')].filter(vis).map(th=>({name:th.textContent,cls:th.className,left:th.getBoundingClientRect().left,width:th.getBoundingClientRect().width}));
      const rows=[...t.querySelectorAll('tbody tr.mfg-row')].filter(vis).slice(0,40).map(r=>({cells:[...r.children].filter(vis).map(c=>({cls:c.className,left:c.getBoundingClientRect().left,top:c.getBoundingClientRect().top,bottom:c.getBoundingClientRect().bottom})),
        name:r.querySelector('th').getBoundingClientRect().toJSON(),chip:r.querySelector('.pg-chip')?.getBoundingClientRect().toJSON()||null}));
      return {thead:getComputedStyle(t.tHead).display,row:getComputedStyle(t.querySelector('tbody tr.mfg-row')).display,heads,rows,panel:document.getElementById('tree').getBoundingClientRect().width,
        view:document.getElementById('cv').getBoundingClientRect().width};})()`);
    const under = (l, what) => {          // every visible cell starts at its heading's left edge (a heading per column; the name's column holds the status)
      const BY = { 'mfg-qty': 'Qty', 'mfg-src': 'Source', 'mfg-unit': 'Unit', 'mfg-total': 'Total', 'pg-cell': 'Status', 'mfg-tools': 'Actions' };
      const by = Object.fromEntries(l.rows.flatMap(r => r.cells).map(c => [c.cls, BY[c.cls.split(/\s+/).find(k => BY[k])]]));          // (a cell's class: 'num mfg-total mfg-est' too)
      for (const r of l.rows) for (const c of r.cells) {
        const h = l.heads.find(x => x.name === (by[c.cls] || 'Component') || (by[c.cls] === 'Actions' && /mfg-toolcol/.test(x.cls)));
        if (c.cls === 'pg-cell' && !l.heads.some(x => x.name === 'Status')) {          // (the status under the name: in the Component column, below the name)
          const comp = l.heads.find(x => x.name === 'Component');
          assert.ok(Math.abs(c.left - comp.left) <= 1.5 && c.top >= r.name.bottom - 1.5, what + ': the status under its name ' + JSON.stringify(c));
          continue;
        }
        assert.ok(h && Math.abs(c.left - h.left) <= 1.5, what + ': ' + c.cls + ' under its heading ' + JSON.stringify({ c, h }));
      }
    };
    // (20 Dec: the unit price in the open row) the columns that show: the name, ×n, how it is had, its price, its status
    const six = ['Component', 'Qty', 'Source', 'Total', 'Status'], widths = [[1280, 800, six], [1366, 768, six], [1440, 900, six], [1920, 1080, six]];
    for (const [w, h, cols] of widths) {
      await desk(w, h); await open(BOARD);
      if (!(await js(`document.getElementById('side').classList.contains('folded')`))) await press('#sfold', 'the right panel folded (its default)');
      const l = await layout();
      assert.notEqual(l.thead, 'none', w + ' px: the header row shows');
      assert.deepEqual(l.heads.map(x => x.name), cols, w + ' px: the column headings');
      assert.ok(l.heads[0].width >= 160, w + ' px: the Component column ' + Math.round(l.heads[0].width) + ' px');
      assert.ok(l.view >= 400, w + ' px: the 3D view keeps ' + Math.round(l.view) + ' px');
      under(l, w + ' px');
      console.log('  ' + w + ' px: panel ' + Math.round(l.panel) + ', 3D view ' + Math.round(l.view) + ', ' + l.heads.map(x => x.name + ' ' + Math.round(x.width)).join(' · ') + ' (rows: ' + l.row + ')');
      await page.shot('t10-' + w);
    }
    await desk(1280, 800); await open(BOARD); await press('#method-tab-laser', 'Laser cutting');
    await page.until(`document.getElementById('manufacturing-panel').dataset.method==='laser' && document.querySelector('#print-parts tr.mfg-row .mfg-tool')`, 'the laser rows', 90000);
    const m = await layout();
    assert.notEqual(m.thead, 'none'); assert.deepEqual(m.heads.map(x => x.name), ['Component', 'Qty', 'Total', 'Status', 'Actions'], 'a method at 1280 px: its headings (its method is the title\'s)');
    assert.ok(m.heads[0].width >= 160, 'a method at 1280 px: the Component column ' + Math.round(m.heads[0].width) + ' px');
    under(m, 'a method at 1280 px');
    await page.shot('t10-1280-laser');
    await desk();
  }],
  ['T11 the page opened from a file: All components from its own rows, in euros at the rates in the page, totalled, grouped on demand; no Status column, no Excel file', async () => {
    // (12 Dec, the checker: build8.py's one offline file lost its BOM) the board's page as the dashboard serves it, saved and opened from the disk
    const dir = await mkdtemp(join(tmpdir(), 'ux-bom-file-')), file = join(dir, 'board.html');
    try {
      const r = await fetch(board); assert.equal(r.status, 200);
      await writeFile(file, Buffer.from(await r.arrayBuffer()));
      await send('Page.navigate', { url: 'about:blank' }); await W(200);
      await page.goto('file://' + file + '#ws=bom');
      await page.until(`BoardViewer.ws()==='manufacturing' && document.querySelector('#print-parts table.mfg-table tr.mfg-row')`, 'All components from the file', 90000); await W(800);
      const t = await table();
      assert.equal(await js(`document.getElementById('print-title').textContent`), 'Components');
      assert.deepEqual(await js(`[...document.querySelectorAll('#ws-manufacturing .mfg-card')].map(c=>[c.id,c.getAttribute('aria-selected')])`), [['method-tab-all', 'true']], 'its one card: All components');
      assert.equal(t.count, String(t.rows.length), 'the card counts the rows');
      assert.ok(t.rows.length >= 200 && !t.heads.includes('Status') && !(await js(`document.querySelector('#print-parts .pg-chip')`)), 'the rows without a Status column: ' + t.rows.length + ' ' + t.heads);
      const rate = await js(`MfgTable.FILE_RATES.perEUR.USD`);
      assert.ok(rate > 0 && t.note.includes('USD converted at 1 EUR = ' + rate + ' USD') && t.note.includes('ECB'), 'one currency, the rate in the page said: ' + t.note);
      const R = await js(`(()=>{const R=BOARD.review,pi=R.pi,vp=BoardViewer.viewpoint(),shown=new Set(BoardViewer.parts.filter(p=>!(p.kit&&p.kit!==vp.kit)&&!(p.rear&&p.rear!==vp.rear)).map(p=>p.id));
        const made=new Set(),lines=new Set();for(const [id,e] of Object.entries(pi)){if(!shown.has(id))continue;if(e.m)made.add(e.m);else if(e.l!==undefined)lines.add(e.l);}
        const usd=[...made].reduce((s,m)=>s+(R.made[m].usd1||0)*[...shown].filter(id=>pi[id]?.m===m).length/(R.made[m].qty||1),0);
        const free=R.lines.filter((l,i)=>l.qty>0 && !Object.values(pi).some(e=>e.l===i)).reduce((s,l)=>s+(+l.cost||0),0);
        return {usd,eur:[...lines].reduce((s,i)=>s+(+R.lines[i].cost||0),0)+free};})()`);
      near(t.big, R.eur + R.usd / rate, 'the unit total from the file: its bought lines and its USD quote converted');
      near(t.big, t.rowSum, 'the overview: the rows\' total');
      assert.ok(t.blocks === 0 && !t.footShown, 'one list, no blocks, no foot (20 Dec)');
      // (13 Dec: no explanations) no sentence about the live project; nothing that cannot work there: no Download, no Status
      assert.equal(await js(`document.querySelector('#ws-manufacturing [data-shop=workspace]').textContent.trim()`), '', 'no explanation in the overview');
      assert.ok(await js(`document.getElementById('mfg-xlsx').hidden && !document.querySelector('#mfg-xlsx[href]')`), 'no Download that cannot work');
      await press('#mfg-view', 'the sliders'); await page.until(`!document.getElementById('mfg-viewmenu').hidden`, 'the menu', 5000);
      assert.ok(await js(`document.getElementById('mfg-status-field').hidden`), 'no Status dropdown without statuses'); await key('Escape');
      await viewSet('group', 'method');
      const g = await table();
      assert.ok(g.groups.some(x => x.name === 'Laser cutting') && g.groups.some(x => x.name === 'Bought'), 'the methods by name: ' + g.groups.map(x => x.name));
      near(g.footSum, t.rowSum, 'the same total by method');
      await page.shot('t11-file');
      await viewSet('group', 'none');
      console.log('  from a file: ' + t.rows.length + ' lines, ' + t.bigText + ' (' + t.note + ')');
    } finally { await rm(dir, { recursive: true, force: true }); }
  }],
  ['T12 opening on All components draws no other list first; back from another workspace the table stays and a click on it while the panel mounts counts', async () => {
    await desk();
    for (const id of [BOARD, KART]) {
      await send('Page.navigate', { url: 'about:blank' }); await W(200);
      await page.goto(base + pagePath(id) + '#ws=design');
      // every list drawn in #print-parts from here: a table's label, or its words
      await js(`(()=>{window.__lists=[];const l=document.getElementById('print-parts');new MutationObserver(()=>{const t=l.querySelector('table');
        const k=t?'table:'+t.getAttribute('aria-label'):'text:'+l.textContent.trim().slice(0,40);if(window.__lists.at(-1)!==k)window.__lists.push(k);}).observe(l,{childList:true});})()`);
      await js(`BoardViewer.setWs('manufacturing')`);
      await page.until(BOM, id + ': the bill of materials', 90000);
      const lists = await js('window.__lists');
      assert.deepEqual(lists.filter(k => k.startsWith('table:')), ['table:All components'], id + ': the lists drawn while it opened: ' + JSON.stringify(lists));
      // back from Design: the same table element, never drawn again (the panel mounted again with the same model)
      const settled = `document.getElementById('manufacturing-panel').dataset.method==='all' && !document.querySelector('#ws-manufacturing [data-shop=workspace]').inert`;
      await js(`document.querySelector('#print-parts table.mfg-table').dataset.ux='kept'`);
      await js(`BoardViewer.setWs('design')`); await W(400);
      await js(`window.__lists=[];BoardViewer.setWs('manufacturing')`);
      // a click on a row's Total as soon as Manufacturing shows again (the panel still mounting): that row's parts, marked once it has mounted
      const row = await js(`(()=>{const r=[...document.querySelectorAll('#print-parts tr.mfg-row')].find(r=>r.querySelector('button[data-members]') && !r.hidden);
        r.scrollIntoView({block:'center'});const c=r.querySelector('.mfg-total').getBoundingClientRect();return [c.x+c.width/2,c.y+c.height/2,JSON.parse(r.querySelector('button[data-members]').dataset.members)];})()`);
      await click(row[0], row[1]);
      await page.until(settled, id + ': the panel mounted again', 60000); await W(1500);
      assert.deepEqual((await js('BoardViewer.selection()')).sort(), [...row[2]].sort(), id + ': the click while it mounted chose that row');
      assert.equal(await js(`document.querySelector('#print-parts table.mfg-table')?.dataset.ux`), 'kept', id + ': the same table, never drawn again: ' + JSON.stringify(await js('window.__lists')));
      assert.deepEqual(await js(`[...document.querySelectorAll('#print-parts button.is-selected')].map(b=>JSON.parse(b.dataset.members))`), [row[2]], id + ': that row marked');
      await key('Escape');
    }
  }],
  ['T13 a bought line lists every shop it has; a project\'s bought part names its maker, its number a link to the maker\'s page; every component has its drawing files', async () => {
    await desk(); await open(BOARD);
    // the board: each row's shop links = the shops of its order line (the first with its country, the others under it)
    const shops = await js(`(()=>{const R=BOARD.review,named=l=>(l.shops||[]).filter(s=>s&&s[0]).length,out=[];
      for(const r of document.querySelectorAll('#print-parts tr.mfg-row')){
        const b=r.querySelector('button[data-members]'),id=b?JSON.parse(b.dataset.members)[0]:null,e=id?R.pi[id]:null,name=r.querySelector('.mfg-name').textContent;
        const line=e?(e.m?null:e.l!==undefined?R.lines[e.l]:null):R.lines.find(l=>l.what===name)||null;
        if(line)out.push({name:name.slice(0,40),want:named(line),got:r.querySelectorAll('.mfg-more .mfg-vendor').length,links:r.querySelectorAll('.mfg-more a.mfg-vendor[target=_blank]').length});}
      return out;})()`);
    const two = shops.filter(s => s.want >= 2);
    assert.ok(two.length >= 20, 'the board\'s lines with two shops or more: ' + two.length);
    assert.deepEqual(shops.filter(s => s.got !== s.want), [], 'every shop of each line, as main listed them (20 Dec: in its open row)');
    // (20 Dec) a line with two shops chosen: its row open, every shop in view
    const twoShops = await js(`(()=>{const r=[...document.querySelectorAll('#print-parts tr.mfg-row')].find(r=>r.querySelector('button[data-members]') && r.querySelectorAll('.mfg-more .mfg-vendor').length>=2);
      r.scrollIntoView({block:'center'});r.querySelector('.mfg-qty').id='uxshops';return r.querySelectorAll('.mfg-more .mfg-vendor').length;})()`);
    await press('#uxshops', 'a line with ' + twoShops + ' shops');
    await page.until(`document.querySelector('#print-parts tr.mfg-row.is-open') && [...document.querySelectorAll('#print-parts tr.mfg-row.is-open .mfg-more .mfg-vendor')].filter(a=>a.getClientRects().length).length===${twoShops}`, 'its row open, its shops in view', 10000);
    await key('Escape');
    console.log('  the board: ' + shops.length + ' bought rows, ' + two.length + ' with two shops or more, every shop listed');
    await page.shot('t13-board-shops');
    // a project: the camera mount's indexing plunger, bought from JW Winco: its part number links to the maker's page; its drawing and its STEP
    await open(CAM);
    const plunger = await js(`(()=>{const r=[...document.querySelectorAll('#print-parts tr.mfg-row')].find(r=>/^Indexing plunger/.test(r.querySelector('.mfg-name')?.textContent||''));if(!r)return null;
      const p=BoardViewer.parts.find(p=>p.id===JSON.parse(r.querySelector('button[data-members]').dataset.members)[0]),m=p.manufacturing||{};
      const a=r.querySelector('.mfg-maker a');return {maker:a?{text:a.textContent,href:a.href,target:a.target,inButton:!!a.closest('button')}:null,want:{mpn:m.purchase?.mpn,catalog:m.purchase?.catalog,order:m.orderSource?.url},
        vendor:r.querySelector('.mfg-more a.mfg-vendor')?.href,files:[...r.querySelectorAll('.mfg-files a')].map(a=>a.textContent)};})()`);
    assert.ok(plunger, 'the indexing plunger\'s row');
    assert.ok(plunger.maker && plunger.maker.text === plunger.want.mpn && plunger.maker.href === new URL(plunger.want.catalog).href && plunger.maker.target === '_blank' && !plunger.maker.inButton,
      'its part number links to its maker\'s page: ' + JSON.stringify(plunger));
    assert.equal(plunger.vendor, new URL(plunger.want.order).href, 'its shop in Source');
    assert.deepEqual(plunger.files, ['PDF', 'STEP'], 'its drawing and its 3D file (a bought part is never cut: no DXF)');
    const files = await js(`[...document.querySelectorAll('#print-parts tr.mfg-row')].filter(r=>r.querySelector('button[data-members]')).map(r=>[...r.querySelectorAll('.mfg-files a')].map(a=>a.textContent).join(' '))`);
    assert.ok(files.length && files.every(f => /^PDF STEP( DXF)?$/.test(f)), 'every component, made or bought, has its drawing files: ' + JSON.stringify(files.slice(0, 6)));
    // (20 Dec) its row chosen: open, its maker, its shop and its files in view; a click on the maker's link opens it, never changes what is chosen
    await js(`(()=>{const r=[...document.querySelectorAll('#print-parts tr.mfg-row')].find(r=>/^Indexing plunger/.test(r.querySelector('.mfg-name')?.textContent||''));r.querySelector('.mfg-qty').id='uxplunger';})()`);
    await press('#uxplunger', 'the plunger\'s row');
    await page.until(`(()=>{const r=document.querySelector('#print-parts tr.mfg-row.is-open');return r && ['.mfg-maker a','.mfg-more a.mfg-vendor','.mfg-files a'].every(s=>r.querySelector(s)?.getClientRects().length);})()`, 'its row open: its maker, its shop, its files', 10000);
    const chosen = await js('BoardViewer.selection()');
    await js(`document.querySelector('#print-parts tr.mfg-row.is-open .mfg-maker a').addEventListener('click',e=>e.preventDefault(),{once:true})`);
    await press('#print-parts tr.mfg-row.is-open .mfg-maker a', 'the maker\'s link');
    assert.deepEqual(await js('BoardViewer.selection()'), chosen, 'the maker\'s link chooses nothing else');
    await page.shot('t13-camera-maker');
    await key('Escape');
  }],
  ['T14 dragging the panel edge as far as it goes: Activity and Chat keep their width, the 3D view its minimum', async () => {
    for (const [w, h] of [[1440, 900], [1280, 800]]) {
      await desk(w, h); await open(BOARD);
      if (await js(`document.getElementById('side').classList.contains('folded')`)) { await press('#sfold', 'the right panel\'s chevron'); await W(500); }
      const before = await js(`({side:document.getElementById('side').getBoundingClientRect().width,min:parseFloat(getComputedStyle(document.getElementById('view')).minWidth),tree:document.getElementById('tree').getBoundingClientRect().width})`);
      const edge = await js(`(()=>{const r=document.querySelector('#tree > .rsz').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2];})()`);
      await page.mouse('mouseMoved', edge[0], edge[1]);
      await page.mouse('mousePressed', edge[0], edge[1], { button: 'left', buttons: 1, clickCount: 1 });
      for (let x = edge[0]; x <= w - 10; x += 60) { await page.mouse('mouseMoved', x, edge[1], { buttons: 1 }); await W(30); }
      await page.mouse('mouseMoved', w - 4, edge[1], { buttons: 1 });
      await page.mouse('mouseReleased', w - 4, edge[1], { button: 'left', buttons: 0, clickCount: 1 }); await W(600);
      const after = await js(`({side:document.getElementById('side').getBoundingClientRect().width,view:document.getElementById('view').getBoundingClientRect().width,
        tree:document.getElementById('tree').getBoundingClientRect().width,page:document.documentElement.scrollWidth-innerWidth})`);
      assert.ok(Math.abs(after.side - before.side) <= 1 && after.side >= 280, w + ' px: Activity and Chat keep their width: ' + JSON.stringify({ before, after }));
      assert.ok(after.view >= before.min - 1 && after.page <= 0, w + ' px: the 3D view keeps its minimum, no sideways scroll: ' + JSON.stringify({ before, after }));
      assert.ok(after.tree >= before.tree - 1, w + ' px: dragged outwards, the panel never narrows: ' + JSON.stringify({ before, after }));
      console.log('  ' + w + ' px: the panel ' + Math.round(after.tree) + ', the 3D view ' + Math.round(after.view) + ' (min ' + before.min + '), Activity and Chat ' + Math.round(after.side));
      await page.shot('t14-drag-' + w);
      const reset = await js(`(()=>{const r=document.querySelector('#tree > .rsz').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2];})()`);
      await click(reset[0], reset[1], { count: 2 }); await W(400);          // (a double click resets the width)
    }
    await desk();
  }],
  ['T15 the dock\'s title row and the table stay in place while the statuses and the overview arrive', async () => {
    // (13 Dec: the table is the COMPONENTS dock's, right under its title row; nothing is drawn above it as the statuses come)
    for (const [w, h] of [[1440, 900], [1280, 800]]) {
      await desk(w, h);
      await send('Page.navigate', { url: 'about:blank' }); await W(200);
      await page.goto(board + '#ws=design');
      await js(`(()=>{window.__tops=[];const pos=()=>{const t=document.querySelector('#print-parts table.mfg-table'),d=document.getElementById('mfg-dock'),s=document.getElementById('print-summary');
        return t&&d.getClientRects().length?[Math.round(t.getBoundingClientRect().top-d.getBoundingClientRect().top),Math.round(s.getBoundingClientRect().top-d.getBoundingClientRect().top),!!document.querySelector('#print-parts .pg-chip')]:null;};
        new MutationObserver(()=>{const p=pos();if(p&&JSON.stringify(p)!==JSON.stringify(window.__tops.at(-1)))window.__tops.push(p);}).observe(document.getElementById('mfg-dock'),{childList:true,subtree:true});})()`);
      await js(`BoardViewer.setWs('manufacturing')`);
      await page.until(BOM, 'the bill of materials', 90000); await W(1500);
      const tops = await js('window.__tops'), first = tops[0], chips = tops.filter(p => p[2]);
      assert.ok(first && chips.length, w + ' px: the table, then its statuses: ' + JSON.stringify(tops));
      assert.ok(tops.every(p => Math.abs(p[0] - first[0]) <= 1 && Math.abs(p[1] - first[1]) <= 1), w + ' px: the title row and the table never moved in the dock: ' + JSON.stringify(tops));
    }
    await desk();
  }],
  ['T16 \'+ Add a method\' says what it adds; no price basis says estimate twice; a project name with a \'·\' makes a file name with one space between words', async () => {
    await desk(); await open(BOARD);
    const add = await js(`(()=>{const b=document.querySelector('#ws-manufacturing .mfg-addmethod'),s=b.querySelector('span'),r=s.getBoundingClientRect();
      return {text:b.textContent.trim(),label:b.getAttribute('aria-label'),icon:!!b.querySelector('svg'),shown:r.width>20 && getComputedStyle(s).visibility!=='hidden' && !s.classList.contains('mfg-vh')};})()`);
    assert.deepEqual(add, { text: 'Add a method', label: 'Add a method', icon: true, shown: true }, 'the add icon and its words');
    const twice = await js(`[...document.querySelectorAll('#print-parts tr.mfg-row .mfg-total')].map(c=>c.title).filter(t=>/estimate\\b.*\\ban estimate/i.test(t))`);
    assert.deepEqual(twice, [], 'no price basis says estimate twice');
    const est = await js(`[...document.querySelectorAll('#print-parts tr.mfg-row .mfg-total')].map(c=>c.title).filter(t=>/^estimate\\b/.test(t)).length`);
    assert.ok(est > 0, 'the lines priced by an estimate still say so: ' + est);
    await page.shot('t16-add-a-method');
    await open(TRAY, 'ws=bom');
    const name = await js(`document.querySelector('#title,header h1')?.textContent || ''`);
    await page.until(`document.querySelector('#mfg-dock #mfg-xlsx[href]')`, 'the tray\'s Download link ready', 60000);
    const disp = await js(`fetch(document.getElementById('mfg-xlsx').href).then(r=>r.headers.get('content-disposition'))`);
    const file = /filename="([^"]+)"/.exec(disp || '')?.[1] || '';
    assert.ok(/·/.test(await js(`fetch('/projects/list').then(r=>r.json()).then(d=>((d.projects||d.rows||d).find(p=>p.id===${JSON.stringify(TRAY)})||{}).name||'')`)), 'the tray\'s name holds a \'·\' (' + name + ')');
    assert.ok(file && !/ {2}/.test(file) && /BOM/.test(file), 'one space between words: ' + JSON.stringify(file));
    console.log('  the tray\'s file: ' + file);
  }],
  ['T17 dragged inwards as far as it goes, Manufacturing\'s panel narrows as far as Design\'s and its table still fits', async () => {
    // (13 Dec: Manufacturing's panel could not be made as narrow as the other tabs')
    const narrowest = async (ws) => {
      await js(`BoardViewer.setWs(${JSON.stringify(ws)})`);
      if (ws === 'manufacturing') await page.until(BOM, 'the bill of materials', 90000);
      await W(700);
      const edge = await js(`(()=>{const r=document.querySelector('#tree > .rsz').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2];})()`);
      await page.mouse('mouseMoved', edge[0], edge[1]);
      await page.mouse('mousePressed', edge[0], edge[1], { button: 'left', buttons: 1, clickCount: 1 });
      for (let x = edge[0]; x >= 60; x -= 60) { await page.mouse('mouseMoved', x, edge[1], { buttons: 1 }); await W(30); }
      await page.mouse('mouseMoved', 40, edge[1], { buttons: 1 });
      await page.mouse('mouseReleased', 40, edge[1], { button: 'left', buttons: 0, clickCount: 1 }); await W(700);
      // what sticks out or is cut off: a box past the panel's right edge outside any box that scrolls sideways; a box that scrolls sideways; (13 Dec,
      // the methods' cards) the cards as wide as the panel's list, the chosen one whole, its name and count in it; the overview's numbers whole; the
      // table, in the dock, still there; the edge's own grip aside
      const got = await js(`(()=>{const t=document.getElementById('tree'),r=t.getBoundingClientRect(),nm=e=>e.tagName.toLowerCase()+'.'+String(e.className||'').trim().split(/\\s+/)[0];
        const clipped=e=>{for(let a=e.parentElement;a&&a!==t;a=a.parentElement)if(/auto|scroll/.test(getComputedStyle(a).overflowX))return true;return false;};
        const out=[...t.querySelectorAll('*')].filter(e=>!e.closest('.rsz')&&e.getClientRects().length&&e.getBoundingClientRect().width&&e.getBoundingClientRect().right>r.right+1&&!clipped(e)).map(nm);
        const side=[t,...t.querySelectorAll('*')].filter(e=>e.getClientRects().length&&/auto|scroll/.test(getComputedStyle(e).overflowX)&&e.scrollWidth>e.clientWidth+1).map(e=>nm(e)+' '+e.scrollWidth+'>'+e.clientWidth);
        const list=document.querySelector('#ws-manufacturing .mfg-cards'),lb=list&&list.getBoundingClientRect(),on=list&&list.querySelector('[role=tab][aria-selected=true]'),ob=on&&on.getBoundingClientRect();
        const cost=document.querySelector('#ws-manufacturing .mfg-ov [data-k=cost] b'),cb=cost&&cost.getBoundingClientRect();
        return {w:Math.round(r.width),out:out.slice(0,6),side,strip:lb?Math.round(lb.width):0,chosen:!!ob&&ob.left>=lb.left-1&&ob.right<=lb.right+1&&ob.width>20&&on.scrollWidth<=on.clientWidth+1,
          cost:!!cb&&cb.right<=r.right+1,scroll:document.documentElement.scrollWidth-innerWidth,rows:document.querySelectorAll('#print-parts tr.mfg-row').length};})()`);
      await page.shot('t17-' + ws + '-' + innerW);
      const reset = await js(`(()=>{const r=document.querySelector('#tree > .rsz').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2];})()`);
      await click(reset[0], reset[1], { count: 2 }); await W(400);          // (a double click resets the width)
      return got;
    };
    let innerW = 0;
    for (const [w, h] of [[1440, 900], [1280, 800], [1100, 760]]) {
      innerW = w; await desk(w, h); await open(BOARD);
      const design = await narrowest('design'), mfg = await narrowest('manufacturing');
      assert.ok(Math.abs(mfg.w - design.w) <= 1, w + ' px: Manufacturing narrows as far as Design: ' + JSON.stringify({ design, mfg }));
      assert.ok(!mfg.out.length && !mfg.side.length && mfg.scroll <= 0 && mfg.rows > 0, w + ' px: at its narrowest the table shows, nothing sticks out or is cut off, no sideways scroll: ' + JSON.stringify(mfg));
      assert.ok(mfg.strip >= 150 && mfg.chosen && mfg.cost, w + ' px: at its narrowest the cards keep their width, the chosen one whole, the overview\'s cost whole: ' + JSON.stringify(mfg));
      console.log('  ' + w + ' px: Design ' + design.w + ' px, Manufacturing ' + mfg.w + ' px at their narrowest (' + mfg.rows + ' rows)');
    }
    await desk();
  }],
  // ---- (13 Dec, the new Manufacturing layout) ----
  ['T18 the COMPONENTS dock: under the 3D view, a quarter of it by default, the board framed above it; its edge and title row drag it both ways; kept; folds to its title line; a double click resets it', async () => {
    // (a quarter of the 3D view by default since 14 Dec, dragged higher or lower; the 3D model centred in what it leaves of the 3D view)
    await desk(); await js(`localStorage.removeItem('folding-board-mfg-dock-2')`); await open(BOARD);
    const dock = () => js(`(()=>{const v=document.getElementById('view').getBoundingClientRect(),d=document.getElementById('mfg-dock'),r=d.getBoundingClientRect(),f=BoardViewer.freeArea();
      return {inView:d.parentNode.id==='view',h:Math.round(r.height),view:Math.round(v.height),bottom:Math.round(v.bottom-r.bottom),free:Math.round(f.height),top:Math.round(f.top),
        folded:d.classList.contains('folded'),table:!!document.querySelector('#print-parts table.mfg-table')?.getClientRects().length,title:Math.round(document.getElementById('print-summary').getBoundingClientRect().height),
        now:+d.querySelector('.ew-sash').getAttribute('aria-valuenow')};})()`);
    const a = await dock();
    assert.ok(a.inView && Math.abs(a.bottom) <= 1, 'over the 3D view\'s bottom: ' + JSON.stringify(a));
    assert.ok(a.h / a.view > 0.2 && a.h / a.view < 0.3, 'a quarter of the 3D view (14 Dec: the 3D area the top three quarters): ' + (a.h / a.view).toFixed(3));
    assert.ok(Math.abs(a.free - (a.view - a.h)) <= 2 && a.top === 0 && Math.abs(a.now - a.h) <= 1, 'the board framed in what it leaves free: ' + JSON.stringify(a));
    const drag = async (sel, dy) => {
      const b = await page.box(sel); await page.mouse('mouseMoved', b.x, b.y);
      await page.mouse('mousePressed', b.x, b.y, { button: 'left', buttons: 1, clickCount: 1 });
      for (let i = 1; i <= 10; i++) { await page.mouse('mouseMoved', b.x, b.y + dy * i / 10, { button: 'left', buttons: 1 }); await W(30); }
      await page.mouse('mouseReleased', b.x, b.y + dy, { button: 'left', buttons: 0, clickCount: 1 }); await W(500);
    };
    await drag('#mfg-dock .ew-sash', -150); const up = await dock();
    assert.ok(Math.abs(up.h - (a.h + 150)) <= 6 && Math.abs(up.free - (up.view - up.h)) <= 2, 'its edge dragged up 150 px: ' + a.h + ' -> ' + up.h + ', the board framed above it');
    await drag('#print-title', 200); const down = await dock();
    assert.ok(Math.abs(down.h - (up.h - 200)) <= 6, 'its title row dragged down 200 px: ' + up.h + ' -> ' + down.h);
    await open(BOARD); const kept = await dock();
    assert.ok(Math.abs(kept.h - down.h) <= 6, 'kept after a reload: ' + kept.h);
    await drag('#mfg-dock .ew-sash', 2000); const folded = await dock();
    assert.ok(folded.folded && Math.abs(folded.h - folded.title) <= 2 && !folded.table, 'all the way down: its title line only: ' + JSON.stringify(folded));
    await page.shot('t18-dock-folded');
    const s = await page.box('#mfg-dock .ew-sash'); await click(s.x, s.y, { count: 2 }); await W(500);
    const reset = await dock();
    assert.ok(Math.abs(reset.h - a.h) <= 2 && !reset.folded, 'a double click: its height again: ' + reset.h);
    console.log('  the dock ' + a.h + ' of ' + a.view + ' px (' + Math.round(100 * a.h / a.view) + ' %), dragged to ' + up.h + ' and ' + down.h + ', folded to ' + folded.h);
    await page.shot('t18-dock');
  }],
  ['T19 the sliders\' menu: two dropdowns, Group by and Status, change the list at once; Esc closes it, the focus back on the sliders; no big buttons', async () => {
    // (Group by in a small dropdown, never big buttons; Group by and Status behind the sliders icon)
    await desk(); await open(BOARD);
    assert.ok(await js(`!document.querySelector('.mfg-groupby,.mfg-pgbar,.pg-bar,.pg-count,button[data-group]')`), 'no Group by or Status buttons anywhere');
    await press('#mfg-view', 'the sliders');
    await page.until(`!document.getElementById('mfg-viewmenu').hidden`, 'its menu', 5000);
    const m = await js(`(()=>{const m=document.getElementById('mfg-viewmenu'),b=document.getElementById('mfg-view');return {selects:[...m.querySelectorAll('select')].map(s=>[s.closest('label').querySelector('span').textContent,[...s.options].map(o=>o.textContent)]),
      expanded:b.getAttribute('aria-expanded'),focus:document.activeElement?.id,near:Math.abs(m.getBoundingClientRect().right-b.getBoundingClientRect().right)<=24};})()`);
    assert.deepEqual(m.selects, [['Group by', ['None', 'Section', 'Method', 'Region']], ['Status', ['All', 'Needed', 'In stock']]], 'the two dropdowns (20 Dec: no groups by default)');
    assert.ok(m.expanded === 'true' && m.focus === 'mfg-group' && m.near, 'open beside its button, the first dropdown focused: ' + JSON.stringify(m));
    await page.shot('t19-sliders-menu');
    await key('Escape');
    await page.until(`document.getElementById('mfg-viewmenu').hidden && document.activeElement?.id==='mfg-view'`, 'Esc: closed, the focus back on the sliders', 5000);
    const names = () => js(`[...document.querySelectorAll('#print-parts tbody:not([hidden]) .mfg-gname')].map(e=>e.textContent)`);
    if (await grouped() !== 'section') await viewSet('group', 'section');
    const sections = await names();
    await viewSet('group', 'method'); const methods = await names();
    assert.ok(methods.includes('Bought') && methods.includes('Laser cutting') && methods.join() !== sections.join(), 'Group by Method: the methods: ' + methods);
    await viewSet('group', 'region'); const regions = await names();
    assert.ok(regions.includes('China') && regions.join() !== methods.join(), 'Group by Region: the countries: ' + regions);
    await viewSet('group', 'section'); assert.deepEqual(await names(), sections, 'Group by Section again');
    await viewSet('group', 'none'); assert.deepEqual(await names(), [], 'Group by None: one list again');
    const shown = () => js(`[...document.querySelectorAll('#print-parts tr.mfg-row')].filter(r=>r.getClientRects().length).map(r=>r.querySelector('.pg-chip')?.textContent)`);
    const all = await shown();
    await viewSet('status', 'needed'); const needed = await shown();
    assert.ok(needed.length > 0 && needed.length < all.length && needed.every(c => c === 'Needed'), 'Status Needed: those rows only (' + needed.length + ' of ' + all.length + ')');
    await viewSet('status', 'stock'); const stock = await shown();
    assert.ok(stock.length > 0 && stock.every(c => c === 'In stock'), 'Status In stock: those rows only (' + stock.length + ')');
    await viewSet('status', ''); assert.equal((await shown()).length, all.length, 'Status All: every row again');
  }],
  ['T20 Download, a real click: the workbook the Excel link downloaded (Summary, All components, a tab per section)', async () => {
    const dir = await mkdtemp(join(tmpdir(), 'ux-bom-download-'));
    try {
      await desk(); await open(BOARD);
      if (await grouped() !== 'section') await viewSet('group', 'section');
      await page.until(`document.querySelector('#mfg-dock #mfg-xlsx[href][download]')`, 'the Download link ready', 60000);
      await send('Page.setDownloadBehavior', { behavior: 'allow', downloadPath: dir });
      await press('#mfg-xlsx', 'Download');
      let file = null;
      for (let i = 0; i < 100 && !file; i++) { file = (await readdir(dir)).find(f => f.endsWith('.xlsx')); if (!file) await W(200); }
      assert.ok(file && /BOM/.test(file), 'a workbook downloaded: ' + file);
      const files = unzip(await readFile(join(dir, file)));
      const names = [...files['xl/workbook.xml'].matchAll(/<sheet name="([^"]+)"/g)].map(m => unescape(m[1]));
      const sections = [...new Set((await table()).groups.map(g => g.name))];
      assert.deepEqual(names, ['Summary', 'All components', ...sections.map(s => s.replace(/[\[\]:*?/\\]/g, '-').slice(0, 31))], 'its tabs: ' + names.join(', '));
      console.log('  downloaded ' + file + ': ' + names.length + ' tabs');
      await viewSet('group', 'none');          // (20 Dec: the default again)
    } finally { await send('Page.setDownloadBehavior', { behavior: 'default' }).catch(() => {}); await rm(dir, { recursive: true, force: true }); }
  }],
  ['T21 the methods\' cards: All components first, then each method, each with its icon and count; a click chooses one, marked, its list in the dock', async () => {
    // (the manufacturing methods always in view, as cards with icons)
    await desk(); await open(BOARD);
    const methods = (await fetchJSON('/p/folding-board/manufacturing/methods')).methods;
    await page.until(`[...document.querySelectorAll('#ws-manufacturing .mfg-card')].every(c=>c.dataset.count!=null)`, 'every card\'s count', 60000);
    const cards = await js(`[...document.querySelectorAll('#ws-manufacturing .mfg-card')].map(c=>({id:c.id,name:c.textContent,icon:!!c.querySelector('svg path'),count:c.dataset.count,on:c.getAttribute('aria-selected'),w:Math.round(c.getBoundingClientRect().width)}))`);
    assert.deepEqual(cards.map(c => c.name), ['All components', ...methods.map(m => m.name)], 'All components first, then each method');
    assert.ok(cards.every(c => c.icon && /^\d+$/.test(c.count)), 'each card its icon and its count: ' + JSON.stringify(cards));
    assert.ok(cards.every(c => Math.abs(c.w - cards[0].w) <= 1), 'a vertical list of cards, one width');
    assert.deepEqual(cards.filter(c => c.on === 'true').map(c => c.id), ['method-tab-all'], 'All components chosen');
    for (const k of ['laser', 'printing', 'all']) {
      const want = cards.find(c => c.id === 'method-tab-' + k);
      await press('#method-tab-' + k, want.name);
      await page.until(`document.getElementById('manufacturing-panel').dataset.method===${JSON.stringify(k)} && document.querySelector('#method-tab-${k}').getAttribute('aria-selected')==='true' && document.querySelector('#print-parts table.mfg-table')`, want.name + ' chosen', 60000);
      await W(800);
      const got = await js(`({title:document.getElementById('print-title').textContent,rows:document.querySelectorAll('#print-parts tr.mfg-row').length,count:document.querySelector('#method-tab-${k}').dataset.count,
        marked:[...document.querySelectorAll('#ws-manufacturing .mfg-card[aria-selected=true]')].map(c=>c.id),style:getComputedStyle(document.querySelector('#method-tab-${k}')).fontWeight})`);
      assert.deepEqual(got.marked, ['method-tab-' + k], want.name + ': the one card marked');
      assert.equal(got.title, k === 'all' ? 'Components' : 'Components · ' + want.name, want.name + ': the dock\'s title');
      assert.equal(String(got.rows), got.count, want.name + ': its card counts its list\'s rows');
      console.log('  ' + want.name + ': ' + got.rows + ' rows');
    }
    await page.shot('t21-cards');
  }],
  ['T22 the overview: the cost is the table\'s total (All components, a method, and the whole unit still while Find hides rows); delivery and what is still needed agree with the rows; no paragraph', async () => {
    // (an overview of all the components: the cost, the estimated delivery time, the least text possible)
    await desk();
    for (const id of [BOARD, CAM]) {
      await open(id);
      const read = () => js(`(()=>{const num=s=>{const v=parseFloat(String(s).replace(/[^0-9.\\-]/g,''));return isNaN(v)?null:v;},o=[...document.querySelectorAll('#ws-manufacturing .mfg-ov>div')];
        return {keys:o.map(d=>d.dataset.k),cost:num(o.find(d=>d.dataset.k==='cost')?.querySelector('b').textContent),costText:o.find(d=>d.dataset.k==='cost')?.querySelector('b').textContent,
          delivery:o.find(d=>d.dataset.k==='delivery')?.querySelector('b').textContent,needed:o.find(d=>d.dataset.k==='needed')?.textContent||'',
          foot:[...document.querySelectorAll('#print-parts tr.mfg-row')].reduce((s,r)=>s+(+r.dataset.total||0),0),footText:document.querySelector('#print-parts tfoot .mfg-sub')?.textContent,
          rows:document.querySelectorAll('#print-parts tr.mfg-row').length,needRows:document.querySelectorAll('#print-parts tr.mfg-row .pg-status[data-status=needed]').length,
          paragraphs:[...document.querySelectorAll('#manufacturing-panel p')].filter(p=>p.getClientRects().length).map(p=>p.textContent)};})()`);
      const all = await read();
      assert.ok(all.keys[0] === 'cost' && all.keys.length <= 3, id + ': the cost first, at most two more lines: ' + all.keys);
      if (all.footText === '—') assert.equal(all.costText, 'No prices yet', id + ': nothing priced');
      else near(all.cost, all.foot, id + ': the overview\'s cost is the table\'s total');
      assert.ok(!all.delivery || /^(about \d+ days?|\d+\+ days|Not known)$/.test(all.delivery), id + ': the delivery in a few words: ' + all.delivery);
      assert.equal(all.needed ? +/Needed(\d+)/.exec(all.needed)[1] : 0, all.needRows, id + ': what is still needed: its rows (' + all.needed + ')');
      if (all.needed) assert.ok(all.needed.endsWith('of ' + all.rows), id + ': of the list\'s rows: ' + all.needed);
      assert.deepEqual(all.paragraphs, [], id + ': no paragraph in the overview');
      await press('#q', 'Find'); await page.type('screw'); await W(1500);
      const found = await read();
      assert.ok(await js(`document.querySelector('#print-parts tfoot .mfg-gname').textContent==='Total · shown'`), id + ': Find hides rows');
      assert.equal(found.costText, all.costText, id + ': the overview keeps the whole unit\'s cost');
      await js(`(()=>{const q=document.getElementById('q');q.value='';q.dispatchEvent(new Event('input',{bubbles:true}));})()`); await W(1000);
      console.log('  ' + id + ': ' + all.costText + ' · ' + (all.delivery || 'nothing to deliver') + (all.needed ? ' · ' + all.needed : ''));
    }
    await open(BOARD); await press('#method-tab-laser', 'Laser cutting');
    await page.until(`document.getElementById('manufacturing-panel').dataset.method==='laser' && [...document.querySelectorAll('#print-parts tr.mfg-row .mfg-how')].every(e=>e.textContent==='Laser cutting') && document.querySelector('#ws-manufacturing .mfg-ov [data-k=cost]')`, 'the laser list', 90000);
    await W(800);
    const m = await js(`(()=>{const num=s=>{const v=parseFloat(String(s).replace(/[^0-9.\\-]/g,''));return isNaN(v)?null:v;};return {cost:num(document.querySelector('#ws-manufacturing .mfg-ov [data-k=cost] b').textContent),
      foot:[...document.querySelectorAll('#print-parts tr.mfg-row')].reduce((s,r)=>s+(+r.dataset.total||0),0),keys:[...document.querySelectorAll('#ws-manufacturing .mfg-ov>div')].map(d=>d.dataset.k),
      line:!!document.querySelector('#manufacturing-panel .mfg-chosen,#manufacturing-panel .mfg-makers')};})()`);
    near(m.cost, m.foot, 'a method: the overview\'s cost is its subtotal');
    // (13 Dec, later: who makes it sits under the method's card; the overview keeps only cost, delivery and needed)
    assert.ok(!m.line && m.keys.every(k => ['cost', 'delivery', 'needed'].includes(k)), 'a method\'s overview: its numbers only (' + m.keys + ')');
    await page.shot('t22-overview-laser');
  }],
];
const only = process.env.UX_ONLY ? new RegExp(process.env.UX_ONLY) : null;          // (UX_ONLY=<regex>: the tests whose name matches)
const failed = await runTests(page, only ? tests.filter(([name]) => only.test(name)) : tests);
await page.close();
process.exit(failed ? 1 : 0);
