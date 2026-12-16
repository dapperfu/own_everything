// check_ux_chat_stop.mjs (15 Dec 2026) — a stop for a project's agent processes: the whole project stops from the chat, whenever nothing is written.
// One stop: the composer's own button. On a scratch dashboard (never :8765) with a throwaway project this check makes; its agent "works" because this
// check writes one running turn and two queued messages into the SCRATCH copy's database (a scratch dashboard starts no agent: the running turn stays
// running), and the running turn's job record; real pointer clicks and keys:
//   C1 the agent works and nothing is written: the button is STOP (the stop icon, "Stop", the ink square); no other stop in the chat's header
//   C2 typing turns it into SEND; Enter on an empty box sends nothing and stops nothing; the box emptied: STOP again
//   C3 the running turn's Activity card: Stop beside Pause
//   C4 a click on STOP posts chat/stop once: the queued messages read "Not run: you stopped the project." in the chat, the server holds the project
//      (nothing starts by itself), the button is disabled, "Stopping after the current step", while the running turn ends; so is the card's Stop
//   C5 a message written while it stops is sent (SEND: queued), the hold is gone; with that message waiting the button is STOP again; the card's Stop
//      stops it the same way (chat/stop: it reads stopped)
// The project goes at the end (archived, then deleted, after its rows are ended). Pictures (UI_SCREENSHOTS): the STOP button, stopping.
//   node v10/study/check_ux_chat_stop.mjs <scratch-dashboard-url>
import assert from 'node:assert/strict';
import { execFileSync } from 'node:child_process';
import { existsSync, realpathSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { args, launch, runTests, sleep } from './ux_cdp.mjs';

const { base } = args('check_ux_chat_stop.mjs');
const HERE = dirname(fileURLToPath(import.meta.url)), WORK = join(HERE, '..', 'work');
const page = await launch({ width: 1440, height: 900 });
const js = e => page.js(e), until = (e, what, ms = 30000) => page.until(e, what, ms);
const PY = existsSync('/usr/bin/python3') ? '/usr/bin/python3' : 'python3';
const LIB = `document.getElementById('library') && !document.getElementById('library').hidden && document.querySelector('#cards table')`;
const BTN = `document.querySelector('#chf button[type=submit]')`;
const NOT_RUN = 'Not run: you stopped the project.';
const shots = [];
async function shot(name) { const f = await page.shot(name); if (f) { shots.push(f); console.log('  picture: ' + f); } }
async function press(expr, what) {                                    // a real click at the centre of the element the expression finds
  await js(`(()=>{const e=${expr};if(e)e.scrollIntoView({block:'nearest',inline:'nearest'});})()`); await sleep(150);
  const at = await js(`(()=>{const e=${expr};if(!e)return null;const r=e.getBoundingClientRect();return r.width?[r.x+r.width/2,r.y+r.height/2]:null;})()`);
  assert.ok(at, what + ': on screen'); await page.click(at[0], at[1]);
}
const button = () => js(`(()=>{const b=${BTN},s=getComputedStyle(b),p=b.querySelector('svg path');return {mode:b.dataset.mode||'',icon:b.querySelector('svg')?.dataset.icon,title:b.title,label:b.getAttribute('aria-label'),
  disabled:b.disabled,bg:s.backgroundColor,ink:getComputedStyle(document.documentElement).getPropertyValue('--ink').trim(),fill:p?getComputedStyle(p).fill:''}})()`);
const posts = re => page.requests.filter(r => r.method === 'POST' && re.test(r.url)).length;
const libToken = () => js(`fetch('/projects').then(r=>r.text()).then(t=>t.match(/name="project-token" content="([^"]+)"/)[1])`);

// the scratch dashboard's own data folder: the one whose projects hold the project this check just made (never the live data)
const MAIN_DATA = (() => { try { return realpathSync(join(execFileSync('git', ['-C', HERE, 'worktree', 'list', '--porcelain'], { encoding: 'utf8' }).split('\n')[0].slice(9), 'v10', 'work', 'data')); } catch { return ''; } })();
let DATA = '';
function py(code, ...rest) {
  return execFileSync(PY, ['-c', 'import sys,json; sys.path.insert(0, sys.argv[1]); import projects as P\n' + code, WORK, ...rest],
    { env: { ...process.env, BOARD_WORK_DATA: DATA, BOARD_WORK_EVENTS: join(DATA, '..', 'events.jsonl'), BOARD_GENERATOR_PYTHON: '/usr/bin/false' }, encoding: 'utf8' }).trim().split('\n').pop();
}
function scratchData(pid) {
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
// the agent at work, in the scratch copy only: one running turn (its job record, as project_queue.drain makes it) and two queued messages
const busy = pid => JSON.parse(py(`import project_queue as Q, common as W
pid=sys.argv[2]
with P.database() as db:
    P.entry(db, pid, P.uid(), 'note', 'A phone stand for my desk.')
    ids=[Q.enqueue(db, pid, text, 'chat-stop-check-%d-%s' % (i, pid))[0] for i, text in enumerate(('Design a phone stand for my desk.', 'Then make it 5 mm taller.', 'Then check it for a 300 g phone.'))]
    db.execute("UPDATE project_message SET state='pending' WHERE id=?", (ids[0],))
W.job_create('Claude conversation: Design a phone stand for my desk.', kind='agent', id='chat-%d' % ids[0], tags=dict(workspace='design'),
             directory=P.ROOT/'workspaces'/pid/'work'/'jobs', step='Drawing the stand', task_title='Design a phone stand')
print(json.dumps(ids))`, pid));
const held = pid => py('import project_queue as Q; print(Q.held(sys.argv[2]))', pid) === 'True';
const rows = pid => JSON.parse(py(`with P.database() as db: print(json.dumps({r['id']: [r['state'], r['reply']] for r in db.execute('SELECT id,state,reply FROM project_message WHERE project=?', (sys.argv[2],))}))`, pid));

let pid = '', ids = [];
await page.goto(base + '/projects', LIB);
{
  const token = await libToken();
  pid = await js(`fetch('/projects',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':${JSON.stringify(token)}},body:JSON.stringify({name:'Stop check '+Date.now().toString(36),provider:'claude'})}).then(r=>r.json()).then(j=>j.id)`);
  scratchData(pid); console.log('  the scratch dashboard\'s data: ' + DATA + ' · project ' + pid);
  ids = busy(pid);
}
const CARD = `document.querySelector('.wcard:not(.prev)')`;
const failed = await runTests(page, [
  ['C1 the agent works and nothing is written: the button is STOP (the stop icon, "Stop", the ink square); no other stop in the chat\'s header', async () => {
    await page.goto(base + '/p/' + pid + '/#ws=design', `window.BoardWork && document.getElementById('cht') && document.getElementById('chl').checkVisibility()`);
    await until(`${BTN}.dataset.mode==='stop'`, 'STOP while the agent works and nothing is written', 20000);
    const b = await button();
    assert.deepEqual([b.icon, b.title, b.label, b.disabled], ['stop', 'Stop', 'Stop', false], 'the stop icon, named Stop: ' + JSON.stringify(b));
    assert.equal(b.bg, await js(`(()=>{const e=document.createElement('i');e.style.color='var(--ink)';document.body.append(e);const c=getComputedStyle(e).color;e.remove();return c})()`), 'the same ink square as SEND');
    assert.notEqual(b.fill, 'none', 'the stop square filled: visibly not SEND\'s paper plane: ' + b.fill);
    assert.ok(await js(`!document.getElementById('chstop') && ![...document.querySelectorAll('#chat .chh button')].some(x=>/stop|interrupt/i.test(x.title+' '+x.getAttribute('aria-label')))`), 'no stop in the chat\'s header');
    assert.equal(await js(`[...document.querySelectorAll('#chat button')].filter(x=>/^stop/i.test(x.title)).length`), 1, 'one stop in the chat');
    await shot('chat-stop-1-stop-1440');
  }],
  ['C2 typing turns it into SEND; Enter on an empty box sends nothing and stops nothing; the box emptied: STOP again', async () => {
    const before = [posts(/\/chat$/), posts(/\/chat\/stop$/)];
    await press(`document.getElementById('cht')`, 'the message box'); await page.type('Make the');
    await until(`${BTN}.dataset.mode==='send'`, 'SEND once something is written', 5000);
    const s = await button();
    assert.deepEqual([s.icon, s.title, s.label, s.disabled], ['send', 'Send', 'Send', false], 'SEND: ' + JSON.stringify(s));
    await js(`(t=>{t.select();})(document.getElementById('cht'))`); await page.key('Backspace');
    await until(`${BTN}.dataset.mode==='stop' && document.getElementById('cht').value===''`, 'STOP again once the box is empty', 5000);
    await page.key('Enter'); await sleep(800);
    assert.deepEqual([posts(/\/chat$/), posts(/\/chat\/stop$/)], before, 'Enter on an empty box posts nothing');
    assert.equal(await js(`${BTN}.dataset.mode`), 'stop');
    assert.deepEqual(Object.values(rows(pid)).map(r => r[0]), ['pending', 'queued', 'queued'], 'nothing changed on the server');
  }],
  ['C3 the running turn\'s Activity card: Stop beside Pause', async () => {
    await until(`BoardWork.tasks().some(t=>t.id==='job.chat-${ids[0]}')`, 'the running turn\'s task', 20000);
    await js(`BoardWork.openTask('job.chat-${ids[0]}')`);
    await until(`${CARD} && ${CARD}.querySelector('[data-c="stop"]')`, 'its card with Stop', 8000);
    const c = await js(`(()=>{const k=${CARD},s=k.querySelector('[data-c="stop"]');return {prev:s.previousElementSibling?.dataset.c,icon:s.querySelector('svg')?.dataset.icon,title:s.title,disabled:s.disabled}})()`);
    assert.deepEqual(c, { prev: 'pause', icon: 'stop', title: 'Stop', disabled: false }, 'Stop beside Pause: ' + JSON.stringify(c));
  }],
  ['C4 a click on STOP posts chat/stop once: the queued messages read stopped in the chat, the project is held, the button says it is stopping', async () => {
    const before = posts(/\/chat\/stop$/);
    await press(BTN, 'STOP');
    await until(`[...document.querySelectorAll('#chl .cm2.co')].filter(m=>m.textContent.includes(${JSON.stringify(NOT_RUN)})).length===2`, 'the two queued messages read stopped in the chat', 15000);
    assert.equal(posts(/\/chat\/stop$/) - before, 1, 'one POST chat/stop');
    const r = rows(pid);
    assert.deepEqual([r[ids[1]], r[ids[2]]], [['stopped', NOT_RUN], ['stopped', NOT_RUN]], 'the queued messages stopped, unrun: ' + JSON.stringify(r));
    assert.equal(r[ids[0]][0], 'pending', 'the running turn ends at its next safe point (no worker runs on a scratch dashboard)');
    assert.ok(held(pid), 'held: nothing starts by itself');
    await until(`${BTN}.dataset.mode==='stopping'`, 'stopping', 5000);
    const b = await button();
    assert.deepEqual([b.icon, b.title, b.disabled], ['stop', 'Stopping after the current step', true], 'disabled while the running turn ends: ' + JSON.stringify(b));
    await until(`${CARD}.querySelector('[data-c="stop"]').disabled`, 'the card\'s Stop too', 5000);
    assert.equal(await js(`${CARD}.querySelector('[data-c="stop"]').title`), 'Stopping after the current step');
    await press(BTN, 'the disabled button'); await sleep(500);
    assert.equal(posts(/\/chat\/stop$/) - before, 1, 'a click while stopping posts nothing more');
    await shot('chat-stop-2-stopping-1440');
  }],
  ['C5 a message written while it stops is sent and clears the hold; with it waiting the button is STOP again; the card\'s Stop stops it', async () => {
    const text = 'Stop check ' + Date.now().toString(36) + ': only the base, please.';
    await press(`document.getElementById('cht')`, 'the message box'); await page.type(text);
    await until(`${BTN}.dataset.mode==='send' && !${BTN}.disabled`, 'SEND while it stops', 5000);
    const sent = posts(/\/chat$/);
    await press(BTN, 'SEND');
    await until(`[...document.querySelectorAll('#chl .cm2.me')].some(m=>m.textContent.includes(${JSON.stringify(text)}))`, 'the message in the chat', 15000);
    assert.equal(posts(/\/chat$/) - sent, 1, 'sent');
    assert.ok(!held(pid), 'the message clears the hold');
    const mine = Number(Object.keys(rows(pid)).find(k => !ids.includes(Number(k))));
    assert.equal(rows(pid)[mine][0], 'queued', 'queued behind the running turn');
    await until(`${BTN}.dataset.mode==='stop' && !${BTN}.disabled`, 'STOP again: a message waits', 8000);
    await until(`${CARD} && !${CARD}.querySelector('[data-c="stop"]').disabled`, 'the card\'s Stop again', 8000);
    const before = posts(/\/chat\/stop$/);
    await press(`${CARD}.querySelector('[data-c="stop"]')`, 'the card\'s Stop');
    await until(`[...document.querySelectorAll('#chl .cm2.co')].filter(m=>m.textContent.includes(${JSON.stringify(NOT_RUN)})).length===3`, 'the message reads stopped too', 15000);
    assert.equal(posts(/\/chat\/stop$/) - before, 1, 'one POST chat/stop from the card');
    assert.deepEqual(rows(pid)[mine], ['stopped', NOT_RUN]); assert.ok(held(pid), 'held again');
    await until(`${BTN}.dataset.mode==='stopping'`, 'stopping again', 5000);
  }],
]);
// the project this check made: its turns ended (no worker), then archived and deleted (a second run starts as the first did)
try {
  py(`with P.database() as db: db.execute("UPDATE project_message SET state='done',reply='Ended by the check.' WHERE project=? AND state IN ('pending','queued')", (sys.argv[2],))`, pid);
  const token = await libToken();
  await js(`fetch('/projects/archive',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':${JSON.stringify(token)}},body:JSON.stringify({id:${JSON.stringify(pid)},archived:true})})`);
  const gone = await js(`fetch('/projects/delete',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':${JSON.stringify(token)}},body:JSON.stringify({id:${JSON.stringify(pid)}})}).then(r=>r.status)`);
  if (gone !== 200) console.log('  (cleanup: delete answered ' + gone + ')');
} catch (e) { console.log('  (cleanup: ' + e.message + ')'); }
if (shots.length) console.log('pictures:\n  ' + shots.join('\n  '));
await page.close();
process.exit(failed ? 1 : 0);
