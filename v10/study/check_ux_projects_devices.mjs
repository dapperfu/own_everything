// (13 Dec) The projects page: the projects in the left two thirds, the connected devices and the QR to connect another at the right; a phone opens on
// the whole platform, not on one project, and each project and its chat work there.
// D1 a desktop window (1440x900 light, 1280x800 dark): the projects in the left two thirds, DEVICES in the right third; the devices are /api/devices's
//    (name, when last seen); on this Mac the QR of a pairing code with its expiry, made once (not at every refresh), and the Wi-Fi line when the Wi-Fi
//    listener is off (a scratch dashboard has none)
// D2 the code is made anew before it expires (the page's clock moved 29.5 minutes on) and once a device used it (a device paired since)
// D3 Remove asks first (the dialog standard): Cancel keeps the device; Remove removes it on the server and from the list
// P1 a phone (390x844), as a paired device sees it (/api/devices answered with mac false and its own id): one column of projects and no DEVICES
//    block (13 Dec: the devices are in Settings, which open from the projects page): the gear opens Settings, whose Devices tab lists them, its own
//    row marked, no QR and no code made, no sideways scroll
// P2 a project opened from that list is usable on the phone: no sideways scroll; its chat opens, takes a message by real taps and shows it, closes
// R1 (13 Dec: the board is a project like any other, at its project path) the board's row opens /p/folding-board/; (13 Dec: a restart from the
//    platform itself) while the server runs the code it started with (GET /api/server: not stale) the page shows no restart item
// R2 the server's code changed (GET /api/server answered as a stale server answers it): the board's item, 'The builder was updated' with RESTART, at the
//    top of the page, seen at once (desktop and phone); RESTART posts /api/restart with the dashboard's token; held, the item says why in place and
//    offers RESTART again; going ahead, the page waits for the new start and reloads (the answers stand in for the server: nothing restarts here). A
//    real restart on a copy of the code: restart_check.sh (check_restart_ui.mjs S7, S8)
// A scratch dashboard starts no agent: the message is accepted and shown (QUEUED), as the other chat checks do. A paired device is made on the scratch
// dashboard's own data (found by a pairing code only that server made), never anywhere else. Pictures: UI_SCREENSHOTS or PROJECTS_DEVICES_SHOTS.
//   node v10/study/check_ux_projects_devices.mjs <scratch-dashboard-url>
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { execFileSync } from 'node:child_process';
import { existsSync, readFileSync, realpathSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { FIXTURES, args, launch, runTests, sleep } from './ux_cdp.mjs';

const { base } = args('check_ux_projects_devices.mjs');
const HERE = dirname(fileURLToPath(import.meta.url)), WORK = join(HERE, '..', 'work');
const KART = FIXTURES.kart;
const page = await launch({ width: 1440, height: 900, shots: process.env.PROJECTS_DEVICES_SHOTS || process.env.UI_SCREENSHOTS });
const js = e => page.js(e), until = (e, what, ms = 30000) => page.until(e, what, ms);
const shots = [];
async function shot(name) { const f = await page.shot(name); if (f) { shots.push(f); console.log('  picture: ' + f); } }
async function press(expr, what) {                                    // a real click at the centre of the element the expression finds
  const at = await js(`(()=>{const e=${expr};if(!e)return null;e.scrollIntoView({block:'nearest',inline:'nearest'});const r=e.getBoundingClientRect();return r.width?[r.x+r.width/2,r.y+r.height/2]:null;})()`);
  assert.ok(at, what + ': on screen'); await page.click(at[0], at[1]);
}
const size = (width, height, mobile = false) => page.send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile });
const LIB = `document.getElementById('library') && !document.getElementById('library').hidden && document.querySelector('#cards table') && document.querySelector('#device-list li')`;
const pairPosts = () => page.requests.filter(r => r.method === 'POST' && /\/api\/devices\/pair$/.test(r.url)).length;
const devicesGets = () => page.requests.filter(r => r.method === 'GET' && /\/api\/devices$/.test(r.url)).length;
const server = () => js(`fetch('/api/devices',{cache:'no-store'}).then(r=>r.json())`);
async function seen(fn, what, ms) { for (let t = 0; t < ms; t += 100) { if (fn()) return; await sleep(100); } throw Error('Timed out: ' + what); }          // (a condition on this side: the requests seen)

// a paired device on the scratch dashboard's own data: its folder is the one whose devices.json holds the hash of a pairing code this server just made
const MAIN_DATA = (() => { try { return realpathSync(join(execFileSync('git', ['-C', HERE, 'worktree', 'list', '--porcelain'], { encoding: 'utf8' }).split('\n')[0].slice(9), 'v10', 'work', 'data')); } catch { return ''; } })();
async function scratchData() {
  const reply = await js(`fetch('/api/devices/pair',{method:'POST',headers:{'Content-Type':'application/json','X-Board-Token':document.querySelector('meta[name="board-token"]').content},body:'{}'}).then(r=>r.json())`);
  const code = new URL(reply.links[0]).searchParams.get('code'), hash = createHash('sha256').update(code).digest('hex'), port = new URL(base).port;
  const tmp = process.env.TMPDIR || '/tmp';
  const places = [process.env.BOARD_WORK_DATA, process.env.BOARD_UI_SCRATCH && join(process.env.BOARD_UI_SCRATCH, 'serve_' + port, 'data'), join(tmp, 'board-ui', 'serve_' + port, 'data')].filter(Boolean);
  for (const d of places) {
    try {
      if (MAIN_DATA && realpathSync(d) === MAIN_DATA) continue;          // (never the live data)
      if (JSON.parse(readFileSync(join(d, 'devices.json'), 'utf8')).codes.some(c => c.hash === hash)) return d;
    } catch { /* not this one */ }
  }
  throw Error('the scratch dashboard\'s data folder was not found (start it with ui_serve.sh; looked in ' + places.join(', ') + ')');
}
function pairDevice(data, name) {                                    // the real pairing code path (common.pair_code, pair_redeem), under the server's own lock
  const py = existsSync('/usr/bin/python3') ? '/usr/bin/python3' : 'python3';
  const out = execFileSync(py, ['-c', 'import sys,json; sys.path.insert(0, sys.argv[1]); import common as W; c,_=W.pair_code(); d,k=W.pair_redeem(c, sys.argv[2], "127.0.0.1"); print(json.dumps(d))', WORK, name],
    { env: { ...process.env, BOARD_WORK_DATA: data, BOARD_WORK_EVENTS: join(data, '..', 'events.jsonl') }, encoding: 'utf8' });
  return JSON.parse(out.trim().split('\n').pop());
}
let data = '', first = null, second = null;
const rowOf = id => `document.querySelector('#device-list li[data-device="${id}"]')`;
const geometry = () => js(`(()=>{const m=document.querySelector('.lib-main').getBoundingClientRect(),d=document.getElementById('devices').getBoundingClientRect(),bar=document.querySelector('.bar').getBoundingClientRect();
  return {w:innerWidth,h:innerHeight,main:[m.left,m.right,m.top,m.bottom],dev:[d.left,d.right,d.top,d.bottom],bar:bar.bottom,sw:document.documentElement.scrollWidth,
    title:(t=>({text:t.textContent.trim(),font:getComputedStyle(t).fontFamily,up:getComputedStyle(t).textTransform}))(document.getElementById('devices-title'))};})()`);
function twoThirds(g, what) {
  assert.ok(Math.abs(g.dev[0] - g.w * 2 / 3) <= 2 && Math.abs(g.main[1] - g.w * 2 / 3) <= 2, what + ': the projects end and the devices start at two thirds of the window: ' + JSON.stringify(g));
  assert.ok(Math.abs(g.dev[1] - g.w) <= 1 && Math.abs(g.main[0]) <= 1, what + ': the devices reach the right edge, the projects the left: ' + JSON.stringify(g));
  assert.ok(Math.abs(g.dev[2] - g.bar) <= 1 && Math.abs(g.main[2] - g.bar) <= 1 && Math.abs(g.dev[3] - g.h) <= 1, what + ': both from the top bar to the bottom: ' + JSON.stringify(g));
  assert.ok(g.sw <= g.w, what + ': no sideways scroll');
  assert.ok(g.title.text === 'Devices' && /Gabarito/.test(g.title.font) && g.title.up === 'uppercase', what + ': DEVICES in Gabarito capitals: ' + JSON.stringify(g.title));
}
async function listed(what) {                                         // the rows are /api/devices's, in its order, each with when it was last seen
  const s = await server();
  await until(`JSON.stringify([...document.querySelectorAll('#device-list li[data-device]')].map(li=>li.dataset.device))===${JSON.stringify(JSON.stringify(s.devices.map(d => d.id)))}`, what + ': the rows of /api/devices', 10000);
  const rows = await js(`[...document.querySelectorAll('#device-list li[data-device]')].map(li=>({id:li.dataset.device,name:li.querySelector('strong').textContent,seen:li.querySelector('small').textContent,remove:li.querySelector('button').textContent}))`);
  rows.forEach((r, i) => { assert.equal(r.name, s.devices[i].name, what + ': its name'); assert.match(r.seen, /^(This device · )?Seen (just now|\d+ (min|h|days?) ago)$/, what + ': when it was last seen'); assert.equal(r.remove, 'Remove'); });
  return s;
}
const qr = () => js(`(()=>{const p=document.querySelector('#qr svg path');return p?p.getAttribute('d'):''})()`);

const failed = await runTests(page, [
  ['D1 a desktop window: the projects in the left two thirds, DEVICES in the right third (1440x900, light), the devices of /api/devices, this Mac\'s QR made once', async () => {
    await page.goto(base + '/projects', 'document.getElementById("library") && !document.getElementById("library").hidden');
    await js(`localStorage.setItem('folding-board-theme','light')`);
    data = await scratchData(); console.log('  the scratch dashboard\'s data: ' + data);
    first = pairDevice(data, 'Check phone · Chrome');
    page.requests.length = 0; await page.reload(LIB);
    await until(`${rowOf(first.id)} && document.querySelector('#qr svg path')`, 'the new device listed and the QR drawn', 15000);
    const g = await geometry(); twoThirds(g, '1440x900');
    const s = await listed('1440x900');
    assert.ok(await js(`/^One use, until \\d\\d:\\d\\d\\.$/.test(document.getElementById('pair-exp').textContent) && !document.getElementById('pairing').hidden`), 'the code\'s expiry under the QR');
    assert.match(await js(`document.getElementById('pair-line').textContent`), /^Scan this code with your phone’s camera, on the same Wi-Fi, to connect it\.$/, 'one short line of what to do');
    assert.equal(await js(`!document.getElementById('wifi-off').hidden`), !s.lan.on, 'the Wi-Fi line shows when the Wi-Fi listener is off, and only then');
    const reads = devicesGets();          // (the devices are read every 3.5 s: the next reading makes no other code)
    await seen(() => devicesGets() > reads, 'the devices read again', 8000);
    assert.equal(pairPosts(), 1, 'one code, not one per reading');
    await shot('projects_devices_1440_light');
  }],
  ['R1 the board\'s row opens its project path, /p/folding-board/; the server up to date: no restart item at the top of the page', async () => {
    assert.equal(await js(`document.querySelector('#cards tr[data-project="folding-board"] a.card')?.getAttribute('href')`), '/p/folding-board/', 'the board\'s row');
    assert.ok(page.requests.some(r => r.method === 'GET' && /\/api\/server$/.test(r.url)), 'the page asked the server whether its code changed');
    const s = await js(`fetch('/api/server',{cache:'no-store'}).then(r=>r.json())`);
    assert.equal(s.stale, false, 'the scratch dashboard runs the code it started with: ' + JSON.stringify(s));
    assert.deepEqual(await js(`({item:!!document.getElementById('need-restart'),hidden:document.getElementById('builder-update').hidden})`), { item: false, hidden: true }, 'nothing while the server is up to date');
  }],
  ['R2 a stale server: the item at the top of the page, seen at once; RESTART with the dashboard\'s token; held, why in place; going ahead, the page reloads on the new start', async () => {
    let mode = 'stale', real = 0;
    const sent = [], json = d => ({ responseHeaders: [{ name: 'Content-Type', value: 'application/json' }], body: Buffer.from(JSON.stringify(d)).toString('base64') });
    const on = m => {                                                 // (the server's answers as a stale server gives them; a POST /api/restart answered here)
      if (m.method !== 'Fetch.requestPaused') return;
      const id = m.params.requestId;
      if (/\/api\/restart$/.test(m.params.request.url)) { sent.push(m.params.request.headers); page.send('Fetch.fulfillRequest', { requestId: id, responseCode: 202, ...json({ restarting: true, started: real }) }).catch(() => {}); return; }
      page.send('Fetch.getResponseBody', { requestId: id }).then(b => {
        const d = JSON.parse(b.base64Encoded ? Buffer.from(b.body, 'base64').toString('utf8') : b.body); real = d.started;
        if (mode === 'stale') d.stale = true;
        if (mode === 'held') Object.assign(d, { stale: true, held: 'A stress run is running: restart after it ends, or stop it in Analysis.' });
        if (mode === 'restarted') Object.assign(d, { started: d.started + 1, stale: false });
        return page.send('Fetch.fulfillRequest', { requestId: id, responseCode: 200, ...json(d) });
      }).catch(() => page.send('Fetch.continueRequest', { requestId: id }).catch(() => {}));
    };
    const ITEM = `document.getElementById('need-restart')`, token = h => Object.entries(h || {}).find(([k]) => k.toLowerCase() === 'x-board-token')?.[1];
    page.listeners.push(on);
    await page.send('Fetch.enable', { patterns: [{ urlPattern: '*/api/server', requestStage: 'Response' }, { urlPattern: '*/api/restart', requestStage: 'Request' }] });
    try {
      await page.reload(LIB);
      await until(ITEM, 'the item', 15000);
      const at = await js(`(()=>{const e=${ITEM},r=e.getBoundingClientRect(),h=document.querySelector('#library h1').getBoundingClientRect();
        return {title:e.querySelector('.bt').textContent,button:e.querySelector('button[data-act=restart]').textContent,n:document.querySelectorAll('#need-restart').length,seen:r.top>=0&&r.bottom<=innerHeight,top:r.bottom<=h.top,in:!!e.closest('.lib-main')}})()`);
      assert.deepEqual(at, { title: 'The builder was updated', button: 'RESTART', n: 1, seen: true, top: true, in: true }, 'the board\'s item, at the top of the projects, seen at once');
      await shot('projects_restart_1440_light');
      await size(390, 844, true); await sleep(500);
      const m = await js(`(()=>{const e=${ITEM},r=e.getBoundingClientRect(),b=e.querySelector('button').getBoundingClientRect(),w=document.documentElement.clientWidth;
        return {seen:r.left>=0&&r.right<=w+1&&b.right<=w+1&&r.top>=0&&r.bottom<=innerHeight,h:Math.round(b.height),scroll:document.documentElement.scrollWidth<=w+1}})()`);
      assert.ok(m.seen && m.scroll && m.h >= 40, 'on a phone: at the top, it fits, RESTART a finger\'s size: ' + JSON.stringify(m));
      await shot('projects_restart_phone');
      await size(1440, 900); await sleep(400);
      mode = 'held';
      await press(`${ITEM}.querySelector('button[data-act=restart]')`, 'RESTART');
      await until(`${ITEM}?.querySelector('[role=alert]')`, 'why it waits, in the item', 15000);
      const h = await js(`({why:${ITEM}.querySelector('[role=alert]').textContent,button:${ITEM}.querySelector('button[data-act=restart]').textContent,off:${ITEM}.querySelector('button[data-act=restart]').disabled})`);
      assert.deepEqual(h, { why: 'A stress run is running: restart after it ends, or stop it in Analysis.', button: 'RESTART', off: false }, 'held: why, and RESTART offered again');
      const mine = await js(`document.querySelector('meta[name="board-token"]').content`);
      assert.ok(sent.length === 1 && mine && token(sent[0]) === mine, 'one POST /api/restart, with the dashboard\'s token');
      mode = 'restarted';
      await js('window.__beforeRestart=1');
      await press(`${ITEM}.querySelector('button[data-act=restart]')`, 'RESTART');
      await until(`!window.__beforeRestart && document.readyState==='complete' && ${LIB}`, 'the page reloaded on the new start', 30000);
      assert.equal(sent.length, 2, 'the second RESTART posted');
      await sleep(1000); assert.equal(await js(`!!${ITEM}`), false, 'the item gone after the reload');
    } finally {
      await page.send('Fetch.disable').catch(() => {});
      page.listeners.splice(page.listeners.indexOf(on), 1);
    }
  }],
  ['D1 at 1280x800, dark (the page\'s own switch): the same two thirds and one third', async () => {
    await size(1280, 800); await sleep(300);
    await press(`document.getElementById('theme')`, 'the dark switch');
    await until(`document.documentElement.dataset.theme==='dark'`, 'dark');
    twoThirds(await geometry(), '1280x800');
    const ink = await js(`(()=>{const d=getComputedStyle(document.getElementById('devices'));return {bg:getComputedStyle(document.body).backgroundColor,qr:getComputedStyle(document.getElementById('qr')).backgroundColor,line:d.borderLeftColor}})()`);
    assert.equal(ink.qr, 'rgb(255, 255, 255)', 'the QR stays black on white in the dark'); assert.notEqual(ink.bg, 'rgb(255, 255, 255)', 'the page is dark');
    await shot('projects_devices_1280_dark');
    await press(`document.getElementById('theme')`, 'the light switch'); await until(`document.documentElement.dataset.theme==='light'`, 'light again');
  }],
  ['D2 the code is made anew before it expires, and once a device used it', async () => {
    await size(1440, 900); await sleep(300);
    let before = await qr(), posts = pairPosts();
    await js(`(()=>{const now=Date.now.bind(Date),ahead=29.5*60*1000;Date.now=()=>now()+ahead;})()`);          // (the page's clock 29.5 minutes on: the code ends within a minute)
    await until(`(()=>{const p=document.querySelector('#qr svg path');return p&&p.getAttribute('d')!==${JSON.stringify(before)}})()`, 'a new QR before the code expires', 15000);
    assert.equal(pairPosts(), posts + 1, 'one new code');
    await page.reload(LIB); await until(`document.querySelector('#qr svg path')`, 'the QR');
    before = await qr(); posts = pairPosts();
    second = pairDevice(data, 'Check tablet · Safari');          // (a device paired: the code shown may be the one it used)
    await until(`${rowOf(second.id)} && (()=>{const p=document.querySelector('#qr svg path');return p&&p.getAttribute('d')!==${JSON.stringify(before)}})()`, 'the new device listed and a new QR', 15000);
    assert.equal(pairPosts(), posts + 1, 'one new code');
  }],
  ['D3 Remove asks first: Cancel keeps the device; Remove removes it on the server and from the list', async () => {
    const posts = () => page.requests.filter(r => r.method === 'POST' && /\/api\/devices\/revoke$/.test(r.url)).length, n = posts();
    const dialog = `document.querySelector('dialog.bd-confirm[open]')`;
    await press(`${rowOf(second.id)}.querySelector('button')`, 'Remove');
    await until(dialog, 'the question');
    const q = await js(`({title:${dialog}.querySelector('.bd-title').textContent,modal:${dialog}.matches(':modal'),ok:${dialog}.querySelector('[data-bd-ok]').textContent,focus:document.activeElement.hasAttribute('data-bd-no')})`);
    assert.deepEqual(q, { title: 'Remove Check tablet · Safari?', modal: true, ok: 'Remove', focus: true }, 'the question, modal, the safe answer focused');
    await press(`${dialog}.querySelector('[data-bd-no]')`, 'Cancel');
    await until(`!${dialog}`, 'closed');
    assert.equal(posts(), n, 'Cancel removes nothing'); assert.ok((await server()).devices.some(d => d.id === second.id), 'still paired');
    await press(`${rowOf(second.id)}.querySelector('button')`, 'Remove');
    await until(dialog, 'the question again');
    await press(`${dialog}.querySelector('[data-bd-ok]')`, 'Remove in the question');
    await until(`!${rowOf(second.id)} && !${dialog}`, 'the device gone from the list', 10000);
    assert.equal(posts(), n + 1, 'one removal');
    const s = await server(); assert.ok(!s.devices.some(d => d.id === second.id), 'removed on the server');
    await listed('after Remove');
  }],
  ['P1 a phone (390x844) as a paired device: one column of projects, no DEVICES block; the gear\'s Settings lists the devices, its own row marked, no QR and no code, no sideways scroll', async () => {
    // (the scratch dashboard is this Mac: /api/devices is answered as a paired phone gets it, mac false and its own id)
    await page.send('Fetch.enable', { patterns: [{ urlPattern: '*/api/devices', requestStage: 'Response' }] });
    page.listeners.push(m => {
      if (m.method !== 'Fetch.requestPaused') return;
      const id = m.params.requestId;
      page.send('Fetch.getResponseBody', { requestId: id }).then(b => {
        const d = JSON.parse(b.base64Encoded ? Buffer.from(b.body, 'base64').toString('utf8') : b.body); d.mac = false; d.me = first.id;
        return page.send('Fetch.fulfillRequest', { requestId: id, responseCode: 200, responseHeaders: [{ name: 'Content-Type', value: 'application/json' }], body: Buffer.from(JSON.stringify(d)).toString('base64') });
      }).catch(() => page.send('Fetch.continueRequest', { requestId: id }).catch(() => {}));
    });
    await size(390, 844, true);
    page.requests.length = 0; await page.goto(base + '/projects', LIB);
    await until(`/^This device · Seen/.test(${rowOf(first.id)}?.querySelector('small').textContent||'')`, 'its own row (drawn, not shown on the page)', 10000);
    const g = await js(`(()=>{const m=document.querySelector('.lib-main').getBoundingClientRect(),main=document.querySelector('main');
      return {w:innerWidth,main:[m.left,m.right],devices:document.getElementById('devices').getClientRects().length,sw:document.documentElement.scrollWidth,msw:main.scrollWidth,mcw:main.clientWidth,
        wide:[...document.querySelectorAll('main *')].filter(e=>e.getClientRects().length&&e.getBoundingClientRect().right>innerWidth+0.5).map(e=>e.tagName+'#'+e.id+'.'+e.className).slice(0,4)};})()`);
    assert.equal(g.devices, 0, 'no DEVICES block on the phone\'s Projects page: ' + JSON.stringify(g));
    assert.ok(Math.abs(g.main[0] - 16) <= 1 && Math.abs(g.main[1] - (g.w - 16)) <= 1, 'one column, 16 px at each side: ' + JSON.stringify(g));
    assert.ok(g.sw <= g.w && g.msw <= g.mcw && !g.wide.length, 'no sideways scroll: ' + JSON.stringify(g));
    await shot('projects_devices_phone');
    const SET = `document.querySelector('dialog.setp[open]')`;
    await press(`document.getElementById('psetb')`, 'the gear');
    await until(SET, 'Settings', 8000);
    await press(`${SET}.querySelector('.set-tabs [data-tab="devices"]')`, 'its Devices tab');
    await until(`${SET}.querySelector('#set-panel-devices:not([hidden]) #device-list li[data-device="${first.id}"]')`, 'the devices in Settings', 10000);
    assert.ok(!(await js(`!document.getElementById('pairing').hidden`)), 'no QR on the phone: only this Mac makes a code'); assert.equal(pairPosts(), 0, 'no code made');
    const r = await js(`(()=>{const b=${rowOf(first.id)}.querySelector('button').getBoundingClientRect();return [b.width,b.height,b.right]})()`);
    assert.ok(r[1] >= 40 && r[2] <= g.w - 15, 'Remove is a finger\'s size and on screen: ' + r);
    assert.ok(await js(`document.documentElement.scrollWidth<=innerWidth`), 'no sideways scroll in Settings');
    await shot('projects_devices_phone_devices');
    await page.key('Escape'); await until(`!${SET}`, 'Settings closed', 8000);
  }],
  ['P2 a project opened from the list on the phone: usable, no sideways scroll; its chat opens, takes a message by real taps, shows it and closes', async () => {
    await js(`document.querySelector('main').scrollTo(0,0)`);
    await press(`document.querySelector('#cards tr[data-project="${KART}"] a.card')`, 'the kart in the list');
    await until(`location.pathname==='/p/${KART}/' && window.BoardViewer && BoardViewer.ready && document.getElementById('ptabs') && document.getElementById('ptabs').getClientRects().length`, 'the project on the phone', 180000);
    await sleep(1200);
    const tabs = await js(`[...document.querySelectorAll('#ptabs [data-pm]')].filter(b=>b.getClientRects().length).map(b=>b.dataset.pm)`);
    assert.deepEqual(tabs, ['chat', 'activity', '3d'], 'the phone\'s tab bar');
    assert.ok(await js(`document.documentElement.scrollWidth<=innerWidth && document.body.scrollWidth<=innerWidth`), 'no sideways scroll');
    await press(`document.querySelector('#ptabs [data-pm="chat"]')`, 'CHAT');
    await until(`document.body.dataset.pm==='chat' && document.getElementById('chl').getClientRects().length && document.getElementById('cht').getClientRects().length`, 'the chat open');
    const text = 'Phone check ' + Date.now().toString(36) + ': is the kart\'s brake reachable?';
    await press(`document.getElementById('cht')`, 'the message box'); await page.type(text);
    assert.equal(await js(`document.getElementById('cht').value`), text, 'typed');
    const send = await js(`(()=>{const b=document.querySelector('#chf button[type=submit]').getBoundingClientRect();return [b.left,b.right,b.width,b.height]})()`);
    assert.ok(send[0] >= 0 && send[1] <= 390 && send[2] >= 40 && send[3] >= 40, 'Send on screen, a finger\'s size: ' + send);
    await press(`document.querySelector('#chf button[type=submit]')`, 'Send');
    await until(`[...document.querySelectorAll('#chl .cm2.me')].some(m=>m.textContent.includes(${JSON.stringify(text)}))`, 'the message in the chat', 20000);
    const m = await js(`(()=>{const e=[...document.querySelectorAll('#chl .cm2.me')].find(m=>m.textContent.includes(${JSON.stringify(text)})),l=document.getElementById('chl').getBoundingClientRect(),r=e.getBoundingClientRect();
      return {box:document.getElementById('cht').value,status:document.getElementById('compose-status').textContent,inside:r.left>=l.left-1&&r.right<=l.right+1&&r.right<=innerWidth,sw:document.documentElement.scrollWidth}})()`);
    assert.deepEqual([m.box, m.status, m.inside], ['', '', true], 'sent: the box empty, no error, the message on screen in the chat: ' + JSON.stringify(m));
    assert.ok(m.sw <= 390, 'no sideways scroll in the chat');
    await shot('projects_devices_phone_chat');
    await press(`document.querySelector('#ptabs [data-pm="3d"]')`, '3D');
    await until(`document.body.dataset.pm==='3d' && !document.getElementById('chl').checkVisibility()`, 'the chat closed, the 3D view back');
    await page.send('Fetch.disable');
  }],
]);
if (data && first) {          // (the device this check paired goes again: a second run starts as the first did)
  try { execFileSync(existsSync('/usr/bin/python3') ? '/usr/bin/python3' : 'python3', ['-c', 'import sys; sys.path.insert(0, sys.argv[1]); import common as W; W.revoke(sys.argv[2])', WORK, first.id],
    { env: { ...process.env, BOARD_WORK_DATA: data, BOARD_WORK_EVENTS: join(data, '..', 'events.jsonl') } }); } catch { /* removed already */ }
}
await page.close();
process.exit(failed ? 1 : 0);
