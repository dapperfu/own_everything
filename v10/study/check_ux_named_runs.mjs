// (12 Dec, ANA2: the checker's follow-ups on Analysis) a NAMED run (RUN THIS CASE over the 3D) is found and shown once it ends. (13 Dec: the
// selector picks a scenario, and that is how its runs are seen) each scenario lists its own runs only: the other scenarios' runs are found by choosing
// that scenario:
// NR1 RESULTS lists the open scenario's named runs, after its original forces, and none of another scenario's; each row says its name, its date, where it
//     ran and how it ended; they are there again after a reload
// NR2 a run is shown from its scenario: chosen in the selector, its run pressed: its loads on the model, its maps read from the run, its name in the
//     colours' line
// NR3 a shown run draws where ITS solver loaded each foot: a foot the asked pad could not carry is spread over the deck's whole width (fea8.py), and that
//     whole width is drawn, solid, not the small pad that was asked for; while that foot is edited, the pad as asked shows dashed over it
// NR4 'Original forces' (and another run) asks before it drops loads moved on the model that never ran: the standard question, KEEP THEM with the focus;
//     kept, they stay; dropped, the case's own come back; with nothing moved it asks nothing
// Needs a scratch dashboard with BOARD_COMPUTE_MOCK=1 (ui_checks_all.sh, ui_serve.sh): only a mock server runs, nothing real is contacted, and the check
// refuses to start a run otherwise. A mock run solves nothing, so NR3 widens the server's answer for its run to what fea8 records for a foot spread over
// the deck (check_compute.py checks that the server reads that record from a run's own results). Pictures (UI_SCREENSHOTS): the list, the run shown.
//   node v10/study/check_ux_named_runs.mjs <scratch-dashboard-url>
import assert from 'node:assert/strict';
import { args, launch, runTests, sleep } from './ux_cdp.mjs';

const { board } = args('check_ux_named_runs.mjs');          // (13 Dec: the board at its project path, /p/folding-board/)
const page = await launch();
const js = e => page.js(e), until = (e, what, ms = 30000) => page.until(e, what, ms);
const TAG = Math.random().toString(36).slice(2, 6);
const NAME_A = 'Tail heel ' + TAG, NAME_B = 'Brake heel ' + TAG, MOCK = 'Mock runs ' + TAG;
const api = (path = '', body) => js(`(async()=>{const t=document.querySelector('meta[name=board-token]').content;const r=await fetch('/api/compute'+${JSON.stringify(path)},${body ? `{method:'POST',headers:{'Content-Type':'application/json','X-Board-Token':t},body:JSON.stringify(${JSON.stringify(body)})}` : '{cache:"no-store"}'});return {status:r.status,j:await r.json()};})()`);
async function centre(expr, what) {
  const at = await js(`(()=>{const e=${expr};if(!e)return null;if(e.scrollIntoView)e.scrollIntoView({block:'nearest',inline:'nearest'});const r=e.getBoundingClientRect();return r.width||r.height?[r.x+r.width/2,r.y+r.height/2]:null;})()`);
  assert.ok(at, what + ': on screen'); return at;
}
async function press(expr, what) { const at = await centre(expr, what); await page.click(at[0], at[1]); }
async function analysis(theme = 'light', keep = false) {          // a fresh board page in Analysis (by way of a blank page: another hash alone never reloads)
  await page.goto('about:blank', 'true'); await page.goto(board + '#ws=analysis');
  if (!keep && await js(`(()=>{try{const n=sessionStorage.length;sessionStorage.clear();return n>0;}catch(e){return false;}})()`)) await page.reload();
  await js(`localStorage.setItem('folding-board-theme',${JSON.stringify(theme)});document.documentElement.setAttribute('data-theme',${JSON.stringify(theme)})`);
  await js(`BoardViewer.setWs('analysis')`);
  await until(`!!document.querySelector('#gz .lgrip') && !!window.BoardLoads && BoardLoads.state().case`, 'the forces on the model', 60000); await sleep(800);
}
const pick = id => js(`(()=>{const s=document.getElementById('load-case');s.value=${JSON.stringify(id)};s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
const GRIP = i => `(()=>{const c=document.querySelector('#gz .lgrip[data-i="${i}"]');if(!c)return null;const r=c.getBoundingClientRect();const p=[r.x+r.width/2,r.y+r.height/2];const e=document.elementFromPoint(p[0],p[1]);return e&&e.closest&&e.closest('#gz .lfoot[data-foot="${i}"]')?p:null;})()`;
async function take(i) {                                              // a click on foot i's grip: that foot is taken (its patch's corners show)
  const at = await js(GRIP(i)); assert.ok(at, 'foot ' + (i + 1) + ' can be taken on the model'); await page.click(at[0], at[1]);
  await until(`BoardLoads.state().on && BoardLoads.state().foot===${i}`, 'foot ' + (i + 1) + ' taken', 10000);
}
// (13 Dec: the pop-up shows only once a patch is moved) a real drag of foot i's grip moves it: the force bar shows
async function moveFoot(i) {
  for (const [dx, dy] of [[36, 14], [-36, -14]]) {
    const at = await js(GRIP(i)); assert.ok(at, 'foot ' + (i + 1) + ' can be taken on the model');
    await page.mouse('mouseMoved', at[0], at[1]); await sleep(100);
    await page.mouse('mousePressed', at[0], at[1], { button: 'left', buttons: 1, clickCount: 1 });
    for (let k = 1; k <= 8; k++) { await page.mouse('mouseMoved', at[0] + dx * k / 8, at[1] + dy * k / 8, { button: 'left', buttons: 1 }); await sleep(30); }
    await page.mouse('mouseReleased', at[0] + dx, at[1] + dy, { button: 'left', buttons: 0, clickCount: 1 }); await sleep(400);
    if (await js(`!document.getElementById('le-bar').hidden`)) return;
  }
  await until(`!document.getElementById('le-bar').hidden`, 'a foot moved: the force bar', 10000);
}
const rows = () => js(`[...document.querySelectorAll('#an-result .an-run')].map(e=>({run:e.dataset.run,pressed:e.getAttribute('aria-pressed'),name:e.querySelector('b').textContent,lines:[...e.querySelectorAll('small')].map(s=>s.textContent),seen:e.checkVisibility()}))`);
const RUNS = {};
let mockId = null;

const failed = await runTests(page, [
  ['NR1 the open scenario\'s named runs under RESULTS, after its original forces, none of another scenario\'s; name, date, where it ran, how it ended; also after a reload', async () => {
    await analysis();
    const s0 = await api();
    assert.equal(s0.j.mock, true, 'the scratch dashboard runs with BOARD_COMPUTE_MOCK=1 (nothing real is contacted): no run is started otherwise');
    const add = await api('/target', { name: MOCK, kind: 'mock', mock_case_s: 0.3, slots: 4, usd_h: 1, mock_memory_gb: 64 });
    assert.equal(add.status, 200, 'a mock server'); mockId = add.j.targets.find(t => t.name === MOCK).id;
    // two named runs of moved loads, as RUN THIS CASE sends them: Ride over a bump (both halves) and Brake over a bump (the rear half)
    for (const [cid, name, foot, dx] of [['LC1', NAME_A, 0, -60], ['LC3_rear', NAME_B, 0, 50]]) {
      await pick(cid); await until(`BoardLoads.state().case.id===${JSON.stringify(cid)}`, cid, 15000);
      const f = (await js(`BoardLoads.state()`)).feet[foot]; await js(`BoardLoads.set(${foot},{x:${f.x + dx}})`);
      const feet = await js(`BoardLoads.solver()`), cur = await js(`BoardLoads.current()`); await js(`BoardLoads.reset()`);
      const r = await api('/run', { study: 'board', scope: 'case', case: cid, runs: cur.runs, name, feet, target: mockId });
      assert.equal(r.status, 201, 'the run starts on the mock server: ' + JSON.stringify(r.j)); RUNS[cid] = { run: r.j.run, name, feet, scenario: cur.name };
    }
    let all = [];
    for (let i = 0; i < 300; i++) { all = (await api('/runs')).j.runs; if (Object.values(RUNS).every(x => all.some(r => r.run === x.run))) break; await sleep(200); }
    for (const x of Object.values(RUNS)) assert.ok(all.some(r => r.run === x.run && r.state === 'done'), x.name + ' ended: ' + JSON.stringify(all.map(r => [r.name, r.state])));
    const want = await js(`(()=>{const L=${JSON.stringify(all)},d=t=>{const x=new Date(t*1000),p=n=>(n<10?'0':'')+n;return 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split(' ')[x.getMonth()]+' '+x.getDate()+' '+p(x.getHours())+':'+p(x.getMinutes());};
      return Object.fromEntries(L.map(r=>[r.run,d(r.t1)]));})()`);
    for (const reload of [false, true]) {
      await analysis('light', reload);
      for (const [cid, mine, other] of [['LC1', RUNS.LC1, RUNS.LC3_rear], ['LC3_rear', RUNS.LC3_rear, RUNS.LC1]]) {
        await pick(cid);
        await until(`BoardLoads.state().case.id===${JSON.stringify(cid)} && !!document.querySelector('#an-result .an-run[data-run="${mine.run}"]')`, cid + ': its runs listed' + (reload ? ' after a reload' : ''), 20000);
        const R = await rows(), own = all.filter(r => r.case_id === cid).length, i = R.findIndex(r => r.run === mine.run);
        assert.ok(R[0].run === '' && R[0].name === 'Original forces' && R[0].pressed === 'true' && !R[0].lines.length, cid + ': its original forces first, the ones shown: ' + JSON.stringify(R[0]));
        assert.equal(R.length, 1 + own, cid + ': its own runs only: ' + JSON.stringify(R.map(r => r.name)));
        assert.ok(!R.some(r => r.run === other.run) && !(await js(`!!document.querySelector('#an-result details, #an-result summary')`)), cid + ': no run of another scenario, no fold of them');
        assert.deepEqual(R[i].lines, [want[mine.run] + ' · ' + MOCK, 'simulated'], cid + ': its date, where it ran, how it ended: ' + JSON.stringify(R[i]));
        assert.ok(R[i].name === mine.name && R[i].seen, cid + ': its name, in sight');
      }
    }
    await page.shot('named-runs-list');
  }],
  ['NR2 a run is shown from its scenario: chosen in the selector, its run pressed: its loads, its maps from the run, its name in the colours\' line', async () => {
    const B = RUNS.LC3_rear; assert.ok(B, 'NR1 made the runs');
    await pick('LC3_rear'); await until(`BoardLoads.state().case.id==='LC3_rear' && !!document.querySelector('#an-result .an-run[data-run="${B.run}"]')`, 'the scenario, its run listed', 20000);
    const before = page.requests.length;
    await press(`document.querySelector('#an-result .an-run[data-run="${B.run}"]')`, B.name);
    await until(`BoardLoads.state().case.id==='LC3_rear' && BoardLoads.shown()===${JSON.stringify(B.run)}`, 'the run shown', 15000);
    const near = (a, b) => a && a.length === b.length && a.every((f, i) => ['x', 'z', 'kN', 'l', 'w'].every(k => Math.abs(f[k] - b[i][k]) < 0.06));
    assert.ok(near(await js(`BoardLoads.solver()`), B.feet), 'its loads on the model');
    await until(`new RegExp(${JSON.stringify(B.name.replace(/[.*+?^${}()|[\]\\]/g, '\\$&') + ' · rear')}).test(document.getElementById('legt').textContent)`, 'its map, its name in the colours\' line', 30000);
    const maps = page.requests.slice(before).filter(r => r.url.includes('/api/compute/map?run=' + B.run)).map(r => r.url);
    assert.ok(maps.some(u => /half=(rear|plain)/.test(u)), 'its map read from the run: ' + maps);
    assert.equal(await js(`document.querySelector('#an-result .an-run[aria-pressed="true"]')?.dataset.run`), B.run, 'its row is the one shown');
    await page.shot('named-runs-shown');
  }],
  ['NR3 a shown run draws where its solver loaded each foot: spread over the deck\'s whole width, solid; edited, the pad as asked dashed over it', async () => {
    const B = RUNS.LC3_rear; assert.ok(B, 'NR1 made the runs');
    const L = await js(`(({YT,deck_hw,cases})=>({YT,hw:deck_hw,feet:cases.find(c=>c.id==='LC3_rear').feet.map(f=>f.half)}))(window.BOARD.review.loads)`);
    const i = L.feet.indexOf('rear'), x = B.feet[i].x;
    assert.ok(B.feet[i].w < 2 * L.hw - 20, 'the pad asked for is narrower than the deck: ' + B.feet[i].w);
    const ring = [[x - 45, L.YT, -L.hw], [x + 45, L.YT, -L.hw], [x + 45, L.YT, L.hw], [x - 45, L.YT, L.hw]], solved = { at: [x, L.YT, 0], rings: [ring], area: 90 * 2 * L.hw };
    // the server's answer for this run as fea8 would record a foot spread over the deck's width (a mock run solves nothing)
    const listen = m => {
      if (m.method !== 'Fetch.requestPaused') return;
      const id = m.params.requestId;
      (async () => {
        try {
          const b = await page.send('Fetch.getResponseBody', { requestId: id }), j = JSON.parse(b.base64Encoded ? Buffer.from(b.body, 'base64').toString() : b.body);
          for (const r of j.runs || []) if (r.run === B.run) r.solved = { rear: { [i]: solved }, plain: { [i]: solved } };
          await page.send('Fetch.fulfillRequest', { requestId: id, responseCode: 200, responseHeaders: [{ name: 'Content-Type', value: 'application/json' }], body: Buffer.from(JSON.stringify(j)).toString('base64') });
        } catch { await page.send('Fetch.continueRequest', { requestId: id }).catch(() => {}); }
      })();
    };
    page.listeners.push(listen);
    await page.send('Fetch.enable', { patterns: [{ urlPattern: '*/api/compute/runs*', requestStage: 'Response' }] });
    try {
      await analysis('dark'); await pick('LC3_rear');
      await until(`!!document.querySelector('#an-result .an-run[data-run="${B.run}"]')`, 'the run listed', 20000);
      await press(`document.querySelector('#an-result .an-run[data-run="${B.run}"]')`, B.name);
      await until(`BoardLoads.shown()===${JSON.stringify(B.run)}`, 'the run shown', 15000);
      const GEOM = `(()=>{const f=document.querySelector('#gz .lfoot[data-foot="${i}"]'),p=f&&f.querySelector('.lpad:not(.lwin)');if(!p)return null;const b=p.getBBox();
        const s=q=>BoardViewer.toScreen(q),a=s([${x},${L.YT},${-L.hw}]),c=s([${x},${L.YT},${L.hw}]),u=s([${x},${L.YT},${-B.feet[i].w / 2}]),v=s([${x},${L.YT},${B.feet[i].w / 2}]);
        const inside=q=>q[0]>=b.x-2&&q[0]<=b.x+b.width+2&&q[1]>=b.y-2&&q[1]<=b.y+b.height+2;
        return {draft:f.classList.contains('draft'),edges:inside(a)&&inside(c),asked:Math.hypot(u[0]-v[0],u[1]-v[1]),box:Math.hypot(b.width,b.height)};})()`;
      // (a frame can take seconds on a loaded Mac) the camera still, then two frames drawn with it: the model's drawing and toScreen agree
      await until(`(BoardViewer.redraw(),(${GEOM})?.draft===false && !BoardViewer.flying())`, 'the view drawn with the run\'s loads, the camera still', 90000).catch(() => {});
      await js(`(()=>{if(!window.__nrh){window.__nrh=1;window.__nrn=0;BoardViewer.onFrame(()=>{window.__nrn++;});}window.__nr0=window.__nrn;})()`);
      await until(`(BoardViewer.redraw(),window.__nrn>=window.__nr0+2)`, 'the view drawn again', 90000);
      const g = await js(GEOM);
      assert.equal(g.draft, false, 'solved: drawn solid, not as a draft');
      assert.ok(g.edges, 'the area drawn reaches both edges of the deck, as solved: ' + JSON.stringify(g));
      assert.ok(g.box > g.asked + 20, 'wider than the pad that was asked for: ' + JSON.stringify(g));
      await take(i);
      await until(`(BoardViewer.redraw(),!!document.querySelector('#gz .lfoot.on[data-foot="${i}"]'))`, 'the foot edited, drawn', 90000);
      assert.ok(await js(`!!document.querySelector('#gz .lfoot[data-foot="${i}"] .lpad.lwin')`), 'edited: the pad as asked, dashed over the area solved');
      await page.shot('named-runs-solved-area');
      await page.key('Escape');
    } finally {
      await page.send('Fetch.disable'); page.listeners.splice(page.listeners.indexOf(listen), 1);
    }
  }],
  ['NR4 \'Original forces\' asks before it drops moved loads that never ran (KEEP THEM focused); kept they stay, dropped the case\'s own come back; nothing moved: no question', async () => {
    const A = RUNS.LC1; assert.ok(A, 'NR1 made the runs');
    await analysis(); await pick('LC1');
    await until(`!!document.querySelector('#an-result .an-run[data-run=""]')`, 'its original forces in the list', 20000);
    await moveFoot(0); const x1 = (await js(`BoardLoads.state()`)).feet[0].x; await page.key('Escape');
    assert.ok((await js(`BoardLoads.state()`)).edited, 'moved loads, not run');
    await until(`!!document.getElementById('an-src') && /original forces/.test(document.getElementById('an-src').textContent)`, 'the panel says the results are the original forces\'', 30000);
    const own = `document.querySelector('#an-result .an-run[data-run=""]')`, question = `document.querySelector('dialog.bd-confirm[open]')`;
    for (const [what, target] of [['Original forces', own], ['another named run', `document.querySelector('#an-result .an-run[data-run="${A.run}"]')`]]) {
      await press(target, what);
      await until(`!!${question}`, what + ': the question', 8000);
      const q = await js(`(()=>{const d=${question};return {title:d.querySelector('.bd-title').textContent,detail:d.querySelector('.bd-detail')?.textContent||'',focus:document.activeElement?.textContent,modal:d.matches(':modal')};})()`);
      assert.ok(q.modal && /^Drop the moved loads\?$/.test(q.title) && /not been run/.test(q.detail), 'the standard question says what is lost: ' + JSON.stringify(q));
      assert.equal(q.focus, 'Keep them', 'the safe answer has the focus');
      await press(`[...${question}.querySelectorAll('button')].find(b=>b.textContent==='Keep them')`, 'Keep them');
      await until(`!${question}`, 'the question closes', 5000);
      const s = await js(`BoardLoads.state()`);
      assert.ok(s.edited && Math.abs(s.feet[0].x - x1) < 1e-6 && !(await js('BoardLoads.shown()')), what + ': kept, the moved loads stay: ' + JSON.stringify(s.feet[0]));
    }
    await press(own, 'Original forces'); await until(`!!${question}`, 'the question again', 8000);
    await page.shot('named-runs-drop-question');
    await press(`[...${question}.querySelectorAll('button')].find(b=>b.textContent==='Drop them')`, 'Drop them');
    await until(`!${question} && !BoardLoads.state().edited`, 'dropped: the case\'s own loads', 8000);
    await press(`document.querySelector('#an-result .an-run[data-run="${A.run}"]')`, A.name);          // (nothing moved now: straight to the run)
    await until(`BoardLoads.shown()===${JSON.stringify(A.run)}`, 'the run shown, no question', 8000);
    assert.equal(await js(`!!${question}`), false, 'nothing moved: no question');
    await press(own, 'Original forces');          // (the run's loads ran: no question either)
    await until(`!BoardLoads.shown() && !BoardLoads.state().edited`, 'its original forces back, no question', 8000);
    assert.equal(await js(`!!${question}`), false, 'a run\'s loads ran: no question');
  }],
]);
if (mockId) await api('/remove', { id: mockId }).catch(() => {});
await page.close();
process.exit(failed ? 1 : 0);
