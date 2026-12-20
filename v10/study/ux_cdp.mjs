// Shared Chrome DevTools helpers for the workbench browser checks (check_workbench_ui.mjs, check_ux_*.mjs).
// Headless Chrome on a fresh profile, never the owner's browser. Run the checks against a scratch dashboard (a copy of the data on
// another port), never the live one on :8765. Set CHROME_BIN for Chromium, UI_SCREENSHOTS to a folder to keep pictures.
import assert from 'node:assert/strict';
import { spawn } from 'node:child_process';
import { mkdtemp, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join, delimiter } from 'node:path';
import { statSync } from 'node:fs';

export const mac = process.platform === 'darwin';
export const ALT = 1, CTRL = 2, META = 4, SHIFT = 8;
export const CMD = mac ? META : CTRL;
export const sleep = ms => new Promise(r => setTimeout(r, ms));
export const FIXTURES = {                                            // the UX audit's fixture projects (9 Dec): override with UX_<NAME>=<project id>
  kart: process.env.UX_KART || '7da6624172abd9a7db09', tray: process.env.UX_TRAY || '242e8009a6cf0e091c3f',
  camera: process.env.UX_CAMERA || 'c40265cef1f317115fef', clip: process.env.UX_CLIP || '667627d5c232027d2909', empty: process.env.UX_EMPTY || 'f93aa664fc2e8e65f4c7'
};
const KEYS = {                                                       // key: [windowsVirtualKeyCode, code, text]
  Escape: [27, 'Escape'], Enter: [13, 'Enter', '\r'], Tab: [9, 'Tab'], ' ': [32, 'Space', ' '], ArrowDown: [40, 'ArrowDown'], ArrowUp: [38, 'ArrowUp'],
  ArrowLeft: [37, 'ArrowLeft'], ArrowRight: [39, 'ArrowRight'], Home: [36, 'Home'], End: [35, 'End'], Delete: [46, 'Delete'], Backspace: [8, 'Backspace'],
  F10: [121, 'F10'], ContextMenu: [93, 'ContextMenu'], Meta: [91, 'MetaLeft'], Control: [17, 'ControlLeft'], Shift: [16, 'ShiftLeft'], Alt: [18, 'AltLeft'], '?': [191, 'Slash', '?']
};

// (13 Dec: the board is a project like any other, opened at its project path) the board's page; '/' opens the
// Projects page. A check opens the board at base + BOARD_PATH, its places after it (base + BOARD_PATH + '#ws=design'): args() gives it as board
export const BOARD_PATH = '/p/folding-board/';

// usage(): the command line every check takes: <dashboard-url> <project-id>
export function args(name) {
  const [base, project] = process.argv.slice(2);
  if (!base) { console.error('usage: ' + name + ' <dashboard-url> [project-id]'); process.exit(2); }
  if (/:8765\b/.test(base)) { console.error('REFUSED: :8765 is the live dashboard; run against a scratch copy'); process.exit(2); }
  const root = base.replace(/\/+$/, '');
  return { base: root, project: project || FIXTURES.kart, board: root + BOARD_PATH };
}

// (12 Dec, the open-source lane's fresh install) the browser: CHROME_BIN, else Google Chrome or Chromium where the system puts them (on Linux the
// first of google-chrome, google-chrome-stable, chromium, chromium-browser on the PATH; until 12 Dec only google-chrome, so a Chromium-only Linux ran no check)
export function chromeBin() {
  if (process.env.CHROME_BIN) return process.env.CHROME_BIN;
  const apps = ['/Applications/Google Chrome.app/Contents/MacOS/Google Chrome', '/Applications/Chromium.app/Contents/MacOS/Chromium'];
  const names = ['google-chrome', 'google-chrome-stable', 'chromium', 'chromium-browser'];
  const onPath = (process.env.PATH || '').split(delimiter).filter(Boolean).flatMap(d => names.map(n => join(d, n)));
  return (mac ? apps : []).concat(onPath).find(f => { try { return statSync(f).isFile(); } catch { return false; } }) || (mac ? apps[0] : 'google-chrome');
}

// camera: (13 Dec) Chrome's own test camera and microphone, allowed without asking (the New project page: check_ux_new_project.mjs)
export async function launch({ width = 1440, height = 900, shots = process.env.UI_SCREENSHOTS, camera = false } = {}) {
  const chrome = chromeBin();
  const profile = await mkdtemp(join(tmpdir(), 'ux-cdp-'));
  const child = spawn(chrome, ['--headless=new', '--remote-debugging-port=0', '--user-data-dir=' + profile, '--no-first-run', '--no-default-browser-check',
    '--disable-background-networking', '--disable-component-update', '--use-angle=swiftshader', '--enable-unsafe-swiftshader',
    '--mute-audio', '--disable-audio-output',          // (a check never opens the speakers: the fake microphone beeps, the test videos speak; muted alone, Chrome still opens them)
    ...(camera ? ['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'] : []), 'about:blank'], { stdio: 'ignore' });
  const stop = () => { try { child.kill('SIGKILL'); } catch {} };          // (a check that is stopped never leaves its Chrome running)
  process.once('exit', stop);
  for (const [sig, n] of [['SIGINT', 2], ['SIGTERM', 15], ['SIGHUP', 1]]) process.once(sig, () => { stop(); process.exit(128 + n); });
  let target;
  for (let i = 0; i < 150 && !target; i++) {
    try { const [port] = (await readFile(join(profile, 'DevToolsActivePort'), 'utf8')).split('\n'); [target] = (await (await fetch('http://127.0.0.1:' + port + '/json/list')).json()).filter(t => t.type === 'page'); }
    catch { await sleep(100); }
  }
  if (!target) { child.kill(); throw Error('Chrome did not start'); }
  const ws = new WebSocket(target.webSocketDebuggerUrl);
  await new Promise((res, rej) => { ws.onopen = res; ws.onerror = rej; });
  let id = 0; const calls = new Map(), errors = [], requests = [], listeners = [];
  ws.onmessage = ({ data }) => {
    const m = JSON.parse(data);
    if (m.id) { const c = calls.get(m.id); calls.delete(m.id); if (c) m.error ? c.reject(Error(m.error.message)) : c.resolve(m.result); return; }
    if (m.method === 'Runtime.exceptionThrown') errors.push(m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text);
    if (m.method === 'Network.requestWillBeSent') requests.push({ method: m.params.request.method, url: m.params.request.url });
    for (const fn of listeners) fn(m);
  };
  const send = (method, params = {}) => new Promise((resolve, reject) => { const n = ++id; calls.set(n, { resolve, reject }); ws.send(JSON.stringify({ id: n, method, params })); });
  async function js(expression) {
    const r = await send('Runtime.evaluate', { expression, returnByValue: true, awaitPromise: true, timeout: 60000 });
    if (r.exceptionDetails) throw Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    return r.result.value;
  }
  // (14 Dec) a condition that is a promise (a fetch of the server's state) is awaited: until then it was a promise, always true, and a wait on
  // the server passed at once, before the change it waited for had landed
  async function until(expression, what, ms = 90000) {
    for (let t = 0; t < ms; t += 150) { if (await js('(async()=>{try{return !!(await (' + expression + '))}catch(e){return false}})()')) return; await sleep(150); }
    throw Error('Timed out: ' + what);
  }
  const mouse = (type, x, y, extra = {}) => send('Input.dispatchMouseEvent', { type, x, y, button: 'none', buttons: 0, clickCount: 0, modifiers: 0, ...extra });
  async function click(x, y, { button = 'left', modifiers = 0, count = 1, hold = 0 } = {}) {
    const buttons = button === 'right' ? 2 : button === 'middle' ? 4 : 1;
    await mouse('mouseMoved', x, y, { modifiers });
    for (let c = 1; c <= count; c++) {
      await mouse('mousePressed', x, y, { button, buttons, clickCount: c, modifiers });
      if (hold) await sleep(hold);
      await mouse('mouseReleased', x, y, { button, buttons: 0, clickCount: c, modifiers });
    }
    await sleep(300);
  }
  async function key(k, modifiers = 0, extra = {}) {
    const [vk, code, text] = KEYS[k] || [k.toUpperCase().charCodeAt(0), 'Key' + k.toUpperCase(), k];
    const t = text && !(modifiers & (CTRL | META | ALT)) ? { text, unmodifiedText: text } : {};
    // (no native key code: with one, Chrome hands a key the page did not use to macOS, which plays its alert sound; --mute-audio does not cover it)
    await send('Input.dispatchKeyEvent', { type: t.text ? 'keyDown' : 'rawKeyDown', key: k, code, windowsVirtualKeyCode: vk, modifiers, ...t, ...extra });
    await send('Input.dispatchKeyEvent', { type: 'keyUp', key: k, code, windowsVirtualKeyCode: vk, modifiers });
    await sleep(250);
  }
  const type = text => send('Input.insertText', { text });
  async function shot(name) {
    if (!shots) return null;
    await mkdir(shots, { recursive: true });
    const r = await send('Page.captureScreenshot', { format: 'png' }), file = join(shots, name + '.png');
    await writeFile(file, Buffer.from(r.data, 'base64')); return file;
  }
  const READY = 'window.BoardViewer && BoardViewer.ready && BoardViewer.parts.length && BoardViewer.canvas.clientWidth';
  async function goto(url, ready = READY) {                         // (a mark on the old page: never test the page that is going away)
    await js('window.__uxOld=1').catch(() => {});
    await send('Page.navigate', { url });
    await until('!window.__uxOld && document.readyState==="complete" && (' + ready + ')', 'the page at ' + url, 180000);
    await sleep(1200);
  }
  async function reload(ready = READY) {
    await js('window.__uxOld=1');
    await send('Page.reload', { ignoreCache: true });
    await until('!window.__uxOld && document.readyState==="complete" && (' + ready + ')', 'the reloaded page', 180000);
    await sleep(1200);
  }
  // A box around an element (centre x, y and its rectangle): null when it is not rendered.
  async function box(selector) {
    return js('(()=>{const e=document.querySelector(' + JSON.stringify(selector) + ');if(!e)return null;const r=e.getBoundingClientRect();if(!r.width&&!r.height)return null;return {x:r.x+r.width/2,y:r.y+r.height/2,left:r.left,top:r.top,width:r.width,height:r.height};})()');
  }
  async function close() { try { ws.close(); } catch {} child.kill(); await sleep(300); await rm(profile, { recursive: true, force: true }).catch(() => {}); }
  await send('Runtime.enable'); await send('Page.enable'); await send('Network.enable');
  await send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: false });
  await send('Emulation.setFocusEmulationEnabled', { enabled: true });
  return { send, js, until, mouse, click, key, type, shot, goto, reload, box, close, errors, requests, listeners, width, height };
}

// A list of named tests: each runs in order, prints PASS or FAIL, and also asserts that the page threw nothing while it ran.
export async function runTests(page, tests) {
  let failed = 0;
  for (const [name, fn] of tests) {
    page.errors.length = 0;
    try {
      await fn();
      assert.deepEqual(page.errors, [], 'no page exceptions');
      console.log('PASS ' + name);
    } catch (error) {
      failed++;
      console.log('FAIL ' + name + ': ' + (error && error.message || error) + (page.errors.length ? '\n  page errors:\n  ' + page.errors.join('\n  ') : ''));
    }
  }
  console.log((tests.length - failed) + '/' + tests.length + ' checks passed.');
  return failed;
}

// Viewer helpers shared by the checks (all read the page's public BoardViewer API).
// (10 Dec, round 2) A sample of the view is ONE pick pass (BoardViewer.pickMany: what a click picks at each point), not a pass per point: 361 raycasts
// in one evaluate passed CDP's 60 s limit on a loaded Mac. Pages without pickMany (older code a check is run against) fall back to a raycast per point.
const PICK_IDS = '(pts=>BoardViewer.pickMany?BoardViewer.pickMany(pts):pts.map(q=>{const h=BoardViewer.raycast(q[0],q[1]);return h?h.id:null;}))';
export const viewer = {
  cam: '({dist:BoardViewer.cam.dist,target:BoardViewer.cam.target.slice()})',
  idle: '!BoardViewer.flying()',
  // the part ids a click picks at canvas points [[x, y], ...] (an in-page function: viewer.pickIds + '(points)')
  pickIds: PICK_IDS,
  // the screen point (canvas pixels) of a part's own surface, null when it is hidden or behind the camera
  at: id => 'BoardViewer.toScreen(BoardViewer.anchor(' + JSON.stringify(id) + '))',
  // the canvas' page rectangle
  canvas: '(()=>{const r=BoardViewer.canvas.getBoundingClientRect();return {left:r.left,top:r.top,width:r.width,height:r.height};})()',
  // a page point on the bare canvas (no part, no overlay on top): null when there is none
  empty: `(()=>{const c=BoardViewer.canvas.getBoundingClientRect(),pts=[];for(const fx of [.5,.3,.7,.15,.85])for(let i=2;i<19;i++)pts.push([c.width*fx,c.height*i/20]);
    const ids=${PICK_IDS}(pts),k=pts.findIndex((q,n)=>!ids[n] && document.elementFromPoint(c.left+q[0],c.top+q[1])===BoardViewer.canvas);return k<0?null:[c.left+pts[k][0],c.top+pts[k][1]];})()`,
  // visible parts: id -> a page point where a click on the canvas picks it
  parts: `(()=>{const c=BoardViewer.canvas.getBoundingClientRect(),pts=[],seen=new Map();for(let i=1;i<20;i++)for(let j=1;j<20;j++)pts.push([c.width*i/20,c.height*j/20]);
    const ids=${PICK_IDS}(pts);pts.forEach((q,n)=>{const id=ids[n];if(id&&!seen.has(id)&&document.elementFromPoint(c.left+q[0],c.top+q[1])===BoardViewer.canvas)seen.set(id,[c.left+q[0],c.top+q[1]]);});return Object.fromEntries(seen);})()`
};
// Pixels of the 3D view, read with gl.readPixels in a BoardViewer.onFrame hook (after the frame that shows the current state).
// read(page, rect) -> {w, h, at(x, y) -> [r, g, b]} in canvas CSS pixels; rect = {x, y, w, h}.
export async function installReader(page) {
  await page.js(`(()=>{if(window.__uxReader)return;window.__uxReader=1;window.__uxRead=null;window.__uxOut=null;const gl=BoardViewer.canvas.getContext('webgl');
    BoardViewer.onFrame(()=>{const r=window.__uxRead;if(!r)return;window.__uxRead=null;const c=BoardViewer.canvas,d=c.width/c.clientWidth;
      const x0=Math.max(0,Math.round(r.x*d)),y0=Math.max(0,Math.round(r.y*d)),w=Math.max(1,Math.min(c.width-x0,Math.round(r.w*d))),h=Math.max(1,Math.min(c.height-y0,Math.round(r.h*d)));
      const px=new Uint8Array(4*w*h);gl.readPixels(x0,c.height-y0-h,w,h,gl.RGBA,gl.UNSIGNED_BYTE,px);window.__uxOut={x0,y0,w,h,d,px:Array.from(px)};});})()`);
}
export async function readPixels(page, rect) {
  await page.js(`window.__uxOut=null;window.__uxRead=${JSON.stringify(rect)};BoardViewer.redraw()`);
  await page.until('window.__uxOut', 'a frame to read', 10000);
  const o = await page.js('window.__uxOut');
  return { ...o, at(x, y) { const i = ((o.h - 1 - (y - o.y0)) * o.w + (x - o.x0)) * 4; return [o.px[i], o.px[i + 1], o.px[i + 2]]; } };   // (device pixels; GL rows go bottom up)
}
export const rgbDistance = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
// The camera of every frame drawn, logged in a BoardViewer.onFrame hook: an action 'keeps the camera' only when no frame drew another camera and no
// flight is still running (a 300 ms flight on a slow software renderer can be in progress with nothing drawn yet). Install it after each page load.
export async function cameraWatch(page) {
  await page.js(`(()=>{if(window.__uxCamHook)return;window.__uxCamHook=1;window.__uxCams=null;
    BoardViewer.onFrame(()=>{if(!window.__uxCams)return;const c=BoardViewer.cam;window.__uxCams.push([c.yaw,c.pitch,c.dist,...c.target]);});})()`);
  const now = () => page.js('(()=>{const c=BoardViewer.cam;return [c.yaw,c.pitch,c.dist,...c.target];})()');
  const same = (a, b) => { const s = Math.max(1, Math.abs(b[2])); return Math.abs(a[0] - b[0]) < 1e-4 && Math.abs(a[1] - b[1]) < 1e-4 && a.slice(2).every((v, i) => Math.abs(v - b[2 + i]) <= 1e-3 * s); };
  return {
    async start() { await page.js('window.__uxCams=[]'); return now(); },
    async stayed(before, what = 'the camera stays') {
      await page.until('!BoardViewer.flying()', what + ': no camera flight running', 10000);
      assert.equal(await page.js('BoardViewer.flying()'), false, what + ': no flight');
      const frames = await page.js('window.__uxCams || []'), after = await now(), moved = frames.filter(f => !same(f, before));
      assert.ok(!moved.length && same(after, before), what + ': ' + (moved.length ? moved.length + ' of ' + frames.length + ' frames drew another camera' : JSON.stringify({ before, after })));
      return frames.length;
    }
  };
}
export function sameCamera(a, b, tolerance = 0.001) {
  const scale = Math.max(1, a.dist);
  return Math.abs(a.dist - b.dist) <= tolerance * scale && a.target.every((v, i) => Math.abs(v - b.target[i]) <= tolerance * scale);
}
