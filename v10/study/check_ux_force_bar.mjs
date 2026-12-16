// (12 Dec, ANA2: the checker's follow-ups on Analysis) the force bar and the labels on the model:
// FB1 at 1280 x 800 the bar keeps its two rows, each one line (it wrapped to three), inside the 3D and clear of the tool column and the view cube; at
//     1440 x 900 it is still centred over the 3D
// FB2 the edited pad's size label and its corner handles cover no other label (the wheels' forces, each foot's force, the hinge's moment): over several
//     scenarios, feet, pad sizes and places, at 1440 x 900, 1280 x 800 and on a phone; the size label covers no handle, no grip and none of the controls
//     over the 3D (the display buttons, the tool column, the view cube, the bar) either, and stays in the 3D. On a crowded phone, where no place covers
//     nothing, it is not drawn: the bar shows the same numbers (PAD length × width)
// FB3 SCENARIO shows no case id at all; (13 Dec) nothing around the scenarios but the one line on moving the forces: no sketch, no line of the halves
//     loaded, no unit (the line under the sketch, 12 Dec, went with it)
//   node v10/study/check_ux_force_bar.mjs <scratch-dashboard-url>
import assert from 'node:assert/strict';
import { args, launch, runTests, sleep } from './ux_cdp.mjs';

const { board } = args('check_ux_force_bar.mjs');          // (13 Dec: the board at its project path, /p/folding-board/)
const page = await launch();
const js = e => page.js(e), until = (e, what, ms = 30000) => page.until(e, what, ms);
async function size(width, height, mobile = false) {
  await page.send('Emulation.setDeviceMetricsOverride', { width, height, deviceScaleFactor: mobile ? 2 : 1, mobile });
  await page.send('Emulation.setTouchEmulationEnabled', mobile ? { enabled: true, maxTouchPoints: 1 } : { enabled: false });
}
async function analysis() {
  await page.goto('about:blank', 'true'); await page.goto(board + '#ws=analysis');
  if (await js(`(()=>{try{const n=sessionStorage.length;sessionStorage.clear();return n>0;}catch(e){return false;}})()`)) await page.reload();
  await js(`BoardViewer.setWs('analysis')`);
  if (await js(`innerWidth<700`)) await js(`document.querySelector('#ptabs [data-pm="3d"]')?.click()`);          // (a phone: the 3D in view)
  await until(`!!document.querySelector('#gz .lgrip') && !!window.BoardLoads && BoardLoads.state().case`, 'the forces on the model', 60000); await sleep(800);
}
const pick = id => js(`(()=>{const s=document.getElementById('load-case');s.value=${JSON.stringify(id)};s.dispatchEvent(new Event('change',{bubbles:true}));})()`);
// (13 Dec) the bar shows only once the foot moved: a real drag of its grip (the other way when its deck's end stops it)
async function openBar(i) {
  for (const [dx, dy] of [[30, 10], [-30, -10]]) {
    const at = await js(`(()=>{const c=document.querySelector('#gz .lgrip[data-i="${i}"]');if(!c)return null;const r=c.getBoundingClientRect(),p=[r.x+r.width/2,r.y+r.height/2],e=document.elementFromPoint(p[0],p[1]);return e&&e.closest&&e.closest('#gz .lfoot[data-foot="${i}"]')?p:null;})()`);
    assert.ok(at, 'foot ' + (i + 1) + ' can be taken');
    await page.mouse('mouseMoved', at[0], at[1]); await sleep(100);
    await page.mouse('mousePressed', at[0], at[1], { button: 'left', buttons: 1, clickCount: 1 });
    for (let k = 1; k <= 8; k++) { await page.mouse('mouseMoved', at[0] + dx * k / 8, at[1] + dy * k / 8, { button: 'left', buttons: 1 }); await sleep(30); }
    await page.mouse('mouseReleased', at[0] + dx, at[1] + dy, { button: 'left', buttons: 0, clickCount: 1 }); await sleep(400);
    if (await js(`!document.getElementById('le-bar').hidden`)) break;
  }
  await until(`!document.getElementById('le-bar').hidden`, 'the bar, once the foot moved', 10000); await sleep(600);
}
const BAR = `(()=>{const b=document.getElementById('le-bar').getBoundingClientRect(),v=document.getElementById('view').getBoundingClientRect(),vt=document.getElementById('vt').getBoundingClientRect(),vc=document.getElementById('vc').getBoundingClientRect();
  const rows=[...document.querySelectorAll('#le-bar .le-row')].map(r=>({h:Math.round(r.getBoundingClientRect().height),lines:new Set([...r.children].filter(e=>e.getClientRects().length).map(e=>Math.round(e.getBoundingClientRect().top+e.getBoundingClientRect().height/2))).size}));
  const hit=(a,c)=>a.left<c.right&&c.left<a.right&&a.top<c.bottom&&c.top<a.bottom;
  return {rows,inside:b.left>=v.left&&b.right<=v.right&&b.top>=v.top&&b.bottom<=v.bottom,tools:hit(b,vt),cube:hit(b,vc),mid:Math.abs((b.left+b.right)/2-(v.left+v.right)/2),w:Math.round(b.width),view:Math.round(v.width)};})()`;
// every overlap of the pad's size label and its corner handles with another label (and of the size label with a handle or a grip)
const OVERLAPS = `(()=>{const r=e=>e.getBoundingClientRect(),hit=(a,c)=>Math.max(0,Math.min(a.right,c.right)-Math.max(a.left,c.left))*Math.max(0,Math.min(a.bottom,c.bottom)-Math.max(a.top,c.top))>0.5;
  const size=document.querySelector('#gz .mlab.lsize'),labels=[...document.querySelectorAll('#gz .mlab:not(.lsize)')].map(e=>({t:e.textContent,b:r(e.querySelector('rect'))}));
  const handles=[...document.querySelectorAll('#gz .lchit')].map(e=>({t:'corner '+e.dataset.c,b:r(e)})),grips=[...document.querySelectorAll('#gz .lgrip')].map(e=>({t:'grip '+e.dataset.i,b:r(e)}));
  const ctl=['tools','vt','vc','le-bar'].map(id=>document.getElementById(id)).filter(e=>e&&!e.hidden&&e.getClientRects().length).map(e=>({t:'#'+e.id,b:r(e)}));          // (the controls over the 3D)
  const out=[];if(!size)return {size:false,out};const s=r(size.querySelector('rect')),v=document.getElementById('gz').getBoundingClientRect();
  for(const x of labels.concat(handles,grips,ctl))if(hit(s,x.b))out.push(size.textContent+' x '+x.t);
  // a handle covers a label when what it shows (its square) lies on it and is painted after it (a label drawn later is over the handle: it is not covered)
  const after=(a,b)=>!!(b.compareDocumentPosition(a)&Node.DOCUMENT_POSITION_FOLLOWING);
  for(const e of document.querySelectorAll('#gz .lcorner'))for(const l of document.querySelectorAll('#gz .mlab:not(.lsize)'))if(after(e,l)&&hit(r(e),r(l.querySelector('rect'))))out.push('corner '+e.dataset.c+' x '+l.textContent);
  return {size:true,out,inView:s.left>=v.left-1&&s.right<=v.right+1&&s.top>=v.top-1&&s.bottom<=v.bottom+1,labels:labels.map(l=>l.t)};})()`;

const failed = await runTests(page, [
  ['FB1 at 1280 x 800 the bar keeps two rows of one line, inside the 3D, clear of the tool column and the view cube; at 1440 x 900 still centred', async () => {
    try {
      for (const [w, h] of [[1280, 800], [1440, 900]]) {
        await size(w, h); await analysis(); await openBar(0);
        const b = await js(BAR);
        assert.ok(b.rows.length === 2 && b.rows.every(r => r.lines === 1 && r.h <= 36), w + ' x ' + h + ': two rows of one line each: ' + JSON.stringify(b));
        assert.ok(b.inside && !b.tools && !b.cube, w + ' x ' + h + ': inside the 3D, clear of the tools and the view cube: ' + JSON.stringify(b));
        if (w === 1440) assert.ok(b.mid < 2, 'at 1440 x 900 centred over the 3D: ' + JSON.stringify(b));
        await page.shot('force-bar-' + w);
        await page.key('Escape');
      }
    } finally { await size(1440, 900); }
  }],
  ['FB2 the pad\'s size label and its corner handles cover no other label (and the size label no handle, no grip, no control over the 3D), over scenarios, feet, pads and places, a phone too', async () => {
    const poses = [['LC1', 0, null], ['LC1', 1, null], ['LC1', 0, { l: 40, w: 40 }], ['LC1', 0, { l: 300, w: 200 }], ['LC1', 1, { l: 260, w: 180 }],
      ['LC1', 0, { dx: 150 }], ['LC1', 1, { dx: -150 }], ['LC3_rear', 0, null], ['LC3_rear', 0, { l: 200, w: 120, dx: -120 }], ['LC2', 0, { dz: 40 }], ['LC4_front', 1, null]];
    const bad = [];
    try {
      for (const [w, h, mobile] of [[1440, 900, false], [1280, 800, false], [390, 844, true]]) {
        await size(w, h, mobile); await analysis();
        for (const [cid, i, set] of mobile ? poses.filter(p => !p[2] || p[2].dx) : poses) {          // (a phone: each foot as it is and moved)
          if (!(await js(`BoardLoads.cases().includes(${JSON.stringify(cid)})`))) continue;
          await pick(cid); await until(`BoardLoads.state().case.id===${JSON.stringify(cid)}`, cid, 15000);
          await js(`BoardLoads.reset()`); await sleep(200);
          if (!(await js(`BoardLoads.state().feet[${i}]?.shown`))) continue;
          if (set) { const f = (await js(`BoardLoads.state()`)).feet[i]; await js(`BoardLoads.set(${i},${JSON.stringify({ ...(set.l ? { l: set.l, w: set.w } : {}), ...(set.dx ? { x: f.x + set.dx } : {}), ...(set.dz ? { z: f.z + set.dz } : {}) })})`); }
          await js(`BoardLoads.select(${i})`);
          const f = (await js(`BoardLoads.state()`)).feet[i], txt = Math.round(f.l) + ' × ' + Math.round(f.w) + ' mm';
          // (on a crowded phone there may be no place for the size that covers nothing: it is then not drawn, the bar shows the same numbers)
          await until(`(BoardViewer.redraw(),document.querySelector('#gz .lfoot.on[data-foot="${i}"] .lcorner') && (${mobile} || document.querySelector('#gz .mlab.lsize text')?.textContent===${JSON.stringify(txt)}))`, cid + ' foot ' + (i + 1) + ': its corners and size drawn', 90000);
          if (mobile) await until(`(BoardViewer.redraw(),!BoardViewer.flying())`, 'the view still', 30000);
          const o = await js(OVERLAPS);          // (that frame: the view's pan for the bar, asked for with the selection, came first in it)
          if (mobile && !o.size && !(await js(`BoardLoads.state().moved`))) assert.equal(await js(`document.getElementById('le-bar').hidden`), true, cid + ' foot ' + (i + 1) + ': nothing moved: no bar (13 Dec), no size to read');
          else if (mobile && !o.size) assert.deepEqual(await js(`[+document.querySelector('#le-bar [data-le="l"]').value,+document.querySelector('#le-bar [data-le="w"]').value]`), [Math.round(f.l * 10) / 10, Math.round(f.w * 10) / 10], cid + ' foot ' + (i + 1) + ': no room for its size on the model: the bar shows it');
          else assert.ok(o.size, cid + ' foot ' + (i + 1) + ': its size is shown');
          if (o.out.length || (o.size && !o.inView)) bad.push(w + ' ' + cid + ' foot ' + (i + 1) + (set ? ' ' + JSON.stringify(set) : '') + ': ' + (o.out.join('; ') || 'the size outside the 3D'));
          await js(`BoardLoads.exit()`); await until(`(BoardViewer.redraw(),!document.querySelector('#gz .lfoot.on'))`, 'the foot let go', 90000);
        }
        await page.shot('force-bar-labels-' + w);
      }
    } finally { await js(`BoardLoads.reset()`).catch(() => {}); await size(1440, 900); }
    assert.deepEqual(bad, [], 'nothing covered');
  }],
  // (13 Dec) SCENARIO is the list of scenarios and one line on moving the forces: no sketch, no halves line, no unit
  ['FB3 SCENARIO shows no case id and nothing around the scenarios but the line on moving the forces (no sketch, no halves line, no unit)', async () => {
    await analysis();
    for (const cid of ['LC1', 'LC3_rear', 'LC3_front']) {
      if (!(await js(`BoardLoads.cases().includes(${JSON.stringify(cid)})`))) continue;
      await pick(cid); await until(`BoardLoads.state().case.id===${JSON.stringify(cid)}`, cid, 15000);
      const t = await js(`(()=>{const s=document.querySelector('#ws-loads .an-sec');return {sec:s.innerText,kids:[...s.children].filter(e=>e.getClientRects().length).map(e=>e.id||e.tagName)};})()`);
      assert.doesNotMatch(t.sec, /\bLC\d/, cid + ': no case id in SCENARIO: ' + JSON.stringify(t.sec));
      assert.deepEqual(t.kids, ['an-h-scenario', 'load-case', 'load-hint'], cid + ': the scenarios and the one line, nothing more: ' + JSON.stringify(t.kids));
    }
    await page.shot('force-bar-scenario');
  }],
]);
await page.close();
process.exit(failed ? 1 : 0);
