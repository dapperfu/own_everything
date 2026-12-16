// The Assembly guide's Electronics (11 Dec: the guide covers the electronics too, its wiring chapter a proper schematic and a visual of how it is all
// wired, never mechanical-looking steps). W1-W5 in light and dark at 1440x900, 1024x700, 820x800 and 390x844, with real pointer input:
//   W1 (13 Dec) no MECHANICAL | ELECTRONICS switch: the guide's chapters run in one order; the Section list holds every chapter in build order with
//      its own title; the wiring chapter opens on its schematic with › from the chapter before it, and from the Section list
//   W2 the schematic, drawn in the page from the solve's own data: every part with every terminal, every wire with its gauge, colour, length and
//      connectors, every fuse with its rating, the switch and the charge port; it reads in light and dark; zoom, pan and print
//   W3 in 3D the harness in its circuits' colours with a legend, the rest X-ray; a wire or a part picked in the schematic is shown with its route;
//      a wire picked in 3D is picked in the schematic
//   W4 a wiring step reads as electrical work (terminal to terminal, the wire and how it is made, tools, order, the check before power, its
//      schematic excerpt and its 3D route); › past the wiring chapter's last step opens the next chapter, which keeps its own steps and playback (no
//      schematic), and ‹ goes back into the wiring chapter
//   W5 generic: the public kit's own solve draws its own schematic; the kart and tray fixtures show no Electronics and no error
//   node v10/study/check_ux_wiring.mjs <scratch-dashboard-url>          (never :8765; every test also asserts zero page exceptions)
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { FIXTURES, args, installReader, launch, readPixels, runTests, sleep } from './ux_cdp.mjs';

const { base, board } = args('check_ux_wiring.mjs');          // (13 Dec: the board at its project path, /p/folding-board/)
const VIEWPORTS = (process.env.UX_WIRING_SIZES || '1440x900,1024x700,820x800,390x844').split(',').map(s => s.split('x').map(Number));
const THEMES = (process.env.UX_WIRING_THEMES || 'light,dark').split(',');
const SOLVE = new URL('../out/wiring/mine/result.json', import.meta.url);
const solve = await readFile(SOLVE, 'utf8').then(JSON.parse).catch(() => null);
const READY = `window.BoardViewer && BoardViewer.ready && BoardViewer.ws()==='assembly' && !document.getElementById('ws-assembly').classList.contains('waiting') && BoardViewer.assemblyState()`;

function lum(c) { const v = c.match(/[\d.]+/g).slice(0, 3).map(Number).map(x => { x /= 255; return x <= .03928 ? x / 12.92 : ((x + .055) / 1.055) ** 2.4; }); return .2126 * v[0] + .7152 * v[1] + .0722 * v[2]; }
function contrast(a, b) { const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p); return (x + .05) / (y + .05); }
function chroma(rgb) { const m = (rgb[0] + rgb[1] + rgb[2]) / 3, d = rgb.map(v => v - m), n = Math.hypot(...d) || 1; return d.map(v => v / n); }

// (11 Dec) a test that gets no answer from the browser in 3 minutes fails, and the rest of its set is not run: under a heavy load a headless
// Chrome's DevTools connection was seen to drop, and a check waiting on it forever stalled the whole gate. Each size and theme has its own browser.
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

let failed = 0;
for (const [W, H] of VIEWPORTS) for (const theme of THEMES) {
  const page = await launch({ width: W, height: H });
  const { js, click, until } = page;
  const box = sel => js(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});if(!e)return null;e.scrollIntoView({block:'nearest',inline:'nearest'});const r=e.getBoundingClientRect();
    if(!r.width||!r.height)return null;return {x:r.x+r.width/2,y:r.y+r.height/2,l:r.left,t:r.top,r:r.right,b:r.bottom,w:r.width,h:r.height};})()`);
  const clickSel = async sel => { const b = await box(sel); assert.ok(b, sel + ' is shown'); await click(b.x, b.y); return b; };
  const state = () => js(`BoardViewer.assemblyState()`);
  const model = () => js(`BoardWiring.model()`);
  // a point of a schematic element the pointer reaches (in view, nothing over it): [x, y] or null
  const svgPoint = (sel) => js(`(()=>{const p=document.getElementById('ew-pane');p.scrollIntoView({block:'nearest'});const g=p.querySelector(${JSON.stringify(sel)});if(!g)return null;
    const path=g.querySelector('path.hit')||g.querySelector('rect.head')||g.querySelector('rect');const svg=p.querySelector('svg'),m=path.getScreenCTM(),pr=p.getBoundingClientRect();
    const pts=[];if(path.getTotalLength){const L=path.getTotalLength();for(const f of [.5,.35,.65,.2,.8,.1,.9])pts.push(path.getPointAtLength(L*f));}else{const b=path.getBBox();pts.push({x:b.x+b.width/2,y:b.y+b.height/2},{x:b.x+10,y:b.y+b.height/2});}
    for(const q of pts){const x=m.a*q.x+m.c*q.y+m.e,y=m.b*q.x+m.d*q.y+m.f;if(x<pr.left+2||x>pr.right-2||y<pr.top+2||y>pr.bottom-2)continue;const t=document.elementFromPoint(x,y);if(t&&g.contains(t))return [x,y];}return null;})()`);
  const open = async (hash, ready = READY) => { await page.goto('about:blank', 'true'); await page.goto(board + '#' + hash, ready); await sleep(800); };
  // (11 Dec) a chapter of the Section list, as a choice in it does; the wiring chapter: its place in the Section list
  const choose = index => js(`(()=>{const s=document.getElementById('as-step');s.value=String(${index});s.dispatchEvent(new Event('change'));})()`);
  const toWiring = async () => {
    if (!(await js(`document.body.classList.contains('ew-on')`))) await choose(await js(`BOARD.assembly.story.variants[BoardViewer.assemblyState().key].findIndex(s=>s.wiring)`));
    await until(`document.body.classList.contains('ew-on') && document.querySelector('#ew-pane svg')`, 'the wiring chapter'); await sleep(600);
  };
  {
    const tag = `${W}x${H} ${theme}: `;
    let wiringIndex = -1, opsCount = 0;
    const tests = [
      ['W1 no MECHANICAL | ELECTRONICS switch: the Section list holds every chapter in build order, each with its own title; no schematic on a mechanical chapter', async () => {
        await open(`ws=assembly&kit=mine&rear=frame&chapter=2&step=0&theme=${theme}`);
        const g = await js(`(()=>{const sel=document.getElementById('as-step'),panel=document.getElementById('ws-assembly');
          return {mode:!!document.getElementById('ew-mode'),words:[...panel.querySelectorAll('button')].filter(b=>b.getClientRects().length).map(b=>b.textContent.trim()).filter(t=>/^(mechanical|electronics)$/i.test(t)),
            on:document.body.classList.contains('ew-on'),opts:[...sel.options].map(o=>o.textContent),dark:document.documentElement.getAttribute('data-theme')==='dark',
            sections:BOARD.assembly.story.variants['mine-frame'].map(s=>({title:s.title,wiring:!!s.wiring,ops:s.ops.length}))};})()`);
        assert.ok(!g.mode && !g.words.length, 'no MECHANICAL | ELECTRONICS switch: ' + JSON.stringify(g.words));
        assert.equal(g.dark, theme === 'dark', 'the theme');
        assert.equal(g.on, false, 'no schematic on a mechanical chapter');
        wiringIndex = g.sections.findIndex(s => s.wiring); opsCount = g.sections[wiringIndex].ops;
        assert.ok(wiringIndex > 0 && opsCount > 0, 'the board has its wiring chapter, after the first chapter');
        assert.deepEqual(g.opts, g.sections.map((s, i) => (i + 1) + '. ' + s.title), 'every chapter in build order, each with its own title, none marked');
      }],
      ['W1 one order: › from the last step of the chapter before the wiring chapter opens the wiring chapter on its schematic; the Section list opens it too', async () => {
        const before = await js(`BOARD.assembly.story.variants['mine-frame'][${wiringIndex - 1}].ops.length-1`);
        await js(`BoardViewer.assemblyGo(${wiringIndex - 1},${before})`); await sleep(500);
        assert.equal(await js(`document.body.classList.contains('ew-on')`), false, 'the chapter before it: no schematic');
        await clickSel('#as-next');
        await until(`document.body.classList.contains('ew-on') && document.querySelector('#ew-pane svg')`, 'the wiring chapter after ›');
        assert.equal((await state()).index, wiringIndex, '› opens the wiring chapter');
        await choose(wiringIndex - 1);
        await until(`!document.body.classList.contains('ew-on')`, 'the chapter before it, from the Section list');
        await choose(wiringIndex);
        await until(`document.body.classList.contains('ew-on') && document.querySelector('#ew-pane svg')`, 'the wiring chapter from the Section list');
        const s = await state();
        assert.equal(s.index, wiringIndex, 'the wiring chapter'); assert.equal(s.sub, -1, 'its overview: the schematic');
        const g = await js(`({opts:[...document.querySelectorAll('#as-step option')].map(o=>+o.value),n:BOARD.assembly.story.variants['mine-frame'].length,
          sub:[...document.querySelectorAll('#as-sub option')].map(o=>o.textContent),h3:document.querySelector('#as-content h3')?.textContent})`);
        assert.deepEqual(g.opts, [...Array(g.n).keys()], 'the Section list still holds every chapter, in build order');
        assert.equal(g.sub[0], 'Schematic', 'the section opens on the schematic');
        assert.equal(g.sub.length, opsCount + 1, 'every wiring step is there');
        assert.match(g.h3, /schematic/i, 'the card is the schematic\'s');
        const d = await box('#ew-pane');
        assert.ok(d && d.w > 200 && d.h > 150, 'the schematic pane is shown: ' + JSON.stringify(d));
        assert.ok(d.l >= -1 && d.r <= W + 1, 'it fits the screen\'s width');
        assert.ok(await js(`document.documentElement.scrollWidth<=innerWidth+1 && document.body.scrollWidth<=innerWidth+1`), 'no sideways scroll');
      }],
      ['W2 the schematic is drawn from the solve\'s own data: every part and terminal, every wire with gauge, colour, length and connectors, every fuse\'s rating, the switch and the charge port', async () => {
        const m = await model();
        assert.ok(m && m.components.length && m.wires.length, 'the electrical model is in the page');
        const story = await js(`Object.values(BOARD.assembly.story.wiring['mine-frame'].wires).map(w=>w.id).sort()`);
        assert.deepEqual(m.wires.map(w => w.id).sort(), story, 'the same wires as the 3D wiring chapter (the same solve)');
        if (solve && solve.key === m.key) {          // (the solve on disk: its cut list is the source)
          for (const row of solve.cut_list.filter(r => r.status === 'routed')) {
            const w = m.wires.find(x => x.id === row.id);
            assert.ok(w, row.id + ' in the model');
            assert.deepEqual([w.gauge, w.colour, w.cutMm, w.a.c + '.' + w.a.t, w.b.c + '.' + w.b.t], [row.gauge, row.color, row.cut_mm, row.frm, row.to], row.id + ' as the solve has it');
          }
        } else console.log('  (the solve on disk is not this page\'s: its key ' + (solve && solve.key) + ', the page ' + m.key + ')');
        const g = await js(`(()=>{const s=document.querySelector('#ew-pane svg');return {
          comps:Object.fromEntries([...s.querySelectorAll('.ew-comps>[data-comp]')].map(c=>[c.dataset.comp,{rows:c.querySelectorAll('text.tx.em,text.off').length,head:c.querySelector('text.ttl').textContent}])),
          wires:Object.fromEntries([...s.querySelectorAll('.ew-wires>[data-wire]')].map(w=>[w.dataset.wire,{label:w.querySelector('.lab text').textContent,swatch:w.querySelector('.lab rect.sw').getAttribute('fill'),title:w.querySelector('title').textContent}])),
          table:Object.fromEntries([...s.querySelectorAll('.tbl>[data-wire]')].map(r=>[r.dataset.wire,[...r.querySelectorAll('text')].map(t=>t.textContent)]))};})()`);
        for (const c of m.components) {
          assert.ok(g.comps[c.id], c.id + ' has its box');
          assert.equal(g.comps[c.id].rows, c.terminals.length, c.id + ': every terminal');
          if (c.kind === 'fuse') { assert.ok(c.rating, c.label + ' has a rating'); assert.ok(g.comps[c.id].head.includes(c.rating), c.label + ' shows ' + c.rating + ': ' + g.comps[c.id].head); }
        }
        assert.ok(m.components.some(c => c.kind === 'switch' && g.comps[c.id]), 'the switch');
        assert.ok(m.components.some(c => c.kind === 'port' && g.comps[c.id]), 'the charge port');
        assert.ok(m.components.filter(c => c.kind === 'fuse').length >= 1, 'the fuses');
        for (const w of m.wires) {
          const d = g.wires[w.id];
          assert.ok(d, w.id + ' is drawn');
          const parts = d.label.split(' · ');          // (id · gauge in AWG · cut in mm, as the drawing's legend says)
          assert.ok(parts[0] === w.id && parts[1] === w.gauge.replace(/\s*x\s*/, '×').replace(/\s*AWG$/i, '') && (w.lead ? parts[2] === 'lead' : +parts[2] === Math.round(w.cutMm)), w.id + ' label: ' + d.label);
          assert.equal(d.swatch.toLowerCase(), w.hex.toLowerCase(), w.id + ': its insulation colour');
          assert.ok(d.title.includes(w.colour), w.id + ': its colour named');
          const row = g.table[w.id];
          assert.ok(row && row.includes(w.gauge) && row.includes(w.colour) && row.some(t => t.includes(' / ')), w.id + ' in the wire list with its connectors: ' + row);
        }
        assert.equal(Object.keys(g.wires).length, m.wires.length, 'nothing drawn that the data does not have');
      }],
      ['W2 it reads in this theme: text, boxes and wires against the page', async () => {
        const g = await js(`(()=>{const s=document.querySelector('#ew-pane svg'),p=document.getElementById('ew-pane'),cs=e=>getComputedStyle(e);
          return {bg:cs(p).backgroundColor,body:cs(document.body).backgroundColor,text:cs(s.querySelector('.ew-comps text.tx')).fill,title:cs(s.querySelector('.ew-comps text.ttl')).fill,
            box:cs(s.querySelector('.ew-comps rect.box')).stroke,wires:[...s.querySelectorAll('.ew-wires path.ln')].map(l=>cs(l).stroke)};})()`);
        assert.equal(g.bg, g.body, 'the pane on the page\'s background');
        for (const [what, c, min] of [['terminal text', g.text, 4.5], ['part labels', g.title, 4.5], ['part outlines', g.box, 3]]) assert.ok(contrast(c, g.bg) >= min, what + ' contrast ' + contrast(c, g.bg).toFixed(2));
        const worst = Math.min(...g.wires.map(c => contrast(c, g.bg)));
        assert.ok(worst >= 3, 'every circuit colour reads on the background: ' + worst.toFixed(2));
      }],
      ['W2 zoom and pan with the wheel, a drag and the buttons; Fit; Print gives the schematic alone', async () => {
        await clickSel('#ew-dock [data-z="fit"]');
        const v0 = await js(`BoardWiring.view()`);
        assert.ok(Math.abs(v0.k - v0.fit) < 1e-6, 'Fit fits the drawing');
        const p = await box('#ew-pane');
        await page.send('Input.dispatchMouseEvent', { type: 'mouseWheel', x: p.x, y: p.y, deltaX: 0, deltaY: -300 }); await sleep(250);
        const v1 = await js(`BoardWiring.view()`);
        assert.ok(v1.k > v0.k * 1.2, 'the wheel zooms in: ' + v0.k.toFixed(3) + ' -> ' + v1.k.toFixed(3));
        await page.mouse('mouseMoved', p.x, p.y); await page.mouse('mousePressed', p.x, p.y, { button: 'left', buttons: 1, clickCount: 1 });
        for (let i = 1; i <= 6; i++) await page.mouse('mouseMoved', p.x - i * 15, p.y - i * 6, { buttons: 1 });
        await page.mouse('mouseReleased', p.x - 90, p.y - 36, { button: 'left', buttons: 0, clickCount: 1 }); await sleep(200);
        const v2 = await js(`BoardWiring.view()`);
        assert.ok(v2.cx > v1.cx + 20 / v1.k && Math.abs(v2.k - v1.k) < 1e-9, 'a drag pans: ' + v1.cx.toFixed(1) + ' -> ' + v2.cx.toFixed(1));
        await clickSel('#ew-dock [data-z="in"]');
        assert.ok((await js(`BoardWiring.view().k`)) > v2.k * 1.2, 'the + button zooms in');
        await clickSel('#ew-dock [data-z="out"]');
        await clickSel('#ew-dock [data-z="fit"]');
        await js(`window.__printed=0;window.__print0=window.print;window.print=()=>{window.__printed++;}`);
        await clickSel('#ew-dock [data-z="print"]');
        assert.equal(await js(`window.__printed`), 1, 'Print prints');
        await page.send('Emulation.setEmulatedMedia', { media: 'print' });
        const pr = await js(`({sheet:getComputedStyle(document.getElementById('ew-print')).display,svg:!!document.querySelector('#ew-print svg .ew-wires'),
          rest:['.stage','header.bar','#ptabs'].map(s=>document.querySelector(s)).filter(Boolean).map(e=>getComputedStyle(e).display),w:document.querySelector('#ew-print svg')?.getBoundingClientRect().width})`);
        await page.send('Emulation.setEmulatedMedia', { media: '' });
        await js(`window.dispatchEvent(new Event('afterprint'));window.print=window.__print0`);
        assert.equal(pr.sheet, 'block', 'the print sheet shows'); assert.ok(pr.svg, 'the whole schematic on it');
        assert.ok(pr.rest.every(d => d === 'none'), 'nothing else is printed: ' + pr.rest);
        assert.ok(pr.w > 300, 'the schematic spans the sheet');
      }],
      ['W3 in 3D the harness in its circuits\' colours with a legend; the rest of the board in X-ray', async () => {
        const m = await model(), s = await state();
        const src = new Set(m.sources.map(id => m.components.find(c => c.id === id).part));
        const parts = m.wires.map(w => w.part).concat(m.components.map(c => c.part)).filter(id => id && !src.has(id));
        const shown = await js(`${JSON.stringify(parts)}.filter(id=>BoardViewer.has(id))`);
        assert.deepEqual([...s.focus].sort(), shown.sort(), 'the whole harness and its parts solid (the rest in X-ray, the energy source too: it is out while the harness is made)');
        assert.equal(s.colors, m.wires.length, 'every wire in its circuit\'s colour');
        const lg = await js(`(()=>{const l=document.getElementById('ew-legend3d'),r=l.getBoundingClientRect(),c=document.getElementById('cv').getBoundingClientRect();
          return {items:[...l.querySelectorAll('span')].map(s=>[s.textContent,getComputedStyle(s.querySelector('i')).backgroundColor]),inside:r.width>0&&r.left>=c.left-1&&r.right<=c.right+1&&r.top>=c.top-1&&r.bottom<=c.bottom+1};})()`);
        assert.deepEqual(lg.items.map(i => i[0]), m.circuits.map(c => c.name), 'the legend names every circuit');
        assert.ok(lg.inside, 'the legend sits on the 3D view');
        assert.equal(new Set(lg.items.map(i => i[1])).size, lg.items.length, 'each circuit its own colour');
        // a wire's pixels are its circuit's colour: the nearest circuit colour by hue
        await installReader(page);
        const hit = await js(`(()=>{const c=BoardViewer.canvas.getBoundingClientRect(),pts=[];for(let i=1;i<48;i++)for(let j=1;j<36;j++)pts.push([c.width*i/48,c.height*j/36]);
          const ids=BoardViewer.pickMany(pts),out=[];pts.forEach((q,n)=>{const id=ids[n];if(id&&/^wire:/.test(id)&&document.elementFromPoint(c.left+q[0],c.top+q[1])===BoardViewer.canvas)out.push([id,q[0],q[1]]);});return out;})()`);
        assert.ok(hit.length, 'a wire shows in the 3D view');
        let right = 0;
        for (const [id, x, y] of hit.slice(0, 12)) {
          const px = await readPixels(page, { x: Math.round(x), y: Math.round(y), w: 1, h: 1 }), rgb = px.at(px.x0, px.y0);
          const w = m.wires.find(q => q.part === id), legend = lg.items.map((it, i) => [m.circuits[i].id, it[1].match(/\d+/g).map(Number)]);
          const near = legend.map(([cid, c]) => [cid, chroma(c).reduce((a, v, k) => a + v * chroma(rgb)[k], 0)]).sort((a, b) => b[1] - a[1])[0][0];
          if (near === w.circuit) right++;
        }
        assert.ok(right >= Math.ceil(Math.min(12, hit.length) * .75), 'wires drawn in their circuit\'s colour: ' + right + ' of ' + Math.min(12, hit.length));
      }],
      ['W3 a wire picked in the schematic: it and its route in 3D, the rest X-ray, framed', async () => {
        await clickSel('#ew-dock [data-z="fit"]');
        const m = await model(), w = m.wires.find(q => q.circuit === 'power') || m.wires[0];
        const at = await svgPoint(`.ew-wires>[data-wire="${w.id}"]`);
        assert.ok(at, w.id + ' can be clicked in the schematic');
        await click(at[0], at[1]); await sleep(500);
        assert.deepEqual(await js(`BoardWiring.picked()`), { wire: w.id }, 'picked in the schematic');
        const s = await state(), want = [w.part, m.components.find(c => c.id === w.a.c).part, m.components.find(c => c.id === w.b.c).part];
        assert.deepEqual([...s.focus].sort(), want.filter((x, i, a) => a.indexOf(x) === i).sort(), 'the wire and its two parts solid, the rest X-ray');
        const g = await js(`(()=>{const g=document.querySelector('#ew-pane .ew-wires>[data-wire="${w.id}"]');return {on:g.classList.contains('on'),dim:document.querySelectorAll('#ew-pane .ew-wires>.dim').length};})()`);
        assert.ok(g.on && g.dim > 0, 'highlighted in the schematic, the others dimmed');
        await until(`!BoardViewer.flying()`, 'the camera', 10000);
        const p = await js(`(()=>{const q=BoardViewer.toScreen(BoardViewer.anchor(${JSON.stringify(w.part)}));const c=BoardViewer.canvas;return q&&q[0]>0&&q[1]>0&&q[0]<c.clientWidth&&q[1]<c.clientHeight;})()`);
        assert.ok(p, 'the 3D view frames its route');
      }],
      ['W3 a part picked in the schematic: it and its wires in 3D', async () => {
        const m = await model(), c = m.components.find(q => q.kind === 'fuse') || m.components[0];
        const at = await svgPoint(`.ew-comps>[data-comp="${c.id}"]`);
        assert.ok(at, c.id + ' can be clicked');
        await click(at[0], at[1]); await sleep(400);
        assert.deepEqual(await js(`BoardWiring.picked()`), { comp: c.id }, 'the part picked');
        const s = await state(), want = [c.part].concat(m.wires.filter(w => w.a.c === c.id || w.b.c === c.id).map(w => w.part));
        assert.deepEqual([...s.focus].sort(), want.sort(), 'the part and its wires solid');
      }],
      ['W3 a wire picked in 3D is picked in the schematic', async () => {
        await js(`document.getElementById('ew-pane').focus()`); await page.key('Escape'); await sleep(300);
        assert.equal(await js(`BoardWiring.picked()`), null, 'Esc clears the pick');
        await until(`!BoardViewer.flying()`, 'the camera', 10000); await sleep(300);
        await js(`window.__ewPicks=[];document.addEventListener('board-assembly-pick',e=>window.__ewPicks.push(e.detail.id))`);
        // (a whole pixel well inside a wire: its 5 x 5 neighbourhood picks the same wire. Under a heavy load a click was seen to land on what lies
        //  around it, or a press to last past the 500 ms that opens the list of parts under the cursor: the view is read again and the click
        //  repeated, at most three times; every try is in the failure's words)
        let m = null, w = null, got = null; const tries = [];
        for (let t = 0; t < 3 && !(got && w && got.wire === w.id); t++) {
          const hit = await js(`(()=>{const c=BoardViewer.canvas.getBoundingClientRect(),pts=[];for(let i=1;i<48;i++)for(let j=1;j<36;j++)pts.push([Math.round(c.width*i/48),Math.round(c.height*j/36)]);
            const ids=BoardViewer.pickMany(pts),free=q=>document.elementFromPoint(Math.round(c.left)+q[0],Math.round(c.top)+q[1])===BoardViewer.canvas;
            const cands=pts.map((q,n)=>[ids[n],q]).filter(([id,q])=>id&&/^wire:/.test(id)&&free(q));
            for(const r of [2,1,0])for(const [id,q] of cands){const near=[];for(let dx=-r;dx<=r;dx++)for(let dy=-r;dy<=r;dy++)near.push([q[0]+dx,q[1]+dy]);
              if(BoardViewer.pickMany(near).every(x=>x===id))return [id,Math.round(c.left)+q[0],Math.round(c.top)+q[1]];}          // (the steadiest spot: 5 x 5, else 3 x 3, else the pixel)
            return null;})()`);
          assert.ok(hit, 'a wire to click in 3D');
          await click(hit[1], hit[2]); await sleep(500);
          if (!(await js(`document.getElementById('depth-menu').hidden`))) { await page.key('Escape'); await sleep(300); }
          m = await model(); w = m.wires.find(q => q.part === hit[0]); got = await js(`BoardWiring.picked()`);
          tries.push({ wire: hit[0], events: await js(`window.__ewPicks.slice()`), picked: got });
        }
        assert.deepEqual(got, { wire: w.id }, 'the schematic picks ' + w.id + ': ' + JSON.stringify(tries));
        assert.ok(await js(`document.querySelector('#ew-pane .ew-wires>[data-wire="${w.id}"]').classList.contains('on')`), 'and highlights it');
        assert.deepEqual(await js(`BoardViewer.selection()`), [], 'a wire is no component: nothing selected or inspected');
      }],
      ['W4 a wiring step reads as electrical work: terminal to terminal, the wire and how it is made, tools, order, the check before power, its excerpt and its 3D route', async () => {
        const m = await model();
        let op = null;
        for (let i = 0; i < opsCount + 1; i++) {          // (the › button, as a hand does, to the first wire)
          await clickSel('#as-next'); await sleep(150);
          op = await js(`(()=>{const s=BoardViewer.assemblyState(),o=BOARD.assembly.story.variants[s.key][s.index].ops[s.sub];return o&&o.wiring&&o.wiring.kind==='wire'?{wire:o.wiring.wire,sub:s.sub}:null;})()`);
          if (op) break;
        }
        assert.ok(op, 'a wire step');
        const w = m.wires.find(q => q.part === op.wire);
        await sleep(400);
        const c = await js(`(()=>{const c=document.getElementById('as-content'),txt=e=>e?e.textContent:'';return {h3:txt(c.querySelector('h3')),sub:txt(c.querySelector('.ew-sub')),
          dt:[...c.querySelectorAll('.ew-spec dt')].map(txt),dd:[...c.querySelectorAll('.ew-spec dd')].map(txt),h4:[...c.querySelectorAll('h4')].map(txt),
          make:[...c.querySelectorAll('.ew-steps li')].map(txt),checks:[...c.querySelectorAll('.ew-checks li')].map(txt),tools:txt(c.querySelector('.ew-tools-row')),
          xs:!!c.querySelector('.ew-xs svg [data-wire]'),play:(()=>{const b=document.getElementById('as-once');return !!b&&b.getClientRects().length>0;})(),
          on:document.querySelector('#ew-pane .ew-wires>[data-wire].on')?.dataset.wire,option:document.querySelector('#as-sub').selectedOptions[0].textContent};})()`);
        assert.ok(c.h3.startsWith(w.id) && c.h3.includes('→'), 'terminal to terminal: ' + c.h3);
        assert.match(c.sub, /^Step \d+ of \d+ · .+ · (in the board|on the bench)/, 'its place in the order and where it is done: ' + c.sub);
        assert.deepEqual(c.dt.slice(0, 3), ['Wire', 'From', 'To'], 'the wire and its two ends');
        assert.ok(c.dd[0].includes(w.gauge) && c.dd[0].includes(w.colour) && (w.lead || c.dd[0].includes(Math.round(w.cutMm) + ' mm')), 'gauge, colour, length: ' + c.dd[0]);
        assert.ok(/·\s*\S/.test(c.dd[1]) && /·\s*\S/.test(c.dd[2]), 'each end\'s connector');
        assert.ok(c.make.length >= 2 && c.make.some(t => /^(Cut|A factory lead|Two leads|Its own lead)/.test(t)) && c.make.some(t => /Solder|Plug|comes in|own lead|note/.test(t)), 'how it is made: ' + c.make.join(' | '));
        assert.ok(c.h4.includes('Tools') && c.tools.length > 5, 'the tools');
        assert.ok(c.h4.includes('Check before power') && c.checks.some(t => /^Continuity/.test(t)), 'the check before power: ' + c.checks.join(' | '));
        assert.ok(c.xs, 'its schematic excerpt');
        assert.equal(c.play, false, 'no mechanical Play this move');
        assert.equal(c.on, w.id, 'the schematic shows the step\'s wire');
        assert.ok(c.option.includes(w.id) && c.option.includes('→'), 'the step list names it terminal to terminal: ' + c.option);
        const s = await state();
        assert.ok(s.focus.includes(w.part), 'its 3D route');
      }],
      ['W4 the source\'s own leads on the bench with the pack out; the meter check: continuity, polarity, no short, the fuses before it', async () => {
        const m = await model(), bench = m.wires.find(w => w.bench);
        assert.ok(bench, 'a lead of the source');
        const at = await js(`BOARD.assembly.story.variants['mine-frame'][${wiringIndex}].ops.findIndex(o=>o.wiring&&o.wiring.wire===${JSON.stringify(bench.part)})`);
        await js(`BoardViewer.assemblyGo(${wiringIndex},${at})`); await sleep(500);
        const c = await js(`({sub:document.querySelector('#as-content .ew-sub').textContent,hold:[...document.querySelectorAll('#as-content .ew-hold')].map(e=>e.textContent)})`);
        assert.match(c.sub, /on the bench/, 'on the bench: ' + c.sub);
        assert.ok(c.hold.some(t => /pack|source|lead/i.test(t)), 'the pack-out words');
        const holder = m.wires.find(w => [w.a, w.b].some(e => { const k = m.components.find(q => q.id === e.c); return k.kind === 'fuse' && /holder/i.test(k.name); }));
        assert.ok(holder, 'a wire to a fuse holder');
        const hat = await js(`BOARD.assembly.story.variants['mine-frame'][${wiringIndex}].ops.findIndex(o=>o.wiring&&o.wiring.wire===${JSON.stringify(holder.part)})`);
        await js(`BoardViewer.assemblyGo(${wiringIndex},${hat})`); await sleep(500);
        const hk = await js(`[...document.querySelectorAll('#as-content .ew-checks li')].map(e=>e.textContent)`);
        assert.ok(hk.some(t => /holder stays empty: its .*fuse goes in last/.test(t)), holder.id + ': the fuse in last: ' + hk.join(' | '));
        const meter = await js(`BOARD.assembly.story.variants['mine-frame'][${wiringIndex}].ops.findIndex(o=>o.wiring&&o.wiring.kind==='check'&&/meter/i.test(o.action||''))`);
        assert.ok(meter >= 0, 'the meter check step');
        await js(`BoardViewer.assemblyGo(${wiringIndex},${meter})`); await sleep(500);
        const k = await js(`[...document.querySelectorAll('#as-content .ew-checks li')].map(e=>e.textContent)`);
        for (const want of [/^Continuity/, /^Polarity/, /^No short/, /fuses go in after all the wiring/]) assert.ok(k.some(t => want.test(t)), want + ' in ' + k.join(' | '));
      }],
      ['W4 one order: › past the wiring chapter\'s last step opens the next chapter, which keeps its own card and playback; ‹ goes back into the wiring chapter', async () => {
        await js(`BoardViewer.assemblyGo(${wiringIndex},${opsCount - 1})`); await sleep(500);
        assert.ok(await js(`document.body.classList.contains('ew-on')`), 'the wiring chapter\'s last step');
        await clickSel('#as-next');
        await until(`BoardViewer.assemblyState().index===${wiringIndex + 1} && !document.body.classList.contains('ew-on')`, 'the next chapter in build order');
        await clickSel('#as-next'); await sleep(400);
        const g = await js(`({s:BoardViewer.assemblyState(),play:(()=>{const b=document.getElementById('as-once');return !!b&&b.getClientRects().length>0&&!b.hidden;})(),ew:!!document.querySelector('#as-content .ew-spec,#as-content .ew-none'),
          dock:(()=>{const d=document.getElementById('ew-dock');return !!d&&d.getClientRects().length>0;})(),opts:document.querySelectorAll('#as-step option').length,n:BOARD.assembly.story.variants[BoardViewer.assemblyState().key].length})`);
        assert.deepEqual([g.s.index, g.s.sub], [wiringIndex + 1, 0], 'its first step');
        assert.ok(g.play, 'Play this move on its step');
        assert.ok(!g.ew && !g.dock && g.s.focus === null, 'no electrical card, no schematic, no circuit view');
        assert.equal(g.opts, g.n, 'the Section list: every chapter');
        await clickSel('#as-prev'); await clickSel('#as-prev');
        await until(`BoardViewer.assemblyState().index===${wiringIndex} && document.body.classList.contains('ew-on')`, 'back into the wiring chapter with ‹');
        assert.equal((await state()).sub, opsCount - 1, 'its last step');
      }],
      ['W5 generic: the public kit\'s own solve gives its own schematic', async () => {
        await js(`BoardViewer.setKit('public')`); await sleep(600);
        await toWiring();
        const m = await model();
        const drawn = await js(`document.querySelectorAll('#ew-pane .ew-wires>[data-wire]').length`);
        const story = await js(`Object.keys(BOARD.assembly.story.wiring['public-frame'].wires).length`);
        assert.equal(m.tag, 'public', 'the public kit\'s model');
        assert.equal(drawn, story, 'its own wires: ' + drawn);
        await js(`BoardViewer.setKit('mine')`); await sleep(600);
      }]
    ];
    // W5: projects with no wiring show no Electronics and no error (the kart and the tray fixtures), in this size and theme
    for (const [name, id] of [['kart', FIXTURES.kart], ['tray', FIXTURES.tray]]) tests.push([`W5 the ${name} (no wiring): no Electronics, no error`, async () => {
      await page.goto('about:blank', 'true');
      await page.goto(base + '/p/' + id + '/#ws=assembly&theme=' + theme, `window.BoardViewer && BoardViewer.ready && BoardViewer.ws()==='assembly'`);
      await until(`(()=>{const w=document.getElementById('ws-assembly');return !w.classList.contains('waiting') && (BoardViewer.assemblyState() || document.getElementById('as-project-status')?.textContent);})()`, 'its guide', 180000);
      await sleep(800);
      const g = await js(`({mode:!!document.getElementById('ew-mode'),on:document.body.classList.contains('ew-on'),
        dock:(()=>{const d=document.getElementById('ew-dock');return !!d && d.getClientRects().length>0;})(),wiring:!!(window.BOARD&&BOARD.assembly&&BOARD.assembly.story&&BOARD.assembly.story.wiring)})`);
      assert.equal(g.wiring, false, 'the fixture has no wiring');
      assert.ok(!g.mode && !g.on && !g.dock, 'no Electronics, no switch: ' + JSON.stringify(g));
    }]);
    failed += await runTests(page, guarded(tests.map(([n, f]) => [tag + n, f])));
  }
  await page.close();
}
console.log(failed ? 'FAILED: ' + failed : 'ALL WIRING CHECKS PASSED');
process.exit(failed ? 1 : 0);
