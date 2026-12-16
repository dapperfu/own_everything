// check_ux_slicer_profile.mjs (12 Dec 2026) — D11: only Cura (CuraEngine); the curaengine-slicer-api repository explains how anyone exports
// their own printer profile, and the platform carries those instructions. On a scratch dashboard
// (never :8765; nothing here starts Docker: Settings reads only the slicer's state file), real pointer clicks:
//   P1 the slicer setup box (Settings > WORKSHOP > CURA SLICING) holds the steps, folded: 'Your printer's Cura profile'; no paragraph; the box's
//      own buttons unchanged (the steps add none)
//   P2 opened: the three short steps from the slicer registry and the full guide in the slicer's repository (a new tab)
//   P3 a phone, dark: the steps fit the box (nothing runs off it)
// Pictures (UI_SCREENSHOTS): light and dark 1440x900, the phone dark 390x844, the steps open.
//   node v10/study/check_ux_slicer_profile.mjs <scratch-dashboard-url>
import assert from 'node:assert/strict';
import { FIXTURES, args, launch, runTests, sleep } from './ux_cdp.mjs';

const { base } = args('check_ux_slicer_profile.mjs');
const page = await launch({ width: 1440, height: 900 });
const { js } = page;
const BOX = `document.querySelector('dialog.setp[open] .slicer-setup')`, HOW = `${BOX}?.querySelector('details.slicer-profile')`;
async function press(expr, what) {
  const at = await js(`(()=>{const e=${expr};if(!e)return null;e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect();return r.width?[r.x+r.width/2,r.y+r.height/2]:null;})()`);
  assert.ok(at, what + ': on screen'); await page.click(at[0], at[1]);
}
async function openWorkshop() {
  await js(`BoardSettings.open('workshop',{focus:'cura'})`);
  await page.until(`${BOX}`, 'Settings at Workshop with the slicer box', 40000);
  await js(`${BOX}.scrollIntoView({block:'end'})`); await sleep(500);
}
async function closeSettings() { await js(`document.querySelector('dialog.setp[open] [data-dialog-close]')?.click()`); await page.until(`!document.querySelector('dialog.setp[open]')`, 'Settings closed', 8000); }
const READY = `document.readyState==='complete' && !!window.BoardSettings`;

await page.goto(base + '/p/' + FIXTURES.tray + '/', READY);
const failed = await runTests(page, [
  ['P1 the setup box holds the profile steps, folded, with no paragraph; the box keeps its own buttons', async () => {
    await openWorkshop();
    const b = await js(`(()=>{const d=${HOW};return d&&{open:d.open,summary:d.querySelector('summary').textContent,p:${BOX}.querySelectorAll('p').length,
      buttons:[...${BOX}.querySelectorAll('button,a.btn')].map(x=>x.textContent.trim()),phase:${BOX}.dataset.phase}})()`);
    assert.ok(b, 'the steps are in the box');
    assert.equal(b.open, false, 'folded'); assert.equal(b.summary, "How to create your printer's profile"); assert.equal(b.p, 0, 'no paragraph');          // (14 Dec)
    // (14 Dec) one switch in the slicer's head turns it on and off; the box's buttons only answer a question
    const own = { off: [], on: [], 'needs-consent': ['Download and set up', 'Not now'], error: ['Try again'], 'docker-missing': ['Get Docker', 'Check again'] }[b.phase];
    if (own) assert.deepEqual(b.buttons, own, 'the box\'s own buttons, nothing added');
    assert.ok(await js(`!!document.querySelector('dialog.setp[open] .shop-slicer .shop-head .shop-switch[role=switch]')`), 'its switch in the slicer\'s head');
    await page.shot('slicer-profile-1-folded-light-1440x900');
  }],
  ['P2 opened: the three steps (from the Clarvis README) and the GIF, shown in place (no link away)', async () => {
    await press(`${HOW}.querySelector('summary')`, 'the steps');
    await page.until(`${HOW}.open && ${HOW}.querySelector('img.slicer-gif')?.complete`, 'open, its GIF loaded', 15000);
    const s = await js(`(()=>{const d=${HOW},g=d.querySelector('img.slicer-gif');return {steps:[...d.querySelectorAll('ol li')].map(l=>l.textContent),
      gif:g&&{src:new URL(g.src).pathname,w:g.naturalWidth,alt:g.alt},links:d.querySelectorAll('a').length,seen:[...d.querySelectorAll('ol li')].every(l=>l.getBoundingClientRect().height>0)}})()`);
    assert.equal(s.steps.length, 3); assert.ok(s.seen, 'shown');
    assert.match(s.steps[0], /select your printer, then File › Save Universal Cura Project \(\.3mf\)/); assert.match(s.steps[1], /Add a printer here/);
    assert.match(s.steps[2], /Type its IP/);          // (14 Dec: the IP is asked when the printer is added; nothing is looked for on the Wi-Fi)
    assert.ok(s.steps.every(t => t.length <= 90), 'short lines');
    assert.ok(s.gif && s.gif.src === '/project-assets/cura-profile.gif' && s.gif.w === 400 && s.gif.alt, 'the GIF, served by the builder: ' + JSON.stringify(s.gif));
    assert.equal(s.links, 0, 'no link away');
    await js(`${BOX}.scrollIntoView({block:'end'})`); await sleep(300);
    await page.shot('slicer-profile-2-open-light-1440x900');
    await closeSettings();
    await js(`localStorage.setItem('folding-board-theme','dark')`); await page.reload(READY);
    await openWorkshop(); await press(`${HOW}.querySelector('summary')`, 'the steps'); await page.until(`${HOW}.open`, 'open', 5000);
    await js(`${BOX}.scrollIntoView({block:'end'})`); await sleep(300);
    await page.shot('slicer-profile-3-open-dark-1440x900');
    await closeSettings();
  }],
  ['P3 a phone, dark: the steps fit the box', async () => {
    await page.send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
    await page.reload(READY); await openWorkshop();
    await press(`${HOW}.querySelector('summary')`, 'the steps'); await page.until(`${HOW}.open`, 'open', 5000);
    const m = await js(`(()=>{const b=${BOX};return {over:b.scrollWidth>b.clientWidth+1,theme:document.documentElement.getAttribute('data-theme'),
      fit:[...b.querySelectorAll('details.slicer-profile li, details.slicer-profile img')].every(e=>{const r=e.getBoundingClientRect(),o=b.getBoundingClientRect();return r.right<=o.right+1&&r.left>=o.left-1})}})()`);
    assert.equal(m.theme, 'dark'); assert.ok(!m.over, 'nothing runs off the box'); assert.ok(m.fit, 'every step inside the box');
    await js(`${BOX}.scrollIntoView({block:'end'})`); await sleep(300);
    await page.shot('slicer-profile-4-open-dark-390x844');
    await js(`localStorage.setItem('folding-board-theme','light')`);
    await page.send('Emulation.clearDeviceMetricsOverride');
  }],
]);
await page.close();
process.exit(failed ? 1 : 0);
