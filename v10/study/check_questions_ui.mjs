// Browser click-through of the owner's QUESTIONS in NEEDS YOU and a turn's live progress (9 Dec), real mouse events in headless Chrome on a
// fresh temporary profile (never the owner's browser).
//   seed: BOARD_WORK_DATA=<scratch copy> python3 v10/study/seed_questions_ui.py <png> > seed.json
//   serve: serve.py of this checkout on another port, BOARD_WORK_DATA the same copy, BOARD_GENERATOR_PYTHON=/usr/bin/false (no agent turn runs),
//          BOARD_QUESTIONS_TIMER=off, BOARD_APPROVALS_OFFLINE=1
//   node v10/study/check_questions_ui.mjs http://127.0.0.1:<port>/ seed.json <png>     [UI_SCREENSHOTS=<folder>]
// Covers: six typed cards in one batch on top of ACTIVITY with one count (box, tab), answers of each kind (choice, yes/no, location,
// number, photo upload), the batch deadline, SEND with partial answers (fallbacks become ASSUMED, a follow-up turn is queued), a late
// answer from the ASSUMED register, the Settings default deadline, the chat's live progress block, the dark theme, the phone layout.
import assert from 'node:assert/strict';
import { spawn, spawnSync } from 'node:child_process';
import { mkdtemp, mkdir, readFile, rm, writeFile } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { chromeBin } from './ux_cdp.mjs';

const [base, seedFile, png] = process.argv.slice(2);
const url = new URL(base);
assert.ok(['127.0.0.1', 'localhost'].includes(url.hostname) && url.port && url.port !== '8765', 'a scratch dashboard on another port, never 8765');
const seed = JSON.parse(await readFile(seedFile, 'utf8'));
const chrome = chromeBin();          // (12 Dec: ux_cdp.chromeBin, Chromium on Linux too)          // (12 Dec: as the other checks: google-chrome elsewhere)
const shots = process.env.UI_SCREENSHOTS; if (shots) await mkdir(shots, { recursive: true });
const profile = await mkdtemp(join(tmpdir(), 'questions-ui-'));
const child = spawn(chrome, ['--headless=new', '--mute-audio', '--disable-audio-output', '--remote-debugging-port=0', '--user-data-dir=' + profile, '--no-first-run', '--no-default-browser-check',
  '--disable-background-networking', '--disable-component-update', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', 'about:blank'], { stdio: 'ignore' });
const sleep = ms => new Promise(r => setTimeout(r, ms));
const errors = [], passed = [];
const P = '/p/' + seed.project + '/';
assert.ok(process.env.BOARD_WORK_DATA && !process.env.BOARD_WORK_DATA.replace(/\/$/, '').endsWith('folding-board/v10/work/data'), 'the scratch server\'s data, never the real folder');
function endTurn() {          // (what the conversation loop does when a turn ends: the message is done, then project_questions.after_turn)
  const code = `import sys;sys.path.insert(0,${JSON.stringify(new URL('../work', import.meta.url).pathname)});import projects as P,project_questions as Q,project_queue
project_queue.wake=lambda pid:None
with P.database() as db:db.execute("UPDATE project_message SET state='done',reply='Waiting for the answers.' WHERE id=?",(${seed.message},))
Q.after_turn(${JSON.stringify(seed.project)})`;
  const r = spawnSync('python3', ['-c', code], { env: { ...process.env, BOARD_QUESTIONS_TIMER: 'off' }, encoding: 'utf8', timeout: 60000 });
  assert.equal(r.status, 0, r.stderr);
}
let ws;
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
  async function click(selector) {
    const r = await js(`(()=>{const e=document.querySelector(${JSON.stringify(selector)});if(!e)return null;e.scrollIntoView({block:'center'});const b=e.getBoundingClientRect();return {x:b.left+b.width/2,y:b.top+b.height/2,w:b.width,h:b.height}})()`);
    assert.ok(r && r.w > 0, 'on screen: ' + selector);
    for (const [type, extra] of [['mouseMoved', {}], ['mousePressed', { button: 'left', buttons: 1, clickCount: 1 }], ['mouseReleased', { button: 'left', buttons: 0, clickCount: 1 }]])
      await send('Input.dispatchMouseEvent', { type, x: r.x, y: r.y, button: 'none', buttons: 0, clickCount: 0, ...extra });
    await sleep(200); return r;
  }
  async function type(selector, text) { await click(selector); await send('Input.insertText', { text }); }
  async function choose(selector, value) { assert.ok(await js(`(()=>{const s=document.querySelector(${JSON.stringify(selector)});if(!s)return false;s.value=${JSON.stringify(String(value))};s.dispatchEvent(new Event('change',{bubbles:true}));return true})()`), selector); }
  async function shot(name, sel) {
    if (!shots) return;
    const b = sel && await js(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});if(!e)return null;const r=e.getBoundingClientRect();return {x:r.left+scrollX,y:r.top+scrollY,width:r.width,height:Math.min(r.height,2400)}})()`);
    const r = await send('Page.captureScreenshot', { format: 'png', ...(b && b.width ? { clip: { ...b, scale: 1 }, captureBeyondViewport: true } : {}) });
    await writeFile(join(shots, name + '.png'), Buffer.from(r.data, 'base64'));
  }
  const state = () => js(`fetch(${JSON.stringify(P + 'questions')},{cache:'no-store'}).then(r=>r.json()).then(d=>d.state)`);
  const card = title => `(()=>{const h=[...document.querySelectorAll('#needs-questions .q-item')].find(n=>n.textContent.includes(${JSON.stringify(title)}));return h})()`;
  const inCard = (title, sel) => `#needs-questions .q-item[data-q="${'$'}{ID}"] ${sel}`;
  async function itemId(title) { return js(`(${card(title)}||{dataset:{}}).dataset.q||''`); }
  async function q(title, sel) { const i = await itemId(title); assert.ok(i, 'card: ' + title); return `#needs-questions .q-item[data-q="${i}"] ${sel}`; }
  async function answered(title) { await until(`!!(${card(title)}) && !!(${card(title)}).querySelector('.q-done')`, 'answered: ' + title); }

  await send('Page.enable'); await send('Runtime.enable'); await send('DOM.enable');
  await send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 1000, deviceScaleFactor: 1, mobile: false });
  await send('Page.navigate', { url: new URL(P, url).href });
  await until('!!(window.BoardViewer && BoardViewer.ready) && document.querySelectorAll("#needs-questions .q-item").length===6', 'six question cards', 180000);
  assert.equal(await js('document.querySelector("#pane-activity").firstElementChild.id'), 'approvals', 'NEEDS YOU on top of ACTIVITY');
  assert.equal(await js('document.querySelector("#approvals .apv-h strong").textContent'), 'NEEDS YOU');
  assert.equal(await js('document.querySelector("#approvals .apv-n").textContent'), '6');
  await until('(document.querySelector("#sneeds [data-need=need]")||{}).textContent==="6"', 'the needs-you icon in the ACTIVITY header');
  await click('#sneeds [data-need=need]'); await until('document.getElementById("approvals").getBoundingClientRect().height>0', 'the icon opens the activity at what waits');          // (10 Dec: never folded away)
  assert.ok(await js(`/by \\d\\d:\\d\\d · in (29|30) min/.test(document.querySelector('#needs-questions .q-when').textContent)`), 'the deadline and its countdown');
  assert.ok(await js(`(${card('Handlebar diameter')}).textContent.includes('≈ 31.8 mm if you skip')`), 'the fallback is shown, in one short line');
  passed.push('six typed cards, one count (box and header icon), deadline, fallbacks');
  await shot('1-light-questions', '#approvals');
  // the chat: the running turn's live progress (phase, status, steps, revisions grouped, concept card)
  await until('!!document.querySelector(".tp.live")', 'the live progress block');
  assert.ok(await js(`document.querySelector('.tp.live .tp-c.now').textContent==='CHECKS'`), 'the current phase');
  assert.ok(await js(`document.querySelector('.tp.live .tp-status').textContent.startsWith('Checking the clamp bore')`), 'the status text');
  assert.ok(await js(`[...document.querySelectorAll('.tp.live .tp-r a')].some(a=>a.textContent==='r${seed.revision}')`), 'the revision of this turn');
  assert.equal(await js(`document.querySelectorAll('.tp.live .tp-concept tbody tr').length`), 2);
  assert.ok(await js(`/CHECKS · \\d+ (s|min)/.test(document.querySelector('#chs').textContent)`), 'the header says the phase');
  passed.push('live progress: phase, status, steps, revisions, concept card');
  await shot('4-light-chat-progress', '.tp.live');

  // answers of each kind, with real clicks
  await click(await q('Which camera?', 'input[value="Insta360 X4"]')); await click(await q('Which camera?', 'button[type=submit]')); await answered('Which camera?');
  await click(await q('Carbon handlebar?', '.q-yn button:nth-child(2)')); await click(await q('Carbon handlebar?', 'button[type=submit]')); await answered('Carbon handlebar?');
  await choose(await q('Where will you buy', 'select.q-country'), 'ES'); await type(await q('Where will you buy', 'input.q-region'), 'es-ct');
  await click(await q('Where will you buy', 'button[type=submit]')); await answered('Where will you buy');
  assert.ok(await js(`(${card('Where will you buy')}).textContent.includes('ES · ES-CT')`));
  await until('document.querySelector("#approvals .apv-n").textContent==="3"', 'the count follows the answers');
  passed.push('choice, yes/no and location answered (count 6 -> 3)');
  // the batch deadline: one hour from now
  await choose('#needs-questions .q-dl', 60);
  await until(`fetch(${JSON.stringify(P + 'questions')},{cache:'no-store'}).then(r=>r.json()).then(d=>Math.abs(d.state.batches[0].deadline-(Date.now()/1000+3600))<90)`, 'deadline moved to +1 h');
  passed.push('deadline changed on the card');
  await shot('2-light-answered', '#approvals');
  // SEND with partial answers: the unanswered take their fallbacks (ASSUMED), a follow-up turn is queued
  await click('#needs-questions .q-send');
  await until('!!document.querySelector("#needs-questions .q-reg")', 'the ASSUMED register');
  let s = await state();
  assert.equal(s.batches[0].state, 'sent');
  assert.deepEqual(s.assumptions.map(x => x.title).sort(), ['Handlebar diameter at the clamp'].sort(), JSON.stringify(s.assumptions.map(x => x.title)));
  let chat = await js(`fetch(${JSON.stringify(P + 'chat')},{cache:'no-store'}).then(r=>r.json())`);
  assert.equal(chat.messages.length, 1, 'while the turn runs, it hears the answers in its next tool step: no second turn');
  endTurn();
  chat = await js(`fetch(${JSON.stringify(P + 'chat')},{cache:'no-store'}).then(r=>r.json())`);
  const follow = chat.messages.at(-1);
  assert.ok(follow.state === 'queued' && follow.text.startsWith('Answers to your questions: ') && follow.text.includes('Which camera? = Insta360 X4'), JSON.stringify(follow));
  passed.push('SEND: ASSUMED values with sources; no turn while one runs; the follow-up turn queued when it ends');
  // the photo still open in the sent batch: upload and answer
  const fileInput = await q('Photo of the bar', 'input.q-file');
  const { root } = await send('DOM.getDocument', { depth: -1 });
  const { nodeId } = await send('DOM.querySelector', { nodeId: root.nodeId, selector: fileInput });
  await send('DOM.setFileInputFiles', { nodeId, files: [png] });
  await js(`document.querySelector(${JSON.stringify(fileInput)}).dispatchEvent(new Event('change',{bubbles:true}))`);
  await click(await q('Photo of the bar', 'button[type=submit]')); await answered('Photo of the bar');
  passed.push('photo uploaded and answered');
  // a late answer from the register replaces the ASSUMED value
  await click('#needs-questions .q-reg summary');
  await click('#needs-questions .q-reg .q-ans');
  await type('#needs-questions .q-reg .q-abody input[type=number]', '35');
  await click('#needs-questions .q-reg .q-abody button.btn.primary');
  await until(`fetch(${JSON.stringify(P + 'questions')},{cache:'no-store'}).then(r=>r.json()).then(d=>!d.state.assumptions.length)`, 'the late answer leaves the register');
  // one count everywhere: what is left (an item of a sent batch) no longer waits: no number on the box, the tab or /pending
  await until(`!document.querySelector('#approvals .apv-n')`, 'no count on the box');
  await until(`(b=>!!b && b.classList.contains('zero') && b.textContent.trim()==='0')(document.querySelector('#sneeds [data-need=need]'))`, 'the needs-you icon at 0, grey (11 Dec: it stays, at 0)');
  assert.equal(await js(`fetch(${JSON.stringify(P + 'pending')},{cache:'no-store'}).then(r=>r.json()).then(d=>d.count)`), 0);
  passed.push('late answer from the ASSUMED register; one count everywhere');
  // Settings: the default deadline of the next batch
  await click('#psetb');
  await until('!!document.querySelector(".setp #set-questions select")', 'the questions setting');
  await choose('.setp #set-questions select', 60);
  await until(`fetch(${JSON.stringify(P + 'questions')},{cache:'no-store'}).then(r=>r.json()).then(d=>d.state.settings.deadlineMin===60)`, 'setting saved');
  await shot('3-light-settings', '.setp');
  await click('.setp [data-st="close"]');
  passed.push('Settings: default deadline 60 min');
  // dark theme (persisted by the page), then the phone layout
  await click('#psetb'); await click('.setp [data-th="dark"]'); await click('.setp [data-st="close"]');
  assert.equal(await js('document.documentElement.getAttribute("data-theme")'), 'dark');
  await shot('5-dark-needs-you', '#approvals');
  await send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
  await send('Page.reload');
  await until('!!(window.BoardViewer && BoardViewer.ready) && !!document.querySelector("#needs-questions .q-item")', 'phone', 180000);
  await click('#ptabs [data-pm="activity"]');
  const visible = `[...document.querySelectorAll('#needs-questions .q-item .q-form button[type=submit]')].map(b=>b.getBoundingClientRect()).find(r=>r.width>0)`;
  await until(`!!(${visible})`, 'the open card on the phone ACTIVITY screen', 30000);
  const target2 = await js(`(()=>{const r=${visible};return [r.width,r.height]})()`);
  assert.ok(target2[0] >= 44 && target2[1] >= 44, 'touch target ' + target2);
  assert.ok(await js('document.documentElement.scrollWidth<=innerWidth+1'), 'no sideways scroll on the phone');
  await shot('6-dark-phone', 'body');
  passed.push('dark theme kept, phone: 44 px targets, no sideways scroll');
  const mine = errors.filter(e => /questions|turns|approvals|BoardQuestions|TurnProgress/i.test(e));
  assert.deepEqual(mine, [], 'no exception from the new files');
  console.log('PASS questions UI: ' + passed.join(' · ') + (errors.length ? '\n(other page exceptions: ' + errors.length + ': ' + errors.slice(0, 3).join(' | ') + ')' : ''));
} finally {
  try { ws?.close(); } catch { /* closed */ }
  child.kill();
  await sleep(300);
  await rm(profile, { recursive: true, force: true });
}
