// check_ux_archive.mjs (12 Dec 2026) — D12: the Projects page gets an archive: archiving hides a project, and an 'Archived' list at the
// bottom restores it. On a scratch dashboard (never :8765), with two throwaway projects this check makes (never the owner's), real pointer clicks:
//   A1 every project row has the same one archive icon, named 'Archive <project>'
//   A2 a click on it: the row leaves the list, ARCHIVED at the bottom holds it with Restore; the server keeps it (archived), nothing else moved
//   A3 Restore: it is back in the list; the Archived list goes when it is empty
//   A4 a phone, dark: the rows and their archive icon fit (no sideways scroll), a 40 px target; the Archived list readable
// The two projects end archived (out of the way of the other checks). Pictures (UI_SCREENSHOTS): light and dark 1440x900, the phone dark.
//   node v10/study/check_ux_archive.mjs <scratch-dashboard-url>
import assert from 'node:assert/strict';
import { args, launch, runTests, sleep } from './ux_cdp.mjs';

const { base } = args('check_ux_archive.mjs');
const page = await launch({ width: 1440, height: 900 });
const { js } = page;
const LIB = `document.getElementById('library') && !document.getElementById('library').hidden && document.querySelector('#cards table')`;
const stamp = Date.now().toString(36).slice(-5).toUpperCase();
const names = ['Archive check ' + stamp + ' A', 'Archive check ' + stamp + ' B'];
let ids = [], token = '';
const rowOf = id => `document.querySelector('#cards table.lib-active tr[data-project="${id}"]')`;
const shelvedOf = id => `document.querySelector('#archived tr[data-project="${id}"]')`;
async function press(expr, what) {
  const at = await js(`(()=>{const e=${expr};if(!e)return null;e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect();return r.width?[r.x+r.width/2,r.y+r.height/2]:null;})()`);
  assert.ok(at, what + ': on screen'); await page.click(at[0], at[1]);
}
const listed = () => js(`fetch('/projects/list',{cache:'no-store'}).then(r=>r.json()).then(L=>Object.fromEntries(L.map(p=>[p.id,!!p.archived])))`);
async function theme(dark) { await js(`localStorage.setItem('folding-board-theme',${JSON.stringify(dark ? 'dark' : 'light')})`); await page.reload(LIB); }

await page.goto(base + '/projects', LIB);
token = await js(`document.querySelector('meta[name=project-token]').content`);
for (const name of names) ids.push(await js(`fetch('/projects',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':${JSON.stringify(token)}},body:JSON.stringify({name:${JSON.stringify(name)},provider:'claude'})}).then(r=>r.json()).then(j=>j.id)`));
await page.reload(LIB);
const failed = await runTests(page, [
  ['A1 every project row has the same one archive icon, named for its project', async () => {
    await page.until(`${rowOf(ids[0])} && ${rowOf(ids[1])}`, 'the two projects listed', 20000);
    const r = await js(`(()=>{const rows=[...document.querySelectorAll('#cards table.lib-active tbody tr')];return {rows:rows.length,
      icons:rows.map(t=>t.querySelectorAll('button.lib-archive').length),uses:[...new Set(rows.map(t=>t.querySelector('button.lib-archive svg')?.dataset.icon))],
      label:${rowOf(ids[0])}.querySelector('button.lib-archive')?.getAttribute('aria-label')}})()`);
    assert.ok(r.rows >= 2 && r.icons.every(n => n === 1), 'one archive icon per row: ' + JSON.stringify(r.icons));
    assert.deepEqual(r.uses, ['archive'], 'the same icon everywhere (the kit\'s, ui-kit.js)');
    assert.equal(r.label, 'Archive ' + names[0]);
    assert.equal(await js(`!!document.getElementById('archived')`), (await js(`fetch('/projects/list').then(r=>r.json()).then(L=>L.some(p=>p.archived))`)), 'an Archived list only when something is archived');
  }],
  ['A2 archiving hides it from the list; ARCHIVED at the bottom holds it with Restore; nothing else moved', async () => {
    const before = await listed();
    await press(`${rowOf(ids[0])}.querySelector('button.lib-archive')`, 'its archive icon');
    await page.until(`!${rowOf(ids[0])} && ${shelvedOf(ids[0])}`, 'moved to Archived', 15000);
    const after = await listed();
    assert.equal(after[ids[0]], true, 'the server keeps it archived');
    for (const id of Object.keys(before)) if (id !== ids[0]) assert.equal(after[id], before[id], 'nothing else moved: ' + id);
    const a = await js(`(()=>{const box=document.getElementById('archived'),cards=document.getElementById('cards');return {last:cards.lastElementChild===box,
      title:box.querySelector('h2').textContent,font:getComputedStyle(box.querySelector('h2')).fontFamily,upper:getComputedStyle(box.querySelector('h2')).textTransform,
      restore:box.querySelector('tr[data-project="${ids[0]}"] button')?.textContent.trim(),link:box.querySelector('tr[data-project="${ids[0]}"] a.card')?.getAttribute('href')}})()`);
    assert.ok(a.last, 'at the bottom'); assert.equal(a.title, 'Archived'); assert.match(a.font, /Gabarito/); assert.equal(a.upper, 'uppercase');
    assert.equal(a.restore, 'Restore'); assert.ok(a.link, 'it still opens');
    await press(`${rowOf(ids[1])}.querySelector('button.lib-archive')`, 'the second one');
    await page.until(`${shelvedOf(ids[1])}`, 'the second one archived', 15000);
    await js(`document.getElementById('archived').scrollIntoView({block:'center'})`); await sleep(300);
    await page.shot('archive-1-archived-light-1440x900');
  }],
  ['A3 Restore puts it back in the list; the Archived list goes when it is empty', async () => {
    await press(`${shelvedOf(ids[0])}.querySelector('button')`, 'Restore');
    await page.until(`${rowOf(ids[0])} && !${shelvedOf(ids[0])}`, 'back in the list', 15000);
    assert.equal((await listed())[ids[0]], false);
    await theme(true);
    await js(`document.getElementById('archived').scrollIntoView({block:'center'})`); await sleep(300);
    await page.shot('archive-2-restored-dark-1440x900');
    await theme(false);
    const others = await js(`fetch('/projects/list').then(r=>r.json()).then(L=>L.filter(p=>p.archived).map(p=>p.id))`);
    if (others.length === 1 && others[0] === ids[1]) {
      await press(`${shelvedOf(ids[1])}.querySelector('button')`, 'Restore the second');
      await page.until(`!document.getElementById('archived')`, 'no Archived list when nothing is archived', 15000);
    }
  }],
  ['A4 a phone, dark: rows and their archive icon fit, a 40 px target; the Archived list readable', async () => {
    for (const id of ids) await js(`fetch('/projects/archive',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':${JSON.stringify(token)}},body:JSON.stringify({id:${JSON.stringify(id)},archived:${id === ids[1]}})})`);
    await page.send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
    await theme(true);
    const m = await js(`(()=>{const b=${rowOf(ids[0])}.querySelector('button.lib-archive').getBoundingClientRect();return {w:b.width,h:b.height,right:b.right,
      vw:document.documentElement.clientWidth,over:document.documentElement.scrollWidth>document.documentElement.clientWidth+1,theme:document.documentElement.dataset.theme}})()`);
    assert.equal(m.theme, 'dark'); assert.ok(!m.over, 'no sideways scroll'); assert.ok(m.right <= m.vw, 'the icon on screen');
    assert.ok(m.w >= 40 && m.h >= 40, 'a 40 px target: ' + m.w + 'x' + m.h);
    await js(`document.getElementById('archived').scrollIntoView({block:'center'})`); await sleep(300);
    await page.shot('archive-3-phone-dark-390x844');
    await theme(false);
    await page.send('Emulation.clearDeviceMetricsOverride');
  }],
]);
for (const id of ids) await js(`fetch('/projects/archive',{method:'POST',headers:{'Content-Type':'application/json','X-Project-Token':${JSON.stringify(token)}},body:JSON.stringify({id:${JSON.stringify(id)},archived:true})})`).catch(() => {});
await page.close();
process.exit(failed ? 1 : 0);
