// (12 Dec) Analysis: the left runs nothing itself; what creates or runs something (downloads aside) goes to the agent, attached to the chat. The forces
// are plain to grab and move on the 3D view, each with its whole patch, whose shape can be changed; a small bar over the 3D view (as X-ray's) runs that case
// directly, asks for the run's name first and shows when it will finish.
// (13 Dec) Simpler: no ALL CASES table (the selector shows one case at a time); on the left only text anyone without experience understands, no more than
// needed, then the scenarios. No RUN A NEW TEST or CREATE A NEW TEST buttons: the bar shows only once a patch was moved, and another test is asked in
// the chat. Cmd+Z / Ctrl+Z takes back every change in the 3D view.
// AN1 the left of Analysis runs nothing and asks nothing (no RUN STRESS TEST, no Send, no RUN A NEW TEST or CREATE A NEW TEST, on the left or at the top);
//     nothing is sent, nothing runs
// AN2 the forces are there to grab: each foot has a grip on the model (a move cursor over it) and one line on the left says so; a click takes the foot and
//     shows no bar; a real drag moves that foot on its own deck (x and z); then the bar shows over the 3D, under the display buttons where X-ray's bar is,
//     with that foot's numbers and RUN THIS CASE; the stress colours' line and the left say these loads are not run
// AN3 the patch: each foot's pad is drawn on the deck; while a foot is edited its four corners show; a real drag of a corner sizes the pad round the foot
//     (its size on the model and in the bar); a pad dragged past the hinge stops at its deck's end
// AN4 the bar: typed numbers move the foot and set its force; RESET brings the case's own loads back and, nothing moved, the bar goes; EXIT and Esc close
//     the bar and the moved loads stay
// AN5 RUN THIS CASE: Compute's pop-up (the dialog standard) asks for the run's name first (focused, filled in) and runs this case with the moved loads; This
//     computer is refused when it has less memory than a case needs (its reason shown, START off); on a mock server START runs it: the request carries the
//     moved feet exactly and the name, its task is titled with the name and runs in Analysis, its line says when it ends; the server stops after it
// AN6 a phone (390 x 844) with touch: a tap takes the foot; a touch drag from the grip moves it and shows the bar at the bottom of the 3D, inside it, its
//     every number (the pad's too); the foot taken and its force's number clear of it; one from a corner sizes the pad; nothing scrolls sideways
// AN7 a project's Analysis: a chip that carries what the owner points at goes to the chat (Add a load on a part); no chip that only starts a request (no
//     Request a calculation: the owner asks the chat); no form makes a revision from the panel
// (12 Dec, the checker's round) AN3 also: a small pad's corners are set off from the grip, so a drag from the grip moves the foot; a corner drag sizes by
// how far it moved. AN4 also: moved loads stay over a reload of the tab until RESET; a half's own case offers only the foot drawn on that half. AN5 also:
// the moved case's front half runs first and hands its hinge split to the rear; once the run ends it is shown by itself under RESULTS (its loads, its map,
// its name in the colours' line); taken again, its foot shows no bar (its loads ran); 'Original forces' brings the case's own back.
// AN8 the panel: SCENARIO and RESULTS heads (Gabarito, uppercase), no FORCES, no ALL CASES, no key line; RESULTS gives each half's strength against what it
//     needs (the least of the scenario's cases), PASS or FAIL and its weakest part (a click selects it)
// AN9 Cmd+Z / Ctrl+Z in the 3D view, real keys: a force dragged comes back and the bar goes; Cmd+Shift+Z and Ctrl+Y redo it (the bar back); a number typed in
//     the bar, RESET and a part hidden are taken back too, and the section cut; in a text field the keys keep their text meaning; with the scenario's list
//     focused they still undo the view
// Needs a scratch dashboard with BOARD_COMPUTE_MOCK=1 (ui_checks_all.sh, ui_serve.sh): only a mock server runs, nothing real is contacted. Real pointer
// input, real keys and real typing for what is under test. Pictures (UI_SCREENSHOTS): the bar and a moved pad (light), the run's pop-up (dark), the phone,
// the panel, an undone drag.
//   node v10/study/check_ux_analysis.mjs <scratch-dashboard-url>
import assert from 'node:assert/strict';
import { CMD, CTRL, SHIFT, FIXTURES, args, launch, runTests, sleep } from './ux_cdp.mjs';

const { base, board } = args('check_ux_analysis.mjs');          // (13 Dec: the board at its project path, /p/folding-board/)
const TRAY = FIXTURES.tray;
const page = await launch();
const js = e => page.js(e), until = (e, what, ms = 30000) => page.until(e, what, ms);
async function centre(expr, what) {
  const at = await js(`(()=>{const e=${expr};if(!e)return null;const r=e.getBoundingClientRect();return r.width||r.height?[r.x+r.width/2,r.y+r.height/2]:null;})()`);
  assert.ok(at, what + ': on screen'); return at;
}
async function press(expr, what) {
  await js(`(()=>{const e=${expr};if(e&&e.scrollIntoView)e.scrollIntoView({block:'nearest',inline:'nearest'});})()`);
  const at = await centre(expr, what); await page.click(at[0], at[1]);
}
async function drag(from, dx, dy, steps = 10) {                       // a real pointer drag: pressed, moved in steps, released
  await page.mouse('mouseMoved', from[0], from[1]); await sleep(120);
  await page.mouse('mousePressed', from[0], from[1], { button: 'left', buttons: 1, clickCount: 1 });
  for (let k = 1; k <= steps; k++) { await page.mouse('mouseMoved', from[0] + dx * k / steps, from[1] + dy * k / steps, { button: 'left', buttons: 1 }); await sleep(35); }
  await page.mouse('mouseReleased', from[0] + dx, from[1] + dy, { button: 'left', buttons: 0, clickCount: 1 }); await sleep(400);
}
const api = (path = '', body) => js(`(async()=>{const t=document.querySelector('meta[name=board-token]').content;const r=await fetch('/api/compute'+${JSON.stringify(path)},${body ? `{method:'POST',headers:{'Content-Type':'application/json','X-Board-Token':t},body:JSON.stringify(${JSON.stringify(body)})}` : '{cache:"no-store"}'});return {status:r.status,j:await r.json()};})()`);
const state = () => js(`BoardLoads.state()`);
const GRIP = i => `document.querySelector('#gz .lgrip[data-i="${i}"]')`, BAR = `document.getElementById('le-bar')`;
const barShown = `!document.getElementById('le-bar').hidden && document.getElementById('le-bar').getClientRects().length>0`;
async function analysis(theme = 'light', keep = false) {                           // a fresh board page in Analysis (by way of a blank page: the same address with only another hash never reloads)
  await page.goto('about:blank', 'true'); await page.goto(board + '#ws=analysis');
  if (!keep && await js(`(()=>{try{const n=sessionStorage.length;sessionStorage.clear();return n>0;}catch(e){return false;}})()`)) await page.reload();          // (moved loads kept in this tab by an earlier test: gone)
  await js(`localStorage.setItem('folding-board-theme',${JSON.stringify(theme)});document.documentElement.setAttribute('data-theme',${JSON.stringify(theme)})`);
  await js(`BoardViewer.setWs('analysis')`);
  await until(`!!${GRIP(0)} && !!window.BoardLoads && BoardLoads.state().case`, 'the forces on the model', 60000); await sleep(800);
}
// a point where a press takes foot i (its grip first, else along its force's line or on its pad): another layer may sit over part of it (a task's circle on the deck)
const FREE = i => `(()=>{const o=document.getElementById('gz').getBoundingClientRect(),g=document.querySelector('#gz .lfoot[data-foot="${i}"]');if(!g)return null;
  const mine=e=>!!e&&!!e.closest&&!!e.closest('#gz .lfoot[data-foot="${i}"] [data-g="f"]'),pts=[],c=g.querySelector('.lgrip'),l=g.querySelector('.lgrab'),p=g.querySelector('.lpad');
  if(c)pts.push([o.left+c.cx.baseVal.value,o.top+c.cy.baseVal.value]);
  if(l){const a=[l.x1.baseVal.value,l.y1.baseVal.value],b=[l.x2.baseVal.value,l.y2.baseVal.value];for(let k=1;k<10;k++)pts.push([o.left+a[0]+(b[0]-a[0])*k/10,o.top+a[1]+(b[1]-a[1])*k/10]);}
  if(p){const r=p.getBoundingClientRect();for(const fx of [.5,.3,.7])for(const fy of [.5,.3,.7])pts.push([r.left+r.width*fx,r.top+r.height*fy]);}
  return pts.find(q=>mine(document.elementFromPoint(q[0],q[1])))||null;})()`;
async function take(i = 0) {                                          // a click on foot i: taken (its corners show); nothing moved, so no bar (13 Dec)
  const at = await js(FREE(i)); assert.ok(at, 'foot ' + (i + 1) + ' can be taken on the model');
  await page.click(at[0], at[1]); await until(`BoardLoads.state().on && BoardLoads.state().foot===${i}`, 'foot ' + (i + 1) + ' taken', 10000);
}
async function moveFoot(i = 0, dx = 36, dy = 14) {                   // a real drag of foot i (the other way when its deck's end stops it): it moves, the bar shows
  for (const s of [1, -1]) {
    const at = await js(FREE(i)); assert.ok(at, 'foot ' + (i + 1) + ' can be taken on the model');
    await drag(at, s * dx, s * dy, 8);
    if (await js(barShown)) return;
  }
  await until(barShown, 'foot ' + (i + 1) + ' moved: the force bar over the 3D', 10000);
}
async function field(k, text) {                                       // a real click into one of the bar's fields, its value selected, the new one typed, Enter
  await press(`document.querySelector('#le-bar [data-le="${k}"]')`, 'the ' + k + ' field');
  await page.key('a', CMD, { commands: ['selectAll'] }); await page.type(String(text)); await page.key('Enter'); await sleep(250);
}
const posts = () => page.requests.filter(r => r.method === 'POST').map(r => new URL(r.url).pathname);
const LOADS = () => js(`(({W,XH,YT,deck_hw})=>({W,XH,YT,deck_hw}))(window.BOARD.review.loads)`);

const failed = await runTests(page, [
  ['AN1 the left of Analysis runs nothing and asks nothing: no RUN STRESS TEST, no Send, no RUN A NEW TEST or CREATE A NEW TEST (left or top); nothing is sent or run', async () => {
    const before = posts().length;
    await analysis();
    const left = await js(`(()=>{const w=document.getElementById('ws-analysis');return {run:!!document.getElementById('cp-run'),text:w.innerText,ask:!!document.getElementById('an-ask'),
      chips:w.querySelectorAll('.an-chip').length,page:[...document.querySelectorAll('button')].filter(b=>b.getClientRects().length).map(b=>(b.innerText||'').trim()).filter(t=>/new test/i.test(t))};})()`);
    assert.equal(left.run, false, 'no RUN STRESS TEST on the left');
    assert.doesNotMatch(left.text, /RUN STRESS TEST|Send changes|Edit test loads|new test/i, 'no button on the left that runs, sends or asks: ' + left.text);
    assert.ok(!left.ask && !left.chips && !left.page.length, 'no RUN A NEW TEST or CREATE A NEW TEST anywhere on the page (13 Dec: the owner asks the chat): ' + JSON.stringify(left));
    const hint = await js(`document.getElementById('load-hint')?.innerText||''`); assert.match(hint, /drag/i, 'one line says the forces are dragged on the model: ' + hint);
    const sent = posts().slice(before).filter(p => /\/api\/(inbox|loads|compute|chat|console)|\/chat/.test(p));
    assert.deepEqual(sent, [], 'nothing was sent or run');
  }],
  ['AN2 the forces are there to grab: a grip on each foot (a move cursor); a click takes it, no bar; a real drag moves the foot on its deck, then the bar shows with its numbers', async () => {
    await analysis();
    const n = (await state()).feet.length;
    assert.equal(await js(`document.querySelectorAll('#gz .lgrip').length`), n, 'a grip on each foot');
    assert.equal(await js(BAR + '.hidden'), true, 'no bar until a force moved');
    const free = await js(FREE(0)); assert.ok(free, 'foot 1 can be taken on the model');
    await page.mouse('mouseMoved', free[0], free[1]); await sleep(250);
    assert.equal(await js(`getComputedStyle(document.elementFromPoint(${free[0]},${free[1]})).cursor`), 'move', 'a move cursor over it');
    assert.match(await js(`document.querySelector('#gz .lfoot[data-foot="0"] title')?.textContent||''`), /drag to move/i, 'its tooltip says so');
    await page.click(free[0], free[1]); await until(`BoardLoads.state().on`, 'the foot taken', 10000); await sleep(400);          // (taken first: its grip comes on top of any other layer)
    assert.equal(await js(BAR + '.hidden'), true, 'taken, nothing moved: no bar (13 Dec: the bar shows only after a force patch moved)');
    const g = await centre(GRIP(0), 'foot 1\'s grip');
    const L = await LOADS(), s0 = await state(), f0 = s0.feet[0];
    const a = await js(`BoardViewer.toScreen([${f0.x},${L.YT},${f0.z}])`), b = await js(`BoardViewer.toScreen([${f0.x + 60},${L.YT},${f0.z + 40}])`);
    await drag(g, b[0] - a[0], b[1] - a[1]);
    const s1 = await state(), f1 = s1.feet[0];
    assert.ok(s1.on && s1.foot === 0 && f1.moved && s1.edited, 'that foot is edited and moved: ' + JSON.stringify(f1));
    assert.ok(Math.abs(f1.x - (f0.x + 60)) < 6 && Math.abs(f1.z - (f0.z + 40)) < 6, 'it went where it was dragged, along and across: ' + JSON.stringify([f0.x, f0.z, f1.x, f1.z]));
    assert.ok(f1.x + f1.l / 2 <= L.XH + 1e-6 && Math.abs(f1.z) + f1.w / 2 <= L.deck_hw + 1e-6, 'its pad on its own deck');
    await until(barShown, 'the bar', 5000);
    const bar = await js(`(()=>{const b=${BAR}.getBoundingClientRect(),v=document.getElementById('view').getBoundingClientRect(),t=document.getElementById('tools').getBoundingClientRect(),vt=document.getElementById('vt').getBoundingClientRect();
      return {l:b.left,r:b.right,t:b.top,bt:b.bottom,vl:v.left,vr:v.right,vt:v.top,tools:t.bottom,col:vt.right,mid:Math.abs((b.left+b.right)/2-(v.left+v.right)/2),
        fields:Object.fromEntries([...document.querySelectorAll('#le-bar [data-le]')].map(i=>[i.dataset.le,+i.value])),foot:document.querySelector('#le-bar .le-feet [aria-pressed=true]')?.textContent,
        text:${BAR}.innerText};})()`);
    assert.ok(bar.t >= bar.tools - 1 && bar.t < bar.vt + 120, 'under the display buttons, at the top of the 3D, where X-ray\'s bar is: ' + JSON.stringify(bar));
    assert.ok(bar.l > bar.col && bar.r < bar.vr && bar.mid < 2, 'centred in the 3D, clear of the tool column');
    assert.match(bar.text, /LOADS/); assert.match(bar.text, /RUN THIS CASE/); assert.match(bar.text, /EXIT/);
    assert.equal(bar.foot, '1', 'foot 1 pressed');
    assert.ok(Math.abs(bar.fields.x - f1.x) < 0.06 && Math.abs(bar.fields.z - f1.z) < 0.06 && Math.abs(bar.fields.f - f1.f / 1000) < 0.006 && bar.fields.l === f1.l && bar.fields.w === f1.w, 'the foot\'s numbers: ' + JSON.stringify(bar.fields));
    assert.match(await js(`document.getElementById('legt').textContent`), /moved loads · not run yet/i, 'the stress colours say these loads are not run');
    await until(`/original forces/.test(document.getElementById('an-src')?.textContent||'')`, 'and the left says its results are the original forces\'', 5000);
    assert.ok(await js(`(()=>{const r=document.getElementById('le-run');return !r.disabled && !r.hasAttribute('aria-disabled');})()`), 'RUN THIS CASE ready once a foot moved');
  }],
  ['AN3 the patch: drawn on the deck; while edited its four corners show; a real corner drag sizes it round the foot; past the hinge it stops at its deck\'s end', async () => {
    assert.ok(await js(`!!document.querySelector('#gz .lfoot[data-foot="0"] .lpad') && !!document.querySelector('#gz .lfoot[data-foot="1"] .lpad')`), 'each foot\'s pad drawn');
    assert.equal(await js(`document.querySelectorAll('#gz .lcorner[data-i="0"]').length`), 4, 'four corners on the edited foot');
    assert.equal(await js(`document.querySelectorAll('#gz .lcorner[data-i="1"]').length`), 0, 'none on the other');
    const s0 = (await state()).feet[0], c = await centre(`document.querySelector('#gz .lcorner[data-i="0"][data-c="2"]')`, 'a corner');
    const L = await LOADS(), at = await js(`BoardViewer.toScreen([${s0.x + s0.l / 2},${L.YT},${s0.z + s0.w / 2}])`), out = await js(`BoardViewer.toScreen([${s0.x + s0.l / 2 - 15},${L.YT},${s0.z + s0.w / 2 + 25}])`);
    await drag(c, out[0] - at[0], out[1] - at[1]);
    const s1 = (await state()).feet[0];
    assert.ok(Math.abs(s1.x - s0.x) < 1e-6 && Math.abs(s1.z - s0.z) < 1e-6, 'the foot stays where it is');
    assert.ok(Math.abs(s1.l - (s0.l - 30)) < 6 && Math.abs(s1.w - (s0.w + 50)) < 6, 'its pad sized round it: ' + JSON.stringify([s0.l, s0.w, s1.l, s1.w]));
    assert.equal(await js(`document.querySelector('#gz .lsize text')?.textContent`), Math.round(s1.l) + ' × ' + Math.round(s1.w) + ' mm', 'its size on the model');
    assert.equal(await js(`+document.querySelector('#le-bar [data-le="w"]').value`), s1.w, 'and in the bar');
    await page.shot('analysis-patch');
    const g = await centre(GRIP(0), 'the grip'), a = await js(`BoardViewer.toScreen([${s1.x},${L.YT},${s1.z}])`), b = await js(`BoardViewer.toScreen([${s1.x + 400},${L.YT},${s1.z}])`);
    await drag(g, b[0] - a[0], b[1] - a[1]);
    const s2 = (await state()).feet[0];
    assert.ok(s2.x + s2.l / 2 <= L.XH && s2.x + s2.l / 2 > L.XH - 5, 'dragged past the hinge, the pad stops at its deck\'s end: ' + JSON.stringify(s2));
    // (checker: with a 40 mm pad a drag from the grip sized the pad) a small pad: its corners set off from the grip, the grip on top; a drag from it moves the foot
    await field('x', Math.round(s2.x - 120)); await field('l', 40); await field('w', 40);
    const s3 = (await state()).feet[0]; assert.ok(s3.l === 40 && s3.w === 40, 'a 40 x 40 pad: ' + JSON.stringify(s3));
    await sleep(300);
    const lay = await js(`(()=>{const g=${GRIP(0)}.getBoundingClientRect(),gx=g.x+g.width/2,gy=g.y+g.height/2,top=document.elementFromPoint(gx,gy);
      return {top:top===${GRIP(0)},d:[...document.querySelectorAll('#gz .lcorner[data-i="0"]')].map(c=>{const r=c.getBoundingClientRect();return Math.round(Math.hypot(r.x+r.width/2-gx,r.y+r.height/2-gy));})};})()`);
    assert.ok(lay.top && lay.d.length === 4 && lay.d.every(d => d >= 18), 'the grip on top, each corner at least 18 px from it: ' + JSON.stringify(lay));
    const g3 = await centre(GRIP(0), 'the grip of the small pad'), a3 = await js(`BoardViewer.toScreen([${s3.x},${L.YT},${s3.z}])`), b3 = await js(`BoardViewer.toScreen([${s3.x + 50},${L.YT},${s3.z}])`);
    await drag(g3, b3[0] - a3[0], b3[1] - a3[1]);
    const s4 = (await state()).feet[0];
    assert.ok(Math.abs(s4.x - (s3.x + 50)) < 6 && s4.l === 40 && s4.w === 40, 'a drag from its grip moves the foot, the pad keeps its size: ' + JSON.stringify([s3, s4]));
    const c4 = await centre(`document.querySelector('#gz .lcorner[data-i="0"][data-c="2"]')`, 'its corner'), p0 = await js(`BoardViewer.toScreen([${s4.x + 20},${L.YT},${s4.z + 20}])`), p1 = await js(`BoardViewer.toScreen([${s4.x + 45},${L.YT},${s4.z + 45}])`);
    await drag(c4, p1[0] - p0[0], p1[1] - p0[1]);
    const s5 = (await state()).feet[0];          // (25 mm out along and across: 50 mm more each way; a handle that jumped to where it sits would give far more)
    assert.ok(Math.abs(s5.l - 90) < 10 && Math.abs(s5.w - 90) < 10 && Math.abs(s5.x - s4.x) < 1e-6, 'a set-off corner sizes the pad by how far it moved (no jump): ' + JSON.stringify(s5));
    await page.shot('analysis-small-pad');
  }],
  ['AN4 the bar: typed numbers move the foot and set its force; RESET brings the case\'s own loads back and the bar goes; EXIT and Esc close it, the moved loads stay', async () => {
    await analysis(); await moveFoot(1);
    const s0 = await state(); assert.equal(s0.foot, 1, 'foot 2 is the one in the bar');
    const x = Math.round(s0.feet[1].x + 80);
    await field('x', x); await field('f', '3');
    const s1 = await state();
    assert.ok(Math.abs(s1.feet[1].x - x) < 1e-6 && Math.abs(s1.feet[1].f - 3000) < 1e-6 && s1.edited, 'typed: x and the force: ' + JSON.stringify(s1.feet[1]));
    await until(`[...document.querySelectorAll('#gz .lfoot[data-foot="1"] .mlab text')].some(t=>/^3\\.00 kN$/.test(t.textContent))`, 'its force on the model', 5000);
    await field('x', 99999);
    const L = await LOADS(), s2 = (await state()).feet[1];
    assert.ok(s2.x + s2.l / 2 <= 1057.2 && s2.x > L.XH, 'a number past the deck: the foot stays on it (' + s2.x + ')');
    await press(`document.querySelector('#le-bar [data-le-act="reset"]')`, 'RESET');
    const s3 = await state();
    assert.ok(!s3.edited && s3.feet.every(f => !f.moved) && s3.on, 'RESET: the case\'s own loads, the foot still taken');
    await until(`document.getElementById('le-bar').hidden`, 'nothing moved: the bar goes (13 Dec)', 5000);
    await moveFoot(1); await field('z', '20');
    await press(`document.getElementById('le-exit')`, 'EXIT');
    assert.equal(await js(BAR + '.hidden'), true, 'EXIT closes the bar');
    const s4 = await state(); assert.ok(!s4.on && s4.edited && Math.abs(s4.feet[1].z - 20) < 1e-6, 'the moved loads stay');
    await take(0); await until(barShown, 'the loads moved: a foot taken shows the bar', 10000); await page.key('Escape'); await sleep(250);
    assert.equal(await js(BAR + '.hidden'), true, 'Esc closes it too');
    assert.ok((await state()).edited, 'still moved');
    // (checker: moved loads silently disappeared on a reload) they stay in this tab until RESET
    const kept = (await state()).feet; await analysis('light', true);
    const back = await state();
    assert.ok(back.edited && Math.abs(back.feet[1].z - 20) < 1e-6 && Math.abs(back.feet[1].z - kept[1].z) < 1e-6, 'after a reload the moved loads are there: ' + JSON.stringify(back.feet[1]));
    assert.match(await js(`document.getElementById('an-src')?.textContent||''`), /original forces/, 'and the left says its results are the original forces\'');
    await take(1); await until(barShown, 'the bar', 10000); await press(`document.querySelector('#le-bar [data-le-act="reset"]')`, 'RESET');
    await analysis('light', true); assert.equal((await state()).edited, false, 'RESET: after a reload the case\'s own loads');
    // (checker: a half's own case offered a foot that is not drawn) Brake over a bump loads the rear half only: its rear foot is the one offered
    await js(`(()=>{const s=document.getElementById('load-case');s.value='LC3_rear';s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
    await until(`BoardLoads.state().case.id==='LC3_rear' && !!${GRIP(0)}`, 'Brake over a bump', 15000);
    const h = await state();
    assert.deepEqual(h.feet.map(f => f.shown), [true, false], 'only the rear foot is drawn: ' + JSON.stringify(h.feet.map(f => f.half)));
    await until(`document.querySelectorAll('#gz .lgrip').length===1 && !!document.querySelector('#gz .lgrip[data-i="0"]')`, 'one grip on the model, the rear foot\'s (once the view has drawn this case)', 10000);
    await moveFoot(0);
    assert.deepEqual(await js(`[...document.querySelectorAll('#le-bar .le-feet button')].map(b=>b.textContent)`), ['1'], 'the bar offers that foot only');
    await js(`BoardLoads.select(1)`); assert.equal((await state()).foot, 0, 'the other foot cannot be taken');
    await js(`BoardLoads.reset()`); await page.key('Escape');
  }],
  ['AN5 RUN THIS CASE: Compute\'s pop-up asks for the run\'s name first; This computer refused when it lacks the memory; on a mock server it runs these moved loads, named, and says when it ends', async () => {
    const s0 = await api();
    assert.equal(s0.j.mock, true, 'the scratch dashboard runs with BOARD_COMPUTE_MOCK=1 (nothing real is contacted)');
    for (const t of s0.j.targets) if (t.name === 'Mock analysis') await api('/remove', { id: t.id });
    const add = await api('/target', { name: 'Mock analysis', kind: 'mock', mock_case_s: 1.5, slots: 2, usd_h: 1, mock_memory_gb: 64 }); assert.equal(add.status, 200, 'a mock server');
    await analysis('dark'); await take(0);
    const L = await LOADS(), f0 = (await state()).feet[0], g = await centre(GRIP(0), 'the grip');
    const a = await js(`BoardViewer.toScreen([${f0.x},${L.YT},${f0.z}])`), b = await js(`BoardViewer.toScreen([${f0.x - 50},${L.YT},${f0.z - 30}])`);
    await drag(g, b[0] - a[0], b[1] - a[1]);
    await until(barShown, 'the bar', 5000);
    const want = await js(`BoardLoads.solver()`), c = await js(`BoardLoads.current()`);
    assert.ok(want && want.length === (await state()).feet.length, 'moved feet to run');
    await press(`document.getElementById('le-run')`, 'RUN THIS CASE');
    await until(`!!document.querySelector('dialog.cp-run[open] #cp-start')`, 'the run pop-up', 20000);
    const d = await js(`(()=>{const d=document.querySelector('dialog.cp-run[open]');return {std:d.classList.contains('bd-dialog'),modal:d.matches(':modal'),focus:document.activeElement.id,name:d.querySelector('#cp-name').value,
      caseText:d.querySelector('#cp-case').textContent,scope:!!d.querySelector('#cp-scope'),local:(()=>{const l=[...d.querySelectorAll('.cp-t')].find(l=>l.querySelector('input').value==='local');return {off:l.querySelector('input').disabled,why:l.querySelector('small').textContent};})()};})()`);
    assert.ok(d.std && d.modal, 'a pop-up of the dialog standard');
    assert.equal(d.focus, 'cp-name', 'it asks for the name first'); assert.equal(d.name, c.name + ', moved loads', 'filled with the scenario');
    assert.match(d.caseText, new RegExp(c.name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ' · \\d+ cases · moved loads'), 'this case, with the moved loads: ' + d.caseText);
    assert.equal(d.scope, false, 'this case only');
    const mem = s0.j.machine.memory_gb;
    if (mem && mem < 28) assert.ok(d.local.off && /a case needs about 28 GB; it has \d+ GB/.test(d.local.why), 'This computer refused, with its reason: ' + JSON.stringify(d.local));
    else assert.ok(!d.local.off, 'This computer can take it here (' + mem + ' GB)');
    await page.shot('analysis-run-dialog');
    await press(`[...document.querySelectorAll('dialog.cp-run[open] .cp-t')].find(l=>l.querySelector('b').textContent==='Mock analysis')`, 'the mock server');
    await until(`!!document.querySelector('dialog.cp-run[open] #cp-spent') && !document.querySelector('dialog.cp-run[open] #cp-start').disabled`, 'START on for the mock server', 8000);
    await press(`document.getElementById('cp-name')`, 'the name'); await page.key('a', CMD, { commands: ['selectAll'] }); await page.key('Backspace');
    assert.equal(await js(`document.getElementById('cp-start').disabled`), true, 'no name: START off');
    await page.type('Heel on the tail');
    assert.equal(await js(`document.getElementById('cp-start').disabled`), false, 'named: START on');
    let body = null; const listen = m => { if (m.method === 'Network.requestWillBeSent' && /\/api\/compute\/run$/.test(m.params.request.url)) body = m.params.request.postData; };
    page.listeners.push(listen);
    const old = new Set((await api()).j.runs.map(r => r.run));
    await press(`document.getElementById('cp-start')`, 'START');
    await until(`!document.querySelector('dialog.cp-run')`, 'the pop-up closes', 10000);
    page.listeners.splice(page.listeners.indexOf(listen), 1);
    const sent = JSON.parse(body || '{}');
    assert.deepEqual(sent.feet, want, 'the run carries the moved feet exactly');
    assert.equal(sent.name, 'Heel on the tail'); assert.equal(sent.case, c.id); assert.equal(sent.scope, 'case');
    assert.equal(await js(BAR + '.hidden'), true, 'the bar closes once it runs');
    let job = null, seen = null;
    for (let i = 0; i < 200 && !seen; i++) {
      const r = (await api()).j.runs.find(x => !old.has(x.run)); job = job || (r && r.job);
      const t = job && await js(`(BoardWork.tasks()||[]).find(t=>(t.jobs||[]).includes(${JSON.stringify(job)}))||null`), live = await js(`document.getElementById('stress-live')?.innerText||''`);
      if (t && t.title === 'Stress test Heel on the tail' && t.target === 'Mock analysis' && /ends about \d\d:\d\d/.test(t.now || '') && live.includes('Stress test Heel on the tail') && /ends about \d\d:\d\d/.test(live)) seen = { t, live };
      await sleep(200);
    }
    assert.ok(seen, 'its task, titled with its name, runs in Analysis and says when it ends');
    assert.equal(seen.t.ws, 'analysis', 'on the Analysis tab');
    await until(`(BoardWork.tasks()||[]).some(t=>(t.jobs||[]).includes(${JSON.stringify(job)}) && t.state==='done')`, 'it ends as done', 90000);
    const after = (await api()).j, srv = after.targets.find(t => t.name === 'Mock analysis');
    assert.equal(srv.power, 'stopped', 'its server stopped after it');
    // (checker: 'a named run cannot be seen once it ends', and the rear half of a moved case must take the front's own hinge split) the front half ran
    // first and handed its split over; the run is listed for its scenario and shown by itself: its loads, its map, its name in the colours' line
    const listed = (await api('/runs?case=' + c.id)).j.runs.find(r => r.job === job);
    const near = (a, b) => a.length === b.length && a.every((f, i) => ['x', 'z', 'kN', 'l', 'w'].every(k => Math.abs(f[k] - b[i][k]) < 0.06));
    assert.ok(listed && listed.name === 'Heel on the tail' && listed.state === 'done' && listed.case_id === c.id && near(listed.feet, want), 'listed for its scenario with its loads: ' + JSON.stringify(listed));
    assert.equal(listed.handoff, 'simulated', 'its front half first, its hinge split handed to the rear half (simulated on the mock)');
    await until(`BoardLoads.shown()===${JSON.stringify(listed.run)}`, 'shown by itself once it ended', 30000);
    await until(`/Heel on the tail · front \\+ rear/.test(document.getElementById('legt').textContent)`, 'its map, its name in the colours\' line', 30000);
    assert.match(await js(`document.querySelector('#an-result .an-run[aria-pressed="true"]')?.innerText||''`), /Heel on the tail/, 'its row is the one shown');
    const maps = page.requests.filter(r => r.url.includes('/api/compute/map?run=' + listed.run)).map(r => r.url);
    assert.ok(maps.some(u => /half=front/.test(u)) && maps.some(u => /half=(rear|plain)/.test(u)), 'its maps read from the run: ' + maps);
    assert.ok(near(await js(`BoardLoads.solver()`), want), 'its loads on the model');
    await take(0); await sleep(500);
    assert.equal(await js(BAR + '.hidden'), true, 'its loads ran, nothing moved since: taken again, the foot shows no bar');
    await page.key('Escape');
    await page.shot('analysis-run-shown');
    await press(`document.querySelector('#an-result .an-run[data-run=""]')`, 'Original forces');
    await until(`!BoardLoads.state().edited && !BoardLoads.shown() && /Ride over a bump · front \\+ rear/.test(document.getElementById('legt').textContent)`, 'its own loads and map back', 30000);
    await api('/remove', { id: srv.id });
  }],
  ['AN6 a phone (390 x 844) with touch: a tap takes the foot; a touch drag moves it and shows the bar at the bottom of the 3D with every number, the foot clear of it; a corner sizes the pad; nothing scrolls sideways', async () => {
    await page.send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true });
    await page.send('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 1 });
    const touch = (type, pts) => page.send('Input.dispatchTouchEvent', { type, touchPoints: pts });
    async function tdrag(at, dx, dy, n = 12) {                         // a real finger: down, moved in steps, up
      await touch('touchStart', [{ x: at[0], y: at[1] }]); await sleep(80);
      for (let k = 1; k <= n; k++) { await touch('touchMove', [{ x: at[0] + dx * k / n, y: at[1] + dy * k / n }]); await sleep(40); }
      await touch('touchEnd', []); await sleep(700);
    }
    try {
      await analysis();
      await js(`document.querySelector('#ptabs [data-pm="3d"]')?.click()`); await sleep(1500);
      await until(`!!${GRIP(0)} && ${GRIP(0)}.getBoundingClientRect().width>0`, 'the grip on the phone', 20000);
      const g = await centre(GRIP(0), 'the grip');
      await touch('touchStart', [{ x: g[0], y: g[1] }]); await sleep(60); await touch('touchEnd', []);
      await until(`BoardLoads.state().on`, 'a tap on a grip: the foot taken', 10000); await sleep(600);
      assert.equal(await js(BAR + '.hidden'), true, 'nothing moved: no bar');
      const s00 = (await state()).feet[0];
      await tdrag(await centre(GRIP(0), 'the grip, taken'), 30, 6);
      await until(barShown, 'a finger moved the foot: the bar', 10000); await sleep(900);
      const s01 = (await state()).feet[0]; assert.ok(Math.abs(s01.x - s00.x) > 3 || Math.abs(s01.z - s00.z) > 3, 'the foot moved: ' + JSON.stringify([s00, s01]));
      const r = await js(`(()=>{const b=${BAR}.getBoundingClientRect(),v=document.getElementById('view').getBoundingClientRect();
        const on=e=>{const q=e.getBoundingClientRect(),t=document.elementFromPoint(q.x+q.width/2,q.y+q.height/2);return !!t && (t===e || e.contains(t));};
        return {bar:[b.left,b.right,b.top,b.bottom],view:[v.left,v.right,v.top,v.bottom],sw:document.documentElement.scrollWidth,iw:innerWidth,
          run:document.getElementById('le-run').getBoundingClientRect().width>0,rows:[...document.querySelectorAll('#le-bar .le-row')].map(x=>Math.round(x.getBoundingClientRect().height)),
          fields:[...document.querySelectorAll('#le-bar [data-le]')].filter(i=>i.getClientRects().length && i.getBoundingClientRect().width>=36).map(i=>i.dataset.le),
          grip:on(${GRIP(0)}),label:[...document.querySelectorAll('#gz .lfoot[data-foot="0"] .lforce')].every(on)};})()`);
      assert.ok(r.bar[0] >= r.view[0] && r.bar[1] <= r.view[1] && r.bar[3] <= r.view[3] && r.bar[2] > (r.view[2] + r.view[3]) / 2, 'the bar inside the 3D view, at its bottom: ' + JSON.stringify(r));
      assert.ok(r.rows.length === 2 && r.rows.every(h => h <= 44), 'two rows, each one line: ' + r.rows);
      assert.deepEqual(r.fields, ['x', 'z', 'f', 'l', 'w'], 'every number in reach, the pad\'s too');
      assert.ok(r.run, 'RUN THIS CASE in reach');
      assert.ok(r.grip && r.label, 'the foot taken and its force\'s number are clear of the bar: ' + JSON.stringify({ grip: r.grip, label: r.label }));
      const s0 = (await state()).feet[0], g1 = await centre(GRIP(0), 'the grip, the bar open');
      await tdrag(g1, 40, 8);
      const s1 = (await state()).feet[0];
      assert.ok((Math.abs(s1.x - s0.x) > 5 || Math.abs(s1.z - s0.z) > 5) && s1.l === s0.l && s1.w === s0.w, 'a finger dragged from the grip moves the foot, never its pad\'s size: ' + JSON.stringify([s0, s1]));
      const k = await js(`(()=>{const c=[...document.querySelectorAll('#gz .lcorner[data-i="0"]')].find(c=>{const q=c.getBoundingClientRect(),t=document.elementFromPoint(q.x+q.width/2,q.y+q.height/2);return !!t && !!t.closest && !!t.closest('[data-g="c"][data-i="0"]');});if(!c)return null;const q=c.getBoundingClientRect();return [q.x+q.width/2,q.y+q.height/2];})()`);
      assert.ok(k, 'a corner of its pad to take with a finger');
      // (ANA2) toward the grip: a finger's drag now goes all the way (it was cut short after a few moves), so the grip drag above can leave the pad against
      // its deck's end and side, where no corner can grow it; drawn in toward the grip, a corner always sizes it
      const g2 = await centre(GRIP(0), 'the grip, after the drag'), v = [g2[0] - k[0], g2[1] - k[1]], d = Math.hypot(v[0], v[1]) || 1;
      await tdrag(k, v[0] / d * 22, v[1] / d * 22);
      const s2 = (await state()).feet[0];
      assert.ok((s2.l !== s1.l || s2.w !== s1.w) && Math.abs(s2.x - s1.x) < 1e-6 && Math.abs(s2.z - s1.z) < 1e-6, 'a finger on a corner sizes the pad, the foot stays: ' + JSON.stringify([s1, s2]));
      assert.ok(r.sw <= r.iw + 1, 'nothing scrolls sideways (' + r.sw + ' > ' + r.iw + ')');
      await page.shot('analysis-phone');
    } finally {
      await page.send('Emulation.setTouchEmulationEnabled', { enabled: false });
      await page.send('Emulation.setDeviceMetricsOverride', { width: 1440, height: 900, deviceScaleFactor: 1, mobile: false });
    }
  }],
  ['AN7 a project\'s Analysis: no chip that only starts a request (no Request a calculation: the owner asks the chat); Add a load on a part goes to the chat; no form makes a revision', async () => {
    await page.goto(base + '/p/' + TRAY + '/#ws=analysis');
    await until(`!!document.querySelector('#analysis-tab-calculations') && window.BoardViewer?.ready`, 'the project\'s Analysis', 60000);
    const head = await js(`fetch('history/latest').then(r=>r.json()).then(j=>j.revision)`);
    await press(`document.getElementById('analysis-tab-calculations')`, 'Calculations');
    await until(`!document.getElementById('analysis-pane-calculations').hidden`, 'the calculations', 10000); await sleep(400);
    assert.deepEqual(await js(`[...document.querySelectorAll('#analysis-pane-calculations .an-chip')].map(b=>b.innerText.trim())`), [], 'no chip that only starts a request (13 Dec: such a chip passed nothing to the chat)');
    await press(`document.getElementById('analysis-tab-loads')`, 'Loads');
    await js(`BoardViewer.select('tray')`);
    await until(`!!document.getElementById('face-load-add')`, 'Add a load, a chip', 30000);
    assert.equal(await js(`!!document.querySelector('#face-loads form, #face-loads .face-load-form')`), false, 'no form on the left');
    await press(`document.getElementById('face-load-add')`, 'ADD A LOAD');
    await until(`[...document.querySelectorAll('#chsn .tchip')].some(t=>/Add a load/.test(t.title) && /component tray/.test(t.title))`, 'its chip names the component', 10000);
    assert.match(await js(`document.getElementById('cht').value`), /I would like to add a load on .+: $/, 'its sentence');
    await sleep(500);
    assert.equal(await js(`fetch('history/latest').then(r=>r.json()).then(j=>j.revision)`), head, 'no new revision');
  }],
  ['AN8 the panel: SCENARIO and RESULTS (no FORCES, no ALL CASES, no key line); each half\'s strength against what it needs, PASS or FAIL and its weakest part (a click selects it)', async () => {
    await analysis();
    const heads = await js(`[...document.querySelectorAll('#ws-analysis .an-h, #ws-analysis summary')].filter(h=>h.getClientRects().length).map(h=>{const cs=getComputedStyle(h);return {t:h.innerText.trim(),font:cs.fontFamily,w:+cs.fontWeight,tt:cs.textTransform};})`);
    assert.deepEqual(heads.map(h => h.t), ['SCENARIO', 'RESULTS'], 'its sections: the scenarios, their results (13 Dec: no ALL CASES, nothing more): ' + JSON.stringify(heads.map(h => h.t)));
    assert.ok(heads.every(h => /Gabarito/.test(h.font) && h.w >= 700 && h.tt === 'uppercase'), 'Gabarito, bold, uppercase, as Design\'s heads: ' + JSON.stringify(heads));
    assert.equal(await js(`!!document.querySelector('#ws-analysis .stress-results, #pane-stress, #load-values, #force-sketch, #ws-analysis .an-key, #ws-analysis [data-unit]')`), false, 'no ALL CASES, no forces table, no sketch, no key, no unit');
    assert.deepEqual(await js(`[...document.querySelectorAll('#an-result .an-res thead th')].map(h=>h.innerText.trim())`), ['Half', 'Strength', 'Result', 'Weakest part'], 'its heads in plain words');
    const res = await js(`[...document.querySelectorAll('#an-result .an-res tbody tr')].filter(r=>r.getClientRects().length).map(r=>({half:r.querySelector('th').innerText.trim(),m:r.cells[1]?.innerText.trim(),v:r.cells[2]?.innerText.trim(),part:r.querySelector('[data-an-part]')?.dataset.anPart||''}))`);
    const halves = (await js(`BoardLoads.current()`)).runs;
    assert.equal(res.length, halves.length, 'a line per half the scenario loads: ' + JSON.stringify(res));
    assert.ok(res.every(q => /^\d+\.\d\d×$/.test(q.m) && /^(PASS|FAIL)$/.test(q.v) && q.part), 'each: how strong against what it needs, pass or fail, the weakest part: ' + JSON.stringify(res));
    // the front's strength is the least of the scenario's own cases on that half (the published run, as ALL CASES listed them)
    const front = await js(`(()=>{const R=window.BOARD.review.runs.front||{},rows=(R.cases&&R.cases.length?R.cases:R.ocases)||[];return (R.caseNames||[]).map((n,i)=>/^LC1(?!\\d)/.test(n)?rows[i]:null).filter(x=>x&&x[2]!=null).map(x=>x[2]);})()`);
    assert.ok(front.length && Math.abs(Math.min(...front) - parseFloat(res[0].m)) < 0.006, 'the front\'s strength is the least of its cases: ' + JSON.stringify([res[0].m, front]));
    await press(`document.querySelector('#an-result [data-an-part="${res[0].part}"]')`, 'the front\'s weakest part');
    await until(`BoardViewer.selected()===${JSON.stringify(res[0].part)}`, 'that part selected', 10000);
    await page.shot('analysis-panel');
  }],
  ['AN9 Cmd+Z / Ctrl+Z in the 3D view (real keys): a drag comes back and the bar goes; Cmd+Shift+Z and Ctrl+Y redo; a typed number, RESET, a hidden part, the section cut too; a text field keeps the keys, the scenario list does not', async () => {
    await analysis();
    const same = (a, b) => ['x', 'z', 'f', 'l', 'w'].every(k => Math.abs(a[k] - b[k]) < 1e-6);
    const f0 = (await state()).feet[0];
    // (13 Dec) a drag, taken back and done again; back to no change the bar goes
    await moveFoot(0); const f1 = (await state()).feet[0]; assert.ok(!same(f0, f1), 'the foot moved');
    await page.key('z', CMD); await until(`!BoardLoads.state().edited`, 'Cmd+Z: the foot back', 5000);
    assert.ok(same((await state()).feet[0], f0), 'exactly where it was: ' + JSON.stringify([f0, (await state()).feet[0]]));
    await until(`document.getElementById('le-bar').hidden`, 'back to no change: the bar goes', 5000);
    await page.shot('analysis-undone');
    await page.key('z', CMD | SHIFT); await until(`BoardLoads.state().edited`, 'Cmd+Shift+Z: moved again', 5000);
    assert.ok(same((await state()).feet[0], f1), 'where it was dragged'); await until(barShown, 'the bar back', 5000);
    await page.key('z', CTRL); await until(`!BoardLoads.state().edited`, 'Ctrl+Z takes it back too', 5000);
    await page.key('y', CTRL); await until(`BoardLoads.state().edited`, 'Ctrl+Y does it again', 5000); await until(barShown, 'the bar', 5000);
    // a number typed in the bar is one change; inside a text field the keys keep their text meaning
    const x2 = Math.round(f1.x - 30); await field('x', x2);
    const f2 = (await state()).feet[0]; assert.ok(Math.abs(f2.x - x2) < 1e-6, 'typed: ' + JSON.stringify(f2));
    await press(`document.querySelector('#le-bar [data-le="z"]')`, 'the z field'); await page.key('z', CMD); await sleep(300);
    assert.ok(same((await state()).feet[0], f2), 'in a text field Cmd+Z is the field\'s: the view keeps the typed number');
    await page.key('Escape'); await sleep(200);
    await page.key('z', CMD); await until(`Math.abs(BoardLoads.state().feet[0].x-${f1.x})<1e-6`, 'Cmd+Z: the typed number taken back', 5000);
    // RESET taken back
    await press(`document.querySelector('#le-bar [data-le-act="reset"]')`, 'RESET'); await until(`!BoardLoads.state().edited`, 'RESET: the case\'s own loads', 5000);
    await page.key('z', CMD); await until(`BoardLoads.state().edited`, 'Cmd+Z: the moved loads back after RESET', 5000);
    assert.ok(same((await state()).feet[0], f1), 'as they were');
    // a list has no text to undo: with the scenario's list focused the keys undo the view
    await js(`document.getElementById('load-case').focus()`); await page.key('z', CMD);
    await until(`!BoardLoads.state().edited`, 'Cmd+Z with the scenario list focused: the drag taken back', 5000);
    // what the view shows: a part hidden (H) comes back; the section cut (S) goes and comes again
    const part = await js(`document.querySelector('#an-result [data-an-part]')?.dataset.anPart||''`); assert.ok(part, 'a weakest part to select');
    await press(`document.querySelector('#an-result [data-an-part]')`, 'the weakest part'); await until(`BoardViewer.selected()===${JSON.stringify(part)}`, 'selected', 5000);
    await page.key('h'); await until(`BoardViewer.hidden().includes(${JSON.stringify(part)})`, 'H hides it', 5000);
    await page.key('z', CMD); await until(`!BoardViewer.hidden().includes(${JSON.stringify(part)})`, 'Cmd+Z: shown again', 5000);
    await page.key('s'); await until(`BoardViewer.sec.on`, 'S: the section cut', 5000);
    await page.key('z', CMD); await until(`!BoardViewer.sec.on`, 'Cmd+Z: no cut', 5000);
    await page.key('z', CMD | SHIFT); await until(`BoardViewer.sec.on`, 'Cmd+Shift+Z: the cut again', 5000);
    await page.key('s'); await until(`!BoardViewer.sec.on`, 'S again: no cut', 5000);
  }],
]);
await page.close();
process.exit(failed ? 1 : 0);
