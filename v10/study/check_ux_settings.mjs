// (11 Dec evening) The delivery location is set in Settings: a click on it opens its own tab of the Settings pop-up; every setting has a tab there.
// S1 Settings shows its settings in TABS: one row of tabs at its top (Gabarito capitals), one tab's content at a time, one short row per setting (a label
//    and its control), no paragraph; the light/dark switch in its title row; it fits 1440x900 without scrolling where it can.
// S2 One way to open Settings at a tab, used wherever a setting is edited: BoardSettings.open(tab) and #settings=<tab>; the BOM's delivery pencil opens
//    DELIVERY (its country focused; no destination dialog any more); Manufacturing's titles' settings icons open WORKSHOP at their method's tab (13 Dec night: Your machines, Suppliers)
//    focused; the stress run's settings icon opens COMPUTE over it; the Projects page's Workshop settings opens WORKSHOP over that page.
// S3 The dialog standard holds (modal over a dimmed page; X, Esc and a click outside close it; the focus back on what opened it); the tab last used is
//    remembered on this device; on a phone it fills the screen and its tabs scroll sideways.
// Real pointer input (CDP mouse events at the element boxes, a real wheel on the tab row) and real keys; every test also asserts zero page exceptions.
// Two pictures (SETTINGS_SHOTS or UI_SCREENSHOTS): Settings at DELIVERY (light, 1440x900) and at WORKSHOP (dark, 390x844). Reads only: nothing is saved.
//   node v10/study/check_ux_settings.mjs <scratch-dashboard-url>
import assert from 'node:assert/strict';
import { CMD, FIXTURES, args, launch, runTests, sleep } from './ux_cdp.mjs';

const { base, board } = args('check_ux_settings.mjs');          // (13 Dec: the board at its project path, /p/folding-board/)
const CAM = FIXTURES.camera, TRAY = FIXTURES.tray;
const page = await launch({ shots: process.env.SETTINGS_SHOTS || process.env.UI_SCREENSHOTS });
const js = e => page.js(e), key = (k, m) => page.key(k, m);
const until = (e, what, ms = 30000) => page.until(e, what, ms);
const SET = 'document.querySelector("dialog.setp[open]")';
async function toBom() {          // (12 Dec: the BOM merged into Manufacturing) Manufacturing on All components, the bill of materials
  await until(`!!document.querySelector('#method-tab-all')`, 'the methods', 60000);
  if (!(await js(`document.getElementById('manufacturing-panel').dataset.method==='all'`))) await press(`document.querySelector('#method-tab-all')`, 'All components');
  await until(`!!document.querySelector('#print-parts table.mfg-table[aria-label="All components"]')`, 'the bill of materials', 90000);
}
async function press(expr, what) {                                    // a real click at the centre of the element the expression finds
  const at = await js(`(()=>{const e=${expr};if(!e)return null;e.scrollIntoView({block:'nearest',inline:'nearest'});const r=e.getBoundingClientRect();return r.width?[r.x+r.width/2,r.y+r.height/2]:null;})()`);
  assert.ok(at, what + ': on screen'); await page.click(at[0], at[1]);
}
const FORCE_AT = `(()=>{const o=document.getElementById('gz').getBoundingClientRect(),pts=[];for(const g of document.querySelectorAll('#gz .lfoot')){const c=g.querySelector('.lgrip'),l=g.querySelector('.lgrab');if(c)pts.push([o.left+c.cx.baseVal.value,o.top+c.cy.baseVal.value]);if(l)for(let k=1;k<10;k++)pts.push([o.left+l.x1.baseVal.value+(l.x2.baseVal.value-l.x1.baseVal.value)*k/10,o.top+l.y1.baseVal.value+(l.y2.baseVal.value-l.y1.baseVal.value)*k/10]);}
  return pts.find(q=>{const e=document.elementFromPoint(q[0],q[1]);return !!e&&!!e.closest&&!!e.closest('#gz .lfoot [data-g="f"]');})||null;})()`;          // (a force where it is on top: a task's circle may sit on the deck)
// (13 Dec) the bar over the 3D that runs this case shows once a force moved: a real drag of one (the other way when its deck's end stops it)
async function moveForce() {
  for (const [dx, dy] of [[36, 14], [-36, -14]]) {
    const at = await js(FORCE_AT); assert.ok(at, 'a force to take on the model');
    await page.mouse('mouseMoved', at[0], at[1]); await sleep(100);
    await page.mouse('mousePressed', at[0], at[1], { button: 'left', buttons: 1, clickCount: 1 });
    for (let k = 1; k <= 8; k++) { await page.mouse('mouseMoved', at[0] + dx * k / 8, at[1] + dy * k / 8, { button: 'left', buttons: 1 }); await sleep(30); }
    await page.mouse('mouseReleased', at[0] + dx, at[1] + dy, { button: 'left', buttons: 0, clickCount: 1 }); await sleep(400);
    if (await js(`!document.getElementById('le-bar').hidden`)) return;
  }
  await until(`!document.getElementById('le-bar').hidden`, 'a force moved: the force bar', 10000);
}
const tabEl = id => `document.querySelector('dialog.setp[open] .set-tabs [data-tab="${id}"]')`;
async function gear() { await press(`document.getElementById('psetb')`, 'the gear'); await until(`!!${SET} && !!${SET}.querySelector('.set-tabs [aria-selected="true"]')`, 'Settings with its tabs', 15000); }
async function tab(id) { await press(tabEl(id), 'the ' + id + ' tab'); await until(`${tabEl(id)}?.getAttribute('aria-selected')==='true' && !document.getElementById('set-panel-${id}').hidden`, id + ' shown'); }
async function closed(what) { await until(`!document.querySelector('dialog.setp')`, what, 8000); }
const state = () => js(`(()=>{const d=${SET};if(!d)return null;const sel=d.querySelector('.set-tabs [aria-selected="true"]');
  const vis=[...d.querySelectorAll('.set-panel')].filter(p=>!p.hidden && p.getClientRects().length).map(p=>p.dataset.panel);
  return {tab:sel&&sel.dataset.tab,visible:vis,focus:document.activeElement&&(document.activeElement.id||document.activeElement.tagName),modal:d.matches(':modal'),std:d.classList.contains('bd-dialog'),nested:d.classList.contains('bd-nested'),
    alpha:((getComputedStyle(d,'::backdrop').backgroundColor.match(/[\\d.]+/g)||[]).map(Number)[3])||0};})()`);
const alive = () => page.goto(board);

const failed = await runTests(page, [
  ['S1 Settings is in tabs: one row at its top (Gabarito capitals), one tab at a time, one short row per setting, no paragraph; it fits 1440x900', async () => {
    await alive(); await js(`localStorage.setItem('folding-board-theme','light')`); await page.reload();
    await gear();
    const t = await js(`(()=>{const d=${SET},row=d.querySelector('.set-tabs'),head=d.querySelector('.set-head'),body=d.querySelector('.set-body'),tabs=[...row.querySelectorAll('[role=tab]')];
      const c=getComputedStyle(tabs[0]);return {labels:tabs.map(b=>b.innerText.trim()),font:c.fontFamily,up:c.textTransform,role:row.getAttribute('role'),
        tops:[...new Set(tabs.map(b=>Math.round(b.getBoundingClientRect().top)))],rowTop:row.getBoundingClientRect().top,headBottom:head.getBoundingClientRect().bottom,bodyTop:body.getBoundingClientRect().top,
        theme:!!head.querySelector('[data-th=light]') && !!head.querySelector('[data-th=dark]'),rect:(r=>[r.left,r.top,r.width,r.height])(d.getBoundingClientRect())};})()`);
    assert.equal(t.role, 'tablist', 'one row of tabs');
    for (const want of ['AGENTS', 'DISPLAY', 'DELIVERY', 'WORKSHOP', 'COMPUTE', 'DEVICES']) assert.ok(t.labels.includes(want), want + ' tab: ' + t.labels);
    assert.ok(/Gabarito/.test(t.font) && t.up === 'uppercase', 'the tabs in Gabarito capitals: ' + t.font + ' ' + t.up);
    assert.equal(t.tops.length, 1, 'the tabs in one row');
    assert.ok(t.rowTop >= t.headBottom - 1 && t.bodyTop >= t.rowTop, 'the row at its top, under the title, above the content');
    assert.ok(t.theme, 'the light/dark switch in the title row');
    assert.ok(t.rect[1] >= 0 && t.rect[1] + t.rect[3] <= 900, 'on a 1440x900 screen: ' + t.rect);
    for (const id of ['agents', 'display', 'delivery', 'workshop', 'compute', 'devices']) {
      await tab(id);
      if (id === 'delivery') await until(`!!document.querySelector('#set-panel-delivery select')`, 'the delivery rows', 20000);
      if (id === 'workshop') await until(`/Your printers/.test(document.getElementById('set-panel-workshop').textContent)`, 'the workshop', 40000);
      if (id === 'compute') await until(`!!document.querySelector('#set-panel-compute .cp-add')`, 'the compute rows', 20000);
      const s = await state(); assert.deepEqual(s.visible, [id], 'one tab at a time: ' + id);
      const p = await js(`(()=>{const p=document.getElementById('set-panel-${id}'),b=${SET}.querySelector('.set-body'),on=e=>e.checkVisibility();
        const rows=[...p.querySelectorAll('.sg')].filter(on).map(r=>({label:(r.querySelector(':scope>label')||{}).textContent||'',control:!!r.querySelector('select,button,a,input,span'),h:r.getBoundingClientRect().height}));
        return {rows,paras:[...p.querySelectorAll('p')].filter(on).map(x=>x.textContent.slice(0,60)),fits:b.scrollHeight<=b.clientHeight+1};})()`);
      assert.deepEqual(p.paras, [], id + ': no paragraph');
      if (id === 'workshop') { assert.ok(await js(`['Suppliers','Your printers','Slicer'].every(t=>document.getElementById('set-panel-workshop').textContent.includes(t))`), 'the workshop: printers, tools, slicer'); continue; }
      assert.ok(p.rows.length >= 1, id + ': its rows');
      for (const r of p.rows) assert.ok(r.control && r.h <= 64, id + ': one short row with its control: ' + r.label + ' (' + r.h + ' px)');
      const labels = p.rows.map(r => r.label.trim()).filter(Boolean);
      assert.equal(new Set(labels).size, labels.length, id + ': nothing repeated: ' + labels);
      assert.ok(p.fits, id + ': it fits without scrolling');
    }
    const shown = await js(`[...document.querySelectorAll('#set-panel-display .sg>label')].map(l=>l.textContent)`);
    assert.ok(shown.includes('Markers') && shown.includes('Force units'), 'DISPLAY: markers and units: ' + shown);
    await key('Escape'); await closed('closed');
  }],
  ['S2 one way in: BoardSettings.open(tab) and #settings=<tab> open Settings at that tab; the address forgets it when Settings closes', async () => {
    await js(`BoardSettings.open('compute')`); await until(`${SET}?.querySelector('.set-tabs [aria-selected="true"]')?.dataset.tab==='compute'`, 'open(compute)');
    await key('Escape'); await closed('closed');
    await js(`location.hash='ws=design&settings=workshop'`);
    await until(`${SET}?.querySelector('.set-tabs [aria-selected="true"]')?.dataset.tab==='workshop'`, '#settings=workshop');
    await key('Escape'); await closed('closed');
    assert.ok(await js(`!/settings=/.test(location.hash) && /ws=design/.test(location.hash)`), 'the address keeps the rest, without settings: ' + await js('location.hash'));
  }],
  ['S2 a method\'s suppliers in Settings at WORKSHOP (its title\'s settings icon): their delivery pencil shows DELIVERY in the same Settings, its country focused; no other dialog; Esc closes it and the icon has the focus again', async () => {
    // (13 Dec: the overview is the cost and the delivery time only) no delivery line in All components; a method's suppliers keep theirs.
    // (13 Dec, later: every setting lives in Settings) the suppliers are in Settings > Workshop
    await page.goto(base + '/p/' + CAM + '/');
    await press(`document.querySelector('#rail [data-ws=manufacturing]')`, 'Manufacturing'); await toBom();          // (12 Dec: the BOM is Manufacturing's All components)
    await press(`document.querySelector('#method-tab-laser')`, 'Laser cutting');
    const icon = `document.querySelector('#ws-manufacturing .mfg-makers h4 .mfg-tool')`;          // (13 Dec: the Suppliers title's settings icon)
    await until(`!!${icon} && ${icon}.getClientRects().length>0`, 'the suppliers under the card', 60000);
    await js(`document.querySelectorAll('[data-ux-opener]').forEach(e=>e.removeAttribute('data-ux-opener'));(${icon}).setAttribute('data-ux-opener','')`);
    await press(icon, 'the Suppliers\' settings icon');
    const pen = `document.querySelector('[data-focus="laser:providers"] .mfg-sheet .shop-destination .ib')`;
    await until(`!!${pen} && ${pen}.getClientRects().length>0`, 'the delivery line in Settings at WORKSHOP', 60000);
    await press(pen, 'its pencil');
    await until(`${SET}?.querySelector('.set-tabs [aria-selected="true"]')?.dataset.tab==='delivery' && document.activeElement?.id==='set-dest-country'`, 'Settings at DELIVERY, the country focused', 20000);
    const s = await state();
    assert.ok(s.modal && s.std && s.alpha > 0.08, 'Settings by the standard: modal over a dimmed page');
    assert.equal(await js(`document.querySelectorAll('dialog[open]').length`), 1, 'no other dialog');
    assert.ok(!(await js(`!!document.querySelector('.dest-dialog')`)), 'no destination dialog any more');
    const rows = await js(`[...document.querySelectorAll('#set-panel-delivery .sg>label')].map(l=>l.textContent).filter(Boolean)`);
    assert.deepEqual(rows, ['Country', 'State / region', 'Postcode', 'Buying as'], 'its rows');
    assert.ok(await js(`!!document.querySelector('#set-panel-delivery button[type=submit]')`), 'and SAVE');
    await page.shot('settings-delivery-light-1440x900');
    await key('Escape'); await closed('closed by Esc');
    await until(`document.activeElement?.hasAttribute('data-ux-opener') || document.activeElement?.getAttribute('aria-label')==='Settings of the Laser cutting suppliers'`, 'the focus back on the icon', 20000);
  }],
  ['S2 Manufacturing: 3D printing\'s Your machines settings icon opens Settings at WORKSHOP, at 3D printing\'s tab and your machines; no other dialog; Esc, then the focus back on the icon', async () => {
    await page.goto(base + '/p/' + TRAY + '/#ws=manufacturing');
    await until(`!!document.querySelector('#method-tab-printing')`, 'the methods', 60000);
    await press(`document.querySelector('#method-tab-printing')`, '3D printing');
    const icon = `document.querySelector('#ws-manufacturing .mfg-makers h4:nth-of-type(2) .mfg-tool')`;
    await until(`!!${icon} && ${icon}.getClientRects().length>0`, 'Your machines under the card', 60000);
    await press(icon, 'Settings of your printers');
    await until(`${SET}?.querySelector('.set-tabs [aria-selected="true"]')?.dataset.tab==='workshop' && document.querySelector('#shop-tab-printing[aria-selected=true]')
      && document.querySelector('#set-panel-workshop [data-focus="printing:machines"]')`, 'Settings at WORKSHOP, 3D printing, your machines', 20000);
    assert.equal(await js(`document.querySelectorAll('dialog[open]').length`), 1, 'no other dialog');
    await key('Escape'); await closed('closed by Esc');
    await until(`document.activeElement?.getAttribute('aria-label')==='Settings of your printers' && document.activeElement.isConnected`, 'the focus back on the icon, once the panel is drawn again', 20000);
  }],
  ['S2 the stress run\'s settings icon opens Settings at COMPUTE over it; Esc closes Settings and the run pop-up stays', async () => {
    await alive(); await js(`BoardViewer.setWs('analysis')`);
    // (12 Dec: no run button on the left; the force bar over the 3D, shown while a force is moved, runs this case: its RUN THIS CASE opens the pop-up)
    await until(`!!document.querySelector('#gz .lgrip') && document.querySelector('#gz .lgrip').getBoundingClientRect().width>0`, 'the forces on the model', 60000);
    await moveForce();
    await press(`document.getElementById('le-run')`, 'RUN THIS CASE');
    await until(`!!document.querySelector('dialog.cp-run[open] #cp-where-set')`, 'the run pop-up and its settings icon', 20000);
    await press(`document.querySelector('dialog.cp-run[open] #cp-where-set')`, 'Change where it runs');
    await until(`${SET}?.querySelector('.set-tabs [aria-selected="true"]')?.dataset.tab==='compute' && !!document.querySelector('#set-panel-compute .cp-add')`, 'Settings at COMPUTE', 20000);
    assert.ok((await state()).nested, 'over the run pop-up');
    await key('Escape'); await closed('Settings closed');
    assert.ok(await js(`!!document.querySelector('dialog.cp-run[open]')`), 'the run pop-up stays');
    await key('Escape'); await until(`!document.querySelector('dialog.cp-run[open]')`, 'then it closes', 8000);
    await js(`BoardLoads.reset()`);          // (the case's own loads again: nothing moved is left for the next checks in this tab)
  }],
  ['S2 the Projects page\'s Workshop settings opens Settings at WORKSHOP over that page; Esc; the focus back on the button', async () => {
    await page.goto(base + '/projects', `document.getElementById('library') && !document.getElementById('library').hidden && document.getElementById('workshop-settings')`);
    const href = await js('location.href');
    await press(`document.getElementById('workshop-settings')`, 'Workshop settings');
    await until(`${SET}?.querySelector('.set-tabs [aria-selected="true"]')?.dataset.tab==='workshop' && /Your printers/.test(document.getElementById('set-panel-workshop').textContent)`, 'Settings at WORKSHOP', 40000);
    const s = await state(); assert.ok(s.modal && s.std && s.alpha > 0.15, 'modal over the dimmed page');
    assert.equal(await js('location.href'), href, 'the page never changed');
    await key('Escape'); await closed('closed');
    await until(`document.activeElement?.id==='workshop-settings'`, 'the focus back on the button', 8000);
  }],
  ['S3 the standard: X, Esc and a click outside close it, the focus back on the gear; Left/Right move along the tabs; the tab last used is remembered', async () => {
    await alive();
    for (const how of ['x', 'esc', 'outside']) {
      await gear(); const s = await state(); assert.ok(s.modal && s.std && s.alpha > 0.15, 'modal over a dimmed page (' + how + ')');
      if (how === 'x') await press(`${SET}.querySelector('[data-dialog-close]')`, 'its X');
      else if (how === 'esc') await key('Escape');
      else { const r = await js(`(r=>[r.left,r.top,r.right])(${SET}.getBoundingClientRect())`); await page.click(Math.max(4, r[0] / 2), 450); }
      await closed('closed by ' + how);
      assert.equal(await js(`document.activeElement?.id`), 'psetb', 'the focus back on the gear (' + how + ')');
    }
    await gear(); await tab('display');
    await key('ArrowRight'); assert.equal((await state()).tab, 'delivery', 'Right: the next tab, shown at once');
    await key('ArrowLeft'); assert.equal((await state()).tab, 'display', 'Left: back');
    await tab('devices'); await key('Escape'); await closed('closed');
    await page.reload(); await gear();
    assert.deepEqual((await state()).visible, ['devices'], 'the tab last used, after a reload');
    await tab('agents'); await key('Escape'); await closed('closed');
  }],
  ['S3 a phone (dark, 390x844): Settings fills the screen; its tabs scroll sideways in one row; WORKSHOP reached by a swipe and a tap', async () => {
    await js(`localStorage.setItem('folding-board-theme','dark')`);
    await page.send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
    await alive();
    await gear();
    const r = await js(`(()=>{const d=${SET},row=d.querySelector('.set-tabs'),c=getComputedStyle(row),b=d.getBoundingClientRect(),tabs=[...row.querySelectorAll('[role=tab]')];
      return {fill:[b.left,b.top,b.width,b.height,innerWidth,innerHeight],ox:c.overflowX,over:row.scrollWidth>row.clientWidth,tops:new Set(tabs.map(t=>Math.round(t.getBoundingClientRect().top))).size,
        rowBox:(q=>[q.left+q.width/2,q.top+q.height/2])(row.getBoundingClientRect()),dark:document.documentElement.getAttribute('data-theme')};})()`);
    assert.ok(r.fill[0] <= 0.5 && r.fill[1] <= 0.5 && r.fill[2] >= r.fill[4] - 1 && r.fill[3] >= r.fill[5] - 1, 'it fills the screen: ' + r.fill);
    assert.equal(r.dark, 'dark');
    assert.ok(/auto|scroll/.test(r.ox) && r.over && r.tops === 1, 'one row of tabs that scrolls sideways: ' + JSON.stringify(r));
    await page.send('Input.dispatchMouseEvent', { type: 'mouseWheel', x: r.rowBox[0], y: r.rowBox[1], deltaX: 400, deltaY: 0 }); await sleep(400);
    assert.ok(await js(`${SET}.querySelector('.set-tabs').scrollLeft>0`), 'the row scrolled sideways');
    await tab('workshop');
    await until(`/Your printers/.test(document.getElementById('set-panel-workshop').textContent)`, 'the workshop', 40000);
    await sleep(600);
    await page.shot('settings-workshop-dark-390x844');
    await press(`${SET}.querySelector('[data-dialog-close]')`, 'its X'); await closed('closed');
    await js(`localStorage.setItem('folding-board-theme','light')`);
    await page.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
  }],
]);
await page.close();
process.exit(failed ? 1 : 0);
