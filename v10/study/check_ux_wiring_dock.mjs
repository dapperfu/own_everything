// The wiring panel's dock and the 3D framing beside it (12 Dec): the schematic's dock moves to the bottom or the top, and each step's component is
// centred in what the dock leaves of the 3D view, not on the screen's centre under the dock. With real pointer input, on a desk (1440x900, 1024x700)
// and in the guide's panel on a tablet and a phone (820x800, 390x844):
//   D1 the dock opens at the bottom over half the 3D view; the canvas keeps its whole size under it; BoardViewer.freeArea() is what the dock leaves
//   D2 each step's component (a part placed, a wire made) is framed in the free area: its screen box inside it and centred in it (not on the
//      canvas' centre, under the dock); a part picked in the schematic is framed there too
//   D3 its edge drags its height (a real drag), its title row too; the free area follows and the step is framed in it again; a reload keeps the height
//   D4 the dock icon docks it at the top: the view's tools move under it, the component is framed below it; a reload keeps the side; the icon docks
//      it at the bottom again
//   D5 the edge is a separator (role, aria values): ArrowUp and ArrowDown change the height; a double-click gives half the view again
//   D6 a tablet and a phone: the dock is a block of the guide's panel under the step list; its bottom edge drags its height, a reload keeps it; no dock
//      icon; the 3D view is not covered (the free area is the whole canvas)
//   D7 the look, light and dark: the SCHEMATIC | REALISTIC switch in Gabarito, uppercase, 2 px corners; the edge's grip reads on the theme
//   (12 Dec, the checker of this lane: "a finger swipe on the dock's title row resizes the dock instead of scrolling the guide panel"; "a dock dragged
//   near its maximum covers two of the 3D view's own tools"; "the dock check reads the camera from the last drawn frame without waiting for a new one")
//   D8 a tablet and a phone: a finger swiped on the title row scrolls the guide's panel and the dock keeps its height; a finger on its edge resizes it
//   D9 a desk: the dock dragged as tall as it goes, at the bottom and at the top, leaves every tool of the 3D view whole and clickable
// The camera's framing does not depend on the theme: D2 to D6, D8 and D9 run in the first theme, D1 and D7 in each. Every framing is read on a frame
// drawn after the camera stopped (never the last frame's camera).
//   node v10/study/check_ux_wiring_dock.mjs <scratch-dashboard-url>          (never :8765; every test also asserts zero page exceptions)
import assert from 'node:assert/strict';
import { args, launch, runTests, sleep } from './ux_cdp.mjs';

const { board } = args('check_ux_wiring_dock.mjs');          // (13 Dec: the board at its project path, /p/folding-board/)
const VIEWPORTS = (process.env.UX_DOCK_SIZES || '1440x900,1024x700,820x800,390x844').split(',').map(s => s.split('x').map(Number));
const THEMES = (process.env.UX_DOCK_THEMES || 'light,dark').split(',');
const READY = `window.BoardViewer && BoardViewer.ready && BoardViewer.ws()==='assembly' && !document.getElementById('ws-assembly').classList.contains('waiting') && BoardViewer.assemblyState()`;
const LIMIT = 180000;          // (a test with no answer from the browser in 3 minutes fails, and the rest of its set is not run)
function guarded(tests) {
  let dead = null;
  return tests.map(([name, fn]) => [name, async () => {
    if (dead) throw Error('not run: ' + dead);
    let timer;
    try { await Promise.race([fn(), new Promise((_, no) => { timer = setTimeout(() => { dead = 'the browser gave no answer for ' + LIMIT / 1000 + ' s in an earlier test'; no(Error('no answer from the browser in ' + LIMIT / 1000 + ' s')); }, LIMIT); })]); }
    finally { clearTimeout(timer); }
  }]);
}
function lum(c) { const v = c.match(/[\d.]+/g).slice(0, 3).map(Number).map(x => { x /= 255; return x <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4; }); return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; }
function contrast(a, b) { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + .05) / (y + .05); }

// the step's component (or wire) as the camera shows it: its screen box, the free area, how much of the box is in it and how far its centre is from the
// free area's centre (a fraction of the free area's height)
const FRAMED = `(()=>{const m=BoardWiring.model(),p=BoardWiring.picked();if(!p)return null;
  const ids=p.wire?[m.wires.find(w=>w.id===p.wire).part]:[m.components.find(c=>c.id===p.comp).part];
  const b=BoardViewer.box(ids),q=[];for(let i=0;i<8;i++){const s=BoardViewer.toScreen([(i&1?b.hi:b.lo)[0],(i&2?b.hi:b.lo)[1],(i&4?b.hi:b.lo)[2]]);if(s)q.push(s);}
  const x0=Math.min(...q.map(s=>s[0])),x1=Math.max(...q.map(s=>s[0])),y0=Math.min(...q.map(s=>s[1])),y1=Math.max(...q.map(s=>s[1])),A=BoardViewer.freeArea();
  const ix=Math.max(0,Math.min(x1,A.left+A.width)-Math.max(x0,A.left)),iy=Math.max(0,Math.min(y1,A.top+A.height)-Math.max(y0,A.top));
  const cv=BoardViewer.canvas;return {pick:p,box:[x0,y0,x1,y1].map(Math.round),free:A,inside:(ix*iy)/Math.max(1,(x1-x0)*(y1-y0)),
    off:Math.abs((y0+y1)/2-(A.top+A.height/2))/A.height,offX:Math.abs((x0+x1)/2-(A.left+A.width/2))/A.width,canvas:[cv.clientWidth,cv.clientHeight]};})()`;

let failed = 0;
for (const [W, H] of VIEWPORTS) for (const theme of THEMES) {
  const desk = W > 820, first = theme === THEMES[0];
  const page = await launch({ width: W, height: H });
  const { js, until } = page;
  const box = sel => js(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});if(!e)return null;e.scrollIntoView({block:'nearest',inline:'nearest'});const r=e.getBoundingClientRect();
    if(!r.width||!r.height)return null;return {x:r.x+r.width/2,y:r.y+r.height/2,l:r.left,t:r.top,r:r.right,b:r.bottom,w:r.width,h:r.height};})()`);
  const clickSel = async sel => { const b = await box(sel); assert.ok(b, sel + ' is shown'); await page.click(b.x, b.y); return b; };
  const drag = async (sel, dy) => {          // (a real pointer drag: press, eight moves, release)
    const b = await box(sel); assert.ok(b, sel + ' is shown');
    await page.mouse('mouseMoved', b.x, b.y); await page.mouse('mousePressed', b.x, b.y, { button: 'left', buttons: 1, clickCount: 1 });
    for (let i = 1; i <= 8; i++) { await page.mouse('mouseMoved', b.x, b.y + dy * i / 8, { buttons: 1 }); await sleep(30); }
    await page.mouse('mouseReleased', b.x, b.y + dy, { button: 'left', buttons: 0, clickCount: 1 }); await sleep(500);
  };
  const dock = () => js(`(()=>{const d=document.getElementById('ew-dock'),v=document.getElementById('view'),r=d.getBoundingClientRect(),vr=v.getBoundingClientRect(),c=BoardViewer.canvas.getBoundingClientRect();
    const s=d.querySelector('.ew-sash');return {side:d.dataset.side,top:r.top-vr.top,bottom:r.bottom-vr.top,h:r.height,view:vr.height,parent:d.parentNode.id||d.parentNode.className,
      canvas:[c.width,c.height],free:BoardViewer.freeArea(),sash:{role:s.getAttribute('role'),now:+s.getAttribute('aria-valuenow'),min:+s.getAttribute('aria-valuemin'),max:+s.getAttribute('aria-valuemax')},
      icon:(()=>{const b=d.querySelector('[data-z=side]');return b&&!b.hidden&&b.getClientRects().length>0?b.getAttribute('aria-label'):null;})()};})()`);
  let wi = -1, placeSub = -1, wireSub = -1;
  const open = async (sub) => {
    await page.goto('about:blank', 'true');
    await page.goto(board + '#ws=assembly&kit=mine&rear=frame&chapter=2&step=0&theme=' + theme, READY); await sleep(600);
    if (wi < 0) {
      const g = await js(`(()=>{const k=BoardViewer.assemblyState().key,v=BOARD.assembly.story.variants[k],wi=v.findIndex(s=>s.wiring);return {wi,ops:v[wi].ops.map(o=>o.wiring?[o.wiring.kind,o.wiring.part||o.wiring.wire||'']:['',''])};})()`);
      wi = g.wi; wireSub = g.ops.findIndex(o => o[0] === 'wire');
      placeSub = -1;
      for (let i = 0; i < g.ops.length && placeSub < 0; i++) if (g.ops[i][0] === 'place') {
        await js(`BoardViewer.assemblyGo(${wi},${i})`); await sleep(300);
        if (await js(`(()=>{const p=BoardWiring.picked();return !!(p&&p.comp);})()`)) placeSub = i;          // (a part of the model: the step picks it)
      }
    }
    await js(`BoardViewer.assemblyGo(${wi},${sub == null ? -1 : sub})`);
    await until(`document.body.classList.contains('ew-on') && document.querySelector('#ew-pane svg')`, 'the wiring chapter'); await sleep(900);
    await until(`!BoardViewer.flying()`, 'the camera', 10000);
  };
  const framed = async (what) => {
    await until(`!BoardViewer.flying()`, 'the camera', 10000); await sleep(400);
    assert.ok(await js(`new Promise(r=>{let done=false;BoardViewer.onFrame(()=>{if(!done){done=true;r(true);}});BoardViewer.redraw();setTimeout(()=>{if(!done){done=true;r(false);}},5000);})`), what + ': a new frame is drawn');          // (toScreen then reads the camera of a frame drawn now)
    const f = await js(FRAMED); assert.ok(f, what + ': the step picks its part or wire');
    assert.ok(f.inside >= .92, what + ': its box is in the free area (' + (100 * f.inside).toFixed(0) + ' %): ' + JSON.stringify(f));
    assert.ok(f.off <= .18 && f.offX <= .18, what + ': centred in the free area (off by ' + (100 * f.off).toFixed(0) + ' % of its height, ' + (100 * f.offX).toFixed(0) + ' % of its width): ' + JSON.stringify(f));
    return f;
  };
  const tag = `${W}x${H} ${theme}: `, tests = [];
  tests.push([desk ? 'D1 the dock opens at the bottom over half the 3D view; the canvas keeps its size; the free area is what it leaves' : 'D6 the dock is a block of the guide\'s panel under the step list; the 3D view is not covered', async () => {
    await open(-1);
    const d = await dock();
    if (desk) {
      assert.equal(d.side, 'bottom', 'docked at the bottom'); assert.equal(d.parent, 'view', 'over the 3D view');
      assert.ok(Math.abs(d.h - Math.min(d.view * .5, 560)) <= 2, 'half the view (at most 560 px): ' + d.h + ' of ' + d.view);
      assert.ok(Math.abs(d.bottom - d.view) <= 1, 'at its bottom');
      assert.ok(Math.abs(d.canvas[1] - d.view) <= 1, 'the canvas keeps its whole height under it: ' + d.canvas[1]);
      assert.ok(d.free.top === 0 && Math.abs(d.free.height - (d.view - d.h)) <= 2, 'the free area is the rest: ' + JSON.stringify(d.free));
      assert.equal(d.icon, 'Dock at the top', 'the dock icon');
    } else {
      assert.ok(await js(`(()=>{const d=document.getElementById('ew-dock'),n=document.querySelector('#ws-assembly .aw-nav');return !!n&&d.previousElementSibling===n;})()`), 'right under the step list');
      assert.equal(d.side, 'panel'); assert.equal(d.icon, null, 'no dock icon in the panel');
      assert.ok(Math.abs(d.free.height - d.canvas[1]) <= 1 && d.free.top === 0, 'the 3D view is not covered: ' + JSON.stringify(d.free) + ' ' + d.canvas);
    }
    assert.deepEqual([d.sash.role, d.sash.now === Math.round(d.h)], ['separator', true], 'its edge is a separator with its height: ' + JSON.stringify(d.sash));
  }]);
  if (desk && first) {
    tests.push(['D2 each step\'s component is framed in the free area, not on the canvas\' centre under the dock', async () => {
      assert.ok(placeSub >= 0 && wireSub >= 0, 'a part step and a wire step: ' + placeSub + ', ' + wireSub);
      await js(`BoardViewer.assemblyGo(${wi},${placeSub})`); await sleep(700);
      const a = await framed('a part placed (step ' + (placeSub + 1) + ')');
      assert.ok(a.box[3] < a.free.top + a.free.height + 2, 'none of it under the dock');
      await js(`BoardViewer.assemblyGo(${wi},${wireSub})`); await sleep(700);
      await framed('a wire made (step ' + (wireSub + 1) + ')');
      for (let i = 0; i < 3; i++) { await clickSel('#as-next'); await sleep(500); }          // (the › button, as a hand goes on)
      const s = await js(`BoardViewer.assemblyState()`), p = await js(`BoardWiring.picked()`);
      if (p) await framed('step ' + (s.sub + 1) + ' after three › clicks');
    }]);
    tests.push(['D2 a part picked in the schematic is framed in the free area', async () => {
      const m = await js(`(()=>{const m=BoardWiring.model();return m.components.filter(c=>BoardViewer.has(c.part)).map(c=>c.id);})()`);
      const id = m.includes('battery') ? 'battery' : m[0];
      await js(`BoardWiring.pick({comp:${JSON.stringify(id)}})`); await sleep(800);
      await framed('the part ' + id + ' picked');
    }]);
    tests.push(['D3 the edge drags the height; the free area follows and the step is framed in it again; a reload keeps the height', async () => {
      await js(`BoardViewer.assemblyGo(${wi},${placeSub})`); await sleep(700);
      const d0 = await dock(), up = Math.min(110, d0.sash.max - d0.h - 4);          // (within its room: the view's tool column stays free, D9; 94 px at 1024x700)
      assert.ok(up >= 60, 'room to drag it taller: ' + JSON.stringify(d0.sash));
      await drag('#ew-dock .ew-sash', -up);
      const d1 = await dock();
      assert.ok(Math.abs(d1.h - (d0.h + up)) <= 3, 'taller by the drag (' + Math.round(up) + ' px): ' + d0.h + ' -> ' + d1.h);
      assert.ok(Math.abs(d1.free.height - (d1.view - d1.h)) <= 2, 'the free area follows: ' + JSON.stringify(d1.free));
      await framed('after the drag');
      await drag('#ew-dock #ew-info', 50);
      const d2 = await dock();
      assert.ok(Math.abs(d2.h - (d1.h - 50)) <= 3, 'the title row drags too: ' + d1.h + ' -> ' + d2.h);
      await open(placeSub);
      const d3 = await dock();
      assert.ok(Math.abs(d3.h - d2.h) <= 3, 'a reload keeps it: ' + d2.h + ' -> ' + d3.h);
      await framed('after the reload');
    }]);
    tests.push(['D4 the dock icon docks it at the top: the tools move under it, the step is framed below it; a reload keeps it; the icon brings it back', async () => {
      await clickSel('#ew-dock [data-z=side]'); await sleep(600);
      const d = await dock();
      assert.equal(d.side, 'top', 'docked at the top'); assert.ok(Math.abs(d.top) <= 1, 'at the view\'s top: ' + d.top);
      assert.equal(d.icon, 'Dock at the bottom', 'the icon now docks it at the bottom');
      const tools = await js(`['vt','vc'].map(id=>document.getElementById(id)).concat([document.querySelector('.camera-head')]).filter(Boolean).map(e=>[e.id||e.className,e.getBoundingClientRect().top-document.getElementById('view').getBoundingClientRect().top])`);
      tools.forEach(([n, t]) => assert.ok(t >= d.bottom - 1, n + ' under the dock: ' + t + ' >= ' + d.bottom));
      assert.ok(Math.abs(d.free.top - d.h) <= 2 && Math.abs(d.free.height - (d.view - d.h)) <= 2, 'the free area is below it: ' + JSON.stringify(d.free));
      await framed('docked at the top');
      await open(wireSub);
      const r = await dock();
      assert.equal(r.side, 'top', 'a reload keeps the top');
      await framed('a wire, docked at the top, after a reload');
      await clickSel('#ew-dock [data-z=side]'); await sleep(600);
      assert.equal((await dock()).side, 'bottom', 'the icon docks it at the bottom again');
      await framed('at the bottom again');
    }]);
    tests.push(['D5 keyboard on the edge: ArrowUp and ArrowDown change the height; a double-click gives half the view again', async () => {
      await js(`document.querySelector('#ew-dock .ew-sash').focus()`);
      let d0 = await dock();
      while (d0.sash.max - d0.h < 30) { await page.key('ArrowDown'); const n = await dock(); assert.ok(n.h < d0.h, 'ArrowDown at its tallest: shorter: ' + d0.h + ' -> ' + n.h); d0 = n; }          // (room for ArrowUp)
      await page.key('ArrowUp'); const d1 = await dock();
      assert.ok(Math.abs(d1.h - (d0.h + 24)) <= 2, 'ArrowUp: taller by 24 px: ' + d0.h + ' -> ' + d1.h);
      await page.key('ArrowDown'); await page.key('ArrowDown'); const d2 = await dock();
      assert.ok(Math.abs(d2.h - (d1.h - 48)) <= 2, 'ArrowDown: shorter: ' + d1.h + ' -> ' + d2.h);
      const s = await box('#ew-dock .ew-sash'); await page.click(s.x, s.y, { count: 2 }); await sleep(400);
      const d3 = await dock();
      assert.ok(Math.abs(d3.h - Math.min(d3.view * .5, 560)) <= 2, 'a double-click: half the view: ' + d3.h);
    }]);
    tests.push(['D9 the dock dragged as tall as it goes, at the bottom and at the top, leaves every tool of the 3D view whole and clickable', async () => {
      const TOOLS = `(()=>{const v=document.getElementById('view'),vr=v.getBoundingClientRect(),out=[];document.querySelectorAll('#vt button').forEach(b=>{const r=b.getBoundingClientRect();if(!r.width||!r.height)return;
        const e=document.elementFromPoint(r.left+r.width/2,r.top+r.height/2);out.push({n:b.getAttribute('aria-label'),top:Math.round(r.top-vr.top),bottom:Math.round(r.bottom-vr.top),ok:!!e&&(e===b||b.contains(e))&&r.bottom<=vr.bottom+.5&&r.top>=vr.top-.5});});return out;})()`;
      for (const side of ['bottom', 'top']) {
        if ((await dock()).side !== side) { await clickSel('#ew-dock [data-z=side]'); await sleep(600); }
        const sb = await box('#ew-dock .ew-sash'), lim = await js(`[document.getElementById('view').getBoundingClientRect().top,innerHeight]`);
        await drag('#ew-dock .ew-sash', side === 'bottom' ? lim[0] + 4 - sb.y : lim[1] - 4 - sb.y);          // (to the window's edge: the drag never leaves the window)
        const d = await dock(), t = await js(TOOLS);
        assert.ok(Math.abs(d.h - d.sash.max) <= 2, side + ': as tall as it goes: ' + d.h + ' of ' + d.view + ' (max ' + d.sash.max + ')');
        assert.ok(t.length >= 4, side + ': the view\'s tools: ' + t.length);
        t.forEach(b => assert.ok(b.ok, side + ': ' + b.n + ' is whole and clickable: ' + JSON.stringify(b) + ', the dock ' + JSON.stringify([d.top, d.bottom])));
      }
      await clickSel('#ew-dock [data-z=side]'); await sleep(600);
      const s = await box('#ew-dock .ew-sash'); await page.click(s.x, s.y, { count: 2 }); await sleep(400);          // (back to the bottom, half the view)
    }]);
  }
  if (!desk && first) tests.push(['D6 its bottom edge drags its height in the panel; a reload keeps it', async () => {
    const d0 = await dock();
    await js(`document.querySelector('#ew-dock .ew-sash').scrollIntoView({block:'center'})`); await sleep(300);          // (as a hand does: the panel scrolled so the edge has room below it)
    await drag('#ew-dock .ew-sash', 70);
    const d1 = await dock();
    assert.ok(Math.abs(d1.h - (d0.h + 70)) <= 3, 'taller by the drag: ' + d0.h + ' -> ' + d1.h);
    assert.ok(await js(`document.documentElement.scrollWidth<=innerWidth+1`), 'no sideways scroll');
    await open(-1);
    const d2 = await dock();
    assert.ok(Math.abs(d2.h - d1.h) <= 3, 'a reload keeps it: ' + d1.h + ' -> ' + d2.h);
  }]);
  tests.push(['D7 the look: the SCHEMATIC | REALISTIC switch in Gabarito, uppercase, 2 px corners; the edge\'s grip reads on the theme', async () => {
    if (!(await js(`document.body.classList.contains('ew-on')`))) await open(-1);
    const g = await js(`(()=>{const d=document.getElementById('ew-dock'),cs=e=>getComputedStyle(e),bs=[...d.querySelectorAll('.ew-kind button')],s=d.querySelector('.ew-sash'),a=getComputedStyle(s,'::after');
      return {dark:document.documentElement.getAttribute('data-theme')==='dark',kinds:bs.map(b=>[b.textContent.trim(),cs(b).fontFamily,cs(b).textTransform,cs(b).borderTopLeftRadius,b.getAttribute('aria-pressed')]),
        grip:[a.backgroundColor,a.width],bg:cs(d).backgroundColor,body:cs(document.body).backgroundColor};})()`);
    assert.equal(g.dark, theme === 'dark', 'the theme');
    assert.deepEqual(g.kinds.map(k => [k[0].toUpperCase(), k[4]]), [['SCHEMATIC', 'true'], ['REALISTIC', 'false']], 'one switch: the schematic first');
    g.kinds.forEach(k => { assert.ok(/Gabarito/.test(k[1]) && k[2] === 'uppercase', k[0] + ': Gabarito, uppercase'); assert.ok(parseFloat(k[3]) <= 2, k[0] + ': 2 px corners'); });
    assert.equal(g.bg, g.body, 'the dock on the page\'s background');
    assert.ok(parseFloat(g.grip[1]) >= 30 && contrast(g.grip[0], g.bg) >= 1.2, 'the grip shows: ' + g.grip + ' on ' + g.bg + ' (' + contrast(g.grip[0], g.bg).toFixed(2) + ')');
  }]);
  if (!desk && first) tests.push(['D8 a finger on the title row scrolls the guide\'s panel and the dock keeps its height; a finger on its edge resizes it', async () => {
    await open(-1);
    await js(`document.getElementById('ew-dock').scrollIntoView({block:'center'})`); await sleep(400);
    const SC = `(()=>{const d=document.getElementById('ew-dock');let p=d.parentNode;while(p&&p!==document.body){const s=getComputedStyle(p);if(/(auto|scroll)/.test(s.overflowY)&&p.scrollHeight>p.clientHeight)break;p=p.parentNode;}
      const sc=p&&p!==document.body?p:document.scrollingElement;return {top:sc.scrollTop,room:sc.scrollHeight-sc.clientHeight-sc.scrollTop,h:Math.round(d.getBoundingClientRect().height)};})()`;
    await page.send('Emulation.setTouchEmulationEnabled', { enabled: true, maxTouchPoints: 5 });
    const swipe = async (sel, dy) => {
      const b = await js(`(()=>{const r=document.querySelector(${JSON.stringify(sel)}).getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2];})()`);
      await page.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: b[0], y: b[1] }] });
      for (let i = 1; i <= 10; i++) { await page.send('Input.dispatchTouchEvent', { type: 'touchMove', touchPoints: [{ x: b[0], y: b[1] + dy * i / 10 }] }); await sleep(30); }
      await page.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] }); await sleep(900);
    };
    const a = await js(SC);
    assert.ok(a.room > 60, 'the panel can scroll on: ' + JSON.stringify(a));
    await swipe('#ew-dock #ew-info', -120);
    const b = await js(SC);
    assert.ok(Math.abs(b.h - a.h) <= 1, 'the dock keeps its height: ' + a.h + ' -> ' + b.h);
    assert.ok(b.top - a.top >= 40, 'the panel scrolled: ' + a.top + ' -> ' + b.top);
    await js(`document.querySelector('#ew-dock .ew-sash').scrollIntoView({block:'center'})`); await sleep(400);
    const c = await js(SC);
    await swipe('#ew-dock .ew-sash', 60);
    const d = await js(SC);
    assert.ok(Math.abs(d.h - (c.h + 60)) <= 4, 'a finger on its edge: taller by the swipe: ' + c.h + ' -> ' + d.h);
    await page.send('Emulation.setTouchEmulationEnabled', { enabled: false });
  }]);
  failed += await runTests(page, guarded(tests.map(([n, f]) => [tag + n, f])));
  await page.close();
}
console.log(failed ? 'FAILED: ' + failed : 'ALL DOCK CHECKS PASSED');
process.exit(failed ? 1 : 0);
