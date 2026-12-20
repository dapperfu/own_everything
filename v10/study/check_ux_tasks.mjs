// The tasks lane (10 Dec 2026 review; round 2: what the independent verifier proved): one circle per TASK, its card and X-ray, circles and heartbeats
// per tab (also on a project's page), a task whose parts this view does not show as a compact item (Assembly), the running stress run in Analysis (a finished
// campaign stays apart; 13 Dec: no ALL CASES table, no design code), the right panel's three groups and History, its chrome (the chat right under
// Activity, no blank band) and folded strip, the task's picture on its card, MESSAGE as a chip to the main chat, PAUSE and RESUME (also from a sibling task and
// on a project's own agent).
//   BOARD_WORK_DATA=<scratch data> python3 v10/study/seed_tasks_ui.py <png> <watched folder> > seed.json
//   node v10/study/check_ux_tasks.mjs <scratch-dashboard-url> <seed.json>
// Real pointer and key input (Input.dispatchMouseEvent / dispatchKeyEvent) for every action under test: tabs by their rail icons, groups and details by their
// summaries, circles, cards, the canvas. Never :8765. Every test also asserts zero page exceptions.
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { BOARD_PATH, launch, runTests, sleep, viewer } from './ux_cdp.mjs';

const [base0, seedFile] = process.argv.slice(2);
if (!base0 || !seedFile) { console.error('usage: check_ux_tasks.mjs <dashboard-url> <seed.json>'); process.exit(2); }
if (/:8765\b/.test(base0)) { console.error('REFUSED: :8765 is the live dashboard; run against a scratch copy'); process.exit(2); }
const base = base0.replace(/\/+$/, ''), seed = JSON.parse(await readFile(seedFile, 'utf8')), T = seed.tasks, S = seed.stress, AP = seed.approvals, PJ = seed.project;
const page = await launch({ width: 1440, height: 900 });
const { js, until } = page;
const state = () => js(`fetch('/api/state').then(r=>r.json())`);
const mk = id => `.wmb[data-mk="k:${id}"]`;
let stressId = '', frontId = '';
async function center(sel) {                                        // (scrolled into view first: a row below the fold is clicked where it shows)
  await js(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});if(e)e.scrollIntoView({block:'center',inline:'nearest'})})()`); await sleep(150);
  const b = await page.box(sel); assert.ok(b, 'on screen: ' + sel); return b;
}
const shown = sel => until(`(()=>{const b=document.querySelector(${JSON.stringify(sel)});return b&&!b.hidden&&b.getBoundingClientRect().width>0})()`, 'shown: ' + sel, 20000);
async function clickSel(sel) { const b = await center(sel); await page.click(b.x, b.y); return b; }
async function tab(w) {                                             // a workspace by its rail icon (real pointer input)
  if ((await js('BoardViewer.ws()')) === w) return;
  await clickSel(`#rail [data-ws="${w}"]`); await until(`BoardViewer.ws()==='${w}'`, 'the ' + w + ' tab'); await sleep(400);
}
async function display(v) {                                        // the display menu (its buttons show at once on a wide screen, else behind their toggle)
  if (!(await page.box(`#disp [data-v="${v}"]`))) await clickSel('#display-toggle');
  await clickSel(`#disp [data-v="${v}"]`);
}
async function open() {
  await page.goto(base + BOARD_PATH);          // (13 Dec: the board at its project path; '/' opens the Projects page)
  await until('window.BoardWork && BoardWork.live() && BoardWork.tasks().length >= 9', 'the page live with its tasks', 90000);
  await tab('design');
  await js(`BoardViewer.side.mode && BoardViewer.side.mode('all')`);          // (11 Dec: ACTIVITY is closed by default; these checks read its groups, so every group is shown, as a drag down does)
  await until(`document.querySelectorAll('.wmb[data-mk^="k:"]').length >= 4 && [...document.querySelectorAll('.wmb[data-mk^="k:"]')].every(b=>!b.hidden)`, 'the circles placed', 20000);
}
const markers = () => js(`[...document.querySelectorAll('.wmb[data-mk]')].filter(b=>!b.hidden).map(b=>({k:b.getAttribute('data-mk'),t:b.title}))`);
const look = () => js(`({disp:BoardViewer.disp(),sel:BoardViewer.selection(),card:!!document.querySelector('.wcard:not(.prev)')})`);

await open();
const failed = await runTests(page, [
  ['T1 one circle per task: one agent\'s two tasks are two circles; the stress campaign is ONE task with its agent; the morning\'s finished campaign is another, DONE', async () => {
    const L = await markers(), keys = L.map(m => m.k);
    for (const id of [T.two_a, T.two_b, T.same_a, T.same_b]) assert.ok(keys.includes('k:' + id), 'a circle for ' + id + ': ' + keys);
    assert.match(L.find(m => m.k === 'k:' + T.two_a).t, /^Widen the front deck/); assert.match(L.find(m => m.k === 'k:' + T.two_b).t, /^Check the deck brackets/);
    for (const m of L) assert.doesNotMatch(m.t, /agents returned|Workflow|newest:/i, 'an internal line on a circle: ' + m.t);
    const st = await state(), camp = st.tasks.filter(t => [S.job, S.run, S.agent].some(j => (t.jobs || []).includes(j)));
    assert.equal(camp.length, 1, 'the running campaign (its agent, its waiter and its run) is ONE task: ' + JSON.stringify(camp.map(t => t.id)));
    assert.ok(!st.tasks.some(t => (t.jobs || []).includes(S.workflow)), 'the Workflow run itself is never a task');
    assert.deepEqual([camp[0].n, camp[0].N, camp[0].half, camp[0].state], [6, 44, ['plain', 'rear'], 'working'], 'its case progress and halves');
    stressId = camp[0].id;
    const front = st.tasks.filter(t => (t.jobs || []).includes(S.front));
    assert.equal(front.length, 1); frontId = front[0].id;
    assert.deepEqual([front[0].state, front[0].half, front[0].n, front[0].N], ['done', ['front'], 22, 22], 'the finished front campaign: its own task, DONE');
    assert.ok(!front[0].jobs.some(j => [S.job, S.run].includes(j)), 'never merged with the running one');
    assert.ok(!st.tasks.some(t => /^(?:cd|bash|python)\b|&&|\/Users\//.test(t.now || '')), 'no raw command as a task\'s now');
  }],
  ['T1 two tasks on one part: two circles, each with its own card, apart on the screen', async () => {
    const a = await center(mk(T.same_a)), b = await center(mk(T.same_b));
    assert.ok(Math.hypot(a.x - b.x, a.y - b.y) >= 30, 'the two circles on bayf overlap: ' + JSON.stringify([a, b]));
    await page.click(a.x, a.y); await until(`document.querySelector('.wcard:not(.prev) h4')?.textContent==='Seal the battery box'`, 'its card');
    await page.click(b.x, b.y); await until(`document.querySelector('.wcard:not(.prev) h4')?.textContent==='Move the fuse holder'`, 'the other card');
    assert.equal(await js(`document.querySelectorAll('.wcard:not(.prev)').length`), 1, 'one card at a time');
    await page.key('Escape'); await until(`!document.querySelector('.wcard:not(.prev)')`, 'closed');
  }],
  ['T2 a circle\'s card X-rays its parts through the one selection; Esc, and a click on the bare canvas, put back the owner\'s own selection and display (LINES + the part selected)', async () => {
    const parts = await js(viewer.parts), circles = await js(`[...document.querySelectorAll('.wmb[data-mk]')].filter(b=>!b.hidden).map(b=>{const r=b.getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2]})`);
    const pick = Object.keys(parts).map(i => [i, parts[i]]).find(([i, p]) => circles.every(c => Math.hypot(c[0] - p[0], c[1] - p[1]) > 60) && !/deck_f|bayf|clip_/.test(i));
    assert.ok(pick, 'a part to select away from the circles');
    await display('lines'); await until(`BoardViewer.disp()==='lines'`, 'the LINES display');
    await page.click(pick[1][0], pick[1][1]); await until(`BoardViewer.selection().length===1`, 'the owner\'s own part selected');
    const before = await look(); assert.equal(before.disp, 'lines');
    await clickSel(mk(T.two_a)); await until(`!!document.querySelector('.wcard:not(.prev)')`, 'the card');
    const c = await js(`(()=>{const c=document.querySelector('.wcard:not(.prev)');return {h:c.querySelector('h4').textContent,now:c.querySelector('.wnow').textContent,meta:c.querySelector('.wmeta').textContent,parts:(c.querySelector('.wparts')||{}).textContent}})()`);
    assert.equal(c.h, 'Widen the front deck'); assert.equal(c.now, 'Moving the deck edge 2 mm out'); assert.match(c.meta, /Design · working · since \d\d:\d\d/); assert.ok(c.parts, 'its parts named');
    let l = await look(); assert.equal(l.disp, 'xray', 'the X-ray display'); assert.ok(l.sel.some(i => i.split('@')[0] === 'deck_f'), 'its part is the selection: ' + l.sel);
    await page.key('Escape'); await until(`!document.querySelector('.wcard:not(.prev)')`, 'Esc closes it');
    l = await look(); assert.equal(l.disp, 'lines', 'the display put back'); assert.deepEqual(l.sel, before.sel, 'the selection put back');
    await clickSel(mk(T.two_b)); await until(`BoardViewer.disp()==='xray'`, 'X-ray again');
    const empty = await js(viewer.empty); assert.ok(empty, 'an empty point on the canvas');
    await page.click(empty[0], empty[1]); await until(`!document.querySelector('.wcard:not(.prev)')`, 'a click on the bare canvas closes it');
    await sleep(300); l = await look();
    assert.equal(l.disp, 'lines', 'the display put back after a click on the canvas'); assert.deepEqual(l.sel, before.sel, 'the owner\'s selection put back, not cleared by that click');
    await display('shaded'); await page.key('Escape');
  }],
  ['T3 each tab shows only its own tasks (by its rail icon): Analysis the stress run, Manufacturing the BOM tab\'s part task and part-less one (12 Dec: the BOM is in Manufacturing) as a compact item; builder work on no tab', async () => {
    const st = await state(), builder = st.tasks.find(t => (t.jobs || []).includes(seed.builder));
    assert.ok(builder && builder.builder && !builder.ws, 'the builder job is builder work with no tab: ' + JSON.stringify(builder));
    await tab('analysis'); await shown(mk(stressId));
    let keys = (await markers()).map(m => m.k); assert.deepEqual(keys.filter(k => k.startsWith('k:')), ['k:' + stressId], 'Analysis: only its running task');
    await tab('manufacturing'); await shown(mk(T.bom_part));          // (12 Dec: the BOM merged into Manufacturing: a task opened on the BOM tab shows there)
    keys = (await markers()).map(m => m.k); assert.deepEqual(keys.filter(k => k.startsWith('k:')), ['k:' + T.bom_part], 'Manufacturing: only the BOM task on a part');
    assert.match(await js(`document.getElementById('wtl').innerText`), /Update the fuse prices/, 'the part-less BOM task, a compact item');
    await clickSel(`#wtl [data-task="${T.bom_partless}"]`); await until(`document.querySelector('.wcard:not(.prev) h4')?.textContent==='Update the fuse prices'`, 'its card');
    await page.key('Escape');
    for (const w of ['design', 'analysis', 'assembly', 'manufacturing']) {          // (12 Dec: no BOM tab)
      await tab(w);
      assert.ok(!(await js(`!!document.querySelector('.wmb[data-mk="k:${builder.id}"],#wtl [data-task="${builder.id}"]')`)), 'builder work on the ' + w + ' tab');
    }
    await tab('design');
  }],
  ['T3 Assembly: a task whose part this step does not show is a compact item there (never a heartbeat with nothing in the tab); its card opens from it', async () => {
    await tab('assembly');
    await until(`(()=>{const c=document.querySelector('${mk(T.assembly)}'),i=document.querySelector('#wtl [data-task="${T.assembly}"]');return (c&&!c.hidden)||(i&&i.getBoundingClientRect().width>0)})()`, 'the Assembly task in its tab', 20000);
    const g = await js(`({circle:(()=>{const c=document.querySelector('${mk(T.assembly)}');return !!c&&!c.hidden})(),item:!!document.querySelector('#wtl [data-task="${T.assembly}"]'),shown:!!BoardViewer.anchor(${JSON.stringify(seed.asm_part)}),beat:document.querySelector('#rail [data-ws="assembly"]').classList.contains('act')})`);
    assert.ok(g.beat, 'the Assembly icon beats');
    assert.equal(g.shown, false, 'the seed\'s part is not shown in this step (else this test proves nothing): ' + seed.asm_part);
    assert.ok(g.item && !g.circle, 'its part not shown: a compact item, no circle: ' + JSON.stringify(g));
    // (13 Dec, NEXT 5.8) ONE click: since K4 the item is kept in place across tasks updates (check_ux_task_click), so the retry (up to 3 clicks) could only
    // hide a regression. Under a high load the Assembly view may still be loading: the click waits until the item stays where it is (the same box twice)
    await until(`(()=>{const e=document.querySelector('#wtl [data-task="${T.assembly}"]');if(!e)return false;const r=e.getBoundingClientRect(),k=[r.left,r.top,r.width,r.height].map(Math.round).join(),o=window.__t3At;window.__t3At=k;return r.width>0&&o===k})()`, 'the item settled where it is', 20000);
    await clickSel(`#wtl [data-task="${T.assembly}"]`);
    await until(`document.querySelector('.wcard:not(.prev) h4')?.textContent==='Check the rail screw access'`, 'its card (one click)', 20000);
    await page.key('Escape'); await tab('design');
  }],
  ['T3 a tab icon beats when its tasks run, and hovering it lists them (title and now)', async () => {
    const act = await js(`[...document.querySelectorAll('#rail [data-ws]')].filter(b=>b.classList.contains('act')).map(b=>b.dataset.ws).sort()`);
    assert.deepEqual(act, ['analysis', 'assembly', 'design', 'manufacturing'], 'the beating tabs (12 Dec: the BOM tab\'s tasks beat on Manufacturing)');
    const b = await center('#rail [data-ws="analysis"]'); await page.mouse('mouseMoved', b.x, b.y); await sleep(300);
    const pop = await js(`(()=>{const p=document.getElementById('wsl');return p&&!p.hidden?p.innerText:''})()`);
    assert.match(pop, /Analysis · 1 running/i); assert.match(pop, /Stress test rear and plain halves/i); assert.match(pop, /LC6 twist/i);
    await page.mouse('mouseMoved', 700, 500); await sleep(200);
    assert.ok(await js(`document.getElementById('wsl').hidden`), 'the list goes when the pointer leaves');
  }],
  // (13 Dec: the case selector is enough, and every text on the left reads plainly to anyone) no ALL CASES table to open; the running run's line
  // says its halves and cases in words, never a design's code
  ['T4 Analysis: the running stress run beside the results (halves, cases, another design in words); no ALL CASES table; its line opens its card', async () => {
    await tab('analysis'); await until(`document.querySelector('#stress-live .slive')`, 'the running run in Analysis');
    const t = await js(`document.querySelector('#stress-live .slive').innerText`);
    assert.match(t, /Stress test rear and plain halves/); assert.match(t, /Rear half \+ Rear half, plain plates/); assert.match(t, /6 of 44 cases/);
    assert.doesNotMatch(t, new RegExp(seed.design), 'no design code: ' + t);
    const here = await js(`String(window.BOARD.review.design||'')`), other = !!here && !here.startsWith(seed.design) && !seed.design.startsWith(here);
    if (other) assert.match(t, /another design/, 'a run of another design says so in words: ' + t); else assert.doesNotMatch(t, /another design/, t);
    assert.doesNotMatch(t, /Front half/, 'the finished front campaign is not running');
    assert.ok(!(await js(`!!document.querySelector('.map-source')`)), 'no "Stress map <case>" echo line');
    const warn = await js(`(()=>{const w=document.getElementById('ltag');return w&&!w.hidden?w.textContent:''})()`);
    if (warn) assert.doesNotMatch(warn, /^Stress map|^LC\d/, 'a warning, never the selector again: ' + warn);
    assert.equal(await js(`!!document.querySelector('#ws-analysis .stress-results, #pane-stress')`), false, 'no ALL CASES table');
    await clickSel('#stress-live .slive'); await until(`document.querySelector('.wcard:not(.prev) h4')?.textContent==='Stress test rear and plain halves'`, 'its card from Analysis');
  }],
  ['T9 the task\'s newest picture is on its card (the stress map of its part), with its cases so far', async () => {
    await tab('analysis');
    if (await js(`document.querySelector('.wcard:not(.prev) h4')?.textContent!=='Stress test rear and plain halves'`)) { await clickSel(mk(stressId)); }
    await until(`!!document.querySelector('.wcard:not(.prev) .wpic1 img')`, 'the picture on the stress card', 30000);
    assert.match(await js(`document.querySelector('.wcard:not(.prev) .wpic1 img').getAttribute('src')`), /stress_deck_r_lc3\.png/);
    await until(`document.querySelector('.wcard:not(.prev) .wpic1 img').naturalWidth>0`, 'the picture loads');
    assert.ok((await js(`document.querySelectorAll('.wcard:not(.prev) .sn > div').length`)) >= 5, 'its cases done so far');
    await page.key('Escape'); await tab('design');
  }],
  ['T10 the card has only PAUSE and MESSAGE; PAUSE pauses its agent (grey circle, RESUME); its sibling task (same agent) shows paused and its RESUME resumes', async () => {
    await page.key('Escape'); await tab('design'); await shown(mk(T.two_a)); await clickSel(mk(T.two_a)); await until(`!!document.querySelector('.wcard:not(.prev) .wca')`, 'the card');
    assert.deepEqual(await js(`[...document.querySelectorAll('.wcard:not(.prev) .wca button')].map(b=>b.getAttribute('data-c'))`), ['pause', 'msg']);
    await clickSel('.wcard:not(.prev) [data-c="pause"]');
    await until(`!!document.querySelector('.wcard:not(.prev) [data-c="resume"]')`, 'RESUME after PAUSE');
    let st = await state(), P = st.control.pauses.filter(p => p.task === T.two_a);
    assert.equal(P.length, 1, 'one pause for its one agent'); assert.equal(P[0].sid, 'a1b2c3d4');
    await until(`document.querySelector('${mk(T.two_a)}')?.classList.contains('z')`, 'the circle grey (paused)', 15000);
    assert.match(await js(`document.querySelector('.wcard:not(.prev) .wmeta').textContent`), /paused until/);
    await page.key('Escape'); await until(`document.querySelector('${mk(T.two_b)}')?.classList.contains('z')`, 'the sibling task shows paused (its agent is)', 15000);
    await shown(mk(T.two_b)); await clickSel(mk(T.two_b)); await until(`!!document.querySelector('.wcard:not(.prev) [data-c="resume"]')`, 'RESUME on the sibling');
    await clickSel('.wcard:not(.prev) [data-c="resume"]');
    await until(`!!document.querySelector('.wcard:not(.prev) [data-c="pause"]')`, 'PAUSE again after RESUME on the sibling');
    assert.equal(await js(`(document.getElementById('wc-err')||{}).textContent||''`), '', 'no error');
    st = await state(); assert.equal(st.control.pauses.length, 0, 'its agent resumed');
    await page.key('Escape'); await until(`!document.querySelector('${mk(T.two_a)}')?.classList.contains('z')`, 'both circles back', 15000);
    await shown(mk(T.two_a)); await clickSel(mk(T.two_a)); await until(`!!document.querySelector('.wcard:not(.prev) [data-c="pause"]')`, 'the card again');
  }],
  ['T10 MESSAGE attaches the task to the main chat as a chip (several, each removable, each part named once); sent, its context goes with the message to the coordinator', async () => {
    await clickSel('.wcard:not(.prev) [data-c="msg"]');
    await until(`[...document.querySelectorAll('#chsn .tchip')].some(c=>c.textContent.includes('Widen the front deck'))`, 'the chip on the composer');
    assert.equal(await js(`document.querySelector('.wcard:not(.prev) [data-c="msg"]').getAttribute('aria-pressed')`), 'true');
    await page.key('Escape'); await shown(mk(T.two_b)); await clickSel(mk(T.two_b)); await clickSel('.wcard:not(.prev) [data-c="msg"]'); await page.key('Escape');
    await until(`document.querySelectorAll('#chsn .tchip').length===2`, 'two chips');
    const names = await js(`document.querySelectorAll('#chsn .tchip')[1].textContent`), list = names.split('·').slice(1).join('·').split(',').map(s => s.replace(/×$/, '').trim()).filter(Boolean);
    assert.equal(new Set(list).size, list.length, 'each part named once on a chip: ' + names);
    await clickSel('#chsn .tchip:last-child [data-tchip]'); await until(`document.querySelectorAll('#chsn .tchip').length===1`, 'one removed');
    await js(`(()=>{const s=document.getElementById('chat-provider');s.value='vscode';s.dispatchEvent(new Event('change',{bubbles:true}))})()`); await sleep(400);
    await clickSel('#cht'); await page.type('Do this test with the second load case too.'); await page.key('Enter');
    await until(`!document.querySelector('#chsn .tchip')`, 'the chip goes with the message');
    const st = await state(), m = st.inbox.filter(q => (q.tasks || []).length).pop();
    assert.ok(m && m.to.main, 'a message to the main session (the coordinator)');
    assert.equal(m.text, 'Do this test with the second load case too.');
    assert.deepEqual([m.tasks[0].id, m.tasks[0].title, m.tasks[0].ws, m.tasks[0].parts], [T.two_a, 'Widen the front deck', 'design', ['deck_f']]);
    assert.equal(m.tasks[0].by[0].sid, 'a1b2c3d4', 'the agent serving it, in the hidden context');
    await until(`[...document.querySelectorAll('#chl .tchips .tchip')].some(c=>c.textContent.includes('Widen the front deck'))`, 'the chat shows the chip on the message');
  }],
  ['T6 Activity: NEEDS YOU, RUNNING, DONE and a History row; pending items wait for you, the rest move on; the finished campaign is in DONE with its result', async () => {
    const groups = await js(`[...document.querySelectorAll('#pane-activity > :not([hidden])')].map(e=>e.id)`);
    assert.deepEqual(groups, ['approvals', 'ag-run', 'ag-done', 'ag-hist']);
    assert.equal(await js(`document.querySelector('#approvals .apv-h strong').textContent`), 'NEEDS YOU');
    const where = await js(`Object.fromEntries([...document.querySelectorAll('#pane-activity [data-apv-id]')].map(c=>[c.getAttribute('data-apv-id'),c.closest('#apv-run')?'run':c.closest('#apv-done')?'done':c.closest('#apv-old')?'old':c.closest('#approvals')?'need':'?']))`);
    assert.deepEqual([where[AP.pending], where[AP.decision], where[AP.running], where[AP.done], where[AP.failed], where[AP.declined], where[AP.withdrawn]], ['need', 'need', 'run', 'done', 'done', 'old', 'old'], JSON.stringify(where));
    assert.match(await js(`document.getElementById('needs-questions').innerText`), /Deck width at the hinge/i, 'the question waits for you');
    assert.match(await js(`document.getElementById('need-issues').textContent`), /Thread locker on the belt guard screws/, 'the agent\'s issue waits for APPROVE (in the Issues row)');
    // (12 Dec, demo audit MF12: one count per item) the measurement question waits once, as the question above; its BOM task 'Provide measurement' is no
    // second row in Issues, so the row counts the agent's issue and the engineering issues shown (it counted the question again: >= 2)
    assert.ok(await js(`document.getElementById('need-iss').closest('#approvals')!==null && +document.getElementById('need-iss-n').textContent>=1`), 'the issues to review: one row in NEEDS YOU with their count');
    assert.ok(!(await js(`[...document.querySelectorAll('#activity-needs > details')].some(d=>!d.hidden && /Deck width at the hinge/.test(d.textContent))`)), 'the measurement question is not counted again as an issue');
    await until(`+document.getElementById('need-iss-n').textContent === document.querySelectorAll('#need-issues > *').length + [...document.querySelectorAll('#activity-needs > details')].filter(d=>!d.hidden).length`, 'the Issues row counts the rows it shows', 10000);
    assert.ok(await js(`document.getElementById('need-none').hidden`), 'something waits: no "Nothing waits" line');
    const rows = await js(`[...document.querySelectorAll('#ag-run-b .atk')].map(r=>r.innerText.replace(/\\s+/g,' '))`);
    assert.equal(rows.length, T.idle ? 10 : 9, 'RUNNING: the tasks: ' + rows.join(' / '));
    assert.ok(rows.some(r => /Tasks .*BUILDER/.test(r)), 'the builder work, marked: ' + rows.join(' / '));
    // (20 Dec) RUNNING shows only live work: a task with no sign of life for 3 h stays, grey and last, said IDLE and never counted; one waiting on the
    // owner (blocked) is in NEEDS YOU with its line, not in RUNNING (seed_tasks_ui.py makes both; the gate runs main's seed, so the branch that added
    // them was checked with its own seed)
    if (T.idle) {
    const q = await js(`(()=>{const L=[...document.querySelectorAll('#ag-run-b .atk')],i=document.querySelector('#ag-run-b .atk[data-task="${T.idle}"]'),w=document.querySelector('#need-more .atk[data-task="${T.wait}"]');
      return {last:L[L.length-1]===i,grey:!!i&&i.classList.contains('paused'),say:i?i.querySelector('small').textContent:'',ring:i?i.querySelector('.rg').className:'',
        n:+document.getElementById('ag-run-n').textContent,live:L.filter(r=>!r.classList.contains('paused')).length,apv:window.BoardApprovals?BoardApprovals.counts().run:0,
        wait:w?w.innerText.replace(/\\s+/g,' '):'',waitRun:!!document.querySelector('#ag-run-b [data-task="${T.wait}"]')}})()`);
    assert.ok(q.last && q.grey && /^IDLE · Last step three hours ago/.test(q.say) && /\bz\b/.test(q.ring) && !/spin/.test(q.ring), 'the idle task: last, grey, IDLE: ' + JSON.stringify(q));
    assert.equal(q.n, q.live + q.apv, 'RUNNING counts only live work (the idle row not counted): ' + JSON.stringify(q));
    assert.ok(/Publish the release.*Waits on your OK to publish/.test(q.wait) && !q.waitRun, 'the task waiting on the owner: in NEEDS YOU, not RUNNING: ' + JSON.stringify(q));
    }
    assert.ok(!(await js(`/withdrawn/i.test(document.getElementById('approvals').innerText)`)), 'nothing withdrawn in NEEDS YOU');
    if (!(await js(`document.getElementById('ag-done').open`))) await clickSel('#ag-done > summary');
    await until(`!!document.querySelector('#ag-done-b .atk[data-task="${frontId}"]')`, 'the finished front campaign in DONE');
    assert.match(await js(`document.querySelector('#ag-done-b .atk[data-task="${frontId}"]').innerText`), /Stress test front half[\s\S]*22 cases: 22 pass/);
    await clickSel('#ag-done > summary');
    await clickSel(`#ag-run-b .atk[data-task="${stressId}"]`);
    await until(`BoardViewer.ws()==='analysis' && document.querySelector('.wcard:not(.prev) h4')?.textContent==='Stress test rear and plain halves' && BoardViewer.disp()==='xray'`, 'a RUNNING row: its tab, its card, X-ray');
    await page.key('Escape'); await tab('design');
  }],
  ['T7 the panel\'s chrome: ACTIVITY as a title (no underline), no caret, Chat right under Activity, the fold chevron is the left panel\'s, mirrored; the splitter says what it does', async () => {
    const c = await js(`(()=>{const a=document.querySelector('#stabs [data-t=activity]'),cs=getComputedStyle(a),f=document.getElementById('sfold'),t=document.getElementById('tfold'),fb=f.getBoundingClientRect(),tb=t.getBoundingClientRect();
      const pa=document.getElementById('pane-activity').getBoundingClientRect(),ch=document.getElementById('chat').getBoundingClientRect(),sh=document.querySelector('#side .sh').getBoundingClientRect();
      return {line:cs.borderBottomColor,lcar:!!document.getElementById('lcar'),fpath:f.querySelector('path').getAttribute('d'),tpath:t.querySelector('path').getAttribute('d'),fw:[fb.width,fb.height],tw:[tb.width,tb.height],
        gap:Math.round(ch.top-pa.bottom),corner:Math.round(sh.right-fb.right),split:document.getElementById('hdiv').title}})()`);
    assert.match(c.line, /rgba\(0, 0, 0, 0\)|transparent/, 'no tab underline: ' + c.line);
    assert.equal(c.lcar, false, 'no separate open-arrow on Activity');
    assert.equal(c.fpath, 'M6 3.5l4.5 4.5L6 12.5'); assert.equal(c.tpath, 'M10 3.5L5.5 8l4.5 4.5'); assert.deepEqual(c.fw, c.tw, 'the same button size');
    assert.ok(c.gap <= 8 && c.gap >= 0, 'Chat right under Activity (the splitter only): ' + c.gap); assert.ok(c.corner <= 12, 'the fold at the header corner: ' + c.corner);
    assert.doesNotMatch(c.split, /chat only/, 'the splitter\'s tooltip says what it does: ' + c.split);
  }],
  ['T8 the line between Activity and the chat follows the pointer both ways: an open group stays open and scrolls; only a release with Activity at its two rows closes it', async () => {
    // (13 Dec: a small pull on the chat closed Activity, and its running list could not scroll)
    const side = () => js(`(()=>{const s=document.getElementById('side'),p=document.getElementById('pane-activity');return {one:s.classList.contains('act-one'),closed:s.classList.contains('act-closed'),
      h:Math.round(p.getBoundingClientRect().height),sh:p.scrollHeight,ch:p.clientHeight,top:p.scrollTop};})()`);
    async function dragLine(dy) {
      const b = await page.box('#hdiv');
      await page.mouse('mouseMoved', b.x, b.y); await page.mouse('mousePressed', b.x, b.y, { button: 'left', buttons: 1, clickCount: 1 });
      const n = Math.max(3, Math.round(Math.abs(dy) / 10));
      for (let i = 1; i <= n; i++) { await page.mouse('mouseMoved', b.x, b.y + dy * i / n, { buttons: 1 }); await sleep(20); }
      await page.mouse('mouseReleased', b.x, b.y + dy, { button: 'left', buttons: 0, clickCount: 1 }); await sleep(500);
    }
    async function scrolls(what) {                                  // a real wheel over Activity moves its list (the browser animates it: waited for, up to 3 s)
      const s = await side(); if (s.sh <= s.ch + 20) return;           // (nothing to scroll at this height)
      const b = await page.box('#pane-activity'); await page.mouse('mouseMoved', b.x, b.y);
      await page.send('Input.dispatchMouseEvent', { type: 'mouseWheel', x: b.x, y: b.y, deltaX: 0, deltaY: 200 });
      await until(`document.getElementById('pane-activity').scrollTop > ${s.top}`, what + ': the wheel scrolls Activity\'s list', 3000);
      await js(`document.getElementById('pane-activity').scrollTop = ${s.top}`);
    }
    await tab('design'); await js(`BoardViewer.side.mode('closed')`); await sleep(300);
    await clickSel('#sneeds [data-need="run"]'); await sleep(500);
    const s0 = await side(); assert.ok(s0.one && s0.h > 150, 'the RUNNING icon opens its group: ' + JSON.stringify(s0));
    await dragLine(-(s0.h - 120));                                  // the chat pulled up until Activity keeps about 120 px
    const s1 = await side(); assert.ok(s1.one && !s1.closed && Math.abs(s1.h - 120) <= 14, 'pulled up, the group stays open with less room: ' + JSON.stringify({ s0, s1 }));
    await scrolls('pulled up');
    await dragLine(60); const s2 = await side(); assert.ok(s2.one && Math.abs(s2.h - s1.h - 60) <= 8, 'pushed down 60 px, it gets 60 px more: ' + JSON.stringify({ s1, s2 }));
    await scrolls('pushed down');
    await dragLine(-(s2.h + 60)); const s3 = await side(); assert.ok(s3.closed, 'released with Activity pulled up to its two rows: closed ' + JSON.stringify(s3));
    await clickSel('#sneeds [data-need="run"]'); await sleep(500);
    const s4 = await side(); assert.ok(s4.one && s4.h >= 150, 'its icon opens it again with room to read: ' + JSON.stringify(s4));
    await scrolls('opened again');
    await js(`BoardViewer.side.mode('all')`); await sleep(300);          // (the tests below read every group)
  }],
  ['T3/T7/T10 a project\'s page: its tabs beat while its agent\'s tasks run; Activity as tall as what it shows (no blank band above the chat); PAUSE holds the project\'s own agent, RESUME frees it', async () => {
    assert.ok(PJ && PJ.id, 'the seed made the project\'s tasks: ' + JSON.stringify(PJ));
    await page.goto(base + '/p/' + PJ.id + '/');
    await until(`window.BoardWork && BoardWork.live() && BoardWork.tasks().some(t=>t.id===${JSON.stringify(PJ.design)})`, 'the project page live with its tasks', 90000);
    if (await js(`document.getElementById('side').classList.contains('folded')`)) await clickSel('#sfold');
    await js(`BoardViewer.side.mode && BoardViewer.side.mode('all')`);
    await until(`['design','analysis'].every(w=>document.querySelector('#rail [data-ws="'+w+'"]')?.classList.contains('act'))`, 'its Design and Analysis icons beat', 20000);
    const gap = await js(`(()=>{const p=document.getElementById('pane-activity'),L=[...p.children].filter(e=>!e.hidden&&getComputedStyle(e).display!=='none'&&e.getBoundingClientRect().height>0),last=L[L.length-1].getBoundingClientRect(),ch=document.getElementById('chat').getBoundingClientRect();
      return {gap:Math.round(ch.top-last.bottom),pane:Math.round(p.getBoundingClientRect().height),scroll:p.scrollHeight>p.clientHeight+1}})()`);
    assert.ok(gap.scroll || gap.gap <= 24, 'no blank band between Activity\'s last row and the chat: ' + JSON.stringify(gap));
    await shown(mk(PJ.design)); await clickSel(mk(PJ.design)); await until(`document.querySelector('.wcard:not(.prev) h4')?.textContent==='Raise the backrest by 20 mm'`, 'the project task\'s card (titled by the agent\'s message)');
    assert.equal(await js(`document.querySelector('.wcard:not(.prev) [data-c="pause"]').disabled`), false, 'PAUSE works on a project task');
    await clickSel('.wcard:not(.prev) [data-c="pause"]'); await until(`!!document.querySelector('.wcard:not(.prev) [data-c="resume"]')`, 'RESUME after PAUSE');
    let c = await js(`fetch(location.pathname.replace(/\\/$/,'')+'/work/state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.control)`);
    assert.ok(c.pauses.some(p => p.actor === 'project' && !p.sid), 'the project\'s own agent is paused: ' + JSON.stringify(c));
    await clickSel('.wcard:not(.prev) [data-c="resume"]'); await until(`!!document.querySelector('.wcard:not(.prev) [data-c="pause"]')`, 'PAUSE again after RESUME');
    c = await js(`fetch(location.pathname.replace(/\\/$/,'')+'/work/state',{cache:'no-store'}).then(r=>r.json()).then(s=>s.control)`);
    assert.equal(c.pauses.length, 0, 'resumed');
    await page.key('Escape');
  }],
  ['T5 the panel folds to a slim strip that never goes: the chevron, then the icons stacked with their counts; an icon opens the panel at its group', async () => {
    await open();
    if (await js(`document.getElementById('side').classList.contains('folded')`)) await clickSel('#sfold');
    await clickSel('#sfold'); await until(`document.getElementById('side').classList.contains('folded')`, 'folded');
    const s = await js(`(()=>{const sd=document.getElementById('side').getBoundingClientRect(),B=[...document.querySelectorAll('#sneeds button')].map(b=>{const r=b.getBoundingClientRect();return {k:b.dataset.need,x:Math.round(r.left),y:Math.round(r.top),n:b.innerText.trim(),w:r.width}});
      const f=document.getElementById('sfold').getBoundingClientRect();return {w:sd.width,B,fy:f.top}})()`);
    assert.ok(s.w > 20 && s.w <= 40, 'a slim strip: ' + s.w);
    const K = s.B.map(b => b.k); assert.deepEqual(K, ['need', 'run', 'done', 'hist'], '11 Dec: needs you (0 shown), running, done, history: ' + K);
    assert.ok(s.B.every((b, i) => b.x === s.B[0].x && (!i || b.y > s.B[i - 1].y) && b.y > s.fy && (b.k === 'hist' || /^\d+$/.test(b.n))), 'stacked under the chevron, each with its count (history: none): ' + JSON.stringify(s.B));
    await clickSel('#sneeds [data-need="run"]');
    await until(`!document.getElementById('side').classList.contains('folded') && document.getElementById('ag-run').open`, 'the panel opens at RUNNING');
    await until(`(()=>{const r=document.getElementById('ag-run').getBoundingClientRect(),p=document.getElementById('pane-activity').getBoundingClientRect();return r.top>=p.top-2&&r.top<p.bottom-20})()`, 'RUNNING in view', 5000);
  }],
  ['phone 390: Activity\'s groups, the card at the bottom, no sideways scroll; dark theme', async () => {
    await page.send('Emulation.setDeviceMetricsOverride', { width: 390, height: 844, deviceScaleFactor: 2, mobile: true }); await page.reload();
    await until('window.BoardWork && BoardWork.live() && BoardWork.tasks().length >= 9', 'phone live', 90000);
    await clickSel('#ptabs [data-pm="activity"]'); await until(`document.getElementById('ag-run').getBoundingClientRect().height>0`, 'Activity on the phone');
    assert.ok(await js('document.documentElement.scrollWidth<=innerWidth+1'), 'no sideways scroll');
    const h = await js(`Math.min(...[...document.querySelectorAll('#ag-run-b .atk')].map(r=>r.getBoundingClientRect().height))`); assert.ok(h >= 44, 'rows of at least 44 px: ' + h);
    await clickSel(`#ag-run-b .atk[data-task="${T.two_a}"]`);
    await until(`document.body.dataset.pm==='3d' && document.querySelector('.wcard:not(.prev) h4')?.textContent==='Widen the front deck'`, 'a row opens the 3D with its card');
    const card = await js(`(()=>{const r=document.querySelector('.wcard:not(.prev)').getBoundingClientRect();return [r.left,r.right,r.bottom,innerWidth,innerHeight]})()`);
    assert.ok(card[0] >= 0 && card[1] <= card[3] && card[2] <= card[4], 'the card fits the phone: ' + card);
    await js(`BoardViewer.setTheme('dark')`); await sleep(300);
    assert.equal(await js(`document.documentElement.getAttribute('data-theme')`), 'dark');
    await js(`BoardViewer.setTheme('light')`);
  }],
]);
await page.close();
process.exit(failed ? 1 : 0);
