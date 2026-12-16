// Browser regression for the shared CAD workbench of a project: the expected behaviour, with real mouse and keyboard events.
//   node v10/study/check_workbench_ui.mjs <dashboard-url> <project-id>
// Run it against a scratch dashboard (BOARD_WORK_DATA copy, another port): it hides parts and uses undo, which never changes CAD
// unless this tab made the change. Set CHROME_BIN for Chromium, UI_SCREENSHOTS to a folder to keep pictures. The CDP helpers are in ux_cdp.mjs.
import assert from 'node:assert/strict';
import { ALT, CMD, SHIFT, launch, sleep } from './ux_cdp.mjs';

const [base, project] = process.argv.slice(2);
if (!base || !project) { console.error('usage: check_workbench_ui.mjs <dashboard-url> <project-id>'); process.exit(2); }
const page = await launch();
const { js, click, key, shot, errors, until } = page;
const passed = [];
const ok = name => { passed.push(name); console.log('PASS ' + name); };
try {
  await page.goto(base.replace(/\/+$/, '') + '/p/' + project + '/');
  await sleep(1300);
  const head = await js('BOARD.project.head');

  // A visible part under the canvas: the nearest solid at a grid of screen points.
  const pick = await js(`(()=>{const c=BoardViewer.canvas.getBoundingClientRect(),seen=new Map();
    for(let i=2;i<9;i++)for(let j=2;j<9;j++){const x=c.width*i/10,y=c.height*j/10,h=BoardViewer.raycast(x,y);if(h&&!seen.has(h.id))seen.set(h.id,[c.left+x,c.top+y]);}
    return [...seen.entries()];})()`);
  assert.ok(pick.length >= 2, 'at least two components visible in the viewer');
  const [[idA, [ax, ay]], [idB, [bx, by]]] = pick;

  // Perspective by default, an orthographic toggle.
  assert.equal(await js(`document.getElementById('vproj').getAttribute('aria-pressed')`), 'false', 'perspective by default');
  await js(`document.getElementById('vproj').click()`); await sleep(300);
  assert.equal(await js(`document.getElementById('vproj').getAttribute('aria-pressed')`), 'true', 'the toggle switches to orthographic');
  await js(`document.getElementById('vproj').click()`); await sleep(300);
  ok('perspective by default, orthographic toggle');

  // The view cube: a click on the TOP face looks straight down.
  const top = await js(`(()=>{const f=[...document.querySelectorAll('.vf')].find(f=>f.querySelector('b')?.textContent==='TOP');const c=f.querySelector('i:nth-child(5)').getBoundingClientRect();return [c.x+c.width/2,c.y+c.height/2];})()`);
  await click(top[0], top[1]); await until('!BoardViewer.flying()', 'the flight to TOP', 15000);          // (the 300 ms flight ends on the frame after it; a software renderer under load can take seconds per frame)
  assert.ok(await js('Math.abs(BoardViewer.cam.pitch)>1.4'), 'TOP looks straight down: pitch ' + await js('BoardViewer.cam.pitch'));
  await js(`document.getElementById('vhome').click()`); await until('!BoardViewer.flying()', 'the flight home', 15000);
  ok('view cube faces snap the camera');

  // The component list shows only the eye.
  const tools = await js(`(()=>{const g=[...document.querySelectorAll('.tr.tg[aria-expanded=false] .tt[data-do=open]')][0];if(g)g.click();
    return [...document.querySelectorAll('.tr.tg,.tr.tk')].slice(0,12).map(r=>[...r.querySelectorAll('.row-tool')].map(b=>b.dataset.do).join(','));})()`);
  assert.ok(tools.length && tools.every(t => t === 'hide'), 'only the eye on component rows: ' + tools.join(' '));
  ok('component rows show only the eye');

  // Right-click menus in the list and in the viewer: the same display items.
  const wanted = ['X-ray', 'Transparent', 'Isolate', 'Hide', 'Colour…', 'Natural colour'];
  const menuItems = `[...document.querySelectorAll('[role=menu]:not([hidden]) button')].filter(b=>b.offsetParent).map(b=>b.querySelector('.mi-name')?.textContent.trim() || b.textContent.trim())`;
  const has = (items, w) => items.some(t => t === w || (w === 'Hide' && t === 'Show') || (w === 'Isolate' && t === 'Exit isolate'));
  const row = await js(`(()=>{const r=document.querySelector('.tr.tk .tn').getBoundingClientRect();return [r.x+20,r.y+r.height/2];})()`);
  await click(row[0], row[1], { button: 'right' });
  let items = await js(menuItems);
  for (const w of wanted) assert.ok(has(items, w), 'list menu has ' + w + ': ' + items);
  await key('Escape');
  await click(ax, ay, { button: 'right' });
  items = await js(menuItems);
  for (const w of wanted) assert.ok(has(items, w), 'viewer menu has ' + w + ': ' + items);
  await key('Escape'); await key('Escape');
  // (9 Dec) a MAIN GROUP is a row like the others: its name selects every part in it, right-click gives the same menu, its caret opens it
  const grp = await js(`(()=>{const r=document.querySelector('.tr.tg');const b=r.querySelector('.tn').getBoundingClientRect();return [b.x+20,b.y+b.height/2,+(r.querySelector('.count')?.textContent||1),r.getAttribute('aria-expanded')];})()`);
  await click(grp[0], grp[1]); await sleep(400);
  assert.equal(await js('BoardViewer.selection().length'), grp[2], 'a click on a main group selects its ' + grp[2] + ' parts');
  assert.equal(await js(`document.querySelector('.tr.tg').getAttribute('aria-expanded')`), grp[3], 'the click selects; it does not open or close the group');
  const grp2 = await js(`(()=>{const b=document.querySelector('.tr.tg .tn');b.scrollIntoView({block:'center'});const r=b.getBoundingClientRect();return [r.x+20,r.y+r.height/2];})()`);
  await click(grp2[0], grp2[1], { button: 'right' });
  items = await js(menuItems);
  for (const w of wanted) assert.ok(has(items, w), 'group menu has ' + w + ': ' + items);
  await key('Escape'); await key('Escape');
  ok('right-click menus in the list and the viewer');
  ok('a main group selects, hides and right-clicks like any row');

  // (10 Dec) Alt-click lists the components under the cursor; hovering one previews it in X-ray.
  await click(ax, ay, { modifiers: ALT });
  let depth = await js(`[...document.querySelectorAll('.depth-item')].map(i=>i.dataset.id)`);
  assert.ok(depth.length >= 1 && depth.includes(idA), 'depth list under the cursor includes ' + idA + ': ' + depth);
  const item = await js(`(()=>{const r=document.querySelector('.depth-item button').getBoundingClientRect();return [r.x+r.width/2,r.y+r.height/2];})()`);
  await page.mouse('mouseMoved', item[0], item[1]); await sleep(300);
  assert.equal(await js('BoardViewer.depthPreview()'), depth[0], 'hovering a depth row previews it in X-ray');
  await shot('depth-list');
  await key('Escape');
  assert.equal(await js(`document.getElementById('depth-menu').hidden`), true, 'Esc closes the list');
  ok('Alt-click depth list with X-ray preview');

  // Shift and Cmd/Ctrl add to the selection.
  await click(ax, ay); await click(bx, by, { modifiers: SHIFT });
  let selection = await js('BoardViewer.selection()');
  assert.ok(selection.includes(idA) && selection.includes(idB), 'Shift-click selects both: ' + selection);
  await click(ax, ay); await click(bx, by, { modifiers: CMD });
  selection = await js('BoardViewer.selection()');
  assert.ok(selection.includes(idA) && selection.includes(idB), 'Cmd/Ctrl-click selects both: ' + selection);
  ok('Shift and Cmd/Ctrl multi-select');

  // Copy and paste a visual copy (never a CAD change).
  await key('c', CMD, { commands: ['copy'] }); await key('v', CMD, { commands: ['paste'] }); await sleep(500);
  const copies = await js('BoardViewer.copies().length');
  assert.ok(copies >= 1, 'paste makes a review copy');
  assert.equal(await js('BOARD.project.head'), head, 'paste changes no CAD revision');
  await key('z', CMD); await sleep(400);
  assert.equal(await js('BoardViewer.copies().length'), 0, 'one Cmd-Z removes the whole paste');
  ok('copy and paste a visual copy, undone with Cmd-Z');
  await key('Escape'); await key('Escape');

  // Cmd/Ctrl-Z and redo undo what the viewer shows, and never rewind CAD this tab did not change.
  await js(`document.querySelector('.tr.tk [data-do=hide]').click()`); await sleep(300);
  const hiddenId = (await js('BoardViewer.hidden()'))[0];
  assert.ok(hiddenId, 'the row hides its component');
  await js('document.body.focus()');
  await key('z', CMD);
  assert.ok(!(await js('BoardViewer.hidden()')).includes(hiddenId), 'Cmd-Z shows it again');
  await key('z', CMD | SHIFT);
  assert.ok((await js('BoardViewer.hidden()')).includes(hiddenId), 'Cmd-Shift-Z hides it again');
  await key('z', CMD); for (let i = 0; i < 4; i++) await key('z', CMD);
  await sleep(1200);
  assert.equal(await js('BOARD.project.head'), head, 'extra undos never create a CAD revision');
  assert.equal(await js('BOARD.project.revision'), head, 'the open revision stays the head');
  ok('Cmd/Ctrl-Z / Shift-Z for display changes; CAD untouched');

  // (10 Dec) a reference object (the owner's handlebar) is a ghost: drawn faint, labelled REFERENCE, never picked by a click in the
  // viewer (a click passes through it to the part behind); selected from the list, its panel says what it is and offers no drawing
  const refs = await js(`BoardViewer.parts.filter(p=>p.role==='reference').map(p=>p.id)`);
  if (refs.length) {
    await key('Escape'); await key('Escape');
    assert.ok(!pick.some(([id]) => refs.includes(id)), 'a click never picks a reference object: ' + JSON.stringify(pick.map(p => p[0])));
    const hits = await js(`(()=>{const c=BoardViewer.canvas.getBoundingClientRect(),out=[];for(let i=1;i<20;i++)for(let j=1;j<20;j++){const h=BoardViewer.raycast(c.width*i/20,c.height*j/20);if(h)out.push(h.id);}return out;})()`);
    assert.ok(hits.length && !hits.some(id => refs.includes(id)), 'no click on the canvas picks it: ' + [...new Set(hits)]);
    const row = await js(`(()=>{const t=[...document.querySelectorAll('#tl .tr')].find(r=>r.querySelector('.role-tag')?.textContent==='REFERENCE');if(!t)return null;t.scrollIntoView({block:'center'});const b=t.querySelector('.tn').getBoundingClientRect();return [b.x+20,b.y+b.height/2];})()`);
    assert.ok(row, 'the component list labels it REFERENCE');
    await shot('ghost-reference');
    await click(row[0], row[1]); await sleep(500);
    assert.deepEqual(await js('BoardViewer.selection()'), refs, 'the list selects it');
    const panel = await js(`document.getElementById('pb').textContent`);
    assert.ok(/Reference object/.test(panel) && /never made, bought, drawn, quoted or installed/.test(panel), 'its panel says what it is: ' + panel.slice(0, 160));
    assert.ok(!(await js(`[...document.querySelectorAll('#pb .part-files a')].some(a=>/Drawing PDF/.test(a.textContent))`)), 'no drawing for a reference object');
    await key('Escape'); await key('Escape');
    ok('a reference object is a labelled ghost: never picked in the viewer, no drawing');
  }

  await shot('workbench');
  assert.deepEqual(errors, [], 'no page exceptions');
  console.log(passed.length + ' workbench checks passed.');
} catch (error) {
  console.error('FAIL ' + error.message + (errors.length ? '\npage errors:\n' + errors.join('\n') : ''));
  process.exitCode = 1;
} finally {
  await page.close();
}
