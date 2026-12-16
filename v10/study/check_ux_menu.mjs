// UX cluster 4 (the UX audit of 9 Dec): one context menu, one display state (the HUD chip, Show all, the Esc chain), the full keys.
//   node v10/study/check_ux_menu.mjs <scratch-dashboard-url> [project-id: the kart fixture]
// It opens the remove confirmation but always cancels it (no POST). Run it against a scratch dashboard, never :8765. Every test also asserts zero page exceptions.
import assert from 'node:assert/strict';
import { ALT, CTRL, FIXTURES, args, installReader, launch, readPixels, runTests, sleep, viewer } from './ux_cdp.mjs';

const { base, project } = args('check_ux_menu.mjs');
const page = await launch();
const { js, click, key } = page;
const url = base + '/p/' + project + '/';
const rowAt = (label, rows = '#tl .tr', name = '.tn') => js(`(()=>{const r=[...document.querySelectorAll(${JSON.stringify(rows)})].find(r=>(r.querySelector(${JSON.stringify(name)})||r).textContent.trim().startsWith(${JSON.stringify(label)}));
  if(!r)return null;r.scrollIntoView({block:'center'});const b=(r.querySelector(${JSON.stringify(name)})||r).getBoundingClientRect();return [b.x+Math.min(30,b.width/2),b.y+b.height/2];})()`);
// (12 Dec: the BOM merged into Manufacturing) the BOM is Manufacturing's All components: its rows are its table's name buttons
const BOM_ROWS = '#print-parts button[data-members]';
async function toBom() {
  if ((await js('BoardViewer.ws()')) !== 'manufacturing') await js(`BoardViewer.setWs('manufacturing')`);
  await page.until(`document.querySelector('#method-tab-all')`, 'the methods', 60000);
  if (!(await js(`document.getElementById('manufacturing-panel').dataset.method==='all'`))) await js(`document.querySelector('#method-tab-all').click()`);
  await page.until(`document.querySelector('#print-parts table.mfg-table[aria-label="All components"]')`, 'the bill of materials', 90000); await sleep(500);
}
const menu = () => js(`(()=>{const m=document.querySelector('#component-menu:not([hidden])');if(!m)return null;return {label:m.querySelector('.menu-label')?.textContent,
  items:[...m.querySelectorAll('button[data-cmd]')].map(b=>({cmd:b.dataset.cmd,name:(b.querySelector('.mi-name')||b).textContent.trim(),key:b.querySelector('kbd')?.textContent||'',checked:b.getAttribute('aria-checked'),disabled:b.disabled})),
  radius:getComputedStyle(m).borderRadius};})()`);
const partCmds = m => m.items.map(i => i.cmd).filter(c => c !== 'findInTree' && c !== 'chat');          // (11 Dec: the chat is the title row's icon; no Find in tree)
const hud = () => js(`document.getElementById('hidn').hidden?'':document.getElementById('hidn').textContent.replace(/\\s+/g,' ').trim()`);
// the triad's lines against the projected world axes: [{axis, triad:[dx,dy], screen:[dx,dy], len}] (unit vectors; len: the axis' length on the screen, px)
const triadVsAxes = () => js(`(()=>{const AX=['#e0322b','#22a04b','#2f6fe0'],c=BoardViewer.cam.target,L=BoardViewer.cam.dist*0.12,o=BoardViewer.toScreen(c);
  return [...document.querySelectorAll('#triad line')].map(l=>{const i=AX.indexOf(l.getAttribute('stroke')),e=[0,0,0];e[i]=1;const q=BoardViewer.toScreen([c[0]+e[0]*L,c[1]+e[1]*L,c[2]+e[2]*L]),
    d=[q[0]-o[0],q[1]-o[1]],n=Math.hypot(d[0],d[1]),t=[+l.getAttribute('x2'),+l.getAttribute('y2')],m=Math.hypot(t[0],t[1]);
    return {axis:'XYZ'[i],triad:m?[t[0]/m,t[1]/m]:[0,0],screen:n?[d[0]/n,d[1]/n]:[0,0],len:n,tlen:m};});})()`);

const tests = [
  ['empty canvas: Fit all, Home, Show all, Section and Orthographic', async () => {
    await page.goto(url);
    const empty = await js(viewer.empty);
    assert.ok(empty, 'an empty spot on the canvas');
    await click(empty[0], empty[1], { button: 'right' });
    const m = await menu();
    assert.ok(m, 'a menu opens');
    for (const want of ['Fit all', 'Home', 'Show all', 'Section', 'Orthographic']) assert.ok(m.items.some(i => i.name === want), want + ' in ' + m.items.map(i => i.name));
    assert.equal(m.radius, '2px', '2 px corners');
    assert.equal(m.items.find(i => i.cmd === 'fit').key, 'F', 'the key hint');
    await key('ArrowDown'); await key('End');
    assert.equal(await js(`document.activeElement.dataset.cmd`), m.items.at(-1).cmd, 'End reaches the last item');
    await key('Home');
    assert.equal(await js(`document.activeElement.dataset.cmd`), m.items[0].cmd, 'Home the first');
    await key('Escape');
    assert.equal(await menu(), null, 'Esc closes it');
  }],
  ['a tree row, a BOM row (12 Dec: Manufacturing\'s All components) and a part in 3D: the same part items in the same order', async () => {
    const r = await rowAt('Backrest');
    await click(r[0], r[1], { button: 'right' });
    const tree = await menu();
    const bad = await js(`(()=>{const b=document.querySelector('#component-menu .remove-project-components'),t=document.createElement('i');t.style.color='var(--bad)';document.body.append(t);
      const want=getComputedStyle(t).color;t.remove();const sep=b&&b.previousElementSibling;return {color:b&&getComputedStyle(b).color,want,apart:!!sep&&sep.getAttribute('role')==='separator'};})()`);
    assert.ok(bad.color && bad.color === bad.want && bad.apart, 'Remove apart, in --bad: ' + JSON.stringify(bad));
    await key('Escape');
    const parts = await js(viewer.parts), at = parts['backrest'] || Object.values(parts)[0];
    await click(at[0], at[1], { button: 'right' });
    const canvas = await menu(); await key('Escape');
    await toBom();
    const b = await rowAt('Backrest', BOM_ROWS, '.mfg-name');
    await click(b[0], b[1], { button: 'right' });
    const bom = await menu(); await key('Escape');
    await js(`BoardViewer.setWs('design')`); await sleep(400);
    console.log('  ' + partCmds(tree).join(' · ') + '  |  canvas adds: ' + canvas.items.map(i => i.cmd).filter(c => !partCmds(tree).includes(c)));
    assert.deepEqual(partCmds(canvas), partCmds(tree), 'canvas = tree');
    assert.deepEqual(partCmds(bom), partCmds(tree), 'BOM = tree');
    assert.deepEqual(partCmds(tree).slice(0, 5), ['fit', 'xray', 'transparent', 'isolate', 'hide'], 'Fit, X-ray, Transparent, Isolate, Hide first');
    assert.ok(!canvas.items.some(i => i.cmd === 'findInTree'), '11 Dec: no Find in tree (a click in 3D already selects the part in the tree)');
    assert.ok(tree.items.some(i => i.cmd === 'chat') && canvas.items.some(i => i.cmd === 'chat'), 'the chat icon in the menu\'s title row');
    assert.deepEqual(['xray', 'transparent', 'isolate', 'hide'].map(c => tree.items.find(i => i.cmd === c).key), ['X', 'T', 'I', 'H'], 'key hints');
  }],
  ['a tree-row menu that changed the selection stays open (1.5 s later) on its own row; a shortcut letter closes it, then acts', async () => {
    await page.goto(url); await key('Escape');
    const r = await rowAt('Floor pan');
    const top0 = await js(`[...document.querySelectorAll('#tl .tr')].find(r=>r.querySelector('.tn').textContent.startsWith('Floor pan')).getBoundingClientRect().top`);
    await click(r[0], r[1], { button: 'right' });
    assert.deepEqual(await js('BoardViewer.selection()'), ['floor'], 'the right click made the row the selection');
    await sleep(1500);
    assert.ok(await menu(), 'the menu is still open 1.5 s later');
    const at = await js(`(()=>{const m=document.getElementById('component-menu').getBoundingClientRect(),row=document.querySelector('#tl .tr.menu-target').getBoundingClientRect();return {menuTop:m.top,menuLeft:m.left,rowTop:row.top,rowBottom:row.bottom};})()`);
    assert.ok(Math.abs(at.rowTop - top0) <= 1, 'the row stayed where it was clicked: ' + JSON.stringify({ top0, ...at }));
    assert.ok(at.menuTop >= at.rowTop - 1 && at.menuTop <= at.rowBottom + 1 && Math.abs(at.menuLeft - r[0]) <= 2, 'the menu opens at the click point on its row: ' + JSON.stringify(at));
    await key('h');
    assert.equal(await menu(), null, 'H closed the menu');
    assert.deepEqual(await js('BoardViewer.hidden()'), ['floor'], '... and hid the selection');
    await js('document.body.focus()'); await key('a');
  }],
  ['isolate: the HUD reads ISOLATED; A shows all; I then Esc twice leaves isolate', async () => {
    await page.goto(url);
    const r = await rowAt('Axle beam ply') || await rowAt('Axle beam lower ply'); await click(r[0], r[1]);
    assert.equal((await js('BoardViewer.selection()')).length, 4, '4 parts selected');
    await key('i');
    assert.match(await hud(), /ISOLATED · 4/, 'the HUD: ' + await hud());
    const away = await js(`(()=>{const rows=[...document.querySelectorAll('#tl .tr.tk')].filter(r=>!/Axle beam/.test(r.textContent));return [rows.length,rows.filter(r=>r.classList.contains('iso-off')).length];})()`);
    assert.ok(away[0] > 0 && away[1] === away[0], 'rows isolated away are greyed: ' + away[1] + ' of ' + away[0]);
    await key('h');
    await key('a');
    assert.deepEqual([await js('BoardViewer.isolated()'), await js('BoardViewer.hidden()')], [[], []], 'A: nothing isolated, nothing hidden');
    assert.equal(await hud(), '', 'no chip');
    await key('i');
    assert.equal((await js('BoardViewer.isolated()')).length, 4);
    await key('Escape');
    assert.equal((await js('BoardViewer.selection()')).length, 0, 'the first Esc clears the selection');
    await key('Escape');
    assert.deepEqual(await js('BoardViewer.isolated()'), [], 'the second Esc leaves isolate');
  }],
  ['X-ray on: the menu ticks X-ray with a visible check; the HUD reads X-RAY · EXIT and exits it', async () => {
    const r = await rowAt('Backrest'); await click(r[0], r[1]);
    await key('x');
    assert.match(await hud(), /X-RAY EXIT|X-RAY · EXIT|X-RAYEXIT/, 'the HUD: ' + await hud());
    const r2 = await rowAt('Backrest'); await click(r2[0], r2[1], { button: 'right' });
    const check = await js(`(()=>{const b=document.querySelector('#component-menu [data-cmd=xray]'),s=b.querySelector('.mi-lead svg'),st=getComputedStyle(s);return {checked:b.getAttribute('aria-checked'),visible:st.visibility==='visible'&&st.display!=='none'&&s.getBoundingClientRect().width>0,weight:getComputedStyle(b).fontWeight};})()`);
    assert.deepEqual(check, { checked: 'true', visible: true, weight: '500' }, 'X-ray ticked');
    // (11 Dec: the icons kept) an inactive item shows its own icon, not lit
    const idle = await js(`(()=>{const b=document.querySelector('#component-menu [data-cmd=transparent]'),s=b.querySelector('.mi-lead svg'),st=getComputedStyle(s);return {checked:b.getAttribute('aria-checked'),visible:st.visibility==='visible'&&st.display!=='none'&&s.getBoundingClientRect().width>0,lit:getComputedStyle(b).fontWeight==='500'};})()`);
    assert.deepEqual(idle, { checked: 'false', visible: true, lit: false }, 'an inactive item shows its icon, not lit');
    await key('Escape');
    const exit = await page.box('#showall'); await click(exit.x, exit.y);
    assert.equal(await js('BoardViewer.xset()'), false, 'EXIT leaves X-ray');
  }],
  ['? opens the shortcut sheet; Esc closes it', async () => {
    await js('document.activeElement.blur()');
    await key('?', 8);
    const sheet = await js(`(()=>{const d=document.getElementById('keys-sheet');return d&&d.open?[...d.querySelectorAll('kbd')].map(k=>k.textContent):null;})()`);
    assert.ok(sheet, 'a dialog opens');
    for (const k of ['H', 'T', 'X', 'I', 'F', 'A', 'S', 'P', 'Del']) assert.ok(sheet.includes(k), k + ' listed: ' + sheet);
    await key('Escape');
    assert.equal(await js(`document.getElementById('keys-sheet').open`), false, 'Esc closes it');
  }],
  ['Delete opens the existing remove confirmation; Cancel sends nothing', async () => {
    assert.equal(await js('BOARD.project.revision===BOARD.project.head'), true, 'the head revision');
    const r = await rowAt('Backrest'); await click(r[0], r[1]);
    const before = page.requests.length;
    await key('Delete');
    assert.ok(await js(`!!document.querySelector('dialog[open][aria-label="Remove components"]')`), 'the remove confirmation is open');
    const cancel = await js(`(()=>{const b=[...document.querySelectorAll('dialog[open] button')].find(b=>b.textContent==='Cancel');const r=b.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2];})()`);
    await click(cancel[0], cancel[1]); await sleep(400);
    assert.equal(await js(`!!document.querySelector('dialog[open]')`), false, 'closed');
    const writes = page.requests.slice(before).filter(q => q.method !== 'GET');
    assert.deepEqual(writes, [], 'no request but GET');
    assert.deepEqual(await js('BoardViewer.selection()'), ['backrest'], 'the selection stays');
    // the key works in Design only: in the BOM (Manufacturing's All components), Delete does nothing and the menu's Remove shows no key
    await toBom();
    const n = page.requests.length;
    await js('document.body.focus()'); await key('Delete');
    assert.equal(await js(`!!document.querySelector('dialog[open]')`), false, 'Delete in the BOM opens nothing');
    const b = await rowAt('Backrest', BOM_ROWS, '.mfg-name');
    await click(b[0], b[1], { button: 'right' });
    assert.equal(await js(`document.querySelector('#component-menu [data-cmd=remove] kbd')?.textContent||''`), '', 'the BOM menu\'s Remove shows no Del');
    assert.equal(await js(`getComputedStyle(document.querySelector('#print-parts button.menu-target')).boxShadow`), await js(`(()=>{const e=document.createElement('i');e.style.boxShadow='inset 0 0 0 1px var(--sel-edge)';document.body.append(e);const v=getComputedStyle(e).boxShadow;e.remove();return v;})()`), 'the BOM row the menu is for is marked');
    await key('Escape');
    assert.deepEqual(page.requests.slice(n).filter(q => q.method !== 'GET'), [], 'still nothing sent');
    await js(`BoardViewer.setWs('design')`); await sleep(400);
  }],
  ['tooltips name the command and its key; chevrons say Expand or Collapse; the XYZ triad follows the camera', async () => {
    assert.match(await js(`document.querySelector('[data-tool=measure]').title`), /· M$/, 'Measure · M');
    assert.equal(await js(`document.querySelector('[data-tool=move]').title`), 'Move · G');
    assert.equal(await js(`document.getElementById('secb').title`), 'Section · S');
    assert.match(await js(`document.getElementById('pundo').title`), /^Undo · (⌘Z|Ctrl\+Z)$/, 'Markup\'s Undo reads like the other tooltips');          // (10 Dec, round 2: it read 'Undo (Cmd/Ctrl-Z)')
    assert.match(await js(`document.getElementById('predo').title`), /^Redo · (⇧⌘Z|Ctrl\+Shift\+Z, Ctrl\+Y)$/, 'Markup\'s Redo too (off a Mac it names Ctrl+Y as well)');
    assert.match(await js(`document.querySelector('#tl .tr [data-do=hide]').title`), /^(Hide|Show) · H$/, 'the eye');
    assert.match(await js(`document.querySelector('#tl .tr .tt[data-do=open]').getAttribute('aria-label')`), /^(Expand|Collapse)$/);
    const t0 = await js(`document.getElementById('triad').innerHTML`);
    assert.ok(/<text[^>]*>X<\/text>/.test(t0) && /<text[^>]*>Y<\/text>/.test(t0) && /<text[^>]*>Z<\/text>/.test(t0), 'X, Y and Z');
    const box = await page.box('#triad'), c = await js(viewer.canvas);
    assert.ok(box && box.width >= 38 && box.left - c.left < 30 && c.top + c.height - (box.top + box.height) < 200, 'about 40 px at the bottom left: ' + JSON.stringify(box));
    // a real orbit drag: each line points where its world axis points on the screen
    const c0 = await js(viewer.canvas), x = c0.left + c0.width * 0.5, y = c0.top + c0.height * 0.5;
    await page.mouse('mouseMoved', x, y); await page.mouse('mousePressed', x, y, { button: 'left', buttons: 1, clickCount: 1 });
    for (let i = 1; i <= 6; i++) { await page.mouse('mouseMoved', x + 22 * i, y + 9 * i, { button: 'left', buttons: 1 }); await sleep(60); }
    await page.mouse('mouseReleased', x + 132, y + 54, { button: 'left', buttons: 0, clickCount: 1 }); await sleep(500);
    await js('BoardViewer.redraw()'); await sleep(200);
    assert.notEqual(await js(`document.getElementById('triad').innerHTML`), t0, 'it turns with the camera');
    const axes = await triadVsAxes(), longest = Math.max(...axes.map(a => a.len));
    console.log('  ' + axes.map(a => a.axis + ' ' + a.triad.map(v => v.toFixed(2)) + ' vs ' + a.screen.map(v => v.toFixed(2))).join('  '));
    assert.equal(axes.length, 3, 'three lines');
    for (const a of axes) if (a.len > 0.3 * longest) assert.ok(a.triad[0] * a.screen[0] + a.triad[1] * a.screen[1] > Math.cos(15 * Math.PI / 180), a.axis + ' points along its axis: ' + JSON.stringify(a));
    await js(`document.getElementById('vhome').click()`); await sleep(500); await page.until(viewer.idle, 'the flight home', 5000);
  }],
  ['the floor grid draws its two world axes in the triad\'s colours; P toggles Markup', async () => {
    await page.mouse('mouseMoved', 3, 3); await installReader(page);
    const z = await js(`BOARD.project?.upAxis==='Z'`), c = await js(viewer.canvas);
    const pts = await js(`(()=>{const out={x:[],o:[]},z=${z},cv=BoardViewer.canvas;for(let k=-12;k<=12;k++){if(!k)continue;const t=k*BoardViewer.cam.dist*0.025;
      for(const [key,w] of [['x',[t,0,0]],['o',z?[0,t,0]:[0,0,t]]]){const q=BoardViewer.toScreen(w);if(q&&q[0]>4&&q[1]>4&&q[0]<cv.clientWidth-4&&q[1]<cv.clientHeight-4&&!BoardViewer.raycast(q[0],q[1])&&document.elementFromPoint(${c.left}+q[0],${c.top}+q[1])===cv)out[key].push(q.map(Math.round));}}return out;})()`);
    const img = await readPixels(page, { x: 0, y: 0, w: c.width, h: c.height });
    const hue = (q, ch) => { for (let dy = -1; dy <= 1; dy++) for (let dx = -1; dx <= 1; dx++) { const p = img.at(q[0] + dx, q[1] + dy); if (p && p[ch] - Math.max(...p.filter((_, i) => i !== ch)) > 25) return true; } return false; };
    const red = pts.x.filter(q => hue(q, 0)).length, other = pts.o.filter(q => hue(q, z ? 1 : 2)).length;
    console.log('  X axis: ' + red + ' of ' + pts.x.length + ' points red; ' + (z ? 'Y' : 'Z') + ' axis: ' + other + ' of ' + pts.o.length + (z ? ' green' : ' blue'));
    assert.ok(pts.x.length >= 3 && red >= Math.ceil(pts.x.length / 2), 'the X axis line is red');
    assert.ok(pts.o.length >= 3 && other >= Math.ceil(pts.o.length / 2), 'the other floor axis line has its colour');
    assert.equal(await js(`document.getElementById('pen').title`), 'Markup · P');
    await js('document.activeElement.blur()'); await key('p');
    assert.equal(await js(`document.getElementById('pen').getAttribute('aria-pressed')`), 'true', 'P: the pen on');
    await key('p');
    assert.equal(await js(`document.getElementById('pen').getAttribute('aria-pressed')`), 'false', 'P again: off');
  }],
  ['at 820 px and on a phone the triad stays clear of the workspace select and the tools', async () => {
    for (const [w, h] of [[820, 800], [390, 844]]) {
      await page.send('Emulation.setDeviceMetricsOverride', { width: w, height: h, deviceScaleFactor: 1, mobile: w < 500 }); await sleep(900);
      const t = await js(`(()=>{const t=document.getElementById('triad').getBoundingClientRect(),hit=document.elementFromPoint(t.x+t.width/2,t.y+t.height/2);
        const near=[...document.querySelectorAll('#as-mobile,#vt button,#vt [data-tool]')].filter(e=>{const r=e.getBoundingClientRect();return r.width&&r.height;});
        const covers=near.filter(e=>{const r=e.getBoundingClientRect();return !(t.bottom<=r.top||t.top>=r.bottom||t.right<=r.left||t.left>=r.right);}).map(e=>e.id||e.dataset.tool||e.tagName);
        return {box:[t.x,t.y,t.width,t.height].map(Math.round),hit:hit===BoardViewer.canvas,covers,shown:getComputedStyle(document.getElementById('triad')).display!=='none',neighbours:near.length};})()`);
      assert.ok(t.neighbours > 0, w + ' px: the select or tools to keep clear of are on the screen: ' + JSON.stringify(t));
      assert.ok(t.shown && t.hit && !t.covers.length, w + ' px: ' + JSON.stringify(t));
    }
    await page.send('Emulation.setDeviceMetricsOverride', { width: page.width, height: page.height, deviceScaleFactor: 1, mobile: false }); await sleep(600);
  }],
  ['S toggles the section; the menu ticks it', async () => {
    await key('Escape');
    await js('document.activeElement.blur()');
    await key('s'); assert.equal(await js('BoardViewer.sec.on'), true, 'S: on');
    const empty = await js(viewer.empty); await click(empty[0], empty[1], { button: 'right' });
    assert.equal((await menu()).items.find(i => i.cmd === 'section').checked, 'true');
    await key('Escape'); await js('document.activeElement.blur()');
    await key('s'); assert.equal(await js('BoardViewer.sec.on'), false, 'S: off');
  }],
  // (10 Dec, round 2) a menu stayed open, on a spot the zoom had moved, while the wheel zoomed the view
  ['a wheel zoom closes the part menu, the canvas menu and the list under the cursor', async () => {
    await page.goto(url); await key('Escape');
    const parts = await js(viewer.parts), at = parts['backrest'] || Object.values(parts)[0];
    assert.ok(at, 'a part on the canvas');
    // the wheel over the canvas beside the open popup (over the popup it scrolls the popup): the view zooms and the popup closes
    const wheel = async (popup, dy) => {
      const q = await js(`(()=>{const m=document.querySelector(${JSON.stringify(popup)}).getBoundingClientRect(),c=BoardViewer.canvas.getBoundingClientRect();
        for(const [x,y] of [[m.left-30,m.top+10],[m.right+30,m.top+10],[m.left+20,m.top-30],[m.left+20,m.bottom+30]])if(document.elementFromPoint(x,y)===BoardViewer.canvas)return [x,y];return null;})()`);
      assert.ok(q, 'a canvas point beside ' + popup);
      const d0 = await js('BoardViewer.cam.dist');
      await page.mouse('mouseMoved', q[0], q[1]); await page.mouse('mouseWheel', q[0], q[1], { deltaX: 0, deltaY: dy }); await sleep(250);
      assert.notEqual(await js('BoardViewer.cam.dist'), d0, 'the wheel zoomed the view');
    };
    await click(at[0], at[1], { button: 'right' });
    assert.ok(await menu(), 'the part menu is open');
    await wheel('#component-menu', -120);
    assert.equal(await menu(), null, 'the wheel closed the part menu');
    const empty = await js(viewer.empty); assert.ok(empty, 'an empty spot on the canvas');
    await click(empty[0], empty[1], { button: 'right' });
    assert.ok(await menu(), 'the canvas menu is open');
    await wheel('#component-menu', 120);
    assert.equal(await menu(), null, 'the wheel closed the canvas menu');
    const p2 = Object.values(await js(viewer.parts))[0];
    await click(p2[0], p2[1], { modifiers: ALT });
    assert.ok(await js(`!document.getElementById('depth-menu').hidden`), 'Alt-click: the list under the cursor');
    await wheel('#depth-menu', -120);
    assert.ok(await js(`document.getElementById('depth-menu').hidden`), 'the wheel closed the list');
  }],
  // (10 Dec, round 2) with no parts, every key returned early although the empty-canvas menu offers Section
  ['a project with no parts: ? opens the shortcut sheet, S toggles the section, the canvas menu ticks it', async () => {
    await page.goto(base + '/p/' + FIXTURES.empty + '/', 'window.BoardViewer && BoardViewer.ready && BoardViewer.canvas.clientWidth');
    assert.equal(await js('BoardViewer.parts.length'), 0, 'the empty project has no parts');
    await js('document.activeElement && document.activeElement.blur && document.activeElement.blur()');
    await key('?', 8);
    assert.ok(await js(`!!document.getElementById('keys-sheet')?.open`), '? opens the sheet');
    await key('Escape');
    assert.equal(await js(`document.getElementById('keys-sheet').open`), false, 'Esc closes it');
    await key('s'); assert.equal(await js('BoardViewer.sec.on'), true, 'S: on');
    const c = await js(viewer.canvas); await click(c.left + c.width / 2, c.top + c.height / 2, { button: 'right' });
    const m = await menu();
    assert.ok(m && m.items.find(i => i.cmd === 'section')?.checked === 'true', 'the empty canvas menu ticks Section: ' + JSON.stringify(m && m.items.map(i => i.cmd + '=' + i.checked)));
    await key('Escape'); await js('document.activeElement && document.activeElement.blur && document.activeElement.blur()');
    await key('s'); assert.equal(await js('BoardViewer.sec.on'), false, 'S: off');
  }],
  // (10 Dec, round 3) Markup's Redo tooltip lost 'Ctrl-Y' when it took the SHORTCUTS map's format ('Redo · Ctrl+Shift+Z'), though Ctrl+Y redoes off a Mac (work8.js)
  ['off a Mac: Markup\'s Redo and the shortcut sheet name Ctrl+Y as well, and Ctrl+Y redoes a stroke', async () => {
    const ua = await js('navigator.userAgent'), platform = await js('navigator.platform'), win = { userAgent: ua.replace(/\([^)]*\)/, '(Windows NT 10.0; Win64; x64)'), platform: 'Win32', userAgentMetadata: { platform: 'Windows', platformVersion: '10.0.0', architecture: 'x86', model: '', mobile: false } };
    await page.send('Emulation.setUserAgentOverride', win);
    try {
      await page.goto(url); await key('Escape');
      assert.ok(await js('!/mac|iphone|ipad/i.test(navigator.userAgentData?.platform || navigator.platform)'), 'the page sees no Mac');
      assert.equal(await js(`document.getElementById('pundo').title`), 'Undo · Ctrl+Z');
      assert.equal(await js(`document.getElementById('predo').title`), 'Redo · Ctrl+Shift+Z, Ctrl+Y');
      assert.equal(await js(`document.getElementById('predo').getAttribute('aria-keyshortcuts')`), 'Control+Shift+Z Meta+Shift+Z Control+Y');
      await js('document.activeElement && document.activeElement.blur && document.activeElement.blur()'); await key('?', 8);
      assert.ok(await js(`[...document.querySelectorAll('#keys-sheet tr')].some(r=>r.textContent==='Ctrl+Shift+Z, Ctrl+YRedo')`), 'the ? sheet names Ctrl+Y for Redo');
      await key('Escape');
      await js('document.activeElement && document.activeElement.blur && document.activeElement.blur()'); await key('p');
      assert.equal(await js(`document.getElementById('pen').getAttribute('aria-pressed')`), 'true', 'P: the pen on');
      const c = await js(viewer.canvas), x = c.left + c.width * 0.35, y = c.top + c.height * 0.3;
      await page.mouse('mouseMoved', x, y); await page.mouse('mousePressed', x, y, { button: 'left', buttons: 1, clickCount: 1 });
      for (let i = 1; i <= 6; i++) await page.mouse('mouseMoved', x + 15 * i, y + 8 * i, { button: 'left', buttons: 1 });
      await page.mouse('mouseReleased', x + 90, y + 48, { button: 'left', buttons: 0, clickCount: 1 }); await sleep(200);
      assert.equal(await js('BoardWork.marks()'), 1, 'one stroke drawn');
      await key('z', CTRL); assert.equal(await js('BoardWork.marks()'), 0, 'Ctrl+Z takes it back');
      await key('y', CTRL); assert.equal(await js('BoardWork.marks()'), 1, 'Ctrl+Y brings it back');
      await key('Escape'); assert.equal(await js(`document.getElementById('pen').getAttribute('aria-pressed')`), 'false', 'Esc: the pen off');
    } finally { await page.send('Emulation.setUserAgentOverride', { userAgent: ua, platform }); }
  }]
];
try { process.exitCode = await runTests(page, tests) ? 1 : 0; }
finally { await page.close(); }
