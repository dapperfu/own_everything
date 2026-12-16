// check_ux_task_click.mjs (12 Dec 2026, NEXT 5.8) — a click on a task's compact item (Assembly: a task whose parts this step does not show) is never
// lost. Every tasks update (a running task's 'now' line changes every few seconds) dropped the item for a frame and made it anew from HTML: a press
// and its release then fell on two different elements (no click: the card did not open) or the release fell on the canvas. A task is added to the
// page's own task list (no server data is changed), on the rail the first assembly step does not show; real pointer input throughout.
//   K1 a tasks update keeps the item: the same element, its words changed in place, never hidden for a frame
//   K2 a press, a tasks update, the release: the card opens
//   K3 with the pointer on the list, a new task does not push the item under it; the new item comes once the pointer has left
//   K4 a task's circle on the model (Design): a press, a progress update while the button is down, the release: the card opens, and the circle is the
//      same element throughout, never hidden for a frame (every progress update removed all circles and made them anew, hidden until the next frame)
//   K5 an open card: a press on its close button, a progress update, the release: the card closes (every such update wrote the open cards anew, their
//      buttons with them); an update that comes during a press shows once the press ends
//   K6 (13 Dec) Activity: a press on a RUNNING row, a progress update while the button is down, the release: the row's task opens, the row is the same
//      element throughout (never removed, replaced or hidden for a frame) and the update shows once the press ends; a new task during a press does not
//      push the row from under it (its row comes after the release); a press on a DONE row while another task finishes on top of it opens the row pressed
//      (RUNNING and DONE were written anew from HTML on every tasks update)
//   node v10/study/check_ux_task_click.mjs <scratch-dashboard-url>      (never :8765; UX_ASM_PART, UX_DESIGN_PART choose the parts)
import assert from 'node:assert/strict';
import { launch, runTests, sleep } from './ux_cdp.mjs';

const base0 = process.argv[2];
if (!base0) { console.error('usage: check_ux_task_click.mjs <dashboard-url>'); process.exit(2); }
if (/:8765\b/.test(base0)) { console.error('REFUSED: :8765 is the live dashboard; run against a scratch copy'); process.exit(2); }
const base = base0.replace(/\/+$/, '');
const page = await launch({ width: 1440, height: 900 });
const { js, until } = page;
const A = 'tcheck_click_a', B = 'tcheck_click_b', PART = process.env.UX_ASM_PART || 'rail_fl', TITLE = 'Check the click lands';
const item = id => `#wtl [data-task="${id}"]`;
const add = (id, title, first) => js(`(()=>{const T=BoardWork.tasks();if(!T.some(t=>t.id===${JSON.stringify(id)}))T[${first ? "'unshift'" : "'push'"}]({id:${JSON.stringify(id)},title:${JSON.stringify(title)},ws:'assembly',parts:[${JSON.stringify(PART)}],now:'Watching the item',state:'running',since:Date.now()/1000});BoardWork.refresh()})()`);
const update = (id, now) => js(`(()=>{const t=BoardWork.tasks().find(t=>t.id===${JSON.stringify(id)});t.now=${JSON.stringify(now)};BoardWork.refresh()})()`);
const drop = () => js(`(()=>{const T=BoardWork.tasks();for(let i=T.length-1;i>=0;i--)if(/^tcheck_click_/.test(T[i].id))T.splice(i,1);BoardWork.refresh()})()`);
const rect = sel => js(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});if(!e||e.closest('[hidden]'))return null;const r=e.getBoundingClientRect();return r.width?{x:r.x+r.width/2,y:r.y+r.height/2,top:Math.round(r.top),left:Math.round(r.left)}:null})()`);
const cardOpen = () => js(`document.querySelector('.wcard:not(.prev) h4')?.textContent===${JSON.stringify(TITLE)}`);

await page.goto(base + '/p/folding-board/');          // (13 Dec: the board at its project path; '/' opens the Projects page)
await until('window.BoardWork && BoardWork.live()', 'the page live', 90000);
const r = await page.box('#rail [data-ws="assembly"]'); await page.click(r.x, r.y);
await until(`BoardViewer.ws()==='assembly'`, 'the Assembly tab');
await add(A, TITLE);
await until(`(()=>{const e=document.querySelector(${JSON.stringify(item(A))});return e&&e.getBoundingClientRect().width>0})()`, 'the compact item', 30000);
assert.equal(await js(`!!BoardViewer.anchor(${JSON.stringify(PART)})`), false, 'its part is not shown in this step (else this check proves nothing): ' + PART);

const failed = await runTests(page, [
  ['K1 a tasks update keeps the compact item: the same element, its words changed in place, never hidden for a frame', async () => {
    await js(`(()=>{window.__kItem=document.querySelector(${JSON.stringify(item(A))});window.__kGone=0;const w=()=>{const e=document.querySelector(${JSON.stringify(item(A))});if(!e||e!==window.__kItem||e.closest('[hidden]'))window.__kGone++;if(window.__kWatch)requestAnimationFrame(w)};window.__kWatch=1;w()})()`);
    for (let i = 1; i <= 3; i++) { await update(A, 'Checking screw ' + i); await sleep(250); }
    const g = await js(`(()=>{window.__kWatch=0;const e=document.querySelector(${JSON.stringify(item(A))});return {same:e===window.__kItem,gone:window.__kGone,words:e&&e.querySelector('small').textContent,title:e&&e.title}})()`);
    assert.equal(g.gone, 0, 'the item was dropped or replaced in ' + g.gone + ' frames');
    assert.ok(g.same, 'the same element after three updates');
    assert.equal(g.words, 'Checking screw 3', 'its now line updated in place'); assert.match(g.title, /Checking screw 3/);
  }],
  ['K2 a press, a tasks update while the button is down, the release: the card opens', async () => {
    const b = await rect(item(A)); assert.ok(b, 'the item on screen');
    await page.mouse('mouseMoved', b.x, b.y); await sleep(200);
    await page.mouse('mousePressed', b.x, b.y, { button: 'left', buttons: 1, clickCount: 1 });
    await update(A, 'Checking the next screw');
    await sleep(120);
    await page.mouse('mouseReleased', b.x, b.y, { button: 'left', buttons: 0, clickCount: 1 });
    await until(`document.querySelector('.wcard:not(.prev) h4')?.textContent===${JSON.stringify(TITLE)}`, 'its card (the click was lost)', 5000);
    await page.key('Escape'); await until(`!document.querySelector('.wcard:not(.prev)')`, 'the card closed');
  }],
  ['K3 the pointer on the list: a new task does not push the item under it; the new item comes once the pointer has left', async () => {
    const b = await rect(item(A)); assert.ok(b, 'the item on screen');
    await page.mouse('mouseMoved', b.x, b.y); await sleep(200);
    await add(B, 'Another task above it', true); await sleep(400);
    const still = await rect(item(A));
    assert.deepEqual([still.top, still.left], [b.top, b.left], 'the item under the pointer moved: ' + JSON.stringify([b, still]));
    assert.equal(await rect(item(B)), null, 'the new item waits while the pointer is on the list');
    await page.click(still.x, still.y);
    await until(`document.querySelector('.wcard:not(.prev) h4')?.textContent===${JSON.stringify(TITLE)}`, 'the card of the item that was aimed at', 5000);
    await page.key('Escape');
    const v = await page.box('#view'); await page.mouse('mouseMoved', v.x + v.width * 0.6, v.y + v.height * 0.6);
    await until(`(()=>{const e=document.querySelector(${JSON.stringify(item(B))});return e&&e.getBoundingClientRect().width>0})()`, 'the new item, once the pointer has left', 5000);
    await drop();
    assert.ok(!(await cardOpen()), 'no card left open');
  }],
  ['K4 a task\'s circle on the model: a press, a progress update while the button is down, the release: the card opens; the circle stays the same element', async () => {
    const C = 'tcheck_click_c', CT = 'Check the circle click', DPART = process.env.UX_DESIGN_PART || 'deck_r', ring = `.wmb[data-mk="k:${C}"]`;
    const d = await page.box('#rail [data-ws="design"]'); await page.click(d.x, d.y);
    await until(`BoardViewer.ws()==='design'`, 'the Design tab');
    await js(`(()=>{const T=BoardWork.tasks();if(!T.some(t=>t.id===${JSON.stringify(C)}))T.push({id:${JSON.stringify(C)},title:${JSON.stringify(CT)},ws:'design',parts:[${JSON.stringify(DPART)}],now:'Watching the circle',state:'running',progress:0.4,since:Date.now()/1000});BoardWork.refresh()})()`);
    await until(`(()=>{const e=document.querySelector(${JSON.stringify(ring)});return e&&!e.hidden&&e.getBoundingClientRect().width>0})()`, 'the task circle on ' + DPART, 30000);
    await sleep(300);          // (placed: the next frames keep it where it is)
    for (let i = 1; i <= 2; i++) {
      const b = await rect(ring); assert.ok(b, 'the circle on screen');
      await page.mouse('mouseMoved', b.x, b.y); await sleep(250);
      await js(`(()=>{window.__kRing=document.querySelector(${JSON.stringify(ring)});window.__kGone=0;window.__kWatch=1;const w=()=>{const e=document.querySelector(${JSON.stringify(ring)});if(!e||e!==window.__kRing||e.hidden)window.__kGone++;if(window.__kWatch)requestAnimationFrame(w)};w()})()`);
      await page.mouse('mousePressed', b.x, b.y, { button: 'left', buttons: 1, clickCount: 1 });
      await js(`(()=>{const t=BoardWork.tasks().find(t=>t.id===${JSON.stringify(C)});t.progress=+(t.progress+0.05).toFixed(2);t.now='Moving the edge, pass ${i}';BoardWork.refresh()})()`);
      await sleep(120);
      await page.mouse('mouseReleased', b.x, b.y, { button: 'left', buttons: 0, clickCount: 1 });
      await until(`document.querySelector('.wcard:not(.prev) h4')?.textContent===${JSON.stringify(CT)}`, 'its card (pass ' + i + ': the click was lost)', 5000);
      const g = await js(`(()=>{window.__kWatch=0;const e=document.querySelector(${JSON.stringify(ring)});return {same:e===window.__kRing,gone:window.__kGone,glyph:e&&e.querySelector('b').textContent}})()`);
      assert.equal(g.gone, 0, 'the circle was removed, replaced or hidden in ' + g.gone + ' frames');
      assert.ok(g.same, 'the same circle after the update');
      assert.equal(g.glyph, Math.round((0.4 + 0.05 * i) * 100) + '%', 'its progress changed in place');
      await page.key('Escape'); await until(`!document.querySelector('.wcard:not(.prev)')`, 'the card closed');
    }
  }],
  ['K5 an open card: a press on its close button, a progress update while the button is down, the release: the card closes; an update during a press shows once it ends', async () => {
    const C = 'tcheck_click_c', CT = 'Check the circle click', ring = `.wmb[data-mk="k:${C}"]`, x = `.wcard[data-card="k:${C}"] [data-c="close"]`;
    const b = await rect(ring); assert.ok(b, 'the circle on screen (K4 made it)');
    await page.click(b.x, b.y);
    await until(`document.querySelector('.wcard:not(.prev) h4')?.textContent===${JSON.stringify(CT)}`, 'its card');
    await sleep(300);
    const xb = await rect(x); assert.ok(xb, 'the card\'s close button');
    await page.mouse('mouseMoved', xb.x, xb.y); await sleep(200);
    await page.mouse('mousePressed', xb.x, xb.y, { button: 'left', buttons: 1, clickCount: 1 });
    await js(`(()=>{const t=BoardWork.tasks().find(t=>t.id===${JSON.stringify(C)});t.progress=0.6;t.now='Moving the edge, the last pass';BoardWork.refresh()})()`);          // (its progress changes: the circles and the open cards are written again)
    await sleep(120);
    await page.mouse('mouseReleased', xb.x, xb.y, { button: 'left', buttons: 0, clickCount: 1 });
    await until(`!document.querySelector('.wcard:not(.prev)')`, 'the card closed (the click on its close button was lost)', 5000);
    await sleep(300);
    const c2 = await rect(ring); await page.click(c2.x, c2.y);          // (and an update that comes during a press shows once the press ends)
    await until(`document.querySelector('.wcard:not(.prev) h4')?.textContent===${JSON.stringify(CT)}`, 'its card again');
    const w = await rect(`.wcard[data-card="k:${C}"] .wnow`); assert.ok(w, 'the card\'s now line');
    await page.mouse('mouseMoved', w.x, w.y); await page.mouse('mousePressed', w.x, w.y, { button: 'left', buttons: 1, clickCount: 1 });
    await js(`(()=>{const t=BoardWork.tasks().find(t=>t.id===${JSON.stringify(C)});t.progress=0.65;t.now='Checking the edge';BoardWork.refresh()})()`);
    await sleep(150);
    await page.mouse('mouseReleased', w.x, w.y, { button: 'left', buttons: 0, clickCount: 1 });
    await until(`document.querySelector('.wcard:not(.prev) .wnow')?.textContent==='Checking the edge'`, 'the card shows the update once the press ends', 3000);
    await page.key('Escape'); await until(`!document.querySelector('.wcard:not(.prev)')`, 'the card closed');
    await drop();
  }],
  ['K6 Activity: a press on a RUNNING row, a progress update while the button is down, the release: its task opens; the same row throughout; a new task or a task finishing during a press does not move the row pressed', async () => {
    const D = 'tcheck_click_d', DT = 'Check the Activity row click', E = 'tcheck_click_e', F = 'tcheck_click_f', FT = 'Check the done row click', G = 'tcheck_click_g';
    const row = id => `#ag-run-b .atk[data-task="${id}"]`, drow = id => `#ag-done-b .atk[data-task="${id}"]`, t0 = Math.floor(Date.now() / 1000);
    const put = (t, first) => js(`(()=>{const T=BoardWork.tasks(),t=${JSON.stringify(t)};if(!T.some(x=>x.id===t.id))T[${first ? "'unshift'" : "'push'"}](t);BoardWork.refresh()})()`);
    const visible = sel => until(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});if(!e||e.closest('[hidden]')||!e.getBoundingClientRect().height)return false;e.scrollIntoView({block:'center'});return true})()`, 'shown: ' + sel, 20000);
    const group = async k => {          // (11 Dec: an icon opens only its group) the group by its icon in ACTIVITY's header, real pointer input
      const g = k === 'run' ? 'ag-run' : 'ag-done';
      if (await js(`(()=>{const g=document.getElementById('${g}');return g.open&&g.getClientRects().length>0&&getComputedStyle(g).display!=='none'&&getComputedStyle(document.getElementById('pane-activity')).display!=='none'})()`)) return;
      const ic = await rect(`#sneeds [data-need="${k}"]`); assert.ok(ic, 'the ' + k + ' icon'); await page.click(ic.x, ic.y);
    };
    const watch = sel => js(`(()=>{window.__kRow=document.querySelector(${JSON.stringify(sel)});window.__kGone=0;window.__kWatch=1;const w=()=>{const e=document.querySelector(${JSON.stringify(sel)});if(!e||e!==window.__kRow||e.closest('[hidden]'))window.__kGone++;if(window.__kWatch)requestAnimationFrame(w)};w()})()`);
    const press = async (b, during) => {
      await page.mouse('mouseMoved', b.x, b.y); await sleep(200);
      await page.mouse('mousePressed', b.x, b.y, { button: 'left', buttons: 1, clickCount: 1 });
      await during(); await sleep(120);
      const mid = await rect(during.sel);
      await page.mouse('mouseReleased', b.x, b.y, { button: 'left', buttons: 0, clickCount: 1 });
      return mid;
    };
    await put({ id: D, title: DT, ws: 'design', parts: [], now: 'Watching the row', state: 'working', progress: 0.3, since: t0 - 60 }, true);
    await group('run'); await visible(row(D)); await sleep(300);
    for (let i = 1; i <= 2; i++) {          // a progress update while the button is down
      const b = await rect(row(D)); assert.ok(b, 'the RUNNING row on screen');
      await watch(row(D));
      const upd = async () => js(`(()=>{const t=BoardWork.tasks().find(t=>t.id===${JSON.stringify(D)});t.progress=+(t.progress+0.1).toFixed(2);t.now='Reading pass ${i}';BoardWork.refresh()})()`); upd.sel = row(D);
      await press(b, upd);
      await until(`document.querySelector('.wcard:not(.prev) h4')?.textContent===${JSON.stringify(DT)}`, 'its card (pass ' + i + ': the click on the RUNNING row was lost)', 5000);
      await until(`document.querySelector(${JSON.stringify(row(D) + ' small')})?.textContent==='Reading pass ${i}'`, 'the row shows the update once the press ends', 3000);
      const g = await js(`(()=>{window.__kWatch=0;const e=document.querySelector(${JSON.stringify(row(D))});return {same:e===window.__kRow,gone:window.__kGone,pct:e&&e.querySelector('.atk-w i')?.textContent}})()`);
      assert.equal(g.gone, 0, 'the row was removed, replaced or hidden in ' + g.gone + ' frames');
      assert.ok(g.same, 'the same row element after the update');
      assert.equal(g.pct, Math.round((0.3 + 0.1 * i) * 100) + '%', 'its progress changed in place');
      await page.key('Escape'); await until(`!document.querySelector('.wcard:not(.prev)')`, 'the card closed');
    }
    {          // a new task while the button is down: its row would come above and push the row pressed from under the pointer
      const b = await rect(row(D)); assert.ok(b, 'the RUNNING row on screen');
      const add = async () => put({ id: E, title: 'Another task above it', ws: 'design', parts: [], now: 'Starting', state: 'working', progress: 0.1, since: t0 }, true); add.sel = row(D);
      const mid = await press(b, add);
      assert.deepEqual([mid && mid.top, mid && mid.left], [b.top, b.left], 'the row under the press moved: ' + JSON.stringify([b, mid]));
      await until(`document.querySelector('.wcard:not(.prev) h4')?.textContent===${JSON.stringify(DT)}`, 'the card of the row pressed (a new task during the press)', 5000);
      await until(`!!document.querySelector(${JSON.stringify(row(E))})`, 'the new task\'s row, once the press has ended', 3000);
      await page.key('Escape'); await until(`!document.querySelector('.wcard:not(.prev)')`, 'the card closed');
    }
    {          // DONE: a press on a finished task's row while another task finishes (the newest comes first, on top of it)
      await put({ id: F, title: FT, ws: 'design', parts: [], now: 'Checked', result: 'Checked the row', state: 'done', since: t0 - 900, updated: t0 - 120, ended: t0 - 120 }, true);
      await group('done'); await visible(drow(F)); await sleep(300);
      const b = await rect(drow(F)); assert.ok(b, 'the DONE row on screen');
      await watch(drow(F));
      const fin = async () => put({ id: G, title: 'A task that just finished', ws: 'design', parts: [], now: 'Done', result: 'Finished', state: 'done', since: t0 - 300, updated: t0, ended: t0 }, true); fin.sel = drow(F);
      const mid = await press(b, fin);
      assert.deepEqual([mid && mid.top, mid && mid.left], [b.top, b.left], 'the DONE row under the press moved: ' + JSON.stringify([b, mid]));
      await until(`document.querySelector('.wcard:not(.prev) h4')?.textContent===${JSON.stringify(FT)}`, 'the card of the DONE row pressed (the click was lost)', 5000);
      await until(`!!document.querySelector(${JSON.stringify(drow(G))})`, 'the newly finished task\'s row, once the press has ended', 3000);
      const g = await js(`(()=>{window.__kWatch=0;return {same:document.querySelector(${JSON.stringify(drow(F))})===window.__kRow,gone:window.__kGone}})()`);
      assert.ok(g.same && g.gone === 0, 'the same DONE row throughout: ' + JSON.stringify(g));
      await page.key('Escape'); await until(`!document.querySelector('.wcard:not(.prev)')`, 'the card closed');
    }
    await drop();
  }],
]);
await page.close();
process.exit(failed ? 1 : 0);
