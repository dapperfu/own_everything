// (12 Dec, ANA2: the checker's follow-ups on Analysis) the forces moved with a finger, on a phone and a tablet:
// TF1 a phone (390 x 844, touch): a long finger drag from a force's grip moves its foot all the way, and one from a pad's corner sizes the pad all the way;
//     nothing cancels the drag on the way (it stopped after a few moves: the page took the finger for a pan, pointercancel)
// TF2 a tablet (820 x 1180, touch): the same (there it did not move at all)
// TF3 (13 Dec) a tap (a click on a desktop) on a grip takes the foot and shows no
//     bar; a finger (mouse) drag of it shows the bar inside the 3D, at its bottom on a phone, RUN THIS CASE ready (the bar never shows it off, so the line
//     that said why it was off is gone); back to the case's own loads, the bar goes
// Real touch input (Input.dispatchTouchEvent) for what is under test. Pictures (UI_SCREENSHOTS): the phone and the tablet after the drags, the bar.
//   node v10/study/check_ux_touch_forces.mjs <scratch-dashboard-url>
import assert from 'node:assert/strict';
import { CMD, args, launch, runTests, sleep } from './ux_cdp.mjs';

const { board } = args('check_ux_touch_forces.mjs');          // (13 Dec: the board at its project path, /p/folding-board/)
const page = await launch();
const js = e => page.js(e), until = (e, what, ms = 30000) => page.until(e, what, ms);
const touch = (type, pts) => page.send('Input.dispatchTouchEvent', { type, touchPoints: pts });
async function tap(at) { await touch('touchStart', [{ x: at[0], y: at[1] }]); await sleep(60); await touch('touchEnd', []); await sleep(500); }
async function fdrag(at, dx, dy, n = 30) {                           // a real finger: down, moved in n steps, up; what cancelled it on the way
  await js(`window.__tf=[];window.__tfl=window.__tfl||(addEventListener('pointercancel',e=>window.__tf.push('pointercancel'),true),1)`);
  await touch('touchStart', [{ x: at[0], y: at[1] }]); await sleep(80);
  for (let k = 1; k <= n; k++) { await touch('touchMove', [{ x: at[0] + dx * k / n, y: at[1] + dy * k / n }]); await sleep(35); }
  await touch('touchEnd', []); await sleep(600);
  return js('window.__tf');
}
async function device(width, height, mobile) {
  await page.send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: mobile ? 2 : 1, mobile });
  await page.send('Emulation.setTouchEmulationEnabled', mobile ? { enabled: true, maxTouchPoints: 1 } : { enabled: false });
}
async function analysis() {                                           // a fresh board page in Analysis, the 3D in view, nothing moved
  await page.goto('about:blank', 'true'); await page.goto(board + '#ws=analysis');
  if (await js(`(()=>{try{const n=sessionStorage.length;sessionStorage.clear();return n>0;}catch(e){return false;}})()`)) await page.reload();
  await js(`BoardViewer.setWs('analysis')`);
  await js(`document.querySelector('#ptabs [data-pm="3d"]')?.click()`); await sleep(800);
  await until(`!!document.querySelector('#gz .lgrip[data-i="0"]') && document.querySelector('#gz .lgrip[data-i="0"]').getBoundingClientRect().width>0 && BoardLoads.state().case`, 'the forces on the model', 60000); await sleep(800);
}
const L = () => js(`(({YT,deck_hw})=>({YT,hw:deck_hw}))(window.BOARD.review.loads)`);
const CANVAS = `(()=>{const r=BoardViewer.canvas.getBoundingClientRect();return {x:r.x,y:r.y};})()`;          // (toScreen's pixels start at the canvas' corner)
// the view drawn again since now (a frame of the software renderer can take seconds on a loaded Mac): where the grips and corners are is then current
async function drawn() {
  await js(`(()=>{if(!window.__tfh){window.__tfh=1;window.__tfn=0;BoardViewer.onFrame(()=>{window.__tfn++;});}window.__tf0=window.__tfn;})()`);
  await until(`(BoardViewer.redraw(),window.__tfn>=window.__tf0+2)`, 'the view drawn again', 90000);          // (redraw only asks for a frame)
}
// the point on the decks' top plane under a screen point (as the page reads a drag: its deck point), by Newton steps on BoardViewer.toScreen; then the
// screen point of that deck point moved by [dx, dz] mm: a drag between the two moves the foot (or a corner) by exactly that much
const AIM = (p, dx, dz, from) => `(()=>{const Y=window.BOARD.review.loads.YT,S=q=>BoardViewer.toScreen(q),P=${JSON.stringify(p)};let x=${from[0]},z=${from[1]};
  for(let n=0;n<40;n++){const s=S([x,Y,z]),a=S([x+1,Y,z]),b=S([x,Y,z+1]),j=[a[0]-s[0],b[0]-s[0],a[1]-s[1],b[1]-s[1]],r=[P[0]-s[0],P[1]-s[1]],d=j[0]*j[3]-j[1]*j[2];
    if(Math.abs(d)<1e-12)break;const u=(r[0]*j[3]-r[1]*j[1])/d,v=(j[0]*r[1]-j[2]*r[0])/d;x+=u;z+=v;if(Math.hypot(u,v)<1e-4)break;}
  return S([x+${dx},Y,z+${dz}]);})()`;
const state = () => js(`BoardLoads.state()`);
const ON_TOP = sel => `(()=>{const e=document.querySelector(${JSON.stringify(sel)});if(!e)return null;const r=e.getBoundingClientRect();const p=[r.x+r.width/2,r.y+r.height/2];const t=document.elementFromPoint(p[0],p[1]);return t&&(t===e||t.closest&&t.closest('[data-g]')&&t.closest('[data-g]').getAttribute('data-i')===e.getAttribute('data-i')&&t.closest('[data-g]').getAttribute('data-g')===e.getAttribute('data-g'))?p:null;})()`;
async function longDrags(name) {
  await analysis();
  const g = await js(ON_TOP('#gz .lgrip[data-i="0"]')); assert.ok(g, name + ': foot 1\'s grip on top');
  await tap(g); await until(`BoardLoads.state().on`, name + ': a tap on the grip takes the foot', 10000); await drawn();
  // (13 Dec) the bar shows once the foot moved: a short drag first, so the bar is up
  // and the view has made room for it (the foot clear of the bar) before the long drags are aimed
  const gs = await js(ON_TOP('#gz .lgrip[data-i="0"]')); assert.ok(gs, name + ': the grip, the foot taken');
  const fs = (await state()).feet[0], rs = await js(CANVAS), bs = await js(AIM([gs[0] - rs.x, gs[1] - rs.y], 40, 0, [fs.x, fs.z]));          // (40 mm along the board, more than a click's few pixels: across, its pad would near the deck's side)
  await fdrag(gs, bs[0] + rs.x - gs[0], bs[1] + rs.y - gs[1], 8); await until(`!document.getElementById('le-bar').hidden`, name + ': moved a little: the bar', 10000); await drawn(); await drawn();
  const { hw } = await L(), f0 = (await state()).feet[0];
  const g1 = await js(ON_TOP('#gz .lgrip[data-i="0"]')); assert.ok(g1, name + ': the grip, the foot taken');
  const r0 = await js(CANVAS), b =await js(AIM([g1[0] - r0.x, g1[1] - r0.y], -150, 0, [f0.x, f0.z]));
  assert.ok(b && b.every(Number.isFinite), name + ': where to drag the grip: ' + JSON.stringify(b));
  const cancel1 = await fdrag(g1, b[0] + r0.x - g1[0], b[1] + r0.y - g1[1]);
  const f1 = (await state()).feet[0];
  assert.deepEqual(cancel1, [], name + ': nothing cancelled the drag');
  assert.ok(Math.abs(f1.x - (f0.x - 150)) < 6 && Math.abs(f1.z - f0.z) < 6 && f1.l === f0.l && f1.w === f0.w, name + ': a finger moved the foot all the way, 150 mm: ' + JSON.stringify([f0.x, f1.x, f0.z, f1.z]));
  await drawn();
  // a corner on top (not under the bar), dragged 40 mm across: the pad's width changes by 80 mm (its corner's side), all the way
  const corners = await js(`[0,1,2,3].map(k=>{const e=document.querySelector('#gz .lcorner[data-i="0"][data-c="'+k+'"]');if(!e)return null;const r=e.getBoundingClientRect(),p=[r.x+r.width/2,r.y+r.height/2],t=document.elementFromPoint(p[0],p[1]);
    const h=t&&t.closest&&t.closest('[data-g="c"]');return h&&h.getAttribute('data-i')==='0'&&h.getAttribute('data-c')===String(k)?[k,p]:null;}).filter(Boolean)`);
  assert.ok(corners.length, name + ': a corner of its pad to take');
  const [k, c0] = corners[0], s0 = (await state()).feet[0], sz = [-1, -1, 1, 1][k];
  const dz = sz > 0 ? 40 : -40, want = Math.min(2 * hw, s0.w + 80) - s0.w;          // (never wider than the deck)
  const r1 = await js(CANVAS), p1 =await js(AIM([c0[0] - r1.x, c0[1] - r1.y], 0, dz, [s0.x + [-1, 1, 1, -1][k] * s0.l / 2, s0.z + sz * s0.w / 2]));
  assert.ok(p1 && p1.every(Number.isFinite), name + ': where to drag the corner: ' + JSON.stringify(p1));
  const cancel2 = await fdrag(c0, p1[0] + r1.x - c0[0], p1[1] + r1.y - c0[1]);
  const s1 = (await state()).feet[0];
  assert.deepEqual(cancel2, [], name + ': nothing cancelled the corner\'s drag');
  assert.ok(Math.abs((s1.w - s0.w) - want) < 8 && Math.abs(s1.l - s0.l) < 8 && Math.abs(s1.x - s0.x) < 1e-6 && Math.abs(s1.z - s0.z) < 1e-6, name + ': a finger sized the pad all the way (' + want + ' mm wider), the foot stays: ' + JSON.stringify([s0, s1]));
  await page.shot('touch-forces-' + name);
}
const failed = await runTests(page, [
  ['TF1 a phone: a long finger drag moves a foot all the way, a long one from a corner sizes its pad all the way; nothing cancels them', async () => {
    try { await device(390, 844, true); await longDrags('phone'); } finally { await device(1440, 900, false); }
  }],
  ['TF2 a tablet: the same', async () => {
    try { await device(820, 1180, true); await longDrags('tablet'); } finally { await device(1440, 900, false); }
  }],
  // (13 Dec) the bar never shows with nothing to
  // run, so it has no off RUN THIS CASE to explain (its reason line went with it): a tap or a click takes the foot and shows no bar; a drag shows it
  ['TF3 a tap (a click) on a grip takes the foot and shows no bar; a finger (mouse) drag of it shows the bar inside the 3D, RUN THIS CASE ready; back to the case\'s own loads it goes', async () => {
    for (const [name, w, h, mobile] of [['phone', 390, 844, true], ['desktop', 1440, 900, false]]) {
      try {
        await device(w, h, mobile); await analysis();
        const g = await js(ON_TOP('#gz .lgrip[data-i="0"]')); assert.ok(g, name + ': the grip');
        if (mobile) await tap(g); else await page.click(g[0], g[1]);
        await until(`BoardLoads.state().on`, name + ': the foot taken', 10000); await sleep(700);
        assert.equal(await js(`document.getElementById('le-bar').hidden`), true, name + ': nothing moved: no bar');
        await drawn();
        const g1 = await js(ON_TOP('#gz .lgrip[data-i="0"]')); assert.ok(g1, name + ': the grip, the foot taken');
        if (mobile) await fdrag(g1, 36, 8, 12);
        else {
          await page.mouse('mouseMoved', g1[0], g1[1]); await page.mouse('mousePressed', g1[0], g1[1], { button: 'left', buttons: 1, clickCount: 1 });
          for (let k = 1; k <= 10; k++) { await page.mouse('mouseMoved', g1[0] + 3.6 * k, g1[1] + 0.8 * k, { button: 'left', buttons: 1 }); await sleep(35); }
          await page.mouse('mouseReleased', g1[0] + 36, g1[1] + 8, { button: 'left', buttons: 0, clickCount: 1 }); await sleep(500);
        }
        await until(`!document.getElementById('le-bar').hidden`, name + ': moved: the bar', 10000); await sleep(700);
        const o = await js(`(()=>{const b=document.getElementById('le-bar').getBoundingClientRect(),v=document.getElementById('view').getBoundingClientRect(),r=document.getElementById('le-run'),q=r.getBoundingClientRect();
          return {inside:b.left>=v.left-1&&b.right<=v.right+1&&b.top>=v.top-1&&b.bottom<=v.bottom+1,low:b.top>(v.top+v.bottom)/2,run:q.width>0&&!r.disabled&&!r.hasAttribute('aria-disabled'),why:!!document.getElementById('le-why')};})()`);
        assert.ok(o.inside && o.run && !o.why, name + ': the bar inside the 3D, RUN THIS CASE ready, no reason line: ' + JSON.stringify(o));
        if (mobile) assert.ok(o.low, name + ': at the bottom of the 3D on a phone');
        await page.shot('touch-forces-bar-' + name);
        await js(`BoardLoads.reset()`); await until(`document.getElementById('le-bar').hidden`, name + ': the case\'s own loads: the bar goes', 5000);
        await page.key('Escape');
      } finally { await device(1440, 900, false); }
    }
  }],
]);
await page.close();
process.exit(failed ? 1 : 0);
