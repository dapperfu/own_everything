// UX cluster 1 (the UX audit of 9 Dec): ONE selection, no side effects. Every acceptance test of the cluster, with real mouse and keys.
//   node v10/study/check_ux_selection.mjs <scratch-dashboard-url> [project-id: the kart fixture]
// Run it against a scratch dashboard (a copy of v10/work/data on another port), never :8765. Every test also asserts zero page exceptions.
import assert from 'node:assert/strict';
import { ALT, CMD, FIXTURES, args, cameraWatch, launch, runTests, sleep, viewer } from './ux_cdp.mjs';

const { base, project, board } = args('check_ux_selection.mjs');          // (13 Dec: the board at its project path, /p/folding-board/)
const page = await launch();
const { js, click, key } = page;
const url = base + '/p/' + project + '/';
// the centre of a row whose label starts with `label` (scrolled into view), in a list of rows; in the Browser, closed rows are opened until it shows
// (so on code whose tree starts closed a test fails at the behaviour it checks, not at finding its row)
async function rowAt(label, rows = '#tl .tr', name = '.tn') {
  const find = () => js(`(()=>{const r=[...document.querySelectorAll(${JSON.stringify(rows)})].find(r=>(r.querySelector(${JSON.stringify(name)})||r).textContent.trim().startsWith(${JSON.stringify(label)}));
    if(!r)return null;r.scrollIntoView({block:'center'});const b=(r.querySelector(${JSON.stringify(name)})||r).getBoundingClientRect();return [b.x+Math.min(30,b.width/2),b.y+b.height/2,JSON.parse(r.dataset.members||'null')];})()`);
  for (let i = 0; i < 6 && rows.startsWith('#tl'); i++) {
    const at = await find(); if (at) return at;
    if (!(await js(`(()=>{const c=[...document.querySelectorAll('#tl [aria-expanded=false]')];c.forEach(r=>(r.querySelector('[data-do=open],.tt,button')||r).click());return c.length;})()`))) break;
    await sleep(200);
  }
  return find();
}
// (12 Dec) the BOM is merged into Manufacturing as its All components: its rows are its table's name buttons
const BOM_ROWS = '#print-parts button[data-members]';
async function toBom() {
  if ((await js('BoardViewer.ws()')) !== 'manufacturing') await js(`BoardViewer.setWs('manufacturing')`);
  await page.until(`document.querySelector('#method-tab-all')`, 'the methods', 60000);
  if (!(await js(`document.getElementById('manufacturing-panel').dataset.method==='all'`))) await js(`document.querySelector('#method-tab-all').click()`);
  await page.until(`document.querySelector('#print-parts table.mfg-table[aria-label="All components"]')`, 'the bill of materials', 90000);
  // (lane MFG2) entering Manufacturing flies the camera to the unit (the BOM workspace never did): a test that then says 'the camera stays' starts
  // once that flight has landed (under load its last frame came 570 ms after the table, which Manufacturing now keeps from the visit before)
  await page.until(viewer.idle, 'the camera flight into Manufacturing', 10000); await sleep(500);
}
// visible parts on the canvas: id -> a page point where a click picks it
const visibleParts = () => js(viewer.parts);
// the folded left panel: what it shows besides the chevron (elements with a box that are neither #tfold, in it, nor its ancestors), the strip's width, and the chevron
const strip = () => js(`(()=>{const t=document.getElementById('tree'),f=document.getElementById('tfold'),r=t.getBoundingClientRect(),b=f.getBoundingClientRect();
  const shown=[...t.querySelectorAll('*')].filter(e=>e!==f&&!f.contains(e)&&!e.contains(f)&&[...e.getClientRects()].some(q=>q.width>0&&q.height>0)).map(e=>e.id||String(e.className.baseVal??e.className)||e.tagName);
  const x=b.x+b.width/2,y=b.y+b.height/2,hit=document.elementFromPoint(x,y);
  return {width:Math.round(r.width),count:shown.length,shown:shown.slice(0,6),inside:b.left>=r.left-0.5&&b.right<=r.right+0.5&&b.width>0,hit:!!hit&&(hit===f||f.contains(hit)),x,y};})()`);
// every node of the Browser open, on any version of the tree (each chevron in turn)
const openAll = () => js(`(()=>{let n=0;for(let i=0;i<800;i++){const c=document.querySelector('#tl [aria-expanded=false]');if(!c)break;(c.matches('button')?c:c.querySelector('[data-do=open],.tt')).click();n++;}return n;})()`);
const cam = () => js(viewer.cam);
const idle = () => page.until(viewer.idle, 'the camera flight', 5000);
let camera = null;                                                     // (the frame-by-frame camera log of the page now open)
async function fresh(at = url) { await page.goto(at); await key('Escape'); camera = await cameraWatch(page); }
const near = (a, b, tol) => a.every((v, i) => Math.abs(v - b[i]) <= tol);

const tests = [
  ['a tree row selects its part and nothing else: no camera move, no X-ray', async () => {
    await fresh();
    const at = await rowAt('Backrest');
    assert.ok(at, 'the Backrest row');
    const before = await camera.start();
    await click(at[0], at[1]);
    assert.deepEqual(await js('BoardViewer.selection()'), ['backrest']);
    await camera.stayed(before);
    assert.equal(await js('BoardViewer.xray()'), null, 'no X-ray');
    assert.equal(await js('BoardViewer.xset()'), false, 'no X-ray set');
  }],
  ['the selection survives a click on Activity text and workspace switches', async () => {
    const at = await rowAt('Backrest'); await click(at[0], at[1]);
    // the Activity pane in view: the right panel and its lower part unfolded, its tab chosen
    if (await js(`document.getElementById('side').classList.contains('folded')`)) { const b = await page.box('#sfold'); await click(b.x, b.y); }
    const t = await page.box('#stabs [data-t=activity]'); await click(t.x, t.y);
    await js(`BoardViewer.side.mode && BoardViewer.side.mode('all')`);          // (11 Dec: ACTIVITY is closed by default; its groups show as a drag down shows them)
    await page.until(`(()=>{const r=document.getElementById('pane-activity').getBoundingClientRect();return r.width>40&&r.height>40;})()`, 'the Activity pane in view', 10000);
    const text = await js(`(()=>{const pane=document.getElementById('pane-activity');const w=document.createTreeWalker(pane,NodeFilter.SHOW_TEXT);let n;
      while((n=w.nextNode())){const e=n.parentElement;if(!n.textContent.trim()||e.closest('a,button,input,textarea,select,summary,label,[role=button],[tabindex]'))continue;const r=document.createRange();r.selectNodeContents(n);const b=r.getBoundingClientRect();
        const x=b.x+Math.min(8,b.width/2),y=b.y+b.height/2,hit=document.elementFromPoint(x,y);if(b.width>4&&b.height>4&&hit&&pane.contains(hit)&&!hit.closest('a,button,input,textarea,select,summary,label'))return [x,y,n.textContent.trim().slice(0,40)];}
      return null;})()`);
    assert.ok(text, 'a line of plain text in the Activity pane, under the pointer');
    await click(text[0], text[1]);
    assert.deepEqual(await js('BoardViewer.selection()'), ['backrest'], 'after a click on ' + text[2]);
    const bom = await page.box('#rail [data-ws=manufacturing]'); await click(bom.x, bom.y); await sleep(500);          // (12 Dec: the BOM is merged into Manufacturing)
    assert.equal(await js('BoardViewer.ws()'), 'manufacturing');
    assert.deepEqual(await js('BoardViewer.selection()'), ['backrest'], 'in Manufacturing (the BOM is there)');
    const design = await page.box('#rail [data-ws=design]'); await click(design.x, design.y); await sleep(500);
    assert.deepEqual(await js('BoardViewer.selection()'), ['backrest'], 'back in Design');
  }],
  ['a BOM row (12 Dec: Manufacturing\'s All components) selects all its instances; Cmd/Ctrl adds a row; the camera stays', async () => {
    await toBom();
    const nut = await rowAt('Hex nut DIN 934 M20', BOM_ROWS, '.mfg-name');
    assert.ok(nut && nut[2].length === 4, 'the Hex nut M20 row has 4 members: ' + JSON.stringify(nut));
    const before = await camera.start();
    await click(nut[0], nut[1]);
    assert.deepEqual((await js('BoardViewer.selection()')).sort(), nut[2].slice().sort(), 'the 4 nuts');
    const back = await rowAt('Backrest', BOM_ROWS, '.mfg-name');
    await click(back[0], back[1], { modifiers: CMD });
    assert.deepEqual((await js('BoardViewer.selection()')).sort(), [...nut[2], ...back[2]].sort(), 'the union of both rows');
    await camera.stayed(before);
    assert.equal(await js(`[...document.querySelectorAll('#print-parts button.is-selected')].length`), 2, 'both rows marked');
    await js(`BoardViewer.setWs('design')`); await sleep(400);
  }],
  ['H, I and F act on the whole 4-part selection; isolate keeps the camera', async () => {
    await fresh();
    const row = await rowAt('Axle beam ply') || await rowAt('Axle beam lower ply');          // (the spec's 'Axle beam lower ply' family: its row now reads without the one ply's position)
    await click(row[0], row[1]);
    const ids = await js('BoardViewer.selection()');
    assert.equal(ids.length, 4, 'the family row selects its 4 parts: ' + ids);
    await key('h');
    assert.deepEqual((await js('BoardViewer.hidden()')).sort(), ids.slice().sort(), 'H hides all 4');
    await js('document.body.focus()'); await key('z', CMD);
    assert.deepEqual(await js('BoardViewer.hidden()'), [], 'Cmd-Z shows them again');
    const before = await camera.start();
    await key('i');
    assert.deepEqual((await js('BoardViewer.isolated()')).sort(), ids.slice().sort(), 'I isolates all 4');
    await camera.stayed(before, 'isolate keeps the camera');
    await key('f'); await sleep(450); await idle();
    const box = await js(`BoardViewer.box(${JSON.stringify(ids)})`), c = box.lo.map((v, i) => (v + box.hi[i]) / 2), d = Math.hypot(...box.hi.map((v, i) => v - box.lo[i]));
    const t = (await cam()).target;
    assert.ok(Math.hypot(...t.map((v, i) => v - c[i])) <= 0.01 * d, 'F centres the selection: ' + JSON.stringify({ t, c, d }));
    await key('a');
  }],
  ['X X-rays the selection and never moves the camera; it outlives a selection change', async () => {
    await fresh();
    const at = await rowAt('Backrest'); await click(at[0], at[1]);
    const before = await camera.start();
    await key('x');
    assert.equal(await js('BoardViewer.xset()'), true, 'X-ray on');
    assert.deepEqual(await js('BoardViewer.xraySet()'), ['backrest']);
    await camera.stayed(before);
    const floor = await rowAt('Floor pan'); await click(floor[0], floor[1]);
    assert.equal(await js('BoardViewer.xset()'), true, 'X-ray stays when the selection changes');
    await key('x');
    assert.deepEqual(await js('BoardViewer.xraySet()'), ['floor'], 'X on the new selection X-rays it instead');
    await key('Escape'); assert.deepEqual(await js('BoardViewer.selection()'), [], 'Esc clears the selection first');
    await key('Escape'); assert.equal(await js('BoardViewer.xset()'), false, 'then X-ray');
  }],
  // (10 Dec, round 2) folded, the strip shows the chevron and nothing else (the Inspector once rendered there as a column of letters, and the expand-all
  // icon pushed the chevron out of the strip): every other element in #tree has no box; the chevron is inside the strip, under the pointer, and unfolds it
  ['a selection never unfolds the folded left panel or resizes the canvas; folded, only the chevron shows and a click on it unfolds (Design, Manufacturing)', async () => {
    await fresh();
    const fold = await page.box('#tfold'); await click(fold.x, fold.y); await sleep(400);
    assert.ok(await js(`document.getElementById('tree').classList.contains('folded')`), 'folded');
    const width = await js('BoardViewer.canvas.clientWidth'), parts = await visibleParts(), [id, at] = Object.entries(parts)[0] || [];
    assert.ok(id, 'a part on the canvas');
    await click(at[0], at[1]);
    assert.deepEqual(await js('BoardViewer.selection()'), [id], 'the part is selected');
    assert.ok(await js(`document.getElementById('tree').classList.contains('folded')`), '#tree stays folded');
    assert.equal(await js('BoardViewer.canvas.clientWidth'), width, 'the canvas keeps its width');
    for (const ws of ['design', 'manufacturing']) {
      if (ws !== 'design') {
        await js(`BoardViewer.setWs(${JSON.stringify(ws)})`); await sleep(800);
        const f = await page.box('#tfold'); await click(f.x, f.y); await sleep(400);
        assert.ok(await js(`document.getElementById('tree').classList.contains('folded')`), ws + ': folded');
      }
      const s = await strip();
      assert.ok(s.width <= 40 && s.count === 0 && s.inside && s.hit, ws + ': the folded strip shows only its chevron, inside it and under the pointer: ' + JSON.stringify(s));
      await click(s.x, s.y); await sleep(400);
      assert.ok(!(await js(`document.getElementById('tree').classList.contains('folded')`)), ws + ': a click on the chevron the strip shows unfolds it');
    }
    await js(`BoardViewer.setWs('design')`); await sleep(400);
  }],
  ['Assembly keeps the selection into Manufacturing; a Manufacturing list item selects its parts', async () => {
    await fresh();
    await js(`BoardViewer.setWs('assembly')`);
    await page.until(`!document.getElementById('ws-assembly').classList.contains('waiting') && BoardViewer.ws()==='assembly'`, 'the assembly guide', 90000); await sleep(1200);
    const parts = await visibleParts(), [id, at] = Object.entries(parts)[0];
    assert.ok(id, 'a part in the assembly view');
    await click(at[0], at[1]);
    assert.deepEqual(await js('BoardViewer.selection()'), [id], 'selected in Assembly');
    await js(`BoardViewer.setWs('manufacturing')`); await sleep(800);
    assert.deepEqual(await js('BoardViewer.selection()'), [id], 'the same selection in Manufacturing');
    await page.until(`document.querySelectorAll('#print-parts button[data-members]').length>1`, 'the manufacturing list', 60000);
    const item = await js(`(()=>{const b=[...document.querySelectorAll('#print-parts button[data-members]')].find(b=>!b.classList.contains('is-selected'));b.scrollIntoView({block:'center'});const r=b.getBoundingClientRect();return [r.x+30,r.y+r.height/2,JSON.parse(b.dataset.members)];})()`);
    await click(item[0], item[1]);
    assert.deepEqual(await js('BoardViewer.selection()'), item[2], 'the list item\'s parts');
    // (12 Dec, the BOM merged into Manufacturing: it opens on All components, a row per family, so an item can stand for several parts,
    // e.g. the kart's two 6205 bearings) the item, and only it, is marked, with all its parts (one row per instance read [0] of each row: never a family)
    assert.deepEqual(await js(`[...document.querySelectorAll('#print-parts button.is-selected')].map(b=>JSON.parse(b.dataset.members))`), [item[2]], 'the item is marked');
    await js(`BoardViewer.setWs('design')`); await sleep(400);
  }],
  ['the canvas: Cmd/Ctrl-click toggles a second part, Alt-click lists the parts under the cursor', async () => {
    await fresh();
    const parts = Object.entries(await visibleParts());
    assert.ok(parts.length >= 2, 'two visible parts');
    const [[a, pa], [b, pb]] = parts;
    await click(pa[0], pa[1]); await click(pb[0], pb[1], { modifiers: CMD });
    assert.deepEqual((await js('BoardViewer.selection()')).sort(), [a, b].sort(), 'both selected');
    await click(pb[0], pb[1], { modifiers: CMD });
    assert.deepEqual(await js('BoardViewer.selection()'), [a], 'a second Cmd/Ctrl-click removes it');
    await click(pa[0], pa[1], { modifiers: ALT });
    const rows = await js(`[...document.querySelectorAll('.depth-item')].map(r=>r.dataset.id)`);
    assert.ok(rows.includes(a), 'the depth list names ' + a + ': ' + rows);
    await key('Escape');
    await click(pa[0], pa[1], { hold: 650 });
    assert.ok(await js(`!document.getElementById('depth-menu').hidden && document.querySelectorAll('.depth-item').length>0`), 'a still press of 500 ms opens the list too');
    await key('Escape');
  }],
  ['a double click flies to that part; F with nothing selected fits everything', async () => {
    await fresh();
    const parts = Object.entries(await visibleParts()), [id, at] = parts.find(([i]) => i === 'backrest') || parts[0];
    await click(at[0], at[1], { count: 2 }); await sleep(450); await idle();
    const box = await js(`BoardViewer.box([${JSON.stringify(id)}])`), c = box.lo.map((v, i) => (v + box.hi[i]) / 2), d = Math.hypot(...box.hi.map((v, i) => v - box.lo[i]));
    assert.ok(Math.hypot(...(await cam()).target.map((v, i) => v - c[i])) <= 0.01 * d, 'the camera targets the part');
    await key('Escape'); await key('f'); await sleep(450); await idle();
    const all = await js(`BoardViewer.centre()`), ca = all.lo.map((v, i) => (v + all.hi[i]) / 2);
    assert.ok(near((await cam()).target, ca, 0.02 * Math.hypot(...all.hi.map((v, i) => v - all.lo[i]))), 'F fits everything');
  }],
  ['the tree: Cmd/Ctrl-click toggles a row into the selection', async () => {
    await fresh();
    const a = await rowAt('Backrest'); await click(a[0], a[1]);
    let b = await rowAt('Floor pan'); await click(b[0], b[1], { modifiers: CMD });
    assert.deepEqual((await js('BoardViewer.selection()')).sort(), ['backrest', 'floor']);
    b = await rowAt('Floor pan'); await click(b[0], b[1], { modifiers: CMD });          // (the Inspector above the tree changed height: find the row again)
    assert.deepEqual(await js('BoardViewer.selection()'), ['backrest']);
  }],
  ['hover and its tooltip follow a wheel zoom (never stale)', async () => {
    await fresh();
    const c = await js(viewer.canvas), x = c.left + c.width * 0.5, y = c.top + c.height * 0.55;
    await page.mouse('mouseMoved', x - 3, y); await page.mouse('mouseMoved', x, y); await sleep(400);
    for (let i = 0; i < 6; i++) { await page.mouse('mouseWheel', x, y, { deltaX: 0, deltaY: -240 }); await sleep(120); }
    await sleep(500);
    const under = await js(`(()=>{const c=BoardViewer.canvas.getBoundingClientRect(),h=BoardViewer.raycast(${x}-c.left,${y}-c.top);return h?BoardViewer.label(h.id):null;})()`);
    const tip = await js(`(()=>{const t=document.getElementById('tip');return t.hidden?null:t.querySelector('b').textContent;})()`);
    assert.ok(under, 'a part under the pointer after the zoom (else the check compares nothing)');
    assert.equal(tip, under, 'the tooltip names what is under the pointer after the zoom');
  }],
  // (10 Dec, round 2) one name per occurrence: a master named like its family ('wheel-disc-rl-in') read 'Wheel disc rear left inner' in the tree and the
  // family's name everywhere else
  ['every part of the kart and the clip: the tree row, the Inspector title, the 3D tooltip and BoardViewer.label() name it the same', async () => {
    const out = [];
    for (const [name, at] of [['kart', url], ['clip', base + '/p/' + FIXTURES.clip + '/']]) {
      await fresh(at);
      const opened = await openAll();
      const res = await js(`(()=>{const out=[];for(const p of BoardViewer.parts){const r=document.querySelector('#tl .tr[data-part='+JSON.stringify(p.id)+']');
        BoardViewer.choose([p.id]);out.push({id:p.id,tree:r?r.querySelector('.tn').textContent:null,title:document.getElementById('pt').textContent,label:BoardViewer.label(p.id)});}
        BoardViewer.choose([]);return out;})()`);
      const bad = res.filter(r => !(r.tree === r.label && r.title === r.label));
      assert.ok(res.length >= 10 && opened > 0, name + ': parts to read: ' + res.length + ', nodes opened: ' + opened);
      assert.deepEqual(bad.slice(0, 6), [], name + ': ' + bad.length + ' of ' + res.length + ' parts named otherwise in the tree, the Inspector or label()');
      // the tooltip of every part on the canvas, under a real pointer
      await page.mouse('mouseMoved', 3, 3); await sleep(200);
      const shown = Object.entries(await visibleParts());
      assert.ok(shown.length >= 3, name + ': parts on the canvas: ' + shown.length);
      const tips = [];
      for (const [id, q] of shown) {
        await page.mouse('mouseMoved', q[0] - 2, q[1]); await page.mouse('mouseMoved', q[0], q[1]);
        await page.until(`!document.getElementById('tip').hidden`, 'the tooltip over ' + id, 5000);
        const t = await js(`document.querySelector('#tip b').textContent`);
        if (t !== await js(`BoardViewer.label(${JSON.stringify(id)})`)) tips.push(id + ': ' + t);
        await page.mouse('mouseMoved', 3, 3);
        await page.until(`document.getElementById('tip').hidden`, 'the tooltip gone', 5000);
      }
      assert.deepEqual(tips, [], name + ': tooltips that name another part or name it otherwise');
      out.push(name + ': ' + res.length + ' parts, ' + shown.length + ' tooltips');
      await js(`localStorage.removeItem('cad-tree-open/'+(window.BOARD.project?.id||'folding-board'))`);          // (the next tests start from the tree as it opens)
    }
    console.log('  ' + out.join(' | '));
  }],
  // (10 Dec, round 2) a review copy is a preview in Design only: it left Design inside the selection (BOM, Manufacturing and selection() reported it)
  ['review copies stay in Design: Manufacturing (12 Dec: the BOM is its All components) selects only its own parts; back in Design the stored selection returns; a newer one stands', async () => {
    await fresh();
    await js(`BoardViewer.choose(['backrest'])`); await js('document.activeElement && document.activeElement.blur && document.activeElement.blur()');
    await key('c', CMD, { commands: ['copy'] }); await key('v', CMD, { commands: ['paste'] }); await sleep(300);
    const copies = await js('BoardViewer.copies()');
    assert.equal(copies.length, 1, 'one review copy: ' + JSON.stringify(copies));
    await js(`BoardViewer.setTool('select');BoardViewer.choose(['backrest',${JSON.stringify(copies[0])}])`);
    const both = ['backrest', copies[0]].sort();
    assert.deepEqual((await js('BoardViewer.selection()')).sort(), both, 'the backrest and its copy selected in Design');
    for (const ws of ['manufacturing']) {
      const b = await page.box('#rail [data-ws=' + ws + ']'); await click(b.x, b.y); await sleep(600);
      assert.equal(await js('BoardViewer.ws()'), ws);
      assert.deepEqual(await js('BoardViewer.selection()'), ['backrest'], ws + ': selection() holds only parts that exist here');
      { await toBom();
        const marks = await js(`[...document.querySelectorAll('#print-parts .is-selected,#print-parts .is-partial')].map(r=>JSON.parse(r.dataset.members||'[]'))`);
        assert.ok(marks.length >= 1 && marks.every(m => m.includes('backrest') && m.every(id => !/^review-copy-/.test(id))), 'the BOM marks the backrest\'s row only: ' + JSON.stringify(marks));
      }
    }
    const d = await page.box('#rail [data-ws=design]'); await click(d.x, d.y); await sleep(600);
    assert.deepEqual((await js('BoardViewer.selection()')).sort(), both, 'back in Design: the stored selection, the copy with it');
    assert.deepEqual(await js('BoardViewer.copies()'), copies, 'the copy is still there');
    const bom = await page.box('#rail [data-ws=manufacturing]'); await click(bom.x, bom.y); await sleep(600); await toBom();
    const floor = await rowAt('Floor pan', BOM_ROWS, '.mfg-name');
    assert.ok(floor, 'the Floor pan row in the BOM');
    await click(floor[0], floor[1]);
    assert.deepEqual(await js('BoardViewer.selection()'), ['floor'], 'a new selection in the BOM');
    await click(d.x, d.y); await sleep(600);
    assert.deepEqual(await js('BoardViewer.selection()'), ['floor'], 'back in Design the newer selection stands');
  }],
  ['(a guard, no criterion of its own) an empty-canvas click clears the selection; Esc clears it; the Inspector × clears it', async () => {
    await fresh();
    const at = await rowAt('Backrest'); await click(at[0], at[1]);
    const empty = await js(viewer.empty);
    assert.ok(empty, 'an empty spot on the canvas');
    await click(empty[0], empty[1]);
    assert.deepEqual(await js('BoardViewer.selection()'), []);
    await click(at[0], at[1]); await key('Escape');
    assert.deepEqual(await js('BoardViewer.selection()'), []);
    await click(at[0], at[1]); const x = await page.box('#pclose'); await click(x.x, x.y);
    assert.deepEqual(await js('BoardViewer.selection()'), []);
  }],
  ['every fixture: a tree row and a canvas click select that one part and keep the camera; the empty project loads clean', async () => {
    const seen = [];
    for (const [name, at] of [['tray', base + '/p/' + FIXTURES.tray + '/'], ['camera mount', base + '/p/' + FIXTURES.camera + '/'], ['clip', base + '/p/' + FIXTURES.clip + '/'], ['board', board]]) {
      await fresh(at);
      if (!(await js(`[...document.querySelectorAll('#tl .tr[data-part]')].some(r=>r.offsetParent)`))) {          // (the board's groups start closed)
        const b = await page.box('#texp');
        if (b) await click(b.x, b.y); else await js(`document.querySelectorAll('#tl [aria-expanded=false]').forEach(r=>(r.querySelector('[data-do=open],.tt,button')||r).click())`);
      }
      const row = await js(`(()=>{const r=[...document.querySelectorAll('#tl .tr[data-part]')].find(r=>r.offsetParent);if(!r)return null;r.scrollIntoView({block:'center'});const b=r.querySelector('.tn').getBoundingClientRect();return [b.x+Math.min(30,b.width/2),b.y+b.height/2,r.dataset.part];})()`);
      assert.ok(row, name + ': a part row');
      let before = await camera.start();
      await click(row[0], row[1]);
      assert.deepEqual(await js('BoardViewer.selection()'), [row[2]], name + ': the row selects its part');
      await camera.stayed(before, name + ': a row keeps the camera');
      await key('Escape');
      const [id, p] = Object.entries(await visibleParts())[0] || [];
      assert.ok(id, name + ': a part on the canvas');
      before = await camera.start();
      await click(p[0], p[1]);
      assert.deepEqual(await js('BoardViewer.selection()'), [id], name + ': the canvas click selects it');
      await camera.stayed(before, name + ': a pick keeps the camera');
      seen.push(name + ' ' + row[2] + ' / ' + id);
    }
    await page.goto(base + '/p/' + FIXTURES.empty + '/', 'window.BoardViewer && BoardViewer.ready && BoardViewer.canvas.clientWidth');
    assert.equal(await js('BoardViewer.parts.length'), 0, 'the empty project has no parts');
    const c = await js(viewer.canvas); await click(c.left + c.width / 2, c.top + c.height / 2);
    assert.deepEqual(await js('BoardViewer.selection()'), [], 'a click on its canvas selects nothing');
    console.log('  ' + seen.join(' | '));
  }]
];
try { process.exitCode = await runTests(page, tests) ? 1 : 0; }
finally { await page.close(); }
