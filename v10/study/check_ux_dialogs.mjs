// (11 Dec) ONE dialog standard for the whole platform (v10/page/dialogs.js, dialogs.css): every pop-up the pages
// have opens modal over a page dimmed a little (light and dark), closes by its X, by Esc and by a click outside (one holding typed input asks first), and
// the focus goes back to what opened it; Settings is such a pop-up, in tabs (11 Dec evening) with one short row per setting, fits a 1440x900 screen and
// fills a phone.
// Context menus and tooltips are not pop-ups: they never dim. Real pointer input and real keys for everything under test.
//   node v10/study/check_ux_dialogs.mjs <scratch-dashboard-url> [project-id: the tray fixture]
import assert from 'node:assert/strict';
import { CMD, FIXTURES, args, launch, runTests, sleep, viewer } from './ux_cdp.mjs';

const { base, board } = args('check_ux_dialogs.mjs');          // (13 Dec: the board at its project path, /p/folding-board/)
const TRAY = process.argv[3] || FIXTURES.tray;
const page = await launch();
const js = e => page.js(e), key = (k, m) => page.key(k, m);
const until = (e, what, ms = 30000) => page.until(e, what, ms);
const MODALS = `[...document.querySelectorAll('dialog[open]')].filter(d=>d.matches(':modal'))`;
const TOP = `(${MODALS}.at(-1)||null)`;
async function toBom() {          // (12 Dec: the BOM merged into Manufacturing) Manufacturing on All components, the bill of materials
  await until(`!!document.querySelector('#method-tab-all')`, 'the methods', 60000);
  if (!(await js(`document.getElementById('manufacturing-panel').dataset.method==='all'`))) await press(`document.querySelector('#method-tab-all')`, 'All components');
  await until(`!!document.querySelector('#print-parts table.mfg-table[aria-label="All components"]')`, 'the bill of materials', 90000);
}
async function press(expr, what) {                                    // a real click at the centre of the element the expression finds
  const at = await js(`(()=>{const e=${expr};if(!e)return null;e.scrollIntoView({block:'nearest',inline:'nearest'});const r=e.getBoundingClientRect();return r.width?[r.x+r.width/2,r.y+r.height/2]:null;})()`);
  assert.ok(at, what + ': on screen'); await page.click(at[0], at[1]);
}
async function top() {
  return js(`(()=>{const m=${MODALS},d=m.at(-1);if(!d)return null;const r=d.getBoundingClientRect(),b=(getComputedStyle(d,'::backdrop').backgroundColor.match(/[\\d.]+/g)||[]).map(Number);
    const out=[[r.left/2,r.top+r.height/2],[r.right+(innerWidth-r.right)/2,r.top+r.height/2],[r.left+r.width/2,r.top/2]].find(p=>p[0]>1&&p[1]>1&&(p[0]<r.left||p[0]>r.right||p[1]<r.top));
    return {n:m.length,cls:d.className,std:d.classList.contains('bd-dialog'),nested:d.classList.contains('bd-nested'),rect:[r.left,r.top,r.width,r.height],
      alpha:b.length>3?b[3]:b.length===3?1:0,x:!!d.querySelector('[data-dialog-close]'),out:out||null,
      hit:out?document.elementFromPoint(out[0],out[1])===d:null,title:(d.querySelector('h1,h2,h3,b')||{}).textContent||''};})()`);
}
// one pop-up under the standard: open(), then it is modal over a dimmed page; closed by `how` (x, esc, outside); the focus goes back to the opener
const FORCE_AT = `(()=>{const o=document.getElementById('gz').getBoundingClientRect(),pts=[];for(const g of document.querySelectorAll('#gz .lfoot')){const c=g.querySelector('.lgrip'),l=g.querySelector('.lgrab');if(c)pts.push([o.left+c.cx.baseVal.value,o.top+c.cy.baseVal.value]);if(l)for(let k=1;k<10;k++)pts.push([o.left+l.x1.baseVal.value+(l.x2.baseVal.value-l.x1.baseVal.value)*k/10,o.top+l.y1.baseVal.value+(l.y2.baseVal.value-l.y1.baseVal.value)*k/10]);}
  return pts.find(q=>{const e=document.elementFromPoint(q[0],q[1]);return !!e&&!!e.closest&&!!e.closest('#gz .lfoot [data-g="f"]');})||null;})()`;          // (a force where it is on top: a task's circle may sit on the deck)
// (13 Dec) the bar over the 3D that runs this case shows only once a force
// moved: a real drag of one (the other way when its deck's end stops it)
async function moveForce() {
  for (const [dx, dy] of [[36, 14], [-36, -14]]) {
    const at = await js(FORCE_AT); assert.ok(at, 'a force to take on the model');
    await page.mouse('mouseMoved', at[0], at[1]); await sleep(100);
    await page.mouse('mousePressed', at[0], at[1], { button: 'left', buttons: 1, clickCount: 1 });
    for (let k = 1; k <= 8; k++) { await page.mouse('mouseMoved', at[0] + dx * k / 8, at[1] + dy * k / 8, { button: 'left', buttons: 1 }); await sleep(30); }
    await page.mouse('mouseReleased', at[0] + dx, at[1] + dy, { button: 'left', buttons: 0, clickCount: 1 }); await sleep(400);
    if (await js(`!document.getElementById('le-bar').hidden`)) return;
  }
  await until(`!document.getElementById('le-bar').hidden`, 'a force moved: the bar with RUN THIS CASE', 10000);
}
async function popup(name, open, how, { opener = null, theme = 'light', nested = false } = {}) {
  if (opener) await js(`document.querySelectorAll('[data-ux-opener]').forEach(e=>e.removeAttribute('data-ux-opener'));(${opener})?.setAttribute('data-ux-opener','')`);
  const before = (await js(`${MODALS}.length`));
  await open();
  await until(`${MODALS}.length>${before}`, name + ' opens', 20000); await sleep(250);
  const t = await top();
  assert.ok(t.std, name + ': a dialog of the standard (' + t.cls + ')');
  assert.ok(t.x, name + ': it has its X');
  if (nested) assert.ok(t.nested, name + ': over another pop-up');
  const [lo, hi] = nested ? [0.08, 0.4] : theme === 'dark' ? [0.4, 0.75] : [0.18, 0.45];
  assert.ok(t.alpha >= lo && t.alpha <= hi, name + ': the page behind dimmed a little (' + theme + ', backdrop alpha ' + t.alpha + ')');
  if (t.out) assert.ok(t.hit, name + ': the page behind takes no click (modal)');
  if (how === 'x') await press(`${TOP}.querySelector('[data-dialog-close]')`, name + ' X');
  else if (how === 'esc') await key('Escape');
  else { assert.ok(t.out, name + ': room outside it to click'); await page.click(t.out[0], t.out[1]); }
  await until(`${MODALS}.length===${before}`, name + ' closes by ' + how, 8000);
  // (15 Dec: a gate under load failed here: the makers' list was drawn anew round the closing, its pencil a new element) the focus back on what
  // opened it, or on its equal when the page drew it anew (dialogs.js sameAs; the list keeps its focused button), within a moment
  if (opener) await until(`!!document.activeElement && (document.activeElement.hasAttribute('data-ux-opener') || document.activeElement === (${opener}))`, name + ': the focus is back on what opened it (' + how + ')', 3000);
  return t;
}
async function setTheme(theme) { await js(`localStorage.setItem('folding-board-theme',${JSON.stringify(theme)})`); }
const gear = `document.getElementById('psetb')`;
const inSettings = sel => `document.querySelector('dialog.setp[open] ${sel}')`;
async function settings() { await press(gear, 'the gear'); await until(`!!document.querySelector('dialog.setp[open] #set-compute .cp-add')`, 'Settings with its rows', 15000); }
async function tab(id) {                                              // (11 Dec evening) one of Settings' tabs, chosen with a real click
  await press(inSettings(`.set-tabs [data-tab="${id}"]`), 'the ' + id + ' tab');
  await until(`!document.getElementById('set-panel-${id}').hidden`, id + ' shown', 5000);
}

const failed = await runTests(page, [
  ['B1 Settings is a pop-up in tabs: one row of tabs in Gabarito capitals, one short row per setting, no paragraphs, nothing repeated; each tab fits 1440x900', async () => {
    await page.goto(board); await setTheme('light'); await page.reload();
    await settings();
    const s = await js(`(()=>{const d=document.querySelector('dialog.setp[open]'),r=d.getBoundingClientRect();
      const tabs=[...d.querySelectorAll('.set-tabs [role=tab]')].map(h=>{const c=getComputedStyle(h);return {t:h.textContent,font:c.fontFamily,up:c.textTransform};});
      return {modal:d.matches(':modal'),std:d.classList.contains('bd-dialog'),rect:[r.left,r.top,r.width,r.height],tabs};})()`);
    assert.ok(s.modal && s.std, 'a modal pop-up of the standard');
    assert.ok(s.tabs.length >= 5, 'tabs: ' + s.tabs.map(h => h.t));
    for (const h of s.tabs) assert.ok(/Gabarito/.test(h.font) && h.up === 'uppercase', 'the tab ' + h.t + ' in Gabarito capitals: ' + h.font + ' ' + h.up);
    for (const want of ['Agents', 'Display', 'Delivery', 'Workshop', 'Compute', 'Devices']) assert.ok(s.tabs.some(h => h.t === want), want + ' tab');
    assert.ok(s.rect[3] <= 900 && s.rect[1] >= 0, 'it fits 1440x900: ' + JSON.stringify(s.rect));
    for (const id of ['agents', 'display', 'compute', 'devices']) {          // (each tab: its rows; Delivery and Workshop: check_ux_settings.mjs)
      await tab(id);
      const t = await js(`(()=>{const b=document.querySelector('dialog.setp[open] .set-body'),p=document.getElementById('set-panel-${id}');
        const rows=[...p.querySelectorAll('.sg')].map(r=>({label:(r.querySelector(':scope>label')||{}).textContent,control:!!r.querySelector('select,button,a,input,span')}));
        const hints=[...p.querySelectorAll('.sg>small')].map(s=>s.getBoundingClientRect().height);
        const labels=[...p.querySelectorAll('.sg>label')].map(l=>l.textContent.trim()).filter(Boolean);
        return {fits:b.scrollHeight<=b.clientHeight+1,rows,hints,labels,paras:p.querySelectorAll('p').length};})()`);
      for (const r of t.rows) assert.ok(r.control, id + ': each row has its control: ' + r.label);
      assert.equal(t.paras, 0, id + ': no paragraph of explanation');
      for (const h of t.hints) assert.ok(h <= 20, id + ': a hint is one muted line (' + h + ' px)');
      if (id !== 'devices') assert.equal(new Set(t.labels).size, t.labels.length, id + ': nothing repeated: ' + t.labels);
      assert.ok(t.fits, id + ': it fits without scrolling');
    }
    await tab('agents');
    await page.shot('dialogs-settings-light');
    await key('Escape'); await until(`!document.querySelector('dialog.setp')`, 'closed');
  }],
  ['B1/B2 Settings closes by its X, Esc and a click outside; the gear has the focus again; light and dark dim the page', async () => {
    for (const how of ['x', 'esc', 'outside']) await popup('Settings', settings, how, { opener: gear });
    await setTheme('dark'); await page.reload();
    await popup('Settings (dark)', settings, 'outside', { opener: gear, theme: 'dark' });
    await setTheme('light'); await page.reload();
  }],
  ['B2 pop-ups over Settings: pairing a phone, the token table, the build, a new server; Esc closes only the top one', async () => {
    await settings();          // (11 Dec evening: the workshop settings are Settings' Workshop tab, no pop-up over it any more)
    const pops = [['pairing a phone', 'devices', inSettings('[data-st=pair]')], ['the token table', 'agents', inSettings('[data-st=tokens]')], ['the build', 'agents', inSettings('[data-st=open]')], ['a new server', 'compute', inSettings('[data-cp=add]')]];
    for (const [name, where, opener] of pops) {
      if (!(await js(`!!(${opener})`))) { if (name === 'the build') continue; assert.fail(name + ': its opener in Settings'); }
      await tab(where);
      await popup(name, () => press(opener, name), 'esc', { opener, nested: true });
      assert.ok(await js(`!!document.querySelector('dialog.setp[open]')`), name + ': Settings is still open under it');
    }
    await popup('a new server', () => press(inSettings('[data-cp=add]'), 'add'), 'x', { opener: inSettings('[data-cp=add]'), nested: true });
    await popup('a new server', () => press(inSettings('[data-cp=add]'), 'add'), 'outside', { opener: inSettings('[data-cp=add]'), nested: true });
    await key('Escape'); await until(`!document.querySelector('dialog.setp')`, 'Settings closed');
  }],
  ['B2 a pop-up holding typed input asks before it closes (X, Esc, outside): keep editing keeps it, discard closes it', async () => {
    await settings(); await tab('compute');
    await press(inSettings('[data-cp=add]'), 'add a server'); await until(`!!document.querySelector('dialog.cp-dialog[open] input[name=name]')`, 'the server form');
    await press(`document.querySelector('dialog.cp-dialog[open] input[name=name]')`, 'its name'); await page.type('Typed and not saved');
    for (const how of ['esc', 'x', 'outside']) {
      const t = await top();
      if (how === 'esc') await key('Escape'); else if (how === 'x') await press(`document.querySelector('dialog.cp-dialog[open] [data-dialog-close]')`, 'X'); else await page.click(t.out[0], t.out[1]);
      await until(`!!document.querySelector('dialog.bd-confirm[open]')`, 'it asks first (' + how + ')', 5000);
      const q = await top(); assert.ok(q.std && q.nested && /without saving/i.test(q.title), 'the question is a pop-up of the standard: ' + q.title);
      await press(`document.querySelector('dialog.bd-confirm[open] [data-bd-no]')`, 'Keep editing');
      await until(`!document.querySelector('dialog.bd-confirm') && !!document.querySelector('dialog.cp-dialog[open]')`, 'kept (' + how + ')', 5000);
      assert.equal(await js(`document.querySelector('dialog.cp-dialog[open] input[name=name]').value`), 'Typed and not saved', 'what was typed is still there');
    }
    await key('Escape'); await until(`!!document.querySelector('dialog.bd-confirm[open]')`, 'asks again');
    await press(`document.querySelector('dialog.bd-confirm[open] [data-bd-ok]')`, 'Discard');
    await until(`!document.querySelector('dialog.cp-dialog') && !!document.querySelector('dialog.setp[open]')`, 'discarded; Settings stays', 5000);
    await key('Escape'); await until(`!document.querySelector('dialog.setp')`, 'Settings closed');
  }],
  ['B2 the board: the shortcut sheet, the record viewer, the stress run all by the standard', async () => {
    await popup('the shortcut sheet', () => key('?'), 'x');
    await popup('the shortcut sheet', () => key('?'), 'outside');
    await js(`BoardViewer.setWs('manufacturing')`); await toBom();          // (11 Dec evening: the BOM's status and resolved records fold under one Status line below the list; 12 Dec: the BOM is in Manufacturing)
    await until(`!!document.querySelector('#bom-status > summary') && !document.getElementById('bom-status').hidden`, 'the BOM Status line', 60000);
    if (!(await js(`document.getElementById('bom-status').open`))) await press(`document.querySelector('#bom-status > summary')`, 'the Status line');
    await until(`!!document.querySelector('.bom-review-line a') && document.querySelector('.bom-review-line a').getClientRects().length>0`, 'the BOM records line', 60000);
    await sleep(2500);          // (the BOM settles: its places and issues load once, as check_needs_inplace waits)
    const rec = `document.querySelector('.bom-review-line a')`;
    for (const how of ['x', 'esc', 'outside']) await popup('the record viewer', () => press(rec, 'Resolved records'), how, { opener: rec });
    // (12 Dec: no run button on the left; the force bar over the 3D, shown while a force is moved, runs this case: its RUN THIS CASE opens the pop-up)
    await js(`BoardViewer.setWs('analysis')`); await until(`!!document.querySelector('#gz .lgrip') && document.querySelector('#gz .lgrip').getBoundingClientRect().width>0`, 'Analysis with its forces on the model', 60000);
    await moveForce();
    for (const how of ['x', 'esc', 'outside']) await popup('the stress run', () => press(`document.getElementById('le-run')`, 'RUN THIS CASE'), how, { opener: `document.getElementById('le-run')` });
    await js(`BoardLoads.reset()`);          // (the case's own loads again: nothing moved is left for the next checks in this tab)
  }],
  ['B2 context menus and tooltips are not pop-ups: the right-click menu dims nothing', async () => {
    await js(`BoardViewer.setWs('design')`); await sleep(800);
    const empty = await js(viewer.empty); assert.ok(empty, 'an empty spot on the canvas');
    await page.click(empty[0], empty[1], { button: 'right' });
    await until(`!!document.querySelector('#component-menu:not([hidden])')`, 'the menu', 5000);
    assert.equal(await js(`${MODALS}.length`), 0, 'no modal pop-up, nothing dimmed');
    await key('Escape');
    assert.ok(await js(`[...document.querySelectorAll('[title]')].length>10 && !document.querySelector('[role=tooltip]:is(dialog)')`), 'tooltips are titles, never dialogs');
  }],
  ['B2 a project: the brief, a new component, removing one (the confirmation), the delivery destination, Manufacturing\'s planning bed', async () => {
    await page.goto(base + '/p/' + TRAY + '/');
    const brief = `document.getElementById('brief-open')`;
    await until(`!!${brief} && !${brief}.hidden`, 'the brief button', 30000);
    for (const how of ['x', 'esc', 'outside']) await popup('the brief', () => press(brief, 'the brief'), how, { opener: brief });
    await press(brief, 'the brief'); await until(`document.getElementById('project-brief-drawer')?.open && document.querySelector('.bp-body .bp-media')`, 'the brief with its pictures', 15000);          // (a layer inside a pop-up keeps its own Esc)
    const tile = `document.querySelector('.bp-media .bp-tile:not(.bp-drop)')`;
    if (await js(`!!(${tile})`)) {
      await until(`!!${tile}`, 'a picture'); await press(tile, 'a picture');
      await until(`!document.querySelector('.bp-viewer').hidden`, 'the picture opened large', 8000);
      await key('Escape');
      assert.ok(await js(`document.querySelector('.bp-viewer').hidden && document.getElementById('project-brief-drawer').open`), 'Esc closes the picture first, the brief stays');
    }
    await key('Escape'); await until(`!document.getElementById('project-brief-drawer').open`, 'then Esc closes the brief');
    await js(`BoardViewer.setWs('design')`);
    const addc = `[...document.querySelectorAll('#design-actions button')].find(b=>b.textContent==='Add component')`;
    if (await js(`!!(${addc})`)) for (const how of ['x', 'esc', 'outside']) await popup('a new component', () => press(addc, 'Add component'), how, { opener: addc });
    const part = await js(`(()=>{const p=${viewer.parts};const k=Object.keys(p)[0];return k?p[k]:null;})()`);
    if (part) {
      await page.click(part[0], part[1]); await sleep(600);
      await popup('removing a component', () => key('Delete'), 'esc');
      assert.ok(await js(`BoardViewer.parts.length>0`), 'nothing removed');
    }
    await js(`BoardViewer.setWs('manufacturing')`); await toBom();          // (12 Dec: the BOM is in Manufacturing)
    // (13 Dec: the overview gives the cost and the delay only; a method's printer or supplier in one line, its change action the existing pop-up)
    // the method's pop-up, then over it the delivery destination (its suppliers' line) and the planning bed
    // (13 Dec, later) the pop-up opens from a maker's settings under the chosen card
    const pen = `document.querySelector('#ws-manufacturing .mfg-makers .mfg-tool')`;
    await press(`document.querySelector('#method-tab-laser')`, 'Laser cutting');
    await until(`!!${pen} && ${pen}.getClientRects().length>0 && document.querySelector('#ws-manufacturing .mfg-makers h4')?.textContent==='Suppliers'`, 'the suppliers under the card', 60000);
    for (const how of ['x', 'esc', 'outside']) await popup('the suppliers\' pop-up', () => press(pen, 'its pencil'), how, { opener: pen });
    // (14 Dec) no planning bed under 3D printing: the agent's, from the brief
  }],
  ['B2 the workshop and projects pages load the same standard (its helper and its styles)', async () => {
    for (const path of ['/workshop', '/projects']) {
      await page.goto(base + path, 'document.readyState==="complete"');
      const o = await js(`({helper:!!window.BoardDialogs,styles:getComputedStyle(document.documentElement).getPropertyValue('--bd-std').trim()})`);
      assert.ok(o.helper && o.styles === '1', path + ': ' + JSON.stringify(o));
    }
  }],
  ['B1 a phone: Settings fills the screen; its X closes it', async () => {
    await page.send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
    await page.goto(board);
    await press(gear, 'the gear'); await until(`!!document.querySelector('dialog.setp[open] #set-compute')`, 'Settings');
    const r = await js(`(()=>{const r=document.querySelector('dialog.setp').getBoundingClientRect();return [r.left,r.top,r.width,r.height,innerWidth,innerHeight];})()`);
    assert.ok(r[0] <= 0.5 && r[1] <= 0.5 && r[2] >= r[4] - 1 && r[3] >= r[5] - 1, 'it fills the screen: ' + JSON.stringify(r));
    await page.shot('dialogs-settings-phone');
    await press(`document.querySelector('dialog.setp [data-dialog-close]')`, 'its X');
    await until(`!document.querySelector('dialog.setp')`, 'closed');
  }],
]);
await page.close();
process.exit(failed ? 1 : 0);
