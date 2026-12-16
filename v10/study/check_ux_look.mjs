// UX cluster 2 (the UX audit of 9 Dec): the selection looks strong and the same in every workspace, in 3D and in every list.
//   node v10/study/check_ux_look.mjs <scratch-dashboard-url> [project-id: the kart fixture]
// Pixels are read with gl.readPixels in a BoardViewer.onFrame hook. Run it against a scratch dashboard, never :8765. Every test also asserts zero page exceptions.
import assert from 'node:assert/strict';
import { FIXTURES, args, installReader, launch, readPixels, rgbDistance, runTests, sleep, viewer } from './ux_cdp.mjs';

const { base, project } = args('check_ux_look.mjs');
const page = await launch();
const { js } = page;
const url = base + '/p/' + project + '/';
const away = async () => { await page.mouse('mouseMoved', 3, 3); await sleep(200); };          // the pointer off the canvas: nothing hovered
// parts whose own surface point (BoardViewer.anchor) is in view, not covered and not on a line shared with a neighbour: [id, [x, y]] in canvas pixels
// (one pick pass for all the points: R8, five raycasts per part passed the 60 s evaluate limit under load)
const anchored = () => js(`(()=>{const c=BoardViewer.canvas,r=c.getBoundingClientRect(),D=[[0,0],[2,0],[-2,0],[0,2],[0,-2]];
  const list=BoardViewer.parts.map(p=>{const a=BoardViewer.anchor(p.id);return [p.id,a?BoardViewer.toScreen(a):null];})
    .filter(([id,q])=>q && q[0]>4 && q[1]>4 && q[0]<c.clientWidth-4 && q[1]<c.clientHeight-4 && document.elementFromPoint(r.left+q[0],r.top+q[1])===c);
  const ids=${viewer.pickIds}(list.flatMap(([,q])=>D.map(d=>[q[0]+d[0],q[1]+d[1]])));
  return list.filter(([id],k)=>D.every((_,j)=>ids[k*D.length+j]===id));})()`);
async function pixel(q) { const r = await readPixels(page, { x: q[0], y: q[1], w: 1, h: 1 }); return r.at(r.x0, r.y0); }
async function anchorChange(id, q) {
  await js(`BoardViewer.choose([])`); const before = await pixel(q);
  await js(`BoardViewer.choose([${JSON.stringify(id)}])`); const after = await pixel(q);
  await js(`BoardViewer.choose([])`);
  return { id, before, after, d: Math.round(rgbDistance(before, after)) };
}
async function strongEverywhere(label, n = 4) {
  await away(); await installReader(page);
  const list = (await anchored()).slice(0, n);
  assert.ok(list.length, label + ': a part in view');
  const out = [];
  for (const [id, q] of list) out.push(await anchorChange(id, q));
  console.log('  ' + label + ': ' + out.map(o => o.id + ' ' + o.d).join(', '));
  for (const o of out) assert.ok(o.d >= 60, label + ': ' + o.id + ' changes ' + o.d + ' (' + o.before + ' -> ' + o.after + ')');
  return list;
}
const hexRGB = h => [1, 3, 5].map(i => parseInt(h.trim().slice(i, i + 2), 16));
// A part's visible area on the canvas: a 15 x 15 grid over its screen box, the points where a click picks it (one pick pass), its own surface point when it is the
// front-most part there, and the box: {pts, anchor, box}
const partPoints = (id, W, H) => js(`(()=>{const id=${JSON.stringify(id)},b=BoardViewer.box([id]),q=[];for(let i=0;i<8;i++){const s=BoardViewer.toScreen([(i&1?b.hi:b.lo)[0],(i&2?b.hi:b.lo)[1],(i&4?b.hi:b.lo)[2]]);if(s)q.push(s);}
  const x0=Math.max(1,Math.min(...q.map(s=>s[0]))),x1=Math.min(${W}-2,Math.max(...q.map(s=>s[0]))),y0=Math.max(1,Math.min(...q.map(s=>s[1]))),y1=Math.min(${H}-2,Math.max(...q.map(s=>s[1])));
  const grid=[];for(let i=0;i<=14;i++)for(let j=0;j<=14;j++)grid.push([Math.round(x0+(x1-x0)*i/14),Math.round(y0+(y1-y0)*j/14)]);
  const a=BoardViewer.anchor(id),s=a&&BoardViewer.toScreen(a),ids=${viewer.pickIds}(s?grid.concat([s]):grid);
  const c=BoardViewer.canvas,cr=c.getBoundingClientRect(),open=p=>document.elementFromPoint(cr.left+p[0],cr.top+p[1])===c;          // (11 Dec: only where nothing covers the canvas: a task's marker over a part takes the pointer there)
  return {pts:grid.filter((g,k)=>ids[k]===id&&open(g)),anchor:s&&ids[grid.length]===id&&open(s)?[Math.round(s[0]),Math.round(s[1])]:null,box:[x0,y0,x1,y1]};})()`);
// A part hovered by the real pointer, then left, then selected: the median change over its visible area against neither ({hover, left, selected, n}); null
// when fewer than 5 points of it show. Only the part's screen box is read (a full canvas per read made a sweep of every part slow).
async function hoverChange(id) {
  const W = await js('BoardViewer.canvas.clientWidth'), H = await js('BoardViewer.canvas.clientHeight');
  await away(); const g = await partPoints(id, W, H);
  if (g.pts.length < 5) return null;
  const [x0, y0, x1, y1] = g.box, rect = { x: Math.max(0, x0 - 2), y: Math.max(0, y0 - 2), w: Math.min(W, x1 + 3) - Math.max(0, x0 - 2), h: Math.min(H, y1 + 3) - Math.max(0, y0 - 2) };
  const at = g.anchor || g.pts[g.pts.length >> 1], c = await js(`(()=>{const r=BoardViewer.canvas.getBoundingClientRect();return [r.left,r.top];})()`);
  await js('BoardViewer.choose([])'); const base0 = await readPixels(page, rect);
  await page.mouse('mouseMoved', c[0] + at[0] - 2, c[1] + at[1]); await page.mouse('mouseMoved', c[0] + at[0], c[1] + at[1]);
  await page.until(`BoardViewer.state.hover && BoardViewer.state.hover.id===${JSON.stringify(id)}`, 'the pointer hovering ' + id, 5000);
  const hover = await readPixels(page, rect);
  await away(); await page.until('!BoardViewer.state.hover', 'nothing hovered', 5000);
  const left = await readPixels(page, rect);
  await js(`BoardViewer.choose([${JSON.stringify(id)}])`); const sel = await readPixels(page, rect); await js('BoardViewer.choose([])');
  const d = img => g.pts.map(([x, y]) => rgbDistance(base0.at(x, y), img.at(x, y))).sort((a, b) => a - b), med = img => { const v = d(img); return Math.round(v[v.length >> 1]); };
  return { id, n: g.pts.length, hover: med(hover), left: Math.round(Math.max(...d(left))), selected: med(sel) };
}
// A part's change over its whole visible area (sample points where it is the front-most part), its own surface point, and how much of the rest of the
// canvas changed (outside its screen box and the outline's 2 px): {median, p10, anchor, n, elsewhere (fraction of pixels changed by more than 30)}
async function areaChange(id) {
  const W = await js('BoardViewer.canvas.clientWidth'), H = await js('BoardViewer.canvas.clientHeight');
  const g = await partPoints(id, W, H);
  const rect = { x: 0, y: 0, w: W, h: H };
  await js('BoardViewer.choose([])'); const before = await readPixels(page, rect);
  await js(`BoardViewer.choose([${JSON.stringify(id)}])`); const after = await readPixels(page, rect);
  await js('BoardViewer.choose([])');
  const ch = (x, y) => rgbDistance(before.at(x, y), after.at(x, y)), d = g.pts.map(([x, y]) => ch(x, y)).sort((a, b) => a - b);
  let out = 0, all = 0; const [x0, y0, x1, y1] = g.box;
  for (let y = 0; y < H; y += 3) for (let x = 0; x < W; x += 3) { if (x > x0 - 6 && x < x1 + 6 && y > y0 - 6 && y < y1 + 6) continue; all++; if (ch(x, y) > 30) out++; }
  return { id, n: d.length, median: d.length ? Math.round(d[d.length >> 1]) : 0, p10: d.length ? Math.round(d[Math.floor(d.length / 10)]) : 0, anchor: g.anchor ? Math.round(ch(...g.anchor)) : null, elsewhere: all ? out / all : 0 };
}
const show = m => m.id + ' median ' + m.median + ' p10 ' + m.p10 + ' anchor ' + m.anchor + ' (' + m.n + ' points)';

const tests = [
  ['Design, Shaded: a selected part changes by at least 60 at its own surface point', async () => {
    await page.goto(url);
    assert.equal(await js('BoardViewer.disp()'), 'shaded');
    await strongEverywhere('Design', 6);
  }],
  ['the outline: a pixel 1-2 px outside the silhouette is --sel-edge', async () => {
    await away(); await installReader(page);
    const [id] = (await anchored()).find(([i]) => i === 'backrest') || (await anchored())[0];
    const edge = hexRGB(await js(`getComputedStyle(document.documentElement).getPropertyValue('--sel-edge')`));
    const rect = await js(`(()=>{const b=BoardViewer.box([${JSON.stringify(id)}]),pts=[];for(let i=0;i<8;i++){const q=BoardViewer.toScreen([(i&1?b.hi:b.lo)[0],(i&2?b.hi:b.lo)[1],(i&4?b.hi:b.lo)[2]]);if(q)pts.push(q);}
      const x0=Math.max(0,Math.min(...pts.map(q=>q[0]))-8),y0=Math.max(0,Math.min(...pts.map(q=>q[1]))-8),c=BoardViewer.canvas;return {x:x0,y:y0,w:Math.min(c.clientWidth,Math.max(...pts.map(q=>q[0]))+8)-x0,h:Math.min(c.clientHeight,Math.max(...pts.map(q=>q[1]))+8)-y0};})()`);
    await js(`BoardViewer.choose([])`); const shown = await readPixels(page, rect);
    await js(`BoardViewer.hide([${JSON.stringify(id)}])`); const gone = await readPixels(page, rect);
    await js(`BoardViewer.showAll()`); await js(`BoardViewer.choose([${JSON.stringify(id)}])`); const chosen = await readPixels(page, rect);
    const { x0, y0, w, h } = shown, inS = new Uint8Array(w * h);
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) if (rgbDistance(shown.at(x0 + x, y0 + y), gone.at(x0 + x, y0 + y)) > 10) inS[y * w + x] = 1;
    let ring = 0, match = 0;
    for (let y = 0; y < h; y++) for (let x = 0; x < w; x++) {
      if (inS[y * w + x]) continue;
      let near = false;
      for (let dy = -2; dy <= 2 && !near; dy++) for (let dx = -2; dx <= 2; dx++) { const u = x + dx, v = y + dy; if (u >= 0 && v >= 0 && u < w && v < h && inS[v * w + u]) { near = true; break; } }
      if (!near) continue;
      ring++; const c = chosen.at(x0 + x, y0 + y);
      if (c.every((v, i) => Math.abs(v - edge[i]) <= 12)) match++;
    }
    console.log('  ' + id + ': ' + match + ' of ' + ring + ' ring pixels are --sel-edge ' + edge);
    assert.ok(ring > 0 && match >= 1, 'the ring has --sel-edge pixels: ' + match + '/' + ring);
    await js(`BoardViewer.choose([])`);
  }],
  ['hover is weaker than selection', async () => {
    await away(); await installReader(page);
    const list = await anchored(); assert.ok(list.length, 'a part with its own surface point in view');
    const [id, q] = list[0];
    const base0 = await pixel(q);
    const c = await js(`(()=>{const r=BoardViewer.canvas.getBoundingClientRect();return [r.left,r.top];})()`);
    await page.mouse('mouseMoved', c[0] + q[0] - 2, c[1] + q[1]); await page.mouse('mouseMoved', c[0] + q[0], c[1] + q[1]); await sleep(400);
    const hover = await pixel(q);
    await away(); await js(`BoardViewer.choose([${JSON.stringify(id)}])`); const sel = await pixel(q); await js(`BoardViewer.choose([])`);
    const dh = rgbDistance(base0, hover), ds = rgbDistance(base0, sel);
    console.log('  ' + id + ': hover ' + Math.round(dh) + ', selected ' + Math.round(ds));
    assert.ok(dh > 0 && dh < ds, 'hover ' + dh + ' < selected ' + ds);
  }],
  ['Assembly and Manufacturing: the same strong selection', async () => {
    await js(`BoardViewer.setWs('assembly')`);
    await page.until(`BoardViewer.ws()==='assembly' && !document.getElementById('ws-assembly').classList.contains('waiting')`, 'the assembly guide', 90000); await sleep(1500);
    await strongEverywhere('Assembly', 2);
    await js(`BoardViewer.setWs('manufacturing')`);
    await page.until(`document.querySelectorAll('#print-parts button[data-members]').length>0`, 'the manufacturing list', 60000); await sleep(1500);
    await strongEverywhere('Manufacturing', 3);
    await js(`BoardViewer.setWs('design')`); await sleep(500);
  }],
  ['the selected tree row, BOM row, Manufacturing item and Assembly list line share one background', async () => {          // (14 Dec: no Drawings workspace)
    await page.goto(url);
    await js(`BoardViewer.choose(['backrest'])`); await sleep(300);
    const bg = sel => js(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});return e?getComputedStyle(e).backgroundColor:null;})()`);
    const tree = await bg('#tl .tr.is-selected');
    await js(`BoardViewer.setWs('manufacturing')`);          // (12 Dec: the BOM is merged into Manufacturing: its row is All components' row)
    await page.until(`document.querySelector('#method-tab-all')`, 'the methods', 60000); await js(`document.getElementById('manufacturing-panel').dataset.method==='all' || document.querySelector('#method-tab-all').click()`);
    await page.until(`document.querySelector('#print-parts table.mfg-table[aria-label="All components"] button.is-selected')`, 'the selected BOM row', 90000); const bom = await bg('#print-parts button.is-selected');
    await page.until(`document.querySelector('#print-parts button.is-selected')`, 'the selected manufacturing item', 60000);
    const make = await bg('#print-parts button.is-selected');
    await js(`BoardViewer.setWs('assembly')`);
    await page.until(`BoardViewer.ws()==='assembly' && document.querySelector('#as-extra .as-parts li[data-members]')`, 'the assembly parts list', 90000);
    const item = await js(`(()=>{const li=document.querySelector('#as-extra .as-parts li[data-members]');li.closest('details').open=true;li.scrollIntoView({block:'center'});const r=li.getBoundingClientRect();return [r.x+20,r.y+r.height/2,JSON.parse(li.dataset.members)];})()`);
    await page.click(item[0], item[1]);
    assert.deepEqual(await js('BoardViewer.selection()'), item[2], 'the assembly list line selects its parts');
    const asm = await bg('#as-extra .as-parts li.is-selected');
    console.log('  ' + [tree, bom, make, asm].join(' | '));
    assert.ok(tree && tree !== 'rgba(0, 0, 0, 0)', 'the tree row has a fill: ' + tree);
    assert.deepEqual([bom, make, asm], [tree, tree, tree]);
    await js(`BoardViewer.setWs('design')`); await sleep(400);
  }],
  ['Manufacturing: selecting a printed part tints it and changes nothing else (no other part turns into a ghost)', async () => {
    await page.goto(url); await away();
    await js(`BoardViewer.setWs('manufacturing')`);
    // (12 Dec: the BOM merged into Manufacturing: All components lists the bought parts too; the part chosen is still a printed one, else a made one)
    const made = `[...document.querySelectorAll('#print-parts tr.mfg-row')].find(r=>r.dataset.pgKind==='printed' && r.querySelector('button[data-members]'))||[...document.querySelectorAll('#print-parts tr.mfg-row.is-lit')].find(r=>r.querySelector('button[data-members]'))`;
    await page.until(`document.querySelectorAll('#print-parts button[data-members]').length>1 && (${made})`, 'the manufacturing list', 60000); await sleep(1500);
    await installReader(page);
    const id = await js(`JSON.parse((${made}).querySelector('button[data-members]').dataset.members)[0]`), m = await areaChange(id);
    console.log('  ' + show(m) + ', elsewhere ' + (100 * m.elsewhere).toFixed(2) + ' %');
    assert.ok(m.median >= 60, 'the printed part reads selected: ' + show(m));
    assert.ok(m.elsewhere < 0.005, 'the rest of the view stays as it was: ' + (100 * m.elsewhere).toFixed(2) + ' % of it changed');
    await js(`BoardViewer.setWs('design')`); await sleep(400);
  }],
  ['a reference object drawn over a part never washes out its selection (camera mount, clip, tray)', async () => {
    const out = [];
    for (const [fx, ids] of [['camera', ['camera-plate', 'index-plunger', 'clamp-lower']], ['clip', ['clip-body', 'thrust-washer']], ['tray', ['wide-rl']]]) {
      await page.goto(base + '/p/' + FIXTURES[fx] + '/'); await away(); await installReader(page);
      assert.ok(await js(`BoardViewer.parts.some(p=>p.role==='reference' && !BoardViewer.hidden().includes(p.id))`), fx + ': reference objects in view');
      for (const id of ids) {
        const m = await areaChange(id); out.push(fx + ' ' + show(m));
        assert.ok(m.n >= 5 && m.median >= 60 && (m.anchor == null || m.anchor >= 60), fx + ': ' + show(m));
      }
    }
    console.log('  ' + out.join('\n  '));
  }],
  ['Transparent display: a selected part reads over the other see-through layers (kart)', async () => {
    await page.goto(url); await away();
    await js(`BoardViewer.setDisp('see')`); await sleep(400); await installReader(page);
    assert.equal(await js('BoardViewer.disp()'), 'see');
    const out = [];
    for (const id of ['kingpin-bolt', 'wheel-disc-fr-out', 'backrest']) {
      const m = await areaChange(id); out.push(show(m));
      assert.ok(m.n >= 5 && m.median >= 60 && (m.anchor == null || m.anchor >= 60), 'Transparent: ' + show(m));
    }
    console.log('  ' + out.join('\n  '));
    await js(`BoardViewer.setDisp('shaded')`);
  }],
  // (10 Dec, round 2) a hovered see-through part stayed at its faint 22 % (the backrest changed by 11 of 255 under the pointer, 75 before 10 Dec).
  // (10 Dec, round 3) every part a click can pick in the view, the deep ones too: the see-through layers drawn after a hovered part washed it out (the kingpin
  // bolt changed by 5, bridge-riser-right by 9, seat-board by 12), and the test read only two front parts.
  ['Transparent display: every part under the pointer pre-highlights clearly, less than a selected one, and leaving it restores the view (kart)', async () => {
    await page.goto(url); await away();
    await js(`BoardViewer.setDisp('see')`); await sleep(400); await installReader(page);
    const must = ['kingpin-bolt', 'bridge-riser-right', 'backrest', 'wheel-disc-fr-out'], ids = [...new Set(must.concat(Object.keys(await js(viewer.parts))))], out = [];
    for (const id of ids) { const m = await hoverChange(id); if (m) out.push(m); else assert.ok(!must.includes(id), id + ': fewer than 5 points of it show'); }
    console.log('  ' + out.length + ' parts (hover / selected): ' + out.map(m => m.id + ' ' + m.hover + '/' + m.selected).join(', '));
    assert.ok(out.length >= 15, 'the parts a click picks in the view: ' + out.length);
    const bad = out.filter(m => !(m.hover >= 30 && m.hover < m.selected && m.left === 0));
    assert.deepEqual(bad.map(m => m.id + ': hover ' + m.hover + ', selected ' + m.selected + ', after leaving ' + m.left + ' (' + m.n + ' points)'), [], 'Transparent: each hovered part changes by at least 30 and less than selected, and leaving it changes nothing');
    await js(`BoardViewer.setDisp('shaded')`);
  }],
  // (10 Dec, round 2) the timeline's track select was white with near-white text in the dark theme. (UX pass B) The tracks are now one segmented
  // control (Project, Component, Features) and the component select shows on the Component and Features tracks: each visible control must read.
  ['dark theme: the timeline\'s track control and its component select read (each text against its own background)', async () => {
    await page.goto(url);
    await js(`BoardViewer.setTheme('dark')`);
    await page.until(`!!window.BoardViewer?.ready && !!document.getElementById('feature-launch')`, 'the page', 30000);          // (11 Dec: the timeline is closed on load; its button opens it)
    if (!(await js(`!!document.querySelector('#feature-dock:not([hidden]) .tl-tracks')`))) { const b = await page.box('#feature-launch'); await page.click(b.x, b.y); }
    await page.until(`document.querySelector('.tl-tracks button[aria-pressed=true]')`, 'the timeline\'s track control', 30000);
    await js(`document.querySelector('.tl-tracks [data-track=features]')?.click()`);
    await page.until(`[...document.querySelectorAll('.tl-options select')].some(s=>!s.hidden && s.options.length)`, 'the component select', 30000);
    const shown = await js(`(()=>{const page=getComputedStyle(document.body).backgroundColor;return [...document.querySelectorAll('.tl-tracks button, .tl-options select')].filter(e=>!e.hidden && e.getBoundingClientRect().width>0).map(e=>{const cs=getComputedStyle(e);
      return {text:e.tagName==='SELECT'?e.selectedOptions[0]?.textContent:e.textContent,color:cs.color,background:cs.backgroundColor,page};});})()`);
    const rgb = s => s.match(/[\d.]+/g).map(Number), lum = s => { const [r, g, b] = rgb(s).slice(0, 3).map(v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; }); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
    assert.ok(shown.length >= 4 && shown.every(c => c.text), 'three tracks and a component select, each with its text: ' + JSON.stringify(shown.map(c => c.text)));
    for (const c of shown) {
      const bg = (rgb(c.background)[3] ?? 1) === 0 ? c.page : c.background, l1 = lum(c.color), l2 = lum(bg), ratio = (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
      console.log('  "' + c.text + '": ' + c.color + ' on ' + bg + ', contrast ' + ratio.toFixed(1));
      assert.ok(ratio >= 4.5, '"' + c.text + '": contrast ' + ratio.toFixed(2) + ' (at least 4.5): ' + JSON.stringify(c));
    }
    await js(`BoardViewer.setTheme('light')`);
  }]
];
try { process.exitCode = await runTests(page, tests) ? 1 : 0; }
finally { await page.close(); }
