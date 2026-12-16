// check_ux_logins.mjs (12 Dec) — Settings, LOGINS (a LOGINS tab in Settings stores supplier logins on this computer; the agent uses a
// saved login only to get quotes, never to order or pay). On a scratch dashboard of the code under test (never :8765): its logins go to the scratch
// dashboard's own throw-away keychain (logins.py: a data folder beside .nofeed), never the owner's keychain; the password typed here is made up.
// G1 LOGINS is a tab of the one Settings pop-up, with its own deep link (#settings=logins, BoardSettings.open('logins')); the Settings row standard:
//    one short row per setting, no paragraph, nothing repeated, it fits; the first row says where logins are kept
// G2 only suppliers whose catalog entry says a quote needs a login are offered (the server's list; LaserBoost and Dynamic Parts quote without one)
// G3 save with real clicks and typing: the row shows the supplier, the user name, Quotes only and Not tested; the password field is emptied at once;
//    the page (its HTML and every field) and every answer of /logins never hold the password
// G4 Test: 'Stored, sign-in not tried' (the scratch dashboard runs no driver); Remove asks first (the standard confirmation; Keep keeps it), then removes
// G5 the projects page has the same tab (its deep link); two pictures (LOGINS_SHOTS or UI_SCREENSHOTS): light 1440x900, dark 1440x900
//   node v10/study/check_ux_logins.mjs <scratch-dashboard-url>
import assert from 'node:assert/strict';
import { args, launch, runTests, sleep } from './ux_cdp.mjs';

const { base, board } = args('check_ux_logins.mjs');          // (13 Dec: the board at its project path, /p/folding-board/)
const page = await launch({ shots: process.env.LOGINS_SHOTS || process.env.UI_SCREENSHOTS });
const js = e => page.js(e), until = (e, what, ms = 30000) => page.until(e, what, ms);
const SET = 'document.querySelector("dialog.setp[open]")', PANEL = `document.getElementById('set-panel-logins')`;
const SECRET = 'Fake-' + Math.random().toString(36).slice(2) + '-' + Date.now().toString(36) + ' "q" ä';
const USER = 'check-user@example.org';
const READY = 'document.readyState==="complete" && !!window.BoardSettings';          // (the projects page; the board page: the harness's own, its 3D view ready)
const ids = new Set(), seen = [];
page.listeners.push(m => { if (m.method === 'Network.responseReceived' && /\/logins(\/|$|\?)/.test(m.params.response.url)) ids.add(m.params.requestId); });
async function bodies() {                                               // every answer of /logins the page received so far
  for (const id of ids) { try { const r = await page.send('Network.getResponseBody', { requestId: id }); seen.push(r.base64Encoded ? Buffer.from(r.body, 'base64').toString() : r.body); } catch {} }
  ids.clear(); return seen;
}
async function press(expr, what) {
  const at = await js(`(()=>{const e=${expr};if(!e)return null;e.scrollIntoView({block:'nearest',inline:'nearest'});const r=e.getBoundingClientRect();return r.width?[r.x+r.width/2,r.y+r.height/2]:null;})()`);
  assert.ok(at, what + ': on screen'); await page.click(at[0], at[1]);
}
const shown = () => until(`${SET}?.querySelector('.set-tabs [aria-selected="true"]')?.dataset.tab==='logins' && !!${PANEL} && !${PANEL}.hidden && !!${PANEL}.querySelector('[data-focus=store]')`, 'Settings at LOGINS', 20000);
const noSecret = async where => {
  const html = await js(`document.documentElement.outerHTML + [...document.querySelectorAll('input,textarea')].map(i=>i.value).join('\\n')`);
  assert.ok(!html.includes(SECRET) && !html.includes(SECRET.slice(0, 18)), 'the password is not in the page (' + where + ')');
};
async function open(url) {
  await page.goto(url);                                              // (the board page fully started: its own scripts no longer rewrite the address)
  await shown();
}

const failed = await runTests(page, [
  ['G1 LOGINS: a tab of Settings with its own deep link; one short row per setting; it says where logins are kept', async () => {
    await page.goto(board);
    await js(`localStorage.setItem('folding-board-theme','light')`);
    await open(board + '?deep=1#settings=logins');                     // (a fresh load with the deep link in its address)
    const t = await js(`(()=>{const tabs=[...${SET}.querySelectorAll('.set-tabs [role=tab]')];return {labels:tabs.map(b=>b.innerText.trim()),tops:new Set(tabs.map(b=>Math.round(b.getBoundingClientRect().top))).size}})()`);
    assert.ok(t.labels.includes('LOGINS') && t.labels.indexOf('LOGINS') === t.labels.indexOf('DELIVERY') + 1, 'LOGINS after DELIVERY: ' + t.labels);
    assert.equal(t.tops, 1, 'the tabs in one row');
    const store = await js(`${PANEL}.querySelector('[data-focus=store]').textContent`);
    assert.match(store, /Kept in.*(keychain|Secret Service).*on this computer.*Quotes only/i, 'where logins are kept: ' + store);
    await press(`${SET}.querySelector('[data-dialog-close]')`, 'the X');
    await until(`!document.querySelector('dialog.setp')`, 'closed', 8000);
    assert.ok(!/settings=/.test(await js('location.hash')), 'the address forgets the tab');
    await js(`BoardSettings.open('logins')`); await shown();
    const p = await js(`(()=>{const p=${PANEL},b=${SET}.querySelector('.set-body'),on=e=>e.checkVisibility();
      const rows=[...p.querySelectorAll('.sg')].filter(on).map(r=>({label:(r.querySelector(':scope>label')||{}).textContent||'',control:!!r.querySelector('select,button,a,input,span,small'),h:r.getBoundingClientRect().height}));
      return {rows,paras:[...p.querySelectorAll('p')].filter(on).length,fits:b.scrollHeight<=b.clientHeight+1,radius:getComputedStyle(p.querySelector('select')||p).borderTopLeftRadius}})()`);
    assert.equal(p.paras, 0, 'no paragraph');
    assert.ok(p.rows.length >= 4, 'its rows: ' + JSON.stringify(p.rows));
    for (const r of p.rows) assert.ok(r.control && r.h <= 64, 'one short row with its control: ' + r.label + ' (' + r.h + ' px)');
    const labels = p.rows.map(r => r.label.trim()).filter(Boolean);
    assert.equal(new Set(labels).size, labels.length, 'nothing repeated: ' + labels);
    assert.ok(p.fits, 'it fits without scrolling');
    assert.ok(parseFloat(p.radius) <= 2, 'sharp corners: ' + p.radius);
  }],
  ['G2 only suppliers whose quote needs a login are offered (the catalog\'s word); LaserBoost and Dynamic Parts are not', async () => {
    const r = await js(`fetch('/logins',{cache:'no-store'}).then(r=>r.json()).then(s=>({offered:s.offered.map(o=>o.id+':'+o.login),saved:s.logins.map(l=>l.supplier),opts:[...document.querySelectorAll('#lg-sup option')].map(o=>o.value)}))`);
    assert.ok(r.offered.length >= 1 && r.offered.every(x => /:(required|some)$/.test(x)), 'offered: ' + r.offered);
    const free = r.offered.map(x => x.split(':')[0]).filter(x => !r.saved.includes(x));
    assert.deepEqual([...r.opts].sort(), [...free].sort(), 'the supplier list is the server\'s');
    assert.ok(!r.opts.includes('laserboost') && !r.opts.includes('dynamic-parts') && r.opts.includes('pcbway'), 'PCBWay offered, the calculators without a login not: ' + r.opts);
  }],
  ['G3 save with real clicks and typing: the row shows supplier, user, Quotes only, Not tested; the password never comes back', async () => {
    await js(`(()=>{const s=document.getElementById('lg-sup');s.value='pcbway';s.dispatchEvent(new Event('change',{bubbles:true}))})()`);
    assert.match(await js(`document.getElementById('lg-for').textContent`), /^Needed for /, 'what the login is needed for');
    await press(`document.getElementById('lg-user')`, 'the user name'); await page.type(USER);
    await press(`document.getElementById('lg-pass')`, 'the password'); await page.type(SECRET);
    assert.equal(await js(`document.getElementById('lg-pass').type`), 'password', 'the password is masked');
    await press(`${PANEL}.querySelector('[data-lg=save]')`, 'Save');
    await until(`!!${PANEL}.querySelector('.lg-row[data-sid=pcbway]')`, 'the saved row', 20000);
    const row = await js(`${PANEL}.querySelector('.lg-row[data-sid=pcbway]').innerText`);
    assert.ok(row.includes('PCBWay') && row.includes(USER) && row.includes('Quotes only') && row.includes('Not tested'), 'the row: ' + row);
    assert.ok(!(await js(`[...document.querySelectorAll('#lg-sup option')].map(o=>o.value)`) || []).includes('pcbway'), 'PCBWay leaves the list of suppliers to add');
    assert.equal(await js(`(document.getElementById('lg-pass')||{}).value||''`), '', 'the password field is empty');
    await noSecret('after the save');
    await js(`fetch('/logins',{cache:'no-store'}).then(r=>r.text())`);
    await sleep(300);
    for (const b of await bodies()) assert.ok(!b.includes(SECRET) && !b.includes(SECRET.slice(0, 18)), 'an answer of /logins holds the password');
    assert.ok(seen.length >= 2, 'the answers were read: ' + seen.length);
    await sleep(500); await page.shot('logins-light-1440x900');
  }],
  ['G4 Test says stored, sign-in not tried; Remove asks first (the dialog standard: Keep keeps it), then removes; the supplier is offered again', async () => {
    await press(`${PANEL}.querySelector('.lg-row[data-sid=pcbway] [data-lg=test]')`, 'Test');
    await until(`/Stored, sign-in not tried/.test(${PANEL}.querySelector('.lg-row[data-sid=pcbway]')?.innerText||'')`, 'the test result', 20000);
    assert.match(await js(`${PANEL}.querySelector('.lg-row[data-sid=pcbway] small').textContent`), /Sign-in not tried: no quote driver for PCBWay signs in here/);          // (12 Dec: PCBWay's driver signs in; a scratch dashboard runs no driver)
    await js(`localStorage.setItem('folding-board-theme','dark');document.documentElement.setAttribute('data-theme','dark')`);
    await press(`${SET}.querySelector('.set-head [data-th=dark]')`, 'the dark switch');
    await sleep(500); await page.shot('logins-dark-1440x900');
    await press(`${SET}.querySelector('.set-head [data-th=light]')`, 'the light switch');
    const ASK = `document.querySelector('dialog.bd-confirm[open]')`;
    await press(`${PANEL}.querySelector('.lg-row[data-sid=pcbway] [data-lg=remove]')`, 'Remove');
    await until(`!!${ASK} && /Remove the PCBWay login/.test(${ASK}.textContent)`, 'the confirmation', 15000);
    assert.equal(await js(`document.activeElement?.textContent`), 'Keep', 'Keep has the focus');
    await press(`${ASK}.querySelector('[data-bd-no]')`, 'Keep');
    await until(`!${ASK} && !!${SET} && !!${PANEL}.querySelector('.lg-row[data-sid=pcbway]')`, 'kept', 15000);
    await press(`${PANEL}.querySelector('.lg-row[data-sid=pcbway] [data-lg=remove]')`, 'Remove');
    await until(`!!${ASK}`, 'the confirmation again', 15000);
    await press(`${ASK}.querySelector('[data-bd-ok]')`, 'Remove (confirmed)');
    await until(`!${PANEL}.querySelector('.lg-row[data-sid=pcbway]') && [...document.querySelectorAll('#lg-sup option')].some(o=>o.value==='pcbway')`, 'removed and offered again', 20000);
    assert.ok(await js(`!!${SET}`), 'Settings stays open');
    for (const b of await bodies()) assert.ok(!b.includes(SECRET), 'an answer of /logins holds the password');
    await noSecret('after test and remove');
  }],
  ['G5 the projects page has the same tab with its deep link', async () => {
    await page.goto(base + '/projects#settings=logins', 'document.readyState==="complete" && !!window.BoardSettings');
    await shown();
    assert.ok(await js(`!!${PANEL}.querySelector('#lg-sup')`), 'the add rows on the projects page');
    await js(`BoardSettings.close()`);
  }],
  ...(process.env.LOGINS_NOT_MAC ? [['G6 Mac only (12 Dec): on another system the tab says plainly that saved logins need a Mac, and offers nothing to add', async () => {
    const other = process.env.LOGINS_NOT_MAC.replace(/\/+$/, '');          // (a second scratch dashboard started with BOARD_LOGINS_PLATFORM=linux)
    assert.ok(!/:8765\b/.test(other), 'never the live dashboard');
    await page.goto(other + '/projects#settings=logins', 'document.readyState==="complete" && !!window.BoardSettings');
    await shown();
    const t = await js(`(()=>{const p=${PANEL};return {store:p.querySelector('[data-focus=store]').innerText,add:!!p.querySelector('#lg-sup,#lg-pass,[data-lg=save]'),red:!!p.querySelector('[data-focus=store] .r')}})()`);
    assert.match(t.store, /^Logins\s+Saved logins need a Mac for now\.$/, t.store);
    assert.ok(!t.add && t.red, 'no rows to add; the message in the warning colour: ' + JSON.stringify(t));
    await sleep(300); await page.shot('logins-not-mac-light-1440x900');
    await js(`BoardSettings.close()`);
  }]] : []),
]);
// whatever failed above: the login this check saved is removed, so the checks after it on this dashboard rank suppliers as before
await js(`fetch('/logins',{cache:'no-store'}).then(r=>r.json()).then(s=>s.logins.some(l=>l.supplier==='pcbway'&&l.user===${JSON.stringify(USER)})?fetch('/logins/remove',
  {method:'POST',cache:'no-store',headers:{'Content-Type':'application/json','X-Project-Token':s.token},body:JSON.stringify({supplier:'pcbway'})}).then(r=>r.status):0)`).catch(() => {});
await page.close();
process.exit(failed ? 1 : 0);
