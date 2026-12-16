// (11 Dec) Most people run everything on their own computer; a server of their own (mainly for stress runs) is managed from the platform. Settings >
// Compute: This computer by default; a server of one's own is optional (added in a pop-up, its cost per hour and a spending cap, its connection
// tested, started and stopped); a stress run started in Analysis says where it runs, its estimate and the spending against the cap, starts the server
// for the run and stops it after; the running job shows its target and progress (Analysis and its task). Open-source safe: a fresh install speaks of
// servers only as 'Add a server'; a token never reaches the page; the board's own server is in no answer.
// Needs a scratch dashboard started with BOARD_COMPUTE_MOCK=1 (ui_checks_all.sh does): only the mock server acts, nothing is ever contacted.
// Real pointer input and real typing for what is under test (a select's value is set with a change event, as the other checks do).
//   node v10/study/check_ux_compute.mjs <scratch-dashboard-url>
import assert from 'node:assert/strict';
import { globSync, readFileSync } from 'node:fs';
import { homedir } from 'node:os';
import { fileURLToPath } from 'node:url';
import { CMD, args, launch, runTests, sleep } from './ux_cdp.mjs';

const { board } = args('check_ux_compute.mjs');          // (13 Dec: the board at its project path, /p/folding-board/)
const page = await launch();
const js = e => page.js(e), until = (e, what, ms = 30000) => page.until(e, what, ms);
async function press(expr, what) {
  const at = await js(`(()=>{const e=${expr};if(!e)return null;e.scrollIntoView({block:'nearest',inline:'nearest'});const r=e.getBoundingClientRect();return r.width?[r.x+r.width/2,r.y+r.height/2]:null;})()`);
  assert.ok(at, what + ': on screen'); await page.click(at[0], at[1]);
}
async function fill(form, name, text) {                               // a real click into the field, its old value selected, the new one typed
  await press(`document.querySelector('${form} [name=${name}]')`, name);
  await page.key('a', CMD, { commands: ['selectAll'] }); await page.type(String(text));          // (the select-all command: a raw key event alone selects nothing)
  const v = await js(`document.querySelector('${form} [name=${name}]').value`); assert.equal(v, String(text), name + ' holds what was typed');
}
const choose = (sel, v) => js(`(()=>{const s=document.querySelector(${JSON.stringify(sel)});s.value=${JSON.stringify(v)};s.dispatchEvent(new Event('change',{bubbles:true}));return s.value;})()`);
const api = (path = '', body) => js(`(async()=>{const t=document.querySelector('meta[name=board-token]').content;const r=await fetch('/api/compute'+${JSON.stringify(path)},${body ? `{method:'POST',headers:{'Content-Type':'application/json','X-Board-Token':t},body:JSON.stringify(${JSON.stringify(body)})}` : '{cache:"no-store"}'});return {status:r.status,j:await r.json()};})()`);
const gear = `document.getElementById('psetb')`, SETP = 'dialog.setp[open]', FORM = 'dialog.cp-dialog[open] form';
// (12 Dec: a stress run starts from the bar over the 3D, for the case whose forces are moved, and asks for a name) no run button on the left: a force
// moved on the model shows the force bar, whose RUN THIS CASE opens the run's pop-up
const FORCE_AT = `(()=>{const o=document.getElementById('gz').getBoundingClientRect(),pts=[];for(const g of document.querySelectorAll('#gz .lfoot')){const c=g.querySelector('.lgrip'),l=g.querySelector('.lgrab');if(c)pts.push([o.left+c.cx.baseVal.value,o.top+c.cy.baseVal.value]);if(l)for(let k=1;k<10;k++)pts.push([o.left+l.x1.baseVal.value+(l.x2.baseVal.value-l.x1.baseVal.value)*k/10,o.top+l.y1.baseVal.value+(l.y2.baseVal.value-l.y1.baseVal.value)*k/10]);}
  return pts.find(q=>{const e=document.elementFromPoint(q[0],q[1]);return !!e&&!!e.closest&&!!e.closest('#gz .lfoot [data-g="f"]');})||null;})()`;          // (a force where it is on top: a task's circle may sit on the deck)
// (13 Dec) the bar over the 3D, which runs this case, shows only once a force moved: a real drag of one (the other way when its deck's end stops it)
async function moveForce() {
  for (const [dx, dy] of [[36, 14], [-36, -14]]) {
    const at = await js(FORCE_AT); assert.ok(at, 'a force to take on the model');
    await page.mouse('mouseMoved', at[0], at[1]); await sleep(100);
    await page.mouse('mousePressed', at[0], at[1], { button: 'left', buttons: 1, clickCount: 1 });
    for (let k = 1; k <= 8; k++) { await page.mouse('mouseMoved', at[0] + dx * k / 8, at[1] + dy * k / 8, { button: 'left', buttons: 1 }); await sleep(30); }
    await page.mouse('mouseReleased', at[0] + dx, at[1] + dy, { button: 'left', buttons: 0, clickCount: 1 }); await sleep(400);
    if (await js(`!document.getElementById('le-bar').hidden`)) return;
  }
  await until(`!document.getElementById('le-bar').hidden`, 'a force moved: the force bar over the 3D', 10000);
}
async function runPopup() {
  await js(`BoardViewer.setWs('analysis')`); await until(`!!document.querySelector('#gz .lgrip') && document.querySelector('#gz .lgrip').getBoundingClientRect().width>0`, 'a force on the model in Analysis', 60000);
  if (await js(`document.getElementById('le-bar').hidden`)) await moveForce();
  await press(`document.getElementById('le-run')`, 'RUN THIS CASE');
}
async function settings() {          // (11 Dec evening: Settings in tabs; Compute is one of them)
  await press(gear, 'the gear'); await until(`!!document.querySelector('${SETP} #set-compute .cp-add')`, 'Settings > Compute', 15000);
  await press(`document.querySelector('${SETP} .set-tabs [data-tab=compute]')`, 'its Compute tab'); await until(`!document.querySelector('${SETP} #set-panel-compute').hidden`, 'the Compute tab shown');
}
async function closeAll() { for (let i = 0; i < 4 && await js(`!!document.querySelector('dialog[open]')`); i++) { await page.key('Escape'); await sleep(250); } }
const row = name => `[...document.querySelectorAll('${SETP} .cp-server')].find(r=>r.querySelector('label').textContent===${JSON.stringify(name)})`;
const TOKEN = 'tok-check-' + Date.now().toString(36);
// (as check_compute.py) a private server by the names this computer gives it, read here and never written in the code: BOARD_STRESS_HOST and
// BOARD_STRESS_ROOT (the environment, else the local settings file), and the Host, HostName and HostKeyAlias values of the ssh configs the
// dashboard looks for (a plain word, which cannot be told from prose, is left out)
const readText = f => { try { return readFileSync(f, 'utf8'); } catch { return ''; } }, home = p => p.replace(/^~(?=\/|$)/, homedir());
const LOCAL = Object.fromEntries(readText(home(process.env.BOARD_CONFIG || '~/Own-Everything-local/config.env')).split('\n')
  .map(l => l.trim().replace(/^export\s+/, '').match(/^(BOARD_STRESS_HOST|BOARD_STRESS_ROOT)\s*=(.*)$/)).filter(Boolean)
  .map(([, k, v]) => [k, (/^\s*["']/.test(v) ? v : v.split(/\s#/)[0]).trim().replace(/^(["'])(.*)\1$/, '$2')]));
const NAMES = new Set(['BOARD_STRESS_HOST', 'BOARD_STRESS_ROOT'].map(k => (process.env[k] || LOCAL[k] || '').trim()));
const DATA = fileURLToPath(new URL('../work/data', import.meta.url));
for (const p of (process.env.BOARD_SSH_CONFIG_SEARCH || '<data>/net/ssh_config;<data>/ssh_config').split(';').map(s => s.trim()).filter(Boolean))
  for (const f of globSync(home(p.replaceAll('<data>', DATA)))) for (const l of readText(f).split('\n')) {
    const w = l.split('#')[0].trim().split(/\s+/);
    if (w.length > 1 && ['host', 'hostname', 'hostkeyalias'].includes(w[0].toLowerCase())) w.slice(1).filter(v => !/[*?!]/.test(v)).forEach(v => NAMES.add(v));
  }
const PRIVATE = ['\\bi-0(?!123456789abcdef0)[0-9a-f]{8,17}\\b', 'STRESS SERVER', ...[...NAMES].filter(v => /[-_./\d]/.test(v)).sort()
  .map(v => '(?<![\\w.-])' + v.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + '(?![\\w-])')].join('|');

const failed = await runTests(page, [
  ['B5 a fresh install: Compute shows This computer (cores, memory, what runs) and Add a server; nothing else speaks of servers', async () => {
    await page.goto(board);
    const s0 = await api();
    assert.equal(s0.j.mock, true, 'the scratch dashboard runs with BOARD_COMPUTE_MOCK=1 (nothing real is contacted)');
    for (const t of s0.j.targets) await api('/remove', { id: t.id });          // (a fresh install: no server)
    await settings();
    const c = await js(`(()=>{const s=document.querySelector('${SETP} #set-compute');return {text:s.innerText,local:s.querySelector('.cp-local span').textContent,servers:s.querySelectorAll('.cp-server').length,
      dialog:document.querySelector('${SETP}').innerText};})()`);
    const m = (await api()).j.machine;
    assert.ok(c.local.includes(m.cores + ' cores') && c.local.includes(m.memory_gb + ' GB') && /idle|running/.test(c.local), 'This computer: ' + c.local);
    assert.equal(c.servers, 0, 'no server row');
    assert.deepEqual(c.dialog.match(/server/gi), ['SERVER'], 'Settings speaks of servers only in ADD A SERVER: ' + JSON.stringify(c.dialog.match(/.{0,30}server.{0,10}/gi)));
    await page.shot('compute-fresh');
    await closeAll();
    await js(`BoardViewer.setWs('analysis')`); await until(`!!document.querySelector('#gz .lgrip')`, 'Analysis with its forces on the model', 60000);
    assert.doesNotMatch(await js(`document.getElementById('ws-analysis').innerText`), /server/i, 'Analysis speaks of no server');
    await runPopup();
    await until(`!!document.querySelector('dialog.cp-run[open] #cp-start')`, 'the run pop-up', 20000);
    const d = await js(`(()=>{const d=document.querySelector('dialog.cp-run[open]');return {text:d.innerText,targets:[...d.querySelectorAll('input[name=cp-target]')].map(i=>i.value),checked:d.querySelector('input[name=cp-target]:checked').value,spent:!!d.querySelector('#cp-spent'),est:d.querySelector('#cp-est').textContent};})()`);
    assert.deepEqual(d.targets, ['local'], 'only This computer: ' + d.targets);
    assert.equal(d.checked, 'local', 'This computer by default');
    assert.ok(!d.spent && !/server|\$/i.test(d.text), 'no server, no money on this computer: ' + d.text);
    assert.ok(/about|unknown/.test(d.est), 'an estimate: ' + d.est);
    await closeAll();
  }],
  ['B3 an SSH server added in its pop-up: its token stays out of the page, the answers and the server list; its test contacts nothing here; removed again', async () => {
    await settings();
    await press(`document.querySelector('${SETP} [data-cp=add]')`, 'ADD A SERVER'); await until(`!!document.querySelector('${FORM}')`, 'the server pop-up');
    await fill(FORM, 'name', 'Remote box'); await choose(`${FORM} [name=kind]`, 'ssh');
    await fill(FORM, 'host', 'build.example.invalid'); await fill(FORM, 'user', 'runner'); await fill(FORM, 'key', '~/.ssh/id_ed25519');
    await fill(FORM, 'usd_h', '0.5'); await fill(FORM, 'token', TOKEN);
    await press(`document.querySelector('${FORM} [type=submit]')`, 'ADD');
    await until(`!document.querySelector('dialog.cp-dialog') && !!(${row('Remote box')})`, 'its row in Settings', 15000);
    const s = await api(), t = s.j.targets.find(x => x.name === 'Remote box');
    assert.ok(t && t.token === true && !JSON.stringify(s.j).includes(TOKEN), 'the answer says a token is kept, never the token');
    assert.ok(!(await js(`document.documentElement.outerHTML.includes(${JSON.stringify(TOKEN)})`)), 'the token is nowhere in the page');
    await press(`${row('Remote box')}.querySelector('[data-cp=test]')`, 'Test');
    await until(`/not contacted/.test(${row('Remote box')}?.innerText||'')`, 'the test reaches nothing on a mock dashboard', 15000);
    await press(`${row('Remote box')}.querySelector('[data-cp=edit]')`, 'its edit');
    await until(`!!document.querySelector('dialog.cp-dialog[open] .cp-remove')`, 'its pop-up');
    await press(`document.querySelector('dialog.cp-dialog[open] .cp-remove')`, 'REMOVE');
    await until(`!!document.querySelector('dialog.bd-confirm[open]')`, 'the question');
    await press(`document.querySelector('dialog.bd-confirm[open] [data-bd-ok]')`, 'Remove');
    await until(`!document.querySelector('dialog.cp-dialog') && !(${row('Remote box')})`, 'removed', 15000);
    await closeAll();
  }],
  ['B3 a mock server: added with its cost per hour, cap and what it cost before; tested; started and stopped from its row', async () => {
    await settings();
    await press(`document.querySelector('${SETP} [data-cp=add]')`, 'ADD A SERVER'); await until(`!!document.querySelector('${FORM}')`, 'the server pop-up');
    await fill(FORM, 'name', 'Mock box'); await choose(`${FORM} [name=kind]`, 'mock');
    await fill(FORM, 'mock_case_s', '3'); await fill(FORM, 'usd_h', '3.6'); await fill(FORM, 'cap_usd', '5'); await fill(FORM, 'spent_before_usd', '0.5'); await fill(FORM, 'slots', '2');
    await page.shot('compute-add-server');
    await press(`document.querySelector('${FORM} [type=submit]')`, 'ADD');
    await until(`!document.querySelector('dialog.cp-dialog') && !!(${row('Mock box')})`, 'its row', 15000);
    const r = await js(`${row('Mock box')}.innerText`);
    assert.ok(r.includes('$3.60/h') && r.includes('$0.50 of $5.00') && /stopped/.test(r), 'its cost per hour, its spending against its cap, its state: ' + r);
    await press(`${row('Mock box')}.querySelector('[data-cp=test]')`, 'Test');
    await until(`/Answers \\(mock\\)/.test(${row('Mock box')}?.innerText||'')`, 'it answers', 15000);
    await press(`${row('Mock box')}.querySelector('[data-cp=power]')`, 'Start');
    await until(`/running/.test(${row('Mock box')}?.innerText||'')`, 'started', 15000);
    await press(`${row('Mock box')}.querySelector('[data-cp=power]')`, 'Stop');
    await until(`/stopped/.test(${row('Mock box')}?.innerText||'')`, 'stopped', 15000);
    await page.shot('compute-settings');
    await closeAll();
  }],
  ['B4 the stress run: where it runs, the estimate and the spending; the mock server started for it and stopped after; its target and progress in Analysis and as a task', async () => {
    await runPopup();
    await until(`!!document.querySelector('dialog.cp-run[open] #cp-start')`, 'the run pop-up', 20000);
    assert.equal(await js(`document.querySelector('dialog.cp-run[open] input[name=cp-target]:checked').value`), 'local', 'This computer by default');
    await press(`[...document.querySelectorAll('dialog.cp-run[open] .cp-t')].find(l=>l.querySelector('b').textContent==='Mock box')`, 'the mock server');
    await until(`!!document.querySelector('dialog.cp-run[open] #cp-spent')`, 'its spending', 5000);
    const d = await js(`(()=>{const d=document.querySelector('dialog.cp-run[open]');return {spent:d.querySelector('#cp-spent').textContent,est:d.querySelector('#cp-est').textContent,text:d.innerText,cases:d.querySelector('#cp-case').textContent};})()`);          // (12 Dec: a named run of this case: its case is a line, no choice)
    assert.match(d.spent, /\$0\.50 of the \$5\.00 cap/, 'the spending so far against the cap: ' + d.spent);
    assert.match(d.est, /about .+ · \$\d/, 'the estimated time and cost: ' + d.est);
    assert.match(d.text, /started for the run, stopped after it/, 'it says the server starts and stops with the run');
    await page.shot('compute-run-dialog');
    const s0 = (await api()).j, before = s0.targets.find(t => t.name === 'Mock box'), old = new Set(s0.runs.map(r => r.run));
    await press(`document.querySelector('dialog.cp-run[open] #cp-start')`, 'START');
    await until(`!document.querySelector('dialog.cp-run')`, 'the pop-up closes', 10000);
    let seen = null, busy = false, job = null;
    for (let i = 0; i < 160 && !(seen && busy); i++) {
      const s = await api(); const t = s.j.targets.find(x => x.name === 'Mock box'); if (t && t.busy && t.power === 'running') busy = true;
      job = job || (s.j.runs.find(r => !old.has(r.run)) || {}).job || null;
      const live = await js(`(document.getElementById('stress-live')||{}).innerText||''`), task = job && await js(`(BoardWork.tasks()||[]).find(t=>(t.jobs||[]).includes(${JSON.stringify(job)}))||null`);
      if (/on Mock box/.test(live) && /of \d+ cases/.test(live) && task && task.target === 'Mock box') seen = { live, task };
      await sleep(250);
    }
    assert.ok(busy, 'the mock server ran for the run');
    assert.ok(seen, 'Analysis and the task show where it runs and how far it is');
    assert.equal(seen.task.ws, 'analysis', 'its task is on the Analysis tab');
    await page.shot('compute-running');
    await until(`(BoardWork.tasks()||[]).some(t=>(t.jobs||[]).includes(${JSON.stringify(job)}) && t.state==='done')`, 'this run ends as done', 90000);
    const after = (await api()).j, t = after.targets.find(x => x.name === 'Mock box'), run = after.runs.find(r => r.job === job);
    assert.equal(t.power, 'stopped', 'the server is stopped after the run');
    assert.ok(run.state === 'done' && run.server_stopped === true && run.target_name === 'Mock box', 'the record: done, its server stopped: ' + JSON.stringify(run));
    assert.ok(run.usd > 0 && t.spent_usd >= before.spent_usd, 'the run cost something and the spending counts it: ' + run.usd + ' · ' + before.spent_usd + ' -> ' + t.spent_usd);
    assert.ok(await js(`/Mock box/.test(document.getElementById('pane-activity').innerText)`), 'Activity lists it');
  }],
  ['B4 the cap: a server at its cap cannot be chosen, and a run sent anyway is refused', async () => {
    await settings();
    await press(`${row('Mock box')}.querySelector('[data-cp=edit]')`, 'its edit'); await until(`!!document.querySelector('${FORM}')`, 'its pop-up');
    await fill(FORM, 'cap_usd', '0.5');
    await press(`document.querySelector('${FORM} [type=submit]')`, 'SAVE');
    await until(`!document.querySelector('dialog.cp-dialog') && /of \\$0\\.50/.test(${row('Mock box')}?.innerText||'')`, 'the new cap', 15000);
    await closeAll();
    await runPopup(); await until(`!!document.querySelector('dialog.cp-run[open] #cp-start')`, 'the run pop-up', 20000);
    const o = await js(`(()=>{const l=[...document.querySelectorAll('dialog.cp-run[open] .cp-t')].find(l=>l.querySelector('b').textContent==='Mock box');return {off:l.querySelector('input').disabled,why:l.querySelector('small').textContent};})()`);
    assert.ok(o.off && /cap is reached/.test(o.why), 'not to be chosen: ' + JSON.stringify(o));
    await closeAll();
    const id = (await api()).j.targets.find(x => x.name === 'Mock box').id;
    const r = await api('/run', { study: 'board', scope: 'case', case: 'LC1', runs: ['front'], target: id });
    assert.ok(r.status === 400 && /cap/.test(r.j.error), 'refused: ' + JSON.stringify(r));
    await api('/remove', { id });
  }],
  ['B5 no answer and no page carries the board\'s own server', async () => {
    const u = await js(`fetch('/api/usage').then(r=>r.json())`);
    assert.ok(!('server' in u) && !JSON.stringify(u).includes('aws'), 'usage has no server or AWS part');
    const code = `[...document.querySelectorAll('script:not([type="application/json"]):not([type="application/octet-stream"]),style')].map(e=>e.textContent).join('\\n')`;
    assert.ok(!(await js(`new RegExp(${JSON.stringify(PRIVATE)}).test(${code})`)), 'the page\'s code names no private server (an instance id other than the example, its name, the old usage line)');
  }],
]);
await page.close();
process.exit(failed ? 1 : 0);
