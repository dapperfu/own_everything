// (13 Dec) the mobile page is an installable app (a PWA): anyone on a phone can install it
// I1 this Mac (localhost, a secure context): Chrome fetches the manifest and reads it with no errors, calls the Projects page installable
//    (Page.getInstallabilityErrors empty) and runs the service worker /sw.js with scope /; the board and a project's page link the same manifest
// S1 a phone (390x844) as an installed app: display mode standalone asked for, with the notch and the home indicator (safe-area insets 47 at the top,
//    34 at the bottom; Chrome's protocol does not emulate display-mode, so: no rule of the page depends on it): on the board the header keeps clear of
//    the notch and the tab bar's buttons of the home indicator; CHAT by a real tap: the message box and Send sit above the tab bar, clear of both,
//    nothing over them; then dark (the page's own switch): the bar's colour (theme-color) follows
// S2 the Projects page, the installed app's first screen, keeps clear too: portrait (47 / 34) and landscape (the notch at the side: 47 left and right)
// C1 the Projects page on this Mac (1440x900): under the QR the code to type (6 characters, easy to read, the pairing this page made: one use, the
//    expiry line) and the one line on how to install
// N1 a phone that is not paired (wifi_listener.py: this checkout's Wi-Fi listener on the scratch dashboard's data): NOT_PAIRED with the field 'Enter
//    the code shown on your Mac' and the manifest; the code the Mac shows, typed in the field after a real tap, and PAIR THIS DEVICE pressed with a
//    real pointer pair it as the link does: the Projects page opens on the phone and the Mac lists the device (removed again at the end)
// A paired device is made on the scratch dashboard's own data only (found by a pairing code only that server made), never anywhere else.
// Pictures: UI_SCREENSHOTS or PWA_SHOTS.
//   node v10/study/check_ux_pwa.mjs <scratch-dashboard-url>
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { execFileSync, spawn } from 'node:child_process';
import { readFileSync, realpathSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { FIXTURES, args, launch, runTests, sleep } from './ux_cdp.mjs';

const { base, board } = args('check_ux_pwa.mjs');          // (13 Dec: the board at its project path, /p/folding-board/)
const HERE = dirname(fileURLToPath(import.meta.url));
const page = await launch({ width: 1440, height: 900, shots: process.env.PWA_SHOTS || process.env.UI_SCREENSHOTS });
const js = e => page.js(e), until = (e, what, ms = 30000) => page.until(e, what, ms);
async function shot(name) { const f = await page.shot(name); if (f) console.log('  picture: ' + f); }
async function press(expr, what) {                                    // a real click at the centre of the element the expression finds
  const at = await js(`(()=>{const e=${expr};if(!e)return null;e.scrollIntoView({block:'nearest',inline:'nearest'});const r=e.getBoundingClientRect();return r.width?[r.x+r.width/2,r.y+r.height/2]:null;})()`);
  assert.ok(at, what + ': on screen'); await page.click(at[0], at[1]);
}
const size = (width, height, mobile = false) => page.send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile });
const CODE_RE = /^[2-9A-HJKMNP-Z]{3} [2-9A-HJKMNP-Z]{3}$/;          // (6 characters in two groups of 3, no 0/O or 1/I/L)
const LIB = `document.getElementById('library') && !document.getElementById('library').hidden && document.querySelector('#qr svg path') && /\\S/.test(document.getElementById('pair-code').textContent)`;
const BOARD = `window.BoardViewer && BoardViewer.ready && BoardViewer.parts.length && document.getElementById('ptabs')`;
const devicesOnMac = async () => (await fetch(base + '/api/devices', { cache: 'no-store' })).json();
async function installable(what) {                                    // Chrome's own reading of this page's manifest, and whether it would install it
  const m = await page.send('Page.getAppManifest', {});
  assert.equal(m.url, new URL('/manifest.webmanifest', await js('location.href')).href, what + ': the manifest linked');
  assert.deepEqual(m.errors, [], what + ': the manifest read with no errors');
  const errors = (await page.send('Page.getInstallabilityErrors', {})).installabilityErrors;
  assert.deepEqual(errors, [], what + ': installable: ' + JSON.stringify(errors));
  return JSON.parse(m.data);
}

// the scratch dashboard's data folder: the one whose devices.json holds the hash of a pairing code this server just made (never the live data)
const MAIN_DATA = (() => { try { return realpathSync(join(execFileSync('git', ['-C', HERE, 'worktree', 'list', '--porcelain'], { encoding: 'utf8' }).split('\n')[0].slice(9), 'v10', 'work', 'data')); } catch { return ''; } })();
async function scratchData() {
  const reply = await js(`fetch('/api/devices/pair',{method:'POST',headers:{'Content-Type':'application/json','X-Board-Token':document.querySelector('meta[name="board-token"]').content},body:'{}'}).then(r=>r.json())`);
  const code = new URL(reply.links[0]).searchParams.get('code'), hash = createHash('sha256').update(code).digest('hex'), port = new URL(base).port;
  const tmp = process.env.TMPDIR || '/tmp';
  const places = [process.env.BOARD_WORK_DATA, process.env.BOARD_UI_SCRATCH && join(process.env.BOARD_UI_SCRATCH, 'serve_' + port, 'data'), join(tmp, 'board-ui', 'serve_' + port, 'data')].filter(Boolean);
  for (const d of places) {
    try {
      if (MAIN_DATA && realpathSync(d) === MAIN_DATA) continue;
      if (JSON.parse(readFileSync(join(d, 'devices.json'), 'utf8')).codes.some(c => c.hash === hash)) return d;
    } catch { /* not this one */ }
  }
  throw Error('the scratch dashboard\'s data folder was not found (start it with ui_serve.sh; looked in ' + places.join(', ') + ')');
}
function wifiListener(data) {                                         // what a phone on the Wi-Fi gets, on the scratch dashboard's data (wifi_listener.py)
  const child = spawn('python3', [join(HERE, 'wifi_listener.py')], { stdio: ['pipe', 'pipe', 'inherit'], env: { ...process.env, BOARD_WORK_DATA: data, BOARD_WORK_EVENTS: join(data, '..', 'events.jsonl') } });
  process.once('exit', () => { try { child.kill('SIGKILL'); } catch { /* gone */ } });
  return new Promise((resolve, reject) => {
    let out = '';
    child.stdout.on('data', b => { out += b; const m = out.match(/^(\d+)\n/); if (m) resolve({ port: +m[1], stop: () => child.kill() }); });
    child.once('exit', c => reject(Error('the Wi-Fi listener ended (' + c + ')')));
  });
}
async function removeOnMac(id) {                                      // DEVICES' Remove, as this Mac's Projects page calls it (its token)
  const token = ((await (await fetch(base + '/projects')).text()).match(/<meta name="board-token" content="([^"]+)"/) || [])[1] || '';
  return (await fetch(base + '/api/devices/revoke', { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Board-Token': token }, body: JSON.stringify({ id }) })).ok;
}
async function phoneStandalone(on) {                                 // an installed app on an iPhone with a notch: standalone, insets 47 top and 34 bottom
  await page.send('Emulation.setEmulatedMedia', { features: on ? [{ name: 'display-mode', value: 'standalone' }] : [] });
  await page.send('Emulation.setSafeAreaInsetsOverride', { insets: on ? { top: 47, bottom: 34, left: 0, right: 0 } : { top: 0, bottom: 0, left: 0, right: 0 } });
}
const INSETS = `(()=>{const p=document.createElement('div');p.style.cssText='position:fixed;top:0;left:0;padding:env(safe-area-inset-top) env(safe-area-inset-right) env(safe-area-inset-bottom) env(safe-area-inset-left)';
  document.body.append(p);const s=getComputedStyle(p),r=[s.paddingTop,s.paddingRight,s.paddingBottom,s.paddingLeft].map(parseFloat);p.remove();return r;})()`;
const LAYOUT = `(()=>{const H=innerHeight,W=innerWidth,vis=e=>!!e&&e.getClientRects().length>0&&getComputedStyle(e).visibility!=='hidden',box=e=>{const b=e.getBoundingClientRect();return [b.left,b.right,b.top,b.bottom];};
  const hit=e=>{const b=e.getBoundingClientRect(),h=document.elementFromPoint(b.left+b.width/2,b.top+b.height/2);return !!h&&(h===e||e.contains(h));};
  const bar=[...document.querySelectorAll('.bar button,.bar a,.bar h1')].filter(vis).map(box),tabs=[...document.querySelectorAll('#ptabs button')].filter(vis);
  const t=document.getElementById('cht'),s=document.querySelector('#chf button[type=submit]'),nav=document.getElementById('ptabs').getBoundingClientRect();
  return {H,W,bar,tabs:tabs.map(box),tabsHit:tabs.every(hit),nav:[nav.top,nav.bottom],box:vis(t)?box(t):null,send:vis(s)?box(s):null,hit:vis(t)?[hit(t),hit(s)]:null,sw:document.documentElement.scrollWidth,
    theme:document.documentElement.dataset.theme||'light',tint:document.querySelector('meta[name="theme-color"]').content,bg:getComputedStyle(document.documentElement).getPropertyValue('--bg').trim()};})()`;
function clear(g, what) {                                             // the header below the notch; the tab bar's buttons above the home indicator, its ground to the edge
  assert.ok(g.bar.length && g.bar.every(b => b[2] >= 47 - 0.5), what + ': the header\'s controls below the notch: ' + JSON.stringify(g.bar));
  assert.ok(g.tabs.length >= 3 && g.tabs.every(b => b[3] <= g.H - 34 + 0.5 && b[0] >= -0.5 && b[1] <= g.W + 0.5) && g.tabsHit, what + ': the tab bar\'s buttons above the home indicator: ' + JSON.stringify(g.tabs));
  assert.ok(Math.abs(g.nav[1] - g.H) <= 1, what + ': the tab bar\'s ground reaches the bottom edge: ' + JSON.stringify(g.nav));
  assert.ok(g.sw <= g.W, what + ': no sideways scroll');
}
function chatClear(g, what) {                                         // the message box and Send above the tab bar, clear of the notch and the home indicator
  for (const [name, b] of [['the message box', g.box], ['Send', g.send]])
    assert.ok(b && b[2] >= 47 && b[3] <= g.nav[0] + 0.5 && b[3] <= g.H - 34 && b[0] >= 0 && b[1] <= g.W, what + ': ' + name + ' above the tab bar and clear: ' + JSON.stringify(g));
  assert.deepEqual(g.hit, [true, true], what + ': nothing over the message box or Send');
}
let data = '', wifi = null, paired = null, shown = '';

const failed = await runTests(page, [
  ['I1 this Mac: Chrome reads the manifest with no errors and calls the Projects page installable; the service worker /sw.js runs with scope /', async () => {
    await page.goto(base + '/projects', LIB);
    await js(`localStorage.setItem('folding-board-theme','light')`);
    const m = await installable('the Projects page');
    assert.deepEqual([m.name, m.start_url, m.scope, m.display], ['Own Everything', '/projects', '/', 'standalone'], 'the app: its name, /projects to start, standalone');
    const sw = await js(`Promise.race([navigator.serviceWorker.ready.then(r=>({scope:r.scope,script:r.active&&r.active.scriptURL})),new Promise(r=>setTimeout(()=>r(null),20000))])`);
    assert.deepEqual(sw, { scope: base + '/', script: base + '/sw.js' }, 'the service worker active, scope /');
  }],
  ['I1 the board and a project\'s page link the same manifest and are installable; the service worker answers nothing (the pages come from the server)', async () => {
    await page.goto(board, BOARD);
    await installable('the board');
    await page.goto(base + '/p/' + FIXTURES.kart + '/', `document.querySelector('link[rel="manifest"]') && document.querySelector('meta[name="project-token"]')`);
    await installable('the kart\'s page');
    const nav = await js(`(()=>{const e=performance.getEntriesByType('navigation')[0];return {sw:!!navigator.serviceWorker.controller,start:e.workerStart,size:e.transferSize}})()`);
    assert.ok(nav.sw && nav.start === 0 && nav.size > 0, 'controlled by the service worker, yet the page came over the network, not from it: ' + JSON.stringify(nav));
  }],
  ['S1 a phone (390x844) as an installed app, the notch and the home indicator: the board\'s header and tab bar keep clear; CHAT by a real tap: the message box and Send above the tab bar', async () => {
    await size(390, 844, true); await phoneStandalone(true);
    await page.goto(board, BOARD + ` && document.getElementById('ptabs').getClientRects().length`);
    // (Chrome's DevTools protocol does not emulate display-mode here, and headless Chrome has no app windows: the page has no rule that depends on
    // the display mode, so an installed app lays out as this view does with the same insets)
    const mode = await js(`({standalone:matchMedia('(display-mode: standalone)').matches,rules:[...document.styleSheets].flatMap(s=>{try{return [...s.cssRules]}catch(e){return []}}).filter(r=>/display-mode/.test(r.conditionText||(r.media&&r.media.mediaText)||'')).length})`);
    console.log('  display-mode standalone emulated by this Chrome: ' + mode.standalone);
    assert.equal(mode.rules, 0, 'no rule of the page depends on the display mode');
    assert.deepEqual(await js(INSETS), [47, 0, 34, 0], 'the insets an iPhone with a notch reports');
    clear(await js(LAYOUT), 'the 3D view');
    await press(`document.querySelector('#ptabs [data-pm="chat"]')`, 'CHAT');
    await until(`document.body.dataset.pm==='chat' && document.getElementById('cht').getClientRects().length`, 'the chat open');
    await press(`document.getElementById('cht')`, 'the message box');
    assert.equal(await js(`document.activeElement.id`), 'cht', 'the message box takes the tap');
    const g = await js(LAYOUT); clear(g, 'the chat'); chatClear(g, 'the chat');
    assert.deepEqual([g.theme, g.tint], ['light', '#ffffff'], 'white, and the bar white');
    await js(`document.activeElement.blur()`); await sleep(300);
    await shot('pwa_phone_standalone_light');
  }],
  ['S1 dark (the page\'s own switch, Settings\' theme): the bar\'s colour follows the dark ground; the tab bar and the message box keep clear', async () => {
    await js(`BoardViewer.setTheme('dark')`);
    await until(`document.documentElement.dataset.theme==='dark'`, 'dark');
    await until(`document.querySelector('meta[name="theme-color"]').content===getComputedStyle(document.documentElement).getPropertyValue('--bg').trim()`, 'the bar\'s colour follows', 5000);
    const g = await js(LAYOUT); clear(g, 'dark'); chatClear(g, 'dark');
    assert.ok(g.tint !== '#ffffff' && g.tint === g.bg, 'the bar\'s colour is the dark ground: ' + g.tint);
    await shot('pwa_phone_standalone_dark');
    await js(`BoardViewer.setTheme('light')`);
    await until(`document.documentElement.dataset.theme!=='dark' && document.querySelector('meta[name="theme-color"]').content==='#ffffff'`, 'light again, the bar white');
  }],
  ['S2 the Projects page, the app\'s first screen, keeps clear of the notch and the home indicator too: portrait, and landscape with the notch at the side', async () => {
    await page.goto(base + '/projects', `document.getElementById('library') && !document.getElementById('library').hidden`);
    const edge = () => js(`(()=>{const r=s=>document.querySelector(s).getBoundingClientRect();return {H:innerHeight,W:innerWidth,bar:r('.bar').top,main:r('main').bottom,logo:r('.bar .logo').left,theme:r('#theme').right,sw:document.documentElement.scrollWidth}})()`);
    let e = await edge();
    assert.ok(e.bar >= 47 && e.main <= e.H - 34 && e.sw <= e.W, 'portrait: the bar below the notch, the page above the home indicator: ' + JSON.stringify(e));
    await shot('pwa_projects_phone_standalone');
    await size(844, 390, true); await page.send('Emulation.setSafeAreaInsetsOverride', { insets: { top: 0, bottom: 21, left: 47, right: 47 } }); await sleep(500);
    e = await edge();
    assert.ok(e.logo >= 47 && e.theme <= e.W - 47 && e.main <= e.H - 21 && e.sw <= e.W, 'landscape: the bar\'s ends clear of the notch, the page above the home indicator: ' + JSON.stringify(e));
  }],
  ['C1 the Projects page on this Mac: under the QR the code to type (this page\'s pairing, one use) and the line on how to install', async () => {
    await phoneStandalone(false); await size(1440, 900);
    await page.goto(base + '/projects', LIB);
    data = await scratchData(); console.log('  the scratch dashboard\'s data: ' + data);
    await page.reload(LIB);
    const p = await js(`(()=>{const q=document.getElementById('qr').getBoundingClientRect(),c=document.getElementById('pair-code'),s=document.getElementById('pair-short'),l=document.getElementById('install-line'),cs=getComputedStyle(c);
      return {code:c.textContent,line:s.textContent,shown:!s.hidden&&!l.hidden&&c.getClientRects().length>0,below:c.getBoundingClientRect().top>=q.bottom,exp:document.getElementById('pair-exp').textContent,
        install:l.textContent,after:l.getBoundingClientRect().top>=c.getBoundingClientRect().bottom,font:cs.fontFamily,weight:cs.fontWeight,size:parseFloat(cs.fontSize),sw:document.documentElement.scrollWidth,w:innerWidth};})()`);
    assert.match(p.code, CODE_RE, 'six characters, easy to read, in two groups');
    assert.ok(p.shown && p.below, 'under the QR: ' + JSON.stringify(p));
    assert.equal(p.line, 'Or type this code: ' + p.code, 'one short line');
    assert.match(p.exp, /^One use, until \d\d:\d\d\.$/, 'one use, and when it ends');
    assert.equal(p.install, 'iPhone: Share > Add to Home Screen, then type the code in the app. Android: Chrome menu > Add to Home screen.', 'the line on how to install');
    assert.ok(p.after && /JetBrains Mono/.test(p.font) && p.weight === '500' && p.size >= 22 && p.sw <= p.w, 'large and readable, the install line under it: ' + JSON.stringify(p));
    const codes = JSON.parse(readFileSync(join(data, 'devices.json'), 'utf8')).codes;
    assert.equal(codes.at(-1).short, createHash('sha256').update('short:' + p.code.replace(' ', '')).digest('hex'), 'the pairing this page just made (the QR\'s): its typed code');
    shown = p.code;
    await shot('pwa_projects_code_under_qr');
  }],
  ['N1 a phone that is not paired: NOT_PAIRED with the field; the code the Mac shows, typed after a real tap, and PAIR THIS DEVICE pair it as the link does', async () => {
    assert.ok(data && shown, 'C1 found the data folder and the code');
    wifi = await wifiListener(data);
    const phone = 'http://127.0.0.1:' + wifi.port, before = await devicesOnMac();
    await size(390, 844, true);
    await page.goto(phone + '/projects', `document.getElementById('short')`);
    const n = await js(`({title:document.querySelector('h1').textContent,label:document.querySelector('label[for="short"]').textContent,button:document.querySelector('form button[type=submit]').textContent,
      action:document.querySelector('form').getAttribute('action'),sw:document.documentElement.scrollWidth,w:innerWidth,field:document.getElementById('short').getBoundingClientRect().height})`);
    assert.deepEqual([n.title, n.label, n.button, n.action], ['Not paired', 'Enter the code shown on your Mac', 'PAIR THIS DEVICE', '/pair'], 'the field and its button');
    assert.ok(n.sw <= n.w && n.field >= 44, 'no sideways scroll; a field a finger can tap: ' + JSON.stringify(n));
    await installable('the NOT_PAIRED page (a phone that is not paired reads the manifest)');
    await shot('pwa_not_paired_phone');
    await press(`document.getElementById('short')`, 'the field');
    assert.equal(await js(`document.activeElement.id`), 'short', 'the field takes the tap');
    await page.type(shown.toLowerCase());          // (as a phone's keyboard may send it: lower case, the space)
    await shot('pwa_not_paired_code_typed');
    await press(`document.querySelector('form button[type=submit]')`, 'PAIR THIS DEVICE');
    await until(`location.port===${JSON.stringify(String(wifi.port))} && location.pathname==='/projects' && document.getElementById('library') && !document.getElementById('library').hidden`, 'the Projects page on the phone, paired', 30000);
    const after = await devicesOnMac(), added = after.devices.filter(d => !before.devices.some(b => b.id === d.id));
    assert.equal(added.length, 1, 'the Mac lists the new device: ' + JSON.stringify(added));
    paired = added[0];
    assert.ok(await js(`fetch('/api/devices',{cache:'no-store'}).then(r=>r.json()).then(d=>d.me===${JSON.stringify(paired.id)})`), 'the phone is that device');
    await sleep(800); await shot('pwa_paired_phone_projects');
  }],
]);
if (paired && !await removeOnMac(paired.id).catch(() => false)) console.log('  the paired device was not removed: ' + paired.id);          // (a second run starts as the first did)
if (wifi) wifi.stop();
await page.close();
process.exit(failed ? 1 : 0);
