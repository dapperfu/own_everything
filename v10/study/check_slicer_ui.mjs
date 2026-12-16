// check_slicer_ui.mjs (12 Dec) — the slicer's guided setup in the page (Settings > WORKSHOP > CURA SLICING), driven with real clicks on a scratch
// dashboard whose docker is the fake one (fake_docker.py): run it through slicer_ui_check.sh, which starts that dashboard; never against a
// dashboard that has the real Docker. (11 Dec) Enabling the slicer runs its whole installation for the user (the
// download, building it, where it goes, the running instance) as part of the program, never a one-off setup by hand. Off by default.
//   G1a off by default: one box, 'On this computer · off', the sizes said, ENABLE; nothing else runs
//   G1b Enable: Docker was stopped and is started; then it asks once before the download (the sizes), its step marked waiting
//   G1c Download and set up: the steps move (download done, image in progress), then all five done, 'running', its address; COMPUTE lists it
//   G1d a phone, dark: the steps in a column, readable; Disable ends 'off' and COMPUTE lists nothing
//   G1e a failed build: the image step failed, Docker's own reason and what to do, TRY AGAIN; no Docker: GET DOCKER (the official page), CHECK AGAIN
// Pictures (SLICER_SHOTS or UI_SCREENSHOTS): light 1440x900 at each step, dark 390x844 running, failed and missing.
//   node v10/study/check_slicer_ui.mjs <scratch-dashboard-url>      (FAKE_DOCKER_STATE and SLICER_FAKE_BIN as slicer_ui_check.sh sets them)
import assert from 'node:assert/strict';
import { readFileSync, writeFileSync, renameSync, existsSync } from 'node:fs';
import { FIXTURES, args, launch, runTests, sleep } from './ux_cdp.mjs';

const { base } = args('check_slicer_ui.mjs');
const STATE = process.env.FAKE_DOCKER_STATE, BIN = process.env.SLICER_FAKE_BIN;
assert.ok(STATE && BIN, 'run through slicer_ui_check.sh (a fake docker)');
const page = await launch({ shots: process.env.SLICER_SHOTS || process.env.UI_SCREENSHOTS });
const js = e => page.js(e), until = (e, what, ms = 60000) => page.until(e, what, ms);
const BOX = `document.querySelector('dialog.setp[open] .slicer-setup')`;
function docker(change) { const s = existsSync(STATE) ? JSON.parse(readFileSync(STATE, 'utf8')) : { daemon: true, images: [], containers: {}, calls: [] }; change(s); writeFileSync(STATE, JSON.stringify(s)); }
async function press(expr, what) {
  const at = await js(`(()=>{const e=${expr};if(!e)return null;e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect();return r.width?[r.x+r.width/2,r.y+r.height/2]:null;})()`);
  assert.ok(at, what + ': on screen'); await page.click(at[0], at[1]);
}
const button = label => `[...${BOX}.querySelectorAll('button,a.btn')].find(b=>b.textContent.trim()===${JSON.stringify(label)})`;
const SWITCH = `document.querySelector('dialog.setp[open] .shop-slicer .shop-head .shop-switch[role=switch]')`;          // (14 Dec: one switch, on and off)
const box = () => js(`(()=>{const b=${BOX};if(!b)return null;return {phase:b.dataset.phase,state:b.querySelector('.slicer-state')?.textContent,text:b.textContent,
  steps:[...b.querySelectorAll('.slicer-steps li')].map(l=>l.dataset.state),buttons:[...b.querySelectorAll('button,a.btn')].map(x=>x.textContent.trim()),
  link:b.querySelector('a.btn')?.href||'',cols:b.querySelector('.slicer-steps')?getComputedStyle(b.querySelector('.slicer-steps')).gridTemplateColumns.split(' ').length:0,
  over:b.scrollWidth>b.clientWidth+1};})()`);
async function openWorkshop() {
  await js(`BoardSettings.open('workshop',{focus:'cura'})`);
  await until(`${BOX}`, 'Settings at Workshop with the slicer box', 40000);
  await js(`${BOX}.scrollIntoView({block:'end'})`); await sleep(500);
}
async function snap(name) { await js(`${BOX}.scrollIntoView({block:'end'})`); await sleep(400); await page.shot(name); }
async function closeSettings() { await js(`document.querySelector('dialog.setp[open] [data-dialog-close]')?.click()`); await until(`!document.querySelector('dialog.setp[open]')`, 'Settings closed', 8000); }
async function computeRows() {
  await js(`BoardSettings.open('compute')`);
  await until(`document.querySelector('#set-compute .cp-local')`, 'Compute', 20000); await sleep(1500);
  const r = await js(`[...document.querySelectorAll('#set-compute .cp-service')].map(r=>r.textContent)`);
  await closeSettings(); return r;
}

docker(s => { s.daemon = false; s.build = 6; });
await page.goto(base + '/p/' + FIXTURES.tray + '/');
const failed = await runTests(page, [
  ['G1a off by default: the Slicer, Cura on this computer off, its switch off; nothing else runs', async () => {
    await openWorkshop();
    const b = await box();
    assert.equal(b.phase, 'off'); assert.equal(b.state, 'off');
    assert.equal(await js(`${BOX}.querySelectorAll('p').length`), 0, 'no paragraph (Settings: one short row per setting)');
    assert.deepEqual(b.buttons, [], 'no button: its switch');
    assert.equal(await js(`${SWITCH}?.getAttribute('aria-checked')`), 'false', 'its switch, off');
    assert.equal(await js(`document.querySelector('#set-panel-workshop .shop-slicer .shop-head h2')?.textContent`), 'Slicer', 'the slicer beside the printers');
    assert.equal(JSON.parse(readFileSync(STATE, 'utf8')).calls.length, 0, 'opening Settings never called docker');
    await snap('slicer-1-off-light-1440x900');
  }],
  ['G1b Enable starts the stopped Docker, then asks once before the download', async () => {
    await press(SWITCH, 'its switch');
    await until(`${BOX}?.dataset.phase==='needs-consent'`, 'the question before the download', 60000);
    const b = await box();
    assert.deepEqual(b.steps, ['done', 'waiting', 'todo', 'todo', 'todo']);
    assert.ok(/About 400 MB will download/.test(b.text) && /1 GB on disk/.test(b.text), b.text);
    assert.deepEqual(b.buttons, ['Download and set up', 'Not now']);
    assert.ok(JSON.parse(readFileSync(STATE, 'utf8')).daemon, 'Docker was started');
    await snap('slicer-2-asks-light-1440x900');
  }],
  ['G1c Download and set up: the steps move, then all five done, running, its address; Compute lists it', async () => {
    await press(button('Download and set up'), 'Download and set up');
    await until(`${BOX}?.dataset.phase==='building'`, 'building', 30000);
    const mid = await box();
    assert.deepEqual(mid.steps.slice(0, 3), ['done', 'done', 'active']);
    assert.equal(mid.state, 'setting up'); assert.deepEqual(mid.buttons, []);
    await snap('slicer-3-building-light-1440x900');
    await until(`${BOX}?.dataset.phase==='on'`, 'running', 60000);
    const b = await box();
    assert.deepEqual(b.steps, [], 'running: its state and its address, no steps');          // (14 Dec: less text)
    assert.equal(b.state, 'running'); assert.ok(/Cura_SteamEngine version 5\.6\.0 at http:\/\/127\.0\.0\.1:\d+/.test(b.text), b.text);
    assert.deepEqual(b.buttons, []);
    await snap('slicer-4-running-light-1440x900');
    await closeSettings();
    const rows = await computeRows();
    assert.ok(rows.length === 1 && /Slicer/.test(rows[0]) && /running/.test(rows[0]) && /127\.0\.0\.1:\d+/.test(rows[0]), rows);
  }],
  ['G1d a phone, dark: the steps in a column; Disable ends off and Compute lists nothing', async () => {
    await js(`localStorage.setItem('folding-board-theme','dark')`);
    await page.send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
    await page.reload(); await openWorkshop();
    const b = await box();
    assert.equal(b.phase, 'on'); assert.ok(!b.over, 'nothing runs off the box');
    assert.equal(await js(`document.documentElement.getAttribute('data-theme')`), 'dark');
    await snap('slicer-5-running-dark-390x844');
    await press(SWITCH, 'its switch');
    await until(`${BOX}?.dataset.phase==='off'`, 'off', 30000);
    assert.ok(/Stopped and removed/.test((await box()).text));
    await closeSettings();
    assert.deepEqual(await computeRows(), []);
  }],
  ['G1e a failed build says why and offers Try again; no Docker offers Get Docker and Check again', async () => {
    docker(s => { s.images = []; s.build = 'fail'; });
    await openWorkshop();
    await press(SWITCH, 'its switch');
    await until(`${BOX}?.dataset.phase==='error'`, 'the failure', 60000);
    let b = await box();
    assert.deepEqual(b.steps.slice(0, 3), ['done', 'done', 'failed']); assert.equal(b.cols, 1, 'its steps in one column (a phone)');
    assert.ok(/no space left on device/.test(b.text) && /free disk/.test(b.text), b.text);
    assert.deepEqual(b.buttons, ['Try again']); assert.equal(b.state, 'stopped');
    assert.ok(await js(`${BOX}.querySelector('.slicer-msg').getAttribute('role')==='alert'`), 'read out as an alert');
    await snap('slicer-6-failed-dark-390x844');
    await press(SWITCH, 'its switch'); await until(`${BOX}?.dataset.phase==='off'`, 'off', 30000);
    renameSync(BIN + '/docker', BIN + '/docker.away');
    try {
      await press(SWITCH, 'its switch');
      await until(`${BOX}?.dataset.phase==='docker-missing'`, 'no Docker', 30000);
      b = await box();
      assert.deepEqual(b.steps[0], 'failed');
      assert.deepEqual(b.buttons, ['Get Docker', 'Check again']);
      assert.ok(/^https:\/\/docs\.docker\.com\//.test(b.link), b.link);
      await snap('slicer-7-no-docker-dark-390x844');
    } finally { renameSync(BIN + '/docker.away', BIN + '/docker'); }
    await press(SWITCH, 'its switch'); await until(`${BOX}?.dataset.phase==='off'`, 'off', 30000);
    await js(`localStorage.setItem('folding-board-theme','light')`);
  }],
]);
await page.close();
process.exit(failed ? 1 : 0);
