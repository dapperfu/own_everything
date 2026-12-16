// The realistic wiring drawing beside the schematic (12 Dec): each component drawn as it is, with its exits where they are, so the wiring is easier to
// follow. With real pointer input, at 1440x900, 1024x700, 820x800 and 390x844, light and dark:
//   R1 one switch, SCHEMATIC | REALISTIC, in the dock's title row: one click shows the realistic drawing, the other the schematic; the choice is kept
//   R2 each component drawn as it is: a picture made from its own CAD solid in the page (its triangles, seen as the drawing's frame says, a proper
//      projection, never mirrored); the picture holds the solid's whole outline and real pixels
//   R3 each terminal where it really is on its part: its pad at the projection of the solve's terminal point
//   R4 every wire from one terminal's pad to the other's, in its insulation colour, as thick as its insulation, with its id, gauge and cut length
//   R5 each wire leaves its terminal the way it really leaves (the solve's exit direction, projected), where that lies in the drawing's plane
//   R6 a pick is one pick: a wire clicked in the drawing is picked in 3D and in the schematic; a part picked elsewhere is lit in the drawing
//   R7 it reads in light and dark: its words against the page, each wire's outline in the theme's ink, the parts' outlines drawn for the theme
//   R8 Print gives the drawing in view; R9 generic: the public kit's own solve gives its own drawing
//   (12 Dec, the checker of this lane: "it does not yet show where each exit is: distinct terminals are drawn on the same pad"; "labels also overlap: 30
//   of 101 text pairs"; "the XT90-S harness terminals float about 180 px outside the part's picture"; "markup() took 10.2 s")
//   R10 where each exit is: no two terminals of a part are drawn within 8 px of each other (in both kits)
//   R11 every word reads: no two words of the drawing overlap (by more than 2 px each way), and no word covers a terminal's pad (in both kits)
//   R12 every terminal sits on its part as drawn: on its solid's picture, on the dashed outline of a mated half that has no solid, or at the end of a
//       lead drawn from the solid's edge
//   R13 the drawing comes quickly: made from nothing (a new ink) in under 2.5 s, and a theme seen before comes back in under 0.4 s
//   R14 (12 Dec, the checker again: "every wire tag's colour square covers the wire id's first letter ('W6' reads as '■6') in the realistic drawing and in
//       the schematic"; "wires are drawn over parts' names") every word on the layer over the wires, the parts' names and sizes too; each wire tag's words
//       at least half a character past its colour square, in both drawings
// R2 to R5 and R9 to R14 read the drawing, not the screen: they run once (the first size and theme). The check reads the page as the board's revisions
// leave it (a working revision left by an earlier check adds a line above the guide) and taps a wire with the drawing scrolled into view, as a hand does.
//   node v10/study/check_ux_wiring_real.mjs <scratch-dashboard-url>          (never :8765; every test also asserts zero page exceptions)
import assert from 'node:assert/strict';
import { args, launch, runTests, sleep } from './ux_cdp.mjs';

const { base, board } = args('check_ux_wiring_real.mjs');          // (13 Dec: the board at its project path, /p/folding-board/)
const VIEWPORTS = (process.env.UX_REAL_SIZES || '1440x900,1024x700,820x800,390x844').split(',').map(s => s.split('x').map(Number));
const THEMES = (process.env.UX_REAL_THEMES || 'light,dark').split(',');
const READY = `window.BoardViewer && BoardViewer.ready && BoardViewer.ws()==='assembly' && !document.getElementById('ws-assembly').classList.contains('waiting') && BoardViewer.assemblyState()`;
const LIMIT = 180000;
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
const dot = (a, b) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2];
const cross = (a, b) => [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]];
const turn = (x, y, k) => k === 1 ? [-y, x] : k === 2 ? [-x, -y] : k === 3 ? [y, -x] : [x, y];
// a point of the model on the page, by the frame the drawing states for its part (page = (x, y) + (turn(p.r, -p.u) - lo) * s)
const onPage = (F, p) => { const q = turn(dot(p, F.r), -dot(p, F.u), F.k); return [F.x + (q[0] - F.lo[0]) * F.s, F.y + (q[1] - F.lo[1]) * F.s]; };

// everything the drawing states, and the model and solids it is drawn from (read in the page)
const READ = `(()=>{const s=document.querySelector('#ew-real svg'),m=BoardWiring.model();if(!s)return null;
  const comps=[...s.querySelectorAll('.ew-comps>[data-comp]')].map(g=>{const img=g.querySelector('image'),mate=g.querySelector('polygon.mate');return {id:g.dataset.comp,frame:JSON.parse(g.dataset.frame),box:!!g.dataset.box,
    mate:mate?(()=>{const b=mate.getBBox();return [b.x,b.y,b.x+b.width,b.y+b.height];})():null,stubs:[...g.querySelectorAll('path.stub')].map(p=>p.getAttribute('d').match(/-?[\\d.]+/g).map(Number)),
    img:img?{href:img.getAttribute('href').slice(0,22),len:img.getAttribute('href').length,x:+img.getAttribute('x'),y:+img.getAttribute('y'),w:+img.getAttribute('width'),h:+img.getAttribute('height')}:null,
    terms:[...g.querySelectorAll('.term')].map(t=>({id:t.dataset.term,at:t.dataset.at.split(',').map(Number),exit:t.dataset.exit?t.dataset.exit.split(',').map(Number):null,toward:t.dataset.toward?+t.dataset.toward:0}))};});
  const wires=[...s.querySelectorAll('.ew-wires>[data-wire]')].map(g=>{const c=g.querySelector('path.wc'),t=s.querySelector('.ew-tags>.lab[data-wire="'+g.dataset.wire+'"] text');return {id:g.dataset.wire,d:c.getAttribute('d'),stroke:c.getAttribute('stroke'),width:+c.getAttribute('stroke-width'),label:t?t.textContent:null};});
  const mesh={};m.components.forEach(c=>{const q=BoardViewer.partMesh(c.part);if(!q)return;let lo=null;const F=comps.find(x=>x.id===c.id);if(!F)return;
    const f=F.frame,t=(x,y,k)=>k===1?[-y,x]:k===2?[-x,-y]:k===3?[y,-x]:[x,y],a=[1e9,1e9],b=[-1e9,-1e9];
    for(let i=0;i<q.pos.length;i+=3){const p=[q.pos[i],q.pos[i+1],q.pos[i+2]],u=t(p[0]*f.r[0]+p[1]*f.r[1]+p[2]*f.r[2],-(p[0]*f.u[0]+p[1]*f.u[1]+p[2]*f.u[2]),f.k),
      X=f.x+(u[0]-f.lo[0])*f.s,Y=f.y+(u[1]-f.lo[1])*f.s;a[0]=Math.min(a[0],X);a[1]=Math.min(a[1],Y);b[0]=Math.max(b[0],X);b[1]=Math.max(b[1],Y);}
    mesh[c.id]={lo:a,hi:b,nt:q.nt};});
  return {comps,wires,mesh,model:{components:m.components.map(c=>({id:c.id,part:c.part,terminals:c.terminals.map(t=>({id:t.id,at:t.at||null,dir:t.dir||null}))})),
    wires:m.wires.map(w=>({id:w.id,a:w.a,b:w.b,hex:w.hex,gauge:w.gauge,cutMm:w.cutMm,lead:w.lead,odMm:w.odMm}))}};})()`;

// R10, R11: terminals of one part closer than 8 px; words whose glyph boxes overlap by more than 2 px each way; pads under a word (read in the page)
const SPOTS = `(()=>{const s=document.querySelector('#ew-real svg');if(!s)return null;const close=[],meet=[],under=[];
  s.querySelectorAll('.ew-comps>[data-comp]').forEach(g=>{const T=[...g.querySelectorAll('.term')].map(t=>({id:t.dataset.term,at:t.dataset.at.split(',').map(Number)}));
    for(let i=0;i<T.length;i++)for(let j=i+1;j<T.length;j++){const d=Math.hypot(T[i].at[0]-T[j].at[0],T[i].at[1]-T[j].at[1]);if(d<8)close.push(g.dataset.comp+': '+T[i].id+' / '+T[j].id+' '+d.toFixed(1)+' px');}});
  const W=[...s.querySelectorAll('text')].filter(t=>t.textContent.trim()&&t.getClientRects().length).map(t=>{const b=t.getBBox();return {t:t.textContent.trim(),x:b.x,y:b.y,w:b.width,h:b.height};});
  for(let i=0;i<W.length;i++)for(let j=i+1;j<W.length;j++){const a=W[i],b=W[j],ix=Math.min(a.x+a.w,b.x+b.w)-Math.max(a.x,b.x),iy=Math.min(a.y+a.h,b.y+b.h)-Math.max(a.y,b.y);if(ix>2&&iy>2)meet.push(a.t+' / '+b.t+' '+ix.toFixed(0)+'x'+iy.toFixed(0));}
  s.querySelectorAll('.term').forEach(t=>{const p=t.dataset.at.split(',').map(Number),id=t.closest('[data-comp]').dataset.comp+'.'+t.dataset.term;
    W.forEach(w=>{if(p[0]>w.x+1&&p[0]<w.x+w.w-1&&p[1]>w.y+1&&p[1]<w.y+w.h-1)under.push(id+' under '+w.t);});});
  return {terms:s.querySelectorAll('.term').length,words:W.length,close,meet,under};})()`;
const spotsOK = (g, kit) => {
  assert.ok(g && g.terms > 0 && g.words > 0, kit + ': the drawing is read: ' + JSON.stringify(g && { terms: g.terms, words: g.words }));
  assert.deepEqual(g.close, [], kit + ': terminals of one part drawn within 8 px of each other');
  assert.deepEqual(g.meet, [], kit + ': words that overlap (of ' + g.words + ')');
  assert.deepEqual(g.under, [], kit + ': pads covered by a word');
};

let failed = 0, readOnce = false;
for (const [W, H] of VIEWPORTS) for (const theme of THEMES) {
  const page = await launch({ width: W, height: H });
  const { js, until } = page;
  const box = sel => js(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});if(!e)return null;e.scrollIntoView({block:'nearest',inline:'nearest'});const r=e.getBoundingClientRect();
    if(!r.width||!r.height)return null;return {x:r.x+r.width/2,y:r.y+r.height/2,w:r.width,h:r.height};})()`);
  const clickSel = async sel => { const b = await box(sel); assert.ok(b, sel + ' is shown'); await page.click(b.x, b.y); return b; };
  // (12 Dec, the lane's checker: check_ux_layout, which runs before this check on one dashboard, leaves the board a working revision; its line 'Open working
  // assembly · r<n>' comes above the guide once the page has asked for it and moves the dock down, so at 390x844 R6 found no point of W1 to tap) whatever an
  // earlier check left: the page is read once that line is where the board's revisions put it, and a wire is tapped with the drawing scrolled into view
  const settled = async () => {
    const working = !!(await (await fetch(base + '/p/folding-board/history/latest')).json()).working;
    await until(`document.getElementById('as-working').hidden===${!working}`, 'the board\'s working-revision line ' + (working ? 'shown' : 'hidden'), 20000);
  };
  const open = async () => {
    await page.goto('about:blank', 'true');
    await page.goto(board + '#ws=assembly&kit=mine&rear=frame&chapter=2&step=0&theme=' + theme, READY); await sleep(600);
    await settled();
    await js(`(()=>{const k=BoardViewer.assemblyState().key,v=BOARD.assembly.story.variants[k];BoardViewer.assemblyGo(v.findIndex(s=>s.wiring),-1);})()`);
    await until(`document.body.classList.contains('ew-on') && document.querySelector('#ew-pane svg')`, 'the wiring chapter'); await sleep(800);
  };
  const shown = id => js(`(()=>{const e=document.getElementById(${JSON.stringify(id)});return !!e&&!e.hidden&&e.getClientRects().length>0&&!!e.querySelector('svg');})()`);
  const tag = `${W}x${H} ${theme}: `, tests = [], once = !readOnce;
  readOnce = true;
  let D = null;
  tests.push(['R1 one switch in the dock\'s title row: REALISTIC shows the realistic drawing, SCHEMATIC the schematic; the choice is kept', async () => {
    await open();
    assert.ok(await shown('ew-pane'), 'the schematic first'); assert.equal(await js(`BoardWiring.kind()`), 'schematic');
    const sw = await js(`(()=>{const k=document.querySelector('#ew-dock .ew-dh .ew-kind');return !!k&&k.getClientRects().length>0&&[...k.querySelectorAll('button')].map(b=>b.textContent.trim().toUpperCase());})()`);
    assert.deepEqual(sw, ['SCHEMATIC', 'REALISTIC'], 'the switch');
    await clickSel('#ew-dock [data-ew-kind="real"]'); await sleep(900);
    assert.ok(await shown('ew-real'), 'one click: the realistic drawing'); assert.ok(!(await shown('ew-pane')), 'the schematic hidden');
    assert.deepEqual(await js(`[...document.querySelectorAll('#ew-dock [data-ew-kind]')].map(b=>b.getAttribute('aria-pressed'))`), ['false', 'true'], 'REALISTIC pressed');
    const v = await js(`BoardWiring.view()`); assert.ok(v && v.kind === 'real' && v.k > 0, 'its own view: ' + JSON.stringify(v));
    if (once) { await open(); assert.ok(await shown('ew-real'), 'a reload keeps the realistic drawing'); }
    D = await js(READ); assert.ok(D, 'the drawing is read');
  }]);
  if (once) {
    tests.push(['R2 each component is a picture of its own CAD solid, by a proper projection; the picture holds the whole solid and real pixels', async () => {
      assert.equal(D.comps.length, D.model.components.length, 'every component of the model: ' + D.comps.length);
      for (const c of D.comps) {
        const F = c.frame;
        assert.ok(Math.abs(dot(F.r, F.u)) < 1e-6 && Math.abs(dot(F.r, F.r) - 1) < 1e-6 && Math.abs(dot(F.u, F.u) - 1) < 1e-6, c.id + ': an orthonormal view');
        const n = cross(F.r, F.u); assert.ok(dot(n, F.v) > .999, c.id + ': right x up = toward the viewer (never mirrored)');
        assert.ok(c.img && c.img.href.startsWith('data:image/png') && c.img.len > 600, c.id + ': a picture: ' + JSON.stringify(c.img));
        const M = D.mesh[c.id]; assert.ok(M && M.nt > 0, c.id + ': its solid in the page');
        assert.ok(M.lo[0] >= c.img.x - .6 && M.lo[1] >= c.img.y - .6 && M.hi[0] <= c.img.x + c.img.w + .6 && M.hi[1] <= c.img.y + c.img.h + .6,
          c.id + ': the picture holds the whole solid: ' + JSON.stringify([M.lo, M.hi]) + ' in ' + JSON.stringify(c.img));
      }
      const ink = await js(`(async()=>{const out={};for(const g of document.querySelectorAll('#ew-real .ew-comps>[data-comp]')){const im=new Image();im.src=g.querySelector('image').getAttribute('href');await im.decode();
        const c=document.createElement('canvas');c.width=im.naturalWidth;c.height=im.naturalHeight;const x=c.getContext('2d');x.drawImage(im,0,0);const d=x.getImageData(0,0,c.width,c.height).data;let n=0;for(let i=3;i<d.length;i+=4)if(d[i]>128)n++;
        out[g.dataset.comp]=n/(c.width*c.height);}return out;})()`);
      for (const [id, f] of Object.entries(ink)) assert.ok(f > .08, id + ': the picture has the solid\'s pixels (' + (100 * f).toFixed(0) + ' % of it)');
    }]);
    tests.push(['R3 each terminal\'s pad is at the projection of the solve\'s terminal point', async () => {
      let n = 0;
      for (const mc of D.model.components) {
        const c = D.comps.find(x => x.id === mc.id);
        for (const t of mc.terminals) {
          if (!t.at) continue;
          const d = c.terms.find(x => x.id === t.id); assert.ok(d, mc.id + '.' + t.id + ' is drawn');
          const p = onPage(c.frame, t.at); assert.ok(Math.hypot(p[0] - d.at[0], p[1] - d.at[1]) < .6, mc.id + '.' + t.id + ': at ' + d.at + ', its point projects to ' + p.map(v => v.toFixed(1)));
          n++;
        }
      }
      assert.ok(n >= D.model.components.length, 'terminals drawn in place: ' + n);
    }]);
    tests.push(['R4 every wire from one pad to the other, in its insulation colour, as thick as its insulation, with its id, gauge and cut length', async () => {
      assert.equal(D.wires.length, D.model.wires.length, 'every wire');
      for (const w of D.model.wires) {
        const d = D.wires.find(x => x.id === w.id); assert.ok(d, w.id + ' is drawn');
        assert.equal(d.stroke.toLowerCase(), w.hex.toLowerCase(), w.id + ': its insulation colour');
        assert.ok(Math.abs(d.width - Math.max(1.8, Math.min(6, (w.odMm || 2) * 1.1))) < .06, w.id + ': as thick as its insulation (' + w.odMm + ' mm): ' + d.width);
        const nums = d.d.match(/-?[\d.]+/g).map(Number), a = nums.slice(0, 2), b = nums.slice(-2);
        const pa = D.comps.find(c => c.id === w.a.c).terms.find(t => t.id === w.a.t).at, pb = D.comps.find(c => c.id === w.b.c).terms.find(t => t.id === w.b.t).at;
        assert.ok(Math.hypot(a[0] - pa[0], a[1] - pa[1]) < .2 && Math.hypot(b[0] - pb[0], b[1] - pb[1]) < .2, w.id + ': from ' + w.a.c + '.' + w.a.t + ' to ' + w.b.c + '.' + w.b.t);
        const parts = d.label.split(' · ');
        assert.ok(parts[0] === w.id && parts[1] === String(w.gauge).replace(/\s*x\s*/, '×').replace(/\s*AWG$/i, '') && (w.lead ? parts[2] === 'lead' : +parts[2] === Math.round(w.cutMm)), w.id + ': its label ' + d.label);
      }
    }]);
    tests.push(['R5 each wire leaves its terminal the way the solve says it leaves (its exit, projected), where that lies in the drawing\'s plane', async () => {
      let n = 0;
      for (const w of D.model.wires) for (const [end, first] of [[w.a, true], [w.b, false]]) {
        const c = D.comps.find(x => x.id === end.c), mt = D.model.components.find(x => x.id === end.c).terminals.find(t => t.id === end.t), dt = c.terms.find(t => t.id === end.t);
        if (!mt.dir) continue;
        const F = c.frame, q = turn(dot(mt.dir, F.r), -dot(mt.dir, F.u), F.k), l = Math.hypot(q[0], q[1]);
        if (l <= .3) { assert.ok(!dt.exit && dt.toward === (dot(mt.dir, F.v) > 0 ? 1 : -1), w.id + ' at ' + end.c + '.' + end.t + ': its exit is across the drawing, marked so'); continue; }
        assert.ok(dt.exit && dt.exit[0] * q[0] / l + dt.exit[1] * q[1] / l > .99, w.id + ' at ' + end.c + '.' + end.t + ': the drawn exit is the solve\'s, projected');
        const nums = D.wires.find(x => x.id === w.id).d.match(/-?[\d.]+/g).map(Number), seg = first ? [nums[2] - nums[0], nums[3] - nums[1]] : [nums[nums.length - 4] - nums[nums.length - 2], nums[nums.length - 3] - nums[nums.length - 1]];
        const sl = Math.hypot(seg[0], seg[1]); assert.ok(sl > 5 && (seg[0] * dt.exit[0] + seg[1] * dt.exit[1]) / sl > .97, w.id + ' leaves ' + end.c + '.' + end.t + ' along its exit');
        n++;
      }
      assert.ok(n >= D.model.wires.length, 'wire ends that leave along their exits: ' + n);
    }]);
    tests.push(['R10 R11 where each exit is and every word reads: no two terminals of a part within 8 px, no two words overlapping, no pad under a word', async () => {
      spotsOK(await js(SPOTS), 'the personal kit');
    }]);
    tests.push(['R12 every terminal sits on its part as drawn: on its solid\'s picture, on the dashed outline of a mated half with no solid, or on a lead drawn from the solid', async () => {
      let n = 0;
      for (const c of D.comps) {
        const M = D.mesh[c.id]; if (!M || c.box) continue;
        for (const t of c.terms) {
          const on = (r) => t.at[0] >= r[0] - 4.5 && t.at[1] >= r[1] - 4.5 && t.at[0] <= r[2] + 4.5 && t.at[1] <= r[3] + 4.5;
          const lead = c.stubs.some(q => Math.hypot(q[2] - t.at[0], q[3] - t.at[1]) < 1 && q[0] >= M.lo[0] - 4.5 && q[1] >= M.lo[1] - 4.5 && q[0] <= M.hi[0] + 4.5 && q[1] <= M.hi[1] + 4.5);
          assert.ok(on([M.lo[0], M.lo[1], M.hi[0], M.hi[1]]) || (c.mate && on(c.mate)) || lead, c.id + '.' + t.id + ' at ' + t.at.map(v => v.toFixed(1)) + ' is off its solid ' + JSON.stringify([M.lo, M.hi].map(p => p.map(v => +v.toFixed(1)))) + (c.mate ? ' and its mated half ' + JSON.stringify(c.mate.map(v => +v.toFixed(1))) : ' (no mated half drawn)'));
          n++;
        }
      }
      assert.ok(n >= D.model.components.length, 'terminals on their parts: ' + n);
    }]);
    tests.push(['R13 the drawing comes quickly: from nothing (a new ink) in under 2.5 s, a theme seen before again in under 0.4 s', async () => {
      const t = await js(`(()=>{const m=BoardWiring.model(),run=()=>{const t0=performance.now();BoardWiringReal.markup(m,{theme:'light',layoutOf:BoardWiring.layoutOf});return performance.now()-t0;};
        document.documentElement.style.setProperty('--ink','#10131'+Math.floor(Math.random()*10));const cold=run();document.documentElement.style.removeProperty('--ink');
        run();const warm=run();return {cold:Math.round(cold),warm:Math.round(warm)};})()`);
      assert.ok(t.cold < 2500, 'from nothing: ' + t.cold + ' ms');
      assert.ok(t.warm < 400, 'seen before: ' + t.warm + ' ms');
    }]);
    tests.push(['R14 every word over the wires, clear of its colour square: each part\'s name and size on the layer above the wires; each wire tag\'s words at least half a character past its square, in this drawing and in the schematic', async () => {
      // (a tag's square and words, read on the drawing shown: its square's right edge with its stroke, its first letter's place, its words' end in its box)
      const ROOM = `(s=>[...s.querySelectorAll('.lab')].map(l=>{const sw=l.querySelector('rect.sw'),t=l.querySelector('text'),bg=l.querySelector('rect.bg');
        const edge=+sw.getAttribute('x')+ +sw.getAttribute('width')+(parseFloat(getComputedStyle(sw).strokeWidth)||0)/2,first=t.getStartPositionOfChar(0).x;
        return {id:t.textContent.split(' ')[0],room:first-edge,inside:first+t.getComputedTextLength()<=+bg.getAttribute('x')+ +bg.getAttribute('width')+.01};}))`;
      const real = await js(`(()=>{const s=document.querySelector('#ew-real svg');return {under:[...s.querySelectorAll('[data-comp] text,[data-wire] text')].filter(t=>!t.closest('.ew-tags')).map(t=>t.textContent.trim()),
        names:s.querySelectorAll('.ew-tags>.nm[data-comp] text.ttl').length,comps:s.querySelectorAll('.ew-comps>[data-comp]').length,tags:${ROOM}(s)};})()`);
      assert.deepEqual(real.under, [], 'words of a part or a wire drawn under the wires');
      assert.equal(real.names, real.comps, 'every part\'s name on the layer over the wires: ' + real.names + ' of ' + real.comps);
      await clickSel('#ew-dock [data-ew-kind="schematic"]'); await sleep(800);
      const sch = await js(`${ROOM}(document.querySelector('#ew-pane svg'))`);
      await clickSel('#ew-dock [data-ew-kind="real"]'); await sleep(800);
      for (const [where, tags] of [['the realistic drawing', real.tags], ['the schematic', sch]]) {
        assert.ok(tags.length, where + ': its wire tags');
        assert.deepEqual(tags.filter(q => q.room < 4.75 || !q.inside).map(q => q.id + ': ' + q.room.toFixed(1) + (q.inside ? '' : ', past its box')), [], where + ': tags whose words start within half a character (4.75) of the colour square');
      }
    }]);
  }
  tests.push(['R6 a pick is one pick: a wire clicked in the drawing is picked in 3D and in the schematic; a part picked elsewhere is lit in the drawing', async () => {
    if (!(await shown('ew-real'))) { await clickSel('#ew-dock [data-ew-kind="real"]'); await sleep(800); }
    await clickSel('#ew-dock [data-z="fit"]');
    const m = await js(`BoardWiring.model()`), w = m.wires.find(q => q.circuit === 'power') || m.wires[0];
    const at = await js(`(()=>{const p=document.getElementById('ew-real');p.scrollIntoView({block:'nearest'});const g=p.querySelector('.ew-wires>[data-wire="${w.id}"]'),path=g.querySelector('path.hit'),m=path.getScreenCTM(),r=p.getBoundingClientRect(),L=path.getTotalLength();
      for(const f of [.5,.4,.6,.3,.7,.2,.8]){const q=path.getPointAtLength(L*f),x=m.a*q.x+m.c*q.y+m.e,y=m.b*q.x+m.d*q.y+m.f;if(x<r.left+2||x>r.right-2||y<r.top+2||y>r.bottom-2)continue;const t=document.elementFromPoint(x,y);if(t&&g.contains(t))return [x,y];}return null;})()`);
    assert.ok(at, w.id + ' can be clicked in the drawing');
    await page.click(at[0], at[1]); await sleep(600);
    assert.deepEqual(await js(`BoardWiring.picked()`), { wire: w.id }, 'picked');
    const s = await js(`BoardViewer.assemblyState()`); assert.ok(s.focus && s.focus.includes(w.part), 'its route solid in 3D');
    assert.ok(await js(`document.querySelector('#ew-pane .ew-wires>[data-wire="${w.id}"]').classList.contains('on') && document.querySelector('#ew-real .ew-wires>[data-wire="${w.id}"]').classList.contains('on')`), 'lit in both drawings');
    const c = m.components.find(q => q.kind === 'fuse') || m.components[0];
    await js(`BoardWiring.pick({comp:${JSON.stringify(c.id)}})`); await sleep(500);
    assert.ok(await js(`document.querySelector('#ew-real .ew-comps>[data-comp="${c.id}"]').classList.contains('on')`), c.id + ' picked elsewhere is lit in the drawing');
    await js(`BoardWiring.pick(null)`);
  }]);
  tests.push(['R7 it reads in this theme: words, wire outlines and part outlines drawn for the theme', async () => {
    const g = await js(`(()=>{const p=document.getElementById('ew-real'),s=p.querySelector('svg'),cs=e=>getComputedStyle(e);return {bg:cs(p).backgroundColor,body:cs(document.body).backgroundColor,
      title:cs(s.querySelector('.ew-tags .nm text.ttl')).fill,label:cs(s.querySelector('.ew-tags .lab text')).fill,outline:cs(s.querySelector('.ew-wires path.wo')).stroke,
      dark:document.documentElement.getAttribute('data-theme')==='dark',href:s.querySelector('.ew-comps image').getAttribute('href').length};})()`);
    assert.equal(g.dark, theme === 'dark', 'the theme'); assert.equal(g.bg, g.body, 'on the page\'s background');
    for (const [what, c, min] of [['part names', g.title, 4.5], ['wire labels', g.label, 4.5], ['wire outlines', g.outline, 3]]) assert.ok(contrast(c, g.bg) >= min, what + ' contrast ' + contrast(c, g.bg).toFixed(2));
    const other = await js(`(()=>{const m=BoardWiring.model(),a=BoardWiringReal.markup(m,{theme:'light',print:true}).svg,b=document.querySelector('#ew-real svg').outerHTML;
      const first=t=>(t.match(/<image href="([^"]+)"/)||[])[1];return {same:first(a)===first(b)};})()`);
    assert.equal(other.same, theme !== 'dark', theme === 'dark' ? 'the parts\' outlines are drawn again for dark' : 'light: drawn as on white');
  }]);
  if (once) tests.push(['R8 Print gives the drawing in view, on white', async () => {
    await js(`window.__printed=0;window.__print0=window.print;window.print=()=>{window.__printed++;}`);
    await clickSel('#ew-dock [data-z="print"]');
    assert.equal(await js(`window.__printed`), 1, 'Print prints');
    await page.send('Emulation.setEmulatedMedia', { media: 'print' });
    const pr = await js(`({sheet:getComputedStyle(document.getElementById('ew-print')).display,real:!!document.querySelector('#ew-print .ew-real-svg .ew-wires'),schematic:!!document.querySelector('#ew-print svg:not(.ew-real-svg)')})`);
    await page.send('Emulation.setEmulatedMedia', { media: '' });
    await js(`window.dispatchEvent(new Event('afterprint'));window.print=window.__print0`);
    assert.deepEqual(pr, { sheet: 'block', real: true, schematic: false }, 'the realistic drawing alone');
  }]);
  if (once) tests.push(['R9 generic: the public kit\'s own solve gives its own drawing', async () => {
    await js(`BoardViewer.setKit('public')`); await sleep(800);
    await js(`(()=>{const k=BoardViewer.assemblyState().key,v=BOARD.assembly.story.variants[k];BoardViewer.assemblyGo(v.findIndex(s=>s.wiring),-1);})()`);
    await until(`document.body.classList.contains('ew-on') && BoardWiring.model() && BoardWiring.model().tag==='public' && document.querySelector('#ew-real svg')`, 'the public kit\'s drawing', 60000); await sleep(600);
    const g = await js(`(()=>{const m=BoardWiring.model(),s=document.querySelector('#ew-real svg');return {comps:s.querySelectorAll('.ew-comps>[data-comp]').length,wires:s.querySelectorAll('.ew-wires>[data-wire]').length,mc:m.components.length,mw:m.wires.length,pics:s.querySelectorAll('.ew-comps image').length};})()`);
    assert.deepEqual([g.comps, g.wires], [g.mc, g.mw], 'its own parts and wires: ' + JSON.stringify(g));
    assert.equal(g.pics, g.comps, 'each one a picture');
    spotsOK(await js(SPOTS), 'the public kit');          // (R10, R11 there too: the controller's B+ and B- were drawn on one pad)
    await js(`BoardViewer.setKit('mine')`); await sleep(500);
  }]);
  failed += await runTests(page, guarded(tests.map(([n, f]) => [tag + n, f])));
  await page.close();
}
console.log(failed ? 'FAILED: ' + failed : 'ALL REALISTIC WIRING CHECKS PASSED');
process.exit(failed ? 1 : 0);
