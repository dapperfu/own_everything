// check_restart_ui.mjs (12 Dec 2026) — D13: after a code merge an item offers the restart, and the user starts it when it suits them. Run through
// restart_check.sh: a scratch dashboard on a COPY of the code, whose modules this check edits (never the code under test, never :8765). Real
// pointer clicks:
//   S1 nothing changed, a console running on this code: no item, not stale; a restart needs the page's token (refused without it, or with another project's)
//   S2 the console's own code changes (console.py, which the server never loads), then a module under the server: ONE item, 'The builder was updated'
//      with RESTART; nothing restarts by itself, the console neither
//   S3 RESTART: the idle console ends (the next message starts the new code), the server runs again (a new start, the change loaded, a new page token),
//      a job left running in the server's name from before ends, the page waits and reloads; the item is gone
//   S4 a project's page: the same item, and its RESTART (the project page's token) does the same
//   S5 a phone, dark: the item and its RESTART fit
//   S6 a stress run on a (mock) server: RESTART waits and the item says why, in place; nothing restarts and the run goes on. Stopped, the run ends and
//      its server stops; RESTART then goes ahead and nothing of the run is left running (os.execv keeps the PID: a run it cut would never end)
//   S7 a console of an earlier build (it published nothing) that is answering: the item; RESTART waits and says why (desktop, the Projects page and
//      phone); once it is idle, RESTART ends it and the server runs again
//   S8 (13 Dec: a restart from the platform itself, not only from a project) the Projects page: nothing while the server is up to date; a module
//      changes: the same item at the top of the page, seen at once (desktop and phone); its RESTART (the dashboard's token) runs the server again and
//      the page reloads; the item is gone
// The board opens at its project path, /p/folding-board/ (13 Dec: '/' opens the Projects page).
// Pictures (UI_SCREENSHOTS): the item light and dark 1440x900, the phone dark 390x844, the held item light 1440x900, dark 1440x900 and phone dark 390x844;
// the Projects page's held item dark 1440x900, its item light 1440x900 and phone light 390x844.
//   node v10/study/check_restart_ui.mjs <scratch-dashboard-url> <the code copy it runs> <its data folder> <the console's Python> <the dashboard's PID>
import assert from 'node:assert/strict';
import { spawn, execFileSync } from 'node:child_process';
import { appendFileSync, existsSync, openSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';
import { BOARD_PATH, FIXTURES, launch, runTests, sleep } from './ux_cdp.mjs';

const [base0, copy, data, py, spid] = process.argv.slice(2);
if (!base0 || !copy || !data || !py || !spid) { console.error('usage: check_restart_ui.mjs <scratch-dashboard-url> <code copy> <data folder> <console python> <dashboard pid>'); process.exit(2); }
if (/:8765\b/.test(base0)) { console.error('REFUSED: :8765 is the live dashboard'); process.exit(2); }
if (!existsSync(join(dirname(data), '.nofeed'))) { console.error('REFUSED: not a scratch dashboard\'s data folder: ' + data); process.exit(2); }
const base = base0.replace(/\/+$/, ''), HERE = dirname(fileURLToPath(import.meta.url)), FLAG = join(dirname(data), 'console-busy');
const page = await launch({ width: 1440, height: 900 });
const { js, until } = page;
const ITEM = `document.getElementById('need-restart')`, LIVE = `window.BoardWork && BoardWork.live()`;
const LIB = `document.getElementById('library') && !document.getElementById('library').hidden && document.querySelector('#cards table')`;          // (the Projects page drawn)
const TOKEN = `(document.querySelector('meta[name=board-token]')||{}).content`;
const server = () => js(`fetch('/api/server',{cache:'no-store'}).then(r=>r.json())`);
const api = (path, body) => js(`fetch(${JSON.stringify(path)},{method:${body ? "'POST'" : "'GET'"},cache:'no-store',headers:{'Content-Type':'application/json','X-Board-Token':${TOKEN}}${body ? ',body:' + JSON.stringify(JSON.stringify(body)) : ''}}).then(async r=>({status:r.status,body:await r.json().catch(()=>({}))}))`);
const edit = rel => appendFileSync(join(copy, rel), '\n# check_restart_ui ' + Date.now() + '\n');
const alive = pid => { try { process.kill(pid, 0); return true; } catch { return false; } };
const consoles = [], log = openSync(join(dirname(data), 'consoles.log'), 'a');
const env = { ...process.env, BOARD_WORK_DATA: data, BOARD_WORK_EVENTS: join(dirname(data), 'events.jsonl') };
function startConsole(argv) {                                        // (on the scratch data only; stopped by PID at the end)
  const c = spawn(argv[0], argv.slice(1), { env, stdio: ['ignore', log, log] }); consoles.push(c); return c;
}
async function consoleUp(pid) {                                      // the dashboard's own socket answers, and names that process
  for (let t = 0; t < 60000; t += 300) { const s = (await api('/api/console/status')).body; if (s.up && s.pid === pid) return; await sleep(300); }
  throw Error('Timed out: the console answers on this dashboard');
}
async function press(expr, what) {
  const at = await js(`(()=>{const e=${expr};if(!e)return null;e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect();return r.width?[r.x+r.width/2,r.y+r.height/2]:null;})()`);
  assert.ok(at, what + ': on screen'); await page.click(at[0], at[1]);
}
async function openNeeds() {                                          // NEEDS YOU by its icon in Activity's header
  await until(`document.querySelector('#sneeds [data-need=need]:not(.zero)')`, 'the NEEDS YOU icon counts it', 20000);
  if (!(await js(`(${ITEM})?.getBoundingClientRect().width>0`))) await press(`document.querySelector('#sneeds [data-need=need]')`, 'NEEDS YOU');
  await until(`(${ITEM})?.getBoundingClientRect().width>0`, 'the item shown', 15000);
}
async function shown() {
  return js(`(()=>{const items=[...document.querySelectorAll('#need-more > .bc')];const r=document.getElementById('need-restart');return {n:document.querySelectorAll('#need-restart').length,
    title:r?.querySelector('.bt')?.textContent,button:r?.querySelector('button')?.textContent,reload:items.some(i=>/A new build of this page/.test(i.textContent)),why:r?.querySelector('[role=alert]')?.textContent||''}})()`);
}
async function restart(ready = LIVE) {                                // RESTART (a real click), then the page reloads on its own
  const before = await server(), token = await js(`(document.querySelector('meta[name=board-token],meta[name=project-token]')||{}).content`);
  await js('window.__beforeRestart=1');
  await press(`${ITEM}.querySelector('button[data-act=restart]')`, 'RESTART');
  await until(`!window.__beforeRestart && document.readyState==='complete' && ${ready}`, 'the page reloaded on the new server', 150000);
  const after = await server();
  assert.notEqual(after.started, before.started, 'a new start'); assert.equal(after.stale, false, 'the change is loaded');
  assert.notEqual(await js(`(document.querySelector('meta[name=board-token],meta[name=project-token]')||{}).content`), token, 'a new page token');
  await sleep(1500); assert.equal(await js(`!!(${ITEM})`), false, 'the item is gone');
}
async function held(pattern) {                                        // RESTART, refused in place: the item says why; the same server goes on
  const t0 = (await server()).started;
  await press(`${ITEM}.querySelector('button[data-act=restart]')`, 'RESTART');
  await until(`(${ITEM})?.querySelector('[role=alert]')`, 'the reason in the item', 20000);
  const s = await shown();
  assert.match(s.why, pattern, JSON.stringify(s)); assert.equal(s.button, 'RESTART', 'RESTART stays offered');
  await sleep(2500); assert.equal((await server()).started, t0, 'nothing restarted');
}

await page.goto(base + BOARD_PATH, LIVE);
const failed = await runTests(page, [
  ['S1 nothing changed, a console on this code: no item, not stale; a restart needs the page\'s token', async () => {
    const con = startConsole([py, join(copy, 'v10/work/console.py')]);
    await consoleUp(con.pid);
    await sleep(6500);                                                // (a look of the server's code watch with the console up)
    assert.equal(await js(`!!(${ITEM})`), false, 'no item');
    assert.equal((await server()).stale, false);
    const no = await js(`fetch('/api/restart',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'}).then(r=>r.status)`);
    const wrong = await js(`fetch('/api/restart',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':'0'.repeat(64)},body:JSON.stringify({project:${JSON.stringify(FIXTURES.tray)}})}).then(r=>r.status)`);
    assert.deepEqual([no, wrong], [403, 403], 'refused without the page\'s token');
  }],
  ['S2 the console\'s code, then a module under the server change: ONE item, The builder was updated with RESTART; never a restart by itself', async () => {
    const t0 = (await server()).started, con = consoles[0];
    edit('v10/work/console.py');                                      // (the server never loads it: only the console)
    await until(`!!(${ITEM})`, 'the item for the console\'s code', 60000);
    let st = await server();
    assert.ok(st.stale && st.changed.includes('v10/work/console.py'), JSON.stringify(st));
    edit('v10/work/projects.py');
    await until(`fetch('/api/server',{cache:'no-store'}).then(r=>r.json()).then(s=>s.changed.includes('v10/work/projects.py'))`, 'the server\'s own module', 60000);
    const s = await shown();
    assert.deepEqual([s.n, s.title, s.button, s.reload], [1, 'The builder was updated', 'RESTART', false], JSON.stringify(s));
    await openNeeds(); await page.shot('restart-1-item-light-1440x900');
    await sleep(11000);                                               // (two of the server's 5 s looks: it is still the same server, and the console runs on)
    assert.equal((await server()).started, t0, 'never by itself');
    assert.ok(alive(con.pid) && con.exitCode === null, 'the console is never ended by itself');
  }],
  ['S3 RESTART: the idle console ends, the server runs again, a job left in its name ends; the page reloads; the item is gone', async () => {
    const con = consoles[0];
    const job = execFileSync('/usr/bin/python3', ['-c', `import sys; sys.path.insert(0, ${JSON.stringify(join(copy, 'v10/work'))}); import common as W
print(W.job_create('Stress test cut short', kind='stress', owner_pid=${Number(spid)}, tags=dict(workspace='analysis'))['id'])`], { env }).toString().trim();
    await restart();
    await until(`fetch('/api/console/status',{headers:{'X-Board-Token':${TOKEN}}}).then(r=>r.json()).then(s=>!s.up)`, 'the console ended', 20000);
    for (let t = 0; t < 10000 && con.exitCode === null; t += 200) await sleep(200);
    assert.ok(con.exitCode !== null && !alive(con.pid), 'its process is gone');
    const j = JSON.parse(readFileSync(join(data, 'jobs', job + '.json'), 'utf8'));
    assert.deepEqual([j.state, j.result], ['stopped', 'ended: the dashboard restarted'], 'the job from before the restart: ' + JSON.stringify(j));
  }],
  ['S4 a project\'s page: the same item; its RESTART (the project\'s token) does the same', async () => {
    await js(`localStorage.setItem('folding-board-theme','dark')`);
    await page.goto(base + '/p/' + FIXTURES.tray + '/', LIVE);
    edit('v10/work/compute.py');
    await until(`!!(${ITEM})`, 'the item on the project page', 60000);
    assert.equal((await shown()).n, 1);
    await openNeeds(); await page.shot('restart-2-item-dark-1440x900');
    await restart();
  }],
  ['S5 a phone, dark: the item and its RESTART fit', async () => {
    await page.send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
    await page.reload(LIVE);
    edit('v10/work/approvals.py');
    await until(`!!(${ITEM})`, 'the item', 60000);
    await js(`document.querySelector('#sneeds [data-need=need]')?.click()`);
    await until(`(${ITEM})?.getBoundingClientRect().width>0`, 'the item shown', 20000);
    const m = await js(`(()=>{const r=${ITEM}.getBoundingClientRect(),b=${ITEM}.querySelector('button').getBoundingClientRect(),w=document.documentElement.clientWidth;return {in:r.left>=0&&r.right<=w+1&&b.right<=w+1,h:b.height}})()`);
    assert.ok(m.in, 'on screen: ' + JSON.stringify(m));
    await js(`${ITEM}.scrollIntoView({block:'center'})`); await sleep(400);
    await page.shot('restart-3-item-dark-390x844');
    await js(`localStorage.setItem('folding-board-theme','light')`);
  }],
  ['S6 a stress run: RESTART waits and says why in place, the run goes on; stopped, its server stops; then RESTART goes ahead and nothing of it is left running', async () => {
    await page.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await page.goto(base + BOARD_PATH, LIVE);
    const made = await api('/api/compute/target', { name: 'Restart check mock', kind: 'mock', mock_case_s: 30, usd_h: 3.6, cap_usd: 50, slots: 1 });
    assert.equal(made.status, 200, JSON.stringify(made.body));
    const target = () => api('/api/compute').then(r => r.body.targets.find(x => x.name === 'Restart check mock'));
    const tid = (await target()).id;
    const r = await api('/api/compute/run', { study: 'board', scope: 'all', runs: ['front'], target: tid });          // (every case, 30 s each: it runs until stopped)
    assert.equal(r.status, 201, JSON.stringify(r));
    const run = () => api('/api/compute').then(x => x.body.runs.find(y => y.run === r.body.run));
    await until(`fetch('/api/compute',{headers:{'X-Board-Token':${TOKEN}}}).then(r=>r.json()).then(s=>s.targets.some(t=>t.name==='Restart check mock'&&t.power==='running'))`, 'the mock server started for the run', 30000);
    if (!(await server()).stale) edit('v10/work/approvals.py');
    await until(`!!(${ITEM})`, 'the item', 60000);
    await openNeeds();
    await held(/stress run is running/i);
    await page.shot('restart-4-held-light-1440x900');
    assert.equal((await run()).state, 'running', 'the run goes on');
    assert.equal((await api('/api/compute/stop', { run: r.body.run })).status, 200);
    for (let t = 0; t < 30000 && !(await run()).t1; t += 300) await sleep(300);
    const ended = await run(), mock = await target();
    assert.deepEqual([ended.state, !!ended.t1, ended.server_stopped, mock.power], ['stopped', true, true, 'stopped'], JSON.stringify([ended, mock]));
    await restart();
    const after = await run(), left = (await api('/api/running')).body;
    assert.deepEqual([after.state, after.server_stopped, (await target()).power], ['stopped', true, 'stopped'], JSON.stringify(after));
    assert.ok(!JSON.stringify(left).includes(r.body.job), 'no job of the run is left running');
  }],
  ['S7 a console of an earlier build that is answering: the item; RESTART waits and says why; once idle, RESTART ends it and the server runs again', async () => {
    await js(`localStorage.setItem('folding-board-theme','dark')`);
    await page.reload(LIVE);
    writeFileSync(FLAG, 'busy');
    const fake = startConsole(['/usr/bin/python3', join(HERE, 'restart_fake_console.py'), copy, FLAG]);
    await consoleUp(fake.pid);
    await until(`!!(${ITEM})`, 'the item for a console that published nothing', 60000);
    assert.ok((await server()).changed.some(c => /console/.test(c)), 'the console counts');
    await openNeeds();
    await held(/console is answering/i);
    await page.shot('restart-5-held-console-dark-1440x900');
    assert.ok(alive(fake.pid), 'an answering console is never ended');
    await page.goto(base + '/projects', LIB);          // (13 Dec) the Projects page: the same item at its top, and its RESTART waits too, saying why
    await until(`(${ITEM})?.getBoundingClientRect().width>0`, 'the item on the Projects page', 30000);
    await held(/console is answering/i);
    await page.shot('restart-7-held-projects-dark-1440x900');
    assert.ok(alive(fake.pid), 'an answering console is never ended from the Projects page either');
    await page.goto(base + BOARD_PATH, LIVE);
    await page.send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
    await page.reload(LIVE);
    await until(`!!(${ITEM})`, 'the item', 30000);
    await js(`document.querySelector('#sneeds [data-need=need]')?.click()`);
    await until(`(${ITEM})?.getBoundingClientRect().width>0`, 'the item shown', 20000);
    await held(/console is answering/i);
    const m = await js(`(()=>{const r=${ITEM}.getBoundingClientRect(),a=${ITEM}.querySelector('[role=alert]').getBoundingClientRect(),w=document.documentElement.clientWidth;return {in:r.left>=0&&r.right<=w+1&&a.right<=w+1,scroll:document.documentElement.scrollWidth<=w+1}})()`);
    assert.ok(m.in && m.scroll, 'the reason fits the phone: ' + JSON.stringify(m));
    await js(`${ITEM}.scrollIntoView({block:'center'})`); await sleep(400);
    await page.shot('restart-6-held-dark-390x844');
    rmSync(FLAG);                                                     // (its reply is done: idle)
    await restart();
    for (let t = 0; t < 10000 && fake.exitCode === null; t += 200) await sleep(200);
    assert.ok(fake.exitCode !== null && !alive(fake.pid), 'the idle console ended');
    await js(`localStorage.setItem('folding-board-theme','light')`);
  }],
  ['S8 the Projects page: nothing while up to date; a module changes: the same item at its top, seen at once (desktop, phone); its RESTART runs the server again and the page reloads', async () => {
    await page.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    await page.goto(base + '/projects', LIB);
    assert.equal((await server()).stale, false, 'the server is up to date');
    await sleep(1500);                                                // (the page asked the server as it opened)
    assert.equal(await js(`!!(${ITEM})`), false, 'nothing while the server is up to date');
    edit('v10/work/compute.py');
    await until(`!!(${ITEM})`, 'the item on the Projects page', 60000);
    const at = await js(`(()=>{const e=${ITEM},r=e.getBoundingClientRect(),h=document.querySelector('#library h1').getBoundingClientRect(),b=e.querySelector('button[data-act=restart]');
      return {title:e.querySelector('.bt').textContent,button:b.textContent,n:document.querySelectorAll('#need-restart').length,seen:r.top>=0&&r.bottom<=innerHeight,top:r.bottom<=h.top}})()`);
    assert.deepEqual(at, { title: 'The builder was updated', button: 'RESTART', n: 1, seen: true, top: true }, 'the same item, at the top of the page, seen at once');
    await page.shot('restart-8-projects-light-1440x900');
    await page.send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true }); await sleep(600);
    const m = await js(`(()=>{const e=${ITEM},r=e.getBoundingClientRect(),b=e.querySelector('button').getBoundingClientRect(),w=document.documentElement.clientWidth;
      return {seen:r.left>=0&&r.right<=w+1&&b.right<=w+1&&r.top>=0&&r.bottom<=innerHeight,h:Math.round(b.height),scroll:document.documentElement.scrollWidth<=w+1}})()`);
    assert.ok(m.seen && m.scroll && m.h >= 40, 'on a phone: at the top, it fits, RESTART a finger\'s size: ' + JSON.stringify(m));
    await page.shot('restart-9-projects-light-390x844');
    await page.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false }); await sleep(400);
    await restart(LIB);
  }],
]);
await page.close();
for (const c of consoles) if (c.exitCode === null) { try { process.kill(c.pid, 'SIGTERM'); } catch {} }
process.exit(failed ? 1 : 0);
