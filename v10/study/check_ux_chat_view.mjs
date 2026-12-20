// check_ux_chat_view.mjs — parts put on a project's chat carry the view they were seen in, beside the message's words, and nothing on the screen changes.
// On a scratch dashboard (never :8765) with a throwaway project this check makes (one block part saved through the dashboard's own route; a scratch
// dashboard starts no agent, so the message only waits), real pointer clicks and keys:
//   V1 the right-click menu's chat icon on the part in the tree puts it on the message being written as one chip, named as before (its id in its tip)
//   V2 Send posts the words with the chip's line exactly as before and, beside them, the view: the camera the 3D view had (viewpoint()), the revision
//      shown, the part, the canvas's size; the server takes it (202); the message shows in the chat with its chip and none of the view's data
// The project goes at the end (archived, then deleted). Picture (UI_SCREENSHOTS): the chip on the message.
//   node v10/study/check_ux_chat_view.mjs <scratch-dashboard-url>
import assert from 'node:assert/strict';
import { args, launch, runTests, sleep } from './ux_cdp.mjs';

const { base } = args('check_ux_chat_view.mjs');
const page = await launch({ width: 1440, height: 900 });
const js = e => page.js(e), until = (e, what, ms = 30000) => page.until(e, what, ms);
const LIB = `document.getElementById('library') && !document.getElementById('library').hidden && document.querySelector('#cards table')`;
const READY = `window.BoardViewer && BoardViewer.ready && BoardViewer.canvas.clientWidth > 0`;
const BTN = `document.querySelector('#chf button[type=submit]')`;
const NAME = 'Test block';
const shots = [];
async function shot(name) { const f = await page.shot(name); if (f) { shots.push(f); console.log('  picture: ' + f); } }
async function press(expr, what) {                                    // a real click at the centre of the element the expression finds
  await js(`(()=>{const e=${expr};if(e)e.scrollIntoView({block:'nearest',inline:'nearest'});})()`); await sleep(150);
  const at = await js(`(()=>{const e=${expr};if(!e)return null;const r=e.getBoundingClientRect();return r.width?[r.x+r.width/2,r.y+r.height/2]:null;})()`);
  assert.ok(at, what + ': on screen'); await page.click(at[0], at[1]);
}
const libToken = () => js(`fetch('/projects').then(r=>r.text()).then(t=>t.match(/name="project-token" content="([^"]+)"/)[1])`);

let pid = '', revision = 0;
await page.goto(base + '/projects', LIB);
{
  const token = await libToken();
  pid = await js(`fetch('/projects',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':${JSON.stringify(token)}},body:JSON.stringify({name:'View check '+Date.now().toString(36),provider:'claude'})}).then(r=>r.json()).then(j=>j.id)`);
  const own = await js(`fetch('/p/${pid}/chat').then(r=>r.json()).then(j=>j.token)`);
  const part = { base: 0, component: 'block', message: 'Test block', definition: { name: NAME, tip: 1, features: [{ id: 'blank', type: 'block', args: { width: 40, depth: 30, height: 20 } }] } };
  revision = await js(`fetch('/p/${pid}/history/change',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':${JSON.stringify(own)}},body:${JSON.stringify(JSON.stringify(part))}}).then(r=>r.json()).then(j=>j.revision)`);
  assert.ok(Number.isInteger(revision) && revision >= 1, 'the throwaway project has its part: ' + revision);
  console.log('  project ' + pid + ' · revision ' + revision);
}
let words = '', chip = null;
const failed = await runTests(page, [
  ['V1 the right-click chat icon puts the part on the message as one chip, named as before', async () => {
    await page.goto(base + '/p/' + pid + '/#ws=design', READY);
    await until(`!BoardViewer.flying()`, 'the view settled', 10000);
    await js(`BoardViewer.setTree(true)`); await sleep(400);
    // what the page posts to its chat, kept as it goes (the request still reaches the server)
    await js(`(()=>{window.__chat=[];const f=window.fetch;window.fetch=function(u,o){const p=f.apply(this,arguments);
      if(/\\/chat$/.test(String(u))&&o&&o.method==='POST'){const e={body:String(o.body)};window.__chat.push(e);p.then(r=>{e.status=r.status;},()=>{e.status=-1;});}return p;};})()`);
    const row = await js(`(()=>{const r=[...document.querySelectorAll('#tl .tr')].find(r=>r.getClientRects().length && !r.querySelector('.count') && r.textContent.includes(${JSON.stringify(NAME)}));
      if(!r)return null;r.scrollIntoView({block:'nearest'});const b=r.getBoundingClientRect();return {x:b.x+40,y:b.y+b.height/2}})()`);
    assert.ok(row, 'the part\'s row in the tree');
    // the view as the person sees it now (the chat opening after the click may resize the 3D view; the view sent is the one the part was attached from)
    await js(`window.__before={view:BoardViewer.viewpoint(),canvas:[Math.round(BoardViewer.canvas.clientWidth),Math.round(BoardViewer.canvas.clientHeight)],revision:BOARD.project.revision}`);
    await js(`(()=>{const el=document.elementFromPoint(${row.x},${row.y}).closest('.tr');el.dispatchEvent(new MouseEvent('contextmenu',{bubbles:true,cancelable:true,clientX:${row.x},clientY:${row.y},button:2}))})()`);
    await sleep(500);
    await press(`document.querySelector('.menu-chat')`, 'the menu\'s chat icon');
    await until(`document.querySelectorAll('#chsn .tchip').length===1`, 'one chip on the message', 8000);
    chip = await js(`(()=>{const c=document.querySelector('#chsn .tchip');return {text:c.textContent.replace('×','').trim(),tip:c.getAttribute('title')||''}})()`);
    assert.equal(chip.text, NAME, 'the chip names the part, as before');
    assert.ok(chip.tip.startsWith(NAME + ' · id block'), 'its tip carries the exact id, as before: ' + chip.tip);
    await shot('chat-view-1-chip-1440');
  }],
  ['V2 Send posts the words and the chip\'s line as before, and beside them the view, the revision and the canvas', async () => {
    words = 'View check ' + Date.now().toString(36) + ': is this face flat?';
    await press(`document.getElementById('cht')`, 'the message box'); await page.type(words);
    await until(`${BTN}.dataset.mode==='send' && !${BTN}.disabled`, 'SEND', 5000);
    const seen = await js(`window.__before`);
    assert.equal(seen.revision, revision, 'the page shows the saved revision');
    await press(BTN, 'SEND');
    await until(`window.__chat.length===1 && window.__chat[0].status`, 'the message posted', 15000);
    const sent = await js(`window.__chat[0]`);
    assert.equal(sent.status, 202, 'the server takes it');
    const body = JSON.parse(sent.body);
    const line = (body.text.match(/\n\n(\[Component attached: "Test block" · parts block(?: · group [^\]\n]*)?\])$/) || [])[1];
    assert.ok(line && body.text === words + '\n\n' + line, 'the words, then the chip\'s line as before, nothing else: ' + JSON.stringify(body.text));
    assert.ok(Array.isArray(body.views) && body.views.length === 1, 'one view beside the words: ' + JSON.stringify(body.views));
    const v = body.views[0];
    assert.deepEqual([v.parts, v.count, v.title, v.revision], [['block'], 1, NAME, revision], 'the part and the revision shown: ' + JSON.stringify([v.parts, v.count, v.title, v.revision]));
    assert.deepEqual(v.canvas, seen.canvas, 'the 3D view\'s size');
    assert.deepEqual(v.view.camera, seen.view.camera, 'the camera the 3D view had');
    assert.deepEqual(v.view.app, seen.view.app, 'and its orbit, exactly');
    assert.ok(['camera_view_point', 'camera_direction', 'camera_up_vector'].every(k => Array.isArray(v.view.camera[k]) && v.view.camera[k].length === 3)
      && (v.view.camera.field_of_view > 0 || v.view.camera.view_to_world_scale > 0), 'a whole camera: ' + JSON.stringify(v.view.camera));
    await until(`[...document.querySelectorAll('#chl .cm2.me')].some(m=>m.textContent.includes(${JSON.stringify(words)}))`, 'the message in the chat', 15000);
    const shown = await js(`(()=>{const m=[...document.querySelectorAll('#chl .cm2.me')].find(m=>m.textContent.includes(${JSON.stringify(words)}));
      return {chips:[...m.querySelectorAll('.tchip')].map(c=>c.textContent.trim()),text:m.textContent}})()`);
    assert.deepEqual(shown.chips, [NAME], 'the sent message shows its chip, as before');
    assert.ok(!/camera|view_point|\{/.test(shown.text), 'none of the view\'s data on the screen: ' + shown.text);
  }],
]);
// the project this check made: archived, then deleted (its message waits unrun: a scratch dashboard starts no agent)
try {
  const token = await libToken();
  await js(`fetch('/projects/archive',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':${JSON.stringify(token)}},body:JSON.stringify({id:${JSON.stringify(pid)},archived:true})})`);
  const gone = await js(`fetch('/projects/delete',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':${JSON.stringify(token)}},body:JSON.stringify({id:${JSON.stringify(pid)}})}).then(r=>r.status)`);
  if (gone !== 200) console.log('  (cleanup: delete answered ' + gone + ')');
} catch (e) { console.log('  (cleanup: ' + e.message + ')'); }
if (shots.length) console.log('pictures:\n  ' + shots.join('\n  '));
await page.close();
process.exit(failed ? 1 : 0);
