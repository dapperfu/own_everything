// check_ux_new_project.mjs (13 Dec 2026) — three changes of 13 Dec on the Projects page, on a scratch dashboard (never :8765), real pointer:
//   1 New project feels like a native app, mainly on a phone: a page that asks for the camera at once; the shutter held records, a tap takes a
//     picture; then the preview with a small composer under it (attachments, a field, Send at the right); the gallery at the bottom left adds
//     pictures or files instead; the project's title and brief come from what is sent, and the owner can change them
//   2 projects can be deleted, not only archived or restored
//   3 Settings open from the projects page too (not only the light/dark switch at the top right), with the devices; no devices list on a phone
// Chrome's own test camera and microphone (ux_cdp launch {camera}); this Mac's page is a secure context (localhost), so the camera is live:
//   N1 New project opens the full-screen page with the camera request (one line, one button) and nothing else; Back closes it
//   N2 Allow camera: the live camera, the gallery at the bottom left, the shutter in the middle
//   N3 a tap on the shutter takes a photo: its preview with the composer under it (attachments, one field, Send at the right); Discard: the camera again
//   N4 a press of about 1.5 s records a video (its time shows while held); released: the video plays in the preview
//   N5 typed words and an attached file; Send: the project is made with a placeholder name, its brief holds the video, the file and the words, its
//      brief's preparation started; (13 Dec, later) it opens on its 3D view with its agent's first turn queued in the chat (no brief over it)
//   N6 the name the preparation writes replaces the placeholder at once on the open page; the owner renames it (a click on the title); a name the
//      preparation writes later never replaces the owner's
//   N7 a phone (390x844): the camera request, the live camera, the gallery path (a picture and a file) to the preview and Send
//   N8 a page over plain http (no live camera in the browser there): the shutter is the phone's own camera (a file input that captures)
//   N9 no camera, or not allowed: one line and the gallery
//   D1 an archived project has Delete beside Restore: it asks (Cancel focused, it cannot be undone); Cancel keeps it; Delete removes it from the list
//      and from the server, its folder and its uploads; the board has no Delete and the server refuses to delete it
//   S1 the gear beside the light/dark switch opens Settings with its Devices tab (1440 and 390); at 390 the page has no DEVICES block
// A scratch dashboard starts no agent (BOARD_GENERATOR_PYTHON=/usr/bin/false): the preparation is started (its brief says 'preparing'), and the name
// it would write is written here as it writes it (projects.retitle, on the scratch dashboard's own data). The projects this check makes are deleted at
// its end. Pictures (UI_SCREENSHOTS or NEW_PROJECT_SHOTS): the camera request, the live camera, the preview with the composer, desktop and phone.
//   node v10/study/check_ux_new_project.mjs <scratch-dashboard-url>
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { existsSync, mkdtempSync, realpathSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { args, launch, runTests, sleep } from './ux_cdp.mjs';

const { base } = args('check_ux_new_project.mjs');
const HERE = dirname(fileURLToPath(import.meta.url)), WORK = join(HERE, '..', 'work');
const page = await launch({ width: 1440, height: 900, camera: true, shots: process.env.NEW_PROJECT_SHOTS || process.env.UI_SCREENSHOTS });
const js = e => page.js(e), until = (e, what, ms = 30000) => page.until(e, what, ms);
const PY = existsSync('/usr/bin/python3') ? '/usr/bin/python3' : 'python3';
const LIB = `document.getElementById('library') && !document.getElementById('library').hidden && document.querySelector('#cards table')`;
const NP = `document.getElementById('new-project')`, STATE = `${NP}?.dataset.state`;
const made = [];
const shots = [];
async function shot(name) { const f = await page.shot(name); if (f) { shots.push(f); console.log('  picture: ' + f); } }
async function press(expr, what, opts) {                              // a real click at the centre of the element the expression finds
  // (13 Dec, the gate: a longer archived list put Delete below the window and the click missed) scrolled into view first, where it shows
  await js(`(()=>{const e=${expr};if(e)e.scrollIntoView({block:'center',inline:'nearest'});})()`); await sleep(150);
  const at = await js(`(()=>{const e=${expr};if(!e)return null;const r=e.getBoundingClientRect();return r.width?[r.x+r.width/2,r.y+r.height/2]:null;})()`);
  assert.ok(at, what + ': on screen'); await page.click(at[0], at[1], opts);
}
const size = (width, height, mobile = false) => page.send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: mobile ? 2 : 1, mobile });
const fetchJSON = p => js(`fetch(${JSON.stringify(p)},{cache:'no-store'}).then(r=>r.json())`);
const libToken = () => js(`fetch('/projects').then(r=>r.text()).then(t=>t.match(/name="project-token" content="([^"]+)"/)[1])`);
async function setFiles(selector, files) {
  const { result } = await page.send('Runtime.evaluate', { expression: `document.querySelector(${JSON.stringify(selector)})` });
  assert.ok(result.objectId, selector + ': there');
  await page.send('DOM.setFileInputFiles', { files, objectId: result.objectId });
}
// what the page shows: its state, the visible texts and controls
const seen = () => js(`(()=>{const r=${NP},v=e=>!!e&&e.getClientRects().length>0&&getComputedStyle(e).visibility!=='hidden';
  const texts=[...r.querySelectorAll('p,span,b,button,label,small')].filter(e=>v(e)&&e.children.length===0&&e.textContent.trim()).map(e=>e.textContent.trim());
  return {state:r.dataset.state,full:(b=>b.left===0&&b.top===0&&b.width===innerWidth&&Math.abs(b.height-innerHeight)<=1)(r.getBoundingClientRect()),texts,
    line:v(r.querySelector('.np-line'))?r.querySelector('.np-line').textContent:'',allow:v(r.querySelector('.np-allow')),pick:v(r.querySelector('.np-pick')),
    gallery:v(r.querySelector('.np-gallery')),shutter:v(r.querySelector('button.np-shutter')),native:v(r.querySelector('.np-native')),compose:v(r.querySelector('.np-compose')),
    sw:document.documentElement.scrollWidth<=innerWidth}})()`);
// the browser's camera and microphone permission for this page: 'prompt' (never asked) shows the camera request; 'granted' is the owner's yes to it
const permit = setting => Promise.all(['camera', 'microphone'].map(name => page.send('Browser.setPermission', { permission: { name }, setting, origin: base })));
async function liveCamera() {                                         // the camera request, or straight to the camera once it was allowed
  await until(`['ask','live'].includes(${STATE})`, 'the camera request or the camera', 15000);
  if (await js(`${STATE}==='ask'`)) { await permit('granted'); await press(`${NP}.querySelector('.np-allow')`, 'Allow camera'); }
  await until(`${STATE}==='live' && (v=>v.readyState>=2&&v.videoWidth>0)(${NP}.querySelector('.np-live'))`, 'the live camera', 20000);
}
async function openNew() {
  await press(`document.getElementById('new')`, 'New project');
  await until(`${NP} && !${NP}.hidden`, 'the New project page', 8000);
}
// the scratch dashboard's own data folder: the one whose projects hold the project this check just made (never the live data)
const MAIN_DATA = (() => { try { return realpathSync(join(execFileSync('git', ['-C', HERE, 'worktree', 'list', '--porcelain'], { encoding: 'utf8' }).split('\n')[0].slice(9), 'v10', 'work', 'data')); } catch { return ''; } })();
let DATA = '';
function py(code, ...rest) {
  return execFileSync(PY, ['-c', 'import sys,json; sys.path.insert(0, sys.argv[1]); import projects as P\n' + code, WORK, ...rest],
    { env: { ...process.env, BOARD_WORK_DATA: DATA, BOARD_WORK_EVENTS: join(DATA, '..', 'events.jsonl') }, encoding: 'utf8' }).trim().split('\n').pop();
}
function scratchData(pid) {
  if (DATA) return DATA;
  const port = new URL(base).port, tmp = process.env.TMPDIR || '/tmp';
  const places = [process.env.BOARD_WORK_DATA, process.env.BOARD_UI_SCRATCH && join(process.env.BOARD_UI_SCRATCH, 'serve_' + port, 'data'), join(tmp, 'board-ui', 'serve_' + port, 'data')].filter(Boolean);
  for (const d of places) {
    try {
      if (!existsSync(join(d, 'projects', 'index.sqlite')) || (MAIN_DATA && realpathSync(d) === MAIN_DATA)) continue;
      DATA = d;
      if (py('import sqlite3; print(bool(sqlite3.connect(str(P.ROOT/"index.sqlite")).execute("SELECT 1 FROM project WHERE id=?",(sys.argv[2],)).fetchone()))', pid) === 'True') return d;
    } catch { /* not this one */ }
    DATA = '';
  }
  throw Error('the scratch dashboard\'s data folder was not found (start it with ui_serve.sh; looked in ' + places.join(', ') + ')');
}
const retitle = (pid, title) => py('with P.database() as db: print(P.retitle(db, sys.argv[2], sys.argv[3]))', pid, title);

// files the owner picks: a picture, a PDF, a text file
const dir = mkdtempSync(join(tmpdir(), 'ux-new-project-'));
const PNG = join(dir, 'shelf-sketch.png'), PDF = join(dir, 'bracket-datasheet.pdf'), TXT = join(dir, 'wall-notes.txt');
const MP4 = join(dirname(fileURLToPath(import.meta.url)), 'generator_trials', 'spoken-template.mp4');          // (a phone camera's video: a small real MP4 in the repo)
writeFileSync(PNG, Buffer.from('89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d4944415478da63f8cfc0f01f0005000201a0e6e4a20000000049454e44ae426082', 'hex'));
writeFileSync(PDF, '%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n');
writeFileSync(TXT, 'The wall is plaster over brick, 60 cm between studs.\n');
let pid = '', video = null;

const failed = await runTests(page, [
  ['N1 New project opens the full-screen page with the camera request: one line, one button, nothing else; Back closes it', async () => {
    await page.goto(base + '/projects', LIB);
    await js(`localStorage.setItem('folding-board-theme','light')`); await page.reload(LIB);
    await permit('prompt');
    await openNew();
    await until(`${STATE}==='ask'`, 'the camera request', 8000);
    const s = await seen();
    assert.ok(s.full && s.sw, 'the whole window: ' + JSON.stringify(s));
    assert.equal(s.line, 'Show what you need'); assert.ok(s.allow, 'Allow camera');
    assert.deepEqual(s.texts, ['Show what you need', 'Allow camera'], 'one line and one button, no other words');
    assert.ok(!s.gallery && !s.shutter && !s.compose, 'nothing else yet');
    assert.equal(await js(`document.querySelector('main').inert && document.querySelector('header.bar').inert`), true, 'the page under it is out of reach');
    await shot('new-project-1-camera-request-1440');
    await press(`${NP}.querySelector('.np-back')`, 'Back');
    await until(`${NP}.hidden && document.activeElement?.id==='new'`, 'closed, the focus back on New project', 8000);
    assert.equal(await js(`document.querySelector('main').inert`), false, 'the page in reach again');
    await press(`document.getElementById('theme')`, 'the dark switch'); await until(`document.documentElement.dataset.theme==='dark'`, 'dark');
    await openNew(); await until(`${STATE}==='ask'`, 'the camera request, dark', 8000);
    const ink = await js(`(s=>({bg:s.backgroundColor,fg:s.color}))(getComputedStyle(${NP}))`);
    assert.deepEqual(ink, { bg: 'rgb(15, 16, 18)', fg: 'rgb(233, 234, 235)' }, 'the page\'s own dark');
    await shot('new-project-1-camera-request-dark-1440');
    await page.key('Escape'); await until(`${NP}.hidden`, 'Esc closes it', 5000);
    await press(`document.getElementById('theme')`, 'the light switch'); await until(`document.documentElement.dataset.theme==='light'`, 'light again');
  }],
  ['N2 Allow camera: the live camera, the gallery at the bottom left, the shutter in the middle', async () => {
    await openNew();
    await liveCamera();
    const g = await js(`(()=>{const r=${NP},b=e=>e.getBoundingClientRect(),gal=b(r.querySelector('.np-gallery')),sh=b(r.querySelector('button.np-shutter'));
      return {gal:[gal.left,gal.bottom],sh:[sh.left+sh.width/2,sh.bottom,sh.width],w:innerWidth,h:innerHeight}})()`);
    assert.ok(g.gal[0] < g.w * 0.2 && g.gal[1] > g.h * 0.8, 'the gallery at the bottom left: ' + JSON.stringify(g));
    assert.ok(Math.abs(g.sh[0] - g.w / 2) <= 2 && g.sh[1] > g.h * 0.8 && g.sh[2] >= 60, 'the shutter in the middle at the bottom: ' + JSON.stringify(g));
    const s = await seen(); assert.deepEqual(s.texts, [], 'no words on the camera');
    await shot('new-project-2-live-1440');
  }],
  ['N3 a tap on the shutter takes a photo: its preview, the composer under it (attachments, one field, Send at the right); Discard: the camera again', async () => {
    await press(`${NP}.querySelector('button.np-shutter')`, 'the shutter (a tap)');
    await until(`${STATE}==='review' && (i=>i&&i.complete&&i.naturalWidth>0)(${NP}.querySelector('.np-shot img'))`, 'the photo in the preview', 10000);
    const c = await js(`(()=>{const r=${NP},b=e=>e.getBoundingClientRect(),f=b(r.querySelector('.np-compose')),row=b(r.querySelector('.np-row')),t=r.querySelector('.np-text'),a=b(r.querySelector('.np-attach')),s=b(r.querySelector('.np-send')),x=b(t),img=b(r.querySelector('.np-shot img'));
      return {bottom:f.bottom,h:innerHeight,order:a.left<x.left&&x.right<=s.left,sendRight:Math.abs(s.right-row.right)<=1&&s.left>innerWidth/2,placeholder:t.placeholder,imgAbove:img.bottom<=f.top+1,send:r.querySelector('.np-send').getAttribute('aria-label')}})()`);
    assert.ok(Math.abs(c.bottom - c.h) <= 1 && c.imgAbove, 'the composer at the bottom, under the photo: ' + JSON.stringify(c));
    assert.ok(c.order && c.sendRight, 'attachments, the field, Send at the right: ' + JSON.stringify(c));
    assert.equal(c.placeholder, 'Say what you need'); assert.equal(c.send, 'Send');
    await shot('new-project-3-preview-photo-1440');
    await press(`${NP}.querySelector('.np-back')`, 'Discard');
    await until(`${STATE}==='live' && !${NP}.querySelector('.np-shot img')`, 'the camera again', 8000);
  }],
  ['N4 a press of about 1.5 s records a video (its time shows while held); released, the video plays in the preview', async () => {
    const at = await js(`(e=>{const r=e.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})(${NP}.querySelector('button.np-shutter'))`);
    await page.mouse('mouseMoved', at[0], at[1]);
    await page.mouse('mousePressed', at[0], at[1], { button: 'left', buttons: 1, clickCount: 1 });
    await until(`${STATE}==='recording' && getComputedStyle(${NP}.querySelector('.np-rec')).display!=='none'`, 'recording while held', 3000);
    await sleep(1200);
    assert.match(await js(`${NP}.querySelector('.np-rec b').textContent`), /^0:0[01]$/, 'its time');
    await page.mouse('mouseReleased', at[0], at[1], { button: 'left', buttons: 0, clickCount: 1 });
    await until(`${STATE}==='review' && (v=>v&&v.readyState>=2&&v.videoWidth>0)(${NP}.querySelector('.np-shot video'))`, 'the recorded video in the preview, its frames decoded', 15000);
    await until(`(v=>!v.paused && v.currentTime>0)(${NP}.querySelector('.np-shot video'))`, 'the video plays', 8000);
    video = await js(`(v=>({src:v.src.slice(0,5),w:v.videoWidth,controls:v.controls}))(${NP}.querySelector('.np-shot video'))`);
    assert.ok(video.src === 'blob:' && video.w > 0 && video.controls, 'the video just recorded, with its controls: ' + JSON.stringify(video));
  }],
  ['N5 words and an attached file; Send: the project with a placeholder name, its brief holds the video, the file and the words, its preparation started; it opens on its 3D view with its agent\'s first turn queued in the chat; its header says the brief is being prepared', async () => {
    await press(`${NP}.querySelector('.np-text')`, 'the field');
    const words = 'A wall shelf bracket for 20 kg of books, check ' + Date.now().toString(36);
    await page.type(words);
    await setFiles('#new-project .np-attach input', [PDF]);
    await until(`[...${NP}.querySelectorAll('.np-files li span')].map(s=>s.textContent).join()==='bracket-datasheet.pdf'`, 'the file as an attachment', 5000);
    await shot('new-project-4-preview-video-composer-1440');
    const before = new Set((await fetchJSON('/projects/list')).map(p => p.id));
    await press(`${NP}.querySelector('.np-send')`, 'Send');
    await until(`/^\\/p\\/[0-9a-f]{20}\\/$/.test(location.pathname) && document.readyState==='complete'`, 'the new project opened', 60000);
    pid = await js(`location.pathname.split('/')[2]`); made.push(pid);
    assert.ok(!before.has(pid), 'a new project');
    assert.ok(await js(`location.search===''&&location.hash==='#ws=design'`), 'opened on its 3D view (not its brief): ' + await js('location.href'));
    const d = await fetchJSON('/p/' + pid + '/detail');
    assert.equal(d.name, 'New project', 'the placeholder name'); assert.equal(d.untitled, 1, 'waiting for the agent\'s name');
    const kinds = d.entries.map(e => [e.kind, e.kind === 'note' ? e.content : e.mime]).sort(), clip = d.entries.find(e => e.kind === 'media');
    assert.deepEqual(kinds, [['file', 'application/pdf'], ['media', clip?.mime], ['note', words]].sort(), 'the brief\'s inputs: the video, the file, the words: ' + JSON.stringify(kinds));
    assert.ok(/^video\/(mp4|webm)$/.test(clip.mime) && clip.size > 1000 && /^video-\d{4}-\d\d-\d\d-\d{6}\.(mp4|webm)$/.test(clip.content), 'the recorded video, under a plain name: ' + JSON.stringify(clip));
    const r = await fetchJSON('/p/' + pid + '/brief/record');
    assert.deepEqual(r.sources.map(s => s.kind).sort(), ['file', 'media', 'note'], 'the brief\'s sources');
    assert.equal(r.state, 'preparing', 'its preparation started (a scratch dashboard runs no agent)');
    // (13 Dec: the work starts at Send; the agent asks its questions in the chat) its agent's first turn queued with Send (it reads the brief, then
    // designs), in the chat beside the 3D view
    const chat = await fetchJSON('/p/' + pid + '/chat');
    assert.ok(chat.messages.length === 1 && /^Start my project from what I just sent\. First tell me by when you expect the first 3D model/.test(chat.messages[0].text),
      'its first message to its agent: ' + JSON.stringify(chat.messages.map(m => [m.state, m.text.slice(0, 60)])));
    await until(`[...document.querySelectorAll('#chl .cm2.me')].some(m=>m.textContent.includes('Start my project')) && document.getElementById('chl').checkVisibility()`, 'the message in the chat beside the 3D view', 30000);
    assert.ok(!(await js(`!!document.getElementById('project-brief-drawer')?.open`)), 'the brief is not opened over it');
    const file = await js(`(async()=>{const r=await fetch('/p/${pid}/media/'+${JSON.stringify(d.entries.find(e => e.kind === 'file').id)});return {ok:r.ok,disp:r.headers.get('content-disposition')}})()`);
    assert.ok(file.ok && /^attachment; filename\*=UTF-8''bracket-datasheet\.pdf$/.test(file.disp), 'the file is kept under its own name: ' + JSON.stringify(file));
    await page.key('Escape');
    // (20 Dec: the header says Brief and its icon, nothing more) being prepared: its icon pulses
    await until(`!document.getElementById('project-brief-drawer')?.open && document.getElementById('brief-open').classList.contains('preparing') && document.getElementById('brief-line').textContent==='Brief'`, 'the page\'s header says it too', 15000);
  }],
  ['N6 the name the preparation writes shows at once; the owner renames it with a click on the title; a later name from the preparation never replaces the owner\'s', async () => {
    scratchData(pid);
    assert.equal(retitle(pid, 'Wall shelf bracket'), 'True', 'the preparation\'s name replaces the placeholder');
    await until(`document.querySelector('header h1').textContent==='Wall shelf bracket' && document.title==='Wall shelf bracket'`, 'the new name on the open page', 20000);
    await press(`document.querySelector('header h1 .ptitle-name')`, 'the title');
    await until(`document.activeElement?.classList.contains('ptitle-edit')`, 'the name field', 5000);
    await js(`(f=>{f.select();})(document.activeElement)`);
    await page.type('My bookshelf bracket'); await page.key('Enter');
    await until(`document.querySelector('header h1').textContent==='My bookshelf bracket' && !document.querySelector('header h1 input')`, 'renamed', 10000);
    let d = await fetchJSON('/p/' + pid + '/detail');
    assert.equal(d.name, 'My bookshelf bracket'); assert.equal(d.untitled, null, 'the owner\'s own name');
    assert.equal(retitle(pid, 'Another agent title'), 'False', 'a later name from the preparation is refused');
    d = await fetchJSON('/p/' + pid + '/detail'); assert.equal(d.name, 'My bookshelf bracket', 'the owner\'s name stays');
  }],
  ['N7 a phone (390x844): the camera request, the live camera, the gallery path (a picture and a file) to the preview and Send', async () => {
    await size(390, 844, true);
    await page.goto(base + '/projects', LIB);
    await permit('prompt');
    await openNew();
    await until(`['ask','live'].includes(${STATE})`, 'the camera request', 8000);
    if (await js(`${STATE}==='ask'`)) {
      const s = await seen(); assert.ok(s.full && s.sw, 'the whole phone screen, no sideways scroll: ' + JSON.stringify(s));
      await shot('new-project-5-camera-request-phone');
    }
    await liveCamera();
    const g = await js(`(()=>{const b=e=>e.getBoundingClientRect(),gal=b(${NP}.querySelector('.np-gallery')),sh=b(${NP}.querySelector('button.np-shutter'));return {gal:[gal.left,gal.width,gal.height],sh:[sh.left+sh.width/2,sh.width]}})()`);
    assert.ok(g.gal[0] < 60 && g.gal[1] >= 44 && g.gal[2] >= 44 && Math.abs(g.sh[0] - 195) <= 2 && g.sh[1] >= 70, 'the gallery at the left and the shutter in the middle, finger-sized: ' + JSON.stringify(g));
    await shot('new-project-6-live-phone');
    await setFiles('#new-project .np-gallery input', [PNG, TXT]);
    await until(`${STATE}==='review' && (i=>i&&i.complete&&i.naturalWidth>0)(${NP}.querySelector('.np-shot img')) && ${NP}.querySelectorAll('.np-files li').length===1`, 'the picture large, the file as an attachment', 8000);
    await press(`${NP}.querySelector('.np-text')`, 'the field'); await page.type('The same bracket, from my phone');
    const c = await js(`(()=>{const s=${NP}.querySelector('.np-send').getBoundingClientRect(),t=${NP}.querySelector('.np-text').getBoundingClientRect();return {send:[s.right,s.width,s.height],sw:document.documentElement.scrollWidth,t:[t.left,t.right]}})()`);
    assert.ok(c.send[0] <= 390 && c.send[1] >= 44 && c.send[2] >= 44 && c.sw <= 390, 'Send on screen at the right, finger-sized: ' + JSON.stringify(c));
    await shot('new-project-7-preview-composer-phone');
    await press(`${NP}.querySelector('.np-send')`, 'Send');
    await until(`/^\\/p\\/[0-9a-f]{20}\\/$/.test(location.pathname) && document.readyState==='complete'`, 'the new project opened', 60000);
    const id = await js(`location.pathname.split('/')[2]`); made.push(id);
    const d = await fetchJSON('/p/' + id + '/detail');
    assert.deepEqual(d.entries.map(e => [e.kind, e.kind === 'note' ? e.content : e.content]).sort(), [['file', 'wall-notes.txt'], ['media', 'shelf-sketch.png'], ['note', 'The same bracket, from my phone']].sort(), 'the picture, the file, the words');
    assert.equal((await fetchJSON('/p/' + id + '/brief/record')).state, 'preparing', 'its preparation started');
    // (13 Dec: after Send, the 3D view and what the agent is doing) the phone opens on the 3D screen; over its tab bar the agent's line (its first
    // message queued here: a scratch dashboard runs no agent); a tap on it opens the chat, where the line steps aside and the message shows
    await until(`document.body.dataset.pm==='3d' && !document.getElementById('pagent').hidden && document.getElementById('pagent').getClientRects().length>0`, 'the 3D screen, the agent\'s line over the tab bar', 30000);
    const line = await js(`(()=>{const b=document.getElementById('pagent').getBoundingClientRect(),t=document.getElementById('ptabs').getBoundingClientRect();return {text:document.querySelector('#pagent span').textContent,
      above:Math.abs(b.bottom-t.top)<=1,w:b.width,h:b.height};})()`);
    assert.ok(/^Queued$|reading what you sent|·/.test(line.text) && line.above && line.w >= 380 && line.h >= 40, 'the agent\'s line, finger-sized, right over the tab bar: ' + JSON.stringify(line));
    await shot('new-project-8-landed-3d-agent-line-phone');
    await press(`document.getElementById('pagent')`, 'the agent\'s line');
    await until(`document.body.dataset.pm==='chat' && !document.getElementById('pagent').getClientRects().length && [...document.querySelectorAll('#chl .cm2.me')].some(m=>m.textContent.includes('Start my project'))`, 'the chat, with the first message', 15000);
  }],
  ['N8 a page over plain http (no live camera in the browser): the shutter is the phone\'s own camera, then the same preview and composer', async () => {
    const { identifier } = await page.send('Page.addScriptToEvaluateOnNewDocument', { source: `Object.defineProperty(Navigator.prototype,'mediaDevices',{get(){return undefined;},configurable:true});` });
    try {
      await page.goto(base + '/projects', LIB);
      await openNew();
      await until(`${STATE}==='fallback'`, 'the phone\'s own camera page', 8000);
      const f = await js(`(()=>{const pick=s=>{const i=${NP}.querySelector(s),r=i.getBoundingClientRect();return {accept:i.accept,capture:i.getAttribute('capture'),type:i.type,w:r.width,h:r.height}};
        return {photo:pick('.np-native input'),video:pick('.np-video input'),gallery:!!${NP}.querySelector('.np-gallery').getClientRects().length}})()`);
      // (15 Dec: on Android one input for both opened the camera for photos only, so no video could be recorded) two: the shutter a photo, the record
      // button at the right a video, each the phone's own camera
      assert.deepEqual([f.photo.type, f.photo.accept, f.photo.capture], ['file', 'image/*', 'environment'], 'the shutter takes a photo with the phone\'s camera');
      assert.deepEqual([f.video.type, f.video.accept, f.video.capture], ['file', 'video/*', 'environment'], 'the record button records a video with the phone\'s camera');
      assert.ok(f.photo.w >= 70 && f.photo.h >= 70 && f.video.w >= 44 && f.video.h >= 44 && f.gallery, 'both covered by their inputs (a thumb\'s target), and the gallery: ' + JSON.stringify(f));
      const s = await seen(); assert.ok(s.native && !s.shutter, 'not the live shutter');
      await shot('new-project-8-phone-camera-over-http');
      await setFiles('#new-project .np-native input', [PNG]);
      await until(`${STATE}==='review' && (i=>i&&i.complete&&i.naturalWidth>0)(${NP}.querySelector('.np-shot img')) && getComputedStyle(${NP}.querySelector('.np-compose')).display!=='none'`, 'the preview and the composer', 8000);
      await press(`${NP}.querySelector('.np-back')`, 'Discard'); await until(`${STATE}==='fallback'`, 'back to the camera page', 5000);
      // the video the phone's camera recorded: it plays in the same preview, with the composer
      await setFiles('#new-project .np-video input', [MP4]);
      await until(`${STATE}==='review' && (v=>v&&v.readyState>=1&&v.videoWidth>0)(${NP}.querySelector('.np-shot video')) && getComputedStyle(${NP}.querySelector('.np-compose')).display!=='none'`, 'the recorded video in the preview, and the composer', 15000);
      await press(`${NP}.querySelector('.np-back')`, 'Discard'); await until(`${STATE}==='fallback'`, 'back to the camera page', 5000);
      await press(`${NP}.querySelector('.np-back')`, 'Back'); await until(`${NP}.hidden`, 'closed', 5000);
    } finally { await page.send('Page.removeScriptToEvaluateOnNewDocument', { identifier }); }
  }],
  ['N9 no camera, or not allowed: one line and the gallery', async () => {
    const { identifier } = await page.send('Page.addScriptToEvaluateOnNewDocument', { source: `navigator.mediaDevices.getUserMedia=()=>Promise.reject(new DOMException('denied','NotAllowedError'));` });
    try {
      await page.goto(base + '/projects', LIB);
      await permit('prompt');
      await openNew();
      await until(`['ask','nocam'].includes(${STATE})`, 'the camera request', 8000);
      if (await js(`${STATE}==='ask'`)) await press(`${NP}.querySelector('.np-allow')`, 'Allow camera');
      await until(`${STATE}==='nocam'`, 'no camera', 8000);
      const s = await seen();
      assert.equal(s.line, 'No camera access'); assert.ok(s.pick && !s.allow && !s.shutter, 'the gallery, no camera controls: ' + JSON.stringify(s));
      assert.deepEqual(s.texts, ['No camera access', 'Choose files'], 'one line, one button');
      await press(`${NP}.querySelector('.np-back')`, 'Back'); await until(`${NP}.hidden`, 'closed', 5000);
    } finally { await page.send('Page.removeScriptToEvaluateOnNewDocument', { identifier }); }
  }],
  ['D1 an archived project has Delete beside Restore: it asks; Cancel keeps it; Delete removes it, its folder and its uploads; never the board', async () => {
    await size(1440, 900); await page.goto(base + '/projects', LIB);
    const token = await libToken(), id = made.at(-1);
    const d = await fetchJSON('/p/' + id + '/detail'), upload = d.entries.find(e => e.kind === 'media').id;
    scratchData(id);
    const folder = join(DATA, 'projects', 'workspaces', id), media = join(DATA, 'projects', 'media', upload);
    assert.ok(existsSync(folder) && existsSync(media), 'its folder and its upload are there: ' + folder);
    await js(`fetch('/projects/archive',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':${JSON.stringify(token)}},body:JSON.stringify({id:${JSON.stringify(id)},archived:true})})`);
    const row = `document.querySelector('#archived tr[data-project="${id}"]')`;
    await until(row, 'archived', 10000);
    assert.deepEqual(await js(`[...${row}.querySelectorAll('button')].map(b=>b.textContent)`), ['Restore', 'Delete'], 'Delete beside Restore');
    const dialog = `document.querySelector('dialog.bd-confirm[open]')`;
    await press(`${row}.querySelector('.lib-delete')`, 'Delete');
    await until(dialog, 'the question', 5000);
    const q = await js(`({title:${dialog}.querySelector('.bd-title').textContent,detail:${dialog}.querySelector('.bd-detail').textContent,ok:${dialog}.querySelector('[data-bd-ok]').textContent,modal:${dialog}.matches(':modal'),focus:document.activeElement.hasAttribute('data-bd-no')})`);
    assert.equal(q.title, 'Delete ' + d.name + '?'); assert.match(q.detail, /cannot be undone/); assert.deepEqual([q.ok, q.modal, q.focus], ['Delete', true, true], 'modal, Cancel focused');
    await shot('new-project-9-delete-question-1440');
    await press(`${dialog}.querySelector('[data-bd-no]')`, 'Cancel');
    await until(`!${dialog}`, 'closed', 5000);
    assert.ok((await fetchJSON('/projects/list')).some(p => p.id === id) && existsSync(folder), 'Cancel keeps it');
    await press(`${row}.querySelector('.lib-delete')`, 'Delete'); await until(dialog, 'the question again', 5000);
    await press(`${dialog}.querySelector('[data-bd-ok]')`, 'Delete in the question');
    await until(`!${row} && !${dialog}`, 'gone from the list', 10000);
    made.splice(made.indexOf(id), 1);
    assert.ok(!(await fetchJSON('/projects/list')).some(p => p.id === id), 'gone from the server');
    assert.equal((await js(`fetch('/p/${id}/detail').then(r=>r.status)`)), 404, 'its page is gone');
    assert.ok(!existsSync(folder) && !existsSync(media), 'its folder and its upload are gone');
    const board = await js(`fetch('/projects/delete',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':${JSON.stringify(token)}},body:JSON.stringify({id:'folding-board'})}).then(async r=>({status:r.status,error:(await r.json()).error}))`);
    assert.deepEqual(board, { status: 400, error: 'The board cannot be deleted.' }, 'the server refuses the board');
    const boardRow = await js(`(r=>r?[...r.querySelectorAll('button')].map(b=>b.textContent):null)(document.querySelector('tr[data-project="folding-board"]'))`);
    assert.ok(!boardRow || !boardRow.includes('Delete'), 'the board has no Delete: ' + JSON.stringify(boardRow));
  }],
  ['S1 the gear beside the light/dark switch opens Settings with its Devices tab (1440 and 390); at 390 the page has no DEVICES block', async () => {
    for (const [w, h, mobile] of [[1440, 900, false], [390, 844, true]]) {
      await size(w, h, mobile); await page.goto(base + '/projects', LIB);
      const g = await js(`(()=>{const t=document.getElementById('theme').getBoundingClientRect(),s=document.getElementById('psetb').getBoundingClientRect();return {t:[t.right,t.top],s:[s.left,s.right,s.top,s.width,s.height],w:innerWidth,label:document.getElementById('psetb').getAttribute('aria-label')}})()`);
      assert.ok(g.s[0] >= g.t[0] && g.s[1] <= g.w && Math.abs(g.s[2] - g.t[1]) <= 6 && g.s[1] > g.w - 70, 'the gear at the top right, beside the switch: ' + JSON.stringify(g));
      assert.equal(g.label, 'Settings');
      if (mobile) {
        assert.ok(g.s[4] >= 40, 'a finger\'s size on the phone: ' + JSON.stringify(g));
        assert.equal(await js(`document.getElementById('devices').getClientRects().length`), 0, 'no DEVICES block on the phone\'s Projects page');
      } else assert.ok(await js(`document.getElementById('devices').getBoundingClientRect().width>200`), 'the desktop keeps its DEVICES column');
      await press(`document.getElementById('psetb')`, 'the gear');
      const SET = `document.querySelector('dialog.setp[open]')`;
      await until(SET, 'Settings', 8000);
      await press(`${SET}.querySelector('.set-tabs [data-tab="devices"]')`, 'its Devices tab');
      await until(`${SET}.querySelector('#set-panel-devices:not([hidden]) #device-list li')`, 'the devices in Settings', 10000);
      assert.ok(await js(`${SET}.matches(':modal') && !!${SET}.querySelector('.set-head [data-th]')`), 'the builder\'s Settings: modal, the light/dark switch in its title row');
      await shot('new-project-10-settings-devices-' + (mobile ? 'phone' : '1440'));
      await page.key('Escape');
      await until(`!${SET} && document.activeElement?.id==='psetb'`, 'closed, the focus back on the gear', 8000);
      assert.ok(await js(`!!document.querySelector('#devices #device-list')`), 'the devices back in their place');
    }
    await size(1440, 900);
  }],
]);
// the projects this check made: archived, then deleted (a second run starts as the first did)
try {
  const token = await libToken();
  for (const id of made) {
    await js(`fetch('/projects/archive',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':${JSON.stringify(token)}},body:JSON.stringify({id:${JSON.stringify(id)},archived:true})})`);
    await js(`fetch('/projects/delete',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':${JSON.stringify(token)}},body:JSON.stringify({id:${JSON.stringify(id)}})})`);
  }
} catch (e) { console.log('  (cleanup: ' + e.message + ')'); }
if (shots.length) console.log('pictures:\n  ' + shots.join('\n  '));
await page.close();
process.exit(failed ? 1 : 0);
