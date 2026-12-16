// UX cluster 3 (the UX audit of 9 Dec): the Browser tree, where every node is a node (select, eye, menu, keys, reveal, Find).
//   node v10/study/check_ux_tree.mjs <scratch-dashboard-url> [project-id: the kart fixture]
// Fixtures: the kart (the argument), the tray and the board (/). Run it against a scratch dashboard, never :8765. Every test also asserts zero page exceptions.
import assert from 'node:assert/strict';
import { CMD, FIXTURES, SHIFT, args, launch, runTests, sleep, viewer } from './ux_cdp.mjs';

const { base, project } = args('check_ux_tree.mjs');
const page = await launch();
const { js, click, key } = page;
const kart = base + '/p/' + project + '/', tray = base + '/p/' + FIXTURES.tray + '/', board = base + '/p/folding-board/';          // (13 Dec: the board at its project path)
const rowAt = (label, extra = '') => js(`(()=>{const r=[...document.querySelectorAll('#tl .tr${extra}')].find(r=>r.querySelector('.tn').textContent.trim().startsWith(${JSON.stringify(label)}));
  if(!r)return null;r.scrollIntoView({block:'center'});const b=r.querySelector('.tn').getBoundingClientRect();return {x:b.x+Math.min(30,b.width/2),y:b.y+b.height/2,key:r.dataset.key,r:+r.dataset.r};})()`);
const R = k => `[...document.querySelectorAll('#tl .tr')].find(r=>r.dataset.key===${JSON.stringify(k)})`;          // (a row by its node key, in the page)
const row = (k, expr) => js(`(()=>{const r=${R(k)};return r?(${expr}):null;})()`);
const cam = () => js(viewer.cam);
const tops = () => js(`[...document.querySelectorAll('#tl .tr')].map(r=>Math.round(r.getBoundingClientRect().top))`);
const underPointer = (x, y) => js(`document.elementFromPoint(${x},${y})?.closest('#tl .tr')?.dataset.key||null`);
const rowNow = label => js(`(()=>{const r=[...document.querySelectorAll('#tl .tr')].find(r=>r.querySelector('.tn').textContent.trim().startsWith(${JSON.stringify(label)}));
  if(!r)return null;const b=r.querySelector('.tn').getBoundingClientRect();return {x:b.x+Math.min(30,b.width/2),y:b.y+b.height/2,key:r.dataset.key};})()`);          // (where it is now: never scrolled)
// (10 Dec, round 2) every node open, on any version of the tree (the expand-all icon, else each chevron in turn): how many nodes it opened
const openAll = () => js(`(()=>{let n=0;for(let i=0;i<800;i++){const c=document.querySelector('#tl [aria-expanded=false]');if(!c)break;(c.matches('button')?c:c.querySelector('[data-do=open],.tt')).click();n++;}return n;})()`);
// the rows a pointer reaches now, top to bottom: the centre inside the list and the row itself under it ({key, x, y})
const rowsInView = () => js(`(()=>{const tl=document.getElementById('tl').getBoundingClientRect();return [...document.querySelectorAll('#tl .tr')].map(r=>{const n=r.querySelector('.tn').getBoundingClientRect(),b=r.getBoundingClientRect();
  return {key:r.dataset.key,x:Math.round(n.x+Math.min(30,n.width/2)),y:Math.round(b.top+b.height/2)};}).filter(q=>q.y>tl.top+1&&q.y<tl.bottom-1&&document.elementFromPoint(q.x,q.y)?.closest('#tl .tr')?.dataset.key===q.key);})()`);
const topsByKey = () => js(`Object.fromEntries([...document.querySelectorAll('#tl .tr')].map(r=>[r.dataset.key,r.getBoundingClientRect().top]))`);
const moved = (a, b) => Math.max(0, ...Object.keys(a).filter(k => k in b).map(k => Math.abs(a[k] - b[k])));
async function press(x, y, button = 'left', modifiers = 0) {          // a real click with no wait after it (the page handles it before the call returns)
  const buttons = button === 'right' ? 2 : 1;
  await page.mouse('mouseMoved', x, y, { modifiers });
  await page.mouse('mousePressed', x, y, { button, buttons, clickCount: 1, modifiers });
  await page.mouse('mouseReleased', x, y, { button, buttons: 0, clickCount: 1, modifiers });
}

const tests = [
  ['tray: the single top-level group starts open; its row selects all its parts and keeps its expansion', async () => {
    await page.goto(tray);
    const groups = await js(`[...document.querySelectorAll('#tl .tr.tg')].map(r=>[r.querySelector('.tn').textContent,r.getAttribute('aria-expanded'),r.dataset.key])`);
    const main = groups.filter(g => g[0] !== 'Reference objects');
    assert.equal(main.length, 1, 'one main group (the reference objects aside): ' + JSON.stringify(groups));
    assert.equal(main[0][1], 'true', 'it starts open');
    const g = await rowAt(main[0][0], '.tg');
    await click(g.x, g.y);
    const want = await js(`BoardViewer.parts.filter(p=>p.group===${JSON.stringify(main[0][0])}).map(p=>p.id).sort()`);
    assert.deepEqual((await js('BoardViewer.selection()')).sort(), want, 'every part of the group');
    assert.ok(await row(g.key, `r.classList.contains('is-selected')`), 'the row is .is-selected');
    assert.equal(await row(g.key, `r.getAttribute('aria-expanded')`), 'true', 'aria-expanded unchanged');
  }],
  ['tray: a click and a Cmd/Ctrl-click move no row; Cmd/Ctrl adds rows, never the reference objects', async () => {
    await page.goto(tray); await key('Escape');
    const t0 = await tops(), a = await rowNow('Slim insert');
    await click(a.x, a.y);
    assert.deepEqual(await tops(), t0, 'no row moved when the selection appeared in the Inspector');
    assert.equal(await underPointer(a.x, a.y), a.key, 'the clicked row is still under the pointer');
    const b = await rowNow('Wide insert');
    await click(b.x, b.y, { modifiers: CMD });
    assert.deepEqual(await tops(), t0, 'no row moved on a Cmd/Ctrl-click');
    const c = await rowNow('Tray');
    await click(c.x, c.y, { modifiers: CMD });
    assert.equal((await js('BoardViewer.selection()')).length, 7, 'the slim, wide and tray rows: the 7 components, never the reference objects');
    assert.ok(await js(`BoardViewer.selection().every(id=>BoardViewer.parts.find(p=>p.id===id).role!=='reference')`), 'no reference object selected');
    await key('Escape');
  }],
  // (10 Dec, round 2) every row a pointer reaches, in the kart, the board and the tray, as the tree opens, all open, and (where it scrolls) scrolled to its middle:
  // from no selection, a click moves no row by more than 1 px and leaves the row under the pointer; a second click 150 ms later selects the row it aimed at
  // (the next one); a right click moves no row either and opens the menu with a corner at the pointer, for the row clicked.
  ['kart, board and tray: a click or right click on any row moves no row; a second click 150 ms later lands where aimed; the menu opens at the pointer', async () => {
    const out = [];
    for (const [name, at] of [['kart', kart], ['board', board], ['tray', tray]]) {
      await page.goto(at); await key('Escape');
      for (const state of ['as it opens', 'all open', 'all open, scrolled']) {
        if (state === 'all open') assert.ok(await openAll() > 0, name + ': nodes to open');
        if (state === 'all open, scrolled' && !(await js(`(()=>{const t=document.getElementById('tl');t.scrollTop=Math.round((t.scrollHeight-t.clientHeight)/2);return t.scrollTop;})()`))) continue;
        const rows = await rowsInView(), where = name + ' (' + state + ')';
        assert.ok(rows.length >= 4, where + ': rows in view: ' + rows.length);
        let worst = 0, menus = 0;
        for (let i = 0; i < rows.length; i++) {
          const r = rows[i], aim = rows[i + 1] || rows[i - 1];
          await js('BoardViewer.choose([])');
          const before = await topsByKey();
          await press(r.x, r.y); const t1 = Date.now();
          const d = moved(before, await topsByKey()); worst = Math.max(worst, d);
          assert.ok(d <= 1, where + ': a click on ' + r.key + ' moved a row by ' + d.toFixed(1) + ' px');
          assert.equal(await underPointer(r.x, r.y), r.key, where + ': the clicked row is still under the pointer');
          await sleep(Math.max(0, 150 - (Date.now() - t1)));
          await press(aim.x, aim.y);
          assert.ok(await row(aim.key, `r.classList.contains('is-selected')`), where + ': 150 ms after ' + r.key + ', a click at ' + aim.key + ' selects it (under the pointer: ' + await underPointer(aim.x, aim.y) + ')');
        }
        for (const r of rows) {
          await js('BoardViewer.choose([])');
          const before = await topsByKey();
          await press(r.x, r.y, 'right');
          const m = await js(`(()=>{const m=document.getElementById('component-menu'),t=document.querySelector('#tl .tr.menu-target');if(m.hidden)return null;const a=m.getBoundingClientRect();return {left:a.left,right:a.right,top:a.top,bottom:a.bottom,key:t?t.dataset.key:null};})()`);
          const d = moved(before, await topsByKey()); worst = Math.max(worst, d);
          assert.ok(d <= 1, where + ': a right click on ' + r.key + ' moved a row by ' + d.toFixed(1) + ' px');
          const corner = m && (Math.abs(m.left - r.x) <= 2 || Math.abs(m.right - r.x) <= 2) && (Math.abs(m.top - r.y) <= 2 || Math.abs(m.bottom - r.y) <= 2);
          assert.ok(m && m.key === r.key && corner, where + ': the menu for ' + r.key + ' opens with a corner at the pointer: ' + JSON.stringify({ menu: m, x: r.x, y: r.y }));
          menus++;
          await key('Escape');
        }
        out.push(where + ': ' + rows.length + ' rows, ' + menus + ' menus, worst move ' + worst.toFixed(1) + ' px');
      }
      await js(`localStorage.removeItem('cad-tree-open/'+(window.BOARD.project?.id||'folding-board'))`);          // (the next tests start from each tree as it opens)
    }
    console.log('  ' + out.join('\n  '));
  }],
  // (10 Dec, round 3) the always-shown dock took 30 % of the column with nothing selected (the kart's Browser at 1440 x 900: 638 -> 396 px; the board at
  // 1024 x 700: 7 of its 11 groups in reach): its height is the owner's, by the splitter above it; folded, the Browser has all but the dock's title line.
  ['the Inspector dock: dragged down it folds to a title line and the Browser gets its rows back; a selection moves no row, folded or tall; kept over a reload; at most 65 %; double click, keys and the title line', async () => {
    const dims = () => js(`(()=>{const h=id=>document.getElementById(id).getBoundingClientRect().height;return {tl:h('tl'),panel:h('panel'),ws:h('ws-design'),folded:document.getElementById('panel').classList.contains('folded'),kept:localStorage.getItem('inspector-h'),title:document.getElementById('pt').textContent};})()`);
    async function drag(dy) {                                       // a real drag of the splitter by dy px
      const s = await page.box('#psplit'); assert.ok(s, 'the splitter shows');
      await page.mouse('mouseMoved', s.x, s.y); await page.mouse('mousePressed', s.x, s.y, { button: 'left', buttons: 1, clickCount: 1 });
      for (let i = 1; i <= 8; i++) await page.mouse('mouseMoved', s.x, s.y + dy * i / 8, { button: 'left', buttons: 1 });
      await page.mouse('mouseReleased', s.x, s.y + dy, { button: 'left', buttons: 0, clickCount: 1 }); await sleep(200);
    }
    async function pickLowest(where) {                               // a click on the lowest row in reach: nothing moves, neither height changes
      const rows = await rowsInView(), r = rows[rows.length - 1], d0 = await dims(), before = await topsByKey();
      await press(r.x, r.y);
      const d = moved(before, await topsByKey()), d1 = await dims();
      assert.ok(d <= 1, where + ': a click on the lowest row ' + r.key + ' moved a row by ' + d.toFixed(1) + ' px');
      assert.equal(await underPointer(r.x, r.y), r.key, where + ': the clicked row is still under the pointer');
      assert.ok(Math.abs(d1.tl - d0.tl) < 0.5 && Math.abs(d1.panel - d0.panel) < 0.5, where + ': the selection resized nothing: ' + JSON.stringify([d0, d1]));
      assert.notEqual(d1.title, 'No selection', where + ': the dock names the selection');
      await key('Escape'); return rows.length;
    }
    const out = [];
    const size = (width, height) => page.send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: 1, mobile: false });
    try {
      for (const [name, at, w, h] of [['kart', kart, 1440, 900], ['board', board, 1024, 700]]) {          // (the board at a laptop's height, where the dock cost it most)
        await size(w, h); await page.goto(at); await js(`localStorage.removeItem('inspector-h')`); await page.reload(); await key('Escape');
        const dz = await dims();          // (11 Dec: by default the dock is its title line, 'Inspector', never 'No selection'; a click on it opens it)
        assert.ok(dz.folded && dz.panel <= 44 && dz.title !== 'No selection', name + ': by default the dock is its title line: ' + JSON.stringify(dz));
        { const tl = await page.box('#panel .ph'); assert.ok(tl, 'the title line'); await click(tl.x, tl.y); await sleep(300); }
        const d0 = await dims(), r0 = (await rowsInView()).length;
        assert.ok(!d0.folded && d0.panel >= 140 && d0.panel <= 0.31 * d0.ws, name + ': opened, 30 % of the column: ' + JSON.stringify(d0));
        await drag(400);
        const d1 = await dims(), r1 = await pickLowest(name + ', folded');
        assert.ok(d1.folded && d1.panel <= 44, name + ': all the way down the dock folds to its title line: ' + JSON.stringify(d1));
        assert.ok(d1.tl - d0.tl >= d0.panel - 50 && r1 > r0, name + ': the Browser gets the dock\'s height back: ' + d0.tl.toFixed(0) + ' -> ' + d1.tl.toFixed(0) + ' px, ' + r0 + ' -> ' + r1 + ' rows in reach');
        await page.reload();
        assert.ok((await dims()).folded, name + ': still folded after a reload (' + (await dims()).kept + ')');
        const t = await page.box('#pt'); await click(t.left + 20, t.y);
        const d2 = await dims(); assert.ok(!d2.folded && Math.abs(d2.panel - d0.panel) < 1, name + ': a click on the title line unfolds it to its height: ' + JSON.stringify(d2));
        await drag(-1000);
        const d3 = await dims(); await pickLowest(name + ', dragged all the way up');
        assert.ok(d3.tl >= 0.35 * d3.ws - 1 && d3.panel <= 0.65 * d3.ws + 1 && d3.panel > d0.panel - 1, name + ': at most 65 %, the Browser keeps 35 %: ' + JSON.stringify(d3));
        await js(`document.getElementById('psplit').focus()`); await key('Enter');
        assert.ok((await dims()).folded, name + ': Enter on the splitter folds the dock');
        await key('Enter'); const d4 = await dims();
        assert.ok(!d4.folded && Math.abs(d4.panel - d3.panel) < 1, name + ': Enter again: the height it had');
        await key('ArrowDown'); assert.ok(Math.abs((await dims()).panel - (d4.panel - 16)) < 1.5, name + ': ArrowDown: 16 px lower');
        const s = await page.box('#psplit'); await click(s.x, s.y, { count: 2 });
        const d5 = await dims(); assert.ok(!d5.folded && Math.abs(d5.panel - d0.panel) < 1 && /"h":0\b/.test(d5.kept || '') && /"fold":false/.test(d5.kept || ''), name + ': a double click resets it to its default height, open (kept: folded is the default since 11 Dec): ' + JSON.stringify(d5));
        out.push(name + ' ' + w + 'x' + h + ': Browser ' + d0.tl.toFixed(0) + ' px (' + r0 + ' rows) with the dock, ' + d1.tl.toFixed(0) + ' px (' + r1 + ' rows) folded; dragged up: dock ' + d3.panel.toFixed(0) + ' of ' + d3.ws.toFixed(0) + ' px');
      }
    } finally { await js(`localStorage.removeItem('inspector-h')`).catch(() => {}); await size(page.width, page.height); }          // (the next tests start from the default dock and size)
    console.log('  ' + out.join('\n  '));
  }],
  ['tray: the right click makes the row the selection; nothing moves; the menu opens at the click point on its own row', async () => {
    await page.goto(tray); await key('Escape');
    const t0 = await tops(), w = await rowNow('Wide insert');
    await click(w.x, w.y, { button: 'right' });
    const m = await js(`(()=>{const m=document.getElementById('component-menu'),r=document.querySelector('#tl .tr.menu-target');if(m.hidden||!r)return null;const a=m.getBoundingClientRect(),b=r.getBoundingClientRect();return {menuTop:a.top,menuLeft:a.left,rowTop:b.top,rowBottom:b.bottom,key:r.dataset.key};})()`);
    assert.deepEqual(await tops(), t0, 'no row moved on the right click');
    assert.ok(m && m.key === w.key && m.menuTop >= m.rowTop - 1 && m.menuTop <= m.rowBottom + 1 && Math.abs(m.menuLeft - w.x) <= 2, 'the menu opens on its row at the click point: ' + JSON.stringify({ ...m, x: w.x }));
    await key('Escape'); await key('Escape');
  }],
  ['tray: family and instance labels; no count on single rows', async () => {
    const fam = await rowAt('Slim insert', '.tk');
    assert.ok(fam, 'the Slim insert family');
    assert.equal(await row(fam.key, `r.querySelector('.tn').textContent`), 'Slim insert', 'the family reads "Slim insert", not one instance\'s name');
    if (await row(fam.key, `r.getAttribute('aria-expanded')`) === 'false') { await row(fam.key, `r.querySelector('.tt').click()`); await sleep(300); }
    const kids = await js(`[...document.querySelectorAll('#tl .tr.ti')].map(r=>r.querySelector('.tn').textContent)`);
    assert.deepEqual(kids.slice().sort(), ['front center', 'front left', 'rear center', 'rear right'], 'instance labels: ' + kids);
    assert.equal(await js(`[...document.querySelectorAll('#tl .tr')].filter(r=>r.querySelector('.count') && +r.querySelector('.count').textContent<2).length`), 0, 'no count of 1');
  }],
  ['kart: a double click on a family row fits it and leaves its expansion', async () => {
    await page.goto(kart);
    const f = await rowAt('Axle block ply', '.tk') || await rowAt('Axle block outboard ply', '.tk');          // (older code: the family named after one ply)
    const before = await row(f.key, `r.getAttribute('aria-expanded')`);
    await click(f.x, f.y, { count: 2 }); await sleep(450); await page.until(viewer.idle, 'the flight', 5000);
    assert.equal(await row(f.key, `r.getAttribute('aria-expanded')`), before, 'aria-expanded unchanged');
    const ids = await js(`BoardViewer.selection()`), box = await js(`BoardViewer.box(${JSON.stringify(ids)})`);
    assert.equal(ids.length, 12, 'the family\'s 12 parts');
    const c = box.lo.map((v, i) => (v + box.hi[i]) / 2), d = Math.hypot(...box.hi.map((v, i) => v - box.lo[i]));
    assert.ok(Math.hypot(...(await cam()).target.map((v, i) => v - c[i])) <= 0.01 * d, 'the camera centres the family');
  }],
  ['a right click on the group row: no browser menu, THE menu, the row marked; its aria-expanded stays its own', async () => {
    await key('Escape');
    await js(`window.__ctx=null;window.addEventListener('contextmenu',e=>{window.__ctx=e.defaultPrevented;},{once:true});`);
    const g = await rowAt('Components', '.tg'), was = await row(g.key, `r.getAttribute('aria-expanded')`);
    await click(g.x, g.y, { button: 'right' });
    assert.equal(await js('window.__ctx'), true, 'the default menu is prevented');
    assert.ok(await js(`!!document.querySelector('[role=menu]:not([hidden])')`), 'a [role=menu] shows');
    assert.ok(await row(g.key, `r.classList.contains('menu-target')`), 'the row has .menu-target');
    assert.equal((await js('BoardViewer.selection()')).length, 106, 'the row became the selection');
    assert.equal(await row(g.key, `r.getAttribute('aria-expanded')`), was, 'the open menu does not write the row\'s aria-expanded');
    await key('Escape');
    assert.ok(!(await row(g.key, `r.classList.contains('menu-target')`)), 'the mark goes with the menu');
    assert.equal(await row(g.key, `r.getAttribute('aria-expanded')`), was, 'after Esc the group still reads ' + was);
    assert.equal(await js(`document.querySelectorAll('#tl .tr').length>5`), true, 'its rows still listed');
    // a leaf row: no aria-expanded while its menu is open, after Esc, through Shift+F10 and after Fit
    const leaf = await rowAt('Backrest');
    await click(leaf.x, leaf.y, { button: 'right' });
    assert.equal(await row(leaf.key, `r.getAttribute('aria-expanded')`), null, 'a leaf row has no aria-expanded with its menu open');
    await key('Escape');
    assert.equal(await row(leaf.key, `r.getAttribute('aria-expanded')`), null, '... nor after Esc');
    await row(leaf.key, `r.focus()`); await key('F10', SHIFT);
    assert.ok(await js(`!document.getElementById('component-menu').hidden`), 'Shift+F10 opens the menu');
    await js(`document.querySelector('#component-menu [data-cmd=fit]').click()`); await sleep(450);
    assert.equal(await row(leaf.key, `r.getAttribute('aria-expanded')`), null, '... nor after Fit');
    assert.equal(await row(g.key, `r.getAttribute('aria-expanded')`), was, 'the group row is untouched throughout');
    await page.until(viewer.idle, 'the flight', 5000); await key('Escape');
  }],
  ['every row has one eye: open when visible, mixed when part of it is hidden', async () => {
    await key('Escape');
    const f = await rowAt('Axle beam ply', '.tk') || await rowAt('Axle beam lower ply', '.tk');
    if (await row(f.key, `r.getAttribute('aria-expanded')`) === 'false') { await row(f.key, `r.querySelector('.tt').click()`); await sleep(300); }
    const eyes = await js(`[...document.querySelectorAll('#tl .tr')].map(r=>r.querySelectorAll('[data-do=hide]').length)`);
    assert.ok(eyes.length > 5 && eyes.every(n => n === 1), 'exactly one eye per row');
    // (15 Dec) which of the kit's eyes (ui-kit.js) a button draws
    const EYE_OF = `(b=>{if(!b)return null;const k=document.createElement('div');for(const n of ['eye','eye-off','eye-mixed']){k.innerHTML=UIKit.icon(n);if(k.innerHTML===b.innerHTML)return n;}return '?'})`;
    assert.ok(await js(`[...document.querySelectorAll('#tl .tr:not(.off) [data-do=hide]')].every(b=>${EYE_OF}(b)==='eye')`), 'visible rows show the kit\'s eye');
    const gap = await js(`(()=>{const tl=document.getElementById('tl').getBoundingClientRect();return Math.min(...[...document.querySelectorAll('#tl .tr [data-do=hide]')].map(e=>tl.right-e.getBoundingClientRect().right));})()`);
    assert.ok(gap >= 12, 'every eye sits clear of an overlay scrollbar (12 px from the list\'s right edge): ' + gap);
    await row(f.key, `r.nextElementSibling.querySelector('[data-do=hide]').click()`); await sleep(300);
    assert.equal(await row(f.key, `${EYE_OF}(r.querySelector('[data-do=hide]'))`), 'eye-mixed', 'the family\'s eye is mixed');
    assert.equal(await row(f.key, `r.querySelector('[data-do=hide]').getAttribute('aria-pressed')`), 'mixed');
    await row(f.key, `r.nextElementSibling.querySelector('[data-do=hide]').click()`); await sleep(300);
    assert.equal(await row(f.key, `${EYE_OF}(r.querySelector('[data-do=hide]'))`), 'eye');
  }],
  ['a collapsed family with one selected instance reads partial; a 3D pick reveals the instance', async () => {
    const f = await rowAt('Axle beam ply', '.tk') || await rowAt('Axle beam lower ply', '.tk');
    const inst = await row(f.key, `r.nextElementSibling.dataset.part`);
    const ir = await row(f.key, `(()=>{const b=r.nextElementSibling.querySelector('.tn').getBoundingClientRect();return [b.x+20,b.y+b.height/2];})()`);
    await click(ir[0], ir[1]);
    assert.deepEqual(await js('BoardViewer.selection()'), [inst]);
    await row(f.key, `r.querySelector('.tt').click()`); await sleep(300);
    assert.ok(await row(f.key, `r.classList.contains('is-partial') && !r.classList.contains('is-selected')`), 'the collapsed family is partial, not selected');
    await key('Escape');
    await js(`BoardViewer.select(${JSON.stringify(inst)})`); await sleep(200);
    assert.equal(await row(f.key, `r.getAttribute('aria-expanded')`), 'true', 'the pick opens the family');
    assert.ok(await js(`document.querySelector('#tl .tr[data-part=${JSON.stringify(inst)}]').classList.contains('is-selected')`), 'the instance row is marked');
  }],
  ['Shift-click selects exactly the rows from the anchor; Cmd/Ctrl-click toggles a row in and out', async () => {
    await key('Escape');
    const a = await rowAt('Backrest'); await click(a.x, a.y);
    const b = await rowAt('Brake hand lever'); await click(b.x, b.y, { modifiers: SHIFT });
    const want = await js(`(()=>{const rows=[...document.querySelectorAll('#tl .tr')],i=rows.findIndex(r=>r.dataset.key===${JSON.stringify(a.key)}),j=rows.findIndex(r=>r.dataset.key===${JSON.stringify(b.key)});
      return {n:Math.abs(j-i)+1};})()`);
    const union = await js(`(()=>{const rows=[...document.querySelectorAll('#tl .tr')],i=rows.findIndex(r=>r.dataset.key===${JSON.stringify(a.key)}),j=rows.findIndex(r=>r.dataset.key===${JSON.stringify(b.key)}),out=new Set();
      for(const r of rows.slice(Math.min(i,j),Math.max(i,j)+1)){r.click();for(const id of BoardViewer.selection())out.add(id);}return [...out].sort();})()`);          // (each row's own parts, read by clicking it alone)
    const a2 = await rowAt('Backrest'); await click(a2.x, a2.y); const b2 = await rowAt('Brake hand lever'); await click(b2.x, b2.y, { modifiers: SHIFT });
    const sel = (await js('BoardViewer.selection()')).sort();
    assert.ok(want.n >= 3, 'a range of ' + want.n + ' rows');
    assert.deepEqual(sel, union, 'exactly the union of the rows\' parts');
    assert.ok(await js('BoardViewer.parts.length') > sel.length, 'not everything');
    const c = await rowAt('Floor pan'); await click(c.x, c.y, { modifiers: CMD });
    assert.deepEqual((await js('BoardViewer.selection()')).sort(), [...union, 'floor'].sort(), 'Cmd/Ctrl-click adds a row');
    const c2 = await rowAt('Floor pan'); await click(c2.x, c2.y, { modifiers: CMD });
    assert.deepEqual((await js('BoardViewer.selection()')).sort(), union, 'a second Cmd/Ctrl-click takes it out again');
  }],
  ['the keyboard: one tab stop, arrows move and select, right opens, left closes', async () => {
    await page.goto(kart); await key('Escape');
    const q = await page.box('#q'); await click(q.x, q.y);
    let hops = 0;
    while (!(await js(`document.getElementById('tl').contains(document.activeElement)`)) && hops < 40) { await key('Tab'); hops++; }
    assert.ok(await js(`document.activeElement.matches('#tl .tr[role=treeitem]')`), 'Tab from Find lands on a tree row after ' + hops + ' stops');
    assert.equal(await js(`document.querySelectorAll('#tl [tabindex="0"]').length`), 1, 'one tab stop in the tree');
    const first = await js(`document.activeElement.dataset.key`);
    await key('Tab');
    assert.ok(!(await js(`document.getElementById('tl').contains(document.activeElement)`)), 'the next Tab leaves the tree');
    await key('Tab', SHIFT);
    assert.equal(await js(`document.activeElement.dataset.key`), first, 'Shift-Tab comes back to the same row');
    await key('ArrowDown');
    const next = await js(`(()=>{const e=document.activeElement;return {key:e.dataset.key,part:e.dataset.part||null,sel:e.classList.contains('is-selected')};})()`);
    assert.notEqual(next.key, first, 'focus moves down');
    assert.ok(next.sel, 'ArrowDown selects the next row');
    await key('ArrowUp'); assert.equal(await js(`document.activeElement.dataset.key`), first);
    assert.equal(await js(`document.activeElement.getAttribute('aria-expanded')`), 'true');
    await key('ArrowLeft'); assert.equal(await js(`document.activeElement.getAttribute('aria-expanded')`), 'false', 'ArrowLeft closes the group');
    await key('ArrowRight'); assert.equal(await js(`document.activeElement.getAttribute('aria-expanded')`), 'true', 'ArrowRight opens a closed group');
    await key('ArrowRight'); assert.equal(await js(`document.activeElement.getAttribute('aria-level')`), '2', 'ArrowRight again: its first child');
    await key('ArrowLeft'); assert.equal(await js(`document.activeElement.dataset.key`), first, 'ArrowLeft: back to the parent');
    await key('ArrowDown', CMD);
    const moved = await js(`document.activeElement.dataset.key`), selBefore = await js('BoardViewer.selection()');
    assert.notEqual(moved, first, 'Cmd/Ctrl-ArrowDown moves the focus');
    assert.equal(selBefore.length, 106, '... and keeps the selection');
    await key(' ');
    assert.ok((await js('BoardViewer.selection()')).length < 106, 'Space toggles the focused row out of the selection');
  }],
  ['Find: a combobox; the Browser shows only the matches; Esc clears', async () => {
    await page.goto(kart);
    const q = await page.box('#q'); await click(q.x, q.y); await page.type('washer'); await sleep(400);
    assert.deepEqual(await js(`[document.getElementById('q').getAttribute('role'),document.getElementById('q').getAttribute('aria-expanded'),document.getElementById('q').getAttribute('aria-controls'),document.getElementById('qres').getAttribute('role')]`), ['combobox', 'true', 'qres', 'listbox']);
    const shown = await js(`[...document.querySelectorAll('#tl .tr.tk')].map(r=>r.querySelector('.tn').textContent)`);
    assert.ok(shown.length >= 3 && shown.every(t => /washer/i.test(t)), 'only washer families in the Browser: ' + shown);
    await key('ArrowDown');
    assert.equal(await js(`document.getElementById('q').getAttribute('aria-activedescendant')`), 'qo-0', 'ArrowDown marks the first option');
    await key('Escape');
    assert.equal(await js(`document.getElementById('q').value`), '', 'Esc clears');
    assert.ok(await js(`[...document.querySelectorAll('#tl .tr.tk')].some(r=>!/washer/i.test(r.querySelector('.tn').textContent))`), 'the Browser shows everything again');
  }],
  ['the expand-all icon opens everything, then closes everything', async () => {
    const closed = await js(`document.querySelectorAll('#tl .tr[aria-expanded=false]').length`);
    assert.ok(closed > 0, 'closed nodes to open: ' + closed);
    const b = await page.box('#texp'); await click(b.x, b.y);
    assert.equal(await js(`[...document.querySelectorAll('#tl .tr[aria-expanded=false]')].length`), 0, 'all open');
    const open = await js(`document.querySelectorAll('#tl .tr[aria-expanded=true]').length`);
    assert.ok(open > closed, 'more nodes open than were closed at first: ' + open);
    await click(b.x, b.y);
    assert.equal(await js(`[...document.querySelectorAll('#tl .tr[aria-expanded=true]')].length`), 0, 'all closed');
    assert.ok(await js(`document.querySelectorAll('#tl .tr[aria-expanded=false]').length`) > 0, 'nodes there to read closed');
    await click(b.x, b.y); await click(b.x, b.y);
  }],
  ['board, fully expanded: a pick opens its family, marks the instance row and shows it, in under 60 ms', async () => {
    await page.goto(board);
    assert.ok(await js(`document.querySelectorAll('#tl .tr[aria-expanded=false]').length`) > 0, 'closed nodes at first');
    const b = await page.box('#texp'); await click(b.x, b.y); await sleep(300);
    assert.equal(await js(`[...document.querySelectorAll('#tl .tr[aria-expanded=false]')].length`), 0, 'fully expanded');
    assert.ok(await js(`document.querySelectorAll('#tl .tr.ti').length`) > 100, 'instance rows listed');
    const pick = await js(`(()=>{const f=[...document.querySelectorAll('#tl .tr.tk[aria-expanded=true]')].filter(r=>+r.querySelector('.count').textContent>=3).at(-1);
      const inst=f.nextElementSibling.nextElementSibling.dataset.part;f.querySelector('.tt').click();return {fam:f.dataset.key,inst,rows:document.querySelectorAll('#tl .tr').length};})()`);
    await sleep(300);
    assert.equal(await row(pick.fam, `r.getAttribute('aria-expanded')`), 'false', 'its family closed first');
    const t = await js(`(()=>{const t0=performance.now();BoardViewer.select(${JSON.stringify(pick.inst)});const r=document.querySelector('#tl .tr[data-part=${JSON.stringify(pick.inst)}]'),box=document.getElementById('tl').getBoundingClientRect(),b=r&&r.getBoundingClientRect();
      return {ms:performance.now()-t0,selected:!!r&&r.classList.contains('is-selected'),inside:!!b&&b.top>=box.top&&b.bottom<=box.bottom,open:${R(pick.fam)}.getAttribute('aria-expanded'),rows:document.querySelectorAll('#tl .tr').length};})()`);
    console.log('  ' + pick.inst + ': ' + t.ms.toFixed(1) + ' ms, ' + t.rows + ' rows');
    assert.ok(t.selected && t.inside && t.open === 'true', JSON.stringify(t));
    assert.ok(t.ms < 60, 'under 60 ms: ' + t.ms.toFixed(1));
    // ten more picks of instances in closed families, then a real click on the canvas
    const ms = await js(`(()=>{const fams=[...document.querySelectorAll('#tl .tr.tk[aria-expanded=true]')].filter(r=>+r.querySelector('.count').textContent>=2).slice(0,10),out=[];
      for(const f of fams){const key=f.dataset.key,r0=[...document.querySelectorAll('#tl .tr')].find(r=>r.dataset.key===key);const inst=r0.nextElementSibling.dataset.part;r0.querySelector('.tt').click();
        const t0=performance.now();BoardViewer.select(inst);const ms=performance.now()-t0,r=document.querySelector('#tl .tr[data-part='+JSON.stringify(inst)+']'),box=document.getElementById('tl').getBoundingClientRect(),b=r&&r.getBoundingClientRect();
        out.push([ms,!!r&&r.classList.contains('is-selected')&&b.top>=box.top&&b.bottom<=box.bottom]);}return out;})()`);
    const sorted = ms.map(m => m[0]).sort((a, b) => a - b);
    console.log('  10 picks: median ' + sorted[sorted.length >> 1].toFixed(1) + ' ms, max ' + sorted.at(-1).toFixed(1) + ' ms');
    assert.ok(ms.length === 10 && ms.every(m => m[1]), 'every pick marks its row in view: ' + JSON.stringify(ms));
    assert.ok(sorted[sorted.length >> 1] < 60, 'median under 60 ms');
    await key('Escape');
    const target = await js(`(()=>{const c=BoardViewer.canvas.getBoundingClientRect(),pts=[];for(let i=2;i<19;i++)for(let j=2;j<19;j++)pts.push([c.width*i/20,c.height*j/20]);
      const ids=${viewer.pickIds}(pts);          // (one pick pass for the 289 points: R8, a raycast each passed the 60 s evaluate limit under load)
      for(let k=0;k<pts.length;k++){const id=ids[k],x=pts[k][0],y=pts[k][1];if(!id)continue;
      const path=[...document.querySelectorAll('#tl .tr.tk')].find(f=>{let n=f.nextElementSibling;while(n&&n.classList.contains('ti')){if(n.dataset.part===id)return true;n=n.nextElementSibling;}return false;});
      if(path && document.elementFromPoint(c.left+x,c.top+y)===BoardViewer.canvas){path.querySelector('.tt').click();return {id,fam:path.dataset.key,x:c.left+x,y:c.top+y};}}return null;})()`);
    assert.ok(target, 'an instance of a family in view');
    await sleep(200);
    assert.equal(await row(target.fam, `r.getAttribute('aria-expanded')`), 'false', 'its family closed');
    await js(`window.__pd=0;BoardViewer.canvas.addEventListener('pointerdown',()=>{window.__pd=performance.now();},{once:true,capture:true});`);
    await click(target.x, target.y);
    const real = await js(`(()=>{const r=document.querySelector('#tl .tr[data-part=${JSON.stringify(target.id)}]'),box=document.getElementById('tl').getBoundingClientRect(),b=r&&r.getBoundingClientRect();
      return {selected:!!r&&r.classList.contains('is-selected'),inside:!!b&&b.top>=box.top&&b.bottom<=box.bottom,open:${R(target.fam)}.getAttribute('aria-expanded')};})()`);
    assert.deepEqual(real, { selected: true, inside: true, open: 'true' }, 'a real click on ' + target.id + ' opens its family and shows its row');
  }],
  ['board, Find "washer": the best 8 and "All N matches"; Enter selects all; expansion survives a reload', async () => {
    const q = await page.box('#q'); await click(q.x, q.y); await page.type('washer'); await sleep(500);
    const opts = await js(`[...document.querySelectorAll('#qres [role=option]')].map(o=>o.querySelector('span').textContent)`);
    const last = opts.at(-1), m = /^All (\d+) matches$/.exec(last);
    assert.ok(opts.length === 9 && m && +m[1] >= 20, 'eight matches then "All N matches": ' + JSON.stringify(opts));
    const total = await js(`+document.querySelector('#qres .all small').textContent.match(/\\d+/)[0]`);
    await key('Enter');
    assert.equal((await js('BoardViewer.selection()')).length, total, 'Enter selects all ' + total + ' components');
    await js(`document.getElementById('q').value='';document.getElementById('q').dispatchEvent(new Event('input'))`); await sleep(300);
    const open = await js(`[...document.querySelectorAll('#tl .tr[aria-expanded=true]')].map(r=>r.dataset.key).sort()`);
    await page.reload();
    assert.deepEqual(await js(`[...document.querySelectorAll('#tl .tr[aria-expanded=true]')].map(r=>r.dataset.key).sort()`), open, 'the same rows open after a reload');
  }],
  ['a mixed state survives a reload: a default-open group closed by hand, a family opened by hand', async () => {
    await page.goto(tray);
    const g = await rowNow('Components');
    assert.equal(await row(g.key, `r.getAttribute('aria-expanded')`), 'true', 'the main group starts open');
    const f = await rowNow('Slim insert');
    if (await row(f.key, `r.getAttribute('aria-expanded')`) !== 'true') await row(f.key, `r.querySelector('.tt').click()`);
    await sleep(200);
    const ref = await rowNow('Reference objects');
    await row(g.key, `r.querySelector('.tt').click()`); await sleep(200);          // (Components closed by hand; Slim insert stays open inside it)
    if (await row(ref.key, `r.getAttribute('aria-expanded')`) !== 'true') await row(ref.key, `r.querySelector('.tt').click()`);
    await sleep(200);
    const state = () => js(`[...document.querySelectorAll('#tl .tr[aria-expanded]')].map(r=>r.dataset.key+'='+r.getAttribute('aria-expanded')).sort()`);
    const before = await state();
    assert.ok(before.includes(g.key + '=false') && before.includes(ref.key + '=true'), 'mixed: ' + before);
    await page.reload();
    assert.deepEqual(await state(), before, 'the same rows open and closed after a reload');
    await row(g.key, `r.querySelector('.tt').click()`); await sleep(200);
    assert.equal(await row(f.key, `r.getAttribute('aria-expanded')`), 'true', 'the family opened by hand inside it is still open');
  }],
  // (10 Dec, round 2) it counts what it reads: every node opened by its chevrons (the tree of any version), the instance rows found (.ti; .tp before
  // 10 Dec) and none of them empty-handed: a fixture with families must show instance rows, or the check fails instead of passing on nothing
  ['every fixture: no bare ":n", no raw id and no two sibling rows alike (it finds the instance rows it reads)', async () => {
    const out = [];
    for (const [name, at] of [['tray', tray], ['kart', kart], ['camera mount', base + '/p/' + FIXTURES.camera + '/'], ['clip', base + '/p/' + FIXTURES.clip + '/'], ['board', board]]) {
      await page.goto(at);
      const opened = await openAll();
      const res = await js(`(()=>{const rows=[...document.querySelectorAll('#tl .tr')],ids=new Set(BoardViewer.parts.map(p=>p.id)),inst=r=>r.matches('.ti,.tp'),bad=[];
        const name=r=>(r.querySelector('.tn')||r).textContent.trim();
        for(const r of rows){const t=name(r);if(/^:\\d+$/.test(t) || ids.has(t))bad.push(t);}
        const kids=new Map();for(const r of rows.filter(inst)){let p=r.previousElementSibling;while(p&&inst(p))p=p.previousElementSibling;const k=p?(p.dataset.key||p.dataset.r):'';const l=name(r);
          const s=kids.get(k)||new Set();if(s.has(l))bad.push('twice: '+l);s.add(l);kids.set(k,s);}
        return {bad,rows:rows.length,instances:rows.filter(inst).length};})()`);
      out.push(name + ' ' + res.instances + ' of ' + res.rows + ' rows (' + opened + ' opened)');
      assert.ok(res.rows > 0 && res.instances > 0, name + ': every fixture has families of several parts, so instance rows to read: ' + res.instances + ' of ' + res.rows + ' rows (' + opened + ' nodes opened)');
      assert.deepEqual(res.bad, [], name);
    }
    console.log('  instance rows: ' + out.join(', '));
  }]
];
try { process.exitCode = await runTests(page, tests) ? 1 : 0; }
finally { await page.close(); }
