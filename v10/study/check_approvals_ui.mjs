// Browser click-through of the APPROVALS QUEUE (9 Dec), with real mouse events in headless Chrome on a fresh temporary profile.
//   BOARD_WORK_DATA=<scratch copy> BOARD_WORK_EVENTS=... BOARD_QUOTE_REGISTERS=<scratch> BOARD_DECISION_ROOT=<scratch repo> \
//     node v10/study/check_approvals_ui.mjs http://127.0.0.1:<port>/ <a.step> <a.pdf> <b.step>     [UI_SCREENSHOTS=<folder>] [APPROVALS_UI_PROJECT=<project id>]
// Run it against a scratch dashboard: serve.py of this checkout on another port, its BOARD_WORK_DATA a copy, started with BOARD_QUOTE_DRIVERS=none (no live
// shop driver: a PCBWay card says NO DRIVER) and BOARD_APPROVALS_OFFLINE=1 (every
// executor under the network guard). The env above must be that server's: the agent's side is approvals.py add, run here. Only the MOCK service is ever
// approved; a PCBWay item is queued to show its card and then DECLINED. It refuses port 8765 and the real data folder.
// Covers: cards appear live when an agent queues (no reload), the counts (group, ACTIVITY tab, page title), APPROVE -> running -> price and quote file,
// DECLINE, the decision's local effect, APPROVE ALL (two taps; never the decision), the Settings switch (server-kept, survives a reload) and its
// auto-approval, the persisted dark theme, the phone layout's touch targets.
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { mkdtemp, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, dirname } from 'node:path';
import { fileURLToPath } from 'node:url';
import { chromeBin } from './ux_cdp.mjs';

const [base, ...files] = process.argv.slice(2);
if (!base || files.length < 3) { console.error('usage: check_approvals_ui.mjs <dashboard-url> <a.step> <a.pdf> <b.step>'); process.exit(2); }
const url = new URL(base), WORK = join(dirname(fileURLToPath(import.meta.url)), '..', 'work');
assert.ok(['127.0.0.1', 'localhost'].includes(url.hostname) && url.port && url.port !== '8765', 'a scratch dashboard on another port, never 8765');
for (const k of ['BOARD_WORK_DATA', 'BOARD_QUOTE_REGISTERS', 'BOARD_DECISION_ROOT']) assert.ok(process.env[k], k + ': the scratch server\'s');
assert.ok(!process.env.BOARD_WORK_DATA.replace(/\/$/, '').endsWith('folding-board/v10/work/data'), 'never the real data folder');
const ENV = { ...process.env, BOARD_APPROVALS_OFFLINE: '1', BOARD_QUOTE_DRIVERS: 'none', BOARD_JOB: '' };          // (9 Dec: the live PCBWay/JLCCNC drivers off: the scratch server too)
const chrome = chromeBin();          // (12 Dec: ux_cdp.chromeBin, Chromium on Linux too)
const shots = process.env.UI_SCREENSHOTS; if (shots) await mkdir(shots, { recursive: true });
const profile = await mkdtemp(join(tmpdir(), 'approvals-ui-'));
const child = spawn(chrome, ['--headless=new', '--mute-audio', '--disable-audio-output', '--remote-debugging-port=0', '--user-data-dir=' + profile, '--no-first-run', '--no-default-browser-check',
  '--disable-background-networking', '--disable-component-update', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', 'about:blank'], { stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const errors = [], passed = [];
let ws;

function queue(...args) {                                              // the agent's side: approvals.py add / decide, as an agent runs it
  const r = spawnSync('python3', [join(WORK, 'approvals.py'), ...args, '--json', '--sid', 'a0c0ffee'], { env: ENV, encoding: 'utf8', timeout: 60000 });
  assert.equal(r.status, 0, r.stderr); return JSON.parse(r.stdout);
}
const [stepA, pdfA, stepB] = files;
try {
  let target;
  for (let i = 0; i < 100 && !target; i++) {
    try { const [port] = (await readFile(join(profile, 'DevToolsActivePort'), 'utf8')).split('\n'); [target] = await (await fetch('http://127.0.0.1:' + port + '/json/list')).json(); }
    catch { await sleep(100); }
  }
  ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  let id = 0; const calls = new Map();
  ws.onmessage = ({ data }) => {
    const m = JSON.parse(data);
    if (m.id) { const c = calls.get(m.id); calls.delete(m.id); m.error ? c.reject(Error(m.error.message)) : c.resolve(m.result); }
    if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
  };
  const send = (method, params = {}) => new Promise((resolve, reject) => { const n = ++id; calls.set(n, { resolve, reject }); ws.send(JSON.stringify({ id: n, method, params })); });
  async function js(expression) {
    const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true, timeout: 30000 });
    if (r.exceptionDetails) throw Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    return r.result.value;
  }
  async function until(expression, what, ms = 60000) {
    for (let t = 0; t < ms; t += 150) { if (await js(expression)) return; await sleep(150); }
    throw Error('Timed out: ' + what + '\n' + errors.join('\n'));
  }
  async function click(selector) {                                     // a real mouse click at the element's centre
    const r = await js(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});if(!e)return null;e.scrollIntoView({block:'center'});const b=e.getBoundingClientRect();return {x:b.left+b.width/2,y:b.top+b.height/2,w:b.width,h:b.height}})()`);
    assert.ok(r, 'on screen: ' + selector);
    for (const [type, extra] of [['mouseMoved', {}], ['mousePressed', { button: 'left', buttons: 1, clickCount: 1 }], ['mouseReleased', { button: 'left', buttons: 0, clickCount: 1 }]])
      await send('Input.dispatchMouseEvent', { type, x: r.x, y: r.y, button: 'none', buttons: 0, clickCount: 0, ...extra });
    await sleep(250); return r;
  }
  async function shot(name, sel = '#side') {
    if (!shots) return;
    const b = await js(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});if(!e)return null;const r=e.getBoundingClientRect();return {x:r.left,y:r.top,width:r.width,height:r.height}})()`);
    const r = await send('Page.captureScreenshot', { format: 'png', ...(b && b.width ? { clip: { ...b, scale: 1 } } : {}) });
    await writeFile(join(shots, name + '.png'), Buffer.from(r.data, 'base64'));
  }
  const card = i => `#pane-activity [data-apv-id="${i}"]`;          // (10 Dec: pending in NEEDS YOU, then RUNNING, DONE or History: one card wherever it is)
  const stateOf = i => js(`(document.querySelector(${JSON.stringify(card(i))})||{}).className||''`);
  await send('Page.enable'); await send('Runtime.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });

  // the queue before the page opens: a mock quote, a PCBWay quote (no driver here), a mock form, the bonded-bush decision
  const q1 = queue('add', '--service', 'mock', '--parts', 'carriage_rib', '--file', stepA, '--file', pdfA, '--field', 'material=Aluminum 6061-T6', '--field', 'thickness_mm=8', '--field', 'qty=10', '--why', 'delivered price for the V9 order list');
  const p1 = queue('add', '--service', 'pcbway', '--parts', 'fork_leg_left', '--file', stepB, '--field', 'material=Aluminum 6061-T6', '--field', 'thickness_mm=10', '--field', 'qty=2', '--why', 'second source for the fork legs');
  const f1 = queue('add', '--kind', 'browser_submit', '--service', 'mock', '--title', 'Mock RFQ form', '--field', 'material=6061-T6', '--field', 'qty=4', '--why', 'a supplier form');
  const d1 = queue('decide', '--title', 'Bond the four guide bushes (LOCTITE 660)?', '--parts', 'bush_1l,bush_1r,bush_2l,bush_2r', '--why', 'the only screws-only exception of V9',
    '--set-json', "v10/study/joint_approved.json:bonded_bushes={date}: the owner's OK, approved in the builder");
  await send('Page.navigate', { url: new URL('/p/folding-board/', url).href });          // (13 Dec: the board at its project path; '/' opens the Projects page)
  await until('!!(window.BoardViewer && BoardViewer.ready) && document.querySelectorAll("#approvals .apv-c").length===4', 'four cards');
  assert.equal(await js('document.querySelector("#pane-activity").firstElementChild.id'), 'approvals', 'the queue is on top of ACTIVITY');
  assert.equal(await js('document.querySelector("#approvals .apv-n").textContent'), '4');
  await until('(document.querySelector("#sneeds [data-need=need]")||{}).textContent==="4"', 'the needs-you icon in the header: the 4 waiting for you');
  assert.ok(await js('document.getElementById("side").classList.contains("act-closed") && !document.getElementById("pane-activity").getClientRects().length'), 'ACTIVITY closed by default: its title and its row of icons (11 Dec)');
  assert.ok(await js('document.querySelector("#side > .sh").compareDocumentPosition(document.getElementById("chat")) & Node.DOCUMENT_POSITION_FOLLOWING'), 'the chat is below the activity');
  await click('#sneeds [data-need=need]');
  await until('document.getElementById("approvals").getBoundingClientRect().height>0 && document.getElementById("approvals").getBoundingClientRect().top<innerHeight', 'an icon opens the activity at the queue');
  await until('/^\\(\\d+\\)/.test(document.title) && +document.title.match(/^\\((\\d+)\\)/)[1]>=4', 'the page title counts them');
  assert.ok(await js(`document.querySelector(${JSON.stringify(card(p1.id))}).textContent.includes('NO DRIVER')`), 'a service without a driver says so');
  assert.equal(await js(`document.querySelector(${JSON.stringify(card(q1.id) + ' .apv-svc')}).textContent`), 'MK');
  passed.push('four cards on top of ACTIVITY with their counts');
  await shot('1-light-pending');

  // an agent queues while the page is open: the card arrives by itself (the stream), no reload
  const q2 = queue('add', '--service', 'mock', '--parts', 'fork_leg_left', '--file', stepB, '--field', 'material=Aluminum 6061-T6', '--field', 'thickness_mm=10', '--field', 'qty=2', '--field', 'mock_delay_s=15', '--why', 'fork legs');
  await until(`!!document.querySelector(${JSON.stringify(card(q2.id))})`, 'the new card arrives live');
  passed.push('a new item arrives live');
  // APPROVE: running (a ring), then the price and the saved quote
  await click(card(q2.id) + ' [data-apv="approve"]');
  await until(`/s-(approved|running)/.test(${JSON.stringify('')}+(document.querySelector(${JSON.stringify(card(q2.id))})||{}).className)`, 'running');
  await until(`!!document.querySelector(${JSON.stringify(card(q2.id) + ' .apv-run')})`, 'the ring');
  await shot('2-light-running');
  await until(`((document.querySelector(${JSON.stringify(card(q2.id))})||{}).className||'').includes('s-done')`, 'done', 60000);
  const price = await js(`document.querySelector(${JSON.stringify(card(q2.id) + ' .apv-price')}).textContent`);
  assert.match(price, /^USD \d+\.\d\d$/);
  assert.ok(await js(`!!document.querySelector(${JSON.stringify(card(q2.id) + ' a.apv-q[href*="/file/quote.json"]')})`), 'the quote file link');
  const quote = await js(`fetch(document.querySelector(${JSON.stringify(card(q2.id) + ' a.apv-q')}).href).then(r=>r.json())`);
  assert.equal(quote.approval, q2.id); assert.equal(quote.status, 'MOCK, not a price');
  passed.push('approve -> running -> ' + price + ' and its quote file');
  // DECLINE the form and the PCBWay quote (nothing runs)
  await click(card(f1.id) + ' [data-apv="decline"]');
  await until(`((document.querySelector(${JSON.stringify(card(f1.id))})||{}).className||'').includes('s-declined')`, 'declined');
  await click(card(p1.id) + ' [data-apv="decline"]');
  await until(`((document.querySelector(${JSON.stringify(card(p1.id))})||{}).className||'').includes('s-declined')`, 'declined');
  passed.push('decline');
  // the DECISION: its local effect on approve (the scratch repository's joint_approved.json)
  await click(card(d1.id) + ' [data-apv="eye"]');
  assert.ok(await js(`document.querySelector(${JSON.stringify(card(d1.id) + ' .apv-eff')}).textContent.includes('bonded_bushes')`), 'the effect is shown before approving');
  await click(card(d1.id) + ' [data-apv="approve"]');
  await until(`((document.querySelector(${JSON.stringify(card(d1.id))})||{}).className||'').includes('s-done')`, 'decision done');
  const ja = JSON.parse(await readFile(join(process.env.BOARD_DECISION_ROOT, 'v10/study/joint_approved.json'), 'utf8'));
  const day = (d => d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-' + String(d.getDate()).padStart(2, '0'))(new Date());          // (the server's local day, as approvals.py writes it: the UTC day failed from 00:00 to 01:00 CET)
  assert.equal(ja.bonded_bushes, day + ": the owner's OK, approved in the builder");
  passed.push('decision -> joint_approved.json: ' + ja.bonded_bushes);
  // APPROVE ALL: two more quotes queued; the first tap arms it, the second approves the quotes shown (a pending decision stays)
  const d2 = queue('decide', '--title', 'Keep the plain rear plates as an option?', '--parts', 'left_plate,right_plate');
  const q3 = queue('add', '--service', 'mock', '--parts', 'carriage_rib', '--file', stepA, '--field', 'qty=20', '--field', 'material=Aluminum 6061-T6');
  const q4 = queue('add', '--service', 'mock', '--parts', 'fork_leg_left', '--file', stepB, '--field', 'qty=20', '--field', 'material=Aluminum 6061-T6');
  await until(`!!document.querySelector(${JSON.stringify(card(q4.id))}) && !!document.querySelector(${JSON.stringify(card(d2.id))})`, 'the new items');
  assert.equal(await js('document.querySelector("#approvals .apv-all span").textContent'), 'ALL 3');
  await click('#approvals .apv-all');
  assert.equal(await js('document.querySelector("#approvals .apv-all span").textContent'), 'SURE? 3');          // (one tap only arms it)
  assert.ok((await stateOf(q1.id)).includes('s-pending'), 'one tap approves nothing');
  // the second tap within 3 s approves (a slow headless page can let the 3 s pass between two taps: then that tap arms it again and the next one approves)
  const started = `/s-(approved|running|done)/.test((document.querySelector(${JSON.stringify(card(q1.id))})||{}).className||'')`;
  for (let k = 0; k < 4 && !(await js(started)); k++) await click('#approvals .apv-all');
  for (const i of [q1.id, q3.id, q4.id]) await until(`((document.querySelector(${JSON.stringify(card(i))})||{}).className||'').includes('s-done')`, 'approve all: ' + i, 60000);
  assert.ok((await stateOf(d2.id)).includes('s-pending'), 'approve all never takes a decision');
  passed.push('approve all (3 quotes; the decision waits)');
  // SETTINGS: always allow quote uploads; kept by the server; a new quote then runs without a click
  await click('#psetb');
  await until('!!document.querySelector(".setp #set-approvals .apv-set")', 'the switch in Settings');
  assert.equal(await js('document.querySelector(".setp #set-approvals .apv-set").getAttribute("aria-checked")'), 'false', 'off by default');
  await click('.setp #set-approvals .apv-set');
  await until('document.querySelector(".setp #set-approvals .apv-set").getAttribute("aria-checked")==="true"', 'switched on');
  await shot('4-light-settings', '.setp');
  const server = await (await fetch(new URL('/api/approvals', url))).json();
  assert.equal(server.settings.autoQuotes, true);
  const q5 = queue('add', '--service', 'mock', '--parts', 'carriage_rib', '--file', stepA, '--field', 'qty=50', '--field', 'material=Aluminum 6061-T6');
  assert.equal(q5.state, 'approved'); assert.equal(q5.auto, true);
  await until(`((document.querySelector(${JSON.stringify(card(q5.id))})||{}).className||'').includes('s-done')`, 'auto-approved quote done', 60000);
  assert.ok(await js(`document.querySelector(${JSON.stringify(card(q5.id))}).textContent.includes('AUTO')`), 'marked AUTO');
  passed.push('setting on: a new quote ran by itself');
  // a reload keeps the switch (the server's file), then the DARK theme (this browser's storage) survives a reload too
  await send('Page.reload'); await until('!!(window.BoardViewer && BoardViewer.ready) && !!document.querySelector("#approvals .apv-c")', 'reloaded');
  await click('#psetb'); await until('!!document.querySelector(".setp #set-approvals .apv-set")', 'Settings again');
  assert.equal(await js('document.querySelector(".setp #set-approvals .apv-set").getAttribute("aria-checked")'), 'true', 'the switch survives a reload');
  await click('.setp [data-th="dark"]');
  assert.equal(await js('document.documentElement.getAttribute("data-theme")'), 'dark');
  await click('.setp #set-approvals .apv-set');
  await until('document.querySelector(".setp #set-approvals .apv-set").getAttribute("aria-checked")==="false"', 'switched off again');
  await shot('5-dark-settings', '.setp');
  await click('.setp [data-st="close"]');
  await send('Page.reload'); await until('!!(window.BoardViewer && BoardViewer.ready) && !!document.querySelector("#approvals .apv-c")', 'reloaded dark');
  assert.equal(await js('document.documentElement.getAttribute("data-theme")'), 'dark', 'the dark theme survives a reload');
  const q6 = queue('add', '--service', 'mock', '--parts', 'carriage_rib', '--file', stepA, '--field', 'qty=5');
  assert.equal(q6.state, 'pending', 'switched off: it waits again');
  await until(`!!document.querySelector(${JSON.stringify(card(q6.id))})`, 'the pending card (dark)');
  await js("document.getElementById('ag-done').open=true");          // (10 Dec: q1 is done: it is in DONE, folded until opened)
  await click(card(q1.id) + ' [data-apv="eye"]');
  await shot('6-dark-queue');
  passed.push('setting kept by the server, dark theme kept by the browser');
  // the PHONE: ACTIVITY screen, touch targets of at least 44 px
  await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
  // (10 Dec, round 2) ONE tap on ACTIVITY, as soon as the tab bar shows after the reload (the page still loading, the 3D not ready): the bar takes it from
  // its first moment. The first tap after a reload was lost (the bar had no handler until the dashboard started, up to 100 ms after the viewer was ready).
  await js('window.__phoneOld=1'); await send('Page.reload');
  let loading = null;
  for (let t = 0; t < 60000 && loading === null; t += 10) {          // (an evaluate can fail while the old document goes: that is the reload, not the page)
    loading = await js(`(()=>{if(window.__phoneOld)return null;const b=document.querySelector('#ptabs [data-pm="activity"]');return b&&b.getBoundingClientRect().width>0?!(window.BoardViewer&&BoardViewer.ready):null;})()`).catch(() => null);
    if (loading === null) await sleep(10);
  }
  assert.ok(loading !== null, 'the phone tab bar after the reload');
  await click('#ptabs [data-pm="activity"]');
  await until('!!(window.BoardViewer && BoardViewer.ready) && !!document.querySelector("#approvals .apv-c")', 'phone');
  assert.equal(await js(`document.querySelector('#ptabs [data-pm="activity"]').getAttribute('aria-pressed')`), 'true', 'one tap on ACTIVITY ' + (loading ? 'while the page loaded' : 'right after the reload') + ' counts');
  await until(`!!document.querySelector(${JSON.stringify(card(q6.id) + ' [data-apv="approve"]')}) && document.querySelector(${JSON.stringify(card(q6.id) + ' [data-apv="approve"]')}).getBoundingClientRect().width>0`, 'phone card');
  const size = await js(`(()=>{const b=document.querySelector(${JSON.stringify(card(q6.id) + ' [data-apv="approve"]')}).getBoundingClientRect();return [b.width,b.height]})()`);
  assert.ok(size[0] >= 44 && size[1] >= 44, 'touch target ' + size);
  const wide = await js('document.documentElement.scrollWidth<=innerWidth+1');
  assert.ok(wide, 'no sideways scroll on the phone');
  await shot('7-dark-phone', 'body');
  passed.push('phone: one tap on ACTIVITY ' + (loading ? 'while the page loaded' : 'right after the reload') + ', 44 px targets, no sideways scroll');
  // a PROJECT's own queue (APPROVALS_UI_PROJECT=<project id>): its page, its routes and token; the board's queue does not show it
  const pid = process.env.APPROVALS_UI_PROJECT;
  if (pid) {
    await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await send('Page.navigate', { url: new URL('/p/' + pid + '/', url).href });
    await until('!!(window.BoardViewer && BoardViewer.ready) && !!document.querySelector("#pane-activity") && !!(window.BOARD.project)', 'the project page', 180000);
    const pq = queue('add', '--service', 'mock', '--project', pid, '--parts', 'plate', '--file', stepA, '--field', 'qty=3', '--field', 'material=PETG', '--why', 'a project quote');
    await until(`!!document.querySelector(${JSON.stringify(card(pq.id) + ' [data-apv="approve"]')})`, 'the project card (its page reads its state every 5 s)', 30000);
    await click(card(pq.id) + ' [data-apv="approve"]');
    await until(`((document.querySelector(${JSON.stringify(card(pq.id))})||{}).className||'').includes('s-done')`, 'project quote done', 60000);
    const board = await (await fetch(new URL('/api/approvals', url))).json();
    assert.ok(!board.items.some(x => x.id === pq.id), 'not in the board\'s queue');
    await shot('8-dark-project');
    passed.push('project ' + pid + ': its own queue, approve -> ' + await js(`document.querySelector(${JSON.stringify(card(pq.id) + ' .apv-price')}).textContent`));
  }
  const mine = errors.filter(e => /approvals/i.test(e));
  assert.deepEqual(mine, [], 'no exception from the queue');
  console.log('PASS approvals UI: ' + passed.join(' · ') + (errors.length ? '\n(other page exceptions: ' + errors.length + ': ' + errors.slice(0, 3).join(' | ') + ')' : ''));
} finally {
  try { ws?.close(); } catch { /* closed */ }
  child.kill();
  await sleep(300);
  await rm(profile, { recursive: true, force: true });
}
